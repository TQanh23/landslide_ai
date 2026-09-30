"""lsa2_5: 2017-08-02 EXPLORATORY capture of the final 2018-06-23 model (no AUC, no negatives).

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_5/run_lsa2_5_explore_20170802.py

Plan (committed before running): artifacts/decisions/lsa2_5_explore_20170802_plan.md.
Reuses, unchanged: lsa2_3 event setup (lsa2_2 D3 rule) and point extraction, part 2 raster/map/threshold/
raster-check code, post-hoc 2 A2 sun geometry. EXPLORATORY (N_eff ~ 6.75); not comparable with E10b (an AUC).
"""
import os

TMP_DIR = r'D:\claude_tmp\lsa2_5'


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
LSA24 = HERE.parent / 'lsa2_4'
sys.path.insert(0, str(LSA24))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pc = _load('pc', LSA24 / 'posthoc2_common.py')   # watchdog, disk log, bootstrap, writers
p2 = _load('p2', LSA24 / 'run_lsa2_4_part2.py')    # part 2 raster/map code (+ ev, fx)
asp = _load('asp', LSA24 / 'run_lsa2_4_posthoc2_aspect.py')  # post-hoc 2 A2 sun geometry, sectors
es = _load('es', HERE.parent / 'lsa2_3' / 'run_lsa2_3_event_setup.py')  # lsa2_2 D3 rule (lsa2_3 code)
_set_tmp()  # the loaded modules set their own temp dirs; restore lsa2_5's
ev, fx = p2.ev, p2.fx

import ee  # noqa: E402
import geopandas as gpd  # noqa: E402
import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402

EVENT = '2017-08-02'
P = 'lsa2_5_explore_20170802_'
OUT = Path('results/lsa2_5')
DATA = Path('data/lsa2_5')
MIRROR = Path('artifacts/results/lsa2_5')
PLAN = Path('artifacts/decisions/lsa2_5_explore_20170802_plan.md')
CROSSWALK = Path('results/m2/event_sample_crosswalk.csv')
PLANET_SOURCE = 'Rainfall-induced landslide inventories for Lower Mekong'
MODEL = p2.MODEL_DIR / f'lsa_v2_et_{ev.SELECTED}.joblib'
QS = [0.10, 0.20]
CHUNK = 500_000
MATCH_M = 1.0  # lsa2_2 rule: nearest Amatya point < 1.0 m (EPSG:32648)
SUN_UTC = asp.SUN_UTC
LOG = []

# redirect the post-hoc 2 watchdog/plan helpers to lsa2_5
pc.OUT_DIR, pc.P, pc.PLAN_PATH = OUT, P, PLAN


def temporal_branch():
    t = pd.read_csv(asp.EVENT_TABLE)
    t = t[t['event_key'] == EVENT]
    pre = sorted(d for s in t['pre_image'] for d in _expand(s))
    earliest = pre[0]
    if earliest >= '2016-01-02':
        branch = 'final 2018 model as is'
    elif earliest > '2015-12-31':
        branch = 'road violates'
    else:
        branch = 'land cover violates'
    return t, earliest, branch


def _expand(s):
    """'2016-02-08/09/11' -> ['2016-02-08', '2016-02-09', '2016-02-11']; full dates kept as is."""
    parts = str(s).split('/')
    out = [parts[0]]
    for p in parts[1:]:
        out.append(p if len(p) == 10 else parts[0][:10 - len(p)] + p)
    return out


def event_setup():
    """lsa2_3 event setup (lsa2_2 D3 rule) with outputs redirected to results/lsa2_5."""
    es.OUT_DIR = OUT
    es.COMPLETENESS_COMPARE[EVENT] = '2017-08-01'
    es.study_area_path = lambda e: OUT / f'{P}study_area.geojson'
    argv = sys.argv
    sys.argv = [argv[0], '--event', EVENT]
    completeness_error = None
    try:
        es.main()
    except Exception as exc:  # ohsome completeness is context only (plan section 3)
        completeness_error = f'{type(exc).__name__}: {exc}'[:300]
        LOG.append(f'OSM completeness (ohsome) failed, not gating: {completeness_error}')
    finally:
        sys.argv = argv
    pos_src = OUT / f'lsa2_3_positives_{EVENT}.parquet'
    if not pos_src.exists() or not (OUT / f'{P}study_area.geojson').exists():
        raise SystemExit('STOP: event setup did not produce positives / study area')
    pos_path = OUT / f'{P}positives.parquet'
    shutil.move(pos_src, pos_path)
    setup = None
    sj = OUT / f'lsa2_3_event_setup_{EVENT}.json'
    if sj.exists():
        setup = json.loads(sj.read_text(encoding='utf-8'))
        sj.unlink()
    return pd.read_parquet(pos_path), setup, completeness_error


