"""m14_11: node-season false-alarm burden, lead distribution, stratified run bootstrap and the pre-registered labels on toy
data; and the lead statistics of WSR at level M from the m14_7 episode mirror equal the m14_10 main table (G1 on the
mirror)."""
import importlib.util
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
_spec = importlib.util.spec_from_file_location(
    "run_m14_11_operational", os.path.join(ROOT, "experiments", "temporal", "m14", "run_m14_11_operational.py"))
M11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M11)


def test_burden_heavy_and_quantiles():
    c = pd.DataFrame({"n_false": [0, 0, 1, 7, 8, 2], "n_days": [214, 214, 214, 214, 214, 0], "n_ep": [0, 1, 0, 0, 2, 0]})
    u = M11.unit_rates(c)
    # 7 / 214 * 30 = 0.98 (not heavy), 8 / 214 * 30 = 1.12 (heavy); no days -> NaN, not heavy
    assert u["heavy"].tolist() == [False, False, False, False, True, False]
    assert np.isnan(u["rate30"].iloc[5])
    s = M11.burden_stats(u.iloc[:5])
    assert s["n_units"] == 5 and s["n_false_median"] == 1 and s["n_false_max"] == 8
    assert s["share_zero"] == 0.4 and s["share_ge1"] == 0.6 and s["share_heavy"] == 0.2
    assert abs(s["fa_pooled_30d"] - 16 / (5 * 214) * 30) < 1e-12


def test_lead_stats():
    ep = pd.DataFrame({"detected": [True, True, True, True, False], "lead_h": [1.0, 2.0, 6.0, 30.0, np.nan]})
    s = M11.lead_stats(ep)
    assert s["n_episode_nodes"] == 5 and s["n_detected"] == 4 and s["D"] == 0.8
    assert s["lead_median_h"] == 4.0
    assert s["share_det_ge2h"] == 0.75 and s["share_det_ge6h"] == 0.5 and s["share_det_ge24h"] == 0.25
    assert s["E_2"] == 0.6 and s["E_12"] == 0.2


def test_boot_weights_stratified_and_fixed():
    strata = np.array(["a", "a", "a", "b", "b"])
    W = M11.boot_weights(strata, n_boot=50, seed=17)
    assert (W[:, :3].sum(1) == 3).all() and (W[:, 3:].sum(1) == 2).all()
    assert np.array_equal(W, M11.boot_weights(strata, n_boot=50, seed=17))


def test_share_delta_and_labels():
    W = M11.boot_weights(np.array(["a"] * 4), n_boot=200, seed=17)
    s = M11.share_delta(W, [1, 1, 1, 1], [1, 1, 1, 1], [10, 10, 10, 10])
    assert s["point"] == 0 and s["ci_low"] == 0 and s["ci_high"] == 0 and s["share_a"] == 0.1
    assert M11.burden_label(-0.02, 0.05) == "BURDEN_NOT_WORSE"
    assert M11.burden_label(0.01, 0.08) == "BURDEN_WORSE"
    assert M11.burden_label(-0.01, 0.08) == "BURDEN_UNCLEAR"
    ok = {m: {"row_p99_s": 0.05, "season_median_s": 2.0} for m in M11.LAT_MODELS}
    assert M11.latency_label(ok) == ("LATENCY_FEASIBLE", [])
    slow = {**ok, "R7": {"row_p99_s": 1.5, "season_median_s": 2.0}}
    assert M11.latency_label(slow) == ("LATENCY_NOT_FEASIBLE", ["R7"])
    assert M11.overall_label("BURDEN_NOT_WORSE", "LATENCY_FEASIBLE") == "SHADOW_CANDIDATE_INSILICO"
    assert M11.overall_label("BURDEN_UNCLEAR", "LATENCY_FEASIBLE") == "NOT_SHADOW_CANDIDATE"


def test_mirror_lead_wsr_equals_main_table():
    ep = pd.read_csv(os.path.join(ROOT, "artifacts", "results", "m14_7", "m14_7_episodes.csv"))
    ep = ep[(ep["mode"] == "measured") & (ep["detector"] == M11.WSR)]
    s = M11.lead_stats(ep)
    main = pd.read_csv(os.path.join(ROOT, "artifacts", "results", "m14_10", "m14_10_main_table.csv"))
    r = main[(main["sensor_level"] == "M") & (main["detector"] == M11.WSR)].iloc[0]
    assert s["n_episode_nodes"] == r["n_episode_nodes"] and s["n_detected"] == r["n_detected"]
    for k in ("D", "E_6", "E_12", "E_24", "lead_median_h", "lead_p10_h", "lead_p90_h"):
        assert abs(s[k] - r[k]) <= 1e-9, k
