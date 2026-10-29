# m15_1 plan: ghép bản đồ nhạy cảm lsa2_8 với mức cảnh báo của node

Ngày: 2026-10-29. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m15_1_deviations.md`. Base: `main` sau khi merge m13_1. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5).

Không sửa: mọi file lsa2_x (kể cả `artifacts/results/lsa2_8/*.tif` và model manifest); `src/iot/`; mọi file LSA v1.

## 0. Vì sao có m15_1

Lớp fusion trong `src/fusion/` hiện chỉ là hàm giữ chỗ. `config/warning_config.yaml` vẫn ghi "LSA v1.0", dù v1.0 đã SUPERSEDED, và có các hành động như "Trigger sirens", "Immediate evacuation ordered", trái invariant 5. ĐATN cần một lớp ghép thật, đọc được bản đồ lsa2_8 và trạng thái node từ m13_1.

m15_1 là bước kỹ thuật: kiểm tra phần ghép chạy đúng như quy tắc đã đặt. Nó không đánh giá khả năng cảnh báo, vì không có sự kiện thật nào có số đo node.

## 1. Quy tắc ghép (chốt trước, mang tính minh họa)

**Lớp không gian**, từ `lsa2_8_classes_yenbai.tif`:
- lớp 1 (top 10%) → `High`;
- lớp 2 (top 10–20%) → `Medium`;
- lớp 3 (phần còn lại) → `Low`;
- lớp 0 (bị che hoặc ngoài tỉnh) → `UNKNOWN`.

Nếu pixel nằm ngoài miền huấn luyện (`lsa2_8_outside_domain_yenbai.tif` = 1) thì giữ lớp, nhưng gắn cờ `OUTSIDE_TRAINING_DOMAIN`. Bỏ mức `VeryHigh`, vì lsa2_8 chỉ có ba lớp.

**Lớp thời gian**, từ node, mỗi ô 10 phút:
- `Low`: không bộ báo nào bật;
- `Medium`: W1 bật (độ ẩm 60 cm vượt ngưỡng tương đối);
- `High`: W3 bật (góc nghiêng), có hoặc không có W1.

**Sức khỏe node đi trước.** Nếu health của kênh 60 cm hoặc kênh nghiêng khác `VALID` (tức `DEGRADED` hoặc `FAILED` theo `evaluate_node_health`), hoặc ô đó MISSING, thì lớp thời gian là `UNKNOWN`, và mức ghép là `NODE_DEGRADED`, không phải `NORMAL`. Một node hỏng không được hiện là "bình thường".

**Ma trận:** giữ ma trận 3 × 3 hiện có trong `matrix_fusion.py` (Low/Medium/High), với một thay đổi: W3 bật thì mức ghép tối thiểu là `WARNING` ở mọi lớp không gian. Quy tắc này lấy từ `physical_anomaly_overrides` sẵn có trong `warning_config.yaml`, vì chuyển động đo được quan trọng hơn xếp hạng không gian.

## 2. Code

- `src/fusion/spatial_temporal/spatial_lookup.py`: `SpatialLayer.from_tif(path)` (đọc bằng `rasterio`, kiểm SHA256 với `lsa2_8_artifact_manifest.csv`), `class_at(lon, lat)` (chuyển WGS84 sang EPSG:32648, rồi lấy pixel chứa điểm).
- `matrix_fusion.py`: thêm `fuse(spatial, temporal, w3_active, health_ok) -> str`. Giữ `fuse_spatial_temporal` cho smoke test.
- `src/fusion/warning/node_state.py`: chuỗi trạng thái node (từ m13_1 W1, W3 + health) → chuỗi lớp thời gian.
- `config/warning_config.yaml`: đổi mô tả thành "LSA v2 (lsa2_8)"; thay các `action` mang tính vận hành bằng mô tả trung tính ("Hiển thị mức X trên dashboard thử nghiệm"); thêm mức `NODE_DEGRADED`. Ghi thay đổi vào deviation và plan.

## 3. Kiểm tra (gate)

- **G1 raster:** SHA256 của tif khớp manifest. `class_at` tại các điểm dương Trạm Tấu và Mù Cang Chải dùng trong lsa2_8 cho phân bố lớp khớp `lsa2_8_capture.csv` (số điểm trong top 10%, top 20%).
- **G2 ma trận:** pytest cho cả 3 × 3 × {W3 bật/tắt} × {health tốt/xấu}, cộng UNKNOWN và ngoài miền. Không có tổ hợp nào ra `NORMAL` khi health xấu.
- **G3 đầu cuối:** kịch bản S1 của m13_1 (3 node) đặt tại 3 vị trí, mỗi vị trí ở một lớp không gian. Chọn vị trí theo quy tắc: pixel hợp lệ trong miền huấn luyện gần điểm GPM `YenBai_001` nhất ở mỗi lớp. Chạy simulator → pipeline m12_6 → bộ báo → fusion. Báo thời lượng mỗi mức theo vị trí. Kiểm tra: cùng một chuỗi node, mức ghép ở vị trí lớp 1 luôn ≥ lớp 2 ≥ lớp 3 (trừ `NODE_DEGRADED`).
- **G4:** toàn bộ `tests/` và smoke test PASS.

## 4. Đầu ra

`results/m15_1/`: `m15_1_raster_check.csv`, `m15_1_node_sites.csv`, `m15_1_fused_timeline.parquet` (node × ô 10 phút × mức), `m15_1_level_durations.csv`, `m15_1_gate_result.json`, `m15_1_environment.json`, `m15_1_report.md` (tối đa 1 trang, có câu "ngưỡng ghép mang tính minh họa, chưa hiệu chỉnh với sự kiện thật"). Hình: bản đồ nhỏ có 3 vị trí node, và dải mức ghép theo thời gian. Mirror như thường lệ. `m15_1_fused_timeline.parquet` là đầu vào cho dashboard.
