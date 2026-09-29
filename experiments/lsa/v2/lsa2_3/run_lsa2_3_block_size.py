"""lsa2_3: CV block size from feature variograms (pre-registration section 4; specification S5).

Run from the repo root (after run_lsa2_3_feature_extraction.py for the event):

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_3/run_lsa2_3_block_size.py --event 2018-06-23

Features only, no labels: continuous features are sampled on a 500 m grid over the study area,
empirical semivariograms are computed with 500 m lag bins up to half the study-area bbox diagonal,
and a spherical model (nugget, partial sill, range) is fitted by least squares weighted by pair
counts. Primary block size = median practical range, rounded up to the nearest 1 km. Positive N_eff
is reported at the primary size and at 5 km / 2 km (sensitivity only). No model is fitted.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import pyproj
import shapely
from scipy.optimize import curve_fit
from shapely.geometry import shape

sys.path.insert(0, str(Path.cwd()))
from src.lsa.evaluation.spatial_cv import UTM_CRS, assign_spatial_blocks  # noqa: E402

_spec = importlib.util.spec_from_file_location('fx', 'experiments/lsa/v2/lsa2_3/run_lsa2_3_feature_extraction.py')
fx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fx)

GRID_M = 500
LAG_M = 500
CONTINUOUS = ['elevation', 'slope', 'roughness', 'clay', 'gamma', 'dist_to_river', 'dist_to_road']
FAIL_RANGE_FRACTION = 0.99
PAIR_CHUNK = 400
OUT_DIR = Path('results/lsa2_3')


def spherical(h, c0, c1, a):
    r = np.minimum(h / a, 1.0)
    return c0 + c1 * (1.5 * r - 0.5 * r ** 3)


def grid_points(area_utm):
    minx, miny, maxx, maxy = area_utm.bounds
    xs = np.arange(math.floor(minx / GRID_M) * GRID_M + GRID_M / 2, maxx, GRID_M)
    ys = np.arange(math.floor(miny / GRID_M) * GRID_M + GRID_M / 2, maxy, GRID_M)
    gx, gy = np.meshgrid(xs, ys)
    gx, gy = gx.ravel(), gy.ravel()
    inside = shapely.contains_xy(area_utm, gx, gy)
    return gx[inside], gy[inside]


def empirical_variograms(x, y, values, max_lag):
    """Semivariance per lag bin for each column of `values` (NaN pairs skipped per feature)."""
    n_bins = int(math.ceil(max_lag / LAG_M))
    sums = np.zeros((values.shape[1], n_bins))
    counts = np.zeros((values.shape[1], n_bins))
    valid = ~np.isnan(values)
    for s in range(0, len(x), PAIR_CHUNK):
        e = min(s + PAIR_CHUNK, len(x))
        d = np.hypot(x[s:e, None] - x[None, :], y[s:e, None] - y[None, :])
        b = (d // LAG_M).astype(np.int64)
        keep = (d > 0) & (b < n_bins)
        bk = b[keep]
        for k in range(values.shape[1]):
            diff = values[s:e, k][:, None] - values[None, :, k]
            ok = valid[s:e, k][:, None] & valid[None, :, k]
            sel = ok[keep]
            sq = diff[keep][sel] ** 2
            sums[k] += np.bincount(bk[sel], weights=sq, minlength=n_bins)
            counts[k] += np.bincount(bk[sel], minlength=n_bins)
    with np.errstate(invalid='ignore', divide='ignore'):
        gamma = sums / (2.0 * counts)
    centers = (np.arange(n_bins) + 0.5) * LAG_M
    return centers, gamma, counts


def fit_spherical(h, g, n, max_lag):
    m = n > 0
    h, g, n = h[m], g[m], n[m]
    p0 = [max(float(g[0]), 0.0), max(float(g.max() - g[0]), 1e-12), max_lag / 3]
    try:
        popt, _ = curve_fit(spherical, h, g, p0=p0, sigma=1.0 / np.sqrt(n),
                            bounds=([0, 0, 1.0], [np.inf, np.inf, max_lag]), maxfev=20000)
    except Exception as exc:
        return {'status': 'FAIL_OPTIMIZER', 'reason': f'{type(exc).__name__}: {exc}'[:160],
                'range_m': float(max_lag), 'nugget': None, 'partial_sill': None}
    c0, c1, a = (float(v) for v in popt)
    status = 'FAIL_RANGE_AT_BOUND' if a >= FAIL_RANGE_FRACTION * max_lag else 'OK'
    return {'status': status, 'range_m': float(max_lag) if status != 'OK' else a,
            'fitted_range_m': a, 'nugget': c0, 'partial_sill': c1}


def n_eff(df, size_m):
    b = assign_spatial_blocks(df, lon_col='lon', lat_col='lat', block_size_m=size_m)
    nb = b.value_counts().to_numpy(dtype=float)
    return {'block_size_m': int(size_m), 'n_blocks': int(len(nb)), 'n_eff': float(nb.sum() ** 2 / (nb ** 2).sum()),
            'largest_block_share': float(nb.max() / nb.sum())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--event', required=True)
    event = ap.parse_args().event
    t0 = time.perf_counter()
    ee.Initialize(project=fx.EE_PROJECT)

    area_path = fx.study_area_path(event)
    area_wgs = gpd.read_file(area_path).geometry.iloc[0]
    area_utm = gpd.GeoSeries([area_wgs], crs=4326).to_crs(UTM_CRS).iloc[0]
    shapely.prepare(area_utm)
    bbox = fx.bbox_of(area_wgs)
    gx, gy = grid_points(area_utm)
    lon, lat = pyproj.Transformer.from_crs(UTM_CRS, 'EPSG:4326', always_xy=True).transform(gx, gy)

    # features on the grid (same sources and code as the point extraction)
    log = []
    grid = fx.ee_sample(np.asarray(lon), np.asarray(lat), log, label='variogram_grid')
    ext = json.loads((OUT_DIR / f'lsa2_3_feature_extraction_{event}.json').read_text(encoding='utf-8'))
    riv_path = Path(ext['rivers']['path'])
    if fx.sha256(riv_path) != ext['rivers']['sha256']:
        sys.exit('STOP: river file hash mismatch')
    rivers = [shape(f['geometry']) for f in json.loads(riv_path.read_text(encoding='utf-8'))['features']]
    roads = pyogrio.read_dataframe(fx.OSM_PBF, layer='lines', bbox=bbox, columns=['osm_id', 'highway'])
    roads = list(roads[roads['highway'].notna()].geometry.values)
    grid['dist_to_river'], _ = fx.line_distance(gx, gy, rivers, bbox)
    grid['dist_to_road'], _ = fx.line_distance(gx, gy, roads, bbox)
    grid.insert(0, 'x', gx)
    grid.insert(1, 'y', gy)
    grid_path = OUT_DIR / f'lsa2_3_variogram_grid_{event}.parquet'
    grid.to_parquet(grid_path, index=False)

    minx, miny, maxx, maxy = area_utm.bounds
    max_lag = math.hypot(maxx - minx, maxy - miny) / 2
    centers, gam, cnt = empirical_variograms(gx, gy, grid[CONTINUOUS].to_numpy(dtype=float), max_lag)
    fits, rows = {}, []
    for k, f in enumerate(CONTINUOUS):
        fits[f] = fit_spherical(centers, gam[k], cnt[k], max_lag)
        fits[f]['n_grid_valid'] = int(grid[f].notna().sum())
        rows += [{'feature': f, 'lag_center_m': c, 'semivariance': g, 'n_pairs': int(n)}
                 for c, g, n in zip(centers, gam[k], cnt[k])]
    pd.DataFrame(rows).to_csv(OUT_DIR / f'lsa2_3_variograms_{event}.csv', index=False, lineterminator='\n')

    ranges = [fits[f]['range_m'] for f in CONTINUOUS]
    median_range = float(np.median(ranges))
    primary = int(math.ceil(median_range / 1000.0) * 1000)
    pos = pd.read_parquet(OUT_DIR / f'lsa2_3_dataset_{event}.parquet').query('label == 1')
    neff = {'primary': n_eff(pos, primary), '5km': n_eff(pos, 5000), '2km': n_eff(pos, 2000)}
    limitation = neff['primary']['n_eff'] < 10

    report = {
        'event': event, 'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'study_area': {'path': area_path.as_posix(), 'sha256': fx.sha256(area_path)},
        'grid': {'spacing_m': GRID_M, 'n_points': int(len(gx)), 'path': grid_path.as_posix(),
                 'sha256': fx.sha256(grid_path)},
        'lag_bin_m': LAG_M, 'max_lag_m': max_lag, 'fits': fits,
        'median_range_m': median_range, 'primary_block_size_m': primary,
        'n_eff_positives': neff, 'limitation_n_eff_below_10': limitation,
        'ee_batches': len(log), 'ee_batches_failed': int(sum(r['failed'] > 0 for r in log)),
        'runtime_s': round(time.perf_counter() - t0, 1),
    }
    fx.write_json(OUT_DIR / f'lsa2_3_block_size_{event}.json', report)
    print(json.dumps(report, indent=2, default=str))


if __name__ == '__main__':
    main()
