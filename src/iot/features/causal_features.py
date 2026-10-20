"""Causal temporal features from QC-checked streams (m12_6).

Contract: results/m11_6/m11_6_temporal_feature_contract.json (1h/3h/24h trailing, 3h_change,
source_timestamp <= prediction_timestamp, 3h reference in absolute time).
- change_over: port of M11.4 C7 (experiments/iot/m11/run_m11_4_correction.py lines 405-424):
  x(t) - x(t - lag) with an exact timestamp match, no interpolation; NaN if the reference timestamp is absent
  or its value is NaN.
- trailing: mean and count of non-NaN values over (t - window, t]. No coverage threshold: n_valid is reported.
- build_features: both applied to VALID values only (any other QC state -> NaN) on the regular grid.
Grid label t is the bin start and the observation behind it lies in [t, t + sp), so each feature row carries
prediction_timestamp = t + sp; every source observation is earlier than it. Pure functions.
"""
import pandas as pd

FEATURE_SENSORS = ("soil_moisture_20cm", "soil_moisture_40cm", "soil_moisture_60cm", "temperature", "humidity", "rain_raw")
WINDOWS = {"1h": pd.Timedelta(hours=1), "3h": pd.Timedelta(hours=3), "24h": pd.Timedelta(hours=24)}
LAG = pd.Timedelta(hours=3)


def change_over(series: pd.Series, lag=LAG) -> pd.Series:
    """x(t) - x(t - lag); series indexed by a unique DatetimeIndex."""
    if not series.index.is_unique:
        raise ValueError("index must be unique")
    ref = series.reindex(series.index - pd.Timedelta(lag))
    return pd.Series(series.to_numpy(dtype=float) - ref.to_numpy(dtype=float), index=series.index)


def trailing(series: pd.Series, window):
    """(mean, n_valid) over (t - window, t]; series indexed by a sorted DatetimeIndex."""
    if not series.index.is_monotonic_increasing:
        raise ValueError("index must be sorted")
    r = series.astype(float).rolling(pd.Timedelta(window))  # time-based window is closed on the right
    return r.mean(), r.count().astype(int)


def build_features(qc: pd.DataFrame, sampling_period, sensors=FEATURE_SENSORS) -> pd.DataFrame:
    """qc: long frame with quality_flag (output of apply_qc_v2 / evaluate_node_health) on a regular grid.
    Returns one row per (node_id, timestamp)."""
    sp = pd.Timedelta(sampling_period)
    parts = []
    for node, g in qc[qc["sensor"].isin(sensors)].groupby("node_id", sort=True):
        first = g[g["sensor"] == sensors[0]].set_index("timestamp").sort_index()
        out = pd.DataFrame(index=first.index)
        out["prediction_timestamp"] = out.index + sp
        out["obs_timestamp"] = first["obs_timestamp"] if "obs_timestamp" in first else pd.NaT
        for s in sensors:
            gs = g[g["sensor"] == s].set_index("timestamp").sort_index()
            if not gs.index.equals(out.index):
                raise ValueError(f"{node}: sensor {s} is not on the same grid")
            v = gs["value"].where(gs["quality_flag"] == "VALID")
            out[f"{s}_change_3h"] = change_over(v)
            for name, w in WINDOWS.items():
                m, n = trailing(v, w)
                out[f"{s}_mean_{name}"] = m
                out[f"{s}_nvalid_{name}"] = n
        for c in ("provenance", "transmission"):
            out[c] = first[c]
        out.insert(0, "node_id", node)
        parts.append(out.reset_index())
    return pd.concat(parts, ignore_index=True)
