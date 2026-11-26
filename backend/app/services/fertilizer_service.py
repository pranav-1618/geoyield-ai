"""Fertilizer Suitability Evaluation & ICAR/SAU Package-of-Practices Recommendation Engine.

Two complementary APIs:
1. evaluate(inp): Preserves rule-based suitability check of a farmer-chosen commercial grade
   against dataset soil profile percentiles (backward-compatible API contract).
2. recommend_schedule(inp): Produces reference-backed ICAR/SAU NPK Recommended Dose of Fertilizer
   (RDF), SHC soil-status adjustments (when soil test values are provided), practical fertilizer
   carrier quantities (Urea, DAP/SSP, MOP) per acre & per hectare, split application timing by
   crop growth stage, soil pH/EC/OC corrective warnings, calculation assumptions, and citations.
"""
from __future__ import annotations

import json
import math
from app.config import DATA_DIR
from app.i18n import crop_name, t
from app.services import registry, soil_service

NUTS = ["N", "P", "K"]


def _db() -> list[dict]:
    return json.loads((DATA_DIR / "fertilizers.json").read_text(encoding="utf-8"))["fertilizers"]


def list_fertilizers() -> list[dict]:
    return _db()


def _status(soil: float, rng: dict) -> str:
    return "low" if soil < rng["p10"] else "high" if soil > rng["p90"] else "adequate"


def evaluate(inp: dict) -> dict:
    lang = inp.get("lang", "en")
    nut = lambda n: t("n_" + n, lang)  # noqa: E731
    names = lambda ns: ", ".join(nut(n) for n in ns)  # noqa: E731
    profile = registry.crop_profile()
    crop = next((c for c in profile if c.lower() == inp["crop"].strip().lower()), None)
    if not crop:
        return {
            "verdict": "cannot_evaluate",
            "explanation": t("fert_cannot_crop", lang, crop=inp["crop"], list=", ".join(sorted(profile)) or "-"),
        }
    label = crop_name(crop, lang)
    fert = next((f for f in _db() if f["name"].lower() == inp["fertilizer"].strip().lower()), None)
    if fert:
        npk, source = fert["npk"], t("fert_src_db", lang)
    elif inp.get("custom_npk"):
        npk, source = inp["custom_npk"], t("fert_src_user", lang)
    else:
        return {"verdict": "cannot_evaluate", "explanation": t("fert_cannot_fert", lang, f=inp["fertilizer"])}
    missing = [n for n in NUTS if inp.get(n) is None]
    if missing:
        return {"verdict": "cannot_evaluate", "explanation": t("fert_cannot_soil", lang, list=", ".join(missing))}

    ranges = profile[crop]
    soil = {n: _status(inp[n], ranges[n]) for n in NUTS}
    supplies = {n: npk[i] > 0 for i, n in enumerate(NUTS)}
    needed = [n for n in NUTS if soil[n] == "low"]
    excess = [n for n in NUTS if soil[n] == "high"]
    covered = [n for n in needed if supplies[n]]
    harmful = [n for n in excess if supplies[n]]

    reasons = [
        t("fert_soil_line", lang, nut=nut(n), status=t("s_" + soil[n], lang), crop=label, lo=ranges[n]["p10"], hi=ranges[n]["p90"])
        for n in NUTS
    ]
    if not needed:
        verdict = "unsuitable"
        reasons.append(t("fert_none_needed", lang))
    elif harmful and len(harmful) >= len(covered):
        verdict = "unsuitable"
        reasons.append(t("fert_harmful", lang, list=names(harmful)))
    elif len(covered) == len(needed) and not harmful:
        verdict = "suitable"
        reasons.append(t("fert_covers", lang, list=names(covered)))
    elif covered:
        verdict = "potentially_suitable"
        missed = [n for n in needed if not supplies[n]]
        if missed:
            reasons.append(t("fert_missed", lang, list=names(missed)))
        if harmful:
            reasons.append(t("fert_also_high", lang, list=names(harmful)))
    else:
        verdict = "unsuitable"
        reasons.append(t("fert_missed", lang, list=names(needed)))

    ph_note = None
    if inp.get("ph") is not None:
        r = ranges["ph"]
        if not (r["p10"] <= inp["ph"] <= r["p90"]):
            ph_note = t("fert_ph", lang, ph=inp["ph"], crop=label, lo=r["p10"], hi=r["p90"])

    alt = None
    if verdict in ("unsuitable", "potentially_suitable") and needed:
        best, best_score = None, -1e9
        for f in _db():
            sup = {n: f["npk"][i] > 0 for i, n in enumerate(NUTS)}
            score = (
                sum(2 for n in needed if sup[n])
                - sum(3 for n in excess if sup[n])
                - sum(1 for n in NUTS if sup[n] and soil[n] == "adequate")
            )
            if score > best_score:
                best, best_score = f, score
        if best and best["name"] != (fert or {}).get("name") and best_score > 0:
            alt = {
                "fertilizer": best["name"],
                "npk": best["npk"],
                "why": t("fert_alt_why", lang, list=names([n for n in needed if best["npk"][NUTS.index(n)] > 0])),
            }

    return {
        "verdict": verdict,
        "crop": crop,
        "crop_label": label,
        "fertilizer": fert["name"] if fert else inp["fertilizer"],
        "fertilizer_npk": npk,
        "npk_source": source,
        "soil_status": soil,
        "reasons": reasons,
        "ph_note": ph_note,
        "alternative": alt,
        "guidance": [t("fert_g1", lang), t("fert_g2", lang)],
        "method": t("fert_method", lang),
    }


