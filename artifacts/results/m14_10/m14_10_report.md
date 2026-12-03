# m14_10: nhánh phụ cảm biến không lỗi (S1) và hoàn hảo (S0)

**m14_10 là nhánh phụ. Kết quả chính vẫn là m14_7 trên chuỗi đo.**

- **Q14_10a (S1, không lỗi): `S1_AI_EARLIER_NOT_CONFIRMED`.** H_S1 và R_S1 đều `EARLY_NOT_BETTER` so với WSR_S1* (κ = 0, r = 80).
- **Q14_10b (S0, hoàn hảo): `S0_AI_EARLIER_CONFIRMED`.** R_S0 `EARLY_BETTER` so với WSR_S0* (κ = 0, r = 80); H_S0 `EARLY_NOT_BETTER`. Không nhánh nào bị `_SHORTCUT_SUSPECT` (R_S0 bật ở giờ đầu ngày UTC 6,3 %).
- **Q14_10c (S0, độ ẩm có giúp không): `MOISTURE_ADDS_NOTHING`.** R_S0 − RR: ΔD +0,036, KTC 95 % theo lần chạy +0,007 … +0,062 nhưng theo ô −0,009 … +0,077.

Sự thật ở đây là FS < 1 của mô hình HYDRUS, không phải sạt lở thật. Prototype thử nghiệm, không tuyên bố vận hành. Plan `artifacts/decisions/m14_10_plan.md` (SHA256 LF `b76c8e71…`), deviation D1–D14 (`artifacts/decisions/m14_10_deviations.md`, ghi trước `train`, D14 trước `select`). Gate: G1, G2, G3 (SELECT, CONFIRM), G4, G5 đều PASS. Mỗi bước chạy chính thức một lần, không lần khởi động lại nào (train 15 đơn vị, select 72, confirm 192). Provenance: HYDRUS `SIMULATED`; chuỗi nút ở cả ba mức `SIMULATED_SENSOR`; mưa IMERG `HISTORICAL_REMOTE_SENSING`; dải nhiễu `THIRD_PARTY_SENSOR`.

## Ba mức và các kiểm tra

M là chuỗi đo của m14_7 (không đổi). S1 = `clip(rint(100θ + offset0 + AR(1)), 0, 100)` cùng seed nút với M (bỏ glitch, bước nhảy lắp lại, kẹt 100, số 0, mất gói, mất kết nối). S0 = 100θ đúng, một chuỗi mỗi lần chạy, nên S0 có 1 228 đợt × chuỗi so với 6 140 ở M và S1.

- G1: 13 file m14_7 trùng SHA256 mirror; scikit-learn 1.8.0; ở mức M, file chấm SELECT của 2 lần chạy trùng m14_7 từng giá trị. Thêm: trên CONFIRM, WSR, H7, R7 ở mức M trùng `m14_7_main_table.csv` ở mọi chỉ số, và WSR ở S0 cho đúng số đã biết ở plan mục 0 (E_12 0,203; D 0,636; FA 0,55).
- G2: `draw_parts` trùng `sensor.draw` ở mọi trường, p và trạng thái rng trên 20 seed; AR(1) + glitch = `noise` đúng từng giá trị. Ở 1 116 654 ô không lỗi, không glitch, chưa lắp lại, M = S1 đúng (0 ô khác).

## Bảng chính (CONFIRM, 192 lần chạy, 3 đất × 3 cột × 2 vị trí)

WSR* = ô WSR chọn lại trên SELECT của mức đó theo quy tắc a (FA ≤ 0,395, H ≤ 7,10 h / 30 ngày). Ở M, WSR* chính là WSR.

