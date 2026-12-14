"""Nút: values, rain, tilt, QC/health strips, alarms and fused levels of the selected node on one time axis.

m16_7: switch "Hiện AI chạy song song (R7)" (off by default, TT_2017 only) adds a second figure under the node figure:
R7 of m14_7 next to WSR on its own m14_7 run (IMERG rain), never the node of the m16_1 pack; it never changes the
levels. ?ai=1 sets the switch on the first run of a session. The m16_5 HGB layer is no longer drawn."""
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
shadow = False
if data.shadow_available() and sel["scenario"] == data.SHADOW_SCENARIO:
    if "node_shadow" not in st.session_state:
        st.session_state["node_shadow"] = st.query_params.get("ai") == "1"
    shadow = st.toggle(data.AI_TOGGLE, key="node_shadow",
                       help="Hình so sánh riêng bên dưới, không dùng cho mức hiển thị; WSR là luật chính.")
elif data.shadow_available():
    st.caption(data.AI_REASON[sel["scenario"]])
if not full:  # draw window only (m16_2 D-list); every bin stays in the pack, the slider moves the window
    lo, hi = sel["t"] - WINDOW, sel["t"] + WINDOW
    ns = ns[(ns["timestamp"] >= lo) & (ns["timestamp"] <= hi)]
    sl = sl[(sl.index >= lo) & (sl.index <= hi)] if not sl.empty else sl
    fs = fs[(fs["timestamp_utc"] >= lo) & (fs["timestamp_utc"] <= hi)] if fs is not None else None
    t_fs = t_fs if t_fs is not None and lo <= t_fs <= hi else None
    st.caption(f"Đang vẽ {sel['t'] - WINDOW:%Y-%m-%d %H:%M} đến {sel['t'] + WINDOW:%Y-%m-%d %H:%M} UTC (±7 ngày, mọi ô "
               f"10 phút). Kéo thanh thời gian hoặc bật \"Vẽ cả chuỗi\" để xem phần còn lại.")
fig = charts.node_figure(ns, sl, sel["scenario"], t_mark=sel["t"], fs=fs, t_fs=t_fs)
st.plotly_chart(fig, width="stretch", config={"displaylogo": False})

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
                        []),
            unsafe_allow_html=True)
if sel["scenario"] != "PUKRONGTA":
    ui.level_legend()
else:
    st.caption("PUKRONGTA: chỉ có giá trị, QC và health (dữ liệu Thái Lan, mùa khô); không có vị trí, mức ghép hay WSR.")

if shadow:  # m16_7: R7 on its own m14_7 run (plan sections 1, 3)
    card, ser, tr, mst = data.shadow_card(), data.shadow_series(), data.shadow_truth(), data.shadow_milestones()
    nd = card["node"]
    st.subheader(f"{data.AI_NAME} · lần chạy riêng {nd['site']} {nd['year']} (mưa IMERG, m14_7)")
    st.caption(f"Hình này không phải nút `{sel['node']}` ở trên: R7 học trên mưa IMERG trong ngày nên chạy trên lần chạy "
               f"`{nd['run']}`, nút k = {nd['node_k']} (seed {nd['seed']}, tập {nd['split']}); {nd['rule']}.")
    tfs = list(tr.loc[tr["is_t_fs"], "timestamp_utc"])
    if not full and tfs:  # +/-7 days around the first t_FS of the main cell
        lo, hi = tfs[0] - WINDOW, tfs[0] + WINDOW
        ser = ser[(ser["timestamp"] >= lo) & (ser["timestamp"] <= hi)]
        tr = tr[(tr["timestamp_utc"] >= lo) & (tr["timestamp_utc"] <= hi)]
        tfs = [t for t in tfs if lo <= t <= hi]
    st.plotly_chart(charts.shadow_figure(ser, tr, t_fs=tfs), width="stretch", config={"displaylogo": False},
                    key="shadow_fig")
    st.caption(data.AI_CAPTION)
    st.markdown(charts.legend_html(charts.AI_COLORS, "Alarm (thô)"), unsafe_allow_html=True)
    if not mst.empty:
        st.dataframe(mst[["detector", "t_fs_utc", "detected", "lead_h", "on_at_t_fs"]], hide_index=True,
                     key="shadow_ms")
        st.caption("Mốc ở ô chính: lần bật đầu tiên trong 72 h trước t_FS và lead (h), cách chấm của m14_7. Mô tả trên "
                   "một nút, một mùa; số gộp ở m14_7, m14_11 (trang Về hệ thống).")
    su = data.shadow_summary()
    if not su.empty:  # m16_7 D9: this node's season, next to the pooled sentence of the about page
        st.caption("Cả mùa ở lần chạy này (" + str(int(su["n_days_main_cell"].iloc[0])) + " ngày, ô chính, cách chấm "
                   "m14_7): " + "; ".join(f"{r.detector} {int(r.n_false_main_cell)} đợt báo sai, "
                                          f"{data.num(r.hours_on, 1)} giờ bật" for r in su.itertuples())
                   + ". Một nút, một mùa có thể khác số gộp; số gộp ở trang Về hệ thống.")
