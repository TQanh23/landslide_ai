"""lsa2_3: negative sampling per artifacts/decisions/lsa2_3_preregistration.md, section 2.

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_3/run_lsa2_3_negative_sampling.py --event 2018-06-23 --n 3447

--n is the target number of negatives (the full run uses 3 * N_pos = 3447). The script keeps
ceil(1.2 * n) accepted points in draw order (20% oversample to absorb later feature-extraction
failures); the first n are flagged in_target. Because draws are i.i.d. uniform, draw order is a
random order: the 1:1 set is the first N_pos rows and the 1:3 set is all 3 * N_pos rows (nested).

Candidates are drawn uniformly (area-uniform, EPSG:32648) inside the study area and rejected if
  - within 250 m of any Amatya point (any district/date) or any COOLR record (any source/date)
  - COPERNICUS/Landcover/100m/Proba-V-C3/Global/2015 discrete_classification == 80 (permanent water)
  - the land-cover lookup returns no value
Every batch is logged. A shortfall is reported, never dropped silently.
"""
import argparse
import hashlib
import json
import math
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

sys.path.insert(0, str(Path.cwd()))
from src.lsa.evaluation.spatial_cv import UTM_CRS  # noqa: E402

# study area per event; 2017-10-10 hash comes from its event-setup report
STUDY_AREA = {'2018-06-23': (Path('results/lsa2_2/lsa2_2_study_area_amatya.geojson'),
                             'd4bb138da01ea42f38e71a6c3dbdf5c76dea426d92a568e5d3b7b7e02958958b'),
              '2017-10-10': (Path('results/lsa2_3/lsa2_3_study_area_2017-10-10.geojson'), None)}
EE_BATCH = 500
AMATYA_ZIP = Path('data/lsa2_2/amatya2022_Landslides_LMR.zip')
AMATYA_ZIP_SHA256 = 'e20b3dcbda1807af766791e3b39e1b65034a1654c45537209c6b2ce13c1c70f2'
COOLR_PATH = Path('satelite_data/data/landslide_inventory/landslide_events_vietnam_coolr.csv')
LC_ASSET = 'COPERNICUS/Landcover/100m/Proba-V-C3/Global/2015'
LC_BAND = 'discrete_classification'
LC_SCALE_M = 100
WATER_CLASS = 80
EXCLUSION_M = 250
SEED = 17
OVERSAMPLE = 1.2
MAX_BATCHES = 50
EE_PROJECT = 'annular-text-470908-b6'
OUT_DIR = Path('results/lsa2_3')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def label_points_utm():
    """All Amatya points and all COOLR records, EPSG:32648."""
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(AMATYA_ZIP).extractall(tmp)
        amatya = gpd.read_file(Path(tmp) / 'Landslides_LMR/Landslides_LMR.shp').to_crs(UTM_CRS)
    coolr = pd.read_csv(COOLR_PATH, low_memory=False, usecols=['event_lon', 'event_lat'])
    coolr = gpd.GeoDataFrame(geometry=gpd.points_from_xy(coolr['event_lon'], coolr['event_lat']),
                             crs=4326).to_crs(UTM_CRS)
    return amatya.geometry, coolr.geometry


def lc_class(points_utm):
    """Land-cover class at each point (None where the lookup returns nothing).

    Chunks of EE_BATCH points; a failed chunk is retried once, then the error propagates."""
    wgs = gpd.GeoSeries(points_utm, crs=UTM_CRS).to_crs(4326)
    img = ee.Image(LC_ASSET).select(LC_BAND)
    vals = {}
    for start in range(0, len(wgs), EE_BATCH):
        chunk = wgs.iloc[start:start + EE_BATCH]
        fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([p.x, p.y]), {'i': start + k})
                                   for k, p in enumerate(chunk)])
        for attempt in (1, 2):
            try:
                out = img.reduceRegions(collection=fc, reducer=ee.Reducer.first(), scale=LC_SCALE_M).getInfo()
                break
            except Exception:
                if attempt == 2:
                    raise
        vals.update({f['properties']['i']: f['properties'].get('first') for f in out['features']})
    return [vals.get(i) for i in range(len(wgs))]


