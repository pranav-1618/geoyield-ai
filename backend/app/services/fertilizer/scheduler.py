"""Crop-Specific Split-Application Scheduler & Current-Stage Remaining Dose Tracker.

Ensures:
- Stage shares reconcile cleanly to 100% of total target nutrients.
- Calendar dates are computed from `transplanting_date` / `sowing_date` when provided.
- Completed applications (`completed_stages`) are subtracted from remaining nutrients
  and remaining commercial fertilizer quantities so no full-season double application occurs.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

HA_TO_ACRE = 1.0 / 2.47105


def _parse_date(date_str: str | None) -> datetime | None:
    if not date_str:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(date_str.strip(), fmt)
        except ValueError:
            pass
    return None


def build_split_schedule(
    *,
    raw_splits: list[dict[str, Any]],
    target_npk_ha: dict[str, float],
    area_ha: float,
    use_ssp: bool = False,
    growth_stage: str | None = None,
    completed_stages: list[str] | None = None,
    base_date_str: str | None = None,
    as_of_date_str: str | None = None,
) -> dict[str, Any]:
    """Generate stage-by-stage schedule and compute applied vs remaining doses."""
    if not raw_splits:
        raw_splits = [
            {"stage": "Basal (at sowing/planting)", "das_or_dat": "0 DAS", "day_offset": 0, "N_pct": 100, "P_pct": 100, "K_pct": 100, "method": "Incorporate uniformly", "water_note": "Adequate soil moisture", "precautions": "Verify local split guidance."}
        ]

    base_dt = _parse_date(base_date_str)
    as_of_dt = _parse_date(as_of_date_str) or (datetime.now() if base_dt is not None else None)
    days_since_planting = (as_of_dt.date() - base_dt.date()).days if (base_dt and as_of_dt) else None
    comp_set = {s.strip().lower() for s in (completed_stages or []) if s and s.strip()}
    stage_q = (growth_stage or "").strip().lower()

    # Determine if user selected a later growth stage without explicitly passing completed_stages
    matched_idx = None
    if stage_q:
        for idx, sp in enumerate(raw_splits):
            if stage_q in sp["stage"].lower() or sp["stage"].lower() in stage_q:
                matched_idx = idx
                break

    stages_out: list[dict[str, Any]] = []
    # Keep track of exact stage sums so rounding stays consistent with total
    n_sum, p_sum, k_sum = 0.0, 0.0, 0.0
    applied_ha = {"N": 0.0, "P2O5": 0.0, "K2O": 0.0}
    remaining_ha = {"N": 0.0, "P2O5": 0.0, "K2O": 0.0}
    applied_carriers_ha = {"urea": 0.0, "dap": 0.0, "ssp": 0.0, "mop": 0.0}
    remaining_carriers_ha = {"urea": 0.0, "dap": 0.0, "ssp": 0.0, "mop": 0.0}

    n_tot = float(target_npk_ha.get("N", 0.0))
    p_tot = float(target_npk_ha.get("P2O5", 0.0))
    k_tot = float(target_npk_ha.get("K2O", 0.0))

    last_idx = len(raw_splits) - 1
    for idx, sp in enumerate(raw_splits):
        if idx < last_idx:
            sp_n = round(n_tot * (sp.get("N_pct", 0) / 100.0), 1)
            sp_p = round(p_tot * (sp.get("P_pct", 0) / 100.0), 1)
            sp_k = round(k_tot * (sp.get("K_pct", 0) / 100.0), 1)
            n_sum += sp_n
            p_sum += sp_p
            k_sum += sp_k
        else:
            # Reconcile final stage remainder so stage nutrients sum EXACTLY to seasonal target
            sp_n = round(max(0.0, n_tot - n_sum), 1) if sp.get("N_pct", 0) > 0 or n_sum < n_tot else 0.0
            sp_p = round(max(0.0, p_tot - p_sum), 1) if sp.get("P_pct", 0) > 0 or p_sum < p_tot else 0.0
            sp_k = round(max(0.0, k_tot - k_sum), 1) if sp.get("K_pct", 0) > 0 or k_sum < k_tot else 0.0

        if use_ssp:
            sp_ssp = round(sp_p / 0.16, 1) if sp_p > 0 else 0.0
            sp_dap = 0.0
            sp_urea = round(sp_n / 0.46, 1) if sp_n > 0 else 0.0
        else:
            sp_dap = round(sp_p / 0.46, 1) if sp_p > 0 else 0.0
            sp_ssp = 0.0
            rem_n = max(0.0, sp_n - sp_dap * 0.18)
            sp_urea = round(rem_n / 0.46, 1) if rem_n > 0 else 0.0
        sp_mop = round(sp_k / 0.60, 1) if sp_k > 0 else 0.0

        s_low = sp["stage"].lower()
        is_completed = s_low in comp_set or any(c in s_low for c in comp_set)
        is_current = matched_idx == idx

        if is_completed:
            applied_ha["N"] += sp_n
            applied_ha["P2O5"] += sp_p
            applied_ha["K2O"] += sp_k
            applied_carriers_ha["urea"] += sp_urea
            applied_carriers_ha["dap"] += sp_dap
            applied_carriers_ha["ssp"] += sp_ssp
            applied_carriers_ha["mop"] += sp_mop
        else:
            remaining_ha["N"] += sp_n
            remaining_ha["P2O5"] += sp_p
            remaining_ha["K2O"] += sp_k
            remaining_carriers_ha["urea"] += sp_urea
            remaining_carriers_ha["dap"] += sp_dap
            remaining_carriers_ha["ssp"] += sp_ssp
            remaining_carriers_ha["mop"] += sp_mop

        cal_date = None
        day_off = sp.get("day_offset")
        if base_dt is not None and day_off is not None:
            cal_date = (base_dt + timedelta(days=int(day_off))).strftime("%Y-%m-%d")

        if is_completed:
            st_label = "Completed"
        elif days_since_planting is not None and day_off is not None:
            if days_since_planting > int(day_off) + 5:
                st_label = "Overdue (confirm if already applied)"
            elif days_since_planting >= int(day_off) - 3:
                st_label = "Due Now"
            else:
                st_label = "Upcoming"
        elif is_current:
            st_label = "Current / Next Due"
        else:
            st_label = "Planned (date unknown)"

        stages_out.append({
            "stage": sp["stage"],
            "das_or_dat": sp.get("das_or_dat", "-"),
            "calendar_date": cal_date,
            "completed": is_completed,
            "is_requested_stage": is_current,
            "status_label": st_label,
            "nutrient_share_pct": {"N": sp.get("N_pct", 0), "P": sp.get("P_pct", 0), "K": sp.get("K_pct", 0)},
            "kg_per_hectare": {
                "N": sp_n, "P2O5": sp_p, "K2O": sp_k,
                "urea": sp_urea, "dap": sp_dap, "ssp": sp_ssp, "mop": sp_mop,
            },
            "kg_per_acre": {
                "N": round(sp_n * HA_TO_ACRE, 1),
                "P2O5": round(sp_p * HA_TO_ACRE, 1),
                "K2O": round(sp_k * HA_TO_ACRE, 1),
                "urea": round(sp_urea * HA_TO_ACRE, 1),
                "dap": round(sp_dap * HA_TO_ACRE, 1),
                "ssp": round(sp_ssp * HA_TO_ACRE, 1),
                "mop": round(sp_mop * HA_TO_ACRE, 1),
            },
            "method": sp.get("method", "Uniform soil application"),
            "water_note": sp.get("water_note", ""),
            "precautions": sp.get("precautions", ""),
        })

    # Identify next pending stage window
    next_stage = next((s for s in stages_out if not s["completed"]), None)
    if matched_idx is not None and stages_out[matched_idx]["completed"]:
        # Advance hint cleanly if requested stage was marked completed
        next_stage = next((s for s in stages_out[matched_idx + 1 :] if not s["completed"]), next_stage)

    rem_farm_kg = {k: round(v * area_ha, 1) for k, v in remaining_carriers_ha.items()}
    rem_bags = {
        "urea_bags_45kg": math.ceil(rem_farm_kg["urea"] / 45.0) if rem_farm_kg["urea"] > 0 else 0,
        "dap_bags_50kg": math.ceil(rem_farm_kg["dap"] / 50.0) if rem_farm_kg["dap"] > 0 else 0,
        "ssp_bags_50kg": math.ceil(rem_farm_kg["ssp"] / 50.0) if rem_farm_kg["ssp"] > 0 else 0,
        "mop_bags_50kg": math.ceil(rem_farm_kg["mop"] / 50.0) if rem_farm_kg["mop"] > 0 else 0,
    }

    unknown_tracking: list[str] = []
    if base_dt is None:
        unknown_tracking.append("Sowing/transplanting date not provided: exact calendar dates and DAS/DAT overdue status cannot be computed.")
    if not comp_set:
        unknown_tracking.append("No completed application history recorded: remaining dose equals full seasonal plan until applied stages are checked off.")

    return {
        "stages": stages_out,
        "days_since_planting": days_since_planting,
        "as_of_date": as_of_dt.strftime("%Y-%m-%d") if as_of_dt else None,
        "unknown_tracking_notes": unknown_tracking,
        "total_seasonal_kg_ha": {k: round(v, 1) for k, v in target_npk_ha.items()},
        "already_applied_kg_ha": {k: round(v, 1) for k, v in applied_ha.items()},
        "remaining_nutrients_kg_ha": {k: round(v, 1) for k, v in remaining_ha.items()},
        "remaining_carriers_kg_ha": {k: round(v, 1) for k, v in remaining_carriers_ha.items()},
        "remaining_carriers_kg_acre": {k: round(v * HA_TO_ACRE, 1) for k, v in remaining_carriers_ha.items()},
        "remaining_carriers_farm_kg": rem_farm_kg,
        "remaining_bags": rem_bags,
        "next_application": {
            "stage": next_stage["stage"],
            "timing": next_stage["das_or_dat"],
            "calendar_date": next_stage["calendar_date"],
            "status_label": next_stage["status_label"],
            "method": next_stage["method"],
            "kg_per_acre": next_stage["kg_per_acre"],
        } if next_stage else None,
        "prior_stage_warning": (
            f"Crop is at '{growth_stage}' with no completed prior stages recorded. "
            "Check the completed stages box if Basal application was already applied so you do not double-apply seasonal fertilizer."
            if matched_idx and matched_idx > 0 and not comp_set
            else None
        ),
    }
