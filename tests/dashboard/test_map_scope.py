"""m16_9 gates G1-G4 (artifacts/decisions/m16_9_plan.md section 2, as changed by D1 in m16_9_deviations.md):
the Bản đồ page shows the whole lsa2_8 province map; the ~1 km node frame and its switch are gone."""
import re

import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard import data

APP = str(data.REPO / "src" / "dashboard" / "app.py")
FORBIDDEN = ("real-time", "emergency", "evacuat", "báo động", "sơ tán", "khẩn cấp")
MAP_SCENARIOS = [s for s in data.SCENARIOS if s != "PUKRONGTA"]


def render(scen):
    at = AppTest.from_file(APP, default_timeout=180)
    at.session_state["scenario"] = scen
    at.session_state[f"node_{scen}"] = data.options()[scen]["nodes"][0]
    at.run()
    return at


def page_text(at):
    out = [str(getattr(e, "value", "")) for kind in ("markdown", "caption", "info", "title") for e in getattr(at, kind)]
    return "\n".join(out)


class TestG1Render:
    @pytest.mark.parametrize("scen", MAP_SCENARIOS)
    def test_renders_without_scope_switch(self, scen):
        at = render(scen)
        assert not at.exception, [e.value for e in at.exception]
        assert "map_scope" not in at.session_state  # D1: no node-frame switch
        assert not [r for r in at.radio if r.label == "Phạm vi bản đồ"]

    def test_pukrongta_still_stops(self):
        at = render("PUKRONGTA")
        assert not at.exception
        assert any("không có trên bản đồ" in e.value for e in at.info)


class TestG2Labels:
    @pytest.mark.parametrize("scen", MAP_SCENARIOS)
    def test_legend_says_susceptibility_not_warning(self, scen):
        low = page_text(render(scen)).lower()
        assert "mức nhạy cảm (lsa v2, mô hình không gian)" in low
        assert "không phải mức cảnh báo" in low
        assert "16,6 %" in low
        assert not [w for w in FORBIDDEN if w in low]

    def test_outside_share_matches_lsa2_8_report(self):
        rep = (data.REPO / "artifacts" / "results" / "lsa2_8" / "lsa2_8_report.md").read_text(encoding="utf-8")
        share = re.search(r"Outside the training domain: ([\d.]+)% of the valid area", rep).group(1)
        src = (data.REPO / "src" / "dashboard" / "views" / "map.py").read_text(encoding="utf-8")
        assert f'OUTSIDE_SHARE = "{share.replace(".", ",")}"' in src

    def test_class_rule_matches_lsa2_8_thresholds(self):
        import pandas as pd
        th = pd.read_csv(data.REPO / "artifacts" / "results" / "lsa2_8" / "lsa2_8_thresholds.csv")
        assert sorted(th["top_q"]) == [0.1, 0.2]  # High = top 10 %, Medium = top 10-20 %


class TestG3Extent:
    def test_map_frame_is_the_province(self):
        src = (data.REPO / "src" / "dashboard" / "views" / "map.py").read_text(encoding="utf-8")
        assert 'm.fit_bounds(b["bounds_folium"]' in src and "Quanh các nút" not in src

    @pytest.mark.parametrize("scen", MAP_SCENARIOS)
    def test_sites_inside_province_bounds(self, scen):
        (s, w), (n, e) = data.map_bounds()["bounds_folium"]
        for f in data.sites(scen):
            x, y = f["geometry"]["coordinates"]
            assert s <= y <= n and w <= x <= e


class TestG4PackUnchanged:
    def test_m16_1_pack_verifies(self):
        v = data.verify()  # raises on a missing file or a SHA256 mismatch
        assert "m16_1_map.png" in v and "m16_1_map_bounds.json" in v
