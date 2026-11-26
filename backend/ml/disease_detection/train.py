"""Train the crop leaf-disease classifier using Pillow + scikit-learn (CPU-friendly, zero TensorFlow DLL issues).

Supports two dataset layouts (auto-detected):
  1. Pre-split directory (e.g. data/processed/disease) containing train/, val/, test/ subfolders,
     each with one subfolder per class.
  2. Flat PlantVillage-style directory (one subfolder per class), split 70% train / 15% val / 15% test
     BEFORE training (no leakage).

Usage (from backend/, venv active):
    python ml/disease_detection/train.py "..\\data\\processed\\disease"

Optional environment variables:
    MAX_PER_CLASS  (default 400 per class in train; use 0 for all images)
"""
import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import joblib
import numpy as np
from PIL import Image
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.disease_detection.features import IMAGE_SIZE, extract_features

OUT = Path(os.getenv("GEOYIELD_MODELS_DIR", ROOT / "models_store"))
SEED = 42
CAP = int(os.getenv("MAX_PER_CLASS", "400"))
EXT = {".jpg", ".jpeg", ".png"}


def _is_presplit(data: Path) -> bool:
    return all((data / s).is_dir() for s in ("train", "val", "test"))


def collect_presplit(data: Path):
    """Load pre-split train/val/test directories."""
    classes = sorted(d.name for d in (data / "train").iterdir() if d.is_dir())
    rng = random.Random(SEED)
    splits = {"train": ([], []), "val": ([], []), "test": ([], [])}
    caps = {"train": CAP, "val": max(CAP // 2, 100) if CAP > 0 else 0, "test": 0}
    for split_name in ("train", "val", "test"):
        split_dir = data / split_name
        cap = caps[split_name]
        for idx, c in enumerate(classes):
            c_dir = split_dir / c
            if not c_dir.is_dir():
                continue
            files = sorted(str(p) for p in c_dir.iterdir() if p.suffix.lower() in EXT)
            rng.shuffle(files)
            if cap > 0:
                files = files[:cap]
            splits[split_name][0].extend(files)
            splits[split_name][1].extend([idx] * len(files))
    return classes, splits


def collect_flat(data: Path):
    """Fallback for unsplit flat directory (70% train / 15% val / 15% test)."""
    classes = sorted(d.name for d in data.iterdir() if d.is_dir())
    rng = random.Random(SEED)
    splits = {"train": ([], []), "val": ([], []), "test": ([], [])}
    for idx, c in enumerate(classes):
        files = sorted(str(p) for p in (data / c).iterdir() if p.suffix.lower() in EXT)
        rng.shuffle(files)
        if CAP > 0:
            files = files[:CAP]
        n = len(files)
        a, b = int(n * 0.70), int(n * 0.85)
        for name, part in (("train", files[:a]), ("val", files[a:b]), ("test", files[b:])):
            splits[name][0].extend(part)
            splits[name][1].extend([idx] * len(part))
    return classes, splits


def _extract_one(path: str) -> np.ndarray:
    with Image.open(path) as img:
        return extract_features(img)


def featurize(paths: list[str], labels: list[int], split_name: str) -> tuple[np.ndarray, np.ndarray]:
    print(f"Extracting features for {split_name} ({len(paths)} images)...", flush=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        X = np.vstack(list(pool.map(_extract_one, paths)))
    return X, np.asarray(labels, dtype="int32")


def main() -> None:
    if len(sys.argv) < 2 or not Path(sys.argv[1]).is_dir():
        raise SystemExit("Give the dataset folder path (pre-split train/val/test or flat class folders) as the first argument.")
    data_dir = Path(sys.argv[1])
    presplit = _is_presplit(data_dir)
    classes, sp = collect_presplit(data_dir) if presplit else collect_flat(data_dir)
    print(f"Dataset ({'pre-split' if presplit else 'flat'}): {len(classes)} classes | "
          f"train {len(sp['train'][0])} | val {len(sp['val'][0])} | test {len(sp['test'][0])}", flush=True)

    X_train, y_train = featurize(*sp["train"], "train")
    X_val, y_val = featurize(*sp["val"], "val")
    X_test, y_test = featurize(*sp["test"], "test")

    candidates = {
        "MLPClassifier": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", MLPClassifier(hidden_layer_sizes=(256, 128), max_iter=80, early_stopping=True,
                                  n_iter_no_change=8, random_state=SEED, alpha=1e-3)),
        ]),
        "ExtraTreesClassifier": ExtraTreesClassifier(
            n_estimators=250, min_samples_leaf=2, n_jobs=-1, random_state=SEED
        ),
    }

    best_name, best_pipe, best_val_acc = None, None, -1.0
    for name, pipe in candidates.items():
        print(f"Fitting {name}...", flush=True)
        pipe.fit(X_train, y_train)
        val_acc = float(accuracy_score(y_val, pipe.predict(X_val)))
        print(f"  {name} val accuracy: {val_acc:.4f}", flush=True)
        if val_acc > best_val_acc:
            best_name, best_pipe, best_val_acc = name, pipe, val_acc

    y_pred = best_pipe.predict(X_test)
    acc = float(accuracy_score(y_test, y_pred))
    macro_f1 = float(f1_score(y_test, y_pred, average="macro"))

    metrics = {
        "dataset": data_dir.name,
        "layout": "pre-split" if presplit else "flat-split",
        "backend": f"scikit-learn ({best_name})",
        "n_classes": len(classes),
        "max_images_per_class": CAP or "all",
        "train_images": len(y_train),
        "val_images": len(y_val),
        "test_images": len(y_test),
        "val_accuracy": round(best_val_acc, 4),
        "test_accuracy": round(acc, 4),
        "test_macro_f1": round(macro_f1, 4),
        "image_size": IMAGE_SIZE,
        "note": "Trained on local processed disease dataset using Pillow color/spatial/texture features + scikit-learn.",
    }
    OUT.mkdir(exist_ok=True)
    joblib.dump({"pipeline": best_pipe, "classes": classes, "image_size": IMAGE_SIZE, "model_name": best_name},
                OUT / "disease_model.joblib")
    (OUT / "disease_classes.json").write_text(json.dumps(classes, indent=2), encoding="utf-8")
    (OUT / "disease_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
