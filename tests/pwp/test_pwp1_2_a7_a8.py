"""pwp1_2 amendments A7-A8 on synthetic data: training-offset parity (B1 fixed effects, B2/B3 demeaned targets,
C = 0 offset for B1-B3) and the P1 least-squares loss."""
import numpy as np

from experiments.pwp.common import models as MD
from test_pwp_models_synthetic import TRUE, synth


def test_a7_b1_fixed_effects_slope_ignores_series_offsets():
    # each series: y = -40 * vwc + b_i, with b_i correlated with the series' mean VWC (pooled OLS would be biased)
    train = []
    for i, (shift, b) in enumerate([(0.0, 0.0), (0.1, 30.0), (0.2, 60.0)]):
        s = synth(f"s{i}", f"st{i}", days=20, seed=i)
        s.vwc = s.vwc + shift
        s.target = -40.0 * s.vwc + b
        s.cache.clear()
        train.append(s)
    m = MD.B1().fit(train)
    assert abs(m.lr_.coef_[0] + 40.0) < 1e-6 and m.feature_names_ == ["vwc"]
    raw = np.concatenate([m.predict(s) for s in train])
    assert abs(np.nanmean(raw)) < 1.0  # centred on 0


def test_a7_b2_b3_trained_on_demeaned_targets():
    train = [synth(f"s{i}", f"st{i}", days=20, seed=i, b=b) for i, b in enumerate([-500.0, 500.0])]
    for m in (MD.B2(), MD.B3(max_epochs=1, device="cpu")):
        m.fit(train, val=[train[1]])
        raw = np.concatenate([m.predict(s) for s in train])
        assert abs(np.nanmean(raw)) < 20.0, m.name  # without A7 the levels +-500 would be learnt from depth/VWC


def test_a7_c0_offset_is_training_mean_for_b1_b3():
    pred = np.zeros(10)
    y = np.full(10, -7.0)
    out, b = MD.calibrate(pred, y, np.zeros(10, bool), b_empty=-12.5)
    assert b == -12.5 and np.all(out == -12.5)
    _, b0 = MD.calibrate(pred, y, np.zeros(10, bool))
    assert b0 == 0.0  # B0 and P1 keep b = 0


def test_a8_p1_linear_loss_records_max_nfev():
    train = [synth(f"s{i}", f"st{i}", days=30, seed=i, params=dict(TRUE, a=0.0)) for i in range(2)]
    m = MD.P1(fix_a=True, lo=-100.0).fit(train)
    assert m.hit_max_nfev_ in (True, False) and m.res_.nfev <= 500
    assert abs(m.params_["alpha"] - TRUE["alpha"]) <= 0.2 * TRUE["alpha"]
