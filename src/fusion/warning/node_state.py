"""Temporal class of a node per 10-min bin (m15_1, artifacts/decisions/m15_1_plan.md section 1; m15_2 section 3).

Input: qc_health of run_pipeline (m12_6), i.e. values after ingest, QC and evaluate_node_health; health is read from
it, never recomputed here. W1 (60 cm soil moisture) and W3 (tilt) of src/temporal/warning/detectors.py run on the
pipeline values of soil_moisture_60cm and rotation_x over the full window; a bin without a pipeline row is MISSING.
  health_ok: both channels present (not NaN) and health_state VALID;
  temporal class: UNKNOWN if not health_ok, else High if W3 is on, Medium if W1 is on, else Low.
m15_2: with rain_mm (mm per bin of index, a series of its own: the node has no rain channel in mm) and wsr
({kappa, r_mm[, rain_provenance]}), WSR runs on the same 60 cm values and rain_72h, wsr_score, wsr_alarm, rain_ok
(R72 finite), rain_provenance are added; W1 is still computed. moisture_rule "wsr": Medium is WSR on (W1 only a
descriptive column) and health_ok also needs rain_ok. The default ("w1", no rain) is the m15_1 result, value for value.
Thresholds (W1 rho, W3 tau, WSR kappa and r) are passed in; they are not chosen here.
Experimental prototype: a detector output on a simulated or replayed node, not a warning to anyone.
"""
import numpy as np
import pandas as pd

from src.temporal.warning.detectors import rain_sum, w1_relative, w3_tilt
from src.temporal.warning.detectors import wsr as wsr_rule

MOISTURE_SENSOR, TILT_SENSOR = "soil_moisture_60cm", "rotation_x"
MISSING_ROW = "MISSING"  # health/flag of a bin with no pipeline row
MOISTURE_RULES = ("w1", "wsr")
RAIN_PROVENANCE = "HISTORICAL_REMOTE_SENSING"  # GPM, the only rain series used so far (m15_2 section 2)


def node_temporal_states(qc_health: pd.DataFrame, node_id: str, index: pd.DatetimeIndex, w1_rho: float,
                         w3_tau: float, rain_mm=None, wsr: dict = None, moisture_rule: str = "w1") -> pd.DataFrame:
    """One row per bin of index for node_id: values, QC flag and health of both channels, W1/W3 (and WSR) score and
    alarm, health_ok and temporal_class."""
    if moisture_rule not in MOISTURE_RULES:
        raise ValueError(f"moisture_rule {moisture_rule!r} not in {MOISTURE_RULES}")
    if moisture_rule == "wsr" and rain_mm is None:
        raise ValueError("moisture_rule 'wsr' needs rain_mm")
    if rain_mm is not None and (wsr is None or len(rain_mm) != len(index)):
        raise ValueError("rain_mm needs wsr = {kappa, r_mm} and one value per bin of index")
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
    medium = out["w1_alarm"].to_numpy()
    extra = {}
    if rain_mm is not None:
        rain = np.asarray(rain_mm, dtype=float)
        r72 = rain_sum(rain)
        score, alarm = wsr_rule(out["value_60"].to_numpy(), rain, wsr["kappa"], wsr["r_mm"])
        extra = {"rain_72h": r72, "wsr_score": score, "wsr_alarm": alarm, "rain_ok": np.isfinite(r72),
                 "rain_provenance": wsr.get("rain_provenance", RAIN_PROVENANCE)}
        if moisture_rule == "wsr":
            ok = ok & extra["rain_ok"]
            medium = alarm
    out["health_ok"] = ok
    cls = np.where(out["w3_alarm"], "High", np.where(medium, "Medium", "Low")).astype(object)
    cls[~ok] = "UNKNOWN"
    out["temporal_class"] = cls
    for k, v in extra.items():
        out[k] = v
    return out
