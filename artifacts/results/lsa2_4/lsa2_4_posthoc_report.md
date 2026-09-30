# lsa2_4 post-hoc diagnostics (POST-HOC, not pre-registered)

Date: 2026-09-30. Plan committed before running: `artifacts/decisions/lsa2_4_posthoc_plan.md` (97cbbc4). Gate A (0.7843, ACCEPT) and all part 1 results are unchanged. Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.

## Feature-subset baselines (POST-HOC)

ExtraTrees (locked), 1:1, 13 km blocks, 5 folds × 5 seeds; identical folds to Gate A. Paired Δ = baseline − full per seed × fold (mean ± sd over 25 pairs). The full model reproduces part 1 exactly (max |diff| 0.0e+00).

| Event | Feature set | ROC-AUC | Paired Δ ROC-AUC | PR-AUC | Valid runs |
|---|---|---|---|---|---|
| 2018-06-23 | full | 0.784 ± 0.034 | — | 0.737 ± 0.052 | 25 |
| 2018-06-23 | lonlat_only | 0.569 ± 0.091 | -0.216 ± 0.086 | 0.570 ± 0.079 | 25 |
| 2018-06-23 | elevation_only | 0.532 ± 0.026 | -0.252 ± 0.040 | 0.528 ± 0.043 | 25 |
| 2018-06-23 | all_minus_elevation | 0.780 ± 0.037 | -0.004 ± 0.013 | 0.731 ± 0.053 | 25 |
| 2017-10-10 | full | 0.819 ± 0.043 | — | 0.797 ± 0.063 | 25 |
| 2017-10-10 | lonlat_only | 0.831 ± 0.076 | 0.012 ± 0.091 | 0.801 ± 0.075 | 25 |
| 2017-10-10 | elevation_only | 0.517 ± 0.029 | -0.302 ± 0.043 | 0.513 ± 0.060 | 25 |
| 2017-10-10 | all_minus_elevation | 0.820 ± 0.040 | 0.001 ± 0.011 | 0.800 ± 0.056 | 25 |

Interpretation rules (fixed in the plan; |Δ| ≤ 0.03 = "within"):

- **2018-06-23:** R3: neither within 0.03 -> gaps reported as contribution beyond location / elevation. Gap full − lonlat_only = 0.216; full − elevation_only = 0.252.
- **2017-10-10:** R1: lonlat_only within 0.03 of full -> geography still dominates (main RQ2 caveat). Gap full − lonlat_only = -0.012; full − elevation_only = 0.302.

## Out-of-event CI sensitivity (POST-HOC)

Same predictions as part 1; bootstrap unit changed from 5 km to 13 km blocks of the test event (1000 reps, default_rng(17)). **The 5 km CIs remain the pre-registered result.**

| Train → test | Model | ROC-AUC | 95% CI, 5 km (pre-reg) | 95% CI, 13 km | PR-AUC CI 5 km | PR-AUC CI 13 km |
|---|---|---|---|---|---|---|
| 2018-06-23 → 2017-10-10 | ExtraTrees | 0.803 | [0.777, 0.826] | [0.757, 0.840] | [0.671, 0.829] | [0.585, 0.857] |
| 2018-06-23 → 2017-10-10 | RandomForest | 0.802 | [0.780, 0.823] | [0.761, 0.835] | [0.667, 0.829] | [0.590, 0.855] |
| 2018-06-23 → 2017-10-10 | LogisticRegression | 0.663 | [0.598, 0.718] | [0.554, 0.740] | [0.499, 0.736] | [0.415, 0.778] |
| 2017-10-10 → 2018-06-23 | ExtraTrees | 0.814 | [0.781, 0.841] | [0.785, 0.842] | [0.696, 0.850] | [0.672, 0.857] |
| 2017-10-10 → 2018-06-23 | RandomForest | 0.811 | [0.779, 0.838] | [0.781, 0.841] | [0.695, 0.848] | [0.664, 0.859] |
| 2017-10-10 → 2018-06-23 | LogisticRegression | 0.693 | [0.660, 0.728] | [0.655, 0.731] | [0.565, 0.710] | [0.528, 0.727] |

Test-event blocks (5 km / 13 km): 2017-10-10: 174 / 36; 2018-06-23: 141 / 32. Caveats from part 1 apply: spatial and event transfer are confounded; OSM completeness differs (C1).
