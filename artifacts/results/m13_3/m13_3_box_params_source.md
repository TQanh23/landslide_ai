# m13_3: nguồn tham số của bản cài đặt lại hộp đất (`BOX_NHAT_REIMPL`)

Phần hộp đất là bản cài đặt lại mô phỏng M1–M5 của Hoàng Khắc Anh Nhật (repo HoangKhacAnhNhat/simulation, commit a11fa63); phương trình, hằng số và kịch bản là của tác giả.

Viết trước khi có code (`experiments/iot/m13/m13_3_box_reimpl.py`). Nguồn chính là tài liệu
`image/Tai_lieu_luong_mo_phong_sat_lo_va_AI_cam_bien_ao.md` (gọi là **TL**, kèm số mục). Chỗ nào TL thiếu chi tiết thì
đọc code ở commit `a11fa63` và ghi file và dòng. Các file code:
- **R12** = `rainfall_moisture_simulation_v2.py` (M1, M2);
- **P3** = `pore_pressure_module_3.py` (M3);
- **M4** = `module_4_motion_model.py` (M4, C1–C4, M5-A, M5-B, M5-D).

Không có mã nào được chép. Không thêm vật lý mới và không đổi hằng số nào.

## 1. Kịch bản và trục thời gian

| Mục | Giá trị | Nguồn |
|---|---|---|
| Ma trận kịch bản | 2 cường độ (20, 40 mm/h) × 3 thời lượng (10, 20, 30 phút) | TL §2, §3.5; R12 dòng 34–38 |
| Mã kịch bản | `LOW_20mmh_{10,20,30}min`, `HIGH_40mmh_{10,20,30}min` | TL §2; R12 dòng 76–77 |
| Bước thời gian | Δt = 1 phút | TL §2, §3.5; R12 dòng 41 |
| Mưa bắt đầu | t_s = 10 phút | TL §2, §3.5; R12 dòng 42 |
| Quan sát sau mưa | 120 phút | TL §2; R12 dòng 43 |
| Trục thời gian M1–M3 | t = 0, 1, …, t_s + T_r + 120 (tính cả hai đầu) | R12 dòng 188–190 (TL không ghi) |
| Độ dài mỗi lần chạy | 140, 150, 160 phút cho T_r = 10, 20, 30 | suy ra từ hàng trên |
| Dòng của bảng tích hợp | t = 1 … t_end. Có t = 0 bị bỏ vì C1 chỉ giữ khoảng chung với trục M4. Tâm cửa sổ M4 đầu tiên ở 0,0825 phút. | M4 dòng 1049–1053 (TL §6.6 không ghi). Kiểm bằng file `Giai_doan_1_Synthetic_Dataset_6_kich_ban.csv` của repo: 900 dòng = 140 + 150 + 160 cho mỗi cường độ. |
| Đồng hồ trong m13_3 | `SIM_ARBITRARY`: t = 0 ứng với 2025-01-01 00:00 UTC | plan m13_3 mục 3 |

## 2. M1: mưa

| Mục | Giá trị | Nguồn |
|---|---|---|
| Cường độ | R(t) = R₀ khi t_s ≤ t < t_s + T_r, bằng 0 ở các thời điểm khác | TL §3.2; R12 dòng 91–102 (nửa khoảng [t_s, t_s + T_r)) |
| Mưa tích lũy | P(t) = Σ_{i ≤ t} R_i·Δt/60 (mm), cộng dồn từ t = 0 | TL §3.3; R12 dòng 105–110 |
| `rain_mm` trong m13_3 | R(t)·Δt/60: lượng mưa của bước tính từ t | R12 dòng 108 ("rate at sample t is interpreted over the following time interval") |

## 3. M2: độ ẩm thể tích θ

