"""lsa2_3: CV block size from feature variograms (pre-registration section 4, revised by deviation D2).

Run from the repo root (after run_lsa2_3_feature_extraction.py for the event):

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_3/run_lsa2_3_block_size.py --event 2018-06-23

Features only, no labels. Continuous features are sampled on a 500 m grid over the study area (S5).
D2 estimator (primary), per feature:
  1. remove a first-order trend (OLS on x, y in EPSG:32648), use residuals
  2. empirical variogram, 500 m lag bins up to 1/3 of the study-area bbox diagonal
  3. spherical fit with nugget, weighted least squares with weights N_h / gamma_h^2;
     practical range = fitted range if the fit converges and range < max lag
  4. otherwise empirical range = first lag where semivariance reaches 95% of the mean semivariance
     over the last third of lags
Primary block size = median practical range rounded up to 1 km. The pre-registered estimator (S5:
raw values, lags to 1/2 diagonal, pair-count weights, max_lag on failure) is also computed and
reported for lsa2_4 as "pre-registered estimator"; it is not used for Gate A. No model is fitted.
"""
import argparse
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
PREREG_FAIL_RANGE_FRACTION = 0.99
D2_EMPIRICAL_SILL_FRACTION = 0.95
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


def detrend(x, y, z):
    """D2 step 1: residuals of OLS z ~ 1 + x + y (NaN kept as NaN)."""
    ok = ~np.isnan(z)
    A = np.column_stack([np.ones(ok.sum()), x[ok], y[ok]])
    coef, *_ = np.linalg.lstsq(A, z[ok], rcond=None)
    r = np.full_like(z, np.nan)
    r[ok] = z[ok] - A @ coef
    return r, coef


def fit_prereg(h, g, n, max_lag):
    """Pre-registered estimator (S5): pair-count weights; max_lag recorded on failure."""
    m = n > 0
    h, g, n = h[m], g[m], n[m]
    p0 = [max(float(g[0]), 0.0), max(float(g.max() - g[0]), 1e-12), max_lag / 3]
    try:
        popt, _ = curve_fit(spherical, h, g, p0=p0, sigma=1.0 / np.sqrt(n),
                            bounds=([0, 0, 1.0], [np.inf, np.inf, max_lag]), maxfev=20000)
    except Exception as exc:
        return {'status': 'FAIL_OPTIMIZER', 'reason': f'{type(exc).__name__}: {exc}'[:160], 'range_m': float(max_lag)}
    a = float(popt[2])
    ok = a < PREREG_FAIL_RANGE_FRACTION * max_lag
    return {'status': 'OK' if ok else 'FAIL_RANGE_AT_BOUND', 'range_m': a if ok else float(max_lag),
            'fitted_range_m': a}


def fit_d2(h, g, n, max_lag):
    """D2 steps 3-4: WLS spherical fit (weights N_h / gamma_h^2), else empirical 95%-of-sill range."""
    m = (n > 0) & (g > 0)
    h, g, n = h[m], g[m], n[m]
    p0 = [max(float(g[0]), 0.0), max(float(g.max() - g[0]), 1e-12), max_lag / 3]
    fit = {'method': None, 'range_m': None}
    try:
        popt, _ = curve_fit(spherical, h, g, p0=p0, sigma=g / np.sqrt(n),
                            bounds=([0, 0, 1.0], [np.inf, np.inf, max_lag]), maxfev=20000)
        c0, c1, a = (float(v) for v in popt)
        fit.update(fitted_range_m=a, nugget=c0, partial_sill=c1, fit_converged=True)
        if a < max_lag - 1.0:
            fit.update(method='fit', range_m=a)
    except Exception as exc:
        fit.update(fit_converged=False, fit_error=f'{type(exc).__name__}: {exc}'[:160])
    if fit['method'] is None:
        last_third = h >= h.max() * 2 / 3
        plateau = float(g[last_third].mean())
        reach = np.flatnonzero(g >= D2_EMPIRICAL_SILL_FRACTION * plateau)
        fit.update(method='empirical', plateau=plateau,
                   range_m=float(h[reach[0]]) if len(reach) else float(max_lag))
    return fit


def n_eff(df, size_m):
    b = assign_spatial_blocks(df, lon_col='lon', lat_col='lat', block_size_m=size_m)
    nb = b.value_counts().to_numpy(dtype=float)
    return {'block_size_m': int(size_m), 'n_blocks': int(len(nb)), 'n_eff': float(nb.sum() ** 2 / (nb ** 2).sum()),
            'largest_block_share': float(nb.max() / nb.sum())}


