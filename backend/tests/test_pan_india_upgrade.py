"""Comprehensive Pan-India test suite validating all 11 upgrade requirements:
- Pan-India Geography (28 States + 8 UTs, district isolation, aliases, pre-bifurcation, gazette & import)
- Data Coverage Dashboard & Provenance
- Coordinate-Verified Climate Intelligence (Hyderabad != Haryana, coordinate rejection, offline fallback)
- Soil Health Card & 'Don't Know' non-fabrication rules
- Crop Recommendation Agronomic Validation, Provenance & OOD Insufficient-Evidence guard
- Unscaled Pan-India Yield (t/ha + P10/P90 bounds), ICAR Fertilizer Schedule, Itemized Profit + MSP, Pan-India Schemes.
"""
from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.database import db
from app.services import (
    agronomic_rules,
    climate_service,
    coverage_service,
    crop_service,
    fertilizer_service,
    geo_service,
    prices,
    profit_service,
    schemes_service,
    soil_service,
    yield_service,
)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "pan_india_test.db")
    monkeypatch.setattr("app.database.db.DB_PATH", tmp_path / "pan_india_test.db")
    monkeypatch.delenv("DATA_GOV_API_KEY", raising=False)
    from app.main import app

    with TestClient(app) as c:
        yield c


# 1. Pan-India Geography
def test_geography_has_all_28_states_and_8_uts():
    states = geo_service.list_states()
    assert sum(1 for s in states if s["type"] == "State") == 28
    assert sum(1 for s in states if s["type"] == "UT") == 8
    names = {s["name"] for s in states}
    assert {"Telangana", "Maharashtra", "Sikkim", "Delhi", "Ladakh", "Lakshadweep", "Dadra and Nagar Haveli and Daman and Diu"} <= names


def test_district_filtering_is_isolated_by_state_and_handles_aliases():
    tg = geo_service.list_districts("Telangana")
    tg_names = {d["name"] for d in tg["districts"]}
    assert "Hyderabad" in tg_names and "Nalgonda" in tg_names
    assert "Bengaluru Urban" not in tg_names and "Gurugram" not in tg_names

    # Spelling variation & pre-bifurcation historical mapping
    loc1 = geo_service.resolve_location("Haryana", "Gurgaon")
    assert loc1["state"] == "Haryana" and loc1["district"] == "Gurugram"
    loc2 = geo_service.resolve_location("Andhra Pradesh", "Warangal", allow_pre_bifurcation=True)
    assert loc2["state"] == "Telangana" and loc2["district"] == "Warangal"
    # Newly created gazette district support
    loc3 = geo_service.resolve_location("Rajasthan", "Balotra")
    assert loc3["matched"] and loc3["district_matched"] and loc3["district"] == "Balotra"


def test_geo_endpoints_work(client):
    r_states = client.get("/api/geo/states")
    assert r_states.status_code == 200
    assert r_states.json()["total_states"] == 28 and r_states.json()["total_uts"] == 8

    r_dist = client.get("/api/geo/districts", params={"state": "Ladakh"})
    assert r_dist.status_code == 200
    d_names = {d["name"] for d in r_dist.json()["districts"]}
    assert {"Leh", "Kargil"} <= d_names

    r_sub = client.get("/api/geo/subdistricts", params={"state": "Telangana", "district": "Nalgonda"})
    assert r_sub.status_code == 200 and r_sub.json()["available"] is True and len(r_sub.json()["subdistricts"]) > 0


