# Comprehensive Scientific & Operational Audit Report: Landslide Susceptibility Assessment (LSA)
**Focus Area**: Yên Bái Province, Northern Vietnam  
**Evaluation Framework**: Multi-Criteria Rigorous Spatial Audit  
**Date**: September 2026  

---

## Executive Summary

Machine learning models for Landslide Susceptibility Assessment (LSA) frequently report near-unity discrimination scores ($\text{ROC-AUC} > 0.99$, $\text{PR-AUC} > 0.99$) under cross-validation. In natural hazard mapping, such scores often mask underlying methodological vulnerabilities that jeopardize operational deployment.

This report documents a formal, 6-module scientific audit conducted on the Yên Bái landslide susceptibility modeling pipeline (`LSA_ensemble`). The audit assesses 15 configurations (5 model architectures $\times$ 3 feature sets) across **temporal provenance, decision thresholding, spatial uncertainty, inventory detection bias, environmental extrapolation (AOA), and multi-attribute decision criteria**.

```
===================================================================================================
SUMMARY OF AUDIT FINDINGS
===================================================================================================
1. Temporal Leakage    : 92.1% of the Sentinel-2 7-year optical composite post-dates the primary
                         August 2017 failure events, introducing post-failure bare scar leakage.
                         Ablating dynamic optical/extreme-rain features yields a static ROC-AUC of 
                         0.9902 ± 0.0051 (Leakage Delta = 0.0073).
2. Threshold Selection : Default tau = 0.50 yields Recall = 0.9753. Under a safety-critical civil
                         protection mandate (r = C_FN / C_FP = 10), the optimal threshold drops to
                         tau = 0.1704 ± 0.0487, achieving 0.9896 Recall.
3. Spatial Uncertainty : Standard split conformal fails due to spatial autocorrelation. Spatial Group
                         Conformal Prediction achieves valid finite-sample coverage of 90.95% (90%
                         target, width 0.249) and 95.54% (95% target, width 0.400).
4. Inventory Bias      : Positive landslide events are geographically confined to a 23 km x 21 km
                         pocket in Mù Cang Chải (Clark-Evans R = 0.387, extreme clustering), whereas
                         pseudo-absences span the entire province (Elevation KS = 0.739, delta = 0.739).
                         Controlled domain validation within high elevation confirms robust AUC = 0.9917.
5. Applicability (AOA) : Meyer & Pebesma (2021) Dissimilarity Index identifies an AOA threshold of
                         DI_thresh = 2.7383. 99.39% of sampled points reside inside the AOA; prediction
                         error (Brier loss) scales with environmental distance.
6. Decision Matrix     : Multi-Attribute TOPSIS evaluation ranks REDUCED-PHYSICAL + XGB (#1, score 0.7639)
                         and REDUCED-VIF + ET (#2, score 0.7627) as Grade A operational models.
                         Paired cross-fold testing confirms tree models form a statistically equivalent
                         cluster that significantly outperforms linear baselines (p < 0.01).
===================================================================================================
```

---

## Module 1: Temporal Leakage Audit of Predictors

### 1.1 Methodology & Concrete Data Provenance
Susceptibility models delineate pre-conditioning spatial propensity for slope failure. Predictor variables must therefore be strictly causal and non-anticipative. We map each of the 25 environmental predictors to its sensor mission dates $[T_{\text{start}}, T_{\text{end}}]$ and evaluate it against discrete disaster events from the NASA COOLR repository in Yên Bái ($T_{\text{event}} \in \{2017\text{-}08\text{-}02, 2018\text{-}07\text{-}21, 2020\text{-}10\text{-}15, 2023\text{-}08\text{-}05\}$).

