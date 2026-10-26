# m12_18 deviations

- **D1. Luồng bootstrap.** Plan mục 1 ghi `default_rng(17)`. Code khởi tạo lại `default_rng(17)` cho mỗi phương án ngưỡng GPM (QV1, QV2); trong một phương án, TEST-in rút trước rồi đến TEST-out. Vì vậy QV1 và QV2 dùng cùng các lần rút nút. Ghi sau khi chạy, không đổi số liệu nào của phép so sánh chính (QV1).
- **D2. Biên KTC.** KTC của ΔL ở TEST-in (QV1) có cận trên đúng bằng 0,0 h (trung vị các hiệu cặp là bội của 10 phút). Plan yêu cầu KTC "nằm hẳn dưới 0", nên trường hợp này được tính là `NOT_DISTINGUISHABLE`. Report nêu rõ điểm biên này.
- **D3. Lần chạy.** Code được commit trước lần chạy chính thức, nhưng không có lần chạy dev riêng; lần chạy đầu là lần chính thức (5 s, G1–G4 PASS).
