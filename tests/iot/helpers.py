"""Synthetic stream builders for m12_1 tests. All data is SIMULATED_SENSOR, seed 2026."""
import numpy as np
import pandas as pd

SEED = 2026
T0 = pd.Timestamp("2026-01-01T00:00:00Z")
TAG = "SIMULATED_SENSOR"


def make_stream(values, sampling_period=pd.Timedelta(minutes=10), sensor="tilt", timestamps=None,
                node_id="SIM_NODE", provenance=TAG):
    values = np.asarray(values, dtype=float)
    if timestamps is None:
        timestamps = T0 + np.arange(len(values)) * pd.Timedelta(sampling_period)
    return pd.DataFrame({
        "node_id": node_id,
        "sensor": sensor,
        "timestamp": pd.DatetimeIndex(timestamps),
        "value": values,
        "provenance": provenance,
    })


def noise(n, scale=0.05, seed=SEED):
    return np.random.default_rng(seed).normal(0.0, scale, size=n)


def qc_frame(flags, sampling_period=pd.Timedelta(minutes=10), timestamps=None, sensor="tilt"):
    """Frame with given QC flags, for health tests."""
    df = make_stream(np.zeros(len(flags)), sampling_period, sensor=sensor, timestamps=timestamps)
    df["quality_flag"] = list(flags)
    return df
