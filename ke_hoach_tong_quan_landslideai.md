# LandslideAI: Kế hoạch tổng quan

> Bản chuẩn nằm trong repo; mọi bản ngoài repo đã lỗi thời.

Phiên bản: 2026-09-28
Phạm vi: LSA v2 (3 tuần) → NCKH (khoảng 3 tháng) → Đồ án tốt nghiệp (khoảng 1 tháng sau NCKH)

---

## 1. Định hướng

Dự án chuyển từ "xây hệ thống cảnh báo sớm trượt lở IoT không gian–thời gian hoàn chỉnh" sang hai đóng góp có thể bảo vệ được:

1. **Khoa học (NCKH, chương chính của đồ án):** phân tích định lượng các cơ chế làm AUC của mô hình nhạy cảm trượt lở bị thổi phồng tới gần 1 dù đã dùng spatial CV. Sau đó xây LSA v2 theo thiết kế loại bỏ các cơ chế này.
2. **Kỹ thuật (chương IoT của đồ án):** pipeline thu nhận, QC và theo dõi sức khỏe cảm biến, kiểm chứng trên một node thật trong phòng thí nghiệm. Pipeline gồm hiệu chỉnh cảm biến, đo nhiễu, lỗi có kiểm soát, và bộ giả lập được hiệu chỉnh từ số đo thật.

### Ranh giới tuyên bố

Được phép tuyên bố:
- Các cơ chế thổi phồng AUC đã được định lượng trên dữ liệu Yên Bái.
- LSA v2 được đánh giá bằng spatial CV, kèm số cụm độc lập.
- Pipeline IoT hoạt động và phát hiện được lỗi thật trên node lab.

Không được tuyên bố:
- Hệ thống cảnh báo sớm có thể vận hành.
- Dự báo thời điểm trượt lở.
- Kiểm chứng thực địa.
- Tổng quát hóa ra nhiều sự kiện nếu chưa có dữ liệu.

---

## 2. Hiện trạng (sau lsa2_1, commit 3f2edc1)

### 2.1 Kết luận chính của lsa2_1

LSA v1.0 được đánh dấu **SUPERSEDED**. AUC 0,9998 của M6 phản ánh sự tách biệt địa lý giữa vùng có sự kiện và phần còn lại của tỉnh, không phản ánh độ nhạy cảm trượt lở.

| Thí nghiệm | ROC-AUC | Ý nghĩa |
|---|---|---|
| E5a (tái lập M6) | 0,9998 | Mốc; khớp M6 đến từng fold |
| E6 chỉ lon/lat | 0,9995 | Chỉ riêng vị trí đã đủ cho AUC bằng M6 |
| E1 chỉ cờ NaN | 0,741 | Shortcut NaN có thật nhưng là yếu tố phụ (trần lý thuyết khoảng 0,79) |
| E2 chỉ đặc trưng tĩnh | 0,909 | Bị thổi phồng do mẫu âm nằm thấp hơn nhiều (trung vị 433 m so với 1.636 m) |
| E10b tĩnh, dương 2017, âm tại chỗ | 0,815 ± 0,166 | Ước lượng sạch nhất hiện có (chỉ 5 cụm) |
| E10c_static (2023, âm tại chỗ) | 0,751 | Mốc để phân rã |
| E10e chỉ mã pixel ERA5 | 0,931 | Đặc trưng khí hậu đóng vai trò mã định danh pixel |
| E10d cửa sổ thời gian khớp | 0,965 | |
| E10c cửa sổ thời gian lệch | 0,998 | Rò rỉ do cửa sổ thêm khoảng 0,03 |

Ba cơ chế thổi phồng, xếp theo mức ảnh hưởng:
1. **Địa lý của mẫu âm:** mẫu âm lấy khắp tỉnh, trong khi mẫu dương dồn trong 15 khối 5 km ở phía tây.
2. **Dấu vân tay pixel khí hậu:** pixel ERA5/GPM khoảng 11 km, lớn hơn khối CV 5 km.
3. **Lệch cửa sổ thời gian:** mẫu âm có cutoff 2023-12-31, nên đặc trưng của chúng chứa cả trận mưa 8/2023.

