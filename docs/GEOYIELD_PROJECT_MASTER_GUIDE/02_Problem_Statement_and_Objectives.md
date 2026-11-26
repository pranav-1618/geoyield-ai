# 02. Problem Statement, Proposed Solution, Objectives & End-to-End Walkthrough

## 2.1 The Agricultural Problems Addressed

1. **Blind Crop Selection**: Farmers frequently pick crops based on neighbor trends rather than matching crop thermal, rainfall, pH, salinity (EC), and soil texture constraints. For example, sowing a high-water crop like paddy on rainfed sandy loam or high-salinity soil leads to severe yield loss.
2. **Fragmented Information Silos**: Soil Health Cards give lab numbers (`kg/ha` N, P, K, pH, EC); IMD/Open-Meteo give weather; DES publishes historical yields; ICAR/SAUs publish fertilizer Package-of-Practices; Agmarknet publishes daily prices; government portals list schemes. A smallholder farmer cannot synthesize six separate portals manually.
3. **Fertilizer Mismanagement & Nutrient Confusion**:
   - Mixing up elemental **P / K** on Soil Health Cards with oxide **P₂O₅ / K₂O** on fertilizer bags.
   - Forgetting to deduct **DAP's 18% Nitrogen** before buying **Urea**, causing excessive Urea expenditure, lodging, and pest susceptibility.
   - Applying seasonal full-dose schedules even after Basal application is already completed.
   - Applying high-analysis DAP without Sulphur on oilseeds/pulses or S-deficient soils where **SSP** is superior.
4. **Opaque "Black-Box" ML Predictions**: Academic ML projects often report ~99% accuracy on clean public datasets (`Crop_recommendation.csv`, 2,200 rows) without warning that those datasets lack Indian districts, seasons, or soil textures — misleading users into treating synthetic probabilities as guaranteed farm outcomes.
5. **Unrealistic Profit Expectations**: Farmers are often quoted best-case yield × peak price without subtracting itemized input costs (seeds, fertilizer, labour, irrigation, transport) or seeing downside P10 risk.

---

## 2.2 Proposed Solution Architecture

GeoYield AI solves these problems through a **modular, evidence-transparent agricultural decision pipeline**:

1. **Canonical Location Grounding**: Resolves State, District (including pre-bifurcation names like Andhra Pradesh → Telangana), Sub-district/Mandal, or Farm GPS coordinates.
2. **Coordinate-Verified Climate Enrichment**: Queries NASA POWER (long-term seasonal normals) and Open-Meteo (live 24h/30d + 16-day forecast), checking returned grid coordinates via Haversine distance.
3. **Dual Crop Evaluation**: Computes calibrated ML probabilities independently of ICAR/FAO continuous trapezoidal agronomic suitability scoring, separating Annual vs Perennial Orchard crops.
4. **Pan-India Yield + Risk Bounds**: Predicts `tonnes/ha` & `tonnes/acre` using `HistGradientBoostingRegressor` plus P10/P90 quantile bounds trained on 335,436 clean DES records.
5. **Audited Fertilizer Intelligence**: Maps crop + state + season + irrigation + cultivation method against `regional_rdf_kb.json`, separates baseline RDF from soil-test ratings, computes INM credits, generates DAP vs SSP vs Complex carrier plans, separates field dose from whole-bag purchase, and tracks completed vs overdue crop stages.
6. **Economic Risk & Scheme Alignment**: Links yield bounds with mandi/typed prices + itemized costs + CACP MSP benchmarks, and surfaces applicable State/Central schemes.

---

## 2.3 Objectives and Scope

### Primary Objectives
1. Build an integrated crop recommendation, yield prediction, crop health screening, and fertilizer advisory web platform tailored to Indian agriculture (with deep Telangana support and Pan-India administrative reach).
2. Prevent misleading AI outputs by separating statistical ML confidence from agronomic rules, validating inputs for Out-of-Distribution (OOD) shift, and preserving honest uncertainty bounds.
3. Support multilingual farmer interaction (English, Hindi, Telugu) across UI, backend messages, SMS/WhatsApp prototype, and conversational voice assistant.

### Secondary Objectives
1. Provide transparent district-level data coverage audits (`/data-coverage`) so users know where historical records are strong vs missing.
2. Persist user runs and real-world accuracy feedback (`Was this right?`) in SQLite (`/history`) for future empirical validation.
3. Support cost optimization and Best/Base/Worst profitability comparisons (`/profit`).

### Current Implemented Scope vs Intended Future Scope vs Actual Limitations

| Dimension | Currently Implemented in Repo | Intended Future Scope (`ROADMAP.md` / Architecture) | Actual Verified Limitations |
|---|---|---|---|
| **Geography** | 28 States + 8 UTs, 779 Districts, 6,920 Sub-districts (`india_geography.json`) | Village-level GIS polygons & live SLUSI soil shapefiles | Village field is free-text only; ~75 districts show Insufficient historical DES data |
| **Crop Recommendation** | 22-class Calibrated RF + 35-crop ICAR/FAO agronomic KB (`crop_agronomy_kb.json`) | Train ML directly on linked farm-level SHC + multi-year yield + weather data | Underlying ML training file (`Crop_recommendation.csv`) is synthetic & lacks state/season/soil texture |
| **Yield Prediction** | `HistGradientBoostingRegressor` + P10/P90 quantiles across 120 crops, 35 states, 710 districts | Dynamic seasonal weather-coupled yield forecasting | Historical DES dataset ends at 2020 (`latest_full_year: 2019` for full-year cutoff); weather is not a feature inside `yield_model.joblib` |
| **Crop Health** | 28-class `disease_model.keras` + `features.py` trainer + trilingual symptom matcher | Field-captured Indian crop imagery beyond PlantVillage lab backgrounds | `tensorflow` is commented out in `requirements.txt`; without TF or `disease_model.joblib`, image endpoint returns HTTP 503 |
| **Fertilizer** | 28 regional RDF profiles, 15 FCO products, INM, DAP/SSP/Complex matching, bag math, stage tracker, text/CSV SHC parser | Exact primary SAU table audit + crop-specific STCR regression equations + OCR for scanned SHC images | All 28 RDF profiles are `Source-linked` (`primary_table_inspected: false`); image OCR is unavailable |
| **Market & Schemes** | CACP MSP JSON + Agmarknet API/CSV + typed prices + curated Central/State schemes JSON | Automated authenticated IMD/eNAM/SHC portal sync & live scheme scraping | Live Agmarknet requires `DATA_GOV_API_KEY`; `imported_mandi_prices.csv` is optional; scheme portal application is external links only |

