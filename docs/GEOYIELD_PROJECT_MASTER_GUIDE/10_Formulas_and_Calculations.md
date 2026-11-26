# 10. Exact Mathematical Formulas & Code-Extracted Calculations

Every formula below was extracted directly from source files in `backend/app/services/` and `backend/ml/`.

---

## 10.1 Land Area Conversion
- **Expression**:
  $$\text{Area (ha)} = \frac{\text{Area (acres)}}{2.47105}, \qquad \text{Area (acres)} = \text{Area (ha)} \times 2.47105$$
- **Code Location**: `fertilizer_service.py` (line 150–154), `matching.py` (`HA_TO_ACRE = 1 / 2.47105`), `yield_service.py` (`ACRES_PER_HECTARE = 2.47105`), `profit_service.py` (`ACRE_PER_HA = 2.47105`).
- **Worked Example**: `2.0 acres / 2.47105 = 0.8094 hectares` (displayed rounded to `0.809 ha`).

---

## 10.2 Nutrient Oxide ↔ Elemental Conversions (SHC vs RDF/Bags)
- **Expression**:
  $$P_2O_5 = P \times 2.291, \qquad P = \frac{P_2O_5}{2.291}$$
  $$K_2O = K \times 1.205, \qquad K = \frac{K_2O}{1.205}$$
- **Units**: `kg/ha` (or `kg/acre`).
- **Code Location**: `backend/app/services/fertilizer/knowledge.py` (`P_TO_P2O5 = 2.291`, `K_TO_K2O = 1.205`), `fertilizer_service.py` (lines 195–196).
- **Worked Example**: If a lab report states `P₂O₅ = 50 kg/ha` (`p_unit="p2o5_kg_ha"`), GeoYield converts `50 / 2.291 = 21.82 kg/ha` elemental P before checking SHC brackets (`10–25 kg/ha` → rated **Medium**, not falsely High!).

---

## 10.3 Commercial Fertilizer Quantities, DAP N-Credit & Whole-Bag Math
- **Code Location**: `backend/app/services/fertilizer/matching.py` (lines 23–46, 175–231).
- **Expressions (Plan A — DAP + Urea + MOP)**:
  1. $\text{DAP}_{\text{ha}} = \frac{P_2O_5^{\text{target}}}{0.46}$
  2. $\text{N}_{\text{from DAP}} = \text{DAP}_{\text{ha}} \times 0.18$ *(18% N credit deducted!)*
  3. $\text{Urea}_{\text{ha}} = \frac{\max(0,\; N^{\text{target}} - \text{N}_{\text{from DAP}})}{0.46}$
  4. $\text{MOP}_{\text{ha}} = \frac{K_2O^{\text{target}}}{0.60}$
- **Expressions (Plan B — SSP + Urea + MOP)**:
  $$\text{SSP}_{\text{ha}} = \frac{P_2O_5^{\text{target}}}{0.16}, \quad \text{Urea}_{\text{ha}} = \frac{N^{\text{target}}}{0.46}, \quad \text{S supplied} = \text{SSP}_{\text{ha}} \times 0.11, \quad \text{Ca supplied} = \text{SSP}_{\text{ha}} \times 0.18$$
- **Expressions (Whole-Bag Purchase vs Exact Application)**:
  $$\text{Exact Farm kg} = \text{round}(\text{Rate}_{\text{ha}} \times \text{Area}_{\text{ha}}, 1)$$
  $$\text{Bags to Purchase} = \left\lceil \frac{\text{Exact Farm kg}}{\text{BagSize}_{\text{kg}}} \right\rceil \quad (45\text{ kg Urea},\; 50\text{ kg DAP/MOP/SSP/NPK})$$
  $$\text{Purchased kg} = \text{Bags} \times \text{BagSize}_{\text{kg}}, \qquad \text{Unused Remainder kg} = \text{Purchased kg} - \text{Exact Farm kg}$$
- **Worked Example (Regression Fixture `150:60:50 kg/ha` on `1.0 ha`)**:
  - `DAP = 60 / 0.46 = 130.43 kg/ha` (`3 × 50 kg bags = 150 kg bought`, `19.6 kg left`).
  - `N from DAP = 130.43 × 0.18 = 23.48 kg N/ha`.
  - `Urea = (150 - 23.48) / 0.46 = 126.52 / 0.46 = 275.04 kg/ha` (`7 × 45 kg bags = 315 kg bought`, `40.0 kg left`).
  - `MOP = 50 / 0.60 = 83.33 kg/ha` (`2 × 50 kg bags = 100 kg bought`, `16.7 kg left`).

---

## 10.4 Integrated Nutrient Management (INM) 1st-Season Credits
- **Code Location**: `backend/app/services/fertilizer/inm.py` (lines 69–110).
- **Expression**:
  $$\text{Total Nutrient}_{\text{ha}} = \text{Qty}_{\text{t/ha}} \times \text{Content\%} \times 10$$
  $$\text{1st-Season Available} = \text{Total Nutrient}_{\text{ha}} \times f_{\text{avail}}$$
  $$\text{Credited Reduction} = \min\left(\text{1st-Season Available},\; 0.50 \times \text{Target}_{\text{ha}}\right)$$
