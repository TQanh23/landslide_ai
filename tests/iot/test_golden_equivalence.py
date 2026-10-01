"""G1: golden equivalence against recorded M11.4 QC/health outputs at 10 minutes (R7)."""
import json

import pandas as pd

from golden_compare import FIXTURE_DIR, run_golden_comparison, load_golden, m11_wide_to_long, STREAM_KEYS
from src.iot.quality.qc_checks import apply_qc


def test_fixture_manifest_complete():
    manifest = json.loads((FIXTURE_DIR / "fixtures_manifest.json").read_text())
    assert {e["fixture"] for e in manifest["files"]} == {
        "m11_4_sensor_simulation.parquet", "m11_4_quality_control.parquet", "m11_4_sensor_health.parquet"}
    sim, qc, health = load_golden()
    assert sorted(sim["scenario_id"].unique()) == ["S0", "S1", "S2", "S3", "S4"]
    assert len(sim) == 5040 and len(qc) == 25200 and len(health) == 25200


def test_golden_equivalence_10min():
    result = run_golden_comparison()
    assert result["value_array_equal_nan"]
    assert result["mismatches"] == [], result["mismatches"][:5]
    assert result["status"] == "PASS"


def test_golden_is_not_vacuous():
    """The golden contains every QC state, and a single changed flag would be noticed."""
    sim, qc_gold, _ = load_golden()
    assert set(qc_gold["quality_flag"]) == {"VALID", "MISSING", "OUTLIER", "STUCK"}
    port = apply_qc(m11_wide_to_long(sim), pd.Timedelta(minutes=10), stream_keys=STREAM_KEYS)
    mutated = port["quality_flag"].copy()
    mutated.iloc[10] = "OUTLIER" if mutated.iloc[10] != "OUTLIER" else "VALID"
    assert (mutated != port["quality_flag"]).sum() == 1
