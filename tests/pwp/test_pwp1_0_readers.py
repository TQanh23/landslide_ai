"""pwp1_0 (PA-0) readers and helpers: one file per dataset (skipped if data/raw/pwp is absent),
MATLAB datenum -> UTC, m of water -> kPa, NaN-aware comparison, provenance of the long table."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "pwp1_0_audit", ROOT / "experiments" / "pwp" / "pwp1_0" / "run_pwp1_0_data_audit.py")
A = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A)

RAW = ROOT / "data" / "raw" / "pwp"
need = pytest.mark.skipif(not RAW.exists(), reason="raw PWP data not placed (data/ is gitignored)")


@need
def test_read_d2_file():
    df = A.read_d2_file(RAW / "d2_puerto_rico" / "Naranjito_08_2022_to_08_2022.csv")
    assert len(df) == 576 and df["ts_local"].iloc[0] == pd.Timestamp("2022-08-23 12:10")
    assert A.classify_d2("wc_22cm") == ("vwc", 22.0, "m3/m3")
    assert A.classify_d2("suction100")[:2] == ("suction", 100.0)
    assert A.classify_d2("suction_75cm")[:2] == ("suction", 75.0)
    assert np.isnan(A.classify_d2("suction")[1])
    assert A.pick_piez(["Lvl", "Lvl2", "lvltempcorr", "lvl2tempcorr"]) == ["lvltempcorr", "lvl2tempcorr"]
    assert A.d2_station("Barranquitas _07_2024_to_03_2025.csv") == "Barranquitas"


@need
def test_read_d3_file():
    df, meta = A.read_d3_file(RAW / "d3_oregon" / "SP4.txt")
    assert len(df) == 26305 and meta["porePressure_97cm_kPa"] == ("pwp", 97.0, "kPa")
    assert df["porePressure_61cm_kPa"].isna().all()


@need
def test_read_d4():
    df, meta = A.read_d4(RAW / "d4_sitka" / "akSitka_5m.csv")
    assert df.attrs["n_ts_mismatch_gt_1min"] == 0
    assert meta["vwc_sp2_20cm_ccpercc"] == ("vwc", 20.0, "m3/m3", "SP2")
    assert df["vwc_sp1_50cm_ccpercc"].iloc[0] == -0.005  # negative VWC kept, only flagged


def test_datenum_to_utc():
    t = A.datenum_to_utc([734047, 737686.0174])
    assert t[0] == pd.Timestamp("2009-10-01 00:00", tz="UTC")
    assert t[1].floor("min") == pd.Timestamp("2019-09-18 00:25", tz="UTC")


def test_m_to_kpa():
    assert np.allclose(A.m_to_kpa([1.0, -0.1, 0.0]), [9.81, -0.981, 0.0])


def test_nan_equal():
    assert A.nan_equal([1.0, np.nan, 2.0], [1.0, np.nan, 3.0]).tolist() == [True, True, False]


def test_count_episodes_merge_and_duration():
    idx = pd.date_range("2022-01-01", periods=400, freq="5min", tz="UTC")
    x = np.zeros(400)
    x[10:16] = 1.0   # 30 min -> episode
    x[40:46] = 1.0   # 2.5 h after the first ends -> merged into it
    x[200:205] = 1.0  # 25 min -> too short
    x[300:310] = 1.0  # > 6 h after -> second episode
    s = pd.Series(x, index=idx)
    assert A.count_episodes(s, 0.5, pd.Timedelta("5min"), pd.Timedelta("30min")) == 2


def _synthetic_dep():
    idx = pd.date_range("2022-01-01", periods=600, freq="5min", tz="UTC")
    df = pd.DataFrame({"wc1_20cm": np.r_[np.linspace(0.3, 0.31, 599), 0.9],
                       "Lvl": np.full(600, 1.0),  # flat for 50 h -> FLATLINE
                       "Rain_mm_Tot": 0.0, "BattV_Min": np.r_[np.full(599, 12.5), 11.0],
                       "source_file": "synthetic.csv"}, index=idx)
    meta = {c: A.classify_d2(c) for c in df.columns if c != "source_file"}
    return {"dataset": "D2", "station": "S", "deployment": "dep01", "df": df, "meta": meta,
            "step": pd.Timedelta("5min"), "rain_col": "Rain_mm_Tot", "batt_col": "BattV_Min", "atmos_col": None}


def test_qc_flags_and_long_provenance():
    dep = _synthetic_dep()
    flags = A.qc_dep(dep)
    clean = A.clean_frame(dep, flags)
    assert flags["wc1_20cm"][-1] & A.BIT["RANGE"] and flags["wc1_20cm"][-1] & A.BIT["LOW_BATT"]
    assert flags["wc1_20cm"][-1] & A.BIT["SPIKE"]
    assert (flags["Lvl"] & A.BIT["FLATLINE"]).all() and clean["Lvl"].isna().all()
    lt = A.to_long(dep, flags, clean)
    assert (lt["provenance"] == "THIRD_PARTY_SENSOR").all()
    assert lt.loc[lt.column == "wc1_20cm", "value"].iloc[-1] == 0.9  # raw kept, clean NaN
    assert np.isnan(lt.loc[lt.column == "wc1_20cm", "value_clean"].iloc[-1])


def test_long_parquet_provenance():
    p = ROOT / "results" / "pwp1_0" / "pwp1_0_long.parquet"
    if not p.exists():
        pytest.skip("pwp1_0 not run")
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    col = pq.read_table(p, columns=["provenance"])["provenance"]
    assert pc.all(pc.equal(col, "THIRD_PARTY_SENSOR")).as_py()
