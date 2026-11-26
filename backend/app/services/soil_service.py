"""Soil Health Intelligence Engine for GeoYield AI.

Supports:
1. "I have a Soil Health Card": parses exact lab values (N, P, K, pH, EC, OC, moisture, micronutrients),
   rates each using official ICAR / Soil Health Card standards, and explains deficiencies in plain language.
2. "I don't know my soil values": checks whether a verified regional SHC profile exists in district_soil.csv.
   - If regional SHC data exists: returns clearly labeled government_dataset estimates with lowered confidence.
   - If NO regional SHC data exists: NEVER fabricates fake numeric NPK from soil type alone for Soil Health
     Diagnostics; reports unavailable district SHC data and strongly recommends lab soil testing.
3. Backward-compatible helper functions (`fill_nutrients`, `fill_crop_inputs`, `yield_soil_check`,
   `problem_list`, `problem_note`, `common_crops`) used by existing modules and tests.
"""
from __future__ import annotations

from functools import lru_cache
import json
import pandas as pd

from app.config import BASE_DIR, DATA_DIR
from app.i18n import crop_name, norm, t
from app.services import coverage_service, geo_service, registry
from app.services.regional_service import CROP_MAP

NEED_SOIL = (
    "Please enter your Soil Health Card values, or select Low/Medium/High nutrient bands / soil type, "
    "or check 'Crops commonly grown in my area'."
)

# Model-scale mapping ONLY used when user explicitly selects Low/Medium/High or legacy soil-type fallback
LEVEL_VALUE = {
    "N": {"low": 14.0, "medium": 37.0, "high": 95.0},
    "P": {"low": 21.0, "medium": 51.0, "high": 75.0},
    "K": {"low": 18.0, "medium": 32.0, "high": 53.0},
}
RAIN_VALUE = {"low": 53.0, "medium": 95.0, "high": 160.0}

# Legacy compatibility rules for the 22-crop benchmark model fallback (NOT represented as measured data)
SOIL = {
    "red soil": {"N": "low", "P": "low", "K": "low", "ph": 6.0},
    "black soil (regur)": {"N": "low", "P": "low", "K": "high", "ph": 7.5},
    "alluvial soil": {"N": "low", "P": "medium", "K": "medium", "ph": 7.0},
    "sandy soil": {"N": "low", "P": "low", "K": "low", "ph": 6.5},
    "loamy soil": {"N": "medium", "P": "medium", "K": "medium", "ph": 6.8},
    "clay soil": {"N": "medium", "P": "medium", "K": "high", "ph": 7.2},
    "laterite soil": {"N": "low", "P": "low", "K": "low", "ph": 5.5},
}

# Official Soil Health Card (SHC) Rating Standards (Ministry of Agriculture, Govt. of India)
SHC_STANDARDS = {
    "N": {"low": 280.0, "high": 560.0, "unit": "kg/ha", "label": "Available Nitrogen (N)"},
    "P": {"low": 10.0, "high": 25.0, "unit": "kg/ha", "label": "Available Phosphorus (P)"},
    "K": {"low": 120.0, "high": 280.0, "unit": "kg/ha", "label": "Available Potassium (K)"},
    "oc": {"low": 0.50, "high": 0.75, "unit": "%", "label": "Organic Carbon (OC)"},
    "ec": {"normal": 1.0, "critical": 2.0, "saline": 4.0, "unit": "dS/m", "label": "Electrical Conductivity (EC)"},
}


@lru_cache(maxsize=1)
def _district_table() -> dict:
    """Optional real Soil Health Card levels per district (built by ml/importers/import_data.py shc)."""
    p = DATA_DIR / "district_soil.csv"
    if not p.exists():
        return {}
    try:
        d = pd.read_csv(p, dtype=str).fillna("")
    except Exception:
        return {}
    out = {}
    for r in d.to_dict("records"):
        st = (r.get("state") or "").strip().lower()
        di = (r.get("district") or "").strip().lower()
        if st and di and any(str(r.get(k, "")).strip() for k in ("n_level", "p_level", "k_level", "ph", "n_median")):
            out[(st, di)] = r
            loc = geo_service.resolve_location(r.get("state"), r.get("district"))
            if loc["matched"] and loc.get("district_matched"):
                out[(loc["state"].lower(), loc["district"].lower())] = r
    return out


def reload_soil_table() -> None:
    _district_table.cache_clear()


