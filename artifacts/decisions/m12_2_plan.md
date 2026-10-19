# m12_2 plan: đánh giá QC/health có nhãn trên dữ liệu LoRaWAN Pukrongta (Node1, Node2)

Ngày: 2026-10-19. Plan này được commit và push trước khi viết code m12_2 và không sửa sau khi commit. Mọi deviation ghi vào `artifacts/decisions/m12_2_deviations.md` (D1, D2, ...), commit trước khi chạy tiếp; nếu sửa script sau một lần chạy thì chạy lại phần bị ảnh hưởng. Base: `8e1eb66`. Không sửa `src/iot/quality/thresholds.py`, không sửa M11/m12_1 và kết quả của chúng. Prototype thử nghiệm; không tuyên bố vận hành. Dữ liệu: `THIRD_PARTY_SENSOR` (gốc) và `SIMULATED_SENSOR` chỉ ở dạng lỗi gây nhân tạo, luôn có cột đánh dấu bản ghi bị gây lỗi.

Mục đích: số liệu cho bài báo hội thảo về QC/health (khung bài: `/mnt/project-files/papers/iot_conference_paper_outline.md`). Câu hỏi: trên dữ liệu thực địa của cảm biến giá rẻ, bộ QC quy tắc của repo phát hiện được bao nhiêu lỗi, sau bao lâu, báo sai bao nhiêu, so với Isolation Forest của bài gốc, và ngưỡng chọn trên một node có giữ được trên node kia không.

## 0. Những gì đã xem trước khi viết plan (minh bạch)

Ngày 2026-10-19 đã xem thống kê mô tả của hai file (số dòng, khoảng thời gian, chu kỳ lấy mẫu, khoảng trống >1 h, tỷ lệ giá trị 0 và 100, các đoạn hằng số dài, số dòng Raindrop > 0) và đọc file `Node1_Detected_Anomalies.csv`. Chưa chạy QC, Isolation Forest hay bất kỳ phương pháp phát hiện nào lên dữ liệu. Các quy tắc nhãn L1–L4 dưới đây dựa trên những quan sát mô tả đó; bài báo phải ghi điều này.

## 1. Dữ liệu

| File (trong `data/raw/iot_physical/`) | Dòng | SHA256 |
|---|---|---|
| `Processed_Node1.csv` | 17.410 | `3745f1001e43964e5c647a549e5ad88600800c19d38734bc3829c07901a0091c` |
| `Processed_Node2.csv` | 23.227 | `db04ec1d0055d5898624c54d921b5f0fe6f518e546844fc7919f1b72d6ec4b43` |
| `Node1_Detected_Anomalies.csv` (kết quả Isolation Forest của bài gốc) | 175 | `e03f69517baa7fc715fe095f7e04be5b4f9e731386e8f87f286524ab226ae855` |

Script kiểm SHA256 trước khi đọc; lệch thì dừng. Nguồn: Pukrongta et al., CC BY 4.0, phải trích trong bài. Không dùng `wsn_landslide_data*.csv` (bảng tĩnh, không phải chuỗi thời gian).

D-1. `Date` không có múi giờ. Giả định giờ địa phương Thái Lan (`Asia/Bangkok`, UTC+7), đổi sang UTC theo hợp đồng M11.6. Ghi giả định này trong báo cáo.

D-2. Cảm biến đánh giá (theo từng sensor): `Soil20cm`, `Soil40cm`, `Soil60cm`, `Temperature`, `Humidity`. Không đánh giá `Rotation X/Y/Z`, `Acceleration X/Y/Z`, `Vibration`, `Raindrop` theo từng sensor (không có ngưỡng có cơ sở; Vibration gần như toàn 0). `Raindrop` chỉ dùng để chia thời đoạn "đang mưa" (R7). Isolation Forest vẫn dùng đủ 13 cột số như bài gốc (R5).

## 2. Nhãn lỗi thật (áp trên dòng gốc, trước khi đưa về lưới)

Áp theo từng node, từng sensor; một giá trị có thể nhận một nhãn, theo thứ tự ưu tiên L1 > L2 > L3.

- **L1 STARTUP.** "Phiên khởi động" = 60 phút đầu kể từ dòng đầu tiên của file và kể từ dòng đầu tiên sau mỗi khoảng trống > 1 h. Trong phiên khởi động, giá trị độ ẩm đất bằng 0 → nhãn `FAULT_STARTUP`. Ngoài ra, trong phiên khởi động, nếu `Rotation X`, `Y` hoặc `Z` đổi > 10° so với dòng trước, cả dòng được gắn cờ `ROW_STARTUP_TRANSIENT` (chỉ dùng cho đánh giá theo dòng, R6).
- **L2 ZERO_DROPOUT.** Ngoài phiên khởi động: độ ẩm đất = 0, `Temperature` = 0 hoặc `Humidity` = 0 → `FAULT_ZERO`. Lý do: 0 tuyệt đối là giá trị trả về khi đọc hỏng của DHT22 và cảm biến điện dung; nhiệt độ 0 °C và độ ẩm không khí 0% không có thật ở khu vực này.
- **L3 SATURATED_OR_CLIPPED.** Độ ẩm đất = 100 → `AMBIGUOUS_100`. Không xác định được là đất bão hòa thật hay cảm biến kẹt trần. Nhãn này không tính là lỗi cũng không tính là sạch: bị loại khỏi precision/recall, khỏi vùng sạch để gây lỗi, và được báo riêng (tỷ lệ bị mỗi phương pháp gắn cờ).
- **L4 GAP.** Trên lưới 10 phút (R1), ô không có dòng nào → mọi sensor của ô là NaN và nhận nhãn `FAULT_GAP`.
- Còn lại: `CLEAN`.

