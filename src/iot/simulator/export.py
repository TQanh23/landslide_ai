"""SimNode -> sensor contract v2 (m13_1): long table and gateway envelopes with payload v2.

Contract: config/sensor_contract_v2.yaml. provenance = SIMULATED_SENSOR, transmission = SIMULATED_REPLAY.
Channel map: soil X 20/40/60 cm -> soil_moisture_{d}cm, temperature, humidity, tilt -> rotation_x (the m12_7 tilt is
the Pukrongta 'Rotation X' axis), raindrop -> rain_raw. The other v2 sensors (rotation_y/z, acceleration, vibration)
are not simulated: absent from the long table, missing sentinels in the payload. A lost packet is a missing row value
in the long table and no envelope at all. Pure functions: no file I/O.
"""
import numpy as np
import pandas as pd

from src.iot.ingestion.payload_v2 import SENSORS, encode_payload_v2
from src.iot.simulator.params import PROV_SIM

TRANSMISSION = "SIMULATED_REPLAY"
GATEWAY_ID = "GW_SIM13"
SIMULATED_SENSORS = ("soil_moisture_20cm", "soil_moisture_40cm", "soil_moisture_60cm", "temperature", "humidity",
                     "rotation_x", "rain_raw")


def channels(node) -> dict:
    """{v2 sensor: float series of the node (NaN when lost)}."""
    return {"soil_moisture_20cm": node.X[:, 0], "soil_moisture_40cm": node.X[:, 1], "soil_moisture_60cm": node.X[:, 2],
            "temperature": node.temp, "humidity": node.rh, "rotation_x": node.tilt, "rain_raw": node.raindrop}


def to_long_v2(node, contract: dict, transmission: str = TRANSMISSION) -> pd.DataFrame:
    """One row per (node_id, sensor, timestamp), the contract unit, values not imputed (NaN kept)."""
    ch = channels(node)
    parts = []
    for s in SIMULATED_SENSORS:
        parts.append(pd.DataFrame({"node_id": node.node_id, "timestamp": node.index, "sensor": s,
                                   "value": np.asarray(ch[s], dtype=float), "unit": contract["sensors"][s]["unit"],
                                   "provenance": PROV_SIM, "transmission": transmission}))
    out = pd.concat(parts, ignore_index=True)
    return out.sort_values(["node_id", "sensor", "timestamp"], kind="mergesort").reset_index(drop=True)


def to_envelopes(node, node_code: int, gateway_id: str = GATEWAY_ID) -> list:
    """One envelope per received bin: received at the bin time, obs_age_s = 0 (NODE_AGE timestamp = bin time),
    seq = bin number mod 65536, rssi and snr unknown."""
    ch = channels(node)
    out = []
    for t in np.flatnonzero(~node.lost):
        vals = {s: float(ch[s][t]) if s in ch else np.nan for s in SENSORS}
        payload = encode_payload_v2(node_code, int(t) % 0x10000, vals, obs_age_s=0)
        out.append({"gateway_id": gateway_id, "received_at": f"{node.index[t]:%Y-%m-%dT%H:%M:%S}.000+00:00",
                    "rssi": None, "snr": None, "payload_hex": payload.hex()})
    return out


def sim_registry(nodes, first_code: int = 1) -> dict:
    """Node registry for a replay (same shape as config/iot_node_registry.yaml), every node SIMULATED_SENSOR."""
    return {first_code + k: {"node_id": nd.node_id, "provenance": PROV_SIM, "source": "src.iot.simulator (m13_1)"}
            for k, nd in enumerate(nodes)}
