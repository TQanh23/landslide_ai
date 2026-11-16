# m16_1 plan: gói dữ liệu cho dashboard thử nghiệm

Ngày: 2026-11-16. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m16_1_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `107698b` (sau m12_30). Bản nháp: `/mnt/project-files/plans/m16_dashboard_plan_draft.md`, Quynh chốt ba mặc định ngày 16/11. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA mới. Giả định: không có linh kiện lab.

Không sửa: `src/` (chỉ gọi); `config/simulator_v1.yaml`; `thresholds.py`; `warning_config.yaml`; ma trận và `fuse()`; script và kết quả m12_x, m13_x, m14_x, m15_x; file lsa2_x; `satelite_data/data/`, `data/`. Không chạy HYDRUS. Không chọn lại ngưỡng nào.

Provenance: nút mô phỏng và nút phát lại HYDRUS là `SIMULATED_SENSOR`; Pukrongta là `THIRD_PARTY_SENSOR` (truyền: `SIMULATED_REPLAY`, như m12_6); mưa GPM là `HISTORICAL_REMOTE_SENSING`; bản đồ lsa2_8 và điểm sạt là `HISTORICAL_EVENT`; h, θ, FS của HYDRUS là đầu ra mô hình m14_2.

## 0. Vì sao có m16_1

Dashboard (m16_2) là nơi cả chuỗi bản đồ → nút → QC/health → bộ báo → ghép chạy liền một mạch. Để lỗi số liệu không lẫn với lỗi giao diện, m16_1 dựng sẵn mọi chuỗi dashboard cần và kiểm chúng khớp các artifact đã có. Dashboard chỉ đọc gói này. m16_1 không tạo kết quả khoa học mới, trừ một chỗ ghi rõ ở mục 2 (mức ghép của nút TT tại Trạm Tấu).

## 1. Ba kịch bản (chốt trước)

Mỗi kịch bản chạy với hai cấu hình QC: `PLACEHOLDER_UNCALIBRATED` và `CALIBRATED_THIRD_PARTY_M12_30` (qua `run_pipeline(..., thresholds=...)`), và hai quy tắc độ ẩm: `wsr` (chính) và `w1` (so sánh). W1 ρ, W3 τ lấy từ `config/simulator_v1.yaml` (`YenBai_001`); WSR κ = 1, r = 80 mm từ `warning_config.yaml`, như m15_2.

1. **`TT_2017` (kịch bản chính):** nút `HYD_TT_2017_k0` của m15_2 ca B (dựng bằng hàm của `run_m15_2_wsr_fusion.py`), mùa 1/4–31/10/2017, mưa giờ HYDRUS đặt vào ô như m15_2 D3. Vị trí: 3 pixel lsa2_8 lớp 1, 2, 3 hợp lệ, trong miền huấn luyện, gần tâm điểm sạt Trạm Tấu nhất (lon 104.37453, lat 21.52829, `m14_2_sites.csv`), dùng `SpatialLayer.nearest_valid` như `node_sites` của m15_1. Kèm FS theo giờ của cấu hình chính m14_2 (c′ = 5, φ′ = 30, β p50, z = 150) tính bằng hàm của m14_3, và t_FS.
2. **`MCC_S1`:** 3 nút S1 của m13_1 tại 3 vị trí của `m15_1_node_sites.csv`, mưa `SimNode.rain_input`. Có W3.
3. **`PUKRONGTA`:** Node1, Node2 dựng envelope và qua `run_pipeline` đúng như m12_6 (hàm của `run_m12_6_ingestion_replay.py`). Không có vị trí trong Yên Bái: không ghép, không có lớp không gian, không có WSR (không có mưa mm). Chỉ có QC, health, W1 nếu chuỗi 60 cm cho phép.

## 2. Đầu ra (`results/m16_1/`)

