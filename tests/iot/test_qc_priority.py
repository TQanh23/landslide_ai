"""Precedence MISSING > OUTLIER > STUCK > VALID (m11_6_qc_contract.json), ROC reason over RANGE reason.

Each conflicting pair is tested on the combinator directly. Pairs that real data can produce
are also tested end to end. MISSING cannot co-occur with range/ROC/STUCK in data (they all
need a value), and ROC cannot co-occur with STUCK (zero variance means zero step).
"""
import itertools

import numpy as np
import pandas as pd
import pytest

from helpers import make_stream
from src.iot.quality.qc_checks import apply_qc, resolve_quality_state

SP = pd.Timedelta(minutes=10)
RULES = ["missing", "range_out", "roc_out", "stuck"]
EXPECTED = {
    ("missing", "range_out"): ("MISSING", "MISSING_VALUE"),
    ("missing", "roc_out"): ("MISSING", "MISSING_VALUE"),
    ("missing", "stuck"): ("MISSING", "MISSING_VALUE"),
    ("range_out", "roc_out"): ("OUTLIER", "ROC_OUTLIER"),
    ("range_out", "stuck"): ("OUTLIER", "RANGE_OUTLIER"),
    ("roc_out", "stuck"): ("OUTLIER", "ROC_OUTLIER"),
}


@pytest.mark.parametrize("pair", list(itertools.combinations(RULES, 2)))
def test_pairwise_precedence(pair):
    masks = {r: np.array([r in pair]) for r in RULES}
    flag, reason = resolve_quality_state(**masks)
    assert (flag[0], reason[0]) == EXPECTED[pair]


def test_all_rules_true_gives_missing():
    flag, reason = resolve_quality_state([True], [True], [True], [True])
    assert (flag[0], reason[0]) == ("MISSING", "MISSING_VALUE")


def test_single_rules_and_none():
    for r, exp in [("missing", "MISSING"), ("range_out", "OUTLIER"), ("roc_out", "OUTLIER"), ("stuck", "STUCK")]:
        flag, _ = resolve_quality_state(**{k: [k == r] for k in RULES})
        assert flag[0] == exp
    flag, reason = resolve_quality_state([False], [False], [False], [False])
    assert (flag[0], reason[0]) == ("VALID", "NONE")


def test_data_range_outlier_beats_stuck():
    # tilt max 90: a constant 95 for 8 samples has zero variance and is out of range.
    out = apply_qc(make_stream(np.full(8, 95.0), SP), SP)
    assert set(out["quality_flag"]) == {"OUTLIER"}
    assert set(out["quality_reason"]) == {"RANGE_OUTLIER"}


def test_data_roc_reason_beats_range_reason():
    # Jump 0 -> 95 (> max_roc 10 and > max 90): reason is ROC_OUTLIER, as in M11.4.
    out = apply_qc(make_stream([0.0, 0.1, 95.0, 0.2], SP), SP)
    assert out["quality_flag"].tolist() == ["VALID", "VALID", "OUTLIER", "OUTLIER"]
    assert out["quality_reason"].tolist() == ["NONE", "NONE", "ROC_OUTLIER", "ROC_OUTLIER"]


def test_data_missing_inside_out_of_range_run():
    v = np.r_[np.full(3, 95.0), np.nan, np.full(3, 95.0)]
    out = apply_qc(make_stream(v, SP), SP)
    assert out["quality_flag"].tolist() == ["OUTLIER"] * 3 + ["MISSING"] + ["OUTLIER"] * 3


def test_roc_not_tested_after_missing():
    # M11 diff(): the row after a NaN has no ROC check, even with a large jump.
    out = apply_qc(make_stream([0.0, np.nan, 50.0], SP), SP)
    assert out["quality_flag"].tolist() == ["VALID", "MISSING", "VALID"]


def test_boundaries_are_strict():
    # tilt: min -90, max 90, max_roc 10 -> values on the bound and a step of exactly 10 are VALID.
    out = apply_qc(make_stream([80.0, 90.0, 80.0, -90.0 + 0.0], SP), SP)
    assert out["quality_flag"].tolist()[:3] == ["VALID", "VALID", "VALID"]