| Mục | Giá trị | Nguồn |
|---|---|---|
| Phương trình | dθ/dt = k_in·(R/R_ref)·(θ_max − θ) − k_d·(θ − θ_min) | TL §4.2 |
| Rời rạc | θ_i = clip[θ_{i−1} + Δt·(k_in·R_{i−1}/R_ref·(θ_max − θ_{i−1}) − k_d·(θ_{i−1} − θ_min)), θ_min, θ_max] | TL §4.3; R12 dòng 158–176 (dùng R_{i−1}) |
| θ_min, θ_max, θ₀ | 0,10; 0,45; 0,15 m³/m³ | TL §4.4; R12 dòng 49–51 |
| R_ref | 40 mm/h | TL §4.4; R12 dòng 46 |
| k_in, k_d | 0,025; 0,003 phút⁻¹ | TL §4.4; R12 dòng 52–53 |
| Tốc độ đổi ẩm | sai phân trung tâm, một phía ở hai đầu (`numpy.gradient`, Δt = 1) | TL §4.5 ("sai phân số"); R12 dòng 213 |
| VWC % | 100·θ | TL §4.6 |

## 4. M3: độ ẩm trễ θ_d và PWP dương u

| Mục | Giá trị | Nguồn |
|---|---|---|
| Độ ẩm trễ | θ_{d,i} = clip[θ_{d,i−1} + Δt·(θ_{i−1} − θ_{d,i−1})/τ, 0, θ_max] | TL §5.2; P3 dòng 159–167 |
| θ_{d,0} | = θ₀ của kịch bản (θ ở t = 0) | P3 dòng 50, 150–153 (TL không ghi) |
| τ | 8 phút | TL §5.2, §5.4; P3 dòng 56 |
| Kích hoạt ẩm | W = clip((θ_d − θ_crit)/(θ_max − θ_crit), 0, 1) | TL §5.3; P3 dòng 170–175 |
| θ_crit, θ_max | 0,18; 0,45 m³/m³ | TL §5.3; P3 dòng 54–55 |
| PWP | u_i = clip[u_{i−1} + Δt·(k_g·W_{i−1}·(1 − u_{i−1}/u_cap) − k_r·u_{i−1}), 0, u_cap] | TL §5.4; P3 dòng 177–190 |
| k_g, k_r, u_cap, u₀ | 0,18 kPa/phút; 0,008 phút⁻¹; 8 kPa; 0 kPa | TL §5.4; P3 dòng 51, 57–59 |
| W, tốc độ tạo và giảm ở dòng cuối | tính từ θ_d và u của dòng cuối | P3 dòng 196–207 (TL không ghi) |
| `pressure_generation_active` | W > 0 (không phải nhãn sạt lở) | TL §5.5; P3 dòng 218 |

## 5. M4-A1: tín hiệu IMU kiểu MPU6050

TL §6.1 chỉ cho dạng phương trình, f_s = 10 Hz, tần số 0,7 và 2 Hz và hệ số quy đổi RAW. Mọi hằng số còn lại lấy từ M4.

