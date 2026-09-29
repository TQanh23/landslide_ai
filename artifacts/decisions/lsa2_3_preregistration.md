# lsa2_3 / lsa2_4 pre-registration: dataset and evaluation design

Date: 2026-09-29. Status: **PRE-REGISTERED (approved 2026-09-29).** Written before any feature extraction, negative sampling or model run.
Builds on: `artifacts/decisions/lsa2_2_gate_preregistration.md` (`cec4235`), gate `3aa1abf`, closure `8cd7e28`, and lsa2_2 deviations D1–D4 (`results/lsa2_2/lsa2_2_deviations.md`).
Experimental prototype; no operational claim. Label provenance: `HISTORICAL_EVENT`.

## 0. Resolved review items

- **OI-1 → option (b), deviation D3.** Positives come from the Amatya inventory, not COOLR.
- **OI-2 → approved.** The study area is clipped to the six-province domain. Reason: OSM completeness differs across the national border, which would make dist_to_road a country indicator.
- **OI-3 → rejected, deviation D4.** The gates were re-evaluated on the Amatya inventory with the same thresholds. The result is G-label PASS (2018-06-23, n 1149, N_eff 35.85) and G-events PASS (4 events).

## 1. Positives

- **Source:** Amatya et al. (2022) `Landslides_LMR.shp` (figshare 14199227, zip SHA256 `e20b3dcb…70f2`).
- **Which points:** points whose District is dated to 23–24 June 2018 in manuscript Table 1 (Sin Ho, Tam Duong, Than Uyen, Vi Xuyen), that lie inside a footprint of their own District, and that are inside the domain.
- **Ambiguous points** (also inside a footprint of a different-event District) are excluded. There are none for this event.
- **N_pos = 1149:** Sin Ho 680, Tam Duong 159, Than Uyen 310. Vi Xuyen has 0 points in the domain.
- **Study area:** (convex hull of the positives + 5 km) ∩ event footprints (31–37) ∩ GAUL 2015 domain = **2794.3 km²** (`results/lsa2_2/lsa2_2_study_area_amatya.geojson`, SHA256 `d4bb138d…958b`).
- **Label limitation:** Amatya labels are changes between the pre- and post-image dates, attributed to the event by Table 1. For example, footprint 32 spans 2018-02-16 to 2018-11-03, and Sin Ho spans 2016-02-08 to 2019-02-07. Some scars may therefore predate or postdate 23 June 2018.

## 2. Negatives