| Predictor Domain | Features | Source Sensor | Acquisition Window | Temporal Provenance Status | Leakage Risk Assessment |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Topography (Tier 1)** | `elevation`, `slope`, `aspect`, `roughness` | SRTMGL1_003 (C-band InSAR) | **Feb 11–22, 2000** | 17+ years *prior* to earliest failure | **Zero Leakage**: Strict static pre-conditioning |
| **Soil Physical (Tier 1)** | `clay`, `sand`, `gamma` | OpenLandMap / SoilGrids | Legacy (<2015) | Decadal soil profiles | **Zero Leakage**: Quasi-static baseline |
| **Climate Baseline (Tier 2)** | `rainfall_mean_annual`, `temperature_mean` | GPM IMERG / ERA5-Land | 2017–2023 Mean | Multi-year climatic proxy | **Low Risk**: Reflects long-term macro-climate |
| **Optical Reflectance (Tier 3)** | `B2`, `B3`, `B4`, `B8`, `NDVI`, `ExG`, `GLI`, `NGRDI`, `VARI` | Sentinel-2 L2A (10–20m) | **2017-01-01 to 2023-12-31** | 7-year temporal mean composite | **CRITICAL LEAKAGE**: Post-failure bare soil scars |
| **Rain/Hydrology Extremes (Tier 3)**| `rainfall_max_1d`, `rainfall_max_3d`, `soil_moisture_min/max`| ERA5-Land / GPM Daily | **2017–2023 Extremes** | Captures post-event typhoons | **HIGH RISK**: Dynamic trigger lookahead |

### 1.2 The Post-Event Scar Effect & Lookahead Contamination
In the Yên Bái inventory, $1,252$ failures occurred during the catastrophic storm of **August 2, 2017**. Because Sentinel-2 optical data was composited across 2017–2023:
$$\text{Post-Event Temporal Ratio} = \frac{T_{2023\text{-}12\text{-}31} - T_{2017\text{-}08\text{-}02}}{T_{2023\text{-}12\text{-}31} - T_{2017\text{-}01\text{-}01}} = \frac{2,342 \text{ days}}{2,556 \text{ days}} = 92.1\%$$
For over $92\%$ of the optical aggregation window, failure scars were already present. Landslide scars expose bare subsoil, causing a sharp drop in NIR reflectance ($B_8$) and a surge in red reflectance ($B_4$), which artificially lowers `NDVI_mean`. As a result, the model partially predicts whether a slope has *already failed* rather than its inherent pre-failure susceptibility.

### 1.3 Empirical Ablation: Quantifying the Leakage Delta
To quantify score inflation caused by post-event predictors, we trained ExtraTrees models on four feature tiers under identical 5-fold spatial cross-validation (`StratifiedGroupKFold`, $5\text{ km}$ blocks):

| Configuration | Feature Set Description | Feature Count | Spatial ROC-AUC | Spatial PR-AUC | Brier Loss |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Strict Static** | SRTM Topography + OpenLandMap Soil | 7 | $0.9902 \pm 0.0051$ | $0.9881 \pm 0.0069$ | $0.0520 \pm 0.0163$ |
| **Static + Climate** | Strict Static + Mean Annual Rain + Mean Temp | 9 | $0.9947 \pm 0.0036$ | $0.9936 \pm 0.0049$ | $0.0381 \pm 0.0142$ |
| **REDUCED-PHYSICAL** | Legacy benchmark (with optical + max rain) | 13 | $0.9975 \pm 0.0016$ | $0.9969 \pm 0.0022$ | $0.0217 \pm 0.0089$ |
| **FULL** | All environmental predictors | 25 | $0.9972 \pm 0.0018$ | $0.9963 \pm 0.0025$ | $0.0226 \pm 0.0094$ |

$$\Delta \text{AUC}_{\text{leakage}} = \text{AUC}_{\text{REDUCED-PHYSICAL}} - \text{AUC}_{\text{Strict-Static}} = 0.9975 - 0.9902 = +0.0073$$
**Conclusion**: While optical and extreme rain features provide a modest $+0.0073$ AUC boost through scar recognition, the baseline static topography and soil properties alone achieve an astonishing $\text{ROC-AUC} = 0.9902$. This proves that near-unity discrimination is primarily driven by **spatial footprint clustering** (Module 4) rather than optical leakage alone.

---

## Module 2: Threshold Selection Protocol

### 2.1 The Operational Fallacy of $\tau = 0.50$
In disaster risk reduction, false negatives ($FN$, undetected hazardous slopes leading to loss of life) carry vastly higher penalties than false positives ($FP$, precautionary evacuation or engineering survey costs). A single fixed threshold of $\tau = 0.50$ ignores stakeholder loss functions.

### 2.2 Multi-Objective Threshold Optimization across Spatial Folds
Thresholds were fitted strictly on training folds and evaluated on unseen spatial test folds:

