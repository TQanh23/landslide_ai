# m12_15 report: so sánh 12 bộ dự báo trên phép so của m12_11, và bộ dữ liệu LEWS-Sim v0

**Tài liệu.**
- Plan: `artifacts/decisions/m12_15_plan.md` (`9514b61`).
- Addendum: `m12_15_plan_addendum.md` (`ef57b60`) và `m12_15_plan_addendum2.md` (`54dc888`).
- Deviations: D1–D27 commit ở `293527b`, trước lần chạy chính thức; D28 ở `f5a3878`.

**Lần chạy.** Báo cáo này dùng **lần chạy chính thức thứ hai**:
- Chạy ngày 2026-10-22 trên máy local, CPU, mất 5 187 s; huấn luyện mô hình chuỗi chiếm 3 856 s.
- Lần thứ nhất bị dừng tay sau G1 và bước sinh nút, trước khi fit mô hình hay đánh giá TEST (D28).
- Code không đổi giữa hai lần.
- G1–G9 đều PASS.

**Code.** `experiments/iot/m12/run_m12_15_deep_baselines.py`. Code import m12_11 (và qua nó m12_7, m12_8, m12_10), không sửa các file đó.

**Provenance.**
- Nút ảo, sự kiện và lần báo: `SIMULATED_SENSOR`.
- Mưa: GPM IMERG V07 (`HISTORICAL_REMOTE_SENSING`).
- TSTR chấm trên nửa TEST Pukrongta (`THIRD_PARTY_SENSOR`).

Đây là prototype thử nghiệm, chưa kiểm chứng ngoài thực địa, không phải hệ thống cảnh báo vận hành.

**Hai điều cần nhớ khi đọc:**
- **TEST đã được nhìn ở m12_11**, với HGB, RF và Ridge. m12_15 không chọn gì trên TEST, nhưng câu hỏi được đặt ra sau khi biết các mô hình đó thua P0.
- **Nửa TEST Pukrongta đã được đánh giá ở m12_7** với HGB.

## 1. Verdict

| Câu hỏi | Verdict | Căn cứ |
|---|---|---|
| **Q15a** | **`NO`** | MLP, LSTM, TCN (nguồn G) đều không có MAE thấp hơn P0 ở cả TEST-in và TEST-out. GRU (addendum 1, chỉ mô tả) thấp hơn P0 ở TEST-out nhưng không ở TEST-in. |
| **Q15b** | **`NOT_EARLIER`** | W2[G, LSTM] sớm hơn W1 1,6 h (TEST-in) và 1,4 h (TEST-out), phát hiện không thấp hơn. Nhưng ở TEST-out nó báo giả 0,48 đợt/30 ngày, so với 0,25 của W1, vượt dung sai +0,1. |
| **Q15c** (mô tả) | HGB-L1 < P0 < HGB | Xem bên dưới. |

**Câu cho bài báo** (bảng ở plan mục 5, dòng Q15a = NO, Q15b = NOT_EARLIER): "Kết quả âm mở rộng sang học sâu: MLP, LSTM và TCN cũng không vượt dự báo giữ nguyên, và W2 dùng LSTM không sớm hơn W1."

Mô tả thêm, không đổi verdict:
- W2[G, LSTM] trượt quy tắc Q2′ chỉ ở điều kiện báo giả của TEST-out. Hai điều kiện còn lại đạt ở cả hai nhóm.
- So với W2[G, HGB], W2[G, LSTM] báo sớm hơn 1,5 h ở TEST-out (31 cặp) và 0,25 h ở TEST-in (10 cặp).

**Q15c.** MAE gộp theo cặp:

| Bộ dự báo | TEST-in | TEST-out |
|---|---|---|
| HGB-L1 (mất mát tuyệt đối) | 0,798 | 1,263 |
| P0 | 0,811 | 1,306 |
| HGB (mất mát bình phương, m12_11) | 0,871 | 1,337 |

- Đổi hàm mất mát từ bình phương sang tuyệt đối giảm MAE của HGB 0,07 điểm ở cả hai nhóm, và đưa HGB xuống **dưới** P0: −0,013 điểm ở TEST-in (KTC 95% theo nút −0,043; 0,016) và −0,043 điểm ở TEST-out (KTC −0,078; −0,002).
- Plan chỉ thêm câu Q15c khi HGB-L1 "≈ P0", tức chênh không quá 0,02. Điều kiện này **không đạt** ở TEST-out, vì HGB-L1 thấp hơn P0 quá 0,02.
- Vì vậy quy tắc không chọn câu nào cho trường hợp này. Hướng kết quả vẫn ủng hộ giải thích của plan mục 0: các mô hình thua P0 chủ yếu vì học theo bình phương sai số trên dữ liệu làm tròn 1%.
- Đây là kết quả mô tả, đặt ra sau khi xem m12_11. Theo nút thì HGB-L1 không khác P0 (Wilcoxon p sau Holm = 0,68; trung vị hiệu theo nút +0,005). Phần lợi gộp theo cặp đến từ một số nút, không đều trên các nút.
- **Quynh quyết định** có đưa câu này vào bài hay không.

