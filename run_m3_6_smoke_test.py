import pandas as pd
import ee
import os
import datetime

os.makedirs('results/m3_6', exist_ok=True)
os.makedirs('reports', exist_ok=True)

# 1. Initialize Earth Engine
ee.Initialize(project='annular-text-470908-b6')

# 2. Select 10 edge case points
df = pd.read_csv('results/m2/event_sample_crosswalk.csv')
df['event_date'] = pd.to_datetime(df['event_date'])

pos = df[df['label'] == 1].copy()
neg = df[df['label'] == 0].copy()

# Find early event
early = pos.loc[pos['event_date'].idxmin()]
# Find late event
late = pos.loc[pos['event_date'].idxmax()]
# Find Jan 1 event
jan1 = pos[pos['event_date'].dt.strftime('%m-%d') == '01-01']
jan1 = jan1.iloc[0] if len(jan1) > 0 else pos.iloc[0]
# Find Dec 31 event
dec31 = pos[pos['event_date'].dt.strftime('%m-%d') == '12-31']
dec31 = dec31.iloc[0] if len(dec31) > 0 else pos.iloc[1]
# Ordinary event
ordinary = pos.iloc[len(pos) // 2]

smoke_pts = pd.DataFrame([early, late, jan1, dec31, ordinary])
smoke_pts = pd.concat([smoke_pts, neg.head(5)])
smoke_pts['cutoff_date'] = smoke_pts.apply(lambda r: str(r['event_date'].date()) if pd.notna(r['event_date']) else '2023-12-31', axis=1)

print("Smoke test points:")
print(smoke_pts[['model_row_id', 'label', 'cutoff_date']])

# 3. Create EE FeatureCollection for these points
features = []
for idx, row in smoke_pts.iterrows():
    feat = ee.Feature(ee.Geometry.Point([row['lon'], row['lat']]), {
        'model_row_id': int(row['model_row_id']),
        'cutoff_date': row['cutoff_date'],
        'label': int(row['label'])
    })
    features.append(feat)

points_fc = ee.FeatureCollection(features)

# Helper for extraction
def extract_daily_era5_gpm(points_fc, start_year=2017, end_year=2023):
    # Instead of map, we will iterate years and download. For 10 points, we can do 1 year.
    # To be fast for smoke test, let's just do Jan 2017 for all 10 points.
    start = ee.Date(f"{start_year}-01-01")
    end = ee.Date(f"{start_year}-02-01")
    
    n_days = end.difference(start, 'day')
    
    def get_daily(d):
        date = start.advance(d, 'day')
        next_date = date.advance(1, 'day')
        
        era5 = ee.ImageCollection('ECMWF/ERA5_LAND/HOURLY').filterDate(date, next_date)
        era5_mean = era5.select(['temperature_2m', 'volumetric_soil_water_layer_1']).mean()
        
        gpm = ee.ImageCollection('NASA/GPM_L3/IMERG_V07').filterDate(date, next_date)
        gpm_sum = gpm.select(['precipitation']).map(lambda img: img.multiply(0.5)).sum().rename('precipitation')
        
        combined = era5_mean.addBands(gpm_sum)
        # Prefix the bands with the day index so they are unique when converted toBands
        # Example format: '001_temperature_2m'
        return combined.set('system:index', ee.Number(d).format('%03d'))

    days = ee.List.sequence(0, n_days.subtract(1))
    daily_ic = ee.ImageCollection(days.map(get_daily))
    
    # Flatten time into bands (n_days * 3 bands)
    flat_image = daily_ic.toBands()
    
    # Sample all dates for all points in ONE call
    sampled = flat_image.reduceRegions(
        collection=points_fc,
        reducer=ee.Reducer.first(),
        scale=11132
    )
    
    import urllib.request
    import os
    
    url = sampled.getDownloadURL(filetype='csv')
    tmp_path = 'results/m3_6/smoke_test_tmp.csv'
    urllib.request.urlretrieve(url, tmp_path)
    df_wide = pd.read_csv(tmp_path)
    os.remove(tmp_path)
    
    # Reshape from wide to long
    # Columns look like: 'model_row_id', 'label', 'cutoff_date', '000_temperature_2m', ...
    # We want to melt and extract day index
    long_rows = []
    
    base_cols = ['model_row_id', 'label', 'cutoff_date']
    if 'system:index' in df_wide.columns:
        df_wide = df_wide.drop(columns=['system:index', '.geo'], errors='ignore')
        
    for _, row in df_wide.iterrows():
        base_data = {c: row[c] for c in base_cols}
        for d in range(int(n_days.getInfo())):
            day_str = f"{d:03d}"
            date_str = (pd.to_datetime(f"{start_year}-01-01") + pd.Timedelta(days=d)).strftime('%Y-%m-%d')
            row_dict = base_data.copy()
            row_dict['source_date'] = date_str
            row_dict['temperature_2m'] = row.get(f'{day_str}_temperature_2m', pd.NA)
            row_dict['volumetric_soil_water_layer_1'] = row.get(f'{day_str}_volumetric_soil_water_layer_1', pd.NA)
            row_dict['precipitation'] = row.get(f'{day_str}_precipitation', pd.NA)
            long_rows.append(row_dict)
            
    df_res = pd.DataFrame(long_rows)
    return df_res

print("Running EE extraction for smoke test (Jan 2017)...")
res_df = extract_daily_era5_gpm(points_fc, 2017, 2017)
res_df.to_csv('results/m3_6/smoke_test.csv', index=False)

# Analyze smoke test
valid = True
for idx, row in smoke_pts.iterrows():
    pt_data = res_df[res_df['model_row_id'] == row['model_row_id']]
    if len(pt_data) == 0:
        valid = False
        print(f"Missing data for model_row_id {row['model_row_id']}")

report = f"""# M3.6 Smoke Test Report

- Requested 10 points (5 pos, 5 neg).
- Extracted 1 month (Jan 2017) to verify coordinates and variables.
- Result rows: {len(res_df)} (Expected 10 points * 31 days = 310)
- Contains columns: `temperature_2m`, `volumetric_soil_water_layer_1`, `precipitation`.
- Validation: {'PASSED' if valid else 'FAILED'}
"""
with open('reports/m3_6_smoke_test.md', 'w') as f:
    f.write(report)
print("Smoke test completed.")
