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

card = data.model_card()  # m16_5; every number below comes from m16_5_model_card.json
if card:
    st.subheader("AI chạy song song")
    tr, tau = card["training_table"], card["tau"]
    st.markdown(
        f"- **Mô hình:** {card['name']} của {card['milestone']}, {len(card['seeds'])} seed {card['seeds']}, "
        f"{card['score']}; vai trò `{card['role']}`, đầu ra `{card['output_type']}`.\n"
        f"- **Huấn luyện:** cảm biến ảo của HYDRUS các năm {card['train_years'][0]}–{card['train_years'][-1]} "
        f"({data.num(tr['rows'], 0)} dòng giờ, nhãn {tr['label']}), {len(card['features'])} đặc trưng từ chuỗi đo "
        f"20/40/60 cm và mưa: {', '.join(f'`{f}`' for f in card['features'])}.\n"
        f"- **Ngưỡng:** τ = {tau['value']:.6f} (i = {tau['i']}), quy tắc: {tau['rule']}\n"
        f"- **Nút chạy song song:** `{card['node']['node_id']}` ({card['node']['hydrus_run']}, seed "
        f"{card['node']['seed']}, tập {card['node']['split']}); {card['node']['note']}.")
    v = card["verdict_m14_5"]
    st.markdown("**Verdict m14_5 (nguyên văn):**\n"
                f"- Q14_5a: `{v['Q14_5a']['verdict']}`. {v['Q14_5a']['rule']}\n"
                f"- Q14_5b: `{v['Q14_5b']['verdict']}`. {v['Q14_5b']['rule']}\n\n"
                f"{card['statement_m14_5']}\n\n"
                "Kết quả m14_5 dựa trên mưa ngày chia đều 24 giờ, nên AI biết trước tổng mưa trong ngày ở giờ đầu ngày "
                "UTC; xem `artifacts/errata/m14_rain_shortcut.md`.")
    st.info(card["conclusion"])
    st.markdown("**Giới hạn (plan m16_5 mục 6, nguyên văn)**")
    st.markdown("\n".join(f"- {x}" for x in card["limits"]))
