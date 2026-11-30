# m13_4: kiểm thử QC và health bằng lỗi cảm biến cài sẵn trên mô phỏng hộp đất

Ngày 30/11/2026. Kế hoạch đăng ký trước, viết trước khi chạy. Sau khi commit thì không sửa. Mọi khác biệt ghi vào `artifacts/decisions/m13_4_deviations.md`.

Đây là **kiểm thử phần mềm**, không phải kiểm chứng khoa học.
- Mọi bản ghi là `SIMULATED_SENSOR`, truyền theo kiểu `SIMULATED_REPLAY`.
- Đáp án đúng có sẵn vì lỗi do chính ta cài vào.
- Không có tuyên bố về ngưỡng cảnh báo, dự báo hay triển khai.
- Phương trình, hằng số và kịch bản gốc của hộp đất là của Hoàng Khắc Anh Nhật (bản cài đặt lại m13_3, trùng code gốc ≤ 1e-9).

## 1. Câu hỏi

Chuỗi xử lý `run_pipeline` gồm nhận gói, lưới thời gian, QC và health, với ngưỡng `PLACEHOLDER_UNCALIBRATED` giữ nguyên. Khi cài một lỗi cảm biến đã biết loại, thời điểm và độ dài, chuỗi đó có gắn cờ đúng như luật trong code mô tả không? Loại lỗi nào nó không thấy?

Bước này không sửa `src/`, `config/` hay ngưỡng nào (bất biến 6). Chỗ lệch giữa kết quả và luật được ghi lại như một phát hiện. Muốn sửa thì làm ở một bước riêng.

## 2. Tín hiệu sạch

- **Nguồn:** `experiments/iot/m13/m13_3_box_reimpl.py`, `run_all(seed=42)`, cả 6 kịch bản. Không sửa hằng số.
- **Kênh đưa vào gói payload v2** (`src/iot/ingestion/payload_v2.py`):
  - `soil_moisture_20cm` = θ × 100 (%);
  - `rotation_x` = `m4_tilt_mean_deg`;
  - `acceleration_z` = `m4_acc_mean_g`;
  - các trường còn lại là NaN, mã hóa bằng sentinel.
- **Một gói mỗi phút.** `received_at` = 2026-01-01T00:00Z cộng t phút, `obs_age_s` = 0. Ngày gốc chỉ để có mốc UTC.
- **Registry trong bộ nhớ:** `node_code` 200 + chỉ số kịch bản, `node_id` `BOX_<kịch bản>`, provenance `SIMULATED_SENSOR`. Thêm `node_code` 1 với provenance `THIRD_PARTY_SENSOR`, chỉ để thử ca E7 khi provenance lệch. Không sửa `config/iot_node_registry.yaml`.
- **Chạy chính:** `run_pipeline(..., provenance="SIMULATED_SENSOR", transmission="SIMULATED_REPLAY", sampling_period="1min")`. Hợp đồng v2 cho phép đặt chu kỳ lấy mẫu bằng tham số.

## 3. Lỗi cài vào

Mỗi lần chạy chỉ cài **một** lỗi, trên một kịch bản, để quy được kết quả về đúng lỗi đó. Lỗi bắt đầu ở hai thời điểm cố định: phút 40 (đang hoặc ngay sau mưa) và phút 150 (pha khô dần). Ma trận: 6 kịch bản × 2 thời điểm × các ca dưới đây.

| mã | kênh | lỗi | tham số |
|---|---|---|---|
| E1 | soil | mất gói | D ∈ {5, 20, 60} phút (bỏ envelope) |
| E2 | soil | gai ngoài dải | một mẫu đặt bằng 120 % |
| E3 | soil | gai trong dải | một mẫu cộng thêm 20 điểm; và một mẫu cộng thêm 3 điểm |
| E4 | soil | kẹt | giữ nguyên giá trị trong H ∈ {30, 90} phút |
| E5 | soil | trôi | cộng dồn tuyến tính tới +5 điểm sau 120 phút |
| E6 | rotation_x | kẹt và gai | kẹt 90 phút; một gai +30° |
| E7 | gói | hỏng gói | thay một envelope bằng: hex sai; payload 31 byte; byte phiên bản là 3; `node_code` không có trong registry; `node_code` có trong registry nhưng provenance khác |
| E8 | gói | trùng gói | gửi lại một gói trong cùng phút, giá trị khác |

## 4. Đáp án theo luật (viết trước, từ code hiện tại)

Oracle được viết trong script **từ bảng này**, độc lập với `src/`. Với chu kỳ 1 phút, giới hạn ROC của soil là 0,5 × (1/10) = 0,05 phân số, tức 5 điểm mỗi phút. Cửa sổ STUCK là 60 phút. Health FAILED khi chuỗi lỗi MISSING/OUTLIER phủ đủ 30 phút, hoặc ngay khi có STUCK.

