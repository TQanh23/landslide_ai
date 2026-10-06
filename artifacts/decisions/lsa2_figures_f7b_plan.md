# lsa2_figures F7b plan: mean |SHAP| of the slope group (slope + roughness)

Date: 2026-10-06. Status: **POST-HOC, DESCRIPTIVE; written and committed before any computation.** This plan is never edited; a step that cannot be done as written gets a deviation note in `artifacts/decisions/lsa2_figures_f7b_deviations.md`, committed before continuing. No model is fitted, no AUC or capture is computed and the feature set is not changed. F7 and every closed result (lsa2_3 to lsa2_6, figures F1 to F9) stay unchanged. Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.

Purpose: F7 (`lsa2_fig_F7_shap_mean_abs`) shows mean |SHAP| per feature. lsa2_6 found Spearman ρ ≈ 0.95 between slope and roughness in both events, so the contribution of terrain steepness is split across two features in F7. F7b reports the slope group (slope + roughness) as one quantity next to aspect.

## 1. Models

Exactly the two final models in `models/lsa/v2/lsa_v2_manifest.json`:
- `models/lsa/v2/lsa_v2_et_2018-06-23.joblib`
- `models/lsa/v2/lsa_v2_et_2017-10-10.joblib`

No refit. The models in `models/lsa/v2/sensitivity/` are not used.

## 2. Rows

The same rows used for SHAP in lsa2_4 part 2 (`shap_event` in `experiments/lsa/v2/lsa2_4/run_lsa2_4_part2.py`): for each model, the rows of its own event with `ratio_set == "1:1"` (2,298 rows for 2018-06-23, 6,820 rows for 2017-10-10), read from `artifacts/datasets/lsa2_3_dataset_<event>.parquet` and one-hot encoded with the categories in the model manifest (the lsa2_4 encoding).

## 3. Checks before computing (stop on any mismatch)

The checks of `experiments/lsa/v2/lsa2_4/check_lsa2_4_model_match.py`, repeated:
- SHA256 of each model file and each dataset matches the manifests;
- `n_features_in_ == 15`;
- `feature_names_in_` matches the manifest and the encoded columns, in order;
- n_pos and n_neg of the rows match the manifest (1,149 / 1,149 and 3,410 / 3,410);
- the SHA256 of `predict_proba` on the training rows matches `training_prediction_sha256`.

## 4. SHAP

`shap.TreeExplainer(model)(X)` with default settings; class-1 values (`values[:, :, 1]` when 3-D), as in `shap_event`.

**Reproduction gate (stop on mismatch).** The recomputed mean |SHAP| of the 9 features (one-hot columns summed into `landcover_2015` per point, then absolute value, then mean) must match `artifacts/results/lsa2_4/lsa2_4_part2_shap_mean_abs.csv` within |difference| ≤ 1e-9 for both events. This guarantees F7b is computed on the same SHAP array as F7.

## 5. Grouping

For each point i: SHAP_group(i) = SHAP_slope(i) + SHAP_roughness(i). Then the absolute value and the mean: mean_i |SHAP_group(i)|. This is the same per-point sum used in part 2 to merge the one-hot columns into `landcover_2015`.

## 6. Reported quantities (per event)

- mean |SHAP| of the slope group, of aspect, and of slope and roughness individually;
- the sum of the two individual values, to show cancellation on grouping (grouped value ≤ sum);
- the rank of the slope group among 8 groups: aspect, slope group, elevation, gamma, landcover_2015, dist_to_road, clay, dist_to_river (rank by mean |SHAP|, `method="min"`).

## 7. Interpretation rules (fixed now)

- Results are reported as they come out, including if the slope group exceeds aspect in one or both events.
- No feature is removed, merged or changed in the model; F7b does not replace F7.
- No confidence interval is computed, so the difference between the slope group and aspect is a point estimate only; the caption says so.
- SHAP describes the fitted model, not physical causation; the lsa2_4 UNRESOLVED conclusion on aspect is unchanged.
- No further analysis is added on the basis of this result.

## 8. Outputs

Run through the Part B cell of `experiments/lsa/v2/figures/lsa2_figures.ipynb` (`RUN_PART_B = True`):
- `results/lsa2_figures/lsa2_fig_F7b_shap_slope_group.png`, `.pdf` and `.csv`, mirrored to `artifacts/figures/lsa2/`;
- one F7b row added to `artifacts/figures/lsa2/lsa2_figures_manifest.csv` (sources: the two datasets, the model manifest and the part 2 CSV, with SHA256, plus this plan's commit hash);
- every number printed on the figure is checked against the CSV, as for F1 to F9.

Text files are written with LF line endings.
