"""Shared Streamlit pieces of the m16_2 test dashboard: banner, sidebar selection, colour helpers.

The selection (scenario, QC dict, moisture rule, node, time) lives in st.session_state["sel"]; pages only read it.
"""
from datetime import timedelta

import pandas as pd
import streamlit as st

from src.dashboard import data

STEP = timedelta(minutes=10)
SPEEDS = {"10 phút": 1, "1 giờ": 6, "6 giờ": 36}  # per play step


def banner():
    st.warning(data.BANNER, icon="⚠️")


def _init_from_query():
    """Optional ?scenario=&qc= on the first run of a session (used by the G4 screenshots)."""
    if "scenario" not in st.session_state:
        q = st.query_params
        if q.get("scenario") in data.SCENARIOS:
            st.session_state["scenario"] = q["scenario"]
        if q.get("qc") in ("PLACEHOLDER_UNCALIBRATED", "CALIBRATED_THIRD_PARTY_M12_30"):
            st.session_state["qc"] = q["qc"]


def sidebar() -> dict:
    _init_from_query()
    opts = data.options()
    sb = st.sidebar
    sb.header("Bộ lọc")
    scen = sb.selectbox("Kịch bản", data.SCENARIOS, key="scenario", format_func=data.SCENARIO_LABEL.get)
    o = opts[scen]
    qc = sb.radio("Cấu hình QC", o["qc"], key="qc")
    if len(o["rules"]) > 1:
        rule = sb.radio("Quy tắc độ ẩm", o["rules"], key=f"rule_{scen}",
                        help="wsr: Medium = WSR (độ ẩm 60 cm gần mức cao nhất 30 ngày và mưa 72 h ≥ r); "
                             "w1: Medium = W1 (so sánh)")
    else:
        rule = o["rules"][0]
        sb.caption(f"Quy tắc độ ẩm: `{rule}` (kịch bản này không có mưa mm nên không có WSR)")
    node = sb.selectbox("Nút", o["nodes"], key=f"node_{scen}")
    t0, t1 = [x.tz_convert(None).to_pydatetime() for x in o["t_range"][node]]
    tkey = f"t_{scen}_{node}"
    if tkey not in st.session_state:
        d = pd.Timestamp(data.DEFAULT_T.get(scen, t0)).to_pydatetime()
        st.session_state[tkey] = min(max(d, t0), t1)
    if st.session_state.get("playing"):  # advance before the slider is drawn
        st.session_state[tkey] = min(st.session_state[tkey] + STEP * SPEEDS[st.session_state.get("speed", "1 giờ")], t1)
    t = sb.slider("Thời điểm (UTC)", min_value=t0, max_value=t1, step=STEP, key=tkey, format="YYYY-MM-DD HH:mm")
    c1, c2 = sb.columns(2)
    c1.toggle("Phát", key="playing")
    c2.selectbox("Tốc độ", list(SPEEDS), index=1, key="speed", label_visibility="collapsed")
    sb.markdown(f"**Dict QC đang dùng:** `{qc}`")
    sel = {"scenario": scen, "qc": qc, "rule": rule, "node": node, "t": pd.Timestamp(t, tz="UTC"),
           "t_end": t >= t1}
    st.session_state["sel"] = sel
    return sel


def context_line(sel):
    st.caption(f"Kịch bản `{sel['scenario']}` · dict QC `{sel['qc']}` · quy tắc `{sel['rule']}` · nút `{sel['node']}` · "
               f"thời điểm {sel['t']:%Y-%m-%d %H:%M} UTC")


def swatch(color, label, border=None):
    b = f"border:3px solid {border};" if border else "border:1px solid #999;"
    return (f"<span style='display:inline-block;width:14px;height:14px;background:{color};{b}"
            f"vertical-align:middle;margin-right:6px;border-radius:2px'></span>{label}")


def level_legend():
    lv = data.levels()
    st.markdown("&nbsp;&nbsp;".join(swatch(v["color"], f"{k} ({v['name']})") for k, v in lv.items()),
                unsafe_allow_html=True)
