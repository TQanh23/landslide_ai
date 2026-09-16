# M3.5 Source Recovery Audit

## Search Results

1. **Earth Engine collection IDs**:
   - Found `ECMWF/ERA5_LAND/HOURLY` in `satelite_data/era5_land_data_crawl.ipynb`.
   - Found `NASA/GPM_L3/IMERG_V07` (or similar) in `satelite_data/GPM_IMERG_data_crawl.ipynb`.
   - Found `COPERNICUS/S2_SR_HARMONIZED` in `satelite_data/Sentinel-2_data_crawl.ipynb`.

2. **Project ID / Auth**:
   - Found `ee.Initialize(project='annular-text-470908-b6')`. Verified to work locally.

3. **Existing Raw CSV Exports**:
   - `satelite_data/data/era5_land_csv/` contains only 3 specific station datasets (`LaiChau_001`, `SonLa_001`, `YenBai_001`).
   - The 2,450 spatial coordinates for the original YenBai_LSA spatial model do *not* have pre-extracted CSVs in `satelite_data/data/master_dataset/crawl_optimized/`.

4. **Coordinate Sampling Code**:
   - Found batch extraction notebooks (`lsa_batch_export_optimized.ipynb`), which likely did `sampleRegions` or `reduceRegions`. However, the output of these exports is absent from the repository.

## Conclusion

The source data is NOT fully available as local CSV files for the 2,450 required spatial units. However, it is fully recoverable directly from Google Earth Engine using the project ID found in the original crawler notebooks. We will use EE batch extraction (e.g. `reduceRegions` or `sampleRegions`) on the 2,450 `YenBai_LSA_spatial_dataset.csv` coordinates to fetch the raw temporal observations, then perform the local aggregations according to the temporal validity contract.
