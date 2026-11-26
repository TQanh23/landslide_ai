"""Per-sensor quality control, ported from M11.4 (final audited M11 logic, closed at M11.6).

Source: experiments/iot/m11/run_m11_4_correction.py lines 251-287.
Contract: results/m11_6/m11_6_qc_contract.json (precedence MISSING > OUTLIER > STUCK > VALID).
Sample-count rules are expressed as durations (m12_1 deviations D1, D2).
Pure functions: no file I/O, no paths.
"""
import math
from typing import Optional, Sequence

import numpy as np
import pandas as pd

from src.iot.quality.thresholds import PLACEHOLDER_UNCALIBRATED

QC_STATES = ("VALID", "MISSING", "OUTLIER", "STUCK")
QC_REASONS = ("NONE", "MISSING_VALUE", "RANGE_OUTLIER", "ROC_OUTLIER", "STUCK_VARIANCE")

# Invariant 4 provenance tags.
PROVENANCE_TAGS = (
    "PHYSICAL_SENSOR_LAB",
    "THIRD_PARTY_SENSOR",
    "SIMULATED_SENSOR",
    "HISTORICAL_REMOTE_SENSING",
    "HISTORICAL_EVENT",
)

DEFAULT_STREAM_KEYS = ("node_id", "sensor")


def validate_single_provenance(df: pd.DataFrame) -> str:
    """Return the single provenance tag of df; raise if absent, invalid or mixed (R6)."""
    if "provenance" not in df.columns:
        raise ValueError("input has no 'provenance' column")
    if df.empty:
        raise ValueError("input has no records")
    if df["provenance"].isna().any():
        raise ValueError("input has records without a provenance tag")
    tags = pd.unique(df["provenance"])
    if len(tags) != 1:
        raise ValueError(f"input mixes provenance tags {sorted(tags)}; process one tag per call")
    tag = tags[0]
    if tag not in PROVENANCE_TAGS:
        raise ValueError(f"unknown provenance tag {tag!r}")
    return tag


def validate_stream_frame(df: pd.DataFrame, stream_keys: Sequence[str], required: Sequence[str]) -> pd.DataFrame:
    """Check columns, timestamps and provenance; return a copy sorted by (stream_keys, timestamp)."""
    missing_cols = [c for c in (*stream_keys, "timestamp", *required) if c not in df.columns]
    if missing_cols:
        raise ValueError(f"missing columns: {missing_cols}")
    validate_single_provenance(df)
    ts = df["timestamp"]
    if not pd.api.types.is_datetime64_any_dtype(ts) or ts.dt.tz is None:
        raise ValueError("timestamp must be timezone-aware datetime64 (absolute UTC)")
    if ts.isna().any():
        raise ValueError("timestamp contains NaT")
    if df.duplicated(subset=[*stream_keys, "timestamp"]).any():
        raise ValueError("duplicate timestamps within a stream")
    return df.sort_values([*stream_keys, "timestamp"], kind="mergesort").reset_index(drop=True)


def _check_period(sampling_period) -> pd.Timedelta:
    sp = pd.Timedelta(sampling_period)
    if sp <= pd.Timedelta(0):
        raise ValueError("sampling_period must be positive")
    return sp


STUCK_METHODS = ("variance", "exact")


