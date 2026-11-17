# pwp2_0: kế hoạch tổng, thiết kế hiệu chuẩn cho cảm biến sức hút ảo từ VWC (không có thực nghiệm)

Bản 17/11/2026, thay bản 16/11. **Giả định: không có thí nghiệm hộp đất hay phần cứng nào.** Mọi bước chỉ dùng dữ liệu công bố và mô phỏng. Kế thừa nhánh A (pwp1_0 → pwp1_3).

Nhãn nguồn dữ liệu:
- dữ liệu hiện trường là `THIRD_PARTY_SENSOR`;
- dữ liệu HYDRUS là `SIMULATED_SENSOR`;
- không trộn hai loại mà không gắn nhãn.

Đây là nguyên mẫu nghiên cứu, không phải hệ thống cảnh báo; không có tuyên bố dự báo sạt lở.

**Vị trí trong ĐATN.** Mặc định, hướng này nằm ở mục "hướng phát triển". Chỉ bắt đầu khi qua cổng G-start ở mục 8. Không chạy song song với dashboard.

## 1. Vì sao đổi trục

Nhánh A đã thử đổi mô hình và không thu được gì. Ở E2 (D2, bỏ một trạm, C = 14), hồi quy tuyến tính B1 đạt 31,6 kPa, thắng VG (39,1), GBR (40,1) và LSTM (42,5). PA-3 đổi dạng hiệu chuẩn (offset kPa, offset pF, dịch S) cũng không giúp gì.

Chỗ còn dư địa là **cửa sổ hiệu chuẩn**. Khi tham số hiệu chuẩn được ước lượng trên toàn đoạn kiểm tra (oracle), RMSE giảm xuống 22,2 kPa với B1 và 20,8 kPa với P1-S. Nguyên nhân là ở 31/53 chuỗi, biên độ VWC trong 14 ngày đầu chưa tới 0,05, nên cửa sổ không đại diện cho trạng thái của đoạn kiểm tra.

## 2. Câu hỏi nghiên cứu

- **Q1.** Sai số của cảm biến sức hút ảo thay đổi thế nào theo độ dài và nội dung của cửa sổ hiệu chuẩn? Kết quả là đường cong RMSE theo số ngày cắm tensiometer.
- **Q2.** Quy tắc dừng thích nghi ("hiệu chuẩn tới khi cửa sổ đủ thông tin") có đạt cùng sai số với ít ngày tensiometer hơn cửa sổ cố định không?
- **Q3.** Co offset về giá trị tiên nghiệm học từ các trạm khác có giảm sai số khi cửa sổ nghèo thông tin không?
- **Q4.** Cờ "mù" (VWC gần bão hòa) có tách được các ô mà cảm biến ảo sai lớn không? Nó có bao được các lúc áp lực dương không?
- **Q5 (cơ chế, mô phỏng).** Trong điều kiện biết sự thật, khoảng cách tới oracle đến từ đâu? Ba nguồn cần tách: trễ thủy lực (hysteresis), sai số cảm biến, và cửa sổ không phủ dải trạng thái.

Kết quả mong muốn là một **quy trình lắp đặt**, dạng: "để tensiometer tới khi đạt điều kiện X; sai số kỳ vọng Y kPa; khi cờ mù bật thì không dùng PWP ảo, chỉ dựa vào mưa".

## 3. Vai trò dữ liệu (tách cứng)

| vai trò | dữ liệu | được làm gì |
|---|---|---|
| **Phát triển** | D2 Puerto Rico 2021–2025 (17 trạm, 53 chuỗi), D3 Oregon (8 hố), D4 Sitka | thiết kế và chọn quy tắc. Các bộ này đã bị nhìn ở PA-2/PA-3, nên mọi kết quả ở đây là khám phá |
| **Mô phỏng** | HYDRUS-1D dùng lại thiết lập m14_1/m14_2, cộng lớp cảm biến | giải thích cơ chế (Q5) khi biết sự thật; **không** dùng để xác nhận |
| **Xác nhận sức hút** | một bộ hiện trường chưa ai trong nhóm mở, có VWC và sức hút cùng độ sâu | chạy đúng một lần với quy trình đã chốt (Q1–Q3) |
| **Xác nhận áp lực dương** | một bộ chưa mở, có VWC và piezometer trong các đợt mưa lớn | kiểm tra cờ mù (Q4), chạy một lần |

