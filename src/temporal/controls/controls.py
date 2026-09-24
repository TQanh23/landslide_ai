"""Negative sampling and control baselines."""
import numpy as np
import pandas as pd

def temporal_shuffled_control(series: pd.Series, seed: int = 42) -> pd.Series:
    rng = np.random.RandomState(seed)
    shuffled = series.values.copy()
    rng.shuffle(shuffled)
    return pd.Series(shuffled, index=series.index)
