# pwp1_1 deviations (so với plan PA-1 `0319939` và đề bài PA-1)

Không ngưỡng hay định nghĩa nào bị đổi sau khi xem kết quả. Script dữ liệu chạy một lần (không lỗi). Luật mù được giữ:
không tính đại lượng nào giữa VWC/mưa và áp lực đo thật; code mô hình chỉ chạy trên dữ liệu tổng hợp.

| mã | điều gì | lý do | ảnh hưởng |
|---|---|---|---|
| D1 | Bể nước treo của P1 dùng dạng rời rạc mũ h_k = φh_{k−1} + aτ(1−φ)g_k thay cho "Euler hiện" của đề bài. | Euler hiện mất ổn định khi Δt ≥ 2τ (D3: Δt = 1 h, cận dưới τ = 0,5 h). | Trùng với Euler khi Δt/τ → 0. Đã có trong plan PA-1 mục E.3 và plan PA-2 mục B.3. |
| D2 | θ_r, θ_s trong 14 ngày đầu = min/max mở rộng từ đầu chuỗi tới t, thay vì min/max của cả cửa sổ hiệu chuẩn. | Để mọi đặc trưng nhân quả ở mọi t (test 2 của mục 5). | Chỉ đổi 14 ngày đầu mỗi chuỗi. Plan PA-1 E.2, PA-2 B.2. |
| D3 | **[CẦN DUYỆT]** Mục tiêu E2/E3/E4 cắt ở −100 kPa; dự đoán của mọi mô hình cắt vào miền giá trị của mục tiêu (E2/E3/E4 [−100; 0], E2b [−90; 50], E6 [−20; 50]). Thêm vào so với đề bài. | 33,7% sức hút sạch D2 < −100 kPa, nhỏ nhất −100 000 kPa; Teros 21 chỉ chính xác từ −100 đến −5 kPa. | Đổi đại lượng mà RMSE đo. Độ nhạy không cắt có trong plan PA-2 B.1. |
| D4 | P1 dùng phép cắt miền giá trị bên trong hàm phần dư khi fit, và `max_nfev` = 500. Không có trong plan PA-1 mục E; thêm vào plan PA-2 (B.1, B.9) trước khi chạy script dữ liệu. | Trên dữ liệu tổng hợp, S ≈ 0 cho ψ cỡ −10⁶ kPa; `least_squares` dừng ở 200 lần gọi với α sai 80%. Sau khi sửa, test phục hồi tham số qua. | Chỉ liên quan code mô hình; chưa chạy trên dữ liệu thật. |
| D5 | Danh sách lần đổi gauge tự phát hiện khác danh sách trong báo cáo pwp1_0: 13 lần ở 9 trạm. Maunabo có 3 lần (2022-09 0,254→0,2; 2023-08 về 0,254; 2024-02 lại 0,2), San Lorenzo có 3 lần (2022-08; 2024-04 về 0,254; 2024-09 lại 0,2), Lares đổi ngược 2024-05, Naguabo 2022-10. Tháng tính theo UTC (pwp1_0 dùng đồng hồ ghi của logger). | Quy tắc D.5 của plan. | Mọi lần đổi đều được phân loại; không bỏ lần nào. |
| D6 | Thêm file ngoài danh sách đầu ra: `pwp1_1_rain_periods.csv`, `pwp1_1_rain_reference_monthly.csv`, `pwp1_1_d3_range_rescue.csv`, `pwp1_1_d4_lowbatt.csv`. | Cần cho bằng chứng mục 2.1, 2.2, 2.4. | Không. |
| D7 | `pwp1_1_pairs_final.csv` có cả các cặp ứng viên không đạt (cột `roles` rỗng, 47 dòng) để thấy lý do loại. Ứng viên = mọi cặp D2 của pwp1_0, 8 cặp E2b, 2 cặp D4 của E6. | Minh bạch. | Lọc theo `roles`. |
| D8 | Độ nhạy "E2 chỉ trên 7 trạm có piezometer sạch khí áp" còn 6 trạm, vì San Lorenzo không có cặp sức hút nào đạt G0 (18/25 cặp sức hút loại vì < 60 ngày). | Danh sách 7 trạm cố định từ pwp1_0 (plan PA-2 B.14). | Độ nhạy chạy trên 6 trạm. |
| D9 | Hai hố D4 gộp thành đơn vị "Sitka" khi để lại một trạm trong E6. | Cùng trạm, cùng gauge (plan D.11). | E6 có 12 đơn vị. |
| D10 | `run_commit_sha` trong gate là commit plan PA-2 (`bb3e5fb`), vì script dữ liệu chạy trước khi được commit; script được commit ngay sau đó, không sửa gì. | Thứ tự commit. | Không. |
