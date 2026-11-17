# pwp2_2: kế hoạch xác nhận, chốt từ pwp2_1 (trước khi tải bất kỳ bộ xác nhận nào)

Chốt ngày 17/11/2026 sau pwp2_1 (plan `775da48`, commit chạy `0539a33`; `artifacts/gates/pwp2_1_selection.json`).
Kế hoạch tổng: `experiments/pwp/pwp2_0/pwp2_0_plan.md`. Dữ liệu hiện trường `THIRD_PARTY_SENSOR`. Nguyên mẫu nghiên cứu;
không có tuyên bố dự báo hay cảnh báo sạt lở.

## A. Mục 7 của `pwp2_0_plan.md` (chép nguyên)


### pwp2_2a và pwp2_2: sức hút

**pwp2_2a, kiểm tra dữ liệu.** Quỳnh tải bộ đầu tiên trong danh sách. Kiểm theo kiểu PA-0: chỉ xem metadata và thống kê một biến, không phân tích chung VWC với sức hút.
- **Cổng G0:** VWC và sức hút cách nhau ≤ 30 cm theo chiều sâu, cùng hố; có mưa; mỗi chuỗi ≥ 120 ngày.
- Nếu bộ đầu không qua G0 thì thử bộ kế tiếp.

**pwp2_2, chạy một lần.**
- Phép chia chính: bỏ một chuỗi (hoặc một hố) ngay trong bộ mới. Hệ số góc của B1 học từ các chuỗi còn lại của bộ mới, vì E4 đã cho thấy chuyển giao giữa các bộ dữ liệu không được.
- Phép chia phụ, chỉ báo cáo: hệ số góc học từ D2.

Giả thuyết, xét trên phép chia chính:
- **H-A:** RMSE(quy trình đã chọn) < RMSE(W-fix 14), và cận trên CI 97,5% của hiệu nhỏ hơn 0.
- **H-B:** RMSE(quy trình đã chọn) ≤ 1,25 × RMSE(oracle B1-K).
- **H-C:** trung vị số ngày tensiometer ≤ 30.

Kết luận:
- `PROTOCOL_CONFIRMED` nếu cả ba đạt;
- `PROTOCOL_PARTIAL` nếu H-A đạt nhưng H-B hoặc H-C không đạt;
- `PROTOCOL_NOT_CONFIRMED` nếu H-A không đạt.

Nếu bộ mới có dưới 6 chuỗi đạt G0 thì chỉ báo cáo mô tả.

### pwp2_3: cờ mù trên áp lực dương

Dùng SF Bay 2022–23, kiểm theo kiểu PA-0 trước. Cổng: có ít nhất 1 cặp VWC–piezometer cách nhau ≤ 30 cm, có mưa, và có ≥ 3 đợt áp lực dương. θ_r và θ_s lấy từ phân vị 1% và 99% của VWC trên cả chuỗi. Đây là một ngoại lệ vì chuỗi quá ngắn, và phải ghi rõ trong báo cáo.

Giả thuyết:
- **H-D:** ≥ 80% số ô áp lực dương (> 0,5 kPa) rơi vào lúc cờ mù bật, với s_b đã chốt.
- **H-E:** cờ bật trước đỉnh áp lực ở ≥ 2/3 số đợt dương. Chỉ báo cáo, không tính thời gian dẫn trước.

Ghi rõ trong báo cáo: cờ mù chỉ nói "VWC không còn thông tin về áp lực", không phải cảnh báo sạt lở. Các vụ trượt trong bộ dữ liệu không có giờ, nên không đánh giá được thời điểm.

## B. Giá trị đã chốt (từ pwp2_1, khám phá trên D2/D3/D4)

