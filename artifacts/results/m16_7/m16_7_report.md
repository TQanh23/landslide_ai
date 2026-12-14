# m16_7 report: R7 chạy song song trên dashboard (thay HGB m14_5)

Gate: G1_MODEL PASS, G2_REPRODUCE PASS, G3_NOT_IN_LEVELS PASS, G4_DASHBOARD PASS. Plan `artifacts/decisions/m16_7_plan.md`, deviation `artifacts/decisions/m16_7_deviations.md`.

Lần chạy hiển thị: `TT_ROSETTA3_Ks1_B2p_150_ET0_2025`, nút k = 0 (seed 160430), năm CONFIRM muộn nhất của cấu hình chính ở TT có đợt FS < 1 ở ô chính (chọn chỉ theo sự thật, plan m16_7 mục 1). τ R7 = 0.027585. R7 không đi vào `fuse()` hay mức hiển thị; dashboard chỉ đọc điểm đã chấm, không nạp mô hình.

**Mốc ở ô chính (mô tả, một nút, một mùa)**

| Bộ báo | t_FS (UTC) | Bật trong 72 h trước | Lead, h | Bật tại t_FS |
| --- | --- | --- | --- | --- |
| WSR_k1_r80 | 2025-09-29 08:00:00 | có | 2,8 | có |
| R7 | 2025-09-29 08:00:00 | có | 2,0 | có |

**Cả mùa**

| Bộ báo | Giờ bật | Giờ bật / 30 ngày | Đợt alarm | Báo sai (ô chính, cách chấm m14) |
| --- | --- | --- | --- | --- |
| WSR_k1_r80 | 64,3 | 9,0 | 3 | 2 |
| R7 | 27,0 | 3,8 | 6 | 5 |

R7 chạy song song với WSR để so sánh. Trong mô phỏng, R7 đạt các điều kiện tối thiểu đã đăng ký trước để chạy song song (m14_11): tỷ lệ nút-mùa có hơn 1 báo sai / 30 ngày là 5,2 % ở R7 và 4,7 % ở WSR, trong biên +5 điểm phần trăm đã đăng ký, và R7 chạy kịp nhịp đo. Ở từng nút, R7 có thể báo sai nhiều hơn hoặc ít hơn WSR. WSR vẫn là luật quyết định mức hiển thị. Kết quả chưa được kiểm chứng ngoài thực địa.

Giới hạn (plan mục 5, nguyên văn):
- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định, không phải sạt lở thật.
- Một nút, một mùa: số trên dashboard là mô tả, không thay kết quả gộp của m14_7, m14_11.
- Lần chạy R7 dùng mưa IMERG; kịch bản `TT_2017` của dashboard dùng mưa ngày chia đều. Hai hình không cùng chuỗi, không so từng ô.
- Nhãn Q14_7a của R7 sát ngưỡng (ΔE_12 +0,0502 so với +0,05). R7 chủ yếu dựa vào mưa (m14_9); mô hình chỉ mưa gần bằng R7 (m14_10, m14_11). Không chuyển được sang đất khác (m14_5).
- R7 không qua QC, health hay fusion; chạy trên chuỗi đo thô như khi học.

Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật. Prototype thử nghiệm, không tuyên bố vận hành.
