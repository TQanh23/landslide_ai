"""m16_6 Mô phỏng page (artifacts/decisions/m16_6_plan.md section 3, amendment A1 section 4).

G1: MCC_S1 run by sim_runner = the m16_1 pack, bin for bin (level per class, health_ok, temporal class), NaN-aware.
Bounds of every control, fault injection off = unchanged, on = simulator states unchanged; determinism (cache key).
G4: every chart of the page says MÔ PHỎNG; D and t_f say they are hidden states.
A1-G1 / A1-G2 on one CONFIRM run (skipped without results/m14_7, results/m14_8); A1-G3 sensor / truth split;
A1-G4 every parameter has a source or "giả định", Sa Pa set c' 11,1, phi' 15.
"""
import json

import numpy as np
import pandas as pd
import pytest

from src.dashboard import data, sim_runner as sr

MCC_S1 = {"node_id": "S1_9974"}  # defaults = scenarios.yaml MCC_2017-08-02, i 24, seed_base 9950, 60 d, GPM
KEYS_R = {"seed", "node_id", "timestamp_utc"}
KEYS_H = {"run", "node_k", "timestamp_utc", "hour"}
CONFIRM_RUN = "TT_ROSETTA3_Ks1_B2p_150_ET0_2008"
hyd = pytest.mark.skipif(not sr.hydrus_available(), reason="results/m14_7 or results/m14_8 not on this machine")


def same(a, b):
    a, b = pd.Series(a).reset_index(drop=True), pd.Series(b).reset_index(drop=True)
    return len(a) == len(b) and a.astype(object).where(a.notna(), None).tolist() == \
        b.astype(object).where(b.notna(), None).tolist()


@pytest.fixture(scope="module")
def mcc():
    return {q: sr.run_simulation({**MCC_S1, "qc": q}) for q in sr.QC}


class TestG1:
    @pytest.mark.parametrize("qc", list(sr.QC))
    def test_mcc_s1_equals_pack(self, mcc, qc):
        st = mcc[qc]["states"]
        tl = data.timeline("MCC_S1", qc, "wsr", "S1_9974")
        for cls in sr.SPATIAL:
            ref = tl[tl["spatial_class"] == cls].sort_values("timestamp").reset_index(drop=True)
            assert same(ref["timestamp"], st["timestamp"])
            assert same(ref["level"], sr.levels(st, cls))
            assert same(ref["health_ok"], st["health_ok"])
            assert same(ref["temporal_class"], st["temporal_class"])
            assert np.array_equal(ref["wsr_score"].to_numpy(float), st["wsr_score"].to_numpy(float), equal_nan=True)

    def test_deterministic(self, mcc):
        b = sr.run_simulation({**MCC_S1, "qc": "PLACEHOLDER_UNCALIBRATED"})
        a = mcc["PLACEHOLDER_UNCALIBRATED"]
        pd.testing.assert_frame_equal(a["sensor"], b["sensor"])
        pd.testing.assert_frame_equal(a["states"], b["states"])


class TestBounds:
    @pytest.mark.parametrize("p", [{"n_days": 6}, {"n_days": 61}, {"i": -1}, {"i": 48}, {"loss_extra": 0.31},
                                   {"qc": "X"}, {"rule": "w2"}, {"spatial": "Very high"}, {"rain": "era5"},
                                   {"start_date": "1990-01-01"}, {"start_date": "2099-01-01"},
                                   {"stuck": {"sensor": "temperature", "start_bin": 0, "n_bins": 6}},
                                   {"stuck": {"sensor": "rotation_x", "start_bin": -1, "n_bins": 6}}])
    def test_rejected(self, p):
        with pytest.raises(ValueError):
            sr.check_params(p)

    @pytest.mark.parametrize("p", [{"n_days": 7, "i": 0}, {"n_days": 7, "i": 47, "rain": "markov", "rule": "w1"},
                                   {"n_days": 7, "loss_extra": 0.30, "spatial": "Low"}])
    def test_edges_run(self, p):
        r = sr.run_simulation(p)
        assert len(r["states"]) == p["n_days"] * 144
        assert r["states"]["level"].notna().all()

    def test_spatial_lookup(self):
        site = pd.read_csv("artifacts/results/m15_1/m15_1_node_sites.csv").set_index("class")
        p = sr.check_params({"lon": site.loc["High", "lon"], "lat": site.loc["High", "lat"]})
        assert sr.spatial_class(p)["class"] == "High"


class TestFaults:
    def test_off_unchanged(self, mcc):
        node = mcc["PLACEHOLDER_UNCALIBRATED"]["node"]
        out, info = sr.inject_faults(node, 0.0, None)
        assert out is node and info == {"n_extra_lost": 0, "stuck_bins": 0}
        r = sr.run_simulation({**MCC_S1, "loss_extra": 0.0, "stuck": None})
        pd.testing.assert_frame_equal(r["sensor"], mcc["PLACEHOLDER_UNCALIBRATED"]["sensor"])

    def test_on_keeps_simulator(self, mcc):
        base = mcc["PLACEHOLDER_UNCALIBRATED"]
        stuck = {"sensor": "soil_moisture_60cm", "start_bin": 1440, "n_bins": 288}
        r = sr.run_simulation({**MCC_S1, "loss_extra": 0.2, "stuck": stuck})
        assert np.array_equal(r["node"].theta, base["node"].theta) and np.array_equal(r["node"].D, base["node"].D)
        pd.testing.assert_frame_equal(r["truth"], base["truth"])
        assert (r["node"].lost >= base["node"].lost).all() and r["summary"]["n_extra_lost"] > 0
        assert r["summary"]["loss_share"] > base["summary"]["loss_share"]
        seg = r["sensor"]["soil_moisture_60cm"].iloc[1440:1440 + 288].dropna()
        assert len(seg) == r["summary"]["stuck_bins"] > 0 and seg.nunique() == 1


