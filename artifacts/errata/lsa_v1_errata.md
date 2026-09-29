# LSA v1.0 — Errata

Status: **LSA v1.0 is SUPERSEDED** (decision record: `results/lsa2_1/lsa2_1_decision_record.md`,
mirrored at `artifacts/gates/lsa2_1_decision_record.md`; gate: `artifacts/gates/lsa2_1_gate_result.json`).

This file records known defects. It does **not** change v1: `models/lsa/v1/` (including `lsa_v1_manifest.json`),
`results/m5/`, `results/m6/` and `results/m3_7/` are kept byte-identical, so `scratch/verify_frozen_integrity.py`
still passes. Do not retrain or modify v1; new LSA work goes to the lsa2_x branch.

## E1. Decision: LSA v1.0 superseded (decision record, section 5)

The high AUC reported for v1 (M6: ROC-AUC 0.9998 under 5 km spatial CV) reflects the geographic separation
between the event area and the rest of the province, not landslide susceptibility. The lsa2_1 shortcut probe
identified three inflation mechanisms, by impact:

1. negative-sample geography (location alone: ROC-AUC 0.9995; static features drop from 0.909 to 0.690 with
   negatives within 20 km of a positive);
2. climate-pixel fingerprint (in the local 2023 set, ERA5 pixel identity alone: 0.931);
3. temporal-window mismatch between negatives (to 2023-12-31) and 2023 positives (to 2023-08-04).
The NaN shortcut of the 2017 rows is a secondary factor. The v1 models and artifacts are kept unchanged:
nothing is deleted, modified or retrained.

## E2. `rainfall_mean_annual` is ×24 too large (decision record, section 6)

M3.6 stores GPM IMERG V07 `precipitation` as a **daily total (mm/day)** (half-hourly mm/hr × 0.5 h, summed per
day). `experiments/lsa/m3/run_m3_7_aggregation.py` treats these values as hourly intensities and computes
`mean(daily values) × 24 × 365.25`. The correct factor is `× 365.25`. Every `rainfall_mean_annual` value in
M3.7, M5 and downstream is 24× too large; corrected value = stored value / 24 (about 1,700–2,000 mm/year).
Evidence: `results/lsa2_1/lsa2_1_rainfall_unit_check.md` (verdict `UNIT_BUG_CONFIRMED`). A constant factor does
not change value ordering, so tree-model rankings and AUCs are expected to be unaffected; physical
interpretation (values, thresholds, SHAP in physical units) is wrong.

## E3. `lsa_v1_manifest.json` misdescribes the training data of the frozen models (decision record, section 6)

`models/lsa/v1/lsa_v1_manifest.json` gives `training_dataset: results/m5/temporally_valid_dataset.parquet`
(dataset hash `9051c8df…d711`). The frozen models do not match that dataset (verified 2026-09-28):

- `models/lsa/v1/extra_trees.joblib` (primary model `ExtraTrees_alone`) has **50 input features**
  (`frozen_config.json` → `feature_cols`), e.g. `temperature_2m_mean_c`, `rainfall_3d_mm_source1`,
  `max_rainfall_intensity_3d_mm_hr`, `slope_deg_mean`, `B2`, `ExG`. M5 has 14 predictors with different names.
- The feature set comes from `prepared_data/` (`train.csv`, `val.csv`, `test.csv`), built from
  `satelite_data/data/master_dataset/YenBai_001_master_dataset_without_fos_labeled_2017_2023.csv`
  (`prepared_data/config.json`): a **daily time series at a single location** (`YenBai_001`, 21.81 N, 104.08 E),
  not a spatial point dataset.
- The split is **chronological by year**, not random: train 2017–2021 (1,826 days, 3 positive days),
  validation 2022 (365 days, 0 positive days), test 2023 (364 days, 3 positive days). The day counts are
  roughly 70/15/15, but the split is by year.
- It is **not** `YenBai_LSA_spatial_dataset.csv` (28 columns: lon, lat, 25 predictors, label) and not a random
  70/15/15 split with 48 features, as had been assumed before this check.

