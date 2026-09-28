"""Shared evaluation protocol for LSA experiments (spatial CV)."""
from .spatial_cv import (
    SPATIAL_CV_SEEDS,
    N_SPLITS,
    BLOCK_SIZE_M,
    UTM_CRS,
    LOCKED_ET_PARAMS,
    make_locked_extra_trees,
    assign_spatial_blocks,
    make_spatial_folds,
    run_spatial_cv,
    summarize_folds,
)
