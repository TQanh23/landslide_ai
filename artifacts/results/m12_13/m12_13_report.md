# m12_13 report: đất ràng buộc bằng tính chất đất và ERA5-Land, chuyển ngưỡng giữa vùng, đối chiếu COOLR

Plan: `artifacts/decisions/m12_13_plan.md` (`c107063`). Deviations D1–D25 (`5dcbfb2`) được commit trước lần chạy chính thức. Lần chạy chính thức là **lần thứ nhất và duy nhất**: 2026-10-22, máy local, 496 s. G1–G6 đều PASS. Code `experiments/iot/m12/run_m12_13_era5_coolr.py` import m12_7–m12_11 mà không sửa.

Provenance:
- mưa GPM, ERA5-Land và tính chất đất: `HISTORICAL_REMOTE_SENSING` (ERA5-Land là đầu ra mô hình, không phải đo đạc);
- COOLR: `HISTORICAL_EVENT`;
- nút ảo, sự kiện và lần báo: `SIMULATED_SENSOR`.

Đây là prototype thử nghiệm, chưa kiểm chứng ngoài thực địa, không phải hệ thống cảnh báo vận hành.

Có 96 nút TEST mới (32 nút/điểm, mưa 2010–2016), chạy ở ba nhánh P (như m12_11), C1 (C-ĐẤT) và C (C-ĐẤT + C-ERA). Số sự kiện nguy hiểm TEST: P 203, C1 195, C 148. Số nút phá hủy: P 58, C1 65, C 48.

## 1. Kết luận

**Q13a: `UNCHANGED`.** Cả ba kết luận của m12_11/m12_12 vẫn giữ khi đất bị ràng buộc:
- **K1 tilt:** W3 ở nhánh C phát hiện 46/48 lần phá hủy (0,96), trung vị thời gian báo trước 17,1 h (P: 0,97 và 19,2 h).
- **K2 W1:** mức phát hiện W1 ở C là 0,459, ở P là 0,478 (chênh −0,02 ≤ 0,15).
- **K3 dự báo:** Q2′ theo điểm của W2[G, HGB] so với W1 là `NOT_EARLIER` ở cả P và C. Ở P, trung vị chênh lệch thời gian báo là 0 h ở cả ba điểm (29–33 cặp). Ở C, chênh lệch là 0, −4,7 và −1,7 h (12, 12 và 35 cặp).
- C1 nằm cạnh C để tách hai phần. Riêng C-ĐẤT làm W1 tăng 0,05 (0,528), W3 đạt 0,95. Phần C-ERA kéo W1 về 0,459 và làm số sự kiện giảm từ 195 xuống 148.

**Q13b (nhánh C, theo bộ báo):**

| Bộ báo | P | C | Cặp vi phạm ở C | Độ rộng KTC đường chéo (C) |
|---|---|---|---|---|
| W1 | `NOT_TRANSFER` | `NOT_TRANSFER`, chỉ mô tả | LaiChau→YenBai và SonLa→YenBai: FA/30 ngày 0,43 > 0,22 + 0,1 | 0,37 / 0,35 / 0,26 |
| A1 | `NOT_TRANSFER`, chỉ mô tả | `TRANSFERS`, chỉ mô tả | không có | 0,42 / 0,00 / 0,23 |
| W3 | `TRANSFERS` | `TRANSFERS` | không có | 0,00 / 0,00 / 0,28 |

- Ở P, W1 vi phạm ở cặp LaiChau→SonLa (phát hiện 0,35 < 0,50 − 0,15).
- Không có bộ báo nào "P chuyển được mà C không". Vì vậy dữ liệu **không cho thấy** khác biệt đất theo vùng là nguyên nhân khiến ngưỡng không chuyển được.
- W1 không chuyển được ở cả hai nhánh. Ngưỡng ρ chọn ở mỗi điểm chỉ lệch 1–3 điểm %, nhưng FA/30 ngày ở Yên Bái tăng gấp đôi khi dùng ngưỡng của điểm khác.
- A1 "chuyển được" ở C chỉ vì mức phát hiện đã gần 0 ở mọi ô (0,00–0,26). Đây không phải bằng chứng A1 dùng được.
- W3 chọn cùng τ = 0,4 ở mọi điểm, nên chuyển được là hiển nhiên.

**Q13c (nhánh C): `CONSISTENT` nhưng `RAIN_EXPLAINS`** (3 sự kiện, mô tả, không phải kiểm định).
- Hạng D của năm sự kiện: EV1 0,21, EV2 0,92 (`SIM_HIGH`), EV3 0,83 (`SIM_HIGH`).
- Không sự kiện nào có hạng D vượt cả ba đối chứng mưa. Mưa 3 ngày và API đã xếp năm sự kiện ở hạng 0,83–1,0.
- Nhánh P: hạng 0,67, 0,77, 0,63, tức `NOT_CONSISTENT`, vì D = 1,0 ở phần lớn các năm (trần).
- Lưu ý: ở C, 9–22 trong 32 nút phá hủy trước W. D chỉ dao động trong 0,45–0,88, nên một hai nút đủ đổi hạng.

## 2. Thang thời gian nhớ T\* và m

T\* tính bằng ρ Spearman giữa API và độ ẩm, tháng 5–10; đơn vị ngày. Lớp 20 cm của mô phỏng ứng với lớp 7–28 cm của ERA5; lớp 60 cm ứng với 28–100 cm.

