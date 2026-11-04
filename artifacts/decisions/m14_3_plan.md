# m14_3 plan: chấm bộ báo trên cảm biến ảo với "sự thật" FS < 1 của m14_2

Ngày: 2026-11-04. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_3_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `38417c5`. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA.

Không sửa: `src/` (chỉ gọi `src/iot/simulator/params.py`, `sensor.py` và `src/temporal/warning/detectors.py`); `config/simulator_v1.yaml`; `src/iot/quality/thresholds.py`; kết quả m12_x, m13_x, m14_1, m14_2, m15_1; dữ liệu trong `satelite_data/data/` và `data/m14_2/`. Không chạy lại HYDRUS.

Provenance: h, θ và FS của HYDRUS là đầu ra mô hình của m14_2; chuỗi đo của nút ảo là `SIMULATED_SENSOR`; dải nhiễu và lỗi đến từ TRAIN của Pukrongta (`THIRD_PARTY_SENSOR`, m12_7 D6) qua `config/simulator_v1.yaml`.

## 0. Vì sao có m14_3, và những gì đã thấy trước

m14_2 cho thấy với đất Rosetta và cột có lớp nền, FS chỉ xuống dưới 1 khi 60 cm đã bão hòa (Q14_2a `BELOW`), và W1 (ρ = 10) không bật trong 72 h trước cả 4 đợt FS < 1 của cấu hình chính (θ₆₀ không nhiễu). Bốn đợt là quá ít để chấm bộ báo.

Đã thấy trước khi viết plan:
- toàn bộ report và CSV đã mirror của m14_2, gồm `m14_2_events.csv`: 187 ô lưới (đất × cột × z × c′ × φ′ × β × ET) có ít nhất một lần FS cắt xuống 1, trung vị 9 lần cắt mỗi ô;
- `m14_2_w1_lead.csv` (4 dòng, đều `NOT_ON`).

**Chưa xem:** thời điểm từng lần cắt ngoài 4 dòng trên; chuỗi θ, FS theo giờ (`m14_2_hydrus_obs.parquet`, `m14_2_fs_hourly.parquet`, chỉ có trên máy Quynh); mọi bộ báo trên chuỗi có nhiễu; quy tắc WS dưới đây trên bất kỳ dữ liệu nào.

Câu hỏi:
- **Q14_3a (verdict):** W1 bắt được bao nhiêu đợt FS < 1 khi đo bằng cảm biến ảo?
- **Q14_3b (verdict):** một quy tắc "gần bão hòa" so với chính nút (WS) có bắt được nhiều hơn W1 mà không báo động sai nhiều hơn rõ rệt không?
- **Q14_3c (mô tả):** cảm biến làm mất bao nhiêu: cùng bộ báo trên θ₆₀ không nhiễu so với trên chuỗi đo.

## 1. Dữ liệu và miền

- **Chuỗi HYDRUS:** θ ở 20, 40, 60 cm theo giờ từ `m14_2_hydrus_obs.parquet`, kiểm SHA256 theo `m14_2_mirror_manifest.json`. Lệch thì dừng.
- **Lần chạy được dùng:** R-GPM, ET = 0, trạng thái `OK` (14 mùa × 3 đất × B1, B2′(150), B2′(300)). Cột B2 nền Ks/100 chỉ dùng phần trước giờ dừng `SATURATED`, và chỉ cho mô tả (mục 6).
- **Sự thật:** FS theo giờ, tính lại từ h bằng đúng hàm FS của `run_m14_2_slope_fs.py` (import), trên toàn lưới c′ × φ′ × β × z của m14_2. Một **đợt nguy hiểm** bắt đầu ở giờ FS cắt xuống 1 (từ ≥ 1 sang < 1), trong 1/5–31/10 giờ địa phương. Hai đợt cách nhau dưới 24 h được gộp.
- **Ô được chấm:** ô lưới có ít nhất một đợt nguy hiểm trong tập đánh giá (mục 3).

## 2. Nút ảo

