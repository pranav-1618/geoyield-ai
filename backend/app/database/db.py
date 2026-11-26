"""SQLite storage for farmer inputs, analysis history, pan-India geography, dataset metadata, and climate cache."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from app.config import DB_PATH

TABLES = {
    "crop_recommendation": "crop_recommendations",
    "yield_prediction": "yield_predictions",
    "crop_health": "health_analyses",
    "fertilizer_evaluation": "fertilizer_evaluations",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS farmer_inputs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    state TEXT, district TEXT, subdistrict TEXT, village TEXT,
    latitude REAL, longitude REAL,
    input_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS geo_states (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    state_type TEXT NOT NULL,
    abbr TEXT,
    lgd_code TEXT,
    census_2011_code TEXT,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    bbox_json TEXT,
    district_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS geo_districts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    state_name TEXT NOT NULL,
    name TEXT NOT NULL,
    lgd_code TEXT,
    census_2011_code TEXT,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    coord_source TEXT,
    aliases_json TEXT,
    parent_district TEXT,
    subdistrict_count INTEGER NOT NULL DEFAULT 0,
    is_new_gazette INTEGER NOT NULL DEFAULT 0,
    UNIQUE(state_name, name)
);

CREATE TABLE IF NOT EXISTS geo_subdistricts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    state_name TEXT NOT NULL,
    district_name TEXT NOT NULL,
    name TEXT NOT NULL,
    lgd_code TEXT,
    UNIQUE(state_name, district_name, name)
);

CREATE TABLE IF NOT EXISTS dataset_sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    provider TEXT NOT NULL,
    source_url TEXT NOT NULL,
    retrieval_date TEXT,
    dataset_years TEXT,
    geo_resolution TEXT,
    units TEXT,
    license TEXT,
    integration_status TEXT NOT NULL,
    record_count INTEGER NOT NULL DEFAULT 0,
    limitations TEXT
);

CREATE TABLE IF NOT EXISTS district_coverage_stats (
    state_name TEXT NOT NULL,
    district_name TEXT NOT NULL,
    crop_records INTEGER NOT NULL DEFAULT 0,
    unique_crops INTEGER NOT NULL DEFAULT 0,
    min_year INTEGER,
    max_year INTEGER,
    years_covered INTEGER NOT NULL DEFAULT 0,
    soil_available INTEGER NOT NULL DEFAULT 0,
    soil_source TEXT,
    weather_available INTEGER NOT NULL DEFAULT 1,
    yield_available INTEGER NOT NULL DEFAULT 0,
    validated_rec_crops INTEGER NOT NULL DEFAULT 0,
    reliability_tier TEXT NOT NULL,
    data_freshness TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (state_name, district_name)
);

CREATE TABLE IF NOT EXISTS climate_cache (
    cache_key TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    fetched_at REAL NOT NULL
);
""" + "".join(
    f"""
CREATE TABLE IF NOT EXISTS {t} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farmer_input_id INTEGER REFERENCES farmer_inputs(id),
    result_json TEXT NOT NULL,
    summary TEXT,
    model_info TEXT,
    created_at TEXT NOT NULL
);
""" for t in TABLES.values()
)


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _migrate_columns(conn: sqlite3.Connection) -> None:
    """Idempotently add newer columns to existing SQLite databases created by v1."""
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(farmer_inputs)").fetchall()}
    additions = [
        ("subdistrict", "TEXT"),
        ("latitude", "REAL"),
        ("longitude", "REAL"),
    ]
    for col, col_type in additions:
        if col not in existing:
            conn.execute(f"ALTER TABLE farmer_inputs ADD COLUMN {col} {col_type}")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version, description, applied_at) VALUES (?,?,?)",
        (2, "Pan-India geography, dataset provenance, coverage stats, climate cache, farm coordinates", now),
    )


def init_db() -> None:
    with connect() as c:
        c.executescript(SCHEMA)
        _migrate_columns(c)


def save_analysis(module: str, inputs: dict, result: dict, summary: str, model_info: dict) -> int:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as c:
        cur = c.execute(
            """INSERT INTO farmer_inputs
               (module, state, district, subdistrict, village, latitude, longitude, input_json, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                module,
                inputs.get("state"),
                inputs.get("district"),
                inputs.get("subdistrict"),
                inputs.get("village"),
                inputs.get("latitude"),
                inputs.get("longitude"),
                json.dumps(inputs, default=str),
                now,
            ),
        )
        fid = cur.lastrowid
        cur = c.execute(
            f"INSERT INTO {TABLES[module]} (farmer_input_id,result_json,summary,model_info,created_at) VALUES (?,?,?,?,?)",
            (fid, json.dumps(result, default=str), summary, json.dumps(model_info, default=str), now),
        )
        return cur.lastrowid


def list_history(module: str | None = None, limit: int = 50) -> list[dict]:
    mods = [module] if module else list(TABLES)
    rows: list[dict] = []
    with connect() as c:
        for m in mods:
            q = f"""SELECT h.id, h.summary, h.result_json, h.model_info, h.created_at, f.input_json
                    FROM {TABLES[m]} h JOIN farmer_inputs f ON f.id = h.farmer_input_id
                    ORDER BY h.id DESC LIMIT ?"""
            for r in c.execute(q, (limit,)):
                rows.append({
                    "module": m,
                    "id": r["id"],
                    "summary": r["summary"],
                    "inputs": json.loads(r["input_json"]),
                    "result": json.loads(r["result_json"]),
                    "model_info": json.loads(r["model_info"] or "{}"),
                    "created_at": r["created_at"],
                })
    rows.sort(key=lambda x: x["created_at"], reverse=True)
    return rows[:limit]
