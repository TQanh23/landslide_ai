"""m16_5 gates G4 and G5 (artifacts/decisions/m16_5_plan.md section 4), page timing excepted (runner, D5).

G4: HGB does not enter the display level: the level code (src/fusion/, src/temporal/, the level readers of
    src/dashboard/data.py and repository.py, db/migrations/002-003) never names the m16_5 pack, and the timeline is
    the same without the pack.
G5: the node page renders with the HGB switch on and off at every scenario x QC x rule x node; the HGB layer appears
    only at TT_2017 with the switch on, always with WSR on the same axis and the fixed caption; no forbidden word;
    the numbers of the replay and about pages equal the m16_5 pack.
"""
import inspect
import json

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard import charts, data, repository as R

APP = str(data.REPO / "src" / "dashboard" / "app.py")
FORBIDDEN = ("real-time", "emergency", "evacuat", "báo động", "sơ tán", "khẩn cấp")  # as tests/dashboard/test_app.py
NEEDLES = ("model_score", "m16_5", "p_hgb", "MIRROR5", "SHADOW")
pytestmark = pytest.mark.skipif(not data.model_available(), reason="m16_5 pack not mirrored yet")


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
    out = [str(getattr(e, "value", "")) + " " + str(getattr(e, "label", ""))
           for kind in ("markdown", "caption", "info", "warning", "title", "subheader", "metric")
           for e in getattr(at, kind)]
    return "\n".join(out)


def figures(at):
    return [json.dumps(json.loads(e.proto.spec), ensure_ascii=False) for e in at.get("plotly_chart")]


class TestG4:
    def test_level_code_does_not_name_the_m16_5_pack(self):
        files = [p for d in ("src/fusion", "src/temporal") for p in (data.REPO / d).rglob("*.py")]
        files += sorted((data.REPO / "db" / "migrations").glob("00[23]_*.sql"))
        hits = [(str(p), w) for p in files for w in NEEDLES if w in p.read_text(encoding="utf-8")]
        level_fns = [data.levels, data.options, data.timeline, data.node_series, data.site_levels, data.levels_at,
                     data.truth, data.milestones, data.durations, data.season_share, data.replay_steps,
                     data.replay_row, R.ParquetRepository.timeline, R.PostgresRepository.timeline,
                     R.ParquetRepository.milestones, R.PostgresRepository.milestones]
        hits += [(f.__qualname__, w) for f in level_fns for w in NEEDLES + ("model",)
                 if w in inspect.getsource(getattr(f, "__wrapped__", f))]
        assert files and not hits

    def test_timeline_same_without_the_pack(self, monkeypatch, tmp_path):
        keys = [c for c in combos() if c[0] == "TT_2017"]
        with_pack = [R.ParquetRepository().timeline(*k) for k in keys]
        monkeypatch.setenv(data.ENV_DIR5, str(tmp_path))
        assert not data.model_available()
        for k, a in zip(keys, with_pack):
            pd.testing.assert_frame_equal(R.ParquetRepository().timeline(*k), a, check_exact=True)

    def test_figure_without_model_is_the_m16_2_figure(self):
        tl = data.timeline("TT_2017", data.QC_DEFAULT, "wsr", "HYD_TT_2017_k0")
        ns, sl = data.node_series(tl).iloc[:600], data.site_levels(tl).iloc[:600]
        assert charts.node_figure(ns, sl, "TT_2017").to_json() == charts.node_figure(ns, sl, "TT_2017",
                                                                                     model=None).to_json()


class TestG5:
    @pytest.mark.parametrize("on", [False, True])
    @pytest.mark.parametrize("scen,qc,rule,node", combos())
    def test_node_page_with_switch(self, scen, qc, rule, node, on):
        at = render("views/node.py", scen, qc, rule, node, node_shadow=on)
        assert not at.exception, [e.value for e in at.exception]
        figs = figures(at)
        assert len(figs) == 1
        shown = data.SHADOW_NAME in figs[0]
        caps = " ".join(e.value for e in at.caption)
        assert shown == (scen == data.SHADOW_SCENARIO and on)
        assert (data.SHADOW_CAPTION in caps) == shown
        if shown:  # WSR always on the same axis; one sensor provenance per figure
            assert '"WSR"' in figs[0] and "SIMULATED_SENSOR" in figs[0] and "THIRD_PARTY_SENSOR" not in figs[0]
        if scen != data.SHADOW_SCENARIO:
            assert data.SHADOW_REASON[scen] in caps
        assert not [w for w in FORBIDDEN if w in texts(at).lower()]

    def test_switch_is_off_by_default(self):
        at = render("views/node.py")
        assert at.toggle(key="node_shadow").value is False
        assert data.SHADOW_NAME not in figures(at)[0]

    def test_replay_numbers_equal_the_pack(self):
        at = render("views/replay.py")
        assert not at.exception
        m = {e.label: e.value for e in at.metric}
        mm, su = data.model_milestones(), data.model_summary().set_index("detector")
        for k in ("WSR_ON_FIRST", "HGB_ON_FIRST"):
            assert m[f"Lead {k} đến t_FS (h)"] == data.num(mm.loc[mm["milestone"] == k, "lead_h"].iloc[0])
        assert m["Giờ bật cả mùa, WSR (alarm thô, placeholder)"] == data.num(su.loc["WSR", "hours_on"])
        assert m["Giờ bật cả mùa, HGB (τ i = 27)"] == data.num(su.loc["HGB", "hours_on"])
        assert data.SHADOW_CAPTION in " ".join(e.value for e in at.caption)
        assert not [w for w in FORBIDDEN if w in texts(at).lower()]

    def test_about_numbers_equal_the_card(self):
        at = render("views/about.py")
        assert not at.exception
        card, txt = data.model_card(), texts(at)
        assert f"τ = {card['tau']['value']:.6f} (i = {card['tau']['i']})" in txt
        assert f"`{card['verdict_m14_5']['Q14_5a']['verdict']}`" in txt
        assert f"`{card['verdict_m14_5']['Q14_5b']['verdict']}`" in txt
        assert card["conclusion"] in " ".join(e.value for e in at.info)
        assert all(x in txt for x in card["limits"])
        assert not [w for w in FORBIDDEN if w in txt.lower()]
