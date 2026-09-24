import os

modules = {}

# --- common ---
modules['src/__init__.py'] = '"""Landslide AI: IoT-enabled Spatio-Temporal LEWS Core Package."""\n__version__ = "1.0.0-rc1"\n'

modules['src/common/__init__.py'] = '"""Common utilities across all LEWS modules."""\n'

modules['src/common/io/__init__.py'] = '"""I/O and caching utilities."""\nfrom .data_loader import load_dataset, verify_sha256\n'
modules['src/common/io/data_loader.py'] = '''"""Dataset loading and verification utilities."""
import os
import hashlib
import pandas as pd

def verify_sha256(filepath: str, expected_hash: str) -> bool:
    if not os.path.exists(filepath):
        return False
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().lower() == expected_hash.lower()

def load_dataset(filepath: str, expected_hash: str = None) -> pd.DataFrame:
    if expected_hash and not verify_sha256(filepath, expected_hash):
        raise ValueError(f"Integrity check failed for {filepath}")
    if filepath.endswith(".parquet"):
        return pd.read_parquet(filepath)
    elif filepath.endswith(".csv"):
        return pd.read_csv(filepath)
    else:
        raise ValueError(f"Unsupported format: {filepath}")
'''

modules['src/common/validation/__init__.py'] = '"""Validation interfaces."""\nfrom .schema_validator import validate_sensor_reading\n'
modules['src/common/validation/schema_validator.py'] = '''"""Sensor schema validation against M11 specifications."""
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
'''

modules['src/common/provenance/__init__.py'] = '"""Provenance tracking."""\nfrom .tracker import ProvenanceTag, tag_dataframe\n'
modules['src/common/provenance/tracker.py'] = '''"""Provenance labeling for LEWS datasets."""
from enum import Enum
import pandas as pd

class ProvenanceTag(str, Enum):
    PHYSICAL_SENSOR = "PHYSICAL_SENSOR"
    SIMULATED_SENSOR = "SIMULATED_SENSOR"
    HISTORICAL_REMOTE_SENSING = "HISTORICAL_REMOTE_SENSING"
    HISTORICAL_EVENT = "HISTORICAL_EVENT"

def tag_dataframe(df: pd.DataFrame, tag: ProvenanceTag) -> pd.DataFrame:
    df = df.copy()
    df["provenance"] = tag.value
    return df
'''

modules['src/common/spatial/__init__.py'] = '"""Spatial coordinate utilities."""\nfrom .geo_utils import haversine_distance_km\n'
modules['src/common/spatial/geo_utils.py'] = '''"""Spatial calculations."""
import math

def haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c
'''

modules['src/common/temporal/__init__.py'] = '"""Temporal utility functions."""\nfrom .time_utils import to_utc_iso, is_strictly_pre_event\n'
modules['src/common/temporal/time_utils.py'] = '''"""Time manipulation and zero-lookahead checking."""
import pandas as pd

def to_utc_iso(dt) -> str:
    ts = pd.to_datetime(dt, utc=True)
    return ts.isoformat()

def is_strictly_pre_event(obs_time, event_time) -> bool:
    t_obs = pd.to_datetime(obs_time, utc=True)
    t_evt = pd.to_datetime(event_time, utc=True)
    return t_obs < t_evt
'''

# --- lsa ---
modules['src/lsa/__init__.py'] = '"""LSA v1.0: Frozen Spatial Susceptibility Assessment Module."""\n'
modules['src/lsa/preprocessing/__init__.py'] = '"""LSA data cleaning and imputation."""\n'
modules['src/lsa/preprocessing/clean.py'] = '''"""Data preprocessing adhering to M5 frozen pipeline."""
import pandas as pd
import numpy as np

def clean_lsa_features(df: pd.DataFrame, feature_cols: list) -> pd.DataFrame:
    df = df.copy()
    for col in feature_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df
'''

modules['src/lsa/features/__init__.py'] = '"""Feature group definitions for LSA."""\n'
modules['src/lsa/features/spatial_features.py'] = '''"""LSA feature schemas."""
import json
import os

def load_feature_schema(schema_path: str = "artifacts/schemas/feature_schema.json") -> dict:
    if os.path.exists(schema_path):
        with open(schema_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}
'''

modules['src/lsa/model/__init__.py'] = '"""Frozen LSA v1.0 model loading."""\nfrom .frozen_loader import load_frozen_lsa\n'
modules['src/lsa/model/frozen_loader.py'] = '''"""Loader for frozen LSA v1.0 models."""
import os
import joblib
import json

def load_frozen_lsa(model_name: str = "extra_trees", models_dir: str = "models/lsa/v1"):
    model_path = os.path.join(models_dir, f"{model_name}.joblib")
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"Frozen model not found: {model_path}")
    return joblib.load(model_path)

def load_lsa_manifest(models_dir: str = "models/lsa/v1") -> dict:
    manifest_path = os.path.join(models_dir, "lsa_v1_manifest.json")
    if os.path.exists(manifest_path):
        with open(manifest_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}
'''

