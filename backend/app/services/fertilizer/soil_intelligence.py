"""Precision Soil Nutrient Interpretation, Soil-Fertilizer Interactions & Soil Report Extraction.

Uses official Soil Health Card (SHC) thresholds (Dept. of Agriculture & Farmers Welfare)
for N, P, K, OC, pH, EC, Sulphur, Calcium, Magnesium, Zinc, Boron, Iron, Manganese, Copper.
Supports structured/text/CSV/JSON report parsing with mandatory user confirmation before applying.
"""
from __future__ import annotations

import re
from typing import Any

from app.services import soil_service

MICRO_THRESHOLDS = {
    "S": {"critical": 10.0, "unit": "ppm (mg/kg)", "label": "Available Sulphur (S)", "amendment": "Use SSP (11% S), Ammonium Sulphate (24% S), or Gypsum (CaSO4·2H2O) per soil lab advice."},
    "Zn": {"critical": 0.6, "unit": "ppm (DTPA)", "label": "Available Zinc (Zn)", "amendment": "Soil-apply Zinc Sulphate Heptahydrate (21% Zn) separately from DAP, or 0.5% ZnSO4 foliar spray if standing deficiency appears (confirm dose with KVK)."},
    "B": {"critical": 0.5, "unit": "ppm (Hot-water)", "label": "Available Boron (B)", "amendment": "Apply Borax only at KVK-recommended soil-test rate; narrow margin between deficiency and toxicity."},
    "Fe": {"critical": 4.5, "unit": "ppm (DTPA)", "label": "Available Iron (Fe)", "amendment": "In calcareous/alkaline or aerobic DSR soils showing chlorosis, apply organic matter + foliar FeSO4 (0.5% + citric acid) per SAU guidance."},
    "Mn": {"critical": 2.0, "unit": "ppm (DTPA)", "label": "Available Manganese (Mn)", "amendment": "Monitor coarse alkaline soils after rice; foliar MnSO4 if confirmed by lab test."},
    "Cu": {"critical": 0.2, "unit": "ppm (DTPA)", "label": "Available Copper (Cu)", "amendment": "Correct only if confirmed deficient by laboratory analysis."},
}


