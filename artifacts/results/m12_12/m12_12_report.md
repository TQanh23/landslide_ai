# m12_12 report: độ ẩm bão hòa ở 40–60 cm, độ phủ cảnh báo và các đối chứng đơn giản, trên nút mới

Plan: `artifacts/decisions/m12_12_plan.md` (`e495d4e`). Deviations D1–D20 (`73243c4`) được commit trước lần chạy chính thức.

Lần chạy chính thức là lần đầu và duy nhất: 2026-10-21, máy local, 107 s; G1–G6 đều PASS. Code: `experiments/iot/m12/run_m12_12_saturation_coverage.py`; code import m12_7–m12_11 mà không sửa.

Provenance:
- Mưa đầu vào là `HISTORICAL_REMOTE_SENSING` (GPM IMERG V07).
- Nút ảo, lớp bão hòa, sự kiện và lần báo là `SIMULATED_SENSOR`.

Prototype thử nghiệm, chưa kiểm chứng ngoài thực địa, không phải hệ thống cảnh báo vận hành.

Nút mới: seed 8324–8547. VAL có 24 nút (48 sự kiện); TEST-in 24 nút (50 sự kiện, 13 phá hủy); TEST-out 24 nút (49 sự kiện, 15 phá hủy). Ngưỡng ρ chọn trên VAL riêng cho từng biến thể và cách xử lý. Ví dụ ρ(W1) = 15 ở S0 và S1, và ρ(W1, HS) = 16 ở S1.

## Kết luận

**Q12a: `SENSITIVE`** (cả W1 và W2[G, HGB]).

Khi cảm biến 40–60 cm đọc 100 lúc đất gần bão hòa (S1), W1 phát hiện ít hơn:
- TEST-in: 17/50 → 14/50;
- TEST-out: 22/49 → 16/49 (giảm 0,12 ≥ 0,10).

W2[G, HGB] ở TEST-out giảm từ 30/49 xuống 20/49. Verdict Q2′ của W2[G, HGB] so với W1 không đổi (`NOT_EARLIER` ở S0, S1 và S1w).

Cơ chế (hình `fig_example_saturation`): bước nhảy lên 100 thường ≥ J = 10. `compensate` trừ bước đó, nên x̃₆₀ đứng yên ở mức trước bão hòa trong suốt đợt nguy hiểm.
- Ở S1, phép bù trừ nhầm 91 bước ở TEST-in và 94 bước ở TEST-out (S0: 9 và 3).
- 83 và 91 bước trong số đó có một đầu bằng 100.

Theo bảng chốt trước: kết luận về cảnh báo độ ẩm phụ thuộc vào việc bão hòa có được mô hình hóa hay không. Bài báo báo cả hai.

**Q12a′ (dưới S1):**
- **HS là `IMPROVES`** cho cả W1 và W2[G, HGB].
- **HM là `NO_IMPROVEMENT`**: khi ô 100 bị bỏ, bộ báo giữ trạng thái trước đó, thường là tắt.

| W1 dưới S1 | Phát hiện in / out | Lead trung vị | Báo giả/30 ngày | Thời gian báo giả |
|---|---|---|---|---|
| HA (100 hợp lệ) | 0,28 / 0,33 | 5,6 / 1,1 h | 0,26 / 0,44 | 2,2% / 0,7% |
| HM (bỏ ô 100) | 0,28 / 0,33 | 5,6 / 1,1 h | 0,26 / 0,44 | 2,5% / 0,8% |
| HS (100 ≥ 30 phút là cờ) | **0,64 / 0,80** | 0,5 / 0,2 h | 0,16 / 0,34 | 1,8% / 0,5% |

Hai lưu ý về HS:
- **Lead ngắn.** HS bật chủ yếu ngay lúc cảm biến bắt đầu đọc 100, nên lead trung vị chỉ còn 0,2–0,5 h.
- **Mức cải thiện là một phần của giả định.** Với ε ~ U(0, 5), số đọc 100 được đặt trùng lúc vào trạng thái nguy hiểm. Ở S1w (bão hòa bắt đầu sớm hơn, mô tả), HS không đạt ở TEST-out: thời gian báo giả tăng 2,5 điểm %.

