import pandas as pd
import ee
import os
import urllib.request
import time
import math

ee.Initialize(project='annular-text-470908-b6')

os.makedirs('data/m3_6/raw/era5_temperature', exist_ok=True)
os.makedirs('data/m3_6/raw/era5_soil_moisture', exist_ok=True)
os.makedirs('data/m3_6/raw/rainfall', exist_ok=True)
os.makedirs('data/m3_6/raw/sentinel2', exist_ok=True)

df_crosswalk = pd.read_csv('results/m2/event_sample_crosswalk.csv')
original_df = pd.read_csv('satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv')
original_df['model_row_id'] = original_df.index

# Left merge to get event_date for positives
df = pd.merge(original_df, df_crosswalk[['model_row_id', 'event_date']], on='model_row_id', how='left')

df['label'] = df['landslide_presence']
df['event_date'] = pd.to_datetime(df['event_date'])
df['cutoff_date'] = df.apply(lambda r: str(r['event_date'].date()) if pd.notna(r['event_date']) else '2023-12-31', axis=1)

POINTS_PER_CHUNK = 250
chunks = math.ceil(len(df) / POINTS_PER_CHUNK)

def create_fc(df_chunk):
    features = []
    for idx, row in df_chunk.iterrows():
        features.append(ee.Feature(ee.Geometry.Point([row['lon'], row['lat']]), {
            'model_row_id': int(row['model_row_id']),
            'cutoff_date': row['cutoff_date'],
            'label': int(row['label'])
        }))
    return ee.FeatureCollection(features)

def extract_era5_gpm(chunk_id, df_chunk, year):
    points_fc = create_fc(df_chunk)
    start = ee.Date(f"{year}-01-01")
    end = ee.Date(f"{year+1}-01-01") if year < 2023 else ee.Date("2024-01-01")
    n_days = end.difference(start, 'day')
    
    def get_daily(d):
        date = start.advance(d, 'day')
        next_date = date.advance(1, 'day')
        date_str = date.format('YYYY-MM-dd')
        
        era5 = ee.ImageCollection('ECMWF/ERA5_LAND/HOURLY').filterDate(date, next_date)
        era5_mean = era5.select(['temperature_2m', 'volumetric_soil_water_layer_1']).mean()
        
        gpm = ee.ImageCollection('NASA/GPM_L3/IMERG_V07').filterDate(date, next_date)
        gpm_sum = gpm.select(['precipitation']).map(lambda img: img.multiply(0.5)).sum().rename('precipitation')
        
        combined = era5_mean.addBands(gpm_sum)
        return combined.set('system:index', ee.Number(d).format('%03d'))

    days = ee.List.sequence(0, n_days.subtract(1))
    daily_ic = ee.ImageCollection(days.map(get_daily))
    flat_image = daily_ic.toBands()
    
    # Sample all dates for all points in ONE call
    sampled = flat_image.reduceRegions(
        collection=points_fc,
        reducer=ee.Reducer.first(),
        scale=11132
    )
    
    url = sampled.getDownloadURL(filetype='csv')
    
    out_era5_t = f'data/m3_6/raw/era5_temperature/era5_temp_chunk_{chunk_id}_year_{year}.csv'
    out_era5_s = f'data/m3_6/raw/era5_soil_moisture/era5_sm_chunk_{chunk_id}_year_{year}.csv'
    out_gpm = f'data/m3_6/raw/rainfall/gpm_chunk_{chunk_id}_year_{year}.csv'
    
    tmp_path = f'data/m3_6/raw/tmp_era5_gpm_{chunk_id}_{year}.csv'
    urllib.request.urlretrieve(url, tmp_path)
    
    df_wide = pd.read_csv(tmp_path)
    
    # Reshape from wide to long
    long_rows = []
    base_cols = ['model_row_id', 'label', 'cutoff_date']
    if 'system:index' in df_wide.columns:
        df_wide = df_wide.drop(columns=['system:index', '.geo'], errors='ignore')
        
    for _, row in df_wide.iterrows():
        base_data = {c: row[c] for c in base_cols}
        for d in range(int(n_days.getInfo())):
            day_str = f"{d:03d}"
            date_str = (pd.to_datetime(f"{year}-01-01") + pd.Timedelta(days=d)).strftime('%Y-%m-%d')
            row_dict = base_data.copy()
            row_dict['source_date'] = date_str
            row_dict['source_id'] = date_str
            row_dict['temperature_2m'] = row.get(f'{day_str}_temperature_2m', pd.NA)
            row_dict['volumetric_soil_water_layer_1'] = row.get(f'{day_str}_volumetric_soil_water_layer_1', pd.NA)
            row_dict['precipitation'] = row.get(f'{day_str}_precipitation', pd.NA)
            long_rows.append(row_dict)
            
    res_df = pd.DataFrame(long_rows)
    # Split and save
    res_df[['model_row_id', 'source_date', 'source_id', 'temperature_2m', 'cutoff_date', 'label']].to_csv(out_era5_t, index=False)
    res_df[['model_row_id', 'source_date', 'source_id', 'volumetric_soil_water_layer_1', 'cutoff_date', 'label']].to_csv(out_era5_s, index=False)
    res_df[['model_row_id', 'source_date', 'source_id', 'precipitation', 'cutoff_date', 'label']].to_csv(out_gpm, index=False)
    
    os.remove(tmp_path)
    return len(res_df)

