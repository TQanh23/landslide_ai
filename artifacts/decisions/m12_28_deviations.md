# m12_28 deviations

Plan: `artifacts/decisions/m12_28_plan.md` (`6a3ce7d`) và addendum `m12_28_plan_addendum.md` (`db96a7f`). Base: `main` tại `ba064d4` (có m15_2, `9353108`). Ghi 2026-11-16, sau khi chạy dev và trước lần chạy chính thức. D1–D7 do agent ghi, chưa qua duyệt. Không đổi lưới 12 cặp, tiêu chí chọn, bảng diễn giải, gate hay `PLACEHOLDER_UNCALIBRATED`. Prototype thử nghiệm, không tuyên bố vận hành.

## D1. Bản nháp có từ trước addendum (addendum A5)

- **Bản nháp:** `run_m12_28_stuck_calibration.py`, viết ngày 2026-10-29 trong một phiên Claude Code, chưa commit (base lúc đó `a2fb4a7`).
- **Những lần đã chạy** (đều chỉ trên Node1 TRAIN, seed 17, W ∈ {1, 6 h}, đúng phạm vi dev):
  - `--stage dev` lần 1: G5 FAIL, 1.059/14.104 ô lệch. Quy tắc lúc đó tính "bằng nhau tuyệt đối" (max = min), còn `check_stuck_sensor` tính phương sai bằng 0. Mọi ô lệch đều theo một chiều: cửa sổ bằng nhau tuyệt đối nhưng không bị `check_stuck_sensor` gắn cờ (D2).
  - Sửa quy tắc sang phương sai bằng 0 trên đơn vị QC (D2), rồi chạy `--stage dev` lần 2: G1, G2, G3, G5 PASS.
  - Hai đoạn kiểm tay: tìm ô lệch của G5, và so hai cách tính.
- **Chỉ số đã xem** (seed 17, Node1 TRAIN):
  - số sự kiện đặt được: d = 6, 12, 24, 48 h có 63, 43, 23, 11 sự kiện;
  - cặp chọn ở dev: độ ẩm `NO_CANDIDATE` (W 1, 6 h); nhiệt độ (6 h; 1,0);
  - FS / R24, c = 1,0, tính theo phương sai bằng 0: độ ẩm 39,1 % / 15 trên 17 sự kiện (W 1 h), 5,1 % / 15 trên 17 (W 6 h); nhiệt độ 32,2 % / 6 trên 6, 0 % / 1 trên 6;
  - tính theo bằng nhau tuyệt đối: độ ẩm 53,7 % / 17 trên 17 và 14,9 % / 17 trên 17; nhiệt độ 35,3 % / 6 trên 6 và 1,0 % / 6 trên 6.
- **Chưa đụng tới:** chưa chấm TEST, chưa đụng Node2 (dev lọc lấy Node1 TRAIN trước mọi phép tính), chưa sửa `src/`, chưa ghi deviation. Phiên đó dừng để hỏi cách hiểu "bằng nhau" (D2).
- **Lần dev sau addendum** (2026-11-16): code thêm A1 và A2. Chạy dev 1 lần: G1, G2, G3, G5 PASS, và 12 phép kiểm nhất quán của A1 (D5) PASS. A1 chạy trên các cặp dev chỉ để kiểm đường code; tỷ lệ A1 không được in ra hay xem.

## D2. "Mọi giá trị không NaN bằng nhau" được tính như `check_stuck_sensor`

- **Mâu thuẫn trong plan:**
  - Mục 2 viết "bằng nhau".
  - G5 đòi quy tắc với c = 1,0 cho đúng mask của `check_stuck_sensor`.
  - Mục 5 chỉ thêm `min_coverage` vào `src/`.
  - `check_stuck_sensor` lại kiểm `rolling(W).var() == 0`, và phương sai trượt theo thời gian của pandas để lại dư số 1e−17 đến 1e−13 ở nhiều cửa sổ hằng số. Ở dev, 1.059/4.765 cửa sổ hằng số tuyệt đối (22 %) không bị gắn cờ.
