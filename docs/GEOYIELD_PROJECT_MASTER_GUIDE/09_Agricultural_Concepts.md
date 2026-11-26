# 09. Essential Agricultural Knowledge for Defending GeoYield AI

## 9.1 Indian Soil Types (`frontend/src/data/locations.js`, `soil_service.py`)

| Soil Type | Agronomic Characteristics | Crops Commonly Suited | GeoYield AI Usage |
|---|---|---|---|
| **Black Soil (Regur / Vertisol)** | High clay, swells when wet, cracks when dry, high moisture retention & Ca/Mg/K, often alkaline (`pH ~7.5`) | Cotton, Soybean, Jowar, Chickpea, Pigeonpea, Irrigated Paddy (with drainage) | Mapped in legacy `soil_service.py` fallback (`N:low, P:low, K:high, ph:7.5`) + checked in `agronomic_rules.py` `soil_textures` |
| **Red Soil (Alfisol)** | Loamy-to-sandy, iron-rich, porous/well-drained, often lower N, P, K & slightly acidic (`pH ~6.0`) | Groundnut, Ragi, Maize, Pulses, Castor, Vegetables | Legacy proxy (`N:low, P:low, K:low, ph:6.0`) + texture check |
| **Alluvial Soil** | Fertile riverine/delta silt-loam, good structure (`pH ~7.0`) | Rice, Wheat, Sugarcane, Maize, Banana | Legacy proxy + texture check |
| **Sandy / Loamy / Clay / Laterite** | Range from fast-draining (sandy, high leaching) to heavy poorly drained (clay) or acidic leached (laterite, `pH ~5.5`) | Sandy: Groundnut/Bajra/Watermelon; Loamy: most crops; Laterite: Coffee/Cashew/Tapioca | Checked in `agronomic_rules.py`; sandy + irrigated triggers split-N leaching warning in `soil_intelligence.py` |

> **Important Distinction**: GeoYield AI uses `soil_type` for texture/drainage compatibility in `agronomic_rules.py` and *only* as a clearly labeled ML proxy (`soil_type_proxy`) when a farmer says "I don't know my soil values" — never pretending a soil type equals a lab SHC measurement!

---

## 9.2 Soil Chemistry Parameters & Official SHC Thresholds (`soil_service.py`, `soil_intelligence.py`)

| Parameter | Official SHC / ICAR Thresholds Implemented | Why It Matters Agronomically | Impact in GeoYield AI |
|---|---|---|---|
| **Soil pH** | Optimal most crops: `6.0–7.5` (`1:2.5`); Acidic `<5.5`; Alkaline/Sodic `>8.2` | Controls solubility & lock-up: low pH locks P with Al/Fe; high pH precipitates P with Ca and increases Urea ammonia volatilization | Continuous crop-specific `ph_range` check + hard failure outside survival bounds + acidic/alkaline interaction warnings (no invented lime/gypsum tonnage) |
| **EC (Electrical Conductivity)** | Normal `<1.0 dS/m`; Critical `2.0`; Saline `>4.0` (plus crop-specific `ec_max_dsm`) | High soluble salts create osmotic stress blocking root water/nutrient uptake | Exceeding `ec_max_dsm` triggers salinity interaction warning (split high-salt-index MOP/fertilizers) or hard failure |
| **Organic Carbon (OC %)** | Low `<0.50%`, Medium `0.50–0.75%`, High `>0.75%` | Measures soil organic matter, cation exchange capacity (CEC), and microbial N buffering | Contributes to Soil Nutrients score (`crop_agronomy_kb`) & triggers FYM/compost advisory in `soil_intelligence.py` |
| **Available N (kg/ha)** | Low `<280`, Medium `280–560`, High `>560` | Chlorophyll, vegetative vigor, protein synthesis | SHC rating (`rate_shc_nutrient`) + RDF comparisons |
| **Available P (kg/ha)** | Low `<10`, Medium `10–25`, High `>25` *(elemental P)* | Root development, energy transfer (ATP), early establishment | Converted carefully between elemental **P** and oxide **P₂O₅** (`× 2.291`) |
| **Available K (kg/ha)** | Low `<120`, Medium `120–280`, High `>280` *(elemental K)* | Stomatal water regulation, grain filling, stalk strength, disease tolerance | Converted carefully between elemental **K** and oxide **K₂O** (`× 1.205`) |
| **Secondary & Micronutrients (ppm)** | Critical limits in `soil_intelligence.py`: **S** `<10.0`, **Zn** `<0.6` (DTPA), **B** `<0.5`, **Fe** `<4.5`, **Mn** `<2.0`, **Cu** `<0.2` | Even if NPK is full, Zn deficiency ("khaira" in rice) or S deficiency (oilseeds/pulses) bottlenecks yield | Flags deficiencies + automatically prefers Sulphur-supplying **SSP** over DAP when soil S is low |