def coolr_match(pos):
    """718 v1 positives dated 2017-08-02 -> Amatya ids: exact lon/lat first, else lsa2_2's < 1.0 m nearest rule."""
    xw = pd.read_csv(CROSSWALK)
    c = xw[(xw['label'] == 1) & (xw['event_date'].astype(str) == EVENT)].reset_index(drop=True)
    with __import__('tempfile').TemporaryDirectory(dir=TMP_DIR) as tmp:
        __import__('zipfile').ZipFile(es.AMATYA_ZIP).extractall(tmp)
        am = gpd.read_file(Path(tmp) / 'Landslides_LMR/Landslides_LMR.shp').reset_index(names='amatya_id')
    am_crs = str(am.crs)
    am4326 = am.to_crs(4326)
    key = pd.DataFrame({'amatya_id': am4326['amatya_id'], 'lon': am4326.geometry.x, 'lat': am4326.geometry.y})
    ex = c.merge(key, on=['lon', 'lat'], how='left')
    n_exact = int(ex.groupby('model_row_id')['amatya_id'].apply(lambda s: s.notna().any()).sum())
    info = {'n_coolr': len(c), 'n_exact_match': n_exact, 'amatya_native_crs': am_crs}
    if n_exact == len(c):
        ids = ex.dropna(subset=['amatya_id']).groupby('model_row_id')['amatya_id'].first()
        info['rule_used'] = 'exact lon/lat'
    else:
        cg = gpd.GeoDataFrame(c, geometry=gpd.points_from_xy(c['lon'], c['lat']), crs=4326).to_crs('EPSG:32648')
        ag = am.to_crs('EPSG:32648')
        near = gpd.sjoin_nearest(cg[['model_row_id', 'geometry']], ag[['amatya_id', 'geometry']], distance_col='d')
        near = near.sort_values('d').groupby('model_row_id').first()
        ok = near['d'] < MATCH_M
        ids = near.loc[ok, 'amatya_id']
        info |= {'rule_used': 'lsa2_2: nearest Amatya point < 1.0 m (EPSG:32648)', 'n_matched_lt_1m': int(ok.sum()),
                 'max_match_distance_m': float(near.loc[ok, 'd'].max()) if ok.any() else None,
                 'n_unmatched': int((~ok).sum())}
    ids = ids.astype(int)
    info['n_matched'] = int(ids.nunique())
    info['n_matched_in_full_set'] = int(pos['amatya_id'].astype(int).isin(set(ids)).sum())
    info['n_matched_not_in_full_set'] = int(len(set(ids) - set(pos['amatya_id'].astype(int))))
    return set(ids), info


def point_features(pos, area_wgs):
    ee.Initialize(project=fx.EE_PROJECT)
    log = []
    feats = fx.ee_sample(pos['lon'].to_numpy(), pos['lat'].to_numpy(), log, label='positives')
    line_bbox = fx.buffered_bbox(area_wgs)
    fx.DATA_DIR = DATA
    rivers, river_meta = fx.fetch_rivers(line_bbox, EVENT)
    roads = fx.read_roads(line_bbox)
    pts = pd.concat([pos.reset_index(drop=True), feats], axis=1)
    pts['dist_to_river'], _ = fx.line_distance(pts['x'], pts['y'], rivers, line_bbox)
    pts['dist_to_road'], _ = fx.line_distance(pts['x'], pts['y'], list(roads.geometry.values), line_bbox)
    meta = {'ee_batches': len(log), 'ee_batches_failed': int(sum(r['failed'] > 0 for r in log)),
            'line_bbox_wgs84': line_bbox, 'rivers': river_meta, 'n_road_ways': int(len(roads)),
            'road_invalid_ways': roads.attrs.get('n_invalid_ways')}
    return pts, rivers, roads, meta


