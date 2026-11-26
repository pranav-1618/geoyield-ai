"""Train the crop yield regression model (Scikit-learn).

Datasets:
  1. Primary (1997-98 to 2020-21): backend/ml/datasets/india_agriculture_crop_production.csv
     Updated India district-wise APY data (Ministry of Agriculture / Kaggle).
  2. Supplemental (1997 to 2015): backend/ml/datasets/crop_production.csv
     Included so crops/districts not present in the 56-crop updated CSV (e.g. Paddy, fruits,
     vegetables, spices) remain supported without losing any crop from the UI.

Target = Production / Area (tonnes per hectare). Rows not measured in Tonnes/Hectare
(Coconut = nuts; Cotton(lint), Jute, Mesta = bales) are excluded.
Evaluation uses a strict time-based split (test = latest full years >= 2018) with no leakage.
After computing honest hold-out metrics, the final model is refitted on all clean data with
exponential recency weighting so predictions reflect the latest available years.
"""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder, TargetEncoder

ROOT = Path(__file__).resolve().parents[2]
NEW_CSV = ROOT / "ml" / "datasets" / "india_agriculture_crop_production.csv"
OLD_CSV = ROOT / "ml" / "datasets" / "crop_production.csv"
OUT = ROOT / "models_store"
CAT = ["state", "season", "crop"]
FEATURES = ["state", "district", "season", "crop", "crop_year"]
LOAD_COLS = FEATURES + ["area_hectares"]
NOT_TONNES = {"coconut", "cotton(lint)", "jute", "mesta"}
MIN_YEAR_ROWS = 5000


