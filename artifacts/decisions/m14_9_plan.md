# m14_9 plan: thử khả thi giải thích mô hình (SHAP) cho cảnh báo AI chạy song song

Ngày 2026-12-02. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_9_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `baec558`. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA. Sự thật là FS < 1 của mô hình HYDRUS, không phải sạt lở thật.

Không sửa: `src/`; `config/`; plan, script, kết quả và mô hình của m14_1–m14_8; gói m16_1, m16_5. **Không huấn luyện, không thêm đặc trưng, không đổi τ, không đổi WSR (κ = 1, r = 80).** Mọi verdict cũ giữ nguyên. m14_9 chỉ đọc mô hình đã lưu và dựng lại hàng đặc trưng tại các thời điểm cần giải thích.

Provenance: như m14_6/m14_7 (HYDRUS `SIMULATED`, nút ảo `SIMULATED_SENSOR`, mưa GPM/IMERG `HISTORICAL_REMOTE_SENSING`, dải nhiễu `THIRD_PARTY_SENSOR`). SHAP là đầu ra phân tích của mô hình, không phải nguyên nhân vật lý.

## 0. Vì sao có m14_9, và đã thấy gì

GVHD muốn phần AI nặng hơn. Hướng đề xuất: dùng giải thích mô hình (XAI) làm khung cho phần AI, không đổi bài toán. m14_9 kiểm tra hai việc: (1) SHAP có làm lộ lối tắt mưa 0h UTC của m14_6 không; (2) có sinh được lời giải thích theo mẫu cho từng lần bật cảnh báo của R7 không.

**Đã thấy trước khi viết plan:** mọi report, CSV, verdict của m14_5–m14_8, gồm `m14_6_posthoc_start_hour.csv` (chuỗi đo: 67,5 % lần phát hiện của A1 = HGB m14_5 và 74,9 % của RF m14_6 bắt đầu trong giờ UTC đầu tiên) và `m14_7_start_hour.csv` (R7 7,4 %, H7 8,3 %). Cơ chế đã biết: m14_6 chia mưa ngày GPM đều cho 24 giờ, nên `rain_1h` từ 00:00 UTC đã chứa tổng mưa của cả ngày sắp tới. Như vậy lối tắt **đã được phát hiện trước bằng phân tích giờ bắt đầu**; m14_9 là kiểm tra hồi cứu xem XAI có thấy lại nó không, không phải phát hiện mù.
**Thử kỹ thuật trên dữ liệu đồ chơi (cloud, 2/12):** `shap` 0.54.1 + scikit-learn 1.8.0: `TreeExplainer` chạy với `HistGradientBoostingClassifier` (tham số `M5.HGB_PARAMS`, có NaN, đầu ra log-odds) và `RandomForestClassifier` (tham số `M6.NEW_PARAMS["RF"]`, đầu ra xác suất); sai số cộng tối đa 3e−14; 2000 hàng: HGB 1,8 s, RF 26 s.
**Chưa xem:** bất kỳ giá trị SHAP nào của mô hình thật.

Câu hỏi:
- **Q14_9a (verdict):** ở các lần bật cảnh báo bắt đầu trong giờ UTC đầu tiên của A1 và RF (m14_6), phần tăng điểm có chủ yếu đến từ `rain_1h` không?
- **Q14_9b (verdict):** R7 và H7 (m14_7, mưa IMERG theo giờ) có khác rõ không?
- **Q14_9c (mô tả):** độ quan trọng toàn cục theo nhóm đặc trưng; top-3 yếu tố ở các lần bật của R7; câu giải thích theo mẫu.

## 1. Mô hình và thời điểm giải thích

| Mã | Mô hình | Đầu vào chấm | τ | Không gian SHAP |
| --- | --- | --- | --- | --- |
| A1 | HGB m14_5, 5 seed | m14_6 CONFIRM (mưa ngày chia đều) | `TAU_A1` = 0,006769 | log-odds từng seed, lấy trung bình 5 seed |
| RF6 | RF m14_6, seed 17 | như trên | τ RF trong `m14_6_model_manifest.json` | xác suất |
| R7 | RF m14_7, seed 17 | m14_7 CONFIRM (IMERG theo giờ) | τ Q14_7a | xác suất |
| H7 | HGB m14_7, 5 seed | như trên | τ Q14_7a | log-odds, trung bình 5 seed |

