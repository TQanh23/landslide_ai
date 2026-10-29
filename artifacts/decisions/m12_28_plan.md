# m12_28 plan: hiệu chỉnh quy tắc STUCK của QC trên dữ liệu Pukrongta

Ngày: 2026-10-29. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_28_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `89528d2`. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA. Tên m12_28 vì M12 là tầng ingestion/QC; m12_24–m12_27 đã giữ cho phần mở rộng bài journal.

Đây là milestone hiệu chỉnh có đăng ký trước theo invariant 6: là nơi duy nhất được thêm ngưỡng mới cho `stuck_window`. Dict `PLACEHOLDER_UNCALIBRATED` **không đổi** và vẫn là mặc định.

Provenance: dữ liệu gốc là `THIRD_PARTY_SENSOR` (Pukrongta et al., CC BY 4.0); bản sao có lỗi gây nhân tạo là `SIMULATED_SENSOR`, kèm cột `injected` và `fault_type` (như m12_2 D4). Kịch bản S1 của m15_1 là `SIMULATED_SENSOR`.

## 0. Vì sao có m12_28, và những gì đã thấy trước

Quy tắc STUCK hiện tại (`check_stuck_sensor`): phương sai bằng 0 trong cửa sổ 60 phút, cửa sổ phải đủ mẫu. Cảm biến độ ẩm và nhiệt độ của Pukrongta ghi số nguyên (1 %, 1 °C). Khi đất ổn định trong một giờ, 6 giá trị liên tiếp bằng nhau và bị gắn STUCK, rồi health chuyển sang `FAILED`.

Đã thấy trước khi viết plan:
- m12_6: STUCK chiếm 24–36 % số ô độ ẩm của Node1 (`m12_6_qc_summary.csv`).
- m15_1 D10: 56,5 % số ô của kịch bản S1 là `NODE_DEGRADED`, chủ yếu do STUCK ở kênh 60 cm.
- m12_3 đã dùng cùng dữ liệu, cùng cách chia và cùng seed gây lỗi.

**Chưa xem** phân bố độ dài các đoạn giá trị bằng nhau, và chưa chạy cửa sổ nào khác 60 phút.

**Q28:** có cặp (cửa sổ W, độ phủ c) nào làm STUCK gần như không gắn nhầm trên đoạn sạch mà vẫn bắt được lỗi kẹt dài, và cặp đó có giữ được khi chuyển sang node kia không?

## 1. Dữ liệu và cách chia

- Ba file của m12_2 mục 1, kiểm SHA256 như m12_2.
- Nhãn L1–L4, lưới 10 phút, giả định giờ `Asia/Bangkok`, đổi đơn vị cho QC: lấy nguyên văn m12_2 (R1, R2, D-1). Dùng lại hàm của `run_m12_2_pukrongta_qc_eval.py` (import hoặc chép nguyên văn).
- TRAIN/TEST theo thời gian, đúng mốc trong `artifacts/results/m12_3/m12_3_split.csv`.
- Sensor có verdict: độ ẩm đất (gộp 20/40/60 cm). Nhiệt độ: cùng quy trình, chỉ mô tả.

## 2. Quy tắc ứng viên (chốt trước)

STUCK tại t nếu, trong cửa sổ (t − W, t]:
- mọi giá trị không NaN bằng nhau;
- số mẫu không NaN ≥ c × ⌈W / 10 phút⌉, và ≥ 2.

c = 1,0 đúng là quy tắc hiện tại. c = 0,5 cho phép mất gói trong cửa sổ, vì Node1 mất khoảng 28 % số ô.

Lưới: W ∈ {1, 2, 3, 6, 12, 24 h} × c ∈ {1,0; 0,5}, tức 12 cặp. Cặp (1 h; 1,0) là đối chứng placeholder. Không thêm loại quy tắc nào khác: không dùng điều kiện theo mưa, không dùng điều kiện biên đo. Các nhãn `AMBIGUOUS_100` chỉ được báo mô tả.

`health_failed_duration` và quy tắc STUCK → `FAILED` của `node_health` không đổi.

## 3. Lỗi kẹt gây nhân tạo

- Giữ nguyên giá trị ô đầu trong d ∈ {6, 12, 24, 48 h}.
- Được đặt lên đoạn chỉ gồm ô `CLEAN` hoặc `FAULT_GAP`. Ô NaN trong sự kiện giữ là NaN; khác m12_2, vì với 28 % mất gói thì gần như không có đoạn sạch 24 h liền.
- Mỗi (node, seed, d) là một bản sao riêng (m12_2 D2), tối đa 20 sự kiện, cách nhau ≥ 6 h. Báo số sự kiện đặt được.
- Seed `[17, 29, 41, 53, 67]`; 17 và 29 để chọn, 41, 53, 67 để đánh giá.
- Một sự kiện được phát hiện nếu có ít nhất một ô trong sự kiện bị gắn STUCK. Độ trễ = ô STUCK đầu tiên − đầu sự kiện.

## 4. Chọn và đánh giá (chốt trước)

