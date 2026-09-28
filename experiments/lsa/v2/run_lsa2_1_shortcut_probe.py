"""
LSA v2.1 — SHORTCUT PROBE (ablation framework)

Probes whether the M6 spatial-CV performance (ROC-AUC ~0.9998) relies on a shortcut.
All experiments share one spatial CV protocol (src/lsa/evaluation/spatial_cv.py):
5 km blocks in EPSG:32648, StratifiedGroupKFold(5), seeds [17, 29, 41, 53, 67].

E5a re-runs M6 through the shared protocol. If |dROC-AUC| vs M6 exceeds 0.002 the
script stops before any other experiment, because every experiment is compared
against the M6 baseline.

Read-only on frozen artifacts: results/m5/, results/m6/, models/lsa/v1/ are never written.
Run from the repo root:
    .venv/Scripts/python.exe experiments/lsa/v2/run_lsa2_1_shortcut_probe.py
"""

import os
import sys
import json
import hashlib
import platform
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import sklearn
import scipy
import pyproj

sys.path.insert(0, os.path.abspath('.'))
from src.lsa.evaluation.spatial_cv import (  # noqa: E402
    SPATIAL_CV_SEEDS, N_SPLITS, BLOCK_SIZE_M, UTM_CRS, LOCKED_ET_PARAMS,
    assign_spatial_blocks, run_spatial_cv, summarize_folds,
)

# -----------------------------------------------------------------------------
# Configuration & Invariant Constants
# -----------------------------------------------------------------------------
FROZEN_M5_DATASET_PATH = 'results/m5/temporally_valid_dataset.parquet'
EXPECTED_M5_SHA256 = '9051c8dff78f8ee182b3572c4b7032a2f11ed6dc314ceeaea94d4234e9cfd711'

M6_SUMMARY_PATH = 'results/m6/m6_overall_summary.json'
M6_CV_MANIFEST_PATH = 'results/m6/m6_cv_manifest.csv'
M6_FOLD_RESULTS_PATH = 'results/m6/m6_fold_results.csv'

OUT_DIR = 'results/lsa2_1'
ABLATION_TABLE_PATH = os.path.join(OUT_DIR, 'lsa2_1_ablation.csv')
BASELINE_TOLERANCE = 0.002  # max |dROC-AUC| between E5a and M6
EXPECTED_N_RUNS = len(SPATIAL_CV_SEEDS) * N_SPLITS  # 25

TARGET_COL = 'label'
DYNAMIC_PREDICTORS = [
    'temperature_mean', 'soil_moisture_mean', 'rainfall_mean_annual', 'rainfall_max_3d',
    'B4_mean', 'B8_mean', 'NDVI_mean',
]
STATIC_PREDICTORS = ['elevation', 'slope', 'aspect', 'roughness', 'clay', 'sand', 'gamma']
M6_FEATURES = DYNAMIC_PREDICTORS + STATIC_PREDICTORS  # 14

DATA_PROVENANCE = 'HISTORICAL_EVENT+HISTORICAL_REMOTE_SENSING'

ABLATION_COLUMNS = [
    'experiment_id', 'description', 'n_features', 'features',
    'roc_auc_mean', 'roc_auc_std', 'pr_auc_mean', 'pr_auc_std', 'n_runs',
    'delta_roc_auc_vs_m6', 'delta_pr_auc_vs_m6', 'provenance', 'timestamp_utc',
]

# Experiment registry. E5a must stay first: it is the baseline gate.
# Add later experiments as dicts with keys: id, description, features,
# and optionally model_factory (seed -> classifier) and groups (array of block ids).
EXPERIMENTS = [
    {
        'id': 'E5a',
        'description': 'M6 reproduction: locked ExtraTrees, 14 M6 predictors, 5 km spatial CV',
        'features': M6_FEATURES,
    },
]


