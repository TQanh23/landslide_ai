import os
import re
import pandas as pd
import hashlib

def compute_sha256(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

print("--- 1. Checking Forbidden Ranking Words ---")
forbidden_terms = [
    r"\btop feature\b",
    r"\bmost important feature\b",
    r"\bbest feature\b",
    r"\bworst feature\b",
    r"\bwinner\b",
    r"\boptimal feature\b",
    r"\bpreferred feature\b",
    r"\bfinal feature set\b"
]

report_paths = ['results/m9/m9_report.md', 'reports/m9_report.md']
for p in report_paths:
    with open(p, 'r', encoding='utf-8') as f:
        text = f.read()
    for term in forbidden_terms:
        matches = re.findall(term, text, re.IGNORECASE)
        assert len(matches) == 0, f"Found forbidden term '{term}' in {p}: {matches}"
print("No forbidden ranking words found in reports.")

print("\n--- 2. Checking Artifact Manifest SHA256 Integrity ---")
df_man = pd.read_csv('results/m9/m9_artifact_manifest.csv')
assert len(df_man) == 15, f"Expected 15 entries, got {len(df_man)}"
assert 'm9_artifact_manifest.csv' not in df_man['artifact'].values, "Manifest contains itself!"

for _, r in df_man.iterrows():
    actual_sha = compute_sha256(r['path'])
    assert actual_sha == r['sha256'], f"SHA256 mismatch for {r['artifact']}: expected {r['sha256']}, got {actual_sha}"
    actual_size = os.path.getsize(r['path'])
    assert actual_size == r['size_bytes'], f"Size mismatch for {r['artifact']}: expected {r['size_bytes']}, got {actual_size}"

print(f"All 15 artifact SHA256 checksums match byte-exact!")

print("\n--- 3. Checking Reproduction (M9-D vs M8-A) ---")
df_comp = pd.read_csv('results/m9/m9_comparison.csv')
c6 = df_comp[df_comp['comparison_id'] == 'COMP_06'].iloc[0]
print(f"COMP_06 deltas (M9-D - M8-A):")
for col in ['delta_roc_auc_fold', 'delta_pr_auc_fold', 'delta_brier_fold', 'delta_ece_fold', 'delta_recall_fold', 'delta_precision_fold', 'delta_specificity_fold']:
    print(f"  {col}: {c6[col]:+.6f}")

assert abs(c6['delta_roc_auc_fold']) < 0.005, f"Hard gate failed: {c6['delta_roc_auc_fold']}"
print("Hard reproduction gate (|diff| < 0.005) PASSED.")

print("\n--- 4. Checking Paired OOF Prediction Table ---")
df_oof = pd.read_parquet('results/m9/m9_oof_predictions.parquet')
assert len(df_oof) == 95260, f"Expected 95260 OOF rows, got {len(df_oof)}"
print("OOF prediction count: 95,260 records verified.")

print("\n--- 5. Checking Gates ---")
import json
with open('results/m9/m9_gate_result.json') as f:
    gates = json.load(f)
assert gates['overall_status'] == 'PASS'
assert gates['passed_gates'] == 12
assert gates['failed_gates'] == 0
print("All 12 gates PASSED.")

print("\nALL VERIFICATIONS PASSED SUCCESSFULLY!")
