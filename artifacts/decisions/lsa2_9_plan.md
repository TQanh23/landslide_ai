# lsa2_9 plan: package the lsa2_8 model for a service (no new model, no new metric)

Date: 2026-12-19. Written and committed before the script runs. Deviations go to `artifacts/decisions/lsa2_9_deviations.md`. Base: `c60d0b0`. Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.

## 1. Purpose

lsa2_8 left a model file (`models/lsa/v2/lsa_v2_et_yenbai_lsa2_8.joblib`, gitignored, only on the machine that ran it) and three rasters. A service in the product app (`TQanh23/lews-app`, `backend/lews/lsa`) should load that model, check it, answer point and feature queries, and be tested on the recorded points. lsa2_9 writes the small, committed pack that makes this possible. It fits no other model, tunes nothing and computes no new metric: every number checked here already exists in lsa2_7 or lsa2_8.

## 2. Rules

1. **Model.** The lsa2_8 model only. If the lsa2_8 file is present and its SHA256 equals the lsa2_8 manifest, it is used (`IDENTICAL_FILE`). Otherwise the script refits `ExtraTreesClassifier(**manifest.params)` on the TRAIN rebuilt by `check_lsa2_8_model_match.rebuild_train` (same code, unchanged) and saves it to `results/lsa2_9/` (gitignored) as `REBUILT`. In both cases G1 must pass.
2. **Gates (all must pass; any FAIL stops before the pack is written).**
   - G0: SHA256 of both lsa2_3 datasets, the Yen Bai polygon and the lsa2_5 positives file equal the lsa2_8 manifest.
   - G1 (invariant 7): `feature_names_in_` and `n_features_in_` equal the manifest and the TRAIN columns encoded from the manifest lists; n_pos/n_neg equal; `predict_proba` on TRAIN (float64, `n_jobs=1`) reproduces `training_prediction_sha256`.
   - G2 (reproduction, not a new metric): ROC-AUC on the 2,122 Trạm Tấu test rows equals `lsa2_7_tt_metrics.csv` (13 km, ExtraTrees) exactly.
   - G3 (reproduction): reading `lsa2_8_classes_yenbai.tif` at the 1,258 Trạm Tấu and 1,170 Mù Cang Chải positives by WGS84 lon/lat (the way the service will read it) gives the top 10% and top 20% capture of `lsa2_8_capture.csv` exactly.
3. **Descriptive only (no gate).** Raster score at the pixel versus the model on the point's own features: correlation, mean absolute difference, agreement of the top 10% / top 20% classes. These show how far the two service paths (`/point` reads the map, `/predict` runs the model) can differ; they are not accuracy.
4. **Training domain.** Per numeric feature the TRAIN [min, max] and the land-cover classes present in TRAIN, the lsa2_8 rule 5 definition, written to the model card for the service's outside-domain flag.

## 3. Outputs

- Code: `experiments/lsa/v2/lsa2_9/run_lsa2_9_package.py` (run from the repo root).
- `results/lsa2_9/` mirrored to `artifacts/results/lsa2_9/`: `lsa2_9_train_encoded.parquet` (5,924 TRAIN rows, the 15 encoded columns + `label`), `lsa2_9_reference_points.parquet` (Trạm Tấu test rows and Mù Cang Chải positives: set, id, label, lon, lat, x, y, 9 raw features), `lsa2_9_model_card.json` (feature lists, one-hot, params, hashes, training domain, province thresholds of `lsa2_8_thresholds.csv`, expected G2/G3 values, interpretation sentences of lsa2_8), `lsa2_9_gate_result.json`, `lsa2_9_descriptive.csv`, `lsa2_9_environment.json`, `lsa2_9_report.md` (also `reports/`).
- No change to any lsa2_x or LSA v1 file.

## 4. Interpretation (fixed)

The service ranks relative susceptibility inside Yên Bái as the lsa2_8 map does; it is not a hazard map, not a probability of a landslide and not a warning. Transfer performance stays the lsa2_7 result (Trạm Tấu ROC-AUC 0,798 [0,765; 0,831]). G2 and G3 show that the packaged model and map are the ones evaluated, nothing more.
