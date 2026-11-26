"""Universal Conversational AI Orchestrator for GeoYield AI.

Pipeline:
Text / Transcript
 -> Language Identification
 -> Hybrid NLU (Validated Multilingual NLU + Optional Schema-Validated LLM)
 -> Session Context Resolution & Hierarchical Location Validation
 -> Allowlisted Action Planning & Confirmation Gate
 -> Real Backend Module Execution (Never Fabricating Data)
 -> Multilingual Conversational Reply + Concise Speech Summary + Detailed Explanation
"""
from __future__ import annotations

from typing import Any

from app.database import db
from app.i18n import crop_name
from app.services import (
    agronomic_rules,
    coverage_service,
    crop_service,
    fertilizer_service,
    geo_service,
    prices,
    profit_service,
    schemes_service,
    symptom_service,
    yield_service,
)
from app.services.assistant import context_store, knowledge_qa, llm_provider, nlu

ALLOWED_ACTIONS = {
    "navigate",
    "navigate_back",
    "fill_form",
    "clear_field",
    "reset_form",
    "submit_form",
    "set_language",
    "speak_summary",
    "stop_speaking",
    "repeat_answer",
    "clear_conversation",
    "apply_result",
}

PAGE_LABELS = {
    "/": {"en": "Overview", "te": "అవలోకనం", "hi": "अवलोकन"},
    "/dashboard": {"en": "Dashboard", "te": "డాష్‌బోర్డ్", "hi": "डैशबोर्ड"},
    "/crop-recommendation": {"en": "Crop Recommendation", "te": "పంట సిఫార్సు", "hi": "फसल सुझाव"},
    "/yield-prediction": {"en": "Yield Prediction", "te": "దిగుబడి అంచనా", "hi": "उपज अनुमान"},
    "/crop-health": {"en": "Crop Health", "te": "పంట ఆరోగ్యం", "hi": "फसल स्वास्थ्य"},
    "/fertilizer": {"en": "Fertilizer", "te": "ఎరువులు", "hi": "उर्वरक"},
    "/profit": {"en": "Profit Calculator", "te": "లాభం అంచనా", "hi": "मुनाफा कैलकुलेटर"},
    "/schemes": {"en": "Government Schemes", "te": "ప్రభుత్వ పథకాలు", "hi": "सरकारी योजनाएं"},
    "/data-coverage": {"en": "Data Coverage", "te": "డేటా కవరేజ్", "hi": "डेटा कवरेज"},
    "/history": {"en": "History", "te": "చరిత్ర", "hi": "इतिहास"},
    "/about": {"en": "About", "te": "గురించి", "hi": "परिचय"},
}

FOLLOWUP_PROMPTS = {
    "district": {
        "en": "Which district (and state) is your farm in?",
        "te": "మీ పొలం ఏ జిల్లాలో ఉంది?",
        "hi": "आपका खेत किस ज़िले (और राज्य) में है?",
    },
    "soil_type": {
        "en": "What type of soil do you have (for example, Black soil, Red soil, or Alluvial soil)?",
        "te": "మీ పొలంలో ఏ రకమైన నేల ఉంది (ఉదాహరణకు నల్లరేగడి, ఎర్ర నేల లేదా ఒండ్రు నేల)?",
        "hi": "आपके खेत की मिट्टी किस प्रकार की है (जैसे काली मिट्टी, लाल मिट्टी, या जलोढ़)?",
    },
    "water": {
        "en": "How much irrigation or water is available on your farm (low, medium, or high)?",
        "te": "మీ పొలానికి నీటి వసతి ఎంత ఉంది (తక్కువ, మధ్యస్థం లేదా ఎక్కువ)?",
        "hi": "आपके खेत में सिंचाई या पानी की उपलब्धता कैसी है (कम, मध्यम या अधिक)?",
    },
    "season": {
        "en": "Which cropping season are you planning for (Kharif, Rabi, or Summer)?",
        "te": "మీరు ఏ సీజన్‌లో పంట వేయాలనుకుంటున్నారు (ఖరీఫ్, రబీ లేదా వేసవి)?",
        "hi": "आप किस मौसम के लिए योजना बना रहे हैं (खरीफ, रबी या जायद)?",
    },
    "crop": {
        "en": "Which crop would you like me to check?",
        "te": "ఏ పంట గురించి తనిఖీ చేయాలో చెప్పండి?",
        "hi": "आप किस फसल के बारे में जानना चाहते हैं?",
    },
    "area": {
        "en": "How many acres or hectares is your farm?",
        "te": "మీ పొలం ఎన్ని ఎకరాలు లేదా హెక్టార్లు ఉంది?",
        "hi": "आपका खेत कितने एकड़ या हेक्टेयर का है?",
    },
}


def _msg(en: str, te: str, hi: str, lang: str) -> str:
    return {"en": en, "te": te, "hi": hi}.get(lang, en)


def _page_name(path: str, lang: str) -> str:
    return PAGE_LABELS.get(path, {}).get(lang) or PAGE_LABELS.get(path, {}).get("en") or path


def _to_form_fields(slots: dict[str, Any], target_route: str) -> dict[str, Any]:
    """Map normalized session slots onto exact React form field keys for the target page."""
    f: dict[str, Any] = {}
    for k in ("state", "district", "subdistrict", "village", "soil_type", "season", "sowing_date", "water", "irrigation", "water_source", "last_crop", "ph", "ec", "organic_carbon", "temperature", "humidity", "rainfall", "seasonal_rainfall_mm", "N", "P", "K", "n_level", "p_level", "k_level", "latitude", "longitude"):
        if slots.get(k) not in (None, ""):
            f[k] = slots[k]

    if slots.get("area") is not None:
        unit = slots.get("area_unit") or "acre"
        if target_route == "/crop-recommendation":
            f["farm_size"] = slots["area"]
            f["farm_size_unit"] = unit
        elif target_route == "/yield-prediction":
            f["area_value"] = slots["area"]
            f["area_unit"] = unit
        else:
            f["area"] = slots["area"]
            f["area_unit"] = unit

    if target_route in ("/yield-prediction", "/fertilizer", "/crop-health", "/schemes"):
        if slots.get("crop"):
            f["crop"] = slots["crop"]
    if target_route == "/fertilizer" and slots.get("fertilizer"):
        f["fertilizer"] = slots["fertilizer"]
    if slots.get("dont_know_soil") is True and target_route == "/crop-recommendation":
        f["soil_mode"] = "dont"
    elif any(slots.get(k) is not None for k in ("N", "P", "K")) and target_route == "/crop-recommendation":
        f["soil_mode"] = "know"
    return f


