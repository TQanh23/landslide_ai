"""Same simulated signal at 1 min and 10 min: duration-based decisions happen at the same absolute
time, within one 10-minute period (R3)."""
import numpy as np
import pandas as pd

from helpers import SEED, T0
from src.iot.health.node_health import evaluate_node_health
from src.iot.quality.qc_checks import apply_qc

TOL = pd.Timedelta(minutes=10)
STUCK_START = T0 + pd.Timedelta(hours=4)
STUCK_END = T0 + pd.Timedelta(hours=7)        # exclusive
GAP_START = T0 + pd.Timedelta(hours=10)
GAP_END = T0 + pd.Timedelta(hours=11)         # exclusive


def signal(sp):
    """Noisy tilt, constant 0.5 over [4h, 7h), dropout (NaN) over [10h, 11h), 14 h total."""
    ts = pd.date_range(T0, T0 + pd.Timedelta(hours=14), freq=sp, inclusive="left")
    rng = np.random.default_rng(SEED)
    # Noise drawn on the 1-minute grid then subsampled, so both rates see the same signal.
    fine = pd.date_range(T0, T0 + pd.Timedelta(hours=14), freq="1min", inclusive="left")
    base = pd.Series(rng.normal(0.0, 0.05, len(fine)), index=fine).reindex(ts).to_numpy().copy()
    base[(ts >= STUCK_START) & (ts < STUCK_END)] = 0.5
    base[(ts >= GAP_START) & (ts < GAP_END)] = np.nan
    return pd.DataFrame({"node_id": "SIM_NODE", "sensor": "tilt", "timestamp": ts, "value": base,
                         "provenance": "SIMULATED_SENSOR"})


def run(sp):
    qc = apply_qc(signal(sp), sp)
    return evaluate_node_health(qc, sp)


def first_time(df, mask):
    return df.loc[mask, "timestamp"].min()


def last_time(df, mask):
    return df.loc[mask, "timestamp"].max()


def test_stuck_onset_and_end_same_absolute_time():
    a, b = run(pd.Timedelta(minutes=1)), run(pd.Timedelta(minutes=10))
    sa, sb = a["quality_flag"] == "STUCK", b["quality_flag"] == "STUCK"
    assert sa.any() and sb.any()
    assert abs(first_time(a, sa) - first_time(b, sb)) <= TOL
    assert abs(last_time(a, sa) - last_time(b, sb)) <= TOL
    # onset is about 60 minutes after the signal freezes, at both rates
    for df, m in [(a, sa), (b, sb)]:
        assert STUCK_START + pd.Timedelta(minutes=40) <= first_time(df, m) <= STUCK_START + pd.Timedelta(minutes=60)


def test_health_failed_onset_same_absolute_time():
    a, b = run(pd.Timedelta(minutes=1)), run(pd.Timedelta(minutes=10))
    win_a = a["timestamp"] >= GAP_START
    win_b = b["timestamp"] >= GAP_START
    fa = first_time(a, win_a & (a["health_state"] == "FAILED"))
    fb = first_time(b, win_b & (b["health_state"] == "FAILED"))
    assert abs(fa - fb) <= TOL
    # recovery at the first VALID sample after the dropout
    ra = first_time(a, (a["timestamp"] >= GAP_END) & (a["health_state"] == "VALID"))
    rb = first_time(b, (b["timestamp"] >= GAP_END) & (b["health_state"] == "VALID"))
    assert abs(ra - rb) <= TOL


def test_noise_not_flagged_at_either_rate():
    for sp in (pd.Timedelta(minutes=1), pd.Timedelta(minutes=10)):
        qc = run(sp)
        outside = (qc["timestamp"] < STUCK_START) | ((qc["timestamp"] >= STUCK_END) & (qc["timestamp"] < GAP_START))
        assert (qc.loc[outside, "quality_flag"] == "VALID").all()
