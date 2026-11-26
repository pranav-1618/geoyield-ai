"""Smart Climate Intelligence Engine for GeoYield AI.

Strict rules:
1. Weather is ALWAYS fetched for verified target coordinates (farm GPS -> LGD district centroid -> state centroid).
2. Returned API coordinates are checked via Haversine distance against target coordinates; mismatches are rejected.
3. Three categories are kept strictly separate with explicit units, periods, and source metadata:
   - Historical Climate (NASA POWER AG Climatology 2001-2023: seasonal & monthly normals, solar radiation, wind)
   - Live Weather (Open-Meteo current observations + 24h & 30d accumulated rain - NEVER confused with seasonal rain)
   - Weather Forecast (Open-Meteo 16-day forecast with issue date, valid period, dry-spell & extreme-weather risks)
4. If external APIs fail or are offline, status is reported as 'unavailable' (never silently falls back to another state).
"""
from __future__ import annotations

import json
import os
import ssl
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Optional

from app.database import db
from app.services import geo_service

CACHE_TTL_LIVE = 30 * 60          # 30 minutes
CACHE_TTL_CLIM = 7 * 24 * 3600    # 7 days for multi-decade climatology normals
HTTP_TIMEOUT = 8

MONTH_KEYS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
DAYS_IN_MONTH = {
    "JAN": 31, "FEB": 28.25, "MAR": 31, "APR": 30, "MAY": 31, "JUN": 30,
    "JUL": 31, "AUG": 31, "SEP": 30, "OCT": 31, "NOV": 30, "DEC": 31,
}
SEASON_MONTHS = {
    "kharif": ["JUN", "JUL", "AUG", "SEP", "OCT"],
    "rabi": ["NOV", "DEC", "JAN", "FEB", "MAR"],
    "summer": ["MAR", "APR", "MAY"],
    "autumn": ["SEP", "OCT", "NOV"],
    "winter": ["DEC", "JAN", "FEB"],
    "whole year": MONTH_KEYS,
}

WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow",
    80: "Rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Severe thunderstorm with hail",
}


def _http_json(url: str) -> dict:
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "GeoYieldAI/2.0"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT, context=ctx) as r:
        return json.loads(r.read().decode("utf-8"))


def _cache_get(key: str, ttl: int) -> dict | None:
    try:
        with db.connect() as c:
            row = c.execute(
                "SELECT payload_json, fetched_at FROM climate_cache WHERE cache_key=?", (key,)
            ).fetchone()
        if row and (time.time() - float(row["fetched_at"])) < ttl:
            return json.loads(row["payload_json"])
    except Exception:
        return None
    return None


def _cache_set(key: str, category: str, payload: dict) -> None:
    try:
        with db.connect() as c:
            c.execute(
                "INSERT OR REPLACE INTO climate_cache (cache_key, category, payload_json, fetched_at) VALUES (?,?,?,?)",
                (key, category, json.dumps(payload), time.time()),
            )
    except Exception:
        pass


