# pwp3_4 report: lặp lại mô tả hiệu chuẩn định kỳ trên BALT1

**Kết luận: `REPLICATED_DIRECTION`.** Trên BALT1, B1-R(7,3,60) có RMSE thấp hơn B1 W-fix(14) ở 10 trong 12 chuỗi (cần ≥ 8), và Δ gộp là −15,63 kPa (cần ≤ −2 kPa).

Theo câu chốt trước ở plan mục 4: **cùng chiều ở 3 bộ dữ liệu độc lập (D2, Mukilteo, BALT1); chưa xác nhận thống kê vì thiếu đơn vị độc lập.**

Đây **không** phải kiểm định H4: BALT1 chỉ có 1 đơn vị (pwp3_3). Kết quả không được gộp với D2 hay Mukilteo, và không có CI hay p-value. Nhãn nguồn gốc là `THIRD_PARTY_SENSOR`. Đây là nguyên mẫu nghiên cứu: không có tuyên bố nào về dự báo, cảnh báo hay triển khai.

## Quy trình
- **Plan:** `experiments/pwp/pwp3_4/pwp3_4_plan.md`, commit `1c18f70`, viết trước khi đọc số liệu.
- **Bổ sung A1** (`d6de7d8`, trước khi tính G0 và RMSE): dùng giá trị lực hút như đã ghi, vì dữ liệu đã theo quy ước áp lực âm. Phép kiểm dấu chốt trước đã dừng lần chạy đầu (D1).
- **Chạy đúng một lần.**
- **Mô hình:** B1 là A7, fit trên toàn bộ D2. QC MPS-1 [−500; −9] kPa; cắt mục tiêu về [−100; 0]. Mưa đặt 0 mm, chỉ để bỏ điều kiện mưa của mặt nạ (D-a).
- **Chuỗi:** cả 12 cặp đạt G0, không chuỗi nào bị loại. Có 1 001 148 ô 15 phút, từ 11/2010 đến 9/2016.

## Từng chuỗi
Δ_i = RMSE_i(B1-R(7,3,60)) − RMSE_i(B1 W-fix(14)), tính bằng kPa. Ngày 0 của mọi chuỗi là 17/11/2010 (tháng 11).

| chuỗi | độ sâu | dãy (giả định) | ô | B1 W-fix(14) | B1-R(7,3,60) | Δ_i | giờ hợp lệ trong cửa sổ 14 ngày | tỉ lệ ô cắt ở −100 | cửa sổ trống / tổng |
|---|---|---|---|---|---|---|---|---|---|
| S1–M1 | 0,2 m | 1 | 59 131 | 20,42 | 18,05 | −2,37 | 336 | 0,69 | 22 / 35 |
| S2–M2 | 0,4 m | 1 | 134 823 | 44,39 | 17,24 | −27,14 | 336 | 0,75 | 2 / 35 |
| S3–M3 | 0,6 m | 1 | 134 670 | 40,88 | 17,86 | −23,02 | 336 | 0,75 | 2 / 35 |
| S4–M4 | 0,8 m | 1 | 134 363 | 34,25 | 14,58 | −19,67 | 336 | 0,74 | 2 / 35 |
| S5–M5 | 0,2 m | 2 | 35 572 | 46,33 | 39,18 | −7,15 | 336 | 0,28 | 25 / 35 |
| S6–M6 | 0,4 m | 2 | 45 003 | 28,36 | 26,07 | −2,30 | 336 | 0,29 | 24 / 35 |
| S7–M7 | 0,6 m | 2 | 134 393 | 40,55 | 20,31 | −20,24 | 296,5 | 0,74 | 2 / 35 |
| S8–M8 | 0,8 m | 2 | 134 823 | 33,14 | 12,66 | −20,48 | 336 | 0,78 | 2 / 35 |
| S9–M9 | 0,2 m | 3 | 31 935 | 27,27 | 34,87 | **+7,60** | 336 | 0,24 | 26 / 35 |
| S10–M10 | 0,4 m | 3 | 19 759 | 27,17 | 31,17 | **+4,00** | 336 | 0,25 | 29 / 35 |
| S11–M11 | 0,6 m | 3 | 97 642 | 26,73 | 21,20 | −5,53 | 230,25 | 0,66 | 5 / 35 |
| S12–M12 | 0,8 m | 3 | 39 034 | 22,46 | 17,54 | −4,92 | 160,5 | 0,25 | 24 / 35 |

## Gộp (12 chuỗi, 1 001 148 ô)
| phương pháp | RMSE (kPa) | vai trò |
|---|---|---|
| B1 W-fix(14) | 35,79 | đối thủ |
| **B1-R(7,3,60)** | **20,16** | giao thức chính |
| B1-R(7,3,30) | 17,61 | chỉ báo cáo |
| B1-R(7,3,90) | 22,01 | chỉ báo cáo |
| B1-R(14,3,60) | 20,16 | chỉ báo cáo (trùng với giao thức chính, D6) |
| B1 W-fix(2) / (7) | 41,81 / 32,34 | chỉ báo cáo |
| B0 W-fix(14) | 50,12 | chỉ báo cáo |
| B1 oracle | 20,43 | chỉ tham khảo (phép cắt, D10.1) |

## Đọc kết quả
- **Δ gộp dồn vào năm chuỗi dài, gần như liên tục:** S2, S3, S4, S7 và S8, với Δ_i từ −19,7 đến −27,1 kPa. Các chuỗi có nhiều đoạn khô dưới −500 kPa (gán NaN) thì có nhiều cửa sổ quay lại trống, và Δ_i nhỏ hoặc dương: S9 và S10, ở dãy 3, độ sâu nông.
- **Thứ tự các giao thức giống D2 và Mukilteo:** R(7,3,30) < R(7,3,60) < R(7,3,90) < W-fix(14).
- **Ngày 0 rơi vào mùa mưa** và cửa sổ 14 ngày gần như đủ giờ, nên khác với Mukilteo (D6 của pwp3_2), đối thủ không bị yếu đi vì mùa lắp đặt.

## Giới hạn
- **1 đơn vị.** Ba dãy chung một toạ độ gần đúng, nên 12 chuỗi phụ thuộc nhau. n⁻/n không phải là 12 phép thử độc lập, và không có CI.
- **Đầu ướt bị kiểm duyệt.** MPS-1 không đọc được giá trị trên khoảng −10 kPa. Phía khô (dưới −500 kPa) còn bị loại nhiều hơn (D3).
- **Phép cắt chiếm phần lớn.** 24–78 % số ô có mục tiêu bị cắt ở −100 kPa. Cả hai phương pháp đều bị cắt như nhau, nhưng RMSE ở đây phần lớn phản ánh khoảng [−100; −9] kPa và việc dự đoán đúng thời điểm đất khô vượt −100.
- **Không có mưa** cho 2010–2016. Mặt nạ đã bỏ điều kiện mưa (D-a).
- **Ghép dãy theo chỉ số** cột (Si ↔ Mi); tiêu đề không ghi dãy.
- **Thời gian:** logger được giả định theo PST cố định; 59 dấu thời gian lặp bị bỏ (D2).

## Tài liệu
- Kết quả: `results/pwp3_4/` (pairs, series, metrics, gate, log), bản copy trong `artifacts/gates/pwp3_4_*`.
- Deviation: `artifacts/decisions/pwp3_4_deviations.md` (D0–D5 viết trước RMSE; D6 viết sau RMSE).
- Code: `experiments/pwp/pwp3_4/run_pwp3_4.py`.
