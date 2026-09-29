# lsa2_3 deviation and specification log

Pre-registration: `artifacts/decisions/lsa2_3_preregistration.md` (commit 16e0958). Entries are dated; the pre-registration is not edited.
S-entries specify items the pre-registration leaves open (its section 10). They are logged before any feature extraction.

- **S1 (2026-09-29), NaN handling.** Rows with any NaN feature are dropped. NaN counts are reported per feature and per class. STOP after Step 3 (do not drop and continue) if either of these holds:
  - for any feature, the NaN rate differs between classes by more than 2 percentage points;
  - any class has more than 5% NaN rows overall.
- **S2 (2026-09-29), one-hot categories.**
  - For in-event CV, the land-cover category list (classes with < 1% of samples merged into "other") is computed on that event's full sample (positives + all 3 × N_pos negatives), without using labels.
  - For out-of-event validation, the training event's list is applied to the test event, and categories not in that list map to "other".
  - Both lists are saved in the dataset manifest.
- **S3 (2026-09-29), extent of line features.** Roads (ohsome, as pre-registered) and rivers (`WWF/HydroSHEDS/v1/FreeFlowingRivers`) are both retrieved for the study-area bbox, and distances are computed to the nearest retrieved line. For each feature the edge effect is reported: the number of points whose nearest-line distance exceeds their distance to the bbox edge.
- **S4 (2026-09-29), NaN rates, oversampling and truncation order.**
  - For the S1 check, NaN rates are computed on all positives and on all extracted negative candidates (ceil(1.2 × 3 × N_pos)).
  - After NaN rows are dropped, N_pos_final is the number of remaining positives. Negatives are truncated in stored (draw) order to 3 × N_pos_final.
  - `ratio_set` = "1:1" for all positives and the first N_pos_final negatives, and "1:3 only" for the remaining negatives.
  - Any positive dropped for NaN is counted and reported.
- **S5 (2026-09-29), variogram details.**
  - Grid: centres of a 500 m grid aligned to multiples of 500 m in EPSG:32648, kept if inside the study area.
  - Maximum extent is the study-area bbox diagonal in EPSG:32648. Lag bins are 500 m wide, up to half that diagonal.
  - Spherical model (nugget, partial sill, range), fitted by least squares weighted by pair counts, with the range bounded to (0, max_lag].
  - A fit counts as failed if the optimizer errors or the fitted range is ≥ 0.99 × max_lag; the max_lag is then recorded.
  - Grid cells with NaN for a feature are dropped for that feature only.
