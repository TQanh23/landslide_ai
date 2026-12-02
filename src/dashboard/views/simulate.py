"""Mô phỏng (m16_6, artifacts/decisions/m16_6_plan.md, amendment A1): the only page that calls src/ functions.

Two modes. "Bể chứa": the m13_1 simulator run live for one node, then QC, health, detectors and fuse (sim_runner).
"HYDRUS (đã chạy sẵn)": one m14_7 run read from results/m14_7, FS of m14_2, FS < 1 starts of m14_3, WSR and R7 in
shadow. Every chart says MÔ PHỎNG; hidden states say they exist only in the simulation. Experimental prototype for
illustrating and testing the system, not for evaluating warnings; not a copy of a real slope.
"""
import json
import time
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from src.dashboard import charts, data, sim_runner as sr

SIM = "MÔ PHỎNG"
HIDDEN = "trạng thái ẩn, chỉ có trong mô phỏng"
WINDOW = pd.Timedelta(days=7)
SPEEDS = {"10 phút": 1, "1 giờ": 6, "6 giờ": 36}
MODES = ("Bể chứa (m13, chạy trực tiếp)", "HYDRUS (đã chạy sẵn, m14_7)")
NO_AI = ("Không có mô hình AI ở chế độ này: simulator m13 là mô hình bể chứa, nằm ngoài miền huấn luyện của mọi mô "
         "hình học trên HYDRUS (m14_5, m14_7).")
NO_TILT = "Nghiêng chỉ có ở chế độ bể chứa (m13, sinh từ biến dạng D); chuỗi HYDRUS không có mô hình biến dạng."
LIMITS = ("Simulator bể chứa 3 lớp; phá hủy là (θ_crit, D_fail) của mô hình, không phải sạt lở thật. Trang dùng để minh "
          "họa và kiểm thử hệ thống, không dùng để đánh giá cảnh báo.")


@st.cache_data(show_spinner="Đang chạy mô phỏng…", max_entries=8)
def run_reservoir(key: str) -> dict:
    r = sr.run_simulation(json.loads(key))
    r.pop("qc")  # flags and health are already in states
    return r


@st.cache_data(show_spinner="Đang đọc lần chạy HYDRUS…", max_entries=8)
def run_hydrus(key: str) -> dict:
    return sr.run_hydrus(json.loads(key))


def label(fig, title):
    """MÔ PHỎNG on the figure and on every subplot title (gate G4)."""
    for a in fig.layout.annotations:
        if not a.text.startswith(SIM):
            a.text = f"{SIM} · {a.text}"
    fig.update_layout(title=dict(text=f"{SIM} · {title}", x=0, font=dict(size=13)),
                      margin=dict(l=10, r=10, t=90, b=10), legend=dict(orientation="h", y=-0.02, yanchor="top"))  # under the plot: above it covered the titles
    return fig


def time_bar(key, t0, t1, step, default=None):
    """Slider and play toggle, as the Phát lại / Nút pages (own keys)."""
    t0, t1 = t0.tz_convert(None).to_pydatetime(), t1.tz_convert(None).to_pydatetime()
    tkey = f"{key}_t"
    if tkey not in st.session_state or not (t0 <= st.session_state[tkey] <= t1):
        st.session_state[tkey] = default.tz_convert(None).to_pydatetime() if default is not None else t0
    if st.session_state.get(f"{key}_play"):
        st.session_state[tkey] = min(st.session_state[tkey] + step * SPEEDS[st.session_state.get(f"{key}_speed", "1 giờ")], t1)
    a, b, c = st.columns([6, 1, 1])
    t = a.slider("Thời điểm (UTC)", min_value=t0, max_value=t1, step=step, key=tkey, format="YYYY-MM-DD HH:mm")
    b.toggle("Chạy", key=f"{key}_play")
    c.selectbox("Tốc độ", list(SPEEDS), index=1, key=f"{key}_speed", label_visibility="collapsed")
    return pd.Timestamp(t, tz="UTC"), t >= t1


