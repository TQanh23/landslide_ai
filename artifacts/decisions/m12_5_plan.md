# m12_5 plan: dữ liệu nút IoT mô phỏng làm dữ liệu huấn luyện cho bộ phát hiện lỗi, đánh giá trên dữ liệu thực địa Pukrongta (sim-to-real)

Ngày: 2026-10-20. Plan này được commit và mở PR trước khi viết code m12_5 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_5_deviations.md`, commit trước khi chạy tiếp. Base: `main` tại `1d1ea47`. Prototype thử nghiệm; không tuyên bố vận hành; không đánh giá cảnh báo sạt lở. Không sửa `src/iot/quality/thresholds.py`, M11, m12_1–m12_4 và kết quả của chúng.

Provenance: dữ liệu mô phỏng mang `SIMULATED_SENSOR`; tham số nhiễu và động học ước lượng từ nửa TRAIN của Pukrongta (`THIRD_PARTY_SENSOR`, CC BY 4.0) và ghi nguồn đó; bản sao gây lỗi của Pukrongta mang `SIMULATED_SENSOR` kèm cột đánh dấu như m12_3. Mọi bảng kết quả có cột `provenance` và `train_source`.

## 0. Bối cảnh và những gì đã biết trước khi viết plan

Quynh chọn (2026-10-20) dùng bộ mô phỏng nút IoT "như dữ liệu hỗ trợ cho IoT": sinh dữ liệu cho những tình huống mà dữ liệu thật thiếu, rồi đánh giá trên dữ liệu thật. Kết quả đã biết: m12_3 (quy tắc B1 macro-F1 0,370 / 0,337; RACD 0,360 / 0,323; RACD chỉ lớp quy tắc 0,630 / 0,629; cảm biến ảo R² âm ở 5/6 độ sâu do mức nền dịch chuyển) và m12_4 (học máy thua persistence vì cùng nguyên nhân). Plan này được viết sau khi biết các kết quả đó, nên bộ so sánh chính là lớp quy tắc R0, không phải B1. Chưa sinh dữ liệu mô phỏng và chưa fit mô hình nào cho m12_5.

Câu hỏi: khi dữ liệu thật quá ngắn, có nhãn ít và mức nền dịch chuyển, dữ liệu nút mô phỏng có nhãn đầy đủ có giúp một bộ phân loại học máy phát hiện lỗi cảm biến độ ẩm đất trên dữ liệu thật tốt hơn quy tắc không?

## 1. Bộ mô phỏng nút (sinh dữ liệu huấn luyện)

Lưới 10 phút UTC, 3 độ sâu `Soil20cm`, `Soil40cm`, `Soil60cm` (%), `Raindrop`, `Temperature`, `Humidity`, cùng khuôn dạng lưới với `tb.to_grid` của m12_2 để mọi hàm gây lỗi và đặc trưng dùng chung được. Mỗi "nút ảo" chạy 60 ngày; 40 nút ảo, mỗi nút một bộ tham số lấy ngẫu nhiên trong khoảng dưới đây với `numpy.random.default_rng(1000 + i)`.

**Thời tiết.** Mưa: chuỗi Markov ướt/khô theo ô 10 phút; xác suất chuyển và độ dài đợt mưa lấy trong khoảng sao cho tỷ lệ ô mưa từ 1% đến 15% (Pukrongta: Node1 3%, Node2 8%), cường độ theo phân phối gamma. `Raindrop` = 1 khi ô có mưa, như dữ liệu gốc. Nhiệt độ, độ ẩm không khí: hình sin theo ngày cộng nhiễu AR(1), ngược pha nhau; độ ẩm không khí tăng khi mưa.

**Độ ẩm đất (mô hình ba bể).** θ₁, θ₂, θ₃ cho 20/40/60 cm. Mưa thấm vào bể 1; mỗi bể thoát xuống bể dưới với tốc độ k_i·max(0, θ_i − fc_i); bốc thoát hơi từ bể 1 theo chu kỳ ngày; θ_i bị chặn trong [θ_r, θ_s]. Tham số (fc, θ_r, θ_s, k_i) lấy trong khoảng rộng để có cả đất khô (khoảng 5%) lẫn gần bão hòa (khoảng 90%) như hai nút thật.

**Mô hình cảm biến.** Số đo = θ + offset + nhiễu AR(1), làm tròn về số nguyên (độ phân giải 1%), cắt về [0, 100]. Hệ số AR(1) và độ lệch chuẩn nhiễu lấy trong khoảng ước lượng từ các đoạn CLEAN ổn định (không mưa, 6 h) của nửa TRAIN hai nút thật.

**Các hiện tượng của nút giá rẻ (nhãn theo đúng quy ước L1–L4 của m12_2):**
- Lắp lại cảm biến: 0–3 lần mỗi nút ảo, mỗi lần offset của một hoặc nhiều độ sâu nhảy một lượng ngẫu nhiên trong ±40 điểm. Nhãn CLEAN, giống dữ liệu thật (m12_2 không coi bước nhảy mức nền là lỗi). Đây là hiện tượng làm học máy thua ở m12_3, m12_4, nên bộ mô phỏng phải có nó.
- Kẹt trần 100: đoạn ngẫu nhiên giá trị 100 → nhãn `AMBIGUOUS_100`, loại khỏi chấm điểm như m12_2.
- Mất gói theo cụm (Gilbert–Elliott) và mất dữ liệu nhiều ngày → ô NaN, nhãn `FAULT_GAP` (L4).
- Số đọc bằng 0 trong 60 phút đầu sau mỗi khoảng trống > 1 h → `FAULT_STARTUP` (L1); bằng 0 rải rác ngoài khởi động → `FAULT_ZERO` (L2).

**Lỗi gây nhân tạo.** Dùng nguyên hàm `tb.inject` của m12_2 (SPIKE, STUCK, DRIFT, MISSING, ZERO, đủ các mức) lên ô CLEAN của nút ảo, seed `2000 + i`.

## 2. Kiểm tra độ giống thật (gate R, chạy trước mọi đánh giá trên TEST)

So dữ liệu mô phỏng (trước khi gây lỗi) với nửa TRAIN của Pukrongta, theo từng độ sâu, trên ô CLEAN:
- Phân vị 50, 90, 99 của |hiệu một bước|: mô phỏng nằm trong [0,5×; 2×] giá trị thật của ít nhất một nút.
- Hệ số tự tương quan trễ 1 của hiệu một bước: chênh không quá 0,2.
- Tỷ lệ ô có hiệu một bước bằng 0: chênh không quá 0,15.
- Tỷ lệ ô thiếu và tỷ lệ ô `AMBIGUOUS_100`: trong [0,5×; 2×].

Nếu gate R không đạt, được phép chỉnh khoảng tham số của bộ mô phỏng, chỉ dựa trên nửa TRAIN, tối đa 3 vòng, mỗi vòng ghi một deviation và commit trước khi chạy tiếp. Không được xem bất kỳ chỉ số nào trên TEST trước khi gate R đạt hoặc hết 3 vòng. Nếu hết 3 vòng vẫn không đạt thì vẫn chạy mục 3–5, và báo cáo ghi rõ bộ mô phỏng chưa đạt độ giống thật.

## 3. Bộ phân loại và các nguồn huấn luyện

**Bộ phân loại C (học có giám sát).** Theo từng ô × độ sâu, một `HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=17)` chung cho ba độ sâu (độ sâu là một đặc trưng phân loại). Đặc trưng chỉ dùng ô hiện tại và quá khứ (chạy được trên nút):
- hiệu một bước, |hiệu một bước|, hiệu so với trung vị 6 h trước, MAD 6 h trước;
- độ dài chuỗi giá trị bằng nhau tính đến ô hiện tại; số ô thiếu trong 1 h trước;
- hiệu một bước và hiệu 1 h của hai độ sâu còn lại;
- số ô mưa trong 1 h, 6 h, 24 h; giờ (sin, cos); độ sâu.

**Không** dùng giá trị tuyệt đối của độ ẩm, để bộ phân loại không phụ thuộc mức nền (bài học m12_3, m12_4). Nhãn huấn luyện: 1 cho ô bị gây lỗi hoặc có nhãn L1, L2, L4; 0 cho ô CLEAN; bỏ ô `AMBIGUOUS_100`. Ngưỡng xác suất chọn bằng F1 lớn nhất trên phần kiểm định của chính nguồn huấn luyện (mục dưới), ghi ra file trước khi chấm TEST.

**Kết quả cuối của một cấu hình** = lớp quy tắc R0 (ô NaN, bằng 0, ngoài [0, 100], như RACD lớp 0 ở m12_3) HOẶC bộ phân loại C.

**Ba nguồn huấn luyện:**
- **S0 chỉ dữ liệu thật:** nửa TRAIN của nút đang đánh giá, gây lỗi bằng `tb.inject` với seed `[101, 102, 103, 104, 105]` (khác seed TEST). Kiểm định: 20% thời gian cuối của TRAIN.
- **S1 chỉ mô phỏng:** 40 nút ảo. Kiểm định: 8 nút ảo giữ riêng.
- **S2 mô phỏng + thật:** gộp S0 và S1, kiểm định gộp hai phần kiểm định trên.

**Đối chứng** (tính lại trong cùng script trên cùng bản sao TEST): R0 quy tắc; B1 QC placeholder; B2 Isolation Forest; RACD (dùng lại hàm m12_3). G6 kiểm tra số của B1, B2, RACD khớp `m12_3_summary.csv`.

## 4. Đánh giá

Giống hệt m12_3 mục 3 và 5: TEST = 50% thời gian sau của mỗi nút; gây lỗi chỉ trên ô CLEAN thuộc TEST với seeds `[17, 29, 41, 53, 67]` và đúng các loại, mức của m12_3; nhãn thật L1+L2 và L4. Chỉ số: F1 theo loại lỗi, macro-F1 (5 loại gây nhân tạo + L1+L2 + L4), recall và độ trễ theo sự kiện, báo sai/ngày trên ô CLEAN tách mưa/khô, tỷ lệ ô `AMBIGUOUS_100` bị gắn cờ. Báo trung bình ± độ lệch chuẩn qua 5 seed. Không kiểm định thống kê. Báo riêng F1 trên lỗi thật (L1+L2, L4), vì đó là phần không do cùng một bộ gây lỗi sinh ra.

Phân tích phụ (mô tả): S1 với 10, 20, 40 nút ảo, để xem lượng dữ liệu mô phỏng ảnh hưởng thế nào.

## 5. Quy tắc diễn giải (chốt trước)

- Một cấu hình học máy được gọi là "tốt hơn quy tắc" khi macro-F1 cao hơn R0 trên **cả hai** nút. Một nút thì ghi là không nhất quán.
- "Dữ liệu mô phỏng có ích" khi S1 hoặc S2 có macro-F1 cao hơn S0 trên cả hai nút.
- Nếu một cấu hình tăng macro-F1 nhưng báo sai/ngày lúc khô cao hơn R0 quá 5 lần, báo cáo phải nêu điều này cạnh kết quả.
- Giới hạn phải ghi: bộ gây lỗi dùng chung giữa huấn luyện và đánh giá, nên F1 trên lỗi gây nhân tạo có thể lạc quan; lỗi thật chỉ có L1, L2, L4; 2 nút, 12–16 ngày TEST mỗi nút; dữ liệu đo ở Thái Lan; kết quả trên dữ liệu mô phỏng không phải bằng chứng năng lực ngoài thực địa.
- Không tuyên bố sim-to-real hay gây lỗi nhân tạo là ý tưởng mới; trích de Bruijn 2016. Cái mới được phép nói: bộ mô phỏng nút có mô hình thấm ba lớp và hiện tượng lắp lại cảm biến, hiệu chỉnh từ dữ liệu LoRaWAN thật, dùng để huấn luyện bộ phát hiện lỗi cho nút giám sát mái dốc.
- Báo đúng kết quả như ra, kể cả khi học máy không thắng.

## 6. Gate

- G1 SHA256 đầu vào khớp plan m12_2 mục 1.
- G2 Tái lập: sinh mô phỏng và gây lỗi hai lần cùng seed cho kết quả giống hệt (NaN-aware).
- G3 `pytest tests/` và `scratch/test_src_imports.py` pass.
- G4 Không dùng dữ liệu TEST để huấn luyện, chọn ngưỡng hay hiệu chỉnh mô phỏng: assert chỉ số ô dùng ⊂ TRAIN; ngưỡng xác suất và tham số mô phỏng ghi ra file trước khi chấm TEST.
- G5 `src/iot/quality/thresholds.py` không đổi; chỉ có file m12_5 mới.
- G6 B1, B2, RACD tính lại khớp `m12_3_summary.csv` (sai khác ≤ 1e-9).
- R gate độ giống thật (mục 2), báo PASS/FAIL riêng, không chặn chạy sau 3 vòng.

## 7. Đầu ra

- Code: `experiments/iot/m12/run_m12_5_sim2real.py` (bộ mô phỏng nằm trong script này; việc chuyển vào `src/iot/simulator/` để dành cho m12_6, cùng với đồng bộ schema v2).
- `results/m12_5/`: `m12_5_sim_params.csv`, `m12_5_realism.csv`, `m12_5_thresholds.json`, `m12_5_metrics_cell.csv`, `m12_5_metrics_event.csv`, `m12_5_false_alarms.csv`, `m12_5_ambiguous100.csv`, `m12_5_sim_size.csv`, `m12_5_summary.csv`, `m12_5_gate_result.json`, `m12_5_environment.json`, `m12_5_experiment_config.json`, `m12_5_report.md` (tối đa 2 trang), hình cho bài báo (ví dụ chuỗi mô phỏng cạnh chuỗi thật; macro-F1 theo nguồn huấn luyện).
- Bản sao: `artifacts/gates/`, `artifacts/results/m12_5/`, `reports/m12_5_report.md`.

## 8. Số hiệu và lịch

- m12_5 là bước này. Việc đồng bộ bộ mô phỏng với `config/sensor_schema.yaml`, chuyển vào `src/iot/simulator/`, mô hình biến dạng và cảnh báo (danh sách Quynh gửi 2026-10-20) để sang m12_6 trở đi, sau hạn bài AI4CONS.
- Lịch: 20/10 commit plan; 20–21/10 viết code, gate R, chạy; 21–22/10 báo cáo và viết lại bài.