def rasters(area_wgs):
    tproj = ee.Image(fx.SRTM).projection().atScale(fx.TERRAIN_SCALE_M).getInfo()
    lproj = ee.Image(fx.LC).select('discrete_classification').projection().atScale(fx.LC_SCALE_M).getInfo()
    tt, lt = tproj['transform'], lproj['transform']
    mb = gpd.GeoSeries([area_wgs], crs=4326).to_crs('EPSG:3857').total_bounds
    terr = p2.ee_window(fx.terrain_image(), tproj['crs'], tt[0], tt[2], tt[5], area_wgs.bounds, DATA / f'{P}terrain.npz')
    lc = p2.ee_window(ee.Image(fx.LC).select('discrete_classification'), lproj['crs'], lt[0], lt[2], lt[5], tuple(mb),
                      DATA / f'{P}landcover.npz')
    return terr, lc, {'terrain_soil': tproj, 'landcover': lproj}


def score_map(src, area_utm, model, cats):
    grid = p2.map_grid(area_utm)
    ins = grid['inside']
    xs, ys = grid['XX'][ins], grid['YY'][ins]
    del grid['XX'], grid['YY']
    n = len(xs)
    sc = np.full(n, np.nan)
    n_water = n_nan = 0
    pix_sector = np.zeros(8, dtype=np.int64)
    for i in range(0, n, CHUNK):
        print(f'  map chunk {i // CHUNK + 1}/{(n + CHUNK - 1) // CHUNK}', flush=True)
        f = src.at(xs[i:i + CHUNK], ys[i:i + CHUNK])
        nan_px = f[fx.FEATURES].isna().any(axis=1).to_numpy()
        water = f[p2.CAT].to_numpy() == p2.WATER
        valid = ~nan_px & ~water
        n_water += int(water.sum())
        n_nan += int((nan_px & ~water).sum())
        fv = f[valid]
        idx = np.arange(i, min(i + CHUNK, n))[valid]
        sc[idx] = model.predict_proba(p2.encode(fv, cats))[:, 1]
        s5 = fv['slope'].to_numpy(float) >= asp.SLOPE_A1
        pix_sector += np.bincount(asp.sector_of(fv['aspect'].to_numpy(float)[s5]), minlength=8)
    g = np.full((grid['H'], grid['W']), np.nan, dtype=np.float32)
    g[ins] = sc
    ok = np.isfinite(sc)
    stats = {'n_pixels_in_study_area': int(n), 'n_masked_water_class80': n_water, 'n_masked_nodata': n_nan,
             'n_valid_pixels': int(ok.sum()),
             'grid': {'crs': p2.UTM, 'pixel_m': p2.PIX, 'origin_x': grid['gx0'], 'origin_y_top': grid['gy1'],
                      'width': grid['W'], 'height': grid['H']}}
    return grid, g, sc[ok], stats, pix_sector


def n_eff(pos, size):
    b = ev.assign_spatial_blocks(pos, lon_col='lon', lat_col='lat', block_size_m=size)
    nb = b.value_counts().to_numpy(dtype=float)
    return int(len(nb)), float(nb.sum() ** 2 / (nb ** 2).sum())


def capture_set(name, pos, g, grid, t, area):
    s = pd.Series(np.nan, index=range(len(pos)))
    col = np.floor((pos['x'].to_numpy() - grid['gx0']) / p2.PIX).astype(int)
    row = np.floor((grid['gy1'] - pos['y'].to_numpy()) / p2.PIX).astype(int)
    inb = (col >= 0) & (row >= 0) & (col < grid['W']) & (row < grid['H'])
    sv = np.full(len(pos), np.nan)
    sv[inb] = g[row[inb], col[inb]]
    groups = ev.assign_spatial_blocks(pos, lon_col='lon', lat_col='lat', block_size_m=pc.BLOCK_M).to_numpy()
    ub, member, W = pc.block_draws(groups)
    cnt = W @ pc.block_sums(member, len(ub), np.ones(len(pos)))
    nb13, ne13 = n_eff(pos, 13000)
    nb5, ne5 = n_eff(pos, 5000)
    rows = []
    for q in QS:
        h = (sv >= t[q]).astype(float)  # NaN (masked / outside) -> not captured, as part 2 capture()
        boot = (W @ pc.block_sums(member, len(ub), h)) / cnt
        lo, hi, nv = pc.ci(boot)
        cap = float(h.mean())
        rows.append({'set': name, 'top_q': q, 'threshold': t[q], 'area': area[q], 'n_positives': len(pos),
                     'n_on_masked_or_outside': int((~np.isfinite(sv)).sum()), 'capture': cap, 'ci95_lo': lo,
                     'ci95_hi': hi, 'lift': cap / area[q], 'lift_ci95_lo': lo / area[q], 'lift_ci95_hi': hi / area[q],
                     'n_boot_valid': nv, 'n_blocks_13km': nb13, 'n_eff_13km': ne13, 'n_blocks_5km': nb5, 'n_eff_5km': ne5})
    del s
    return rows


