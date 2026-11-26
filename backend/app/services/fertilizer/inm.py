"""Integrated Nutrient Management (INM) Calculator.

Separates TOTAL nutrient content in bulky organic manures from FIRST-SEASON
crop-available nutrient credits (mineralization assumptions grounded in ICAR
Handbook of Agriculture) to prevent double-counting or over-crediting.
"""
from __future__ import annotations

from typing import Any

# Average dry-weight/as-applied nutrient % (N, P2O5, K2O) and 1st-season crop availability fraction
ORGANIC_SOURCES = {
    "fym": {
        "label": "Farmyard Manure (FYM, well-rotted)",
        "unit": "tonnes/ha",
        "total_pct": {"N": 0.50, "P2O5": 0.25, "K2O": 0.50},      # 5 kg N, 2.5 kg P2O5, 5 kg K2O per tonne
        "first_season_availability": {"N": 0.30, "P2O5": 0.50, "K2O": 0.70},
        "source": "ICAR Handbook of Agriculture — Organic Manures & INM",
    },
    "vermicompost": {
        "label": "Vermicompost",
        "unit": "tonnes/ha",
        "total_pct": {"N": 1.50, "P2O5": 0.80, "K2O": 1.00},
        "first_season_availability": {"N": 0.45, "P2O5": 0.55, "K2O": 0.75},
        "source": "ICAR / PJTSAU Organic Nutrient Composition Table",
    },
    "compost": {
        "label": "Urban / Farm Compost",
        "unit": "tonnes/ha",
        "total_pct": {"N": 0.75, "P2O5": 0.40, "K2O": 0.75},
        "first_season_availability": {"N": 0.30, "P2O5": 0.50, "K2O": 0.70},
        "source": "ICAR Handbook of Agriculture",
    },
    "green_manure": {
        "label": "Green Manure (Dhaincha / Sunnhemp incorporated in-situ)",
        "unit": "tonnes/ha biomass",
        "total_pct": {"N": 0.50, "P2O5": 0.12, "K2O": 0.45},
        "first_season_availability": {"N": 0.50, "P2O5": 0.40, "K2O": 0.70},
        "source": "ICAR-IIRR Green Manuring Advisory (Sesbania/Sunnhemp)",
    },
    "crop_residue": {
        "label": "Incorporated Crop Residue (with decomposer)",
        "unit": "tonnes/ha",
        "total_pct": {"N": 0.45, "P2O5": 0.15, "K2O": 1.10},
        "first_season_availability": {"N": 0.20, "P2O5": 0.35, "K2O": 0.65},
        "source": "ICAR Residue Management Guidelines",
    },
}

BIOFERTILIZER_NOTES = {
    "rhizobium": "Rhizobium seed inoculation (for pulses/groundnut/soybean) can fix ~15–25 kg N/ha symbiotically; do not exceed starter N.",
    "azospirillum": "Azospirillum / Azotobacter (for cereals/millets/cotton) supports ~15–20 kg N/ha savings only when organic matter is adequate.",
    "psb": "Phosphate Solubilising Bacteria (PSB) helps mobilize fixed soil P (approx. 10–15% efficiency improvement, not a zero-P replacement).",
}


def compute_inm_credits(
    inm_inputs: dict[str, Any] | None,
    *,
    area_ha: float,
    target_npk_ha: dict[str, float],
) -> dict[str, Any]:
    """Calculate total and 1st-season available NPK credits per hectare without double counting."""
    inp = inm_inputs or {}
    items = []
    total_content = {"N": 0.0, "P2O5": 0.0, "K2O": 0.0}
    avail_credit = {"N": 0.0, "P2O5": 0.0, "K2O": 0.0}

    for key, meta in ORGANIC_SOURCES.items():
        qty_raw = inp.get(key)
        if qty_raw in (None, "", 0, 0.0):
            continue
        # Expect tonnes per hectare if unit is per_ha, or convert from farm/acre if specified
        qty_t_ha = float(qty_raw)
        if inp.get("unit_scope") == "per_acre":
            qty_t_ha *= 2.47105
        elif inp.get("unit_scope") == "total_farm" and area_ha > 0:
            qty_t_ha /= area_ha
        if qty_t_ha <= 0:
            continue

        row_total = {}
        row_avail = {}
        for nut in ("N", "P2O5", "K2O"):
            # 1 tonne = 1000 kg -> % / 100 * 1000 = % * 10 kg per tonne
            t_kg = round(qty_t_ha * meta["total_pct"][nut] * 10.0, 2)
            a_kg = round(t_kg * meta["first_season_availability"][nut], 2)
            row_total[nut] = t_kg
            row_avail[nut] = a_kg
            total_content[nut] += t_kg
            avail_credit[nut] += a_kg

        items.append({
            "source_key": key,
            "label": meta["label"],
            "quantity_t_ha": round(qty_t_ha, 2),
            "total_nutrient_kg_ha": row_total,
            "first_season_available_kg_ha": row_avail,
            "citation": meta["source"],
        })

    # Cap organic N/P/K substitution at 50% of chemical target so fast early crop establishment isn't starved
    applied_credit = {
        nut: round(min(avail_credit[nut], target_npk_ha[nut] * 0.50), 1)
        for nut in ("N", "P2O5", "K2O")
    }
    inm_target = {
        nut: round(max(0.0, target_npk_ha[nut] - applied_credit[nut]), 1)
        for nut in ("N", "P2O5", "K2O")
    }

    bios = [BIOFERTILIZER_NOTES[b] for b in (inp.get("biofertilizers") or []) if b in BIOFERTILIZER_NOTES]

    return {
        "has_organic_inputs": bool(items or bios),
        "organic_items": items,
        "biofertilizer_notes": bios,
        "total_organic_content_kg_ha": {k: round(v, 1) for k, v in total_content.items()},
        "estimated_first_season_available_kg_ha": {k: round(v, 1) for k, v in avail_credit.items()},
        "credited_reduction_kg_ha": applied_credit,
        "chemical_only_target_kg_ha": {k: round(v, 1) for k, v in target_npk_ha.items()},
        "inm_chemical_target_kg_ha": inm_target,
        "disclaimer": (
            "Organic manure nutrient content varies widely with moisture & storage; only first-season mineralizable fractions "
            "(capped at 50% substitution) are credited against chemical fertilizer targets."
        ),
    }
