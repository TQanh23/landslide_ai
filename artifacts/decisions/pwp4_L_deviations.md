# pwp4_L: deviation và các điểm diễn giải

Plan: `experiments/pwp/pwp4_L/pwp4_L_plan.md` (SHA256 nội dung LF `4c209aa7…28856`). D1–D8 được ghi trước khi chạy.

## D1. Đường dẫn và kiểm đầu vào

Hai đường dẫn trong prompt còn để trống, nên được tìm trên máy:
- dữ liệu: `D:\simulation\data_external\guangdong`. Bốn file dùng ở đây trùng SHA256 với nội dung trong hai zip.
- `run_m6.py`: bản trong fork `D:\fork_nhat\simulation`. Cả 6 file của thư mục khớp `SHA256SUMS`.

Chạy lại `run_m6.py` không sửa trên dữ liệu này ra đúng M6 0,536 (A) và 0,621 (B). Vì vậy dữ liệu đã được nhìn lại ở bước 10 s trước khi chạy pwp4_L (các số này đã công bố ở M6).

## D2. Nhánh

PR #72 (pwp4_0) đã được merge, nên nhánh `pwp4-sim-ai` được fast-forward tới `origin/main` (`445fbce`) và pwp4_L mở PR mới từ nhánh này.

## D3. Trung bình theo phút

Nhóm theo số mẫu như `run_m6.py`: 600 mẫu (10 Hz), 60 mẫu (1 Hz) và 6 mẫu (0,1 Hz). Chuỗi gốc là đúng bốn file mà `run_m6.py` đọc. "2 phút đầu" của θ0 và u0 là 2 mẫu đầu; cùng quy tắc được dùng cho hộp đất sau khi bỏ 10 phút trước mưa, vì plan dùng chung đầu vào cho hai nguồn.

## D4. Kịch bản và chia tập

`np.random.default_rng(17)` rút 200 cường độ rồi 200 thời gian. Chia tập bằng hoán vị của một bộ sinh mới cũng seed 17: 40 kịch bản đầu của hoán vị là tập giữ lại. Mỗi kịch bản dùng cả trục từ lúc mưa bắt đầu tới 120 phút sau khi hết mưa.

## D5. Cài đặt mạng

- Mỗi mẫu là một phút trong cửa sổ, đầu vào là 60 phút kết thúc tại phút đó (gồm chính phút đó). Mục tiêu không chuẩn hóa, loss MSE.
- Batch 256 dùng cho cả ba lần huấn luyện; plan chỉ ghi batch cho L-Z.
- Dừng sớm của L-Z giữ trạng thái tốt nhất. Tập dừng sớm cũng là 20 % kịch bản giữ lại mà R1 chấm, nên R1 có thể hơi lạc quan.
- Chạy trên CPU với `torch.use_deterministic_algorithms(True)`, 4 luồng.

## D6. B2 không dùng thời gian

M6 đưa t vào B2. Plan mục 4 ghi đầu vào d và S dùng chung cho mọi mô hình và không dùng thời gian, nên B2 ở đây chỉ dùng [θ − θ0, S]. B2 chỉ báo cáo, không vào kết luận.

## D7. Biên độ và hiệu chỉnh k phút

- Biên độ là max − min của Δu trong cửa sổ của từng cảm biến. Tỉ số chung là trung bình biên độ dự đoán chia trung bình biên độ đo được; có thêm trung vị của tỉ số theo cảm biến.
- Hiệu chỉnh k phút: offset là trung bình phần dư của k mẫu đầu trong cửa sổ, chấm trên các mẫu t ≥ k. B1 ở bảng này là B1 fit trên sườn kia, rồi hiệu chỉnh cùng cách.

## D8. Kết luận khi thắng đối thủ ở cả hai chiều nhưng thua NoSim-L

Bảng kết luận không nêu riêng trường hợp này. Theo đúng chữ, đó không phải `L_PASS` và không phải "đúng một chiều", nên là `L_FAIL` ("mọi trường hợp khác").