### 2.2 Khiếm khuyết đã ghi nhận (artifacts/errata/lsa_v1_errata.md)

- `models/lsa/v1/` chứa 6 mô hình theo ngày tại một điểm (50 đặc trưng), được chép từ `trained_models/`. Đây không phải mô hình LSA. Không tồn tại mô hình LSA nào fit trên M5.
- Ngưỡng 0,0555 và các chỉ số test của v1 thuộc về mô hình theo ngày.
- Lỗi đơn vị `rainfall_mean_annual`: dư hệ số ×24. Giá trị đúng khoảng 1.900 mm/năm.
- Batch 2023 (534 điểm) đến từ một đợt tin tức duy nhất phủ 3 tỉnh, nên chất lượng nhãn thấp.
- COOLR chỉ chứa một phần kiểm kê Amatya: thiếu 6.148/10.873 điểm ở Việt Nam (D3, D4; `artifacts/decisions/lsa2_2_closure_addendum.md`).
- Dữ liệu IoT "vật lý" (Node1/Node2) là bộ dữ liệu công khai của Pukrongta và cộng sự. Chu kỳ lấy mẫu khoảng 73 giây, không có cảm biến áp suất hay đo chuyển vị thật.

### 2.3 Tài sản có thể dùng lại

- `src/lsa/evaluation/spatial_cv.py`: spatial CV dùng chung, có tham số kích thước khối.
- Logic QC và health của M11.6, bản đã qua audit nhiều vòng.
- Dữ liệu thô M3.6 cùng code tính lại đặc trưng đã kiểm chứng.
- 4.717 bản ghi Amatya/Planet trong file COOLR.

---

## 3. Câu hỏi nghiên cứu

| RQ | Câu hỏi | Nơi trả lời |
|---|---|---|
| RQ1 | Những cơ chế nào làm AUC của LSM bị thổi phồng dù đã dùng spatial CV, và mỗi cơ chế đóng góp bao nhiêu? (dữ liệu Yên Bái, LSA v1) | lsa2_1 (đã xong), NCKH |
| RQ2 | Khi thiết kế dữ liệu loại bỏ các cơ chế đó, mô hình LSA đạt hiệu năng thật là bao nhiêu? (sự kiện 23/6/2018, Sìn Hồ, Lai Châu) | lsa2_2 → lsa2_4 |
| RQ3 | Pipeline QC/health có phát hiện được lỗi thật trên node lab không, và cảm biến ẩm đất giá rẻ chính xác đến đâu sau hiệu chỉnh? | M12 (IoT lab) |

---

## 4. Quy ước và bất biến

- **Nhánh LSA v2:** `experiments/lsa/v2/`, `results/lsa2_N/`, tiền tố `lsa2_N_`.
- **Nhánh IoT:** giữ tên M12 theo `m11_6_m12_handoff_contract.md`, nhưng thực hiện dưới hợp đồng cảm biến v2 (mục 6.1). Việc thay hợp đồng được ghi trong decision record của M12.
- **Không sửa, đổi tên hay huấn luyện lại:** `models/lsa/v1/`, `trained_models/`, `results/m5/`, `results/m6/`, `results/m3_7/`, `data/processed/lsa/`.
- **Mọi artifact mô hình mới** phải kèm manifest ghi dataset, SHA256, danh sách đặc trưng và cách chọn ngưỡng. Phải có kiểm tra khớp số lượng và tên đặc trưng với dataset huấn luyện (CLAUDE.md, invariant 7).
- **Mỗi bước chỉ tối đa một vòng audit.** Gate chỉ kiểm tra những gì sẽ đưa vào NCKH hoặc đồ án.
- **Provenance:** `PHYSICAL_SENSOR_LAB` (node lab), `THIRD_PARTY_SENSOR` (Pukrongta), `SIMULATED_SENSOR` luôn tách riêng.

---

## 5. Lộ trình

### Giai đoạn A: LSA v2 (29/9 – 18/10/2026)

