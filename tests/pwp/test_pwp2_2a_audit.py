"""pwp2_2a audit helpers on synthetic input (no raw data read)."""
import numpy as np
import pandas as pd

from experiments.pwp.pwp2_2 import audit_pwp2_2a as A


def test_parse_col_headers():
    assert A.parse_col("t3_156cm_kPa")[:3] == ("t3", "tensiometer", 156.0)
    assert A.parse_col("mps6_120cm_kPa")[1].startswith("MPS")
    assert A.parse_col("vwc9_105cm_m__m_")[:3] == ("vwc9", "VWC", 105.0)
    assert A.parse_col("vwp5_b3_314cm_kPa")[3] == "b3"
    assert A.parse_col("rg_2_mm")[1] == "rain gauge"
    assert A.parse_col("t1Therm_73cm_degC")[1] == "temperature"
    assert A.family("t1Therm_73cm_degC") == "therm" and A.family("t1_73cm_kPa") == "t"


def test_days_ok_needs_80_percent_of_day():
    idx = pd.date_range("2010-01-01", periods=3 * 96, freq="15min", tz="UTC")
    m = np.ones(len(idx), bool)
    m[96:96 + 20] = False  # day 2: 76/96 < 80 %
    m[192:192 + 19] = False  # day 3: 77/96 >= 76.8
    assert A.days_ok(m, idx).tolist() == [True, False, True]
