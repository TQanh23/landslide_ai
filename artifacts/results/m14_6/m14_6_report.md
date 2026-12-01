# m14_6 report: AI có cảnh báo sớm hơn WSR không? Xác nhận trên 11 mùa mưa mới

**Q14_6a là `AI_EARLIER_CONFIRMED` (nhánh A1 và A2 `EARLY_BETTER`; A2 trùng A1; A3 = RF `EARLY_NOT_BETTER`). Q14_6b là `REPLICATED`.** Phân tích độ nhạy S1 (bỏ 3 lần chạy `SATURATED`) cho cùng nhãn ở cả ba nhánh.

**Cảnh báo khi đọc verdict (phát hiện hậu kiểm, không đổi verdict).** Phần lớn phần lợi về lead gắn với cách chia mưa ngày của mô phỏng. Mưa GPM ngày được chia đều cho 24 giờ, nên `rain_1h` của giờ đầu ngày UTC đã bằng 1/24 tổng mưa của cả ngày. Trong 3001 lần phát hiện của A1, 67,5 % có đợt báo bắt đầu ở đúng giờ đầu ngày UTC; nếu phân bố đều thì con số này là 4,2 %, và WSR là 5,3 %. Nếu bỏ các lần phát hiện đó, E_12 của A1 còn 0,152, của WSR còn 0,161. Q14_6b cũng chịu ảnh hưởng: bỏ các lần bật ở giờ đầu ngày UTC, D của HGB còn 0,183 so với 0,426 của WSR. Vì vậy kết quả này chưa cho phép viết "AI cảnh báo sớm hơn" cho mưa thật. Chi tiết ở mục "Hậu kiểm".

## Dữ liệu

CONFIRM gồm các mùa 2001–2009, 2024, 2025 ở MCC và TT. Có 198 lần chạy HYDRUS, 990 nút ảo. Bước `count` thấy 1063 đợt nguy hiểm theo ô ở 84 ô, từ 469 cặp (vị trí × ngày); 834 đợt ở TT và 229 đợt ở MCC. Ba lần chạy bị `SATURATED` và dùng chuỗi đến giờ bão hòa theo amendment A3 (TT, B2′(150): Rosetta Ks × 1 2024 từ 8/9/2024 03:00, Rosetta Ks × 1 2025 từ 30/9/2025 02:00, Carsel–Parrish Ks × 10 2024 từ 8/9/2024 04:00, giờ địa phương). Mưa MCC của CONFIRM là lần tải mới ở tâm MCC, còn mưa MCC của SELECT và EVAL là file `YenBai_001` cũ; m14_2 D17 cho thấy collection đã đổi giá trị một số ngày, nên hai nguồn có thể khác nhau ở cách tải.

Ngưỡng của WSR (κ = 1, r = 80 mm) và τ của A1 được giữ nguyên từ m14_4 và m14_5. Trên SELECT, quy tắc của plan chọn τ = 0,0068 và h = 0 cho A2, nên A2 trùng hẳn A1. Cặp h = 6 cho cùng E_12 (0,294) và quy tắc hòa lấy h nhỏ hơn. Trong ba mô hình mới, RF có E_12 cao nhất trên SELECT (RF 0,321; LGBM 0,307; XGB 0,276), nên A3 là RF với τ = 0,0079.

## Bảng chính: CONFIRM, chuỗi đo

| Bộ báo | τ; h | E_12 | D | FA / 30 ngày | H / 30 ngày | Lead trung vị (p10–p90), h |
| --- | --- | --- | --- | --- | --- | --- |
| WSR κ = 1, r = 80 | n/a | 0,182 (968 / 5315) | 0,450 (2393) | 0,37 | 6,3 | 8,8 (3,7–37,8) |
| A1 (HGB m14_5) | 0,0068; 0 | 0,517 (2748 / 5315) | 0,565 (3001) | 0,56 | 7,4 | 20,0 (12,0–44,0) |
| A2 (HGB + giữ báo động) | 0,0068; 0 | 0,517 (2748 / 5315) | 0,565 (3001) | 0,56 | 7,4 | 20,0 (12,0–44,0) |
| A3 (RF) | 0,0079; 0 | 0,532 (2825 / 5315) | 0,579 (3077) | 0,58 | 7,9 | 20,0 (13,0–44,0) |

