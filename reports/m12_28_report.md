# m12_28 report: hiệu chỉnh quy tắc STUCK của QC trên dữ liệu Pukrongta

**Verdict `NOT_CALIBRATED`, không có cặp (W, c) cuối cùng.** Ở cả hai chiều, chỉ hai cặp W = 24 h (c = 1,0 và 0,5) có FS ≤ 1 % trên TRAIN. Theo luật chọn, A lấy c = 0,5 vì có R24 cao hơn, còn B hòa R24 nên lấy c = 1,0. Trên cả bốn tập đánh giá, các cặp được chọn giữ FS ≤ 2 %, nhưng R24 chỉ đạt 0,28–0,39, dưới ngưỡng 0,8. Vì vậy `src/` không đổi, không có dict mới, và `PLACEHOLDER_UNCALIBRATED` vẫn là mặc định.

- **Gate:** G1–G5 PASS ở lần chạy chính thức duy nhất (2026-11-16, 61 s, sau commit `eecab98`). Dev chạy 2 lần trên bản nháp ngày 29/10 và 1 lần sau addendum, đều chỉ trên Node1 TRAIN, seed 17 (D1).
- **Căn cứ:** plan `6a3ce7d`, addendum `db96a7f`, deviation D1–D7 (`eecab98`).
- **Nhãn dữ liệu:** dữ liệu gốc là `THIRD_PARTY_SENSOR` (Pukrongta et al., CC BY 4.0); bản sao gây lỗi và nút m15_2 là `SIMULATED_SENSOR`.
- **D2:** "bằng nhau" được tính bằng phương sai = 0, như `check_stuck_sensor`. Do dư số dấu phẩy động, 18 791/43 804 cửa sổ hằng số tuyệt đối (43 %, cả hai node, mọi W) không bị gắn cờ. FS và R ở mọi cặp mang theo hiệu ứng này.

**Độ ẩm đất (gộp 20/40/60 cm), FS % / R24.** Tập chọn dùng seed 17, 29; tập đánh giá lấy trung bình seed 41, 53, 67. Chữ đậm là cặp được chọn của chiều đó.

| (W; c) | A chọn: Node1 TRAIN | A: Node1 TEST | A: Node2 toàn bộ | B chọn: Node2 TRAIN | B: Node2 TEST | B: Node1 toàn bộ |
| --- | --- | --- | --- | --- | --- | --- |
| (1 h; 1,0) | 39,1 / 0,69 | 24,2 / 0,65 | 40,9 / 0,83 | 51,4 / 0,87 | 19,0 / 0,75 | 33,9 / 0,67 |
| (1 h; 0,5) | 39,2 / 0,69 | 24,2 / 0,65 | 40,9 / 0,83 | 51,4 / 0,87 | 19,1 / 0,75 | 33,9 / 0,67 |
| (2 h; 1,0) | 25,2 / 0,68 | 17,9 / 0,55 | 18,3 / 0,45 | 18,4 / 0,54 | 18,0 / 0,67 | 22,6 / 0,55 |
| (2 h; 0,5) | 25,3 / 0,68 | 17,9 / 0,55 | 18,3 / 0,45 | 18,4 / 0,54 | 18,0 / 0,67 | 22,7 / 0,55 |
| (3 h; 1,0) | 8,5 / 0,45 | 13,0 / 0,45 | 11,1 / 0,42 | 15,3 / 0,32 | 2,2 / 0,34 | 10,1 / 0,52 |
| (3 h; 0,5) | 8,7 / 0,45 | 13,0 / 0,45 | 11,1 / 0,42 | 15,3 / 0,32 | 2,2 / 0,34 | 10,2 / 0,52 |
| (6 h; 1,0) | 5,1 / 0,49 | 0,7 / 0,57 | 14,9 / 0,59 | 21,3 / 0,72 | 1,6 / 0,30 | 3,6 / 0,53 |
| (6 h; 0,5) | 5,6 / 0,49 | 0,7 / 0,57 | 14,9 / 0,59 | 21,3 / 0,72 | 1,6 / 0,30 | 3,9 / 0,53 |
| (12 h; 1,0) | 5,9 / 0,49 | 0,0 / 0,74 | 8,6 / 0,81 | 9,9 / 0,68 | 5,9 / 0,67 | 3,8 / 0,67 |
| (12 h; 0,5) | 5,9 / 0,49 | 0,0 / 0,74 | 8,6 / 0,82 | 9,9 / 0,68 | 5,9 / 0,70 | 3,8 / 0,70 |
| (24 h; 1,0) | 0,8 / 0,17 | 0,0 / 0,35 | 0,2 / 0,28 | **0,1 / 0,23** | **0,3 / 0,39** | **0,5 / 0,28** |
| (24 h; 0,5) | **0,8 / 0,20** | **0,0 / 0,35** | **0,2 / 0,28** | 0,1 / 0,23 | 0,3 / 0,39 | 0,5 / 0,28 |

