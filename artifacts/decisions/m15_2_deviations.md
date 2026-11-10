# m15_2 deviations

Plan: `artifacts/decisions/m15_2_plan.md` (`ef3893a`). Base: `main` tại `073f55d` (sau merge m14_4). Prototype thử nghiệm, không tuyên bố vận hành. Đây là kiểm tra kỹ thuật của phần port và phần nối, không chấm lại WSR, không đánh giá khả năng cảnh báo.

File này được ghi ngày 2026-11-10, sau khi viết code, chạy dev hai lần và một lần kiểm đường code, trước lần chạy chính thức. D1–D7 do agent ghi, chưa qua duyệt. Không đổi κ, r, ma trận, `fuse()`, QC, health hay ngưỡng nào.

## Đầu vào và code (plan mục 1, 7)

- **D1. Dùng lại m15_1, m14_3, m14_4.** Import, không chép lại:
  - từ `run_m15_1_fusion.py`: `fuse_frame`, `gate_g3` (thứ tự lớp, dùng cho G4), `durations`, `m13_1_equal`, `level_colors`, `ALLOWED_QUARANTINE`, `SCENARIO`, `SITE`, `log`;
  - từ `run_m14_3_detector_truth.py`: `run_table`, `run_series` (qua đó `make_node`), `truth_cells`, `ws_score` (cho G1(a)), `NODE_I0`, `LOOK_H`;
  - từ `run_m14_4_sensor_depth.py`: `check_inputs`, `rain72`, `alarms` (cho G1(b)), `ep_arr`, `R_H`.
  - **Viết lại vì nằm trong thân `main` hay `process_run`, không phải hàm:** khối `ctx` của m14_4 (6 đầu vào: `sim`, `rho`, `vgd`, `gamma_d`, `site_df`, `gpm`), và 3 dòng phát hiện/lead của m14_3 D5 cho G1(c).
  - **Vị trí:** đọc từ `artifacts/results/m15_1/m15_1_node_sites.csv`, không tính lại. Lớp không gian lấy từ cột `class` của file; không đọc lại raster.
- **D2. SHA256 đầu vào.** 45 file, tất cả khớp:
  - 6 file m14_2 và 12 file m14_3 theo manifest (`check_inputs` của m14_4);
  - 13 file m14_4 theo `m14_4_mirror_manifest.json`;
  - 14 file m15_1: m15_1 không có manifest, nên bản mirror trong `artifacts/results/m15_1/` được so với `results/m15_1/`.

## Mưa và nút (plan mục 2, 4)

- **D3. Mưa của WSR.**
  - **Ca A:** `SimNode.rain_input` (mm mỗi ô 10 phút, mưa GPM chia theo simulator, cũng là mưa vào thủy văn thùng của nút), cắt theo `index`.
  - **Ca B:** mưa giờ đầu vào HYDRUS (GPM ngày / 24, như `rain72` của m14_4). Mưa của giờ k được đặt vào ô 6k, ô đầu tiên mang trạng thái cuối giờ k (m14_3 D3). Khi đó `rain_sum` trên 432 ô ở các ô 6k..6k+5 bằng R72 của giờ k trong m14_4. Kiểm trên 3 nút ca B: max |Δ| = 7,7e−12 mm ở mọi ô cả hai đều xác định.
  - **Đầu mùa:** `rain_sum` là NaN cho 431 ô đầu (quy tắc plan mục 1), còn m14_4 cộng các giờ đã có. Alarm vẫn trùng từng ô (G1(b), D7), nên giữ quy tắc plan.
  - **Kênh raindrop** (`rain_raw`) của nút ca B vẫn là mưa ngày / 144 chia đều như `make_node` của m14_3. Đây cũng là `SimNode.rain_input`. Raindrop chỉ báo ướt và không vào WSR.
  - **`rain_provenance`:** khóa tùy chọn trong dict `wsr` (plan chỉ ghi κ, r), mặc định `HISTORICAL_REMOTE_SENSING`. Giá trị lấy từ `temporal_detectors.WSR.rain_provenance` của `warning_config.yaml`.
