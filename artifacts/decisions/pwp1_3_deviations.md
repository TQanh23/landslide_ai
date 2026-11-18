# pwp1_3 (PA-3): deviations

KHÁM PHÁ, thiết kế sau khi thấy kết quả PA-2 (`ea405b2`). Kết luận NOT_VALUABLE của PA-2 không đổi. Plan `3695e35`,
commit chạy `15c19de`. `THIRD_PARTY_SENSOR`.

**Số lần chạy trên dữ liệu thật: 1** (`results/pwp1_3/pwp1_3_run.log`, 11:08–11:55 ngày 2026-11-16, mã thoát 0). Không
có lỗi code, không chạy lại, không đổi cách hiệu chuẩn, cận δ, loss hay phép chia sau khi thấy số. Trước lần chạy, code
tính điểm chỉ được chạy thử trên khung dữ liệu tổng hợp (không đọc dữ liệu thật).

**Kiểm tra tái lập (2.2): đạt, khớp tuyệt đối.** α, n của P1 ở 17 fold khớp `pwp1_2_p1_params.csv` với sai số tương đối
≤ 2,2e-15. Dự đoán thô của B1 và P1 giống hệt PA-2 (sai khác lớn nhất 0). RMSE gộp C = 14: P1 39,0739, B1 31,5605, sai
khác 0,0. Cùng 3 211 927 ô.

## D1. Hàng trùng trong `pwp1_3_paired_diff.csv` (trình bày, không đổi số)

Khi B1\* = B1-K (E2 ở mọi C), hai hàng "P1-S − B1\*" và "P1-S − B1-K" là một phép so sánh, nên nhãn `comparison` lặp lại
"P1-S - B1-K". Cột `B1_star` cho biết biến thể nào là B1\*. Ở E2b, B1\* = B1-F nên hai hàng khác nhau.

## D2. Hình (trình bày, không đổi số)

- `pwp1_3_fig_rmse_by_calib.png`: nhãn "P1-S 40,6" và "B1-F 40,0" ở C = 30 chồng lên nhau. Các số đúng có trong
  `pwp1_3_metrics.csv`. Không vẽ lại.
- `pwp1_3_fig_ts_toronegro.png`: chọn theo quy tắc định trước (90 ngày từ day0 + 14). Trong khoảng đó, chuỗi Toro Negro
  100 cm chỉ có ô thuộc mặt nạ đánh giá ở khoảng 6 ngày (2022-12-03 → 12-09) và vài ô rời. Nguyên nhân là chuỗi đo bị
  thiếu, không phải lỗi code. Không đổi khoảng thời gian sau khi thấy hình.

## Ghi nhận (không phải deviation)

- Có 30 182 ô ở C = 14 (41 581 ở C = 3, 21 911 ở C = 30) thuộc mặt nạ A2 nhưng không có dự đoán P1. Đây đúng là số của
  PA-2 (S không hợp lệ). Các ô này đã bị bỏ cho mọi mô hình ở PA-2, nên tập ô của PA-3 bằng tập ô của PA-2; không có ô nào
  bị bỏ thêm (`dropped_all_vs_pa2_cells` = 0).
- P1-S không chạm `max_nfev` ở fold nào (E2: 21–41 lần gọi hàm; E2b: 62–162).
- Có δ chạm cận ±0,5:
  - khi huấn luyện E2: 1 chuỗi (Toro Negro 100 cm) ở 16/17 fold;
  - khi kiểm tra E2: 20/53 (C = 3), 27/53 (C = 14), 25/53 (C = 30) chuỗi; oracle chỉ 1/53.

  Cận đã chốt trong kế hoạch, không nới.
- E2b: a ≤ 1e-35 ở 8/8 fold (chạm cận dưới), nên bể nước treo không được dùng, giống PA-2.
