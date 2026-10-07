"""lsa2_7: models trained on the Northwest outside Yen Bai, evaluated on Yen Bai (6 models).

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_7/run_lsa2_7_yenbai_transfer.py

Plan (committed and pushed before running): artifacts/decisions/lsa2_7_plan.md. No tuning, no new features,
no model artifact saved. Experimental prototype; no operational claim. Labels: HISTORICAL_EVENT.
Deviations: artifacts/decisions/lsa2_7_deviations.md (D1: overlap check by (event, point_id)).

Reused unchanged (imported): lsa2_4 part 1 (datasets, make_pipeline, writers), lsa2_4 part 2 (raster windows,
FeatureSource, raster_check, map_grid, thresholds), posthoc2_common (block_draws, ci, plan_commit).
Copied with source noted: the TT block bootstrap (ev.out_of_event) and the chunked map scoring / capture
(run_lsa2_5_explore_20170802.py: score_map, capture_set, n_eff).
"""
import os

TMP_DIR = r'D:\claude_tmp\lsa2_7'


def _set_tmp():
    import tempfile
    os.makedirs(TMP_DIR, exist_ok=True)
    for k in ('TMP', 'TEMP', 'JOBLIB_TEMP_FOLDER'):
        os.environ[k] = TMP_DIR
    tempfile.tempdir = TMP_DIR


_set_tmp()

import importlib.util  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import warnings  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
LSA24 = HERE.parent / 'lsa2_4'


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pc = _load('pc', LSA24 / 'posthoc2_common.py')  # block bootstrap, ci, plan_commit
p2 = _load('p2', LSA24 / 'run_lsa2_4_part2.py')   # part 2 raster/map code (+ ev, fx)
_set_tmp()  # posthoc2_common sets its own temp dirs; restore lsa2_7's
ev, fx = p2.ev, p2.fx

import ee  # noqa: E402
import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import shapely  # noqa: E402
import xgboost  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402
from shapely.geometry import shape  # noqa: E402
from sklearn.exceptions import ConvergenceWarning  # noqa: E402
from sklearn.metrics import average_precision_score, roc_auc_score  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.svm import SVC  # noqa: E402
from xgboost import XGBClassifier  # noqa: E402

P = 'lsa2_7_'
OUT = Path('results/lsa2_7')
MIRROR = Path('artifacts/results/lsa2_7')
PLAN = Path('artifacts/decisions/lsa2_7_plan.md')
YB_PATH = Path('artifacts/decisions/lsa2_7_yenbai_gaul2015.geojson')
YB_SHA_PATH = Path(str(YB_PATH) + '.sha256')
GAUL = 'FAO/GAUL/2015/level1'
E18, E17, E_MCC = ev.SELECTED, ev.REPLICATION, '2017-08-02'
MCC_FILE = Path('artifacts/results/lsa2_5/lsa2_5_explore_20170802_positives_features.parquet')
MCC_AREA = Path('artifacts/results/lsa2_5/lsa2_5_explore_20170802_study_area.geojson')
MCC_RESULT = Path('artifacts/results/lsa2_5/lsa2_5_explore_20170802_result.json')
MCC_DATA = Path('data/lsa2_5')
MCC_DISTRICT = 'Mu Chang Chai'
S2_CATEGORIES = [40, 111, 112, 116, 122, 126]
BUFFERS_KM = [13, 0]  # primary, sensitivity
MODELS = ['ExtraTrees', 'RandomForest', 'LogisticRegression', 'XGBoost', 'SVM', 'FrequencyRatio']
DETERMINISTIC = {'LogisticRegression', 'FrequencyRatio'}
REF = 'ExtraTrees'
SEED = 17
SEEDS = ev.SPATIAL_CV_SEEDS
QS = [0.10, 0.20]
CHUNK = 250_000
N_EFF_THRESHOLD = 10  # lsa2_2
pc.PLAN_PATH = PLAN


# ---------------------------------------------------------------- Yen Bai polygon (rule 1)

def _polygons_only(geom):
    g = shape({k: v for k, v in geom.items() if k in ('type', 'coordinates', 'geometries')})
    if g.geom_type == 'GeometryCollection':
        g = shapely.unary_union([p for p in g.geoms if p.geom_type in ('Polygon', 'MultiPolygon')])
    return g


def yenbai_polygon():
    if not YB_PATH.exists():
        ee.Initialize(project=fx.EE_PROJECT)
        fc = (ee.FeatureCollection(GAUL).filter(ee.Filter.eq('ADM0_NAME', 'Viet Nam'))
              .filter(ee.Filter.eq('ADM1_NAME', 'Yen Bai')))
        assert fc.size().getInfo() == 1, 'expected exactly one GAUL 2015 level-1 feature for Yen Bai'
        f = fc.first().getInfo()
        g = _polygons_only(f['geometry'])
        gj = {'type': 'FeatureCollection', 'features': [{
            'type': 'Feature',
            'properties': {'source': GAUL, 'crs': 'EPSG:4326',
                           **{k: f['properties'].get(k) for k in ('ADM0_NAME', 'ADM1_NAME', 'ADM0_CODE', 'ADM1_CODE')}},
            'geometry': shapely.geometry.mapping(g)}]}
        ev.write_text(YB_PATH, json.dumps(gj) + '\n')
        ev.write_text(YB_SHA_PATH, f'{ev.sha256(YB_PATH)}  {YB_PATH.name}\n')
    digest = ev.sha256(YB_PATH)
    if digest != YB_SHA_PATH.read_text(encoding='utf-8').split()[0]:
        raise SystemExit(f'STOP: SHA256 mismatch for {YB_PATH}')
    feat = json.loads(YB_PATH.read_text(encoding='utf-8'))['features'][0]
    wgs = shape(feat['geometry'])
    utm = gpd.GeoSeries([wgs], crs=4326).to_crs(p2.UTM).iloc[0]
    n_fixed = 0
    if not utm.is_valid:
        utm, n_fixed = shapely.make_valid(utm), 1
    shapely.prepare(utm)
    return utm, {'path': YB_PATH.as_posix(), 'sha256': digest, 'properties': feat['properties'],
                 'area_km2': float(utm.area / 1e6), 'made_valid': bool(n_fixed)}


