"""Sensor QC validation."""
import numpy as np
import pandas as pd

def check_stuck_sensor(series: pd.Series, threshold_stdev: float = 1e-4) -> bool:
    clean = series.dropna()
    if len(clean) < 10:
        return False
    return float(clean.std()) < threshold_stdev