- **D4. Nút ca B thành `SimNode`** (những chỗ plan để cho deviation).
  - **Mùa:** 14 lần chạy của cấu hình chính (Rosetta Ks × 1, B2′(150), ET = 0). Sự thật là `truth_cells` của m14_3, ô chính (c′ = 5, φ′ = 30, β p50, z = 150). 3 mùa có đợt: TT 2017, TT 2018 (2 đợt), TT 2022. Bốn thời điểm phải khớp `m14_2_w1_lead.csv`; không khớp thì dừng.
  - **Kênh:** `run_series(t, o, ctx, n_nodes=1)` của m14_3, với `sensor` trong module m14_3 được thay tạm bằng một proxy. Proxy giữ nguyên `sensor.draw` và giữ lại toàn bộ đầu ra cùng `p` của `sensor.apply`, vì `make_node` chỉ trả về X và nhãn. Script assert rằng X[:, 2] trùng `x60` của `run_series`.
    - X 20/40/60, độ nghiêng (`Dv` = 0: `tilt0` + nhiễu), nhiệt độ và độ ẩm không khí (từ `p` và `local_hour`), raindrop, `lost`: đều là đầu ra của `sensor.apply`, dài m.
  - **Thời gian:** ô 0 là 1/4 00:00 UTC, bước 10 phút, m = 6 × số giờ HYDRUS. t_FS của giờ k là ô b = 6(k + 1) − 1.
  - **Giờ dừng `SATURATED`:** không áp dụng. Cả 14 lần chạy của cấu hình chính có trạng thái `OK`, nên chuỗi đủ mùa.
  - **Trường khác:** `node_id` `HYD_<vị trí>_<năm>_k0`, seed 140000 + 10r, i = 24, nhánh C, `theta` = 100θ lặp 6 ô, `D` = 0, `failed` = False.
  - **Pipeline:** 3 nút mã 1–3 trong một lần `run_pipeline` với `sim_registry`, như m15_1. Không có ô nào bị cách ly ở cả hai ca (lần kiểm đường code).
  - **Vị trí:** nút ca B (mùa TT) được ghép ở 3 vị trí m15_1 (gần `YenBai_001`, MCC), theo plan mục 4. Vị trí chỉ cho lớp không gian.
  - **Ngưỡng:** W1 ρ = 10, W3 τ = 0,4 từ `config/simulator_v1.yaml` (`YenBai_001`), như m15_1.
- **D5. `node_temporal_states`.**
  - WSR chạy trên `value_60` sau pipeline, cùng đầu vào với W1.
  - **Báo lỗi** (`ValueError`) khi: có `rain_mm` mà không có `wsr`; độ dài `rain_mm` khác `index`; `moisture_rule` ngoài {`w1`, `wsr`}; `wsr` mà không có mưa.
  - Năm cột mới được thêm sau `temporal_class`. Với quy tắc `w1`, có hay không có mưa, mọi cột cũ trùng m15_1 (test G3).

## Gate và mô tả (plan mục 4, 6)

- **D6. Cách tính.**
  - **G1(a):** `ws_score` của `src/` và của m14_3 (x̃₆₀, M, điểm số), NaN-aware, trên X₆₀ của cảm biến và `value_60` sau pipeline, cho mọi nút của cả hai ca. Ở dev chỉ có nút dev.
  - **G1(b):** `wsr` của `src/` và `alarms(...)["WSR_k1_r80"]` của m14_4 trên cùng chuỗi (noiseless và measured) của từng nút ca B, trước pipeline, như m14_4 chấm.
  - **G1(c):** alarm `src/` trên chuỗi measured k = 0 → `episodes` → phát hiện và lead trong [b − 432, b], so với dòng `WSR_k1_r80`, measured, `node_k` 0, ô chính của `m14_4_episodes.csv`.
  - **G1(d):** κ, r, cửa sổ, đường dẫn và SHA256 trong `warning_config.yaml` bằng `m14_4_selected.json`; hằng số cửa sổ WS/mưa của `src/` bằng của m14_3/m14_4. Lệch thì dừng trước khi sinh nút.
  - **G2:** mọi cột của `m15_1_fused_timeline.parquet` trừ `stage`. Thêm 5 file test m13_1/m15_1 (95 test) phải PASS và không khác `main` (`git diff`).
  - **G4:** `gate_g3` của m15_1 cho từng (ca, quy tắc), cộng phép kiểm WSR + `health_ok` → mức ≥ `ADVISORY` dưới quy tắc `wsr`.
  - **Bảng đợt ca B:**
    - "WSR bật (alarm thô)" là `wsr_alarm` của `node_temporal_states` (60 cm sau pipeline, trước khi lọc health). Cột `wsr_on_sensor_series_any` thêm WSR trên chuỗi cảm biến trước pipeline (chuỗi của G1(c)).
    - Mức cao nhất theo `LEVEL_ORDER`; nếu mọi ô là `NODE_DEGRADED` thì ghi `NODE_DEGRADED`.
    - Lead = (b − ô đầu tiên có mức ≥ `ADVISORY` trong cửa sổ) / 6 giờ, theo từng vị trí.
    - Bảng có cả hai quy tắc; nhãn Q15_2b chỉ dùng `wsr`.
  - **`m15_2_wsr_health.csv`:** trên toàn cửa sổ của nút (ca B: 1/4–31/10, không chỉ mùa 1/5–31/10), quy tắc `wsr` (`health_ok` gồm `rain_ok`).
  - **`m15_2_level_durations.csv`:** `durations` của m15_1 cho từng (ca, quy tắc), cộng các dòng `wsr_minus_w1`.

