"""Pan-India Government Agricultural Schemes & Policy Engine (Section 9).

Loads verified Central + State schemes from app/data/schemes_india.json, resolves canonical
Indian State/UT and District, and filters by state, crop, season, landholding category, and
irrigation/farming category. Includes English/Hindi/Telugu labels, eligibility criteria,
required documents, official links, and last-verified dates.
"""
from __future__ import annotations

import json
from functools import lru_cache

from app.config import DATA_DIR
from app.i18n import norm
from app.services import geo_service

FOOD_OIL = {
    "Rice", "Paddy", "Wheat", "Maize", "Jowar", "Bajra", "Ragi", "Barley",
    "Arhar/Tur", "Gram", "Moong (Green Gram)", "Moong(Green Gram)", "Urad", "Masoor",
    "Horse-gram", "Cowpea(Lobia)", "Groundnut", "Soyabean", "Sunflower", "Sesamum",
    "Castor seed", "Rapeseed & Mustard", "Rapeseed &Mustard", "Safflower", "Niger seed",
    "Linseed", "Small millets",
}
MSP_CROPS = FOOD_OIL | {"Kapas", "Cotton", "Cotton(lint)", "Jute", "Jute & mesta", "Sugarcane", "Copra"}
IRRIGATION_CROPS = {
    "Sugarcane", "Banana", "Mango", "Papaya", "Grapes", "Tomato", "Onion", "Potato",
    "Brinjal", "Bhindi", "Cabbage", "Cauliflower", "Dry chillies", "Turmeric", "Ginger",
    "Garlic", "Kapas", "Cotton", "Groundnut", "Maize",
}

NOTE = {
    "en": "Amounts, subsidies, and cut-off dates change periodically. Confirm current eligibility with your local Agriculture Officer, KVK, or the official portal link before applying.",
    "hi": "राशि, सब्सिडी और अंतिम तिथियाँ समय-समय पर बदलती हैं। आवेदन से पहले अपने कृषि अधिकारी, KVK या आधिकारिक पोर्टल से पुष्टि करें।",
    "te": "సబ్సిడీ మొత్తాలు మరియు గడువు తేదీలు మారుతుంటాయి. దరఖాస్తు చేసే ముందు మీ వ్యవసాయ అధికారి, KVK లేదా అధికారిక వెబ్‌సైట్‌తో నిర్ధారించుకోండి.",
}

REL = {
    "pmfby": {
        "en": "For {crop}, the standard farmer premium cap is about {rate}.",
        "hi": "{crop} के लिए मानक किसान प्रीमियम सीमा लगभग {rate} है।",
        "te": "{crop} కోసం రైతు ప్రీమియం పరిమితి సుమారు {rate}.",
    },
    "msp": {
        "en": "Official government MSP benchmark is notified annually for {crop}.",
        "hi": "{crop} के लिए सरकार द्वारा वार्षिक MSP घोषित किया जाता है।",
        "te": "{crop} కోసం ప్రభుత్వం వార్షిక MSP ప్రకటిస్తుంది.",
    },
    "pmksy_pdmc": {
        "en": "Especially beneficial for {crop} water-use efficiency and yield.",
        "hi": "{crop} के लिए जल बचत व उपज बढ़ाने हेतु विशेष रूप से उपयोगी।",
        "te": "{crop} పంటకు నీటి పొదుపు మరియు దిగుబడికి చాలా ఉపయోగకరం.",
    },
    "micro_irrigation": {
        "en": "Especially beneficial for {crop} water-use efficiency and yield.",
        "hi": "{crop} के लिए जल बचत व उपज बढ़ाने हेतु विशेष रूप से उपयोगी।",
        "te": "{crop} పంటకు నీటి పొదుపు మరియు దిగుబడికి చాలా ఉపయోగకరం.",
    },
}


@lru_cache(maxsize=1)
def _schemes_data() -> dict:
    p = DATA_DIR / "schemes_india.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"_metadata": {}, "schemes": []}


def pmfby_rate(crop: str | None, season: str | None) -> str | None:
    if not crop:
        return None
    if crop in FOOD_OIL:
        s = (season or "").strip().lower()
        return "1.5%" if s == "rabi" else "2%" if s == "kharif" else "1.5% - 2%"
    return "5%"


