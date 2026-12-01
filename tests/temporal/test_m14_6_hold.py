"""m14_6: alarm hold of branch A2, early-detection metrics, selection and verdict rules (no data files)."""
import importlib.util
import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
_spec = importlib.util.spec_from_file_location(
    "run_m14_6_confirm", os.path.join(ROOT, "experiments", "temporal", "m14", "run_m14_6_confirm.py"))
M6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M6)
BPH = 6


def test_h0_is_the_a1_alarm():
    p = np.random.default_rng(0).random(500)
    for tau in (0.2, 0.9, 1.0, float(p[7])):
        assert np.array_equal(M6.hold_hours(p, tau, 0, 3000), M6.M5.ai_alarm(p, tau, 3000))


@pytest.mark.parametrize("h", [6, 12, 24])
def test_hold_lasts_h_hours_after_the_last_exceedance(h):
    p = np.zeros(100)
    p[[10, 12]] = 0.5
    a = M6.hold_hours(p, 0.5, h, 600)
    first, last = BPH * 10 + 5, BPH * 12 + 5  # decision bins of the hours with p >= tau
    want = np.zeros(600, bool)
    want[first:last + BPH * h] = True  # off again exactly h hours after the last exceedance
    assert np.array_equal(a, want)


def test_hold_matches_the_plan_formula():
    p = (np.random.default_rng(1).random(60) < 0.08) * 1.0
    for h in (6, 12):
        dec = BPH * np.flatnonzero(p >= 0.5) + 5
        want = np.array([((dec > b - BPH * h) & (dec <= b)).any() for b in range(360)])
        assert np.array_equal(M6.hold_hours(p, 0.5, h, 360), want)


def test_hist_median_equals_numpy():
    rng = np.random.default_rng(2)
    for n in (1, 2, 7, 10):
        x = rng.integers(0, 433, n)
        assert M6.hist_median(np.bincount(x, minlength=433).astype(float)) == pytest.approx(np.median(x) / 6)
    assert np.isnan(M6.hist_median(np.zeros(433)))


def test_metrics_pooled_and_medians():
    S = np.zeros((3, 1, 8))
    S[:, 0, M6.F_EP], S[:, 0, M6.F_E12], S[:, 0, M6.F_DET] = [10, 2, 0], [5, 0, 0], [6, 2, 0]
    S[:, 0, M6.F_DAYS], S[:, 0, M6.F_FALSE], S[:, 0, M6.F_ON] = 60, [2, 4, 100], [72, 144, 999]
    m = M6.metrics(S)  # the third cell has no episode: out of every metric
    assert m["E_12"][0] == pytest.approx(5 / 12) and m["D"][0] == pytest.approx(8 / 12)
    assert m["FA"][0] == pytest.approx(1.5) and m["H"][0] == pytest.approx(9.0)


def test_pick_and_a3_ties():
    r = pd.DataFrame({"tau_i": [5, 9, 9, 3], "tau": [0.1, 0.3, 0.3, 0.05], "h": [0, 12, 6, 0],
                      "E_12": [0.4, 0.4, 0.4, 0.39], "D": 0.5, "FA": 0.3, "H": 5.0})
    assert (M6.pick(r)["tau_i"], M6.pick(r)["h"]) == (9, 6)
    assert M6.pick(r[:0]) is None
    assert M6.choose_a3({"RF": {"E_12": 0.400}, "XGB": {"E_12": 0.404}, "LGBM": None}) == "RF"
    assert M6.choose_a3({"RF": {"E_12": 0.399}, "XGB": {"E_12": 0.405}, "LGBM": {"E_12": 0.401}}) == "XGB"
    assert M6.choose_a3({"RF": {"E_12": 0.400}, "XGB": {"E_12": 0.405}, "LGBM": None}) == "XGB"
    assert M6.choose_a3({"RF": None, "XGB": None}) is None


def test_verdict_rules():
    better = (0.06, [0.01, 0.1], [0.02, 0.1], [-0.04, 0.1], 0.2, 2.0)
    assert M6.branch_verdict(*better)[0] == "EARLY_BETTER"
    for i, bad in ((0, 0.04), (1, [-0.01, 0.1]), (2, [0.0, 0.1]), (3, [-0.05, 0.1]), (4, 0.21), (5, 2.1)):
        x = list(better)
        x[i] = bad
        assert M6.branch_verdict(*x)[0] == "EARLY_NOT_BETTER"
    assert M6.branch_verdict(-0.1, [-0.2, -0.01], [-0.2, -0.01], [-0.2, -0.1], 0, 0)[0] == "EARLY_WORSE"
    assert M6.overall_verdict({"A1": "EARLY_WORSE", "A2": "NO_CANDIDATE"}) == "AI_EARLIER_WORSE"
    assert M6.overall_verdict({"A1": "EARLY_WORSE", "A2": "EARLY_NOT_BETTER"}) == "AI_EARLIER_NOT_CONFIRMED"
    assert M6.overall_verdict({"A1": "EARLY_WORSE", "A3": "EARLY_BETTER"}) == "AI_EARLIER_CONFIRMED"


def test_g2_a3_accepts_only_the_listed_saturated_runs():
    a, b = M6.A3_SATURATED[:2]
    st, n, sat = {"x": "OK", a: "SATURATED", b: "OK"}, {"x": 5136, a: 3836, b: 5136}, {a: 3836}
    assert M6.g2_a3_ok(st, n, sat)
    assert not M6.g2_a3_ok({**st, "x": "SATURATED"}, {**n, "x": 10}, {**sat, "x": 10})  # not in amendment A3
    assert not M6.g2_a3_ok({**st, a: "ERROR_MSG"}, n, sat)
    assert not M6.g2_a3_ok(st, {**n, a: 5136}, sat)  # not cut at the saturation hour
    assert not M6.g2_a3_ok(st, {**n, "x": 5000}, sat)
