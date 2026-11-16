# Dashboard thử nghiệm (m16_2): giao diện

Prototype thử nghiệm, chạy trên máy cục bộ. Mức hiển thị không phải cảnh báo; sự thật trong các kịch bản là FS < 1 của mô hình, không phải sạt lở thật. Không có nội dung LSA mới.

## Chạy

```bash
pip install -e ".[dashboard]"          # hoặc: pip install -r requirements.txt
streamlit run src/dashboard/app.py     # từ thư mục gốc repo; mở http://localhost:8501
```

`.streamlit/config.toml` giữ server ở `localhost`, tắt thống kê sử dụng và phục vụ Leaflet / jQuery từ `src/dashboard/static/` (không tải từ CDN, không dùng bản đồ nền trực tuyến).

## Bốn trang (Streamlit + Folium + Plotly)

- **Bản đồ:** lớp lsa2_8 (`m16_1_map.png`) và 3 vị trí nút, tô theo mức ghép tại thời điểm đang chọn. Màu nền là màu lớp nhạy cảm (dùng lại màu mức, m16_1 D7); mức của nút là vòng tròn viền đen. `PUKRONGTA` không có trên bản đồ.
- **Nút:** độ ẩm 20/40/60 cm và M(t), mưa 10 phút và 72 h (vạch r = 80 mm), nghiêng, dải cờ QC, health, alarm W1/W3/WSR, mức ghép ở từng vị trí; `TT_2017` thêm FS và t_FS. Mặc định vẽ 14 ngày quanh thời điểm đang chọn.
- **Phát lại TT 10/2017:** các mốc của `m16_1_milestones.csv`, hai dict QC cạnh nhau.
- **Về hệ thống:** chuỗi xử lý, nguồn dữ liệu và provenance, tham số, giới hạn trích nguyên văn.

Thanh bên: kịch bản, dict QC (mặc định `CALIBRATED_THIRD_PARTY_M12_30`), quy tắc độ ẩm (mặc định `wsr`), nút, thời điểm (bước 10 phút, phát / tạm dừng).

## Giới hạn

Giới hạn của m16_1 mục 4 áp dụng: dict m12_30 chỉ có căn cứ từ Node2 Pukrongta; nút `TT_2017` dùng nhiễu cảm biến và ngưỡng của `YenBai_001`; Pukrongta là dữ liệu Thái Lan, mùa khô; ma trận ghép mang tính minh họa.
