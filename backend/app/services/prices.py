"""Mandi (market) prices from Agmarknet (data.gov.in live API or imported CSV) + CACP MSP reference.

- Live Agmarknet requires DATA_GOV_API_KEY in backend/.env.
- Offline imported mandi prices can be populated into app/data/imported_mandi_prices.csv via
  ml/importers/import_data.py.
- Official CACP MSP benchmark rates live in app/data/msp_prices.json and are ALWAYS shown separately
  from mandi transaction prices with an explicit non-guarantee notice.
"""
from __future__ import annotations

import csv
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime
from functools import lru_cache

from app.config import DATA_DIR

RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"  # Agmarknet daily mandi prices
API_URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"
TTL_SECONDS = 30 * 60
TIMEOUT = 6
_cache: dict = {}

# Crop name used by the yield model -> commodity name(s) used by Agmarknet
COMMODITY = {
    "Rice": ["Paddy(Dhan)(Common)", "Rice"],
    "Paddy": ["Paddy(Dhan)(Common)"],
    "Maize": ["Maize"],
    "Jowar": ["Jowar(Sorghum)"],
    "Bajra": ["Bajra(Pearl Millet/Cumbu)"],
    "Ragi": ["Ragi (Finger Millet)"],
    "Wheat": ["Wheat"],
    "Barley": ["Barley (Jau)"],
    "Arhar/Tur": ["Arhar (Tur/Red Gram)(Whole)"],
    "Gram": ["Bengal Gram(Gram)(Whole)"],
    "Moong (Green Gram)": ["Green Gram (Moong)(Whole)"],
    "Moong(Green Gram)": ["Green Gram (Moong)(Whole)"],
    "Urad": ["Black Gram (Urd Beans)(Whole)"],
    "Masoor": ["Lentil (Masur)(Whole)"],
    "Groundnut": ["Groundnut"],
    "Soyabean": ["Soyabean"],
    "Sunflower": ["Sunflower"],
    "Sesamum": ["Sesamum(Sesame,Gingelly,Til)"],
    "Castor seed": ["Castor Seed"],
    "Rapeseed & Mustard": ["Mustard"],
    "Rapeseed &Mustard": ["Mustard"],
    "Dry chillies": ["Dry Chillies"],
    "Dry Chillies": ["Dry Chillies"],
    "Turmeric": ["Turmeric"],
    "Onion": ["Onion"],
    "Potato": ["Potato"],
    "Tomato": ["Tomato"],
    "Brinjal": ["Brinjal"],
    "Bhindi": ["Bhindi(Ladies Finger)"],
    "Cabbage": ["Cabbage"],
    "Cauliflower": ["Cauliflower"],
    "Garlic": ["Garlic"],
    "Ginger": ["Ginger(Green)"],
    "Banana": ["Banana"],
    "Mango": ["Mango"],
    "Papaya": ["Papaya"],
    "Grapes": ["Grapes"],
    "Sweet potato": ["Sweet Potato"],
    "Tapioca": ["Tapioca"],
    "Sugarcane": None,
}


def has_key() -> bool:
    return bool(os.getenv("DATA_GOV_API_KEY", "").strip())


def priced_crops() -> list[str]:
    return sorted(set(COMMODITY.keys()))


@lru_cache(maxsize=1)
def _msp_db() -> dict:
    p = DATA_DIR / "msp_prices.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"crops": {}}


def msp_for_crop(crop: str) -> dict | None:
    """Return official CACP Minimum Support Price metadata (explicitly NOT a guaranteed mandi price)."""
    db = _msp_db()
    crops = db.get("crops", {})
    c_in = (crop or "").strip().lower()
    entry = None
    for k, v in crops.items():
        if k.strip().lower() == c_in:
            entry = v
            break
    if not entry:
        return None
    latest_yr, latest_val = None, None
    for yr_key, label in (("msp_2026_27", "2026-27"), ("msp_2025_26", "2025-26"), ("msp_2024_25", "2024-25")):
        if entry.get(yr_key) is not None:
            latest_yr, latest_val = label, entry[yr_key]
            break
    if latest_val is None:
        return None
    return {
        "commodity": entry["commodity"],
        "season": entry.get("season"),
        "msp_rs_quintal": latest_val,
        "marketing_season": latest_yr,
        "source": db.get("_source", "CACP / Govt of India"),
        "source_url": db.get("_url", "https://desagri.gov.in/"),
        "disclaimer": db.get("_disclaimer"),
        "is_guaranteed_market_price": False,
    }


