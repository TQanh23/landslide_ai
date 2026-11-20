# pwp3_4 plan: lặp lại mô tả hiệu chuẩn định kỳ trên BALT1

Viết ngày 20/11/2026, sau commit `0c30e0b`, **trước khi đọc bất kỳ giá trị S1–S12 hay M1–M12 nào**. Cho tới lúc commit plan này, mới chỉ đọc tiêu đề cột, metadata XML, PDF nhật ký khoan, số dòng và dấu thời gian đầu/cuối (xem `artifacts/decisions/pwp3_3_data_manifest.md` và `pwp3_3_feasibility.md`).

Nhãn nguồn gốc là `THIRD_PARTY_SENSOR`. Đây là nguyên mẫu nghiên cứu: không có tuyên bố nào về dự báo, cảnh báo hay triển khai.

## 0. Phạm vi
- Bước này **không** kiểm định H4. BALT1 không đạt G-feas (pwp3_3: chỉ 1 đơn vị). Câu hỏi hẹp hơn: hướng của kết quả trên D2 (pwp3_1b, G-dev-R) và Mukilteo (pwp3_2, `DESCRIPTIVE_ONLY`) có lặp lại ở một sườn thứ ba, độc lập, không.
- **Không gộp** với Mukilteo hay D2. Không gọi kết quả là xác nhận H4.
- Không sửa code, kết quả hay báo cáo của pwp3_1b, pwp3_2 và pwp3_3.
- **Chỉ nhìn một lần.**

## 1. Câu hỏi và kết luận
- **Chuỗi:** 12 cặp Si ↔ Mi theo pwp3_3, Δz = 0. Dãy được giả định theo chỉ số: dãy = ⌈i/4⌉.
- **Δ_i** = RMSE_i(B1-R(7,3,60)) − RMSE_i(B1 W-fix(14)), tính trên tập ô của chuỗi i.
- **Thống kê chính:** n⁻ = số chuỗi đạt G0 (và không bị loại ở mục 3) có Δ_i < 0.
- **Thống kê phụ:** Δ gộp = RMSE(B1-R(7,3,60)) − RMSE(B1 W-fix(14)), tính trên mọi ô của mọi chuỗi đã dùng.
- **Kết luận** (n = số chuỗi đạt G0 và được dùng):
  - `REPLICATED_DIRECTION`: n ≥ 6, n⁻ ≥ ⌈2n/3⌉ **và** Δ gộp ≤ −2 kPa;
  - `NOT_REPLICATED`: n ≥ 6, nhưng không thỏa đồng thời hai điều kiện trên;
  - `INSUFFICIENT`: n < 6.
- **Không tính CI và không làm kiểm định có p-value.** Chỉ có 1 đơn vị, và 12 chuỗi phụ thuộc nhau: cùng sườn, cùng thời tiết, ba dãy chung một toạ độ gần đúng. Bootstrap theo chuỗi sẽ coi chúng là độc lập, nên CI sẽ hẹp sai.

## 2. Dữ liệu và QC (chốt trước)
- **File:** `data/raw/pwp3/BALT1/BALT1-nov2010-sep2016-soil-moisture-and-suction.csv`, SHA256 `4c5a23bc0c716c1d7e302e203aac53f8a64ba1e69f65ae28937af8f31aa5cf6e`. Đọc với `skiprows=2`, vì dòng 3 là tiêu đề cột.
- **Thời gian:**
  - Định dạng `%m/%d/%Y %H:%M`, giờ PST theo tiêu đề.
  - PST là UTC−8 cố định: cộng 8 giờ để ra UTC, không áp giờ mùa hè.
  - Làm tròn về 15 phút bằng `.dt.round("15min")` (D5 của pwp3_2), rồi đặt lên lưới 15 phút đều.
  - Dấu thời gian lặp: giữ bản đầu tiên, và báo số bản bị bỏ.
