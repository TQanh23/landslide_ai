"""Warning detectors W1 and W3 and the alarm episode rule (m13_1).

Ported from experiments/iot/m12/run_m12_8_relative_warning.py (compensate, baseline, W1 of rel_scores, episodes),
run_m12_7_forecast_warning.py (alarm, episode_starts, W3 of scores) and run_m12_3_racd.py (layer0, rule R0).
W1(t) = x~60(t) - b(t) >= rho: x~ is the 60 cm reading with R0 cells removed and jumps >= 10 points compensated,
b(t) the median of valid x~ in (t - 7 d, t - 24 h] (>= 144 valid bins). W3(t) = |tilt(t) - tilt(t - 24 h)| >= tau.
An alarm holds the last valid decision (off before the first valid bin); an episode ends after 6 h without alarm.
Thresholds rho and tau come from config/simulator_v1.yaml (m12_14 VAL, branch C); they are not chosen here.
Experimental prototype: an alarm is a detector output on a simulated or replayed node, not a warning to anyone.
Pure functions: no file I/O.
"""
import numpy as np
import pandas as pd

J = 10.0  # jump compensation (m12_8 plan section 3)
BASE_LAG, BASE_LEN, BASE_MIN = 144, 864, 144  # baseline window (t - 7 d, t - 24 h], >= 144 valid bins (m12_8 D5)
TILT_LAG = 144  # 24 h
EP_GAP = 36  # an episode ends after 6 h without alarm


def layer0(x):
    """Rule R0 (m12_3): missing, zero, negative or above 100."""
    x = np.asarray(x, dtype=float)
    with np.errstate(invalid="ignore"):
        return np.isnan(x) | (x == 0) | (x < 0) | (x > 100)


def compensate(x, ok):
    """A step |d| >= J between consecutive valid bins is subtracted from every later bin (m12_8 D4)."""
    xt = np.full(len(x), np.nan)
    v = np.flatnonzero(ok)
    if not len(v):
        return xt, 0
    d = np.r_[0.0, np.diff(x[v])]
    jump = np.abs(d) >= J
    xt[v] = x[v] - np.cumsum(np.where(jump, d, 0.0))
    return xt, int(jump.sum())


def baseline(xt):
    """b(t) = median of valid x~ in bins (t - 1008, t - 144]; NaN with fewer than 144 valid bins (m12_8 D5)."""
    return pd.Series(xt).rolling(BASE_LEN, min_periods=BASE_MIN).median().shift(BASE_LAG).to_numpy()


def hold_alarm(s, thr):
    """Hold the last valid decision; off before the first valid bin (m12_7 D9)."""
    n = len(s)
    valid = ~np.isnan(s)
    last = np.maximum.accumulate(np.where(valid, np.arange(n), -1))
    dec = np.zeros(n, dtype=bool)
    dec[valid] = s[valid] >= thr
    return np.where(last >= 0, dec[np.maximum(last, 0)], False)


def w1_relative(x60, rho):
    """W1 on the measured 60 cm soil moisture. Returns (score x~ - b, alarm)."""
    x60 = np.asarray(x60, dtype=float)
    xt, _ = compensate(x60, ~layer0(x60))
    s = xt - baseline(xt)
    return s, hold_alarm(s, rho)


def w3_tilt(tilt, tau):
    """W3 on the measured tilt (deg). Returns (score |tilt(t) - tilt(t - 24 h)|, alarm)."""
    tilt = np.asarray(tilt, dtype=float)
    d = np.full(len(tilt), np.nan)
    d[TILT_LAG:] = np.abs(tilt[TILT_LAG:] - tilt[:-TILT_LAG])
    return d, hold_alarm(d, tau)


def episode_starts(a):
    c = np.r_[0, np.cumsum(a)]
    t = np.arange(len(a))
    return np.flatnonzero(a & ((c[t] - c[np.maximum(0, t - EP_GAP)]) == 0))


def episodes(alarm):
    """Alarm episodes [start, last on bin]; a new episode starts after 6 h without alarm (m12_7 D10, m12_8 D8)."""
    a = np.asarray(alarm, dtype=bool)
    st = episode_starts(a)
    on = np.flatnonzero(a)
    ends = [int(on[np.searchsorted(on, s) - 1]) for s in st[1:]] + ([int(on[-1])] if len(on) else [])
    return list(zip(st.tolist(), ends))
