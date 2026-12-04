"""m14_10b: per-sample labels y_H (m14_8 sample_labels) on a toy season, pooled over the series of a level: S0 (one
series) and S1 (several nodes) share the labels of the run, so counts scale with the series and the rates do not."""
import importlib.util
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
_spec = importlib.util.spec_from_file_location(
    "run_m14_10b_sample_metrics", os.path.join(ROOT, "experiments", "temporal", "m14", "run_m14_10b_sample_metrics.py"))
M10B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M10B)
M8 = M10B.M8


def toy_labels():
    n, mask = 100, np.ones(100, bool)
    fs = np.full(n, 1.5)
    fs[30:36], fs[80:83] = 0.8, 0.9  # two episodes, 44 h apart (not merged)
    cells = [{"fs": fs, "k": [s for s, _ in M8.episode_spans(fs, mask)]}, {"fs": np.full(n, 1.5), "k": []}]
    assert M8.episode_spans(fs, mask) == [[30, 35], [80, 82]]
    return M8.sample_labels(cells, mask)


def test_labels_h12():
    lab = toy_labels()
    pos, neg = lab["npos_12"].to_numpy(), lab["nneg_12"].to_numpy()
    assert pos[18] == 1 and pos[17] == 0 and pos[29] == 1  # start 30 in (k, k + 12]
    assert pos[30:36].sum() == 0 and (neg[30:36] == 1).all()  # inside the episode: dropped for cell 1 only
    assert pos[88:].sum() == neg[88:].sum() == 0  # the last 12 h of the season
    assert pos.sum() == 24 and neg.sum() == 55 + 88  # cell 1: 88 kept - 9 in episodes - 24 positives; cell 2: 88


def test_levels_pool_series():
    lab = toy_labels()
    out = {}
    for lv, nodes in (("S0", [-1]), ("S1", [0, 1, 2])):
        h = pd.DataFrame([(k, hr) for k in nodes for hr in range(100)], columns=["node_k", "hour"]).merge(lab, on="hour")
        a = h["hour"].between(20, 29).to_numpy()
        wp, wn = h["npos_12"].to_numpy(np.int64), h["nneg_12"].to_numpy(np.int64)
        out[lv] = (M10B.prf(a, wp, wn), wp.sum() / (wp + wn).sum())
    (s0, p0), (s1, p1) = out["S0"], out["S1"]
    assert s0["tp"] == 10 and s0["fp"] == 10 and s0["fn"] == 14  # hours 20..29: 10 positives of cell 1, 10 negatives of cell 2
    assert (s1["tp"], s1["fp"], s1["fn"]) == (3 * s0["tp"], 3 * s0["fp"], 3 * s0["fn"])
    assert p0 == p1 and s0["precision"] == s1["precision"] == 0.5 and np.isclose(s0["recall"], 10 / 24)


def test_zero_weight_rows_change_nothing():
    """D10: level_hourly keeps only rows with a sample at H; auc_ap and prf are the same with or without the others."""
    rng = np.random.default_rng(17)
    s = rng.random(400)
    s[rng.random(400) < 0.1] = np.nan
    s[:5] = -3.0  # below every kept score: the NaN fill value differs, the ranking does not
    wp, wn = rng.integers(0, 3, 400), rng.integers(0, 4, 400)
    wp[:5] = wn[:5] = 0
    a, k = s > 0.5, (wp + wn) > 0
    assert M8.auc_ap(s, wp, wn) == M8.auc_ap(s[k], wp[k], wn[k])
    assert M10B.prf(a, wp, wn) == M10B.prf(a[k], wp[k], wn[k])
