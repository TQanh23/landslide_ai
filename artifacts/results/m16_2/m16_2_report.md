# m16_2 report: dashboard thử nghiệm (Streamlit + Folium + Plotly)

**G1–G6 đều PASS ở lần chạy gate chính thức duy nhất.** Dashboard có 4 trang (Bản đồ, Nút, Phát lại TT 10/2017, Về hệ thống), chỉ đọc gói m16_1 (SHA256 13/13 khớp manifest) và không tính lại bộ báo, mức hay ngưỡng nào.

- **Gate:**
  - G1: AppTest dựng 4 trang × 20 tổ hợp kịch bản × QC × quy tắc × nút, 80/80 không exception.
  - G2 (18/18):
    - banner và tên dict QC có ở mọi trang;
    - provenance có trong chú thích và tiêu đề hình;
    - không hình nào có cả `SIMULATED_SENSOR` và `THIRD_PARTY_SENSOR`;
    - không có chữ cấm trong `src/dashboard/`, `dashboard/` và chữ hiển thị.
  - G3 (9/9): t_FS, 7 mốc × 2 dict, lead, tỷ lệ `NODE_DEGRADED` và câu 92 % bằng số trong CSV của m16_1.
  - G4: 18 ảnh (9 trang/kịch bản, mỗi trang thêm một ảnh `_full`), 0 request ra ngoài localhost.
  - G5: mọi trang ≤ 5 s. G6: pytest chạy trọn ngay lần 1, 355/355 PASS; smoke test PASS.
- **Căn cứ:** plan `0dbf6bc`, deviation D1–D13 (`791aee4`). Trước gate: 7 lần chụp thử để sửa lỗi hiển thị và tốc độ (D13).
- **Nhãn:** nút mô phỏng và nút phát lại HYDRUS `SIMULATED_SENSOR`; Pukrongta `THIRD_PARTY_SENSOR`; mưa GPM `HISTORICAL_REMOTE_SENSING`; bản đồ lsa2_8 `HISTORICAL_EVENT`; FS là đầu ra mô hình m14_2.

**Thời gian mở trang** (giây, đến khi biểu đồ hiện; Chromium headless, 1440 × 900, ×2, máy Quynh):

| Bản đồ | Nút | Phát lại | Về hệ thống | Phát lại, mốc 6 | Bản đồ MCC_S1 | Nút MCC_S1 | Nút PUKRONGTA | Bản đồ placeholder |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2,80 | 3,27 | 3,37 | 1,69 | 3,25 | 1,84 | 3,39 | 4,04 | 2,23 |

- Lần mở ứng dụng đầu tiên mất 5,40 s, ở bất kỳ trang nào, vì phải khởi động Streamlit và import thư viện. Lần này không tính vào G5 (D12).
- Trang Nút mặc định vẽ ±7 ngày quanh thời điểm đang chọn ở độ phân giải 10 phút; công tắc "Vẽ cả chuỗi" vẽ mọi ô (D7).

![Bản đồ: lsa2_8 và 3 vị trí TT_2017 lúc t_FS, dict m12_30](screens/m16_2_01_map.png)

![Phát lại TT 10/2017, mốc 6: mức ≥ ADVISORY ở vị trí LOW, placeholder (7,3 h) và m12_30 (8,8 h)](screens/m16_2_05_replay_step6_low_full.png)

![Nút TT_2017: độ ẩm, mưa, nghiêng, QC, health, alarm, mức ghép, FS](screens/m16_2_02_node_full.png)

**Cách chạy** (từ thư mục gốc repo): `pip install -e ".[dashboard]"`, rồi `streamlit run src/dashboard/app.py`. Mặc định đọc `artifacts/results/m16_1/`; `M16_1_DATA_DIR=results/m16_1` đổi nguồn. Chỉ chạy ở `localhost`, không dùng CDN hay bản đồ nền trực tuyến.

**Giới hạn:**

- Giới hạn của m16_1 (plan mục 4, nguyên văn):
  - Mọi giới hạn của m14_4, m15_2 và m12_30 áp dụng. Dict m12_30 chỉ có căn cứ từ Node2 Pukrongta, bắt lỗi kẹt chậm (khoảng 23 h).
  - Đặt nút `TT_2017` tại Trạm Tấu dùng mưa và đất của chính Trạm Tấu (m14_2) nhưng nhiễu cảm biến và ngưỡng W1/W3 của `YenBai_001`.
  - Pukrongta là dữ liệu Thái Lan, mùa khô; chỉ dùng để cho thấy QC/health trên chuỗi đo thật.
  - Mức ghép là trạng thái hiển thị của prototype, không phải cảnh báo.
- Nền bản đồ đã giảm độ phân giải 4×, nên màu nền dưới marker có thể khác lớp 30 m của vị trí; lớp đúng ghi trong popup.
- Thời gian đo trên một máy với trình duyệt headless; chưa thử trên máy hay trình duyệt khác.

Prototype thử nghiệm, không tuyên bố vận hành. **Mức hiển thị là trạng thái của một prototype thử nghiệm, không phải cảnh báo; sự thật trong các kịch bản là FS < 1 của mô hình, không phải sạt lở thật.**
