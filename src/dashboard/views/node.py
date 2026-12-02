"""Nút: values, rain, tilt, QC/health strips, alarms and fused levels of the selected node on one time axis.

m16_5: switch "Hiện HGB chạy song song" (off by default, TT_2017 only) adds the HGB shadow layer next to WSR; it never
changes the levels. ?hgb=1 sets the switch on the first run of a session (page timing, m16_5 D11)."""
import pandas as pd
import streamlit as st

from src.dashboard import charts, data, ui

WINDOW = pd.Timedelta(days=7)

sel = st.session_state["sel"]
st.title("Nút")
ui.context_line(sel)

tl = data.timeline(sel["scenario"], sel["qc"], sel["rule"], sel["node"])
ns = data.node_series(tl)
sl = data.site_levels(tl)
fs = t_fs = None
if sel["scenario"] == "TT_2017":
    fs = data.truth()
    t_fs = fs.loc[fs["is_t_fs"], "timestamp_utc"].iloc[0]
full = st.toggle("Vẽ cả chuỗi (chậm hơn)", key="node_full",
                  help="Mặc định vẽ 14 ngày quanh thời điểm đang chọn ở độ phân giải 10 phút đầy đủ.")
model = None
if data.model_available() and sel["scenario"] == data.SHADOW_SCENARIO:
    if "node_shadow" not in st.session_state:
        st.session_state["node_shadow"] = st.query_params.get("hgb") == "1"
    st.caption("HGB (H5) là mô hình đã biết hưởng lợi từ rò rỉ mưa (m14_6 D17): mưa ngày chia đều lộ tổng ngày ở giờ 0 UTC.")  # m16_6
    if st.toggle("Hiện HGB chạy song song", key="node_shadow",
                 help="Tầng so sánh, không dùng cho mức hiển thị; WSR là luật chính."):
        model = data.model_scores(sel["scenario"], sel["node"])
        if model.empty:
            st.caption(f"Nút `{sel['node']}` không có điểm HGB (m16_5 chỉ chấm nút HYD_TT_2017_k0).")
            model = None
elif data.model_available():
    st.caption(data.SHADOW_REASON[sel["scenario"]])
if not full:  # draw window only (m16_2 D-list); every bin stays in the pack, the slider moves the window
    lo, hi = sel["t"] - WINDOW, sel["t"] + WINDOW
    ns = ns[(ns["timestamp"] >= lo) & (ns["timestamp"] <= hi)]
    sl = sl[(sl.index >= lo) & (sl.index <= hi)] if not sl.empty else sl
    fs = fs[(fs["timestamp_utc"] >= lo) & (fs["timestamp_utc"] <= hi)] if fs is not None else None
    t_fs = t_fs if t_fs is not None and lo <= t_fs <= hi else None
    if model is not None:
        model = model[(model["timestamp"] >= lo) & (model["timestamp"] <= hi)]
        model = model if not model.empty else None
    st.caption(f"Đang vẽ {sel['t'] - WINDOW:%Y-%m-%d %H:%M} đến {sel['t'] + WINDOW:%Y-%m-%d %H:%M} UTC (±7 ngày, mọi ô "
               f"10 phút). Kéo thanh thời gian hoặc bật \"Vẽ cả chuỗi\" để xem phần còn lại.")
fig = charts.node_figure(ns, sl, sel["scenario"], t_mark=sel["t"], fs=fs, t_fs=t_fs, model=model)
st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
if model is not None:
    st.caption(data.SHADOW_CAPTION)

prov = ns["provenance"].iloc[0]
src = [f"nút `{prov}` (truyền `{ns['transmission'].iloc[0]}`)"]
if ns["rain_provenance"].notna().any():
    src.append(f"mưa `{ns['rain_provenance'].dropna().iloc[0]}` ({ns['rain_source'].dropna().iloc[0]})")
if sel["scenario"] != "PUKRONGTA":
    src.append("lớp không gian `HISTORICAL_EVENT` (lsa2_8)")
if fs is not None:
    src.append("FS: đầu ra mô hình m14_2 (HYDRUS-1D, cấu hình chính), không phải đo đạc")
    src.append("mưa 10 phút của TT_2017 là mưa giờ HYDRUS (GPM ngày / 24) đặt vào ô đầu của mỗi giờ (m15_2 D3)")
st.caption("Provenance: " + "; ".join(src) + ". Vạch đen liền: thời điểm đang chọn" +
           ("; vạch đỏ đứt: t_FS." if fs is not None else "."))
st.markdown("<br>".join([charts.legend_html(charts.FLAG_COLORS, "Cờ QC"),
                         charts.legend_html(charts.HEALTH_COLORS, "Health")] +
                        ([charts.legend_html(charts.ALARM_COLORS, "Alarm")] if sel["scenario"] != "PUKRONGTA" else []) +
                        ([charts.legend_html(charts.SHADOW_COLORS, data.SHADOW_NAME)] if model is not None else [])),
            unsafe_allow_html=True)
if sel["scenario"] != "PUKRONGTA":
    ui.level_legend()
else:
    st.caption("PUKRONGTA: chỉ có giá trị, QC và health (dữ liệu Thái Lan, mùa khô); không có vị trí, mức ghép hay WSR.")
