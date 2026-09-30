"""lsa2_4 POST-HOC 2, part A: why is aspect the top SHAP feature in both events?

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_4/run_lsa2_4_posthoc2_aspect.py

Plan (committed before running): artifacts/decisions/lsa2_4_posthoc2_plan.md. Diagnostics only; Gate A,
part 1, post-hoc 1 and part 2 are unchanged and the A3 models never replace the primary model.
A1 SHAP dependence by aspect sector; A2 illumination (hillshade) check; A3 sin/cos aspect encoding.
"""
import posthoc2_common as pc  # noqa: I001  (must be first: sets TMP/TEMP/JOBLIB_TEMP_FOLDER)

import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import geopandas as gpd  # noqa: E402
import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pyproj  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

p2 = pc.load_module('p2', pc.HERE / 'run_lsa2_4_part2.py')  # also loads ev (part 1) and fx (lsa2_3)
ev, fx = p2.ev, p2.fx
chk = pc.load_module('chk', pc.HERE / 'check_lsa2_4_posthoc2_model_match.py')
import ee  # noqa: E402
import shap  # noqa: E402

SCRIPT = 'aspect'
P = pc.P
OUT = pc.OUT_DIR
CAT = ev.CAT
SECTORS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
SLOPE_A1, SLOPE_A2 = 5.0, 20.0
AUC_MIN = 0.60
SUN_UTC = '03:30'  # 10:30 UTC+7
R_EARTH = 6371008.8
CONV_TOL = 10.0
SHAP_TOL, ALIGN_TOL = 1e-12, 1e-6
PART1_AUC = {'2018-06-23': 0.784, '2017-10-10': 0.819}
FOOTPRINTS = 'zip://data/lsa2_2/amatya2022_Landslides_LMR.zip!Landslides_LMR/Footprint.shp'
EVENT_TABLE = Path('results/lsa2_2/lsa2_2_amatya_event_table.csv')
TERRAIN_2018 = Path('data/lsa2_4/lsa2_4_terrain_2018-06-23.npz')
ELEV_2017 = pc.DATA_DIR / 'lsa2_4_posthoc2_srtm_elevation_2017-10-10.npz'
A3_MANIFEST = pc.SENS_DIR / 'lsa_v2_sens_aspect_sincos_manifest.json'
A3_NUMERIC = ['elevation', 'slope', 'aspect_sin', 'aspect_cos', 'roughness', 'clay', 'gamma',
              'dist_to_river', 'dist_to_road']
A3_RAW = ['elevation', 'slope', 'aspect_sin', 'aspect_cos', 'roughness', 'clay', 'gamma', CAT,
          'dist_to_river', 'dist_to_road']
ASSUMPTIONS = []


def sector_of(aspect):
    return (np.floor(((np.asarray(aspect, float) + 22.5) % 360.0) / 45.0)).astype(int)


# ---------------------------------------------------------------- A1

def load_shap(e, d, model):
    """Part 2 SHAP arrays, used only if all four plan checks pass."""
    tr = ev.subset(d['df'], '1:1')
    X = p2.encode(tr, d['categories'])
    sv = pd.read_parquet(ev.OUT_DIR / f'lsa2_4_part2_shap_values_{e}.parquet')
    ref = pd.read_csv(ev.OUT_DIR / 'lsa2_4_part2_shap_mean_abs.csv')
    ref = ref[ref['event'] == e].set_index('feature')['mean_abs_shap']
    c = {'columns_equal_feature_names_in_': list(sv.columns) == list(model.feature_names_in_) == list(X.columns),
         'rows_equal_1to1_subset': len(sv) == len(tr)}
    vals = sv.to_numpy()
    lc = [i for i, col in enumerate(sv.columns) if col.startswith(CAT + '_')]
    agg = {f: np.abs(vals[:, list(sv.columns).index(f)]).mean() for f in p2.NUMERIC}
    agg[CAT] = np.abs(vals[:, lc].sum(axis=1)).mean()
    dev = max(abs(agg[f] - ref[f]) for f in ref.index)
    c['mean_abs_equals_part2_csv'] = bool(dev <= SHAP_TOL)
    model.set_params(n_jobs=1)
    resid = model.predict_proba(X)[:, 1] - vals.sum(axis=1)
    c['additivity_row_alignment_sd'] = float(np.std(resid))
    c['additivity_row_alignment_ok'] = bool(np.std(resid) <= ALIGN_TOL)
    c['mean_abs_max_abs_diff'] = float(dev)
    ok = all(v for k, v in c.items() if isinstance(v, bool))
    if not ok:
        print(f'{e}: part 2 SHAP arrays fail a check -> recomputing', flush=True)
        vals = shap.TreeExplainer(model)(X).values
        vals = vals[:, :, 1] if vals.ndim == 3 else vals
        agg2 = {f: np.abs(vals[:, list(X.columns).index(f)]).mean() for f in p2.NUMERIC}
        agg2[CAT] = np.abs(vals[:, lc].sum(axis=1)).mean()
        top_new = [f for f, _ in sorted(agg2.items(), key=lambda t: -t[1])[:5]]
        top_ref = list(ref.sort_values(ascending=False).index[:5])
        c['recomputed'] = True
        c['recomputed_top5_matches_part2'] = top_new == top_ref
        if top_new != top_ref:
            raise SystemExit(f'STOP: recomputed SHAP top 5 {top_new} != part 2 {top_ref}')
    else:
        c['recomputed'] = False
    return tr, vals[:, list(X.columns).index('aspect')], c


