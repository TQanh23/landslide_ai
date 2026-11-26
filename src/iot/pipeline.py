"""IoT pipeline under sensor contract v2 (m12_6): the M11.6 handoff chain
ingestion -> validation -> sensor QC -> health state -> causal temporal aggregation.

Decision record: artifacts/decisions/m12_6_plan.md. Pure function of its inputs: no file I/O.
"""
from typing import Iterable, Optional

import pandas as pd

from src.iot.features.causal_features import FEATURE_SENSORS, build_features
from src.iot.health.node_health import evaluate_node_health
from src.iot.ingestion.contract_v2 import sensor_names, validate_long_v2
from src.iot.ingestion.ingest import ingest_envelopes
from src.iot.ingestion.regularize import to_long, to_sampling_grid
from src.iot.quality.qc_v2 import apply_qc_v2, v2_thresholds


def run_pipeline(envelopes: Iterable[dict], contract: dict, registry: dict, provenance: str, transmission: str,
                 sampling_period: Optional[str] = None, feature_sensors=FEATURE_SENSORS,
                 thresholds: Optional[dict] = None) -> dict:
    """Returns {packets, quarantine, grid, long, qc_health, features, stage_counts}.

    thresholds: base QC/health threshold dict (keyed by qc_profile, like PLACEHOLDER_UNCALIBRATED); None = placeholder.
    """
    sp = pd.Timedelta(sampling_period if sampling_period is not None else contract["sampling"]["default_sampling_period"])
    sensors = sensor_names(contract)
    envelopes = list(envelopes)
    packets, quarantine = ingest_envelopes(envelopes, registry, provenance, transmission, contract)
    if packets.empty:
        raise ValueError(f"no valid packets in {len(envelopes)} envelopes; quarantine reasons "
                         f"{quarantine['reason'].value_counts().to_dict()}")
    grid = to_sampling_grid(packets, sp, sensors)
    long = to_long(grid, contract, sensors)
    validate_long_v2(long, contract)
    th = v2_thresholds(contract, thresholds)
    qc = apply_qc_v2(long, contract, sp, thresholds=th)
    qc_health = evaluate_node_health(qc, sp, thresholds=th)
    features = build_features(qc_health, sp, feature_sensors)

    counts = [{"stage": "envelopes", "node_id": "ALL", "rows": len(envelopes)},
              {"stage": "quarantine", "node_id": "ALL", "rows": len(quarantine)}]
    for name, df in (("packets", packets), ("grid_bins", grid), ("grid_empty_bins", grid[grid["n_packets_in_bin"] == 0]),
                     ("long_rows", long), ("qc_health_rows", qc_health), ("feature_rows", features)):
        for node, n in df.groupby("node_id").size().items():
            counts.append({"stage": name, "node_id": node, "rows": int(n)})
    return {"packets": packets, "quarantine": quarantine, "grid": grid, "long": long, "qc_health": qc_health,
            "features": features, "stage_counts": pd.DataFrame(counts), "sampling_period": sp}