- **Quy trình được chọn:** mô hình **B1** (hồi quy hiệu ứng cố định, A7), quy tắc cửa sổ **W-split(d = 0,03)**, dạng hiệu
  chuẩn **K**.
  - Cửa sổ 1 = [ngày 0, ngày 0 + 7 ngày).
  - Ở cuối mỗi ngày lịch j = 8…82 (thời điểm t_j = ngày 0 + j ngày), nếu |trung bình VWC trong [t_j − 24 h, t_j) − trung
    bình VWC của cửa sổ 1| ≥ 0,03 m³/m³ thì mở cửa sổ 2 = [t_j, t_j + 7 ngày). Lấy t_j đầu tiên thỏa điều kiện.
  - Nếu không có t_j nào (t_j < ngày 83) hoặc cửa sổ 1 không có VWC, chỉ dùng cửa sổ 1 và gắn cờ `no_revisit`.
  - Trung bình VWC dùng mọi ô VWC hợp lệ.
  - K: `u = ŷ + b`, với `b = mean(y − ŷ)` trên các ô của hợp hai cửa sổ có cả số đo lẫn dự đoán. Sau đó cắt miền theo A1
    ([−100; 0] kPa cho sức hút). Nếu cửa sổ không có ô nào, b = trung bình mục tiêu huấn luyện (offset rỗng của PA-2).
  - Số ngày tensiometer = tổng độ dài lịch các cửa sổ: 14 ngày, hoặc 7 ngày nếu `no_revisit`.
- **Ngưỡng cờ mù:** **s_b = 0,90**. Cờ bật khi S(t) ≥ 0,90, với S tính nhân quả như PA-2 (B.2): θ_r, θ_s là min/max mở
  rộng trong 14 ngày đầu chuỗi, sau đó là phân vị 1%/99% mở rộng; S = NaN khi θ_s − θ_r < 0,01. Riêng pwp2_3 dùng θ_r, θ_s
  theo mục 7 ở trên.
- **Ngày 0:** thời điểm của ô đầu tiên trong chuỗi có cả mục tiêu và VWC hợp lệ (deviation D2 của pwp2_1). Ngày lịch k =
  [ngày 0 + k·24 h, ngày 0 + (k+1)·24 h).
- **Tập ô đánh giá:** các ô thuộc mặt nạ A2 (mục tiêu hợp lệ, VWC hợp lệ, mọi đặc trưng mưa hợp lệ) nằm sau **ngày 0 + 90
  ngày**, và có dự đoán P1 (S hợp lệ). Mọi quy trình, W-fix(14) K và oracle B1-K đều chấm trên đúng tập ô này. Oracle B1-K
  = offset K ước lượng trên chính tập ô đánh giá.
- **Tiêu chí loại chuỗi:** chuỗi có dưới 30 ngày ô đánh giá (số ô = 30 × 24 / bước giờ; 4 320 ô ở bước 10 phút, 2 880 ô ở
  bước 15 phút, 720 ô ở bước 1 giờ) bị loại; ghi danh sách chuỗi bị loại.
- **CI:** bootstrap khối chuỗi hoặc hố theo phép chia chính, 1 000 lần rút, seed 17, ghép cặp. Hiệu được báo cáo là
  RMSE(quy trình đã chọn) − RMSE(W-fix 14 K).

## C. Ứng viên dữ liệu xác nhận (theo đúng thứ tự trong `pwp2_0_plan.md`)

Cho xác nhận sức hút, theo thứ tự ưu tiên:
1. USGS Portland West Hills, Oregon, 2006–2017, 15 phút (10.5066/F7KK98XK). Chuỗi dài nhiều mùa.
2. USGS BALT1, SF Bay, 2010–2016 (10.5066/F7M0449D).
3. USGS Mukilteo, Washington, 2015–2016 (10.5066/F7NZ85WX).

Cho xác nhận áp lực dương: USGS SF Bay bão 2022–23, BALT1–3 (10.5066/P13T8KQH). Bộ này có mưa, VWC và piezometer trong khoảng 4 tuần bão, với các vụ trượt quanh trạm. Nó quá ngắn để nghiên cứu cửa sổ hiệu chuẩn, nên chỉ dùng cho cờ mù.

Loại USGS Puerto Rico sau bão Maria (10.5066/P9548YK2), vì nó dùng cùng trạm Toro Negro và Utuado với D2 nên không độc lập. Các bộ đã chọn cho vai trò xác nhận thì không mở trong pwp2_1.

### Bổ sung A1 (17/11/2026): giả thuyết phụ H-P

**Nguồn gốc.** Ứng viên P1-K shrink(14,10) được tìm thấy trong pwp2_1 ở vai trò "chỉ báo cáo" (RMSE E2 27,4 kPa, SS 0,46), nằm ngoài danh sách chọn. Đây là lần nhìn thứ tư vào cùng 17 trạm D2, nên nó chỉ là giả thuyết. H-P được thêm sau khi thấy pwp2_1 và **trước khi** tải hay mở bất kỳ bộ xác nhận nào. Quyết định của Quỳnh ngày 17/11/2026.

