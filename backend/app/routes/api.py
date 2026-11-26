import io

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile
from app.database import db
from app.i18n import LANGS, crop_name, norm, t
from app.schemas.schemas import (
    CropRecommendationIn,
    FertilizerIn,
    FertilizerRecommendIn,
    SoilAnalyzeIn,
    SymptomIn,
    TTSIn,
    YieldIn,
)
from app.services import (
    agronomic_rules,
    coverage_service,
    crop_service,
    disease_service,
    fertilizer_service,
    geo_service,
    registry,
    soil_service,
    symptom_service,
    yield_service,
)

router = APIRouter(prefix="/api")


def _save(relocalize: bool, *args) -> int | None:
    """History is saved once per real analysis; re-translating a result (language switch) is not saved again."""
    return None if relocalize else db.save_analysis(*args)


@router.get("/status")
def status():
    geo_sum = geo_service.summary()
    cov_sum = coverage_service.summary()
    return {
        "app": "GeoYield AI",
        "version": "2.0.0",
        "database": "sqlite",
        "pan_india_geography": geo_sum,
        "coverage_summary": cov_sum,
        "climate_engine": {"status": "live (coordinate-verified Open-Meteo + NASA POWER climatology)"},
        "models": registry.status(),
    }


@router.post("/soil/analyze")
def soil_analyze(body: SoilAnalyzeIn):
    return soil_service.analyze_soil_health(body.model_dump())


@router.post("/crop/recommend")
def crop_recommend(body: CropRecommendationIn):
    inp = body.model_dump()
    lang = norm(body.lang)
    res = crop_service.recommend(inp)
    if res["model_status"] == "unavailable":
        raise HTTPException(503, res["message"])
    if res["model_status"] == "needs_input":
        raise HTTPException(422, res["message"])
    recs = res.get("recommendations") or []
    if recs:
        top = recs[0]
        summary = t("sum_crop", lang, crop=top["crop_label"], p=round(top["model_probability"] * 100))
    else:
        summary = res.get("message") or "Insufficient evidence for reliable crop recommendation"
    res["history_id"] = _save(
        body.relocalize,
        "crop_recommendation",
        inp,
        res,
        summary,
        {"model": res.get("model_name") or "CalibratedClassifier", "status": "trained"},
    )
    return res


@router.get("/yield/options")
def yield_options():
    return yield_service.options() or {"crops": [], "seasons": [], "states": [], "districts": {}}


@router.post("/yield/predict")
def yield_predict(body: YieldIn):
    inp = body.model_dump()
    lang = norm(body.lang)
    res = yield_service.predict(inp)
    if res.get("model_status") == "trained" and "error" not in res:
        res["soil_suitability"] = soil_service.yield_soil_check(inp, lang)
    if res["model_status"] == "unavailable":
        raise HTTPException(503, res["message"])
    if "error" in res:
        raise HTTPException(422, res["error"])
    res["history_id"] = _save(
        body.relocalize,
        "yield_prediction",
        inp,
        res,
        t("sum_yield", lang, crop=inp["crop"], y=res["predicted_yield"]),
        {"model": res.get("model_name") or "sklearn regressor", "status": "trained"},
    )
    return res


@router.post("/health/image")
async def health_image(
    file: UploadFile = File(...),
    crop: str | None = Query(None),
    lang: str = Query("en"),
    relocalize: bool = Query(False),
):
    data = await file.read()
    img, err = disease_service.validate_image(data, file.content_type, lang)
    if err:
        raise HTTPException(400, err)
    res = disease_service.predict(img, lang, crop=crop)
    if res["model_status"] == "unavailable":
        raise HTTPException(503, res["message"])
    res["history_id"] = _save(
        relocalize,
        "crop_health",
        {"method": "image", "crop": crop, "filename": file.filename, "lang": lang},
        res,
        t("sum_img", norm(lang), label=res["predicted_label"].replace("_", " "), p=round(res["confidence"] * 100)),
        {"model": "Keras CNN", "status": "trained"},
    )
    return res