def _validate_entities(entities: dict[str, Any], lang: str) -> tuple[dict[str, Any], list[str]]:
    """Validate and canonicalize extracted entities before modifying state."""
    clean = dict(entities)
    warnings: list[str] = []

    if clean.get("state") or clean.get("district"):
        loc = geo_service.resolve_location(clean.get("state"), clean.get("district"))
        if loc.get("matched"):
            clean["state"] = loc["state"]
        elif clean.get("state"):
            warnings.append(f"Unknown state '{clean.pop('state')}'.")
        if loc.get("district_matched"):
            clean["district"] = loc["district"]
        elif clean.get("district"):
            warnings.append(f"District '{clean.pop('district')}' could not be matched to an official district.")

    if clean.get("ph") is not None and not (3.0 <= float(clean["ph"]) <= 10.5):
        warnings.append(f"Soil pH {clean.pop('ph')} is outside valid 3.0–10.5 range.")
    if clean.get("temperature") is not None and not (-10.0 <= float(clean["temperature"]) <= 55.0):
        warnings.append(f"Temperature {clean.pop('temperature')}°C is outside valid -10–55°C range.")
    if clean.get("humidity") is not None and not (0.0 <= float(clean["humidity"]) <= 100.0):
        warnings.append(f"Humidity {clean.pop('humidity')}% must be between 0 and 100%.")
    if clean.get("area") is not None and float(clean["area"]) <= 0:
        warnings.append("Farm area must be greater than 0.")
        clean.pop("area", None)
    return clean, warnings


def _explain_recommendation(rec_data: dict, crop_index: int | None, lang: str) -> tuple[str, str]:
    recs = rec_data.get("recommendations") or []
    if not recs:
        txt = _msg(
            "No crop recommendation result is loaded yet.",
            "ఇంకా ఏ పంట సిఫార్సు ఫలితం లేదు.",
            "अभी कोई फसल सुझाव परिणाम उपलब्ध नहीं है।",
            lang,
        )
        return txt, txt
    idx = crop_index if (crop_index is not None and 0 <= crop_index < len(recs)) else 0
    r = recs[idx]
    lbl = r.get("crop_label") or r.get("crop")
    ml_pct = round((r.get("model_probability") or 0) * 100, 1)
    agro = r.get("agronomic_suitability")
    conf = r.get("confidence_level", "Low")
    status = r.get("agronomic_status", "")
    reasons = "; ".join((r.get("reasons") or [])[:3])
    warns = "; ".join((r.get("warnings") or [])[:2])
    summary = _msg(
        f"{lbl} (rank {idx + 1}): ML probability {ml_pct}%, ICAR agronomic suitability {agro}% ({status}), confidence {conf}. Key reasons: {reasons or 'see breakdown'}.",
        f"{lbl} (ర్యాంక్ {idx + 1}): ML ప్రాబబిలిటీ {ml_pct}%, ICAR అగ్రోనమిక్ సూటబిలిటీ {agro}% ({status}), నమ్మకం {conf}. కారణాలు: {reasons or 'వివరాలు చూడండి'}.",
        f"{lbl} (रैंक {idx + 1}): ML संभावना {ml_pct}%, ICAR कृषि उपयुक्तता {agro}% ({status}), भरोसा {conf}। मुख्य कारण: {reasons or 'विवरण देखें'}।",
        lang,
    )
    detail = summary + (f" Attention: {warns}." if warns else "") + f" Source: {r.get('agronomic_reference', '')}."
    return summary, detail


def _compare_crops(crop_list: list[str], slots: dict[str, Any], lang: str) -> tuple[str, str, dict]:
    evals = []
    for c in crop_list[:4]:
        ev = agronomic_rules.evaluate_crop(
            c,
            state=slots.get("state"),
            district=slots.get("district"),
            season=slots.get("season"),
            soil_type=slots.get("soil_type"),
            ph=slots.get("ph"),
            temperature_c=slots.get("temperature"),
            seasonal_rainfall_mm=slots.get("seasonal_rainfall_mm"),
            irrigation=slots.get("irrigation"),
            water_source=slots.get("water_source"),
        )
        evals.append(ev)

    lines = []
    for ev in evals:
        nm = ev.get("display_name") or ev.get("crop_key")
        sc = ev.get("agronomic_suitability_score")
        wn = ev.get("water_requirement", "-")
        st = ev.get("status", "-")
        hf = f" [Hard fail: {ev['hard_failures'][0]}]" if ev.get("hard_failures") else ""
        lines.append(f"{nm}: {sc if sc is not None else 'N/A'}% agronomic fit ({st}), water need {wn}{hf}")

    txt = _msg(
        "Agronomic comparison based on your current farm context: " + " | ".join(lines) + ".",
        "మీ ప్రస్తుత పొలం వివరాల ఆధారంగా పోలిక: " + " | ".join(lines) + ".",
        "आपके खेत की वर्तमान जानकारी के आधार पर तुलना: " + " | ".join(lines) + "।",
        lang,
    )
    return txt, txt, {"comparison": evals}


