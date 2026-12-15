# Dashboard thử nghiệm (m16_2): giao diện

Prototype thử nghiệm, chạy trên máy cục bộ. Mức hiển thị không phải cảnh báo; sự thật trong các kịch bản là FS < 1 của mô hình, không phải sạt lở thật. Không có nội dung LSA mới.

## Chạy

```bash
pip install -e ".[dashboard]"          # hoặc: pip install -r requirements.txt
streamlit run src/dashboard/app.py     # từ thư mục gốc repo; mở http://localhost:8501
```

`.streamlit/config.toml` giữ server ở `localhost`, tắt thống kê sử dụng và phục vụ Leaflet / jQuery từ `src/dashboard/static/` (không tải từ CDN, không dùng bản đồ nền trực tuyến).

## Năm trang (Streamlit + Folium + Plotly)

- **Bản đồ:** lớp lsa2_8 (`m16_1_map.png`) và 3 vị trí nút, tô theo mức ghép tại thời điểm đang chọn. Màu nền là màu lớp nhạy cảm (dùng lại màu mức, m16_1 D7); mức của nút là vòng tròn viền đen. `PUKRONGTA` không có trên bản đồ. m16_9: nút chọn "Phạm vi bản đồ": `Toàn tỉnh` (mặc định, thấy cả bản đồ mức nhạy cảm LSA v2 của Yên Bái, khung đen là vùng quanh nút) và `Quanh các nút` (khung ~1 km của m16_2); bảng lớp bật/tắt lớp nền. Mức nhạy cảm không phải mức cảnh báo.
- **Nút:** độ ẩm 20/40/60 cm và M(t), mưa 10 phút và 72 h (vạch r = 80 mm), nghiêng, dải cờ QC, health, alarm W1/W3/WSR, mức ghép ở từng vị trí; `TT_2017` thêm FS và t_FS. Mặc định vẽ 14 ngày quanh thời điểm đang chọn.
- **Phát lại TT 10/2017:** các mốc của `m16_1_milestones.csv`, hai dict QC cạnh nhau.
- **Về hệ thống:** chuỗi xử lý, nguồn dữ liệu và provenance, tham số, giới hạn trích nguyên văn.
- **Mô phỏng (m16_6):** trang duy nhất gọi hàm của `src/` (qua `src/dashboard/sim_runner.py`); thanh bên riêng, không dùng bộ lọc m16_1. Hai chế độ:
  - *Bể chứa (m13, chạy trực tiếp):* một nút của simulator m13_1 (mưa GPM `YenBai_001` hoặc Markov, nút i 0–47, seed_base, 7–60 ngày), dict QC, quy tắc `wsr` / `w1`, lớp không gian chọn tay hoặc tra theo tọa độ (lsa2_8), tiêm lỗi tùy chọn (mất gói thêm 0–30 %, một đoạn kẹt giá trị); rồi QC, health, W1/W3/WSR, `fuse`. Hiện chuỗi đo, cờ, mức, θ thật và biến dạng D, t_f (trạng thái ẩn). Không có mô hình AI ở chế độ này.
  - *HYDRUS (đã chạy sẵn, m14_7):* một lần chạy m14_7 đọc từ `results/m14_7/` (không chạy HYDRUS), nút k 0–4 hoặc không nhiễu, bộ (c′, φ′, β) của lưới m14_2 hoặc bộ Sa Pa (c′ 11,1 kPa, φ′ 15°, Tran et al. 2021; chỉ FS). Hiện mưa giờ, θ và ψ theo độ sâu, độ ẩm đo của nút, FS(t) và đợt FS < 1, alarm WSR, R7 chạy song song (τ sớm / cao của m14_8). Không có nghiêng ở chế độ này. Cần `results/m14_7/` và `results/m14_8/` trên máy.
  - Cả hai chế độ: bảng "Thông số và nguồn", mục "Tài liệu", tải `sensor.csv` (chuỗi đo, `SIMULATED_SENSOR`), `truth.csv` (trạng thái ẩn) và `config.json` (thông số, nguồn, seed, SHA256). Mọi biểu đồ ghi "MÔ PHỎNG".

Thanh bên (bốn trang đầu): kịch bản, dict QC (mặc định `CALIBRATED_THIRD_PARTY_M12_30`), quy tắc độ ẩm (mặc định `wsr`), nút, thời điểm (bước 10 phút, phát / tạm dừng).

## Giới hạn

Giới hạn của m16_1 mục 4 áp dụng: dict m12_30 chỉ có căn cứ từ Node2 Pukrongta; nút `TT_2017` dùng nhiễu cảm biến và ngưỡng của `YenBai_001`; Pukrongta là dữ liệu Thái Lan, mùa khô; ma trận ghép mang tính minh họa. Trang Mô phỏng (m16_6) dùng để minh họa và kiểm thử hệ thống, không dùng để đánh giá cảnh báo: phá hủy là (θ_crit, D_fail) của simulator bể chứa hoặc FS < 1 của HYDRUS, không phải sạt lở thật.