**Mô hình P1-K shrink(14,10).**
- P1 = M6.1 với a = 0 (đường VG), giống PA-2: `least_squares(loss="linear", x_scale="jac", max_nfev=500)`, cùng cận và điểm khởi đầu, có offset b_i riêng cho từng chuỗi huấn luyện, và cắt miền [−100; 0] bên trong hàm phần dư.
- α và n được fit lại trên các chuỗi huấn luyện của từng fold trong bộ xác nhận (bỏ một chuỗi hoặc một hố). Không mang tham số từ D2 sang.
- Offset khi kiểm tra: b = w·b_cs + (1 − w)·b_tn, với w = n/(n + 10) và n = (p95 − p5 của VWC trong cửa sổ)/0,01. b_cs = mean(y − ŷ) trong W-fix(14) tính từ ngày 0. b_tn = trung vị, trên các chuỗi huấn luyện của fold, của mean(y − ŷ) trên toàn chuỗi; chuỗi không có ô hợp lệ không tính vào trung vị (bài học từ deviation D3 của pwp2_1).
- Ngày 0, tập ô đánh giá (sau ngày 0 + 90 ngày, mặt nạ A2) và tiêu chí loại chuỗi giống hệt kết quả chính.

**H-P:** RMSE(P1-K shrink(14,10)) < RMSE(B1 · W-fix(14) · K) trên phép chia chính, và cận trên CI 97,5% của hiệu ghép cặp nhỏ hơn 0.

**Báo cáo thêm, không xét:** hiệu P1-K shrink(14,10) − B1 · W-split(0,03) · K (quy trình chính).

**Kết luận phụ:** `P1_SHRINK_CONFIRMED` nếu H-P đạt, ngược lại `P1_SHRINK_NOT_CONFIRMED`. H-P không thay đổi kết luận chính (`PROTOCOL_*`) và không thay quy trình đã chọn. Nếu bộ xác nhận có dưới 6 chuỗi đạt G0 thì H-P cũng chỉ được báo cáo mô tả.

### Bổ sung A2 (17/11/2026): bộ xác nhận chỉ có một sườn dốc

**Nguồn gốc.** Metadata và readme của Portland West Hills (chỉ phần mô tả cột, chưa đọc giá trị nào) cho thấy toàn bộ cảm biến nằm trên một sườn dốc: tensiometer t1–t7 ở 73–213 cm, VWC ở 20–130 cm, MPS ở 20–120 cm, cùng 2 rain gauge. Nếu tính cả sườn là 1 đơn vị thì cổng "≥ 3 đơn vị độc lập" không bao giờ đạt, và các bộ dự phòng (BALT1: 1 trạm; Mukilteo: 2 trạm) cũng vậy. A2 được thêm trước khi mở giá trị dữ liệu.

**Thay đổi.**
- **Đơn vị độc lập** = hố hoặc cụm cảm biến mà tài liệu ghi là cách nhau ≥ 10 m. Nếu tài liệu không nói gì thì cả sườn là 1 đơn vị.
- **Phép chia** giữ nguyên: bỏ một chuỗi. Khi bỏ chuỗi i, loại khỏi tập huấn luyện mọi chuỗi dùng chung cảm biến VWC hoặc cảm biến sức hút với chuỗi i, để tránh rò rỉ qua cảm biến dùng chung.
- **Nhánh thời gian.** Nếu có ≥ 6 chuỗi đạt G0 nhưng < 3 đơn vị độc lập, CI tính bằng bootstrap khối theo **năm thủy văn** (1/10 → 30/9), thay cho khối trạm. Điều kiện: ≥ 4 năm thủy văn mà ít nhất một nửa số chuỗi G0 có ≥ 90 ngày cùng có mặt VWC và sức hút trong tập ô đánh giá. Kết quả khi đó kiểm tra **khả năng tổng quát theo thời gian ở một sườn**, không phải chuyển giao giữa các vị trí. Báo cáo phải ghi rõ điều này cạnh mọi kết luận H-A, H-B, H-C và H-P.
- **Cả hai loại cảm biến sức hút đều hợp lệ:** tensiometer (t) và MPS. Mục tiêu cắt vào [−100; 0] như A1. Giá trị MPS ở đáy dải đo (−9 kPa) giữ nguyên, không coi là thiếu. Báo cáo thêm kết quả theo từng loại cảm biến, nhưng không xét giả thuyết riêng cho từng loại.
