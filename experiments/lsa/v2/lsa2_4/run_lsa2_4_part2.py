"""lsa2_4 part 2: final model, susceptibility map (percentile classes), SHAP.

Run from the repo root after run_lsa2_4_evaluation.py:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_4/run_lsa2_4_part2.py

Plan (committed before running): artifacts/decisions/lsa2_4_part2_plan.md (a68261f); pre-registration
sections 5 and 7 (16e0958). No tuning, no new features. Experimental prototype; no operational claim.

Feature rasters are downloaded on the grids the lsa2_3 samples were drawn on (reduceRegions without crs
uses the first band's projection at the requested scale): SRTM projection at 30 m for terrain and soil,
LC100 native EPSG:3857 100 m for land cover. Each 30 m EPSG:32648 map pixel takes the value of the raster
pixel containing its centre; distances are computed at the pixel centre to the lsa2_3 line layers.
The raster check at the 2018 training points is gating (STOP before any prediction).
Implementation note: map pixels with a missing EE value (nodata) are masked like water and counted.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# A system-wide PROJ_LIB (e.g. PostGIS) can shadow rasterio's bundled proj.db; use the bundled one.
_proj = Path(importlib.util.find_spec('rasterio').origin).parent / 'proj_data'
if _proj.is_dir():
    os.environ['PROJ_LIB'] = os.environ['PROJ_DATA'] = str(_proj)

import ee  # noqa: E402
import geopandas as gpd  # noqa: E402
import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pyproj  # noqa: E402
import rasterio  # noqa: E402
import shap  # noqa: E402
import shapely  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from rasterio.transform import from_origin  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402
from shapely.geometry import shape  # noqa: E402
from shapely.ops import transform as shp_transform  # noqa: E402
from sklearn.metrics import average_precision_score, roc_auc_score  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HERE = Path(__file__).resolve().parent
ev = _load('ev', HERE / 'run_lsa2_4_evaluation.py')
fx = _load('fx', HERE.parent / 'lsa2_3' / 'run_lsa2_3_feature_extraction.py')

P = 'lsa2_4_part2_'
OUT_DIR = ev.OUT_DIR
DATA_DIR = Path('data/lsa2_4')
MODEL_DIR = Path('models/lsa/v2')
MIRROR_DIR = Path('artifacts/results/lsa2_4')
ART_MODELS = Path('artifacts/models')
UTM = 'EPSG:32648'
PIX = 30
SEED = 17
TILE = 512
NODATA = -9999.0
EE_FEATS = ['elevation', 'slope', 'aspect', 'roughness', 'clay', 'gamma']
NUMERIC = ['elevation', 'slope', 'aspect', 'roughness', 'clay', 'gamma', 'dist_to_river', 'dist_to_road']
CAT = 'landcover_2015'
WATER = 80
QS = [0.05, 0.10, 0.20, 0.50]
CLASS_LABELS = ['Top 5%', '5–10%', '10–20%', '20–50%', 'Bottom 50%']
CLASS_COLORS = ['#7f0000', '#d7301f', '#fc8d59', '#fdd49e', '#f2f2f2']
MAX_MIRROR_TIF = 20 * 1024 * 1024
GATE_TOL = 0.01


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pred_hash(model, X):
    m = joblib.load(model) if isinstance(model, (str, Path)) else model
    m.set_params(n_jobs=1)  # fixed summation order for a byte-exact hash
    p = m.predict_proba(X)[:, 1].astype('<f8')
    return hashlib.sha256(p.tobytes()).hexdigest(), p


def encode(df, categories):
    """Numeric features in manifest order, then S2 one-hot (same order as the part 1 pipeline)."""
    out = df[NUMERIC].astype(float).reset_index(drop=True).copy()
    lc = df[CAT].astype(int).reset_index(drop=True)
    for c in categories:
        out[f'{CAT}_{int(c)}'] = (lc == int(c)).astype(float)
    out[f'{CAT}_other'] = (~lc.isin([int(c) for c in categories])).astype(float)
    return out


# ---------------------------------------------------------------- EE rasters on the sampling grids

def ee_window(image, crs, s, x0, y0, bounds, cache):
    """Download image (double, nodata unmasked) on grid (crs, pixel s, origin x0,y0) covering bounds."""
    if cache.exists():
        z = np.load(cache, allow_pickle=False)
        return {k: z[k] for k in z.files}
    minx, miny, maxx, maxy = bounds
    c0, c1 = int(np.floor((minx - x0) / s)) - 2, int(np.floor((maxx - x0) / s)) + 3
    r0, r1 = int(np.floor((y0 - maxy) / s)) - 2, int(np.floor((y0 - miny) / s)) + 3
    w, h = c1 - c0, r1 - r0
    bands = image.bandNames().getInfo()
    arr = {b: np.full((h, w), np.nan) for b in bands}
    img = image.toDouble().unmask(NODATA, False)
    for rr in range(0, h, TILE):
        for cc in range(0, w, TILE):
            th, tw = min(TILE, h - rr), min(TILE, w - cc)
            req = {'expression': img, 'fileFormat': 'NUMPY_NDARRAY',
                   'grid': {'dimensions': {'width': tw, 'height': th},
                            'affineTransform': {'scaleX': s, 'shearX': 0, 'translateX': x0 + (c0 + cc) * s,
                                                'shearY': 0, 'scaleY': -s, 'translateY': y0 - (r0 + rr) * s},
                            'crsCode': crs}}
            for attempt in range(3):
                try:
                    tile = ee.data.computePixels(req)
                    break
                except Exception as exc:  # retried, then raised
                    if attempt == 2:
                        raise
                    print(f'retry tile {rr},{cc}: {exc}', flush=True)
                    time.sleep(5)
            for b in bands:
                v = tile[b].astype(float)
                v[v == NODATA] = np.nan
                arr[b][rr:rr + th, cc:cc + tw] = v
        print(f'  {cache.name}: rows {rr + th}/{h}', flush=True)
    meta = {'crs': np.array(crs), 's': np.array(s), 'x0': np.array(x0 + c0 * s), 'y0': np.array(y0 - r0 * s)}
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, **arr, **meta)
    return arr | meta


def lookup(win, band, x, y):
    s, x0, y0 = float(win['s']), float(win['x0']), float(win['y0'])
    col = np.floor((np.asarray(x) - x0) / s).astype(int)
    row = np.floor((y0 - np.asarray(y)) / s).astype(int)
    a = win[band]
    assert (col >= 0).all() and (row >= 0).all() and (col < a.shape[1]).all() and (row < a.shape[0]).all()
    return a[row, col]


class Lines:
    def __init__(self, lines_wgs):
        to_utm = pyproj.Transformer.from_crs('EPSG:4326', UTM, always_xy=True).transform
        self.tree = shapely.STRtree([shp_transform(to_utm, g) for g in lines_wgs])

    def dist(self, x, y, chunk=400_000):
        out = np.empty(len(x))
        for i in range(0, len(x), chunk):
            pts = shapely.points(np.column_stack([x[i:i + chunk], y[i:i + chunk]]))
            idx, d = self.tree.query_nearest(pts, return_distance=True, all_matches=False)
            out[i + idx[0]] = d
        return out


class FeatureSource:
    """EE rasters on the sampling grids + distances, evaluated at arbitrary EPSG:32648 locations."""

    def __init__(self, terr, lc, roads, rivers):
        self.terr, self.lc, self.roads, self.rivers = terr, lc, roads, rivers
        self.to_wgs = pyproj.Transformer.from_crs(UTM, 'EPSG:4326', always_xy=True)
        self.wgs_to_merc = pyproj.Transformer.from_crs('EPSG:4326', 'EPSG:3857', always_xy=True)

    def at(self, x, y, lon=None, lat=None):
        """Sample points pass their stored lon/lat (as sent to EE); map pixels derive lon/lat from x/y."""
        if lon is None:
            lon, lat = self.to_wgs.transform(x, y)
        mx, my = self.wgs_to_merc.transform(lon, lat)
        df = pd.DataFrame({f: lookup(self.terr, f, lon, lat) for f in EE_FEATS})
        df[CAT] = lookup(self.lc, 'discrete_classification', mx, my)
        df['dist_to_river'] = self.rivers.dist(np.asarray(x, float), np.asarray(y, float))
        df['dist_to_road'] = self.roads.dist(np.asarray(x, float), np.asarray(y, float))
        return df


# ---------------------------------------------------------------- checks

def raster_check(src, train):
    """Gating: features at the training points (EE features at the point, distances at the containing 30 m pixel)."""
    x, y = train['x'].to_numpy(), train['y'].to_numpy()
    cx, cy = (np.floor(x / PIX) + 0.5) * PIX, (np.floor(y / PIX) + 0.5) * PIX
    at_pt = src.at(x, y, lon=train['lon'].to_numpy(), lat=train['lat'].to_numpy())
    at_px = src.at(cx, cy)
    sampled = at_pt.copy()
    sampled[['dist_to_river', 'dist_to_road']] = at_px[['dist_to_river', 'dist_to_road']]
    rows = []
    for f in NUMERIC:
        ref = train[f].to_numpy(float)
        rng = float(ref.max() - ref.min())
        d = np.abs(sampled[f].to_numpy() - ref)
        dm = np.abs(at_px[f].to_numpy() - ref)
        rows.append({'feature': f, 'kind': 'continuous', 'range': rng, 'max_abs_diff': float(np.nanmax(d)),
                     'max_abs_diff_pct_of_range': 100 * float(np.nanmax(d)) / rng, 'n_nan': int(np.isnan(d).sum()),
                     'fail': bool(np.isnan(d).any() or np.nanmax(d) > GATE_TOL * rng),
                     'mapgrid_median_abs_diff': float(np.nanmedian(dm)),
                     'mapgrid_p95_abs_diff': float(np.nanpercentile(dm, 95)), 'mapgrid_max_abs_diff': float(np.nanmax(dm))})
    mism = float((sampled[CAT].to_numpy() != train[CAT].to_numpy()).mean())
    mism_px = float((at_px[CAT].to_numpy() != train[CAT].to_numpy()).mean())
    rows.append({'feature': CAT, 'kind': 'categorical', 'share_points_differing': mism,
                 'fail': bool(mism > GATE_TOL), 'mapgrid_share_points_differing': mism_px})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- map

def map_grid(area_utm):
    minx, miny, maxx, maxy = area_utm.bounds
    gx0, gy1 = np.floor(minx / PIX) * PIX, np.ceil(maxy / PIX) * PIX
    W, H = int(np.ceil((maxx - gx0) / PIX)), int(np.ceil((gy1 - miny) / PIX))
    cx = gx0 + (np.arange(W) + 0.5) * PIX
    cy = gy1 - (np.arange(H) + 0.5) * PIX
    XX, YY = np.meshgrid(cx, cy)
    shapely.prepare(area_utm)
    inside = shapely.contains_xy(area_utm, XX, YY)
    return {'gx0': gx0, 'gy1': gy1, 'W': W, 'H': H, 'XX': XX, 'YY': YY, 'inside': inside}


def thresholds(scores):
    t = {q: float(np.quantile(scores, 1 - q, method='higher')) for q in QS}
    area = {q: float((scores >= t[q]).mean()) for q in QS}
    return t, area


def classify(score, t):
    cls = np.zeros(score.shape, dtype=np.uint8)
    ok = np.isfinite(score)
    s = score[ok]
    c = np.full(s.shape, 5, dtype=np.uint8)
    c[s >= t[0.50]] = 4
    c[s >= t[0.20]] = 3
    c[s >= t[0.10]] = 2
    c[s >= t[0.05]] = 1
    cls[ok] = c
    return cls


def capture(score_grid, t, grid, pos):
    col = np.floor((pos['x'].to_numpy() - grid['gx0']) / PIX).astype(int)
    row = np.floor((grid['gy1'] - pos['y'].to_numpy()) / PIX).astype(int)
    inb = (col >= 0) & (row >= 0) & (col < grid['W']) & (row < grid['H'])
    s = np.full(len(pos), np.nan)
    s[inb] = score_grid[row[inb], col[inb]]
    return {'n_positives': len(pos), 'n_on_masked_or_outside': int((~np.isfinite(s)).sum()),
            **{f'capture_top{int(q * 100)}': float(np.nansum(s >= t[q]) / len(pos)) for q in [0.10, 0.20]}}


def write_tif(path, arr, grid, dtype, nodata):
    with rasterio.open(path, 'w', driver='GTiff', height=grid['H'], width=grid['W'], count=1, dtype=dtype,
                       crs=UTM, transform=from_origin(grid['gx0'], grid['gy1'], PIX, PIX), nodata=nodata,
                       compress='deflate', predictor=2 if dtype == 'float32' else 1, tiled=True) as dst:
        dst.write(arr.astype(dtype), 1)


def plot_map(cls, grid, area_utm, path, dpi):
    ext = [grid['gx0'] / 1000, (grid['gx0'] + grid['W'] * PIX) / 1000,
           (grid['gy1'] - grid['H'] * PIX) / 1000, grid['gy1'] / 1000]
    img = np.ma.masked_equal(cls, 0)
    fig, ax = plt.subplots(figsize=(9, 8))
    ax.imshow(img, cmap=ListedColormap(CLASS_COLORS), vmin=1, vmax=5, extent=ext, interpolation='nearest')
    for g in getattr(area_utm, 'geoms', [area_utm]):
        xs, ys = g.exterior.xy
        ax.plot(np.asarray(xs) / 1000, np.asarray(ys) / 1000, color='k', lw=0.6)
    ax.legend(handles=[Patch(color=c, label=l) for c, l in zip(CLASS_COLORS, CLASS_LABELS)],
              title='Pixel percentile (study area)', loc='lower left', fontsize=8, title_fontsize=8, framealpha=0.9)
    ax.set_xlabel('Easting (km, EPSG:32648)')
    ax.set_ylabel('Northing (km)')
    ax.set_title('LSA v2 relative susceptibility classes, 2018-06-23 study area\n'
                 'ExtraTrees (2018-06-23 model); research prototype, not a hazard map', fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)


# ---------------------------------------------------------------- SHAP and conditional CV

def shap_event(model, X, event):
    expl = shap.TreeExplainer(model)(X)
    vals = expl.values[:, :, 1] if expl.values.ndim == 3 else expl.values
    cols = list(X.columns)
    lc_idx = [i for i, c in enumerate(cols) if c.startswith(CAT + '_')]
    agg = pd.DataFrame({f: vals[:, cols.index(f)] for f in NUMERIC})
    agg[CAT] = vals[:, lc_idx].sum(axis=1)
    order = fx.FEATURES
    mean_abs = agg[order].abs().mean().rename('mean_abs_shap').reset_index().rename(columns={'index': 'feature'})
    mean_abs['event'] = event
    mean_abs['rank'] = mean_abs['mean_abs_shap'].rank(ascending=False, method='min').astype(int)
    e1 = shap.Explanation(values=vals, base_values=np.asarray(expl.base_values).reshape(len(X), -1)[:, -1],
                          data=X.to_numpy(), feature_names=cols)
    plt.figure()
    shap.plots.beeswarm(e1, max_display=len(cols), show=False)
    plt.title(f'SHAP (class 1), ExtraTrees final model {event}, own 1:1 data', fontsize=9)
    plt.tight_layout()
    plt.savefig(OUT_DIR / f'{P}shap_beeswarm_{event}.png', dpi=150)
    plt.close('all')
    return mean_abs.sort_values('rank'), pd.DataFrame(vals, columns=cols)


def cv_all_minus_road(data):
    p1 = pd.read_csv(OUT_DIR / 'lsa2_4_cv_runs.csv')
    p1 = p1[(p1['block'] == 'primary_13km') & (p1['ratio'] == '1:1') & (p1['model'] == 'ExtraTrees')]
    rows = []
    for e in ev.EVENTS:
        d = data[e]
        df = ev.subset(d['df'], '1:1')
        groups = ev.assign_spatial_blocks(df, lon_col='lon', lat_col='lat', block_size_m=13000).to_numpy()
        y = df['label'].to_numpy()
        folds = ev.make_spatial_folds(y, groups)
        for name, feats in [('full', d['features']), ('all_minus_road', [f for f in d['features'] if f != 'dist_to_road'])]:
            for seed in ev.SPATIAL_CV_SEEDS:
                for k in range(ev.N_SPLITS):
                    tr, va = folds[(seed, k)]
                    m = ev.make_pipeline('ExtraTrees', seed, feats, d['categories']).fit(df[feats].iloc[tr], y[tr])
                    p = m.predict_proba(df[feats].iloc[va])[:, 1]
                    rows.append({'event': e, 'feature_set': name, 'seed': seed, 'fold': k,
                                 'roc_auc': roc_auc_score(y[va], p), 'pr_auc': average_precision_score(y[va], p)})
    runs = pd.DataFrame(rows)
    chk = runs[runs['feature_set'] == 'full'].merge(p1, on=['event', 'seed', 'fold'], suffixes=('', '_p1'))
    assert len(chk) == 50 and np.allclose(chk['roc_auc'], chk['roc_auc_p1'], rtol=0, atol=1e-12)
    wide = runs.pivot_table(index=['event', 'seed', 'fold'], columns='feature_set', values='roc_auc')
    summ = []
    for e in ev.EVENTS:
        w = wide.loc[e]
        diff = w['all_minus_road'] - w['full']
        summ.append({'event': e, 'full_mean': w['full'].mean(), 'full_sd': w['full'].std(ddof=1),
                     'all_minus_road_mean': w['all_minus_road'].mean(), 'all_minus_road_sd': w['all_minus_road'].std(ddof=1),
                     'paired_diff_mean': diff.mean(), 'paired_diff_sd': diff.std(ddof=1), 'n_pairs': len(diff)})
    return runs, pd.DataFrame(summ)


# ---------------------------------------------------------------- report

def report(res, chk, shap_tab, rho, match_out, rasters):
    ms = res['map']
    thr = pd.DataFrame(res['thresholds'])
    cap = {r['variant'][:3]: r for r in res['capture_rates']}
    L = ['# lsa2_4 part 2 report: final model, susceptibility map, SHAP', '',
         f'Date: {res["generated_utc"][:10]}. Plan: `artifacts/decisions/lsa2_4_part2_plan.md` (a68261f); '
         'pre-registration sections 5 and 7 (16e0958). Gate A 0.7843 (ACCEPT) unchanged. Experimental prototype; '
         'the map ranks pixels relative to each other and is not a hazard map or a probability of failure. '
         'Labels: `HISTORICAL_EVENT`.', '',
         '## Raster check (gating): PASS' if res['raster_check']['pass'] else '## Raster check: FAIL', '',
         'Features re-sampled from the downloaded rasters at the 2298 training points (1:1) vs the dataset. '
         'EE features: the sampling grids (SRTM projection at 30 m; LC100 EPSG:3857 100 m). Distances: '
         'containing 30 m EPSG:32648 pixel. Limit: max |diff| ≤ 1% of range; land cover ≤ 1% of points. '
         'Last column (non-gating): value of the 30 m map pixel containing the point.', '',
         '| Feature | Max abs diff | % of range | Map pixel: median / p95 abs diff |', '|---|---|---|---|']
    for _, r in chk.iterrows():
        if r['kind'] == 'continuous':
            L.append(f'| {r["feature"]} | {r["max_abs_diff"]:.4g} | {r["max_abs_diff_pct_of_range"]:.3f}% | '
                     f'{r["mapgrid_median_abs_diff"]:.3g} / {r["mapgrid_p95_abs_diff"]:.3g} |')
        else:
            L.append(f'| {r["feature"]} | {100 * r["share_points_differing"]:.2f}% of points differ | — | '
                     f'{100 * r["mapgrid_share_points_differing"]:.2f}% of points |')
    L += ['', '## Final model and map', '',
          'ExtraTrees `LOCKED_ET_PARAMS`, random_state 17, fit on all 1:1 rows of 2018-06-23 (1149 + 1149), '
          f'{res["n_features_in"]} encoded columns. Map: 30 m EPSG:32648 grid, '
          f'{ms["n_pixels_in_study_area"]:,} pixels in the study area, {ms["n_masked_water_class80"]:,} masked as '
          f'water (class 80), {ms["n_masked_nodata"]:,} masked for missing source data, {ms["n_valid_pixels"]:,} scored. '
          'Classes by pixel percentile; ties (discrete ET scores) make realised areas differ slightly from nominal.', '',
          '| Top q | Threshold score (2018 model) | Realised area | Threshold (2017 model on 2018 raster) | Realised area |',
          '|---|---|---|---|---|']
    for q in QS:
        a = thr[(thr['model'] == ev.SELECTED) & (thr['top_q'] == q)].iloc[0]
        b = thr[(thr['model'] == ev.REPLICATION) & (thr['top_q'] == q)].iloc[0]
        L.append(f'| {int(q * 100)}% | {a["threshold_score"]:.3f} | {100 * a["realised_area_share"]:.1f}% | '
                 f'{b["threshold_score"]:.3f} | {100 * b["realised_area_share"]:.1f}% |')
    L += ['', '## Capture rates (share of the 1149 2018-06-23 positives in the top class)', '',
          '| Variant | Top 10% | Top 20% | Positives on masked pixels |', '|---|---|---|---|']
    for k in ['(a)', '(b)']:
        r = cap[k]
        L.append(f'| {r["variant"]} — **{r["label"]}** | {100 * r["capture_top10"]:.1f}% '
                 f'(area {100 * r["area_top10"]:.1f}%) | {100 * r["capture_top20"]:.1f}% (area {100 * r["area_top20"]:.1f}%) | '
                 f'{r["n_on_masked_or_outside"]} |')
    L += ['', 'Only (b) is used in text. Caveats for (b): the 2017-10-10 model was trained in other districts, so '
          'spatial and event transfer are confounded; OSM completeness differs (C1: 0.878 vs 0.565). '
          'Post-hoc (20338ec): in 2017-10-10 location alone matches the full model in CV (main RQ2 caveat).', '',
          '## SHAP (TreeExplainer, class 1, each model on its own 1:1 data; one-hot summed into landcover_2015)', '',
          '| Rank | 2018-06-23 | mean abs SHAP | 2017-10-10 | mean abs SHAP |', '|---|---|---|---|---|']
    t18 = shap_tab[shap_tab['event'] == ev.SELECTED].sort_values('mean_abs_shap', ascending=False).reset_index()
    t17 = shap_tab[shap_tab['event'] == ev.REPLICATION].sort_values('mean_abs_shap', ascending=False).reset_index()
    for i in range(len(t18)):
        L.append(f'| {i + 1} | {t18.loc[i, "feature"]} | {t18.loc[i, "mean_abs_shap"]:.4f} | '
                 f'{t17.loc[i, "feature"]} | {t17.loc[i, "mean_abs_shap"]:.4f} |')
    cond = res['conditional_all_minus_road']
    L += ['', f'Rank agreement between events: Spearman ρ = {rho.statistic:.3f} (p = {rho.pvalue:.3f}, 9 features). '
          'SHAP explains the fitted models, not causal drivers.', '',
          f'Conditional all_minus_road: top feature {cond["top_feature"]}; '
          + ('**fired**.' if cond['fired'] else '**not fired** (dist_to_road is not the top feature in either event); not run.')]
    if cond['fired']:
        L += ['', '| Event | Full ROC-AUC | all_minus_road | Paired Δ (mean ± sd) |', '|---|---|---|---|']
        for r in cond['summary']:
            L.append(f'| {r["event"]} | {r["full_mean"]:.3f} ± {r["full_sd"]:.3f} | {r["all_minus_road_mean"]:.3f} ± '
                     f'{r["all_minus_road_sd"]:.3f} | {r["paired_diff_mean"]:+.3f} ± {r["paired_diff_sd"]:.3f} |')
    big = [f'{Path(v["path"]).name} ({v["bytes"] / 1e6:.1f} MB, SHA256 `{v["sha256"][:12]}…`)'
           for r in rasters.values() for v in r.values() if v['bytes'] > MAX_MIRROR_TIF]
    L += ['', '## Model artifacts (invariant 7)', '',
          'Models `models/lsa/v2/lsa_v2_et_<event>.joblib`, manifest `models/lsa/v2/lsa_v2_manifest.json` '
          '(mirrored to `artifacts/models/`). Match check output:', '', '```', match_out, '```', '']
    if big:
        L += ['GeoTIFFs not mirrored (> 20 MB): ' + '; '.join(big) + '.', '']
    return '\n'.join(L)


# ---------------------------------------------------------------- main

def main():
    t0 = time.perf_counter()
    for d in (OUT_DIR, DATA_DIR, MODEL_DIR, MIRROR_DIR, ART_MODELS):
        d.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(ev.MANIFEST_PATH.read_text(encoding='utf-8'))
    data = ev.load_datasets(manifest)  # SHA256 check, STOP on mismatch
    m18 = manifest['events'][ev.SELECTED]
    area_path = Path(m18['study_area']['path'])
    if sha256(area_path) != m18['study_area']['sha256']:
        sys.exit(f'STOP: study area hash mismatch {area_path}')
    area_wgs = gpd.read_file(area_path).geometry.iloc[0]
    area_utm = gpd.GeoSeries([area_wgs], crs=4326).to_crs(UTM).iloc[0]

    # line layers (same as lsa2_3)
    line_bbox = fx.buffered_bbox(area_wgs)
    assert np.allclose(line_bbox, m18['line_bbox_wgs84'], atol=1e-9), 'buffered bbox differs from lsa2_3'
    riv_path = Path(m18['rivers']['path'])
    if sha256(riv_path) != m18['rivers']['sha256']:
        sys.exit(f'STOP: rivers hash mismatch {riv_path}')
    rivers = [shape(f['geometry']) for f in json.loads(riv_path.read_text(encoding='utf-8'))['features']]
    print('reading roads', flush=True)
    roads_gdf = fx.read_roads(line_bbox)
    assert len(roads_gdf) == m18['roads']['n_ways'], f'{len(roads_gdf)} road ways != {m18["roads"]["n_ways"]}'

    # EE rasters on the sampling grids
    ee.Initialize(project=fx.EE_PROJECT)
    tproj = ee.Image(fx.SRTM).projection().atScale(fx.TERRAIN_SCALE_M).getInfo()
    lproj = ee.Image(fx.LC).select('discrete_classification').projection().atScale(fx.LC_SCALE_M).getInfo()
    tt, lt = tproj['transform'], lproj['transform']
    assert tt[0] == -tt[4] and lt[0] == -lt[4]
    bw = area_wgs.bounds
    mb = gpd.GeoSeries([area_wgs], crs=4326).to_crs('EPSG:3857').total_bounds
    print('downloading EE rasters', flush=True)
    terr = ee_window(fx.terrain_image(), tproj['crs'], tt[0], tt[2], tt[5], bw, DATA_DIR / 'lsa2_4_terrain_2018-06-23.npz')
    lc = ee_window(ee.Image(fx.LC).select('discrete_classification'), lproj['crs'], lt[0], lt[2], lt[5],
                   tuple(mb), DATA_DIR / 'lsa2_4_landcover_2018-06-23.npz')
    src = FeatureSource(terr, lc, Lines(list(roads_gdf.geometry.values)), Lines(rivers))

    # gating raster check
    train18 = ev.subset(data[ev.SELECTED]['df'], '1:1')
    chk = raster_check(src, train18)
    ev.write_csv(OUT_DIR / f'{P}raster_check.csv', chk)
    print(chk.to_string(), flush=True)
    result = {'milestone': 'lsa2_4 part 2', 'plan': 'artifacts/decisions/lsa2_4_part2_plan.md (a68261f)',
              'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
              'raster_check': {'pass': not bool(chk['fail'].any()), 'table': chk.to_dict('records'),
                               'grids': {'terrain_soil': tproj, 'landcover': lproj}}}
    if chk['fail'].any():
        ev.write_json(OUT_DIR / f'{P}result.json', result | {'status': 'STOP: raster check failed'})
        sys.exit('STOP: raster check failed; no prediction made')

    # final models (DataFrame fit -> feature_names_in_)
    models, Xtr = {}, {}
    for e in ev.EVENTS:
        d = data[e]
        tr = ev.subset(d['df'], '1:1')
        X = encode(tr, d['categories'])
        ref = ev.make_pipeline('ExtraTrees', SEED, d['features'], d['categories']).named_steps['encode'].fit_transform(tr[d['features']])
        assert np.array_equal(X.to_numpy(), ref), f'{e}: encoding differs from the part 1 pipeline'
        m = ev.make_locked_extra_trees(SEED).fit(X, tr['label'].to_numpy())
        path = MODEL_DIR / f'lsa_v2_et_{e}.joblib'
        joblib.dump(m, path)
        models[e], Xtr[e] = m, X

    # map features and scores
    print('building map features', flush=True)
    grid = map_grid(area_utm)
    ins = grid['inside']
    feats = src.at(grid['XX'][ins], grid['YY'][ins])
    nan_px = feats[fx.FEATURES].isna().any(axis=1).to_numpy()
    water_px = (feats[CAT].to_numpy() == WATER)
    valid = ~nan_px & ~water_px
    maps = {}
    for e in ev.EVENTS:
        sc = np.full(int(ins.sum()), np.nan)
        Xm = encode(feats[valid], data[e]['categories'])
        sc[valid] = models[e].predict_proba(Xm)[:, 1]
        g = np.full((grid['H'], grid['W']), np.nan, dtype=np.float32)
        g[ins] = sc
        t, area = thresholds(sc[valid])
        maps[e] = {'score': g, 't': t, 'area': area, 'cls': classify(g, t)}
    pos18 = data[ev.SELECTED]['df'].query('label == 1')
    cap_a = capture(maps[ev.SELECTED]['score'], maps[ev.SELECTED]['t'], grid, pos18)
    cap_b = capture(maps[ev.REPLICATION]['score'], maps[ev.REPLICATION]['t'], grid, pos18)

    rasters = {}
    for e, tag in [(ev.SELECTED, 'final'), (ev.REPLICATION, 'exploratory_2017model')]:
        sp = OUT_DIR / f'{P}score_{tag}_on_2018-06-23.tif'
        cp = OUT_DIR / f'{P}classes_{tag}_on_2018-06-23.tif'
        write_tif(sp, maps[e]['score'], grid, 'float32', np.nan)
        write_tif(cp, maps[e]['cls'], grid, 'uint8', 0)
        rasters[e] = {'score_tif': {'path': sp.as_posix(), 'sha256': sha256(sp), 'bytes': sp.stat().st_size},
                      'class_tif': {'path': cp.as_posix(), 'sha256': sha256(cp), 'bytes': cp.stat().st_size}}
    plot_map(maps[ev.SELECTED]['cls'], grid, area_utm, OUT_DIR / f'{P}map_2018-06-23.png', dpi=200)
    plot_map(maps[ev.SELECTED]['cls'], grid, area_utm, OUT_DIR / f'{P}map_2018-06-23_small.png', dpi=60)

    thr_rows, cap_rows = [], []
    for e in ev.EVENTS:
        for q in QS:
            thr_rows.append({'model': e, 'map': '2018-06-23 study area', 'top_q': q, 'threshold_score': maps[e]['t'][q],
                             'realised_area_share': maps[e]['area'][q]})
    cap_rows.append({'variant': '(a) in-sample: 2018 model, 2018 positives', 'label': 'INFLATED - not for claims', **cap_a,
                     'area_top10': maps[ev.SELECTED]['area'][0.10], 'area_top20': maps[ev.SELECTED]['area'][0.20]})
    cap_rows.append({'variant': '(b) out-of-event: 2017 model on 2018 raster, 2018 positives', 'label': 'used in text',
                     **cap_b, 'area_top10': maps[ev.REPLICATION]['area'][0.10],
                     'area_top20': maps[ev.REPLICATION]['area'][0.20]})
    ev.write_csv(OUT_DIR / f'{P}thresholds.csv', pd.DataFrame(thr_rows))
    ev.write_csv(OUT_DIR / f'{P}capture_rates.csv', pd.DataFrame(cap_rows))
    map_stats = {'grid': {'crs': UTM, 'pixel_m': PIX, 'origin_x': grid['gx0'], 'origin_y_top': grid['gy1'],
                          'width': grid['W'], 'height': grid['H']},
                 'n_pixels_in_study_area': int(ins.sum()), 'n_masked_water_class80': int(water_px.sum()),
                 'n_masked_nodata': int((nan_px & ~water_px).sum()), 'n_valid_pixels': int(valid.sum())}

    # model manifest + match check
    head = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    mm = {'milestone': 'lsa2_4 part 2', 'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
          'git_head': head, 'plan': 'artifacts/decisions/lsa2_4_part2_plan.md (a68261f)',
          'preregistration': 'artifacts/decisions/lsa2_3_preregistration.md (16e0958) sections 5, 7',
          'provenance': 'HISTORICAL_EVENT', 'note': 'Experimental prototype; not field-validated; no operational use.',
          'models': {}}
    for e in ev.EVENTS:
        path = MODEL_DIR / f'lsa_v2_et_{e}.joblib'
        ph, _ = pred_hash(path, Xtr[e])
        tr = ev.subset(data[e]['df'], '1:1')
        mm['models'][e] = {
            'role': 'final (primary)' if e == ev.SELECTED else 'exploratory (SHAP comparison, capture rate b)',
            'path': path.as_posix(), 'sha256': sha256(path),
            'training_dataset': {'path': data[e]['path'], 'sha256': data[e]['sha256'], 'rows': 'ratio_set == "1:1"'},
            'n_pos': int(tr['label'].sum()), 'n_neg': int((tr['label'] == 0).sum()),
            'feature_names_in_': list(models[e].feature_names_in_), 'n_features_in_': int(models[e].n_features_in_),
            'raw_features_ordered': data[e]['features'],
            'one_hot': {'feature': CAT, 'categories': data[e]['categories'], 'other_column': f'{CAT}_other',
                        'rule': 'S2; classes not in the list -> other'},
            'estimator': 'sklearn.ensemble.ExtraTreesClassifier',
            'params': {k: v for k, v in models[e].get_params().items()},
            'threshold_method': 'np.quantile(study-area pixel scores, 1 - q, method="higher"); top q if score >= t_q '
                                '(pre-registration section 7; no F1 optimisation)',
            'thresholds_on_2018_study_area': {f'top_{int(q * 100)}pct': maps[e]['t'][q] for q in QS},
            'realised_area_share': {f'top_{int(q * 100)}pct': maps[e]['area'][q] for q in QS},
            'map_rasters': rasters[e],
            'training_prediction_sha256': ph,
            'training_prediction_hash_method': 'sha256 of predict_proba(X_train)[:, 1] as little-endian float64, n_jobs=1'}
    mpath = MODEL_DIR / 'lsa_v2_manifest.json'
    ev.write_json(mpath, mm)
    ev.write_json(ART_MODELS / 'lsa_v2_manifest.json', mm)
    mc = subprocess.run([sys.executable, str(HERE / 'check_lsa2_4_model_match.py')], capture_output=True, text=True)
    match_out = (mc.stdout + mc.stderr).strip()
    ev.write_text(OUT_DIR / f'{P}model_match_check.txt', match_out + '\n')
    print(match_out, flush=True)
    if mc.returncode != 0:
        sys.exit('STOP: model match check failed')

    # SHAP
    print('SHAP', flush=True)
    shap_tabs = []
    for e in ev.EVENTS:
        tab, raw = shap_event(models[e], Xtr[e], e)
        shap_tabs.append(tab)
        raw.to_parquet(OUT_DIR / f'{P}shap_values_{e}.parquet', index=False)
    shap_tab = pd.concat(shap_tabs, ignore_index=True)
    ev.write_csv(OUT_DIR / f'{P}shap_mean_abs.csv', shap_tab)
    wide = shap_tab.pivot(index='feature', columns='event', values='mean_abs_shap')
    rho = spearmanr(wide[ev.SELECTED], wide[ev.REPLICATION])
    top = {e: shap_tab[shap_tab['event'] == e].sort_values('rank').iloc[0]['feature'] for e in ev.EVENTS}
    fired = any(f == 'dist_to_road' for f in top.values())
    cond = {'rule': 'if dist_to_road has the highest mean |SHAP| in either event, run all_minus_road (Gate A CV)',
            'top_feature': top, 'fired': fired}
    if fired:
        print('conditional all_minus_road CV', flush=True)
        runs, summ = cv_all_minus_road(data)
        ev.write_csv(OUT_DIR / f'{P}all_minus_road_runs.csv', runs)
        ev.write_csv(OUT_DIR / f'{P}all_minus_road_summary.csv', summ)
        cond['summary'] = summ.to_dict('records')

    result |= {'status': 'COMPLETE', 'map': map_stats, 'n_features_in': int(models[ev.SELECTED].n_features_in_),
               'thresholds': thr_rows, 'capture_rates': cap_rows,
               'shap': {'mean_abs': shap_tab.to_dict('records'), 'spearman_rho': float(rho.statistic),
                        'spearman_p': float(rho.pvalue), 'n_features': int(len(wide))},
               'conditional_all_minus_road': cond, 'model_manifest': {'path': mpath.as_posix(), 'sha256': sha256(mpath)},
               'model_match_check': {'returncode': mc.returncode, 'output': match_out},
               'runtime_s': round(time.perf_counter() - t0, 1)}
    ev.write_json(OUT_DIR / f'{P}result.json', result)
    env = ev.environment()
    env['packages'] |= {'shap': shap.__version__, 'rasterio': rasterio.__version__,
                        'earthengine-api': ee.__version__, 'joblib': joblib.__version__}
    ev.write_json(OUT_DIR / f'{P}environment.json', env)
    text = report(result, chk, shap_tab, rho, match_out, rasters)
    ev.write_text(OUT_DIR / f'{P}report.md', text)
    rows = [{'path': p.as_posix(), 'sha256': sha256(p), 'bytes': p.stat().st_size}
            for p in sorted(OUT_DIR.glob(f'{P}*')) if p.name != f'{P}artifact_manifest.csv']
    rows += [{'path': p.as_posix(), 'sha256': sha256(p), 'bytes': p.stat().st_size}
             for p in sorted(MODEL_DIR.glob('lsa_v2_*'))]
    ev.write_csv(OUT_DIR / f'{P}artifact_manifest.csv', pd.DataFrame(rows))

    # mirrors: report, SHAP tables, model manifest, downsampled PNG (+ GeoTIFFs only if <= 20 MB)
    mirror = [f'{P}report.md', f'{P}shap_mean_abs.csv', f'{P}capture_rates.csv', f'{P}thresholds.csv',
              f'{P}raster_check.csv', f'{P}model_match_check.txt', f'{P}result.json', f'{P}environment.json',
              f'{P}artifact_manifest.csv', f'{P}map_2018-06-23_small.png', 'lsa2_4_part2_plan.md']
    mirror += [f'{P}shap_beeswarm_{e}.png' for e in ev.EVENTS]
    if fired:
        mirror += [f'{P}all_minus_road_summary.csv']
    mirror += [Path(r[k]['path']).name for r in rasters.values() for k in r if r[k]['bytes'] <= MAX_MIRROR_TIF]
    for name in mirror:
        shutil.copyfile(OUT_DIR / name, MIRROR_DIR / name)
    shutil.copyfile(mpath, MIRROR_DIR / mpath.name)
    print(json.dumps({k: result[k] for k in ['map', 'thresholds', 'capture_rates', 'conditional_all_minus_road']},
                     indent=1, default=str))
    print(shap_tab.to_string(), f'\nspearman {rho.statistic:.3f} p={rho.pvalue:.4f}')


if __name__ == '__main__':
    main()
