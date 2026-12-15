"""m16_9 gates G1-G4 (artifacts/decisions/m16_9_plan.md section 2): province view of the lsa2_8 map on the Bản đồ page."""
import re

import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard import data, ui

APP = str(data.REPO / "src" / "dashboard" / "app.py")
FORBIDDEN = ("real-time", "emergency", "evacuat", "báo động", "sơ tán", "khẩn cấp")
MAP_SCENARIOS = [s for s in data.SCENARIOS if s != "PUKRONGTA"]


def render(scen, scope=None):
    at = AppTest.from_file(APP, default_timeout=180)
    at.session_state["scenario"] = scen
    at.session_state[f"node_{scen}"] = data.options()[scen]["nodes"][0]
    if scope is not None:
        at.session_state["map_scope"] = scope
    at.run()
    return at


def page_text(at):
    out = [str(getattr(e, "value", "")) for kind in ("markdown", "caption", "info", "title") for e in getattr(at, kind)]
    return "\n".join(out)


class TestG1Render:
    @pytest.mark.parametrize("scope", ui.MAP_SCOPES)
    @pytest.mark.parametrize("scen", MAP_SCENARIOS)
    def test_both_scopes_render(self, scen, scope):
        at = render(scen, scope)
        assert not at.exception, [e.value for e in at.exception]
        assert at.radio(key="map_scope").value == scope

    def test_pukrongta_still_stops(self):
        at = render("PUKRONGTA")
        assert not at.exception
        assert any("không có trên bản đồ" in e.value for e in at.info)


class TestG2Labels:
    def test_default_scope_is_province(self):
        at = render("TT_2017")
        assert at.radio(key="map_scope").value == "Toàn tỉnh"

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
    @pytest.mark.parametrize("scen", MAP_SCENARIOS)
    def test_extents(self, scen):
        b, feats = data.map_bounds(), data.sites(scen)
        prov = ui.map_extent("Toàn tỉnh", feats, b)
        near = ui.map_extent("Quanh các nút", feats, b)
        assert prov["fit"] == [list(p) for p in b["bounds_folium"]]
        lat, lon = near["center"]
        assert near["fit"] == [[lat - 0.004, lon - 0.006], [lat + 0.004, lon + 0.006]]  # m16_2 frame
        assert prov["node_box"] == near["fit"]
        for f in feats:
            x, y = f["geometry"]["coordinates"]
            for fit in (prov["fit"], near["fit"]):
                assert fit[0][0] <= y <= fit[1][0] and fit[0][1] <= x <= fit[1][1]

    def test_unknown_scope(self):
        with pytest.raises(ValueError):
            ui.map_extent("x", data.sites("TT_2017"), data.map_bounds())


class TestG4PackUnchanged:
    def test_m16_1_pack_verifies(self):
        v = data.verify()  # raises on a missing file or a SHA256 mismatch
        assert "m16_1_map.png" in v and "m16_1_map_bounds.json" in v