Hướng dẫn rút ra: coi chuỗi 100 kéo dài ở 40–60 cm là cờ cần chú ý, không phải số đọc thường và không phải ô bỏ đi. Hướng dẫn này cần kiểm chứng trên cảm biến thật.

**Q12b: `SUPPORTED`.** Bài báo được viết "nền 7 ngày phủ kém các trạng thái nguy hiểm kéo dài".

| W1, S0 | Độ phủ trung vị: mọi sự kiện | < 24 h | 24–72 h | > 72 h | Nền tăng trong sự kiện > 72 h |
|---|---|---|---|---|---|
| TEST-in | 0,00 (TB 0,21) | 1,00 (n = 5) | 0,00 (11) | 0,00 (34) | 9 điểm |
| TEST-out | 0,02 (TB 0,37) | 0,30 (16) | 0,72 (18) | 0,00 (15) | 10 điểm |

- Sự kiện hoặc được phủ tốt hoặc bị bỏ hẳn: trên các sự kiện được phát hiện, độ phủ trung vị là 0,66 và 0,89.
- Ở TEST-out, nhóm 24–72 h phủ tốt hơn nhóm < 24 h. Quy tắc chỉ so nhóm > 72 h với nhóm < 24 h.
- **W1L (giữ nền khi đang báo)** không sửa được điều này ở dạng đã chốt. ρ chọn trên VAL là 26, và W1L chỉ phát hiện 4/50 và 4/49 sự kiện, với độ phủ trung vị 0. W1L vẫn chỉ là hướng cần kiểm lại.

**Q12c: `NOT_EVALUABLE`.** Phép so W2s − W1 ở TEST-in chỉ có 4 cặp (< 5), nên theo quy tắc không kết luận.
- **W2s (mô tả):** phát hiện 5/50 (TEST-in) và 23/49 (TEST-out). Ở TEST-out, W2s sớm hơn W1 với trung vị 1,25 h (18 cặp), không tăng báo giả.
- **R1 so với W1: `NOT_EARLIER`.** R1 muộn hơn W1 ở mọi cặp (trung vị −4,8 h và −0,8 h) và phát hiện ít hơn (0,18 và 0,31).
- **W2[G, HGB] so với W1 trên nút mới: `NOT_EARLIER`.**
  - TEST-in đạt cả ba điều kiện: 17 cặp, trung vị +2,0 h (KTC theo nút 0,0–3,2), 11 sớm hơn / 6 bằng / 0 muộn hơn.
  - TEST-out trượt điều kiện lead (+0,25 h) và báo giả (0,74 so với 0,44/30 ngày).
  - Kết luận "dự báo 6 h không giúp theo quy tắc" đứng vững; nhưng trên nút mới, mức sớm hơn ở TEST-in lớn hơn m12_11 (0 h).

## Q12d (mô tả)

**Ngưỡng tuyệt đối biết trước θ_crit và offset (A2, mức trần, S0).** Không ngưỡng nào phải chọn.

| Bộ | Phát hiện in / out | Báo giả/30 ngày | Thời gian báo giả | Độ phủ trung vị |
|---|---|---|---|---|
| A2(0) | 0,96 / 0,86 | 0,20 / 0,03 | 2,5% / 0,2% | 0,99 / 0,97 |
| A2(5) | 0,72 / 0,71 | 0,39 / 0,13 | 1,1% / 0,8% | 0,98 / 0,88 |
| A2(10) | 0,62 / 0,63 | 0,52 / 0,30 | 6,5% / 2,0% | 1,00 / 0,78 |

- Sai số ±10 điểm làm TEST-in vượt ràng buộc báo giả.
- Dưới S1, A2(0) giảm còn 0,72 và 0,53, vì bước lên 100 bị bù.
- A2 dùng thông tin hiện trường không có, nên không phải thiết kế khả thi khi chưa hiệu chỉnh tại chỗ.

**Bù bước nhảy (S0).**
- 32 bước bị trừ: 20 trùng lần lắp lại 60 cm, 12 không trùng lần lắp lại nào (có thể là glitch lớn hoặc thay đổi nhanh của chính độ ẩm; chưa tách hai loại). 7 trong 12 bước nhầm nằm trong đợt nguy hiểm.
- Mọi lần lắp lại có |bước| ≥ J đều được bù (20/20).
- Các lần lắp lại nhỏ hơn J (9 lần) không được bù, theo thiết kế.

