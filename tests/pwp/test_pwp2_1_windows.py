"""pwp2_1 window rules and calibration forms on synthetic data (no real data read)."""
import numpy as np
import pandas as pd
import pytest

from experiments.pwp.common import splits as SP
from experiments.pwp.pwp2_1 import windows as W

STEP_H = 1 / 6
D0 = pd.Timestamp("2022-01-01 03:20", tz="UTC")


def grid(days=120, step_h=STEP_H, start=D0):
    return pd.date_range(start, periods=int(days * 24 / step_h), freq=pd.Timedelta(hours=step_h))


def test_day0_first_bin_with_target_and_vwc():
    t = grid(2)
    y, v = np.full(len(t), np.nan), np.full(len(t), np.nan)
    y[5:], v[9:] = -10.0, 0.3
    assert W.day0_of(t, y, v) == t[9]


def test_w_range_stops_first_day_and_ignores_later_data():
    t = grid()
    v = np.full(len(t), 0.30)
    k = 6 * 24  # bins per day
    v[10 * k + 50:] = 0.40  # range >= 0.05 is reached inside day 10 -> window ends at day0 + 11 d
    w = W.w_range(t, v, D0, 0.05)
    assert w.days == 11 and not w.flags["cap"] and w.intervals == [(D0, D0 + 11 * W.DAY)]
    v2 = v.copy()
    v2[11 * k:] = np.random.default_rng(0).uniform(0, 1, len(v) - 11 * k)  # change VWC after the stop
    assert W.w_range(t, v2, D0, 0.05).days == 11
    assert W.w_range(t, np.full(len(t), 0.3), D0, 0.03).flags["cap"]
    assert W.w_range(t, np.full(len(t), 0.3), D0, 0.03).days == 90


def test_rain_event_spans_match_pwp1_events():
    rng = np.random.default_rng(1)
    r = np.where(rng.uniform(size=20000) < 0.02, rng.uniform(0, 8, 20000), 0.0)
    a = [x for x, _ in W.rain_event_spans(r, STEP_H)]
    assert a == [x for x, _ in SP.rain_events(r, STEP_H)] and len(a) > 5


def test_w_event_counts_events_and_48h_dry():
    t = grid()
    r = np.zeros(len(t))
    k = 6 * 24
    r[2 * k:2 * k + 6] = 2.0                 # event 1: 12 mm, day 2; dry 48 h after -> counted
    r[10 * k:10 * k + 6] = 2.0               # event 2: 12 mm, day 10; 1.5 mm 24 h later -> not counted
    r[11 * k + 6] = 1.5
    r[20 * k:20 * k + 3] = 2.0               # 6 mm, not an event
    r[30 * k:30 * k + 6] = 3.0               # event 3: counted
    w1 = W.w_event(t, r, D0, 1, STEP_H)
    # last rainy bin starts at day0 + 2 d + 50 min; dry period ends at + 10 min + 48 h -> inside day 4 -> 5 days
    assert w1.days == 5 and not w1.flags["cap"]
    w2 = W.w_event(t, r, D0, 2, STEP_H)
    assert w2.days == 33 and w2.flags["n_events"] == 2
    w3 = W.w_event(t, r, D0, 3, STEP_H)
    assert w3.flags["cap"] and w3.days == 90
    assert W.w_event(t, r, D0 + 3 * W.DAY, 1, STEP_H).days == 30  # events before day 0 are not counted


def test_w_split_revisit_and_no_revisit():
    t = grid()
    k = 6 * 24
    v = np.full(len(t), 0.30)
    v[20 * k:] = 0.36  # 24 h mean before day0 + 21 d is 0.36 -> revisit at t = day0 + 21 d
    w = W.w_split(t, v, D0, 0.05)
    assert not w.flags["no_revisit"] and w.days == 14
    assert w.intervals[1] == (D0 + 21 * W.DAY, D0 + 28 * W.DAY)
    assert w.mask(t).sum() == 14 * k
    v2 = np.full(len(t), 0.30)
    v2[83 * k:] = 0.5  # only after day 83 -> no revisit
    w2 = W.w_split(t, v2, D0, 0.03)
    assert w2.flags["no_revisit"] and w2.days == 7 and len(w2.intervals) == 1


def test_shrink_limits():
    rng = np.random.default_rng(2)
    raw, y = rng.normal(0, 5, 500), rng.normal(-20, 5, 500)
    win = np.arange(500) < 100
    _, b_cs = W.calib_K(raw, y, win)
    _, b, w = W.calib_shrink(raw, y, win, 0.04, 1e-12, b_tn=7.0)
    assert b == pytest.approx(b_cs) and w == pytest.approx(1.0)
    _, b, w = W.calib_shrink(raw, y, win, 0.0, 3.0, b_tn=7.0)
    assert b == 7.0 and w == 0.0
    _, b, w = W.calib_shrink(raw, y, win, 0.03, 3.0, b_tn=7.0)  # n = 3, w = 0.5
    assert w == pytest.approx(0.5) and b == pytest.approx(0.5 * b_cs + 3.5)


def test_k2_fit_and_fallback():
    rng = np.random.default_rng(3)
    raw = rng.normal(0, 10, 400)
    y = 1.5 * raw - 30 + rng.normal(0, 0.1, 400)
    win = np.ones(400, bool)
    u, (g, b), fb = W.calib_K2(raw, y, win, rng=0.06)
    assert not fb and g == pytest.approx(1.5, abs=0.01) and b == pytest.approx(-30, abs=0.05)
    _, (g, _), fb = W.calib_K2(raw, y, win, rng=0.04)  # range < 0.05 -> K
    assert fb and g == 1.0
    _, _, fb = W.calib_K2(raw, 6.0 * raw, win, rng=0.2)  # g = 6 outside [0.25, 4] -> K
    assert fb
    uk, _ = W.calib_K(raw, y, win)
    assert np.allclose(W.calib_K2(raw, y, win, rng=0.01)[0], uk)


def test_tensiometer_days_are_calendar_length():
    t = grid()
    v = np.full(len(t), 0.3)
    v[: 6 * 24 * 5] = np.nan  # first 5 days missing: still counted
    assert W.w_fix(D0, 14).days == 14
    w = W.w_range(t, np.where(np.arange(len(t)) >= 6 * 24 * 20, 0.5, v), D0, 0.05)
    assert w.days == 21  # 16 valid days in the window, 5 missing days still counted
    assert W.w_split(t, v, D0, 0.05).days == 7
