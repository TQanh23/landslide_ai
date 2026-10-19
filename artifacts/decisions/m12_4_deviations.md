# m12_4 deviations

Plan: `artifacts/decisions/m12_4_plan.md` (`8e9b0fe`). File này được ghi ngày 2026-10-19, trước khi viết và chạy code m12_4. Các mục dưới đây làm rõ những chỗ plan bỏ ngỏ, không đổi phương pháp. Không mục nào được quyết định sau khi đã xem kết quả.

## D1. Ô hợp lệ và đoạn liên tục

Một ô là hợp lệ khi cả 3 độ sâu đều mang nhãn `CLEAN`. Gói luôn chứa đủ 3 độ sâu, nên chỉ cần một độ sâu mang nhãn `AMBIGUOUS_100`, `FAULT_*` hoặc `FAULT_GAP` thì cả ô bị coi là thiếu. Đoạn liên tục là một chuỗi ô hợp lệ liên tiếp, lấy dài nhất có thể. Ghi số ô bị loại vì `AMBIGUOUS_100`, tách lúc mưa và lúc khô.

## D2. Độ dốc khi mới có một gói

Ở gói đầu tiên của một đoạn, gateway chưa có gói trước đó nên độ dốc lấy bằng 0. Lúc đó P1 cho kết quả giống P0.

## D3. Cặp huấn luyện cho P2 và P3

Với mỗi cặp (t0, t0 + k), "gói trước" được đặt tại t0 − j, với j rút đều trong khoảng 1…36 bằng `np.random.default_rng(17)`. Cách này khớp với khoảng cách giữa các gói khi chạy thật: heartbeat là 36 ô, nên k và j không vượt quá 36. Nếu t0 − j không thuộc cùng đoạn với t0 thì độ dốc bằng 0, như D2. Đặc trưng mưa và giờ được lấy tại thời điểm dự báo t0 + k (plan mục 2: "trạng thái mưa hiện tại").

## D4. Số ô từ đầu đợt mưa gần nhất

Đếm số ô kể từ lần chuyển khô → mưa gần nhất của chuỗi `rain` (định nghĩa m12_2), giới hạn tối đa 1008 ô (7 ngày). Nếu trước đó chưa có đợt mưa nào thì gán 1008.

## D5. Kẹp giá trị, ngưỡng gửi

x̂ của P1, P2 và P3 được kẹp vào [0, 100] và không làm tròn. Nút gửi gói khi |x − x̂| > ε (so sánh nghiêm ngặt).

## D6. Nguyên nhân gói và heartbeat

Khi một gói thỏa nhiều điều kiện cùng lúc, nguyên nhân được gán theo thứ tự ưu tiên: sau mất dữ liệu (c), rồi mưa đổi (a), rồi vượt ε, rồi heartbeat (b). Heartbeat được gửi khi đã qua 36 ô kể từ gói gần nhất. "Mưa đổi" nghĩa là `rain[t]` khác trạng thái mưa ở ô hợp lệ liền trước.

## D7. Baseline gửi cố định 10, 30, 60 phút

Nút gửi ở mọi ô hợp lệ có chỉ số ô lưới chia hết cho chu kỳ (1, 3, 6 ô), và ở ô hợp lệ đầu tiên sau mỗi đoạn mất dữ liệu. Giữa hai lần gửi, giá trị tái tạo là giá trị gửi gần nhất.

## D8. Áp quy tắc diễn giải (plan mục 5) cho P3

P3 dùng trung bình số gói/ngày qua 5 seed. Mọi so sánh đều nghiêm ngặt (`<`). Verdict được tính tự động và ghi vào `m12_4_summary.csv` và `m12_4_gate_result.json` (trường `verdict`). Verdict không phải là một gate.

## D9. Kỹ năng dự báo thuần

MAE tại k = 6, 18, 36 dùng cùng cách tạo cặp như D3 (j rút với seed 17), nhưng lấy trên các ô hợp lệ của TEST. P0 và P1 được tính trên đúng các cặp đó.

## D10. MLP

`StandardScaler` chỉ fit trên đặc trưng của TRAIN. Đích Δ không chuẩn hóa. `random_state` lấy bằng seed. Với `early_stopping`, sklearn tách ngẫu nhiên 10% làm tập validation, và tập này nằm trong TRAIN.

## D11. Airtime

Theo plan, payload là 12 byte PHY. Không tính phần header và MIC của LoRaWAN (thêm khoảng 13 byte), và điều này được ghi trong phần giới hạn. Công thức Semtech (SX1276 datasheet) dùng DE = 0 cho SF7 và SF10 ở 125 kHz, vì T_sym < 16 ms.

## D12. Nơi chạy

Chạy trên máy local của Quynh: `.venv`, Python 3.12, scikit-learn 1.8.0, pandas 3.0.2, numpy 2.4.4. Các phiên bản này khác môi trường cloud đã dùng cho m12_3. Chi tiết ghi trong `m12_4_environment.json`.

## D13. Hình chuỗi tái tạo quanh đợt mưa 7/4 ở Node2

Cửa sổ thời gian 2025-04-06 12:00 → 2025-04-09 00:00 UTC, ε = 2, vẽ cả 3 độ sâu. Mỗi hình có giá trị thật và giá trị tái tạo của P0, P1, P2, có đánh dấu các ô gửi gói.
