"""
LSA v2.1 — SHORTCUT PROBE (ablation framework)

Probes whether the M6 spatial-CV performance (ROC-AUC ~0.9998) relies on a shortcut.
All experiments share one spatial CV protocol (src/lsa/evaluation/spatial_cv.py):
5 km blocks in EPSG:32648, StratifiedGroupKFold(5), seeds [17, 29, 41, 53, 67].

E5a re-runs M6 through the shared protocol. If |dROC-AUC| vs M6 exceeds 0.002 the
script stops before any other experiment, because every experiment is compared
against the M6 baseline.

Experiments:
  E5a  M6 reproduction (14 M6 predictors, all rows)
  E1   data artifacts only (is_nan flags per dynamic feature + n_nan)
  E2   static terrain/soil only
  E3   all M6 predictors, 718 2017 positives removed (blocks/folds re-split on subset)
  E4   E2 features, positives = 2017 only, all negatives (blocks/folds re-split on subset)
  E2b  E2 features, negatives with slope >= 10 deg only; added only when the negative
       diagnostics conclude the 1 km buffer is an exclusion zone
  E6   lon, lat only
  E7   elevation only
  E8   7 dynamic predictors only, 2017 positives removed (re-split)
  E9   E2 and E3 re-run with 10 / 20 / 30 km blocks (E9_E2_20km, ...)
  E10  E2 features, negatives within 20 km of the nearest positive (30 / 40 km added if < 50 remain)
  E10b 2017 positives only + negatives within 20 km of a 2017 positive, E2 static features
  E10c 2023 positives only + negatives within 20 km of a 2023 positive, E2 static + 7 dynamic
  E10c_static  E10c rows, E2 static features only
  E10d E10c rows/features, negatives' dynamic features recomputed with cutoff < 2023-08-05
       (M3.7 aggregation logic copied; gated by a recompute check on 2023 positives)
  E10e E10d rows, ERA5 pixel identity only (one-hot)
  E10f E10d rows, leave-one-ERA5-pixel-out CV, pooled OOF ROC/PR-AUC (+ E10f_static);
       optional, reported as not run on error or past a 15 min budget

Read-only on frozen artifacts: results/m5/, results/m6/, models/lsa/v1/ are never written.
Run from the repo root:
    .venv/Scripts/python.exe experiments/lsa/v2/run_lsa2_1_shortcut_probe.py
"""

import os
import sys
import glob
import json
import hashlib
import platform
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import sklearn
import scipy
import pyproj
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from pyproj import Transformer  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

sys.path.insert(0, os.path.abspath('.'))
from src.lsa.evaluation.spatial_cv import (  # noqa: E402
    SPATIAL_CV_SEEDS, N_SPLITS, BLOCK_SIZE_M, UTM_CRS, LOCKED_ET_PARAMS,
    assign_spatial_blocks, run_spatial_cv, summarize_folds,
)

# -----------------------------------------------------------------------------
# Configuration & Invariant Constants
# -----------------------------------------------------------------------------
FROZEN_M5_DATASET_PATH = 'results/m5/temporally_valid_dataset.parquet'
EXPECTED_M5_SHA256 = '9051c8dff78f8ee182b3572c4b7032a2f11ed6dc314ceeaea94d4234e9cfd711'

M6_SUMMARY_PATH = 'results/m6/m6_overall_summary.json'
M6_CV_MANIFEST_PATH = 'results/m6/m6_cv_manifest.csv'
M6_FOLD_RESULTS_PATH = 'results/m6/m6_fold_results.csv'

OUT_DIR = 'results/lsa2_1'
ABLATION_TABLE_PATH = f'{OUT_DIR}/lsa2_1_ablation.csv'
NEG_DIAG_PATH = f'{OUT_DIR}/lsa2_1_negative_diagnostics.csv'
FIG_DISTANCE_PATH = f'{OUT_DIR}/lsa2_1_neg_distance_to_positive.png'
FIG_SLOPE_ELEV_PATH = f'{OUT_DIR}/lsa2_1_slope_elevation_by_class.png'
FIG_MAP_PATH = f'{OUT_DIR}/lsa2_1_map_by_elevation.png'
POS_BLOCKS_PATH = f'{OUT_DIR}/lsa2_1_positive_blocks_by_year.csv'
BASELINE_TOLERANCE = 0.002  # max |dROC-AUC| between E5a and M6
EXPECTED_N_RUNS = len(SPATIAL_CV_SEEDS) * N_SPLITS  # 25

TARGET_COL = 'label'
DYNAMIC_PREDICTORS = [
    'temperature_mean', 'soil_moisture_mean', 'rainfall_mean_annual', 'rainfall_max_3d',
    'B4_mean', 'B8_mean', 'NDVI_mean',
]
STATIC_PREDICTORS = ['elevation', 'slope', 'aspect', 'roughness', 'clay', 'sand', 'gamma']
M6_FEATURES = DYNAMIC_PREDICTORS + STATIC_PREDICTORS  # 14
SENTINEL2_BANDS = ['B4_mean', 'B8_mean', 'NDVI_mean']
E2_STATIC_FEATURES = ['elevation', 'slope', 'aspect', 'roughness', 'clay', 'gamma']
ISNAN_FEATURES = [f'isnan_{c}' for c in DYNAMIC_PREDICTORS]

# Negative sampling diagnostics
BUFFER_M = 1000
DIST_PERCENTILES = [5, 25, 50, 75, 95]
STEEP_SLOPE_DEG = 10
# Rule for (c): negatives outside the buffer (min >= 95% of buffer) and
#   - RING: >= 75% of negatives within 2x buffer (p75 <= 2 km), i.e. packed against the buffer edge
#   - EXCLUSION_ZONE: median distance > 2x buffer, i.e. buffer only removes a disc, negatives spread far
RING_FACTOR = 2.0

# E9: block-size sensitivity (default 5 km stays for E5a and all other experiments)
E9_BLOCK_SIZES_M = [10000, 20000, 30000]
# E10: keep only negatives within this distance of the nearest positive; widen if too few remain
E10_MAX_DIST_M = 20000
E10_FALLBACK_DISTS_M = [30000, 40000]
E10_MIN_NEG = 50

# E10d: window-matched dynamic features for E10c negatives (logic copied from
# experiments/lsa/m3/run_m3_7_aggregation.py; results/m3_7 is never written)
M3_6_RAW_DIR = 'data/m3_6_corrected/raw'
TEMPORAL_CONTRACT_PATH = 'config/temporal_validity_contract.yaml'
TEMPORAL_CONTRACT_SHA256 = 'a06946c7bf593d1906ef778460fb4de6cf81878c1cbe186b7bf75b460e5f8948'
E10D_NEG_CUTOFF = '2023-08-05'  # = event_date of the 2023 positives; strict source_date < cutoff
E10D_CHECK_N_POS = 5
E10D_CHECK_SEED = 17
E10D_TOL = 1e-9
ERA5_PIXEL_M = 11132
E10D_FEATURES_PATH = f'{OUT_DIR}/lsa2_1_e10d_recomputed_features.csv'
E10D_CHECK_PATH = f'{OUT_DIR}/lsa2_1_e10d_recompute_check.csv'
E10D_UNIVARIATE_PATH = f'{OUT_DIR}/lsa2_1_e10d_univariate_auc.csv'
E10D_PIXELS_PATH = f'{OUT_DIR}/lsa2_1_e10d_era5_pixels.csv'
FIG_E10D_RAIN_PATH = f'{OUT_DIR}/lsa2_1_e10d_rainfall_hist.png'

DATA_PROVENANCE = 'HISTORICAL_EVENT+HISTORICAL_REMOTE_SENSING'

ABLATION_COLUMNS = [
    'experiment_id', 'description', 'row_filter', 'cv_folds', 'cv_scheme', 'pooled_or_mean',
    'block_size_m', 'n_pos', 'n_neg', 'n_blocks',
    'n_features', 'features',
    'roc_auc_mean', 'roc_auc_std', 'pr_auc_mean', 'pr_auc_std', 'n_runs', 'n_single_class_folds',
    'delta_roc_auc_vs_m6', 'delta_pr_auc_vs_m6', 'provenance', 'timestamp_utc',
]

FOLDS_M6 = 'identical to M6 (all 2450 rows)'
FOLDS_RESPLIT = 'blocks and folds re-split on subset; NOT identical to M6'


