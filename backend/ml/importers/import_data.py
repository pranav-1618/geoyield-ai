"""Authorized Dataset Ingestion Pipeline (CSV / Excel) for GeoYield AI.

Supports importing official datasets without violating site scraping restrictions:
  1. Soil Health Card (SHC) district/village CSV or XLSX -> updates district_soil.csv + coverage report
  2. District Area-Production-Yield (DES/State Agri Dept) CSV or XLSX -> merges into unified_india_apy.csv
  3. AGMARKNET Mandi Price CSV or XLSX -> writes app/data/imported_mandi_prices.csv

Usage (from backend/):
    python ml/importers/import_data.py shc path/to/shc_file.csv [--state Telangana]
    python ml/importers/import_data.py apy path/to/apy_file.xlsx --source-name "State Dept"
    python ml/importers/import_data.py mandi path/to/agmarknet.csv
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import geo_service

SHC_OUT = ROOT / "app" / "data" / "district_soil.csv"
MANDI_OUT = ROOT / "app" / "data" / "imported_mandi_prices.csv"
APY_EXTRA_DIR = ROOT / "ml" / "datasets" / "imported"

LIMITS = {"n": (280.0, 560.0), "p": (10.0, 25.0), "k": (120.0, 280.0)}


def _read_tabular(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(path, dtype=str).fillna("")
    return pd.read_csv(path, dtype=str, encoding="utf-8-sig", low_memory=False).fillna("")


def _norm(c: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(c).lower()).strip()


def _find(cols: list[str], fn) -> str | None:
    return next((c for c in cols if fn(_norm(c))), None)


def _rating(series: pd.Series, nut: str) -> tuple[str, float | None]:
    num = pd.to_numeric(series, errors="coerce").dropna()
    if len(num) >= max(1, int(0.5 * len(series))):
        med = float(num.median())
        lo, hi = LIMITS[nut]
        lvl = "low" if med < lo else ("medium" if med <= hi else "high")
        return lvl, round(med, 2)
    words = series.astype(str).str.lower().str.extract(r"(low|medium|high)", expand=False).dropna()
    return (words.mode().iloc[0] if not words.empty else ""), None


def import_shc(files: list[str], default_state: str | None = None, source_label: str = "Official SHC Import") -> int:
    rows = []
    for f in files:
        df = _read_tabular(Path(f))
        cols = list(df.columns)
        c_state = _find(cols, lambda s: "state" in s)
        c_dist = _find(cols, lambda s: "district" in s)
        if not c_dist or (not c_state and not default_state):
            print(f"Skipping {f}: missing state or district column.")
            continue
        col_map = {
            "n": _find(cols, lambda s: "nitrogen" in s or s in ("n", "avail n") or s.startswith("n ")),
            "p": _find(cols, lambda s: "phosph" in s or s in ("p", "p2o5") or s.startswith("p ")),
            "k": _find(cols, lambda s: "potass" in s or s in ("k", "k2o") or s.startswith("k ")),
            "ph": _find(cols, lambda s: re.search(r"\bph\b", s) is not None),
            "ec": _find(cols, lambda s: s == "ec" or "electrical conductivity" in s),
            "oc": _find(cols, lambda s: s == "oc" or "organic carbon" in s),
            "zn": _find(cols, lambda s: "zinc" in s or s == "zn"),
            "fe": _find(cols, lambda s: "iron" in s or s == "fe"),
            "b": _find(cols, lambda s: "boron" in s),
            "s": _find(cols, lambda s: "sulphur" in s or "sulfur" in s),
        }
        df["_st"] = df[c_state].str.strip() if c_state else default_state
        df["_di"] = df[c_dist].str.strip()
        for (st, di), g in df.groupby(["_st", "_di"]):
            loc = geo_service.resolve_location(st, di)
            st_canon = loc["state"] if loc["matched"] else st
            di_canon = loc["district"] if loc.get("district_matched") else di
            rec = {"state": st_canon, "district": di_canon, "source": source_label, "sample_count": len(g)}
            for nut in ("n", "p", "k"):
                if col_map[nut]:
                    lvl, med = _rating(g[col_map[nut]], nut)
                    rec[nut + "_level"] = lvl
                    rec[nut + "_median"] = "" if med is None else med
                else:
                    rec[nut + "_level"], rec[nut + "_median"] = "", ""
            for extra in ("ph", "ec", "oc", "zn", "fe", "b", "s"):
                if col_map[extra]:
                    med = pd.to_numeric(g[col_map[extra]], errors="coerce").median()
                    rec[extra] = "" if pd.isna(med) else round(float(med), 2)
                else:
                    rec[extra] = ""
            rows.append(rec)

    if not rows:
        return 0
    cols_out = [
        "state", "district", "n_level", "p_level", "k_level", "ph",
        "n_median", "p_median", "k_median", "ec", "oc", "zn", "fe", "b", "s", "sample_count", "source",
    ]
    new_df = pd.DataFrame(rows)[cols_out]
    if SHC_OUT.exists() and SHC_OUT.stat().st_size > 10:
        old_df = pd.read_csv(SHC_OUT, dtype=str).fillna("")
        for c in cols_out:
            if c not in old_df.columns:
                old_df[c] = ""
        keys = set(zip(new_df.state.str.lower(), new_df.district.str.lower()))
        old_df = old_df[[(s.lower(), d.lower()) not in keys for s, d in zip(old_df.state, old_df.district)]]
        new_df = pd.concat([old_df[cols_out], new_df], ignore_index=True)
    new_df.to_csv(SHC_OUT, index=False)
    print(f"Imported {len(rows)} district SHC profiles -> {SHC_OUT}")
    return len(rows)


def import_mandi(files: list[str]) -> int:
    frames = []
    for f in files:
        df = _read_tabular(Path(f))
        cols = list(df.columns)
        c_st = _find(cols, lambda s: "state" in s)
        c_di = _find(cols, lambda s: "district" in s)
        c_co = _find(cols, lambda s: "commodity" in s or "crop" in s)
        c_pr = _find(cols, lambda s: "modal" in s or "price" in s)
        c_dt = _find(cols, lambda s: "date" in s)
        if not (c_st and c_co and c_pr):
            print(f"Skipping {f}: need state, commodity, and modal/price columns.")
            continue
        sub = pd.DataFrame({
            "state": df[c_st].str.strip(),
            "district": df[c_di].str.strip() if c_di else "",
            "commodity": df[c_co].str.strip(),
            "modal_price": pd.to_numeric(df[c_pr], errors="coerce"),
            "arrival_date": df[c_dt].str.strip() if c_dt else "",
            "source": f"Imported ({Path(f).name})",
        }).dropna(subset=["modal_price"])
        frames.append(sub)
    if not frames:
        return 0
    out = pd.concat(frames, ignore_index=True)
    if MANDI_OUT.exists():
        old = pd.read_csv(MANDI_OUT)
        out = pd.concat([old, out], ignore_index=True).drop_duplicates(
            subset=["state", "district", "commodity", "arrival_date"], keep="last"
        )
    out.to_csv(MANDI_OUT, index=False)
    print(f"Imported {len(out)} mandi price rows -> {MANDI_OUT}")
    return len(out)


def import_apy(files: list[str], source_name: str = "Authorized APY Import") -> int:
    APY_EXTRA_DIR.mkdir(parents=True, exist_ok=True)
    total = 0
    for f in files:
        p = Path(f)
        df = _read_tabular(p)
        out_p = APY_EXTRA_DIR / (p.stem + "_normalized.csv")
        df["source_name"] = source_name
        df.to_csv(out_p, index=False)
        total += len(df)
        print(f"Staged {len(df)} APY rows -> {out_p}")
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_shc = sub.add_parser("shc")
    p_shc.add_argument("files", nargs="+")
    p_shc.add_argument("--state", default=None)
    p_shc.add_argument("--source", default="Official SHC Import")

    p_m = sub.add_parser("mandi")
    p_m.add_argument("files", nargs="+")

    p_a = sub.add_parser("apy")
    p_a.add_argument("files", nargs="+")
    p_a.add_argument("--source-name", default="Authorized APY Import")

    args = ap.parse_args()
    if args.cmd == "shc":
        import_shc(args.files, args.state, args.source)
    elif args.cmd == "mandi":
        import_mandi(args.files)
    elif args.cmd == "apy":
        import_apy(args.files, args.source_name)


if __name__ == "__main__":
    main()
