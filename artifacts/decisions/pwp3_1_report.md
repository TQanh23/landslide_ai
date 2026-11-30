# pwp3_1: bộ mô phỏng, huấn luyện trước và cổng G-sim

**Cổng G-sim không đạt và không tìm thấy lỗi code, nên bước này dừng trước phần phát triển: G-dev không được chạy, không chọn biến thể nào và không đóng băng mô hình (kết luận `STOPPED_AT_G_SIM`; khám phá trên dữ liệu phát triển).** Đây là nguyên mẫu nghiên cứu, không có tuyên bố dự báo, cảnh báo hay triển khai.

Plan: `experiments/pwp/pwp3_0/pwp3_0_plan.md` (commit `1aa55ce`, SHA256 trong `pwp3_1_environment.json`). Các thay đổi so với plan nằm ở `results/pwp3_1/pwp3_1_deviations.md` (D0–D11).

## 1. Đã làm

- **Tái lập B1 W-fix(14) K trên D2 E2** (`pwp3_1_repro_check.csv`): 31,56 kPa trên tập ô PA-2 và 32,44 kPa trên ô chung sau ngày 90, n = 2 940 310. Sai khác tương đối ≤ 2,2e-16, ngưỡng < 1e-3: đạt.
- **Bộ mô phỏng** (`SIMULATED_SENSOR`; D1–D3, D3-bis, D10):
  - HYDRUS-1D 4.x, cột 2 m, mưa theo giờ D2/D3/D4/GPM Yên Bái, trễ thủy lực bằng tùy chọn của chính HYDRUS.
  - 1 200 cột được rút; **635 cột chạy được (53 %)**, gồm 512 cột huấn luyện và 123 cột hold-out. Solver: 541 cột S1, 94 cột S2.
  - Đất sét nặng gần như không hội tụ: silty clay 1/100, clay 2/100, sandy clay 6/100, silty clay loam 7/100, clay loam 39/100.
  - Chỉ 160/635 cột chạy được có trễ thủy lực.
  - Trong bảng Carsel & Parrish, mới hàng clay loam được đối chiếu độc lập (`pwp3_1_sim_params_source.md`).
- **Huấn luyện trước:** GRU(32), cửa sổ 168 h, 5 seed. A-K (8 đầu vào) và A-Z (thêm 5 thông số đất), trên GPU.

## 2. Cổng G-sim (kiểm code, không phải bằng chứng)

| Điều kiện (plan mục 3) | Kết quả | Đạt |
|---|---|---|
| A-K, k = 14, tắt nhiễu: RMSE < 5 kPa | 7,03 kPa | không |
| Bật đủ nhiễu thì RMSE tăng | 6,42 kPa (giảm) | không |

**Sai số trên cột hold-out theo nguồn nhiễu — chỉ giải thích cơ chế** (`pwp3_1_sim_decomposition.csv`):

| Kịch bản | sạch | +offset | +gain | +noise | +drift | +ψ cảm biến | đủ nhiễu |
|---|---|---|---|---|---|---|---|
| A-K RMSE (kPa) | 7,03 | 7,04 | 7,04 | 7,18 | 7,04 | 6,27 | 6,42 |

Trên các cột có bản đối chứng không trễ thủy lực: 7,18 kPa (có trễ) so với 6,61 kPa (không trễ).

**Chẩn đoán (D11, `pwp3_1_gsim_diagnosis.csv`):**
- **Không có lỗi code.**
  - Dịch mục tiêu ±1 h không đổi RMSE.
  - A-Z, cùng pipeline nhưng có vector đất thật, đạt **4,43 kPa**.
- **Check 1 không đạt vì giới hạn thông tin của A-K.** A-K không biết loại đất.
  - Theo loại đất: cát 1,6–2,1 kPa; clay loam 21,3; clay 16,2.
  - Theo khoảng ψ: 3,7 kPa ở (−9, −2]; 17,7 kPa ở (−50, −20].
- **Check 2 không thể đúng với mô hình học từ dữ liệu nhiễu.**
  - Với A-K, kịch bản "tắt nhiễu" là dữ liệu lạ.
  - MPS chặn giá trị ướt ở −9 kPa, còn tensiometer bỏ ψ < −85 kPa, nên mục tiêu từ cảm biến dễ đoán hơn ψ thật.

Plan chỉ cho phép sửa code, không cho đổi thiết kế. Quynh chọn dừng (2026-11-19).

## 3. Chưa làm

- Phát triển trên D2 (leave-one-station-out), D3/D4 và G-dev **không chạy**, nên **không có bảng RMSE theo k trên D2**.
- Không đóng băng mô hình (`models/pwp3/`) và không viết `pwp3_2_plan.md`.
- Mukilteo và BALT1 **chưa tải, chưa mở**, và vẫn để dành.
- Nếu thiết kế lại (ngưỡng G-sim, A-K có thông tin đất, hoặc bộ mô phỏng có nhiều đất mịn hội tụ được), việc đó cần plan hoặc amendment đăng ký trước.

## 4. Rủi ro (plan mục 11, chép nguyên)

- **Lệch miền.** Đường VG của Carsel & Parrish có thể không bao được đất thật (pwp2_2: n chạm cận ở 46/47 fold). Khi đó A-Z rơi về biên, còn A-K chỉ giống P1-K.
- **Trôi.** Hiệu chỉnh lúc lắp đặt không bù được trôi xảy ra sau đó. Đưa trôi vào mô phỏng giúp mô hình không quá tự tin, nhưng không sửa được trôi.
- **Bộ kiểm định nhỏ.** Mukilteo chỉ có khoảng 1 năm ở 2 điểm. Có thể chỉ đạt mức mô tả, khi đó áp dụng mục 7.4.
- **Thời gian.** pwp3_1 tốn nhiều thời gian chạy hơn các bước pwp2. Nếu dashboard ĐATN bị trễ, pwp3 phải nhường. Nếu chỉ kịp tới G-dev thì báo cáo ở mức "khám phá trên dữ liệu phát triển".
- **Mô phỏng hộp đất không dùng được cho nhánh chính** (mục 2). Nếu ĐATN cần nhắc tới mô phỏng của anh Nhật, đặt nó ở nhánh L hoặc ở phần kiểm thử hệ thống.
