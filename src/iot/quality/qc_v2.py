"""QC adapter for sensor contract v2 (m12_6).

Sensors with a qc_profile run the m12_1 port (apply_qc) with the PLACEHOLDER_UNCALIBRATED limits of that
profile, copied verbatim under the v2 sensor name (thresholds.py is not changed). The value is multiplied by
qc_scale before QC (soil % -> fraction, m12_2 R2); the stored value is not changed.
Sensors without a profile get MISSING_ONLY QC: MISSING if NaN, else VALID (no limits exist for them).
Pure functions: no file I/O.
"""
import copy
from typing import Optional, Sequence

import numpy as np
import pandas as pd

from src.iot.quality.qc_checks import DEFAULT_STREAM_KEYS, apply_qc, resolve_quality_state, validate_stream_frame
from src.iot.quality.thresholds import PLACEHOLDER_UNCALIBRATED

MISSING_ONLY = "MISSING_ONLY"


def v2_thresholds(contract: dict, base: Optional[dict] = None) -> dict:
    """Deep copy of base (default PLACEHOLDER_UNCALIBRATED) with sensor_limits keyed by v2 sensor name."""
    base = base if base is not None else PLACEHOLDER_UNCALIBRATED
    th = copy.deepcopy(base)
    th["sensor_limits"] = {name: copy.deepcopy(base["sensor_limits"][spec["qc_profile"]])
                           for name, spec in contract["sensors"].items() if spec["qc_profile"] is not None}
    return th


def apply_qc_v2(df: pd.DataFrame, contract: dict, sampling_period, thresholds: Optional[dict] = None,
                stream_keys: Sequence[str] = DEFAULT_STREAM_KEYS) -> pd.DataFrame:
    """Long frame (contract v2) -> copy sorted by (stream_keys, timestamp) with quality_flag, quality_reason
    and qc_profile added."""
    th = thresholds if thresholds is not None else v2_thresholds(contract)
    specs = contract["sensors"]
    unknown = sorted(set(df["sensor"]) - set(specs))
    if unknown:
        raise ValueError(f"sensors not in contract v2: {unknown}")
    profiled = [s for s, spec in specs.items() if spec["qc_profile"] is not None]
    parts = []
    a = df[df["sensor"].isin(profiled)]
    if len(a):
        a = a.assign(_value_stored=a["value"].to_numpy(dtype=float),
                     value=a["value"].to_numpy(dtype=float) * a["sensor"].map(lambda s: specs[s]["qc_scale"]).to_numpy())
        q = apply_qc(a, sampling_period, thresholds=th, stream_keys=stream_keys)
        q["value"] = q.pop("_value_stored")
        q["qc_profile"] = q["sensor"].map(lambda s: f"{th['status']}:{specs[s]['qc_profile']}")
        parts.append(q)
    b = df[~df["sensor"].isin(profiled)]
    if len(b):
        q = validate_stream_frame(b, stream_keys, ["value"])
        missing = np.isnan(q["value"].to_numpy(dtype=float))
        none = np.zeros(len(q), dtype=bool)
        q["quality_flag"], q["quality_reason"] = resolve_quality_state(missing, none, none, none)
        q["qc_profile"] = MISSING_ONLY
        parts.append(q)
    out = pd.concat(parts, ignore_index=True)
    return out.sort_values([*stream_keys, "timestamp"], kind="mergesort").reset_index(drop=True)