# ---------------------------------------------------------------- models (rule 6)

class FrequencyRatio:
    """Frequency Ratio baseline (plan R5): 10 TRAIN-quantile bins per numeric feature, land cover by S2 category."""

    def __init__(self, features, categories, n_bins=10):
        self.features, self.categories, self.n_bins = list(features), [int(c) for c in categories], n_bins

    def _lc(self, s):
        keep = set(self.categories)
        return s.astype(int).map(lambda v: v if v in keep else -1).to_numpy()

    def fit(self, X, y):
        y = np.asarray(y, float)
        n, n_pos = len(y), y.sum()
        self.tables_ = {}
        for f in self.features:
            if f == ev.CAT:
                codes = self._lc(X[f])
                fr = {}
                for lv in self.categories + [-1]:
                    m = codes == lv
                    fr[lv] = float((y[m].sum() / n_pos) / (m.sum() / n)) if m.any() else 1.0
                self.tables_[f] = fr
            else:
                v = X[f].to_numpy(float)
                edges = np.unique(np.quantile(v, np.arange(1, self.n_bins) / self.n_bins))
                b = np.searchsorted(edges, v, side='right')
                nb = np.bincount(b, minlength=len(edges) + 1).astype(float)
                pb = np.bincount(b, weights=y, minlength=len(edges) + 1)
                fr = np.where(nb > 0, (pb / n_pos) / (np.maximum(nb, 1) / n), 1.0)
                self.tables_[f] = (edges, fr)
        return self

    def score(self, X):
        s = np.zeros(len(X))
        for f in self.features:
            if f == ev.CAT:
                s += pd.Series(self._lc(X[f])).map(self.tables_[f]).fillna(1.0).to_numpy()
            else:
                edges, fr = self.tables_[f]
                s += fr[np.searchsorted(edges, X[f].to_numpy(float), side='right')]
        return s


def make_model(name, seed, feats, cats):
    if name in ev.MODELS:  # ExtraTrees (locked), RandomForest, LogisticRegression: lsa2_4 make_pipeline unchanged
        return ev.make_pipeline(name, seed, feats, cats)
    if name == 'FrequencyRatio':
        return FrequencyRatio(feats, cats)
    encode = ev.make_pipeline('ExtraTrees', seed, feats, cats).named_steps['encode']
    if name == 'XGBoost':
        return Pipeline([('encode', encode),
                         ('model', XGBClassifier(n_estimators=300, learning_rate=0.1, max_depth=6, subsample=0.8,
                                                 colsample_bytree=0.8, eval_metric='logloss', tree_method='hist',
                                                 random_state=seed))])
    if name == 'SVM':
        return Pipeline([('encode', encode), ('scale', StandardScaler()),
                         ('model', SVC(kernel='rbf', C=1.0, gamma='scale', probability=True, random_state=seed))])
    raise ValueError(name)


def fit(name, seed, feats, cats, X, y):
    m = make_model(name, seed, feats, cats)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter('always')
        m.fit(X, y)
    n_conv = sum(issubclass(x.category, ConvergenceWarning) for x in w)
    other = sorted({f'{x.category.__name__}: {str(x.message)[:160]}' for x in w
                    if not issubclass(x.category, ConvergenceWarning)})
    return m, n_conv, other


def scores(model, X):
    s = model.score(X) if isinstance(model, FrequencyRatio) else model.predict_proba(X)[:, 1]
    assert np.isfinite(s).all()
    return s


# ---------------------------------------------------------------- helpers

def blocks(df, size):
    return ev.assign_spatial_blocks(df, lon_col='lon', lat_col='lat', block_size_m=size).to_numpy()


def n_eff(df, size):
    """(number of blocks, Kish N_eff); as run_lsa2_5_explore_20170802.n_eff."""
    b = blocks(df, size)
    return int(len(np.unique(b))), ev.kish_n_eff(b)


def id_keys(df):
    """(event, point_id): point_id is unique only within one event (deviation D1)."""
    return set(zip(df['event'], df['point_id']))


def xy_keys(df):
    return set(zip(np.round(df['x'].to_numpy(), 2), np.round(df['y'].to_numpy(), 2)))


def mcc_rasters(area_wgs, mcc_res):
    """Cached lsa2_5 rasters and line layers; no Earth Engine download (plan R8)."""
    riv = mcc_res['point_extraction']['rivers']
    riv_path = Path(riv['path'])
    if ev.sha256(riv_path) != riv['sha256']:
        raise SystemExit(f'STOP: rivers hash mismatch {riv_path}')
    rivers = [shape(f['geometry']) for f in json.loads(riv_path.read_text(encoding='utf-8'))['features']]
    line_bbox = fx.buffered_bbox(area_wgs)
    assert np.allclose(line_bbox, mcc_res['point_extraction']['line_bbox_wgs84'], atol=1e-9)
    print('reading roads', flush=True)
    roads = fx.read_roads(line_bbox)
    assert len(roads) == mcc_res['point_extraction']['n_road_ways'], 'road ways differ from lsa2_5'
    caches = [MCC_DATA / 'lsa2_5_explore_20170802_terrain.npz', MCC_DATA / 'lsa2_5_explore_20170802_landcover.npz']
    for c in caches:
        if not c.exists():
            raise SystemExit(f'STOP: cached raster missing: {c}')
    terr, lc = (p2.ee_window(None, None, None, None, None, None, c) for c in caches)
    src = p2.FeatureSource(terr, lc, p2.Lines(list(roads.geometry.values)), p2.Lines(rivers))
    return src, {'rivers': riv, 'n_road_ways': int(len(roads)),
                 'raster_caches': [{'path': c.as_posix(), 'sha256': ev.sha256(c)} for c in caches]}