Ứng viên lấy từ danh sách ngày 5/11 (`/mnt/project-files/research/datasets_do_am_ap_luc_nuoc_lo_rong_2026-11-05.md`). Theo trang giới thiệu, các bộ này có đủ biến, nhưng chưa ai kiểm độ sâu.

Cho xác nhận sức hút, theo thứ tự ưu tiên:
1. USGS Portland West Hills, Oregon, 2006–2017, 15 phút (10.5066/F7KK98XK). Chuỗi dài nhiều mùa.
2. USGS BALT1, SF Bay, 2010–2016 (10.5066/F7M0449D).
3. USGS Mukilteo, Washington, 2015–2016 (10.5066/F7NZ85WX).

Cho xác nhận áp lực dương: USGS SF Bay bão 2022–23, BALT1–3 (10.5066/P13T8KQH). Bộ này có mưa, VWC và piezometer trong khoảng 4 tuần bão, với các vụ trượt quanh trạm. Nó quá ngắn để nghiên cứu cửa sổ hiệu chuẩn, nên chỉ dùng cho cờ mù.

Loại USGS Puerto Rico sau bão Maria (10.5066/P9548YK2), vì nó dùng cùng trạm Toro Negro và Utuado với D2 nên không độc lập. Các bộ đã chọn cho vai trò xác nhận thì không mở trong pwp2_1.

## 4. Không gian thiết kế (pwp2_1, trên dữ liệu phát triển)

**Mô hình:** giữ nguyên từ PA-2: B0, B1 (hiệu ứng cố định, A7) và P1 (VG, a = 0). Không thêm kiến trúc mới.

**Hiệu chuẩn:**
- K: offset kPa, như PA-2.
- K2: offset kèm hệ số khuếch đại. Chỉ dùng khi biên độ VWC trong cửa sổ ≥ 0,05; nếu không thì rơi về K.
- Với P1 thêm S (dịch độ bão hòa), như PA-3.

**Quy tắc cửa sổ.** Mọi quy tắc đều nhân quả: chỉ dùng VWC, mưa và tensiometer tới thời điểm quyết định.

| mã | quy tắc | tham số thử |
|---|---|---|
| W-fix | C ngày đầu | C ∈ {3, 7, 14, 30, 60, 90} |
| W-range | kéo dài tới khi biên độ VWC (p95 − p5) trong cửa sổ ≥ r, trần 90 ngày | r ∈ {0,03; 0,05; 0,08} |
| W-event | kéo dài tới khi cửa sổ chứa k đợt mưa ≥ 10 mm, mỗi đợt có ≥ 48 h khô sau đó, trần 90 ngày | k ∈ {1, 2, 3} |
| W-split | 7 ngày lúc lắp, cộng 7 ngày ở một lần quay lại. Lần quay lại được kích hoạt khi trung bình VWC 24 h lệch khỏi trung bình cửa sổ đầu ≥ d | d ∈ {0,03; 0,05} |
| shrink | b = w·b_cửa sổ + (1 − w)·b_tiên nghiệm, với w = n/(n + κ) và n = biên độ VWC chia 0,01; b_tiên nghiệm là trung vị offset của các trạm huấn luyện | κ ∈ {1, 3, 10}, áp lên W-fix(7) và W-fix(14) |

**Đánh giá công bằng.**
- Mọi quy tắc được chấm trên **cùng một tập ô**: các ô sau ngày 90 (trần chung) của mỗi chuỗi, trong mặt nạ A2.
- Chuỗi có dưới 30 ngày ô hợp lệ sau ngày 90 bị loại; ghi số chuỗi bị loại.
- Mỗi quy tắc báo cáo RMSE và **số ngày tensiometer** (trung vị và p90 theo chuỗi), với oracle làm cận dưới.

