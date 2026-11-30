# pwp3_4 deviations

Plan: `experiments/pwp/pwp3_4/pwp3_4_plan.md`, commit `1c18f70`, cùng bổ sung A1 ở commit `d6de7d8`.

**D0–D5 được viết trước khi tính bất kỳ RMSE nào.** Lúc đó mới chạy bước `check`: kiểm dấu, đếm dấu thời gian lặp và tính bảng G0 (`results/pwp3_4/pwp3_4_pairs_g0.csv`). Mục nào viết sau khi đã có số thì được đánh dấu **[sau RMSE]**.

## D0. Tải tay
- ScienceBase chặn tải tự động (403), nên Quynh tải tay ngày 20/11/2026 (pwp3_3).
- SHA256 của file chính khớp với manifest của pwp3_3.

## D1. Dấu của mục tiêu (plan A1)
- **Vấn đề:** plan mục 2 đọc tiêu đề "soil suction [kPa]" là lực hút dương và chốt quy tắc mục tiêu = −giá trị.
- **Phép kiểm chốt trước đã DỪNG lần chạy:** ở cả 12 cột, tỉ lệ giá trị hợp lệ nhỏ hơn 0 là 1,0.
- **Quyết định của Quynh:** dùng giá trị như đã ghi, tức đã là áp lực âm theo kPa. Bổ sung A1 được commit trước khi tính G0 hay RMSE.
- **Nguyên nhân:** lỗi đọc tiêu đề trong plan. Decagon MPS-1 xuất thế nước dưới dạng số âm.

## D2. Thời gian
- **59 dấu thời gian lặp** sau khi đổi PST → UTC (+8 h) và làm tròn 15 phút. Giữ bản đầu tiên, theo plan.
- **Chưa kiểm** liệu logger có áp giờ mùa hè hay không. Tiêu đề ghi PST, nên plan dùng UTC−8 cố định. Nếu logger thực ra theo giờ địa phương có giờ mùa hè, thời gian bị lệch 1 giờ trong mùa hè. Với B1, vốn không dùng mưa và chỉ dùng VWC đồng thời, lệch này không ảnh hưởng tới việc ghép VWC với mục tiêu, vì hai cột cùng dòng.
- **File không có ô NaN.** Mọi cột đều có 148 361 giá trị sau khi bỏ bản lặp. Khoảng trống chỉ là những dòng bị thiếu, nên trên lưới đều chúng trở thành NaN.

## D3. Giá trị khô ngoài dải MPS-1
- QC [−500; −9] kPa (plan mục 2) loại phần lớn giá trị ở **phía khô**, dưới −500 kPa, chứ không phải ở đầu ướt. Đầu ướt (trên −9 kPa) chỉ có 11 giá trị ở S1 và 549 giá trị ở S5.
- **Số giá trị dưới −500 kPa:**
  - S1: 75 825;
  - S5: 101 529;
  - S6: 94 860;
  - S9: 108 511;
  - S10: 121 238;
  - S11: 37 161;
  - S12: 102 474;
  - S3: 153; S7: 270;
  - S2, S4, S8: 0.
- **Hệ quả:** những giai đoạn khô nhất bị gán NaN và ra khỏi tập ô; nếu giữ lại, chúng đã bị cắt về −100. Tỉ lệ ô bị cắt ở −100 vì vậy chỉ đếm những giá trị trong khoảng [−500; −100). Làm đúng plan; không đổi.
- **Cả 12 cặp đạt G0:**
  - 264–1 103 ngày cùng hợp lệ;
  - 222–318 ngày mục tiêu trong [−100; −9].

## D4. Mưa (D-a của plan)
Mảng mưa đặt là 0 mm, chỉ để bỏ điều kiện mưa của mặt nạ A2. B1 không dùng mưa.

## D5. Code
- `run_pwp3_4.py` gọi nguyên `score`, `b1_on_d2` và `days_ok` của pwp3_2.
- Vì vậy quy tắc loại "dưới 90 + 30 ngày" của pwp3_2 vẫn áp dụng. Quy tắc này thừa, vì G0 đã đòi ≥ 120 ngày.

## D6. Ghi chú sau khi có số [sau RMSE]
Không sửa code và không đổi giao thức sau khi có RMSE. Mục này chỉ ghi những điểm cần biết khi đọc số.
- **R(14,3,60) trùng với R(7,3,60):** cả hai cho 20,16 kPa. Tập ô bắt đầu từ ngày 0 + 90 ngày, và từ cửa sổ quay lại đầu tiên (ngày 60) trở đi hai giao thức dùng cùng offset. Ở pwp3_2 cũng vậy (12,99 kPa). Đây không phải lỗi.
- **B1-R(7,3,60) có RMSE thấp hơn oracle của B1 ở 7/12 chuỗi**, ví dụ S2: 17,24 so với 21,32. Oracle là một offset hằng duy nhất cho cả chuỗi, còn B1-R thay offset mỗi 60 ngày, nên kết quả này không mâu thuẫn. Đây không phải lỗi.
- **Δ gộp bị chi phối bởi năm chuỗi dài:** S2, S3, S4, S7 và S8. Mỗi chuỗi có khoảng 134 000 ô và Δ_i nằm trong khoảng −19,7 đến −27,1 kPa. Các chuỗi có nhiều giá trị dưới −500 kPa (D3) thì có ít ô, nhiều cửa sổ quay lại trống (22–29 trên 35), và Δ_i nhỏ hoặc dương: S9 +7,60; S10 +4,00.
- **Mọi ngày 0 đều là 17/11/2010**, tức dòng đầu của file, giữa mùa mưa. Cửa sổ 14 ngày có đủ 336 giờ ở 10/12 chuỗi. Ngược với Mukilteo (D6 của pwp3_2): ở đây đối thủ W-fix(14) không bị yếu đi vì mùa lắp đặt.
