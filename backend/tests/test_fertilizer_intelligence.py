"""Comprehensive test suite for GeoYield AI Enterprise Fertilizer Intelligence Engine."""
from __future__ import annotations

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.routes import api
from app.schemas.schemas import FertilizerRecommendIn
from app.services import fertilizer_service
from app.services.assistant import knowledge_qa
from app.services.fertilizer import inm, matching, scheduler, soil_intelligence


def test_1_telangana_irrigated_rice_karimnagar():
    """Scenario 1: Telangana irrigated rice with qualitative SHC ratings & 1 acre area."""
    res = fertilizer_service.recommend_schedule({
        "crop": "rice",
        "state": "Telangana",
        "district": "Karimnagar",
        "season": "Kharif",
        "irrigation": "irrigated",
        "cultivation_method": "transplanted",
        "soil_type": "Black soil",
        "ph": 7.2,
        "ec": 0.45,
        "organic_carbon": 0.60,
        "n_level": "low",
        "p_level": "medium",
        "k_level": "low",
        "area": 1.0,
        "area_unit": "acre",
    })
    assert res["status"] == "recommended"
    assert res["baseline_rdf_kg_ha"] == {"N": 120.0, "P2O5": 60.0, "K2O": 40.0}
    assert "PJTSAU" in res["source_citation"]
    assert res["evidence_classification"] == "Verified"

    # Low N -> 1.25x (150), Medium P -> 1.0x (60), Low K -> 1.25x (50)
    assert res["adjusted_nutrient_kg_ha"] == {"N": 150.0, "P2O5": 60.0, "K2O": 50.0}

    # Verify DAP 18% N credit deduction before Urea sizing
    dap_ha = 60.0 / 0.46  # ~130.4 kg/ha
    n_from_dap = dap_ha * 0.18  # ~23.48 kg/ha
    expected_urea_ha = (150.0 - n_from_dap) / 0.46  # ~275.05 kg/ha
    assert abs(res["carriers_per_hectare_kg"]["dap_18_46_0"] - round(dap_ha, 1)) <= 0.2
    assert abs(res["carriers_per_hectare_kg"]["urea_46_0_0"] - round(expected_urea_ha, 1)) <= 0.3


def test_2_rice_without_soil_test_info():
    """Scenario 2: Rice without SHC values or ratings retains baseline RDF and flags missing SHC."""
    res = fertilizer_service.recommend_schedule({
        "crop": "rice",
        "state": "Telangana",
        "irrigation": "irrigated",
        "area": 1.0,
        "area_unit": "acre",
    })
    assert res["status"] == "recommended"
    assert res["baseline_rdf_kg_ha"] == {"N": 120.0, "P2O5": 60.0, "K2O": 40.0}
    assert res["adjusted_nutrient_kg_ha"] == {"N": 120.0, "P2O5": 60.0, "K2O": 40.0}
    assert res["input_provenance"]["N"] == "unavailable"
    assert res["evidence_classification"] == "Partially verified"
    assert any("No Soil Health Card" in w for w in res["warnings"])


def test_3_rice_with_measured_npk_values():
    """Scenario 3: Measured elemental N, P, K values trigger SHC rating & oxide-safe adjustment."""
    # N=150 (low <280 -> 1.25x), P=35 (high >25 -> 0.75x), K=200 (medium 108-280 -> 1.0x)
    res = fertilizer_service.recommend_schedule({
        "crop": "rice",
        "state": "Telangana",
        "irrigation": "irrigated",
        "N": 150.0,
        "P": 35.0,
        "K": 200.0,
        "p_unit": "elemental_p_kg_ha",
        "k_unit": "elemental_k_kg_ha",
        "ph": 6.8,
        "area": 1.0,
        "area_unit": "hectare",
    })
    assert res["soil_status"] == {"N": "low", "P": "high", "K": "medium"}
    assert res["adjusted_nutrient_kg_ha"] == {"N": 150.0, "P2O5": 45.0, "K2O": 40.0}
    assert res["input_provenance"]["N"] == "measured"


def test_4_rice_active_tillering_with_basal_completed():
    """Scenario 4: Marking Basal as completed subtracts Basal nutrients from remaining due."""
    res = fertilizer_service.recommend_schedule({
        "crop": "rice",
        "state": "Telangana",
        "irrigation": "irrigated",
        "cultivation_method": "transplanted",
        "growth_stage": "Active Tillering",
        "completed_stages": ["Basal (at transplanting)"],
        "sowing_date": "2026-07-01",
        "area": 1.0,
        "area_unit": "hectare",
    })
    st = res["stage_tracking"]
    assert st["already_applied_kg_ha"]["P2O5"] == 60.0  # 100% P at basal
    assert st["remaining_nutrients_kg_ha"]["P2O5"] == 0.0
    assert st["already_applied_kg_ha"]["N"] > 0.0
    assert st["remaining_nutrients_kg_ha"]["N"] < 120.0
    assert st["remaining_carriers_kg_ha"]["dap"] == 0.0
    assert st["stages"][0]["completed"] is True
    assert st["stages"][0]["calendar_date"] == "2026-07-01"
    assert st["prior_stage_warning"] is None