def _district_row(inp):
    st, di = (inp.get("state") or "").strip().lower(), (inp.get("district") or "").strip().lower()
    if not (st and di):
        return None
    tbl = _district_table()
    row = tbl.get((st, di))
    if row:
        return row
    loc = geo_service.resolve_location(inp.get("state"), inp.get("district"))
    if loc["matched"] and loc.get("district_matched"):
        return tbl.get((loc["state"].lower(), loc["district"].lower()))
    return None


def _lvl(x):
    x = (x or "").strip().lower()
    return x if x in ("low", "medium", "high") else None


def _district_level(inp, nut):
    row = _district_row(inp)
    return _lvl(row.get(nut.lower() + "_level")) if row else None


def _district_ph(inp):
    row = _district_row(inp)
    try:
        return float(row.get("ph")) if row and row.get("ph") else None
    except ValueError:
        return None


def fill_nutrients(inp: dict, with_ph: bool = False) -> tuple[dict, list]:
    """Fill missing N/P/K (and optionally pH) from Low/Medium/High band, verified district SHC, or legacy soil-type fallback."""
    out, est = dict(inp), []
    defaults = SOIL.get((inp.get("soil_type") or "").strip().lower())
    for nut in ("N", "P", "K"):
        if out.get(nut) is not None:
            continue
        level = _lvl(out.get(nut.lower() + "_level")) or _district_level(inp, nut) or (defaults[nut] if defaults else None)
        if level:
            out[nut] = LEVEL_VALUE[nut][level]
            est.append(nut)
    if with_ph and out.get("ph") is None:
        d_ph = _district_ph(inp)
        if d_ph is not None:
            out["ph"] = d_ph
            est.append("ph")
        elif defaults:
            out["ph"] = defaults["ph"]
            est.append("ph")
    return out, est


def fill_crop_inputs(inp: dict) -> tuple[dict, list]:
    """Crop recommendation input preparation with explicit provenance tracking."""
    out, est = fill_nutrients(inp, with_ph=True)
    if out.get("rainfall") is None and _lvl(out.get("water")):
        out["rainfall"] = RAIN_VALUE[_lvl(out["water"])]
        est.append("rainfall")
    if (out.get("irrigation") or "").strip().lower() == "irrigated" and (out.get("rainfall") is None or out["rainfall"] < RAIN_VALUE["medium"]):
        out["rainfall"] = RAIN_VALUE["medium"]
        if "rainfall" not in est:
            est.append("rainfall")
    return out, est


def rate_shc_nutrient(nut: str, value: float | None, scale: str = "shc_kg_ha") -> str | None:
    """Rate a soil nutrient using official SHC kg/ha brackets (or benchmark model scale when specified)."""
    if value is None:
        return None
    n = nut.upper()
    if n in ("N", "P", "K"):
        if scale == "shc_kg_ha":
            lo = SHC_STANDARDS[n]["low"]
            hi = SHC_STANDARDS[n]["high"]
        else:
            # Benchmark dataset scale (Crop_recommendation.csv)
            lo = LEVEL_VALUE[n]["low"] * 1.5
            hi = LEVEL_VALUE[n]["high"] * 0.75
        return "low" if value < lo else ("high" if value > hi else "medium")
    if nut.lower() == "oc":
        return "low" if value < 0.50 else ("high" if value > 0.75 else "medium")
    return None


