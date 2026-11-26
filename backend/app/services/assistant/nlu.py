"""Universal Multilingual Natural-Language Understanding (English, Telugu, Hindi, Code-Mixed).

Handles:
- Language detection (script + code-mixed markers + explicit language switch)
- Spoken number & agricultural unit normalization (acres/hectares, quintals/kg, °C, %, mm)
- Pan-India location extraction grounded in `geo_service` (36 States/UTs, 779 districts, subdistricts)
- Farm, soil, qualitative NPK, SHC numeric NPK, weather, crop, and fertilizer entity extraction
- Multi-intent classification, conversational references, corrections, and confirmations
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from app.services import agronomic_rules, bot_service, fertilizer_service, geo_service

NATIVE_DIGITS = str.maketrans("౦౧౨౩౪౫౬౭౮౯०१२३४५६७८९", "01234567890123456789")

NUMBER_WORDS = {
    # English
    "half an": "0.5", "half a": "0.5", "half": "0.5", "quarter": "0.25", "one and a half": "1.5", "two and a half": "2.5",
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "fifteen": "15", "twenty": "20", "thirty": "30",
    "forty": "40", "fifty": "50", "hundred": "100",
    # Telugu + Tenglish
    "ఒకటి": "1", "ఒక": "1", "రెండు": "2", "మూడు": "3", "నాలుగు": "4", "ఐదు": "5",
    "ఆరు": "6", "ఏడు": "7", "ఎనిమిది": "8", "తొమ్మిది": "9", "పది": "10", "అర": "0.5",
    "oka": "1", "okati": "1", "rendu": "2", "moodu": "3", "nalugu": "4", "aidu": "5",
    # Hindi + Hinglish
    "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
    "छह": "6", "सात": "7", "आठ": "8", "नौ": "9", "दस": "10", "आधा": "0.5", "डेढ़": "1.5", "ढाई": "2.5",
    "ek": "1", "teen": "3", "char": "4", "paanch": "5", "aadha": "0.5",
}

STATE_ALIASES = {
    "తెలంగాణ": "Telangana", "तेलंगाना": "Telangana", "telangana": "Telangana",
    "ఆంధ్రప్రదేశ్": "Andhra Pradesh", "ఆంధ్ర": "Andhra Pradesh", "आंध्र प्रदेश": "Andhra Pradesh", "andhra": "Andhra Pradesh",
    "మహారాష్ట్ర": "Maharashtra", "महाराष्ट्र": "Maharashtra", "maharashtra": "Maharashtra",
    "కర్ణాటక": "Karnataka", "कर्नाटक": "Karnataka", "karnataka": "Karnataka",
    "తమిళనాడు": "Tamil Nadu", "तमिलनाडु": "Tamil Nadu", "tamil nadu": "Tamil Nadu",
    "పంజాబ్": "Punjab", "पंजाब": "Punjab", "punjab": "Punjab",
    "హర్యానా": "Haryana", "हरियाणा": "Haryana", "haryana": "Haryana",
    "రాజస్థాన్": "Rajasthan", "राजस्थान": "Rajasthan", "rajasthan": "Rajasthan",
    "ఉత్తరప్రదేశ్": "Uttar Pradesh", "उत्तर प्रदेश": "Uttar Pradesh",
    "మధ్యప్రదేశ్": "Madhya Pradesh", "मध्य प्रदेश": "Madhya Pradesh",
    "బీహార్": "Bihar", "बिहार": "Bihar", "ఝార్ఖండ్": "Jharkhand", "झारखंड": "Jharkhand",
    "ఒడిశా": "Odisha", "ओडिशा": "Odisha", "గుజరాత్": "Gujarat", "गुजरात": "Gujarat",
    "కేరళ": "Kerala", "केरल": "Kerala", "అస్సాం": "Assam", "असम": "Assam",
    "పశ్చిమ బెంగాల్": "West Bengal", "पश्चिम बंगाल": "West Bengal",
}

NATIVE_DISTRICTS = {
    # Telugu script districts (including inflected suffixes like లో / కు / ను)
    "కరీంనగర్": ("Telangana", "Karimnagar"),
    "నల్లగొండ": ("Telangana", "Nalgonda"),
    "నల్గొండ": ("Telangana", "Nalgonda"),
    "నిజామాబాద్": ("Telangana", "Nizamabad"),
    "హైదరాబాద్": ("Telangana", "Hyderabad"),
    "వరంగల్": ("Telangana", "Warangal"),
    "ఖమ్మం": ("Telangana", "Khammam"),
    "ఆదిలాబాద్": ("Telangana", "Adilabad"),
    "మెదక్": ("Telangana", "Medak"),
    "మహబూబ్ నగర్": ("Telangana", "Mahabubnagar"),
    "మహబూబ్నగర్": ("Telangana", "Mahabubnagar"),
    "రంగారెడ్డి": ("Telangana", "Rangareddy"),
    "సూర్యాపేట": ("Telangana", "Suryapet"),
    "సిద్దిపేట": ("Telangana", "Siddipet"),
    "చిత్తూరు": ("Andhra Pradesh", "Chittoor"),
    "గుంటూరు": ("Andhra Pradesh", "Guntur"),
    "కృష్ణా": ("Andhra Pradesh", "Krishna"),
    "విశాఖపట్నం": ("Andhra Pradesh", "Visakhapatnam"),
    "అనంతపురం": ("Andhra Pradesh", "Anantapur"),
    "కర్నూలు": ("Andhra Pradesh", "Kurnool"),
    # Hindi script districts
    "करीमनगर": ("Telangana", "Karimnagar"),
    "नलगोंडा": ("Telangana", "Nalgonda"),
    "निजामाबाद": ("Telangana", "Nizamabad"),
    "निज़ामाबाद": ("Telangana", "Nizamabad"),
    "हैदराबाद": ("Telangana", "Hyderabad"),
    "वारंगल": ("Telangana", "Warangal"),
    "खम्मम": ("Telangana", "Khammam"),
    "लुधियाना": ("Punjab", "Ludhiana"),
    "पुणे": ("Maharashtra", "Pune"),
    "नागपुर": ("Maharashtra", "Nagpur"),
    "जयपुर": ("Rajasthan", "Jaipur"),
    "पटना": ("Bihar", "Patna"),
    "भोपाल": ("Madhya Pradesh", "Bhopal"),
    "लखनऊ": ("Uttar Pradesh", "Lucknow"),
}

SOIL_PATTERNS = [
    ("Black soil (Regur)", ["black soil", "black cotton", "regur", "vertisol", "నల్లరేగడి", "నల్ల నేల", "నల్ల భూమి", "nallaregadi", "काली मिट्टी", "काली जमीन", "रेगुर", "kali mitti"]),
    ("Red soil", ["red soil", "red sandy", "ఎర్ర నేల", "ఎర్ర భూమి", "ఎర్రరేగడి", "erra nela", "लाल मिट्टी", "lal mitti"]),
    ("Alluvial soil", ["alluvial", "ఒండ్రు నేల", "ఒండ్రు మట్టి", "जलोढ़", "दोमट जलोढ़"]),
    ("Sandy soil", ["sandy", "ఇసుక నేల", "ఇసుక", "बलुई", "रेतीली"]),
    ("Loamy soil", ["loamy", "loam", "గరప నేల", "दोमट"]),
    ("Clay soil", ["clay", "బంకమట్టి", "చౌడు", "चिकनी मिट्टी"]),
    ("Laterite soil", ["laterite", "లెటరైట్", "లాటరైట్", "लैटेराइट"]),
]

SEASON_PATTERNS = [
    ("Kharif", ["kharif", "monsoon", "వానాకాలం", "ఖరీఫ్", "వర్షాకాలం", "खरीफ", "खरीफ़"]),
    ("Rabi", ["rabi", "winter", "యాసంగి", "రబీ", "रबी"]),
    ("Summer", ["summer", "zaid", "వేసవి", "ఎండాకాలం", "जायद", "गर्मी"]),
    ("Whole Year", ["whole year", "perennial", "సంవత్సరం పొడవునా", "पूरे साल"]),
]

BAND_LOW = ["low", "less", "deficient", "poor", "scarce", "little", "తక్కువ", "లోపం", "takkuva", "thakkuva", "कम", "नीचा", "kam"]
BAND_MED = ["medium", "moderate", "average", "normal", "మధ్యస్థం", "మధ్యస్థ", "సాధారణ", "madhyastham", "मध्यम", "सामान्य", "औसत"]
BAND_HIGH = ["high", "rich", "plenty", "abundant", "excess", "good", "ఎక్కువ", "అధికం", "ekkuva", "ज्यादा", "ज़्यादा", "अधिक", "उच्च", "jyada"]

NAV_RULES = [
    ("/crop-recommendation", ["crop recommendation", "recommend crop", "crop advisor", "పంట సిఫార్సు", "फसल सुझाव"]),
    ("/yield-prediction", ["yield prediction", "predict yield", "crop yield", "దిగుబడి అంచనా", "దిగుబడి", "उपज अनुमान", "उपज"]),
    ("/crop-health", ["crop health", "disease", "leaf photo", "symptom", "పంట ఆరోగ్యం", "తెగులు", "వ్యాధి", "रोग", "बीमारी", "स्वास्थ्य"]),
    ("/fertilizer", ["fertilizer", "fertiliser", "nutrient schedule", "ఎరువు", "ఎరువులు", "उर्वरक", "खाद"]),
    ("/profit", ["profit", "economics", "income", "benefit", "లాభం", "ఆదాయం", "మునాఫా", "मुनाफा", "लाभ", "आय"]),
    ("/schemes", ["scheme", "subsidy", "policy", "pm-kisan", "pmfby", "rythu", "పథకం", "పథకాలు", "సబ్సిడీ", "योजना", "सब्सिडी"]),
    ("/data-coverage", ["data coverage", "coverage", "dataset report", "డేటా కవరేజ్", "डेटा कवरेज"]),
    ("/history", ["history", "previous recommendations", "past records", "earlier recommendation", "చరిత్ర", "గత సిఫార్సులు", "इतिहास", "पिछली सिफारिश"]),
    ("/dashboard", ["dashboard", "డాష్‌బోర్డ్", "डैशबोर्ड"]),
    ("/about", ["about", "methodology", "గురించి", "बारे में"]),
    ("/", ["overview", "home", "landing", "హోమ్", "होम"]),
]

TENGLISH_MARKERS = {"lo", "undi", "naaku", "cheyyandi", "panta", "pandinchali", "kavali", "bhoomi", "neeru", "thakkuva", "takkuva", "ekkuva", "eruvu", "entha", "ela"}
HINGLISH_MARKERS = {"mere", "paas", "mitti", "fasal", "bataiye", "chahiye", "paani", "munafa", "yojana", "upaj", "khad", "ugani", "kitna", "kaun", "kaisi"}


@lru_cache(maxsize=1)
def _district_lookup() -> tuple[dict[str, tuple[str, str]], list[tuple[str, str, str]]]:
    """Build fast district index from GeoYield's authoritative Pan-India geography."""
    exact: dict[str, tuple[str, str]] = {}
    multi: list[tuple[str, str, str]] = []
    for st_obj in geo_service.list_states():
        st = st_obj["name"]
        res = geo_service.list_districts(st)
        for d in res.get("districts", []):
            dn = d["name"]
            low = dn.lower()
            exact.setdefault(low, (st, dn))
            multi.append((low, st, dn))
            for al in d.get("aliases", []):
                al_l = al.lower()
                exact.setdefault(al_l, (st, dn))
                multi.append((al_l, st, dn))
    # Sort longest-first so multi-word districts match before shorter substrings
    multi.sort(key=lambda x: len(x[0]), reverse=True)
    return exact, multi