def interpret_soil_and_interactions(
    *,
    inp: dict[str, Any],
    kb_rule: dict[str, Any],
    regime: str,
) -> dict[str, Any]:
    """Build detailed SHC nutrient interpretation & crop-aware soil-fertilizer interactions."""
    base_analysis = soil_service.analyze_soil_health(inp)
    interactions: list[dict[str, str]] = []
    checks: list[dict[str, Any]] = []

    ph = inp.get("ph")
    ec = inp.get("ec")
    oc = inp.get("organic_carbon")
    soil_type = str(inp.get("soil_type") or "").strip()
    crop_name = kb_rule.get("display_name", "the crop")

    # 1. pH interpretation & nutrient lock-up interaction (advisory only - never invents lime tonnage)
    if ph is not None:
        ph_v = float(ph)
        p_min, p_opt_lo, p_opt_hi, p_max = kb_rule.get("ph_range", [5.5, 6.0, 7.5, 8.5])
        if ph_v < 5.5:
            st = "Acidic (< 5.5)"
            imp = "Phosphorus gets fixed by Aluminium/Iron oxides; Molybdenum and Calcium drop."
            act = "Get a soil-lab Lime Requirement (LR) test before basal P application (note: pH warns on efficiency; it does not alter RDF automatically)."
            interactions.append({"topic": "Acidic Soil pH Interaction", "impact": imp, "action": act, "affects_calculated_dose": "Advisory warning only (consult KVK for LR)"})
        elif ph_v > 8.2:
            st = "Alkaline / Sodic (> 8.2)"
            imp = "Phosphorus precipitates with Calcium; Zinc and Iron availability drop sharply, and Urea volatilization rises."
            act = "Incorporate Urea/DAP into soil rather than surface broadcasting; apply FYM/green manure and test for ESP/gypsum."
            interactions.append({"topic": "Alkaline Soil & Urea Volatilization", "impact": imp, "action": act, "affects_calculated_dose": "Advisory warning only (source/placement guidance)"})
        elif p_opt_lo <= ph_v <= p_opt_hi:
            st = f"Optimal ({p_opt_lo}–{p_opt_hi})"
            imp = "Maximal availability of applied N, P, and K."
            act = "Maintain neutral buffering with organic matter."
        else:
            st = f"Viable but outside crop optimum ({p_opt_lo}–{p_opt_hi})"
            imp = "Moderate nutrient availability."
            act = "Monitor crop establishment."
        checks.append({"parameter": "Soil pH", "value": ph_v, "threshold": f"Crop optimum {p_opt_lo}–{p_opt_hi}", "status": st, "impact": imp, "action": act, "source": kb_rule.get("reference", "ICAR/SHC")})

    # 2. Salinity EC
    if ec is not None:
        ec_v = float(ec)
        ec_max = float(kb_rule.get("ec_max_dsm", 4.0))
        if ec_v > ec_max:
            imp = f"EC {ec_v} dS/m exceeds {crop_name} tolerance ({ec_max} dS/m); osmotic stress impairs root nutrient uptake."
            act = "Avoid high-salt-index single basal doses (especially concentrated MOP near seed); split doses & leach salts if drainage allows."
            interactions.append({"topic": "Salinity-Fertilizer Salt Index", "impact": imp, "action": act, "affects_calculated_dose": "Advisory warning on splitting & placement"})
            checks.append({"parameter": "Electrical Conductivity (EC)", "value": f"{ec_v} dS/m", "threshold": f"<= {ec_max} dS/m for {crop_name}", "status": "Exceeds Crop Tolerance", "impact": imp, "action": act, "source": kb_rule.get("reference", "FAO/ICAR")})
        else:
            checks.append({"parameter": "Electrical Conductivity (EC)", "value": f"{ec_v} dS/m", "threshold": f"<= {ec_max} dS/m", "status": "Normal / Tolerable", "impact": "No salt barrier to nutrient uptake.", "action": "Standard application safe.", "source": "SHC Standards"})

    # 3. Organic Carbon
    if oc is not None:
        oc_v = float(oc)
        if oc_v < 0.50:
            imp = "Low Organic Carbon (< 0.50%) reduces cation exchange capacity (CEC) and microbial N mineralization."
            act = "Incorporate FYM/compost or green manure before sowing to improve nutrient retention."
            st = "Low (< 0.50%)"
        elif oc_v <= 0.75:
            imp = "Medium Organic Carbon (0.50–0.75%) provides moderate soil fertility buffering."
            act = "Maintain organic residue recycling."
            st = "Medium (0.50–0.75%)"
        else:
            imp = "High Organic Carbon (> 0.75%) supports soil biological fertility and moisture holding."
            act = "Continue organic recycling; combine with INM calculator if applying FYM."
            st = "High (> 0.75%)"
        interactions.append({"topic": "Organic Carbon & Soil Fertility", "impact": imp, "action": act, "affects_calculated_dose": "Advisory (numeric reduction applies only when explicit INM manure quantities are entered)"})
        checks.append({"parameter": "Organic Carbon (OC)", "value": f"{oc_v}%", "threshold": "Low <0.50%, High >0.75%", "status": st, "impact": imp, "action": act, "source": "SHC Guidelines (soilhealth.dac.gov.in)"})

    # 4. Crop-context Nitrogen splitting & irrigation leaching interaction
    if float(kb_rule.get("npk_rdf_kg_ha", {}).get(regime, [0])[0]) >= 80:
        if "sandy" in soil_type.lower() or regime == "irrigated":
            interactions.append({
                "topic": "Leaching & Split Nitrogen Efficiency",
                "impact": f"{'Sandy/light-textured soil and irrigation' if 'sandy' in soil_type.lower() else 'Irrigated fields'} lose mobile nitrate-N rapidly if Urea is applied all at once; waterlogging also causes denitrification.",
                "action": "Follow the 3–4 stage split schedule strictly; drain standing water before Urea top-dressing in rice and re-irrigate after 24–36 hours.",
                "affects_calculated_dose": "Governs split timing & placement",
            })

    # 5. Secondary & Micronutrients (S, Ca, Mg, Zn, B, Fe, Mn, Cu)
    sec_in = inp.get("secondary_nutrients") if isinstance(inp.get("secondary_nutrients"), dict) else {}
    mic_in = inp.get("micronutrients") if isinstance(inp.get("micronutrients"), dict) else {}
    combined_micros = {**sec_in, **mic_in}
    micro_flags = []
    for mk, meta in MICRO_THRESHOLDS.items():
        raw_v = combined_micros.get(mk) or combined_micros.get(mk.lower())
        if raw_v in (None, ""):
            continue
        mv = float(raw_v)
        is_def = mv < meta["critical"]
        micro_flags.append({
            "nutrient": mk,
            "label": meta["label"],
            "value": mv,
            "unit": meta["unit"],
            "critical_threshold": meta["critical"],
            "status": "Deficient" if is_def else "Sufficient",
            "action": meta["amendment"] if is_def else "Sufficient; no corrective micronutrient needed.",
        })

    return {
        "shc_summary": base_analysis,
        "parameter_checks": checks,
        "secondary_and_micronutrient_checks": micro_flags,
        "soil_fertilizer_interactions": interactions,
    }