def variogram_rows(tag, feats, centers, gam, cnt):
    return [{'estimator': tag, 'feature': f, 'lag_center_m': c, 'semivariance': g, 'n_pairs': int(n)}
            for k, f in enumerate(feats) for c, g, n in zip(centers, gam[k], cnt[k])]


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
    gx, gy = grid_points(area_utm)
    lon, lat = pyproj.Transformer.from_crs(UTM_CRS, 'EPSG:4326', always_xy=True).transform(gx, gy)

    # features on the grid: same sources and line extent (D4) as the point extraction
    log = []
    grid = fx.ee_sample(np.asarray(lon), np.asarray(lat), log, label='variogram_grid')
    ext = json.loads((OUT_DIR / f'lsa2_3_feature_extraction_{event}.json').read_text(encoding='utf-8'))
    line_bbox = tuple(ext['line_bbox_wgs84'])
    riv_path = Path(ext['rivers']['path'])
    if fx.sha256(riv_path) != ext['rivers']['sha256']:
        sys.exit('STOP: river file hash mismatch')
    rivers = [shape(f['geometry']) for f in json.loads(riv_path.read_text(encoding='utf-8'))['features']]
    roads = pyogrio.read_dataframe(fx.OSM_PBF, layer='lines', bbox=line_bbox, columns=['osm_id', 'highway'])
    roads = list(roads[roads['highway'].notna()].geometry.values)
    grid['dist_to_river'], _ = fx.line_distance(gx, gy, rivers, line_bbox)
    grid['dist_to_road'], _ = fx.line_distance(gx, gy, roads, line_bbox)
    grid.insert(0, 'x', gx)
    grid.insert(1, 'y', gy)
    grid_path = OUT_DIR / f'lsa2_3_variogram_grid_{event}.parquet'
    grid.to_parquet(grid_path, index=False)

    minx, miny, maxx, maxy = area_utm.bounds
    diag = math.hypot(maxx - minx, maxy - miny)
    raw = grid[CONTINUOUS].to_numpy(dtype=float)

    # D2 (primary)
    resid, trends = np.empty_like(raw), {}
    for k, f in enumerate(CONTINUOUS):
        resid[:, k], coef = detrend(gx, gy, raw[:, k])
        trends[f] = [float(c) for c in coef]
    lag_d2 = diag / 3
    c2, g2, n2 = empirical_variograms(gx, gy, resid, lag_d2)
    d2 = {f: fit_d2(c2, g2[k], n2[k], lag_d2) | {'ols_trend_coef_1_x_y': trends[f],
                                                 'n_grid_valid': int(np.isfinite(raw[:, k]).sum())}
          for k, f in enumerate(CONTINUOUS)}
    d2_median = float(np.median([d2[f]['range_m'] for f in CONTINUOUS]))
    primary = int(math.ceil(d2_median / 1000.0) * 1000)

    # pre-registered estimator (reported only)
    lag_pr = diag / 2
    cp, gp, npair = empirical_variograms(gx, gy, raw, lag_pr)
    pr = {f: fit_prereg(cp, gp[k], npair[k], lag_pr) for k, f in enumerate(CONTINUOUS)}
    pr_median = float(np.median([pr[f]['range_m'] for f in CONTINUOUS]))
    pr_size = int(math.ceil(pr_median / 1000.0) * 1000)

    rows = variogram_rows('D2_detrended', CONTINUOUS, c2, g2, n2) + variogram_rows('prereg_raw', CONTINUOUS, cp, gp, npair)
    pd.DataFrame(rows).to_csv(OUT_DIR / f'lsa2_3_variograms_{event}.csv', index=False, lineterminator='\n')

    pos = pd.read_parquet(OUT_DIR / f'lsa2_3_dataset_{event}.parquet').query('label == 1')
    neff = {'primary_d2': n_eff(pos, primary), 'prereg_estimator': n_eff(pos, pr_size),
            '5km': n_eff(pos, 5000), '2km': n_eff(pos, 2000)}

    report = {
        'event': event, 'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'study_area': {'path': area_path.as_posix(), 'sha256': fx.sha256(area_path)},
        'grid': {'spacing_m': GRID_M, 'n_points': int(len(gx)), 'path': grid_path.as_posix(),
                 'sha256': fx.sha256(grid_path)},
        'bbox_diagonal_m': diag, 'lag_bin_m': LAG_M,
        'd2': {'max_lag_m': lag_d2, 'fits': d2, 'median_range_m': d2_median, 'primary_block_size_m': primary},
        'prereg_estimator': {'max_lag_m': lag_pr, 'fits': pr, 'median_range_m': pr_median,
                             'block_size_m': pr_size, 'use': 'reported in lsa2_4 only; not used for Gate A'},
        'primary_block_size_m': primary,
        'n_eff_positives': neff, 'limitation_n_eff_below_10': neff['primary_d2']['n_eff'] < 10,
        'ee_batches': len(log), 'ee_batches_failed': int(sum(r['failed'] > 0 for r in log)),
        'runtime_s': round(time.perf_counter() - t0, 1),
    }
    fx.write_json(OUT_DIR / f'lsa2_3_block_size_{event}.json', report)
    print(json.dumps({'d2': {f: (v['method'], round(v['range_m'] / 1000, 2)) for f, v in d2.items()},
                      'd2_primary_m': primary,
                      'prereg': {f: (v['status'], round(v['range_m'] / 1000, 2)) for f, v in pr.items()},
                      'prereg_size_m': pr_size, 'n_eff': neff, 'runtime_s': report['runtime_s']}, indent=1))


if __name__ == '__main__':
    main()
