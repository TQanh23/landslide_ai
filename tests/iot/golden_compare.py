"""Golden equivalence of the m12_1 port against the recorded M11.4 QC/health outputs (R7).

Categorical columns: exact equality. Numeric columns: np.array_equal(equal_nan=True).
No tolerance.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from src.iot.health.node_health import evaluate_node_health
from src.iot.quality.qc_checks import apply_qc
from src.iot.quality.nan_aware import numeric_equal

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "m11_golden"
SENSORS = ["soil_moisture", "temperature", "pressure", "ground_displacement", "tilt"]
KEYS = ["scenario_id", "sensor", "timestamp"]
STREAM_KEYS = ("scenario_id", "sensor")
SAMPLING_PERIOD = pd.Timedelta(minutes=10)


def load_golden(fixture_dir=FIXTURE_DIR):
    sim = pd.read_parquet(fixture_dir / "m11_4_sensor_simulation.parquet")
    qc = pd.read_parquet(fixture_dir / "m11_4_quality_control.parquet")
    health = pd.read_parquet(fixture_dir / "m11_4_sensor_health.parquet")
    return sim, qc, health


def m11_wide_to_long(sim: pd.DataFrame) -> pd.DataFrame:
    """M11 wide simulation -> handoff long format, tagged SIMULATED_SENSOR (deviation D5)."""
    long = sim.melt(id_vars=["node_id", "scenario_id", "timestamp"], value_vars=SENSORS,
                    var_name="sensor", value_name="value")
    long["timestamp"] = pd.to_datetime(long["timestamp"], utc=True)
    long["value"] = long["value"].astype(float)
    long["provenance"] = "SIMULATED_SENSOR"
    return long


def _sorted(df):
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df.sort_values(KEYS, kind="mergesort").reset_index(drop=True)


def _mismatch_report(column, mask, port, gold, port_col, gold_col):
    rows = []
    if mask.any():
        bad = pd.DataFrame({
            "scenario_id": gold["scenario_id"], "sensor": gold["sensor"], "timestamp": gold["timestamp"],
            "m11": gold[gold_col], "port": port[port_col],
        })[mask]
        for sid, g in bad.groupby("scenario_id"):
            rows.append({"column": column, "scenario_id": sid, "n_rows": int(len(g)),
                         "first_5": g.head(5).astype(str).to_dict("records")})
    return rows


def run_golden_comparison(fixture_dir=FIXTURE_DIR, sampling_period=SAMPLING_PERIOD):
    sim, qc_gold, h_gold = load_golden(fixture_dir)
    long = m11_wide_to_long(sim)
    qc_port = apply_qc(long, sampling_period, stream_keys=STREAM_KEYS)
    h_port = evaluate_node_health(qc_port, sampling_period, stream_keys=STREAM_KEYS)

    qc_port, h_port = _sorted(qc_port), _sorted(h_port)
    qc_gold, h_gold = _sorted(qc_gold), _sorted(h_gold)

    result = {"rows_qc": len(qc_gold), "rows_health": len(h_gold), "mismatches": []}
    for name, port, gold in [("qc", qc_port, qc_gold), ("health", h_port, h_gold)]:
        if len(port) != len(gold):
            result["mismatches"].append({"column": f"{name}:row_count", "n_rows": abs(len(port) - len(gold))})
            continue
        for k in KEYS:
            mask = (port[k].to_numpy() != gold[k].to_numpy())
            result["mismatches"] += _mismatch_report(f"{name}:{k}", mask, port, gold, k, k)

    cat_cols = [("quality_flag", qc_port, qc_gold, "quality_flag"),
                ("quality_reason", qc_port, qc_gold, "quality_reason"),
                ("health_state", h_port, h_gold, "health_state")]
    for col, port, gold, gcol in cat_cols:
        p = port[col].to_numpy(dtype=object)
        g = gold[gcol].to_numpy(dtype=object)
        mask = ~np.array([a == b for a, b in zip(p, g)], dtype=bool)
        result["mismatches"] += _mismatch_report(col, mask, port, gold, col, gcol)

    p = qc_port["value"].to_numpy(dtype=float)
    g = qc_gold["raw_value"].to_numpy(dtype=float)
    result["value_array_equal_nan"] = numeric_equal(p, g)
    if not result["value_array_equal_nan"]:
        mask = ~((p == g) | (np.isnan(p) & np.isnan(g)))
        result["mismatches"] += _mismatch_report("value", mask, qc_port, qc_gold, "value", "raw_value")

    result["n_mismatch_rows"] = int(sum(m.get("n_rows", 0) for m in result["mismatches"]))
    result["status"] = "PASS" if result["n_mismatch_rows"] == 0 and result["value_array_equal_nan"] else "FAIL"
    return result
