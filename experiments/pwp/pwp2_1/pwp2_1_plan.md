> **KHÁM PHÁ trên dữ liệu đã nhìn (D2, D3, D4). Kết quả chỉ dùng để chốt quy trình cho pwp2_2; không phải bằng chứng xác nhận.**

# pwp2_1: phát triển và chọn quy tắc cửa sổ hiệu chuẩn (đăng ký trước, khám phá)

Kế hoạch tổng: `experiments/pwp/pwp2_0/pwp2_0_plan.md` (bản 17/11/2026). Dữ liệu `THIRD_PARTY_SENSOR`. Các mục 2, 3 và 4
dưới đây chép nguyên từ đề bài pwp2_1.

## 2. Đầu vào và tái sử dụng

**Dữ liệu và các quy tắc giữ nguyên PA-2:**
- dữ liệu: `results/pwp1_1/*.parquet`, `results/pwp1_2/pwp1_2_d2_rain_10min.parquet`, `pwp1_1_splits.json`;
- kiểm SHA256 với `pwp1_2_input_hashes.csv`;
- mặt nạ A2, phép cắt miền A1 (E2: mục tiêu và dự đoán trong [−100; 0]; E2b: [−90; 50]), cách tính S (B.2).

**Dự đoán thô (trước offset), dùng lại:**
- B1 và P1 lấy từ `results/pwp1_2/preds/E2.parquet` và `results/pwp1_2/preds/E2b.parquet`. Kiểm SHA256 với `results/pwp1_3/pwp1_3_environment.json`.
- B1 là hồi quy hiệu ứng cố định; hệ số góc học từ các trạm huấn luyện và **không phụ thuộc cửa sổ**, nên không fit lại.
- P1-S: tính lại ψ(S + δ) từ tham số fold trong `results/pwp1_3/pwp1_3_p1s_params.csv`, không fit lại.

**Kiểm tra tái lập trước mọi thứ khác.** Với W-fix(14) và hiệu chuẩn K, tính lại RMSE gộp của B1 trên mặt nạ của PA-2 (sau cửa sổ 14 ngày, không phải sau ngày 90). Kết quả phải bằng 31,56 kPa (sai khác ≤ 0,05). Nếu không khớp thì dừng lại và gửi mình.

**Bộ nhớ.** PA-2 từng hỏng nhiều lần vì hết RAM (deviation D2–D7 của pwp1_2). Xử lý từng fold một, dùng float32, ghi kết quả từng fold ra đĩa.

## 3. Thiết kế (khóa)

### 3.1 Ngày 0, số ngày tensiometer và tập ô đánh giá

- **Ngày 0** của mỗi chuỗi kiểm tra = ô đầu tiên của chuỗi có cả mục tiêu và VWC hợp lệ, giống điểm bắt đầu cửa sổ của PA-2.
- **Số ngày tensiometer** của một quy tắc = tổng độ dài lịch (ngày) của các khoảng cửa sổ, kể cả ngày thiếu số đo. Trong cửa sổ, chỉ dùng các ô có cả số đo lẫn dự đoán.
- **Tập ô đánh giá chung** = các ô thuộc mặt nạ A2 nằm sau ngày 0 + 90 ngày, và có dự đoán P1. Như PA-2, ô nào thiếu P1 thì bỏ cho mọi mô hình. Mọi quy tắc, mọi mô hình và oracle đều chấm trên đúng tập ô này.
- Chuỗi có dưới 30 ngày ô đánh giá (4 320 ô ở D2; 720 ô ở D3) bị loại. Ghi danh sách chuỗi bị loại.

### 3.2 Quy tắc cửa sổ

Mọi quy tắc đều nhân quả: quyết định dừng chỉ dùng dữ liệu tới thời điểm đó. Các quy tắc thích nghi xét điều kiện ở cuối mỗi ngày lịch.

| mã | định nghĩa | tham số |
|---|---|---|
| W-fix(C) | [ngày 0, ngày 0 + C) | C ∈ {3, 7, 14, 30, 60, 90} |
| W-range(r) | kéo dài tới cuối ngày đầu tiên mà p95 − p5 của VWC trong cửa sổ ≥ r; trần 90 ngày, nếu chạm trần thì gắn cờ `cap` | r ∈ {0,03; 0,05; 0,08} |
| W-event(k) | Đợt mưa định nghĩa như pwp1 (≥ 10 mm, tách bởi 6 h không mưa). Một đợt được tính khi sau khi đợt kết thúc có ≥ 48 h với tổng mưa < 1 mm. Cửa sổ dừng ở cuối khoảng 48 h của đợt được tính thứ k. Trần 90 ngày, cờ `cap` | k ∈ {1, 2, 3} |
| W-split(d) | Cửa sổ 1 = [ngày 0, ngày 7). Sau ngày 7, ở thời điểm đầu tiên t mà trung bình VWC 24 h trước t lệch khỏi trung bình VWC của cửa sổ 1 ít nhất d, mở cửa sổ 2 = [t, t + 7 ngày). Nếu không có t nào trước ngày 83 thì chỉ dùng cửa sổ 1 và gắn cờ `no_revisit`. Hiệu chuẩn trên hợp của hai cửa sổ | d ∈ {0,03; 0,05} |
| shrink(C, κ) | Cửa sổ W-fix(C). b = w·b_cs + (1 − w)·b_tn, với w = n/(n + κ) và n = (p95 − p5 của VWC trong cửa sổ)/0,01. b_tn = trung vị, trên các chuỗi huấn luyện của fold, của mean(y − ŷ) trên toàn chuỗi | C ∈ {7, 14}, κ ∈ {1, 3, 10} |

