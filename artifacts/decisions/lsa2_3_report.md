# lsa2_3 report: datasets for LSA v2

Date: 2026-09-29. Status: **closed.** No model was fitted and no AUC was computed in lsa2_3. Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.
Design: `artifacts/decisions/lsa2_3_preregistration.md` (`16e0958`). Specifications and deviations are in `artifacts/decisions/lsa2_3_deviations.md` (S1–S6, D1–D5a, notes N1–N4, caveat C1).

## Datasets

The datasets are in `artifacts/datasets/`, together with `lsa2_3_dataset_manifest.json` (SHA256 `7885c7d1…d97b`).

| | 2018-06-23 (primary) | 2017-10-10 (replication / out-of-event) |
|---|---|---|
| Positives (Amatya, D3 procedure) | 1149: Sin Ho 680, Tam Duong 159, Than Uyen 310 | 3410 (from 3456: Da Bac 1067, Phu Yen 1131, Tram Tau 1258) |
| Removed: water mask (D3) / NaN (S1) | 0 / 0 | 2 (Da Bac) / 44 positives, 134 negative candidates |
| Negatives: 1:1 + "1:3 only" | 1149 + 2298 = 3447 | 3410 + 6820 = 10230 |
| Study area | 2794.3 km² | 3407.4 km² |
| Dataset SHA256 | `28a553ce…9f68` | `314d3ca3…2839` |
| Primary CV block (D2) | 13 km: 27 blocks, positive N_eff 11.00 | 13 km: 28 blocks, positive N_eff 9.17 (< 10, limitation) |
| Sensitivity blocks: N_eff at 5 km / 2 km | 35.85 / 113.20 | 28.76 / 110.25 |
| Pre-registered estimator (lsa2_4 report only) | 70 km: N_eff 2.40 | 42 km: N_eff 2.69 |

- **Features** (raw; land cover is one-hot encoded at model time): elevation, slope, aspect and roughness (SRTM); clay and gamma (OpenLandMap b60); landcover_2015 (LC100 2015); dist_to_river (FreeFlowingRivers); dist_to_road (OSM, 2016-01-01).
- **Timing:** time-varying features predate the earliest pre-event image (2016-02-08).
- **Land-cover categories (S2):** 40, 111, 112, 116, 122 and 126 for both events; everything else, including class 80, is "other".

## What changed from the pre-registration, and why

- **D1, D5, D5a (roads).** The ohsome geometry endpoint is disabled (HTTP 403). Roads therefore come from Geofabrik's dated 2016-01-01 snapshots for Vietnam and China, parsed with pyosmium. The Vietnam length inside each study area matches ohsome to within 0.03%.
- **D2 (block size).** The fields are non-stationary, so the pre-registered fit returned the study-area extent (70 km and 42 km). The revised estimator detrends each feature and fits lags up to 1/3 of the extent.
- **D3 (water mask).** Class 80 is masked for positives as well as negatives, which removes a category that would otherwise identify the label.
- **D4 (distance extent).** Distances are measured to lines within the bbox + 50 km, which removes the class-biased edge effect. 0 points have their nearest line beyond that extent.
- **D5 residual.** 0 points are nearer to an unloaded border (Laos) than to a road. For 824 points in 2018-06-23 the border is nearer than any road, but their nearest mapped road in 2016 is Vietnamese, so their distances are correct.

## Limitations carried into lsa2_4

- **Few clusters.** N_eff at the primary block size is 11.00 for 2018-06-23 and 9.17 for 2017-10-10, so each fold holds about 2 effective blocks. Per-fold AUC and block counts must be reported.
- **Label timing.** Labels are changes within an image window, attributed to the event by the manuscript's Table 1. For Sin Ho the window runs from 2016-02 to 2019-02.
- **Footprints.** Footprints are image extents, not cloud masks.
- **OSM completeness.** It differs between the events: 0.878 for 2018-06-23 and 0.565 for 2017-10-10 (C1). This matters for interpreting the out-of-event results.
- **Streams.** Streams below the HydroRIVERS threshold (10 km² catchment or 0.1 m³/s) are missing.
- **Comparisons.** Comparisons with E10b and E10c_static are across different events.

## Handed to lsa2_4

- Gate A uses ExtraTrees, a 1:1 ratio and 13 km blocks on 2018-06-23.
- The 2017-10-10 in-event CV is run as a replication.
- Out-of-event tests run in both directions, with a 5 km block bootstrap.
- Results under the pre-registered estimator (70 km and 42 km) are reported but not gated.
