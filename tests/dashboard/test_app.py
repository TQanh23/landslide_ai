"""m16_2 gates G1-G3 (artifacts/decisions/m16_2_plan.md section 3) with streamlit.testing.v1.AppTest.

G1: every page renders without exception at every valid scenario x QC dict x rule x node.
G2: banner and provenance labels on every page, QC dict name always shown, no SIMULATED_SENSOR and
    THIRD_PARTY_SENSOR in one figure, no forbidden display word in src/dashboard/, dashboard/ or the rendered text.
G3: the numbers of the replay page (t_FS, milestones, lead, NODE_DEGRADED share) equal m16_1_milestones.csv and
    m16_1_level_durations.csv.
"""
import json
import re

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard import data

APP = str(data.REPO / "src" / "dashboard" / "app.py")
PAGES = ["views/map.py", "views/node.py", "views/replay.py", "views/about.py"]
FORBIDDEN = ("real-time", "emergency", "evacuat", "báo động", "sơ tán", "khẩn cấp")
QCS = ("PLACEHOLDER_UNCALIBRATED", "CALIBRATED_THIRD_PARTY_M12_30")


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
    at.run()  # the first run is the default page (map); switch_page only takes effect after it
    if page != PAGES[0]:
        at.switch_page(page).run()
    return at


def texts(at):
    out = []
    for kind in ("markdown", "caption", "info", "warning", "title", "subheader", "metric"):
        for e in getattr(at, kind):
            out.append(str(getattr(e, "value", "")) + " " + str(getattr(e, "label", "")))
    for e in at.sidebar.markdown:
        out.append(e.value)
    return "\n".join(out)


def figures(at):
    return [json.dumps(json.loads(e.proto.spec)) for e in at.get("plotly_chart")]


class TestG1:
    @pytest.mark.parametrize("page", PAGES)
    @pytest.mark.parametrize("scen,qc,rule,node", combos())
    def test_page_renders(self, page, scen, qc, rule, node):
        at = render(page, scen, qc, rule, node)
        assert not at.exception, [e.value for e in at.exception]
        assert at.session_state["sel"]["qc"] == qc and at.session_state["sel"]["node"] == node
        if page == "views/node.py":
            assert len(at.get("plotly_chart")) == 1


class TestG2:
    @pytest.mark.parametrize("page", PAGES)
    @pytest.mark.parametrize("scen", data.SCENARIOS)
    def test_banner_qc_name_and_words(self, page, scen):
        at = render(page, scen)
        assert at.warning and at.warning[0].value == data.BANNER
        side = " ".join(e.value for e in at.sidebar.markdown)
        assert data.QC_DEFAULT in side  # the QC dict name is always shown
        low = texts(at).lower()
        assert not [w for w in FORBIDDEN if w in low]

    @pytest.mark.parametrize("scen,prov", [("TT_2017", "SIMULATED_SENSOR"), ("MCC_S1", "SIMULATED_SENSOR"),
                                           ("PUKRONGTA", "THIRD_PARTY_SENSOR")])
    def test_node_page_provenance(self, scen, prov):
        at = render("views/node.py", scen)
        other = {"SIMULATED_SENSOR": "THIRD_PARTY_SENSOR", "THIRD_PARTY_SENSOR": "SIMULATED_SENSOR"}[prov]
        cap = " ".join(e.value for e in at.caption)
        assert "Provenance:" in cap and prov in cap
        for spec in figures(at):
            assert prov in spec and other not in spec  # never two sensor provenances on one figure
        if scen != "PUKRONGTA":
            assert "HISTORICAL_REMOTE_SENSING" in cap and "HISTORICAL_EVENT" in cap

    def test_map_replay_about_provenance(self):
        cap = " ".join(e.value for e in render("views/map.py").caption)
        assert "HISTORICAL_EVENT" in cap and "SIMULATED_SENSOR" in cap
        at = render("views/replay.py")
        cap = " ".join(e.value for e in at.caption)
        assert "SIMULATED_SENSOR" in cap and "HISTORICAL_REMOTE_SENSING" in cap and "HISTORICAL_EVENT" in cap
        assert all("SIMULATED_SENSOR" in s and "THIRD_PARTY_SENSOR" not in s for s in figures(at))
        at = render("views/about.py")
        table = " ".join(str(v) for df in (e.value for e in at.dataframe) for v in df.to_numpy().ravel())
        for p in ("SIMULATED_SENSOR", "THIRD_PARTY_SENSOR", "HISTORICAL_REMOTE_SENSING", "HISTORICAL_EVENT"):
            assert p in table

    def test_pukrongta_not_on_map(self):
        at = render("views/map.py", "PUKRONGTA")
        assert any("không có trên bản đồ" in e.value for e in at.info)

    def test_no_forbidden_words_in_files(self):
        hits = []
        for root in (data.REPO / "src" / "dashboard", data.REPO / "dashboard"):
            for p in sorted(root.rglob("*")):
                if not p.is_file() or "__pycache__" in p.parts or p.suffix in (".png", ".pyc"):
                    continue
                low = p.read_text(encoding="utf-8", errors="ignore").lower()
                hits += [(str(p), w) for w in FORBIDDEN if w in low]
        assert not hits


