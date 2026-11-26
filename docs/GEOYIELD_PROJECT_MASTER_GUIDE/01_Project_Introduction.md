# 01. Project Introduction — Understanding GeoYield AI from Zero

## 1.1 What Does the Name "GeoYield AI" Mean?

The name **GeoYield AI** combines three pillars implemented directly in the platform:

1. **Geo (Geospatial & Administrative Intelligence)**: Grounding agricultural decisions in exact Indian geography — all **28 States and 8 Union Territories**, **779 official LGD/Gazette districts**, **6,920 sub-districts/mandals/tehsils**, district centroid coordinates, optional farm GPS (`latitude`, `longitude`), and coordinate-verified climate grids.
2. **Yield (Crop Productivity & Profitability)**: Predicting district- and season-conditioned **crop yield** (`tonnes/hectare` and `tonnes/acre`), evaluating **soil-crop-climate fit**, calculating **exact fertilizer schedules**, and projecting **gross income, break-even price, and net profit scenarios**.
3. **AI (Machine Learning, Deep Learning & Decision Logic)**: Combining trained scikit-learn classifiers (`RandomForestClassifier` calibrated with `CalibratedClassifierCV`), quantile gradient boosting regressors (`HistGradientBoostingRegressor`), leaf-image classification (`MobileNetV2` Keras CNN / optional scikit-learn image pipeline), rule-based agronomic validation, and a multilingual conversational voice assistant (**English, हिन्दी, తెలుగు**).

**Tagline:** *Smart Farming. Better Yield.*

---

## 1.2 Core Concepts Explained for Beginners

### What is Precision Agriculture & Smart Farming?
- **Traditional farming decision-making** often treats all fields in a village identically ("everyone is sowing cotton or applying two bags of DAP + two bags of Urea").
- **Precision agriculture** adjusts crop selection, fertilizer dosage, and management timing to the **specific field's soil nutrients (N, P, K, pH, EC, OC), irrigation availability, local climate normals, and crop growth stage**.
- **Smart farming** extends precision agriculture with digital tools: automated weather APIs, historical government yield records, mobile/voice interfaces in local languages, and structured decision logs.

### What is Agricultural Intelligence?
Agricultural intelligence is the synthesis of four distinct evidence streams into actionable, non-contradictory farm advisories:
1. **Pedological (Soil) evidence**: Soil Health Card lab tests (N, P, K, pH, EC, OC, S, Zn, B) or regional soil ratings.
2. **Meteorological (Climate & Weather) evidence**: Multi-decade seasonal climatology (NASA POWER) + live 24h/30d conditions + 16-day forecasts (Open-Meteo).
3. **Agronomic knowledge**: ICAR and State Agricultural University (SAU) crop tolerances, sowing windows, split-fertilizer percentages, and organic nutrient credits.
4. **Economic & Policy context**: Historical DES yields, AGMARKNET mandi prices, CACP Minimum Support Prices (MSP), and Central/State farmer schemes.

### Relationship Between AI, ML, Data Science, GIS, and Agriculture in GeoYield AI

| Discipline | Simple Definition | Actual Implementation in GeoYield AI |
|---|---|---|
| **Artificial Intelligence (AI)** | Systems that perceive inputs and reason toward decisions | Combines ML predictions, ICAR rule validation, symptom triage, and multilingual NLP voice dialogue |
| **Machine Learning (ML)** | Algorithms that learn statistical patterns from data instead of hard-coded `if/else` alone | 22-crop `CalibratedClassifierCV(RandomForest)` classifier (`crop_recommendation.joblib`) + `HistGradientBoostingRegressor` yield & quantile interval models (`yield_model.joblib`) |
| **Deep Learning / CV** | Neural networks trained directly on raw pixel grids | Fine-tuned Keras `MobileNetV2` leaf-disease classifier (`disease_model.keras`) across 28 classes |
| **Data Science** | Cleaning, auditing, validating, and uniting messy real-world datasets | `build_unified_dataset.py` unifying 353,282 DES records, LGD district canonicalization, pre-bifurcation remapping, OOD detection, calibration metrics |
| **GIS / Geospatial** | Location coordinates, boundaries, centroids, and spatial distance verification | `india_geography.json`, `geo_service.py` Haversine coordinate checks (`tolerance_km`), Leaflet map (`YieldMap.jsx`) |