Consequence: the M6/M9 evaluation of ExtraTrees on M5 (ROC-AUC 0.9998) was not an evaluation of the frozen
`extra_trees.joblib`. The manifest's `training_dataset`, `dataset_hash` and `evaluation_protocol` fields should
be read with this erratum; the file itself is not edited.

## E4. What `models/lsa/v1/` contains, where it came from, and what it does not correspond to

Evidence: `results/lsa2_1/lsa2_1_v1_provenance_audit.md` (+ `lsa2_1_v1_model_hashes.csv`,
`lsa2_1_v1_model_features.csv`), produced read-only by `experiments/lsa/v2/run_lsa2_1_v1_provenance_audit.py`.

- **Contents.** Six models (`extra_trees`, `xgboost`, `lightgbm`, `random_forest`, `logreg` + `logreg_scaler`),
  all with the same 50 input features as `frozen_config.json` → `feature_cols` (none is an M5 column; `logreg`
  stores no names but has 50 inputs and its scaler stores exactly these names).
- **Origin.** Each file is byte-identical (SHA256) to the same-named file in `trained_models/` (dated
  2026-08-24), and `artifacts/hashes/migration_manifest.json` records each as copied from `trained_models/` in
  the 2026-09-24 reorganization. `lsa_v1_manifest.json` has no counterpart in `trained_models/`; it was
  generated during the reorganization and attached the M5/M6–M9 description to these files.
- **Not M6–M9.** The files predate M5 (2026-09-18) and M6 (2026-09-18). M6–M9 fit ExtraTrees inside
  cross-validation only and save no model: **no fitted M6-M9 LSA model artifact exists.**
- **Other model on disk.** `LSA_ensemble/outputs/models/best_model_ET_REDUCED-PHYSICAL.pkl` (2026-09-09) is a
  different model: ExtraTrees (`random_state=42`) on 13 REDUCED-PHYSICAL features, fitted on all rows of the legacy
  `YenBai_LSA_spatial_dataset.csv` (pre-M3.6 values) by `LSA_ensemble/04_spatial_susceptibility_models_v2.ipynb`.
  It is not fitted on M5 and is not part of `models/lsa/v1/`.
- **Threshold and test metrics belong to the daily model.** `primary_threshold` 0.0555, `ensemble_configs` and
  `feature_schema` (50 features) in `lsa_v1_manifest.json`, and the test metrics in `models/lsa/v1/test_results.csv`
  (ExtraTrees at 0.0555 on the 2023 daily test year: ROC-AUC 0.817, PR-AUC 0.028, recall 0.0, 9 false alarms),
  describe the single-location daily model, not an LSA susceptibility model. The manifest itself holds no test
  metrics. The "primary model `ExtraTrees_alone`, threshold 0.0555" wording in CLAUDE.md invariant 1 refers to
  these files.
- **What the checks confirm.** `scratch/verify_frozen_integrity.py` checks these files' SHA256,
  `src/lsa/model/frozen_loader.py` loads them, and `scratch/test_src_imports.py` checks the manifest's
  `model_version`/`freeze_milestone` fields. Passing them confirms the artifacts are unchanged, not that they are
  a valid LSA model.

## E5. Duplicate days in raw GPM feed into `rainfall_mean_annual`

Evidence: `results/lsa2_1/lsa2_1_v1_provenance_audit.md` section 4, `lsa2_1_gpm_duplicate_days.csv`,
`lsa2_1_gpm_dedup_effect.csv`. In `data/m3_6_corrected/raw/rainfall/`, 2023-12-31 appears twice for all
1,198 negatives (1,198 extra records out of 4,501,558; `gpm_miss_0.csv` and `rainfall_chunk_4471250.csv`;
duplicate values identical). M3.7 does not de-duplicate GPM, so that day counts twice in the 2023 mean.
Recomputing the 5 unit-check rows with de-duplication (report only; M3.7/M5 not modified) changes
`rainfall_mean_annual` by at most 3.3e-4 relative (≈ 0.7 mm/year after the ×24 correction of E2): negligible.
Positives are not affected (their windows end before 2023-12-31). Other raw sources with `*_miss_*` files
(ERA5 temperature, soil moisture) were not checked for duplicates.
