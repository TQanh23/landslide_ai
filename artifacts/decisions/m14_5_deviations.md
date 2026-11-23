# m14_5 deviations

Plan: `artifacts/decisions/m14_5_plan.md` (`7a56c97`). Base: `main` tại `332aeef`. Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật; kết quả là giới hạn trên trong mô phỏng, không phải hiệu năng trên dữ liệu đo.

File này được ghi ngày 2026-11-23, sau `extend`, `count`, `dev` và một lần kiểm đường code (D13), trước `train`. D1–D14 do agent ghi, chưa qua duyệt. Phần lớn là chỗ phải nối mà plan chưa nói; không đổi đặc trưng, nhãn, mô hình, siêu tham số, lưới τ, cách chia hay bảng verdict.

## Dữ liệu và HYDRUS (plan mục 1)

- **D1. Dùng lại code m14_2, m14_3, m14_4.**
  - Import, không chép lại:
    - m14_2: `tasks`, `execute`, `season_axis`, `crossings`, `fs_infinite_slope`, `crawl`, `load_site_gpm`, `gate_g3`, `run_pytest` và các hằng lưới;
    - m14_3: `make_node`, `truth_cells` (gồm `danger_starts`), `ws_score`, `run_table`, `check_seeds`, `check_params`, `cell_metrics`, `boot`, `scored`, `summary`;
    - m14_4: `rain72`, `check_inputs`, `paired`.
  - **Gói lại trong m14_5** (không sửa file cũ):
    - `crawl`: đặt tạm `GPM_START`, `GPM_END`, `GPM_DIR` (= `data/m14_5`), `EVENTS` = chỉ TT, và `sites()` đọc `m14_2_sites.csv` (không đọc tập điểm LSA), rồi trả lại giá trị cũ. Hàm vẫn tải thêm điểm `YenBai_001` (D2).
    - `tasks`: đặt tạm `M1.YEARS` = 2010–2016 cho lần gọi, rồi lọc R-GPM của B1, B2′(150), B2′(300).
    - `run_series` của m14_3 chỉ giữ cột 60 cm. `node_series` của m14_5 gọi `make_node` với đúng các đầu vào đó và giữ cả ba cột.
    - Phần chấm theo ô của m14_4 nằm trong thân `process_run`. m14_5 viết lại thành `Scorer` theo cùng quy tắc (m14_3 D4–D5), và đưa báo động của AI vào cùng vòng với WSR. G1 kiểm phần viết lại (WSR trùng `m14_4_cell_metrics.csv`).
  - **HYDRUS:** 8 lần chạy song song (m14_2 dùng 14), vì máy còn ít RAM. Kết quả không phụ thuộc số luồng (m14_2 D16).
- **D2. Mưa.**
  - Mưa TT 2010–2016 tải được ở lần thử đầu, ghi vào `data/m14_5/gpm_TT.csv` (SHA256 LF `afcdd221…3c8a`, trong `m14_5_experiment_config.json`). Mưa TT 2017–2023 vẫn đọc từ `data/m14_2/gpm_TT.csv` (chỉ đọc).
  - Cùng lần tải, điểm `YenBai_001` 2010–2016 trùng tuyệt đối file đã đóng băng: 2556 ngày, 0 ngày lệch, cùng SHA256 LF với `config/simulator_v1.yaml`. Vậy độ lệch ngày 1 mỗi tháng của m14_2 D15/D17 không xuất hiện ở 2010–2016. Có thể file 2010–2016 do m12_11 tải sau lần collection đổi giá trị; chưa kiểm.
  - Plan mục 6 ghi "hai vị trí có thể lệch nhau ở các ngày đó"; report ghi thêm số đo này. File tải lại không được dùng làm đầu vào.
- **D3. Lần chạy và seed TRAIN.** r′ là vị trí trong thứ tự (đất theo `SOILS`, cột B1, B2′(150), B2′(300), vị trí MCC, TT, năm). Seed 150000–151254. Kiểm với tập của m14_3 D2 (3773 seed) và 140000–142094; không trùng. `constrain` không lỗi ở cả 630 nút.

## Đặc trưng (plan mục 2)

