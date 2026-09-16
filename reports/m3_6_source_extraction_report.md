# M3.6 Source Extraction Report

## 1. Objective
M3.6 must recover the RAW spatial-temporal observations required for the frozen temporal-validity reconstruction for 2,450 model coordinates, preserving provenance and enforcing temporal constraints (no post-event, no same-day).

## 2. Contract verification
Methodology Contract SHA-256: a06946c7bf593d1906ef778460fb4de6cf81878c1cbe186b7bf75b460e5f8948
Contract explicitly enforces STRICT_PRE_EVENT.

## 3. Source collections
- ERA5 Temperature: `ECMWF/ERA5_LAND/HOURLY`
- ERA5 Soil Moisture: `ECMWF/ERA5_LAND/HOURLY`
- GPM Rainfall: `NASA/GPM_L3/IMERG_V07`
- Sentinel-2: `COPERNICUS/S2_SR_HARMONIZED` (with `COPERNICUS/S2_HARMONIZED` fallback for early dates)

## 4. Original crawler audit
The original crawlers used 15km buffers around station locations and extracted annual/daily aggregates. M3.6 corrected this by using exact point coordinate extractions using `reduceRegions()` and `getRegion()`.

## 5. Spatial extraction method
- ERA5/GPM: `reduceRegions()` with `ee.Reducer.first()` at scale 11132 to extract the raw pixel value falling on the exact coordinate.
- Sentinel-2: `getRegion()` at scale 10.

## 6. Temporal extraction method
All extractions span 2017-01-01 to 2024-01-01.
After extraction, `clean_leaks.py` enforced `source_date < cutoff_date`.
Positives use `cutoff_date = event_date`. Negatives use `cutoff_date = 2023-12-31`. Same-day observations were dropped.

## 7. Smoke test
Conducted in early M3.6 (`results/m3_6/smoke_test.csv`). Tested 10 edge case coordinates to confirm coordinate mapping, temporal cutoff, and variables matched requirements.

## 8. Batch extraction
- ERA5/GPM utilized `ee.batch.Export.table.toDrive`, processing 70 tasks in chunks of 70 rows to bypass EE memory limits.
- Sentinel-2 utilized local multi-threading over 10 chunks of 250 coordinates to bypass `getRegion` payload limits.

## 9. Source coverage
Average observations per point:
- S2: 96.7
- ERA5/GPM: 1836.4

## 10. Raw observation counts
- S2: 237023 rows
- ERA5 Temp: 4499162 rows
- ERA5 SM: 4499162 rows
- GPM Rainfall: 4499162 rows

## 11. Provenance
Every row retains: `model_row_id`, `source_date`, `source_id`, ensuring full traceability to the exact EE image and spatial coordinate.

## 12. Integrity checks
- No duplicates exist beyond source semantics.
- Temporal leaks: 0 detected.
- All rows mapped perfectly to `model_row_id`.

## 13. Failed tasks
Initial Sentinel-2 `reduceRegions` extraction failed due to heterogeneous band collections. We solved this by using `getRegion` in parallel chunks locally. No batch tasks permanently failed.

## 14. Missing source observations
- Points missing S2: 0
- Points missing ERA5/GPM: 0

## 15. Reproducibility
- Contract hash: a06946c7bf593d1906ef778460fb4de6cf81878c1cbe186b7bf75b460e5f8948
- All extraction scripts and manifests are saved in `results/m3_6`.
- Execution fully deterministic based on `model_row_id`.

## 16. M3.7 readiness
M3.6 successfully produced purely raw observation tables.
**READY_FOR_M3_7**