## 2. Bảng so sánh 12 bộ dự báo (nguồn G, 48 nút TEST)

MAE 6 h ở 60 cm, điểm %, gộp theo cặp. Nhãn so với P0 theo Wilcoxon hai phía trên 48 hiệu MAE theo nút, Holm trên 11 phép, mức 0,05 (addendum 1 mục 3). Hạng là hạng trung bình qua 48 nút (1 = tốt nhất). Khoảng seed là MAE của từng seed (min–max).

| Bộ dự báo | TEST-in | TEST-out | Hiệu với P0, 48 nút (KTC 95%) | p Holm | Nhãn so với P0 | Hạng | Khoảng seed (TEST-in / TEST-out) |
|---|---|---|---|---|---|---|---|
| P0 giữ nguyên | **0,811** | **1,306** | – | – | – | 4,25 | – |
| P1 ngoại suy 1 h | 2,450 | 2,786 | +1,545 (1,440; 1,656) | < 0,001 | `WORSE` | 11,77 | – |
| Ridge | 0,932 | 1,354 | +0,078 (0,043; 0,115) | < 0,001 | `WORSE` | 8,25 | – |
| RF | 0,885 | 1,358 | +0,061 (0,032; 0,092) | 0,001 | `WORSE` | 7,92 | – |
| HGB | 0,871 | 1,337 | +0,043 (0,013; 0,073) | 0,009 | `WORSE` | 5,98 | – |
| XGBoost | 0,877 | 1,334 | +0,044 (0,012; 0,076) | 0,009 | `WORSE` | 6,56 | – |
| LightGBM | 0,872 | 1,341 | +0,046 (0,016; 0,077) | 0,008 | `WORSE` | 6,15 | – |
| HGB-L1 | 0,798 | 1,263 | −0,030 (−0,055; −0,006) | 0,68 | `NO_DIFFERENCE` | **2,69** | – |
| MLP | 0,950 | 1,385 | +0,104 (0,066; 0,142) | < 0,001 | `WORSE` | 9,50 | 0,98–1,05 / 1,42–1,48 |
| LSTM | 0,845 | 1,307 | +0,015 (−0,019; 0,049) | 0,22 | `NO_DIFFERENCE` | 4,40 | 0,84–0,89 / 1,30–1,35 |
| GRU | 0,863 | 1,284 | +0,009 (−0,035; 0,052) | 0,34 | `NO_DIFFERENCE` | 4,58 | 0,85–0,99 / 1,27–1,34 |
| TCN | 0,875 | 1,316 | +0,032 (−0,005; 0,072) | 0,054 | `NO_DIFFERENCE` | 5,96 | 0,87–0,93 / 1,32–1,36 |

Nhãn `WORSE` là `WORSE_THAN_P0`. Không mô hình nào có nhãn `BETTER_THAN_P0`.

**Friedman.** χ² = 259,4; p = 3·10⁻⁴⁹ (k = 12, N = 48 nút).
- Khác biệt tới hạn Nemenyi CD = 2,41 hạng (hình `m12_15_fig_cd`).
- HGB-L1 đứng đầu (2,69), P0 đứng thứ hai (4,25). Hai hạng cách nhau 1,56 < CD, nên theo addendum 1, bài **không** gọi mô hình nào là tốt nhất.
- Các bộ không khác P0 theo Nemenyi: HGB-L1, LSTM, GRU, HGB, LightGBM, TCN, XGBoost.

**Mô tả thêm.**
- **Lúc khô thì ngược lại.** Trong 24 h sau lúc bắt đầu mưa ở TEST-out, LSTM, GRU, TCN và HGB-L1 có MAE 1,37–1,41, thấp hơn P0 (1,42). Lúc khô, mọi mô hình học được đều thua P0, trừ GRU và HGB-L1 ở TEST-out: P0 0,89, so với 0,88 của cả hai.
- **Nguồn M** (bảng phụ, `model_comparison.csv`): mọi mô hình đều thua P0 ở cả hai nhóm. Ví dụ ở TEST-in/TEST-out: HGB-L1 0,82/1,33, LSTM 0,89/1,51, HGB 1,06/1,60.
- **Thứ hạng ổn định:** Kendall τ giữa hạng ở TEST-in và hạng ở TEST-out là 0,79 (nguồn G).

