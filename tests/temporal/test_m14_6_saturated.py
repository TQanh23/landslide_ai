"""m14_6 amendment A3 section 3: on a series cut at hour s no detector has alarm bins, episodes, on-time or season days
after s, and WSR and the AI get the same bins (synthetic series, no data files)."""
import importlib.util
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
_spec = importlib.util.spec_from_file_location(
    "run_m14_6_confirm", os.path.join(ROOT, "experiments", "temporal", "m14", "run_m14_6_confirm.py"))
M6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M6)
BPH, YEAR, FULL, CUT = 6, 2024, 5136, 3836


def scored(n, k_fs):
    """Every alarm forced on from bin 100 (rain 200 mm, moisture rising each day, p = 1) on a series of n hours."""
    X = np.zeros((n * BPH, 3))
    X[:] = (30 + np.arange(n * BPH) * 1e-3)[:, None]
    r72b = np.repeat(np.full(n, 200.0), BPH)
    s = {"mode": "measured", "k": 0, "seed": 0, "X": X, "p": {"HGB": np.ones(n)}}
    spec = {"A1": ("HGB", 0.5, 0), "A2": ("HGB", 0.5, 24)}
    a = M6.make_alarms(spec)(s, r72b)
    ts, local, mask = M6.M2.season_axis(YEAR, n)
    k = np.array([j for j in k_fs if j < n], dtype=int)
    cells = [{"key": ("S", "B2p_150", 150, 5.0, 30.0, 50), "k": k, "b": BPH * (k + 1) - 1}]
    t = {"name": "run", "site": "TT", "year": YEAR, "split": "CONFIRM", "role": "domain", "soil": "S",
         "column": "B2p_150"}
    sc = M6.Scorer6([M6.WSR, *spec])
    sc.score(t, s, a, cells, ts, local, np.asarray(mask))
    return a, sc, local, np.asarray(mask), X


def test_cut_series_ends_at_s_for_every_detector():
    a, sc, local, mask, X = scored(CUT, [3000, 4500])  # the second danger start lies after the cut
    assert {len(x) for x in a.values()} == {CUT * BPH}  # WSR and the AI: the same bins, none after s
    A, on = sc.A[("run", "measured")], sc.on[("run", "measured")]
    n_days = local[mask].nunique()
    for i, d in enumerate(sc.dets):
        assert all(e <= CUT * BPH - 1 for _, e in M6.M5.episodes(a[d]))  # an alarm on at s ends at s
        assert a[d][-1]  # (the alarm is on at s)
        assert on[i] <= mask.sum() * BPH
        assert A[0, i, M6.F_EP] == 1 and A[0, i, M6.F_DAYS] == n_days
    _, full, _, _, _ = scored(FULL, [3000, 4500])
    F = full.A[("run", "measured")]
    assert (F[0, :, M6.F_EP] == 2).all() and (F[0, :, M6.F_DAYS] > n_days).all()
    # the on-time lost is exactly the on-bins after s
    a_full = scored(FULL, [])[0]
    m_full = np.repeat(np.asarray(M6.M2.season_axis(YEAR, FULL)[2]), BPH)
    for i, d in enumerate(sc.dets):
        assert on[i] == (a_full[d] & m_full)[:CUT * BPH].sum()
        assert np.array_equal(a[d], a_full[d][:CUT * BPH])