def fetch_historical_climate(
    lat: float,
    lng: float,
    season: str | None = None,
    tolerance_km: float = 90.0,
) -> dict:
    """Fetch long-term monthly & seasonal climate normals from NASA POWER AG Climatology API."""
    ckey = f"nasa_clim:{round(lat, 2)}:{round(lng, 2)}"
    cached = _cache_get(ckey, CACHE_TTL_CLIM)
    raw = cached
    from_cache = cached is not None

    if raw is None:
        params = "T2M,T2M_MAX,T2M_MIN,RH2M,PRECTOTCORR,ALLSKY_SFC_SW_DWN,WS2M"
        url = (
            f"https://power.larc.nasa.gov/api/temporal/climatology/point?"
            f"parameters={params}&community=AG&longitude={lng}&latitude={lat}&format=JSON"
        )
        try:
            raw = _http_json(url)
            # Coordinate verification against NASA POWER grid response
            coords = raw.get("geometry", {}).get("coordinates") or []
            if len(coords) >= 2:
                rlng, rlat = float(coords[0]), float(coords[1])
                dist = geo_service.haversine_km(lat, lng, rlat, rlng)
                if dist > max(tolerance_km, 85.0):
                    return {
                        "status": "unavailable",
                        "reason": f"Coordinate verification failed (returned grid {rlat:.2f},{rlng:.2f} is {dist:.1f} km from target).",
                        "source": "NASA POWER AG Climatology",
                        "source_url": "https://power.larc.nasa.gov/",
                    }
            _cache_set(ckey, "historical_climatology", raw)
        except Exception as e:
            return {
                "status": "unavailable",
                "reason": f"NASA POWER historical climate API unavailable ({e.__class__.__name__}). Enter seasonal climate values manually if known.",
                "source": "NASA POWER AG Climatology",
                "source_url": "https://power.larc.nasa.gov/",
            }

    p = raw.get("properties", {}).get("parameter", {})
    if not p or "T2M" not in p:
        return {"status": "unavailable", "reason": "Empty climate payload from NASA POWER."}

    def _clean(v):
        return None if v is None or float(v) <= -900 else float(v)

    monthly = []
    for m in MONTH_KEYS:
        rain_day = _clean(p.get("PRECTOTCORR", {}).get(m))
        rain_month = round(rain_day * DAYS_IN_MONTH[m], 1) if rain_day is not None else None
        monthly.append({
            "month": m,
            "temp_c": round(_clean(p["T2M"].get(m)), 1) if _clean(p["T2M"].get(m)) is not None else None,
            "temp_max_c": round(_clean(p.get("T2M_MAX", {}).get(m)), 1) if _clean(p.get("T2M_MAX", {}).get(m)) is not None else None,
            "temp_min_c": round(_clean(p.get("T2M_MIN", {}).get(m)), 1) if _clean(p.get("T2M_MIN", {}).get(m)) is not None else None,
            "humidity_pct": round(_clean(p.get("RH2M", {}).get(m)), 1) if _clean(p.get("RH2M", {}).get(m)) is not None else None,
            "rainfall_mm": rain_month,
            "solar_kwh_m2_day": round(_clean(p.get("ALLSKY_SFC_SW_DWN", {}).get(m)), 2) if _clean(p.get("ALLSKY_SFC_SW_DWN", {}).get(m)) is not None else None,
            "wind_ms": round(_clean(p.get("WS2M", {}).get(m)), 2) if _clean(p.get("WS2M", {}).get(m)) is not None else None,
        })

    by_m = {x["month"]: x for x in monthly}

    def _season_stats(months: list[str]) -> dict:
        rows = [by_m[m] for m in months if m in by_m]
        rains = [r["rainfall_mm"] for r in rows if r["rainfall_mm"] is not None]
        temps = [r["temp_c"] for r in rows if r["temp_c"] is not None]
        tmaxs = [r["temp_max_c"] for r in rows if r["temp_max_c"] is not None]
        tmins = [r["temp_min_c"] for r in rows if r["temp_min_c"] is not None]
        hums = [r["humidity_pct"] for r in rows if r["humidity_pct"] is not None]
        sols = [r["solar_kwh_m2_day"] for r in rows if r["solar_kwh_m2_day"] is not None]
        winds = [r["wind_ms"] for r in rows if r["wind_ms"] is not None]
        return {
            "months": months,
            "seasonal_rainfall_mm": round(sum(rains), 1) if rains else None,
            "monthly_avg_rainfall_mm": round(sum(rains) / len(rains), 1) if rains else None,
            "avg_temp_c": round(sum(temps) / len(temps), 1) if temps else None,
            "avg_max_temp_c": round(max(tmaxs), 1) if tmaxs else None,
            "avg_min_temp_c": round(min(tmins), 1) if tmins else None,
            "avg_humidity_pct": round(sum(hums) / len(hums), 1) if hums else None,
            "avg_solar_kwh_m2_day": round(sum(sols) / len(sols), 2) if sols else None,
            "avg_wind_ms": round(sum(winds) / len(winds), 2) if winds else None,
            "dry_months": sum(1 for x in rains if x < 30.0),
            "heat_stress_months": sum(1 for x in tmaxs if x >= 35.0),
        }

    seasonal_summary = {k: _season_stats(ms) for k, ms in SEASON_MONTHS.items()}
    sel_key = (season or "kharif").strip().lower()
    if sel_key not in seasonal_summary:
        sel_key = "kharif"

    coords = raw.get("geometry", {}).get("coordinates") or [lng, lat]
    return {
        "status": "available",
        "from_cache": from_cache,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "NASA POWER Agroclimatology (AG) Climatology Normals",
        "source_url": "https://power.larc.nasa.gov/",
        "dataset_period": "Multi-year climatology normals (20+ years)",
        "grid_coords": {"lat": round(float(coords[1]), 4), "lng": round(float(coords[0]), 4)},
        "units": {
            "rainfall": "mm/month & mm/season",
            "temperature": "deg C",
            "humidity": "%",
            "solar_radiation": "kWh/m2/day",
            "wind_speed": "m/s",
        },
        "selected_season": sel_key.title(),
        "selected_season_climate": seasonal_summary[sel_key],
        "seasonal_summary": seasonal_summary,
        "monthly_normals": monthly,
    }