- `m16_1_timeline.parquet`: kịch bản × QC × quy tắc × nút × vị trí × ô 10 phút. Cột: giá trị 20/40/60 cm, nghiêng, mưa 10 phút và 72 h, cờ QC và health của từng kênh, `ws_score`, M(t), điểm và alarm W1/W3/WSR, `health_ok`, lớp thời gian, lớp không gian, mức ghép, `provenance`, `rain_provenance`, `spatial_provenance`, `qc_thresholds`, `scenario`. Pukrongta: cột ghép để trống, `spatial_class` = `NONE`.
- `m16_1_truth.parquet`: FS theo giờ và t_FS của `TT_2017` (đầu ra mô hình).
- `m16_1_sites.geojson`: vị trí nút, lớp, cờ ngoài miền, kịch bản.
- `m16_1_map.png` và `m16_1_map_bounds.json`: lsa2_8 lớp 1–3 tô theo màu `warning_config.yaml`, chiếu sang WGS84, đủ nhỏ để Folium vẽ.
- `m16_1_episodes.csv`: đợt FS < 1 và đợt báo (`episodes` của `detectors.py`) theo kịch bản × QC × quy tắc × nút.
- `m16_1_milestones.csv`: mốc của trang phát lại `TT_2017` (t_FS − 72 h; ô đầu tiên R72 ≥ 80 mm; ô WSR bật đầu tiên trong cửa sổ; ô đầu tiên mức ≥ `ADVISORY` ở từng vị trí; t_FS), cho cả hai cấu hình QC.
- `m16_1_level_durations.csv`, `m16_1_gate_result.json`, `m16_1_environment.json`, `m16_1_experiment_config.json`, `m16_1_run_log.txt`, `m16_1_report.md` (tối đa 1 trang, tiếng Việt).

Kết quả mới duy nhất: mức ghép của `TT_2017` tại vị trí Trạm Tấu (m15_2 đặt nút này gần `YenBai_001`). Report ghi số này là mô tả, không có verdict.

## 3. Gate

- G1: SHA256 mọi đầu vào khớp manifest (m12_30, m14_2, m14_3, m14_4, m15_1, m15_2, lsa2_8, Pukrongta).
- G2: `MCC_S1`, QC placeholder, cả hai quy tắc, trùng `m15_2_fused_timeline.parquet` ca A trên mọi cột chung (NaN-aware).
- G3: `MCC_S1` và nút `TT_2017` với dict m12_30 tái lập tỷ lệ `health_ok`, `NODE_DEGRADED` và nhãn QC 60 cm của `m12_30_m15_2_rerun.csv` và `m12_30_s1_fusion.csv` (chỉ phần không phụ thuộc vị trí với `TT_2017`).
- G4: `TT_2017`: t_FS = 2017-10-10 22:00 UTC; alarm WSR trước pipeline trùng m15_2 G1(b); phát hiện và lead trùng `m14_4_episodes.csv`.
- G5: `PUKRONGTA`, QC placeholder: số ô theo cờ QC và theo health của từng node × sensor trùng `m12_6_qc_summary.csv` và `m12_6_health_summary.csv` (m12_6 chỉ mirror bảng tổng hợp).
- G6: ở mọi kịch bản có ghép, cùng chuỗi nút thì mức ở lớp 1 ≥ lớp 2 ≥ lớp 3 (trừ `NODE_DEGRADED`), như G4 của m15_2; 3 vị trí `TT_2017` đúng lớp và trong miền.
- G7: mọi dòng có `provenance` hợp lệ theo invariant 4; không dòng nào trộn nhãn. `pytest tests/` và smoke test PASS.
- Mọi kiểm thứ tự trong log dùng bộ đếm tăng dần, không dùng `time.time()` (bài học m14_4 D7, m12_30 D5).

Dev: `MCC_S1`, 1 nút, 30 ngày, QC placeholder; kiểm G1, G2 trên phần chung, G7. Rồi ghi deviation, commit, chạy chính thức một lần.

## 4. Giới hạn (chốt trước)

- Mọi giới hạn của m14_4, m15_2 và m12_30 áp dụng. Dict m12_30 chỉ có căn cứ từ Node2 Pukrongta, bắt lỗi kẹt chậm (khoảng 23 h).
- Đặt nút `TT_2017` tại Trạm Tấu dùng mưa và đất của chính Trạm Tấu (m14_2) nhưng nhiễu cảm biến và ngưỡng W1/W3 của `YenBai_001`.
- Pukrongta là dữ liệu Thái Lan, mùa khô; chỉ dùng để cho thấy QC/health trên chuỗi đo thật.
- Mức ghép là trạng thái hiển thị của prototype, không phải cảnh báo.

Mirror sang `artifacts/results/m16_1/` (file > 10 MB chỉ ghi SHA256 trong manifest), `artifacts/gates/`, `reports/`.
