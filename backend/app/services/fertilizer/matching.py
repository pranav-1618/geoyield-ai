"""Commercial Fertilizer Carrier Matching & Cost Optimization Engine.

Calculates exact carrier quantities without double counting:
- Option A (DAP Standard): DAP (18-46-0) -> deducts 18% N credit -> Urea (46-0-0) + MOP (0-0-60)
- Option B (SSP Sulphur-Plus): SSP (0-16-0, +11% S +18% Ca) + Urea (46-0-0) + MOP (0-0-60)
- Option C (NPK 20-20-0-13 Complex, where P <= N): 20-20-0-13 + remaining Urea + MOP

Strictly separates:
- Exact application quantity (kg)
- Whole commercial bags to purchase (45 kg Urea, 50 kg DAP/MOP/SSP/Complex)
- Approximate unused quantity left in last bag (kg)
"""
from __future__ import annotations

import math
from typing import Any

from app.services.fertilizer import knowledge

HA_TO_ACRE = 1.0 / 2.47105


def _bag_math(exact_kg: float, bag_size_kg: float, price_per_bag: float | None) -> dict[str, Any]:
    if exact_kg <= 0.0:
        return {
            "exact_application_kg": 0.0,
            "bag_size_kg": bag_size_kg,
            "bags_to_purchase": 0,
            "purchased_kg": 0.0,
            "approx_unused_kg": 0.0,
            "price_per_bag_inr": price_per_bag,
            "total_cost_inr": 0.0 if price_per_bag is not None else None,
        }
    bags = math.ceil(exact_kg / bag_size_kg)
    purchased = round(bags * bag_size_kg, 1)
    unused = round(max(0.0, purchased - exact_kg), 1)
    cost = round(bags * price_per_bag, 2) if price_per_bag is not None else None
    return {
        "exact_application_kg": round(exact_kg, 1),
        "bag_size_kg": bag_size_kg,
        "bags_to_purchase": bags,
        "purchased_kg": purchased,
        "approx_unused_kg": unused,
        "price_per_bag_inr": price_per_bag,
        "total_cost_inr": cost,
    }