@router.post("/health/symptoms")
def health_symptoms(body: SymptomIn):
    inp = body.model_dump()
    lang = norm(body.lang)
    res = symptom_service.analyze(inp)
    if not res["possible_conditions"] and res.get("message") and not (inp["symptoms"] or inp["description"]):
        raise HTTPException(422, res["message"])
    names = ", ".join(c["condition"] for c in res["possible_conditions"][:2]) or t("sum_nomatch", lang)
    inp["method"] = "symptoms"
    res["history_id"] = _save(
        body.relocalize,
        "crop_health",
        inp,
        res,
        t("sum_sym", lang, names=names),
        {"model": "rule-based knowledge base", "status": "fallback"},
    )
    return res


@router.get("/fertilizers")
def fertilizers(lang: str = Query("en")):
    lang = lang if lang in LANGS else "en"
    profile_keys = sorted(registry.crop_profile().keys())
    kb_crops = agronomic_rules.all_crops()
    combined = [{"code": c, "label": crop_name(c, lang)} for c in profile_keys]
    seen = {c.lower() for c in profile_keys}
    icar_list = []
    for k, info in kb_crops.items():
        disp = info.get("display_name", k)
        icar_list.append({"key": k, "name": disp})
        if k.lower() not in seen and disp.lower() not in seen:
            combined.append({"code": k, "label": disp})
    return {
        "fertilizers": fertilizer_service.list_fertilizers(),
        "crops": combined,
        "icar_pop_crops": icar_list,
    }


@router.post("/fertilizer/evaluate")
def fertilizer_evaluate(body: FertilizerIn):
    inp = body.model_dump()
    lang = norm(body.lang)
    inp, estimated = soil_service.fill_nutrients(inp)
    res = fertilizer_service.evaluate(inp)
    res["estimated"] = estimated
    if inp.get("problem"):
        res["problem_note"] = soil_service.problem_note(inp["problem"], res, lang)
    res["history_id"] = _save(
        body.relocalize,
        "fertilizer_evaluation",
        inp,
        res,
        t("sum_fert", lang, f=inp["fertilizer"], crop=res.get("crop_label", inp["crop"]), v=t("verdict_" + res["verdict"], lang)),
        {"model": "rule-based + dataset-derived ranges", "status": "fallback"},
    )
    return res


@router.post("/fertilizer/recommend")
def fertilizer_recommend(body: FertilizerRecommendIn):
    inp = body.model_dump()
    res = fertilizer_service.recommend_schedule(inp)
    if res.get("status") == "unsupported_crop":
        raise HTTPException(422, res["message"])
    if res.get("status") == "invalid_input":
        raise HTTPException(422, res["message"])
    return res


@router.post("/fertilizer/parse-report")
async def fertilizer_parse_report(file: UploadFile = File(...)):
    """Extract Soil Health Card / lab report values for farmer review (never auto-applied without confirmation)."""
    from app.services.fertilizer import soil_intelligence

    data = await file.read()
    if not data or len(data) > 5 * 1024 * 1024:
        raise HTTPException(400, "Empty or oversized soil report file (max 5 MB).")
    return soil_intelligence.parse_soil_report(data, file.filename or "report", file.content_type)


@router.post("/tts")
def tts(body: TTSIn):
    """Fallback voice for languages the user's PC has no voice for (uses gTTS; needs internet)."""
    lang = norm(body.lang)
    try:
        from gtts import gTTS

        buf = io.BytesIO()
        gTTS(text=body.text, lang=lang, tld="co.in" if lang == "en" else "com").write_to_fp(buf)
    except Exception:
        raise HTTPException(503, t("tts_fail", lang))
    return Response(content=buf.getvalue(), media_type="audio/mpeg")


@router.get("/history")
def history(module: str | None = Query(None), limit: int = Query(50, ge=1, le=200)):
    if module and module not in db.TABLES:
        raise HTTPException(422, f"module must be one of {list(db.TABLES)}")
    return {"items": db.list_history(module, limit)}
