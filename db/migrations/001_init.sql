-- m16_4 (artifacts/decisions/m16_4_plan.md mục 2): bảng, khóa, ràng buộc, chỉ mục, COMMENT ON.
-- CSDL chỉ lưu giá trị gói m16_1 đã tính; không có bộ báo, mức hay ngưỡng nào được tính ở đây.
-- Danh sách trong các CHECK có nguồn: warning_config.yaml (mức, lớp), src/iot/quality (cờ QC), src/iot/health và
-- src/fusion/warning/node_state.py MISSING_ROW (health), invariant 4 của CLAUDE.md (provenance);
-- tests/db/test_schema.py so chúng với nguồn. Prototype thử nghiệm, không tuyên bố vận hành.

CREATE TABLE scenario (
    scenario_id      text PRIMARY KEY,
    source_scenario  text NOT NULL,
    transmission     text NOT NULL,
    rain_source      text,
    rain_provenance  text CONSTRAINT ck_scenario_rain_provenance CHECK (rain_provenance = 'HISTORICAL_REMOTE_SENSING')
);
COMMENT ON TABLE scenario IS 'Kịch bản của gói m16_1 (TT_2017, MCC_S1, PUKRONGTA); mỗi kịch bản một mùa.';
COMMENT ON COLUMN scenario.scenario_id IS 'Mã kịch bản theo plan m16_1 (cột scenario của gói).';
COMMENT ON COLUMN scenario.source_scenario IS 'Tên kịch bản gốc ở milestone nguồn (m15_2, m13_1, m12_6).';
COMMENT ON COLUMN scenario.transmission IS 'Cách truyền dữ liệu nút (SIMULATED_REPLAY: phát lại, không có truyền thật).';
COMMENT ON COLUMN scenario.rain_source IS 'Nguồn mưa đưa vào nút; NULL khi kịch bản không có mưa mm (PUKRONGTA).';
COMMENT ON COLUMN scenario.rain_provenance IS 'Provenance của mưa (HISTORICAL_REMOTE_SENSING, GPM IMERG); NULL khi không có mưa.';

CREATE TABLE qc_config (
    qc_config_id  text PRIMARY KEY,
    source        text NOT NULL
);
COMMENT ON TABLE qc_config IS 'Cấu hình ngưỡng QC dùng khi dựng gói m16_1 (dict trong src/iot/quality/thresholds.py).';
COMMENT ON COLUMN qc_config.qc_config_id IS 'Tên dict ngưỡng QC (cột qc_thresholds của gói).';
COMMENT ON COLUMN qc_config.source IS 'Nơi định nghĩa dict trong code.';

CREATE TABLE run (
    run_id                smallint PRIMARY KEY,
    scenario_id           text NOT NULL REFERENCES scenario,
    qc_config_id          text NOT NULL REFERENCES qc_config,
    rule                  text NOT NULL CONSTRAINT ck_run_rule CHECK (rule IN ('w1', 'wsr')),
    milestone             text NOT NULL,
    stage                 text NOT NULL,
    pack_manifest_sha256  text NOT NULL CHECK (pack_manifest_sha256 ~ '^[0-9a-f]{64}$'),
    pack_git_commit       text NOT NULL,
    UNIQUE (scenario_id, qc_config_id, rule),
    UNIQUE (run_id, scenario_id)
);
COMMENT ON TABLE run IS 'Một lần chạy của gói m16_1: (kịch bản, cấu hình QC, quy tắc độ ẩm).';
COMMENT ON COLUMN run.run_id IS 'Số thứ tự lần chạy, theo thứ tự xuất hiện đầu tiên trong m16_1_timeline.parquet.';
COMMENT ON COLUMN run.scenario_id IS 'Kịch bản của lần chạy.';
COMMENT ON COLUMN run.qc_config_id IS 'Cấu hình QC của lần chạy.';
COMMENT ON COLUMN run.rule IS 'Quy tắc độ ẩm cho lớp thời gian Medium: wsr (chính) hoặc w1 (so sánh).';
COMMENT ON COLUMN run.milestone IS 'Milestone đã tính các giá trị (m16_1).';
COMMENT ON COLUMN run.stage IS 'Giai đoạn chạy của gói (cột stage, official).';
COMMENT ON COLUMN run.pack_manifest_sha256 IS 'SHA256 của m16_1_mirror_manifest.json lúc nạp.';
COMMENT ON COLUMN run.pack_git_commit IS 'Commit đã dựng gói (git_head trong m16_1_environment.json).';

