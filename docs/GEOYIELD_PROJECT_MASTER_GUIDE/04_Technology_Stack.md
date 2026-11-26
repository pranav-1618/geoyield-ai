# 04. Complete Technology Stack (Verified Inventory)

Every technology listed below was verified directly inside `backend/requirements.txt`, `frontend/package.json`, `backend/app/`, `backend/ml/`, and `.env.example`.

| Category | Technology & Version | Actual Usage in GeoYield AI | Why It Is Used | Where Implemented |
|---|---|---|---|---|
| **Languages** | Python 3.10+ (`3.10.11` in venv) | Backend REST API, ML training & inference, soil/fertilizer math, NLU | Dominant ecosystem for scikit-learn/XGBoost/Pandas + FastAPI | `backend/` |
| | JavaScript (ES2022+, JSX) | React SPA, state management, charts, maps, voice browser APIs | Native web browser runtime with rich component libraries | `frontend/src/` |
| **Backend API** | FastAPI `>=0.110` | REST endpoints, Swagger `/docs`, CORS, multipart upload, dependency handling | Fast async/sync routing, automatic OpenAPI docs, Pydantic integration | `backend/app/main.py`, `backend/app/routes/*.py` |
| | Uvicorn `[standard] >=0.29` | ASGI web server serving FastAPI | Production-capable lightweight ASGI server | `run-backend.ps1` |
| | Pydantic `>=2.6` | Strict request validation (`Field` bounds, `Literal`, `ValidationError`) & LLM JSON validation | Prevents negative areas, out-of-range pH/coords, or malformed payloads | `backend/app/schemas/schemas.py`, `llm_provider.py` |
| | `python-multipart >=0.0.9` | Parses `UploadFile` / `Form` for leaf images, SHC reports, audio blobs | Required by FastAPI for `multipart/form-data` routes | `routes/api.py`, `routes/assistant.py` |
| **Frontend UI** | React `^18.3.1` + React DOM | Component-based single-page application (SPA) | Declarative hooks, state management, wide ecosystem | `frontend/src/App.jsx`, `pages/` |
| | Vite `^5.4.0` + `@vitejs/plugin-react` | Dev server (port `5173`) & production bundler (`dist/`) | Sub-second HMR and fast chunked builds | `frontend/vite.config.js` |
| | React Router DOM `^6.26.0` | Client-side navigation across 11 routes + wildcard fallback | Seamless SPA page transitions & voice navigation | `frontend/src/App.jsx` |
| | Tailwind CSS `^3.4.17` + `clsx` + `tailwind-merge` + `cva` | Responsive styling, dark/light theme, utility tokens | Rapid clean UI consistency across 11 pages | `frontend/tailwind.config.js`, `components/ui/` |
| | Radix UI (`dialog`, `dropdown`, `slot`, `tabs`, `tooltip`) | Accessible UI primitives (Tabs in Crop Health, Tooltips) | Keyboard & screen-reader accessibility | `frontend/package.json`, `CropHealth.jsx` |
| | Framer Motion `^14.14.0` | `PageTransition`, `AnimatedCounter`, `StaggerGrid` animations | Polished UI transitions on dashboard/landing | `components/ui/animated.jsx` |
| | Lucide React `^1.81.0` | Vector UI icons across navigation and cards | Lightweight tree-shakeable iconography | `frontend/src/` |
| **Visualization & GIS** | Leaflet `^1.9.4` + `react-leaflet ^4.2.1` | Interactive geospatial map of district yield telemetry | Lightweight open-source tile/marker mapping | `frontend/src/components/YieldMap.jsx` |
| | Recharts `^2.15.4` | Bar charts, trend charts, coverage charts, profit comparison plots | Composable React SVG charting | `AnalyticsCharts.jsx`, `DataCoverage.jsx`, `ProfitMode.jsx`, `CropRecommendation.jsx` |
| **Machine Learning & Data** | Scikit-learn `>=1.4` | `RandomForestClassifier`, `CalibratedClassifierCV`, `ExtraTrees`, `HistGradientBoostingClassifier`, `HistGradientBoostingRegressor` (point & quantile), `MLPClassifier`, `TargetEncoder`, `OrdinalEncoder`, `StandardScaler`, `KMeans` | Industry-standard tabular ML with calibrated probabilities & pipelines | `ml/*/train.py`, `app/services/` |
| | XGBoost `>=2.0` | `XGBClassifier` & `XGBRegressor` benchmarked during training | High-performance gradient boosted decision trees for comparison | `ml/crop_recommendation/train.py`, `ml/yield_prediction/train.py` |
| | Pandas `>=2.0` & NumPy `>=1.26` | Dataset ETL, APY unification, outlier filtering, array math | Core tabular and numerical manipulation | `ml/datasets/`, `app/services/` |
| | Joblib `>=1.3` | Serialization of `.joblib` model bundles | Efficient storage/loading of scikit-learn pipelines & NumPy arrays | `models_store/*.joblib`, `registry.py` |
| | OpenPyXL `>=3.1` | Excel `.xlsx` dataset reading during imports | Supports GoI `.xlsx` agri datasets in importers | `ml/importers/` |
| **Deep Learning & Vision** | TensorFlow / Keras (optional, commented in `requirements.txt`) | Trained `disease_model.keras` (MobileNetV2, Colab GPU) & lazy `_load_keras()` | High-accuracy 28-class leaf CNN inference when TF is installed | `models_store/disease_model.keras`, `disease_service.py` |
| | Pillow `>=10.0` | Image validation, RGB/HSV resizing, handcrafted disease feature extraction | Lightweight CPU image validation & non-TF feature extractor | `disease_service.py`, `ml/disease_detection/features.py` |
| **Database** | SQLite (`sqlite3` stdlib) | Persistent `backend/geoyield.db` storing inputs, predictions, LGD geo tables, coverage stats, climate cache, feedback | Zero-config single-file relational DB ideal for local/demo deployment | `backend/app/database/db.py`, `feedback_service.py` |
| **Speech, Voice & NLP** | Web Speech API (`SpeechRecognition`, `SpeechSynthesis`) | Browser STT & TTS for English, Hindi, Telugu | Zero-cost native browser speech without mandatory external keys | `frontend/src/voice/sttProvider.js`, `speech.js` |
| | `gTTS >=2.5` | Backend MP3 fallback (`POST /api/tts`) for Telugu/Hindi voices | Ensures Hindi/Telugu audio even if OS lacks local TTS voices | `routes/api.py` |
| | `httpx` | Async client for optional OpenAI/Gemini LLM & Whisper STT APIs | Clean timeout-controlled HTTP calls in assistant routes | `assistant/llm_provider.py`, `routes/assistant.py` |
| **External APIs** | NASA POWER Agroclimatology API | Historical monthly/seasonal normals (2001–2023 climatology) | Free satellite/reanalysis climate normals without API key | `climate_service.py`, `frontend/src/services/weather.js` |
| | Open-Meteo Forecast API | Live current weather, past 30d rain, 16-day forecast | Free high-res NWP forecast without API key | `climate_service.py`, `weather.js` |
| | Agmarknet (`api.data.gov.in`) | Optional live daily mandi prices (`DATA_GOV_API_KEY`) | Official Government of India mandi modal prices | `app/services/prices.py` |
| | Twilio Webhook (Optional) | Optional SMS/WhatsApp bot delivery (`TWILIO_AUTH_TOKEN`) | Feature-phone / WhatsApp farmer reach | `routes/upgrade.py`, `bot_service.py` |
| **Dev & Test Tools** | `pytest` (`requirements-dev.txt`), `python-dotenv`, PowerShell scripts | Unit/integration test suites (`tests/*.py`), `.env` config, setup/run automation | Repeatable setup and 80+ verification checks | `backend/tests/`, `*.ps1` |
