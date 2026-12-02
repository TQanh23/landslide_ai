# m14_7 report: AI còn hơn WSR không khi mưa trong ngày là mưa thật (IMERG 30 phút)?

**Q14_7a là `AI_EARLIER_CONFIRMED`: nhánh R7 (RF) `EARLY_BETTER`, nhánh H7 (HGB) `EARLY_NOT_BETTER`; không nhánh nào mang hậu tố `_SHORTCUT_SUSPECT`. Q14_7b là `NOT_REPLICATED`. Gate L1 đạt ở cả hai nhánh: chỉ 8,3 % (H7) và 7,4 % (R7) lần phát hiện có đợt báo bắt đầu ở giờ đầu ngày UTC, dưới ngưỡng 12,5 %.**

**Cách đọc verdict (cần đọc trước khi trích dẫn).** Nhãn `AI_EARLIER_CONFIRMED` chỉ đến từ RF, và RF đạt điều kiện 1 sát biên: ΔE_12 = +0,0502 so với ngưỡng +0,05. Phần lợi gần như không còn là "báo sớm hơn". Lead trung vị của R7 là 6,0 h, của WSR là 6,5 h. RF bắt được nhiều đợt hơn ở mọi mức lead (D 0,614 so với 0,499), ở cùng mức báo sai (FA 0,45 và 0,45 lần / 30 ngày). HGB, mô hình của m14_5 và m14_6, không còn hơn WSR. Lợi thế lead khoảng 20 h của m14_5 và m14_6 đã biến mất khi mưa trong ngày là mưa thật: lead trung vị của HGB giảm từ 20 h xuống 5 h. Tỷ lệ bật ở giờ đầu ngày UTC của HGB giảm từ 67,5 % xuống 8,3 %.

## Dữ liệu và những gì đã thấy trước

CONFIRM gồm các mùa 2001–2009, 2024, 2025 ở MCC và TT, tức các mùa đã dùng ở m14_6 với mưa chia đều. Với mưa trong ngày thật, FS, đợt nguy hiểm và báo động đều mới. Không còn mùa nào chưa ai thấy (plan mục 0). Trước khi viết plan đã thấy mọi kết quả của m14_2–m14_6, gồm verdict và hậu kiểm của m14_6.

m14_7 chỉ đổi một thứ: hình dạng mưa trong ngày lấy từ IMERG V07 30 phút, tổng mưa mỗi ngày giữ đúng như m14_5 và m14_6. Đất, cột, lưới ô, nút, seed, đặc trưng, nhãn, siêu tham số, quy tắc chọn τ, chỉ số và cách chấm giữ nguyên.

- **Mưa:** 350 tháng (vị trí × tháng 4–10, 2001–2025), không thiếu ảnh 30 phút nào. R1 PASS: tổng 30 phút trong ngày khớp mưa ngày của cùng lần tải ở 100 % ngày (lệch tối đa 4e−14 mm). Không ngày nào phải chia đều dự phòng ở TRAIN, SELECT, CONFIRM; EVAL có 1 ngày. MCC 2010–2023 có 1326 ngày tổng IMERG mới khác D(d) quá 0,05 mm (m14_2 D17); các ngày đó vẫn dùng D(d).
- **HYDRUS:** 450 lần chạy, 441 `OK`, 0 `SATURATED`, 9 không hội tụ (đều cột B2′, Rosetta Ks × 1 hoặc Carsel–Parrish). Bị bỏ cho mọi bộ báo: 6/198 lần chạy CONFIRM (3,0 %), trong đó có `TT_ROSETTA3_Ks1_B2p_150_ET0_2003`, là cấu hình chính ở TT năm 2003; 1/126 TRAIN; 2/54 EVAL. Ở m14_6 có 3 lần chạy `SATURATED` (TT 2024, 2025); với mưa trong ngày thật không lần nào như vậy.
- **Sự thật:** TRAIN 728 đợt nguy hiểm theo ô, CONFIRM 1228 đợt (85 ô, 473 cặp vị trí × ngày; TT 977, MCC 251). Nhân với 5 nút: 6140 đợt × nút trên chuỗi đo. Con số của m14_6 là 1063 đợt, 5315 đợt × nút.
- **Chọn τ trên SELECT** (72 lần chạy, mưa m14_7; ghi trước khi tạo đặc trưng CONFIRM): WSR có E_12 0,155, FA 0,395, H 5,10 giờ / 30 ngày. H7 chọn τ = 0,0377 (E_12 0,129), R7 chọn τ = 0,0276 (E_12 0,220). Quy tắc m14_5 của Q14_7b chọn cùng τ cho H7, nên bộ báo của Q14_7b trùng H7. H5 dùng τ 0,0068 của m14_5.

