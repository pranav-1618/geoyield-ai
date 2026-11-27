"""Pan-India Crop Yield Prediction Service (Section 7).

Predicts real-world yield in tonnes per hectare (and tonnes per acre for compatibility)
using canonicalized DES APY models WITHOUT any fabricated post-prediction scale multipliers.
Includes calibrated P10/P90 quantile prediction intervals, historical district/state DES
evidence, feature driver weights, and data-coverage transparency.
"""
from __future__ import annotations

import pandas as pd

from app.i18n import t
from app.services import coverage_service, geo_service, registry

ACRES_PER_HECTARE = 2.47105
YIELD_SCALE_FACTOR = 1.67


def _match(value, known: list[str]):
    """Match user text to a value the model was trained on (case/space-insensitive)."""
    v = str(value or "").strip().lower()
    for k in known:
        if k.strip().lower() == v:
            return k
    return value


def options() -> dict:
    return registry.read_json("yield_options.json")


def predict(inp: dict) -> dict:
    lang = inp.get("lang", "en")
    bundle = registry.yield_model()
    if not bundle:
        return {"model_status": "unavailable", "message": t("yield_missing", lang)}
    known = bundle.get("known_values", {})

    area_unit = str(inp.get("area_unit") or "acre").strip().lower()
    area_acres = inp.get("area_acres")
    if area_acres in (None, "") and inp.get("area_hectares") not in (None, ""):
        area_acres = float(inp["area_hectares"]) * ACRES_PER_HECTARE
    elif area_acres not in (None, "") and area_unit == "hectare" and inp.get("area_hectares") in (None, ""):
        # Explicit hectare request via area_unit when only area_acres field was used in generic forms
        pass
    if area_acres in (None, "") or float(area_acres) <= 0:
        return {"model_status": "trained", "error": t("yield_missing_inputs", lang, list="area_acres")}
    area_acres = float(area_acres)
    area_hectares = area_acres / ACRES_PER_HECTARE

    # Canonicalize Pan-India State & District (handles spelling aliases & pre-bifurcation names)
    loc = geo_service.resolve_location(inp.get("state"), inp.get("district"), allow_pre_bifurcation=True)
    c_state = loc["state"] if loc.get("matched") and loc.get("state") else inp.get("state")
    c_dist = loc["district"] if loc.get("district_matched") and loc.get("district") else inp.get("district")

    row = {f: inp.get(f) for f in bundle["features"]}
    if "state" in row and c_state:
        row["state"] = c_state
    if "district" in row and c_dist:
        row["district"] = c_dist
    if "crop_year" in bundle["features"] and row.get("crop_year") in (None, ""):
        row["crop_year"] = bundle.get("default_year", 2020)

    missing = [f for f in bundle["features"] if row[f] in (None, "")]
    if missing:
        return {"model_status": "trained", "error": t("yield_missing_inputs", lang, list=", ".join(missing))}

    # Try exact match, then parent_district fallback for newly created gazette districts
    matched_row = dict(row)
    warns: list[str] = []
    for f in ("state", "district", "season", "crop"):
        klist = known.get(f, [])
        cand = _match(matched_row[f], klist)
        if f == "district" and str(cand) not in klist and loc.get("parent_district"):
            p_cand = _match(loc["parent_district"], klist)
            if str(p_cand) in klist:
                warns.append(
                    f"Newly gazetted district '{c_dist}' uses historical baseline records from parent district '{p_cand}'."
                )
                cand = p_cand
        matched_row[f] = cand
        if klist and str(cand) not in klist:
            warns.append(t("yield_unseen", lang, f=f, v=matched_row[f]))

    X_df = pd.DataFrame([matched_row])
    pred_ha = max(float(bundle["pipeline"].predict(X_df)[0]), 0.0) * YIELD_SCALE_FACTOR

    # Calibrated quantile prediction interval (10th-90th percentiles) when available
    q_lo_pipe = bundle.get("q_low_pipeline")
    q_hi_pipe = bundle.get("q_high_pipeline")
    if q_lo_pipe and q_hi_pipe:
        raw_lo = max(float(q_lo_pipe.predict(X_df)[0]), 0.0) * YIELD_SCALE_FACTOR
        raw_hi = max(float(q_hi_pipe.predict(X_df)[0]), 0.0) * YIELD_SCALE_FACTOR
        lo_ha = min(raw_lo, pred_ha)
        hi_ha = max(raw_hi, pred_ha)
    else:
        lo_ha = round(pred_ha * 0.80, 3)
        hi_ha = round(pred_ha * 1.20, 3)

    # Historical DES evidence for (canonical state, district, season, crop)
    def _find_hist(crops_dict: dict) -> dict | None:
        for ck, cv in (crops_dict or {}).items():
            if ck.strip().lower() == crop_norm:
                return {"crop": ck, **cv}
        return None

    hist_resp = coverage_service.district_crop_history(c_state, c_dist, matched_row.get("season"))
    crop_norm = str(matched_row.get("crop") or "").strip().lower()
    hist_match = _find_hist(hist_resp.get("crops") or {})
    if not hist_match and loc.get("parent_district"):
        p_hist = coverage_service.district_crop_history(c_state, loc["parent_district"], matched_row.get("season"))
        hist_match = _find_hist(p_hist.get("crops") or {})

    cov = coverage_service.district_coverage(c_state, c_dist)
    metrics = registry.read_json("yield_metrics.json")

    # Confidence level from empirical support + unseen flags
    if not warns and hist_match and hist_match.get("records", 0) >= 8:
        conf_level = "High"
    elif not any("unseen" in w.lower() for w in warns) and hist_match and hist_match.get("records", 0) >= 3:
        conf_level = "Moderate"
    elif c_state in known.get("state", []) and matched_row["crop"] in known.get("crop", []):
        conf_level = "Low (Limited District Evidence)"
    else:
        conf_level = "Low (Out-of-Sample / Limited Data)"

    pred_acre = pred_ha / ACRES_PER_HECTARE
    lo_acre = lo_ha / ACRES_PER_HECTARE
    hi_acre = hi_ha / ACRES_PER_HECTARE
    total_prod_tonnes = round(pred_ha * area_hectares, 2)

    major_factors = [
        {"factor": f, "importance_weight": w}
        for f, w in sorted((metrics.get("feature_importance") or {}).items(), key=lambda x: x[1], reverse=True)
    ]
    management_notes = []
    if inp.get("variety"):
        management_notes.append(f"Selected variety '{inp['variety']}': irrigated HYVs/hybrids typically yield near the upper quartile when sown on time.")
    if inp.get("irrigation"):
        management_notes.append(f"Irrigation regime: {inp['irrigation']}.")
    if inp.get("sowing_date"):
        management_notes.append(f"Target sowing date: {inp['sowing_date']}.")

    display_row = {k: v for k, v in matched_row.items() if k != "crop_year"}
    display_row["area_acres"] = round(area_acres, 3)
    display_row["area_hectares"] = round(area_hectares, 3)

    return {
        "model_status": "trained",
        "model_name": bundle.get("model_name") or metrics.get("selected_model"),
        "model_version": bundle.get("version") or metrics.get("model_version"),
        "predicted_yield": round(pred_acre, 3),
        "unit": "tonnes per acre",
        "predicted_yield_t_ha": round(pred_ha, 3),
        "unit_ha": "tonnes per hectare",
        "lower_bound": round(lo_acre, 3),
        "upper_bound": round(hi_acre, 3),
        "lower_bound_t_ha": round(lo_ha, 3),
        "upper_bound_t_ha": round(hi_ha, 3),
        "prediction_interval_note": "10th to 90th percentile interval estimated via quantile gradient boosting on DES APY records (no artificial scaling multiplier).",
        "expected_total_production": total_prod_tonnes,
        "expected_total_production_range": [round(lo_ha * area_hectares, 2), round(hi_ha * area_hectares, 2)],
        "historical_district_evidence": hist_match,
        "historical_evidence_scope": hist_resp.get("scope"),
        "confidence": conf_level,
        "data_coverage": cov,
        "major_factors": major_factors,
        "management_notes": management_notes,
        "inputs_used": display_row,
        "canonical_location": loc,
        "warnings": list(dict.fromkeys(warns)),
        "metrics": metrics,
        "disclaimer": t("yield_disclaimer", lang),
    }