Chênh lệch AI − WSR, khoảng tin cậy 98,33 % (ba nhánh, phân vị 0,833 và 99,167):

| Nhánh | Δ | Điểm | KTC 98,33 % theo lần chạy | KTC 98,33 % theo ô |
| --- | --- | --- | --- | --- |
| A1 | ΔE_12 | +0,335 | +0,254 … +0,414 | +0,228 … +0,494 |
| A1 | ΔD | +0,114 | +0,077 … +0,150 | +0,077 … +0,155 |
| A1 | ΔFA | +0,18 | +0,09 … +0,33 | +0,12 … +0,32 |
| A1 | ΔH | +1,13 | -0,30 … +3,79 | -0,00 … +2,98 |
| A1 | Δlead trung vị (h) | +11,2 | +9,2 … +12,8 | +6,3 … +12,2 |
| A2 | ΔE_12 | +0,335 | +0,254 … +0,414 | +0,228 … +0,494 |
| A2 | ΔD | +0,114 | +0,077 … +0,150 | +0,077 … +0,155 |
| A2 | ΔFA | +0,18 | +0,09 … +0,33 | +0,12 … +0,32 |
| A2 | ΔH | +1,13 | -0,30 … +3,79 | -0,00 … +2,98 |
| A2 | Δlead trung vị (h) | +11,2 | +9,2 … +12,8 | +6,3 … +12,2 |
| A3 | ΔE_12 | +0,349 | +0,267 … +0,428 | +0,243 … +0,512 |
| A3 | ΔD | +0,129 | +0,095 … +0,161 | +0,094 … +0,170 |
| A3 | ΔFA | +0,21 | +0,15 … +0,32 | +0,18 … +0,30 |
| A3 | ΔH | +1,56 | +0,40 … +3,68 | +1,04 … +2,74 |
| A3 | Δlead trung vị (h) | +11,2 | +9,2 … +13,2 | +7,2 … +12,2 |

Bốn điều kiện của `EARLY_BETTER`:

| Nhánh | 1: ΔE_12 | 2: ΔD | 3: ΔFA | 4: ΔH | Verdict nhánh |
| --- | --- | --- | --- | --- | --- |
| A1 | đạt | đạt | đạt | đạt | `EARLY_BETTER` |
| A2 | đạt | đạt | đạt | đạt | `EARLY_BETTER` |
| A3 | đạt | đạt | không | đạt | `EARLY_NOT_BETTER` |

- A1 và A2 đạt cả bốn điều kiện. Điều kiện 3 đạt sát biên: ΔFA = +0,18 so với biên 0,20, và cận trên của KTC (+0,33) vượt biên. Plan chỉ xét giá trị điểm của ΔFA.
- A3 không đạt điều kiện 3: ΔFA = +0,208.
- A1 và A2 là cùng một bộ báo, nên đây là một kết quả dương, không phải hai.
- A1 báo sai nhiều hơn WSR (0,56 so với 0,37 lần / 30 ngày). Giờ bật hơn 1,1 giờ / 30 ngày.

## Q14_6b: lặp lại Q14_5a (A1, KTC 95 %)

| A1 − WSR, so cặp theo ô | Trung vị | KTC 95 % theo ô | KTC 95 % theo lần chạy |
| --- | --- | --- | --- |
| Δ phát hiện | +0,200 | +0,150 … +0,200 | +0,114 … +0,200 |
| Δ báo sai / 30 ngày | +0,17 | +0,09 … +0,31 | +0,07 … +0,31 |

D gộp: A1 0,565, WSR 0,450. Trung vị phát hiện qua ô: A1 1,00, WSR 0,78. Số ô được chấm: 84.

