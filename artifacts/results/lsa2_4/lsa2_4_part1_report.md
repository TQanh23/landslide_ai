# lsa2_4 part 1 report: in-event CV, Gate A, out-of-event validation

Date: 2026-09-30. Design: `artifacts/decisions/lsa2_3_preregistration.md` (16e0958) with deviations S1–S5 and D2–D5 (`artifacts/decisions/lsa2_3_deviations.md`). Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`. No tuning; final model, map and SHAP are not part of part 1.

## Gate A

ExtraTrees, 1:1, 13 km blocks, 2018-06-23: **mean ROC-AUC 0.7843** (sd 0.034, min 0.688, max 0.832; 25 of 25 runs valid, 0 single-class folds excluded). Band: [0.70, 0.90). Outcome: **ACCEPT** (Accept).

## In-event spatial CV

Mean ROC-AUC ± sd over valid runs (valid runs of 25 in brackets). ET = ExtraTrees (locked), RF = RandomForest (defaults), LR = LogisticRegression (StandardScaler, default C). Block "primary_13km" is D2; "prereg_*" is the pre-registered estimator (reported, not gated). The 2017-10-10 replication has positive N_eff 9.17 at 13 km (< 10, limitation).

| Event | Block | ET 1:1 | RF 1:1 | LR 1:1 | ET 1:3 | RF 1:3 | LR 1:3 |
|---|---|---|---|---|---|---|---|
| 2018-06-23 | primary_13km | 0.784 ± 0.034 (25) | 0.788 ± 0.043 (25) | 0.682 ± 0.051 (25) | 0.775 ± 0.034 (25) | 0.775 ± 0.039 (25) | 0.685 ± 0.045 (25) |
| 2018-06-23 | 5km | 0.818 ± 0.019 (25) | 0.823 ± 0.020 (25) | 0.697 ± 0.037 (25) | 0.804 ± 0.031 (25) | 0.803 ± 0.032 (25) | 0.705 ± 0.037 (25) |
| 2018-06-23 | 2km | 0.832 ± 0.020 (25) | 0.837 ± 0.021 (25) | 0.711 ± 0.034 (25) | 0.825 ± 0.021 (25) | 0.827 ± 0.021 (25) | 0.721 ± 0.024 (25) |
| 2018-06-23 | prereg_70km | 0.700 ± 0.100 (25) | 0.722 ± 0.099 (25) | 0.553 ± 0.135 (25) | 0.692 ± 0.120 (25) | 0.704 ± 0.098 (25) | 0.580 ± 0.153 (25) |
| 2017-10-10 | primary_13km | 0.819 ± 0.043 (25) | 0.830 ± 0.041 (25) | 0.692 ± 0.058 (25) | 0.802 ± 0.058 (25) | 0.809 ± 0.048 (25) | 0.618 ± 0.073 (25) |
| 2017-10-10 | 5km | 0.843 ± 0.036 (25) | 0.846 ± 0.032 (25) | 0.686 ± 0.049 (25) | 0.849 ± 0.029 (25) | 0.850 ± 0.030 (25) | 0.677 ± 0.056 (25) |
| 2017-10-10 | 2km | 0.873 ± 0.014 (25) | 0.878 ± 0.014 (25) | 0.705 ± 0.022 (25) | 0.881 ± 0.015 (25) | 0.882 ± 0.018 (25) | 0.702 ± 0.030 (25) |
| 2017-10-10 | prereg_42km | 0.825 ± 0.066 (25) | 0.825 ± 0.067 (25) | 0.720 ± 0.121 (25) | 0.819 ± 0.059 (25) | 0.813 ± 0.060 (25) | 0.711 ± 0.114 (25) |

PR-AUC (mean ± sd; prevalence baseline 0.50 at 1:1, 0.25 at 1:3):

| Event | Block | ET 1:1 | RF 1:1 | LR 1:1 | ET 1:3 | RF 1:3 | LR 1:3 |
|---|---|---|---|---|---|---|---|
| 2018-06-23 | primary_13km | 0.737 ± 0.052 (25) | 0.737 ± 0.065 (25) | 0.651 ± 0.069 (25) | 0.490 ± 0.073 (25) | 0.489 ± 0.081 (25) | 0.395 ± 0.087 (25) |
| 2018-06-23 | 5km | 0.789 ± 0.027 (25) | 0.792 ± 0.026 (25) | 0.668 ± 0.038 (25) | 0.549 ± 0.047 (25) | 0.547 ± 0.050 (25) | 0.425 ± 0.045 (25) |
| 2018-06-23 | 2km | 0.807 ± 0.026 (25) | 0.809 ± 0.032 (25) | 0.683 ± 0.038 (25) | 0.598 ± 0.037 (25) | 0.605 ± 0.035 (25) | 0.448 ± 0.031 (25) |
| 2018-06-23 | prereg_70km | 0.615 ± 0.248 (25) | 0.631 ± 0.249 (25) | 0.507 ± 0.255 (25) | 0.387 ± 0.233 (25) | 0.395 ± 0.233 (25) | 0.328 ± 0.223 (25) |
| 2017-10-10 | primary_13km | 0.797 ± 0.063 (25) | 0.806 ± 0.066 (25) | 0.662 ± 0.065 (25) | 0.560 ± 0.056 (25) | 0.564 ± 0.047 (25) | 0.322 ± 0.039 (25) |
| 2017-10-10 | 5km | 0.823 ± 0.042 (25) | 0.824 ± 0.037 (25) | 0.648 ± 0.053 (25) | 0.650 ± 0.056 (25) | 0.654 ± 0.061 (25) | 0.385 ± 0.069 (25) |
| 2017-10-10 | 2km | 0.858 ± 0.018 (25) | 0.861 ± 0.020 (25) | 0.666 ± 0.024 (25) | 0.715 ± 0.033 (25) | 0.721 ± 0.037 (25) | 0.413 ± 0.035 (25) |
| 2017-10-10 | prereg_42km | 0.729 ± 0.110 (25) | 0.728 ± 0.098 (25) | 0.625 ± 0.170 (25) | 0.495 ± 0.134 (25) | 0.478 ± 0.131 (25) | 0.380 ± 0.137 (25) |

LogisticRegression ConvergenceWarnings (default max_iter, not changed): 0 across the grid. Per-run values, per-fold n_pos, positive N_eff and single-class flags are in `lsa2_4_cv_runs.csv`.

## Out-of-event validation

Fit on all 1:1 rows of the training event; predict all 1:1 rows of the test event; one-hot list from the training event. 95% CI: 1000 bootstrap resamples of the test event's 5 km blocks (seed 17).

| Train → test | Model | ROC-AUC [95% CI] | PR-AUC [95% CI] |
|---|---|---|---|
| 2018-06-23 → 2017-10-10 | ExtraTrees | 0.803 [0.777, 0.826] | 0.768 [0.671, 0.829] |
| 2018-06-23 → 2017-10-10 | RandomForest | 0.802 [0.780, 0.823] | 0.770 [0.667, 0.829] |
| 2018-06-23 → 2017-10-10 | LogisticRegression | 0.663 [0.598, 0.718] | 0.646 [0.499, 0.736] |
| 2017-10-10 → 2018-06-23 | ExtraTrees | 0.814 [0.781, 0.841] | 0.788 [0.696, 0.850] |
| 2017-10-10 → 2018-06-23 | RandomForest | 0.811 [0.779, 0.838] | 0.788 [0.695, 0.848] |
| 2017-10-10 → 2018-06-23 | LogisticRegression | 0.693 [0.660, 0.728] | 0.648 [0.565, 0.710] |

Caveats: (1) the events lie in different districts, so spatial transfer and event transfer are confounded; (2) OSM completeness at 2016-01-01 differs between events (0.878 for 2018-06-23, 0.565 for 2017-10-10; C1), so dist_to_road quality differs. Out-of-event results do not affect Gate A.

## Context (not comparable by design)

| Reference | ROC-AUC |
|---|---|
| E10b (2017-08-02) | 0.815 ± 0.166 |
| E10c_static (2023) | 0.751 |

These come from different events (and pipelines); differences from v2 are not attributed to design alone (pre-registration section 9).

## Implementation specifications (not rule changes)

- Blocks and folds: `assign_spatial_blocks(block_size_m)` and `make_spatial_folds` from `src/lsa/evaluation/spatial_cv.py`; the fold loop is local because `run_spatial_cv` has no single-class handling. The module is unchanged.
- One-hot: S2 list from the dataset manifest, mapping to "other" and encoding inside each fold's pipeline. LR: StandardScaler on all encoded columns. RF: `n_jobs=-1` (prediction-invariant).
- Out-of-event fits use `random_state=17` (first project seed). Bootstrap: numpy `default_rng(17)`, percentile CI; the same block draws are used for all models in one direction.

## Limitations

- Few clusters: at 13 km the mean positive N_eff per validation fold is 2.67 (2018-06-23, 1:1); Gate A rests on 27 positive blocks.
- Labels are changes within image windows (Sin Ho 2016-02 to 2019-02); footprints are image extents.
- Streams below the HydroRIVERS threshold are missing. Border sensitivity not run (N4: China snapshot used).
