import os
import pandas as pd
import ee
import concurrent.futures
import math

ee.Initialize(project='annular-text-470908-b6')

CONTRACT_HASH = "a06946c7bf593d1906ef778460fb4de6cf81878c1cbe186b7bf75b460e5f8948"
VERSION = "M3.6_CORRECTED"

df_crosswalk = pd.read_csv('results/m2/event_sample_crosswalk.csv')
original_df = pd.read_csv('satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv')
original_df['model_row_id'] = original_df.index
df = pd.merge(original_df, df_crosswalk[['model_row_id', 'event_date']], on='model_row_id', how='left')
df['label'] = df['landslide_presence']
df['cutoff_date'] = df.apply(lambda r: str(pd.to_datetime(r['event_date']).date()) if pd.notna(r['event_date']) else '2023-12-31', axis=1)

POINTS_PER_CHUNK = 250
chunks = math.ceil(len(df) / POINTS_PER_CHUNK)

def extract_chunk(chunk_id):
    print(f"Starting chunk {chunk_id}")
    df_chunk = df.iloc[chunk_id * POINTS_PER_CHUNK : (chunk_id + 1) * POINTS_PER_CHUNK]
    
    # 1. ERA5 Precipitation (All Years)
    for year in range(2017, 2024):
        out_path = f'data/m3_6_corrected/raw/era5_precipitation/era5_precip_chunk_{chunk_id}_year_{year}.csv'
        if os.path.exists(out_path): continue
        
        long_rows = []
        start = ee.Date(f"{year}-01-01")
        end = ee.Date(f"{year+1}-01-01") if year < 2023 else ee.Date("2024-01-01")
        
        era5 = ee.ImageCollection('ECMWF/ERA5_LAND/DAILY_AGGR').filterDate(start, end).select('total_precipitation_sum')
        
        for idx, row in df_chunk.iterrows():
            pt = ee.Geometry.Point([row['lon'], row['lat']])
            try:
                region_data = era5.getRegion(pt, 11132).getInfo()
                if len(region_data) > 1:
                    header = region_data[0]
                    for r in region_data[1:]:
                        r_dict = dict(zip(header, r))
                        dt = pd.to_datetime(r_dict['time'], unit='ms')
                        date_str = dt.strftime('%Y-%m-%d')
                        long_rows.append({
                            'model_row_id': row['model_row_id'],
                            'lon': row['lon'],
                            'lat': row['lat'],
                            'source_date': date_str,
                            'source_timestamp': date_str + " 00:00:00",
                            'source_image_id': r_dict['id'],
                            'raw_precipitation_value': r_dict['total_precipitation_sum'],
                            'source_band': 'total_precipitation_sum',
                            'source_unit': 'm',
                            'cutoff_date': row['cutoff_date'],
                            'label': row['label'],
                            'extraction_version': VERSION,
                            'contract_hash': CONTRACT_HASH,
                            'source_collection': 'ECMWF/ERA5_LAND/DAILY_AGGR',
                            'cutoff_rule': '< event (pos) | <= cutoff (neg)'
                        })
            except Exception as e:
                pass
                
        if long_rows:
            pd.DataFrame(long_rows).to_csv(out_path, index=False)
            
    # 2. Missing 2023-12-31 for Negatives
    neg_chunk = df_chunk[df_chunk['label'] == 0]
    if not neg_chunk.empty:
        d_start = ee.Date("2023-12-31")
        d_end = ee.Date("2024-01-01")
        
        era5_mean = ee.ImageCollection('ECMWF/ERA5_LAND/HOURLY').filterDate(d_start, d_end).select(['temperature_2m', 'volumetric_soil_water_layer_1']).mean()
        gpm_sum = ee.ImageCollection('NASA/GPM_L3/IMERG_V07').filterDate(d_start, d_end).select(['precipitation']).map(lambda img: img.multiply(0.5)).sum().rename('precipitation')
        combined = era5_mean.addBands(gpm_sum)
        
        miss_rows = []
        for idx, row in neg_chunk.iterrows():
            pt = ee.Geometry.Point([row['lon'], row['lat']])
            try:
                val = combined.reduceRegion(reducer=ee.Reducer.first(), geometry=pt, scale=11132).getInfo()
                miss_rows.append({
                    'model_row_id': row['model_row_id'],
                    'source_date': '2023-12-31',
                    'source_id': '2023-12-31',
                    'temperature_2m': val.get('temperature_2m', pd.NA),
                    'volumetric_soil_water_layer_1': val.get('volumetric_soil_water_layer_1', pd.NA),
                    'precipitation': val.get('precipitation', pd.NA),
                    'cutoff_date': row['cutoff_date'],
                    'label': row['label'],
                    'extraction_version': VERSION,
                    'contract_hash': CONTRACT_HASH
                })
            except Exception as e:
                pass
                
        if miss_rows:
            miss_df = pd.DataFrame(miss_rows)
            miss_df[['model_row_id', 'source_date', 'source_id', 'temperature_2m', 'cutoff_date', 'label', 'extraction_version', 'contract_hash']].to_csv(f'data/m3_6_corrected/raw/era5_temperature/era5_temp_miss_chunk_{chunk_id}.csv', index=False)
            miss_df[['model_row_id', 'source_date', 'source_id', 'volumetric_soil_water_layer_1', 'cutoff_date', 'label', 'extraction_version', 'contract_hash']].to_csv(f'data/m3_6_corrected/raw/era5_soil_moisture/era5_sm_miss_chunk_{chunk_id}.csv', index=False)
            miss_df[['model_row_id', 'source_date', 'source_id', 'precipitation', 'cutoff_date', 'label', 'extraction_version', 'contract_hash']].to_csv(f'data/m3_6_corrected/raw/rainfall/gpm_miss_chunk_{chunk_id}.csv', index=False)

    print(f"Chunk {chunk_id} processed.")

# Use parallel processing
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
    executor.map(extract_chunk, range(chunks))
    
print("EE Recovery extraction complete.")
