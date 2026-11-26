"""Advanced Pan-India Crop Recommendation Engine.

Principles:
1. ML model probabilities (`model_probability`) and Agronomic Suitability (`agronomic_suitability`)
   are kept strictly separate — NEVER multiplied by district production counts.
2. Strictly separates Seasonal Annual Crops from Perennial Orchard / Plantation Crops.
3. Keeps Observed (30d), Historical Seasonal Normal, 16-Day Forecast, and ML Proxy rainfall
   strictly separate with units, period, source, and retrieval timestamp.
4. Distinguishes measured Soil Health Card (SHC) values from qualitative band proxies
   (Low/Medium/High -> internal ML index) and never labels proxies as measured lab values.
5. Generates non-contradictory explanations from the same validated data used by the scoring engine.
6. Enforces a coherent decision policy when evidence is insufficient or hard constraints fail.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from app.i18n import crop_name, t
from app.services import agronomic_rules, climate_service, coverage_service, geo_service, registry, soil_service

UNITS = {"temperature": "°C", "humidity": "%", "rainfall": "mm"}
INSUFFICIENT_MSG = (
    "Insufficient evidence for a reliable crop recommendation. Results below are provisional only — "
    "please verify soil conditions with a Soil Health Card test and consult a local agricultural expert."
)


def _track_provenance(
    orig_inp: dict,
    filled_inp: dict,
    estimated_fields: list[str],
    climate_enriched: set[str],
    rainfall_was_irrigation_proxy: bool,
) -> dict[str, str]:
    prov = dict(orig_inp.get("input_provenance") or {})
    has_shc = bool(orig_inp.get("has_soil_health_card"))
    for f in ("N", "P", "K", "ph", "ec", "organic_carbon"):
        if orig_inp.get(f) is not None:
            prov.setdefault(f, "measured" if has_shc else "user_entered")
        elif f in ("N", "P", "K") and orig_inp.get(f.lower() + "_level"):
            prov[f] = "qualitative_band_proxy"
        elif f in estimated_fields:
            if soil_service._district_row(orig_inp) is not None:
                prov[f] = "government_dataset"
            elif orig_inp.get("soil_type"):
                prov[f] = "soil_type_proxy"
            else:
                prov[f] = "model_estimated"

    for f in ("temperature", "humidity", "rainfall"):
        if f in prov:
            continue
        if f == "rainfall" and rainfall_was_irrigation_proxy:
            prov[f] = "irrigation_model_proxy"
        elif f in climate_enriched:
            prov[f] = "weather_api"
        elif f in estimated_fields:
            prov[f] = "model_estimated"
        elif orig_inp.get(f) is not None:
            prov[f] = "user_entered"

    for f in ("state", "district", "subdistrict", "village", "soil_type", "season", "sowing_date", "irrigation", "water_source", "last_crop", "farm_size"):
        if orig_inp.get(f) not in (None, ""):
            prov.setdefault(f, "user_entered")
    return prov


def _build_soil_provenance_details(orig_inp: dict, filled_inp: dict, provenance: dict[str, str]) -> dict:
    has_shc = bool(orig_inp.get("has_soil_health_card"))
    scale = orig_inp.get("nutrient_scale") or "shc_kg_ha"
    details = {}
    for f in ("N", "P", "K", "ph"):
        src = provenance.get(f, "not_provided")
        if orig_inp.get(f) is not None:
            unit = "" if f == "ph" else (" kg/ha" if scale == "shc_kg_ha" else " (model index)")
            details[f] = {
                "provenance": src,
                "is_measured": has_shc,
                "user_input": f"{orig_inp[f]}{unit}",
                "ml_value": float(filled_inp[f]),
                "note": "Measured Soil Health Card / lab value" if has_shc else "User-entered numeric value",
            }
        elif f in ("N", "P", "K") and orig_inp.get(f.lower() + "_level"):
            band = str(orig_inp[f.lower() + "_level"]).title()
            details[f] = {
                "provenance": "qualitative_band_proxy",
                "is_measured": False,
                "user_input": f"{band} (qualitative band)",
                "ml_proxy_value": float(filled_inp[f]),
                "note": f"Mapped '{band}' band to internal ML index ({filled_inp[f]}) for model inference only; NOT a measured SHC kg/ha result.",
            }
        elif src == "government_dataset":
            details[f] = {
                "provenance": "government_dataset",
                "is_measured": False,
                "user_input": "Not provided",
                "ml_proxy_value": float(filled_inp[f]),
                "note": "District SHC dataset estimate; not a farm-specific lab measurement.",
            }
        elif src in ("soil_type_proxy", "model_estimated"):
            details[f] = {
                "provenance": src,
                "is_measured": False,
                "user_input": "Not provided",
                "ml_proxy_value": float(filled_inp[f]),
                "note": f"Estimated from {orig_inp.get('soil_type') or 'fallback rules'} for ML inference only; not measured.",
            }
        else:
            details[f] = {
                "provenance": "not_provided",
                "is_measured": False,
                "user_input": "Not provided",
                "ml_proxy_value": None,
                "note": "Unavailable; not fabricated.",
            }
    return details


def _build_rainfall_summary(
    orig_inp: dict,
    filled_inp: dict,
    climate_data: dict | None,
    provenance: dict[str, str],
    seasonal_rain_for_rules: float | None,
    seasonal_rain_label: str,
) -> dict:
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    live = (climate_data or {}).get("live") or {}
    hist = (climate_data or {}).get("historical") or {}
    fc = (climate_data or {}).get("forecast") or {}
    sel_hist = hist.get("selected_season_climate") or {}

    return {
        "observed_30d": {
            "value_mm": live.get("rainfall_30d_mm"),
            "unit": "mm",
            "period": "Previous 30 days",
            "source": live.get("source") or "Open-Meteo",
            "retrieved_at": live.get("retrieved_at") or now_iso,
            "observation_type": "observed",
            "available": live.get("status") == "available" and live.get("rainfall_30d_mm") is not None,
        },
        "historical_seasonal_normal": {
            "value_mm": sel_hist.get("seasonal_rainfall_mm") if hist.get("status") == "available" else orig_inp.get("seasonal_rainfall_mm"),
            "unit": "mm",
            "period": f"{hist.get('selected_season', orig_inp.get('season') or 'Seasonal')} multi-year climatology normal",
            "source": hist.get("source") or ("User-entered seasonal normal" if orig_inp.get("seasonal_rainfall_mm") is not None else "NASA POWER"),
            "retrieved_at": hist.get("retrieved_at") or now_iso,
            "observation_type": "historical_normal" if hist.get("status") == "available" else ("user_entered" if orig_inp.get("seasonal_rainfall_mm") is not None else "unavailable"),
            "available": seasonal_rain_for_rules is not None,
        },
        "forecast_16d": {
            "value_mm": fc.get("expected_rainfall_mm"),
            "unit": "mm",
            "period": fc.get("valid_period") or "Next 16 days",
            "source": fc.get("source") or "Open-Meteo 16-Day Forecast",
            "retrieved_at": fc.get("retrieved_at") or now_iso,
            "observation_type": "forecast",
            "available": fc.get("status") == "available" and fc.get("expected_rainfall_mm") is not None,
        },
        "agronomic_scoring_input": {
            "value_mm": seasonal_rain_for_rules,
            "unit": "mm",
            "period": seasonal_rain_label,
            "source": hist.get("source") if hist.get("status") == "available" else ("User input" if seasonal_rain_for_rules is not None else "Unavailable"),
            "observation_type": "historical_normal" if hist.get("status") == "available" else ("user_entered" if seasonal_rain_for_rules is not None else "unavailable"),
        },
        "ml_model_input": {
            "value_mm": float(filled_inp["rainfall"]),
            "unit": "mm",
            "period": "Monthly/benchmark model scale (0–300 mm)" if provenance.get("rainfall") in ("weather_api", "irrigation_model_proxy", "model_estimated") else "User-entered rainfall",
            "source": provenance.get("rainfall", "user_entered"),
            "observation_type": provenance.get("rainfall", "user_entered"),
        },
    }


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


def _compute_data_completeness(orig_inp: dict, soil_details: dict, climate_data: dict | None, seasonal_rain_for_rules: float | None) -> tuple[float, list[str]]:
    checks = [
        ("State & District", bool(orig_inp.get("state") and orig_inp.get("district"))),
        ("Season", bool(orig_inp.get("season"))),
        ("Soil Type", bool(orig_inp.get("soil_type"))),
        ("Measured Soil N/P/K (SHC Lab)", all(soil_details.get(k, {}).get("is_measured") for k in ("N", "P", "K"))),
        ("Soil pH", orig_inp.get("ph") is not None),
        ("Temperature (User or Coordinate API)", orig_inp.get("temperature") is not None or (climate_data or {}).get("status") == "ok"),
        ("Seasonal Rainfall (NASA POWER or User)", seasonal_rain_for_rules is not None),
        ("Irrigation / Water Availability", bool(orig_inp.get("irrigation") or orig_inp.get("water"))),
    ]
    present = sum(1 for _, ok in checks if ok)
    missing = [name for name, ok in checks if not ok]
    return round(100.0 * present / len(checks), 1), missing


def _format_crop_card(
    crop_code: str,
    ml_prob: float | None,
    agro: dict,
    *,
    lang: str,
    bundle: dict,
    feats: list[str],
    profile: dict,
    filled_inp: dict,
    soil_details: dict,
    provenance: dict[str, str],
    rainfall_was_irrigation_proxy: bool,
    canon_state: str | None,
    canon_district: str | None,
    cov_tier: str,
    estimated: list[str],
    is_ood: bool,
    data_completeness_pct: float,
    overall_provisional: bool,
) -> dict:
    label = crop_name(crop_code, lang)

    # Reconciled, non-contradictory explanations:
    # Agronomic rules (ICAR/FAO + seasonal climate) are authoritative for pH, temperature, rainfall, season, soil.
    # ML profile notes are only added for nutrients (properly labeled if proxy) and NEVER contradict agronomic checks.
    ml_notes_ok: list[str] = []
    ml_notes_warn: list[str] = []
    for f in feats:
        # Avoid contradicting ICAR/FAO evaluation on climate/pH/rainfall
        if f in ("temperature", "ph", "rainfall"):
            continue
        r = profile.get(crop_code, {}).get(f)
        if not r:
            continue
        val = float(filled_inp[f])
        unit = UNITS.get(f, "")
        span = f"{r['p10']}–{r['p90']}{unit}"
        in_range = r["p10"] <= val <= r["p90"]
        if f in ("N", "P", "K") and not soil_details.get(f, {}).get("is_measured"):
            src_desc = soil_details.get(f, {}).get("user_input", "Estimated")
            if in_range:
                ml_notes_ok.append(f"Estimated {f} ({src_desc} → ML proxy {round(val, 1)}) aligns with benchmark range ({span}); confirm with lab SHC.")
            else:
                ml_notes_warn.append(f"Estimated {f} ({src_desc} → ML proxy {round(val, 1)}) differs from benchmark range ({span}); confirm with lab SHC.")
        elif f == "humidity":
            if in_range:
                ml_notes_ok.append(t("crop_in", lang, name=t("f_" + f, lang), v=round(val, 2), unit=unit, crop=label, span=span))
            else:
                ml_notes_warn.append(t("crop_out", lang, name=t("f_" + f, lang), v=round(val, 2), unit=unit, crop=label, span=span))

    supporting = list(dict.fromkeys(agro.get("reasons", []) + ml_notes_ok[:2]))
    unfavorable = list(dict.fromkeys(agro.get("attention_factors", []) + ml_notes_warn[:2]))
    local_ev = agro.get("local_cultivation_evidence", {})
    if not local_ev.get("recorded") and canon_state:
        unfavorable.append(f"No historical DES record for {label} in {canon_district or canon_state}; verify local suitability with KVK.")

    agro_score = agro.get("agronomic_suitability_score")
    agro_norm = (agro_score / 100.0) if agro_score is not None else 0.35
    ml_norm = min((ml_prob or 0.35) * 1.25, 1.0)
    reg_norm = 1.0 if local_ev.get("recorded") else 0.35
    comp_norm = data_completeness_pct / 100.0

    # Confidence strictly combines model certainty, agronomic score, regional evidence, and data completeness
    conf_score = 0.30 * ml_norm + 0.35 * agro_norm + 0.15 * reg_norm + 0.20 * comp_norm
    if estimated:
        conf_score -= 0.15
    if is_ood:
        conf_score -= 0.25
    if cov_tier in ("Limited data coverage", "Insufficient data"):
        conf_score -= 0.10
    if agro.get("hard_failures") or overall_provisional:
        conf_score = min(conf_score, 0.35)
    conf_score = round(max(0.05, min(0.95, conf_score)), 2)

    if overall_provisional or agro.get("hard_failures"):
        conf_label = "Low"
    else:
        conf_label = "High" if conf_score >= 0.75 else ("Moderate" if conf_score >= 0.50 else "Low")

    if agro.get("hard_failures"):
        agro_status = "Unsuitable (Hard Constraint Failed)"
    elif overall_provisional:
        agro_status = "Provisional (Insufficient Evidence)"
    else:
        agro_status = agro.get("status", "Conditional")

    data_year_str = (
        f"DES APY {local_ev.get('min_year')}–{local_ev.get('max_year')} + {agro.get('reference')} (KB {agro.get('kb_version')})"
        if local_ev.get("recorded")
        else f"Benchmark ML ({bundle.get('version', '2.1.0')}) + {agro.get('reference')} (KB {agro.get('kb_version')})"
    )

    why_summary = (
        f"Provisional evaluation due to incomplete/out-of-range evidence ({data_completeness_pct}% completeness)."
        if overall_provisional
        else (
            f"Hard agronomic constraint failed: {agro['hard_failures'][0]}"
            if agro.get("hard_failures")
            else (supporting[0] if supporting else f"Evaluated against {agro.get('reference')} agronomic profile.")
        )
    )

    return {
        "crop": crop_code,
        "crop_label": label,
        "lifecycle": agro.get("lifecycle", "annual"),
        "is_perennial": bool(agro.get("is_perennial")),
        "model_probability": round(ml_prob, 4) if ml_prob is not None else None,
        "agronomic_suitability": agro_score,
        "uncapped_agronomic_score": agro.get("uncapped_agronomic_score"),
        "hard_failure_cap_applied": bool(agro.get("hard_failure_cap_applied")),
        "agronomic_status": agro_status,
        "is_provisional": bool(overall_provisional),
        "factor_contributions": agro.get("factor_contributions", []),
        "sowing_window_status": agro.get("sowing_window_status"),
        "local_cultivation_evidence": local_ev,
        "orchard_assessment": agro.get("orchard_assessment"),
        "compatibility": agro.get("compatibility"),
        "water_requirement": agro.get("water_requirement"),
        "duration_days": agro.get("duration_days"),
        "why_recommended": why_summary,
        "reasons": supporting,
        "warnings": unfavorable,
        "hard_failures": agro.get("hard_failures", []),
        "rotation": agro.get("rotation"),
        "data_source": data_year_str,
        "agronomic_reference": f"{agro.get('reference')} (KB {agro.get('kb_version')})",
        "data_completeness_pct": data_completeness_pct,
        "confidence_score": conf_score,
        "confidence_level": conf_label,
        "adjusted_probability": round(ml_prob, 4) if ml_prob is not None else None,
        "regional": {
            "status": "recorded" if local_ev.get("recorded") else "not_recorded",
            "ok": bool(local_ev.get("recorded") and local_ev.get("in_selected_season", True)),
            "text": local_ev.get("note", ""),
        },
    }


def recommend(inp: dict) -> dict:
    lang = inp.get("lang", "en")
    bundle = registry.crop_model()
    if not bundle:
        return {"model_status": "unavailable", "message": t("crop_model_missing", lang)}

    orig_inp = dict(inp)
    loc = geo_service.resolve_location(inp.get("state"), inp.get("district"))
    canon_state = loc["state"] if loc["matched"] else inp.get("state")
    canon_district = loc["district"] if loc.get("district_matched") else inp.get("district")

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
                    inp["rainfall"] = min(float(rec_cl["monthly_avg_rainfall_mm"]), 300.0)
                    climate_enriched.add("rainfall")

    pre_fill_rainfall = inp.get("rainfall")
    filled_inp, estimated = soil_service.fill_crop_inputs(inp)
    rainfall_was_irrigation_proxy = bool(
        (orig_inp.get("irrigation") or "").strip().lower() == "irrigated"
        and "rainfall" in estimated
        and filled_inp.get("rainfall") == soil_service.RAIN_VALUE["medium"]
        and (pre_fill_rainfall is None or float(pre_fill_rainfall) < soil_service.RAIN_VALUE["medium"])
    )

    missing = [f for f in ("N", "P", "K", "ph", "temperature", "humidity", "rainfall") if filled_inp.get(f) is None]
    if missing:
        return {
            "model_status": "needs_input",
            "message": soil_service.NEED_SOIL if set(missing) & {"N", "P", "K"} else "Missing required climate/soil fields: " + ", ".join(missing),
        }

    feats = bundle["features"]
    X = pd.DataFrame([{f: float(filled_inp[f]) for f in feats}])
    proba = bundle["model"].predict_proba(X)[0]
    classes = list(bundle["label_encoder"].classes_) if "label_encoder" in bundle else list(bundle["model"].classes_)

    ranges = registry.read_json("crop_feature_ranges.json")
    profile = registry.crop_profile()
    is_ood, ood_fields, rms_z = _ood_check(bundle, X.iloc[0].to_dict(), ranges)

    local_stats = (
        coverage_service.district_crop_history(canon_state, canon_district, orig_inp.get("season"))
        if canon_state
        else {"scope": "none", "crops": {}}
    )
    cov_info = coverage_service.district_coverage(canon_state, canon_district) if canon_state else {"reliability_tier": "No location provided"}

    # Authoritative seasonal rainfall for agronomic checks (NEVER the 95 mm irrigation proxy)
    seasonal_rain_for_rules = None
    seasonal_rain_label = "Seasonal rainfall"
    if climate_data and climate_data.get("status") == "ok":
        hist_cl = climate_data.get("historical") or {}
        sel_cl = hist_cl.get("selected_season_climate") or {}
        if sel_cl.get("seasonal_rainfall_mm") is not None:
            seasonal_rain_for_rules = float(sel_cl["seasonal_rainfall_mm"])
            seasonal_rain_label = f"Historical {hist_cl.get('selected_season', orig_inp.get('season') or 'Seasonal')} normal (NASA POWER)"
    if seasonal_rain_for_rules is None and orig_inp.get("seasonal_rainfall_mm") is not None:
        seasonal_rain_for_rules = float(orig_inp["seasonal_rainfall_mm"])
        seasonal_rain_label = "User-entered seasonal rainfall normal"
    if seasonal_rain_for_rules is None and orig_inp.get("rainfall") is not None and float(orig_inp["rainfall"]) > 350.0:
        seasonal_rain_for_rules = float(orig_inp["rainfall"])
        seasonal_rain_label = "User-entered seasonal rainfall"

    provenance = _track_provenance(orig_inp, filled_inp, estimated, climate_enriched, rainfall_was_irrigation_proxy)
    soil_details = _build_soil_provenance_details(orig_inp, filled_inp, provenance)
    rainfall_summary = _build_rainfall_summary(
        orig_inp, filled_inp, climate_data, provenance, seasonal_rain_for_rules, seasonal_rain_label
    )
    data_completeness_pct, missing_inputs = _compute_data_completeness(
        orig_inp, soil_details, climate_data, seasonal_rain_for_rules
    )

    # Evaluate ALL 22 ML classes via Agronomic Rules, splitting Annual vs Perennial Orchard
    annual_ml = []
    perennial_ml = []
    eval_kwargs = dict(
        state=canon_state,
        district=canon_district,
        season=orig_inp.get("season"),
        sowing_date=orig_inp.get("sowing_date"),
        soil_type=orig_inp.get("soil_type"),
        ph=orig_inp.get("ph") if orig_inp.get("ph") is not None else (filled_inp.get("ph") if "ph" not in estimated else None),
        ec=orig_inp.get("ec"),
        organic_carbon=orig_inp.get("organic_carbon"),
        N=orig_inp.get("N"),
        P=orig_inp.get("P"),
        K=orig_inp.get("K"),
        nutrient_scale=orig_inp.get("nutrient_scale") or "shc_kg_ha",
        temperature_c=float(filled_inp["temperature"]),
        seasonal_rainfall_mm=seasonal_rain_for_rules,
        rainfall_period_label=seasonal_rain_label,
        humidity_pct=float(filled_inp["humidity"]),
        irrigation=orig_inp.get("irrigation"),
        water_source=orig_inp.get("water_source"),
        last_crop=orig_inp.get("last_crop"),
        local_stats=local_stats,
    )

    for i, crop_code in enumerate(classes):
        ml_prob = float(proba[i])
        agro = agronomic_rules.evaluate_crop(crop_code, **eval_kwargs)
        if agro.get("is_perennial"):
            perennial_ml.append((crop_code, ml_prob, agro))
        else:
            annual_ml.append((crop_code, ml_prob, agro))

    # Non-ML annual Indian staples (Wheat, Jowar, Bajra, Ragi, Groundnut, Soybean, Mustard, etc.)
    non_ml_candidates = [k for k, v in agronomic_rules.all_crops().items() if not v.get("ml_code")]
    regional_alternatives = []
    for crop_code in non_ml_candidates:
        agro = agronomic_rules.evaluate_crop(crop_code, **eval_kwargs)
        if not agro.get("is_perennial") and agro.get("local_cultivation_evidence", {}).get("recorded") and not agro.get("exclude_recommended"):
            if (agro.get("agronomic_suitability_score") or 0) >= 60.0:
                regional_alternatives.append((crop_code, None, agro))

    # Rank seasonal annual crops separately (never including perennial orchards!)
    feasible_annual = [x for x in annual_ml if not x[2].get("exclude_recommended")]
    pool = feasible_annual if feasible_annual else annual_ml
    pool.sort(
        key=lambda x: (
            (0.55 * x[1] + 0.45 * ((x[2].get("agronomic_suitability_score") or 35.0) / 100.0))
            + (0.06 if x[2].get("local_cultivation_evidence", {}).get("recorded") and x[2]["local_cultivation_evidence"].get("in_selected_season", True) else 0.0)
        ),
        reverse=True,
    )

    top_k = max(1, min(5, int(orig_inp.get("top_k", 4))))
    selected_annual = pool[:top_k]

    cov_tier = cov_info.get("reliability_tier", "Insufficient data")
    top_ml_p = selected_annual[0][1]
    top_agro = selected_annual[0][2].get("agronomic_suitability_score") or 0.0
    p_safe = np.clip(proba.astype("float64"), 1e-12, 1.0)
    norm_entropy = float(-np.sum(p_safe * np.log(p_safe)) / math.log(max(len(classes), 2)))

    insufficient_evidence = bool(
        is_ood
        or (top_ml_p < 0.35 and norm_entropy > 0.65)
        or (top_agro < 45.0)
        or (len(estimated) >= 4 and top_ml_p < 0.60)
        or data_completeness_pct < 45.0
    )
    low_confidence = bool(insufficient_evidence or top_ml_p < 0.50 or bool(estimated) or cov_tier == "Insufficient data")

    common_fmt_kwargs = dict(
        lang=lang,
        bundle=bundle,
        feats=feats,
        profile=profile,
        filled_inp=filled_inp,
        soil_details=soil_details,
        provenance=provenance,
        rainfall_was_irrigation_proxy=rainfall_was_irrigation_proxy,
        canon_state=canon_state,
        canon_district=canon_district,
        cov_tier=cov_tier,
        estimated=estimated,
        is_ood=is_ood,
        data_completeness_pct=data_completeness_pct,
        overall_provisional=insufficient_evidence,
    )

    recommendations = [_format_crop_card(c, p, a, **common_fmt_kwargs) for c, p, a in selected_annual]

    # Separate Perennial Orchard pathway (sorted by orchard establishment suitability, NOT seasonal DES records alone)
    perennial_feasible = [x for x in perennial_ml if not x[2].get("exclude_recommended")]
    perennial_pool = sorted(
        perennial_feasible if perennial_feasible else perennial_ml,
        key=lambda x: ((x[2].get("agronomic_suitability_score") or 0.0), x[1]),
        reverse=True,
    )[:3]
    perennial_orchards = [_format_crop_card(c, p, a, **common_fmt_kwargs) for c, p, a in perennial_pool]

    regional_crops_outside_22 = []
    for crop_code, _, agro in sorted(regional_alternatives, key=lambda x: x[2].get("agronomic_suitability_score") or 0, reverse=True)[:4]:
        regional_crops_outside_22.append({
            "crop": crop_code,
            "crop_label": agro["display_name"],
            "agronomic_suitability": agro["agronomic_suitability_score"],
            "factor_contributions": agro.get("factor_contributions", []),
            "compatibility": agro["compatibility"],
            "water_requirement": agro["water_requirement"],
            "local_cultivation_evidence": agro["local_cultivation_evidence"],
            "reasons": agro["reasons"],
            "warnings": agro["attention_factors"],
            "data_source": f"{agro['reference']} (KB {agro.get('kb_version')})",
            "note": "Evaluated via ICAR/SAU Agronomic Engine & DES District History (outside the 22-crop benchmark ML label set).",
        })

    notes = []
    if insufficient_evidence:
        notes.append(INSUFFICIENT_MSG)
    if missing_inputs:
        notes.append(f"Missing inputs ({data_completeness_pct}% completeness): {', '.join(missing_inputs)}.")
    if ood_fields:
        notes.append(f"Out-of-range inputs relative to benchmark training bounds: {', '.join(ood_fields)} (z-dist={rms_z}).")
    if estimated:
        notes.append(f"Estimated / proxy fields for ML inference ({', '.join(estimated)}): not lab measurements.")
    notes.append("Annual seasonal crops and perennial orchard crops are evaluated on separate pathways.")
    notes.append("ML probabilities and Agronomic Suitability scores are computed independently and never artificially scaled by district crop counts.")
    notes.append(t("note_confirm", lang))

    return {
        "model_status": "trained",
        "model_name": bundle.get("model_name", "ML Classifier"),
        "model_version": bundle.get("version", "2.1.0"),
        "recommendation_status": "Provisional — Insufficient Evidence" if insufficient_evidence else "Evaluated",
        "is_provisional": insufficient_evidence,
        "data_completeness": {
            "pct": data_completeness_pct,
            "missing_inputs": missing_inputs,
        },
        "location": {
            "state": canon_state,
            "district": canon_district,
            "subdistrict": orig_inp.get("subdistrict"),
            "village": orig_inp.get("village"),
            "data_coverage_tier": cov_tier,
        },
        "recommendations": recommendations,
        "perennial_orchard_recommendations": perennial_orchards,
        "regional_icardes_crops": regional_crops_outside_22,
        "input_provenance": provenance,
        "soil_provenance_details": soil_details,
        "rainfall_summary": rainfall_summary,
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
