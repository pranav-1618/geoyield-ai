"""Fertilizer Suitability Evaluation & Enterprise ICAR/SAU Fertilizer Intelligence Engine.

Preserves `evaluate()` for backward-compatible single-product checks and exposes the
upgraded `recommend_schedule()` powered by traceable regional RDF profiles, INM
organic credits, DAP/SSP/Complex carrier matching, stage-by-stage completion tracking,
soil-fertilizer interaction intelligence, and weather-aware timing advisories.
"""
from __future__ import annotations

import math
from typing import Any

from app.i18n import crop_name, t
from app.services import geo_service, registry, soil_service
from app.services.fertilizer import inm, knowledge, matching, scheduler, soil_intelligence, weather_advisory

NUTS = ["N", "P", "K"]


def list_fertilizers() -> list[dict]:
    return knowledge.list_fertilizers()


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
    fert = next((f for f in list_fertilizers() if f["name"].lower() == inp["fertilizer"].strip().lower()), None)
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
        for f in list_fertilizers():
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


def recommend_schedule(inp: dict) -> dict[str, Any]:
    """Compute an agronomically grounded, region-aware fertilizer intelligence plan."""
    crop_in = str(inp.get("crop") or "").strip()
    kb_key, kb_rule = knowledge.resolve_crop_key(crop_in)
    if not kb_rule or not kb_key:
        return {
            "status": "unsupported_crop",
            "evidence_classification": "Insufficient evidence",
            "message": (
                f"Verified crop- and region-specific recommendation unavailable for '{crop_in}'. "
                "Showing no official dosage until supporting evidence is found."
            ),
        }

    # Location canonicalization & granularity check
    loc = geo_service.resolve_location(inp.get("state"), inp.get("district"))
    canon_state = loc["state"] if loc.get("matched") else inp.get("state")
    canon_district = loc["district"] if loc.get("district_matched") else inp.get("district")

    area = float(inp.get("area") or 1.0)
    if area <= 0:
        return {"status": "invalid_input", "message": "Crop area must be greater than 0."}
    area_unit_in = str(inp.get("area_unit") or "acre").strip().lower()
    if area_unit_in in ("ha", "hectare", "hectares"):
        area_unit = "hectare"
        area_ha = area
        area_acres = area * 2.47105
    else:
        area_unit = "acre"
        area_acres = area
        area_ha = area / 2.47105

    irrig_str = str(inp.get("irrigation") or "irrigated").strip().lower()
    regime = "rainfed" if "rainfed" in irrig_str else "irrigated"
    cultivation_method = inp.get("cultivation_method")

    # Resolve regional/cultivation-system RDF
    rdf_lookup = knowledge.resolve_regional_rdf(
        crop_key=kb_key,
        state=canon_state,
        season=inp.get("season"),
        irrigation=regime,
        cultivation_method=cultivation_method,
    )
    if not rdf_lookup["found"] or not rdf_lookup["profile"]:
        return {
            "status": "unsupported_crop",
            "evidence_classification": "Insufficient evidence",
            "message": "Verified crop- and region-specific recommendation unavailable. Showing no official dosage until supporting evidence is found.",
        }

    prof = rdf_lookup["profile"]
    kb_meta = knowledge.kb_metadata()
    adj_policy = kb_meta.get("soil_test_adjustment_policy", {})
    base_n = float(prof["rdf_kg_ha"]["N"])
    base_p = float(prof["rdf_kg_ha"]["P2O5"])
    base_k = float(prof["rdf_kg_ha"]["K2O"])

    # Soil test inputs & provenance (elemental P/K vs oxide handling)
    has_shc = bool(inp.get("has_soil_health_card") or any(inp.get(k) is not None for k in ("N", "P", "K")))
    n_in = float(inp["N"]) if inp.get("N") is not None else None
    p_in = float(inp["P"]) if inp.get("P") is not None else None
    k_in = float(inp["K"]) if inp.get("K") is not None else None
    p_unit = str(inp.get("p_unit") or "elemental_p_kg_ha")
    k_unit = str(inp.get("k_unit") or "elemental_k_kg_ha")

    # Soil Health Card rating thresholds operate on available elemental N, P, K (kg/ha)
    p_elem_for_rating = (p_in / knowledge.P_TO_P2O5) if (p_in is not None and "p2o5" in p_unit.lower()) else p_in
    k_elem_for_rating = (k_in / knowledge.K_TO_K2O) if (k_in is not None and "k2o" in k_unit.lower()) else k_in

    n_level = inp.get("n_level") or (soil_service.rate_shc_nutrient("N", n_in) if n_in is not None else None)
    p_level = inp.get("p_level") or (soil_service.rate_shc_nutrient("P", p_elem_for_rating) if p_elem_for_rating is not None else None)
    k_level = inp.get("k_level") or (soil_service.rate_shc_nutrient("K", k_elem_for_rating) if k_elem_for_rating is not None else None)

    prov: dict[str, str] = {}
    for nut, raw_val, lvl_key in (("N", n_in, "n_level"), ("P", p_in, "p_level"), ("K", k_in, "k_level")):
        if raw_val is not None:
            prov[nut] = "measured"
        elif inp.get(lvl_key):
            prov[nut] = "qualitative_rating"
        else:
            prov[nut] = "unavailable"
    prov["ph"] = "measured" if inp.get("ph") is not None else "unavailable"
    prov["ec"] = "measured" if inp.get("ec") is not None else "unavailable"
    prov["oc"] = "measured" if inp.get("organic_carbon") is not None else "unavailable"
    prov["location"] = "user_entered" if (canon_state or canon_district) else "unavailable"

    # Soil-test adjustment with documented SHC policy
    mult_table = adj_policy.get("multipliers", {"low": 1.25, "medium": 1.0, "high": 0.75})
    assumptions = [
        f"Baseline RDF: N={base_n}, P2O5={base_p}, K2O={base_k} kg/ha from {prof['source_organization']} — {prof['document_title']} ({prof['publication_year']}).",
        f"Geographical resolution: {rdf_lookup['geographical_level']}.",
        f"Area conversion: {area} {area_unit}(s) = {round(area_acres, 3)} acres = {round(area_ha, 3)} hectares (1 ha = 2.47105 acres).",
        "Nutrient form distinction: SHC soil tests measure elemental available P & K (kg/ha), whereas RDF & fertilizer bags express phosphate as P2O5 (P × 2.291) and potash as K2O (K × 1.205).",
    ]

    def _adjust(base_val: float, lvl: str | None, label: str, p_tag: str) -> tuple[float, str, float]:
        if not lvl:
            assumptions.append(f"{label} status unavailable ({p_tag}): retained 100% baseline RDF ({base_val} kg/ha) without guessing.")
            return base_val, "unmeasured (baseline RDF)", 1.0
        l_norm = str(lvl).strip().lower()
        m = float(mult_table.get(l_norm, 1.0))
        adj = round(base_val * m, 1)
        assumptions.append(
            f"{label} rated '{l_norm}' ({p_tag}): applied {m}x factor per {adj_policy.get('source', 'SHC fallback guideline')} → {adj} kg/ha."
        )
        return adj, l_norm, m

    adj_n_ha, n_status, n_mult = _adjust(base_n, n_level, "Nitrogen (N)", prov["N"])
    adj_p_ha, p_status, p_mult = _adjust(base_p, p_level, "Phosphorus (P2O5)", prov["P"])
    adj_k_ha, k_status, k_mult = _adjust(base_k, k_level, "Potassium (K2O)", prov["K"])

    # Integrated Nutrient Management (organic nutrient credit deduction without double counting)
    chem_only_ha = {"N": adj_n_ha, "P2O5": adj_p_ha, "K2O": adj_k_ha}
    inm_res = inm.compute_inm_credits(inp.get("inm_inputs"), area_ha=area_ha, target_npk_ha=chem_only_ha)
    final_target_ha = inm_res["inm_chemical_target_kg_ha"] if inm_res["has_organic_inputs"] else chem_only_ha
    if inm_res["has_organic_inputs"] and any(v > 0 for v in inm_res["credited_reduction_kg_ha"].values()):
        cr = inm_res["credited_reduction_kg_ha"]
        assumptions.append(
            f"INM organic 1st-season credits applied: -{cr['N']} N, -{cr['P2O5']} P2O5, -{cr['K2O']} K2O kg/ha (preventing double-counting)."
        )

    # Soil & interaction intelligence
    soil_intel = soil_intelligence.interpret_soil_and_interactions(inp=inp, kb_rule=kb_rule, regime=regime)
    soil_s_low = any(
        c["nutrient"] == "S" and c["status"] == "Deficient"
        for c in soil_intel.get("secondary_and_micronutrient_checks", [])
    )

    # Commercial fertilizer matching & bag/cost optimization
    match_res = matching.match_fertilizer_plans(
        target_npk_ha=final_target_ha,
        area_ha=area_ha,
        area_acres=area_acres,
        crop_category=kb_rule.get("category"),
        soil_sulphur_low=soil_s_low,
        fertilizer_prices=inp.get("fertilizer_prices"),
    )
    primary_plan = match_res["primary_plan"]
    use_ssp = primary_plan["plan_id"] == "ssp_urea_mop"

    # Extract carrier totals cleanly (preserving legacy response keys!)
    def _prod_kg(plan: dict, pid: str, field: str) -> float:
        row = next((r for r in plan["products"] if r["product_id"] == pid), None)
        return float(row[field]) if row else 0.0

    ha_to_acre = matching.HA_TO_ACRE
    urea_ha = _prod_kg(primary_plan, "urea", "kg_per_hectare")
    dap_ha = _prod_kg(primary_plan, "dap", "kg_per_hectare")
    mop_ha = _prod_kg(primary_plan, "mop", "kg_per_hectare")
    ssp_ha = _prod_kg(primary_plan, "ssp", "kg_per_hectare")

    # If SSP was chosen primary (e.g. groundnut), still compute standard DAP metrics for backward-compatible keys
    dap_plan = next((p for p in match_res["all_plans"] if p["plan_id"] == "dap_urea_mop"), primary_plan)
    ssp_plan = next((p for p in match_res["all_plans"] if p["plan_id"] == "ssp_urea_mop"), None)

    # Split application schedule + stage completion tracking
    base_date = inp.get("transplanting_date") or inp.get("sowing_date")
    sched_res = scheduler.build_split_schedule(
        raw_splits=prof.get("split_schedule", []),
        target_npk_ha=final_target_ha,
        area_ha=area_ha,
        use_ssp=use_ssp,
        growth_stage=inp.get("growth_stage"),
        completed_stages=inp.get("completed_stages"),
        base_date_str=base_date,
    )

    # Weather-aware timing advisory
    wx_adv = weather_advisory.get_fertilizer_weather_advisory(
        state=canon_state,
        district=canon_district,
        latitude=inp.get("latitude"),
        longitude=inp.get("longitude"),
        season=inp.get("season"),
        irrigation=regime,
    )

    # Evidence classification (Verified | Partially verified | Provisional | Insufficient evidence)
    missing_info: list[str] = []
    if not canon_state:
        missing_info.append("State/District (using national fallback)")
    if not has_shc and not any(inp.get(k) for k in ("n_level", "p_level", "k_level")):
        missing_info.append("Soil Health Card N/P/K test values")
    if inp.get("ph") is None:
        missing_info.append("Soil pH")

    if prof.get("verification_status") == "Provisional" or rdf_lookup["is_provisional_fallback"]:
        evidence_cls = "Provisional"
    elif missing_info:
        evidence_cls = "Partially verified"
    else:
        evidence_cls = "Verified"

    # Build warnings without fabricating data
    warnings = list(wx_adv.get("warnings") or [])
    for ix in soil_intel.get("soil_fertilizer_interactions", []):
        warnings.append(f"{ix['topic']}: {ix['action']}")
    if sched_res.get("prior_stage_warning"):
        warnings.append(sched_res["prior_stage_warning"])
    if not has_shc and not any(inp.get(k) for k in ("n_level", "p_level", "k_level")):
        warnings.append("No Soil Health Card measurements or ratings supplied: schedule uses baseline RDF. Obtain a free SHC test from your KVK.")
    if kb_rule.get("is_legume"):
        warnings.append(f"{kb_rule['display_name']} is a nitrogen-fixing legume: use Rhizobium seed inoculation and avoid top-dressing extra Urea.")

    # Nutrient requirement breakdown table (Baseline -> Soil Status -> Adj -> INM -> Final -> Supplied -> Remaining)
    nutrient_breakdown = [
        {
            "nutrient": "Nitrogen (N)",
            "baseline_rdf_kg_ha": base_n,
            "soil_status": n_status,
            "provenance": prov["N"],
            "adjustment_factor": n_mult,
            "adjusted_before_inm_kg_ha": adj_n_ha,
            "organic_credit_kg_ha": inm_res["credited_reduction_kg_ha"]["N"] if inm_res["has_organic_inputs"] else 0.0,
            "final_target_kg_ha": final_target_ha["N"],
            "final_target_kg_acre": round(final_target_ha["N"] * ha_to_acre, 1),
            "supplied_by_fertilizers_kg_ha": primary_plan["supplied_kg_ha"]["N"],
            "already_applied_kg_ha": sched_res["already_applied_kg_ha"]["N"],
            "remaining_due_kg_ha": sched_res["remaining_nutrients_kg_ha"]["N"],
        },
        {
            "nutrient": "Phosphorus (P₂O₅)",
            "baseline_rdf_kg_ha": base_p,
            "soil_status": p_status,
            "provenance": prov["P"],
            "adjustment_factor": p_mult,
            "adjusted_before_inm_kg_ha": adj_p_ha,
            "organic_credit_kg_ha": inm_res["credited_reduction_kg_ha"]["P2O5"] if inm_res["has_organic_inputs"] else 0.0,
            "final_target_kg_ha": final_target_ha["P2O5"],
            "final_target_kg_acre": round(final_target_ha["P2O5"] * ha_to_acre, 1),
            "supplied_by_fertilizers_kg_ha": primary_plan["supplied_kg_ha"]["P2O5"],
            "already_applied_kg_ha": sched_res["already_applied_kg_ha"]["P2O5"],
            "remaining_due_kg_ha": sched_res["remaining_nutrients_kg_ha"]["P2O5"],
        },
        {
            "nutrient": "Potassium (K₂O)",
            "baseline_rdf_kg_ha": base_k,
            "soil_status": k_status,
            "provenance": prov["K"],
            "adjustment_factor": k_mult,
            "adjusted_before_inm_kg_ha": adj_k_ha,
            "organic_credit_kg_ha": inm_res["credited_reduction_kg_ha"]["K2O"] if inm_res["has_organic_inputs"] else 0.0,
            "final_target_kg_ha": final_target_ha["K2O"],
            "final_target_kg_acre": round(final_target_ha["K2O"] * ha_to_acre, 1),
            "supplied_by_fertilizers_kg_ha": primary_plan["supplied_kg_ha"]["K2O"],
            "already_applied_kg_ha": sched_res["already_applied_kg_ha"]["K2O"],
            "remaining_due_kg_ha": sched_res["remaining_nutrients_kg_ha"]["K2O"],
        },
    ]

    return {
        "status": "recommended",
        "crop": kb_rule["display_name"],
        "crop_key": kb_key,
        "crop_category": kb_rule.get("category"),
        "variety": inp.get("variety") or prof.get("variety_group"),
        "location": {
            "state": canon_state,
            "district": canon_district,
            "subdistrict": inp.get("subdistrict"),
            "village": inp.get("village"),
        },
        "geographical_specificity": rdf_lookup["geographical_level"],
        "season": inp.get("season") or prof.get("season"),
        "irrigation_regime": regime,
        "cultivation_method": cultivation_method or prof.get("cultivation_method"),
        "growth_stage": inp.get("growth_stage"),
        "area_input": area,
        "area_unit": area_unit,
        "area_hectares": round(area_ha, 3),
        "area_acres": round(area_acres, 3),
        "evidence_classification": evidence_cls,
        "missing_information": missing_info,
        "input_provenance": prov,
        "soil_status": {"N": n_status, "P": p_status, "K": k_status},
        "baseline_rdf_kg_ha": {"N": base_n, "P2O5": base_p, "K2O": base_k},
        "adjusted_nutrient_kg_ha": dict(final_target_ha),
        "adjusted_nutrient_kg_acre": {
            "N": round(final_target_ha["N"] * ha_to_acre, 1),
            "P2O5": round(final_target_ha["P2O5"] * ha_to_acre, 1),
            "K2O": round(final_target_ha["K2O"] * ha_to_acre, 1),
        },
        "nutrient_breakdown": nutrient_breakdown,
        "product_matching": match_res,
        "inm_comparison": inm_res,
        "stage_tracking": sched_res,
        "soil_intelligence": soil_intel,
        "weather_advisory": wx_adv,
        # Backward-compatible carrier fields (always consistent with DAP plan / primary plan)
        "carriers_per_hectare_kg": {
            "urea_46_0_0": _prod_kg(dap_plan, "urea", "kg_per_hectare") if not use_ssp else urea_ha,
            "dap_18_46_0": _prod_kg(dap_plan, "dap", "kg_per_hectare"),
            "mop_0_0_60": _prod_kg(primary_plan, "mop", "kg_per_hectare"),
            "ssp_0_16_0": ssp_ha,
        },
        "carriers_per_acre_kg": {
            "urea_46_0_0": _prod_kg(dap_plan, "urea", "kg_per_acre") if not use_ssp else _prod_kg(primary_plan, "urea", "kg_per_acre"),
            "dap_18_46_0": _prod_kg(dap_plan, "dap", "kg_per_acre"),
            "mop_0_0_60": _prod_kg(primary_plan, "mop", "kg_per_acre"),
            "ssp_0_16_0": _prod_kg(primary_plan, "ssp", "kg_per_acre"),
        },
        "carriers_total_farm_kg": {
            "urea_46_0_0": _prod_kg(dap_plan, "urea", "exact_application_farm_kg") if not use_ssp else _prod_kg(primary_plan, "urea", "exact_application_farm_kg"),
            "dap_18_46_0": _prod_kg(dap_plan, "dap", "exact_application_farm_kg"),
            "mop_0_0_60": _prod_kg(primary_plan, "mop", "exact_application_farm_kg"),
        },
        "bags_50kg_total_farm": {
            "urea_bags": next((r["bags_to_purchase"] for r in (primary_plan if use_ssp else dap_plan)["products"] if r["product_id"] == "urea"), 0),
            "dap_bags": next((r["bags_to_purchase"] for r in dap_plan["products"] if r["product_id"] == "dap"), 0),
            "mop_bags": next((r["bags_to_purchase"] for r in primary_plan["products"] if r["product_id"] == "mop"), 0),
        },
        "alternative_p_source": {
            "name": "SSP (0-16-0, also supplies 11% Sulphur + 18% Calcium)",
            "kg_per_hectare": _prod_kg(ssp_plan, "ssp", "kg_per_hectare") if ssp_plan else 0.0,
            "kg_per_acre": _prod_kg(ssp_plan, "ssp", "kg_per_acre") if ssp_plan else 0.0,
            "urea_with_ssp_kg_acre": _prod_kg(ssp_plan, "urea", "kg_per_acre") if ssp_plan else 0.0,
            "note": ssp_plan["rationale"] if ssp_plan else "Not required when P2O5 target is 0.",
        },
        "split_schedule": sched_res["stages"],
        "calculation_assumptions": assumptions,
        "warnings": list(dict.fromkeys(warnings)),
        "source_citation": f"{prof['source_organization']} — {prof['document_title']} ({prof['publication_year']})",
        "source_metadata": {
            "source_organization": prof["source_organization"],
            "document_title": prof["document_title"],
            "publication_year": prof["publication_year"],
            "page_table_ref": prof["page_table_ref"],
            "source_url": prof["source_url"],
            "applicability_conditions": prof["applicability_conditions"],
            "verification_status": prof["verification_status"],
            "last_reviewed": prof["last_reviewed"],
            "rdf_kb_version": kb_meta["rdf_kb_version"],
            "fertilizers_kb_version": kb_meta["fertilizers_kb_version"],
        },
        "verification_note": (
            "Purchase whole commercial bags as shown, but apply ONLY the exact calculated kg dose. "
            "Neem-coated Urea = 45 kg/bag; DAP/MOP/SSP/NPK complexes = 50 kg/bag. Confirm block-level recommendations with your local KVK."
        ),
    }
