# pwp4_0: AI học trên mô phỏng HYDRUS, kèm hiệu chuẩn định kỳ (AI-R), so với B1-R

Ngày 30/11/2026. Đây là kế hoạch đăng ký trước, viết trước khi chạy bất kỳ phần nào dưới đây. Sau khi commit, không sửa plan này. Mọi khác biệt so với plan ghi vào `artifacts/decisions/pwp4_0_deviations.md`.

Nhãn nguồn:
- mô phỏng HYDRUS là `SIMULATED_SENSOR`;
- D2, Mukilteo và BALT1 là `THIRD_PARTY_SENSOR`.

Đây là nguyên mẫu nghiên cứu. Không có tuyên bố dự báo, cảnh báo hay triển khai.

## 1. Câu hỏi và vì sao chạy lại

**Câu hỏi.** Mô hình A-R đã học trên mô phỏng HYDRUS ở pwp3_1b. Khi dùng nó cùng lịch hiệu chuẩn định kỳ R(7, 3, 60), nó có tốt hơn B1-R(7, 3, 60), tức chỉ hiệu chuẩn định kỳ trên hồi quy VWC, không?

Đây là giả thuyết H5 của `pwp3_0_amendment_A1.md` (A1.4). H5 chưa bao giờ được kiểm, vì nhánh AI dừng ở G-sim của pwp3_1b với nhãn `SIM2REAL_STOPPED_SIM`.

**Đây là ngoại lệ có đăng ký trước đối với cổng dừng đó.** A1.0 ghi: "Đây là lần sửa thiết kế duy nhất của nhánh AI". pwp4_0 không sửa pwp3_0 hay A1, và không đổi kết luận `SIM2REAL_STOPPED_SIM` của pwp3_1b. pwp4_0 là một bước mới, chạy vì Quynh muốn có số đo của nhánh AI trên dữ liệu thật (30/11/2026). Báo cáo phải ghi câu: "pwp4_0 chạy A-R dù A-R không qua G-sim (d) ở pwp3_1b; mọi kết quả là thăm dò."

**Bằng chứng có sẵn, đều nghiêng về không đạt:**
- G-sim (d): hoán vị VWC theo thời gian chỉ làm RMSE của A-R tăng 23 % (cần ≥ 50 %). Nghĩa là A-R ít dựa vào VWC.
- Trên mô phỏng, A-R thắng B1 ở đất mịn nhưng thua ở đất thô. Ví dụ ở cát: A-R 3,87 kPa, B1 2,00 kPa.
- Trên D2 (k = 7), A-K, tức GRU học chỉ trên mô phỏng, có RMSE 52,01 kPa, còn B1 là 34,47 kPa. A-RK, fine-tune trên D2, là 43,91 kPa.

**Dự đoán trước:** khả năng cao nhất là `SIM_AI_NO_GAIN_DEV` hoặc `SIM_AI_NOT_BETTER`. Kết quả nào cũng được viết như nhau.

## 2. Không đổi gì so với pwp3_1b

- **Bộ mô phỏng:** giữ đúng bộ pwp3_1 (635 cột chạy được; 512 TRAIN, 123 HOLDOUT). Không chạy lại HYDRUS.
- **Trọng số:** dùng `results/pwp3_1b/work/AR_s{17,29,41,53,67}.pt` đã có. Không huấn luyện lại A-R.
- **Code:** dùng `experiments/pwp/pwp3_1b/ar.py` và các hàm chấm của `run_pwp3_1b.py`. Những thứ sau giữ như A1: `KS`, `LAMBDAS = [0; 0,25; 0,5; 1]`, `periodic()` và tập ô chung trừ các cửa sổ quay lại của R(7, 3, 60).
- **Đối thủ và chỉ số:** B1 A7, RMSE kPa, cắt dự đoán về [−100; 0], bootstrap khối 1 000 lần, seed 17, ghép cặp, và biên m = 2 kPa.
- **259 ô gắn cờ `psi_sign_flag` của m13_3a1** (259 trên 98,9 triệu ô, thuộc 26 cột có trễ) không được bỏ khỏi trọng số đã học. Báo cáo ghi tỉ lệ này và không huấn luyện lại vì nó.

