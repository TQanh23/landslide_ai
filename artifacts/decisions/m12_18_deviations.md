# m12_18 deviations

- **D1. Luồng bootstrap.** Plan mục 1 ghi `default_rng(17)`. Code khởi tạo lại `default_rng(17)` cho mỗi phương án ngưỡng GPM (QV1, QV2); trong một phương án, TEST-in rút trước rồi đến TEST-out. Vì vậy QV1 và QV2 dùng cùng các lần rút nút. Ghi sau khi chạy, không đổi số liệu nào của phép so sánh chính (QV1).
- **D2. Biên KTC.** KTC của ΔL ở TEST-in (QV1) có cận trên đúng bằng 0,0 h (trung vị các hiệu cặp là bội của 10 phút). Plan yêu cầu KTC "nằm hẳn dưới 0", nên trường hợp này được tính là `NOT_DISTINGUISHABLE`. Report nêu rõ điểm biên này.
- **D3. Lần chạy.** Code được commit trước lần chạy chính thức, nhưng không có lần chạy dev riêng; lần chạy đầu là lần chính thức (5 s, G1–G4 PASS).

## Addendum điểm-năm (`22af902`)

- **D4. Đầu ra của lần chạy mặc định.** Khi kiểm tra code addendum, mình chạy lại chế độ mặc định (theo nút) vào `results/m12_18/`. Bảng `interaction.csv` cho ra đúng bảng của `40da52f`, nhưng `gate_result.json`, `experiment_config.json`, `environment.json` và `run_log.txt` khác ở phần metadata: thêm đầu vào `m10_windows` và trường `resampling_unit`. Các tệp này đã được chép lại từ `artifacts/results/m12_18/` (bản `40da52f`), nên kết quả theo nút vẫn là bản gốc. Chỉ thêm các tệp `_siteyear`.

## D5 (addendum 3, 27/10)

Các số của addendum 3 đã được xem trong một lần đọc lại thăm dò, trước khi commit plan `6e0ca1a`, và đã được dùng trong bản đề xuất gửi Quynh. Plan chỉ ghi lại đúng phép tính đã chạy. Phép tính chỉ để mô tả, không có quy tắc quyết định.
