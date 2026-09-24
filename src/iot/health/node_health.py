"""Health check for hardware prototype node."""
from typing import Dict, Any

def evaluate_node_health(last_packet_age_minutes: float, battery_volts: float) -> Dict[str, Any]:
    status = "HEALTHY"
    if last_packet_age_minutes > 30.0:
        status = "OFFLINE"
    elif battery_volts < 3.3:
        status = "LOW_BATTERY"
    return {"status": status, "age_minutes": last_packet_age_minutes, "battery": battery_volts}
