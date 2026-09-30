# lsa2_4 closure record

Date: 2026-09-30. This record closes lsa2_4 (RQ2: model, evaluation, map). Design: `lsa2_3_preregistration.md` (`16e0958`) and the lsa2_3 deviations. No result is changed here. Experimental prototype; not field-validated; no operational claim. Labels: `HISTORICAL_EVENT`.

## 1. Commit chain

| Step | Commit |
|---|---|
| Part 1: CV, Gate A, out-of-event | `5e7ccee` |
| Post-hoc 1 plan / results | `97cbbc4` / `20338ec` |
| Part 2 plan / final model, map, SHAP | `a68261f` / `11347ad` |
| Post-hoc 2 plan / deviation D1 / results | `e3b6fd0` / `59d2355` / `4f09c00` |

The model backup record is `models/lsa/v2/lsa_v2_backup_record.json`, mirrored in `artifacts/models/`: 5 files, verified against the manifests.

## 2. Results

| Analysis | Result |
|---|---|
| **Gate A** (ET, 1:1, 13 km, 2018-06-23) | ROC-AUC **0.7843 ± 0.034** (25/25 runs valid) → **ACCEPT** |
| Block sensitivity, ET 1:1, 2018-06-23 | 13 km 0.784 · 5 km 0.818 · 2 km 0.832 · pre-registered 70 km 0.700 ± 0.100 |
| Block sensitivity, ET 1:1, 2017-10-10 (replication) | 13 km 0.819 · 5 km 0.843 · 2 km 0.873 · pre-registered 42 km 0.825 |
| Out-of-event, ET (5 km block CI) | 2018 → 2017: 0.803 [0.777, 0.826] · 2017 → 2018: 0.814 [0.781, 0.841] |
| Post-hoc 1 ablations (CV, 13 km) | 2018: lon/lat-only 0.569, elevation-only 0.532, all-minus-elevation 0.780 · 2017: lon/lat-only 0.831, elevation-only 0.517 |
| v1 → v2 (lsa2_1 → post-hoc 1, 2018) | Elevation-only 0.786 → 0.532; lon/lat-only 0.9995 → 0.569 |
| Part 2 raster check (gating) | **PASS**: terrain/soil diff 0; dist_to_river max 21.2 m (0.74% of range); dist_to_road 21.2 m (0.11%); land cover 0% of points |
| Part 2 thresholds (2018 model / 2017 model on 2018 raster) | Top 10%: 0.70 / 0.69 · top 20%: 0.58 / 0.59 (realised area 10.7–20.9%; score ties) |
| Model match check (invariant 7) | **PASS** for both final models and all 3 sensitivity models |
| Capture (b), 2017 model → 2018 positives, **lift** [95% CI, 13 km blocks] | Top 10%: **3.63 [2.80, 4.53]** (capture 39.1%) · top 20%: **2.82 [2.46, 3.18]** (58.2%) |
| Capture (a), in-sample, **INFLATED** | Lift 8.10 (top 10%), 4.47 (top 20%); not for claims |
| SHAP top 5, 2018-06-23 | aspect, slope, elevation, gamma, roughness |
| SHAP top 5, 2017-10-10 | aspect, dist_to_road, slope, roughness, elevation · rank agreement ρ = 0.65 |
| Post-hoc 2 A1 | Favoured sectors SE, S, SW in both events; S has the highest SHAP (+0.127 / +0.132) and frequency ratio (2.6) |
| Post-hoc 2 A2 | Median sun azimuth 141.8° / 153.0°; hillshade-alone AUC (slope ≥ 20°) 0.774 / 0.794 |
| Post-hoc 2 A3 (sin/cos aspect) | CV 0.796 / 0.833 (paired Δ +0.011 / +0.014); aspect remains rank 1 in both events |
| Post-hoc 2 B | See the capture (b) lift above; 27 blocks |
| Post-hoc 2 C (no dist_to_road) | Drop top 10%: +4.6 pp [−0.5, +11.7] · top 20%: +0.1 pp [−4.5, +3.9] |

## 3. Pre-registered rules and what fired

- **Gate A:** band [0.70, 0.90) → **ACCEPT**. The negative-geography check was not triggered.
- **Post-hoc 1:** 2018-06-23 **R3** (neither baseline within 0.03; gaps 0.216 and 0.252). 2017-10-10 **R1** (lon/lat-only within 0.03 of full → geography still dominates; main RQ2 caveat).
- **Part 2:** raster check **PASS**. The all_minus_road conditional was **not fired**, because dist_to_road was not the top SHAP feature in either event.
- **Post-hoc 2 A:** per event, ILLUMINATION_CONSISTENT **false** and ENCODING_ARTIFACT_CONTRIBUTES **false** (both events). Overall, EVENT_SPECIFIC **false** → **UNRESOLVED**.
- **Post-hoc 2 C:** **ROBUST_TO_ROAD** at top 10% and at top 20%.

## 4. Limitations

- **Aspect is UNRESOLVED.** The favoured sectors (SE, S, SW) are identical across events, and hillshade alone gives AUC 0.77–0.79 at slope ≥ 20°. This is consistent with detection bias from optical mapping. But the pattern peaks at S and favours SW over E, which pure illumination at 142–153° does not predict. The two causes cannot be separated with the current data.
- **Out-of-event agreement is not evidence against a shared detection bias.** Both events are Planet-mapped (RapidEye/PlanetScope) under similar winter sun geometry.
- **Road:** ROBUST_TO_ROAD fired. At top 10% the drop is 4.6 pp with CI [−0.5, +11.7], which is borderline. At top 20% the result is robust.
- **2017-10-10:** lon/lat-only equals the full model (R1). Its role is replication, not evidence.
- **Few clusters:** N_eff is 11.00 at 13 km for 2018-06-23, with 27 positive blocks.
- **Map grid:** the map grid is resampled to 30 m EPSG:32648. At the training points, elevation differs by p95 23 m and land cover differs at 3.1% of points. Method, from `run_lsa2_4_part2.py`:
  - Slope, aspect (`ee.Terrain.products`) and roughness (3×3 focal max − min) are derived in Earth Engine from SRTM on the sampling grid: SRTM projection EPSG:4326 at 30 m scale (0.0002695°). This is **before** reprojection.
  - The source rasters are downloaded on that grid, with no `.resample()` call, so EE's default nearest-neighbour applies to the native 1″ DEM.
  - Land cover uses LC100's native grid (EPSG:3857, 100 m).
  - Each 30 m EPSG:32648 pixel takes the value of the source pixel containing its centre (nearest neighbour by containment).
  - dist_to_river and dist_to_road are computed exactly at the UTM pixel centres.
- **C1, OSM completeness at 2016-01-01:** 0.878 (2018-06-23) and 0.565 (2017-10-10).
- **Map caption:** the map ranks south-facing slopes high. This must be stated in any map caption, together with "relative ranking, not a hazard map or probability".
- **Labels:** labels are changes within image windows (Sin Ho 2016-02 to 2019-02), and footprints are image extents, not cloud masks.

## 5. Status

**lsa2_4 CLOSED.** Further LSA work starts a new lsa2_x step with its own plan.