def analyze_soil_health(inp: dict) -> dict:
    """Comprehensive Soil Health Intelligence Engine (Section 5).

    Supports both 'I have a Soil Health Card' and 'I don't know my soil values' without fabricating
    numeric NPK measurements from a broad soil type.
    """
    has_shc = bool(inp.get("has_soil_health_card"))
    state = inp.get("state")
    district = inp.get("district")
    soil_type = inp.get("soil_type")

    N = inp.get("N")
    P = inp.get("P")
    K = inp.get("K")
    ph = inp.get("ph")
    ec = inp.get("ec")
    oc = inp.get("organic_carbon")
    moisture = inp.get("soil_moisture")
    raw_micros = inp.get("micronutrients")
    micros = raw_micros if isinstance(raw_micros, dict) else {}
    micronutrient_note = raw_micros.strip() if isinstance(raw_micros, str) and raw_micros.strip() else None

    shc_row = _district_row({"state": state, "district": district})
    nutrient_scale = inp.get("nutrient_scale", "shc_kg_ha")

    provenance: dict[str, str] = {}
    values: dict[str, float | str | None] = {}
    ratings: dict[str, str] = {}
    deficiencies: list[dict] = []
    recommendations: list[str] = []

    # 1. Process farmer-entered / SHC measured values
    for field, key in (("N", "N"), ("P", "P"), ("K", "K"), ("ph", "ph"), ("ec", "ec"), ("organic_carbon", "oc"), ("soil_moisture", "moisture")):
        val = inp.get(field)
        if val is not None:
            values[key] = float(val)
            provenance[key] = "measured_shc" if has_shc else "user_entered"
        else:
            values[key] = None

    # 2. If farmer doesn't know soil values, use ONLY verified regional SHC dataset if available
    regional_source_used = False
    if not has_shc and shc_row:
        regional_source_used = True
        for nut in ("n", "p", "k"):
            U = nut.upper()
            if values[U] is None:
                med = shc_row.get(nut + "_median")
                lvl = _lvl(shc_row.get(nut + "_level"))
                if med not in (None, ""):
                    try:
                        values[U] = float(med)
                        provenance[U] = "government_dataset_estimate"
                    except ValueError:
                        pass
                if lvl:
                    ratings[U] = lvl
                    provenance.setdefault(U, "government_dataset_estimate")
        for extra_col, k_out in (("ph", "ph"), ("ec", "ec"), ("oc", "oc")):
            if values[k_out] is None and shc_row.get(extra_col) not in (None, ""):
                try:
                    values[k_out] = float(shc_row[extra_col])
                    provenance[k_out] = "government_dataset_estimate"
                except ValueError:
                    pass

    # 3. Also honor explicit Low/Medium/High bands if user entered SHC band labels
    for nut in ("N", "P", "K"):
        lvl = _lvl(inp.get(nut.lower() + "_level"))
        if lvl and nut not in ratings:
            ratings[nut] = lvl
            provenance.setdefault(nut, "user_band_selection")

    # 4. Compute SHC ratings & plain-language diagnostics
    for nut in ("N", "P", "K"):
        if values[nut] is not None:
            ratings[nut] = rate_shc_nutrient(nut, values[nut], nutrient_scale)
    if values["oc"] is not None:
        ratings["oc"] = rate_shc_nutrient("oc", values["oc"])

    if ratings.get("N") == "low":
        deficiencies.append({
            "parameter": "Nitrogen (N)",
            "severity": "deficient",
            "explanation": "Low Nitrogen slows vegetative leaf growth and causes older leaves to turn pale yellow.",
            "action": "Apply split nitrogen doses or incorporate legume crops / biofertilizers (Rhizobium, Azotobacter).",
        })
    if ratings.get("P") == "low":
        deficiencies.append({
            "parameter": "Phosphorus (P)",
            "severity": "deficient",
            "explanation": "Low Phosphorus restricts root development, tillering, and early crop establishment (purplish leaf tint).",
            "action": "Apply basal phosphatic fertilizer (DAP/SSP) near root zone and maintain soil pH 6.0–7.5.",
        })
    if ratings.get("K") == "low":
        deficiencies.append({
            "parameter": "Potassium (K)",
            "severity": "deficient",
            "explanation": "Low Potassium weakens stem strength, drought tolerance, and causes scorching along leaf margins.",
            "action": "Supplement Potash (MOP) per crop requirement and return potassium-rich crop residues.",
        })
    if values["ph"] is not None:
        p_val = values["ph"]
        if p_val < 5.5:
            ratings["ph"] = "strongly_acidic"
            deficiencies.append({
                "parameter": f"Soil pH ({p_val})",
                "severity": "acidic",
                "explanation": "Strongly acidic soil (< 5.5) locks up Phosphorus and Calcium and can cause Aluminium/Iron toxicity.",
                "action": "Consult your KVK/Agriculture Officer on agricultural lime (CaCO3) application before sowing.",
            })
        elif p_val < 6.0:
            ratings["ph"] = "slightly_acidic"
        elif p_val <= 7.5:
            ratings["ph"] = "neutral_optimal"
        elif p_val <= 8.5:
            ratings["ph"] = "moderately_alkaline"
            deficiencies.append({
                "parameter": f"Soil pH ({p_val})",
                "severity": "alkaline",
                "explanation": "Alkaline soil (> 7.5) reduces availability of Phosphorus, Zinc, and Iron.",
                "action": "Use organic manure, green manuring, and check Zinc/Iron micronutrient status.",
            })
        else:
            ratings["ph"] = "strongly_alkaline_sodic"
            deficiencies.append({
                "parameter": f"Soil pH ({p_val})",
                "severity": "critical",
                "explanation": "Strongly alkaline/sodic soil (> 8.5) impairs root uptake and soil structure.",
                "action": "Get an exchangeable sodium (ESP) & gypsum requirement test at a government soil lab.",
            })
    if values["ec"] is not None:
        e_val = values["ec"]
        if e_val <= 1.0:
            ratings["ec"] = "normal"
        elif e_val <= 2.0:
            ratings["ec"] = "slightly_saline"
            deficiencies.append({
                "parameter": f"EC Salinity ({e_val} dS/m)",
                "severity": "moderate",
                "explanation": "Slightly elevated soil salinity (1.0–2.0 dS/m) can reduce germination of sensitive pulses and vegetables.",
                "action": "Avoid excess chemical salts and ensure good drainage / pre-sowing leaching if irrigated.",
            })
        else:
            ratings["ec"] = "saline"
            deficiencies.append({
                "parameter": f"EC Salinity ({e_val} dS/m)",
                "severity": "critical",
                "explanation": f"High salinity (EC {e_val} dS/m > 2.0) restricts water uptake even when soil is moist.",
                "action": "Choose salt-tolerant crops/varieties (e.g. barley, cotton, pearl millet) and improve drainage.",
            })
    if ratings.get("oc") == "low":
        deficiencies.append({
            "parameter": f"Organic Carbon ({values['oc']}%)",
            "severity": "deficient",
            "explanation": "Organic carbon below 0.50% means poor soil moisture retention and weak microbial nutrient cycling.",
            "action": "Incorporate 5–10 tonnes/ha Farmyard Manure (FYM), vermicompost, or Sesbania/sunnhemp green manure.",
        })

    # Micronutrient flags (Zinc, Iron, Boron, Sulphur)
    micro_thresholds = {"Zn": 0.6, "Fe": 4.5, "B": 0.5, "S": 10.0, "Cu": 0.2, "Mn": 2.0}
    for mk, thresh in micro_thresholds.items():
        if mk in micros and micros[mk] is not None:
            mv = float(micros[mk])
            provenance[mk] = "measured_shc" if has_shc else "user_entered"
            if mv < thresh:
                ratings[mk] = "deficient"
                deficiencies.append({
                    "parameter": f"Micronutrient {mk} ({mv} ppm)",
                    "severity": "deficient",
                    "explanation": f"{mk} is below critical SHC threshold ({thresh} ppm), common in intensively cropped Indian soils.",
                    "action": f"Apply soil-test based {mk} amendment (e.g. Zinc Sulphate / Borax / Gypsum) per KVK advisory.",
                })
            else:
                ratings[mk] = "sufficient"

    measured_count = sum(1 for v in provenance.values() if v in ("measured_shc", "user_entered"))
    if not has_shc and not regional_source_used and measured_count == 0:
        confidence = "Low"
        recommendations.append(
            "No Soil Health Card measurements or regional district SHC records were available. "
            "GeoYield AI has NOT fabricated fake NPK numbers from your soil category. "
            "Visit your nearest Soil Testing Lab / KVK for a free Soil Health Card."
        )
    elif not has_shc and regional_source_used:
        confidence = "Moderate-Low (Regional Estimate)"
        recommendations.append(
            "Soil values shown are district-level Soil Health Card medians — individual farm plots vary significantly. "
            "Confirm with a plot-level soil test."
        )
    elif measured_count >= 4:
        confidence = "High (Lab / SHC Measured)"
    else:
        confidence = "Moderate (Partial Soil Inputs)"
        recommendations.append("Enter remaining parameters (pH, EC, OC, and NPK) from your Soil Health Card for complete diagnostics.")

    return {
        "has_soil_health_card": has_shc,
        "soil_type": soil_type,
        "location": {"state": state, "district": district},
        "regional_shc_available": bool(shc_row),
        "values": values,
        "ratings": ratings,
        "provenance": provenance,
        "deficiencies": deficiencies,
        "micronutrient_note": micronutrient_note,
        "confidence": confidence,
        "recommendations": recommendations,
        "shc_standards_reference": "Department of Agriculture & Farmers Welfare (soilhealth.dac.gov.in)",
    }


