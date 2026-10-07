"""lsa2_8: Yen Bai province susceptibility map from the lsa2_7 ExtraTrees (13 km TRAIN).

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_8/run_lsa2_8_yenbai_map.py

Plan (committed and pushed before running): artifacts/decisions/lsa2_8_plan.md. One model, no tuning, no new
feature, no new AUC. The map ranks pixels inside the province; it is not a hazard map, not a probability of
failure and not for warning. Experimental prototype; no operational claim. Labels: HISTORICAL_EVENT.

Reused unchanged (imported): lsa2_7 script as a module (yenbai_polygon, make_model, capture_rows, blocks, n_eff),
and through it lsa2_4 part 1 / part 2, lsa2_3 feature extraction and posthoc2_common.
Copied with source noted: the lsa2_7 split lines (inside its main()) and the EE grid lookup of lsa2_5 rasters().
Deviations: artifacts/decisions/lsa2_8_deviations.md.
"""
import os

TMP_DIR = r'D:\claude_tmp\lsa2_8'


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
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


l7 = _load('l7', HERE.parent / 'lsa2_7' / 'run_lsa2_7_yenbai_transfer.py')
_set_tmp()  # the loaded modules set their own temp dirs; restore lsa2_8's
pc, p2, ev, fx = l7.pc, l7.p2, l7.ev, l7.fx

import ee  # noqa: E402
import geopandas as gpd  # noqa: E402
import joblib  # noqa: E402
import matplotlib  # noqa: E402
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402
import shapely  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from rasterio.features import rasterize  # noqa: E402
from rasterio.transform import from_origin  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402
from shapely.geometry import shape  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

P = 'lsa2_8_'
OUT = Path('results/lsa2_8')
DATA = Path('data/lsa2_8')
MIRROR = Path('artifacts/results/lsa2_8')
PLAN = Path('artifacts/decisions/lsa2_8_plan.md')
DIST_PATH = Path('artifacts/decisions/lsa2_8_yenbai_districts_gaul2015.geojson')
DIST_SHA_PATH = Path(str(DIST_PATH) + '.sha256')
GAUL2 = 'FAO/GAUL/2015/level2'
MODEL_PATH = p2.MODEL_DIR / 'lsa_v2_et_yenbai_lsa2_8.joblib'
MODEL_MANIFEST = p2.MODEL_DIR / 'lsa_v2_yenbai_lsa2_8_manifest.json'
L7_COUNTS = Path('artifacts/results/lsa2_7/lsa2_7_split_counts.csv')
L7_METRICS = Path('artifacts/results/lsa2_7/lsa2_7_tt_metrics.csv')
L7_COMMIT = '8c8d498'
E18, E17 = l7.E18, l7.E17
BUFFER_KM = 13
SEED = 17
QS = [0.10, 0.20]
N_SUB = 3            # terrain download: 3 x 3 sub-windows (plan R4)
CHUNK = 250_000
MAX_MIRROR_TIF = 50 * 1024 * 1024
NUMERIC = p2.NUMERIC
CLASS_COLORS = ['#7f0000', '#fc8d59', '#f2f2f2']
CLASS_LABELS = ['Top 10% of valid province area', '10–20%', 'Remaining 80%']
C_OUT = '#0072B2'
pc.PLAN_PATH, pc.OUT_DIR, pc.P = PLAN, OUT, P


# ---------------------------------------------------------------- districts (rule 7, plan R10)

def districts(yb_utm):
    if not DIST_PATH.exists():
        fc = (ee.FeatureCollection(GAUL2).filter(ee.Filter.eq('ADM0_NAME', 'Viet Nam'))
              .filter(ee.Filter.eq('ADM1_NAME', 'Yen Bai')))
        feats = fc.getInfo()['features']
        out = []
        for f in sorted(feats, key=lambda f: f['properties']['ADM2_NAME']):
            g = l7._polygons_only(f['geometry'])
            out.append({'type': 'Feature',
                        'properties': {k: f['properties'].get(k) for k in ('ADM0_NAME', 'ADM1_NAME', 'ADM2_NAME', 'ADM2_CODE')},
                        'geometry': shapely.geometry.mapping(g)})
        ev.write_text(DIST_PATH, json.dumps({'type': 'FeatureCollection', 'source': GAUL2, 'crs_note': 'EPSG:4326',
                                             'features': out}) + '\n')
        ev.write_text(DIST_SHA_PATH, f'{ev.sha256(DIST_PATH)}  {DIST_PATH.name}\n')
    digest = ev.sha256(DIST_PATH)
    if digest != DIST_SHA_PATH.read_text(encoding='utf-8').split()[0]:
        raise SystemExit(f'STOP: SHA256 mismatch for {DIST_PATH}')
    feats = json.loads(DIST_PATH.read_text(encoding='utf-8'))['features']
    g = gpd.GeoDataFrame({'district': [f['properties']['ADM2_NAME'] for f in feats]},
                         geometry=[shape(f['geometry']) for f in feats], crs=4326).to_crs(p2.UTM)
    g['geometry'] = [x if x.is_valid else shapely.make_valid(x) for x in g.geometry]
    assert g['district'].is_unique and len(g) > 0
    return g.reset_index(drop=True), {'path': DIST_PATH.as_posix(), 'sha256': digest, 'n_districts': len(g),
                                      'names': g['district'].tolist(),
                                      'union_area_km2': float(g.geometry.union_all().area / 1e6),
                                      'province_area_km2': float(yb_utm.area / 1e6)}


# ---------------------------------------------------------------- rasters (rule 3, plan R4, R5)