Nhãn được sinh bằng code (không gắn tay từng dòng). Báo số giá trị theo nhãn × sensor × node.

## 3. Quy tắc

R1. **Lưới 10 phút.** Đưa mỗi node về lưới đều 10 phút UTC (ô `[t, t+10 phút)`), lấy dòng cuối cùng trong ô, cho mọi cột cùng lúc (giống một node gửi một gói mỗi 10 phút). Ô rỗng → NaN. Nhãn của ô = nhãn của giá trị được chọn; ô rỗng = `FAULT_GAP`. Chỉ lấy ô từ dòng đầu đến dòng cuối của node. Lý do chọn 10 phút: hợp đồng M11.6 và chu kỳ gửi LoRaWAN thông thường. Không phân tích ở tần số gốc trong m12_2.

R2. **Đổi đơn vị cho QC.** QC repo dùng độ ẩm dạng tỷ lệ 0–1, nên độ ẩm đất ÷ 100 trước khi vào `apply_qc` (mỗi độ sâu là một sensor `soil_moisture` riêng, khóa luồng `(node_id, sensor)`). Nhiệt độ giữ °C. `Humidity` không có ngưỡng placeholder.

R3. **Lỗi gây nhân tạo.** Chỉ gây lên các đoạn `CLEAN` liên tục trên lưới, cho 5 sensor ở D-2. Mỗi node × seed × loại × mức: 20 sự kiện, chọn ngẫu nhiên, sự kiện không chồng nhau và cách nhau ≥ 6 h; nếu không đủ chỗ thì gây số tối đa đặt được và báo số đó. Seeds `[17, 29, 41, 53, 67]`, `numpy.random.default_rng(seed)`. Gây lỗi theo từng (node, seed) trên một bản sao riêng. Thang đo `s` của mỗi sensor = 1,4826 × MAD của hiệu một bước trên đoạn CLEAN của chính node đó (nếu `s` = 0 thì dùng bước lượng tử 1 đơn vị).

| Loại | Thao tác | Mức |
|---|---|---|
| SPIKE | cộng ±k·s vào 1 ô (dấu ngẫu nhiên), cắt về thang hợp lệ của sensor | k ∈ {5, 10, 20} |
| STUCK | giữ nguyên giá trị ô đầu trong d | d ∈ {1 h, 3 h, 12 h} |
| DRIFT | cộng dốc tuyến tính đạt Δ ở cuối 24 h | Δ ∈ {5, 10, 20} đơn vị (độ ẩm %: điểm %, nhiệt độ: °C, độ ẩm KK: điểm %) |
| MISSING | đặt NaN trong d | d ∈ {30 phút, 2 h, 12 h} |
| ZERO | đặt 0 trong d | d ∈ {10 phút, 1 h} |

Mọi ô bị gây lỗi là lỗi theo nhãn đúng; DRIFT chỉ tính các ô có độ lệch đã cộng ≥ 1 đơn vị.

R4. **Chia dữ liệu.** Hai chiều: (A) chọn ngưỡng trên Node1, đánh giá trên Node2; (B) ngược lại. Chọn ngưỡng dùng seeds 17 và 29 của node chọn; đánh giá dùng seeds 41, 53, 67 của node kia và nhãn thật (L1–L4) của node kia. Không xem kết quả của node đánh giá trước khi chốt ngưỡng (script chọn rồi ghi ngưỡng ra file trước khi chạy phần đánh giá).

