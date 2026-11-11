"""pwp1_2 amendments A1-A5 on synthetic data: pF scale, common evaluation mask and B3 coverage of it,
RAIN_DEAD rule, E6 rise errors and positive fraction."""
import numpy as np
import pandas as pd

from experiments.pwp.common import features as F
from experiments.pwp.common import metrics as M
from experiments.pwp.common import models as MD
from experiments.pwp.common import splits as SP
from test_pwp_models_synthetic import STEP_H, synth


def test_a1_pf():
    assert np.allclose(M.pf([-100.0, -1.0, 0.0, 5.0]), [np.log10(1020.0), np.log10(10.2), np.log10(1.02), np.log10(1.02)])


def test_a2_mask_and_every_model_predicts_on_it():
    train = [synth(f"s{i}", f"st{i}", days=30, seed=i) for i in range(2)]
    test = synth("t", "T", days=30, seed=8)
    test.vwc[3000:3030] = np.nan  # 5 h VWC gap inside the evaluation period
    test.rain[3500:3506] = np.nan  # 1 h rain gap
    test.cache.clear()
    day0 = SP.calib_day0(test.t, test.target, STEP_H)
    cal, ev = SP.calib_masks(test.t, day0, 14)
    mask = F.eval_mask(test, ev)
    assert not mask[3000:3030].any() and mask.sum() > 1000
    for m in (MD.B0(), MD.B1(), MD.B2(), MD.B3(max_epochs=1, device="cpu"), MD.P1(fix_a=True, lo=-100.0)):
        m.fit(train, val=[train[1]])
        p, _ = MD.calibrate(m.predict(test), test.target, cal)
        assert M.missing_in_mask(p, mask) == 0, m.name


def test_a2_sequences_stay_causal_with_gaps():
    s = synth("a", "A", days=20, seed=5)
    s.vwc[1000:1010] = np.nan
    q = F.Series(s.sid, s.station, s.depth_cm, s.step_h, s.t, s.vwc.copy(), s.rain.copy(), s.target.copy())
    q.vwc[1501:] = 0.6
    q.rain[1501:] = 50.0
    idx = np.arange(1400, 1501)
    for a, b in zip(F.sequences(s, idx), F.sequences(q, idx)):
        assert M.nan_equal(np.asarray(a, float), np.asarray(b, float)).all()
    assert F.sequences(s, np.array([1005]))[2][0] == np.False_  # VWC(t) missing -> no prediction needed


def test_a3_rain_dead():
    mon = pd.period_range("2025-01", periods=3, freq="M")
    totals = pd.DataFrame({"Utuado": [0.0, 0.0, 12.0], "Toro Negro": [57.0, 10.0, 251.0], "Cayey": [40.0, 20.0, 90.0]},
                          index=mon)
    cov = pd.DataFrame(1.0, index=mon, columns=totals.columns)
    rows = SP.rain_dead_months(totals, cov)
    assert [(r["station"], r["month"]) for r in rows] == [("Utuado", "2025-01")]  # Feb: others mean 15 mm < 30
    cov.loc[mon[0], ["Toro Negro", "Cayey"]] = 0.5
    assert SP.rain_dead_months(totals, cov) == []  # no other station with >= 80% coverage


def test_a5_rise_errors_and_positive_fraction():
    y = np.zeros(300)
    y[50:60] = 2.0  # rise 2 kPa, peak at 50
    p = np.zeros(300)
    p[56:60] = 1.5  # rise 1.5 kPa, peak 6 bins (1 h) later
    ev = [(0, 150), (150, 300)]
    rows = M.event_rise_errors(y, p, ev, STEP_H)
    assert np.isclose(rows[0]["rise_err_kPa"], -0.5) and np.isclose(rows[0]["peak_time_err_h"], 1.0)
    assert M.frac_positive(y, ev, STEP_H, relative=True) == (2, 1)
