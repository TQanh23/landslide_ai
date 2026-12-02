# m14_8 report: kết quả m14_7 theo khuôn bảng của GVHD, luật một biến, mức AI cao

m14_8 trình bày lại m14_7 theo khuôn của GVHD; không huấn luyện mới; verdict m14_7 giữ nguyên (Q14_7a `AI_EARLIER_CONFIRMED`, Q14_7b `NOT_REPLICATED`). Mọi bộ báo được chấm lại trên CONFIRM (192 lần chạy, 85 ô có đợt, 5 nút) bằng đúng code m14_7; đếm của WSR, H7, R7 trùng m14_7 từng giá trị (G1). Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật. Prototype thử nghiệm, không tuyên bố vận hành.

**Q14_8a (so với luật một biến tốt nhất B* = Mưa 6 h):** WSR `NOT_BETTER_THAN_RULES` (ΔD = -0,012, KTC 97,5 % theo lần chạy -0,085 … +0,071; ΔFA = -0,05); H7 sớm `NOT_BETTER_THAN_RULES` (ΔD = +0,017, KTC 97,5 % theo lần chạy -0,051 … +0,092; ΔFA = -0,01); R7 sớm `BEATS_RULES` (ΔD = +0,104, KTC 97,5 % theo lần chạy +0,041 … +0,172; ΔFA = -0,05). Dự đoán ghi trước: WSR và R7 sớm `BEATS_RULES`, H7 sớm không chắc.

**Cách đọc.** B* là luật có E_12 SELECT cao nhất (plan mục 2), không phải luật tốt nhất trên CONFIRM. Trên CONFIRM, Mưa 24 h (không được chọn) có D 0,603, E_12 0,239, FA 0,44, so với WSR D 0,499, FA 0,45; con số này chỉ mô tả, không đổi nhãn. Tỷ lệ mẫu dương rất nhỏ (0,032 % ở H = 12 h, 73595 / 229783850 mẫu theo ô) nên PR-AUC, Precision, F1 theo mẫu đều thấp với mọi bộ báo.

## Ngưỡng chọn trên SELECT (trước khi chấm CONFIRM, G3)

Luật: θ trong 60 phân vị TRAIN, quy tắc a của m14_7 (FA ≤ FA_WSR = 0,40, H ≤ H_WSR + 2 = 7,1 giờ / 30 ngày, tối đa E_12). Mức cao: lưới τ m14_7, FA ≤ FA_WSR / 2, cùng biên H, tối đa D, τ ≥ τ sớm. Luật tốt nhất B* = **Mưa 6 h**.

| Bộ báo | Ngưỡng chọn | E_12 | D | FA | H |
| --- | --- | --- | --- | --- | --- |
| Mưa 6 h | 36,89 mm | 0,234 | 0,428 | 0,39 | 1,7 |
| Mưa 24 h | 60,73 mm | 0,203 | 0,477 | 0,31 | 4,6 |
| Mưa 72 h | 102,14 mm | 0,062 | 0,277 | 0,14 | 5,4 |
| Độ ẩm 60 cm | 49,00 % | 0,090 | 0,135 | 0,35 | 2,2 |
| H7 cao (sớm: τ 0,0377) | τ = 0,0602 | 0,050 | 0,207 | 0,16 | 0,3 |
| R7 cao (sớm: τ 0,0276) | τ = 0,0377 | 0,121 | 0,422 | 0,19 | 0,6 |

## Bảng chính: CONFIRM, chuỗi đo (khuôn của GVHD)

| Chỉ tiêu | WSR | H7 sớm | H7 cao | R7 sớm | R7 cao | Mưa 6 h (B*) |
| --- | --- | --- | --- | --- | --- | --- |
| Ngưỡng | κ = 1, r = 80 | p ≥ 0,0377 | p ≥ 0,0602 | p ≥ 0,0276 | p ≥ 0,0377 | ≥ 36,9 mm |
| Event Recall (D) | 0,499 | 0,528 | 0,267 | 0,614 | 0,541 | 0,511 |
| E_12 (báo trước ≥ 12 h) | 0,160 | 0,181 | 0,066 | 0,210 | 0,131 | 0,179 |
| Lead trung vị (p10–p90), h | 6,5 (1,8–35,8) | 5,0 (1,0–35,0) | 4,0 (1,0–29,0) | 6,0 (2,0–33,0) | 4,0 (1,0–28,0) | 6,0 (1,0–37,0) |
| FA / 30 ngày | 0,45 | 0,50 | 0,20 | 0,45 | 0,27 | 0,50 |
| H / 30 ngày (giờ bật) | 5,9 | 1,6 | 0,5 | 2,4 | 1,1 | 2,5 |
| Nút-mùa ổn định bị báo nhầm | 92,2 % | 93,0 % | 63,9 % | 98,8 % | 90,7 % | 95,6 % |
| AUROC (H = 12 h) | — | 0,857 | 0,857 | 0,862 | 0,862 | 0,783 |
| PR-AUC (H = 12 h) | — | 0,006 | 0,006 | 0,009 | 0,009 | 0,004 |
| Precision (H = 12 h) | 0,006 | 0,016 | 0,018 | 0,016 | 0,022 | 0,010 |
| Recall (H = 12 h) | 0,162 | 0,093 | 0,034 | 0,171 | 0,103 | 0,112 |
| F1 (H = 12 h) | 0,011 | 0,028 | 0,024 | 0,029 | 0,036 | 0,019 |

