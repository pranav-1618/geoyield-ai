# 06. Complete Dataset & Data Provenance Guide

Every dataset and knowledge file in `backend/ml/datasets/` and `backend/app/data/` was directly inspected (`data_sources_registry.json`, `data_coverage_report.json`, CSV headers/line counts).

---

## 6.1 Summary Inventory of Bundled Datasets

| Dataset / File | Location | Provider / Origin | Verified Row / Entry Count | Purpose in GeoYield AI | Data Type & Caveats |
|---|---|---|---|---|---|
| `Crop_recommendation.csv` | `backend/ml/datasets/Crop_recommendation.csv` | Public Agronomic Benchmark | **2,200 rows**, 8 columns (`N, P, K, temperature, humidity, ph, rainfall, label`), 22 crops × 100 rows | Trains `crop_recommendation.joblib` | **Synthetic/clean benchmark** — lacks state, district, season, soil texture, EC, OC |
| `crop_production.csv` | `backend/ml/datasets/crop_production.csv` | MoAFW / DES Open Data | **~246,091 rows**, 7 columns (`State_Name, District_Name, Crop_Year, Season, Crop, Area, Production`) | Legacy raw source merged into unified APY | Ends ~2015; uses pre-bifurcation district names |
| `india_agriculture_crop_production.csv` | `backend/ml/datasets/india_agriculture_crop_production.csv` | DES / data.gov.in (1997–98 to 2020–21) | **~345,260 rows**, 10 columns (`Area Units`, `Production Units`, `Yield`) | Primary raw source merged into unified APY | Contains mixed units (`Bales` for cotton/jute, `Nuts` for coconut) |
| `unified_india_apy.csv` | `backend/ml/datasets/unified_india_apy.csv` | Built by `ml/datasets/build_unified_dataset.py` | **353,282 rows**, 17 columns (`country, state, district, district_lgd_code, lat, lng, crop_year, season, crop, area, area_unit, production, production_unit, yield_t_per_ha, source_id, source_url, observation_type`) | Trains `yield_model.joblib` (`335,436` clean Tonnes/Ha rows) + populates `district_crop_stats.json` & DES geographic evaluation | Real government aggregates (`1997–2020`); lacks farm soil NPK, seed variety, and weather |
| `yield_dataset.csv` | `data/processed/yield_dataset.csv` | Legacy processed file | Checked in directory listing | Not loaded at runtime (yield model trains from `unified_india_apy.csv`) | Kept from earlier workflow |
| `india_geography.json` | `backend/app/data/india_geography.json` | LGD (`lgdirectory.gov.in`) + Open Admin Data (`ml/geo/raw/*`) | **28 States + 8 UTs = 36**, **779 districts**, **6,920 sub-districts** | Canonical geography resolution, LGD codes, centroids, aliases, pre-bifurcation remapping | Villages excluded to avoid bloat; brand-new districts allow optional text entry |
| `district_crop_stats.json` | `backend/app/data/district_crop_stats.json` | Aggregated from `unified_india_apy.csv` | Covers **35 states/UTs**, **704 districts**, **126 unique crops** | Powers "Crops commonly grown in my area", profit candidates, historical DES yield evidence | Historical area/production summary only; not forward suitability guarantee |
| `data_coverage_report.json` | `backend/app/data/data_coverage_report.json` | Generated coverage audit | **779 districts** (`Strong: 607`, `Moderate: 48`, `Limited: 49`, `Insufficient: 75`, `Soil SHC imported: 0`) | Powers `/data-coverage` & confidence adjustments | `districts_with_soil_data` is **0** until SHC CSVs are imported |
| `district_soil.csv` | `backend/app/data/district_soil.csv` | Importer target (`ml/soil_data/import_shc.py`) | **0 data rows** (header template only) | Optional district SHC fallback when farmer doesn't know soil values | Empty by default because `soilhealth.dac.gov.in` blocks bulk scraping |
| `crop_agronomy_kb.json` | `backend/app/data/crop_agronomy_kb.json` | Curated ICAR/FAO/SAU KB | **35 crops** (`ph_range`, `ec_max_dsm`, `temp_range_c`, `rainfall_seasonal_mm`, `seasons`, `sowing_months`, `soil_textures`, `orchard_profile`) | Powers `agronomic_rules.py` suitability scoring | Curated literature thresholds; must still be verified locally |
| `regional_rdf_kb.json` | `backend/app/data/regional_rdf_kb.json` | Curated SAU/ICAR Fertilizer RDF profiles | **28 profiles** (`v2.1.0-audited`) | Powers `/api/fertilizer/recommend` dosage & split schedules | All 28 marked **`Source-linked`** (`primary_table_inspected: false`) |
| `fertilizers.json` | `backend/app/data/fertilizers.json` | Fertilizer Control Order (FCO 1985) specs | **15 fertilizer products** (`v2.1.0-FCO`) | Powers carrier grade matching & bag sizes (45 kg Urea, 50 kg DAP/MOP/SSP/NPK) | Static product table |
| `msp_prices.json` | `backend/app/data/msp_prices.json` | CACP / MoAFW | Mandated MSP crops (`2024-25` to `2026-27` where present) | Benchmark policy reference in Profit Mode | Strictly labeled NOT a guaranteed market price |
| `schemes_india.json` | `backend/app/data/schemes_india.json` | Central & State Scheme Portals | Curated Central + State schemes with bilingual/trilingual text | Powers `/schemes` module | Dates/subsidy rates change periodically; users confirm on official portals |
| `symptoms.json` & `symptoms_i18n.json` | `backend/app/data/` | Curated extension symptoms KB | Common nutrient/pest/disease symptom rules (EN/HI/TE) | Powers `/health/symptoms` fallback | Rule-based screening, NOT lab pathology |
| `PlantVillage / Disease Image Dataset` | External (Colab training) | Used to train `disease_model.keras` | `32,619` train + `6,995` test images across **28 classes** (`disease_metrics.json`) | Trained the bundled `disease_model.keras` | Raw images are git-ignored / not stored in workspace |