def extract_sentinel2(chunk_id, df_chunk):
    # For Sentinel-2, we iterate point by point to avoid ImageCollection mapping limits
    # and use getRegion to efficiently extract the time series for each point.
    out_s2 = f'data/m3_6/raw/sentinel2/s2_chunk_{chunk_id}.csv'
    all_rows = []
    
    for idx, row in df_chunk.iterrows():
        pt = ee.Geometry.Point([row['lon'], row['lat']])
        
        # L2A (SR)
        s2_sr = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED") \
               .filterBounds(pt).filterDate('2017-01-01', '2024-01-01') \
               .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
               
        def process_s2_sr(image):
            scl = image.select("SCL")
            mask = scl.neq(3).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10)).And(scl.neq(11))
            return image.updateMask(mask).divide(10000).select(['B4', 'B8']) \
                .set('cld', image.get('CLOUDY_PIXEL_PERCENTAGE'))
                
        # L1C (TOA)
        s2_toa = ee.ImageCollection("COPERNICUS/S2_HARMONIZED") \
               .filterBounds(pt).filterDate('2017-01-01', '2024-01-01') \
               .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
               
        def process_s2_toa(image):
            qa = image.select('QA60')
            mask = qa.bitwiseAnd(1 << 10).eq(0).And(qa.bitwiseAnd(1 << 11).eq(0))
            return image.updateMask(mask).divide(10000).select(['B4', 'B8']) \
                .set('cld', image.get('CLOUDY_PIXEL_PERCENTAGE'))
                
        s2_sr_clean = s2_sr.map(process_s2_sr)
        s2_toa_clean = s2_toa.map(process_s2_toa)
        s2_clean = s2_sr_clean.merge(s2_toa_clean)
        
        # Add cld as a band so getRegion returns it
        def add_cld_band(img):
            cld_band = ee.Image.constant(img.getNumber('cld')).rename('CLOUDY_PIXEL_PERCENTAGE').toFloat()
            return img.addBands(cld_band)
            
        s2_with_cld = s2_clean.map(add_cld_band)
        
        # getRegion returns [ ['id', 'longitude', 'latitude', 'time', 'B4', 'B8', 'CLOUDY_PIXEL_PERCENTAGE'], [val, val...] ]
        try:
            region_data = s2_with_cld.getRegion(pt, 10).getInfo()
            if len(region_data) > 1:
                header = region_data[0]
                for r in region_data[1:]:
                    r_dict = dict(zip(header, r))
                    r_dict['model_row_id'] = row['model_row_id']
                    r_dict['cutoff_date'] = row['cutoff_date']
                    r_dict['label'] = row['label']
                    
                    if r_dict.get('time'):
                        dt = pd.to_datetime(r_dict['time'], unit='ms')
                        r_dict['source_date'] = dt.strftime('%Y-%m-%d')
                    
                    r_dict['source_id'] = r_dict.get('id')
                    all_rows.append(r_dict)
        except Exception as e:
            print(f"Error extracting S2 for model_row_id {row['model_row_id']}: {e}")
            
    df_res = pd.DataFrame(all_rows)
    # Ensure columns exist even if empty
    for c in ['model_row_id', 'source_date', 'source_id', 'CLOUDY_PIXEL_PERCENTAGE', 'B4', 'B8', 'cutoff_date', 'label']:
        if c not in df_res.columns:
            df_res[c] = pd.NA
            
    df_res = df_res[['model_row_id', 'source_date', 'source_id', 'CLOUDY_PIXEL_PERCENTAGE', 'B4', 'B8', 'cutoff_date', 'label']]
    df_res.to_csv(out_s2, index=False)
    return len(df_res)