def downloads(r, prefix):
    a, b, c = st.columns(3)
    a.download_button("Tải sensor.csv", r["sensor"].to_csv(index=False, lineterminator="\n"), f"{prefix}_sensor.csv",
                      "text/csv", help="Chuỗi đo có nhiễu và mất gói (SIMULATED_SENSOR); không có nhãn ẩn.")
    b.download_button("Tải truth.csv", r["truth"].to_csv(index=False, lineterminator="\n"), f"{prefix}_truth.csv",
                      "text/csv", help=f"Trạng thái ẩn ({HIDDEN}).")
    c.download_button("Tải config.json", json.dumps(r["config"], ensure_ascii=False, indent=2, default=str),
                      f"{prefix}_config.json", "application/json", help="Mọi thông số, nguồn, seed, SHA256 đầu vào.")


def sources(rows):
    st.subheader("Thông số và nguồn")
    st.dataframe(pd.DataFrame(rows).rename(columns={"parameter": "Thông số", "value": "Giá trị", "source": "Nguồn"}),
                 hide_index=True, width="stretch")
    st.markdown("**Tài liệu**\n\n" + "\n".join(f"- {sr.REFS[k]}: {sr.REF_USE[k]}" for k in sr.REFS))


def window(df, col, t, full):
    return df if full else df[(df[col] >= t - WINDOW) & (df[col] <= t + WINDOW)]