- **Cách làm:** quy tắc của script là phương sai (ddof = 1) trong (t − W, t] bằng đúng 0, với số mẫu không NaN ≥ max(2, ⌈c · ⌈W / 10 phút⌉⌉), và x(t) không NaN. Quy tắc chạy trên đơn vị QC (độ ẩm × 0,01, m12_2 R2). Cặp được hiệu chỉnh vì vậy đúng là `check_stuck_sensor(..., min_coverage=c)` của `src/`. G5 giữ đúng như plan viết.
- **Báo kèm:** trong `m12_28_gate_result.json`, G5 có cột `n_exact_equal_not_flagged_float_residue` cho cả hai node, mọi W.
- **Hệ quả:** FS và R ở mọi cặp mang theo hiệu ứng dư số, nên R thấp hơn so với quy tắc bằng tuyệt đối. Ví dụ ở dev, nhiệt độ W 6 h có R24 = 1/6 thay vì 6/6. Sửa dư số sẽ đổi hành vi của placeholder và phải làm lại fixture golden m12_1/m12_6/m13_1, nên đó là việc của một milestone khác.
- **Ai quyết:** phiên 2026-10-29 đã nêu 3 hướng cho Quynh. Prompt chạy m12_28 ngày 2026-11-16 chốt G5 và phần sửa `src/` đúng như plan, tức là hướng "hiệu chỉnh đúng cách `check_stuck_sensor` đang tính".

## D3. Gây lỗi kẹt: những chỗ plan mục 3 chưa nói

- Trong mỗi bản sao (node, seed, d), mỗi sensor được gây lỗi độc lập (m12_2 D2). Mỗi sensor có tối đa 20 sự kiện, hai sự kiện cùng sensor cách nhau ≥ 6 h (36 ô).
- Sự kiện dài L = d / 10 phút ô. Ô đầu phải là `CLEAN` và không NaN, để có giá trị mà giữ. Các ô còn lại là `CLEAN` hoặc `FAULT_GAP`. Ô không NaN nhận giá trị ô đầu, ô NaN giữ NaN.
- Ô đầu được chọn đều (`rng.choice`, `default_rng(seed)`) trong các vị trí hợp lệ còn trống. Lặp đến 20 lần hoặc đến khi hết chỗ.
- **Phần:** `TRAIN` nếu ô cuối ≤ mốc train; `TEST` nếu ô đầu ≥ mốc test; còn lại là `STRADDLE`.
  - Tập chọn dùng sự kiện `TRAIN`.
  - Đánh giá cùng node dùng sự kiện `TEST`.
  - Node kia dùng mọi sự kiện.
- Mốc chia đọc từ `m12_3_split.csv`. Script assert số ô TRAIN, số ô TEST và tổng số ô đúng như file đó.
- Bản sao gây lỗi là `SIMULATED_SENSOR` (m12_2 D4). `m12_28_events_placed.csv` có cột `provenance`.

## D4. Chỉ số: những chỗ plan mục 4, 6 chưa nói

- **FS:** gộp ô của các sensor trong nhóm (độ ẩm: 20/40/60 cm). Quy tắc áp lên cả chuỗi của node rồi mới lọc TRAIN/TEST; cửa sổ chỉ nhìn về quá khứ, nên ô TRAIN không phụ thuộc phần TEST. FS không phụ thuộc seed.
- **R_d:** trung bình qua các seed của (số sự kiện phát hiện / số sự kiện đặt), gộp các sensor của nhóm. Quy tắc chạy trên cả bản sao gây lỗi.
- **Độ trễ:** (ô STUCK đầu tiên trong sự kiện − ô đầu sự kiện), tính bằng giờ. Lấy trung vị gộp qua seed và sensor, chỉ trên các sự kiện được phát hiện.
- **Tỷ lệ ô `CLEAN` có health `FAILED`:**
  - nhãn STUCK lấy từ cặp (W, c); nhãn MISSING/OUTLIER lấy từ QC placeholder;
  - health tính bằng `evaluate_node_health` không đổi;
  - tính trên lưới gốc của cả node.
- **So sánh bằng ở bước chọn và verdict:** so với ngưỡng (1 %, 2 %, 0,8) và so hòa R24 dùng sai số 1e−12.
- **Verdict:** một chiều đạt khi cặp đã chọn của chiều đó đạt ở cả hai tập đánh giá. Chiều `NO_CANDIDATE` thì không đạt.

## D5. A1: STUCK trên các ô WSR bật của m15_2

