# m12_1 plan: port QC/health M11.6 vào src/iot/ kèm pytest

Ngày: 2026-10-01. Plan này được commit trước khi viết code port và không được sửa sau khi commit. Mọi deviation ghi vào `artifacts/decisions/m12_1_deviations.md` (D1, D2, ...), commit và push trước khi chạy tiếp. Prototype thử nghiệm; không có tuyên bố vận hành. Dữ liệu dùng trong task: `SIMULATED_SENSOR`.

## Quy tắc

R1. Nguồn chuẩn: logic QC và sensor-health của phiên bản M11 cuối cùng đã qua
    audit (dòng audit → correction → re-audit kết thúc ở M11.6). Không lấy
    thuật toán từ các stub hiện có trong src/iot/.
R2. Tên 4 trạng thái QC, thứ tự ưu tiên, các trạng thái health và chuyển trạng
    thái lấy từ code M11 và các contract trong results/m11_6/
    (*_contract.json, m11_6_sensor_interface_schema.json). Nếu code và contract
    mâu thuẫn: DỪNG, báo cáo, không tự chọn.
R3. Mọi cửa sổ và ngưỡng liên quan đến thời gian (cửa sổ 3 giờ, độ dài STUCK,
    khoảng trống MISSING) biểu diễn bằng thời lượng (pd.Timedelta), không bằng
    số mẫu. Chu kỳ lấy mẫu là tham số (sampling_period), không hard-code 10 phút.
    Nếu M11 định nghĩa một quy tắc bằng số mẫu: quy đổi sang thời lượng tại
    chu kỳ 10 phút sao cho kết quả ở 10 phút giữ nguyên, ghi thành deviation.
R4. Giá trị ngưỡng giữ nguyên như M11, đặt trong một hằng/dict duy nhất có nhãn
    PLACEHOLDER_UNCALIBRATED (sẽ hiệu chỉnh từ số đo lab ở bước sau).
    Không sửa giá trị ngưỡng nào.
R5. Missing không bao giờ được impute; giữ NaN, gắn cờ theo trạng thái QC M11.
    Mọi phép so sánh số dùng so sánh NaN-aware.
R6. Mỗi bản ghi mang tag provenance. Hàm QC/health từ chối (raise) đầu vào trộn
    nhiều tag trong cùng một luồng.
R7. Golden equivalence (gate chính): chạy bản port trên đúng các luồng đầu vào
    mô phỏng mà M11 đã dùng (lấy từ results/m11*/), so với các cột QC flag và
    health state M11 đã ghi lại. Điều kiện PASS: 0 sai khác trên mọi hàng,
    so sánh chính xác cho cột phân loại; cột số so bằng
    np.array_equal(..., equal_nan=True). Không dùng tolerance. Nếu cần
    tolerance: ghi deviation kèm lý do trước khi áp dụng.
R8. Nếu golden equivalence FAIL: điều tra nguyên nhân và sửa port tối đa MỘT
    vòng. Không được thêm nhánh đặc biệt chỉ để khớp dữ liệu. Nếu sau một vòng
    vẫn FAIL: dừng, ghi gate FAIL và báo cáo từng loại sai khác (cột, kịch bản,
    số hàng, ví dụ 5 hàng đầu).
R9. Gate:
    G1 golden equivalence ở 10 phút: 0 sai khác (R7).
    G2 pytest: toàn bộ test pass.
    G3 scratch/test_src_imports.py vẫn pass.
    G4 SHA256 của mọi file trong results/m11*/ giống hệt trước và sau task.
    PASS khi cả 4 PASS.

## Kết quả bước 1

Kiểm kê chỉ đọc; không script nào trong `experiments/iot/m11/` được chạy hay sửa.

### 1.1 Nguồn port (logic QC/health phiên bản cuối)