- **D4. Chỗ phải nối.**
  - x̃_d của mỗi kênh là `compensate(x, ~layer0(x))`, như trong `ws_score`.
  - `d7_d` là điểm số W1 tại ô b, tức x̃_d(b) − `baseline`(b). `d30_d` là điểm số WS tại b. Hai đặc trưng này là NaN khi ô b không hợp lệ, đúng như điểm số của bộ báo.
  - `x_d` = giá trị hợp lệ cuối cùng trong 36 ô b − 35..b.
  - `valid24_d` = số ô hợp lệ trong 144 ô b − 143..b, chia 144. Ở đầu mùa, các ô trước ô 0 tính là không hợp lệ (chỉ ảnh hưởng ngày 1/4).
  - Thứ tự 21 tên: `x_20, x_40, x_60, d7_*, d30_*, r3_20, r3_40, r3_60, r24_20, r24_40, r24_60, valid24_*, rain_1h, rain_24h, rain_72h`.
  - `rain_1h` là mưa giờ k của đầu vào HYDRUS; `rain_24h` cộng các giờ k − 23..k. `rain_72h` là `rain72` của m14_4.
  - **HGB-60R:** plan ghi "7 đặc trưng của kênh 60 cm". Mỗi kênh chỉ có 6 đặc trưng (`x`, `d7`, `d30`, `r3`, `r24`, `valid24`; 21 = 3 × 6 + 3). HGB-60R dùng 6 + 3 = 9 đặc trưng.
  - **GRU:**
    - Đầu vào mỗi giờ là x̃_d tại ô b (không dùng giá trị hợp lệ cuối trong 6 h), mặt nạ = ô b hợp lệ, và `rain_1h`.
    - Chuẩn hóa: x̃_d theo trung bình và độ lệch chuẩn của mọi giá trị hợp lệ trong TRAIN; `rain_1h` cũng chuẩn hóa theo TRAIN.
    - Giờ k < 71 (chỉ tháng 4) được đệm 0, mặt nạ 0.
  - Kiểm nhân quả (G4): 3 nút TRAIN chọn bằng `rng(17)`, 20 giờ mỗi nút. Mọi ô sau b (và mưa sau giờ k) đặt NaN; 21 đặc trưng và 72 giờ đầu vào GRU tại b không đổi.

## Nhãn và mô hình (plan mục 3)

- **D5. Nhãn.**
  - "Ô lưới của lần chạy" là mọi (z, c′, φ′, β) của cột: B1 có 4 × 27 = 108 ô, B2′ có 27 ô. Thời điểm bắt đầu đợt lấy từ `truth_cells` của m14_3 (đã gộp đợt < 24 h).
  - Dòng huấn luyện của HGB-6h giống của các mô hình khác (giờ trong mùa có đủ 24 h phía sau); chỉ nhãn là f6.
  - Xác suất của AI được tính ở mọi giờ của chuỗi, kể cả tháng 4, để dựng báo động. Báo sai chỉ đếm khi đợt báo bắt đầu trong 1/5–31/10 (m14_3 D5).
- **D6. Mô hình.**
  - HGB, LR fit trên DataFrame, nên `feature_names_in_` có sẵn.
  - Dòng có f = 1 vẫn được nhân đôi, mẫu y = 0 có trọng số 0.
  - LR nhận trọng số qua `logisticregression__sample_weight`.
  - **GRU:**
    - trạng thái ẩn cuối → Linear(32, 1) → sigmoid;
    - loss = Σ w·BCE / Σ w, p kẹp trong [1e−7, 1 − 1e−7];
    - 10 % dòng f = 0 rút bằng `rng(s)`, thứ tự batch bằng `torch.Generator(s)`;
    - chạy trên CUDA; kết quả có thể lệch nhỏ giữa các lần chạy vì GPU không tất định.
  - CPU fit trước, GPU sau (bộ nhớ máy).

## Báo động, chọn τ, chấm (plan mục 4–5)

