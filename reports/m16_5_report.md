# m16_5 report: HGB chạy song song trên dashboard

HGB của m14_5 chạy song song trên dashboard, không dùng cho mức hiển thị.

**Nhãn (runner, D8): `M16_5_FAIL`.**

- Cả hai gate FAIL đều đến từ những nguyên nhân đã biết trước hoặc từ máy, không từ phần hiển thị:
  - G6 FAIL vì test m16_4 `test_migrate_twice_applies_nothing_the_second_time` liệt kê đúng 001–003. Thêm `004` thì test này hỏng; Quynh chọn giữ test (D2).
  - G7 FAIL vì máy hết bộ nhớ ở 2 test `tests/pwp` trong lượt không đặt `LEWS_DB_URL`.
- GVHD chưa đồng ý m16_5; Quynh vẫn cho chạy, sớm hơn khung 13–18/12 (D0).

| Gate | Kết quả | Căn cứ |
| --- | --- | --- |
| G1 đầu vào | PASS | 79/79 SHA256 (m14_5, 5 file HGB, gói m16_1); `feature_names_in_` của 5 mô hình = 21 đặc trưng của manifest |
| G2 cùng nút | PASS | `node_series` (seed 140490, k = 0) = `value_20/40/60` của `HYD_TT_2017_k0`: 92 448 ô, 0 lệch |
| G3 cùng p và alarm | PASS | p tính lại = stash, sai khác 0,0 trên 5 136 giờ; 24/24 dòng `HGB_t27`, k = 0 tái lập `detected`, `lead_h` |
| G4 không vào mức | PASS | SHA256 gói m16_1 không đổi; 20/20 `timeline()` như nhau khi không có gói m16_5; test quét PASS |
| G5 dashboard | PASS | 107 test m16_2 và 43 test m16_5 PASS; thời gian ở bảng dưới |
| G6 CSDL | **FAIL** | `004` áp hai lần; 30 816 dòng; PostgreSQL = parquet; dòng sai bị từ chối. Docker: build, nạp và **nạp lại vào volume có dữ liệu** thoát 0, đủ số dòng, health `ok`. Cả `lews` và Docker: chỉ test m16_4 ở trên FAIL |
| G7 pytest, smoke | **FAIL** | PostgreSQL: 492 passed, 1 failed (test ở trên). Parquet: 387 passed, 65 skipped, 2 failed và `INTERNALERROR`, cả ba là `MemoryError`; chạy chẩn đoán (không thay gate): 428 passed, 65 skipped. Smoke rc 0 |

G5, thời gian mở trang (giây; một số đo mỗi trang, ngưỡng 5,00 s; chỉ cột giữa là gate):

| Trang | Tắt, parquet (mô tả) | **Bật, parquet (gate)** | Bật, PostgreSQL (mô tả) |
| --- | --- | --- | --- |
| Bản đồ | 2,36 | **1,76** | 3,35 |
| Nút | 5,02 | **3,24** | 3,59 |
| Phát lại | 3,24 | **3,71** | 4,10 |
| Về hệ thống | 2,60 | **1,37** | 2,04 |

**HGB và WSR trên nút `HYD_TT_2017_k0`, mùa 1/4–31/10/2017 (214 ngày).** Đây là mô tả trên một nút, một mùa; τ được chọn trên các năm có 2017, nên đây không phải phép thử ngoài mẫu.

| Bộ báo | Giờ bật | Giờ bật / 30 ngày | Số đợt | Thời lượng đợt trung vị (h) | Lead tại t_FS (h) |
| --- | --- | --- | --- | --- | --- |
| WSR (alarm thô, placeholder) | 62,5 | 8,8 | 2 | 31,3 | 8,8 |
| HGB (τ i = 27 = 0,0068) | 58,0 | 8,1 | 7 | 4,0 | 21,0 |

Đợt tính bằng `episodes()` (khe 6 h). Lead là thời gian từ ô bật đầu tiên trong [t_FS − 72 h, t_FS] đến t_FS (10/10/2017 21:50 UTC). HGB cũng đang bật tại ô t_FS.

Ảnh: `../artifacts/results/m16_5/screens/m16_5_02_node_full.png` (trang Nút, công tắc bật), `../artifacts/results/m16_5/screens/m16_5_03_replay_full.png` (Phát lại).

**Giới hạn** (plan mục 6, nguyên văn):

- Mọi giới hạn của m14_5 (mục 6 của plan m14_5) và m16_1 áp dụng. Sự thật là FS < 1 của mô hình, không phải sạt lở thật.
- Một nút, một mùa. τ được chọn trên các năm có 2017, nên phần hiển thị này không phải phép thử ngoài mẫu.
- HGB học trên cảm biến ảo có nhiễu lấy từ Pukrongta mùa khô; chưa có bằng chứng HGB dùng được trên cảm biến thật.
- HGB bỏ qua QC và health của pipeline; trên hệ thống thật cần quy tắc riêng cho ô mất và cảm biến hỏng.
- Shadow mode ở đây là hiển thị song song trên dữ liệu phát lại, không phải chạy trực tuyến.

Plan `1cae613`; deviation D0–D14. Prototype thử nghiệm, không tuyên bố vận hành.
