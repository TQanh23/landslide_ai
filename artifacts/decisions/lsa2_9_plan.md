# lsa2_9 plan: semi-automatic Typhoon Yagi (Sept 2024) landslide candidates in former Yen Bai (GEE, Colab)

Date: 2026-12-21. This plan is committed before the notebook is run and is not edited afterwards. Deviations go to `artifacts/decisions/lsa2_9_deviations.md` (D1, D2, …). Base: `c60d0b0`. Every lsa2_2 to lsa2_8 result, model and map stays untouched; nothing is retrained. Experimental prototype; no operational claim.

## 0. Why and what it is not

No published Yagi inventory covers former Yen Bai: the Copernicus EMS activation EMSR754 has 11 AOIs, all flood mapping in the delta, coast and the Red River in Phu Tho. lsa2_9 builds a candidate set from satellite change detection plus a visual check of a random sample, so its quality is one number (precision with a CI). Its only use is an extra, out-of-time test set for the lsa2_8 map (trained on 2017–2018 Northwest events). It does not replace the Amatya inventory, adds no training data and does not change any lsa2_7/lsa2_8 number. Provenance of every candidate: `HISTORICAL_REMOTE_SENSING`; a "yes" in the visual check is a photo-interpretation on 10 m imagery, not a field record.

## 1. Rules (pre-registration)

1. **Area.** `FAO/GAUL/2015/level1`, `ADM0_NAME == "Viet Nam"`, `ADM1_NAME == "Yen Bai"` (same source as lsa2_7). Grid: EPSG:32648, 10 m.
2. **Optical change.** `COPERNICUS/S2_SR_HARMONIZED` masked with Cloud Score+ (`GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED`, `cs_cdf ≥ 0.60`). Pre window 2024-06-01 to 2024-09-06 (Yagi landfall 2024-09-07), post 2024-09-12 to 2024-12-31; per-pixel median composite. If less than 80% of the area has ≥ 2 clear post observations, the post window is extended once to 2025-02-28 (logged). A pixel is optically valid with ≥ 2 clear observations in each window. Change = `dNDVI = NDVI_post − NDVI_pre ≤ −0.20` and `NDVI_pre ≥ 0.50` (vegetated before) and `NDVI_post ≤ 0.40` (bare after; separates scars from wind-damaged canopy).
3. **Radar fallback.** Only where rule 2 is not optically valid. `COPERNICUS/S1_GRD` IW VV (dB), ascending and descending separately: median post (2024-09-12 to 2024-11-30) − median pre (2024-06-01 to 2024-09-06), 20 m focal median; Δ = mean over available passes; change = `|Δ| ≥ 3 dB`. S1 candidates are reported separately (`source = S1`).
4. **Filters.** Slope ≥ 15° (`USGS/SRTMGL1_003`); outside a 100 m buffer of any surface water 1984–2021 (`JRC/GSW1_4/GlobalSurfaceWater` `max_extent`); not on ESA WorldCover 2021 (`ESA/WorldCover/v200`) cropland (40) or water (80).
5. **Objects.** 8-connected components of the candidate mask, split by source; keep 300 m² ≤ area ≤ 5 ha (3–500 pixels, `connectedPixelCount(maxSize=1024)`). Polygons by `reduceToVectors` (mean dNDVI, NDVI pre/post, ΔVV, slope, aspect sin/cos, clear-observation counts and dates), exported to Drive. One representative point per polygon (`representative_point()` in EPSG:32648).
6. **Shape is a flag, not a filter.** For polygons ≥ 10 pixels: elongation = long/short side of the minimum rotated rectangle, `shape_ok` = elongation ≥ 1.5 and long axis within 45° of the mean aspect; smaller polygons get `shape_ok = NA`. Precision is reported by flag value.
7. **Visual check.** Simple random sample of 100 candidates (or all if fewer), `numpy.random.default_rng(17)`. Labels: `yes` (landslide scar or debris track caused in the window), `no` (with a reason: cropland/harvest, plantation clear-cut, road or construction, flood or river bank, cloud or shadow artefact, other), `unclear`. Imagery: pre and post composites at 10 m with the polygon outline, plus dNDVI.
8. **Precision.** Primary: yes / (yes + no), Wilson 95% CI. Sensitivity: unclear counted as no. Also by source (S2, S1) and by `shape_ok`.
9. **Use decision (fixed now).** `USABLE` if precision ≥ 0.70 and the Wilson lower bound ≥ 0.60; `LIMITED` if precision ≥ 0.50; otherwise `NOT_USABLE`.
10. **At most one re-tune.** If the result is not `USABLE`, thresholds may be changed once, using only the by-source, by-shape and by-reason tables of round 1; then a **new** random sample of 100 from the new candidate set that are not already labelled (seed 29) is checked, and round 2 decides. Both rounds are reported. No threshold is changed after round 2.
11. **Not in this step.** No comparison with the lsa2_8 map is computed in the notebook. If the decision is `USABLE` or `LIMITED`, a later step (lsa2_9 part B, own plan) computes capture and lift of the candidates at the lsa2_8 province thresholds in the repo with the lsa2_8 code (13 km block bootstrap, seed 17), reporting `yes`-labelled and all candidates separately.

## 2. Outputs

Drive folder `lsa2_9_yagi/` (then copied to `results/lsa2_9/`, mirrored to `artifacts/results/lsa2_9/` if under 50 MB): `lsa2_9_params.json` (every threshold, window, collection ID, image counts, coverage, extension yes/no, package versions), `lsa2_9_candidates_polygons.geojson` (GEE export), `lsa2_9_candidates.csv` and `.geojson` (id, lon, lat, area_m2, dndvi, ndvi_pre, ndvi_post, dvv_db, slope, source, pre_last_date, post_first_date, elongation, shape_ok, provenance), `lsa2_9_sample_r1.csv`, `lsa2_9_labels_r1.csv`, `lsa2_9_precision_r1.json` (and `_r2` if rule 10 applies), `lsa2_9_report.md`.

## 3. Known limits (go into the report)

10 m pixels miss slides narrower than ~20 m and make 3-pixel objects hard to judge; the sample measures precision only, not how many slides were missed (no recall); SRTM (2000) slope is pre-event; Cloud Score+ leaves some haze; acacia/cinnamon plantation harvest looks like a scar at 10 m; S1 change on steep slopes is affected by layover and shadow; the visual check is by one person (the author), not blind to the hypothesis.
