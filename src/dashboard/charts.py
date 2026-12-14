"""Plotly figures of the m16_2 dashboard (node page and replay page): values, rain, tilt, QC/health/alarm/level strips.

Every subplot title names the provenance of the series it draws. One figure never mixes SIMULATED_SENSOR and
THIRD_PARTY_SENSOR (one scenario per figure). Values are drawn as stored in the m16_1 pack; nothing is recomputed.
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.dashboard import data

FLAG_COLORS = {"VALID": "#D9D9D9", "STUCK": "#E08214", "OUTLIER": "#B2182B", "MISSING": "#4D4D4D"}
HEALTH_COLORS = {"VALID": "#D9D9D9", "DEGRADED": "#FDB863", "FAILED": "#B2182B", "MISSING": "#4D4D4D"}
ALARM_COLORS = {"tắt": "#F0F0F0", "bật": "#542788", "không có": "#FFFFFF"}
SHADOW_COLOR = "#8B7355"  # m16_5: neutral taupe, not a level, W1, W3 or WSR colour
SHADOW_COLORS = {"tắt": "#F0F0F0", "WSR bật": ALARM_COLORS["bật"], "HGB bật": SHADOW_COLOR, "không có": "#FFFFFF"}
AI_COLORS = {"tắt": "#F0F0F0", "WSR bật": ALARM_COLORS["bật"], "R7 bật": SHADOW_COLOR}  # m16_7, same neutral colour
CHANNELS = (("20", "20 cm"), ("40", "40 cm"), ("60", "60 cm"), ("tilt", "nghiêng"))


def _strip(fig, row, x, rows: dict, colors: dict):
    """Categorical strip: rows {label: array of categories}; colours from colors (unknown -> white)."""
    cats = list(colors) + ["?"]  # "?" = a value without a colour (white)
    cmap = {**colors, "?": "#FFFFFF"}
    labels = list(rows)
    z = np.vstack([pd.Series(v).map({c: i for i, c in enumerate(cats)}).fillna(len(cats) - 1).to_numpy()
                   for v in rows.values()]).astype(np.int8)
    k = len(cats)
    scale = []
    for i, c in enumerate(cats):
        scale += [[i / k, cmap[c]], [(i + 1) / k, cmap[c]]]
    # no per-cell hover text: it made the figure JSON ~3 MB per strip (D-list); the colour legend is under the chart
    fig.add_trace(go.Heatmap(x=x, y=list(range(len(labels))), z=z, zmin=-0.5, zmax=k - 0.5, colorscale=scale, showscale=False,
                             hoverinfo="skip"), row=row, col=1)
    fig.update_yaxes(tickmode="array", tickvals=list(range(len(labels))), ticktext=labels, autorange="reversed",
                     row=row, col=1)  # every row labelled, first row on top


def legend_html(colors: dict, title: str) -> str:
    from src.dashboard.ui import swatch
    return f"<b>{title}:</b> " + "&nbsp;&nbsp;".join(swatch(c, k) for k, c in colors.items())


def ms(ts) -> np.ndarray:
    """Epoch milliseconds (float64): on a date axis Plotly reads numbers as ms, and numpy arrays go as base64."""
    return (pd.DatetimeIndex(ts).as_unit("ns").asi8 // 1_000_000).astype(np.float64)


def f32(v) -> np.ndarray:
    return np.asarray(v, dtype=np.float32)


def node_figure(ns: pd.DataFrame, sl: pd.DataFrame, scenario: str, t_mark=None, fs: pd.DataFrame = None,
                t_fs=None, height_per_row=110, model=None):
    """ns: node rows (data.node_series); sl: timestamp x site levels (data.site_levels); fs: truth table (TT);
    model: m16_5 HGB rows of the same node and window (data.model_scores), drawn as its own layer with WSR on the
    same axis; model=None gives the m16_2 figure."""
    # SVG for a window (fast to draw); WebGL only for long series (> 5000 bins, "Vẽ cả chuỗi")
    Line = go.Scattergl if len(ns) > 5000 else go.Scatter  # noqa: N806
    prov = ns["provenance"].iloc[0]
    rain_prov = ns["rain_provenance"].dropna().iloc[0] if ns["rain_provenance"].notna().any() else None
    third = scenario == "PUKRONGTA"
    x = ms(ns["timestamp"])
    rows = [("soil", f"Độ ẩm đất 20/40/60 cm{'' if third else ', x̃60 và M(t)'} · {prov}")]
    if rain_prov:
        rows += [("rain", f"Mưa 10 phút (mm) · {rain_prov}"), ("r72", f"Mưa 72 h (mm), vạch r = 80 mm · {rain_prov}")]
    rows += [("tilt", f"Nghiêng (°) · {prov}"), ("qc", f"Cờ QC theo kênh · {prov}"), ("health", f"Health theo kênh · {prov}")]
    if not third:
        rows += [("alarm", f"Alarm W1 / W3 / WSR (thô, trước health) · {prov}"),
                 ("level", f"Mức ghép theo vị trí · nút {prov} × bản đồ HISTORICAL_EVENT")]
    if model is not None:
        rows += [("hgb", f"{data.SHADOW_NAME}: xác suất p theo giờ, vạch τ = {model['tau'].iloc[0]:.4f} · "
                         f"MODEL_OUTPUT từ nút {prov}, không dùng cho mức"),
                 ("hgb_alarm", f"{data.SHADOW_NAME}: alarm HGB cạnh alarm WSR (thô) · không dùng cho mức")]
    if fs is not None:
        rows += [("fs", "FS theo giờ, vạch FS = 1 và t_FS · đầu ra mô hình m14_2 (SIMULATED), không phải sạt lở thật")]
    heights = {"soil": 2, "rain": 1, "r72": 1.2, "tilt": 1, "qc": 1.2, "health": 1.2, "alarm": 1, "level": 1, "fs": 1.4,
               "hgb": 1.2, "hgb_alarm": 0.8}
    fig = make_subplots(rows=len(rows), cols=1, shared_xaxes=True, vertical_spacing=0.035,
                        subplot_titles=[t for _, t in rows], row_heights=[heights[k] for k, _ in rows])
    r = {k: i + 1 for i, (k, _) in enumerate(rows)}
    line = dict(width=1)
    for tag, name, c in (("20", "20 cm", "#9ECAE1"), ("40", "40 cm", "#4292C6"), ("60", "60 cm", "#08306B")):
        fig.add_trace(Line(x=x, y=f32(ns[f"value_{tag}"]), name=name, line={**line, "color": c}), row=r["soil"], col=1)
    if not third:
        fig.add_trace(Line(x=x, y=f32(ns["ws_xt60"]), name="x̃60", line={**line, "color": "#08306B", "dash": "dot"},
                                   visible="legendonly"), row=r["soil"], col=1)
        fig.add_trace(Line(x=x, y=f32(ns["ws_M"]), name="M(t)", line={**line, "color": "#41AB5D"}), row=r["soil"], col=1)
    if rain_prov:
        fig.add_trace(Line(x=x, y=f32(ns["rain_10min"]), name="mưa 10 phút", line={**line, "color": "#6BAED6"}),
                      row=r["rain"], col=1)
        fig.add_trace(Line(x=x, y=f32(ns["rain_72h"]), name="mưa 72 h", line={**line, "color": "#2171B5"}),
                      row=r["r72"], col=1)
        fig.add_hline(y=80, line=dict(color="#2171B5", dash="dot", width=1), row=r["r72"], col=1)
    fig.add_trace(Line(x=x, y=f32(ns["value_tilt"]), name="nghiêng", line={**line, "color": "#636363"}),
                  row=r["tilt"], col=1)
    _strip(fig, r["qc"], x, {lab: ns[f"quality_flag_{t}"] for t, lab in CHANNELS}, FLAG_COLORS)
    _strip(fig, r["health"], x, {lab: ns[f"health_{t}"] for t, lab in CHANNELS}, HEALTH_COLORS)
    if not third:
        al = {d.upper(): ns[f"{d}_alarm"].map({True: "bật", False: "tắt"}).fillna("không có") for d in ("w1", "w3", "wsr")}
        _strip(fig, r["alarm"], x, al, ALARM_COLORS)
        lv = {k: v["color"] for k, v in data.levels().items()}
        _strip(fig, r["level"], ms(sl.index), {s.replace("SITE_", ""): sl[s] for s in sl.columns}, lv)
    if model is not None:
        pm = model[model["p"].notna()]
        fig.add_trace(Line(x=ms(pm["timestamp"]), y=f32(pm["p"]), name="HGB p",
                           line={**line, "color": SHADOW_COLOR}), row=r["hgb"], col=1)
        fig.add_hline(y=float(model["tau"].iloc[0]), line=dict(color=SHADOW_COLOR, dash="dot", width=1),
                      row=r["hgb"], col=1)
        on = model.set_index("timestamp")["alarm"].reindex(pd.DatetimeIndex(ns["timestamp"]))
        _strip(fig, r["hgb_alarm"], x, {"WSR": ns["wsr_alarm"].map({True: "WSR bật", False: "tắt"}).fillna("không có"),
                                        "HGB": pd.Series(on.to_numpy()).map({True: "HGB bật", False: "tắt"})
                                        .fillna("không có")}, SHADOW_COLORS)
    if fs is not None:
        fx = ms(fs["timestamp_utc"])
        fig.add_trace(Line(x=fx, y=f32(fs["fs"]), name="FS", line={**line, "color": "#000000"}), row=r["fs"], col=1)
        fig.add_hline(y=1, line=dict(color="#000000", dash="dot", width=1), row=r["fs"], col=1)
    for t, c, d in ((t_fs, "#B2182B", "dash"), (t_mark, "#000000", "solid")):
        if t is not None:
            fig.add_vline(x=float(ms([pd.Timestamp(t)])[0]), line=dict(color=c, width=1, dash=d))
    fig.update_layout(height=int(height_per_row * sum(heights[k] for k, _ in rows)) + 60, margin=dict(l=10, r=10, t=40, b=10),
                      legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom"), hovermode="x unified")
    for i in range(1, len(rows) + 1):
        fig.update_xaxes(type="date", showticklabels=i == len(rows), row=i, col=1)
    for a in fig.layout.annotations:
        a.font = dict(size=11)
        a.x, a.xanchor = 0, "left"
    return fig


def shadow_figure(ser: pd.DataFrame, tr: pd.DataFrame, t_fs=None, height_per_row=100):
    """m16_7: the R7 run of its own (m14_7 IMERG rain, node k = 0): values, rain, R72, R7 p with tau, WSR and R7 alarms
    side by side, FS of the main cell. A second figure under the node figure: never the node of the m16_1 pack."""
    Line = go.Scattergl if len(ser) > 5000 else go.Scatter  # noqa: N806
    prov, rprov = ser["provenance"].iloc[0], ser["rain_provenance"].iloc[0]
    run = ser["run"].iloc[0]
    x = ms(ser["timestamp"])
    rows = [("soil", f"Độ ẩm đất 20/40/60 cm · {prov} · lần chạy {run}, nút k = {int(ser['node_k'].iloc[0])}"),
            ("rain", f"Mưa 10 phút (mm) · {rprov} (IMERG 30 phút × GPM ngày)"),
            ("r72", f"Mưa 72 h (mm), vạch r = 80 mm · {rprov}"),
            ("p", f"{data.AI_NAME}: xác suất p theo giờ, vạch τ = {ser['tau'].iloc[0]:.4f} · MODEL_OUTPUT, không dùng cho mức"),
            ("alarm", f"Alarm WSR và R7 (thô) · {prov} · không dùng cho mức"),
            ("fs", "FS theo giờ của ô chính, vạch FS = 1 · đầu ra mô hình (SIMULATED), không phải sạt lở thật")]
    heights = {"soil": 2, "rain": 1, "r72": 1.2, "p": 1.4, "alarm": 0.8, "fs": 1.4}
    fig = make_subplots(rows=len(rows), cols=1, shared_xaxes=True, vertical_spacing=0.04,
                        subplot_titles=[t for _, t in rows], row_heights=[heights[k] for k, _ in rows])
    r = {k: i + 1 for i, (k, _) in enumerate(rows)}
    line = dict(width=1)
    for tag, name, c in (("20", "20 cm", "#9ECAE1"), ("40", "40 cm", "#4292C6"), ("60", "60 cm", "#08306B")):
        fig.add_trace(Line(x=x, y=f32(ser[f"value_{tag}"]), name=name, line={**line, "color": c}), row=r["soil"], col=1)
    fig.add_trace(Line(x=x, y=f32(ser["rain_10min"]), name="mưa 10 phút", line={**line, "color": "#6BAED6"}),
                  row=r["rain"], col=1)
    fig.add_trace(Line(x=x, y=f32(ser["rain_72h"]), name="mưa 72 h", line={**line, "color": "#2171B5"}),
                  row=r["r72"], col=1)
    fig.add_hline(y=80, line=dict(color="#2171B5", dash="dot", width=1), row=r["r72"], col=1)
    pm = ser[ser["p"].notna()]
    fig.add_trace(Line(x=ms(pm["timestamp"]), y=f32(pm["p"]), name="R7 p", line={**line, "color": SHADOW_COLOR}),
                  row=r["p"], col=1)
    fig.add_hline(y=float(ser["tau"].iloc[0]), line=dict(color=SHADOW_COLOR, dash="dot", width=1), row=r["p"], col=1)
    _strip(fig, r["alarm"], x, {"WSR": ser["wsr_alarm"].map({True: "WSR bật", False: "tắt"}),
                                "R7": ser["r7_alarm"].map({True: "R7 bật", False: "tắt"})}, AI_COLORS)
    if tr is not None and len(tr):
        fig.add_trace(Line(x=ms(tr["timestamp_utc"]), y=f32(tr["fs"]), name="FS", line={**line, "color": "#000000"}),
                      row=r["fs"], col=1)
        fig.add_hline(y=1, line=dict(color="#000000", dash="dot", width=1), row=r["fs"], col=1)
    for t in ([t_fs] if t_fs is not None and not isinstance(t_fs, (list, tuple)) else (t_fs or [])):
        fig.add_vline(x=float(ms([pd.Timestamp(t)])[0]), line=dict(color="#B2182B", width=1, dash="dash"))
    fig.update_layout(height=int(height_per_row * sum(heights.values())) + 60, margin=dict(l=10, r=10, t=40, b=10),
                      legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom"), hovermode="x unified")
    for i in range(1, len(rows) + 1):
        fig.update_xaxes(type="date", showticklabels=i == len(rows), row=i, col=1)
    for a in fig.layout.annotations:
        a.font = dict(size=11)
        a.x, a.xanchor = 0, "left"
    return fig
