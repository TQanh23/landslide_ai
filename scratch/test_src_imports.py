import sys
import os

# Add repo root to path
sys.path.insert(0, os.path.abspath('.'))

def test_imports():
    print("Testing modular src package imports...")
    
    # Common
    from src.common.io.data_loader import verify_sha256, load_dataset
    from src.common.validation.schema_validator import validate_sensor_reading
    from src.common.provenance.tracker import ProvenanceTag, tag_dataframe
    from src.common.spatial.geo_utils import haversine_distance_km
    from src.common.temporal.time_utils import to_utc_iso, is_strictly_pre_event
    print("  src.common: PASS")
    
    # LSA
    from src.lsa.preprocessing.clean import clean_lsa_features
    from src.lsa.features.spatial_features import load_feature_schema
    from src.lsa.model.frozen_loader import load_frozen_lsa, load_lsa_manifest
    from src.lsa.prediction.predict import predict_susceptibility
    from src.lsa.explainability.shap_explainer import load_precomputed_shap
    print("  src.lsa: PASS")
    
    # Temporal
    from src.temporal.audit.temporal_audit import check_zero_lookahead
    from src.temporal.windows.event_window import extract_pre_event_window
    from src.temporal.features.lag_features import compute_antecedent_rainfall
    from src.temporal.controls.controls import temporal_shuffled_control
    from src.temporal.model.temporal_model import BaseTemporalTriggerModel
    from src.temporal.evaluation.metrics import compute_temporal_metrics
    print("  src.temporal: PASS")
    
    # IoT
    from src.iot.simulator.node_simulator import generate_simulated_node_stream
    from src.iot.ingestion.lora_parser import parse_lora_packet
    from src.iot.preprocessing.sensor_cleaning import compute_dynamic_magnitude
    from src.iot.quality.qc_checks import check_stuck_sensor
    from src.iot.health.node_health import evaluate_node_health
    print("  src.iot: PASS")
    
    # Fusion
    from src.fusion.spatial_temporal.matrix_fusion import fuse_spatial_temporal
    from src.fusion.risk.risk_scorer import calculate_composite_risk
    from src.fusion.warning.trigger_logic import determine_warning_level
    print("  src.fusion: PASS")
    
    # Dashboard
    # m16_2: app.py is now the Streamlit entry point (runs on import); check the pure data module instead
    from src.dashboard.data import pack_dir, verify
    assert len(verify(str(pack_dir()))) == 13, "m16_1 pack SHA256 check failed"
    print("  src.dashboard: PASS")
    
    # Functional check: models/lsa/v1 manifest integrity (legacy daily model, not LSA)
    manifest = load_lsa_manifest()
    assert manifest.get("model_version") == "1.0.0", "Manifest version mismatch!"
    assert manifest.get("freeze_milestone") == "M9", "Manifest milestone mismatch!"
    print(f"  models/lsa/v1 manifest integrity (legacy daily model, not LSA): PASS (Version {manifest['model_version']}, Milestone {manifest['freeze_milestone']})")
    
    # Functional check: test simulated IoT generator (m13_1: contract v2 long table, deviation D9)
    from src.iot.ingestion.contract_v2 import load_contract, validate_long_v2
    stream = generate_simulated_node_stream("Node_Sim_01", "2026-09-24T00:00:00Z", periods=6)
    assert stream["timestamp"].nunique() == 6
    assert "rotation_x" in set(stream["sensor"])
    assert not {"pressure", "displacement"} & set(stream["sensor"])
    assert stream["provenance"].iloc[0] == "SIMULATED_SENSOR"
    validate_long_v2(stream, load_contract())
    print("  IoT Synthetic Stream generator check: PASS")
    
    # Functional check: test fusion logic
    alert = fuse_spatial_temporal("High", "High")
    assert alert == "DANGER"
    risk = calculate_composite_risk(0.9, 0.85)
    lvl = determine_warning_level(risk)
    assert lvl == "DANGER"
    print("  Fusion & Warning Logic check: PASS")
    
    print("\nALL SRC MODULE IMPORT & FUNCTIONAL TESTS PASSED!")

if __name__ == '__main__':
    test_imports()
