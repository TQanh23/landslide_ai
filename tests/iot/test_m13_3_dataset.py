"""m13_3 LEWS-Sim v1: reader refuses to mix sources, required columns, signs of water pressure, new seeds.
Tests that read the built dataset skip when results/m13_3 (gitignored) or results/pwp3_1/sim are absent."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.abspath("experiments/iot/m13"))

import build_m13_3_sim_dataset as BUILD  # noqa: E402
import m13_3_box_reimpl as BOX  # noqa: E402
import m13_3_dataset as DS  # noqa: E402

BUILT = os.path.exists(os.path.join(DS.OUT, DS.SERIES))


@pytest.fixture(scope="module")
def box_tabs():
    return BUILD.box_tables(BOX.run_all(only=("HIGH_40mmh_30min",)))


def test_load_many_refuses_mixed_sources_without_flag():
    with pytest.raises(ValueError, match="allow_mixed"):
        DS.load_many(["NODE_M13", "BOX_NHAT_REIMPL"])
    with pytest.raises(ValueError, match="allow_mixed"):
        DS.load_many(["HYDRUS_PWP3", "NODE_M13"], split="TRAIN")


def test_unknown_source_refused():
    with pytest.raises(ValueError, match="unknown source"):
        DS.load("LAB_NODE")


def test_box_tables_have_required_columns_and_positive_pwp(box_tabs):
    box, imu = box_tabs
    assert DS.check_required(box) == [] and DS.check_required(imu) == []
    assert box["pwp_kpa_true"].min() >= 0 and box["pwp_kpa_true"].max() <= BOX.U_CAP
    assert (box["m5b_state"] == "SLIDING").any()  # the one scenario that reaches SLIDING
    chans = BUILD.channels()
    for name, df in (("box_1min", box), ("box_imu_10hz", imu)):
        assert set(df.columns) == set(chans.loc[chans["table"] == name, "column"])


def test_check_required_reports_problems(box_tabs):
    box = box_tabs[0].copy()
    assert "missing rain_provenance" in DS.check_required(box.drop(columns="rain_provenance"))
    box.loc[0, "rain_mm"] = np.nan
    box.loc[1, "provenance"] = "THIRD_PARTY_SENSOR"
    bad = DS.check_required(box)
    assert "null in rain_mm" in bad and any(b.startswith("provenance values") for b in bad)


def test_node_seeds_are_new_and_follow_the_rule():
    specs = BUILD.node_specs(["YenBai_001"], dev=False)
    seeds = [s["seed"] for s in specs]
    assert seeds and sorted(seeds) == list(range(13300, 13348))
    assert not set(seeds) & BUILD.used_seeds()
    years = {sp: {s["year"] for s in specs if s["split"] == sp} for sp in BUILD.YEARS}
    assert years == {k: set(v) for k, v in BUILD.YEARS.items()}


def test_nan_equal_treats_nan_as_equal():
    a = np.array([1.0, np.nan, 3.0])
    assert BUILD.nan_equal(a, a.copy()) and not BUILD.nan_equal(a, np.array([1.0, 2.0, 3.0]))


@pytest.mark.skipif(not BUILT, reason="results/m13_3 not built")
def test_built_tables_one_source_per_split_and_required_columns():
    node = DS.load("NODE_M13", split="TRAIN")
    assert DS.check_required(node) == [] and set(node["split"]) == {"TRAIN"} and set(node["source_sim"]) == {"NODE_M13"}
    st = pd.read_parquet(os.path.join(DS.OUT, DS.SERIES))
    assert st["series_id"].is_unique
    assert all(s.startswith(DS.PREFIX[src]) for s, src in zip(st["series_id"], st["source_sim"]))


@pytest.mark.skipif(not BUILT, reason="results/m13_3 not built")
def test_hydrus_mapped_at_read_time_with_suction_negative():
    st = pd.read_parquet(os.path.join(DS.OUT, DS.SERIES))
    m = st[(st["source_sim"] == "HYDRUS_PWP3") & (st["split"] == "HOLDOUT")].iloc[0]
    if not os.path.exists(m["source_path"]):
        pytest.skip("results/pwp3_1/sim absent")
    df = DS.load("HYDRUS_PWP3", series=[m["series_id"]])
    assert DS.check_required(df) == [] and len(df) == DS.H_N_HOURS and (df["sampling_s"] == 3600).all()
    for d in DS.H_DEPTHS:
        ths = m["bot_ths"] if m["layered"] and d > m["boundary_cm"] else m["top_ths"]
        sel = df[f"vwc_m3m3_{d}cm_true"] < ths - 0.01
        assert (df.loc[sel, f"psi_kpa_{d}cm_true"] < 0).all()


@pytest.mark.skipif(not BUILT, reason="results/m13_3 not built")
@pytest.mark.parametrize("sid", ["H_col_0028", "H_col_0005"])  # one of the 26 D18 columns, one column without flags
def test_psi_sign_flag_is_bool_and_follows_the_g4_rule(sid):
    st = pd.read_parquet(os.path.join(DS.OUT, DS.SERIES))
    m = st[st["series_id"] == sid].iloc[0]
    if not os.path.exists(m["source_path"]):
        pytest.skip("results/pwp3_1/sim absent")
    df = DS.load("HYDRUS_PWP3", series=[sid])
    n = 0
    for d in DS.H_DEPTHS:
        f = df[f"psi_sign_flag_{d}cm"]
        assert f.dtype == bool
        want = (df[f"psi_kpa_{d}cm_true"] >= 0) & (df[f"vwc_m3m3_{d}cm_true"] < DS.theta_s_at(m, d) - 0.01)
        assert (f == want).all()
        n += int(f.sum())
    assert (n > 0) == (sid == "H_col_0028")
