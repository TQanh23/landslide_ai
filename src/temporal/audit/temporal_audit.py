"""Zero Lookahead Leakage verification."""
import pandas as pd

def check_zero_lookahead(df: pd.DataFrame, time_col: str, event_time_col: str) -> bool:
    violators = df[pd.to_datetime(df[time_col]) >= pd.to_datetime(df[event_time_col])]
    return len(violators) == 0