def tiled_window(image, crs, s, x0, y0, bounds, stem):
    """p2.ee_window on N_SUB x N_SUB sub-windows (own cache each), pasted on their common pixel grid."""
    xs, ys = np.linspace(bounds[0], bounds[2], N_SUB + 1), np.linspace(bounds[1], bounds[3], N_SUB + 1)
    caches = []
    for r in range(N_SUB):
        for c in range(N_SUB):
            cache = DATA / f'{stem}_r{r}c{c}.npz'
            w = p2.ee_window(image, crs, s, x0, y0, (xs[c], ys[r], xs[c + 1], ys[r + 1]), cache)
            del w
            caches.append(cache)
    meta = []
    for cache in caches:
        z = np.load(cache, allow_pickle=False)
        bands = [k for k in z.files if k not in ('crs', 's', 'x0', 'y0')]
        meta.append((cache, float(z['x0']), float(z['y0']), z[bands[0]].shape, bands, float(z['s']), str(z['crs'])))
    s0, crs0, bands = meta[0][5], meta[0][6], meta[0][4]
    assert all(m[5] == s0 and m[6] == crs0 and m[4] == bands for m in meta)
    gx0, gy0 = min(m[1] for m in meta), max(m[2] for m in meta)
    off = [(int(round((m[1] - gx0) / s0)), int(round((gy0 - m[2]) / s0))) for m in meta]
    for m, (c0, r0) in zip(meta, off):  # sub-windows must sit on the same global pixel grid
        assert abs((m[1] - gx0) / s0 - c0) < 1e-6 and abs((gy0 - m[2]) / s0 - r0) < 1e-6, 'sub-windows not aligned'
    W = max(c0 + m[3][1] for m, (c0, r0) in zip(meta, off))
    H = max(r0 + m[3][0] for m, (c0, r0) in zip(meta, off))
    # deviation D1: the pasted array is a disk-backed float64 .npy on D: (same values), not held in RAM
    out = {}
    for b in bands:
        out[b] = np.lib.format.open_memmap(DATA / f'{stem}_mosaic_{b}.npy', mode='w+', dtype='<f8', shape=(H, W))
        out[b][:] = np.nan
    filled = np.zeros((H, W), bool)
    n_overlap = 0
    for m, (c0, r0) in zip(meta, off):
        z = np.load(m[0], allow_pickle=False)
        h, w = m[3]
        ov = filled[r0:r0 + h, c0:c0 + w].copy()
        n_overlap += int(ov.sum())
        for b in bands:
            a = z[b]
            assert np.array_equal(out[b][r0:r0 + h, c0:c0 + w][ov], a[ov], equal_nan=True), f'overlap differs: {m[0].name} {b}'
            out[b][r0:r0 + h, c0:c0 + w] = a
        filled[r0:r0 + h, c0:c0 + w] = True
    assert filled.all(), 'sub-windows leave a gap'
    for b in bands:
        out[b].flush()
    info = {'n_sub_windows': len(caches), 'shape': [H, W], 'n_overlap_pixels_checked_identical': n_overlap,
            'mosaic': 'float64 numpy memmap per band in data/lsa2_8 (deviation D1)',
            'caches': [{'path': c.as_posix(), 'sha256': ev.sha256(c)} for c in caches]}
    return out | {'crs': np.array(crs0), 's': np.array(s0), 'x0': np.array(gx0), 'y0': np.array(gy0)}, info


def rasters(yb_wgs):
    """EE grids as lsa2_5 rasters() (SRTM projection at 30 m; LC100 native EPSG:3857 100 m)."""
    tproj = ee.Image(fx.SRTM).projection().atScale(fx.TERRAIN_SCALE_M).getInfo()
    lproj = ee.Image(fx.LC).select('discrete_classification').projection().atScale(fx.LC_SCALE_M).getInfo()
    tt, lt = tproj['transform'], lproj['transform']
    assert tt[0] == -tt[4] and lt[0] == -lt[4]
    mb = gpd.GeoSeries([yb_wgs], crs=4326).to_crs('EPSG:3857').total_bounds
    terr, tinfo = tiled_window(fx.terrain_image(), tproj['crs'], tt[0], tt[2], tt[5], yb_wgs.bounds, f'{P}terrain')
    lc_cache = DATA / f'{P}landcover.npz'
    lc = p2.ee_window(ee.Image(fx.LC).select('discrete_classification'), lproj['crs'], lt[0], lt[2], lt[5], tuple(mb), lc_cache)
    return terr, lc, {'grids': {'terrain_soil': tproj, 'landcover': lproj}, 'terrain': tinfo,
                      'landcover_cache': {'path': lc_cache.as_posix(), 'sha256': ev.sha256(lc_cache)}}


def lines(yb_wgs):
    line_bbox = fx.buffered_bbox(yb_wgs)
    riv_path = DATA / 'lsa2_3_rivers_yenbai.geojson'  # name fixed by fx.fetch_rivers
    if riv_path.exists():
        rivers = [shape(f['geometry']) for f in json.loads(riv_path.read_text(encoding='utf-8'))['features']]
        riv_meta = {'asset': fx.RIVERS, 'n_reaches': len(rivers), 'bbox_wgs84': line_bbox, 'path': riv_path.as_posix(),
                    'sha256': ev.sha256(riv_path), 'from_cache': True}
    else:
        fx.DATA_DIR = DATA
        rivers, riv_meta = fx.fetch_rivers(line_bbox, 'yenbai')
    print('reading roads', flush=True)
    roads = fx.read_roads(line_bbox)
    return rivers, roads, {'line_bbox_wgs84': line_bbox, 'line_buffer_m': fx.LINE_BUFFER_M, 'rivers': riv_meta,
                           'n_road_ways': int(len(roads)), 'road_invalid_ways': roads.attrs.get('n_invalid_ways'),
                           'osm_snapshot': fx.OSM_SNAPSHOT}


# ---------------------------------------------------------------- figure

