# pwp2_2: deviations

Xác nhận trên USGS Portland West Hills (doi 10.5066/F7KK98XK). `THIRD_PARTY_SENSOR`. G0 = `PASS_TEMPORAL`. **Mọi kết
luận là về khả năng tổng quát theo thời gian ở một sườn ôn đới, không phải chuyển giao giữa các vị trí.** Kế hoạch:
`pwp2_2_plan.md` (A1/A2 `66211de`, A3 trong commit chứa code).

## Ghi chú triển khai (chốt trước khi chạy, không đổi nội dung A1–A3)

1. **A3 trong kế hoạch:** ngoài các mục 1.1–1.6 chép nguyên, mình thêm một câu dẫn ("chỉ dựa trên data card") và câu
   "tổng quát theo thời gian ở một sườn". Cả hai lấy từ chính đề bài.
2. **QC spike của VWC** tính trên giá trị thô, như `spike_mask` của PA-0. Ô ngay sau một ô bị loại vì ngoài dải cũng có thể
   bị loại.
3. **S tính từ ngày 0:** mỗi chuỗi được cắt từ ngày 0, nên min/max 14 ngày đầu và phân vị mở rộng (B.2) đều bắt đầu từ ngày
   0. Đặc trưng mưa của mặt nạ A2 cũng tính trên chuỗi đã cắt; ô đánh giá ở sau ngày 90 nên không thiếu lịch sử mưa.
4. **Huấn luyện ở giờ tròn:** B1 và P1 fit trên các ô giờ tròn của chuỗi huấn luyện, như PA-2. P1 có a = 0 nên ψ tính theo
   từng điểm, và fit trên bản lấy mẫu theo giờ cho đúng phần dư như trên lưới đầy đủ. B0 = trung bình mục tiêu ở giờ tròn
   (đúng như `models.B0`), dùng làm offset khi cửa sổ rỗng.
5. **b_tn của P1-shrink** dùng dự đoán P1 của fold trên toàn bộ chuỗi huấn luyện (lưới 15 phút, từ ngày 0). Chuỗi không có
   ô hợp lệ không tính vào trung vị (A1).
6. **Hệ số góc D2 (phép chia phụ):** cùng ước lượng với `models.B1` (A7: không hệ số chặn, VWC và mục tiêu trừ trung bình
   từng chuỗi), cộng dồn từng chuỗi để tiết kiệm bộ nhớ. Code kiểm với manifest PA-2 fold Adjuntas (50 chuỗi), sai khác
   tương đối < 1e-6.
7. **Số ngày tensiometer:** W-split lấy theo từng chuỗi (14 hoặc 7). W-fix(14) và P1 shrink(14,10) luôn là 14. Oracle không
   có số ngày.
8. **Phạm vi báo cáo trong `pwp2_2_metrics.csv`:** gộp; theo loại cảm biến; một chuỗi cho mỗi cảm biến sức hút; theo từng
   VWC (A3 1.2); theo từng chuỗi. Mỗi phạm vi bootstrap theo khối năm thủy văn của chính nó.
9. **Hình chuỗi thời gian:** năm thủy văn đầu tiên có ô đánh giá của chuỗi được chọn.
10. **Độ bao áp lực dương:** mỗi dòng là một cặp có tensiometer (S phụ thuộc VWC của cặp), kèm cột `tensiometer`. Giá trị
    là số đo sau QC, trước khi cắt; tính trên toàn chuỗi từ ngày 0.

## D1. Lỗi code ở lần chạy 1: hoán đổi RMSE oracle và P1-shrink trong gate (sửa, chạy lại toàn bộ)

- **Lần chạy 1:** commit `0cafaa1`, 14:22–14:36 ngày 17/11/2026, mã thoát 0. Kết quả lưu ở `results/pwp2_2/run1_bug/`.
- **Lỗi:** `rs, rf, ro, rp = (... for c in MAIN)` lấy theo thứ tự MAIN (W-split, W-fix(14), P1-shrink, ORACLE). Kết quả
  là `ro` nhận RMSE của P1-shrink và `rp` nhận RMSE của oracle.
- **Ảnh hưởng:** chỉ trong `pwp2_2_gate_result.json`.
  - Bị sai: `H-B.RMSE_oracle`, `H-B.ratio` và `H-P.RMSE_P1_shrink`. Kiểm tra H-B và vế đầu của H-P cũng dùng giá trị sai.
  - Không bị ảnh hưởng: `pwp2_2_metrics.csv`, `pwp2_2_paired_diff.csv` (gọi ứng viên theo tên), H-A, H-C, cùng `dRMSE` và CI
    của H-P.
- **Sửa:** lấy từng giá trị theo tên ứng viên (commit chạy lại, xem bên dưới).
- **Lần chạy 2 (chính thức):** commit `c0cdbdd`, 14:36–14:50 ngày 17/11/2026, mã thoát 0, không có cảnh báo,
  `pwp2_2_errors.csv` rỗng.
- **Số trước → sau (gate):**
  - `H-B.RMSE_oracle`: 30,08 → 25,61; `H-B.ratio`: 1,000 → 1,174 (vẫn ≤ 1,25, đạt).
  - `H-P.RMSE_P1_shrink`: 25,61 → 30,08 (vẫn < 30,38, nhưng cận trên CI +1,20 > 0, không đạt).
  - Kết luận không đổi: `PROTOCOL_CONFIRMED`, `P1_SHRINK_NOT_CONFIRMED`.
- **Không đổi từng byte:** `pwp2_2_metrics.csv`, `pwp2_2_paired_diff.csv`, `pwp2_2_windows.csv`, `pwp2_2_errors.csv`,
  `pwp2_2_positive_coverage.csv`, `pwp2_2_qc.csv`. `pwp2_2_p1_params.csv` chỉ khác ở cột thời gian fit `p1_seconds`.

## Ghi nhận (không phải deviation)

- **P1:** n chạm cận trên 4,0 (cận của PA-2, giữ nguyên theo A1) ở 46/47 fold. α nằm trong 0,017–0,023 và không chạm cận.
  Không fold nào dừng ở max_nfev.
- Không fold nào bị bỏ (tập huấn luyện 34–43 chuỗi); không chuỗi nào bị loại vì < 30 ngày.
- QC đặt NaN 711 ô của vwc9 và ≤ 47 ô ở mỗi VWC khác; không ô tensiometer hay MPS nào bị đặt NaN.
- Năm thủy văn có ô đánh giá: 10 khối với gộp và tensiometer (WY2008–2017), 8 khối với MPS.
