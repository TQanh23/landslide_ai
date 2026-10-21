# m12_10 report: bộ mô phỏng chạy với mưa vệ tinh GPM IMERG của vùng núi Tây Bắc Việt Nam

Plan: `artifacts/decisions/m12_10_plan.md` (`e272273`). Deviations D1–D16 (`7964e61`) được commit trước lần chạy chính thức; D17 ghi sau lần chạy.

Lần chạy chính thức là lần đầu và duy nhất: 2026-10-21, máy local, 79 s; G1–G6 đều PASS. Code: `experiments/iot/m12/run_m12_10_vn_rain.py`. Code này import m12_7, m12_8, m12_9 mà không sửa.

Provenance:
- Mưa đầu vào là `HISTORICAL_REMOTE_SENSING` (GPM IMERG ngày, 3 điểm lưới: Yên Bái, Lai Châu, Sơn La). Mưa được tách thành ô 10 phút theo một dạng trận giả định.
- Nút ảo, sự kiện và lần báo là `SIMULATED_SENSOR`.
- Nhiễu cảm biến ước lượng từ nửa TRAIN Pukrongta như m12_7; nửa TEST Pukrongta không được dùng.

Đây là prototype thử nghiệm, chưa kiểm chứng ngoài thực địa và không phải hệ thống cảnh báo vận hành.

## Kết luận

**QV1 (giữ ngưỡng m12_8: W1 ρ = 11, W2 ρ = 14) và QV2 (chọn lại trên VAL-VN: W1 ρ = 12, W2 ρ = 15): cả hai `NOT_EARLIER`.** Theo bảng diễn giải chốt trước (plan mục 6), đây là hàng cuối: lợi thế khoảng 1,5 h của W2 ở m12_8 gắn với mưa kiểu Pukrongta (chuỗi Markov). Dưới mưa GPM Tây Bắc, lợi thế đó không còn đạt quy tắc Q2′. Bài báo phải nói vậy.

| Bộ ngưỡng | Nhóm | Số cặp | Trung vị hiệu cặp W2 − W1 (KTC 95% theo nút) | W2 sớm hơn / bằng / muộn hơn | Phát hiện W2 / W1 | Báo giả/30 ngày W2 / W1 | Thời gian báo giả W2 / W1 |
|---|---|---|---|---|---|---|---|
| QV1 | TEST-in | 29 | 0,0 h (0,0–0,6) | 11 / 14 / 4 | 0,64 / 0,67 | 0,86 / 0,56 | 4,7% / 7,4% |
| QV1 | TEST-out | 42 | 1,3 h (0,7–2,0) | 31 / 6 / 5 | 0,84 / 0,79 | 1,85 / 0,77 | 2,3% / 3,7% |
| QV2 | TEST-in | 28 | 0,0 h (−0,2–1,0) | 10 / 9 / 9 | 0,64 / 0,64 | 1,02 / 0,49 | 3,7% / 6,3% |
| QV2 | TEST-out | 36 | 1,4 h (0,7–1,8) | 29 / 5 / 2 | 0,81 / 0,72 | 1,60 / 0,65 | 1,7% / 2,8% |

Đọc kết quả:
- **TEST-in:** W2 không sớm hơn W1; trung vị hiệu cặp là 0 h, và W1 phát hiện bằng hoặc nhiều hơn W2.
- **TEST-out:** W2 vẫn sớm hơn khoảng 1,3–1,4 h và phát hiện nhiều hơn. Nhưng W2 có nhiều đợt báo giả hơn hẳn (1,6–1,8 so với 0,7–0,8 đợt/30 ngày), vượt dung sai +0,1. Điều kiện báo giả vì vậy trượt ở cả hai nhóm và cả hai bộ ngưỡng.
- **Ngưỡng m12_8 không chuyển được nguyên vẹn (cờ D15).** Trên TEST-VN, W1 và W2 vượt ràng buộc báo giả (0,5 đợt/30 ngày hoặc 5% thời gian) ở cả hai nhóm, kể cả khi chọn lại ngưỡng trên VAL-VN. Trên VAL-VN, ngưỡng chọn lại thỏa ràng buộc: W1 0,37 đợt/30 ngày, 2,5%; W2 0,49 đợt/30 ngày, 1,2%.
- **W2 so với W2b:** cũng `NOT_EARLIER`, nên không có phần lợi nào để gán cho AI. Nhưng W2b gần như không báo ở TEST-in (phát hiện 0,13), nên phép so này ít thông tin.
- **Cách tách mưa khác (chỉ mô tả, ngưỡng QV1):**
  - Chia đều R trên 24 h: trung vị hiệu cặp 0,0 và −0,1 h.
  - Dồn R thành một khối ở cường độ I: 0,0 và 1,1 h.
  - Cả hai đều `NOT_EARLIER`. Kết luận không phụ thuộc vào cách tách mưa đã chọn.

## Mưa, sự kiện và phá hủy (QV3, mô tả)

**Mưa.** Bảng dưới là trung vị theo nút, chuỗi 60 ngày (`rain_stats.csv`).

