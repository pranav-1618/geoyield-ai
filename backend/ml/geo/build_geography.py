"""Build the canonical Pan-India Geographical Hierarchy (Country -> State/UT -> District -> Subdistrict/Mandal).

Sources:
1. Official Local Government Directory (LGD), Ministry of Panchayati Raj, Govt of India
   (1-state.csv, 2-district.csv, 3-subdistrict.csv, blocks.csv via planemad/india-local-government-directory).
2. Open Admin Data India Administrative Divisions (all-state.json, all-district.json) for district centroids.
3. Official State Gazette notifications (2022-2026) for newly created districts not yet in the LGD snapshot.
4. Open-Meteo Geocoding API (filtered strictly to country_code='IN' and state proximity) for districts lacking OAD coordinates.

Run from backend/:
    python ml/geo/build_geography.py
Or import updated LGD CSV files:
    python ml/geo/build_geography.py --states path/to/1-state.csv --districts path/to/2-district.csv --subdistricts path/to/3-subdistrict.csv
"""
from __future__ import annotations

import argparse
import json
import math
import re
import ssl
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "ml" / "geo" / "raw"
OUT_JSON = ROOT / "app" / "data" / "india_geography.json"

# Canonical 28 States and 8 Union Territories (official English display names)
CANONICAL_STATES = {
    "ANDAMAN AND NICOBAR ISLANDS": ("Andaman and Nicobar Islands", "UT", "AN", (6.5, 14.0, 92.0, 94.5)),
    "ANDHRA PRADESH": ("Andhra Pradesh", "State", "AP", (12.6, 19.2, 76.7, 84.8)),
    "ARUNACHAL PRADESH": ("Arunachal Pradesh", "State", "AR", (26.6, 29.6, 91.5, 97.5)),
    "ASSAM": ("Assam", "State", "AS", (24.1, 28.0, 89.7, 96.1)),
    "BIHAR": ("Bihar", "State", "BR", (24.2, 27.6, 83.3, 88.3)),
    "CHANDIGARH": ("Chandigarh", "UT", "CH", (30.65, 30.82, 76.68, 76.86)),
    "CHHATTISGARH": ("Chhattisgarh", "State", "CG", (17.7, 24.1, 80.2, 84.4)),
    "THE DADRA AND NAGAR HAVELI AND DAMAN AND DIU": (
        "Dadra and Nagar Haveli and Daman and Diu",
        "UT",
        "DN",
        (20.0, 20.8, 70.9, 73.3),
    ),
    "DADRA AND NAGAR HAVELI AND DAMAN AND DIU": (
        "Dadra and Nagar Haveli and Daman and Diu",
        "UT",
        "DN",
        (20.0, 20.8, 70.9, 73.3),
    ),
    "DELHI": ("Delhi", "UT", "DL", (28.38, 28.90, 76.82, 77.38)),
    "GOA": ("Goa", "State", "GA", (14.85, 15.85, 73.65, 74.35)),
    "GUJARAT": ("Gujarat", "State", "GJ", (20.1, 24.75, 68.1, 74.5)),
    "HARYANA": ("Haryana", "State", "HR", (27.6, 30.95, 74.45, 77.65)),
    "HIMACHAL PRADESH": ("Himachal Pradesh", "State", "HP", (30.35, 33.25, 75.55, 79.05)),
    "JAMMU AND KASHMIR": ("Jammu and Kashmir", "UT", "JK", (32.25, 35.2, 73.7, 76.85)),
    "JHARKHAND": ("Jharkhand", "State", "JH", (21.95, 25.35, 83.3, 87.95)),
    "KARNATAKA": ("Karnataka", "State", "KA", (11.55, 18.5, 74.05, 78.6)),
    "KERALA": ("Kerala", "State", "KL", (8.25, 12.85, 74.85, 77.45)),
    "LADAKH": ("Ladakh", "UT", "LA", (32.3, 36.1, 75.5, 79.95)),
    "LAKSHADWEEP": ("Lakshadweep", "UT", "LD", (8.2, 11.8, 71.9, 73.9)),
    "MADHYA PRADESH": ("Madhya Pradesh", "State", "MP", (21.05, 26.9, 74.0, 82.85)),
    "MAHARASHTRA": ("Maharashtra", "State", "MH", (15.6, 22.05, 72.6, 80.95)),
    "MANIPUR": ("Manipur", "State", "MN", (23.8, 25.7, 93.0, 94.8)),
    "MEGHALAYA": ("Meghalaya", "State", "ML", (25.0, 26.15, 89.8, 92.85)),
    "MIZORAM": ("Mizoram", "State", "MZ", (21.9, 24.55, 92.25, 93.45)),
    "NAGALAND": ("Nagaland", "State", "NL", (25.15, 27.05, 93.3, 95.3)),
    "ODISHA": ("Odisha", "State", "OD", (17.75, 22.6, 81.35, 87.5)),
    "PUDUCHERRY": ("Puducherry", "UT", "PY", (10.8, 16.8, 75.4, 82.3)),
    "PUNJAB": ("Punjab", "State", "PB", (29.5, 32.55, 73.85, 76.95)),
    "RAJASTHAN": ("Rajasthan", "State", "RJ", (23.05, 30.2, 69.45, 78.3)),
    "SIKKIM": ("Sikkim", "State", "SK", (27.05, 28.15, 88.0, 88.95)),
    "TAMIL NADU": ("Tamil Nadu", "State", "TN", (8.05, 13.6, 76.2, 80.38)),
    "TELANGANA": ("Telangana", "State", "TG", (15.8, 19.95, 77.2, 81.35)),
    "TRIPURA": ("Tripura", "State", "TR", (22.9, 24.55, 91.15, 92.35)),
    "UTTARAKHAND": ("Uttarakhand", "State", "UK", (28.7, 31.48, 77.55, 81.05)),
    "UTTAR PRADESH": ("Uttar Pradesh", "State", "UP", (23.85, 30.45, 77.05, 84.65)),
    "WEST BENGAL": ("West Bengal", "State", "WB", (21.5, 27.25, 85.8, 89.9)),
}

