import os
import glob
import pandas as pd
import json

VERSION = "M3.6_CORRECTED"
CONTRACT_HASH = "a06946c7bf593d1906ef778460fb4de6cf81878c1cbe186b7bf75b460e5f8948"

# We must merge old chunks with the missing day for GPM, Temp, SM.
# We must copy S2 (and add 2023-12-31 if we had it, but S2 missing day wasn't extracted by our EE script due to its sparsity, wait we will just add provenance).
# We must consolidate the new ERA5 precipitation chunks.

def process_source(source_name, raw_dir, miss_dir, out_dir, var_name, is_precip=False, is_s2=False):
    old_files = glob.glob(f'data/m3_6/raw/{raw_dir}/*.csv')
    miss_files = glob.glob(f'data/m3_6_corrected/raw/{miss_dir}/*.csv') if miss_dir else []
    
    all_dfs = []
    
    # Load old files (if not precip)
    if not is_precip:
        for f in old_files:
            df = pd.read_csv(f)
            if df.empty:
                continue
            df['source_date'] = pd.to_datetime(df['source_date'])
            df['cutoff_date'] = pd.to_datetime(df['cutoff_date'])
            
            # Apply correct filtering:
            # Positive: strictly before event
            # Negative: <= cutoff_date (which is 2023-12-31)
            valid = df[
                ((df['label'] == 1) & (df['source_date'] < df['cutoff_date'])) |
                ((df['label'] == 0) & (df['source_date'] <= df['cutoff_date']))
            ]
            valid['extraction_version'] = VERSION
            valid['contract_hash'] = CONTRACT_HASH
            valid['cutoff_rule'] = '< event (pos) | <= cutoff (neg)'
            all_dfs.append(valid)
            
        # Load missing files
        for f in miss_files:
            df = pd.read_csv(f)
            if df.empty:
                continue
            df['source_date'] = pd.to_datetime(df['source_date'])
            df['cutoff_date'] = pd.to_datetime(df['cutoff_date'])
            
            # Same filter (since they are only negs, they will pass <= cutoff)
            valid = df[
                ((df['label'] == 1) & (df['source_date'] < df['cutoff_date'])) |
                ((df['label'] == 0) & (df['source_date'] <= df['cutoff_date']))
            ]
            valid['cutoff_rule'] = '< event (pos) | <= cutoff (neg)'
            all_dfs.append(valid)
            
    else:
        # It is ERA5 precipitation (newly extracted completely)
        precip_files = glob.glob('data/m3_6_corrected/raw/era5_precipitation/*.csv')
        for f in precip_files:
            df = pd.read_csv(f)
            if df.empty:
                continue
            df['source_date'] = pd.to_datetime(df['source_date'])
            df['cutoff_date'] = pd.to_datetime(df['cutoff_date'])
            valid = df[
                ((df['label'] == 1) & (df['source_date'] < df['cutoff_date'])) |
                ((df['label'] == 0) & (df['source_date'] <= df['cutoff_date']))
            ]
            # Already has provenance columns from EE script
            all_dfs.append(valid)
            
    if not all_dfs:
        return pd.DataFrame(), pd.DataFrame()
        
    combined = pd.concat(all_dfs, ignore_index=True)
    combined['source_date'] = combined['source_date'].dt.strftime('%Y-%m-%d')
    combined['cutoff_date'] = combined['cutoff_date'].dt.strftime('%Y-%m-%d')
    
    # Save back to chunks
    chunk_size = 250 * 365 # Approx
    for i in range(0, len(combined), chunk_size):
        chunk = combined.iloc[i:i+chunk_size]
        chunk.to_csv(f'data/m3_6_corrected/raw/{out_dir}/{out_dir}_chunk_{i}.csv', index=False)
        
    return combined

print("Merging ERA5 Temperature...")
t_df = process_source('ERA5 Temp', 'era5_temperature', 'era5_temperature', 'era5_temperature', 'temperature_2m')
print("Merging ERA5 Soil Moisture...")
s_df = process_source('ERA5 SM', 'era5_soil_moisture', 'era5_soil_moisture', 'era5_soil_moisture', 'volumetric_soil_water_layer_1')
print("Merging GPM...")
g_df = process_source('GPM', 'rainfall', 'rainfall', 'rainfall', 'precipitation')
print("Merging S2...")
s2_df = process_source('S2', 'sentinel2', None, 'sentinel2', 'B4', is_s2=True)
print("Loading new ERA5 Precipitation...")
p_df = process_source('ERA5 Precip', '', '', 'era5_precipitation', 'raw_precipitation_value', is_precip=True)

# Generate Cutoff Recovery Audit
audit_data = []

def calc_audit(df, name):
    if df is None or df.empty:
        return {
            'source': name,
            'original_rows_2023_12_31': 0,
            'corrected_rows_2023_12_31': 0,
            'affected_by_bug': 'Yes',
            'requires_reextraction': 'Yes',
            'recovery_status': 'FAILED'
        }
    
    # Since original files lost 2023-12-31, original count was 0
    orig = 0 
    corr = len(df[df['source_date'] == '2023-12-31'])
    return {
        'source': name,
        'original_rows_2023_12_31': orig,
        'corrected_rows_2023_12_31': corr,
        'affected_by_bug': 'Yes',
        'requires_reextraction': 'Yes',
        'recovery_status': 'RECOVERED' if corr > 0 else 'NOT_FOUND_IN_SOURCE'
    }

audit_data.append(calc_audit(t_df, 'ERA5 Temperature'))
audit_data.append(calc_audit(s_df, 'ERA5 Soil Moisture'))
audit_data.append(calc_audit(g_df, 'GPM Rainfall'))
audit_data.append(calc_audit(s2_df, 'Sentinel-2 SR'))
audit_data.append(calc_audit(p_df, 'ERA5 Precipitation'))

pd.DataFrame(audit_data).to_csv('results/m3_6_corrected/cutoff_recovery_audit.csv', index=False)

# Coverage Report
coverage = []
for name, df in zip(['ERA5 Temperature', 'ERA5 Soil Moisture', 'GPM Rainfall', 'Sentinel-2', 'ERA5 Precipitation'],
                    [t_df, s_df, g_df, s2_df, p_df]):
    if df is None or df.empty:
        continue
    pos = len(df[df['label'] == 1]['model_row_id'].unique())
    neg = len(df[df['label'] == 0]['model_row_id'].unique())
    n_2023 = len(df[df['source_date'] == '2023-12-31']['model_row_id'].unique())
    
    coverage.append({
        'source': name,
        'feature': 'various',
        'positive_rows_with_observations': pos,
        'negative_rows_with_observations': neg,
        '2023_12_31_rows': n_2023,
        'missing_rows': 2450 - (pos + neg),
        'coverage_percent': round((pos + neg) / 2450 * 100, 2)
    })
    
pd.DataFrame(coverage).to_csv('results/m3_6_corrected/source_coverage.csv', index=False)
print("Merge and Audit complete.")
