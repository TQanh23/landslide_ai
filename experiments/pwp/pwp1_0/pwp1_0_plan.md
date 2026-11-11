# pwp1_0 (PA-0): kế hoạch kiểm tra dữ liệu và cổng G0, nhánh A cảm biến ảo PWP

Kế hoạch này được commit trước khi chạy script đọc dữ liệu. Mọi chỗ lệch ghi vào
`results/pwp1_0/pwp1_0_deviations.md` (D1, D2, …).

Phạm vi: chỉ kiểm tra dữ liệu. Không fit mô hình, không tính tương quan hay độ trễ giữa VWC
và PWP, không vẽ VWC theo PWP (giữ tính "mù" của E2 cho tới khi M6.1 được chốt ở PA-1).
Mọi bản ghi gắn `provenance = THIRD_PARTY_SENSOR`. Không có tuyên bố vận hành.

Bộ dữ liệu: D2 Puerto Rico (USGS 10.5066/P14VYVGF), D3 Oregon Elliott State Forest
(USGS OFR 2013-1283), D4 Sitka (USGS 10.5066/P9GFA6PC). D1 Quảng Đông không kiểm lại
(đã có data card trong M6/M5-E).

## 1. Định nghĩa (nguyên văn từ đề bài PA-0, mục 3)

- **Cặp ứng viên**: (VWC tại độ sâu z_v, PWP tại độ sâu z_p) trong cùng một hố hoặc trạm.
  Khoảng cách Δz = |z_p − z_v|.
  - D2: piezometer không có độ sâu. Ghép nó với cảm biến VWC **sâu nhất** và gắn
    `dz_unknown=True`. Ghép thêm từng cặp `wc_i` ↔ `suction_i` cùng độ sâu
    (Δz = 0, nhánh sức hút).
  - D3 và D4: lấy độ sâu từ tên cột.
- **Cổng G0**. Một cặp **đạt G0** khi thoả cả ba điều kiện:
  1. Δz ≤ 30 cm. Riêng piezometer D2 có `dz_unknown` thì xếp "đạt có điều kiện".
  2. Có mưa đo tại trạm.
  3. Có ít nhất 60 ngày mà cả VWC, áp lực và mưa đều hợp lệ đồng thời.

  Cặp đạt G0 dùng được cho mục tiêu liên tục (RMSE trên toàn chuỗi áp lực, cả âm lẫn dương).
  Cặp đạt G0 được thêm nhãn **`episode_eligible`** khi có ≥ 3 đợt PWP dương. Chỉ những cặp
  này mới tính các chỉ số theo đợt.
  Cặp sức hút Teros 21 ở D2 cần thêm: ≥ 20% thời gian hợp lệ có sức hút nằm trong khoảng
  −100 đến −5 kPa.
- **Đợt PWP dương** (chỉ để đếm, không phải nhãn mô hình). Mỗi chuỗi PWP trừ baseline là
  trung vị 30 ngày trượt của các điểm hợp lệ. Một đợt là khi `PWP − baseline > 0,5 kPa` liên
  tục ít nhất 30 phút (D3: ít nhất 1 giờ). Hai đợt cách nhau dưới 6 giờ thì gộp làm một.
  Báo cáo thêm số đợt có `PWP tuyệt đối > 0,5 kPa`. Không chọn lại ngưỡng sau khi xem kết quả;
  ngưỡng 0,5 kPa là kết quả chính.
- **QC** (tối thiểu, viết trong `experiments/pwp/pwp1_0/`; `src/iot/quality` không dùng vì nó
  nhận contract v2 với kênh của node dự án, không nhận cột của các bộ này; không sửa
  `src/iot/quality/thresholds.py`):
  - VWC ngoài [0; 0,7] → `RANGE`.
  - |ΔVWC| > 0,15 trong một bước thời gian → `SPIKE`.
  - PWP ngoài [−20; 50] kPa → `RANGE`.
  - Chuỗi phẳng tuyệt đối ≥ 24 giờ → `FLATLINE`.
  - Điện áp thấp (< 11,5 V) → `LOW_BATT`.
  - Mưa giả → `MAINTENANCE_TIP`.
  Không nội suy. Điểm bị gắn cờ loại trừ đặt NaN trong bản "sạch", vẫn giữ trong bản
  "thô kèm cờ".
