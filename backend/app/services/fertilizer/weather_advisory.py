"""Weather-Aware Fertilizer Application Timing Advisory.

Uses GeoYield's coordinate-verified `climate_service` (Open-Meteo 16-day forecast
+ current conditions) with explicit source, timestamp, and forecast period.
Never invents weather data when offline or missing coordinates.
"""
from __future__ import annotations

from typing import Any

from app.services import climate_service, geo_service


def get_fertilizer_weather_advisory(
    *,
    state: str | None,
    district: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    season: str | None = None,
    irrigation: str | None = None,
) -> dict[str, Any]:
    if not state and (latitude is None or longitude is None):
        return {
            "status": "unavailable",
            "reason": "Select State/District or farm GPS coordinates to fetch live/forecast fertilizer timing alerts.",
            "warnings": [],
        }

    target = geo_service.target_coordinates(state or "", district, latitude, longitude)
    if not target.get("valid"):
        return {
            "status": "unavailable",
            "reason": target.get("error", "Valid location coordinates unavailable."),
            "warnings": [],
        }

    try:
        intel = climate_service.get_climate_intelligence(
            target["state"], target.get("district"), season=season, latitude=target["lat"], longitude=target["lng"]
        )
    except Exception as exc:
        return {
            "status": "unavailable",
            "reason": f"Weather API unavailable ({exc.__class__.__name__}). Verify local forecast before top-dressing.",
            "warnings": [],
        }

    fc = intel.get("forecast") or {}
    live = intel.get("live") or {}
    if fc.get("status") != "available":
        return {
            "status": "unavailable",
            "reason": fc.get("reason", "16-day forecast currently unavailable."),
            "warnings": [],
        }

    warnings: list[str] = []
    daily = fc.get("daily_series") or []
    next_3d_rain = sum(float(d.get("rain_mm") or 0.0) for d in daily[:3])
    heavy_days = [d["date"] for d in daily[:7] if float(d.get("rain_mm") or 0.0) >= 35.0]

    if heavy_days or next_3d_rain >= 40.0:
        warnings.append(
            f"Heavy rainfall risk ({round(next_3d_rain, 1)} mm expected in next 3 days; heavy events on {', '.join(heavy_days[:3]) or 'upcoming window'}): "
            "DELAY surface Urea/top-dressing for 24–48 hours to avoid runoff and nitrate leaching."
        )
    elif fc.get("dry_spell_risk") == "High" and "rainfed" in str(irrigation or "").lower():
        warnings.append(
            f"High dry-spell risk ({fc.get('max_consecutive_dry_days')} consecutive dry days ahead): "
            "Do NOT top-dress Urea onto dry rainfed soil; wait for soil moisture or shower to prevent ammonia volatilization."
        )
    if fc.get("heat_stress_risk") == "High":
        warnings.append(
            f"High heat forecast (up to {fc.get('temp_max_c')}°C): apply Urea in cool late afternoon into moist soil or with light irrigation."
        )

    return {
        "status": "available",
        "location_label": intel["location"].get("place_label"),
        "source": fc.get("source"),
        "retrieved_at": fc.get("retrieved_at"),
        "valid_period": fc.get("valid_period"),
        "observed_24h_rain_mm": live.get("rainfall_24h_mm") if live.get("status") == "available" else None,
        "observed_at": live.get("observed_at") if live.get("status") == "available" else None,
        "forecast_16d_rain_mm": fc.get("expected_rainfall_mm"),
        "dry_spell_risk": fc.get("dry_spell_risk"),
        "heat_stress_risk": fc.get("heat_stress_risk"),
        "warnings": warnings,
        "guidance": (
            "Weather forecasts support application timing only and do not alter your verified seasonal crop nutrient RDF."
        ),
    }