**Cờ mù (Q4).** Bật cờ khi S(t) ≥ s_b, với s_b ∈ {0,90; 0,95; 0,98}. Báo cáo bốn số:
- tỉ lệ thời gian cờ bật;
- RMSE khi cờ bật và khi cờ tắt;
- phần trăm sai số lớn (> 20 kPa) rơi vào lúc cờ bật;
- phần trăm ô áp lực dương (> 0,5 kPa) rơi vào lúc cờ bật, tính trên D3 SP7, D4 Sitka và các cột piezometer D2 có cờ khí áp OK.

Khi cờ bật, hệ thống chỉ dựa vào mưa (WSR ở m15_2).

## 5. Mô phỏng HYDRUS (pwp2_1s, giải thích cơ chế)

**Vì sao cần.** Khi không có thực nghiệm, mô phỏng là nơi duy nhất biết sự thật. Ở đó có thể bật hoặc tắt từng nguồn sai số để xem nguồn nào tạo ra khoảng cách tới oracle.

**Thiết lập:**
- Dùng lại cột đất HYDRUS-1D của m14_1/m14_2 và mưa GPM của các vị trí đã dùng.
- Lưới: 3 loại đất (lấy từ dải tham số đã dùng ở m14_x) × 2 vị trí mưa × 2 độ sâu (30 và 60 cm). Mỗi chuỗi ≥ 2 năm.

**Lớp cảm biến, mỗi thành phần bật hoặc tắt độc lập:**
- **H (trễ thủy lực):** bật hysteresis trong HYDRUS nếu wrapper hỗ trợ. Nếu không, dùng hai đường VG khô và ướt (α_ướt = 2·α_khô), chọn theo dấu của dh/dt, và ghi rõ đây là xấp xỉ.
- **N (nhiễu VWC):** nhiễu đo từ Pukrongta TRAIN (như simulator_v1).
- **G (sai số hiệu chuẩn VWC):** offset ±0,03 m³/m³ và hệ số khuếch đại 0,9–1,1, rút một lần cho mỗi chuỗi.
- **T (tensiometer):** nhiễu ±0,5 kPa, dải đo [−85; 0] kPa.

**Bốn cấu hình:**
1. không bật gì (kiểm tra code: B1-K oracle phải gần 0 trên dải ẩm);
2. chỉ bật T;
3. bật T, N và G;
4. bật T, N, G và H.

Mọi quy tắc cửa sổ ở mục 4 được chạy trên cả bốn cấu hình.

**Câu hỏi mô phỏng trả lời:** khi chỉ bật G, quy tắc thích nghi có đóng được khoảng cách tới oracle không? Khi bật thêm H, khoảng cách còn lại bao nhiêu? Nếu khoảng cách chủ yếu đến từ H thì không quy tắc cửa sổ nào sửa được. Đó cũng là một giới hạn cần ghi.

**Chặn vòng tròn:**
- HYDRUS dùng chính đường VG, nên P1 đúng theo cách dựng ở cấu hình 1–3. Kết quả P1 trên mô phỏng chỉ báo cáo ở cấu hình 4, có ghi chú "lợi thế do cách dựng".
- Mô phỏng không tham gia chọn quy trình (mục 6) và không là bằng chứng xác nhận.

## 6. Quy tắc chọn quy trình (chốt trước khi chạy pwp2_1)

1. Lọc các quy tắc có **trung vị số ngày tensiometer ≤ 30**.
2. Trong số đó, chọn quy tắc có RMSE gộp thấp nhất trên E2 (D2, bỏ một trạm) với B1-K.
3. Nếu hai quy tắc chênh nhau < 1 kPa thì chọn quy tắc ít ngày hơn.
4. Chọn s_b của cờ mù: giá trị nhỏ nhất mà tỉ lệ thời gian cờ bật trên D2 ≤ 20%.

D3, D4 và mô phỏng chỉ báo cáo. Kết quả được chốt vào `pwp2_2_plan.md` (quy trình, mô hình, s_b) **trước khi** tải bất kỳ bộ xác nhận nào.