Quy tắc Q14_5a đạt cả ba điều kiện, nên Q14_6b là `REPLICATED`. D gộp cũng cao hơn WSR trên CONFIRM, khác với SELECT ở m14_5a. Cảnh báo ở đầu report áp cho cả kết quả này.

## Độ nhạy S1, S2 của amendment A3 (mô tả, không đổi verdict)

**S1.** Q14_6a khi bỏ hẳn 3 lần chạy `SATURATED` (cùng τ, h, mô hình A3; hai tầng còn 20 và 21 lần chạy; 84 ô, 5010 đợt × nút). Chuỗi đo được chấm lại và trùng `m14_6_cell_metrics.csv` trước khi tính.

| Nhánh | E_12 AI / WSR | ΔE_12 | KTC 98,33 % lần chạy | KTC 98,33 % ô | ΔD cận dưới | ΔFA | ΔH | Nhãn |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A1 | 0,502 / 0,193 | +0,308 | +0,230 … +0,386 | +0,209 … +0,457 | +0,070 | +0,18 | +1,15 | `EARLY_BETTER` |
| A2 | 0,502 / 0,193 | +0,308 | +0,230 … +0,386 | +0,209 … +0,457 | +0,070 | +0,18 | +1,15 | `EARLY_BETTER` |
| A3 | 0,517 / 0,193 | +0,324 | +0,244 … +0,407 | +0,223 … +0,481 | +0,089 | +0,21 | +1,58 | `EARLY_NOT_BETTER` |

Không nhánh nào đổi nhãn; Q14_6a vẫn là `AI_EARLIER_CONFIRMED`.

**S2.** FS giải tích khi đất bão hòa tới mặt (h(z) = z), 27 ô mỗi lần chạy. Không chấm bộ báo nào sau giờ cắt.

| Lần chạy | Giờ cắt (giờ mùa) | Ô có FS bão hòa < 1 | Ô có FS < 1 tại giờ cắt | FS bão hòa < 1 nhưng chưa < 1 tại giờ cắt | Ô có đợt trước giờ cắt |
| --- | --- | --- | --- | --- | --- |
| `TT_ROSETTA3_Ks1_B2p_150_ET0_2024` | 3836 | 21 | 17 | 4 | 17 |
| `TT_ROSETTA3_Ks1_B2p_150_ET0_2025` | 4363 | 21 | 16 | 5 | 16 |
| `TT_CARSEL_PARRISH_CL_Ks10_B2p_150_ET0_2024` | 3837 | 21 | 17 | 4 | 17 |

Ở mỗi lần chạy có 4 hoặc 5 ô sẽ có FS < 1 khi bão hòa tới mặt nhưng chưa xuống dưới 1 tại giờ cắt. Đó là số ô có thể đã mất đợt nguy hiểm do cách cắt; bão hòa tới mặt là trường hợp cận trên, không phải trạng thái HYDRUS đã tính.

## So với dự đoán viết trước

Q14_6a đúng với dự đoán (`AI_EARLIER_CONFIRMED`, qua A1). Q14_6b sai: dự đoán là `NOT_REPLICATED`. Dự đoán của A2 rằng mọi mô hình cây có E_12 trên SELECT trong ±0,03 của HGB đúng với cả ba (HGB 0,294; RF 0,321; LGBM 0,307; XGB 0,276). Dự đoán rằng RF có báo sai thấp hơn A1 không đúng trên CONFIRM (0,58 so với 0,56). Dự đoán của A1 rằng LR và GRU có E_12 gần A1 nhưng giờ bật cao hơn là đúng: ΔH của LR là +4,8 và của GRU là +2,8 giờ / 30 ngày.

## So sánh mô hình (mô tả)

**Bảng này không phải phép thử; chọn mô hình có số tốt nhất từ bảng này sau khi đã thấy CONFIRM là chọn hậu kiểm.** Giá trị và KTC 95 % không hiệu chỉnh, bootstrap theo lần chạy; KTC theo ô ở `m14_6_model_compare.csv`.

