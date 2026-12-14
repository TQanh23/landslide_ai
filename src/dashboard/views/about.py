"""Về hệ thống: processing chain, data sources and provenance, parameters in use, limits quoted from the reports."""
import json

import pandas as pd
import streamlit as st

from src.dashboard import data

st.title("Về hệ thống")
st.subheader("Chuỗi xử lý")
st.graphviz_chart("""
digraph {
  rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#F5F5F5", fontsize=10];
  map [label="Bản đồ lsa2_8\\n(lớp nhạy cảm tương đối)\\nHISTORICAL_EVENT"];
  node_ [label="Nút: mô phỏng S1 / phát lại HYDRUS\\nSIMULATED_SENSOR\\nhoặc Pukrongta THIRD_PARTY_SENSOR"];
  env [label="Envelope LoRa\\n(SIMULATED_REPLAY)"];
  pipe [label="run_pipeline m12_6:\\ningest, lưới 10 phút,\\nQC, health"];
  det [label="Bộ báo W1, W3, WSR\\n(detectors.py)"];
  rain [label="Mưa GPM\\nHISTORICAL_REMOTE_SENSING"];
  fuse [label="Ghép fuse()\\nma trận 3 × 3"];
  pack [label="Gói m16_1\\n(artifacts/results/m16_1)"];
  dash [label="Dashboard m16_2\\n(chỉ đọc)"];
  node_ -> env -> pipe -> det -> fuse; rain -> det; map -> fuse; fuse -> pack -> dash;
}
""")
st.caption("Dashboard không tính lại bộ báo, mức hay ngưỡng nào; mọi số đến từ gói m16_1 (đã kiểm SHA256 theo "
           "`m16_1_mirror_manifest.json`).")

st.subheader("Nguồn dữ liệu và provenance")
st.dataframe(pd.DataFrame([
    {"chuỗi": "Nút TT_2017 (phát lại HYDRUS m14_2, nút k = 0 của m14_3)", "provenance": "SIMULATED_SENSOR"},
    {"chuỗi": "Nút MCC_S1 (3 nút S1 của simulator m13_1)", "provenance": "SIMULATED_SENSOR"},
    {"chuỗi": "Node1, Node2 Pukrongta et al. (CC BY 4.0), truyền SIMULATED_REPLAY", "provenance": "THIRD_PARTY_SENSOR"},
    {"chuỗi": "Mưa GPM IMERG ngày (đầu vào HYDRUS / simulator)", "provenance": "HISTORICAL_REMOTE_SENSING"},
    {"chuỗi": "Bản đồ lsa2_8 và điểm sạt 2017", "provenance": "HISTORICAL_EVENT"},
    {"chuỗi": "h, θ, FS của HYDRUS-1D (m14_2)", "provenance": "đầu ra mô hình (SIMULATED)"},
]), hide_index=True)

cfg = data.experiment_config()
st.subheader("Tham số đang dùng")
st.dataframe(pd.DataFrame([
    {"tham số": "W1 ρ", "giá trị": cfg["w1_w3"]["W1_rho"], "nguồn": cfg["w1_w3_source"]},
    {"tham số": "W3 τ", "giá trị": cfg["w1_w3"]["W3_tau"], "nguồn": cfg["w1_w3_source"]},
    {"tham số": "WSR κ", "giá trị": cfg["wsr"]["kappa"], "nguồn": "config/warning_config.yaml (m14_4_selected.json)"},
    {"tham số": "WSR r (mm, 72 h)", "giá trị": cfg["wsr"]["r_mm"], "nguồn": "config/warning_config.yaml (m14_4_selected.json)"},
    {"tham số": "Dict QC", "giá trị": "PLACEHOLDER_UNCALIBRATED", "nguồn": "src/iot/quality/thresholds.py (M11, chưa hiệu chỉnh)"},
    {"tham số": "Dict QC", "giá trị": "CALIBRATED_THIRD_PARTY_M12_30",
     "nguồn": "src/iot/quality/thresholds.py (m12_30 PARTIAL, chỉ từ Node2 Pukrongta)"},
]).astype({"giá trị": str}), hide_index=True)
with st.expander("Dict CALIBRATED_THIRD_PARTY_M12_30 (từ m16_1_experiment_config.json)"):
    st.code(json.dumps(cfg["qc_thresholds"]["CALIBRATED_THIRD_PARTY_M12_30"], ensure_ascii=False, indent=2), "json")

