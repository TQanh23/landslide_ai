"""Per-sensor health state, ported from M11.4 (final audited M11 logic, closed at M11.6).

Source: experiments/iot/m11/run_m11_4_correction.py lines 354-382.
Contract: results/m11_6/m11_6_sensor_health_contract.json (VALID / DEGRADED / FAILED).
The M11 consecutive-sample counter is expressed as a duration (m12_1 deviation D3).
Pure function: no file I/O, no paths.
"""
from typing import Optional, Sequence

import numpy as np
import pandas as pd

from src.iot.quality.qc_checks import DEFAULT_STREAM_KEYS, QC_STATES, _check_period, validate_stream_frame
from src.iot.quality.thresholds import PLACEHOLDER_UNCALIBRATED

HEALTH_STATES = ("VALID", "DEGRADED", "FAILED")


def _health_one_stream(ts: np.ndarray, flags: np.ndarray, sp: pd.Timedelta, failed_duration: pd.Timedelta):
    states = np.empty(len(flags), dtype=object)
    run_start = None  # timestamp of the first non-VALID row of the current run
    stuck_in_run = False
    for i, (t, q) in enumerate(zip(ts, flags)):
        if q == "VALID":
            run_start, stuck_in_run = None, False
            states[i] = "VALID"
        elif q in ("MISSING", "OUTLIER"):
            if run_start is None:
                run_start = t
            covered = t - run_start + sp
            states[i] = "FAILED" if stuck_in_run or covered >= failed_duration else "DEGRADED"
        elif q == "STUCK":
            if run_start is None:
                run_start = t
            stuck_in_run = True
            states[i] = "FAILED"
        else:
            raise ValueError(f"unknown quality_flag {q!r}; expected one of {QC_STATES}")
    return states


def evaluate_node_health(
    df_qc: pd.DataFrame,
    sampling_period,
    thresholds: Optional[dict] = None,
    stream_keys: Sequence[str] = DEFAULT_STREAM_KEYS,
) -> pd.DataFrame:
    """Health state per row from QC flags (output of apply_qc).

    VALID resets the run. MISSING/OUTLIER -> DEGRADED until the run covers
    health_failed_duration (M11: 3 consecutive samples at 10 min), then FAILED.
    STUCK -> FAILED, and the rest of that run stays FAILED (M11: counter += 3).
    Each stream (stream_keys) is evaluated independently.
    Returns a copy sorted by (stream_keys, timestamp) with 'health_state' added.
    """
    sp = _check_period(sampling_period)
    thresholds = thresholds if thresholds is not None else PLACEHOLDER_UNCALIBRATED
    failed_duration = pd.Timedelta(thresholds["health_failed_duration"])
    out = validate_stream_frame(df_qc, stream_keys, ["quality_flag"])
    states = np.empty(len(out), dtype=object)
    for _, idx in out.groupby(list(stream_keys), sort=False).indices.items():
        g = out.iloc[idx]
        states[idx] = _health_one_stream(
            list(g["timestamp"]), g["quality_flag"].to_numpy(dtype=object), sp, failed_duration
        )
    out["health_state"] = states
    return out