def map_features(src, area_utm):
    """Features of the valid 30 m pixels (chunked as run_lsa2_5 score_map; water class 80 and nodata masked)."""
    grid = p2.map_grid(area_utm)
    ins = grid['inside']
    xs, ys = grid['XX'][ins], grid['YY'][ins]
    flat_idx = np.flatnonzero(ins.ravel())
    del grid['XX'], grid['YY']
    n = len(xs)
    frames, valid_all, n_water, n_nan = [], np.zeros(n, bool), 0, 0
    for i in range(0, n, CHUNK):
        print(f'  map features chunk {i // CHUNK + 1}/{(n + CHUNK - 1) // CHUNK}', flush=True)
        f = src.at(xs[i:i + CHUNK], ys[i:i + CHUNK])
        nan_px = f[fx.FEATURES].isna().any(axis=1).to_numpy()
        water = f[p2.CAT].to_numpy() == p2.WATER
        valid = ~nan_px & ~water
        n_water += int(water.sum())
        n_nan += int((nan_px & ~water).sum())
        valid_all[i:i + CHUNK] = valid
        frames.append(f.loc[valid, fx.FEATURES])
    X = pd.concat(frames, ignore_index=True)
    stats = {'n_pixels_in_area': int(n), 'n_masked_water_class80': n_water, 'n_masked_nodata': n_nan,
             'n_valid_pixels': int(valid_all.sum()), 'area_km2': float(area_utm.area / 1e6),
             'grid': {'crs': p2.UTM, 'pixel_m': p2.PIX, 'origin_x': grid['gx0'], 'origin_y_top': grid['gy1'],
                      'width': grid['W'], 'height': grid['H']}}
    return grid, X, flat_idx[valid_all], stats


def map_scores(model, X):
    out = np.empty(len(X))
    for i in range(0, len(X), CHUNK):
        out[i:i + CHUNK] = scores(model, X.iloc[i:i + CHUNK])
    return out


def capture_rows(sv, t, area, boot, n_pos):
    """Capture / lift with 13 km block-bootstrap CI (as run_lsa2_5 capture_set); sv = map score at each positive."""
    member, n_blocks, W, cnt = boot
    rows = []
    for q in QS:
        h = (sv >= t[q]).astype(float)  # NaN (masked / outside) -> not captured
        lo, hi, nv = pc.ci((W @ pc.block_sums(member, n_blocks, h)) / cnt)
        cap = float(h.mean())
        rows.append({'top_q': q, 'threshold': t[q], 'area': area[q], 'n_positives': n_pos,
                     'n_on_masked_or_outside': int((~np.isfinite(sv)).sum()), 'capture': cap, 'ci95_lo': lo,
                     'ci95_hi': hi, 'lift': cap / area[q], 'lift_ci95_lo': lo / area[q], 'lift_ci95_hi': hi / area[q],
                     'n_boot_valid': nv})
    return rows


# ---------------------------------------------------------------- report

