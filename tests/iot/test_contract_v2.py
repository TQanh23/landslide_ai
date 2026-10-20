"""m12_6: long-format validation against sensor contract v2."""
import numpy as np
import pandas as pd
import pytest

from src.iot.ingestion.contract_v2 import load_contract, load_registry, sensor_names, validate_long_v2

CONTRACT = load_contract()
T0 = pd.Timestamp("2026-01-01T00:00:00Z")


def frame(sensor="soil_moisture_20cm", unit="percent_raw", provenance="THIRD_PARTY_SENSOR",
          transmission="SIMULATED_REPLAY", n=3):
    return pd.DataFrame({"node_id": "N", "timestamp": T0 + np.arange(n) * pd.Timedelta(minutes=10), "sensor": sensor,
                         "value": np.arange(n, dtype=float), "unit": unit, "provenance": provenance,
                         "transmission": transmission})


def test_contract_files_load():
    assert len(sensor_names(CONTRACT)) == 13
    assert {"pressure", "ground_displacement"} <= set(CONTRACT["removed_sensors"])
    reg = load_registry()
    assert reg[1]["node_id"] == "Node1" and reg[2]["provenance"] == "THIRD_PARTY_SENSOR"


def test_valid_frame_passes():
    validate_long_v2(pd.concat([frame(), frame("temperature", "celsius")]), CONTRACT)


@pytest.mark.parametrize("df", [
    frame(sensor="soil_moisture_80cm"),                                       # unknown sensor
    frame(unit="percent"),                                                    # wrong unit
    frame(provenance="PHYSICAL_SENSOR"),                                      # pre-v2 tag
    frame(transmission="SIMULATED"),                                          # not an allowed transmission tag
    frame(sensor="pressure", unit="hPa"),                                     # removed in v2
    frame(sensor="ground_displacement", unit="mm", provenance="PHYSICAL_SENSOR_LAB"),
    pd.concat([frame(), frame(provenance="SIMULATED_SENSOR")]),               # mixed provenance
    pd.concat([frame(), frame(transmission="RADIO")]),                        # mixed transmission
    frame().drop(columns="unit"),
])
def test_invalid_frames_rejected(df):
    with pytest.raises(ValueError):
        validate_long_v2(df, CONTRACT)


def test_timestamp_rules():
    df = frame()
    df["timestamp"] = df["timestamp"].dt.tz_localize(None)
    with pytest.raises(ValueError):
        validate_long_v2(df, CONTRACT)
    df = frame()
    df["timestamp"] = df["timestamp"].dt.tz_convert("Asia/Bangkok")
    with pytest.raises(ValueError):
        validate_long_v2(df, CONTRACT)


def test_removed_sensors_allowed_only_for_simulated():
    validate_long_v2(frame(sensor="pressure", unit="hPa", provenance="SIMULATED_SENSOR"), CONTRACT)
