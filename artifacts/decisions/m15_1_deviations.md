# m15_1 deviations

Plan: `artifacts/decisions/m15_1_plan.md` (`d3313ed`, PR #26). Base: `main` sau merge m13_1, m13_2 và m14_1 (`89528d2`). Prototype thử nghiệm, không tuyên bố vận hành. Đây là kiểm tra kỹ thuật của phần ghép, không đánh giá khả năng cảnh báo.

File này được ghi ngày 2026-10-29, sau khi viết code và chạy dev hai lần, trước lần chạy chính thức. Dev dùng seed riêng và 10 ngày.
- Lần dev 1: G1 FAIL khi tra theo lon/lat (xem D9). G2–G4 PASS.
- Lần dev 2: tra theo x, y; cả 4 gate PASS.

Không ngưỡng, ma trận hay quy tắc ghép nào được đổi sau khi thấy kết quả dev. D1–D12 do agent ghi, chưa qua duyệt.

## Bản đồ (plan mục 1–2)

- **D1. Kiểm SHA256 theo tên file.** `lsa2_8_artifact_manifest.csv` ghi đường dẫn `results/lsa2_8/...`, nhưng bản dùng được (cả trên cloud) là bản mirror trong `artifacts/results/lsa2_8/`.
  - `SpatialLayer.from_tif` so SHA256 của file đọc với dòng manifest cùng tên file. Không khớp thì báo `ValueError` và script dừng.
  - Kết quả: hai tif khớp manifest (`21384092…` và `d9960fbd…`). Không file lsa2_x nào bị ghi.
- **D11. Thư viện PROJ.** Máy Windows có `PROJ_LIB` của PostGIS (`proj.db` cũ), làm `rasterio` không đọc được EPSG.
  - `spatial_lookup.py` đặt `PROJ_LIB`/`PROJ_DATA` về `proj_data` đi kèm `rasterio`, nếu thư mục đó có; cách này giống lsa2_4.
  - CRS vẫn đọc từ file (EPSG:32648), không viết cứng.

## Node và lớp thời gian (plan mục 1–3)

- **D2. Mỗi node đặt ở cả ba vị trí.** Plan G3 so "cùng một chuỗi node" giữa ba lớp không gian. Vì vậy mỗi node S1 được ghép ở cả ba vị trí, thành 3 × 3 = 9 chuỗi.
  - `m15_1_fused_timeline.parquet` có `node_id`, `site_id`, `timestamp` và `level`.
  - Bảng thời lượng báo theo vị trí, cộng qua 3 node, và theo từng node.
- **D3. Đầu vào bộ báo.** W1 và W3 (`src/temporal/warning/detectors.py`) chạy trên giá trị sau pipeline m12_6 (giải mã payload v2) của `soil_moisture_60cm` và `rotation_x`, trên toàn cửa sổ kịch bản.
  - Ô không có dòng pipeline là NaN.
  - Ngưỡng lấy từ `config/simulator_v1.yaml`, `thresholds.per_site.YenBai_001`: W1 ρ = 10, W3 τ = 0,4. Đây là kết quả chọn trên VAL của m12_14, không chọn lại.
- **D4. Health và MISSING.**
  - **`health_ok`** đúng khi cả hai kênh (60 cm và nghiêng) có giá trị (không NaN) và `health_state` = `VALID`. `health_state` lấy từ `qc_health` của `run_pipeline` (`evaluate_node_health`), không tính lại.
  - **MISSING:** ô không có dòng pipeline được ghi `MISSING`. Trường hợp này gồm cả các ô sau khi node phá hủy trong mô phỏng, nếu có.
  - **Lớp thời gian:** `UNKNOWN` nếu không `health_ok`. Ngược lại là `High` nếu W3 bật, `Medium` nếu W1 bật, còn lại `Low`.
  - **Giữ báo:** W1 và W3 giữ quyết định hợp lệ cuối, theo quy tắc của bộ báo m13_1. Trong ô health xấu, mức ghép vẫn là `NODE_DEGRADED`.
- **D8. Seed.**
  - **Dev:** seed 15524–15526 (base 15500, i 24–26, cùng i với S1), 10 ngày từ 15/6/2017. Các seed này được kiểm không trùng `used_seeds()` của m13_1, seed m13_1, m13_2 (12024–12099, 12524–12531) và probe.
  - **Chính thức:** đúng 3 node S1 (seed 9974–9976, 60 ngày). Script kiểm chuỗi 60 cm, nghiêng và `lost` khớp từng giá trị với `m13_1_scenario_S1_nodes.parquet`; không khớp thì dừng.
- **D10. Health bị chi phối bởi `STUCK` ở kênh 60 cm.** Ở dev, chỉ 28–46 % số ô có `health_ok` (`m15_1_node_health_summary.csv`).
  - **Nguyên nhân:** simulator cho số đo độ ẩm nguyên. Kênh 60 cm thay đổi chậm, nên giữ nguyên giá trị ≥ 60 phút. QC m12_6 gắn `STUCK` (`stuck_window` 60 phút, `PLACEHOLDER_UNCALIBRATED`).
  - **Hệ quả:** theo `evaluate_node_health`, `STUCK` làm cả đoạn hỏng thành `FAILED`, kể cả các ô MISSING nối tiếp.
  - **Không sửa:** theo plan, các ô này là `NODE_DEGRADED`. `src/iot/` và ngưỡng QC không được sửa, nên quy tắc giữ nguyên và report ghi đây là một kết quả.
  - Bảng `m15_1_node_health_summary.csv` là đầu ra thêm.

## Ghép (plan mục 1–2)

- **D5. `fuse()`.**
  - **Bảng:** `DECISION_TABLE` là dict của cả 64 tổ hợp (4 lớp không gian × 4 lớp thời gian × W3 × health). Nó được sinh từ bốn bước theo thứ tự:
    1. health xấu hoặc lớp thời gian `UNKNOWN` → `NODE_DEGRADED`;
    2. lớp không gian `UNKNOWN` → `SPATIAL_UNKNOWN`;
    3. ma trận 3 × 3;
    4. W3 bật → tối thiểu `WARNING`.
  - **Test:** so bảng với một bảng khác viết tay, độc lập với bảng trên.
  - **Thứ tự mức:** `NORMAL < ADVISORY < WATCH < WARNING < DANGER`. `NODE_DEGRADED` và `SPATIAL_UNKNOWN` không nằm trong thứ tự này.
  - **Cờ:** `OUTSIDE_TRAINING_DOMAIN` là một cột cờ, không phải một mức.
  - **Hàm cũ:** `fuse_spatial_temporal` giữ nguyên, kể cả `VeryHigh`, chỉ để smoke test dùng.
- **D6. `config/warning_config.yaml`.**
  - Mô tả đổi thành "LSA v2, lsa2_8 classes"; bỏ `VeryHigh` khỏi ma trận.
  - Mọi `action` được thay bằng "Hiển thị mức X trên dashboard thử nghiệm". Bị bỏ: "Trigger sirens", "evacuation", "emergency response teams", "notify local observers", "Increased sampling rate".
  - Thêm `NODE_DEGRADED` (màu `#7F8C8D`) và `SPATIAL_UNKNOWN` (`#BDC3C7`), với `level: null`.
  - Ghi thêm định nghĩa lớp và thứ tự quy tắc; thêm `m15_1_rule` cho W3.
  - Năm màu cũ giữ nguyên. `physical_anomaly_overrides` giữ nguyên số.
  - Plan mục 2 nói "ghi thay đổi vào deviation và plan". Plan không được sửa sau khi commit, nên chỉ ghi ở đây.
  - `warning_config.yaml` không được code nào đọc ngoài test G2 và hình. `fuse()` không đọc file này; test kiểm hai bên khớp nhau.
- **D7. Chọn vị trí.**
  - **Quy tắc:** với mỗi lớp 1, 2, 3, chọn pixel có lớp đó và `outside_domain` = 0 mà tâm gần điểm GPM `YenBai_001` (104,08 E; 21,81 N, từ `scenarios.yaml`) nhất. Khoảng cách là Euclid trong CRS của raster; hòa thì lấy (row, col) nhỏ hơn.
  - **Kết quả:** ba vị trí cách điểm GPM 14 m, 38 m và 230 m. Cả ba nhận cùng chuỗi mưa GPM, nên khác nhau chỉ ở lớp không gian, đúng như G3 cần.

## Gate (plan mục 3)

- **D9. G1 tra theo x, y lưu sẵn của điểm dương.**
  - **Vì sao:** lsa2_8 lấy pixel của điểm dương bằng `floor` trên cột `x`, `y` (EPSG:32648) của dữ liệu. Tra bằng `class_at(lon, lat)` qua `pyproj` cho số khác ở cả 4 ô: Trạm Tấu top 10 % là 658 so với 655, top 20 % là 909 so với 911; Mù Cang Chải là 387 so với 388 và 695 so với 697.
  - **Nguyên nhân:** 17 điểm Trạm Tấu và 15 điểm Mù Cang Chải nằm cách cạnh pixel ≤ 1,2e−9 m. Phép đổi lon/lat → UTM lệch ≤ 1,6e−9 m, đủ để đẩy các điểm này sang pixel bên cạnh. Có 319 và 288 điểm nằm trong khoảng 1e−6 m quanh cạnh pixel, vì điểm được lấy trên lưới 5 m.
  - **Cách làm:** gate dùng `lookup_xy` trên x, y lưu sẵn, như lsa2_8. Kết quả này khớp `lsa2_8_capture.csv` ở cả 4 ô (655/911, 388/697).
  - **Mô tả kèm:** số theo lon/lat vẫn được ghi trong `m15_1_raster_check.csv`, với nhãn "descriptive (D9)".
  - D9 được ghi sau lần dev 1 (G1 FAIL) và trước lần chạy chính thức. Quy tắc lớp và ngưỡng của lsa2_8 không đổi.
- **D12. G2 và G4 chạy trong script.**
  - **G2:** `pytest tests/fusion`.
  - **G4:** `pytest tests/` và `python scratch/test_src_imports.py`.
  - Mã thoát và dòng tóm tắt ghi vào `m15_1_gate_result.json`.
  - **Đầu ra thêm:** `m15_1_experiment_config.json`, `m15_1_run_log.txt`, `m15_1_node_health_summary.csv`; hình `m15_1_fig_map.{png,pdf}` và `m15_1_fig_levels.{png,pdf}`.