| Mục | Giá trị | Nguồn |
|---|---|---|
| f_s, Δt | 10 Hz; 0,1 s | TL §6.1; M4 dòng 18–19 |
| Độ dài | 240 phút: **một** chuỗi n = 144 000 mẫu, dùng chung cho cả 6 kịch bản; IMU không phụ thuộc mưa hay PWP | M4 dòng 20, 60; C1 ở M4 dòng 1045–1066 (TL §6.6: "C1 chỉ đồng bộ dữ liệu, không áp dụng quan hệ nhân quả") |
| **Seed của M4** | `numpy.random.default_rng(42)`. Code gốc có đặt seed nên không cần deviation. | M4 dòng 17, 59, 2231 (TL không ghi) |
| Thứ tự rút ngẫu nhiên | (1) pha `uniform(0, 2π, 3)`; (2) nhiễu gia tốc `normal(0; 0,002 m/s², (n, 3))`; (3) nhiễu gyro `normal(0; 0,03 °/s, (n, 3))` | M4 dòng 116, 130–131 |
| Lịch trạng thái | STABLE khi t < 10 phút; WATER_ACCUMULATION khi 10 ≤ t < 180; DEFORMATION khi 180 ≤ t < 230; SLIDING khi t ≥ 230 | M4 dòng 26–31, 81–84 (TL §6.3 chỉ nêu tên 4 trạng thái) |
| Đường chuyển tiếp | s(x; x₀, w) = z²(3 − 2z), z = clip((x − x₀)/w, 0, 1). Biến dạng: x₀ = 180, w = 8 phút. Trượt: x₀ = 230, w = 1,5 phút. | M4 dòng 44–46, 65–70, 88–89 |
| Góc nghiêng φ (°) | 0,15 + 0,05·sin(2πt/180 s) + 4·s_def + 8·s_slide | M4 dòng 92–93 |
| Trọng lực | a_x = g·sin φ, a_y = 0, a_z = g·cos φ; g = 9,80665 m/s² | TL §6.1; M4 dòng 22, 97–99 |
| Biên độ động A (m/s²) | 0,003 / 0,004 / 0,025 / 0,18 theo STABLE / WATER / DEFORMATION / SLIDING | M4 dòng 103–112 (TL: "biên độ thay đổi theo trạng thái") |
| Gia tốc động | a_x,dyn = A·(sin(2πf₁t + p₀) + 0,25·sin(2πf₂t + p₁)); a_y,dyn = A·0,7·sin(2πf₁t + p₁); a_z,dyn = A·0,5·sin(2πf₂t + p₂); f₁ = 0,7 Hz, f₂ = 2 Hz | TL §6.1 (f₁, f₂); M4 dòng 115–120 |
| Gyro (°/s) | g_x = 0,015·sin(2π·0,15t) + 8A·sin(2πf₁t); g_y = dφ/dt + 5A·sin(2πf₂t + p₁); g_z = 0,01·cos(2π·0,1t) + 3A·sin(2πf₁t + p₂); dφ/dt tính bằng `numpy.gradient(φ, Δt)` | TL §6.1 (dạng ω_y); M4 dòng 123–126 |
| Số đọc | a = trọng lực + động + nhiễu; g = gyro + nhiễu | M4 dòng 133–138 |
| RAW | round(a/g·16 384) và round(ω·131), cắt về [−32 768, 32 767], int16 | TL §6.1; M4 dòng 34–35, 141–146 |

## 6. M4-A2: đặc trưng cửa sổ 10 giây

| Mục | Giá trị | Nguồn |
|---|---|---|
| Cửa sổ | N = 100 mẫu liền nhau, không chồng nhau, mẫu k thuộc cửa sổ ⌊k/100⌋ | TL §6.2; M4 dòng 239 |
| Trừ trọng lực | bằng φ tham chiếu đã biết | TL §6.2 |
| Đặc trưng | thời gian trung bình (phút); \|a\| trung bình / g; RMS của \|a_dyn\| / g; Var(\|a_dyn\|) = E[a²] − E[a]², chặn dưới ở 0; RMS của \|ω\|; φ trung bình | TL §6.2; M4 dòng 246–252 |
| Trạng thái cửa sổ | trạng thái của mẫu đầu. Mọi ranh giới (10, 180, 230 phút) trùng ranh cửa sổ, nên cửa sổ nào cũng chỉ có một trạng thái. | M4 dòng 256–262 |

## 7. M4-C1, C2, C4: đồng bộ và liên kết giả thuyết

| Mục | Giá trị | Nguồn |
|---|---|---|
| C1 | Mỗi phút t của M3 nằm trong [t_window,min, t_window,max] nhận đặc trưng M4 nội suy tuyến tính theo thời gian (`m4_*`) và trạng thái M4 của cửa sổ gần nhất. Khi hai cửa sổ cách đều, lấy cửa sổ đầu. | TL §6.6; M4 dòng 1045–1066 |
| C2: chuẩn hóa | D = clip((u − u_onset)/(u_full − u_onset), 0, 1); u_onset = 0,5 kPa, u_full = 3,2 kPa | TL §6.7; M4 dòng 1158–1159, 1184–1190 |
| C2: trễ | A₀ = 0; A_i = A_{i−1} + α_i·(D_i − A_{i−1}); α_i = 1 − exp(−Δt/τ_m); τ_m = 2 phút. Chạy trên cả trục M3, từ t = 0. | TL §6.7; M4 dòng 1160, 1191–1195 |
| C2: đặc trưng | RMS = 0,00052 + 0,002445·A + 0,017430·A²; Gyro = 0,060 + 0,18·A + 1,20·A²; Tilt = 0,15 + 4·A + 8·A² | TL §6.7; M4 dòng 1199–1204 |
| C2: trạng thái | NO_MOTION_RESPONSE khi A = 0; EARLY_RESPONSE khi 0 < A < 0,25; DEFORMATION_RESPONSE khi 0,25 ≤ A < 0,75; SLIDING_RESPONSE khi A ≥ 0,75 | TL §6.7; M4 dòng 1206–1210 |
| C4 | Ghép một-một C1 với C2 theo (kịch bản, phút). Còn lại t = 1 … t_end. | TL §6.8; M4 dòng 1428–1436 |

