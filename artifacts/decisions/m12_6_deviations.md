# m12_5 deviations

Plan: `artifacts/decisions/m12_5_plan.md` (`814bd03`). File này được ghi ngày 2026-10-20, sau khi viết code và test nhưng trước lần chạy đầu tiên của `run_m12_5_ingestion_replay.py`. Không mục nào được quyết định sau khi xem kết quả m12_5.

## D1. Golden 3h_change: M11.4 có lỗi căn index; cách đọc CSV

Phát hiện khi viết test (chỉ đọc `results/m11_4/`). Trong `m11_4_temporal_features.csv`, chỉ kịch bản S0 có giá trị; S1–S4 toàn NaN ở cả 4 cột. Nguyên nhân: `run_m11_4_correction.py` (dòng 410–424) gán cột của `g_merged`, vốn có RangeIndex mới 0…1007, vào `out`, vốn giữ nhãn dòng gốc. pandas căn theo index nên chỉ S0 (nhãn 0…1007) khớp. Contract M11.6 không sai; lỗi nằm ở code M11.4. Theo R8 của m12_1, bản port không thêm nhánh đặc biệt để tái tạo lỗi này. Golden test vì vậy kiểm hai việc: (a) S0 khớp chính xác, 4 cột × 1008 dòng, không tolerance; (b) ở S1–S4, test xác nhận output M11.4 toàn NaN và giá trị của port bằng phép tính trực tiếp lệch 18 dòng (lưới đều 10 phút). File M11 không sửa vì đã đóng băng.

CSV được đọc với `float_precision="round_trip"`. Bộ đọc C mặc định của pandas có thể lệch 1 ulp, và khi đó S0 lệch tối đa 1,3·10⁻¹⁶. Hai fixture mới là `m11_4_sensor_simulation_roundtrip.parquet` và `m11_4_temporal_features.parquet`, kèm manifest riêng `fixtures_manifest_m12_5.json`. Quan sát: fixture `m11_4_sensor_simulation.parquet` của m12_1 được đọc bằng bộ đọc mặc định nên lệch vài ulp so với CSV. Điều này không ảnh hưởng golden QC/health m12_1 (so cờ, 0 sai khác) và không được sửa.

## D2. Timestamp của feature

Nhãn ô lưới t là đầu ô (R1 của m12_2; G3 cần cùng index), nên giá trị ở nhãn t được đo trong [t, t + sp). Để giữ quy tắc nhân quả (`source_timestamp ≤ prediction_timestamp`), mỗi dòng feature mang `prediction_timestamp = t + sp` và `obs_timestamp` là thời điểm đo thật của gói được chọn. Cửa sổ trailing (t − w, t] và tham chiếu t − 3 h tính trên nhãn ô. Số dòng có `obs_timestamp > prediction_timestamp` được ghi vào `experiment_config.json` (kỳ vọng 0); đây là số mô tả, không phải gate.

## D3. Bảng thêm và thời gian chạy

Thêm `m12_5_feature_coverage.csv`, ghi tỷ lệ NaN và giá trị trung bình của từng cột feature theo node; plan có nhắc tỷ lệ NaN nhưng chưa đặt tên file. `run_pipeline` là một lời gọi, nên thời gian chạy được báo theo pha của script (mã hóa envelope, pipeline, tổng), không theo từng bước của pipeline.

## D4. Đơn vị thời gian

Timestamp trong pipeline dùng độ phân giải micro giây (mặc định của pandas 3; dữ liệu Pukrongta có độ phân giải ms). G2 và G3 so sánh timestamp sau khi đổi về int64 nano giây, nên kết quả không phụ thuộc đơn vị lưu.

## D5. Gateway mô phỏng

