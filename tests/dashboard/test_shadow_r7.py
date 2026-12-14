"""m16_7 gates G3 and G4 (artifacts/decisions/m16_7_plan.md section 4) on a synthetic m16_7 pack, and on the real pack
when it is mirrored.

G3: R7 does not enter the display level: the level code never names the m16_7 pack, and the timeline is the same with
    and without the pack.
G4: the node page renders with the R7 switch on and off at every scenario x QC x rule x node; the R7 figure appears only
    at TT_2017 with the switch on, as a second figure with WSR, the fixed caption and its own run; no H5 layer; the
    about page numbers equal the card; no forbidden word. The builder's pure parts (first_start, season_summary) and
    its caption equal the dashboard's.
"""
import importlib.util
import inspect
import json

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard import charts, data, repository as R

APP = str(data.REPO / "src" / "dashboard" / "app.py")
FORBIDDEN = ("real-time", "emergency", "evacuat", "báo động", "sơ tán", "khẩn cấp", "digital twin")
NEEDLES = ("m16_7", "shadow_", "MIRROR7", "r7_alarm")
RUN = "TT_ROSETTA3_Ks1_B2p_150_ET0_2025"


def write_pack(d):
    """A small pack with the columns and card keys of run_m16_7_r7_shadow.py (3 days, one t_FS)."""
    n = 3 * 24 * 6
    t = pd.Timestamp("2025-06-01", tz="UTC") + pd.to_timedelta(10 * np.arange(n), unit="min")
    rng = np.random.default_rng(17)
    p = np.full(n, np.nan)
    p[5::6] = rng.uniform(0, 0.1, n // 6)
    ser = pd.DataFrame({"timestamp": t, "hour_k": np.arange(n) // 6, "value_20": 30.0, "value_40": 31.0,
                        "value_60": 32.0, "rain_10min": 0.1, "rain_72h": np.linspace(0, 120, n),
                        "wsr_alarm": np.arange(n) > 300, "model": "R7", "tau": 0.0276, "p": p, "score": p - 0.0276,
                        "r7_alarm": np.arange(n) > 280, "provenance": "SIMULATED_SENSOR",
                        "rain_provenance": "HISTORICAL_REMOTE_SENSING", "output_type": "MODEL_OUTPUT", "role": "SHADOW",
                        "run": RUN, "node_k": 0, "seed": 140123})
    th = t[5::6]
    tr = pd.DataFrame({"timestamp_utc": th, "hour_k": np.arange(len(th)), "fs": np.linspace(1.3, 0.9, len(th)),
                       "is_t_fs": False, "provenance": "SIMULATED"})
    tr.loc[60, "is_t_fs"] = True
    ms = pd.DataFrame([{"detector": d, "t_fs_utc": str(th[60]), "t_fs_bin": 365, "detected": True, "first_on_bin": b,
                        "first_on_utc": str(t[b]), "lead_h": (365 - b) / 6, "on_at_t_fs": True}
                       for d, b in (("WSR_k1_r80", 301), ("R7", 281))])
    su = pd.DataFrame([{"detector": d, "hours_on": 20.0, "hours_on_per_30d": 2.0, "n_alarm_episodes": 1,
                        "n_false_main_cell": 0, "n_days_main_cell": 3, "false_per_30d_main_cell": 0.0, "note": "x"}
                       for d in ("WSR_k1_r80", "R7")])
    num = {"n_false_median": 3.0, "n_false_p90": 5.0, "share_heavy": 0.052, "fa_pooled_30d": 0.53, "D": 0.614,
           "lead_median_h": 6.0, "share_det_ge6h": 0.526}
    card = {"model_id": "m14_7_R7", "milestone": "m14_7", "name": "RF (Random Forest)", "role": "SHADOW",
            "output_type": "MODEL_OUTPUT", "seeds": [17], "params": {"n_estimators": 300},
            "score": "mean probability of the seeds", "features": ["x_20", "rain_1h"],
            "training_table": {"rows": 2750000, "years": "TRAIN của m14_7"},
            "tau": {"value": 0.0276, "i": 36, "rule": "SELECT"},
            "verdict_m14_7": {"Q14_7a": "AI_EARLIER_CONFIRMED", "R7_branch": "EARLY_BETTER", "dE12": 0.0502,
                              "dE12_min": 0.05},
            "verdict_m14_11": {"Q14_11a": "BURDEN_NOT_WORSE", "Q14_11b": "LATENCY_FEASIBLE",
                               "overall": "SHADOW_CANDIDATE_INSILICO", "meaning": "đủ điều kiện tối thiểu"},
            "readiness_m14_11": {"WSR": {**num, "share_heavy": 0.047}, "R7": num, "H5": {**num, "share_heavy": 1.0}},
            "h5_history": "H5 (HGB của m14_5) đã thay.",
            "node": {"run": RUN, "node_k": 0, "seed": 140123, "site": "TT", "year": 2025, "split": "CONFIRM",
                     "rule": "năm CONFIRM muộn nhất"},
            "caption": data.AI_CAPTION, "conclusion": "R7 chạy song song với WSR để so sánh.",
            "limits": ["Giới hạn một.", "Giới hạn hai."], "statement": "x"}
    ser.to_parquet(d / "m16_7_series.parquet", index=False)
    tr.to_parquet(d / "m16_7_truth.parquet", index=False)
    ms.to_csv(d / "m16_7_milestones.csv", index=False)
    su.to_csv(d / "m16_7_season_summary.csv", index=False)
    (d / "m16_7_model_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    files = {f: {"sha256": data.sha256(d / f)} for f in ("m16_7_series.parquet", "m16_7_truth.parquet",
                                                         "m16_7_milestones.csv", "m16_7_season_summary.csv",
                                                         "m16_7_model_card.json")}
    (d / "m16_7_mirror_manifest.json").write_text(json.dumps({"files": files}), encoding="utf-8")
    return card


