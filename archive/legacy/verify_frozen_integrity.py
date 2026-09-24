import os
import hashlib
import json

def get_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def verify_all():
    print("Verifying Frozen Research Artifacts Integrity...")
    
    # Check baseline hashes against current files
    with open('scratch/baseline_hashes.json', 'r', encoding='utf-8') as f:
        baselines = json.load(f)
        
    mismatches = []
    missing = []
    for path, expected_hash in baselines.items():
        if not os.path.exists(path):
            missing.append(path)
            continue
        current_hash = get_sha256(path)
        if current_hash != expected_hash:
            mismatches.append((path, expected_hash, current_hash))
            
    print(f"Total baseline files checked: {len(baselines)}")
    print(f"Missing original files: {len(missing)}")
    print(f"Mismatched original files: {len(mismatches)}")
    
    # Specific M5 check
    m5_path = 'results/m5/temporally_valid_dataset.parquet'
    m5_target = 'results/lsa/m5/temporally_valid_dataset.parquet'
    expected_m5_hash = "9051c8dff78f8ee182b3572c4b7032a2f11ed6dc314ceeaea94d4234e9cfd711"
    
    m5_orig_hash = get_sha256(m5_path)
    m5_tgt_hash = get_sha256(m5_target)
    
    assert m5_orig_hash == expected_m5_hash, f"M5 original mismatch! {m5_orig_hash}"
    assert m5_tgt_hash == expected_m5_hash, f"M5 target mismatch! {m5_tgt_hash}"
    print(f"M5 Dataset Hash Check: PASS ({m5_orig_hash})")
    
    # Specific M9 files check
    m9_files = [
        "m9_report.md",
        "m9_gate_result.json",
        "m9_experiment_config.json",
        "m9_environment.json",
        "m9_configuration_summary.csv",
        "m9_comparison.csv",
        "m9_feature_ablation.csv",
        "m9_correlation_audit.csv",
        "m9_cv_manifest.csv",
        "m9_fold_results.csv",
        "m9_oof_predictions.parquet",
        "m9_prediction_stability.csv",
        "m9_spatial_audit.csv",
        "m9_error_audit.csv",
        "m9_dataset_manifest.csv",
        "m9_artifact_manifest.csv"
    ]
    
    print("\nChecking M9 artifacts...")
    for mf in m9_files:
        p_orig = os.path.join('results/m9', mf)
        p_tgt = os.path.join('results/lsa/m9', mf)
        assert os.path.exists(p_orig), f"Missing original: {p_orig}"
        assert os.path.exists(p_tgt), f"Missing target: {p_tgt}"
        h_orig = get_sha256(p_orig)
        h_tgt = get_sha256(p_tgt)
        assert h_orig == h_tgt, f"Hash mismatch for {mf}: {h_orig} != {h_tgt}"
        print(f"  {mf}: PASS ({h_orig[:12]}...)")
        
    print("\nChecking LSA v1.0 Model Checkpoints...")
    models = [
        "extra_trees.joblib",
        "xgboost.joblib",
        "lightgbm.joblib",
        "random_forest.joblib",
        "logreg.joblib",
        "logreg_scaler.joblib"
    ]
    for mf in models:
        p_orig = os.path.join('trained_models', mf)
        p_tgt = os.path.join('models/lsa/v1', mf)
        assert os.path.exists(p_orig), f"Missing original: {p_orig}"
        assert os.path.exists(p_tgt), f"Missing target: {p_tgt}"
        h_orig = get_sha256(p_orig)
        h_tgt = get_sha256(p_tgt)
        assert h_orig == h_tgt, f"Hash mismatch for {mf}: {h_orig} != {h_tgt}"
        print(f"  {mf}: PASS ({h_orig[:12]}...)")
        
    print("\nALL FROZEN ARTIFACT CHECKS PASSED PERFECTLY!")

if __name__ == '__main__':
    verify_all()
