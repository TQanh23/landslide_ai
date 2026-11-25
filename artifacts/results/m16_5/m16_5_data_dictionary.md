# m16_4: từ điển dữ liệu CSDL PostgreSQL

Sinh bởi `src/db/docs.py` từ catalog PostgreSQL và `COMMENT ON` của `db/migrations/`. CSDL là bản nạp có kiểm của gói m16_1 (parquet có SHA256 vẫn là nguồn gốc); không có bộ báo, mức hay ngưỡng nào được tính trong CSDL. Mọi thời điểm là `timestamptz` UTC; giá trị thiếu là `NULL`. Prototype thử nghiệm, không tuyên bố vận hành.

## Bảng `scenario`

Kịch bản của gói m16_1 (TT_2017, MCC_S1, PUKRONGTA); mỗi kịch bản một mùa. Số dòng: 3.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `scenario_id` | text | không | PK | Mã kịch bản theo plan m16_1 (cột scenario của gói). |
| `source_scenario` | text | không |  | Tên kịch bản gốc ở milestone nguồn (m15_2, m13_1, m12_6). |
| `transmission` | text | không |  | Cách truyền dữ liệu nút (SIMULATED_REPLAY: phát lại, không có truyền thật). |
| `rain_source` | text | có |  | Nguồn mưa đưa vào nút; NULL khi kịch bản không có mưa mm (PUKRONGTA). |
| `rain_provenance` | text | có |  | Provenance của mưa (HISTORICAL_REMOTE_SENSING, GPM IMERG); NULL khi không có mưa. |

Ràng buộc:

- `ck_scenario_rain_provenance` (CHECK): `CHECK ((rain_provenance = 'HISTORICAL_REMOTE_SENSING'::text))`
- `scenario_pkey` (PRIMARY KEY): `PRIMARY KEY (scenario_id)`

Chỉ mục:

- `scenario_pkey`: `CREATE UNIQUE INDEX scenario_pkey ON public.scenario USING btree (scenario_id)`

## Bảng `qc_config`

Cấu hình ngưỡng QC dùng khi dựng gói m16_1 (dict trong src/iot/quality/thresholds.py). Số dòng: 2.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `qc_config_id` | text | không | PK | Tên dict ngưỡng QC (cột qc_thresholds của gói). |
| `source` | text | không |  | Nơi định nghĩa dict trong code. |

Ràng buộc:

- `qc_config_pkey` (PRIMARY KEY): `PRIMARY KEY (qc_config_id)`

Chỉ mục:

- `qc_config_pkey`: `CREATE UNIQUE INDEX qc_config_pkey ON public.qc_config USING btree (qc_config_id)`

## Bảng `run`

Một lần chạy của gói m16_1: (kịch bản, cấu hình QC, quy tắc độ ẩm). Số dòng: 10.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `run_id` | smallint | không | PK, UK | Số thứ tự lần chạy, theo thứ tự xuất hiện đầu tiên trong m16_1_timeline.parquet. |
| `scenario_id` | text | không | FK, UK | Kịch bản của lần chạy. |
| `qc_config_id` | text | không | FK, UK | Cấu hình QC của lần chạy. |
| `rule` | text | không | UK | Quy tắc độ ẩm cho lớp thời gian Medium: wsr (chính) hoặc w1 (so sánh). |
| `milestone` | text | không |  | Milestone đã tính các giá trị (m16_1). |
| `stage` | text | không |  | Giai đoạn chạy của gói (cột stage, official). |
| `pack_manifest_sha256` | text | không |  | SHA256 của m16_1_mirror_manifest.json lúc nạp. |
| `pack_git_commit` | text | không |  | Commit đã dựng gói (git_head trong m16_1_environment.json). |

Ràng buộc:

- `ck_run_rule` (CHECK): `CHECK ((rule = ANY (ARRAY['w1'::text, 'wsr'::text])))`
- `run_pack_manifest_sha256_check` (CHECK): `CHECK ((pack_manifest_sha256 ~ '^[0-9a-f]{64}$'::text))`
- `run_qc_config_id_fkey` (FOREIGN KEY): `FOREIGN KEY (qc_config_id) REFERENCES qc_config(qc_config_id)`
- `run_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (scenario_id) REFERENCES scenario(scenario_id)`
- `run_pkey` (PRIMARY KEY): `PRIMARY KEY (run_id)`
- `run_run_id_scenario_id_key` (UNIQUE): `UNIQUE (run_id, scenario_id)`
- `run_scenario_id_qc_config_id_rule_key` (UNIQUE): `UNIQUE (scenario_id, qc_config_id, rule)`

Chỉ mục:

- `run_pkey`: `CREATE UNIQUE INDEX run_pkey ON public.run USING btree (run_id)`
- `run_run_id_scenario_id_key`: `CREATE UNIQUE INDEX run_run_id_scenario_id_key ON public.run USING btree (run_id, scenario_id)`
- `run_scenario_id_qc_config_id_rule_key`: `CREATE UNIQUE INDEX run_scenario_id_qc_config_id_rule_key ON public.run USING btree (scenario_id, qc_config_id, rule)`

## Bảng `site`

Vị trí đặt nút trên bản đồ lsa2_8 (m16_1_sites.geojson); PUKRONGTA không có vị trí. Số dòng: 6.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `site_id` | text | không | PK, UK | Mã vị trí (SITE_* của m15_1, TT_SITE_* của m16_1). |
| `scenario_id` | text | không | FK, UK | Kịch bản có vị trí này. |
| `lon` | double precision | không |  | Kinh độ WGS84 của tâm pixel lsa2_8 (độ). |
| `lat` | double precision | không |  | Vĩ độ WGS84 của tâm pixel lsa2_8 (độ). |
| `spatial_class` | text | không |  | Lớp nhạy cảm tương đối lsa2_8 tại pixel: High (lớp 1), Medium (lớp 2), Low (lớp 3). |
| `class_code` | smallint | không |  | Mã lớp lsa2_8 của pixel (1, 2, 3). |
| `outside_training_domain` | boolean | không |  | Pixel nằm ngoài miền huấn luyện lsa2_8 (lsa2_8_outside_domain_yenbai.tif = 1). |
| `raster_row` | integer | không |  | Hàng pixel trong raster lsa2_8. |
| `raster_col` | integer | không |  | Cột pixel trong raster lsa2_8. |
| `distance_km` | double precision | không |  | Khoảng cách (km) từ điểm yêu cầu đến pixel hợp lệ được chọn (SpatialLayer.nearest_valid). |
| `spatial_provenance` | text | không |  | Provenance của lớp không gian (HISTORICAL_EVENT: bản đồ lsa2_8 và điểm sạt). |

