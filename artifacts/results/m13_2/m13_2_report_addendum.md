# m13_2 report addendum: runoff theo cách chia mưa

Addendum post hoc, viết sau khi đã có kết quả m13_2; verdict Q13_2b không đổi. Mọi số trong `m13_2_report.md` giữ nguyên.

Code: `experiments/iot/m13/run_m13_2_addendum_runoff.py`. Script sinh lại đúng 64 nút nhánh C của m13_2 (seed 12024–12099), không có seed mới. Trước khi ghi đầu ra, nó kiểm p_danger theo ngày của cả hai cách chia khớp `m13_2_ensemble_daily.parquet` (sai số ≤ 1e−12). Runoff đọc từ `SimNode.params`, theo ghi chú deviation ngày 29/10. Nhãn: `SIMULATED_SENSOR`; mưa `HISTORICAL_REMOTE_SENSING`. Phần này chỉ mô tả, không có verdict.

**Runoff.**

- Với `triangle`, runoff chiếm trung vị 0,27 lượng mưa vào (tứ phân vị 0,18–0,36). Với `uniform24h` là 0,21 (0,10–0,27).
- Runoff mỗi nút: trung vị 179,6 và 104,2 mm; trung bình 176,9 và 122,3 mm. Ở 60/64 seed, tỷ lệ runoff của `triangle` cao hơn (Wilcoxon cặp theo seed, p = 2e−11, mô tả).
- Mưa dồn thành trận ngắn, nên phần vượt khả năng thấm của bể 20 cm chảy tràn nhiều hơn và θ₆₀ tăng ít hơn.
- Kết quả: ở 35/59 ngày mưa, p_danger của `triangle` thấp hơn (dp = p_uni − p_tri > 0), và ngược lại ở 21 ngày. Cả 11/60 ngày có |dp| > 0,10 đều có dp > 0; lớn nhất là 0,19 ngày 4/8.

**Mẫu số.** Số nút còn sống tương đương (43 và 41 đầu E, 31/7), nên chênh p_danger không đến từ mẫu số.

**Đối chiếu với số của prompt.** Số 179,6 và 104,2 mm trong prompt là trung vị runoff, và khớp trung vị của script. Prompt đếm 9 ngày |dp| > 0,10 sau khi làm tròn dp; không làm tròn thì có 11 ngày, vì hai ngày có dp = 0,1004 và 0,1032. Addendum dùng số không làm tròn.

**Giới hạn cho ĐATN.** Trong mô hình bể chứa, cường độ mưa chỉ tác động qua runoff, nên mưa dữ dội lại làm giảm nguy hiểm. Mô hình không có cơ chế áp lực nước lỗ rỗng tăng nhanh, là cơ chế chính của sạt lở do mưa ngắn, cường độ cao. Đây là lý do m14_1 (HYDRUS-1D) cần thiết.

Phá hủy là của mô phỏng (θ_crit), không phải sự kiện thật.