## Dev và kiểm đường code (plan mục 4)

- **D7. Dev, lần 1 và 2; kiểm đường code.**
  - **Nút dev:** S1_9974 (seed 9974). G2 cần đúng seed S1, nên dev không dùng seed riêng như m15_1. Nút được sinh đủ 60 ngày rồi cắt envelope ở 30 ngày trước pipeline, để 30 ngày đầu là cùng một nút.
  - **Lần dev 1:** G1(a), G1(d), G3, G5 PASS; G2 FAIL.
    - 192 ô × 3 vị trí khác nhau, chỉ ở `health_60` và `health_tilt` (m15_1 `FAILED`, dev `MISSING`). Đó là 32 h cuối của đoạn cắt (13/7 16:00 – 14/7 23:50), lúc nút mất mọi gói.
    - **Nguyên nhân:** lưới m12_6 dừng ở gói nhận cuối, nên bản cắt không có dòng pipeline ở đó. `level`, `health_ok` và mọi cột khác trùng nhau.
  - **Sửa:** ở dev, G2 so đến gói nhận cuối của đoạn cắt (phần chung). G2 chính thức so đủ 60 ngày, không cắt.
  - **Lần dev 2:** G1(a), G1(d), G2 (12 384 dòng), G3, G5 PASS. G4 là `NOT_APPLICABLE`.
  - **Kiểm đường code** (`--stage smoke`, như m14_3/m14_4 D7):
    - đủ ca A và ca B, với sự thật giả (giờ 1440 của mỗi mùa, khoảng 30/5);
    - ra `results/_m15_2_smoke` (gitignored), đã xóa;
    - kết quả gate: G1(a), (b), (d) PASS; G1(c) FAIL như dự kiến (thời điểm giả không có trong m14_4); G2 PASS trên đủ 60 ngày (77 760 dòng); G3, G4, G5 PASS. G1(b): 6/6 chuỗi, 0 ô lệch.
    - Mức ghép quanh các đợt FS < 1 thật không được xem. Bảng đợt và nhãn của lần này là của thời điểm giả, không dùng. Dòng log có in nhãn giả (`WSR_NOT_ON`), nhãn này không mang thông tin về đợt thật.
  - **Code:** nhánh `smoke` vẫn nằm trong script, không chạy ở lần chính thức. Thư mục tạm `results/_m15_2_dev` đã xóa. Thời gian chạy: dev 25 s, kiểm đường code 70 s.

## Sau lần chạy chính thức (2026-11-10)

- **D8. Vẽ lại hình, chỉ bố cục.** Lần chạy chính thức (`45107b1`, 55 s): G1–G5 PASS. Trong `m15_2_fig_episodes.png`, chú thích màu đè lên dòng ghi chú cuối hình.
  - Thêm `--figure`: vẽ lại hình từ `m15_2_fused_timeline.parquet` của lần chạy chính thức, với FS từ `truth_cells` của m14_3 như lúc chạy. Không sinh lại nút, pipeline, bộ báo hay mức nào.
  - Chỉ đổi vị trí chú thích và lề dưới. Không chạy lại lần chạy chính thức.
