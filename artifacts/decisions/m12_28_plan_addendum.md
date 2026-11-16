# m12_28 plan addendum: phần nối với m15_2

Ngày: 2026-11-16. Ghi trước khi chạy dev hay chạy chính thức của m12_28. `m12_28_plan.md` (`6a3ce7d`) không sửa; addendum này chỉ thêm phần mô tả và giới hạn. Lưới 12 cặp (W, c), lỗi gây nhân tạo, tiêu chí chọn, bảng diễn giải và gate G1–G5 của plan giữ nguyên. Base: `main` tại `9353108` (sau merge m15_2). Prototype thử nghiệm, không tuyên bố vận hành.

## A0. Những gì đã thấy thêm sau khi viết plan

m15_2 (`reports/m15_2_report.md`): với quy tắc `wsr`, chỉ 38 % (ca A) và 35 % (ca B) số ô WSR bật có `health_ok`; ở các ô còn lại, kênh 60 cm mang nhãn `STUCK` ở 56 % và 59 %. Ở 4 đợt FS < 1 của ca B, mức ghép nhảy giữa `ADVISORY` và `NODE_DEGRADED` ngay trước t_FS. Quanh t_FS, độ ẩm đo của nút ảo đứng ở một giá trị nguyên trong nhiều giờ vì đất bão hòa.

Vẫn chưa xem: phân bố độ dài các đoạn giá trị bằng nhau trên Pukrongta và trên nút m15_2; mọi cửa sổ khác 60 phút trên bất kỳ dữ liệu nào.

## A1. Mô tả mới: STUCK trên các ô WSR bật của m15_2 (mọi verdict)

Sau khi `m12_28_selected.json` đã ghi cho cả hai chiều, với từng cặp trong 12 cặp:
- áp quy tắc STUCK (W, c) của script lên `value_60` sau pipeline của 6 nút m15_2 (3 nút ca A, 3 nút ca B), đọc từ `artifacts/results/m15_2/m15_2_fused_timeline.parquet`, quy tắc `wsr`;
- báo tỷ lệ ô `wsr_alarm` bị gắn STUCK, theo ca, và trong [t_FS − 72 h, t_FS] của 4 đợt ca B.

Đây là mô tả. Nó không vào việc chọn cặp, không vào verdict, và được tính sau khi cặp đã ghi (kiểm bằng thứ tự trong log, cùng G3).

## A2. Chạy lại m15_2 với dict mới (chỉ khi `CALIBRATED` hoặc `PARTIAL`)

Thay cho dòng "Kịch bản S1 của m15_1" ở plan mục 6 (dòng đó vẫn làm):
- Chạy lại ca A và ca B của m15_2, quy tắc `w1` và `wsr`, với `run_pipeline(..., thresholds=CALIBRATED_THIRD_PARTY_M12_28)`. Gọi hàm của `run_m15_2_wsr_fusion.py`; không sửa script, kết quả hay tham số WSR của m15_2.
- Báo, so với m15_2: tỷ lệ ô `NODE_DEGRADED`; tỷ lệ ô WSR bật có `health_ok` (m15_2: 38 % / 35 %); nhãn QC 60 cm ở các ô WSR bật; bảng 4 đợt (số ô WSR bật có `health_ok`, mức cao nhất ở ba vị trí, lead ≥ `ADVISORY` ở vị trí lớp 3); nhãn Q15_2b tính lại theo đúng quy tắc m15_2.
- Không có verdict mới. Q15_2b tính lại chỉ là mô tả.

## A3. Giới hạn thêm (chốt trước)

- Hai node Pukrongta đo mùa khô (tháng 3–4), không có đoạn đất bão hòa. FS ≤ 1 % đo trên đoạn ổn định khi đất chưa bão hòa. Một đoạn bão hòa dài hơn W vẫn bị gắn STUCK theo đúng định nghĩa, nên m12_28 có thể không gỡ được việc che WSR quanh t_FS. A1 cho biết điều đó trước khi kết luận.
- Quy tắc STUCK chỉ nhìn giá trị, không phân biệt "cảm biến kẹt" với "đất bão hòa ổn định". Plan mục 2 cấm thêm điều kiện theo mưa; nếu A1 cho thấy không cặp nào gỡ được, đó là câu hỏi cho một milestone khác, không sửa trong m12_28.
- Nút m15_2 dùng nhiễu Pukrongta và làm tròn 1 %, nên giống Pukrongta về độ phân giải, nhưng là `SIMULATED_SENSOR`.

## A4. File đầu ra thêm

`results/m12_28/m12_28_m15_2_stuck_on_wsr.csv` (A1); `m12_28_m15_2_rerun.csv` và `m12_28_m15_2_episodes.csv` (A2, nếu có dict mới). Mirror như plan mục 9.

## A5. Code đã có trên máy

Nếu đã có bản nháp `run_m12_28_stuck_calibration.py` trên máy trước addendum này, deviation D1 ghi rõ nó đã được chạy hay chưa, trên tập nào (TRAIN, TEST, Node2), và đã xem chỉ số nào. Đã chấm TEST hay Node2 trước khi ghi cặp thì báo Quynh trước khi đi tiếp.