# Verified 2023-2026 administrative additions / renamings not yet reflected in older LGD CSV snapshots
NEW_DISTRICTS_SUPPLEMENT = [
    # Rajasthan retained new districts
    ("Rajasthan", "Balotra", "Barmer", 25.83, 72.24, ["Balotra"]),
    ("Rajasthan", "Beawar", "Ajmer", 26.10, 74.32, ["Beawar"]),
    ("Rajasthan", "Deeg", "Bharatpur", 27.47, 77.33, ["Deeg"]),
    ("Rajasthan", "Didwana-Kuchaman", "Nagaur", 27.40, 74.57, ["Didwana", "Kuchaman", "Didwana Kuchaman"]),
    ("Rajasthan", "Khairthal-Tijara", "Alwar", 27.80, 76.63, ["Khairthal", "Tijara", "Khairthal Tijara"]),
    ("Rajasthan", "Kotputli-Behror", "Jaipur", 27.70, 76.20, ["Kotputli", "Behror", "Kotputli Behror"]),
    ("Rajasthan", "Phalodi", "Jodhpur", 27.13, 72.37, ["Phalodi"]),
    ("Rajasthan", "Salumbar", "Udaipur", 24.13, 74.05, ["Salumbar"]),
    # Madhya Pradesh recent districts
    ("Madhya Pradesh", "Mauganj", "Rewa", 24.67, 81.88, ["Mauganj"]),
    ("Madhya Pradesh", "Pandhurna", "Chhindwara", 21.60, 78.52, ["Pandhurna"]),
    ("Madhya Pradesh", "Maihar", "Satna", 24.26, 80.76, ["Maihar"]),
    # Arunachal Pradesh recent districts
    ("Arunachal Pradesh", "Bichom", "West Kameng", 27.32, 92.84, ["Bichom"]),
    ("Arunachal Pradesh", "Keyi Panyor", "Lower Subansiri", 27.58, 93.83, ["Keyi Panyor"]),
    ("Arunachal Pradesh", "Itanagar Capital Complex", "Papum Pare", 27.08, 93.61, ["Itanagar"]),
    # Nagaland recent districts
    ("Nagaland", "Noklak", "Tuensang", 26.19, 95.01, ["Noklak"]),
    ("Nagaland", "Shamator", "Tuensang", 26.07, 94.88, ["Shamator"]),
    ("Nagaland", "Meluri", "Phek", 25.69, 94.64, ["Meluri"]),
]

