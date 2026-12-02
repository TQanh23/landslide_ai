"""m14_8 (plan section 5, G5): causal 6 h rain, per-sample labels y_H on a toy series, monotone theta grid, and a rule as
pseudo-model gives the alarm computed by hand on one node (NaN at the hour end = off, the M6.hold_hours path)."""
import importlib.util
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
_spec = importlib.util.spec_from_file_location(
    "run_m14_8_report_format", os.path.join(ROOT, "experiments", "temporal", "m14", "run_m14_8_report_format.py"))
M8 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M8)


def test_rain6_is_the_causal_sum_of_six_hours():
    h = np.random.default_rng(1).gamma(0.3, 4.0, 300)
    r6 = M8.rain_sum(h, 6)
    hand = np.array([h[max(0, k - 5):k + 1].sum() for k in range(len(h))], np.float32)
    assert np.allclose(r6, hand, rtol=0, atol=1e-4)
    for k in (0, 5, 17, 150, 299):
        h2 = h.copy()
        h2[k + 1:] = np.nan
        assert M8.rain_sum(h2, 6)[k] == r6[k]


def test_labels_on_toy_series():
    # m14_3 self_check series: starts 1 and 45; the crossing at 14 is merged into the first episode -> spans [1, 14], [45, 45]
    fs = np.array([2, 0.5, 0.5, 2] + [2] * 10 + [0.5] + [2] * 30 + [0.5, 2], dtype=float)
    mask = np.ones(len(fs), bool)
    k, _ = M8.M3.danger_starts(fs, mask)
    assert M8.episode_spans(fs, mask) == [[1, 14], [45, 45]]
    lab = M8.sample_labels([{"fs": fs, "k": k}], mask, horizons=(6,))
    pos, neg = lab["npos_6"].to_numpy(), lab["nneg_6"].to_numpy()
    assert np.flatnonzero(pos).tolist() == [0, 39, 40]  # start in (k, k + 6]; k <= 46 - 6 (end of the season)
    assert np.flatnonzero(neg).tolist() == list(range(15, 39))  # 1..14 in the episode, 41.. in the last 6 h
    two = M8.sample_labels([{"fs": fs, "k": k}] * 2, mask, horizons=(6,))
    assert (two["npos_6"] == 2 * pos).all() and (two["nneg_6"] == 2 * neg).all()


def test_episode_spans_start_like_danger_starts():
    rng = np.random.default_rng(3)
    for _ in range(20):
        fs = 1.0 + np.cumsum(rng.normal(0, 0.08, 2000))
        mask = np.ones(len(fs), bool)
        mask[:100] = False
        assert [s for s, _ in M8.episode_spans(fs, mask)] == M8.M3.danger_starts(fs, mask)[0].tolist()


def test_theta_grid_monotone():
    q = M8.Q_GRID
    assert len(q) == 60 and np.isclose(q[0], 0.5) and np.isclose(q[-1], 1 - 1e-5) and (np.diff(q) > 0).all()
    v = np.r_[np.zeros(5000), np.random.default_rng(2).gamma(0.5, 3.0, 5000), np.nan]
    th = np.nanquantile(v, q)
    assert (np.diff(th) >= 0).all()


def test_rule_pseudo_model_alarm_by_hand():
    n, rng = 200, np.random.default_rng(4)
    F = pd.DataFrame({"rain_24h": rng.gamma(0.5, 10, n).astype(np.float32),
                      "x_60": np.where(rng.random(n) < 0.2, np.nan, rng.normal(40, 2, n)).astype(np.float32)})
    s = {"mode": "measured", "X": 40 + rng.normal(0, 0.1, (n * M8.BPH, 3))}
    s["p"] = M8.predict8(None, F, ["RAIN24", "M60"])
    th = {"RAIN24": 6.0, "M60": 40.5}
    a = M8.M6.make_alarms({r: (r, v, 0) for r, v in th.items()})(s, np.zeros(n * M8.BPH))
    for r, col in (("RAIN24", "rain_24h"), ("M60", "x_60")):
        v, hand = F[col].to_numpy(np.float64), np.zeros(n * M8.BPH, bool)
        for k in range(n):
            dec = bool(v[k] >= th[r])  # M6.hold_hours compares first: NaN at the hour end is off, as for the AI
            hand[M8.BPH * k + M8.BPH - 1:M8.BPH * (k + 1) + M8.BPH - 1] = dec
        assert np.array_equal(a[r], hand), r