CREATE TABLE site (
    site_id                  text PRIMARY KEY,
    scenario_id              text NOT NULL REFERENCES scenario,
    lon                      double precision NOT NULL CHECK (lon BETWEEN -180 AND 180),
    lat                      double precision NOT NULL CHECK (lat BETWEEN -90 AND 90),
    spatial_class            text NOT NULL CONSTRAINT ck_site_spatial_class CHECK (spatial_class IN ('High', 'Medium', 'Low')),
    class_code               smallint NOT NULL CHECK (class_code IN (1, 2, 3)),
    outside_training_domain  boolean NOT NULL,
    raster_row               integer NOT NULL,
    raster_col               integer NOT NULL,
    distance_km              double precision NOT NULL CHECK (distance_km >= 0),
    spatial_provenance       text NOT NULL CONSTRAINT ck_site_spatial_provenance CHECK (spatial_provenance = 'HISTORICAL_EVENT'),
    UNIQUE (site_id, scenario_id)
);
COMMENT ON TABLE site IS 'Vị trí đặt nút trên bản đồ lsa2_8 (m16_1_sites.geojson); PUKRONGTA không có vị trí.';
COMMENT ON COLUMN site.site_id IS 'Mã vị trí (SITE_* của m15_1, TT_SITE_* của m16_1).';
COMMENT ON COLUMN site.scenario_id IS 'Kịch bản có vị trí này.';
COMMENT ON COLUMN site.lon IS 'Kinh độ WGS84 của tâm pixel lsa2_8 (độ).';
COMMENT ON COLUMN site.lat IS 'Vĩ độ WGS84 của tâm pixel lsa2_8 (độ).';
COMMENT ON COLUMN site.spatial_class IS 'Lớp nhạy cảm tương đối lsa2_8 tại pixel: High (lớp 1), Medium (lớp 2), Low (lớp 3).';
COMMENT ON COLUMN site.class_code IS 'Mã lớp lsa2_8 của pixel (1, 2, 3).';
COMMENT ON COLUMN site.outside_training_domain IS 'Pixel nằm ngoài miền huấn luyện lsa2_8 (lsa2_8_outside_domain_yenbai.tif = 1).';
COMMENT ON COLUMN site.raster_row IS 'Hàng pixel trong raster lsa2_8.';
COMMENT ON COLUMN site.raster_col IS 'Cột pixel trong raster lsa2_8.';
COMMENT ON COLUMN site.distance_km IS 'Khoảng cách (km) từ điểm yêu cầu đến pixel hợp lệ được chọn (SpatialLayer.nearest_valid).';
COMMENT ON COLUMN site.spatial_provenance IS 'Provenance của lớp không gian (HISTORICAL_EVENT: bản đồ lsa2_8 và điểm sạt).';

CREATE TABLE node (
    node_id      text PRIMARY KEY,
    scenario_id  text NOT NULL REFERENCES scenario,
    provenance   text NOT NULL CONSTRAINT ck_node_provenance CHECK (provenance IN (
                     'PHYSICAL_SENSOR_LAB', 'THIRD_PARTY_SENSOR', 'SIMULATED_SENSOR',
                     'HISTORICAL_REMOTE_SENSING', 'HISTORICAL_EVENT')),
    UNIQUE (node_id, scenario_id)
);
COMMENT ON TABLE node IS 'Nút cảm biến của một kịch bản (mô phỏng, phát lại HYDRUS hoặc Pukrongta).';
COMMENT ON COLUMN node.node_id IS 'Mã nút (cột node_id của gói).';
COMMENT ON COLUMN node.scenario_id IS 'Kịch bản có nút này.';
COMMENT ON COLUMN node.provenance IS 'Nhãn provenance của chuỗi đo của nút (invariant 4).';