| Bộ báo | E_6 | E_12 | E_24 | D | FA | H | Lead (h) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| WSR κ = 1, r = 80 | 0,33 (0,29–0,36) | 0,18 (0,15–0,22) | 0,10 (0,07–0,13) | 0,45 (0,39–0,50) | 0,37 (0,31–0,39) | 6,3 (5,1–7,3) | 8,8 (7,8–10,8) |
| A1 (HGB m14_5) | 0,55 (0,48–0,61) | 0,52 (0,45–0,58) | 0,19 (0,15–0,24) | 0,56 (0,49–0,63) | 0,56 (0,46–0,65) | 7,4 (6,3–9,6) | 20,0 (19,0–22,0) |
| A2 (HGB + giữ báo động) | 0,55 (0,48–0,61) | 0,52 (0,45–0,58) | 0,19 (0,15–0,24) | 0,56 (0,49–0,63) | 0,56 (0,46–0,65) | 7,4 (6,3–9,6) | 20,0 (19,0–22,0) |
| A3 (RF) | 0,56 (0,49–0,63) | 0,53 (0,46–0,59) | 0,20 (0,15–0,24) | 0,58 (0,51–0,64) | 0,58 (0,52–0,65) | 7,9 (7,1–9,5) | 20,0 (19,0–22,0) |
| XGB | 0,53 (0,45–0,60) | 0,50 (0,42–0,57) | 0,18 (0,14–0,22) | 0,54 (0,46–0,61) | 0,46 (0,39–0,56) | 6,8 (5,8–8,9) | 20,0 (19,0–22,0) |
| LGBM | 0,54 (0,46–0,61) | 0,50 (0,42–0,56) | 0,18 (0,14–0,22) | 0,56 (0,48–0,63) | 0,48 (0,42–0,59) | 6,2 (5,1–7,8) | 20,0 (18,0–21,0) |
| LR | 0,57 (0,49–0,63) | 0,55 (0,48–0,61) | 0,23 (0,18–0,29) | 0,58 (0,50–0,64) | 0,47 (0,40–0,51) | 11,1 (9,1–12,4) | 21,0 (20,0–24,0) |
| GRU | 0,56 (0,48–0,62) | 0,53 (0,46–0,59) | 0,19 (0,15–0,24) | 0,57 (0,49–0,63) | 0,42 (0,36–0,49) | 9,2 (6,8–12,3) | 20,0 (19,0–22,0) |
| HGB-60R | 0,55 (0,47–0,61) | 0,52 (0,45–0,58) | 0,18 (0,14–0,23) | 0,57 (0,49–0,63) | 0,52 (0,46–0,60) | 7,1 (6,0–8,8) | 20,0 (19,0–21,0) |

- Mọi mô hình, kể cả hồi quy logistic, cho E_12 từ 0,50 đến 0,55. Các họ mô hình gần nhau: thông tin đầu vào quyết định, không phải họ mô hình.
- HGB-60R chỉ dùng kênh 60 cm và mưa, cùng loại thông tin với WSR, và cho E_12 bằng HGB (0,52). Phần lợi không đến từ kênh 20 và 40 cm.

## Mô tả (không vào verdict)

Lead là trung vị và phân vị 10–90 của các lần phát hiện.

