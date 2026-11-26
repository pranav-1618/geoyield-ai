# 05. Complete System Architecture

## 5.1 High-Level System Architecture

```mermaid
flowchart TD
    User["Farmer / Extension Worker / Jury"] --> UI["React 18 + Vite SPA (localhost:5173)"]
    VoiceUI["VoiceAssistant (Web Speech API / Text)"] --> UI
    UI -->|"JSON / FormData via fetch"| API["FastAPI Backend (uvicorn :8000)"]

    subgraph Backend["FastAPI Modular Backend (backend/app/)"]
        API --> Routes["Routes (api, geo, climate, coverage, assistant, upgrade, extras)"]
        Routes --> Schemas["Pydantic Validation (schemas.py)"]
        Schemas --> Services["Business & Agronomic Services"]
        Services --> ML["Registry & ML Models (models_store/)"]
        Services --> KB["Agronomic & Policy KBs (app/data/*.json)"]
        Services --> DB[("SQLite geoyield.db")]
        Services --> Ext["External API Clients"]
    end

    Ext -->|"Climatology Normals"| NASA["NASA POWER AG API"]
    Ext -->|"Live + 16d Forecast"| Meteo["Open-Meteo API"]
    Ext -->|"Daily Mandi (Optional Key)"| Agmark["Agmarknet data.gov.in"]
    Ext -->|"Optional LLM/Whisper"| LLM["OpenAI / Gemini (Optional)"]
    SMS["Twilio WhatsApp/SMS"] -->|"/api/bot/twilio"| Routes
```

**Explanation of Arrows**:
- The user interacts with the React frontend (`localhost:5173`) or optionally via the floating Voice Assistant (`VoiceAssistant.jsx`), or via SMS/WhatsApp (`Twilio`).
- Frontend `api.js` sends JSON or `multipart/form-data` payloads to FastAPI routes (`localhost:8000`).
- Every route validates inputs via Pydantic (`schemas.py`) before invoking domain services (`crop_service`, `yield_service`, `fertilizer_service`, `profit_service`, `climate_service`, etc.).
- Services combine pre-trained `.joblib`/`.keras` models (`registry.py`), curated JSON knowledge bases (`app/data/`), SQLite persistence (`geoyield.db`), and coordinate-verified external APIs (`NASA POWER`, `Open-Meteo`, optional `Agmarknet`).

---

## 5.2 Frontend-to-Backend Request/Response Flow

```mermaid
sequenceDiagram
    participant F as React Page (e.g. CropRecommendation)
    participant API as api.js + weather.js
    participant BE as FastAPI Route (/api/crop/recommend)
    participant GEO as geo_service + climate_service
    participant ML as crop_recommendation.joblib
    participant AGRO as agronomic_rules.py
    participant SQL as SQLite geoyield.db

    F->>API: Submit cleaned form payload + lang
    API->>BE: POST /api/crop/recommend (JSON)
    BE->>GEO: Resolve State/District + fetch NASA POWER & Open-Meteo
    GEO-->>BE: Canonical location + seasonal climate normals
    BE->>ML: Predict calibrated probabilities (7 features) + OOD z-score
    ML-->>BE: 22 class probabilities + OOD flags
    BE->>AGRO: Evaluate 35 crops independently (Annual vs Perennial)
    AGRO-->>BE: Factor scores + hard failures + DES evidence
    BE->>SQL: Save farmer_inputs + crop_recommendations (unless relocalize=true)
    SQL-->>BE: history_id
    BE-->>API: Complete JSON payload (recommendations, orchards, provenance)
    API-->>F: Render cards, bars, charts, feedback box, TTS summary
```

---

## 5.3 ML Prediction & Validation Workflow