| Điểm | T\*_ERA 20 / 60 | T\*_ERA (mưa GPM) 20 / 60 | m_drain | m_deep | T\*_sim 20 / 60 | ρ_sim 20 / 60 | `CAL_LIMIT` |
|---|---|---|---|---|---|---|---|
| YenBai | 2,1 / 4,3 | 3,7 / 5,1 | 0,158 | 0,631 | 2,3 / 60 | 0,12 / 0,06 | m_deep |
| LaiChau | 3,4 / 9,6 | 8,8 / 14,3 | 0,316 | 1,585 | 1,7 / 4,3 | 0,23 / 0,09 | m_drain, m_deep |
| SonLa | 4,0 / 9,6 | 8,2 / 10,4 | 1,995 | 1,585 | 4,0 / 37,2 | 0,31 / 0,26 | m_deep |

- Cả ba m_deep (và m_drain của Lai Châu) bị gắn cờ `CAL_LIMIT` vì |ln T\*_sim − ln T\*_ERA| > ln 1,5. Không m nào nằm ở biên lưới.
- ρ của mô phỏng chỉ 0,06–0,31, trong khi ERA5 đạt 0,63–0,88 (hình `fig_tstar`). Đường ρ(T) ở 60 cm gần như phẳng, nên T\*_sim ở độ sâu này hầu như không xác định được, và C-ERA chỉ ràng buộc yếu.
- Ở Yên Bái, m_deep = 0,631 và 1,585 hòa nhau, nên chọn m nhỏ hơn (D6).
- Phép thử độ nhạy (không dùng để chọn m): T\*_ERA tính bằng mưa GPM dài hơn 1,1–2,6 lần.

## 3. Ma trận chuyển giao (nhánh C; hàng = VAL điểm A, cột = TEST điểm B)

| A \ B | W1 phát hiện (YB / LC / SL) | W1 FA/30 ngày | A1 phát hiện | W3 phát hiện |
|---|---|---|---|---|
| YenBai | **0,48** / 0,34 / 0,42 | **0,22** / 0,32 / 0,33 | **0,26** / 0,03 / 0,13 | 1,0 / 1,0 / 0,89 |
| LaiChau | 0,59 / **0,37** / 0,46 | 0,43 / **0,51** / 0,40 | 0,22 / **0,00** / 0,05 | 1,0 / 1,0 / 0,89 |
| SonLa | 0,59 / 0,37 / **0,46** | 0,43 / 0,51 / **0,40** | 0,22 / 0,03 / **0,10** | 1,0 / 1,0 / 0,89 |

Đường chéo in đậm. Ngưỡng W1 chọn ở VAL: YB 9, LC 8, SL 8. Nhánh P nằm trong `m12_13_transfer_matrix.csv`; KTC 95% bootstrap theo nút (1000 lần, `rng(13)`).

## 4. Hạng sự kiện COOLR

| Sự kiện | Năm đối chứng | D năm sự kiện (C) | Hạng D (C / P) | Hạng mưa 3 ngày | Hạng mưa 30 ngày | Hạng API(T\*_ERA) |
|---|---|---|---|---|---|---|
| EV1 YenBai 2017-08-02 | 12 | 0,80 | 0,21 / 0,67 | 0,83 | 0,42 | 0,67 |
| EV2 LaiChau 2018-06-23 | 13 | 0,86 | 0,92 / 0,77 | 1,00 | 0,69 | 1,00 |
| EV3 YenBai 2023-08-05 | 12 | 0,88 | 0,83 / 0,63 | 0,92 | 0,50 | 1,00 |

Bảng sự kiện đếm lại khớp plan (718, 343, 957 điểm trong 25 km, theo geodesic WGS84, D11). Hình `fig_events` cho thấy D theo năm.

## 5. Gate

| Gate | Kết quả |
|---|---|
| G1 dữ liệu | PASS. SHA256 khớp và tệp không đổi so với `dea55c0`; ERA5 có 2556 dòng, chỉ 2023-12-31 NaN; GPM như m12_11; bảng sự kiện và năm loại khớp plan; θ_fc/θ_s 0,7553–0,8103 |
| G2 tái tạo | PASS. 936/936 dòng `m12_11_warning_events.csv` khớp (cột, dtype, giá trị NaN-aware); nhánh C khi tắt ràng buộc ra đúng P; lớp cảm biến giống nhau giữa các nhánh; TRAIN-G P có 33 937 cặp |
| G3 vật lý | PASS. 10 320 lần chạy `hydrology` không lỗi; max θ_s = 93,7 (P), 85,7 (C1, C) |
| G4 thứ tự | PASS. CAL done → COOLR → sinh nút → fit → ngưỡng → TEST; CAL chỉ dùng 2017–2023 |
| G5 seed | PASS. Seed 7124–7759 không giao với các seed đã dùng |
| G6 đầu ra | PASS. Báo cáo, gate JSON và cột provenance; đã mirror |

Giới hạn (plan mục 7):
- Khớp T\* chỉ là khớp với một mô hình bề mặt khác, và ở đây khớp kém.
- Ngày COOLR có độ bất định; EV3 lấy từ báo chí.
- Năm TEST 2010–2016 đã được nhìn ở m12_11/m12_12.
- Mỗi điểm chỉ có 32 nút TEST.