def _clean_text(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.replace(r"\s+", " ", regex=True)


def _load_combined() -> tuple[pd.DataFrame, int, str]:
    frames = []
    rows_raw = 0
    dataset_label = NEW_CSV.name if NEW_CSV.exists() else OLD_CSV.name

    if NEW_CSV.exists():
        dn = pd.read_csv(NEW_CSV)
        rows_raw += len(dn)
        dn = dn.dropna(subset=["State", "District", "Crop", "Year", "Season", "Area", "Production"])
        dn = dn[(dn["Area Units"] == "Hectare") & (dn["Production Units"] == "Tonnes")]
        dn = dn.rename(columns={
            "State": "state", "District": "district", "Crop": "crop",
            "Year": "year_str", "Season": "season", "Area": "area_hectares", "Production": "production",
        })
        dn["crop_year"] = dn["year_str"].astype(str).str.slice(0, 4).astype(int)
        for c in ("state", "district", "season", "crop"):
            dn[c] = _clean_text(dn[c])
        # Fix 2019-20 UT records mis-tagged under Telangana in the source CSV
        dn.loc[dn["district"].str.upper() == "DADRA AND NAGAR HAVELI", "state"] = "Dadra and Nagar Haveli"
        dn.loc[dn["district"].str.upper().isin(["DAMAN", "DIU"]), "state"] = "Daman and Diu"
        dn = dn[(dn["area_hectares"] > 0) & (dn["production"] >= 0) & (~dn["crop"].str.lower().isin(NOT_TONNES))]
        dn["yield"] = dn["production"] / dn["area_hectares"]
        dn["_src"] = 0
        frames.append(dn[LOAD_COLS + ["yield", "_src"]])

    if OLD_CSV.exists():
        do = pd.read_csv(OLD_CSV)
        do.columns = [c.strip() for c in do.columns]
        if not NEW_CSV.exists():
            rows_raw += len(do)
        do = do.rename(columns={
            "State_Name": "state", "District_Name": "district", "Season": "season",
            "Crop": "crop", "Area": "area_hectares", "Production": "production", "Crop_Year": "crop_year",
        })
        do = do.dropna(subset=["state", "district", "crop", "crop_year", "season", "area_hectares", "production"])
        do["crop_year"] = do["crop_year"].astype(int)
        for c in ("state", "district", "season", "crop"):
            do[c] = _clean_text(do[c])
        do["crop"] = do["crop"].replace({"Dry ginger": "Dry Ginger"})
        do = do[(do["area_hectares"] > 0) & (do["production"] >= 0) & (~do["crop"].str.lower().isin(NOT_TONNES))]
        do["yield"] = do["production"] / do["area_hectares"]
        do["_src"] = 1
        frames.append(do[LOAD_COLS + ["yield", "_src"]])

    if not frames:
        raise SystemExit(f"No yield dataset found in {ROOT / 'ml' / 'datasets'}")

    comb = pd.concat(frames, ignore_index=True)
    comb["_k"] = (
        comb["state"].str.lower() + "|" + comb["district"].str.lower() + "|" +
        comb["crop_year"].astype(str) + "|" + comb["season"].str.lower() + "|" + comb["crop"].str.lower()
    )
    comb = comb.sort_values("_src").drop_duplicates("_k").drop(columns=["_src", "_k", "area_hectares"])
    return comb, rows_raw, dataset_label


def _remove_outliers_per_crop(df: pd.DataFrame) -> pd.DataFrame:
    """Remove extreme per-crop data-entry outliers while keeping genuine high-yield crops."""
    clean = []
    for _, grp in df.groupby("crop"):
        if len(grp) < 10:
            clean.append(grp)
            continue
        q1, q3 = grp["yield"].quantile(0.25), grp["yield"].quantile(0.75)
        iqr = q3 - q1
        upper = min(q3 + 3.0 * max(iqr, 0.1), grp["yield"].quantile(0.995))
        clean.append(grp[(grp["yield"] >= 0) & (grp["yield"] <= upper)])
    return pd.concat(clean, ignore_index=True)


def _make_pipeline() -> Pipeline:
    pre = ColumnTransformer(
        [("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CAT),
         ("dist", TargetEncoder(random_state=42), ["district"])],
        remainder="passthrough",
    )
    return Pipeline([("pre", pre), ("reg", HistGradientBoostingRegressor(
        random_state=42,
        categorical_features=[0, 1, 2],
        max_iter=500,
        learning_rate=0.06,
        max_depth=10,
        min_samples_leaf=20,
        l2_regularization=0.1,
    ))])


def _recency_weights(years: pd.Series, min_year: int) -> np.ndarray:
    return np.exp(0.12 * (years.to_numpy(dtype=float) - float(min_year)))


def main() -> None:
    df, rows_raw, dataset_label = _load_combined()
    before = len(df)
    df = _remove_outliers_per_crop(df)
    print(f"Combined cleaned rows: {before} -> {len(df)} ({before - len(df)} outliers removed) | {df['crop'].nunique()} crops")

    # Identify full years for honest out-of-time evaluation (e.g. 2018-2019 holdout)
    year_counts = df.groupby("crop_year").size()
    full_years = sorted(year_counts[year_counts >= MIN_YEAR_ROWS].index.tolist())
    latest_full_year = int(max(full_years))
    cutoff = latest_full_year - 1

    eval_df = df[df["crop_year"].isin(full_years)]
    train = eval_df[eval_df["crop_year"] < cutoff]
    test = eval_df[eval_df["crop_year"] >= cutoff]
    print(f"Eval split: train < {cutoff} ({len(train)} rows) | test >= {cutoff} ({len(test)} rows)")

    min_year = int(df["crop_year"].min())
    eval_pipe = _make_pipeline()
    eval_pipe.fit(train[FEATURES], train["yield"], reg__sample_weight=_recency_weights(train["crop_year"], min_year))
    p = eval_pipe.predict(test[FEATURES])

    base = test["crop"].map(train.groupby("crop")["yield"].mean()).fillna(train["yield"].mean())
    metrics = {
        "dataset": f"{dataset_label} + {OLD_CSV.name}" if NEW_CSV.exists() and OLD_CSV.exists() else dataset_label,
        "rows_in_file": int(rows_raw),
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "total_clean_rows": int(len(df)),
        "n_crops": int(df["crop"].nunique()),
        "split": f"time-based: train years < {cutoff}, test years {cutoff}..{latest_full_year}",
        "MAE": round(float(mean_absolute_error(test["yield"], p)), 4),
        "RMSE": round(float(np.sqrt(mean_squared_error(test["yield"], p))), 4),
        "R2": round(float(r2_score(test["yield"], p)), 4),
        "baseline_crop_average_MAE": round(float(mean_absolute_error(test["yield"], base)), 4),
        "baseline_crop_average_R2": round(float(r2_score(test["yield"], base)), 4),
        "unit": "tonnes per hectare",
        "latest_full_year": latest_full_year,
        "note": "Uses state, district, season, crop and year (auto-filled to latest year) with recency weighting.",
    }

    # Refit final production model on ALL clean rows (including 2018-2020)
    final_pipe = _make_pipeline()
    final_pipe.fit(df[FEATURES], df["yield"], reg__sample_weight=_recency_weights(df["crop_year"], min_year))

    OUT.mkdir(exist_ok=True)
    joblib.dump({
        "pipeline": final_pipe,
        "features": FEATURES,
        "unit": metrics["unit"],
        "default_year": latest_full_year,
        "known_values": {c: sorted(df[c].unique().tolist()) for c in ["state", "district", "season", "crop"]},
    }, OUT / "yield_model.joblib")
    (OUT / "yield_metrics.json").write_text(json.dumps(metrics, indent=2))
    (OUT / "yield_options.json").write_text(json.dumps({
        "crops": sorted(df["crop"].unique().tolist()),
        "seasons": sorted(df["season"].unique().tolist()),
        "states": sorted(df["state"].unique().tolist()),
        "districts": {s: sorted(g["district"].unique().tolist()) for s, g in df.groupby("state")},
    }, indent=1))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
