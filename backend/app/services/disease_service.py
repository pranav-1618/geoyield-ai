import io
import json
import math
from PIL import Image, UnidentifiedImageError
from app.config import MAX_IMAGE_BYTES, MODELS_DIR, DISEASE_CONFIDENCE_THRESHOLD
from app.i18n import t, disease_guidance
from app.services import registry

_model = None
_CROP_ALIASES = {"corn": "maize", "paddy": "rice"}


def _load_keras():
    global _model
    if _model is None:
        import tensorflow as tf  # imported lazily so the API runs without TensorFlow
        _model = tf.keras.models.load_model(MODELS_DIR / "disease_model.keras")
    return _model


def validate_image(data: bytes, content_type: str | None, lang: str = "en"):
    if len(data) > MAX_IMAGE_BYTES:
        return None, t("img_big", lang, mb=MAX_IMAGE_BYTES // (1024 * 1024))
    if content_type not in ("image/jpeg", "image/png"):
        return None, t("img_type", lang)
    try:
        img = Image.open(io.BytesIO(data)); img.verify()
        img = Image.open(io.BytesIO(data)).convert("RGB")
    except (UnidentifiedImageError, OSError):
        return None, t("img_invalid", lang)
    if min(img.size) < 64:
        return None, t("img_small", lang)
    return img, None


def _filter_crop_indices(classes: list[str], crop: str | None) -> list[int]:
    if not crop or not crop.strip():
        return list(range(len(classes)))
    c_low = crop.strip().lower()
    c_low = _CROP_ALIASES.get(c_low, c_low)
    matched = [i for i, name in enumerate(classes) if name.lower().startswith(c_low + "__") or c_low in name.lower()]
    return matched if matched else list(range(len(classes)))


def predict(img: Image.Image, lang: str = "en", crop: str | None = None) -> dict:
    if not registry.disease_model_ready():
        return {"model_status": "unavailable", "message": t("img_unavailable", lang)}
    import numpy as np

    classes = json.loads((MODELS_DIR / "disease_classes.json").read_text(encoding="utf-8"))

    # Reject flat/blank images (e.g. solid white or single-color uploads)
    arr = np.asarray(img.convert("RGB"), dtype="float32")
    if float(arr.std()) < 10.0:
        return {
            "model_status": "trained",
            "top_predictions": [],
            "predicted_label": "uncertain",
            "confidence": 0.0,
            "supported_classes": classes,
            "guidance": None,
            "low_confidence": True,
            "warning": t("img_lowconf", lang),
            "disclaimer": t("img_disclaimer", lang),
        }

    bundle = registry.disease_model()
    if bundle is not None:
        from ml.disease_detection.features import extract_features
        classes = bundle["classes"]
        probs = bundle["pipeline"].predict_proba(extract_features(img)[None])[0]
    else:
        size = registry.read_json("disease_metrics.json").get("image_size", 224)
        x = np.asarray(img.resize((size, size)), dtype="float32")[None]
        probs = _load_keras().predict(x, verbose=0)[0]

    valid_idx = _filter_crop_indices(classes, crop)
    top = sorted(valid_idx, key=lambda i: float(probs[i]), reverse=True)[:3]
    best = float(probs[top[0]])

    # Normalized Shannon entropy across all classes detects flat/uncertain predictions
    p_safe = np.clip(probs.astype("float64"), 1e-12, 1.0)
    norm_entropy = float(-np.sum(p_safe * np.log(p_safe)) / math.log(max(len(classes), 2)))
    crop_mass = float(sum(probs[i] for i in valid_idx))
    uncertain = best < DISEASE_CONFIDENCE_THRESHOLD or norm_entropy > 0.65 or (len(valid_idx) < len(classes) and crop_mass < 0.30)

    res = {
        "model_status": "trained",
        "top_predictions": [{"label": classes[i], "confidence": round(float(probs[i]), 4)} for i in top],
        "predicted_label": classes[top[0]],
        "confidence": round(best, 4),
        "supported_classes": classes,
        "guidance": disease_guidance(classes[top[0]], lang),
        "disclaimer": t("img_disclaimer", lang),
    }
    if uncertain:
        res["low_confidence"] = True
        res["warning"] = t("img_lowconf", lang)
    return res
