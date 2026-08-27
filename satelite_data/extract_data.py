import ee
import pandas as pd
import os
import random

# Initialize Earth Engine
ee.Authenticate(auth_mode='localhost')
ee.Initialize(project='annular-text-470908-b6')

out_file = "d:/landslide_ai/satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv"
output_path = out_file
num_negative_samples = 2000

print("Loading Yen Bai geometry...")
yenbai = ee.FeatureCollection('FAO/GAUL/2015/level1') \
           .filter(ee.Filter.eq('ADM1_NAME', 'Yen Bai')) \
           .first() \
           .geometry()

print("Loading positive samples from COOLR...")
coolr_path = "d:/landslide_ai/satelite_data/data/landslide_inventory/landslide_events_vietnam_coolr.csv"

df_coolr = pd.read_csv(coolr_path)
df_coolr = df_coolr.dropna(subset=['event_lat', 'event_lon'])

pos_features = []
for _, row in df_coolr.iterrows():
    pt = ee.Geometry.Point([row['event_lon'], row['event_lat']])
    feat = ee.Feature(pt, {'landslide_presence': 1})
    pos_features.append(feat)

pos_fc = ee.FeatureCollection(pos_features)
pos_fc_yenbai = pos_fc.filterBounds(yenbai)

print("Building composite image for study period (2017-2023)...")
start_date = '2017-01-01'
end_date = '2023-12-31'
years = list(range(2017, 2024))

srtm = ee.Image("USGS/SRTMGL1_003").select("elevation")
terrain = ee.Terrain.products(srtm)
elevation = srtm.rename("elevation")
slope = terrain.select("slope").rename("slope")
aspect = terrain.select("aspect").rename("aspect")
roughness = elevation.focal_max(radius=1).subtract(elevation.focal_min(radius=1)).rename("roughness")
topo_img = elevation.addBands([slope, aspect, roughness])

clay = ee.Image("OpenLandMap/SOL/SOL_CLAY-WFRACTION_USDA-3A1A1A_M/v02").select('b60').rename('clay')
sand = ee.Image("OpenLandMap/SOL/SOL_SAND-WFRACTION_USDA-3A1A1A_M/v02").select('b60').rename('sand')
bulk_density_raw = ee.Image("OpenLandMap/SOL/SOL_BULKDENS-FINEEARTH_USDA-4A1H_M/v02").select('b60')
gamma = bulk_density_raw.multiply(10).multiply(9.81).divide(1000).rename('gamma')
soil_img = clay.addBands([sand, gamma])

yearly_temp_means, yearly_temp_mins, yearly_temp_maxs = [], [], []
yearly_sm_means, yearly_sm_mins, yearly_sm_maxs = [], [], []

for year in years:
    y_start = f'{year}-01-01'
    y_end = f'{year}-12-31'

    era5_year = ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR") \
                  .filterDate(y_start, y_end)

    temp_year = era5_year.select('temperature_2m')
    temp_c_year = temp_year.map(lambda img: img.subtract(273.15).copyProperties(img, img.propertyNames()))

    yearly_temp_means.append(temp_c_year.mean())
    yearly_temp_mins.append(temp_c_year.min())
    yearly_temp_maxs.append(temp_c_year.max())

    soil_moisture_year = era5_year.select('volumetric_soil_water_layer_2')
    yearly_sm_means.append(soil_moisture_year.mean())
    yearly_sm_mins.append(soil_moisture_year.min())
    yearly_sm_maxs.append(soil_moisture_year.max())

era5 = ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR").filterDate(start_date, end_date)

temp_mean = ee.ImageCollection(yearly_temp_means).mean().rename('temperature_mean')
temp_min = ee.ImageCollection(yearly_temp_mins).min().rename('temperature_min')
temp_max = ee.ImageCollection(yearly_temp_maxs).max().rename('temperature_max')

sm_mean = ee.ImageCollection(yearly_sm_means).mean().rename('soil_moisture_mean')
sm_min = ee.ImageCollection(yearly_sm_mins).min().rename('soil_moisture_min')
sm_max = ee.ImageCollection(yearly_sm_maxs).max().rename('soil_moisture_max')

meteo_img = temp_mean.addBands([temp_min, temp_max, sm_mean, sm_min, sm_max])