def write_json(path, obj):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, indent=2)
        f.write('\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--event', default='2018-06-23', choices=sorted(STUDY_AREA))
    ap.add_argument('--n', type=int, required=True, help='target number of negatives')
    args = ap.parse_args()
    event, n_target = args.event, args.n
    n_keep = math.ceil(OVERSAMPLE * n_target)
    tag = f'test{n_target}' if n_target < 100 else event
    STUDY_AREA_PATH, STUDY_AREA_SHA256 = STUDY_AREA[event]
    if STUDY_AREA_SHA256 is None:
        setup = json.loads(Path(f'results/lsa2_3/lsa2_3_event_setup_{event}.json').read_text(encoding='utf-8'))
        STUDY_AREA_SHA256 = setup['study_area']['sha256']
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    for path, expected in ((STUDY_AREA_PATH, STUDY_AREA_SHA256), (AMATYA_ZIP, AMATYA_ZIP_SHA256)):
        if sha256(path) != expected:
            sys.exit(f'STOP: SHA256 mismatch for {path}')
    ee.Initialize(project=EE_PROJECT)

    area = gpd.read_file(STUDY_AREA_PATH).to_crs(UTM_CRS).geometry.iloc[0]
    shapely.prepare(area)
    amatya, coolr = label_points_utm()
    labels = np.concatenate([shapely.get_coordinates(amatya.values), shapely.get_coordinates(coolr.values)])
    tree = shapely.STRtree(shapely.points(labels))
    minx, miny, maxx, maxy = area.bounds
    rng = np.random.default_rng(SEED)

    accepted, log = [], []
    draw_index = 0
    for batch in range(1, MAX_BATCHES + 1):
        need = n_keep - len(accepted)
        if need <= 0:
            break
        requested = max(need * 2, 10)
        # uniform in the study area: bbox draws, keep those inside the polygon
        xy = []
        while len(xy) < requested:
            cand = np.column_stack([rng.uniform(minx, maxx, requested), rng.uniform(miny, maxy, requested)])
            inside = shapely.contains_xy(area, cand[:, 0], cand[:, 1])
            xy.extend(cand[inside].tolist())
        xy = np.asarray(xy[:requested])
        pts = shapely.points(xy)
        near = np.zeros(len(pts), dtype=bool)
        idx_in, _ = tree.query(pts, predicate='dwithin', distance=EXCLUSION_M)
        near[np.unique(idx_in)] = True
        ok = ~near
        lc = [None] * len(pts)
        try:
            lc_ok = lc_class(pts[ok])
        except Exception as exc:  # EE failure: log and retry in the next batch
            log.append({'batch': batch, 'requested': requested, 'returned': 0, 'failed': requested,
                        'fail_exclusion_250m': int(near.sum()), 'fail_permanent_water': 0,
                        'fail_lc_missing': 0, 'fail_ee_error': int(ok.sum()), 'reason': f'EE error: {exc}'[:200]})
            continue
        for j, v in zip(np.flatnonzero(ok), lc_ok):
            lc[j] = v
        water = np.array([v == WATER_CLASS for v in lc])
        missing = ok & np.array([v is None for v in lc])
        good = ok & ~water & ~missing
        for j in range(len(pts)):
            draw_index += 1
            if good[j]:
                accepted.append({'draw_index': draw_index, 'x': xy[j, 0], 'y': xy[j, 1], 'lc2015_class': int(lc[j])})
        log.append({'batch': batch, 'requested': requested, 'returned': int(good.sum()),
                    'failed': int((~good).sum()), 'fail_exclusion_250m': int(near.sum()),
                    'fail_permanent_water': int((ok & water).sum()), 'fail_lc_missing': int(missing.sum()),
                    'fail_ee_error': 0, 'reason': ''})

    accepted = accepted[:n_keep]
    shortfall = n_keep - len(accepted)
    df = pd.DataFrame(accepted)
    df.insert(0, 'neg_order', np.arange(1, len(df) + 1))
    df['in_target'] = df['neg_order'] <= n_target
    gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df['x'], df['y']), crs=UTM_CRS)
    wgs = gdf.to_crs(4326)
    gdf['lon'], gdf['lat'] = wgs.geometry.x.values, wgs.geometry.y.values
    gdf['provenance'] = 'HISTORICAL_EVENT_NEGATIVE_SAMPLE'

    # ---- independent verification
    nn_idx, nn_dist = tree.query_nearest(gdf.geometry.values, return_distance=True, all_matches=False)
    dist = np.full(len(gdf), np.nan)
    dist[nn_idx[0]] = nn_dist
    gdf['dist_nearest_label_m'] = dist
    lc_check = lc_class(gdf.geometry.values)
    checks = {
        'all_inside_study_area': bool(shapely.contains(area, gdf.geometry.values).all()),
        'min_dist_to_amatya_or_coolr_m': float(dist.min()),
        'none_within_250m': bool((dist >= EXCLUSION_M).all()),
        'none_on_class_80_recheck': bool(all(v is not None and v != WATER_CLASS for v in lc_check)),
        'lc_recheck_matches_sampling': bool(list(gdf['lc2015_class']) == lc_check),
        'n_label_points_in_exclusion_set': int(len(labels)),
    }
    runtime = time.perf_counter() - t0

    out = OUT_DIR / f'lsa2_3_negatives_{tag}.geojson'
    gdf.drop(columns=['x', 'y']).to_crs(4326).to_file(out, driver='GeoJSON')
    pd.DataFrame(log).to_csv(OUT_DIR / f'lsa2_3_negatives_{tag}_batch_log.csv', index=False, lineterminator='\n')
    run = {
        'event': event, 'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'params': {'n_target': n_target, 'n_keep_oversampled': n_keep, 'seed': SEED, 'oversample': OVERSAMPLE,
                   'exclusion_m': EXCLUSION_M, 'lc_asset': LC_ASSET, 'water_class': WATER_CLASS,
                   'lc_scale_m': LC_SCALE_M},
        'inputs': {'study_area': {'path': STUDY_AREA_PATH.as_posix(), 'sha256': STUDY_AREA_SHA256},
                   'amatya_zip': {'path': AMATYA_ZIP.as_posix(), 'sha256': AMATYA_ZIP_SHA256},
                   'coolr': {'path': COOLR_PATH.as_posix(), 'sha256': sha256(COOLR_PATH)}},
        'n_accepted': int(len(gdf)), 'shortfall': int(shortfall), 'n_batches': len(log),
        'checks': checks, 'runtime_s': round(runtime, 1),
        'output': {'path': out.as_posix(), 'sha256': sha256(out)},
    }
    write_json(OUT_DIR / f'lsa2_3_negatives_{tag}_run.json', run)
    print(json.dumps(run, indent=2))
    print(pd.DataFrame(log).to_string())
    if shortfall:
        print(f'WARNING: shortfall of {shortfall} points')


if __name__ == '__main__':
    main()
