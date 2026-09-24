"""Rolling window slicing."""
import pandas as pd

def extract_pre_event_window(df: pd.DataFrame, event_time, window_hours: int = 72) -> pd.DataFrame:
    t_end = pd.to_datetime(event_time, utc=True)
    t_start = t_end - pd.Timedelta(hours=window_hours)
    df = df.copy()
    df["dt"] = pd.to_datetime(df["timestamp"], utc=True)
    return df[(df["dt"] >= t_start) & (df["dt"] < t_end)]
