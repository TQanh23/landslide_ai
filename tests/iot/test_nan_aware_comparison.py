"""NaN-aware comparison (R5): reproduces the M11.5 NaN != NaN false mismatches and shows they are handled."""
import numpy as np
import pandas as pd

from golden_compare import load_golden, m11_wide_to_long, STREAM_KEYS
from src.iot.quality.nan_aware import nan_aware_mismatch, numeric_equal
from src.iot.quality.qc_checks import apply_qc

SP = pd.Timedelta(minutes=10)


def test_nan_both_sides_equal():
    a = pd.Series([np.nan, 1.0, np.nan])
    b = pd.Series([np.nan, 1.0, np.nan])
    assert not nan_aware_mismatch(a, b).any()
    assert numeric_equal(a, b)
    assert not np.array_equal(a.to_numpy(), b.to_numpy())  # naive comparison fails


def test_m11_5_2_comparator_unit_cases():
    """The 10 unit cases of m11_5_2_comparator_unit_tests.csv."""
    cases = [
        (np.nan, np.nan, False), (np.nan, 1.0, True), (1.0, np.nan, True), (1.0, 1.0, False),
        (1.0, 1.000001, True), ("VALID", "VALID", False), ("VALID", "FAILED", True),
        (pd.NaT, pd.NaT, False),
        (pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-01"), False),
        (pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-02"), True),
    ]
    for a, b, expected in cases:
        got = bool(nan_aware_mismatch(pd.Series([a]), pd.Series([b])).iloc[0])
        assert got == expected, (a, b)


def test_m11_5_failure_mode_reproduced_and_resolved():
    """Two identical QC runs on the golden input (13 NaN temperatures in S0):
    naive != reports exactly the 13 NaN rows, the NaN-aware comparator reports 0."""
    sim, _, _ = load_golden()
    long = m11_wide_to_long(sim)
    run_a = apply_qc(long, SP, stream_keys=STREAM_KEYS)
    run_b = apply_qc(long, SP, stream_keys=STREAM_KEYS)
    naive = int((run_a != run_b).sum().sum())
    true = int(nan_aware_mismatch(run_a, run_b).sum().sum())
    assert naive == 13
    assert true == 0
    assert numeric_equal(run_a["value"], run_b["value"])


def test_missing_values_not_imputed():
    sim, _, _ = load_golden()
    long = m11_wide_to_long(sim)
    out = apply_qc(long, SP, stream_keys=STREAM_KEYS)
    assert out["value"].isna().sum() == long["value"].isna().sum() == 13
    assert (out.loc[out["value"].isna(), "quality_flag"] == "MISSING").all()
