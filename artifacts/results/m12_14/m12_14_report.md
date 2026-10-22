# m12_14 report: T\* theo từng nút, hiệu chỉnh lại thoát nước theo ERA5-Land, chạy lại Q13a và Q13b

Plan: `artifacts/decisions/m12_14_plan.md` (`4f6201a`). Deviations D1–D19 (`66a6e1b`) được commit trước lần chạy chính thức. Lần chạy chính thức là **lần thứ nhất và duy nhất**: 2026-10-22, máy local, 444 s. G1–G6 đều PASS. Code `experiments/iot/m12/run_m12_14_tstar_fix.py` import m12_13 (và m12_7–m12_11) mà không sửa. Vòng hiệu chỉnh 3 bước là đúng hàm `calibrate` của m12_13, chạy với hàm T\* mới (D2).

Provenance:
- mưa GPM, ERA5-Land và tính chất đất: `HISTORICAL_REMOTE_SENSING` (ERA5-Land là đầu ra mô hình, không phải đo đạc);
- nút ảo, sự kiện và lần báo: `SIMULATED_SENSOR`.

Đây là prototype thử nghiệm, chưa kiểm chứng ngoài thực địa, không phải hệ thống cảnh báo vận hành.

Có 96 nút TEST mới (32 nút/điểm, mưa 2010–2016), chạy ở ba nhánh: P (như m12_11), C1 (C-ĐẤT) và C (C-ĐẤT + C-ERA với m hiệu chỉnh lại). Số sự kiện nguy hiểm TEST: P 169, C1 169, C 337. Số nút phá hủy: P 64, C1 68, C 29.

## 1. Kết luận

**Q14a: YenBai `CALIBRATED`, LaiChau `PARTIAL`, SonLa `FAILED`; `SITES_SIMILAR`.**
- Cách tính T\* theo nút làm T\* xác định được: ρ\*_sim là 0,68–0,77 (m12_13: 0,06–0,31). Không điểm nào có cờ `WEAK` hay `EDGE_T`.
- 20 cm: T\*_sim khớp đúng T\*_ERA trên cửa sổ ở Yên Bái và Lai Châu (cùng điểm lưới). Ở Sơn La, m_drain = 10 nằm ở mép lưới (`CAL_LIMIT`).
- 60 cm: chỉ Yên Bái nằm trong ln 1,5. Ở Lai Châu và Sơn La, không m nào trên lưới đưa T\*_sim lên tới T\*_ERA (2,9 so với 7,5 ngày; 1,7 so với 5,1 ngày), nên m_deep có cờ `CAL_LIMIT`.
- Hai điểm không FAILED có m_deep 3,98 (YB) và 7,94 (LC). Tỷ lệ là 10^0,3 = 1,995 < 2 (ba bước lưới, D7), nên kết luận là `SITES_SIMILAR`. Có 2 điểm không FAILED, nên Q14c vẫn có thông tin.

**Q14b: `UNCHANGED`.** Cả ba kết luận K1–K3 vẫn giữ với nhánh C đã hiệu chỉnh lại:
- **K1 tilt:** W3 ở C phát hiện 28/29 lần phá hủy (0,97), trung vị thời gian báo trước 14,0 h (P: 60/64 = 0,94; 28,2 h).
- **K2 W1:** mức phát hiện W1 ở C là 0,439, ở P là 0,527 (chênh −0,09 ≤ 0,15).
- **K3 dự báo:** Q2′ theo điểm của W2[G, HGB] so với W1 là `NOT_EARLIER` ở cả P và C. Ở C, trung vị chênh lệch là −1,4, −0,3 và −0,5 h (14, 8 và 99 cặp).
- C1 đặt cạnh C: W1 0,509, W3 0,94 (29,0 h), A1 0,17. Phần C-ERA làm số nút phá hủy giảm từ 68 xuống 29, số sự kiện tăng từ 169 lên 337, và trung vị lead của W1 giảm từ 3,8 h xuống 0,2 h.