R5. **Phương pháp.**
- **M0 QC placeholder:** `apply_qc` với `PLACEHOLDER_UNCALIBRATED` nguyên văn, cho soil (3 độ sâu) và temperature. Humidity không có trong M0.
- **M1 QC chọn ngưỡng:** `apply_qc` với dict ngưỡng mới (truyền vào, không sửa `thresholds.py`), lưới chọn: `max_roc` ∈ quantile {0,99; 0,995; 0,999; 1,0}×1,1 của |hiệu một bước| trên CLEAN của node chọn; `stuck_window` ∈ {30, 60, 120, 180 phút}; cận dưới của range ∈ {giới hạn vật lý, giới hạn vật lý + 1 đơn vị} (soil 0/0,01, temperature −10/−9, humidity 0/1); cận trên giữ giới hạn vật lý (soil 1,0, temperature 60, humidity 100). Chọn theo từng sensor, tiêu chí: macro-F1 theo loại lỗi (R6) trên seeds chọn; hòa thì chọn bộ có số báo sai/ngày thấp hơn, rồi `stuck_window` dài hơn. Nhãn ngưỡng: `TUNED_THIRD_PARTY_m12_2`, không dùng làm ngưỡng lab.
- **M2 Isolation Forest (theo bài gốc):** `sklearn.ensemble.IsolationForest(n_estimators=100, contamination=175/17410, random_state=seed)`, 13 cột số trên lưới, fit trên node chọn (seed chọn) và chấm node đánh giá. Ô có NaN được tính là bị gắn cờ. Theo dòng (không theo sensor). Kiểm tra tái lập: fit trên dòng gốc của Node1 với `random_state=17` rồi báo độ trùng (Jaccard) với 175 dòng của bài gốc; chỉ mô tả, không gate.
- **M3 z-score trượt bền:** theo sensor, |x − median(6 h trước, không gồm t)| / (1,4826·MAD cùng cửa sổ) > z, z ∈ {3, 4, 5, 6} chọn như M1; NaN → gắn cờ.
- **Kết quả bài gốc (P0):** 175 dòng của `Node1_Detected_Anomalies.csv`, chỉ đánh giá theo dòng trên Node1 tần số gốc, đối chiếu với nhãn thật và Raindrop > 0. Chỉ mô tả.

R6. **Chỉ số.**
- Theo ô × sensor (M0, M1, M3): precision, recall, F1 tổng; recall theo từng loại lỗi × mức; macro-F1 theo loại = trung bình F1 của 5 loại gây nhân tạo cộng nhãn thật (L1+L2 gộp, L4 riêng). Cờ "lỗi" = `quality_flag` ≠ VALID (M0, M1).
- Theo dòng (mọi phương pháp, để so với M2): một ô lỗi nếu có ít nhất một sensor lỗi; ô của M0/M1/M3 bị gắn cờ nếu ít nhất một sensor bị gắn cờ.
- Theo sự kiện (gây nhân tạo): phát hiện nếu có ít nhất một ô trong sự kiện bị gắn cờ; độ trễ = thời điểm cờ đầu tiên − đầu sự kiện (trung vị, p90).
- Báo sai: số ô CLEAN bị gắn cờ / số ngày, tách "đang mưa" (Raindrop > 0 trong ô hoặc 1 h trước) và "không mưa".
- Health (M0, M1): thời gian tới FAILED cho sự kiện STUCK và MISSING; số chuyển sang FAILED trên đoạn CLEAN / ngày.
- `AMBIGUOUS_100`: tỷ lệ bị gắn cờ theo phương pháp, báo riêng.
- Báo trung bình ± độ lệch chuẩn qua 3 seed đánh giá, cho mỗi chiều A và B. Không kiểm định thống kê.

R7. **Dự kiến trước (ghi để đối chiếu, không phải gate):** QC M0/M1 không có quy tắc trôi số, nên recall DRIFT sẽ thấp; STUCK có thể gắn cờ phần lớn ô `AMBIGUOUS_100` vì các đoạn 100 hằng số.

R8. **Diễn giải (chốt trước).** Lỗi gây nhân tạo không đại diện đầy đủ cho lỗi thật; nhãn thật L1–L2 là tập nhỏ; ngưỡng M1 chỉ hợp lệ cho hai node và cảm biến này. Không đánh giá cảnh báo sạt lở (không có nhãn sạt lở). Báo đúng kết quả, không thêm phân tích trong cùng bước.

R9. **Gate.**
- G1 SHA256 ba file đầu vào khớp mục 1.
- G2 Gây lỗi tái lập: chạy hai lần cùng seed cho ra bảng lỗi giống hệt (so sánh NaN-aware).
- G3 `pytest tests/` pass; `scratch/test_src_imports.py` pass.
- G4 `git diff --stat` chỉ có file m12_2 mới; `src/iot/quality/thresholds.py` không đổi.
- G5 Ngưỡng M1/M3 của mỗi chiều được ghi ra file trước khi chấm node đánh giá (kiểm bằng thứ tự ghi trong log).
PASS khi cả 5 PASS.

## 4. Đầu ra

- Code: `experiments/iot/m12/run_m12_2_pukrongta_qc_eval.py` (chạy từ gốc repo). Hàm dùng lại lấy từ `src/iot/quality`, `src/iot/health`; không thêm logic vào `src/`.
- `results/m12_2/`: `m12_2_label_counts.csv`, `m12_2_injected_faults.parquet`, `m12_2_selected_thresholds.json`, `m12_2_metrics_cell.csv`, `m12_2_metrics_row.csv`, `m12_2_metrics_event.csv`, `m12_2_false_alarms.csv`, `m12_2_health.csv`, `m12_2_ambiguous100.csv`, `m12_2_if_reproduction.csv`, `m12_2_p0_original_flags.csv`, `m12_2_gate_result.json`, `m12_2_environment.json`, `m12_2_experiment_config.json`, `m12_2_report.md` (tối đa 2 trang).
- Bản sao: gate vào `artifacts/gates/`, kết quả vào `artifacts/results/m12_2/`, báo cáo vào `reports/m12_2_report.md`.
- Mã LaTeX của bài báo nằm ở repo riêng (IEEEtran); repo này chỉ chứa code và số liệu.