Nếu thiếu file trọng số, hoặc chạy lại G-sim (c) không ra 5,6276 kPa (sai khác tương đối ≤ 1e-6), thì **dừng**. Không huấn luyện lại để cho qua.

## 3. Bước D: phát triển trên D2 (đã xem, khám phá)

Chia dữ liệu như pwp3_1b: bỏ một trạm, 52 chuỗi, 17 trạm.

1. **Chấm A-R** với mọi λ và mọi k, cùng các giao thức R(k, r, T), trên cùng tập ô với Bảng 1–2 của pwp3_1b.
2. **NoSim-R** (chỉ báo cáo): cùng GRU, học phần dư B1 trên các trạm D2 còn lại của từng fold, với cùng lưới λ. Mục đích là tách phần đóng góp của mô phỏng.
3. **Chọn λ** theo A1.3 bước 1: lấy λ có RMSE thấp nhất ở W-fix(7); nếu hai giá trị chênh nhau < 0,5 kPa thì chọn λ nhỏ hơn.
4. **Cổng G-dev (A1.3 bước 3):** RMSE(A-R, k = 7) < RMSE(B1, k = 7) trên D2, và λ ≠ 0.
   - Nếu không đạt: kết luận `SIM_AI_NO_GAIN_DEV`. Viết báo cáo với Bảng D, và không chạy bước E.
5. **Bảng D** (luôn báo cáo):
   - RMSE và CI 95 % của B1, A-R(λ đã chọn) và NoSim-R, theo k ∈ {2, 3, 5, 7, 14};
   - B1-R và AI-R theo bốn giao thức R;
   - Δ5,D2 = RMSE(AI-R(7, 3, 60)) − RMSE(B1-R(7, 3, 60)), kèm CI 95 %.
   - Δ5,D2 bị lạc quan, vì λ được chọn trên chính D2. Nó chỉ dùng để mô tả, không tạo kết luận.

**Đóng băng** (chỉ khi qua G-dev), commit trước khi chạy bước E. Commit gồm:
- λ đã chọn;
- SHA256 của 5 file trọng số;
- Bảng D;
- manifest theo bất biến 7: đường dẫn và SHA256 của bộ mô phỏng, danh sách đầu vào theo thứ tự (8 đầu vào của A-K cộng kênh B1(k)), và phép kiểm số đầu vào của mạng khớp với số đầu vào.

## 4. Bước E: Mukilteo và BALT1 (một lần, sau khi đóng băng)

Đây là dữ liệu "đã thấy, mô hình chưa thấy". B1-R đã chạy trên hai bộ này ở pwp3_2 và pwp3_4, nhưng A-R thì chưa. Vì vậy bước E **không phải** kiểm định xác nhận.

- Dùng lại đúng chuỗi, ngày 0, QC, tập ô và cách cắt của `run_pwp3_2.py` (Mukilteo) và `run_pwp3_4.py` (BALT1).
- **Tái lập trước khi chấm AI.** RMSE gộp của B1-R(7, 3, 60) và B1 W-fix(14) phải ra lại 12,99 / 26,25 kPa (Mukilteo) và 20,16 / 35,79 kPa (BALT1), sai khác tương đối ≤ 1e-6. Nếu không ra lại: dừng.
- AI-R dùng λ đã đóng băng. Không chọn lại gì.
- **BALT1 không có mưa** (pwp3_4 D-a: mưa đặt bằng 0). A-R có 4 kênh mưa, nên trên BALT1 nó chạy ngoài miền huấn luyện. Vì vậy BALT1 **chỉ báo cáo**, không vào kết luận.

**Kết luận** (Mukilteo có 5 chuỗi trên 2 đơn vị, nên chỉ mô tả, không tính CI, như pwp3_2):

