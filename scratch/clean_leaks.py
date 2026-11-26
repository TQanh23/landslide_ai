"""M3.6 leak filter (source_date < cutoff_date), kept as a historical record.

Moved from the repo root in cleanup PR 3. It read data/m3_6/raw/..., which no longer exists; do not re-run.
Referenced by experiments/lsa/m3/run_m3_6_manifests_report.py and run_m3_7_preflight_audit.py.
"""
import pandas as pd
import glob

def clean_leaks(files, name):
    print(f"Cleaning {name}...")
    for f in files:
        df = pd.read_csv(f)
        if df.empty:
            continue
            
        if name == 'S2':
            # Fix source_date from source_id because it was dropped in Earth Engine by divide()
            df['source_date'] = pd.to_datetime(df['source_id'].str[:8], format='%Y%m%d').dt.strftime('%Y-%m-%d')
            
        df['source_date'] = pd.to_datetime(df['source_date'])
        df['cutoff_date'] = pd.to_datetime(df['cutoff_date'])
        
        # Filter strictly BEFORE cutoff date
        valid = df[df['source_date'] < df['cutoff_date']]
        
        # Only rewrite if there were leaks (or if it's S2 and we fixed the date)
        if len(valid) < len(df) or name == 'S2':
            # Save dates back as strings
            valid['source_date'] = valid['source_date'].dt.strftime('%Y-%m-%d')
            valid['cutoff_date'] = valid['cutoff_date'].dt.strftime('%Y-%m-%d')
            valid.to_csv(f, index=False)
            
    print(f"{name} cleaned.")

clean_leaks(glob.glob('data/m3_6/raw/sentinel2/*.csv'), 'S2')
clean_leaks(glob.glob('data/m3_6/raw/era5_temperature/*.csv'), 'ERA5 Temp')
clean_leaks(glob.glob('data/m3_6/raw/era5_soil_moisture/*.csv'), 'ERA5 SM')
clean_leaks(glob.glob('data/m3_6/raw/rainfall/*.csv'), 'GPM')
print("All temporal leaks removed and dates fixed.")
