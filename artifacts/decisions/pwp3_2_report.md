# pwp3_2: kiểm định nhánh hiệu chuẩn định kỳ (H4) trên Mukilteo

**Kết luận: `DESCRIPTIVE_ONLY`.** Chỉ 5 chuỗi đạt G0 (dưới ngưỡng 6), trên 2 đơn vị độc lập và 1 năm thủy văn. Vì vậy, theo mục D.1 của plan, không tính CI và không tuyên bố H4 đạt hay không đạt.

Mô tả: Δ gộp = RMSE(B1-R(7, 3, 60)) − RMSE(B1 W-fix(14)) = 12,99 − 26,25 = **−13,26 kPa**. Δ âm ở 4/5 chuỗi.

Đây là kết quả kiểm định **một lần nhìn**, trên một bộ dữ liệu nhỏ (USGS Mukilteo, 7/2015–8/2016, `THIRD_PARTY_SENSOR`). Đóng góp của bước này là một **quy trình đo** (cắm tensiometer định kỳ), không phải AI: nhánh AI đã dừng ở pwp3_1b (`SIM2REAL_STOPPED_SIM`). Đây là nguyên mẫu nghiên cứu, không có tuyên bố dự báo, cảnh báo hay triển khai.

Plan: `experiments/pwp/pwp3_2/pwp3_2_plan.md`. Mục D (bổ sung trước khi tải dữ liệu) được commit ở `34bb21b`, trước khi tải dữ liệu. Deviation ở `artifacts/decisions/pwp3_2_deviations.md` (D0–D6). Nguồn dữ liệu và SHA256 ở `artifacts/decisions/pwp3_2_data_manifest.md`.

## Dữ liệu và chuỗi

- **Đơn vị.** 2 điểm đo, cách nhau khoảng 0,6 km: sườn có thực vật (VH) và vết trượt (LS). OFR không ghi khoảng cách giữa các cụm, nên mỗi điểm là 1 đơn vị (D2).
- **Cặp.** "Cùng hố" được hiểu là cùng cụm đo (D1). Có 5 cặp VWC–tensiometer cách nhau ≤ 30 cm, và **cả 5 đều đạt G0**: 222–334 ngày đo đồng thời, 166–292 ngày mục tiêu trong [−100; 0]. Không chuỗi nào bị loại vì độ dài; mọi chuỗi dài 385–394 ngày.
- **Năm thủy văn.** Chỉ năm 2016 đạt điều kiện A2. Năm 2015 chỉ có tháng 7–9.

## RMSE gộp (kPa), 5 chuỗi, 112 388 ô

Tập ô = các ô chung, trừ các cửa sổ quay lại của R(7, 3, 60).

| phương pháp | RMSE | ngày cắm tensiometer (năm đầu / năm sau) | vai trò |
|---|---|---|---|
| B1 W-fix(14), đối thủ | 26,25 | 14 / 0 | H4 |
| **B1-R(7, 3, 60), chính** | **12,99** | 25 / 18 | H4 |
| B1-R(7, 3, 30) | 12,13 | 43 / 36 | chỉ báo cáo |
| B1-R(7, 3, 90) | 19,37 | 19 / 12 | chỉ báo cáo |
| B1-R(14, 3, 60) | 12,99 | 32 / 18 | chỉ báo cáo |
| B1 W-fix(2) / (7) | 24,21 / 25,49 | — | chỉ báo cáo |
| B0 W-fix(14) | 53,91 | — | chỉ báo cáo |
| B1 oracle | 10,87 | — | chỉ tham khảo |

Oracle tối ưu offset trước khi cắt về [−100; 0], nên không phải cận dưới thật khi mục tiêu gần 0 (D10.1 của pwp3_1b).

## Δ theo từng chuỗi (kPa)

| chuỗi | B1 W-fix(14) | B1-R(7, 3, 60) | Δ | giờ hợp lệ trong cửa sổ 14 ngày |
|---|---|---|---|---|
| LS3 (VWC 115 ↔ 134 cm) | 7,86 | 7,37 | −0,49 | 336 |
| LS4 (115 ↔ 139 cm) | 29,57 | 5,73 | −23,84 | 336 |
| VH2 (110 ↔ 122 cm) | 42,30 | 16,38 | −25,92 | 95,5 |
| VH3 (100 ↔ 122 cm) | 10,67 | 12,17 | +1,50 | 29,75 |
| VH4 (130 ↔ 122 cm) | 17,49 | 16,24 | −1,25 | 2,5 |

## Đọc kết quả và giới hạn

- **Không phải bằng chứng xác nhận.** 5 chuỗi trên 2 đơn vị không đủ để ước lượng độ bất định. Hai chuỗi chiếm gần hết Δ gộp: LS4 (−23,8) và VH2 (−25,9).
- **Mùa lắp đặt** (D6). Ngày 0 rơi vào tháng 7/2015, mùa khô. Ở VH, tensiometer ra khỏi dải đo chỉ vài ngày sau khi lắp, nên đối thủ "W-fix(14)" thực chất chỉ hiệu chuẩn trên 2,5–95,5 giờ. Một phần lợi thế của B1-R đến từ lịch lắp đặt và mùa này.
- **Chất lượng tensiometer.** Không có QC bằng tay cho các giai đoạn cavitation. LS3 có 41 % số giá trị ngoài dải đo (D3).
- **Tiêu đề CSV và OFR không khớp** về độ sâu của một số cảm biến (D1). Ở đây dùng tiêu đề CSV.
- **Hướng đi tiếp.** Cùng một quy trình đo cần được kiểm trên một bộ dữ liệu có ≥ 6 chuỗi và ≥ 3 đơn vị. Theo mục D.6, BALT1 vẫn được để dành và **chưa mở** trong bước này.