CREATE TABLE placement (
    node_id      text NOT NULL,
    site_id      text NOT NULL,
    scenario_id  text NOT NULL,
    PRIMARY KEY (node_id, site_id),
    FOREIGN KEY (node_id, scenario_id) REFERENCES node (node_id, scenario_id),
    FOREIGN KEY (site_id, scenario_id) REFERENCES site (site_id, scenario_id)
);
COMMENT ON TABLE placement IS 'Nút được đặt ở vị trí nào; khóa ngoại kép bảo đảm nút và vị trí cùng kịch bản.';
COMMENT ON COLUMN placement.node_id IS 'Nút.';
COMMENT ON COLUMN placement.site_id IS 'Vị trí.';
COMMENT ON COLUMN placement.scenario_id IS 'Kịch bản chung của nút và vị trí (chỉ để kiểm khóa ngoại kép).';

CREATE TABLE sensor (
    sensor_id        text PRIMARY KEY,
    node_id          text NOT NULL REFERENCES node,
    channel          text NOT NULL CHECK (channel IN ('20', '40', '60', 'tilt')),
    contract_sensor  text NOT NULL,
    depth_cm         smallint CHECK (depth_cm IN (20, 40, 60)),
    unit             text NOT NULL,
    UNIQUE (node_id, channel),
    CHECK ((channel = 'tilt') = (depth_cm IS NULL))
);
COMMENT ON TABLE sensor IS 'Kênh đo của một nút: độ ẩm 20, 40, 60 cm và nghiêng.';
COMMENT ON COLUMN sensor.sensor_id IS 'Mã kênh: <node_id>:<contract_sensor>.';
COMMENT ON COLUMN sensor.node_id IS 'Nút có kênh này.';
COMMENT ON COLUMN sensor.channel IS 'Hậu tố cột của gói: 20, 40, 60 (độ ẩm) hoặc tilt (nghiêng).';
COMMENT ON COLUMN sensor.contract_sensor IS 'Tên cảm biến trong config/sensor_contract_v2.yaml (soil_moisture_XXcm, rotation_x).';
COMMENT ON COLUMN sensor.depth_cm IS 'Độ sâu (cm) của cảm biến độ ẩm; NULL với kênh nghiêng.';
COMMENT ON COLUMN sensor.unit IS 'Đơn vị theo config/sensor_contract_v2.yaml.';

CREATE TABLE reading (
    sensor_id  text NOT NULL REFERENCES sensor,
    ts_utc     timestamptz NOT NULL CONSTRAINT ck_reading_grid CHECK (mod(extract(epoch FROM ts_utc), 600) = 0),
    value      double precision,
    PRIMARY KEY (sensor_id, ts_utc)
);
COMMENT ON TABLE reading IS 'Giá trị đo của một kênh ở một ô 10 phút; giá trị thiếu là NULL và dòng vẫn được giữ (invariant 6).';
COMMENT ON COLUMN reading.sensor_id IS 'Kênh đo.';
COMMENT ON COLUMN reading.ts_utc IS 'Thời điểm ô 10 phút (UTC, đúng lưới 10 phút).';
COMMENT ON COLUMN reading.value IS 'Giá trị đo (cột value_20, value_40, value_60, value_tilt của gói); NULL nếu thiếu.';