## 8. M5: nhãn theo quy tắc

| Mục | Giá trị | Nguồn |
|---|---|---|
| M5-A (tức thời, theo thứ tự ưu tiên) | SLIDING khi A ≥ 0,75; ngược lại DEFORMATION khi A ≥ 0,25; ngược lại WATER_ACCUMULATION khi R > 0, hoặc W > 0,01, hoặc u ≥ 0,05 kPa; ngược lại STABLE | TL §7.2 chỉ ghi "theo cấu hình trong code"; M4 dòng 1538–1556 |
| M5-B: điều kiện ướt và khô | wet = (R > 0) ∨ (W > 0,01) ∨ (u ≥ 0,05); dry = (R ≤ 0) ∧ (W ≤ 0,01) ∧ (u < 0,05) | TL §7.3 (dạng); M4 dòng 1679–1680, 1691–1694 (giá trị W_threshold = 0,01, u_threshold = 0,05 kPa) |
| M5-B: chuyển trạng thái ứng viên | STABLE → WATER khi wet. WATER → DEFORMATION khi A ≥ 0,25, ngược lại WATER → STABLE khi dry. DEFORMATION → SLIDING khi A ≥ 0,75, ngược lại DEFORMATION → WATER khi A < 0,15. SLIDING → DEFORMATION khi A < 0,60. | TL §7.3; M4 dòng 1675–1678, 1696–1713 (thứ tự xét trong mỗi trạng thái) |
| M5-B: dwell | Ứng viên khác trạng thái hiện tại phải giữ nguyên liên tục, cộng dồn Δt, đến khi tổng ≥ 2 phút (sai số 1e-12) mới chuyển. Ứng viên đổi thì bộ đếm về 0. Ứng viên trùng trạng thái hiện tại thì bộ đếm cũng về 0. | TL §7.3; M4 dòng 1681, 1737–1754 |
| M5-B: dòng đầu | STABLE, chưa có ứng viên (dòng t = 1) | M4 dòng 1729–1735 |
| Nhãn được chọn | `event_label` = M5-B. M5-A giữ ở cột riêng. | TL §7.5 |
| Thứ tự mã | STABLE 0, WATER_ACCUMULATION 1, DEFORMATION 2, SLIDING 3 | M4 dòng 1682 |

## 9. Những gì không cài đặt lại

M4-A3/A4 (thống kê và kiểm tra nội bộ), M4-B1–B3 (độ nhạy), M4-C3 (chẩn đoán), M5-C (phân tích), M5-D (kiểm toán, chỉ
ghép A và B), LRI (TL §8.5) và nhánh AI đơn đầu vào (TL §9–10). Các phần này không sinh kênh hay nhãn nào cho bảng dữ
liệu. Plan m13_3 không huấn luyện mô hình, nên nhánh AI cũng nằm ngoài phạm vi.

## 10. G3 so với cái gì

Code gốc được chạy đúng một lần trên một bản `git archive a11fa63`, đặt ở `%TEMP%\m13_3_nhat_run`, ngoài repo, để clone
`%TEMP%\m13_3_nhat` không bị sửa. Lệnh chạy: R12, rồi P3, rồi `module_4_motion_model.py --stage ALL`. G3 đọc các file sau
từ thư mục đó và không chép chúng vào repo hay `results/`:
- `results_module_3/module_1_2_3_all_scenarios.csv` (θ, θ_d, W, u, t = 0 … t_end);
- `results_module_4/M4_A1_raw_signals.csv` (IMU 10 Hz);
- `M4_A2_features_10s.csv`;
- `M4_C4_integrated_dataset.csv` (C1, C2);
- `M5_event_dataset.csv`, `M5B_event_dataset.csv` (nhãn).