def _imported_mandi_price(crop: str, state: str, district: str | None) -> dict | None:
    p = DATA_DIR / "imported_mandi_prices.csv"
    if not p.exists():
        return None
    names = [n.lower() for n in (COMMODITY.get(crop) or [crop])]
    st_l = (state or "").strip().lower()
    di_l = (district or "").strip().lower()
    try:
        with p.open("r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
    except Exception:
        return None
    matches = [
        r for r in rows
        if (str(r.get("commodity", "")).strip().lower() in names or str(r.get("crop", "")).strip().lower() == crop.lower())
        and (not st_l or str(r.get("state", "")).strip().lower() == st_l)
    ]
    if not matches:
        return None
    scope = "state"
    if di_l:
        dm = [r for r in matches if str(r.get("district", "")).strip().lower() == di_l]
        if dm:
            matches, scope = dm, "district"
    vals = [_num(r.get("modal_price")) for r in matches]
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return {
        "price": round(sum(vals) / len(vals)),
        "unit": "Rs/quintal",
        "markets": len(vals),
        "date": str(matches[0].get("arrival_date") or "imported dataset"),
        "scope": scope,
        "source": "Imported AGMARKNET Mandi Dataset",
        "age_days": None,
    }


def _get(params: dict) -> dict:
    url = API_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "GeoYieldAI/2.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def _records(commodity: str, state: str) -> list[dict]:
    base = {
        "api-key": os.getenv("DATA_GOV_API_KEY", "").strip(),
        "format": "json",
        "limit": "300",
        "filters[commodity]": commodity,
    }
    for state_filter in ("filters[state.keyword]", "filters[state]"):
        try:
            data = _get({**base, state_filter: state})
        except Exception:
            continue
        recs = data.get("records") or []
        if recs:
            return recs
    return []


def _num(x):
    try:
        v = float(str(x).replace(",", "").strip())
        return v if v > 0 else None
    except Exception:
        return None


def _date(s: str):
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(str(s).strip(), fmt)
        except Exception:
            pass
    return None


def pick_price(records: list[dict], state: str, district: str | None) -> dict | None:
    """From raw Agmarknet rows, average the modal price of the newest day (district first, then state)."""
    st = (state or "").strip().lower()
    di = (district or "").strip().lower()
    rows = [r for r in records if str(r.get("state", "")).strip().lower() == st]
    scope = "state"
    if di:
        dd = [r for r in rows if str(r.get("district", "")).strip().lower() == di]
        if dd:
            rows, scope = dd, "district"
    rows = [r for r in rows if _num(r.get("modal_price")) and _date(r.get("arrival_date"))]
    if not rows:
        return None
    newest = max(_date(r["arrival_date"]) for r in rows)
    today = [r for r in rows if _date(r["arrival_date"]) == newest]
    price_vals = [_num(r["modal_price"]) for r in today]
    return {
        "price": round(sum(price_vals) / len(price_vals)),
        "unit": "Rs/quintal",
        "markets": len(today),
        "date": newest.strftime("%d-%m-%Y"),
        "scope": scope,
        "source": "Agmarknet (data.gov.in)",
        "age_days": (datetime.now() - newest).days,
    }


def latest_price(crop: str, state: str, district: str | None = None) -> dict | None:
    """Live or imported mandi price for a crop, or None."""
    names = COMMODITY.get(crop)
    if not names or not state:
        return _imported_mandi_price(crop, state, district)
    if has_key():
        key = (crop, state.strip().lower(), (district or "").strip().lower())
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < TTL_SECONDS:
            return hit[1]
        result = None
        for name in names:
            result = pick_price(_records(name, state), state, district)
            if result:
                break
        if result:
            _cache[key] = (time.time(), result)
            return result
    return _imported_mandi_price(crop, state, district)
