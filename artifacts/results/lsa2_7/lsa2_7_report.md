# lsa2_7 report: Northwest-trained models evaluated on Yen Bai (6 models)

Date: 2026-10-07. Plan: `artifacts/decisions/lsa2_7_plan.md` (2662f2b), committed and pushed before running. Experimental prototype; scores rank locations and are not a hazard map or a probability of failure; no operational claim. Labels: `HISTORICAL_EVENT`. The lsa2_4 results (Gate A 0.784; out-of-event 0.803 / 0.814) are unchanged and are context only.

## Split

Yen Bai: GAUL 2015 level 1 polygon (6,882 km², SHA256 `e8c926787dff…`). TT = 2017-10-10 1:1 rows inside Yen Bai: **1258 positives, 864 negatives (positive rate 59.3%)**; positives by district {'Tram Tau': 1258}. MCC = 1171 `Mu Chang Chai` rows, 1 outside Yen Bai (dropped), **1170 used**. 2017-10-10 positives outside Yen Bai: {'Phu Yen': 1127, 'Da Bac': 1025}.

| Buffer | TRAIN rows (pos / neg) | from 2018-06-23 (pos / neg) | from 2017-10-10 (pos / neg) | Removed by buffer (pos / neg) | Min distance to test |
|---|---|---|---|---|---|
| 13 km (primary) | 5924 (2908 / 3016) | 1149 / 1149 | 1759 / 1867 | 393 / 679 | 13.02 km |
| 0 km (sensitivity) | 6996 (3301 / 3695) | 1149 / 1149 | 2152 / 2546 | 0 / 0 | 0.26 km |

No row is in both TRAIN and a test set (checked by (event, `point_id`) and by coordinates; deviation D1). MCC raster check (part 2 code and criteria, 1170 positives): **PASS** (largest continuous difference 0.589% of range).

## TT: ROC-AUC and PR-AUC (seed 17; 95% CI from 1,000 draws of 5 km blocks)

51 blocks; 0 single-class draws dropped. Δ = model − ExtraTrees on the same draws.

| Buffer | Model | ROC-AUC [95% CI] | Δ vs ExtraTrees [95% CI] | PR-AUC [95% CI] | ROC-AUC over 5 seeds (min–max) |
|---|---|---|---|---|---|
| 13 km | ExtraTrees | 0.798 [0.765, 0.831] | reference | 0.820 [0.620, 0.903] | 0.794–0.799 |
| 13 km | RandomForest | 0.810 [0.775, 0.841] | +0.012 [-0.002, +0.021] | 0.831 [0.634, 0.910] | 0.810–0.816 |
| 13 km | LogisticRegression | 0.583 [0.514, 0.646] | -0.216 [-0.270, -0.166] **≠** | 0.630 [0.396, 0.779] | 0.583–0.583 |
| 13 km | XGBoost | 0.800 [0.761, 0.836] | +0.002 [-0.015, +0.018] | 0.836 [0.646, 0.911] | 0.800–0.806 |
| 13 km | SVM | 0.809 [0.769, 0.844] | +0.011 [-0.007, +0.026] | 0.845 [0.663, 0.916] | 0.809–0.809 |
| 13 km | FrequencyRatio | 0.737 [0.688, 0.782] | -0.061 [-0.094, -0.032] **≠** | 0.769 [0.540, 0.874] | 0.737–0.737 |
| 0 km | ExtraTrees | 0.785 [0.748, 0.824] | reference | 0.813 [0.620, 0.898] | 0.779–0.785 |
| 0 km | RandomForest | 0.787 [0.748, 0.826] | +0.001 [-0.006, +0.008] | 0.813 [0.612, 0.899] | 0.787–0.794 |
| 0 km | LogisticRegression | 0.575 [0.501, 0.644] | -0.210 [-0.268, -0.160] **≠** | 0.626 [0.397, 0.777] | 0.575–0.575 |
| 0 km | XGBoost | 0.780 [0.738, 0.823] | -0.005 [-0.021, +0.011] | 0.820 [0.620, 0.902] | 0.778–0.785 |
| 0 km | SVM | 0.795 [0.749, 0.834] | +0.010 [-0.008, +0.026] | 0.831 [0.651, 0.909] | 0.795–0.795 |
| 0 km | FrequencyRatio | 0.727 [0.682, 0.774] | -0.059 [-0.096, -0.023] **≠** | 0.758 [0.528, 0.870] | 0.727–0.727 |

