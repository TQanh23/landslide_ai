# Input and provenance audit — M1

_Temporal Validity Reconstruction Audit · local-artifact review · 2026-09-14_

---

**Audit status:** M1 complete. M2 has not been started.

**Audit target:** the spatial landslide-susceptibility pipeline whose frozen feature set is `REDUCED-PHYSICAL` and whose serialized model is `LSA_ensemble/outputs/models/best_model_ET_REDUCED-PHYSICAL.pkl`. The unrelated `trained_models/extra_trees.joblib` is a 50-feature weather/early-warning model and is not this audit target.

**Audit method:** inspected local data tables, feature manifests, source-construction notebooks, inventory code/data, spatial-CV code, serialized model parameters, and existing report/metadata artifacts. Where the local artifacts do not retain a fact, this report says so; it does not infer or backfill provenance.

## 📋 M1 deliverables

- Feature manifest: `manifests/temporal_feature_manifest.csv`
- This report: `reports/input_audit.md`

## 🎯 Frozen target identified

The feature manifest in `LSA_ensemble/outputs/feature_selection/feature_sets.json` defines exactly these 13 frozen features, in this order:

```text
elevation, slope, aspect, roughness, clay, gamma, temperature_mean,
soil_moisture_mean, rainfall_mean_annual, rainfall_max_3d, B4_mean,
B8_mean, NDVI_mean
```

The target model is a scikit-learn `Pipeline` containing `ExtraTreesClassifier` with 13 input features. Its observed parameters are:

```text
n_estimators=100, criterion=gini, max_features=sqrt, max_depth=None,
min_samples_split=2, min_samples_leaf=1, bootstrap=False,
class_weight=None, random_state=42, n_jobs=-1
```

The fitted pipeline has no `feature_names_in_`; the feature order must therefore be bound to the frozen JSON manifest above. The source notebook (`LSA_ensemble/04_spatial_susceptibility_models_v2.ipynb`) instantiates the same model as `ExtraTreesClassifier(random_state=42, n_jobs=-1)`, relying on scikit-learn defaults for the remaining parameters.

## 📚 Relevant input inventory

| Role | Artifact | Observed facts | Provenance assessment |
| --- | --- | --- | --- |
| Model sample table | `satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv` | 2,450 rows; 1,252 positives; 1,198 negatives; all 13 frozen features have zero missing values; 2,450 unique coordinate pairs. It contains neither `event_id` nor an event-date field. | Canonical spatial-model input; no per-row temporal lineage. |
| Frozen feature outputs | `LSA_ensemble/outputs/feature_selection/feature_sets.json`, `REDUCED_PHYSICAL_audit_table.csv`, `reduced_physical_dataset.csv` | JSON contains 25 FULL, 17 REDUCED-VIF, and 13 REDUCED-PHYSICAL variables. The reduced dataset has the same 2,450 rows and 13 frozen feature columns plus `lon`, `lat`, and label. | Feature selection is recoverable from code and outputs. |
| Event inventory | `satelite_data/data/landslide_inventory/landslide_events_vietnam_coolr.csv` | 6,030 Vietnam records; `event_id`, `event_date`, coordinates, source name/link and citation are present. Event date spans 2017-08-02 to 2023-08-05. There is no event-datetime field. | Event date exists only at date precision. |
| Dynamic helper series | `satelite_data/data/era5_land_csv/YenBai_001_era5_land_data_crawl_2017-01-01_2023-12-31.csv`; `.../gpm_imerg_csv/...`; `.../sentinel2_csv/Sentinel2_YenBai_001_clean_rgb_indices_timeseries.csv` | ERA5 and GPM tables: 2,556 unique daily dates each, 2017-01-01 through 2023-12-31. Sentinel table: 279 dated scenes, 2017-02-23 through 2023-12-29. These are point/ROI helper tables, not provenance columns in the final model rows. | Dates exist but timestamps/image IDs needed to attribute each model value are not retained in the spatial-model table. |
| Static helper data | `.../srtm_terrain_csv/srtm_terrain_YenBai_001_srtm_terrain_features.csv`; `.../geotechnical_csv/YenBai_001_soil_properties.csv` | One row each at the named location. | Construction code names source assets; local input has no source version/acquisition metadata. |
| Intermediate daily master tables | `satelite_data/data/master_dataset/YenBai_001_master_dataset*_2017_2023.csv` | 2,556 daily rows; include date/location and weather, optical, static features. They are not the 2,450-row spatial model table and contain no `event_id`. | Relevant source workflow context, but not the direct data used by the frozen spatial model. |
| Feature selection | `LSA_ensemble/03_feature_selection.ipynb` | Loads the 2,450-row spatial table, declares all 25 feature names, and writes the frozen feature JSON/datasets. | Reproducible selection definition is available. |
| Model/CV implementation | `LSA_ensemble/04_spatial_susceptibility_models_v2.ipynb` | EPSG:32648 conversion; 5 km integer spatial blocks; `StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)`; Extra Trees as above. | Frozen implementation is locally inspectable. |
| Spatial sample construction | `satelite_data/generate_lsa_spatial_dataset (2).ipynb` | Uses COOLR positives, `num_negative_samples=1252`, 1 km positive buffer, `randomPoints(..., seed=42)`, and samples a direct Earth Engine composite at 30 m. | Direct source construction is available; batch logic may skip failed batches. |

