# pwp2_1: deviations

KHÁM PHÁ trên dữ liệu đã nhìn (D2, D3, D4). `THIRD_PARTY_SENSOR`. Kế hoạch: `experiments/pwp/pwp2_1/pwp2_1_plan.md`
(commit `775da48`).

## D1. Cổng G-start chưa đạt

Cổng G-start của pwp2_0 (kế hoạch dashboard và GVHD đồng ý) chưa đạt; Quỳnh quyết định chạy pwp2_1 ngày 17/11/2026.

## D2. Định nghĩa ngày 0 (trước khi chạy)

Mục 3.1 viết "ngày 0 = ô đầu tiên của chuỗi có cả mục tiêu và VWC hợp lệ, giống điểm bắt đầu cửa sổ của PA-2". Hai điều
này không trùng nhau. `calib_day0` của PA-2 là ngày UTC đầu tiên có ≥ 80% ô mục tiêu hợp lệ, không xét VWC. Trên 61 chuỗi
E2/E2b, độ lệch (PA-2 trừ ô đầu tiên hợp lệ) có trung vị 7 h và trải từ −69 ngày tới +28 ngày (ba chuỗi Ciales: +23 đến
+28 ngày). Ở các chuỗi lệch âm, cửa sổ PA-2 bắt đầu trước khi có VWC. Phép đo này chỉ đọc mốc thời gian, chưa tính kết quả.

**Quyết định của Quỳnh (17/11/2026):** ngày 0 = thời điểm của ô đầu tiên có cả mục tiêu và VWC hợp lệ. "Ngày lịch" k là
[ngày 0 + k·24 h, ngày 0 + (k+1)·24 h). Kiểm tra tái lập 14 ngày vẫn dùng ngày 0 và mặt nạ của PA-2, đúng như mục 2.

## Ghi chú triển khai (chốt trước khi chạy, không đổi nội dung kế hoạch)

Các điểm kế hoạch chưa nói rõ, chốt như sau trong `experiments/pwp/pwp2_1/windows.py` và `run_pwp2_1.py`:

1. **Biên độ VWC** (W-range, điều kiện K2, n của shrink, cột `vwc_range`) = p95 − p5 của mọi ô VWC hợp lệ trong cửa sổ,
   không cần mục tiêu hợp lệ. Lý do: VWC là số đo luôn có lúc lắp đặt. Phân vị dùng `np.percentile`, nội suy tuyến tính.
2. **W-event:** đợt mưa theo đúng cách nhóm của `splits.rain_events` (≥ 10 mm, khoảng cách ≥ 6 h giữa các ô mưa, mưa hợp
   lệ ≥ 90% trong đợt). Chỉ tính đợt bắt đầu từ ngày 0 trở đi. Khoảng 48 h khô gồm 48 h ngay sau ô mưa cuối của đợt; mưa NaN
   tính 0, như `rain_events`. Cửa sổ dừng ở cuối ngày lịch chứa điểm kết thúc của khoảng 48 h. Nếu khoảng 48 h vượt quá cuối
   chuỗi thì không đếm thêm, và cửa sổ lấy trần 90 ngày với cờ `cap`.
3. **W-split:** điều kiện xét ở các thời điểm t_j = ngày 0 + j ngày, với j = 8…82 (cuối ngày 7 tới cuối ngày 81, nên
   t < ngày 83). Trung bình 24 h là trung bình các ô VWC hợp lệ trong [t_j − 24 h, t_j), nên không trùng cửa sổ 1. Nếu
   cửa sổ 1 không có VWC thì gắn `no_revisit`.
4. **shrink:** b_tn của B1 dùng hệ số góc và trung bình VWC trong manifest PA-2 của fold
   (`results/pwp1_2/manifests/<cfg>__<fold>.json`). Code kiểm rằng hệ số này tái tạo đúng dự đoán B1 đã lưu. b_tn của P1-K
   dùng tham số P1 của PA-2 (`pwp1_2_p1_params.csv`). "Toàn chuỗi" = mọi ô có y và ŷ hợp lệ. Nếu cửa sổ không có ô nào thì
   b_cs = offset rỗng của PA-2 (b0_mean cho B1, 0 cho P1), như `models.calibrate`.
5. **Oracle:** B1-ORACLE_K2 dùng đúng hàm K2, kể cả điều kiện rơi về K, với biên độ VWC tính trên tập ô đánh giá. SS của
   oracle so với B0-ORACLE (trung bình mục tiêu trên tập ô đánh giá).
6. **CI:** bootstrap khối đơn vị (trạm ở E2, hố ở E2b), 1 000 lần rút, seed 17, ghép cặp trên cùng các lần rút
   (`metrics.block_bootstrap`). Báo cáo CI cho RMSE và SS. Bảng chỉ có hàng gộp, không có hàng theo trạm.
