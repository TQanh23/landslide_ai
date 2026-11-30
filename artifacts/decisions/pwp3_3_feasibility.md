# pwp3_3: kiểm khả thi BALT1. Kết luận `PWP3_3_INFEASIBLE`

**BALT1 không đạt G-feas:** chỉ có 1 đơn vị độc lập, trong khi cổng cần ≥ 3. Không viết plan chạy. Kiểm định H4 trong PWP dừng ở mức mô tả (pwp3_2, `DESCRIPTIVE_ONLY`).

Viết 20/11/2026 và chỉ dựa trên metadata (xem `pwp3_3_data_manifest.md`). Chưa đọc giá trị dữ liệu nào, chưa tính RMSE hay thống kê nào.

## Cặp ứng viên
Quy tắc của pwp3_2 D1: cùng cụm hoặc hố, mục tiêu là tensiometer hoặc cảm biến lực hút, Δz ≤ 30 cm.

| cặp | mục tiêu (MPS-1) | VWC (EC-5) | độ sâu | Δz | dãy (giả định theo chỉ số) |
|---|---|---|---|---|---|
| 1 | S1 | M1 | 0,2 m | 0 | 1 |
| 2 | S2 | M2 | 0,4 m | 0 | 1 |
| 3 | S3 | M3 | 0,6 m | 0 | 1 |
| 4 | S4 | M4 | 0,8 m | 0 | 1 |
| 5 | S5 | M5 | 0,2 m | 0 | 2 |
| 6 | S6 | M6 | 0,4 m | 0 | 2 |
| 7 | S7 | M7 | 0,6 m | 0 | 2 |
| 8 | S8 | M8 | 0,8 m | 0 | 2 |
| 9 | S9 | M9 | 0,2 m | 0 | 3 |
| 10 | S10 | M10 | 0,4 m | 0 | 3 |
| 11 | S11 | M11 | 0,6 m | 0 | 3 |
| 12 | S12 | M12 | 0,8 m | 0 | 3 |

- **Ghép theo chỉ số.** Tiêu đề không ghi cột nào thuộc dãy nào. Ghép Si với Mi dựa trên abstract ("collocated") và thứ tự độ sâu lặp lại. Dù ghép cách nào, tất cả vẫn ở cùng một toạ độ.
- **Không thêm cặp nào từ dữ liệu 2016–17.** Các bộ đó không có tensiometer hay cảm biến lực hút: chỉ có piezometer áp lực dương, và chỉ trong 2 tháng.

## G-feas
| điều kiện | ngưỡng | BALT1 | đạt |
|---|---|---|---|
| số cặp ứng viên | ≥ 6 | 12 | có |
| số đơn vị độc lập | ≥ 3 | **1** | **không** |
| số năm thủy văn đủ (theo khoảng thời gian) | ≥ 1 | 5 (WY2012–WY2016; WY2011 bắt đầu muộn, ngày 17/11/2010) | có |

**Vì sao chỉ có 1 đơn vị:**
- Bản phát hành chỉ cho một toạ độ gần đúng chung cho cả ba dãy và không ghi khoảng cách giữa chúng. Theo tiền lệ pwp2_2a, khi tài liệu không ghi khoảng cách thì không tách đơn vị.
- Mọi cảm biến khác của trạm (tổ trên, tổ dưới, máy đo mưa) đều nằm trong khoảng 16 m quanh toạ độ đó. Hai tổ chỉ cách nhau 7,2 m, nhỏ hơn 10 m.

**Các mục chỉ ghi lại, không ảnh hưởng kết luận:**
- **Ngày 0:** mọi chuỗi bắt đầu cùng file, 11/2010 (mùa mưa). Ngày bắt đầu riêng của từng cột chưa kiểm, vì muốn kiểm phải đọc giá trị.
- **Dải đo MPS-1:** khoảng −10 đến −500 kPa theo nhà sản xuất, nên đầu ướt bị chặn quanh −10 kPa.
- **Mưa:** không có mưa cho 2010–2016.

## Những gì không làm
- Không viết `pwp3_3_plan.md` và không chạy kiểm định nào.
- Không mở bài báo đi kèm, vì không mở truy cập.
- Không mở bộ USGS BALT1–3 bão 2022–23 (10.5066/P13T8KQH): bộ này không phải BALT1 2010–16 của plan, và chỉ dài khoảng 4 tuần.
- Không sửa code, kết quả hay báo cáo của pwp3_1b và pwp3_2.
