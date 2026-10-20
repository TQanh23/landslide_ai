"""Gateway envelope -> one decoded packet record (m12_6; replaces the pre-M12 stub).

Envelope (one JSON object per line): gateway_id, received_at (ISO-8601 with UTC offset), rssi, snr, payload_hex.
Payload: payload v2 (src/iot/ingestion/payload_v2.py). Provenance is declared by the caller and must match the
node registry (config/iot_node_registry.yaml); it is never read from the packet. Pure function: no file I/O.
"""
import math
from typing import Any, Dict

import pandas as pd

from src.iot.ingestion.payload_v2 import SENSORS, PayloadError, decode_payload_v2

ENVELOPE_FIELDS = ("gateway_id", "received_at", "rssi", "snr", "payload_hex")


class PacketRejected(ValueError):
    """Envelope cannot be ingested. `reason` is the quarantine reason code."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason


def _float_or_nan(v):
    if v is None:
        return math.nan
    try:
        return float(v)
    except (TypeError, ValueError):
        raise PacketRejected("MALFORMED_ENVELOPE", f"non-numeric radio metadata {v!r}")


def parse_lora_packet(envelope: Dict[str, Any], registry: dict, provenance: str, transmission: str) -> Dict[str, Any]:
    """Decode one envelope. Raises PacketRejected with a reason code instead of dropping it.

    Observation timestamp (UTC): received_at - obs_age_s when the node reports the sample age
    (timestamp_source NODE_AGE), else received_at (GATEWAY_RECEIVE).
    """
    if not isinstance(envelope, dict) or any(k not in envelope for k in ENVELOPE_FIELDS):
        raise PacketRejected("MALFORMED_ENVELOPE", "missing envelope fields")
    try:
        received_at = pd.Timestamp(envelope["received_at"])
    except (TypeError, ValueError):
        raise PacketRejected("MALFORMED_ENVELOPE", f"received_at {envelope['received_at']!r}")
    if received_at is pd.NaT or received_at.tzinfo is None:
        raise PacketRejected("MALFORMED_ENVELOPE", "received_at must carry a UTC offset")
    received_at = received_at.tz_convert("UTC")
    hex_str = envelope["payload_hex"]
    try:
        payload = bytes.fromhex(hex_str)
    except (TypeError, ValueError):
        raise PacketRejected("BAD_HEX", f"payload_hex {hex_str!r}")
    try:
        d = decode_payload_v2(payload)
    except PayloadError as e:
        raise PacketRejected(e.reason, str(e))
    node = registry.get(d["node_code"])
    if node is None:
        raise PacketRejected("UNREGISTERED_NODE", f"node_code {d['node_code']} not in registry")
    if node["provenance"] != provenance:
        raise PacketRejected("UNREGISTERED_NODE",
                             f"node_code {d['node_code']} is registered as {node['provenance']}, not {provenance}")
    if d["obs_age_s"] is None:
        ts, source = received_at, "GATEWAY_RECEIVE"
    else:
        ts, source = received_at - pd.Timedelta(seconds=d["obs_age_s"]), "NODE_AGE"
    rec = {
        "node_id": node["node_id"],
        "node_code": d["node_code"],
        "seq": d["seq"],
        "timestamp": ts,
        "received_at": received_at,
        "timestamp_source": source,
        "gateway_id": str(envelope["gateway_id"]),
        "rssi": _float_or_nan(envelope["rssi"]),
        "snr": _float_or_nan(envelope["snr"]),
        "payload_hex": hex_str.lower(),
    }
    rec.update({s: d[s] for s in SENSORS})
    rec["provenance"] = provenance
    rec["transmission"] = transmission
    return rec