Theo sự kiện là chính; theo mẫu (H = 12 h, mẫu = lần chạy × ô × nút × giờ, bỏ giờ trong đợt và 12 h cuối mùa) là phụ. Mẫu cùng đợt, cùng lần chạy phụ thuộc nhau nên chỉ số theo mẫu không có KTC và không thay kết luận theo sự kiện. WSR chỉ có trạng thái báo/không nên không có AUROC. AUROC của 4 biến luật (H = 12 h): Mưa 6 h 0,783, Mưa 24 h 0,832, Mưa 72 h 0,847, Độ ẩm 60 cm 0,602.

| Bộ báo − Mưa 6 h | ΔD (KTC theo lần chạy; theo ô) | ΔE_12 (KTC theo lần chạy) | ΔFA (KTC theo lần chạy) | ΔH |
| --- | --- | --- | --- | --- |
| WSR | -0,012 (-0,085 … +0,071; -0,042 … +0,021) | -0,019 (-0,057 … +0,018) | -0,05 (-0,10 … +0,04) | +3,3 |
| H7 sớm | +0,017 (-0,051 … +0,092; -0,021 … +0,066) | +0,002 (-0,040 … +0,046) | -0,01 (-0,08 … +0,12) | -1,0 |
| R7 sớm | +0,104 (+0,041 … +0,172; +0,057 … +0,160) | +0,031 (-0,013 … +0,077) | -0,05 (-0,08 … +0,04) | -0,1 |
| H7 cao | -0,243 (-0,313 … -0,158; -0,283 … -0,211) | -0,113 (-0,156 … -0,071) | -0,30 (-0,34 … -0,21) | -2,0 |
| R7 cao | +0,031 (-0,032 … +0,095; -0,011 … +0,090) | -0,048 (-0,083 … -0,018) | -0,24 (-0,27 … -0,16) | -1,4 |

## Bảng phụ

Theo mẫu, H = 6 và 24 h, chuỗi đo:

| Chỉ tiêu | WSR | H7 sớm | H7 cao | R7 sớm | R7 cao | Mưa 6 h (B*) |
| --- | --- | --- | --- | --- | --- | --- |
| AUROC (H = 6 h) | — | 0,886 | 0,886 | 0,890 | 0,890 | 0,798 |
| PR-AUC (H = 6 h) | — | 0,005 | 0,005 | 0,009 | 0,009 | 0,003 |
| Precision (H = 6 h) | 0,004 | 0,013 | 0,016 | 0,012 | 0,017 | 0,007 |
| Recall (H = 6 h) | 0,225 | 0,150 | 0,059 | 0,256 | 0,163 | 0,161 |
| F1 (H = 6 h) | 0,008 | 0,024 | 0,025 | 0,023 | 0,031 | 0,014 |
| AUROC (H = 24 h) | — | 0,816 | 0,816 | 0,822 | 0,822 | 0,766 |
| PR-AUC (H = 24 h) | — | 0,006 | 0,006 | 0,009 | 0,009 | 0,005 |
| Precision (H = 24 h) | 0,008 | 0,020 | 0,021 | 0,021 | 0,028 | 0,013 |
| Recall (H = 24 h) | 0,116 | 0,057 | 0,020 | 0,113 | 0,066 | 0,073 |
| F1 (H = 24 h) | 0,016 | 0,030 | 0,021 | 0,036 | 0,039 | 0,023 |

Chuỗi không nhiễu (mô tả):