def fetch_live_and_forecast(lat: float, lng: float, tolerance_km: float = 90.0) -> dict:
    """Fetch current observations + past 30-day rainfall + 16-day forecast from Open-Meteo with strict coordinate verification."""
    ckey = f"open_meteo:{round(lat, 3)}:{round(lng, 3)}"
    cached = _cache_get(ckey, CACHE_TTL_LIVE)
    raw = cached
    from_cache = cached is not None

    if raw is None:
        url = (
            "https://api.open-meteo.com/v1/forecast?"
            f"latitude={lat}&longitude={lng}"
            "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code,precipitation"
            "&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,et0_fao_evapotranspiration,weather_code"
            "&past_days=30&forecast_days=16&timezone=Asia%2FKolkata"
        )
        try:
            raw = _http_json(url)
            rlat, rlng = float(raw["latitude"]), float(raw["longitude"])
            dist = geo_service.haversine_km(lat, lng, rlat, rlng)
            if dist > tolerance_km:
                return {
                    "live": {"status": "unavailable", "reason": f"Returned weather coordinate mismatch ({dist:.1f} km > {tolerance_km} km)."},
                    "forecast": {"status": "unavailable", "reason": "Returned coordinate verification failed."},
                }
            _cache_set(ckey, "open_meteo_live_forecast", raw)
        except Exception as e:
            msg = f"Live weather service unavailable ({e.__class__.__name__}). Please enter values manually."
            return {
                "live": {"status": "unavailable", "reason": msg, "source": "Open-Meteo"},
                "forecast": {"status": "unavailable", "reason": msg, "source": "Open-Meteo"},
            }

    cur = raw.get("current") or {}
    daily = raw.get("daily") or {}
    dates = daily.get("time") or []
    rains = daily.get("precipitation_sum") or []
    tmaxs = daily.get("temperature_2m_max") or []
    tmins = daily.get("temperature_2m_min") or []
    et0s = daily.get("et0_fao_evapotranspiration") or []
    wcodes = daily.get("weather_code") or []

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    # First 30 days are past_days=30, remaining 16 days are forecast
    split_idx = min(30, len(dates))
    for idx, dt in enumerate(dates):
        if dt >= today_str:
            split_idx = idx
            break

    past_rains = [float(x or 0.0) for x in rains[:split_idx]]
    past_24h = round(past_rains[-1], 1) if past_rains else round(float(cur.get("precipitation") or 0.0), 1)
    past_30d = round(sum(past_rains), 1)

    fc_dates = dates[split_idx:]
    fc_rains = [float(x or 0.0) for x in rains[split_idx:]]
    fc_tmaxs = [float(x) for x in tmaxs[split_idx:] if x is not None]
    fc_tmins = [float(x) for x in tmins[split_idx:] if x is not None]
    fc_et0 = [float(x) for x in et0s[split_idx:] if x is not None]
    fc_codes = [int(x) for x in wcodes[split_idx:] if x is not None]

    # Compute max consecutive dry days (<2.5 mm/day per IMD rainy-day standard)
    max_dry, cur_dry = 0, 0
    for r in fc_rains:
        if r < 2.5:
            cur_dry += 1
            max_dry = max(max_dry, cur_dry)
        else:
            cur_dry = 0

    dry_risk = "High" if max_dry >= 12 else ("Moderate" if max_dry >= 7 else "Low")
    hot_days = sum(1 for x in fc_tmaxs if x >= 36.0)
    heat_risk = "High" if any(x >= 40.0 for x in fc_tmaxs) or hot_days >= 5 else ("Moderate" if any(x >= 35.0 for x in fc_tmaxs) else "Low")
    heavy_rain_days = sum(1 for x in fc_rains if x >= 64.5)  # IMD Heavy Rainfall threshold
    storm_days = sum(1 for c in fc_codes if c >= 95)
    extreme_risk = "High" if (heavy_rain_days >= 1 or storm_days >= 2) else ("Moderate" if storm_days >= 1 or any(x >= 35.0 for x in fc_rains) else "Low")

    wcode = int(cur.get("weather_code") or 0)
    rlat, rlng = round(float(raw["latitude"]), 4), round(float(raw["longitude"]), 4)

    live_out = {
        "status": "available",
        "from_cache": from_cache,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "Open-Meteo Current Observations",
        "source_url": "https://open-meteo.com/",
        "observed_at": cur.get("time"),
        "coords": {"lat": rlat, "lng": rlng},
        "temperature_c": round(float(cur.get("temperature_2m", 0.0)), 1),
        "humidity_pct": round(float(cur.get("relative_humidity_2m", 0.0)), 1),
        "wind_speed_kmh": round(float(cur.get("wind_speed_10m", 0.0)), 1),
        "condition": WMO_CODES.get(wcode, "Observed"),
        "rainfall_24h_mm": past_24h,
        "rainfall_30d_mm": past_30d,
        "units": {
            "temperature_c": "deg C (instantaneous)",
            "humidity_pct": "% (instantaneous)",
            "rainfall_24h_mm": "mm (last 24 hours)",
            "rainfall_30d_mm": "mm (previous 30 days accumulated - NOT seasonal total)",
            "wind_speed_kmh": "km/h",
        },
        "operational_note": "Live observations support sowing/spraying timing only; crop selection uses historical seasonal climate.",
    }

    forecast_out = {
        "status": "available",
        "from_cache": from_cache,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "Open-Meteo 16-Day Weather Forecast (NWP Ensemble)",
        "source_url": "https://open-meteo.com/",
        "issue_date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "valid_period": f"{fc_dates[0]} to {fc_dates[-1]}" if fc_dates else "16 days",
        "forecast_days": len(fc_dates),
        "expected_rainfall_mm": round(sum(fc_rains), 1),
        "rainy_days_count": sum(1 for r in fc_rains if r >= 2.5),
        "temp_max_c": round(max(fc_tmaxs), 1) if fc_tmaxs else None,
        "temp_min_c": round(min(fc_tmins), 1) if fc_tmins else None,
        "avg_et0_mm_day": round(sum(fc_et0) / len(fc_et0), 2) if fc_et0 else None,
        "max_consecutive_dry_days": max_dry,
        "dry_spell_risk": dry_risk,
        "heat_stress_risk": heat_risk,
        "extreme_weather_risk": extreme_risk,
        "uncertainty_note": (
            "16-day deterministic/NWP forecast; forecast skill decreases beyond 7 days. "
            "Long-range multi-month seasonal monsoon outlook requires official IMD seasonal bulletins (mausam.imd.gov.in)."
        ),
        "daily_series": [
            {
                "date": d,
                "rain_mm": round(r, 1),
                "tmax_c": round(tx, 1) if tx is not None else None,
                "tmin_c": round(tn, 1) if tn is not None else None,
            }
            for d, r, tx, tn in zip(fc_dates, fc_rains, fc_tmaxs + [None] * 16, fc_tmins + [None] * 16)
        ][:16],
    }

    return {"live": live_out, "forecast": forecast_out}