# ---------- yield: soil suitability (does not change the yield number) ----------
@lru_cache(maxsize=1)
def _reverse_crops() -> dict:
    rev = {}
    for code, names in CROP_MAP.items():
        for n in names or []:
            rev[n.strip().lower()] = code
    return rev


def yield_soil_check(inp: dict, lang: str = "en") -> dict | None:
    has_any = inp.get("soil_type") or any(inp.get(k) is not None or inp.get(k.lower() + "_level") for k in ("N", "P", "K"))
    if not has_any:
        return None
    vals, est = fill_nutrients(inp, with_ph=True)
    code = _reverse_crops().get((inp.get("crop") or "").strip().lower())
    profile = registry.crop_profile() or {}
    if not code or code not in profile:
        return {"available": False, "lines": [], "ok": False, "estimated": bool(est)}
    lang = norm(lang)
    lines, ok = [], True
    for f in ("N", "P", "K", "ph"):
        r, v = profile[code].get(f), vals.get(f)
        if not r or v is None:
            continue
        inside = r["p10"] <= v <= r["p90"]
        ok = ok and inside
        lines.append(t("crop_in" if inside else "crop_out", lang, name=t("f_" + f, lang), v=v, unit="",
                       crop=crop_name(code, lang), span=f"{r['p10']}-{r['p90']}"))
    return {"available": bool(lines), "lines": lines, "ok": ok and bool(lines), "estimated": bool(est)}


