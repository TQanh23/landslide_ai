"""m16_2: src/dashboard/data.py without a Streamlit app (pure functions on the m16_1 pack)."""
import shutil

import pandas as pd
import pytest

from src.dashboard import data

TT = ("TT_2017", "CALIBRATED_THIRD_PARTY_M12_30", "wsr", "HYD_TT_2017_k0")


def test_verify_mirror_matches_manifest():
    got = data.verify(str(data.MIRROR))
    assert len(got) == 13 and "m16_1_timeline.parquet" in got


def test_verify_detects_a_changed_file(tmp_path):
    for f in data.MIRROR.iterdir():
        shutil.copy(f, tmp_path / f.name)
    p = tmp_path / "m16_1_milestones.csv"
    p.write_bytes(p.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="SHA256 mismatch"):
        data.verify(str(tmp_path))
    (tmp_path / "m16_1_sites.geojson").unlink()
    with pytest.raises(ValueError):
        data.verify(str(tmp_path) + "_")  # missing folder -> missing files


def test_pack_dir_env(monkeypatch, tmp_path):
    monkeypatch.delenv(data.ENV_DIR, raising=False)
    assert data.pack_dir() == data.MIRROR
    monkeypatch.setenv(data.ENV_DIR, "results/m16_1")
    assert data.pack_dir() == data.REPO / "results" / "m16_1"
    monkeypatch.setenv(data.ENV_DIR, str(tmp_path))
    assert data.pack_dir() == tmp_path


def test_options_cover_the_plan_combinations():
    o = data.options()
    assert set(o) == set(data.SCENARIOS)
    for s in ("TT_2017", "MCC_S1"):
        assert o[s]["qc"][0] == data.QC_DEFAULT and o[s]["rules"] == ["wsr", "w1"]
    assert o["PUKRONGTA"]["rules"] == ["w1"] and o["PUKRONGTA"]["nodes"] == ["Node1", "Node2"]
    assert o["MCC_S1"]["nodes"] == ["S1_9974", "S1_9975", "S1_9976"]


def test_timeline_slice_and_node_series():
    tl = data.timeline(*TT)
    assert set(tl["scenario"]) == {TT[0]} and set(tl["qc_thresholds"]) == {TT[1]} and set(tl["rule"]) == {TT[2]}
    assert len(tl) == 3 * 30816
    ns = data.node_series(tl)
    assert len(ns) == 30816 and ns["timestamp"].is_monotonic_increasing
    sl = data.site_levels(tl)
    assert list(sl.columns) == ["TT_SITE_HIGH", "TT_SITE_MEDIUM", "TT_SITE_LOW"]


def test_levels_at_reads_the_pack():
    tl = data.timeline(*TT)
    t = pd.Timestamp("2017-10-10 21:50", tz="UTC")
    want = tl[tl["timestamp"] == t].set_index("site_id")["level"].to_dict()
    assert data.levels_at(tl, t) == want
    assert data.levels_at(tl, t + pd.Timedelta(minutes=5)) == want  # last bin <= t


def test_pukrongta_has_no_site_or_level():
    tl = data.timeline("PUKRONGTA", "PLACEHOLDER_UNCALIBRATED", "w1", "Node1")
    assert tl["site_id"].isna().all() and tl["level"].isna().all()
    assert data.site_levels(tl).empty and data.levels_at(tl, tl["timestamp"].iloc[0]) == {}
    assert set(tl["provenance"]) == {"THIRD_PARTY_SENSOR"}


def test_replay_row_and_season_share():
    ms = data.milestones()
    r = data.replay_row(ms, "PLACEHOLDER_UNCALIBRATED", ("LEVEL_GE_ADVISORY_FIRST", "TT_SITE_LOW"))
    assert r["lead_h"] == "7,3" and r["time_utc"] == "10/10/2017 14:30" and r["value"] == "ADVISORY"
    assert data.replay_row(ms, "CALIBRATED_THIRD_PARTY_M12_30", ("WSR_ON_FIRST", None))["value"] == ""
    h, tot, share = data.season_share(data.durations(), "TT_2017", "CALIBRATED_THIRD_PARTY_M12_30", "wsr", "WATCH",
                                      "TT_SITE_HIGH")
    assert tot == 5136 and abs(h - 4705.67) < 0.01 and abs(share - h / tot) < 1e-12


def test_num_format():
    assert data.num(4705.666) == "4 705,7" and data.num(0.5) == "0,5" and data.num(72, 0) == "72"


def test_limits_are_verbatim():
    for name, path in data.REPORTS.items():
        lines = path.read_text(encoding="utf-8").splitlines()
        got = data.limits(name)
        assert got and all(f"- {x}" in lines for x in got)
