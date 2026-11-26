"""Configurable LLM Reasoning Provider for Natural-Language Understanding & Agricultural QA.

Supports:
- OpenAI-compatible Chat Completions (OPENAI_API_KEY / ASSISTANT_LLM_API_KEY)
- Google Gemini REST API (GEMINI_API_KEY / ASSISTANT_LLM_API_KEY)
- Safe automatic fallback to the local multilingual NLU & KB engine when no key is
  configured, network fails, or quota is exceeded.

Security:
- Never exposes API keys to the frontend.
- Validates all LLM JSON responses against a strict Pydantic schema.
- Never executes arbitrary code, SQL, or shell commands from LLM output.
"""
from __future__ import annotations

import json
import os
from typing import Any, Literal, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError


class LLMReasoningOut(BaseModel):
    detected_language: Optional[Literal["en", "te", "hi"]] = None
    primary_intent: Optional[str] = None
    secondary_intents: list[str] = Field(default_factory=list)
    entities: dict[str, Any] = Field(default_factory=dict)
    is_correction: bool = False
    target_page: Optional[str] = None
    answer_text: Optional[str] = None
    needs_clarification: bool = False
    followup_question: Optional[str] = None


def provider_status() -> dict[str, Any]:
    """Return safe, secret-free configuration status for diagnostics & UI."""
    prov = os.getenv("ASSISTANT_LLM_PROVIDER", "auto").strip().lower()
    has_gemini = bool(os.getenv("GEMINI_API_KEY") or (prov == "gemini" and os.getenv("ASSISTANT_LLM_API_KEY")))
    has_openai = bool(os.getenv("OPENAI_API_KEY") or (prov == "openai" and os.getenv("ASSISTANT_LLM_API_KEY")))
    if prov == "none":
        active = "local_hybrid_nlu"
        configured = False
    elif prov == "gemini" or (prov == "auto" and has_gemini):
        active = "gemini" if has_gemini else "local_hybrid_nlu"
        configured = has_gemini
    elif prov == "openai" or (prov == "auto" and has_openai):
        active = "openai" if has_openai else "local_hybrid_nlu"
        configured = has_openai
    else:
        active = "local_hybrid_nlu"
        configured = False

    stt_key = bool(os.getenv("ASSISTANT_STT_API_KEY") or os.getenv("OPENAI_API_KEY"))
    return {
        "llm_provider": active,
        "llm_configured": configured,
        "nlu_mode": "llm_plus_validated_nlu" if configured else "local_multilingual_nlu_and_kb",
        "external_stt_configured": stt_key,
        "supported_languages": ["en", "te", "hi"],
    }


def _system_prompt() -> str:
    return (
        "You are GeoYield AI's agricultural NLU parser. Return ONLY strict JSON matching keys: "
        "{detected_language, primary_intent, secondary_intents, entities, is_correction, target_page, answer_text, needs_clarification, followup_question}. "
        "Allowed primary_intent: navigate, fill_form, crop_recommend, crop_compare, yield_predict, fertilizer_advice, "
        "crop_health, profit_estimate, market_price, schemes_lookup, climate_check, data_coverage, history_lookup, "
        "explain_result, read_result, stop_speaking, repeat_answer, change_language, reset_form, clear_field, general_agri_qa, unknown. "
        "Allowed target_page: /, /dashboard, /crop-recommendation, /yield-prediction, /crop-health, /fertilizer, /profit, /schemes, /data-coverage, /history, /about. "
        "Entity keys: state, district, subdistrict, village, soil_type, season, area, area_unit, crop, crops, last_crop, "
        "N, P, K, n_level, p_level, k_level, ph, ec, organic_carbon, temperature, humidity, rainfall, seasonal_rainfall_mm, "
        "water, irrigation, water_source, sowing_date, fertilizer, symptoms, price, landholding_category, dont_know_soil, target_lang, clear_fields. "
        "Never invent farm measurements, prices, or yields. If answering a general farming question, write answer_text in the user's language."
    )


def understand_with_llm(
    transcript: str,
    *,
    ui_lang: str,
    current_route: str,
    slots: dict[str, Any],
    timeout_s: float = 8.0,
) -> tuple[LLMReasoningOut | None, str | None]:
    """Optionally call configured LLM for complex natural-language reasoning.

    Returns `(validated_output, error_reason)`. Never raises.
    """
    st = provider_status()
    if not st["llm_configured"]:
        return None, "no_llm_key_configured"

    prov = st["llm_provider"]
    user_ctx = json.dumps({
        "transcript": transcript,
        "ui_lang": ui_lang,
        "current_route": current_route,
        "known_slots": slots,
    }, ensure_ascii=False)

    try:
        if prov == "gemini":
            key = os.getenv("GEMINI_API_KEY") or os.getenv("ASSISTANT_LLM_API_KEY") or ""
            model = os.getenv("ASSISTANT_LLM_MODEL", "gemini-2.0-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            body = {
                "contents": [{"role": "user", "parts": [{"text": f"{_system_prompt()}\n\nInput:\n{user_ctx}"}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
            }
            with httpx.Client(timeout=timeout_s) as client:
                r = client.post(url, json=body)
            if r.status_code == 429:
                return None, "llm_quota_exhausted"
            r.raise_for_status()
            txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            return LLMReasoningOut.model_validate_json(txt), None

        if prov == "openai":
            key = os.getenv("OPENAI_API_KEY") or os.getenv("ASSISTANT_LLM_API_KEY") or ""
            base = os.getenv("ASSISTANT_LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
            model = os.getenv("ASSISTANT_LLM_MODEL", "gpt-4o-mini")
            body = {
                "model": model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": _system_prompt()},
                    {"role": "user", "content": user_ctx},
                ],
            }
            with httpx.Client(timeout=timeout_s) as client:
                r = client.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}"}, json=body)
            if r.status_code == 429:
                return None, "llm_quota_exhausted"
            r.raise_for_status()
            txt = r.json()["choices"][0]["message"]["content"]
            return LLMReasoningOut.model_validate_json(txt), None
    except ValidationError:
        return None, "llm_schema_validation_failed"
    except httpx.TimeoutException:
        return None, "llm_timeout"
    except Exception as exc:
        return None, f"llm_error:{exc.__class__.__name__}"

    return None, "unsupported_provider"
