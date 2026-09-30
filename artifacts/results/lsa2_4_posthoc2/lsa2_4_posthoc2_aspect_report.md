# lsa2_4 post-hoc 2, part A: aspect diagnosis (POST-HOC)

Date: 2026-09-30. Plan: `artifacts/decisions/lsa2_4_posthoc2_plan.md` (e3b6fd0), committed before running. Diagnostics only: Gate A (0.7843), part 1, post-hoc 1 and part 2 are unchanged; the A3 models never replace the primary model. Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.

## A1. SHAP(aspect) by sector (final part 2 models, own 1:1 data, slope ≥ 5°)

Part 2 SHAP arrays reused: yes. Aspect convention: Horn aspect clockwise from north vs EE aspect band, median circular |diff| 2.6° (counterclockwise from N: 89.6°; from E: 85.5°; 8,463,462 pixels) → **confirmed**. CI: 2000 block-bootstrap reps, 13 km blocks.

| Event | Sector | n_pos | n_neg | Mean SHAP(aspect) | 95% CI | Freq. ratio | Favoured |
|---|---|---|---|---|---|---|---|
| 2018-06-23 | N | 11 | 137 | -0.2842 | [-0.3051, -0.2633] | 0.08 |  |
| 2018-06-23 | NE | 26 | 134 | -0.1906 | [-0.2085, -0.1737] | 0.19 |  |
| 2018-06-23 | E | 152 | 144 | +0.0101 | [-0.0089, +0.0265] | 1.03 |  |
| 2018-06-23 | SE | 318 | 151 | +0.1103 | [+0.0987, +0.1182] | 2.05 | yes |
| 2018-06-23 | S | 341 | 126 | +0.1266 | [+0.1155, +0.1346] | 2.63 | yes |
| 2018-06-23 | SW | 242 | 130 | +0.0821 | [+0.0604, +0.0963] | 1.81 | yes |
| 2018-06-23 | W | 50 | 155 | -0.1109 | [-0.1399, -0.0818] | 0.31 |  |
| 2018-06-23 | NW | 6 | 136 | -0.2715 | [-0.2847, -0.2562] | 0.04 |  |
| 2017-10-10 | N | 16 | 456 | -0.3050 | [-0.3193, -0.2888] | 0.03 |  |
| 2017-10-10 | NE | 87 | 418 | -0.1908 | [-0.2120, -0.1695] | 0.20 |  |
| 2017-10-10 | E | 296 | 400 | -0.0158 | [-0.0385, +0.0019] | 0.71 |  |
| 2017-10-10 | SE | 968 | 409 | +0.1193 | [+0.1049, +0.1281] | 2.28 | yes |
| 2017-10-10 | S | 1146 | 430 | +0.1318 | [+0.1168, +0.1406] | 2.57 | yes |
| 2017-10-10 | SW | 724 | 436 | +0.0695 | [+0.0508, +0.0817] | 1.60 | yes |
| 2017-10-10 | W | 141 | 357 | -0.1135 | [-0.1326, -0.0949] | 0.38 |  |
| 2017-10-10 | NW | 23 | 377 | -0.2804 | [-0.2950, -0.2655] | 0.06 |  |

Blocks in scope: 2018-06-23: 32 (2259 points); 2017-10-10: 36 (6684 points).

## A2. Illumination check

Sun at 10:30 UTC+7 on the footprint District's post-image date (Table 2), at the footprint centroid (NOAA). Hillshade from Horn slope/aspect on the part 2 SRTM grid; negatives take the event median geometry.

| Event | Median sun azimuth | Median sun elevation | AUC hillshade (i) all | AUC (ii) slope ≥ 20° |
|---|---|---|---|---|
| 2018-06-23 | 141.8° | 43.5° | 0.777 | 0.774 |
| 2017-10-10 | 153.0° | 40.5° | 0.793 | 0.794 |

Per District: Sin Ho (2018-06-23) post 2019-02-07, n 680, azimuth 141.6°; Tam Duong (2018-06-23) post 2018-11-03, n 159, azimuth 151.0°; Than Uyen (2018-06-23) post 2018-11-03, n 310, azimuth 151.1°; Da Bac (2017-10-10) post 2017-12-19, n 1025, azimuth 153.2°; Phu Yen (2017-10-10) post 2017-12-19, n 1127, azimuth 153.0°; Tram Tau (2017-10-10) post 2017-12-19, n 1258, azimuth 152.9°.

## A3. Aspect as (sin, cos): diagnostic only