- **D7. Chấm.**
  - Mỗi giờ k, điểm số tại ô 6k + 5 là p − τ; báo động là `hold_alarm(score, 0)`.
  - **SELECT:** chấm cả 60 τ của 8 mô hình (HGB, LR, GRU, HGB-60R, HGB-6h, 3 LOSO) trên chuỗi đo. Các bộ báo của lưới chỉ giữ số phát hiện, báo sai, số đợt và số ngày theo ô. WSR được chấm đầy đủ ở cả hai chế độ; G1 kiểm lưới cho cùng báo sai với phần chấm đầy đủ.
  - Sau khi ghi `m14_5_selected.json`, lần chạy SELECT của cấu hình chính (TT 2017) được chấm lại với τ đã chọn, cho bảng 4 đợt và hình.
  - **EVAL:** WSR và τ chính, τ phụ của mỗi mô hình trên chuỗi đo; HGB (τ chính, τ phụ) và WSR trên chuỗi không nhiễu.
  - "Trung bình phát hiện qua ô" lấy trên các ô SELECT có ≥ 1 đợt.
  - FA_WSR của LOSO là trung vị báo sai WSR trên ô SELECT của hai đất huấn luyện (plan mục 4).
- **D8. Bootstrap theo lần chạy.**
  - Tầng theo thứ tự (đất, cột); 6 lần chạy mỗi tầng xếp theo (vị trí, năm).
  - Chỉ số `rng(17).integers(0, 6, (2000, 9, 6))`, dùng chung cho mọi bộ báo và cả hai chế độ.
  - KTC là phân vị 2,5–97,5 của trung vị qua ô.
  - Bootstrap theo ô là `boot` của m14_3 và `paired` của m14_4.
- **D9. Bảng verdict.**
  - **Q14_5b, thứ tự xét:**
    1. `NOT_TRANSFER` nếu có đất có tỷ số < 0,8, hoặc báo sai LOSO > 1,0, hoặc LOSO không có τ;
    2. nếu không, `NOT_ASSESSABLE` nếu có đất mà HGB đầy đủ phát hiện < 0,1 hoặc không có ô EVAL;
    3. còn lại là `TRANSFERS_SOIL`.
  - **PR-AUC:** `average_precision_score` trên dòng giờ của EVAL (nút đo, cùng tập dòng với TRAIN), nhãn f24 > 0. HGB-6h có thêm nhãn f6 > 0. LOSO tính trên dòng của đất giữ ngoài.
  - **Permutation importance:** log-loss mềm (bằng log-loss có trọng số của mục 3) trên dòng SELECT của nút đo, HGB trung bình 5 seed, 5 lần hoán vị nối tiếp từ `rng(17)`.

## Dev, gate, đầu ra (plan mục 7–9)

- **D10. Dev.**
  - Lần chạy TRAIN là lần có nhiều đợt nhất theo `m14_5_train_episodes.csv` (chỉ TRAIN): `TT_ROSETTA3_Ks1_B2p_150_ET0_2012`.
  - Lần chạy SELECT là `DEV_RUN` của m14_3 (MCC 2017, Rosetta Ks × 1, B1). Lần chạy này không có đợt nguy hiểm nào, nên dev chỉ so được báo sai của WSR với m14_4.
  - HGB seed 17 được fit trên dòng dev. Trên lần chạy SELECT, dev chỉ đếm đợt báo, không chấm AI với sự thật.
  - Đầu ra dev ở `results/m14_5/dev/`.
- **D11. Gate.**
  - **G1:**
    - SHA256 32/32 khớp (6 file m14_2, 12 file m14_3, 13 file m14_4, hai file GPM `YenBai_001` theo config); ghi trong log ở `extend`.
    - WSR trùng `m14_4_cell_metrics.csv` trên SELECT (bước `select`) và EVAL (bước `eval`).
    - Dev có thêm `G1_DEV_WSR_RUN`.
  - **G5:** mỗi dòng log có số thứ tự `#NNNNN`, đọc tiếp từ file log giữa các bước, ghi bằng flush và fsync. `m14_5_selected.json` ghi số thứ tự của dòng log ngay trước khi ghi file. Bước `eval` ghi dòng "EVAL feature matrix build start" và so hai số.
  - **G6:** `pytest tests/` chạy ở bước `report`, với `TMP`/`TEMP` trên D: (m14_4 D6).