Với D3 (bước 1 giờ), dùng cùng định nghĩa theo giờ.

### 3.3 Dạng hiệu chuẩn

- **K:** `u = ŷ + b`, với `b = mean(y − ŷ)` trong cửa sổ.
- **K2:** `u = g·ŷ + b`, fit OLS trong cửa sổ. Chỉ dùng khi p95 − p5 của VWC trong cửa sổ ≥ 0,05 và g ∈ [0,25; 4]. Nếu không thỏa thì dùng K và ghi số chuỗi bị rơi về K.
- **S:** chỉ áp cho P1, như PA-3, với δ trong [−0,5; 0,5].
- shrink chỉ đi với K. Sau khi hiệu chuẩn, cắt miền theo A1.

**Ứng viên:**
- B1 × (mọi quy tắc ở 3.2) × {K, K2}; riêng shrink chỉ có K.
- P1 với K và S trên cùng các quy tắc: chỉ báo cáo, không tham gia chọn.
- B0 = trung bình mục tiêu trong cửa sổ của cùng quy tắc, dùng để tính SS.

**Oracle (cận dưới):** tham số hiệu chuẩn ước lượng trên chính tập ô đánh giá. Tính cho B1-K, B1-K2 và P1-S.

### 3.4 Chỉ số

Với mỗi ứng viên, trên E2 (D2, bỏ một trạm) và E2b (D3, bỏ một hố), báo cáo:
- RMSE gộp, MAE vùng ướt (> −10 kPa ở E2, > −2 kPa ở E2b), SS so với B0 cùng quy tắc;
- số ngày tensiometer: trung vị, p90 và max theo chuỗi; số chuỗi gắn cờ `cap` hoặc `no_revisit`.

CI theo PA-2 (bootstrap khối trạm hoặc hố, 1 000 lần rút, seed 17, ghép cặp). Hiệu ghép cặp cần báo cáo: ứng viên được chọn − W-fix(14) K, và ứng viên được chọn − oracle B1-K.

### 3.5 Cờ mù

Bật cờ khi S(t) ≥ s_b, với s_b ∈ {0,90; 0,95; 0,98} và S tính nhân quả như PA-2.

**Trên E2, tập ô đánh giá, dùng B1 với ứng viên được chọn:**
- tỉ lệ thời gian cờ bật;
- RMSE khi cờ bật và khi cờ tắt;
- phần trăm ô có |sai số| > 20 kPa rơi vào lúc cờ bật.

**Độ bao áp lực dương.** Áp lực dương là các ô > 0,5 kPa. Tính trên toàn chuỗi (không cần hiệu chuẩn), theo từng đơn vị:
- D3 SP7 (và các hố D3 khác nếu có ô dương);
- D4 Sitka SP1 và SP2;
- các cột piezometer D2 có cờ khí áp OK (12 đơn vị của E6).

Báo cáo: số ô dương, phần trăm ô dương rơi vào lúc cờ bật, và phần trăm thời gian cờ bật của đơn vị đó. Ghi chú riêng Sitka SP2 (dương quanh năm) và các đơn vị ≥ 80% đợt dương theo A5: ở đó độ bao không phân biệt được gì.

## 4. Quy tắc chọn (khóa trước khi chạy)

1. Ứng viên hợp lệ: B1 với trung vị số ngày tensiometer trên E2 ≤ 30.
2. Chọn ứng viên có RMSE gộp E2 thấp nhất.
3. Nếu chênh lệch so với ứng viên kế tiếp < 1 kPa, chọn ứng viên có trung vị số ngày ít hơn. Nếu vẫn hòa, chọn ứng viên đơn giản hơn theo thứ tự: W-fix, W-range, W-event, W-split, shrink; K trước K2.
4. s_b = giá trị nhỏ nhất trong {0,90; 0,95; 0,98} mà tỉ lệ thời gian cờ bật trên E2 ≤ 20%. Nếu không giá trị nào thỏa, lấy 0,98 và ghi lại.
5. E2b, D4, P1 và oracle chỉ báo cáo, không tham gia chọn.

**Chạy đúng một lần.** Không thêm quy tắc, tham số hay dạng hiệu chuẩn sau khi thấy số. Nếu nảy ra ý tưởng mới, ghi vào mục "Ý tưởng chưa kiểm" của báo cáo. Nếu code lỗi thì sửa lỗi, chạy lại toàn bộ, và ghi deviation gồm: lỗi gì, ảnh hưởng tới số nào, số trước và sau.
