"""pwp3_1b: synthetic checks of A-R and the periodic calibration (experiments/pwp/pwp3_1b/ar.py)."""
import numpy as np
import pandas as pd
import pytest

from experiments.pwp.pwp3_1 import models_sim2real as A
from experiments.pwp.pwp3_1b import ar as AR


def test_tensiometer_days_match_A1_4():
    assert AR.tensiometer_days(7, 3, 60) == [25, 18, 18]  # A1.4: about 25 days in year 1, 18 after
    assert AR.tensiometer_days(14, 3, 60)[0] == 32


def test_periodic_replaces_offset_from_each_window_end():
    t = pd.date_range("2020-01-01", periods=200 * 24, freq="h")
    y = np.zeros(len(t))
    day0 = t[0]
    drift = np.asarray((t - day0) / pd.Timedelta(days=1)) // 60  # a step of +1 kPa every 60 days
    pred = y + 5.0 + drift
    u, used = AR.periodic(pred, y, t, day0, 3, 60)
    assert used == 3  # windows at day 60, 120, 180
    before = np.asarray(t < day0 + pd.Timedelta(days=63))
    assert np.allclose(u[before], pred[before])  # install offset until the first revisit window ends
    after = np.asarray((t >= day0 + pd.Timedelta(days=63)) & (t < day0 + pd.Timedelta(days=120)))
    assert np.allclose(u[after], 0.0)
    m = AR.revisit_mask(t, day0, 3, 60)
    assert m.sum() == 3 * 3 * 24


def test_b1_slope_recovers_common_slope():
    rng = np.random.default_rng(0)
    vs = [rng.uniform(0.1, 0.4, 500) for _ in range(4)]
    ys = [-50 * v + c for v, c in zip(vs, (1.0, -20.0, 7.0, 3.0))]
    g, vmean = AR.b1_slope(vs, ys)
    assert g == pytest.approx(-50)
    assert vmean == pytest.approx(np.concatenate(vs).mean())


def test_rbank_lambda_zero_is_b1():
    torch = pytest.importorskip("torch")
    bank = A.Bank(2)
    n = 400
    v = np.linspace(0.2, 0.3, n)
    y = -40 * v + 3
    bank.add(v, y, 1, (20.0, 1.0), rain=np.zeros(n))
    bank.to_device("cpu")
    off = np.array([[1.0, 2.0, 3.0, 4.0, 5.0]])
    rb = AR.RBank(bank, torch.tensor(v, dtype=torch.float32), -40.0, 0.25, off, kfix=2)
    t = torch.tensor([10, 200, 399])
    x, r = rb.x(torch.zeros(3, dtype=torch.long), t)
    assert x.shape == (3, A.LOOKBACK, 9)
    b1 = -40.0 * (v[t.numpy()] - 0.25) + 3.0
    assert np.allclose(x[:, -1, 8].numpy(), b1, atol=1e-4)  # channel at the last step = B1(k) at the cell
    assert np.allclose(r.numpy(), y[t.numpy()] - b1, atol=1e-4)  # target = psi - B1(k)
    rb.kfix = None
    k1 = rb.kidx(torch.zeros(3, dtype=torch.long), t)
    assert torch.equal(k1, rb.kidx(torch.zeros(3, dtype=torch.long), t))  # fixed per sample
