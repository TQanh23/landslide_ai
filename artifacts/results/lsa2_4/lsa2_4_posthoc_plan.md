# lsa2_4 post-hoc diagnostics plan

Date: 2026-09-30. Status: **POST-HOC. Not pre-registered.** Written and committed before any of these analyses is run.
Part 1 (`5e7ccee`) and Gate A (mean ROC-AUC 0.7843, ACCEPT) are unchanged. Nothing here feeds back into Gate A, the pre-registered tables or any committed result.
Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.

## 1. Feature-subset baselines

- **CV (identical to Gate A):** ExtraTrees `LOCKED_ET_PARAMS`, 1:1, 13 km blocks, `StratifiedGroupKFold` 5 folds × seeds [17, 29, 41, 53, 67], seed = model `random_state`. Blocks and folds come from `src/lsa/evaluation/spatial_cv.py`. The run covers both events (2018-06-23 and 2017-10-10).
- **Feature sets:**
  - `lonlat_only`: x, y in EPSG:32648 (dataset columns `x`, `y`, checked against a pyproj transform of lon/lat).
  - `elevation_only`: elevation.
  - `all_minus_elevation`: all pre-registered features except elevation, with land cover one-hot encoded per S2 inside the fold pipeline.
- **Full-model reference:** the full model is re-run in the same script and must reproduce `lsa2_4_cv_runs.csv` (ET, 1:1, primary_13km) exactly; otherwise the script stops.
- **Reported:** mean ± sd of ROC-AUC and PR-AUC over valid runs. Also the paired difference (baseline − full) per seed × fold, whose folds are identical by construction, with the mean and sd of the differences.

## 2. Out-of-event CI sensitivity

- The part 1 bootstrap is repeated with **13 km blocks** of the test event instead of 5 km. Settings are unchanged: 1000 reps, numpy `default_rng(17)`, percentile 2.5/97.5, all three models, both directions, and model `random_state=17`.
- The point AUCs must equal those in `lsa2_4_out_of_event.csv`.
- The 13 km CIs are reported next to the 5 km CIs. **The 5 km CIs remain the pre-registered result.**

## 3. Interpretation rules (fixed now)

Δ = baseline mean ROC-AUC − full-model mean ROC-AUC, computed for the same event and configuration. "Within 0.03" means |Δ| ≤ 0.03.

- **lonlat_only within 0.03 of the full model:** geography still dominates. This is stated as the main RQ2 caveat.
- **elevation_only within 0.03 of the full model:** the other features add little. This is stated in the results.
- **Otherwise:** the gaps (full − lonlat_only, full − elevation_only) are reported as the contribution beyond location and beyond elevation.
- `all_minus_elevation` is descriptive only (Δ reported; no rule attached).
- The rules are applied per event. No further analyses are added based on these results.

## 4. Outputs

- **Results:** in `results/lsa2_4/` with the `lsa2_4_posthoc_` prefix:
  - `baselines_runs.csv`
  - `baselines_summary.csv`
  - `ooe_ci_sensitivity.csv`
  - `report.md` (max 1 page)
- **Mirrors:** the part 1 and post-hoc outputs are mirrored to `artifacts/results/lsa2_4/`. This plan is mirrored to `artifacts/decisions/`.
- **Script:** `experiments/lsa/v2/lsa2_4/run_lsa2_4_posthoc.py`.