modules['src/lsa/prediction/__init__.py'] = '"""Inference for spatial susceptibility."""\nfrom .predict import predict_susceptibility\n'
modules['src/lsa/prediction/predict.py'] = '''"""Susceptibility probability prediction."""
import numpy as np
import pandas as pd
from ..model.frozen_loader import load_frozen_lsa

def predict_susceptibility(X: pd.DataFrame, model_name: str = "extra_trees") -> np.ndarray:
    model = load_frozen_lsa(model_name)
    if hasattr(model, "predict_proba"):
        return model.predict_proba(X)[:, 1]
    return model.predict(X)
'''

modules['src/lsa/explainability/__init__.py'] = '"""SHAP explainability for LSA."""\n'
modules['src/lsa/explainability/shap_explainer.py'] = '''"""Inspection of precomputed SHAP values."""
import os
import numpy as np

def load_precomputed_shap(shap_file: str = "results/lsa/explainability/shap_values_extratrees_test.npz"):
    if os.path.exists(shap_file):
        return np.load(shap_file, allow_pickle=True)
    return None
'''

# --- temporal ---
modules['src/temporal/__init__.py'] = '"""Temporal Early Warning System (EWS) Module."""\n'
modules['src/temporal/audit/__init__.py'] = '"""Temporal integrity and zero lookahead audit."""\n'
modules['src/temporal/audit/temporal_audit.py'] = '''"""Zero Lookahead Leakage verification."""
import pandas as pd

def check_zero_lookahead(df: pd.DataFrame, time_col: str, event_time_col: str) -> bool:
    violators = df[pd.to_datetime(df[time_col]) >= pd.to_datetime(df[event_time_col])]
    return len(violators) == 0
'''

modules['src/temporal/windows/__init__.py'] = '"""Event-aligned rolling window generator."""\n'
modules['src/temporal/windows/event_window.py'] = '''"""Rolling window slicing."""
import pandas as pd

def extract_pre_event_window(df: pd.DataFrame, event_time, window_hours: int = 72) -> pd.DataFrame:
    t_end = pd.to_datetime(event_time, utc=True)
    t_start = t_end - pd.Timedelta(hours=window_hours)
    df = df.copy()
    df["dt"] = pd.to_datetime(df["timestamp"], utc=True)
    return df[(df["dt"] >= t_start) & (df["dt"] < t_end)]
'''

modules['src/temporal/features/__init__.py'] = '"""Lagged meteorological and sensor features."""\n'
modules['src/temporal/features/lag_features.py'] = '''"""Lagged feature construction for time-series trigger."""
import pandas as pd

def compute_antecedent_rainfall(rainfall_series: pd.Series, window_days: int) -> pd.Series:
    return rainfall_series.rolling(window=f"{window_days}D").sum()
'''

modules['src/temporal/controls/__init__.py'] = '"""Temporal and spatial control baselines."""\n'
modules['src/temporal/controls/controls.py'] = '''"""Negative sampling and control baselines."""
import numpy as np
import pandas as pd

def temporal_shuffled_control(series: pd.Series, seed: int = 42) -> pd.Series:
    rng = np.random.RandomState(seed)
    shuffled = series.values.copy()
    rng.shuffle(shuffled)
    return pd.Series(shuffled, index=series.index)
'''

modules['src/temporal/model/__init__.py'] = '"""Temporal trigger models."""\n'
modules['src/temporal/model/temporal_model.py'] = '''"""Temporal trigger model abstract interface."""
from abc import ABC, abstractmethod
import pandas as pd
import numpy as np

class BaseTemporalTriggerModel(ABC):
    @abstractmethod
    def fit(self, X: pd.DataFrame, y: pd.Series):
        pass

    @abstractmethod
    def predict_trigger_probability(self, X: pd.DataFrame) -> np.ndarray:
        pass
'''

modules['src/temporal/evaluation/__init__.py'] = '"""Temporal evaluation metrics."""\n'
modules['src/temporal/evaluation/metrics.py'] = '''"""Temporal EWS metrics: Lead time, FAR, POD."""
from typing import Dict

def compute_temporal_metrics(y_true, y_pred, lead_time_hours=None) -> Dict[str, float]:
    from sklearn.metrics import precision_score, recall_score, f1_score
    return {
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall_pod": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0))
    }
'''

# --- iot ---
modules['src/iot/__init__.py'] = '"""IoT Ingestion, Simulation and Quality Control Module."""\n'
modules['src/iot/simulator/__init__.py'] = '"""Synthetic 10-minute node simulator."""\n'
modules['src/iot/simulator/node_simulator.py'] = '''"""Simulates IoT nodes under physical geotechnical constraints."""
import pandas as pd
import numpy as np

def generate_simulated_node_stream(node_id: str, start_time: str, periods: int, freq: str = "10T") -> pd.DataFrame:
    timestamps = pd.date_range(start=start_time, periods=periods, freq=freq, tz="UTC")
    data = {
        "node_id": node_id,
        "timestamp": timestamps.isoformat(),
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
'''

