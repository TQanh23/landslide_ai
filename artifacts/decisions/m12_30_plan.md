# m12_30 plan: quy tắc STUCK so bằng tuyệt đối, chạy lại lưới m12_28

Ngày: 2026-11-16. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_30_deviations.md` và commit trước khi chạy tiếp. Base: `main` sau khi merge m12_28 (PR #45; cần `run_m12_28_stuck_calibration.py` và `artifacts/results/m12_28/` trên `main`, chưa có thì dừng). Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA. Tên m12_30 vì m12_24–m12_27 giữ cho bài journal và m12_29 giữ cho đánh giá QC có nhãn.

Đây là milestone hiệu chỉnh có đăng ký trước theo invariant 6. `PLACEHOLDER_UNCALIBRATED` **không đổi**, và hành vi mặc định của `check_stuck_sensor` không đổi.

Provenance: như m12_28. Dữ liệu gốc `THIRD_PARTY_SENSOR` (Pukrongta et al., CC BY 4.0); bản sao gây lỗi và nút m15_2 là `SIMULATED_SENSOR`.

## 0. Vì sao có m12_30, và những gì đã thấy trước

m12_28 ra `NOT_CALIBRATED` (R24 0,28–0,39 ở cặp được chọn). Deviation D2 của m12_28: `check_stuck_sensor` kiểm `rolling(W).var() == 0`. Phương sai trượt của pandas để lại dư số 1e−17 đến 1e−13 ở nhiều cửa sổ hằng số, nên 18 791/43 804 cửa sổ hằng số tuyệt đối (43 %) không bị gắn cờ. Tỷ lệ bỏ sót tăng theo W; ví dụ Node1 Soil20cm ở W = 24 h có 610/610 cửa sổ hằng số không bị gắn cờ. Lỗi kẹt gây nhân tạo là hằng số tuyệt đối, nên R của m12_28 bị kéo xuống bởi chính lỗi cài đặt này. Verdict m12_28 nói về quy tắc như đang cài, chưa nói về quy tắc như định nghĩa ("mọi giá trị bằng nhau").

Đã thấy trước khi viết plan:
- toàn bộ report, CSV, deviation D1–D7 của m12_28, gồm FS và R24 của 12 cặp theo phương sai trên mọi tập, và số cửa sổ hằng số tuyệt đối theo node × sensor × W (G5 của m12_28);
- từ dev m12_28 ngày 29/10 (m12_28 D1), theo bằng tuyệt đối, seed 17, Node1 TRAIN, c = 1,0: độ ẩm W 1 h FS 53,7 %, R24 17/17; W 6 h FS 14,9 %, R24 17/17; nhiệt độ W 1 h 35,3 % / 6 trên 6, W 6 h 1,0 % / 6 trên 6;
- A1 của m12_28: theo phương sai, ô WSR bật của m15_2 bị gắn STUCK 56–59 % ở W 1 h, khoảng 1 % ở W 6 h, 0 % từ W 12 h.

**Chưa xem:** bằng tuyệt đối ở W ≠ {1, 6 h}, ở c = 0,5, ở mọi seed khác 17, trên Node1 TEST và trên Node2; A1 theo bằng tuyệt đối.

Kỳ vọng ghi trước (để report đối chiếu, không phải tiêu chí): bằng tuyệt đối gắn cờ nhiều hơn phương sai ở mọi cặp, nên FS và R24 cùng tăng; có thể không cặp nào còn FS ≤ 1 % trên TRAIN.

**Q30:** với quy tắc bằng tuyệt đối, có cặp (W, c) nào đạt tiêu chí của m12_28 ở một hay cả hai chiều không?

## 1. Quy tắc (chốt trước)

STUCK tại t nếu, trong cửa sổ (t − W, t]:
- giá trị lớn nhất và nhỏ nhất của các mẫu không NaN bằng nhau (so `==`, không dung sai), tính bằng `rolling(W).max()` và `rolling(W).min()`;
- số mẫu không NaN ≥ max(2, ⌈c · ⌈W / 10 phút⌉⌉), và x(t) không NaN.

Đây là quy tắc mục 2 của m12_28 với "bằng nhau" hiểu đúng chữ. Mọi thứ khác lấy nguyên m12_28: dữ liệu và nhãn (mục 1), lưới W ∈ {1, 2, 3, 6, 12, 24 h} × c ∈ {1,0; 0,5}, lỗi kẹt gây nhân tạo và seed (mục 3, D3), chỉ số FS và R24, chọn trên TRAIN và hai chiều A, B (mục 4), bảng diễn giải `CALIBRATED` / `PARTIAL` / `NOT_CALIBRATED` (mục 5), mô tả (mục 6) và addendum A1–A3. Không thêm cặp, không thêm loại quy tắc, không dùng điều kiện theo mưa.

## 2. Code

- `src/iot/quality/qc_checks.py`: `check_stuck_sensor` thêm hai tham số `min_coverage=1.0` và `method="variance"`. `method="exact"` dùng quy tắc mục 1. Gọi không có tham số mới cho đúng mask cũ từng ô.
- `apply_qc` / `apply_qc_v2`: đọc `stuck_min_coverage` (mặc định 1,0) và `stuck_method` (mặc định `"variance"`) từ dict ngưỡng nếu có.
- `run_pipeline`: thêm `thresholds=None` (None = placeholder như cũ), nếu m12_28 chưa thêm.
- Script `experiments/iot/m12/run_m12_30_stuck_exact.py`: import hàm của `run_m12_28_stuck_calibration.py` (dữ liệu, gây lỗi, chỉ số, chọn, A1, s1, m15_2_rerun), chỉ thay quy tắc STUCK. Không chép lại.
- Sửa `src/` ở trên được làm trước lần chạy, vì G4–G5 cần nó; nó không đổi hành vi mặc định.

## 3. Đầu ra của verdict

Với `CALIBRATED` hoặc `PARTIAL`: chọn cặp cuối như m12_28 mục 5; thêm dict `CALIBRATED_THIRD_PARTY_M12_30` vào `thresholds.py` (`stuck_window`, `stuck_min_coverage`, `stuck_method = "exact"`, `status`; các giá trị khác chép từ placeholder). Chạy stage `s1` và `m15_2` (A2 của m12_28) với dict mới. Hai stage này chưa từng chạy: chạy thử một lần trên dict giả (W 6 h, c 1,0, `exact`) ở dev để kiểm đường code, không xem số.

Với `NOT_CALIBRATED`: giữ phần thêm tham số ở `src/` (mặc định không đổi), không thêm dict.

Nhãn dict: chỉ hợp lệ cho cảm biến điện dung độ phân giải 1 % của bộ Pukrongta.

## 4. Mô tả, không verdict

- Bảng 12 cặp × 6 tập, FS / R24, theo bằng tuyệt đối, đặt cạnh số của m12_28 (phương sai).
- Độ trễ trung vị của lỗi d = 24 h ở cặp được chọn.
- Nhiệt độ: cùng quy trình, chỉ mô tả.
- A1 theo bằng tuyệt đối: tỷ lệ ô WSR bật của m15_2 bị gắn STUCK ở 12 cặp, tính sau khi `m12_30_selected.json` đã ghi.

## 5. Giới hạn (chốt trước)

- Mọi giới hạn của m12_28 mục 7 và addendum A3 vẫn áp dụng.
- Một phần kết quả bằng tuyệt đối đã được thấy ở dev m12_28 (W 1 h và 6 h, seed 17, Node1 TRAIN); plan này không chọn lại lưới hay tiêu chí sau khi thấy, nhưng m12_30 không mù hoàn toàn.
- Với W = 24 h và lỗi d = 24 h, chỉ cửa sổ kết thúc ở ô cuối sự kiện nằm trọn trong lỗi, nên R24 ở W = 24 h bị chặn và độ trễ gần 24 h theo cấu trúc.
- Đổi quy tắc mặc định của pipeline sang `exact` không thuộc m12_30; dict mới là tùy chọn.

## 6. Gate

- G1: SHA256 ba file Pukrongta khớp m12_2 mục 1; đầu vào m12_28 (`m12_28_selected.json`, `m12_28_grid_metrics.csv`) và m15_2 khớp manifest.
- G2: gây lỗi tái lập, và bảng sự kiện trùng `m12_28_events_placed.csv` (cùng seed, cùng hàm).
- G3: cặp của mỗi chiều được ghi trước khi chấm tập đánh giá và trước A1 (thứ tự trong log, fsync).
- G4: quy tắc của script trùng `check_stuck_sensor(..., method="exact", min_coverage=c)` của `src/` ở mọi cặp, cả hai node; và `check_stuck_sensor` gọi mặc định trùng `method="variance"`, `min_coverage=1.0`. Số cửa sổ hằng số tuyệt đối mà quy tắc `exact` không gắn cờ phải bằng 0.
- G5: với `method="variance"`, script tái lập FS và R24 của `m12_28_grid_metrics.csv` ở mọi cặp và tập (sai số ≤ 1e−12).
- G6: `pytest tests/` PASS mà không sửa fixture golden nào (m12_1, m12_6, m13_1, m15_1, m15_2); `PLACEHOLDER_UNCALIBRATED` không đổi; test mới cho `method="exact"` (cửa sổ hằng số có dư số phải bị gắn cờ, cửa sổ có NaN theo c).

## 7. Đầu ra

`results/m12_30/`: `m12_30_grid_metrics.csv`, `m12_30_events_placed.csv`, `m12_30_selected.json`, `m12_30_verdict.json`, `m12_30_m15_2_stuck_on_wsr.csv`; nếu có dict: `m12_30_s1_fusion.csv`, `m12_30_m15_2_rerun.csv`, `m12_30_m15_2_episodes.csv`; `m12_30_gate_result.json`, `m12_30_environment.json`, `m12_30_experiment_config.json`, `m12_30_run_log.txt`; `m12_30_report.md`, tối đa 1 trang, tiếng Việt.

Mirror sang `artifacts/results/m12_30/`, `artifacts/gates/`, `reports/`. Cập nhật dòng M12 trong `README.md` và mục `src/iot/quality` trong `CLAUDE.md`.