# ----------------------------------------------------------------------------- reservoir mode
def reservoir():
    sb = st.sidebar
    lo, hi = sr.gpm_range()
    rain = sb.radio("Nguồn mưa", ("gpm", "markov"), key="sim_rain",
                    format_func={"gpm": f"GPM {sr.SITE} (HISTORICAL_REMOTE_SENSING)", "markov": "Markov (mô phỏng)"}.get)
    n_days = sb.slider("Số ngày", *sr.DAYS, value=60, key="sim_days")
    start = sb.date_input("Ngày bắt đầu (GPM)", value=date(2017, 6, 15), min_value=lo.date(),
                          max_value=(hi - pd.Timedelta(days=n_days - 1)).date(), key="sim_start",
                          disabled=rain != "gpm")
    i = sb.number_input("Chỉ số nút i (0–47)", 0, 47, 24, key="sim_i")
    seed_base = sb.number_input("seed_base", 0, 10_000_000, 9950, key="sim_seed")
    qc = sb.radio("Cấu hình QC", tuple(sr.QC), key="sim_qc")
    rule = sb.radio("Quy tắc độ ẩm", sr.RULES, key="sim_rule")
    sp = sb.radio("Lớp không gian", (*sr.SPATIAL, "Tra theo tọa độ (lsa2_8)"), index=1, key="sim_sp")
    lon = lat = None
    if sp not in sr.SPATIAL:
        lon = sb.number_input("Kinh độ", value=104.08, format="%.5f", key="sim_lon")
        lat = sb.number_input("Vĩ độ", value=21.81, format="%.5f", key="sim_lat")
    with sb.expander("Tiêm lỗi (tùy chọn)"):
        loss = st.slider("Mất gói thêm (%)", 0, 30, 0, key="sim_loss")
        stuck = None
        if st.checkbox("Đoạn kẹt giá trị", key="sim_stuck"):
            s_sensor = st.selectbox("Cảm biến", sr.STUCK_SENSORS, index=2, key="sim_stuck_sensor")
            s_day = st.number_input("Bắt đầu: ngày thứ", 0, n_days - 1, min(10, n_days - 1), key="sim_stuck_day")
            s_len = st.number_input("Độ dài (giờ)", 1, 24 * n_days, 48, key="sim_stuck_len")
            stuck = {"sensor": s_sensor, "start_bin": int(s_day) * 144, "n_bins": int(s_len) * 6}
    params = {"rain": rain, "start_date": str(start), "i": int(i), "seed_base": int(seed_base), "n_days": int(n_days),
              "qc": qc, "rule": rule, "spatial": sp if sp in sr.SPATIAL else "Medium", "lon": lon, "lat": lat,
              "loss_extra": loss / 100, "stuck": stuck}
    r = run_reservoir(json.dumps(params, sort_keys=True))
    s, ns, node = r["summary"], r["states"], r["node"]
    st.info(NO_AI)
    t, at_end = time_bar("sim", ns["timestamp"].iloc[0], ns["timestamp"].iloc[-1], timedelta(minutes=10),
                         pd.Timestamp(s["wsr_first_utc"]) if s["wsr_first_utc"] else None)
    k = int(ns["timestamp"].searchsorted(t, side="right") - 1)
    c = st.columns(5)
    c[0].metric("Mức hiện tại", ns["level"].iloc[k], help=f"Lớp không gian {s['spatial']['class']} ({s['spatial']['source']})")
    c[1].metric("Mất gói (cả cửa sổ)", f"{data.num(100 * s['loss_share'])} %",
                help=f"simulator {data.num(100 * s['loss_share_simulator'])} %, tiêm thêm {s['n_extra_lost']} ô")
    c[2].metric(f"t_f ({HIDDEN})", pd.Timestamp(s["t_f_utc"]).strftime("%d/%m %H:%M") if s["failed"] else "không phá hủy")
    c[3].metric("WSR bật lần đầu", pd.Timestamp(s["wsr_first_utc"]).strftime("%d/%m %H:%M") if s["wsr_first_utc"] else "—")
    c[4].metric("Lead WSR → t_f (h)", data.num(s["lead_wsr_to_t_f_h"]) if s["lead_wsr_to_t_f_h"] is not None else "—")
    if s["spatial"]["class"] not in sr.SPATIAL:
        st.caption(f"Tọa độ ngoài lớp 1–3 của lsa2_8: lớp `{s['spatial']['class']}`, mức `SPATIAL_UNKNOWN`.")
    elif s["spatial"]["outside_training_domain"]:
        st.caption("Tọa độ nằm ngoài miền huấn luyện của lsa2_8 (OUTSIDE_TRAINING_DOMAIN).")
    full = st.toggle("Vẽ cả chuỗi (chậm hơn)", key="sim_full", help="Mặc định vẽ ±7 ngày quanh thời điểm đang chọn.")
    w = window(ns, "timestamp", t, full)
    sl = w.set_index("timestamp")[["level"]].rename(columns={"level": f"SITE_{s['spatial']['class'].upper()}"})
    fig = charts.node_figure(w, sl, "SIM", t_mark=t, height_per_row=95)
    st.plotly_chart(label(fig, f"nút {s['node_id']} (seed {s['seed']}), QC {r['params']['qc']}, quy tắc "
                               f"{r['params']['rule']}"), width="stretch", config={"displaylogo": False}, key="sim_fig")
    st.markdown("<br>".join([charts.legend_html(charts.FLAG_COLORS, "Cờ QC"),
                             charts.legend_html(charts.HEALTH_COLORS, "Health"),
                             charts.legend_html(charts.ALARM_COLORS, "Alarm")]), unsafe_allow_html=True)
    tr = window(r["truth"], "timestamp_utc", t, full)
    h = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12,
                      subplot_titles=[f"θ thật 20/40/60 cm (%) · {HIDDEN}",
                                      f"Biến dạng D (mm), vạch D_fail · {HIDDEN}"])
    x = charts.ms(tr["timestamp_utc"])
    for d, col in (("20", "#9ECAE1"), ("40", "#4292C6"), ("60", "#08306B")):
        h.add_trace(go.Scatter(x=x, y=charts.f32(tr[f"theta_{d}"]), name=f"θ {d} cm", line=dict(width=1, color=col)), 1, 1)
    h.add_trace(go.Scatter(x=x, y=charts.f32(tr["D_mm"]), name="D", line=dict(width=1, color="#636363")), 2, 1)
    h.add_hline(y=float(node.params["def_Dfail_mm"]), line=dict(color="#B2182B", dash="dot", width=1), row=2, col=1)
    h.add_vline(x=float(charts.ms([t])[0]), line=dict(color="#000000", width=1))
    if s["failed"]:
        h.add_vline(x=float(charts.ms([pd.Timestamp(s["t_f_utc"])])[0]), line=dict(color="#B2182B", width=1, dash="dash"))
    for i_ in (1, 2):
        h.update_xaxes(type="date", row=i_, col=1)
    h.update_layout(height=420)
    st.plotly_chart(label(h, f"trạng thái ẩn của simulator ({HIDDEN}); vạch đỏ đứt: t_f"), width="stretch",
                    config={"displaylogo": False}, key="sim_hidden")
    st.caption(f"Provenance: nút `SIMULATED_SENSOR` (truyền `SIMULATED_REPLAY`); mưa `{ns['rain_provenance'].iloc[0]}`; "
               f"lỗi tiêm vào là mô phỏng; θ, D, t_f là trạng thái của mô hình bể chứa. {LIMITS}")
    st.subheader("Tóm tắt")
    st.dataframe(pd.DataFrame([{"mục": k, "giá trị": str(v)} for k, v in s.items()]), hide_index=True, width="stretch")
    downloads(r, f"m16_6_reservoir_{s['node_id']}")
    sources(r["config"]["sources"])
    return at_end