def test_5_dap_vs_ssp_alternative_comparison():
    """Scenario 5: DAP vs SSP comparison correctly accounts for 18% N in DAP vs 0% N in SSP."""
    res = fertilizer_service.recommend_schedule({
        "crop": "rice",
        "state": "Telangana",
        "irrigation": "irrigated",
        "area": 1.0,
        "area_unit": "hectare",
    })
    plans = {p["plan_id"]: p for p in res["product_matching"]["all_plans"]}
    assert "dap_urea_mop" in plans
    assert "ssp_urea_mop" in plans

    dap_urea = next(r for r in plans["dap_urea_mop"]["products"] if r["product_id"] == "urea")["kg_per_hectare"]
    ssp_urea = next(r for r in plans["ssp_urea_mop"]["products"] if r["product_id"] == "urea")["kg_per_hectare"]
    # SSP supplies 0% N, so Urea in SSP plan must be higher than Urea in DAP plan
    assert ssp_urea > dap_urea
    # Both plans must meet target N=120, P2O5=60, K2O=40
    for pid in ("dap_urea_mop", "ssp_urea_mop"):
        sup = plans[pid]["supplied_kg_ha"]
        assert abs(sup["N"] - 120.0) <= 0.5
        assert abs(sup["P2O5"] - 60.0) <= 0.5
        assert abs(sup["K2O"] - 40.0) <= 0.5
    assert plans["ssp_urea_mop"]["secondary_nutrients_supplied_kg_ha"]["S"] > 0


def test_6_maize_distinct_from_rice():
    """Scenario 6: Maize Telangana irrigated uses its own 180:60:50 RDF, never rice RDF."""
    res = fertilizer_service.recommend_schedule({
        "crop": "maize",
        "state": "Telangana",
        "irrigation": "irrigated",
        "area": 1.0,
        "area_unit": "hectare",
    })
    assert res["status"] == "recommended"
    assert res["crop_key"] == "maize"
    assert res["baseline_rdf_kg_ha"] == {"N": 180.0, "P2O5": 60.0, "K2O": 50.0}


def test_7_punjab_wheat_state_specific_rdf():
    """Scenario 7: Punjab wheat resolves PAU Ludhiana 125:62.5:30 RDF."""
    res = fertilizer_service.recommend_schedule({
        "crop": "wheat",
        "state": "Punjab",
        "irrigation": "irrigated",
        "area": 1.0,
        "area_unit": "hectare",
    })
    assert res["status"] == "recommended"
    assert res["baseline_rdf_kg_ha"] == {"N": 125.0, "P2O5": 62.5, "K2O": 30.0}
    assert "PAU" in res["source_citation"]
    assert "State-level (Punjab)" in res["geographical_specificity"]


def test_8_cost_optimization_with_entered_prices():
    """Scenario 8: Local bag prices compute total farm cost and identify cheapest plan & savings."""
    res = fertilizer_service.recommend_schedule({
        "crop": "rice",
        "state": "Telangana",
        "irrigation": "irrigated",
        "area": 2.0,
        "area_unit": "hectare",
        "fertilizer_prices": {
            "urea": 266.5,
            "dap": 1350.0,
            "mop": 1700.0,
            "ssp": 450.0,
            "npk_20_20_0_13": 1400.0,
        },
    })
    pm = res["product_matching"]
    assert pm["cheapest_plan_id"] is not None
    assert pm["potential_savings_inr"] is not None
    assert pm["potential_savings_inr"] >= 0
    assert pm["primary_plan"]["cost"]["total_farm_cost_inr"] > 0


def test_area_conversions_and_bag_math():
    """Verify acre<->hectare conversion and separation of exact application vs whole-bag purchase."""
    res = fertilizer_service.recommend_schedule({
        "crop": "rice",
        "state": "Telangana",
        "irrigation": "irrigated",
        "area": 2.47105,
        "area_unit": "acre",
    })
    assert abs(res["area_hectares"] - 1.0) <= 0.01
    primary = res["product_matching"]["primary_plan"]
    for prod in primary["products"]:
        assert prod["purchased_kg"] == prod["bags_to_purchase"] * prod["bag_size_kg"]
        assert abs((prod["purchased_kg"] - prod["exact_application_farm_kg"]) - prod["approx_unused_kg"]) <= 0.2
        if prod["product_id"] == "urea":
            assert prod["bag_size_kg"] == 45.0
        else:
            assert prod["bag_size_kg"] == 50.0