Ràng buộc:

- `ck_site_spatial_class` (CHECK): `CHECK ((spatial_class = ANY (ARRAY['High'::text, 'Medium'::text, 'Low'::text])))`
- `ck_site_spatial_provenance` (CHECK): `CHECK ((spatial_provenance = 'HISTORICAL_EVENT'::text))`
- `site_class_code_check` (CHECK): `CHECK ((class_code = ANY (ARRAY[1, 2, 3])))`
- `site_distance_km_check` (CHECK): `CHECK ((distance_km >= (0)::double precision))`
- `site_lat_check` (CHECK): `CHECK (((lat >= ('-90'::integer)::double precision) AND (lat <= (90)::double precision)))`
- `site_lon_check` (CHECK): `CHECK (((lon >= ('-180'::integer)::double precision) AND (lon <= (180)::double precision)))`
- `site_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (scenario_id) REFERENCES scenario(scenario_id)`
- `site_pkey` (PRIMARY KEY): `PRIMARY KEY (site_id)`
- `site_site_id_scenario_id_key` (UNIQUE): `UNIQUE (site_id, scenario_id)`

Chỉ mục:

- `site_pkey`: `CREATE UNIQUE INDEX site_pkey ON public.site USING btree (site_id)`
- `site_site_id_scenario_id_key`: `CREATE UNIQUE INDEX site_site_id_scenario_id_key ON public.site USING btree (site_id, scenario_id)`

## Bảng `node`

Nút cảm biến của một kịch bản (mô phỏng, phát lại HYDRUS hoặc Pukrongta). Số dòng: 6.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `node_id` | text | không | PK, UK | Mã nút (cột node_id của gói). |
| `scenario_id` | text | không | FK, UK | Kịch bản có nút này. |
| `provenance` | text | không |  | Nhãn provenance của chuỗi đo của nút (invariant 4). |

Ràng buộc:

- `ck_node_provenance` (CHECK): `CHECK ((provenance = ANY (ARRAY['PHYSICAL_SENSOR_LAB'::text, 'THIRD_PARTY_SENSOR'::text, 'SIMULATED_SENSOR'::text, 'HISTORICAL_REMOTE_SENSING'::text, 'HISTORICAL_EVENT'::text])))`
- `node_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (scenario_id) REFERENCES scenario(scenario_id)`
- `node_pkey` (PRIMARY KEY): `PRIMARY KEY (node_id)`
- `node_node_id_scenario_id_key` (UNIQUE): `UNIQUE (node_id, scenario_id)`

Chỉ mục:

- `node_node_id_scenario_id_key`: `CREATE UNIQUE INDEX node_node_id_scenario_id_key ON public.node USING btree (node_id, scenario_id)`
- `node_pkey`: `CREATE UNIQUE INDEX node_pkey ON public.node USING btree (node_id)`

## Bảng `placement`

Nút được đặt ở vị trí nào; khóa ngoại kép bảo đảm nút và vị trí cùng kịch bản. Số dòng: 12.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `node_id` | text | không | FK, PK | Nút. |
| `site_id` | text | không | FK, PK | Vị trí. |
| `scenario_id` | text | không | FK | Kịch bản chung của nút và vị trí (chỉ để kiểm khóa ngoại kép). |

Ràng buộc:

- `placement_node_id_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (node_id, scenario_id) REFERENCES node(node_id, scenario_id)`
- `placement_site_id_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (site_id, scenario_id) REFERENCES site(site_id, scenario_id)`
- `placement_pkey` (PRIMARY KEY): `PRIMARY KEY (node_id, site_id)`

Chỉ mục:

- `placement_pkey`: `CREATE UNIQUE INDEX placement_pkey ON public.placement USING btree (node_id, site_id)`

## Bảng `sensor`

Kênh đo của một nút: độ ẩm 20, 40, 60 cm và nghiêng. Số dòng: 24.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `sensor_id` | text | không | PK | Mã kênh: <node_id>:<contract_sensor>. |
| `node_id` | text | không | FK, UK | Nút có kênh này. |
| `channel` | text | không | UK | Hậu tố cột của gói: 20, 40, 60 (độ ẩm) hoặc tilt (nghiêng). |
| `contract_sensor` | text | không |  | Tên cảm biến trong config/sensor_contract_v2.yaml (soil_moisture_XXcm, rotation_x). |
| `depth_cm` | smallint | có |  | Độ sâu (cm) của cảm biến độ ẩm; NULL với kênh nghiêng. |
| `unit` | text | không |  | Đơn vị theo config/sensor_contract_v2.yaml. |

Ràng buộc:

- `sensor_channel_check` (CHECK): `CHECK ((channel = ANY (ARRAY['20'::text, '40'::text, '60'::text, 'tilt'::text])))`
- `sensor_check` (CHECK): `CHECK (((channel = 'tilt'::text) = (depth_cm IS NULL)))`
- `sensor_depth_cm_check` (CHECK): `CHECK ((depth_cm = ANY (ARRAY[20, 40, 60])))`
- `sensor_node_id_fkey` (FOREIGN KEY): `FOREIGN KEY (node_id) REFERENCES node(node_id)`
- `sensor_pkey` (PRIMARY KEY): `PRIMARY KEY (sensor_id)`
- `sensor_node_id_channel_key` (UNIQUE): `UNIQUE (node_id, channel)`

