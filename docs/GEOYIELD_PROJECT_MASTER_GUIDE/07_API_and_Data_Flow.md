# 07. Complete API & Data Flow Reference

All routes are served by FastAPI (`backend/app/main.py`) under prefix `/api` (Swagger docs at `http://localhost:8000/docs`).

---

## 7.1 Frontend API vs Backend API vs External API vs DB vs Inference

- **Frontend API Call** (`frontend/src/services/api.js`): Browser `fetch()` calling FastAPI (`VITE_API_URL` or `http://localhost:8000`).
- **Backend API Endpoint** (`backend/app/routes/*.py`): FastAPI route receiving validated Pydantic schema, invoking Python service logic, returning JSON.
- **External API Integration** (`climate_service.py`, `prices.py`, `llm_provider.py`, `routes/assistant.py`): Backend HTTP calls over TLS (`urllib.request` / `httpx`) to NASA POWER, Open-Meteo, Agmarknet, or optional LLM/Whisper endpoints. *(Note: `frontend/src/services/weather.js` calls the backend `/api/climate/summary` endpoint and falls back to browser-direct Open-Meteo if backend climate is unreachable.)*
- **Database Query** (`db.py`, `feedback_service.py`): Synchronous `sqlite3` SQL queries against `backend/geoyield.db`.
- **ML Model Inference** (`crop_service.py`, `yield_service.py`, `disease_service.py`): In-memory cached (`@lru_cache`) `.joblib` or `.keras` predictions inside Python.

---

## 7.2 Complete Backend Endpoint Inventory

### Core Decision & Utility Endpoints (`routes/api.py`, `routes/extras.py`)

| Method & Route | Purpose | Request Input / Schema | Key Output & Consumer | Error / Unavailable Handling |
|---|---|---|---|---|
| `GET /` | Root health info | None | `{app, docs, status}` | Always 200 |
| `GET /api/status` | Platform readiness | None | `pan_india_geography`, `coverage_summary`, `climate_engine`, `models` (`Navbar.jsx`, `Dashboard.jsx`) | Always 200 (reports `"unavailable"` for missing models) |
| `POST /api/soil/analyze` | Standalone SHC soil evaluation | `SoilAnalyzeIn` (`N, P, K, ph, ec, organic_carbon, has_soil_health_card, nutrient_scale, state, district`) | Ratings (`low/medium/high`), deficiencies, provenance, plain-language actions | Pydantic 422 on invalid ranges |
| `POST /api/crop/recommend` | Dual ML + Agronomic crop recommendation | `CropRecommendationIn` (`Location` + soil NPK/pH/EC/OC + weather + season + sowing_date + irrigation + `use_climate_api`) | `recommendations` (annual), `perennial_orchard_recommendations`, `regional_icardes_crops`, `rainfall_summary`, `soil_provenance_details`, `history_id` (`CropRecommendation.jsx`) | `503` if model missing; `422` if required soil/climate missing |
| `GET /api/yield/options` | Valid yield dropdown values | None | `crops`, `seasons`, `states`, `districts` (`YieldPrediction.jsx`, `ProfitMode.jsx`, `Schemes.jsx`) | Empty lists if `yield_options.json` missing |
| `POST /api/yield/predict` | Yield regression + P10/P90 bounds | `YieldIn` (`state, district, season, crop, area_acres/area_hectares, variety, irrigation`) | `predicted_yield` (t/ac), `predicted_yield_t_ha`, `lower_bound`, `upper_bound`, `historical_district_evidence`, `soil_suitability`, `history_id` | `503` if model missing; `422` if required fields missing |
| `POST /api/health/image` | Leaf disease classification | `multipart/form-data`: `file` (JPEG/PNG ≤5 MB) + optional `crop`, `lang` | `top_predictions`, `predicted_label`, `confidence`, `guidance`, `low_confidence` (`CropHealth.jsx`) | `400` invalid/small/oversized image; `503` if model/TF unavailable |
| `POST /api/health/symptoms` | Trilingual symptom triage | `SymptomIn` (`symptoms[]`, `description`, `crop`, `lang`) | `possible_conditions[]` (up to 4) with `match_score` & next steps | `422` if both symptoms & description empty |
| `GET /api/fertilizers` | Lists fertilizer grades & crops | `?lang=en\|hi\|te` | `fertilizers` (15 FCO products), `crops`, `icar_pop_crops` | Always 200 |
| `POST /api/fertilizer/evaluate` | Checks 1 commercial bag vs crop/soil | `FertilizerIn` (`crop, fertilizer, N, P, K, ph, problem, custom_npk`) | `verdict` (`suitable`/`potentially_suitable`/`unsuitable`), `reasons`, `alternative` | Estimates missing NPK from soil/district if missing |
| `POST /api/fertilizer/recommend` | Enterprise ICAR/SAU fertilizer plan | `FertilizerRecommendIn` (`crop, state, season, irrigation, cultivation_method, area, area_unit, N, P, K, p_unit, k_unit, completed_stages, inm_inputs, fertilizer_prices, bag_sizes_kg, apply_advisory_shc_band`) | `evidence_classification`, `nutrient_breakdown`, `product_matching`, `inm_comparison`, `stage_tracking`, `soil_intelligence`, `weather_advisory`, `data_provenance`, `source_metadata` | `422` for unsupported crop or invalid area |
| `POST /api/fertilizer/parse-report` | Extracts SHC lab numbers for review | `multipart/form-data`: `file` (≤5 MB) | `requires_user_confirmation: true`, `extracted`, `validation_errors` (or `status: "ocr_unavailable"` for images) | `400` if empty or >5 MB |
| `POST /api/tts` | Audio MP3 speech synthesis fallback | `TTSIn` (`text`, `lang`) | `audio/mpeg` binary stream via `gTTS` | `503` if offline / gTTS fails |
| `GET /api/history` | Retrieve SQLite history | `?module=...&limit=50` | `{items: [...]}` (`History.jsx`, `Dashboard.jsx`) | `422` on invalid module |
| `GET /api/problems` | List crop deficiency symptoms | `?lang=...` | `{problems: [...]}` | Always 200 |
| `GET /api/area/crops` | Common DES crops in district/state | `?state=...&district=...&season=...` | Top historical crops & provenance | Always 200 |