@pytest.fixture(scope="module")
def pack(tmp_path_factory):
    d = tmp_path_factory.mktemp("m16_7")
    return d, write_pack(d)


@pytest.fixture
def on_pack(pack, monkeypatch):
    if not data.shadow_available():  # the real mirrored pack wins when present
        monkeypatch.setenv(data.ENV_DIR7, str(pack[0]))
    assert data.shadow_available()
    return data.shadow_card()


def combos():
    o = data.options()
    return [(s, q, r, n) for s in data.SCENARIOS for q in o[s]["qc"] for r in o[s]["rules"] for n in o[s]["nodes"]]


def render(page, scen="TT_2017", qc=data.QC_DEFAULT, rule="wsr", node=None, **state):
    at = AppTest.from_file(APP, default_timeout=180)
    at.session_state["scenario"] = scen
    at.session_state["qc"] = qc
    if len(data.options()[scen]["rules"]) > 1:
        at.session_state[f"rule_{scen}"] = rule
    at.session_state[f"node_{scen}"] = node or data.options()[scen]["nodes"][0]
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    if page != "views/map.py":
        at.switch_page(page).run()
    return at


def texts(at):
    return "\n".join(str(getattr(e, "value", "")) + " " + str(getattr(e, "label", ""))
                     for kind in ("markdown", "caption", "info", "warning", "title", "subheader", "metric")
                     for e in getattr(at, kind))


def figures(at):
    return [json.dumps(json.loads(e.proto.spec), ensure_ascii=False) for e in at.get("plotly_chart")]


class TestG3:
    def test_level_code_does_not_name_the_m16_7_pack(self):
        files = [p for d in ("src/fusion", "src/temporal") for p in (data.REPO / d).rglob("*.py")]
        files += sorted((data.REPO / "db" / "migrations").glob("00[234]_*.sql"))
        hits = [(str(p), w) for p in files for w in NEEDLES if w in p.read_text(encoding="utf-8")]
        level_fns = [data.levels, data.options, data.timeline, data.node_series, data.site_levels, data.levels_at,
                     data.truth, data.milestones, data.durations, data.season_share, data.replay_steps,
                     data.replay_row, R.ParquetRepository.timeline, R.PostgresRepository.timeline,
                     R.ParquetRepository.milestones, R.PostgresRepository.milestones]
        hits += [(f.__qualname__, w) for f in level_fns for w in NEEDLES
                 if w in inspect.getsource(getattr(f, "__wrapped__", f))]
        assert files and not hits

    def test_timeline_same_with_and_without_the_pack(self, pack, monkeypatch, tmp_path):
        keys = [c for c in combos() if c[0] == "TT_2017"]
        monkeypatch.setenv(data.ENV_DIR7, str(tmp_path))
        assert not data.shadow_available()
        without = [R.ParquetRepository().timeline(*k) for k in keys]
        monkeypatch.setenv(data.ENV_DIR7, str(pack[0]))
        assert data.shadow_available()
        for k, a in zip(keys, without):
            pd.testing.assert_frame_equal(R.ParquetRepository().timeline(*k), a, check_exact=True)

    def test_tampered_pack_is_refused(self, tmp_path, monkeypatch):
        write_pack(tmp_path)
        (tmp_path / "m16_7_season_summary.csv").write_text("detector\nR7\n", encoding="utf-8")
        monkeypatch.setenv(data.ENV_DIR7, str(tmp_path))
        with pytest.raises(ValueError, match="SHA256 mismatch"):
            data.shadow_summary()