**Đợt cuối trước phá hủy.**
- W1 bắt được đợt nguy hiểm cuối trên 7/13 và 5/15 nút phá hủy ở S0; ở S1 là 6/13 và 4/15; ở S1 với HS là 9/13 và 7/15.
- Góc nghiêng (W3, τ = 0,4°) phát hiện mọi lần phá hủy, lead trung vị 12,7 h và 12,2 h.

## Kiểm tra

- **G1:** SHA256 LF của 6 tệp GPM khớp m12_11 D2; Pukrongta TRAIN và khoảng nhiễu khớp m12_7.
- **G2:**
  - TRAIN-M cho 40 294 cặp, TRAIN-G 33 937 cặp.
  - Trên 48 nút TEST m12_11 sinh lại, với ngưỡng m12_11, code m12_12 tái tạo đúng `m12_11_warning_events.csv` (W1, W2[G, HGB], W2b), các dòng W3 của `m12_11_warning_nodes.csv`, và `m12_11_forecast_mae.csv`. Riêng RF lệch ≤ 2,2e-16 (D3).
  - Δ̂ của H(M, HGB) trên VN5032 khớp từng giá trị với m12_10.
  - S1 và S1w chỉ đổi X ở các ô bão hòa; W3 giống hệt giữa mọi biến thể; sinh hai lần bằng nhau.
- **G3–G6:** PASS. Ngưỡng được ghi trước dòng "TEST warning evaluation starts"; seed mới không trùng seed đã dùng.

## Dùng trong bài (theo plan mục 9)

- **"Giá trị của bộ mô phỏng" và hướng dẫn 5 (Q12a):** bão hòa ở 40–60 cm làm cảnh báo độ ẩm theo nền tương đối bỏ sót thêm, vì phép bù bước nhảy trừ đi bước lên 100. Hướng dẫn nên tách số đọc 100 kéo dài thành cờ riêng (HS), kèm hai lưu ý của Q12a′.
- **"Vì sao ngưỡng độ ẩm nhạy với năm mưa" (Q12b):** thay câu giả thuyết bằng số đo độ phủ. Trung vị 0 trên các đợt > 72 h ở cả hai nhóm TEST; nền tăng 9–10 điểm trong các đợt đó.
- **Phép thử thứ hai (Q12c):** R1 không sớm hơn W1. W2s không đánh giá được theo quy tắc (4 cặp ở TEST-in).
- **Giới hạn (Q12d):** A2 là mức trần cần θ_crit và offset; phép bù trừ nhầm 12/32 bước ngay cả khi không bão hòa.

## Giới hạn

- Mọi thiết kế đưa ra sau khi xem m12_7–m12_11. Nút mới làm giảm nhưng không loại bỏ ảnh hưởng đó. Năm mưa TEST 2010–2016 đã được nhìn ở m12_11.
- Quy luật bão hòa (θ_s − ε, ε ~ U(0, 5)) là giả định. Nó đặt số đọc 100 vào lúc đất ướt, không mô tả cơ chế của cảm biến điện dung.
  - Ở 60 cm, tỷ lệ ô 100 (trung vị 33% và 18%) gần mức thật của Node2 (41%). Ở 40 cm thấp hơn nhiều: 7% so với 54% ở Node2.
  - Mức cải thiện của HS phụ thuộc trực tiếp vào giả định này.
- H và các nút dùng chung một bộ sinh thủy văn. Đất, biến dạng, θ_crit và lớp cảm biến là giả định hoặc chỉnh theo Pukrongta.
- Mẫu nhỏ (4–22 cặp ở các phép so có verdict). Verdict chỉ có nghĩa theo quy tắc chốt trước. Kết quả là của bộ mô phỏng, không phải số đo hiện trường.

## Tệp

- Kết quả ở `results/m12_12/`; bản sao ở `artifacts/results/m12_12/` và `reports/m12_12_report.md`; gate ở `artifacts/gates/m12_12_gate_result.json`.
- Hình:
  - `m12_12_fig_example_saturation`: nút V12_8332, S0 so với S1, W1 theo HA/HM/HS.
  - `m12_12_fig_coverage`: độ phủ theo độ dài sự kiện.