Chỉ mục:

- `sensor_node_id_channel_key`: `CREATE UNIQUE INDEX sensor_node_id_channel_key ON public.sensor USING btree (node_id, channel)`
- `sensor_pkey`: `CREATE UNIQUE INDEX sensor_pkey ON public.sensor USING btree (sensor_id)`

## Bảng `reading`

Giá trị đo của một kênh ở một ô 10 phút; giá trị thiếu là NULL và dòng vẫn được giữ (invariant 6). Số dòng: 260 012.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `sensor_id` | text | không | FK, PK | Kênh đo. |
| `ts_utc` | timestamp with time zone | không | PK | Thời điểm ô 10 phút (UTC, đúng lưới 10 phút). |
| `value` | double precision | có |  | Giá trị đo (cột value_20, value_40, value_60, value_tilt của gói); NULL nếu thiếu. |

Ràng buộc:

- `ck_reading_grid` (CHECK): `CHECK ((mod(EXTRACT(epoch FROM ts_utc), (600)::numeric) = (0)::numeric))`
- `reading_sensor_id_fkey` (FOREIGN KEY): `FOREIGN KEY (sensor_id) REFERENCES sensor(sensor_id)`
- `reading_pkey` (PRIMARY KEY): `PRIMARY KEY (sensor_id, ts_utc)`

Chỉ mục:

- `reading_pkey`: `CREATE UNIQUE INDEX reading_pkey ON public.reading USING btree (sensor_id, ts_utc)`

## Bảng `node_rain`

Mưa đưa vào nút ở mỗi ô 10 phút (GPM IMERG); chỉ các nút có mưa mm. Số dòng: 56 736.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `node_id` | text | không | FK, PK | Nút. |
| `ts_utc` | timestamp with time zone | không | PK | Thời điểm ô 10 phút (UTC). |
| `rain_10min` | double precision | có |  | Mưa trong ô 10 phút (mm), mảng mưa truyền vào WSR. |
| `rain_72h` | double precision | có |  | Tổng mưa 72 h (mm, detectors.rain_sum); NULL nếu thiếu ô nào trong 432 ô. |

Ràng buộc:

- `ck_node_rain_grid` (CHECK): `CHECK ((mod(EXTRACT(epoch FROM ts_utc), (600)::numeric) = (0)::numeric))`
- `node_rain_node_id_fkey` (FOREIGN KEY): `FOREIGN KEY (node_id) REFERENCES node(node_id)`
- `node_rain_pkey` (PRIMARY KEY): `PRIMARY KEY (node_id, ts_utc)`

Chỉ mục:

- `node_rain_pkey`: `CREATE UNIQUE INDEX node_rain_pkey ON public.node_rain USING btree (node_id, ts_utc)`

## Bảng `qc_result`

Cờ QC và health của một kênh ở một ô, theo cấu hình QC (không phụ thuộc quy tắc hay vị trí). Số dòng: 520 024.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `qc_config_id` | text | không | FK, PK | Cấu hình QC. |
| `sensor_id` | text | không | FK, PK | Kênh đo. |
| `ts_utc` | timestamp with time zone | không | FK, PK | Thời điểm ô 10 phút (UTC). |
| `quality_flag` | text | không |  | Cờ QC (src/iot/quality QC_STATES; ưu tiên MISSING > OUTLIER > STUCK > VALID). |
| `health` | text | không |  | Health của kênh (src/iot/health HEALTH_STATES; MISSING khi ô không có dòng pipeline). |

Ràng buộc:

- `ck_qc_result_grid` (CHECK): `CHECK ((mod(EXTRACT(epoch FROM ts_utc), (600)::numeric) = (0)::numeric))`
- `ck_qc_result_health` (CHECK): `CHECK ((health = ANY (ARRAY['VALID'::text, 'DEGRADED'::text, 'FAILED'::text, 'MISSING'::text])))`
- `ck_qc_result_quality_flag` (CHECK): `CHECK ((quality_flag = ANY (ARRAY['VALID'::text, 'MISSING'::text, 'OUTLIER'::text, 'STUCK'::text])))`
- `qc_result_qc_config_id_fkey` (FOREIGN KEY): `FOREIGN KEY (qc_config_id) REFERENCES qc_config(qc_config_id)`
- `qc_result_sensor_id_ts_utc_fkey` (FOREIGN KEY): `FOREIGN KEY (sensor_id, ts_utc) REFERENCES reading(sensor_id, ts_utc)`
- `qc_result_pkey` (PRIMARY KEY): `PRIMARY KEY (qc_config_id, sensor_id, ts_utc)`

Chỉ mục:

- `qc_result_pkey`: `CREATE UNIQUE INDEX qc_result_pkey ON public.qc_result USING btree (qc_config_id, sensor_id, ts_utc)`

## Bảng `node_state`

Trạng thái nút ở một ô theo lần chạy: điểm và alarm bộ báo, health_ok, lớp thời gian (m16_1 đã tính). Số dòng: 243 478.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `run_id` | smallint | không | FK, PK | Lần chạy (kịch bản, QC, quy tắc). |
| `scenario_id` | text | không | FK | Kịch bản của lần chạy và của nút (chỉ để kiểm khóa ngoại kép). |
| `node_id` | text | không | FK, PK | Nút. |
| `ts_utc` | timestamp with time zone | không | PK | Thời điểm ô 10 phút (UTC). |
| `ws_xt60` | double precision | có |  | x̃60: độ ẩm 60 cm dùng cho điểm WS (detectors.ws_score). |
| `ws_m` | double precision | có |  | M(t): mức cao nhất 30 ngày của độ ẩm 60 cm (cột ws_M của gói). |
| `ws_score` | double precision | có |  | Điểm WS: độ ẩm 60 cm so với mức cao nhất 30 ngày (m14_3). |
| `w1_score` | double precision | có |  | Điểm W1 (độ ẩm 60 cm tương đối, m12_8). |
| `w1_alarm` | boolean | có |  | Alarm thô W1 (trước health). |
| `w3_score` | double precision | có |  | Điểm W3 (nghiêng, m12_7); NULL khi kịch bản không có W3. |
| `w3_alarm` | boolean | có |  | Alarm thô W3; NULL ở PUKRONGTA. |
| `wsr_score` | double precision | có |  | Điểm WSR = min(ws + κ, R72 − r) (m14_4, m15_2). |
| `wsr_alarm` | boolean | có |  | Alarm thô WSR; NULL ở PUKRONGTA (không có mưa mm). |
| `rain_ok` | boolean | có |  | Mưa 72 h hữu hạn ở ô này; NULL ở PUKRONGTA. |
| `health_ok` | boolean | không |  | Health 60 cm và nghiêng VALID, giá trị có mặt (và rain_ok với quy tắc wsr). |
| `temporal_class` | text | có |  | Lớp thời gian của nút (Low, Medium, High, UNKNOWN); NULL ở PUKRONGTA. |