def compute_sha256(filepath):
    with open(filepath, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def write_json(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2, default=str)


def load_and_verify_dataset():
    """Gate LSA2.1-01: frozen M5 input integrity + M6 dataset invariants."""
    print("\n[Gate LSA2.1-01] Verifying frozen M5 dataset...")
    actual_sha = compute_sha256(FROZEN_M5_DATASET_PATH)
    if actual_sha != EXPECTED_M5_SHA256:
        print(f"STOP: M5 SHA256 mismatch ({actual_sha})")
        sys.exit(1)

    df = pd.read_parquet(FROZEN_M5_DATASET_PATH)
    dyn_nan = df[DYNAMIC_PREDICTORS].isna().sum(axis=1).values
    checks = {
        'sha256_match': True,
        'n_rows': (len(df), 2450),
        'n_cols': (len(df.columns), 22),
        'n_pos': (int((df[TARGET_COL] == 1).sum()), 1252),
        'n_neg': (int((df[TARGET_COL] == 0).sum()), 1198),
        'n_dynamic_all_nan': (int((dyn_nan == 7).sum()), 718),
        'n_dynamic_partial_nan': (int(((dyn_nan > 0) & (dyn_nan < 7)).sum()), 0),
    }
    for name, val in checks.items():
        if isinstance(val, tuple):
            assert val[0] == val[1], f"{name}: {val[0]} != {val[1]}"
    assert (df['model_row_id'].values == np.arange(2450)).all(), "model_row_id contract violated"
    for p in M6_FEATURES:
        assert p in df.columns, f"Predictor {p} missing"

    df['spatial_block_id'] = assign_spatial_blocks(df)
    n_blocks = df['spatial_block_id'].nunique()
    assert n_blocks == 296, f"Expected 296 spatial blocks, got {n_blocks}"
    checks['n_spatial_blocks'] = (n_blocks, 296)

    # 2017 positives: used only as a row filter for E3/E4, never as a feature
    is_2017_pos = (df[TARGET_COL] == 1) & (df['event_year'] == '2017')
    checks['n_2017_positives'] = (int(is_2017_pos.sum()), 718)
    assert is_2017_pos.sum() == 718, f"Expected 718 2017 positives, got {is_2017_pos.sum()}"
    checks['n_blocks_with_2017_positives'] = int(df.loc[is_2017_pos, 'spatial_block_id'].nunique())
    checks['n_blocks_with_2023_positives'] = int(
        df.loc[(df[TARGET_COL] == 1) & ~is_2017_pos, 'spatial_block_id'].nunique())
    print(f"  PASS: SHA256, 2450 rows, 1252/1198, 718 all-NaN dynamic rows, "
          f"718 2017 positives, {n_blocks} blocks.")
    return df, checks, is_2017_pos.values


def add_artifact_features(df):
    """E1 inputs: per-feature NaN flags, NaN count, and year-constant Sentinel-2 bands."""
    for c in DYNAMIC_PREDICTORS:
        df[f'isnan_{c}'] = df[c].isna().astype(int)
    df['n_nan'] = df[DYNAMIC_PREDICTORS].isna().sum(axis=1).astype(int)

    # A band is "year-constant" if it takes a single non-NaN value within every
    # observation year (year of temporal_cutoff_date). Year is only used for this test.
    obs_year = df['temporal_cutoff_date'].astype(str).str[:4]
    s2_check = {}
    for b in SENTINEL2_BANDS:
        per_year = df.groupby(obs_year)[b].nunique(dropna=True)
        s2_check[b] = {'max_unique_values_within_year': int(per_year.max()),
                       'year_constant': bool(per_year.max() <= 1)}
    year_constant_bands = [b for b, v in s2_check.items() if v['year_constant']]
    e1_features = ISNAN_FEATURES + ['n_nan'] + year_constant_bands
    return e1_features, s2_check


def negative_diagnostics(df):
    """(a) distance to nearest positive, (b) slope/elevation by class, (c) buffer interpretation."""
    print("\n[Diagnostics] Negative sampling...")
    transformer = Transformer.from_crs("EPSG:4326", UTM_CRS, always_xy=True)
    x, y = transformer.transform(df['lon'].values, df['lat'].values)
    xy = np.column_stack([x, y])
    pos = df[TARGET_COL].values == 1
    neg = ~pos
    dist, _ = cKDTree(xy[pos]).query(xy[neg])

    rows = []

    def add(section, metric, value, unit=''):
        rows.append({'section': section, 'metric': metric, 'value': value, 'unit': unit})

    # (a)
    add('a_distance', 'n_negatives', int(neg.sum()))
    add('a_distance', 'min', float(dist.min()), 'm')
    for p in DIST_PERCENTILES:
        add('a_distance', f'p{p}', float(np.percentile(dist, p)), 'm')
    add('a_distance', 'max', float(dist.max()), 'm')
    add('a_distance', 'mean', float(dist.mean()), 'm')
    for thr in (BUFFER_M, 2 * BUFFER_M, 5 * BUFFER_M):
        add('a_distance', f'frac_within_{thr}m', float((dist < thr).mean()), 'fraction')

    # (b)
    slope_neg = df.loc[neg, 'slope']
    add('b_terrain', 'frac_neg_slope_lt_5deg', float((slope_neg < 5).mean()), 'fraction')
    add('b_terrain', 'frac_neg_slope_lt_10deg', float((slope_neg < 10).mean()), 'fraction')
    add('b_terrain', 'n_neg_slope_ge_10deg', int((slope_neg >= STEEP_SLOPE_DEG).sum()))
    add('b_terrain', 'frac_pos_slope_lt_10deg', float((df.loc[pos, 'slope'] < 10).mean()), 'fraction')
    min_pos_elev = float(df.loc[pos, 'elevation'].min())
    add('b_terrain', 'min_pos_elevation', min_pos_elev, 'm')
    add('b_terrain', 'frac_neg_elevation_below_min_pos',
        float((df.loc[neg, 'elevation'] < min_pos_elev).mean()), 'fraction')
    for cls, mask in (('neg', neg), ('pos', pos)):
        for col in ('slope', 'elevation'):
            add('b_terrain', f'{col}_median_{cls}', float(df.loc[mask, col].median()),
                'deg' if col == 'slope' else 'm')

    # (c)
    d_min, d_p50, d_p75 = dist.min(), np.percentile(dist, 50), np.percentile(dist, 75)
    outside = d_min >= 0.95 * BUFFER_M
    if outside and d_p75 <= RING_FACTOR * BUFFER_M:
        conclusion = 'RING'
    elif outside and d_p50 > RING_FACTOR * BUFFER_M:
        conclusion = 'EXCLUSION_ZONE'
    else:
        conclusion = 'INCONCLUSIVE'
    rule = (f"min >= {0.95 * BUFFER_M:.0f} m and p75 <= {RING_FACTOR * BUFFER_M:.0f} m -> RING; "
            f"min >= {0.95 * BUFFER_M:.0f} m and p50 > {RING_FACTOR * BUFFER_M:.0f} m -> EXCLUSION_ZONE; "
            "else INCONCLUSIVE")
    add('c_buffer', 'buffer_interpretation', conclusion)
    add('c_buffer', 'decision_rule', rule)

    pd.DataFrame(rows).to_csv(NEG_DIAG_PATH, index=False)

    # Figure (a)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bins = np.logspace(np.log10(max(dist.min() * 0.8, 1)), np.log10(dist.max() * 1.05), 50)
    ax.hist(dist, bins=bins, color='#4C72B0', edgecolor='white')
    ax.set_xscale('log')
    ax.axvline(BUFFER_M, color='#C44E52', ls='--', label=f'{BUFFER_M} m buffer')
    ax.axvline(d_p50, color='#555555', ls=':', label=f'median {d_p50 / 1000:.1f} km')
    ax.set_xlabel('Distance from negative to nearest positive (m, EPSG:32648, log scale)')
    ax.set_ylabel('Number of negatives')
    ax.set_title(f'(a) Negative-to-positive distance (n={int(neg.sum())}) — {conclusion}')
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG_DISTANCE_PATH, dpi=150)
    plt.close(fig)

    # Figure (b)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for ax, col, width, unit in ((axes[0], 'slope', 2, 'deg'), (axes[1], 'elevation', 100, 'm')):
        lo, hi = df[col].min(), df[col].max()
        b = np.arange(lo - lo % width, hi + width, width)
        ax.hist(df.loc[neg, col], bins=b, alpha=0.55, color='#4C72B0', label=f'negative (n={int(neg.sum())})')
        ax.hist(df.loc[pos, col], bins=b, alpha=0.55, color='#DD8452', label=f'positive (n={int(pos.sum())})')
        ax.set_xlabel(f'{col} ({unit})')
        ax.set_ylabel('Count')
        ax.legend()
    axes[0].axvline(STEEP_SLOPE_DEG, color='#C44E52', ls='--')
    axes[0].set_title(f'(b) Slope: {(slope_neg < 5).mean():.1%} neg < 5°, {(slope_neg < 10).mean():.1%} neg < 10°')
    axes[1].set_title('(b) Elevation by class')
    fig.tight_layout()
    fig.savefig(FIG_SLOPE_ELEV_PATH, dpi=150)
    plt.close(fig)

    summary = {r['metric']: r['value'] for r in rows}
    print(f"  (a) distance min {dist.min():.0f} m, p50 {d_p50:.0f} m, max {dist.max():.0f} m")
    print(f"  (b) negatives slope<5: {summary['frac_neg_slope_lt_5deg']:.1%}, "
          f"slope<10: {summary['frac_neg_slope_lt_10deg']:.1%}")
    print(f"  (c) 1 km buffer interpretation: {conclusion}")
    # Per-row distance to the nearest positive (NaN for positives), reused by E10
    neg_dist = np.full(len(df), np.nan)
    neg_dist[neg] = dist
    return summary, conclusion, neg_dist


def distance_to_nearest(df, ref_mask, query_mask):
    """Per-row distance (m, EPSG:32648) from query rows to the nearest ref row; NaN elsewhere."""
    transformer = Transformer.from_crs("EPSG:4326", UTM_CRS, always_xy=True)
    x, y = transformer.transform(df['lon'].values, df['lat'].values)
    xy = np.column_stack([x, y])
    out = np.full(len(df), np.nan)
    out[query_mask], _ = cKDTree(xy[ref_mask]).query(xy[query_mask])
    return out


def positive_blocks_by_year(df, is_2017_pos, block_sizes_m):
    """Number of blocks holding 2017 / 2023 positives and negatives, per block size."""
    is_2023_pos = (df[TARGET_COL].values == 1) & ~is_2017_pos
    is_neg = df[TARGET_COL].values == 0
    rows = []
    for bs in block_sizes_m:
        blocks = assign_spatial_blocks(df, block_size_m=bs).values
        rows.append({
            'block_size_km': bs // 1000,
            'n_blocks_total': int(len(np.unique(blocks))),
            'n_blocks_with_2017_pos': int(len(np.unique(blocks[is_2017_pos]))),
            'n_blocks_with_2023_pos': int(len(np.unique(blocks[is_2023_pos]))),
            'n_blocks_with_any_pos': int(len(np.unique(blocks[~is_neg]))),
            'n_blocks_with_neg': int(len(np.unique(blocks[is_neg]))),
            'n_blocks_mixed_class': int(len(set(blocks[~is_neg]) & set(blocks[is_neg]))),
        })
    out = pd.DataFrame(rows)
    out.to_csv(POS_BLOCKS_PATH, index=False)
    return out


