# pwp4_L: AI học trên mô phỏng hộp đất, chuyển giao mù granite ↔ sandstone

**Kết luận: `L_FAIL`.** Huấn luyện trước trên mô phỏng hộp đất không giúp dự đoán ΔPWP của máng thật tốt hơn mô hình vật lý 3 tham số (M6) hay các đối thủ đơn giản.

Ở chiều A, L-F 0,721 kPa so với đối thủ tốt nhất M6@1min 0,541 và NoSim-L 0,536. Ở chiều B, L-F 4,150 kPa so với B0 0,354 và NoSim-L 0,546. L-F thua cả đối thủ lẫn NoSim-L ở cả hai chiều. Hai thí nghiệm, không có CI: mọi kết luận chỉ là mô tả.

Phương trình, hằng số và kịch bản gốc của hộp đất là của Hoàng Khắc Anh Nhật.

Plan: `experiments/pwp/pwp4_L/pwp4_L_plan.md`; deviation D1–D8: `artifacts/decisions/pwp4_L_deviations.md`. Code commit trước khi chạy: `1b97655`; chạy một lần. Mô phỏng hộp đất là `SIMULATED_SENSOR`; dữ liệu Quảng Đông (Zenodo 10.5281/zenodo.19470865, Li và cộng sự, CC BY 4.0) là `THIRD_PARTY_SENSOR`. Đây là nguyên mẫu nghiên cứu: không có tuyên bố dự báo phá hủy hay dùng ngoài thực địa. 200 kịch bản ngoài 6 kịch bản gốc của tác giả.

## Đọc trước và dự đoán trước (chép nguyên plan mục 1)

**Đọc trước kết quả có thể ra:**
- Ở M3, PWP là hàm của θ trễ (τ = 8 phút, trần 8 kPa). Mạng học trên đó chủ yếu học lại công thức này. M6 đã là một phiên bản vật lý của cùng ý tưởng: τ ≈ 11 phút chuyển giao được, còn việc PWP dương có hình thành hay không thì không chuyển giao được.
- Biên độ không khớp. Hộp đất cho u từ 0 đến 8 kPa, còn ΔPWP đo được ở Quảng Đông chỉ khoảng −1 đến +1,1 kPa. Vì vậy L-Z (zero-shot) gần như chắc chắn dự đoán quá cao, giống LR của anh Nhật (cao gấp 3–20 lần trên granite).
- Ở chiều B, B0 (giữ nguyên) là 0,353 kPa, rất khó thắng.

**Dự đoán trước:** khả năng cao nhất là `L_FAIL` hoặc `L_PARTIAL`.

Kết quả nằm trong hai khả năng đã nêu.

## RMSE gộp của ΔPWP (kPa), `THIRD_PARTY_SENSOR`

| chiều | L-Z | L-F | NoSim-L | B0 | B1 | M6@1min | B2 | provenance |
|---|---|---|---|---|---|---|---|---|
| A: fit T1 granite → T2 sandstone | 1,144 | 0,721 | 0,536 | 0,632 | 0,543 | 0,541 | 0,598 | THIRD_PARTY_SENSOR |
| B: fit T2 sandstone → T1 granite | 4,398 | 4,150 | 0,546 | 0,354 | 0,565 | 0,636 | 0,918 | THIRD_PARTY_SENSOR |

B2 chỉ báo cáo và không dùng thời gian (D6). Ở chiều A, NoSim-L (0,536) thấp hơn M6@1min (0,541) 0,004 kPa; NoSim-L không phải ứng viên, và ở chiều B nó thua B0. Fine-tune của L-F rất ngắn khi sườn huấn luyện nhỏ: 1 405 mẫu (chiều A, 120 bước) và 358 mẫu (chiều B, 40 bước), theo đúng số epoch của plan.

M6@1min: (a, n, τ) = (0,022; 16,1; 9,6 phút) ở chiều A và (0,078; 12,1; 10,5 phút) ở chiều B.

**Đối chiếu M6 ở 10 s** (không phải phép tái lập): M6@1min 0,541 so với 0,536 ở A (+0,005), 0,636 so với 0,621 ở B (+0,015).

## Theo từng cảm biến (RMSE kPa), `THIRD_PARTY_SENSOR`