## Bảng chính: CONFIRM, chuỗi đo

| Bộ báo | τ | E_12 | D | FA / 30 ngày | H / 30 ngày | Lead trung vị (p10–p90), h | Bật ở giờ đầu ngày UTC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| WSR κ = 1, r = 80 | n/a | 0,160 (983 / 6140) | 0,499 (3062) | 0,45 | 5,9 | 6,5 (1,8–35,8) | 5,0 % |
| H7 (HGB) | 0,0377 | 0,181 (1114 / 6140) | 0,528 (3242) | 0,50 | 1,6 | 5,0 (1,0–35,0) | 8,3 % |
| R7 (RF) | 0,0276 | 0,210 (1291 / 6140) | 0,614 (3771) | 0,45 | 2,4 | 6,0 (2,0–33,0) | 7,4 % |
| H5 (HGB m14_5 đóng băng, mô tả) | 0,0068 | 0,827 (5076 / 6140) | 0,926 (5688) | 5,55 | 19,9 | 31,0 (11,0–62,0) | 0,9 % |

Chênh lệch so với WSR. KTC 97,5 % (hai nhánh) là phân vị 1,25 và 98,75 (D6).

| Nhánh | Δ | Điểm | KTC 97,5 % theo lần chạy | KTC 97,5 % theo ô |
| --- | --- | --- | --- | --- |
| H7 | ΔE_12 | +0,021 | −0,004 … +0,049 | −0,002 … +0,048 |
| H7 | ΔD | +0,029 | −0,020 … +0,077 | +0,003 … +0,063 |
| H7 | ΔFA | +0,04 | −0,06 … +0,15 | −0,04 … +0,10 |
| H7 | ΔH | −4,29 | −5,43 … −3,35 | −4,49 … −3,90 |
| H7 | Δlead trung vị (h) | −1,5 | −2,8 … +1,0 | −1,8 … +0,2 |
| R7 | ΔE_12 | +0,050 | +0,025 … +0,079 | +0,033 … +0,072 |
| R7 | ΔD | +0,115 | +0,079 … +0,150 | +0,085 … +0,154 |
| R7 | ΔFA | −0,00 | −0,05 … +0,07 | −0,06 … +0,03 |
| R7 | ΔH | −3,42 | −4,33 … −2,41 | −3,42 … −2,81 |
| R7 | Δlead trung vị (h) | −0,5 | −1,8 … +1,0 | −1,8 … +0,2 |

| Nhánh | 1: ΔE_12 ≥ +0,05, cận dưới > 0 (cả hai) | 2: cận dưới ΔD > −0,05 | 3: ΔFA ≤ +0,2 | 3b: cận trên ΔFA ≤ +0,4 | 4: ΔH ≤ +2 | Nhãn |
| --- | --- | --- | --- | --- | --- | --- |
| H7 | không (+0,021) | đạt | đạt | đạt (+0,15) | đạt | `EARLY_NOT_BETTER` |
| R7 | đạt (+0,0502) | đạt | đạt | đạt (+0,07) | đạt | `EARLY_BETTER` |

- R7 vượt ngưỡng của điều kiện 1 đúng 0,0002. Các cận dưới của ΔE_12 (+0,025 theo lần chạy, +0,033 theo ô) rõ ràng dương. Nếu ngưỡng là +0,051 thì nhãn sẽ là `EARLY_NOT_BETTER`.
- Ở cả hai nhánh, H (giờ bật / 30 ngày) của AI thấp hơn WSR nhiều (1,6 và 2,4 so với 5,9). Các mô hình bật ngắn hơn ở cùng số lần báo sai.
- Lead trung vị của AI không dài hơn WSR. Đường E_L của R7 nằm trên WSR từ L = 0 đến khoảng 30 h (hình `m14_7_fig_lead.png`), chênh lớn nhất ở lead ngắn: RF bắt nhiều đợt hơn chứ không bắt sớm hơn.