def _evaluate_plan(
    *,
    plan_id: str,
    title: str,
    rationale: str,
    application_suitability: str,
    products_per_ha: list[tuple[str, float]],
    area_ha: float,
    area_acres: float,
    prices_per_bag: dict[str, float],
    bag_sizes_override: dict[str, float],
    target_npk_ha: dict[str, float],
) -> dict[str, Any]:
    rows = []
    supplied_ha = {"N": 0.0, "P2O5": 0.0, "K2O": 0.0}
    extra_nutrients_ha = {"S": 0.0, "Ca": 0.0}
    total_cost = 0.0
    missing_prices = []

    for prod_id, kg_ha in products_per_ha:
        kg_ha = round(max(0.0, kg_ha), 1)
        if kg_ha <= 0.0:
            continue
        meta = knowledge.find_fertilizer(prod_id)
        if not meta:
            continue
        npk = meta["npk"]
        n_sup = round(kg_ha * npk[0] / 100.0, 2)
        p_sup = round(kg_ha * npk[1] / 100.0, 2)
        k_sup = round(kg_ha * npk[2] / 100.0, 2)
        supplied_ha["N"] += n_sup
        supplied_ha["P2O5"] += p_sup
        supplied_ha["K2O"] += k_sup
        sec = meta.get("secondary_micronutrients") or {}
        if "S" in sec:
            extra_nutrients_ha["S"] += round(kg_ha * sec["S"] / 100.0, 1)
        if "Ca" in sec:
            extra_nutrients_ha["Ca"] += round(kg_ha * sec["Ca"] / 100.0, 1)

        kg_acre = round(kg_ha * HA_TO_ACRE, 1)
        exact_farm_kg = round(kg_ha * area_ha, 1)
        default_bag = float(meta.get("bag_size_kg") or 50.0)
        ovr_bag = bag_sizes_override.get(prod_id)
        bag_size = float(ovr_bag) if (ovr_bag is not None and float(ovr_bag) > 0) else default_bag
        p_bag = prices_per_bag.get(prod_id) or prices_per_bag.get(meta["name"])
        if p_bag is not None:
            p_bag = float(p_bag)
        else:
            missing_prices.append(meta["name"])
        bm = _bag_math(exact_farm_kg, bag_size, p_bag)
        if bm["total_cost_inr"] is not None:
            total_cost += bm["total_cost_inr"]

        rows.append({
            "product_id": prod_id,
            "fertilizer": meta["name"],
            "grade": meta["grade"],
            "npk": npk,
            "kg_per_acre": kg_acre,
            "kg_per_hectare": kg_ha,
            "exact_application_farm_kg": bm["exact_application_kg"],
            "bag_size_kg": bag_size,
            "bag_size_source": "User-configured" if (ovr_bag is not None and float(ovr_bag) > 0) else "FCO standard",
            "bags_to_purchase": bm["bags_to_purchase"],
            "purchased_kg": bm["purchased_kg"],
            "approx_unused_kg": bm["approx_unused_kg"],
            "nutrients_supplied_kg_ha": {"N": round(n_sup, 1), "P2O5": round(p_sup, 1), "K2O": round(k_sup, 1)},
            "price_per_bag_inr": bm["price_per_bag_inr"],
            "total_cost_inr": bm["total_cost_inr"],
            "precautions": meta.get("precautions", ""),
            "fco_source": meta.get("fco_source", ""),
            "product_verification_status": "FCO-listed" if meta.get("fco_source") else "Source-linked",
        })

    price_complete = len(missing_prices) == 0 and len(rows) > 0
    cost_summary = {
        "price_status": "User-entered local prices" if price_complete else "Unavailable — enter local bag prices to calculate expenditure",
        "missing_prices_for": missing_prices,
        "total_farm_cost_inr": round(total_cost, 2) if price_complete else None,
        "cost_per_acre_inr": round(total_cost / area_acres, 2) if (price_complete and area_acres > 0) else None,
        "cost_per_hectare_inr": round(total_cost / area_ha, 2) if (price_complete and area_ha > 0) else None,
    }

    supplied_rounded = {k: round(v, 1) for k, v in supplied_ha.items()}
    residual_deficit = {
        k: round(max(0.0, target_npk_ha[k] - supplied_rounded[k]), 1)
        for k in ("N", "P2O5", "K2O")
    }
    overage = {
        k: round(max(0.0, supplied_rounded[k] - target_npk_ha[k]), 1)
        for k in ("N", "P2O5", "K2O")
    }
    surplus_or_deficit = {
        k: round(supplied_rounded[k] - target_npk_ha[k], 1)
        for k in ("N", "P2O5", "K2O")
    }

    return {
        "plan_id": plan_id,
        "title": title,
        "rationale": rationale,
        "application_suitability": application_suitability,
        "product_verification_status": "FCO-listed (Fertilizer Control Order)",
        "products": rows,
        "supplied_kg_ha": supplied_rounded,
        "target_kg_ha": {k: round(v, 1) for k, v in target_npk_ha.items()},
        "surplus_or_deficit_kg_ha": surplus_or_deficit,
        "residual_deficit_kg_ha": residual_deficit,
        "nutrient_overage_kg_ha": overage,
        "secondary_nutrients_supplied_kg_ha": {k: round(v, 1) for k, v in extra_nutrients_ha.items() if v > 0},
        "cost": cost_summary,
    }