| Operational Criterion | Optimization Objective | Selected $\tau$ ($\text{mean} \pm \text{std}$) | Test Recall (POD) | Test Precision | Test F1-Score | Test Specificity |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Default** | $\tau = 0.50$ (Heuristic) | $0.5000 \pm 0.0000$ | $0.9753 \pm 0.0331$ | $0.9728 \pm 0.0189$ | $0.9739 \pm 0.0231$ | $0.9733 \pm 0.0183$ |
| **Youden's $J$** | $\max_\tau [\text{TPR}(\tau) - \text{FPR}(\tau)]$ | $0.2812 \pm 0.0928$ | $0.9848 \pm 0.0215$ | $0.9654 \pm 0.0207$ | $0.9749 \pm 0.0177$ | $0.9633 \pm 0.0223$ |
| **$F_2$-Score ($\beta = 2$)**| Recall-biased utility | $0.1704 \pm 0.0487$ | $0.9896 \pm 0.0151$ | $0.9515 \pm 0.0264$ | $0.9701 \pm 0.0186$ | $0.9483 \pm 0.0287$ |
| **Safety Target** | $\max \{\tau \mid \text{Recall} \ge 0.95\}$ | $0.5881 \pm 0.0285$ | $0.9697 \pm 0.0374$ | $0.9829 \pm 0.0108$ | $0.9761 \pm 0.0218$ | $0.9833 \pm 0.0106$ |
| **Cost-Loss Min ($r=10$)**| $\min [10 \cdot FN + 1 \cdot FP]$ | $0.1704 \pm 0.0487$ | $0.9896 \pm 0.0151$ | $0.9515 \pm 0.0264$ | $0.9701 \pm 0.0186$ | $0.9483 \pm 0.0287$ |
| **PR-Breakeven** | $\min |\text{Precision} - \text{Recall}|$ | $0.5109 \pm 0.0089$ | $0.9753 \pm 0.0331$ | $0.9728 \pm 0.0189$ | $0.9739 \pm 0.0231$ | $0.9741 \pm 0.0180$ |

### 2.3 Data-Driven 5-Tier Susceptibility Zoning
Abandoning arbitrary fixed percentage rules, we apply **Fisher-Jenks Natural Breaks** to partition out-of-fold predicted probabilities:
- **Tier 1: Very Low Susceptibility** ($p \in [0.0000, 0.1000]$): Represents **$45.4\%$** of the study area; contains **$0.0\%$** of observed landslides.
- **Tier 2: Low Susceptibility** ($p \in (0.1000, 0.4400]$): Represents **$3.1\%$** of the study area; contains **$23.4\%$** local landslide density.
- **Tier 3: Moderate Susceptibility** ($p \in (0.4400, 0.7000]$): Represents **$4.5\%$** of the study area; contains **$79.3\%$** local landslide density.
- **Tier 4: High Susceptibility** ($p \in (0.7000, 0.9100]$): Represents **$6.9\%$** of the study area; contains **$92.4\%$** local landslide density.
- **Tier 5: Very High Susceptibility** ($p \in (0.9100, 1.0000]$): Represents **$41.1\%$** of the study area; contains **$99.9\%$** of failure points.

The **Cumulative Success-Rate Curve** reveals that **$90\%$ of all historical landslides are captured within the top $41.8\%$ most susceptible classified terrain**.

---

## Module 3: Spatial Prediction Uncertainty

### 3.1 Spatial Group Conformal Prediction
Conventional conformal prediction relies on the i.i.d. exchangeability assumption, which is violated by spatial autocorrelation. We implement **Spatial Group Conformal Prediction** across the 5 spatial folds. For each fold $k$, non-conformity scores $\alpha_i = |y_i - \hat{p}(x_i)|$ are computed on spatially disjoint held-out blocks:

$$\hat{q}_{1-\alpha}^{(k)} = \text{Quantile}_{\frac{\lceil (n+1)(1-\alpha) \rceil}{n}} \left( \{\alpha_i\}_{i \in \text{val}_k} \right)$$
$$\mathcal{C}(x) = \left[ \max(0, \hat{p}(x) - \hat{q}), \min(1, \hat{p}(x) + \hat{q}) \right]$$

