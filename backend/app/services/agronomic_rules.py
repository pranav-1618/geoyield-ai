"""Agronomic Validation Engine grounded in ICAR / SAU / FAO EcoCrop Crop Profiles.

Strictly separates rule-based agronomic compatibility from ML model probabilities.
Evaluates:
- Continuous crop-specific Soil pH, EC salinity tolerance, Organic Carbon, Soil Texture & Drainage
- Continuous crop-specific Temperature viability & optimal center
- Seasonal Rainfall vs Water/Irrigation availability (strictly using seasonal totals, never 30d proxy)
- Cropping Season & Proposed Sowing Window (and separate Orchard Establishment for perennials)
- Measured Soil Nutrients (N, P, K vs crop RDF demand) when provided
- Crop Rotation & Legume N-fixation effects
- Local DES District/State Cultivation Evidence (without multiplying ML probabilities)
"""
from __future__ import annotations

import json
from datetime import datetime
from functools import lru_cache

from app.config import DATA_DIR

KB_PATH = DATA_DIR / "crop_agronomy_kb.json"

SHC_THRESHOLDS = {
    "N": (280.0, 560.0),   # kg/ha
    "P": (10.0, 25.0),     # kg/ha
    "K": (120.0, 280.0),   # kg/ha
    "OC": (0.50, 0.75),    # %
}

DIMENSION_WEIGHTS = {
    "soil_environment": 0.25,
    "climate_temperature": 0.25,
    "water_rainfall": 0.25,
    "season_sowing": 0.15,
    "soil_nutrients": 0.10,
}


@lru_cache(maxsize=1)
def _kb() -> dict:
    if not KB_PATH.exists():
        return {"_metadata": {"version": "unavailable"}, "crops": {}}
    return json.loads(KB_PATH.read_text(encoding="utf-8"))


def kb_version() -> str:
    return str(_kb().get("_metadata", {}).get("version", "2.1.0-ICAR-SAU"))


def all_crops() -> dict:
    return _kb().get("crops", {})


def get_crop_rule(crop_code_or_name: str) -> tuple[str | None, dict | None]:
    crops = all_crops()
    q = (crop_code_or_name or "").strip().lower()
    if q in crops:
        return q, crops[q]
    for code, info in crops.items():
        if info.get("display_name", "").lower() == q or info.get("ml_code") == q:
            return code, info
        if any(dn.lower() == q for dn in info.get("des_names", [])):
            return code, info
    return None, None


def _sowing_month(sowing_date: str | None) -> int | None:
    if not sowing_date:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(sowing_date.strip(), fmt).month
        except ValueError:
            pass
    return None


def _month_name(m: int) -> str:
    return ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][(m - 1) % 12]


def _trapezoid_score(val: float, v_min: float, opt_lo: float, opt_hi: float, v_max: float) -> float:
    """Continuous crop-specific suitability curve (0-100) peaked at the crop's optimal midpoint."""
    opt_mid = 0.5 * (opt_lo + opt_hi)
    opt_half = max(0.5 * (opt_hi - opt_lo), 1e-6)
    if opt_lo <= val <= opt_hi:
        dist_ratio = abs(val - opt_mid) / opt_half
        return round(100.0 - 12.0 * dist_ratio, 1)  # 88.0 at opt edge, 100.0 at opt center
    if v_min <= val < opt_lo:
        frac = (val - v_min) / max(opt_lo - v_min, 1e-6)
        return round(45.0 + 43.0 * frac, 1)
    if opt_hi < val <= v_max:
        frac = (v_max - val) / max(v_max - opt_hi, 1e-6)
        return round(45.0 + 43.0 * frac, 1)
    if val < v_min:
        over = (v_min - val) / max(abs(v_min), 1.0)
        return round(max(5.0, 25.0 - 20.0 * over), 1)
    over = (val - v_max) / max(abs(v_max), 1.0)
    return round(max(5.0, 25.0 - 20.0 * over), 1)