# ----------------------------------------------------------------------------- HYDRUS mode
def hydrus():
    if not sr.hydrus_available():
        st.warning("Chế độ HYDRUS cần `results/m14_7/` và `results/m14_8/` trên máy; không tìm thấy.")
        return True
    sb = st.sidebar
    runs = sr.hydrus_runs()
    split = sb.selectbox("Tập", sorted(runs["split"].unique()), index=sorted(runs["split"].unique()).index("CONFIRM"),
                         key="hyd_split")
    names = runs.loc[runs["split"] == split, "name"].tolist()
    default = "TT_ROSETTA3_Ks1_B2p_150_ET0_2008"
    run = sb.selectbox("Lần chạy (vị trí, đất, cột, năm)", names, index=names.index(default) if default in names else 0,
                       key=f"hyd_run_{split}")
    node_k = sb.selectbox("Nút", [-1, 0, 1, 2, 3, 4], index=1, key="hyd_k",
                          format_func=lambda k: "không nhiễu (100 θ)" if k < 0 else f"k = {k}")
    pset = sb.radio("Bộ (c′, φ′)", ("grid", "sapa"), key="hyd_set",
                    format_func={"grid": "lưới m14_2 (giả định)", "sapa": "Sa Pa, Tran et al. 2021"}.get)
    m2 = sr.hydrus_modules().M2
    c_kpa, phi = sr.MAIN_CELL["c_kpa"], sr.MAIN_CELL["phi_deg"]
    if pset == "grid":
        c_kpa = sb.selectbox("c′ (kPa)", m2.C_KPA, index=m2.C_KPA.index(c_kpa), key="hyd_c")
        phi = sb.selectbox("φ′ (°)", m2.PHI_DEG, index=m2.PHI_DEG.index(phi), key="hyd_phi")
    beta_q = sb.selectbox("β (phân vị độ dốc SRTM)", m2.BETA_Q, index=m2.BETA_Q.index(sr.MAIN_CELL["beta_q"]),
                          key="hyd_beta", format_func=lambda q: f"p{q}")
    col = runs.loc[runs["name"] == run, "column"].iloc[0]
    zs = list(m2.SLIP_CM[col])
    z = sb.selectbox("Chiều sâu mặt trượt z (cm)", zs, index=len(zs) - 1, key=f"hyd_z_{col}")
    params = {"run": run, "node_k": int(node_k), "set": pset, "c_kpa": float(c_kpa), "phi_deg": float(phi),
              "beta_q": int(beta_q), "z_cm": int(z)}
    r = run_hydrus(json.dumps(params, sort_keys=True))
    hr, s, grid = r["hourly"], r["summary"], pset == "grid"
    st.caption(NO_TILT)
    if not grid:
        st.warning("Bộ Sa Pa (c′ 11,1 kPa, φ′ 15°, Tran et al. 2021) nằm ngoài lưới mà nhãn, τ và kết quả m14_x dùng: "
                   "trang chỉ hiện FS và đợt FS < 1, không hiện chỉ số cảnh báo nào. Đất của HYDRUS vẫn là đất của lần "
                   "chạy (Rosetta / Carsel–Parrish), không phải đất Sa Pa; chỉ c′, φ′ lấy từ Tran 2021.")
    first = s["fs_lt_1_starts_utc"][0] if s["fs_lt_1_starts_utc"] else None
    t, at_end = time_bar("hyd", hr["timestamp_utc"].iloc[0], hr["timestamp_utc"].iloc[-1], timedelta(hours=1),
                         pd.Timestamp(first) - pd.Timedelta(hours=48) if first else None)
    k = int(hr["timestamp_utc"].searchsorted(t, side="right") - 1)
    c = st.columns(4)
    c[0].metric(f"FS tại thời điểm ({HIDDEN})", data.num(float(hr["fs"].iloc[k]), 3))
    c[1].metric("Số đợt FS < 1 (cả mùa)", len(s["fs_lt_1_starts_utc"]))
    if grid:
        c[2].metric("WSR bật lần đầu", pd.Timestamp(s["wsr_first_utc"]).strftime("%d/%m %H:%M") if s["wsr_first_utc"] else "—")
        c[3].metric("R7 p (chạy song song)", data.num(float(hr["p_R7"].iloc[k]), 4), help=f"nguồn: {s['r7_source']}")
    full = st.toggle("Vẽ cả mùa (chậm hơn)", key="hyd_full", help="Mặc định vẽ ±7 ngày quanh thời điểm đang chọn.")
    w = window(hr, "timestamp_utc", t, full)
    sn = window(r["sensor"], "timestamp_utc", t, full)
    depths = [int(x.split("_")[1]) for x in hr if x.startswith("theta_")]
    rows = [("rain", "Mưa giờ (mm) · IMERG HISTORICAL_REMOTE_SENSING (tổng ngày m14_5)"),
            ("theta", f"θ theo độ sâu (v/v) · trạng thái HYDRUS, không nhiễu, xem như piezometer/tensiometer lý tưởng · {HIDDEN}"),
            ("psi", f"Áp lực nước lỗ rỗng ψ (kPa) theo độ sâu · trạng thái HYDRUS, không nhiễu, xem như piezometer/tensiometer lý tưởng · {HIDDEN}"),
            ("node", f"Độ ẩm đo của nút {'không nhiễu' if node_k < 0 else f'k = {node_k}'} 20/40/60 cm (%) · SIMULATED_SENSOR (nhiễu, mất gói)"),
            ("fs", f"FS(t) z = {z} cm, c′ {c_kpa}, φ′ {phi}, β p{beta_q}; vạch 1,3 và 1,0; ▼ bắt đầu đợt FS < 1 · {HIDDEN}")]
    if grid:
        rows += [("r7", "R7 p theo giờ, vạch τ sớm / cao · chạy song song, không dùng cho mức"),
                 ("alarm", "Alarm WSR / R7 sớm / R7 cao (thô)")]
    hts = {"rain": 0.8, "theta": 1.2, "psi": 1.2, "node": 1.2, "fs": 1.2, "r7": 1, "alarm": 0.6}
    fig = make_subplots(rows=len(rows), cols=1, shared_xaxes=True, vertical_spacing=0.04,
                        subplot_titles=[x for _, x in rows], row_heights=[hts[kk] for kk, _ in rows])
    rr = {kk: i + 1 for i, (kk, _) in enumerate(rows)}
    x = charts.ms(w["timestamp_utc"])
    pal = ["#c6dbef", "#9ecae1", "#6baed6", "#4292c6", "#2171b5", "#08519c", "#08306b"]
    fig.add_trace(go.Bar(x=x, y=charts.f32(w["rain_mm"]), name="mưa giờ", marker_color="#6BAED6"), rr["rain"], 1)
    for j, d in enumerate(depths):
        fig.add_trace(go.Scatter(x=x, y=charts.f32(w[f"theta_{d}"]), name=f"θ {d} cm", legendgroup=f"d{d}",
                                 line=dict(width=1, color=pal[j % 7])), rr["theta"], 1)
        fig.add_trace(go.Scatter(x=x, y=charts.f32(w[f"psi_kpa_{d}"]), name=f"ψ {d} cm", legendgroup=f"d{d}",
                                 showlegend=False, line=dict(width=1, color=pal[j % 7])), rr["psi"], 1)
    xs = charts.ms(sn["timestamp_utc"])
    Line = go.Scattergl if len(sn) > 5000 else go.Scatter  # noqa: N806
    for d, cc in (("20", "#9ECAE1"), ("40", "#4292C6"), ("60", "#08306B")):
        fig.add_trace(Line(x=xs, y=charts.f32(sn[f"soil_moisture_{d}cm"]), name=f"nút {d} cm",
                           line=dict(width=1, color=cc)), rr["node"], 1)
    fig.add_trace(go.Scatter(x=x, y=charts.f32(w["fs"]), name="FS", line=dict(width=1, color="#000000")), rr["fs"], 1)
    for yv, dash in ((1.3, "dot"), (1.0, "dash")):
        fig.add_hline(y=yv, line=dict(color="#B2182B", dash=dash, width=1), row=rr["fs"], col=1)
    st_ = w[w["fs_lt_1_start"]]
    fig.add_trace(go.Scatter(x=charts.ms(st_["timestamp_utc"]), y=charts.f32(st_["fs"]), mode="markers",
                             name="bắt đầu FS < 1", marker=dict(symbol="triangle-down", size=10, color="#B2182B")),
                  rr["fs"], 1)
    if grid:
        fig.add_trace(go.Scatter(x=x, y=charts.f32(w["p_R7"]), name="R7 p", line=dict(width=1, color="#8B7355")),
                      rr["r7"], 1)
        for name, tau in sr.r7_selected().items():
            fig.add_hline(y=tau, line=dict(color="#8B7355", dash="dot" if name == "sớm" else "dash", width=1),
                          row=rr["r7"], col=1)
        al = {"WSR": w["wsr_alarm"], "R7 sớm": w["r7_alarm_sớm"], "R7 cao": w["r7_alarm_cao"]}
        charts._strip(fig, rr["alarm"], x, {kk: v.map({True: "bật", False: "tắt"}) for kk, v in al.items()},
                      charts.ALARM_COLORS)
    fig.add_vline(x=float(charts.ms([t])[0]), line=dict(color="#000000", width=1))
    for i_ in range(1, len(rows) + 1):
        fig.update_xaxes(type="date", showticklabels=i_ == len(rows), row=i_, col=1)
    fig.update_layout(height=int(110 * sum(hts[kk] for kk, _ in rows)) + 120, hovermode="x unified")
    for a in fig.layout.annotations:
        a.font, a.x, a.xanchor = dict(size=11), 0, "left"
    st.plotly_chart(label(fig, f"HYDRUS {run}"), width="stretch", config={"displaylogo": False}, key="hyd_fig")
    st.caption("Provenance: θ, ψ, FS là đầu ra mô hình HYDRUS-1D + FS mái dốc vô hạn (SIMULATED); nút `SIMULATED_SENSOR` "
               "(dải nhiễu Pukrongta); mưa IMERG `HISTORICAL_REMOTE_SENSING`; R7 là đầu ra mô hình, chạy song song, "
               "không đi vào mức hiển thị. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật.")
    if grid and s["leads_h"]:
        st.subheader("Lead đến các đợt FS < 1 (cửa sổ 72 h trước)")
        st.dataframe(pd.DataFrame(s["leads_h"]), hide_index=True, width="stretch")
    downloads(r, f"m16_6_hydrus_{run}_k{node_k}")
    sources(r["config"]["sources"])
    return at_end


st.title("Mô phỏng")
st.caption("Trang duy nhất gọi hàm của `src/` (m16_6); các trang khác chỉ đọc gói dữ liệu. " + LIMITS)
if "sim_mode" not in st.session_state and st.query_params.get("mode") == "hydrus":  # screenshots (run_m16_6_sim_page)
    st.session_state["sim_mode"] = MODES[1]
mode = st.sidebar.radio("Chế độ", MODES, key="sim_mode")
st.sidebar.markdown(f"**Chế độ đang dùng:** {mode}")
done = reservoir() if mode == MODES[0] else hydrus()
key = "sim" if mode == MODES[0] else "hyd"
if st.session_state.get(f"{key}_play") and not done:
    time.sleep(0.5)
    st.rerun()