def plot_map_by_elevation(df, is_2017_pos):
    """Map of positives (by year) and negatives, coloured by elevation."""
    fig, ax = plt.subplots(figsize=(9, 8))
    vmin, vmax = df['elevation'].min(), df['elevation'].max()
    neg = df[TARGET_COL].values == 0
    is_2023_pos = ~neg & ~is_2017_pos
    sc = ax.scatter(df.loc[neg, 'lon'], df.loc[neg, 'lat'], c=df.loc[neg, 'elevation'], cmap='viridis',
                    vmin=vmin, vmax=vmax, s=12, marker='o', linewidths=0,
                    label=f'negative (n={int(neg.sum())})')
    ax.scatter(df.loc[is_2023_pos, 'lon'], df.loc[is_2023_pos, 'lat'], c=df.loc[is_2023_pos, 'elevation'],
               cmap='viridis', vmin=vmin, vmax=vmax, s=36, marker='^', edgecolors='black', linewidths=0.5,
               label=f'positive 2023 (n={int(is_2023_pos.sum())})')
    ax.scatter(df.loc[is_2017_pos, 'lon'], df.loc[is_2017_pos, 'lat'], c=df.loc[is_2017_pos, 'elevation'],
               cmap='viridis', vmin=vmin, vmax=vmax, s=36, marker='s', edgecolors='#C44E52', linewidths=0.6,
               label=f'positive 2017 (n={int(is_2017_pos.sum())})')
    fig.colorbar(sc, ax=ax, label='Elevation (m)', shrink=0.8)
    ax.set_xlabel('Longitude')
    ax.set_ylabel('Latitude')
    ax.set_aspect(1 / np.cos(np.deg2rad(df['lat'].mean())))
    ax.set_title('Positives and negatives coloured by elevation')
    ax.legend(loc='best')
    fig.tight_layout()
    fig.savefig(FIG_MAP_PATH, dpi=150)
    plt.close(fig)


def build_experiments(df, e1_features, is_2017_pos, buffer_conclusion, neg_dist=None):
    """Experiment registry. E5a must stay first: it is the baseline gate.

    Each entry: id, description, features, mask (bool array over df rows or None),
    row_filter (text), cv_folds (text), optional block_size_m (default 5 km).
    """
    label = df[TARGET_COL].values
    all_rows = None
    exps = [
        {'id': 'E5a', 'features': M6_FEATURES, 'mask': all_rows,
         'description': 'M6 reproduction: locked ExtraTrees, 14 M6 predictors, 5 km spatial CV',
         'row_filter': 'all rows', 'cv_folds': FOLDS_M6},
        {'id': 'E1_artifacts_only', 'features': e1_features, 'mask': all_rows,
         'description': 'Data artifacts only: is_nan flag per dynamic feature, n_nan'
                        + (', year-constant S2 bands' if len(e1_features) > len(ISNAN_FEATURES) + 1 else ''),
         'row_filter': 'all rows', 'cv_folds': FOLDS_M6},
        {'id': 'E2_static_only', 'features': E2_STATIC_FEATURES, 'mask': all_rows,
         'description': 'Static terrain/soil only',
         'row_filter': 'all rows', 'cv_folds': FOLDS_M6},
        {'id': 'E3_no2017_all_features', 'features': M6_FEATURES, 'mask': ~is_2017_pos,
         'description': 'All M6 predictors, 718 2017 positives removed',
         'row_filter': 'drop 718 2017 positives', 'cv_folds': FOLDS_RESPLIT},
        {'id': 'E4_static_2017_only', 'features': E2_STATIC_FEATURES,
         'mask': (label == 0) | is_2017_pos,
         'description': 'Static features (as E2), positives = 2017 only, all negatives',
         'row_filter': '2017 positives + all negatives', 'cv_folds': FOLDS_RESPLIT},
    ]
    if buffer_conclusion == 'EXCLUSION_ZONE':
        steep_neg = (label == 0) & (df['slope'].values >= STEEP_SLOPE_DEG)
        exps.append(
            {'id': 'E2b_static_steep_neg', 'features': E2_STATIC_FEATURES,
             'mask': (label == 1) | steep_neg,
             'description': f'Static features (as E2), negatives restricted to slope >= {STEEP_SLOPE_DEG} deg; '
                            'no class rebalancing',
             'row_filter': f'all positives + negatives with slope >= {STEEP_SLOPE_DEG} deg '
                           f'({int(steep_neg.sum())} of {int((label == 0).sum())} negatives kept)',
             'cv_folds': FOLDS_RESPLIT})

    exps += [
        {'id': 'E6_location_only', 'features': ['lon', 'lat'], 'mask': all_rows,
         'description': 'Location only (lon, lat)',
         'row_filter': 'all rows', 'cv_folds': FOLDS_M6},
        {'id': 'E7_elevation_only', 'features': ['elevation'], 'mask': all_rows,
         'description': 'Elevation only',
         'row_filter': 'all rows', 'cv_folds': FOLDS_M6},
        {'id': 'E8_dynamic_only_no2017', 'features': DYNAMIC_PREDICTORS, 'mask': ~is_2017_pos,
         'description': '7 dynamic predictors only, 718 2017 positives removed',
         'row_filter': 'drop 718 2017 positives', 'cv_folds': FOLDS_RESPLIT},
    ]

    base_by_id = {e['id']: e for e in exps}
    for src_id, short in (('E2_static_only', 'E2'), ('E3_no2017_all_features', 'E3')):
        src = base_by_id[src_id]
        for bs in E9_BLOCK_SIZES_M:
            exps.append({**src,
                         'id': f'E9_{short}_{bs // 1000}km',
                         'description': f'{src_id} with {bs // 1000} km spatial blocks',
                         'block_size_m': bs,
                         'cv_folds': f'blocks re-split at {bs // 1000} km; NOT identical to M6'})

    if neg_dist is not None:
        # 20 km always; 30 km and 40 km both added only if fewer than E10_MIN_NEG negatives remain at 20 km
        n_local_primary = int(((label == 0) & (neg_dist <= E10_MAX_DIST_M)).sum())
        e10_dists = [E10_MAX_DIST_M] + (E10_FALLBACK_DISTS_M if n_local_primary < E10_MIN_NEG else [])
        for max_d in e10_dists:
            local_neg = (label == 0) & (neg_dist <= max_d)
            exps.append(
                {'id': f'E10_local_neg_{max_d // 1000}km', 'features': E2_STATIC_FEATURES,
                 'mask': (label == 1) | local_neg,
                 'description': f'Static features (as E2), negatives within {max_d // 1000} km of the '
                                'nearest positive; no class rebalancing',
                 'row_filter': f'all positives + negatives <= {max_d // 1000} km from a positive '
                               f'({int(local_neg.sum())} of {int((label == 0).sum())} negatives kept)',
                 'cv_folds': FOLDS_RESPLIT})

        # E10b / E10c: one event year per experiment, negatives local to that year's positives.
        # E10c uses 2023 positives because the 2017 positives have no dynamic data (all NaN).
        is_neg = label == 0
        is_2023_pos = (label == 1) & ~is_2017_pos
        year_variants = (
            ('E10b_2017_local_neg_static', is_2017_pos, '2017', E2_STATIC_FEATURES,
             'Static features (as E2), 2017 positives only'),
            ('E10c_2023_local_neg_static_dynamic', is_2023_pos, '2023', E2_STATIC_FEATURES + DYNAMIC_PREDICTORS,
             'Static (as E2) + 7 dynamic features, 2023 positives only'),
        )
        for exp_id, year_pos, year, feats, desc in year_variants:
            d_year = distance_to_nearest(df, year_pos, is_neg)
            local_neg = is_neg & (d_year <= E10_MAX_DIST_M)
            exps.append(
                {'id': exp_id, 'features': feats, 'mask': year_pos | local_neg,
                 'description': f'{desc}, negatives within {E10_MAX_DIST_M // 1000} km of the nearest '
                                f'{year} positive; no class rebalancing',
                 'row_filter': f'{int(year_pos.sum())} {year} positives + negatives <= {E10_MAX_DIST_M // 1000} km '
                               f'from a {year} positive ({int(local_neg.sum())} of {int(is_neg.sum())} negatives kept)',
                 'cv_folds': FOLDS_RESPLIT})
    return exps


# -----------------------------------------------------------------------------
# E10d: dynamic-feature aggregation copied from experiments/lsa/m3/run_m3_7_aggregation.py
# Every row here follows M3.7's positive-row rule: strict source_date < cutoff, and only
# complete calendar years before the cutoff year are eligible (2017..cutoff_year-1).
# -----------------------------------------------------------------------------
def m3_7_eligible_years(cutoff):
    return [y for y in range(2017, 2024) if y < int(cutoff[:4])]


def load_m3_6_raw(dir_name, usecols, row_ids):
    """Read one raw source (same glob/concat order as M3.7), keeping only row_ids."""
    files = glob.glob(f'{M3_6_RAW_DIR}/{dir_name}/*.csv')
    parts = []
    for f in files:
        for chunk in pd.read_csv(f, usecols=usecols, chunksize=1_000_000):
            parts.append(chunk[chunk['model_row_id'].isin(row_ids)])
    if not parts:
        return pd.DataFrame(columns=usecols)
    return pd.concat(parts, ignore_index=True)


def m3_7_filter_by_cutoff(df_raw, cutoffs):
    if len(df_raw) == 0:
        return df_raw
    cut = df_raw['model_row_id'].map(cutoffs)
    return df_raw[df_raw['source_date'].astype(str) < cut.astype(str)].copy()


def m3_7_annual_mean(df_raw, col, cutoffs, scale=None):
    """temperature_mean / soil_moisture_mean / rainfall_mean_annual (GPM: hourly mean * 24 * 365.25)."""
    results = {}
    for r_id, group in df_raw.groupby('model_row_id'):
        elig_years = m3_7_eligible_years(cutoffs[r_id])
        group = group.copy()
        group['year'] = pd.to_datetime(group['source_date']).dt.year
        support_years = group['year'].unique().tolist()
        used_years = [y for y in elig_years if y in support_years]
        if not used_years:
            continue
        annual = []
        for y in used_years:
            val = group[group['year'] == y][col].mean()
            annual.append(val * scale if scale is not None else val)
        results[r_id] = np.mean(annual)
    return results


