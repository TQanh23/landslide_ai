# pwp4_0: AI học trên mô phỏng HYDRUS kèm hiệu chuẩn định kỳ (AI-R), so với B1-R

**Kết luận: `SIM_AI_NOT_BETTER`.** AI học từ mô phỏng HYDRUS không tốt hơn hiệu chuẩn định kỳ trên hồi quy VWC (B1-R(7, 3, 60)). Đóng góp vẫn là quy trình đo, không phải AI.

pwp4_0 chạy A-R dù A-R không qua G-sim (d) ở pwp3_1b; mọi kết quả là thăm dò.

Trên Mukilteo, Δ5 gộp = −0,06 kPa (cần ≤ −2) và Δ5,i < 0 ở 4/5 chuỗi (cần ≥ 4). Điều kiện thứ hai đạt, điều kiện thứ nhất thì không. λ đã chọn là 0,25. Plan: `experiments/pwp/pwp4_0/pwp4_0_plan.md`; deviation: `artifacts/decisions/pwp4_0_deviations.md`; đóng băng trước bước E: commit `42c03c1`. Đây là nguyên mẫu nghiên cứu, không có tuyên bố dự báo, cảnh báo hay triển khai. Mô phỏng là `SIMULATED_SENSOR`; D2, Mukilteo và BALT1 là `THIRD_PARTY_SENSOR`.

## Ngoại lệ và dự đoán trước (chép nguyên plan mục 1)

**Đây là ngoại lệ có đăng ký trước đối với cổng dừng đó.** A1.0 ghi: "Đây là lần sửa thiết kế duy nhất của nhánh AI". pwp4_0 không sửa pwp3_0 hay A1, và không đổi kết luận `SIM2REAL_STOPPED_SIM` của pwp3_1b. pwp4_0 là một bước mới, chạy vì Quynh muốn có số đo của nhánh AI trên dữ liệu thật (30/11/2026). Báo cáo phải ghi câu: "pwp4_0 chạy A-R dù A-R không qua G-sim (d) ở pwp3_1b; mọi kết quả là thăm dò."

**Bằng chứng có sẵn, đều nghiêng về không đạt:**
- G-sim (d): hoán vị VWC theo thời gian chỉ làm RMSE của A-R tăng 23 % (cần ≥ 50 %). Nghĩa là A-R ít dựa vào VWC.
- Trên mô phỏng, A-R thắng B1 ở đất mịn nhưng thua ở đất thô. Ví dụ ở cát: A-R 3,87 kPa, B1 2,00 kPa.
- Trên D2 (k = 7), A-K, tức GRU học chỉ trên mô phỏng, có RMSE 52,01 kPa, còn B1 là 34,47 kPa. A-RK, fine-tune trên D2, là 43,91 kPa.

**Dự đoán trước:** khả năng cao nhất là `SIM_AI_NO_GAIN_DEV` hoặc `SIM_AI_NOT_BETTER`. Kết quả nào cũng được viết như nhau.

Kết quả nằm trong hai khả năng đã nêu.

## Tái lập

| phép kiểm | tham chiếu | chạy lại | sai khác tương đối |
|---|---|---|---|
| G-sim (c) A-R lambda=1 noise off | 5,6276 | 5,6276 | 0.0e+00 |
| G-sim (c) B1 sim | 6,8414 | 6,8414 | 0.0e+00 |
| B1 W-fix(14) on D2 | 32,4700 | 32,4700 | 2.2e-16 |
| Mukilteo B1-R R(7,3,60) | 12,9872 | 12,9872 | 0.0e+00 |
| Mukilteo B1 W-fix(14) | 26,2508 | 26,2508 | 0.0e+00 |
| BALT1 B1-R R(7,3,60) | 20,1630 | 20,1630 | 0.0e+00 |
| BALT1 B1 W-fix(14) | 35,7897 | 35,7897 | 0.0e+00 |

Ngưỡng là 1e-6. Cả 10 giá trị B1 và B1-R của Bảng 1–2 pwp3_1b (gồm oracle) cũng ra lại trên cùng 2 789 093 ô. 259 ô gắn cờ `psi_sign_flag` (259 trên 98,9 triệu ô, 26 cột có trễ) không bị bỏ khỏi trọng số đã học và không có huấn luyện lại vì chúng.

## Bước D: D2 (52 chuỗi, 17 trạm, dữ liệu đã xem)

**Chọn λ** (RMSE ở k = 7, kPa):

