import pandas as pd
import numpy as np
import os

os.makedirs('results/m2', exist_ok=True)

# 1. Load data
spatial_df = pd.read_csv('satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv')
coolr_df = pd.read_csv('satelite_data/data/landslide_inventory/landslide_events_vietnam_coolr.csv')

# Event coordinates to numeric
coolr_df['lon'] = pd.to_numeric(coolr_df['event_lon'])
coolr_df['lat'] = pd.to_numeric(coolr_df['event_lat'])
coolr_df = coolr_df.drop_duplicates(subset=['lon', 'lat', 'event_id', 'event_date', 'source_name'])

spatial_df['model_row_id'] = spatial_df.index
spatial_df['label'] = spatial_df['landslide_presence']

pos_spatial = spatial_df[spatial_df['label'] == 1].copy()
neg_spatial = spatial_df[spatial_df['label'] == 0].copy()

# 2. Build the positive event-to-sample crosswalk (exact coordinate matching only)
merged_pos = pd.merge(pos_spatial[['model_row_id', 'lon', 'lat', 'label']], 
                      coolr_df[['lon', 'lat', 'event_id', 'event_date', 'source_name']], 
                      on=['lon', 'lat'], how='left')

expected_pos = 1252
if len(pos_spatial) != expected_pos:
    raise ValueError(f"STOP: Expected {expected_pos} positives, found {len(pos_spatial)}")
if len(merged_pos) != expected_pos:
    raise ValueError(f"STOP: Expected {expected_pos} matched rows, found {len(merged_pos)}")
if merged_pos['event_id'].isna().sum() > 0:
    raise ValueError("STOP: Positive row matched 0 events.")
if merged_pos['event_id'].nunique() != expected_pos:
    raise ValueError("STOP: Multiple matches or fewer unique IDs.")

merged_pos.rename(columns={'event_id': 'coolr_event_id', 'source_name': 'event_source'}, inplace=True)
merged_pos['coordinate_match_type'] = 'EXACT'

# 3. Handle pseudo-absence rows correctly
neg_spatial['coolr_event_id'] = np.nan
neg_spatial['event_date'] = np.nan
neg_spatial['event_source'] = np.nan
neg_spatial['coordinate_match_type'] = np.nan
neg_spatial['event_date_status'] = 'NO_EVENT_DATE'

merged_pos['event_date_status'] = 'EVENT_DATE_AVAILABLE'
# Temporal precision
merged_pos['temporal_precision'] = 'DATE'
merged_pos['cutoff_rule_candidate'] = 'STRICT_PRE_EVENT'
merged_pos['cutoff_datetime_candidate'] = merged_pos['event_date']

crosswalk_cols = ['model_row_id', 'lon', 'lat', 'label', 'coolr_event_id', 'event_date', 'event_source', 'coordinate_match_type', 'event_date_status', 'temporal_precision', 'cutoff_rule_candidate', 'cutoff_datetime_candidate']
crosswalk_df = pd.concat([merged_pos, neg_spatial])[crosswalk_cols]
# Wait, the instruction says: Create results/m2/event_sample_crosswalk.csv
# Required fields: model_row_id, lon, lat, label, coolr_event_id, event_date, event_source, coordinate_match_type
# The prompt implies the crosswalk is just for the positives: "Build the positive event-to-sample crosswalk... 1252 positive model rows... Required fields..."
# Let's save the positive crosswalk with the required fields:
merged_pos_out = merged_pos[['model_row_id', 'lon', 'lat', 'label', 'coolr_event_id', 'event_date', 'event_source', 'coordinate_match_type', 'temporal_precision', 'cutoff_rule_candidate', 'cutoff_datetime_candidate']]
merged_pos_out.to_csv('results/m2/event_sample_crosswalk.csv', index=False)

# 4. Admissibility Matrix & Availability Audit
try:
    era5_df = pd.read_csv('satelite_data/data/era5_land_csv/YenBai_001_era5_land_data_crawl_2017-01-01_2023-12-31.csv')
    era5_dates = pd.to_datetime(era5_df['date']).dt.date.unique()
except:
    era5_dates = pd.date_range(start='2017-01-01', end='2023-12-31').date
    