- **Đầu vào:** `value_60` của `m15_2_fused_timeline.parquet`, quy tắc `wsr`, một vị trí mỗi nút (`value_60` không phụ thuộc vị trí). Giá trị nhân `qc_scale` = 0,01 của contract v2 trước khi áp quy tắc, như `apply_qc_v2`.
- **Cửa sổ đợt:** ts[k] của m14_2 là cuối giờ k, nên ô b có thời điểm t_FS − 10 phút (m14_3 D3). Cửa sổ là [b − 432, b], gồm 433 ô như m15_2. Có thêm một dòng gộp 4 đợt.
- **Phép kiểm** (sai thì dừng):
  - (1 h; 1,0) trùng nhãn `STUCK` của m15_2 ở mọi ô mà QC không gắn MISSING hay OUTLIER;
  - số ô WSR bật trùng `m15_2_wsr_health.csv` (997 và 999) và `m15_2_episode_levels.csv`.
- **"Cặp thấp nhất trong lưới"** của report là cặp có tỷ lệ ô WSR bật bị gắn STUCK thấp nhất, xét riêng từng ca.

## D6. A2 và S1 (chỉ khi `CALIBRATED` hoặc `PARTIAL`)

- `run_pipeline(..., thresholds=<dict gốc>)` chuyển dict sang tên sensor v2 bằng `v2_thresholds(contract, base=dict)`. `None` giữ đúng như cũ.
- **A2:**
  - Gọi các hàm của `run_m15_2_wsr_fusion.py`: `check_inputs`, `wsr_params`, `context`, `case_a`, `case_b`, `pipeline`, `states_and_timeline`, `wsr_health`, `episode_levels`, `q15_2b`.
  - Hàm `pipeline` của script không nhận ngưỡng. Vì vậy, trong lúc chạy, chỉ tên `run_pipeline` trong module đã nạp được gán bằng `functools.partial(run_pipeline, thresholds=...)`. File script không đổi.
  - Lượt placeholder chạy trước và phải trùng `m15_2_wsr_health.csv` và `m15_2_episode_levels.csv`; không trùng thì dừng.
- **S1:**
  - Gọi các hàm của `run_m15_1_fusion.py`: `node_configs`, `m13_1_equal`, `fuse_frame`, `durations`.
  - Vị trí đọc từ `m15_1_node_sites.csv` (như m15_2 D1), không đọc lại raster.
  - Lượt placeholder phải trùng `m15_1_level_durations.csv`.
- **Tỷ lệ `NODE_DEGRADED`:** tính trên mọi (nút, vị trí, ô).

## D7. Sửa `src/` (plan mục 5; chỉ khi `CALIBRATED` hoặc `PARTIAL`)

- `check_stuck_sensor(..., min_coverage=1.0)`: số mẫu cần có = max(2, ⌈c · ⌈W / chu kỳ⌉⌉). Với c = 1,0, kết quả chỉ khác code cũ khi ⌈W / chu kỳ⌉ = 1. Khi đó phương sai của 1 mẫu là NaN, nên mask vẫn không đổi.
- `apply_qc` đọc `thresholds.get("stuck_min_coverage", 1.0)`. `apply_qc_v2` đi qua `apply_qc`, và `v2_thresholds` sao chép sâu nên giữ khóa này.
- `CALIBRATED_THIRD_PARTY_M12_28` là bản sao sâu của placeholder, thay `stuck_window`, thêm `stuck_min_coverage`, `status`, `source` và `valid_for`. Dict placeholder không đổi.

## Sau lần chạy chính thức (2026-11-16)

- Chạy chính thức 1 lần (`eecab98`, 61 s): G1–G5 PASS, Q28 `NOT_CALIBRATED`. Không sửa code hay deviation nào sau khi xem kết quả, không chạy lại.
- Vì verdict là `NOT_CALIBRATED`, các mục D6 (A2, S1) và D7 (sửa `src/`) không được thực hiện: `src/` không đổi, không có `CALIBRATED_THIRD_PARTY_M12_28`, không có `m12_28_s1_fusion.csv`, `m12_28_m15_2_rerun.csv`, `m12_28_m15_2_episodes.csv`. Code của hai stage `s1`, `m15_2` vẫn nằm trong script, chưa từng chạy.