def horn(E, s, y0, rows, cols):
    """Horn 3x3 slope/aspect (deg; aspect clockwise from north, downslope-facing) at (rows, cols) of grid E."""
    rows, cols = np.asarray(rows), np.asarray(cols)
    z = {(dr, dc): E[rows + dr, cols + dc] for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
    lat = y0 - (rows + 0.5) * s
    dx = s * R_EARTH * np.cos(np.radians(lat)) * np.pi / 180.0
    dy = s * R_EARTH * np.pi / 180.0
    g_e = ((z[-1, 1] + 2 * z[0, 1] + z[1, 1]) - (z[-1, -1] + 2 * z[0, -1] + z[1, -1])) / (8 * dx)
    g_n = -((z[1, -1] + 2 * z[1, 0] + z[1, 1]) - (z[-1, -1] + 2 * z[-1, 0] + z[-1, 1])) / (8 * dy)
    slope = np.degrees(np.arctan(np.hypot(g_e, g_n)))
    aspect = np.degrees(np.arctan2(-g_e, -g_n)) % 360.0
    return slope, aspect


def convention_check(terr, train18):
    """Horn aspect (clockwise from N) vs the EE aspect band of the part 2 window, EE slope >= 5."""
    E, A, S = terr['elevation'], terr['aspect'], terr['slope']
    s, y0 = float(terr['s']), float(terr['y0'])
    H, W = E.shape
    diffs = {'clockwise_from_north': [], 'counterclockwise_from_north': [], 'counterclockwise_from_east': []}
    n = 0
    for r0 in range(1, H - 1, 400):
        rr = np.arange(r0, min(r0 + 400, H - 1))
        R, C = np.meshgrid(rr, np.arange(1, W - 1), indexing='ij')
        R, C = R.ravel(), C.ravel()
        ok = np.isfinite(S[R, C]) & (S[R, C] >= SLOPE_A1) & np.isfinite(A[R, C])
        R, C = R[ok], C[ok]
        _, a = horn(E, s, y0, R, C)
        fin = np.isfinite(a)
        ref = A[R, C][fin]
        a = a[fin]
        n += len(a)
        diffs['clockwise_from_north'].append(pc.circ_dist(a, ref))
        diffs['counterclockwise_from_north'].append(pc.circ_dist((360.0 - a) % 360.0, ref))
        diffs['counterclockwise_from_east'].append(pc.circ_dist((90.0 - a) % 360.0, ref))
    med = {k: float(np.median(np.concatenate(v))) for k, v in diffs.items()}
    ee_at_pts = p2.lookup(terr, 'aspect', train18['lon'].to_numpy(), train18['lat'].to_numpy())
    return {'n_pixels_compared': int(n), 'median_circular_abs_diff_deg': med,
            'ee_band_vs_dataset_aspect_max_abs_diff_2018_points': float(np.nanmax(np.abs(ee_at_pts - train18['aspect'].to_numpy()))),
            'tolerance_deg': CONV_TOL, 'confirmed': bool(med['clockwise_from_north'] <= CONV_TOL)}


def a1_event(e, tr, shap_aspect):
    sc = (tr['slope'].to_numpy(float) >= SLOPE_A1)
    t = tr[sc].reset_index(drop=True)
    v = shap_aspect[sc]
    k = sector_of(t['aspect'].to_numpy())
    y = t['label'].to_numpy()
    groups = ev.assign_spatial_blocks(t, lon_col='lon', lat_col='lat', block_size_m=pc.BLOCK_M).to_numpy()
    ub, member, W = pc.block_draws(groups)
    Ssum = np.stack([pc.block_sums(member, len(ub), np.where(k == j, v, 0.0)) for j in range(8)], axis=1)
    Ncnt = np.stack([pc.block_sums(member, len(ub), (k == j).astype(float)) for j in range(8)], axis=1)
    with np.errstate(invalid='ignore', divide='ignore'):
        boot = (W @ Ssum) / (W @ Ncnt)
    n_pos, n_neg = int(y.sum()), int((y == 0).sum())
    rows = []
    for j, name in enumerate(SECTORS):
        m = k == j
        lo, hi, nv = pc.ci(boot[:, j])
        npk, nnk = int((m & (y == 1)).sum()), int((m & (y == 0)).sum())
        rows.append({'event': e, 'sector': name, 'sector_centre_deg': 45.0 * j, 'n_pos': npk, 'n_neg': nnk,
                     'mean_shap_aspect': float(v[m].mean()) if m.any() else np.nan,
                     'ci95_lo': lo, 'ci95_hi': hi, 'n_boot_valid': nv, 'n_boot_skipped': pc.BOOT_REPS - nv,
                     'freq_ratio': (npk / n_pos) / (nnk / n_neg) if nnk else np.nan,
                     'favoured': bool(lo > 0)})
    meta = {'n_points_scope': len(t), 'n_pos_scope': n_pos, 'n_neg_scope': n_neg, 'n_blocks': int(len(ub))}
    return pd.DataFrame(rows), meta


# ---------------------------------------------------------------- A2

def noaa_sun(when_utc, lat, lon):
    """NOAA solar position (spreadsheet algorithm): azimuth (deg clockwise from N), elevation (deg, no refraction)."""
    t = pd.to_datetime(pd.Series(when_utc), utc=True).reset_index(drop=True)
    jd = ((t - pd.Timestamp('1970-01-01', tz='UTC')) / pd.Timedelta(days=1)).to_numpy() + 2440587.5
    jc = (jd - 2451545.0) / 36525.0
    L = (280.46646 + jc * (36000.76983 + jc * 0.0003032)) % 360
    M = 357.52911 + jc * (35999.05029 - 0.0001537 * jc)
    ecc = 0.016708634 - jc * (0.000042037 + 0.0000001267 * jc)
    Mr = np.radians(M)
    C = (np.sin(Mr) * (1.914602 - jc * (0.004817 + 0.000014 * jc)) + np.sin(2 * Mr) * (0.019993 - 0.000101 * jc)
         + np.sin(3 * Mr) * 0.000289)
    app = L + C - 0.00569 - 0.00478 * np.sin(np.radians(125.04 - 1934.136 * jc))
    obl = 23 + (26 + (21.448 - jc * (46.815 + jc * (0.00059 - jc * 0.001813))) / 60) / 60
    oblc = obl + 0.00256 * np.cos(np.radians(125.04 - 1934.136 * jc))
    decl = np.degrees(np.arcsin(np.sin(np.radians(oblc)) * np.sin(np.radians(app))))
    vy = np.tan(np.radians(oblc / 2)) ** 2
    Lr = np.radians(L)
    eqt = 4 * np.degrees(vy * np.sin(2 * Lr) - 2 * ecc * np.sin(Mr) + 4 * ecc * vy * np.sin(Mr) * np.cos(2 * Lr)
                         - 0.5 * vy ** 2 * np.sin(4 * Lr) - 1.25 * ecc ** 2 * np.sin(2 * Mr))
    minutes = (t.dt.hour * 60 + t.dt.minute + t.dt.second / 60).to_numpy()
    tst = (minutes + eqt + 4 * np.asarray(lon, float)) % 1440
    ha = tst / 4 - 180
    latr, dr = np.radians(np.asarray(lat, float)), np.radians(decl)
    cz = np.clip(np.sin(latr) * np.sin(dr) + np.cos(latr) * np.cos(dr) * np.cos(np.radians(ha)), -1, 1)
    zen = np.degrees(np.arccos(cz))
    ca = np.clip((np.sin(latr) * np.cos(np.radians(zen)) - np.sin(dr)) / (np.cos(latr) * np.sin(np.radians(zen))), -1, 1)
    acs = np.degrees(np.arccos(ca))
    az = np.where(ha > 0, (acs + 180) % 360, (540 - acs) % 360)
    return az, 90.0 - zen


def hillshade(slope, aspect, az, el):
    Z, S = np.radians(90.0 - np.asarray(el, float)), np.radians(np.asarray(slope, float))
    return np.maximum(0.0, np.cos(Z) * np.cos(S) + np.sin(Z) * np.sin(S) * np.cos(np.radians(np.asarray(az) - np.asarray(aspect))))


def post_dates():
    t = pd.read_csv(EVENT_TABLE)
    out = {}
    for _, r in t.iterrows():
        parts = str(r['post_image']).split('/')
        out[r['District']] = {'used': parts[0], 'all': parts, 'event_key': r['event_key']}
        if len(parts) > 1:
            ASSUMPTIONS.append(f'A2: {r["District"]} lists post-image dates {r["post_image"]} (Table 2); '
                               f'the first ({parts[0]}) is used.')
    return out


def footprint_centroids(pos, fps):
    """Lowest-index footprint of the point's own District that contains it; centroid in EPSG:32648 -> lon/lat."""
    to_utm = pyproj.Transformer.from_crs('EPSG:4326', 'EPSG:32648', always_xy=True).transform
    to_wgs = pyproj.Transformer.from_crs('EPSG:32648', 'EPSG:4326', always_xy=True)
    fps_utm = fps.to_crs('EPSG:32648')
    cent = {i: to_wgs.transform(g.centroid.x, g.centroid.y) for i, g in fps_utm.geometry.items()}
    pts = gpd.GeoSeries(gpd.points_from_xy(pos['lon'], pos['lat']), crs=4326)
    fid, nmulti = np.full(len(pos), -1), 0
    for i, (dist, pt) in enumerate(zip(pos['district'].to_numpy(), pts)):
        cand = [j for j in fps.index[fps['District'] == dist] if fps.geometry[j].contains(pt)]
        if len(cand) > 1:
            nmulti += 1
        if cand:
            fid[i] = min(cand)
    if (fid < 0).any():
        raise SystemExit(f'STOP: {(fid < 0).sum()} positives lie in no footprint of their own District')
    lon = np.array([cent[j][0] for j in fid])
    lat = np.array([cent[j][1] for j in fid])
    return fid, lon, lat, nmulti


def elevation_window(e, area_wgs):
    if e == ev.SELECTED:
        z = np.load(TERRAIN_2018, allow_pickle=False)
        return {k: z[k] for k in z.files}, TERRAIN_2018.as_posix()
    ee.Initialize(project=fx.EE_PROJECT)
    tproj = ee.Image(fx.SRTM).projection().atScale(fx.TERRAIN_SCALE_M).getInfo()
    tt = tproj['transform']
    ref = np.load(TERRAIN_2018, allow_pickle=False)
    off = (float(ref['x0']) - tt[2]) / tt[0]
    assert tt[0] == float(ref['s']) and abs(off - round(off)) < 1e-6, 'SRTM grid differs from the part 2 window grid'
    win = p2.ee_window(fx.terrain_image().select('elevation'), tproj['crs'], tt[0], tt[2], tt[5],
                       area_wgs.bounds, ELEV_2017)
    return win, ELEV_2017.as_posix()


def a2_event(e, d, dates, fps, manifest):
    tr = ev.subset(d['df'], '1:1')
    area = gpd.read_file(manifest['events'][e]['study_area']['path']).geometry.iloc[0]
    win, src = elevation_window(e, area)
    E, s, x0, y0 = win['elevation'], float(win['s']), float(win['x0']), float(win['y0'])
    col = np.floor((tr['lon'].to_numpy() - x0) / s).astype(int)
    row = np.floor((y0 - tr['lat'].to_numpy()) / s).astype(int)
    assert (row >= 1).all() and (col >= 1).all() and (row < E.shape[0] - 1).all() and (col < E.shape[1] - 1).all()
    slope_r, aspect_r = horn(E, s, y0, row, col)
    pos = tr[tr['label'] == 1]
    fid, clon, clat, nmulti = footprint_centroids(pos, fps)
    dused = pos['district'].map(lambda x: dates[x]['used'])
    az, el = noaa_sun(pd.to_datetime(dused + ' ' + SUN_UTC, utc=True), clat, clon)
    alt = pos['district'].map(lambda x: dates[x]['all'][1] if len(dates[x]['all']) > 1 else None)
    alt_diff = None
    if alt.notna().any():
        m = alt.notna().to_numpy()
        az2, el2 = noaa_sun(pd.to_datetime(alt[m] + ' ' + SUN_UTC, utc=True), clat[m], clon[m])
        alt_diff = {'max_abs_azimuth_diff_deg': float(np.max(pc.circ_dist(az2, az[m]))),
                    'max_abs_elevation_diff_deg': float(np.max(np.abs(el2 - el[m])))}
    spread = float(np.max(pc.circ_dist(az, np.median(az))))
    assert spread < 90, 'positive azimuths straddle a wide range; plain median not valid'
    med_az, med_el = float(np.median(az)), float(np.median(el))
    AZ = np.full(len(tr), med_az)
    EL = np.full(len(tr), med_el)
    ip = np.flatnonzero(tr['label'].to_numpy() == 1)
    AZ[ip], EL[ip] = az, el
    hs = hillshade(slope_r, aspect_r, AZ, EL)
    hs_ds = hillshade(tr['slope'].to_numpy(float), tr['aspect'].to_numpy(float), AZ, EL)
    y = tr['label'].to_numpy()
    s20 = tr['slope'].to_numpy(float) >= SLOPE_A2
    aucs = [{'event': e, 'scope': '(i) all points', 'n_pos': int(y.sum()), 'n_neg': int((y == 0).sum()),
             'auc_hillshade': float(roc_auc_score(y, hs))},
            {'event': e, 'scope': '(ii) slope >= 20', 'n_pos': int(y[s20].sum()), 'n_neg': int((y[s20] == 0).sum()),
             'auc_hillshade': float(roc_auc_score(y[s20], hs[s20]))}]
    fid_all = np.full(len(tr), -1)
    fid_all[ip] = fid
    pts = pd.DataFrame({'event': e, 'point_id': tr['point_id'], 'label': y, 'district': tr['district'],
                        'slope_dataset': tr['slope'], 'aspect_dataset': tr['aspect'], 'slope_horn': slope_r,
                        'aspect_horn': aspect_r, 'footprint_id': fid_all, 'sun_azimuth': AZ, 'sun_elevation': EL,
                        'hillshade': hs, 'hillshade_from_dataset_slope_aspect': hs_ds})
    per_d = (pts[pts['label'] == 1].groupby('district')
             .agg(post_date=('district', lambda x: dates[x.iloc[0]]['used']), n=('point_id', 'size'),
                  median_azimuth=('sun_azimuth', 'median'), median_elevation=('sun_elevation', 'median'))
             .reset_index().assign(event=e))
    meta = {'elevation_source': src, 'median_azimuth_deg': med_az, 'median_elevation_deg': med_el,
            'n_positives_multi_footprint': nmulti, 'second_date_sensitivity': alt_diff,
            'spearman_hs_raster_vs_dataset_slope_aspect': float(spearmanr(hs, hs_ds).statistic),
            'horn_vs_dataset_slope_median_abs_diff': float(np.median(np.abs(slope_r - tr['slope'].to_numpy(float)))),
            'horn_vs_dataset_aspect_median_circ_diff_slope_ge5': float(np.median(pc.circ_dist(
                aspect_r, tr['aspect'].to_numpy(float))[tr['slope'].to_numpy(float) >= SLOPE_A1]))}
    return pts, pd.DataFrame(aucs), per_d, meta


# ---------------------------------------------------------------- A3

def with_sincos(df):
    df = df.copy()
    df['aspect_sin'] = np.sin(np.radians(df['aspect'].astype(float)))
    df['aspect_cos'] = np.cos(np.radians(df['aspect'].astype(float)))
    return df


def a3_cv(data):
    p1 = pd.read_csv(ev.OUT_DIR / 'lsa2_4_cv_runs.csv')
    p1 = p1[(p1['block'] == 'primary_13km') & (p1['ratio'] == '1:1') & (p1['model'] == 'ExtraTrees')]
    rows = []
    for e in ev.EVENTS:
        d = data[e]
        df = with_sincos(ev.subset(d['df'], '1:1'))
        groups = ev.assign_spatial_blocks(df, lon_col='lon', lat_col='lat', block_size_m=pc.BLOCK_M).to_numpy()
        y = df['label'].to_numpy()
        folds = ev.make_spatial_folds(y, groups, seeds=ev.SPATIAL_CV_SEEDS, n_splits=ev.N_SPLITS)
        print(f'A3 CV {e}', flush=True)
        for seed in ev.SPATIAL_CV_SEEDS:
            for k in range(ev.N_SPLITS):
                tr, va = folds[(seed, k)]
                if len(np.unique(y[va])) < 2 or len(np.unique(y[tr])) < 2:
                    rows.append({'event': e, 'seed': seed, 'fold': k, 'status': 'SINGLE_CLASS_EXCLUDED', 'roc_auc': np.nan})
                    continue
                m = ev.make_pipeline('ExtraTrees', seed, A3_RAW, d['categories']).fit(df[A3_RAW].iloc[tr], y[tr])
                p = m.predict_proba(df[A3_RAW].iloc[va])[:, 1]
                rows.append({'event': e, 'seed': seed, 'fold': k, 'status': 'VALID', 'roc_auc': float(roc_auc_score(y[va], p))})
    runs = pd.DataFrame(rows).merge(p1[['event', 'seed', 'fold', 'roc_auc']].rename(columns={'roc_auc': 'roc_auc_part1'}),
                                    on=['event', 'seed', 'fold'], how='left')
    assert runs['roc_auc_part1'].notna().all() and len(runs) == 50, 'A3 runs do not align with part 1'
    runs['paired_diff'] = runs['roc_auc'] - runs['roc_auc_part1']
    summ = []
    for e, g in runs.groupby('event', sort=False):
        v = g[g['status'] == 'VALID']
        summ.append({'event': e, 'n_valid_runs': len(v), 'roc_auc_mean_sincos': v['roc_auc'].mean(),
                     'roc_auc_sd_sincos': v['roc_auc'].std(ddof=1), 'roc_auc_mean_part1': g['roc_auc_part1'].mean(),
                     'part1_baseline_reported': PART1_AUC[e], 'paired_diff_mean': v['paired_diff'].mean(),
                     'paired_diff_sd': v['paired_diff'].std(ddof=1)})
    return runs, pd.DataFrame(summ)


def a3_fit_shap(data):
    pc.SENS_DIR.mkdir(parents=True, exist_ok=True)
    tabs, entries = [], {}
    for e in ev.EVENTS:
        d = data[e]
        tr = ev.subset(d['df'], '1:1')
        X = chk.encode(tr, A3_NUMERIC, CAT, d['categories'])
        ref = ev.make_pipeline('ExtraTrees', 17, A3_RAW, d['categories']).named_steps['encode'].fit_transform(
            with_sincos(tr)[A3_RAW])
        assert np.array_equal(X.to_numpy(), ref), f'{e}: A3 encoding differs from the part 1 pipeline'
        y = tr['label'].to_numpy()
        m = ev.make_locked_extra_trees(17).fit(X, y)
        path = pc.SENS_DIR / f'lsa_v2_sens_et_aspect_sincos_{e}.joblib'
        joblib.dump(m, path)
        print(f'A3 SHAP {e}', flush=True)
        vals = shap.TreeExplainer(m)(X).values
        vals = vals[:, :, 1] if vals.ndim == 3 else vals
        cols = list(X.columns)
        agg = {f: vals[:, cols.index(f)] for f in ['elevation', 'slope', 'roughness', 'clay', 'gamma',
                                                   'dist_to_river', 'dist_to_road']}
        agg['aspect'] = vals[:, cols.index('aspect_sin')] + vals[:, cols.index('aspect_cos')]
        agg[CAT] = vals[:, [i for i, c in enumerate(cols) if c.startswith(CAT + '_')]].sum(axis=1)
        tab = pd.DataFrame({'feature': list(agg), 'mean_abs_shap': [np.abs(v).mean() for v in agg.values()]})
        tab['event'] = e
        tab['rank'] = tab['mean_abs_shap'].rank(ascending=False, method='min').astype(int)
        tabs.append(tab.sort_values('rank'))
        ph, _ = p2.pred_hash(path, X)
        entries[f'aspect_sincos_{e}'] = {
            'role': 'diagnostic only (post-hoc 2 A3); never replaces the primary model',
            'path': path.as_posix(), 'sha256': pc_sha(path),
            'training_dataset': {'path': d['path'], 'sha256': d['sha256'], 'rows': 'ratio_set == "1:1"'},
            'n_pos': int(y.sum()), 'n_neg': int((y == 0).sum()),
            'feature_names_in_': list(m.feature_names_in_), 'n_features_in_': int(m.n_features_in_),
            'n_features_in_expected': 16,
            'encoding': {'numeric_ordered': A3_NUMERIC,
                         'derived': {'aspect_sin': 'sin(radians(aspect))', 'aspect_cos': 'cos(radians(aspect))'}},
            'one_hot': {'feature': CAT, 'categories': d['categories'], 'other_column': f'{CAT}_other',
                        'rule': 'S2; classes not in the list -> other'},
            'estimator': 'sklearn.ensemble.ExtraTreesClassifier', 'params': m.get_params(),
            'threshold_method': 'none (no map or threshold is produced from this model)',
            'training_prediction_sha256': ph,
            'training_prediction_hash_method': 'sha256 of predict_proba(X_train)[:, 1] as little-endian float64, n_jobs=1'}
    return pd.concat(tabs, ignore_index=True), entries


def pc_sha(path):
    return p2.sha256(path)


def write_manifest(path, entries, plan_hash):
    mm = {'milestone': 'lsa2_4 post-hoc 2', 'generated_utc': pc.now(), 'git_head': pc.git_head(),
          'plan': f'{pc.PLAN_PATH.as_posix()} ({plan_hash})', 'provenance': 'HISTORICAL_EVENT',
          'note': 'Sensitivity/diagnostic models. Experimental prototype; not field-validated; no operational use.',
          'models': entries}
    pc.write_json(path, mm)
    pc.ART_SENS_DIR.mkdir(parents=True, exist_ok=True)
    pc.write_json(pc.ART_SENS_DIR / path.name, mm)
    r = subprocess.run([sys.executable, str(pc.HERE / 'check_lsa2_4_posthoc2_model_match.py'), str(path)],
                       capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


# ---------------------------------------------------------------- rules and report

def rules(a1, a2m, a2auc, a3shap):
    fav = {e: set(a1[(a1['event'] == e) & a1['favoured']]['sector']) for e in ev.EVENTS}
    per = {}
    for e in ev.EVENTS:
        med = a2m[e]['median_azimuth_deg']
        cen = a1[(a1['event'] == e) & a1['favoured']]['sector_centre_deg'].to_numpy()
        within = bool(len(cen) and (pc.circ_dist(cen, med) <= 45).all())
        auc2 = float(a2auc[(a2auc['event'] == e) & (a2auc['scope'] == '(ii) slope >= 20')]['auc_hillshade'].iloc[0])
        rank = int(a3shap[(a3shap['event'] == e) & (a3shap['feature'] == 'aspect')]['rank'].iloc[0])
        per[e] = {'favoured_sectors': sorted(fav[e], key=SECTORS.index), 'median_illumination_azimuth': med,
                  'favoured_all_within_45_of_azimuth': within, 'hillshade_auc_ii': auc2,
                  'ILLUMINATION_CONSISTENT': bool(within and auc2 >= AUC_MIN),
                  'a3_aspect_rank': rank, 'ENCODING_ARTIFACT_CONTRIBUTES': bool(rank >= 4)}
    overall = {'ILLUMINATION_CONSISTENT': all(per[e]['ILLUMINATION_CONSISTENT'] for e in ev.EVENTS),
               'EVENT_SPECIFIC': bool(not (fav[ev.SELECTED] & fav[ev.REPLICATION]) and (fav[ev.SELECTED] | fav[ev.REPLICATION])),
               'ENCODING_ARTIFACT_CONTRIBUTES': all(per[e]['ENCODING_ARTIFACT_CONTRIBUTES'] for e in ev.EVENTS)}
    overall['UNRESOLVED'] = not any(overall.values())
    overall['fired'] = [k for k, v in overall.items() if v and k != 'fired']
    return {'per_event': per, 'overall': overall}


def report(res, a1, a2auc, a2d, a3s, a3shap, match_out):
    L = ['# lsa2_4 post-hoc 2, part A: aspect diagnosis (POST-HOC)', '',
         f'Date: {res["generated_utc"][:10]}. Plan: `{pc.PLAN_PATH.as_posix()}` ({res["plan_commit"][:7]}), committed '
         'before running. Diagnostics only: Gate A (0.7843), part 1, post-hoc 1 and part 2 are unchanged; the A3 '
         'models never replace the primary model. Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.', '',
         '## A1. SHAP(aspect) by sector (final part 2 models, own 1:1 data, slope ≥ 5°)', '']
    cc = res['a1']['convention_check']
    L += [f'Part 2 SHAP arrays reused: {"yes" if not any(c["recomputed"] for c in res["a1"]["shap_checks"].values()) else "no (recomputed)"}. '
          f'Aspect convention: Horn aspect clockwise from north vs EE aspect band, median circular |diff| '
          f'{cc["median_circular_abs_diff_deg"]["clockwise_from_north"]:.1f}° (counterclockwise from N: '
          f'{cc["median_circular_abs_diff_deg"]["counterclockwise_from_north"]:.1f}°; from E: '
          f'{cc["median_circular_abs_diff_deg"]["counterclockwise_from_east"]:.1f}°; {cc["n_pixels_compared"]:,} pixels) '
          f'→ **{"confirmed" if cc["confirmed"] else "NOT confirmed"}**. CI: 2000 block-bootstrap reps, 13 km blocks.', '',
          '| Event | Sector | n_pos | n_neg | Mean SHAP(aspect) | 95% CI | Freq. ratio | Favoured |', '|---|---|---|---|---|---|---|---|']
    for _, r in a1.iterrows():
        L.append(f'| {r["event"]} | {r["sector"]} | {r["n_pos"]} | {r["n_neg"]} | {r["mean_shap_aspect"]:+.4f} | '
                 f'[{r["ci95_lo"]:+.4f}, {r["ci95_hi"]:+.4f}] | {r["freq_ratio"]:.2f} | {"yes" if r["favoured"] else ""} |')
    L += ['', 'Blocks in scope: ' + '; '.join(f'{e}: {m["n_blocks"]} ({m["n_points_scope"]} points)'
                                            for e, m in res['a1']['scope'].items()) + '.', '',
          '## A2. Illumination check', '',
          'Sun at 10:30 UTC+7 on the footprint District\'s post-image date (Table 2), at the footprint centroid (NOAA). '
          'Hillshade from Horn slope/aspect on the part 2 SRTM grid; negatives take the event median geometry.', '',
          '| Event | Median sun azimuth | Median sun elevation | AUC hillshade (i) all | AUC (ii) slope ≥ 20° |',
          '|---|---|---|---|---|']
    for e in ev.EVENTS:
        m = res['a2'][e]
        a = a2auc[a2auc['event'] == e].set_index('scope')['auc_hillshade']
        L.append(f'| {e} | {m["median_azimuth_deg"]:.1f}° | {m["median_elevation_deg"]:.1f}° | {a["(i) all points"]:.3f} | '
                 f'{a["(ii) slope >= 20"]:.3f} |')
    L += ['', 'Per District: ' + '; '.join(f'{r.district} ({r.event}) post {r.post_date}, n {r.n}, azimuth '
                                          f'{r.median_azimuth:.1f}°' for r in a2d.itertuples()) + '.', '',
          '## A3. Aspect as (sin, cos): diagnostic only', '',
          '| Event | CV ROC-AUC sin/cos (mean ± sd) | Part 1 baseline | Paired Δ vs part 1 | Aspect rank (mean abs SHAP) |',
          '|---|---|---|---|---|']
    for _, r in a3s.iterrows():
        rk = res['rules']['per_event'][r['event']]['a3_aspect_rank']
        L.append(f'| {r["event"]} | {r["roc_auc_mean_sincos"]:.3f} ± {r["roc_auc_sd_sincos"]:.3f} | '
                 f'{r["roc_auc_mean_part1"]:.3f} | {r["paired_diff_mean"]:+.3f} ± {r["paired_diff_sd"]:.3f} | {rk} of 9 |')
    L += ['', 'A3 SHAP ranks: ' + '; '.join(
        f'{e}: ' + ', '.join(f'{r.feature} {r.mean_abs_shap:.3f}' for r in a3shap[a3shap['event'] == e].itertuples())
        for e in ev.EVENTS) + '.', '', '## Interpretation rules (fixed in the plan)', '']
    for e, r in res['rules']['per_event'].items():
        L.append(f'- **{e}:** favoured sectors {r["favoured_sectors"] or "none"}; all within ±45° of '
                 f'{r["median_illumination_azimuth"]:.1f}°: {r["favoured_all_within_45_of_azimuth"]}; AUC (ii) '
                 f'{r["hillshade_auc_ii"]:.3f}. ILLUMINATION_CONSISTENT: {r["ILLUMINATION_CONSISTENT"]}. '
                 f'A3 aspect rank {r["a3_aspect_rank"]} → ENCODING_ARTIFACT_CONTRIBUTES: {r["ENCODING_ARTIFACT_CONTRIBUTES"]}.')
    o = res['rules']['overall']
    L.append(f'- **Overall fired:** {", ".join(o["fired"])}.')
    if o['ILLUMINATION_CONSISTENT']:
        L.append('  Write-up: "consistent with detection bias in optical mapping; cannot be separated from a physical cause."')
    if o['EVENT_SPECIFIC']:
        L.append('  Write-up: aspect effects differ by event.')
    L += ['', '## Assumptions and checks', ''] + [f'- {a}' for a in res['assumptions']]
    L += ['', 'Model artifacts (invariant 7): `models/lsa/v2/sensitivity/`, manifest mirrored to `artifacts/models/sensitivity/`. '
          'Match check:', '', '```', match_out, '```', '',
          'Disk: ' + '; '.join(f'{d["stage"]} C {d["C_free_GB"]} GB / D {d["D_free_GB"]} GB' for d in res['disk']), '']
    return '\n'.join(L)


def main():
    t0 = time.perf_counter()
    disk = [pc.disk_log('start')]
    wd = pc.Watchdog(SCRIPT).start()
    plan_hash = pc.plan_commit()
    pc.OUT_DIR.mkdir(parents=True, exist_ok=True)
    pc.DATA_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(ev.MANIFEST_PATH.read_text(encoding='utf-8'))
    data = ev.load_datasets(manifest)
    ASSUMPTIONS.extend([
        'A2: Amatya Footprint.shp has no dates; each footprint takes the Table 2 post-image date of its District '
        '(one District per footprint), from the lsa2_2 transcription.',
        'A2: nominal 10:30 UTC+7 acquisition time (actual scene times not available); NOAA algorithm (pvlib not installed), '
        'elevation without refraction.',
        'A2: "part 2 30 m elevation raster" = the SRTM elevation band on part 2\'s download grid (1 arc-second, EPSG:4326); '
        '2017-10-10 downloaded on the same grid.',
        'A2: negatives take the median sun azimuth/elevation of their event\'s positives.'])

    # A1
    print('A1', flush=True)
    terr = np.load(TERRAIN_2018, allow_pickle=False)
    terr = {k: terr[k] for k in terr.files}
    conv = convention_check(terr, ev.subset(data[ev.SELECTED]['df'], '1:1'))
    print(json.dumps(conv), flush=True)
    a1_rows, a1_scope, shap_checks = [], {}, {}
    if not conv['confirmed']:
        pc.write_json(pc.OUT_DIR / f'{P}aspect_STOP_A1.json', {'status': 'STOP A1: aspect convention not confirmed',
                                                               'convention_check': conv})
        raise SystemExit('STOP A1: aspect convention not confirmed; write a deviation note before continuing')
    for e in ev.EVENTS:
        model = joblib.load(p2.MODEL_DIR / f'lsa_v2_et_{e}.joblib')
        tr, sa, c = load_shap(e, data[e], model)
        shap_checks[e] = c
        tab, meta = a1_event(e, tr, sa)
        a1_rows.append(tab)
        a1_scope[e] = meta
    a1 = pd.concat(a1_rows, ignore_index=True)
    del terr
    disk.append(pc.disk_log('after A1'))

    # A2
    print('A2', flush=True)
    dates = post_dates()
    fps = gpd.read_file(FOOTPRINTS)
    a2_pts, a2_auc, a2_d, a2m = [], [], [], {}
    for e in ev.EVENTS:
        pts, auc, per_d, meta = a2_event(e, data[e], dates, fps, manifest)
        a2_pts.append(pts)
        a2_auc.append(auc)
        a2_d.append(per_d)
        a2m[e] = meta
        if meta['n_positives_multi_footprint']:
            ASSUMPTIONS.append(f'A2: {meta["n_positives_multi_footprint"]} positives of {e} lie in more than one own-District '
                               'footprint; the lowest-index footprint is used.')
        if meta['second_date_sensitivity']:
            s = meta['second_date_sensitivity']
            ASSUMPTIONS.append(f'A2 ({e}): using the second listed date changes the sun azimuth by at most '
                               f'{s["max_abs_azimuth_diff_deg"]:.2f}° and elevation by {s["max_abs_elevation_diff_deg"]:.2f}°.')
    a2_pts, a2_auc, a2_d = (pd.concat(x, ignore_index=True) for x in (a2_pts, a2_auc, a2_d))
    disk.append(pc.disk_log('after A2'))

    # A3
    print('A3', flush=True)
    a3_runs, a3_summ = a3_cv(data)
    a3_shap, entries = a3_fit_shap(data)
    rc, match_out = write_manifest(A3_MANIFEST, entries, plan_hash)
    print(match_out, flush=True)
    if rc != 0:
        raise SystemExit('STOP: A3 model match check failed')
    disk.append(pc.disk_log('after A3'))

    res = {'milestone': 'lsa2_4 post-hoc 2, part A', 'status': 'POST-HOC', 'generated_utc': pc.now(),
           'plan': pc.PLAN_PATH.as_posix(), 'plan_commit': plan_hash, 'git_head': pc.git_head(),
           'a1': {'convention_check': conv, 'shap_checks': shap_checks, 'scope': a1_scope,
                  'bootstrap': {'reps': pc.BOOT_REPS, 'seed': pc.BOOT_SEED, 'block_m': pc.BLOCK_M}},
           'a2': a2m, 'a2_auc': a2_auc.to_dict('records'),
           'a3': {'cv_summary': a3_summ.to_dict('records'), 'shap_mean_abs': a3_shap.to_dict('records'),
                  'manifest': A3_MANIFEST.as_posix(), 'match_check_returncode': rc},
           'assumptions': ASSUMPTIONS}
    res['rules'] = rules(a1, a2m, a2_auc, a3_shap)
    pc.write_parquet(pc.OUT_DIR / f'{P}a1_sectors.parquet', a1, plan_hash)
    pc.write_parquet(pc.OUT_DIR / f'{P}a2_points.parquet', a2_pts, plan_hash)
    pc.write_parquet(pc.OUT_DIR / f'{P}a2_auc.parquet', a2_auc, plan_hash)
    pc.write_parquet(pc.OUT_DIR / f'{P}a2_districts.parquet', a2_d, plan_hash)
    pc.write_parquet(pc.OUT_DIR / f'{P}a3_cv_runs.parquet', a3_runs, plan_hash)
    pc.write_parquet(pc.OUT_DIR / f'{P}a3_cv_summary.parquet', a3_summ, plan_hash)
    pc.write_parquet(pc.OUT_DIR / f'{P}a3_shap_mean_abs.parquet', a3_shap, plan_hash)
    pc.write_text(pc.OUT_DIR / f'{P}aspect_model_match_check.txt', f'plan_commit: {plan_hash}\n' + match_out + '\n')
    env = ev.environment()
    env['packages'] |= {'shap': shap.__version__, 'earthengine-api': ee.__version__, 'joblib': joblib.__version__}
    env['temp_dirs'] = {k: pc.os.environ[k] for k in ('TMP', 'TEMP', 'JOBLIB_TEMP_FOLDER')}
    env['plan_commit'] = plan_hash
    pc.write_json(pc.OUT_DIR / f'{P}aspect_environment.json', env)
    disk.append(pc.disk_log('end'))
    res['disk'] = disk
    res['runtime_s'] = round(time.perf_counter() - t0, 1)
    pc.write_json(pc.OUT_DIR / f'{P}aspect_result.json', res)
    text = report(res, a1, a2_auc, a2_d, a3_summ, a3_shap, match_out)
    pc.write_text(pc.OUT_DIR / f'{P}aspect_report.md', text)
    pc.write_text(pc.REPORTS_DIR / f'{P}aspect_report.md', text)
    names = sorted(p.name for p in pc.OUT_DIR.glob(f'{P}*') if p.is_file()
                   and p.name.startswith(tuple(f'{P}{k}' for k in ('a1_', 'a2_', 'a3_', 'aspect_')))
                   and 'STOP' not in p.name and p.name != f'{P}aspect_artifact_manifest.parquet')
    man = pd.DataFrame([{'path': (pc.OUT_DIR / n).as_posix(), 'sha256': p2.sha256(pc.OUT_DIR / n),
                         'bytes': (pc.OUT_DIR / n).stat().st_size, 'plan_commit': plan_hash} for n in names]
                       + [{'path': p.as_posix(), 'sha256': p2.sha256(p), 'bytes': p.stat().st_size, 'plan_commit': plan_hash}
                          for p in sorted(pc.SENS_DIR.glob('lsa_v2_sens_*aspect_sincos*'))])
    pc.write_parquet(pc.OUT_DIR / f'{P}aspect_artifact_manifest.parquet', man, plan_hash)
    pc.mirror(names + [f'{P}aspect_artifact_manifest.parquet'])
    wd.stop()
    print(text)


if __name__ == '__main__':
    main()