| Nhóm | Bộ báo | Ô | Đợt × nút | E_6 | E_12 | E_24 | D | FA | H | Lead trung vị (p10–p90), h |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ALL, đo | WSR κ = 1, r = 80 | 84 | 5315 | 0,33 | 0,18 | 0,10 | 0,45 | 0,37 | 6,3 | 8,8 (3,7–37,8) |
| ALL, đo | A1 (HGB m14_5) | 84 | 5315 | 0,55 | 0,52 | 0,19 | 0,56 | 0,56 | 7,4 | 20,0 (12,0–44,0) |
| ALL, đo | A2 (HGB + giữ báo động) | 84 | 5315 | 0,55 | 0,52 | 0,19 | 0,56 | 0,56 | 7,4 | 20,0 (12,0–44,0) |
| ALL, đo | A3 (RF) | 84 | 5315 | 0,56 | 0,53 | 0,20 | 0,58 | 0,58 | 7,9 | 20,0 (13,0–44,0) |
| ALL, không nhiễu | WSR κ = 1, r = 80 | 84 | 1063 | 0,46 | 0,25 | 0,14 | 0,59 | 0,47 | 12,7 | 8,8 (4,8–39,4) |
| ALL, không nhiễu | A1 (HGB m14_5) | 84 | 1063 | 0,53 | 0,48 | 0,15 | 0,55 | 0,40 | 7,3 | 19,0 (11,0–43,0) |
| ALL, không nhiễu | A2 (HGB + giữ báo động) | 84 | 1063 | 0,53 | 0,48 | 0,15 | 0,55 | 0,40 | 7,3 | 19,0 (11,0–43,0) |
| ALL, không nhiễu | A3 (RF) | 84 | 1063 | 0,54 | 0,51 | 0,17 | 0,56 | 0,41 | 7,1 | 20,0 (13,4–43,0) |
| vị trí MCC, đo | WSR κ = 1, r = 80 | 38 | 1145 | 0,43 | 0,22 | 0,14 | 0,60 | 0,34 | 5,9 | 7,8 (3,2–31,8) |
| vị trí MCC, đo | A1 (HGB m14_5) | 38 | 1145 | 0,76 | 0,73 | 0,27 | 0,77 | 0,54 | 6,9 | 21,0 (14,0–40,0) |
| vị trí MCC, đo | A2 (HGB + giữ báo động) | 38 | 1145 | 0,76 | 0,73 | 0,27 | 0,77 | 0,54 | 6,9 | 21,0 (14,0–40,0) |
| vị trí MCC, đo | A3 (RF) | 38 | 1145 | 0,79 | 0,77 | 0,29 | 0,80 | 0,62 | 8,1 | 21,0 (14,0–42,0) |
| vị trí TT, đo | WSR κ = 1, r = 80 | 84 | 4170 | 0,30 | 0,17 | 0,09 | 0,41 | 0,37 | 6,6 | 8,8 (3,7–37,9) |
| vị trí TT, đo | A1 (HGB m14_5) | 84 | 4170 | 0,49 | 0,46 | 0,17 | 0,51 | 0,47 | 7,2 | 19,0 (12,0–46,0) |
| vị trí TT, đo | A2 (HGB + giữ báo động) | 84 | 4170 | 0,49 | 0,46 | 0,17 | 0,51 | 0,47 | 7,2 | 19,0 (12,0–46,0) |
| vị trí TT, đo | A3 (RF) | 84 | 4170 | 0,50 | 0,47 | 0,17 | 0,52 | 0,50 | 7,6 | 19,0 (12,0–45,9) |
| cột B1, đo | WSR κ = 1, r = 80 | 13 | 1220 | 0,32 | 0,27 | 0,18 | 0,35 | 0,40 | 5,3 | 24,8 (6,8–51,8) |
| cột B1, đo | A1 (HGB m14_5) | 13 | 1220 | 0,36 | 0,35 | 0,27 | 0,37 | 0,48 | 6,2 | 34,0 (15,0–54,0) |
| cột B1, đo | A2 (HGB + giữ báo động) | 13 | 1220 | 0,36 | 0,35 | 0,27 | 0,37 | 0,48 | 6,2 | 34,0 (15,0–54,0) |
| cột B1, đo | A3 (RF) | 13 | 1220 | 0,40 | 0,37 | 0,29 | 0,41 | 0,58 | 7,7 | 34,0 (13,9–56,0) |
| cột B2p_150, đo | WSR κ = 1, r = 80 | 35 | 2445 | 0,36 | 0,08 | 0,00 | 0,61 | 0,32 | 6,1 | 6,8 (2,8–14,8) |
| cột B2p_150, đo | A1 (HGB m14_5) | 35 | 2445 | 0,77 | 0,71 | 0,06 | 0,79 | 0,56 | 7,9 | 18,0 (11,0–23,0) |
| cột B2p_150, đo | A2 (HGB + giữ báo động) | 35 | 2445 | 0,77 | 0,71 | 0,06 | 0,79 | 0,56 | 7,9 | 18,0 (11,0–23,0) |
| cột B2p_150, đo | A3 (RF) | 35 | 2445 | 0,77 | 0,73 | 0,06 | 0,80 | 0,56 | 8,0 | 18,0 (12,0–23,0) |
| cột B2p_300, đo | WSR κ = 1, r = 80 | 36 | 1650 | 0,28 | 0,26 | 0,18 | 0,29 | 0,38 | 7,3 | 26,8 (11,2–45,8) |
| cột B2p_300, đo | A1 (HGB m14_5) | 36 | 1650 | 0,36 | 0,35 | 0,32 | 0,37 | 0,58 | 9,1 | 37,0 (18,0–55,0) |
| cột B2p_300, đo | A2 (HGB + giữ báo động) | 36 | 1650 | 0,36 | 0,35 | 0,32 | 0,37 | 0,58 | 9,1 | 37,0 (18,0–55,0) |
| cột B2p_300, đo | A3 (RF) | 36 | 1650 | 0,37 | 0,36 | 0,33 | 0,37 | 0,61 | 8,9 | 39,0 (20,0–54,0) |
| thời kỳ 2001-2009, đo | WSR κ = 1, r = 80 | 55 | 4000 | 0,31 | 0,17 | 0,07 | 0,44 | 0,32 | 5,6 | 8,8 (3,7–36,8) |
| thời kỳ 2001-2009, đo | A1 (HGB m14_5) | 55 | 4000 | 0,52 | 0,48 | 0,15 | 0,54 | 0,49 | 6,2 | 20,0 (11,0–42,0) |
| thời kỳ 2001-2009, đo | A2 (HGB + giữ báo động) | 55 | 4000 | 0,52 | 0,48 | 0,15 | 0,54 | 0,49 | 6,2 | 20,0 (11,0–42,0) |
| thời kỳ 2001-2009, đo | A3 (RF) | 55 | 4000 | 0,54 | 0,51 | 0,17 | 0,56 | 0,55 | 7,7 | 20,0 (12,0–41,1) |
| thời kỳ 2024-2025, đo | WSR κ = 1, r = 80 | 82 | 1315 | 0,36 | 0,22 | 0,18 | 0,47 | 0,38 | 8,9 | 9,2 (3,5–39,8) |
| thời kỳ 2024-2025, đo | A1 (HGB m14_5) | 82 | 1315 | 0,63 | 0,61 | 0,30 | 0,64 | 0,68 | 10,5 | 20,0 (14,0–47,0) |
| thời kỳ 2024-2025, đo | A2 (HGB + giữ báo động) | 82 | 1315 | 0,63 | 0,61 | 0,30 | 0,64 | 0,68 | 10,5 | 20,0 (14,0–47,0) |
| thời kỳ 2024-2025, đo | A3 (RF) | 82 | 1315 | 0,62 | 0,60 | 0,29 | 0,63 | 0,62 | 9,5 | 20,0 (14,0–47,0) |