## 3. Hiệu cặp W2 − W1 (nguồn G, ngưỡng chọn trên VAL)

| W2 dùng | TEST-in: trung vị (KTC theo nút), số cặp | TEST-out: trung vị (KTC theo nút), số cặp | Báo giả/30 ngày (in / out) | Verdict Q2′ |
|---|---|---|---|---|
| W1 (mốc, = P0) | – | – | 0,09 / 0,25 | – |
| Ridge | 0,0 h (−0,2; 0,3), 10 | 0,4 h (0,3; 0,5), 28 | 0,09 / 0,28 | `NOT_EARLIER` |
| RF | 0,0 h (0,0; 1,7), 9 | 0,5 h (0,0; 1,0), 28 | 0,09 / 0,48 | `NOT_EARLIER` |
| HGB | 0,0 h (0,0; 1,7), 9 | 0,0 h (−0,3; 0,0), 27 | 0,06 / 0,59 | `NOT_EARLIER` |
| XGBoost | −0,2 h (−0,5; 2,0), 8 | 0,0 h (−0,2; 0,2), 25 | 0,09 / 0,48 | `NOT_EARLIER` |
| LightGBM | 0,3 h (−0,2; 1,8), 8 | −0,3 h (−0,5; 0,0), 28 | 0,09 / 0,50 | `NOT_EARLIER` |
| MLP | 0,4 h (0,0; 1,8), 8 | 0,0 h (−0,7; 0,3), 28 | 0,09 / 0,67 | `NOT_EARLIER` |
| **LSTM (Q15b)** | **1,6 h (0,7; 2,3), 10** | **1,4 h (0,8; 1,8), 28** | 0,12 / **0,48** | **`NOT_EARLIER`** |
| GRU | 1,8 h (0,0; 2,3), 11 | 1,5 h (1,0; 2,0), 28 | 0,19 / 0,50 | `NOT_EARLIER` |
| TCN | 0,6 h (0,0; 2,0), 10 | 1,6 h (0,7; 2,4), 28 | 0,09 / 0,53 | `NOT_EARLIER` |

Ghi chú:
- **P1** tương ứng W2b; HGB-L1 không có bộ cảnh báo (D13).
- **Phát hiện của W1:** TEST-in 11/54 (0,20), TEST-out 28/61 (0,46). Các W2 chuỗi phát hiện 0,20–0,30 ở TEST-in và 0,54–0,56 ở TEST-out.
- **Hai kiểu bộ dự báo:** ba mô hình chuỗi báo sớm hơn W1 khoảng 1,5 h ở TEST-out, nhưng cả ba đều trượt điều kiện báo giả ở đó. Các mô hình bảng gần như trùng W1, giống m12_11.
- **Nguồn M** (mô tả): LSTM, GRU, TCN sớm hơn W1 1,6–2,6 h, nhưng báo giả ở TEST-out 0,76–1,09 đợt/30 ngày.
- **Góc nghiêng (W3)** phát hiện 13/13 lần phá hủy ở mỗi nhóm, như m12_11.

## 4. Gate

| Gate | Kết quả |
|---|---|
| G1 | PASS: SHA256 LF của 6 tệp GPM; Pukrongta và khoảng nhiễu khớp m12_7 |
| G2 | PASS. Khớp m12_11: 40 294 / 33 937 cặp, số sự kiện mọi tập, cả 9 ngưỡng (W1 16, W2b 38, W2[G, HGB] 17…), và 48 dòng `m12_11_forecast_mae.csv` (sai lệch lớn nhất 4·10⁻¹⁶). D22 ghi nhầm là 24 dòng. XGBoost/LightGBM fit hai lần cho sai lệch 0 |
| G3 | PASS: pytest 100 passed; smoke test 0 |
| G4 | PASS: mô hình chỉ fit trên TRAIN-M/TRAIN-G; early stopping trên nút i = 19–23; thứ tự log fit → ngưỡng → TEST; siêu tham số được assert |
| G5 | PASS: chỉ có file mới chứa `m12_15`; `thresholds.py`, m12_7–m12_14 và `satelite_data/data/` không đổi |
| G6 | PASS: mọi CSV có `provenance`, `rain_source`, `train_source`, `model`, `seed`; mọi dòng TSTR là `THIRD_PARTY_SENSOR` |
| G7 | PASS (dev): LSTM nguồn G seed 17 huấn luyện hai lần, sai lệch 0,0 |
| G8 | PASS: 3 nút ngẫu nhiên sinh lại bằng parquet ở mọi cột; SHA256 khớp manifest |
| G9 | PASS: không nút hay seed nào trùng giữa các tập (trừ TRAIN-M/TRAIN-G, theo thiết kế); năm TEST rời TRAIN-G/VAL; TSTR chỉ học trên ô trước nửa TEST |

