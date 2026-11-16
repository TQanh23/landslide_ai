# m12_30 report: quy tắc STUCK so bằng tuyệt đối, chạy lại lưới m12_28

**Q30 là `PARTIAL`, cặp cuối là (24 h; 1,0; `exact`). Chỉ chiều B đạt. Chiều A là `NO_CANDIDATE`, vì không cặp nào có FS ≤ 1 % trên Node1 TRAIN. Vì vậy dict `CALIBRATED_THIRD_PARTY_M12_30` chỉ có căn cứ từ Node2.** Dict này đã được thêm vào `thresholds.py` như một tùy chọn. Mặc định của `check_stuck_sensor`, `apply_qc`, `run_pipeline` và `PLACEHOLDER_UNCALIBRATED` không đổi.

- **Gate:** chỉ có một lần chạy chính thức (`524f703`, 71 s), không chạy lại.
  - G1, G2, G4, G5, G6 PASS.
  - G3 FAIL vì đồng hồ: `time.time()` trên Windows chỉ phân giải khoảng 15 ms, nên mốc ghi cặp và mốc bắt đầu A1 trùng nhau (D5, giống m14_4 D7). Kiểm lại theo thứ tự thực thi thì PASS: log ghi `SELECTED written` ở dòng 5, `A1 start` ở dòng 6, đánh giá ở dòng 8 (D6). `m12_30_gate_result.json` giữ cả hai kết quả.
  - G4: `exact` gắn cờ cả 43 804 cửa sổ hằng số tuyệt đối, còn `variance` bỏ sót 18 791 cửa sổ.
  - G5: chạy quy tắc phương sai qua script này cho đúng m12_28 ở 144/144 dòng (lệch tối đa 1e−16).
- **Căn cứ:** plan `82c569a`, deviation D1–D6. Dev chạy trên Node1 TRAIN, seed 17, W ∈ {1, 6 h}; `s1` và `m15_2` được chạy thử với dict giả.
- **Nhãn dữ liệu:** dữ liệu gốc là `THIRD_PARTY_SENSOR` (Pukrongta et al., CC BY 4.0); bản sao gây lỗi và nút m15_2 là `SIMULATED_SENSOR`.

**Độ ẩm đất, FS % / R24, quy tắc `exact`.** Tập chọn dùng seed 17, 29; tập đánh giá lấy trung bình seed 41, 53, 67. Chữ đậm là cặp được chọn của chiều B.

| (W; c) | A chọn: Node1 TRAIN | A: Node1 TEST | A: Node2 toàn bộ | B chọn: Node2 TRAIN | B: Node2 TEST | B: Node1 toàn bộ |
| --- | --- | --- | --- | --- | --- | --- |
| (1 h; 1,0) | 53,7 / 1,00 | 43,5 / 1,00 | 49,9 / 1,00 | 53,4 / 1,00 | 42,4 / 1,00 | 50,1 / 1,00 |
| (1 h; 0,5) | 53,8 / 1,00 | 43,5 / 1,00 | 49,9 / 1,00 | 53,4 / 1,00 | 42,5 / 1,00 | 50,2 / 1,00 |
| (2 h; 1,0) | 37,6 / 1,00 | 25,4 / 1,00 | 36,3 / 1,00 | 40,6 / 1,00 | 27,4 / 1,00 | 33,3 / 1,00 |
| (2 h; 0,5) | 37,7 / 1,00 | 25,4 / 1,00 | 36,3 / 1,00 | 40,6 / 1,00 | 27,4 / 1,00 | 33,4 / 1,00 |
| (3 h; 1,0) | 29,1 / 1,00 | 16,1 / 1,00 | 29,4 / 1,00 | 33,2 / 1,00 | 21,5 / 1,00 | 24,5 / 0,99 |
| (3 h; 0,5) | 29,3 / 1,00 | 16,1 / 1,00 | 29,4 / 1,00 | 33,2 / 1,00 | 21,5 / 1,00 | 24,6 / 0,99 |
| (6 h; 1,0) | 14,9 / 1,00 | 5,6 / 1,00 | 18,6 / 1,00 | 21,3 / 1,00 | 13,1 / 1,00 | 11,6 / 0,99 |
| (6 h; 0,5) | 15,3 / 1,00 | 5,6 / 1,00 | 18,6 / 1,00 | 21,3 / 1,00 | 13,1 / 1,00 | 11,9 / 0,99 |
| (12 h; 1,0) | 6,3 / 0,97 | 0,7 / 1,00 | 8,6 / 0,98 | 9,9 / 1,00 | 5,9 / 0,94 | 4,3 / 0,92 |
| (12 h; 0,5) | 6,3 / 1,00 | 0,7 / 1,00 | 8,6 / 0,99 | 9,9 / 1,00 | 5,9 / 0,97 | 4,3 / 0,98 |
| (24 h; 1,0) | 2,4 / 0,92 | 0,0 / 1,00 | 0,5 / 0,94 | **0,6 / 1,00** | **0,3 / 0,86** | **1,6 / 0,92** |
| (24 h; 0,5) | 2,4 / 0,94 | 0,0 / 1,00 | 0,5 / 0,94 | 0,6 / 1,00 | 0,3 / 0,86 | 1,6 / 0,94 |
| m12_28 (phương sai), cặp được chọn | 0,8 / 0,20 | 0,0 / 0,35 | 0,2 / 0,28 | 0,1 / 0,23 | 0,3 / 0,39 | 0,5 / 0,28 |