def m3_7_rainfall_max_3d(df_raw, cutoffs):
    results = {}
    for r_id, group in df_raw.groupby('model_row_id'):
        elig_years = m3_7_eligible_years(cutoffs[r_id])
        group = group.copy()
        group['year'] = pd.to_datetime(group['source_date']).dt.year
        support_years = group['year'].unique().tolist()
        used_years = [y for y in elig_years if y in support_years]
        annual_maxima = []
        for y in used_years:
            yg = group[group['year'] == y].copy()
            yg['source_date'] = pd.to_datetime(yg['source_date'])
            yg = yg.sort_values('source_date')
            yg = yg.drop_duplicates(subset=['source_date'])
            yg = yg.set_index('source_date')
            full_idx = pd.date_range(start=f"{y}-01-01", end=f"{y}-12-31", freq='D')
            yg = yg.reindex(full_idx)
            yg['precip_mm'] = yg['raw_precipitation_value'] * 1000.0
            rolling_3d = yg['precip_mm'].rolling(window=3, min_periods=3).sum()
            if rolling_3d.isna().all():
                continue
            annual_maxima.append(rolling_3d.max())
        if annual_maxima:
            results[r_id] = np.max(annual_maxima)
    return results


def m3_7_sentinel2(df_raw, cutoffs):
    b4_results, b8_results, ndvi_results = {}, {}, {}
    for r_id, group in df_raw.groupby('model_row_id'):
        elig_years = m3_7_eligible_years(cutoffs[r_id])
        group = group.copy()
        group['year'] = pd.to_datetime(group['source_date']).dt.year
        support_years = group['year'].unique().tolist()
        used_years = [y for y in elig_years if y in support_years]
        if not used_years:
            continue
        b4_means, b8_means = [], []
        for y in used_years:
            yg = group[group['year'] == y]
            b4_means.append(yg['B4'].mean())
            b8_means.append(yg['B8'].mean())
        final_b4, final_b8 = np.mean(b4_means), np.mean(b8_means)
        b4_results[r_id], b8_results[r_id] = final_b4, final_b8
        denom = final_b8 + final_b4
        if denom != 0:
            ndvi_results[r_id] = (final_b8 - final_b4) / denom
    return b4_results, b8_results, ndvi_results


def recompute_dynamic_features(cutoffs):
    """cutoffs: {model_row_id: 'YYYY-MM-DD'} -> (DataFrame of the 7 dynamic features, raw ERA5 temperature)."""
    with open(TEMPORAL_CONTRACT_PATH, 'rb') as f:
        if hashlib.sha256(f.read()).hexdigest() != TEMPORAL_CONTRACT_SHA256:
            raise ValueError('Temporal validity contract hash mismatch!')
    ids = set(cutoffs)
    print(f"  Loading raw M3.6 sources for {len(ids)} rows (read-only)...")

    temp_raw = load_m3_6_raw('era5_temperature', ['model_row_id', 'source_date', 'temperature_2m'], ids)
    temp = m3_7_annual_mean(m3_7_filter_by_cutoff(temp_raw, cutoffs), 'temperature_2m', cutoffs)

    sm_raw = load_m3_6_raw('era5_soil_moisture', ['model_row_id', 'source_date', 'volumetric_soil_water_layer_1'], ids)
    sm = m3_7_annual_mean(m3_7_filter_by_cutoff(sm_raw, cutoffs), 'volumetric_soil_water_layer_1', cutoffs)

    rf_raw = load_m3_6_raw('rainfall', ['model_row_id', 'source_date', 'precipitation'], ids)
    rf = m3_7_annual_mean(m3_7_filter_by_cutoff(rf_raw, cutoffs), 'precipitation', cutoffs, scale=24 * 365.25)

    rf3d_raw = load_m3_6_raw('era5_precipitation', ['model_row_id', 'source_date', 'raw_precipitation_value'], ids)
    rf3d = m3_7_rainfall_max_3d(m3_7_filter_by_cutoff(rf3d_raw, cutoffs), cutoffs)

    s2_raw = load_m3_6_raw('sentinel2', ['model_row_id', 'source_date', 'CLOUDY_PIXEL_PERCENTAGE', 'B4', 'B8'], ids)
    assert (s2_raw['source_date'] < '2017-03-28').sum() == 0, "Pre-catalog SR observations detected!"
    s2_raw = s2_raw[s2_raw['CLOUDY_PIXEL_PERCENTAGE'] < 20].copy()
    b4, b8, ndvi = m3_7_sentinel2(m3_7_filter_by_cutoff(s2_raw, cutoffs), cutoffs)

    out = pd.DataFrame({'model_row_id': sorted(ids)})
    for name, res in (('temperature_mean', temp), ('soil_moisture_mean', sm), ('rainfall_mean_annual', rf),
                      ('rainfall_max_3d', rf3d), ('B4_mean', b4), ('B8_mean', b8), ('NDVI_mean', ndvi)):
        out[name] = out['model_row_id'].map(res).astype(float)
    return out, temp_raw


def nan_aware_abs_diff(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    both_nan = np.isnan(a) & np.isnan(b)
    diff = np.abs(a - b)
    diff[both_nan] = 0.0
    diff[np.isnan(a) ^ np.isnan(b)] = np.inf
    return diff


def univariate_auc(y, x):
    ok = ~np.isnan(x)
    if ok.sum() == 0 or len(np.unique(y[ok])) < 2:
        return np.nan, int(ok.sum())
    return float(roc_auc_score(y[ok], x[ok])), int(ok.sum())


def era5_pixel_counts(temp_raw, label_by_id):
    """Distinct ERA5-Land pixels (~11132 m) holding positives / negatives.

    Pixel identity is taken empirically: rows sampled in the same ERA5 pixel share an identical
    raw temperature series, so the fingerprint is the series over the first 10 days of 2017.
    """
    early = temp_raw[temp_raw['source_date'].astype(str).between('2017-01-01', '2017-01-10')]
    early = early.drop_duplicates(subset=['model_row_id', 'source_date'])
    piv = early.pivot(index='model_row_id', columns='source_date', values='temperature_2m').dropna()
    fp = piv.round(6).astype(str).agg('|'.join, axis=1)
    pix = pd.DataFrame({'model_row_id': fp.index, 'pixel': fp.values})
    pix['label'] = pix['model_row_id'].map(label_by_id)
    pos_px = set(pix.loc[pix['label'] == 1, 'pixel'])
    neg_px = set(pix.loc[pix['label'] == 0, 'pixel'])
    # Stable pixel codes (px_00, px_01, ...); rows without a fingerprint each get their own code
    code_of = {p: f'px_{i:02d}' for i, p in enumerate(sorted(pos_px | neg_px))}
    pixel_by_id = {r: code_of[p] for r, p in zip(pix['model_row_id'], pix['pixel'])}
    for r in label_by_id:
        if r not in pixel_by_id:
            pixel_by_id[r] = f'px_nofp_{r}'
    return pixel_by_id, {
        'n_rows_fingerprinted': int(len(pix)),
        'n_rows_without_fingerprint': int(len(label_by_id) - len(pix)),
        'n_pixels_total': int(len(pos_px | neg_px)),
        'n_pixels_with_pos': int(len(pos_px)),
        'n_pixels_with_neg': int(len(neg_px)),
        'n_pixels_shared_pos_neg': int(len(pos_px & neg_px)),
        'n_pixels_pos_only': int(len(pos_px - neg_px)),
        'n_pixels_neg_only': int(len(neg_px - pos_px)),
    }


def build_e10d(df, e10c_mask):
    """Recompute E10c negatives' dynamic features with the 2023-positive window; validate on 2023 positives."""
    print(f"\n[E10d] Recomputing dynamic features for E10c negatives (cutoff < {E10D_NEG_CUTOFF})...")
    sub = df[e10c_mask]
    pos_ids = sub.loc[sub[TARGET_COL] == 1, 'model_row_id'].tolist()
    neg_ids = sub.loc[sub[TARGET_COL] == 0, 'model_row_id'].tolist()
    event_by_id = df.set_index('model_row_id')['event_date'].to_dict()
    # Positives: their own event_date (as in M3.7), used only for the correctness check.
    cutoffs = {r: str(event_by_id[r]) for r in pos_ids}
    cutoffs.update({r: E10D_NEG_CUTOFF for r in neg_ids})
    recomputed, temp_raw = recompute_dynamic_features(cutoffs)
    recomputed = recomputed.set_index('model_row_id')
    m5 = df.set_index('model_row_id')[DYNAMIC_PREDICTORS]

    # Correctness check on E10D_CHECK_N_POS random 2023 positives (NaN-aware, abs tol 1e-9)
    rng = np.random.default_rng(E10D_CHECK_SEED)
    check_ids = sorted(rng.choice(pos_ids, size=E10D_CHECK_N_POS, replace=False).tolist())
    check_rows = []
    for r in pos_ids:
        for feat in DYNAMIC_PREDICTORS:
            d = nan_aware_abs_diff([recomputed.at[r, feat]], [m5.at[r, feat]])[0]
            check_rows.append({'model_row_id': r, 'feature': feat, 'recomputed': recomputed.at[r, feat],
                               'm5_value': m5.at[r, feat], 'abs_diff': d, 'in_gate_sample': r in check_ids})
    check = pd.DataFrame(check_rows)
    check.to_csv(E10D_CHECK_PATH, index=False)
    gate_diff = check.loc[check['in_gate_sample'], 'abs_diff'].max()
    all_diff = check['abs_diff'].max()
    check_pass = bool(gate_diff <= E10D_TOL)
    print(f"  Check on {E10D_CHECK_N_POS} random 2023 positives {check_ids}: max |diff| = {gate_diff:.3e} "
          f"({'PASS' if check_pass else 'FAIL'}); all {len(pos_ids)} 2023 positives: max |diff| = {all_diff:.3e}")

    # Recomputed feature file (negatives are used in E10d; positives listed for the check only)
    rows = []
    for r in pos_ids + neg_ids:
        is_pos = r in set(pos_ids)
        rec = {'model_row_id': r, 'label': int(is_pos), 'cutoff_date_used': cutoffs[r],
               'role': 'positive_check_only (E10d keeps M5 value)' if is_pos else 'negative_recomputed (used in E10d)',
               'provenance': 'HISTORICAL_REMOTE_SENSING'}
        for feat in DYNAMIC_PREDICTORS:
            rec[f'{feat}_recomputed'] = recomputed.at[r, feat]
            rec[f'{feat}_m5'] = m5.at[r, feat]
        rows.append(rec)
    pd.DataFrame(rows).to_csv(E10D_FEATURES_PATH, index=False)

    info = {
        'neg_cutoff': E10D_NEG_CUTOFF,
        'eligible_years_neg': m3_7_eligible_years(E10D_NEG_CUTOFF),
        'check_ids': check_ids,
        'check_max_abs_diff': float(gate_diff),
        'all_2023_pos_max_abs_diff': float(all_diff),
        'check_status': 'PASS' if check_pass else 'FAIL',
        'n_pos': len(pos_ids), 'n_neg': len(neg_ids),
        'neg_nan_counts_recomputed': {f: int(recomputed.loc[neg_ids, f].isna().sum()) for f in DYNAMIC_PREDICTORS},
    }
    if not check_pass:
        return None, info, None, None, None

    df_e10d = df.copy()
    idx = df_e10d['model_row_id'].isin(neg_ids).values
    for feat in DYNAMIC_PREDICTORS:
        df_e10d.loc[idx, feat] = df_e10d.loc[idx, 'model_row_id'].map(recomputed[feat]).values

    # Diagnostics: univariate AUC before/after, rainfall histograms, ERA5 pixel counts
    y = sub[TARGET_COL].values
    sub_d = df_e10d[e10c_mask]
    uni = []
    for feat in DYNAMIC_PREDICTORS:
        auc_c, n_c = univariate_auc(y, sub[feat].values.astype(float))
        auc_d, n_d = univariate_auc(y, sub_d[feat].values.astype(float))
        uni.append({'feature': feat, 'auc_e10c': auc_c, 'n_e10c': n_c, 'auc_e10d': auc_d, 'n_e10d': n_d,
                    'separation_e10c': max(auc_c, 1 - auc_c), 'separation_e10d': max(auc_d, 1 - auc_d)})
    uni = pd.DataFrame(uni)
    uni.to_csv(E10D_UNIVARIATE_PATH, index=False)

    fig, axes = plt.subplots(2, 2, figsize=(11, 8))
    for i, feat in enumerate(['rainfall_max_3d', 'rainfall_mean_annual']):
        vals = np.concatenate([sub[feat].dropna().values, sub_d[feat].dropna().values])
        bins = np.linspace(vals.min(), vals.max(), 40)
        for j, (data, tag) in enumerate(((sub, f'E10c (M5 values, neg cutoff 2023-12-31)'),
                                         (sub_d, f'E10d (neg recomputed, cutoff < {E10D_NEG_CUTOFF})'))):
            ax = axes[i, j]
            ax.hist(data.loc[data[TARGET_COL] == 0, feat].dropna(), bins=bins, alpha=0.55, color='#4C72B0',
                    label=f'negative (n={int((data[TARGET_COL] == 0).sum())})')
            ax.hist(data.loc[data[TARGET_COL] == 1, feat].dropna(), bins=bins, alpha=0.55, color='#DD8452',
                    label=f'positive 2023 (n={int((data[TARGET_COL] == 1).sum())})')
            auc = uni.loc[uni['feature'] == feat, 'auc_e10c' if j == 0 else 'auc_e10d'].iloc[0]
            ax.set_title(f'{feat}: {tag}\nunivariate AUC {auc:.3f}', fontsize=9)
            ax.set_xlabel(feat)
            ax.set_ylabel('Count')
            ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG_E10D_RAIN_PATH, dpi=150)
    plt.close(fig)

    label_by_id = sub.set_index('model_row_id')[TARGET_COL].to_dict()
    pixel_by_id, pixels = era5_pixel_counts(temp_raw, label_by_id)
    pd.DataFrame([pixels]).to_csv(E10D_PIXELS_PATH, index=False)
    print(f"  ERA5 pixels (~{ERA5_PIXEL_M} m): {pixels['n_pixels_with_pos']} with positives, "
          f"{pixels['n_pixels_with_neg']} with negatives, {pixels['n_pixels_shared_pos_neg']} shared")
    info['era5_pixels'] = pixels
    return df_e10d, info, uni, pixels, pixel_by_id