The repository also contains Hanoi/WSN data, models, notebooks, and SHAP outputs. No inspected code path connects them to the frozen 13-feature spatial model, so they are out of scope for this M1 audit.

### Lineage loss in the frozen spatial table

```mermaid
flowchart LR
    accTitle: Spatial model lineage loss
    accDescr: The source workflow combines COOLR events and source composites into the spatial model table, but event identifiers, event dates, and dynamic-value provenance are not stored in that table.

    coolr_inventory[(📥 COOLR event inventory)] --> sample_builder[⚙️ Build positive samples]
    dynamic_sources[(📥 Dynamic source collections)] --> spatial_composite[⚙️ Build global composite]
    static_sources[(📥 Static source assets)] --> spatial_composite
    sample_builder --> spatial_table[(💾 Spatial model table)]
    spatial_composite --> spatial_table
    spatial_table --> feature_manifest[📋 Freeze 13 features]
    feature_manifest --> target_model([🧠 Extra Trees target])
    spatial_table -.->|not stored| missing_lineage[⚠️ Event IDs dates and source timestamps]

    classDef source fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#1f2937
    classDef process fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    classDef warning fill:#fef9c3,stroke:#ca8a04,stroke-width:2px,color:#713f12

    class coolr_inventory,dynamic_sources,static_sources source
    class sample_builder,spatial_composite,feature_manifest,target_model process
    class missing_lineage warning
```

## 🔗 Event-to-sample lineage check

The spatial sample constructor reads the COOLR inventory, filters points to the Yen Bai polygon, creates positive features with only `landslide_presence=1`, and writes only `lon`, `lat`, predictors, and label. It discards `event_id`, `event_date`, source, and citation before exporting the model table.

An exact string-coordinate reconciliation was performed without a tolerance or nearest-neighbour rule:

| Reconciliation result | Count |
| --- | ---: |
| Positive model rows | 1,252 |
| Exact coordinate matches to a COOLR row | 1,252 |
| Matched coordinates with more than one COOLR row | 0 |
| Unique matched `event_id` values | 1,252 |
| Matched date 2017-08-02 | 718 |
| Matched date 2023-08-05 | 534 |

This establishes a deterministic recovery route for the positive rows, but it does **not** make the current model table self-describing. M2 must materialize and validate this exact crosswalk before using it. It must not use a spatial tolerance, a nearest-neighbour join, or an invented date for negative samples.

The source notebook requested 1,252 negative random points, while the exported spatial model table contains 1,198 negatives (54 fewer). The notebook contains explicit logic that can skip slow/failed extraction batches, but no retained run log attributes this 54-row difference to a particular batch. The cause is therefore **UNKNOWN**. The existing sample composition must remain frozen until it is explicitly accounted for.

## 🔍 Feature temporal classification

The full per-feature evidence is in `manifests/temporal_feature_manifest.csv`. Summary:

| Category | Frozen features |
| --- | --- |
| STATIC | `elevation`, `slope`, `aspect`, `roughness`, `clay`, `gamma` |
| DYNAMIC_WINDOW | `temperature_mean`, `soil_moisture_mean`, `rainfall_mean_annual`, `rainfall_max_3d`, `B4_mean`, `B8_mean` |
| DERIVED_DYNAMIC | `NDVI_mean` |
| DYNAMIC_POINT_IN_TIME | None |
| UNKNOWN | None in category; however, no dynamic model-table value has retained per-value source timestamps. |

### Verified construction rules

- Topography uses `USGS/SRTMGL1_003`; slope and aspect are `ee.Terrain.products`, and roughness is `focal_max(radius=1) - focal_min(radius=1)`.
- Clay uses OpenLandMap clay `b60`; gamma is computed from OpenLandMap bulk density `b60` as `raw * 10 * 9.81 / 1000`.
- ERA5 temperature and layer-2 soil moisture are each the unweighted mean of seven calendar-year means from `ECMWF/ERA5_LAND/DAILY_AGGR`.
- `rainfall_mean_annual` is the unweighted mean of annual GPM IMERG V07 mean hourly precipitation, annualized by `24 * 365.25`.
- `rainfall_max_3d` is a per-calendar-year backward 3-day ERA5 precipitation construction, followed by the maximum across years. Its legacy semantics reset at calendar-year boundaries.
- Sentinel B4/B8 are the unweighted mean of annual Sentinel-2 SR Harmonized composites, with `CLOUDY_PIXEL_PERCENTAGE < 20`, QA60 cloud/cirrus masking, and reflectance division by 10,000.
- `NDVI_mean` is calculated from the composite band values as `(B8_mean - B4_mean) / (B8_mean + B4_mean)`. It is not documented as a mean of scene-level NDVI.