**Q14c (theo bộ báo):**

| Bộ báo | P (mô tả) | C | Cặp vi phạm ở C | Nguyên nhân do đất |
|---|---|---|---|---|
| W1 | `NOT_TRANSFER` | `NOT_TRANSFER` | SonLa→YenBai (FA/30 ngày 0,92 > 0,17 + 0,1), SonLa→LaiChau (0,75 > 0,36 + 0,1) | không |
| A1 | `NOT_TRANSFER`, chỉ mô tả | `UNINFORMATIVE` (đường chéo 0,02 / 0,02 / 0,08) | — | không |
| W3 | `TRANSFERS` | `TRANSFERS`, chỉ mô tả | không có | không |

- Không bộ báo nào thỏa "P chuyển được mà C không", và Q14a là `SITES_SIMILAR`. Vì vậy dữ liệu **không cho thấy** khác biệt đất theo vùng là nguyên nhân khiến ngưỡng không chuyển được (giống m12_13).
- W1 không chuyển được ở cả hai nhánh, và ở cả hai đều do ngưỡng của Sơn La (C: ρ = 7, các điểm khác 10), làm FA/30 ngày tăng mạnh ở hai điểm kia. Ở P, các cặp vi phạm cũng là SonLa→YenBai và SonLa→LaiChau (FA).
- W3 chọn cùng τ = 0,4 ở mọi điểm, nên chuyển được là hiển nhiên. Ở C, đường chéo Lai Châu chỉ có 2 lần phá hủy, và KTC của Yên Bái rộng 0,30, nên kết luận chỉ là mô tả.

## 2. T\*, ρ\*, m và cờ theo điểm (đặt cạnh m12_13)

T\* tính bằng trung vị ρ Spearman theo nút, trên cửa sổ 60 ngày của 32 nút CAL mỗi điểm; đơn vị ngày; hai số là 20 cm / 60 cm. Lớp 20 cm ứng với ERA5 7–28 cm; lớp 60 cm ứng với 28–100 cm.

| Điểm | Lần | T\*_ERA (mục tiêu) | ρ\*_ERA | m_drain | m_deep | T\*_sim | ρ\*_sim | Cờ 20 cm | Cờ 60 cm | Q14a |
|---|---|---|---|---|---|---|---|---|---|---|
| YenBai | m12_13 | 2,1 / 4,3 (toàn chuỗi) | — | 0,158 | 0,631 | 2,3 / 60 | 0,12 / 0,06 | — | `CAL_LIMIT` | — |
| | **m12_14** | 1,3 / 3,1 | 0,68 / 0,57 | **0,794** | **3,98** | 1,3 / 2,7 | 0,74 / 0,68 | — | — | **CALIBRATED** |
| LaiChau | m12_13 | 3,4 / 9,6 (toàn chuỗi) | — | 0,316 | 1,585 | 1,7 / 4,3 | 0,23 / 0,09 | `CAL_LIMIT` | `CAL_LIMIT` | — |
| | **m12_14** | 1,5 / 7,5 | 0,80 / 0,77 | **0,794** | **7,94** | 1,5 / 2,9 | 0,76 / 0,69 | — | `CAL_LIMIT` | **PARTIAL** |
| SonLa | m12_13 | 4,0 / 9,6 (toàn chuỗi) | — | 1,995 | 1,585 | 4,0 / 37,2 | 0,31 / 0,26 | — | `CAL_LIMIT` | — |
| | **m12_14** | 2,5 / 5,1 | 0,77 / 0,72 | **10** | **3,98** | 2,3 / 1,7 | 0,77 / 0,77 | `CAL_LIMIT` (mép m) | `CAL_LIMIT` | **FAILED** |