**Tuần 1 (29/9 – 4/10): lsa2_2, kiểm kê nhãn và vùng sự kiện** (đã đóng, `artifacts/decisions/lsa2_2_closure_record.md`)
- Lọc bản ghi Amatya/Planet theo ngày sự kiện trên toàn Tây Bắc, không giới hạn trong Yên Bái. Đếm số điểm theo sự kiện.
- **Kết quả:** sự kiện được chọn là **23/6/2018** (Sìn Hồ, Tam Đường, Than Uyên, Lai Châu). Trên COOLR: 583 điểm, N_eff 38,2; trên Amatya (D4): 1149 điểm, N_eff 35,9. G-label PASS trên cả hai.
- Vùng khảo sát: (convex hull điểm Amatya + 5 km) ∩ footprint của sự kiện ∩ vùng 6 tỉnh, 2794 km² (deviation D3).
- Ghi lại các sự kiện Planet khác ở Tây Bắc làm ứng viên cho tập kiểm định ngoài sự kiện. **Kết quả:** G-events FAIL trên COOLR (2 sự kiện), PASS trên Amatya (4 sự kiện, D4), nên kiểm định ngoài sự kiện được đưa vào lsa2_4.
- Kiểm tra nhanh tọa độ batch tin tức 2023 (trùng lặp, làm tròn, gán theo trọng tâm xã). Kết quả chỉ phục vụ phần thảo luận.
- Viết script lấy mẫu âm trên Earth Engine.
- **Đầu ra:** `lsa2_2_label_inventory.csv`, `lsa2_2_study_area.geojson`, script lấy mẫu đã chạy thử trên 20 điểm.

**Tuần 2 (5/10 – 11/10): lsa2_3, dựng dataset v2**
- **Mẫu dương:** 1149 điểm Amatya của sự kiện 23/6/2018 trong vùng khảo sát (D3). Chạy thêm cùng pipeline cho sự kiện 10/10/2017 (Amatya: 3456 điểm, N_eff 29,0) làm bản lặp lại trong sự kiện.
- **Mẫu âm:** lấy ngẫu nhiên trong vùng khảo sát, tỷ lệ 1:1 (thêm bộ 1:3 để kiểm tra độ nhạy). Loại trừ bán kính khoảng 250 m quanh mọi điểm trượt trong COOLR.
- **Đặc trưng:** 6 đặc trưng tĩnh cũ (elevation, slope, aspect, roughness, clay, gamma), trích bằng đúng nguồn và code gốc. Thêm lớp phủ trước cửa sổ ảnh (Copernicus 100 m năm 2015), khoảng cách tới sông/suối (HydroRIVERS) và khoảng cách tới đường (OSM lịch sử qua ohsome tại 1/1/2016). **Không dùng ESA WorldCover** (2020/2021 sau sự kiện, có thể chứa vết trượt, gây rò nhãn). Không dùng đặc trưng khí hậu hay Sentinel tổng hợp.
- **Đầu ra:** `lsa2_3_dataset.parquet` kèm SHA256, bảng mô tả đặc trưng, bảng kiểm tra NaN theo lớp.

**Tuần 3 (12/10 – 18/10): lsa2_4, mô hình, đánh giá, đóng gói** (đã đóng, `artifacts/decisions/lsa2_4_closure_record.md`, commit b58a3e5)
- Chạy spatial CV, 5 seed × 5 fold. Kích thước khối chính = trung vị practical range của variogram các đặc trưng liên tục (lưới 500 m, chỉ dùng đặc trưng, không dùng nhãn), làm tròn lên 1 km; khối 5 km và 2 km chỉ báo cáo độ nhạy. Mô hình gồm ExtraTrees (cấu hình khóa), RF và LogReg.
- Báo cáo ROC-AUC, PR-AUC, số cụm độc lập và số fold chỉ có một lớp. So sánh với các mốc E10b (0,815) và E10c_static (0,751).
- Kiểm định ngoài sự kiện: huấn luyện trên 23/6/2018, kiểm tra trên 10/10/2017 và chiều ngược lại (1:1; ROC-AUC, PR-AUC, CI bootstrap theo khối 5 km, 1000 lần). Không ảnh hưởng Cổng A; không gian và sự kiện bị lẫn nhau.
- Kiểm tra độ nhạy theo tỷ lệ lớp (1:1 và 1:3), dựa trên độ ổn định thứ hạng trên bản đồ.
- Chọn ngưỡng theo tỷ lệ diện tích cảnh báo (10–20% diện tích), không tối ưu F1.
- Fit mô hình cuối trên toàn bộ dữ liệu, lưu kèm manifest và bài kiểm tra khớp đặc trưng.
- Dựng bản đồ nhạy cảm theo lớp phân vị, không trình bày dưới dạng xác suất tuyệt đối.
- Chạy SHAP để xác nhận đặc trưng địa hình có đóng góp.
- **Đầu ra:** mô hình, manifest, bản đồ, bảng kết quả, decision record lsa2_4.
- **Thăm dò 2/8/2017 (lsa2_5, EXPLORATORY, N_eff ≈ 6,75):** quy tắc ABOVE_CHANCE; lift top 20% = 1,74 [1,58; 2,35] (mô hình 2018, huyện khác; commit 729b20e).

