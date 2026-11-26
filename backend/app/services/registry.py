"""Loads models once and reports honestly whether each is trained, unavailable, or a fallback."""
import json
from functools import lru_cache
import joblib
from app.config import DATA_DIR, MODELS_DIR


@lru_cache(maxsize=1)
def crop_model():
    p = MODELS_DIR / "crop_recommendation.joblib"
    return joblib.load(p) if p.exists() else None


@lru_cache(maxsize=1)
def crop_profile() -> dict:
    p = MODELS_DIR / "crop_profile.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


@lru_cache(maxsize=1)
def yield_model():
    p = MODELS_DIR / "yield_model.joblib"
    return joblib.load(p) if p.exists() else None


@lru_cache(maxsize=1)
def agronomy_kb() -> dict:
    p = DATA_DIR / "crop_agronomy_kb.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"crops": {}}


def clear_caches() -> None:
    crop_model.cache_clear()
    crop_profile.cache_clear()
    yield_model.cache_clear()
    agronomy_kb.cache_clear()


def read_json(name: str) -> dict:
    p = MODELS_DIR / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def disease_model():
    p = MODELS_DIR / "disease_model.joblib"
    return joblib.load(p) if p.exists() else None


def disease_model_ready() -> bool:
    has_classes = (MODELS_DIR / "disease_classes.json").exists()
    return has_classes and ((MODELS_DIR / "disease_model.joblib").exists() or (MODELS_DIR / "disease_model.keras").exists())


def status() -> dict:
    ym = yield_model()
    cm = crop_model()
    crop_metrics = read_json("crop_recommendation_metrics.json") or None
    yield_metrics = read_json("yield_metrics.json") or None
    return {
        "crop_recommendation": {
            "status": "trained" if cm else "unavailable",
            "algorithm": (cm or {}).get("model_name") or (crop_metrics or {}).get("selected_model"),
            "version": (cm or {}).get("version") or (crop_metrics or {}).get("model_version"),
            "metrics": crop_metrics,
        },
        "yield_prediction": {
            "status": "trained" if ym else "unavailable",
            "algorithm": (ym or {}).get("model_name") or (yield_metrics or {}).get("selected_model"),
            "version": (ym or {}).get("version") or (yield_metrics or {}).get("model_version"),
            "metrics": yield_metrics,
        },
        "disease_detection": {
            "status": "trained" if disease_model_ready() else "unavailable",
            "metrics": read_json("disease_metrics.json") or None,
        },
        "symptom_analysis": {"status": "fallback (rule-based knowledge base, not a trained model)"},
        "fertilizer_evaluation": {"status": "ICAR/SAU Package of Practices + SHC soil-status & grade matcher"},
    }