| mã | QC kỳ vọng | health kỳ vọng |
|---|---|---|
| E1, D = 5 / 20 | MISSING đúng D dòng | DEGRADED cho cả D dòng |
| E1, D = 60 | MISSING 60 dòng | DEGRADED 29 dòng đầu, FAILED từ dòng thứ 30 |
| E2 | OUTLIER ở mẫu gai và ở mẫu ngay sau (bước quay về vượt ROC) | DEGRADED 2 dòng |
| E3, +20 điểm | OUTLIER (ROC) ở mẫu gai và mẫu ngay sau | DEGRADED 2 dòng |
| E3, +3 điểm | không gắn cờ | VALID |
| E4, H = 30 | không STUCK (ngắn hơn cửa sổ 60 phút) | VALID |
| E4, H = 90 | STUCK từ mẫu kẹt thứ 60 tới hết đoạn kẹt; với phương pháp `variance` có thể sót một phần (m12_28 D2) | FAILED trên các dòng STUCK |
| E5 | không gắn cờ (không có luật cho trôi) | VALID |
| E6 | `rotation_x` có `qc_profile` null, nên chỉ có QC MISSING_ONLY: không gắn cờ kẹt hay gai | VALID |
| E7 | envelope vào quarantine với lý do lần lượt `BAD_HEX`, `BAD_LENGTH`, `BAD_VERSION`, `UNREGISTERED_NODE`, `UNREGISTERED_NODE`; phút đó thành MISSING | DEGRADED 1 dòng |
| E8 | lưới giữ gói đến sau; `n_packets_in_bin` = 2 | như giá trị của gói giữ lại |

## 5. Đo và gate

**Với mỗi lần chạy:**
- so dãy `quality_flag`, `quality_reason` và `health_state` của kênh bị cài lỗi với oracle, dòng theo dòng, trong cửa sổ từ phút bắt đầu lỗi trừ 5 tới phút kết thúc lỗi cộng 5;
- độ trễ phát hiện, tính bằng phút từ lúc bắt đầu lỗi tới cờ đầu tiên;
- số cờ ngoài cửa sổ lỗi.

**Lần chạy sạch** (6 kịch bản, không cài lỗi): đếm mọi cờ khác VALID. Mình dự đoán trước một nguồn báo nhầm: θ được mã hóa với độ phân giải 0,1 điểm, nên khi θ gần trần 45 % hoặc giảm rất chậm, giá trị mã hóa có thể đứng yên ≥ 60 phút và bị gắn STUCK. Kết quả có ra hay không cũng báo đúng như vậy.

**Gate:**
- **G1:** 6 lần chạy sạch đi qua cả chuỗi mà không có ngoại lệ, mọi dòng giữ `SIMULATED_SENSOR` và `SIMULATED_REPLAY`, và số dòng ở mỗi bước khớp số gói.
- **G2:** mọi ca E1–E8 khớp oracle dòng theo dòng. E4 với H = 90 được tính là khớp nếu STUCK đúng như bảng khi chạy với `stuck_method="exact"`. Phương pháp `variance`, tức mặc định, chỉ báo số dòng bị sót.
- **G3:** chạy lại với cùng seed cho kết quả trùng từng ô.

**Kết luận:**
- `M13_4_PASS` nếu G1–G3 đều đạt;
- nếu không: `M13_4_FINDINGS`, liệt kê từng ca lệch, phân loại "lỗi code" hay "luật không bao phủ", và **không sửa code trong bước này**.

## 6. Chỉ báo cáo

- Cùng các envelope nhưng `sampling_period="10min"`: những lỗi nào ngắn hơn một ô 10 phút thì biến mất.
- E6 chạy lại với `apply_qc` trực tiếp, sensor `tilt` (profile ±90°, ROC 10° mỗi 10 phút), để thấy QC sẽ bắt gì nếu `rotation_x` được ánh xạ vào profile `tilt`. Hợp đồng v2 không đổi.
- **Ma trận bao phủ:** loại lỗi × kênh × "bắt được / không bắt được". Đây là bảng dùng cho chương 4 của ĐATN.

## 7. Đầu ra

- **Code:** `experiments/iot/m13/run_m13_4_fault_injection.py`, và test `tests/iot/test_m13_4_fault_injection.py` cho oracle và bộ cài lỗi.
- **Kết quả:** `artifacts/results/m13_4/`:
  - `m13_4_cases.csv`: mỗi dòng một lần chạy, ghi khớp hay không, độ trễ và số cờ ngoài cửa sổ;
  - `m13_4_coverage.csv`;
  - `m13_4_clean_flags.csv`;
  - `m13_4_gate_result.json`;
  - `m13_4_report.md`;
  - `m13_4_environment.json`.
- Text dùng LF. Không commit `results/`.

## 8. Giới hạn (chép nguyên vào báo cáo)

- Tín hiệu sạch là mô phỏng tất định; lỗi thật của cảm biến có hình dạng phức tạp hơn lỗi cài vào.
- Ngưỡng là `PLACEHOLDER_UNCALIBRATED`; kết quả cho biết code làm đúng luật, không cho biết luật đúng với cảm biến thật.
- IMU của hộp đất chạy theo lịch thời gian, không theo vật lý.
- Bước 1 phút khác mặc định 10 phút của hợp đồng v2.
