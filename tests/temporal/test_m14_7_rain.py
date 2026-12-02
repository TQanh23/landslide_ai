"""m14_7 rain: hourly rain adds up to D(d) on every day, and s_h = 1/24 gives the even rain of m14_5 (no data files)."""
import importlib.util
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
_spec = importlib.util.spec_from_file_location(
    "run_m14_7_hourly_rain", os.path.join(ROOT, "experiments", "temporal", "m14", "run_m14_7_hourly_rain.py"))
M7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M7)
DAYS = pd.date_range("2017-04-01", "2017-10-31", freq="D")


def daily(rng):
    d = np.where(rng.random(len(DAYS)) < 0.6, rng.gamma(0.8, 12, len(DAYS)), 0.0)
    return np.where(d < 0.1, 0.0, d)


def test_hours_add_up_to_the_day():
    rng = np.random.default_rng(0)
    t = pd.date_range("2017-04-01", "2017-11-01", freq="30min", inclusive="left").astype("datetime64[ms]")
    mmh = pd.Series(rng.gamma(0.1, 4, len(t)), index=t)
    mmh[rng.random(len(t)) < 0.02] = np.nan
    h = M7.hours_from_imerg(mmh, 2017)
    assert len(h) == 24 * len(DAYS)
    assert np.isclose(h[0], 0.5 * np.nansum(mmh.iloc[:2])) and np.isclose(h[-1], 0.5 * np.nansum(mmh.iloc[-2:]))
    h = h.copy()
    h[5 * 24:6 * 24] = 0.0  # a day without IMERG rain
    d = daily(rng)
    d[5] = 7.2
    out, even = M7.scale_to_daily(h, d)
    assert np.allclose(out.reshape(-1, 24).sum(1), d, atol=1e-12, rtol=0)
    assert even[5] and np.allclose(out[5 * 24:6 * 24], 7.2 / 24)
    assert even.sum() == ((d > 0) & (h.reshape(-1, 24).sum(1) == 0)).sum()
    assert (out[np.repeat(d == 0, 24)] == 0).all() and (out >= 0).all()


def test_missing_images_count_as_no_rain():
    t = pd.date_range("2017-04-01", "2017-11-01", freq="30min", inclusive="left")
    mmh = pd.Series(1.0, index=t).drop(t[10:14])
    h = M7.hours_from_imerg(mmh, 2017)
    assert len(h) == 24 * len(DAYS) and h[5] == 0.0 and h[6] == 0.0 and h[4] == 1.0


def test_even_shape_is_the_m14_5_rain():
    d = daily(np.random.default_rng(1))
    out, even = M7.scale_to_daily(np.ones(24 * len(d)), d)
    assert np.array_equal(out, np.repeat(d / 24.0, 24)) and not even.any()
    gpm = {"MCC": pd.DataFrame({"rainfall_mm": d}, index=DAYS)}
    t = {"site": "MCC", "year": 2017, "exp": "R_GPM", "column": "B1"}
    old_rain, old_r72 = M7._run_rain(t, 4000, {"gpm": gpm})
    new_rain, new_r72 = M7.M5.run_rain(t, 4000, {"gpm": gpm, "hourly": {("MCC", 2017): out}})
    assert np.array_equal(old_rain, new_rain) and np.allclose(old_r72, new_r72, atol=1e-9, rtol=0)
    a = M7._task_inputs(t, gpm)
    b = M7.M2.task_inputs(t, {"daily": gpm, "hourly": {("MCC", 2017): out}})
    assert np.allclose(b["prec"], np.repeat(a["prec"], 24), atol=1e-12, rtol=0) and b["n_hours"] == a["n_hours"]
    k = np.arange(1, 24 * len(d) + 1)
    assert np.abs(b["t_atm"] - k / 24).max() <= 1.1e-9 and np.array_equal(b["t_atm"][23::24], a["t_atm"])