| λ | 0 (= B1) | 0,25 | 0,5 | 1 |
|---|---|---|---|---|
| A-R | 34,47 | 33,64 | 33,17 | 33,42 |
| NoSim-R | 34,47 | 33,68 | 33,35 | 34,50 |

λ thấp nhất là 0,5. λ = 0,25 kém hơn 0,476 kPa, dưới 0,5, nên luật chọn **0,25**; khoảng cách này sát ngưỡng. NoSim-R cũng ra λ = 0,25.

**G-dev: đạt.** A-R 33,64 < B1 34,47 kPa ở k = 7, hiệu −0,83 kPa, CI 95 % [−1,61; −0,36]; λ ≠ 0.

**Bảng D. RMSE (kPa) và CI 95 %**

| mô hình | k = 2 | 3 | 5 | 7 | 14 |
|---|---|---|---|---|---|
| B1 | 36,84 [25,15; 45,56] | 35,76 [24,96; 43,58] | 35,05 [24,92; 42,44] | 34,47 [25,05; 41,24] | 32,47 [24,71; 38,34] |
| A-R (λ = 0,25) | 36,23 [24,34; 45,23] | 35,09 [23,99; 43,10] | 34,29 [23,77; 41,89] | 33,64 [23,86; 40,61] | 31,31 [23,68; 37,59] |
| NoSim-R (λ = 0,25) | 36,21 [24,46; 44,96] | 35,04 [24,13; 42,99] | 34,25 [24,06; 41,70] | 33,68 [24,21; 40,41] | 31,71 [23,78; 37,97] |

| giao thức | B1-R | AI-R | NoSim-R định kỳ |
|---|---|---|---|
| R(7, 3, 60) | 26,36 [22,57; 29,68] | 26,06 [21,99; 29,53] | 26,30 [22,07; 29,93] |
| R(7, 3, 30) | 24,45 [20,94; 27,29] | 24,07 [20,44; 27,00] | 24,21 [20,42; 27,12] |
| R(7, 3, 90) | 27,47 [23,92; 30,45] | 27,05 [23,24; 30,17] | 27,45 [23,45; 30,66] |
| R(14, 3, 60) | 26,36 [22,56; 29,68] | 25,89 [21,99; 29,21] | 26,37 [22,09; 29,96] |

**Δ5,D2** = AI-R(7, 3, 60) − B1-R(7, 3, 60) = **−0,30 kPa**, CI 95 % [−0,68; +0,12]. Số này lạc quan vì λ được chọn trên chính D2, và chỉ để mô tả.

Không có hiệu chuẩn định kỳ, NoSim-R (không có mô phỏng) cho RMSE gần bằng A-R: 33,68 so với 33,64 kPa ở k = 7. Với R(7, 3, 60), NoSim-R là 26,30 kPa và AI-R là 26,06 kPa. Vì vậy phần lợi nhỏ trên D2 không tách được rõ là do mô phỏng.

## Bước E: Mukilteo và BALT1 (một lần, sau khi đóng băng)

Dữ liệu đã thấy, mô hình chưa thấy; không phải kiểm định xác nhận. Không có CI.

**Mukilteo (5 chuỗi, 2 đơn vị, RMSE kPa).** Cụm lấy từ tên chuỗi.

| chuỗi | số ô | B1 W-fix(14) | A-R W-fix(14) | B1-R(7, 3, 60) | AI-R(7, 3, 60) | Δ5,i |
|---|---|---|---|---|---|---|
| LS3: vwc_LS3b_115cm / swp_LS3a_134cm_kPa | 12725 | 7,86 | 8,25 | 7,37 | 6,81 | −0,566 |
| LS4: vwc_LS4b_115cm / swp_LS4a_139cm_kPa | 22352 | 29,57 | 28,57 | 5,73 | 5,55 | −0,173 |
| VH2: vwc_VH2_110cm / swp_VH2_122cm_kPa | 25897 | 42,30 | 42,32 | 16,38 | 16,33 | −0,054 |
| VH3: vwc_VH3_100cm / swp_VH3_122cm_kPa | 25781 | 10,67 | 10,93 | 12,17 | 12,01 | −0,158 |
| VH4: vwc_VH4_130cm / swp_VH4_122cm_kPa | 25633 | 17,49 | 16,66 | 16,24 | 16,39 | +0,147 |
| **gộp** | 112388 | 26,25 | 25,95 | 12,99 | 12,93 | **−0,057** |

Mọi |Δ5,i| ≤ 0,57 kPa, dưới biên 2 kPa.

**BALT1 (12 chuỗi, 1 đơn vị, chỉ báo cáo; không có mưa, ngoài miền huấn luyện).**

