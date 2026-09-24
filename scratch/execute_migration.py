import os
import shutil
import hashlib
import json
import glob

def get_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

migration_records = []

def safe_copy(src, dst):
    if not os.path.exists(src):
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.isfile(src):
        src_hash = get_sha256(src)
        shutil.copy2(src, dst)
        dst_hash = get_sha256(dst)
        status = "PASS" if src_hash == dst_hash else "FAIL"
        migration_records.append({
            "source_path": src.replace('\\', '/'),
            "target_path": dst.replace('\\', '/'),
            "sha256_before": src_hash,
            "sha256_after": dst_hash,
            "status": status
        })
        return status == "PASS"
    elif os.path.isdir(src):
        # copy tree contents
        for root, dirs, files in os.walk(src):
            rel = os.path.relpath(root, src)
            target_dir = os.path.join(dst, rel) if rel != '.' else dst
            os.makedirs(target_dir, exist_ok=True)
            for f in files:
                sp = os.path.join(root, f)
                dp = os.path.join(target_dir, f)
                safe_copy(sp, dp)
        return True

def copy_glob(src_pattern, dst_dir):
    os.makedirs(dst_dir, exist_ok=True)
    for p in glob.glob(src_pattern, recursive=True):
        if os.path.isfile(p):
            fname = os.path.basename(p)
            safe_copy(p, os.path.join(dst_dir, fname))