**Cổng A:**
- ROC-AUC trong khoảng 0,70–0,90: chấp nhận và chuyển sang giai đoạn B.
- ROC-AUC trên 0,95: dừng lại, kiểm tra cách lấy mẫu âm trước khi tin vào kết quả.
- ROC-AUC dưới 0,65: chấp nhận là kết quả trung thực, ghi rõ trong phần hạn chế, không kéo dài thời gian.

### Giai đoạn B: NCKH (19/10 – khoảng 27/12/2026)

**Nhánh viết (chính)**
| Thời gian | Việc |
|---|---|
| 19/10 – 1/11 | Dàn ý và phần Phương pháp (dữ liệu, spatial CV, thiết kế ablation) |
| 2/11 – 22/11 | Kết quả: bảng ablation lsa2_1, bảng phân rã, kết quả LSA v2, bản đồ |
| 23/11 – 6/12 | Thảo luận, hạn chế (5 cụm, một sự kiện, chất lượng nhãn, các khiếm khuyết của v1), tổng quan tài liệu |
| 7/12 – 27/12 | Chỉnh sửa theo góp ý của giáo viên hướng dẫn. Nếu được đồng ý, chuyển thành bản thảo gửi JSTCE (HUCE) |

Trục của bài: *Thiết kế tập dữ liệu có thể đẩy AUC của mô hình nhạy cảm trượt lở lên gần 1 dù đã dùng spatial CV. Nghiên cứu định lượng ba cơ chế thổi phồng trên dữ liệu Yên Bái (RQ1, LSA v1), và hiệu năng thật sau khi thiết kế lại dữ liệu trên sự kiện 23/6/2018 ở Sìn Hồ, Lai Châu (RQ2).*

**Nhánh IoT: M12 (song song, từ 29/9)**
| Thời gian | Việc | Đầu ra |
|---|---|---|
| 29/9 – 11/10 | Đặt mua linh kiện, liên hệ lab. Đưa QC/health bản M11.6 vào `src/iot/` và viết test pytest (NaN, STUCK, thứ tự ưu tiên, cửa sổ 3h theo thời gian tuyệt đối) | `src/iot/` có test, CI chạy bằng lệnh |
| 12/10 – 25/10 | Lắp node, thu dữ liệu qua LoRa, ghi vào pipeline theo hợp đồng v2 | Luồng dữ liệu end-to-end |
| 26/10 – 15/11 | Thí nghiệm 1: hiệu chỉnh cảm biến ẩm đất bằng phương pháp cân–sấy (5–7 mức, 3 lần lặp mỗi mức) | Đường hiệu chỉnh, R², RMSE |
| 16/11 – 22/11 | Thí nghiệm 2: đo nhiễu khi ổn định (3–7 ngày), đo tỷ lệ mất gói LoRa | Sigma từng cảm biến, tỷ lệ mất gói |
| 23/11 – 13/12 | Thí nghiệm 3: tạo lỗi có kiểm soát (rút dây, ngâm nước, sụt nguồn, chắn sóng) với nhật ký thời điểm làm nhãn | Precision/recall của QC và health |
| 14/12 – 27/12 | Hiệu chỉnh bộ giả lập S0–S4 theo sigma, tỷ lệ mất gói và đường phản ứng đo được. Chạy thêm pipeline trên dữ liệu Pukrongta (ghi rõ nguồn) | Bộ giả lập có căn cứ, báo cáo M12 |

