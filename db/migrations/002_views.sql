-- m16_4 (artifacts/decisions/m16_4_plan.md mục 2): view chỉ nối và đếm, không tính bộ báo, mức hay ngưỡng.

-- Dựng lại m16_1_timeline.parquet: cùng tên cột, cùng thứ tự (42 cột, m16_4 deviation D1).
-- Nút có vị trí: một dòng mỗi (lần chạy, nút, vị trí, ô); PUKRONGTA: một dòng mỗi ô, site_id NULL, spatial_class NONE.
CREATE VIEW v_node_timeline AS
SELECT r.scenario_id                         AS scenario,
       r.qc_config_id                        AS qc_thresholds,
       r.rule,
       ns.node_id,
       sl.site_id,
       COALESCE(si.spatial_class, 'NONE')    AS spatial_class,
       si.outside_training_domain,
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
       sl.level,
       n.provenance,
       sc.transmission,
       sc.rain_provenance,
       sc.rain_source,
       si.spatial_provenance,
       sc.source_scenario,
       r.stage
FROM node_state ns
JOIN run r        ON r.run_id = ns.run_id
JOIN scenario sc  ON sc.scenario_id = r.scenario_id
JOIN node n       ON n.node_id = ns.node_id
-- each channel is a subquery sensor JOIN reading / qc_result, so node_id = const reaches the primary keys
-- (an index range per sensor instead of hashing the whole table; m16_4 deviation D14)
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
LEFT JOIN site_level sl ON sl.run_id = ns.run_id AND sl.node_id = ns.node_id AND sl.ts_utc = ns.ts_utc
LEFT JOIN site si ON si.site_id = sl.site_id;

COMMENT ON VIEW v_node_timeline IS 'Dựng lại m16_1_timeline.parquet (42 cột, cùng tên và thứ tự) bằng phép nối; không tính lại giá trị nào.';

-- Số ô và số giờ mỗi mức theo (lần chạy, nút, vị trí) và theo (lần chạy, ALL = mọi nút, vị trí), gồm mức có 0 ô.
-- Danh sách mức và thứ tự là của config/warning_config.yaml (tests/db/test_schema.py so với nguồn).
CREATE VIEW v_level_durations AS
WITH lv(level, level_rank) AS (
    VALUES ('NORMAL', 1), ('ADVISORY', 2), ('WATCH', 3), ('WARNING', 4), ('DANGER', 5),
           ('NODE_DEGRADED', 6), ('SPATIAL_UNKNOWN', 7)
), cnt AS (
    SELECT run_id, node_id, site_id, level, count(*) AS n
    FROM site_level GROUP BY run_id, node_id, site_id, level
    UNION ALL
    SELECT run_id, 'ALL', site_id, level, count(*)
    FROM site_level GROUP BY run_id, site_id, level
), tot AS (
    SELECT run_id, node_id, site_id, sum(n)::bigint AS n_bins_total
    FROM cnt GROUP BY run_id, node_id, site_id
)
SELECT t.site_id,
       si.spatial_class,
       t.node_id,
       lv.level,
       COALESCE(c.n, 0)::bigint                                  AS n_bins,
       COALESCE(c.n, 0)::double precision / 6                    AS hours,
       COALESCE(c.n, 0)::double precision / t.n_bins_total       AS share,
       t.n_bins_total,
       r.rule,
       r.scenario_id                                             AS scenario,
       r.qc_config_id                                            AS qc_thresholds,
       t.run_id,
       lv.level_rank
FROM tot t
CROSS JOIN lv
JOIN run r   ON r.run_id = t.run_id
JOIN site si ON si.site_id = t.site_id
LEFT JOIN cnt c ON c.run_id = t.run_id AND c.node_id = t.node_id AND c.site_id = t.site_id AND c.level = lv.level;

COMMENT ON VIEW v_level_durations IS 'Thời lượng mỗi mức (số ô, giờ = ô / 6, tỷ lệ) theo lần chạy, nút (và ALL), vị trí; phải trùng m16_1_level_durations.csv.';
