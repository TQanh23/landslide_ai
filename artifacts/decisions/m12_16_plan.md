# m12_16 plan: phân tích nhanh theo phản biện vòng 2 (M5, M6)

Ngày: 2026-10-23. Base: `main` tại `95e02aa`. Plan này được commit trước khi viết code m12_16. Mọi phân tích ở đây **đặt ra sau khi xem kết quả** (phản biện vòng 2 của bài AI4CONS, `/mnt/project-files/papers/phan_bien_vong2_2026-10-23.md`, mục M5 và M6) và chỉ mang tính mô tả. Không phân tích nào ở đây được dùng để đổi ngưỡng, mô hình hay verdict của m12_8–m12_15.

Provenance: nút ảo, sự kiện và lần báo là `SIMULATED_SENSOR`; mưa GPM là `HISTORICAL_REMOTE_SENSING`; nhiễu cảm biến lấy từ nửa TRAIN Pukrongta (`THIRD_PARTY_SENSOR`). Không đọc nửa TEST Pukrongta. Không có nội dung LSA, không có tuyên bố vận hành.

## 0. Dữ liệu dùng lại (không sinh nút mới)

| Bối cảnh | Nút | Mưa | Mô hình |
|---|---|---|---|
| B-MK (cơ sở m12_8) | VAL, TEST-in, TEST-out của m12_8 (seed 5000–7047) | Markov | H nguồn M (HGB) của m12_8 |
| B-GPM (m12_11) | VAL, TEST-in, TEST-out của m12_11 (seed 8024–8247) | VAL 2019–2023, TEST 2010–2016 | HGB, RF, Ridge nguồn M và G (m12_11); XGB, LGBM, HGB-L1, MLP nguồn G (m12_15, cùng siêu tham số) |

Sinh nút và fit mô hình bằng chính các hàm của m12_8, m12_11 và m12_15 (import, không chép, không sửa). Mô hình chuỗi (LSTM, GRU, TCN) **không** được fit lại; mục 2 chỉ dùng mô hình bảng để lần chạy kéo dài vài phút.

## 1. Q16a (M5): W2 sớm hơn có phải chỉ do Δ̂ lệch dương?

**Giả thuyết cần kiểm.** Phần "sớm hơn" của W2 tương đương việc hạ ngưỡng W1 một lượng bằng trung bình Δ̂.

**Bộ cảnh báo mới W1s.** W1s bật khi x̃₆₀ − b ≥ ρ_W2 − μ, trong đó ρ_W2 là ngưỡng W2 đã chọn (không chọn lại) và μ là trung bình Δ̂ của chính mô hình W2 đó, tính trên mọi ô hợp lệ của các nút **VAL** của bối cảnh tương ứng. Ngưỡng của W1s là số thực, không làm tròn. Không chọn lại gì trên TEST.

**Các cặp so sánh.**
- B-MK: W2[M, HGB] so với W1s (ρ = 14 − μ_M).
- B-GPM: W2[G, HGB] so với W1s (ρ_W2[G,HGB] trong `m12_11_thresholds.json` − μ_G), và W2[M, HGB] so với W1s tương ứng.

**Chỉ số.** Như Q2′ của m12_8 (hàm `compare` của m12_11, không sửa): hiệu cặp trung vị W2 − W1s trên các sự kiện cả hai cùng phát hiện, số cặp, KTC bootstrap theo nút (`m8.bootstrap_ci`), tỷ lệ phát hiện, số đợt báo giả/30 ngày, tỷ lệ thời gian báo giả. Báo cạnh đó W2 − W1 (giá trị cũ, phải tái tạo đúng, xem G2).

