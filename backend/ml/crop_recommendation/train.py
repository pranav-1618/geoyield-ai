"""Train & rigorously evaluate the Crop Recommendation ML pipeline.

Audit & Validation Protocol:
1. Audits Crop_recommendation.csv for missing values, exact duplicates, and near-duplicate leakage.
2. Evaluates candidate algorithms using identical leakage-safe preprocessing:
   - RandomForestClassifier (Baseline)
   - ExtraTreesClassifier
   - HistGradientBoostingClassifier
   - XGBClassifier (XGBoost)
3. Evaluates using:
   - Stratified 5-Fold Cross-Validation + untouched 20% Stratified Holdout
     (Accuracy, Macro Precision/Recall/F1, Per-Class P/R/F1, Log Loss, Multiclass Brier, ECE, Confusion Matrix)
   - Cluster Group Holdout (StratifiedGroupKFold on climate/nutrient clusters)
   - Within-Crop Environmental Regime Holdout (quantile extrapolation across all 22 crops)
   - Out-of-Distribution (OOD) detection evaluation (in-distribution FPR vs OOD TPR)
   - Probability Calibration (CalibratedClassifierCV sigmoid)
4. Evaluates Real-World Pan-India DES Regional Crop Predictability on unified_india_apy.csv:
   - Enriched with district (latitude, longitude) coordinates instead of raw district IDs
   - Leakage-free training-only state-season priors
   - Strictly untouched 20% Unseen-District Geographic Holdout + Temporal Holdout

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
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    top_k_accuracy_score,
)
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold, StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OrdinalEncoder, StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import geo_service

CSV = ROOT / "ml" / "datasets" / "Crop_recommendation.csv"
UNIFIED_CSV = ROOT / "ml" / "datasets" / "unified_india_apy.csv"
OUT = ROOT / "models_store"
FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
SEED = 42


def _multiclass_brier(y_true_idx: np.ndarray, proba: np.ndarray, n_classes: int) -> float:
    one_hot = np.eye(n_classes)[y_true_idx]
    return float(np.mean(np.sum((proba - one_hot) ** 2, axis=1)))


def _expected_calibration_error(y_true_idx: np.ndarray, proba: np.ndarray, n_bins: int = 10) -> float:
    conf = np.max(proba, axis=1)
    preds = np.argmax(proba, axis=1)
    acc = (preds == y_true_idx).astype(float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true_idx)
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (conf > lo) & (conf <= hi) if i > 0 else (conf >= lo) & (conf <= hi)
        if np.any(mask):
            ece += (np.sum(mask) / n) * abs(float(np.mean(acc[mask])) - float(np.mean(conf[mask])))
    return round(float(ece), 4)


def _audit_dataset(df: pd.DataFrame) -> dict:
    raw_rows = len(df)
    df_clean = df.dropna(subset=FEATURES + ["label"]).drop_duplicates().copy()
    exact_dups = raw_rows - len(df_clean)
    feature_dups = int(df_clean.duplicated(subset=FEATURES).sum())

    X_std = StandardScaler().fit_transform(df_clean[FEATURES].values)
    dists = np.linalg.norm(X_std[:, None, :] - X_std[None, :, :], axis=-1)
    np.fill_diagonal(dists, np.inf)
    near_dups = int((dists.min(axis=1) < 0.08).sum())

    counts = df_clean["label"].value_counts()
    return {
        "raw_rows": int(raw_rows),
        "clean_rows": int(len(df_clean)),
        "exact_duplicates_removed": int(exact_dups),
        "feature_duplicates": feature_dups,
        "near_duplicate_rows_detected": near_dups,
        "min_class_count": int(counts.min()),
        "max_class_count": int(counts.max()),
        "dataset_type": "synthetic_agronomic_benchmark",
        "warning": (
            "Crop_recommendation.csv is a clean synthetic benchmark without Indian state, district, season, or soil-texture "
            "columns. High holdout accuracy (95-99%) does NOT equal real-world Indian farm accuracy."
        ),
    }


def _build_des_geo_features(
    tr_df: pd.DataFrame,
    te_df: pd.DataFrame,
    top_crops: list[str],
    le: LabelEncoder,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Create leakage-free spatial + training-fold state-season prior features."""
    # Compute state-season crop distribution priors STRICTLY from tr_df
    n_cls = len(top_crops)
    prior_cols = [f"prior_{i}" for i in range(n_cls)]

    global_counts = tr_df["y"].value_counts().reindex(range(n_cls), fill_value=0).values.astype(float)
    global_prior = (global_counts + 1.0) / (global_counts.sum() + n_cls)

    ss_priors: dict[tuple[str, str], np.ndarray] = {}
    for (st, se), grp in tr_df.groupby(["state", "season"]):
        cnt = grp["y"].value_counts().reindex(range(n_cls), fill_value=0).values.astype(float)
        ss_priors[(st, se)] = (cnt + 0.5) / (cnt.sum() + 0.5 * n_cls)

    st_priors: dict[str, np.ndarray] = {}
    for st, grp in tr_df.groupby("state"):
        cnt = grp["y"].value_counts().reindex(range(n_cls), fill_value=0).values.astype(float)
        st_priors[st] = (cnt + 0.5) / (cnt.sum() + 0.5 * n_cls)

    def _featurize(frame: pd.DataFrame) -> pd.DataFrame:
        p_mat = np.vstack([
            ss_priors.get((r.state, r.season), st_priors.get(r.state, global_prior))
            for r in frame[["state", "season"]].itertuples(index=False)
        ])
        out = pd.DataFrame({
            "lat": frame["lat"].values,
            "lng": frame["lng"].values,
            "lat_lng_diff": frame["lat"].values - 0.3 * frame["lng"].values,
            "season": frame["season"].values,
            "state": frame["state"].values,
            "crop_year": frame["crop_year"].values,
            "log_area": np.log1p(np.maximum(frame["area"].values, 0.0)),
        }, index=frame.index)
        for j, col in enumerate(prior_cols):
            out[col] = p_mat[:, j]
        return out

    X_tr = _featurize(tr_df)
    X_te = _featurize(te_df)
    feat_names = list(X_tr.columns)
    return X_tr, X_te, feat_names


