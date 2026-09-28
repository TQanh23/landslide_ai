"""Locked spatial cross-validation protocol for LSA experiments.

Logic copied from experiments/lsa/m6/run_m6_model_evaluation.py (not imported):
- 5 km x 5 km blocks in UTM Zone 48N (EPSG:32648), block id "bx_by"
- StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed), groups = block id
- predetermined seeds [17, 29, 41, 53, 67] -> 25 fold-seed evaluations
- locked ExtraTreesClassifier, only random_state varies with the seed
- summary std uses ddof=1 over the 25 runs (same as m6_overall_summary.json)
"""
import numpy as np
import pandas as pd
from pyproj import Transformer
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import roc_auc_score, average_precision_score
from sklearn.model_selection import StratifiedGroupKFold

SPATIAL_CV_SEEDS = [17, 29, 41, 53, 67]
N_SPLITS = 5
BLOCK_SIZE_M = 5000
UTM_CRS = "EPSG:32648"

LOCKED_ET_PARAMS = {
    'n_estimators': 100,
    'criterion': 'gini',
    'max_depth': None,
    'min_samples_split': 2,
    'min_samples_leaf': 1,
    'max_features': 'sqrt',
    'bootstrap': False,
    'class_weight': None,
    'n_jobs': -1,
}


def make_locked_extra_trees(seed):
    return ExtraTreesClassifier(**LOCKED_ET_PARAMS, random_state=seed)


def assign_spatial_blocks(df, lon_col='lon', lat_col='lat', block_size_m=BLOCK_SIZE_M):
    """Return the 'bx_by' spatial block id for each row (UTM 48N integer grid bins)."""
    transformer = Transformer.from_crs("EPSG:4326", UTM_CRS, always_xy=True)
    x_utm, y_utm = transformer.transform(df[lon_col].values, df[lat_col].values)
    block_x = (pd.Series(x_utm, index=df.index) // block_size_m).astype(int)
    block_y = (pd.Series(y_utm, index=df.index) // block_size_m).astype(int)
    return (block_x.astype(str) + '_' + block_y.astype(str)).rename('spatial_block_id')


def make_spatial_folds(y, groups, seeds=SPATIAL_CV_SEEDS, n_splits=N_SPLITS):
    """Build {(seed, fold): (train_idx, val_idx)} with positional indices.

    Asserts zero block overlap between train and validation, and that every row
    is validated exactly once per seed.
    """
    y = np.asarray(y)
    groups = np.asarray(groups)
    n = len(y)
    folds = {}
    for seed in seeds:
        sgkf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
        splits = list(sgkf.split(np.zeros(n), y, groups=groups))
        assert len(splits) == n_splits, f"Seed {seed} produced {len(splits)} splits"
        val_count = np.zeros(n, dtype=int)
        for fold_idx, (train_idx, val_idx) in enumerate(splits):
            overlap = set(groups[train_idx]) & set(groups[val_idx])
            assert not overlap, f"Spatial leakage seed {seed} fold {fold_idx}: {len(overlap)} blocks"
            val_count[val_idx] += 1
            folds[(seed, fold_idx)] = (train_idx, val_idx)
        assert (val_count == 1).all(), f"Seed {seed} does not validate every row exactly once"
    return folds


def run_spatial_cv(df, features, target='label', model_factory=None,
                   seeds=SPATIAL_CV_SEEDS, n_splits=N_SPLITS, groups=None,
                   id_col='model_row_id'):
    """Run the locked spatial CV protocol.

    model_factory(seed) -> unfitted classifier; defaults to the locked ExtraTrees.
    groups overrides the default 5 km UTM blocks (e.g. for blocking ablations).
    Returns (fold_df, oof_df).
    """
    if model_factory is None:
        model_factory = make_locked_extra_trees
    if groups is None:
        groups = assign_spatial_blocks(df)
    groups = np.asarray(groups)
    y = df[target].values
    X = df[list(features)]
    ids = df[id_col].values if id_col in df.columns else np.arange(len(df))

    folds = make_spatial_folds(y, groups, seeds=seeds, n_splits=n_splits)

    fold_records, oof_frames = [], []
    for seed in seeds:
        for fold_idx in range(n_splits):
            train_idx, val_idx = folds[(seed, fold_idx)]
            model = model_factory(seed)
            model.fit(X.iloc[train_idx], y[train_idx])
            proba = model.predict_proba(X.iloc[val_idx])[:, 1]
            assert np.isfinite(proba).all(), f"Non-finite probability seed {seed} fold {fold_idx}"
            y_val = y[val_idx]
            fold_records.append({
                'seed': seed,
                'fold': fold_idx,
                'n_train': len(train_idx),
                'n_val': len(val_idx),
                'n_pos_val': int(y_val.sum()),
                'n_val_groups': int(len(np.unique(groups[val_idx]))),
                'roc_auc': float(roc_auc_score(y_val, proba)),
                'pr_auc': float(average_precision_score(y_val, proba)),
            })
            oof_frames.append(pd.DataFrame({
                'seed': seed,
                'fold': fold_idx,
                id_col: ids[val_idx],
                'spatial_block_id': groups[val_idx],
                'y_true': y_val,
                'y_pred_proba': proba,
            }))
    return pd.DataFrame(fold_records), pd.concat(oof_frames, ignore_index=True)


def summarize_folds(fold_df, metrics=('roc_auc', 'pr_auc')):
    """Mean / std (ddof=1) / min / max over all fold-seed runs."""
    out = {'n_runs': int(len(fold_df))}
    for m in metrics:
        vals = fold_df[m].values
        out[m] = {
            'mean': float(np.mean(vals)),
            'std': float(np.std(vals, ddof=1)),
            'min': float(np.min(vals)),
            'max': float(np.max(vals)),
        }
    return out
