# m13_3: bộ dữ liệu mô phỏng ghép LEWS-Sim v1

Kết quả gate: G0, G1, G2, G3 và G6 PASS; G4 FAIL (259 ô ψ ≥ 0 ở 26 cột HYDRUS có trễ thủy lực); G5 FAIL do một lỗi trong
test, đã sửa sau lần chạy (D17). Bộ dữ liệu gồm 693 chuỗi: 51 chuỗi `NODE_M13`, 635 chuỗi `HYDRUS_PWP3` (lưu theo tham
chiếu) và 7 chuỗi `BOX_NHAT_REIMPL` (6 kịch bản và 1 chuỗi IMU). Đây là bộ dữ liệu mô phỏng để kiểm thử hệ thống và làm chuẩn trong mô phỏng; nó không phải bằng chứng về khả năng dự báo ngoài thực tế.

Phần hộp đất là bản cài đặt lại mô phỏng M1–M5 của Hoàng Khắc Anh Nhật (repo HoangKhacAnhNhat/simulation, commit a11fa63); phương trình, hằng số và kịch bản là của tác giả.

Plan `419e52e` (SHA256 `13d2ac3a…573e`), deviations và code `c545b85`. Mọi chuỗi đều là `SIMULATED_SENSOR`. Bước này
không huấn luyện mô hình và không chọn ngưỡng.

## Số chuỗi và số dòng

| Nguồn | Tập | Chuỗi | Dòng | Bước |
|---|---|---|---|---|
| NODE_M13 | TRAIN | 24 (7 phá hủy) | 170 241 | 600 s |
| NODE_M13 | VAL | 8 | 69 120 | 600 s |
| NODE_M13 | TEST | 16 (4 phá hủy) | 119 100 | 600 s |
| NODE_M13 | SCENARIO (MCC_2017-08-02) | 3 | 25 920 | 600 s |
| HYDRUS_PWP3 | TRAIN | 512 | 13 455 360 | 3 600 s |
| HYDRUS_PWP3 | HOLDOUT (đã được nhìn ở pwp3_1/1b) | 123 | 3 232 440 | 3 600 s |
| BOX_NHAT_REIMPL | ALL (6 kịch bản) | 6 | 900 | 60 s |
| BOX_NHAT_REIMPL | ALL (IMU 10 Hz) | 1 | 144 000 | 0,1 s |

## Chồng lấn giữa các chế độ (Q13_3b, khoảng 5–95 %)

| Đại lượng | NODE_M13 | HYDRUS_PWP3 | BOX_NHAT_REIMPL | Phần giao |
|---|---|---|---|---|
| Cường độ mưa, bước có mưa (mm/h) | 0,03–6,9 | 0,05–4,9 | 20–40 | NODE × HYDRUS: 100 % khoảng HYDRUS, 71 % khoảng NODE. BOX không giao nguồn nào. |
| Độ dài sự kiện mưa (h) | 2,0–10,2 | 1,0–11,0 | 0,17–0,50 | NODE × HYDRUS: 82 % khoảng HYDRUS, 100 % khoảng NODE. BOX không giao nguồn nào. |
| Độ ẩm θ thật (m³/m³) | không có (% thô) | 0,08–0,41 | 0,15–0,28 | BOX × HYDRUS: 100 % khoảng BOX, 39 % khoảng HYDRUS |
| Áp lực nước thật (kPa) | không có | −21,8 đến −1,1 | 0 đến 3,0 | 0: HYDRUS chủ yếu ở lực hút, hộp đất chỉ có áp lực dương |

Hộp đất không chồng với hai nguồn còn lại ở mưa và áp lực nước. Nó chỉ giao HYDRUS ở độ ẩm.

## Gate

| Gate | Kết quả | Ghi chú |
|---|---|---|
| G0 | PASS | Anh Nhật đồng ý cả hai việc (Quynh, 26/11/2026) |
| G1 | PASS | 6 tệp GPM; 638 tệp pwp3_1 khớp manifest; clone đúng `a11fa63`, nằm ngoài repo, không bị sửa |
| G2 | PASS | 51 nút sinh lại giống hệt; seed 13300–13347 không trùng 15 980 seed cũ; 3 nút MCC khớp `to_long_v2` và file m13_1 (lệch 0) |
| G3 | PASS | θ lệch tối đa 8e-17, PWP 3e-15, IMU 2e-14 (seed 42); nhãn M5-A và M5-B trùng 900/900 |
| G4 | **FAIL** | Schema, từ điển kênh, `series_id`, `load_many` và PWP hộp đất ≥ 0 đều đạt. Phép kiểm dấu ψ HYDRUS có 259/98 857 857 ô vi phạm (D18). |
| G5 | **FAIL** | Lỗi `TypeError` trong test mới. Sau khi sửa: 442 passed, 65 skipped; `git diff main -- src/ config/` rỗng (D17). |
| G6 | PASS | Datasheet chép nguyên đoạn giới hạn và câu ghi công (code assert); manifest có SHA256, số dòng, seed và commit |

## Deviation

D1–D16 được ghi trước lần chạy chính thức. Các mục chính:
- D5: `rain_t0_utc` của 624 cột HYDRUS được dựng lại bằng `forcing()` của pwp3_1 và kiểm khớp mưa trong parquet;
- D6: ψ đã mang dấu âm trong file gốc, nên không đổi dấu lúc đọc;
- D8: IMU là một chuỗi chung cho cả 6 kịch bản, như code gốc;
- D11: cách tính bảng chồng lấn.

Sau lần chạy có D17 (sửa test) và D18 (G4: dấu ψ ở các cột có trễ thủy lực; chưa sửa, chờ Quynh quyết định).
