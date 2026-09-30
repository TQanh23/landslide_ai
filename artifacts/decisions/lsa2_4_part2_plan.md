# lsa2_4 part 2 plan: final model, susceptibility map, SHAP

Date: 2026-09-30. Written and committed before any part 2 computation.
Follows pre-registration `artifacts/decisions/lsa2_3_preregistration.md` (16e0958) section 5 (final model) and section 7 (thresholds and map), with the deviations already logged (S1–S6, D1–D5).
Gate A (0.7843, ACCEPT), part 1 (`5e7ccee`) and the post-hoc diagnostics (`20338ec`) are unchanged.
Experimental prototype; no operational claim; the map is a research output, not a hazard map. Labels: `HISTORICAL_EVENT`.

## 1. Final models

- **Model:** ExtraTrees `LOCKED_ET_PARAMS`, `random_state=17`, no tuning.
- **Primary:** fit on all 1:1 rows of 2018-06-23 (1149 positives and 1149 negatives).
- **Exploratory:** the same fit on all 1:1 rows of 2017-10-10. It is used for the SHAP comparison and for capture rate (b) only.
- **Input:** the model is fitted on a pandas DataFrame of encoded columns, so `feature_names_in_` is set. Columns are the numeric features in manifest order (elevation, slope, aspect, roughness, clay, gamma, dist_to_river, dist_to_road), then `landcover_2015_<code>` for the S2 list (40, 111, 112, 116, 122, 126), then `landcover_2015_other`. This is the same column order as the part 1 pipeline.
- **Datasets:** read from `artifacts/datasets/`. Their SHA256 is checked against `lsa2_3_dataset_manifest.json`, and the script stops on a mismatch.

## 2. Feature rasters and map grid

- **Map grid:** 30 m, EPSG:32648, aligned to multiples of 30 m. A map pixel is a pixel whose centre lies inside the 2018-06-23 study area (`results/lsa2_2/lsa2_2_study_area_amatya.geojson`, SHA256 checked). Pixels with land cover class 80 (permanent water) are masked (NoData), as for the samples (D3).
- **Feature rasters come from the grids the samples were drawn on.** `reduceRegions` sampled these grids:
  - elevation, slope, aspect, roughness, clay, gamma: the same `terrain_image()` as lsa2_3, on SRTM's projection at 30 m scale (EPSG:4326, transform `[0.000269494585, 0, -180.000138889, 0, -0.000269494585, 60.000138889]`), downloaded in tiles with `ee.data.computePixels` (as double);
  - landcover_2015: LC100 2015 `discrete_classification` on its native grid (EPSG:3857, 100 m, origin −20037550, 15538800).
- **Map pixel values:** each map pixel takes the value of the raster pixel that contains its centre. This is the same lookup a sample point got.
- **Distances:** computed at each map pixel centre (EPSG:32648) to the same line layers as lsa2_3:
  - roads: Vietnam and China 2016-01-01 Geofabrik snapshots, pyosmium, `highway=*`, 2018 study-area bbox + 50 km (D1, D4, D5, D5a; source SHA256 checked);
  - rivers: `data/lsa2_3/lsa2_3_rivers_2018-06-23.geojson` (SHA256 checked).
- **Raster check (gating, before any prediction):**
  - Sample the feature rasters at the 2018 training points (the 1:1 rows) and compare with the dataset values:
    - EE features: the containing pixel of each native grid;
    - distances: the containing pixel of the 30 m EPSG:32648 distance raster.
  - Report the max abs difference per feature. The range is max − min over the training points.
  - **STOP** if any continuous feature has max abs difference > 1% of its range, or if the land-cover code differs at > 1% of points.
- **Map-grid comparison (non-gating diagnostic):** the features of the 30 m map pixel containing each training point are compared with the dataset values (median, p95 and max abs difference). This shows the effect of the 30 m UTM discretisation.

## 3. Thresholds and map classes

- **Scores:** the final model's score for every map pixel.
- **Thresholds:** t_q = `np.quantile(scores, 1 − q, method='higher')` for q = 5%, 10%, 20% and 50%. A pixel is in the top q if score ≥ t_q.
- **Ties:** ET scores are discrete, so the realised area share of each class is reported next to its nominal share.
- **Classes:** top 5%, 5–10%, 10–20%, 20–50%, bottom 50%.
- **Outputs:** the PNG shows the classes only, with a percentile legend and no probabilities. The score GeoTIFF is float32; the class GeoTIFF is uint8.

## 4. Capture rates

- **Definition:** the share of the 1149 2018-06-23 positives whose map pixel is in the top 10% (or 20%) class. Positives on a masked pixel or outside the map count as not captured; their number is reported. The denominator is always 1149. The realised area share is reported with each rate.
- **(a) In-sample:** the 2018 final model's map and thresholds, 2018 positives. Labelled **INFLATED — not for claims** (the model was fitted on these points).
- **(b) Out-of-event:** the 2017-10-10 final model applied to the same 2018 feature rasters, with thresholds from that map (the training event's category list, which is identical). Capture of 2018 positives. **This is the number used in text.**
- **Caveats (b):** spatial and event transfer are confounded (different districts), and OSM completeness differs (C1: 0.878 vs 0.565).

## 5. SHAP

- **Method:** `shap.TreeExplainer(model)` with default settings. Each final model is explained over its own 1:1 data, using SHAP values for class 1.
- **Mean |SHAP| per feature:** the one-hot columns are summed per row into `landcover_2015` before taking the absolute value, giving 9 features.
- **Beeswarm:** one plot per event, on the encoded columns.
- **Rank agreement:** Spearman correlation between events on the 9 mean |SHAP| values.

## 6. Conditional analysis (fixed now)

- **If dist_to_road has the highest mean |SHAP| in either event:** run `all_minus_road` with the Gate A CV config for both events: ET locked, 1:1, 13 km blocks, 5 folds × seeds [17, 29, 41, 53, 67]. Report mean ± sd and the paired Δ (all_minus_road − full) per seed × fold. The full model must reproduce the part 1 folds.
- **Otherwise:** it is not run.

## 7. Model artifacts (CLAUDE.md invariant 7)

- **Files:** `models/lsa/v2/lsa_v2_et_2018-06-23.joblib` and `models/lsa/v2/lsa_v2_et_2017-10-10.joblib`.
- **Manifest** `models/lsa/v2/lsa_v2_manifest.json`, mirrored to `artifacts/models/`. Per model it records:
  - dataset path and SHA256;
  - ordered `feature_names_in_` and the one-hot category list;
  - n_pos / n_neg and the parameters;
  - the threshold method and values;
  - the SHA256 of the map rasters;
  - the SHA256 of the training-data `predict_proba[:, 1]` bytes (float64);
  - the git head.
- **Match check:** `experiments/lsa/v2/lsa2_4/check_lsa2_4_model_match.py` loads each model and asserts:
  - `n_features_in_` and `feature_names_in_` equal the manifest list and the encoded dataset columns;
  - the training-data prediction hash equals the stored hash.
  - Its output goes into the report.

## 8. Outputs

- **Results:** `results/lsa2_4/lsa2_4_part2_*`:
  - score and class GeoTIFFs;
  - PNG map;
  - SHAP tables and beeswarms;
  - capture rates;
  - raster check;
  - result JSON, environment and artifact manifest;
  - report (max 1.5 pages).
- **Mirrors:** `artifacts/results/lsa2_4/` gets the report, SHAP tables, model manifest and a downsampled PNG. A GeoTIFF is mirrored only if it is ≤ 20 MB; otherwise its size and SHA256 are reported.
