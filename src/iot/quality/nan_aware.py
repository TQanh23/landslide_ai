"""NaN-aware equality (M11.5.2 comparator spec, m11_5_2_nan_aware_comparator_spec.json).

M11.5 reported 13 "determinism mismatches" that were only NaN != NaN under
IEEE-754. Both helpers here treat missing-on-both-sides as equal.
"""
import numpy as np
import pandas as pd


def nan_aware_mismatch(a, b):
    """Elementwise mismatch mask: ~((a == b) | (a.isna() & b.isna())).

    Works on aligned Series or DataFrames of any dtype (numeric, string, datetime).
    """
    return ~((a == b) | (a.isna() & b.isna()))


def numeric_equal(a, b) -> bool:
    """Exact equality of two numeric arrays, NaN == NaN, no tolerance."""
    return bool(np.array_equal(np.asarray(a, dtype=float), np.asarray(b, dtype=float), equal_nan=True))
