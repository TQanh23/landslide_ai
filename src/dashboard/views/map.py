"""Bản đồ: lsa2_8 class map (m16_1_map.png) and the node sites coloured by their fused level at the selected time.

m16_9: the map opens on the whole province (the m16_2 ~1 km node frame was removed, D1), layer control.
"""
import base64

import folium
import streamlit as st
from streamlit_folium import st_folium

from src.dashboard import data, ui

SUSC = "Mức nhạy cảm (LSA v2, mô hình không gian)"
NOT_WARNING = ("Đây là mức nhạy cảm tương đối của địa hình, không phải mức cảnh báo và không phải xác suất sạt lở.")
CLASS_RULE = {"High": "10 % điểm cao nhất toàn tỉnh", "Medium": "10–20 % điểm cao nhất", "Low": "phần còn lại"}
OUTSIDE_SHARE = "16,6"  # % of the valid province area outside the training domain (lsa2_8_report.md)

sel = st.session_state["sel"]
st.title("Bản đồ")
ui.context_line(sel)

if sel["scenario"] == "PUKRONGTA":
    st.info("`PUKRONGTA` là dữ liệu Pukrongta (Thái Lan), không có vị trí trong Yên Bái nên không có trên bản đồ "
            "và không có mức ghép. Xem trang Nút.")
    st.stop()

lv = data.levels()
tl = data.timeline(sel["scenario"], sel["qc"], sel["rule"], sel["node"])
at = data.levels_at(tl, sel["t"])
b = data.map_bounds()
feats = data.sites(sel["scenario"])
(s_, w_), (n_, e_) = b["bounds_folium"]

m = folium.Map(location=[(s_ + n_) / 2, (w_ + e_) / 2], zoom_start=9, tiles=None, control_scale=True,
               zoom_snap=0.25)  # no tile service; quarter zoom steps so the province fills the frame
# local Leaflet 1.9.3 and jQuery 3.7.1 (folium's map script uses $) instead of the CDNs (src/dashboard/static)
m.default_js = [("jquery", "/app/static/jquery-3.7.1.min.js"), ("leaflet", "/app/static/leaflet.js")]
m.default_css = [("leaflet_css", "/app/static/leaflet.css")]
png = base64.b64encode(data.map_png().read_bytes()).decode()
folium.raster_layers.ImageOverlay(f"data:image/png;base64,{png}", bounds=b["bounds_folium"], opacity=1.0,
                                  name="Mức nhạy cảm (LSA v2)").add_to(m)
nodes = folium.FeatureGroup(name="Vị trí nút").add_to(m)
for f in feats:
    p = f["properties"]
    level = at.get(p["site_id"])
    color = lv.get(level, {}).get("color", "#FFFFFF")
    popup = (f"<b>{p['site_id']}</b><br>{SUSC} tại vị trí (raster gốc 30 m): <b>{p['spatial_class']}</b><br>"
             f"Ngoài miền huấn luyện: {'có' if p['outside_training_domain'] else 'không'}<br>"
             f"Mức ghép lúc {sel['t']:%Y-%m-%d %H:%M} UTC: <b>{level}</b><br>Nút: {sel['node']} · dict QC {sel['qc']}"
             f"<br>Provenance: nút {p['node_provenance']}; bản đồ {p['spatial_provenance']}")
    folium.CircleMarker([f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0]],
                        radius=6, color="#000000", weight=2, fill=True,
                        fill_color=color, fill_opacity=1.0, popup=folium.Popup(popup, max_width=320),
                        tooltip=f"{p['site_id']}: nhạy cảm {p['spatial_class']} · mức {level}").add_to(nodes)
folium.LayerControl(collapsed=False).add_to(m)
m.fit_bounds(b["bounds_folium"], padding=(12, 12))

c1, c2 = st.columns([3, 1])
with c1:
    st_folium(m, height=560, use_container_width=True, returned_objects=[], key=f"map_{sel['scenario']}")
    st.caption(f"Nền: {SUSC}, lsa2_8 Yên Bái, chiếu WGS84, giảm độ phân giải {b['downscale_factor']}× (m16_1 D7); "
               f"không dùng bản đồ nền trực tuyến. Provenance: bản đồ {b['provenance']}; nút "
               f"{feats[0]['properties']['node_provenance']}. Lớp của vị trí lấy từ raster gốc 30 m (xem popup), "
               f"có thể khác màu nền đã giảm độ phân giải."
               + " Các vị trí nút cách nhau vài chục đến vài trăm mét nên chồng lên nhau ở tỉ lệ tỉnh; "
                 "mức của từng vị trí xem ở bảng bên phải hoặc rê chuột vào chấm.")
with c2:
    st.markdown(f"**{SUSC}** (nền, lsa2_8)")
    cc = b["class_colors"]
    st.markdown("<br>".join(ui.swatch(v["color"], f"{k}: {CLASS_RULE.get(k, '')}") for k, v in cc.items()) +
                f"<br><span style='font-size:0.8em'>{NOT_WARNING} Nhạt hơn: ngoài miền huấn luyện "
                f"({OUTSIDE_SHARE} % diện tích hợp lệ, kém tin cậy hơn). Trống: nước (hồ Thác Bà, sông Hồng) hoặc "
                "thiếu dữ liệu. Nền dùng lại màu của mức "
                + ", ".join(f"{k} → {v['level']}" for k, v in cc.items())
                + " (m16_1 D7) nhưng không phải mức của nút.</span>", unsafe_allow_html=True)
    st.markdown("**Mức của nút** (vòng tròn viền đen)")
    st.markdown("<br>".join(ui.swatch(v["color"], f"{k} ({v['name']})", border="#000000") for k, v in lv.items()),
                unsafe_allow_html=True)
    st.markdown("**Mức tại thời điểm đang chọn**")
    st.dataframe([{"vị trí": f["properties"]["site_id"], "lớp": f["properties"]["spatial_class"],
                   "mức": at.get(f["properties"]["site_id"])} for f in feats], hide_index=True)