- Mô hình đọc từ `results/m14_5|m14_6|m14_7/models/`, SHA256 so manifest, `feature_names_in_` so 21 tên (invariant 7).
- **Thời điểm bật (onset):** từ `episodes.csv` của m14_6/m14_7, chuỗi đo, `detected = True`: t_on = t_fs − lead_h, làm tròn 10 phút; giờ bắt đầu theo đúng `start_hours()` của m14_7. b = điểm quyết định tại onset; b⁻ = điểm quyết định ngay trước (1 h trước, theo lưới quyết định của `Scorer6`).
- Tập giải thích: O_M,0 = onset giờ UTC 0 của A1 và RF6; O_M,all = mọi onset của R7 và H7; O_M,khác = onset giờ 1–23 của A1, RF6. Mỗi tập lấy ngẫu nhiên tối đa 1000 onset, `rng = default_rng(17)`.
- Hàng đặc trưng dựng lại bằng code m14_5/m14_6/m14_7 qua import (`run_rows`, `node_series`, `context6`, `context7`, `obs_of`), không chép.
- `TreeExplainer(model)` mặc định (tree path dependent), `check_additivity=True`.

## 2. Chỉ số (chốt trước)

Với mỗi onset: Δ = f(b) − f(b⁻) trong không gian SHAP của mô hình; s_j = (φ_j(b) − φ_j(b⁻)) / Δ. Onset có Δ ≤ 0 bị bỏ và đếm riêng (có thể xảy ra với A1/H7 vì τ đặt trên xác suất trung bình còn SHAP trên log-odds trung bình).
- **s_rain1h:** trung vị của s_`rain_1h` trên tập.
- **flip_rain1h (không phụ thuộc SHAP):** thay `rain_1h`(b) bằng `rain_1h`(b⁻), chấm lại bằng đúng điểm của mô hình (xác suất trung bình các seed); tỷ lệ onset có điểm < τ (cảnh báo tắt).
- Mô tả: trung bình |φ| toàn cục trên 5000 ô quyết định chuỗi đo lấy ngẫu nhiên của CONFIRM (seed 17) và tại onset, theo 21 đặc trưng và 4 nhóm: độ ẩm mức (`x_`), độ ẩm thay đổi (`d7_`, `d30_`, `r3_`, `r24_`), độ hợp lệ (`valid24_`), mưa (`rain_`). Không có đặc trưng nghiêng trong 21 đặc trưng nên m14_9 không nói gì về nghiêng.

## 3. Verdict (chốt trước)

**Q14_9a** trên O_A1,0 và O_RF6,0:
- `SHORTCUT_VISIBLE` nếu cả hai mô hình có s_rain1h ≥ 0,5 **và** flip_rain1h ≥ 0,5.
- `NOT_VISIBLE` nếu cả hai mô hình trượt cả hai điều kiện.
- `PARTIAL` các trường hợp còn lại.

**Q14_9b**: m = min(s_rain1h của O_A1,0, O_RF6,0).
- `CONTRAST_CONFIRMED` nếu s_rain1h của O_R7,all và O_H7,all đều ≤ m / 2.
- `NO_CONTRAST` nếu không.

Dự đoán ghi trước: Q14_9a `SHORTCUT_VISIBLE` (khoảng 70 %). Q14_9b `CONTRAST_CONFIRMED`, nhưng R7/H7 dự đoán vẫn dựa chủ yếu vào mưa (`rain_24h`, `rain_72h`) hơn là độ ẩm, vì luật RAIN24 ở m14_8 cho D, E_12 gần bằng R7. Kết quả nào cũng báo cáo.