# Official display cleanups & historical spelling aliases (DES datasets + Census + state renames)
DISTRICT_RENAMES = {
    ("ANDAMAN AND NICOBAR ISLANDS", "NICOBARS"): ("Nicobar", ["Nicobars"]),
    ("ANDAMAN AND NICOBAR ISLANDS", "NORTH AND MIDDLE ANDAMAN"): ("North and Middle Andaman", []),
    ("ANDAMAN AND NICOBAR ISLANDS", "SOUTH ANDAMANS"): ("South Andaman", ["South Andamans"]),
    ("ANDHRA PRADESH", "ANANTAPUR"): ("Ananthapuramu", ["Anantapur"]),
    ("ANDHRA PRADESH", "KONASEEMA"): ("Dr. B.R. Ambedkar Konaseema", ["Konaseema"]),
    ("ANDHRA PRADESH", "SPSR NELLORE"): ("Sri Potti Sriramulu Nellore", ["SPSR Nellore", "Nellore"]),
    ("ANDHRA PRADESH", "Y.S.R."): ("YSR Kadapa", ["Y.S.R.", "Kadapa", "Cuddapah"]),
    ("ANDHRA PRADESH", "KADAPA"): ("YSR Kadapa", ["Kadapa", "Cuddapah", "Y.S.R."]),
    ("ASSAM", "MARIGAON"): ("Morigaon", ["Marigaon"]),
    ("ASSAM", "KARIMGANJ"): ("Sribhumi (Karimganj)", ["Karimganj", "Sribhumi"]),
    ("CHHATTISGARH", "DANTEWADA"): ("Dakshin Bastar Dantewada", ["Dantewada"]),
    ("CHHATTISGARH", "KANKER"): ("Uttar Bastar Kanker", ["Kanker"]),
    ("CHHATTISGARH", "KABIRDHAM"): ("Kabirdham (Kawardha)", ["Kabirdham", "Kawardha"]),
    ("CHHATTISGARH", "KOREA"): ("Koriya (Korea)", ["Korea", "Koriya"]),
    ("GUJARAT", "AHMADABAD"): ("Ahmedabad", ["Ahmadabad"]),
    ("GUJARAT", "BANAS KANTHA"): ("Banaskantha", ["Banas Kantha"]),
    ("GUJARAT", "DOHAD"): ("Dahod", ["Dohad"]),
    ("GUJARAT", "KACHCHH"): ("Kutch (Kachchh)", ["Kachchh", "Kutch"]),
    ("GUJARAT", "MAHESANA"): ("Mehsana", ["Mahesana"]),
    ("GUJARAT", "PANCH MAHALS"): ("Panchmahal", ["Panch Mahals"]),
    ("GUJARAT", "SABAR KANTHA"): ("Sabarkantha", ["Sabar Kantha"]),
    ("HARYANA", "GURUGRAM"): ("Gurugram", ["Gurgaon"]),
    ("HARYANA", "NUH"): ("Nuh (Mewat)", ["Mewat", "Nuh"]),
    ("HIMACHAL PRADESH", "LAHUL AND SPITI"): ("Lahaul and Spiti", ["Lahul and Spiti"]),
    ("JAMMU AND KASHMIR", "BADGAM"): ("Budgam", ["Badgam"]),
    ("JAMMU AND KASHMIR", "RAJAURI"): ("Rajouri", ["Rajauri"]),
    ("JAMMU AND KASHMIR", "BANDIPURA"): ("Bandipora", ["Bandipura"]),
    ("JAMMU AND KASHMIR", "BARAMULA"): ("Baramulla", ["Baramula"]),
    ("JAMMU AND KASHMIR", "SHUPIYAN"): ("Shopian", ["Shupiyan"]),
    ("JHARKHAND", "EAST SINGHBUM"): ("East Singhbhum", ["East Singhbum", "Purbi Singhbhum"]),
    ("JHARKHAND", "SARAIKELA KHARSAWAN"): ("Seraikela Kharsawan", ["Saraikela Kharsawan"]),
    ("KARNATAKA", "BAGALKOTE"): ("Bagalkote", ["Bagalkot"]),
    ("KARNATAKA", "BALLARI"): ("Ballari", ["Bellary"]),
    ("KARNATAKA", "BELAGAVI"): ("Belagavi", ["Belgaum"]),
    ("KARNATAKA", "BENGALURU RURAL"): ("Bengaluru Rural", ["Bangalore Rural"]),
    ("KARNATAKA", "BENGALURU URBAN"): ("Bengaluru Urban", ["Bangalore", "Bangalore Urban"]),
    ("KARNATAKA", "CHAMARAJANAGARA"): ("Chamarajanagara", ["Chamarajanagar"]),
    ("KARNATAKA", "CHIKKABALLAPURA"): ("Chikkaballapura", ["Chikballapur"]),
    ("KARNATAKA", "CHIKKAMAGALURU"): ("Chikkamagaluru", ["Chikmagalur"]),
    ("KARNATAKA", "DAKSHINA KANNADA"): ("Dakshina Kannada", ["Dakshin Kannad"]),
    ("KARNATAKA", "KALABURAGI"): ("Kalaburagi", ["Gulbarga"]),
    ("KARNATAKA", "MYSURU"): ("Mysuru", ["Mysore"]),
    ("KARNATAKA", "SHIVAMOGGA"): ("Shivamogga", ["Shimoga"]),
    ("KARNATAKA", "TUMAKURU"): ("Tumakuru", ["Tumkur"]),
    ("KARNATAKA", "UTTARA KANNADA"): ("Uttara Kannada", ["Uttar Kannad"]),
    ("KARNATAKA", "VIJAYAPURA"): ("Vijayapura", ["Bijapur"]),
    ("KARNATAKA", "YADGIR"): ("Yadgir", ["Yadagiri"]),
    ("LADAKH", "LEH LADAKH"): ("Leh", ["Leh Ladakh"]),
    ("LAKSHADWEEP", "LAKSHADWEEP DISTRICT"): ("Lakshadweep", ["Lakshadweep District"]),
    ("MADHYA PRADESH", "HOSHANGABAD"): ("Narmadapuram", ["Hoshangabad"]),
    ("MADHYA PRADESH", "NARMADAPURAM"): ("Narmadapuram", ["Hoshangabad"]),
    ("MADHYA PRADESH", "EAST NIMAR"): ("Khandwa (East Nimar)", ["Khandwa", "East Nimar"]),
    ("MADHYA PRADESH", "WEST NIMAR"): ("Khargone (West Nimar)", ["Khargone", "West Nimar"]),
    ("MAHARASHTRA", "AURANGABAD"): ("Chhatrapati Sambhajinagar (Aurangabad)", ["Aurangabad", "Chhatrapati Sambhajinagar"]),
    ("MAHARASHTRA", "OSMANABAD"): ("Dharashiv (Osmanabad)", ["Osmanabad", "Dharashiv"]),
    ("MAHARASHTRA", "AHMEDNAGAR"): ("Ahilyanagar (Ahmednagar)", ["Ahmednagar", "Ahilyanagar"]),
    ("ODISHA", "ANUGUL"): ("Angul", ["Anugul"]),
    ("ODISHA", "BALESHWAR"): ("Balasore", ["Baleshwar"]),
    ("ODISHA", "KENDUJHAR"): ("Kendujhar (Keonjhar)", ["Kendujhar", "Keonjhar"]),
    ("ODISHA", "SONEPUR"): ("Subarnapur (Sonepur)", ["Sonepur", "Subarnapur"]),
    ("ODISHA", "DEOGARH"): ("Debagarh (Deogarh)", ["Deogarh", "Debagarh"]),
    ("PUDUCHERRY", "PONDICHERRY"): ("Puducherry", ["Pondicherry"]),
    ("PUNJAB", "S.A.S NAGAR"): ("SAS Nagar (Mohali)", ["S.A.S Nagar", "S", "Mohali", "Sahibzada Ajit Singh Nagar"]),
    ("PUNJAB", "FIROZPUR"): ("Ferozepur", ["Firozpur", "Firozepur"]),
    ("PUNJAB", "SRI MUKTSAR SAHIB"): ("Sri Muktsar Sahib", ["Muktsar"]),
    ("PUNJAB", "SHAHID BHAGAT SINGH NAGAR"): ("Shaheed Bhagat Singh Nagar (Nawanshahr)", ["Shahid Bhagat Singh Nagar", "Nawanshahr"]),
    ("RAJASTHAN", "GANGANAGAR"): ("Sri Ganganagar", ["Ganganagar"]),
    ("SIKKIM", "GANGTOK"): ("Gangtok", ["East District", "East Sikkim"]),
    ("SIKKIM", "GYALSHING"): ("Gyalshing", ["West District", "West Sikkim", "Geyzing"]),
    ("SIKKIM", "MANGAN"): ("Mangan", ["North District", "North Sikkim"]),
    ("SIKKIM", "NAMCHI"): ("Namchi", ["South District", "South Sikkim"]),
    ("TAMIL NADU", "KANNIYAKUMARI"): ("Kanyakumari", ["Kanniyakumari"]),
    ("TAMIL NADU", "THOOTHUKKUDI"): ("Thoothukudi (Tuticorin)", ["Thoothukudi", "Tuticorin", "Thoothukkudi"]),
    ("TELANGANA", "BHADRADRI KOTHAGUDEM"): ("Bhadradri Kothagudem", ["Bhadradri"]),
    ("TELANGANA", "JOGULAMBA GADWAL"): ("Jogulamba Gadwal", ["Jogulamba"]),
    ("TELANGANA", "JAYASHANKAR BHUPALAPALLY"): ("Jayashankar Bhupalpally", ["Jayashankar", "Jayashankar Bhupalapally"]),
    ("TELANGANA", "KOMARAM BHEEM ASIFABAD"): ("Kumuram Bheem Asifabad", ["Komaram Bheem Asifabad"]),
    ("TELANGANA", "MEDCHAL MALKAJGIRI"): ("Medchal-Malkajgiri", ["Medchal", "Medchal Malkajgiri"]),
    ("TELANGANA", "RAJANNA SIRCILLA"): ("Rajanna Sircilla", ["Rajanna"]),
    ("TELANGANA", "RANGAREDDI"): ("Rangareddy", ["Rangareddi", "Ranga Reddy"]),
    ("TELANGANA", "YADADRI BHUVANAGIRI"): ("Yadadri Bhuvanagiri", ["Yadadri"]),
    ("TELANGANA", "WARANGAL"): ("Warangal", ["Warangal Rural", "Warangal Urban"]),
    ("TELANGANA", "JANGOAN"): ("Jangaon", ["Jangoan"]),
    ("TELANGANA", "JAGITIAL"): ("Jagtial", ["Jagitial"]),
    ("UTTARAKHAND", "UDAM SINGH NAGAR"): ("Udham Singh Nagar", ["Udam Singh Nagar"]),
    ("UTTARAKHAND", "RUDRA PRAYAG"): ("Rudraprayag", ["Rudra Prayag"]),
    ("UTTARAKHAND", "UTTAR KASHI"): ("Uttarkashi", ["Uttar Kashi"]),
    ("UTTAR PRADESH", "ALLAHABAD"): ("Prayagraj", ["Allahabad"]),
    ("UTTAR PRADESH", "PRAYAGRAJ"): ("Prayagraj", ["Allahabad"]),
    ("UTTAR PRADESH", "AYODHYA"): ("Ayodhya", ["Faizabad"]),
    ("UTTAR PRADESH", "FAIZABAD"): ("Ayodhya", ["Faizabad"]),
    ("UTTAR PRADESH", "KHERI"): ("Lakhimpur Kheri", ["Kheri"]),
    ("UTTAR PRADESH", "KUSHI NAGAR"): ("Kushinagar", ["Kushi Nagar"]),
    ("UTTAR PRADESH", "SANT KABEER NAGAR"): ("Sant Kabir Nagar", ["Sant Kabeer Nagar"]),
    ("UTTAR PRADESH", "BHADOHI"): ("Bhadohi (Sant Ravidas Nagar)", ["Sant Ravidas Nagar", "Bhadohi"]),
    ("UTTAR PRADESH", "AMROHA"): ("Amroha (Jyotiba Phule Nagar)", ["Amroha", "Jyotiba Phule Nagar"]),
    ("UTTAR PRADESH", "HATHRAS"): ("Hathras", ["Mahamaya Nagar"]),
    ("UTTAR PRADESH", "KASGANJ"): ("Kasganj", ["Kanshiram Nagar"]),
    ("WEST BENGAL", "24 PARAGANAS NORTH"): ("North 24 Parganas", ["24 Paraganas North"]),
    ("WEST BENGAL", "24 PARAGANAS SOUTH"): ("South 24 Parganas", ["24 Paraganas South"]),
    ("WEST BENGAL", "DINAJPUR DAKSHIN"): ("Dakshin Dinajpur", ["Dinajpur Dakshin"]),
    ("WEST BENGAL", "DINAJPUR UTTAR"): ("Uttar Dinajpur", ["Dinajpur Uttar"]),
    ("WEST BENGAL", "MEDINIPUR EAST"): ("Purba Medinipur", ["Medinipur East"]),
    ("WEST BENGAL", "MEDINIPUR WEST"): ("Paschim Medinipur", ["Medinipur West"]),
    ("WEST BENGAL", "MALDAH"): ("Malda", ["Maldah"]),
    ("WEST BENGAL", "COOCHBEHAR"): ("Cooch Behar", ["Coochbehar"]),
}