def converse(
    *,
    session_id: str | None,
    transcript: str,
    ui_lang: str = "en",
    current_route: str = "/",
    current_form_state: dict[str, Any] | None = None,
    current_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Process one conversational turn and return structured actions + grounded multilingual reply."""
    session = context_store.get_or_create(session_id)
    if current_route:
        session["last_route"] = current_route

    # Hydrate session slots softly from visible form state (without overwriting newer session corrections)
    if current_form_state:
        for fk, val in current_form_state.items():
            if val not in (None, "", []) and fk not in session["slots"]:
                if fk in ("farm_size", "area_value"):
                    session["slots"].setdefault("area", val)
                elif fk == "farm_size_unit":
                    session["slots"].setdefault("area_unit", val)
                else:
                    session["slots"][fk] = val
    if current_results:
        for rk, rv in current_results.items():
            if rv is not None:
                session["last_results"][rk] = rv

    raw_text = (transcript or "").strip()
    if not raw_text:
        lang = ui_lang if ui_lang in ("en", "te", "hi") else session.get("lang", "en")
        msg = _msg(
            "I did not hear anything clearly. Please speak again or type your question below.",
            "మీరు చెప్పినది స్పష్టంగా వినిపించలేదు. దయచేసి మళ్ళీ మాట్లాడండి లేదా క్రింద టైప్ చేయండి.",
            "मुझे स्पष्ट सुनाई नहीं दिया। कृपया फिर से बोलें या नीचे टाइप करें।",
            lang,
        )
        return {
            "session_id": session["session_id"],
            "recognized_transcription": raw_text,
            "detected_language": lang,
            "intent": "empty",
            "secondary_intents": [],
            "extracted_entities": {},
            "normalized_values": session["slots"],
            "missing_required": [],
            "followup_question": None,
            "actions": [],
            "requires_confirmation": False,
            "confirmation_prompt": None,
            "reply_text": msg,
            "speech_summary": msg,
            "detailed_explanation": msg,
            "tool_result": None,
            "provider_info": llm_provider.provider_status(),
        }

    parsed = nlu.parse_utterance(
        raw_text,
        ui_lang=ui_lang,
        current_route=current_route,
        known_slots=session["slots"],
        pending_followup=session.get("pending_followup"),
        has_pending_confirmation=bool(session.get("pending_confirmation")),
    )

    # Optional schema-validated LLM refinement if key is configured
    llm_out, llm_err = llm_provider.understand_with_llm(
        raw_text, ui_lang=ui_lang, current_route=current_route, slots=session["slots"]
    )
    if llm_out:
        if llm_out.primary_intent and parsed["primary_intent"] in ("unknown", "general_agri_qa"):
            parsed["primary_intent"] = llm_out.primary_intent
        if llm_out.entities:
            for ek, ev in llm_out.entities.items():
                if ev not in (None, "") and ek not in parsed["entities"]:
                    parsed["entities"][ek] = ev
        if llm_out.target_page and not parsed.get("target_page"):
            parsed["target_page"] = llm_out.target_page

    lang = parsed["detected_language"]
    session["lang"] = lang
    intent = parsed["primary_intent"]
    secondary = parsed["secondary_intents"]
    valid_entities, validation_warnings = _validate_entities(parsed["entities"], lang)

    actions: list[dict[str, Any]] = []
    tool_result: Any = None
    followup_q: str | None = None
    missing_required: list[str] = []
    requires_confirmation = False
    confirmation_prompt: str | None = None
    reply_text = ""
    speech_summary = ""
    detailed_explanation = ""

    # Update session context slots with validated entities
    updated_slots, changed_keys = context_store.update_slots(
        session, valid_entities, is_correction=parsed.get("is_correction", False)
    )
    session["pending_followup"] = None

    # Handle destructive action confirmations
    if intent == "confirm_action" and session.get("pending_confirmation"):
        pending = session.pop("pending_confirmation")
        if pending["action"] == "reset_form":
            session["slots"] = {}
            actions.append({"type": "reset_form"})
            reply_text = _msg("Form and session inputs have been reset.", "ఫారమ్ మరియు వివరాలు రీసెట్ చేయబడ్డాయి.", "फ़ॉर्म और सत्र की जानकारी रीसेट कर दी गई है।", lang)
        elif pending["action"] == "clear_conversation":
            cid = session["session_id"]
            context_store.clear_session(cid)
            actions.append({"type": "clear_conversation"})
            reply_text = _msg("Conversation memory has been cleared.", "సంభాషణ చరిత్ర క్లియర్ చేయబడింది.", "बातचीत का इतिहास साफ़ कर दिया गया है।", lang)
        speech_summary = detailed_explanation = reply_text

    elif intent == "cancel_action" and session.get("pending_confirmation"):
        session.pop("pending_confirmation", None)
        reply_text = _msg("Cancelled. Your existing data is preserved.", "రద్దు చేయబడింది. మీ వివరాలు అలాగే ఉన్నాయి.", "रद्द किया गया। आपका डेटा सुरक्षित है।", lang)
        speech_summary = detailed_explanation = reply_text

    elif intent in ("reset_form", "clear_conversation"):
        requires_confirmation = True
        session["pending_confirmation"] = {"action": intent}
        confirmation_prompt = (
            _msg("Are you sure you want to reset all form fields? Say Yes to confirm or No to cancel.", "ఫారమ్ వివరాలను పూర్తిగా క్లియర్ చేయాలా? అవును లేదా వద్దు అని చెప్పండి.", "क्या आप वाकई सभी फ़ॉर्म फ़ील्ड रीसेट करना चाहते हैं? हाँ या नहीं कहें।", lang)
            if intent == "reset_form"
            else _msg("Clear our entire conversation history? Say Yes to confirm or No to cancel.", "మొత్తం సంభాషణను క్లియర్ చేయాలా? అవును లేదా వద్దు అని చెప్పండి.", "क्या आप पूरी बातचीत साफ़ करना चाहते हैं? हाँ या नहीं कहें।", lang)
        )
        reply_text = speech_summary = detailed_explanation = confirmation_prompt

    elif intent == "change_language":
        tl = valid_entities.get("target_lang", lang)
        session["lang"] = tl
        actions.append({"type": "set_language", "lang": tl})
        reply_text = speech_summary = detailed_explanation = _msg(
            "Language switched to English. How can I help with your farm?",
            "భాష తెలుగులోకి మార్చబడింది. మీ పొలం గురించి ఏమి సహాయం కావాలి?",
            "भाषा हिन्दी में बदल दी गई है। बताइए मैं आपकी खेती में क्या मदद कर सकता हूँ?",
            tl,
        )
        lang = tl

    elif intent == "stop_speaking":
        actions.append({"type": "stop_speaking"})
        reply_text = speech_summary = detailed_explanation = _msg("Stopped speaking.", "మాట్లాడటం ఆపాను.", "बोलना बंद कर दिया गया है।", lang)

    elif intent == "repeat_answer":
        last_rep = session.get("last_reply") or _msg("There is no previous response to repeat yet.", "మళ్ళీ చదవడానికి మునుపటి సమాధానం లేదు.", "दोहराने के लिए कोई पिछला उत्तर नहीं है।", lang)
        actions.append({"type": "repeat_answer"})
        reply_text = last_rep
        speech_summary = session.get("last_speech_summary") or last_rep
        detailed_explanation = session.get("last_detailed_explanation") or last_rep

    elif intent == "read_result":
        actions.append({"type": "speak_summary"})
        if session["last_results"].get("crop_recommendation"):
            speech_summary, detailed_explanation = _explain_recommendation(session["last_results"]["crop_recommendation"], None, lang)
            reply_text = speech_summary
        else:
            reply_text = speech_summary = detailed_explanation = _msg(
                "Reading the current page result.",
                "ప్రస్తుత ఫలితాన్ని చదువుతున్నాను.",
                "वर्तमान परिणाम पढ़कर सुनाया जा रहा है।",
                lang,
            )

    elif intent == "navigate_back":
        actions.append({"type": "navigate_back"})
        reply_text = speech_summary = detailed_explanation = _msg("Going back to the previous page.", "మునుపటి పేజీకి వెళ్తున్నాము.", "पिछले पेज पर वापस जा रहे हैं।", lang)

    elif intent == "navigate":
        dest = parsed.get("target_page") or "/dashboard"
        actions.append({"type": "navigate", "path": dest})
        fields = _to_form_fields(updated_slots, dest)
        if fields:
            actions.append({"type": "fill_form", "path": dest, "fields": fields})
        pname = _page_name(dest, lang)
        reply_text = speech_summary = detailed_explanation = _msg(
            f"Opened {pname}.",
            f"{pname} పేజీని తెరిచాను.",
            f"{pname} पेज खोल दिया गया है।",
            lang,
        )

    elif intent == "explain_result":
        rec = session["last_results"].get("crop_recommendation")
        if rec:
            speech_summary, detailed_explanation = _explain_recommendation(rec, parsed.get("ordinal_ref"), lang)
            reply_text = detailed_explanation
        else:
            reply_text = speech_summary = detailed_explanation = _msg(
                "Please run a Crop Recommendation first (or share your district, soil type, and water availability) so I can explain the exact recommendation.",
                "ముందుగా పంట సిఫార్సు పొందండి లేదా మీ జిల్లా, నేల రకం, నీటి వసతి చెప్పండి — అప్పుడు కారణాలు వివరిస్తాను.",
                "कृपया पहले फसल सुझाव चलाएँ या अपना ज़िला, मिट्टी और पानी की स्थिति बताएं ताकि मैं कारण समझा सकूँ।",
                lang,
            )

    elif intent == "crop_compare":
        c_list = list(valid_entities.get("crops") or [])
        rec = session["last_results"].get("crop_recommendation")
        if rec and parsed.get("ordinal_ref") is not None:
            recs = rec.get("recommendations") or []
            ref_idx = parsed["ordinal_ref"]
            if 0 <= ref_idx < len(recs):
                c_list.append(recs[ref_idx]["crop"])
            if recs and len(c_list) == 1 and recs[0]["crop"] not in c_list:
                c_list.insert(0, recs[0]["crop"])
        if len(c_list) < 2 and rec and len(rec.get("recommendations") or []) >= 2:
            c_list = [rec["recommendations"][0]["crop"], rec["recommendations"][1]["crop"]]
        if len(c_list) >= 2:
            speech_summary, detailed_explanation, tool_result = _compare_crops(c_list, updated_slots, lang)
            reply_text = detailed_explanation
        else:
            followup_q = FOLLOWUP_PROMPTS["crop"][lang]
            session["pending_followup"] = "crop"
            reply_text = speech_summary = detailed_explanation = _msg(
                "Please name at least two crops to compare (for example, maize and chickpea).",
                "పోల్చడానికి కనీసం రెండు పంటల పేర్లు చెప్పండి (ఉదాహరణకు మొక్కజొన్న మరియు శనగ).",
                "तुलना करने के लिए कम से कम दो फसलों के नाम बताएं (जैसे मक्का और चना)।",
                lang,
            )

    elif intent == "general_agri_qa":
        qa = knowledge_qa.answer_general_question(raw_text, lang)
        if not qa and llm_out and llm_out.answer_text:
            qa = llm_out.answer_text
        if qa:
            reply_text = speech_summary = detailed_explanation = qa
        else:
            reply_text = speech_summary = detailed_explanation = _msg(
                "I can answer questions about Indian soils, Kharif/Rabi seasons, NPK nutrients, soil pH, water requirements, crop rotation, schemes, and GeoYield models. Could you rephrase your agricultural question?",
                "నేల రకాలు, ఖరీఫ్/రబీ సీజన్లు, NPK పోషకాలు, నేల pH, పంట మార్పిడి మరియు ప్రభుత్వ పథకాల గురించి అడగండి.",
                "आप मिट्टी, खरीफ/रबी मौसम, NPK पोषक तत्व, मिट्टी का pH, फसल चक्र या योजनाओं के बारे में कोई भी प्रश्न पूछ सकते हैं।",
                lang,
            )

    elif intent == "schemes_lookup":
        dest = "/schemes"
        if current_route != dest:
            actions.append({"type": "navigate", "path": dest})
        fields = _to_form_fields(updated_slots, dest)
        if fields:
            actions.append({"type": "fill_form", "path": dest, "fields": fields})
        tool_result = schemes_service.for_farmer(
            state=updated_slots.get("state"),
            district=updated_slots.get("district"),
            crop=updated_slots.get("crop"),
            season=updated_slots.get("season"),
            lang=lang,
        )
        session["last_results"]["schemes"] = tool_result
        actions.append({"type": "apply_result", "module": "schemes", "data": tool_result})
        sc_list = (tool_result.get("schemes") or [])[:4]
        names = ", ".join(s.get("name", "") for s in sc_list)
        st_lbl = updated_slots.get("state") or "India"
        reply_text = _msg(
            f"Found {len(tool_result.get('schemes') or [])} verified schemes for {st_lbl}: {names}. (Verified {tool_result.get('last_verified_date', 'N/A')}).",
            f"{st_lbl} కోసం {len(tool_result.get('schemes') or [])} ప్రభుత్వ పథకాలు ఉన్నాయి: {names}.",
            f"{st_lbl} के लिए {len(tool_result.get('schemes') or [])} सरकारी योजनाएँ उपलब्ध हैं: {names}।",
            lang,
        )
        speech_summary = detailed_explanation = reply_text

    elif intent == "market_price":
        crop_q = updated_slots.get("crop")
        if not crop_q:
            missing_required.append("crop")
            followup_q = FOLLOWUP_PROMPTS["crop"][lang]
            session["pending_followup"] = "crop"
            reply_text = speech_summary = detailed_explanation = followup_q
        else:
            msp = prices.msp_for_crop(crop_q)
            if msp:
                reply_text = _msg(
                    f"Official CACP Minimum Support Price benchmark for {crop_name(crop_q, lang)} is ₹{msp['msp_inr_q']}/quintal ({msp.get('year', '2024-25')}). Live Agmarknet daily mandi prices require a DATA_GOV_API_KEY.",
                    f"{crop_name(crop_q, lang)} అధికారిక MSP ధర క్వింటాలుకు ₹{msp['msp_inr_q']}. లైవ్ మండీ ధరలకు DATA_GOV_API_KEY అవసరం.",
                    f"{crop_name(crop_q, lang)} का आधिकारिक MSP ₹{msp['msp_inr_q']}/क्विंटल है। लाइव मंडी भाव के लिए DATA_GOV_API_KEY आवश्यक है।",
                    lang,
                )
            else:
                reply_text = _msg(
                    f"No fixed CACP MSP or live mandi price is available locally for {crop_name(crop_q, lang)}. Enter your local mandi rate in the Profit calculator for net return estimates.",
                    f"{crop_name(crop_q, lang)} కి స్థిర MSP లేదా లైవ్ ధర అందుబాటులో లేదు. లాభం పేజీలో మీ మండీ ధరను నమోదు చేయండి.",
                    f"{crop_name(crop_q, lang)} के लिए MSP या लाइव मंडी भाव उपलब्ध नहीं है। मुनाफा पेज में अपना स्थानीय मंडी भाव दर्ज करें।",
                    lang,
                )
            speech_summary = detailed_explanation = reply_text

    elif intent == "profit_estimate":
        dest = "/profit"
        if current_route != dest:
            actions.append({"type": "navigate", "path": dest})
        fields = _to_form_fields(updated_slots, dest)
        if fields:
            actions.append({"type": "fill_form", "path": dest, "fields": fields})

        if not updated_slots.get("state"):
            missing_required.append("district")
            followup_q = FOLLOWUP_PROMPTS["district"][lang]
            session["pending_followup"] = "district"
            reply_text = speech_summary = detailed_explanation = _msg(
                f"Opened Profit Calculator. {followup_q}",
                f"లాభం అంచనా పేజీ తెరిచాను. {followup_q}",
                f"मुनाफा कैलकुलेटर खोल दिया है। {followup_q}",
                lang,
            )
        else:
            area_val = float(updated_slots.get("area") or 1.0)
            season_val = updated_slots.get("season") or "Kharif"
            cands = profit_service.candidates(updated_slots["state"], updated_slots.get("district"), season_val)
            if updated_slots.get("crop") and updated_slots["crop"] not in cands:
                cands = [updated_slots["crop"]] + cands[:4]
            price_map = {}
            if updated_slots.get("price") and updated_slots.get("crop"):
                price_map[updated_slots["crop"]] = float(updated_slots["price"])
            tool_result = profit_service.compare({
                "state": updated_slots["state"],
                "district": updated_slots.get("district"),
                "season": season_val,
                "area": area_val,
                "area_unit": updated_slots.get("area_unit") or "acre",
                "crops": cands[:5],
                "prices": price_map,
                "costs": {},
                "lang": lang,
            })
            session["last_results"]["profit"] = tool_result
            actions.append({"type": "apply_result", "module": "profit", "data": tool_result})
            rows = tool_result.get("rows") or []
            top_row = rows[0] if rows else None
            if top_row and top_row.get("income") is not None:
                reply_text = _msg(
                    f"Estimated gross return for {top_row['crop']} in {updated_slots.get('district') or updated_slots['state']} ({season_val}, {area_val} {updated_slots.get('area_unit') or 'acre'}): ₹{top_row['income']:,.0f} using MSP/market reference; enter your actual seed/fertilizer/labour costs for net profit (not a guarantee).",
                    f"{updated_slots.get('district') or updated_slots['state']} లో {top_row['crop']} అంచనా ఆదాయం సుమారు ₹{top_row['income']:,.0f}. ఖచ్చితమైన నికర లాభం కోసం మీ ఖర్చులు నమోదు చేయండి.",
                    f"{updated_slots.get('district') or updated_slots['state']} में {top_row['crop']} की अनुमानित आय ₹{top_row['income']:,.0f} है। शुद्ध लाभ के लिए अपनी खेती लागत दर्ज करें।",
                    lang,
                )
            else:
                reply_text = _msg(
                    f"Loaded regional profit candidates for {updated_slots.get('district') or updated_slots['state']} ({season_val}). Enter local mandi prices and costs on screen to calculate net profit.",
                    f"{updated_slots.get('district') or updated_slots['state']} పంటలు లోడ్ అయ్యాయి. నికర లాభం కోసం స్థానిక ధర మరియు ఖర్చులు నమోదు చేయండి.",
                    f"{updated_slots.get('district') or updated_slots['state']} की फसलें लोड हो गई हैं। शुद्ध मुनाफे के लिए मंडी भाव और लागत दर्ज करें।",
                    lang,
                )
            speech_summary = detailed_explanation = reply_text

    elif intent == "fertilizer_advice":
        dest = "/fertilizer"
        if current_route != dest:
            actions.append({"type": "navigate", "path": dest})
        fields = _to_form_fields(updated_slots, dest)
        if fields:
            actions.append({"type": "fill_form", "path": dest, "fields": fields})

        crop_q = updated_slots.get("crop")
        if not crop_q:
            missing_required.append("crop")
            followup_q = FOLLOWUP_PROMPTS["crop"][lang]
            session["pending_followup"] = "crop"
            reply_text = speech_summary = detailed_explanation = _msg(
                f"Opened Fertilizer Advisor. {followup_q}",
                f"ఎరువుల సలహా పేజీ తెరిచాను. {followup_q}",
                f"उर्वरक सलाह पेज खोल दिया है। {followup_q}",
                lang,
            )
        else:
            tool_result = fertilizer_service.recommend_schedule({
                "crop": crop_q,
                "season": updated_slots.get("season"),
                "irrigation": updated_slots.get("irrigation") or "irrigated",
                "area": float(updated_slots.get("area") or 1.0),
                "area_unit": updated_slots.get("area_unit") or "acre",
                "state": updated_slots.get("state"),
                "district": updated_slots.get("district"),
                "soil_type": updated_slots.get("soil_type"),
                "N": updated_slots.get("N"),
                "P": updated_slots.get("P"),
                "K": updated_slots.get("K"),
                "n_level": updated_slots.get("n_level"),
                "p_level": updated_slots.get("p_level"),
                "k_level": updated_slots.get("k_level"),
                "ph": updated_slots.get("ph"),
                "has_soil_health_card": all(updated_slots.get(k) is not None for k in ("N", "P", "K")),
                "lang": lang,
            })
            session["last_results"]["fertilizer"] = tool_result
            if tool_result.get("status") in ("ok", "recommended"):
                actions.append({"type": "apply_result", "module": "fertilizer", "data": tool_result})
                rdf = tool_result.get("adjusted_nutrient_kg_ha") or {}
                prods = (tool_result.get("product_matching") or {}).get("primary_plan", {}).get("products") or []
                bag_txt = ", ".join(
                    f"{p['fertilizer']}: {p['exact_application_farm_kg']} kg ({p['bags_to_purchase']} bags)"
                    for p in prods[:3]
                )
                area_disp = f"{tool_result.get('area_input', 1)} {tool_result.get('area_unit', 'acre')}"
                crop_disp = tool_result.get("crop") or crop_q
                ev_cls = tool_result.get("evidence_classification", "Partially verified")
                reply_text = _msg(
                    f"ICAR/SAU nutrient guideline for {crop_disp} ({area_disp}): target N-P₂O₅-K₂O {rdf.get('N')}-{rdf.get('P2O5')}-{rdf.get('K2O')} kg/ha. Products: {bag_txt or 'check split schedule on screen'}. Evidence: {ev_cls}.",
                    f"{crop_disp} ({area_disp}) కోసం ICAR ఎరువుల సూచన: N-P₂O₅-K₂O {rdf.get('N')}-{rdf.get('P2O5')}-{rdf.get('K2O')} kg/ha. ఎరువులు: {bag_txt or 'స్క్రీన్‌పై వివరాలను చూడండి'}.",
                    f"{crop_disp} ({area_disp}) के लिए ICAR उर्वरक सलाह: N-P₂O₅-K₂O {rdf.get('N')}-{rdf.get('P2O5')}-{rdf.get('K2O')} kg/ha। उर्वरक: {bag_txt or 'स्क्रीन पर देखें'}।",
                    lang,
                )
            else:
                reply_text = tool_result.get("message") or _msg(
                    f"Opened Fertilizer Advisor for {crop_q}. Review soil test fields on screen.",
                    f"{crop_q} కోసం ఎరువుల పేజీ తెరిచాను.",
                    f"{crop_q} के लिए उर्वरक पेज खोल दिया है।",
                    lang,
                )
            speech_summary = detailed_explanation = reply_text

    elif intent == "yield_predict":
        dest = "/yield-prediction"
        if current_route != dest:
            actions.append({"type": "navigate", "path": dest})
        fields = _to_form_fields(updated_slots, dest)
        if fields:
            actions.append({"type": "fill_form", "path": dest, "fields": fields})

        need = [k for k in ("state", "district", "crop") if not updated_slots.get(k)]
        if need:
            nxt = "district" if "district" in need or "state" in need else "crop"
            missing_required.extend(need)
            followup_q = FOLLOWUP_PROMPTS[nxt][lang]
            session["pending_followup"] = nxt
            reply_text = speech_summary = detailed_explanation = _msg(
                f"Updated Yield Prediction form. {followup_q}",
                f"దిగుబడి అంచనా ఫారమ్ అప్‌డేట్ చేశాను. {followup_q}",
                f"उपज अनुमान फ़ॉर्म अपडेट कर दिया है। {followup_q}",
                lang,
            )
        else:
            area_raw = float(updated_slots.get("area") or 1.0)
            unit = updated_slots.get("area_unit") or "acre"
            area_acres = area_raw * 2.47105 if unit == "hectare" else area_raw
            y_res = yield_service.predict({
                "state": updated_slots["state"],
                "district": updated_slots["district"],
                "crop": crop_name(updated_slots["crop"], "en"),
                "season": updated_slots.get("season") or "Kharif",
                "area_acres": area_acres,
                "area_unit": unit,
                "soil_type": updated_slots.get("soil_type"),
                "irrigation": updated_slots.get("irrigation"),
                "lang": lang,
            })
            if "error" not in y_res and y_res.get("model_status") == "trained":
                tool_result = y_res
                session["last_results"]["yield_prediction"] = y_res
                actions.append({"type": "apply_result", "module": "yield_prediction", "data": y_res})
                reply_text = _msg(
                    f"Predicted yield for {y_res.get('crop', updated_slots['crop'])} in {updated_slots['district']}: {y_res['predicted_yield']} t/ha (total ~{y_res['expected_total_production']} tonnes for {area_raw} {unit}; P10–P90 range: {y_res.get('lower_bound_t_ha', '-')}–{y_res.get('upper_bound_t_ha', '-')} t/ha).",
                    f"{updated_slots['district']} లో {updated_slots['crop']} అంచనా దిగుబడి: హెక్టారుకు {y_res['predicted_yield']} టన్నులు (మొత్తం ~{y_res['expected_total_production']} టన్నులు).",
                    f"{updated_slots['district']} में {updated_slots['crop']} की अनुमानित उपज {y_res['predicted_yield']} टन/हेक्टेयर (कुल ~{y_res['expected_total_production']} टन) है।",
                    lang,
                )
            else:
                actions.append({"type": "submit_form"})
                reply_text = y_res.get("error") or y_res.get("message") or _msg("Updated yield fields.", "వివరాలు నమోదు చేశాను.", "विवरण दर्ज कर दिए हैं।", lang)
            speech_summary = detailed_explanation = reply_text

    elif intent == "crop_health":
        dest = "/crop-health"
        if current_route != dest:
            actions.append({"type": "navigate", "path": dest})
        fields = _to_form_fields(updated_slots, dest)
        if fields:
            actions.append({"type": "fill_form", "path": dest, "fields": fields})
        reply_text = speech_summary = detailed_explanation = _msg(
            "Opened Crop Health. You can upload a leaf photo or describe visible symptoms (like yellow leaves or brown spots); I will not guess a disease without an image or symptoms.",
            "పంట ఆరోగ్యం పేజీ తెరిచాను. దయచేసి ఆకు ఫోటో అప్‌లోడ్ చేయండి లేదా లక్షణాలు చెప్పండి.",
            "फसल स्वास्थ्य पेज खोल दिया है। कृपया पत्ते की फ़ोटो अपलोड करें या लक्षण बताएं।",
            lang,
        )

    elif intent == "data_coverage":
        dest = "/data-coverage"
        actions.append({"type": "navigate", "path": dest})
        if updated_slots.get("state"):
            tool_result = coverage_service.district_coverage(updated_slots["state"], updated_slots.get("district"))
            reply_text = _msg(
                f"Coverage for {tool_result.get('district') or tool_result.get('state')}: {tool_result.get('reliability_tier')} ({tool_result.get('crop_records', 0)} DES records across {tool_result.get('unique_crops', 0)} crops).",
                f"{tool_result.get('district') or tool_result.get('state')} డేటా కవరేజ్: {tool_result.get('reliability_tier')} ({tool_result.get('crop_records', 0)} DES రికార్డులు).",
                f"{tool_result.get('district') or tool_result.get('state')} डेटा कवरेज: {tool_result.get('reliability_tier')} ({tool_result.get('crop_records', 0)} DES रिकॉर्ड).",
                lang,
            )
        else:
            tool_result = coverage_service.summary()
            reply_text = _msg(
                f"Pan-India coverage spans {tool_result.get('total_states_and_uts', 36)} States/UTs and {tool_result.get('districts_with_crop_records', 0)} districts with DES crop records.",
                f"భారతదేశవ్యాప్తంగా {tool_result.get('total_states_and_uts', 36)} రాష్ట్రాలు/కేంద్రపాలిత ప్రాంతాలు మరియు {tool_result.get('districts_with_crop_records', 0)} జిల్లాల డేటా ఉంది.",
                f"पूरे भारत के {tool_result.get('total_states_and_uts', 36)} राज्यों/UT और {tool_result.get('districts_with_crop_records', 0)} ज़िलों का डेटा उपलब्ध है।",
                lang,
            )
        speech_summary = detailed_explanation = reply_text

    elif intent == "history_lookup":
        actions.append({"type": "navigate", "path": "/history"})
        items = db.list_history(None, 5)
        tool_result = {"recent": items}
        if items:
            latest = items[0]
            reply_text = _msg(
                f"Opened History. Your most recent analysis ({latest['module']}) summary: {latest['summary']}",
                f"చరిత్ర పేజీ తెరిచాను. మీ తాజా విశ్లేషణ: {latest['summary']}",
                f"इतिहास पेज खोला गया। आपका सबसे हालिया विश्लेषण: {latest['summary']}",
                lang,
            )
        else:
            reply_text = _msg("Opened History. No saved analyses were found yet.", "చరిత్ర పేజీ తెరిచాను. ఇంకా సేవ్ చేసిన ఫలితాలు లేవు.", "इतिहास पेज खोला गया। अभी कोई सहेजा गया परिणाम नहीं है।", lang)
        speech_summary = detailed_explanation = reply_text

    elif intent == "fill_form" and current_route != "/crop-recommendation":
        fields = _to_form_fields(updated_slots, current_route)
        if fields:
            actions.append({"type": "fill_form", "path": current_route, "fields": fields})
        reply_text = speech_summary = detailed_explanation = _msg(
            f"Updated {len(fields)} field(s): {', '.join(fields.keys())}.",
            f"{len(fields)} వివరాలను ఫారమ్‌లో నమోదు చేశాను.",
            f"फ़ॉर्म के {len(fields)} फ़ील्ड अपडेट कर दिए गए हैं।",
            lang,
        )

    elif intent in ("crop_recommend", "fill_form"):
        dest = "/crop-recommendation"
        if current_route != dest or "navigate" in secondary or parsed.get("target_page") == dest:
            if current_route != dest:
                actions.append({"type": "navigate", "path": dest})
        fields = _to_form_fields(updated_slots, dest)
        if fields:
            actions.append({"type": "fill_form", "path": dest, "fields": fields})

        # Check minimal essential inputs to produce a helpful recommendation (never block on optional fields!)
        has_any_soil = bool(
            updated_slots.get("soil_type")
            or any(updated_slots.get(k) is not None for k in ("N", "P", "K", "n_level", "p_level", "k_level"))
        )
        has_location = bool(updated_slots.get("state") and updated_slots.get("district"))

        if not has_location and not has_any_soil:
            missing_required.extend(["district", "soil_type"])
            followup_q = FOLLOWUP_PROMPTS["district"][lang]
            session["pending_followup"] = "district"
            reply_text = speech_summary = detailed_explanation = _msg(
                f"I can recommend suitable crops right away. First, {followup_q}",
                f"మీకు సరైన పంటలను సూచించగలను. ముందుగా, {followup_q}",
                f"मैं आपको उपयुक्त फसलें बता सकता हूँ। पहले, {followup_q}",
                lang,
            )
        elif not has_any_soil:
            missing_required.append("soil_type")
            followup_q = FOLLOWUP_PROMPTS["soil_type"][lang]
            session["pending_followup"] = "soil_type"
            reply_text = speech_summary = detailed_explanation = _msg(
                f"Got it ({updated_slots.get('district') or updated_slots.get('state')}). {followup_q}",
                f"సరే ({updated_slots.get('district') or updated_slots.get('state')}). {followup_q}",
                f"ठीक है ({updated_slots.get('district') or updated_slots.get('state')})। {followup_q}",
                lang,
            )
        else:
            # Execute the real recommendation engine
            payload = {
                "state": updated_slots.get("state"),
                "district": updated_slots.get("district"),
                "subdistrict": updated_slots.get("subdistrict"),
                "soil_type": updated_slots.get("soil_type"),
                "season": updated_slots.get("season"),
                "water": updated_slots.get("water"),
                "irrigation": updated_slots.get("irrigation"),
                "water_source": updated_slots.get("water_source"),
                "last_crop": updated_slots.get("last_crop"),
                "N": updated_slots.get("N"),
                "P": updated_slots.get("P"),
                "K": updated_slots.get("K"),
                "n_level": updated_slots.get("n_level"),
                "p_level": updated_slots.get("p_level"),
                "k_level": updated_slots.get("k_level"),
                "ph": updated_slots.get("ph"),
                "temperature": updated_slots.get("temperature"),
                "humidity": updated_slots.get("humidity"),
                "rainfall": updated_slots.get("rainfall"),
                "seasonal_rainfall_mm": updated_slots.get("seasonal_rainfall_mm"),
                "has_soil_health_card": all(updated_slots.get(k) is not None for k in ("N", "P", "K")),
                "use_climate_api": True,
                "lang": lang,
                "top_k": 4,
            }
            rec = crop_service.recommend(payload)
            if rec.get("model_status") == "trained":
                tool_result = rec
                session["last_results"]["crop_recommendation"] = rec
                actions.append({"type": "apply_result", "module": "crop_recommendation", "data": rec})
                recs = rec.get("recommendations") or []
                top_names = ", ".join(
                    f"{r['crop_label']} (ML {round((r['model_probability'] or 0)*100)}%, Agro {r['agronomic_suitability']}%)"
                    for r in recs[:3]
                )
                prov_note = (
                    _msg(
                        " Note: marked Provisional because measured Soil Health Card values are missing or incomplete.",
                        " గమనిక: ల్యాబ్ సాయిల్ హెల్త్ కార్డ్ విలువలు లేకపోవడంతో ఇది తాత్కాలిక (Provisional) సిఫార్సు.",
                        " नोट: लैब मृदा स्वास्थ्य कार्ड न होने के कारण यह अनंतिम (Provisional) सुझाव है।",
                        lang,
                    )
                    if rec.get("is_provisional")
                    else ""
                )
                reply_text = _msg(
                    f"Top seasonal crop options for {updated_slots.get('district') or updated_slots.get('state') or 'your farm'}: {top_names}.{prov_note}",
                    f"{updated_slots.get('district') or updated_slots.get('state') or 'మీ పొలం'} కోసం ఉత్తమ సీజనల్ పంటలు: {top_names}.{prov_note}",
                    f"{updated_slots.get('district') or updated_slots.get('state') or 'आपके खेत'} के लिए प्रमुख मौसमी फसलें: {top_names}।{prov_note}",
                    lang,
                )
                _, detailed_explanation = _explain_recommendation(rec, 0, lang)
                speech_summary = reply_text
            else:
                reply_text = speech_summary = detailed_explanation = rec.get("message") or _msg(
                    "Please provide your district and soil type or Soil Health Card values.",
                    "దయచేసి మీ జిల్లా మరియు నేల రకం లేదా NPK విలువలు చెప్పండి.",
                    "कृपया अपना ज़िला और मिट्टी का प्रकार या NPK मान बताएं।",
                    lang,
                )

    else:
        reply_text = speech_summary = detailed_explanation = _msg(
            "I could not understand that clearly. You can describe your farm conditions naturally (district, soil type, acres, season, water) or ask a farming question in English, Telugu, or Hindi.",
            "క్షమించండి, నాకు స్పష్టంగా అర్థం కాలేదు. మీ జిల్లా, నేల రకం, ఎకరాలు, సీజన్ లేదా ఏదైనా వ్యవసాయ ప్రశ్నను తెలుగు, ఇంగ్లీష్ లేదా హిందీలో అడగండి.",
            "क्षमा करें, मैं स्पष्ट समझ नहीं पाया। आप अपने खेत का ज़िला, मिट्टी, एकड़, मौसम या कोई भी खेती से जुड़ा प्रश्न हिन्दी, तेलुगु या अंग्रेजी में पूछ सकते हैं।",
            lang,
        )

    if validation_warnings:
        warn_str = " (" + " ".join(validation_warnings) + ")"
        reply_text += warn_str

    session["history"].append({"role": "user", "text": raw_text, "lang": lang})
    session["history"].append({"role": "assistant", "text": reply_text, "lang": lang, "intent": intent})
    session["last_reply"] = reply_text
    session["last_speech_summary"] = speech_summary or reply_text
    session["last_detailed_explanation"] = detailed_explanation or reply_text
    session["last_intent"] = intent
    context_store.save_session(session)

    safe_actions = [a for a in actions if a.get("type") in ALLOWED_ACTIONS]
    return {
        "session_id": session["session_id"],
        "recognized_transcription": raw_text,
        "detected_language": lang,
        "intent": intent,
        "secondary_intents": secondary,
        "extracted_entities": valid_entities,
        "changed_slots": changed_keys,
        "normalized_values": session["slots"],
        "missing_required": missing_required,
        "followup_question": followup_q,
        "actions": safe_actions,
        "requires_confirmation": requires_confirmation,
        "confirmation_prompt": confirmation_prompt,
        "reply_text": reply_text,
        "speech_summary": speech_summary or reply_text,
        "detailed_explanation": detailed_explanation or reply_text,
        "tool_result": tool_result,
        "llm_fallback_reason": llm_err,
        "provider_info": llm_provider.provider_status(),
    }
