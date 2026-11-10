# m15_2 plan: đưa WSR vào `src/temporal/warning` và nối vào lớp ghép

Ngày: 2026-11-10. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m15_2_deviations.md` và commit trước khi chạy tiếp. Base: `main` sau khi merge m14_4 (cần `artifacts/results/m14_4/m14_4_selected.json` và `run_m14_4_sensor_depth.py` trên `main`; chưa có thì dừng). Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA mới.

Không sửa: `src/iot/`; `config/simulator_v1.yaml`; `src/iot/quality/thresholds.py`; ma trận và `fuse()` trong `matrix_fusion.py`; mọi file lsa2_x; kết quả m12_x, m13_x, m14_x, m15_1; các script m14_x (chỉ import); dữ liệu trong `satelite_data/data/` và `data/m14_2/`. Không chạy HYDRUS. Các hàm sẵn có của `detectors.py` và hành vi mặc định của `node_temporal_states` giữ nguyên từng giá trị.

Provenance: nút là `SIMULATED_SENSOR`; mưa GPM là `HISTORICAL_REMOTE_SENSING`; bản đồ lsa2_8 như m15_1; h, θ, FS của HYDRUS là đầu ra mô hình của m14_2.

## 0. Vì sao có m15_2, và những gì đã thấy trước

m14_3: W1 không bắt được đợt FS < 1 nào của mô hình (`W1_BLIND`). m14_4: quy tắc WSR (60 cm gần mức cao nhất 30 ngày **và** mưa 72 h ≥ r) đạt tiêu chí trên EVAL với κ = 1, r = 80 mm. Lớp ghép m15_1 mới chỉ biết W1 và W3, nên mức "Medium" của nó đang dựa trên bộ báo đã biết là mù với sự thật của mô hình. m15_2 đưa WSR thành hàm trong `src/` và cho lớp ghép dùng.

m15_2 là bước kỹ thuật như m15_1: kiểm phần port và phần nối chạy đúng quy tắc đã đặt. Nó không chấm lại WSR, không chọn lại κ, r, và không đánh giá khả năng cảnh báo.

Đã thấy trước khi viết plan: toàn bộ report, CSV, deviation của m14_2, m14_3, m15_1; với m14_4 là plan, deviation D1–D7 và các số tổng hợp Quynh báo (WSR κ = 1, r = 80: EVAL phát hiện 0,74, báo sai 0,36 lần / 30 ngày, lead 11 h). Từ m15_1 đã biết 56,5 % ô của S1 là `NODE_DEGRADED` do QC gắn `STUCK` cho kênh 60 cm.

**Chưa xem:** WSR trên nút S1 của m13_1; nút ảo của m14_3 đi qua pipeline m12_6 (QC, health); mức ghép quanh bất kỳ đợt FS < 1 nào.

Câu hỏi:
- **Q15_2a (kỹ thuật):** WSR trong `src/` có trùng từng giá trị với m14_3/m14_4 không, và lớp ghép có giữ nguyên hành vi m15_1 khi không bật WSR không? Trả lời bằng gate G1–G2.
- **Q15_2b (mô tả, có nhãn):** khi WSR bật trước một đợt FS < 1 của cấu hình chính m14_2, lớp ghép có hiện mức đó không, hay QC/health che nó thành `NODE_DEGRADED`?

## 1. Bộ báo trong `src/temporal/warning/detectors.py` (chỉ thêm)

- `ws_score(x60) -> (xt, M, score)`: đúng định nghĩa m14_3 mục 4. x̃₆₀ sau R0 và `compensate`; M(t) = max giá trị hợp lệ của x̃₆₀ trong (t − 30 ngày, t − 24 h], cần ≥ 144 ô hợp lệ; score = x̃₆₀ − M.
- `rain_sum(rain_mm, window_bins=432) -> R72`: tổng mưa trong (t − 72 h, t] trên lưới 10 phút. Ô nào trong cửa sổ thiếu (NaN) hoặc chưa đủ 432 ô thì R72 là NaN. Nếu m14_4 xử lý đầu mùa khác (G1 lệch) thì ghi deviation và theo m14_4.
- `wsr(x60, rain_mm, kappa, r_mm) -> (score, alarm)`: score = min(ws_score + κ, R72 − r); alarm = `hold_alarm(score, 0)`.
- Hàm thuần, không đọc file. Các script m14_3, m14_4 không đổi sang import từ `src/`; hai bản được giữ trùng nhau bằng G1 và một test golden.

**Tham số:** κ = 1, r = 80 mm, cửa sổ mưa 72 h, đọc từ khối mới `temporal_detectors.WSR` trong `config/warning_config.yaml`, kèm đường dẫn và SHA256 của `m14_4_selected.json`. Giá trị phải bằng file đó; không chọn lại.

## 2. Mưa của nút (chốt trước)

Nút không có kênh mưa tính bằng mm: `rain_raw` của contract v2 là điện trở cảm biến giọt mưa (chỉ báo ướt), không đổi được ra mm. Vì vậy mưa của WSR là một chuỗi riêng, mm mỗi ô 10 phút, truyền vào cùng lưới thời gian với nút, và mang nhãn provenance riêng (`rain_provenance`). Trong m15_2 chuỗi này là mưa GPM đầu vào của nút (S1: `SimNode.rain_input`; ca B: mưa giờ đầu vào HYDRUS như m14_4). Không thêm cảm biến vào contract v2, không sửa `src/iot/`.

## 3. Nối vào lớp thời gian (`src/fusion/warning/node_state.py`)

`node_temporal_states` nhận thêm ba đối số tùy chọn: `rain_mm` (mảng theo `index`), `wsr` (dict κ, r) và `moisture_rule` ∈ {`"w1"`, `"wsr"`}, mặc định `"w1"`.

- Mặc định (`"w1"`, không có mưa): kết quả trùng m15_1 từng cột, từng giá trị.
- Có `rain_mm`: thêm cột `rain_72h`, `wsr_score`, `wsr_alarm`, `rain_ok` (R72 hữu hạn), `rain_provenance`. W1 vẫn được tính và ghi.
- `moisture_rule = "wsr"` (quy tắc chính của m15_2):
  - `Low`: không bộ báo nào bật; `Medium`: WSR bật; `High`: W3 bật, có hoặc không có WSR. W1 chỉ còn là cột mô tả, không vào lớp.
  - `health_ok` cần thêm `rain_ok`. Thiếu mưa thì WSR không tính được, lớp là `UNKNOWN` và mức ghép là `NODE_DEGRADED`, không phải `NORMAL`.
  - `rule = "wsr"` mà không truyền `rain_mm` thì báo lỗi.
- Ma trận 3 × 3, sàn `WARNING` của W3 và thứ tự quyết định của `fuse()` giữ nguyên. `warning_config.yaml`: thêm mô tả lớp `Medium` theo từng quy tắc và khối tham số WSR; các khóa sẵn có không đổi.

Lý do thay W1 bằng WSR thay vì "W1 hoặc WSR": m14_3 cho thấy W1 không liên quan đến FS < 1 của mô hình, nên gộp hai bộ báo chỉ thêm báo sai của W1 vào mức `Medium`. Việc ánh xạ WSR → `Medium` vẫn là minh họa, chưa hiệu chỉnh với sự kiện thật.

## 4. Chạy đầu cuối (chốt trước)

Hai ca, mỗi ca chạy cả hai quy tắc (`w1`, `wsr`), cùng 3 vị trí lớp không gian của m15_1 (`m15_1_node_sites.csv`):

- **Ca A (S1):** đúng dòng chạy m15_1: 3 nút S1 của m13_1 → `to_envelopes` → `run_pipeline` → `node_temporal_states` → `fuse`. Mưa là `rain_input` của nút.
- **Ca B (phát lại HYDRUS):** các mùa của cấu hình chính m14_2 (B2′(150), Rosetta Ks × 1) có 4 đợt FS < 1 trong `m14_2_events.csv`. Với mỗi mùa, lấy nút k = 0 của m14_3 (cùng seed, cùng `sensor.draw` / `sensor.apply`, `Dv` = 0), dựng thành `SimNode` và cho đi qua `to_envelopes` → `run_pipeline` như ca A. Mọi chỗ phải nối mà plan chưa nói (kênh nhiệt độ, độ ẩm không khí, giờ dừng) ghi vào deviation trước khi chạy. Sự thật t_FS lấy từ m14_2 ở cấu hình chính (c′ = 5, φ′ = 30, β p50, z = 150), tính bằng hàm của m14_3.
- QC, health và ngưỡng `PLACEHOLDER_UNCALIBRATED` dùng nguyên trạng. Không sửa để WSR "hiện ra".

Dev: ca A với 1 nút và 30 ngày đầu, chỉ kiểm G1–G3, G5. Dev không xem mức ghép quanh đợt FS < 1.

**Mô tả được báo:**
- Thời lượng mỗi mức theo vị trí và quy tắc (ca A, ca B); chênh `wsr` − `w1`.
- Số ô WSR bật, và tỷ lệ trong đó có `health_ok`; nhãn QC của kênh 60 cm ở các ô WSR bật.
- Ca B, mỗi đợt một dòng, trong [t_FS − 72 h, t_FS]: WSR có bật không (alarm thô), số ô WSR bật có `health_ok`, mức ghép cao nhất ở từng lớp không gian, và lead của ô đầu tiên có mức ≥ `ADVISORY`.

**Nhãn Q15_2b** (ca B, quy tắc `wsr`, 4 đợt):
- Một đợt là "bị che" nếu WSR bật ít nhất một ô trong [t_FS − 72 h, t_FS] nhưng không ô nào trong cửa sổ vừa WSR bật vừa `health_ok`.
- `WSR_VISIBLE`: không quá 1 đợt bị che trong số các đợt WSR có bật. `WSR_MASKED`: từ 2 đợt bị che trở lên. `WSR_NOT_ON`: WSR bật ở ít hơn 2 đợt (không đủ để nói).

## 5. Giới hạn (chốt trước)

- Mọi giới hạn của m14_4 mục 4 và m15_1 vẫn áp dụng: sự thật là FS < 1 của mô hình; ánh xạ lớp và ma trận mang tính minh họa.
- Bốn đợt của một cấu hình là quá ít cho bất kỳ tỷ lệ nào; Q15_2b chỉ nói phần nối có để lộ WSR hay không.
- Mưa là chính mưa đầu vào của mô hình (GPM lịch sử). Một hệ chạy thật chỉ có GPM bản gần thời gian thực hoặc máy đo mưa tại chỗ, sai số khác và chưa kiểm.
- QC/health chưa hiệu chỉnh (m12_28 chưa chạy). Nếu `STUCK` che WSR lúc đất bão hòa thì đó là kết quả cần báo, không sửa trong m15_2.
- Ca B không có chuyển vị (`Dv` = 0): W3 không có vai trò; mức ghép cao nhất có thể ở lớp không gian `High` là `WARNING`.
- S1 dùng thủy văn thùng của simulator, không phải HYDRUS; WSR có thể không bật lần nào ở ca A.

## 6. Gate

- G1 port: (a) `ws_score` của `src/` trùng hàm của `run_m14_3_detector_truth.py` trên chuỗi dev (NaN-aware, từng giá trị); (b) `wsr` của `src/` với κ = 1, r = 80 trùng alarm của hàm WSR trong `run_m14_4_sensor_depth.py` trên các nút ca B; (c) phát hiện và lead của WSR ở các đợt cấu hình chính trùng `m14_4_episodes.csv`; (d) tham số trong `warning_config.yaml` bằng `m14_4_selected.json`.
- G2 tương thích ngược: ca A với quy tắc `w1` cho timeline trùng `artifacts/results/m15_1/m15_1_fused_timeline.parquet` trên các cột chung (NaN-aware); test m13_1, m15_1 sẵn có PASS mà không sửa.
- G3 test mới (`tests/temporal/test_m15_2_wsr.py`, `tests/fusion/test_m15_2_node_state.py`): `rain_sum` trên ca tính tay; WSR tắt khi ẩm cao mà mưa thấp và khi mưa cao mà ẩm thấp, bật khi cả hai; thiếu mưa → `UNKNOWN`; quy tắc `w1` không đọc mưa; không tổ hợp nào ra `NORMAL` khi `health_ok` sai.
- G4 đầu cuối: ở cả hai ca và hai quy tắc, cùng một chuỗi nút thì mức ở lớp 1 ≥ lớp 2 ≥ lớp 3 (trừ `NODE_DEGRADED`); mọi ô có `wsr_alarm` và `health_ok` dưới quy tắc `wsr` có mức ≥ `ADVISORY`.
- G5: `pytest tests/` và smoke test PASS.

## 7. Đầu ra

Code: `src/temporal/warning/detectors.py`, `src/fusion/warning/node_state.py`, `config/warning_config.yaml`, hai file test, `experiments/fusion/m15/run_m15_2_wsr_fusion.py` (import hàm của `run_m15_1_fusion.py`, m14_3, m14_4; không chép lại).

`results/m15_2/`:
- `m15_2_port_check.csv`, `m15_2_fused_timeline.parquet` (ca × quy tắc × nút × vị trí × ô 10 phút; đầu vào cho dashboard), `m15_2_level_durations.csv`, `m15_2_wsr_health.csv`, `m15_2_episode_levels.csv`, `m15_2_verdict.json`;
- `m15_2_gate_result.json`, `m15_2_environment.json`, `m15_2_experiment_config.json`, `m15_2_run_log.txt`;
- hình: với mỗi đợt của ca B, x̃₆₀ và M(t), mưa 72 h, FS, `wsr_alarm`, `health_ok` và dải mức ghép ở ba lớp không gian;
- `m15_2_report.md`, tối đa 1 trang, tiếng Việt. Câu bắt buộc: "Mức ghép là trạng thái hiển thị của một prototype; sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật, và ngưỡng ghép chưa hiệu chỉnh với sự kiện thật."

Mirror sang `artifacts/results/m15_2/`, `artifacts/gates/`, `reports/`. File > 10 MB chỉ ghi SHA256 trong manifest. Cập nhật dòng M15 trong `README.md` và mục `src/` trong `CLAUDE.md` (thêm `ws_score`, `rain_sum`, `wsr`, và các module fusion của m15_1 còn thiếu).