def plot_map(cls, out_mask, grid, yb_utm, dist_gdf, tt_pos, mcc_pos, path, share_out):
    ext = [grid['gx0'] / 1000, (grid['gx0'] + grid['W'] * p2.PIX) / 1000,
           (grid['gy1'] - grid['H'] * p2.PIX) / 1000, grid['gy1'] / 1000]
    fig, ax = plt.subplots(figsize=(9, 8.2))
    ax.imshow(np.ma.masked_equal(cls, 0), cmap=ListedColormap(CLASS_COLORS), vmin=1, vmax=3, extent=ext,
              interpolation='nearest')
    ax.imshow(np.ma.masked_not_equal(out_mask, 1), cmap=ListedColormap([C_OUT]), vmin=1, vmax=1, extent=ext,
              interpolation='nearest', alpha=0.75)
    for geom in dist_gdf.geometry:
        for g in getattr(geom, 'geoms', [geom]):
            if g.geom_type == 'Polygon':
                xs, ys = g.exterior.xy
                ax.plot(np.asarray(xs) / 1000, np.asarray(ys) / 1000, color='k', lw=0.5)
    for name, geom in zip(dist_gdf['district'], dist_gdf.geometry):
        c = geom.representative_point()
        ax.text(c.x / 1000, c.y / 1000, name, fontsize=6.5, ha='center', va='center',
                bbox=dict(fc='white', ec='none', alpha=0.6, pad=0.8))
    for g in getattr(yb_utm, 'geoms', [yb_utm]):
        xs, ys = g.exterior.xy
        ax.plot(np.asarray(xs) / 1000, np.asarray(ys) / 1000, color='k', lw=1.0)
    ax.scatter(tt_pos['x'] / 1000, tt_pos['y'] / 1000, s=3, marker='o', facecolor='white', edgecolor='k', lw=0.3, zorder=5)
    ax.scatter(mcc_pos['x'] / 1000, mcc_pos['y'] / 1000, s=3, marker='^', facecolor='#F0E442', edgecolor='k', lw=0.3, zorder=5)
    x0, y0 = ext[0] + 0.05 * (ext[1] - ext[0]), ext[2] + 0.04 * (ext[3] - ext[2])
    ax.plot([x0, x0 + 20], [y0, y0], color='k', lw=2.5, solid_capstyle='butt')
    ax.text(x0 + 10, y0 + 1.2, '20 km', ha='center', va='bottom', fontsize=8)
    ax.annotate('N', xy=(0.95, 0.95), xytext=(0.95, 0.85), xycoords='axes fraction', ha='center', va='center',
                fontsize=10, fontweight='bold', arrowprops=dict(arrowstyle='-|>', color='k', lw=1.2))
    handles = [Patch(color=c, label=l) for c, l in zip(CLASS_COLORS, CLASS_LABELS)]
    handles += [Patch(color=C_OUT, alpha=0.75, label=f'Outside training domain ({100 * share_out:.1f}% of valid area)'),
                Line2D([], [], color='k', lw=0.5, label='District (GAUL 2015 level 2)'),
                Line2D([], [], marker='o', ls='', mfc='white', mec='k', ms=4, label=f'Tram Tau positives 2017-10-10 (n = {len(tt_pos)})'),
                Line2D([], [], marker='^', ls='', mfc='#F0E442', mec='k', ms=4, label=f'Mu Cang Chai positives 2017-08-02 (n = {len(mcc_pos)})')]
    ax.legend(handles=handles, loc='lower right', fontsize=7, framealpha=0.9)
    ax.set_xlabel('Easting (km, EPSG:32648)')
    ax.set_ylabel('Northing (km)')
    ax.set_title('LSA v2 relative susceptibility ranking, Yen Bai province (GAUL 2015)\n'
                 'ExtraTrees trained outside Yen Bai (lsa2_7, 13 km buffer); research prototype, not a hazard map, '
                 'not for warning', fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ---------------------------------------------------------------- report

def report(res, dsum, byf, cap, chk):
    pct = lambda v: f'{100 * v:.1f}%'
    m, th = res['map'], res['thresholds']
    L = ['# lsa2_8 report: Yen Bai province susceptibility map (lsa2_7 ExtraTrees, 13 km TRAIN)', '',
         f'Date: {res["generated_utc"][:10]}. Plan: `{PLAN.as_posix()}` ({res["plan_commit"][:7]}), committed and pushed '
         'before running. Experimental prototype. **The map ranks relative susceptibility inside the province; it is not '
         'a hazard map, not a probability of landslide occurrence, and not for warning.** Labels: `HISTORICAL_EVENT`. '
         'No new AUC is computed in this step.', '',
         '## Model and checks', '',
         f'ExtraTrees `make_locked_extra_trees(17)` on the lsa2_7 13 km TRAIN set ({res["train"]["n"]:,} rows: '
         f'{res["train"]["n_pos"]:,} positives / {res["train"]["n_neg"]:,} negatives; counts by event and label equal '
         f'`lsa2_7_split_counts.csv`; no Tram Tau or Mu Cang Chai point). It reproduces the lsa2_7 pipeline: identical '
         f'encoded matrix and predictions, TT ROC-AUC {res["model"]["tt_roc_auc_reproduced"]:.6f} = lsa2_7 value. '
         f'Model match check (invariant 7): **{res["model"]["match_check"]}**. Model '
         f'`{MODEL_PATH.as_posix()}` (SHA256 `{res["model"]["sha256"][:12]}…`), manifest `{MODEL_MANIFEST.as_posix()}`; '
         'no classification threshold, the map only ranks.', '',
         f'Raster check (part 2 code and criteria) at the lsa2_7 test points: **{"PASS" if res["raster_check"]["pass"] else "FAIL"}** '
         f'(all {res["raster_check"]["n_points"]["all"]} points, TT {res["raster_check"]["n_points"]["TT"]}, MCC '
         f'{res["raster_check"]["n_points"]["MCC"]}; largest continuous difference '
         f'{chk[chk["kind"] == "continuous"]["max_abs_diff_pct_of_range"].max():.3f}% of range, land cover differs at '
         f'{100 * chk[chk["kind"] == "categorical"]["share_points_differing"].max():.2f}% of points at most).', '',
         '## Map', '',
         f'Yen Bai GAUL 2015 polygon, 30 m EPSG:32648 grid: {m["n_pixels_in_province"]:,} pixels; '
         f'{m["n_masked_water_class80"]:,} masked as water (class 80), {m["n_masked_nodata"]:,} masked for missing data; '
         f'**{m["n_valid_pixels"]:,} valid pixels = {m["valid_area_km2"]:,.1f} km²**, all scored. Province-wide '
         f'thresholds (`thresholds()` of part 2): top 10% score ≥ {th["0.1"]["threshold"]:.2f} (realised '
         f'{pct(th["0.1"]["area"])} of valid area), top 20% score ≥ {th["0.2"]["threshold"]:.2f} (realised '
         f'{pct(th["0.2"]["area"])}); the differences from 10% and 20% come from tied scores.', '',
         f'**Outside the training domain: {pct(m["share_outside_domain"])} of the valid area** (at least one numeric '
         'feature outside the TRAIN [min, max], or a land-cover class absent from TRAIN). These pixels are scored but '
         'marked on the map and are less reliable.', '',
         '| Feature | TRAIN min | TRAIN max | Below min | Above max | Outside |', '|---|---|---|---|---|---|']
    for _, r in byf.iterrows():
        if r['feature'] == l7.ev.CAT:
            L.append(f'| {r["feature"]} | classes in TRAIN: {r["train_classes"]} | | | | {pct(r["share_outside"])} '
                     f'(classes {r["outside_classes"]}) |')
        else:
            L.append(f'| {r["feature"]} | {r["train_min"]:.4g} | {r["train_max"]:.4g} | {pct(r["share_below_min"])} | '
                     f'{pct(r["share_above_max"])} | {pct(r["share_outside"])} |')
    L += ['', '## Districts (GAUL 2015 level 2; description of the map only)', '',
          '| District | Valid area (km²) | In province top 10% | In province top 20% | Outside training domain |',
          '|---|---|---|---|---|']
    for _, r in dsum.iterrows():
        L.append(f'| {r["district"]} | {r["valid_area_km2"]:,.1f} | {pct(r["share_top10"])} | {pct(r["share_top20"])} | '
                 f'{pct(r["share_outside_domain"])} |')
    L += ['', 'This table describes the map. It is not a ranking or comparison of districts by risk.', '',
          '## Capture of recorded positives at the province-wide thresholds', '',
          '| Set | Top | Capture [95% CI] | Lift [95% CI] | On masked pixels | Blocks 13 km / N_eff |', '|---|---|---|---|---|---|']
    for _, r in cap.iterrows():
        L.append(f'| {r["set"]} (n = {r["n_positives"]}) | {int(round(100 * r["top_q"]))}% | {pct(r["capture"])} '
                 f'[{pct(r["ci95_lo"])}, {pct(r["ci95_hi"])}] | {r["lift"]:.2f} [{r["lift_ci95_lo"]:.2f}, '
                 f'{r["lift_ci95_hi"]:.2f}] | {r["n_on_masked_or_outside"]} | {r["n_blocks_13km"]} / {r["n_eff_13km"]:.2f} |')
    L += ['', 'CI: 2,000 draws of 13 km blocks of the positives, seed 17 (lsa2_5 method). **Province-wide thresholds '
          'differ from the study-area thresholds of lsa2_7, so these numbers are not directly comparable with lsa2_7.**', '',
          '## Interpretation (rules fixed in the plan, section 1 rule 8)', '',
          '- The map ranks relative susceptibility within the province; it is not a hazard map, not a probability of '
          'landslide occurrence, and must not be used for warning.',
          '- "Mô hình học từ các sự kiện ngoài Yên Bái; hiệu năng chuyển giao đã báo ở lsa2_7 (Trạm Tấu ROC-AUC 0,798 '
          '[0,765; 0,831]; Mù Cang Chải lift top 20% khoảng 1,5). Vùng ngoài miền huấn luyện được đánh dấu và kém tin cậy '
          'hơn." (The model learned from events outside Yen Bai; transfer performance is the lsa2_7 result; areas outside '
          'the training domain are marked and less reliable.)',
          '- "Bản đồ ưu tiên sườn hướng nam; vai trò của aspect chưa giải quyết (UNRESOLVED)." (The map favours '
          'south-facing slopes; the role of aspect is UNRESOLVED.) Basis: the lsa2_4 post-hoc 2 sector result (favoured '
          'sectors SE, S, SW in both training events); this was not tested on this map (plan R12).',
          '- Districts are not ranked or compared as a conclusion about risk.',
          '- Results are reported as obtained; no further analysis is part of this step.', '']
    if res['notes']:
        L += ['Notes: ' + ' '.join(res['notes']), '']
    return '\n'.join(L)


# ---------------------------------------------------------------- main

def main():
    t0 = time.perf_counter()
    plan_hash = pc.plan_commit()
    for d in (OUT, DATA, MIRROR):
        d.mkdir(parents=True, exist_ok=True)
    wd = pc.Watchdog('lsa2_8').start()
    notes = []

    # data and TRAIN (rule 1, plan R1). Split lines copied from run_lsa2_7_yenbai_transfer.main() (8c8d498).
    manifest = json.loads(ev.MANIFEST_PATH.read_text(encoding='utf-8'))
    data = ev.load_datasets(manifest)  # SHA256 check, STOP on mismatch
    feats, cats = data[E18]['features'], data[E18]['categories']
    assert feats == data[E17]['features'] == fx.FEATURES and len(feats) == 9
    assert [int(c) for c in cats] == [int(c) for c in data[E17]['categories']] == l7.S2_CATEGORIES
    d18 = ev.subset(data[E18]['df'], '1:1').assign(event=E18)
    d17 = ev.subset(data[E17]['df'], '1:1').assign(event=E17)
    m5 = pd.read_parquet(l7.MCC_FILE)
    yb, yb_meta = l7.yenbai_polygon()
    yb_wgs = shape(json.loads(l7.YB_PATH.read_text(encoding='utf-8'))['features'][0]['geometry'])
    in_yb = lambda df: shapely.contains_xy(yb, df['x'].to_numpy(), df['y'].to_numpy())
    yb17 = in_yb(d17)
    tt = d17[yb17].reset_index(drop=True)
    cand = pd.concat([d18, d17[~yb17]], ignore_index=True)
    mcc_all = m5[m5['district'] == l7.MCC_DISTRICT].reset_index(drop=True)
    mcc = mcc_all[in_yb(mcc_all)].reset_index(drop=True).assign(event=l7.E_MCC)
    test_xy = np.vstack([tt[['x', 'y']].to_numpy(), mcc[['x', 'y']].to_numpy()])
    dist = cKDTree(test_xy).query(cand[['x', 'y']].to_numpy())[0]
    train = cand[dist >= BUFFER_KM * 1000.0].reset_index(drop=True)
    ref = pd.read_csv(L7_COUNTS)
    ref = ref[(ref['buffer_km'] == BUFFER_KM) & (ref['set'] == 'TRAIN')].set_index(['event', 'label'])['n'].to_dict()
    got = {(e, int(lab)): int(n) for (e, lab), n in train.groupby(['event', 'label']).size().items()}
    if got != ref:
        raise SystemExit(f'STOP: TRAIN counts {got} differ from lsa2_7_split_counts.csv {ref}')
    for other in (tt, mcc):
        assert not l7.id_keys(train) & l7.id_keys(other) and not l7.xy_keys(train) & l7.xy_keys(other)
    y_tr = train['label'].to_numpy()
    tt_pos = tt[tt['label'] == 1].reset_index(drop=True)
    print(f'TRAIN {len(train)} rows ({int(y_tr.sum())} pos / {int((y_tr == 0).sum())} neg) = lsa2_7 split counts; '
          f'TT {len(tt)} ({len(tt_pos)} pos), MCC {len(mcc)}', flush=True)

    # rasters, lines, districts (rules 3, 7)
    ee.Initialize(project=fx.EE_PROJECT)
    dist_gdf, dist_meta = districts(yb)
    print(f'districts: {dist_meta["names"]}', flush=True)
    print('downloading EE rasters', flush=True)
    terr, lc, raster_meta = rasters(yb_wgs)
    rivers, roads, line_meta = lines(yb_wgs)
    src = p2.FeatureSource(terr, lc, p2.Lines(list(roads.geometry.values)), p2.Lines(rivers))

    # rule 4 (plan R7): gating raster check at every lsa2_7 test point, before the model is fitted
    cols = ['x', 'y', 'lon', 'lat'] + feats
    pts = {'TT': tt[cols], 'MCC': mcc[cols]}
    excl = {}
    for k, df in pts.items():
        complete = df[feats].notna().all(axis=1).to_numpy()
        water = (df[ev.CAT] == p2.WATER).to_numpy()
        excl[k] = {'n_excluded_nan_features': int((~complete).sum()), 'n_excluded_water_class80': int((complete & water).sum())}
        pts[k] = df[complete & ~water].reset_index(drop=True)
    pts = {'all': pd.concat([pts['TT'], pts['MCC']], ignore_index=True)} | pts
    chk = pd.concat([p2.raster_check(src, df).assign(point_set=k, n_points=len(df)) for k, df in pts.items()], ignore_index=True)
    ev.write_csv(OUT / f'{P}raster_check.csv', chk)
    print(chk.to_string(), flush=True)
    res = {'milestone': 'lsa2_8', 'generated_utc': pc.now(), 'plan': PLAN.as_posix(), 'plan_commit': plan_hash,
           'git_head': pc.git_head(), 'provenance': 'HISTORICAL_EVENT',
           'note': 'Experimental prototype; relative ranking only; not a hazard map; not for warning.',
           'yenbai': yb_meta, 'districts': dist_meta, 'notes': notes,
           'train': {'n': len(train), 'n_pos': int(y_tr.sum()), 'n_neg': int((y_tr == 0).sum()),
                     'by_event_label': {f'{e}|{lab}': n for (e, lab), n in got.items()}, 'buffer_km': BUFFER_KM,
                     'matches_lsa2_7_split_counts': True},
           'raster_check': {'pass': not bool(chk['fail'].any()), 'n_points': {k: len(v) for k, v in pts.items()},
                            'excluded': excl}}
    if not res['raster_check']['pass']:
        ev.write_json(OUT / f'{P}result.json', res | {'status': 'STOP: raster check failed'})
        raise SystemExit('STOP: raster check failed; model not fitted, nothing scored')

    # rules 1, 2 (plan R2, R3): the one model, its manifest and the match check
    X = p2.encode(train, cats)
    pipe = l7.make_model('ExtraTrees', SEED, feats, cats).fit(train[feats], y_tr)
    assert np.array_equal(X.to_numpy(), pipe.named_steps['encode'].transform(train[feats])), 'encoding differs from lsa2_7'
    model = ev.make_locked_extra_trees(SEED).fit(X, y_tr)
    assert np.allclose(model.predict_proba(X)[:, 1], pipe.predict_proba(train[feats])[:, 1], rtol=0, atol=1e-12)
    p_tt = model.predict_proba(p2.encode(tt, cats))[:, 1]
    assert np.allclose(p_tt, pipe.predict_proba(tt[feats])[:, 1], rtol=0, atol=1e-12)
    l7m = pd.read_csv(L7_METRICS)
    auc7 = float(l7m[(l7m['buffer_km'] == BUFFER_KM) & (l7m['model'] == 'ExtraTrees')]['roc_auc'].iloc[0])
    auc = float(roc_auc_score(tt['label'].to_numpy(), p_tt))
    assert abs(auc - auc7) <= 1e-12, f'TT ROC-AUC {auc} does not reproduce lsa2_7 {auc7}'
    del pipe
    joblib.dump(model, MODEL_PATH)
    ph, _ = p2.pred_hash(MODEL_PATH, X)
    mm = {'milestone': 'lsa2_8', 'generated_utc': pc.now(), 'git_head': pc.git_head(),
          'plan': f'{PLAN.as_posix()} ({plan_hash[:7]})', 'provenance': 'HISTORICAL_EVENT',
          'note': 'Experimental prototype; not field-validated; no operational use.',
          'role': 'Yen Bai province map (lsa2_8); the ExtraTrees evaluated in lsa2_7 (13 km buffer)',
          'path': MODEL_PATH.as_posix(), 'sha256': ev.sha256(MODEL_PATH),
          'training_datasets': {e: {'path': data[e]['path'], 'sha256': data[e]['sha256'], 'rows': 'ratio_set == "1:1"'}
                                for e in (E18, E17)},
          'yenbai_polygon': {'path': yb_meta['path'], 'sha256': yb_meta['sha256']},
          'mcc_positives': {'path': l7.MCC_FILE.as_posix(), 'sha256': ev.sha256(l7.MCC_FILE),
                            'use': 'test points for the buffer only; never fitted'},
          'train_rule': {'source': f'experiments/lsa/v2/lsa2_7/run_lsa2_7_yenbai_transfer.py ({L7_COMMIT})',
                         'plan': 'artifacts/decisions/lsa2_7_plan.md (2662f2b) rules 3, 4',
                         'text': 'TRAIN = all 1:1 rows of 2018-06-23 + 1:1 rows of 2017-10-10 outside the Yen Bai polygon, '
                                 'minus rows closer than 13,000 m (EPSG:32648) to any test point (2017-10-10 1:1 rows inside '
                                 'Yen Bai; Mu Chang Chai rows of the lsa2_5 file inside Yen Bai)',
                         'event_all_rows': E18, 'event_split_by_yenbai': E17, 'mcc_district': l7.MCC_DISTRICT,
                         'buffer_m': BUFFER_KM * 1000.0, 'crs': p2.UTM},
          'n_pos': int(y_tr.sum()), 'n_neg': int((y_tr == 0).sum()),
          'n_by_event_label': {f'{e}|{lab}': n for (e, lab), n in got.items()},
          'feature_names_in_': list(model.feature_names_in_), 'n_features_in_': int(model.n_features_in_),
          'raw_features_ordered': feats,
          'one_hot': {'feature': ev.CAT, 'categories': cats, 'other_column': f'{ev.CAT}_other',
                      'rule': 'S2; classes not in the list -> other'},
          'estimator': 'sklearn.ensemble.ExtraTreesClassifier', 'params': dict(model.get_params()),
          'threshold_method': 'không có ngưỡng phân loại; bản đồ chỉ xếp hạng (no classification threshold; the map only '
                              'ranks). Map classes are province pixel percentiles, see lsa2_8_thresholds.csv.',
          'lsa2_7_reproduction': {'tt_roc_auc': auc, 'lsa2_7_tt_roc_auc': auc7,
                                  'source': L7_METRICS.as_posix(), 'note': 'reproduction check, not a new metric'},
          'training_prediction_sha256': ph,
          'training_prediction_hash_method': 'sha256 of predict_proba(X_train)[:, 1] as little-endian float64, n_jobs=1'}
    ev.write_json(MODEL_MANIFEST, mm)
    mc = subprocess.run([sys.executable, str(HERE / 'check_lsa2_8_model_match.py')], capture_output=True, text=True)
    match_out = (mc.stdout + mc.stderr).strip()
    ev.write_text(OUT / f'{P}model_match_check.txt', match_out + '\n')
    print(match_out, flush=True)
    if mc.returncode != 0:
        raise SystemExit('STOP: model match check failed; nothing scored')
    model = joblib.load(MODEL_PATH)  # the map is scored with the saved, checked artifact

    # map (rules 3, 5)
    print('map', flush=True)
    grid = p2.map_grid(yb)
    ins = grid['inside']
    xs, ys = grid['XX'][ins], grid['YY'][ins]
    flat_idx = np.flatnonzero(ins.ravel())
    del grid['XX'], grid['YY']
    H, W = grid['H'], grid['W']
    drast = rasterize([(g, i + 1) for i, g in enumerate(dist_gdf.geometry)], out_shape=(H, W),
                      transform=from_origin(grid['gx0'], grid['gy1'], p2.PIX, p2.PIX), fill=0, dtype='uint8')
    d_ins = drast.ravel()[flat_idx]
    tmin, tmax = train[NUMERIC].min().astype(float), train[NUMERIC].max().astype(float)
    train_classes = sorted(int(c) for c in train[ev.CAT].astype(int).unique())
    n = len(xs)
    score = np.full(n, np.nan)
    outside = np.zeros(n, bool)
    water_all, nan_all = np.zeros(n, bool), np.zeros(n, bool)
    below, above = dict.fromkeys(NUMERIC, 0), dict.fromkeys(NUMERIC, 0)
    lc_out, lc_out_classes = 0, {}
    for i in range(0, n, CHUNK):
        print(f'  map chunk {i // CHUNK + 1}/{(n + CHUNK - 1) // CHUNK}', flush=True)
        f = src.at(xs[i:i + CHUNK], ys[i:i + CHUNK])
        nan_px = f[feats].isna().any(axis=1).to_numpy()
        water = f[ev.CAT].to_numpy() == p2.WATER
        valid = ~nan_px & ~water
        water_all[i:i + CHUNK], nan_all[i:i + CHUNK] = water, nan_px & ~water
        fv = f[valid]
        idx = np.arange(i, min(i + CHUNK, n))[valid]
        score[idx] = model.predict_proba(p2.encode(fv, cats))[:, 1]
        out = np.zeros(len(fv), bool)
        for c in NUMERIC:
            v = fv[c].to_numpy(float)
            lo, hi = v < tmin[c], v > tmax[c]
            below[c] += int(lo.sum())
            above[c] += int(hi.sum())
            out |= lo | hi
        lcv = fv[ev.CAT].to_numpy().astype(int)
        lo_ = ~np.isin(lcv, train_classes)
        lc_out += int(lo_.sum())
        for k, v in zip(*np.unique(lcv[lo_], return_counts=True)):
            lc_out_classes[int(k)] = lc_out_classes.get(int(k), 0) + int(v)
        outside[idx] = out | lo_
    valid_all = ~water_all & ~nan_all
    assert np.isfinite(score[valid_all]).all() and np.isnan(score[~valid_all]).all(), 'valid pixel without a score'
    n_valid = int(valid_all.sum())
    px_km2 = p2.PIX * p2.PIX / 1e6

    # rule 6: province-wide percentile classes
    t_all, area_all = p2.thresholds(score[valid_all])
    t, area = {q: t_all[q] for q in QS}, {q: area_all[q] for q in QS}
    cls_ins = np.zeros(n, np.uint8)
    cls_ins[valid_all] = 3
    cls_ins[valid_all & (score >= t[0.20])] = 2
    cls_ins[valid_all & (score >= t[0.10])] = 1
    ev.write_csv(OUT / f'{P}thresholds.csv', pd.DataFrame([
        {'top_q': q, 'threshold_score': t[q], 'realised_area_share': area[q], 'nominal_minus_realised': q - area[q],
         'n_pixels_in_class': int((score[valid_all] >= t[q]).sum()), 'n_valid_pixels': n_valid,
         'method': 'p2.thresholds: np.quantile(valid province pixel scores, 1 - q, method="higher")'} for q in QS]))
    g_score = np.full(H * W, np.nan)
    g_score[flat_idx] = score
    g_cls = np.zeros(H * W, np.uint8)
    g_cls[flat_idx] = cls_ins
    g_out = np.full(H * W, 255, np.uint8)
    g_out[flat_idx[valid_all]] = outside[valid_all].astype(np.uint8)
    tifs = {'score': OUT / f'{P}score_yenbai.tif', 'classes': OUT / f'{P}classes_yenbai.tif',
            'outside_domain': OUT / f'{P}outside_domain_yenbai.tif'}
    p2.write_tif(tifs['score'], g_score.reshape(H, W), grid, 'float32', np.nan)
    p2.write_tif(tifs['classes'], g_cls.reshape(H, W), grid, 'uint8', 0)
    p2.write_tif(tifs['outside_domain'], g_out.reshape(H, W), grid, 'uint8', 255)
    for pth in tifs.values():
        pc.tag_tif(pth, plan_hash)

    # rule 5: outside the training domain, by feature
    rows = [{'feature': c, 'train_min': float(tmin[c]), 'train_max': float(tmax[c]), 'n_below_min': below[c],
             'n_above_max': above[c], 'share_below_min': below[c] / n_valid, 'share_above_max': above[c] / n_valid,
             'share_outside': (below[c] + above[c]) / n_valid, 'train_classes': '', 'outside_classes': ''} for c in NUMERIC]
    rows.append({'feature': ev.CAT, 'train_min': np.nan, 'train_max': np.nan, 'n_below_min': 0, 'n_above_max': 0,
                 'share_below_min': np.nan, 'share_above_max': np.nan, 'share_outside': lc_out / n_valid,
                 'train_classes': ' '.join(str(c) for c in train_classes),
                 'outside_classes': ' '.join(f'{k}:{v}' for k, v in sorted(lc_out_classes.items())) or 'none'})
    byf = pd.DataFrame(rows).assign(n_valid_pixels=n_valid)
    ev.write_csv(OUT / f'{P}outside_domain_by_feature.csv', byf)

    # rule 7: districts (description only)
    names = {0: 'unassigned (in province polygon, in no district polygon)'} | {i + 1: nme for i, nme in enumerate(dist_gdf['district'])}
    drows = []
    for k in list(range(1, len(dist_gdf) + 1)) + [0]:
        sel = d_ins == k
        v = sel & valid_all
        nv = int(v.sum())
        if k == 0 and not sel.any():
            continue
        drows.append({'district': names[k], 'n_pixels': int(sel.sum()), 'n_masked_water_class80': int((sel & water_all).sum()),
                      'n_masked_nodata': int((sel & nan_all).sum()), 'n_valid_pixels': nv, 'valid_area_km2': nv * px_km2,
                      'share_top10': float((cls_ins[v] == 1).mean()) if nv else np.nan,
                      'share_top20': float((cls_ins[v] <= 2).mean()) if nv else np.nan,
                      'share_outside_domain': float(outside[v].mean()) if nv else np.nan})
    drows.append({'district': 'Yen Bai (province)', 'n_pixels': n, 'n_masked_water_class80': int(water_all.sum()),
                  'n_masked_nodata': int(nan_all.sum()), 'n_valid_pixels': n_valid, 'valid_area_km2': n_valid * px_km2,
                  'share_top10': area[0.10], 'share_top20': area[0.20], 'share_outside_domain': float(outside[valid_all].mean())})
    dsum = pd.DataFrame(drows)
    ev.write_csv(OUT / f'{P}district_summary.csv', dsum)

    # rule 7: capture at the province-wide thresholds (plan R11)
    cap_rows = []
    for name, pos in [('Tram Tau positives (2017-10-10)', tt_pos), ('Mu Cang Chai positives (2017-08-02)', mcc)]:
        col = np.floor((pos['x'].to_numpy() - grid['gx0']) / p2.PIX).astype(int)
        row = np.floor((grid['gy1'] - pos['y'].to_numpy()) / p2.PIX).astype(int)
        inb = (col >= 0) & (row >= 0) & (col < W) & (row < H)
        sv = np.full(len(pos), np.nan)
        sv[inb] = g_score[row[inb] * W + col[inb]]
        ub, member, Wb = pc.block_draws(l7.blocks(pos, pc.BLOCK_M))
        boot = (member, len(ub), Wb, Wb @ pc.block_sums(member, len(ub), np.ones(len(pos))))
        nb5, ne5 = l7.n_eff(pos, 5000)
        nb13, ne13 = l7.n_eff(pos, 13000)
        for r in l7.capture_rows(sv, t, area, boot, len(pos)):
            cap_rows.append({'set': name, **r, 'thresholds': 'province-wide (not comparable with lsa2_7)',
                             'n_blocks_13km': nb13, 'n_eff_13km': ne13, 'n_blocks_5km': nb5, 'n_eff_5km': ne5})
    cap = pd.DataFrame(cap_rows)
    ev.write_csv(OUT / f'{P}capture.csv', cap)

    share_out = float(outside[valid_all].mean())
    plot_map(g_cls.reshape(H, W), g_out.reshape(H, W), grid, yb, dist_gdf, tt_pos, mcc, OUT / f'{P}map_small.png', share_out)

    res |= {'status': 'COMPLETE',
            'model': {'path': MODEL_PATH.as_posix(), 'sha256': mm['sha256'], 'manifest': MODEL_MANIFEST.as_posix(),
                      'manifest_sha256': ev.sha256(MODEL_MANIFEST), 'n_features_in': int(model.n_features_in_),
                      'match_check': 'PASS', 'match_check_output': match_out, 'tt_roc_auc_reproduced': auc,
                      'lsa2_7_tt_roc_auc': auc7},
            'map': {'grid': {'crs': p2.UTM, 'pixel_m': p2.PIX, 'origin_x': grid['gx0'], 'origin_y_top': grid['gy1'],
                             'width': W, 'height': H},
                    'n_pixels_in_province': int(n), 'n_masked_water_class80': int(water_all.sum()),
                    'n_masked_nodata': int(nan_all.sum()), 'n_valid_pixels': n_valid, 'valid_area_km2': n_valid * px_km2,
                    'n_valid_without_score': 0, 'n_outside_domain': int(outside[valid_all].sum()),
                    'share_outside_domain': share_out,
                    'n_valid_unassigned_to_district': int(((d_ins == 0) & valid_all).sum())},
            'thresholds': {str(q): {'threshold': t[q], 'area': area[q]} for q in QS},
            'outside_domain_by_feature': byf.to_dict('records'), 'district_summary': dsum.to_dict('records'),
            'capture': cap.to_dict('records'),
            'rasters': {k: {'path': v.as_posix(), 'sha256': ev.sha256(v), 'bytes': v.stat().st_size} for k, v in tifs.items()},
            'rules': {
                'map_statement': 'Relative ranking within the province; not a hazard map, not a probability of landslide '
                                 'occurrence, not for warning.',
                'mandatory_1': 'Mô hình học từ các sự kiện ngoài Yên Bái; hiệu năng chuyển giao đã báo ở lsa2_7 (Trạm Tấu '
                               'ROC-AUC 0,798 [0,765; 0,831]; Mù Cang Chải lift top 20% khoảng 1,5). Vùng ngoài miền huấn '
                               'luyện được đánh dấu và kém tin cậy hơn.',
                'mandatory_2': 'Bản đồ ưu tiên sườn hướng nam; vai trò của aspect chưa giải quyết (UNRESOLVED).',
                'mandatory_2_basis': 'lsa2_4 post-hoc 2 sector result (favoured sectors SE, S, SW); not tested on this map',
                'districts_not_ranked_as_risk': True, 'capture_not_comparable_with_lsa2_7': True,
                'no_new_auc': True, 'no_further_analysis_in_this_step': True},
            'runtime_s': round(time.perf_counter() - t0, 1)}
    env = ev.environment()
    env['packages'] |= {'shapely': shapely.__version__, 'geopandas': gpd.__version__, 'rasterio': rasterio.__version__,
                        'earthengine-api': ee.__version__, 'joblib': joblib.__version__, 'matplotlib': matplotlib.__version__}
    env |= {'plan_commit': plan_hash, 'temp_dirs': {k: os.environ[k] for k in ('TMP', 'TEMP', 'JOBLIB_TEMP_FOLDER')}}
    ev.write_json(OUT / f'{P}environment.json', env)
    ev.write_json(OUT / f'{P}experiment_config.json', {
        'plan': PLAN.as_posix(), 'plan_commit': plan_hash,
        'inputs': {e: {'path': data[e]['path'], 'sha256': data[e]['sha256'], 'rows': 'ratio_set == "1:1"'} for e in (E18, E17)}
        | {'mcc_positives': mm['mcc_positives'], 'yenbai_polygon': yb_meta, 'districts': dist_meta,
           'lsa2_7_split_counts': {'path': L7_COUNTS.as_posix(), 'sha256': ev.sha256(L7_COUNTS)},
           'lsa2_7_tt_metrics': {'path': L7_METRICS.as_posix(), 'sha256': ev.sha256(L7_METRICS)}},
        'train_rule': mm['train_rule'], 'features': feats, 'one_hot_categories': cats,
        'model': {'estimator': 'ExtraTrees', 'params': ev.LOCKED_ET_PARAMS | {'random_state': SEED}},
        'rasters': raster_meta, 'lines': line_meta, 'chunk_pixels': CHUNK, 'top_q': QS,
        'domain': {'numeric': 'outside TRAIN [min, max]', 'landcover': 'raw LC100 class absent from TRAIN',
                   'train_classes': train_classes},
        'capture_bootstrap': {'reps': pc.BOOT_REPS, 'seed': pc.BOOT_SEED, 'block_m': pc.BLOCK_M},
        'provenance': 'HISTORICAL_EVENT'})
    ev.write_json(OUT / f'{P}result.json', res)
    text = report(res, dsum, byf, cap, chk)
    ev.write_text(OUT / f'{P}report.md', text)
    ev.write_text(Path('reports') / f'{P}report.md', text)

    # artifact manifest and mirrors (GeoTIFFs over 50 MB: SHA256 only)
    files = sorted(p for p in OUT.glob(f'{P}*') if p.is_file() and 'STOP' not in p.name and p.name != f'{P}artifact_manifest.csv')
    rows = []
    for pth in files + [MODEL_PATH, MODEL_MANIFEST]:
        big = pth.suffix == '.tif' and pth.stat().st_size > MAX_MIRROR_TIF
        mirrored = pth.parent == OUT and not big
        rows.append({'path': pth.as_posix(), 'sha256': ev.sha256(pth), 'bytes': pth.stat().st_size,
                     'mirrored_to_artifacts': mirrored})
        if mirrored:
            shutil.copyfile(pth, MIRROR / pth.name)
    ev.write_csv(OUT / f'{P}artifact_manifest.csv', pd.DataFrame(rows))
    shutil.copyfile(OUT / f'{P}artifact_manifest.csv', MIRROR / f'{P}artifact_manifest.csv')
    shutil.copyfile(MODEL_MANIFEST, MIRROR / MODEL_MANIFEST.name)
    wd.stop()
    print(json.dumps({k: res[k] for k in ('map', 'thresholds')}, indent=1), flush=True)
    print(dsum.to_string(), flush=True)
    print(cap[['set', 'top_q', 'capture', 'ci95_lo', 'ci95_hi', 'lift', 'lift_ci95_lo', 'lift_ci95_hi']].to_string(), flush=True)
    print(f'wrote {OUT / (P + "report.md")} ({res["runtime_s"]} s)', flush=True)


if __name__ == '__main__':
    main()