CREATE TABLE node_rain (
    node_id     text NOT NULL REFERENCES node,
    ts_utc      timestamptz NOT NULL CONSTRAINT ck_node_rain_grid CHECK (mod(extract(epoch FROM ts_utc), 600) = 0),
    rain_10min  double precision,
    rain_72h    double precision,
    PRIMARY KEY (node_id, ts_utc)
);
COMMENT ON TABLE node_rain IS 'Mưa đưa vào nút ở mỗi ô 10 phút (GPM IMERG); chỉ các nút có mưa mm.';
COMMENT ON COLUMN node_rain.node_id IS 'Nút.';
COMMENT ON COLUMN node_rain.ts_utc IS 'Thời điểm ô 10 phút (UTC).';
COMMENT ON COLUMN node_rain.rain_10min IS 'Mưa trong ô 10 phút (mm), mảng mưa truyền vào WSR.';
COMMENT ON COLUMN node_rain.rain_72h IS 'Tổng mưa 72 h (mm, detectors.rain_sum); NULL nếu thiếu ô nào trong 432 ô.';

CREATE TABLE qc_result (
    qc_config_id  text NOT NULL REFERENCES qc_config,
    sensor_id     text NOT NULL,
    ts_utc        timestamptz NOT NULL CONSTRAINT ck_qc_result_grid CHECK (mod(extract(epoch FROM ts_utc), 600) = 0),
    quality_flag  text NOT NULL CONSTRAINT ck_qc_result_quality_flag CHECK (quality_flag IN ('VALID', 'MISSING', 'OUTLIER', 'STUCK')),
    health        text NOT NULL CONSTRAINT ck_qc_result_health CHECK (health IN ('VALID', 'DEGRADED', 'FAILED', 'MISSING')),
    PRIMARY KEY (qc_config_id, sensor_id, ts_utc),
    FOREIGN KEY (sensor_id, ts_utc) REFERENCES reading (sensor_id, ts_utc)
);
COMMENT ON TABLE qc_result IS 'Cờ QC và health của một kênh ở một ô, theo cấu hình QC (không phụ thuộc quy tắc hay vị trí).';
COMMENT ON COLUMN qc_result.qc_config_id IS 'Cấu hình QC.';
COMMENT ON COLUMN qc_result.sensor_id IS 'Kênh đo.';
COMMENT ON COLUMN qc_result.ts_utc IS 'Thời điểm ô 10 phút (UTC).';
COMMENT ON COLUMN qc_result.quality_flag IS 'Cờ QC (src/iot/quality QC_STATES; ưu tiên MISSING > OUTLIER > STUCK > VALID).';
COMMENT ON COLUMN qc_result.health IS 'Health của kênh (src/iot/health HEALTH_STATES; MISSING khi ô không có dòng pipeline).';

