"""Builds backend/app/data/district_soil.csv from Soil Health Card CSV/XLSX files.

Delegates directly to the upgraded Pan-India Data Importer (ml/importers/import_data.py)
so LGD district canonicalization, EC/OC/micronutrient aggregation, and data provenance
are handled uniformly across all 28 States and 8 Union Territories.

Usage (from backend/):
    python ml/soil_data/import_shc.py "C:\\path\\shc_data.csv" [--state Telangana]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.importers.import_data import import_shc  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Import Soil Health Card CSV/XLSX files into Pan-India district_soil.csv")
    ap.add_argument("files", nargs="+", help="SHC CSV or XLSX file path(s)")
    ap.add_argument("--state", default=None, help="State name (only needed if the file lacks a State column)")
    args = ap.parse_args()
    ok = import_shc(args.files, state_override=args.state)
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
