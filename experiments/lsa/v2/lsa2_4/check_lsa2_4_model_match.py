"""lsa2_4: model/data match check for the LSA v2 ExtraTrees models (CLAUDE.md invariant 7).

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_4/check_lsa2_4_model_match.py

For each model in models/lsa/v2/lsa_v2_manifest.json:
- model file and training dataset SHA256 match the manifest;
- n_features_in_ / feature_names_in_ equal the manifest list and the columns of the dataset encoded
  independently here from the manifest's raw feature order and one-hot category list;
- predict_proba on the training rows reproduces the stored prediction hash (float64, n_jobs=1).
Exit code 1 on any failure.
"""
import hashlib
import json
import sys
from pathlib import Path

import joblib
import pandas as pd

MANIFEST = Path('models/lsa/v2/lsa_v2_manifest.json')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def encode(df, raw_features, cat, categories):
    num = [f for f in raw_features if f != cat]
    out = df[num].astype(float).reset_index(drop=True).copy()
    lc = df[cat].astype(int).reset_index(drop=True)
    for c in categories:
        out[f'{cat}_{int(c)}'] = (lc == int(c)).astype(float)
    out[f'{cat}_other'] = (~lc.isin([int(c) for c in categories])).astype(float)
    return out


def main():
    mm = json.loads(MANIFEST.read_text(encoding='utf-8'))
    ok = True
    for event, m in mm['models'].items():
        checks = {}
        checks['model_sha256'] = sha256(m['path']) == m['sha256']
        ds_path = Path('artifacts/datasets') / Path(m['training_dataset']['path']).name
        checks['dataset_sha256'] = sha256(ds_path) == m['training_dataset']['sha256']
        model = joblib.load(m['path'])
        df = pd.read_parquet(ds_path)
        df = df[df['ratio_set'] == '1:1']
        X = encode(df, m['raw_features_ordered'], m['one_hot']['feature'], m['one_hot']['categories'])
        names = list(model.feature_names_in_)
        checks['n_features_in_'] = model.n_features_in_ == m['n_features_in_'] == len(m['feature_names_in_']) == X.shape[1]
        checks['feature_names_in_ == manifest'] = names == m['feature_names_in_']
        checks['feature_names_in_ == encoded dataset columns'] = names == list(X.columns)
        checks['n_pos/n_neg'] = (int(df['label'].sum()), int((df['label'] == 0).sum())) == (m['n_pos'], m['n_neg'])
        model.set_params(n_jobs=1)
        p = model.predict_proba(X)[:, 1].astype('<f8')
        checks['training_prediction_sha256'] = hashlib.sha256(p.tobytes()).hexdigest() == m['training_prediction_sha256']
        for k, v in checks.items():
            print(f'{event} {k}: {"OK" if v else "FAIL"}')
        print(f'{event} n_features_in_={model.n_features_in_} rows={len(X)}')
        ok &= all(checks.values())
    print('MODEL MATCH CHECK: ' + ('PASS' if ok else 'FAIL'))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