# ---------- crop problems (for the fertilizer check) ----------
def _kb():
    kb = json.loads((DATA_DIR / "symptoms.json").read_text(encoding="utf-8"))["conditions"]
    tr = json.loads((DATA_DIR / "symptoms_i18n.json").read_text(encoding="utf-8"))
    return kb, tr


def problem_list(lang: str = "en") -> list[dict]:
    kb, tr = _kb()
    lang = norm(lang)
    return [{"id": c["id"], "name": tr.get(lang, {}).get(c["id"], {}).get("name", c["name"]), "kind": c["kind"]} for c in kb]


GROUPS = {"nutrient": "nutrient", "disease": "disease", "disease/pest": "disease", "pest": "pest",
          "abiotic": "abiotic", "disease/abiotic": "abiotic"}
DEFICIENCY = {"n_def": "N", "p_def": "P", "k_def": "K"}


def problem_note(problem_id: str, res: dict, lang: str = "en") -> dict | None:
    kb, tr = _kb()
    lang = norm(lang)
    c = next((x for x in kb if x["id"] == problem_id), None)
    if not c:
        return None
    nut = DEFICIENCY.get(problem_id)
    npk = res.get("fertilizer_npk")
    missing = nut if (nut and npk and len(npk) == 3 and not npk["NPK".index(nut)]) else None
    return {"id": c["id"], "name": tr.get(lang, {}).get(c["id"], {}).get("name", c["name"]),
            "group": GROUPS.get(c["kind"], "disease"), "missing": missing}


@lru_cache(maxsize=1)
def _prod() -> pd.DataFrame:
    d = pd.read_csv(BASE_DIR / "ml" / "datasets" / "crop_production.csv",
                    usecols=["State_Name", "District_Name", "Season", "Crop", "Area"])
    for c in ("State_Name", "District_Name", "Season", "Crop"):
        d[c] = d[c].astype(str).str.strip()
    return d


def common_crops(state: str, district: str | None = None, season: str | None = None, limit: int = 8) -> dict:
    """Common crops grown in canonicalized district/state from unified DES records (with fallback to legacy CSV)."""
    hist = coverage_service.district_crop_history(state, district, season)
    if hist.get("crops"):
        ranked = sorted(
            ((k, v.get("total_area_ha", 0.0), v) for k, v in hist["crops"].items() if not k.lower().startswith("other")),
            key=lambda x: x[1],
            reverse=True,
        )
        return {
            "scope": hist["scope"],
            "state": hist.get("state", state),
            "district": hist.get("district", district),
            "crops": [x[0] for x in ranked[:limit]],
            "details": [
                {
                    "crop": x[0],
                    "total_area_ha": x[1],
                    "years": x[2].get("years"),
                    "mean_yield_t_ha": x[2].get("mean_yield_t_ha"),
                    "seasons": x[2].get("seasons"),
                }
                for x in ranked[:limit]
            ],
        }
    rows = _prod()
    rows = rows[rows.State_Name.str.lower() == state.strip().lower()]
    scope = "state"
    if district:
        dd = rows[rows.District_Name.str.lower() == district.strip().lower()]
        if not dd.empty:
            rows, scope = dd, "district"
    if season:
        ss = rows[rows.Season.str.lower().isin([season.strip().lower(), "whole year"])]
        if not ss.empty:
            rows = ss
    top = rows.groupby("Crop").Area.sum().sort_values(ascending=False)
    return {"scope": scope, "crops": [c for c in top.index if not c.lower().startswith("other")][:limit]}