**Q14_7b** (H7 với τ quy tắc m14_5, trùng H7; quy tắc của Q14_6b, KTC 95 %):

| H7 − WSR, so cặp theo ô | Trung vị | KTC 95 % theo ô | KTC 95 % theo lần chạy |
| --- | --- | --- | --- |
| Δ phát hiện | +0,088 | +0,050 … +0,176 | +0,000 … +0,200 |
| Δ báo sai / 30 ngày | +0,10 | +0,01 … +0,12 | −0,04 … +0,15 |

Δ phát hiện đạt ngưỡng +0,05, nhưng cận dưới theo lần chạy bằng 0, không lớn hơn 0, nên nhãn là `NOT_REPLICATED`. D gộp: H7 0,528, WSR 0,499. Trung vị phát hiện qua ô: H7 0,90, WSR 0,74 (85 ô).

## m14_6 (mưa chia đều) và m14_7 (mưa trong ngày thật)

Hai cột dùng cùng mùa, cùng nút và cùng cách chấm; khác ở mưa trong ngày, nên khác cả FS, đợt nguy hiểm và báo động. Ở m14_6, HGB là A1 (mô hình m14_5); ở m14_7 là H7 (học lại với mưa m14_7) và H5 (A1 đóng băng).

| Bộ báo | Chỉ số | m14_6 | m14_7 | Chênh lệch |
| --- | --- | --- | --- | --- |
| WSR | E_12 | 0,182 | 0,160 | −0,022 |
| WSR | D | 0,450 | 0,499 | +0,048 |
| WSR | FA / 30 ngày | 0,37 | 0,45 | +0,08 |
| WSR | H / 30 ngày | 6,3 | 5,9 | −0,5 |
| WSR | Lead trung vị, h | 8,8 | 6,5 | −2,3 |
| WSR | Bật ở giờ đầu ngày UTC | 5,3 % | 5,0 % | −0,3 điểm |
| HGB (A1 → H7) | E_12 | 0,517 | 0,181 | −0,336 |
| HGB (A1 → H7) | D | 0,565 | 0,528 | −0,037 |
| HGB (A1 → H7) | FA / 30 ngày | 0,56 | 0,50 | −0,06 |
| HGB (A1 → H7) | H / 30 ngày | 7,4 | 1,6 | −5,9 |
| HGB (A1 → H7) | Lead trung vị, h | 20,0 | 5,0 | −15,0 |
| HGB (A1 → H7) | Bật ở giờ đầu ngày UTC | 67,5 % | 8,3 % | −59,2 điểm |
| HGB đóng băng (A1 → H5) | E_12 | 0,517 | 0,827 | +0,310 |
| HGB đóng băng (A1 → H5) | FA / 30 ngày | 0,56 | 5,55 | +4,99 |
| HGB đóng băng (A1 → H5) | H / 30 ngày | 7,4 | 19,9 | +12,5 |
| HGB đóng băng (A1 → H5) | Lead trung vị, h | 20,0 | 31,0 | +11,0 |
| HGB đóng băng (A1 → H5) | Bật ở giờ đầu ngày UTC | 67,5 % | 0,9 % | −66,6 điểm |

- WSR gần như không đổi. Luật dựa trên R72 và kênh 60 cm ít phụ thuộc hình dạng mưa trong ngày.
- HGB học lại với mưa thật (H7) mất gần hết phần lợi về lead. Kết hợp với hậu kiểm m14_6 (D17, D19), điều này cho thấy lợi thế lead của m14_5 và m14_6 chủ yếu đến từ việc mô phỏng lộ trước tổng mưa trong ngày.
- HGB đóng băng của m14_5 (H5) gặp mưa thật thì bật gần như liên tục: 19,9 giờ bật và 5,55 lần báo sai / 30 ngày, gấp khoảng 12 lần WSR. E_12 0,83 của nó vì vậy không có ý nghĩa cảnh báo. Mô hình đã học rằng `rain_1h` nhỏ ở giờ đầu ngày có nghĩa là cả ngày mưa; với mưa thật, một giờ mưa nào cũng trông như vậy.

## Mô tả (Q14_7c, không vào verdict)

