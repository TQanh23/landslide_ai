"""m13_1: W1 (relative soil moisture), W3 (24 h tilt change), alarm hold and the 6 h episode rule on synthetic
series (SIMULATED_SENSOR)."""
import numpy as np

from src.temporal.warning.detectors import (BASE_LAG, BASE_MIN, EP_GAP, TILT_LAG, baseline, compensate, episodes,
                                            hold_alarm, layer0, w1_relative, w3_tilt)


def test_layer0():
    assert list(layer0([np.nan, 0, -1, 101, 50])) == [True, True, True, True, False]


def test_hold_alarm_keeps_last_valid_decision():
    s = np.array([np.nan, np.nan, 1.0, 5.0, np.nan, np.nan, 2.0, np.nan])
    assert list(hold_alarm(s, 3.0)) == [False, False, False, True, True, True, False, False]


def test_episodes_split_after_6h_quiet():
    a = np.zeros(300, dtype=bool)
    a[10:20] = True
    a[20 + EP_GAP - 1:60] = True  # back within 6 h: same episode
    a[60 + EP_GAP + 1:150] = True  # quiet > 6 h: new episode
    assert episodes(a) == [(10, 59), (97, 149)]
    assert episodes(np.zeros(5, dtype=bool)) == []


def test_compensate_removes_jumps():
    x = np.array([30.0, 31.0, 45.0, 46.0, np.nan, 47.0])
    xt, n = compensate(x, ~layer0(x))
    assert n == 1 and np.allclose(xt[[0, 1, 2, 3, 5]], [30, 31, 31, 32, 33]) and np.isnan(xt[4])


def test_w1_relative_step():
    n = 3000
    x = np.full(n, 40.0)
    x[2000:] = 49.0  # +9 points: below the jump compensation (10), seen by W1
    s, a = w1_relative(x, 9.0)
    assert np.isnan(s[:BASE_LAG + BASE_MIN - 1]).all() and not a[:2000].any()
    assert s[2000] == 9.0 and a[2000]
    b = baseline(x)
    assert np.isnan(b[BASE_LAG + BASE_MIN - 2]) and b[BASE_LAG + BASE_MIN - 1] == 40.0
    _, a10 = w1_relative(x, 10.0)
    assert not a10.any()
    xj = x.copy()
    xj[2000:] = 52.0  # a 12-point step is a reinstall jump: compensated, no alarm
    assert not w1_relative(xj, 9.0)[1].any()


def test_w3_tilt_24h_change():
    n = 1000
    tilt = np.zeros(n)
    tilt[500:] = 0.45
    s, a = w3_tilt(tilt, 0.4)
    assert np.isnan(s[:TILT_LAG]).all()
    assert a[500] and a[500 + TILT_LAG - 1] and not a[500 + TILT_LAG] and not a[499]
    tilt[600] = np.nan  # a lost bin holds the decision
    s, a = w3_tilt(tilt, 0.4)
    assert np.isnan(s[600]) and a[600]
