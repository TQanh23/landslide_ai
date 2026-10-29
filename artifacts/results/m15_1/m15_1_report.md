# m15_1 report: ghép bản đồ lsa2_8 với mức cảnh báo của node

**Cả bốn gate đều PASS: G1 raster, G2 bảng ghép, G3 đầu cuối, G4 test và smoke test.** Ngưỡng ghép mang tính minh họa, chưa hiệu chỉnh với sự kiện thật. Phá hủy là của mô phỏng.

- **Căn cứ:** plan `d3313ed`, deviation D1–D12 (`artifacts/decisions/m15_1_deviations.md`), code `experiments/fusion/m15/run_m15_1_fusion.py`, `src/fusion/`.
- **Nhãn dữ liệu:** node là `SIMULATED_SENSOR`; mưa GPM là `HISTORICAL_REMOTE_SENSING`; bản đồ và điểm dương là `HISTORICAL_EVENT`.
- Đây là kiểm tra kỹ thuật của phần ghép, không đánh giá khả năng cảnh báo. Prototype thử nghiệm, không tuyên bố vận hành. Bản đồ lsa2_8 xếp hạng nhạy cảm tương đối, không phải bản đồ nguy cơ.
- **Số lần chạy:** dev 2 (lần 1 G1 FAIL khi tra theo lon/lat, D9); chính thức 1.

**Gate:**

- **G1:** SHA256 của hai tif khớp manifest; CRS đọc từ file là EPSG:32648. Lớp tại các điểm dương khớp `lsa2_8_capture.csv`, khi tra theo x, y lưu sẵn như lsa2_8 làm (D9):

  | Tập điểm dương | n | Top 10 % | Top 20 % |
  | --- | --- | --- | --- |
  | Trạm Tấu | 1258 | 655 | 911 |
  | Mù Cang Chải | 1170 | 388 | 697 |

  Tra bằng `class_at(lon, lat)` lệch 1–3 điểm ở mỗi ô (ghi trong `m15_1_raster_check.csv`). Lý do: 17 và 15 điểm nằm cách cạnh pixel ≤ 1,2e−9 m.
- **G2:** 80 test trong `tests/fusion/`, gồm đủ 64 tổ hợp và một test chắc chắn rằng health xấu không bao giờ ra `NORMAL`.
- **G3:** 3 node S1 (khớp từng giá trị với m13_1) được ghép ở cả ba vị trí. Có 0 vi phạm thứ tự lớp 1 ≥ lớp 2 ≥ lớp 3 trên 11.263 ô node có health tốt. `NODE_DEGRADED` trùng nhau ở cả ba vị trí.
- **G4:** 195 test và smoke test PASS.

**Vị trí:** pixel trong miền huấn luyện gần điểm GPM `YenBai_001` nhất ở mỗi lớp. Lớp 1 cách 230 m, lớp 2 cách 38 m, lớp 3 cách 14 m. Vì vậy cả ba vị trí nhận cùng chuỗi mưa.

**Thời lượng mỗi mức (giờ), cộng qua 3 node, 60 ngày (4.320 giờ mỗi vị trí):**

| Vị trí (lớp) | NORMAL | ADVISORY | WATCH | WARNING | DANGER | NODE_DEGRADED |
| --- | --- | --- | --- | --- | --- | --- |
| SITE_HIGH (lớp 1) | 0 | 0 | 1.866,8 | 10,2 | 0,2 | 2.442,8 (56,5 %) |
| SITE_MEDIUM (lớp 2) | 0 | 1.866,8 | 10,2 | 0,2 | 0 | 2.442,8 (56,5 %) |
| SITE_LOW (lớp 3) | 1.866,8 | 10,2 | 0 | 0,2 | 0 | 2.442,8 (56,5 %) |

Không có ô `SPATIAL_UNKNOWN`. Không vị trí nào ngoài miền huấn luyện.

**Đọc kết quả (mô tả, không có verdict):**

- **56,5 % số ô là `NODE_DEGRADED`.** Phần lớn do QC m12_6 gắn `STUCK` ở kênh 60 cm (`m15_1_node_health_summary.csv`). Simulator cho số đo độ ẩm nguyên, nên kênh 60 cm thay đổi chậm thường đứng yên ≥ 60 phút, và ngưỡng QC `PLACEHOLDER_UNCALIBRATED` gắn `STUCK` cho các đoạn này. Ngưỡng không được sửa trong m15_1 (D10).
- **Ở các ô còn lại, mức ghép gần như chỉ phản ánh lớp không gian.**
  - W1 bật 157, 0 và 29 ô ở ba node, nhưng chỉ 61 ô rơi vào lúc health tốt (10,2 giờ).
  - W3 bật 1 ô (S1_9975, 7/8/2017 16:30). Ô đó là `DANGER` ở lớp 1, và được nâng lên `WARNING` ở lớp 2 và lớp 3 (quy tắc tối thiểu `WARNING`).
- **Đối chiếu m13_1 (kiểm sau lần chạy, không phải gate):** giá trị 60 cm, giá trị nghiêng, và số ô W1/W3 bật sau pipeline giống hệt chuỗi simulator của m13_1.

![Bản đồ lsa2_8 và 3 vị trí node](m15_1_fig_map.png)

![Mức ghép theo thời gian, 3 vị trí × 3 node](m15_1_fig_levels.png)

`m15_1_fused_timeline.parquet` (9 chuỗi × 8.640 ô 10 phút) là đầu vào cho dashboard.