- **Worked Example (`10 t/ha` well-rotted FYM on `120:60:40`)**:
  - FYM has `0.50% N, 0.25% P₂O₅, 0.50% K₂O`, availability fractions `(0.30, 0.50, 0.70)`.
  - Total content = `50 kg N, 25 kg P₂O₅, 50 kg K₂O`.
  - 1st-season available = `15 N, 12.5 P₂O₅, 35 K₂O`.
  - 50% cap on `40 K₂O` is `20.0`, so credited reduction = `15 N, 12.5 P₂O₅, 20.0 K₂O` → Chemical target = `105:47.5:20 kg/ha`.

---

## 10.5 Split Stage Reconciliation & Remaining Dose (`scheduler.py`)
- Stage `0..(n-2)` receive `round(Target * pct / 100, 1)`; final stage `(n-1)` receives `Target - sum_prior` so seasonal stage totals reconcile **exactly** to target without rounding drift.
- Checking `completed_stages` sums completed stage kg into `already_applied_kg_ha` and sets `remaining = Total - Applied`.

---

## 10.6 Agronomic Continuous Trapezoidal Suitability & Weighted Aggregation (`agronomic_rules.py`)
- **Trapezoidal Score (`_trapezoid_score(v, v_min, opt_lo, opt_hi, v_max)`)**:
  - Inside `[opt_lo, opt_hi]`: $100 - 12 \cdot \frac{|v - \text{opt\_mid}|}{\text{opt\_half}} \in [88, 100]$
  - Viable tails (`[v_min, opt_lo)` or `(opt_hi, v_max]`): linear in $[45, 88)$
  - Outside survival bounds (`< v_min` or `> v_max`): $\max(5, 25 - 20 \cdot \text{over\_ratio}) \in [5, 25)$
- **Consistent Weighted Score (Missing Data Neutral)**:
  $$\text{Evaluated Weight } W = \sum_{f \in \text{evaluated}} w_f, \qquad \text{Score} = \frac{\sum_{f \in \text{evaluated}} w_f \cdot s_f}{W}$$
  where weights are `soil=0.25, temp=0.25, water=0.25, season=0.15, nutrients=0.10`.
  If any `hard_failures` occur: $\text{Final Score} = \min(\text{Score}, 35.0)$.

---

## 10.7 Crop Recommendation Confidence & OOD Distance (`crop_service.py`)
- **RMS Standardized Z-Distance**:
  $$\text{RMS}_z = \sqrt{\frac{1}{7}\sum_{i=1}^{7} \left(\frac{x_i - \mu_i}{\sigma_i}\right)^2}, \qquad \text{OOD if } \text{RMS}_z > 2.6 \text{ or } x_i \notin [\min_i, \max_i]$$
- **Confidence Formula** (clipped to `[0.05, 0.95]`):
  $$\text{Conf} = 0.30\,\min(1.25 p_{\text{ML}}, 1) + 0.35\,\frac{S_{\text{agro}}}{100} + 0.15\,R_{\text{DES}} + 0.20\,\text{Completeness} - 0.15\,I_{\text{est}} - 0.25\,I_{\text{OOD}} - 0.10\,I_{\text{low\_cov}}$$
  Capped at `0.35` (`Low`) if `hard_failures` or `overall_provisional`.

---

## 10.8 Geospatial Distance, Climate Normals & Consecutive Dry Days (`geo_service.py`, `climate_service.py`)
- **Haversine Distance**: $d = 2 R \arcsin\!\sqrt{\sin^2(\Delta\phi/2) + \cos\phi_1 \cos\phi_2 \sin^2(\Delta\lambda/2)}$, $R = 6371\text{ km}$.
- **Monthly Rainfall from NASA POWER `PRECTOTCORR` (mm/day)**: $\text{Rain}_{\text{month}} = \text{PRECTOTCORR} \times \text{DaysInMonth}$.
- **IMD Rainy-Day Dry Spell**: Consecutive forecast days with `precipitation_sum < 2.5 mm/day` (`>=12` High, `>=7` Moderate, `<7` Low).

---

## 10.9 Yield Conversion, Economic Profit & Break-Even (`yield_service.py`, `profit_service.py`)
- $\text{Yield}_{\text{t/acre}} = \frac{\text{Yield}_{\text{t/ha}}}{2.47105}$, $\quad \text{Total Production (qtl)} = \text{Yield}_{\text{t/ha}} \times \text{Area}_{\text{ha}} \times 10$.
- $\text{Gross Income} = \text{Production}_{\text{qtl}} \times \text{Price}_{\text{Rs/qtl}}$
- $\text{Net Profit} = \text{Gross Income} - \text{Total Cost}$, $\quad \text{ROI\%} = \frac{\text{Net Profit}}{\text{Total Cost}} \times 100$
- $\text{Break-even Price (Rs/qtl)} = \frac{\text{Total Cost}}{\text{Production}_{\text{qtl}}}$, $\quad \text{Break-even Yield (qtl)} = \frac{\text{Total Cost}}{\text{Price}}$
- **Scenarios**: Worst = `P10_qtl × (0.85 × Price)`, Base = `Pred_qtl × Price`, Best = `P90_qtl × (1.15 × Price)`.

---

## 10.10 Calibration & Recency Weighting (`ml/*/train.py`)
- **Yield Sample Weights**: $w_i = e^{0.10 \cdot (\text{year}_i - \text{year}_{\min})}$.
- **Expected Calibration Error (ECE)**: $\sum_{b=1}^{10} \frac{|B_b|}{N} |\text{acc}(B_b) - \text{conf}(B_b)| = 0.0686$.
- **Multiclass Brier Score**: $\frac{1}{N}\sum_{i=1}^{N}\sum_{c=1}^{C} (p_{ic} - y_{ic})^2 = 0.0138$.
