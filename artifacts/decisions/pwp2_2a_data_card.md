# pwp2_2a: data card, USGS Portland West Hills 2006–2017 (doi 10.5066/F7KK98XK)

`THIRD_PARTY_SENSOR`. Chỉ metadata và thống kê một biến; chưa có phép tính nào dùng VWC và sức hút cùng lúc. A1/A2 commit
`66211de`, chạy ở commit `032b23c`. **G0: `PASS_TEMPORAL`.** 47 cặp đạt G0 (16 tensiometer, 31 MPS) trên 11 cảm biến
sức hút; 1 đơn vị độc lập (D1); 7 năm thủy văn đạt điều kiện A2 (WY2011–WY2017).

**File.**
- Dùng `20061106_20170123.csv`: 357 959 dòng, 47 cột, 128 MB.
- Metadata `.xml` mô tả file này dưới tên cũ `20061106_20151014.csv`, và ghi "collected between November 06, 2007 and
  October 14, 2015". Dữ liệu thật bắt đầu 2006-11-08 và kết thúc 2017-01-23.
- File sơ bộ `20060110_20070125.csv` (mưa, khí áp, 3 VWC, không có sức hút) chỉ được liệt kê.
- Header dùng latin-1 cho ký tự "³".

## 1. Loại cảm biến sức hút, dải đo, đơn vị

- **Tensiometer t1–t7:** "Tensiometer pore pressure measurement from sensor X (1-7), at depth Y in centimeters, in
  kilopascals (kPa)". Dải đo theo metadata là −100…10 kPa.
  - Dữ liệu nằm trong −100,0…+10,0; dấu âm là sức hút.
  - 4–41% số ô > 0 kPa, tức áp lực dương (t6 3,8%; t3 40,9%).
- **MPS mps1–6:** "Soil suction measurement from moisture potential sensor (mps) X". Dải đo theo metadata là −500…−9 kPa.
  - Hãng và model không được ghi.
  - Giá trị lớn nhất từ −9,2 đến −9,9 kPa. Không ô nào ≥ −9,0, nên đáy dải đo thực tế là khoảng −9,2 đến −10, không phải
    đúng −9.
  - 19–29% số ô < −100 kPa.
- Không có cảm biến tiêu tán nhiệt. Cả hai loại đã ở kPa nên không cần đổi đơn vị.

## 2. Độ sâu và vị trí

- VWC vwc1–10 ở 20, 30, 40, 50, 60, 70, 80, 90, 105 và 130 cm.
- Tensiometer: t1 73, t2 93, t3 156, t4 207, t5 86, t6 157, t7 213 cm.
- MPS: 20, 40, 60, 80, 100, 120 cm.
- Piezometer dây rung: vwp1–4 ở hố b1 (91–604 cm), vwp5–7 ở các hố b3, b4, b5.
- **Tài liệu không ghi hố hay khoảng cách** cho VWC, tensiometer và MPS. Theo A2, cả sườn là 1 đơn vị (D1). Readme chỉ
  nói "an automated monitoring system was installed in 2006".
- t4 và t7 không có VWC trong phạm vi 30 cm (Δz 77 và 83 cm), nên không có cặp. Cặp nhiều nhất là mps3 (7 VWC).

## 3. Mưa

- Hai gauge tại chỗ, `rg_1` và `rg_2`: "Amount of rainfall in millimeters collected since previous scan at rain gage (rg)
  X", mm mỗi 15 phút.
- Bậc nhỏ nhất 0,254 mm (gầu 0,01 inch).
- rg_1 dừng ngày 2014-01-29 (thiếu 38%); rg_2 có tới 2017-01-23 (thiếu 8,6%).
- Số đợt mưa theo định nghĩa pwp1: 229 (rg_1), 348 (rg_2).
- pwp2_2 phải chốt gauge nào được dùng (deviation, mục 5).

## 4. Thời gian

- Bước đo 15 phút. Timestamp là datenum MATLAB theo UTC: "decimal number originating at January 1, 0000 … universal time
  (UT)". Đã kiểm bằng ví dụ 732989.40625 = 2006-11-08 09:45 UTC.
- UTC nên không có đổi giờ mùa hè. Có 99,995% bước đúng 15 phút, 1 mốc trùng, 11 bước 60 phút (mất dữ liệu), 0 bước lùi.
- Khoảng có dữ liệu:
  - tensiometer từ 2006-11; t3 và t6 dừng 10/2013;
  - VWC từ 2007-12-14;
  - MPS từ 2009-12-17;
  - vwp b1 dừng 10/2011.
- Khoảng trống chung dài nhất: 236,9 ngày từ 2010-03-22.

## 5. Chất lượng một biến

- **Kẹt (≥ 24 h cùng giá trị):**
  - VWC kẹt nhiều: 107 (vwc10) tới 71 958 ô (vwc8, khoảng 750 ngày). Nhiều khả năng do độ phân giải thô hoặc VWC đứng yên lâu;
    cần xem xét khi chọn QC cho pwp2_2.
  - t4 có 1 692 ô kẹt, t3 143, t5 99. MPS không có ô kẹt.
- **Nhảy bậc:**
  - mps3 có 462 bước |Δ| > 20 kPa; t3 có 213, t2 98.
  - VWC có ≤ 4 bước > 0,15 m³/m³ mỗi cảm biến.
- **Giá trị lạ trong dải metadata:** VWC chạm 0,001–0,005 (vwc2, vwc5, vwc6, vwc8, vwc10) và 0,600 (vwc9, vwc10; p99 của
  vwc9 = 0,565).
- **Ngoài dải metadata:** vwp1 có 3 344 ô > 30 kPa; rg_2 có 1 ô > 27 mm.
- File không có cột cờ QC.

Chi tiết: `pwp2_2a_column_stats.csv`, `pwp2_2a_sensors.csv`, `pwp2_2a_pairs.csv`, `pwp2_2a_water_years.csv`,
`pwp2_2a_deviations.md`.
