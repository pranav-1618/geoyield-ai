"""Agronomic Validation Engine grounded in ICAR / SAU / FAO EcoCrop Crop Profiles.

Strictly separates rule-based agronomic compatibility from ML model probabilities.
Evaluates:
- Soil pH, EC salinity tolerance, Organic Carbon, Soil Texture & Drainage
- Temperature viability & heat/chill limits
- Seasonal Rainfall vs Water/Irrigation availability
- Cropping Season & Proposed Sowing Window
- Crop Rotation & Legume N-fixation effects
- Local DES District/State Cultivation Evidence (without multiplying ML probabilities)
"""
from __future__ import annotations

import json
from datetime import datetime
from functools import lru_cache
from typing import Optional

from app.config import DATA_DIR
from app.services import coverage_service

KB_PATH = DATA_DIR / "crop_agronomy_kb.json"

SHC_THRESHOLDS = {
    "N": (280.0, 560.0),   # kg/ha
    "P": (10.0, 25.0),     # kg/ha
    "K": (120.0, 280.0),   # kg/ha
    "OC": (0.50, 0.75),    # %
}


@lru_cache(maxsize=1)
def _kb() -> dict:
    if not KB_PATH.exists():
        return {"crops": {}}
    return json.loads(KB_PATH.read_text(encoding="utf-8"))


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
    temperature_c: float | None = None,
    seasonal_rainfall_mm: float | None = None,
    humidity_pct: float | None = None,
    irrigation: str | None = None,
    water_source: str | None = None,
    last_crop: str | None = None,
    local_stats: dict | None = None,
) -> dict:
    """Compute transparent agronomic suitability (0-100) and detailed compatibility diagnostics."""
    code, rule = get_crop_rule(crop_key)
    if not rule:
        return {
            "crop_key": crop_key,
            "agronomic_suitability": None,
            "status": "no_reference_profile",
            "reasons": [],
            "attention_factors": ["No ICAR/SAU crop physiology profile available for rule checks; consult local KVK."],
            "hard_failures": [],
        }

    reasons: list[str] = []
    attention: list[str] = []
    hard_failures: list[str] = []

    # 1. Soil compatibility (pH, EC, texture, OC)
    soil_scores: list[float] = []
    if ph is not None:
        p_min, p_opt_lo, p_opt_hi, p_max = rule["ph_range"]
        if p_opt_lo <= ph <= p_opt_hi:
            soil_scores.append(100.0)
            reasons.append(f"Soil pH {ph} is in the optimal ICAR range ({p_opt_lo}–{p_opt_hi}) for {rule['display_name']}.")
        elif p_min <= ph <= p_max:
            soil_scores.append(65.0)
            attention.append(f"Soil pH {ph} is viable ({p_min}–{p_max}) but outside optimal ({p_opt_lo}–{p_opt_hi}); soil amendment advised.")
        else:
            soil_scores.append(10.0)
            msg = f"Soil pH {ph} violates viable crop tolerance ({p_min}–{p_max}) for {rule['display_name']}."
            attention.append(msg)
            hard_failures.append(msg)

    if ec is not None:
        ec_max = rule["ec_max_dsm"]
        if ec <= ec_max:
            soil_scores.append(100.0)
            reasons.append(f"Soil salinity EC {ec} dS/m is within crop tolerance (<= {ec_max} dS/m).")
        elif ec <= ec_max * 1.4:
            soil_scores.append(45.0)
            attention.append(f"Soil EC {ec} dS/m exceeds threshold ({ec_max} dS/m); moderate yield reduction from salinity risk.")
        else:
            soil_scores.append(10.0)
            msg = f"High soil salinity (EC {ec} dS/m >> {ec_max} dS/m limit) poses severe salinity stress."
            attention.append(msg)
            hard_failures.append(msg)

    if soil_type:
        compat_soils = [s.lower() for s in rule.get("soil_textures", [])]
        if soil_type.strip().lower() in compat_soils:
            soil_scores.append(100.0)
            reasons.append(f"{soil_type} matches preferred soil texture & drainage ({rule['drainage_requirement']}).")
        else:
            soil_scores.append(50.0)
            attention.append(f"{soil_type} is not the primary recommended texture ({', '.join(rule['soil_textures'])}); check drainage: {rule['drainage_requirement']}.")

    if organic_carbon is not None:
        if organic_carbon >= 0.50:
            soil_scores.append(95.0)
            reasons.append(f"Organic carbon ({organic_carbon}%) supports healthy nutrient retention.")
        else:
            soil_scores.append(65.0)
            attention.append(f"Low organic carbon ({organic_carbon}% < 0.50%); incorporate FYM/compost or green manure.")

    soil_compat = round(sum(soil_scores) / len(soil_scores), 1) if soil_scores else None

    # 2. Seasonal & sowing window compatibility
    season_scores: list[float] = []
    if season:
        valid_seasons = [s.lower() for s in rule.get("seasons", [])]
        s_low = season.strip().lower()
        if s_low in valid_seasons or "whole year" in valid_seasons:
            season_scores.append(100.0)
            reasons.append(f"Suitable for the {season} cropping season (duration ~{rule['duration_days'][0]}–{rule['duration_days'][1]} days).")
        else:
            season_scores.append(15.0)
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
            if sow_m in allowed_months:
                season_scores.append(100.0)
                reasons.append(f"Proposed sowing month ({_month_name(sow_m)}) aligns with recommended sowing window.")
            else:
                season_scores.append(40.0)
                win = ", ".join(_month_name(m) for m in sorted(set(allowed_months)))
                attention.append(f"Sowing in {_month_name(sow_m)} is outside typical sowing months ({win}).")

    season_compat = round(sum(season_scores) / len(season_scores), 1) if season_scores else None

    # 3. Climate compatibility (temperature)
    climate_scores: list[float] = []
    if temperature_c is not None:
        tmin, topt_lo, topt_hi, tmax = rule["temp_range_c"]
        if topt_lo <= temperature_c <= topt_hi:
            climate_scores.append(100.0)
            reasons.append(f"Temperature {temperature_c}°C is optimal ({topt_lo}–{topt_hi}°C).")
        elif tmin <= temperature_c <= tmax:
            climate_scores.append(65.0)
            attention.append(f"Temperature {temperature_c}°C is within viable limits ({tmin}–{tmax}°C) but outside optimal ({topt_lo}–{topt_hi}°C).")
        else:
            climate_scores.append(5.0)
            msg = f"Temperature {temperature_c}°C is outside physiological survival/yield limits ({tmin}–{tmax}°C) for {rule['display_name']}."
            attention.append(msg)
            hard_failures.append(msg)

    climate_compat = round(sum(climate_scores) / len(climate_scores), 1) if climate_scores else None

    # 4. Water & rainfall compatibility
    water_scores: list[float] = []
    is_irrigated = (irrigation or "").strip().lower() == "irrigated"
    r_min, r_opt_lo, r_opt_hi, r_max = rule["rainfall_seasonal_mm"]
    irr_thresh = rule.get("irrigation_required_if_rain_below_mm", r_min)

    if seasonal_rainfall_mm is not None:
        if r_opt_lo <= seasonal_rainfall_mm <= r_opt_hi:
            water_scores.append(100.0)
            reasons.append(f"Seasonal rainfall ({seasonal_rainfall_mm} mm) meets crop water need ({rule['water_need']}).")
        elif seasonal_rainfall_mm < r_min:
            if is_irrigated:
                water_scores.append(75.0)
                reasons.append(f"Low seasonal rainfall ({seasonal_rainfall_mm} mm < {r_min} mm) can be compensated by {water_source or 'irrigation'}.")
                if rule["water_need"] == "Very High":
                    attention.append(f"{rule['display_name']} has Very High water demand; verify reliable canal/borewell supply throughout season.")
            else:
                water_scores.append(15.0)
                msg = f"Seasonal rainfall ({seasonal_rainfall_mm} mm) is too low for rainfed {rule['display_name']} (needs >= {r_min} mm or assured irrigation)."
                attention.append(msg)
                hard_failures.append(msg)
        elif seasonal_rainfall_mm < r_opt_lo:
            water_scores.append(80.0 if is_irrigated else 55.0)
            if not is_irrigated:
                attention.append(f"Seasonal rainfall ({seasonal_rainfall_mm} mm) is below optimal ({r_opt_lo} mm); supplemental irrigation at critical stages recommended.")
        elif seasonal_rainfall_mm > r_max:
            water_scores.append(35.0)
            attention.append(f"Excess seasonal rainfall ({seasonal_rainfall_mm} mm > {r_max} mm) raises waterlogging/disease risk ({rule['drainage_requirement']}).")
        else:
            water_scores.append(85.0)
    elif is_irrigated:
        water_scores.append(85.0)
        reasons.append(f"Assured irrigation ({water_source or 'irrigated'}) supports {rule['water_need'].lower()} water demand.")
    elif (irrigation or "").strip().lower() == "rainfed":
        if rule["water_need"] == "Very High":
            water_scores.append(35.0)
            attention.append(f"{rule['display_name']} has Very High water requirement; rainfed cultivation carries high drought risk unless rainfall exceeds {irr_thresh} mm.")
        elif rule["water_need"] == "Low":
            water_scores.append(95.0)
            reasons.append(f"Low water demand suits rainfed cultivation.")
        else:
            water_scores.append(65.0)

    water_compat = round(sum(water_scores) / len(water_scores), 1) if water_scores else None

    # 5. Rotation check
    rotation_status = None
    if last_crop:
        _, last_rule = get_crop_rule(last_crop)
        last_code, _ = get_crop_rule(last_crop)
        if last_code == code:
            rotation_status = "repeat"
            attention.append(f"Monocropping warning: repeating {rule['display_name']} increases pest/disease buildup.")
        elif last_rule and last_rule.get("is_legume") and not rule.get("is_legume"):
            rotation_status = "after_legume"
            reasons.append(f"Good rotation: previous legume ({last_rule['display_name']}) leaves residual soil nitrogen.")
        elif rule.get("is_legume") and (not last_rule or not last_rule.get("is_legume")):
            rotation_status = "legume_next"
            reasons.append("Good rotation: introducing a pulse/legume crop helps restore soil nitrogen and break pest cycles.")

    # 6. Local cultivation evidence from DES district/state records (NEVER multiplies ML probability)
    local_evidence = {
        "recorded": False,
        "scope": "none",
        "years": 0,
        "records": 0,
        "seasons": [],
        "total_area_ha": 0.0,
        "mean_yield_t_ha": None,
        "recent_yield_t_ha": None,
        "note": "No historical cultivation evidence found in bundled DES district records for this location.",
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
            if season:
                s_low = season.strip().lower()
                in_season = any(s.lower() in (s_low, "whole year") for s in st_val.get("seasons", []))
            local_evidence = {
                "recorded": True,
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
                    f"Recorded in {local_stats.get('scope', 'district')} DES APY statistics "
                    f"({st_val.get('min_year')}–{st_val.get('max_year')}, {st_val.get('years')} years; seasons: {', '.join(st_val.get('seasons', []))})."
                ),
            }
            if not in_season and season:
                attention.append(
                    f"In DES records for this {local_stats.get('scope')}, {best_k} is recorded in {', '.join(st_val.get('seasons', []))} rather than {season}."
                )

    # Composite agronomic suitability score (0-100) from checked dimensions
    dims = [d for d in (soil_compat, season_compat, climate_compat, water_compat) if d is not None]
    agg_score = round(sum(dims) / len(dims), 1) if dims else 50.0
    if hard_failures:
        agg_score = min(agg_score, 35.0)

    status = "Unsuitable" if hard_failures else ("Recommended" if agg_score >= 72.0 else "Moderate / Conditional")

    return {
        "crop_key": code,
        "display_name": rule["display_name"],
        "ml_code": rule.get("ml_code"),
        "category": rule["category"],
        "duration_days": rule["duration_days"],
        "water_requirement": rule["water_need"],
        "drainage_requirement": rule["drainage_requirement"],
        "reference": rule["reference"],
        "agronomic_suitability_score": agg_score,
        "status": status,
        "compatibility": {
            "soil": soil_compat,
            "season": season_compat,
            "climate": climate_compat,
            "water": water_compat,
        },
        "rotation": rotation_status,
        "local_cultivation_evidence": local_evidence,
        "reasons": reasons,
        "attention_factors": attention,
        "hard_failures": hard_failures,
        "exclude_recommended": len(hard_failures) >= 2 or (climate_compat is not None and climate_compat < 20.0),
    }