7. **Quy tắc chọn, bước 3:** chỉ so ứng viên tốt nhất với ứng viên kế tiếp. Nếu chênh < 1 kPa, chọn ứng viên có trung vị
   số ngày ít hơn. Nếu bằng nhau, chọn theo thứ tự đơn giản. Nếu vẫn hòa (cùng họ, cùng dạng), chọn RMSE thấp hơn.
8. **Cờ mù:** "tỉ lệ thời gian" = tỉ lệ ô của tập ô đánh giá E2 có S ≥ s_b. Ô có S NaN không thuộc tập này, vì P1 cần S.
9. **Độ bao áp lực dương:** dương = mục tiêu > 0,5 kPa (giá trị tuyệt đối, như mục 3.5), kể cả cột piezometer D2. Lưu ý
   PA-2 (A5, v2) dùng mức tăng so với đầu đợt cho D2. Tính trên các ô có mục tiêu và S hợp lệ; số ô dương có S NaN ghi
   riêng. Đơn vị = từng chuỗi: 11 cột piezometer D2 và 2 chuỗi Sitka của E6 (12 đơn vị = 11 trạm D2 + Sitka), cùng các hố
   D3 có ô dương (luôn có SP7).

## D3. Lỗi code ở lần chạy 1: offset tiên nghiệm của P1 là NaN (sửa, chạy lại toàn bộ)

- **Lần chạy 1:** commit `85a48a0`, 11:51–11:54 ngày 17/11/2026, mã thoát 0. Kết quả lưu ở `results/pwp2_1/run1_bug/`.
- **Lỗi:** chuỗi `D2|Toro Negro|dep04|wc2_50cm|suction50` không có ô nào có dự đoán P1, vì S luôn NaN (θ_s − θ_r < 0,01).
  Chuỗi này là chuỗi huấn luyện ở 16/17 fold E2. `b_prior` lấy trung bình trên tập rỗng (NaN), nên trung vị b_tn của P1 là
  NaN ở 16 fold đó. Code chấm điểm lại thay ô NaN bằng −100 kPa và chỉ ghi vào `pwp2_1_errors.csv` (306 hàng = 51 chuỗi ×
  6 ứng viên).
- **Ảnh hưởng:** chỉ 6 ứng viên P1-K shrink trên E2 (chỉ báo cáo, không tham gia chọn). B1 (cả b_tn của B1), B0, P1-K và
  P1-S theo các quy tắc khác, oracle, E2b, cờ mù và độ bao áp lực dương đều không dùng giá trị này.
- **Sửa (commit chạy lại, xem bên dưới):** chuỗi không có ô hợp lệ thì không tính vào trung vị (mean của tập rỗng không xác
  định). Thêm assert b_tn không NaN. Ô NaN trên tập ô đánh giá giờ làm dừng chương trình thay vì bị thay bằng −100.
- **Lần chạy 2 (chính thức):** commit `0539a33`, 11:56–12:00 ngày 17/11/2026, mã thoát 0, `pwp2_1_errors.csv` rỗng,
  không có cảnh báo. Mọi kết quả trong báo cáo lấy từ lần chạy này.
- **Số trước → sau (E2, RMSE gộp kPa / SS):** P1-K shrink(7,1) 68,18 / −0,27 → 32,93 / 0,39; shrink(7,3) 68,18 → 30,73;
  shrink(7,10) 68,18 → 29,59; shrink(14,1) 68,18 / −0,34 → 31,34 / 0,38; shrink(14,3) 68,18 → 28,47; shrink(14,10)
  68,18 → 27,39 / 0,46. MAE vùng ướt 96,15 → 12,35–20,83.
- **Không đổi:** mọi hàng khác của `pwp2_1_candidates.csv` giống hệt từng số. `pwp2_1_paired_diff.csv`,
  `pwp2_1_blind_flag.csv` và `pwp2_1_positive_coverage.csv` giống hệt từng byte. `pwp2_1_windows.csv` chỉ khác ở hai cột
  `b_tn_P1` và `b_P1_K`. Ứng viên được chọn (B1 · W-split(0,03) · K) và s_b = 0,90 không đổi. Kiểm tra tái lập giống hệt.

## Ghi nhận (không phải deviation)

- Chuỗi bị loại (< 30 ngày ô đánh giá): chỉ có `D2|Toro Negro|dep04|wc2_50cm|suction50` (0 ô; không có dự đoán P1).
  E2 còn 52 chuỗi, 2 940 310 ô; E2b đủ 8 hố, 156 439 ô.
- Dự đoán thô dùng lại đúng như PA-2. Hệ số góc B1 trong manifest tái tạo dự đoán đã lưu với sai khác 0. P1 tính lại từ S
  sai khác ≤ 1,7e-12, cùng mẫu NaN.
- Độ bao áp lực dương dùng ngưỡng tuyệt đối 0,5 kPa (ghi chú 9). Với Mayaguez (100% ô dương) và Orocovis (77%), mực
  Lvl có nền > 0,5 kPa, nên con số độ bao không đọc được như áp lực dương thật (A5 dùng mức tăng).
