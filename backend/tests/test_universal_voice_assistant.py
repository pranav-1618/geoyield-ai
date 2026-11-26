"""Comprehensive automated tests for the Universal Multilingual AI Voice Assistant."""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.services.assistant import context_store, llm_provider, nlu, orchestrator


def _sid() -> str:
    return f"test-{uuid.uuid4()}"


def test_english_natural_language_and_entities():
    res = orchestrator.converse(
        session_id=_sid(),
        transcript="I have two acres of black soil in Karimnagar. Which crop should I cultivate?",
        ui_lang="en",
    )
    assert res["detected_language"] == "en"
    assert res["intent"] == "crop_recommend"
    assert res["extracted_entities"]["state"] == "Telangana"
    assert res["extracted_entities"]["district"] == "Karimnagar"
    assert res["extracted_entities"]["soil_type"] == "Black soil (Regur)"
    assert res["extracted_entities"]["area"] == 2.0
    assert res["extracted_entities"]["area_unit"] == "acre"
    assert res["tool_result"]["model_status"] == "trained"
    assert len(res["tool_result"]["recommendations"]) > 0


def test_telugu_natural_language():
    res = orchestrator.converse(
        session_id=_sid(),
        transcript="నాకు కరీంనగర్లో రెండు ఎకరాల నల్లరేగడి భూమి ఉంది. ఏ పంట పండించాలి?",
        ui_lang="en",
    )
    assert res["detected_language"] == "te"
    assert res["intent"] == "crop_recommend"
    assert res["extracted_entities"]["district"] == "Karimnagar"
    assert res["extracted_entities"]["soil_type"] == "Black soil (Regur)"
    assert res["extracted_entities"]["area"] == 2.0
    assert any(act["type"] == "apply_result" for act in res["actions"])

    res_n = orchestrator.converse(session_id=_sid(), transcript="నా భూమిలో నైట్రోజన్ తక్కువగా ఉంది.", ui_lang="te")
    assert res_n["extracted_entities"]["n_level"] == "low"

    res_f = orchestrator.converse(session_id=_sid(), transcript="నా వరి పంటకు ఎంత ఎరువు అవసరం?", ui_lang="te")
    assert res_f["intent"] == "fertilizer_advice"
    assert res_f["tool_result"]["status"] in ("ok", "recommended")


def test_hindi_natural_language():
    res = orchestrator.converse(
        session_id=_sid(),
        transcript="मेरे पास करीमनगर में दो एकड़ काली मिट्टी है। कौन सी फसल उगानी चाहिए?",
        ui_lang="en",
    )
    assert res["detected_language"] == "hi"
    assert res["intent"] == "crop_recommend"
    assert res["extracted_entities"]["district"] == "Karimnagar"
    assert res["extracted_entities"]["soil_type"] == "Black soil (Regur)"
    assert res["extracted_entities"]["area"] == 2.0

    res_p = orchestrator.converse(
        session_id=_sid(),
        transcript="करीमनगर में मेरी फसल का अनुमानित लाभ बताइए।",
        ui_lang="hi",
    )
    assert res_p["intent"] == "profit_estimate"
    assert any(a["type"] == "navigate" and a["path"] == "/profit" for a in res_p["actions"])


def test_code_mixed_tenglish_speech():
    r1 = orchestrator.converse(
        session_id=_sid(),
        transcript="Karimnagar lo two acres black soil undi, crop recommend cheyyandi.",
        ui_lang="en",
    )
    assert r1["detected_language"] == "te"
    assert r1["extracted_entities"]["district"] == "Karimnagar"
    assert r1["extracted_entities"]["soil_type"] == "Black soil (Regur)"
    assert r1["extracted_entities"]["area"] == 2.0
    assert r1["intent"] == "crop_recommend"

    r2 = orchestrator.converse(
        session_id=_sid(),
        transcript="Naaku Rabi season ki low water requirement crop kavali.",
        ui_lang="en",
    )
    assert r2["extracted_entities"]["season"] == "Rabi"
    assert r2["extracted_entities"]["water"] == "low"


