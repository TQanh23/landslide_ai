# m12_11 report: huấn luyện bộ dự báo trên mưa vùng núi phía Bắc, so HGB, RF và Ridge, trên nút và năm mưa mới

Plan: `artifacts/decisions/m12_11_plan.md` (`b26973b`). Deviations D1–D16 (`1855283`) được commit trước lần chạy chính thức, cùng với ba tệp GPM 2010–2016.

Lần chạy chính thức là lần đầu và duy nhất: 2026-10-21, máy local, 93 s; G1–G6 đều PASS. Code: `experiments/iot/m12/run_m12_11_local_training.py`. Code này import m12_7, m12_8, m12_10 mà không sửa.

Provenance:
- Mưa đầu vào là `HISTORICAL_REMOTE_SENSING` (GPM IMERG V07 ngày, 3 điểm lưới ở Yên Bái, Lai Châu, Sơn La), tách thành ô 10 phút theo dạng trận tam giác như m12_10.
- Nút ảo, sự kiện và lần báo là `SIMULATED_SENSOR`.

Đây là prototype thử nghiệm, chưa kiểm chứng ngoài thực địa và không phải hệ thống cảnh báo vận hành.

## Kết luận

**Q11a: `NOT_EARLIER`.** Bộ dự báo HGB học trên mưa GPM (W2[G, HGB]) vẫn không cho cảnh báo sớm hơn cảnh báo theo độ ẩm đo (W1). Trung vị hiệu thời gian báo trước là 0 h ở cả TEST-in và TEST-out.

Theo bảng chốt trước (plan mục 5): ngay cả khi học trên mưa địa phương, dự báo 6 h không cho cảnh báo sớm hơn đo trực tiếp theo quy tắc. Giá trị chính nằm ở việc đo độ ẩm theo độ sâu và ở cảm biến nghiêng.

| Phép so | Nhóm | Số cặp (nút) | Trung vị hiệu (KTC 95% theo nút) | Sớm hơn / bằng / muộn hơn | Verdict |
|---|---|---|---|---|---|
| Q11a: W2[G, HGB] − W1 | TEST-in | 9 (8) | 0,0 h (0,0–1,7) | 4 / 3 / 2 | `NOT_EARLIER` |
| | TEST-out | 27 (15) | 0,0 h (−0,3–0,0) | 9 / 5 / 13 | |
| Q11a′: W2[G, HGB] − W2b | TEST-in | 5 (5) | −0,5 h | 2 / 0 / 3 | `NOT_EARLIER` |
| | TEST-out | 18 (12) | −1,2 h (−1,8 – −0,3) | 5 / 0 / 13 | |
| Q11b: W2[G, HGB] − W2[M, HGB] | TEST-in | 12 (10) | 0,0 h (0,0–1,1) | 4 / 5 / 3 | `NOT_EARLIER` |
| | TEST-out | 30 (15) | −0,9 h (−1,7 – −0,6) | 3 / 2 / 25 | |
| Mốc m12_10: W2[M, HGB] − W1 | TEST-out | 27 (15) | 1,2 h (0,7–1,8) | 21 / 2 / 4 | `NOT_EARLIER` (báo giả) |

- **Q11b: học trên mưa GPM không giúp cảnh báo sớm hơn.** Ở TEST-out, W2[G, HGB] báo *muộn hơn* W2[M, HGB] khoảng 0,9 h. RF và Ridge cho cùng hướng (mô tả).
- **Q11c (mô tả): không mô hình nào đạt quy tắc** ở bất kỳ nguồn huấn luyện nào; cả 10 phép so đều `NOT_EARLIER`.
  - W2[G, RF] − W1 có trung vị 0,0 và 0,5 h.
  - W2[G, Ridge] − W1 có trung vị 0,0 và 0,4 h.
  - Bộ dự báo học trên mưa Markov vẫn sớm hơn W1 khoảng 1,2–1,5 h ở TEST-out (HGB, RF), nhưng trượt điều kiện báo giả, giống m12_10.

**Vì sao: dự báo trên mưa GPM chính xác hơn nhưng vẫn không hơn persistence.** MAE 6 h ở 60 cm trên mọi cặp hợp lệ của nút TEST (mô tả):

| Bộ dự báo | TEST-in | TEST-out |
|---|---|---|
| P0 persistence (Δ̂ = 0) | **0,81** | **1,31** |
| HGB học trên mưa GPM / Markov | 0,87 / 1,06 | 1,34 / 1,60 |
| RF học trên mưa GPM / Markov | 0,89 / 1,09 | 1,36 / 1,66 |
| Ridge học trên mưa GPM / Markov | 0,93 / 1,21 | 1,35 / 1,61 |
| P1 ngoại suy tuyến tính | 2,45 | 2,79 |

Học trên mưa GPM giảm sai số khoảng 16–23% so với học trên mưa Markov, nhưng chưa thắng persistence. Cách giải thích hợp với số liệu (chưa kiểm trực tiếp, post-hoc): bộ dự báo chính xác hơn cho Δ̂ sát 0 hơn, nên W2[G] gần như trùng với W1 và trung vị hiệu bằng 0. Phần sớm hơn của W2[M] (m12_10 và ở đây) có thể đến từ việc Δ̂ lệch dương; điều đó cũng khớp với việc W2[M] báo giả nhiều hơn.