def _evaluate_des_regional_holdout() -> dict | None:
    """Evaluate real-world DES district-crop predictability across genuinely untouched districts & years."""
    if not UNIFIED_CSV.exists():
        return None
    df = pd.read_csv(UNIFIED_CSV, usecols=["state", "district", "crop_year", "season", "crop", "area"])
    df = df.dropna(subset=["state", "district", "crop_year", "season", "crop"])
    top_crops = df["crop"].value_counts().head(25).index.tolist()
    sub = df[df["crop"].isin(top_crops)].copy()
    if len(sub) < 1000:
        return None

    dom = sub.sort_values("area", ascending=False).drop_duplicates(["state", "district", "crop_year", "season"]).copy()
    if len(dom) < 200:
        return None

    # Resolve real spatial coordinates (district centroid, fallback to state centroid)
    coord_cache: dict[tuple[str, str], tuple[float, float]] = {}
    lats, lngs = [], []
    for st, di in zip(dom["state"], dom["district"]):
        key = (st, di)
        if key not in coord_cache:
            tc = geo_service.target_coordinates(st, di)
            coord_cache[key] = (
                float(tc["lat"]) if tc.get("lat") is not None else 22.0,
                float(tc["lng"]) if tc.get("lng") is not None else 79.0,
            )
        la, ln = coord_cache[key]
        lats.append(la)
        lngs.append(ln)
    dom["lat"] = lats
    dom["lng"] = lngs
    dom["dist_group"] = dom["state"].astype(str) + "|" + dom["district"].astype(str)

    le = LabelEncoder()
    dom["y"] = le.fit_transform(dom["crop"])

    # 1. Strictly untouched 20% unseen-district Geographic Holdout
    gss = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=SEED)
    tr_idx, te_idx = next(gss.split(dom, dom["y"], groups=dom["dist_group"]))
    geo_tr = dom.iloc[tr_idx].copy()
    geo_te = dom.iloc[te_idx].copy()

    def _make_des_pipe(est):
        pre = ColumnTransformer(
            [("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), ["state", "season"])],
            remainder="passthrough",
        )
        return Pipeline([("pre", pre), ("clf", est)])

    des_candidates = {
        "RandomForest (Baseline)": RandomForestClassifier(
            n_estimators=100, max_depth=14, class_weight="balanced_subsample", random_state=SEED, n_jobs=2
        ),
        "ExtraTrees": ExtraTreesClassifier(
            n_estimators=100, max_depth=14, class_weight="balanced_subsample", random_state=SEED, n_jobs=2
        ),
        "HistGradientBoosting": HistGradientBoostingClassifier(
            max_iter=30, learning_rate=0.1, max_depth=6, random_state=SEED
        ),
        "XGBoost": XGBClassifier(
            n_estimators=80, learning_rate=0.1, max_depth=5, subsample=0.85, colsample_bytree=0.85,
            tree_method="hist", eval_metric="mlogloss", random_state=SEED, n_jobs=2
        ),
    }

    # Select best DES model using 3-fold district-group CV inside geo_tr ONLY (never touching geo_te)
    sgkf = StratifiedGroupKFold(n_splits=3)
    des_cv_results = []
    for name, est in des_candidates.items():
        print(f"DES group CV: {name}...", flush=True)
        fold_f1s, fold_accs = [], []
        for f_tr, f_va in sgkf.split(geo_tr, geo_tr["y"], groups=geo_tr["dist_group"]):
            sub_tr = geo_tr.iloc[f_tr]
            sub_va = geo_tr.iloc[f_va]
            X_ftr, X_fva, _ = _build_des_geo_features(sub_tr, sub_va, top_crops, le)
            local_le = LabelEncoder()
            y_ftr = local_le.fit_transform(sub_tr["y"])
            pipe = _make_des_pipe(clone(est))
            pipe.fit(X_ftr, y_ftr)
            pred = local_le.inverse_transform(pipe.predict(X_fva))
            fold_accs.append(accuracy_score(sub_va["y"], pred))
            fold_f1s.append(f1_score(sub_va["y"], pred, average="macro", zero_division=0))
        res_row = {
            "model": name,
            "group_cv_accuracy": round(float(np.mean(fold_accs)), 4),
            "group_cv_macro_f1": round(float(np.mean(fold_f1s)), 4),
        }
        print(f"  done DES {name}: acc={res_row['group_cv_accuracy']} f1={res_row['group_cv_macro_f1']}", flush=True)
        des_cv_results.append(res_row)

    des_cv_results.sort(key=lambda r: r["group_cv_macro_f1"], reverse=True)
    best_des_name = des_cv_results[0]["model"]

    # Evaluate selected model ONCE on the untouched unseen-district test set geo_te
    X_gtr, X_gte, _ = _build_des_geo_features(geo_tr, geo_te, top_crops, le)
    best_pipe = _make_des_pipe(clone(des_candidates[best_des_name]))
    best_pipe.fit(X_gtr, geo_tr["y"])
    geo_pred = best_pipe.predict(X_gte)
    geo_proba = best_pipe.predict_proba(X_gte)
    geo_res = {
        "selected_model": best_des_name,
        "rows_train": int(len(geo_tr)),
        "rows_test": int(len(geo_te)),
        "districts_train": int(geo_tr["dist_group"].nunique()),
        "districts_test_unseen": int(geo_te["dist_group"].nunique()),
        "accuracy": round(float(accuracy_score(geo_te["y"], geo_pred)), 4),
        "macro_f1": round(float(f1_score(geo_te["y"], geo_pred, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(geo_te["y"], geo_pred, average="weighted", zero_division=0)), 4),
        "top3_accuracy": round(float(top_k_accuracy_score(geo_te["y"], geo_proba, k=3, labels=np.arange(len(top_crops)))), 4),
        "group_cv_leaderboard": des_cv_results,
    }

    # 2. Temporal holdout (unseen recent years)
    max_yr = int(dom["crop_year"].max())
    cutoff = max(2016, max_yr - 2)
    tmp_tr = dom[dom["crop_year"] < cutoff].copy()
    tmp_te = dom[dom["crop_year"] >= cutoff].copy()
    X_ttr, X_tte, _ = _build_des_geo_features(tmp_tr, tmp_te, top_crops, le)
    tmp_le = LabelEncoder()
    y_ttr = tmp_le.fit_transform(tmp_tr["y"])
    tmp_pipe = _make_des_pipe(clone(des_candidates[best_des_name]))
    tmp_pipe.fit(X_ttr, y_ttr)
    tmp_pred = tmp_le.inverse_transform(tmp_pipe.predict(X_tte))
    tmp_res = {
        "rows_train": int(len(tmp_tr)),
        "rows_test": int(len(tmp_te)),
        "cutoff_year": cutoff,
        "accuracy": round(float(accuracy_score(tmp_te["y"], tmp_pred)), 4),
        "macro_f1": round(float(f1_score(tmp_te["y"], tmp_pred, average="macro", zero_division=0)), 4),
    }

    return {
        "dataset": "unified_india_apy.csv (Real DES District Crop Records)",
        "task": "Predict dominant cultivated crop per (state, district, season, year) across top 25 crops using spatial coordinates + training-only state-season priors",
        "geographic_holdout_unseen_districts": geo_res,
        "temporal_holdout_unseen_years": tmp_res,
    }


def _eval_group_cv(est_factory, X: pd.DataFrame, y: np.ndarray, groups: np.ndarray) -> float:
    """Cluster-level holdout stress test (note: some clusters isolate whole crops)."""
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


def _eval_within_crop_regime_holdout(est_factory, X: pd.DataFrame, y: np.ndarray) -> float:
    """Hold out the top/bottom 20% environmental regime (rainfall + temperature) per crop so all 22 classes remain in train."""
    X_std = StandardScaler().fit_transform(X[["temperature", "humidity", "rainfall", "ph"]])
    regime_score = X_std[:, 0] + X_std[:, 2]  # combined thermal-moisture axis
    va_mask = np.zeros(len(X), dtype=bool)
    for cls in np.unique(y):
        idx = np.where(y == cls)[0]
        order = idx[np.argsort(regime_score[idx])]
        n_hold = max(1, int(0.2 * len(order)))
        va_mask[order[-n_hold:]] = True
    m = clone(est_factory)
    m.fit(X.loc[~va_mask], y[~va_mask])
    pred = m.predict(X.loc[va_mask])
    return float(f1_score(y[va_mask], pred, average="macro", zero_division=0))


def _evaluate_ood_detector(X_all: pd.DataFrame, X_te: pd.DataFrame) -> dict:
    """Validate OOD detection on in-distribution holdout vs extreme out-of-range Indian farm probes."""
    means = X_all.mean()
    stds = X_all.std().clip(lower=1e-6)
    mins = X_all.min()
    maxs = X_all.max()

    def _is_ood(df_in: pd.DataFrame) -> np.ndarray:
        z = ((df_in[FEATURES] - means) / stds).values
        rms_z = np.sqrt(np.mean(z ** 2, axis=1))
        out_bounds = ((df_in[FEATURES] < mins) | (df_in[FEATURES] > maxs)).any(axis=1).values
        return out_bounds | (rms_z > 2.6)

    in_dist_flagged = float(_is_ood(X_te).mean())

    rng = np.random.RandomState(SEED)
    ood_samples = X_te.sample(n=min(100, len(X_te)), random_state=SEED).copy()
    ood_samples["ph"] = rng.choice([2.5, 9.8], size=len(ood_samples))
    ood_samples["temperature"] = rng.choice([-4.0, 49.0], size=len(ood_samples))
    ood_samples["rainfall"] = rng.choice([2.0, 950.0], size=len(ood_samples))
    ood_detected = float(_is_ood(ood_samples).mean())
    return {
        "in_distribution_false_positive_rate": round(in_dist_flagged, 4),
        "synthetic_extreme_ood_detection_rate": round(ood_detected, 4),
        "z_threshold": 2.6,
    }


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

    # Untouched 20% Stratified Test Set
    X_tr, X_te, y_tr, y_te = train_test_split(X_all, y_all, test_size=0.2, stratify=y_all, random_state=SEED)

    scaler_grp = StandardScaler().fit(X_tr)
    clusters_tr = KMeans(n_clusters=16, random_state=SEED, n_init=10).fit_predict(scaler_grp.transform(X_tr))

    candidates = {
        "RandomForest (Baseline)": RandomForestClassifier(n_estimators=250, random_state=SEED, n_jobs=1),
        "ExtraTrees": ExtraTreesClassifier(n_estimators=250, random_state=SEED, n_jobs=1),
        "HistGradientBoosting": HistGradientBoostingClassifier(max_iter=35, learning_rate=0.1, max_depth=6, random_state=SEED),
        "XGBoost": XGBClassifier(
            n_estimators=100,
            learning_rate=0.08,
            max_depth=5,
            subsample=0.85,
            colsample_bytree=0.85,
            tree_method="hist",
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
        cv_acc = cross_val_score(est, X_tr, y_tr, cv=skf, scoring="accuracy")
        cv_f1 = cross_val_score(est, X_tr, y_tr, cv=skf, scoring="f1_macro")
        grp_f1_mean = _eval_group_cv(est, X_tr, y_tr, clusters_tr)
        regime_extrap_f1 = _eval_within_crop_regime_holdout(est, X_tr, y_tr)

        cal = CalibratedClassifierCV(est, method="sigmoid", cv=5)
        cal.fit(X_tr, y_tr)
        proba_te = cal.predict_proba(X_te)
        pred_te = np.argmax(proba_te, axis=1)

        est.fit(X_tr, y_tr)
        fitted_models[name] = (cal, est)
        print(f"  done {name}: cv5_f1={cv_f1.mean():.4f} cluster_f1={grp_f1_mean:.4f} extrap_f1={regime_extrap_f1:.4f}", flush=True)

        leaderboard.append({
            "model": name,
            "cv5_accuracy_mean": round(float(cv_acc.mean()), 4),
            "cv5_accuracy_std": round(float(cv_acc.std()), 4),
            "cv5_macro_f1": round(float(cv_f1.mean()), 4),
            "regime_group_cv_macro_f1": round(grp_f1_mean, 4),
            "within_crop_regime_extrapolation_f1": round(regime_extrap_f1, 4),
            "test_accuracy": round(float(accuracy_score(y_te, pred_te)), 4),
            "test_precision_macro": round(float(precision_score(y_te, pred_te, average="macro", zero_division=0)), 4),
            "test_recall_macro": round(float(recall_score(y_te, pred_te, average="macro", zero_division=0)), 4),
            "test_macro_f1": round(float(f1_score(y_te, pred_te, average="macro", zero_division=0)), 4),
            "test_log_loss": round(float(log_loss(y_te, proba_te)), 4),
            "test_brier_multiclass": round(_multiclass_brier(y_te, proba_te, len(classes)), 4),
            "test_ece": _expected_calibration_error(y_te, proba_te),
        })

    # Select ONLY using training-set CV metrics (never against the untouched X_te!)
    leaderboard.sort(
        key=lambda r: (r["cv5_macro_f1"] + 0.4 * r["within_crop_regime_extrapolation_f1"] + 0.2 * r["regime_group_cv_macro_f1"]),
        reverse=True,
    )
    best_row = leaderboard[0]
    best_name = best_row["model"]
    best_cal, best_raw = fitted_models[best_name]

    best_proba = best_cal.predict_proba(X_te)
    best_pred = np.argmax(best_proba, axis=1)
    cm = confusion_matrix(y_te, best_pred).tolist()
    cls_report = classification_report(y_te, best_pred, target_names=classes, output_dict=True, zero_division=0)
    per_class = {
        c: {
            "precision": round(float(cls_report[c]["precision"]), 4),
            "recall": round(float(cls_report[c]["recall"]), 4),
            "f1_score": round(float(cls_report[c]["f1-score"]), 4),
            "support": int(cls_report[c]["support"]),
        }
        for c in classes
    }

    final_cal = CalibratedClassifierCV(candidates[best_name], method="sigmoid", cv=5)
    final_cal.fit(X_all, y_all)

    if hasattr(best_raw, "feature_importances_"):
        importances = best_raw.feature_importances_
    else:
        from sklearn.inspection import permutation_importance
        perm = permutation_importance(best_raw, X_te, y_te, n_repeats=5, random_state=SEED, n_jobs=1)
        importances = np.maximum(perm.importances_mean, 0)
        if importances.sum() > 0:
            importances = importances / importances.sum()
    feat_imp = {f: round(float(i), 4) for f, i in zip(FEATURES, importances)}

    ood_stats = {
        "mean": {f: round(float(X_all[f].mean()), 4) for f in FEATURES},
        "std": {f: round(float(max(X_all[f].std(), 1e-6)), 4) for f in FEATURES},
    }
    ood_eval = _evaluate_ood_detector(X_all, X_te)
    des_eval = _evaluate_des_regional_holdout()

    metrics = {
        "model_version": "2.1.0",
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
        "test_ece": best_row["test_ece"],
        "cv5_accuracy_mean": best_row["cv5_accuracy_mean"],
        "cv5_accuracy_std": best_row["cv5_accuracy_std"],
        "regime_group_cv_macro_f1": best_row["regime_group_cv_macro_f1"],
        "within_crop_regime_extrapolation_f1": best_row["within_crop_regime_extrapolation_f1"],
        "model_comparison": leaderboard,
        "per_class_metrics": per_class,
        "feature_importance": feat_imp,
        "confusion_matrix": {"labels": classes, "matrix": cm},
        "ood_validation": ood_eval,
        "real_world_des_validation": des_eval,
        "note": (
            "Benchmark metrics are on Crop_recommendation.csv (synthetic/clean). Cluster-holdout F1 drops because "
            "KMeans clusters isolate entire crops from training folds; within_crop_regime_extrapolation_f1 tests "
            "unseen thermal-moisture extremes with all 22 classes present. Real-world DES geographic holdout uses "
            "spatial district coordinates and training-only state-season priors."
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
            "version": "2.1.0",
        },
        OUT / "crop_recommendation.joblib",
    )
    (OUT / "crop_feature_ranges.json").write_text(json.dumps(ranges, indent=2), encoding="utf-8")
    (OUT / "crop_recommendation_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (OUT / "crop_profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")
    print(f"Best model: {best_name} | CV5 F1={best_row['cv5_macro_f1']} | Test Acc={best_row['test_accuracy']} | ECE={best_row['test_ece']}")
    if des_eval:
        print("DES real-world holdout:", json.dumps(des_eval, indent=2))


if __name__ == "__main__":
    main()
