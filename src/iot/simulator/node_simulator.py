"""Simulates IoT nodes under physical geotechnical constraints."""
import pandas as pd
import numpy as np

def generate_simulated_node_stream(node_id: str, start_time: str, periods: int, freq: str = "10min") -> pd.DataFrame:
    timestamps = pd.date_range(start=start_time, periods=periods, freq=freq, tz="UTC")
    data = {
        "node_id": node_id,
        "timestamp": timestamps.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "temperature": 25.0 + 3.0 * np.sin(np.linspace(0, 3.14 * 2, periods)),
        "soil_moisture_20cm": 45.0 + np.random.normal(0, 0.5, periods),
        "soil_moisture_40cm": 50.0 + np.random.normal(0, 0.3, periods),
        "soil_moisture_60cm": 55.0 + np.random.normal(0, 0.2, periods),
        "pressure": 1013.25 + np.random.normal(0, 1.0, periods),
        "tilt": 0.5 + np.random.normal(0, 0.05, periods),
        "displacement": 0.0 + np.cumsum(np.maximum(0, np.random.normal(0.01, 0.02, periods))),
        "provenance": "SIMULATED_SENSOR"
    }
    return pd.DataFrame(data)
