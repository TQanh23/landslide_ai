"""pwp4_L: features, windows, network shape and the box scenarios (experiments/pwp/pwp4_L/run_pwp4_L.py)."""
import numpy as np
import pytest

pytest.importorskip("torch")
from experiments.pwp.pwp4_L import run_pwp4_L as P  # noqa: E402


def test_S_is_zero_until_theta_rose_three_points():
    th = np.array([10.0, 10.0, 11.0, 12.9, 13.0, 14.0, 12.0])
    s = P.series("x", th, np.zeros(7), np.ones(7))
    assert (s["S"][:4] == 0).all()
    assert s["S"][4] == s["S"][5] == 1.0  # exactly 3 points counts
    assert s["S"][6] == pytest.approx(2 / 4)


def test_T2_window_stops_on_each_condition():
    flat = np.full(120, 20.0)
    assert P.window("T2", flat).sum() == 91  # t = 0..90
    drop = flat.copy()
    drop[30:] = 14.9
    assert P.window("T2", drop).sum() == 30
    drop[30:] = 15.0  # exactly 5 points below is kept
    assert P.window("T2", drop).sum() == 91
    low = np.full(120, 8.0)
    low[10:] = 4.9
    assert P.window("T2", low).sum() == 10
    back = flat.copy()
    back[30] = 10.0  # recovers later: the window still ends at the first breach
    assert P.window("T2", back).sum() == 30
    assert P.window("T1", np.full(400, 20.0)).sum() == 281


def test_network_output_length_and_no_nan_on_a_box_scenario():
    s = P.box_series("x", 37.5, 45.3)
    p = P.predict([P.new_net(17), P.new_net(29)], s)
    assert p.shape == s["y"].shape and np.isfinite(p).all()
    w = P.windows(s)
    assert w.shape == (len(s["y"]), P.LOOKBACK, 2) and (w[0, :-1] == 0).all()
    assert np.allclose(w[70, :, 0], s["d"][11:71] / 10.0)  # causal: the 60 minutes ending at t


def test_original_scenarios_equal_run_all():
    full = P.BOX.run_all()["full"]
    assert len(full) == 6
    for sid, (r, d) in P.BOX.scenarios().items():
        _, th, u = P.box_m123(r, d)
        assert np.array_equal(th, full[sid].theta.to_numpy()) and np.array_equal(u, full[sid].u.to_numpy())


def test_conclude():
    r = {"L-F": 0.4, "B0": 0.5, "B1": 0.5, "M6@1min": 0.5, "NoSim-L": 0.45}
    assert P.conclude({"A": r, "B": r})[0] == "L_PASS"
    assert P.conclude({"A": r, "B": {**r, "B0": 0.3}})[0] == "L_PARTIAL"
    assert P.conclude({"A": {**r, "B0": 0.3}, "B": {**r, "B0": 0.3}})[0] == "L_FAIL"
    assert P.conclude({"A": r, "B": {**r, "NoSim-L": 0.1}})[0] == "L_FAIL"  # beats the rivals twice, NoSim-L once
