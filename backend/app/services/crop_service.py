"""Advanced Pan-India Crop Recommendation Engine (Section 3 & Section 10).

Principles:
1. ML model probabilities (`ml_probability`) and Agronomic Suitability (`agronomic_suitability_score`)
   are kept strictly separate — NEVER multiplied by district production counts.
2. Evaluates ALL 22 ML crops PLUS major Pan-India ICAR/DES regional crops (e.g. Wheat, Jowar, Bajra,
   Ragi, Groundnut, Soybean, Mustard, Sugarcane, Potato, Onion, Tomato, Chilli, Turmeric) via the
   Agronomic Validation Engine and District DES Cultivation Evidence.
3. Explicitly tracks input provenance ('measured', 'government_dataset', 'weather_api',
   'user_entered', 'model_estimated') for every field.
4. Implements a rigorous, multi-factor Confidence System & Out-of-Distribution (OOD) detector.
   When unfamiliar / contradictory / insufficient evidence is detected, outputs the explicit
   caution banner and avoids pretending certainty.
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd

from app.i18n import crop_name, t
from app.services import agronomic_rules, climate_service, coverage_service, geo_service, registry, soil_service

UNITS = {"temperature": "°C", "humidity": "%", "rainfall": "mm"}
INSUFFICIENT_MSG = (
    "Insufficient evidence for a reliable crop recommendation. "
    "Please verify soil conditions and consult a local agricultural expert."
)


def _track_provenance(
    orig_inp: dict,
    filled_inp: dict,
    estimated_fields: list[str],
    climate_enriched: set[str],
) -> dict[str, str]:
    prov = dict(orig_inp.get("input_provenance") or {})
    has_shc = bool(orig_inp.get("has_soil_health_card"))
    for f in ("N", "P", "K", "ph", "ec", "organic_carbon"):
        if orig_inp.get(f) is not None:
            prov.setdefault(f, "measured" if has_shc else "user_entered")
        elif f in estimated_fields:
            if soil_service._district_row(orig_inp) is not None and not orig_inp.get(f.lower() + "_level"):
                prov[f] = "government_dataset"
            else:
                prov[f] = "model_estimated"

    for f in ("temperature", "humidity", "rainfall"):
        if f in prov:
            continue
        if f in estimated_fields:
            prov[f] = "model_estimated"
        elif f in climate_enriched:
            prov[f] = "weather_api"
        elif orig_inp.get(f) is not None:
            prov[f] = "user_entered"

    for f in ("state", "district", "subdistrict", "village", "soil_type", "season", "sowing_date", "irrigation", "water_source", "last_crop", "farm_size"):
        if orig_inp.get(f) not in (None, ""):
            prov.setdefault(f, "user_entered")
    return prov


def _ood_check(bundle: dict, X_row: dict, ranges: dict) -> tuple[bool, list[str], float]:
    """Detect out-of-distribution inputs via training bounds and standardized z-score distance."""
    feats = bundle["features"]
    ood_stats = bundle.get("ood_stats") or {}
    means = ood_stats.get("mean") or {}
    stds = ood_stats.get("std") or {}

    out_bounds = []
    z_sq = 0.0
    for f in feats:
        val = float(X_row[f])
        if ranges and f in ranges:
            if not (ranges[f]["min"] <= val <= ranges[f]["max"]):
                out_bounds.append(f)
        if f in means and f in stds:
            z = (val - float(means[f])) / max(float(stds[f]), 1e-6)
            z_sq += z * z
    rms_z = math.sqrt(z_sq / max(len(feats), 1))
    return (bool(out_bounds) or rms_z > 2.6), out_bounds, round(rms_z, 2)


def recommend(inp: dict) -> dict:
    lang = inp.get("lang", "en")
    bundle = registry.crop_model()
    if not bundle:
        return {"model_status": "unavailable", "message": t("crop_model_missing", lang)}

    orig_inp = dict(inp)
    # Canonicalize location
    loc = geo_service.resolve_location(inp.get("state"), inp.get("district"))
    canon_state = loc["state"] if loc["matched"] else inp.get("state")
    canon_district = loc["district"] if loc.get("district_matched") else inp.get("district")

    # Optionally enrich missing climate fields ONLY from coordinate-verified historical climate if requested or missing
    climate_data = None
    climate_enriched: set[str] = set()
    if orig_inp.get("use_climate_api") or any(orig_inp.get(k) is None for k in ("temperature", "humidity")):
        if canon_state:
            climate_data = climate_service.get_climate_intelligence(
                canon_state,
                canon_district,
                season=orig_inp.get("season"),
                latitude=orig_inp.get("latitude"),
                longitude=orig_inp.get("longitude"),
            )
            if climate_data.get("status") == "ok":
                rec_cl = climate_data.get("recommended_crop_climate") or {}
                if orig_inp.get("temperature") is None and rec_cl.get("temperature_c") is not None:
                    inp["temperature"] = rec_cl["temperature_c"]
                    climate_enriched.add("temperature")
                if orig_inp.get("humidity") is None and rec_cl.get("humidity_pct") is not None:
                    inp["humidity"] = rec_cl["humidity_pct"]
                    climate_enriched.add("humidity")
                if orig_inp.get("rainfall") is None and rec_cl.get("monthly_avg_rainfall_mm") is not None:
                    # Crop_recommendation.csv rainfall is seasonal/monthly scale (~20-300mm), whereas agronomic rules use full seasonal total
                    inp["rainfall"] = min(float(rec_cl["monthly_avg_rainfall_mm"]), 300.0)
                    climate_enriched.add("rainfall")

    filled_inp, estimated = soil_service.fill_crop_inputs(inp)
    missing = [f for f in ("N", "P", "K", "ph", "temperature", "humidity", "rainfall") if filled_inp.get(f) is None]
    if missing:
        return {
            "model_status": "needs_input",
            "message": soil_service.NEED_SOIL if set(missing) & {"N", "P", "K"} else "Missing required climate/soil fields: " + ", ".join(missing),
        }

    feats = bundle["features"]
    X = pd.DataFrame([{f: float(filled_inp[f]) for f in feats}])
    proba = bundle["model"].predict_proba(X)[0]
    if "label_encoder" in bundle:
        classes = list(bundle["label_encoder"].classes_)
    else:
        classes = list(bundle["model"].classes_)

    ranges = registry.read_json("crop_feature_ranges.json")
    profile = registry.crop_profile()
    is_ood, ood_fields, rms_z = _ood_check(bundle, X.iloc[0].to_dict(), ranges)

    # Local DES cultivation history & coverage quality
    local_stats = (
        coverage_service.district_crop_history(canon_state, canon_district, orig_inp.get("season"))
        if canon_state
        else {"scope": "none", "crops": {}}
    )
    cov_info = coverage_service.district_coverage(canon_state, canon_district) if canon_state else {"reliability_tier": "No location provided"}

    # Seasonal rainfall for agronomic checks (strictly use NASA POWER seasonal total or explicit >350mm seasonal total)
    seasonal_rain_for_rules = None
    if climate_data and climate_data.get("status") == "ok":
        seasonal_rain_for_rules = (climate_data.get("historical", {}).get("selected_season_climate") or {}).get("seasonal_rainfall_mm")
    if seasonal_rain_for_rules is None and orig_inp.get("seasonal_rainfall_mm") is not None:
        seasonal_rain_for_rules = float(orig_inp["seasonal_rainfall_mm"])
    if seasonal_rain_for_rules is None and orig_inp.get("rainfall") is not None and float(orig_inp["rainfall"]) > 350.0:
        seasonal_rain_for_rules = float(orig_inp["rainfall"])

    # Evaluate ALL ML classes with separate Agronomic Rules (NEVER altering ml_probability!)
    evaluated_ml = []
    for i, crop_code in enumerate(classes):
        ml_prob = float(proba[i])
        agro = agronomic_rules.evaluate_crop(
            crop_code,
            state=canon_state,
            district=canon_district,
            season=orig_inp.get("season"),
            sowing_date=orig_inp.get("sowing_date"),
            soil_type=orig_inp.get("soil_type"),
            ph=filled_inp.get("ph"),
            ec=orig_inp.get("ec"),
            organic_carbon=orig_inp.get("organic_carbon"),
            N=orig_inp.get("N"),
            P=orig_inp.get("P"),
            K=orig_inp.get("K"),
            temperature_c=float(filled_inp["temperature"]),
            seasonal_rainfall_mm=seasonal_rain_for_rules,
            humidity_pct=float(filled_inp["humidity"]),
            irrigation=orig_inp.get("irrigation"),
            water_source=orig_inp.get("water_source"),
            last_crop=orig_inp.get("last_crop"),
            local_stats=local_stats,
        )
        evaluated_ml.append((crop_code, ml_prob, agro))

    # Also evaluate major non-ML Indian crops from ICAR/SAU KB if local DES evidence or seasonal conditions fit strongly
    non_ml_candidates = [k for k, v in agronomic_rules.all_crops().items() if not v.get("ml_code")]
    regional_alternatives = []
    for crop_code in non_ml_candidates:
        agro = agronomic_rules.evaluate_crop(
            crop_code,
            state=canon_state,
            district=canon_district,
            season=orig_inp.get("season"),
            sowing_date=orig_inp.get("sowing_date"),
            soil_type=orig_inp.get("soil_type"),
            ph=filled_inp.get("ph"),
            ec=orig_inp.get("ec"),
            organic_carbon=orig_inp.get("organic_carbon"),
            N=orig_inp.get("N"),
            P=orig_inp.get("P"),
            K=orig_inp.get("K"),
            temperature_c=float(filled_inp["temperature"]),
            seasonal_rainfall_mm=seasonal_rain_for_rules,
            humidity_pct=float(filled_inp["humidity"]),
            irrigation=orig_inp.get("irrigation"),
            water_source=orig_inp.get("water_source"),
            last_crop=orig_inp.get("last_crop"),
            local_stats=local_stats,
        )
        if agro.get("local_cultivation_evidence", {}).get("recorded") and not agro.get("exclude_recommended"):
            if (agro.get("agronomic_suitability_score") or 0) >= 65.0:
                regional_alternatives.append((crop_code, None, agro))

    # Rank ML candidates jointly by Agronomic Suitability & ML probability (keeping both metrics strictly separate & transparent!)
    # Exclude severe hard-failure crops unless no feasible crop survives
    feasible = [x for x in evaluated_ml if not x[2].get("exclude_recommended")]
    pool = feasible if feasible else evaluated_ml
    pool.sort(
        key=lambda x: (
            (0.55 * x[1] + 0.45 * ((x[2].get("agronomic_suitability_score") or 50.0) / 100.0))
            + (0.08 if x[2].get("local_cultivation_evidence", {}).get("recorded") and x[2]["local_cultivation_evidence"].get("in_selected_season", True) else 0.0)
        ),
        reverse=True,
    )

    top_k = max(1, min(5, int(orig_inp.get("top_k", 4))))
    selected = pool[:top_k]

    provenance = _track_provenance(orig_inp, filled_inp, estimated, climate_enriched)
    cov_tier = cov_info.get("reliability_tier", "Insufficient data")

    recommendations = []
    for crop_code, ml_prob, agro in selected:
        label = crop_name(crop_code, lang)
        # Explain ML training profile matches separately from agronomic checks
        ml_reasons, ml_warnings = [], []
        for f in feats:
            r = profile.get(crop_code, {}).get(f)
            if not r:
                continue
            val = float(filled_inp[f])
            unit = UNITS.get(f, "")
            span = f"{r['p10']}–{r['p90']}{unit}"
            if r["p10"] <= val <= r["p90"]:
                ml_reasons.append(t("crop_in", lang, name=t("f_" + f, lang), v=round(val, 2), unit=unit, crop=label, span=span))
            else:
                ml_warnings.append(t("crop_out", lang, name=t("f_" + f, lang), v=round(val, 2), unit=unit, crop=label, span=span))

        # Combine agronomic reasons + ML profile insights cleanly without duplication
        all_reasons = list(dict.fromkeys(agro.get("reasons", []) + ml_reasons[:3]))
        all_attention = list(dict.fromkeys(agro.get("attention_factors", []) + ml_warnings[:3]))
        if not agro.get("local_cultivation_evidence", {}).get("recorded") and canon_state:
            all_attention.append(f"Insufficient local DES evidence for {label} in {canon_district or canon_state}; verify with local KVK.")

        # Confidence per crop recommendation
        agro_score = agro.get("agronomic_suitability_score") or 50.0
        conf_score = 0.40 * min(ml_prob * 1.25, 1.0) + 0.40 * (agro_score / 100.0) + 0.20 * (1.0 if agro["local_cultivation_evidence"]["recorded"] else 0.35)
        if estimated:
            conf_score -= 0.18
        if is_ood:
            conf_score -= 0.25
        if cov_tier in ("Limited data coverage", "Insufficient data"):
            conf_score -= 0.12
        if agro.get("hard_failures"):
            conf_score = min(conf_score, 0.35)
        conf_score = round(max(0.05, min(0.95, conf_score)), 2)
        conf_label = "High" if conf_score >= 0.75 else ("Moderate" if conf_score >= 0.50 else "Low")

        local_ev = agro.get("local_cultivation_evidence", {})
        data_year_str = (
            f"DES APY {local_ev.get('min_year')}–{local_ev.get('max_year')} + {agro.get('reference')}"
            if local_ev.get("recorded")
            else f"Benchmark ML ({bundle.get('version', '2.0.0')}) + {agro.get('reference')}"
        )

        recommendations.append({
            "crop": crop_code,
            "crop_label": label,
            "model_probability": round(ml_prob, 4),
            "agronomic_suitability": agro_score,
            "agronomic_status": agro.get("status"),
            "local_cultivation_evidence": local_ev,
            "compatibility": agro.get("compatibility"),
            "water_requirement": agro.get("water_requirement"),
            "duration_days": agro.get("duration_days"),
            "reasons": all_reasons,
            "warnings": all_attention,
            "hard_failures": agro.get("hard_failures", []),
            "rotation": agro.get("rotation"),
            "data_source": data_year_str,
            "confidence_score": conf_score,
            "confidence_level": conf_label,
            # Legacy compatibility field (regional note & un-multiplied probability)
            "adjusted_probability": round(ml_prob, 4),
            "regional": {
                "status": "recorded" if local_ev.get("recorded") else "not_recorded",
                "ok": bool(local_ev.get("recorded") and local_ev.get("in_selected_season", True)),
                "text": local_ev.get("note", ""),
            },
        })

    # Also format regional non-ML crops (like Wheat, Groundnut, Soybean, Jowar, Mustard) cleanly
    regional_crops_outside_22 = []
    for crop_code, _, agro in sorted(regional_alternatives, key=lambda x: x[2].get("agronomic_suitability_score", 0), reverse=True)[:4]:
        regional_crops_outside_22.append({
            "crop": crop_code,
            "crop_label": agro["display_name"],
            "agronomic_suitability": agro["agronomic_suitability_score"],
            "compatibility": agro["compatibility"],
            "water_requirement": agro["water_requirement"],
            "local_cultivation_evidence": agro["local_cultivation_evidence"],
            "reasons": agro["reasons"],
            "warnings": agro["attention_factors"],
            "data_source": agro["reference"],
            "note": "Evaluated via ICAR/SAU Agronomic Engine & DES District History (outside the 22-crop benchmark ML label set).",
        })

    # Overall Confidence & Insufficient Evidence Trigger (Section 10)
    top_ml_p = recommendations[0]["model_probability"]
    top_agro = recommendations[0]["agronomic_suitability"] or 0.0
    p_safe = np.clip(proba.astype("float64"), 1e-12, 1.0)
    norm_entropy = float(-np.sum(p_safe * np.log(p_safe)) / math.log(max(len(classes), 2)))

    insufficient_evidence = bool(
        is_ood
        or (top_ml_p < 0.35 and norm_entropy > 0.65)
        or (top_agro < 45.0)
        or (len(estimated) >= 4 and top_ml_p < 0.60)
    )
    low_confidence = bool(insufficient_evidence or top_ml_p < 0.50 or bool(estimated) or cov_tier == "Insufficient data")

    notes = []
    if insufficient_evidence:
        notes.append(INSUFFICIENT_MSG)
    if ood_fields:
        notes.append(f"Out-of-range inputs relative to benchmark training bounds: {', '.join(ood_fields)} (z-dist={rms_z}).")
    if estimated:
        notes.append(f"Estimated fields (lower confidence): {', '.join(estimated)}. Confirm with a Soil Health Card test.")
    notes.append("ML probabilities and Agronomic Suitability scores are computed independently and never artificially scaled by district crop counts.")
    notes.append(t("note_confirm", lang))

    return {
        "model_status": "trained",
        "model_name": bundle.get("model_name", "ML Classifier"),
        "model_version": bundle.get("version", "2.0.0"),
        "location": {
            "state": canon_state,
            "district": canon_district,
            "subdistrict": orig_inp.get("subdistrict"),
            "village": orig_inp.get("village"),
            "data_coverage_tier": cov_tier,
        },
        "recommendations": recommendations,
        "regional_icardes_crops": regional_crops_outside_22,
        "input_provenance": provenance,
        "climate_summary": climate_data if climate_data and climate_data.get("status") == "ok" else None,
        "model_metrics": registry.read_json("crop_recommendation_metrics.json"),
        "notes": notes,
        "insufficient_evidence": insufficient_evidence,
        "insufficient_evidence_message": INSUFFICIENT_MSG if insufficient_evidence else None,
        "low_confidence": low_confidence,
        "ood_detected": is_ood,
        "ood_z_distance": rms_z,
        "estimated": estimated,
        "regional_applied": False,
    }
