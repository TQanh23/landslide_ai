# pwp3_1b: A-R, G-sim mới và hiệu chuẩn định kỳ

**G-sim mới không có biến thể nào qua: A-Z rớt ở (b), A-R qua (c) nhưng rớt ở (d). Nhánh AI kết luận `SIM2REAL_STOPPED_SIM`: G-dev không chạy, không chọn biến thể, không chọn λ. G-dev-R đạt: B1-R(7, 3, 60) 26,36 kPa so với B1 W-fix(14) 32,47 kPa trên D2. Nhánh định kỳ đi tới kiểm định với giao thức R(7, 3, 60). Tất cả là khám phá trên dữ liệu phát triển.** A1 được viết sau khi thấy G-sim không đạt trên mô phỏng; chưa thấy dữ liệu thật.

Plan `experiments/pwp/pwp3_0/pwp3_0_plan.md` (`1aa55ce`) và bổ sung A1 (`971b5c4`). Deviation ở `artifacts/decisions/pwp3_1b_deviations.md` (D0–D10). Đây là nguyên mẫu nghiên cứu, không có tuyên bố dự báo, cảnh báo hay triển khai. Tái lập B1 W-fix(14) K trên D2: 31,56 kPa (tập ô PA-2) và 32,44 kPa (tập ô chung), sai khác ≤ 2,2e-16: đạt.

## G-sim mới (mô phỏng, `SIMULATED_SENSOR`, kiểm code)

123 cột hold-out, k = 14, tắt nhiễu.

| check | kết quả | ngưỡng | đạt |
|---|---|---|---|
| (a) A-Z, vector đất thật | 4,43 kPa | < 5 | có |
| (b) A-Z, vector đất tìm từ 14 ngày | 6,24 kPa; 68 % chuỗi chạm biên miền mô phỏng | < 5 | không |
| (c) A-R, λ = 1, so với B1 mô phỏng | 5,63 so với 6,84 kPa | A-R < B1 | có |
| (d) A-R, hoán vị VWC | RMSE tăng 23 % | ≥ 50 % | không |

RMSE theo cấp hạt, check (b): cát 1,5; loamy sand 2,1; loam 3,5; silty clay loam 8,7; clay 11,6; clay loam 19,8 kPa. Chi tiết theo từng check ở `pwp3_1b_gate_result.json`.

## Bảng 1. RMSE (kPa) theo k trên D2

52 chuỗi, 17 trạm, 2 789 093 ô. Tập ô chung của pwp3_0 bỏ các cửa sổ quay lại của R(7, 3, 60).

| mô hình | k = 2 | 3 | 5 | 7 | 14 | oracle |
|---|---|---|---|---|---|---|
| B0 | 54,30 | 54,36 | 53,92 | 53,73 | 50,82 | — |
| **B1** | **36,84** | **35,76** | **35,05** | **34,47** | **32,47** | 22,16 |
| NoSim | 44,40 | 43,99 | 43,08 | 42,18 | 40,56 | 30,22 |
| A-K (đối chứng) | 52,66 | 52,65 | 52,20 | 52,01 | 49,84 | 36,94 |
| A-RK (chỉ báo cáo) | 45,65 | 45,42 | 44,59 | 43,91 | 41,94 | 30,97 |
| A-Z, A-R | không chạy: không qua G-sim | | | | | |

## Bảng 2. Hiệu chuẩn định kỳ trên D2

Cùng tập ô với Bảng 1. Mục ngày cắm tensiometer ghi "năm đầu / mỗi năm sau".

| giao thức | B1-R, RMSE [CI 95 %] | ngày cắm tensiometer | AI-R |
|---|---|---|---|
| B1 W-fix(14), đối thủ | 32,47 [24,71; 38,34] | 14 / 0 | — |
| **R(7, 3, 60), chính** | **26,36 [22,57; 29,68]** | 25 / 18 | không có (nhánh AI dừng) |
| R(7, 3, 30) | 24,45 [20,94; 27,29] | 43 / 36 | — |
| R(7, 3, 90) | 27,47 [23,92; 30,45] | 19 / 12 | — |
| R(14, 3, 60) | 26,36 [22,56; 29,68] | 32 / 18 | — |

**G-dev-R.**
- Δ = B1-R(7, 3, 60) − B1 W-fix(14) = −6,11 kPa, CI 95 % [−12,47; +0,03]. Cổng chỉ yêu cầu Δ < 0, nên đạt.
- Cận trên CI chạm 0, nên H4 (Δ ≤ −2 và cận trên < 0) **chưa đạt trên D2**. H4 sẽ được kiểm ở pwp3_2.
- R(14, 3, 60) bằng R(7, 3, 60), vì offset được thay ở ngày 60, trước lúc bắt đầu đánh giá (D5).