## 7. Xác nhận (pwp2_2, pwp2_3)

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

## 8. Các bước, cổng và công sức

| bước | nội dung | đầu ra | công sức ước tính |
|---|---|---|---|
| pwp2_0 | kế hoạch này, commit vào `experiments/pwp/pwp2_0/` | file này | xong |
| pwp2_1 | phát triển trên D2/D3/D4 (khám phá), chọn quy trình và s_b, chốt `pwp2_2_plan.md` | `results/pwp2_1/`: đường cong RMSE theo số ngày, bảng quy tắc, cờ mù | 1 prompt, 2–3 h chạy local (chỉ fit lại B1) |
| pwp2_1s | mô phỏng HYDRUS, 4 cấu hình | `results/pwp2_1s/` | 1 prompt, phụ thuộc thời gian chạy HYDRUS ở m14_1 (12 chuỗi × 4 cấu hình) |
| pwp2_2a, pwp2_2 | tải, kiểm tra và xác nhận sức hút | `results/pwp2_2a/`, `results/pwp2_2/` | Quỳnh tải về, 2 prompt, < 1 h chạy |
| pwp2_3 | kiểm tra và chạy cờ mù trên SF Bay 2022–23 | `results/pwp2_3/` | Quỳnh tải về, 1 prompt |

pwp2_1 và pwp2_1s độc lập với nhau, chạy theo thứ tự nào cũng được. Cả hai phải xong trước khi chốt `pwp2_2_plan.md`.

**Cổng:**
- **G-start:** chỉ bắt đầu khi đã có kế hoạch dashboard của ĐATN và GVHD đồng ý đưa phần này vào phạm vi. Nếu không, giữ file này làm phụ lục "hướng phát triển".
- **G-data:** nếu sau 7 ngày kể từ khi chốt `pwp2_2_plan.md` vẫn không có bộ xác nhận sức hút nào qua G0, bỏ pwp2_2. Kết quả pwp2_1 khi đó chỉ được viết như khám phá. Cờ mù vẫn làm được với pwp2_3.
- **Thứ tự ưu tiên khi thiếu thời gian:** pwp2_1, rồi pwp2_3, rồi pwp2_2, rồi pwp2_1s.

## 9. Không làm

- Thêm kiến trúc ML hoặc tinh chỉnh VG trên D2/D3.
- Chạy lại hay sửa bất kỳ kết quả nào của pwp1_x.
- Dùng mô phỏng làm bằng chứng xác nhận, hoặc trộn dữ liệu mô phỏng với hiện trường mà không gắn nhãn.
- Tuyên bố về dự báo hay cảnh báo sạt lở. Dùng cờ mù hay sai số PWP ảo làm ngưỡng vận hành.

## 10. Rủi ro và giới hạn do không có thực nghiệm

- **Không kiểm soát được điều kiện.** Không thể chủ động tạo chu kỳ ướt khô để hiệu chuẩn; chỉ quan sát được những gì các bộ dữ liệu có sẵn. Mô phỏng bù một phần, nhưng nó chỉ đúng tới mức mô hình HYDRUS đúng.
- **Áp lực dương thật vẫn hiếm.** Q4 dựa trên vài chuỗi (D3 SP7, Sitka SP2, SF Bay 2022–23). Cơ chế nước treo (a ở P1) vẫn không kiểm tra được và được ghi là câu hỏi mở.
- **Bộ xác nhận có thể không đạt G0.** Cảm biến sức hút có thể đặt ở độ sâu khác VWC, hoặc là loại tiêu tán nhiệt với dải đo khác. G-data xử lý trường hợp này.
- **Quy tắc tốt trên D2 có thể chỉ đúng với khí hậu nhiệt đới ẩm.** Bộ xác nhận ở vùng ôn đới chính là phép thử điều này.
- **Quy trình có thể quá tốn kém để có ích.** Nếu quy trình tốt nhất cần > 60 ngày tensiometer thì cảm biến ảo không rẻ hơn lắp tensiometer cố định. Đó cũng là một kết luận cần ghi.
- **Ít chuỗi nên CI rộng.**