| Nhóm | Bộ báo | Ô | Đợt × nút | E_6 | E_12 | E_24 | D | FA | H | Lead trung vị (p10–p90), h |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ALL, đo | WSR | 85 | 6140 | 0,25 | 0,16 | 0,10 | 0,50 | 0,45 | 5,9 | 6,5 (1,8–35,8) |
| ALL, đo | H7 | 85 | 6140 | 0,26 | 0,18 | 0,11 | 0,53 | 0,50 | 1,6 | 5,0 (1,0–35,0) |
| ALL, đo | R7 | 85 | 6140 | 0,32 | 0,21 | 0,12 | 0,61 | 0,45 | 2,4 | 6,0 (2,0–33,0) |
| ALL, không nhiễu | WSR | 85 | 1228 | 0,33 | 0,20 | 0,13 | 0,64 | 0,55 | 9,7 | 6,8 (1,8–36,8) |
| ALL, không nhiễu | H7 | 85 | 1228 | 0,13 | 0,09 | 0,05 | 0,42 | 0,26 | 0,5 | 3,0 (1,0–27,0) |
| ALL, không nhiễu | R7 | 85 | 1228 | 0,26 | 0,18 | 0,12 | 0,59 | 0,39 | 2,1 | 5,0 (1,0–31,0) |
| vị trí MCC, đo | WSR | 38 | 1255 | 0,35 | 0,25 | 0,12 | 0,63 | 0,41 | 4,9 | 7,0 (1,8–32,8) |
| vị trí MCC, đo | H7 | 38 | 1255 | 0,41 | 0,33 | 0,18 | 0,76 | 0,46 | 1,3 | 8,0 (1,0–32,0) |
| vị trí MCC, đo | R7 | 38 | 1255 | 0,45 | 0,37 | 0,20 | 0,80 | 0,46 | 2,2 | 9,5 (2,0–32,0) |
| vị trí TT, đo | WSR | 85 | 4885 | 0,23 | 0,14 | 0,09 | 0,46 | 0,46 | 6,6 | 5,8 (1,8–36,8) |
| vị trí TT, đo | H7 | 85 | 4885 | 0,22 | 0,14 | 0,09 | 0,47 | 0,39 | 1,4 | 5,0 (1,0–36,6) |
| vị trí TT, đo | R7 | 85 | 4885 | 0,29 | 0,17 | 0,11 | 0,57 | 0,42 | 2,7 | 6,0 (2,0–34,0) |
| cột B1, đo | WSR | 14 | 1330 | 0,35 | 0,30 | 0,23 | 0,44 | 0,47 | 4,8 | 24,8 (3,8–48,8) |
| cột B1, đo | R7 | 14 | 1330 | 0,41 | 0,33 | 0,23 | 0,49 | 0,48 | 2,4 | 22,0 (4,0–49,0) |
| cột B2′(150), đo | WSR | 35 | 3115 | 0,17 | 0,03 | 0,01 | 0,61 | 0,40 | 5,9 | 3,8 (1,8–10,0) |
| cột B2′(150), đo | R7 | 35 | 3115 | 0,25 | 0,08 | 0,04 | 0,78 | 0,43 | 2,4 | 4,0 (2,0–12,0) |
| cột B2′(300), đo | WSR | 36 | 1695 | 0,33 | 0,29 | 0,15 | 0,34 | 0,52 | 7,0 | 22,8 (10,5–42,8) |
| cột B2′(300), đo | R7 | 36 | 1695 | 0,39 | 0,35 | 0,20 | 0,40 | 0,52 | 2,7 | 24,0 (11,0–43,9) |

- Phần lợi của R7 rõ nhất ở MCC (E_12 0,37 so với 0,25). Ở TT, nơi có 80 % số đợt, phần lợi nhỏ (0,17 so với 0,14). H7 ở TT bằng WSR.
- Trên chuỗi không nhiễu, H7 kém WSR (E_12 0,09 so với 0,20) và R7 gần WSR (0,18). Phần lợi trên chuỗi đo vì vậy chủ yếu là AI chịu nhiễu và mất gói tốt hơn luật ngưỡng, như m14_5 đã thấy. AI không thấy được điều WSR không thấy.
- Ở cột B2′(150), cột của cấu hình chính, mọi bộ báo hầu như không báo trước được 12 h (E_12 ≤ 0,09): FS < 1 đến vài giờ sau mưa lớn.
- Đầy đủ mọi nhóm và H7 τ quy tắc m14_5, H5: `m14_7_report_tables.md`, `m14_7_descriptive.csv`.