| File | SHA256 | Dải dòng | Vai trò |
|---|---|---|---|
| `experiments/iot/m11/run_m11_4_correction.py` | `d5baa56197ac0f1a32954c5afcea1f505955ca355b2f7fc9a2abe5935e0998be` | QC: 218–288 (contract 218–237, vòng QC 251–287); health: 341–382 (contract 341–351, vòng health 354–382) | **Nguồn port.** Bản correction cuối; sinh ra các output QC/health đã ghi lại. |
| `experiments/iot/m11/run_m11_5_audit.py` | `cc321a682b4c445b8ef3ba0d703016b375ab4f1dc7e9a005af75a15514c86a36` | `evaluate_qc` 24–62, `evaluate_health` 64–94 | Re-audit; tái cài đặt QC/health giống hệt M11.4 từng dòng logic. |
| `experiments/iot/m11/run_m11_5_1_audit.py` | (không dùng làm nguồn) | `evaluate_qc` 50–83 | Giống hệt M11.4. |
| `experiments/iot/m11/run_m11_5_2_audit.py` | `4efe65ca140da03cc195dac9707f87106bdee2c83fc2f0b43ccab9c569235b35` | `evaluate_qc` 159–192 | Giống hệt M11.4; chỉ sửa phép so sánh (NaN-aware), không sửa QC. |
| `experiments/iot/m11/run_m11_6_closure.py` | – | 67–83 | Chỉ ghi contract, không có logic QC/health. |

Kết luận đã xác minh: logic QC/health không đổi từ M11.4 đến M11.6; nguồn port là `run_m11_4_correction.py`.

Logic M11.4 (tóm tắt, theo từng sensor, nhóm theo `scenario_id`):
- MISSING/`MISSING_VALUE`: `raw_value` là NaN.
- OUTLIER/`RANGE_OUTLIER`: `v < min` hoặc `v > max` (nghiêm ngặt), không áp cho MISSING.
- OUTLIER/`ROC_OUTLIER`: `|diff()| > max_roc` với `diff()` so với **hàng liền trước** trong scenario (NaN nếu hàng trước NaN → không gắn), không áp cho MISSING; ghi đè reason RANGE_OUTLIER nếu cả hai.
- STUCK/`STUCK_VARIANCE`: `rolling(6, min_periods=6).var() == 0` và giá trị không NaN, không áp cho MISSING/OUTLIER. NaN trong cửa sổ → không đủ 6 mẫu → không STUCK.
- Health theo (scenario, sensor), bộ đếm `consec_bad`: VALID → 0, VALID; MISSING/OUTLIER → +1, DEGRADED nếu <3 ngược lại FAILED; STUCK → +3, FAILED; trạng thái khác → VALID (không reset bộ đếm; không thể xảy ra với 4 trạng thái).

### 1.2 Đối chiếu code với contract M11.6 (R2)

`m11_6_qc_contract.json`: 4 trạng thái VALID/MISSING/OUTLIER/STUCK, reason NONE/MISSING_VALUE/RANGE_OUTLIER/ROC_OUTLIER/STUCK_VARIANCE, ưu tiên `MISSING > OUTLIER > STUCK > VALID`, ngưỡng theo sensor — **khớp code**. `m11_6_sensor_health_contract.json`: VALID/DEGRADED/FAILED và 5 chuyển trạng thái — **khớp code** (code không bao giờ sinh FAILED → DEGRADED; contract cũng không liệt kê). `m11_6_sensor_interface_schema.json`: 5 sensor, 10 phút, MISSING được giữ và gắn cờ — khớp. **Không có mâu thuẫn code–contract M11.6 → không DỪNG.**

Quan sát (không phải mâu thuẫn với contract M11.6, ghi để minh bạch):
- O1. `results/m11_4/m11_4_qc_contract.json` mô tả ROC là "difference from previous **valid** timestamp", còn code dùng hàng liền trước (`diff()`). Contract M11.6 không định nghĩa ngữ nghĩa ROC. Trên dữ liệu golden hai cách cho kết quả giống nhau (đã kiểm: 0 hàng khác). Port theo code.
- O2. Schema M11.6 ghi đơn vị pressure là kPa, nhưng ngưỡng 800–1100 là thang hPa. Chỉ là metadata; QC không dùng đơn vị. Không sửa.
- O3. `config/sensor_schema.yaml` có ngưỡng khác (vd. temperature min −20) và tên sensor khác; không phải nguồn theo R2.
- O4. QC/health M11 **không có cửa sổ 3 giờ** và **không có quy tắc khoảng trống MISSING** (MISSING = giá trị NaN trong một hàng có mặt; không phát hiện hàng vắng). Cửa sổ 3 giờ của M11 nằm ở feature `3h_change` (M11.4 C7, đã dùng `pd.Timedelta(hours=3)`), thuộc temporal features, ngoài phạm vi QC/health.