# 2. Data Coverage Dashboard & Provenance
def test_coverage_reports_honest_regional_status(client):
    res = client.get("/api/coverage/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["summary"]["total_states_and_uts"] == 36
    assert data["summary"]["states_with_crop_records"] >= 35
    # Verify Sikkim & Delhi are now covered cleanly while Lakshadweep stays honestly Insufficient
    sikkim = client.get("/api/coverage/state/Sikkim").json()
    assert sikkim["state_summary"]["crop_records"] > 0
    lak = client.get("/api/coverage/district", params={"state": "Lakshadweep", "district": "Lakshadweep"}).json()
    assert lak["reliability_tier"] == "Insufficient data" and lak["crop_records"] == 0


# 3. Smart Climate Location Verification (Hyderabad != Haryana)
def test_climate_uses_target_coordinates_and_rejects_state_mismatch(monkeypatch):
    monkeypatch.setattr(
        climate_service,
        "fetch_historical_climate",
        lambda lat, lng, season=None, tolerance_km=90.0: {
            "status": "available",
            "selected_season": "Kharif",
            "selected_season_climate": {"seasonal_rainfall_mm": 640.0, "avg_temp_c": 27.5, "avg_humidity_pct": 74.0},
            "grid_coords": {"lat": lat, "lng": lng},
        },
    )
    monkeypatch.setattr(
        climate_service,
        "fetch_live_and_forecast",
        lambda lat, lng, tolerance_km=90.0: {
            "live": {"status": "available", "temperature_c": 29.0, "humidity_pct": 68.0, "rainfall_24h_mm": 0.0, "rainfall_30d_mm": 42.0},
            "forecast": {"status": "available", "expected_rainfall_mm": 12.0, "dry_spell_risk": "Low", "heat_stress_risk": "Low"},
        },
    )

    hyd = climate_service.get_climate_intelligence("Telangana", "Hyderabad", "Kharif")
    assert hyd["status"] == "ok"
    assert hyd["location"]["state"] == "Telangana" and hyd["location"]["district"] == "Hyderabad"
    assert 16.5 <= hyd["location"]["requested_lat"] <= 18.0 and 77.5 <= hyd["location"]["requested_lng"] <= 79.5

    # Supplying Haryana coordinates while Telangana is selected must fail validation cleanly
    bad = climate_service.get_climate_intelligence("Telangana", "Hyderabad", "Kharif", latitude=29.06, longitude=76.08)
    assert bad["status"] == "error" and "Telangana" in bad["error"]


def test_climate_handles_network_failure_without_wrong_state(monkeypatch):
    monkeypatch.setattr(climate_service, "_http_json", lambda url: (_ for _ in ()).throw(TimeoutError("network down")))
    monkeypatch.setattr(climate_service, "_cache_get", lambda *a, **k: None)
    out = climate_service.get_climate_intelligence("Kerala", "Thrissur", "Kharif")
    assert out["status"] == "ok"
    assert out["live"]["status"] == "unavailable"
    assert out["historical"]["status"] == "unavailable"
    assert out["location"]["state"] == "Kerala"


# 4. Soil Health Intelligence & Crop Recommendation + Agronomy + OOD
def test_soil_analyze_never_fabricates_fake_npk_numbers():
    res = soil_service.analyze_soil_health({
        "has_soil_health_card": False,
        "soil_type": "Black soil (Regur)",
        "state": "Maharashtra",
        "district": "Pune",
    })
    assert res["confidence"] == "Low"
    assert res["values"]["N"] is None and res["values"]["P"] is None and res["values"]["K"] is None
    assert "NOT fabricated" in " ".join(res["recommendations"])

    # Measured SHC inputs with micronutrient note string must work cleanly without crashing
    res2 = soil_service.analyze_soil_health({
        "has_soil_health_card": True,
        "N": 220, "P": 18, "K": 240, "ph": 6.6, "ec": 0.4, "organic_carbon": 0.42,
        "micronutrients": "Zn deficient",
    })
    assert res2["ratings"]["N"] == "low" and res2["ratings"]["oc"] == "low"
    assert res2["micronutrient_note"] == "Zn deficient"


def test_crop_agronomic_validation_ood_and_provenance(monkeypatch):
    monkeypatch.setattr(
        climate_service,
        "get_climate_intelligence",
        lambda *a, **k: {
            "status": "ok",
            "location": {"state": "Punjab", "district": "Ludhiana", "place_label": "Ludhiana, Punjab"},
            "historical": {"status": "available", "selected_season": "Rabi", "selected_season_climate": {"seasonal_rainfall_mm": 180.0}},
            "recommended_crop_climate": {"temperature_c": 18.0, "humidity_pct": 65.0, "monthly_avg_rainfall_mm": 45.0},
        },
    )
    # Missing temp/humidity -> auto-enriched via Climate Engine with explicit provenance
    res = crop_service.recommend({
        "state": "Punjab", "district": "Ludhiana", "season": "Rabi",
        "soil_type": "Alluvial soil", "has_soil_health_card": True,
        "N": 90, "P": 40, "K": 40, "ph": 7.1, "irrigation": "irrigated", "top_k": 4,
    })
    assert res["model_status"] == "trained"
    assert res["input_provenance"]["temperature"] == "weather_api"
    assert res["input_provenance"]["N"] == "measured"
    # Wheat should be evaluated in ICAR/DES regional alternatives for Rabi Punjab
    assert any("wheat" in c["crop"].lower() for c in res.get("regional_icardes_crops", []))

    # OOD / extreme inputs must trigger Insufficient Evidence guardrail
    ood_res = crop_service.recommend({
        "N": 290, "P": 250, "K": 390, "ph": 9.8, "ec": 9.5,
        "temperature": 51.0, "humidity": 12.0, "rainfall": 12.0,
    })
    assert ood_res["ood_detected"] is True
    assert ood_res["insufficient_evidence"] is True
    assert ood_res["insufficient_evidence_message"] == crop_service.INSUFFICIENT_MSG


# 5. Unscaled Yield, ICAR Fertilizer, Itemized Profit + MSP, Pan-India Schemes
def test_yield_has_no_167_scale_multiplier_and_has_quantile_bounds():
    res = yield_service.predict({
        "state": "Punjab", "district": "LUDHIANA", "season": "Rabi", "crop": "Wheat", "area_acres": 2.47105,
    })
    assert res["model_status"] == "trained"
    assert res["predicted_yield_t_ha"] > 2.5
    # Verify exact hectare<->acre ratio with no 1.67 distortion
    assert abs(res["predicted_yield_t_ha"] / yield_service.ACRES_PER_HECTARE - res["predicted_yield"]) < 0.01
    assert res["lower_bound_t_ha"] <= res["predicted_yield_t_ha"] <= res["upper_bound_t_ha"]
    assert res["historical_district_evidence"] is not None


def test_fertilizer_schedule_returns_icar_pop_and_split_stages(client):
    r = client.post("/api/fertilizer/recommend", json={
        "crop": "wheat", "season": "Rabi", "irrigation": "irrigated",
        "area": 2, "area_unit": "acre", "has_soil_health_card": True,
        "N": 200, "P": 18, "K": 180, "ph": 7.0,
    })
    assert r.status_code == 200
    d = r.json()
    assert d["soil_status"]["N"] == "low"
    assert d["carriers_per_acre_kg"]["urea_46_0_0"] > 0
    assert d["carriers_per_acre_kg"]["dap_18_46_0"] > 0
    assert len(d["split_schedule"]) >= 3
    assert "ICAR" in d["source_citation"]


def test_profit_itemized_costs_scenarios_and_non_guaranteed_msp():
    res = profit_service.compare({
        "state": "Telangana", "district": "Nalgonda", "season": "Kharif",
        "area": 2, "area_unit": "acre",
        "crops": ["Rice", "Maize"],
        "prices": {"Rice": 2400, "Maize": 2100},
        "default_cost_items": {
            "seeds": 2500, "fertilizers": 4000, "pesticides": 1500,
            "labour": 8000, "irrigation": 2000, "machinery": 3000,
            "harvesting": 3000, "transportation": 1000,
        },
    })
    rice = next(x for x in res["rows"] if x["crop"] == "Rice")
    assert rice["cost_per_unit"] == 25000.0
    assert rice["cost"] == 50000
    assert rice["break_even_price_rs_quintal"] == round(50000 / rice["production_quintals"], 1)
    assert set(rice["scenarios"].keys()) == {"worst", "base", "best"}
    assert rice["scenarios"]["worst"]["income"] < rice["scenarios"]["base"]["income"] < rice["scenarios"]["best"]["income"]
    assert rice["msp_reference"]["is_guaranteed_market_price"] is False


def test_schemes_pan_india_state_and_category_filtering(client):
    mh = client.get("/api/schemes", params={"state": "Maharashtra", "landholding_category": "small"}).json()
    assert any("Namo Shetkari" in s["name"] for s in mh["schemes"])
    assert any("PM-KISAN" in s["name"] for s in mh["schemes"])
    assert not any("Rythu Bharosa" in s["name"] for s in mh["schemes"])
    for s in mh["schemes"]:
        assert s.get("last_verified_date") and s.get("eligibility") and s.get("required_documents") is not None


def test_core_pan_india_api_routes_healthy(client):
    st = client.get("/api/status")
    assert st.status_code == 200
    body = st.json()
    assert body["pan_india_geography"]["total_states"] == 28
    assert body["pan_india_geography"]["total_uts"] == 8
    assert body["pan_india_geography"]["total_districts"] >= 770
    assert body["models"]["yield_prediction"]["status"] == "trained"

    ferts = client.get("/api/fertilizers")
    assert ferts.status_code == 200 and len(ferts.json()["icar_pop_crops"]) >= 30

    soil = client.post("/api/soil/analyze", json={"has_soil_health_card": False, "soil_type": "Red soil"})
    assert soil.status_code == 200 and soil.json()["confidence"] == "Low"
