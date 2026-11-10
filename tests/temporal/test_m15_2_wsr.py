"""m15_2: WS window edges (m14_3 self_check), rain_sum on a hand-computed case and WSR on synthetic series
(SIMULATED_SENSOR, synthetic rain). WSR is on only when 60 cm is near its 30-day max and 72 h rain >= r."""
import numpy as np

from src.temporal.warning.detectors import RAIN_BINS, WS_SPAN, hold_alarm, rain_sum, ws_score, wsr


def test_ws_score_window_edges():
    x = np.r_[np.full(WS_SPAN, 40.0), 45.0, np.full(200, 42.0)]  # steps < 10 points: no jump compensation
    _, mt, s = ws_score(x)
    assert mt[WS_SPAN + 143] == 40.0 and mt[WS_SPAN + 144] == 45.0  # 45 enters M exactly 24 h later
    assert s[WS_SPAN] == 5.0 and s[WS_SPAN + 144] == -3.0
    m300 = ws_score(np.full(300, 40.0))[1]
    assert np.isnan(m300[286]) and m300[287] == 40.0  # 143 valid bins -> NaN; 144 -> defined


def test_rain_sum_hand_case():
    r = np.zeros(500)
    r[0], r[10], r[440] = 5.0, 2.0, 1.0
    s = rain_sum(r)
    assert np.isnan(s[:RAIN_BINS - 1]).all()
    assert s[431] == 7.0 and s[432] == 2.0  # bin 0 leaves the window (t - 72 h, t] at bin 432
    assert s[442] == 1.0 and s[499] == 1.0
    r[450] = np.nan
    s = rain_sum(r)
    assert np.isnan(s[450:]).all() and s[449] == 1.0  # one missing bin -> NaN for the next 72 h
    assert rain_sum([1.0, 2.0, 3.0, 4.0], window_bins=2).tolist()[1:] == [3.0, 5.0, 7.0]


def _series(n=WS_SPAN + 600, wet=True, rain=100.0):
    x = np.full(n, 40.0)
    x[WS_SPAN + 300:] = 39.5 if wet else 32.0  # within / 8 below kappa = 1 of M = 40 (drop < 10: not compensated)
    r = np.zeros(n)
    r[WS_SPAN + 100] = rain
    return x, r


def test_wsr_needs_both_conditions():
    t = WS_SPAN + 350
    for wet, rain, on in ((True, 10.0, False), (False, 100.0, False), (True, 100.0, True)):
        x, r = _series(wet=wet, rain=rain)
        s, a = wsr(x, r, 1, 80)
        assert bool(a[t]) is on, (wet, rain)
        assert s[t] == min(ws_score(x)[2][t] + 1, rain_sum(r)[t] - 80)
    x, r = _series()
    s, a = wsr(x, r, 1, 80)
    assert np.array_equal(a, hold_alarm(s, 0.0))
    assert not a[WS_SPAN + 100 + RAIN_BINS]  # rain leaves the 72 h window -> off