CREATE TABLE node_state (
    run_id          smallint NOT NULL,
    scenario_id     text NOT NULL,
    node_id         text NOT NULL,
    ts_utc          timestamptz NOT NULL CONSTRAINT ck_node_state_grid CHECK (mod(extract(epoch FROM ts_utc), 600) = 0),
    ws_xt60         double precision,
    ws_m            double precision,
    ws_score        double precision,
    w1_score        double precision,
    w1_alarm        boolean,
    w3_score        double precision,
    w3_alarm        boolean,
    wsr_score       double precision,
    wsr_alarm       boolean,
    rain_ok         boolean,
    health_ok       boolean NOT NULL,
    temporal_class  text CONSTRAINT ck_node_state_temporal_class CHECK (temporal_class IN ('Low', 'Medium', 'High', 'UNKNOWN')),
    PRIMARY KEY (run_id, node_id, ts_utc),
    FOREIGN KEY (run_id, scenario_id) REFERENCES run (run_id, scenario_id),
    FOREIGN KEY (node_id, scenario_id) REFERENCES node (node_id, scenario_id)
);
COMMENT ON TABLE node_state IS 'Trạng thái nút ở một ô theo lần chạy: điểm và alarm bộ báo, health_ok, lớp thời gian (m16_1 đã tính).';
COMMENT ON COLUMN node_state.run_id IS 'Lần chạy (kịch bản, QC, quy tắc).';
COMMENT ON COLUMN node_state.scenario_id IS 'Kịch bản của lần chạy và của nút (chỉ để kiểm khóa ngoại kép).';
COMMENT ON COLUMN node_state.node_id IS 'Nút.';
COMMENT ON COLUMN node_state.ts_utc IS 'Thời điểm ô 10 phút (UTC).';
COMMENT ON COLUMN node_state.ws_xt60 IS 'x̃60: độ ẩm 60 cm dùng cho điểm WS (detectors.ws_score).';
COMMENT ON COLUMN node_state.ws_m IS 'M(t): mức cao nhất 30 ngày của độ ẩm 60 cm (cột ws_M của gói).';
COMMENT ON COLUMN node_state.ws_score IS 'Điểm WS: độ ẩm 60 cm so với mức cao nhất 30 ngày (m14_3).';
COMMENT ON COLUMN node_state.w1_score IS 'Điểm W1 (độ ẩm 60 cm tương đối, m12_8).';
COMMENT ON COLUMN node_state.w1_alarm IS 'Alarm thô W1 (trước health).';
COMMENT ON COLUMN node_state.w3_score IS 'Điểm W3 (nghiêng, m12_7); NULL khi kịch bản không có W3.';
COMMENT ON COLUMN node_state.w3_alarm IS 'Alarm thô W3; NULL ở PUKRONGTA.';
COMMENT ON COLUMN node_state.wsr_score IS 'Điểm WSR = min(ws + κ, R72 − r) (m14_4, m15_2).';
COMMENT ON COLUMN node_state.wsr_alarm IS 'Alarm thô WSR; NULL ở PUKRONGTA (không có mưa mm).';
COMMENT ON COLUMN node_state.rain_ok IS 'Mưa 72 h hữu hạn ở ô này; NULL ở PUKRONGTA.';
COMMENT ON COLUMN node_state.health_ok IS 'Health 60 cm và nghiêng VALID, giá trị có mặt (và rain_ok với quy tắc wsr).';
COMMENT ON COLUMN node_state.temporal_class IS 'Lớp thời gian của nút (Low, Medium, High, UNKNOWN); NULL ở PUKRONGTA.';

CREATE TABLE site_level (
    run_id   smallint NOT NULL,
    node_id  text NOT NULL,
    site_id  text NOT NULL,
    ts_utc   timestamptz NOT NULL CONSTRAINT ck_site_level_grid CHECK (mod(extract(epoch FROM ts_utc), 600) = 0),
    level    text NOT NULL CONSTRAINT ck_site_level_level CHECK (level IN (
                 'NORMAL', 'ADVISORY', 'WATCH', 'WARNING', 'DANGER', 'NODE_DEGRADED', 'SPATIAL_UNKNOWN')),
    PRIMARY KEY (run_id, node_id, site_id, ts_utc),
    FOREIGN KEY (run_id, node_id, ts_utc) REFERENCES node_state (run_id, node_id, ts_utc),
    FOREIGN KEY (node_id, site_id) REFERENCES placement (node_id, site_id)
);
COMMENT ON TABLE site_level IS 'Mức ghép (trạng thái hiển thị của prototype, không phải cảnh báo) của nút tại một vị trí ở một ô.';
COMMENT ON COLUMN site_level.run_id IS 'Lần chạy.';
COMMENT ON COLUMN site_level.node_id IS 'Nút.';
COMMENT ON COLUMN site_level.site_id IS 'Vị trí; cùng kịch bản với nút qua placement và node_state.';
COMMENT ON COLUMN site_level.ts_utc IS 'Thời điểm ô 10 phút (UTC).';
COMMENT ON COLUMN site_level.level IS 'Mã mức trong config/warning_config.yaml, do fuse() của m15_1 tính trong m16_1.';

