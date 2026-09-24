"""Data preprocessing adhering to M5 frozen pipeline."""
import pandas as pd
import numpy as np

def clean_lsa_features(df: pd.DataFrame, feature_cols: list) -> pd.DataFrame:
    df = df.copy()
    for col in feature_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df
