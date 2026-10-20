"""Sensor contract v2 (m12_6): loading and validation of long-format streams.

Contract: config/sensor_contract_v2.yaml; node registry: config/iot_node_registry.yaml.
Only the two load_* functions read files.
"""
import pandas as pd
import yaml

from src.iot.quality.qc_checks import validate_single_provenance

CONTRACT_PATH = "config/sensor_contract_v2.yaml"
REGISTRY_PATH = "config/iot_node_registry.yaml"


def load_contract(path: str = CONTRACT_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_registry(path: str = REGISTRY_PATH) -> dict:
    """{node_code (int): {node_id, provenance, ...}}."""
    with open(path, encoding="utf-8") as f:
        nodes = yaml.safe_load(f)["nodes"]
    return {int(k): v for k, v in nodes.items()}


def sensor_names(contract: dict) -> list:
    return list(contract["sensors"])


def check_tags(contract: dict, provenance: str, transmission: str) -> None:
    if provenance not in contract["provenance_allowed"]:
        raise ValueError(f"provenance {provenance!r} not allowed by contract v2")
    if transmission not in contract["transmission_allowed"]:
        raise ValueError(f"transmission {transmission!r} not allowed by contract v2")


def validate_long_v2(df: pd.DataFrame, contract: dict) -> None:
    """Raise ValueError if a long frame breaks contract v2.

    Checks required fields, one provenance and one transmission tag (both allowed), timestamp tz = UTC
    without NaT, known sensor names and units, float values. Removed sensors (pressure, displacement) are
    accepted only in SIMULATED_SENSOR streams; their unit is not checked.
    """
    missing = [c for c in contract["required_fields_long"] if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    prov = validate_single_provenance(df)
    trans = pd.unique(df["transmission"])
    if len(trans) != 1:
        raise ValueError(f"input mixes transmission tags {sorted(map(str, trans))}")
    check_tags(contract, prov, trans[0])
    ts = df["timestamp"]
    if not pd.api.types.is_datetime64_any_dtype(ts) or ts.dt.tz is None or str(ts.dt.tz) != "UTC":
        raise ValueError("timestamp must be timezone-aware UTC")
    if ts.isna().any():
        raise ValueError("timestamp contains NaT")
    known = {k: v["unit"] for k, v in contract["sensors"].items()}
    removed = set(contract["removed_sensors"])
    present = set(pd.unique(df["sensor"]))
    bad_removed = present & removed
    if bad_removed and prov != "SIMULATED_SENSOR":
        raise ValueError(f"sensors {sorted(bad_removed)} were removed in contract v2 (only SIMULATED_SENSOR may carry them)")
    unknown = present - set(known) - removed
    if unknown:
        raise ValueError(f"sensors not in contract v2: {sorted(unknown)}")
    rows = df[df["sensor"].isin(known)]
    wrong = rows["unit"].to_numpy() != rows["sensor"].map(known).to_numpy()
    if wrong.any():
        bad = rows.loc[wrong, ["sensor", "unit"]].drop_duplicates().to_records(index=False).tolist()
        raise ValueError(f"unit does not match contract v2: {bad}")
    if not pd.api.types.is_float_dtype(df["value"]):
        raise ValueError("value must be float (NaN kept for missing)")