# Pre-bifurcation / historical state->district reassignments in older agricultural datasets (1997-2015)
PRE_BIFURCATION_REMAP = {
    ("andhra pradesh", "adilabad"): "Telangana",
    ("andhra pradesh", "hyderabad"): "Telangana",
    ("andhra pradesh", "karimnagar"): "Telangana",
    ("andhra pradesh", "khammam"): "Telangana",
    ("andhra pradesh", "mahbubnagar"): "Telangana",
    ("andhra pradesh", "mahabubnagar"): "Telangana",
    ("andhra pradesh", "medak"): "Telangana",
    ("andhra pradesh", "nalgonda"): "Telangana",
    ("andhra pradesh", "nizamabad"): "Telangana",
    ("andhra pradesh", "rangareddi"): "Telangana",
    ("andhra pradesh", "rangareddy"): "Telangana",
    ("andhra pradesh", "warangal"): "Telangana",
    ("bihar", "bokaro"): "Jharkhand",
    ("bihar", "chatra"): "Jharkhand",
    ("bihar", "deoghar"): "Jharkhand",
    ("bihar", "dhanbad"): "Jharkhand",
    ("bihar", "dumka"): "Jharkhand",
    ("bihar", "east singhbum"): "Jharkhand",
    ("bihar", "garhwa"): "Jharkhand",
    ("bihar", "giridih"): "Jharkhand",
    ("bihar", "godda"): "Jharkhand",
    ("bihar", "gumla"): "Jharkhand",
    ("bihar", "hazaribagh"): "Jharkhand",
    ("bihar", "koderma"): "Jharkhand",
    ("bihar", "lohardaga"): "Jharkhand",
    ("bihar", "pakur"): "Jharkhand",
    ("bihar", "palamu"): "Jharkhand",
    ("bihar", "ranchi"): "Jharkhand",
    ("bihar", "sahebganj"): "Jharkhand",
    ("bihar", "west singhbhum"): "Jharkhand",
    ("uttar pradesh", "almora"): "Uttarakhand",
    ("uttar pradesh", "bageshwar"): "Uttarakhand",
    ("uttar pradesh", "chamoli"): "Uttarakhand",
    ("uttar pradesh", "champawat"): "Uttarakhand",
    ("uttar pradesh", "dehradun"): "Uttarakhand",
    ("uttar pradesh", "haridwar"): "Uttarakhand",
    ("uttar pradesh", "nainital"): "Uttarakhand",
    ("uttar pradesh", "pauri garhwal"): "Uttarakhand",
    ("uttar pradesh", "pithoragarh"): "Uttarakhand",
    ("uttar pradesh", "rudra prayag"): "Uttarakhand",
    ("uttar pradesh", "tehri garhwal"): "Uttarakhand",
    ("uttar pradesh", "udam singh nagar"): "Uttarakhand",
    ("uttar pradesh", "udham singh nagar"): "Uttarakhand",
    ("uttar pradesh", "uttar kashi"): "Uttarakhand",
    ("uttar pradesh", "uttarkashi"): "Uttarakhand",
    ("jammu and kashmir", "kargil"): "Ladakh",
    ("jammu and kashmir", "leh ladakh"): "Ladakh",
    ("jammu and kashmir", "leh"): "Ladakh",
    ("telangana", "dadra and nagar haveli"): "Dadra and Nagar Haveli and Daman and Diu",
    ("telangana", "daman"): "Dadra and Nagar Haveli and Daman and Diu",
    ("telangana", "diu"): "Dadra and Nagar Haveli and Daman and Diu",
    ("telangana", "the dadra and nagar haveli and daman and diu"): "Dadra and Nagar Haveli and Daman and Diu",
    ("dadra and nagar haveli", "dadra and nagar haveli"): "Dadra and Nagar Haveli and Daman and Diu",
    ("daman and diu", "daman"): "Dadra and Nagar Haveli and Daman and Diu",
    ("daman and diu", "diu"): "Dadra and Nagar Haveli and Daman and Diu",
}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def _title_clean(s: str) -> str:
    words = str(s or "").strip().split()
    if not words:
        return ""
    small = {"and", "of", "the"}
    out = []
    for i, w in enumerate(words):
        if i > 0 and w.lower() in small:
            out.append(w.lower())
        elif "." in w and len(w) <= 5:
            out.append(w.upper())
        else:
            out.append(w[0].upper() + w[1:].lower() if w.isupper() or w.islower() else w)
    return " ".join(out)