- **Độ trễ:** với cặp được chọn, độ trễ trung vị của lỗi d = 24 h là 22,8–23,5 h ở mọi tập. Nghĩa là STUCK chỉ bật ở cuối sự kiện.
- **Nhiệt độ** (chỉ mô tả, cùng quy trình): A chọn (6 h; 1,0), đạt trên Node1 TEST (FS 0,5 %, R24 1,00) nhưng không đạt trên Node2 (R24 0,31). B chọn (12 h; 1,0), R24 chỉ 0,23 và 0,50. Không chiều nào đạt.
- **S1 của m15_1:** không chạy lại vì không có dict mới. Tỷ lệ `NODE_DEGRADED` giữ ở mức 56,5 % của placeholder; không có số "sau".
- **A1** (m15_2, quy tắc `wsr`), tỷ lệ ô WSR bật bị gắn STUCK:
  - cặp placeholder (1 h; 1,0): 56 % ở ca A, 59 % ở ca B, và 55 % trong cửa sổ của 4 đợt ca B;
  - cặp được chọn (24 h) và cặp thấp nhất trong lưới (12 h và 24 h, cả hai giá trị c): 0 % ở cả hai ca và ở mọi đợt;
  - (6 h; 1,0): 1,0 % ở ca A, 1,2 % ở ca B.
  - Như vậy, cửa sổ từ 6 h trở lên gần như không còn che WSR quanh t_FS, nhưng chính các cặp đó không đạt R24 trên Pukrongta.
- **A2:** không chạy vì không có dict mới. Tỷ lệ ô WSR bật có `health_ok` giữ ở 38 % (ca A) và 35 % (ca B); bảng 4 đợt của m15_2 không đổi.

**Giới hạn** (plan mục 7 và addendum A3, nguyên văn):

- Hai node, 12–16 ngày TEST mỗi node, cùng một loại cảm biến. Ngưỡng không chuyển trực tiếp sang node lab.
- Lỗi kẹt thật không có nhãn. Lỗi gây nhân tạo giữ một giá trị, nên trùng với đoạn đất ổn định thật, và recall bị chặn trên bởi việc lỗi phải dài hơn W.
- `CLEAN` nghĩa là không thuộc L1–L4, không có nghĩa là chắc chắn không lỗi. FS là cận trên của tỷ lệ gắn nhầm.
- Cửa sổ dài làm lỗi kẹt bị phát hiện muộn: độ trễ được báo cạnh recall.
- Hai node Pukrongta đo mùa khô (tháng 3–4), không có đoạn đất bão hòa. FS ≤ 1 % đo trên đoạn ổn định khi đất chưa bão hòa. Một đoạn bão hòa dài hơn W vẫn bị gắn STUCK theo đúng định nghĩa, nên m12_28 có thể không gỡ được việc che WSR quanh t_FS. A1 cho biết điều đó trước khi kết luận.
- Quy tắc STUCK chỉ nhìn giá trị, không phân biệt "cảm biến kẹt" với "đất bão hòa ổn định". Plan mục 2 cấm thêm điều kiện theo mưa; nếu A1 cho thấy không cặp nào gỡ được, đó là câu hỏi cho một milestone khác, không sửa trong m12_28.
- Nút m15_2 dùng nhiễu Pukrongta và làm tròn 1 %, nên giống Pukrongta về độ phân giải, nhưng là `SIMULATED_SENSOR`.

Prototype thử nghiệm, không tuyên bố vận hành. Tệp: `results/m12_28/` (bản sao ở `artifacts/results/m12_28/`, gate ở `artifacts/gates/m12_28_gate_result.json`). Code: `experiments/iot/m12/run_m12_28_stuck_calibration.py`.