CREATE TABLE episode (
    episode_id   integer PRIMARY KEY,
    run_id       smallint,
    scenario_id  text NOT NULL,
    node_id      text NOT NULL,
    kind         text NOT NULL CHECK (kind IN ('ALARM', 'FS_LT_1')),
    detector     text NOT NULL,
    start_utc    timestamptz NOT NULL,
    end_utc      timestamptz NOT NULL,
    start_bin    integer NOT NULL,
    end_bin      integer NOT NULL,
    n_bins_on    integer NOT NULL CHECK (n_bins_on > 0),
    rule_note    text NOT NULL,
    CHECK ((kind = 'FS_LT_1') = (run_id IS NULL)),
    CHECK (end_utc >= start_utc AND end_bin >= start_bin),
    FOREIGN KEY (run_id, scenario_id) REFERENCES run (run_id, scenario_id),
    FOREIGN KEY (node_id, scenario_id) REFERENCES node (node_id, scenario_id)
);
COMMENT ON TABLE episode IS 'Đợt alarm thô W1/W3/WSR và đợt FS < 1 của mô hình (m16_1_episodes.csv).';
COMMENT ON COLUMN episode.episode_id IS 'Số thứ tự dòng trong m16_1_episodes.csv (từ 1).';
COMMENT ON COLUMN episode.run_id IS 'Lần chạy của đợt alarm; NULL với đợt FS < 1 (đầu ra mô hình, gói ghi QC n/a).';
COMMENT ON COLUMN episode.scenario_id IS 'Kịch bản (chỉ để kiểm khóa ngoại kép).';
COMMENT ON COLUMN episode.node_id IS 'Nút.';
COMMENT ON COLUMN episode.kind IS 'ALARM (đợt alarm thô) hoặc FS_LT_1 (đợt FS < 1 của mô hình m14_2).';
COMMENT ON COLUMN episode.detector IS 'Bộ báo (W1, W3, WSR) hoặc nguồn FS.';
COMMENT ON COLUMN episode.start_utc IS 'Ô đầu tiên của đợt (UTC).';
COMMENT ON COLUMN episode.end_utc IS 'Ô cuối cùng của đợt (UTC).';
COMMENT ON COLUMN episode.start_bin IS 'Chỉ số ô đầu tiên trong chuỗi của nút.';
COMMENT ON COLUMN episode.end_bin IS 'Chỉ số ô cuối cùng.';
COMMENT ON COLUMN episode.n_bins_on IS 'Số ô alarm bật (hoặc số ô FS < 1) trong đợt.';
COMMENT ON COLUMN episode.rule_note IS 'Quy tắc tách đợt, nguyên văn từ gói.';

CREATE TABLE milestone (
    milestone_id      integer PRIMARY KEY,
    run_id            smallint NOT NULL,
    scenario_id       text NOT NULL,
    node_id           text NOT NULL,
    site_id           text,
    milestone_code    text NOT NULL CHECK (milestone_code IN (
                          'T_FS_MINUS_72H', 'R72_GE_80MM_FIRST', 'WSR_ON_FIRST', 'LEVEL_GE_ADVISORY_FIRST', 'T_FS')),
    t_fs_utc          timestamptz NOT NULL,
    window_rule       text NOT NULL,
    bin               integer NOT NULL,
    bin_ts_utc        timestamptz NOT NULL,
    lead_h            double precision NOT NULL,
    value             text,
    health_ok_at_bin  boolean NOT NULL,
    CHECK ((milestone_code = 'LEVEL_GE_ADVISORY_FIRST') = (site_id IS NOT NULL)),
    FOREIGN KEY (run_id, scenario_id) REFERENCES run (run_id, scenario_id),
    FOREIGN KEY (node_id, scenario_id) REFERENCES node (node_id, scenario_id),
    FOREIGN KEY (node_id, site_id) REFERENCES placement (node_id, site_id)
);
COMMENT ON TABLE milestone IS 'Mốc của trang phát lại TT_2017 (m16_1_milestones.csv, m16_1 D5).';
COMMENT ON COLUMN milestone.milestone_id IS 'Số thứ tự dòng trong m16_1_milestones.csv (từ 1).';
COMMENT ON COLUMN milestone.run_id IS 'Lần chạy (quy tắc wsr, một cấu hình QC).';
COMMENT ON COLUMN milestone.scenario_id IS 'Kịch bản (chỉ để kiểm khóa ngoại kép).';
COMMENT ON COLUMN milestone.node_id IS 'Nút.';
COMMENT ON COLUMN milestone.site_id IS 'Vị trí với mốc LEVEL_GE_ADVISORY_FIRST; NULL với các mốc khác.';
COMMENT ON COLUMN milestone.milestone_code IS 'Mã mốc (cột milestone của gói).';
COMMENT ON COLUMN milestone.t_fs_utc IS 't_FS: giờ đầu tiên FS < 1 của mô hình (UTC).';
COMMENT ON COLUMN milestone.window_rule IS 'Cửa sổ tìm mốc, nguyên văn (cột window của gói).';
COMMENT ON COLUMN milestone.bin IS 'Chỉ số ô của mốc trong chuỗi của nút.';
COMMENT ON COLUMN milestone.bin_ts_utc IS 'Thời điểm ô của mốc (UTC).';
COMMENT ON COLUMN milestone.lead_h IS 'Thời gian trước t_FS (giờ) = (b − ô) / 6.';
COMMENT ON COLUMN milestone.value IS 'Giá trị tại mốc dạng chữ như gói: R72 (mm), FS, hoặc mã mức; NULL nếu không có.';
COMMENT ON COLUMN milestone.health_ok_at_bin IS 'health_ok của nút tại ô của mốc.';

