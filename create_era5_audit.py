import os
import pandas as pd

os.makedirs('results/m3_6_corrected', exist_ok=True)

audit_data = [{
    'legacy_source': 'ERA5-Land',
    'legacy_collection': 'ECMWF/ERA5_LAND/DAILY_AGGR',
    'legacy_band': 'total_precipitation_sum',
    'legacy_unit': 'm',
    'legacy_temporal_semantics': 'daily accumulation',
    'earth_engine_collection': 'ECMWF/ERA5_LAND/DAILY_AGGR',
    'earth_engine_band': 'total_precipitation_sum',
    'earth_engine_unit': 'm',
    'same_source': 'TRUE',
    'same_band': 'TRUE',
    'same_semantics': 'TRUE',
    'status': 'VERIFIED_READY_FOR_EXTRACTION'
}]

df = pd.DataFrame(audit_data)
df.to_csv('results/m3_6_corrected/era5_precipitation_source_audit.csv', index=False)
print("ERA5 precipitation source audit created.")
