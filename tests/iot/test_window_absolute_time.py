"""Duration-based windows use absolute time, not the last N samples (R3, D1-D4).

QC/health in M11 has no 3-hour window (plan O4, deviation D4); the time windows that exist
are the 60-minute STUCK window, the 30-minute health failure duration and the ROC step.
"""
import numpy as np
import pandas as pd

from helpers import T0, make_stream, qc_frame
from src.iot.health.node_health import evaluate_node_health
from src.iot.quality.qc_checks import apply_qc, check_stuck_sensor

SP = pd.Timedelta(minutes=10)
M = pd.Timedelta(minutes=1)


def test_stuck_window_contains_only_last_60_minutes():
    # 6 equal samples, but a 30-minute gap: they span 80 minutes, so the 60-minute window at the
    # last sample holds only 4 of them -> not STUCK. A last-6-samples rule would say STUCK.
    offs = [0, 10, 20, 50, 60, 70, 80]
    ts = [T0 + o * M for o in offs]
    v = [0.3, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
    s = pd.Series(v, index=pd.DatetimeIndex(ts))
    assert not check_stuck_sensor(s, SP).any()
    last6_rule = (pd.Series(v).rolling(6, min_periods=6).var() == 0)
    assert last6_rule.iloc[-1]


def test_stuck_after_gap_once_window_filled():
    offs = [0, 10, 40, 50, 60, 70, 80, 90]
    ts = [T0 + o * M for o in offs]
    v = [0.3] + [1.0] * 7
    s = pd.Series(v, index=pd.DatetimeIndex(ts))
    stuck = check_stuck_sensor(s, SP).tolist()
    # window (t-60, t] fully covered by 6 samples only at t = 90 (samples 40..90).
    assert stuck == [False] * 7 + [True]


def test_window_boundary_is_right_closed():
    # Samples exactly 60 min before t fall outside (t - 60, t].
    s = pd.Series(np.ones(7), index=pd.date_range(T0, periods=7, freq="10min"))
    out = check_stuck_sensor(s, SP).tolist()
    assert out == [False] * 5 + [True, True]


def test_health_streak_counts_absolute_time_across_gap():
    # Two bad samples 40 minutes apart (rows in between absent): the run covers 50 min >= 30 min
    # -> FAILED at the 2nd sample. A 3-consecutive-samples rule would still say DEGRADED.
    ts = [T0, T0 + 40 * M]
    out = evaluate_node_health(qc_frame(["MISSING", "MISSING"], SP, timestamps=ts), SP)
    assert out["health_state"].tolist() == ["DEGRADED", "FAILED"]


def test_roc_threshold_scales_with_actual_gap():
    # tilt max_roc 10 per 10 min. A step of 15 over 20 minutes is within rate; over 10 minutes it is not.
    ts = [T0, T0 + 20 * M, T0 + 30 * M]
    out = apply_qc(make_stream([0.0, 15.0, 30.0], SP, timestamps=ts), SP)
    assert out["quality_reason"].tolist() == ["NONE", "NONE", "ROC_OUTLIER"]