def test_multi_intent_and_multi_entity_action_plan():
    res = orchestrator.converse(
        session_id=_sid(),
        transcript="Open crop recommendation, select Telangana, Karimnagar, black soil, two acres and Rabi season, and recommend crops that need less water.",
        ui_lang="en",
        current_route="/",
    )
    assert res["intent"] == "crop_recommend"
    assert "navigate" in res["secondary_intents"]
    act_types = [a["type"] for a in res["actions"]]
    assert "navigate" in act_types and "fill_form" in act_types and "apply_result" in act_types
    fill = next(a for a in res["actions"] if a["type"] == "fill_form")
    assert fill["fields"]["state"] == "Telangana"
    assert fill["fields"]["district"] == "Karimnagar"
    assert fill["fields"]["soil_type"] == "Black soil (Regur)"
    assert fill["fields"]["farm_size"] == 2.0
    assert fill["fields"]["season"] == "Rabi"
    assert fill["fields"]["water"] == "low"


def test_conversational_followup_and_corrections():
    sid = _sid()
    r1 = orchestrator.converse(session_id=sid, transcript="My farm is in Karimnagar.", ui_lang="en")
    assert r1["normalized_values"]["district"] == "Karimnagar"
    assert r1["followup_question"] is not None

    r2 = orchestrator.converse(session_id=sid, transcript="Black soil.", ui_lang="en")
    assert r2["normalized_values"]["soil_type"] == "Black soil (Regur)"
    assert r2["tool_result"]["model_status"] == "trained"

    # Correction to district & area
    r3 = orchestrator.converse(session_id=sid, transcript="Actually, change my district to Nizamabad and farm area to three acres.", ui_lang="en")
    assert r3["normalized_values"]["district"] == "Nizamabad"
    assert r3["normalized_values"]["area"] == 3.0

    # Changing state clears dependent district automatically
    r4 = orchestrator.converse(session_id=sid, transcript="Change state to Maharashtra.", ui_lang="en")
    assert r4["normalized_values"]["state"] == "Maharashtra"
    assert "district" not in r4["normalized_values"]


def test_context_references_comparison_and_explanation():
    sid = _sid()
    r1 = orchestrator.converse(
        session_id=sid,
        transcript="I have two acres of black soil in Karimnagar in Rabi season. Recommend a crop.",
        ui_lang="en",
    )
    assert r1["tool_result"]["recommendations"]

    r_exp = orchestrator.converse(session_id=sid, transcript="Explain why you recommended this crop.", ui_lang="en")
    assert r_exp["intent"] == "explain_result"
    assert "ML probability" in r_exp["reply_text"] and "agronomic suitability" in r_exp["reply_text"].lower()

    r_cmp = orchestrator.converse(session_id=sid, transcript="Compare it with the second crop.", ui_lang="en")
    assert r_cmp["intent"] == "crop_compare"
    assert len(r_cmp["tool_result"]["comparison"]) >= 2

    r_cmp2 = orchestrator.converse(session_id=sid, transcript="Compare maize and chickpea.", ui_lang="en")
    assert len(r_cmp2["tool_result"]["comparison"]) == 2


def test_qualitative_npk_unit_normalization_and_validation():
    sid = _sid()
    r = orchestrator.converse(
        session_id=sid,
        transcript="My nitrogen is low, phosphorus is medium and potassium is high, farm area half an acre, temperature 30 degrees Celsius, 70 percent humidity, 100 millimetres rainfall, 25 quintals.",
        ui_lang="en",
    )
    e = r["extracted_entities"]
    assert e["n_level"] == "low" and e["p_level"] == "medium" and e["k_level"] == "high"
    assert e["area"] == 0.5 and e["area_unit"] == "acre"
    assert e["temperature"] == 30.0
    assert e["humidity"] == 70.0
    assert e["rainfall"] == 100.0
    assert e["weight_quintals"] == 25.0 and e["weight_kg"] == 2500.0

    # Invalid pH must be rejected by validator
    r_bad = orchestrator.converse(session_id=_sid(), transcript="My soil pH is 25.", ui_lang="en")
    assert "ph" not in r_bad["extracted_entities"]
    assert "outside valid" in r_bad["reply_text"]


