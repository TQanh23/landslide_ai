"""lsa2_4 post-hoc 2: model/data match check for the sensitivity models (CLAUDE.md invariant 7).

Run from the repo root with one or more manifests:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_4/check_lsa2_4_posthoc2_model_match.py \
        models/lsa/v2/sensitivity/<manifest>.json [...]

For each model in each manifest:
- model file and training dataset SHA256 match the manifest;
- n_features_in_ equals the manifest's expected count, and feature_names_in_ equals the manifest list and the
  columns of the dataset encoded independently here (derived columns, numeric order, S2 one-hot);
- n_pos / n_neg of the 1:1 training rows match;
- predict_proba on the training rows reproduces the stored prediction hash (float64, n_jobs=1).
Exit code 1 on any failure.
"""
import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

DERIVED = {'aspect_sin': lambda df: np.sin(np.radians(df['aspect'].astype(float))),
           'aspect_cos': lambda df: np.cos(np.radians(df['aspect'].astype(float)))}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def encode(df, numeric, cat, categories):
    df = df.reset_index(drop=True)
    out = pd.DataFrame({c: (DERIVED[c](df) if c in DERIVED else df[c]).astype(float) for c in numeric})
    lc = df[cat].astype(int)
    for c in categories:
        out[f'{cat}_{int(c)}'] = (lc == int(c)).astype(float)
    out[f'{cat}_other'] = (~lc.isin([int(c) for c in categories])).astype(float)
    return out


def check(manifest_path):
    mm = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
    ok = True
    for name, m in mm['models'].items():
        checks = {}
        checks['model_sha256'] = sha256(m['path']) == m['sha256']
        ds = Path(m['training_dataset']['path'])
        checks['dataset_sha256'] = sha256(ds) == m['training_dataset']['sha256']
        model = joblib.load(m['path'])
        df = pd.read_parquet(ds)
        df = df[df['ratio_set'] == '1:1']
        X = encode(df, m['encoding']['numeric_ordered'], m['one_hot']['feature'], m['one_hot']['categories'])
        names = list(model.feature_names_in_)
        checks['n_features_in_'] = (model.n_features_in_ == m['n_features_in_expected'] == m['n_features_in_']
                                    == len(m['feature_names_in_']) == X.shape[1])
        checks['feature_names_in_ == manifest'] = names == m['feature_names_in_']
        checks['feature_names_in_ == encoded dataset columns'] = names == list(X.columns)
        checks['n_pos/n_neg'] = (int(df['label'].sum()), int((df['label'] == 0).sum())) == (m['n_pos'], m['n_neg'])
        model.set_params(n_jobs=1)
        p = model.predict_proba(X)[:, 1].astype('<f8')
        checks['training_prediction_sha256'] = hashlib.sha256(p.tobytes()).hexdigest() == m['training_prediction_sha256']
        for k, v in checks.items():
            print(f'{name} {k}: {"OK" if v else "FAIL"}')
        print(f'{name} n_features_in_={model.n_features_in_} rows={len(X)}')
        ok &= all(checks.values())
    return ok


def main():
    paths = sys.argv[1:]
    if not paths:
        sys.exit('usage: check_lsa2_4_posthoc2_model_match.py <manifest.json> [...]')
    ok = all([check(p) for p in paths])
    print('MODEL MATCH CHECK: ' + ('PASS' if ok else 'FAIL'))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
