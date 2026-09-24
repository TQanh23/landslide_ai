"""Provenance labeling for LEWS datasets."""
from enum import Enum
import pandas as pd

class ProvenanceTag(str, Enum):
    PHYSICAL_SENSOR = "PHYSICAL_SENSOR"
    SIMULATED_SENSOR = "SIMULATED_SENSOR"
    HISTORICAL_REMOTE_SENSING = "HISTORICAL_REMOTE_SENSING"
    HISTORICAL_EVENT = "HISTORICAL_EVENT"

def tag_dataframe(df: pd.DataFrame, tag: ProvenanceTag) -> pd.DataFrame:
    df = df.copy()
    df["provenance"] = tag.value
    return df