- **Kiểm tra bù khí áp (D2)**: với file có `atmos_pressure_kPa`, tương quan Pearson giữa
  `Lvl` và khí áp trong các giai đoạn khô (mưa 72 giờ trước = 0). |r| > 0,5 → `BARO_SUSPECT`
  cho cả đợt triển khai.

## 2. Đầu ra (nguyên văn mục 4)

`results/pwp1_0/`: `pwp1_0_long.parquet`, `pwp1_0_data_card.md`, `pwp1_0_pairs.csv`,
`pwp1_0_coverage.png` (chỉ độ phủ), `pwp1_0_gate_result.json`, `pwp1_0_environment.json`,
`pwp1_0_report.md` (≤ 2 trang, chép sang `reports/`), `pwp1_0_input_hashes.csv`,
`pwp1_0_deviations.md`.

Gate `status`:
- PASS: D2 có ≥ 5 trạm có cặp piezometer đạt G0 (tính cả "có điều kiện") **và** tổng mọi bộ
  có ≥ 3 cặp `episode_eligible`.
- PARTIAL: chỉ đạt một trong hai điều kiện, hoặc chỉ D3 hay D4 có cặp đạt.
- FAIL: không bộ nào có cặp đạt.

## 3. Chi tiết vận hành chốt trước khi chạy

Những điểm đề bài để ngỏ, chốt ở đây trước khi đọc dữ liệu:

1. **Trạm và đợt triển khai (D2).** Tên trạm = phần tên file trước `_MM_YYYY_to_`, bỏ khoảng
   trắng thừa. Khoảng thời gian lấy từ `TIMESTAMP`, không từ tên file. Hai file cùng trạm thuộc
   cùng đợt triển khai khi tập cột cảm biến (wc*, suction*, cột mực nước) trùng nhau đúng tên;
   các cột phụ (air_temp, khí áp, piezTemp, BattV_Min) không tính. Đợt đánh số `dep01`, `dep02`,
   … theo thời điểm bắt đầu. Dòng trùng (trạm, timestamp) bị loại, giữ dòng của file bắt đầu
   sớm hơn (hoà thì theo tên file); đếm số dòng bị loại và số dòng bị loại có giá trị khác dòng
   được giữ, theo từng file.
2. **Múi giờ D2.** Với mỗi file có `air_temp`, lấy trung bình `air_temp` (chỉ giá trị trong
   [−10; 45] °C) theo giờ trong ngày như ghi trong file, tìm giờ cực đại. Trung vị giờ cực đại
   các file trong [13; 17] → AST, UTC = giờ ghi + 4 h; trong [17; 21] → đã là UTC; ngoài ra →
   không kết luận, giữ nguyên và gắn `tz_undetermined` trong data card. Áp một kết luận cho mọi
   file D2 (cùng hệ logger, cùng nhóm vận hành).
3. **Cột mực nước D2.** Piezometer 1: `lvltempcorr` hoặc `waterLevelTempCorr` nếu có, nếu không
   thì `Lvl`/`waterLevel`. Piezometer 2: `lvl2tempcorr` nếu có, nếu không thì `Lvl2`/`lvl2`.
   Đổi m nước → kPa: × 9,81. Ghi cột đã chọn.
4. **Độ sâu suction D2.** Lấy từ tên cột (`suction1_20cm`, `suction72cm`, `suction100`). Cột
   `suction` không số → độ sâu không rõ, không ghép. Cặp sức hút ghép mỗi cột suction với cột
   wc có độ sâu gần nhất trong cùng đợt; Δz ghi thực tế, điều kiện G0 (1) vẫn áp dụng.
5. **VWC sâu nhất (D2).** Cột wc có độ sâu lớn nhất trong đợt mà có ít nhất một giá trị hợp
   lệ sau QC; nếu cột sâu nhất không có giá trị hợp lệ nào thì lấy cột kế tiếp và ghi lại.