| chuỗi | số ô | B1 W-fix(14) | A-R W-fix(14) | B1-R(7, 3, 60) | AI-R(7, 3, 60) | Δ5,i |
|---|---|---|---|---|---|---|
| array1 S1 M1 | 59131 | 20,42 | 19,58 | 18,05 | 18,20 | +0,143 |
| array1 S2 M2 | 134823 | 44,38 | 41,61 | 17,24 | 16,73 | −0,509 |
| array1 S3 M3 | 134670 | 40,88 | 37,50 | 17,86 | 17,17 | −0,686 |
| array1 S4 M4 | 134363 | 34,25 | 31,00 | 14,58 | 13,80 | −0,782 |
| array2 S5 M5 | 35572 | 46,33 | 45,50 | 39,18 | 39,45 | +0,270 |
| array2 S6 M6 | 45003 | 28,36 | 26,65 | 26,07 | 25,69 | −0,381 |
| array2 S7 M7 | 134393 | 40,55 | 37,27 | 20,31 | 20,15 | −0,161 |
| array2 S8 M8 | 134823 | 33,14 | 30,03 | 12,66 | 12,10 | −0,566 |
| array3 S9 M9 | 31935 | 27,27 | 25,95 | 34,87 | 34,43 | −0,439 |
| array3 S10 M10 | 19759 | 27,17 | 25,92 | 31,17 | 30,83 | −0,346 |
| array3 S11 M11 | 97642 | 26,73 | 24,97 | 21,20 | 21,16 | −0,032 |
| array3 S12 M12 | 39034 | 22,46 | 20,98 | 17,53 | 17,09 | −0,440 |
| **gộp** | 1001148 | 35,79 | 33,17 | 20,16 | 19,83 | **−0,331** |

## Khoảng cách sim-to-real (plan mục 5)

RMSE (kPa). R1 là cận trên trong mô phỏng, chỉ là kiểm code.

| mức | A-R W-fix(14) | AI-R(7, 3, 60) | B1 W-fix(14) | B1-R(7, 3, 60) |
|---|---|---|---|---|
| R1 HOLDOUT, bật nhiễu | 5,25 | — | 5,90 | — |
| R1 HOLDOUT, tắt nhiễu | 6,14 | — | 6,84 | — |
| R2 D2 (dữ liệu phát triển) | 31,31 | 26,06 | 32,47 | 26,36 |
| R3 Mukilteo | 25,95 | 12,93 | 26,25 | 12,99 |
| R3 BALT1 (chỉ báo cáo) | 33,17 | 19,83 | 35,79 | 20,16 |

Hiệu so với R1 (kPa). Cột AI-R và B1-R trừ R1 của W-fix(14), vì không có R(k, r, T) trên mô phỏng (D4).

| hiệu | A-R W-fix(14) | AI-R(7, 3, 60) | B1 W-fix(14) | B1-R(7, 3, 60) |
|---|---|---|---|---|
| R2 − R1, bật nhiễu | +26,06 | +20,80 | +26,57 | +20,45 |
| R2 − R1, tắt nhiễu | +25,18 | +19,92 | +25,63 | +19,51 |
| R3 Mukilteo − R1, bật nhiễu | +20,70 | +7,68 | +20,35 | +7,08 |
| R3 Mukilteo − R1, tắt nhiễu | +19,82 | +6,79 | +19,41 | +6,15 |
| R3 BALT1 − R1, bật nhiễu | +27,92 | +14,58 | +29,88 | +14,26 |
| R3 BALT1 − R1, tắt nhiễu | +27,03 | +13,70 | +28,95 | +13,32 |

Khoảng cách từ mô phỏng sang thật của A-R gần bằng của B1 (R2 − R1 bật nhiễu: +26,06 so với +26,57 kPa). Nó không cho thấy riêng phần học từ mô phỏng chuyển giao được hay không.

## Chỉ báo cáo (plan mục 6)

**G-sim (d) chạy lại với λ = 0,25:** hoán vị VWC làm RMSE của A-R tăng 26,9 % (6,14 → 7,79 kPa); ở λ = 1 (pwp3_1b) là 23,3 %, và cần ≥ 50 %. B1, có VWC hoán vị giống vậy, tăng 23,2 %. Hai mức tăng gần nhau, vì ở λ = 0,25 dự đoán của A-R chủ yếu là số hạng B1.

**RMSE theo cấp hạt trên HOLDOUT** (kPa, λ = 0,25, k = 14):

