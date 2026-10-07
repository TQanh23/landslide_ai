"""lsa2_8: model/data match check for the Yen Bai map model (CLAUDE.md invariant 7).

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_8/check_lsa2_8_model_match.py

Standalone (pattern of check_lsa2_4_model_match.py). For models/lsa/v2/lsa_v2_yenbai_lsa2_8_manifest.json:
- model file, both lsa2_3 datasets, the Yen Bai polygon and the lsa2_5 positives file match their SHA256;
- TRAIN is rebuilt here from the manifest's rule (lsa2_7 13 km buffer) and has the manifest's n_pos / n_neg;
- n_features_in_ / feature_names_in_ equal the manifest list and the columns of TRAIN encoded independently here
  from the manifest's raw feature order and one-hot category list;
- predict_proba on the TRAIN rows reproduces the stored prediction hash (float64, n_jobs=1).
Exit code 1 on any failure.
"""
import hashlib
import json
import sys
from pathlib import Path

import geopandas as gpd
import joblib
import numpy as np
import pandas as pd
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import shape

MANIFEST = Path('models/lsa/v2/lsa_v2_yenbai_lsa2_8_manifest.json')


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


def rebuild_train(m):
    rule = m['train_rule']
    wgs = shape(json.loads(Path(m['yenbai_polygon']['path']).read_text(encoding='utf-8'))['features'][0]['geometry'])
    yb = gpd.GeoSeries([wgs], crs=4326).to_crs(rule['crs']).iloc[0]
    if not yb.is_valid:
        yb = shapely.make_valid(yb)
    inside = lambda df: shapely.contains_xy(yb, df['x'].to_numpy(), df['y'].to_numpy())
    ds = {e: pd.read_parquet(d['path']) for e, d in m['training_datasets'].items()}
    ds = {e: d[d['ratio_set'] == '1:1'].reset_index(drop=True) for e, d in ds.items()}
    d_all, d_split = ds[rule['event_all_rows']], ds[rule['event_split_by_yenbai']]
    in_split = inside(d_split)
    tt = d_split[in_split]
    cand = pd.concat([d_all, d_split[~in_split]], ignore_index=True)
    mcc = pd.read_parquet(m['mcc_positives']['path'])
    mcc = mcc[mcc['district'] == rule['mcc_district']]
    mcc = mcc[inside(mcc)]
    test_xy = np.vstack([tt[['x', 'y']].to_numpy(), mcc[['x', 'y']].to_numpy()])
    dist = cKDTree(test_xy).query(cand[['x', 'y']].to_numpy())[0]
    return cand[dist >= rule['buffer_m']].reset_index(drop=True)


def main():
    m = json.loads(MANIFEST.read_text(encoding='utf-8'))
    checks = {'model_sha256': sha256(m['path']) == m['sha256']}
    for e, d in m['training_datasets'].items():
        checks[f'dataset_sha256 {e}'] = sha256(d['path']) == d['sha256']
    checks['yenbai_polygon_sha256'] = sha256(m['yenbai_polygon']['path']) == m['yenbai_polygon']['sha256']
    checks['mcc_positives_sha256'] = sha256(m['mcc_positives']['path']) == m['mcc_positives']['sha256']
    model = joblib.load(m['path'])
    train = rebuild_train(m)
    X = encode(train, m['raw_features_ordered'], m['one_hot']['feature'], m['one_hot']['categories'])
    names = list(model.feature_names_in_)
    checks['n_features_in_'] = model.n_features_in_ == m['n_features_in_'] == len(m['feature_names_in_']) == X.shape[1]
    checks['feature_names_in_ == manifest'] = names == m['feature_names_in_']
    checks['feature_names_in_ == encoded TRAIN columns'] = names == list(X.columns)
    checks['n_pos/n_neg'] = (int(train['label'].sum()), int((train['label'] == 0).sum())) == (m['n_pos'], m['n_neg'])
    model.set_params(n_jobs=1)
    p = model.predict_proba(X)[:, 1].astype('<f8')
    checks['training_prediction_sha256'] = hashlib.sha256(p.tobytes()).hexdigest() == m['training_prediction_sha256']
    for k, v in checks.items():
        print(f'{k}: {"OK" if v else "FAIL"}')
    print(f'n_features_in_={model.n_features_in_} rows={len(X)} n_pos={int(train["label"].sum())} '
          f'n_neg={int((train["label"] == 0).sum())}')
    ok = all(checks.values())
    print('MODEL MATCH CHECK: ' + ('PASS' if ok else 'FAIL'))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
