"""PA-1: PA-2 model code on SYNTHETIC data only (blind rule: no real VWC-pressure data is touched here).
1 M6.1 parameter recovery, 2 causality of every input, 3 calibration offset uses only its window,
4 leave-one-station-out folds are disjoint, 5 NaN-aware comparison; plus a smoke run of B0-B3 and rain events."""
import numpy as np
import pandas as pd
import pytest

from experiments.pwp.common import features as F
from experiments.pwp.common import metrics as M
from experiments.pwp.common import models as MD
from experiments.pwp.common import splits as SP

TRUE = dict(alpha=0.1, n=1.6, s_star=0.85, a=0.05, tau=10.0)
STEP_H = 1 / 6
LO = -100.0


def synth(sid, station, days=60, seed=0, b=0.0, noise=0.05, params=TRUE, depth=50.0):
    rng = np.random.default_rng(seed)
    n = int(days * 24 / STEP_H)
    t = pd.date_range("2023-01-01", periods=n, freq="10min", tz="UTC")
    rain = np.zeros(n)
    for start in rng.choice(n - 60, size=days // 3, replace=False):  # a storm every ~3 days
        rain[start:start + rng.integers(6, 60)] += rng.gamma(2.0, 0.6)
    vwc = np.empty(n)
    v = 0.25
    for i in range(n):  # leaky bucket: wets with rain, drains towards 0.12
        v = min(0.48, v + 0.004 * rain[i] - 0.0012 * (v - 0.12))
        vwc[i] = v
    s = F.Series(sid, station, depth, STEP_H, t, vwc, rain, np.zeros(n))
    u = MD.clip_pred(MD.m61(F.series_S(s), step_h=STEP_H, **params), LO) + b  # target clipped like E2
    s.target = u + rng.normal(0, noise, n)
    s.cache.clear()
    return s


def test_1_m61_recovers_parameters():
    train = [synth(f"s{i}", f"st{i}", seed=i, b=[0.0, 1.5, -2.0][i]) for i in range(3)]
    p = MD.P1(fix_a=False, lo=LO).fit(train).params_
    for k in ("alpha", "n", "tau"):
        assert abs(p[k] - TRUE[k]) <= 0.2 * TRUE[k], (k, p[k])


def test_1b_fixed_a_fits_vg_only():
    train = [synth(f"s{i}", f"st{i}", seed=i, params=dict(TRUE, a=0.0)) for i in range(2)]
    m = MD.P1(fix_a=True, lo=LO).fit(train)
    assert m.params_["a"] == 0.0 and m.names == ["alpha", "n"]
    assert abs(m.params_["alpha"] - TRUE["alpha"]) <= 0.2 * TRUE["alpha"]


def _perturbed(s, i):
    rng = np.random.default_rng(99)
    vwc, rain = s.vwc.copy(), s.rain.copy()
    vwc[i + 1:] = rng.uniform(0.05, 0.6, len(vwc) - i - 1)
    rain[i + 1:] = rng.uniform(0, 20, len(rain) - i - 1)
    return F.Series(s.sid, s.station, s.depth_cm, s.step_h, s.t, vwc, rain, s.target.copy())


@pytest.mark.parametrize("i", [100, 3000, 7000])  # inside and after the first 14 days
def test_2_features_use_only_past(i):
    s = synth("a", "A", seed=3)
    q = _perturbed(s, i)
    f0, f1 = F.series_features(s).iloc[: i + 1], F.series_features(q).iloc[: i + 1]
    for c in F.FEATURES:
        assert M.nan_equal(f0[c], f1[c]).all(), c
    assert M.nan_equal(F.series_S(s)[: i + 1], F.series_S(q)[: i + 1]).all()
    idx = np.arange(max(0, i - 50), i + 1)
    for a, b in zip(F.sequences(s, idx), F.sequences(q, idx)):
        assert M.nan_equal(np.asarray(a, float), np.asarray(b, float)).all()
    p1 = MD.P1()
    p1.params_ = dict(TRUE)
    assert M.nan_equal(p1.predict(s)[: i + 1], p1.predict(q)[: i + 1]).all()


def test_3_offset_uses_only_calibration_window():
    s = synth("a", "A", seed=4)
    day0 = SP.calib_day0(s.t, s.target, STEP_H)
    cal, ev = SP.calib_masks(s.t, day0, 14)
    pred = np.zeros(len(s))
    _, b0 = MD.calibrate(pred, s.target, cal)
    y2 = s.target.copy()
    y2[~cal] += 1000.0
    _, b1 = MD.calibrate(pred, y2, cal)
    assert b0 == b1 and not (cal & ev).any()
    _, bz = MD.calibrate(pred, s.target, SP.calib_masks(s.t, day0, 0)[0])
    assert bz == 0.0  # C = 0 -> offset 0


def test_4_loso_folds_disjoint():
    folds = SP.loso_folds(["Cayey", "Adjuntas", "Lares", "Ponce"])
    assert len(folds) == 4
    for f in folds:
        assert f["test"] not in f["train"] and f["val"] in f["train"]
    assert SP.loso_folds(["A", "B", "C"])[2]["val"] == "A"  # wraps around


def test_5_nan_aware():
    assert M.nan_equal([np.nan, 1.0, 2.0], [np.nan, 1.0, 2.5]).tolist() == [True, True, False]
    assert M.rmse([1.0, np.nan, 3.0], [1.0, 5.0, np.nan]) == 0.0


def test_models_smoke_same_interface():
    train = [synth(f"s{i}", f"st{i}", days=40, seed=i) for i in range(2)]
    val, test = synth("v", "V", days=40, seed=7), synth("t", "T", days=40, seed=8)
    cal, _ = SP.calib_masks(test.t, SP.calib_day0(test.t, test.target, STEP_H), 14)
    for m in (MD.B0(), MD.B1(), MD.B2(), MD.B3(max_epochs=2, device="cpu"), MD.P1(fix_a=True)):
        m.fit(train, val=[val])
        p, _b = MD.calibrate(m.predict(test), test.target, cal)
        assert len(p) == len(test) and np.isfinite(p[-100:]).all(), m.name


def test_rain_events_rule():
    r = np.zeros(400)
    r[10:13] = 4.0     # 12 mm
    r[40] = 1.0        # 27 bins after the last rain of the first group (< 36 = 6 h at 10 min) -> same event
    r[200:202] = 3.0   # 6 mm -> dropped (< 10 mm)
    ev = SP.rain_events(r, STEP_H)
    assert ev == [(10, 41 + 144)]
