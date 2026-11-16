"""m12_30: check_stuck_sensor(min_coverage, method) and the QC dict keys stuck_min_coverage / stuck_method.

The default call must give the M11 variance mask unchanged; method "exact" (rolling max == min) must flag constant
windows that the rolling variance misses through float residue (m12_28 D2).
"""
import copy

import numpy as np
import pandas as pd
import pytest

from helpers import make_stream
from src.iot.quality.qc_checks import apply_qc, check_stuck_sensor
from src.iot.quality.thresholds import PLACEHOLDER_UNCALIBRATED

SP = pd.Timedelta(minutes=10)
# 24 integer-percent values x 0.01, then 6 x 0.92: pandas' time-based rolling variance of the last window is
# about 1.5e-16, not 0 (the m12_28 D2 float residue).
PRE = [54, 40, 65, 97, 55, 91, 56, 86, 45, 63, 52, 46, 91, 85, 39, 93, 96, 48, 59, 67, 75, 60, 40, 94]
RESIDUE = np.r_[np.array(PRE) * 0.01, np.full(6, 0.92)]


def series(v):
    return pd.Series(np.asarray(v, dtype=float), index=pd.date_range("2026-01-01", periods=len(v), freq="10min", tz="UTC"))


def test_default_equals_variance_full_coverage_and_m11_rule():
    rng = np.random.default_rng(30)
    v = np.repeat(rng.integers(0, 5, size=300) * 0.01, rng.integers(1, 12, size=300))[:900]
    v[rng.choice(900, 60, replace=False)] = np.nan
    s = series(v)
    for w in (pd.Timedelta(minutes=10), pd.Timedelta(minutes=60), pd.Timedelta(hours=6)):
        default = check_stuck_sensor(s, SP, w).to_numpy()
        assert np.array_equal(default, check_stuck_sensor(s, SP, w, min_coverage=1.0, method="variance").to_numpy())
        k = int(w / SP)
        m11 = ((pd.Series(v).rolling(k, min_periods=k).var() == 0) & pd.Series(v).notna()).to_numpy()
        assert np.array_equal(default, m11)


def test_exact_flags_constant_window_with_variance_residue():
    s = series(RESIDUE)
    var = s.rolling("60min", min_periods=6).var().iloc[-1]
    assert var != 0, "precondition: pandas leaves float residue on this constant window"
    assert not check_stuck_sensor(s, SP, pd.Timedelta(minutes=60)).iloc[-1]
    assert check_stuck_sensor(s, SP, pd.Timedelta(minutes=60), method="exact").iloc[-1]


def test_exact_is_superset_of_variance_and_equals_max_min():
    rng = np.random.default_rng(31)
    v = np.repeat(rng.integers(20, 99, size=400) * 0.01, rng.integers(1, 30, size=400))[:2000]
    v[rng.choice(2000, 200, replace=False)] = np.nan
    s = series(v)
    for w in (pd.Timedelta(hours=1), pd.Timedelta(hours=6)):
        for c in (1.0, 0.5):
            ex = check_stuck_sensor(s, SP, w, min_coverage=c, method="exact").to_numpy()
            va = check_stuck_sensor(s, SP, w, min_coverage=c).to_numpy()
            assert not (va & ~ex).any()
            k = int(w / SP)
            need = max(2, int(np.ceil(c * k - 1e-9)))
            r = pd.Series(v).rolling(k, min_periods=need)
            ref = ((r.max() == r.min()) & pd.Series(v).notna()).to_numpy()
            assert np.array_equal(ex, ref)


def test_nan_and_min_coverage():
    v = [0.3, 0.5, 0.7, 0.4, 0.4, np.nan, 0.4, np.nan, np.nan, 0.4]  # last 60 min: 0.4 nan 0.4 nan nan 0.4
    s = series(v)
    w = pd.Timedelta(minutes=60)
    full = check_stuck_sensor(s, SP, w, min_coverage=1.0, method="exact")
    half = check_stuck_sensor(s, SP, w, min_coverage=0.5, method="exact")
    assert not full.iloc[-1]          # 3 of 6 samples: not fully covered
    assert half.iloc[-1]              # 3 >= ceil(0.5 * 6) = 3, all equal
    assert not half.iloc[8]           # x(t) NaN is never STUCK
    one = series([0.1, 0.2, 0.3, 0.4, np.nan, 0.4])
    assert not check_stuck_sensor(one, SP, pd.Timedelta(minutes=20), min_coverage=0.5, method="exact").iloc[-1]  # 1 sample < 2


