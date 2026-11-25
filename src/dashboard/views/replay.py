"""Phát lại TT 10/2017: steps through m16_1_milestones.csv, placeholder and m12_30 QC dicts side by side (rule wsr)."""
import pandas as pd
import streamlit as st

from src.dashboard import charts, data

SCEN, RULE, NODE = "TT_2017", "wsr", "HYD_TT_2017_k0"
QCS = ("PLACEHOLDER_UNCALIBRATED", "CALIBRATED_THIRD_PARTY_M12_30")
LOOK_BEFORE, LOOK_AFTER = pd.Timedelta(hours=96), pd.Timedelta(hours=24)

st.title("Phát lại TT 10/2017")
st.caption(f"Kịch bản `{SCEN}`, nút `{NODE}`, quy tắc `{RULE}`, hai dict QC cạnh nhau; trang này không dùng bộ lọc "
           f"kịch bản / QC của thanh bên. Nguồn: `m16_1_milestones.csv`, `m16_1_level_durations.csv`.")

ms = data.milestones()
dur = data.durations()
steps = data.replay_steps(ms)
low = {q: data.replay_row(ms, q, ("LEVEL_GE_ADVISORY_FIRST", "TT_SITE_LOW"))["lead_h"] for q in QCS}
t_fs = data.replay_row(ms, QCS[0], ("T_FS", None))["t_fs_utc"]
st.metric("t_FS (FS < 1 của mô hình m14_2)", f"{pd.Timestamp(t_fs):%d/%m/%Y %H:%M} UTC")
st.info(f"Lead 72 h ở vị trí HIGH và MEDIUM đến từ bản đồ (lớp không gian một mình đã cho WATCH và ADVISORY từ đầu "
        f"cửa sổ), không từ cảm biến. Chỉ lead ở vị trí LOW ({low[QCS[0]]} h với placeholder / {low[QCS[1]]} h với "
        f"m12_30) đến từ WSR.")

if "replay_step" not in st.session_state:
    q = st.query_params.get("step")
    st.session_state["replay_step"] = int(q) if q and q.isdigit() and int(q) < len(steps) else 0
k = st.select_slider("Mốc", options=list(range(len(steps))), key="replay_step",
                     format_func=lambda i: f"{i + 1}. {steps[i][0]}" + (f" · {steps[i][1]}" if steps[i][1] else ""))
step = steps[k]
st.markdown(f"**Bước {k + 1}/{len(steps)}:** {data.MILESTONE_TEXT[step[0]].format(site=step[1])}")

fs = data.truth()
t_fs_ts = fs.loc[fs["is_t_fs"], "timestamp_utc"].iloc[0]
lo, hi = t_fs_ts - LOOK_BEFORE, t_fs_ts + LOOK_AFTER
cols = st.columns(2)
for col, qc in zip(cols, QCS):
    with col:
        st.subheader(qc)
        r = data.replay_row(ms, qc, step)
        st.metric("Thời điểm của mốc (UTC)", r["time_utc"])
        a, b = st.columns(2)
        a.metric("Lead đến t_FS (h)", r["lead_h"] or "—")
        b.metric("health_ok tại ô", r["health_ok"] or "—")
        if r["value"]:
            st.caption(f"Giá trị tại mốc: {r['value']}")
        h, tot, share = data.season_share(dur, SCEN, qc, RULE, "NODE_DEGRADED", "TT_SITE_HIGH")
        st.metric("Tỷ lệ NODE_DEGRADED cả mùa (quy tắc wsr)", f"{data.num(100 * share)} %",
                  help=f"{data.num(h)} / {data.num(tot)} h; như nhau ở mọi vị trí")
        tl = data.timeline(SCEN, qc, RULE, NODE)
        if r["bin"] is not None:
            at = data.levels_at(tl, pd.Timestamp(ms.loc[(ms["qc_thresholds"] == qc) & (ms["bin"] == r["bin"]),
                                                        "bin_timestamp_utc"].iloc[0]))
            st.markdown("Mức tại mốc: " + " · ".join(f"{s.replace('TT_SITE_', '')} **{v}**" for s, v in at.items()))
        w = tl[(tl["timestamp"] >= lo) & (tl["timestamp"] <= hi)]
        t_mark = pd.Timestamp(ms.loc[(ms["qc_thresholds"] == qc) & (ms["bin"] == r["bin"]), "bin_timestamp_utc"]
                              .iloc[0]) if r["bin"] is not None else None
        fw = fs[(fs["timestamp_utc"] >= lo) & (fs["timestamp_utc"] <= hi)]
        fig = charts.node_figure(data.node_series(w), data.site_levels(w), SCEN, t_mark=t_mark, fs=fw, t_fs=t_fs_ts,
                                 height_per_row=62)
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False}, key=f"replay_{qc}")
        st.caption("Provenance: nút `SIMULATED_SENSOR`; mưa `HISTORICAL_REMOTE_SENSING` (GPM); lớp không gian "
                   "`HISTORICAL_EVENT`; FS là đầu ra mô hình m14_2. Cửa sổ vẽ: t_FS − 96 h đến t_FS + 24 h.")
        st.dataframe(pd.DataFrame([data.replay_row(ms, qc, s) for s in steps])
                     [["milestone", "site_id", "time_utc", "lead_h", "value", "health_ok"]],
                     hide_index=True, key=f"table_{qc}")

# m16_5: WSR and the HGB shadow run side by side (descriptive, one node, one season; HGB is not in the levels)
if data.model_available():
    st.subheader(f"{data.SHADOW_NAME} · so với WSR")
    mm, su = data.model_milestones(), data.model_summary().set_index("detector")
    lead = {m: mm.loc[mm["milestone"] == m, "lead_h"].iloc[0] for m in ("WSR_ON_FIRST", "HGB_ON_FIRST")}
    a, b = st.columns(2)
    a.metric("Lead WSR_ON_FIRST đến t_FS (h)", "—" if pd.isna(lead["WSR_ON_FIRST"]) else data.num(lead["WSR_ON_FIRST"]))
    b.metric("Lead HGB_ON_FIRST đến t_FS (h)", "—" if pd.isna(lead["HGB_ON_FIRST"]) else data.num(lead["HGB_ON_FIRST"]))
    a.metric("Giờ bật cả mùa, WSR (alarm thô, placeholder)", data.num(su.loc["WSR", "hours_on"]),
             help=f"{data.num(su.loc['WSR', 'hours_on_per_30d'])} giờ / 30 ngày; {int(su.loc['WSR', 'n_episodes'])} đợt")
    b.metric("Giờ bật cả mùa, HGB (τ i = 27)", data.num(su.loc["HGB", "hours_on"]),
             help=f"{data.num(su.loc['HGB', 'hours_on_per_30d'])} giờ / 30 ngày; {int(su.loc['HGB', 'n_episodes'])} đợt")
    st.caption(f"{data.SHADOW_CAPTION} Số trên đây là {su.loc['HGB', 'note']}. Nguồn: `m16_5_milestones.csv`, "
               "`m16_5_season_summary.csv`; nút `SIMULATED_SENSOR`, p là đầu ra mô hình (`MODEL_OUTPUT`).")
