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

## Bước `rain` (chạy chính thức một lần, 2026-12-01): R1 FAIL, dừng

- **D12. R1 FAIL vì cách tải của agent, không vì số liệu.**
  - Tải xong 350/350 tháng ở lần khởi động đầu, không thiếu ảnh, không ảnh trống; số ngày chia đều dự phòng 0 (TRAIN, SELECT, CONFIRM) và 1 (EVAL), đạt ngưỡng 2 %.
  - Phần khớp mưa ngày của cùng lần tải: gộp 96,6 % ngày trong 0,05 mm (cần ≥ 99 %); MCC CONFIRM 98,0 %, TT CONFIRM 96,2 %, TT 2010–2023 95,7 %; lệch lớn nhất 0,21 mm. MCC 2010–2023: 1262 ngày khác D(d) quá 0,05 mm.
  - **Chẩn đoán (sau FAIL, chỉ đọc, thư mục tạm, ba tháng TT 7/2001, TT 8/2017, MCC 8/2024):** `imerg_month` gọi `reduceRegion(mean, scale=11132)` trên từng ảnh 30 phút, nên Earth Engine lấy mẫu trên lưới của phép chiếu gốc IMERG (0,1°, gốc −180, 90). `crawl` của m12_11 gọi `reduceRegion` trên ảnh tổng ngày (`.sum()`), ảnh này không còn phép chiếu gốc nên lấy mẫu trên lưới EPSG:4326 ở 11132 m. Hai lưới khác nhau nên trọng số điểm ảnh trong vùng đệm 15 km khác nhau. Thêm `crs="EPSG:4326"` vào `reduceRegion` của từng ảnh: tổng 30 phút × 0,5 trùng mưa ngày ở 100 % ngày của cả ba tháng, lệch lớn nhất 7e−15 mm (bản chính thức: 96,8 %, lệch tới 0,079 mm).
  - Đúng như plan nói, R1 kiểm cách tải; cách tải của agent khác `crawl` ở phép chiếu. Code dừng trước bước `extend`; chưa chạy HYDRUS, chưa có FS, đợt nguy hiểm, nút hay báo động nào với mưa m14_7. Tệp `data/m14_7/` và `m14_7_rain_hourly.parquet` giữ nguyên để kiểm.
  - **Agent đề nghị:** thêm `crs="EPSG:4326"` vào `imerg_month` (một dòng), xóa checkpoint của bước `rain` (và `data/m14_7/chunks/`), chạy lại `rain` từ đầu. Mọi ngưỡng của R1 giữ nguyên. Chờ Quynh quyết định; không tự đổi code.

## Sau D12 (2026-12-02)