dur = data.durations()
h, tot, share = data.season_share(dur, "TT_2017", "CALIBRATED_THIRD_PARTY_M12_30", "wsr", "WATCH", "TT_SITE_HIGH")
st.info(f"Với dict m12_30, vị trí lớp HIGH ở mức WATCH khoảng {data.num(100 * share, 0)} % mùa 2017 "
        f"({data.num(h)} / {data.num(tot, 0)} h), vì ma trận cho High × Low = WATCH. Đây là tính chất của ma trận "
        f"minh họa, không phải nguy cơ đo được.")

st.subheader("Giới hạn (trích nguyên văn)")
for name in ("m14_4", "m15_2", "m12_30", "m16_1"):
    st.markdown(f"**{name}** (`artifacts/results/{name}/{name}_report.md`)")
    st.markdown("\n".join(f"- {x}" for x in data.limits(name)))

card = data.shadow_card()  # m16_7; every number below comes from m16_7_model_card.json
if card:
    st.subheader("AI chạy song song")
    tau, v7, v11, rd = card["tau"], card["verdict_m14_7"], card["verdict_m14_11"], card["readiness_m14_11"]
    st.markdown(
        f"- **Mô hình:** {card['name']} của {card['milestone']} (R7), seed {', '.join(str(x) for x in card['seeds'])}, "
        f"{card['params']['n_estimators']} cây, điểm = {card.get('score_vi', card['score'])}; vai trò `{card['role']}`, đầu ra `{card['output_type']}`.\n"
        f"- **Huấn luyện:** cảm biến ảo của HYDRUS với mưa IMERG trong ngày, {card['training_table']['years']} "
        f"({data.num(card['training_table']['rows'], 0)} dòng giờ), {len(card['features'])} đặc trưng: "
        f"{', '.join(f'`{f}`' for f in card['features'])}.\n"
        f"- **Ngưỡng:** τ = {tau['value']:.6f} (i = {tau['i']}), {tau['rule']}.\n"
        f"- **Lần chạy hiển thị:** `{card['node']['run']}`, nút k = {card['node']['node_k']} (tập {card['node']['split']}); "
        f"{card['node']['rule']}.")
    st.markdown("**Kết quả đã đăng ký trước (nguyên văn nhãn):**\n"
                f"- m14_7 Q14_7a: `{v7['Q14_7a']}`, nhánh R7 `{v7['R7_branch']}` "
                f"(ΔE_12 {data.num(v7['dE12'], 4)} so với ngưỡng {data.num(v7['dE12_min'], 2)}, sát ngưỡng).\n"
                f"- m14_11: Q14_11a `{v11['Q14_11a']}`, Q14_11b `{v11['Q14_11b']}`, nhãn tổng `{v11['overall']}` "
                f"({v11['meaning']}).")
    rows = [("Báo sai mỗi nút-mùa, trung vị", "n_false_median", 0, 1), ("Nút-mùa nặng (> 1 báo sai / 30 ngày), %",
                                                                       "share_heavy", 1, 100),
            ("Tỷ lệ đợt × nút bắt được", "D", 3, 1), ("Lead trung vị, h", "lead_median_h", 1, 1)]
    st.dataframe(pd.DataFrame([{"Chỉ số (m14_11, CONFIRM, chuỗi đo)": n,
                                **{d: data.num(rd[d][k] * f, nd) for d in ("WSR", "R7", "H5")}} for n, k, nd, f in rows]),
                 hide_index=True, key="about_ai")
    st.info(card["conclusion"])
    st.markdown(f"**Mô hình trước đây (H5):** {card['h5_history']}")
    st.markdown("**Giới hạn (plan m16_7 mục 5, nguyên văn)**")
    st.markdown("\n".join(f"- {x}" for x in card["limits"]))
