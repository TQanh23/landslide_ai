"""Single threshold table for IoT QC and sensor health (m12_1 port of M11.4/M11.6).

Every value is copied unchanged from experiments/iot/m11/run_m11_4_correction.py
(frozen in results/m11_6/m11_6_qc_contract.json). The values are
PLACEHOLDER_UNCALIBRATED: they come from the M11 simulator, not from lab
measurements, and are to be calibrated in a later step.

Durations replace the M11 sample counts (m12_1 deviations D1-D3); at a 10-minute
sampling period they reproduce M11 exactly.
"""
import copy

import pandas as pd

PLACEHOLDER_UNCALIBRATED = {
    "status": "PLACEHOLDER_UNCALIBRATED",
    "source": "run_m11_4_correction.py lines 218-237, 341-351; m11_6_qc_contract.json",
    # Range limits (strict < min / > max) and rate-of-change limits per sensor.
    "sensor_limits": {
        "soil_moisture": {"min": 0, "max": 1.0, "max_roc": 0.5},
        "temperature": {"min": -10, "max": 60, "max_roc": 10.0},
        "pressure": {"min": 800, "max": 1100, "max_roc": 20.0},
        "ground_displacement": {"min": -100, "max": 1000, "max_roc": 50.0},
        "tilt": {"min": -90, "max": 90, "max_roc": 10.0},
    },
    # max_roc is a change per this period (M11: one 10-minute step). D2.
    "roc_reference_period": pd.Timedelta(minutes=10),
    # M11: rolling variance over 6 observations == 0 (6 x 10 min). D1.
    "stuck_window": pd.Timedelta(minutes=60),
    # M11: 3 consecutive MISSING/OUTLIER -> FAILED (3 x 10 min). D3.
    "health_failed_duration": pd.Timedelta(minutes=30),
}

# m12_30 (pre-registered, invariant 6): Q30 PARTIAL, only direction B passed (selected on Node2 TRAIN; evaluated on
# Node2 TEST and all of Node1); direction A had NO_CANDIDATE. Optional, never the default. Everything except the
# three STUCK keys is copied from PLACEHOLDER_UNCALIBRATED.
CALIBRATED_THIRD_PARTY_M12_30 = {
    **{k: copy.deepcopy(v) for k, v in PLACEHOLDER_UNCALIBRATED.items() if k not in ("status", "source")},
    "status": "CALIBRATED_THIRD_PARTY_M12_30",
    "source": "m12_30 (artifacts/results/m12_30/m12_30_verdict.json): STUCK grid re-run with exact equality; "
              "verdict PARTIAL, pair from direction B only",
    "valid_for": "Pukrongta LoRaWAN capacitive soil moisture at 1 % resolution (THIRD_PARTY_SENSOR, dry season); "
                 "lab nodes must be recalibrated; other thresholds are still PLACEHOLDER_UNCALIBRATED",
    "stuck_window": pd.Timedelta(hours=24),
    "stuck_min_coverage": 1.0,
    "stuck_method": "exact",
}
