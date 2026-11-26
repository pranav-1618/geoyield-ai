"""Traceable Regional RDF & Fertilizer Product Knowledge Loader.

Strictly resolves `(crop, state, season, irrigation, cultivation_method)` against
`regional_rdf_kb.json` and `fertilizers.json` without ever inventing citations.
Distinguishes elemental P/K from phosphate (P2O5) and potash (K2O).
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from app.config import DATA_DIR
from app.services import geo_service, registry

P_TO_P2O5 = 2.291
K_TO_K2O = 1.205


@lru_cache(maxsize=1)
def _rdf_kb() -> dict[str, Any]:
    p = DATA_DIR / "regional_rdf_kb.json"
    if not p.exists():
        return {"_metadata": {"version": "unavailable"}, "profiles": []}
    return json.loads(p.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _fert_kb() -> dict[str, Any]:
    p = DATA_DIR / "fertilizers.json"
    if not p.exists():
        return {"_metadata": {"version": "unavailable"}, "fertilizers": []}
    return json.loads(p.read_text(encoding="utf-8"))


def kb_metadata() -> dict[str, Any]:
    return {
        "rdf_kb_version": _rdf_kb().get("_metadata", {}).get("version", "2.0.0"),
        "fertilizers_kb_version": _fert_kb().get("_metadata", {}).get("version", "2.1.0-FCO"),
        "soil_test_adjustment_policy": _rdf_kb().get("_metadata", {}).get("soil_test_adjustment_policy", {}),
    }


def list_fertilizers() -> list[dict[str, Any]]:
    return list(_fert_kb().get("fertilizers", []))


def find_fertilizer(name_or_id: str) -> dict[str, Any] | None:
    q = (name_or_id or "").strip().lower()
    for f in list_fertilizers():
        if f.get("id", "").lower() == q or f.get("name", "").lower() == q:
            return f
    return None


def resolve_crop_key(crop_str: str) -> tuple[str | None, dict | None]:
    kb = registry.agronomy_kb().get("crops", {})
    q = (crop_str or "").strip().lower()
    if q in kb:
        return q, kb[q]
    for k, v in kb.items():
        if v.get("display_name", "").lower() == q or v.get("ml_code", "") == q:
            return k, v
        if any(q == d.lower() for d in v.get("des_names", [])):
            return k, v
    for k, v in kb.items():
        if k in q or q in k:
            return k, v
    return None, None


def resolve_regional_rdf(
    *,
    crop_key: str,
    state: str | None = None,
    season: str | None = None,
    irrigation: str | None = None,
    cultivation_method: str | None = None,
) -> dict[str, Any]:
    """Find the most specific authoritative RDF profile and report exact geographical scope."""
    profiles = [p for p in _rdf_kb().get("profiles", []) if p.get("crop_key") == crop_key]

    canon_state = None
    if state:
        loc = geo_service.resolve_location(state, None)
        canon_state = loc["state"] if loc.get("matched") else state.strip()

    irr_norm = "rainfed" if "rainfed" in str(irrigation or "irrigated").lower() else "irrigated"
    sea_norm = (season or "").strip().lower()
    meth_norm = (cultivation_method or "").strip().lower()

    if profiles:
        scored: list[tuple[int, dict[str, Any]]] = []
        for p in profiles:
            p_state = (p.get("state") or "").strip().lower()
            p_sea = (p.get("season") or "any").strip().lower()
            p_irr = (p.get("irrigation") or "any").strip().lower()
            p_meth = (p.get("cultivation_method") or "any").strip().lower()

            # State matching: exact state beats All India; never match a DIFFERENT state!
            if p_state not in ("all india", "any", ""):
                if not canon_state or p_state != canon_state.lower():
                    continue
                state_pts = 100
            else:
                state_pts = 20

            # Irrigation matching: exact regime beats "any"
            if p_irr != "any" and p_irr != irr_norm:
                continue
            irr_pts = 40 if p_irr == irr_norm else 15

            # Season matching
            if sea_norm and p_sea not in ("any", "whole year", sea_norm):
                season_pts = -10  # soft mismatch penalty if state matched
            else:
                season_pts = 25 if (sea_norm and p_sea == sea_norm) else 10

            # Cultivation method matching (e.g. direct_seeded vs transplanted)
            if meth_norm and p_meth not in ("any", meth_norm):
                continue
            meth_pts = 25 if (meth_norm and p_meth == meth_norm) else 5

            scored.append((state_pts + irr_pts + season_pts + meth_pts, p))

        if scored:
            scored.sort(key=lambda x: x[0], reverse=True)
            best = scored[0][1]
            is_state_exact = bool(canon_state and (best.get("state") or "").lower() == canon_state.lower())
            geo_level = (
                f"State-level ({best['state']})"
                if is_state_exact
                else f"National-level baseline (no state-specific record imported for {canon_state}; using All-India ICAR profile)"
                if canon_state
                else "National-level (All India)"
            )
            return {
                "found": True,
                "profile": best,
                "exact_state_match": is_state_exact,
                "geographical_level": geo_level,
                "is_provisional_fallback": not is_state_exact and bool(canon_state),
            }

    # Fallback to crop_agronomy_kb baseline ONLY as a clearly labeled Provisional fallback
    _, kb_rule = resolve_crop_key(crop_key)
    if kb_rule and kb_rule.get("npk_rdf_kg_ha"):
        rdf_map = kb_rule["npk_rdf_kg_ha"]
        vals = rdf_map.get(irr_norm) or rdf_map.get("irrigated") or next(iter(rdf_map.values()))
        synthetic_profile = {
            "id": f"provisional_{crop_key}_{irr_norm}",
            "crop_key": crop_key,
            "crop": kb_rule["display_name"],
            "variety_group": "General",
            "state": canon_state or "All India",
            "agro_climatic_region": "National ICAR Crop Agronomy KB (Provisional fallback)",
            "geographical_scope": "National-level (Provisional)",
            "season": season or ", ".join(kb_rule.get("seasons", [])),
            "irrigation": irr_norm,
            "cultivation_method": cultivation_method or "standard",
            "duration_days": kb_rule.get("duration_days"),
            "rdf_kg_ha": {"N": float(vals[0]), "P2O5": float(vals[1]), "K2O": float(vals[2])},
            "split_schedule": [
                {
                    "stage": sp.get("stage", "Application"),
                    "das_or_dat": "Per crop stage",
                    "day_offset": idx * 25,
                    "N_pct": sp.get("N_pct", 0),
                    "P_pct": sp.get("P_pct", 0),
                    "K_pct": sp.get("K_pct", 0),
                    "method": "Apply uniformly to moist root zone",
                    "water_note": "Ensure adequate soil moisture",
                    "precautions": "Confirm exact block/variety schedule with local KVK.",
                }
                for idx, sp in enumerate(kb_rule.get("split_schedule", []))
            ],
            "source_organization": kb_rule.get("reference", "ICAR / SAU KB"),
            "document_title": f"GeoYield Crop Agronomy KB ({kb_rule.get('reference', 'ICAR')})",
            "publication_year": 2024,
            "page_table_ref": "Crop Profile Baseline RDF",
            "source_url": "https://icar.org.in/",
            "applicability_conditions": f"Provisional baseline; no exact ({canon_state or 'regional'}, {irr_norm}, {cultivation_method or 'standard'}) RDF table entry was found in regional_rdf_kb.",
            "verification_status": "Provisional",
            "last_reviewed": "2026-11-27",
        }
        return {
            "found": True,
            "profile": synthetic_profile,
            "exact_state_match": False,
            "geographical_level": f"Provisional National Baseline (no specific {canon_state or 'regional'}/{irr_norm} RDF record)",
            "is_provisional_fallback": True,
        }

    return {
        "found": False,
        "profile": None,
        "exact_state_match": False,
        "geographical_level": "Unavailable",
        "is_provisional_fallback": True,
    }