Ràng buộc:

- `ck_node_state_grid` (CHECK): `CHECK ((mod(EXTRACT(epoch FROM ts_utc), (600)::numeric) = (0)::numeric))`
- `ck_node_state_temporal_class` (CHECK): `CHECK ((temporal_class = ANY (ARRAY['Low'::text, 'Medium'::text, 'High'::text, 'UNKNOWN'::text])))`
- `node_state_node_id_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (node_id, scenario_id) REFERENCES node(node_id, scenario_id)`
- `node_state_run_id_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (run_id, scenario_id) REFERENCES run(run_id, scenario_id)`
- `node_state_pkey` (PRIMARY KEY): `PRIMARY KEY (run_id, node_id, ts_utc)`

Chỉ mục:

- `node_state_pkey`: `CREATE UNIQUE INDEX node_state_pkey ON public.node_state USING btree (run_id, node_id, ts_utc)`

## Bảng `site_level`

Mức ghép (trạng thái hiển thị của prototype, không phải cảnh báo) của nút tại một vị trí ở một ô. Số dòng: 680 832.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `run_id` | smallint | không | FK, PK | Lần chạy. |
| `node_id` | text | không | FK, PK | Nút. |
| `site_id` | text | không | FK, PK | Vị trí; cùng kịch bản với nút qua placement và node_state. |
| `ts_utc` | timestamp with time zone | không | FK, PK | Thời điểm ô 10 phút (UTC). |
| `level` | text | không |  | Mã mức trong config/warning_config.yaml, do fuse() của m15_1 tính trong m16_1. |

Ràng buộc:

- `ck_site_level_grid` (CHECK): `CHECK ((mod(EXTRACT(epoch FROM ts_utc), (600)::numeric) = (0)::numeric))`
- `ck_site_level_level` (CHECK): `CHECK ((level = ANY (ARRAY['NORMAL'::text, 'ADVISORY'::text, 'WATCH'::text, 'WARNING'::text, 'DANGER'::text, 'NODE_DEGRADED'::text, 'SPATIAL_UNKNOWN'::text])))`
- `site_level_node_id_site_id_fkey` (FOREIGN KEY): `FOREIGN KEY (node_id, site_id) REFERENCES placement(node_id, site_id)`
- `site_level_run_id_node_id_ts_utc_fkey` (FOREIGN KEY): `FOREIGN KEY (run_id, node_id, ts_utc) REFERENCES node_state(run_id, node_id, ts_utc)`
- `site_level_pkey` (PRIMARY KEY): `PRIMARY KEY (run_id, node_id, site_id, ts_utc)`

Chỉ mục:

- `site_level_pkey`: `CREATE UNIQUE INDEX site_level_pkey ON public.site_level USING btree (run_id, node_id, site_id, ts_utc)`

## Bảng `episode`

Đợt alarm thô W1/W3/WSR và đợt FS < 1 của mô hình (m16_1_episodes.csv). Số dòng: 63.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `episode_id` | integer | không | PK | Số thứ tự dòng trong m16_1_episodes.csv (từ 1). |
| `run_id` | smallint | có | FK | Lần chạy của đợt alarm; NULL với đợt FS < 1 (đầu ra mô hình, gói ghi QC n/a). |
| `scenario_id` | text | không | FK | Kịch bản (chỉ để kiểm khóa ngoại kép). |
| `node_id` | text | không | FK | Nút. |
| `kind` | text | không |  | ALARM (đợt alarm thô) hoặc FS_LT_1 (đợt FS < 1 của mô hình m14_2). |
| `detector` | text | không |  | Bộ báo (W1, W3, WSR) hoặc nguồn FS. |
| `start_utc` | timestamp with time zone | không |  | Ô đầu tiên của đợt (UTC). |
| `end_utc` | timestamp with time zone | không |  | Ô cuối cùng của đợt (UTC). |
| `start_bin` | integer | không |  | Chỉ số ô đầu tiên trong chuỗi của nút. |
| `end_bin` | integer | không |  | Chỉ số ô cuối cùng. |
| `n_bins_on` | integer | không |  | Số ô alarm bật (hoặc số ô FS < 1) trong đợt. |
| `rule_note` | text | không |  | Quy tắc tách đợt, nguyên văn từ gói. |

Ràng buộc:

- `episode_check` (CHECK): `CHECK (((kind = 'FS_LT_1'::text) = (run_id IS NULL)))`
- `episode_check1` (CHECK): `CHECK (((end_utc >= start_utc) AND (end_bin >= start_bin)))`
- `episode_kind_check` (CHECK): `CHECK ((kind = ANY (ARRAY['ALARM'::text, 'FS_LT_1'::text])))`
- `episode_n_bins_on_check` (CHECK): `CHECK ((n_bins_on > 0))`
- `episode_node_id_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (node_id, scenario_id) REFERENCES node(node_id, scenario_id)`
- `episode_run_id_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (run_id, scenario_id) REFERENCES run(run_id, scenario_id)`
- `episode_pkey` (PRIMARY KEY): `PRIMARY KEY (episode_id)`