- Mỗi lần chạy HYDRUS (đất × cột × vị trí × mùa) sinh K = 5 nút ảo. θ (v/v) × 100, lặp mỗi giờ thành 6 ô 10 phút, đưa vào `sensor.draw` và `sensor.apply` của `src/iot/simulator`. Tham số cảm biến rút bằng `params.sample_params` như m13_1, nhánh C Yên Bái. Không dùng độ nghiêng: `Dv` = 0, W3 không chấm.
- Seed nút = 140000 + 10·r + k, với r là chỉ số lần chạy theo thứ tự cố định (đất, cột, vị trí, năm) và k = 0–4. Trước khi sinh, kiểm không trùng mọi seed đã dùng (`used_seeds()` của m13_1, seed m13_1, m13_2, và seed thăm dò 99000–99059). Trùng thì dừng.
- Mỗi nút gắn với mọi ô lưới có cùng đất, cột và vị trí: cùng chuỗi đo, khác sự thật.
- Không áp QC hay health. W1 chỉ dùng lớp R0 (`layer0`) của `detectors.py`, như m13_1.

## 3. Chia

- **SELECT:** các mùa năm lẻ 2017, 2019, 2021, 2023. **EVAL:** năm chẵn 2018, 2020, 2022.
- Chỉ chọn κ của WS trên SELECT. Ghi `m14_3_selected.json` (flush, log thời điểm) trước khi chấm EVAL.
- Dev: một lần chạy (MCC 2017, Rosetta Ks × 1, B1), 2 nút, chỉ kiểm G2–G4. Dev không chấm sự thật.

## 4. Bộ báo (chốt trước)

- **W1:** `w1_relative(x60, ρ = 10)` (Yên Bái, `config/simulator_v1.yaml`), không chọn lại. Mô tả thêm W1 với ρ ∈ {3, 5}, không vào verdict.
- **WS (gần bão hòa):** x̃₆₀ là chuỗi 60 cm sau R0 và bù bước nhảy (`compensate` của `detectors.py`). M(t) = max các giá trị hợp lệ của x̃₆₀ trong (t − 30 ngày, t − 24 h], cần ≥ 144 ô hợp lệ. WS bật khi x̃₆₀(t) ≥ M(t) − κ, giữ quyết định như `hold_alarm`.
  - κ ∈ {0, 1, 2} điểm.
  - Chọn trên SELECT: κ có tỷ lệ phát hiện cao nhất trong các κ có báo sai ≤ 1,0 lần / 30 ngày; hòa thì chọn κ nhỏ hơn. Không κ nào đạt thì ghi `NO_CANDIDATE` và Q14_3b là `WS_NOT_SELECTED`.
- Đợt báo: `episodes` của `detectors.py` (6 h).

## 5. Chấm (chốt trước)

- Một đợt nguy hiểm được **phát hiện** nếu có đợt báo bắt đầu trong [t_FS − 72 h, t_FS]. Lead = t_FS − giờ bắt đầu của đợt báo sớm nhất trong cửa sổ đó.
- Một đợt báo là **báo sai** nếu không giao với [t_FS − 72 h, t_FS + 24 h] của đợt nguy hiểm nào. Tỷ lệ báo sai = số báo sai / (số ngày mùa có dữ liệu / 30).
- Với mỗi ô: tỷ lệ phát hiện = phát hiện / số đợt, gộp qua K nút và các mùa EVAL. Báo sai tính theo nút (không phụ thuộc ô khi không có đợt nguy hiểm gần đó).
- Tổng hợp: trung vị qua các ô được chấm, và khoảng tin cậy 95 % bootstrap theo ô (2000 lần, `rng(17)`).

**Q14_3a.** Trên EVAL, chuỗi đo, trung vị qua ô của tỷ lệ phát hiện W1:
- `W1_USEFUL`: ≥ 0,5. `W1_WEAK`: trong [0,2; 0,5). `W1_BLIND`: < 0,2.

