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
