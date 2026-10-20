# m12_5 plan: pipeline ingestion theo hợp đồng cảm biến v2, chạy replay dữ liệu Pukrongta

Ngày: 2026-10-20. Plan này được commit trước khi viết code m12_5 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_5_deviations.md`, commit trước khi chạy tiếp. Base: nhánh `m12_4` tại `049a86b`. Prototype thử nghiệm; không tuyên bố vận hành. Dữ liệu: `THIRD_PARTY_SENSOR` (Pukrongta et al., CC BY 4.0). Đường LoRa là mô phỏng: đầu ra mang `transmission = SIMULATED_REPLAY`. Plan này cũng là decision record cho việc thay hợp đồng M11.6 sang hợp đồng v2 (`ke_hoach_tong_quan_landslideai.md` §4, §6.1).

Bối cảnh: theo lộ trình M12, 12/10–25/10 là giai đoạn dựng luồng dữ liệu end-to-end theo hợp đồng v2. Ngày 20/10, Quynh xác nhận chưa có linh kiện, nên cổng G-lab (25/10) không đạt. m12_5 làm theo nhánh dự phòng §7: dựng pipeline của handoff M11.6 (`ingestion → validation → QC → health → causal temporal aggregation`) và chạy trên dữ liệu Pukrongta qua một đường LoRa mô phỏng (mã hóa payload rồi giải mã). Khi có node lab, chỉ cần thêm node vào registry và đổi nguồn envelope. m12_5 không đánh giá độ chính xác của QC.

## 1. Hợp đồng v2

- File: `config/sensor_contract_v2.yaml` và `config/iot_node_registry.yaml` (commit cùng plan này). `config/sensor_schema.yaml` (M11) không sửa.
- 13 sensor theo phần cứng thật: `soil_moisture_20cm/40cm/60cm` (`percent_raw`, chưa hiệu chỉnh), `temperature`, `humidity` (DHT22), `rotation_x/y/z`, `acceleration_x/y/z` (MPU6050), `rain_raw`, `vibration_raw` (801S). Bỏ `pressure` và `ground_displacement`; hai sensor này bị từ chối trong mọi luồng không phải `SIMULATED_SENSOR`.
- QC dùng nguyên văn `PLACEHOLDER_UNCALIBRATED`, chỉ đặt khóa theo tên v2 trên một bản deepcopy. Soil dùng profile `soil_moisture`, giá trị nhân 0,01 khi vào QC (R2 m12_2); temperature dùng profile `temperature`. Các sensor còn lại có `qc_profile = null`, tức QC chỉ gắn MISSING hoặc VALID (`MISSING_ONLY`), vì không có ngưỡng placeholder và invariant 6 cấm thêm ngưỡng ngoài milestone hiệu chỉnh. Rotation không dùng profile `tilt`, vì trục Pukrongta nằm trong khoảng ±180° còn profile `tilt` là ±90°.
- Chu kỳ lấy mẫu là tham số, mặc định 10 phút. Timestamp là UTC tuyệt đối của lúc đo: `received_at − obs_age_s` (`NODE_AGE`), hoặc `received_at` khi tuổi mẫu không biết (`GATEWAY_RECEIVE`).
- Provenance cho phép: `PHYSICAL_SENSOR_LAB`, `THIRD_PARTY_SENSOR`, `SIMULATED_SENSOR`. Mỗi lần ingest khai báo đúng một tag. `transmission` ∈ {`RADIO`, `SIMULATED_REPLAY`}.
- Giữ nguyên từ M11.6: 4 trạng thái QC và thứ tự ưu tiên, máy trạng thái health, quy tắc nhân quả, cửa sổ 3 h theo thời gian tuyệt đối.

## 2. Payload v2 và envelope

32 byte, big-endian, dùng được cho cả LoRa P2P và LoRaWAN. Bố cục: version (uint8 = 2), node_code (uint8), seq (uint16, quay vòng), obs_age_s (uint16; 0xFFFF là không biết), 3 độ sâu soil (uint16, ×10), temperature (int16, ×10), humidity (uint16, ×10), rotation x/y/z (int16, ×100), acceleration x/y/z (int16, ×100), rain_raw và vibration_raw (uint16). Giá trị thiếu: 0xFFFF (uint16) hoặc 0x7FFF (int16). Giải mã bằng phép chia số nguyên cho hệ số; phép chia IEEE-754 làm tròn đúng nên kết quả trùng với giá trị đọc từ CSV. Envelope gateway là JSON lines: `gateway_id`, `received_at` (ISO UTC, ms), `rssi`, `snr`, `payload_hex`.

## 3. Code

Hàm thuần trong `src/iot/`, không có I/O ngoài việc đọc YAML:
- `ingestion/payload_v2.py`: encode, decode, `PayloadError`.
- `ingestion/lora_parser.py`: thay stub, giữ tên `parse_lora_packet`.
- `ingestion/contract_v2.py`: load contract và registry, `validate_long_v2`.
- `ingestion/ingest.py`: `ingest_envelopes` và quarantine. Các lý do: `MALFORMED_ENVELOPE`, `BAD_HEX`, `BAD_LENGTH`, `BAD_VERSION`, `UNREGISTERED_NODE`, `DUPLICATE` (cùng node, seq và payload, nhận cách nhau dưới 1 h), `TIMESTAMP_COLLISION`.
- `ingestion/regularize.py`: lưới `[t, t+sp)`, lấy gói cuối trong ô; ô rỗng thành NaN và được QC gắn MISSING.
- `quality/qc_v2.py`: `apply_qc_v2`, gọi `apply_qc` sẵn có.
- `features/causal_features.py`: `change_over` (port C7 của M11.4, khớp đúng t − 3 h) và `trailing` (mean và `n_valid` trên (t − w, t], w ∈ {1 h, 3 h, 24 h}). Chỉ dùng giá trị VALID, áp cho soil ×3, temperature, humidity, rain_raw.
- `pipeline.py`: `run_pipeline`.

Script: `experiments/iot/m12/run_m12_5_ingestion_replay.py`. Mỗi dòng CSV được mã hóa thành một envelope (seq = số thứ tự dòng mod 65536, obs_age_s = 0xFFFF, giờ `Asia/Bangkok` đổi sang UTC như D-1 m12_2), rồi chạy pipeline với chu kỳ 10 phút. Không thêm mất gói. Fixture golden mới: `experiments/iot/m12/build_m12_5_golden_fixtures.py`.

## 4. Gate (PASS khi cả 6 PASS)

- G1 SHA256 `Processed_Node1.csv` và `Processed_Node2.csv` khớp plan m12_2 §1.
- G2 Số envelope = số gói giải mã + số quarantine, và quarantine = 0. 13 cột giải mã trùng CSV (`numeric_equal`, không tolerance); timestamp UTC trùng.
- G3 Lưới 10 phút của pipeline trùng `to_grid` của m12_2 ở cả hai node (index và 13 cột, 0 sai khác NaN-aware).
- G4 `pytest tests/` pass (gồm golden QC/health m12_1 và golden 3h_change mới so với `m11_4_temporal_features.csv`); `scratch/test_src_imports.py` pass.
- G5 Không đổi: `src/iot/quality/thresholds.py`, `config/sensor_schema.yaml`, `results/m11*/` (so với `artifacts/hashes/m12_1_g4_baseline_m11.sha256`). Ngoài file m12_5 mới, chỉ sửa `lora_parser.py`, README, CLAUDE.md.
- G6 Mọi frame đầu ra chỉ có một tag `THIRD_PARTY_SENSOR`, `transmission = SIMULATED_REPLAY`, không có pressure/displacement.

Chỉ mô tả, không phải gate: số cờ QC và trạng thái health, số ô rỗng, tỷ lệ NaN của feature, airtime của payload 32 byte ở SF7/SF10 (hàm của m12_4), thời gian chạy. Số cờ QC với ngưỡng placeholder không phải ước lượng chất lượng dữ liệu.

## 5. Đầu ra

`results/m12_5/` (`m12_5_` + `packets.parquet`, `quarantine.csv`, `grid_long.parquet`, `qc_health.parquet`, `features.parquet`, `roundtrip.csv`, `grid_equivalence.csv`, `stage_counts.csv`, `qc_summary.csv`, `health_summary.csv`, `gate_result.json`, `environment.json`, `experiment_config.json`, `run_log.txt`, `report.md` ≤ 2 trang, `envelopes_{Node1,Node2}.jsonl`). Bản sao: `artifacts/gates/`, `artifacts/results/m12_5/` (file nhỏ), `artifacts/contracts/sensor_contract_v2.yaml`, `reports/m12_5_report.md`.

## 6. Ngoài phạm vi và quan sát

- Ngoài phạm vi: firmware ESP32 và radio thật; adapter TTN/ChirpStack; ingest theo luồng thời gian thực (M16); hiệu chỉnh ngưỡng; precision/recall của QC.
- O1. `src/common/validation/schema_validator.py` và `provenance_categories` trong `config/project.yaml` còn tag cũ `PHYSICAL_SENSOR`. m12_5 không sửa; để dọn ở bước sau.
- O2. Seq trong replay do gateway mô phỏng đặt trên các dòng đã nhận, nên không phản ánh mất gói thật. Mất gói chỉ thấy qua ô rỗng trên lưới.
