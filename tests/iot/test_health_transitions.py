"""Every M11 health transition (m11_6_sensor_health_contract.json, run_m11_4_correction.py 354-382)."""
import numpy as np
import pandas as pd
import pytest

from helpers import make_stream, qc_frame
from src.iot.health.node_health import evaluate_node_health

SP = pd.Timedelta(minutes=10)


def health(flags):
    return evaluate_node_health(qc_frame(flags, SP), SP)["health_state"].tolist()


def m11_health(flags):
    """Verbatim M11.4 counter logic, as the reference."""
    consec_bad, out = 0, []
    for q in flags:
        if q == "VALID":
            consec_bad, h = 0, "VALID"
        elif q in ["MISSING", "OUTLIER"]:
            consec_bad += 1
            h = "DEGRADED" if consec_bad < 3 else "FAILED"
        elif q == "STUCK":
            consec_bad += 3
            h = "FAILED"
        out.append(h)
    return out


def test_valid_to_degraded_missing():
    assert health(["VALID", "MISSING"]) == ["VALID", "DEGRADED"]


def test_valid_to_degraded_outlier():
    assert health(["VALID", "OUTLIER"]) == ["VALID", "DEGRADED"]


def test_valid_to_failed_stuck():
    assert health(["VALID", "STUCK"]) == ["VALID", "FAILED"]


def test_degraded_stays_degraded_second_bad():
    assert health(["VALID", "MISSING", "OUTLIER"]) == ["VALID", "DEGRADED", "DEGRADED"]


def test_degraded_to_failed_third_consecutive():
    assert health(["VALID", "OUTLIER", "MISSING", "OUTLIER"]) == ["VALID", "DEGRADED", "DEGRADED", "FAILED"]


def test_degraded_to_failed_stuck():
    assert health(["VALID", "MISSING", "STUCK"]) == ["VALID", "DEGRADED", "FAILED"]


def test_degraded_to_valid():
    assert health(["MISSING", "VALID"]) == ["DEGRADED", "VALID"]


def test_failed_to_valid():
    assert health(["STUCK", "VALID"]) == ["FAILED", "VALID"]
    assert health(["MISSING"] * 3 + ["VALID"]) == ["DEGRADED", "DEGRADED", "FAILED", "VALID"]


def test_failed_never_to_degraded():
    # After STUCK the run stays FAILED for later MISSING/OUTLIER (M11 counter += 3).
    assert health(["STUCK", "MISSING", "OUTLIER", "STUCK"]) == ["FAILED"] * 4


def test_valid_resets_counter():
    assert health(["MISSING", "MISSING", "VALID", "MISSING", "MISSING"]) == \
        ["DEGRADED", "DEGRADED", "VALID", "DEGRADED", "DEGRADED"]


def test_streams_are_independent():
    a = qc_frame(["MISSING", "MISSING"], SP, sensor="tilt")
    b = qc_frame(["MISSING"], SP, sensor="pressure")
    out = evaluate_node_health(pd.concat([a, b], ignore_index=True), SP)
    by = out.groupby("sensor")["health_state"].apply(list).to_dict()
    assert by == {"pressure": ["DEGRADED"], "tilt": ["DEGRADED", "DEGRADED"]}


def test_matches_m11_counter_on_random_sequences():
    rng = np.random.default_rng(2026)
    states = np.array(["VALID", "MISSING", "OUTLIER", "STUCK"])
    for _ in range(200):
        flags = list(rng.choice(states, size=40, p=[0.5, 0.2, 0.2, 0.1]))
        assert health(flags) == m11_health(flags)


def test_unknown_flag_rejected():
    with pytest.raises(ValueError, match="unknown quality_flag"):
        health(["VALID", "BOGUS"])