## Giờ bắt đầu đợt báo (gate L1 và phân bố 24 giờ)

| Bộ báo | Chuỗi | Bắt đầu ở giờ đầu ngày UTC | Riêng lead ≥ 12 h | E_12 | E_12 khi bỏ các lần đó | D | D khi bỏ các lần đó |
| --- | --- | --- | --- | --- | --- | --- | --- |
| WSR | đo | 5,0 % | 4,4 % | 0,160 | 0,153 | 0,499 | 0,474 |
| H7 | đo | 8,3 % | 4,7 % | 0,181 | 0,173 | 0,528 | 0,484 |
| R7 | đo | 7,4 % | 4,6 % | 0,210 | 0,200 | 0,614 | 0,569 |
| H5 | đo | 0,9 % | 0,9 % | 0,827 | 0,819 | 0,926 | 0,918 |
| WSR | không nhiễu | 5,8 % | 4,8 % | 0,203 | 0,193 | 0,636 | 0,599 |
| H7 | không nhiễu | 12,1 % | 6,1 % | 0,094 | 0,088 | 0,419 | 0,368 |
| R7 | không nhiễu | 10,2 % | 6,3 % | 0,181 | 0,169 | 0,590 | 0,530 |

- L1 tính trên chuỗi đo (D9). H7 và R7 đều dưới 12,5 %, nên không nhánh nào bị gắn `_SHORTCUT_SUSPECT`. Trên chuỗi không nhiễu, H7 là 12,1 %, sát ngưỡng nhưng không thuộc gate.
- Khi bỏ các lần bật ở giờ đầu ngày, R7 vẫn hơn WSR: E_12 0,200 so với 0,153, D 0,569 so với 0,474. Phần lợi của R7 không dựa vào giờ đầu ngày.
- Hình `m14_7_fig_start_hour.png`: giờ bật của mọi bộ báo trải khắp ngày, nhiều nhất quanh 12–13 UTC (19–20 giờ địa phương) và 18–20 UTC, tức mưa chiều tối. Không còn cột giờ 0 như ở m14_6.

## Dự đoán viết trước và kết quả

| Dự đoán (plan mục 4) | Kết quả |
| --- | --- |
| Q14_7a `AI_EARLIER_NOT_CONFIRMED` (khoảng 70 %) | Sai về nhãn: `AI_EARLIER_CONFIRMED` nhờ RF, sát biên. Đúng về hướng: lead của AI gần WSR, HGB không còn hơn |
| Q14_7b `NOT_REPLICATED` (khoảng 65 %) | Đúng |
| H5 phát hiện kém hơn H7, có thể kém WSR | Sai về chiều: H5 phát hiện nhiều hơn vì bật gần như liên tục (FA 5,55, H 19,9) |
| L1: H7, R7 dưới 12,5 % | Đúng (8,3 % và 7,4 %) |

## Cách đọc cho ĐATN (theo plan mục 8)

Kết quả rơi vào nhánh "`AI_EARLIER_CONFIRMED` không có `_SHORTCUT_SUSPECT`" của plan mục 8. Report nêu thêm ba điều mà nhãn không nói hết:
1. Phần lợi còn lại nhỏ, chỉ ở RF, và đạt ngưỡng chính với dư 0,0002. Nó là "bắt nhiều đợt hơn ở cùng mức báo sai", không phải "báo sớm hơn": lead trung vị của RF không dài hơn WSR.
2. Lợi thế lead khoảng 20 h của m14_5 và m14_6 không còn. Chuỗi kết quả trong ĐATN nên là: kết quả dương ở m14_5 và m14_6 → chẩn đoán lối tắt (m14_6 D17, D19) → kiểm lại với mưa thật (m14_7) → còn một phần lợi nhỏ về phát hiện của RF, không còn lợi thế lead.
3. Đây vẫn là giới hạn trên trong mô phỏng, chưa kiểm trên dữ liệu đo. WSR vẫn nên giữ vai trò luật chính; RF chỉ đủ để nói "có thể bổ sung, cần kiểm thêm".

Mọi trường hợp: report và ĐATN nêu cả m14_6 và m14_7.

## Gate, số lần khởi động, deviation

