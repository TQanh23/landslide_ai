# pwp4_0: deviation và các điểm diễn giải

Plan: `experiments/pwp/pwp4_0/pwp4_0_plan.md` (SHA256 nội dung LF `759f05ae…2533c`). Mọi kết quả là thăm dò. D1–D7 được ghi trước khi chạy bước D.

## D1. Tập huấn luyện của NoSim-R

Plan mục 3.2 ghi NoSim-R học "trên các trạm D2 còn lại của từng fold". Ở pwp3_1b (`run_d2`), tập huấn luyện của NoSim-R còn cộng D3 và D4. Ở đây làm đúng plan: chỉ các trạm D2, không có D3 và D4. Trạm kế tiếp theo thứ tự chữ cái (`SP.next_alpha`) chỉ dùng để dừng sớm, như pwp3_1b.

Hệ quả: cờ `sensor_mps` bằng 1 ở mọi chuỗi D2, nên kênh này là hằng số cả khi học lẫn khi chấm. Sau chuẩn hóa kênh bằng đúng 0, nên không ảnh hưởng kết quả (khác D10 của pwp3_1b, nơi tập chấm có giá trị khác tập học). NoSim-R chỉ báo cáo, λ của nó chọn theo cùng luật với A-R.

## D2. Luật chọn λ khi có nhiều hơn hai giá trị

Dùng lại `pick_lambda` của pwp3_1b (D5 ở đó): lấy λ nhỏ nhất trong các λ có RMSE (k = 7) cách mức thấp nhất dưới 0,5 kPa.

## D3. λ khác 1 trên mô phỏng

`ar_eval` của pwp3_1b cố định λ = 1. Để chấm R1 và G-sim (d) với λ đã chọn mà không chép code, đầu ra của mạng được nhân λ qua `ymu` và `ysd` trên một bản sao trong bộ nhớ. File trọng số không đổi. Phép này cho đúng B1(k) + λ·r̂ (có test).

## D4. Cách đo R1

R1 dùng các ô của G-sim: 123 cột HOLDOUT, k = 14, mỗi 24 h một ô từ ngày 90. "Bật nhiễu" là kịch bản `full`, "tắt nhiễu" là `clean` (D9 của pwp3_1). A-R và B1 được so trên cùng tập ô. HOLDOUT cũng là tập dừng sớm của A-R, nên R1 có thể hơi lạc quan. R1 là W-fix(14); plan không định nghĩa AI-R trên mô phỏng. Vì vậy các hiệu R2 − R1 và R3 − R1 của AI-R(7, 3, 60) so một lịch hiệu chuẩn định kỳ với một lịch hiệu chuẩn một lần.

## D5. Đầu vào của A-R ở bước E

- Cờ `sensor_mps`: 0 ở Mukilteo (tensiometer UMS T8), 1 ở BALT1 (Decagon MPS-1), theo định nghĩa của bộ mô phỏng.
- Độ sâu là độ sâu của cảm biến VWC, như `real_bank` của pwp3_1.
- Mưa và VWC lấy đúng chuỗi của `pairs()` ở pwp3_2 và pwp3_4 (bước 15 phút); mưa thiếu tính bằng 0 trong các kênh tổng mưa, như bank của pwp3_1.
- Điểm số chạy qua `score()` của pwp3_1b. Script kiểm rằng B1 trên đường này trùng sai số với `score()` của pwp3_2 ở từng chuỗi.

## D6. Nơi lưu phần đóng băng

`results/` không được commit, nên phần đóng băng nằm ở `artifacts/gates/pwp4_0_frozen.json` và `artifacts/gates/pwp4_0_table_d.csv`. Plan mục 7 không liệt kê hai file này.

## D7. Loại cảm biến trên D2

D2 chỉ có một loại cảm biến sức hút (Teros 21), nên bảng theo loại cảm biến chỉ có một dòng.

## D8. Bước kiểm chạy trước commit code

`check` chạy lúc HEAD là commit merge `7b3f864`, trước khi code được commit (`74b7719`); `run_commit` trong `pwp4_0_environment.json` ghi commit merge. Khác biệt duy nhất của script sau bước này là thêm `flatten_parameters()` trong `scaled()` để tắt một cảnh báo của cuDNN. Chạy lại G-sim (c) bằng script đã commit vẫn ra 5,62758045851071 và 6,841447830200195 kPa, trùng từng chữ số.

## D9. Phiên làm việc bị ngắt ở bước D

Phiên Claude Code bị ngắt sau khi bước D bắt đầu; tiến trình vẫn chạy tới hết. Không fold nào chạy lại, không có lần chạy bước D thứ hai. Bước E chạy một lần, sau commit đóng băng `42c03c1`.

## D10. λ sát ngưỡng

Ở k = 7, λ = 0,25 (33,644 kPa) kém λ = 0,5 (33,167 kPa) 0,476 kPa, dưới ngưỡng 0,5 của luật, nên luật chọn 0,25. Luật được áp dụng nguyên, không chọn lại; bước E chỉ chấm λ = 0,25.