| Chỉ tiêu | WSR | H7 sớm | H7 cao | R7 sớm | R7 cao | Mưa 6 h (B*) |
| --- | --- | --- | --- | --- | --- | --- |
| Ngưỡng | κ = 1, r = 80 | p ≥ 0,0377 | p ≥ 0,0602 | p ≥ 0,0276 | p ≥ 0,0377 | ≥ 36,9 mm |
| Event Recall (D) | 0,636 | 0,419 | 0,064 | 0,590 | 0,531 | 0,511 |
| E_12 (báo trước ≥ 12 h) | 0,203 | 0,094 | 0,010 | 0,181 | 0,125 | 0,179 |
| Lead trung vị (p10–p90), h | 6,8 (1,8–36,8) | 3,0 (1,0–27,0) | 3,0 (1,0–17,6) | 5,0 (1,0–31,0) | 3,0 (1,0–27,9) | 6,0 (1,0–37,0) |
| FA / 30 ngày | 0,55 | 0,26 | 0,04 | 0,39 | 0,25 | 0,50 |
| H / 30 ngày (giờ bật) | 9,7 | 0,5 | 0,0 | 2,1 | 1,0 | 2,5 |
| Nút-mùa ổn định bị báo nhầm | 95,1 % | 88,3 % | 28,9 % | 95,1 % | 88,4 % | 95,6 % |
| AUROC (H = 12 h) | — | 0,864 | 0,864 | 0,870 | 0,870 | 0,783 |
| PR-AUC (H = 12 h) | — | 0,006 | 0,006 | 0,009 | 0,009 | 0,004 |
| Precision (H = 12 h) | 0,006 | 0,023 | 0,023 | 0,016 | 0,022 | 0,010 |
| Recall (H = 12 h) | 0,241 | 0,052 | 0,007 | 0,146 | 0,095 | 0,112 |
| F1 (H = 12 h) | 0,012 | 0,032 | 0,011 | 0,028 | 0,035 | 0,019 |

Bốn luật một biến, CONFIRM, chuỗi đo:

| Chỉ tiêu | Mưa 6 h | Mưa 24 h | Mưa 72 h | Độ ẩm 60 cm |
| --- | --- | --- | --- | --- |
| Ngưỡng | ≥ 36,9 mm | ≥ 60,7 mm | ≥ 102,1 mm | ≥ 49,0 % |
| Event Recall (D) | 0,511 | 0,603 | 0,450 | 0,196 |
| E_12 (báo trước ≥ 12 h) | 0,179 | 0,239 | 0,114 | 0,121 |
| Lead trung vị (p10–p90), h | 6,0 (1,0–37,0) | 9,0 (2,0–34,0) | 2,0 (0,0–25,0) | 19,0 (2,0–56,0) |
| FA / 30 ngày | 0,50 | 0,44 | 0,27 | 1,43 |
| H / 30 ngày (giờ bật) | 2,5 | 9,0 | 12,1 | 100,3 |
| Nút-mùa ổn định bị báo nhầm | 95,6 % | 100,0 % | 90,4 % | 46,0 % |
| AUROC (H = 12 h) | 0,783 | 0,832 | 0,847 | 0,602 |
| PR-AUC (H = 12 h) | 0,004 | 0,005 | 0,002 | 0,001 |
| Precision (H = 12 h) | 0,010 | 0,008 | 0,003 | 0,001 |
| Recall (H = 12 h) | 0,112 | 0,305 | 0,162 | 0,227 |
| F1 (H = 12 h) | 0,019 | 0,015 | 0,006 | 0,001 |

## Câu được và không được viết

- Được viết: “Bộ báo R7 sớm vượt luật một biến chọn cùng tiêu chí (Event Recall cao hơn, báo sai không tăng quá 0,10 / 30 ngày) trên CONFIRM, chuỗi đo, in-silico.” WSR, H7 sớm không hơn luật một biến tốt nhất theo tiêu chí trên.
- Không được viết từ m14_8: "AI hơn WSR". So AI với WSR vẫn theo m14_7. Không được dùng AUROC, F1 theo mẫu thay cho kết luận theo sự kiện.

## Giới hạn

Mọi kết quả là in-silico; sự thật là FS < 1 của HYDRUS, không phải sạt lở thật. CONFIRM là các mùa đã dùng ở m14_6, m14_7. Mức cao được chọn từ lưới SELECT đã thấy (tiêu chí chốt trước khi xem CONFIRM ở τ đó). Luật một biến chỉ là mốc dưới; WSR vẫn là luật chính, AI chỉ chạy song song. Prototype thử nghiệm, không tuyên bố vận hành.

Gate: G1_SELECT_WSR PASS, G2_MODELS PASS, G4_CAUSAL PASS, G3_SELECTED_BEFORE_CONFIRM PASS, G1_REPRODUCE PASS, G5_PYTEST PASS. Deviation: `artifacts/decisions/m14_8_deviations.md`.