| cấp hạt | A-R bật nhiễu | B1 bật nhiễu | A-R tắt nhiễu | B1 tắt nhiễu |
|---|---|---|---|---|
| clay | 14,24 | 15,97 | 16,85 | 18,63 |
| clay_loam | 12,50 | 14,52 | 18,25 | 20,99 |
| loam | 3,84 | 4,42 | 3,75 | 4,10 |
| loamy_sand | 1,78 | 2,19 | 1,22 | 0,96 |
| sand | 2,63 | 2,86 | 2,13 | 2,00 |
| sandy_clay | 3,65 | 4,44 | 4,71 | 5,31 |
| sandy_clay_loam | 3,58 | 3,89 | 3,44 | 3,54 |
| sandy_loam | 2,71 | 3,09 | 2,07 | 2,00 |
| silt | 5,16 | 6,07 | 5,30 | 6,20 |
| silt_loam | 7,02 | 7,78 | 6,95 | 7,73 |
| silty_clay_loam | 12,00 | 12,32 | 12,01 | 12,37 |

**D2 theo loại cảm biến và độ sâu** (RMSE kPa). D2 chỉ có Teros 21.

| nhóm | số chuỗi | B1 W-fix(14) | A-R W-fix(14) | B1-R(7, 3, 60) | AI-R(7, 3, 60) |
|---|---|---|---|---|---|
| Teros 21, tất cả | 52 | 32,47 | 31,31 | 26,36 | 26,06 |
| 20,0 cm | 2 | 50,22 | 50,40 | 27,16 | 28,69 |
| 21,0 cm | 1 | 41,17 | 35,42 | 28,81 | 27,37 |
| 22,0 cm | 1 | 24,75 | 26,27 | 24,08 | 24,27 |
| 22,5 cm | 1 | 32,40 | 29,55 | 33,29 | 32,84 |
| 25,0 cm | 7 | 45,36 | 44,51 | 26,44 | 25,37 |
| 27,5 cm | 1 | 17,67 | 16,66 | 20,24 | 19,18 |
| 33,0 cm | 1 | 25,42 | 23,13 | 24,32 | 22,87 |
| 40,0 cm | 2 | 38,08 | 37,68 | 31,54 | 31,02 |
| 42,0 cm | 3 | 40,54 | 33,27 | 21,56 | 22,82 |
| 44,0 cm | 1 | 19,06 | 18,17 | 32,19 | 30,33 |
| 45,0 cm | 1 | 25,69 | 26,55 | 29,15 | 29,62 |
| 50,0 cm | 7 | 28,05 | 27,35 | 25,31 | 25,02 |
| 53,0 cm | 1 | 28,44 | 24,88 | 25,79 | 27,57 |
| 55,0 cm | 1 | 10,84 | 9,70 | 13,68 | 12,79 |
| 57,0 cm | 2 | 35,33 | 33,19 | 21,29 | 21,40 |
| 60,0 cm | 2 | 26,20 | 24,79 | 26,15 | 25,18 |
| 63,0 cm | 1 | 29,49 | 31,38 | 39,90 | 42,67 |
| 66,0 cm | 2 | 22,44 | 22,29 | 23,44 | 22,29 |
| 67,5 cm | 1 | 22,29 | 21,49 | 25,04 | 24,00 |
| 72,0 cm | 3 | 22,56 | 21,80 | 21,65 | 20,98 |
| 75,0 cm | 7 | 26,66 | 25,92 | 22,30 | 21,31 |
| 77,5 cm | 1 | 7,45 | 6,49 | 12,53 | 11,22 |
| 82,0 cm | 1 | 47,24 | 49,59 | 50,56 | 50,74 |
| 99,0 cm | 1 | 24,86 | 24,97 | 25,34 | 25,28 |
| 100,0 cm | 1 | 6,94 | 6,59 | 7,31 | 7,56 |

## Giới hạn (chép nguyên plan mục 8)

- Mọi bộ số đo thật ở đây đều đã được nhìn trong một bước trước. Không còn phép kiểm định xác nhận nào cho nhánh AI.
- A-R không qua G-sim (d) và ít dựa vào VWC. Nếu AI-R có lợi, phần lợi có thể đến từ mưa và độ sâu, không đến từ VWC.
- Mukilteo có 2 đơn vị, BALT1 có 1 đơn vị và không có mưa. Không có CI cho bước E.
- Bộ mô phỏng thiếu đất sét nặng. Chỉ 25 % số cột có trễ thủy lực, và 26 cột có trễ có ô ψ ≥ 0 chưa giải thích được (m13_3 G4).
