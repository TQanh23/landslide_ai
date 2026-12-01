"""m13_4: oracle (plan section 4) and fault injector. Nothing here runs QC or health."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.abspath("experiments/iot/m13"))

import run_m13_4_fault_injection as R  # noqa: E402
from src.iot.ingestion.payload_v2 import decode_payload_v2  # noqa: E402

MIN = np.arange(1, 161)


@pytest.fixture()
def vals():
    return pd.DataFrame({R.SOIL: 20.0 + 0.1 * MIN, R.ROT: 0.15, R.ACC: 1.0}, index=MIN)


def soil(env, i):
    return decode_payload_v2(bytes.fromhex(env[i]["payload_hex"]))[R.SOIL]


def test_oracle_e1_counts():
    for d, n_failed in ((5, 0), (20, 0), (60, 31)):
        o = R.oracle("E1", f"D{d}", d, 40, MIN)
        assert (o["flag"] == "MISSING").sum() == d and (o["reason"] == "MISSING_VALUE").sum() == d
        assert (o["health"] == "FAILED").sum() == n_failed
        assert (o["health"] == "DEGRADED").sum() == d - n_failed
    assert o.at[68, "health"] == "DEGRADED" and o.at[69, "health"] == "FAILED"  # 30th row = 40 + 29


def test_oracle_spikes_stuck_and_silent_faults():
    for c in (("E2", "120pct"), ("E3", "+20")):
        o = R.oracle(*c, 1, 40, MIN)
        assert list(o.index[o["flag"] == "OUTLIER"]) == [40, 41] and (o.loc[[40, 41], "health"] == "DEGRADED").all()
    o = R.oracle("E4", "H90", 90, 40, MIN)
    assert list(o.index[o["flag"] == "STUCK"]) == list(range(99, 130)) and (o["health"] == "FAILED").sum() == 31
    for c in (("E3", "+3", 1), ("E4", "H30", 30), ("E5", "+5in120", 121), ("E6", "stuck90", 90), ("E6", "spike30", 1),
              ("E8", "resend", 1)):
        o = R.oracle(*c, 40, MIN)
        assert (o["flag"] == "VALID").all() and (o["health"] == "VALID").all()
    o = R.oracle("E7", "hex", 1, 40, MIN)
    assert list(o.index[o["flag"] == "MISSING"]) == [40] and o.at[40, "health"] == "DEGRADED"


def test_clean_packets_one_per_minute(vals):
    env = R.inject(vals, 200)
    assert len(env) == 160 and env[0]["received_at"] == "2026-01-01T00:01:00+00:00"
    d = decode_payload_v2(bytes.fromhex(env[0]["payload_hex"]))
    assert d["node_code"] == 200 and d["obs_age_s"] == 0 and np.isnan(d["temperature"])


def test_injected_values_only_touch_the_fault(vals):
    clean = R.inject(vals, 200)
    for c, v in (("E2", "120pct"), ("E3", "+20"), ("E3", "+3"), ("E6", "spike30")):
        env = R.inject(vals, 200, c, v, 1, 40)
        assert [m for m, a, b in zip(MIN, env, clean) if a != b] == [40]
    assert soil(R.inject(vals, 200, "E2", "120pct", 1, 40), 39) == 120.0
    assert soil(R.inject(vals, 200, "E3", "+20", 1, 40), 39) == pytest.approx(44.0)
    env = R.inject(vals, 200, "E4", "H90", 90, 40)
    assert {soil(env, i) for i in range(39, 129)} == {soil(clean, 39)} and soil(env, 129) == soil(clean, 129)
    env = R.inject(vals, 200, "E5", "+5in120", 121, 40)
    assert soil(env, 39) == soil(clean, 39) and soil(env, 159) == pytest.approx(soil(clean, 159) + 5)
    env = R.inject(vals, 200, "E6", "spike30", 1, 40)
    assert decode_payload_v2(bytes.fromhex(env[39]["payload_hex"]))[R.ROT] == 30.15


def test_packet_faults(vals):
    assert len(R.inject(vals, 200, "E1", "D20", 20, 40)) == 140
    bad = {v: R.inject(vals, 200, "E7", v, 1, 40)[39]["payload_hex"] for v in R.E7_REASON}
    with pytest.raises(ValueError):
        bytes.fromhex(bad["hex"])
    assert len(bytes.fromhex(bad["len31"])) == 31 and bytes.fromhex(bad["ver3"])[0] == 3
    assert bytes.fromhex(bad["unreg"])[1] == R.UNREGISTERED_CODE and bytes.fromhex(bad["prov"])[1] == 1
    env = R.inject(vals, 200, "E8", "resend", 1, 40)
    assert len(env) == 161 and env[40]["received_at"] == "2026-01-01T00:40:30+00:00"
    assert soil(env, 40) == pytest.approx(soil(env, 39) + 1)
    assert R.encoded_soil_tenths(env, 200, MIN)[39] == round(soil(env, 40) * 10)
    assert R.encoded_soil_tenths(R.inject(vals, 200, "E7", "prov", 1, 40), 200, MIN)[39] is None


def test_rule_reference_by_hand():
    assert [x[0] for x in R.rule_reference([200, 250, 301, None, 400])] == ["VALID", "VALID", "OUTLIER", "MISSING", "VALID"]
    r = R.rule_reference([200] * 61 + [260])  # STUCK, then a jump: still the same failed run
    assert [x[0] for x in r[58:]] == ["VALID", "STUCK", "STUCK", "OUTLIER"] and r[-1][2] == "FAILED"
    assert [x[2] for x in R.rule_reference([200] + [None] * 30)][-2:] == ["DEGRADED", "FAILED"]
    assert R.rule_reference([960, 1001])[1][1] == "RANGE_OUTLIER"


def test_matrix_and_replacement_runs():
    """D1: 17 cases x 2 slots per scenario are all listed; no run leaves the stream."""
    n_run = {}
    for t_end in (140, 150, 160):
        runs = R.plan_runs(t_end)
        assert sum(s != "ALT" for s, *_ in runs) == 34
        n_run[t_end] = sum(st == "RUN" and s == "150" for s, _, st, _ in runs)
        for slot, onset, st, (code, _, n, _) in runs:
            if st == "RUN":
                assert onset >= 1 and onset + n - 1 <= t_end
    assert n_run == {140: 0, 150: 0, 160: 11}
    assert [o for s, o, _, c in R.plan_runs(140) if s == "ALT" and c[0] == "E5"] == [20]
    assert not [1 for s, *_, c in R.plan_runs(160) if s == "ALT" and c[0] == "E5"]
