"""pwp2_2 (Portland) helpers and one synthetic fold end to end (no raw data read)."""
import numpy as np
import pandas as pd
import pytest

from experiments.pwp.pwp2_1 import windows as W
from experiments.pwp.pwp2_2 import run_pwp2_2 as RR


def test_leakage_rule_drops_shared_sensors():
    pairs = pd.DataFrame({"vwc_col": ["v1", "v1", "v2", "v3", "v2"], "suction_col": ["s1", "s2", "s1", "s3", "s3"]})
    assert RR.train_ids(pairs, 0) == [3, 4]  # 1 shares v1, 2 shares s1
    assert RR.train_ids(pairs, 3) == [0, 1, 2]  # 4 shares s3
    for i in range(len(pairs)):
        assert i not in RR.train_ids(pairs, i)


def test_rain_merge_rg2_then_rg1():
    rg2 = np.array([0.254, np.nan, np.nan, 0.0])
    rg1 = np.array([0.508, 0.762, np.nan, 1.0])
    out = RR.merge_rain(rg2, rg1)
    assert np.allclose(out[[0, 1, 3]], [0.254, 0.762, 0.0]) and np.isnan(out[2])


def test_water_year_boundary_and_single_block():
    t = pd.DatetimeIndex(["2010-09-30 23:45", "2010-10-01 00:00", "2011-09-30 23:45", "2011-10-01 00:00"], tz="UTC")
    assert RR.water_year(t).tolist() == [2010, 2011, 2011, 2012]
    g = pd.date_range("2009-01-01", "2012-12-31", freq="15min", tz="UTC")
    wy = RR.water_year(g)
    assert len(wy) == len(g) and set(np.unique(wy)) == {2009, 2010, 2011, 2012, 2013}


def hourly_to_grid(x, minutes, how):
    k = 60 // minutes
    return np.repeat(x, k) if how == "repeat" else np.repeat(np.asarray(x) / k, k)


def test_windows_and_shrink_same_on_15_and_10_min_grids():
    rng = np.random.default_rng(5)
    nh = 24 * 120
    d0 = pd.Timestamp("2012-01-01", tz="UTC")
    vh = 0.30 + np.r_[np.zeros(24 * 20), np.full(24 * 30, 0.06), np.zeros(nh - 24 * 50)]
    rh = np.where(rng.uniform(size=nh) < 0.03, rng.uniform(1, 8, nh), 0.0)
    yh = rng.normal(-20, 5, nh)
    raw_h = rng.normal(0, 3, nh)
    res = []
    for mins in (15, 10):
        t = pd.date_range(d0, periods=nh * 60 // mins, freq=f"{mins}min")
        v, r = hourly_to_grid(vh, mins, "repeat"), hourly_to_grid(rh, mins, "split")
        y, raw = hourly_to_grid(yh, mins, "repeat"), hourly_to_grid(raw_h, mins, "repeat")
        ws, wf = W.w_split(t, v, d0, 0.03), W.w_fix(d0, 14)
        rng14 = W.vwc_range(v, wf.mask(t))
        _, b, w = W.calib_shrink(raw, y, wf.mask(t), rng14, 10.0, b_tn=-5.0)
        _, bk = W.calib_K(raw, y, ws.mask(t))
        res.append((ws.days, ws.intervals, W.w_range(t, v, d0, 0.05).days, W.w_event(t, r, d0, 1, mins / 60).days,
                    round(b, 9), round(w, 9), round(bk, 9)))
    assert res[0] == res[1]
    assert res[0][0] == 14  # the split rule revisits on day 21


def test_one_fold_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(RR, "WORK", tmp_path)
    rng = np.random.default_rng(7)
    n = 96 * 200
    t = pd.date_range("2010-06-01", periods=n, freq="15min", tz="UTC")
    pairs = pd.DataFrame({"pair_id": [f"v{k}|s{k}" for k in range(7)], "vwc_col": [f"v{k}" for k in range(7)],
                          "suction_col": [f"s{k}" for k in range(7)], "suction_type": ["tensiometer"] * 7})
    ser = []
    for k in range(7):
        v = (0.30 + 0.06 * np.sin(np.arange(n) / 2000 + k) + rng.normal(0, 0.002, n)).astype(np.float32)
        S = np.clip((v - 0.22) / 0.16, 0, 1).astype(np.float32)
        y = np.clip(-40 * (1 - S) - 3 * k + rng.normal(0, 3, n), -100, 0).astype(np.float32)
        ser.append({"sid": pairs.pair_id[k], "vwc_col": f"v{k}", "suction_col": f"s{k}", "type": "tensiometer",
                    "z": 50.0, "t": t, "day0": t[0], "vwc": v, "y": y, "ypre": y, "rain": np.zeros(n, np.float32), "S": S})
    d2 = {"slope": 500.0, "vwc_mean": 0.3}
    info, cells, errs = RR.run_fold(0, ser, pairs, d2)
    assert info["n_train"] == 6 and cells > RR.MIN_CELLS and not errs
    blocks = RR.series_sums(0).assign(sid=ser[0]["sid"])
    win = pd.DataFrame([info])
    rows, diffs = RR.score(blocks, {"scope": "pooled", "subset": "all"}, RR.days_for(win, [ser[0]["sid"]]))
    r = {x["candidate"]: x for x in rows}
    assert r["B1|ORACLE|K"]["RMSE"] <= r["B1|W-fix(14)|K"]["RMSE"] + 1e-9
    assert r["B0|W-fix(14)|K"]["SS"] == pytest.approx(0.0) and len(diffs) == 4
    skipped = RR.run_fold(0, ser[:4], pairs.iloc[:4], d2)
    assert skipped[1] is None and skipped[2][0]["kind"] == "fold_skipped_train_lt_5"