## Bảng phụ: D3 và D4 (chỉ báo cáo)

| bộ | mô hình | k = 7 | k = 14 | R(7, 3, 60) | R(7, 3, 30) |
|---|---|---|---|---|---|
| D3 (8 chuỗi) | B1 | 14,84 | 14,85 | 13,82 | 9,44 |
| D3 | NoSim (sửa lỗi D10) | 24,10 | 23,64 | 18,53 | 16,38 |
| D4 (Sitka, 2 chuỗi, mục tiêu gần như hằng số) | B1 | 0,12 | 0,12 | 0,21 | 0,23 |
| D4 | NoSim (sửa lỗi D10) | 12,84 | 20,28 | 16,59 | 15,72 |

Sửa lỗi D10: lần chạy đầu, NoSim trên D3/D4 cho đầu ra hằng số vì cờ cảm biến không đổi trong tập huấn luyện D2, nên trùng B0. Số trên là số sau khi bỏ kênh đó. Bảng 1, Bảng 2 và các cổng không đổi (SHA256 kiểm trước và sau).

Với D4 NoSim, RMSE thấp ở k = 2 (3,06) không phải kỹ năng (D10.1). Mục tiêu D4 gần như luôn bằng 0 kPa. Offset 2 ngày (+53 và +76 kPa) đẩy 85–100 % dự đoán lên trên 0, và phép cắt về [−100; 0] kéo chúng về đúng 0. Oracle tối ưu offset trước khi cắt, nên sau khi cắt có thể kém hơn.

## Giới hạn

**Mục 11 của plan (chép nguyên):**

- **Lệch miền.** Đường VG của Carsel & Parrish có thể không bao được đất thật (pwp2_2: n chạm cận ở 46/47 fold). Khi đó A-Z rơi về biên, còn A-K chỉ giống P1-K.
- **Trôi.** Hiệu chỉnh lúc lắp đặt không bù được trôi xảy ra sau đó. Đưa trôi vào mô phỏng giúp mô hình không quá tự tin, nhưng không sửa được trôi.
- **Bộ kiểm định nhỏ.** Mukilteo chỉ có khoảng 1 năm ở 2 điểm. Có thể chỉ đạt mức mô tả, khi đó áp dụng mục 7.4.
- **Thời gian.** pwp3_1 tốn nhiều thời gian chạy hơn các bước pwp2. Nếu dashboard ĐATN bị trễ, pwp3 phải nhường. Nếu chỉ kịp tới G-dev thì báo cáo ở mức "khám phá trên dữ liệu phát triển".
- **Mô phỏng hộp đất không dùng được cho nhánh chính** (mục 2). Nếu ĐATN cần nhắc tới mô phỏng của anh Nhật, đặt nó ở nhánh L hoặc ở phần kiểm thử hệ thống.

**A1.7 (chép nguyên):**

- **A-Z có thể không tìm được vector đất** từ k ngày khi biên độ VWC nhỏ. pwp2_1 cho thấy 31/53 chuỗi D2 có biên độ < 0,05 trong 14 ngày đầu. Khi đó (b) không đạt, và A-R là đường còn lại.
- **Phần dư của A-R có thể lệch miền mạnh hơn ψ:** phần dư trên mô phỏng có thể không giống phần dư trên đất thật. λ được chọn trên D2 chính là để chặn rủi ro này.
- **Nhiễu trong lớp của bộ mô phỏng hẹp hơn độ phân tán trong bài gốc.** Trong bộ mô phỏng, sd(log10 Ks) = 0,4, còn trong bài gốc hệ số biến thiên của Ks là 52–450%. Vì vậy kết luận chỉ đứng cho đất gần trung bình cấp hạt. Không nới rộng nhiễu, vì làm vậy phải chạy lại bộ mô phỏng và làm đất sét càng khó hội tụ hơn.
- **Kết quả thực dụng nhất có thể không đến từ AI.** Nếu H4 đạt mà H1 không đạt, đóng góp của pwp3 cho ĐATN là quy trình đo, ví dụ "cắm 7 ngày lúc lắp, cứ 60 ngày quay lại 3 ngày". Đó vẫn là một kết quả, và được viết đúng như vậy.

**Hệ quả về đất mịn (A1.5):**
- Miền của A-Z bị cắt về đất thấm tốt, nên mọi kết quả trên đất mịn là ngoại suy.
- Trên mô phỏng, 68 % chuỗi hold-out có vector đất chạm biên; A-Z không chạy trên D2.
