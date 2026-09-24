import json
import hashlib
import os

def get_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def create_lsa_v1_manifest():
    model_dir = 'models/lsa/v1'
    models = [
        'extra_trees.joblib',
        'xgboost.joblib',
        'lightgbm.joblib',
        'random_forest.joblib',
        'logreg.joblib',
        'logreg_scaler.joblib'
    ]
    
    model_hashes = {}
    for m in models:
        path = os.path.join(model_dir, m)
        if os.path.exists(path):
            model_hashes[m] = get_sha256(path)
            
    # Load feature schema from prepared_data
    with open('data/processed/lsa/feature_groups.json', 'r', encoding='utf-8') as f:
        feature_schema = json.load(f)

    # Load frozen config
    with open('models/lsa/v1/frozen_config.json', 'r', encoding='utf-8') as f:
        frozen_config = json.load(f)

    dataset_path = 'results/m5/temporally_valid_dataset.parquet'
    dataset_hash = get_sha256(dataset_path)

    manifest = {
        "model_name": "Landslide Susceptibility Assessment (LSA) Ensemble",
        "model_version": "1.0.0",
        "freeze_milestone": "M9",
        "freeze_date": "2026-09-24",
        "scientific_role": "WHERE is the landscape susceptible? (Spatial susceptibility only, not temporal trigger)",
        "freeze_rationale": "LSA v1.0 is frozen after M9 controlled robustness and dynamic-predictor sensitivity audit.",
        "primary_model": frozen_config.get("primary_model", "ExtraTrees_alone"),
        "primary_threshold": frozen_config.get("primary_threshold", 0.0555),
        "ensemble_configs": frozen_config.get("ensemble_configs", {}),
        "training_dataset": "results/m5/temporally_valid_dataset.parquet (also preserved at results/lsa/m5/temporally_valid_dataset.parquet)",
        "dataset_hash": dataset_hash,
        "model_hashes": model_hashes,
        "feature_schema": feature_schema,
        "evaluation_protocol": "Spatial & Temporal Stratified / LOGO Cross-Validation with Out-of-Fold (OOF) calibration, M8 robustness perturbation stress testing, and M9 feature attribution ablation. Controlled gate passed at M9.",
        "reproducibility": {
            "m5_dataset_hash": dataset_hash,
            "m8_gate": "PASSED (Robustness under dynamic predictor ablation verified)",
            "m9_gate": "PASSED (Feature attribution & dynamic predictor sensitivity audit completed)"
        },
        "status": "FROZEN_RESEARCH_COMPONENT"
    }

    manifest_path = os.path.join(model_dir, 'lsa_v1_manifest.json')
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)

    print(f"Created LSA v1 manifest at {manifest_path}")

if __name__ == '__main__':
    create_lsa_v1_manifest()
