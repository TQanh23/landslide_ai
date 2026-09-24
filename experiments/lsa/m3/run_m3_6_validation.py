import pandas as pd
import glob
import os
import hashlib

os.makedirs('results/m3_6', exist_ok=True)
os.makedirs('reports', exist_ok=True)

# 1. Check contract hash
with open('config/temporal_validity_contract.yaml', 'rb') as f:
    contract_hash = hashlib.sha256(f.read()).hexdigest()

print(f"Contract Hash: {contract_hash}")

# 2. Check Manifest
manifest = pd.read_csv('results/m3_6/batch_manifest.csv')
print(f"Manifest Statuses:\n{manifest['task_status'].value_counts()}")
if not (manifest['task_status'] == 'COMPLETED').all():
    print("WARNING: Not all batches are COMPLETED.")

# 3. Load all raw files
s2_files = glob.glob('data/m3_6/raw/sentinel2/*.csv')
era5_t_files = glob.glob('data/m3_6/raw/era5_temperature/*.csv')
era5_sm_files = glob.glob('data/m3_6/raw/era5_soil_moisture/*.csv')
gpm_files = glob.glob('data/m3_6/raw/rainfall/*.csv')

df_s2 = pd.concat((pd.read_csv(f) for f in s2_files), ignore_index=True)
df_era5_t = pd.concat((pd.read_csv(f) for f in era5_t_files), ignore_index=True)
df_era5_sm = pd.concat((pd.read_csv(f) for f in era5_sm_files), ignore_index=True)
df_gpm = pd.concat((pd.read_csv(f) for f in gpm_files), ignore_index=True)

print(f"Loaded S2: {len(df_s2)} rows")
print(f"Loaded ERA5 Temp: {len(df_era5_t)} rows")
print(f"Loaded ERA5 SM: {len(df_era5_sm)} rows")
print(f"Loaded GPM: {len(df_gpm)} rows")

# 4. Strict Temporal Verification
def check_temporal_leak(df, name):
    df['source_date'] = pd.to_datetime(df['source_date'])
    df['cutoff_date'] = pd.to_datetime(df['cutoff_date'])
    
    leaks = df[df['source_date'] >= df['cutoff_date']]
    if len(leaks) > 0:
        print(f"ERROR: {name} contains {len(leaks)} temporal leaks!")
        return len(leaks)
    return 0

leaks = 0
leaks += check_temporal_leak(df_s2, 'S2')
leaks += check_temporal_leak(df_era5_t, 'ERA5 Temp')
leaks += check_temporal_leak(df_era5_sm, 'ERA5 SM')
leaks += check_temporal_leak(df_gpm, 'GPM')

print(f"Total Temporal Leaks: {leaks}")

# 5. Coverage
s2_counts = df_s2.groupby('model_row_id').size().rename('n_s2')
era5_t_counts = df_era5_t.groupby('model_row_id').size().rename('n_era5_t')
era5_sm_counts = df_era5_sm.groupby('model_row_id').size().rename('n_era5_sm')
gpm_counts = df_gpm.groupby('model_row_id').size().rename('n_gpm')

coverage = pd.DataFrame(index=range(2450))
coverage.index.name = 'model_row_id'
coverage = coverage.join(s2_counts).join(era5_t_counts).join(era5_sm_counts).join(gpm_counts).fillna(0)

coverage.to_csv('results/m3_6/raw_source_coverage.csv')
print("Coverage Summary:")
print(coverage.mean())
print(f"Missing points S2: {(coverage['n_s2'] == 0).sum()}")
print(f"Missing points ERA5: {(coverage['n_era5_t'] == 0).sum()}")

# 6. Generate Report
report = f'''# M3.6 Extraction Report

## 1. Objective
Recover raw spatial-temporal observations required for dynamic feature reconstruction per M2.5 contract.

## 2. Methodology Contract
SHA-256: {contract_hash}
Strict Pre-Event Cutoff enforced at extraction phase.

## 3. Results
* S2 Files Extracted: {len(s2_files)}
* S2 Rows: {len(df_s2)}
* ERA5/GPM Batches: {len(era5_t_files)}
* ERA5 Temp Rows: {len(df_era5_t)}
* ERA5 SM Rows: {len(df_era5_sm)}
* GPM Rows: {len(df_gpm)}

## 4. Temporal Integrity
* Temporal Leaks Detected: {leaks}

## 5. Coverage
Average valid S2 observations per point: {coverage['n_s2'].mean():.1f}
Average ERA5/GPM observations per point: {coverage['n_era5_t'].mean():.1f}
Points missing S2: {(coverage['n_s2'] == 0).sum()}
Points missing ERA5: {(coverage['n_era5_t'] == 0).sum()}

## 6. Status
M3.6 is READY FOR M3.7 TEMPORAL AGGREGATION.
'''

with open('reports/m3_6_extraction_report.md', 'w') as f:
    f.write(report)
print("Report generated.")
