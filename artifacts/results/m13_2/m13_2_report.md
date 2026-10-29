# m13_2 report: phát lại Mù Cang Chải 2017-08-02 bằng tập hợp nút ảo

**Q13_2b: `SPLIT_SENSITIVE`.** Đổi cách chia mưa ngày từ `triangle` sang `uniform24h` làm p_danger theo ngày lệch tới 0,19 (ngày 2017-08-04: 0,44 so với 0,63), vượt ngưỡng 0,10. Chênh số nút phá hủy là 22 so với 27, vẫn trong ngưỡng 6.

Lần chạy:
- G1–G5 PASS. Chạy chính thức **một lần** (2026-10-29, 22 s), sau một lần chạy dev; không sửa code sau dev.
- Plan `8abfbda`; deviation D1–D9 (`86ae13c`).

Thiết lập: 64 nút (seed 12024–12099) × 3 cấu hình (C `triangle`, P `triangle`, C `uniform24h`). Mưa GPM `YenBai_001` 2017-06-15 đến 2017-08-13. Ngưỡng W1 ρ = 10, W3 τ = 0,4.

Provenance:
- mưa GPM, ERA5-Land: `HISTORICAL_REMOTE_SENSING`;
- nút, trạng thái nguy hiểm, lần báo: `SIMULATED_SENSOR`.

Đây là prototype thử nghiệm, không phải hệ thống cảnh báo vận hành.

## Q13_2a (mô tả, không verdict)

Bảng dưới là trung bình theo ngày của tỷ lệ nút còn sống, kèm KTC 95% (bootstrap theo nút, 2000 lần). E là 2017-07-31 đến 2017-08-06 (7 ngày). "Ngoài E" là các ngày còn lại sau 48 h đầu (51 ngày).

| Nhánh | | p_danger | p_w1 | p_w3 |
|---|---|---|---|---|
| C | trong E | 0,39 (0,27–0,50) | 0,11 (0,05–0,17) | 0,01 (0,00–0,03) |
| C | ngoài E | 0,33 (0,25–0,41) | 0,05 (0,04–0,07) | 0,02 (0,01–0,03) |
| P | trong E | 0,77 (0,67–0,86) | 0,41 (0,25–0,56) | 0,08 (0,02–0,15) |
| P | ngoài E | 0,67 (0,59–0,73) | 0,15 (0,13–0,17) | 0,07 (0,05–0,09) |

- **Trong E, nhánh C:**
  - p_danger tăng dần từ 0,09 (31/7) lên 0,60 (6/8).
  - Bách phân vị ERA5-Land 28–100 cm (mùa 2017–2023) đi từ 20 lên 99 (5–6/8).
  - KTC trong và ngoài E chồng nhau.
- **Mức cao nhất của cả cửa sổ** là 0,75, vào ngày 3/7, sau trận 62 mm.
- **Phá hủy ở nhánh C:** 21/22 nút phá hủy trước E (8 trong tháng 6, 13 trong tháng 7). Trong E chỉ thêm 1 nút, nên 43 nút còn sống vào đầu E.
- **Nút có đợt nguy hiểm:** 50/64 ở C, 64/64 ở P.
- Không đợt nguy hiểm nào bắt đầu trong 48 h đầu.

Hình: `m13_2_fig_ensemble.png` có ba dải: mưa GPM; p_danger, p_w1, p_w3 với KTC (nét đứt là nhánh P); số nút đã phá hủy. Nền xám là E.

Kiểm khác:
- **G3:** 3 nút S1 của m13_1 được tái lập đúng, 63/63 giá trị khớp.
- **G4:** mỗi trận cộng lại bằng mưa GPM của ngày đó (sai số ≤ 3e−14 mm). Với `triangle`, trận tràn sang ngày sau, nên tổng theo ngày lịch khác nhau; đó là quy tắc chia của m12_10 (D1).

## Giới hạn (plan mục 5)

- Phá hủy và trạng thái nguy hiểm là của mô phỏng (θ_crit, D_fail), không phải sự kiện thật. m13_2 không kiểm chứng rằng hệ thống báo được trận Mù Cang Chải 2017.
- Một điểm GPM (ô 0,1°). Mưa tại các sườn dốc cụ thể có thể khác nhiều.
- Tỷ lệ nút phụ thuộc dải tham số của simulator (θ_fc 20–65, δ 1,5–7). Đây là tỷ lệ trong tập nút ảo, không phải xác suất sạt lở.
- Thăm dò ngày 29/10 đã cho thấy kết quả gần đúng trước khi viết plan (mục 0).

Phá hủy là của mô phỏng (θ_crit), không phải sự kiện thật. Tỷ lệ là tỷ lệ trong tập nút ảo, không phải xác suất sạt lở.