def compute_sha256(filepath):
    with open(filepath, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def write_json(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2, default=str)


def load_and_verify_dataset():
    """Gate LSA2.1-01: frozen M5 input integrity + M6 dataset invariants."""
    print("\n[Gate LSA2.1-01] Verifying frozen M5 dataset...")
    actual_sha = compute_sha256(FROZEN_M5_DATASET_PATH)
    if actual_sha != EXPECTED_M5_SHA256:
        print(f"STOP: M5 SHA256 mismatch ({actual_sha})")
        sys.exit(1)

    df = pd.read_parquet(FROZEN_M5_DATASET_PATH)
    dyn_nan = df[DYNAMIC_PREDICTORS].isna().sum(axis=1).values
    checks = {
        'sha256_match': True,
        'n_rows': (len(df), 2450),
        'n_cols': (len(df.columns), 22),
        'n_pos': (int((df[TARGET_COL] == 1).sum()), 1252),
        'n_neg': (int((df[TARGET_COL] == 0).sum()), 1198),
        'n_dynamic_all_nan': (int((dyn_nan == 7).sum()), 718),
        'n_dynamic_partial_nan': (int(((dyn_nan > 0) & (dyn_nan < 7)).sum()), 0),
    }
    for name, val in checks.items():
        if isinstance(val, tuple):
            assert val[0] == val[1], f"{name}: {val[0]} != {val[1]}"
    assert (df['model_row_id'].values == np.arange(2450)).all(), "model_row_id contract violated"
    for p in M6_FEATURES:
        assert p in df.columns, f"Predictor {p} missing"

    df['spatial_block_id'] = assign_spatial_blocks(df)
    n_blocks = df['spatial_block_id'].nunique()
    assert n_blocks == 296, f"Expected 296 spatial blocks, got {n_blocks}"
    checks['n_spatial_blocks'] = (n_blocks, 296)
    print(f"  PASS: SHA256, 2450 rows, 1252/1198, 718 all-NaN dynamic rows, {n_blocks} blocks.")
    return df, checks


def compare_fold_manifest(oof_df):
    """Compare E5a validation membership against the M6 CV manifest."""
    m6 = pd.read_csv(M6_CV_MANIFEST_PATH)
    m6_val = m6[m6['split'] == 'validation']
    m6_keys = set(zip(m6_val['seed'], m6_val['fold'], m6_val['model_row_id']))
    e5a_keys = set(zip(oof_df['seed'], oof_df['fold'], oof_df['model_row_id']))
    only_m6 = m6_keys - e5a_keys
    only_e5a = e5a_keys - m6_keys
    return {
        'm6_validation_assignments': len(m6_keys),
        'e5a_validation_assignments': len(e5a_keys),
        'only_in_m6': len(only_m6),
        'only_in_e5a': len(only_e5a),
        'identical': len(only_m6) == 0 and len(only_e5a) == 0 and len(m6_keys) > 0,
    }


def upsert_ablation_rows(rows):
    new = pd.DataFrame(rows, columns=ABLATION_COLUMNS)
    if os.path.exists(ABLATION_TABLE_PATH):
        old = pd.read_csv(ABLATION_TABLE_PATH)
        old = old[~old['experiment_id'].isin(new['experiment_id'])]
        new = pd.concat([old, new], ignore_index=True)
    new.to_csv(ABLATION_TABLE_PATH, index=False)
    return new


def main():
    print("=" * 80)
    print("LSA v2.1 - SHORTCUT PROBE (shared spatial CV, 5 seeds x 5 folds)")
    print("=" * 80)
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs('reports', exist_ok=True)
    run_ts = datetime.now(timezone.utc).isoformat()

    env = {
        'python_version': platform.python_version(),
        'python_executable': sys.executable,
        'platform': platform.platform(),
        'scikit_learn_version': sklearn.__version__,
        'numpy_version': np.__version__,
        'pandas_version': pd.__version__,
        'scipy_version': scipy.__version__,
        'pyproj_version': pyproj.__version__,
        'timestamp': run_ts,
    }
    write_json(os.path.join(OUT_DIR, 'lsa2_1_environment.json'), env)

    df, input_checks = load_and_verify_dataset()

    with open(M6_SUMMARY_PATH, encoding='utf-8') as f:
        m6_summary = json.load(f)
    m6_roc = m6_summary['metrics']['roc_auc']['mean']
    m6_pr = m6_summary['metrics']['pr_auc']['mean']
    print(f"\n[Reference] M6 ROC-AUC {m6_roc:.6f}, PR-AUC {m6_pr:.6f}")

    write_json(os.path.join(OUT_DIR, 'lsa2_1_experiment_config.json'), {
        'input_dataset': FROZEN_M5_DATASET_PATH,
        'input_sha256': EXPECTED_M5_SHA256,
        'spatial_cv': {
            'crs': UTM_CRS, 'block_size_m': BLOCK_SIZE_M,
            'splitter': 'StratifiedGroupKFold(shuffle=True)',
            'n_splits': N_SPLITS, 'seeds': SPATIAL_CV_SEEDS,
        },
        'default_model': {'estimator': 'ExtraTreesClassifier', **LOCKED_ET_PARAMS},
        'baseline_reference': {'source': M6_SUMMARY_PATH, 'roc_auc_mean': m6_roc, 'pr_auc_mean': m6_pr},
        'baseline_tolerance_roc_auc': BASELINE_TOLERANCE,
        'experiments': [{k: v for k, v in e.items() if k in ('id', 'description', 'features')}
                        for e in EXPERIMENTS],
    })

    all_folds, all_oof, ablation_rows, summaries = [], [], [], {}
    gate = {
        'milestone': 'LSA2.1',
        'timestamp_utc': run_ts,
        'input_checks': {k: (list(v) if isinstance(v, tuple) else v) for k, v in input_checks.items()},
    }

    for exp in EXPERIMENTS:
        exp_id = exp['id']
        print(f"\n[{exp_id}] {exp['description']}")
        fold_df, oof_df = run_spatial_cv(
            df, exp['features'], target=TARGET_COL,
            model_factory=exp.get('model_factory'),
            groups=exp.get('groups', df['spatial_block_id'].values),
        )
        summ = summarize_folds(fold_df)
        assert summ['n_runs'] == EXPECTED_N_RUNS, f"{exp_id}: {summ['n_runs']} runs != {EXPECTED_N_RUNS}"
        summaries[exp_id] = summ
        d_roc = summ['roc_auc']['mean'] - m6_roc
        d_pr = summ['pr_auc']['mean'] - m6_pr
        print(f"  ROC-AUC {summ['roc_auc']['mean']:.6f} +/- {summ['roc_auc']['std']:.6f} (d vs M6 {d_roc:+.6f})")
        print(f"  PR-AUC  {summ['pr_auc']['mean']:.6f} +/- {summ['pr_auc']['std']:.6f} (d vs M6 {d_pr:+.6f})")

        all_folds.append(fold_df.assign(experiment_id=exp_id))
        all_oof.append(oof_df.assign(experiment_id=exp_id))
        ablation_rows.append({
            'experiment_id': exp_id,
            'description': exp['description'],
            'n_features': len(exp['features']),
            'features': ';'.join(exp['features']),
            'roc_auc_mean': summ['roc_auc']['mean'],
            'roc_auc_std': summ['roc_auc']['std'],
            'pr_auc_mean': summ['pr_auc']['mean'],
            'pr_auc_std': summ['pr_auc']['std'],
            'n_runs': summ['n_runs'],
            'delta_roc_auc_vs_m6': d_roc,
            'delta_pr_auc_vs_m6': d_pr,
            'provenance': DATA_PROVENANCE,
            'timestamp_utc': run_ts,
        })

        if exp_id == 'E5a':
            manifest_cmp = compare_fold_manifest(oof_df)
            print(f"  Fold manifest vs M6: identical={manifest_cmp['identical']} "
                  f"(only_m6={manifest_cmp['only_in_m6']}, only_e5a={manifest_cmp['only_in_e5a']})")
            baseline_pass = abs(d_roc) <= BASELINE_TOLERANCE
            gate['baseline_reproduction'] = {
                'm6_roc_auc_mean': m6_roc, 'e5a_roc_auc_mean': summ['roc_auc']['mean'],
                'abs_delta_roc_auc': abs(d_roc), 'tolerance': BASELINE_TOLERANCE,
                'm6_pr_auc_mean': m6_pr, 'e5a_pr_auc_mean': summ['pr_auc']['mean'],
                'abs_delta_pr_auc': abs(d_pr),
                'fold_manifest': manifest_cmp,
                'status': 'PASS' if baseline_pass else 'FAIL',
            }
            if not baseline_pass:
                m6_folds = pd.read_csv(M6_FOLD_RESULTS_PATH)[['seed', 'fold', 'roc_auc', 'pr_auc']]
                diag = fold_df[['seed', 'fold', 'roc_auc', 'pr_auc']].merge(
                    m6_folds, on=['seed', 'fold'], suffixes=('_e5a', '_m6'))
                diag['delta_roc_auc'] = diag['roc_auc_e5a'] - diag['roc_auc_m6']
                diag.to_csv(os.path.join(OUT_DIR, 'lsa2_1_e5a_baseline_diagnostics.csv'), index=False)
                gate['overall_status'] = 'FAIL_BASELINE_MISMATCH'
                write_json(os.path.join(OUT_DIR, 'lsa2_1_gate_result.json'), gate)
                print(f"\nSTOP CONDITION: |dROC-AUC| = {abs(d_roc):.6f} > {BASELINE_TOLERANCE}. "
                      "See results/lsa2_1/lsa2_1_e5a_baseline_diagnostics.csv. No further experiments run.")
                sys.exit(1)
            print(f"  PASS: |dROC-AUC| = {abs(d_roc):.6f} <= {BASELINE_TOLERANCE}")

    # -------------------------------------------------------------------------
    # Outputs
    # -------------------------------------------------------------------------
    fold_results = pd.concat(all_folds, ignore_index=True)
    fold_results.to_csv(os.path.join(OUT_DIR, 'lsa2_1_fold_results.csv'), index=False)
    oof = pd.concat(all_oof, ignore_index=True)
    oof['provenance'] = DATA_PROVENANCE
    oof.to_parquet(os.path.join(OUT_DIR, 'lsa2_1_oof_predictions.parquet'), index=False)
    ablation = upsert_ablation_rows(ablation_rows)
    print(f"\n[Outputs] {ABLATION_TABLE_PATH}: {len(ablation)} experiment row(s)")

    gate['experiments_run'] = [e['id'] for e in EXPERIMENTS]
    gate['overall_status'] = 'PASS'
    write_json(os.path.join(OUT_DIR, 'lsa2_1_gate_result.json'), gate)

    base = gate['baseline_reproduction']
    table_md = "| Experiment | n_features | ROC-AUC (mean ± sd) | PR-AUC (mean ± sd) | ΔROC vs M6 | ΔPR vs M6 | runs |\n"
    table_md += "|---|---|---|---|---|---|---|\n"
    for _, r in ablation.iterrows():
        table_md += (f"| `{r['experiment_id']}` | {r['n_features']} | "
                     f"{r['roc_auc_mean']:.4f} ± {r['roc_auc_std']:.4f} | "
                     f"{r['pr_auc_mean']:.4f} ± {r['pr_auc_std']:.4f} | "
                     f"{r['delta_roc_auc_vs_m6']:+.4f} | {r['delta_pr_auc_vs_m6']:+.4f} | {r['n_runs']} |\n")

    report = f"""# LSA v2.1 — Shortcut Probe

> **Scope disclaimer**: experimental research prototype. These results are retrospective
> cross-validation on historical data and are not evidence of operational or life-safety performance.

## 1. Purpose
Probe whether the M6 spatial-CV performance of LSA v1.0 relies on a shortcut. LSA v1.0 is
frozen: this milestone only reads `{FROZEN_M5_DATASET_PATH}` and M6 results; no model is
retrained into `models/lsa/v1/`.

## 2. Shared evaluation protocol
Implemented once in `src/lsa/evaluation/spatial_cv.py` (logic copied from M6, not imported):
- Spatial blocks: {BLOCK_SIZE_M // 1000} km grid in `{UTM_CRS}` → {input_checks['n_spatial_blocks'][0]} blocks
- `StratifiedGroupKFold(n_splits={N_SPLITS}, shuffle=True)`, seeds `{SPATIAL_CV_SEEDS}` → {EXPECTED_N_RUNS} runs
- Default model: locked ExtraTrees (`n_estimators=100, max_features='sqrt', bootstrap=False`)
- Summary: mean and sample std (ddof=1) over the {EXPECTED_N_RUNS} fold-seed runs

## 3. Baseline gate (E5a vs M6)
| | M6 | E5a | abs Δ |
|---|---|---|---|
| ROC-AUC | {base['m6_roc_auc_mean']:.6f} | {base['e5a_roc_auc_mean']:.6f} | {base['abs_delta_roc_auc']:.6f} |
| PR-AUC | {base['m6_pr_auc_mean']:.6f} | {base['e5a_pr_auc_mean']:.6f} | {base['abs_delta_pr_auc']:.6f} |

- Tolerance: |ΔROC-AUC| ≤ {BASELINE_TOLERANCE} → **{base['status']}**
- Fold membership identical to `{M6_CV_MANIFEST_PATH}`: **{base['fold_manifest']['identical']}**

## 4. Ablation table (`{ABLATION_TABLE_PATH}`)
{table_md}
## 5. Artifacts
- `results/lsa2_1/lsa2_1_ablation.csv`, `lsa2_1_fold_results.csv`, `lsa2_1_oof_predictions.parquet`
- `results/lsa2_1/lsa2_1_gate_result.json`, `lsa2_1_experiment_config.json`, `lsa2_1_environment.json`
- Data provenance: `{DATA_PROVENANCE}`
"""
    for path in (os.path.join(OUT_DIR, 'lsa2_1_report.md'), 'reports/lsa2_1_report.md'):
        with open(path, 'w', encoding='utf-8') as f:
            f.write(report)
    print("  Report: results/lsa2_1/lsa2_1_report.md, reports/lsa2_1_report.md")
    print("\nLSA2_1_STATUS = PASS")


if __name__ == '__main__':
    main()