| Nguồn mưa | mm/ngày | Tỷ lệ ô có mưa | Mưa 1 h lớn nhất | Mưa 3 ngày lớn nhất |
|---|---|---|---|---|
| GPM, tách tam giác (TEST-in / TEST-out) | 9,6 / 9,4 | 17% | 17–18 mm | 113–122 mm |
| Markov m12_8, cùng seed (TEST-in / TEST-out) | 7,6 / 13,3 | 6% | 14 / 24 mm | 148 / 254 mm |
| Markov 24 nút TRAIN (H học trên mưa này) | 4,7 | 4% | 13 mm | 115 mm |

Mưa GPM xảy ra gần như mỗi ngày, trải dài hơn và đều hơn. H được huấn luyện trên mưa Markov thưa hơn nhiều (4% ô có mưa), nên W2 chạy ngoài điều kiện huấn luyện; đó là một phần của câu hỏi (plan mục 3).

Ở TEST-out, mưa GPM thấp hơn mưa Markov có hệ số ×1,5 (13,3 mm/ngày). Hệ số ×1,5 không còn tác dụng, nên TEST-out chỉ còn khác TEST-in ở tốc độ thoát nước.

**Sự kiện và phá hủy.** Đất, θ_crit, biến dạng và lớp cảm biến giống hệt nút m12_8 cùng seed. θ_crit bằng nhau từng nút, và các nút sinh với mưa Markov tái tạo đúng m12_8 (G2a). Vì vậy mọi khác biệt dưới đây là do mưa.

| Nhóm | Phá hủy VN / m12_8 | Sự kiện đánh giá được VN / m12_8 | Thời gian nguy hiểm trước sạt, trung vị | W1 / W2: từ đầu đợt báo tới sạt (QV1) | W3: báo trước |
|---|---|---|---|---|---|
| TEST-in | 13 / 11 | 45 / 47 | 104 h | 115 h (10/13) / 117 h (10/13) | 15,0 h (13/13) |
| TEST-out | 14 / 10 | 57 / 45 | 119 h | 143 h (12/14) / 127 h (9/14) | 26,5 h (13/14) |

VAL-VN có 22 sự kiện và 12/16 nút phá hủy. Giống m12_8, độ ẩm báo **trạng thái** nguy hiểm sớm hàng ngày, còn góc nghiêng báo gần **thời điểm** sạt. Đây là hệ quả của cách dựng bộ mô phỏng, không phải bằng chứng thực địa.

## Kiểm tra

- **G1:**
  - SHA256 của 3 tệp GPM tính trên nội dung chuẩn hóa LF, khớp bảng plan (D1). Bản checkout trên Windows là CRLF.
  - Không có NaN trong tháng 5–9. NaN duy nhất là ngày 31/12/2023 (D2).
  - SHA256 Pukrongta và khoảng nhiễu khớp m12_7.
- **G2:**
  - Nhánh mưa Markov của `simulate_node_vn` cho đúng 64 nút m12_8, và bảng tham số khớp `m12_8_sim_params.csv` ở mọi cột.
  - Tổng mỗi trận sau khi tách bằng R (sai số ≤ 3e−14 mm).
  - Sinh hai lần, kết quả bằng nhau.
  - H có đúng 40 294 cặp.
- **G4:** ngưỡng QV2 được ghi trước dòng "TEST warning evaluation starts". VAL dùng năm 2017–2018, TEST dùng năm 2019–2023.
- **G3, G5, G6:** PASS.
- **Kiểm chéo m12_8 (D12, D17):** tính lại sự kiện báo của m12_8 thì khớp cả 288 dòng; sai khác 1 ulp chỉ do cách đọc CSV.
- **Vật lý (D7):**
  - Cân bằng nước được assert trên mọi nút.
  - Phép thử 1/v với lực kích thích không đổi cho R² = 0,999999.
  - Trên nút VN phá hủy, R² của 1/v trong đợt nguy hiểm cuối chỉ 0,01–0,14, vì mưa thật làm lực kích thích thay đổi. Phần này chỉ là mô tả.

## Giới hạn

- Chỉ lớp mưa là của Việt Nam. Đất, biến dạng, θ_crit và lớp cảm biến vẫn là giả định hoặc chỉnh theo Pukrongta. Kết quả không phải số đo ở Việt Nam và không chứng minh năng lực cảnh báo.
- Cách tách mưa ngày thành 10 phút là giả định. IMERG là ước lượng vệ tinh với độ phân giải khoảng 0,1°, có thiên lệch mưa phùn: 84–95% số ngày tháng 5–9 có R ≥ 0,1 mm.
- Mưa giữa các nút không độc lập: 64 nút dùng 6 điểm-năm (VAL) và 15 điểm-năm (TEST). Ba điểm lưới đều ở Tây Bắc.
- Mẫu nhỏ (28–42 cặp mỗi nhóm). Verdict chỉ có nghĩa theo quy tắc chốt trước; khoảng tin cậy chỉ để mô tả.
- Mức độ ẩm của nút ảo vẫn thấp hơn Pukrongta (m12_7, m12_9); m12_10 không sửa điều đó.

## Tệp

- Kết quả đầy đủ ở `results/m12_10/`, kể cả `m12_10_sim_nodes.parquet`.
- Bản sao không gồm parquet ở `artifacts/results/m12_10/`; gate ở `artifacts/gates/m12_10_gate_result.json`.
- Hình:
  - `m12_10_fig_example`: VN5032, trục ngày là ngày GPM thật.
  - `m12_10_fig_paired`: hiệu cặp W2 − W1 dưới mưa Markov (m12_8), GPM với QV1, GPM với QV2.
