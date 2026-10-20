"""m12_6: causal features use only VALID values at or before t (src/iot/features/causal_features.py)."""
import numpy as np
import pandas as pd

from src.iot.features.causal_features import WINDOWS, build_features, trailing

T0 = pd.Timestamp("2026-01-01T00:00:00Z")
SENSORS = ("soil_moisture_20cm", "temperature")


def qc_frame(n=300, seed=2026):
    rng = np.random.default_rng(seed)
    parts = []
    for s in SENSORS:
        ts = T0 + np.arange(n) * pd.Timedelta(minutes=10)
        parts.append(pd.DataFrame({"node_id": "SIM_A", "sensor": s, "timestamp": ts, "obs_timestamp": ts,
                                   "value": 40 + rng.normal(0, 1, n), "quality_flag": "VALID",
                                   "provenance": "SIMULATED_SENSOR", "transmission": "SIMULATED_REPLAY"}))
    return pd.concat(parts, ignore_index=True)


def test_future_values_do_not_change_past_features():
    q = qc_frame()
    base = build_features(q, "10min", SENSORS)
    cut = T0 + 150 * pd.Timedelta(minutes=10)
    q2 = q.copy()
    q2.loc[q2["timestamp"] > cut, "value"] += 1000.0
    pert = build_features(q2, "10min", SENSORS)
    past = base["timestamp"] <= cut
    num = [c for c in base.columns if c.startswith(SENSORS)]
    assert np.array_equal(base.loc[past, num].to_numpy(float), pert.loc[past, num].to_numpy(float), equal_nan=True)
    assert not np.array_equal(base.loc[~past, num].to_numpy(float), pert.loc[~past, num].to_numpy(float), equal_nan=True)


def test_non_valid_values_are_excluded():
    q = qc_frame()
    bad = (q["sensor"] == "temperature") & (q.index % 7 == 0)
    q.loc[bad, "value"] = 1e6
    q.loc[bad, "quality_flag"] = "OUTLIER"
    f = build_features(q, "10min", SENSORS)
    assert f["temperature_mean_24h"].max() < 100
    assert (f["temperature_nvalid_1h"] <= 6).all() and (f["temperature_nvalid_1h"] < 6).any()


def test_trailing_window_is_left_open():
    s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0], index=T0 + np.arange(7) * pd.Timedelta(minutes=10))
    m, n = trailing(s, WINDOWS["1h"])
    assert n.iloc[-1] == 6 and m.iloc[-1] == np.mean([2, 3, 4, 5, 6, 7])  # (t - 1h, t] excludes t - 1h


def test_prediction_timestamp_after_every_source():
    f = build_features(qc_frame(), "10min", SENSORS)
    assert (f["prediction_timestamp"] == f["timestamp"] + pd.Timedelta(minutes=10)).all()
    assert (f["obs_timestamp"] <= f["prediction_timestamp"]).all()
