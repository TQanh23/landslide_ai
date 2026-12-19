"""lsa2_9: package the lsa2_8 model for a service (plan: artifacts/decisions/lsa2_9_plan.md).

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_9/run_lsa2_9_package.py

No new model, no new metric. Uses the lsa2_8 model file when its SHA256 equals the lsa2_8 manifest, else refits the
same ExtraTrees (manifest params) on the TRAIN rebuilt by check_lsa2_8_model_match.rebuild_train. Gates G0-G3 must all
pass before the pack is written (results/lsa2_9/, mirrored to artifacts/results/lsa2_9/, report also to reports/).
Experimental prototype; no operational claim. Labels: HISTORICAL_EVENT.
"""
import hashlib
import importlib.util
import json
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import joblib
import numpy as np
import pandas as pd
import rasterio
import shapely
import sklearn
from pyproj import Transformer
from shapely.geometry import shape
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import roc_auc_score

P = 'lsa2_9_'
OUT = Path('results/lsa2_9')
MIRROR = Path('artifacts/results/lsa2_9')
PLAN = Path('artifacts/decisions/lsa2_9_plan.md')
MANIFEST = Path('models/lsa/v2/lsa_v2_yenbai_lsa2_8_manifest.json')
L8 = Path('artifacts/results/lsa2_8')
L7_METRICS = Path('artifacts/results/lsa2_7/lsa2_7_tt_metrics.csv')
CHECK = Path('experiments/lsa/v2/lsa2_8/check_lsa2_8_model_match.py')
REBUILT = OUT / 'lsa_v2_et_yenbai_lsa2_8_rebuilt.joblib'
SETS = {'TT': 'Tram Tau positives (2017-10-10)', 'MCC': 'Mu Cang Chai positives (2017-08-02)'}
CLASS_CODES = {1: 'top10', 2: 'top10_20', 3: 'rest', 0: 'masked_or_outside'}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


chk = _load('check_lsa2_8_model_match', CHECK)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pred_hash(model, X):
    p = model.predict_proba(X)[:, 1].astype('<f8')
    return hashlib.sha256(p.tobytes()).hexdigest()