def normalize_text(text: str) -> str:
    s = (text or "").translate(NATIVE_DIGITS)
    s = s.replace("\u200c", "").replace("\u200d", "")
    # Replace spoken number words with digits cleanly
    for word, dig in sorted(NUMBER_WORDS.items(), key=lambda x: -len(x[0])):
        if re.match(r"^[a-z ]+$", word):
            s = re.sub(rf"\b{re.escape(word)}\b", dig, s, flags=re.IGNORECASE)
        else:
            # Handle Telugu/Hindi words even with inflection suffixes like "రెండు" or "दो"
            s = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", dig, s)
    s = re.sub(r"\s*(point|दशमलव|पॉइंट|పాయింట్)\s*", ".", s, flags=re.IGNORECASE)
    return s


def detect_language(text: str, ui_lang: str = "en") -> str:
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    if len(tokens & TENGLISH_MARKERS) >= 2:
        return "te"
    if len(tokens & HINGLISH_MARKERS) >= 2:
        return "hi"
    return ui_lang if ui_lang in ("en", "te", "hi") else "en"


def _extract_location(raw: str, norm_low: str, known_slots: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    # 1. Explicit State match (longest first)
    for st_obj in sorted(geo_service.list_states(), key=lambda x: -len(x["name"])):
        st_name = st_obj["name"]
        if re.search(rf"\b{re.escape(st_name.lower())}\b", norm_low):
            out["state"] = st_name
            break
    if "state" not in out:
        for al, st_name in STATE_ALIASES.items():
            if al in norm_low:
                out["state"] = st_name
                break

    # 2. Native script district match (handles Telugu/Hindi suffixes like కరీంనగర్లో)
    for nat, (st_name, di_name) in NATIVE_DISTRICTS.items():
        if nat in raw:
            out.setdefault("state", st_name)
            out["district"] = di_name
            break

    # 3. English / Latin Pan-India district match
    if "district" not in out:
        _, multi = _district_lookup()
        search_state = out.get("state") or known_slots.get("state")
        if search_state:
            st_res = geo_service.list_districts(search_state)
            st_dists = sorted(st_res.get("districts", []), key=lambda x: -len(x["name"]))
            for d in st_dists:
                candidates = [d["name"], *(d.get("aliases") or [])]
                if any(re.search(rf"\b{re.escape(c.lower())}\b", norm_low) for c in candidates if len(c) >= 3):
                    out["state"] = search_state
                    out["district"] = d["name"]
                    break
        if "district" not in out:
            for d_low, st_name, di_name in multi:
                if len(d_low) >= 4 and re.search(rf"\b{re.escape(d_low)}\b", norm_low):
                    # Avoid matching common words like "north", "south", "east", "west"
                    if d_low in {"north", "south", "east", "west", "central", "new"}:
                        continue
                    out.setdefault("state", st_name)
                    out["district"] = di_name
                    break

    # 4. Subdistrict / Mandal if State + District are available
    st_use = out.get("state") or known_slots.get("state")
    di_use = out.get("district") or known_slots.get("district")
    if st_use and di_use:
        sub_res = geo_service.list_subdistricts(st_use, di_use)
        for sd in sorted(sub_res.get("subdistricts", []), key=lambda x: -len(x)):
            if sd and len(sd) >= 4 and sd != di_use and re.search(rf"\b{re.escape(sd.lower())}\b", norm_low):
                out["subdistrict"] = sd
                break

    # 5. GPS Coordinates
    m_lat = re.search(r"(?:lat(?:itude)?)\s*[:=]?\s*(\d{1,2}(?:\.\d+)?)", norm_low)
    m_lng = re.search(r"(?:lon(?:gitude)?|lng)\s*[:=]?\s*(\d{2,3}(?:\.\d+)?)", norm_low)
    if m_lat:
        out["latitude"] = float(m_lat.group(1))
    if m_lng:
        out["longitude"] = float(m_lng.group(1))
    return out


def _extract_crops(raw: str, norm_low: str) -> list[str]:
    """Extract all crop mentions in canonical KB/yield keys without duplicating aliases."""
    found: list[str] = []
    seen_lower: set[str] = set()

    # Check KB crops + DES names + bot_service Telugu/Hindi aliases
    candidates: list[tuple[str, str]] = []
    for code, info in agronomic_rules.all_crops().items():
        candidates.append((code.lower(), code))
        candidates.append((info.get("display_name", code).lower(), code))
        for dn in info.get("des_names", []):
            candidates.append((dn.lower(), code))

    BOT_TO_KB = {
        "Rice": "rice", "Maize": "maize", "Jowar": "jowar", "Bajra": "bajra", "Ragi": "ragi",
        "Wheat": "wheat", "Arhar/Tur": "pigeonpeas", "Gram": "chickpea",
        "Moong(Green Gram)": "mungbean", "Urad": "blackgram", "Groundnut": "groundnut",
        "Soyabean": "soyabean", "Dry chillies": "dry_chillies", "Turmeric": "turmeric",
        "Onion": "onion", "Potato": "potato", "Tomato": "tomato", "Banana": "banana",
        "Mango": "mango", "Sugarcane": "sugarcane", "Rapeseed &Mustard": "mustard", "Masoor": "lentil",
    }
    for bot_crop, (_en, te, hi, extra) in bot_service.CROPS.items():
        kb_code = BOT_TO_KB.get(bot_crop, bot_crop.lower())
        for al in [te, hi, _en, *extra]:
            candidates.append((al.lower(), kb_code))

    candidates.sort(key=lambda x: -len(x[0]))
    for alias, canon in candidates:
        if not alias or len(alias) < 3:
            continue
        matched = (
            bool(re.search(rf"\b{re.escape(alias)}\b", norm_low))
            if re.match(r"^[a-z0-9 &()/-]+$", alias)
            else (alias in raw)
        )
        if matched and canon not in seen_lower:
            seen_lower.add(canon)
            found.append(canon)
    return found


def _extract_band_near(text: str, aliases: list[str]) -> str | None:
    """Detect the closest low/medium/high qualitative band near a nutrient or water phrase."""
    for alias in aliases:
        pre = r"\b" if re.match(r"^[a-z ]+$", alias) else ""
        # Match right-side clause first (e.g. "phosphorus is medium"), stopping at comma/conjunction boundaries
        m1 = re.search(rf"{pre}{re.escape(alias)}(?:\s+(?:is|level|levels?|are))?([^.,;\n]{{0,24}})", text, flags=re.IGNORECASE)
        m2 = re.search(rf"([^.,;\n]{{0,20}}){pre}{re.escape(alias)}", text, flags=re.IGNORECASE)
        for seg_raw in (m1.group(1) if m1 else None, m2.group(1) if m2 else None):
            if not seg_raw:
                continue
            seg = seg_raw.lower()
            hits: list[tuple[int, str]] = []
            for label, words in (("low", BAND_LOW), ("medium", BAND_MED), ("high", BAND_HIGH)):
                for w in words:
                    idx = seg.find(w)
                    if idx != -1:
                        hits.append((idx, label))
            if hits:
                hits.sort(key=lambda x: x[0])
                return hits[0][1]
    return None


def _extract_numeric_and_units(norm_text: str) -> dict[str, Any]:
    low = norm_text.lower()
    out: dict[str, Any] = {}

    # Area (acres vs hectares)
    m_ha = re.search(r"(\d+(?:\.\d+)?)\s*(?:hectares?|hectare|ha|హెక్టార్లు|హెక్టార్|हेक्टेयर)\b", low)
    m_ac = re.search(r"(\d+(?:\.\d+)?)\s*(?:acres?|acre|ఎకరాలు|ఎకరాల|ఎకరం|एकड़)", low)
    if m_ha:
        out["area"] = float(m_ha.group(1))
        out["area_unit"] = "hectare"
    elif m_ac:
        out["area"] = float(m_ac.group(1))
        out["area_unit"] = "acre"

    # Weight (quintals -> kg conversion recorded transparently)
    m_q = re.search(r"(\d+(?:\.\d+)?)\s*(?:quintals?|quintal|క్వింటాళ్లు|క్వింటాల్|क्विंटल)", low)
    if m_q:
        q = float(m_q.group(1))
        out["weight_quintals"] = q
        out["weight_kg"] = round(q * 100.0, 2)

    # Price Rs / quintal
    m_pr = re.search(r"(?:price|rate|rs|rupees|₹|ధర|भाव|कीमत)\s*(?:is|of|at|:|=)?\s*(\d{3,6}(?:\.\d+)?)", low)
    if m_pr:
        out["price"] = float(m_pr.group(1))

    # Numeric N, P, K, pH, EC, OC
    num_fields = {
        "N": ["nitrogen", "nitrates", "నైట్రోజన్", "నత్రజని", "नाइट्रोजन", "नत्रजन"],
        "P": ["phosphorus", "phosphorous", "భాస్వరం", "ఫాస్ఫరస్", "फास्फोरस", "फॉस्फोरस"],
        "K": ["potassium", "potash", "పొటాషియం", "पोटैशियम", "पोटाश"],
        "ph": ["ph", "p h", "పీహెచ్", "పిహెచ్", "पीएच"],
        "ec": ["ec", "salinity", "conductivity"],
        "organic_carbon": ["organic carbon", "oc"],
    }
    for fk, aliases in num_fields.items():
        for al in aliases:
            pre = r"\b" if re.match(r"^[a-z ]+$", al) else ""
            m = re.search(rf"{pre}{re.escape(al)}(?![a-z])\s*(?:is|at|level|value|=|:)?\s*(\d+(?:\.\d+)?)", low)
            if m:
                out[fk] = float(m.group(1))
                break

    # Temperature, Humidity, Recent vs Seasonal Rainfall
    m_temp = re.search(r"(?:temperature|temp|ఉష్ణోగ్రత|तापमान)\s*(?:is|of|=|:)?\s*(-?\d+(?:\.\d+)?)|(-?\d+(?:\.\d+)?)\s*(?:°c|degrees?\s*celsius|celsius)", low)
    if m_temp:
        out["temperature"] = float(m_temp.group(1) or m_temp.group(2))

    m_hum = re.search(r"(?:humidity|నమీ|आर्द्रता|తేమ)\s*(?:is|of|=|:)?\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:%|percent)\s*humidity", low)
    if m_hum:
        out["humidity"] = float(m_hum.group(1) or m_hum.group(2))

    m_srain = re.search(r"(?:seasonal\s*(?:normal\s*)?rainfall|season\s*rain)\s*(?:is|of|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:mm|millimet(?:er|re)s?)?", low)
    if m_srain:
        out["seasonal_rainfall_mm"] = float(m_srain.group(1))
    else:
        m_rain = re.search(r"(?:rainfall|rain|వర్షపాతం|వర్షం|बारिश|वर्षा)\s*(?:is|of|=|:)?\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:mm|millimet(?:er|re)s?)\s*(?:of\s*)?(?:rain|rainfall)", low)
        if m_rain:
            out["rainfall"] = float(m_rain.group(1) or m_rain.group(2))

    return out


def parse_utterance(
    transcript: str,
    *,
    ui_lang: str = "en",
    current_route: str = "/",
    known_slots: dict[str, Any] | None = None,
    pending_followup: str | None = None,
    has_pending_confirmation: bool = False,
) -> dict[str, Any]:
    """Extract language, multi-intents, entities, references, and correction flags from natural speech."""
    known = known_slots or {}
    raw = (transcript or "").strip()
    norm_text = normalize_text(raw)
    low = norm_text.lower()
    detected_lang = detect_language(raw, ui_lang)

    entities: dict[str, Any] = {}

    # Location, crops, numbers & units
    entities.update(_extract_location(raw, low, known))
    entities.update(_extract_numeric_and_units(norm_text))

    crops = _extract_crops(raw, low)
    if crops:
        if any(w in low for w in ["previous crop", "last crop", "earlier crop", "harvested", "ముందు పంట", "पिछली फसल"]):
            entities["last_crop"] = crops[0]
        else:
            entities["crops"] = crops
            entities["crop"] = crops[0]

    # Soil type
    for soil_canon, pats in SOIL_PATTERNS:
        if any(p in low or p in raw for p in pats):
            entities["soil_type"] = soil_canon
            break

    # Season
    for sea_canon, pats in SEASON_PATTERNS:
        if any(p in low or p in raw for p in pats):
            entities["season"] = sea_canon
            break

    # Qualitative NPK bands (when numeric not given)
    if "N" not in entities:
        nb = _extract_band_near(norm_text, ["nitrogen", "నైట్రోజన్", "నత్రజని", "नाइट्रोजन", "नत्रजन"])
        if nb:
            entities["n_level"] = nb
    if "P" not in entities:
        pb = _extract_band_near(norm_text, ["phosphorus", "phosphorous", "భాస్వరం", "ఫాస్ఫరస్", "फास्फोरस", "फॉस्फोरस"])
        if pb:
            entities["p_level"] = pb
    if "K" not in entities:
        kb = _extract_band_near(norm_text, ["potassium", "potash", "పొటాషియం", "पोटैशियम", "पोटाश"])
        if kb:
            entities["k_level"] = kb

    # Don't know soil values
    if any(p in low or p in raw for p in ["do not know my soil", "don't know my soil", "dont know my soil", "no soil test", "without soil", "నేల విలువలు తెలియవు", "मिट्टी की जांच नहीं"]):
        entities["dont_know_soil"] = True

    # Water availability & irrigation
    water_phrases_low = [
        "less water", "little water", "low water", "less irrigation", "scarce water", "drought",
        "తక్కువ నీరు", "తక్కువ నీటితో", "నీరు తక్కువ", "कम पानी", "पानी कम",
    ]
    water_phrases_high = ["plenty of water", "abundant water", "high water", "నీరు ఎక్కువ", "पानी ज्यादा"]
    if any(p in low or p in raw for p in water_phrases_low):
        entities["water"] = "low"
        entities.setdefault("irrigation", "rainfed")
    elif any(p in low or p in raw for p in water_phrases_high):
        entities["water"] = "high"
    else:
        wb = _extract_band_near(norm_text, ["water availability", "water", "irrigation", "నీరు", "నీటి", "पानी", "सिंचाई"])
        if wb:
            entities["water"] = wb

    if any(p in low for p in ["rainfed", "rain-fed", "rain fed", "వర్షాధారం", "वर्षा आधारित"]):
        entities["irrigation"] = "rainfed"
    elif any(p in low for p in ["partially irrigated", "protective irrigation"]):
        entities["irrigation"] = "partially_irrigated"
    elif any(p in low for p in ["irrigated", "borewell", "canal", "open well", "drip", "బోరు", "కాలువ", "बोरवेल", "नहर"]):
        entities["irrigation"] = "irrigated"
        if "canal" in low or "కాలువ" in raw or "नहर" in raw:
            entities["water_source"] = "Canal"
        elif "borewell" in low or "tube-well" in low or "బోరు" in raw or "बोरवेल" in raw:
            entities["water_source"] = "Borewell"
        elif "open well" in low:
            entities["water_source"] = "Open Well"
        elif "tank" in low or "pond" in low:
            entities["water_source"] = "Tank / Farm Pond"

    # Bare short-answer follow-up resolution (e.g. assistant asked "Which season?", user says "Rabi", or "2.5")
    if pending_followup and re.fullmatch(r"\d+(?:\.\d+)?", low.strip()):
        val = float(low.strip())
        if pending_followup == "area":
            entities["area"] = val
            entities.setdefault("area_unit", "acre")
        elif pending_followup in ("N", "P", "K", "ph"):
            entities[pending_followup] = val

    # Fertilizer name extraction
    for f in fertilizer_service.list_fertilizers():
        fn = f["name"].lower()
        short = fn.split("(")[0].strip()
        if fn in low or (len(short) >= 3 and re.search(rf"\b{re.escape(short)}\b", low)):
            entities["fertilizer"] = f["name"]
            break

    # Correction & clearing cues
    is_correction = any(
        p in low or p in raw
        for p in ["actually", "change ", "instead of", "not ", "correct ", "update ", "మార్చు", "మార్చండి", "बदल"]
    )

    # References to previous recommendation items ("compare it with the second crop")
    ordinal_ref = None
    if any(w in low for w in ["second crop", "2nd crop", "రెండవ పంట", "दूसरी फसल"]):
        ordinal_ref = 1
    elif any(w in low for w in ["third crop", "3rd crop", "మూడవ పంట", "तीसरी फसल"]):
        ordinal_ref = 2
    elif any(w in low for w in ["first crop", "top crop", "1st crop", "this crop", "మొదటి పంట", "पहली फसल"]):
        ordinal_ref = 0

    # Confirmation / Cancellation (when a confirmation prompt is active)
    if has_pending_confirmation:
        if any(re.search(rf"\b{w}\b", low) for w in ["yes", "confirm", "proceed", "ok", "okay", "sure", "do it"]) or any(w in raw for w in ["అవును", "సరే", "हाँ", "ठीक है"]):
            return {"detected_language": detected_lang, "primary_intent": "confirm_action", "secondary_intents": [], "entities": entities, "is_correction": False, "ordinal_ref": ordinal_ref}
        if any(re.search(rf"\b{w}\b", low) for w in ["no", "cancel", "stop", "abort", "dont", "don't"]) or any(w in raw for w in ["వద్దు", "కాదు", "नहीं", "रद्द"]):
            return {"detected_language": detected_lang, "primary_intent": "cancel_action", "secondary_intents": [], "entities": entities, "is_correction": False, "ordinal_ref": ordinal_ref}

    # Explicit Language Switch Intent
    lang_map = [("te", ["telugu", "తెలుగు"]), ("hi", ["hindi", "हिंदी", "हिन्दी"]), ("en", ["english", "ఇంగ్లీష్", "अंग्रेजी", "इंग्लिश"])]
    if any(w in low or w in raw for w in ["switch", "change language", "speak in", "talk in", "భాష", "మార్చు", "भाषा", "बदल", "matladu", "boliye"]):
        for code, lwords in lang_map:
            if any(lw in low or lw in raw for lw in lwords):
                entities["target_lang"] = code
                return {"detected_language": code, "primary_intent": "change_language", "secondary_intents": [], "entities": entities, "is_correction": False, "ordinal_ref": ordinal_ref}

    # Voice Playback & Control Intents
    if any(w in low or w in raw for w in ["stop speaking", "be quiet", "mute", "shut up", "ఆపు", "ఆపండి", "चुप", "बंद करो"]):
        return {"detected_language": detected_lang, "primary_intent": "stop_speaking", "secondary_intents": [], "entities": entities, "is_correction": False, "ordinal_ref": ordinal_ref}
    if any(w in low or w in raw for w in ["repeat", "say again", "మళ్ళీ చెప్పు", "फिर से बोलो"]):
        return {"detected_language": detected_lang, "primary_intent": "repeat_answer", "secondary_intents": [], "entities": entities, "is_correction": False, "ordinal_ref": ordinal_ref}
    if any(w in low or w in raw for w in ["read my", "read the result", "read result", "read report", "చదువు", "వినపించు", "पढ़कर सुनाओ", "पढ़ो"]):
        return {"detected_language": detected_lang, "primary_intent": "read_result", "secondary_intents": [], "entities": entities, "is_correction": False, "ordinal_ref": ordinal_ref}
    if any(w in low for w in ["go back", "previous page", "navigate back", "వెనక్కి", "पीछे जाओ"]):
        return {"detected_language": detected_lang, "primary_intent": "navigate_back", "secondary_intents": [], "entities": entities, "is_correction": False, "ordinal_ref": ordinal_ref}

    # Destructive Intents (Reset form / Clear conversation / Clear history)
    if any(w in low or w in raw for w in ["clear conversation", "clear chat", "delete conversation", "సంభాషణ క్లియర్"]):
        return {"detected_language": detected_lang, "primary_intent": "clear_conversation", "secondary_intents": [], "entities": entities, "is_correction": False, "ordinal_ref": ordinal_ref}
    if any(w in low or w in raw for w in ["reset form", "reset everything", "clear form", "रीसेट", "రీసెట్"]) or low.strip() in ("reset", "clear"):
        return {"detected_language": detected_lang, "primary_intent": "reset_form", "secondary_intents": [], "entities": entities, "is_correction": False, "ordinal_ref": ordinal_ref}

    # Detect navigation target if user wants to open a page
    target_page = None
    for path, words in NAV_RULES:
        if any(w in low or w in raw for w in words):
            target_page = path
            break

    # Multi-intent classification
    intents: list[str] = []

    if any(w in low or w in raw for w in ["why did you recommend", "explain why", "explain the previous", "explain recommendation", "ఎందుకు వచ్చిందో", "వివరించండి", "समझाइए", "क्यों सुझाया"]):
        intents.append("explain_result")

    if any(w in low or w in raw for w in ["compare", "versus", "vs", "పోల్చండి", "तुलना"]) and (len(crops) >= 2 or ordinal_ref is not None):
        intents.append("crop_compare")

    if any(w in low or w in raw for w in ["what is ", "difference between", "why is nitrogen", "why does rice", "what does soil ph", "how does rainfall", "can you still help"]):
        intents.append("general_agri_qa")

    if any(w in low or w in raw for w in ["scheme", "subsidy", "pm-kisan", "pmfby", "rythu", "పథక", "योजना"]):
        intents.append("schemes_lookup")

    if any(w in low or w in raw for w in ["profit", "income", "earn", "cost", "లాభం", "ఆదాయం", "मुनाफा", "लाभ", "कमाई"]):
        intents.append("profit_estimate")

    if any(w in low or w in raw for w in ["market price", "mandi price", "msp", "ధర", "भाव", "कीमत"]):
        intents.append("market_price")

    if any(w in low or w in raw for w in ["fertilizer", "fertiliser", "urea", "dap", "mop", "npk dose", "ఎరువు", "ఎరువులు", "उर्वरक", "खाद"]):
        intents.append("fertilizer_advice")

    if any(w in low or w in raw for w in ["yield", "production", "quintals", "దిగుబడి", "उपज", "पैदावार"]):
        intents.append("yield_predict")

    if any(w in low or w in raw for w in ["disease", "pest", "yellow leaves", "brown spots", "symptom", "crop health", "వ్యాధి", "తెగులు", "रोग", "बीमारी"]):
        intents.append("crop_health")

    if any(w in low or w in raw for w in ["data coverage", "coverage report", "డేటా కవరేజ్", "डेटा कवरेज"]):
        intents.append("data_coverage")

    if any(w in low or w in raw for w in ["history", "earlier recommendation", "past recommendation", "గత సిఫార్సు", "చరిత్ర", "इतिहास"]):
        intents.append("history_lookup")

    if any(w in low or w in raw for w in ["which crop", "what crop", "recommend", "cultivate", "grow", "పంట పండించాలి", "పంటను సూచించండి", "సూచించండి", "कौन सी फसल", "उगानी चाहिए", "बताइए", "cheyyandi", "kavali"]):
        intents.append("crop_recommend")

    if any(w in low or w in raw for w in ["open ", "go to ", "take me to", "show me ", "navigate to", "తెరవండి", "खोलें"]) and target_page:
        if "navigate" not in intents:
            intents.append("navigate")

    if entities and not intents:
        # Continue pending crop follow-up or fill active page form
        if pending_followup in ("soil_type", "district", "water", "season"):
            intents.append("crop_recommend")
        elif pending_followup == "crop":
            intents.append("fertilizer_advice" if current_route == "/fertilizer" else "yield_predict")
        elif current_route in ("/crop-recommendation", "/yield-prediction", "/fertilizer", "/profit", "/schemes"):
            intents.append("fill_form")
        else:
            intents.append("crop_recommend")
    elif not intents and target_page:
        intents.append("navigate")
    elif not intents:
        intents.append("general_agri_qa" if len(raw.split()) >= 3 else "unknown")

    primary = intents[0]
    secondary = intents[1:]
    if target_page and "navigate" not in secondary and primary != "navigate":
        if any(w in low for w in ["open ", "go to ", "take me to", "show "]):
            secondary.append("navigate")

    return {
        "detected_language": detected_lang,
        "primary_intent": primary,
        "secondary_intents": secondary,
        "entities": entities,
        "is_correction": is_correction,
        "target_page": target_page,
        "ordinal_ref": ordinal_ref,
    }