modules['src/iot/ingestion/__init__.py'] = '"""Ingestion for physical LoRaWAN packets."""\n'
modules['src/iot/ingestion/lora_parser.py'] = '''"""Parses LoRaWAN hex/JSON telemetry packets."""
from typing import Dict, Any

def parse_lora_packet(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "node_id": payload.get("device_id", "Node1"),
        "timestamp": payload.get("time"),
        "provenance": "PHYSICAL_SENSOR",
        "values": payload.get("decoded_payload", {})
    }
'''

modules['src/iot/preprocessing/__init__.py'] = '"""IoT sensor cleaning and resampling."""\n'
modules['src/iot/preprocessing/sensor_cleaning.py'] = '''"""IoT signal cleaning and dynamic acceleration computation."""
import numpy as np
import pandas as pd

def compute_dynamic_magnitude(ax, ay, az):
    return np.sqrt(ax**2 + ay**2 + az**2)
'''

modules['src/iot/quality/__init__.py'] = '"""Quality control: Range checks and stuck sensor detection."""\n'
modules['src/iot/quality/qc_checks.py'] = '''"""Sensor QC validation."""
import numpy as np
import pandas as pd

def check_stuck_sensor(series: pd.Series, threshold_stdev: float = 1e-4) -> bool:
    clean = series.dropna()
    if len(clean) < 10:
        return False
    return float(clean.std()) < threshold_stdev
'''

modules['src/iot/health/__init__.py'] = '"""Node telemetry health monitoring."""\n'
modules['src/iot/health/node_health.py'] = '''"""Health check for hardware prototype node."""
from typing import Dict, Any

def evaluate_node_health(last_packet_age_minutes: float, battery_volts: float) -> Dict[str, Any]:
    status = "HEALTHY"
    if last_packet_age_minutes > 30.0:
        status = "OFFLINE"
    elif battery_volts < 3.3:
        status = "LOW_BATTERY"
    return {"status": status, "age_minutes": last_packet_age_minutes, "battery": battery_volts}
'''

# --- fusion ---
modules['src/fusion/__init__.py'] = '"""Spatio-Temporal Fusion & Early Warning Engine Module."""\n'
modules['src/fusion/spatial_temporal/__init__.py'] = '"""Fusion matrix."""\n'
modules['src/fusion/spatial_temporal/matrix_fusion.py'] = '''"""Combines spatial susceptibility and temporal triggering."""
def fuse_spatial_temporal(spatial_class: str, temporal_risk_class: str) -> str:
    matrix = {
        ("Low", "Low"): "NORMAL",
        ("Low", "Medium"): "ADVISORY",
        ("Low", "High"): "WATCH",
        ("Medium", "Low"): "ADVISORY",
        ("Medium", "Medium"): "WATCH",
        ("Medium", "High"): "WARNING",
        ("High", "Low"): "WATCH",
        ("High", "Medium"): "WARNING",
        ("High", "High"): "DANGER",
        ("VeryHigh", "Low"): "WATCH",
        ("VeryHigh", "Medium"): "WARNING",
        ("VeryHigh", "High"): "DANGER",
    }
    return matrix.get((spatial_class, temporal_risk_class), "NORMAL")
'''

modules['src/fusion/risk/__init__.py'] = '"""Continuous composite risk scoring."""\n'
modules['src/fusion/risk/risk_scorer.py'] = '''"""Calculates integrated hazard risk score [0, 1]."""
def calculate_composite_risk(susceptibility_prob: float, trigger_prob: float, w_spatial: float = 0.4, w_temporal: float = 0.6) -> float:
    return float(w_spatial * susceptibility_prob + w_temporal * trigger_prob)
'''

modules['src/fusion/warning/__init__.py'] = '"""Warning level engine."""\n'
modules['src/fusion/warning/trigger_logic.py'] = '''"""Warning engine alert state machine."""
def determine_warning_level(composite_risk: float) -> str:
    if composite_risk >= 0.8:
        return "DANGER"
    elif composite_risk >= 0.6:
        return "WARNING"
    elif composite_risk >= 0.4:
        return "WATCH"
    elif composite_risk >= 0.2:
        return "ADVISORY"
    else:
        return "NORMAL"
'''

# --- dashboard ---
modules['src/dashboard/__init__.py'] = '"""Dashboard and API backend."""\n'
modules['src/dashboard/app.py'] = '''"""Dashboard service endpoints (FastAPI prototype)."""
def get_system_status():
    return {
        "status": "OPERATIONAL",
        "lsa_status": "FROZEN_v1.0",
        "ews_mode": "RESEARCH_PROTOTYPE",
        "active_nodes": 1
    }
'''

for filepath, content in modules.items():
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)

print(f"Created {len(modules)} modular Python packages in src/")