def _in_bbox(lat: float, lon: float, bbox: tuple[float, float, float, float]) -> bool:
    lat_min, lat_max, lon_min, lon_max = bbox
    return (lat_min - 0.5) <= lat <= (lat_max + 0.5) and (lon_min - 0.5) <= lon <= (lon_max + 0.5)


def _geocode_district(name: str, state_name: str, bbox: tuple[float, float, float, float], ctx) -> tuple[float, float] | None:
    q = re.sub(r"\(.*?\)", "", name).strip()
    url = "https://geocoding-api.open-meteo.com/v1/search?name=" + urllib.parse.quote(q) + "&count=5&language=en&format=json"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "GeoYieldAI/2.0"})
        with urllib.request.urlopen(req, timeout=3, context=ctx) as r:
            res = json.loads(r.read().decode("utf-8"))
        hits = [x for x in (res.get("results") or []) if x.get("country_code") == "IN"]
        st_norm = _norm(state_name)
        for h in hits:
            if _norm(h.get("admin1", "")) == st_norm and _in_bbox(float(h["latitude"]), float(h["longitude"]), bbox):
                return round(float(h["latitude"]), 4), round(float(h["longitude"]), 4)
        for h in hits:
            if _in_bbox(float(h["latitude"]), float(h["longitude"]), bbox):
                return round(float(h["latitude"]), 4), round(float(h["longitude"]), 4)
    except Exception:
        return None
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--states", default=str(RAW_DIR / "lgd_1_state.csv"))
    ap.add_argument("--districts", default=str(RAW_DIR / "lgd_2_district.csv"))
    ap.add_argument("--subdistricts", default=str(RAW_DIR / "lgd_3_subdistrict.csv"))
    ap.add_argument("--skip-geocode", action="store_true", help="Skip live Open-Meteo geocoding for missing districts")
    args = ap.parse_args()

    df_states = pd.read_csv(args.states, dtype=str).fillna("")
    df_dists = pd.read_csv(args.districts, dtype=str).fillna("")
    df_sub = pd.read_csv(args.subdistricts, dtype=str).fillna("")

    oad_states = json.loads((RAW_DIR / "oad_all_state.json").read_text(encoding="utf-8"))
    oad_dists = json.loads((RAW_DIR / "oad_all_district.json").read_text(encoding="utf-8"))

    # Preserve previously resolved/geocoded district coordinates when re-running
    prev_coords: dict[tuple[str, str], tuple[float, float, str]] = {}
    if OUT_JSON.exists():
        try:
            prev_geo = json.loads(OUT_JSON.read_text(encoding="utf-8"))
            for ps in prev_geo.get("states", []):
                sn = _norm(ps["name"])
                for pd_obj in ps.get("districts", []):
                    if pd_obj.get("lat") and pd_obj.get("lng") and pd_obj.get("coord_source") != "state_centroid_fallback":
                        prev_coords[(sn, _norm(pd_obj["name"]))] = (
                            float(pd_obj["lat"]),
                            float(pd_obj["lng"]),
                            str(pd_obj.get("coord_source", "open_meteo_geocoder")),
                        )
        except Exception:
            prev_coords = {}

    # State coordinate centroids from OAD
    state_coords = {}
    for item in oad_states:
        nm = _norm(item["name"]["en"])
        geo = item.get("geo") or {}
        if geo.get("lat") and geo.get("lon"):
            state_coords[nm] = (round(float(geo["lat"]), 4), round(float(geo["lon"]), 4))
    state_coords["dadra and nagar haveli and daman and diu"] = (20.2666, 73.0169)

    # District coordinates from OAD indexed by normalized (state, district) and normalized district
    oad_by_sd, oad_by_d = {}, {}
    for item in oad_dists:
        st_en = _norm(item.get("parent", {}).get("name", {}).get("en", ""))
        d_en = _norm(item["name"]["en"])
        geo = item.get("geo") or {}
        if geo.get("lat") and geo.get("lon"):
            coord = (round(float(geo["lat"]), 4), round(float(geo["lon"]), 4))
            oad_by_sd[(st_en, d_en)] = coord
            oad_by_d.setdefault(d_en, coord)

    # Map subdistricts by (State Code, District Code)
    sub_by_code: dict[tuple[str, str], list[dict]] = {}
    for _, r in df_sub.iterrows():
        key = (r["State Code"].strip(), r["District Code"].strip())
        sub_name = _title_clean(r["Sub-district Name"])
        if sub_name:
            sub_by_code.setdefault(key, []).append({
                "name": sub_name,
                "lgd_code": r["Sub-district Code"].strip(),
            })

    # Deduplicate subdistricts per district
    for k in sub_by_code:
        seen = set()
        uniq = []
        for s in sorted(sub_by_code[k], key=lambda x: x["name"]):
            if s["name"].lower() not in seen:
                seen.add(s["name"].lower())
                uniq.append(s)
        sub_by_code[k] = uniq

    ctx = ssl.create_default_context()
    states_out = []
    geocoded_count = 0
    fallback_count = 0

    for _, sr in df_states.iterrows():
        raw_st = sr["State Name"].strip().upper()
        if raw_st not in CANONICAL_STATES:
            continue
        st_name, st_type, st_abbr, bbox = CANONICAL_STATES[raw_st]
        st_code = sr["State Code"].strip()
        st_norm = _norm(st_name)
        st_lat, st_lon = state_coords.get(st_norm, (round((bbox[0] + bbox[1]) / 2, 4), round((bbox[2] + bbox[3]) / 2, 4)))

        d_rows = df_dists[df_dists["State Code"].str.strip() == st_code]
        districts_list = []
        seen_names = set()

        for _, dr in d_rows.iterrows():
            raw_d = dr["District Name"].strip()
            raw_d_up = raw_d.upper()
            d_code = dr["District Code"].strip()
            rename_key = (raw_st.replace("THE DADRA AND NAGAR HAVELI AND DAMAN AND DIU", "DADRA AND NAGAR HAVELI AND DAMAN AND DIU"), raw_d_up)
            if rename_key in DISTRICT_RENAMES:
                disp_name, extra_aliases = DISTRICT_RENAMES[rename_key]
            else:
                disp_name, extra_aliases = _title_clean(raw_d), []

            aliases = list(dict.fromkeys([raw_d, disp_name, *extra_aliases]))

            # Coordinate lookup: 1) OAD exact/alias match inside state bbox, 2) Open-Meteo geocoding, 3) State centroid fallback
            coord = None
            coord_source = "open_admin_data"
            search_keys = [st_norm]
            if st_norm == "dadra and nagar haveli and daman and diu":
                search_keys += ["dadra and nagar haveli", "daman and diu"]

            for cand_name in [disp_name, *aliases]:
                cn = _norm(cand_name)
                for sk in search_keys:
                    c = oad_by_sd.get((sk, cn))
                    if c and _in_bbox(c[0], c[1], bbox):
                        coord = c
                        break
                if coord:
                    break
                c2 = oad_by_d.get(cn)
                if c2 and _in_bbox(c2[0], c2[1], bbox):
                    coord = c2
                    break

            if not coord:
                prev_hit = prev_coords.get((st_norm, _norm(disp_name)))
                if prev_hit and _in_bbox(prev_hit[0], prev_hit[1], bbox):
                    coord = (prev_hit[0], prev_hit[1])
                    coord_source = prev_hit[2]
                    if coord_source == "open_meteo_geocoder":
                        geocoded_count += 1
            if not coord:
                coord = (st_lat, st_lon)
                coord_source = "state_centroid_fallback"
                fallback_count += 1

            subs = sub_by_code.get((st_code, d_code), [])
            seen_names.add(_norm(disp_name))
            districts_list.append({
                "name": disp_name,
                "lgd_code": d_code,
                "census_2011_code": dr["Census 2011 Code"].strip() or None,
                "lat": coord[0],
                "lng": coord[1],
                "coord_source": coord_source,
                "aliases": aliases,
                "subdistricts": subs,
                "subdistrict_count": len(subs),
                "is_new_gazette": False,
            })

        # Add verified 2023-2026 gazette districts not yet in LGD snapshot
        for s_name, d_name, parent_name, g_lat, g_lon, g_aliases in NEW_DISTRICTS_SUPPLEMENT:
            if s_name == st_name and _norm(d_name) not in seen_names:
                seen_names.add(_norm(d_name))
                districts_list.append({
                    "name": d_name,
                    "lgd_code": None,
                    "census_2011_code": None,
                    "lat": g_lat,
                    "lng": g_lon,
                    "coord_source": "gazette_headquarters",
                    "aliases": list(dict.fromkeys([d_name, *g_aliases])),
                    "parent_district": parent_name,
                    "subdistricts": [],
                    "subdistrict_count": 0,
                    "is_new_gazette": True,
                })

        districts_list.sort(key=lambda x: x["name"])
        states_out.append({
            "name": st_name,
            "type": st_type,
            "abbr": st_abbr,
            "lgd_code": st_code,
            "census_2011_code": sr["Census 2011 Code"].strip() or None,
            "lat": st_lat,
            "lng": st_lon,
            "bbox": list(bbox),
            "district_count": len(districts_list),
            "districts": districts_list,
        })

    if not args.skip_geocode:
        from concurrent.futures import ThreadPoolExecutor

        jobs = []
        for st in states_out:
            bbox = tuple(st["bbox"])
            for d in st["districts"]:
                if d["coord_source"] == "state_centroid_fallback":
                    jobs.append((st["name"], bbox, d))

        def _do_geo(job):
            sname, bbox, d = job
            cands = [d["name"], *[a for a in d["aliases"] if a != d["name"]][:1]]
            if not d["subdistricts"]:
                pass
            else:
                cands.append(d["subdistricts"][0]["name"])
            for c_name in cands:
                res = _geocode_district(c_name, sname, bbox, ctx)
                if res:
                    return d, res
            return d, None

        with ThreadPoolExecutor(max_workers=16) as pool:
            for d, res in pool.map(_do_geo, jobs):
                if res:
                    d["lat"], d["lng"] = res
                    d["coord_source"] = "open_meteo_geocoder"
                    geocoded_count += 1
                    fallback_count -= 1

    states_out.sort(key=lambda x: (0 if x["type"] == "State" else 1, x["name"]))
    payload = {
        "country": "India",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": [
            {
                "name": "Local Government Directory (LGD), Ministry of Panchayati Raj, Govt. of India",
                "url": "https://lgdirectory.gov.in/",
                "mirror": "https://github.com/planemad/india-local-government-directory",
                "scope": "States/UTs, Districts, Sub-districts/Mandals/Tehsils",
            },
            {
                "name": "Open Admin Data - India Administrative Divisions",
                "url": "https://github.com/open-admin-data/india-administrative-divisions",
                "license": "CC-BY-4.0",
                "scope": "State & District centroid coordinates",
            },
        ],
        "total_states": sum(1 for s in states_out if s["type"] == "State"),
        "total_uts": sum(1 for s in states_out if s["type"] == "UT"),
        "total_districts": sum(s["district_count"] for s in states_out),
        "total_subdistricts": sum(d["subdistrict_count"] for s in states_out for d in s["districts"]),
        "pre_bifurcation_remap": {f"{k[0]}|{k[1]}": v for k, v in PRE_BIFURCATION_REMAP.items()},
        "states": states_out,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"Built {OUT_JSON}: {payload['total_states']} states, {payload['total_uts']} UTs, "
        f"{payload['total_districts']} districts, {payload['total_subdistricts']} subdistricts "
        f"(geocoded={geocoded_count}, state_fallback={fallback_count})"
    )


if __name__ == "__main__":
    main()