- **Kỳ vọng ghi trước (plan mục 0):**
  - "FS và R24 cùng tăng": đúng. Với độ ẩm, FS và R24 đều tăng ở mọi cặp, mọi tập.
  - "có thể không cặp nào còn FS ≤ 1 % trên TRAIN": chỉ đúng với Node1 (chiều A, FS thấp nhất 2,4 %). Sai với Node2 (W = 24 h, FS 0,6 %).
- **Độ trễ cạnh recall:** ở cặp (24 h; 1,0), R24 trên hai tập đánh giá của chiều B là 0,86 và 0,92. Độ trễ trung vị là 22,8–23,5 h, tức lỗi kẹt chỉ bị bắt ở gần cuối sự kiện 24 h. R6 và R12 của cặp này chỉ 0,03–0,08.
- **Nhiệt độ** (chỉ mô tả): A chọn (6 h; 1,0) và đạt ở cả hai tập đánh giá (Node1 TEST: FS 0,5 %, R24 1,00; Node2: FS 1,3 %, R24 0,97). B chọn (6 h; 1,0) nhưng không đạt, vì FS trên Node2 TEST là 2,2 %.
- **A1** (theo `exact`), tỷ lệ ô WSR bật của m15_2 bị gắn STUCK:
  - cặp placeholder (1 h; 1,0): 56 % ở ca A, 59 % ở ca B;
  - (6 h; 1,0): 5,6 % và 5,5 %, và 0 % trong cửa sổ của 4 đợt;
  - cặp được chọn (24 h): 0 %.
- **S1 của m15_1 với dict mới:** tỷ lệ `NODE_DEGRADED` giảm từ 56,5 % xuống 7,5 %.
- **m15_2 với dict mới (A2):**
  - tỷ lệ ô WSR bật có `health_ok`: từ 38 % lên 94,6 % ở ca A, từ 35 % lên 94,6 % ở ca B;
  - không còn ô WSR bật nào mang nhãn `STUCK` ở 60 cm;
  - tỷ lệ `NODE_DEGRADED` theo quy tắc `wsr`: từ 58 % xuống 12 % ở ca A, từ 65 % xuống 6 % ở ca B;
  - Q15_2b tính lại vẫn là `WSR_VISIBLE` (chỉ mô tả).

**Bốn đợt ca B, quy tắc `wsr`, cửa sổ [t_FS − 72 h, t_FS].** Số trước dấu → là với placeholder, số sau là với dict m12_30.

| Đợt | Ô WSR bật / có `health_ok` | Mức cao nhất HIGH · MEDIUM · LOW | Lead ≥ `ADVISORY` ở LOW (h) |
| --- | --- | --- | --- |
| TT 10/10/2017 22:00 | 54 / 29 → 54 | WARNING · WATCH · ADVISORY (không đổi) | 7,3 → 8,8 |
| TT 25/6/2018 00:00 | 50 / 14 → 49 | WARNING · WATCH · ADVISORY (không đổi) | 8,5 → 8,5 |
| TT 30/8/2018 16:00 | 11 / 10 → 11 | WARNING · WATCH · ADVISORY (không đổi) | 8,3 → 8,3 |
| TT 26/8/2022 00:00 | 48 / 19 → 48 | WARNING · WATCH · ADVISORY (không đổi) | 7,8 → 7,8 |

**Giới hạn** (plan mục 5, nguyên văn):

- Mọi giới hạn của m12_28 mục 7 và addendum A3 vẫn áp dụng.
- Một phần kết quả bằng tuyệt đối đã được thấy ở dev m12_28 (W 1 h và 6 h, seed 17, Node1 TRAIN); plan này không chọn lại lưới hay tiêu chí sau khi thấy, nhưng m12_30 không mù hoàn toàn.
- Với W = 24 h và lỗi d = 24 h, chỉ cửa sổ kết thúc ở ô cuối sự kiện nằm trọn trong lỗi, nên R24 ở W = 24 h bị chặn và độ trễ gần 24 h theo cấu trúc.
- Đổi quy tắc mặc định của pipeline sang `exact` không thuộc m12_30; dict mới là tùy chọn.

Prototype thử nghiệm, không tuyên bố vận hành. Tệp: `results/m12_30/` (bản sao ở `artifacts/results/m12_30/`, gate ở `artifacts/gates/m12_30_gate_result.json`). Code: `experiments/iot/m12/run_m12_30_stuck_exact.py`.