**Quy tắc diễn giải (chốt trước).** Với mỗi cặp ở mỗi nhóm TEST:
- `BIAS_EXPLAINS` nếu |trung vị hiệu cặp W2 − W1s| ≤ 0,5 h, |chênh tỷ lệ phát hiện| ≤ 0,05 và |chênh báo giả| ≤ 0,1 đợt/30 ngày.
- `BIAS_PARTIAL` nếu trung vị W2 − W1s nhỏ hơn W2 − W1 ít nhất một nửa nhưng chưa đạt `BIAS_EXPLAINS`.
- `NOT_BIAS` còn lại.

Câu cho bài: chỉ B-MK trả lời trực tiếp giả thuyết (ở đó W2 đạt Q2′). B-GPM báo kèm.

## 2. Q16b (M5): sai số dự báo trên pha đất đang ướt dần

**Tập con.** Trên các cặp 6 h hợp lệ của 48 nút TEST m12_11 (`m7.pair_t`, như `forecast_mae`), pha ướt là các cặp có độ ẩm **thật** ở 60 cm tăng ít nhất 1 điểm trong 6 h tới: θ₆₀(t + 6 h) − θ₆₀(t) ≥ 1 (θ thật của bộ mô phỏng, cùng thang %). Ngưỡng 1 điểm chốt trước (bằng bước làm tròn). Báo thêm số cặp và tỷ lệ cặp pha ướt.

**Bộ dự báo.** P0, P1, Ridge, RF, HGB, XGB, LGBM, HGB-L1, MLP (nguồn G, như Bảng IV của bài) và HGB nguồn M.

**Chỉ số.** MAE theo cặp và trung vị MAE theo nút, tách TEST-in, TEST-out, pha ướt và phần còn lại. So với P0: Wilcoxon dấu-hạng hai phía trên MAE pha ướt theo nút (chỉ các nút có ≥ 5 cặp pha ướt), Holm trên 9 phép, mức 0,05; nhãn `BETTER_THAN_P0`, `WORSE_THAN_P0`, `NO_DIFFERENCE` như addendum 1 của m12_15.

**Diễn giải.** Mô tả. Nếu có mô hình `BETTER_THAN_P0` trên pha ướt, câu trong bài là "mô hình học được giúp ở pha ướt nhưng phần lớn cặp là đoạn phẳng nên MAE tổng không thấy"; nếu không, "dự báo giữ nguyên khó vượt ngay cả trên pha ướt".

## 3. Q16c (M6): so sánh không phụ thuộc ngưỡng

**Đường cong.** Với W1, W2[G, HGB], W2[M, HGB] và W2b trên TEST-in và TEST-out của B-GPM, và W1, W2[M, HGB] trên TEST của B-MK: quét ρ trên `m8.RHO_GRID` (1–40). Với mỗi ρ ghi tỷ lệ phát hiện, trung vị thời gian báo trước, số đợt báo giả/30 ngày và tỷ lệ thời gian báo giả (`m8.run_rel`, `m8.aggregate_rel`, không sửa). Phép quét trên TEST chỉ để vẽ và mô tả; không ngưỡng nào được chọn từ nó.

**Tóm tắt.**
- Diện tích riêng phần dưới đường phát hiện theo báo giả, với báo giả trong [0; 1] đợt/30 ngày (nội suy tuyến tính theo báo giả, đường bậc thang lấy phát hiện lớn nhất ở mỗi mức báo giả), chia cho 1 để về [0; 1]. Gọi là pAUC.
- Hiệu pAUC (W2 − W1) và KTC 95% bootstrap theo nút (2000 lần, `rng(17)`; mỗi lần lấy lại nút và tính lại cả hai đường).
- Tỷ lệ phát hiện và trung vị thời gian báo trước của mỗi bộ ở ba mức báo giả cố định 0,25; 0,5; 1,0 đợt/30 ngày (ngưỡng nhỏ nhất đạt mức đó).

**Quy tắc diễn giải (chốt trước).** Với mỗi cặp W2 so với W1 ở mỗi nhóm: `W2_DOMINATES` nếu KTC của hiệu pAUC nằm trọn trên 0; `W1_DOMINATES` nếu nằm trọn dưới 0; `NO_DIFFERENCE` còn lại.

