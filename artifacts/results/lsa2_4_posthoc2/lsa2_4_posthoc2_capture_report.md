# lsa2_4 post-hoc 2, parts B and C: capture-rate uncertainty and road sensitivity (POST-HOC)

Date: 2026-09-30. Plan: `artifacts/decisions/lsa2_4_posthoc2_plan.md` (e3b6fd0), committed before running. Diagnostics only: part 2 thresholds, maps and capture rates are unchanged. Experimental prototype; the map ranks pixels and is not a hazard map. Labels: `HISTORICAL_EVENT`.

## B. Capture-rate uncertainty (part 2 thresholds fixed)

Scope: the 1149 positives of 2018-06-23 in 27 13 km blocks; 2000 block-bootstrap reps (default_rng(17)); area fixed, so lift CI = capture CI / area. Point captures reproduce part 2 exactly: True (reference: part 2 result JSON; deviation D1, `artifacts/decisions/lsa2_4_posthoc2_deviations.md`).

| Variant | Top | Capture | 95% CI | Real area | Lift | Lift 95% CI |
|---|---|---|---|---|---|---|
| (b) out-of-event: 2017 model on 2018 raster — used in text | 10% | 39.1% | [30.2%, 48.8%] | 10.8% | 3.63 | [2.80, 4.53] |
| (b) out-of-event: 2017 model on 2018 raster — used in text | 20% | 58.2% | [50.9%, 65.7%] | 20.7% | 2.82 | [2.46, 3.18] |
| (a) in-sample: 2018 model — INFLATED, comparison only | 10% | 86.9% | [83.6%, 89.4%] | 10.7% | 8.10 | [7.80, 8.34] |
| (a) in-sample: 2018 model — INFLATED, comparison only | 20% | 93.6% | [91.3%, 95.2%] | 20.9% | 4.47 | [4.36, 4.55] |

Only (b) is used in text; (a) is in-sample and INFLATED, shown for comparison only.

## C. Capture (b) without dist_to_road

2017-10-10 ExtraTrees without dist_to_road (14 encoded columns, random_state 17), fit on all 1:1 rows, scored on the 2018-06-23 raster; thresholds recomputed on its own scores. Map gate (full 2017 model on the rebuilt features reproduces the part 2 score GeoTIFF exactly): True.

| Top | Threshold (no road) | Real area | Capture (no road) | 95% CI | Lift | Capture (full, B) | Drop (full − no road) | Drop 95% CI | Rule |
|---|---|---|---|---|---|---|---|---|---|
| 10% | 0.760 | 10.2% | 34.5% | [28.7%, 40.0%] | 3.38 [2.82, 3.92] | 39.1% | +4.6 pp | [-0.5, +11.7] pp | **ROBUST_TO_ROAD** |
| 20% | 0.650 | 20.4% | 58.1% | [50.8%, 65.0%] | 2.84 [2.48, 3.18] | 58.2% | +0.1 pp | [-4.5, +3.9] pp | **ROBUST_TO_ROAD** |

Rules (plan): ROBUST_TO_ROAD if the drop CI includes 0 or the drop ≤ 5 pp; ROAD_DEPENDENT if the drop > 10 pp and the CI excludes 0; PARTIAL otherwise.

## Model artifact (invariant 7)

`models/lsa/v2/sensitivity/lsa_v2_sens_et_noroad_2017-10-10.joblib`, manifest `models/lsa/v2/sensitivity/lsa_v2_sens_noroad_manifest.json` (mirrored to `artifacts/models/sensitivity/`). Match check:

```
noroad_2017-10-10 model_sha256: OK
noroad_2017-10-10 dataset_sha256: OK
noroad_2017-10-10 n_features_in_: OK
noroad_2017-10-10 feature_names_in_ == manifest: OK
noroad_2017-10-10 feature_names_in_ == encoded dataset columns: OK
noroad_2017-10-10 n_pos/n_neg: OK
noroad_2017-10-10 training_prediction_sha256: OK
noroad_2017-10-10 n_features_in_=14 rows=6820
MODEL MATCH CHECK: PASS
```

Disk: start C 3.911 GB / D 43.989 GB; after B C 3.911 GB / D 43.989 GB; after C map C 3.856 GB / D 43.938 GB; end C 3.856 GB / D 43.933 GB