- Negatives are drawn uniformly at random within the study area. Excluded areas:
  - 250 m around every Amatya point (any district or date) and every COOLR record (any source or date).
  - Permanent water: `COPERNICUS/Landcover/100m/Proba-V-C3/Global/2015`, band `discrete_classification`, **class 80** ("Permanent water bodies", from the asset's `discrete_classification_class_values/names`; the 2015 and 2017 class tables are identical). This is 4.35 km² of the study area at 100 m.
- One set of 3 × N_pos = **3447** points is generated in a random order with seed 17. The 1:1 set is the first N_pos points and the 1:3 set is all of them (nested).
- Oversample by 20%, then truncate in the stored order. Every batch is logged (requested, returned, failed, reason). A shortfall is reported, never dropped silently.

## 3. Features (point extraction, 30 m scale unless stated)

**Timing rule:** time-varying features are taken *before the earliest pre-event image date among the event's footprints*, not before the event date. Amatya labels are changes over an image window, and Sin Ho's window starts on 2016-02-08.
- For 2018-06-23 the earliest pre-image is 2016-02-08 (Sin Ho; Tam Duong 2018-02-16; Than Uyen 2018-04-08).
- For 2017-10-10 it is also 2016-02-08 (Da Bac, Phu Yen and Tram Tau).
- The time-varying features are landcover and dist_to_road. SRTM (2000), OpenLandMap and HydroSHEDS are static.

| Feature | Source | Construction |
|---|---|---|
| elevation, slope, aspect, roughness | `USGS/SRTMGL1_003` | Same as v1 (`experiments/lsa/m2/run_m2.py`); roughness = focal_max(r=1) − focal_min(r=1) |
| clay | `OpenLandMap/SOL/SOL_CLAY-WFRACTION_USDA-3A1A1A_M/v02`, b60 | Same as v1 |
| gamma | `OpenLandMap/SOL/SOL_BULKDENS-FINEEARTH_USDA-4A1H_M/v02`, b60 | raw × 10 × 9.81 / 1000 |
| landcover_2015 | `COPERNICUS/Landcover/100m/Proba-V-C3/Global/2015`, `discrete_classification` (100 m), both events | One-hot for all models; classes with < 1% of samples (counted on the full sample, labels not used) merged into "other" |
| dist_to_river | `WWF/HydroSHEDS/v1/FreeFlowingRivers` (Grill et al. 2019) | Euclidean distance in EPSG:32648 |
| dist_to_road | OSM historical snapshot via the ohsome API at **2016-01-01**, both events | Euclidean distance in EPSG:32648 |

**dist_to_road details:**
- **Query:** `POST https://api.ohsome.org/v1/elements/geometry`, with `bboxes` = the study-area bbox, `time=2016-01-01`, and `filter=type:way and highway=*`.
- **Recorded:** the exact request body, the response SHA256, and the ohsome `apiVersion` / `toTimestamp`. The API was reachable on 2026-09-29: v1.10.4, data 2007-10-08 to 2026-07-27.
- **Completeness check (done 2026-09-29):**
  - Query: `POST /v1/elements/length`, `bpolys` = study area, same filter.
  - Highway length was 273.6 km at 2016-01-01 and 311.8 km at 2018-06-01, a ratio of 0.878.
  - That is ≥ 50%, so no extra OSM-completeness limitation is triggered by this rule. The absolute density is low, about 0.1 km/km², and is reported.
  - The same check is run for the 2017-10-10 study area.
- **Fallback:** only if ohsome fails, use a current Geofabrik extract. In that case the limitation that current OSM may include post-event roads is kept.

**dist_to_river limitation:**
- HydroRIVERS includes "all global rivers that have a catchment area of at least 10 km² or an average river flow of at least 0.1 m³/sec, or both" (<https://www.hydrosheds.org/products/hydrorivers>). The Earth Engine catalog does not state a threshold for FreeFlowingRivers.
- In the study area the asset's 367 reaches have a minimum `DIS_AV_CMS` of 0.107 and a minimum `UPLAND_SKM` of 2.98, and none fall below both thresholds. That is consistent with the HydroRIVERS rule.
- Streams below this threshold are missing.

**Excluded:** ESA WorldCover (post-event, label leakage) and all climate and Sentinel composites (v1 inflation mechanisms 2 and 3).

## 4. CV block size (fixed rule)

1. Compute empirical variograms of each continuous feature on a regular 500 m grid over the study area, using features only and no labels. The continuous features are elevation, slope, roughness, clay, gamma, dist_to_river and dist_to_road. Aspect (circular) and land cover (categorical) are excluded.
2. Use 500 m lag bins up to half the study area's maximum extent. Fit a spherical model and take its range as the practical range. If a fit fails or the range exceeds the maximum lag, record the maximum lag and log it.
3. **Primary block size** = median of these ranges, rounded up to the nearest 1 km.
4. If the positive N_eff at that block size is below 10, the primary size is still used and this is reported as a limitation.
5. 5 km and 2 km blocks are reported as sensitivity only and never become primary.

## 5. Evaluation

- **CV:** `StratifiedGroupKFold` (groups = block id), 5 folds × seeds [17, 29, 41, 53, 67], via `src/lsa/evaluation/spatial_cv.py`.
- **Models:**
  - ExtraTrees with the locked config: n_estimators = 100, max_features = sqrt, bootstrap = False, other sklearn defaults (`LOCKED_ET_PARAMS`).
  - RandomForest with sklearn defaults.
  - LogisticRegression with StandardScaler and default C.
- **No hyperparameter tuning.**
- **Reported per run and aggregated:** ROC-AUC, PR-AUC, per-fold positive N_eff, and the number of single-class folds (these are excluded from AUC and counted).
- **Final model:** fit on all 1:1 data of the selected event. Save it with a manifest (dataset path + SHA256, ordered feature list, one-hot category list, threshold method) and a feature count/name match check (CLAUDE.md invariant 7).

## 6. Gate A

Gate A is decided on ExtraTrees, 1:1, primary block size, mean ROC-AUC over valid runs:

| Mean ROC-AUC | Action |
|---|---|
| ≥ 0.95 | STOP; audit negative sampling before any interpretation |
| [0.90, 0.95) | Accept, but run a negative-geography check first (elevation and slope distributions of positives vs negatives) |
| [0.70, 0.90) | Accept |
| [0.65, 0.70) | Accept; state as weak discrimination in limitations |
| < 0.65 | Accept as an honest result; state in limitations; no extra iterations |

## 7. Thresholds and map

No F1 optimization. Report the thresholds that flag the top 10% and top 20% of study-area pixels. The map is shown as percentile classes, not probabilities.

## 8. Out-of-event validation and replication (lsa2_4)

**Replication (not gating):**
- The identical in-event CV pipeline is run on 2017-10-10 (Amatya: Da Bac, Phu Yen, Tram Tau; n 3456, N_eff 28.97).
- Its positives, footprints and study area are chosen by the D3 procedure. Its block size comes from the same rule applied to its own variograms. Its ohsome snapshot date is 2016-01-01.

**Out-of-event validation (primary; G-events PASS under D4):**
- Train on 2018-06-23 and test on 2017-10-10, and the reverse.
- Each direction fits on all training-event data (1:1) and predicts on the full test-event set (1:1).
- Report ROC-AUC, PR-AUC, and a bootstrap CI from resampling the test event's 5 km blocks (1000 reps, seed 17).
- **Exploratory, only if time allows:** test the 2018-06-23 model on 2017-08-02 (N_eff 6.75; the E10b event).
- **2018-08-27 is not used as a test set.** It has only 56 in-domain points (N_eff 3.52), too few for a stable AUC (Hanley–McNeil SE ≈ 0.05 before spatial dependence).
- **Out-of-event results do not affect Gate A.**
- **Caveat:** the two events are in different districts, so spatial transfer and event transfer are confounded.
- **Assignment note:** 126 Tram Tau points lie inside a Mu Chang Chai (2017-08-02) footprint and 10 Mu Chang Chai / Muong La points lie inside a Tram Tau footprint. These are excluded as ambiguous. All 2017 image windows span both the August and October 2017 events.

## 9. Comparison caveat

E10b (2017-08-02) and E10c_static (2023) come from different events. Differences between them and v2 are not attributed to design alone.

## 10. Deviations

Anything not specified here is logged in `results/lsa2_3/lsa2_3_deviations.md`.

**Known limitation:** footprints are image extents, not cloud masks.
