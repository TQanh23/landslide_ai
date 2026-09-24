import pandas as pd
import ee
import datetime

ee.Initialize(project='annular-text-470908-b6')
df_crosswalk = pd.read_csv('results/m2/event_sample_crosswalk.csv')
original_df = pd.read_csv('satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv')
original_df['model_row_id'] = original_df.index
df = pd.merge(original_df, df_crosswalk[['model_row_id', 'event_date']], on='model_row_id', how='left')
df['label'] = df['landslide_presence']
df['cutoff_date'] = df.apply(lambda r: str(pd.to_datetime(r['event_date']).date()) if pd.notna(r['event_date']) else '2023-12-31', axis=1)

row = df.iloc[0]
pt = ee.Geometry.Point([row['lon'], row['lat']])
s2_sr = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(pt).filterDate('2017-01-01', '2024-01-01').filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
s2_toa = ee.ImageCollection("COPERNICUS/S2_HARMONIZED").filterBounds(pt).filterDate('2017-01-01', '2024-01-01').filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))

s2_clean = s2_sr.merge(s2_toa)
region_data = s2_clean.getRegion(pt, 10).getInfo()
print("Header:", region_data[0])
print("First row:", region_data[1])