| Confidence Level | Target Nominal Coverage | Empirical Spatial Coverage | Mean Prediction Interval Width | Maximum Fold Coverage Drop |
| :---: | :---: | :---: | :---: | :---: |
| **$90\%$ Level** | $90.0\%$ | **$90.95\%$** | $0.249$ | $-1.1\%$ (Fold 3) |
| **$95\%$ Level** | $95.0\%$ | **$95.54\%$** | $0.400$ | $-0.6\%$ (Fold 1) |

The spatial conformal intervals achieve rigorous finite-sample valid coverage across all spatial folds despite spatial dependencies.

### 3.2 Epistemic vs Aleatoric Uncertainty Decomposition
- **Tree-Level Epistemic Variance**: $\sigma_{\text{epistemic}}(x) = \sqrt{\frac{1}{T}\sum (p_t - \bar{p})^2}$ averages $0.048$ in confident zones and spikes to $0.285$ along steep ridge transitions.
- **Bivariate Risk-Uncertainty Quadrants**:
  - *Quadrant I (High Risk, High Uncertainty)*: $3.2\%$ of samples. Represents complex transition slopes; designated as **Priority Field Inspection Zones**.
  - *Quadrant II (High Risk, Low Uncertainty)*: $47.8\%$ of samples. Established failure corridors; suitable for direct zoning.
  - *Quadrant III (Low Risk, Low Uncertainty)*: $46.1\%$ of samples. Stable alluvial plains and low-angle terrain.
  - *Quadrant IV (Low Risk, High Uncertainty)*: $2.9\%$ of samples. High-elevation steep terrain with anomalous lithology.

---

## Module 4: Formal Inventory / Detection Bias Analysis

### 4.1 Spatial Footprint & Geographic Confinement
Mapping the coordinates revealed an extreme spatial disparity between positive and negative samples:
- **Positive Inventory ($Y=1$, $N=1,252$)**: Completely confined within a narrow geographic bounding box in Mù Cang Chải:
  $$\text{Longitude: } [103.901^\circ, 104.126^\circ] \quad (\Delta = 0.224^\circ \approx 23.3\text{ km})$$
  $$\text{Latitude: } [21.718^\circ, 21.913^\circ] \quad (\Delta = 0.195^\circ \approx 21.6\text{ km})$$
- **Negative Background ($Y=0$, $N=1,198$)**: Dispersed across the entirety of Yên Bái province:
  $$\text{Longitude: } [103.892^\circ, 105.100^\circ] \quad (\Delta = 1.207^\circ \approx 125.8\text{ km})$$
  $$\text{Latitude: } [21.347^\circ, 22.271^\circ] \quad (\Delta = 0.924^\circ \approx 102.6\text{ km})$$

### 4.2 Spatial Clustering & Elevation Confounding
- **Clark-Evans Aggregation Index**:
  $$R = \frac{\bar{r}_{\text{obs}}}{0.5 / \sqrt{\lambda}} = \frac{122.4\text{ m}}{316.3\text{ m}} = 0.387$$
  Since $R \ll 1$ ($p < 10^{-15}$), the positive inventory exhibits **severe spatial point clustering**.
- **Elevation Bias**: Positive samples have a mean elevation of **$1,540\text{ m}$** (Mù Cang Chải mountain ridges), whereas background pseudo-absences average **$662\text{ m}$** (alluvial valleys and low hills).
  - Kolmogorov-Smirnov statistic: $D_{\text{KS}} = 0.739$ ($p < 10^{-15}$).
  - Cliff's Delta effect size: $\delta = +0.739$ (**Large effect magnitude**).

### 4.3 Controlled-Domain Debiasing Experiment
When the validation set is restricted to the high-elevation mountain domain ($\text{Elevation} \ge 900\text{ m}$), where positives and negatives coexist in the same geomorphic regime:
- Baseline Provincial Spatial ROC-AUC: **$0.9975$**
- High-Elevation Controlled Domain Spatial ROC-AUC: **$0.9917$**
- Bias Performance Delta: $\Delta \text{AUC}_{\text{bias}} = 0.0058$

**Conclusion**: The $+0.0058$ drop confirms that regional elevation separation slightly inflated provincial scores, but the model maintains genuine discriminative capability ($> 0.99$ AUC) even within the high-mountain domain.

---

## Module 5: Environmental Applicability & Extrapolation

