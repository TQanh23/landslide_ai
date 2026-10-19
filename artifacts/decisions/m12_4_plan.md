# m12_4 plan: dự báo độ ẩm đất trên nút để giảm truyền LoRaWAN (dual prediction)

Ngày: 2026-10-19. Plan này được commit và push trước khi viết code m12_4 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_4_deviations.md`, commit trước khi chạy tiếp. Prototype thử nghiệm; không tuyên bố vận hành, không đo năng lượng thật. Dữ liệu: `THIRD_PARTY_SENSOR` (Pukrongta et al., CC BY 4.0). Việc truyền gói là mô phỏng trên dữ liệu thật; đầu ra ghi tag `THIRD_PARTY_SENSOR` kèm `transmission=SIMULATED`.

Bối cảnh: Quynh chọn (2026-10-19) đổi đề tài bài AI4CONS 2026 sang dự báo độ ẩm đất. Plan được viết sau khi xem số liệu mô tả (thời điểm mưa theo ngày, chuỗi trung bình 3 giờ quanh các đợt mưa, số ô CLEAN), nhưng trước khi fit bất kỳ mô hình nào. Các số liệu mô tả đó cho thấy chỉ có 1–2 đợt mưa dùng được, nên đánh giá dự báo bằng số gói truyền ở cùng sai số cho phép thay vì chỉ bằng MAE.

## 1. Bài toán

Nút đo 3 độ sâu `Soil20cm`, `Soil40cm`, `Soil60cm` mỗi 10 phút (lưới m12_2 R1). Nút và gateway chạy cùng một bộ dự báo, chỉ dùng thông tin gateway cũng có. Tại mỗi ô, nút so giá trị đo với giá trị dự báo; nếu |x_d − x̂_d| > ε ở bất kỳ độ sâu nào thì gửi một gói chứa cả 3 độ sâu, và cả hai bên cập nhật trạng thái theo giá trị thật. Nếu không, gateway dùng x̂ làm giá trị tái tạo. Gói cũng được gửi khi: (a) trạng thái mưa đổi (mưa = `Raindrop` > 0 trong ô hoặc 1 h trước, định nghĩa m12_2); (b) đã 6 h không gửi (heartbeat); (c) ô đầu tiên sau một đoạn mất dữ liệu.

Ô không phải CLEAN (theo nhãn L1–L4 của m12_2; ô AMBIGUOUS_100 coi như thiếu) không được đo, không tính điểm, và đoạn sau nó bắt đầu lại như (c).

## 2. Bộ dự báo

Thông tin gateway có: giá trị 3 độ sâu ở gói gần nhất và gói trước đó, số ô k từ gói gần nhất, trạng thái mưa hiện tại và số ô từ lúc bắt đầu đợt mưa gần nhất (biết qua gói (a)), giờ trong ngày.

- **P0 persistence (send-on-delta):** x̂ = giá trị ở gói gần nhất.
- **P1 xu hướng tuyến tính:** ngoại suy từ hai gói gần nhất, giới hạn trong [0, 100].
- **P2 HGB:** mỗi độ sâu một `HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=17)` dự đoán Δ = x_d(t0 + k) − x_d(t0) từ đặc trưng trên (giá trị gói gần nhất của 3 độ sâu, hiệu giữa hai gói gần nhất chia cho khoảng cách ô, k, trạng thái mưa, số ô từ đầu đợt mưa, giờ sin/cos). Học trên mọi cặp (t0, t0 + k), k = 1…36, trong đó t0 và t0 + k đều là ô CLEAN thuộc TRAIN, cùng một đoạn liên tục.
- **P3 MLP:** `MLPRegressor(hidden_layer_sizes=(32, 32), max_iter=500, early_stopping=True)` cùng đặc trưng và đích như P2, đặc trưng chuẩn hóa theo TRAIN; chạy với seeds `[17, 29, 41, 53, 67]`.
- **Baseline lấy mẫu cố định:** gửi mỗi 10, 30, 60 phút, giữ giá trị gần nhất; báo sai số (không có giới hạn ε).

Δ thay vì giá trị tuyệt đối để mô hình không phụ thuộc mức nền của cảm biến (bài học từ m12_3, R² âm do lắp lại cảm biến).

## 3. Chia dữ liệu

- **Trong node (chính):** theo thời gian, 50% ô lưới đầu = TRAIN, 50% sau = TEST (như m12_3). P2, P3 fit trên TRAIN; mô phỏng truyền và chấm trên TEST.
- **Chéo node (phụ):** fit trên toàn bộ một node, chấm trên TEST của node kia.

## 4. Chỉ số

Trên TEST, cho từng node, mỗi ε ∈ {1, 2, 3, 5} (điểm phần trăm; độ phân giải cảm biến là 1):
- Số gói/ngày (chỉ số chính), tách theo nguyên nhân (vượt ε, mưa đổi, heartbeat, sau mất dữ liệu) và theo lúc mưa/khô.
- Airtime LoRa/ngày theo công thức Semtech (SX1276 datasheet), payload 12 byte, BW 125 kHz, CR 4/5, preamble 8, header bật, CRC bật, SF7 và SF10.
- Tỷ lệ gói tiết kiệm so với P0 và so với gửi cố định 10 phút.
- Sai số tái tạo trên ô CLEAN: MAE, sai số lớn nhất, MAE riêng lúc mưa.
- Kỹ năng dự báo thuần (mô tả): MAE của P1–P3 so với P0 ở k = 6, 18, 36 trên TEST.
- P3 báo trung bình ± độ lệch chuẩn qua 5 seed. Không kiểm định thống kê.

## 5. Quy tắc diễn giải (chốt trước)

- Một bộ dự báo học (P2 hoặc P3) được gọi là "tốt hơn" khi số gói/ngày thấp hơn cả P0 và P1 ở ít nhất 3 trên 4 mức ε, trên **cả hai** node, ở giao thức trong node. Nếu chỉ một node thì ghi là không nhất quán. Kết quả chéo node chỉ là phụ.
- Không tuyên bố dual prediction là mới; trích Santini & Römer 2006 và các tổng quan về giảm dữ liệu trong WSN. Cái mới được phép nói: dự báo có xét mưa cho nút LoRaWAN giám sát mái dốc, đánh giá trên dữ liệu thật.
- 2 node, 12–16 ngày TEST, Node1 TEST không có mưa, chỉ khoảng 1–2 đợt mưa dùng được; airtime không phải năng lượng đo; không đánh giá cảnh báo sạt lở.
- Báo đúng kết quả như ra, kể cả khi P2, P3 không thắng.

## 6. Gate

- G1 SHA256 đầu vào khớp plan m12_2 mục 1.
- G2 Giới hạn sai số: với P0–P3, |x − x̂| ≤ ε tại mọi ô CLEAN được chấm (assert, NaN-aware).
- G3 `pytest tests/` và `scratch/test_src_imports.py` pass.
- G4 Không fit gì trên TEST (assert chỉ số ô dùng để fit ⊂ TRAIN ở giao thức trong node).
- G5 `src/iot/quality/thresholds.py` không đổi; chỉ có file m12_4 mới.

## 7. Đầu ra

- Code: `experiments/iot/m12/run_m12_4_dual_prediction.py`.
- `results/m12_4/`: `m12_4_split.csv`, `m12_4_packets.csv`, `m12_4_reconstruction.csv`, `m12_4_forecast_skill.csv`, `m12_4_summary.csv`, `m12_4_gate_result.json`, `m12_4_environment.json`, `m12_4_experiment_config.json`, `m12_4_report.md` (tối đa 2 trang), hình cho bài báo (đường số gói theo ε, chuỗi tái tạo quanh đợt mưa 7/4 ở Node2).
- Bản sao: `artifacts/gates/`, `artifacts/results/m12_4/`, `reports/m12_4_report.md`.