def match_fertilizer_plans(
    *,
    target_npk_ha: dict[str, float],
    area_ha: float,
    area_acres: float,
    crop_category: str | None = None,
    soil_sulphur_low: bool = False,
    fertilizer_prices: dict[str, float] | None = None,
    bag_sizes_kg: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Generate and compare exact carrier combinations (DAP vs SSP vs Complex)."""
    n_req = float(target_npk_ha.get("N", 0.0))
    p_req = float(target_npk_ha.get("P2O5", 0.0))
    k_req = float(target_npk_ha.get("K2O", 0.0))
    prices_map = {str(k).lower(): float(v) for k, v in (fertilizer_prices or {}).items() if v not in (None, "")}
    bag_override = {str(k).lower(): float(v) for k, v in (bag_sizes_kg or {}).items() if v not in (None, "")}

    # Normalize price lookup keys so user can pass "urea" or "Urea"
    norm_prices: dict[str, float] = {}
    for f in knowledge.list_fertilizers():
        for alias in (f["id"].lower(), f["name"].lower()):
            if alias in prices_map:
                norm_prices[f["id"]] = prices_map[alias]
                break

    plans: list[dict[str, Any]] = []

    # Option 1: DAP (18-46-0) + MOP (0-0-60) + Urea (46-0-0)
    dap_ha = (p_req / 0.46) if p_req > 0 else 0.0
    n_from_dap = dap_ha * 0.18
    rem_n_dap = max(0.0, n_req - n_from_dap)
    urea_dap_ha = (rem_n_dap / 0.46) if rem_n_dap > 0 else 0.0
    mop_ha = (k_req / 0.60) if k_req > 0 else 0.0
    plans.append(
        _evaluate_plan(
            plan_id="dap_urea_mop",
            title="Standard High-Analysis Plan (DAP 18-46-0 + Urea 46-0-0 + MOP 0-0-60)",
            rationale="Compact high-analysis P source; DAP's 18% starter N is deducted before sizing Urea.",
            application_suitability=(
                "Suitable for cereals and general irrigated crops when soil Sulphur is adequate. "
                "Do NOT mix DAP directly with Zinc Sulphate; less suitable than SSP on S-deficient soils or oilseeds."
            ),
            products_per_ha=[("dap", dap_ha), ("urea", urea_dap_ha), ("mop", mop_ha)],
            area_ha=area_ha,
            area_acres=area_acres,
            prices_per_bag=norm_prices,
            bag_sizes_override=bag_override,
            target_npk_ha=target_npk_ha,
        )
    )

    # Option 2: SSP (0-16-0) + MOP (0-0-60) + Urea (46-0-0)
    if p_req > 0:
        ssp_ha = p_req / 0.16
        urea_ssp_ha = n_req / 0.46  # SSP supplies 0% N
        plans.append(
            _evaluate_plan(
                plan_id="ssp_urea_mop",
                title="Sulphur + Calcium Enriched Plan (SSP 0-16-0 + Urea 46-0-0 + MOP 0-0-60)",
                rationale=(
                    f"SSP supplies {round(ssp_ha * 0.11, 1)} kg S/ha and {round(ssp_ha * 0.18, 1)} kg Ca/ha alongside P2O5; "
                    "recommended for oilseeds, pulses, and S-deficient soils. Full N target comes from Urea."
                ),
                application_suitability=(
                    "Preferred for oilseeds (groundnut, soybean, mustard), pulses, and Sulphur-deficient soils. "
                    "Higher bulk weight than DAP; not interchangeable with DAP when S is needed."
                ),
                products_per_ha=[("ssp", ssp_ha), ("urea", urea_ssp_ha), ("mop", mop_ha)],
                area_ha=area_ha,
                area_acres=area_acres,
                prices_per_bag=norm_prices,
                bag_sizes_override=bag_override,
                target_npk_ha=target_npk_ha,
            )
        )

    # Option 3: NPK 20-20-0-13 Complex + Urea + MOP (only if N >= P so no N excess occurs!)
    if p_req > 0 and n_req >= p_req:
        aps_ha = p_req / 0.20
        n_from_aps = aps_ha * 0.20
        rem_n_aps = max(0.0, n_req - n_from_aps)
        urea_aps_ha = rem_n_aps / 0.46 if rem_n_aps > 0 else 0.0
        plans.append(
            _evaluate_plan(
                plan_id="aps_20_20_0_13",
                title="Complex + Sulphur Plan (NPK 20-20-0-13 + Urea 46-0-0 + MOP 0-0-60)",
                rationale="Combines basal N, P2O5, and 13% Sulphur in fewer basal bags where N >= P2O5.",
                application_suitability=(
                    "Suitable as basal carrier when N target >= P2O5 target and Sulphur is beneficial. "
                    "Unsuitable for low-N legumes (where P2O5 > N) because it would over-apply Nitrogen."
                ),
                products_per_ha=[("npk_20_20_0_13", aps_ha), ("urea", urea_aps_ha), ("mop", mop_ha)],
                area_ha=area_ha,
                area_acres=area_acres,
                prices_per_bag=norm_prices,
                bag_sizes_override=bag_override,
                target_npk_ha=target_npk_ha,
            )
        )

    # Select recommended primary plan: SSP if oilseed/pulse/S-deficient, else DAP (or cheapest valid plan when all prices given)
    prefer_ssp = (crop_category in ("oilseed", "pulse") or soil_sulphur_low) and len(plans) > 1
    primary_idx = 1 if prefer_ssp else 0

    priced = [p for p in plans if p["cost"]["total_farm_cost_inr"] is not None]
    cheapest_plan_id = None
    savings_inr = None
    if len(priced) >= 2:
        priced_sorted = sorted(priced, key=lambda x: x["cost"]["total_farm_cost_inr"])
        cheapest_plan_id = priced_sorted[0]["plan_id"]
        savings_inr = round(priced_sorted[-1]["cost"]["total_farm_cost_inr"] - priced_sorted[0]["cost"]["total_farm_cost_inr"], 2)

    return {
        "primary_plan": plans[primary_idx],
        "alternatives": [p for i, p in enumerate(plans) if i != primary_idx],
        "all_plans": plans,
        "cheapest_plan_id": cheapest_plan_id,
        "potential_savings_inr": savings_inr,
    }
