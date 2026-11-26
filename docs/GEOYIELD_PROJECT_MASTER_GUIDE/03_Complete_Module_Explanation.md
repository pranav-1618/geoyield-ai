# 03. Complete Module-by-Module Explanation

All 11 frontend routes in [App.jsx](file:///c:/Users/PONNOJU%20SRIJA/.gemini/antigravity/scratch/geoyield-ai/frontend/src/App.jsx) plus the global **Voice Assistant** and **SMS/WhatsApp Bot** are documented below based on direct source inspection.

---

## 3.1 Overview (`/`, `Landing.jsx`)
- **Purpose**: Entry screen introducing GeoYield AI, its tagline (*Smart Farming. Better Yield.*), and quick links into `/dashboard`, `/yield-prediction`, and `/about`.
- **Information Displayed**:
  - Hero banner with an **illustrative telemetry preview card** showing sample static numbers (`N 90 · P 42 · K 43 · pH 6.5`, `21°C · 82% RH · 203 mm`).
  - Metrics strip using `AnimatedCounter`: `22+` crop profiles, `36` Indian States & UTs, `4` ML & Diagnostic engines, `3` languages (`EN · हिन्दी · తెలుగు`).
  - Core Capabilities grid linking to Crop Recommendation, Yield Prediction, Crop Health, Fertilizer, Profit, and Schemes.
- **Data Nature**: **Static marketing/UI values** in `Landing.jsx` and `translations*.js` (no backend API call on initial landing render).

---

## 3.2 Dashboard (`/dashboard`, `Dashboard.jsx`)
- **Purpose**: Command & Maps hub summarizing live system health, recent analyses, user accuracy feedback, regional yield map, and seasonal charts.
- **Live vs Sample Data (CRITICAL DISTINCTION FOR JURY)**:
  - **Live Backend Calls (`Promise.allSettled`)**:
    1. `GET /api/status` -> Live model status (`trained` vs `unavailable` vs `fallback`), pan-India geography counts, climate engine status.
    2. `GET /api/history?limit=6` -> Real SQLite history rows from user runs.
    3. `GET /api/feedback/summary` -> Real user feedback counts (`Was this right?`) from SQLite.
  - **Static / Mock Benchmark Telemetry (`frontend/src/data/mockTelemetry.js`)**:
    - `REGION_TELEMETRY` (12 representative districts across Telangana, AP, Punjab, Maharashtra, Karnataka), `YIELD_TREND_SERIES`, and `PREDICTED_VS_ACTUAL_CROPS` power the **Leaflet `YieldMap.jsx`**, **Recharts `AnalyticsCharts.jsx`**, and the filterable **DataTable**.
    - As documented in `mockTelemetry.js` comments, these dashboard charts are **illustrative/benchmark frontend datasets** because the backend exposes district history via `/api/coverage/*` rather than a multi-year predicted-vs-actual chart series endpoint.

---

## 3.3 AI Decision Engines (Architectural Pattern)
Across all 4 AI decision modules, a **decision engine** differs from both a pure rule script and a standalone ML model:
- **Pure ML model**: Maps numeric/categorical features to probabilities or numbers without knowing legal limits, physical impossibilities (e.g., rice on dry sandy soil without water), or regional seasons.
- **Pure Rule Engine**: Static `if/else` thresholds without learning multi-dimensional patterns or uncertainty intervals.
- **GeoYield Decision Engine**: Combines **ML Inference + Hard Agronomic/FCO Constraints + Data Provenance Tracking + OOD / Uncertainty Guardrails**, returning structured explanations, warnings, and citations.

---

## 3.4 Crop Recommendation Engine (`/crop-recommendation`)
**Files**: `CropRecommendation.jsx`, `crop_service.py`, `agronomic_rules.py`, `soil_service.py`, `climate_service.py`, `ml/crop_recommendation/train.py`.

1. **Inputs**:
   - Location: `state`, `district`, `subdistrict`, `village`, optional `latitude`/`longitude` (validated inside India bounds `6°N–37.5°N`, `68°E–97.5°E` and state bounding box).
   - Farm/Soil: `soil_type`, `season`, `sowing_date`, `irrigation`, `water_source`, `last_crop`, `farm_size`, `has_soil_health_card`.
   - Soil Chemistry: `N`, `P`, `K` (with `nutrient_scale`: `shc_kg_ha` or `model_index`, OR qualitative `n_level`/`p_level`/`k_level`), `ph`, `ec`, `organic_carbon`, `soil_moisture`.
   - Weather: `temperature`, `humidity`, `rainfall` (model benchmark scale `0–300 mm`), `seasonal_rainfall_mm` (auto-enriched via NASA POWER + Open-Meteo if **Use Live Weather** is clicked or temperature/humidity are blank).
2. **ML Model Architecture (`crop_recommendation.joblib`)**:
   - **Algorithm**: `CalibratedClassifierCV(RandomForestClassifier(n_estimators=250, random_state=42), method="sigmoid", cv=5)`.
   - **7 Input Features**: `["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]`.
   - **22 Output Classes**: `apple`, `banana`, `blackgram`, `chickpea`, `coconut`, `coffee`, `cotton`, `grapes`, `jute`, `kidneybeans`, `lentil`, `maize`, `mango`, `mothbeans`, `mungbean`, `muskmelon`, `orange`, `papaya`, `pigeonpeas`, `pomegranate`, `rice`, `watermelon`.
   - **Dataset Audit**: Trained on `Crop_recommendation.csv` (2,200 rows, 100 rows/class, 0 duplicates). **Explicitly flagged in `crop_recommendation_metrics.json` as a `synthetic_agronomic_benchmark`** lacking Indian state, district, season, or soil-texture columns.
   - **Why Stratified Accuracy (99.32%) ≠ Real-World Accuracy**:
     - Stratified 5-fold CV Accuracy = `99.43%`, Holdout Accuracy = `99.32%`, Macro F1 = `99.32%`, ECE = `0.0686`, Brier = `0.0138`.
     - However, **Cluster Group CV Macro F1** drops to `50.57%` (because K-Means spatial clusters isolate entire crops from training folds), and **Real-World DES Geographic Holdout** (`unified_india_apy.csv`, predicting dominant crop across 141 unseen districts using spatial coordinates + priors) achieves `68.91%` accuracy / `45.56%` macro F1 (`92.65%` top-3 accuracy)!
   - **Out-of-Distribution (OOD) Detection**: `_ood_check()` checks min/max training bounds (`crop_feature_ranges.json`) AND computes RMS standardized z-score across the 7 features (`rms_z > 2.6`). In validation, in-distribution FPR = `0.0`, synthetic extreme OOD TPR = `1.0`.
3. **Agronomic Suitability Engine (`agronomic_rules.py`, KB `v2.1.0`)**:
   - Evaluates 35 crops independently on 5 weighted dimensions ONLY over non-missing dimensions:
     - Soil pH, Salinity EC, Texture (25%), Temperature (25%), Seasonal Rainfall & Water Fit (25%), Season & Sowing Window (15%), Measured Nutrients & OC (10%).
   - Uses continuous trapezoidal scoring `_trapezoid_score()` (`88–100` inside optimal band, `45–88` viable marginal, `5–25` outside tolerance).
   - **Hard Failures**: Violating extreme pH, severe EC (`> 1.4 × ec_max`), extreme temperature survival limits, wrong cropping season, or rainfed drought threshold caps total score at `<= 35.0` and sets `exclude_recommended = True`.
   - **ML Probability vs Agronomic Suitability**: Stored separately (`model_probability` vs `agronomic_suitability`); NEVER multiplied by DES district production counts (`regional_applied: False`).
   - **Annual vs Perennial Orchard Separation**: Perennial crops (`mango`, `banana`, `coconut`, `orange`, `papaya`, `pomegranate`, `grapes`, `apple`, `coffee`) are routed exclusively to `perennial_orchard_recommendations` with orchard lifespan, years-to-bearing, soil depth, and multi-year water commitment checks.
   - **Non-ML Regional DES Crops**: Crops outside the 22 ML classes (e.g., Wheat, Jowar, Bajra, Ragi, Groundnut, Soybean, Mustard) that have historical DES records in the selected district/state and score `>= 60` are surfaced in `regional_icardes_crops`.

---

## 3.5 Yield Prediction (`/yield-prediction`)
**Files**: `YieldPrediction.jsx`, `yield_service.py`, `ml/yield_prediction/train.py`.

- **Yield vs Production vs Productivity**:
  - **Production**: Total harvested mass (`tonnes` or `quintals`, `1 tonne = 10 quintals`).
  - **Yield / Productivity**: Output per unit land area (`tonnes/hectare` or `tonnes/acre`).
- **Dataset**: `unified_india_apy.csv` (`353,282` raw rows -> `335,436` clean Tonnes/Hectare rows after filtering non-tonnage units like cotton bales/coconut nuts and per-crop IQR outlier removal). Covers **120 crops, 35 states/UTs, 710 districts (1997–2020)**.
- **Model & Pipeline (`yield_model.joblib`, v2.0.0)**:
  - Features: `["state", "district", "season", "crop", "crop_year"]`.
  - Preprocessing: `OrdinalEncoder` for `state`, `season`, `crop` + `TargetEncoder` for `district`.
  - Recency Sample Weighting: `exp(0.10 * (year - min_year))`.
  - **Selected Model**: `HistGradientBoostingRegressor` (selected over `XGBRegressor`) + two additional quantile HGB regressors (`alpha=0.10` and `alpha=0.90`) for P10/P90 uncertainty intervals.
- **Verified Evaluation Metrics (`yield_metrics.json`)**:
  - **Temporal Holdout (2018–2019)**: `R² = 0.9386`, `MAE = 1.0461 t/ha`, `RMSE = 3.2217 t/ha` (vs Crop Average Baseline `R² = 0.7416`, `MAE = 2.3028`). Empirical 80% interval coverage = `73.96%`.
  - **Geographic Holdout (142 unseen districts)**: `R² = 0.9084`, `MAE = 1.1371 t/ha`, `RMSE = 3.7669 t/ha`.
  - **Permutation Importance**: `crop` (`0.846`), `state` (`0.1394`), `district` (`0.013`), `season` (`0.0016`), `crop_year` (`0.0`).
- **Limitation**: `yield_model.joblib` does not include soil NPK, fertilizer applied, seed hybrid, or seasonal weather anomalies as regression features; therefore predictions represent historical district-level statistical expectations, not field guarantees.

---

## 3.6 Crop Health (`/crop-health`)
**Files**: `CropHealth.jsx`, `disease_service.py`, `symptom_service.py`, `ml/disease_detection/features.py`, `ml/disease_detection/train.py`.

1. **Image Disease Detection (`POST /api/health/image`)**:
   - **Validation**: Max `5 MB`, JPEG/PNG only, min side `64 px`, rejects blank/flat images (`pixel std < 10.0`).
   - **Actual Artifacts in `models_store/`**: `disease_model.keras` (fine-tuned MobileNetV2, 28 classes, `224×224`, 32,619 train / 6,995 test images, **test accuracy 91.99%, macro F1 0.90**) + `disease_classes.json` + `disease_metrics.json`.
   - **Runtime Dependency Reality**: `tensorflow` is commented out in `backend/requirements.txt`. If TensorFlow is not installed in the Python environment and `disease_model.joblib` (the scikit-learn Pillow feature-extraction fallback in `train.py`) has not been trained, `_load_keras()` fails on `import tensorflow` or `registry.disease_model_ready()` behaves based on file presence. Thus, image inference requires either installing `tensorflow>=2.15` or running `train-disease.ps1` (`ml/disease_detection/train.py`).
   - **Confidence Filtering**: Checks `best < 0.60`, normalized Shannon entropy `> 0.65`, and crop-filter probability mass `< 0.30`.
2. **Symptom Triage (`POST /api/health/symptoms`)**:
   - Always available (rule-based KB: `symptoms.json` + `symptoms_i18n.json`), matching English, Hindi, and Telugu keywords for possible nutrient deficiencies or pest/disease causes (clearly labeled as preliminary triage, not lab diagnosis).

---

## 3.7 Fertilizer Advisory & Soil Nutrient Intelligence (`/fertilizer`)
**Files**: `FertilizerEvaluation.jsx`, `fertilizer_service.py`, `backend/app/services/fertilizer/*.py`, `regional_rdf_kb.json`, `fertilizers.json`.

Two tabs operate cleanly:
1. **Tab 1 — ICAR / SAU Dosage & Split Schedule (`POST /api/fertilizer/recommend`)**:
   - **Soil Report Upload (`POST /api/fertilizer/parse-report`)**: Extracts N, P, K, pH, EC, OC, S, Zn, B, date, and method from TXT/CSV/JSON/text-PDF reports with **strict physiological bounds** and **mandatory farmer confirmation (`requires_user_confirmation=True`)**. For PNG/JPG images, returns `ocr_unavailable` honestly.
   - **Regional RDF Resolution (`knowledge.py`)**: Matches `(crop, state, season, irrigation, cultivation_method)` across 28 profiles in `regional_rdf_kb.json` (Telangana Rice Kharif/Rabi/DSR, Telangana Maize/Cotton/Groundnut/Pigeonpea/Chilli/Turmeric, Punjab Rice/Wheat, All-India baselines, etc.). All profiles are labeled `Source-linked` (`primary_table_inspected: false`) and fallback to `crop_agronomy_kb.json` is labeled `Provisional`.
   - **SHC Adjustment Policy**: By default, retains verified/source-linked baseline RDF and reports SHC `Low`/`Medium`/`High` status separately — **does NOT silently apply a universal ±25% rule**. An opt-in `apply_advisory_shc_band` flag (downgrading evidence to `Provisional`) or explicit `custom_target_npk_ha` allows testing adjusted targets like `150:60:50`.
   - **Elemental P/K vs Oxide P₂O₅/K₂O**: Distinguishes `elemental_p_kg_ha` / `elemental_k_kg_ha` from `p2o5_kg_ha` / `k2o_kg_ha` using factors `2.291` and `1.205` to prevent double conversion, flagging `"unspecified"` units if omitted.
   - **INM Credits (`inm.py`)**: Separates total nutrient content in FYM, vermicompost, compost, green manure, and crop residue from **1st-season mineralizable credits**, capped at 50% substitution.
   - **Carrier Matching & Cost Optimization (`matching.py`)**: Computes up to 3 plans (**DAP+Urea+MOP**, **SSP+Urea+MOP**, **NPK 20-20-0-13+Urea+MOP** where N ≥ P₂O₅), deducting DAP's 18% N or 20-20-0-13's 20% N before sizing Urea, reporting S & Ca credits, signed `surplus_or_deficit_kg_ha`, `application_suitability`, and strictly separating **exact field kg** from **whole bags to purchase** (configurable bag sizes defaulting to 45 kg Urea, 50 kg DAP/MOP/SSP/Complex) and **unused kg**.
   - **Stage Tracking (`scheduler.py`)**: Reconciles stage shares to 100%, computes calendar dates + `days_since_planting`, labels `Completed`, `Overdue`, `Due Now`, `Upcoming`, or `Planned (date unknown)`, and subtracts completed stages from remaining seasonal nutrients/bags.
   - **Conditional Soil & Weather Advisories**: pH, EC, OC, S/Zn/B/Fe/Mn/Cu checks + conditional transplanted-rice water drainage advice + 16-day Open-Meteo timing warnings (never altering seasonal RDF).
2. **Tab 2 — Check Commercial Fertilizer Match (`POST /api/fertilizer/evaluate`)**:
   - Evaluates a farmer's chosen bag (e.g., MOP, DAP, Urea, or custom NPK%) against crop nutrient ranges (`crop_profile.json`) returning `suitable`, `potentially_suitable`, `unsuitable`, or `cannot_evaluate`, plus an alternative suggestion.

---

## 3.8–3.10 Economics, Profit Prediction (`/profit`), and Government Schemes (`/schemes`)
- **Profit Mode (`profit_service.py`, `prices.py`)**:
  - Uses `yield_service` + P10/P90 bounds (`tonnes` converted to `quintals = tonnes × 10`), excluding `Sugarcane` from auto-comparison and flagging long-duration crops & bale-measured Cotton.
  - Price resolution order: **User-entered price** -> **Live Agmarknet (`data.gov.in`, requires `DATA_GOV_API_KEY`)** -> **Imported Mandi CSV (`imported_mandi_prices.csv`)**. Official **CACP MSP (`msp_prices.json`)** is displayed separately with a non-guarantee disclaimer.
  - Supports **9 itemized cost categories** (`seeds`, `fertilizers`, `pesticides`, `labour`, `irrigation`, `machinery`, `harvesting`, `transportation`, `other`) or flat per-acre/ha cost, computing Net Profit, Break-even Price, Break-even Yield, ROI %, and Best/Base/Worst scenarios.
- **Government Schemes (`schemes_service.py`, `schemes_india.json`)**:
  - Curated Central & State schemes (e.g. PM-KISAN, PMFBY with crop/season premium rate logic 1.5%–5%, MSP awareness, PMKSY-PDMC, state schemes like Telangana Rythu Bharosa / schemes in `schemes_india.json`). Filters by state, district, crop, season, landholding, and irrigation category, showing documents, portal URLs, and last-verified dates. **Does not submit applications directly.**

---

## 3.11–3.14 Workspace: Data Coverage (`/data-coverage`), History (`/history`), Voice Assistant, Bot & About (`/about`)
- **Data Coverage (`/data-coverage`)**: Audits 36 States/UTs and 779 districts across four reliability tiers (`Strong`: 607, `Moderate`: 48, `Limited`: 49, `Insufficient`: 75) and displays `data_sources_registry.json`. Currently `districts_with_soil_data: 0` because `district_soil.csv` requires importing official SHC CSVs.
- **History (`/history`)**: Reads SQLite (`geoyield.db`) across 5 history tables (`crop_recommendations`, `yield_predictions`, `health_analyses`, `fertilizer_evaluations`, `profit_comparisons`) with table/card views and CSV download (`DataTable.jsx`).
- **Voice Assistant (`VoiceAssistant.jsx`, `backend/app/services/assistant/`)**: Hybrid NLU supporting English, Telugu, Hindi, and code-mixed Tenglish/Hinglish. Uses optional OpenAI/Gemini LLM (`llm_provider.py` if env keys are set) with full offline deterministic fallback (`nlu.py` + `knowledge_qa.py`), multi-turn slot memory (`context_store.py`), multi-intent actions, Web Speech API STT / optional Whisper `/api/assistant/transcribe`, and Browser TTS / `gTTS` `/api/tts`.
- **WhatsApp/SMS Bot (`bot_service.py`, `routes/upgrade.py`)**: Twilio webhook `/api/bot/twilio` (with HMAC-SHA1 signature verification when `TWILIO_AUTH_TOKEN` + `BOT_PUBLIC_URL` are configured) and `/api/bot/message`.
- **About (`/about`)**: Displays Team Vibe_coders, GRIET, AAROHAN 2.0, stack, and references.
