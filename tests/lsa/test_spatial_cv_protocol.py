"""Locked LSA spatial CV protocol (src/lsa/evaluation/spatial_cv.py), cleanup PR 1. Synthetic points only."""
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier

from src.lsa.evaluation import spatial_cv as S


def synthetic(n=200, seed=0):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"lon": rng.uniform(104.3, 105.0, n), "lat": rng.uniform(21.4, 22.1, n),
                       "f1": rng.normal(size=n), "f2": rng.normal(size=n)})
    df["label"] = (np.arange(n) % 4 == 0).astype(int)
    return df


def test_locked_constants():
    assert S.SPATIAL_CV_SEEDS == [17, 29, 41, 53, 67]
    assert S.N_SPLITS == 5
    assert S.BLOCK_SIZE_M == 5000
    assert S.UTM_CRS == "EPSG:32648"
    assert S.LOCKED_ET_PARAMS == {"n_estimators": 100, "criterion": "gini", "max_depth": None,
                                  "min_samples_split": 2, "min_samples_leaf": 1, "max_features": "sqrt",
                                  "bootstrap": False, "class_weight": None, "n_jobs": -1}
    assert S.make_locked_extra_trees(17).get_params()["random_state"] == 17


def test_blocks_are_5_km():
    df = pd.DataFrame({"lon": [104.80, 104.80, 104.80], "lat": [21.700, 21.7001, 21.80]})
    b = S.assign_spatial_blocks(df)
    assert b.iloc[0] == b.iloc[1] and b.iloc[0] != b.iloc[2]  # ~11 m apart same block, ~11 km apart not


def test_folds_no_block_leak_and_each_row_once_per_seed():
    df = synthetic()
    groups = np.asarray(S.assign_spatial_blocks(df))
    folds = S.make_spatial_folds(df["label"].values, groups)
    assert sorted(folds) == [(s, f) for s in S.SPATIAL_CV_SEEDS for f in range(S.N_SPLITS)]
    for seed in S.SPATIAL_CV_SEEDS:
        count = np.zeros(len(df), dtype=int)
        for f in range(S.N_SPLITS):
            tr, va = folds[(seed, f)]
            assert not set(groups[tr]) & set(groups[va])
            count[va] += 1
        assert (count == 1).all()


def test_run_spatial_cv_shape():
    df = synthetic()
    fold_df, oof = S.run_spatial_cv(df, ["f1", "f2"],
                                    model_factory=lambda s: ExtraTreesClassifier(n_estimators=5, random_state=s,
                                                                                 n_jobs=1))
    assert len(fold_df) == 25 and len(oof) == 5 * len(df)
    assert S.summarize_folds(fold_df)["n_runs"] == 25
