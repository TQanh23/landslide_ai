# m12_7 plan: dự báo độ ẩm đất bằng học máy cho cảnh báo sớm trên nút IoT, kết hợp mô phỏng và dữ liệu LoRaWAN thực địa

Ngày: 2026-10-20. Plan này được commit và mở PR trước khi viết code m12_7 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_7_deviations.md`, commit trước khi chạy tiếp. Base: `main` tại `739a161`. Prototype thử nghiệm; không tuyên bố vận hành. Không sửa `src/iot/quality/thresholds.py`, M11, m12_1–m12_6 và kết quả của chúng.

Provenance: dữ liệu nút mô phỏng và sự kiện phá hủy mô phỏng mang `SIMULATED_SENSOR` (phá hủy không phải `HISTORICAL_EVENT`); tham số nhiễu ước lượng từ nửa TRAIN của Pukrongta (`THIRD_PARTY_SENSOR`, CC BY 4.0). Mọi bảng kết quả có cột `provenance` và `train_source`.

## 0. Bối cảnh và những gì đã biết

Quynh chọn (2026-10-20) hướng ghép cho bài AI4CONS: AI dự báo độ ẩm đất vài giờ tới, rồi dùng giá trị dự báo để cảnh báo sớm hơn. m12_5 dừng trước khi viết code (`m12_5_deviations.md` D1). Đã biết trước khi viết plan: ở m12_4, persistence (P0) dự báo tốt hơn HGB và MLP trên TEST Pukrongta vì mức nền cảm biến dịch chuyển, và HGB của m12_4 dùng giá trị tuyệt đối làm đặc trưng; Node1 TEST không có mưa, Node2 có khoảng 1–2 đợt mưa dùng được. Chưa sinh dữ liệu mô phỏng và chưa fit mô hình nào cho m12_7. Tài liệu nền: `/mnt/project-files/papers/tai_lieu_huong_ghep.md` (Orland 2020, Hemalatha 2019, Cheon 2025, Peres & Cancelliere 2014).

Câu hỏi:
- **Q1 (dữ liệu thật):** bộ dự báo HGB không dùng mức nền, học từ dữ liệu mô phỏng, có dự báo độ ẩm 3 h và 6 h trên Pukrongta tốt hơn persistence và ngoại suy tuyến tính không?
- **Q2 (kịch bản mô phỏng):** cảnh báo theo độ ẩm dự báo có báo trước phá hủy sớm hơn cảnh báo theo độ ẩm đo được và theo góc nghiêng, mà không tăng báo động giả không? Mất gói làm điều đó thay đổi ra sao?

## 1. Bộ mô phỏng nút mái dốc

Lưới 10 phút UTC, cùng khuôn dạng lưới với `tb.to_grid` của m12_2. Biến: `Soil20cm`, `Soil40cm`, `Soil60cm` (%), `Raindrop`, `Temperature`, `Humidity`, góc nghiêng `tilt` (độ). Mỗi nút ảo chạy 60 ngày; tham số lấy với `numpy.random.default_rng(3000 + i)`.

- **Thời tiết, độ ẩm, mô hình cảm biến, lắp lại cảm biến, mất gói, nhãn L1–L4:** đúng như plan m12_5 mục 1 (mưa Markov ướt/khô với cường độ gamma, tỷ lệ ô mưa 1–15%; mô hình ba bể có thấm xuống dưới, bốc thoát hơi theo ngày, field capacity và bão hòa; nhiễu AR(1), làm tròn 1%, cắt [0, 100]; 0–3 lần nhảy offset ±40 điểm, nhãn CLEAN; kẹt trần 100 → `AMBIGUOUS_100`; mất gói Gilbert–Elliott và mất nhiều ngày → `FAULT_GAP`; số 0 khi khởi động → `FAULT_STARTUP`).
- **Biến dạng (mới).** Dịch chuyển D(t) tăng với vận tốc v = A·max(0, θ₆₀ − θ_crit)ⁿ·(1 + D/D₀), trong đó θ₆₀ là độ ẩm thật (không nhiễu, không offset) ở 60 cm. Hệ số (1 + D/D₀) tạo pha gia tốc, cho đường nghịch đảo vận tốc gần tuyến tính trước phá hủy như Fukuzono 1985. Phá hủy tại t_f khi D ≥ D_fail; sau t_f chuỗi dừng. Góc nghiêng đo được = góc ban đầu + c·D + nhiễu AR(1) ước lượng từ đoạn ổn định của `Rotation X` trên TRAIN Pukrongta, làm tròn 0,01°.
- **Khoảng tham số** (A, n, D₀, D_fail, c, θ_crit) chọn sao cho 40–60% nút ảo bị phá hủy trong 60 ngày. Tỷ lệ này được kiểm khi sinh, trước mọi đánh giá cảnh báo; nếu lệch thì chỉnh θ_crit một lần, ghi deviation.

**Tập nút ảo:** 24 nút TRAIN, 8 nút VAL, 16 nút TEST. 8 trong 16 nút TEST lấy tham số trong cùng khoảng với TRAIN (TEST-in). 8 nút còn lại có cường độ mưa ×1,5 và tốc độ thoát nước nằm ngoài khoảng của TRAIN (TEST-out), để kiểm tra mô hình có chỉ học thuộc bộ mô phỏng không.

## 2. Kiểm tra độ giống thật (gate R)

Như plan m12_5 mục 2: so các đặc trưng thủy văn và cảm biến (độ ẩm, mưa, góc nghiêng khi không biến dạng) của nút ảo TRAIN với nửa TRAIN Pukrongta, trước mọi đánh giá. Chỉnh tối đa 3 vòng, chỉ dựa trên TRAIN, mỗi vòng một deviation. Hết 3 vòng chưa đạt thì vẫn chạy và ghi rõ trong báo cáo. Biến dạng và phá hủy không so được với Pukrongta (dữ liệu không có sạt lở).

## 3. Bộ dự báo

Đích: Δ_d = x_d(t + h) − x_d(t) cho từng độ sâu d, h ∈ {18 ô (3 h), 36 ô (6 h)}. Dự báo x̂_d(t + h) = x_d(t) + Δ̂_d, cắt [0, 100].

- **P0 persistence:** Δ̂ = 0.
- **P1 ngoại suy tuyến tính:** Δ̂ = h × (x_d(t) − x_d(t − 6)) / 6.
- **H (HGB không dùng mức nền):** mỗi độ sâu, mỗi h một `HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=17)`. Đặc trưng chỉ dùng t và quá khứ, **không có giá trị độ ẩm tuyệt đối**: hiệu của cả 3 độ sâu trong 10 phút, 1 h, 3 h; số ô mưa trong 1 h, 6 h, 24 h; số ô kể từ đầu đợt mưa gần nhất (cắt ở 144); giờ (sin, cos). Chỉ dùng cặp (t, t + h) mà mọi ô cần đều CLEAN và cùng một đoạn liên tục, như m12_4.
- **Ba nguồn huấn luyện của H:** S0 = TRAIN Pukrongta của nút đang đánh giá; S1 = 24 nút ảo TRAIN; S2 = S0 + S1. Không chỉnh tham số mô hình trên bất kỳ tập nào.

## 4. Đánh giá A: dự báo trên dữ liệu thật (Q1)

TEST = 50% thời gian sau của mỗi nút Pukrongta (như m12_3, m12_4). Chấm mọi cặp (t, t + h) hợp lệ trong TEST. Chỉ số: MAE theo độ sâu và trung bình 3 độ sâu, cho h = 3 h, 6 h; tách "khô" và "trong 24 h sau khi bắt đầu mưa" (Node1 TEST không có mưa nên phần mưa chỉ có Node2, chỉ mô tả). Kỹ năng = 1 − MAE/MAE_P0.

**Quy tắc (chốt trước):** H với nguồn S được gọi là "tốt hơn trên dữ liệu thật" khi MAE trung bình 3 độ sâu thấp hơn cả P0 và P1 ở **cả hai** h trên **cả hai** nút. "Dữ liệu mô phỏng có ích" khi S1 hoặc S2 tốt hơn S0 theo cùng tiêu chí.

## 5. Đánh giá B: cảnh báo trên kịch bản mô phỏng (Q2)

Trên 16 nút ảo TEST, báo riêng TEST-in và TEST-out. Ô bị lớp quy tắc R0 (NaN, bằng 0, ngoài [0, 100]) gắn cờ thì không dùng; bộ cảnh báo giữ trạng thái của ô hợp lệ gần nhất.

Bộ cảnh báo:
- **W1 độ ẩm đo:** báo khi x_60(t) ≥ θ_alarm.
- **W2 độ ẩm dự báo (AI):** báo khi x̂_60(t + 6 h) ≥ θ_alarm, x̂ từ H nguồn S1.
- **W2b độ ẩm dự báo (không AI):** như W2 nhưng x̂ từ P1, để tách phần đóng góp của AI.
- **W3 góc nghiêng:** báo khi |tilt(t) − tilt(t − 24 h)| ≥ τ_tilt.

**Chọn ngưỡng** (θ_alarm riêng cho W1, W2, W2b; τ_tilt cho W3) trên 8 nút VAL: ngưỡng cho thời gian báo trước trung vị lớn nhất, với điều kiện số đợt báo động giả ≤ 0,5 đợt/30 ngày. Ngưỡng ghi ra file trước khi chạy TEST.

**Chỉ số:** một đợt báo động bắt đầu khi bộ cảnh báo chuyển sang báo và kết thúc sau 6 h không báo. Phát hiện = có đợt báo bắt đầu trong [t_f − 72 h, t_f). Thời gian báo trước = t_f − thời điểm bắt đầu đợt báo đầu tiên trong cửa sổ đó. Báo động giả = đợt báo trên nút không phá hủy, hoặc bắt đầu trước t_f − 72 h. Báo tỷ lệ phát hiện, thời gian báo trước trung vị và p25, số báo động giả/30 ngày.

**Mất gói:** chạy lại đánh giá B với mất gói Gilbert–Elliott trung bình 0% và 20% (cụm trung bình 3 gói, seeds `[17, 29, 41, 53, 67]`), chồng lên mất gói sẵn có của bộ mô phỏng.

**Quy tắc (chốt trước):** W2 được gọi là "cảnh báo sớm hơn nhờ dự báo" khi thời gian báo trước trung vị lớn hơn W1 ít nhất 1 h, tỷ lệ phát hiện không thấp hơn W1, và báo động giả/30 ngày không cao hơn W1, ở **cả** TEST-in và TEST-out, với mất gói 0%. So W2 với W2b để biết phần lợi là của AI hay của việc dự báo nói chung.

## 6. Diễn giải và giới hạn (chốt trước)

- Thời gian báo trước, tỷ lệ phát hiện và báo động giả chỉ đo trên kịch bản mô phỏng; không phải số đo thực địa và không chứng minh năng lực cảnh báo (invariant 5). Chỉ đánh giá A dùng dữ liệu đo thật.
- Quy luật biến dạng và θ_crit là giả định của bộ mô phỏng; W1, W2 có lợi thế vì phá hủy trong mô phỏng được điều khiển bởi độ ẩm 60 cm. Báo cáo phải ghi điều này.
- Không tuyên bố dự báo độ ẩm bằng AI cho cảnh báo, hay huấn luyện AI trên mô phỏng, là mới; trích Orland 2020, Hemalatha 2019, Thirugnanam 2020, Cheon 2025, Leonarduzzi 2022, Peres & Cancelliere 2014. Cái mới được phép nói: nút LoRaWAN giá rẻ có lắp lại cảm biến; bộ mô phỏng hiệu chỉnh nhiễu từ dữ liệu LoRaWAN thật với phần dự báo kiểm trên dữ liệu thật; lợi ích đo bằng thời gian báo trước trong một chuỗi nút IoT.
- Báo đúng kết quả như ra, kể cả khi H hoặc W2 không thắng.

## 7. Gate

- G1 SHA256 đầu vào khớp plan m12_2 mục 1.
- G2 Tái lập: sinh mô phỏng hai lần cùng seed cho kết quả giống hệt (NaN-aware).
- G3 `pytest tests/` và `scratch/test_src_imports.py` pass.
- G4 Không rò rỉ: assert ô dùng để fit H ⊂ TRAIN Pukrongta hoặc nút ảo TRAIN; ngưỡng cảnh báo chỉ chọn trên nút VAL và ghi ra file trước khi chạy TEST; tham số mô phỏng chỉnh chỉ theo TRAIN.
- G5 `src/iot/quality/thresholds.py` không đổi; chỉ có file m12_7 mới.
- G6 Provenance: dữ liệu mô phỏng chỉ mang `SIMULATED_SENSOR`, dữ liệu Pukrongta chỉ mang `THIRD_PARTY_SENSOR`, không trộn trong cùng một bảng mà không có cột `provenance`.
- R độ giống thật (mục 2), báo PASS/FAIL riêng.

## 8. Đầu ra

- Code: `experiments/iot/m12/run_m12_7_forecast_warning.py` (bộ mô phỏng nằm trong script; chuyển vào `src/iot/simulator/` để sau).
- `results/m12_7/`: `m12_7_sim_params.csv`, `m12_7_realism.csv`, `m12_7_forecast_real.csv`, `m12_7_warning_thresholds.json`, `m12_7_warning_sim.csv`, `m12_7_warning_loss.csv`, `m12_7_summary.csv`, `m12_7_gate_result.json`, `m12_7_environment.json`, `m12_7_experiment_config.json`, `m12_7_report.md` (tối đa 2 trang), hình cho bài báo (chuỗi mô phỏng cạnh chuỗi thật; ví dụ một kịch bản phá hủy với thời điểm báo của W1, W2, W3; kỹ năng dự báo trên Pukrongta).
- Bản sao: `artifacts/gates/`, `artifacts/results/m12_7/`, `reports/m12_7_report.md`.

## 9. Lịch

20/10 commit plan; 20–21/10 viết code, gate R, chạy; 21–22/10 báo cáo và viết lại bài AI4CONS.