def report(res, counts, met, diff, cap, chk):
    f3 = lambda v: f'{v:.3f}'
    pct = lambda v: f'{100 * v:.1f}%'
    ne, tt, mc = res['n_eff'], res['tt'], res['mcc']
    L = ['# lsa2_7 report: Northwest-trained models evaluated on Yen Bai (6 models)', '',
         f'Date: {res["generated_utc"][:10]}. Plan: `{PLAN.as_posix()}` ({res["plan_commit"][:7]}), committed and pushed '
         'before running. Experimental prototype; scores rank locations and are not a hazard map or a probability of '
         'failure; no operational claim. Labels: `HISTORICAL_EVENT`. The lsa2_4 results (Gate A 0.784; out-of-event '
         '0.803 / 0.814) are unchanged and are context only.', '',
         '## Split', '',
         f'Yen Bai: GAUL 2015 level 1 polygon ({res["yenbai"]["area_km2"]:,.0f} km², SHA256 `{res["yenbai"]["sha256"][:12]}…`). '
         f'TT = 2017-10-10 1:1 rows inside Yen Bai: **{tt["n_pos"]} positives, {tt["n_neg"]} negatives '
         f'(positive rate {pct(tt["pos_rate"])})**; positives by district {tt["pos_by_district"]}. '
         f'MCC = {mc["n_district_rows"]} `{MCC_DISTRICT}` rows, {mc["n_outside_yenbai"]} outside Yen Bai (dropped), '
         f'**{mc["n_pos"]} used**. 2017-10-10 positives outside Yen Bai: {res["train"]["pos_2017_outside_by_district"]}.', '',
         '| Buffer | TRAIN rows (pos / neg) | from 2018-06-23 (pos / neg) | from 2017-10-10 (pos / neg) | Removed by buffer (pos / neg) | Min distance to test |',
         '|---|---|---|---|---|---|']
    for b in BUFFERS_KM:
        t = res['train']['by_buffer'][str(b)]
        L.append(f'| {b} km{" (primary)" if b == 13 else " (sensitivity)"} | {t["n"]} ({t["n_pos"]} / {t["n_neg"]}) | '
                 f'{t["pos_2018"]} / {t["neg_2018"]} | {t["pos_2017"]} / {t["neg_2017"]} | '
                 f'{t["removed_pos"]} / {t["removed_neg"]} | {t["min_dist_to_test_m"] / 1000:.2f} km |')
    L += ['', f'No row is in both TRAIN and a test set (checked by (event, `point_id`) and by coordinates; deviation D1). MCC raster check '
          f'(part 2 code and criteria, {res["raster_check"]["n_points_checked"]} positives): '
          f'**{"PASS" if res["raster_check"]["pass"] else "FAIL"}** (largest continuous difference '
          f'{chk[chk["kind"] == "continuous"]["max_abs_diff_pct_of_range"].max():.3f}% of range).', '',
          '## TT: ROC-AUC and PR-AUC (seed 17; 95% CI from 1,000 draws of 5 km blocks)', '',
          f'{tt["n_blocks_5km"]} blocks; {res["bootstrap"]["n_single_class"]} single-class draws dropped. '
          'Δ = model − ExtraTrees on the same draws.', '',
          '| Buffer | Model | ROC-AUC [95% CI] | Δ vs ExtraTrees [95% CI] | PR-AUC [95% CI] | ROC-AUC over 5 seeds (min–max) |',
          '|---|---|---|---|---|---|']
    for b in BUFFERS_KM:
        for m in MODELS:
            r = met[(met['buffer_km'] == b) & (met['model'] == m)].iloc[0]
            if m == REF:
                d = 'reference'
            else:
                x = diff[(diff['buffer_km'] == b) & (diff['model'] == m)].iloc[0]
                d = f'{x["diff_roc_auc"]:+.3f} [{x["diff_ci95_lo"]:+.3f}, {x["diff_ci95_hi"]:+.3f}]' + \
                    (' **≠**' if x['ci_excludes_zero'] else '')
            L.append(f'| {b} km | {m} | {f3(r["roc_auc"])} [{f3(r["roc_auc_ci95_lo"])}, {f3(r["roc_auc_ci95_hi"])}] | {d} | '
                     f'{f3(r["pr_auc"])} [{f3(r["pr_auc_ci95_lo"])}, {f3(r["pr_auc_ci95_hi"])}] | '
                     f'{f3(r["roc_auc_seed_min"])}–{f3(r["roc_auc_seed_max"])} |')
    ref = res['reference_lsa2_4']
    L += ['', f'Reference only (different train and test sets): lsa2_4 out-of-event ExtraTrees 2018→2017 was '
          f'{f3(ref["lsa2_4_roc_auc"])}; ExtraTrees here at 0 km is {f3(ref["lsa2_7_et_0km_roc_auc"])}.', '',
          '## MCC: capture and lift (positives only; no AUC)', '',
          f'Map: lsa2_5 study area ∩ Yen Bai, {mc["map"]["area_km2"]:.0f} km², {mc["map"]["n_valid_pixels"]:,} valid 30 m pixels '
          f'({mc["map"]["n_masked_water_class80"]:,} water and {mc["map"]["n_masked_nodata"]:,} no-data pixels masked); '
          f'{mc["n_on_masked_or_outside"]} positives on masked pixels count as not captured. Thresholds are each '
          f'model\'s own pixel percentiles; CI from 2,000 draws of 13 km blocks ({ne["mcc_pos"]["13km"]["n_blocks"]} blocks).', '',
          '| Buffer | Model | Top 10%: capture [95% CI] | lift [95% CI] | Top 20%: capture [95% CI] | lift [95% CI] |',
          '|---|---|---|---|---|---|']
    for b in BUFFERS_KM:
        for m in MODELS:
            c = cap[(cap['buffer_km'] == b) & (cap['model'] == m)].set_index('top_q')
            cell = []
            for q in QS:
                r = c.loc[q]
                cell += [f'{pct(r["capture"])} [{pct(r["ci95_lo"])}, {pct(r["ci95_hi"])}]',
                         f'{r["lift"]:.2f} [{r["lift_ci95_lo"]:.2f}, {r["lift_ci95_hi"]:.2f}]']
            L.append(f'| {b} km | {m} | ' + ' | '.join(cell) + ' |')
    g = res['rules']
    L += ['', '## Interpretation (rules fixed in the plan, section 2 rule 10)', '']
    for b in BUFFERS_KM:
        x = g['by_buffer'][str(b)]
        tag = 'primary' if b == 13 else 'sensitivity'
        if x['models_different_from_extratrees']:
            L.append(f'- {b} km ({tag}): the 95% CI of the AUC difference excludes 0 for '
                     f'{", ".join(x["models_different_from_extratrees"])}; these differ from ExtraTrees on TT. '
                     f'Not distinguishable from ExtraTrees: {", ".join(x["models_not_distinguished"]) or "none"}.')
        else:
            L.append(f'- {b} km ({tag}): no model differs from ExtraTrees (every 95% CI of the AUC difference contains 0). '
                     f'**{x["conclusion"]}**')
    L += [f'- Results are reported as obtained; the highest point ROC-AUC at 13 km is {g["top_point_auc_13km"]["model"]} '
          f'({f3(g["top_point_auc_13km"]["roc_auc"])}), which is a description, not a selection.',
          f'- **N_eff.** {g["n_eff_statement"]}',
          f'- **Illumination.** {g["illumination_statement"]}',
          '- lsa2_4 results (Gate A 0.784; out-of-event 0.803 / 0.814) are unchanged and used only as context. '
          'No further analysis based on these results is part of this step.', '']
    if res['notes']:
        L += ['Notes: ' + ' '.join(res['notes']), '']
    return '\n'.join(L)