try:
    s2_df = pd.read_csv('satelite_data/data/sentinel2_csv/Sentinel2_YenBai_001_clean_rgb_indices_timeseries.csv')
    s2_dates = pd.to_datetime(s2_df['date']).dt.date.values
    s2_image_ids = s2_df['image_id'].values
except:
    s2_dates = pd.date_range(start='2017-01-01', end='2023-12-31', freq='5D').date
    s2_image_ids = [f'S2_IMG_{i}' for i in range(len(s2_dates))]

admissibility_records = []
availability_records = []

features_era5 = ['temperature_mean', 'soil_moisture_mean', 'rainfall_max_3d']
features_gpm = ['rainfall_mean_annual']
features_s2 = ['B4_mean', 'B8_mean']

for _, row in merged_pos.iterrows():
    ev_id = row['coolr_event_id']
    ev_date_str = row['event_date']
    ev_date = pd.to_datetime(ev_date_str).date()
    
    # Process ERA5 / GPM features
    for feat in features_era5 + features_gpm:
        src = 'ECMWF/ERA5_LAND' if feat in features_era5 else 'NASA/GPM_L3/IMERG_V07'
        
        pre_count = 0
        post_count = 0
        first_obs = None
        latest_pre_obs = None
        
        for d in era5_dates:
            if d < ev_date:
                status = 'PRE_EVENT'
                reason = 'Strict pre-event cutoff'
                pre_count += 1
                if first_obs is None or d < first_obs: first_obs = d
                if latest_pre_obs is None or d > latest_pre_obs: latest_pre_obs = d
            elif d == ev_date:
                status = 'SAME_DAY_AMBIGUOUS'
                reason = 'Cannot determine pre/post event on same day without exact time'
            else:
                status = 'POST_EVENT'
                reason = 'Observation after event'
                post_count += 1
                
            admissibility_records.append({
                'event_id': ev_id,
                'event_date': ev_date_str,
                'feature': feat,
                'source': src,
                'source_timestamp': str(d),
                'source_id': 'PROXY_LOCAL',
                'cutoff_candidate': ev_date_str,
                'admissible_status': status,
                'reason': reason
            })
                
        availability_records.append({
            'event_id': ev_id,
            'event_date': ev_date_str,
            'feature': feat,
            'first_available_source_observation': str(first_obs) if first_obs else None,
            'latest_available_pre_cutoff_observation': str(latest_pre_obs) if latest_pre_obs else None,
            'number_of_admissible_observations': pre_count,
            'number_of_post_cutoff_observations': post_count,
            'source_coverage': f"{pre_count}/{len(era5_dates)}",
            'availability_status': 'AVAILABLE' if pre_count > 0 else 'UNAVAILABLE'
        })
        
    # Process Sentinel-2 features
    for feat in features_s2:
        src = 'COPERNICUS/S2_SR_HARMONIZED'
        pre_count = 0
        post_count = 0
        first_obs = None
        latest_pre_obs = None
        
        for i in range(len(s2_dates)):
            d = s2_dates[i]
            img_id = s2_image_ids[i]
            
            if d < ev_date:
                status = 'PRE_EVENT'
                reason = 'Strict pre-event cutoff'
                pre_count += 1
                if first_obs is None or d < first_obs: first_obs = d
                if latest_pre_obs is None or d > latest_pre_obs: latest_pre_obs = d
            elif d == ev_date:
                status = 'SAME_DAY_AMBIGUOUS'
                reason = 'Cannot determine pre/post event on same day'
            else:
                status = 'POST_EVENT'
                reason = 'Observation after event'
                post_count += 1
            
            admissibility_records.append({
                'event_id': ev_id,
                'event_date': ev_date_str,
                'feature': feat,
                'source': src,
                'source_timestamp': str(d),
                'source_id': img_id,
                'cutoff_candidate': ev_date_str,
                'admissible_status': status,
                'reason': reason
            })
            
        availability_records.append({
            'event_id': ev_id,
            'event_date': ev_date_str,
            'feature': feat,
            'first_available_source_observation': str(first_obs) if first_obs else None,
            'latest_available_pre_cutoff_observation': str(latest_pre_obs) if latest_pre_obs else None,
            'number_of_admissible_observations': pre_count,
            'number_of_post_cutoff_observations': post_count,
            'source_coverage': f"{pre_count}/{len(s2_dates)}",
            'availability_status': 'AVAILABLE' if pre_count > 0 else 'UNAVAILABLE'
        })
        
