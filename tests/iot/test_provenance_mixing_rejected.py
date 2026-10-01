"""R6: every record carries a provenance tag; mixed tags in one call are rejected."""
import numpy as np
import pandas as pd
import pytest

from helpers import make_stream, qc_frame
from src.iot.health.node_health import evaluate_node_health
from src.iot.quality.qc_checks import apply_qc

SP = pd.Timedelta(minutes=10)


def mixed_stream():
    df = make_stream(np.zeros(6), SP)
    df.loc[3:, "provenance"] = "PHYSICAL_SENSOR_LAB"
    return df


def test_qc_rejects_mixed_tags():
    with pytest.raises(ValueError, match="mixes provenance"):
        apply_qc(mixed_stream(), SP)


def test_health_rejects_mixed_tags():
    df = qc_frame(["VALID"] * 6, SP)
    df.loc[3:, "provenance"] = "THIRD_PARTY_SENSOR"
    with pytest.raises(ValueError, match="mixes provenance"):
        evaluate_node_health(df, SP)


def test_mixed_tags_across_streams_rejected():
    a = make_stream(np.zeros(6), SP, node_id="A")
    b = make_stream(np.zeros(6), SP, node_id="B", provenance="PHYSICAL_SENSOR_LAB")
    with pytest.raises(ValueError, match="mixes provenance"):
        apply_qc(pd.concat([a, b], ignore_index=True), SP)


@pytest.mark.parametrize("bad", [None, "SIMULATED", "PHYSICAL"])
def test_missing_or_unknown_tag_rejected(bad):
    df = make_stream(np.zeros(4), SP)
    df["provenance"] = bad
    with pytest.raises(ValueError):
        apply_qc(df, SP)


def test_missing_provenance_column_rejected():
    with pytest.raises(ValueError, match="provenance"):
        apply_qc(make_stream(np.zeros(4), SP).drop(columns="provenance"), SP)


def test_single_tag_accepted_and_kept():
    out = apply_qc(make_stream(np.zeros(4), SP, provenance="PHYSICAL_SENSOR_LAB"), SP)
    assert set(out["provenance"]) == {"PHYSICAL_SENSOR_LAB"}


def test_naive_timestamps_rejected():
    df = make_stream(np.zeros(4), SP)
    df["timestamp"] = df["timestamp"].dt.tz_localize(None)
    with pytest.raises(ValueError, match="timezone"):
        apply_qc(df, SP)


def test_duplicate_timestamps_rejected():
    df = make_stream(np.zeros(4), SP)
    df.loc[3, "timestamp"] = df.loc[2, "timestamp"]
    with pytest.raises(ValueError, match="duplicate"):
        apply_qc(df, SP)