Câu được phép viết (tùy nhãn): "Giải thích SHAP thấy lại lối tắt mưa 0h UTC đã phát hiện bằng phân tích giờ bắt đầu (m14_6)". **Không** được viết: XAI phát hiện ra lối tắt (đã biết trước); giải thích làm AI đáng tin hơn; AI tốt hơn WSR hoặc báo sớm hơn WSR; SHAP là nguyên nhân vật lý.

## 4. Câu giải thích theo mẫu (Q14_9c, phác thảo cho dashboard)

Cho mỗi onset của R7: 3 đặc trưng có φ_j(b) dương lớn nhất, ghép theo mẫu cố định (không dùng LLM):

> "R7 (chạy song song) bật lúc {HH:MM} {dd/mm} tại nút {k}. Ba yếu tố đẩy điểm lên nhiều nhất: {nhãn₁} = {giá trị₁} (+{φ₁} điểm %), {nhãn₂} …, {nhãn₃} …. WSR lúc này: {BẬT/TẮT}. Đây là giải thích của mô hình, không phải nguyên nhân vật lý."

Nhãn tiếng Việt cố định: `x_d` "độ ẩm {d} cm (%)", `d7_d` "điểm W1 ở {d} cm", `d30_d` "điểm WS ở {d} cm", `r3_d` "độ ẩm tăng 3 h ở {d} cm", `r24_d` "độ ẩm tăng 24 h ở {d} cm", `valid24_d` "tỷ lệ dữ liệu hợp lệ 24 h ở {d} cm", `rain_1h|24h|72h` "mưa 1|24|72 h (mm)". Đầu ra: bảng mô tả tần suất top-3, 20 câu ví dụ (seed 17), thời gian sinh một câu. **Không** nối vào dashboard trong m14_9; việc nối (ghi bảng giải thích vào gói, dashboard chỉ đọc) để cho m16_6 phần B hoặc một bước m16 sau, tùy kết quả.

## 5. Gate

- **G1 mô hình:** SHA256 và 21 tên đặc trưng khớp manifest m14_5, m14_6, m14_7 (invariant 7).
- **G2 tái lập onset:** với mọi onset được chọn, điểm dựng lại ở b ≥ τ và ở b⁻ < τ. Dưới 99 % thì dừng, ghi deviation.
- **G3 cộng tính:** |Σφ + E − f| ≤ 1e−6 trên mọi hàng đã giải thích.
- **G4 kiểm thử:** `tests/temporal/test_m14_9_shap.py`: s_j và flip trên mô hình đồ chơi (một đặc trưng quyết định thì s ≈ 1, flip = 1); nhãn và mẫu câu đủ 21 đặc trưng.

## 6. Đầu ra

`results/m14_9/` tiền tố `m14_9_`: `onset_shap.parquet` (onset × 21 φ ở b và b⁻), `onset_summary.csv` (s_rain1h, flip, số onset bị bỏ, theo tập), `global_importance.csv`, `r7_top3.csv`, `r7_sentences.md`, `verdict.json`, `gate_result.json`, `environment.json` (ghi phiên bản `shap`), `experiment_config.json`, `run_log.txt`, `report.md` (≤ 2 trang, tiếng Việt, có hình beeswarm hoặc cột cho A1 giờ 0 và R7). Report chép vào `reports/`, mirror vào `artifacts/results/m14_9/` (parquet chỉ ghi hash), gate vào `artifacts/gates/`.

## 7. Giới hạn ghi trong report

In-silico, sự thật là FS < 1 của HYDRUS. Lối tắt đã biết trước nên Q14_9a là kiểm tra hồi cứu. SHAP path-dependent phụ thuộc đặc trưng tương quan (độ ẩm các độ sâu, mưa 1/24/72 h) nên phân chia giữa các đặc trưng tương quan không duy nhất; vì vậy có thêm flip_rain1h. Với A1, H7 SHAP giải thích log-odds trung bình, còn cảnh báo dùng xác suất trung bình. CONFIRM là các mùa đã dùng ở m14_6/m14_7.