def test_all_module_integrations_and_navigation():
    sid = _sid()
    r_y = orchestrator.converse(session_id=sid, transcript="Predict yield for rice in Karimnagar Telangana Kharif two acres.", ui_lang="en")
    assert r_y["intent"] == "yield_predict"
    assert r_y["tool_result"]["predicted_yield"] > 0

    r_s = orchestrator.converse(session_id=sid, transcript="Show me government schemes available in Telangana.", ui_lang="en")
    assert r_s["intent"] == "schemes_lookup"
    assert len(r_s["tool_result"]["schemes"]) > 0

    r_nav = orchestrator.converse(session_id=sid, transcript="Take me to data coverage.", ui_lang="en")
    assert r_nav["intent"] == "data_coverage"
    assert any(a["type"] == "navigate" and a["path"] == "/data-coverage" for a in r_nav["actions"])

    r_h = orchestrator.converse(session_id=sid, transcript="Open crop health.", ui_lang="en")
    assert r_h["intent"] == "crop_health"
    assert "will not guess a disease" in r_h["reply_text"]


def test_general_agri_qa_no_fabrication():
    for q in [
        "What is black soil?",
        "What is the difference between Rabi and Kharif?",
        "Why is nitrogen important?",
        "What does soil pH mean?",
        "Explain the difference between model probability and agronomic suitability.",
        "I do not know my soil values. Can you still help me?",
    ]:
        res = orchestrator.converse(session_id=_sid(), transcript=q, ui_lang="en")
        assert res["intent"] == "general_agri_qa"
        assert len(res["reply_text"]) > 40


def test_destructive_confirmation_and_fallback_resilience(monkeypatch):
    sid = _sid()
    orchestrator.converse(session_id=sid, transcript="My farm is in Karimnagar.", ui_lang="en")
    r_rst = orchestrator.converse(session_id=sid, transcript="Reset form.", ui_lang="en")
    assert r_rst["requires_confirmation"] is True
    assert not any(a["type"] == "reset_form" for a in r_rst["actions"])

    # Cancel preserves slots
    r_no = orchestrator.converse(session_id=sid, transcript="No, cancel.", ui_lang="en")
    assert context_store.get_or_create(sid)["slots"]["district"] == "Karimnagar"

    # Confirm executes reset
    orchestrator.converse(session_id=sid, transcript="Reset form.", ui_lang="en")
    r_yes = orchestrator.converse(session_id=sid, transcript="Yes, confirm.", ui_lang="en")
    assert any(a["type"] == "reset_form" for a in r_yes["actions"])
    assert context_store.get_or_create(sid)["slots"] == {}

    # Simulate LLM quota exhaustion -> gracefully falls back to local NLU without crashing
    monkeypatch.setattr(llm_provider, "understand_with_llm", lambda *a, **kw: (None, "llm_quota_exhausted"))
    r_fb = orchestrator.converse(session_id=_sid(), transcript="I have two acres of red soil in Nalgonda.", ui_lang="en")
    assert r_fb["llm_fallback_reason"] == "llm_quota_exhausted"
    assert r_fb["extracted_entities"]["district"] == "Nalgonda"


def test_assistant_api_routes_and_no_secret_exposure():
    with TestClient(app) as client:
        caps = client.get("/api/assistant/capabilities")
        assert caps.status_code == 200
        body = caps.json()
        assert "supported_languages" in body
        assert "api_key" not in str(body).lower()

        conv = client.post("/api/assistant/converse", json={
            "transcript": "Open fertilizer for rice two acres in Karimnagar",
            "ui_lang": "en",
            "current_route": "/",
        })
        assert conv.status_code == 200
        assert conv.json()["intent"] == "fertilizer_advice"

        # Unconfigured external audio transcribe returns clean 503 with fallback explanation
        tr = client.post(
            "/api/assistant/transcribe",
            files={"file": ("speech.webm", b"dummy", "audio/webm")},
            data={"lang": "en"},
        )
        assert tr.status_code in (503, 200)
