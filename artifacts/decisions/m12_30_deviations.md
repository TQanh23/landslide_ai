# m12_30 deviations

Plan: `artifacts/decisions/m12_30_plan.md` (`82c569a`). Base: `main` tại `104022f` (đã có m12_28, PR #45). Ghi ngày 2026-11-16, sau khi sửa `src/`, viết test, viết script và chạy dev, trước lần chạy chính thức. D1–D4 do agent ghi, chưa qua duyệt. Lưới, lỗi gây nhân tạo, seed, tiêu chí chọn, bảng diễn giải và `PLACEHOLDER_UNCALIBRATED` không đổi. Prototype thử nghiệm, không tuyên bố vận hành.

## D1. Script dùng lại m12_28 thế nào (plan mục 2)

- **Thay quy tắc:** script import `run_m12_28_stuck_calibration.py` (không sửa file này). Mọi hàm của m12_28 gọi quy tắc qua tên toàn cục `stuck_rule`, nên script gán lại tên đó trong module đã nạp: `exact_rule` cho kết quả chính, quy tắc phương sai gốc chỉ cho G5. `OUT` và `P` của module cũng được đặt thành `results/m12_30` và `m12_30_`, để các hàm ghi file của m12_28 ghi vào đúng chỗ.
- **`exact_rule` viết độc lập với `src/`:** cửa sổ theo vị trí, k = W / 10 phút ô trên lưới đều (sai lưới thì báo lỗi). Quy tắc: max = min (so `==`) của các giá trị không NaN, số giá trị không NaN ≥ max(2, ⌈c · k⌉), và x(t) không NaN. G4 so quy tắc này với `check_stuck_sensor(..., method="exact", min_coverage=c)` (cửa sổ theo thời gian).
- **Phần điều phối viết lại** (`selection_rows`, `evaluation_rows`, `verdict_of`): các vòng chọn, đánh giá và verdict của m12_28 nằm trong thân `main`, không phải hàm. Logic giữ nguyên: mọi chỉ số đi qua `fs_stats`, `event_stats`, `select`, `health_failed_clean`, `placeholder_qflags`, `base_flags`, `gate_g2`, `load_nodes` của m12_28. G5 kiểm rằng với quy tắc phương sai, phần viết lại cho đúng `m12_28_grid_metrics.csv`.
- **A1 viết lại** (`a1_shares`): `a1_stuck_on_wsr` của m12_28 không nhận được quy tắc `exact`, vì phép kiểm ở (1 h; 1,0) đòi mask trùng nhãn `STUCK` (tính theo phương sai) của m15_2. Bản m12_30 giữ nguyên đầu vào, cách cắt cửa sổ và các phạm vi. Hai phép kiểm thay thế:
  - ở (1 h; 1,0), quy tắc `exact` phải gắn cờ mọi ô mà m15_2 gắn `STUCK` (dừng nếu sai);
  - với quy tắc phương sai, `a1_shares` cho đúng số đếm của `m12_28_m15_2_stuck_on_wsr.csv` (một phần của G5).
- **`s1` và `m15_2`** là hàm của m12_28, chưa từng chạy. Hai hàm này import `CALIBRATED_THIRD_PARTY_M12_28` từ `thresholds.py` theo tên. Trong lúc gọi, tên đó trong module `thresholds` (đã nạp vào bộ nhớ) được gán bằng dict m12_30, rồi trả lại như cũ; file `thresholds.py` không đổi vì việc này. Nhãn `CALIBRATED_THIRD_PARTY_M12_28` trong cột `thresholds` của CSV ghi ra được đổi thành tên dict thật, và thêm cột `stuck_method`.

## D2. Sửa `src/` (plan mục 2; làm trước mọi lần chạy)

- `check_stuck_sensor(series, sampling_period, stuck_window=None, min_coverage=1.0, method="variance")`. Số mẫu cần có là max(2, ⌈c · ⌈W / chu kỳ⌉⌉) cho cả hai `method`. Khi gọi mặc định, kết quả chỉ khác code cũ lúc ⌈W / chu kỳ⌉ = 1; khi đó phương sai của 1 mẫu là NaN, nên mask không đổi. `method` ngoài `{"variance", "exact"}` thì báo `ValueError`.
- `apply_qc` đọc `stuck_min_coverage` (mặc định 1,0) và `stuck_method` (mặc định `"variance"`) bằng `thresholds.get`. `apply_qc_v2` không sửa: nó đi qua `apply_qc`, và `v2_thresholds` sao chép sâu nên giữ hai khóa này.
- `run_pipeline(..., thresholds=None)`: dict gốc (khóa theo `qc_profile`, như placeholder) được chuyển qua `v2_thresholds(contract, thresholds)`; `None` cho đúng placeholder như cũ.
- `quality_reason` của ô STUCK vẫn là `STUCK_VARIANCE` ở cả hai `method`. Không thêm lý do mới, để danh sách `QC_REASONS` (contract M11.6) giữ nguyên.
- **Test mới** `tests/iot/test_m12_30_stuck_exact.py` (7 test):
  - mặc định = `variance` = quy tắc M11 ở W 10 phút, 1 h, 6 h;
  - một chuỗi cố định có dư số phương sai 1,5e−16: `variance` bỏ sót, `exact` gắn cờ;
  - `exact` chứa mọi ô của `variance`, và bằng max = min theo vị trí;
  - NaN, `min_coverage`, x(t) NaN, chỉ có 1 mẫu;
  - `method` sai thì báo lỗi;
  - `apply_qc` đọc đúng các khóa;
  - `run_pipeline(thresholds=None)` = placeholder.
- `pytest tests/` cho 237 passed. Không sửa fixture nào.

## D3. Gate: những chỗ plan mục 6 chưa nói

- **G1:**
  - ba file Pukrongta như m12_2;
  - m12_28 không có manifest, nên 4 file trong `artifacts/results/m12_28/` (`selected`, `grid_metrics`, `events_placed`, `m15_2_stuck_on_wsr`) được so với `results/m12_28/` (như m15_2 D2);
  - `m15_2_fused_timeline.parquet`, `m15_2_episode_levels.csv` và `m15_2_wsr_health.csv` so với `m15_2_mirror_manifest.json`.
- **G2:** gây lỗi hai lần cho kết quả giống hệt (`gate_g2` của m12_28). Ở lần chính thức, bảng sự kiện còn phải trùng `m12_28_events_placed.csv`. Ở dev chỉ kiểm tái lập, vì bản sao dev cắt ở Node1 TRAIN nên chỗ đặt sự kiện khác bảng chính thức.
- **G4:** so trên lưới gốc của cả hai node (dev: Node1 TRAIN), 4 sensor, mọi cặp:
  - script = `src` ở `exact`;
  - ở c = 1,0: gọi mặc định = `variance` với `min_coverage` 1,0 = `stuck_rule` của m12_28;
  - số cửa sổ hằng số tuyệt đối (`exact_equal` của m12_28) mà `exact` không gắn cờ phải bằng 0.
  - Báo kèm số cửa sổ mà `variance` không gắn cờ.
- **G5:**
  - lần chính thức: quy tắc phương sai qua script m12_30 phải cho đúng FS, R24 của `m12_28_grid_metrics.csv` (mọi cặp, mọi tập, sai số ≤ 1e−12, cùng vị trí NaN) và số đếm A1 của m12_28. G5 chạy sau khi đã có kết quả `exact`.
  - dev: so với `m12_28_grid_metrics.csv` của một lần chạy `--stage dev` của m12_28, cùng code `eecab98`, ngày 2026-11-16, nằm trong scratch (tham số `--g5-ref`).
- **G6:**
  - `pytest tests/` PASS;
  - `PLACEHOLDER_UNCALIBRATED` không đổi;
  - `git diff main` rỗng trên `tests/fixtures`, script m12_28, `artifacts/results/m12_28`, `m15_1` và `m15_2`.

## D4. Dev (plan Bước 2)

- **Lần 1:** dừng ở G4 trước khi tính chỉ số nào. Phép kiểm lưới đều so khoảng cách index tính bằng micro giây với `GRID` tính bằng nano giây. Đã sửa: so bằng timedelta.
- **Lần 2:** G1, G2, G3, G4, G6 PASS; G5 để `NOT_APPLICABLE`. Sau đó sửa để dev có G5 theo D3.
- **Lần 3:** G1–G6 PASS; G5 lệch tối đa 7,6e−17 (FS) và 5,6e−17 (R24) trên 8 dòng.
- **Đã thấy ở dev** (seed 17, Node1 TRAIN, W ∈ {1, 6 h}, `exact`):
  - cặp chọn: độ ẩm `NO_CANDIDATE`; nhiệt độ (6 h; 1,0), FS 0,99 %, R24 1,0. Điều này khớp với những gì m12_28 D1 đã thấy.
  - G4: 4.765 cửa sổ hằng số, `exact` gắn cờ cả 4.765, `variance` bỏ sót 1.059.
- **Không đụng tới:** TEST, Node2 và A1.
- **Kiểm đường code `s1` và `m15_2`** (`--stage dev_dict`): dict giả (W 6 h, c 1,0, `exact`, `status` `DUMMY_DEV_M12_30`). Mỗi stage chạy 1 lần: `s1` 17 s, `m15_2` 72 s.
  - Lượt placeholder của mỗi stage trùng bảng m15_1 và m15_2 (nếu không thì đã dừng).
  - Stdout bị nuốt; các CSV của lượt dict giả bị xóa mà không đọc.

## D5. Lần chạy chính thức 1: G3 FAIL do độ phân giải đồng hồ (2026-11-16, ghi sau lần chạy)

- **Lần chạy:** `524f703`, 71 s. G1, G2, G4, G5, G6 PASS; G3 FAIL. Theo prompt, khi một gate FAIL thì phải dừng và báo Quynh trước khi chạy lại. Chưa chạy lại, chưa viết report, chưa sửa `src/` theo plan mục 3.
- **Nguyên nhân:** G3 kiểm `t_sel < t_a1` bằng `time.time()`. Hai mốc này được lấy liền nhau và bằng nhau đến từng chữ số (`1794814418.2183063`), vì đồng hồ Windows có độ phân giải khoảng 15,6 ms. `t_sel < t_eval` thì đúng (hơn 0,7 s). Hiện tượng này giống m14_4 D7.
- **Thứ tự thật vẫn đúng:**
  - code chạy tuần tự: `write_text` ghi `m12_30_selected.json` (flush, fsync) xong rồi mới lấy `t_sel`, sau đó mới tới A1;
  - log ghi `SELECTED written` ở dòng 5, `A1 start` ở dòng 6, `evaluation start` ở dòng 8.
- **Đã thấy trong log** (vì log in ra lúc chạy):
  - cặp chọn: A độ ẩm `NO_CANDIDATE`; B độ ẩm (24 h; 1,0);
  - Q30 `PARTIAL`, cặp cuối (24 h; 1,0, `exact`);
  - G5: 144/144 dòng trùng m12_28 (lệch tối đa 1,0e−16), A1 84/84 dòng;
  - G4: 43.804 cửa sổ hằng số, `exact` gắn cờ cả 43.804, `variance` bỏ sót 18.791.
- **Hai hướng để Quynh chọn:**
  1. Giữ lần chạy này như m14_4 D7: ghi G3 là FAIL do đồng hồ, lấy thứ tự trong log làm bằng chứng, rồi làm tiếp plan mục 3.
  2. Sửa G3 cho so theo thứ tự thực thi (một bộ đếm tăng dần, hoặc `time.perf_counter_ns()`), không đổi gì khác, rồi chạy chính thức lần 2. Pipeline tất định (G2, G5), nên kết quả phải trùng lần 1.
- **Quynh chọn hướng 1** (2026-11-16): giữ lần chạy chính thức 1, không chạy lại.

## D6. Kiểm lại G3 theo thứ tự thực thi, không chạy lại (như m14_4 D8)

- **Code:** `mark(name)` của script cấp một số thứ tự tăng dần cho mỗi mốc (`selected_written`, `a1_start`, `evaluation_start`), kèm `perf_counter_ns` và `time.time()` để tham khảo, và ghi `MARK <số> <tên>` vào log. G3 so bằng số thứ tự, không so bằng đồng hồ nữa. Không có thay đổi nào khác.
- **Kiểm tra code:** chạy dev 1 lần (ra scratch) để kiểm đường code của `mark`, G3 PASS. Không chạy lại pipeline chính thức.
- **Áp lên lần chạy chính thức 1** (`--stage recheck_g3`): log được ghi theo đúng thứ tự thực thi, nên số dòng của `SELECTED written`, `A1 start` và `evaluation start` trong `m12_30_run_log.txt` được dùng làm số thứ tự.
- **Ghi kết quả vào `m12_30_gate_result.json`:**
  - G3 giữ `status` gốc FAIL và thêm `status_original_run` (FAIL), cùng `recheck_D6` (trạng thái, số dòng, nguồn);
  - cấp trên cùng thêm `overall_status_original_run` (FAIL) và `overall_status_after_D6`.
  - Không xóa kết quả FAIL gốc. Bản gate gốc trước khi kiểm lại được giữ trong scratch.

## D7. Plan mục 3 sau verdict `PARTIAL` (2026-11-16)

- **Dict mới:** `CALIBRATED_THIRD_PARTY_M12_30` được thêm vào `thresholds.py`; dict cũ không sửa. Nội dung:
  - `stuck_window` 24 h, `stuck_min_coverage` 1,0, `stuck_method` `exact`;
  - `status`, `source` và `valid_for`: dict chỉ có căn cứ từ chiều B (Node2), vì chiều A là `NO_CANDIDATE`; chỉ hợp lệ cho cảm biến điện dung 1 % của Pukrongta;
  - các giá trị còn lại sao chép sâu từ placeholder.
- **Test:** thêm `test_calibrated_m12_30_dict_keys`, kiểm dict có đúng W, c, `method`, các khóa còn lại bằng placeholder, và `apply_qc` đọc đúng các khóa này.
- **Chạy hai stage, mỗi stage 1 lần:**
  - `--stage s1`: lượt placeholder trùng `m15_1_level_durations.csv`;
  - `--stage m15_2`: lượt placeholder trùng `m15_2_wsr_health.csv` và `m15_2_episode_levels.csv`.
  - Nhãn trong cột `thresholds` của CSV đã đổi thành `CALIBRATED_THIRD_PARTY_M12_30` (D1). Dòng in ra màn hình của hàm m12_28 vẫn ghi `M12_28`, vì đó là chuỗi in sẵn trong hàm.
