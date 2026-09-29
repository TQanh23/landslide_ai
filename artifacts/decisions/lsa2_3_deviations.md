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