def get_climate_intelligence(
    state: str | None,
    district: str | None = None,
    season: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict:
    """Unified coordinate-verified Climate Intelligence report combining Historical, Forecast, and Live weather."""
    target = geo_service.target_coordinates(state, district, latitude, longitude)
    if not target.get("valid"):
        return {
            "status": "error",
            "error": target.get("error", "Invalid location for weather lookup."),
            "location": {"state": state, "district": district},
        }

    lat, lng = target["lat"], target["lng"]
    tol = target["tolerance_km"]
    historical = fetch_historical_climate(lat, lng, season=season, tolerance_km=tol)
    live_fc = fetch_live_and_forecast(lat, lng, tolerance_km=tol)

    # Recommend seasonal climate values ONLY from historical seasonal normals (never 30d rain alone)
    sel_hist = historical.get("selected_season_climate", {}) if historical.get("status") == "available" else {}
    live = live_fc.get("live", {})

    return {
        "status": "ok",
        "location": {
            "state": target["state"],
            "district": target.get("district"),
            "requested_lat": lat,
            "requested_lng": lng,
            "precision": target["precision"],
            "tolerance_km": tol,
            "place_label": f"{target['district']}, {target['state']}" if target.get("district") else target["state"],
        },
        "historical": historical,
        "forecast": live_fc.get("forecast", {}),
        "live": live,
        "recommended_crop_climate": {
            "temperature_c": sel_hist.get("avg_temp_c") or (live.get("temperature_c") if live.get("status") == "available" else None),
            "humidity_pct": sel_hist.get("avg_humidity_pct") or (live.get("humidity_pct") if live.get("status") == "available" else None),
            "seasonal_rainfall_mm": sel_hist.get("seasonal_rainfall_mm"),
            "monthly_avg_rainfall_mm": sel_hist.get("monthly_avg_rainfall_mm"),
            "source": "historical_seasonal_normal" if sel_hist.get("seasonal_rainfall_mm") is not None else "unavailable",
        },
    }