- T\*_ERA toàn chuỗi 2017–2023 (báo cạnh, không dùng để hiệu chỉnh) không đổi so với m12_13. T\*_ERA trên cửa sổ ngắn hơn 1,3–2,2 lần.
- Nút CAL bị bỏ (< 20 ngày hợp lệ, vì phá hủy sớm): tại m cuối là 1, 2 và 9 nút (YB, LC, SL); tại m = 1 là 12–13; tối đa 15 qua mọi m được thử. Không nút ERA5 nào bị bỏ, và không có ρ NaN. Ở Sơn La, 9/32 nút bị bỏ tại m cuối.
- T\*_sim tại m = 1 ở 60 cm là 17–55 ngày. Cần m_deep 4–8 để kéo xuống vài ngày (hình `fig_tstar`).

## 3. Ma trận chuyển giao (nhánh C; hàng = VAL điểm A, cột = TEST điểm B)

| A \ B | W1 phát hiện (YB / LC / SL) | W1 FA/30 ngày | A1 phát hiện | W3 phát hiện |
|---|---|---|---|---|
| YenBai (ρ 10) | **0,14** / 0,12 / 0,67 | **0,17** / 0,36 / 0,50 | **0,02** / 0,00 / 0,08 | 0,91 / 1,0 / 1,0 |
| LaiChau (ρ 10) | 0,14 / **0,12** / 0,67 | 0,17 / **0,36** / 0,50 | 0,15 / **0,02** / 0,22 | 0,91 / 1,0 / 1,0 |
| SonLa (ρ 7) | 0,31 / 0,34 / **0,81** | 0,92 / 0,75 / **1,51** | 0,02 / 0,00 / **0,08** | 0,91 / 1,0 / 1,0 |

Đường chéo in đậm. Số sự kiện TEST ở C: YB 100, LC 82, SL 155; số nút phá hủy: 11, 2, 16. Nhánh P nằm trong `m12_14_transfer_matrix.csv`; KTC 95% bootstrap theo nút (1000 lần, `rng(13)`).

## 4. Gate

| Gate | Kết quả |
|---|---|
| G1 dữ liệu | PASS. SHA256 khớp và tệp không đổi so với `ad7b80d` (kể cả script và `calibration.json` của m12_13); ERA5 có 2556 dòng, chỉ 2023-12-31 NaN; GPM như m12_11; θ_fc/θ_s 0,7553–0,8103 |
| G2 tái tạo | PASS. (a) `sim_tstar` của m12_13 trên nút CAL của m12_13 ra đúng `T_star_sim_final` và `rho_sim_final` ở cả ba điểm (so bằng `==`); (b) nhánh C khi tắt ràng buộc ra đúng P; (c) lớp cảm biến giống nhau giữa các nhánh; θ chỉ thủy văn bằng θ nút đầy đủ; TRAIN-G P có 33 937 cặp |
| G3 vật lý | PASS. 7152 lần chạy `hydrology` không lỗi; max θ_s = 93,2 (P), 85,4 (C1, C, CAL) |
| G4 thứ tự | PASS. G2a → CAL done (Q14a đã ghi trong `calibration.json`) → GPM 2010–2016 → sinh nút → fit → ngưỡng → TEST; CAL chỉ dùng 2017–2023 |
| G5 seed | PASS. Seed 7784–7899, 7904–8019, 8564–8679 (và dev 9524–9539) không giao với các seed đã dùng, kể cả 9324–9439 (assert) |
| G6 đầu ra | PASS. Báo cáo, gate JSON và cột provenance; đã mirror |

Giới hạn (plan mục 5):
- Khớp T\* chỉ là khớp với một mô hình bề mặt khác (ERA5-Land, ô khoảng 9 km).
- Cách tính T\* được chọn sau khi xem m12_13 và một thử nghiệm trên seed riêng.
- Năm TEST 2010–2016 đã được nhìn ở m12_11–m12_13.
- Mỗi điểm chỉ có 32 nút TEST; ở nhánh C, Lai Châu chỉ có 2 nút phá hủy.