## 5. Bộ dữ liệu LEWS-Sim v0 (addendum 2)

**Kích thước.** 120 nút, 657 671 dòng 10 phút, 18 MB parquet:

| Tập | Dòng | Nút phá hủy |
|---|---|---|
| TRAIN-M | 139 040 | 12/24 |
| TRAIN-G | 92 440 | 20/24 |
| VAL | 132 564 | 14/24 |
| TEST-in | 139 478 | 13/24 |
| TEST-out | 154 149 | 13/24 |

**Tệp.** Datasheet: `results/m12_15/dataset/m12_15_dataset_datasheet.md`. Bản sao kèm manifest ở `artifacts/results/m12_15/`. Parquet không commit vào repo.

**Bốn bằng chứng:**

| # | Verdict | Căn cứ |
|---|---|---|
| E1 | 26/26 | Trích lại m12_7: 26/26 chỉ số kênh đo của nút mô phỏng TRAIN đạt quy tắc |
| E2 | PASS | Schema đủ θ thật 3 độ sâu, `danger`, `failed_at_utc`, nhãn lỗi, tham số nút |
| E3 | **`PARTIAL`** | TSTR_OK ở 4/10 mô hình (LightGBM, HGB-L1, GRU, TCN). Node1: Sim ≤ Real ở 10/10 mô hình, tỷ số 0,13–0,34. Node2: 4/10, tỷ số 0,89–1,52 |
| E4a | **`DISCRIMINATES`** | Friedman p = 3·10⁻⁴⁹ |
| E4b | **`RANK_AGREES`** | Kendall τ = 0,72 (KTC bootstrap theo 23 nút có cặp khô: 0,58–0,73) giữa hạng trên mô phỏng (nguồn M, TEST-in, khô) và hạng trên thật (nguồn Sim) |

Ghi chú về E3 và E4b:
- Trên dữ liệu thật, **P0 vẫn khó vượt**. MAE gộp: P0 0,556; GRU (Sim) 0,560; TCN (Sim) 0,575.
- **Lệch hạng lớn nhất là LSTM:** hạng 4,9 trên mô phỏng, nhưng 11 trên thật.
- Node1 chỉ có 751 cặp TRAIN thật, nên mô hình chuỗi Real không early stop (D16).
- Mọi 324 cặp TEST thật đều khô.

**Bảng kết luận chốt trước (addendum 2 mục 4) không có dòng cho E3 = `PARTIAL` cùng E4b = `RANK_AGREES`**; nó chỉ có dòng cho PARTIAL cùng `RANK_DIFFERS`. Vì vậy không có câu chốt trước cho bài. Quynh quyết định câu viết. Mọi câu phải nêu ba điều của addendum 2:
- E3 và E4b chỉ kiểm được chế độ khô;
- dữ liệu thật có 2 nút ở Thái Lan;
- không dùng cho vận hành.

## Giới hạn

- Chỉ lớp mưa là của Việt Nam; đất, biến dạng, θ_crit và lớp cảm biến là giả định hoặc chỉnh theo Pukrongta.
- Mô hình chỉ học trên 24 nút TRAIN, khoảng 34–40 nghìn cặp, với cấu hình mặc định không tinh chỉnh. Kết quả âm không chứng minh học sâu vô ích với dữ liệu thật lớn.
- 48 nút là mẫu nhỏ, và các nút dùng chung điểm-năm mưa, nên p-value có thể lạc quan.
- Q2′ chỉ có 8–31 cặp mỗi nhóm.
- HGB-L1 "thắng" P0 khi gộp theo cặp là kết quả mô tả, đặt ra sau khi xem m12_11. Muốn khẳng định phải lặp lại trên nút mới.

## Tệp

- `results/m12_15/` (bản sao ở `artifacts/results/m12_15/`):
  - MAE: `model_comparison.csv`, `forecast_mae.csv`, `node_mae.csv`, `mae_bootstrap.csv`, `friedman.json`;
  - cảnh báo: `warning_*.csv`, `thresholds.json`;
  - TSTR và thứ hạng: `tstr.csv`, `rank_agreement.json`;
  - huấn luyện: `training_log.csv`;
  - hình: `fig_mae`, `fig_node_box`, `fig_cd`.
- Gate: `artifacts/gates/m12_15_gate_result.json`.
