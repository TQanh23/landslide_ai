"""Parses LoRaWAN hex/JSON telemetry packets."""
from typing import Dict, Any

def parse_lora_packet(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "node_id": payload.get("device_id", "Node1"),
        "timestamp": payload.get("time"),
        "provenance": "PHYSICAL_SENSOR",
        "values": payload.get("decoded_payload", {})
    }
