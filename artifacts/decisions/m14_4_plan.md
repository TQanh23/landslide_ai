# m14_4 plan: độ sâu cảm biến và mưa tích lũy cho quy tắc gần bão hòa

Ngày: 2026-11-04. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_4_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `ca55f1f`. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA.

Không sửa: `src/`; `config/simulator_v1.yaml`; `src/iot/quality/thresholds.py`; kết quả m12_x, m13_x, m14_1, m14_2, m14_3, m15_1; dữ liệu trong `satelite_data/data/` và `data/m14_2/`. Không chạy lại HYDRUS.

Provenance: như m14_3. Mưa GPM là `HISTORICAL_REMOTE_SENSING`; chuỗi nút là `SIMULATED_SENSOR`.

## 0. Vì sao có m14_4, và những gì đã thấy trước

m14_3: W1 không bắt được đợt FS < 1 nào (`W1_BLIND`), còn WS ở 60 cm bắt được 0,6–0,8 nhưng báo sai 1,7–4,0 lần / 30 ngày trên SELECT, nên không chọn được κ (`WS_NOT_SELECTED`). Cách giải thích (chưa kiểm): 60 cm bão hòa là điều kiện cần, nhưng FS phụ thuộc áp lực nước ở mặt trượt (100–300 cm).

Đã thấy trước khi viết plan: toàn bộ report, CSV và deviation của m14_2, m14_3, gồm chỉ số của WS κ = 0–2 ở 60 cm trên cả SELECT và EVAL. Vì vậy kết quả của WS60 trong m14_4 đã biết trước; WS60 chỉ là mốc so sánh.

**Chưa xem:** θ ở 100–300 cm qua cảm biến ảo; mọi bộ báo dùng mưa; quy tắc WS trên bất kỳ độ sâu nào khác 60 cm.

Câu hỏi:
- **Q14_4a (verdict):** đặt cảm biến độ ẩm ở độ sâu mặt trượt (WSz) thì có đạt phát hiện ≥ 0,5 với báo sai ≤ 1,0 lần / 30 ngày không?
- **Q14_4b (verdict):** giữ cảm biến 60 cm nhưng chỉ báo khi mưa GPM 72 h đủ lớn (WSR) thì có đạt cùng tiêu chí không?
- **Q14_4c (mô tả):** WSz, WSR, WS60 xếp hạng thế nào theo cặp ô; cận trên của một áp kế lý tưởng ở mặt trượt; chi phí của lớp cảm biến.

## 1. Dữ liệu, sự thật, nút

- Giống m14_3 (plan mục 1–2, D1–D5): cùng parquet m14_2 (SHA256 theo manifest), cùng lần chạy, cùng định nghĩa đợt nguy hiểm, cùng ô, cùng chia SELECT (năm lẻ) / EVAL (năm chẵn), cùng 1030 nút với cùng seed 140000–142094. Import hàm của `run_m14_3_detector_truth.py`, không chép lại.
- **Kênh sâu:** với mỗi ô, cảm biến sâu đặt ở đúng z của ô (100, 150, 200 hay 300 cm, đều là điểm quan trắc của m14_2). Chuỗi đo của kênh sâu được sinh bằng cùng `sensor.draw` của nút (cùng seed) và `sensor.apply`, với cột thứ ba của θ là θ_z thay cho θ₆₀. Như vậy kênh sâu dùng đúng nhiễu, lệch và mất gói của kênh 60 cm, và hai kênh so được theo cặp.
- **Mưa:** tổng mưa GPM trong (t − 72 h, t], tính trên mưa giờ đầu vào HYDRUS (mưa ngày chia đều, như m14_2 D6). MCC dùng file `YenBai_001` (m14_2 D17), TT dùng `data/m14_2/gpm_TT.csv`. Mất gói không áp cho mưa: giả định nút có máy đo mưa ghi được đủ.

## 2. Bộ báo (chốt trước)

Mọi bộ báo dùng `ws_score`, `hold_alarm`, `episodes` của m14_3 và `detectors.py`.

- **WS60:** WS ở 60 cm, κ ∈ {0, 1, 2}. Mốc so sánh.
- **WSz:** cùng quy tắc trên kênh sâu ở z của ô, κ ∈ {0, 1, 2}.
- **WSR:** WS60 bật **và** mưa 72 h ≥ r, với κ ∈ {0, 1, 2} × r ∈ {30, 50, 80, 120} mm (12 cặp). Quyết định giữ như `hold_alarm` trên điểm số min(ws_score + κ, R72 − r) ≥ 0.
- **WP (chỉ mô tả, cận trên):** áp kế lý tưởng ở z, không nhiễu: bật khi h(z) ≥ h*, với h* ∈ {−20, −10, 0} cm. Không có mô hình cảm biến cho áp kế, nên WP không vào verdict.

