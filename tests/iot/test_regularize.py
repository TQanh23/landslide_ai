"""m12_6: packets -> regular grid -> QC v2 (empty bins become MISSING)."""
import numpy as np
import pandas as pd
import pytest

from src.iot.ingestion.contract_v2 import load_contract, validate_long_v2
from src.iot.ingestion.payload_v2 import SENSORS
from src.iot.ingestion.regularize import to_long, to_sampling_grid
from src.iot.quality.qc_v2 import MISSING_ONLY, apply_qc_v2, v2_thresholds
from src.iot.quality.thresholds import PLACEHOLDER_UNCALIBRATED

CONTRACT = load_contract()
T0 = pd.Timestamp("2026-01-01T00:00:00Z")


def packets(offsets_min, node="SIM_A", base=40.0):
    n = len(offsets_min)
    df = pd.DataFrame({"node_id": node, "seq": np.arange(n),
                       "timestamp": T0 + pd.to_timedelta(np.asarray(offsets_min, dtype=float), unit="min"),
                       "provenance": "SIMULATED_SENSOR", "transmission": "SIMULATED_REPLAY"})
    noise = np.random.default_rng(2026).normal(0, 0.3, size=n)
    for s in SENSORS:
        df[s] = base + noise + np.arange(n) * 0.1
    df["timestamp"] = df["timestamp"].dt.as_unit("us")
    return df


def test_last_packet_per_bin_and_empty_bins():
    p = packets([0, 3, 8, 12, 45, 52])  # bins 00:00 (3 packets), 00:10 (1), 00:20 and 00:30 empty, 00:40, 00:50
    g = to_sampling_grid(p, "10min")
    assert list(g["n_packets_in_bin"]) == [3, 1, 0, 0, 1, 1]
    assert g.loc[0, "soil_moisture_20cm"] == p.loc[2, "soil_moisture_20cm"]
    assert g.loc[0, "obs_timestamp"] == p.loc[2, "timestamp"]
    assert g.loc[[2, 3], SENSORS].isna().all().all() and g.loc[[2, 3], "obs_timestamp"].isna().all()
    assert (g["timestamp"].diff().dropna() == pd.Timedelta(minutes=10)).all()


@pytest.mark.parametrize("period, n_bins", [("2min", 27), ("10min", 6)])
def test_empty_bins_reach_qc_as_missing(period, n_bins):
    p = packets([0, 3, 8, 12, 45, 52])
    g = to_sampling_grid(p, period)
    assert len(g) == n_bins
    long = to_long(g, CONTRACT)
    validate_long_v2(long, CONTRACT)
    q = apply_qc_v2(long, CONTRACT, period)
    empty = q["timestamp"].isin(g.loc[g["n_packets_in_bin"] == 0, "timestamp"])
    assert (q.loc[empty, "quality_flag"] == "MISSING").all()
    assert (q.loc[~empty, "quality_flag"] != "MISSING").all()


def test_qc_v2_profiles_and_scaling():
    p = packets(np.arange(0, 120, 10))
    p.loc[5, "soil_moisture_20cm"] = 100.5  # above 100 % -> above 1.0 after scaling -> RANGE/ROC OUTLIER
    p.loc[5, "humidity"] = 250.0            # MISSING_ONLY: never OUTLIER
    q = apply_qc_v2(to_long(to_sampling_grid(p, "10min"), CONTRACT), CONTRACT, "10min")
    soil = q[q["sensor"] == "soil_moisture_20cm"].reset_index(drop=True)
    assert soil.loc[5, "quality_flag"] == "OUTLIER" and soil.loc[5, "value"] == 100.5  # stored value unscaled
    hum = q[q["sensor"] == "humidity"]
    assert set(hum["quality_flag"]) == {"VALID"} and set(hum["qc_profile"]) == {MISSING_ONLY}
    assert set(q.loc[q["sensor"] == "temperature", "qc_profile"]) == {"PLACEHOLDER_UNCALIBRATED:temperature"}


def test_v2_thresholds_are_verbatim_placeholder():
    th = v2_thresholds(CONTRACT)
    assert th["status"] == "PLACEHOLDER_UNCALIBRATED"
    for s in ("soil_moisture_20cm", "soil_moisture_40cm", "soil_moisture_60cm"):
        assert th["sensor_limits"][s] == PLACEHOLDER_UNCALIBRATED["sensor_limits"]["soil_moisture"]
    assert th["sensor_limits"]["temperature"] == PLACEHOLDER_UNCALIBRATED["sensor_limits"]["temperature"]
    assert set(th["sensor_limits"]) == {"soil_moisture_20cm", "soil_moisture_40cm", "soil_moisture_60cm", "temperature"}
    th["sensor_limits"]["temperature"]["max"] = 0  # a deep copy: the placeholder table is untouched
    assert PLACEHOLDER_UNCALIBRATED["sensor_limits"]["temperature"]["max"] == 60
