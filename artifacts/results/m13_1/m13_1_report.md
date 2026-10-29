# m13_1 report: simulator nút và bộ báo W1, W3 trong `src/`

**G1 PASS:** với cùng seed, `src/iot/simulator` cho đúng từng giá trị của script m12_14 (24 nút = 12 seed × nhánh P, C; 432 trường; sai lệch lớn nhất 0, tức bằng nhau tuyệt đối). G1–G5 đều PASS. Chạy chính thức **một lần** (2026-10-29, 44 s), sau một lần chạy dev; không sửa code sau khi xem kết quả dev. Plan `d3313ed`; deviation D1–D11 (`b6ed463`, `c19dcba`).

Provenance:
- mưa GPM: `HISTORICAL_REMOTE_SENSING`;
- nút, sự kiện, lần báo: `SIMULATED_SENSOR`.

Đây là prototype thử nghiệm, chưa kiểm chứng ngoài thực địa, không phải hệ thống cảnh báo vận hành.

| Gate | Kết quả | Quan sát |
|---|---|---|
| G1 tương đương | PASS | 24/24 nút khớp mọi trường: θ, D, X, nhãn, raindrop, tilt, nhiệt độ, độ ẩm không khí, mưa, t_f, tham số. Fixture dựng bằng code m12_14; tham số của chúng khớp `m12_14_sim_params.csv` (D3). |
| G2 vật lý | PASS | 100 nút mới (nhánh C, 3 điểm): không assert cân bằng nước hay giới hạn θ nào bị vi phạm; θ ≤ θ_s; θ_s ≤ 98; 29 nút phá hủy. |
| G3 bộ báo | PASS | 212/212 phép so khớp m12_14 (D7). |
| G4 pipeline | PASS | 6 nút, 44 553 envelope, 0 quarantine. Ở 7 kênh có mô phỏng, số ô MISSING sau QC bằng 3 792 ô mất gói, và giá trị trên lưới bằng giá trị mô phỏng. |
| G5 test | PASS | `pytest tests/`: 115 passed, gồm 15 test mới; smoke test PASS. |

Chi tiết G3, nhánh C, 96 nút TEST:

| Ngưỡng | Bộ báo | Phát hiện | Báo giả |
|---|---|---|---|
| Gộp | W1 (ρ 9) | 148/337 | 90 đợt |
| Gộp | W3 (τ 0,4) | 28/29 | 48 đợt |
| Riêng Yên Bái (D2) | W1 (ρ 10) | 14/100 | FA 0,17/30 ngày |
| Riêng Yên Bái (D2) | W3 (τ 0,4) | 10/11 | FA 0,26/30 ngày |

Ở cả bốn dòng, `src` cho đúng số của m12_14 và không phải chọn lại ngưỡng nào.

## Kịch bản S1 `MCC_2017-08-02`

Điều kiện chạy:
- Mưa: GPM `YenBai_001`, 2017-06-15 đến 2017-08-13 (60 ngày, D6). Mưa ngày 2017-08-02 trong file GPM là 28,6 mm.
- Đất nhánh C Yên Bái (`CALIBRATED`); ngưỡng riêng điểm W1 ρ = 10, W3 τ = 0,4 (D2).
- Điểm GPM cách tâm 1 171 điểm dương Mù Cang Chải của lsa2_5 0,7 km (≤ 15 km), nên giữ tên kịch bản. Phép kiểm chạy trước khi sinh nút.

Phần này chỉ mô tả, không có verdict.

| Nút | W1 bật (UTC) | W3 bật (UTC) | t_f | θ60 lớn nhất / θ_crit |
|---|---|---|---|---|
| S1_9974 | 2017-06-21 00:40 (1 đợt, đến 06-22 03:20) | không | không phá hủy | 72,9 / 80,8 |
| S1_9975 | không | 2017-08-07 16:30 (1 ô) | không phá hủy | 65,6 / 73,8 |
| S1_9976 | 2017-06-21 17:30 (1 đợt, đến 06-22 02:10) | không | không phá hủy | 43,4 / 46,8 |

- Không nút nào có θ60 vượt θ_crit, nên D = 0 và không nút nào phá hủy.
- Quanh 2017-08-02 không có bộ báo nào bật: điểm W1 sau 25/7 lớn nhất là 5–7, dưới ρ = 10.
- Lần W3 bật ngày 7/8 là nhiễu tilt ở đúng ngưỡng, vì D = 0.
- S2 `TT_2017-10-10` bị bỏ vì không có file GPM Trạm Tấu.

Phá hủy là của mô phỏng (θ_crit), không phải sự kiện thật.
