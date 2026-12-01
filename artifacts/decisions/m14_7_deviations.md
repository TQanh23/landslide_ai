# m14_7 deviations

SHA256 (LF) của văn bản đăng ký trước:

| File | SHA256 |
| --- | --- |
| `artifacts/decisions/m14_7_plan.md` | `617f664f29fe2ab37c81237747bf2646a4dca9171de1e2a70732e38d8e489c41` |

Nhánh `m14_7` tạo từ `origin/main` tại `5dee086` (đã có plan). Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật.

D1–D11 do agent ghi ngày 2026-12-01, trước khi chạy bước nào của m14_7. Chưa qua duyệt. Các điểm này là chỗ nối plan chưa nói hoặc cách viết code; không đổi đặc trưng, mô hình, siêu tham số, lưới τ, biên hay bảng verdict.

## Trước khi chạy

- **D1. Dùng lại code.** Import, không chép lại: m14_2 (`tasks`, `execute`, `run_hydrus2`, `season_axis`, `gate_g3`, `run_pytest`), m14_3 (`make_node`, `truth_cells` gồm `danger_starts`, `check_params`, `cell_metrics`), m14_4 (`paired`), m14_5 (`run_rows`, `node_features`, `duplicate`, `fit_hgb`, `choose_tau`, `causality_check`, `Models`), m14_5a (`compare_cm`), m14_6 (`Scorer6`, `make_alarms`, `Strata`, `metrics`, `cell_rates`, `lead_tables`, `lead_boot`, `pick`, `branch_verdict`, `overall_verdict`, `fit_new`, `check_hashes`, `confirm_tasks`). Hàm mới cho mưa giờ: `task_inputs_hourly`, `rain72_hourly`, `node_series_hourly`. Ba hàm này thay `M2.task_inputs`, `M5.run_rain`, `M5.node_series` trong tiến trình m14_7, và chỉ có tác dụng khi ngữ cảnh mang mưa giờ (`"hourly"`). Không có mưa giờ thì đường code m14_5 chạy nguyên (gate G1 kiểm). Không sửa file cũ.
- **D2. Mốc giờ của bản ghi khí quyển.** Plan ghi `t_atm` = giờ / 24. Kiểm trước khi viết script (MCC 2017 Rosetta Ks × 1 B1, mưa chia đều, đã thấy ở m14_2): với đúng giờ / 24, HYDRUS cho chuỗi lệch `m14_2_hydrus_obs.parquet` ở chữ số in cuối (tối đa 0,01 cm và 1e−4, 58 giá trị trên 14 × 5136), tức G2 (a) ≤ 1e−6 sẽ FAIL. Nguyên nhân là làm tròn: mốc bản ghi và mốc in mỗi giờ (`tPrintInterval` = 1/24) không trùng tuyệt đối trong số thực, nên bước thời gian của bộ giải khác đi. Cộng 1e−9 ngày (0,09 ms) vào `t_atm` của các giờ không phải cuối ngày thì chuỗi trùng tuyệt đối (sai lệch 0) ở cả 5 lần chạy đã thử: lần trên và `TT_ROSETTA3_Ks1_B2p_150_ET0_2001`, `TT_ROSETTA3_Ks1_B2p_150_ET0_2024` (`SATURATED`, 3836 giờ), `MCC_ROSETTA3_Ks10_B1_ET0_2003`, `TT_CARSEL_PARRISH_CL_Ks10_B2p_300_ET0_2008`, so với m14_6, đều mưa chia đều. m14_7 dùng độ lệch này. Giới hạn G2 (a) giữ 1e−6. Các lần thử dùng thư mục tạm, không dùng mưa 30 phút.
- **D3. Lần chạy CONFIRM của G2 (a)** (plan không nêu tên): `TT_ROSETTA3_Ks1_B2p_150_ET0_2001`. Các cột điểm quan trắc mà chuỗi gốc không có (B2′(150) dừng ở 250 cm nên không có 300 cm) không so.
- **D4. Mưa.**
  - Ảnh 30 phút thiếu hoặc có giá trị trống tính là 0 mm, đếm và ghi trong R1. Ngày D(d) = 0 có mưa giờ bằng 0 cho cả ngày.
  - R1 so tổng IMERG trong ngày với mưa ngày gốc của file (trước ngưỡng 0,1 mm của `season_rain`), gộp mọi ngày 1/4–31/10 của CONFIRM (hai vị trí) và TT 2010–2023; ghi thêm riêng từng nhóm file. "Tập" ở ngưỡng 2 % là TRAIN, SELECT, EVAL, CONFIRM, gộp hai vị trí.
  - Tải bằng `getDownloadURL` (CSV) như m12_11, 4 luồng, 6 lần thử mỗi tháng. Thứ tự tải xong không cố định, nội dung từng tháng không phụ thuộc thứ tự.