def evaluate_crop(
    crop_key: str,
    *,
    state: str | None = None,
    district: str | None = None,
    season: str | None = None,
    sowing_date: str | None = None,
    soil_type: str | None = None,
    ph: float | None = None,
    ec: float | None = None,
    organic_carbon: float | None = None,
    N: float | None = None,
    P: float | None = None,
    K: float | None = None,
    nutrient_scale: str = "shc_kg_ha",
    temperature_c: float | None = None,
    seasonal_rainfall_mm: float | None = None,
    rainfall_period_label: str | None = None,
    humidity_pct: float | None = None,
    irrigation: str | None = None,
    water_source: str | None = None,
    last_crop: str | None = None,
    local_stats: dict | None = None,
) -> dict:
    """Compute transparent, crop-specific agronomic suitability (0-100) with factor breakdown."""
    code, rule = get_crop_rule(crop_key)
    if not rule:
        return {
            "crop_key": crop_key,
            "agronomic_suitability_score": None,
            "status": "no_reference_profile",
            "reasons": [],
            "attention_factors": ["No ICAR/SAU crop physiology profile available for rule checks; consult local KVK."],
            "hard_failures": [],
            "factor_contributions": [],
            "data_completeness_pct": 0.0,
            "kb_version": kb_version(),
        }

    lifecycle = rule.get("lifecycle", "annual")
    is_perennial = lifecycle == "perennial_orchard"

    reasons: list[str] = []
    attention: list[str] = []
    hard_failures: list[str] = []
    factor_contributions: list[dict] = []

    # 1. Soil environment (pH, EC, texture/drainage)
    soil_scores: list[float] = []
    soil_details: list[str] = []
    if ph is not None:
        p_min, p_opt_lo, p_opt_hi, p_max = rule["ph_range"]
        sc = _trapezoid_score(ph, p_min, p_opt_lo, p_opt_hi, p_max)
        soil_scores.append(sc)
        if p_opt_lo <= ph <= p_opt_hi:
            msg = f"Soil pH {ph} is within optimal ICAR range ({p_opt_lo}–{p_opt_hi}) for {rule['display_name']}."
            reasons.append(msg)
            soil_details.append(f"pH {ph} (opt {p_opt_lo}–{p_opt_hi})")
        elif p_min <= ph <= p_max:
            msg = f"Soil pH {ph} is viable ({p_min}–{p_max}) but outside optimal ({p_opt_lo}–{p_opt_hi}); soil amendment advised."
            attention.append(msg)
            soil_details.append(f"pH {ph} (marginal)")
        else:
            msg = f"Soil pH {ph} violates viable crop tolerance ({p_min}–{p_max}) for {rule['display_name']}."
            attention.append(msg)
            hard_failures.append(msg)
            soil_details.append(f"pH {ph} (out of bounds)")

    if ec is not None:
        ec_max = rule["ec_max_dsm"]
        if ec <= ec_max:
            ec_sc = round(100.0 - 10.0 * (ec / max(ec_max, 0.1)), 1)
            soil_scores.append(ec_sc)
            reasons.append(f"Soil salinity EC {ec} dS/m is within crop tolerance (<= {ec_max} dS/m).")
            soil_details.append(f"EC {ec} dS/m")
        elif ec <= ec_max * 1.4:
            soil_scores.append(45.0)
            attention.append(f"Soil EC {ec} dS/m exceeds threshold ({ec_max} dS/m); moderate yield reduction from salinity risk.")
            soil_details.append(f"EC {ec} dS/m (saline)")
        else:
            soil_scores.append(10.0)
            msg = f"High soil salinity (EC {ec} dS/m >> {ec_max} dS/m limit) poses severe salinity stress."
            attention.append(msg)
            hard_failures.append(msg)
            soil_details.append(f"EC {ec} dS/m (severe)")

    if soil_type:
        compat_soils = [s.lower() for s in rule.get("soil_textures", [])]
        if soil_type.strip().lower() in compat_soils:
            # Primary vs secondary position in crop's preferred textures
            idx = compat_soils.index(soil_type.strip().lower())
            tex_sc = round(max(86.0, 100.0 - idx * 4.0), 1)
            soil_scores.append(tex_sc)
            reasons.append(f"{soil_type} matches preferred soil texture & drainage ({rule['drainage_requirement']}).")
            soil_details.append(soil_type)
        else:
            soil_scores.append(48.0)
            attention.append(
                f"{soil_type} is not a primary recommended texture ({', '.join(rule['soil_textures'])}); "
                f"check drainage: {rule['drainage_requirement']}."
            )
            soil_details.append(f"{soil_type} (non-primary)")

    soil_compat = round(sum(soil_scores) / len(soil_scores), 1) if soil_scores else None
    factor_contributions.append({
        "factor": "soil_environment",
        "label": "Soil pH, Salinity & Texture",
        "weight_pct": int(DIMENSION_WEIGHTS["soil_environment"] * 100),
        "raw_score": soil_compat,
        "weighted_points": round((soil_compat or 0.0) * DIMENSION_WEIGHTS["soil_environment"], 2) if soil_compat is not None else 0.0,
        "status": "evaluated" if soil_compat is not None else "missing",
        "detail": ", ".join(soil_details) if soil_details else "No soil pH, EC, or texture provided",
    })

    # 2. Climate compatibility (temperature)
    climate_compat = None
    climate_detail = "No temperature provided"
    if temperature_c is not None:
        tmin, topt_lo, topt_hi, tmax = rule["temp_range_c"]
        climate_compat = _trapezoid_score(temperature_c, tmin, topt_lo, topt_hi, tmax)
        climate_detail = f"{temperature_c}°C (opt {topt_lo}–{topt_hi}°C)"
        if topt_lo <= temperature_c <= topt_hi:
            reasons.append(f"Seasonal/ambient temperature {temperature_c}°C is optimal ({topt_lo}–{topt_hi}°C) for {rule['display_name']}.")
        elif tmin <= temperature_c <= tmax:
            attention.append(f"Temperature {temperature_c}°C is within viable limits ({tmin}–{tmax}°C) but outside optimal ({topt_lo}–{topt_hi}°C).")
        else:
            msg = f"Temperature {temperature_c}°C is outside physiological survival/yield limits ({tmin}–{tmax}°C) for {rule['display_name']}."
            attention.append(msg)
            hard_failures.append(msg)

    factor_contributions.append({
        "factor": "climate_temperature",
        "label": "Temperature Suitability",
        "weight_pct": int(DIMENSION_WEIGHTS["climate_temperature"] * 100),
        "raw_score": climate_compat,
        "weighted_points": round((climate_compat or 0.0) * DIMENSION_WEIGHTS["climate_temperature"], 2) if climate_compat is not None else 0.0,
        "status": "evaluated" if climate_compat is not None else "missing",
        "detail": climate_detail,
    })

    # 3. Water & seasonal rainfall compatibility
    water_scores: list[float] = []
    water_detail_parts: list[str] = []
    irr_low = (irrigation or "").strip().lower()
    is_irrigated = irr_low == "irrigated"
    is_partial = irr_low == "partially_irrigated"
    r_min, r_opt_lo, r_opt_hi, r_max = rule["rainfall_seasonal_mm"]
    irr_thresh = rule.get("irrigation_required_if_rain_below_mm", r_min)
    rain_lbl = rainfall_period_label or "Seasonal rainfall"

    if seasonal_rainfall_mm is not None:
        water_detail_parts.append(f"{rain_lbl}: {seasonal_rainfall_mm} mm (crop need {r_opt_lo}–{r_opt_hi} mm)")
        if r_opt_lo <= seasonal_rainfall_mm <= r_opt_hi:
            water_scores.append(_trapezoid_score(seasonal_rainfall_mm, r_min, r_opt_lo, r_opt_hi, r_max))
            reasons.append(f"{rain_lbl} ({seasonal_rainfall_mm} mm) meets {rule['display_name']} water need ({rule['water_need']}).")
        elif seasonal_rainfall_mm < r_min:
            if is_irrigated:
                # Irrigated farms can bridge rainfall deficit, weighted by water demand
                irr_cap = 72.0 if rule["water_need"] == "Very High" else (80.0 if rule["water_need"] == "High" else 86.0)
                water_scores.append(irr_cap)
                reasons.append(
                    f"{rain_lbl} ({seasonal_rainfall_mm} mm < {r_min} mm min) requires supplemental {water_source or 'irrigation'} "
                    f"to meet {rule['water_need'].lower()} crop demand."
                )
                if rule["water_need"] in ("Very High", "High"):
                    attention.append(f"{rule['display_name']} has {rule['water_need']} water demand; verify reliable {water_source or 'irrigation'} supply throughout the season.")
            elif is_partial:
                water_scores.append(48.0)
                attention.append(f"{rain_lbl} ({seasonal_rainfall_mm} mm < {r_min} mm) with only protective irrigation poses moisture-stress risk.")
            else:
                water_scores.append(15.0)
                msg = f"{rain_lbl} ({seasonal_rainfall_mm} mm) is too low for rainfed {rule['display_name']} (needs >= {r_min} mm or assured irrigation)."
                attention.append(msg)
                hard_failures.append(msg)
        elif seasonal_rainfall_mm < r_opt_lo:
            sc = 82.0 if is_irrigated else _trapezoid_score(seasonal_rainfall_mm, r_min, r_opt_lo, r_opt_hi, r_max)
            water_scores.append(sc)
            if not is_irrigated:
                attention.append(f"{rain_lbl} ({seasonal_rainfall_mm} mm) is below optimal ({r_opt_lo} mm); supplemental irrigation at critical stages recommended.")
        elif seasonal_rainfall_mm > r_max:
            water_scores.append(35.0)
            attention.append(f"Excess {rain_lbl.lower()} ({seasonal_rainfall_mm} mm > {r_max} mm) raises waterlogging/disease risk ({rule['drainage_requirement']}).")
        else:
            water_scores.append(_trapezoid_score(seasonal_rainfall_mm, r_min, r_opt_lo, r_opt_hi, r_max))
    elif is_irrigated:
        irr_only_sc = 78.0 if rule["water_need"] == "Very High" else 86.0
        water_scores.append(irr_only_sc)
        water_detail_parts.append(f"Assured irrigation ({water_source or 'irrigated'})")
        reasons.append(f"Assured irrigation ({water_source or 'irrigated'}) supports {rule['water_need'].lower()} water demand.")
    elif irr_low == "rainfed":
        water_detail_parts.append("Rainfed (no seasonal rainfall figure)")
        if rule["water_need"] == "Very High":
            water_scores.append(35.0)
            attention.append(f"{rule['display_name']} has Very High water requirement; rainfed cultivation carries high drought risk unless seasonal rainfall exceeds {irr_thresh} mm.")
        elif rule["water_need"] == "Low":
            water_scores.append(90.0)
            reasons.append("Low water demand suits rainfed cultivation.")
        else:
            water_scores.append(62.0)

    water_compat = round(sum(water_scores) / len(water_scores), 1) if water_scores else None
    factor_contributions.append({
        "factor": "water_rainfall",
        "label": "Seasonal Rainfall & Water Fit",
        "weight_pct": int(DIMENSION_WEIGHTS["water_rainfall"] * 100),
        "raw_score": water_compat,
        "weighted_points": round((water_compat or 0.0) * DIMENSION_WEIGHTS["water_rainfall"], 2) if water_compat is not None else 0.0,
        "status": "evaluated" if water_compat is not None else "missing",
        "detail": "; ".join(water_detail_parts) if water_detail_parts else "No seasonal rainfall or irrigation regime provided",
    })

    # 4. Season & Sowing Window compatibility
    season_scores: list[float] = []
    season_details: list[str] = []
    sowing_window_status = "Not checked (no sowing date provided)"

    if season:
        valid_seasons = [s.lower() for s in rule.get("seasons", [])]
        s_low = season.strip().lower()
        if is_perennial:
            # Perennial orchards are NOT annual seasonal crops; evaluate planting feasibility only
            season_scores.append(75.0)
            season_details.append(f"Perennial orchard (multi-year; {season} planting check)")
            attention.append(
                f"{rule['display_name']} is a perennial orchard crop (not a single-season {season} annual); "
                "best planted at onset of monsoon or with assured year-round irrigation."
            )
        elif s_low in valid_seasons or "whole year" in valid_seasons:
            season_scores.append(100.0)
            season_details.append(f"{season} season match")
            reasons.append(f"Suitable for the {season} cropping season (duration ~{rule['duration_days'][0]}–{rule['duration_days'][1]} days).")
        else:
            season_scores.append(15.0)
            season_details.append(f"Season mismatch ({season} vs {', '.join(rule['seasons'])})")
            msg = f"{rule['display_name']} is normally grown in {', '.join(rule['seasons'])}, not {season}."
            attention.append(msg)
            hard_failures.append(msg)

    sow_m = _sowing_month(sowing_date)
    if sow_m is not None:
        allowed_months: list[int] = []
        if season and season in rule.get("sowing_months", {}):
            allowed_months = rule["sowing_months"][season]
        else:
            for ms in rule.get("sowing_months", {}).values():
                allowed_months.extend(ms)
        if allowed_months:
            win = ", ".join(_month_name(m) for m in sorted(set(allowed_months)))
            if sow_m in allowed_months:
                season_scores.append(100.0)
                sowing_window_status = f"Optimal ({_month_name(sow_m)} is within {win})"
                reasons.append(f"Proposed sowing month ({_month_name(sow_m)}) aligns with recommended sowing window ({win}).")
                season_details.append(f"Sowing {_month_name(sow_m)} OK")
            else:
                season_scores.append(40.0)
                sowing_window_status = f"Off-window ({_month_name(sow_m)}; recommended: {win})"
                attention.append(f"Sowing in {_month_name(sow_m)} is outside typical sowing months ({win}).")
                season_details.append(f"Sowing {_month_name(sow_m)} off-window")

    season_compat = round(sum(season_scores) / len(season_scores), 1) if season_scores else None
    factor_contributions.append({
        "factor": "season_sowing",
        "label": "Season & Sowing Window",
        "weight_pct": int(DIMENSION_WEIGHTS["season_sowing"] * 100),
        "raw_score": season_compat,
        "weighted_points": round((season_compat or 0.0) * DIMENSION_WEIGHTS["season_sowing"], 2) if season_compat is not None else 0.0,
        "status": "evaluated" if season_compat is not None else "missing",
        "detail": "; ".join(season_details) if season_details else "No season or sowing date provided",
    })

    # 5. Soil Nutrients (Measured/Entered NPK vs crop RDF + Organic Carbon)
    nutrient_scores: list[float] = []
    nutrient_details: list[str] = []
    if organic_carbon is not None:
        if organic_carbon >= 0.75:
            nutrient_scores.append(100.0)
            reasons.append(f"High soil organic carbon ({organic_carbon}%) strongly supports nutrient retention.")
            nutrient_details.append(f"OC {organic_carbon}% (High)")
        elif organic_carbon >= 0.50:
            nutrient_scores.append(85.0)
            reasons.append(f"Moderate organic carbon ({organic_carbon}%) supports crop nutrition.")
            nutrient_details.append(f"OC {organic_carbon}% (Medium)")
        else:
            nutrient_scores.append(55.0)
            attention.append(f"Low organic carbon ({organic_carbon}% < 0.50%); incorporate FYM/compost or green manure.")
            nutrient_details.append(f"OC {organic_carbon}% (Low)")

    if nutrient_scale == "shc_kg_ha" and any(x is not None for x in (N, P, K)):
        rdf_map = rule.get("npk_rdf_kg_ha", {})
        rdf = rdf_map.get("irrigated" if is_irrigated else "rainfed") or rdf_map.get("irrigated") or [100, 50, 40]
        if N is not None:
            # Legumes fix N and tolerate lower available N; high-N cereals penalize very low N
            n_req = 200.0 if rule.get("is_legume") else (280.0 if rdf[0] <= 100 else 360.0)
            n_sc = round(min(100.0, max(45.0, 55.0 + 45.0 * min(N / n_req, 1.0))), 1)
            nutrient_scores.append(n_sc)
            nutrient_details.append(f"Measured N {N} kg/ha")
        if P is not None:
            p_sc = round(min(100.0, max(45.0, 55.0 + 45.0 * min(P / max(rdf[1] * 0.5, 10.0), 1.0))), 1)
            nutrient_scores.append(p_sc)
            nutrient_details.append(f"Measured P {P} kg/ha")
        if K is not None:
            k_sc = round(min(100.0, max(45.0, 55.0 + 45.0 * min(K / 180.0, 1.0))), 1)
            nutrient_scores.append(k_sc)
            nutrient_details.append(f"Measured K {K} kg/ha")

    nutrient_compat = round(sum(nutrient_scores) / len(nutrient_scores), 1) if nutrient_scores else None
    factor_contributions.append({
        "factor": "soil_nutrients",
        "label": "Measured Nutrients & Organic Carbon",
        "weight_pct": int(DIMENSION_WEIGHTS["soil_nutrients"] * 100),
        "raw_score": nutrient_compat,
        "weighted_points": round((nutrient_compat or 0.0) * DIMENSION_WEIGHTS["soil_nutrients"], 2) if nutrient_compat is not None else 0.0,
        "status": "evaluated" if nutrient_compat is not None else "missing",
        "detail": ", ".join(nutrient_details) if nutrient_details else "No lab NPK or organic carbon provided",
    })

    # 6. Rotation check
    rotation_status = None
    if last_crop:
        last_code, last_rule = get_crop_rule(last_crop)
        if last_code == code:
            rotation_status = "repeat"
            attention.append(f"Monocropping warning: repeating {rule['display_name']} increases pest/disease buildup.")
        elif last_rule and last_rule.get("is_legume") and not rule.get("is_legume"):
            rotation_status = "after_legume"
            reasons.append(f"Good rotation: previous legume ({last_rule['display_name']}) leaves residual soil nitrogen.")
        elif rule.get("is_legume") and (not last_rule or not last_rule.get("is_legume")):
            rotation_status = "legume_next"
            reasons.append("Good rotation: introducing a pulse/legume crop helps restore soil nitrogen and break pest cycles.")

    # 7. Local cultivation evidence from DES district/state records (NEVER multiplies ML probability)
    local_evidence = {
        "recorded": False,
        "evidence_type": "historical_des_production",
        "scope": "none",
        "years": 0,
        "records": 0,
        "seasons": [],
        "total_area_ha": 0.0,
        "mean_yield_t_ha": None,
        "recent_yield_t_ha": None,
        "note": "No historical cultivation record found in bundled DES district statistics for this location.",
    }
    if local_stats and local_stats.get("crops"):
        crop_map_stats = local_stats["crops"]
        matched_entries = []
        for des_nm in rule.get("des_names", []):
            for k, val in crop_map_stats.items():
                if k.lower() == des_nm.lower():
                    matched_entries.append((k, val))
        if matched_entries:
            best_k, st_val = max(matched_entries, key=lambda x: x[1].get("total_area_ha", 0))
            in_season = True
            if season and not is_perennial:
                s_low = season.strip().lower()
                in_season = any(s.lower() in (s_low, "whole year") for s in st_val.get("seasons", []))
            local_evidence = {
                "recorded": True,
                "evidence_type": "historical_des_production",
                "matched_des_crop": best_k,
                "scope": local_stats.get("scope", "district"),
                "years": st_val.get("years", 0),
                "min_year": st_val.get("min_year"),
                "max_year": st_val.get("max_year"),
                "records": st_val.get("records", 0),
                "seasons": st_val.get("seasons", []),
                "in_selected_season": in_season,
                "total_area_ha": st_val.get("total_area_ha", 0.0),
                "mean_yield_t_ha": st_val.get("mean_yield_t_ha"),
                "recent_yield_t_ha": st_val.get("recent_yield_t_ha"),
                "note": (
                    f"Historical DES cultivation record ({local_stats.get('scope', 'district')}): "
                    f"{st_val.get('min_year')}–{st_val.get('max_year')} ({st_val.get('years')} years; seasons: {', '.join(st_val.get('seasons', []))}). "
                    "Historical production indicates past cultivation, not guaranteed farm-level suitability."
                ),
            }
            if not in_season and season and not is_perennial:
                attention.append(
                    f"In DES historical records for this {local_stats.get('scope')}, {best_k} is recorded in {', '.join(st_val.get('seasons', []))} rather than {season}."
                )

    # 8. Mathematically consistent weighted score over evaluated dimensions ONLY
    evaluated_weight = sum(
        DIMENSION_WEIGHTS[c["factor"]] for c in factor_contributions if c["status"] == "evaluated"
    )
    data_completeness_pct = round(evaluated_weight * 100.0, 1)
    if evaluated_weight > 0:
        total_pts = sum(c["weighted_points"] for c in factor_contributions if c["status"] == "evaluated")
        uncapped_score = round(total_pts / evaluated_weight, 1)
    else:
        uncapped_score = None

    hard_failure_cap_applied = False
    if uncapped_score is not None and hard_failures:
        agg_score = min(uncapped_score, 35.0)
        hard_failure_cap_applied = uncapped_score > 35.0
    else:
        agg_score = uncapped_score

    if hard_failures:
        status = "Unsuitable"
    elif agg_score is None or data_completeness_pct < 50.0:
        status = "Provisional (Insufficient Agronomic Data)"
    elif agg_score >= 72.0:
        status = "Recommended"
    else:
        status = "Moderate / Conditional"

    # Orchard-specific evaluation payload for perennial crops
    orchard_assessment = None
    if is_perennial:
        op = rule.get("orchard_profile") or {}
        orchard_assessment = {
            "lifecycle": lifecycle,
            "years_to_bearing": op.get("years_to_bearing"),
            "orchard_lifespan_years": op.get("orchard_lifespan_years"),
            "soil_depth_and_drainage": f"{rule['drainage_requirement']}. {op.get('soil_depth_requirement', '')}".strip(),
            "irrigation_commitment": f"Multi-year {rule['water_need']} water demand ({rule['rainfall_seasonal_mm'][1]}–{rule['rainfall_seasonal_mm'][2]} mm/yr); {water_source or irrigation or 'verify perennial water source'}.",
            "establishment_suitability": status if not hard_failures else "Unsuitable for establishment",
            "establishment_note": op.get("establishment_note", ""),
            "management_note": op.get("management_note", ""),
        }

    return {
        "crop_key": code,
        "display_name": rule["display_name"],
        "ml_code": rule.get("ml_code"),
        "category": rule["category"],
        "lifecycle": lifecycle,
        "is_perennial": is_perennial,
        "duration_days": rule["duration_days"],
        "water_requirement": rule["water_need"],
        "drainage_requirement": rule["drainage_requirement"],
        "reference": rule["reference"],
        "kb_version": kb_version(),
        "agronomic_suitability_score": agg_score,
        "uncapped_agronomic_score": uncapped_score,
        "hard_failure_cap_applied": hard_failure_cap_applied,
        "data_completeness_pct": data_completeness_pct,
        "factor_contributions": factor_contributions,
        "sowing_window_status": sowing_window_status,
        "status": status,
        "compatibility": {
            "soil": soil_compat,
            "season": season_compat,
            "climate": climate_compat,
            "water": water_compat,
            "nutrients": nutrient_compat,
        },
        "rotation": rotation_status,
        "local_cultivation_evidence": local_evidence,
        "orchard_assessment": orchard_assessment,
        "reasons": reasons,
        "attention_factors": attention,
        "hard_failures": hard_failures,
        "exclude_recommended": bool(hard_failures) or (climate_compat is not None and climate_compat < 20.0),
    }