- **S6 (2026-09-29), Earth Engine sampling.** `reduceRegions` with `Reducer.first()` is used, at 30 m for SRTM and OpenLandMap and 100 m for LC100. Calls are made in batches of 500 points; a failed batch is retried once, then logged as failed (never skipped silently). `point_id` is `pos_<amatya_id>` for positives and `neg_<neg_order, 5 digits>` for negatives.
- **D1 (2026-09-29), road source.** The ohsome API geometry and centroid endpoints return HTTP 403 (disabled since about August 2026; GIScience/ohsome-api issue #346); `/elements/length` still works. The pre-registered fallback is a *current* Geofabrik extract. Geofabrik keeps dated yearly snapshots, so the Vietnam extract dated 2016-01-01 is used instead: `https://download.geofabrik.de/asia/vietnam-160101.osm.pbf`, 25,474,876 bytes. Reason: this matches the pre-registered snapshot date (2016-01-01, before the earliest pre-event image), so the post-event-roads limitation does not apply. Same filter (ways with `highway=*`), same extent (study-area bbox). Check: highway length inside each study area from this file is compared with the ohsome `/elements/length` value at 2016-01-01 and reported.
- **N1 (2026-09-29), note: primary block size limitation (pre-registered consequence, not a deviation).** The section 4 rule gives 70 km for 2018-06-23 (5 of 7 spherical fits hit the range bound, so the median equals max_lag 69.0 km; positive N_eff 2.40, 5 blocks) and 42 km for 2017-10-10 (2 of 7 at the bound; median 41.3 km; positive N_eff 2.69, 8 blocks). Both are below N_eff 10; the primary size is used and the limitation is reported. Empirical variograms of slope, roughness, clay and gamma level off within about 1–10 km and rise again beyond about 40 km, which pulls the pair-weighted fits to the bound. No alternative rule has been applied.
- **N2 (2026-09-29), note: land-cover class 80 exists in the 2017-10-10 full sample.** Negatives exclude class 80 by construction (section 2), so any class-80 row is a positive. Under S2 it is merged into "other" (< 1%). This is a design-induced, label-dependent category; its handling is to be decided before lsa2_4. Class 80 does not occur in the 2018-06-23 sample.
- **D2 (2026-09-29), block-size range estimator (resolves N1). Decided before any model run.** Reason: the feature fields are non-stationary (regional trend beyond about 40 km), so a spherical fit over all lags returns the extent, not the autocorrelation range. The intent of pre-registration section 4 is unchanged; only the range estimator changes. Per continuous feature, per event, on the 500 m grid (S5 grid unchanged):
  1. Remove a first-order trend: OLS of the feature on x, y (EPSG:32648); use the residuals.
  2. Empirical variogram with 500 m lag bins up to 1/3 of the maximum extent (study-area bbox diagonal in EPSG:32648).
  3. Fit a spherical model with nugget by weighted least squares, weights N_h / γ_h². Practical range = the fitted range if the fit converges and the range < max lag.
  4. Otherwise, empirical range = the first lag at which the semivariance reaches 95% of the mean semivariance over the last third of lags. The method used (fit or empirical) is logged per feature.
  5. Primary block size = median over features, rounded up to 1 km (unchanged). N_eff < 10 → limitation, continue (unchanged). 5 km and 2 km remain sensitivity only.
  6. The pre-registered estimator's sizes (70 km for 2018-06-23, 42 km for 2017-10-10) are also run in lsa2_4 and reported as "pre-registered estimator"; they are not used for Gate A.
- **D3 (2026-09-29), permanent-water mask on positives (resolves N2).** The class-80 mask (`COPERNICUS/Landcover/100m/Proba-V-C3/Global/2015`, 100 m) is applied to positives as well as negatives, in both events, however many positives this removes. Removed counts are reported per event and per district. If class 80 would still appear in an S2 category list, it is removed from that list.
- **D4 (2026-09-29), distance edge effect.** The study-area hull is built from the positives, so negatives lie near the edge more often, and bbox-clipped lines overestimate their distances. This would bias the distances by class. dist_to_road is therefore computed from `vietnam-160101.osm.pbf` (D1) restricted to the study-area bbox + 50 km, and dist_to_river from `WWF/HydroSHEDS/v1/FreeFlowingRivers` within the same buffered bbox (the buffer is applied in EPSG:32648). The number of points whose nearest feature lies beyond the buffered bbox is reported (expected 0). This supersedes the S3 extent.
- **C1 (2026-09-29), caveat (no rule change).** OSM completeness (ohsome highway length at 2016-01-01 relative to the event-date snapshot) is 0.878 for 2018-06-23 and 0.565 for 2017-10-10. dist_to_road quality therefore differs between the events, which affects how out-of-event results can be interpreted.
- **N3 (2026-09-29), note: rebuild results under D2–D4.**
  - D3 removed 0 positives for 2018-06-23, and 2 for 2017-10-10 (both in Da Bac). Class 80 no longer occurs in either sample.
  - D4: 0 points in either event have their nearest river or road beyond the bbox + 50 km.
  - Residual: for 2018-06-23, 824 of 5286 points lie nearer to the Viet Nam land border than to any road in the Vietnam-only OSM extract. Their dist_to_road may be overestimated where a nearer road exists in China. This is recorded as a limitation, with no rule change. The count is 0 for 2017-10-10.
  - D2 primary block size is 13 km for both events. Positive N_eff is 11.00 (27 blocks) for 2018-06-23 and 9.17 (28 blocks) for 2017-10-10; the latter is below 10, so the limitation applies.
  - The pre-registered estimator still gives 70 km and 42 km on the rebuilt features.
- **D5 (2026-09-29), cross-border roads (resolves N3). Rule fixed before any model run.**
  - Primary: add Geofabrik's dated China snapshot for 2016-01-01 (`https://download.geofabrik.de/asia/china-160101.osm.pbf`). If the file is larger than 1 GB, it is clipped with osmium to the 2018-06-23 study-area bbox + 50 km before loading. dist_to_road is recomputed for both events from Vietnam + China roads (`highway=*`) within each event's study-area bbox + 50 km. The file name and SHA256 are recorded, and the number of points that still lie nearer to the border than to any road is reported (expected about 0).
  - Fallback, only if no China snapshot dated 2016-01-01 exists (no later date is used): features stay unchanged. lsa2_4 then runs a pre-registered sensitivity analysis that drops the 824 border-affected points (both classes) from the 2018-06-23 dataset. It is reported next to the primary result and is not used for Gate A.