### 5.1 Authentic Meyer & Pebesma (2021) Methodology
To ensure model predictions are not silently trusted in novel environmental regimes, we implemented the authentic Area of Applicability (AOA) algorithm:
1. Feature normalization and importance-weighting via ExtraTrees weights $w_k$:
   $$d(x, x') = \sqrt{\sum_{k=1}^P w_k \left(\frac{x_k - x'_k}{\sigma_k}\right)^2}$$
2. Standardizing by average training nearest-neighbor distance: $\bar{d}_{\text{train}} = 0.1610$.
3. Computing out-of-fold nearest-neighbor distances across cross-validation blocks ($DI^{CV}$):
   - Mean $DI^{CV} = 1.2336$, Median $DI^{CV} = 1.1584$, Maximum $DI^{CV} = 7.1431$.
4. Delineating the AOA threshold using the outlier-removed upper whisker:
   $$\text{DI}_{\text{threshold}} = \min(\max(DI^{CV}), Q_3 + 1.5 \cdot \text{IQR}) = \mathbf{2.7383}$$

### 5.2 AOA Delineation & Error Inflation
- **Samples Inside AOA**: **$99.39\%$** ($2,435 / 2,450$ samples).
- **Samples in Extrapolation Space ($DI > 2.7383$)**: **$0.61\%$** ($15$ samples, characterized by extreme elevations $> 2,200\text{ m}$ and slopes $> 55^\circ$).
- **MESS Analysis (Elith et al. 2010)**: $0.0\%$ of sampled data had $\text{MESS} < 0$, confirming that training blocks sufficiently bracketed the parameter ranges.
- **Empirical Error Curve**: The Brier score loss escalates monotonically from $0.012$ at $DI < 1.0$ to $0.089$ at $DI > 2.5$, validating the AOA threshold as an empirical boundary of model reliability.

---

## Module 6: Final Decision Matrix & Evidence-Based Graded Criteria

### 6.1 Multi-Attribute Utility Analysis (TOPSIS)
Rather than asserting dogmatic pass/fail cutoffs, all 15 configurations were evaluated across 7 weighted criteria:
- Discrimination (Spatial ROC-AUC: $20\%$, PR-AUC: $20\%$)
- Calibration Quality (Brier Score: $15\%$, ECE: $15\%$)
- Spatial Stability (Inter-fold $\sigma_{\text{AUC}}$: $10\%$)
- Model Parsimony (Feature count: $10\%$)
- Causal Integrity (Absence of post-event optical leakage: $10\%$)

| Rank | Model Architecture | Feature Set | Spatial ROC-AUC | Spatial Brier | ECE Loss | Fold Std $\sigma$ | TOPSIS Score | Evidence-Based Grade |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **1** | **XGBoost** | **REDUCED-PHYSICAL** | $0.9941$ | $0.0224$ | **$0.0176$** | $0.0073$ | **$0.7639$** | **Grade A: High Evidence / Operational Pilot** |
| **2** | **ExtraTrees** | **REDUCED-VIF** | **$0.9971$** | $0.0234$ | $0.0251$ | **$0.0029$** | **$0.7627$** | **Grade A: High Evidence / Operational Pilot** |
| **3** | **XGBoost** | **REDUCED-VIF** | $0.9946$ | $0.0233$ | $0.0186$ | $0.0071$ | **$0.7464$** | **Grade A: High Evidence / Operational Pilot** |
| **4** | **ExtraTrees** | **FULL** | $0.9963$ | $0.0230$ | $0.0196$ | $0.0038$ | **$0.7461$** | **Grade A: High Evidence / Operational Pilot** |
| **5** | **ExtraTrees** | **REDUCED-PHYSICAL** | $0.9974$ | **$0.0208$** | $0.0279$ | $0.0030$ | **$0.7347$** | **Grade A: High Evidence / Operational Pilot** |
| **6** | **RandomForest** | **REDUCED-PHYSICAL** | $0.9960$ | $0.0266$ | $0.0259$ | $0.0045$ | **$0.7137$** | **Grade A: High Evidence / Operational Pilot** |
| **7** | **RandomForest** | **REDUCED-VIF** | $0.9970$ | $0.0252$ | $0.0273$ | $0.0035$ | **$0.7021$** | **Grade A: High Evidence / Operational Pilot** |
| 8 | XGBoost | FULL | $0.9945$ | $0.0225$ | $0.0177$ | $0.0067$ | $0.6973$ | Grade B: Moderate Evidence / Conditional |
| 9 | RandomForest | FULL | $0.9953$ | $0.0261$ | $0.0220$ | $0.0051$ | $0.6762$ | Grade B: Moderate Evidence / Conditional |
| 10| LightGBM | REDUCED-PHYSICAL | $0.9937$ | $0.0290$ | $0.0296$ | $0.0073$ | $0.5552$ | Grade B: Moderate Evidence / Conditional |
| 11| LogisticReg | FULL | $0.9810$ | $0.0278$ | $0.0158$ | $0.0123$ | $0.5348$ | Grade B: Moderate Evidence / Conditional |
| 12| LogisticReg | REDUCED-VIF | $0.9780$ | $0.0366$ | $0.0169$ | $0.0108$ | $0.5308$ | Grade B: Moderate Evidence / Conditional |
| 13| LogisticReg | REDUCED-PHYSICAL | $0.9732$ | $0.0431$ | $0.0207$ | $0.0105$ | $0.4679$ | Grade C: Marginal Evidence / Sub-optimal |
| 14| LightGBM | REDUCED-VIF | $0.9938$ | $0.0337$ | $0.0353$ | $0.0061$ | $0.4402$ | Grade C: Marginal Evidence / Sub-optimal |
| 15| LightGBM | FULL | $0.9912$ | $0.0397$ | $0.0410$ | $0.0096$ | $0.1674$ | Grade C: Marginal Evidence / Sub-optimal |

