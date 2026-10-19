# m12_3 plan: bộ phát hiện lỗi độ ẩm đất dựa trên phần dư liên độ sâu, có xét mưa (RACD)

Ngày: 2026-10-19. Plan này được commit và push trước khi viết code m12_3 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_3_deviations.md`, commit trước khi chạy tiếp. Base: nhánh `claude/project-thread-dni6oa` sau `e0407b0`. Prototype thử nghiệm; không tuyên bố vận hành. Dữ liệu: `THIRD_PARTY_SENSOR` (Pukrongta et al., CC BY 4.0); bản sao gây lỗi mang `SIMULATED_SENSOR` kèm cột đánh dấu ô bị gây lỗi.

Bối cảnh: Quynh quyết định (2026-10-19) bỏ m12_2 như một bài đánh giá và chuyển bài AI4CONS 2026 sang đề xuất phương pháp. m12_2 dừng trước khi có kết quả (xem `m12_2_deviations.md` D7). m12_3 dùng lại phần đọc dữ liệu, nhãn L1–L4, lưới 10 phút và hàm gây lỗi của `run_m12_2_pukrongta_qc_eval.py` làm bộ kiểm thử; nhãn chỉ dùng để đánh giá, không dùng để xây phương pháp.

## 1. Phương pháp đề xuất (RACD)

Áp cho 3 cảm biến độ ẩm đất `Soil20cm`, `Soil40cm`, `Soil60cm` của từng node. Nhiệt độ và độ ẩm không khí chỉ làm đầu vào.

- **Lớp 0, quy tắc vật lý:** ô NaN, ô bằng 0, ô ngoài [0, 100] → lỗi.
- **Lớp 1, cảm biến ảo:** mỗi độ sâu d có một `HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=17)` dự đoán x_d(t). Đặc trưng (chỉ t và quá khứ): giá trị hai độ sâu còn lại tại t; hiệu của hai độ sâu đó so với 1 h và 6 h trước; số ô có `Raindrop` > 0 trong 1 h, 6 h, 24 h trước (gồm t); `Temperature`, `Humidity` tại t; giờ trong ngày (sin, cos). **Không** dùng giá trị quá khứ của chính độ sâu d, để lỗi kẹt và trôi không được mô hình "học theo".
- **Lớp 2, ngưỡng theo điều kiện mưa:** phần dư r = |x_d − x̂_d|. Ngưỡng τ_wet, τ_dry = quantile 0,995 của r trên ô huấn luyện, tính riêng cho ô "đang mưa" (định nghĩa mưa của m12_2: `Raindrop` > 0 trong ô hoặc 1 h trước) và ô khô. Ô bị gắn cờ nếu r > τ theo điều kiện của ô.
- Ô bị gắn cờ nếu lớp 0 hoặc lớp 2 gắn cờ. Nếu một trong hai độ sâu đầu vào là NaN hoặc lỗi lớp 0, ô đó chỉ được đánh giá bằng lớp 0.

Phương pháp không dùng nhãn lỗi: mô hình và ngưỡng chỉ học từ dữ liệu của chính node.

## 2. Chia dữ liệu

Theo thời gian, cho từng node: 50% số ô lưới đầu = TRAIN, 50% sau = TEST. Mô hình fit trên ô TRAIN có nhãn CLEAN ở cả 3 độ sâu (ô AMBIGUOUS_100 không làm đích huấn luyện). Mọi phương pháp chỉ được fit trên TRAIN. Lỗi chỉ được gây trên TEST. Chỉ số chỉ tính trên TEST.

## 3. Bộ kiểm thử

Dùng nguyên các hàm của m12_2: nhãn L1–L4 (plan m12_2 mục 2), lưới 10 phút (R1), thang s (R3), gây lỗi SPIKE {5, 10, 20}·s, STUCK {1 h, 3 h, 12 h}, DRIFT {5, 10, 20} trong 24 h, MISSING {30 phút, 2 h, 12 h}, ZERO {10 phút, 1 h}; mỗi (node, seed, loại, mức) một bản sao (m12_2 D2); 20 sự kiện, cách nhau ≥ 6 h, chỉ trên ô CLEAN thuộc TEST; seeds `[17, 29, 41, 53, 67]`. Chỉ gây lỗi lên 3 độ sâu.

## 4. So sánh

- **B1 QC placeholder:** `apply_qc` với `PLACEHOLDER_UNCALIBRATED` (độ ẩm ÷ 100).
- **B2 Isolation Forest theo bài gốc:** 13 cột số, `contamination = 175/17410`, `random_state = 17`, fit trên TRAIN; gắn cờ theo dòng, áp cho cả 3 độ sâu của dòng; dòng có NaN tính là bị gắn cờ.
- **B3 z-score trượt bền:** như M3 của m12_2 với z = 4 cố định.
- **RACD** (đầy đủ).
- **Ablation:** RACD-noRain (một ngưỡng chung quantile 0,995, không chia mưa/khô); RACD-noCross (bỏ đặc trưng của hai độ sâu còn lại, chỉ giữ mưa, nhiệt độ, độ ẩm KK, giờ); RACD-rulesOnly (chỉ lớp 0).

Không tinh chỉnh tham số nào trên nhãn.

## 5. Chỉ số

Trên TEST của từng node, theo ô × độ sâu (B2 theo dòng như trên):
- Mỗi loại × mức gây lỗi: precision, recall, F1, tính trên ô gây lỗi loại đó (dương) và ô CLEAN (âm) (m12_2 D3).
- Lỗi thật: L1+L2 và L4 riêng, trên bản không gây lỗi.
- Theo sự kiện: tỷ lệ sự kiện phát hiện được, độ trễ trung vị.
- Báo sai mỗi ngày trên ô CLEAN, tách mưa/khô. **Chỉ số chính của luận điểm "xét mưa":** số báo sai/ngày lúc mưa của RACD so với B2 và RACD-noRain.
- Tỷ lệ ô AMBIGUOUS_100 bị gắn cờ (mô tả).
- Chất lượng cảm biến ảo: MAE và R² của x̂_d trên ô CLEAN của TEST.
- Báo trung bình ± độ lệch chuẩn qua 5 seed, cho từng node. Không kiểm định thống kê.

## 6. Quy tắc diễn giải (chốt trước)

- RACD được gọi là "tốt hơn" một baseline chỉ khi macro-F1 (trung bình F1 của 5 loại gây lỗi và 2 thành phần lỗi thật) cao hơn ở **cả hai** node. Nếu chỉ ở một node thì ghi là kết quả không nhất quán.
- Không tuyên bố ý tưởng phần dư cảm biến ảo là mới; trích de Bruijn 2016, Noshad 2019, Darvishi 2023. Cái mới được phép nói: dùng quan hệ thấm giữa các độ sâu và ngưỡng theo điều kiện mưa cho dữ liệu LEWS.
- Lỗi gây nhân tạo không đại diện hết cho lỗi thật; 2 node, khoảng 12–16 ngày TEST mỗi node; không đánh giá cảnh báo sạt lở.
- Báo đúng kết quả như ra, kể cả khi RACD không thắng.

## 7. Gate

- G1 SHA256 đầu vào khớp plan m12_2 mục 1.
- G2 Gây lỗi tái lập (chạy hai lần, NaN-aware).
- G3 `pytest tests/` và `scratch/test_src_imports.py` pass.
- G4 Không fit gì trên TEST: kiểm bằng assert chỉ số ô dùng để fit ⊂ TRAIN; ngưỡng τ được ghi ra file trước khi chấm TEST.
- G5 `src/iot/quality/thresholds.py` không đổi; chỉ có file m12_3 mới.

## 8. Đầu ra

- Code: `experiments/iot/m12/run_m12_3_racd.py`.
- `results/m12_3/`: `m12_3_split.csv`, `m12_3_thresholds.json`, `m12_3_virtual_sensor_fit.csv`, `m12_3_metrics_cell.csv`, `m12_3_metrics_event.csv`, `m12_3_false_alarms.csv`, `m12_3_ambiguous100.csv`, `m12_3_summary.csv`, `m12_3_gate_result.json`, `m12_3_environment.json`, `m12_3_experiment_config.json`, `m12_3_report.md` (tối đa 2 trang), hình cho bài báo.
- Bản sao: `artifacts/gates/`, `artifacts/results/m12_3/`, `reports/m12_3_report.md`.
