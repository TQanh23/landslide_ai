# m13_1 deviations

Plan: `artifacts/decisions/m13_1_plan.md` (`d3313ed`, PR #26). Base: `main` sau merge m12_14 (PR #27, `00dd5bb`; file m12_14 khớp `e4780a5`). Prototype thử nghiệm, không tuyên bố vận hành; không có nội dung LSA.

D1 và D2 được Quynh duyệt ngày 2026-10-29 và được commit trước khi viết code.

## Nguồn số và ngưỡng

- **D1. Nguồn số m12_14.** Plan mục 2 ghi đọc tham số theo điểm từ `results/m12_14/`. Thay vào đó đọc từ `artifacts/results/m12_14/`, bản sao có trên GitHub, nên chạy được cả trên cloud. Khi có `results/m12_14/` trên máy thì kiểm SHA256 hai bản giống nhau; ngày 2026-10-29 cả 16 file trùng nhau. Nguồn cụ thể:
  - m_drain, m_deep: `m12_14_calibration.json` → `Q14a.per_site`. Yên Bái 0,7943 / 3,9811 `CALIBRATED`; Lai Châu 0,7943 / 7,9433 `PARTIAL`; Sơn La 10,0 / 3,9811 `FAILED`. `verdict` từng điểm được ghi vào `config/simulator_v1.yaml`. Kịch bản chỉ dùng điểm `CALIBRATED`.
  - ngưỡng: `m12_14_thresholds.json`.
- **D2. Ngưỡng nào.** Dùng ngưỡng riêng điểm của nhánh C, `per_site.C.YenBai_001`: W1 ρ = 10, W3 τ = 0,4. Không dùng ngưỡng gộp (`pooled.C`: W1 = 9). Lý do: kịch bản S1 và m15_1 đều ở Yên Bái. G3 (kiểm bộ báo) chạy lại với cả hai bộ ngưỡng, gộp và riêng điểm, và so với số tương ứng của m12_14.

## Ghi sau khi viết code và chạy dev, trước lần chạy chính thức (2026-10-29)

D3–D11 do agent ghi, chưa qua duyệt. Đây là các chỗ plan không nói rõ, hoặc chỗ code khác chữ của plan. Code đã chạy dev một lần (D11): G1–G5 PASS ngay lần đầu, không sửa code sau khi xem kết quả dev. Không tham số, ngưỡng hay quy tắc nào được chọn hoặc đổi.

### G1 (plan mục 3)

- **D3. 12 seed của G1 và cách dựng fixture.** Plan ghi "4 seed mỗi điểm, lấy từ TEST m12_14" mà không có quy tắc chọn. Quy tắc dùng: với mỗi điểm, xếp seed TEST tăng dần, lấy 2 seed đầu tiên bị phá hủy ở nhánh C và 2 seed đầu tiên không bị phá hủy. Kết quả là 8564, 8565, 8566, 8567, 8568, 8569, 8570, 8588, 8595, 8597, 8631, 8634; 6 trong 12 nút bị phá hủy ở C, 9 ở P.
  - Fixture được dựng bằng code của script m12_14 (`make_node14` → `make_node13` → `make_node_11` → `simulate_node_vn`), nhánh P và C, sau các kiểm đầu vào như m12_14: SHA256 GPM, và noise ranges ước lượng lại trên nửa TRAIN Pukrongta phải bằng `m12_7_sim_check.json`.
  - CAL không chạy lại. m lấy từ `m12_14_calibration.json` và `STATE["cal_done"]` được đặt bằng tay.
  - Tham số của cả 24 nút được so với `m12_14_sim_params.csv` của lần chạy chính thức trước khi ghi, và khớp hết.
  - Fixture có thêm một nút mưa Markov (SIM3000, nút TRAIN m12_7, nhánh P). Nút này chỉ dùng cho pytest, không tính vào G1.
  - Fixture nằm ở `tests/fixtures/m13_1_golden/` (khoảng 4,8 MB, float64 để so đúng từng giá trị), kèm `manifest.json` có SHA256.
- **D4. Trường so và mốc thời gian.** G1 so θ, D, X, nhãn, raindrop, tilt, nhiệt độ, độ ẩm không khí, mưa đầu vào, t_f, `failed` và mọi tham số trừ `node_id`.
  - Script đặt ô 0 ở 2025-01-01 00:00 UTC (`SIM_START`). Với mưa GPM, `src` mặc định đặt ô 0 ở ngày đầu cửa sổ lúc 00:00 UTC, để chuỗi phát lại mang ngày thật.
  - G1 đặt `start_utc = SIM_START` để so được cả `t_f_utc`. Dao động ngày đêm chỉ phụ thuộc số thứ tự ô, nên mốc thời gian không đổi giá trị nào.

### Cấu trúc code (plan mục 2)

- **D5. Phần thêm ngoài danh sách của plan.**
  - `params.load_simulator_config`, `params.branch_soil` (bằng `branch_cfg` của m12_13).
  - `rain.load_gpm` (kiểm SHA256 LF với `config/simulator_v1.yaml`), `rain.window_start` (quy tắc cửa sổ m12_10), `rain.markov_draws`.
  - Lớp `NodeConfig` và hàm `scenario_configs` trong `node.py`.
  - `sensor.py` tách lớp cảm biến thành `draw` (mọi lần rút, đúng thứ tự m12_7) và `apply`.
  - `detectors.py` có thêm `layer0`, `compensate`, `baseline`, `hold_alarm`, `episode_starts`.
  - `constrain` báo lỗi bằng `ValueError` thay vì `SystemExit`.
  - Plan chỉ đưa bộ báo vào `src`, không đưa phần chấm điểm. Vì vậy G3 chấm báo động của `src` bằng hàm không đổi của script: `m8.danger_events`, `m8.score_events`, `m8.aggregate_rel`, `m7.score_node`, `m7.aggregate`.

### G3, G4 (plan mục 3)

- **D7. Số đối chiếu của G3.** Với ngưỡng gộp (`pooled.C`: W1 9, W3 0,4), so với ba file:
  - `m12_14_summary.csv`: nhánh C, phạm vi ALL và từng điểm; số sự kiện, phát hiện, lead, số đợt báo giả, FA/30 ngày.
  - `m12_14_warning_events.csv`: từng sự kiện của W1.
  - `m12_14_warning_nodes.csv`: từng nút của W1 và W3.

  Với ngưỡng riêng điểm (D2), so với `m12_14_transfer_matrix.csv` (nhánh C, cả 9 ô A→B), vì `summary.csv` chỉ có ngưỡng gộp. Ma trận không có số đợt báo giả, nên so FA/30 ngày. Nút TEST là 96 nút của m12_14 (`m13.windows13`), dựng lại bằng `src`.
- **D8. Chi tiết G4.**
  - `to_envelopes`: một envelope cho mỗi ô không mất gói; `received_at` là giờ của ô; `obs_age_s = 0`; `seq` là số ô mod 65536; không có `rssi` và `snr`.
  - Registry dựng trong code (`sim_registry`), vì `config/iot_node_registry.yaml` chỉ có Node1 và Node2 và không được sửa.
  - Các kênh v2 không mô phỏng (rotation_y/z, acceleration_x/y/z, vibration_raw) mang giá trị sentinel nên là MISSING ở mọi ô, và được báo riêng. `to_long_v2` chỉ xuất 7 kênh có mô phỏng.
  - Phép so "số ô MISSING = số ô mất gói" tính, cho mỗi kênh có mô phỏng, các ô mất gói nằm giữa gói nhận đầu và gói nhận cuối. Ô mất trước gói đầu hoặc sau gói cuối không nằm trên lưới (quy tắc lưới m12_6), nên được đếm riêng.
  - 6 nút G4 thuộc nhánh C, điểm lần lượt theo vòng, năm 2017–2022.

### Kịch bản và seed (plan mục 4)

- **D6. Cửa sổ S1.** Plan ghi từ 2017-06-15 đến 2017-08-14 là "60 ngày", nhưng khoảng đó là 61 ngày. Simulator dùng 60 ngày (8640 ô), nên cửa sổ là 2017-06-15 đến 2017-08-13; ngày 2017-08-02 là ngày thứ 48.
  - Phép kiểm khoảng cách lấy tâm là trung bình lon/lat của các điểm `district == "Mu Chang Chai"` trong `artifacts/results/lsa2_5/lsa2_5_explore_20170802_positives.parquet`, đo geodesic WGS84 tới điểm GPM đọc từ file. Phép kiểm chạy trước khi sinh nút.
  - S2 bị bỏ vì không có file GPM Trạm Tấu trong `satelite_data/data/gpm_imerg_csv/`.
- **D10. Seed mới.** Mọi nút dùng i trong 24–39 như m12_13 và m12_14, nên không rơi vào dải tham số TEST_OUT.
  - G2: 100 nút, base 9700 + 20j (j = 0–6), lấy 100 nút đầu (9724–9847).
  - G4: 9924–9929. S1: 9974–9976. Dev: 9600 + i (9624–9639).
  - Đã kiểm không trùng: `USED_SEEDS` của m12_13 và m12_14, các tập CAL/VAL/TEST/EVENT của m12_13 và m12_14, seed dev của m12_14, và các tập mà m12_15–m12_23 dùng lại (3000–3047, 5000–7047, 8024–8247, 9000–9047).
  - Nút G2 ở nhánh C với m của từng điểm, cả điểm `PARTIAL` và `FAILED`. G2 là kiểm vật lý, không phải kịch bản. Điểm đi theo k mod 3, năm 2010–2023 lần lượt, cửa sổ theo quy tắc m12_10.

### Smoke test và chạy dev

- **D9. Assert của smoke test.** Assert cũ của `scratch/test_src_imports.py` đòi `len == 6`, có cột `tilt` và cột `displacement`, nên không còn đúng với bảng v2.
  - Assert mới: 6 mốc thời gian, có `rotation_x`, không có `pressure` hoặc `displacement`, provenance là `SIMULATED_SENSOR`, và `validate_long_v2` qua.
  - `generate_simulated_node_stream` thêm hai tham số tùy chọn `seed_base` và `i` (mặc định 0 và 24, mưa Markov, nhánh P), và trả về `periods` ô đầu tiên.
- **D11. Chạy dev.** G1 so trên fixture dev (seed 9624–9635, năm 2017–2018), dựng bằng cùng builder với `--stage dev` vào scratch. G2 chạy trên 16 nút, G4 trên 6 nút, với seed 9600 + i. G3 giống hệt ở dev và chính thức, vì nó tái lập số cố định của m12_14 và không chọn gì. S1 chỉ chạy ở lần chính thức. Kết quả dev nằm ở scratch, ngoài `results/`.
