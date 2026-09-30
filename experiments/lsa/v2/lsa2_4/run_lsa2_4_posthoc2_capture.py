"""lsa2_4 POST-HOC 2, parts B and C: capture-rate uncertainty and dependence of capture (b) on dist_to_road.

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_4/run_lsa2_4_posthoc2_capture.py

Plan (committed before running): artifacts/decisions/lsa2_4_posthoc2_plan.md. Diagnostics only; part 2
thresholds, maps and capture rates are unchanged. B: block bootstrap of capture (b) (and (a), INFLATED) with the
part 2 thresholds fixed. C: 2017-10-10 ExtraTrees without dist_to_road scored on the 2018 raster, own thresholds,
paired against the full 2017 model on the same block draws.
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
import rasterio  # noqa: E402
from shapely.geometry import shape  # noqa: E402

p2 = pc.load_module('p2', pc.HERE / 'run_lsa2_4_part2.py')  # also loads ev (part 1) and fx (lsa2_3)
ev, fx = p2.ev, p2.fx
chk = pc.load_module('chk', pc.HERE / 'check_lsa2_4_posthoc2_model_match.py')

SCRIPT = 'capture'
P = pc.P
CAT = ev.CAT
QS = [0.10, 0.20]
CHUNK = 500_000
MAX_MIRROR_TIF = 20 * 1024 * 1024
TIF = {'a': ev.OUT_DIR / 'lsa2_4_part2_score_final_on_2018-06-23.tif',
       'b': ev.OUT_DIR / 'lsa2_4_part2_score_exploratory_2017model_on_2018-06-23.tif'}
NOROAD_MANIFEST = pc.SENS_DIR / 'lsa_v2_sens_noroad_manifest.json'
NOROAD_MODEL = pc.SENS_DIR / 'lsa_v2_sens_et_noroad_2017-10-10.joblib'
NUMERIC_NOROAD = [f for f in p2.NUMERIC if f != 'dist_to_road']


def read_tif(path, grid_ref):
    with rasterio.open(path) as src:
        a = src.read(1)
        t = src.transform
    assert (t.c, t.f, a.shape[1], a.shape[0]) == (grid_ref['origin_x'], grid_ref['origin_y_top'],
                                                  grid_ref['width'], grid_ref['height']), f'{path}: grid differs'
    return a


def pixel_scores(score_grid, gx0, gy1, pos):
    col = np.floor((pos['x'].to_numpy() - gx0) / p2.PIX).astype(int)
    row = np.floor((gy1 - pos['y'].to_numpy()) / p2.PIX).astype(int)
    H, W = score_grid.shape
    inb = (col >= 0) & (row >= 0) & (col < W) & (row < H)
    s = np.full(len(pos), np.nan)
    s[inb] = score_grid[row[inb], col[inb]]
    return s


# ---------------------------------------------------------------- C: model and map

def fit_noroad(d):
    tr = ev.subset(d['df'], '1:1')
    raw = [f for f in d['features'] if f != 'dist_to_road']
    X = chk.encode(tr, NUMERIC_NOROAD, CAT, d['categories'])
    ref = ev.make_pipeline('ExtraTrees', 17, raw, d['categories']).named_steps['encode'].fit_transform(tr[raw])
    assert np.array_equal(X.to_numpy(), ref), 'no-road encoding differs from the part 1 pipeline'
    y = tr['label'].to_numpy()
    m = ev.make_locked_extra_trees(17).fit(X, y)
    assert m.n_features_in_ == 14
    pc.SENS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(m, NOROAD_MODEL)
    return m, X, y, raw


def feature_source(manifest):
    m18 = manifest['events'][ev.SELECTED]
    area_path = Path(m18['study_area']['path'])
    if p2.sha256(area_path) != m18['study_area']['sha256']:
        sys.exit(f'STOP: study area hash mismatch {area_path}')
    area_wgs = gpd.read_file(area_path).geometry.iloc[0]
    area_utm = gpd.GeoSeries([area_wgs], crs=4326).to_crs(p2.UTM).iloc[0]
    line_bbox = fx.buffered_bbox(area_wgs)
    assert np.allclose(line_bbox, m18['line_bbox_wgs84'], atol=1e-9), 'buffered bbox differs from lsa2_3'
    riv_path = Path(m18['rivers']['path'])
    if p2.sha256(riv_path) != m18['rivers']['sha256']:
        sys.exit(f'STOP: rivers hash mismatch {riv_path}')
    rivers = [shape(f['geometry']) for f in json.loads(riv_path.read_text(encoding='utf-8'))['features']]
    print('reading roads', flush=True)
    roads = fx.read_roads(line_bbox)
    assert len(roads) == m18['roads']['n_ways'], f'{len(roads)} road ways != {m18["roads"]["n_ways"]}'
    terr = p2.ee_window(None, None, None, None, None, None, p2.DATA_DIR / 'lsa2_4_terrain_2018-06-23.npz')
    lc = p2.ee_window(None, None, None, None, None, None, p2.DATA_DIR / 'lsa2_4_landcover_2018-06-23.npz')
    return p2.FeatureSource(terr, lc, p2.Lines(list(roads.geometry.values)), p2.Lines(rivers)), area_utm


def score_map(src, area_utm, full17, noroad, cats17):
    grid = p2.map_grid(area_utm)
    ins = grid['inside']
    xs, ys = grid['XX'][ins], grid['YY'][ins]
    del grid['XX'], grid['YY']
    n = len(xs)
    sc_full, sc_nr = np.full(n, np.nan), np.full(n, np.nan)
    n_water, n_nan = 0, 0
    for i in range(0, n, CHUNK):
        print(f'  map chunk {i // CHUNK + 1}/{(n + CHUNK - 1) // CHUNK}', flush=True)
        f = src.at(xs[i:i + CHUNK], ys[i:i + CHUNK])
        nan_px = f[fx.FEATURES].isna().any(axis=1).to_numpy()
        water = f[CAT].to_numpy() == p2.WATER
        valid = ~nan_px & ~water
        n_water += int(water.sum())
        n_nan += int((nan_px & ~water).sum())
        fv = f[valid]
        idx = np.arange(i, min(i + CHUNK, n))[valid]
        sc_full[idx] = full17.predict_proba(p2.encode(fv, cats17))[:, 1]
        sc_nr[idx] = noroad.predict_proba(chk.encode(fv, NUMERIC_NOROAD, CAT, cats17))[:, 1]
    valid_all = np.isfinite(sc_full)
    grids = {}
    for k, sc in [('full', sc_full), ('noroad', sc_nr)]:
        g = np.full((grid['H'], grid['W']), np.nan, dtype=np.float32)
        g[ins] = sc
        grids[k] = g
    stats = {'n_pixels_in_study_area': int(n), 'n_masked_water_class80': n_water, 'n_masked_nodata': n_nan,
             'n_valid_pixels': int(valid_all.sum())}
    return grid, grids, sc_nr[valid_all], stats


# ---------------------------------------------------------------- report

def report(res, btab, ctab):
    pct = lambda v: f'{100 * v:.1f}%'
    L = ['# lsa2_4 post-hoc 2, parts B and C: capture-rate uncertainty and road sensitivity (POST-HOC)', '',
         f'Date: {res["generated_utc"][:10]}. Plan: `{pc.PLAN_PATH.as_posix()}` ({res["plan_commit"][:7]}), committed '
         'before running. Diagnostics only: part 2 thresholds, maps and capture rates are unchanged. Experimental '
         'prototype; the map ranks pixels and is not a hazard map. Labels: `HISTORICAL_EVENT`.', '',
         '## B. Capture-rate uncertainty (part 2 thresholds fixed)', '',
         f'Scope: the {res["b"]["n_positives"]} positives of 2018-06-23 in {res["b"]["n_blocks"]} 13 km blocks; '
         f'2000 block-bootstrap reps (default_rng(17)); area fixed, so lift CI = capture CI / area. Point captures '
         f'reproduce part 2 exactly: {res["b"]["reproduces_part2"]} (reference: part 2 result JSON; deviation D1, '
         '`artifacts/decisions/lsa2_4_posthoc2_deviations.md`).', '',
         '| Variant | Top | Capture | 95% CI | Real area | Lift | Lift 95% CI |', '|---|---|---|---|---|---|---|']
    for _, r in btab.iterrows():
        L.append(f'| {r["variant"]} | {int(r["top_q"] * 100)}% | {pct(r["capture"])} | [{pct(r["ci95_lo"])}, '
                 f'{pct(r["ci95_hi"])}] | {pct(r["area"])} | {r["lift"]:.2f} | [{r["lift_ci95_lo"]:.2f}, {r["lift_ci95_hi"]:.2f}] |')
    c = res['c']
    L += ['', 'Only (b) is used in text; (a) is in-sample and INFLATED, shown for comparison only.', '',
          '## C. Capture (b) without dist_to_road', '',
          f'2017-10-10 ExtraTrees without dist_to_road (14 encoded columns, random_state 17), fit on all 1:1 rows, '
          f'scored on the 2018-06-23 raster; thresholds recomputed on its own scores. Map gate (full 2017 model on the '
          f'rebuilt features reproduces the part 2 score GeoTIFF exactly): {c["map_gate_pass"]}.', '',
          '| Top | Threshold (no road) | Real area | Capture (no road) | 95% CI | Lift | Capture (full, B) | '
          'Drop (full − no road) | Drop 95% CI | Rule |', '|---|---|---|---|---|---|---|---|---|---|']
    for _, r in ctab.iterrows():
        L.append(f'| {int(r["top_q"] * 100)}% | {r["threshold_noroad"]:.3f} | {pct(r["area_noroad"])} | '
                 f'{pct(r["capture_noroad"])} | [{pct(r["ci95_lo_noroad"])}, {pct(r["ci95_hi_noroad"])}] | '
                 f'{r["lift_noroad"]:.2f} [{r["lift_ci95_lo_noroad"]:.2f}, {r["lift_ci95_hi_noroad"]:.2f}] | '
                 f'{pct(r["capture_full"])} | {100 * r["drop"]:+.1f} pp | [{100 * r["drop_ci95_lo"]:+.1f}, '
                 f'{100 * r["drop_ci95_hi"]:+.1f}] pp | **{r["rule"]}** |')
    if any(ctab['rule'] == 'ROAD_DEPENDENT'):
        L += ['', 'ROAD_DEPENDENT fired: C1 (OSM completeness 0.878 vs 0.565) escalates to a primary caveat on the headline '
              'capture (b).']
    L += ['', 'Rules (plan): ROBUST_TO_ROAD if the drop CI includes 0 or the drop ≤ 5 pp; ROAD_DEPENDENT if the drop '
          '> 10 pp and the CI excludes 0; PARTIAL otherwise.', '',
          '## Model artifact (invariant 7)', '',
          f'`{NOROAD_MODEL.as_posix()}`, manifest `{NOROAD_MANIFEST.as_posix()}` (mirrored to `artifacts/models/sensitivity/`). '
          'Match check:', '', '```', res['c']['match_check_output'], '```', '',
          'Disk: ' + '; '.join(f'{d["stage"]} C {d["C_free_GB"]} GB / D {d["D_free_GB"]} GB' for d in res['disk']), '']
    return '\n'.join(L)


def main():
    t0 = time.perf_counter()
    disk = [pc.disk_log('start')]
    wd = pc.Watchdog(SCRIPT).start()
    plan_hash = pc.plan_commit()
    pc.OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(ev.MANIFEST_PATH.read_text(encoding='utf-8'))
    data = ev.load_datasets(manifest)
    p2res = json.loads((ev.OUT_DIR / 'lsa2_4_part2_result.json').read_text(encoding='utf-8'))
    g = p2res['map']['grid']
    thr = pd.read_csv(ev.OUT_DIR / 'lsa2_4_part2_thresholds.csv')
    cap_p2 = pd.read_csv(ev.OUT_DIR / 'lsa2_4_part2_capture_rates.csv')
    model_of = {'a': ev.SELECTED, 'b': ev.REPLICATION}
    pos = data[ev.SELECTED]['df'].query('label == 1').reset_index(drop=True)
    assert len(pos) == 1149

    # B: part 2 scores at positives, thresholds fixed
    print('B', flush=True)
    hits, t_fixed, area_fixed = {}, {}, {}
    for v in ('a', 'b'):
        s = pixel_scores(read_tif(TIF[v], g), g['origin_x'], g['origin_y_top'], pos)
        for q in QS:
            r = thr[(thr['model'] == model_of[v]) & (np.isclose(thr['top_q'], q))].iloc[0]
            t_fixed[v, q], area_fixed[v, q] = float(r['threshold_score']), float(r['realised_area_share'])
            hits[v, q] = (s >= t_fixed[v, q]).astype(float)
    # D1: exact equality against the part 2 result JSON (full repr); the CSV (16 significant digits) within 1e-15
    reproduces = True
    for v, row, rj in zip(('a', 'b'), cap_p2.itertuples(), p2res['capture_rates']):
        assert row.variant.startswith(f'({v})') and rj['variant'].startswith(f'({v})')
        for q in QS:
            got = float(np.sum(hits[v, q]) / len(pos))
            key = f'capture_top{int(q * 100)}'
            reproduces &= (got == float(rj[key])) and abs(got - float(getattr(row, key))) <= 1e-15
    if not reproduces:
        raise SystemExit('STOP: point captures do not reproduce part 2 capture_rates.csv')
    groups = ev.assign_spatial_blocks(pos, lon_col='lon', lat_col='lat', block_size_m=pc.BLOCK_M).to_numpy()
    ub, member, W = pc.block_draws(groups)
    cnt = W @ pc.block_sums(member, len(ub), np.ones(len(pos)))

    def boot(h):
        return (W @ pc.block_sums(member, len(ub), h)) / cnt

    brows, boot_b = [], {}
    for v, label in [('b', '(b) out-of-event: 2017 model on 2018 raster — used in text'),
                     ('a', '(a) in-sample: 2018 model — INFLATED, comparison only')]:
        for q in QS:
            bb = boot(hits[v, q])
            if v == 'b':
                boot_b[q] = bb
            lo, hi, nv = pc.ci(bb)
            cap, area = float(hits[v, q].mean()), area_fixed[v, q]
            brows.append({'variant': label, 'model': model_of[v], 'top_q': q, 'threshold': t_fixed[v, q],
                          'capture': cap, 'ci95_lo': lo, 'ci95_hi': hi, 'area': area, 'lift': cap / area,
                          'lift_ci95_lo': lo / area, 'lift_ci95_hi': hi / area, 'n_blocks': int(len(ub)),
                          'n_positives': len(pos), 'n_boot_valid': nv})
    btab = pd.DataFrame(brows)
    disk.append(pc.disk_log('after B'))

    # C: no-road model, map, thresholds, paired bootstrap
    print('C: fit', flush=True)
    d17 = data[ev.REPLICATION]
    noroad, Xtr, ytr, raw = fit_noroad(d17)
    full17 = joblib.load(p2.MODEL_DIR / f'lsa_v2_et_{ev.REPLICATION}.joblib')
    src, area_utm = feature_source(manifest)
    print('C: map', flush=True)
    grid, grids, sc_nr_valid, stats = score_map(src, area_utm, full17, noroad, d17['categories'])
    disk.append(pc.disk_log('after C map'))
    ref_b = read_tif(TIF['b'], g)
    gate = bool(np.array_equal(grids['full'], ref_b, equal_nan=True))
    stats_match = all(stats[k] == p2res['map'][k] for k in stats)
    c_res = {'map_gate_pass': gate, 'map_stats': stats, 'map_stats_equal_part2': stats_match}
    if not (gate and stats_match):
        n_diff = int(np.sum(~((grids['full'] == ref_b) | (np.isnan(grids['full']) & np.isnan(ref_b)))))
        c_res['n_pixels_differing'] = n_diff
        pc.write_json(pc.OUT_DIR / f'{P}capture_STOP_C.json', {'status': 'STOP C: map gate failed', **c_res})
        raise SystemExit(f'STOP C: rebuilt full-model map differs from part 2 ({n_diff} pixels; stats equal {stats_match})')
    t_nr, area_nr = p2.thresholds(sc_nr_valid)
    s_nr = pixel_scores(grids['noroad'], grid['gx0'], grid['gy1'], pos)
    tag = 'noroad_2017model_on_2018-06-23'
    sp, cp = pc.OUT_DIR / f'{P}score_{tag}.tif', pc.OUT_DIR / f'{P}classes_{tag}.tif'
    p2.write_tif(sp, grids['noroad'], grid, 'float32', np.nan)
    p2.write_tif(cp, p2.classify(grids['noroad'], t_nr), grid, 'uint8', 0)
    for p in (sp, cp):
        pc.tag_tif(p, plan_hash)
    rasters = {k: {'path': p.as_posix(), 'sha256': p2.sha256(p), 'bytes': p.stat().st_size}
               for k, p in [('score_tif', sp), ('class_tif', cp)]}
    del grids
    crows, rule_out = [], {}
    for q in QS:
        h = (s_nr >= t_nr[q]).astype(float)
        bb = boot(h)
        lo, hi, _ = pc.ci(bb)
        drop_b = boot_b[q] - bb
        dlo, dhi, nv = pc.ci(drop_b)
        cap_full, cap = float(hits['b', q].mean()), float(h.mean())
        drop = cap_full - cap
        if (dlo <= 0 <= dhi) or drop <= 0.05:
            rule = 'ROBUST_TO_ROAD'
        elif drop > 0.10 and not (dlo <= 0 <= dhi):
            rule = 'ROAD_DEPENDENT'
        else:
            rule = 'PARTIAL'
        rule_out[f'top{int(q * 100)}'] = rule
        crows.append({'top_q': q, 'threshold_noroad': t_nr[q], 'area_noroad': area_nr[q], 'capture_noroad': cap,
                      'ci95_lo_noroad': lo, 'ci95_hi_noroad': hi, 'lift_noroad': cap / area_nr[q],
                      'lift_ci95_lo_noroad': lo / area_nr[q], 'lift_ci95_hi_noroad': hi / area_nr[q],
                      'capture_full': cap_full, 'area_full': area_fixed['b', q], 'drop': drop, 'drop_ci95_lo': dlo,
                      'drop_ci95_hi': dhi, 'n_boot_valid': nv, 'n_blocks': int(len(ub)),
                      'n_noroad_on_masked': int((~np.isfinite(s_nr)).sum()), 'rule': rule})
    ctab = pd.DataFrame(crows)
    thr_nr = pd.DataFrame([{'model': 'noroad 2017-10-10', 'map': '2018-06-23 study area', 'top_q': q,
                            'threshold_score': t_nr[q], 'realised_area_share': area_nr[q]} for q in p2.QS])

    # manifest + match check (invariant 7)
    ph, _ = p2.pred_hash(NOROAD_MODEL, Xtr)
    entry = {'role': 'sensitivity only (post-hoc 2 C); never replaces the primary or part 2 models',
             'path': NOROAD_MODEL.as_posix(), 'sha256': p2.sha256(NOROAD_MODEL),
             'training_dataset': {'path': d17['path'], 'sha256': d17['sha256'], 'rows': 'ratio_set == "1:1"'},
             'n_pos': int(ytr.sum()), 'n_neg': int((ytr == 0).sum()),
             'feature_names_in_': list(noroad.feature_names_in_), 'n_features_in_': int(noroad.n_features_in_),
             'n_features_in_expected': 14, 'raw_features_ordered': raw,
             'encoding': {'numeric_ordered': NUMERIC_NOROAD, 'derived': {}},
             'one_hot': {'feature': CAT, 'categories': d17['categories'], 'other_column': f'{CAT}_other',
                         'rule': 'S2; classes not in the list -> other'},
             'estimator': 'sklearn.ensemble.ExtraTreesClassifier', 'params': noroad.get_params(),
             'threshold_method': 'np.quantile(2018-06-23 study-area pixel scores of this model, 1 - q, method="higher"); '
                                 'top q if score >= t_q (part 2 thresholds())',
             'thresholds_on_2018_study_area': {f'top_{int(q * 100)}pct': t_nr[q] for q in p2.QS},
             'realised_area_share': {f'top_{int(q * 100)}pct': area_nr[q] for q in p2.QS},
             'map_rasters': rasters, 'training_prediction_sha256': ph,
             'training_prediction_hash_method': 'sha256 of predict_proba(X_train)[:, 1] as little-endian float64, n_jobs=1'}
    mm = {'milestone': 'lsa2_4 post-hoc 2', 'generated_utc': pc.now(), 'git_head': pc.git_head(),
          'plan': f'{pc.PLAN_PATH.as_posix()} ({plan_hash})', 'provenance': 'HISTORICAL_EVENT',
          'note': 'Sensitivity model. Experimental prototype; not field-validated; no operational use.',
          'models': {'noroad_2017-10-10': entry}}
    pc.write_json(NOROAD_MANIFEST, mm)
    pc.ART_SENS_DIR.mkdir(parents=True, exist_ok=True)
    pc.write_json(pc.ART_SENS_DIR / NOROAD_MANIFEST.name, mm)
    r = subprocess.run([sys.executable, str(pc.HERE / 'check_lsa2_4_posthoc2_model_match.py'), str(NOROAD_MANIFEST)],
                       capture_output=True, text=True)
    match_out = (r.stdout + r.stderr).strip()
    print(match_out, flush=True)
    if r.returncode != 0:
        raise SystemExit('STOP: no-road model match check failed')
    c_res |= {'thresholds_noroad': thr_nr.to_dict('records'), 'rules': rule_out, 'match_check_output': match_out,
              'match_check_returncode': r.returncode, 'manifest': NOROAD_MANIFEST.as_posix(), 'rasters': rasters}

    res = {'milestone': 'lsa2_4 post-hoc 2, parts B and C', 'status': 'POST-HOC', 'generated_utc': pc.now(),
           'plan': pc.PLAN_PATH.as_posix(), 'plan_commit': plan_hash, 'git_head': pc.git_head(),
           'b': {'n_positives': len(pos), 'n_blocks': int(len(ub)), 'reproduces_part2': reproduces,
                 'bootstrap': {'reps': pc.BOOT_REPS, 'seed': pc.BOOT_SEED, 'block_m': pc.BLOCK_M},
                 'table': btab.to_dict('records')},
           'c': c_res | {'table': ctab.to_dict('records')}}
    pc.write_parquet(pc.OUT_DIR / f'{P}capture_b.parquet', btab, plan_hash)
    pc.write_parquet(pc.OUT_DIR / f'{P}capture_c_noroad.parquet', ctab, plan_hash)
    pc.write_parquet(pc.OUT_DIR / f'{P}capture_c_thresholds_noroad.parquet', thr_nr, plan_hash)
    pc.write_text(pc.OUT_DIR / f'{P}capture_model_match_check.txt', f'plan_commit: {plan_hash}\n' + match_out + '\n')
    env = ev.environment()
    env['packages'] |= {'rasterio': rasterio.__version__, 'joblib': joblib.__version__}
    env['temp_dirs'] = {k: pc.os.environ[k] for k in ('TMP', 'TEMP', 'JOBLIB_TEMP_FOLDER')}
    env['plan_commit'] = plan_hash
    pc.write_json(pc.OUT_DIR / f'{P}capture_environment.json', env)
    disk.append(pc.disk_log('end'))
    res['disk'] = disk
    res['runtime_s'] = round(time.perf_counter() - t0, 1)
    pc.write_json(pc.OUT_DIR / f'{P}capture_result.json', res)
    text = report(res, btab, ctab)
    pc.write_text(pc.OUT_DIR / f'{P}capture_report.md', text)
    pc.write_text(pc.REPORTS_DIR / f'{P}capture_report.md', text)
    names = sorted(p.name for p in pc.OUT_DIR.glob(f'{P}*') if p.is_file()
                   and ('capture' in p.name or tag in p.name) and 'STOP' not in p.name
                   and p.name != f'{P}capture_artifact_manifest.parquet')
    man = pd.DataFrame([{'path': (pc.OUT_DIR / n).as_posix(), 'sha256': p2.sha256(pc.OUT_DIR / n),
                         'bytes': (pc.OUT_DIR / n).stat().st_size, 'plan_commit': plan_hash} for n in names]
                       + [{'path': p.as_posix(), 'sha256': p2.sha256(p), 'bytes': p.stat().st_size, 'plan_commit': plan_hash}
                          for p in sorted(pc.SENS_DIR.glob('lsa_v2_sens_*noroad*'))])
    pc.write_parquet(pc.OUT_DIR / f'{P}capture_artifact_manifest.parquet', man, plan_hash)
    big = [n for n in names if n.endswith('.tif') and (pc.OUT_DIR / n).stat().st_size > MAX_MIRROR_TIF]
    pc.mirror([n for n in names if n not in big] + [f'{P}capture_artifact_manifest.parquet'])
    wd.stop()
    print(text)


if __name__ == '__main__':
    main()