---

## 1.3 What Exactly Does GeoYield AI Do?

GeoYield AI is a full-stack web application (**React 18 + Vite** frontend, **FastAPI + SQLite + Scikit-learn/XGBoost** backend) structured into four functional domains:

1. **Command & Maps**:
   - **Overview (`/`)**: Landing page introducing the workflow and telemetry preview.
   - **Dashboard (`/dashboard`)**: Live backend model/history/feedback telemetry combined with interactive Leaflet map and Recharts benchmark charts.
2. **AI Decision Engines**:
   - **Crop Recommendation (`/crop-recommendation`)**: Dual-engine decision system pairing a 22-crop ML classifier with a continuous ICAR/FAO agronomic scoring engine, separating **Seasonal Annual Crops** from **Perennial Orchard Crops**, plus DES regional crops outside the 22 ML classes.
   - **Yield Prediction (`/yield-prediction`)**: Pan-India yield regression predicting point yield + 10th–90th percentile interval (`tonnes/acre` and `tonnes/hectare`) backed by 353,282 unified government records.
   - **Crop Health (`/crop-health`)**: Leaf photo classification (when TensorFlow/joblib disease model is active) + trilingual symptom-based triage (`symptoms.json` + `symptoms_i18n.json`).
   - **Fertilizer (`/fertilizer`)**: Audited ICAR/SAU Nutrient Intelligence Engine + FCO commercial fertilizer suitability check, soil report upload parser, INM organic credits, DAP/SSP/Complex comparison, bag math, stage completion tracking, and weather-aware timing.
3. **Economics & Policy**:
   - **Profit (`/profit`)**: Connects yield predictions + P10/P90 bounds with typed, imported, or live Agmarknet prices, itemized cultivation costs, CACP MSP benchmarks, and Best/Base/Worst scenarios.
   - **Govt. Schemes (`/schemes`)**: Filterable Pan-India & Telangana/State agricultural scheme directory with official portal links and last-verified dates.
4. **Workspace & Assistant**:
   - **Data Coverage (`/data-coverage`)**: District-by-district dataset transparency explorer (`Strong`, `Moderate`, `Limited`, `Insufficient`).
   - **History (`/history`)**: SQLite audit log of analyses across modules with CSV export and inspection.
   - **About (`/about`)**: Team Vibe_coders, AAROHAN 2.0, tech stack, and references.
   - **Universal Voice Assistant**: Floating multilingual (EN/TE/HI) natural-language assistant supporting multi-slot extraction, follow-up questions, navigation, form filling, result reading, and agricultural Q&A.

---

## 1.4 Intended Users and How It Differs from a Static Farming Website

- **Intended Users**: Small and marginal farmers (directly or via KVK/CSC/Rythu Vedika extension staff), agri-advisory volunteers, and student/research evaluators inspecting transparent decision support.
- **How it differs from a traditional farming blog/website**:
  1. **Interactive & parameterized**: Calculations adapt dynamically to farm area (`acres`/`hectares`), irrigation regime, cultivation method, soil test values, and district climate.
  2. **Multi-language actionability**: Full UI, backend explanations, and voice interaction in English, Hindi, and Telugu.
  3. **Explicit uncertainty & honesty**: Unlike sites that hide missing data or invent certainty, GeoYield AI separates ML probability from agronomic suitability, surfaces OOD warnings, distinguishes baseline RDF from unverified adjustments, and marks provisional/unverified items explicitly.
  4. **Auditability**: Every run can be inspected in SQLite History, exported to CSV, and verified against source provenance (`data_sources_registry.json`, `regional_rdf_kb.json`).