| Mức | Bộ báo | E_12 | D | FA / 30 ngày | H / 30 ngày | Lead trung vị (p10–p90), h |
| --- | --- | --- | --- | --- | --- | --- |
| M | WSR (κ = 1, r = 80) = WSR* | 0,160 | 0,499 | 0,45 | 5,9 | 6,5 (1,8–35,8) |
| M | H7 | 0,181 | 0,528 | 0,50 | 1,6 | 5,0 (1,0–35,0) |
| M | R7 | 0,210 | 0,614 | 0,45 | 2,4 | 6,0 (2,0–33,0) |
| M | RR (chỉ mưa) | 0,170 | 0,586 | 0,43 | 1,8 | 4,0 (2,0–32,0) |
| S1 | WSR (κ = 1, r = 80) | 0,223 | 0,650 | 0,63 | 10,6 | 6,8 (1,8–36,8) |
| S1 | WSR* (κ = 0, r = 80) | 0,184 | 0,575 | 0,46 | 6,0 | 6,5 (1,8–36,8) |
| S1 | H_S1 | 0,145 | 0,471 | 0,47 | 1,1 | 5,0 (1,0–35,0) |
| S1 | R_S1 | 0,163 | 0,587 | 0,40 | 1,9 | 5,0 (2,0–31,0) |
| S0 | WSR (κ = 1, r = 80) | 0,203 | 0,636 | 0,55 | 9,7 | 6,8 (1,8–36,8) |
| S0 | WSR* (κ = 0, r = 80) | 0,169 | 0,569 | 0,38 | 5,7 | 5,8 (1,8–32,8) |
| S0 | H_S0 | 0,140 | 0,356 | 0,28 | 0,8 | 6,0 (1,0–38,0) |
| S0 | R_S0 | 0,290 | 0,621 | 0,43 | 2,3 | 10,0 (2,0–39,0) |
| S0 | RR (chỉ mưa) | 0,170 | 0,586 | 0,43 | 1,8 | 4,0 (2,0–32,0) |

Verdict (AI − WSR*, KTC 97,5 %, theo lần chạy; theo ô):

| Nhánh | ΔE_12 | ΔD | ΔFA | ΔH | Nhãn |
| --- | --- | --- | --- | --- | --- |
| H_S1 | −0,039 (−0,075 … −0,003; −0,079 … +0,001) | −0,105 (−0,150 … −0,061) | +0,01 (−0,08 … +0,10) | −4,9 | `EARLY_NOT_BETTER` |
| R_S1 | −0,021 (−0,042 … +0,001; −0,036 … −0,007) | +0,012 (−0,035 … +0,058) | −0,06 (−0,12 … +0,00) | −4,1 | `EARLY_NOT_BETTER` |
| H_S0 | −0,029 (−0,085 … +0,026; −0,078 … +0,025) | −0,213 (−0,301 … −0,139) | −0,11 (−0,20 … +0,06) | −5,0 | `EARLY_NOT_BETTER` |
| R_S0 | **+0,121** (+0,061 … +0,183; +0,063 … +0,198) | +0,052 (+0,005 … +0,094) | +0,05 (−0,01 … +0,18) | −3,4 | `EARLY_BETTER` |

R_S0 đạt cả bốn điều kiện của Q14_7a và điều kiện 3b (cận trên ΔFA +0,18 ≤ +0,4).

## Giá của lỗi và của nhiễu (Q14_10d, mô tả; KTC 95 % theo lần chạy, so cặp)

