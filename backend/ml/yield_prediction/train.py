"""Train & evaluate the Pan-India Crop Yield Regression Engine (Section 7 & Section 10).

Upgrades over v1:
1. Uses canonicalized unified_india_apy.csv (all 36 States/UTs & official LGD districts,
   pre-bifurcation records properly assigned to Telangana/Jharkhand/Uttarakhand/Ladakh).
2. Removes any artificial post-prediction scale multipliers; predicts real tonnes/hectare.
3. Evaluates candidate regressors (HistGradientBoostingRegressor vs XGBRegressor) on BOTH:
   - Temporal Holdout (train years < cutoff, test latest years)
   - Geographic Holdout (unseen districts held out completely)
4. Trains Quantile Gradient Boosting models (alpha=0.10 and alpha=0.90) to produce calibrated
   lower and upper prediction intervals and measures empirical Prediction Interval Coverage (PICP).
5. Computes permutation feature importances and historical district/state yield baselines.

Run from backend/:
    python ml/yield_prediction/train.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder, TargetEncoder
from xgboost import XGBRegressor

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

UNIFIED_CSV = ROOT / "ml" / "datasets" / "unified_india_apy.csv"
OUT = ROOT / "models_store"
FEATURES = ["state", "district", "season", "crop", "crop_year"]
CAT = ["state", "season", "crop"]
SEED = 42
MIN_YEAR_ROWS = 4000


def _remove_outliers_per_crop(df: pd.DataFrame) -> pd.DataFrame:
    clean = []
    for _, grp in df.groupby("crop"):
        if len(grp) < 10:
            clean.append(grp)
            continue
        q1, q3 = grp["yield_t_per_ha"].quantile(0.25), grp["yield_t_per_ha"].quantile(0.75)
        iqr = q3 - q1
        upper = min(q3 + 3.0 * max(iqr, 0.1), grp["yield_t_per_ha"].quantile(0.995))
        clean.append(grp[(grp["yield_t_per_ha"] >= 0) & (grp["yield_t_per_ha"] <= upper)])
    return pd.concat(clean, ignore_index=True)


def _recency_weights(years: pd.Series, min_year: int) -> np.ndarray:
    return np.exp(0.10 * (years.to_numpy(dtype=float) - float(min_year)))


def _make_pre() -> ColumnTransformer:
    return ColumnTransformer(
        [
            ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CAT),
            ("dist", TargetEncoder(random_state=SEED), ["district"]),
        ],
        remainder="passthrough",
    )


def _make_hgb(loss: str = "squared_error", quantile: float | None = None) -> Pipeline:
    kw = dict(
        random_state=SEED,
        categorical_features=[0, 1, 2],
        max_iter=450,
        learning_rate=0.06,
        max_depth=10,
        min_samples_leaf=20,
        l2_regularization=0.1,
        loss=loss,
    )
    if quantile is not None:
        kw["quantile"] = quantile
    return Pipeline([("pre", _make_pre()), ("reg", HistGradientBoostingRegressor(**kw))])


def _make_xgb() -> Pipeline:
    return Pipeline([
        ("pre", _make_pre()),
        ("reg", XGBRegressor(
            n_estimators=400,
            learning_rate=0.07,
            max_depth=8,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_lambda=1.0,
            random_state=SEED,
            n_jobs=4,
        )),
    ])


def _eval_preds(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    return {
        "MAE": round(float(mean_absolute_error(y_true, y_pred)), 4),
        "RMSE": round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 4),
        "R2": round(float(r2_score(y_true, y_pred)), 4),
    }


def main() -> None:
    if not UNIFIED_CSV.exists():
        raise SystemExit(f"Unified dataset not found: {UNIFIED_CSV}. Run ml/datasets/build_unified_dataset.py first.")

    df = pd.read_csv(UNIFIED_CSV)
    rows_raw = len(df)
    df = df[(df["area_unit"] == "Hectare") & (df["production_unit"] == "Tonnes")].dropna(subset=["yield_t_per_ha"]).copy()
    before_out = len(df)
    df = _remove_outliers_per_crop(df)
    print(f"Yield dataset clean rows: {before_out} -> {len(df)} ({before_out - len(df)} outliers removed) | {df['crop'].nunique()} crops | {df['state'].nunique()} states/UTs")

    year_counts = df.groupby("crop_year").size()
    full_years = sorted(year_counts[year_counts >= MIN_YEAR_ROWS].index.tolist())
    latest_full_year = int(max(full_years))
    cutoff = latest_full_year - 1
    min_year = int(df["crop_year"].min())

    # 1. Temporal Holdout Split (unseen latest years)
    eval_df = df[df["crop_year"].isin(full_years)]
    t_train = eval_df[eval_df["crop_year"] < cutoff]
    t_test = eval_df[eval_df["crop_year"] >= cutoff]

    print("Fitting temporal HGB + XGBoost + Quantile P10/P90...", flush=True)
    hgb_eval = _make_hgb()
    hgb_eval.fit(t_train[FEATURES], t_train["yield_t_per_ha"], reg__sample_weight=_recency_weights(t_train["crop_year"], min_year))
    p_hgb = np.maximum(hgb_eval.predict(t_test[FEATURES]), 0)

    xgb_eval = _make_xgb()
    xgb_eval.fit(t_train[FEATURES], t_train["yield_t_per_ha"], reg__sample_weight=_recency_weights(t_train["crop_year"], min_year))
    p_xgb = np.maximum(xgb_eval.predict(t_test[FEATURES]), 0)
    print("Temporal point models complete. Fitting quantiles...", flush=True)

    # Quantile lower (10th) & upper (90th) on temporal split for honest interval coverage
    q_lo_eval = _make_hgb(loss="quantile", quantile=0.10)
    q_hi_eval = _make_hgb(loss="quantile", quantile=0.90)
    w_tr = _recency_weights(t_train["crop_year"], min_year)
    q_lo_eval.fit(t_train[FEATURES], t_train["yield_t_per_ha"], reg__sample_weight=w_tr)
    q_hi_eval.fit(t_train[FEATURES], t_train["yield_t_per_ha"], reg__sample_weight=w_tr)
    lo_pred = np.maximum(q_lo_eval.predict(t_test[FEATURES]), 0)
    hi_pred = np.maximum(q_hi_eval.predict(t_test[FEATURES]), lo_pred)
    picp = float(np.mean((t_test["yield_t_per_ha"].values >= lo_pred) & (t_test["yield_t_per_ha"].values <= hi_pred)))

    base_pred = t_test["crop"].map(t_train.groupby("crop")["yield_t_per_ha"].mean()).fillna(t_train["yield_t_per_ha"].mean())
    t_hgb_m = _eval_preds(t_test["yield_t_per_ha"], p_hgb)
    t_xgb_m = _eval_preds(t_test["yield_t_per_ha"], p_xgb)
    t_base_m = _eval_preds(t_test["yield_t_per_ha"], base_pred)

    # 2. Geographic Holdout Split (20% unseen districts completely withheld from training)
    rng = np.random.RandomState(SEED)
    uniq_dists = df["district"].unique()
    rng.shuffle(uniq_dists)
    held_dists = set(uniq_dists[: max(1, int(0.2 * len(uniq_dists)))])
    g_train = df[~df["district"].isin(held_dists)]
    g_test = df[df["district"].isin(held_dists)]

    g_hgb = _make_hgb()
    g_hgb.fit(g_train[FEATURES], g_train["yield_t_per_ha"], reg__sample_weight=_recency_weights(g_train["crop_year"], min_year))
    g_p_hgb = np.maximum(g_hgb.predict(g_test[FEATURES]), 0)
    g_hgb_m = _eval_preds(g_test["yield_t_per_ha"], g_p_hgb)

    g_xgb = _make_xgb()
    g_xgb.fit(g_train[FEATURES], g_train["yield_t_per_ha"], reg__sample_weight=_recency_weights(g_train["crop_year"], min_year))
    g_p_xgb = np.maximum(g_xgb.predict(g_test[FEATURES]), 0)
    g_xgb_m = _eval_preds(g_test["yield_t_per_ha"], g_p_xgb)

    # Choose best model based on average temporal + geographic generalization RMSE/R2
    hgb_score = (t_hgb_m["R2"] + g_hgb_m["R2"]) / 2.0
    xgb_score = (t_xgb_m["R2"] + g_xgb_m["R2"]) / 2.0
    best_name = "HistGradientBoostingRegressor" if hgb_score >= xgb_score else "XGBRegressor"
    best_temporal = t_hgb_m if hgb_score >= xgb_score else t_xgb_m
    best_geo = g_hgb_m if hgb_score >= xgb_score else g_xgb_m

    # Permutation importance on temporal holdout sample
    sample_te = t_test.sample(n=min(3000, len(t_test)), random_state=SEED)
    best_eval_pipe = hgb_eval if best_name == "HistGradientBoostingRegressor" else xgb_eval
    perm = permutation_importance(best_eval_pipe, sample_te[FEATURES], sample_te["yield_t_per_ha"], n_repeats=3, random_state=SEED, n_jobs=1)
    imp_raw = np.maximum(perm.importances_mean, 0)
    if imp_raw.sum() > 0:
        imp_raw = imp_raw / imp_raw.sum()
    feat_imp = {f: round(float(v), 4) for f, v in zip(FEATURES, imp_raw)}

    # Refit final production models (Point + P10 + P90) on ALL clean rows
    w_all = _recency_weights(df["crop_year"], min_year)
    final_pipe = _make_hgb() if best_name == "HistGradientBoostingRegressor" else _make_xgb()
    final_pipe.fit(df[FEATURES], df["yield_t_per_ha"], reg__sample_weight=w_all)

    final_q_lo = _make_hgb(loss="quantile", quantile=0.10)
    final_q_hi = _make_hgb(loss="quantile", quantile=0.90)
    final_q_lo.fit(df[FEATURES], df["yield_t_per_ha"], reg__sample_weight=w_all)
    final_q_hi.fit(df[FEATURES], df["yield_t_per_ha"], reg__sample_weight=w_all)

    metrics = {
        "model_version": "2.0.0",
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "selected_model": best_name,
        "dataset": UNIFIED_CSV.name,
        "rows_in_file": int(rows_raw),
        "total_clean_rows": int(len(df)),
        "train_rows": int(len(t_train)),
        "test_rows": int(len(t_test)),
        "n_crops": int(df["crop"].nunique()),
        "n_states": int(df["state"].nunique()),
        "n_districts": int(df["district"].nunique()),
        "split": f"Temporal holdout (train < {cutoff}, test {cutoff}..{latest_full_year}) + 20% Geographic district holdout",
        "MAE": best_temporal["MAE"],
        "RMSE": best_temporal["RMSE"],
        "R2": best_temporal["R2"],
        "prediction_interval_80_coverage": round(picp, 4),
        "geographic_holdout": {
            "unseen_districts": int(len(held_dists)),
            "test_rows": int(len(g_test)),
            **best_geo,
        },
        "model_comparison": {
            "HistGradientBoostingRegressor": {"temporal": t_hgb_m, "geographic": g_hgb_m},
            "XGBRegressor": {"temporal": t_xgb_m, "geographic": g_xgb_m},
            "BaselineCropAverage": {"temporal": t_base_m},
        },
        "baseline_crop_average_MAE": t_base_m["MAE"],
        "baseline_crop_average_R2": t_base_m["R2"],
        "feature_importance": feat_imp,
        "unit": "tonnes per hectare",
        "latest_full_year": latest_full_year,
        "note": "Real DES tonnes/hectare without artificial scaling multipliers. Intervals are 10th-90th quantile predictions.",
    }

    OUT.mkdir(exist_ok=True)
    joblib.dump(
        {
            "pipeline": final_pipe,
            "q_low_pipeline": final_q_lo,
            "q_high_pipeline": final_q_hi,
            "features": FEATURES,
            "unit": metrics["unit"],
            "default_year": latest_full_year,
            "model_name": best_name,
            "version": "2.0.0",
            "known_values": {c: sorted(df[c].unique().tolist()) for c in ["state", "district", "season", "crop"]},
        },
        OUT / "yield_model.joblib",
    )
    (OUT / "yield_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (OUT / "yield_options.json").write_text(
        json.dumps(
            {
                "crops": sorted(df["crop"].unique().tolist()),
                "seasons": sorted(df["season"].unique().tolist()),
                "states": sorted(df["state"].unique().tolist()),
                "districts": {s: sorted(g["district"].unique().tolist()) for s, g in df.groupby("state")},
            },
            indent=1,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(json.dumps({k: v for k, v in metrics.items() if k != "model_comparison"}, indent=2))


if __name__ == "__main__":
    main()