**Chọn trên SELECT, chuỗi đo** (giống m14_3 mục 4): với mỗi bộ báo WS60, WSz, WSR, lấy tham số có phát hiện trung vị qua ô cao nhất trong các tham số có báo sai trung vị ≤ 1,0 lần / 30 ngày. Hòa thì chọn κ nhỏ hơn, rồi r lớn hơn. Không tham số nào đạt thì ghi `NO_CANDIDATE`. Ghi `m14_4_selected.json` (flush, log thời điểm) trước khi chấm EVAL.

## 3. Chấm và bảng diễn giải (chốt trước)

Phát hiện, lead, báo sai và tổng hợp theo ô: đúng m14_3 mục 5 và D4–D5. KTC 95 % bootstrap theo ô, 2000 lần, `rng(17)`.

Cho mỗi bộ báo WSz (Q14_4a) và WSR (Q14_4b), trên EVAL, chuỗi đo:
- `PASS`: có tham số được chọn, phát hiện trung vị ≥ 0,5 **và** báo sai trung vị ≤ 1,0 lần / 30 ngày.
- `FAIL_EVAL`: có tham số được chọn, nhưng trượt một trong hai điều kiện trên EVAL.
- `NO_CANDIDATE`: không chọn được tham số trên SELECT.

**Q14_4c (mô tả):**
- So theo cặp ô (EVAL, chuỗi đo, tham số đã chọn; nếu `NO_CANDIDATE` thì dùng κ = 0, r = 50 và ghi rõ): chênh phát hiện và chênh báo sai của WSz − WS60, WSR − WS60, WSz − WSR, kèm KTC.
- Theo cột (B1, B2′(150), B2′(300)) và theo z.
- Không nhiễu − đo cho WSz và WSR.
- WP: phát hiện, lead, báo sai ở ba h*.
- Cấu hình chính m14_2: 4 đợt, mỗi đợt một dòng, mọi bộ báo.

## 4. Giới hạn (chốt trước)

- Mọi giới hạn của m14_3 mục 7 vẫn áp dụng: sự thật là FS < 1 của mô hình, các ô không độc lập, mưa ngày chia đều.
- Kênh sâu dùng nhiễu của cảm biến 60 cm Pukrongta; chưa có số đo nào cho cảm biến chôn ở 1–3 m. Lắp cảm biến ở độ sâu đó tốn công và có thể làm xáo trộn đất, điều này không được mô hình hóa.
- Mặt trượt z là giả định của lưới. Trong thực tế độ sâu mặt trượt không biết trước, nên WSz đo giá trị của việc "đặt đúng độ sâu", là cận trên cho cảm biến sâu.
- Mưa của WSR là chính mưa đầu vào HYDRUS (cùng điểm GPM), nên WSR được lợi vì không có sai số giữa mưa đo và mưa tác động. Máy đo mưa thật tại sườn dốc sẽ khác GPM 0,1°.
- WP không có nhiễu, không có mất gói: chỉ là cận trên.
- WS60 đã được chấm trên EVAL ở m14_3; kết quả của nó trong m14_4 không phải phép thử mới.

## 5. Gate

- G1: SHA256 của đầu vào m14_2 và đầu ra m14_3 khớp manifest; với kênh 60 cm, WS60 tái lập đúng chỉ số của `m14_3_cell_metrics.csv` (SELECT và EVAL, ba κ; sai số ≤ 1e−9).
- G2: kênh sâu tái lập: hai lần sinh cùng seed cho chuỗi giống hệt (NaN-aware); với z = 60 giả lập (thay θ_z bằng θ₆₀), kênh sâu trùng kênh 60 cm.
- G3: tổng mưa 72 h tại cuối mỗi ngày bằng tổng GPM 3 ngày (≤ 1e−9 mm).
- G4: tham số được ghi trước khi chấm EVAL (thứ tự trong log).
- G5: `pytest tests/` PASS.

## 6. Đầu ra

`experiments/temporal/m14/run_m14_4_sensor_depth.py`; `results/m14_4/`:
- `m14_4_cell_metrics.csv`, `m14_4_episodes.csv`, `m14_4_selected.json`, `m14_4_paired.csv`, `m14_4_verdict.json`;
- `m14_4_gate_result.json`, `m14_4_environment.json`, `m14_4_experiment_config.json`, `m14_4_run_log.txt`;
- hình: θ₆₀, θ_z, mưa 72 h, FS và các bộ báo quanh vài đợt của cấu hình chính;
- `m14_4_report.md`, tối đa 1 trang, tiếng Việt. Câu bắt buộc: "Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật; đây không phải khuyến nghị lắp đặt đã kiểm chứng."

Mirror sang `artifacts/results/m14_4/`, `artifacts/gates/`, `reports/`. File > 10 MB chỉ ghi SHA256 trong manifest. Cập nhật dòng M14 trong `README.md`.
