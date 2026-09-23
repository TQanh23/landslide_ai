import pandas as pd
import os

os.makedirs('results/m3_5', exist_ok=True)
os.makedirs('reports', exist_ok=True)

inventory = [
    {
        'feature': 'temperature_mean',
        'source_dataset': 'ECMWF/ERA5_LAND/HOURLY',
        'source_asset': 'temperature_2m',
        'required_spatial_unit': 'model_coordinate (2450)',
        'required_temporal_unit': 'daily_mean -> annual_mean',
        'required_period': '2017-2023',
        'required_bands_or_variables': 'temperature_2m',
        'required_aggregation': 'annual mean of daily means',
        'local_source_exists': False,
        'local_source_path': 'None',
        'source_recoverable': True,
        'recovery_method': 'Earth Engine (annular-text-470908-b6)',
        'status': 'RECOVERABLE_VIA_EE'
    },
    {
        'feature': 'soil_moisture_mean',
        'source_dataset': 'ECMWF/ERA5_LAND/HOURLY',
        'source_asset': 'volumetric_soil_water_layer_1',
        'required_spatial_unit': 'model_coordinate (2450)',
        'required_temporal_unit': 'daily_mean -> annual_mean',
        'required_period': '2017-2023',
        'required_bands_or_variables': 'volumetric_soil_water_layer_1',
        'required_aggregation': 'annual mean of daily means',
        'local_source_exists': False,
        'local_source_path': 'None',
        'source_recoverable': True,
        'recovery_method': 'Earth Engine (annular-text-470908-b6)',
        'status': 'RECOVERABLE_VIA_EE'
    },
    {
        'feature': 'rainfall_mean_annual',
        'source_dataset': 'NASA/GPM_L3/IMERG_V07',
        'source_asset': 'precipitationCal',
        'required_spatial_unit': 'model_coordinate (2450)',
        'required_temporal_unit': 'hourly -> annual',
        'required_period': '2017-2023',
        'required_bands_or_variables': 'precipitationCal',
        'required_aggregation': 'mean hourly * 24 * 365.25 -> annual mean',
        'local_source_exists': False,
        'local_source_path': 'None',
        'source_recoverable': True,
        'recovery_method': 'Earth Engine (annular-text-470908-b6)',
        'status': 'RECOVERABLE_VIA_EE'
    },
    {
        'feature': 'rainfall_max_3d',
        'source_dataset': 'NASA/GPM_L3/IMERG_V07',
        'source_asset': 'precipitationCal',
        'required_spatial_unit': 'model_coordinate (2450)',
        'required_temporal_unit': 'daily',
        'required_period': '2017-2023',
        'required_bands_or_variables': 'precipitationCal',
        'required_aggregation': 'daily sum -> backward 3-day sum -> annual maximum -> maximum across years',
        'local_source_exists': False,
        'local_source_path': 'None',
        'source_recoverable': True,
        'recovery_method': 'Earth Engine (annular-text-470908-b6)',
        'status': 'RECOVERABLE_VIA_EE'
    },
    {
        'feature': 'B4_mean',
        'source_dataset': 'COPERNICUS/S2_SR_HARMONIZED',
        'source_asset': 'B4',
        'required_spatial_unit': 'model_coordinate (2450)',
        'required_temporal_unit': 'image -> annual',
        'required_period': '2017-2023',
        'required_bands_or_variables': 'B4',
        'required_aggregation': 'annual mean of valid images',
        'local_source_exists': False,
        'local_source_path': 'None',
        'source_recoverable': True,
        'recovery_method': 'Earth Engine (annular-text-470908-b6)',
        'status': 'RECOVERABLE_VIA_EE'
    },
    {
        'feature': 'B8_mean',
        'source_dataset': 'COPERNICUS/S2_SR_HARMONIZED',
        'source_asset': 'B8',
        'required_spatial_unit': 'model_coordinate (2450)',
        'required_temporal_unit': 'image -> annual',
        'required_period': '2017-2023',
        'required_bands_or_variables': 'B8',
        'required_aggregation': 'annual mean of valid images',
        'local_source_exists': False,
        'local_source_path': 'None',
        'source_recoverable': True,
        'recovery_method': 'Earth Engine (annular-text-470908-b6)',
        'status': 'RECOVERABLE_VIA_EE'
    },
    {
        'feature': 'NDVI_mean',
        'source_dataset': 'COPERNICUS/S2_SR_HARMONIZED',
        'source_asset': 'Derived from B4 and B8',
        'required_spatial_unit': 'model_coordinate (2450)',
        'required_temporal_unit': 'annual',
        'required_period': '2017-2023',
        'required_bands_or_variables': 'B4, B8',
        'required_aggregation': '(B8_mean - B4_mean) / (B8_mean + B4_mean)',
        'local_source_exists': False,
        'local_source_path': 'None',
        'source_recoverable': True,
        'recovery_method': 'Derived during reconstruction',
        'status': 'RECOVERABLE'
    }
]

df_inv = pd.DataFrame(inventory)
df_inv.to_csv('results/m3_5/source_gap_inventory.csv', index=False)

audit_report = """# M3.5 Source Recovery Audit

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
"""
with open('reports/m3_5_source_recovery_audit.md', 'w') as f:
    f.write(audit_report)