**Hình.** Một hình cỡ một cột (`m12_16_fig_tradeoff.pdf`): hai ô (TEST-in, TEST-out, B-GPM), trục x báo giả/30 ngày 0–2, trục y tỷ lệ phát hiện; đường W1, W2[G, HGB], W2[M, HGB]; điểm đánh dấu ngưỡng đã chọn trên VAL. Chữ tiếng Việt, cỡ chữ ≥ 7 pt khi in một cột.

## 4. Đa so sánh

Báo một bảng tất cả p-value của Q16b (Holm trong họ 9 phép) và số phép so sánh cảnh báo trong m12_10–m12_15 kèm ghi chú rằng các verdict cảnh báo là quy tắc quyết định, không phải kiểm định, nên không hiệu chỉnh. Không thêm verdict mới.

## 5. Gate

- **G1 tái tạo B-GPM.** Ngưỡng và `m12_11_warning_events.csv` cho W1, W2b, W2_G_HGB, W2_M_HGB tái tạo đúng (NaN-aware); MAE P0 và HGB (M, G) tập `all` bằng `m12_11_forecast_mae.csv`; MAE XGB, LGBM, HGB-L1, MLP nguồn G bằng `artifacts/results/m12_15/m12_15_model_comparison.csv` (sai số ≤ 1e-9; MLP ≤ 1e-6). Lệch thì dừng.
- **G2 tái tạo B-MK.** Số phát hiện W1, W2 trên TEST-in/out của m12_8 (35/47, 37/47, 35/45, 37/45) và hiệu cặp 1,4 / 1,5 h tái tạo đúng.
- **G3 rò rỉ.** μ chỉ tính trên VAL (assert thứ tự log: μ ghi ra trước dòng "TEST evaluation starts"); không đọc nửa TEST Pukrongta.
- **G4 tái lập.** Chạy hai lần stage `dev`, kết quả bằng nhau.
- **G5 provenance.** Mọi bảng có cột `provenance` và `rain_source`.

## 6. Đầu ra

`results/m12_16/` (prefix `m12_16_`), chép sang `artifacts/results/m12_16/` bằng `mirror()`:
- `bias_check.csv` (Q16a), `wetting_mae.csv` và `wetting_tests.csv` (Q16b), `tradeoff_curves.csv`, `pauc.csv`, `fixed_fa.csv` (Q16c);
- `fig_tradeoff.pdf/.png`;
- `gate_result.json`, `environment.json`, `experiment_config.json`, `run_log.txt`;
- `report.md`: tối đa 2 trang, tiếng Việt, thứ tự: verdict Q16a, Q16b, Q16c; bảng; gate; giới hạn.

Code: `experiments/iot/m12/run_m12_16_quick_checks.py`, stage `dev` (seed `9000 + i`, năm 2017–2018, chỉ để gỡ lỗi) và `full`.

## 7. Giới hạn (ghi vào báo cáo)

- Đặt ra sau khi xem kết quả và sau phản biện; dùng lại nút và năm mưa đã thấy ở m12_8 và m12_11.
- Phép quét ngưỡng trên TEST chỉ mô tả; pAUC có thể lạc quan vì nút dùng chung điểm-năm mưa.
- Pha ướt định nghĩa bằng θ thật mà bộ cảnh báo không thấy; đây là phân tích chẩn đoán, không phải bộ lọc dùng được ngoài thực địa.
- Không có mô hình chuỗi ở Q16b.

## 8. Đưa vào bài báo

Hạn: kết quả phải có trước 24/10 12:00. Mỗi câu hỏi tối đa một câu trong mục Kết quả hoặc Thảo luận; hình Q16c chỉ thêm nếu bài vẫn vừa 8 trang, nếu không chỉ nêu hiệu pAUC và KTC trong chữ. Nếu không kịp, bài giữ câu "chưa được kiểm tra" như hiện tại.
