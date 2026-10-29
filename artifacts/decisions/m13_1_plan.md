# m13_1 plan: đưa simulator nút và bộ báo W1, W3 vào `src/`

Ngày: 2026-10-29. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m13_1_deviations.md` và commit trước khi chạy tiếp. Base: `main` sau khi merge m12_14. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA.

Không sửa: `src/iot/quality/thresholds.py`; script và kết quả m12_1–m12_23; dữ liệu trong `satelite_data/data/`; các module `src/iot/ingestion`, `quality`, `health`, `features`, `pipeline.py` (chỉ gọi, không đổi).

## 0. Vì sao có m13_1

Simulator dùng cho bài AI4CONS nằm rải trong các script m12_7, m12_10, m12_13 và m12_14. Mỗi script chép lại hoặc vá hàm của script trước, bằng `import run_m12_x as m7` hoặc gán đè hàm. Trong khi đó `src/iot/simulator/node_simulator.py` chỉ là stub 19 dòng, vẫn sinh `pressure` và `displacement`, hai kênh mà hợp đồng v2 từ chối. ĐATN cần một simulator dùng lại được trong hệ thống: nối được vào pipeline m12_6, cho fusion (m15_1) và dashboard dùng.

Câu hỏi: **simulator đưa vào `src/` có cho đúng kết quả của script m12_14 không** (khớp từng giá trị với cùng seed), và chuỗi nó sinh ra có chạy qua pipeline m12_6 mà không bị quarantine ngoài các lý do đã biết không?

## 1. Phạm vi

Đưa vào:
- tham số nút (`SIM_RANGES`, `sample_params`) và ràng buộc đất C-ĐẤT, C-ERA (`constrain` của m12_13 với m theo điểm của m12_14);
- mưa: Markov (m12_7) và GPM ngày tách thành ô 10 phút (m12_10, gồm quy tắc giờ bắt đầu trận);
- thủy văn ba bể chứa 20/40/60 cm và biến dạng exp(D/D0) (m12_7 `hydrology`, giữ nguyên các assert cân bằng nước);
- mô hình cảm biến: nhiễu AR(1) và glitch (D19 của m12_7), lắp lại, kẹt 100, số 0, mất gói Gilbert–Elliott, mất tín hiệu, số 0 lúc khởi động;
- bộ báo W1 (độ ẩm đo, ngưỡng tương đối của m12_8) và W3 (góc nghiêng 24 h của m12_7).

Không đưa vào: các bộ dự báo HGB, MLP, LSTM và W2. m12_10–m12_23 cho thấy W2 không sớm hơn W1 khi dùng mưa GPM, nên hệ thống ĐATN không dùng chúng.

## 2. Cấu trúc code

`src/iot/simulator/`:
- `params.py`: `SIM_RANGES`, `sample_params(i, rng, noise_ranges)`, `constrain(p, seed, soil, m)`;
- `rain.py`: `markov_rain(...)`, `gpm_rain(site, start, n_days, seed)`, với hash SHA256 của file GPM như m12_10;
- `hydrology.py`: `hydrology(p, rain_mm, sun)`;
- `sensor.py`: các lớp lỗi và nhiễu;
- `node.py`: `simulate_node(cfg) -> SimNode`, gồm θ thật, D, tilt, chuỗi đo và nhãn;
- `export.py`: `to_long_v2(node)` (bảng dài theo `config/sensor_contract_v2.yaml`, `provenance = SIMULATED_SENSOR`) và `to_envelopes(node)` (payload v2 32 byte, `transmission = SIMULATED_REPLAY`);
- `scenarios.yaml`: kịch bản đặt tên (mục 4).

`src/temporal/warning/detectors.py`: `w1_relative(x60, ...)`, `w3_tilt(tilt, tau)`, `episodes(alarm)`.

`node_simulator.generate_simulated_node_stream` giữ tên hàm để smoke test không gãy, nhưng gọi `simulate_node` và trả bảng theo hợp đồng v2, không còn `pressure` và `displacement`. Sửa assert trong `scratch/test_src_imports.py` nếu cần, ghi vào deviation.

Tham số theo điểm (m_drain, m_deep của m12_14; ngưỡng ρ của W1 và τ của W3 chọn trên VAL nhánh C ở m12_14) được đọc từ `results/m12_14/`, chép sang `config/simulator_v1.yaml` kèm SHA256 của file nguồn. **Không chọn lại ngưỡng.**

## 3. Gate

- **G1 tương đương (chặn):** với 12 seed (4 seed mỗi điểm, lấy từ TEST m12_14) ở nhánh P và C, `simulate_node` của `src/` cho θ, D, tilt, X, nhãn, raindrop, t_f giống hệt script m12_14, so NaN-aware, sai số số thực ≤ 1e−12. FAIL thì dừng và tìm nguyên nhân, không nới sai số.
- **G2 vật lý:** cân bằng nước và giới hạn θ đúng trên 100 nút (assert của `hydrology`); θ không vượt θ_s.
- **G3 bộ báo:** W1, W3 trong `src/` chạy lại trên nút TEST m12_14 nhánh C cho đúng số phát hiện và số đợt báo giả của report m12_14.
- **G4 pipeline:** 6 nút sinh mới → `to_envelopes` → `run_pipeline` (m12_6). Không có quarantine ngoài `DUPLICATE` và `TIMESTAMP_COLLISION` đã biết; số ô MISSING sau QC bằng số ô mất gói của simulator.
- **G5 test:** pytest mới (tương đương seed, cân bằng nước, xuất v2, kịch bản) và toàn bộ `tests/` cũ đều PASS; smoke test PASS.

## 4. Kịch bản phát lại

- **S1 `MCC_2017-08-02`:** mưa GPM `YenBai_001` từ 2017-06-15 đến 2017-08-14 (60 ngày, có trận 2017-08-02), đất nhánh C Yên Bái, 3 nút với seed mới. Trước khi chạy, kiểm khoảng cách từ điểm GPM `YenBai_001` (104,080 E; 21,810 N) tới tâm các điểm dương Mù Cang Chải của lsa2_5. Nếu quá 15 km thì ghi deviation và đổi tên kịch bản.
- **S2 `TT_2017-10-10` (không bắt buộc):** chỉ làm khi có file GPM tại Trạm Tấu, do Quynh tải bằng notebook `GPM_IMERG_data_crawl.ipynb`. Không có thì bỏ và ghi lại.

Báo theo từng nút: lúc W1 bật, lúc W3 bật, t_f nếu có. Đây là mô tả, không có verdict. Report phải ghi: "Phá hủy là của mô phỏng (θ_crit), không phải sự kiện thật".

Seed: base mới, kiểm không trùng mọi seed đã dùng ở m12_7–m12_23 (danh sách `USED_SEEDS` của m12_13 cộng các seed ghi trong plan m12_14–m12_23).

## 5. Đầu ra

`results/m13_1/`: `m13_1_equivalence.csv` (G1), `m13_1_detector_check.csv` (G3), `m13_1_pipeline_check.csv` (G4), `m13_1_scenario_S1_nodes.parquet`, `m13_1_scenario_S1_alarms.csv`, `m13_1_gate_result.json`, `m13_1_environment.json`, `m13_1_experiment_config.json`, `m13_1_run_log.txt`, `m13_1_report.md` (tối đa 1 trang). Mirror sang `artifacts/results/m13_1/`, `artifacts/gates/`, `reports/`. Cập nhật dòng M13 của README và `CLAUDE.md` (mục `src/`).
