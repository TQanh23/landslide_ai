-- m16_4 amendment A1 (artifacts/decisions/m16_4_plan_amendment_A1.md mục 2): bản lưu phép nối phần cột nút của
-- v_node_timeline; chỉ nối và đổi tên cột như 002_views.sql, không tính bộ báo, mức hay ngưỡng.

-- Một dòng mỗi (lần chạy, nút, ô) của node_state. Cột: run_id rồi các cột của v_node_timeline trừ 5 cột vị trí
-- (site_id, spatial_class, outside_training_domain, level, spatial_provenance), cùng tên và thứ tự (TL_COLUMNS).
CREATE MATERIALIZED VIEW mv_node_part AS
SELECT ns.run_id,
       r.scenario_id                         AS scenario,
       r.qc_config_id                        AS qc_thresholds,
       r.rule,
       ns.node_id,
       ns.ts_utc                             AS "timestamp",
       d20.value                             AS value_20,
       d40.value                             AS value_40,
       d60.value                             AS value_60,
       dtl.value                             AS value_tilt,
       nr.rain_10min,
       nr.rain_72h,
       q20.quality_flag                      AS quality_flag_20,
       q40.quality_flag                      AS quality_flag_40,
       q60.quality_flag                      AS quality_flag_60,
       qtl.quality_flag                      AS quality_flag_tilt,
       q20.health                            AS health_20,
       q40.health                            AS health_40,
       q60.health                            AS health_60,
       qtl.health                            AS health_tilt,
       ns.ws_xt60,
       ns.ws_m                               AS "ws_M",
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
JOIN run r        ON r.run_id = ns.run_id
JOIN scenario sc  ON sc.scenario_id = r.scenario_id
JOIN node n       ON n.node_id = ns.node_id
LEFT JOIN (SELECT se.node_id, x.ts_utc, x.value FROM sensor se JOIN reading x ON x.sensor_id = se.sensor_id
           WHERE se.channel = '20') d20 ON d20.node_id = ns.node_id AND d20.ts_utc = ns.ts_utc
LEFT JOIN (SELECT se.node_id, x.ts_utc, x.value FROM sensor se JOIN reading x ON x.sensor_id = se.sensor_id
           WHERE se.channel = '40') d40 ON d40.node_id = ns.node_id AND d40.ts_utc = ns.ts_utc
LEFT JOIN (SELECT se.node_id, x.ts_utc, x.value FROM sensor se JOIN reading x ON x.sensor_id = se.sensor_id
           WHERE se.channel = '60') d60 ON d60.node_id = ns.node_id AND d60.ts_utc = ns.ts_utc
LEFT JOIN (SELECT se.node_id, x.ts_utc, x.value FROM sensor se JOIN reading x ON x.sensor_id = se.sensor_id
           WHERE se.channel = 'tilt') dtl ON dtl.node_id = ns.node_id AND dtl.ts_utc = ns.ts_utc
LEFT JOIN (SELECT se.node_id, x.qc_config_id, x.ts_utc, x.quality_flag, x.health
           FROM sensor se JOIN qc_result x ON x.sensor_id = se.sensor_id WHERE se.channel = '20') q20
       ON q20.node_id = ns.node_id AND q20.qc_config_id = r.qc_config_id AND q20.ts_utc = ns.ts_utc
LEFT JOIN (SELECT se.node_id, x.qc_config_id, x.ts_utc, x.quality_flag, x.health
           FROM sensor se JOIN qc_result x ON x.sensor_id = se.sensor_id WHERE se.channel = '40') q40
       ON q40.node_id = ns.node_id AND q40.qc_config_id = r.qc_config_id AND q40.ts_utc = ns.ts_utc
LEFT JOIN (SELECT se.node_id, x.qc_config_id, x.ts_utc, x.quality_flag, x.health
           FROM sensor se JOIN qc_result x ON x.sensor_id = se.sensor_id WHERE se.channel = '60') q60
       ON q60.node_id = ns.node_id AND q60.qc_config_id = r.qc_config_id AND q60.ts_utc = ns.ts_utc
LEFT JOIN (SELECT se.node_id, x.qc_config_id, x.ts_utc, x.quality_flag, x.health
           FROM sensor se JOIN qc_result x ON x.sensor_id = se.sensor_id WHERE se.channel = 'tilt') qtl
       ON qtl.node_id = ns.node_id AND qtl.qc_config_id = r.qc_config_id AND qtl.ts_utc = ns.ts_utc
LEFT JOIN node_rain nr ON nr.node_id = ns.node_id AND nr.ts_utc = ns.ts_utc
WITH NO DATA;

CREATE UNIQUE INDEX ux_mv_node_part_slice ON mv_node_part (scenario, qc_thresholds, rule, node_id, "timestamp");

COMMENT ON MATERIALIZED VIEW mv_node_part IS 'Bản lưu phép nối phần cột nút của v_node_timeline (một dòng mỗi lần chạy, nút, ô của node_state; không có 5 cột vị trí); src/db/load.py làm mới sau mỗi lần nạp; không tính lại giá trị nào (m16_4 A1).';
COMMENT ON INDEX ux_mv_node_part_slice IS 'Một dòng mỗi (kịch bản, bộ QC, quy tắc, nút, ô); dashboard đọc một lát theo chỉ mục này (m16_4 A1).';