### Geography, Climate & Coverage Endpoints (`routes/geo.py`, `routes/climate.py`, `routes/coverage.py`)

| Route | Purpose | Parameters | Behavior / Failure Handling |
|---|---|---|---|
| `GET /api/geo/states` | All 28 States & 8 UTs | None | Returns LGD metadata & coords |
| `GET /api/geo/districts` | Districts of a state | `?state=...&q=...` | `404` if unknown state |
| `GET /api/geo/subdistricts` | Mandals/Tehsils | `?state=...&district=...&q=...` | Returns LGD sub-districts or free-text note |
| `GET /api/geo/resolve` | Canonicalize state/district alias | `?state=...&district=...` | Handles Telangana pre-bifurcation & spellings |
| `POST /api/geo/districts/import` | Register newly gazetted district | `DistrictImportIn` | Persists to `india_geography.json` & SQLite |
| `GET /api/climate/summary` | NASA POWER + Open-Meteo bundle | `?state=...&district=...&season=...&latitude=...&longitude=...` | `422` on invalid India coords/state mismatch; returns `unavailable` per sub-source if offline |
| `GET /api/coverage/summary` | National data coverage audit | None | Returns state/district tier breakdown & sources |
| `GET /api/coverage/state/{state}` | State district-level coverage | `{state}` | `404` if state unrecognized |
| `GET /api/coverage/district` | Single district coverage | `?state=...&district=...` | Falls back transparently to state-level coverage tier |

### Economics, Schemes, Feedback, Bot & Voice Assistant (`routes/upgrade.py`, `routes/assistant.py`)

| Route | Purpose | Key Input / Notes |
|---|---|---|
| `GET /api/profit/options` | Priced candidate crops + MSP benchmarks | `?state=...&district=...&season=...` |
| `POST /api/profit/compare` | Gross income, net profit, break-even, scenarios | `ProfitIn` (`area, season, prices, costs, cost_items, default_cost_items`) |
| `GET /api/schemes` | Filtered Central & State schemes | `?state=...&district=...&crop=...&season=...&landholding_category=...&irrigation_category=...&lang=...` |
| `POST /api/feedback`, `GET /api/feedback/summary`, `/export` | User real-world accuracy tracking + CSV export | `FeedbackIn` (`module, history_id, correct, actual_yield, ...`) |
| `POST /api/bot/message`, `POST /api/bot/twilio` | SMS/WhatsApp text bot | Optional HMAC-SHA1 verification via `TWILIO_AUTH_TOKEN` |
| `GET /api/assistant/capabilities` | Shows active LLM/STT/TTS provider status (zero secrets) | Used by `VoiceAssistant.jsx` |
| `POST /api/assistant/converse` | Hybrid NLU + slot filling + tool execution + Q&A | `ConverseIn` (`session_id, transcript, ui_lang, current_route, current_form_state, current_results`) |
| `POST /api/assistant/transcribe` | Optional Whisper audio transcription | Requires `OPENAI_API_KEY` or `ASSISTANT_STT_API_KEY`; otherwise `503` |
| `DELETE /api/assistant/session/{session_id}` | Clear conversational memory | Clears server slot dictionary |

---

## 7.3 External API Specifications & Failure Behavior

1. **NASA POWER Agroclimatology (`https://power.larc.nasa.gov/api/temporal/climatology/point`)**
   - **Key required**: None. **Parameters**: `T2M, T2M_MAX, T2M_MIN, RH2M, PRECTOTCORR, ALLSKY_SFC_SW_DWN, WS2M`.
   - **Cache**: 7 days (`CACHE_TTL_CLIM = 604800s`) in SQLite `climate_cache`.
   - **Verification**: Haversine distance check against target coordinates (`max(tolerance_km, 85.0)`).
   - **Failure**: Returns `status: "unavailable"` with manual-entry guidance; never fabricates another state's climate.
2. **Open-Meteo Weather API (`https://api.open-meteo.com/v1/forecast`)**
   - **Key required**: None. **Parameters**: `current=...`, `daily=...`, `past_days=30`, `forecast_days=16`, `timezone=Asia/Kolkata`.
   - **Cache**: 30 minutes (`CACHE_TTL_LIVE = 1800s`) in SQLite `climate_cache`.
   - **Failure**: Backend returns `status: "unavailable"`; frontend `weather.js` attempts browser fallback directly before prompting manual entry.
3. **Agmarknet (`https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070`)**
   - **Key required**: `DATA_GOV_API_KEY` in `backend/.env`. **Timeout**: `6s`. **Cache**: 30 minutes in memory.
   - **Failure / No Key**: Falls back to `imported_mandi_prices.csv` if present, otherwise returns `None` and prompts the farmer to enter local mandi price.
