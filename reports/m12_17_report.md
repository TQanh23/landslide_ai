# m12_17 report: thí nghiệm 1 (m12_10) khi bỏ mưa GPM dưới 1 mm/ngày

**Q17: không. Khi mọi ngày có R < 1 mm được coi là khô, W2 vẫn `NOT_EARLIER` so với W1 ở cả QV1 (ngưỡng m12_8) và QV2 (ngưỡng chọn lại trên VAL với mưa đã lọc).** Theo hàng 1 của bảng diễn giải (plan mục 3), kết luận của thí nghiệm 1 không đổi khi bỏ mưa dưới 1 mm/ngày. Bài báo thêm một câu vào mục 3.2 và phần Hạn chế.

Plan `b129aa1`; deviations D1–D9 `42c5fdf`, commit trước lần chạy chính thức. Có **một lần chạy chính thức** (2026-10-26, 288 s, gồm cả lần tái lập G2a), G1–G6 PASS. Mưa đầu vào là `HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily_Rge1mm`; nút, sự kiện và lần báo là `SIMULATED_SENSOR`. Đây là prototype thử nghiệm, không phải hệ thống cảnh báo vận hành.

| Ngưỡng | Nhóm | Lần chạy | Phát hiện W1 / W2 | Báo giả/30 ngày W1 / W2 (W2/W1) | Thời gian báo giả W1 / W2 | Trung vị W2 − W1 (KTC 95% theo nút) | Số cặp |
|---|---|---|---|---|---|---|---|
| QV1 | TEST-in | m12_10 | 0,67 / 0,64 | 0,56 / 0,86 (1,53) | 7,4% / 4,7% | 0,0 h (0,0–0,6) | 29 |
| QV1 | TEST-in | m12_17 | 0,64 / 0,64 | 0,59 / 0,92 (1,56) | 7,3% / 4,5% | 0,0 h (0,0–0,7) | 28 |
| QV1 | TEST-out | m12_10 | 0,79 / 0,84 | 0,77 / 1,85 (2,40) | 3,7% / 2,3% | 1,3 h (0,7–2,0) | 42 |
| QV1 | TEST-out | m12_17 | 0,79 / 0,80 | 0,77 / 1,84 (2,40) | 3,7% / 2,3% | 1,5 h (0,8–2,0) | 39 |
| QV2 | TEST-in | m12_10 | 0,64 / 0,64 | 0,49 / 1,02 (2,07) | 6,3% / 3,7% | 0,0 h (−0,2–1,0) | 28 |
| QV2 | TEST-in | m12_17 | 0,64 / 0,64 | 0,49 / 0,82 (1,67) | 6,3% / 3,5% | 0,0 h (−0,2–1,0) | 28 |
| QV2 | TEST-out | m12_10 | 0,72 / 0,81 | 0,65 / 1,60 (2,48) | 2,8% / 1,7% | 1,4 h (0,7–1,8) | 36 |
| QV2 | TEST-out | m12_17 | 0,73 / 0,79 | 0,70 / 1,59 (2,26) | 2,8% / 1,7% | 1,3 h (0,7–1,8) | 35 |

**Vì sao vẫn không đạt Q2′.** Ở m12_17, điều kiện báo giả trượt ở cả bốn ô (2 bộ ngưỡng × 2 nhóm). Ở TEST-in, trung vị hiệu cặp là 0 h nên cũng trượt điều kiện lead. Ở TEST-out, lead (≥ 1 h) và phát hiện đều đạt. QV2 chọn lại đúng ngưỡng của m12_10: W1 ρ = 12, W2 ρ = 15 (W2b đổi từ 38 thành 40).

**Báo giả (chỉ mô tả).** Tỷ số báo giả W2/W1 gần như không đổi ở QV1 (TEST-in 1,53 → 1,56; TEST-out 2,40 → 2,40). Ở QV2 tỷ số giảm một phần (2,07 → 1,67; 2,48 → 2,26). W2 vẫn báo giả nhiều hơn W1 khoảng 1,6–2,4 lần.

**Mưa bị lọc (mô tả, `rain_stats.csv`).**
- Mỗi cửa sổ 60 ngày mất trung bình 9–11 ngày mưa: TEST từ 53–54 xuống 43–44 ngày, VAL từ 55 xuống 46.
- Lượng mưa bị bỏ chỉ 0,6–0,9% tổng mưa (theo điểm: 0,5–1,3%).
- Tỷ lệ ô có mưa (trung vị) giảm ít: TEST-in 17% → 15%, TEST-out 17% → 15%, VAL 20% → 18%. Con số này vẫn cao hơn nhiều so với 4% của mưa Markov TRAIN.
- Số sự kiện và số phá hủy gần như không đổi: TEST-in 45 sự kiện, 13 phá hủy; TEST-out 57 → 56 sự kiện, 14 phá hủy; VAL 22 sự kiện, 12 phá hủy.
- Hai cách tách mô tả (chia đều 24 h, một khối) cũng cho `NOT_EARLIER`.

**Gate.**
- **G1:** SHA256 GPM (LF) và Pukrongta TRAIN đúng; khoảng nhiễu bằng m12_7.
- **G2:**
  - (a) Code m12_17 chạy với `R_MIN = 0,1` cho `warning_summary.csv` (56 dòng) và `warning_events.csv` (1176 dòng) bằng m12_10; sai khác lớn nhất 0,0.
  - (b) Không trận nào của 844 ngày-nút có 0 < R < 1 mm còn mưa. Các trận còn lại và giờ bắt đầu bằng m12_10 (sai số 0,0 mm). Tổng mỗi trận bằng R (≤ 3e−14 mm). Có 1371 ô ướt nằm trong ngày nhẹ; mưa ở các ô đó là trận ngày trước chảy qua nửa đêm (D4).
  - (c) Sinh hai lần, kết quả bằng nhau.
  - (d) H có 40 294 cặp.
- **G3:** pytest 100 passed; smoke test pass.
- **G4:** log ghi "thresholds written" ở dòng 7, trước "TEST warning evaluation starts" ở dòng 8. VAL dùng năm 2017–2018, TEST dùng năm 2019–2023.
- **G5:** chỉ có file m12_17 mới. `thresholds.py`, m12_7–m12_16 và `satelite_data/data/` không đổi.
- **G6:** PASS.

**Giới hạn** (plan mục 6):
- Mức 1 mm/ngày là một lựa chọn duy nhất. Nó không sửa thiên lệch cường độ của IMERG và không phân biệt mưa nhẹ thật với mưa giả.
- Cách tách mưa ngày thành ô 10 phút vẫn là giả định.
- Chỉ kiểm lại thí nghiệm 1 (TEST 2019–2023).
- Mẫu nhỏ (28–39 cặp mỗi nhóm); KTC chỉ để mô tả.
