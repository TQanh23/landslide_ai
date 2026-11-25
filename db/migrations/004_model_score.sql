-- m16_5 (artifacts/decisions/m16_5_plan.md section 3; deviation D1: number 004, 003 is mv_node_part of m16_4 A1).
-- The HGB of m14_5 run in shadow mode next to WSR. These two tables store the m16_5 pack values and compute nothing.
-- No view, materialized view or key joins them to site_level, node_state, mv_node_part or v_node_timeline:
-- HGB never enters the display level.

CREATE TABLE model (
    model_id          text PRIMARY KEY,
    milestone         text NOT NULL CONSTRAINT ck_model_milestone CHECK (milestone = 'm14_5'),
    name              text NOT NULL,
    tau               double precision NOT NULL CHECK (tau > 0 AND tau < 1),
    manifest_sha256   text NOT NULL CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$'),
    features          jsonb NOT NULL CHECK (jsonb_typeof(features) = 'array'),
    role              text NOT NULL CONSTRAINT ck_model_role CHECK (role = 'SHADOW'),
    output_type       text NOT NULL CONSTRAINT ck_model_output_type CHECK (output_type = 'MODEL_OUTPUT'),
    input_provenance  text NOT NULL CONSTRAINT ck_model_input_provenance CHECK (input_provenance = 'SIMULATED_SENSOR')
);

CREATE TABLE model_score (
    model_id  text NOT NULL REFERENCES model (model_id),
    node_id   text NOT NULL REFERENCES node (node_id),
    ts_utc    timestamptz NOT NULL CONSTRAINT ck_model_score_grid CHECK (mod(extract(epoch FROM ts_utc), 600) = 0),
    hour_k    integer NOT NULL CHECK (hour_k >= 0),
    p         double precision CONSTRAINT ck_model_score_p CHECK (p IS NULL OR (p >= 0 AND p <= 1)),
    score     double precision,
    alarm     boolean NOT NULL,
    PRIMARY KEY (model_id, node_id, ts_utc),
    CONSTRAINT ck_model_score_p_score CHECK ((p IS NULL) = (score IS NULL))
);

COMMENT ON TABLE model IS 'Mô hình chạy song song (m16_5): HGB của m14_5, chỉ để so sánh với WSR, không dùng cho mức hiển thị.';
COMMENT ON COLUMN model.model_id IS 'Mã mô hình (m14_5_HGB_t27).';
COMMENT ON COLUMN model.milestone IS 'Milestone huấn luyện mô hình (m14_5).';
COMMENT ON COLUMN model.name IS 'Tên mô hình (HGB: HistGradientBoosting, trung bình xác suất của 5 seed).';
COMMENT ON COLUMN model.tau IS 'Ngưỡng τ chính i = 27 của m14_5_selected.json; alarm khi p − τ ≥ 0.';
COMMENT ON COLUMN model.manifest_sha256 IS 'SHA256 của results/m14_5/m14_5_model_manifest.json.';
COMMENT ON COLUMN model.features IS 'Danh sách 21 đặc trưng theo thứ tự (bằng feature_names_in_ của 5 mô hình, invariant 7).';
COMMENT ON COLUMN model.role IS 'Vai trò: chỉ SHADOW (chạy song song, không đi vào fuse() hay mức).';
COMMENT ON COLUMN model.output_type IS 'Loại đầu ra: MODEL_OUTPUT (xác suất của mô hình, không phải số đo).';
COMMENT ON COLUMN model.input_provenance IS 'Provenance của chuỗi đầu vào: SIMULATED_SENSOR.';

COMMENT ON TABLE model_score IS 'Điểm HGB theo ô 10 phút của nút (m16_5_model_score.parquet); đọc bởi dashboard, không nối vào mức.';
COMMENT ON COLUMN model_score.model_id IS 'Mô hình (khóa ngoại tới model).';
COMMENT ON COLUMN model_score.node_id IS 'Nút (khóa ngoại tới node).';
COMMENT ON COLUMN model_score.ts_utc IS 'Thời điểm ô 10 phút (UTC, đúng lưới 10 phút).';
COMMENT ON COLUMN model_score.hour_k IS 'Chỉ số giờ k của mùa HYDRUS (ô b thuộc giờ b // 6).';
COMMENT ON COLUMN model_score.p IS 'Xác suất HGB của giờ k, chỉ có tại ô cuối giờ b = 6k + 5; NULL ở ô khác.';
COMMENT ON COLUMN model_score.score IS 'p − τ tại cùng ô; NULL ở ô khác.';
COMMENT ON COLUMN model_score.alarm IS 'Alarm HGB sau hold_alarm (giữ quyết định cuối giờ đến ô cuối giờ sau).';
