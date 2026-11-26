"""API routes for the Universal Multilingual Conversational AI Assistant."""
from __future__ import annotations

import os
from typing import Any, Optional

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.services.assistant import context_store, llm_provider, orchestrator

router = APIRouter(prefix="/api/assistant")

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB cap


class ConverseIn(BaseModel):
    session_id: Optional[str] = Field(None, max_length=80)
    transcript: str = Field(..., max_length=2000)
    ui_lang: str = Field("en", max_length=5)
    current_route: str = Field("/", max_length=80)
    current_form_state: dict[str, Any] = Field(default_factory=dict)
    current_results: dict[str, Any] = Field(default_factory=dict)


@router.get("/capabilities")
def capabilities():
    """Return active NLU/LLM/STT/TTS capabilities without exposing any API secrets."""
    st = llm_provider.provider_status()
    st["tts_providers"] = ["browser_speech_synthesis", "backend_gtts_fallback"]
    st["stt_providers"] = ["browser_web_speech_api"] + (["backend_whisper_api"] if st["external_stt_configured"] else [])
    return st


@router.post("/converse")
def converse(body: ConverseIn):
    return orchestrator.converse(
        session_id=body.session_id,
        transcript=body.transcript,
        ui_lang=body.ui_lang,
        current_route=body.current_route,
        current_form_state=body.current_form_state,
        current_results=body.current_results,
    )


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    lang: str = Form("en"),
):
    """Configurable external STT fallback (OpenAI-compatible Whisper API via env vars)."""
    key = os.getenv("ASSISTANT_STT_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not key:
        raise HTTPException(
            503,
            "External server STT provider is not configured (set OPENAI_API_KEY or ASSISTANT_STT_API_KEY on backend). Use browser microphone or text input.",
        )
    audio_bytes = await file.read()
    if not audio_bytes or len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(400, "Invalid or oversized audio payload (max 10 MB).")

    url = os.getenv("ASSISTANT_STT_URL", "https://api.openai.com/v1/audio/transcriptions")
    model = os.getenv("ASSISTANT_STT_MODEL", "whisper-1")
    files = {"file": (file.filename or "speech.webm", audio_bytes, file.content_type or "audio/webm")}
    data = {"model": model, "language": lang if lang in ("en", "te", "hi") else "en"}
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(url, headers={"Authorization": f"Bearer {key}"}, files=files, data=data)
        if r.status_code == 429:
            raise HTTPException(429, "Speech transcription API quota exceeded.")
        r.raise_for_status()
        out = r.json()
        return {"text": out.get("text", ""), "provider": "external_whisper_api", "lang": lang}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, f"External speech transcription failed ({exc.__class__.__name__}).")


@router.delete("/session/{session_id}")
def clear_session(session_id: str):
    return {"cleared": context_store.clear_session(session_id)}