def main():
    print("Beginning systematic migration...")

    # 1. Models LSA v1.0
    print("Migrating trained_models -> models/lsa/v1/...")
    copy_glob('trained_models/*', 'models/lsa/v1')

    # 2. Processed LSA data
    print("Migrating prepared_data -> data/processed/lsa/...")
    copy_glob('prepared_data/*', 'data/processed/lsa')

    # 3. SHAP outputs
    print("Migrating shap_outputs -> results/lsa/explainability/...")
    copy_glob('shap_outputs/*', 'results/lsa/explainability')

    # 4. Results LSA M5-M9
    print("Migrating results m5-m9 -> results/lsa/...")
    for m in ['m5', 'm6', 'm7', 'm8', 'm9']:
        src = f'results/{m}'
        dst = f'results/lsa/{m}'
        if os.path.exists(src):
            safe_copy(src, dst)

    # 5. Results Temporal M10
    print("Migrating results m10* -> results/temporal/m10/...")
    for item in os.listdir('results'):
        if item.startswith('m10'):
            safe_copy(os.path.join('results', item), os.path.join('results/temporal/m10', item))

    # 6. Results IoT M11
    print("Migrating results m11* -> results/iot/m11/...")
    for item in os.listdir('results'):
        if item.startswith('m11'):
            safe_copy(os.path.join('results', item), os.path.join('results/iot/m11', item))

    # 7. Interim results m2-m4
    for m in ['m2', 'm2_5', 'm3', 'm3_5', 'm3_6', 'm3_6_corrected', 'm3_7', 'm3_7_1', 'm3_7_1_corrective', 'm4_reconstruction_qa']:
        src = f'results/{m}'
        if os.path.exists(src):
            dst = f'data/interim/{m.split("_")[0]}/{m}'
            safe_copy(src, dst)

    # 8. Interim data/m3_6*
    if os.path.exists('data/m3_6'):
        safe_copy('data/m3_6', 'data/interim/m3/m3_6')
    if os.path.exists('data/m3_6_corrected'):
        safe_copy('data/m3_6_corrected', 'data/interim/m3/m3_6_corrected')

    # 9. Reports
    print("Migrating reports...")
    for f in glob.glob('reports/*.md'):
        base = os.path.basename(f)
        if any(base.startswith(k) for k in ['m5', 'm6', 'm7', 'm8', 'm9', 'm2', 'm3', 'm4', 'input']):
            safe_copy(f, os.path.join('reports/lsa', base))
    for d in ['m3_7_1', 'm3_7_1_corrective', 'm4', 'm4_reconstruction_qa']:
        if os.path.exists(f'reports/{d}'):
            safe_copy(f'reports/{d}', f'reports/lsa/{d}')

    # 10. Manifests, Schemas, Contracts, Gates
    print("Migrating artifacts...")
    copy_glob('manifests/*', 'artifacts/manifests')
    if os.path.exists('config/temporal_validity_contract.yaml'):
        safe_copy('config/temporal_validity_contract.yaml', 'artifacts/contracts/temporal_validity_contract.yaml')
    for m in ['m8', 'm9']:
        gate = f'results/{m}/{m}_gate_result.json'
        if os.path.exists(gate):
            safe_copy(gate, f'artifacts/gates/{m}_gate_result.json')

    # 11. Raw data: sapa -> historical
    print("Migrating sapa_data -> data/raw/historical/...")
    copy_glob('sapa_data/*', 'data/raw/historical')

    # 12. Raw data: wsn -> iot_physical
    print("Migrating wsn_data raw files -> data/raw/iot_physical/...")
    for ext in ['*.xlsx', '*.csv', '*.txt']:
        copy_glob(f'wsn_data/{ext}', 'data/raw/iot_physical')

    # 13. Raw data: HN_data weather -> data/raw/weather/
    print("Migrating HN_data weather -> data/raw/weather/...")
    for ext in ['*.csv']:
        copy_glob(f'HN_data/{ext}', 'data/raw/weather')

    # 14. External & Remote Sensing
    print("Migrating satelite_data -> data/external and data/raw/remote_sensing...")
    if os.path.exists('satelite_data/data/sentinel2_geotiff'):
        safe_copy('satelite_data/data/sentinel2_geotiff', 'data/external/sentinel/sentinel2_geotiff')
        safe_copy('satelite_data/data/sentinel2_geotiff', 'data/raw/remote_sensing/sentinel2_geotiff')
    if os.path.exists('satelite_data/data/sentinel2_csv'):
        safe_copy('satelite_data/data/sentinel2_csv', 'data/external/sentinel/sentinel2_csv')
        safe_copy('satelite_data/data/sentinel2_csv', 'data/raw/remote_sensing/sentinel2_csv')
    if os.path.exists('satelite_data/data/era5_land_csv'):
        safe_copy('satelite_data/data/era5_land_csv', 'data/external/era5/era5_land_csv')
    if os.path.exists('satelite_data/data/gpm_imerg_csv'):
        safe_copy('satelite_data/data/gpm_imerg_csv', 'data/external/gpm/gpm_imerg_csv')
    if os.path.exists('satelite_data/data/srtm_terrain_csv'):
        safe_copy('satelite_data/data/srtm_terrain_csv', 'data/external/dem/srtm_terrain_csv')
    if os.path.exists('HN_data/local_dem.tif'):
        safe_copy('HN_data/local_dem.tif', 'data/external/dem/local_dem.tif')
    if os.path.exists('satelite_data/data/landslide_inventory'):
        safe_copy('satelite_data/data/landslide_inventory', 'data/external/inventory/landslide_inventory')
        safe_copy('satelite_data/data/landslide_inventory', 'data/raw/landslide_inventory/landslide_inventory')

    # 15. Computer Vision & Imagery & Video
    print("Migrating image_data and video_data -> data/raw/imagery, data/raw/video...")
    if os.path.exists('image_data/Dataset landslide'):
        safe_copy('image_data/Dataset landslide', 'data/raw/imagery/Dataset landslide')
    if os.path.exists('image_data/Label'):
        safe_copy('image_data/Label', 'data/raw/imagery/Label')
    if os.path.exists('image_data/Masks'):
        safe_copy('image_data/Masks', 'data/raw/imagery/Masks')
    if os.path.exists('video_data'):
        safe_copy('video_data', 'data/raw/video')

    # 16. Notebooks
    print("Migrating notebooks...")
    # LSA notebooks
    for nb in glob.glob('LSA_ensemble/*.ipynb'):
        safe_copy(nb, os.path.join('notebooks/lsa', os.path.basename(nb)))
    # IoT notebooks
    for nb in glob.glob('wsn_data/*.ipynb'):
        safe_copy(nb, os.path.join('notebooks/iot', os.path.basename(nb)))
    # Weather & exploration notebooks
    for nb in glob.glob('HN_data/*.ipynb'):
        safe_copy(nb, os.path.join('notebooks/exploration', os.path.basename(nb)))
    for nb in glob.glob('satelite_data/*.ipynb'):
        safe_copy(nb, os.path.join('notebooks/exploration', os.path.basename(nb)))

    # Auxiliary CV notebooks
    if os.path.exists('image_data/densenet-121.ipynb'):
        safe_copy('image_data/densenet-121.ipynb', 'experiments/auxiliary/computer_vision/densenet-121.ipynb')
    if os.path.exists('image_data/json_to_mask.ipynb'):
        safe_copy('image_data/json_to_mask.ipynb', 'experiments/auxiliary/computer_vision/json_to_mask.ipynb')

    # 17. Experiments (milestone scripts)
    print("Migrating experiment scripts...")
    # M2
    for s in ['generate_m2.py', 'run_m2.py']:
        if os.path.exists(s):
            safe_copy(s, f'experiments/lsa/m2/{s}')
    # M3
    for s in ['run_m3.py', 'generate_m3_5_audit.py', 'create_era5_audit.py', 'debug_s2.py']:
        if os.path.exists(s):
            safe_copy(s, f'experiments/lsa/m3/{s}')
    for s in glob.glob('run_m3_*.py'):
        safe_copy(s, f'experiments/lsa/m3/{os.path.basename(s)}')
    # M5
    if os.path.exists('run_m5_dataset_construction.py'):
        safe_copy('run_m5_dataset_construction.py', 'experiments/lsa/m5/run_m5_dataset_construction.py')
    # M6
    if os.path.exists('run_m6_model_evaluation.py'):
        safe_copy('run_m6_model_evaluation.py', 'experiments/lsa/m6/run_m6_model_evaluation.py')
    # M7
    if os.path.exists('run_m7_performance_audit.py'):
        safe_copy('run_m7_performance_audit.py', 'experiments/lsa/m7/run_m7_performance_audit.py')
    # M8
    if os.path.exists('run_m8_robustness_experiment.py'):
        safe_copy('run_m8_robustness_experiment.py', 'experiments/lsa/m8/run_m8_robustness_experiment.py')
    # M9
    for s in ['run_m9_attribution_experiment.py', 'generate_m9_report_and_manifest.py']:
        if os.path.exists(s):
            safe_copy(s, f'experiments/lsa/m9/{s}')
    # M10
    for s in glob.glob('run_m10_*.py'):
        safe_copy(s, f'experiments/temporal/m10/{os.path.basename(s)}')
    # M11
    for s in glob.glob('run_m11_*.py'):
        safe_copy(s, f'experiments/iot/m11/{os.path.basename(s)}')
    if os.path.exists('run_m11_simulation.py'):
        safe_copy('run_m11_simulation.py', 'experiments/iot/m11/run_m11_simulation.py')

    # 18. Save migration manifest
    with open('artifacts/hashes/migration_manifest.json', 'w', encoding='utf-8') as f:
        json.dump(migration_records, f, indent=2)

    failures = [r for r in migration_records if r['status'] != 'PASS']
    print(f"\nMigration copy phase complete.")
    print(f"Total files copied and verified: {len(migration_records)}")
    print(f"Total verification failures: {len(failures)}")
    if failures:
        print("FAILURES DETECTED:")
        for fail in failures:
            print(fail)
    else:
        print("ALL COPIES PASSED SHA256 VERIFICATION!")

if __name__ == '__main__':
    main()
