# m12_6 report: pipeline ingestion theo hợp đồng cảm biến v2, chạy replay dữ liệu Pukrongta

Plan: `artifacts/decisions/m12_6_plan.md` (`814bd03`). Deviations D1–D11: `artifacts/decisions/m12_6_deviations.md` (D1–D10 `8f3864e`, commit trước lần chạy đầu; D11 `85ea35f`). Milestone này được lập và chạy lần đầu dưới tên m12_5, rồi đổi tên thành m12_6 vì trùng với m12_5 sim-to-real trên `main` (D11). Lần chạy lại dưới tên m12_6 (2026-10-20, máy local, 22 s) cho các bảng và parquet trùng lần đầu; gate G1–G6 đều PASS. Đây là prototype thử nghiệm, không có tuyên bố vận hành. Dữ liệu mang tag `THIRD_PARTY_SENSOR` (Pukrongta et al., CC BY 4.0). Đường LoRa là mô phỏng (`transmission = SIMULATED_REPLAY`), và airtime không phải năng lượng đo.

## Kết luận

- **Pipeline của handoff M11.6 chạy end-to-end theo hợp đồng v2:** ingest → validate → lưới 10 phút → QC → health → feature nhân quả.
  - 40.637 envelope cho ra 40.637 gói, không gói nào bị quarantine.
  - 13 cột giải mã trùng CSV gốc, không tolerance (G2).
  - Lưới 10 phút trùng `to_grid` của m12_2, 0 sai khác trên 3.526 + 4.741 ô (G3).
  - Không dòng feature nào có thời điểm đo sau `prediction_timestamp`.
- **Cổng G-lab (25/10) không đạt** vì chưa có linh kiện. m12_6 là nhánh dự phòng của kế hoạch §7. Khi có node lab, chỉ cần thêm node vào `config/iot_node_registry.yaml` với tag `PHYSICAL_SENSOR_LAB` và đổi nguồn envelope; code không phải sửa. Payload v2 có 3 test vector cố định (`tests/fixtures/payload_v2_vectors.json`) để firmware ESP32 đối chiếu.
- **Phát hiện lỗi ở M11.4 (D1):** output 3h_change của M11.4 chỉ có giá trị ở S0. S1–S4 toàn NaN do lỗi căn index (gán cột từ khung có RangeIndex mới). Bản port khớp chính xác S0 và không tái tạo lỗi. File M11 không sửa.
- m12_6 không đánh giá độ chính xác của QC. Số cờ dưới đây là hành vi của ngưỡng placeholder, không phải ước lượng chất lượng dữ liệu.

## Luồng dữ liệu

| | Node1 | Node2 |
|---|---|---|
| Envelope = gói giải mã | 17.410 | 23.227 |
| Ô lưới 10 phút | 3.526 | 4.741 |
| Ô rỗng (không có gói) | 998 (28,3%) | 500 (10,5%) |
| Dòng QC/health (13 sensor) | 45.838 | 61.633 |

Ô rỗng đi vào QC dưới dạng MISSING. Vì vậy tỷ lệ MISSING bằng đúng tỷ lệ ô rỗng ở cả 13 sensor.

## QC và health với ngưỡng placeholder (mô tả)

| Tỷ lệ ô bị gắn STUCK | Soil20 | Soil40 | Soil60 | Temperature |
|---|---|---|---|---|
| Node1 | 36,1% | 33,0% | 24,1% | 20,9% |
| Node2 | 12,0% | 66,8% | 38,2% | 13,7% |

- OUTLIER rất ít: 1–3 ô `ROC_OUTLIER` ở mỗi sensor soil/temperature, và không có `RANGE_OUTLIER`.
- STUCK chiếm phần lớn cờ. Cơ chế: soil và temperature được ghi bằng số nguyên (1 %, 1 °C). Khi đất ổn định trong 1 giờ, 6 giá trị liên tiếp bằng nhau, nên phương sai bằng 0 và quy tắc STUCK placeholder (cửa sổ 60 phút) gắn cờ. Ở độ phân giải này, quy tắc không phân biệt được "kẹt" với "ổn định". Đây là bằng chứng cần hiệu chỉnh `stuck_window` ở milestone hiệu chỉnh (invariant 6); m12_6 không sửa ngưỡng.
- Health:
  - 9 sensor `MISSING_ONLY` chỉ FAILED khi mất gói từ 30 phút trở lên: Node1 992 ô, Node2 492 ô.
  - Ở soil, STUCK đẩy số ô FAILED lên 1.064–3.659.
  - Số lần chuyển trạng thái: Node1 698, Node2 850.
- Hệ quả cho feature: feature chỉ dùng giá trị VALID, nên ô STUCK cũng thành NaN.
  - `soil_moisture_40cm_change_3h` của Node2 NaN ở 88,5% số dòng.
  - Mean 24 h ít NaN hơn (4–39%), vì cửa sổ dài vẫn còn giá trị VALID.

## Payload và airtime (mô tả, D9)

Payload v2 dài 32 byte, airtime 71,9 ms/gói ở SF7 và 452,6 ms/gói ở SF10. Ở lưới 10 phút (144 gói/ngày), airtime là 10,4 s/ngày (SF7) và 65,2 s/ngày (SF10). Ở tần suất gốc của Pukrongta (khoảng 711 gói/ngày, tính trung bình cả các khoảng trống), airtime là 51 s/ngày ở SF7. Các số này chưa cộng khoảng 13 byte header/MIC của LoRaWAN.

## Giới hạn

- Không có phần cứng. Payload được mã hóa từ dữ liệu đã nhận, nên mất gói chỉ là mất gói thật của Pukrongta. `seq` do gateway mô phỏng đặt, không phản ánh mất gói (O2).
- Giờ địa phương giả định là `Asia/Bangkok`. Tuổi mẫu không biết, nên timestamp lấy theo lúc nhận (`GATEWAY_RECEIVE`).
- 9/13 sensor (humidity, rotation, acceleration, rain, vibration) chỉ có QC `MISSING_ONLY`, vì chưa có ngưỡng cho chúng. Ngưỡng của 4 sensor còn lại là `PLACEHOLDER_UNCALIBRATED`.
- Pipeline chạy theo batch, chưa có ingest theo luồng hay adapter TTN/ChirpStack. Không đánh giá precision/recall của QC, cũng không đánh giá cảnh báo sạt lở.
- O1: `src/common/validation/schema_validator.py` và `config/project.yaml` còn tag cũ `PHYSICAL_SENSOR`; để dọn ở bước sau.

## Tệp

Kết quả đầy đủ ở `results/m12_6/`. Bản sao nhỏ ở `artifacts/results/m12_6/`; gate ở `artifacts/gates/m12_6_gate_result.json`; hợp đồng ở `artifacts/contracts/sensor_contract_v2.yaml`. Code nằm ở `src/iot/` (ingestion, quality/qc_v2, features, pipeline) và `experiments/iot/m12/run_m12_6_ingestion_replay.py`. Test ở `tests/iot/` (44 test mới; tổng cộng 100 test pass).