Reference only (different train and test sets): lsa2_4 out-of-event ExtraTrees 2018→2017 was 0.803; ExtraTrees here at 0 km is 0.785.

## MCC: capture and lift (positives only; no AUC)

Map: lsa2_5 study area ∩ Yen Bai, 980 km², 1,088,695 valid 30 m pixels (0 water and 0 no-data pixels masked); 0 positives on masked pixels count as not captured. Thresholds are each model's own pixel percentiles; CI from 2,000 draws of 13 km blocks (9 blocks).

| Buffer | Model | Top 10%: capture [95% CI] | lift [95% CI] | Top 20%: capture [95% CI] | lift [95% CI] |
|---|---|---|---|---|---|
| 13 km | ExtraTrees | 13.7% [11.7%, 31.1%] | 1.27 [1.09, 2.89] | 31.5% [28.9%, 59.7%] | 1.54 [1.41, 2.92] |
| 13 km | RandomForest | 13.5% [12.4%, 28.6%] | 1.32 [1.21, 2.79] | 32.5% [29.6%, 62.5%] | 1.57 [1.43, 3.03] |
| 13 km | LogisticRegression | 4.8% [2.0%, 40.0%] | 0.48 [0.20, 4.00] | 10.9% [6.6%, 60.5%] | 0.54 [0.33, 3.03] |
| 13 km | XGBoost | 16.7% [14.5%, 34.9%] | 1.67 [1.45, 3.49] | 33.9% [31.4%, 54.4%] | 1.70 [1.57, 2.72] |
| 13 km | SVM | 11.0% [5.9%, 24.4%] | 1.10 [0.59, 2.44] | 28.6% [26.6%, 57.9%] | 1.43 [1.33, 2.90] |
| 13 km | FrequencyRatio | 13.8% [10.1%, 54.2%] | 1.38 [1.01, 5.42] | 26.9% [22.0%, 71.8%] | 1.35 [1.10, 3.59] |
| 0 km | ExtraTrees | 11.3% [9.1%, 35.2%] | 1.12 [0.90, 3.49] | 25.9% [22.5%, 59.1%] | 1.28 [1.11, 2.92] |
| 0 km | RandomForest | 13.2% [10.8%, 38.2%] | 1.30 [1.07, 3.79] | 27.1% [22.5%, 63.2%] | 1.33 [1.10, 3.10] |
| 0 km | LogisticRegression | 4.9% [1.9%, 40.9%] | 0.49 [0.19, 4.09] | 11.8% [7.4%, 63.4%] | 0.59 [0.37, 3.17] |
| 0 km | XGBoost | 13.7% [11.7%, 30.3%] | 1.37 [1.17, 3.03] | 27.6% [22.9%, 59.6%] | 1.38 [1.14, 2.98] |
| 0 km | SVM | 9.1% [7.1%, 32.4%] | 0.91 [0.71, 3.24] | 21.9% [18.2%, 64.9%] | 1.09 [0.91, 3.25] |
| 0 km | FrequencyRatio | 12.2% [8.0%, 56.3%] | 1.22 [0.80, 5.63] | 22.9% [17.8%, 69.3%] | 1.15 [0.89, 3.46] |

## Interpretation (rules fixed in the plan, section 2 rule 10)

- 13 km (primary): the 95% CI of the AUC difference excludes 0 for LogisticRegression, FrequencyRatio; these differ from ExtraTrees on TT. Not distinguishable from ExtraTrees: RandomForest, XGBoost, SVM.
- 0 km (sensitivity): the 95% CI of the AUC difference excludes 0 for LogisticRegression, FrequencyRatio; these differ from ExtraTrees on TT. Not distinguishable from ExtraTrees: RandomForest, XGBoost, SVM.
- Results are reported as obtained; the highest point ROC-AUC at 13 km is RandomForest (0.810), which is a description, not a selection.
- **N_eff.** Kish N_eff of the test positives is 6.34 (5 km) and 1.96 (13 km) for TT, and 2.90 (5 km) and 1.60 (13 km) for MCC, all below the lsa2_2 threshold of 10 (over all TT rows: 15.01 and 3.71). The confidence intervals are therefore wide and the result is limited transfer evidence.
- **Illumination.** Both Yen Bai events were mapped from post-event RapidEye imagery of December 2017, so the lsa2_4 illumination caveat still applies; the role of aspect remains UNRESOLVED.
- lsa2_4 results (Gate A 0.784; out-of-event 0.803 / 0.814) are unchanged and used only as context. No further analysis based on these results is part of this step.