**Q14_3b.** Trên EVAL, chuỗi đo, so WS (κ đã chọn) với W1 theo cặp ô:
- `WS_BETTER`: trung vị chênh tỷ lệ phát hiện (WS − W1) ≥ 0,2, cận dưới KTC 95 % > 0, **và** trung vị báo sai của WS ≤ 1,0 lần / 30 ngày.
- `WS_WORSE`: trung vị chênh ≤ −0,2 và cận trên KTC < 0.
- `NO_DIFF`: còn lại.

**Q14_3c (mô tả).** Cùng chỉ số cho W1 và WS trên θ₆₀ không qua cảm biến (× 100, không làm tròn, không nhiễu, không mất gói). Báo chênh "không nhiễu − đo". Mô tả thêm theo cột (B1, B2′) và theo vị trí, lead trung vị, và tỷ lệ ô 60 cm có nhãn `AMBIGUOUS_100` hay `FAULT_*` trong 72 h trước t_FS.

## 6. Mô tả, không verdict

- Cột B2 nền Ks/100, phần trước giờ dừng `SATURATED`.
- Cấu hình chính m14_2 (B2′(150), Rosetta Ks × 1, c′ = 5, φ′ = 30, β p50): bảng từng đợt (4 đợt), W1 và WS, có và không nhiễu.
- Phân bố x̃₆₀ − M(t) trong 72 h trước t_FS, để thấy vì sao W1 không bật (nền 7 ngày đã cao) hay bật.

## 7. Giới hạn (chốt trước)

- Sự thật là FS < 1 của một mô hình với đất và c′, φ′ giả định (m14_2). m14_3 đo bộ báo bắt được "phá hủy của mô hình" tốt đến đâu, không đo khả năng báo sạt lở thật.
- Nhiều ô lưới dùng chung một chuỗi đo, nên các ô không độc lập; KTC theo ô lạc quan.
- Mưa GPM ngày chia đều; cường độ giờ bị làm phẳng như m14_2.
- θ HYDRUS theo giờ được lặp thành ô 10 phút; nhiễu ngắn hạn thật có thể khác.
- Dải nhiễu từ hai nút Pukrongta mùa khô (tháng 3–4); hành vi cảm biến lúc đất bão hòa là ngoại suy.
- Không áp QC, health hay fusion. Độ nghiêng không được chấm.

## 8. Gate

- G1: SHA256 của hai parquet m14_2 khớp manifest; FS tính lại khớp `m14_2_fs_hourly.parquet` ở cấu hình có trong file (sai số ≤ 1e−9); số lần cắt mỗi ô khớp `m14_2_events.csv`.
- G2: seed không trùng (mục 2); hai lần sinh cùng seed cho chuỗi đo giống hệt (so NaN-aware).
- G3: với θ không nhiễu, W1 tái lập đúng `m14_2_w1_lead.csv` (4 dòng `NOT_ON`).
- G4: κ được ghi trước khi chấm EVAL (thứ tự trong log).
- G5: `pytest tests/` PASS.

## 9. Đầu ra

`experiments/temporal/m14/run_m14_3_detector_truth.py`; `results/m14_3/`:
- `m14_3_episodes.csv` (mỗi đợt nguy hiểm × nút × bộ báo: phát hiện, lead), `m14_3_cell_metrics.csv`, `m14_3_false_alarms.csv`, `m14_3_selected.json`, `m14_3_verdict.json`;
- `m14_3_gate_result.json`, `m14_3_environment.json`, `m14_3_experiment_config.json`, `m14_3_run_log.txt`;
- hình: x̃₆₀, M(t), W1, WS và FS quanh vài đợt của cấu hình chính;
- `m14_3_report.md`, tối đa 1 trang, tiếng Việt. Câu bắt buộc: "Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật."

Mirror sang `artifacts/results/m14_3/`, `artifacts/gates/`, `reports/`. File > 10 MB chỉ ghi SHA256 trong manifest như m14_2 D18. Cập nhật dòng M14 trong `README.md`.