Chỉ mục:

- `episode_pkey`: `CREATE UNIQUE INDEX episode_pkey ON public.episode USING btree (episode_id)`

## Bảng `milestone`

Mốc của trang phát lại TT_2017 (m16_1_milestones.csv, m16_1 D5). Số dòng: 14.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `milestone_id` | integer | không | PK | Số thứ tự dòng trong m16_1_milestones.csv (từ 1). |
| `run_id` | smallint | không | FK | Lần chạy (quy tắc wsr, một cấu hình QC). |
| `scenario_id` | text | không | FK | Kịch bản (chỉ để kiểm khóa ngoại kép). |
| `node_id` | text | không | FK | Nút. |
| `site_id` | text | có | FK | Vị trí với mốc LEVEL_GE_ADVISORY_FIRST; NULL với các mốc khác. |
| `milestone_code` | text | không |  | Mã mốc (cột milestone của gói). |
| `t_fs_utc` | timestamp with time zone | không |  | t_FS: giờ đầu tiên FS < 1 của mô hình (UTC). |
| `window_rule` | text | không |  | Cửa sổ tìm mốc, nguyên văn (cột window của gói). |
| `bin` | integer | không |  | Chỉ số ô của mốc trong chuỗi của nút. |
| `bin_ts_utc` | timestamp with time zone | không |  | Thời điểm ô của mốc (UTC). |
| `lead_h` | double precision | không |  | Thời gian trước t_FS (giờ) = (b − ô) / 6. |
| `value` | text | có |  | Giá trị tại mốc dạng chữ như gói: R72 (mm), FS, hoặc mã mức; NULL nếu không có. |
| `health_ok_at_bin` | boolean | không |  | health_ok của nút tại ô của mốc. |

Ràng buộc:

- `milestone_check` (CHECK): `CHECK (((milestone_code = 'LEVEL_GE_ADVISORY_FIRST'::text) = (site_id IS NOT NULL)))`
- `milestone_milestone_code_check` (CHECK): `CHECK ((milestone_code = ANY (ARRAY['T_FS_MINUS_72H'::text, 'R72_GE_80MM_FIRST'::text, 'WSR_ON_FIRST'::text, 'LEVEL_GE_ADVISORY_FIRST'::text, 'T_FS'::text])))`
- `milestone_node_id_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (node_id, scenario_id) REFERENCES node(node_id, scenario_id)`
- `milestone_node_id_site_id_fkey` (FOREIGN KEY): `FOREIGN KEY (node_id, site_id) REFERENCES placement(node_id, site_id)`
- `milestone_run_id_scenario_id_fkey` (FOREIGN KEY): `FOREIGN KEY (run_id, scenario_id) REFERENCES run(run_id, scenario_id)`
- `milestone_pkey` (PRIMARY KEY): `PRIMARY KEY (milestone_id)`

Chỉ mục:

- `milestone_pkey`: `CREATE UNIQUE INDEX milestone_pkey ON public.milestone USING btree (milestone_id)`

## Bảng `model_truth`

FS theo giờ của mô hình HYDRUS m14_2 cho nút TT_2017 (m16_1_truth.parquet); sự thật là FS < 1 của mô hình, không phải sạt lở thật. Số dòng: 5 136.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `node_id` | text | không | FK, PK | Nút phát lại HYDRUS. |
| `ts_utc` | timestamp with time zone | không | PK | Giờ của giá trị FS (UTC, cột timestamp_utc của gói). |
| `hour_k` | integer | không |  | Chỉ số giờ k trong mùa. |
| `bin_end_of_hour` | integer | không |  | Chỉ số ô 10 phút cuối giờ k, 6(k + 1) − 1 (m14_3 D3). |
| `fs` | double precision | không |  | Hệ số an toàn FS của mô hình (cấu hình chính m14_2). |
| `fs_lt_1` | boolean | không |  | FS < 1 ở giờ này (giá trị của gói). |
| `in_analysis_season` | boolean | không |  | Giờ nằm trong mùa phân tích. |
| `is_t_fs` | boolean | không |  | Giờ này là t_FS. |
| `t_fs_utc` | timestamp with time zone | không |  | t_FS của chuỗi (UTC). |
| `hydrus_run` | text | không |  | Tên lần chạy HYDRUS m14_2 (cột run của gói). |
| `config` | text | không |  | Cấu hình đất và FS dạng JSON, nguyên văn từ gói. |
| `provenance` | text | không |  | Provenance: SIMULATED (đầu ra mô hình). |
| `source` | text | không |  | Nguồn tính FS, nguyên văn từ gói. |

Ràng buộc:

- `ck_model_truth_provenance` (CHECK): `CHECK ((provenance = 'SIMULATED'::text))`
- `model_truth_node_id_fkey` (FOREIGN KEY): `FOREIGN KEY (node_id) REFERENCES node(node_id)`
- `model_truth_pkey` (PRIMARY KEY): `PRIMARY KEY (node_id, ts_utc)`

Chỉ mục:

- `model_truth_pkey`: `CREATE UNIQUE INDEX model_truth_pkey ON public.model_truth USING btree (node_id, ts_utc)`

## Bảng `model`

Mô hình chạy song song (m16_5): HGB của m14_5, chỉ để so sánh với WSR, không dùng cho mức hiển thị. Số dòng: 1.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `model_id` | text | không | PK | Mã mô hình (m14_5_HGB_t27). |
| `milestone` | text | không |  | Milestone huấn luyện mô hình (m14_5). |
| `name` | text | không |  | Tên mô hình (HGB: HistGradientBoosting, trung bình xác suất của 5 seed). |
| `tau` | double precision | không |  | Ngưỡng τ chính i = 27 của m14_5_selected.json; alarm khi p − τ ≥ 0. |
| `manifest_sha256` | text | không |  | SHA256 của results/m14_5/m14_5_model_manifest.json. |
| `features` | jsonb | không |  | Danh sách 21 đặc trưng theo thứ tự (bằng feature_names_in_ của 5 mô hình, invariant 7). |
| `role` | text | không |  | Vai trò: chỉ SHADOW (chạy song song, không đi vào fuse() hay mức). |
| `output_type` | text | không |  | Loại đầu ra: MODEL_OUTPUT (xác suất của mô hình, không phải số đo). |
| `input_provenance` | text | không |  | Provenance của chuỗi đầu vào: SIMULATED_SENSOR. |