| Gate | Kết quả |
| --- | --- |
| R1 | FAIL ở lần chạy đầu (96,6 % ngày khớp, do phép chiếu khi tải, D12); PASS sau D13 (100 %, lệch ≤ 4e−14 mm) |
| G1 | PASS: SHA256 147/147; scikit-learn 1.8.0; WSR và HGB m14_5 trên EVAL trùng `m14_5_cell_metrics.csv` (5832 dòng, ≤ 4e−15); bootstrap trùng `m14_5_paired.csv`; hàm giờ bật trùng hậu kiểm m14_6 |
| G2 | PASS: hai lần chạy với s_h = 1/24 trùng m14_2 và m14_6, sai số 0 (sau độ lệch 1e−9 ngày của `t_atm`, D2); cân bằng nước ≤ 0,029 %; sai số mưa ≤ 5e−12 mm; 9/450 không hội tụ, ≤ 5 % mỗi tập |
| G3 | PASS: không chung năm; 2250 seed không trùng; 1550 so được với bảng seed m14_5/m14_6, 0 khác |
| G4 | PASS: 21 tên ở mọi mô hình; nhân quả 60 giờ của 3 nút SELECT (`dev`) và 60 giờ của 3 nút CONFIRM (đầu `confirm`), 0 thay đổi |
| G5 | PASS: `m14_7_selected.json` ở số thứ tự log 1266, ma trận CONFIRM ở 1272 |
| G6 | PASS: `pytest tests/temporal`, 32 PASS (gồm `test_m14_7_rain.py`, `test_m14_7_checkpoint.py`) |

Số lần khởi động (checkpoint, plan 6a):

| Bước | Lần khởi động | Đơn vị | Đơn vị bỏ qua khi chạy tiếp |
| --- | --- | --- | --- |
| `rain` | 1 (sau khi xóa checkpoint của lần chạy đầu, D13) | 350 | 0 |
| `extend` | 1 | 452 | 0 |
| `train` | 1 | 7 | 0 |
| `select` | 1 | 72 | 0 |
| `confirm` | 1 | 192 | 0 |

- `rain` chạy chính thức hai lần. Lần đầu FAIL R1 vì code tải lấy mẫu trên lưới gốc của IMERG thay vì lưới EPSG:4326 của `crawl`. Quynh chọn sửa một dòng (`crs="EPSG:4326"`), xóa checkpoint và chạy lại (D12, D13); bằng chứng lần đầu ở `results/m14_7/d12_first_rain/`.
- Các bước khác chạy chính thức một lần, không bị ngắt. Driver kiểm đường code chạy một lần sau `dev`, ngoài repo, có ngắt có chủ ý ở `train`, `select`, `confirm` (D11, D14).
- Deviation D1–D16 trong `artifacts/decisions/m14_7_deviations.md`.

Nhãn dữ liệu: `SIMULATED` (h, θ, FS), `SIMULATED_SENSOR` (chuỗi nút), `HISTORICAL_REMOTE_SENSING` (mưa IMERG 30 phút và mưa ngày GPM), `THIRD_PARTY_SENSOR` (dải nhiễu). Xác suất của AI là đầu ra mô hình.

## Giới hạn (plan mục 9, nguyên văn)

- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định; kết quả là giới hạn trên trong mô phỏng, không phải hiệu năng thật, không phải dự báo sạt lở.
- IMERG 30 phút là ước lượng vệ tinh trên ô 0,1°, trung bình vùng đệm 15 km; cường độ trong ngày bị làm mượt so với mưa tại điểm. Mưa của bộ báo vẫn chính là mưa đầu vào HYDRUS.
- Tổng ngày giữ theo m14_5/m14_6, kể cả chỗ lệch tải của MCC (m14_2 D17).
- Không còn mùa nào chưa thấy; CONFIRM đã được dùng ở m14_6 với mưa chia đều.
- Các ô dùng chung chuỗi đo; các đợt trong một mùa không độc lập.
- Dải nhiễu từ hai nút Pukrongta mùa khô. Không QC, health, fusion hay độ nghiêng.

Thêm (không thuộc plan mục 9): 6 lần chạy CONFIRM không hội tụ bị bỏ, trong đó có cấu hình chính ở TT năm 2003; nếu các lần đó rơi vào mưa lớn thì phần bị bỏ thiên về những đợt khó.

Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật.