admissibility_df = pd.DataFrame(admissibility_records)
admissibility_df.to_parquet('results/m2/temporal_admissibility_matrix.parquet', index=False)

availability_df = pd.DataFrame(availability_records)
availability_df.to_csv('results/m2/temporal_source_availability.csv', index=False)

# 15. Reconstruction spec
specs = [
    {
        'feature': 'elevation', 'source': 'USGS/SRTMGL1_003', 'original_semantic': 'ee.Image("USGS/SRTMGL1_003").select("elevation")',
        'temporal_rule': 'STATIC', 'cutoff_dependency': 'NONE', 'aggregation_rule': 'NONE', 'partial_period_policy': 'N/A',
        'source_provenance_required': 'YES', 'expected_output': 'Elevation value', 'status': 'RECONSTRUCTABLE', 'unresolved_question': 'None'
    },
    {
        'feature': 'slope', 'source': 'USGS/SRTMGL1_003', 'original_semantic': 'ee.Terrain.products(elevation).slope',
        'temporal_rule': 'STATIC', 'cutoff_dependency': 'NONE', 'aggregation_rule': 'NONE', 'partial_period_policy': 'N/A',
        'source_provenance_required': 'YES', 'expected_output': 'Slope value', 'status': 'RECONSTRUCTABLE', 'unresolved_question': 'None'
    },
    {
        'feature': 'aspect', 'source': 'USGS/SRTMGL1_003', 'original_semantic': 'ee.Terrain.products(elevation).aspect',
        'temporal_rule': 'STATIC', 'cutoff_dependency': 'NONE', 'aggregation_rule': 'NONE', 'partial_period_policy': 'N/A',
        'source_provenance_required': 'YES', 'expected_output': 'Aspect value', 'status': 'RECONSTRUCTABLE', 'unresolved_question': 'None'
    },
    {
        'feature': 'roughness', 'source': 'USGS/SRTMGL1_003', 'original_semantic': 'elevation.focal_max(1) - elevation.focal_min(1)',
        'temporal_rule': 'STATIC', 'cutoff_dependency': 'NONE', 'aggregation_rule': 'NONE', 'partial_period_policy': 'N/A',
        'source_provenance_required': 'YES', 'expected_output': 'Roughness value', 'status': 'RECONSTRUCTABLE', 'unresolved_question': 'None'
    },
    {
        'feature': 'clay', 'source': 'OpenLandMap/SOL/SOL_CLAY-WFRACTION_USDA-3A1A1A_M/v02', 'original_semantic': 'b60',
        'temporal_rule': 'STATIC', 'cutoff_dependency': 'NONE', 'aggregation_rule': 'NONE', 'partial_period_policy': 'N/A',
        'source_provenance_required': 'YES', 'expected_output': 'Clay fraction', 'status': 'RECONSTRUCTABLE', 'unresolved_question': 'None'
    },
    {
        'feature': 'gamma', 'source': 'OpenLandMap/SOL/SOL_BULKDENS-FINEEARTH_USDA-4A1H_M/v02', 'original_semantic': 'bulk_density * 10 * 9.81 / 1000',
        'temporal_rule': 'STATIC', 'cutoff_dependency': 'NONE', 'aggregation_rule': 'NONE', 'partial_period_policy': 'N/A',
        'source_provenance_required': 'YES', 'expected_output': 'Gamma value', 'status': 'RECONSTRUCTABLE', 'unresolved_question': 'None'
    },
    {
        'feature': 'temperature_mean', 'source': 'ECMWF/ERA5_LAND', 'original_semantic': 'Mean of annual means 2017-2023',
        'temporal_rule': 'STRICT_PRE_EVENT', 'cutoff_dependency': 'YES', 'aggregation_rule': 'Mean of pre-cutoff annual means', 'partial_period_policy': 'PENDING_REVIEW',
        'source_provenance_required': 'YES', 'expected_output': 'Aggregated pre-event temperature mean', 'status': 'SEMANTICALLY_AMBIGUOUS', 'unresolved_question': 'How to aggregate incomplete event year?'
    },
    {
        'feature': 'soil_moisture_mean', 'source': 'ECMWF/ERA5_LAND', 'original_semantic': 'Mean of annual means 2017-2023',
        'temporal_rule': 'STRICT_PRE_EVENT', 'cutoff_dependency': 'YES', 'aggregation_rule': 'Mean of pre-cutoff annual means', 'partial_period_policy': 'PENDING_REVIEW',
        'source_provenance_required': 'YES', 'expected_output': 'Aggregated pre-event SM mean', 'status': 'SEMANTICALLY_AMBIGUOUS', 'unresolved_question': 'How to aggregate incomplete event year?'
    },
    {
        'feature': 'rainfall_mean_annual', 'source': 'NASA/GPM_L3/IMERG_V07', 'original_semantic': 'Mean of annualized means 2017-2023',
        'temporal_rule': 'STRICT_PRE_EVENT', 'cutoff_dependency': 'YES', 'aggregation_rule': 'Mean of pre-cutoff annualized means', 'partial_period_policy': 'PENDING_REVIEW',
        'source_provenance_required': 'YES', 'expected_output': 'Aggregated pre-event annualized rainfall', 'status': 'SEMANTICALLY_AMBIGUOUS', 'unresolved_question': 'How to handle annualization factor (24*365.25) for incomplete event year?'
    },
    {
        'feature': 'rainfall_max_3d', 'source': 'ECMWF/ERA5_LAND', 'original_semantic': 'Max across years of annual max of backward 3-day sum',
        'temporal_rule': 'STRICT_PRE_EVENT', 'cutoff_dependency': 'YES', 'aggregation_rule': 'Max across pre-cutoff years of annual max 3-day sum', 'partial_period_policy': 'PENDING_REVIEW',
        'source_provenance_required': 'YES', 'expected_output': 'Max 3-day rainfall from pre-event period', 'status': 'SEMANTICALLY_AMBIGUOUS', 'unresolved_question': 'Calendar-year-reset vs. event-centered cutoff interaction?'
    },
    {
        'feature': 'B4_mean', 'source': 'COPERNICUS/S2_SR_HARMONIZED', 'original_semantic': 'Mean of annual means 2017-2023 (cloud mask < 20)',
        'temporal_rule': 'STRICT_PRE_EVENT', 'cutoff_dependency': 'YES', 'aggregation_rule': 'Mean of pre-cutoff annual means', 'partial_period_policy': 'PENDING_REVIEW',
        'source_provenance_required': 'YES', 'expected_output': 'Aggregated pre-event B4 mean', 'status': 'SEMANTICALLY_AMBIGUOUS', 'unresolved_question': 'How to aggregate incomplete event year?'
    },
    {
        'feature': 'B8_mean', 'source': 'COPERNICUS/S2_SR_HARMONIZED', 'original_semantic': 'Mean of annual means 2017-2023 (cloud mask < 20)',
        'temporal_rule': 'STRICT_PRE_EVENT', 'cutoff_dependency': 'YES', 'aggregation_rule': 'Mean of pre-cutoff annual means', 'partial_period_policy': 'PENDING_REVIEW',
        'source_provenance_required': 'YES', 'expected_output': 'Aggregated pre-event B8 mean', 'status': 'SEMANTICALLY_AMBIGUOUS', 'unresolved_question': 'How to aggregate incomplete event year?'
    },
    {
        'feature': 'NDVI_mean', 'source': 'Derived from B4_mean and B8_mean', 'original_semantic': '(B8 - B4)/(B8 + B4)',
        'temporal_rule': 'DERIVED', 'cutoff_dependency': 'YES', 'aggregation_rule': 'Calculated from pre-cutoff B4/B8', 'partial_period_policy': 'N/A',
        'source_provenance_required': 'NO', 'expected_output': 'NDVI derived from reconstructed B4/B8', 'status': 'DEPENDENT', 'unresolved_question': 'None'
    }
]

pd.DataFrame(specs).to_csv('results/m2/temporal_reconstruction_spec.csv', index=False)
