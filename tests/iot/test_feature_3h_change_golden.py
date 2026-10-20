"""m12_5: change_over reproduces the M11.4 C7 3h_change output (golden), deviation D1.

M11.4 wrote values only for S0. For S1-S4 its output is all NaN: it assigned columns of a merged frame with a
fresh RangeIndex into a frame indexed by the original row labels, and only S0 (labels 0..1007) aligned. The port
is not bent to reproduce that (m12_1 R8): S0 must match exactly; S1-S4 are checked against a direct
row-offset computation (10-minute regular grid, 3 h = 18 rows).
"""
from pathlib import Path

import numpy as np
import pandas as pd

from src.iot.features.causal_features import change_over

FIX = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "m11_golden"
COLS = {"soil_moisture": "soil_moisture_change_3h", "pressure": "pressure_change_3h",
        "ground_displacement": "displacement_change_3h", "tilt": "tilt_change_3h"}


def load():
    s = pd.read_parquet(FIX / "m11_4_sensor_simulation_roundtrip.parquet")
    f = pd.read_parquet(FIX / "m11_4_temporal_features.parquet")
    assert (s[["timestamp", "scenario_id"]].to_numpy() == f[["timestamp", "scenario_id"]].to_numpy()).all()
    s["ts"] = pd.to_datetime(s["timestamp"]).dt.tz_localize("UTC")
    return s, f


def test_s0_matches_m11_4_exactly():
    s, f = load()
    m = (s["scenario_id"] == "S0").to_numpy()
    v = s[m].set_index("ts")
    for c, fc in COLS.items():
        port = change_over(v[c]).to_numpy()
        assert np.array_equal(port, f.loc[m, fc].to_numpy(), equal_nan=True), c
        assert np.isfinite(port).sum() == 1008 - 18


def test_s1_s4_m11_4_defect_and_port_values():
    s, f = load()
    for sid in ("S1", "S2", "S3", "S4"):
        m = (s["scenario_id"] == sid).to_numpy()
        assert f.loc[m, list(COLS.values())].isna().all().all()  # the recorded M11.4 defect
        v = s[m].set_index("ts")
        for c in COLS:
            x = v[c].to_numpy()
            direct = np.concatenate([np.full(18, np.nan), x[18:] - x[:-18]])
            assert np.array_equal(change_over(v[c]).to_numpy(), direct, equal_nan=True), (sid, c)


def test_gap_semantics_m11_4_irregular_case():
    # M11.4 irregular-timestamp test: at 03:10 the reference is 00:10 (exact), never the row 18 rows back.
    ts = pd.to_datetime(["2026-01-01 00:00", "2026-01-01 00:10", "2026-01-01 00:40", "2026-01-01 03:00",
                         "2026-01-01 03:10"]).tz_localize("UTC")
    x = pd.Series([0.1, 0.2, 0.3, 0.4, 0.5], index=ts)
    ch = change_over(x)
    assert np.isnan(ch.iloc[:3]).all()
    assert ch.iloc[3] == 0.4 - 0.1 and ch.iloc[4] == 0.5 - 0.2