## Cảnh báo trên TEST (năm mưa 2010–2016, ngưỡng chọn trên VAL)

| Nhóm | Bộ | Ngưỡng ρ | Phát hiện | Lead trung vị | Báo giả/30 ngày | Thời gian báo giả |
|---|---|---|---|---|---|---|
| TEST-in (54 sự kiện) | W1 | 16 | 11/54 (0,20) | 1,7 h | 0,09 | 1,0% |
| | W2[G, HGB] | 17 | 14/54 (0,26) | 0,8 h | 0,06 | 0,9% |
| | W2[M, HGB] | 18 | 14/54 (0,26) | 2,3 h | 0,22 | 0,9% |
| | W3 (đích phá hủy) | 0,4° | 13/13 nút | 28,0 h | 0,22 | – |
| TEST-out (61 sự kiện) | W1 | 16 | 28/61 (0,46) | 1,0 h | 0,25 | 0,6% |
| | W2[G, HGB] | 17 | 31/61 (0,51) | 0,7 h | 0,59 | 0,5% |
| | W2[M, HGB] | 18 | 34/61 (0,56) | 2,2 h | 0,67 | 0,6% |
| | W3 (đích phá hủy) | 0,4° | 13/13 nút | 34,2 h | 0,36 | – |

- Tỷ lệ phát hiện độ ẩm trên TEST thấp hơn nhiều so với VAL; ví dụ W1 đạt 0,50 trên VAL. Ngưỡng chọn trên mưa 2019–2023 chuyển sang năm 2010–2016 không tốt.
- Ở TEST-out, W2[G, HGB] và W2[M, HGB] vượt ràng buộc 0,5 đợt báo giả/30 ngày.
- Góc nghiêng (W3) phát hiện mọi lần phá hủy với thời gian báo trước 28–34 h.

## Dữ liệu và nút

- **Mưa.** Ba tệp GPM 2010–2016 được crawl bằng đúng đường code của notebook (D1); SHA256 ghi trong D2.
- **Chia năm.** TRAIN-G 2017–2018 (6 điểm-năm), VAL 2019–2023 (15), TEST 2010–2016 (21), không trùng nhau (G4).
- **So sánh mưa (trung vị theo nút).** Mưa Markov TRAIN-M có 4,7 mm/ngày và 4% ô có mưa. Mưa GPM có 8–12 mm/ngày và 17–21% ô có mưa. Hai giai đoạn TEST (2010–2013 và 2014–2016) gần nhau về mm/ngày.
- **Nút.** VAL, TEST-in và TEST-out mỗi nhóm 24 nút, seed 8024–8247, chưa dùng ở m12_7–m12_10. Số phá hủy lần lượt 14, 13, 13.
- **Cặp huấn luyện.** TRAIN-M có 40 294 cặp; TRAIN-G có 33 937 cặp (nhiều nút phá hủy sớm hơn: 20/24).

## Kiểm tra

- **G1:** SHA256 (LF) của 6 tệp GPM; không có NaN trong tháng 5–9 (NaN duy nhất là 31/12 cuối mỗi kỳ, D1); Pukrongta và khoảng nhiễu khớp m12_7.
- **G2:**
  - TRAIN-M cho đúng 40 294 cặp.
  - Tham số TRAIN-G khớp m12_7 ở mọi cột không phụ thuộc mưa (D5).
  - Quy tắc gán cửa sổ viết lại cho đúng 64 cửa sổ của m12_10.
  - VN5032 tái tạo đúng bảng tham số, chuỗi đo và Δ̂ của m12_10.
  - Sinh hai lần, kết quả bằng nhau.
  - `compare()` cho đúng kết quả `m8.q2p_verdict` (D8).
- **G3, G5, G6:** PASS.
- **G4:** mô hình chỉ fit trên TRAIN-M và TRAIN-G; ngưỡng được ghi trước dòng "TEST warning evaluation starts"; năm TEST rời năm TRAIN-G và VAL.

## Giới hạn

- Chỉ lớp mưa là của Việt Nam. Đất, biến dạng, θ_crit và lớp cảm biến là giả định hoặc chỉnh theo Pukrongta. Kết quả không phải số đo ở Việt Nam và không chứng minh năng lực cảnh báo.
- Giả thuyết của m12_11 đưa ra sau khi xem m12_10. Nút mới và năm mưa mới làm giảm nhưng không loại bỏ ảnh hưởng đó. Năm VAL đã được nhìn ở m12_10, nhưng chỉ dùng để chọn ngưỡng.
- IMERG trước tháng 6/2014 dựa trên vệ tinh thời TRMM. Cách tách mưa ngày thành 10 phút là giả định.
- Mưa giữa các nút không độc lập; ba điểm lưới đều ở vùng núi phía Bắc.
- Mẫu nhỏ: chỉ 9–30 cặp ở các phép so chính. Verdict chỉ có nghĩa theo quy tắc chốt trước; khoảng tin cậy chỉ để mô tả.

## Tệp

- Kết quả ở `results/m12_11/`; bản sao ở `artifacts/results/m12_11/`; gate ở `artifacts/gates/m12_11_gate_result.json`.
- Hình:
  - `m12_11_fig_paired`: hiệu W2 − W1 cho W2[M, HGB], W2[G, HGB], W2[G, RF], W2[G, Ridge].
  - `m12_11_fig_tradeoff_val`: phát hiện theo thời gian báo giả trên VAL.
