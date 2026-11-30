# pwp4_L: AI học trên mô phỏng hộp đất, chuyển giao mù granite ↔ sandstone (Quảng Đông)

Ngày 30/11/2026. Đây là kế hoạch đăng ký trước, viết trước khi chạy bất kỳ phần nào dưới đây. Sau khi commit, không sửa plan này. Mọi khác biệt so với plan ghi vào `artifacts/decisions/pwp4_L_deviations.md`.

pwp4_L làm tiếp nhánh phòng thí nghiệm pwp3_L, mục 9 của `pwp3_0_plan.md`, vốn chưa chạy. Nó tách hẳn khỏi pwp4_0: hai bước không gộp dữ liệu, không gộp kết luận.

Nhãn nguồn:
- mô phỏng hộp đất là `SIMULATED_SENSOR`;
- Quảng Đông (Zenodo 10.5281/zenodo.19470865, Li và cộng sự, CC BY 4.0) là `THIRD_PARTY_SENSOR`.

Phương trình, hằng số và kịch bản gốc của hộp đất là của Hoàng Khắc Anh Nhật. Anh Nhật đồng ý cho dùng trong ĐATN, có ghi công (26/11/2026). Đây là nguyên mẫu nghiên cứu: không có tuyên bố dự báo phá hủy hay dùng ngoài thực địa.

## 1. Câu hỏi

Huấn luyện trước trên mô phỏng hộp đất M1–M3, rồi fine-tune trên một sườn: cách đó có dự đoán ΔPWP của sườn kia tốt hơn các đối thủ của M6 và tốt hơn chính mạng đó khi không có mô phỏng không?

**Đọc trước kết quả có thể ra:**
- Ở M3, PWP là hàm của θ trễ (τ = 8 phút, trần 8 kPa). Mạng học trên đó chủ yếu học lại công thức này. M6 đã là một phiên bản vật lý của cùng ý tưởng: τ ≈ 11 phút chuyển giao được, còn việc PWP dương có hình thành hay không thì không chuyển giao được.
- Biên độ không khớp. Hộp đất cho u từ 0 đến 8 kPa, còn ΔPWP đo được ở Quảng Đông chỉ khoảng −1 đến +1,1 kPa. Vì vậy L-Z (zero-shot) gần như chắc chắn dự đoán quá cao, giống LR của anh Nhật (cao gấp 3–20 lần trên granite).
- Ở chiều B, B0 (giữ nguyên) là 0,353 kPa, rất khó thắng.

**Dự đoán trước:** khả năng cao nhất là `L_FAIL` hoặc `L_PARTIAL`.

## 2. Dữ liệu mô phỏng

- **Code:** `experiments/iot/m13/m13_3_box_reimpl.py` trên `main`, dùng các hàm `m1_rain`, `m2_theta`, `m3_pressure`. Đây là bản đã trùng với code gốc (m13_3 G3: lệch ≤ 1e-9, nhãn trùng 900/900). Không sửa hằng số nào.
- **Kịch bản:** 6 kịch bản gốc chỉ có mưa 20–40 mm/h trong 10–30 phút, trong khi Quảng Đông mưa 50 mm/h liên tục nhiều giờ. Vì vậy rút thêm **200 kịch bản**, seed 17:
  - cường độ U(10; 60) mm/h;
  - thời gian mưa U(10; 300) phút.
  - Chỉ đầu vào của kịch bản thay đổi. Phương trình và hằng số giữ nguyên. Báo cáo ghi: "200 kịch bản ngoài 6 kịch bản gốc của tác giả."
- M1–M3 là tất định, nên không có nhiễu và seed không đổi θ hay u.
- **Chia tập:** 80/20 theo kịch bản, seed 17. 6 kịch bản gốc là tập kiểm thêm, chỉ để kiểm code.
- **Trục thời gian:** t = 0 tại lúc mưa bắt đầu, nên bỏ 10 phút trước mưa (`T_RAIN0`). θ đổi sang điểm phần trăm (×100).

## 3. Dữ liệu đo và cửa sổ

- **Nạp file** như `run_m6.py` (bản chép trong `validation/guangdong/m6_physics_pwp/` của fork, SHA256 trong `SHA256SUMS`):
  - thứ tự cột PWP của sandstone là 1, 3, 2, 4, 5;
  - cột VWC k ứng với cảm biến PWP k.
- **Lấy mẫu 1 phút:** trung bình theo phút của chuỗi gốc, để khớp bước 1 phút của hộp đất. Đây là điểm khác M6, vốn dùng bước 10 s.
- **Cửa sổ** theo đúng quy tắc của M6, áp lên chuỗi 1 phút:
  - T1 (granite): 0–280 phút;
  - T2 (sandstone): với mỗi cảm biến, từ 0 tới thời điểm sớm nhất trong ba điều kiện: 90 phút; VWC giảm hơn 5 điểm dưới cực đại tính tới lúc đó; hoặc VWC < 5 %.
- **θ0 và u0:** trung bình của 2 phút đầu.

## 4. Mô hình

**Đầu vào nhân quả**, dùng chung cho mọi mô hình và cả hai nguồn:
- d = θ − θ0, tính bằng điểm, chia 10;
- S, độ ướt tương đối, định nghĩa như M6: S = clip((θ − θ0) / (max θ tới lúc đó − θ0), 0, 1) khi max θ − θ0 ≥ 3 điểm, ngược lại bằng 0.

