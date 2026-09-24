import os

dirs = [
    # config
    'config',
    
    # data
    'data/raw/historical',
    'data/raw/remote_sensing',
    'data/raw/weather',
    'data/raw/landslide_inventory',
    'data/raw/iot_physical',
    'data/raw/iot_simulated',
    'data/raw/imagery',
    'data/raw/video',
    'data/interim/m2',
    'data/interim/m3',
    'data/interim/m4',
    'data/interim/m10',
    'data/processed/lsa',
    'data/processed/temporal',
    'data/processed/iot',
    'data/processed/fusion',
    'data/external/sentinel',
    'data/external/era5',
    'data/external/gpm',
    'data/external/dem',
    'data/external/inventory',
    
    # src
    'src/common/io',
    'src/common/validation',
    'src/common/provenance',
    'src/common/spatial',
    'src/common/temporal',
    'src/lsa/preprocessing',
    'src/lsa/features',
    'src/lsa/model',
    'src/lsa/prediction',
    'src/lsa/explainability',
    'src/temporal/audit',
    'src/temporal/windows',
    'src/temporal/features',
    'src/temporal/controls',
    'src/temporal/model',
    'src/temporal/evaluation',
    'src/iot/simulator',
    'src/iot/ingestion',
    'src/iot/preprocessing',
    'src/iot/quality',
    'src/iot/health',
    'src/fusion/spatial_temporal',
    'src/fusion/risk',
    'src/fusion/warning',
    'src/dashboard',
    
    # experiments
    'experiments/lsa/m1',
    'experiments/lsa/m2',
    'experiments/lsa/m3',
    'experiments/lsa/m4',
    'experiments/lsa/m5',
    'experiments/lsa/m6',
    'experiments/lsa/m7',
    'experiments/lsa/m8',
    'experiments/lsa/m9',
    'experiments/temporal/m10',
    'experiments/iot/m11',
    'experiments/iot/m12',
    'experiments/temporal_ews/m13',
    'experiments/temporal_ews/m14',
    'experiments/fusion/m15',
    'experiments/system/m16',
    'experiments/auxiliary/computer_vision',
    
    # models
    'models/lsa/v1',
    'models/temporal/v1',
    'models/fusion',
    
    # results
    'results/lsa/m5',
    'results/lsa/m6',
    'results/lsa/m7',
    'results/lsa/m8',
    'results/lsa/m9',
    'results/lsa/explainability',
    'results/temporal/m10',
    'results/iot/m11',
    'results/iot/m12',
    'results/temporal_ews/m13',
    'results/temporal_ews/m14',
    'results/fusion/m15',
    'results/system/m16',
    
    # reports
    'reports/lsa',
    'reports/temporal',
    'reports/iot',
    'reports/temporal_ews',
    'reports/fusion',
    'reports/system',
    
    # artifacts
    'artifacts/manifests',
    'artifacts/schemas',
    'artifacts/contracts',
    'artifacts/gates',
    'artifacts/hashes',
    
    # notebooks
    'notebooks/exploration',
    'notebooks/lsa',
    'notebooks/temporal',
    'notebooks/iot',
    'notebooks/visualization',
    
    # firmware & dashboard
    'firmware/physical_node',
    'dashboard/backend',
    'dashboard/frontend',
    
    # archive
    'archive/legacy',
    'archive/deprecated'
]

for d in dirs:
    os.makedirs(d, exist_ok=True)

print(f"Created {len(dirs)} target directories successfully.")