def report(res, cap, sec):
    pct = lambda v: f'{100 * v:.1f}%'
    L = ['# lsa2_5: 2017-08-02 exploratory capture (EXPLORATORY)', '',
         f'Date: {res["generated_utc"][:10]}. Plan: `{PLAN.as_posix()}` ({res["plan_commit"][:7]}), committed before running. '
         '**EXPLORATORY (N_eff ≈ 6.75): no AUC, no negatives.** Experimental prototype; the map ranks pixels and is not a '
         'hazard map. Labels: `HISTORICAL_EVENT`.', '',
         '**Caveats (mandatory).** The final 2018-06-23 model was trained in other districts (Lai Chau), so event transfer '
         'and spatial transfer are mixed. The Planet illumination caveat from lsa2_4 applies (post-hoc 2: aspect '
         'UNRESOLVED; both events mapped from Planet imagery under winter sun). This result is not comparable '
         'numerically with E10b (0.815 is an AUC, not a capture rate).', '',
         '## Setup', '',
         f'- Temporal admissibility: earliest pre-event image {res["temporal"]["earliest_pre_image"]} (Table 2) → branch '
         f'**{res["temporal"]["branch"]}**; model `{MODEL.as_posix()}` (match check PASS).',
         f'- Study area: {res["study_area"]["area_km2"]:.1f} km² (lsa2_2 D3 rule via lsa2_3 event setup; footprints '
         f'{res["study_area"]["footprint_ids"]}).',
         f'- Positives (full set): {res["positives"]["n_full"]} (in study area: {res["positives"]["n_in_area"]}; on masked '
         f'pixels: {res["positives"]["n_on_masked"]}). COOLR subset: {res["coolr"]["n_coolr"]} v1 positives, rule '
         f'"{res["coolr"]["rule_used"]}", {res["coolr"]["n_matched"]} matched, {res["coolr"]["n_matched_in_full_set"]} in the full set.',
         f'- Raster check (part 2 code and criteria, {res["raster_check"]["n_points_checked"]} positives): '
         f'**{"PASS" if res["raster_check"]["pass"] else "FAIL"}**.', '',
         '| Feature | Max abs diff | % of range | Map pixel median / p95 |', '|---|---|---|---|']
    for r in res['raster_check']['table']:
        if r['kind'] == 'continuous':
            L.append(f'| {r["feature"]} | {r["max_abs_diff"]:.4g} | {r["max_abs_diff_pct_of_range"]:.3f}% | '
                     f'{r["mapgrid_median_abs_diff"]:.3g} / {r["mapgrid_p95_abs_diff"]:.3g} |')
        else:
            L.append(f'| {r["feature"]} | {100 * r["share_points_differing"]:.2f}% of points differ | — | '
                     f'{100 * r["mapgrid_share_points_differing"]:.2f}% of points |')
    L += ['', '## Capture (thresholds from this raster\'s own score distribution)', '',
          '| Set | Top | Threshold | Real area | Capture | 95% CI | Lift | Lift 95% CI | Blocks 13 km | N_eff 13 km / 5 km |',
          '|---|---|---|---|---|---|---|---|---|---|']
    for _, r in cap.iterrows():
        L.append(f'| {r["set"]} | {int(round(r["top_q"] * 100))}% | {r["threshold"]:.3f} | {pct(r["area"])} | {pct(r["capture"])} | '
                 f'[{pct(r["ci95_lo"])}, {pct(r["ci95_hi"])}] | {r["lift"]:.2f} | [{r["lift_ci95_lo"]:.2f}, '
                 f'{r["lift_ci95_hi"]:.2f}] | {r["n_blocks_13km"]} | {r["n_eff_13km"]:.2f} / {r["n_eff_5km"]:.2f} |')
    L += ['', f'**Rule (full set, top 20%): {res["rule"]}** (ABOVE_CHANCE if the lift lower CI > 1; INCONCLUSIVE otherwise). '
          'COOLR subset: descriptive only.', '',
          '## Aspect (descriptive; slope ≥ 5°)', '',
          f'Median post-event sun at 10:30 UTC+7 on {res["sun"]["post_dates"]}: azimuth {res["sun"]["median_azimuth_deg"]:.1f}°, '
          f'elevation {res["sun"]["median_elevation_deg"]:.1f}° (post-hoc 2 A2 method and assumptions).', '',
          '| Sector | Positives | Share of positives | Share of pixels | Ratio |', '|---|---|---|---|---|']
    for _, r in sec.iterrows():
        L.append(f'| {r["sector"]} | {r["n_pos"]} | {pct(r["share_pos"])} | {pct(r["share_pix"])} | {r["ratio"]:.2f} |')
    L += ['', '## Log and assumptions', ''] + [f'- {x}' for x in res['log']]
    L += ['', 'Disk: ' + '; '.join(f'{d["stage"]} C {d["C_free_GB"]} GB / D {d["D_free_GB"]} GB' for d in res['disk']), '']
    return '\n'.join(L)