---

## 9.3 Cropping Seasons & Water Regimes (Telangana & Pan-India Context)

- **Kharif (Monsoon, Jun–Oct)**: Warm, high humidity/monsoon rain. Telangana examples: Transplanted Rice, Cotton, Maize, Red Gram (Arhar/Tur), Soybean, Groundnut.
- **Rabi / Yasangi (Winter/Post-monsoon, Nov–Mar)**: Cooler nights, lower natural rainfall (relies on irrigation or conserved moisture). Examples: Wheat (North/Central India), Rabi Rice (Yasangi in Telangana), Chickpea (Bengal Gram), Mustard, Rabi Maize/Groundnut.
- **Summer / Zaid (Mar–May)**: Short-duration irrigated crops like Watermelon, Muskmelon, Green Gram, Sesame.
- **Perennials / Orchards (Whole Year+)**: Mango, Banana, Coconut, Pomegranate, Orange — evaluated on multi-year establishment suitability in a **separate pathway** from seasonal annual crops.
- **Irrigated vs Rainfed**: Rainfed crops cannot rely on 100% seasonal water satisfaction unless seasonal rainfall exceeds crop `r_min`; `fertilizer_service.py` also selects distinct irrigated vs rainfed RDF tables (e.g., Telangana Irrigated Cotton `120:60:60` vs Rainfed Cotton `90:45:45`).

---

## 9.4 Fertilizer Management & Economics Concepts

- **RDF (Recommended Dose of Fertilizer)**: Crop-, region-, season-, and irrigation-specific seasonal N–P₂O₅–K₂O requirement (`kg/ha`). Different crops have vastly different demands (e.g. Telangana Maize `180:60:50` vs Groundnut legume `20:40:50` vs Punjab Wheat `125:62.5:30`).
- **DAP vs SSP vs Complex Carriers**:
  - **Urea (46-0-0, 45 kg bag)**: Pure N (`46%`), split into 2–4 applications to minimize leaching/volatilization.
  - **DAP (18-46-0, 50 kg bag)**: High-analysis P (`46% P₂O₅`) + **18% starter N** (which MUST be deducted from Urea). Never mix directly with Zinc Sulphate.
  - **SSP (0-16-0, 50 kg bag)**: Supplies `16% P₂O₅` + **`11% Sulphur` + `18% Calcium`**, `0% N`. Preferred for oilseeds (Groundnut, Soybean), pulses, and S-deficient soils.
  - **MOP (0-0-60, 50 kg bag)**: `60% K₂O`, applied basally and/or at Panicle Initiation.
  - **NPK 20-20-0-13**: Supplies balanced N, P₂O₅, and `13% S`; unsuitable if `P₂O₅ > N` target (would over-apply N on legumes).
- **INM (Integrated Nutrient Management)**: Combines organic manures (FYM, Vermicompost, Green Manure) + biofertilizers (`Rhizobium`, `Azospirillum`, `PSB`) with chemical fertilizers. Only **1st-season mineralizable nutrient fractions** (capped at 50%) are credited against chemical RDF to avoid starving early crop vigor.
- **Yield, Production & Market Economics**: `Income = Production (qtl) × Mandi Price (₹/qtl)`; `Net Profit = Income − Total Itemized Costs`. CACP **MSP** is a policy benchmark for 22+2 mandated crops, NOT a guaranteed farmgate selling price unless procurement centers buy the farmer's FAQ-grade produce.
