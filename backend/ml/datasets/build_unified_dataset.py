"""Build the Unified Pan-India Agricultural Dataset, District Crop Stats, and Data Coverage Report.

Merges and canonicalizes:
1. Primary DES APY dataset (india_agriculture_crop_production.csv, 1997-98 to 2020-21)
2. Supplemental DES APY dataset (crop_production.csv, 1997 to 2015)
3. Soil Health Card district summary (app/data/district_soil.csv, if populated)
4. Pan-India LGD Geography (app/data/india_geography.json)

Outputs:
- backend/ml/datasets/unified_india_apy.csv
- backend/app/data/district_crop_stats.json
- backend/app/data/data_coverage_report.json
- Updates record counts in backend/app/data/data_sources_registry.json

Run from backend/:
    python ml/datasets/build_unified_dataset.py
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import geo_service
from app.services.regional_service import CROP_MAP

PRIMARY_CSV = ROOT / "ml" / "datasets" / "india_agriculture_crop_production.csv"
SUPP_CSV = ROOT / "ml" / "datasets" / "crop_production.csv"
SOIL_CSV = ROOT / "app" / "data" / "district_soil.csv"
UNIFIED_CSV = ROOT / "ml" / "datasets" / "unified_india_apy.csv"
STATS_JSON = ROOT / "app" / "data" / "district_crop_stats.json"
COVERAGE_JSON = ROOT / "app" / "data" / "data_coverage_report.json"
REGISTRY_JSON = ROOT / "app" / "data" / "data_sources_registry.json"


def _clean(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.replace(r"\s+", " ", regex=True)


def _norm_crop(c: str) -> str:
    c = str(c or "").strip()
    fixes = {
        "Dry ginger": "Dry Ginger",
        "Water Melon": "Watermelon",
        "Pome Granet": "Pomegranate",
        "Moong(Green Gram)": "Moong (Green Gram)",
        "Rapeseed &Mustard": "Rapeseed & Mustard",
        "other misc. pulses": "Other Misc. Pulses",
        "other oilseeds": "Other Oilseeds",
        "other fibres": "Other Fibres",
    }
    return fixes.get(c, c)


def _load_shc() -> dict[tuple[str, str], dict]:
    if not SOIL_CSV.exists():
        return {}
    try:
        df = pd.read_csv(SOIL_CSV, dtype=str).fillna("")
    except Exception:
        return {}
    out = {}
    for _, r in df.iterrows():
        loc = geo_service.resolve_location(r.get("state"), r.get("district"))
        if loc["matched"] and loc["district_matched"]:
            has_val = any(
                str(r.get(k, "")).strip() != ""
                for k in ("n_level", "p_level", "k_level", "ph", "N", "P", "K", "oc", "ec")
            )
            if has_val:
                out[(loc["state"], loc["district"])] = dict(r)
    return out


def _reliability_tier(records: int, years: int, unique_crops: int, soil_avail: bool) -> str:
    if records >= 150 and years >= 10 and unique_crops >= 8:
        return "Strong data coverage"
    if records >= 40 and years >= 5 and unique_crops >= 4:
        return "Moderate data coverage"
    if records >= 1:
        return "Limited data coverage"
    return "Insufficient data"


def main() -> None:
    geo_service.reload_geo()
    states_list = geo_service._load_geo().get("states", [])
    if not states_list:
        raise SystemExit("india_geography.json is missing. Run ml/geo/build_geography.py first.")

    frames = []
    primary_count = 0
    supp_count = 0

    if PRIMARY_CSV.exists():
        dn = pd.read_csv(PRIMARY_CSV)
        dn = dn.dropna(subset=["State", "District", "Crop", "Year", "Season", "Area", "Production"])
        dn["state_raw"] = _clean(dn["State"])
        dn["district_raw"] = _clean(dn["District"])
        dn["season"] = _clean(dn["Season"]).str.title()
        dn["crop"] = _clean(dn["Crop"]).map(_norm_crop)
        dn["crop_year"] = dn["Year"].astype(str).str.slice(0, 4).astype(int)
        dn["area"] = pd.to_numeric(dn["Area"], errors="coerce")
        dn["production"] = pd.to_numeric(dn["Production"], errors="coerce")
        dn["area_unit"] = _clean(dn["Area Units"])
        dn["production_unit"] = _clean(dn["Production Units"])
        dn = dn[(dn["area"] > 0) & (dn["production"] >= 0)]
        dn["yield_t_per_ha"] = np.where(
            (dn["area_unit"] == "Hectare") & (dn["production_unit"] == "Tonnes"),
            dn["production"] / dn["area"],
            np.nan,
        )
        dn["source_id"] = "des_apy_primary"
        dn["source_url"] = "https://desagri.gov.in/"
        dn["observation_type"] = "real_des_district_aggregate"
        dn["_prio"] = 0
        primary_count = len(dn)
        frames.append(
            dn[
                [
                    "state_raw", "district_raw", "crop_year", "season", "crop",
                    "area", "area_unit", "production", "production_unit", "yield_t_per_ha",
                    "source_id", "source_url", "observation_type", "_prio",
                ]
            ]
        )

    if SUPP_CSV.exists():
        do = pd.read_csv(SUPP_CSV)
        do.columns = [c.strip() for c in do.columns]
        do = do.dropna(subset=["State_Name", "District_Name", "Crop", "Crop_Year", "Season", "Area", "Production"])
        do["state_raw"] = _clean(do["State_Name"])
        do["district_raw"] = _clean(do["District_Name"])
        do["season"] = _clean(do["Season"]).str.title()
        do["crop"] = _clean(do["Crop"]).map(_norm_crop)
        do["crop_year"] = pd.to_numeric(do["Crop_Year"], errors="coerce").astype(int)
        do["area"] = pd.to_numeric(do["Area"], errors="coerce")
        do["production"] = pd.to_numeric(do["Production"], errors="coerce")
        do["area_unit"] = "Hectare"
        non_tonne_crops = {"Coconut", "Cotton(lint)", "Kapas", "Jute", "Mesta", "Jute & mesta"}
        do["production_unit"] = np.where(
            do["crop"].isin(non_tonne_crops),
            np.where(do["crop"] == "Coconut", "Nuts", "Bales"),
            "Tonnes",
        )
        do = do[(do["area"] > 0) & (do["production"] >= 0)]
        do["yield_t_per_ha"] = np.where(
            do["production_unit"] == "Tonnes",
            do["production"] / do["area"],
            np.nan,
        )
        do["source_id"] = "des_apy_supplemental"
        do["source_url"] = "https://agriwelfare.gov.in/"
        do["observation_type"] = "real_des_district_aggregate"
        do["_prio"] = 1
        supp_count = len(do)
        frames.append(
            do[
                [
                    "state_raw", "district_raw", "crop_year", "season", "crop",
                    "area", "area_unit", "production", "production_unit", "yield_t_per_ha",
                    "source_id", "source_url", "observation_type", "_prio",
                ]
            ]
        )

    comb = pd.concat(frames, ignore_index=True)

    # Resolve unique (state_raw, district_raw) pairs once for speed
    pairs = comb[["state_raw", "district_raw"]].drop_duplicates()
    resolved_map = {}
    unresolved = []
    for _, r in pairs.iterrows():
        sr, dr = r["state_raw"], r["district_raw"]
        dr_lookup = "New Delhi" if (sr.strip().lower() == "delhi" and dr.strip().lower() in {"delhi", "delhi_total"}) else dr
        loc = geo_service.resolve_location(sr, dr_lookup, allow_pre_bifurcation=True)
        if loc["matched"] and loc["district_matched"]:
            resolved_map[(sr, dr)] = (
                loc["state"],
                loc["district"],
                loc.get("district_lgd_code"),
                loc.get("district_lat"),
                loc.get("district_lng"),
            )
        elif loc["matched"]:
            resolved_map[(sr, dr)] = (
                loc["state"],
                dr.title(),
                None,
                loc.get("state_lat"),
                loc.get("state_lng"),
            )
            unresolved.append((sr, dr, loc["state"]))
        else:
            resolved_map[(sr, dr)] = (sr, dr, None, None, None)
            unresolved.append((sr, dr, None))

    mapped = [resolved_map[(s, d)] for s, d in zip(comb["state_raw"], comb["district_raw"])]
    comb["state"] = [m[0] for m in mapped]
    comb["district"] = [m[1] for m in mapped]
    comb["district_lgd_code"] = [m[2] for m in mapped]
    comb["lat"] = [m[3] for m in mapped]
    comb["lng"] = [m[4] for m in mapped]
    comb["country"] = "India"
    is_delhi_ut = (comb["state"] == "Delhi") & (comb["district_raw"].str.lower().isin({"delhi", "delhi_total"}))
    comb.loc[is_delhi_ut, "observation_type"] = "real_des_ut_aggregate"

    # Drop aggregate pseudo-districts like state-named placeholders if real districts exist
    pseudo = comb["district_raw"].str.lower() == comb["state_raw"].str.lower()
    # Keep Chandigarh, DNHDD & Delhi UT aggregates
    keep_single = comb["state"].isin({"Chandigarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Lakshadweep"})
    comb = comb[(~pseudo) | keep_single].copy()

    # Deduplicate on canonical (state, district, crop_year, season, crop) preferring primary DES dataset
    before_dedup = len(comb)
    comb["_k"] = (
        comb["state"].str.lower() + "|" + comb["district"].str.lower() + "|" +
        comb["crop_year"].astype(str) + "|" + comb["season"].str.lower() + "|" + comb["crop"].str.lower()
    )
    comb = comb.sort_values("_prio").drop_duplicates("_k").drop(columns=["_k", "_prio", "state_raw", "district_raw"])

    cols_order = [
        "country", "state", "district", "district_lgd_code", "lat", "lng",
        "crop_year", "season", "crop", "area", "area_unit", "production", "production_unit",
        "yield_t_per_ha", "source_id", "source_url", "observation_type",
    ]
    comb = comb[cols_order].reset_index(drop=True)
    comb.to_csv(UNIFIED_CSV, index=False)
    print(f"Unified CSV saved: {UNIFIED_CSV} ({len(comb)} rows; {before_dedup - len(comb)} duplicates removed; {len(unresolved)} partial/unresolved names)")

    # Map recommendation 22-crop codes to unified crop names
    rec_rev = {}
    for code, names in CROP_MAP.items():
        for n in (names or []):
            rec_rev[_norm_crop(n).lower()] = code
            rec_rev[n.strip().lower()] = code
    rec_rev["cotton"] = "cotton"
    rec_rev["kapas"] = "cotton"
    rec_rev["rice"] = "rice"
    rec_rev["paddy"] = "rice"
    rec_rev["watermelon"] = "watermelon"
    rec_rev["pomegranate"] = "pomegranate"
    rec_rev["moong (green gram)"] = "mungbean"
    comb["_rec_code"] = comb["crop"].str.lower().map(rec_rev)

    # Pre-aggregate district_crop_stats.json
    stats_out: dict = {}
    for st_name, sg in comb.groupby("state"):
        st_block = {"districts": {}, "_state_summary": {}}
        for crop_name, cg in sg.groupby("crop"):
            valid_y = cg["yield_t_per_ha"].dropna()
            recent = cg[cg["crop_year"] >= int(cg["crop_year"].max()) - 3]["yield_t_per_ha"].dropna()
            st_block["_state_summary"][crop_name] = {
                "records": int(len(cg)),
                "years": int(cg["crop_year"].nunique()),
                "min_year": int(cg["crop_year"].min()),
                "max_year": int(cg["crop_year"].max()),
                "seasons": sorted(cg["season"].unique().tolist()),
                "total_area_ha": round(float(cg["area"].sum()), 1),
                "mean_yield_t_ha": round(float(valid_y.mean()), 3) if len(valid_y) else None,
                "recent_yield_t_ha": round(float(recent.mean()), 3) if len(recent) else None,
            }
        for d_name, dg in sg.groupby("district"):
            d_crops = {}
            for crop_name, cg in dg.groupby("crop"):
                valid_y = cg["yield_t_per_ha"].dropna()
                recent = cg[cg["crop_year"] >= int(cg["crop_year"].max()) - 3]["yield_t_per_ha"].dropna()
                d_crops[crop_name] = {
                    "records": int(len(cg)),
                    "years": int(cg["crop_year"].nunique()),
                    "min_year": int(cg["crop_year"].min()),
                    "max_year": int(cg["crop_year"].max()),
                    "seasons": sorted(cg["season"].unique().tolist()),
                    "total_area_ha": round(float(cg["area"].sum()), 1),
                    "mean_yield_t_ha": round(float(valid_y.mean()), 3) if len(valid_y) else None,
                    "recent_yield_t_ha": round(float(recent.mean()), 3) if len(recent) else None,
                }
            st_block["districts"][d_name] = d_crops
        stats_out[st_name] = st_block

    STATS_JSON.write_text(json.dumps(stats_out, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"District stats JSON saved: {STATS_JSON}")

    # Build pan-India coverage report across ALL 36 States/UTs & ALL LGD/Gazette districts
    shc_map = _load_shc()
    dist_groups = {k: g for k, g in comb.groupby(["state", "district"])}

    cov_states = []
    cov_districts: dict[str, dict] = {}
    tier_counts = {"Strong data coverage": 0, "Moderate data coverage": 0, "Limited data coverage": 0, "Insufficient data": 0}

    for st_obj in states_list:
        st_name = st_obj["name"]
        cov_districts[st_name] = {}
        st_recs = 0
        st_crops_set = set()
        st_years_set = set()
        st_rec_crops_set = set()
        st_soil_cnt = 0
        st_tier_counts = {"Strong data coverage": 0, "Moderate data coverage": 0, "Limited data coverage": 0, "Insufficient data": 0}

        for d_obj in st_obj["districts"]:
            d_name = d_obj["name"]
            g = dist_groups.get((st_name, d_name))
            parent_used = False
            if (g is None or len(g) == 0) and d_obj.get("parent_district"):
                # Newly split district: report 0 direct records OR clearly mark parent inheritance note without inflating direct count
                parent_used = True

            shc_row = shc_map.get((st_name, d_name))
            soil_avail = shc_row is not None
            if soil_avail:
                st_soil_cnt += 1

            if g is not None and len(g) > 0:
                n_rec = int(len(g))
                n_crops = int(g["crop"].nunique())
                min_yr = int(g["crop_year"].min())
                max_yr = int(g["crop_year"].max())
                n_years = int(g["crop_year"].nunique())
                val_rec = int(g["_rec_code"].dropna().nunique())
                yield_avail = bool(g["yield_t_per_ha"].notna().any())
                st_recs += n_rec
                st_crops_set.update(g["crop"].unique().tolist())
                st_years_set.update(g["crop_year"].unique().tolist())
                st_rec_crops_set.update(g["_rec_code"].dropna().unique().tolist())
            else:
                n_rec, n_crops, min_yr, max_yr, n_years, val_rec, yield_avail = 0, 0, None, None, 0, 0, False

            tier = _reliability_tier(n_rec, n_years, n_crops, soil_avail)
            tier_counts[tier] += 1
            st_tier_counts[tier] += 1
            freshness = (
                f"DES APY up to {max_yr}-{str(max_yr + 1)[-2:]}" if max_yr else "No local DES APY records"
            )
            cov_districts[st_name][d_name] = {
                "state": st_name,
                "district": d_name,
                "lgd_code": d_obj.get("lgd_code"),
                "lat": d_obj["lat"],
                "lng": d_obj["lng"],
                "is_new_gazette": bool(d_obj.get("is_new_gazette")),
                "parent_district": d_obj.get("parent_district"),
                "inherits_parent_note": (
                    f"Newly created district carved from {d_obj['parent_district']}; historical statistics are stored under parent district."
                    if parent_used
                    else None
                ),
                "crop_records": n_rec,
                "unique_crops": n_crops,
                "min_year": min_yr,
                "max_year": max_yr,
                "years_covered": n_years,
                "soil_available": soil_avail,
                "soil_source": "Soil Health Card CSV" if soil_avail else "Not imported (use Soil Health Card form)",
                "weather_available": True,
                "weather_source": "NASA POWER Climatology + Open-Meteo (coordinate verified)",
                "yield_available": yield_avail,
                "validated_rec_crops": val_rec,
                "data_freshness": freshness,
                "reliability_tier": tier,
            }

        st_tier = _reliability_tier(st_recs, len(st_years_set), len(st_crops_set), st_soil_cnt > 0)
        cov_states.append({
            "state": st_name,
            "type": st_obj["type"],
            "total_districts": len(st_obj["districts"]),
            "districts_with_crop_data": sum(1 for d in cov_districts[st_name].values() if d["crop_records"] > 0),
            "districts_with_soil": st_soil_cnt,
            "crop_records": st_recs,
            "unique_crops": len(st_crops_set),
            "years_covered": len(st_years_set),
            "min_year": min(st_years_set) if st_years_set else None,
            "max_year": max(st_years_set) if st_years_set else None,
            "validated_rec_crops": len(st_rec_crops_set),
            "reliability_tier": st_tier,
            "tier_breakdown": st_tier_counts,
        })

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "summary": {
            "total_states_and_uts": len(states_list),
            "states_with_crop_records": sum(1 for s in cov_states if s["crop_records"] > 0),
            "total_districts": sum(s["total_districts"] for s in cov_states),
            "districts_with_crop_records": sum(s["districts_with_crop_data"] for s in cov_states),
            "districts_with_soil_data": sum(s["districts_with_soil"] for s in cov_states),
            "total_unified_records": int(len(comb)),
            "unique_crops": int(comb["crop"].nunique()),
            "min_year": int(comb["crop_year"].min()),
            "max_year": int(comb["crop_year"].max()),
            "tier_breakdown": tier_counts,
        },
        "states": cov_states,
        "districts": cov_districts,
    }
    COVERAGE_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Coverage report saved: {COVERAGE_JSON}")
    print("Coverage summary:", json.dumps(report["summary"], indent=2))

    if REGISTRY_JSON.exists():
        reg = json.loads(REGISTRY_JSON.read_text(encoding="utf-8"))
        for src in reg.get("sources", []):
            if src["id"] == "des_apy_primary":
                src["record_count"] = int((comb["source_id"] == "des_apy_primary").sum())
            elif src["id"] == "des_apy_supplemental":
                src["record_count"] = int((comb["source_id"] == "des_apy_supplemental").sum())
            elif src["id"] == "lgd_geography":
                src["record_count"] = report["summary"]["total_districts"]
            elif src["id"] == "soil_health_card":
                src["record_count"] = len(shc_map)
        REGISTRY_JSON.write_text(json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