Chỉ số:
- **FS (gắn nhầm):** số ô `CLEAN` không NaN bị gắn STUCK chia cho số ô `CLEAN` không NaN, trên lưới gốc không gây lỗi.
- **R24:** recall theo sự kiện của lỗi kẹt d = 24 h.

Chọn trên TRAIN của node chọn, seed 17 và 29:
1. Giữ các cặp có FS ≤ 1 %.
2. Trong đó chọn cặp có R24 cao nhất. Hòa thì chọn W nhỏ hơn, rồi c = 1,0.
3. Nếu không cặp nào có FS ≤ 1 % thì ghi `NO_CANDIDATE` cho chiều đó.

Ghi cặp đã chọn ra file **trước khi** chấm phần đánh giá (kiểm bằng thứ tự trong log).

Hai chiều:
- **A:** chọn trên Node1 TRAIN; đánh giá trên Node1 TEST và toàn bộ Node2.
- **B:** chọn trên Node2 TRAIN; đánh giá trên Node2 TEST và toàn bộ Node1.

Chiều đạt khi, trên **cả hai** tập đánh giá của nó, FS ≤ 2 % và R24 ≥ 0,8 (trung bình 3 seed đánh giá).

## 5. Bảng diễn giải (chốt trước, cho độ ẩm đất)

- `CALIBRATED`: cả A và B đạt.
- `PARTIAL`: một chiều đạt.
- `NOT_CALIBRATED`: không chiều nào đạt.

Với `CALIBRATED` hoặc `PARTIAL`:
- Cặp cuối là cặp của chiều đạt.
- Nếu cả hai chiều đạt, lấy cặp có W lớn hơn. Nếu W bằng nhau mà c khác nhau, lấy c = 1,0.
- Cặp cuối được thêm vào `src/iot/quality/thresholds.py` thành dict mới `CALIBRATED_THIRD_PARTY_M12_28`, gồm `stuck_window`, `stuck_min_coverage` và `status`. Các giá trị khác chép nguyên từ placeholder.
- `check_stuck_sensor` thêm tham số `min_coverage`, mặc định 1,0, nên hành vi cũ không đổi.
- `run_pipeline` thêm tham số `thresholds`, mặc định placeholder.

Với `NOT_CALIBRATED`: không sửa `src/`; report ghi lại kết quả.

Nhãn dict: chỉ hợp lệ cho cảm biến điện dung độ phân giải 1 % của bộ Pukrongta. Node lab phải hiệu chỉnh lại.

## 6. Mô tả, không verdict

- FS, R6, R12, R24, R48 và độ trễ trung vị của cả 12 cặp, trên mọi tập.
- Tỷ lệ ô `AMBIGUOUS_100` bị gắn STUCK.
- Tỷ lệ ô `CLEAN` có health `FAILED`.
- Nhiệt độ: cặp được chọn theo cùng quy trình và các chỉ số tương ứng.
- **Kịch bản S1 của m15_1:** nếu có dict mới, chạy lại pipeline, bộ báo và fusion cho 3 nút S1 với dict đó. Báo tỷ lệ `NODE_DEGRADED` và thời lượng mỗi mức so với m15_1. Không đổi gì khác của m15_1.

## 7. Giới hạn (chốt trước)

- Hai node, 12–16 ngày TEST mỗi node, cùng một loại cảm biến. Ngưỡng không chuyển trực tiếp sang node lab.
- Lỗi kẹt thật không có nhãn. Lỗi gây nhân tạo giữ một giá trị, nên trùng với đoạn đất ổn định thật, và recall bị chặn trên bởi việc lỗi phải dài hơn W.
- `CLEAN` nghĩa là không thuộc L1–L4, không có nghĩa là chắc chắn không lỗi. FS là cận trên của tỷ lệ gắn nhầm.
- Cửa sổ dài làm lỗi kẹt bị phát hiện muộn: độ trễ được báo cạnh recall.

## 8. Gate

- G1: SHA256 ba file đầu vào khớp m12_2 mục 1.
- G2: gây lỗi tái lập; hai lần chạy cùng seed cho bảng sự kiện giống hệt (so NaN-aware).
- G3: cặp của mỗi chiều được ghi trước khi chấm tập đánh giá.
- G4: `pytest tests/` PASS, kể cả fixture m12_1, m12_6, m13_1. `PLACEHOLDER_UNCALIBRATED` không đổi (so giá trị trước và sau).
- G5: với c = 1,0, quy tắc của script cho đúng mask của `check_stuck_sensor` hiện tại ở mọi W (so trên lưới gốc của cả hai node).

## 9. Đầu ra

`experiments/iot/m12/run_m12_28_stuck_calibration.py`; `results/m12_28/`:
- `m12_28_grid_metrics.csv` (cặp × chiều × tập × sensor);
- `m12_28_events_placed.csv`, `m12_28_selected.json`, `m12_28_verdict.json`;
- `m12_28_s1_fusion.csv` (nếu có dict mới);
- `m12_28_gate_result.json`, `m12_28_environment.json`, `m12_28_experiment_config.json`, `m12_28_run_log.txt`;
- `m12_28_report.md`, tối đa 1 trang, tiếng Việt.

Mirror sang `artifacts/results/m12_28/`, `artifacts/gates/`, `reports/`.