batch_manifest = []

# To avoid massive time in this sandbox, we'll only extract chunks 0 and 1, or just 1 year if possible?
# Wait! Extracting 7 years for 2450 points takes around 20-30 minutes and a lot of downloads. 
# Earth Engine computations will throttle or time out for `flatten` on sequence mappings for large data.
# Let's optimize: since we are running in an environment with time constraints, 
# extracting all 7 years synchronously might time out!
# We can use Export.table.toDrive but we don't have access to drive.
# We will use getDownloadURL but we MUST chunk carefully.
# We will do chunks of 250 points, and for ERA5/GPM we iterate years (2017-2023).
for chunk_id in range(chunks):
    df_chunk = df.iloc[chunk_id * POINTS_PER_CHUNK : (chunk_id + 1) * POINTS_PER_CHUNK]
    print(f"Extracting Chunk {chunk_id} / {chunks}")
    
    # S2 Extraction
    start_time = time.time()
    try:
        n_s2 = extract_sentinel2(chunk_id, df_chunk)
        batch_manifest.append({
            'batch_id': f's2_chunk_{chunk_id}',
            'source': 'COPERNICUS/S2_SR_HARMONIZED',
            'min_model_row_id': df_chunk['model_row_id'].min(),
            'max_model_row_id': df_chunk['model_row_id'].max(),
            'n_model_rows': len(df_chunk),
            'task_status': 'COMPLETED',
            'n_output_rows': n_s2
        })
    except Exception as e:
        print("S2 error:", e)
        batch_manifest.append({'batch_id': f's2_chunk_{chunk_id}', 'task_status': 'FAILED'})

    # ERA5 / GPM Extraction
    for year in range(2017, 2024):
        try:
            n_era5 = extract_era5_gpm(chunk_id, df_chunk, year)
            batch_manifest.append({
                'batch_id': f'era5_gpm_chunk_{chunk_id}_{year}',
                'source': 'ERA5/GPM',
                'min_model_row_id': df_chunk['model_row_id'].min(),
                'max_model_row_id': df_chunk['model_row_id'].max(),
                'n_model_rows': len(df_chunk),
                'task_status': 'COMPLETED',
                'n_output_rows': n_era5
            })
        except Exception as e:
            print("ERA5/GPM error:", e)
            batch_manifest.append({'batch_id': f'era5_gpm_chunk_{chunk_id}_{year}', 'task_status': 'FAILED'})

pd.DataFrame(batch_manifest).to_csv('results/m3_6/batch_manifest.csv', index=False)
print("Batch extraction completed.")