Không dùng thời gian làm đầu vào, vì lịch thời gian của hộp đất khác lịch của máng.

**Mục tiêu:** Δu = u − u0, đơn vị kPa.

**Mạng** (cố định, không dò siêu tham số):
- GRU 1 lớp, 16 đơn vị, đầu tuyến tính;
- nhìn lại 60 bước (60 phút), đệm 0 trước t = 0;
- 5 seed [17, 29, 41, 53, 67]; dự đoán là trung bình 5 seed.

| mã | huấn luyện | vai trò |
|---|---|---|
| **L-Z** | chỉ hộp đất. Adam lr 1e-3, batch 256, tối đa 50 epoch, dừng sớm (patience 5) theo 20 % kịch bản giữ lại | zero-shot, đo khoảng cách sim-to-real |
| **L-F** | L-Z, rồi fine-tune toàn mạng trên sườn huấn luyện (mọi cảm biến trong cửa sổ). Adam lr 1e-4, đúng 20 epoch | ứng viên chính |
| **NoSim-L** | cùng mạng, khởi tạo ngẫu nhiên, chỉ học trên sườn huấn luyện. Adam lr 1e-3, đúng 50 epoch | tách phần đóng góp của mô phỏng |

**Đối thủ**, fit trên sườn huấn luyện, chấm ở bước 1 phút:
- B0: giữ nguyên, Δu = 0;
- B1: hồi quy tuyến tính Δu theo θ − θ0;
- M6@1min: đúng mô hình và code của M6, với DT = 1 phút, cùng cận và cùng 3 điểm khởi đầu;
- B2 (GBR): chỉ báo cáo.

## 5. Đánh giá và kết luận

- Chiều A: fit trên T1, dự đoán T2. Chiều B: fit trên T2, dự đoán T1.
- Chỉ số: RMSE của Δu, gộp mọi cảm biến và mọi mẫu trong cửa sổ đích, kèm bảng theo từng cảm biến.

| kết luận | điều kiện |
|---|---|
| `L_PASS` | ở **cả hai** chiều: RMSE(L-F) < min(B0, B1, M6@1min) **và** RMSE(L-F) < RMSE(NoSim-L) |
| `L_PARTIAL` | L-F thắng min(B0, B1, M6@1min) ở đúng một chiều. Ghi rõ chiều đó L-F có thắng NoSim-L không |
| `L_FAIL` | mọi trường hợp khác |

Hai thí nghiệm không đủ để tính CI. Mọi kết luận ở đây chỉ là mô tả.

**Câu viết sẵn cho `L_FAIL`:** "Huấn luyện trước trên mô phỏng hộp đất không giúp dự đoán ΔPWP của máng thật tốt hơn mô hình vật lý 3 tham số (M6) hay các đối thủ đơn giản."

## 6. Luôn báo cáo

- **R1, cận trên trong mô phỏng:** RMSE của L-Z trên 20 % kịch bản giữ lại và trên 6 kịch bản gốc. Ghi rõ: "kiểm code; PWP của M3 là hàm của θ, nên dự đoán PWP từ θ trên hộp đất không phải là kiểm chứng (m13_3, F5)."
- **Khoảng cách sim-to-real:** L-Z trên T1 và T2 so với R1, kèm tỉ số giữa biên độ dự đoán và biên độ đo được.
- **Hiệu chỉnh k phút** (thiết kế gốc của pwp3_L, chỉ báo cáo): với k ∈ {5, 10, 20}, L-Z cộng offset bằng trung bình phần dư trong k phút đầu của từng cảm biến, chấm trên phần còn lại của cửa sổ, so với B1 hiệu chỉnh cùng cách. Kỳ vọng: offset gần 0, vì Δu ≈ 0 trước khi đất ướt.
- **Đối chiếu với M6 ở 10 s:** M6@1min so với số đã chốt của M6 (A 0,536, B 0,621). Đây không phải phép tái lập, vì khác bước thời gian.

## 7. Đầu ra và quy ước

- **Code:** `experiments/pwp/pwp4_L/run_pwp4_L.py`, chạy trên nhánh `pwp4-sim-ai`. Chỉ dùng numpy, pandas, scipy, scikit-learn, torch và `m13_3_box_reimpl`. Đường dẫn dữ liệu Zenodo truyền vào bằng tham số.
- **Kết quả:**
  - thư mục `results/pwp4_L/`;
  - gate: `artifacts/gates/pwp4_L_gate_result.json`;
  - bảng từng cảm biến: `artifacts/gates/pwp4_L_per_sensor.csv`;
  - báo cáo và deviation: `artifacts/decisions/pwp4_L_report.md`, `pwp4_L_deviations.md`;
  - `artifacts/hashes/pwp4_L_environment.json`.
- Mỗi dòng của mỗi bảng có cột `provenance`.
- Không commit dữ liệu Zenodo, trọng số hay `results/`. Text dùng LF.

## 8. Giới hạn (chép nguyên vào báo cáo)

- Hai thí nghiệm máng trong phòng thí nghiệm; không phải kiểm chứng ngoài thực địa.
- T1 và T2 đã được nhìn ở M6 và M5-E. Không còn phép kiểm định mù nào.
- Hộp đất và máng khác nhau về cường độ mưa, thời gian mưa và biên độ PWP (m13_3: hộp đất là một miền riêng).
- PWP của mô phỏng là hàm của θ trễ. Nếu L-F thắng, phần thắng có thể chỉ là tham số trễ học từ mô phỏng, tức điều M6 đã có.