| Họ (M / S1 / S0) | Chỉ số | M | S1 | S0 | Δ(S1 − M), lỗi | Δ(S0 − S1), nhiễu, lệch, làm tròn |
| --- | --- | --- | --- | --- | --- | --- |
| WSR cố định | D | 0,499 | 0,650 | 0,636 | +0,152 (+0,128 … +0,177) | −0,014 (−0,022 … −0,007) |
| WSR cố định | FA | 0,45 | 0,63 | 0,55 | +0,18 (+0,10 … +0,20) | −0,09 (−0,12 … −0,05) |
| WSR cố định | E_12 | 0,160 | 0,223 | 0,203 | +0,063 (+0,048 … +0,080) | −0,020 (−0,038 … −0,007) |
| WSR* | D | 0,499 | 0,575 | 0,569 | +0,077 (+0,037 … +0,116) | −0,006 (−0,035 … +0,023) |
| WSR* | E_12 | 0,160 | 0,184 | 0,169 | +0,024 (+0,009 … +0,039) | −0,015 (−0,024 … −0,007) |
| HGB (H7 / H_S1 / H_S0) | D | 0,528 | 0,471 | 0,356 | −0,057 (−0,081 … −0,034) | −0,115 (−0,186 … −0,050) |
| HGB | E_12 | 0,181 | 0,145 | 0,140 | −0,036 (−0,058 … −0,013) | −0,005 (−0,039 … +0,028) |
| RF (R7 / R_S1 / R_S0) | D | 0,614 | 0,587 | 0,621 | −0,027 (−0,038 … −0,017) | +0,034 (+0,013 … +0,055) |
| RF | E_12 | 0,210 | 0,163 | 0,290 | −0,048 (−0,069 … −0,030) | +0,127 (+0,080 … +0,173) |
| RF | lead trung vị, h | 6,0 | 5,0 | 10,0 | −1,0 (−2,0 … +0,0) | +5,0 (+3,0 … +8,0) |

Đủ mọi chỉ số, KTC theo ô và Δ(S0 − M) ở `m14_10_price_of_faults.csv`. Với WSR cố định, bỏ lỗi làm tăng cả phát hiện lẫn báo sai và giờ bật (H 5,9 → 10,6 h / 30 ngày): lỗi đo (mất gói, số 0, kẹt) đang làm WSR im lặng bớt. Khi chọn lại trong cùng ngân sách (WSR*), phần lợi còn ΔD +0,077, ΔE_12 +0,024.

## Học sạch, chạy trên chuỗi đo (Q14_10e, mô tả; mức M)

| Mô hình | E_12 | D | FA / 30 ngày | H / 30 ngày | So với mô hình m14_7 cùng họ (ΔD; ΔFA) |
| --- | --- | --- | --- | --- | --- |
| H_S1 | 0,136 | 0,437 | 0,40 | 1,0 | H7: −0,091 (−0,124 … −0,059); −0,10 (−0,15 … −0,02) |
| R_S1 | 0,159 | 0,575 | 0,36 | 1,9 | R7: −0,039 (−0,051 … −0,029); −0,10 (−0,13 … −0,07) |
| H_S0 | 0,046 | 0,101 | 0,27 | 0,5 | H7: −0,427 (−0,480 … −0,371); −0,23 (−0,47 … −0,12) |
| R_S0 | 0,295 | 0,574 | **4,15** | **21,3** | R7: −0,040 (−0,074 … −0,008); **+3,70** (+0,47 … +5,46) |

R_S0 gặp số 0, 100 và chỗ trống của chuỗi đo thì báo sai gấp khoảng 9 lần R7. H_S0 gần như không báo (D 0,10).

## Tỷ lệ nhóm đặc trưng trong trung bình |φ| tại lúc bật (Q14_10f, mô tả)

| Mô hình | Lần bật | Mưa | Độ ẩm mức | Độ ẩm thay đổi | Độ hợp lệ |
| --- | --- | --- | --- | --- | --- |
| R7 (m14_9, mức M) | 1 000 | 72 % | 5 % | 22 % | 1 % |
| R_S1 (mức S1) | 923 | 67 % | 3 % | 30 % | 0 % |
| R_S0 (mức S0) | 189 | 37 % | 30 % | 33 % | 0 % |

TreeSHAP của m14_9 (import), một lần bật = (lần chạy, nút, t_on). R_S0 có ít lần bật vì S0 chỉ có một chuỗi mỗi lần chạy. Đây là giải thích của mô hình, không phải nguyên nhân vật lý; không vào verdict.

![E_L theo lead yêu cầu, ba mức](m14_10_fig_lead_by_level.png)

## Dự đoán ghi trước và kết quả

