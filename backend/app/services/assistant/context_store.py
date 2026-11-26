"""Session-scoped conversation memory for GeoYield AI Assistant.

Maintains slots, turn history, last tool outputs, pending destructive-action
confirmations, and follow-up question state in memory with automatic TTL expiry.
"""
from __future__ import annotations

import threading
import time
import uuid
from copy import deepcopy
from typing import Any

SESSION_TTL_SECONDS = 2 * 3600  # 2 hours inactivity expiry
MAX_HISTORY_TURNS = 20

_LOCK = threading.Lock()
_SESSIONS: dict[str, dict[str, Any]] = {}


def _blank_session(session_id: str) -> dict[str, Any]:
    now = time.time()
    return {
        "session_id": session_id,
        "created_at": now,
        "updated_at": now,
        "lang": "en",
        "slots": {},
        "history": [],
        "last_route": "/",
        "last_reply": "",
        "last_speech_summary": "",
        "last_detailed_explanation": "",
        "last_intent": None,
        "last_results": {
            "crop_recommendation": None,
            "yield_prediction": None,
            "fertilizer": None,
            "profit": None,
            "schemes": None,
            "climate": None,
        },
        "pending_followup": None,
        "pending_confirmation": None,
    }


def _prune_expired(now: float) -> None:
    stale = [sid for sid, s in _SESSIONS.items() if (now - s["updated_at"]) > SESSION_TTL_SECONDS]
    for sid in stale:
        _SESSIONS.pop(sid, None)


def get_or_create(session_id: str | None) -> dict[str, Any]:
    sid = (session_id or "").strip() or str(uuid.uuid4())
    now = time.time()
    with _LOCK:
        _prune_expired(now)
        sess = _SESSIONS.get(sid)
        if not sess:
            sess = _blank_session(sid)
            _SESSIONS[sid] = sess
        sess["updated_at"] = now
        return deepcopy(sess)


def save_session(session: dict[str, Any]) -> None:
    sid = session["session_id"]
    now = time.time()
    with _LOCK:
        sess = deepcopy(session)
        sess["updated_at"] = now
        if len(sess.get("history", [])) > MAX_HISTORY_TURNS * 2:
            sess["history"] = sess["history"][-(MAX_HISTORY_TURNS * 2) :]
        _SESSIONS[sid] = sess


def clear_session(session_id: str) -> bool:
    with _LOCK:
        return _SESSIONS.pop(session_id, None) is not None


def update_slots(session: dict[str, Any], new_entities: dict[str, Any], *, is_correction: bool = False) -> tuple[dict[str, Any], list[str]]:
    """Merge extracted farm/soil/weather entities into session slots cleanly.

    Handles hierarchical location cascading:
    - Changing `state` clears dependent `district`, `subdistrict`, `village` unless newly supplied in same turn.
    - Changing `district` clears dependent `subdistrict`, `village` unless newly supplied in same turn.
    """
    slots = dict(session.get("slots") or {})
    changed: list[str] = []

    if "state" in new_entities and new_entities["state"] and new_entities["state"] != slots.get("state"):
        slots["state"] = new_entities["state"]
        changed.append("state")
        if "district" not in new_entities:
            slots.pop("district", None)
        if "subdistrict" not in new_entities:
            slots.pop("subdistrict", None)
        if "village" not in new_entities:
            slots.pop("village", None)

    if "district" in new_entities and new_entities["district"] and new_entities["district"] != slots.get("district"):
        slots["district"] = new_entities["district"]
        changed.append("district")
        if "subdistrict" not in new_entities:
            slots.pop("subdistrict", None)
        if "village" not in new_entities:
            slots.pop("village", None)

    for k, val in new_entities.items():
        if k in ("state", "district"):
            continue
        if val is None or val == "":
            continue
        if k == "dont_know_soil" and val is True:
            # Clear numeric SHC values only if explicitly switching to "don't know soil"
            for num_k in ("N", "P", "K"):
                slots.pop(num_k, None)
            slots["has_soil_health_card"] = False
            slots["dont_know_soil"] = True
            changed.append("dont_know_soil")
            continue
        if slots.get(k) != val or is_correction:
            slots[k] = val
            changed.append(k)

    session["slots"] = slots
    return slots, changed