6. **Cờ.** Cờ loại trừ (→ NaN ở bản sạch): `RANGE`, `SPIKE`, `FLATLINE`, `LOW_BATT`,
   `MAINTENANCE_TIP`, `FREEZE`. Cờ thông tin (không đặt NaN): `NEAR_LIMIT` (suction D2 trong
   (−5; 0] kPa), `AT_LIMIT` (mp Sitka ≥ −9,05 kPa), `BARO_SUSPECT`.
   - `RANGE` suction: ngoài [−100 000; 0] kPa (dải Teros 21). Khí áp: chỉ dùng giá trị trong
     [80; 110] kPa cho phép kiểm tra khí áp.
   - `SPIKE`: so với mẫu liền trước khi khoảng cách đúng một bước danh định; cờ đặt ở mẫu sau.
   - `FLATLINE`: áp cho vwc, pwp, suction (không cho mưa, pin, nhiệt độ). Một chuỗi các mẫu
     hợp lệ liên tiếp có giá trị bằng nhau tuyệt đối, kéo dài (cuối − đầu) ≥ 24 h; NaN cắt chuỗi.
   - `LOW_BATT`: `BattV_Min` (D2) hoặc `battery_V` (D4) < 11,5 V, áp cho mọi biến tại timestamp đó.
   - `MAINTENANCE_TIP` (D4): mưa từ 29/10/2020 00:00 UTC đến 30/10/2020 09:00 UTC và từ
     01/3/2023 00:00 UTC đến 02/3/2023 09:00 UTC (phủ cả ngày UTC và ngày địa phương Alaska).
   - `FREEZE` (D4): `airTemp_degC` < 0 hoặc bất kỳ nhiệt độ đất nào ≤ 0 °C, áp cho vwc, pwp,
     suction tại timestamp đó.
   - D3 không có pin hay nhiệt độ: chỉ RANGE, SPIKE, FLATLINE.
7. **Baseline.** Trung vị trượt 30 ngày **căn giữa** (time-based) của chuỗi PWP sạch, tính
   riêng cho từng đợt triển khai và từng cột; cần ít nhất số mẫu của 1 ngày trong cửa sổ.
8. **Đợt.** Chuỗi liên tiếp các mẫu sạch vượt ngưỡng, không có mẫu NaN hay khoảng trống lớn hơn
   một bước ở giữa; thời lượng = số mẫu × bước; giữ đợt ≥ 30 phút (D2, D4) hoặc ≥ 1 h (D3); sau
   đó gộp các đợt có (đầu đợt sau − cuối đợt trước) < 6 h. Đếm trên toàn chuỗi PWP sạch của đợt
   triển khai. `n_pos_episodes` = theo baseline; thêm `n_pos_episodes_abs` = theo giá trị tuyệt đối.
9. **Ngày hợp lệ đồng thời.** Một ngày UTC được tính khi ≥ 80% số mẫu danh định của ngày đó
   (288 với bước 5 phút, 24 với 1 h) có VWC, áp lực và mưa đều hợp lệ (bản sạch) tại cùng
   timestamp.
10. **Điều kiện mưa.** "Có mưa đo tại trạm" = cột mưa tồn tại và có ít nhất một giá trị hợp lệ
    trong đợt triển khai.
11. **frac_suction_in_range.** Tính trên các timestamp mà VWC, suction và mưa cùng hợp lệ.
12. **Cặp D3.** Mọi tổ hợp VWC × porePressure trong cùng hố (9 cặp/hố), ghi Δz; G0 (1) loại cặp
    > 30 cm. D3 giữ bước 1 h. Kiểm tra mưa giống nhau ở mọi hố (so sánh NaN-aware).
13. **Cặp D4.** SP1: vwc 25, 50 × pwp 55; SP2: vwc 20, 40 × pwp 60. Mưa, pin, nhiệt độ khí là
    của trạm, gán cho cả SP1 và SP2. `mp_sp1_25cm` ghi vào bảng dài là `suction`, gắn
    `AT_LIMIT`, không ghép cặp. Độ sâu SP2 theo tên cột (20 cm), mâu thuẫn với readme (25 cm)
    ghi vào data card.
14. **Khoảng trống.** Phát hiện bằng hiệu timestamp liên tiếp > 1 ngày (dòng bị bỏ), và chuỗi NaN
    > 1 ngày theo biến.
15. **Gate PARTIAL/FAIL.** FAIL khi không có cặp nào (mọi bộ, mọi loại) có `g0_pass` ∈
    {yes, conditional}. PASS khi đạt cả hai điều kiện. Mọi trường hợp còn lại là PARTIAL.
16. **Bảng dài.** Thêm cột `column` (tên cột gốc) để phân biệt hai piezometer ở cùng độ sâu NaN,
    và cột `value_clean`; biến `atmos_pressure` (kPa) được giữ cho PA-1. `piezTemp`/`soilTemp`
    → `soil_temp`. Bước gốc, chưa đưa về 10 phút.