@pytest.fixture(scope="module", params=[0, 1])
def page(request):
    from streamlit.testing.v1 import AppTest
    if request.param == 1 and not sr.hydrus_available():
        pytest.skip("no results/m14_7")
    at = AppTest.from_file(str(data.REPO / "src" / "dashboard" / "app.py"), default_timeout=300)
    at.run()
    at.switch_page("views/simulate.py").run()
    if request.param == 1:
        at.sidebar.radio(key="sim_mode").set_value("HYDRUS (đã chạy sẵn, m14_7)").run()
    assert not at.exception
    return request.param, at


class TestLabels:  # G4 and the page texts
    def test_every_chart_says_simulation(self, page):
        mode, at = page
        figs = [json.dumps(json.loads(e.proto.spec), ensure_ascii=False) for e in at.get("plotly_chart")]
        assert figs and all("MÔ PHỎNG" in f for f in figs)
        for f in figs:
            titles = [a["text"] for a in json.loads(f)["layout"].get("annotations", []) if "text" in a]
            assert all(t.startswith("MÔ PHỎNG") for t in titles)
        assert any("trạng thái ẩn, chỉ có trong mô phỏng" in f for f in figs)

    def test_texts(self, page):
        mode, at = page
        txt = " ".join(str(getattr(e, "value", "")) + " " + str(getattr(e, "label", ""))
                       for kind in ("info", "caption", "metric", "warning", "markdown") for e in getattr(at, kind))
        assert "digital twin" not in txt.lower()
        if mode == 0:
            assert "Không có mô hình AI" in txt and "t_f (trạng thái ẩn, chỉ có trong mô phỏng)" in txt
            assert "Kịch bản" not in [w.label for w in at.sidebar.selectbox]  # D4: no m16_1 filters here
        else:
            assert "Nghiêng chỉ có ở chế độ bể chứa" in txt and "chạy song song" in txt


class TestA1:
    def test_g3_sensor_truth_split_reservoir(self, mcc):
        r = mcc["PLACEHOLDER_UNCALIBRATED"]
        assert set(r["sensor"]).intersection(r["truth"]) <= KEYS_R | {"provenance"}
        assert (r["sensor"]["provenance"] == "SIMULATED_SENSOR").all()
        assert not {"theta_20", "theta_40", "theta_60", "D_mm", "t_f_utc", "is_t_f"} & set(r["sensor"])

    def test_g4_sources_reservoir(self, mcc):
        rows = mcc["PLACEHOLDER_UNCALIBRATED"]["config"]["sources"]
        assert rows and all(str(x["source"]).strip() and str(x["value"]).strip() for x in rows)

    def test_references_listed(self):
        assert set(sr.REFS) == set(sr.REF_USE) >= {"Tran2021", "Baum2008", "Gian2017", "Abraham2020", "Flume2024"}
        assert "0512" in sr.REFS["Tran2021"] and "2008-1159" in sr.REFS["Baum2008"]

    @hyd
    def test_g1_fs_starts(self):
        ep = pd.read_csv("results/m14_7/m14_7_confirm_episodes_truth.csv")
        r = sr.run_hydrus({"run": CONFIRM_RUN, "node_k": 0})
        e = ep[(ep["run"] == CONFIRM_RUN) & (ep["c_kpa"] == 5) & (ep["phi_deg"] == 30) & (ep["beta_q"] == 50)
               & (ep["z_cm"] == r["params"]["z_cm"])]
        assert sorted(e["t_fs_hour"]) == r["summary"]["fs_lt_1_start_hours"] and len(e) > 0

    @hyd
    def test_g2_r7_wsr(self):
        r = sr.run_hydrus({"run": CONFIRM_RUN, "node_k": 0})
        h = pd.read_parquet(f"results/m14_8/score/CONFIRM/{CONFIRM_RUN}_hourly.parquet",
                            filters=[("mode", "==", "measured"), ("node_k", "==", 0)]).sort_values("hour")
        hr = r["hourly"]
        assert np.array_equal(h["p_R7"].to_numpy(np.float64), hr["p_R7"].to_numpy(), equal_nan=True)
        assert np.array_equal(h["a_WSR_k1_r80"].to_numpy(), hr["wsr_alarm"].to_numpy())
        assert np.array_equal(h["a_R7"].to_numpy(), hr["r7_alarm_sớm"].to_numpy())
        assert np.array_equal(h["a_R7C"].to_numpy(), hr["r7_alarm_cao"].to_numpy())

    @hyd
    def test_g3_g4_hydrus_and_sapa(self):
        r = sr.run_hydrus({"run": CONFIRM_RUN, "node_k": 0, "set": "sapa"})
        assert set(r["sensor"]).intersection(r["truth"]) <= KEYS_H | {"provenance"}
        assert not any(c.startswith(("theta_", "psi_", "fs")) for c in r["sensor"])
        assert not {"wsr_alarm", "p_R7", "r7_alarm_sớm", "r7_alarm_cao"} & set(r["hourly"])
        rows = {x["parameter"]: x for x in r["config"]["sources"]}
        assert float(rows["c′ (kPa)"]["value"]) == 11.1 and float(rows["φ′ (°)"]["value"]) == 15.0
        assert "Tran et al. 2021" in rows["c′ (kPa)"]["source"]
        assert all(str(x["source"]).strip() for x in r["config"]["sources"])
        g = sr.run_hydrus({"run": CONFIRM_RUN, "node_k": 0})
        assert "giả định" in {x["parameter"]: x for x in g["config"]["sources"]}["c′ (kPa)"]["source"]