| kết luận | điều kiện |
|---|---|
| `SIM_AI_BETTER_DIRECTION` | Trên Mukilteo: Δ5 gộp = RMSE(AI-R(7, 3, 60)) − RMSE(B1-R(7, 3, 60)) ≤ −2 kPa, **và** Δ5,i < 0 ở ≥ 4/5 chuỗi |
| `SIM_AI_NOT_BETTER` | mọi trường hợp khác |
| `SIM_AI_NO_GAIN_DEV` | không qua G-dev ở bước D |

**Câu viết sẵn:**
- `SIM_AI_BETTER_DIRECTION`: "Trên Mukilteo, AI học từ mô phỏng, kèm hiệu chuẩn định kỳ, có RMSE thấp hơn hiệu chuẩn định kỳ trên hồi quy VWC. Đây là mô tả trên 2 đơn vị, chưa xác nhận thống kê."
- Hai kết luận còn lại: "AI học từ mô phỏng HYDRUS không tốt hơn hiệu chuẩn định kỳ trên hồi quy VWC (B1-R(7, 3, 60)). Đóng góp vẫn là quy trình đo, không phải AI."

## 5. Khoảng cách sim-to-real (luôn báo cáo)

| mức | tập | mô hình | ghi chú |
|---|---|---|---|
| R1, cận trên trong mô phỏng | 123 cột HOLDOUT | A-R(λ đã chọn), k = 14, bật nhiễu và tắt nhiễu | ghi "cận trên trong mô phỏng", chỉ là kiểm code |
| R2 | D2 | A-R W-fix(14) và AI-R(7, 3, 60) | dữ liệu phát triển, đã xem |
| R3 | Mukilteo (và BALT1, chỉ báo cáo) | như R2 | đã thấy dữ liệu, mô hình chưa thấy |

Báo cáo ghi các hiệu R2 − R1 và R3 − R1, tính bằng kPa, kèm B1 trên cùng tập để đối chiếu. Nếu bước E không chạy, R3 để trống và ghi lý do.

## 6. Chỉ báo cáo

- Kết quả theo loại cảm biến và theo độ sâu trên D2.
- G-sim (d) chạy lại với λ đã chọn: mức tăng RMSE khi hoán vị VWC.
- RMSE theo cấp hạt trên HOLDOUT.

## 7. Đầu ra và quy ước

- **Code:** `experiments/pwp/pwp4_0/run_pwp4_0.py`, chạy trên nhánh `pwp4-sim-ai`. Nhánh này tạo từ `main` và merge `origin/pwp3-sim2real`; thử merge cho thấy không có xung đột.
- **Kết quả:**
  - thư mục `results/pwp4_0/`;
  - bảng và gate: `artifacts/gates/pwp4_0_metrics.csv`, `pwp4_0_gate_result.json`;
  - báo cáo và deviation: `artifacts/decisions/pwp4_0_report.md`, `pwp4_0_deviations.md`;
  - `artifacts/hashes/pwp4_0_environment.json`.
- Không commit trọng số, dữ liệu thô hay `results/`. Text dùng LF.
- Báo cáo chép nguyên mục 1 ("Dự đoán trước") và câu ngoại lệ ở mục 1.

## 8. Giới hạn (chép nguyên vào báo cáo)

- Mọi bộ số đo thật ở đây đều đã được nhìn trong một bước trước. Không còn phép kiểm định xác nhận nào cho nhánh AI.
- A-R không qua G-sim (d) và ít dựa vào VWC. Nếu AI-R có lợi, phần lợi có thể đến từ mưa và độ sâu, không đến từ VWC.
- Mukilteo có 2 đơn vị, BALT1 có 1 đơn vị và không có mưa. Không có CI cho bước E.
- Bộ mô phỏng thiếu đất sét nặng. Chỉ 25 % số cột có trễ thủy lực, và 26 cột có trễ có ô ψ ≥ 0 chưa giải thích được (m13_3 G4).
