# m13_2 plan: phát lại sự kiện Mù Cang Chải 2017-08-02 bằng tập hợp nút ảo

Ngày: 2026-10-29. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m13_2_deviations.md` và commit trước khi chạy tiếp. Base: nhánh `m13_1` tại `34fc583`; m13_2 chỉ chạy sau khi m13_1 đã merge vào `main`. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA.

Không sửa: `src/iot/simulator/`, `src/temporal/warning/`, `config/simulator_v1.yaml` (chỉ gọi); kết quả m12_x và m13_1; dữ liệu trong `satelite_data/data/`; `src/iot/quality/thresholds.py`.

Provenance: mưa GPM và độ ẩm ERA5-Land là `HISTORICAL_REMOTE_SENSING` (ERA5-Land là đầu ra mô hình); nút, sự kiện và lần báo là `SIMULATED_SENSOR`.

## 0. Vì sao có m13_2

Kịch bản S1 của m13_1 chỉ có 3 nút, và không nút nào vào trạng thái nguy hiểm quanh 2017-08-02, dù tổng mưa GPM 3 ngày và 7 ngày tính đến 5/8 ở bách phân vị 97–98 của mùa mưa 2017–2023. Ngày 29/10 đã chạy một thử nghiệm thăm dò, **trước khi viết plan này**, không commit:
- seed 99024–99039 và 99044–99059, nhánh C và P, cùng cửa sổ S1;
- 22/32 nút nhánh C vào trạng thái nguy hiểm, 13/32 phá hủy, phần lớn vào cuối tháng 6 và đầu tháng 7;
- trong 20 nút còn sống đến 31/7, có 8 nút nguy hiểm trong khoảng 31/7–6/8;
- đổi cách chia mưa từ `triangle` sang `uniform24h` cho 23/32 nút nguy hiểm và 15/32 phá hủy.

Thăm dò này cho thấy 3 nút là quá ít để mô tả phản ứng của mô hình với một trận mưa. Các seed đó đã bị nhìn thấy kết quả nên không dùng lại (mục 3). Thăm dò là lý do có m13_2 và được ghi là giới hạn.

Câu hỏi:
- **Q13_2a (mô tả):** với mưa GPM thật của cửa sổ S1, tỷ lệ nút ảo ở trạng thái nguy hiểm, có W1 bật, có W3 bật, và đã phá hủy, thay đổi theo ngày như thế nào? Tỷ lệ quanh 2017-08-02 so với phần còn lại của cửa sổ ra sao?
- **Q13_2b (có verdict):** kết quả của tập hợp có nhạy với cách chia mưa ngày thành ô 10 phút (`triangle` so với `uniform24h`) không?

## 1. Thiết lập

- **Mưa:** GPM `YenBai_001`, 2017-06-15 đến 2017-08-13 (60 ngày, D6 của m13_1). Kiểm SHA256 như m13_1.
- **Đất và tham số:** nhánh C Yên Bái (`CALIBRATED`, m_drain 0,7943, m_deep 3,9811) từ `config/simulator_v1.yaml`. Nhánh P chạy cạnh, chỉ để mô tả.
- **Ngưỡng:** W1 ρ = 10, W3 τ = 0,4 (riêng Yên Bái, D2 của m13_1). Không chọn lại.
- **Cách chia mưa:** chính là `triangle` (như m12_10 và m13_1). `uniform24h` chỉ dùng cho Q13_2b.
- **Trạng thái nguy hiểm:** định nghĩa của m12_8 mục 2, trên θ₆₀ thật: θ₆₀ ≥ θ_crit, hai đợt cách nhau dưới 24 h được gộp. Ở đây không loại sự kiện t_c < 48 h, vì chỉ đếm trạng thái theo ngày, không chấm lead time. Ghi số nút có đợt nguy hiểm bắt đầu trong 48 h đầu.
- **W1, W3:** hàm của `src/temporal/warning/detectors.py`, áp lên chuỗi đo (có nhiễu, mất gói), y như m13_1 S1.

## 2. Chỉ số

Mỗi ngày d (UTC) và mỗi nhánh:
- `p_danger(d)`: tỷ lệ nút đang sống đầu ngày d có ít nhất một ô nguy hiểm trong ngày;
- `p_w1(d)`, `p_w3(d)`: tỷ lệ nút đang sống có W1 (hoặc W3) bật ít nhất một ô trong ngày;
- `n_alive(d)`, `cum_failed(d)`: số nút còn sống, số nút đã phá hủy tính đến hết ngày d.

Khoảng tin cậy 95% của các tỷ lệ: bootstrap theo nút, 2000 lần, `rng(17)`.

Mô tả cho Q13_2a: so trung bình `p_danger` trong cửa sổ sự kiện E = 2017-07-31 đến 2017-08-06 (7 ngày) với phần còn lại của cửa sổ, **sau 48 h đầu**. Đặt cạnh độ ẩm ERA5-Land 28–100 cm và bách phân vị của nó trong mùa 2017–2023. Không có verdict.

## 3. Nút

- 64 nút nhánh C: i = 24–39 × base 12000, 12020, 12040, 12060 (seed 12024–12099). Cùng các seed đó ở nhánh P, và ở nhánh C với `uniform24h`.
- Trước khi sinh nút, kiểm không trùng mọi seed đã dùng: `used_seeds()` của m13_1, các seed của m13_1 (9624–9639, 9724–9847, 9924–9929, 9974–9976), và seed thăm dò 99000–99059. Trùng thì dừng và ghi deviation.
- Dev: base 12500, chỉ 8 nút, cửa sổ 10 ngày đầu. Dev không chạm vào cửa sổ sự kiện E.
- Tên nút: `S1E{nhánh}_{seed}`.

## 4. Bảng diễn giải Q13_2b (chốt trước)

So nhánh C `triangle` với nhánh C `uniform24h` trên cùng 64 seed:
- `SPLIT_INSENSITIVE`: max theo ngày |p_danger_tri(d) − p_danger_uni(d)| ≤ 0,10, **và** |số nút phá hủy tri − uni| ≤ 6 (≈ 10% của 64).
- `SPLIT_SENSITIVE`: một trong hai điều kiện không đạt. Ghi ngày có chênh lệch lớn nhất.

Nếu là `SPLIT_INSENSITIVE`, report phải có câu: "Lớp thủy văn bể chứa gần như không nhạy với cường độ mưa trong ngày; đây là giới hạn của mô hình, vì sạt lở thực tế thường do mưa ngắn, cường độ cao."

## 5. Giới hạn (chốt trước)

- Phá hủy và trạng thái nguy hiểm là của mô phỏng (θ_crit, D_fail), không phải sự kiện thật. m13_2 không kiểm chứng rằng hệ thống báo được trận Mù Cang Chải 2017.
- Một điểm GPM (ô 0,1°). Mưa tại các sườn dốc cụ thể có thể khác nhiều.
- Tỷ lệ nút phụ thuộc dải tham số của simulator (θ_fc 20–65, δ 1,5–7). Đây là tỷ lệ trong tập nút ảo, không phải xác suất sạt lở.
- Thăm dò ngày 29/10 đã cho thấy kết quả gần đúng trước khi viết plan (mục 0).

## 6. Gate

- G1 dữ liệu: SHA256 GPM và `config/simulator_v1.yaml` khớp; seed không trùng (mục 3).
- G2 vật lý: mọi nút qua assert cân bằng nước và giới hạn θ của `hydrology`.
- G3 tái lập: 3 nút S1 của m13_1 (seed 9974–9976), sinh lại bằng code m13_2, cho đúng bảng `m13_1_scenario_S1_alarms.csv` (sai số ≤ 1e−12).
- G4 tổng mưa: với mỗi cách chia, tổng mưa ô 10 phút theo ngày bằng GPM ngày (các ngày ≥ R_MIN; sai số ≤ 1e−9 mm).
- G5 test: `pytest tests/` PASS.

## 7. Đầu ra

`experiments/iot/m13/run_m13_2_ensemble.py`; `results/m13_2/`:
- `m13_2_ensemble_daily.parquet`: ngày × nhánh × cách chia, gồm `p_danger`, `p_w1`, `p_w3` cùng KTC, `n_alive`, `cum_failed`, mưa GPM, độ ẩm ERA5 và bách phân vị. Đây là đầu vào cho dashboard.
- `m13_2_nodes.csv`: mỗi nút một dòng, gồm tham số chính, lần đầu nguy hiểm, W1, W3, t_f.
- `m13_2_q13_2b.json`, `m13_2_gate_result.json`, `m13_2_environment.json`, `m13_2_experiment_config.json`, `m13_2_run_log.txt`.
- Hình: ba dải theo ngày (mưa GPM; `p_danger`, `p_w1`, `p_w3` có KTC; `cum_failed`), tô nền cửa sổ E.
- `m13_2_report.md`, tối đa 1 trang, tiếng Việt.

Mirror sang `artifacts/results/m13_2/`, `artifacts/gates/`, `reports/`.