| chiều | cảm biến | n (phút) | L-Z | L-F | NoSim-L | B0 | B1 | M6@1min | B2 | biên độ đo | biên độ L-Z | tỉ số | provenance |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 1# | 62 | 0,423 | 0,417 | 0,098 | 0,099 | 0,191 | 0,041 | 0,160 | 0,21 | 1,62 | 7,6 | THIRD_PARTY_SENSOR |
| A | 2# | 51 | 0,341 | 0,623 | 0,997 | 1,132 | 0,995 | 1,006 | 1,084 | 1,93 | 2,75 | 1,4 | THIRD_PARTY_SENSOR |
| A | 3# | 90 | 0,260 | 0,716 | 0,683 | 0,767 | 0,689 | 0,694 | 0,681 | 2,06 | 2,26 | 1,1 | THIRD_PARTY_SENSOR |
| A | 4# | 88 | 1,691 | 0,861 | 0,190 | 0,322 | 0,212 | 0,205 | 0,360 | 0,56 | 4,35 | 7,8 | THIRD_PARTY_SENSOR |
| A | 5# | 67 | 1,701 | 0,810 | 0,313 | 0,471 | 0,303 | 0,295 | 0,447 | 0,81 | 3,96 | 4,9 | THIRD_PARTY_SENSOR |
| B | 1# | 281 | 4,791 | 4,735 | 0,524 | 0,316 | 0,618 | 0,461 | 1,511 | 0,50 | 5,80 | 11,7 | THIRD_PARTY_SENSOR |
| B | 2# | 281 | 3,746 | 3,362 | 0,264 | 0,554 | 0,262 | 0,358 | 0,417 | 0,97 | 4,91 | 5,1 | THIRD_PARTY_SENSOR |
| B | 3# | 281 | 4,679 | 4,590 | 0,374 | 0,419 | 0,434 | 0,347 | 1,164 | 0,54 | 5,82 | 10,9 | THIRD_PARTY_SENSOR |
| B | 4# | 281 | 3,815 | 3,318 | 0,639 | 0,159 | 0,607 | 0,889 | 0,186 | 0,35 | 4,24 | 12,2 | THIRD_PARTY_SENSOR |
| B | 5# | 281 | 4,825 | 4,509 | 0,773 | 0,132 | 0,768 | 0,879 | 0,605 | 0,35 | 5,39 | 15,5 | THIRD_PARTY_SENSOR |

L-Z có RMSE thấp nhất ở 2 cảm biến (A 2#, A 3#), là hai cảm biến có biên độ đo lớn nhất (1,9–2,1 kPa); ở các cảm biến còn lại nó dự đoán quá cao.

## R1 và khoảng cách sim-to-real

R1 (`SIMULATED_SENSOR`, kiểm code; PWP của M3 là hàm của θ, nên dự đoán PWP từ θ trên hộp đất không phải là kiểm chứng (m13_3, F5).)

| tập | L-Z | B0 | Δu lớn nhất | provenance |
|---|---|---|---|---|
| 40 kịch bản giữ lại | 0,139 | 4,000 | 5,73 | SIMULATED_SENSOR |
| 6 kịch bản gốc | 0,153 | 1,312 | 3,21 | SIMULATED_SENSOR |

| đích | RMSE L-Z | trừ R1 (40 giữ lại) | trừ R1 (6 gốc) | tỉ số biên độ dự đoán / đo (trung bình biên độ) | trung vị theo cảm biến | provenance |
|---|---|---|---|---|---|---|
| T2 sandstone | 1,144 | +1,005 | +0,991 | 2,68 | 4,86 | THIRD_PARTY_SENSOR |
| T1 granite | 4,398 | +4,259 | +4,245 | 9,71 | 11,69 | THIRD_PARTY_SENSOR |

Tập giữ lại cũng là tập dừng sớm (D5), nên R1 có thể hơi lạc quan.

## Hiệu chỉnh k phút (chỉ báo cáo)

RMSE (kPa) trên phần còn lại của cửa sổ, sau / trước khi cộng offset của k phút đầu.

| đích | mô hình | k = 5 | k = 10 | k = 20 | offset, nhỏ nhất đến lớn nhất | provenance |
|---|---|---|---|---|---|---|
| T2 | L-Z | 1,201 / 1,186 | 1,254 / 1,233 | 1,343 / 1,347 | −0,06 đến +0,05 | THIRD_PARTY_SENSOR |
| T2 | B1 | 0,463 / 0,561 | 0,482 / 0,580 | 0,536 / 0,629 | +0,15 đến +0,21 | THIRD_PARTY_SENSOR |
| T1 | L-Z | 4,462 / 4,438 | 4,491 / 4,479 | 4,473 / 4,563 | −0,38 đến +0,04 | THIRD_PARTY_SENSOR |
| T1 | B1 | 0,579 / 0,570 | 0,531 / 0,575 | 0,417 / 0,580 | −0,42 đến +0,04 | THIRD_PARTY_SENSOR |

Offset của L-Z gần 0, như plan kỳ vọng: k phút đầu là lúc đất chưa ướt. Ngoại lệ là T1 với k = 20, cảm biến 5# (−0,38 kPa). Hiệu chỉnh này không sửa được biên độ của L-Z: trước và sau hiệu chỉnh, L-Z đều kém B1 ở mọi k.

## Giới hạn (chép nguyên plan mục 8)

- Hai thí nghiệm máng trong phòng thí nghiệm; không phải kiểm chứng ngoài thực địa.
- T1 và T2 đã được nhìn ở M6 và M5-E. Không còn phép kiểm định mù nào.
- Hộp đất và máng khác nhau về cường độ mưa, thời gian mưa và biên độ PWP (m13_3: hộp đất là một miền riêng).
- PWP của mô phỏng là hàm của θ trễ. Nếu L-F thắng, phần thắng có thể chỉ là tham số trễ học từ mô phỏng, tức điều M6 đã có.