- **Dấu của mục tiêu:**
  - Tiêu đề ghi "S*i* soil suction [kPa]". Lực hút (suction), theo định nghĩa, là đại lượng dương: suction = −(thế nước, kPa). Vì vậy mục tiêu = **−(giá trị cột)**, tức áp lực âm, tính bằng kPa.
  - Kiểm sau commit plan, trước mọi RMSE: nếu quá nửa số giá trị thô hợp lệ (khác NaN) của một cột S nhỏ hơn 0, thì tiêu đề mâu thuẫn với dữ liệu, không xác định được dấu, và **DỪNG**. Không tự đổi quy tắc dấu.
- **VWC:** giá trị ngoài [0; 0,7] gán NaN.
- **MPS-1:** sau khi đổi dấu, giá trị ngoài [−500; −9] kPa gán NaN, vì cảm biến không đọc được đầu ướt trên khoảng −10 kPa.
  - Giới hạn cần ghi: mục tiêu bị kiểm duyệt ở đầu ướt. Những giai đoạn đất gần bão hoà biến thành NaN, nên không đo được RMSE ở vùng gần 0 kPa.
- **Phép cắt:**
  - Mục tiêu cắt về [−100; 0] như mọi bước pwp3. Sau QC, mục tiêu nằm trong [−100; −9].
  - Báo tỉ lệ ô (trong tập ô, mục 3) mà mục tiêu bị cắt ở −100 cho từng chuỗi. Đây là đặc trưng của BALT1 (đất khô hơn), không phải thay đổi giao thức.
- **Mưa (D-a, deviation chốt trước):**
  - Không có mưa cho 2010–2016. B1 không dùng mưa.
  - Mặt nạ A2 (`features.eval_mask`) đòi các đặc trưng mưa hợp lệ. Ở đây mảng mưa của `Series` đặt là 0 mm ở mọi bước, chỉ để bỏ điều kiện mưa của mặt nạ, như pwp2_2 đã làm với Portland. Không đặc trưng mưa nào được dùng.
  - Không dùng NoSim, A-K hay bất kỳ mô hình nào cần mưa.

## 3. Cách tính (giữ nguyên pwp3_2 D4 và pwp3_1b D5)
- **Mô hình:** B1 là A7 (`models.B1`), fit trên toàn bộ 53 chuỗi D2, đúng như pwp3_2 `b1_on_d2`. Offset hiệu chuẩn tại chỗ (`calib_K`). Cửa sổ trống thì offset lấy mức trung bình B0 của D2, như pwp3_2. B0 chỉ để báo cáo.
- **Ngày 0 của từng chuỗi** là bước đầu tiên có cả VWC lẫn mục tiêu hợp lệ (sau QC), theo `windows.day0_of`.
- **Tập ô:**
  - Mặt nạ A2 (mục 2), từ ngày 0 + 90 ngày, ở những bước có `series_S` hợp lệ.
  - Bỏ các cửa sổ quay lại của R(7,3,60): [ngày 0 + j·60 ngày; + 3 ngày), với j ≥ 1.
  - Chuỗi bị loại nếu dài dưới 90 + 30 ngày, hoặc tập ô dưới 30 ngày (30 × 96 bước).
- **Đối thủ:** B1 W-fix(14), hiệu chuẩn một lần trên [ngày 0; ngày 0 + 14 ngày).
- **Giao thức chính:** B1-R(7,3,60) (`ar.periodic`).
  - Khởi đầu từ B1 W-fix(7).
  - Từ cuối mỗi cửa sổ quay lại, offset được thay bằng ước lượng trên riêng cửa sổ đó.
- **Khoảng trống dữ liệu:**
  - Cửa sổ quay lại không có cặp (mục tiêu, B1) hợp lệ thì giữ offset trước đó, đúng như D5.
  - Báo số cửa sổ trống của từng chuỗi, tức tổng số cửa sổ trừ số cửa sổ đã dùng.
