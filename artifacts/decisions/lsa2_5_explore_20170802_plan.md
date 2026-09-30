# lsa2_5 plan: 2017-08-02 exploratory capture

Date: 2026-09-30. Status: **EXPLORATORY; no AUC, no negatives.** This plan is written and committed before any analysis runs and is never edited. Infeasible steps get a deviation note in `artifacts/decisions/lsa2_5_explore_20170802_deviations.md`, committed before continuing. The run follows lsa2_4 (closed, `b58a3e5`) and pre-registration §8 ("Exploratory, only if time allows: test the 2018-06-23 model on 2017-08-02"). Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.

## 1. Items (transcribed verbatim from the task)

**(i) Temporal admissibility.** Look up the earliest pre-event image date for the 2017-08-02 footprints (Amatya Table 1/2; same source as lsa2_2). The time-varying features are landcover_2015 (LC100 2015) and dist_to_road (OSM 2016-01-01). The rule is the lsa2_3 rule: each must precede the earliest pre-event image date. Branches: earliest pre-image >= 2016-01-02 → use the final 2018 model as is. 2016-01-01 >= pre-image > 2015-12-31 → road violates. Fit a 2018 ET without dist_to_road (LOCKED config, random_state 17, full 2018-06-23 1:1 dataset). Save it to models/lsa/v2/sensitivity/ with a manifest and the invariant-7 match check, and use that model. pre-image <= 2015-12-31 → land cover also violates. STOP after the plan commit and report.

**(ii) Study area.** Use the lsa2_2 rule and code exactly: (convex hull of the event's Amatya positives + 5 km) ∩ the event's footprints ∩ the 6-province GAUL 2015 domain, with the lsa2_2 D1/D2 handling. Mask water (LC100 class 80) and missing data, as in part 2.

**(iii) Raster.** Build the feature rasters on the part 2 grid convention (30 m, EPSG:32648), reusing the part 2 raster code. Run the part 2 raster check with its code and pass criteria verbatim, sampling at all positives, with features extracted by the lsa2_3 point-extraction code. If the check fails, stop and report.

**(iv) Positives.** Full set: all Amatya 2017-08-02 points (expect 1,922; report the actual count, and how many fall outside the study area or on masked pixels). COOLR subset: the 718 v1 positives dated 2017-08-02 in results/m2/event_sample_crosswalk.csv. Match them to Amatya by exact coordinates. If not all 718 match exactly, use the matching rule lsa2_2 used and report the counts. Do not invent a tolerance.

**(v) Capture.** Thresholds: top 10% and top 20% of this raster's own score distribution. Report the real area fraction (scores can tie). Capture and lift for both the full set and the COOLR subset. Block bootstrap: 13 km blocks, spatial_cv.py convention, 2000 reps, seed 17, percentile 95% CI. Report the number of blocks and N_eff at 13 km and 5 km.

**(vi) Aspect, descriptive only.** Scope: slope >= 5°. For each of the 8 sectors (same bins as post-hoc 2 A1): share of positives / share of study-area pixels. Median post-event sun azimuth and elevation, using the post-hoc 2 A2 method and assumptions. No SHAP, no rule.

**(vii) Interpretation rules (full set; COOLR subset descriptive only).** ABOVE_CHANCE: the lower CI of lift is > 1 at top 20%. INCONCLUSIVE: otherwise.

**Mandatory wording.** Always label the result EXPLORATORY (N_eff ≈ 6.75). Do not compare it numerically with E10b (0.815 is an AUC, not a capture rate). State that the Planet illumination caveat from lsa2_4 applies. State that the 2018 model was trained in other districts, so event and spatial transfer are mixed.

## 2. Values looked up for (i)

Source: the lsa2_2 Table 2 transcription (`experiments/lsa/v2/lsa2_2/run_lsa2_2_amatya_reinventory.py`, `results/lsa2_2/lsa2_2_amatya_event_table.csv`).

| District (event 2017-08-02) | Footprints | Satellite | Pre-image | Post-image | Assigned in-domain points |
|---|---|---|---|---|---|
| Mu Chang Chai (Yen Bai) | 41, 42 | RapidEye | 2016-02-09 | 2017-12-22 | 1171 (of 1256; 85 outside own footprint, 3 ambiguous) |
| Muong La (Son La) | 43, 44 | RapidEye | 2016-02-09 | 2017-12-22 | 751 (of 758; 3 outside, 7 ambiguous) |

**The earliest pre-image is 2016-02-09, which is ≥ 2016-01-02.** LC100 2015 (the 2015 calendar year) and OSM at 2016-01-01 both precede it, so the **first branch applies: the final 2018 model (`models/lsa/v2/lsa_v2_et_2018-06-23.joblib`) is used as is.** No model is fitted. The script re-derives this branch from the table and stops if it differs.

## 3. Implementation (fixed now)

- **(ii)** Positives and study area come from `run_lsa2_3_event_setup.py` (the implemented lsa2_2 D3 rule, including the D1 containment link, the D2 all-event-District footprints and ambiguity exclusion). It is called with `--event 2017-08-02` and its output directory redirected to `results/lsa2_5/`. Its OSM completeness step compares against 2017-08-01; it is reported as context and, if the ohsome call fails, logged but not gating.
- **(iii)** Point features come from lsa2_3 `ee_sample`, `fetch_rivers` (cache redirected to `data/lsa2_5/`), `read_roads` and `line_distance` on the buffered bbox. Rasters use part 2 `ee_window` on the same EE grids, `FeatureSource`, `map_grid` and `raster_check`. The check scope is positives with complete point features that are not on class 80; excluded points are counted. The model match check (`check_lsa2_4_model_match.py`) must pass before scoring.
- **(iv)** "Exact" means equal lon and lat (float64) between the crosswalk and the Amatya point geometry in EPSG:4326. The fallback is lsa2_2's rule: nearest Amatya point in EPSG:32648 at distance < 1.0 m. The COOLR subset = matched Amatya ids ∩ full set.
- **(v)** Capture follows part 2 `capture()`: the denominator is all positives in the set, and positives on masked pixels count as not captured and are reported. Thresholds come from part 2 `thresholds()` on valid pixels. Lift = capture / real area, and lift CI = capture CI / area. Bootstrap: `default_rng(17)`, with separate draws per set over that set's 13 km blocks (`assign_spatial_blocks`). N_eff is Kish's (Σn)²/Σn² over positive blocks, as in lsa2_2 `block_metrics`.
- **(vi)** Positives use point-extracted slope and aspect; pixels use valid map pixels (map-grid slope and aspect). Sectors: floor(((aspect + 22.5) mod 360) / 45). Sun: post-hoc 2 `noaa_sun` and `footprint_centroids`, at 03:30 UTC on the District post-image date (2017-12-22).
- **Environment:** TMP, TEMP and JOBLIB_TEMP_FOLDER are set to `D:\claude_tmp\lsa2_5`. The script logs C:/D: free space at start and end, and stops if C: falls below 2 GB (post-hoc 2 watchdog).
- **Outputs:** `results/lsa2_5/` with the prefix `lsa2_5_explore_20170802_`. Tables are parquet, text uses LF, GeoTIFFs are included. Everything is mirrored to `artifacts/results/lsa2_5/`, and the report is also written to `reports/`. Every result file records this plan's commit hash.
- **Script:** `experiments/lsa/v2/lsa2_5/run_lsa2_5_explore_20170802.py`.