CREATE TABLE model_truth (
    node_id             text NOT NULL REFERENCES node,
    ts_utc              timestamptz NOT NULL,
    hour_k              integer NOT NULL,
    bin_end_of_hour     integer NOT NULL,
    fs                  double precision NOT NULL,
    fs_lt_1             boolean NOT NULL,
    in_analysis_season  boolean NOT NULL,
    is_t_fs             boolean NOT NULL,
    t_fs_utc            timestamptz NOT NULL,
    hydrus_run          text NOT NULL,
    config              text NOT NULL,
    provenance          text NOT NULL CONSTRAINT ck_model_truth_provenance CHECK (provenance = 'SIMULATED'),
    source              text NOT NULL,
    PRIMARY KEY (node_id, ts_utc)
);
COMMENT ON TABLE model_truth IS 'FS theo giờ của mô hình HYDRUS m14_2 cho nút TT_2017 (m16_1_truth.parquet); sự thật là FS < 1 của mô hình, không phải sạt lở thật.';
COMMENT ON COLUMN model_truth.node_id IS 'Nút phát lại HYDRUS.';
COMMENT ON COLUMN model_truth.ts_utc IS 'Giờ của giá trị FS (UTC, cột timestamp_utc của gói).';
COMMENT ON COLUMN model_truth.hour_k IS 'Chỉ số giờ k trong mùa.';
COMMENT ON COLUMN model_truth.bin_end_of_hour IS 'Chỉ số ô 10 phút cuối giờ k, 6(k + 1) − 1 (m14_3 D3).';
COMMENT ON COLUMN model_truth.fs IS 'Hệ số an toàn FS của mô hình (cấu hình chính m14_2).';
COMMENT ON COLUMN model_truth.fs_lt_1 IS 'FS < 1 ở giờ này (giá trị của gói).';
COMMENT ON COLUMN model_truth.in_analysis_season IS 'Giờ nằm trong mùa phân tích.';
COMMENT ON COLUMN model_truth.is_t_fs IS 'Giờ này là t_FS.';
COMMENT ON COLUMN model_truth.t_fs_utc IS 't_FS của chuỗi (UTC).';
COMMENT ON COLUMN model_truth.hydrus_run IS 'Tên lần chạy HYDRUS m14_2 (cột run của gói).';
COMMENT ON COLUMN model_truth.config IS 'Cấu hình đất và FS dạng JSON, nguyên văn từ gói.';
COMMENT ON COLUMN model_truth.provenance IS 'Provenance: SIMULATED (đầu ra mô hình).';
COMMENT ON COLUMN model_truth.source IS 'Nguồn tính FS, nguyên văn từ gói.';