def test_split_schedule_sums_reconcile_to_target():
    """Split stage nutrient amounts must reconcile cleanly to total seasonal target."""
    res = fertilizer_service.recommend_schedule({
        "crop": "rice",
        "state": "Telangana",
        "irrigation": "irrigated",
        "area": 1.0,
        "area_unit": "hectare",
    })
    stages = res["split_schedule"]
    n_sum = round(sum(s["kg_per_hectare"]["N"] for s in stages), 1)
    p_sum = round(sum(s["kg_per_hectare"]["P2O5"] for s in stages), 1)
    k_sum = round(sum(s["kg_per_hectare"]["K2O"] for s in stages), 1)
    assert n_sum == res["adjusted_nutrient_kg_ha"]["N"]
    assert p_sum == res["adjusted_nutrient_kg_ha"]["P2O5"]
    assert k_sum == res["adjusted_nutrient_kg_ha"]["K2O"]


def test_inm_organic_credits_with_50pct_cap():
    """INM credits deduct 1st-season mineralizable fraction only and cap at 50% substitution."""
    out = inm.compute_inm_credits(
        {"fym": 10.0, "unit_scope": "per_ha", "biofertilizers": ["azospirillum"]},
        area_ha=1.0,
        target_npk_ha={"N": 120.0, "P2O5": 60.0, "K2O": 40.0},
    )
    # 10 t/ha FYM: Total = 50 N, 25 P2O5, 50 K2O; 1st-season = 15 N, 12.5 P2O5, 35 K2O
    # K2O 35 > 50% of 40 (20), so K2O credit is capped at 20.0!
    assert out["total_organic_content_kg_ha"] == {"N": 50.0, "P2O5": 25.0, "K2O": 50.0}
    assert out["credited_reduction_kg_ha"] == {"N": 15.0, "P2O5": 12.5, "K2O": 20.0}
    assert out["inm_chemical_target_kg_ha"] == {"N": 105.0, "P2O5": 47.5, "K2O": 20.0}
    assert len(out["biofertilizer_notes"]) == 1


def test_micronutrient_and_soil_interaction_checks():
    """Deficient Zn/S/B and extreme pH/EC produce explicit advisory interactions without fabricating lime."""
    res = fertilizer_service.recommend_schedule({
        "crop": "rice",
        "state": "Telangana",
        "irrigation": "irrigated",
        "ph": 8.6,
        "ec": 4.5,
        "organic_carbon": 0.35,
        "secondary_nutrients": {"S": 7.0},
        "micronutrients": {"Zn": 0.4, "B": 0.3},
        "area": 1.0,
        "area_unit": "acre",
    })
    checks = {c["nutrient"]: c for c in res["soil_intelligence"]["secondary_and_micronutrient_checks"]}
    assert checks["S"]["status"] == "Deficient"
    assert checks["Zn"]["status"] == "Deficient"
    assert checks["B"]["status"] == "Deficient"
    topics = [ix["topic"] for ix in res["soil_intelligence"]["soil_fertilizer_interactions"]]
    assert any("Alkaline" in t for t in topics)
    assert any("Salinity" in t for t in topics)
    # S-deficient rice should automatically prefer SSP plan
    assert res["product_matching"]["primary_plan"]["plan_id"] == "ssp_urea_mop"


def test_invalid_inputs_and_api_endpoints():
    """Unsupported crops and invalid areas fail safely; parse-report requires confirmation."""
    with pytest.raises(HTTPException) as exc_info:
        api.fertilizer_recommend(FertilizerRecommendIn(crop="dragonfruit_mars", area=1.0))
    assert exc_info.value.status_code == 422

    with pytest.raises(ValidationError):
        FertilizerRecommendIn(crop="rice", area=-2.0)

    # Parse text SHC report
    sample_txt = b"Soil Health Card\nAvailable Nitrogen: 210 kg/ha\nAvailable Phosphorus: 18 kg/ha\nAvailable Potassium: 140 kg/ha\npH: 7.1\nEC: 0.42\nOC: 0.58\nZn: 0.45\n"
    body = soil_intelligence.parse_soil_report(sample_txt, "shc_sample.txt", "text/plain")
    assert body["requires_user_confirmation"] is True
    assert body["extracted"]["N"] == 210.0
    assert body["extracted"]["ph"] == 7.1

    # Image upload reports OCR unavailable transparently
    ocr_body = soil_intelligence.parse_soil_report(b"\xff\xd8\xff\xe0", "card.jpg", "image/jpeg")
    assert ocr_body["status"] == "ocr_unavailable"


def test_voice_assistant_fertilizer_qa():
    """Voice assistant knowledge QA answers DAP vs SSP and P vs P2O5 accurately."""
    ans1 = knowledge_qa.answer_general_question("what is the difference between dap vs ssp", "en")
    assert ans1 and "18%" in ans1 and "Sulphur" in ans1
    ans2 = knowledge_qa.answer_general_question("explain difference between p and p2o5", "en")
    assert ans2 and "2.291" in ans2