def lead(s):
    return float(s.replace(",", "."))


class TestG3:
    @pytest.mark.parametrize("k", range(7))
    def test_replay_numbers(self, k):
        ms = data.milestones()
        dur = data.durations()
        steps = data.replay_steps(ms)
        at = render("views/replay.py", replay_step=k)
        assert not at.exception
        m = {}
        for e in at.metric:
            m.setdefault(e.label, []).append(e.value)
        t_fs = pd.Timestamp(ms["t_fs_utc"].iloc[0])
        assert m["t_FS (FS < 1 của mô hình m14_2)"] == [f"{t_fs:%d/%m/%Y %H:%M} UTC"]
        mil, site = steps[k]
        for i, qc in enumerate(QCS):  # columns: placeholder, then m12_30
            g = ms[(ms["qc_thresholds"] == qc) & (ms["milestone"] == mil)]
            r = (g[g["site_id"] == site] if site else g).iloc[0]
            shown = pd.Timestamp(pd.to_datetime(m["Thời điểm của mốc (UTC)"][i], format="%d/%m/%Y %H:%M"), tz="UTC")
            assert shown == pd.Timestamp(r["bin_timestamp_utc"])
            assert abs(lead(m["Lead đến t_FS (h)"][i]) - r["lead_h"]) < 0.05
            assert m["health_ok tại ô"][i] == ("đúng" if bool(r["health_ok_at_bin"]) else "sai")
            d = dur[(dur["scenario"] == "TT_2017") & (dur["qc_thresholds"] == qc) & (dur["rule"] == "wsr")
                    & (dur["node_id"] == "ALL") & (dur["level"] == "NODE_DEGRADED")]
            assert d["share"].nunique() == 1  # NODE_DEGRADED does not depend on the site
            shown = float(re.sub(r"[^\d,]", "", m["Tỷ lệ NODE_DEGRADED cả mùa (quy tắc wsr)"][i]).replace(",", "."))
            assert abs(shown - 100 * d["share"].iloc[0]) < 0.05

    def test_replay_tables_equal_csv(self):
        ms = data.milestones()
        at = render("views/replay.py")
        tabs = [e.value for e in at.dataframe]
        assert len(tabs) == 2
        for qc, tab in zip(QCS, tabs):
            g = ms[ms["qc_thresholds"] == qc].reset_index(drop=True)
            assert list(tab["milestone"]) == list(g["milestone"])
            for (_, a), (_, b) in zip(tab.iterrows(), g.iterrows()):
                assert pd.Timestamp(pd.to_datetime(a["time_utc"], format="%d/%m/%Y %H:%M"), tz="UTC") == \
                    pd.Timestamp(b["bin_timestamp_utc"])
                assert abs(lead(a["lead_h"]) - b["lead_h"]) < 0.05

    def test_about_watch_share(self):
        dur = data.durations()
        r = dur[(dur["scenario"] == "TT_2017") & (dur["qc_thresholds"] == "CALIBRATED_THIRD_PARTY_M12_30")
                & (dur["rule"] == "wsr") & (dur["node_id"] == "ALL") & (dur["site_id"] == "TT_SITE_HIGH")
                & (dur["level"] == "WATCH")].iloc[0]
        txt = " ".join(e.value for e in render("views/about.py").info)
        assert f"{round(100 * r['share'])} %" in txt and data.num(r["hours"]) in txt and "5 136" in txt