```mermaid
flowchart LR
    Raw["Raw Datasets (Crop_recommendation.csv / unified_india_apy.csv)"] --> Audit["Leakage, Duplicate & Unit Audit"]
    Audit --> Split["Group / Stratified / Temporal Splits"]
    Split --> Train["Train Candidates (RF, ExtraTrees, XGBoost, HGB)"]
    Train --> Select["Select on CV / Unseen-District / Temporal Holdout"]
    Select --> Calibrate["Sigmoid Calibration (Crop) / P10-P90 Quantiles (Yield)"]
    Calibrate --> Store["Save to backend/models_store/ (.joblib + metrics.json)"]
    Store --> Infer["Runtime Inference + OOD Check + Agronomic Guardrails"]
```

---

## 5.4 SQLite Database Schema (`backend/geoyield.db`)

```mermaid
erDiagram
    farmer_inputs ||--o{ crop_recommendations : logs
    farmer_inputs ||--o{ yield_predictions : logs
    farmer_inputs ||--o{ health_analyses : logs
    farmer_inputs ||--o{ fertilizer_evaluations : logs
    farmer_inputs ||--o{ profit_comparisons : logs

    farmer_inputs {
        int id PK
        text module
        text state
        text district
        text subdistrict
        text village
        real latitude
        real longitude
        text input_json
        text created_at
    }
    geo_states {
        int id PK
        text name
        text state_type
        text lgd_code
        real lat
        real lng
        int district_count
    }
    geo_districts {
        int id PK
        text state_name
        text name
        text lgd_code
        real lat
        real lng
        text parent_district
        int is_new_gazette
    }
    district_coverage_stats {
        text state_name PK
        text district_name PK
        int crop_records
        int unique_crops
        text reliability_tier
    }
    climate_cache {
        text cache_key PK
        text category
        text payload_json
        real fetched_at
    }
    feedback {
        int id PK
        text module
        int history_id
        int correct
        real actual_yield
        text actual_crop
        real actual_price
    }
```

*Note: `geo_subdistricts`, `dataset_sources`, `schema_migrations`, and `bot_prefs` (created by `bot_service.ensure_tables()`) also reside in `geoyield.db`.*

---

## 5.5 External API Integration & Coordinate Verification Flow

```mermaid
flowchart TD
    Req["Location Request (State, District, optional GPS)"] --> Target["geo_service.target_coordinates()"]
    Target --> CheckBounds{"Inside India 5.5-38N, 67.5-98E & State bbox?"}
    CheckBounds -->|No| Err["Reject with 422 / error"]
    CheckBounds -->|Yes| Cache{"In SQLite climate_cache within TTL?"}
    Cache -->|"Yes (7d NASA / 30m Open-Meteo)"| Return["Return cached payload"]
    Cache -->|No| CallAPI["Query NASA POWER & Open-Meteo"]
    CallAPI -->|"API Error / Offline"| Unavail["Return status: unavailable (never fake state)"]
    CallAPI -->|Success| Hav{"Haversine dist <= tolerance_km?"}
    Hav -->|No| Reject["Reject coordinate mismatch"]
    Hav -->|Yes| StoreCache["Save to climate_cache & return"]
```

---

## 5.6 Complete User Journey Flow

1. **Discover (`/`)** → Inspect overview & open Dashboard (`/dashboard`).
2. **Choose Decision Engine**:
   - Unknown crop? → **Crop Recommendation (`/crop-recommendation`)** → Click *Predict Yield* shortcut (`prefill` router state) → **Yield Prediction (`/yield-prediction`)** → Compare economics in **Profit Mode (`/profit`)**.
   - Nutrient planning? → **Fertilizer Advisory (`/fertilizer`)** (upload SHC report → confirm → select stage/INM/prices → compare DAP/SSP/Complex plans).
   - Pest/Leaf issue? → **Crop Health (`/crop-health`)** (image CNN or multilingual symptoms).
3. **Verify Provenance & History**: Inspect district evidence on `/data-coverage`, review saved SQLite runs on `/history`, submit real-world accuracy via **Was this right? (`FeedbackBox`)**, or filter subsidies on `/schemes`.