### 1.3 Luồng đầu vào mô phỏng và output golden

| File | Hàng | Cột | SHA256 |
|---|---|---|---|
| `results/m11_4/m11_4_sensor_simulation.csv` (đầu vào, sau nhiễu S0 σ=0.001) | 5040 | 14: node_id, timestamp, latitude, longitude, soil_moisture, temperature, pressure, tilt, ground_displacement, rainfall_mm, data_source, sensor_status, quality_flag, scenario_id | `2e911e73212c2d0dbb4edfc5b971b7c31614421a64e0eab76e8a2e66e6816dc7` |
| `results/m11_4/m11_4_quality_control.csv` (output QC) | 25200 | scenario_id, timestamp, sensor, raw_value, quality_flag, quality_reason | `5834131cbd89db56fe66c71348f3d3b5d251a2130a95ac39c8716ce79deb915c` |
| `results/m11_4/m11_4_sensor_health.csv` (output health) | 25200 | scenario_id, timestamp, sensor, health_state | `9e9deba02da562a1de9d37473a8dd62a4b95e7e4ff85f2bc3411843f0009695e` |

Đặc điểm: 5 kịch bản S0–S4, mỗi kịch bản 1008 mẫu liên tục, bước đều 10 phút, không trùng thời gian; 1 node (`NODE_001`), `data_source = SIMULATED`, không có cột provenance. NaN: 13 (temperature, S0). Health golden: VALID 22785, FAILED 2405, DEGRADED 10. Chuyển trạng thái quan sát được: VALID→DEGRADED 5, VALID→FAILED 5, DEGRADED→FAILED 3, DEGRADED→VALID 2, FAILED→VALID 5. M11.5–M11.5.2 tính lại QC trong bộ nhớ nhưng không ghi output QC/health; output duy nhất của logic cuối là của M11.4 (M11.5 so health với `m11_4_sensor_health.csv`).

### 1.4 Nội dung hiện tại của src/iot/ và chỗ import

`src/iot/{ingestion/lora_parser.py, preprocessing/sensor_cleaning.py, quality/qc_checks.py, health/node_health.py, simulator/node_simulator.py}`, đều là stub ≤ 19 dòng. Stub QC: `check_stuck_sensor(series, threshold_stdev=1e-4)` (std < 1e-4, ≥10 mẫu). Stub health: `evaluate_node_health(last_packet_age_minutes, battery_volts)` (OFFLINE/LOW_BATTERY/HEALTHY). Cả hai không theo M11 (R1: không dùng).
Chỗ import: `scratch/test_src_imports.py` dòng 39–40 (chỉ import, **không kiểm hành vi** của hai stub này); bản sao `archive/legacy/test_src_imports.py`; generator `scratch/create_src_modules.py`, `archive/legacy/create_src_modules.py` (chứa văn bản stub, không import). Thư mục tương ứng đã có: `src/iot/quality/` và `src/iot/health/` → port đặt ở đó. Chưa có `tests/`. pytest chưa cài trong `.venv`.

### 1.5 Quy tắc M11 đang tính theo số mẫu (R3)

1. STUCK: cửa sổ 6 quan sát (`rolling(6, min_periods=6)`).
2. ROC: hiệu giữa hai hàng liền kề, ngưỡng `max_roc` ngầm hiểu là trên một bước 10 phút.
3. Health: "3 lần liên tiếp" MISSING/OUTLIER → FAILED; STUCK cộng 3 vào bộ đếm.

Mỗi quy tắc sẽ được quy đổi sang thời lượng và ghi thành deviation trước khi viết code.

### 1.6 Baseline G4

Toàn bộ `results/m11*/` (9 thư mục: m11, m11_1 … m11_6): 151 file. Danh sách SHA256 từng file: `artifacts/hashes/m12_1_g4_baseline_m11.sha256` (SHA256 của chính file danh sách: `5c06e6a645c2787cf63a53a72bbce0c399b1cdc62a587b5343f5c16cf9be4435`).