def parse_soil_report(content_bytes: bytes, filename: str, content_type: str | None = None) -> dict[str, Any]:
    """Parse uploaded Soil Health Card / lab soil report text/CSV/JSON cleanly.

    Returns extracted numeric values with units and ALWAYS sets `requires_user_confirmation=True`
    so the farmer reviews and confirms values before any recommendation runs.
    """
    ext = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""
    if ext in ("png", "jpg", "jpeg", "webp") or (content_type or "").startswith("image/"):
        return {
            "status": "ocr_unavailable",
            "requires_user_confirmation": True,
            "extracted": {},
            "message": (
                "Image OCR (Tesseract/Vision OCR) is not installed on this local server. "
                "Please enter your Soil Health Card numbers directly or upload a text/CSV Soil Health Card export."
            ),
        }
    if ext == "pdf" or content_type == "application/pdf":
        # Extract readable ASCII/UTF-8 tokens if PDF contains uncompressed text streams, otherwise inform clearly
        text = content_bytes.decode("latin-1", errors="ignore")
    else:
        text = content_bytes.decode("utf-8", errors="ignore")

    extracted: dict[str, Any] = {}
    patterns = {
        "N": r"(?:available\s*nitrogen|nitrogen|\bN\b)\s*[:=\-]?\s*(\d{1,4}(?:\.\d+)?)\s*(kg/ha)?",
        "P": r"(?:available\s*phosphorus|phosphorus|\bP\b)\s*[:=\-]?\s*(\d{1,3}(?:\.\d+)?)\s*(kg/ha)?",
        "K": r"(?:available\s*potassium|potassium|\bK\b)\s*[:=\-]?\s*(\d{1,4}(?:\.\d+)?)\s*(kg/ha)?",
        "ph": r"(?:soil\s*pH|\bpH\b)\s*[:=\-]?\s*(\d{1,2}(?:\.\d+)?)",
        "ec": r"(?:\bEC\b|electrical\s*conductivity)\s*[:=\-]?\s*(\d{1,2}(?:\.\d+)?)",
        "organic_carbon": r"(?:organic\s*carbon|\bOC\b)\s*[:=\-]?\s*(\d(?:\.\d+)?)",
        "S": r"(?:sulphur|sulfur|\bS\b)\s*[:=\-]?\s*(\d{1,3}(?:\.\d+)?)",
        "Zn": r"(?:zinc|\bZn\b)\s*[:=\-]?\s*(\d{1,2}(?:\.\d+)?)",
        "B": r"(?:boron|\bB\b)\s*[:=\-]?\s*(\d{1,2}(?:\.\d+)?)",
    }
    for k, pat in patterns.items():
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            extracted[k] = float(m.group(1))

    m_date = re.search(r"(?:test\s*date|sample\s*date|date)\s*[:=\-]?\s*(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})", text, flags=re.IGNORECASE)
    if m_date:
        extracted["soil_test_date"] = m_date.group(1)

    if not extracted:
        return {
            "status": "no_values_found",
            "requires_user_confirmation": True,
            "extracted": {},
            "message": "Could not extract clear Soil Health Card numbers from this file (scanned PDF/image requires OCR). Please enter values manually.",
        }

    return {
        "status": "extracted_pending_confirmation",
        "requires_user_confirmation": True,
        "extracted": extracted,
        "unit_assumption": "kg/ha for N/P/K, dS/m for EC, % for OC, ppm for S/Zn/B (verify against your lab sheet before applying).",
        "message": f"Extracted {len(extracted)} field(s) from {filename}. Please review and confirm values & units before applying.",
    }