def run_leave_pixel_out(sub, features, pixel_codes, seed=SPATIAL_CV_SEEDS[0]):
    """LeaveOneGroupOut over ERA5 pixels; metrics pooled over all OOF predictions.

    The CV has no shuffling seed; ExtraTrees still needs random_state, fixed to the first
    predetermined seed so the run is deterministic.
    """
    from sklearn.model_selection import LeaveOneGroupOut
    from sklearn.metrics import average_precision_score
    from src.lsa.evaluation.spatial_cv import make_locked_extra_trees
    X, y = sub[list(features)], sub[TARGET_COL].values
    groups = np.asarray(pixel_codes)
    fold_rows, oof_parts = [], []
    for fold_idx, (tr, va) in enumerate(LeaveOneGroupOut().split(X, y, groups)):
        model = make_locked_extra_trees(seed)
        model.fit(X.iloc[tr], y[tr])
        proba = model.predict_proba(X.iloc[va])[:, 1]
        n_pos_val = int(y[va].sum())
        fold_rows.append({'seed': seed, 'fold': fold_idx, 'n_train': len(tr), 'n_val': len(va),
                          'n_pos_val': n_pos_val, 'n_val_groups': 1, 'held_out_pixel': groups[va][0],
                          'single_class_val': n_pos_val in (0, len(va)),
                          'roc_auc': np.nan, 'pr_auc': np.nan})
        oof_parts.append(pd.DataFrame({'seed': seed, 'fold': fold_idx, 'model_row_id': sub['model_row_id'].values[va],
                                       'spatial_block_id': groups[va], 'y_true': y[va], 'y_pred_proba': proba}))
    oof = pd.concat(oof_parts, ignore_index=True)
    assert len(oof) == len(sub) and oof['model_row_id'].is_unique, "Leave-pixel-out must predict each row once"
    pooled = {'roc_auc': float(roc_auc_score(oof['y_true'], oof['y_pred_proba'])),
              'pr_auc': float(average_precision_score(oof['y_true'], oof['y_pred_proba']))}
    return pd.DataFrame(fold_rows), oof, pooled


def compare_fold_manifest(oof_df):
    """Compare E5a validation membership against the M6 CV manifest."""
    m6 = pd.read_csv(M6_CV_MANIFEST_PATH)
    m6_val = m6[m6['split'] == 'validation']
    m6_keys = set(zip(m6_val['seed'], m6_val['fold'], m6_val['model_row_id']))
    e5a_keys = set(zip(oof_df['seed'], oof_df['fold'], oof_df['model_row_id']))
    only_m6 = m6_keys - e5a_keys
    only_e5a = e5a_keys - m6_keys
    return {
        'm6_validation_assignments': len(m6_keys),
        'e5a_validation_assignments': len(e5a_keys),
        'only_in_m6': len(only_m6),
        'only_in_e5a': len(only_e5a),
        'identical': len(only_m6) == 0 and len(only_e5a) == 0 and len(m6_keys) > 0,
    }


def run_experiment(df, exp):
    data = exp.get('data', df)  # E10d swaps in recomputed negative features; same row order as df
    sub = data if exp['mask'] is None else data[exp['mask']].reset_index(drop=True)
    block_size_m = exp.get('block_size_m', BLOCK_SIZE_M)
    if block_size_m == BLOCK_SIZE_M:
        groups = sub['spatial_block_id'].values  # absolute 5 km grid, so ids are stable across subsets
    else:
        groups = assign_spatial_blocks(sub, block_size_m=block_size_m).values
    fold_df, oof_df = run_spatial_cv(sub, exp['features'], target=TARGET_COL,
                                     model_factory=exp.get('model_factory'), groups=groups)
    # A validation fold with one class has undefined ROC-AUC and a meaningless PR-AUC
    # (sklearn returns 0 when there are no positives): exclude it from the summary.
    single = (fold_df['n_pos_val'] == 0) | (fold_df['n_pos_val'] == fold_df['n_val'])
    fold_df['single_class_val'] = single
    fold_df.loc[single, ['roc_auc', 'pr_auc']] = np.nan
    counts = {
        'block_size_m': block_size_m,
        'n_pos': int((sub[TARGET_COL] == 1).sum()),
        'n_neg': int((sub[TARGET_COL] == 0).sum()),
        'n_blocks': int(len(np.unique(groups))),
    }
    return fold_df, oof_df, counts


