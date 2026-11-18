"""PA-3 calibration forms on SYNTHETIC data only (pwp1_3_plan.md, 4.3): 1 S recovers a known saturation shift,
2 C = 0 returns yhat for K, F and S, 3 F with b_F = 0 returns yhat; plus a P1-S joint fit recovering per-series shifts."""
import numpy as np
import pandas as pd

from experiments.pwp.common import features as F
from experiments.pwp.common import models as MD
from experiments.pwp.pwp1_3 import calibration as CB

VG = dict(alpha=0.05, n=2.0, s_star=0.9, a=0.0, tau=12.0)
STEP_H = 1 / 6
LO, HI = -100.0, 0.0


def _S(n, seed=0):
    rng = np.random.default_rng(seed)
    k = np.arange(n)
    return np.clip(0.55 + 0.35 * np.sin(2 * np.pi * k / 1500) + rng.normal(0, 0.03, n), 0.0, 1.0)


def _window(n, days=14):
    w = np.zeros(n, bool)
    w[: int(days * 24 / STEP_H)] = True
    return w


def test_1_S_recovers_known_shift():
    n = 30 * 144
    S = _S(n)
    rng = np.random.default_rng(1)
    for true in (-0.12, 0.0, 0.08, 0.2):
        y = CB.p1s_curve(S, VG, STEP_H, LO, HI, true) + rng.normal(0, 0.5, n)
        _, d, ok = CB.calib_S(S, y, _window(n), VG, STEP_H, LO, HI)
        assert ok and abs(d - true) <= 0.02, (true, d)


def test_2_C0_returns_yhat():
    n = 20 * 144
    S = _S(n, 2)
    S[50:60] = np.nan
    yhat = CB.p1s_curve(S, VG, STEP_H, LO, HI)
    y = yhat + 5.0
    empty = np.zeros(n, bool)
    for u, p in (CB.calib_K(yhat, y, empty), CB.calib_F(yhat, y, empty)):
        assert p == 0.0 and np.array_equal(u, yhat, equal_nan=True)
    u, d, _ = CB.calib_S(S, y, empty, VG, STEP_H, LO, HI)
    assert d == 0.0 and np.array_equal(u, yhat, equal_nan=True)
    # K is the PA-2 offset; S at delta = 0 is the PA-2 P1 curve with the same parameters
    assert np.array_equal(CB.calib_K(yhat, y, _window(n))[0], MD.calibrate(yhat, y, _window(n))[0], equal_nan=True)
    assert np.array_equal(yhat, MD.clip_pred(MD.m61(S, step_h=STEP_H, **VG), LO, HI), equal_nan=True)


def test_3_F_with_zero_offset_returns_yhat():
    yhat = -np.logspace(np.log10(0.1001), np.log10(99.99), 5000)  # values in (-100, -0.1)
    u, b = CB.calib_F(yhat, yhat.copy(), np.ones(len(yhat), bool))
    assert b == 0.0
    assert np.max(np.abs(u - yhat)) <= 1e-9


def test_4_P1S_fit_recovers_per_series_shifts():
    n = 40 * 144
    t = pd.date_range("2023-01-01", periods=n, freq="10min", tz="UTC")
    rng = np.random.default_rng(3)
    train, true = [], {"s0": 0.1, "s1": -0.05, "s2": 0.0}
    for i, (sid, d) in enumerate(true.items()):
        vwc = 0.1 + 0.35 * _S(n, 10 + i)
        s = F.Series(sid, f"st{i}", 50.0, STEP_H, t, vwc, np.zeros(n), np.zeros(n))
        s.target = CB.p1s_curve(F.series_S(s), VG, STEP_H, LO, HI, d) + rng.normal(0, 0.5, n)
        train.append(s)
    m = CB.P1S(fix_a=True, lo=LO, hi=HI).fit(train)
    assert abs(m.params_["alpha"] - VG["alpha"]) <= 0.2 * VG["alpha"] and abs(m.params_["n"] - VG["n"]) <= 0.2 * VG["n"]
    for sid, d in true.items():
        assert abs(m.deltas_[sid] - d) <= 0.03, (sid, m.deltas_[sid])