- **D13. Quynh chọn đề nghị của D12.** `imerg_month` thêm `crs="EPSG:4326"` vào `reduceRegion` của từng ảnh 30 phút (một dòng, không đổi gì khác, ngưỡng R1 giữ nguyên). Checkpoint của bước `rain` bị xóa và bước chạy lại từ đầu; đây là lần chạy lại duy nhất của `rain`. Bằng chứng của lần đầu (checkpoint, gate R1 FAIL, config, stdout) chuyển sang `results/m14_7/d12_first_rain/`; `data/m14_7/` và `m14_7_rain_hourly.parquet` của lần đầu bị xóa. Nhánh đã merge `origin/main` (có PR #84); ngoại lệ của D8 giữ trong code nhưng không còn cần.
- **D14. Kết quả trước `train` (mỗi bước chạy chính thức một lần, 2026-12-02).**

  | Bước | Kết quả |
  | --- | --- |
  | `rain` (lần chạy lại của D13) | R1 PASS: tổng 30 phút khớp mưa ngày của cùng lần tải ở 100 % ngày (lệch tối đa 4e−14 mm); ngày chia đều dự phòng 0 (TRAIN, SELECT, CONFIRM), 1 (EVAL); không thiếu ảnh. MCC 2010–2023: 1326 ngày tổng IMERG mới khác D(d) > 0,05 mm (m14_2 D17), các ngày đó dùng D(d) |
  | `extend` | G2 PASS: hai lần chạy với mưa chia đều trùng m14_2 và m14_6, sai số 0; cân bằng nước ≤ 0,029 %; sai số mưa ≤ 5e−12 mm. 441 `OK`, 0 `SATURATED`, 9 `ERROR_MSG` (HYDRUS không hội tụ 10 bước liền, đều cột B2′, Rosetta Ks × 1 hoặc Carsel–Parrish): CONFIRM 6/198 (3,0 %), EVAL 2/54, TRAIN 1/126, SELECT 0; các lần đó bị bỏ cho mọi bộ báo. Trong CONFIRM bị bỏ có `TT_ROSETTA3_Ks1_B2p_150_ET0_2003` (cấu hình chính ở TT) |
  | `count` | TRAIN 728, CONFIRM 1228 đợt nguy hiểm theo ô (≥ 50) |
  | `dev` | G1 PASS (147/147 SHA256; scikit-learn 1.8.0; m14_5 trên EVAL trùng, ≤ 4e−15; bootstrap trùng `m14_5_paired.csv`; `start_hours` trùng hậu kiểm m14_6). G3 PASS (2250 seed không trùng; 1550 so được với bảng cũ, 0 khác). G4 PASS (21 tên; nhân quả 60 giờ, 0 thay đổi; file đơn vị = `Scorer6` chạy thẳng; fit thử H7, R7 mỗi cái 1 s trên 8800 dòng) |

  - Kiểm đường code (D11) chạy trọn một lần sau `dev`: 6 lần chạy TRAIN, SELECT 2017 để chọn τ, SELECT 2019/2021/2023 đổi nhãn CONFIRM (bỏ một lần chạy để có tầng không đều, một chuỗi cắt ở giờ 3836), HGB 40 vòng, RF 16 cây, seed nút 170000+. Ngắt có chủ ý ở `train` (sau 2/7 đơn vị), `select` (5/18), `confirm` (7/53); mỗi lần chạy tiếp bỏ qua đúng các đơn vị đã xong và đi hết `report`. Không lỗi; không sửa code sau lần kiểm này. Agent đã thấy các chỉ số của lần kiểm này (chỉ SELECT, mô hình nhỏ); kết quả bỏ đi.
- **D15. Kết quả `train` và `select` (mỗi bước một lần khởi động), ghi trước `confirm`.**
  - `train`: bảng TRAIN 2 750 000 dòng (125 lần chạy, 1,74 % dòng f24 > 0); H7 5 seed 27–47 s mỗi seed; R7 1017 s. Mọi mô hình có đủ 21 tên đặc trưng.
  - `select` (72 lần chạy SELECT, chuỗi đo): WSR E_12 0,155, D 0,446, FA 0,395, H 5,10 giờ / 30 ngày.
    - H7: τ = 0,0376939 (i = 38), E_12 0,129, D 0,438, FA 0,367, H 0,93 (22 τ đạt ràng buộc).
    - R7: τ = 0,0275853 (i = 36), E_12 0,220, D 0,509, FA 0,367, H 1,34 (24 τ đạt ràng buộc).
    - Quy tắc Q14_7b (m14_5) chọn cùng τ, nên `H7b` trùng H7 (D10).
  - SHA256 `m14_7_selected.json`: `0eba2299e54ffc5f70765fbcfaacf9b05dfb5b204de27a55f7bb5ebf742f3df8`; số thứ tự log 1266.

## Sau `confirm` (2026-12-02)

- **D16. `confirm`, `report`, report.** `confirm` chạy một lần khởi động (192/192 lần chạy, khoảng 10 phút), `report` một lần; mọi gate PASS. Verdict: Q14_7a `AI_EARLIER_CONFIRMED` (R7 `EARLY_BETTER`, H7 `EARLY_NOT_BETTER`, không hậu tố), Q14_7b `NOT_REPLICATED`, L1 đạt (H7 8,3 %, R7 7,4 %). R7 đạt điều kiện 1 với ΔE_12 = +0,0502 (ngưỡng +0,05); report nêu điều này ngay sau dòng verdict. Phần văn của `m14_7_report.md` viết tay; các bảng chép từ `m14_7_report_tables.md` và CSV, giới hạn chép nguyên văn plan mục 9. Bảng mô tả trong report rút gọn (bỏ H7 ở một số nhóm); đủ trong `m14_7_report_tables.md`. Thư mục `results/m14_7/d12_first_rain/` không nằm trong mirror (chỉ mirror file ở thư mục gốc). Không chạy thêm phân tích nào sau `confirm`.