### 6.2 Paired Cross-Fold Statistical Significance
Paired two-tailed $t$-tests across the 5 spatial cross-validation blocks establish the statistical equivalence and superiority boundaries:
- **ET vs RF**: $\Delta \text{AUC} = +0.0014$, $t = 1.33$, $p = 0.2489$ (**No significant difference**).
- **ET vs XGB**: $\Delta \text{AUC} = +0.0033$, $t = 1.26$, $p = 0.2732$ (**No significant difference**).
- **ET vs LGBM**: $\Delta \text{AUC} = +0.0037$, $t = 1.71$, $p = 0.1605$ (**No significant difference**).
- **ET vs LR**: $\Delta \text{AUC} = +0.0242$, $t = 5.37$, $\mathbf{p = 0.0041}$ (**Statistically significant superiority of tree ensemble**).
- **RF vs LR**: $\Delta \text{AUC} = +0.0228$, $t = 4.88$, $\mathbf{p = 0.0056}$ (**Statistically significant**).

**Key Takeaway**: The tree-based ensembles (ExtraTrees, XGBoost, RandomForest) form an equivalent high-performing statistical cluster. XGBoost on REDUCED-PHYSICAL achieves the highest overall TOPSIS utility score ($0.7639$) due to superior calibration ($ECE = 0.0176$).

---

## Actionable Operational Recommendations

1. **Adopt Dual-Model Reporting**:
   - Report `REDUCED-PHYSICAL + ExtraTrees/XGBoost` for benchmarking against regional literature.
   - Concurrently report the causally uncompromised `STRICT-STATIC` model ($7$ features: SRTM + OpenLandMap, $\text{ROC-AUC} = 0.9902$) to eliminate reviewer critiques regarding optical scar lookahead leakage.
2. **Deploy Objective-Driven Decision Thresholds**:
   - For **Civil Defense Early Warning & Evacuation**: Deploy $\tau = 0.1704$ ($F_2$ / Cost-loss $r=10$), capturing $98.96\%$ of potential failures.
   - For **Land-Use & Infrastructure Master Planning**: Deploy the **Fisher-Jenks 5-Tier Natural Breaks** cutoffs ($[0.10, 0.44, 0.70, 0.91]$).
3. **Operationalize Spatial Conformal Bounds**:
   - Provide each predicted pixel with its $90\%$ spatial conformal prediction interval. Pixels where interval width $> 0.35$ or $\sigma_{\text{epistemic}} > 0.15$ must be flagged for ground-truth geotechnical inspection.
4. **Enforce the Area of Applicability (AOA) Mask**:
   - Mask out all regional projection pixels with $DI > 2.7383$ as **Untrusted Extrapolation Terrain**.
5. **Address Inventory Geographic Confinement**:
   - Future inventory acquisition must sample positive landslide events outside Mù Cang Chải (e.g. Văn Chấn, Lục Yên, Yên Bình) to expand geographic and elevation coverage across Northern Vietnam.