def _find_kb_crop(crop_str: str) -> tuple[str | None, dict | None]:
    kb = registry.agronomy_kb().get("crops", {})
    q = (crop_str or "").strip().lower()
    if q in kb:
        return q, kb[q]
    for k, v in kb.items():
        if v.get("display_name", "").lower() == q or v.get("ml_code", "") == q:
            return k, v
        if any(q == d.lower() for d in v.get("des_names", [])):
            return k, v
    # Fuzzy token match (e.g., "Rice (Paddy)" -> "rice")
    for k, v in kb.items():
        if k in q or q in k:
            return k, v
    return None, None


def recommend_schedule(inp: dict) -> dict:
    """Compute an ICAR/SAU-referenced fertilizer nutrient schedule and carrier plan."""
    crop_in = str(inp.get("crop") or "").strip()
    kb_key, kb_rule = _find_kb_crop(crop_in)
    if not kb_rule:
        return {
            "status": "unsupported_crop",
            "message": f"ICAR Package of Practices schedule not found for '{crop_in}'. Consult your local KVK / SAU manual for verified RDF.",
        }

    area = float(inp.get("area") or 1.0)
    area_unit = "hectare" if str(inp.get("area_unit") or "acre").lower().startswith("ha") or str(inp.get("area_unit") or "").lower() == "hectare" else "acre"
    area_ha = area if area_unit == "hectare" else area / 2.47105
    area_acres = area * 2.47105 if area_unit == "hectare" else area

    irrig_str = str(inp.get("irrigation") or "irrigated").strip().lower()
    regime = "rainfed" if "rainfed" in irrig_str else "irrigated"
    rdf_map = kb_rule.get("npk_rdf_kg_ha") or {}
    base_rdf = rdf_map.get(regime) or rdf_map.get("irrigated") or next(iter(rdf_map.values()))
    base_n, base_p, base_k = [float(x) for x in base_rdf]

    # Classify soil NPK status via Soil Health Card logic when available
    n_level = inp.get("n_level")
    p_level = inp.get("p_level")
    k_level = inp.get("k_level")
    if not n_level and inp.get("N") is not None:
        n_level = soil_service.rate_shc_nutrient("N", float(inp["N"]))
    if not p_level and inp.get("P") is not None:
        p_level = soil_service.rate_shc_nutrient("P", float(inp["P"]))
    if not k_level and inp.get("K") is not None:
        k_level = soil_service.rate_shc_nutrient("K", float(inp["K"]))

    # ICAR Soil-Test Based Fertilizer Adjustment Rule (+/-25% of general RDF for Low/High SHC class, preserving safe baseline floor)
    mult = {"low": 1.25, "medium": 1.00, "adequate": 1.00, "high": 0.75}
    assumptions = [
        f"Baseline Recommended Dose of Fertilizer (RDF) for {kb_rule['display_name']} ({regime}): N={base_n}, P2O5={base_p}, K2O={base_k} kg/ha ({kb_rule.get('reference', 'ICAR/SAU PoP')}).",
        "Area conversion factor: 1 hectare = 2.47105 acres.",
        "Standard ICAR SHC adjustment factor used when soil test ratings are known: Low=+25%, Medium=100% RDF, High=-25% (preventing excess luxury uptake or groundwater nitrate leaching).",
    ]

    def _adj(val: float, lvl: str | None, nut_name: str) -> tuple[float, str]:
        if not lvl:
            assumptions.append(f"Soil {nut_name} status not supplied: applied 100% of baseline RDF ({val} kg/ha).")
            return val, "unmeasured (baseline RDF)"
        l_norm = str(lvl).strip().lower()
        m = mult.get(l_norm, 1.0)
        assumptions.append(f"Soil {nut_name} rated '{l_norm}': multiplied baseline RDF ({val} kg/ha) by {m}x.")
        return round(val * m, 1), l_norm

    rec_n_ha, n_status = _adj(base_n, n_level, "Nitrogen (N)")
    rec_p_ha, p_status = _adj(base_p, p_level, "Phosphorus (P2O5)")
    rec_k_ha, k_status = _adj(base_k, k_level, "Potassium (K2O)")

    if inp.get("organic_carbon") is not None and float(inp["organic_carbon"]) >= 0.75:
        assumptions.append("Soil Organic Carbon >= 0.75% (High): basal nitrogen requirement slightly lowered in practice by applying bulky organic manure / FYM (~5-8 t/ha before last ploughing).")

    # Carrier conversion per hectare:
    # Step 1: Meet P2O5 using DAP (18-46-0 -> 18% N, 46% P2O5), which simultaneously contributes N_from_dap
    # Step 2: Meet K2O using MOP (0-0-60 -> 60% K2O)
    # Step 3: Meet remaining N (rec_n_ha - N_from_dap) using Urea (46-0-0 -> 46% N)
    dap_kg_ha = round(rec_p_ha / 0.46, 1) if rec_p_ha > 0 else 0.0
    n_from_dap = dap_kg_ha * 0.18
    rem_n_ha = max(0.0, rec_n_ha - n_from_dap)
    urea_kg_ha = round(rem_n_ha / 0.46, 1) if rem_n_ha > 0 else 0.0
    mop_kg_ha = round(rec_k_ha / 0.60, 1) if rec_k_ha > 0 else 0.0
    ssp_alt_kg_ha = round(rec_p_ha / 0.16, 1) if rec_p_ha > 0 else 0.0  # Alternative for sulfur-loving crops

    assumptions.append(
        "Carrier math: DAP (18-46-0) supplies P2O5 and starter N (18% N credit subtracted before sizing Urea 46-0-0); MOP (0-0-60) supplies K2O."
    )

    ha_to_acre = 1.0 / 2.47105
    stage_filter = str(inp.get("growth_stage") or "").strip().lower()
    splits_out = []
    for sp in kb_rule.get("split_schedule", []):
        nf = sp.get("N_pct", 0) / 100.0
        pf = sp.get("P_pct", 0) / 100.0
        kf = sp.get("K_pct", 0) / 100.0
        sp_n_ha = round(rec_n_ha * nf, 1)
        sp_p_ha = round(rec_p_ha * pf, 1)
        sp_k_ha = round(rec_k_ha * kf, 1)
        sp_dap_ha = round(sp_p_ha / 0.46, 1)
        sp_rem_n_ha = max(0.0, sp_n_ha - sp_dap_ha * 0.18)
        sp_urea_ha = round(sp_rem_n_ha / 0.46, 1)
        sp_mop_ha = round(sp_k_ha / 0.60, 1)
        is_current = bool(stage_filter and stage_filter in sp["stage"].lower())
        splits_out.append({
            "stage": sp["stage"],
            "is_requested_stage": is_current,
            "nutrient_share_pct": {"N": sp.get("N_pct", 0), "P": sp.get("P_pct", 0), "K": sp.get("K_pct", 0)},
            "kg_per_hectare": {"N": sp_n_ha, "P2O5": sp_p_ha, "K2O": sp_k_ha, "urea": sp_urea_ha, "dap": sp_dap_ha, "mop": sp_mop_ha},
            "kg_per_acre": {
                "N": round(sp_n_ha * ha_to_acre, 1),
                "P2O5": round(sp_p_ha * ha_to_acre, 1),
                "K2O": round(sp_k_ha * ha_to_acre, 1),
                "urea": round(sp_urea_ha * ha_to_acre, 1),
                "dap": round(sp_dap_ha * ha_to_acre, 1),
                "mop": round(sp_mop_ha * ha_to_acre, 1),
            },
        })

    warnings = []
    ph = inp.get("ph")
    if ph is not None:
        ph_v = float(ph)
        if ph_v < 5.5:
            warnings.append(f"Acidic soil (pH {ph_v}): Phosphorus availability drops sharply; discuss soil liming before basal application with your local KVK.")
        elif ph_v > 8.2:
            warnings.append(f"Alkaline/sodic soil (pH {ph_v}): Micronutrients (Zn, Fe) and P may get locked up; consider FYM/green manuring or gypsum as advised after soil testing.")
    ec = inp.get("ec")
    if ec is not None and float(ec) > kb_rule.get("ec_max_dsm", 4.0):
        warnings.append(f"Soil EC ({ec} dS/m) exceeds {kb_rule['display_name']} tolerance ({kb_rule.get('ec_max_dsm')} dS/m): avoid excess basal salt-index fertilizers; prefer split fertigation and drainage.")
    if not inp.get("has_soil_health_card") and not (inp.get("N") or inp.get("P") or inp.get("K")):
        warnings.append("No measured Soil Health Card (SHC) values supplied: this schedule uses the general state/ICAR RDF. Get a free SHC soil test to prevent over- or under-application.")
    if kb_rule.get("is_legume"):
        warnings.append(f"{kb_rule['display_name']} is a nitrogen-fixing legume: use Rhizobium seed inoculation and apply only the starter basal N dose.")

    return {
        "status": "recommended",
        "crop": kb_rule["display_name"],
        "crop_key": kb_key,
        "variety": inp.get("variety"),
        "season": inp.get("season"),
        "irrigation_regime": regime,
        "area_input": area,
        "area_unit": area_unit,
        "area_hectares": round(area_ha, 3),
        "area_acres": round(area_acres, 3),
        "soil_status": {"N": n_status, "P": p_status, "K": k_status},
        "baseline_rdf_kg_ha": {"N": base_n, "P2O5": base_p, "K2O": base_k},
        "adjusted_nutrient_kg_ha": {"N": rec_n_ha, "P2O5": rec_p_ha, "K2O": rec_k_ha},
        "adjusted_nutrient_kg_acre": {
            "N": round(rec_n_ha * ha_to_acre, 1),
            "P2O5": round(rec_p_ha * ha_to_acre, 1),
            "K2O": round(rec_k_ha * ha_to_acre, 1),
        },
        "carriers_per_hectare_kg": {"urea_46_0_0": urea_kg_ha, "dap_18_46_0": dap_kg_ha, "mop_0_0_60": mop_kg_ha},
        "carriers_per_acre_kg": {
            "urea_46_0_0": round(urea_kg_ha * ha_to_acre, 1),
            "dap_18_46_0": round(dap_kg_ha * ha_to_acre, 1),
            "mop_0_0_60": round(mop_kg_ha * ha_to_acre, 1),
        },
        "carriers_total_farm_kg": {
            "urea_46_0_0": round(urea_kg_ha * area_ha, 1),
            "dap_18_46_0": round(dap_kg_ha * area_ha, 1),
            "mop_0_0_60": round(mop_kg_ha * area_ha, 1),
        },
        "bags_50kg_total_farm": {
            "urea_bags": math.ceil((urea_kg_ha * area_ha) / 45.0) if urea_kg_ha > 0 else 0,  # 45kg standard Neem-coated Urea bag
            "dap_bags": math.ceil((dap_kg_ha * area_ha) / 50.0) if dap_kg_ha > 0 else 0,
            "mop_bags": math.ceil((mop_kg_ha * area_ha) / 50.0) if mop_kg_ha > 0 else 0,
        },
        "alternative_p_source": {
            "name": "SSP (0-16-0, also supplies 11% Sulphur + 18% Calcium)",
            "kg_per_hectare": ssp_alt_kg_ha,
            "kg_per_acre": round(ssp_alt_kg_ha * ha_to_acre, 1),
            "note": "If using SSP instead of DAP for oilseeds/pulses, replace DAP N credit with Urea as needed.",
        },
        "split_schedule": splits_out,
        "calculation_assumptions": assumptions,
        "warnings": warnings,
        "source_citation": kb_rule.get("reference", "ICAR / State Agricultural University Package of Practices"),
        "verification_note": "Verify exact variety & block-level schedule with your local KVK / Agriculture Officer before bulk purchase. Neem-coated Urea bag = 45 kg; DAP/MOP bag = 50 kg.",
    }
