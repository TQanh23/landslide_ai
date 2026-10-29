"""Temporal class of a node per 10-min bin (m15_1, artifacts/decisions/m15_1_plan.md section 1).

Input: qc_health of run_pipeline (m12_6), i.e. values after ingest, QC and evaluate_node_health; health is read from
it, never recomputed here. W1 (60 cm soil moisture) and W3 (tilt) of src/temporal/warning/detectors.py run on the
pipeline values of soil_moisture_60cm and rotation_x over the full window; a bin without a pipeline row is MISSING.
  health_ok: both channels present (not NaN) and health_state VALID;
  temporal class: UNKNOWN if not health_ok, else High if W3 is on, Medium if W1 is on, else Low.
Thresholds (W1 rho, W3 tau) are passed in (config/simulator_v1.yaml, m12_14 VAL); they are not chosen here.
Experimental prototype: a detector output on a simulated or replayed node, not a warning to anyone.
"""
import numpy as np
import pandas as pd

from src.temporal.warning.detectors import w1_relative, w3_tilt

MOISTURE_SENSOR, TILT_SENSOR = "soil_moisture_60cm", "rotation_x"
MISSING_ROW = "MISSING"  # health/flag of a bin with no pipeline row


def node_temporal_states(qc_health: pd.DataFrame, node_id: str, index: pd.DatetimeIndex, w1_rho: float,
                         w3_tau: float) -> pd.DataFrame:
    """One row per bin of index for node_id: values, QC flag and health of both channels, W1/W3 score and alarm,
    health_ok and temporal_class."""
    g = qc_health[(qc_health["node_id"] == node_id) & qc_health["sensor"].isin([MOISTURE_SENSOR, TILT_SENSOR])]
    if g.duplicated(["sensor", "timestamp"]).any():
        raise ValueError(f"{node_id}: more than one qc_health row per sensor and bin")
    out = pd.DataFrame({"node_id": node_id, "timestamp": index})
    for s, tag in ((MOISTURE_SENSOR, "60"), (TILT_SENSOR, "tilt")):
        w = g[g["sensor"] == s].set_index("timestamp").reindex(index)
        out[f"value_{tag}"] = w["value"].to_numpy(dtype=float)
        out[f"quality_flag_{tag}"] = w["quality_flag"].astype(object).where(w["quality_flag"].notna(), MISSING_ROW).to_numpy()
        out[f"health_{tag}"] = w["health_state"].astype(object).where(w["health_state"].notna(), MISSING_ROW).to_numpy()
    out["w1_score"], out["w1_alarm"] = w1_relative(out["value_60"].to_numpy(), w1_rho)
    out["w3_score"], out["w3_alarm"] = w3_tilt(out["value_tilt"].to_numpy(), w3_tau)
    ok = ((out["health_60"] == "VALID") & (out["health_tilt"] == "VALID")
          & out["value_60"].notna() & out["value_tilt"].notna()).to_numpy()
    out["health_ok"] = ok
    cls = np.where(out["w3_alarm"], "High", np.where(out["w1_alarm"], "Medium", "Low")).astype(object)
    cls[~ok] = "UNKNOWN"
    out["temporal_class"] = cls
    return out
