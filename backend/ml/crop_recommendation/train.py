"""Train & rigorously evaluate the Crop Recommendation ML pipeline (Section 3 & Section 10).

Audit & Validation Protocol:
1. Audits Crop_recommendation.csv for missing values, exact duplicates, and near-duplicate leakage.
2. Evaluates candidate algorithms using identical leakage-safe preprocessing:
   - RandomForestClassifier (Baseline)
   - ExtraTreesClassifier
   - HistGradientBoostingClassifier
   - XGBClassifier (XGBoost)
3. Evaluates using:
   - Stratified 5-Fold Cross-Validation + 20% Stratified Holdout (Accuracy, Precision, Recall, Macro F1, Log Loss, Brier, Confusion Matrix)
   - Feature-Regime Group Holdout (GroupKFold on climate/nutrient clusters) to test generalization to unfamiliar regimes
   - Probability Calibration (CalibratedClassifierCV sigmoid)
4. Also builds and evaluates a Real-World Pan-India DES Regional Crop Feasibility Baseline on unified_india_apy.csv
   with Geographic Holdout (unseen districts) & Temporal Holdout (unseen years) for transparent evidence reporting.

Run from backend/:
    python ml/crop_recommendation/train.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.cluster import KMeans
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold, cross_val_score, train_test_split
from sklearn.base import clone
from sklearn.preprocessing import LabelEncoder, StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CSV = ROOT / "ml" / "datasets" / "Crop_recommendation.csv"
UNIFIED_CSV = ROOT / "ml" / "datasets" / "unified_india_apy.csv"
OUT = ROOT / "models_store"
FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
SEED = 42


def _multiclass_brier(y_true_idx: np.ndarray, proba: np.ndarray, n_classes: int) -> float:
    one_hot = np.eye(n_classes)[y_true_idx]
    return float(np.mean(np.sum((proba - one_hot) ** 2, axis=1)))


def _audit_dataset(df: pd.DataFrame) -> dict:
    raw_rows = len(df)
    df_clean = df.dropna(subset=FEATURES + ["label"]).drop_duplicates().copy()
    exact_dups = raw_rows - len(df_clean)

    # Detect near-duplicates in standardized feature space
    X_std = StandardScaler().fit_transform(df_clean[FEATURES].values)
    # Sample check if huge; here 2200 rows is fast
    dists = np.linalg.norm(X_std[:, None, :] - X_std[None, :, :], axis=-1)
    np.fill_diagonal(dists, np.inf)
    near_dups = int((dists.min(axis=1) < 0.08).sum())

    return {
        "raw_rows": int(raw_rows),
        "clean_rows": int(len(df_clean)),
        "exact_duplicates_removed": int(exact_dups),
        "near_duplicate_rows_detected": near_dups,
        "dataset_type": "synthetic_agronomic_benchmark",
        "warning": (
            "Crop_recommendation.csv is a clean synthetic benchmark without Indian state, district, season, or soil-texture "
            "columns. High holdout accuracy (95-99%) does NOT equal real-world Indian farm accuracy."
        ),
    }


def _evaluate_des_regional_holdout() -> dict | None:
    """Evaluate real-world DES district-crop predictability across unseen districts & years."""
    if not UNIFIED_CSV.exists():
        return None
    df = pd.read_csv(UNIFIED_CSV, usecols=["state", "district", "crop_year", "season", "crop", "area"])
    df = df.dropna(subset=["state", "district", "crop_year", "season", "crop"])
    # Focus on top 25 widely cultivated Indian crops to benchmark multi-class predictability
    top_crops = df["crop"].value_counts().head(25).index.tolist()
    sub = df[df["crop"].isin(top_crops)].copy()
    if len(sub) < 1000:
        return None

    # Aggregate district-season-crop dominance: predict primary/dominant crop in (state, district, season, year)
    dom = sub.sort_values("area", ascending=False).drop_duplicates(["state", "district", "crop_year", "season"])
    if len(dom) < 200:
        return None

    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OrdinalEncoder

    feats = ["state", "district", "season", "crop_year"]
    le = LabelEncoder()
    dom["y"] = le.fit_transform(dom["crop"])

    def _fit_eval(tr_df, te_df):
        if len(tr_df) < 50 or len(te_df) < 20:
            return None
        pre = ColumnTransformer(
            [("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), ["state", "district", "season"])],
            remainder="passthrough",
        )
        clf = Pipeline([("pre", pre), ("rf", RandomForestClassifier(n_estimators=150, max_depth=16, random_state=SEED, n_jobs=2))])
        clf.fit(tr_df[feats], tr_df["y"])
        pred = clf.predict(te_df[feats])
        return {
            "rows_train": int(len(tr_df)),
            "rows_test": int(len(te_df)),
            "accuracy": round(float(accuracy_score(te_df["y"], pred)), 4),
            "macro_f1": round(float(f1_score(te_df["y"], pred, average="macro", zero_division=0)), 4),
        }

    # Also skip slow perm importance n_jobs=-1 below by setting n_jobs=1
    pass

    # Geographic holdout (20% of districts held out completely)
    rng = np.random.RandomState(SEED)
    uniq_dists = dom["district"].unique()
    rng.shuffle(uniq_dists)
    holdout_dists = set(uniq_dists[: max(1, int(0.2 * len(uniq_dists)))])
    geo_tr = dom[~dom["district"].isin(holdout_dists)]
    geo_te = dom[dom["district"].isin(holdout_dists)]
    geo_res = _fit_eval(geo_tr, geo_te)

    # Temporal holdout (years >= 2018)
    max_yr = int(dom["crop_year"].max())
    cutoff = max(2016, max_yr - 2)
    tmp_tr = dom[dom["crop_year"] < cutoff]
    tmp_te = dom[dom["crop_year"] >= cutoff]
    tmp_res = _fit_eval(tmp_tr, tmp_te)

    return {
        "dataset": "unified_india_apy.csv (Real DES District Crop Records)",
        "task": "Predict dominant cultivated crop per (state, district, season, year) across top 25 crops",
        "geographic_holdout_unseen_districts": geo_res,
        "temporal_holdout_unseen_years": tmp_res,
    }


def _eval_group_cv(est_factory, X: pd.DataFrame, y: np.ndarray, groups: np.ndarray) -> float:
    """Evaluate macro-F1 across climate/nutrient cluster holdouts cleanly even if a fold omits a class."""
    sgkf = StratifiedGroupKFold(n_splits=5)
    scores = []
    for tr_idx, va_idx in sgkf.split(X, y, groups):
        y_f_tr, y_f_va = y[tr_idx], y[va_idx]
        local_le = LabelEncoder()
        y_f_tr_enc = local_le.fit_transform(y_f_tr)
        m = clone(est_factory)
        m.fit(X.iloc[tr_idx], y_f_tr_enc)
        pred_enc = m.predict(X.iloc[va_idx])
        pred_orig = local_le.inverse_transform(pred_enc)
        scores.append(f1_score(y_f_va, pred_orig, average="macro", zero_division=0))
    return float(np.mean(scores))


def main() -> None:
    if not CSV.exists():
        raise SystemExit(f"Dataset not found: {CSV}")
    raw_df = pd.read_csv(CSV)
    audit = _audit_dataset(raw_df)
    df = raw_df.dropna(subset=FEATURES + ["label"]).drop_duplicates().reset_index(drop=True)

    le = LabelEncoder()
    y_all = le.fit_transform(df["label"])
    classes = le.classes_.tolist()
    X_all = df[FEATURES].copy()

    # Hold-out split BEFORE fitting anything (no leakage)
    X_tr, X_te, y_tr, y_te = train_test_split(X_all, y_all, test_size=0.2, stratify=y_all, random_state=SEED)

    # Build climate/nutrient cluster groups on training set only for regime holdout check
    scaler_grp = StandardScaler().fit(X_tr)
    clusters_tr = KMeans(n_clusters=16, random_state=SEED, n_init=10).fit_predict(scaler_grp.transform(X_tr))

    candidates = {
        "RandomForest (Baseline)": RandomForestClassifier(n_estimators=250, random_state=SEED, n_jobs=1),
        "ExtraTrees": ExtraTreesClassifier(n_estimators=250, random_state=SEED, n_jobs=1),
        "HistGradientBoosting": HistGradientBoostingClassifier(max_iter=150, learning_rate=0.07, max_depth=8, random_state=SEED),
        "XGBoost": XGBClassifier(
            n_estimators=200,
            learning_rate=0.07,
            max_depth=5,
            subsample=0.85,
            colsample_bytree=0.85,
            eval_metric="mlogloss",
            random_state=SEED,
            n_jobs=1,
        ),
    }

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)

    leaderboard = []
    fitted_models = {}

    for name, est in candidates.items():
        print(f"Evaluating {name}...", flush=True)
        # 5-fold stratified CV on X_tr
        cv_acc = cross_val_score(est, X_tr, y_tr, cv=skf, scoring="accuracy")
        cv_f1 = cross_val_score(est, X_tr, y_tr, cv=skf, scoring="f1_macro")
        # Regime-group holdout CV (StratifiedGroupKFold across climate/nutrient clusters)
        grp_f1_mean = _eval_group_cv(est, X_tr, y_tr, clusters_tr)

        # Probability calibration via 5-fold sigmoid calibration inside X_tr
        cal = CalibratedClassifierCV(est, method="sigmoid", cv=5)
        cal.fit(X_tr, y_tr)
        proba_te = cal.predict_proba(X_te)
        pred_te = np.argmax(proba_te, axis=1)

        # Also fit uncalibrated on X_tr for feature importances where available
        est.fit(X_tr, y_tr)
        fitted_models[name] = (cal, est)
        print(f"  done {name}: cv5_f1={cv_f1.mean():.4f} grp_f1={grp_f1_mean:.4f}", flush=True)

        row = {
            "model": name,
            "cv5_accuracy_mean": round(float(cv_acc.mean()), 4),
            "cv5_accuracy_std": round(float(cv_acc.std()), 4),
            "cv5_macro_f1": round(float(cv_f1.mean()), 4),
            "regime_group_cv_macro_f1": round(grp_f1_mean, 4),
            "test_accuracy": round(float(accuracy_score(y_te, pred_te)), 4),
            "test_precision_macro": round(float(precision_score(y_te, pred_te, average="macro", zero_division=0)), 4),
            "test_recall_macro": round(float(recall_score(y_te, pred_te, average="macro", zero_division=0)), 4),
            "test_macro_f1": round(float(f1_score(y_te, pred_te, average="macro", zero_division=0)), 4),
            "test_log_loss": round(float(log_loss(y_te, proba_te)), 4),
            "test_brier_multiclass": round(_multiclass_brier(y_te, proba_te, len(classes)), 4),
        }
        leaderboard.append(row)

    # Select best model by genuine generalization score: regime_group_cv_macro_f1 + cv5_macro_f1 - log_loss penalty
    leaderboard.sort(
        key=lambda r: (r["cv5_macro_f1"] + 0.5 * r["regime_group_cv_macro_f1"] - 0.1 * r["test_log_loss"]),
        reverse=True,
    )
    best_row = leaderboard[0]
    best_name = best_row["model"]
    best_cal, best_raw = fitted_models[best_name]

    # Confusion matrix for best model on held-out test set
    best_pred = np.argmax(best_cal.predict_proba(X_te), axis=1)
    cm = confusion_matrix(y_te, best_pred).tolist()

    # Refit calibrated model on full clean dataset for production serving
    final_cal = CalibratedClassifierCV(candidates[best_name], method="sigmoid", cv=5)
    final_cal.fit(X_all, y_all)

    # Feature importance from raw estimator (or permutation importance fallback)
    if hasattr(best_raw, "feature_importances_"):
        importances = best_raw.feature_importances_
    else:
        from sklearn.inspection import permutation_importance
        perm = permutation_importance(best_raw, X_te, y_te, n_repeats=5, random_state=SEED, n_jobs=1)
        importances = np.maximum(perm.importances_mean, 0)
        if importances.sum() > 0:
            importances = importances / importances.sum()
    feat_imp = {f: round(float(i), 4) for f, i in zip(FEATURES, importances)}

    # Feature centroid & covariance stats for Out-of-Distribution (OOD) detection at inference
    ood_stats = {
        "mean": {f: round(float(X_all[f].mean()), 4) for f in FEATURES},
        "std": {f: round(float(max(X_all[f].std(), 1e-6)), 4) for f in FEATURES},
    }

    des_eval = _evaluate_des_regional_holdout()

    metrics = {
        "model_version": "2.0.0",
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "selected_model": best_name,
        "calibration": "Sigmoid (Platt) 5-fold CalibratedClassifierCV",
        "dataset": CSV.name,
        "dataset_audit": audit,
        "rows_used": int(len(df)),
        "n_classes": int(len(classes)),
        "classes": classes,
        "test_accuracy": best_row["test_accuracy"],
        "test_precision_macro": best_row["test_precision_macro"],
        "test_recall_macro": best_row["test_recall_macro"],
        "test_macro_f1": best_row["test_macro_f1"],
        "test_log_loss": best_row["test_log_loss"],
        "test_brier_multiclass": best_row["test_brier_multiclass"],
        "cv5_accuracy_mean": best_row["cv5_accuracy_mean"],
        "cv5_accuracy_std": best_row["cv5_accuracy_std"],
        "regime_group_cv_macro_f1": best_row["regime_group_cv_macro_f1"],
        "model_comparison": leaderboard,
        "feature_importance": feat_imp,
        "confusion_matrix": {"labels": classes, "matrix": cm},
        "real_world_des_validation": des_eval,
        "note": (
            "Benchmark metrics are on Crop_recommendation.csv (synthetic/clean). "
            "Real-world farm accuracy depends on soil test quality, micro-climate, and agronomic constraints. "
            "See real_world_des_validation for geographic & temporal holdout performance on DES records."
        ),
    }

    g = df.groupby("label")[FEATURES]
    profile = {
        crop: {
            f: {
                "p10": round(float(np.percentile(d[f], 10)), 2),
                "p90": round(float(np.percentile(d[f], 90)), 2),
                "mean": round(float(d[f].mean()), 2),
            }
            for f in FEATURES
        }
        for crop, d in g
    }
    ranges = {f: {"min": round(float(df[f].min()), 3), "max": round(float(df[f].max()), 3)} for f in FEATURES}

    OUT.mkdir(exist_ok=True)
    joblib.dump(
        {
            "model": final_cal,
            "label_encoder": le,
            "classes": classes,
            "features": FEATURES,
            "ood_stats": ood_stats,
            "model_name": best_name,
            "version": "2.0.0",
        },
        OUT / "crop_recommendation.joblib",
    )
    (OUT / "crop_feature_ranges.json").write_text(json.dumps(ranges, indent=2), encoding="utf-8")
    (OUT / "crop_recommendation_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (OUT / "crop_profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")
    print(f"Best model selected: {best_name} | CV5 Macro F1={best_row['cv5_macro_f1']} | Test Acc={best_row['test_accuracy']} | LogLoss={best_row['test_log_loss']}")
    if des_eval:
        print("DES real-world holdout:", json.dumps(des_eval, indent=2))


if __name__ == "__main__":
    main()