Ràng buộc:

- `ck_model_input_provenance` (CHECK): `CHECK ((input_provenance = 'SIMULATED_SENSOR'::text))`
- `ck_model_milestone` (CHECK): `CHECK ((milestone = 'm14_5'::text))`
- `ck_model_output_type` (CHECK): `CHECK ((output_type = 'MODEL_OUTPUT'::text))`
- `ck_model_role` (CHECK): `CHECK ((role = 'SHADOW'::text))`
- `model_features_check` (CHECK): `CHECK ((jsonb_typeof(features) = 'array'::text))`
- `model_manifest_sha256_check` (CHECK): `CHECK ((manifest_sha256 ~ '^[0-9a-f]{64}$'::text))`
- `model_tau_check` (CHECK): `CHECK (((tau > (0)::double precision) AND (tau < (1)::double precision)))`
- `model_pkey` (PRIMARY KEY): `PRIMARY KEY (model_id)`

Chỉ mục:

- `model_pkey`: `CREATE UNIQUE INDEX model_pkey ON public.model USING btree (model_id)`

## Bảng `model_score`

Điểm HGB theo ô 10 phút của nút (m16_5_model_score.parquet); đọc bởi dashboard, không nối vào mức. Số dòng: 30 816.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `model_id` | text | không | FK, PK | Mô hình (khóa ngoại tới model). |
| `node_id` | text | không | FK, PK | Nút (khóa ngoại tới node). |
| `ts_utc` | timestamp with time zone | không | PK | Thời điểm ô 10 phút (UTC, đúng lưới 10 phút). |
| `hour_k` | integer | không |  | Chỉ số giờ k của mùa HYDRUS (ô b thuộc giờ b // 6). |
| `p` | double precision | có |  | Xác suất HGB của giờ k, chỉ có tại ô cuối giờ b = 6k + 5; NULL ở ô khác. |
| `score` | double precision | có |  | p − τ tại cùng ô; NULL ở ô khác. |
| `alarm` | boolean | không |  | Alarm HGB sau hold_alarm (giữ quyết định cuối giờ đến ô cuối giờ sau). |

Ràng buộc:

- `ck_model_score_grid` (CHECK): `CHECK ((mod(EXTRACT(epoch FROM ts_utc), (600)::numeric) = (0)::numeric))`
- `ck_model_score_p` (CHECK): `CHECK (((p IS NULL) OR ((p >= (0)::double precision) AND (p <= (1)::double precision))))`
- `ck_model_score_p_score` (CHECK): `CHECK (((p IS NULL) = (score IS NULL)))`
- `model_score_hour_k_check` (CHECK): `CHECK ((hour_k >= 0))`
- `model_score_model_id_fkey` (FOREIGN KEY): `FOREIGN KEY (model_id) REFERENCES model(model_id)`
- `model_score_node_id_fkey` (FOREIGN KEY): `FOREIGN KEY (node_id) REFERENCES node(node_id)`
- `model_score_pkey` (PRIMARY KEY): `PRIMARY KEY (model_id, node_id, ts_utc)`

Chỉ mục:

- `model_score_pkey`: `CREATE UNIQUE INDEX model_score_pkey ON public.model_score USING btree (model_id, node_id, ts_utc)`

## Bảng `schema_migrations`

File migration đã áp (db/migrations), với SHA256 lúc áp. Số dòng: 4.

| Cột | Kiểu | NULL | Khóa | Mô tả |
| --- | --- | --- | --- | --- |
| `version` | text | không | PK | Tên file migration. |
| `sha256` | text | không |  | SHA256 của file lúc áp; file đổi sau khi áp thì migrate dừng. |
| `applied_at` | timestamp with time zone | không |  | Thời điểm áp (UTC). |

Ràng buộc:

- `schema_migrations_pkey` (PRIMARY KEY): `PRIMARY KEY (version)`

Chỉ mục:

- `schema_migrations_pkey`: `CREATE UNIQUE INDEX schema_migrations_pkey ON public.schema_migrations USING btree (version)`

## Materialized view `mv_node_part`

Bản lưu phép nối phần cột nút của v_node_timeline (một dòng mỗi lần chạy, nút, ô của node_state; không có 5 cột vị trí); src/db/load.py làm mới sau mỗi lần nạp; không tính lại giá trị nào (m16_4 A1).

| Cột | Kiểu |
| --- | --- |
| `run_id` | smallint |
| `scenario` | text |
| `qc_thresholds` | text |
| `rule` | text |
| `node_id` | text |
| `timestamp` | timestamp with time zone |
| `value_20` | double precision |
| `value_40` | double precision |
| `value_60` | double precision |
| `value_tilt` | double precision |
| `rain_10min` | double precision |
| `rain_72h` | double precision |
| `quality_flag_20` | text |
| `quality_flag_40` | text |
| `quality_flag_60` | text |
| `quality_flag_tilt` | text |
| `health_20` | text |
| `health_40` | text |
| `health_60` | text |
| `health_tilt` | text |
| `ws_xt60` | double precision |
| `ws_M` | double precision |
| `ws_score` | double precision |
| `w1_score` | double precision |
| `w1_alarm` | boolean |
| `w3_score` | double precision |
| `w3_alarm` | boolean |
| `wsr_score` | double precision |
| `wsr_alarm` | boolean |
| `rain_ok` | boolean |
| `health_ok` | boolean |
| `temporal_class` | text |
| `provenance` | text |
| `transmission` | text |
| `rain_provenance` | text |
| `rain_source` | text |
| `source_scenario` | text |
| `stage` | text |

Chỉ mục:

- `ux_mv_node_part_slice`: `CREATE UNIQUE INDEX ux_mv_node_part_slice ON public.mv_node_part USING btree (scenario, qc_thresholds, rule, node_id, "timestamp")`

Định nghĩa:

```sql
SELECT ns.run_id,
    r.scenario_id AS scenario,
    r.qc_config_id AS qc_thresholds,
    r.rule,
    ns.node_id,
    ns.ts_utc AS "timestamp",
    d20.value AS value_20,
    d40.value AS value_40,
    d60.value AS value_60,
    dtl.value AS value_tilt,
    nr.rain_10min,
    nr.rain_72h,
    q20.quality_flag AS quality_flag_20,
    q40.quality_flag AS quality_flag_40,
    q60.quality_flag AS quality_flag_60,
    qtl.quality_flag AS quality_flag_tilt,
    q20.health AS health_20,
    q40.health AS health_40,
    q60.health AS health_60,
    qtl.health AS health_tilt,
    ns.ws_xt60,
    ns.ws_m AS "ws_M",
    ns.ws_score,
    ns.w1_score,
    ns.w1_alarm,
    ns.w3_score,
    ns.w3_alarm,
    ns.wsr_score,
    ns.wsr_alarm,
    ns.rain_ok,
    ns.health_ok,
    ns.temporal_class,
    n.provenance,
    sc.transmission,
    sc.rain_provenance,
    sc.rain_source,
    sc.source_scenario,
    r.stage
   FROM node_state ns
     JOIN run r ON r.run_id = ns.run_id
     JOIN scenario sc ON sc.scenario_id = r.scenario_id
     JOIN node n ON n.node_id = ns.node_id
     LEFT JOIN ( SELECT se.node_id,
            x.ts_utc,
            x.value
           FROM sensor se
             JOIN reading x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '20'::text) d20 ON d20.node_id = ns.node_id AND d20.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.ts_utc,
            x.value
           FROM sensor se
             JOIN reading x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '40'::text) d40 ON d40.node_id = ns.node_id AND d40.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.ts_utc,
            x.value
           FROM sensor se
             JOIN reading x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '60'::text) d60 ON d60.node_id = ns.node_id AND d60.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.ts_utc,
            x.value
           FROM sensor se
             JOIN reading x ON x.sensor_id = se.sensor_id
          WHERE se.channel = 'tilt'::text) dtl ON dtl.node_id = ns.node_id AND dtl.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.qc_config_id,
            x.ts_utc,
            x.quality_flag,
            x.health
           FROM sensor se
             JOIN qc_result x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '20'::text) q20 ON q20.node_id = ns.node_id AND q20.qc_config_id = r.qc_config_id AND q20.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.qc_config_id,
            x.ts_utc,
            x.quality_flag,
            x.health
           FROM sensor se
             JOIN qc_result x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '40'::text) q40 ON q40.node_id = ns.node_id AND q40.qc_config_id = r.qc_config_id AND q40.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.qc_config_id,
            x.ts_utc,
            x.quality_flag,
            x.health
           FROM sensor se
             JOIN qc_result x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '60'::text) q60 ON q60.node_id = ns.node_id AND q60.qc_config_id = r.qc_config_id AND q60.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.qc_config_id,
            x.ts_utc,
            x.quality_flag,
            x.health
           FROM sensor se
             JOIN qc_result x ON x.sensor_id = se.sensor_id
          WHERE se.channel = 'tilt'::text) qtl ON qtl.node_id = ns.node_id AND qtl.qc_config_id = r.qc_config_id AND qtl.ts_utc = ns.ts_utc
     LEFT JOIN node_rain nr ON nr.node_id = ns.node_id AND nr.ts_utc = ns.ts_utc;
```

## View `v_level_durations`

Thời lượng mỗi mức (số ô, giờ = ô / 6, tỷ lệ) theo lần chạy, nút (và ALL), vị trí; phải trùng m16_1_level_durations.csv.

| Cột | Kiểu |
| --- | --- |
| `site_id` | text |
| `spatial_class` | text |
| `node_id` | text |
| `level` | text |
| `n_bins` | bigint |
| `hours` | double precision |
| `share` | double precision |
| `n_bins_total` | bigint |
| `rule` | text |
| `scenario` | text |
| `qc_thresholds` | text |
| `run_id` | smallint |
| `level_rank` | integer |

Định nghĩa:

```sql
WITH lv(level, level_rank) AS (
         VALUES ('NORMAL'::text,1), ('ADVISORY'::text,2), ('WATCH'::text,3), ('WARNING'::text,4), ('DANGER'::text,5), ('NODE_DEGRADED'::text,6), ('SPATIAL_UNKNOWN'::text,7)
        ), cnt AS (
         SELECT site_level.run_id,
            site_level.node_id,
            site_level.site_id,
            site_level.level,
            count(*) AS n
           FROM site_level
          GROUP BY site_level.run_id, site_level.node_id, site_level.site_id, site_level.level
        UNION ALL
         SELECT site_level.run_id,
            'ALL'::text,
            site_level.site_id,
            site_level.level,
            count(*) AS count
           FROM site_level
          GROUP BY site_level.run_id, site_level.site_id, site_level.level
        ), tot AS (
         SELECT cnt.run_id,
            cnt.node_id,
            cnt.site_id,
            sum(cnt.n)::bigint AS n_bins_total
           FROM cnt
          GROUP BY cnt.run_id, cnt.node_id, cnt.site_id
        )
 SELECT t.site_id,
    si.spatial_class,
    t.node_id,
    lv.level,
    COALESCE(c.n, 0::bigint) AS n_bins,
    COALESCE(c.n, 0::bigint)::double precision / 6::double precision AS hours,
    COALESCE(c.n, 0::bigint)::double precision / t.n_bins_total::double precision AS share,
    t.n_bins_total,
    r.rule,
    r.scenario_id AS scenario,
    r.qc_config_id AS qc_thresholds,
    t.run_id,
    lv.level_rank
   FROM tot t
     CROSS JOIN lv
     JOIN run r ON r.run_id = t.run_id
     JOIN site si ON si.site_id = t.site_id
     LEFT JOIN cnt c ON c.run_id = t.run_id AND c.node_id = t.node_id AND c.site_id = t.site_id AND c.level = lv.level;
```

## View `v_node_timeline`

Dựng lại m16_1_timeline.parquet (42 cột, cùng tên và thứ tự) bằng phép nối; không tính lại giá trị nào.

| Cột | Kiểu |
| --- | --- |
| `scenario` | text |
| `qc_thresholds` | text |
| `rule` | text |
| `node_id` | text |
| `site_id` | text |
| `spatial_class` | text |
| `outside_training_domain` | boolean |
| `timestamp` | timestamp with time zone |
| `value_20` | double precision |
| `value_40` | double precision |
| `value_60` | double precision |
| `value_tilt` | double precision |
| `rain_10min` | double precision |
| `rain_72h` | double precision |
| `quality_flag_20` | text |
| `quality_flag_40` | text |
| `quality_flag_60` | text |
| `quality_flag_tilt` | text |
| `health_20` | text |
| `health_40` | text |
| `health_60` | text |
| `health_tilt` | text |
| `ws_xt60` | double precision |
| `ws_M` | double precision |
| `ws_score` | double precision |
| `w1_score` | double precision |
| `w1_alarm` | boolean |
| `w3_score` | double precision |
| `w3_alarm` | boolean |
| `wsr_score` | double precision |
| `wsr_alarm` | boolean |
| `rain_ok` | boolean |
| `health_ok` | boolean |
| `temporal_class` | text |
| `level` | text |
| `provenance` | text |
| `transmission` | text |
| `rain_provenance` | text |
| `rain_source` | text |
| `spatial_provenance` | text |
| `source_scenario` | text |
| `stage` | text |

Định nghĩa:

```sql
SELECT r.scenario_id AS scenario,
    r.qc_config_id AS qc_thresholds,
    r.rule,
    ns.node_id,
    sl.site_id,
    COALESCE(si.spatial_class, 'NONE'::text) AS spatial_class,
    si.outside_training_domain,
    ns.ts_utc AS "timestamp",
    d20.value AS value_20,
    d40.value AS value_40,
    d60.value AS value_60,
    dtl.value AS value_tilt,
    nr.rain_10min,
    nr.rain_72h,
    q20.quality_flag AS quality_flag_20,
    q40.quality_flag AS quality_flag_40,
    q60.quality_flag AS quality_flag_60,
    qtl.quality_flag AS quality_flag_tilt,
    q20.health AS health_20,
    q40.health AS health_40,
    q60.health AS health_60,
    qtl.health AS health_tilt,
    ns.ws_xt60,
    ns.ws_m AS "ws_M",
    ns.ws_score,
    ns.w1_score,
    ns.w1_alarm,
    ns.w3_score,
    ns.w3_alarm,
    ns.wsr_score,
    ns.wsr_alarm,
    ns.rain_ok,
    ns.health_ok,
    ns.temporal_class,
    sl.level,
    n.provenance,
    sc.transmission,
    sc.rain_provenance,
    sc.rain_source,
    si.spatial_provenance,
    sc.source_scenario,
    r.stage
   FROM node_state ns
     JOIN run r ON r.run_id = ns.run_id
     JOIN scenario sc ON sc.scenario_id = r.scenario_id
     JOIN node n ON n.node_id = ns.node_id
     LEFT JOIN ( SELECT se.node_id,
            x.ts_utc,
            x.value
           FROM sensor se
             JOIN reading x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '20'::text) d20 ON d20.node_id = ns.node_id AND d20.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.ts_utc,
            x.value
           FROM sensor se
             JOIN reading x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '40'::text) d40 ON d40.node_id = ns.node_id AND d40.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.ts_utc,
            x.value
           FROM sensor se
             JOIN reading x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '60'::text) d60 ON d60.node_id = ns.node_id AND d60.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.ts_utc,
            x.value
           FROM sensor se
             JOIN reading x ON x.sensor_id = se.sensor_id
          WHERE se.channel = 'tilt'::text) dtl ON dtl.node_id = ns.node_id AND dtl.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.qc_config_id,
            x.ts_utc,
            x.quality_flag,
            x.health
           FROM sensor se
             JOIN qc_result x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '20'::text) q20 ON q20.node_id = ns.node_id AND q20.qc_config_id = r.qc_config_id AND q20.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.qc_config_id,
            x.ts_utc,
            x.quality_flag,
            x.health
           FROM sensor se
             JOIN qc_result x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '40'::text) q40 ON q40.node_id = ns.node_id AND q40.qc_config_id = r.qc_config_id AND q40.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.qc_config_id,
            x.ts_utc,
            x.quality_flag,
            x.health
           FROM sensor se
             JOIN qc_result x ON x.sensor_id = se.sensor_id
          WHERE se.channel = '60'::text) q60 ON q60.node_id = ns.node_id AND q60.qc_config_id = r.qc_config_id AND q60.ts_utc = ns.ts_utc
     LEFT JOIN ( SELECT se.node_id,
            x.qc_config_id,
            x.ts_utc,
            x.quality_flag,
            x.health
           FROM sensor se
             JOIN qc_result x ON x.sensor_id = se.sensor_id
          WHERE se.channel = 'tilt'::text) qtl ON qtl.node_id = ns.node_id AND qtl.qc_config_id = r.qc_config_id AND qtl.ts_utc = ns.ts_utc
     LEFT JOIN node_rain nr ON nr.node_id = ns.node_id AND nr.ts_utc = ns.ts_utc
     LEFT JOIN site_level sl ON sl.run_id = ns.run_id AND sl.node_id = ns.node_id AND sl.ts_utc = ns.ts_utc
     LEFT JOIN site si ON si.site_id = sl.site_id;
```
