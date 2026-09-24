"""Sensor schema validation against M11 specifications."""
from typing import Dict, Any

REQUIRED_FIELDS = ["node_id", "timestamp", "sensor", "value", "unit", "provenance"]
VALID_PROVENANCES = ["PHYSICAL_SENSOR", "SIMULATED_SENSOR", "HISTORICAL_REMOTE_SENSING", "HISTORICAL_EVENT"]

def validate_sensor_reading(reading: Dict[str, Any]) -> bool:
    for field in REQUIRED_FIELDS:
        if field not in reading:
            return False
    if reading["provenance"] not in VALID_PROVENANCES:
        return False
    return True
