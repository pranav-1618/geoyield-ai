"""Pan-India Geographical Intelligence Service.

Provides canonical resolution for all 28 States and 8 Union Territories of India,
official districts, sub-districts/mandals/tehsils, spelling variations, pre-bifurcation
historical remapping, and verified centroid coordinates.
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.config import DATA_DIR
from app.database import db

GEO_JSON = DATA_DIR / "india_geography.json"

STATE_ALIASES = {
    "orissa": "Odisha",
    "uttaranchal": "Uttarakhand",
    "pondicherry": "Puducherry",
    "laddakh": "Ladakh",
    "nct of delhi": "Delhi",
    "new delhi": "Delhi",
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "the dadra and nagar haveli and daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "dnh and dd": "Dadra and Nagar Haveli and Daman and Diu",
    "a & n islands": "Andaman and Nicobar Islands",
    "andaman & nicobar islands": "Andaman and Nicobar Islands",
    "jammu & kashmir": "Jammu and Kashmir",
}


def norm_geo(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(math.sqrt(min(1.0, a)))


@lru_cache(maxsize=1)
def _load_geo() -> dict:
    if not GEO_JSON.exists():
        return {"country": "India", "states": [], "pre_bifurcation_remap": {}}
    return json.loads(GEO_JSON.read_text(encoding="utf-8"))


def reload_geo() -> None:
    _load_geo.cache_clear()
    _indexes.cache_clear()


@lru_cache(maxsize=1)
def _indexes() -> dict:
    data = _load_geo()
    states_by_norm: dict[str, dict] = {}
    districts_by_state_norm: dict[str, dict[str, dict]] = {}
    all_states: list[dict] = []

    for st in data.get("states", []):
        sn = norm_geo(st["name"])
        states_by_norm[sn] = st
        all_states.append(st)
        dmap: dict[str, dict] = {}
        for d in st.get("districts", []):
            dmap[norm_geo(d["name"])] = d
            for a in d.get("aliases", []):
                an = norm_geo(a)
                if an and an not in dmap:
                    dmap[an] = d
        districts_by_state_norm[sn] = dmap

    for alias, target in STATE_ALIASES.items():
        tn = norm_geo(target)
        if tn in states_by_norm:
            states_by_norm[norm_geo(alias)] = states_by_norm[tn]

    pre_remap = {
        tuple(k.split("|")): v
        for k, v in (data.get("pre_bifurcation_remap") or {}).items()
        if "|" in k
    }
    return {
        "states_by_norm": states_by_norm,
        "districts_by_state_norm": districts_by_state_norm,
        "all_states": all_states,
        "pre_remap": pre_remap,
    }


def sync_to_db() -> None:
    """Populate SQLite geo_states, geo_districts, geo_subdistricts tables idempotently."""
    data = _load_geo()
    states = data.get("states", [])
    if not states:
        return
    with db.connect() as c:
        existing = c.execute("SELECT COUNT(*) FROM geo_states").fetchone()[0]
        if existing == len(states):
            dist_cnt = c.execute("SELECT COUNT(*) FROM geo_districts").fetchone()[0]
            if dist_cnt == data.get("total_districts", 0):
                return
        c.execute("DELETE FROM geo_subdistricts")
        c.execute("DELETE FROM geo_districts")
        c.execute("DELETE FROM geo_states")
        for st in states:
            c.execute(
                """INSERT INTO geo_states
                   (name, state_type, abbr, lgd_code, census_2011_code, lat, lng, bbox_json, district_count)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    st["name"],
                    st["type"],
                    st.get("abbr"),
                    st.get("lgd_code"),
                    st.get("census_2011_code"),
                    st["lat"],
                    st["lng"],
                    json.dumps(st.get("bbox")),
                    st["district_count"],
                ),
            )
            for d in st.get("districts", []):
                c.execute(
                    """INSERT INTO geo_districts
                       (state_name, name, lgd_code, census_2011_code, lat, lng, coord_source, aliases_json, parent_district, subdistrict_count, is_new_gazette)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        st["name"],
                        d["name"],
                        d.get("lgd_code"),
                        d.get("census_2011_code"),
                        d["lat"],
                        d["lng"],
                        d.get("coord_source"),
                        json.dumps(d.get("aliases", [])),
                        d.get("parent_district"),
                        d.get("subdistrict_count", 0),
                        int(bool(d.get("is_new_gazette"))),
                    ),
                )
                for sub in d.get("subdistricts", []):
                    c.execute(
                        "INSERT OR IGNORE INTO geo_subdistricts (state_name, district_name, name, lgd_code) VALUES (?,?,?,?)",
                        (st["name"], d["name"], sub["name"], sub.get("lgd_code")),
                    )


def resolve_state(state: str | None) -> dict | None:
    if not state:
        return None
    idx = _indexes()
    return idx["states_by_norm"].get(norm_geo(state))


def resolve_location(state: str | None, district: str | None = None, allow_pre_bifurcation: bool = True) -> dict:
    """Resolve raw state & district strings (including aliases and historical state assignments) to canonical entities."""
    idx = _indexes()
    st_norm = norm_geo(state)
    d_norm = norm_geo(district)

    if allow_pre_bifurcation and st_norm and d_norm:
        remapped_state = idx["pre_remap"].get((st_norm, d_norm))
        if remapped_state:
            st_norm = norm_geo(remapped_state)

    st_obj = idx["states_by_norm"].get(st_norm)
    if not st_obj:
        return {"matched": False, "state": None, "district": None}

    canon_state = st_obj["name"]
    sn = norm_geo(canon_state)
    dmap = idx["districts_by_state_norm"].get(sn, {})
    d_obj = dmap.get(d_norm) if d_norm else None

    # Partial fallback only within the SAME state if exact alias missed (e.g. "Warangal Rural" -> "Warangal")
    if not d_obj and d_norm:
        for k, cand in dmap.items():
            if k == d_norm or (len(d_norm) >= 4 and (k.startswith(d_norm + " ") or d_norm.startswith(k + " "))):
                d_obj = cand
                break

    return {
        "matched": bool(st_obj),
        "state": canon_state,
        "state_type": st_obj["type"],
        "state_lgd_code": st_obj.get("lgd_code"),
        "state_lat": st_obj["lat"],
        "state_lng": st_obj["lng"],
        "state_bbox": st_obj.get("bbox"),
        "district": d_obj["name"] if d_obj else None,
        "district_matched": bool(d_obj),
        "district_lgd_code": d_obj.get("lgd_code") if d_obj else None,
        "district_lat": d_obj["lat"] if d_obj else None,
        "district_lng": d_obj["lng"] if d_obj else None,
        "coord_source": d_obj.get("coord_source") if d_obj else "state_centroid",
        "parent_district": d_obj.get("parent_district") if d_obj else None,
        "subdistrict_count": d_obj.get("subdistrict_count", 0) if d_obj else 0,
        "is_new_gazette": d_obj.get("is_new_gazette", False) if d_obj else False,
    }


def summary() -> dict:
    data = _load_geo()
    states = data.get("states", [])
    return {
        "country": data.get("country", "India"),
        "total_states": sum(1 for s in states if s.get("type") == "State"),
        "total_uts": sum(1 for s in states if s.get("type") == "UT"),
        "total_districts": sum(s.get("district_count", 0) for s in states),
        "total_subdistricts": sum(d.get("subdistrict_count", 0) for s in states for d in s.get("districts", [])),
        "generated_at": data.get("generated_at"),
    }


def list_states() -> list[dict]:
    idx = _indexes()
    return [
        {
            "name": s["name"],
            "type": s["type"],
            "abbr": s.get("abbr"),
            "lgd_code": s.get("lgd_code"),
            "district_count": s["district_count"],
            "lat": s["lat"],
            "lng": s["lng"],
        }
        for s in idx["all_states"]
    ]


def list_districts(state: str, query: str | None = None) -> dict:
    st_obj = resolve_state(state)
    if not st_obj:
        return {"state": state, "valid_state": False, "districts": []}
    q = norm_geo(query)
    out = []
    for d in st_obj.get("districts", []):
        if q:
            haystack = [norm_geo(d["name"]), *(norm_geo(a) for a in d.get("aliases", []))]
            if not any(q in h for h in haystack):
                continue
        out.append({
            "name": d["name"],
            "lgd_code": d.get("lgd_code"),
            "lat": d["lat"],
            "lng": d["lng"],
            "coord_source": d.get("coord_source"),
            "subdistrict_count": d.get("subdistrict_count", 0),
            "is_new_gazette": bool(d.get("is_new_gazette", False)),
            "aliases": [a for a in d.get("aliases", []) if norm_geo(a) != norm_geo(d["name"])],
        })
    return {
        "state": st_obj["name"],
        "state_type": st_obj["type"],
        "valid_state": True,
        "total_districts": len(out),
        "districts": out,
    }


def list_subdistricts(state: str, district: str, query: str | None = None) -> dict:
    loc = resolve_location(state, district)
    if not loc["matched"] or not loc["district_matched"]:
        return {"state": state, "district": district, "available": False, "subdistricts": []}
    st_obj = resolve_state(loc["state"])
    d_obj = next((d for d in st_obj["districts"] if d["name"] == loc["district"]), None)
    subs = d_obj.get("subdistricts", []) if d_obj else []
    q = norm_geo(query)
    if q:
        subs = [s for s in subs if q in norm_geo(s["name"])]
    return {
        "state": loc["state"],
        "district": loc["district"],
        "available": len(subs) > 0,
        "coverage_note": (
            "Official LGD Sub-district / Mandal / Tehsil list"
            if subs
            else "Sub-district list unavailable for this newly created district; optional free-text entry supported."
        ),
        "subdistricts": subs,
    }


def target_coordinates(
    state: str | None,
    district: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict:
    """Determine verified target coordinates and tolerance radius for climate queries."""
    if latitude is not None and longitude is not None:
        # Validate coordinates fall within India bounds (6°N–37.5°N, 68°E–97.5°E)
        if not (5.5 <= latitude <= 38.0 and 67.5 <= longitude <= 98.0):
            return {"valid": False, "error": "Provided coordinates are outside India bounds."}
        loc = resolve_location(state, district) if state else {"matched": False}
        if loc.get("matched") and loc.get("state_bbox"):
            b = loc["state_bbox"]
            if not ((b[0] - 1.0) <= latitude <= (b[1] + 1.0) and (b[2] - 1.0) <= longitude <= (b[3] + 1.0)):
                return {
                    "valid": False,
                    "error": f"Provided coordinates ({latitude}, {longitude}) do not match selected state {loc['state']}.",
                }
        return {
            "valid": True,
            "lat": round(float(latitude), 4),
            "lng": round(float(longitude), 4),
            "precision": "farm_gps",
            "tolerance_km": 35.0,
            "state": loc.get("state") or state,
            "district": loc.get("district") or district,
        }

    loc = resolve_location(state, district)
    if not loc["matched"]:
        return {"valid": False, "error": f"Unknown Indian state/UT: {state}"}
    if loc["district_matched"]:
        return {
            "valid": True,
            "lat": loc["district_lat"],
            "lng": loc["district_lng"],
            "precision": "district_centroid",
            "coord_source": loc["coord_source"],
            "tolerance_km": 90.0,
            "state": loc["state"],
            "district": loc["district"],
        }
    return {
        "valid": True,
        "lat": loc["state_lat"],
        "lng": loc["state_lng"],
        "precision": "state_centroid",
        "coord_source": "state_centroid",
        "tolerance_km": 350.0,
        "state": loc["state"],
        "district": district,
    }


def add_or_update_district(
    state: str,
    district: str,
    lat: float | None = None,
    lng: float | None = None,
    lgd_code: str | None = None,
    aliases: list[str] | None = None,
    parent_district: str | None = None,
) -> dict:
    """Import/register a newly created or updated administrative district into india_geography.json & SQLite."""
    data = _load_geo()
    st_obj = next((s for s in data["states"] if norm_geo(s["name"]) == norm_geo(state)), None)
    if not st_obj:
        raise ValueError(f"State/UT not found: {state}")

    d_norm = norm_geo(district)
    existing = next((d for d in st_obj["districts"] if norm_geo(d["name"]) == d_norm), None)
    use_lat = float(lat) if lat is not None else st_obj["lat"]
    use_lng = float(lng) if lng is not None else st_obj["lng"]
    entry = {
        "name": district.strip(),
        "lgd_code": lgd_code,
        "census_2011_code": None,
        "lat": round(use_lat, 4),
        "lng": round(use_lng, 4),
        "coord_source": "admin_import" if lat is not None else "state_centroid_fallback",
        "aliases": list(dict.fromkeys([district.strip(), *(aliases or [])])),
        "parent_district": parent_district,
        "subdistricts": existing.get("subdistricts", []) if existing else [],
        "subdistrict_count": existing.get("subdistrict_count", 0) if existing else 0,
        "is_new_gazette": True,
    }
    if existing:
        existing.update(entry)
    else:
        st_obj["districts"].append(entry)
        st_obj["districts"].sort(key=lambda x: x["name"])
        st_obj["district_count"] = len(st_obj["districts"])
    data["total_districts"] = sum(s["district_count"] for s in data["states"])
    GEO_JSON.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    reload_geo()
    sync_to_db()
    return {"state": st_obj["name"], "district": entry["name"], "updated": bool(existing), "total_districts": data["total_districts"]}