def main():
    t0 = time.perf_counter()
    disk = [pc.disk_log('start')]
    wd = pc.Watchdog('lsa2_5').start()
    plan_hash = pc.plan_commit()
    OUT.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)

    # (i) temporal admissibility
    tab, earliest, branch = temporal_branch()
    print(f'earliest pre-image {earliest} -> {branch}', flush=True)
    if branch != 'final 2018 model as is':
        raise SystemExit(f'STOP: temporal branch "{branch}" differs from the plan; deviation needed')
    mc = subprocess.run([sys.executable, str(LSA24 / 'check_lsa2_4_model_match.py')], capture_output=True, text=True)
    if mc.returncode != 0:
        raise SystemExit('STOP: final model match check failed')
    manifest = json.loads(ev.MANIFEST_PATH.read_text(encoding='utf-8'))
    cats = manifest['events'][ev.SELECTED]['s2_landcover_categories']['categories']
    model = joblib.load(MODEL)

    # (ii) positives and study area (lsa2_2 D3 rule, lsa2_3 code)
    print('event setup', flush=True)
    pos, setup, compl_err = event_setup()
    area_path = OUT / f'{P}study_area.geojson'
    area_wgs = gpd.read_file(area_path).geometry.iloc[0]
    area_utm = gpd.GeoSeries([area_wgs], crs=4326).to_crs(p2.UTM).iloc[0]
    in_area = gpd.GeoSeries(gpd.points_from_xy(pos['x'], pos['y']), crs=p2.UTM).within(area_utm).to_numpy()

    # (iv) COOLR subset
    coolr_ids, coolr_info = coolr_match(pos)

    # (iii) point features and rasters
    print('point features', flush=True)
    pts, rivers, roads, pmeta = point_features(pos, area_wgs)
    print('rasters', flush=True)
    terr, lc, grids_ee = rasters(area_wgs)
    src = p2.FeatureSource(terr, lc, p2.Lines(list(roads.geometry.values)), p2.Lines(rivers))
    complete = pts[fx.FEATURES].notna().all(axis=1).to_numpy()
    water_pt = (pts['landcover_2015'] == p2.WATER).to_numpy()
    chk_pts = pts[complete & ~water_pt].reset_index(drop=True)
    chk = p2.raster_check(src, chk_pts)
    rc = {'pass': not bool(chk['fail'].any()), 'n_points_checked': len(chk_pts),
          'n_excluded_nan_features': int((~complete).sum()), 'n_excluded_water_class80': int((complete & water_pt).sum()),
          'table': chk.to_dict('records'), 'grids': grids_ee}
    pc.write_parquet(OUT / f'{P}raster_check.parquet', chk, plan_hash)
    print(chk.to_string(), flush=True)
    disk.append(pc.disk_log('after raster check'))
    res = {'milestone': 'lsa2_5 2017-08-02 exploratory', 'status': 'EXPLORATORY', 'generated_utc': pc.now(),
           'plan': PLAN.as_posix(), 'plan_commit': plan_hash, 'git_head': pc.git_head(),
           'temporal': {'earliest_pre_image': earliest, 'branch': branch,
                        'table2_rows': tab[['District', 'satellite', 'pre_image', 'post_image', 'footprint_ids',
                                            'n_total', 'n_outside_own_footprint', 'n_ambiguous',
                                            'n_assigned_in_domain']].to_dict('records')},
           'raster_check': rc}
    if not rc['pass']:
        res['status'] = 'STOP: raster check failed'
        pc.write_json(OUT / f'{P}result.json', res)
        raise SystemExit('STOP: raster check failed; no capture computed')

    # map, thresholds
    print('map', flush=True)
    grid, g, sc_valid, mstats, pix_sector = score_map(src, area_utm, model, cats)
    t, area = p2.thresholds(sc_valid)
    sp, cp = OUT / f'{P}score_2018model_on_2017-08-02.tif', OUT / f'{P}classes_2018model_on_2017-08-02.tif'
    p2.write_tif(sp, g, grid, 'float32', np.nan)
    p2.write_tif(cp, p2.classify(g, t), grid, 'uint8', 0)
    for pth in (sp, cp):
        pc.tag_tif(pth, plan_hash)
    disk.append(pc.disk_log('after map'))

    # (v) capture: full set and COOLR subset
    full = pos.reset_index(drop=True)
    sub = full[full['amatya_id'].astype(int).isin(coolr_ids)].reset_index(drop=True)
    cap = pd.DataFrame(capture_set('full set', full, g, grid, t, area) + capture_set('COOLR subset', sub, g, grid, t, area))
    r20 = cap[(cap['set'] == 'full set') & np.isclose(cap['top_q'], 0.20)].iloc[0]
    rule = 'ABOVE_CHANCE' if r20['lift_ci95_lo'] > 1 else 'INCONCLUSIVE'

    # (vi) aspect sectors and sun geometry (descriptive)
    s5 = pts['slope'].to_numpy(float) >= asp.SLOPE_A1
    pos_sector = np.bincount(asp.sector_of(pts['aspect'].to_numpy(float)[s5 & np.isfinite(pts['aspect'].to_numpy(float))]),
                             minlength=8)
    sec = pd.DataFrame({'sector': asp.SECTORS, 'sector_centre_deg': [45.0 * j for j in range(8)], 'n_pos': pos_sector,
                        'n_pix': pix_sector})
    sec['share_pos'] = sec['n_pos'] / sec['n_pos'].sum()
    sec['share_pix'] = sec['n_pix'] / sec['n_pix'].sum()
    sec['ratio'] = sec['share_pos'] / sec['share_pix']
    dates = asp.post_dates()
    fps = gpd.read_file(asp.FOOTPRINTS)
    fid, clon, clat, nmulti = asp.footprint_centroids(full, fps)
    dused = full['district'].map(lambda x: dates[x]['used'])
    az, el = asp.noaa_sun(pd.to_datetime(dused + ' ' + SUN_UTC, utc=True), clat, clon)
    sun = {'post_dates': sorted(set(dused)), 'median_azimuth_deg': float(np.median(az)),
           'median_elevation_deg': float(np.median(el)), 'n_positives_multi_footprint': nmulti,
           'per_district': {d: {'post_date': dates[d]['used'], 'median_azimuth_deg': float(np.median(az[(full['district'] == d).to_numpy()]))}
                            for d in sorted(full['district'].unique())}}

    LOG.extend([
        'Sun geometry: post-hoc 2 A2 method and assumptions (District post-image date from the lsa2_2 Table 2 '
        'transcription; nominal 10:30 UTC+7; NOAA algorithm, pvlib not installed; footprint centroid of the '
        'lowest-index own-District footprint).',
        f'{nmulti} positives lie in more than one own-District footprint; the lowest-index footprint is used.',
        'Capture denominator: all positives of the set; positives on masked pixels count as not captured (part 2 capture()).',
        f'Raster check scope: positives with complete point features and not on class 80 '
        f'({rc["n_excluded_nan_features"]} excluded for NaN, {rc["n_excluded_water_class80"]} for class 80).',
        'Event setup (lsa2_3 code) wrote its files to results/lsa2_5/; the positives file is renamed to the lsa2_5 prefix.'])
    if setup is None:
        LOG.append('lsa2_3 event-setup JSON not written (OSM completeness step failed); per-District counts are taken '
                   'from the lsa2_2 event table.')

    res |= {'study_area': {'path': area_path.as_posix(), 'sha256': p2.sha256(area_path),
                           'area_km2': float(area_utm.area / 1e6),
                           'footprint_ids': (setup or {}).get('study_area', {}).get('footprint_ids') or
                           ','.join(str(x) for x in tab['footprint_ids'])},
            'osm_completeness': (setup or {}).get('osm_completeness'), 'osm_completeness_error': compl_err,
            'positives': {'n_full': int(len(full)), 'n_in_area': int(in_area.sum()),
                          'n_outside_area': int((~in_area).sum()),
                          'n_on_masked': int(cap[cap['set'] == 'full set']['n_on_masked_or_outside'].iloc[0]),
                          'per_district_setup': (setup or {}).get('per_district'), 'n_coolr_subset': int(len(sub))},
            'coolr': coolr_info, 'point_extraction': pmeta, 'map': mstats,
            'thresholds': [{'top_q': q, 'threshold_score': t[q], 'realised_area_share': area[q]} for q in p2.QS],
            'capture': cap.to_dict('records'), 'rule': rule, 'rule_definition': 'ABOVE_CHANCE if lift lower CI > 1 at top 20% (full set)',
            'aspect_sectors': sec.to_dict('records'), 'sun': sun, 'log': LOG,
            'model': {'path': MODEL.as_posix(), 'sha256': p2.sha256(MODEL), 'match_check': mc.stdout.strip()}}
    pc.write_parquet(OUT / f'{P}capture.parquet', cap, plan_hash)
    pc.write_parquet(OUT / f'{P}aspect_sectors.parquet', sec, plan_hash)
    pc.write_parquet(OUT / f'{P}thresholds.parquet', pd.DataFrame(res['thresholds']), plan_hash)
    pts_out = pts.drop(columns=[c for c in pts.columns if c == 'geometry'])
    pts_out['in_coolr_subset'] = pts_out['amatya_id'].astype(int).isin(coolr_ids)
    pc.write_parquet(OUT / f'{P}positives_features.parquet', pts_out, plan_hash)
    env = ev.environment()
    env['temp_dirs'] = {k: os.environ[k] for k in ('TMP', 'TEMP', 'JOBLIB_TEMP_FOLDER')}
    env['plan_commit'] = plan_hash
    pc.write_json(OUT / f'{P}environment.json', env)
    disk.append(pc.disk_log('end'))
    res['disk'] = disk
    res['runtime_s'] = round(time.perf_counter() - t0, 1)
    pc.write_json(OUT / f'{P}result.json', res)
    text = report(res, cap, sec)
    pc.write_text(OUT / f'{P}report.md', text)
    pc.write_text(Path('reports') / f'{P}report.md', text)
    names = sorted(p.name for p in OUT.glob(f'{P}*') if p.is_file() and 'STOP' not in p.name
                   and p.name != f'{P}artifact_manifest.parquet')
    man = pd.DataFrame([{'path': (OUT / n).as_posix(), 'sha256': p2.sha256(OUT / n), 'bytes': (OUT / n).stat().st_size}
                        for n in names])
    pc.write_parquet(OUT / f'{P}artifact_manifest.parquet', man, plan_hash)
    MIRROR.mkdir(parents=True, exist_ok=True)
    for n in names + [f'{P}artifact_manifest.parquet']:
        if n.endswith('.tif') and (OUT / n).stat().st_size > 20 * 1024 * 1024:
            continue
        shutil.copyfile(OUT / n, MIRROR / n)
    wd.stop()
    print(text)


if __name__ == '__main__':
    main()
