"""Bản đồ: lsa2_8 class map (m16_1_map.png) and the node sites coloured by their fused level at the selected time."""
import base64

import folium
import streamlit as st
from streamlit_folium import st_folium

from src.dashboard import data, ui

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
lat = sum(f["geometry"]["coordinates"][1] for f in feats) / len(feats)
lon = sum(f["geometry"]["coordinates"][0] for f in feats) / len(feats)

m = folium.Map(location=[lat, lon], zoom_start=15, tiles=None, control_scale=True)  # no tile service
# local Leaflet 1.9.3 and jQuery 3.7.1 (folium's map script uses $) instead of the CDNs (src/dashboard/static)
m.default_js = [("jquery", "/app/static/jquery-3.7.1.min.js"), ("leaflet", "/app/static/leaflet.js")]
m.default_css = [("leaflet_css", "/app/static/leaflet.css")]
png = base64.b64encode(data.map_png().read_bytes()).decode()
folium.raster_layers.ImageOverlay(f"data:image/png;base64,{png}", bounds=b["bounds_folium"], opacity=1.0,
                                  name="lsa2_8 (lớp nhạy cảm tương đối)").add_to(m)
for f in feats:
    p = f["properties"]
    level = at.get(p["site_id"])
    color = lv.get(level, {}).get("color", "#FFFFFF")
    popup = (f"<b>{p['site_id']}</b><br>Lớp không gian (lsa2_8): <b>{p['spatial_class']}</b><br>"
             f"Ngoài miền huấn luyện: {'có' if p['outside_training_domain'] else 'không'}<br>"
             f"Mức ghép lúc {sel['t']:%Y-%m-%d %H:%M} UTC: <b>{level}</b><br>Nút: {sel['node']} · dict QC {sel['qc']}"
             f"<br>Provenance: nút {p['node_provenance']}; bản đồ {p['spatial_provenance']}")
    folium.CircleMarker([f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0]], radius=11, color="#000000",
                        weight=4, fill=True, fill_color=color, fill_opacity=1.0, popup=folium.Popup(popup, max_width=320),
                        tooltip=f"{p['site_id']}: {level}").add_to(m)
m.fit_bounds([[lat - 0.004, lon - 0.006], [lat + 0.004, lon + 0.006]])

c1, c2 = st.columns([3, 1])
with c1:
    st_folium(m, height=560, use_container_width=True, returned_objects=[], key=f"map_{sel['scenario']}")
    st.caption(f"Nền: lsa2_8 Yên Bái, chiếu WGS84, giảm độ phân giải {b['downscale_factor']}× (m16_1 D7); không dùng "
               f"bản đồ nền trực tuyến. Provenance: bản đồ {b['provenance']}; nút "
               f"{feats[0]['properties']['node_provenance']}. Lớp của vị trí lấy từ raster gốc 30 m (xem popup), "
               f"có thể khác màu nền đã giảm độ phân giải.")
with c2:
    st.markdown("**Màu lớp nhạy cảm của bản đồ** (nền, lsa2_8)")
    cc = b["class_colors"]
    st.markdown("<br>".join(ui.swatch(v["color"], f"lớp {k}") for k, v in cc.items()) +
                "<br><span style='font-size:0.8em'>Nền dùng lại màu của mức "
                + ", ".join(f"{k} → {v['level']}" for k, v in cc.items())
                + " (m16_1 D7). Đây là lớp nhạy cảm tương đối, không phải mức của nút. Pixel ngoài miền huấn luyện nhạt hơn."
                  "</span>", unsafe_allow_html=True)
    st.markdown("**Mức của nút** (vòng tròn viền đen đậm)")
    st.markdown("<br>".join(ui.swatch(v["color"], f"{k} ({v['name']})", border="#000000") for k, v in lv.items()),
                unsafe_allow_html=True)
    st.markdown("**Mức tại thời điểm đang chọn**")
    st.dataframe([{"vị trí": f["properties"]["site_id"], "lớp": f["properties"]["spatial_class"],
                   "mức": at.get(f["properties"]["site_id"])} for f in feats], hide_index=True)