def test_unknown_method_raises():
    with pytest.raises(ValueError):
        check_stuck_sensor(series([1.0, 1.0]), SP, method="tolerance")


def test_apply_qc_reads_dict_keys_and_defaults():
    df = make_stream(RESIDUE, SP, sensor="soil_moisture")
    base = apply_qc(df, SP)
    th = copy.deepcopy(PLACEHOLDER_UNCALIBRATED)
    th["stuck_min_coverage"], th["stuck_method"] = 1.0, "variance"
    assert base.equals(apply_qc(df, SP, thresholds=th))
    th["stuck_method"] = "exact"
    ex = apply_qc(df, SP, thresholds=th)
    assert base["quality_flag"].iloc[-1] == "VALID" and ex["quality_flag"].iloc[-1] == "STUCK"
    assert ex["quality_reason"].iloc[-1] == "STUCK_VARIANCE"


def test_run_pipeline_thresholds_none_is_placeholder():
    from test_pipeline_end_to_end import CONTRACT, REGISTRY, envelopes
    from src.iot.pipeline import run_pipeline
    envs = envelopes()
    a = run_pipeline(envs, CONTRACT, REGISTRY, "SIMULATED_SENSOR", "SIMULATED_REPLAY")
    b = run_pipeline(envs, CONTRACT, REGISTRY, "SIMULATED_SENSOR", "SIMULATED_REPLAY",
                     thresholds=PLACEHOLDER_UNCALIBRATED)
    assert a["qc_health"].equals(b["qc_health"])
    th = {**copy.deepcopy(PLACEHOLDER_UNCALIBRATED), "stuck_method": "exact"}
    c = run_pipeline(envs, CONTRACT, REGISTRY, "SIMULATED_SENSOR", "SIMULATED_REPLAY", thresholds=th)
    assert set(c["qc_health"]["qc_profile"].dropna()) >= {"PLACEHOLDER_UNCALIBRATED:soil_moisture"}
    va = a["qc_health"]["quality_flag"] == "STUCK"
    ex = c["qc_health"]["quality_flag"] == "STUCK"
    assert not (va & ~ex).any()


def test_calibrated_m12_30_dict_keys():
    from src.iot.quality.thresholds import CALIBRATED_THIRD_PARTY_M12_30 as cal
    assert cal["stuck_window"] == pd.Timedelta(hours=24)
    assert cal["stuck_min_coverage"] == 1.0 and cal["stuck_method"] == "exact"
    assert cal["status"] == "CALIBRATED_THIRD_PARTY_M12_30"
    assert PLACEHOLDER_UNCALIBRATED["stuck_window"] == pd.Timedelta(minutes=60)
    assert PLACEHOLDER_UNCALIBRATED["status"] == "PLACEHOLDER_UNCALIBRATED"
    for k in ("sensor_limits", "roc_reference_period", "health_failed_duration"):
        assert cal[k] == PLACEHOLDER_UNCALIBRATED[k]
    assert cal["sensor_limits"] is not PLACEHOLDER_UNCALIBRATED["sensor_limits"]
    # apply_qc reads W, c and method from the dict: a 24 h exact-constant run is STUCK only at its last bin
    v = np.r_[np.arange(10) * 0.01, np.full(144, 0.5)]
    q = apply_qc(make_stream(v, SP, sensor="soil_moisture"), SP, thresholds=cal)["quality_flag"].to_numpy()
    assert q[-1] == "STUCK" and not (q[:-1] == "STUCK").any()
    ref = check_stuck_sensor(series(v), SP, pd.Timedelta(hours=24), min_coverage=1.0, method="exact").to_numpy()
    assert np.array_equal(q == "STUCK", ref)
