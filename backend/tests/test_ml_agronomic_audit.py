"""Rigorous tests for the ML & Agronomic Validation Upgrade (Sections 1–9)."""
from __future__ import annotations

import json
from pathlib import Path

from app.services import agronomic_rules, climate_service, crop_service, soil_service


def test_rainfall_period_consistency_and_no_95mm_leak(monkeypatch):
    """30d observed, seasonal normal, 16d forecast, and ML irrigation proxy must stay strictly separate."""
    fake_climate = {
        "status": "ok",
        "location": {
            "state": "Telangana",
            "district": "Hyderabad",
            "requested_lat": 17.391,
            "requested_lng": 78.471,
            "precision": "district_centroid",
            "tolerance_km": 90.0,
            "place_label": "Hyderabad, Telangana",
        },
        "historical": {
            "status": "available",
            "source": "NASA POWER Agroclimatology (AG) Climatology Normals",
            "retrieved_at": "2026-11-27T00:00:00+00:00",
            "selected_season": "Rabi",
            "selected_season_climate": {
                "seasonal_rainfall_mm": 48.9,
                "monthly_avg_rainfall_mm": 9.8,
                "avg_temp_c": 24.5,
                "avg_humidity_pct": 58.0,
            },
        },
        "live": {
            "status": "available",
            "source": "Open-Meteo Current Observations",
            "retrieved_at": "2026-11-27T00:00:00+00:00",
            "temperature_c": 25.0,
            "humidity_pct": 55.0,
            "rainfall_30d_mm": 7.4,
        },
        "forecast": {
            "status": "available",
            "source": "Open-Meteo 16-Day Weather Forecast (NWP Ensemble)",
            "retrieved_at": "2026-11-27T00:00:00+00:00",
            "valid_period": "2026-11-27 to 2026-12-12",
            "expected_rainfall_mm": 0.4,
        },
        "recommended_crop_climate": {
            "temperature_c": 24.5,
            "humidity_pct": 58.0,
            "seasonal_rainfall_mm": 48.9,
            "monthly_avg_rainfall_mm": 9.8,
        },
    }
    monkeypatch.setattr(climate_service, "get_climate_intelligence", lambda *a, **kw: fake_climate)

    res = crop_service.recommend({
        "state": "Telangana",
        "district": "Hyderabad",
        "season": "Rabi",
        "soil_type": "Red soil",
        "ph": 6.5,
        "irrigation": "irrigated",
        "n_level": "medium",
        "p_level": "medium",
        "k_level": "high",
        "use_climate_api": True,
    })
    assert res["model_status"] == "trained"
    rs = res["rainfall_summary"]
    assert rs["observed_30d"]["value_mm"] == 7.4
    assert rs["observed_30d"]["observation_type"] == "observed"
    assert rs["historical_seasonal_normal"]["value_mm"] == 48.9
    assert rs["historical_seasonal_normal"]["observation_type"] == "historical_normal"
    assert rs["forecast_16d"]["value_mm"] == 0.4
    assert rs["forecast_16d"]["observation_type"] == "forecast"
    assert rs["agronomic_scoring_input"]["value_mm"] == 48.9
    assert res["input_provenance"]["rainfall"] == "irrigation_model_proxy"

    # Crop explanations must NEVER claim 95.0 mm as observed/seasonal rainfall
    for rec in res["recommendations"]:
        all_txt = " ".join(rec["reasons"] + rec["warnings"])
        assert "95.0 mm" not in all_txt and "95 mm" not in all_txt


def test_no_cross_state_weather_fallback(monkeypatch):
    """Coordinate mismatch or offline API must return unavailable, never another state's weather."""
    monkeypatch.setattr(
        climate_service,
        "_http_json",
        lambda url: {"latitude": 28.45, "longitude": 77.02, "geometry": {"coordinates": [77.02, 28.45, 0]}},
    )
    res = climate_service.get_climate_intelligence("Telangana", "Hyderabad", season="Kharif")
    assert res["historical"]["status"] == "unavailable"
    assert res["live"]["status"] == "unavailable"


def test_qualitative_vs_measured_npk_provenance():
    """Qualitative Medium/Medium/High must be labeled as proxy, never measured SHC."""
    res_qual = crop_service.recommend({
        "state": "Telangana",
        "district": "Nalgonda",
        "season": "Kharif",
        "soil_type": "Red soil",
        "n_level": "medium",
        "p_level": "medium",
        "k_level": "high",
        "ph": 6.8,
        "temperature": 28.0,
        "humidity": 72.0,
        "rainfall": 140.0,
        "seasonal_rainfall_mm": 750.0,
        "use_climate_api": False,
    })
    assert res_qual["input_provenance"]["N"] == "qualitative_band_proxy"
    assert res_qual["input_provenance"]["P"] == "qualitative_band_proxy"
    assert res_qual["input_provenance"]["K"] == "qualitative_band_proxy"
    assert res_qual["soil_provenance_details"]["N"]["is_measured"] is False
    assert "Medium (qualitative band)" in res_qual["soil_provenance_details"]["N"]["user_input"]

    res_meas = crop_service.recommend({
        "state": "Telangana",
        "district": "Nalgonda",
        "season": "Kharif",
        "has_soil_health_card": True,
        "N": 290.0,
        "P": 22.0,
        "K": 210.0,
        "ph": 6.8,
        "temperature": 28.0,
        "humidity": 72.0,
        "rainfall": 140.0,
        "seasonal_rainfall_mm": 750.0,
        "use_climate_api": False,
    })
    assert res_meas["input_provenance"]["N"] == "measured"
    assert res_meas["soil_provenance_details"]["N"]["is_measured"] is True