- **D12. Đầu ra thêm** (ngoài plan mục 9):
  - `m14_5_train_table.parquet` (bảng huấn luyện của manifest, invariant 7) và `m14_5_train_episodes.csv`;
  - `m14_5_selection_grid.csv` (60 τ × mô hình), `m14_5_cell_metrics_select.csv`, `m14_5_select_main_episodes.csv`;
  - `m14_5_eval_table.csv`, `m14_5_main_config_episodes.csv`, `m14_5_fig_stash_{select,eval}.npz`;
  - `m14_5_extend_stdout.txt`.
- **D13. Kiểm đường code trước lần chạy chính thức** (như m14_3 D7, m14_4 D6).
  - Một driver trong scratchpad chạy `train`, `select`, `eval` trên tập nhỏ, ra `results/_m14_5_smoke/` (gitignored, xóa sau khi dùng). Kết quả bỏ đi.
  - Tập nhỏ:
    - TRAIN: 9 lần chạy năm 2012 (một lần mỗi (đất, cột)), 2 seed, GRU 1 epoch;
    - "SELECT": các lần chạy SELECT năm 2023;
    - "EVAL": các lần chạy SELECT năm 2017, 2019, 2021, đổi nhãn thành EVAL.
  - Không đọc năm EVAL nào (2018, 2020, 2022). Mục đích là bắt lỗi code, vì mỗi bước chính thức chỉ chạy một lần.
  - Chạy một lần: `train` 37 s, `select` 307 s (permutation importance 234 s), `eval` 117 s; không lỗi.
  - Trên 17 ô của các lần chạy SELECT 2023, số đợt, số phát hiện và lead trung vị của WSR (cả hai chế độ) trùng `m14_4_episodes.csv`.
  - Đã sửa trước khi kiểm: `grid_table` khi lần chạy không có ô nào có đợt (lỗi gặp ở dev lần 1; dev chạy lại từ thư mục trống). Sau khi kiểm: hình vẽ p của HGB và τ trên trục log riêng.
- **D14. Kết quả trước lần chạy chính thức** (2026-11-23).

  | Bước | Kết quả |
  | --- | --- |
  | `extend` | mưa TT tải ở lần 1; 127 lần chạy HYDRUS `OK` (126 TRAIN + G2), 70 s |
  | G2 | PASS: MCC 2017 Rosetta Ks × 1 B1 trùng `m14_2_hydrus_obs.parquet` (5136 giờ, max \|Δ\| = 0); max \|WatBalR\| 0,014 %; sai số mưa ≤ 5e−12 mm |
  | `count` | 606 đợt nguy hiểm theo ô trong TRAIN (≥ 50), 65 ô, 270 sự kiện mưa riêng biệt (vị trí × ngày) |
  | dev G1 | PASS: báo sai WSR của lần chạy dev trùng `m14_4_false_alarms.csv` (đo 8, không nhiễu 3) |
  | dev G3 | PASS |
  | dev G4 | PASS: 21 tên, không tên cấm; 60 giờ kiểm nhân quả, 0 thay đổi |
  | dev G5 | PASS (số thứ tự 7 < 8) |

  - Số đợt TRAIN theo đất: Rosetta Ks × 1: 274; CP Ks × 10: 301; Rosetta Ks × 10: 31.

## Sau lần chạy chính thức (2026-11-23)

- **D15. Lần chạy và quan sát.**
  - `train` (624 s), `select` (49 phút, trong đó permutation importance 42 phút), `eval` (3,5 phút) và `report` mỗi bước chạy chính thức một lần. Mọi gate PASS; không chạy lại bước nào.
  - Stdout của từng bước được giữ ở `m14_5_{extend,train,select,eval}_stdout.txt`.
  - **Quan sát trên hình:** x̃_20 của nút có thể trôi xuống giá trị âm. Nguyên nhân là `compensate` trừ dồn các bước nhảy ≥ 10 điểm, mà kênh 20 cm có đoạn kẹt ở 100 (`sensor.py`). Đây là định nghĩa x̃ của `detectors.py`, dùng chung cho W1/WS; m14_5 không đổi nó. Các đặc trưng hiệu (`d7`, `d30`, `r3`, `r24`) ít bị ảnh hưởng hơn `x_20`.