# ---------------------------------------------------------------- main

def main():
    t0 = time.perf_counter()
    plan_hash = pc.plan_commit()
    for d in (OUT, MIRROR):
        d.mkdir(parents=True, exist_ok=True)
    notes = []

    # rules 2, 5: data and features
    manifest = json.loads(ev.MANIFEST_PATH.read_text(encoding='utf-8'))
    data = ev.load_datasets(manifest)  # SHA256 check, STOP on mismatch
    feats = data[E18]['features']
    assert feats == data[E17]['features'] == fx.FEATURES and len(feats) == 9, 'feature lists differ'
    cats = data[E18]['categories']
    assert [int(c) for c in cats] == [int(c) for c in data[E17]['categories']] == S2_CATEGORIES, 'S2 categories differ'
    d18 = ev.subset(data[E18]['df'], '1:1').assign(event=E18)
    d17 = ev.subset(data[E17]['df'], '1:1').assign(event=E17)
    m5 = pd.read_parquet(MCC_FILE)
    mcc_res = json.loads(MCC_RESULT.read_text(encoding='utf-8'))

    # rule 1: Yen Bai polygon
    yb, yb_meta = yenbai_polygon()
    in_yb = lambda df: shapely.contains_xy(yb, df['x'].to_numpy(), df['y'].to_numpy())
    print(f'Yen Bai polygon {yb_meta["area_km2"]:.0f} km2 sha {yb_meta["sha256"][:12]}', flush=True)

    # rules 3, 4: split
    yb17 = in_yb(d17)
    tt = d17[yb17].reset_index(drop=True)
    cand = pd.concat([d18, d17[~yb17]], ignore_index=True)
    mcc_all = m5[m5['district'] == MCC_DISTRICT].reset_index(drop=True)
    mcc_in = in_yb(mcc_all)
    mcc = mcc_all[mcc_in].reset_index(drop=True).assign(event=E_MCC)
    test_xy = np.vstack([tt[['x', 'y']].to_numpy(), mcc[['x', 'y']].to_numpy()])
    dist = cKDTree(test_xy).query(cand[['x', 'y']].to_numpy())[0]
    train = {b: cand[dist >= b * 1000.0].reset_index(drop=True) for b in BUFFERS_KM}
    y_tt = tt['label'].to_numpy()
    count_rows, train_meta = [], {}
    for b in BUFFERS_KM:
        tr, keep = train[b], dist >= b * 1000.0
        for name, other in [('TT', tt), ('MCC', mcc)]:
            assert not id_keys(tr) & id_keys(other), f'(event, point_id) overlap TRAIN/{name} (buffer {b})'
            assert not xy_keys(tr) & xy_keys(other), f'coordinate overlap TRAIN/{name} (buffer {b})'
        dmin = float(dist[keep].min())
        print(f'buffer {b} km: TRAIN {len(tr)} rows, min distance TRAIN-test {dmin:.1f} m', flush=True)
        assert dmin >= b * 1000.0
        rem = cand[~keep]
        for setname, df in [('TRAIN', tr), ('TRAIN_removed_by_buffer', rem)]:
            for (e, lab), n in df.groupby(['event', 'label']).size().items():
                count_rows.append({'buffer_km': b, 'set': setname, 'event': e, 'label': int(lab), 'n': int(n)})
        c = lambda df, e, lab: int(((df['event'] == e) & (df['label'] == lab)).sum())
        train_meta[str(b)] = {'n': len(tr), 'n_pos': int(tr['label'].sum()), 'n_neg': int((tr['label'] == 0).sum()),
                              'pos_2018': c(tr, E18, 1), 'neg_2018': c(tr, E18, 0), 'pos_2017': c(tr, E17, 1),
                              'neg_2017': c(tr, E17, 0), 'removed_pos': int(rem['label'].sum()),
                              'removed_neg': int((rem['label'] == 0).sum()),
                              'removed_by_event_label': {f'{e}|{lab}': int(n) for (e, lab), n in
                                                         rem.groupby(['event', 'label']).size().items()},
                              'min_dist_to_test_m': dmin}
        for lab in (1, 0):
            count_rows.append({'buffer_km': b, 'set': 'TT', 'event': E17, 'label': lab, 'n': int((y_tt == lab).sum())})
        count_rows.append({'buffer_km': b, 'set': 'MCC', 'event': E_MCC, 'label': 1, 'n': len(mcc)})
    counts = pd.DataFrame(count_rows)
    ev.write_csv(OUT / f'{P}split_counts.csv', counts)
    print(counts.to_string(), flush=True)

    neff = {}
    for key, df in [('tt_pos', tt[tt['label'] == 1]), ('tt_all', tt), ('mcc_pos', mcc)]:
        neff[key] = {}
        for s in (5000, 13000):
            nb, ne = n_eff(df, s)
            neff[key][f'{s // 1000}km'] = {'n_blocks': nb, 'n_eff': ne}
    print(json.dumps(neff), flush=True)
    d17_pos_out = d17[(~yb17) & (d17['label'] == 1)]
    res = {'milestone': 'lsa2_7', 'generated_utc': pc.now(), 'plan': PLAN.as_posix(), 'plan_commit': plan_hash,
           'git_head': pc.git_head(), 'provenance': 'HISTORICAL_EVENT',
           'note': 'Experimental prototype; not field-validated; no operational use.', 'yenbai': yb_meta,
           'tt': {'n': len(tt), 'n_pos': int(y_tt.sum()), 'n_neg': int((y_tt == 0).sum()), 'pos_rate': float(y_tt.mean()),
                  'pos_by_district': tt[tt['label'] == 1]['district'].value_counts().to_dict()},
           'mcc': {'n_district_rows': len(mcc_all), 'n_outside_yenbai': int((~mcc_in).sum()), 'n_pos': len(mcc)},
           'train': {'by_buffer': train_meta, 'n_2018_rows_inside_yenbai': int(in_yb(d18).sum()),
                     'pos_2017_outside_by_district': d17_pos_out['district'].value_counts().to_dict()},
           'n_eff': neff, 'notes': notes}

    # rule 4 / plan R8, R9: MCC rasters and gating raster check (before any model is fitted)
    area5_wgs = gpd.read_file(MCC_AREA).geometry.iloc[0]
    area_utm = gpd.GeoSeries([area5_wgs], crs=4326).to_crs(p2.UTM).iloc[0].intersection(yb)
    src, raster_meta = mcc_rasters(area5_wgs, mcc_res)
    complete = mcc[feats].notna().all(axis=1).to_numpy()
    water_pt = (mcc[ev.CAT] == p2.WATER).to_numpy()
    chk_pts = mcc[complete & ~water_pt].reset_index(drop=True)
    chk = p2.raster_check(src, chk_pts)
    ev.write_csv(OUT / f'{P}mcc_raster_check.csv', chk)
    print(chk.to_string(), flush=True)
    res['raster_check'] = {'pass': not bool(chk['fail'].any()), 'n_points_checked': len(chk_pts),
                           'n_excluded_nan_features': int((~complete).sum()),
                           'n_excluded_water_class80': int((complete & water_pt).sum())}
    if not res['raster_check']['pass']:
        ev.write_json(OUT / f'{P}gate_result.json', res | {'status': 'STOP: MCC raster check failed'})
        raise SystemExit('STOP: MCC raster check failed; nothing computed')
    print('map features', flush=True)
    grid, Xmap, valid_flat, map_stats = map_features(src, area_utm)
    col = np.floor((mcc['x'].to_numpy() - grid['gx0']) / p2.PIX).astype(int)
    row = np.floor((grid['gy1'] - mcc['y'].to_numpy()) / p2.PIX).astype(int)
    inb = (col >= 0) & (row >= 0) & (col < grid['W']) & (row < grid['H'])
    ub, member, W = pc.block_draws(blocks(mcc, pc.BLOCK_M))
    cap_boot = (member, len(ub), W, W @ pc.block_sums(member, len(ub), np.ones(len(mcc))))

    # rule 8: TT bootstrap draws (copied from ev.out_of_event; same draws for every model and buffer)
    tt_blocks = blocks(tt, ev.BOOT_BLOCK_M)
    ubt = np.unique(tt_blocks)
    idx_by_block = {b: np.flatnonzero(tt_blocks == b) for b in ubt}
    rng = np.random.default_rng(ev.BOOT_SEED)
    draws = [np.concatenate([idx_by_block[b] for b in rng.choice(ubt, size=len(ubt), replace=True)])
             for _ in range(ev.BOOT_REPS)]
    single = np.array([len(np.unique(y_tt[ix])) < 2 for ix in draws])

    met_rows, boot_rows, cap_rows, boot_roc, fit_warn = [], [], [], {}, {}
    for b in BUFFERS_KM:
        tr = train[b]
        Xtr, ytr = tr[feats], tr['label'].to_numpy()
        for name in MODELS:
            t1 = time.perf_counter()
            model, n_conv, other_w = fit(name, SEED, feats, cats, Xtr, ytr)
            fit_s = time.perf_counter() - t1
            if other_w:
                fit_warn[f'{b}|{name}'] = other_w
            p = scores(model, tt[feats])
            roc, pr = float(roc_auc_score(y_tt, p)), float(average_precision_score(y_tt, p))
            b_roc, b_pr = np.full(ev.BOOT_REPS, np.nan), np.full(ev.BOOT_REPS, np.nan)
            for r, ix in enumerate(draws):
                if not single[r]:
                    b_roc[r], b_pr[r] = roc_auc_score(y_tt[ix], p[ix]), average_precision_score(y_tt[ix], p[ix])
            boot_roc[(b, name)] = b_roc
            boot_rows.append(pd.DataFrame({'buffer_km': b, 'model': name, 'rep': np.arange(ev.BOOT_REPS),
                                           'roc_auc': b_roc, 'pr_auc': b_pr, 'single_class': single}))
            # rule 7: seeds
            seed_roc, seed_pr = {SEED: roc}, {SEED: pr}
            if name not in DETERMINISTIC:
                for s in SEEDS:
                    if s != SEED:
                        ps = scores(fit(name, s, feats, cats, Xtr, ytr)[0], tt[feats])
                        seed_roc[s], seed_pr[s] = float(roc_auc_score(y_tt, ps)), float(average_precision_score(y_tt, ps))
            ok = ~single
            met_rows.append({
                'buffer_km': b, 'model': name, 'model_random_state': None if name == 'FrequencyRatio' else SEED,
                'n_train': len(tr), 'n_train_pos': int(ytr.sum()), 'n_test': len(tt), 'n_test_pos': int(y_tt.sum()),
                'test_pos_rate': float(y_tt.mean()), 'n_test_blocks_5km': int(len(ubt)), 'roc_auc': roc,
                'roc_auc_ci95_lo': float(np.percentile(b_roc[ok], 2.5)), 'roc_auc_ci95_hi': float(np.percentile(b_roc[ok], 97.5)),
                'pr_auc': pr, 'pr_auc_ci95_lo': float(np.percentile(b_pr[ok], 2.5)),
                'pr_auc_ci95_hi': float(np.percentile(b_pr[ok], 97.5)), 'n_boot_valid': int(ok.sum()),
                'n_boot_single_class': int(single.sum()), 'n_seeds_run': len(seed_roc),
                'roc_auc_seed_min': min(seed_roc.values()), 'roc_auc_seed_max': max(seed_roc.values()),
                'pr_auc_seed_min': min(seed_pr.values()), 'pr_auc_seed_max': max(seed_pr.values()),
                'roc_auc_by_seed': json.dumps({str(k): round(v, 6) for k, v in sorted(seed_roc.items())}),
                'n_convergence_warnings': n_conv, 'fit_seconds_seed17': round(fit_s, 1)})
            # rule 9: MCC capture on this model's map
            sc = map_scores(model, Xmap)
            t, area = p2.thresholds(sc)
            flat = np.full(grid['H'] * grid['W'], np.nan)
            flat[valid_flat] = sc
            sv = np.full(len(mcc), np.nan)
            sv[inb] = flat[row[inb] * grid['W'] + col[inb]]
            for r in capture_rows(sv, {q: t[q] for q in QS}, area, cap_boot, len(mcc)):
                cap_rows.append({'buffer_km': b, 'model': name, 'set': 'MCC positives in Yen Bai', **r})
            print(f'buffer {b} km {name}: ROC-AUC {roc:.4f} PR-AUC {pr:.4f} seeds {min(seed_roc.values()):.4f}-'
                  f'{max(seed_roc.values()):.4f} ({time.perf_counter() - t1:.0f} s)', flush=True)
            del model, sc, flat

    met = pd.DataFrame(met_rows)
    cap = pd.DataFrame(cap_rows)
    for s in (13, 5):
        cap[f'n_blocks_{s}km'], cap[f'n_eff_{s}km'] = neff['mcc_pos'][f'{s}km']['n_blocks'], neff['mcc_pos'][f'{s}km']['n_eff']
    diff_rows = []
    for b in BUFFERS_KM:
        ref_auc = met[(met['buffer_km'] == b) & (met['model'] == REF)]['roc_auc'].iloc[0]
        for name in MODELS:
            if name == REF:
                continue
            d = (boot_roc[(b, name)] - boot_roc[(b, REF)])[~single]
            lo, hi = float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))
            diff_rows.append({'buffer_km': b, 'model': name, 'reference': REF,
                              'diff_roc_auc': float(met[(met['buffer_km'] == b) & (met['model'] == name)]['roc_auc'].iloc[0] - ref_auc),
                              'diff_ci95_lo': lo, 'diff_ci95_hi': hi, 'ci_excludes_zero': bool(lo > 0 or hi < 0),
                              'n_boot_pairs': int(len(d))})
    diff = pd.DataFrame(diff_rows)
    ev.write_csv(OUT / f'{P}tt_metrics.csv', met)
    ev.write_csv(OUT / f'{P}tt_paired_diff.csv', diff)
    ev.write_csv(OUT / f'{P}mcc_capture.csv', cap)
    pd.concat(boot_rows, ignore_index=True).assign(plan_commit=plan_hash).to_parquet(OUT / f'{P}tt_bootstrap.parquet', index=False)

    # rule 10 outcomes
    ooe = pd.read_csv(ev.OUT_DIR / 'lsa2_4_out_of_event.csv')
    ooe_et = float(ooe[(ooe['train_event'] == E18) & (ooe['test_event'] == E17) & (ooe['model'] == REF)]['roc_auc'].iloc[0])
    et0 = float(met[(met['buffer_km'] == 0) & (met['model'] == REF)]['roc_auc'].iloc[0])
    print(f'reference only: ExtraTrees 0 km buffer on TT {et0:.4f}; lsa2_4 out-of-event 2018->2017 {ooe_et:.4f}', flush=True)
    by_buf = {}
    for b in BUFFERS_KM:
        x = diff[diff['buffer_km'] == b]
        differ = x[x['ci_excludes_zero']]['model'].tolist()
        by_buf[str(b)] = {'role': 'primary' if b == 13 else 'sensitivity', 'models_different_from_extratrees': differ,
                          'models_not_distinguished': x[~x['ci_excludes_zero']]['model'].tolist(),
                          'conclusion': 'Models cannot yet be distinguished on Yen Bai (chưa phân biệt được các mô hình trên '
                                        'Yên Bái); no "best" model is chosen.' if not differ else
                                        'Only the listed models differ from ExtraTrees (95% CI of the paired AUC difference '
                                        'excludes 0); no "best" model is chosen among the rest.'}
    ne = lambda k, s: neff[k][s]['n_eff']
    vals = [ne('tt_pos', '5km'), ne('tt_pos', '13km'), ne('mcc_pos', '5km'), ne('mcc_pos', '13km')]
    below = all(v < N_EFF_THRESHOLD for v in vals)
    n_eff_statement = (
        f'Kish N_eff of the test positives is {ne("tt_pos", "5km"):.2f} (5 km) and {ne("tt_pos", "13km"):.2f} (13 km) for TT, '
        f'and {ne("mcc_pos", "5km"):.2f} (5 km) and {ne("mcc_pos", "13km"):.2f} (13 km) for MCC'
        + (f', all below the lsa2_2 threshold of {N_EFF_THRESHOLD}' if below else
           f'; not all of these are below the lsa2_2 threshold of {N_EFF_THRESHOLD}')
        + f' (over all TT rows: {ne("tt_all", "5km"):.2f} and {ne("tt_all", "13km"):.2f}). The confidence intervals are '
          'therefore wide and the result is limited transfer evidence.')
    illum = ('Both Yen Bai events were mapped from post-event RapidEye imagery of December 2017, so the lsa2_4 '
             'illumination caveat still applies; the role of aspect remains UNRESOLVED.')
    top = met[met['buffer_km'] == 13].sort_values('roc_auc', ascending=False).iloc[0]
    res['rules'] = {'by_buffer': by_buf, 'n_eff_below_threshold': below, 'n_eff_statement': n_eff_statement,
                    'illumination_statement': illum,
                    'top_point_auc_13km': {'model': top['model'], 'roc_auc': float(top['roc_auc'])},
                    'results_reported_as_obtained': True,
                    'lsa2_4_context_unchanged': {'gate_a': 0.784, 'out_of_event': [0.803, 0.814]},
                    'no_further_analysis_in_this_step': True,
                    'performance_gate': 'none (lsa2_7 records rule outcomes only; no PASS/FAIL on performance)'}
    res['reference_lsa2_4'] = {'lsa2_4_roc_auc': ooe_et, 'lsa2_7_et_0km_roc_auc': et0,
                               'note': 'different train and test sets; reference only'}
    res['tt'] |= {'n_blocks_5km': int(len(ubt))}
    res['bootstrap'] = {'tt': {'reps': ev.BOOT_REPS, 'seed': ev.BOOT_SEED, 'block_m': ev.BOOT_BLOCK_M},
                        'n_single_class': int(single.sum()),
                        'mcc': {'reps': pc.BOOT_REPS, 'seed': pc.BOOT_SEED, 'block_m': pc.BLOCK_M}}
    res['mcc'] |= {'map': map_stats, 'n_on_masked_or_outside': int(cap['n_on_masked_or_outside'].iloc[0]),
                   'n_outside_map_grid': int((~inb).sum())}
    if fit_warn:
        notes.append('Non-convergence warnings at fit (not acted on): ' + json.dumps(fit_warn) + '.')
    res['tt_metrics'] = met.to_dict('records')
    res['tt_paired_diff'] = diff.to_dict('records')
    res['mcc_capture'] = cap.to_dict('records')
    res['status'] = 'COMPLETE'
    res['runtime_s'] = round(time.perf_counter() - t0, 1)
    ev.write_json(OUT / f'{P}gate_result.json', res)

    env = ev.environment()
    env['packages'] |= {'xgboost': xgboost.__version__, 'shapely': shapely.__version__, 'geopandas': gpd.__version__,
                        'earthengine-api': ee.__version__, 'rasterio': p2.rasterio.__version__}
    env |= {'plan_commit': plan_hash, 'temp_dirs': {k: os.environ[k] for k in ('TMP', 'TEMP', 'JOBLIB_TEMP_FOLDER')},
            'xgboost_installed_by_this_step': False}
    ev.write_json(OUT / f'{P}environment.json', env)
    cfg = {'plan': PLAN.as_posix(), 'plan_commit': plan_hash,
           'inputs': {e: {'path': data[e]['path'], 'sha256': data[e]['sha256'], 'rows': 'ratio_set == "1:1"'} for e in ev.EVENTS}
           | {E_MCC: {'path': MCC_FILE.as_posix(), 'sha256': ev.sha256(MCC_FILE), 'rows': f'district == "{MCC_DISTRICT}"'},
              'mcc_study_area': {'path': MCC_AREA.as_posix(), 'sha256': ev.sha256(MCC_AREA)}, 'mcc_rasters': raster_meta},
           'dataset_manifest': {'path': ev.MANIFEST_PATH.as_posix(), 'sha256': ev.sha256(ev.MANIFEST_PATH)},
           'yenbai': yb_meta, 'features': feats, 'one_hot_categories': cats, 'buffers_km': BUFFERS_KM,
           'models': {'ExtraTrees': ev.LOCKED_ET_PARAMS | {'random_state': 'seed'},
                      'RandomForest': 'lsa2_4 make_pipeline: sklearn defaults, random_state=seed, n_jobs=-1',
                      'LogisticRegression': 'lsa2_4 make_pipeline: StandardScaler + sklearn defaults, random_state=seed',
                      'XGBoost': {k: v for k, v in make_model('XGBoost', SEED, feats, cats).named_steps['model'].get_params().items()
                                  if v is not None},
                      'SVM': {'scaler': 'StandardScaler',
                              **make_model('SVM', SEED, feats, cats).named_steps['model'].get_params()},
                      'FrequencyRatio': {'n_bins': 10, 'edges': 'TRAIN quantiles 0.1..0.9 (np.quantile), duplicates removed',
                                         'empty_or_unseen_bin': 1.0, 'score': 'sum of 9 FR values'}},
           'seed_main': SEED, 'seeds': SEEDS, 'deterministic_models': sorted(DETERMINISTIC),
           'bootstrap': res['bootstrap'], 'capture_top_q': QS, 'provenance': 'HISTORICAL_EVENT'}
    ev.write_json(OUT / f'{P}experiment_config.json', cfg)
    text = report(res, counts, met, diff, cap, chk)
    ev.write_text(OUT / f'{P}report.md', text)
    ev.write_text(Path('reports') / f'{P}report.md', text)
    for pth in sorted(OUT.glob(f'{P}*')):
        if pth.suffix in ('.csv', '.json', '.md'):
            shutil.copyfile(pth, MIRROR / pth.name)
    print(f'wrote {OUT / (P + "report.md")} ({res["runtime_s"]} s)', flush=True)  # report has non-cp1258 characters


if __name__ == '__main__':
    main()
