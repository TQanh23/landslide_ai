"""pwp3_1 on synthetic data: the GRU input window is causal (no bin after t is read), steps before the series start
are padded, A-K offset calibration, and the sensor-layer error components add up to the observed VWC."""
import numpy as np
import pytest

from experiments.pwp.pwp3_1 import build_sim_corpus as B
from experiments.pwp.pwp3_1 import models_sim2real as A

torch = pytest.importorskip("torch")


def bank_of(n=400, k=1, seed=0):
    rng = np.random.default_rng(seed)
    b = A.Bank(2)
    b.add(rng.random(n), rng.random(n), k, (20.0, 1.0), rain=rng.random(n))
    return b.to_device("cpu")


def test_window_is_causal_and_padded():
    b = bank_of()
    t = torch.tensor([10, 300])
    x0, _ = b.x(torch.zeros(2, dtype=torch.long), t)
    b.v[301:] = 99.0  # future VWC
    b.r[301:] = 99.0  # future rain
    x1, _ = b.x(torch.zeros(2, dtype=torch.long), t)
    assert torch.equal(x0, x1)
    assert x0.shape == (2, A.LOOKBACK, len(A.FEATS))
    pad = A.LOOKBACK - 11  # t = 10: steps j > 10 are before the start
    assert torch.all(x0[0, :pad, 2:6] == 0) and torch.all(x0[0, :pad, 0] == b.v[0])
    assert torch.allclose(x0[1, -1, 0], b.v[300]) and torch.allclose(x0[1, -1, 1], b.v[300] - b.v[299])


def test_ten_minute_steps_take_hourly_lags():
    b = bank_of(n=3000, k=6)
    x, _ = b.x(torch.zeros(1, dtype=torch.long), torch.tensor([2999]))
    assert torch.allclose(x[0, -2, 0], b.v[2999 - 6])


def test_calib_K_offset():
    raw = np.array([1.0, 2.0, 3.0, 4.0])
    y = raw + 5.0
    u, b = A.calib_K(raw, y, np.array([True, True, False, False]))
    assert b == 5.0 and np.allclose(u, y)
    assert A.calib_K(raw, np.full(4, np.nan), np.ones(4, bool), 7.0)[1] == 7.0


def test_sensor_components_add_up():
    sp = {"col": 0, "sensors": [{"depth_cm": d, "offset": 0.01, "gain": 1.05, "drift_per_yr": 0.01, "u_phi": 0.5,
                                 "u_sigma": 0.5, "u_gp": 0.5, "u_gx": 0.5, "sensor_type": j % 2}
                                for j, d in enumerate(B.DEPTHS)]}
    nr = {f"{k}_{d}": [0.5, 0.9] if k == "phi" else [0.1, 0.2] for k in ("phi", "sigma", "glitch_p", "glitch_excess")
          for d in (20, 40, 60)}
    th = np.full((B.N_OUT, 6), 0.3)
    psi = np.full((B.N_OUT, 6), -50.0)
    df = B.sensor_layer(sp, th, psi, nr)
    s = df.theta_true + df.e_offset + df.e_gain + df.e_drift + df.e_noise
    assert np.allclose(s, df.vwc_obs, atol=1e-6)
    assert df.target_kPa.between(-100, 0).all()
