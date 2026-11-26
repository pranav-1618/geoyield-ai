"""District-wise Agricultural Data Coverage & Provenance Service."""
from __future__ import annotations

import json
from functools import lru_cache
from app.config import DATA_DIR
from app.database import db
from app.services import geo_service

COVERAGE_JSON = DATA_DIR / "data_coverage_report.json"
REGISTRY_JSON = DATA_DIR / "data_sources_registry.json"
DISTRICT_STATS_JSON = DATA_DIR / "district_crop_stats.json"


@lru_cache(maxsize=1)
def _coverage() -> dict:
    if not COVERAGE_JSON.exists():
        return {"summary": {}, "states": [], "districts": {}}
    return json.loads(COVERAGE_JSON.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _registry() -> dict:
    if not REGISTRY_JSON.exists():
        return {"sources": []}
    return json.loads(REGISTRY_JSON.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _district_stats() -> dict:
    if not DISTRICT_STATS_JSON.exists():
        return {}
    return json.loads(DISTRICT_STATS_JSON.read_text(encoding="utf-8"))


def reload_coverage() -> None:
    _coverage.cache_clear()
    _registry.cache_clear()
    _district_stats.cache_clear()


def sync_to_db() -> None:
    reg = _registry().get("sources", [])
    cov = _coverage()
    dists = cov.get("districts", {})
    with db.connect() as c:
        for s in reg:
            c.execute(
                """INSERT OR REPLACE INTO dataset_sources
                   (id, name, provider, source_url, retrieval_date, dataset_years, geo_resolution,
                    units, license, integration_status, record_count, limitations)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    s["id"], s["name"], s["provider"], s["source_url"], s.get("retrieval_date"),
                    s.get("dataset_years"), s.get("geo_resolution"), s.get("units"),
                    s.get("license"), s["integration_status"], int(s.get("record_count", 0)),
                    s.get("limitations"),
                ),
            )
        if dists:
            now = cov.get("generated_at", "")
            for st_name, dmap in dists.items():
                for d_name, info in dmap.items():
                    c.execute(
                        """INSERT OR REPLACE INTO district_coverage_stats
                           (state_name, district_name, crop_records, unique_crops, min_year, max_year,
                            years_covered, soil_available, soil_source, weather_available, yield_available,
                            validated_rec_crops, reliability_tier, data_freshness, updated_at)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            st_name, d_name, info["crop_records"], info["unique_crops"],
                            info.get("min_year"), info.get("max_year"), info["years_covered"],
                            int(bool(info["soil_available"])), info.get("soil_source"),
                            int(bool(info.get("weather_available", True))),
                            int(bool(info["yield_available"])), info["validated_rec_crops"],
                            info["reliability_tier"], info.get("data_freshness"), now,
                        ),
                    )


def summary() -> dict:
    cov = _coverage()
    return {
        "generated_at": cov.get("generated_at"),
        "summary": cov.get("summary", {}),
        "states": cov.get("states", []),
        "sources": _registry().get("sources", []),
    }


def state_coverage(state: str) -> dict | None:
    loc = geo_service.resolve_location(state)
    if not loc["matched"]:
        return None
    st = loc["state"]
    cov = _coverage()
    st_summary = next((s for s in cov.get("states", []) if s["state"] == st), {})
    dmap = cov.get("districts", {}).get(st, {})
    return {
        "state": st,
        "state_summary": st_summary,
        "districts": list(dmap.values()),
    }


def district_coverage(state: str, district: str | None = None) -> dict:
    loc = geo_service.resolve_location(state, district)
    if not loc["matched"]:
        return {
            "found": False,
            "reliability_tier": "Insufficient data",
            "crop_records": 0,
            "unique_crops": 0,
            "years_covered": 0,
            "soil_available": False,
            "weather_available": False,
            "yield_available": False,
            "validated_rec_crops": 0,
            "note": f"State '{state}' not recognized in Indian LGD hierarchy.",
        }
    st = loc["state"]
    cov = _coverage()
    if loc["district_matched"]:
        d = loc["district"]
        info = cov.get("districts", {}).get(st, {}).get(d)
        if info:
            return {"found": True, **info}
    st_sum = next((s for s in cov.get("states", []) if s["state"] == st), None)
    if st_sum:
        return {
            "found": True,
            "state": st,
            "district": loc.get("district") or district,
            "scope": "state_fallback",
            "crop_records": st_sum.get("crop_records", 0),
            "unique_crops": st_sum.get("unique_crops", 0),
            "years_covered": st_sum.get("years_covered", 0),
            "min_year": st_sum.get("min_year"),
            "max_year": st_sum.get("max_year"),
            "soil_available": st_sum.get("districts_with_soil", 0) > 0,
            "weather_available": True,
            "yield_available": st_sum.get("crop_records", 0) > 0,
            "validated_rec_crops": st_sum.get("validated_rec_crops", 0),
            "reliability_tier": "Limited data coverage" if st_sum.get("crop_records", 0) > 0 else "Insufficient data",
            "note": "District-specific agricultural records were not matched; showing state-level coverage.",
        }
    return {
        "found": False,
        "state": st,
        "district": district,
        "reliability_tier": "Insufficient data",
        "crop_records": 0,
        "unique_crops": 0,
        "years_covered": 0,
        "soil_available": False,
        "weather_available": True,
        "yield_available": False,
        "validated_rec_crops": 0,
    }


def district_crop_history(state: str, district: str | None = None, season: str | None = None) -> dict:
    """Return pre-aggregated DES crop cultivation history for a canonical state/district."""
    loc = geo_service.resolve_location(state, district)
    if not loc["matched"]:
        return {"scope": "none", "state": state, "district": district, "crops": {}}
    st = loc["state"]
    stats = _district_stats()
    st_data = stats.get(st, {})
    scope = "state"
    records = st_data.get("_state_summary", {})

    if loc["district_matched"]:
        d = loc["district"]
        if d in st_data.get("districts", {}):
            records = st_data["districts"][d]
            scope = "district"
        elif loc.get("parent_district") and loc["parent_district"] in st_data.get("districts", {}):
            records = st_data["districts"][loc["parent_district"]]
            scope = "parent_district"

    if not season:
        return {"scope": scope, "state": st, "district": loc.get("district") or district, "crops": records}

    s_low = season.strip().lower()
    filtered = {}
    for crop, info in records.items():
        seasons_low = [x.lower() for x in info.get("seasons", [])]
        if s_low in seasons_low or "whole year" in seasons_low:
            filtered[crop] = info
    return {
        "scope": scope,
        "state": st,
        "district": loc.get("district") or district,
        "crops": filtered if filtered else records,
        "season_filtered": bool(filtered),
    }
