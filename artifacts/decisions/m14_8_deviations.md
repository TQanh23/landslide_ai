# m14_8 deviations

SHA256 (LF) của văn bản đăng ký trước:

| File | SHA256 |
| --- | --- |
| `artifacts/decisions/m14_8_plan.md` | `111a35cc2694c1d29591b38012cca44c39b33fac502c2e8d411cbc1d1a6bfb7d` |

Nhánh `m14_8` tạo từ `origin/main` tại `2ce1158` (merge PR #86, có plan; plan ghi base `c37ee27` là main trước khi plan được merge). Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật.

D1–D12 do agent ghi ngày 2026-12-02, trước khi chạy `select`. Chưa qua duyệt. Đây là chỗ nối plan chưa nói hoặc cách viết code; không đổi mô hình, τ mức sớm, WSR, lưới θ, tiêu chí chọn hay bảng verdict.

## Trước khi chạy

- **D1. Dùng lại code.** Import, không chép lại: m14_7 (`context7`, `obs_of`, `runs_of`, `Models7`, `Strata7`, `Restored`, `Checkpoint`, `lead_boot`, `model_files`, `sha_lf`), m14_6 (`make_alarms`, `Scorer6`, `metrics`, `lead_tables`, `hist_median`, `pick`, `ci`), m14_5 (`run_rows`, `run_rain`, `node_series`, `causality_check`), m14_3 (`danger_starts`), m14_2 (`crossings`, `season_axis`, `run_pytest`). Hàm mới trong script m14_8: `rain_sum` (mưa 6 h, cùng công thức `rain_24h` của `node_features`), `predict8` (luật là mô hình giả), `score_run8` (= `M7.score_run` cộng luật và bảng theo giờ; `score_run` không trả điểm theo giờ nên không dùng thẳng được, các khối bên trong giữ nguyên), `episode_spans`, `sample_labels`, `restore8`, `Checkpoint8` (file checkpoint trong `results/m14_8`), `theta_grid`, `pick_rule`, `pick_high`, `causality8`. Không sửa file nào của m14_1–m14_7.
- **D2. Biến luật NaN ở cuối giờ.** Đường alarm của AI (`M6.hold_hours`) tính `điểm ≥ τ` trước khi giữ, nên NaN là "tắt", không phải "giữ quyết định trước". Luật đi đúng đường đó nên cũng vậy (test `test_rule_pseudo_model_alarm_by_hand`). Chỉ `x_60` có NaN: 66 132 / 2 750 000 dòng TRAIN (2,4 %). Lưới θ bỏ NaN. Trong AUROC/PR-AUC, NaN xếp thấp nhất (tương đương tắt); số mẫu NaN ghi trong bảng.
- **D3. Tập TRAIN cho lưới θ.** Các dòng của `results/m14_7/m14_7_train_table.parquet` (2 750 000 dòng: giờ trong 1/5–31/10 giờ địa phương có đủ 24 h sau trong chuỗi, chuỗi đo, 5 nút). `rain_6h` tính lại từ `m14_7_rain_hourly.parquet` tại (vị trí, năm, giờ) của dòng; kiểm `rain_1h` và `rain_24h` của bảng trùng tuyệt đối với cùng chuỗi đó (trùng, ghi trong `m14_8_theta_grid.json`). Phân vị: `np.nanquantile` nội suy tuyến tính.
- **D4. Nhãn theo mẫu.** Đợt = [điểm bắt đầu, điểm kết thúc] theo đúng quy tắc gộp 24 h của m14_3 (`episode_spans`; điểm bắt đầu được assert trùng `danger_starts`). Mẫu chỉ lấy giờ trong mặt nạ phân tích (1/5–31/10 địa phương). "H giờ cuối mùa" = k + H > giờ cuối của mặt nạ. Điểm AI và luật không phụ thuộc ô, nên mỗi (lần chạy, nút, giờ) mang trọng số = số ô y_H = 1 và số ô y_H = 0; gộp như vậy là **đúng tuyệt đối**, không cần histogram, không có sai số ước lượng.
- **D5. Chỉ số theo mẫu của bộ báo nhị phân.** Precision, Recall, F1 dùng trạng thái alarm ở ô cuối giờ (6k + 5) của từng bộ báo, kể cả WSR. AUROC/PR-AUC tính cho `p_H7` (chung cho H7-S, H7-C), `p_R7`, và cả 4 biến luật (kể cả luật không có ứng viên).
- **D6. Hòa.** B*: E_12 SELECT bằng nhau trong 1e−9 thì D cao hơn, còn hòa thì theo thứ tự RAIN6, RAIN24, RAIN72, M60. Mức cao: τ ≥ τ_S so bằng chỉ số lưới (`tau_i ≥ tau_i` của Q14_7a); FA_WSR và H_WSR + 2 lấy từ `m14_7_selected.json` (`fa_ref`, `h_ref`); D bằng nhau trong 1e−9 thì τ lớn hơn.
- **D7. Gate thêm `G1_SELECT_WSR`.** Chỉ số WSR tính lại trên SELECT phải trùng `wsr_select` của m14_7 (sai lệch ≤ 1e−12), không thì dừng. Biên FA, H của luật dùng giá trị m14_7 (bằng nhau khi gate đạt).
- **D8. G1 theo từng lần chạy.** Đếm của WSR, H7, R7 (τ Q14_7a) được so với `results/m14_7/score/CONFIRM/{run}.parquet` ngay khi chấm xong mỗi lần chạy, trước khi lưu; lệch thì gate FAIL và dừng. Cột so: chế độ, nút, 6 cột ô, bộ báo, 7 cột đếm, `on_bins`; so tuyệt đối, không so kiểu dữ liệu. Thử trước trên một lần chạy SELECT (`MCC_ROSETTA3_Ks1_B1_ET0_2017`, ngoài repo, không đọc CONFIRM): WSR, `H7_t38`, `R7_t36` trùng file SELECT của m14_7 từng giá trị.
- **D9. KTC và hiệu.** KTC 97,5 % = phân vị 1,25 và 98,75, bootstrap theo lần chạy của `Strata7` (m14_7 D7); report ghi thêm KTC theo ô. ΔD = D_X − D_B* (gộp), ΔFA = hiệu hai trung vị FA (như m14_6 D6). Verdict chỉ cho WSR, H7-S, R7-S; hiệu của H7-C, R7-C so với B* chỉ để mô tả.
- **D10. Nút-mùa ổn định.** Đếm trên mọi ô của mỗi lần chạy (không chỉ ô được chấm điểm theo sự kiện): các dòng (lần chạy, ô, nút) có `n_ep` = 0, tỷ lệ có `n_false` ≥ 1. Chuỗi đo là chính, chuỗi không nhiễu là mô tả.
- **D11. Đầu ra thêm.** `m14_8_theta_grid.json`, `m14_8_select_rules_grid.csv`, `score/{SELECT,CONFIRM}/{run}*.parquet` (đếm, dòng đợt, bảng theo giờ, nhãn), `m14_8_checkpoint.jsonl`. Bước `pytest` đặt gate G5. Code dựng `m14_8_report.md` viết sau `confirm` (chỉ trình bày, không đổi số) và commit trước khi chạy bước `report`.
- **D12. Môi trường.** Cùng phiên bản m14_7: numpy 2.4.4, pandas 3.0.2, scikit-learn 1.8.0, joblib 1.5.3, pyarrow 25.0.1, Python 3.12.7.

## Sau `select`, trước `confirm`

- **D13. Kết quả `select` (ghi trước khi chấm CONFIRM).** `G1_SELECT_WSR` PASS. `m14_8_selected.json` ghi ở log số 77. Luật (θ, E_12 / D / FA / H trên SELECT): RAIN6 36,89 mm (0,234 / 0,428 / 0,387 / 1,65), RAIN24 60,73 mm (0,203 / 0,477 / 0,306 / 4,61), RAIN72 102,14 mm (0,062 / 0,277 / 0,143 / 5,42), M60 49,0 % (0,090 / 0,135 / 0,346 / 2,24). B* = RAIN6 (E_12 cao nhất; D của nó thấp hơn RAIN24, nhưng plan chọn B* theo E_12). Mức cao: H7-C τ = 0,0602 (tau_i 41; D 0,207, FA 0,159), R7-C τ = 0,0377 (tau_i 38; D 0,422, FA 0,192). Code dựng report (`report_text`, `stage_report`) ghép vào script trong cùng commit này; chỉ đọc CSV/JSON của `confirm`, không tính lại số.

## Sau `confirm`

- **D14. Kết quả và report.** G1_REPRODUCE (192 lần chạy), G2_MODELS, G3 (selected số log 77 < 85), G4_CAUSAL (60 giờ đặc trưng, 60 giờ mưa 6 h, 0 thay đổi), G5_PYTEST (37 test) đều PASS. Q14_8a so với B* = RAIN6: WSR `NOT_BETTER_THAN_RULES` (ΔD −0,012, KTC 97,5 % theo lần chạy −0,085 … +0,071), H7-S `NOT_BETTER_THAN_RULES` (ΔD +0,017, KTC −0,051 … +0,092), R7-S `BEATS_RULES` (ΔD +0,104, KTC +0,041 … +0,172; ΔFA −0,05). Khác dự đoán ghi trước ở WSR; báo cáo đúng nhãn, không chỉnh gì. Sau khi xem report lần đầu, thêm đoạn "Cách đọc" (B* chọn theo E_12 SELECT; RAIN24 không được chọn có D 0,603 trên CONFIRM, chỉ mô tả; tỷ lệ mẫu dương 0,032 % ở H = 12 h) và đổi chữ "hơn" thành "vượt" trong câu được phép viết để "R7 sớm" không bị đọc là thời gian. Không số nào đổi. Report dài hơn 2 trang vì các bảng phụ prompt yêu cầu (H = 6/24, chuỗi không nhiễu, 4 luật); phần chữ dưới 1 trang.