Viết nháp chương IoT của đồ án song song với các thí nghiệm, bắt đầu từ tháng 12.

### Giai đoạn C: Đồ án (khoảng 28/12/2026 – cuối 1/2027)

| Thời gian | Việc |
|---|---|
| Tuần 1–2 | Demo dashboard gồm: bản đồ LSA v2, trạng thái node lab (QC/health theo thời gian thực), phát lại dữ liệu các thí nghiệm lỗi. Phần fusion chỉ là ma trận quy tắc minh họa |
| Tuần 2–4 | Hoàn thiện thuyết minh và slide bảo vệ |

Cấu trúc thuyết minh, chia theo câu hỏi nghiên cứu (không chia theo milestone):
1. Mở đầu, tổng quan
2. Chương LSA (RQ1, RQ2), dùng lại từ NCKH theo quy định của khoa
3. Chương IoT (RQ3)
4. Chương hệ thống và demo
5. Kết luận, hạn chế, hướng phát triển
6. Phụ lục: log các vòng audit M1–M11, errata v1

---

## 6. Chi tiết nhánh IoT

### 6.1 Hợp đồng cảm biến v2 (thay schema của M11.6)
- **Cảm biến theo phần cứng thật:** ẩm đất điện dung ở 20/40/60 cm, MPU6050 (nghiêng/gia tốc), rung 801S, mưa, DHT22 (nhiệt độ/độ ẩm không khí).
- **Bỏ:** áp suất và đo chuyển vị (không có phần cứng). Cột `Extensometer_Simulated` tách hẳn khỏi dữ liệu vật lý.
- **Chu kỳ lấy mẫu:** để thành tham số cấu hình, không cố định 10 phút.
- **Giữ nguyên từ M11:** 4 trạng thái QC với thứ tự ưu tiên, máy trạng thái health, quy tắc nhân quả, cửa sổ 3h theo thời gian tuyệt đối.
- **Ngưỡng QC:** hiệu chỉnh lại từ số đo lab. Các ngưỡng hiện tại là số tự đặt.

### 6.2 Linh kiện (nếu chưa có)
ESP32, SX1276 (AS923), 3 cảm biến ẩm điện dung, MPU6050, DHT22, 801S, cảm biến mưa, nguồn/pin, hộp đất thí nghiệm.

### 6.3 Mở rộng nếu còn thời gian
Mô hình mái dốc thu nhỏ: tưới mưa nhân tạo đến khi trượt, chạy 2–3 lần. Chỉ làm khi có lab địa kỹ thuật và giai đoạn B vẫn đúng tiến độ. Nếu đồ án có thời gian dài hơn dự kiến, đây là phần nên thêm đầu tiên.

---

## 7. Cổng quyết định và phương án dự phòng

| Cổng | Thời điểm | Điều kiện | Nếu không đạt |
|---|---|---|---|
| G-label | 4/10 | Sự kiện tốt nhất theo N_eff (khối 5 km) có ≥300 điểm và N_eff ≥15 (10–15: đạt kèm hạn chế) | Dùng E10b làm kết quả chính, ghi rõ giới hạn 5 cụm. **Kết quả 29/9: PASS** (23/6/2018, 583 điểm, N_eff 38,2) |
| G-events | 4/10 | ≥3 sự kiện, mỗi sự kiện ≥50 điểm và N_eff ≥3 | Nếu đạt: thêm kiểm định ngoài sự kiện vào NCKH (không bắt buộc). Nếu không: bỏ, chỉ ghi ở hướng phát triển. **Kết quả 29/9: FAIL trên COOLR, PASS trên Amatya (D4)**; kiểm định ngoài sự kiện đưa vào lsa2_4 |
| A | 18/10 | ROC-AUC v2 trong khoảng 0,70–0,90 | Xem mục 5, giai đoạn A |
| G-lab | 25/10 | Node đã gửi dữ liệu end-to-end | Chạy pipeline trên dữ liệu Pukrongta, rút gọn thí nghiệm lab về 1–2 cái |
| G-lab-geo | 8/11 | Có quyền dùng lab địa kỹ thuật (cân, tủ sấy) | Hiệu chỉnh độ ẩm bằng cân gia dụng và lò sấy, ghi rõ độ chính xác |