- **G0:** ≥ 120 ngày VWC và mục tiêu cùng hợp lệ, **và** ≥ 30 ngày mục tiêu trong [−100; −9] kPa.
  - Một ngày được tính khi ≥ 80 % số bước 15 phút của ngày đó thỏa điều kiện, như pwp3_2.
  - Không có điều kiện mưa (D-a).
- **Chỉ để báo cáo, không dùng cho kết luận:**
  - B1-R với R(7,3,30), R(7,3,90) và R(14,3,60);
  - B1 W-fix(2) và W-fix(7);
  - B0 W-fix(k);
  - oracle, kèm ghi chú về phép cắt theo D10.1 của pwp3_1b: oracle tối ưu trước khi cắt, nên có thể thua một cửa sổ k ngày sau khi cắt.
- **Mùa lắp đặt (phân tích phụ, chốt trước):**
  - Báo tháng của ngày 0 và số giờ hợp lệ trong cửa sổ 14 ngày của từng chuỗi, như D6 của pwp3_2.
  - **Không dời ngày 0.**
- **Code:** script mới `experiments/pwp/pwp3_4/run_pwp3_4.py` dùng lại các hàm của pwp3_2 (`score`, `b1_on_d2`, `days_ok`) và không sửa file nào của pwp3_2.

## 4. Cách viết kết quả (chốt trước)
- **`REPLICATED_DIRECTION`:** ĐATN được viết: "cùng chiều ở 3 bộ dữ liệu độc lập (D2, Mukilteo, BALT1); chưa xác nhận thống kê vì thiếu đơn vị độc lập."
- **`NOT_REPLICATED` hoặc `INSUFFICIENT`:** ghi đúng như vậy. Kết luận PWP giữ nguyên mức của pwp3_2.
- **Báo cáo** `pwp3_4_report.md`:
  - Câu đầu là kết luận.
  - Bảng từng chuỗi gồm: độ sâu, dãy (giả định), Δ_i, số giờ hợp lệ trong cửa sổ 14 ngày, tỉ lệ ô bị cắt ở −100, tháng của ngày 0, số cửa sổ trống.
  - Giới hạn: 1 đơn vị; đầu ướt bị kiểm duyệt; không có mưa; ghép dãy theo chỉ số; các chuỗi phụ thuộc nhau.

## 5. Không có vòng hai
Sau khi thấy số, không đổi giao thức, đối thủ, bộ lọc, QC, ngưỡng G0 hay ngưỡng kết luận.
- Lỗi code phát hiện được trước khi có RMSE thì sửa và ghi lại, như D5 của pwp3_2.
- Lỗi phát hiện sau khi có RMSE thì sửa, ghi cả số cũ lẫn số mới, và không đổi giao thức.
- Mọi điểm plan không ghi được đưa vào `artifacts/decisions/pwp3_4_deviations.md`. Điểm nào viết sau khi đã có số thì được đánh dấu.

## A1. Bổ sung về dấu của mục tiêu (20/11/2026, trước mọi G0 và RMSE)
- **Phép kiểm dấu ở mục 2 đã kích hoạt DỪNG.** Ở cả 12 cột S1–S12, tỉ lệ giá trị thô hợp lệ nhỏ hơn 0 là 1,0. Dữ liệu vì vậy đã theo quy ước áp lực âm (kPa), dù tiêu đề ghi "soil suction".
- **Đây là lỗi của plan, không phải của dữ liệu.** Plan đã đọc chữ "suction" là một đại lượng dương. Decagon MPS-1 xuất thế nước dưới dạng số âm.
- Ngoài tỉ lệ này, chưa có số nào được tính: chưa tính G0, chưa tính RMSE.
- **Quynh quyết định (20/11/2026):** mục tiêu = **giá trị cột như đã ghi**, không đổi dấu.
- **Phép kiểm thay thế:** DỪNG nếu quá nửa số giá trị thô hợp lệ của một cột S lớn hơn 0.
- **Không đổi gì khác:** QC [−500; −9] kPa áp trên giá trị như đã ghi; mọi phần còn lại của plan giữ nguyên.