class TestG4:
    @pytest.mark.parametrize("on", [False, True])
    @pytest.mark.parametrize("scen,qc,rule,node", combos())
    def test_node_page_with_switch(self, on_pack, scen, qc, rule, node, on):
        at = render("views/node.py", scen, qc, rule, node, node_shadow=on)
        assert not at.exception, [e.value for e in at.exception]
        figs = figures(at)
        shown = scen == data.SHADOW_SCENARIO and on
        assert len(figs) == (2 if shown else 1)
        assert not any(data.SHADOW_NAME in f or "HGB p" in f for f in figs)  # no H5 layer any more
        caps = " ".join(e.value for e in at.caption)
        assert (data.AI_CAPTION in caps) == shown
        if shown:
            assert data.AI_NAME in figs[1] and '"WSR"' in figs[1] and on_pack["node"]["run"] in figs[1]
            assert "THIRD_PARTY_SENSOR" not in figs[1]
        if shown:  # D9: this node's false alarms are shown next to the figure
            su = data.shadow_summary()
            assert all(f"{r.detector} {int(r.n_false_main_cell)} đợt báo sai" in caps for r in su.itertuples())
        if scen != data.SHADOW_SCENARIO:
            assert data.AI_REASON[scen] in caps
        assert not [w for w in FORBIDDEN if w in texts(at).lower()]

    def test_switch_is_off_by_default(self, on_pack):
        at = render("views/node.py")
        assert at.toggle(key="node_shadow").value is False
        assert at.toggle(key="node_shadow").label == data.AI_TOGGLE
        assert len(figures(at)) == 1

    def test_about_numbers_equal_the_card(self, on_pack):
        at = render("views/about.py")
        assert not at.exception, [e.value for e in at.exception]
        txt, c = texts(at), on_pack
        assert f"τ = {c['tau']['value']:.6f} (i = {c['tau']['i']})" in txt
        for k in ("Q14_7a", "R7_branch"):
            assert f"`{c['verdict_m14_7'][k]}`" in txt
        for k in ("Q14_11a", "Q14_11b", "overall"):
            assert f"`{c['verdict_m14_11'][k]}`" in txt
        assert c["conclusion"] in " ".join(e.value for e in at.info)
        assert all(x in txt for x in c["limits"]) and c["h5_history"] in txt
        col = "Chỉ số (m14_11, CONFIRM, chuỗi đo)"
        df = next(e.value for e in at.dataframe if col in e.value.columns).set_index(col)
        assert df.loc["Nút-mùa nặng (> 1 báo sai / 30 ngày), %", "R7"] == data.num(100 * c["readiness_m14_11"]["R7"]
                                                                                    ["share_heavy"], 1)
        assert not [w for w in FORBIDDEN if w in txt.lower()]

    def test_replay_points_to_the_node_page(self, on_pack):
        at = render("views/replay.py")
        assert not at.exception
        assert data.AI_TOGGLE in " ".join(e.value for e in at.caption)
        assert not [m for m in at.metric if "HGB" in m.label]

    def test_card_caption_is_the_fixed_text(self, on_pack):
        assert on_pack["caption"] == data.AI_CAPTION


class TestBuilder:
    @pytest.fixture(scope="class")
    def B(self):
        spec = importlib.util.spec_from_file_location(
            "run_m16_7_r7_shadow", data.REPO / "experiments" / "dashboard" / "m16" / "run_m16_7_r7_shadow.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_conclusion_does_not_overstate_q14_11a(self, B):
        """D9: the card sentence states what Q14_11a measured (heavy node-season share), not "no extra false alarm"."""
        assert "không thêm báo sai" not in B.CONCLUSION and "nút-mùa" in B.CONCLUSION

    def test_first_start_is_the_scorer_rule(self, B):
        a = np.zeros(1000, bool)
        a[100:130] = True  # starts before the window: does not count
        a[400:420] = True  # start 400 in [b - 432, b] for b = 700
        assert B.first_start(a, 700, 432) == 400
        assert B.first_start(a, 520, 432) == 100  # 100 >= 88: in the window
        assert B.first_start(a, 99, 432) is None

    def test_season_summary(self, B):
        a = np.zeros(6 * 24 * 30, bool)
        a[:60] = True
        a[200:212] = True  # 72 bins on; gap 140 bins (23 h) > 6 h -> 2 episodes
        s = B.season_summary(a, 3, 30, 30.0)
        assert s["hours_on"] == 72 / 6 and s["n_alarm_episodes"] == 2 and s["false_per_30d_main_cell"] == 3.0

    def test_caption_and_constants(self, B):
        assert B.CAPTION == data.AI_CAPTION and B.RUN == RUN and B.MODEL == "R7"

    def test_figure_draws_both_alarms(self, pack):
        ser = pd.read_parquet(pack[0] / "m16_7_series.parquet")
        tr = pd.read_parquet(pack[0] / "m16_7_truth.parquet")
        js = charts.shadow_figure(ser, tr, t_fs=list(tr.loc[tr["is_t_fs"], "timestamp_utc"])).to_json()
        assert "R7 p" in js and '"WSR"' in js and '"R7"' in js and RUN in js