yearly_rainfall_annual = []
yearly_rainfall_max_1d = []

for year in years:
    y_start = f'{year}-01-01'
    y_end = f'{year}-12-31'

    gpm_year = ee.ImageCollection("NASA/GPM_L3/IMERG_V07") \
                 .filterDate(y_start, y_end) \
                 .select('precipitation')
    gpm_year_mean_hourly = gpm_year.mean()
    yearly_rainfall_annual.append(gpm_year_mean_hourly.multiply(24).multiply(365.25))

    era5_precip_year = era5.filterDate(y_start, y_end) \
                            .select('total_precipitation_sum') \
                            .map(lambda img: img.multiply(1000))
    yearly_rainfall_max_1d.append(era5_precip_year.max())

rainfall_mean_annual = ee.ImageCollection(yearly_rainfall_annual).mean().rename('rainfall_mean_annual')
rainfall_max_1d = ee.ImageCollection(yearly_rainfall_max_1d).max().rename('rainfall_max_1d')

precip_img = rainfall_mean_annual.addBands([rainfall_max_1d])

def maskS2clouds(image):
    qa = image.select('QA60')
    cloudBitMask = 1 << 10
    cirrusBitMask = 1 << 11
    mask = qa.bitwiseAnd(cloudBitMask).eq(0).And(qa.bitwiseAnd(cirrusBitMask).eq(0))
    return image.updateMask(mask).divide(10000)

yearly_s2_means = []
for year in years:
    y_start = f'{year}-01-01'
    y_end = f'{year}-12-31'

    s2_year = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED") \
                .filterDate(y_start, y_end) \
                .filterBounds(yenbai) \
                .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 20)) \
                .map(maskS2clouds)
    yearly_s2_means.append(s2_year.mean())

s2_mean = ee.ImageCollection(yearly_s2_means).mean()

b2 = s2_mean.select('B2').rename('B2_mean')
b3 = s2_mean.select('B3').rename('B3_mean')
b4 = s2_mean.select('B4').rename('B4_mean')
b8 = s2_mean.select('B8').rename('B8_mean')

ndvi = b8.subtract(b4).divide(b8.add(b4)).rename('NDVI_mean')
exg = b3.multiply(2).subtract(b4).subtract(b2).rename('ExG_mean')
gli = exg.divide(b3.multiply(2).add(b4).add(b2)).rename('GLI_mean')
ngrdi = b3.subtract(b4).divide(b3.add(b4)).rename('NGRDI_mean')
vari = b3.subtract(b4).divide(b3.add(b4).subtract(b2)).rename('VARI_mean')

opt_img = b2.addBands([b3, b4, b8, ndvi, exg, gli, ngrdi, vari])

composite = topo_img.addBands([soil_img, meteo_img, precip_img, opt_img])

print("Sampling positive locations...")
pos_sampled = composite.sampleRegions(
    collection=pos_fc_yenbai,
    scale=30,
    geometries=True,
    tileScale=16
)

print(f"Generating and sampling {num_negative_samples} negative locations...")
pos_buffer = pos_fc_yenbai.geometry().buffer(1000)
neg_roi = yenbai.difference(pos_buffer)

neg_sampled = composite.sample(
    region=neg_roi,
    scale=30,
    numPixels=num_negative_samples,
    geometries=True,
    seed=42,
    tileScale=16
)

def set_negative(feat):
    return feat.set('landslide_presence', 0)
neg_sampled = neg_sampled.map(set_negative)

final_fc = pos_sampled.merge(neg_sampled)

def add_coords(feat):
    coords = feat.geometry().coordinates()
    return feat.set('lon', coords.get(0), 'lat', coords.get(1))

final_fc = final_fc.map(add_coords)

print("Extracting data to local dataframe...")
url = final_fc.getDownloadURL(
    filetype='csv',
    selectors=['lon', 'lat'] + composite.bandNames().getInfo() + ['landslide_presence'],
    filename='lsa_dataset'
)

print(f"Downloading CSV from: {url}")
df_final = pd.read_csv(url)

os.makedirs(os.path.dirname(output_path), exist_ok=True)
df_final.to_csv(output_path, index=False)
print(f"Saved LSA spatial dataset to {output_path}")
print(f"Dataset shape: {df_final.shape}")
print(df_final['landslide_presence'].value_counts())
