"""Lagged feature construction for time-series trigger."""
import pandas as pd

def compute_antecedent_rainfall(rainfall_series: pd.Series, window_days: int) -> pd.Series:
    return rainfall_series.rolling(window=f"{window_days}D").sum()