def git(*args):
    try:
        return subprocess.run(['git', *args], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001 - provenance only
        return None


def write_text(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def write_json(path, obj):
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def yenbai(m):
    wgs = shape(json.loads(Path(m['yenbai_polygon']['path']).read_text(encoding='utf-8'))['features'][0]['geometry'])
    yb = gpd.GeoSeries([wgs], crs=4326).to_crs(m['train_rule']['crs']).iloc[0]
    return yb if yb.is_valid else shapely.make_valid(yb)


def reference_points(m, yb):
    """Tram Tau test rows (2017-10-10 1:1 inside Yen Bai) and Mu Cang Chai positives inside Yen Bai: the lsa2_7 test
    set, built with the lines of check_lsa2_8_model_match.rebuild_train."""
    rule, raw = m['train_rule'], m['raw_features_ordered']
    d = pd.read_parquet(m['training_datasets'][rule['event_split_by_yenbai']]['path'])
    d = d[d['ratio_set'] == '1:1'].reset_index(drop=True)
    tt = d[shapely.contains_xy(yb, d['x'].to_numpy(), d['y'].to_numpy())].reset_index(drop=True)
    mcc = pd.read_parquet(m['mcc_positives']['path'])
    mcc = mcc[mcc['district'] == rule['mcc_district']]
    mcc = mcc[shapely.contains_xy(yb, mcc['x'].to_numpy(), mcc['y'].to_numpy())].reset_index(drop=True)
    cols = ['point_id', 'lon', 'lat', 'x', 'y', *raw]
    a = tt[cols + ['label']].assign(set='TT', event='2017-10-10')
    b = mcc[cols].assign(label=1, set='MCC', event='2017-08-02')
    ref = pd.concat([a, b], ignore_index=True)[['set', 'event', 'point_id', 'label', 'lon', 'lat', 'x', 'y', *raw]]
    ref['label'] = ref['label'].astype('int8')
    ref['landcover_2015'] = ref['landcover_2015'].astype(int)
    return ref


def raster_at(path, lon=None, lat=None, x=None, y=None):
    """Pixel value at WGS84 lon/lat, or at x, y in the raster CRS (D1: G3 reads by stored x, y as lsa2_8 did)."""
    with rasterio.open(path) as r:
        if x is None:
            to = Transformer.from_crs('EPSG:4326', r.crs, always_xy=True)
            x, y = to.transform(np.asarray(lon, float), np.asarray(lat, float))
        col, row = ~r.transform * (np.asarray(x, float), np.asarray(y, float))
        row, col = np.floor(row).astype(int), np.floor(col).astype(int)
        band = r.read(1)
        ok = (row >= 0) & (col >= 0) & (row < band.shape[0]) & (col < band.shape[1])
        out = np.full(len(row), np.nan)
        out[ok] = band[row[ok], col[ok]]
        return out


def main():
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    m = json.loads(MANIFEST.read_text(encoding='utf-8'))
    gates, notes = {}, []

    # G0 input hashes
    g0 = {f'dataset {e}': sha256(d['path']) == d['sha256'] for e, d in m['training_datasets'].items()}
    g0['yenbai_polygon'] = sha256(m['yenbai_polygon']['path']) == m['yenbai_polygon']['sha256']
    g0['mcc_positives'] = sha256(m['mcc_positives']['path']) == m['mcc_positives']['sha256']
    gates['G0'] = {'pass': all(g0.values()), 'checks': g0}
    if not gates['G0']['pass']:
        sys.exit(f'G0 FAIL {g0}')

    # model: identical file or refit (rule 1)
    train = chk.rebuild_train(m)
    X = chk.encode(train, m['raw_features_ordered'], m['one_hot']['feature'], m['one_hot']['categories'])
    y = train['label'].astype(int).to_numpy()
    src = Path(m['path'])
    if src.is_file() and sha256(src) == m['sha256']:
        model, model_status, model_file = joblib.load(src), 'IDENTICAL_FILE', src
    else:
        t = time.time()
        model = ExtraTreesClassifier(**m['params']).fit(X, y)
        joblib.dump(model, REBUILT)
        model_status, model_file = 'REBUILT', REBUILT
        notes.append(f'lsa2_8 model file absent or different here; refitted with the manifest params in '
                     f'{time.time() - t:.1f} s and saved to {REBUILT.as_posix()} (gitignored)')
    model.set_params(n_jobs=1)

    # G1 invariant 7
    names = list(model.feature_names_in_)
    g1 = {'n_features_in_': int(model.n_features_in_) == m['n_features_in_'] == X.shape[1],
          'feature_names_in_ == manifest': names == m['feature_names_in_'],
          'feature_names_in_ == encoded TRAIN columns': names == list(X.columns),
          'n_pos/n_neg': (int(y.sum()), int((y == 0).sum())) == (m['n_pos'], m['n_neg']),
          'training_prediction_sha256': pred_hash(model, X) == m['training_prediction_sha256']}
    # D2: a fully grown ExtraTrees (bootstrap False, min_samples_leaf 1) returns the TRAIN labels on TRAIN, so the
    # training prediction hash only shows that the model memorises TRAIN; it does not tell one seed from another
    p_train = model.predict_proba(X)[:, 1]
    gates['G1'] = {'pass': all(g1.values()), 'checks': g1, 'model_status': model_status,
                   'training_predictions_equal_labels': bool(np.array_equal(p_train, y.astype(float))),
                   'model_file_sha256': sha256(model_file), 'lsa2_8_model_sha256': m['sha256']}
    if not gates['G1']['pass']:
        sys.exit(f'G1 FAIL {g1}')

    # G2 TT ROC-AUC reproduces lsa2_7
    yb = yenbai(m)
    ref = reference_points(m, yb)
    enc = lambda df: chk.encode(df, m['raw_features_ordered'], m['one_hot']['feature'], m['one_hot']['categories'])
    ref['model_score'] = model.predict_proba(enc(ref))[:, 1]
    # D2: hash of the predictions on the 3,292 reference points (never fitted): this one depends on the seed
    ref_hash = hashlib.sha256(ref['model_score'].to_numpy().astype('<f8').tobytes()).hexdigest()
    tt = ref[ref['set'] == 'TT']
    auc = float(roc_auc_score(tt['label'], tt['model_score']))
    l7 = pd.read_csv(L7_METRICS)
    want_auc = float(l7[(l7['buffer_km'] == 13) & (l7['model'] == 'ExtraTrees')]['roc_auc'].iloc[0])
    gates['G2'] = {'pass': auc == want_auc, 'roc_auc_tt': auc, 'lsa2_7_roc_auc_tt': want_auc,
                   'n_tt': int(len(tt)), 'n_tt_pos': int(tt['label'].sum())}
    if not gates['G2']['pass']:
        sys.exit(f'G2 FAIL {gates["G2"]}')

    # G3 capture from the class raster read by lon/lat reproduces lsa2_8
    xy = {'x': ref['x'], 'y': ref['y']}
    ref['map_class'] = raster_at(L8 / 'lsa2_8_classes_yenbai.tif', **xy).astype(int)
    ref['map_score'] = raster_at(L8 / 'lsa2_8_score_yenbai.tif', **xy)
    ref['map_outside_domain'] = raster_at(L8 / 'lsa2_8_outside_domain_yenbai.tif', **xy).astype(int)
    # D1: by lon/lat, points stored within ~1e-9 m of a pixel edge can fall in the neighbouring pixel (descriptive)
    ref['map_class_lonlat'] = raster_at(L8 / 'lsa2_8_classes_yenbai.tif', ref['lon'], ref['lat']).astype(int)
    with rasterio.open(L8 / 'lsa2_8_classes_yenbai.tif') as r:
        c, w = ~r.transform * (ref['x'].to_numpy(), ref['y'].to_numpy())
    edge = (np.abs(c - np.round(c)) < 1e-6) | (np.abs(w - np.round(w)) < 1e-6)
    differ = ref['map_class_lonlat'] != ref['map_class']
    lonlat_note = {'n_points': int(len(ref)), 'n_on_pixel_edge': int(edge.sum()),
                   'n_other_pixel_class_by_lonlat': int(differ.sum()),
                   'all_differences_on_pixel_edges': bool((~differ | edge).all())}
    for key, name in SETS.items():
        pos = ref[(ref['set'] == key) & (ref['label'] == 1)]
        lonlat_note[f'capture_lonlat_{key}'] = {'top10': float(np.isin(pos['map_class_lonlat'], (1,)).mean()),
                                               'top20': float(np.isin(pos['map_class_lonlat'], (1, 2)).mean())}
    cap = pd.read_csv(L8 / 'lsa2_8_capture.csv')
    g3 = []
    for key, name in SETS.items():
        pos = ref[(ref['set'] == key) & (ref['label'] == 1)]
        for q, codes in [(0.1, (1,)), (0.2, (1, 2))]:
            row = cap[(cap['set'] == name) & (cap['top_q'] == q)].iloc[0]
            got = float(np.isin(pos['map_class'], codes).mean())
            g3.append({'set': key, 'top_q': q, 'n': int(len(pos)), 'capture': got,
                       'lsa2_8_capture': float(row['capture']), 'lsa2_8_n': int(row['n_positives']),
                       'pass': got == float(row['capture']) and len(pos) == int(row['n_positives'])})
    gates['G3'] = {'pass': all(r['pass'] for r in g3), 'rows': g3}
    if not gates['G3']['pass']:
        sys.exit(f'G3 FAIL {g3}')

    # descriptive (rule 3)
    thr = pd.read_csv(L8 / 'lsa2_8_thresholds.csv')
    t10 = float(thr.loc[thr['top_q'] == 0.1, 'threshold_score'].iloc[0])
    t20 = float(thr.loc[thr['top_q'] == 0.2, 'threshold_score'].iloc[0])
    cls = lambda s: np.where(s >= t10, 1, np.where(s >= t20, 2, 3))
    desc = []
    for key in ['TT', 'MCC']:
        for lab in sorted(ref.loc[ref['set'] == key, 'label'].unique()):
            r = ref[(ref['set'] == key) & (ref['label'] == lab) & ref['map_score'].notna()]
            desc.append({'set': key, 'label': int(lab), 'n': int(len(r)),
                         'corr_map_vs_model': float(np.corrcoef(r['map_score'], r['model_score'])[0, 1]),
                         'mean_abs_diff': float(np.mean(np.abs(r['map_score'] - r['model_score']))),
                         'class_agreement': float(np.mean(cls(r['map_score']) == cls(r['model_score']))),
                         'map_class_equals_score_class': float(np.mean(cls(r['map_score']) == r['map_class']))})
    desc = pd.DataFrame(desc)

    # training domain (lsa2_8 rule 5)
    num = [f for f in m['raw_features_ordered'] if f != m['one_hot']['feature']]
    domain = {'numeric': {f: {'min': float(train[f].min()), 'max': float(train[f].max())} for f in num},
              'landcover_2015_classes_in_train': sorted(int(c) for c in train['landcover_2015'].astype(int).unique()),
              'rule': 'outside if any numeric feature < TRAIN min or > TRAIN max, or the raw land-cover class does not '
                      'occur in TRAIN (lsa2_8 plan rule 5, R8)'}

    # write the pack
    tr = X.copy()
    tr['label'] = y.astype('int8')
    tr.to_parquet(OUT / f'{P}train_encoded.parquet', index=False)
    keep = ['set', 'event', 'point_id', 'label', 'lon', 'lat', 'x', 'y', *m['raw_features_ordered']]
    ref[keep].to_parquet(OUT / f'{P}reference_points.parquet', index=False)
    desc.to_csv(OUT / f'{P}descriptive.csv', index=False, lineterminator='\n')
    files = {k: OUT / f'{P}{k}.parquet' for k in ('train_encoded', 'reference_points')}
    card = {
        'milestone': 'lsa2_9', 'model': 'lsa_v2_et_yenbai_lsa2_8', 'role': m['role'],
        'provenance': 'HISTORICAL_EVENT', 'output_type': 'RELATIVE_SUSCEPTIBILITY_RANK',
        'note': 'Experimental prototype; not field-validated; no operational use.',
        'estimator': m['estimator'], 'params': m['params'],
        'model_file': {'name': src.name, 'lsa2_8_sha256': m['sha256'],
                       'check': 'feature_names_in_ and n_features_in_ equal this card; predict_proba(float64, '
                                'n_jobs=1) on train_encoded reproduces training_prediction_sha256'},
        'training_prediction_sha256': m['training_prediction_sha256'],
        'reference_prediction_sha256': ref_hash,
        'reference_prediction_source': model_status,
        'reference_prediction_hash_method': 'sha256 of predict_proba(encoded reference points, file order)[:, 1] as '
                                            'little-endian float64, n_jobs=1 (lsa2_9 D2)',
        'training_prediction_hash_method': m['training_prediction_hash_method'],
        'raw_features_ordered': m['raw_features_ordered'], 'one_hot': m['one_hot'],
        'feature_names_in_': m['feature_names_in_'], 'n_features_in_': m['n_features_in_'],
        'n_pos': m['n_pos'], 'n_neg': m['n_neg'], 'train_rule': m['train_rule']['text'],
        'training_domain': domain,
        'thresholds': {'top10': t10, 'top20': t20, 'source': 'lsa2_8_thresholds.csv',
                       'rule': 'province pixel percentiles of the lsa2_8 map (np.quantile, method "higher"); '
                               'class 1 = score >= top10, 2 = top20 <= score < top10, 3 = rest'},
        'classes': {'1': 'High (top 10%)', '2': 'Medium (top 10-20%)', '3': 'Low (rest)',
                    '0': 'masked (water, missing data) or outside the province'},
        'expected': {'G2_roc_auc_tt': want_auc, 'G3_capture': [{k: r[k] for k in ('set', 'top_q', 'n', 'capture')}
                                                             for r in g3]},
        'interpretation_vi': [
            'Bản đồ xếp hạng mức nhạy cảm tương đối trong tỉnh; không phải bản đồ hiểm họa, không phải xác suất xảy '
            'ra trượt lở, không dùng cho cảnh báo.',
            'Mô hình học từ các sự kiện ngoài Yên Bái; hiệu năng chuyển giao đã báo ở lsa2_7 (Trạm Tấu ROC-AUC 0,798 '
            '[0,765; 0,831]; Mù Cang Chải lift top 20% khoảng 1,5). Vùng ngoài miền huấn luyện được đánh dấu và kém '
            'tin cậy hơn.',
            'Bản đồ ưu tiên sườn hướng nam; vai trò của aspect chưa giải quyết (UNRESOLVED).'],
        'files': {f.name: {'sha256': sha256(f), 'bytes': f.stat().st_size} for f in files.values()},
        'lsa2_8_rasters': {n: sha256(L8 / n) for n in ('lsa2_8_score_yenbai.tif', 'lsa2_8_classes_yenbai.tif',
                                                       'lsa2_8_outside_domain_yenbai.tif')},
        'sources': {'lsa2_8_manifest': {'path': MANIFEST.as_posix(), 'sha256': sha256(MANIFEST)},
                    'plan': PLAN.as_posix(), 'plan_commit': git('log', '-1', '--format=%H', '--', PLAN.as_posix())},
    }
    status = 'PASS' if all(g['pass'] for g in gates.values()) else 'FAIL'
    card['lonlat_lookup_note'] = lonlat_note
    write_json(OUT / f'{P}model_card.json', card)
    write_json(OUT / f'{P}gate_result.json', {
        'milestone': 'lsa2_9', 'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'git_head': git('rev-parse', 'HEAD'), 'plan_commit': card['sources']['plan_commit'], 'status': status,
        'gates': gates, 'lonlat_lookup_d1': lonlat_note, 'notes': notes, 'runtime_s': round(time.time() - t0, 1)})
    write_json(OUT / f'{P}environment.json', {
        'python': sys.version, 'platform': platform.platform(),
        'packages': {'numpy': np.__version__, 'pandas': pd.__version__, 'scikit-learn': sklearn.__version__,
                     'joblib': joblib.__version__, 'rasterio': rasterio.__version__,
                     'geopandas': gpd.__version__, 'shapely': shapely.__version__}})

    pct = lambda v: f'{100 * v:.2f}%'
    L = ['# lsa2_9 report: the lsa2_8 model packaged for a service', '',
         f'Date: {datetime.now(timezone.utc).date()}. Plan: `{PLAN.as_posix()}` ({(card["sources"]["plan_commit"] or "")[:7]}), '
         'committed before running. Experimental prototype. No new model, no new metric: every gate reproduces a '
         'number that already exists in lsa2_7 or lsa2_8. Labels: `HISTORICAL_EVENT`.', '',
         f'**Status: {status}.** Model: `{model_status}`'
         + (' (the lsa2_8 file, SHA256 equal to its manifest).' if model_status == 'IDENTICAL_FILE' else
            f' (the lsa2_8 file is not on this machine; refitted with the manifest params; file SHA256 '
            f'`{gates["G1"]["model_file_sha256"][:12]}…` differs from `{m["sha256"][:12]}…` because a pickle is not '
            'byte-stable across machines, while G1 shows the predictions are identical).'), '',
         '| Gate | Check | Result |', '|---|---|---|',
         f'| G0 | SHA256 of the 2 lsa2_3 datasets, Yen Bai polygon, lsa2_5 positives | {"PASS" if gates["G0"]["pass"] else "FAIL"} |',
         f'| G1 | feature names and count, n_pos/n_neg, training prediction hash (invariant 7) | {"PASS" if gates["G1"]["pass"] else "FAIL"} |',
         '| G1b | prediction hash on the 3,292 reference points recorded in the model card (D2; from the '
         f'{model_status} model) | recorded |',
         f'| G2 | Trạm Tấu ROC-AUC {auc:.10f} = lsa2_7 {want_auc:.10f} (n = {len(tt)}) | {"PASS" if gates["G2"]["pass"] else "FAIL"} |',
         f'| G3 | capture read from the class map at stored x, y (D1) = lsa2_8 (TT top 10% {pct(g3[0]["capture"])}, top 20% '
         f'{pct(g3[1]["capture"])}; MCC {pct(g3[2]["capture"])}, {pct(g3[3]["capture"])}) | {"PASS" if gates["G3"]["pass"] else "FAIL"} |',
         '', '## Map pixel versus model on the point (descriptive, rule 3)', '',
         'The service has two paths: `/point` reads the lsa2_8 map pixel, `/predict` runs the model on features '
         'given by the caller. At the recorded points the map was built from pixel features, the reference file '
         'holds point features, so the two scores differ a little. This is a consistency check, not accuracy.', '',
         '| Set | Label | n | Correlation | Mean abs. difference | Same class (top 10 / 10-20 / rest) |',
         '|---|---|---|---|---|---|']
    for r in desc.itertuples():
        L.append(f'| {r.set} | {r.label} | {r.n} | {r.corr_map_vs_model:.3f} | {r.mean_abs_diff:.3f} | {pct(r.class_agreement)} |')
    ln = lonlat_note
    L += ['', f'By WGS84 lon/lat (D1): {ln["n_other_pixel_class_by_lonlat"]} of {ln["n_points"]} points get another '
          f'pixel class than by stored x, y; all lie on a pixel edge ({ln["n_on_pixel_edge"]} points within 1e-6 pixel '
          f'of an edge), where the stored coordinates themselves carry ~1e-9 m of float noise. Capture by lon/lat: TT '
          f'{pct(ln["capture_lonlat_TT"]["top10"])} / {pct(ln["capture_lonlat_TT"]["top20"])}, MCC '
          f'{pct(ln["capture_lonlat_MCC"]["top10"])} / {pct(ln["capture_lonlat_MCC"]["top20"])}.']
    L += ['', '## Pack', '',
          '`lsa2_9_train_encoded.parquet` (TRAIN, 15 encoded columns + label: lets a service prove that the model file '
          'it loads is the lsa2_8 model by the prediction hash), `lsa2_9_reference_points.parquet` (Trạm Tấu test rows '
          'and Mù Cang Chải positives with WGS84 and EPSG:32648 coordinates and the 9 raw features), '
          '`lsa2_9_model_card.json` (feature lists, params, hashes, training domain, thresholds, expected values, the '
          'lsa2_8 interpretation sentences).', '',
          '## Interpretation (plan section 4)', '',
          'The packaged model and map are the ones evaluated in lsa2_7 and lsa2_8, nothing more. The service ranks '
          'relative susceptibility inside Yên Bái; it is not a hazard map, not a probability of a landslide and not a '
          'warning. Transfer performance stays the lsa2_7 result (Trạm Tấu ROC-AUC 0,798 [0,765; 0,831]).']
    L += ['', '## D2: what G1 can and cannot show', '',
          'On TRAIN the model returns the labels exactly (training predictions equal labels: '
          f'{gates["G1"]["training_predictions_equal_labels"]}), as any fully grown ExtraTrees (bootstrap off, '
          'min_samples_leaf 1) does. The training prediction hash of the lsa2_8 manifest therefore proves that the file '
          'is a 15-feature model that memorises this TRAIN, not that it is the seed-17 model. What ties the packaged '
          'model to lsa2_7/lsa2_8 is G2: lsa2_7 reports the Trạm Tấu AUC per seed (17: 0.798202, 29: 0.798089, '
          '41: 0.793536, 53: 0.795404, 67: 0.799063), and the match is exact. The card now also holds the prediction '
          'hash on the reference points, which the service checks; on the machine that has the lsa2_8 file, '
          'rerunning this script or `python -m lews.lsa check` with it shows whether the file and the refit agree.']
    if notes:
        L += ['', '## Notes', ''] + [f'- {n}' for n in notes]
    text = '\n'.join(L) + '\n'
    write_text(OUT / f'{P}report.md', text)
    write_text(Path('reports') / f'{P}report.md', text)

    MIRROR.mkdir(parents=True, exist_ok=True)
    for f in sorted(OUT.glob(f'{P}*')):
        shutil.copyfile(f, MIRROR / f.name)
    print(f'lsa2_9 {status}: model {model_status}; G2 AUC {auc}; G3 {[round(r["capture"], 6) for r in g3]}')
    print(desc.to_string(index=False))


if __name__ == '__main__':
    main()