---

## 2.4 Complete End-to-End Illustrative Walkthrough (Telangana Example)

> **IMPORTANT LABEL**: All farm numbers below are **illustrative example inputs** crafted to trace the exact verified code paths—never represented as real measurements from an actual field test.

### Scenario: Farmer in Karimnagar District, Telangana (Kharif Season, 2 Acres)

1. **Step 1 — Location & Farm Setup (`/crop-recommendation`)**
   - Farmer selects **State**: `Telangana`, **District**: `Karimnagar`, **Season**: `Kharif`, **Soil Type**: `Black soil (Regur)`, **Irrigation**: `Irrigated`.
   - Enters **Illustrative Soil Health Card (SHC) values**: `N = 180 kg/ha` (Low), `P = 16 kg/ha` (Medium), `K = 100 kg/ha` (Low), `pH = 7.2`, `EC = 0.45 dS/m`, `OC = 0.60%`.
   - Clicks **Use Live Weather** -> `climate_service.get_climate_intelligence("Telangana", "Karimnagar", "Kharif")` queries NASA POWER climatology normals + Open-Meteo forecast for Karimnagar's verified LGD centroid (`18.4386°N, 79.1288°E`).
   - Backend separates **Historical Kharif normal** (used by `agronomic_rules.py` for seasonal rainfall checks) from **Observed 30d rainfall** and **16-day forecast**, while mapping SHC `kg/ha` via `soil_service` into the ML benchmark scale for `crop_recommendation.joblib`.
   - **Output**:
     - Annual seasonal pathway highlights feasible crops (e.g., **Rice**, **Maize**, **Cotton**) with `model_probability`, transparent `agronomic_suitability` breakdown (Soil pH/Salinity/Texture 25%, Temperature 25%, Seasonal Rainfall/Water 25%, Season/Sowing 15%, Nutrients/OC 10%), and DES historical evidence for Karimnagar.
     - Perennial crops (e.g., **Mango**) are shown strictly in the separate **Perennial Orchard Pathway**, never ranked as single-season Kharif crops.

2. **Step 2 — Yield & Profit Check (`/yield-prediction` → `/profit`)**
   - Selecting `Telangana`, `Karimnagar`, `Kharif`, `Rice`, `2 acres` (`0.809 ha`):
   - `yield_service.predict()` runs `HistGradientBoostingRegressor` + P10/P90 quantiles (`tonnes/ha` converted cleanly via `1 ha = 2.47105 acres` to `tonnes/acre`) and attaches Karimnagar DES historical yield averages.
   - Moving to **Profit Mode (`/profit`)**: Farmer enters expected mandi price (e.g., `₹2,300/quintal`) and itemized costs (seeds, fertilizers, labour, irrigation, harvesting, transport). Platform shows CACP MSP benchmark alongside separate **Worst / Base / Best** net profit scenarios, **break-even price (₹/qtl)**, and **ROI %**.

3. **Step 3 — Precision Fertilizer Plan (`/fertilizer`)**
   - Selecting `Rice`, `Telangana`, `Karimnagar`, `Kharif`, `Transplanted`, `Irrigated`, `2 acres`, and entering SHC ratings (`N=Low`, `P=Medium`, `K=Low`, `pH=7.2`, `EC=0.45`, `OC=0.60`):
   - Engine resolves `rice_tg_transplanted_kharif` (`120:60:40 kg/ha` baseline RDF, marked `Source-linked` to PJTSAU). Because no crop-specific STCR equation is loaded, **baseline `120:60:40` is retained** by default (no silent ±25% inflation), while SHC status is clearly shown.
   - **Carrier Math (`DAP 18-46-0` + `Urea 46-0-0` + `MOP 0-0-60` for `0.809 ha` = 2 acres)**:
     - Required P₂O₅ = `60 × 0.8094 = 48.56 kg` -> `DAP = 48.56 / 0.46 = 105.6 kg` exact (`3 bags` of 50 kg = `150 kg` purchased, `44.4 kg` unused).
     - DAP supplies `105.6 × 0.18 = 19.0 kg N`, deducted before Urea sizing!
     - Remaining N = `(120 × 0.8094) - 19.0 = 78.1 kg` -> `Urea = 78.1 / 0.46 = 169.8 kg` exact (`4 bags` of 45 kg = `180 kg` purchased, `10.2 kg` unused).
     - Potash K₂O = `40 × 0.8094 = 32.4 kg` -> `MOP = 32.4 / 0.60 = 54.0 kg` exact (`2 bags` of 50 kg = `100 kg` purchased, `46.0 kg` unused).
   - **Stage Split**: 33% N / 100% P / 50% K at **Basal (0 DAT)**, 33% N at **Active Tillering (20–25 DAT)**, 34% N / 50% K at **Panicle Initiation (40–45 DAT)** — with checkboxes to mark Basal completed so DAP is never double-applied.
