"""STUCK: exact zero variance over a fully covered 60-minute window (M11: 6 samples at 10 min; D1)."""
import numpy as np
import pandas as pd

from helpers import make_stream, noise
from src.iot.quality.qc_checks import apply_qc, check_stuck_sensor

SP = pd.Timedelta(minutes=10)


def flags(values, sp=SP, timestamps=None):
    return apply_qc(make_stream(values, sp, timestamps=timestamps), sp)["quality_flag"].tolist()


def test_constant_long_enough_is_stuck():
    v = np.r_[noise(10), np.full(6, 1.0), noise(4, seed=7)]
    f = flags(v)
    # 6 equal samples cover 60 min: only the 6th constant sample has a fully constant window.
    assert f[15] == "STUCK"
    assert f[10:15] == ["VALID"] * 5


def test_constant_too_short_is_not_stuck():
    v = np.r_[noise(10), np.full(5, 1.0), noise(5, seed=7)]
    assert "STUCK" not in flags(v)


def test_stuck_persists_while_constant():
    v = np.r_[noise(3), np.full(12, 2.0)]
    f = flags(v)
    assert f[3:8] == ["VALID"] * 5
    assert f[8:] == ["STUCK"] * 7


def test_nan_inside_constant_run_blocks_stuck_m11_rule():
    """M11 rolling(6, min_periods=6): a NaN in the window means < 6 samples -> no STUCK.
    The NaN itself is MISSING; STUCK returns once 6 non-NaN constant samples follow it."""
    v = np.r_[np.full(4, 1.0), np.nan, np.full(8, 1.0)]
    f = flags(v)
    assert f[4] == "MISSING"
    assert f[:4] == ["VALID"] * 4
    assert f[5:10] == ["VALID"] * 5      # windows still contain the NaN or are incomplete
    assert f[10:] == ["STUCK"] * 3       # 6 non-NaN constants at rows 5..10


def test_matches_m11_rolling_on_regular_10min():
    rng = np.random.default_rng(2026)
    # Piecewise-constant runs of 1..10 samples, plus scattered NaNs.
    lengths = rng.integers(1, 11, size=200)
    v = np.repeat(rng.normal(0, 1, size=200), lengths)[:400]
    v[rng.choice(400, 20, replace=False)] = np.nan
    s = pd.Series(v, index=pd.date_range("2026-01-01", periods=400, freq="10min", tz="UTC"))
    port = check_stuck_sensor(s, SP).to_numpy()
    m11 = ((pd.Series(v).rolling(6, min_periods=6).var() == 0) & pd.Series(v).notna()).to_numpy()
    assert m11.any()
    assert np.array_equal(port, m11)
