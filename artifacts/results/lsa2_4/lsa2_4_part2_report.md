# lsa2_4 part 2 report: final model, susceptibility map, SHAP

Date: 2026-09-30. Plan: `artifacts/decisions/lsa2_4_part2_plan.md` (a68261f); pre-registration sections 5 and 7 (16e0958). Gate A 0.7843 (ACCEPT) unchanged. Experimental prototype; the map ranks pixels relative to each other and is not a hazard map or a probability of failure. Labels: `HISTORICAL_EVENT`.

## Raster check (gating): PASS

Features re-sampled from the downloaded rasters at the 2298 training points (1:1) vs the dataset. EE features: the sampling grids (SRTM projection at 30 m; LC100 EPSG:3857 100 m). Distances: containing 30 m EPSG:32648 pixel. Limit: max |diff| ≤ 1% of range; land cover ≤ 1% of points. Last column (non-gating): value of the 30 m map pixel containing the point.

| Feature | Max abs diff | % of range | Map pixel: median / p95 abs diff |
|---|---|---|---|
| elevation | 0 | 0.000% | 0 / 23 |
| slope | 0 | 0.000% | 0 / 9 |
| aspect | 0 | 0.000% | 0 / 36 |
| roughness | 0 | 0.000% | 0 / 12 |
| clay | 0 | 0.000% | 0 / 1 |
| gamma | 0 | 0.000% | 0 / 0.196 |
| dist_to_river | 21.21 | 0.739% | 7.01 / 15.2 |
| dist_to_road | 21.17 | 0.110% | 6.91 / 15.3 |
| landcover_2015 | 0.00% of points differ | — | 3.13% of points |

## Final model and map

ExtraTrees `LOCKED_ET_PARAMS`, random_state 17, fit on all 1:1 rows of 2018-06-23 (1149 + 1149), 15 encoded columns. Map: 30 m EPSG:32648 grid, 3,104,869 pixels in the study area, 5,050 masked as water (class 80), 199 masked for missing source data, 3,099,620 scored. Classes by pixel percentile; ties (discrete ET scores) make realised areas differ slightly from nominal.

| Top q | Threshold score (2018 model) | Realised area | Threshold (2017 model on 2018 raster) | Realised area |
|---|---|---|---|---|
| 5% | 0.780 | 5.4% | 0.760 | 5.5% |
| 10% | 0.700 | 10.7% | 0.690 | 10.8% |
| 20% | 0.580 | 20.9% | 0.590 | 20.7% |
| 50% | 0.330 | 50.8% | 0.340 | 51.3% |

## Capture rates (share of the 1149 2018-06-23 positives in the top class)

| Variant | Top 10% | Top 20% | Positives on masked pixels |
|---|---|---|---|
| (a) in-sample: 2018 model, 2018 positives — **INFLATED - not for claims** | 86.9% (area 10.7%) | 93.6% (area 20.9%) | 0 |
| (b) out-of-event: 2017 model on 2018 raster, 2018 positives — **used in text** | 39.1% (area 10.8%) | 58.2% (area 20.7%) | 0 |

Only (b) is used in text. Caveats for (b): the 2017-10-10 model was trained in other districts, so spatial and event transfer are confounded; OSM completeness differs (C1: 0.878 vs 0.565). Post-hoc (20338ec): in 2017-10-10 location alone matches the full model in CV (main RQ2 caveat).

## SHAP (TreeExplainer, class 1, each model on its own 1:1 data; one-hot summed into landcover_2015)

| Rank | 2018-06-23 | mean abs SHAP | 2017-10-10 | mean abs SHAP |
|---|---|---|---|---|
| 1 | aspect | 0.1356 | aspect | 0.1388 |
| 2 | slope | 0.0605 | dist_to_road | 0.0710 |
| 3 | elevation | 0.0586 | slope | 0.0633 |
| 4 | gamma | 0.0552 | roughness | 0.0588 |
| 5 | roughness | 0.0538 | elevation | 0.0510 |
| 6 | landcover_2015 | 0.0450 | landcover_2015 | 0.0486 |
| 7 | dist_to_road | 0.0408 | gamma | 0.0441 |
| 8 | clay | 0.0387 | dist_to_river | 0.0387 |
| 9 | dist_to_river | 0.0386 | clay | 0.0267 |

Rank agreement between events: Spearman ρ = 0.650 (p = 0.058, 9 features). SHAP explains the fitted models, not causal drivers.

Conditional all_minus_road: top feature {'2018-06-23': 'aspect', '2017-10-10': 'aspect'}; **not fired** (dist_to_road is not the top feature in either event); not run.

## Model artifacts (invariant 7)

Models `models/lsa/v2/lsa_v2_et_<event>.joblib`, manifest `models/lsa/v2/lsa_v2_manifest.json` (mirrored to `artifacts/models/`). Match check output:

```
2018-06-23 model_sha256: OK
2018-06-23 dataset_sha256: OK
2018-06-23 n_features_in_: OK
2018-06-23 feature_names_in_ == manifest: OK
2018-06-23 feature_names_in_ == encoded dataset columns: OK
2018-06-23 n_pos/n_neg: OK
2018-06-23 training_prediction_sha256: OK
2018-06-23 n_features_in_=15 rows=2298
2017-10-10 model_sha256: OK
2017-10-10 dataset_sha256: OK
2017-10-10 n_features_in_: OK
2017-10-10 feature_names_in_ == manifest: OK
2017-10-10 feature_names_in_ == encoded dataset columns: OK
2017-10-10 n_pos/n_neg: OK
2017-10-10 training_prediction_sha256: OK
2017-10-10 n_features_in_=15 rows=6820
MODEL MATCH CHECK: PASS
```