---

## 8. Rủi ro

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Lấy mẫu trên Earth Engine chậm hoặc lỗi batch | Cao | Viết script từ tuần 1; lấy mẫu theo chunk; ghi log từng batch (tránh lặp lại chuyện 54 mẫu âm bị mất không rõ lý do) |
| Ít cụm độc lập nên AUC dao động mạnh | Cao | Mở rộng vùng nghiên cứu ra toàn bộ vùng sự kiện; báo cáo độ lệch chuẩn và số cụm |
| Linh kiện về chậm | Trung bình | Đặt mua ngay tuần 1; trong lúc chờ, chạy pipeline trên dữ liệu Pukrongta |
| Lại sa đà vào các vòng audit | Trung bình | Mỗi bước tối đa một vòng audit; decision record tối đa 2 trang |
| Quy định dùng lại NCKH trong đồ án chưa rõ | Trung bình | Hỏi khoa ngay tuần 1 |
| Một tháng không đủ để viết đồ án | Trung bình | Viết chương IoT từ tháng 12, song song với thí nghiệm |

---

## 9. Phạm vi đã cắt

- Mô hình kích hoạt ML theo thời gian (M13–M14 cũ): không có nhãn để đánh giá.
- Fusion 5 mức có tuyên bố hiệu năng: chỉ giữ ma trận minh họa.
- Phần "WHEN" (case-control đa sự kiện): chỉ làm nếu G-events đạt và còn thời gian.
- Firmware chưa triển khai và các tuyên bố về node thực địa.
- Bài báo IoT riêng, và việc dự Giải thưởng KH&CN sinh viên năm nay (yêu cầu sản phẩm công bố ít nhất 1 năm trước khi nộp).

---

## 10. Việc hành chính (tuần 1)

- [ ] Gửi mail giáo viên hướng dẫn: báo kết quả lsa2_1 và hướng mới; hỏi quy định dùng lại NCKH trong đồ án.
- [ ] Liên hệ bộ môn địa kỹ thuật hoặc Khoa Cầu đường về quyền dùng cân, tủ sấy và vị trí đặt node.
- [ ] Đặt mua linh kiện.
- [ ] Kiểm tra hạn nộp của JSTCE và mốc thời gian NCKH, đồ án của Khoa CNTT.

---

## 11. Danh sách sản phẩm cuối

**NCKH**
- [ ] Báo cáo NCKH, và bản thảo JSTCE nếu được đồng ý
- [ ] Bảng ablation lsa2_1 và bảng phân rã
- [ ] LSA v2: mô hình, manifest, bản đồ, bảng spatial CV

**Đồ án**
- [ ] Thuyết minh và slide
- [ ] Node lab cùng dữ liệu các thí nghiệm hiệu chỉnh, đo nhiễu, lỗi có kiểm soát
- [ ] `src/iot/` có test, hợp đồng cảm biến v2
- [ ] Bộ giả lập đã hiệu chỉnh
- [ ] Demo dashboard

**Repo**
- [ ] Errata v1 đầy đủ, decision record cho từng bước
- [ ] README và CLAUDE.md khớp với trạng thái thực tế

---

## 12. Giả định

- Mốc thời gian tính từ 28/9/2026: NCKH kết thúc khoảng cuối tháng 12/2026, hạn đồ án khoảng cuối tháng 1/2027. Nếu khoa có mốc khác, dời giai đoạn B và C tương ứng; giai đoạn A giữ nguyên.
- NCKH là đề tài chỉ về LSA; IoT chỉ báo cáo ở dạng tiến độ phụ nếu khoa yêu cầu.
- Có thể truy cập Earth Engine với project ID hiện có.
