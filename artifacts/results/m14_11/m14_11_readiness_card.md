# m14_11 thẻ sẵn sàng (mô phỏng)

Nhãn tổng: **`SHADOW_CANDIDATE_INSILICO`** (Q14_11a `BURDEN_NOT_WORSE`, Q14_11b `LATENCY_FEASIBLE`). đủ điều kiện tối thiểu để chạy song song với WSR trong mô phỏng; không phải sẵn sàng ngoài thực địa.

| Chỉ số (CONFIRM, mức M) | WSR | R7 (RF) | H7 (HGB) | H5 (HGB m14_5) | RR (chỉ mưa) |
| --- | --- | --- | --- | --- | --- |
| Báo sai mỗi nút-mùa: trung vị (p90) | 3 (6) | 3 (5) | 3 (6) | 32 (51) | 3 (5) |
| Nút-mùa nặng (> 1 báo sai / 30 ngày) | 4,7 % | 5,2 % | 8,6 % | 100,0 % | 0,0 % |
| FA gộp / 30 ngày | 0,51 | 0,53 | 0,54 | 5,65 | 0,49 |
| D (tỷ lệ đợt × nút bắt được) | 0,499 | 0,614 | 0,528 | 0,926 | 0,586 |
| Lead trung vị (IQR), h | 6,5 (2,8–17,8) | 6,0 (3,0–18,0) | 5,0 (2,0–19,0) | 31,0 (21,0–49,0) | 4,0 (2,0–15,0) |
| Đợt bắt được có lead ≥ 6 h | 50,7 % | 52,6 % | 49,7 % | 96,0 % | 42,4 % |
| D ở S1 / S0 (cùng họ, học lại theo mức) | 0,650 / 0,636 | 0,587 / 0,621 | 0,471 / 0,356 | n/a / n/a | 0,586 / 0,586 |
| Suy luận 1 dòng, p99 | n/a | 50,0 ms | 129,8 ms | 41,4 ms | 31,7 ms |
| Kích thước | luật, không file | 214,1 MB | 3,6 MB | 3,6 MB | 47,3 MB |
| Vai trò | quyết định cảnh báo | ứng viên song song | nhánh thứ hai | đang chạy song song trên dashboard | mốc chỉ mưa |

Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật. Prototype thử nghiệm, không tuyên bố vận hành. m14_11 đo mức sẵn sàng chạy song song trong mô phỏng, không chứng minh hiệu năng ngoài thực địa.