def check_stuck_sensor(series: pd.Series, sampling_period, stuck_window: Optional[pd.Timedelta] = None,
                       min_coverage: float = 1.0, method: str = "variance") -> pd.Series:
    """STUCK mask for one stream (M11: rolling(6, min_periods=6).var() == 0; D1).

    series: float values indexed by a sorted, unique DatetimeIndex.
    The window is (t - stuck_window, t] and needs at least max(2, ceil(min_coverage * ceil(stuck_window /
    sampling_period))) non-NaN samples; with the default min_coverage = 1.0 it must be fully covered, so a NaN or a
    timestamp gap inside the window blocks STUCK. x(t) must not be NaN.
    method "variance" (default, M11): rolling variance (ddof=1) exactly 0; pandas leaves float residue on some
    constant windows, so they are not flagged (m12_28 D2). method "exact" (m12_30): rolling max == rolling min.
    """
    if method not in STUCK_METHODS:
        raise ValueError(f"method must be one of {STUCK_METHODS}, got {method!r}")
    sp = _check_period(sampling_period)
    window = pd.Timedelta(stuck_window if stuck_window is not None else PLACEHOLDER_UNCALIBRATED["stuck_window"])
    n_window = -(-window.value // sp.value)  # ceil
    # max(2, .): one sample has NaN variance, so with min_coverage = 1.0 the variance mask is unchanged.
    n_required = max(2, math.ceil(min_coverage * n_window - 1e-9))
    r = series.rolling(window, min_periods=n_required)
    hit = (r.var() == 0) if method == "variance" else (r.max() == r.min())
    return pd.Series(hit.to_numpy() & series.notna().to_numpy(), index=series.index)


def resolve_quality_state(missing, range_out, roc_out, stuck):
    """Combine rule masks with M11 precedence MISSING > OUTLIER > STUCK > VALID.

    Within OUTLIER the ROC reason overwrites the RANGE reason (M11.4 order of assignment).
    Returns (quality_flag, quality_reason) as object arrays.
    """
    missing = np.asarray(missing, dtype=bool)
    range_out = np.asarray(range_out, dtype=bool)
    roc_out = np.asarray(roc_out, dtype=bool)
    stuck = np.asarray(stuck, dtype=bool)
    conds = [missing, roc_out, range_out, stuck]
    flag = np.select(conds, ["MISSING", "OUTLIER", "OUTLIER", "STUCK"], default="VALID").astype(object)
    reason = np.select(conds, ["MISSING_VALUE", "ROC_OUTLIER", "RANGE_OUTLIER", "STUCK_VARIANCE"], default="NONE").astype(object)
    return flag, reason


def _qc_one_stream(ts: pd.Series, values: pd.Series, limits: dict, sp: pd.Timedelta, thresholds: dict):
    v = values.to_numpy(dtype=float)
    missing = np.isnan(v)
    with np.errstate(invalid="ignore"):
        range_out = (v < limits["min"]) | (v > limits["max"])
    # ROC against the immediately preceding row; NaN on either side -> no ROC test (M11 diff()).
    step = np.abs(np.diff(v, prepend=np.nan))
    dt = ts.diff().to_numpy()
    factor = dt / pd.Timedelta(thresholds["roc_reference_period"]).to_timedelta64()
    with np.errstate(invalid="ignore"):
        roc_out = step > limits["max_roc"] * factor
    stuck = check_stuck_sensor(pd.Series(v, index=pd.DatetimeIndex(ts)), sp, thresholds["stuck_window"],
                               min_coverage=thresholds.get("stuck_min_coverage", 1.0),
                               method=thresholds.get("stuck_method", "variance")).to_numpy()
    return resolve_quality_state(missing, range_out, roc_out, stuck)


def apply_qc(
    df: pd.DataFrame,
    sampling_period,
    thresholds: Optional[dict] = None,
    stream_keys: Sequence[str] = DEFAULT_STREAM_KEYS,
) -> pd.DataFrame:
    """Per-sensor QC on a long-format stream (one row per timestamp x sensor).

    Required columns: stream_keys (must include 'sensor'), 'timestamp' (tz-aware),
    'value' (float, NaN kept), 'provenance' (one tag per call).
    Returns a copy sorted by (stream_keys, timestamp) with 'quality_flag' and
    'quality_reason' added. Values are never imputed.
    """
    if "sensor" not in stream_keys:
        raise ValueError("stream_keys must include 'sensor'")
    sp = _check_period(sampling_period)
    thresholds = thresholds if thresholds is not None else PLACEHOLDER_UNCALIBRATED
    out = validate_stream_frame(df, stream_keys, ["value"])
    unknown = sorted(set(out["sensor"]) - set(thresholds["sensor_limits"]))
    if unknown:
        raise ValueError(f"no QC limits for sensors {unknown}")

    flags = np.empty(len(out), dtype=object)
    reasons = np.empty(len(out), dtype=object)
    for _, idx in out.groupby(list(stream_keys), sort=False).indices.items():
        g = out.iloc[idx]
        limits = thresholds["sensor_limits"][g["sensor"].iloc[0]]
        f, r = _qc_one_stream(g["timestamp"], g["value"], limits, sp, thresholds)
        flags[idx] = f
        reasons[idx] = r
    out["quality_flag"] = flags
    out["quality_reason"] = reasons
    return out