def main():
    print("=" * 80)
    print("LSA v2.1 - SHORTCUT PROBE (shared spatial CV, 5 seeds x 5 folds)")
    print("=" * 80)
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs('reports', exist_ok=True)
    run_ts = datetime.now(timezone.utc).isoformat()

    env = {
        'python_version': platform.python_version(),
        'python_executable': sys.executable,
        'platform': platform.platform(),
        'scikit_learn_version': sklearn.__version__,
        'numpy_version': np.__version__,
        'pandas_version': pd.__version__,
        'scipy_version': scipy.__version__,
        'pyproj_version': pyproj.__version__,
        'matplotlib_version': matplotlib.__version__,
        'timestamp': run_ts,
    }
    write_json(f'{OUT_DIR}/lsa2_1_environment.json', env)

    df, input_checks, is_2017_pos = load_and_verify_dataset()
    e1_features, s2_check = add_artifact_features(df)

    with open(M6_SUMMARY_PATH, encoding='utf-8') as f:
        m6_summary = json.load(f)
    m6_roc = m6_summary['metrics']['roc_auc']['mean']
    m6_pr = m6_summary['metrics']['pr_auc']['mean']
    print(f"\n[Reference] M6 ROC-AUC {m6_roc:.6f}, PR-AUC {m6_pr:.6f}")

    gate = {
        'milestone': 'LSA2.1',
        'timestamp_utc': run_ts,
        'input_checks': {k: (list(v) if isinstance(v, tuple) else v) for k, v in input_checks.items()},
    }
    all_folds, all_oof, ablation_rows = [], [], []

    def record(exp, fold_df, oof_df, counts, pooled=None):
        """pooled=None: spatial CV, mean/sd over valid fold-seed runs.
        pooled={'roc_auc', 'pr_auc'}: leave-pixel-out, one pooled value over all OOF predictions
        (n_runs = number of folds, sd undefined)."""
        n_single = int(fold_df['single_class_val'].sum())
        if pooled is None:
            assert len(fold_df) == EXPECTED_N_RUNS, f"{exp['id']}: {len(fold_df)} runs != {EXPECTED_N_RUNS}"
            summ = summarize_folds(fold_df[~fold_df['single_class_val']])  # n_runs = valid runs
            cv_scheme, pooled_or_mean = f"spatial_{counts['block_size_m'] // 1000}km", 'mean'
            if n_single:
                print(f"  NOTE: {n_single} single-class validation fold(s) excluded; {summ['n_runs']} valid runs")
        else:
            summ = {'n_runs': int(len(fold_df)),
                    'roc_auc': {'mean': pooled['roc_auc'], 'std': np.nan},
                    'pr_auc': {'mean': pooled['pr_auc'], 'std': np.nan}}
            cv_scheme, pooled_or_mean = 'leave_pixel_out', 'pooled'
            print(f"  {len(fold_df)} folds (one per pixel), {n_single} single-class; metrics pooled over all OOF")
        d_roc = summ['roc_auc']['mean'] - m6_roc
        d_pr = summ['pr_auc']['mean'] - m6_pr
        print(f"  n_pos {counts['n_pos']}, n_neg {counts['n_neg']}, n_blocks {counts['n_blocks']} "
              f"({counts['block_size_m'] // 1000} km)")
        print(f"  ROC-AUC {summ['roc_auc']['mean']:.6f} +/- {summ['roc_auc']['std']:.6f} (d vs M6 {d_roc:+.6f})")
        print(f"  PR-AUC  {summ['pr_auc']['mean']:.6f} +/- {summ['pr_auc']['std']:.6f} (d vs M6 {d_pr:+.6f})")
        all_folds.append(fold_df.assign(experiment_id=exp['id']))
        all_oof.append(oof_df.assign(experiment_id=exp['id']))
        ablation_rows.append({
            'experiment_id': exp['id'],
            'description': exp['description'],
            'row_filter': exp['row_filter'],
            'cv_folds': exp['cv_folds'],
            'cv_scheme': cv_scheme,
            'pooled_or_mean': pooled_or_mean,
            **counts,
            'n_features': len(exp['features']),
            'features': ';'.join(exp['features']),
            'roc_auc_mean': summ['roc_auc']['mean'],
            'roc_auc_std': summ['roc_auc']['std'],
            'pr_auc_mean': summ['pr_auc']['mean'],
            'pr_auc_std': summ['pr_auc']['std'],
            'n_runs': summ['n_runs'],
            'n_single_class_folds': n_single,
            'delta_roc_auc_vs_m6': d_roc,
            'delta_pr_auc_vs_m6': d_pr,
            'provenance': DATA_PROVENANCE,
            'timestamp_utc': run_ts,
        })
        return summ, d_roc, d_pr

    # -------------------------------------------------------------------------
    # E5a baseline gate (runs before anything else)
    # -------------------------------------------------------------------------
    e5a = build_experiments(df, e1_features, is_2017_pos, buffer_conclusion=None)[0]
    print(f"\n[{e5a['id']}] {e5a['description']}")
    fold_df, oof_df, counts = run_experiment(df, e5a)
    summ, d_roc, d_pr = record(e5a, fold_df, oof_df, counts)
    manifest_cmp = compare_fold_manifest(oof_df)
    print(f"  Fold manifest vs M6: identical={manifest_cmp['identical']} "
          f"(only_m6={manifest_cmp['only_in_m6']}, only_e5a={manifest_cmp['only_in_e5a']})")
    baseline_pass = abs(d_roc) <= BASELINE_TOLERANCE
    gate['baseline_reproduction'] = {
        'm6_roc_auc_mean': m6_roc, 'e5a_roc_auc_mean': summ['roc_auc']['mean'],
        'abs_delta_roc_auc': abs(d_roc), 'tolerance': BASELINE_TOLERANCE,
        'm6_pr_auc_mean': m6_pr, 'e5a_pr_auc_mean': summ['pr_auc']['mean'],
        'abs_delta_pr_auc': abs(d_pr),
        'fold_manifest': manifest_cmp,
        'status': 'PASS' if baseline_pass else 'FAIL',
    }
    if not baseline_pass:
        m6_folds = pd.read_csv(M6_FOLD_RESULTS_PATH)[['seed', 'fold', 'roc_auc', 'pr_auc']]
        diag = fold_df[['seed', 'fold', 'roc_auc', 'pr_auc']].merge(
            m6_folds, on=['seed', 'fold'], suffixes=('_e5a', '_m6'))
        diag['delta_roc_auc'] = diag['roc_auc_e5a'] - diag['roc_auc_m6']
        diag.to_csv(f'{OUT_DIR}/lsa2_1_e5a_baseline_diagnostics.csv', index=False)
        gate['overall_status'] = 'FAIL_BASELINE_MISMATCH'
        write_json(f'{OUT_DIR}/lsa2_1_gate_result.json', gate)
        print(f"\nSTOP CONDITION: |dROC-AUC| = {abs(d_roc):.6f} > {BASELINE_TOLERANCE}. "
              "See results/lsa2_1/lsa2_1_e5a_baseline_diagnostics.csv. No further experiments run.")
        sys.exit(1)
    print(f"  PASS: |dROC-AUC| = {abs(d_roc):.6f} <= {BASELINE_TOLERANCE}")

    # -------------------------------------------------------------------------
    # Negative diagnostics, then the remaining experiments
    # -------------------------------------------------------------------------
    neg_summary, buffer_conclusion, neg_dist = negative_diagnostics(df)
    pos_blocks = positive_blocks_by_year(df, is_2017_pos, [BLOCK_SIZE_M] + E9_BLOCK_SIZES_M)
    plot_map_by_elevation(df, is_2017_pos)
    experiments = build_experiments(df, e1_features, is_2017_pos, buffer_conclusion, neg_dist)

    # E10c_static and E10d reuse the E10c rows
    e10c = next(e for e in experiments if e['id'] == 'E10c_2023_local_neg_static_dynamic')
    experiments.append({**e10c, 'id': 'E10c_static', 'features': E2_STATIC_FEATURES,
                        'description': 'As E10c_2023_local_neg_static_dynamic, static features (as E2) only'})
    df_e10d, e10d_info, e10d_uni, e10d_pixels, pixel_by_id = build_e10d(df, e10c['mask'])
    gate['e10d_recompute_check'] = e10d_info
    if df_e10d is None:
        gate['overall_status'] = 'FAIL_E10D_RECOMPUTE_MISMATCH'
        write_json(f'{OUT_DIR}/lsa2_1_gate_result.json', gate)
        print(f"\nSTOP CONDITION: recomputed 2023-positive features differ from M5 by "
              f"{e10d_info['check_max_abs_diff']:.3e} > {E10D_TOL}. See {E10D_CHECK_PATH}.")
        sys.exit(1)
    experiments.append({**e10c, 'id': 'E10d_window_matched', 'data': df_e10d,
                        'description': 'As E10c_2023_local_neg_static_dynamic, with negatives\' 7 dynamic features '
                                       f'recomputed at cutoff < {E10D_NEG_CUTOFF} (M3.7 logic); positives keep M5 values'})

    # E10e: ERA5 pixel identity only, one-hot (one 0/1 column per pixel, no integer ordering)
    pixel_codes = sorted(set(pixel_by_id.values()))
    n_nofp = sum(c.startswith('px_nofp_') for c in pixel_codes)
    df_px = df.copy()
    row_pixel = df_px['model_row_id'].map(pixel_by_id)  # NaN outside the E10c rows (masked out)
    for code in pixel_codes:
        df_px[code] = (row_pixel == code).astype(int)
    experiments.append({**e10c, 'id': 'E10e_pixel_id_only', 'data': df_px, 'features': pixel_codes,
                        'description': f'ERA5 pixel identity only, one-hot ({len(pixel_codes)} pixel columns; '
                                       f'{n_nofp} rows without fingerprint given their own code)'})
    e10e_info = {'n_pixel_columns': len(pixel_codes), 'n_rows_without_fingerprint': n_nofp}

    write_json(f'{OUT_DIR}/lsa2_1_experiment_config.json', {
        'input_dataset': FROZEN_M5_DATASET_PATH,
        'input_sha256': EXPECTED_M5_SHA256,
        'spatial_cv': {
            'crs': UTM_CRS, 'block_size_m': BLOCK_SIZE_M,
            'splitter': 'StratifiedGroupKFold(shuffle=True)',
            'n_splits': N_SPLITS, 'seeds': SPATIAL_CV_SEEDS,
        },
        'default_model': {'estimator': 'ExtraTreesClassifier', **LOCKED_ET_PARAMS},
        'baseline_reference': {'source': M6_SUMMARY_PATH, 'roc_auc_mean': m6_roc, 'pr_auc_mean': m6_pr},
        'baseline_tolerance_roc_auc': BASELINE_TOLERANCE,
        'e1_sentinel2_year_constant_check': s2_check,
        'negative_buffer_interpretation': buffer_conclusion,
        'e10d_recompute': e10d_info,
        'experiments': [{k: v for k, v in e.items() if k not in ('mask', 'model_factory', 'data')}
                        for e in experiments],
    })

    for exp in experiments[1:]:
        print(f"\n[{exp['id']}] {exp['description']}")
        fold_df, oof_df, counts = run_experiment(df, exp)
        record(exp, fold_df, oof_df, counts)

    # -------------------------------------------------------------------------
    # E10f: leave-one-ERA5-pixel-out on the E10d rows, pooled OOF metrics.
    # Optional: skipped (and reported as not run) past the time budget or on error.
    # -------------------------------------------------------------------------
    import time
    E10F_BUDGET_S = 15 * 60
    e10f_status = {'status': 'not run', 'reason': ''}
    e10f_variants = [
        ('E10f_leave_pixel_out', E2_STATIC_FEATURES + DYNAMIC_PREDICTORS,
         'E10d rows/features (6 static + 7 window-matched dynamic), leave-one-ERA5-pixel-out CV, pooled OOF'),
        ('E10f_static', E2_STATIC_FEATURES,
         'E10d rows, 6 static features only, leave-one-ERA5-pixel-out CV, pooled OOF'),
    ]
    t0 = time.time()
    try:
        sub = df_e10d[e10c['mask']].reset_index(drop=True)
        codes = sub['model_row_id'].map(pixel_by_id).values
        e10f_rows = []
        for exp_id, feats, desc in e10f_variants:
            if time.time() - t0 > E10F_BUDGET_S:
                raise TimeoutError(f'time budget of {E10F_BUDGET_S // 60} min exceeded before {exp_id}')
            print(f"\n[{exp_id}] {desc}")
            fold_df, oof_df, pooled = run_leave_pixel_out(sub, feats, codes)
            e10f_rows.append((
                {'id': exp_id, 'description': desc, 'features': feats,
                 'row_filter': e10c['row_filter'], 'cv_folds': 'leave-one-ERA5-pixel-out; NOT identical to M6'},
                fold_df, oof_df,
                {'block_size_m': ERA5_PIXEL_M, 'n_pos': int(sub[TARGET_COL].sum()),
                 'n_neg': int((sub[TARGET_COL] == 0).sum()), 'n_blocks': int(len(np.unique(codes)))},
                pooled))
        elapsed = time.time() - t0
        if elapsed > E10F_BUDGET_S:
            raise TimeoutError(f'took {elapsed / 60:.1f} min > {E10F_BUDGET_S // 60} min budget')
        for exp, fold_df, oof_df, counts, pooled in e10f_rows:
            record(exp, fold_df, oof_df, counts, pooled=pooled)
            experiments.append({**exp, 'mask': e10c['mask']})
        e10f_status = {'status': 'run', 'reason': '', 'elapsed_s': round(elapsed, 1),
                       'n_folds': int(len(e10f_rows[0][1])),
                       'n_single_class_folds': int(e10f_rows[0][1]['single_class_val'].sum()),
                       'model_random_state': SPATIAL_CV_SEEDS[0]}
        pos_by_px = sub.loc[sub[TARGET_COL] == 1].assign(px=codes[sub[TARGET_COL].values == 1])['px'].value_counts()
        e10f_status['largest_pos_pixel'] = pos_by_px.index[0]
        e10f_status['largest_pos_pixel_n_pos'] = int(pos_by_px.iloc[0])
        e10f_status['largest_pos_pixel_share'] = float(pos_by_px.iloc[0] / pos_by_px.sum())
    except Exception as e:  # E10f is optional by design: record why and continue
        e10f_status = {'status': 'not run', 'reason': f'{type(e).__name__}: {e}'}
        print(f"\n[E10f] not run: {e10f_status['reason']}")
    gate['e10f'] = e10f_status

    # -------------------------------------------------------------------------
    # Outputs
    # -------------------------------------------------------------------------
    fold_results = pd.concat(all_folds, ignore_index=True)
    fold_results.to_csv(f'{OUT_DIR}/lsa2_1_fold_results.csv', index=False)
    oof = pd.concat(all_oof, ignore_index=True)
    oof['provenance'] = DATA_PROVENANCE
    oof.to_parquet(f'{OUT_DIR}/lsa2_1_oof_predictions.parquet', index=False)
    # Every run re-executes all experiments, so the table is rewritten (no stale or duplicate rows).
    ablation = pd.DataFrame(ablation_rows, columns=ABLATION_COLUMNS)
    ablation.to_csv(ABLATION_TABLE_PATH, index=False)
    print(f"\n[Outputs] {ABLATION_TABLE_PATH}: {len(ablation)} experiment row(s)")

    gate['experiments_run'] = [e['id'] for e in experiments]
    gate['negative_buffer_interpretation'] = buffer_conclusion
    gate['overall_status'] = 'PASS'
    write_json(f'{OUT_DIR}/lsa2_1_gate_result.json', gate)

    # -------------------------------------------------------------------------
    # Report
    # -------------------------------------------------------------------------
    base = gate['baseline_reproduction']
    table_md = ("| Experiment | cv_scheme | pooled/mean | n_pos | n_neg | groups | n_feat | ROC-AUC | PR-AUC "
                "| ΔROC vs M6 | runs | Folds |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n")
    for _, r in ablation.iterrows():
        folds = 'same as M6' if r['cv_folds'] == FOLDS_M6 else '**re-split, ≠ M6**'
        if r['pooled_or_mean'] == 'pooled':
            roc_s, pr_s = f"{r['roc_auc_mean']:.4f}", f"{r['pr_auc_mean']:.4f}"
            runs_s = f"{r['n_runs']} folds ({r['n_single_class_folds']} single-class)"
        else:
            roc_s = f"{r['roc_auc_mean']:.4f} ± {r['roc_auc_std']:.4f}"
            pr_s = f"{r['pr_auc_mean']:.4f} ± {r['pr_auc_std']:.4f}"
            runs_s = f"{r['n_runs']}/{EXPECTED_N_RUNS}"
        table_md += (f"| `{r['experiment_id']}` | {r['cv_scheme']} | {r['pooled_or_mean']} | {r['n_pos']} | "
                     f"{r['n_neg']} | {r['n_blocks']} | {r['n_features']} | {roc_s} | {pr_s} | "
                     f"{r['delta_roc_auc_vs_m6']:+.4f} | {runs_s} | {folds} |\n")
    if e10f_status['status'] == 'run':
        e10f_md = (f"Run in {e10f_status['elapsed_s']} s: {e10f_status['n_folds']} folds (one per ERA5 pixel), "
                   f"{e10f_status['n_single_class_folds']} of them single-class. ROC-AUC and PR-AUC are computed once "
                   "on the pooled out-of-fold predictions of all folds (no per-fold mean, no sd). LeaveOneGroupOut has "
                   f"no shuffling seed; ExtraTrees uses random_state={e10f_status['model_random_state']} "
                   "(first predetermined seed) so the run is deterministic. Pooling mixes scores from models trained "
                   "on different folds, so the pooled AUC also reflects calibration differences between folds. "
                   f"One pixel (`{e10f_status['largest_pos_pixel']}`) holds {e10f_status['largest_pos_pixel_n_pos']} "
                   f"of {e10d_info['n_pos']} positives ({e10f_status['largest_pos_pixel_share']:.0%}); when it is held out "
                   "the model trains on the few remaining positives and scores that whole pixel low, which dominates "
                   "the pooled ranking. A pooled AUC below 0.5 here reflects this fold structure rather than a "
                   "reliable estimate of out-of-pixel skill. Per-pixel OOF scores are in the OOF parquet.")
    else:
        e10f_md = f"**E10f not run.** Reason: {e10f_status['reason']}"
    exp_md = ''.join(f"- `{e['id']}`: {e['description']}. Rows: {e['row_filter']}. "
                     f"Features: `{', '.join(e['features'])}`.\n" for e in experiments)
    s2_md = ', '.join(f"`{b}` max {v['max_unique_values_within_year']} values/year"
                      for b, v in s2_check.items())
    has_e2b = any(e['id'] == 'E2b_static_steep_neg' for e in experiments)
    resplit_ids = ', '.join(f"`{e['id']}`" for e in experiments if e['cv_folds'] != FOLDS_M6)
    e10_md = '; '.join(f"`{e['id']}`: {e['row_filter']}" for e in experiments if e['id'].startswith('E10'))
    e10_fallback = sum(e['id'].startswith('E10') for e in experiments) > 1
    uni_md = ("| Feature | AUC E10c (M5) | AUC E10d (recomputed neg) | separation E10c | separation E10d |\n"
              "|---|---|---|---|---|\n")
    for _, r in e10d_uni.iterrows():
        uni_md += (f"| `{r['feature']}` | {r['auc_e10c']:.3f} | {r['auc_e10d']:.3f} | "
                   f"{r['separation_e10c']:.3f} | {r['separation_e10d']:.3f} |\n")
    px = e10d_pixels
    blocks_md = ("| Block size | Blocks (total) | Blocks with 2017 pos | Blocks with 2023 pos | "
                 "Blocks with any pos | Blocks with neg | Mixed-class blocks |\n|---|---|---|---|---|---|---|\n")
    for _, r in pos_blocks.iterrows():
        blocks_md += (f"| {r['block_size_km']} km | {r['n_blocks_total']} | {r['n_blocks_with_2017_pos']} | "
                      f"{r['n_blocks_with_2023_pos']} | {r['n_blocks_with_any_pos']} | {r['n_blocks_with_neg']} | "
                      f"{r['n_blocks_mixed_class']} |\n")
    pct = ' / '.join(f"p{p} {neg_summary[f'p{p}']:,.0f}" for p in DIST_PERCENTILES)

    report = f"""# LSA v2.1 — Shortcut Probe

> **Scope disclaimer**: experimental research prototype. These results are retrospective
> cross-validation on historical data and are not evidence of operational or life-safety performance.

## 1. Purpose
Probe whether the M6 spatial-CV performance of LSA v1.0 relies on a shortcut. LSA v1.0 is
frozen: this study only reads `{FROZEN_M5_DATASET_PATH}` and M6 results; no model is
written to `models/lsa/v1/`.

## 2. Shared evaluation protocol
Implemented once in `src/lsa/evaluation/spatial_cv.py` (logic copied from M6, not imported):
- Spatial blocks: {BLOCK_SIZE_M // 1000} km grid in `{UTM_CRS}` ({input_checks['n_spatial_blocks'][0]} blocks on the full dataset)
- `StratifiedGroupKFold(n_splits={N_SPLITS}, shuffle=True)`, seeds `{SPATIAL_CV_SEEDS}` → {EXPECTED_N_RUNS} runs per experiment
- Model: locked ExtraTrees (`n_estimators=100, max_features='sqrt', bootstrap=False`), native NaN handling
- Summary: mean and sample std (ddof=1) over the {EXPECTED_N_RUNS} fold-seed runs

## 3. Baseline gate (E5a vs M6)
| | M6 | E5a | abs Δ |
|---|---|---|---|
| ROC-AUC | {base['m6_roc_auc_mean']:.6f} | {base['e5a_roc_auc_mean']:.6f} | {base['abs_delta_roc_auc']:.6f} |
| PR-AUC | {base['m6_pr_auc_mean']:.6f} | {base['e5a_pr_auc_mean']:.6f} | {base['abs_delta_pr_auc']:.6f} |

- Tolerance: |ΔROC-AUC| ≤ {BASELINE_TOLERANCE} → **{base['status']}**
- Fold membership identical to `{M6_CV_MANIFEST_PATH}`: **{base['fold_manifest']['identical']}**

## 4. Experiments
{exp_md}
E1 notes: the 7 `is_nan` flags are all-or-nothing per row (0 partial-missing rows), and the
718 all-NaN rows are exactly the 718 2017 positives. Sentinel-2 year-constant check: {s2_md};
{'no band is year-constant, so none is included in E1' if len(e1_features) == len(ISNAN_FEATURES) + 1 else 'year-constant bands are included in E1'}.
`event_year`, `event_date`, `temporal_cutoff_date`, `landslide_presence` and any label-derived column are excluded from every feature set;
`event_year` is used only as a row filter for E3/E4.

**Fold comparability**: {resplit_ids} either drop rows or change the block size, so blocks and folds are
re-split with the same seeds. **Their folds are not identical to M6**, and their Δ vs M6 does not compare
the same partition (row-filtered experiments also compare different populations).

**E9** re-runs E2 and E3 with {', '.join(f'{b // 1000}' for b in E9_BLOCK_SIZES_M)} km blocks
(`assign_spatial_blocks(block_size_m=...)`; the 5 km default is unchanged, so E5a is unaffected).
Larger blocks mean fewer groups, so single-class validation folds become more likely; see `valid runs`.

**E10** keeps only negatives within {E10_MAX_DIST_M // 1000} km of the nearest positive (distances from section 6a):
{e10_md}.
**E10b / E10c** restrict to a single event year, with negatives within {E10_MAX_DIST_M // 1000} km of that year's
positives (distance recomputed against that year's positives only): E10b uses 2017 positives and static
features; E10c uses 2023 positives with static + 7 dynamic features, because the 2017 positives have no
dynamic data (all NaN). Few blocks hold positives here, so check `valid runs`.
{f'Fewer than {E10_MIN_NEG} negatives remained at {E10_MAX_DIST_M // 1000} km, so {", ".join(f"{d // 1000}" for d in E10_FALLBACK_DISTS_M)} km were also run.' if e10_fallback else f'At least {E10_MIN_NEG} negatives remained at {E10_MAX_DIST_M // 1000} km, so the wider thresholds were not needed.'}

**Spatial clustering of positives**: the 718 2017 positives fall in only
{input_checks['n_blocks_with_2017_positives']} of the {input_checks['n_spatial_blocks'][0]} blocks
(2023 positives: {input_checks['n_blocks_with_2023_positives']} blocks). Folds therefore carry very uneven
positive counts, which explains the large fold-to-fold spread in E1 and E4. A validation fold with a single
class has undefined ROC-AUC; such folds are excluded from mean/sd and counted in `n_single_class_folds`
(the "valid runs" column shows how many of the {EXPECTED_N_RUNS} runs remain).

**E10c_static** uses the E10c rows with the 6 static features only.

**E10d_window_matched** uses the E10c rows and features. The 7 dynamic features of the
{e10d_info['n_neg']} negatives are recomputed from `{M3_6_RAW_DIR}/` with the aggregation logic of
`experiments/lsa/m3/run_m3_7_aggregation.py` (copied, not imported; `results/m3_7` untouched), using
cutoff `source_date < {E10D_NEG_CUTOFF}` (the 2023 event date) and the complete-calendar-year rule, i.e. years
{e10d_info['eligible_years_neg']}; M5 negatives used years 2017–2023 with cutoff 2023-12-31. The
{e10d_info['n_pos']} positives keep their M5 values. Recomputed values: `{E10D_FEATURES_PATH}`.
- Correctness check: recomputing {E10D_CHECK_N_POS} random 2023 positives (seed {E10D_CHECK_SEED}, ids
  {e10d_info['check_ids']}) with the same code gives max |diff| vs M5 = {e10d_info['check_max_abs_diff']:.2e}
  (tolerance {E10D_TOL:.0e}) → **{e10d_info['check_status']}**. Over all {e10d_info['n_pos']} 2023 positives:
  max |diff| = {e10d_info['all_2023_pos_max_abs_diff']:.2e} (`{E10D_CHECK_PATH}`).
- Recomputed negatives with NaN: {e10d_info['neg_nan_counts_recomputed']}.

Univariate ROC-AUC of each dynamic feature on the E10c rows (no CV; AUC < 0.5 means the feature is lower for
positives; separation = max(AUC, 1 − AUC)), `{E10D_UNIVARIATE_PATH}`:

{uni_md}
Rainfall histograms by class, before/after recomputation: `{FIG_E10D_RAIN_PATH}`.

ERA5-Land pixels (~{ERA5_PIXEL_M} m) in the E10c rows, identified empirically from identical raw temperature
series (`{E10D_PIXELS_PATH}`): {px['n_pixels_total']} distinct pixels; {px['n_pixels_with_pos']} contain
positives, {px['n_pixels_with_neg']} contain negatives, {px['n_pixels_shared_pos_neg']} contain both
({px['n_rows_without_fingerprint']} rows without a fingerprint).

## 5. Ablation table (`{ABLATION_TABLE_PATH}`)
{table_md}
### 5.1 Blocks containing positives, by event year (`{POS_BLOCKS_PATH}`)
{blocks_md}
`cv_scheme`: `spatial_5km` is the shared protocol (E9 rows use 10/20/30 km blocks and are labelled
accordingly); `leave_pixel_out` is E10f. `groups` = spatial blocks, or ERA5 pixels for E10f.

### 5.1a E10e and E10f (E10d rows: {e10d_info['n_pos']} 2023 positives + {e10d_info['n_neg']} negatives within 20 km)
- **E10e_pixel_id_only**: the only input is the ERA5 pixel, defined as in `{E10D_PIXELS_PATH}` (rows with an
  identical raw temperature series share a pixel), one-hot encoded ({e10e_info['n_pixel_columns']} 0/1 columns, no
  integer code, so no artificial ordering). Rows without a fingerprint: {e10e_info['n_rows_without_fingerprint']}
  (each would get its own code). Shared 5 km spatial CV, seeds and locked ExtraTrees as E5a.
- **E10f_leave_pixel_out / E10f_static**: E10d features (6 static + 7 window-matched dynamic) and, as reference,
  the 6 static features only, evaluated with LeaveOneGroupOut over ERA5 pixels. {e10f_md}

### 5.2 Map
Positives (2017 squares, 2023 triangles) and negatives (circles), coloured by elevation: `{FIG_MAP_PATH}`.

## 6. Negative sampling diagnostics (`{NEG_DIAG_PATH}`)
**(a) Distance from each negative to the nearest positive** (m, `{UTM_CRS}`, n = {neg_summary['n_negatives']}):
min {neg_summary['min']:,.0f} / {pct} / max {neg_summary['max']:,.0f}.
Share within 1 km: {neg_summary[f'frac_within_{BUFFER_M}m']:.1%}; within 2 km: {neg_summary[f'frac_within_{2 * BUFFER_M}m']:.1%};
within 5 km: {neg_summary[f'frac_within_{5 * BUFFER_M}m']:.1%}. Figure: `{FIG_DISTANCE_PATH}`.

**(b) Terrain by class**: {neg_summary['frac_neg_slope_lt_5deg']:.1%} of negatives have slope < 5°,
{neg_summary['frac_neg_slope_lt_10deg']:.1%} have slope < 10° (positives: {neg_summary['frac_pos_slope_lt_10deg']:.1%} < 10°).
Median slope neg/pos: {neg_summary['slope_median_neg']:.0f}° / {neg_summary['slope_median_pos']:.0f}°.
Median elevation neg/pos: {neg_summary['elevation_median_neg']:,.0f} m / {neg_summary['elevation_median_pos']:,.0f} m;
{neg_summary['frac_neg_elevation_below_min_pos']:.1%} of negatives lie below the lowest positive ({neg_summary['min_pos_elevation']:,.0f} m).
Figure: `{FIG_SLOPE_ELEV_PATH}`.

**(c) Interpretation of the 1 km buffer: `{buffer_conclusion}`.** Rule: {neg_summary['decision_rule']}.
{('No negative lies within 1 km, but negatives are spread over tens of km (median ' + f"{neg_summary['p50'] / 1000:.0f}" + ' km) rather than concentrated at the buffer edge: the buffer acts as an exclusion zone around positives, not a sampling ring. Negatives therefore come from different terrain, mainly much lower elevation (see (b)); slope differs less. Class separation can then reflect sampling geography rather than landslide susceptibility.') if buffer_conclusion == 'EXCLUSION_ZONE' else ''}
{f"E2b_static_steep_neg was added: negatives with slope ≥ {STEEP_SLOPE_DEG}° kept = {int(neg_summary['n_neg_slope_ge_10deg'])} of {int(neg_summary['n_negatives'])}; classes not rebalanced." if has_e2b else 'E2b was not run (buffer is not an exclusion zone).'}

## 7. Artifacts
- `results/lsa2_1/lsa2_1_ablation.csv`, `lsa2_1_fold_results.csv`, `lsa2_1_oof_predictions.parquet`
- `results/lsa2_1/lsa2_1_negative_diagnostics.csv`, `lsa2_1_neg_distance_to_positive.png`, `lsa2_1_slope_elevation_by_class.png`
- `results/lsa2_1/lsa2_1_positive_blocks_by_year.csv`, `lsa2_1_map_by_elevation.png`
- `results/lsa2_1/lsa2_1_e10d_recomputed_features.csv`, `lsa2_1_e10d_recompute_check.csv`,
  `lsa2_1_e10d_univariate_auc.csv`, `lsa2_1_e10d_era5_pixels.csv`, `lsa2_1_e10d_rainfall_hist.png`
- `results/lsa2_1/lsa2_1_gate_result.json`, `lsa2_1_experiment_config.json`, `lsa2_1_environment.json`
- Data provenance: `{DATA_PROVENANCE}`
"""
    for path in (f'{OUT_DIR}/lsa2_1_report.md', 'reports/lsa2_1_report.md'):
        with open(path, 'w', encoding='utf-8') as f:
            f.write(report)
    print("  Report: results/lsa2_1/lsa2_1_report.md, reports/lsa2_1_report.md")
    print("\nLSA2_1_STATUS = PASS")


if __name__ == '__main__':
    main()
