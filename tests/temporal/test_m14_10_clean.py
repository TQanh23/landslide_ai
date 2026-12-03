"""m14_10 (plan G5): draw_parts gives the draws of sensor.draw (G2 i) and S1 follows its formula without NaN (G2 ii) on a
short series; the WSR grid alarms are the m14_4 ones; the checkpoint goes on after a cut as in m14_7 plan 6a."""
import importlib.util
import json
import os
import sys

import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
_spec = importlib.util.spec_from_file_location(
    "run_m14_10_clean_sensor", os.path.join(ROOT, "experiments", "temporal", "m14", "run_m14_10_clean_sensor.py"))
M10 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M10)
M3, M4, M5 = M10.M3, M10.M4, M10.M5
SIM = M3.load_simulator_config()
N_FULL = 214 * 144  # one season of 10-min bins


def node(seed, k=0, hours=48):
    th = 0.25 + 0.2 * np.random.default_rng(seed + 1).random((hours, 3))
    rain, lh = np.zeros(N_FULL), M3.local_hour(N_FULL)
    return th, rain, lh, M10.node_levels(seed, k, th, rain, lh, SIM, N_FULL, check=True)


@pytest.mark.parametrize("seed", [140000, 140011, 150123])
def test_draw_parts_equals_sensor_draw(seed):
    *_, (_, _, box) = node(seed, k=seed % 5)
    assert all(box["same"].values()), box["same"]


def test_s1_formula_and_m_unchanged():
    th, rain, lh, (X, s1, box) = node(160007, k=2)
    want = np.clip(np.rint(np.repeat(100.0 * th, 6, axis=0) + box["off0"] + box["ar"][:len(s1)]), 0, 100)
    assert s1.shape == X.shape == (6 * len(th), 3) and not np.isnan(s1).any() and np.array_equal(s1, want)
    X_ref, _ = M3.make_node(160007, 2, th, rain, lh, SIM, N_FULL)  # M stays the m14_3 series
    assert np.array_equal(X, X_ref, equal_nan=True)


def test_wsr_grid_alarms_are_m14_4():
    rng = np.random.default_rng(3)
    n = 6 * 24 * 40
    X = np.clip(30 + np.cumsum(rng.normal(0, 0.3, (n, 3)), axis=0), 0, 100)
    X[rng.random((n, 3)) < 0.02] = np.nan
    r72b = np.repeat(np.convolve(rng.gamma(0.3, 4, n // 6), np.ones(72))[:n // 6], 6)
    a = M10.make_alarms({d: ("WSR", np.nan) for d in M10.GRID if d != M10.WSR})({"mode": "S1", "X": X, "p": {}}, r72b)
    g = M4.alarms(X[:, 2], {}, r72b)[0]
    assert sorted(a) == sorted(M10.GRID) and all(np.array_equal(a[d], g[d]) for d in M10.GRID)
    assert np.array_equal(a[M10.WSR], M5.wsr_alarm(X[:, 2], r72b)) and a[M10.WSR].any()


class PowerCut(Exception):
    pass


def stage(out, lock=None, stop_after=None, cut_in=None, calls=None):
    M10.set_out(str(out))
    cp = M10.Checkpoint(str(out), "fake", lock or {"script": "a"}, 3)
    for i, u in enumerate(["u0", "u1", "u2"]):
        if cp.done(u):
            continue

        def write(p, i=i, u=u):
            with open(p, "wb") as f:
                f.write(b"half")
                if u == cut_in:
                    raise PowerCut
                f.seek(0)
                f.write(f"unit {i} ".encode() * 50)

        if calls is not None:
            calls.append(u)
        cp.save(u, {f"units/{u}.bin": write})
        if u == stop_after:
            raise PowerCut
    cp.stage_done()


def test_checkpoint_resume_and_lock(tmp_path):
    stage(tmp_path / "once")
    out, calls = tmp_path / "cut", []
    with pytest.raises(PowerCut):
        stage(out, stop_after="u1", calls=calls)
    with pytest.raises(PowerCut):
        stage(out, cut_in="u2", calls=calls)
    stage(out, calls=calls)
    assert calls == ["u0", "u1", "u2", "u2"] and not list(out.rglob("*.part"))
    assert all((out / f"units/u{i}.bin").read_bytes() == (tmp_path / f"once/units/u{i}.bin").read_bytes() for i in range(3))
    assert (out / "m14_10_checkpoint.jsonl").exists() and not (out / "m14_7_checkpoint.jsonl").exists()
    lines = [json.loads(x) for x in (out / "m14_10_checkpoint.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [x["units_done"] for x in lines if x["type"] == "start"] == [0, 2, 2]
    with pytest.raises(PowerCut):
        stage(tmp_path / "lock", stop_after="u0")
    with pytest.raises(SystemExit, match="config lock differs"):
        stage(tmp_path / "lock", lock={"script": "changed"})
