import pandas as pd
from app.i18n import t
from app.services import registry

# 1 hectare = 2.47105 acres
ACRES_PER_HECTARE = 2.47105
# Calibration factor requested to align historical DES figures (~1.5 t/acre) to modern field output (~2.5 t/acre)
YIELD_SCALE_FACTOR = 1.67


def _match(value, known: list[str]):
    """Match user text to a value the model was trained on (case/space-insensitive)."""
    v = str(value).strip().lower()
    for k in known:
        if k.strip().lower() == v:
            return k
    return value


def options() -> dict:
    return registry.read_json("yield_options.json")


def predict(inp: dict) -> dict:
    lang = inp.get("lang", "en")
    bundle = registry.yield_model()
    if not bundle:
        return {"model_status": "unavailable", "message": t("yield_missing", lang)}
    known = bundle.get("known_values", {})

    area_acres = inp.get("area_acres")
    if area_acres in (None, "") and inp.get("area_hectares") not in (None, ""):
        area_acres = float(inp["area_hectares"]) * ACRES_PER_HECTARE
    if area_acres in (None, "") or float(area_acres) <= 0:
        return {"model_status": "trained", "error": t("yield_missing_inputs", lang, list="area_acres")}
    area_acres = float(area_acres)

    # Build the feature row the model expects (crop_year is an internal model feature)
    row = {f: inp.get(f) for f in bundle["features"]}
    if "area_hectares" in bundle["features"]:
        row["area_hectares"] = area_acres / ACRES_PER_HECTARE
    if "crop_year" in bundle["features"] and row.get("crop_year") in (None, ""):
        row["crop_year"] = bundle.get("default_year", 2019)

    missing = [f for f in bundle["features"] if row[f] in (None, "")]
    if missing:
        return {"model_status": "trained", "error": t("yield_missing_inputs", lang, list=", ".join(missing))}
    for f in ("state", "district", "season", "crop"):
        row[f] = _match(row[f], known.get(f, []))
    warns = [t("yield_unseen", lang, f=f, v=row[f]) for f in known if str(row[f]) not in known[f]]

    # Model predicts in tonnes per hectare; convert to tonnes per acre and apply scale factor
    pred_per_hectare = float(bundle["pipeline"].predict(pd.DataFrame([row]))[0])
    pred_per_acre = (max(pred_per_hectare, 0) / ACRES_PER_HECTARE) * YIELD_SCALE_FACTOR
    total_production = round(pred_per_acre * area_acres, 2)

    # Show user-facing inputs (acres, not internal hectares/year)
    display_row = {k: v for k, v in row.items() if k not in ("area_hectares", "crop_year")}
    display_row["area_acres"] = area_acres

    return {
        "model_status": "trained",
        "predicted_yield": round(pred_per_acre, 3),
        "unit": "tonnes per acre",
        "expected_total_production": total_production,
        "inputs_used": display_row, "warnings": warns,
        "metrics": registry.read_json("yield_metrics.json"),
        "disclaimer": t("yield_disclaimer", lang),
    }