def for_farmer(
    state: str | None = None,
    crop: str | None = None,
    season: str | None = None,
    lang: str = "en",
    *,
    district: str | None = None,
    landholding_category: str | None = None,
    irrigation_category: str | None = None,
) -> dict:
    lg = norm(lang)
    loc = geo_service.resolve_location(state, district)
    c_state = loc["state"] if loc.get("matched") else state
    c_dist = loc["district"] if loc.get("district_matched") else district

    data = _schemes_data()
    land_l = (landholding_category or "").strip().lower()
    irrig_l = (irrigation_category or "").strip().lower()
    out = []

    for s in data.get("schemes", []):
        scope = s.get("scope")
        if scope and (not c_state or c_state not in scope):
            continue
        land_cats = [c.lower() for c in s.get("landholding_categories", [])]
        irrig_cats = [c.lower() for c in s.get("irrigation_categories", [])]
        if land_l and land_cats and land_l not in land_cats:
            continue
        if irrig_l and irrig_cats and irrig_l not in irrig_cats:
            continue

        rel = None
        sid = s["id"]
        if sid == "pmfby" and crop:
            rel = REL["pmfby"][lg].format(crop=crop, rate=pmfby_rate(crop, season))
        elif sid == "msp" and crop in MSP_CROPS:
            rel = REL["msp"][lg].format(crop=crop)
        elif sid in ("pmksy_pdmc", "micro_irrigation") and crop in IRRIGATION_CROPS:
            rel = REL["pmksy_pdmc"][lg].format(crop=crop)

        name_obj = s.get("name", {})
        short_obj = s.get("short", {})
        ben_obj = s.get("benefits") or s.get("benefit") or {}
        how_obj = s.get("how", {})

        out.append({
            "id": sid,
            "kind": s.get("kind"),
            "name": name_obj.get(lg) or name_obj.get("en"),
            "short": short_obj.get(lg) or short_obj.get("en"),
            "description": s.get("description"),
            "benefit": ben_obj.get(lg) or ben_obj.get("en"),
            "eligibility": s.get("eligibility"),
            "eligibility_status": "Potentially Eligible — Confirm District/Bank/Portal Norms",
            "required_documents": s.get("required_documents", []),
            "how": how_obj.get(lg) or how_obj.get("en"),
            "link": s.get("link"),
            "last_verified_date": s.get("last_verified_date") or data.get("_metadata", {}).get("last_verified_date"),
            "relevance": rel,
            "state_scheme": bool(scope),
            "scope_states": scope,
            "landholding_categories": s.get("landholding_categories", []),
            "irrigation_categories": s.get("irrigation_categories", []),
        })

    out.sort(key=lambda x: (x["relevance"] is None, not x["state_scheme"], x["kind"] or ""))
    return {
        "schemes": out,
        "count": len(out),
        "filters_applied": {
            "state": c_state,
            "district": c_dist,
            "crop": crop,
            "season": season,
            "landholding_category": landholding_category,
            "irrigation_category": irrigation_category,
        },
        "last_verified_date": data.get("_metadata", {}).get("last_verified_date"),
        "note": NOTE[lg],
    }


def find(text: str, state: str | None, lang: str = "en") -> dict | None:
    """Find one scheme mentioned in a message (used by the chat bot)."""
    low = text.lower()
    lg = norm(lang)
    loc = geo_service.resolve_location(state, None)
    c_state = loc["state"] if loc.get("matched") else state
    data = _schemes_data()
    for s in data.get("schemes", []):
        scope = s.get("scope")
        if scope and c_state and c_state not in scope:
            continue
        aliases = [s["id"], (s.get("name") or {}).get("en", "").lower(), *(s.get("alias") or [])]
        if any(a and str(a).lower() in low for a in aliases):
            ben_obj = s.get("benefits") or s.get("benefit") or {}
            return {
                "name": (s.get("name") or {}).get(lg) or (s.get("name") or {}).get("en"),
                "benefit": ben_obj.get(lg) or ben_obj.get("en"),
                "how": (s.get("how") or {}).get(lg) or (s.get("how") or {}).get("en"),
                "link": s.get("link"),
            }
    return None
