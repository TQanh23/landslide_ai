"""m12_6: a small simulated envelope stream through every pipeline stage (src/iot/pipeline.py)."""
import numpy as np
import pandas as pd

from src.iot.ingestion.contract_v2 import load_contract
from src.iot.ingestion.payload_v2 import SENSORS, encode_payload_v2
from src.iot.pipeline import run_pipeline

CONTRACT = load_contract()
REGISTRY = {1: {"node_id": "SIM_A", "provenance": "SIMULATED_SENSOR"},
            2: {"node_id": "SIM_B", "provenance": "SIMULATED_SENSOR"}}
T0 = pd.Timestamp("2026-01-01T00:00:00Z")


def envelopes(seed=2026):
    rng = np.random.default_rng(seed)
    out = []
    for node in (1, 2):
        t = 0.0
        for seq in range(400):
            t += rng.uniform(60, 120)  # about 73-89 s apart, like the Pukrongta nodes
            if 6000 < t < 9000:        # a ~50 min outage
                continue
            vals = {s: round(30 + rng.normal(0, 0.5), 1) for s in SENSORS}
            vals["rain_raw"] = float(rng.integers(0, 3))
            out.append({"gateway_id": "GW_SIM", "received_at": (T0 + pd.Timedelta(seconds=t)).isoformat(),
                        "rssi": None, "snr": None, "payload_hex": encode_payload_v2(node, seq, vals).hex()})
    out.append({"gateway_id": "GW_SIM", "received_at": T0.isoformat(), "rssi": None, "snr": None, "payload_hex": "02"})
    return out


def test_no_valid_packets_raises_clear_error():
    import re
    import pytest
    for envs, reasons in (([], "{}"), (envelopes()[-1:], "{'BAD_LENGTH': 1}")):
        with pytest.raises(ValueError, match=re.escape(f"no valid packets in {len(envs)} envelopes; quarantine reasons {reasons}")):
            run_pipeline(envs, CONTRACT, REGISTRY, "SIMULATED_SENSOR", "SIMULATED_REPLAY")


def test_end_to_end():
    envs = envelopes()
    r = run_pipeline(envs, CONTRACT, REGISTRY, "SIMULATED_SENSOR", "SIMULATED_REPLAY")
    assert len(r["packets"]) + len(r["quarantine"]) == len(envs)
    assert list(r["quarantine"]["reason"]) == ["BAD_LENGTH"]
    assert r["sampling_period"] == pd.Timedelta(minutes=10)
    for name in ("packets", "grid", "long", "qc_health", "features"):
        df = r[name]
        assert set(df["provenance"]) == {"SIMULATED_SENSOR"} and set(df["transmission"]) == {"SIMULATED_REPLAY"}, name
        assert set(df["node_id"]) == {"SIM_A", "SIM_B"}, name
    qh = r["qc_health"]
    assert set(qh["sensor"]) == set(SENSORS)
    assert {"quality_flag", "quality_reason", "qc_profile", "health_state"} <= set(qh.columns)
    empty = r["grid"]["n_packets_in_bin"] == 0
    assert empty.sum() >= 4  # the outage
    gap = qh.merge(r["grid"].loc[empty, ["node_id", "timestamp"]], on=["node_id", "timestamp"])
    assert (gap["quality_flag"] == "MISSING").all() and (gap["health_state"] != "VALID").all()
    f = r["features"]
    assert len(f) == len(r["grid"])
    assert (f["obs_timestamp"].isna() | (f["obs_timestamp"] <= f["prediction_timestamp"])).all()