| Event | CV ROC-AUC sin/cos (mean ± sd) | Part 1 baseline | Paired Δ vs part 1 | Aspect rank (mean abs SHAP) |
|---|---|---|---|---|
| 2018-06-23 | 0.796 ± 0.029 | 0.784 | +0.011 ± 0.011 | 1 of 9 |
| 2017-10-10 | 0.833 ± 0.042 | 0.819 | +0.014 ± 0.008 | 1 of 9 |

A3 SHAP ranks: 2018-06-23: aspect 0.205, elevation 0.053, slope 0.052, gamma 0.046, roughness 0.043, landcover_2015 0.036, dist_to_road 0.035, dist_to_river 0.031, clay 0.030; 2017-10-10: aspect 0.198, slope 0.065, dist_to_road 0.058, roughness 0.049, elevation 0.046, landcover_2015 0.042, gamma 0.034, dist_to_river 0.031, clay 0.021.

## Interpretation rules (fixed in the plan)

- **2018-06-23:** favoured sectors ['SE', 'S', 'SW']; all within ±45° of 141.8°: False; AUC (ii) 0.774. ILLUMINATION_CONSISTENT: False. A3 aspect rank 1 → ENCODING_ARTIFACT_CONTRIBUTES: False.
- **2017-10-10:** favoured sectors ['SE', 'S', 'SW']; all within ±45° of 153.0°: False; AUC (ii) 0.794. ILLUMINATION_CONSISTENT: False. A3 aspect rank 1 → ENCODING_ARTIFACT_CONTRIBUTES: False.
- **Overall fired:** UNRESOLVED.

## Assumptions and checks

- A2: Amatya Footprint.shp has no dates; each footprint takes the Table 2 post-image date of its District (one District per footprint), from the lsa2_2 transcription.
- A2: nominal 10:30 UTC+7 acquisition time (actual scene times not available); NOAA algorithm (pvlib not installed), elevation without refraction.
- A2: "part 2 30 m elevation raster" = the SRTM elevation band on part 2's download grid (1 arc-second, EPSG:4326); 2017-10-10 downloaded on the same grid.
- A2: negatives take the median sun azimuth/elevation of their event's positives.
- A2: Phu Yen lists post-image dates 2017-12-19/2017-12-22 (Table 2); the first (2017-12-19) is used.
- A2: Tram Tau lists post-image dates 2017-12-19/2017-12-22 (Table 2); the first (2017-12-19) is used.
- A2: Huong Hua lists post-image dates 2020-12-28/29 (Table 2); the first (2020-12-28) is used.
- A2: 59 positives of 2018-06-23 lie in more than one own-District footprint; the lowest-index footprint is used.
- A2: 196 positives of 2017-10-10 lie in more than one own-District footprint; the lowest-index footprint is used.
- A2 (2017-10-10): using the second listed date changes the sun azimuth by at most 0.38° and elevation by 0.18°.

Model artifacts (invariant 7): `models/lsa/v2/sensitivity/`, manifest mirrored to `artifacts/models/sensitivity/`. Match check:

```
aspect_sincos_2018-06-23 model_sha256: OK
aspect_sincos_2018-06-23 dataset_sha256: OK
aspect_sincos_2018-06-23 n_features_in_: OK
aspect_sincos_2018-06-23 feature_names_in_ == manifest: OK
aspect_sincos_2018-06-23 feature_names_in_ == encoded dataset columns: OK
aspect_sincos_2018-06-23 n_pos/n_neg: OK
aspect_sincos_2018-06-23 training_prediction_sha256: OK
aspect_sincos_2018-06-23 n_features_in_=16 rows=2298
aspect_sincos_2017-10-10 model_sha256: OK
aspect_sincos_2017-10-10 dataset_sha256: OK
aspect_sincos_2017-10-10 n_features_in_: OK
aspect_sincos_2017-10-10 feature_names_in_ == manifest: OK
aspect_sincos_2017-10-10 feature_names_in_ == encoded dataset columns: OK
aspect_sincos_2017-10-10 n_pos/n_neg: OK
aspect_sincos_2017-10-10 training_prediction_sha256: OK
aspect_sincos_2017-10-10 n_features_in_=16 rows=6820
MODEL MATCH CHECK: PASS
```

Disk: start C 3.852 GB / D 43.928 GB; after A1 C 3.852 GB / D 43.928 GB; after A2 C 3.832 GB / D 43.911 GB; after A3 C 3.813 GB / D 43.855 GB; end C 3.813 GB / D 43.855 GB