- **D5. Đơn vị checkpoint.**
  - `select` và `confirm`: một đơn vị là một lần chạy, chứa mọi bộ báo trong một file `score/{split}/{name}.parquet` (theo chuỗi, nút, ô, bộ báo), và với `confirm` thêm file dòng đợt `{name}_ep.parquet`. Plan ghi (lần chạy, bộ báo) nhưng cùng tên file; các bộ báo của một lần chạy dùng chung nút và đặc trưng.
  - `train` có thêm một đơn vị `table` (bảng TRAIN); các đơn vị (mô hình, seed) như plan.
  - `extend`: kết quả được ghi theo thứ tự chạy xong của 8 luồng HYDRUS; kết quả của một lần chạy không phụ thuộc thứ tự. Thư mục làm việc HYDRUS bị xóa khi đơn vị xong (ổ D: còn 9,6 GB). Thêm hai đơn vị `G2_*`.
  - Khóa cấu hình gồm SHA256 (LF) của script m14_7 và mọi script được import, của plan, và SHA256 các file đầu vào chính của bước. Với `select` và `confirm`, file mô hình nằm trong khóa thay cho manifest, vì manifest được ghi thêm τ ở cuối `select`.
  - Dòng cuối bị cắt dở khi mất điện trong `m14_7_checkpoint.jsonl` hoặc log thì bỏ. Đơn vị có file khác SHA256 đã ghi thì làm lại.
- **D6. KTC và điều kiện 3.** KTC 97,5 % là phân vị 1,25 và 98,75. "Cận trên KTC của ΔFA ≤ +0,4" tính theo lần chạy (con số +0,33 mà plan nhắc là của bootstrap theo lần chạy); report ghi cả cận theo ô. ΔE_12, ΔD, ΔFA, ΔH là hiệu của hai chỉ số, như m14_6 D6.
- **D7. Bootstrap khi có lần chạy bị bỏ.** Nếu các tầng có số lần chạy khác nhau thì rút chỉ số lần lượt theo tầng từ một `rng(17)`, như m14_6 D18 (S1). Bằng nhau thì đúng m14_6.
- **D8. Đầu vào G1.** Kiểm SHA256 mọi file m14_6 theo manifest, trừ `m14_6_report.md` và `m14_6_posthoc_start_hour.csv`: hai file này vừa đổi ở PR m14_6 follow-up (#84, chưa merge). `data/m14_2/gpm_TT.csv` so với SHA256 trong `m14_2_gate_result.json`.
- **D9. L1 và phân bố giờ bật.** Script hậu kiểm của m14_6 bản 24 giờ nằm ở PR #84, chưa có trên `main`, nên m14_7 có hàm `start_hours` cùng công thức; `dev` kiểm nó trùng `m14_6_posthoc_start_hour.csv` khi chạy trên `m14_6_episodes.csv`. L1 tính trên chuỗi đo.
- **D10. EVAL, chuỗi không nhiễu.** 54 lần chạy EVAL có HYDRUS theo plan nhưng không bước nào chấm EVAL với mưa m14_7. Trên CONFIRM, chuỗi không nhiễu được chấm cho mọi bộ báo (mô tả). Q14_7b là một bộ báo riêng `H7b` (H7 với τ theo quy tắc m14_5); nếu hai τ bằng nhau thì trùng H7. Bộ báo `NO_CANDIDATE` thì không chấm.
- **D11. Dev và kiểm đường code.**
  - `dev`: lần chạy TRAIN nhiều đợt nhất, lần chạy SELECT của m14_6 (`TT_ROSETTA3_Ks1_B2p_150_ET0_2017`), 2 nút; nhân quả trên 3 nút × 20 giờ của lần chạy SELECT đó. Kiểm thêm: file đơn vị gộp lại bằng `Scorer6` chạy thẳng.
  - Sau `dev` và trước `train`, một driver tạm chạy đường code `train` → `select` → `confirm` → `report` trên vài lần chạy TRAIN và SELECT đổi nhãn với mô hình nhỏ, trong thư mục ngoài repo, có ngắt giữa chừng. Không đọc CONFIRM; kết quả bỏ đi.
  - `TMP`/`TEMP` đặt trên D: (ổ C: gần đầy).