| Câu | Dự đoán (plan mục 3) | Kết quả |
| --- | --- | --- |
| Q14_10a | `S1_AI_EARLIER_NOT_CONFIRMED` (~60 %) | đúng: `S1_AI_EARLIER_NOT_CONFIRMED` |
| Q14_10b | `S0_AI_EARLIER_NOT_CONFIRMED` (~60 %) | **sai**: `S0_AI_EARLIER_CONFIRMED` (R_S0, ΔE_12 +0,121) |
| Q14_10c | `MOISTURE_ADDS` (~55 %), ΔD < +0,05 | **sai về nhãn**: `MOISTURE_ADDS_NOTHING`; ΔD +0,036 (cận dưới theo ô −0,009). ΔE_12 R_S0 − RR là +0,120 (+0,068 … +0,170), nhưng quy tắc chốt trước dùng ΔD |
| Q14_10d | WSR được lợi hơn RF; phần lớn giá ở S1 − M (~60 %) | đúng với WSR (ΔD S1 − M +0,152, S0 − S1 −0,014); **không đúng với RF và HGB**: RF mất ở S1 − M (ΔE_12 −0,048) và được ở S0 − S1 (+0,127) |
| Q14_10e | R_S0 trên M kém R7 về D hoặc FA (~75 %) | đúng: ΔD −0,040, ΔFA +3,70 / 30 ngày |

## Cách đọc (plan mục 7)

- Chương AI vẫn dùng m14_7 (chuỗi đo) làm kết quả chính; m14_10 đặt sau m14_7 như "cận trên khi cảm biến tốt hơn" và "giá của lỗi cảm biến". Nêu cả ba mức.
- S1: kể cả khi cảm biến không lỗi, AI không hơn luật WSR được chọn lại cùng quy tắc.
- S0: câu được phép viết: "trong mô phỏng, nếu cảm biến hoàn hảo thì AI (RF) có thể hơn WSR"; đây là lập luận cho đầu tư vào chất lượng cảm biến và QC, không phải kết quả hiệu năng của hệ thống. Phần lợi chỉ xuất hiện khi bỏ cả lệch hiệu chuẩn, nhiễu AR(1) và làm tròn (S0), không xuất hiện khi chỉ bỏ lỗi (S1). Mô hình học trên S0 không dùng được trên chuỗi đo (Q14_10e). Không đưa mô hình học trên S1, S0 vào dashboard hay `fuse()`.
- Q14_10c: theo quy tắc chốt trước (dựa trên D), độ ẩm hoàn hảo không làm RF phát hiện nhiều hơn mô hình chỉ dùng mưa; ghi như một giới hạn của cách đặt bài toán (FS < 1 do mưa điều khiển, kênh 20–60 cm nông). Phần khác về E_12 chỉ là mô tả.
- Giá của lỗi (Q14_10d) đi vào chương QC, kèm giới hạn dưới đây: với WSR, lỗi đo làm mất khoảng 0,08 D ở cùng ngân sách báo động; nhiễu, lệch, làm tròn gần như không làm WSR mất gì.
- **Không được viết:** "bỏ lỗi thì AI tốt hơn" như kết quả của hệ thống; "dữ liệu sạch" như dữ liệu đo thật; AI tốt hơn hoặc báo sớm hơn WSR (trừ câu có điều kiện ở trên).

## Giới hạn (plan mục 8)

- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định; mọi số là giới hạn trên trong mô phỏng.
- S0 không có cảm biến thật nào đạt được; S1 giả định QC loại hết lỗi mà không mất dữ liệu, cũng là giả định lạc quan.
- Thành phần lỗi lấy dải từ hai nút Pukrongta mùa khô; giá của lỗi phụ thuộc dải đó.
- CONFIRM là các mùa đã dùng ở m14_6, m14_7; chuỗi S0 trên CONFIRM đã thấy một phần (plan mục 0).
- Hai verdict Q14_10a, Q14_10b dùng KTC 97,5 % cho hai nhánh mỗi verdict, không hiệu chỉnh thêm giữa các mức.
- Các ô dùng chung chuỗi đo; các đợt trong một mùa không độc lập. Không QC, health, fusion hay độ nghiêng.
- Thêm (D10): S0 chỉ có một chuỗi mỗi lần chạy nên FA, H ở S0 là trung vị trên ít chuỗi hơn.