def test_annual_vs_perennial_crop_separation():
    """Mango and perennial orchard crops must be in perennial_orchard_recommendations, never seasonal recommendations."""
    res = crop_service.recommend({
        "state": "Andhra Pradesh",
        "district": "Chittoor",
        "season": "Kharif",
        "soil_type": "Red soil",
        "n_level": "medium",
        "p_level": "medium",
        "k_level": "medium",
        "ph": 6.5,
        "temperature": 29.0,
        "humidity": 68.0,
        "rainfall": 120.0,
        "seasonal_rainfall_mm": 650.0,
        "use_climate_api": False,
        "top_k": 5,
    })
    seasonal_crops = {r["crop"] for r in res["recommendations"]}
    perennial_crops = {r["crop"] for r in res["perennial_orchard_recommendations"]}
    assert not (seasonal_crops & {"mango", "apple", "orange", "pomegranate", "grapes", "coconut", "coffee"})
    assert len(perennial_crops) > 0
    for po in res["perennial_orchard_recommendations"]:
        assert po["is_perennial"] is True
        assert po["orchard_assessment"] is not None
        assert "years_to_bearing" in po["orchard_assessment"]


def test_agronomic_score_differentiation_and_math_consistency():
    """Different crops must receive distinct, mathematically consistent scores; missing inputs not treated as positive."""
    common = dict(
        state="Telangana",
        district="Nalgonda",
        season="Kharif",
        soil_type="Black soil (Regur)",
        ph=7.2,
        temperature_c=29.0,
        seasonal_rainfall_mm=700.0,
        irrigation="rainfed",
    )
    rice = agronomic_rules.evaluate_crop("rice", **common)
    maize = agronomic_rules.evaluate_crop("maize", **common)
    chickpea = agronomic_rules.evaluate_crop("chickpea", **common)

    # Distinct scores (not all 93.8%)
    assert len({rice["agronomic_suitability_score"], maize["agronomic_suitability_score"], chickpea["agronomic_suitability_score"]}) >= 2
    assert chickpea["hard_failures"]  # Chickpea is Rabi, not Kharif

    # Mathematical consistency: sum(weighted_points) / sum(evaluated_weights) == uncapped_agronomic_score
    for ev in (rice, maize, chickpea):
        eval_factors = [c for c in ev["factor_contributions"] if c["status"] == "evaluated"]
        total_w = sum(c["weight_pct"] / 100.0 for c in eval_factors)
        total_pts = sum(c["weighted_points"] for c in eval_factors)
        assert abs(ev["uncapped_agronomic_score"] - round(total_pts / total_w, 1)) <= 0.2
        missing_factors = [c for c in ev["factor_contributions"] if c["status"] == "missing"]
        assert all(c["raw_score"] is None and c["weighted_points"] == 0.0 for c in missing_factors)


def test_contradictory_explanations_prevented_and_provisional_policy():
    """Insufficient evidence marks results provisional with Low confidence and no contradictory climate notes."""
    res = crop_service.recommend({
        "state": "Telangana",
        "district": "Hyderabad",
        "season": "Kharif",
        "soil_type": "Red soil",
        "water": "low",
        "temperature": 49.0,  # Extreme OOD
        "humidity": 12.0,
        "rainfall": 15.0,
        "seasonal_rainfall_mm": 120.0,
        "use_climate_api": False,
    })
    assert res["insufficient_evidence"] is True
    assert res["is_provisional"] is True
    assert "Provisional" in res["recommendation_status"]
    for rec in res["recommendations"]:
        assert rec["confidence_level"] == "Low"
        assert rec["agronomic_status"] != "Recommended"
        # Should never simultaneously say temperature is optimal in reasons AND out of limits in warnings
        r_txt = " ".join(rec["reasons"]).lower()
        w_txt = " ".join(rec["warnings"]).lower()
        assert not ("temperature" in r_txt and "optimal" in r_txt and "temperature" in w_txt and "outside" in w_txt)


def test_metrics_contain_geographic_calibration_and_ood():
    """Metrics file must include real DES geographic holdout, per-class P/R/F1, ECE, and OOD validation."""
    metrics_path = Path(__file__).resolve().parents[1] / "models_store" / "crop_recommendation_metrics.json"
    if not metrics_path.exists():
        return
    m = json.loads(metrics_path.read_text(encoding="utf-8"))
    assert "test_ece" in m
    assert "per_class_metrics" in m and len(m["per_class_metrics"]) == 22
    assert "ood_validation" in m
    assert "within_crop_regime_extrapolation_f1" in m
    if m.get("real_world_des_validation"):
        geo = m["real_world_des_validation"]["geographic_holdout_unseen_districts"]
        assert geo["districts_test_unseen"] > 50
        assert "macro_f1" in geo and "top3_accuracy" in geo