Every dynamic construction is a global 2017-2023 aggregate applied to all spatial samples, rather than a value selected by event cutoff. The current model values do not retain contributing image IDs, observation timestamps, or aggregation membership.

## ⚙️ Temporal metadata and source metadata findings

- The inventory has `event_date` and raw epoch-millisecond `event_date_raw`, but no event time-of-day or datetime field. Event timing can be evaluated only at **date precision** unless a more precise authoritative event source is supplied.
- The raw/local dynamic helpers provide dates, not times of day. The final spatial table stores neither dates nor source references for its dynamic values.
- The construction notebook identifies source collections, but it does not persist a data snapshot/version manifest, Earth Engine image IDs, source timestamps, or per-value provenance.
- The static source assets are named in code, but no acquisition time, release version, or immutable asset metadata is captured locally. The static classifications are based on the documented construction, with MEDIUM—not HIGH—provenance confidence.
- The `filterDate` calls use `YYYY-01-01` and `YYYY-12-31` bounds. M1 does not assume an end-boundary interpretation; M4 must record and preserve the source API's applied boundary semantics.

## 🔧 Spatial CV and Extra Trees audit

The spatial-CV implementation builds 5 km blocks from lon/lat transformed to EPSG:32648 and applies `StratifiedGroupKFold` with five splits, shuffling, and `random_state=42`. This implementation and the 13-feature model can be reproduced from the stored notebook/model artifacts.

The task specification requires evaluation seeds 17, 29, 41, 53, and 67. Those five seeds do **not** appear in the inspected spatial-CV notebook, which uses 42. The serialized target model also uses 42. M1 records this discrepancy; M7 must not silently choose a replacement interpretation.

## 📦 Reproducibility fingerprints

| Artifact | SHA-256 |
| --- | --- |
| `satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv` | `ade9e80b329f33510c0174bdac24e9719eddc8cf6bc640a7f7c0333bf3c5e623` |
| `LSA_ensemble/outputs/feature_selection/feature_sets.json` | `8a6c9630ff42b34bf441aeccc0397c2382d123b9bd1a2c0cc97228ad4fd7559f` |
| `LSA_ensemble/outputs/feature_selection/REDUCED_PHYSICAL_audit_table.csv` | `3261aafbadb88a42efc2bbcd595db099a2660fcf36bd08ad59542c2fa212665b` |
| `LSA_ensemble/outputs/feature_selection/reduced_physical_dataset.csv` | `bacc10374a41c68654f388c70c9b4b864e10c36d2ae70b4e171b400f76c45c3c` |
| `LSA_ensemble/outputs/models/best_model_ET_REDUCED-PHYSICAL.pkl` | `34918e58d1c8262e7ed48073ebbdc05aa79cd15f247ec8f312a5e09e4206e7a5` |
| `satelite_data/data/landslide_inventory/landslide_events_vietnam_coolr.csv` | `23e93306cb42997ef459aacb13003389ee35bc3ee484f9d82e4ae59245ce3fe7` |
| `satelite_data/generate_lsa_spatial_dataset (2).ipynb` | `fec84de7caf3bcc3e65b216ebb6187b160d8e4b6c21f49b0abd9d830d64246e7` |
| `LSA_ensemble/03_feature_selection.ipynb` | `9d81b46c9cb62381fab74abd502a075203a452e450e2bcfd3612bde11e412626` |
| `LSA_ensemble/04_spatial_susceptibility_models_v2.ipynb` | `8fa280d04d0a415cc13d00945d4d7ec60fd10b5f60d04db4a1395400eb337c4d` |

## ⚠️ M2 review gate

M2 has not been performed. Before it is authorized, review these conditions:

1. **Date-only events:** retain `event_date` as date precision and define a conservative, explicit cutoff rule without creating an event time-of-day.
2. **Positive lineage:** create an exact-coordinate COOLR crosswalk for the 1,252 positives and fail if its row/event counts differ from the figures above. Keep negative rows without invented event IDs or dates.
3. **Dynamic provenance:** legacy composite values cannot be declared available for an event. M3/M4 need source-observation timestamps and image IDs retrieved/rebuilt from the named source collections, then persisted per reconstructed value.
4. **Static provenance:** record the source asset/version metadata before treating static values as fully reproducible.
5. **Sample composition:** preserve 1,252 positives and 1,198 negatives unless a documented, approved exclusion is made; do not assume the missing 54 negative requests can be regenerated.
6. **Frozen evaluation ambiguity:** resolve the documented `random_state=42` versus the specification's five required seeds before M7; do not modify the model hyperparameters or CV implementation.

No M2 files, cutoff definitions, availability labels, reconstructed data, or model runs were created in M1.