- Trên chuỗi không nhiễu, E_12 của A1 là 0,48 và của WSR là 0,25. D của WSR (0,59) cao hơn của A1 (0,55). Phần lợi về số đợt ở chuỗi đo nằm ở việc chịu nhiễu, phần lợi về lead thì không.
- Phần lợi lead lớn nhất ở cột B2′(150) (E_12 0,71 so với 0,08) và có ở cả hai vị trí, cả hai thời kỳ IMERG. Ba lần chạy bị cắt đều thuộc TT, B2′(150), 2024–2025.

Hình `m14_6_fig_lead.png` (E_L theo L; đường A1 nằm dưới đường A2 vì hai nhánh trùng nhau) và `m14_6_fig_lead_models.png` (mọi mô hình).

**Bão Yagi (minh họa).** Hình `m14_6_fig_yagi.png`, cấu hình chính m14_2, 5 nút mỗi vị trí. Ở TT, FS xuống dưới 1 rạng sáng 8/9/2024 giờ địa phương và chuỗi dừng lúc 03:00 vì bão hòa; A1 bật ở cả 5 nút khoảng 08:00 ngày 7/9, WSR bật ở 4 nút vào buổi tối cùng ngày. Ở MCC, FS thấp nhất khoảng 1,1, không có đợt nguy hiểm của cấu hình chính, nhưng cả hai bộ báo đều bật. Giờ bật 08:00 địa phương là 01:00 UTC, tức giờ đầu của ngày mưa UTC. Đường dọc là vụ sạt lở 9/9/2024 15:30 ở Tân Phượng, Lục Yên ([VnExpress](https://vnexpress.net/hau-qua-bao-yagi-4790589.html)); dải xám là đợt mưa 19h 6/9 đến 6h 8/9, trong đó có sạt lở ở Trạm Tấu và Mù Cang Chải ([Báo Lào Cai](https://baolaocai.vn/22/328433/Yen-Bai-da-co-1-nguoi-chet-thiet-hai-tren-400-nha-tren-600-ha-cay-trong-nhieu-tuyen-giao-thong.aspx)). Đây là ngày của khu vực, không phải nhãn của từng nút, và Tân Phượng không gần hai vị trí.

## Hậu kiểm: giờ bắt đầu của đợt báo (viết sau khi đã thấy CONFIRM, chỉ mô tả)

Script `run_m14_6_posthoc_start_hour.py`, đọc `m14_6_episodes.csv`. "Giờ đầu ngày UTC" là sáu ô 10 phút kết thúc trong (00:00, 01:00]; mô hình AI quyết giờ đó lúc 01:00 UTC. Nếu đều, tỷ lệ là 1/24 = 4,2 %.

| Bộ báo | Chuỗi | Phát hiện bắt đầu ở giờ đầu ngày UTC | Riêng lead ≥ 12 h | E_12 | E_12 khi bỏ các lần đó |
| --- | --- | --- | --- | --- | --- |
| WSR | không nhiễu | 6,1 % | 12,8 % | 0,249 | 0,217 |
| A1 | không nhiễu | 69,7 % | 75,5 % | 0,480 | 0,118 |
| A3 (RF) | không nhiễu | 78,0 % | 81,5 % | 0,514 | 0,095 |
| WSR | đo | 5,3 % | 11,7 % | 0,182 | 0,161 |
| A1 | đo | 67,5 % | 70,7 % | 0,517 | 0,152 |
| A3 (RF) | đo | 74,9 % | 78,4 % | 0,532 | 0,115 |
| XGB | đo | 75,6 % | 77,6 % | 0,498 | 0,111 |
| LGBM | đo | 66,6 % | 71,8 % | 0,498 | 0,140 |
| LR | đo | 86,1 % | 86,7 % | 0,549 | 0,073 |
| GRU | đo | 79,3 % | 81,0 % | 0,531 | 0,101 |
| HGB-60R | đo | 70,3 % | 73,8 % | 0,519 | 0,136 |

- Lead trung vị 20–21 h của các mô hình AI gần bằng độ dài còn lại của ngày mưa. Mô hình bật ở giờ đầu ngày, khi `rain_1h` đã cho biết tổng mưa của ngày đó. Một phần cũng vì trong mô phỏng mưa của một ngày luôn bắt đầu lúc 00:00 UTC; hai nguyên nhân này không tách được từ dữ liệu ở đây, nhưng cả hai đều do cách chia mưa.
- Code không nhìn trước: mưa của giờ k đúng là đầu vào HYDRUS của giờ k, và G4 PASS. Nhưng với mưa thật, tổng mưa của ngày không biết được lúc 01:00. WSR dùng R72 nên ít bị ảnh hưởng hơn.
- Phép bỏ này thô: nếu không bật ở giờ đầu, mô hình có thể bật muộn hơn vài giờ mà vẫn đạt lead 12 h. Vì vậy 0,152 là cận dưới của phần còn lại, không phải hiệu năng khi mưa theo giờ thật. Trả lời đúng cần chạy lại HYDRUS, đặc trưng và huấn luyện với mưa IMERG 30 phút, trong một plan mới.
- Điều này cũng áp cho m14_5: HGB ở đó học từ cùng cách chia mưa, và `rain_1h` là đặc trưng quan trọng nhất.

## Gate và số lần chạy

| Gate | Kết quả |
| --- | --- |
| G1 | PASS: SHA256 94/94; scikit-learn 1.8.0; A1 và WSR trùng `m14_5_cell_metrics.csv` trên EVAL (5832 dòng, sai số ≤ 4e−15), gộp 0,62 / 0,48 |
| G2 | FAIL ở `extend` (3 lần chạy `SATURATED`), PASS sau amendment A3; MCC 2017 trùng m14_2, sai số 0; cân bằng nước ≤ 0,015 % |
| G3 | PASS: không chung năm; 990 seed 160000–161974 không trùng |
| G4 | PASS: 21 tên ở mọi mô hình; nhân quả 60 giờ của 3 nút CONFIRM không đổi (và 40 giờ SELECT ở `dev`) |
| G5 | PASS: `m14_6_selected.json` ở số thứ tự log 53, ma trận CONFIRM sau đó |
| G6 | PASS: `pytest tests/temporal`, 23 PASS ở bước `report`; 24 PASS sau khi thêm `test_m14_6_saturated.py` (D18) |

Mỗi bước chính thức chạy một lần: `extend`, `g2_a3`, `count`, `dev`, `train_new`, `select`, `confirm`, `report`. Kiểm đường code trên SELECT đổi nhãn: một lần dở dang (D13) và một lần trọn vẹn (D15). Sau đó có một lần chấm lại chuỗi đo cho S1 (D18). Deviation D1–D18 trong `artifacts/decisions/m14_6_deviations.md`; amendment A1, A2, A3. Bản A3 trên `main` là hợp đồng; agent chạy `count` đến `confirm` với bản A3 tự viết (`m14_6_plan_amendment_A3_local.md`), cùng cách chấm nhưng thiếu S1, S2 và một test; phần thiếu làm bù sau `confirm` (D18).

Nhãn dữ liệu: `SIMULATED` (h, θ, FS), `SIMULATED_SENSOR` (chuỗi nút), `HISTORICAL_REMOTE_SENSING` (mưa GPM), `THIRD_PARTY_SENSOR` (dải nhiễu), `HISTORICAL_EVENT` (ngày Yagi). Xác suất của AI là đầu ra mô hình.

## Giới hạn (plan mục 11, nguyên văn)

- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định. AI và WSR được chấm trong cùng thế giới mô phỏng mà AI đã học: kết quả là giới hạn trên trong mô phỏng, không phải hiệu năng thật, không phải dự báo sạt lở.
- Mưa GPM ngày chia đều theo giờ; mưa của bộ báo chính là mưa đầu vào HYDRUS, không có sai số giữa mưa đo và mưa tác động. Phần lợi về lead dựa trên mưa vì vậy là trường hợp tốt nhất cho AI.
- Các ô dùng chung chuỗi đo; nhiều đợt đến từ cùng một trận mưa. Bootstrap theo lần chạy có 22 lần chạy mỗi tầng, tốt hơn 6 của m14_5 nhưng các đợt trong một mùa vẫn không độc lập.
- L = 12 h được chọn sau khi thấy lead của m14_5 (mục 0).
- Dải nhiễu từ hai nút Pukrongta mùa khô. Không QC, health, fusion hay độ nghiêng.

Giới hạn thêm (A3_local mục 3, nguyên văn):

- Ở ba lần chạy `SATURATED`, các đợt nguy hiểm, báo sai và giờ bật sau giờ bão hòa không được tính. Một đợt báo bắt đầu trước giờ bão hòa mà đợt nguy hiểm tương ứng nằm sau giờ đó sẽ bị tính là báo sai. Điều này áp như nhau cho mọi bộ báo.
- Ba lần chạy đều ở TT, cột B2′(150), và đều thuộc thời kỳ 2024–2025. So sánh theo thời kỳ, vị trí và cột chịu ảnh hưởng của việc cắt này.

Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật.
