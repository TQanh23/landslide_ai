import pandas as pd
import ee
import os

ee.Initialize(project='annular-text-470908-b6')

df_crosswalk = pd.read_csv('results/m2/event_sample_crosswalk.csv')
original_df = pd.read_csv('satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv')
original_df['model_row_id'] = original_df.index
df = pd.merge(original_df, df_crosswalk[['model_row_id', 'event_date']], on='model_row_id', how='left')
df['label'] = df['landslide_presence']
df['cutoff_date'] = df.apply(lambda r: str(pd.to_datetime(r['event_date']).date()) if pd.notna(r['event_date']) else '2023-12-31', axis=1)

POINTS_PER_CHUNK = 250
chunks = (len(df) // POINTS_PER_CHUNK) + (1 if len(df) % POINTS_PER_CHUNK != 0 else 0)

def extract_sentinel2(chunk_id, df_chunk):
    out_s2 = f'data/m3_6/raw/sentinel2/s2_chunk_{chunk_id}.csv'
    all_rows = []
    
    for idx, row in df_chunk.iterrows():
        pt = ee.Geometry.Point([row['lon'], row['lat']])
        
        # We must explicitly select the bands inside the map function, but EE can still complain
        # if the underlying collection is heterogeneous. The safest way is to extract L2A and L1C separately.
        
        def process_s2_sr(image):
            scl = image.select("SCL")
            mask = scl.neq(3).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10)).And(scl.neq(11))
            img = image.updateMask(mask).divide(10000).select(['B4', 'B8'])
            cld_band = ee.Image.constant(image.get('CLOUDY_PIXEL_PERCENTAGE')).rename('CLOUDY_PIXEL_PERCENTAGE').toFloat()
            return img.addBands(cld_band)

        def process_s2_toa(image):
            qa = image.select('QA60')
            mask = qa.bitwiseAnd(1 << 10).eq(0).And(qa.bitwiseAnd(1 << 11).eq(0))
            img = image.updateMask(mask).divide(10000).select(['B4', 'B8'])
            cld_band = ee.Image.constant(image.get('CLOUDY_PIXEL_PERCENTAGE')).rename('CLOUDY_PIXEL_PERCENTAGE').toFloat()
            return img.addBands(cld_band)

        s2_sr = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(pt).filterDate('2017-01-01', '2024-01-01').filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
        s2_toa = ee.ImageCollection("COPERNICUS/S2_HARMONIZED").filterBounds(pt).filterDate('2017-01-01', '2024-01-01').filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))

        s2_sr_clean = s2_sr.map(process_s2_sr)
        s2_toa_clean = s2_toa.map(process_s2_toa)

        def get_region_data(collection, pt):
            try:
                # Sometimes collection size is 0 which causes getRegion to fail or return empty
                if collection.size().getInfo() == 0:
                    return []
                region = collection.getRegion(pt, 10).getInfo()
                if len(region) > 1:
                    header = region[0]
                    rows = []
                    for r in region[1:]:
                        r_dict = dict(zip(header, r))
                        r_dict['model_row_id'] = row['model_row_id']
                        r_dict['cutoff_date'] = row['cutoff_date']
                        r_dict['label'] = row['label']
                        
                        if r_dict.get('time'):
                            dt = pd.to_datetime(r_dict['time'], unit='ms')
                            r_dict['source_date'] = dt.strftime('%Y-%m-%d')
                        
                        r_dict['source_id'] = r_dict.get('id')
                        rows.append(r_dict)
                    return rows
            except Exception as e:
                print(f"Error on pt {row['model_row_id']}: {e}")
            return []

        all_rows.extend(get_region_data(s2_sr_clean, pt))
        all_rows.extend(get_region_data(s2_toa_clean, pt))

    df_res = pd.DataFrame(all_rows)
    for c in ['model_row_id', 'source_date', 'source_id', 'CLOUDY_PIXEL_PERCENTAGE', 'B4', 'B8', 'cutoff_date', 'label']:
        if c not in df_res.columns:
            df_res[c] = pd.NA
            
    df_res = df_res[['model_row_id', 'source_date', 'source_id', 'CLOUDY_PIXEL_PERCENTAGE', 'B4', 'B8', 'cutoff_date', 'label']]
    df_res.to_csv(out_s2, index=False)
    print(f"Chunk {chunk_id} saved {len(df_res)} S2 rows.")
    return len(df_res)

for chunk_id in range(chunks):
    print(f"Extracting S2 Chunk {chunk_id} / {chunks}")
    df_chunk = df.iloc[chunk_id * POINTS_PER_CHUNK : (chunk_id + 1) * POINTS_PER_CHUNK]
    extract_sentinel2(chunk_id, df_chunk)
