"""Envelope stream -> decoded packets + quarantine (m12_5).

Every envelope ends in exactly one of the two outputs (conservation): it is never dropped silently.
Quarantine reasons: MALFORMED_ENVELOPE, BAD_HEX, BAD_LENGTH, BAD_VERSION, UNREGISTERED_NODE (from the parser),
DUPLICATE (same node, seq and payload received < 1 h after the kept copy; the earliest copy is kept) and
TIMESTAMP_COLLISION (a different packet of the same node with the same observation timestamp; the earliest
arrival is kept). Out-of-order arrival is not an error: packets are sorted by observation timestamp.
"""
from typing import Iterable, Tuple

import pandas as pd

from src.iot.ingestion.contract_v2 import check_tags
from src.iot.ingestion.lora_parser import PacketRejected, parse_lora_packet
from src.iot.ingestion.payload_v2 import SENSORS

DUPLICATE_WINDOW = pd.Timedelta(hours=1)
PACKET_COLUMNS = ["node_id", "node_code", "seq", "timestamp", "received_at", "timestamp_source", "gateway_id", "rssi",
                  "snr", "payload_hex", *SENSORS, "provenance", "transmission", "arrival_index"]
QUARANTINE_COLUMNS = ["arrival_index", "reason", "detail", "node_id", "seq", "received_at", "payload_hex"]
TS_UNIT = "us"


def _quarantine_row(i, reason, detail, envelope=None, rec=None):
    env = envelope if isinstance(envelope, dict) else {}
    rec = rec or {}
    return {"arrival_index": i, "reason": reason, "detail": detail, "node_id": rec.get("node_id"),
            "seq": rec.get("seq"), "received_at": str(env.get("received_at")), "payload_hex": env.get("payload_hex")}


def ingest_envelopes(envelopes: Iterable[dict], registry: dict, provenance: str, transmission: str,
                     contract: dict) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (packets, quarantine). packets: one row per accepted packet, sorted by (node_id, timestamp)."""
    check_tags(contract, provenance, transmission)
    recs, quarantine = [], []
    for i, env in enumerate(envelopes):
        try:
            rec = parse_lora_packet(env, registry, provenance, transmission)
        except PacketRejected as e:
            quarantine.append(_quarantine_row(i, e.reason, str(e), env))
            continue
        rec["arrival_index"] = i
        recs.append(rec)
    packets = pd.DataFrame(recs, columns=PACKET_COLUMNS)
    if len(packets):
        for c in ("timestamp", "received_at"):
            packets[c] = pd.to_datetime(packets[c], utc=True).dt.as_unit(TS_UNIT)
        packets = packets.sort_values(["received_at", "arrival_index"], kind="mergesort").reset_index(drop=True)
        drop = []
        # DUPLICATE: compare each copy with the last kept copy of the same (node, seq, payload).
        for _, idx in packets.groupby(["node_id", "seq", "payload_hex"], sort=False).indices.items():
            if len(idx) < 2:
                continue
            kept_at = packets.at[idx[0], "received_at"]
            for j in idx[1:]:
                if packets.at[j, "received_at"] - kept_at < DUPLICATE_WINDOW:
                    drop.append((j, "DUPLICATE", f"copy of arrival {int(packets.at[idx[0], 'arrival_index'])}"))
                else:
                    kept_at = packets.at[j, "received_at"]
        dup_rows = {j for j, _, _ in drop}
        # TIMESTAMP_COLLISION among the remaining packets.
        rest = packets.drop(index=list(dup_rows))
        first = rest.groupby(["node_id", "timestamp"], sort=False)["arrival_index"].transform("first")
        for j in rest.index[rest["arrival_index"] != first]:
            drop.append((j, "TIMESTAMP_COLLISION", f"same observation timestamp as arrival {int(first[j])}"))
        for j, reason, detail in drop:
            row = packets.loc[j]
            quarantine.append(_quarantine_row(int(row["arrival_index"]), reason, detail,
                                              {"received_at": row["received_at"].isoformat(),
                                               "payload_hex": row["payload_hex"]}, row.to_dict()))
        packets = packets.drop(index=[j for j, _, _ in drop])
        packets = packets.sort_values(["node_id", "timestamp"], kind="mergesort").reset_index(drop=True)
    q = pd.DataFrame(quarantine, columns=QUARANTINE_COLUMNS).sort_values("arrival_index", kind="mergesort")
    return packets, q.reset_index(drop=True)
