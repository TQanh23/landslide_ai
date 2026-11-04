"""m14_2 G4: hand cases of the infinite-slope FS with suction stress (plan section 3, Lu & Godt 2008)."""
import importlib.util
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("run_m14_2_slope_fs",
                                               ROOT / "experiments/temporal/m14/run_m14_2_slope_fs.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

GD, THR, THS = 10.8891, 0.1, 0.5
ARGS = dict(thr=THR, ths=THS, z_cm=150.0, beta_deg=30.0, c_kpa=5.0, phi_deg=30.0, gamma_d=GD)


def test_suction_raises_fs():
    """h < 0: FS is larger than with sigma_s = 0 (h = 0 is the sigma_s = 0 case)."""
    assert m.fs_infinite_slope(-100.0, 0.3, **ARGS) > m.fs_infinite_slope(0.0, THS, **ARGS)


def test_saturated_h0():
    gt = GD + THS * 9.81
    b, p = math.radians(30.0), math.radians(30.0)
    expect = math.tan(p) / math.tan(b) + 2 * 5.0 / (gt * 1.5 * math.sin(2 * b))
    assert math.isclose(float(m.fs_infinite_slope(0.0, THS, **ARGS)), expect, rel_tol=1e-12)


def test_numeric_case():
    """h = -100 cm, theta 0.3 (Se 0.5): 1 + 0.487398 + 0.276052 = 1.763450 (worked by hand)."""
    assert math.isclose(float(m.fs_infinite_slope(-100.0, 0.3, **ARGS)), 1.7634498698371548, rel_tol=1e-9)


def test_positive_pressure_lowers_fs():
    fs = m.fs_infinite_slope(np.array([0.0, 50.0]), np.array([THS, THS]), **ARGS)
    assert fs[1] < fs[0]
