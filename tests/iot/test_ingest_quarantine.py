"""m12_6: envelope parsing, quarantine reasons and conservation (src/iot/ingestion/)."""
import math

import pandas as pd
import pytest

from src.iot.ingestion.contract_v2 import load_contract
from src.iot.ingestion.ingest import ingest_envelopes
from src.iot.ingestion.lora_parser import PacketRejected, parse_lora_packet
from src.iot.ingestion.payload_v2 import SENSORS, encode_payload_v2

CONTRACT = load_contract()
REGISTRY = {1: {"node_id": "SIM_A", "provenance": "SIMULATED_SENSOR"},
            2: {"node_id": "SIM_B", "provenance": "SIMULATED_SENSOR"},
            9: {"node_id": "LAB_X", "provenance": "PHYSICAL_SENSOR_LAB"}}
TAGS = ("SIMULATED_SENSOR", "SIMULATED_REPLAY")
T0 = pd.Timestamp("2026-01-01T00:00:00Z")


def env(node=1, seq=0, minutes=0.0, age=None, **override):
    vals = {s: 10.0 for s in SENSORS}
    e = {"gateway_id": "GW", "received_at": (T0 + pd.Timedelta(minutes=minutes)).isoformat(), "rssi": -80, "snr": 7.5,
         "payload_hex": encode_payload_v2(node, seq, vals, age).hex()}
    e.update(override)
    return e


def ingest(envs):
    return ingest_envelopes(envs, REGISTRY, *TAGS, CONTRACT)


def test_parse_timestamp_sources():
    r = parse_lora_packet(env(age=90), REGISTRY, *TAGS)
    assert r["timestamp_source"] == "NODE_AGE" and r["timestamp"] == T0 - pd.Timedelta(seconds=90)
    r = parse_lora_packet(env(), REGISTRY, *TAGS)
    assert r["timestamp_source"] == "GATEWAY_RECEIVE" and r["timestamp"] == T0
    assert r["provenance"] == "SIMULATED_SENSOR" and r["transmission"] == "SIMULATED_REPLAY"
    r = parse_lora_packet(env(rssi=None, snr=None), REGISTRY, *TAGS)
    assert math.isnan(r["rssi"]) and math.isnan(r["snr"])


@pytest.mark.parametrize("bad, reason", [
    ({"gateway_id": "GW"}, "MALFORMED_ENVELOPE"),
    ("not a dict", "MALFORMED_ENVELOPE"),
    (dict(received_at="2026-01-01 00:00:00"), "MALFORMED_ENVELOPE"),  # no UTC offset
    (dict(received_at="yesterday"), "MALFORMED_ENVELOPE"),
    (dict(payload_hex="zz"), "BAD_HEX"),
    (dict(payload_hex="02" * 31), "BAD_LENGTH"),
    (dict(payload_hex="03" + "00" * 31), "BAD_VERSION"),
])
def test_parser_reasons(bad, reason):
    e = bad if not isinstance(bad, dict) or "gateway_id" in bad else env(**bad)
    with pytest.raises(PacketRejected) as err:
        parse_lora_packet(e, REGISTRY, *TAGS)
    assert err.value.reason == reason


def test_unregistered_and_wrong_provenance():
    with pytest.raises(PacketRejected) as err:
        parse_lora_packet(env(node=5), REGISTRY, *TAGS)
    assert err.value.reason == "UNREGISTERED_NODE"
    with pytest.raises(PacketRejected) as err:
        parse_lora_packet(env(node=9), REGISTRY, *TAGS)  # lab node in a simulated stream
    assert err.value.reason == "UNREGISTERED_NODE"


def test_duplicates_collisions_and_conservation():
    envs = [
        env(seq=1, minutes=0),
        env(seq=1, minutes=0.5),               # copy received 30 s later -> DUPLICATE
        env(seq=2, minutes=10),
        env(seq=3, minutes=10),                # same observation time, different packet -> TIMESTAMP_COLLISION
        env(seq=1, minutes=120),               # same seq+payload but > 1 h later -> kept (counter wrap)
        env(node=2, seq=1, minutes=0),         # other node, same seq -> kept
        env(payload_hex="zz"),                 # BAD_HEX
    ]
    packets, q = ingest(envs)
    assert len(packets) + len(q) == len(envs)
    assert sorted(q["reason"]) == ["BAD_HEX", "DUPLICATE", "TIMESTAMP_COLLISION"]
    assert q.set_index("reason").loc["DUPLICATE", "arrival_index"] == 1
    assert q.set_index("reason").loc["TIMESTAMP_COLLISION", "arrival_index"] == 3
    assert sorted(packets["arrival_index"]) == [0, 2, 4, 5]


def test_out_of_order_arrival_is_sorted_not_quarantined():
    envs = [env(seq=3, minutes=20), env(seq=1, minutes=0), env(seq=2, minutes=10)]
    packets, q = ingest(envs)
    assert len(q) == 0
    assert list(packets["seq"]) == [1, 2, 3]
    assert packets["timestamp"].is_monotonic_increasing


def test_undeclared_tags_raise():
    with pytest.raises(ValueError):
        ingest_envelopes([env()], REGISTRY, "PHYSICAL_SENSOR", "RADIO", CONTRACT)  # pre-v2 tag
    with pytest.raises(ValueError):
        ingest_envelopes([env()], REGISTRY, "SIMULATED_SENSOR", "SIMULATED", CONTRACT)