---

## 6.2 Key Data Science Distinctions in GeoYield AI

1. **Structured vs Unstructured Data**:
   - *Structured*: Tabular CSVs (`unified_india_apy.csv`, `Crop_recommendation.csv`), relational SQLite tables, JSON schemas.
   - *Unstructured*: Uploaded leaf images (`.jpg`/`.png`), uploaded Soil Health Card text/PDF reports (`parse_soil_report()`), natural-language voice/chat transcripts, free-text symptom descriptions.
2. **Primary vs Secondary Data**:
   - *Primary (User-entered)*: Farm SHC values, GPS coordinates, local dealer fertilizer bag prices, local mandi prices, itemized cultivation costs, "Was this right?" actual harvest feedback.
   - *Secondary*: DES APY statistics, LGD boundaries, NASA POWER climatology, Open-Meteo forecasts, ICAR/SAU literature.
3. **Synthetic vs Real-World Data**:
   - **Synthetic Benchmark**: `Crop_recommendation.csv` (2,200 rows; 100 exact rows per crop with tight synthetic clusters -> 99.32% holdout F1).
   - **Real-World Government Aggregate**: `unified_india_apy.csv` (353,282 rows; messy units, pre-bifurcation states, outliers removed via IQR, missing newer districts).
4. **Data Leakage Prevention**:
   - In `ml/crop_recommendation/train.py`, `_build_des_geo_features()` computes `state-season` crop priors **strictly inside `tr_df`**, never touching `te_df`. Model selection happens strictly on training-fold CV metrics before touching `X_te` or `geo_te`.
   - In `ml/yield_prediction/train.py`, temporal holdout strictly trains on `crop_year < cutoff` (`2018`) and evaluates on `>= 2018`, plus a 20% unseen-district geographic holdout (`142` districts).
   - In `ml/disease_detection/train.py`, pre-split `train/val/test` directories or per-class `70/15/15` split happens **before** feature extraction and model fitting.
5. **What Remains Empty or Requires External Import**:
   - `district_soil.csv` has **0 soil records** (`record_count: 0` in registry) until a user/admin imports official SHC data via `ml/soil_data/import_shc.py`.
   - `imported_mandi_prices.csv` is optional and absent unless imported via `ml/importers/import_data.py`.
   - Disease raw image directory (`data/processed/disease`) is not bundled in the workspace (only trained `disease_model.keras`, `disease_classes.json`, `disease_metrics.json` are present).