Envelope được dựng từ `tb.load_native` của m12_2: giờ `Asia/Bangkok` được đổi sang UTC (D-1 m12_2), dòng sắp theo thời gian. `received_at` ghi theo ISO-8601 với micro giây và `+00:00`. `rssi` và `snr` là null, vì dữ liệu không có. `gateway_id = REPLAY_PUKRONGTA`. Hai node được ingest trong cùng một lời gọi, vì cả hai mang cùng một tag.

## D6. Cách kiểm G5

- SHA256 của `src/iot/quality/thresholds.py` (`66dc6c2b…`) và `config/sensor_schema.yaml` (`24debb8e…`) phải bằng giá trị tại base `049a86b`.
- 151 file `results/m11*/` phải khớp `artifacts/hashes/m12_1_g4_baseline_m11.sha256`.
- Mọi đường dẫn đổi so với base (`git diff --name-only 049a86b` cộng file chưa track) phải nằm trong danh sách cho phép ghi trong script. Danh sách gồm các file m12_5 mới, `lora_parser.py`, README và CLAUDE.md.

## D7. Health

`evaluate_node_health` chạy với `v2_thresholds(contract)`. Bản này chỉ đặt lại khóa `sensor_limits`; `health_failed_duration` = 30 phút giữ nguyên placeholder.

## D8. Nơi chạy

Máy local của Quynh: Windows 11, `.venv`, Python 3.12.7, pandas 3.0.2, numpy 2.4.4, pyarrow 25.0.1, PyYAML 6.0.3. Chi tiết ghi trong `m12_5_environment.json`.

## D9. Airtime

Dùng `lora_airtime_ms` của m12_4 (Semtech SX1276, BW 125 kHz, CR 4/5, preamble 8, header bật, CRC bật, DE = 0) với payload PHY 32 byte, chưa cộng header/MIC LoRaWAN (như D11 m12_4). Airtime báo theo hai tần suất gửi: tần suất gốc của Pukrongta và lưới 10 phút (144 gói/ngày). Đây là số mô tả, không phải năng lượng đo.

## D10. Chữ ký `parse_lora_packet`

Stub cũ nhận một dict và trả tag `PHYSICAL_SENSOR`. Bản mới nhận `(envelope, registry, provenance, transmission)`. Tìm `parse_lora_packet|lora_parser` trên toàn repo thì chỉ thấy các dòng import (`scratch/test_src_imports.py` và bản sao trong `archive/legacy/`) cùng hai script sinh stub (`scratch/create_src_modules.py`, `archive/legacy/create_src_modules.py`). Hai script này vẫn có rủi ro ghi đè `src/` như addendum m12_1 đã nêu; m12_5 không sửa chúng.

## D11. Đổi tên m12_5 → m12_6 (ghi sau lần chạy đầu, trước lần chạy lại)

2026-10-20, theo quyết định của Quynh. Khi merge vào `main` thì phát hiện `origin/main` đã có một milestone m12_5 khác: sim-to-real, plan `dbcd688`, commit sớm hơn plan này. Vì vậy pipeline ingestion được đổi tên thành m12_6. Plan (`814bd03`) và D1–D10 (`8f3864e`) giữ nguyên nội dung, chỉ đổi tên file. Trong hai file đó, mọi tên `m12_5` (tên file, tiền tố, thư mục kết quả, tên script) được hiểu là `m12_6`. Code, test, config, fixture manifest, README và CLAUDE.md được đổi tên theo. Phương pháp, ngưỡng và tham số không đổi. Lần chạy đầu (`428e7f8`, gate PASS, bản sao trong `artifacts/results/m12_5/`) được thay bằng lần chạy lại dưới tên m12_6. Kết quả lần chạy lại phải trùng lần đầu, chỉ khác tên và commit hash. `results/m12_5/` và `reports/m12_5_report.md` ở local, do lần chạy đầu sinh ra, bị xóa để không lẫn với m12_5 sim-to-real. G5 thêm `artifacts/decisions/m12_5_plan.md` của nhánh kia vào danh sách được phép, vì file đó có trên `main` sau khi merge; script m12_6 không đọc file này.
