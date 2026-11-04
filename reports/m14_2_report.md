# m14_2 report: FS mái dốc vô hạn có lực hút trên HYDRUS-1D, hai sự kiện 2017 ở Yên Bái

**Ở cấu hình chính B2′(150) (D16): Q14_2a là `BELOW`, Q14_2b là `PARTIAL`.**

- **Q14_2a:** FS chỉ cắt xuống 1 khi 60 cm đã bão hòa. δ trung vị ≈ 0 điểm phần trăm (−0,004: θ in 4 chữ số, D2), qua 4 lần cắt, đều ở TT.
- **Q14_2b:** TT trúng (FS < 1 lúc 05:00 ngày 11/10/2017, giờ địa phương), MCC trượt. Tỷ lệ ngày khác 0,16 % (4/2576 ngày).
- **Cột B2(150) của plan:** Q14_2a là `BELOW` (9 lần cắt). Q14_2b là `SATURATED`: cả 14 mùa bão hòa đến mặt đất trước cửa sổ sự kiện (D16).

Cấu hình chính: Rosetta Ks × 1, z = 150 cm, c′ = 5 kPa, φ′ = 30° (dải giả định, không tìm được số đo cho đất tàn tích miền núi phía Bắc; D13), β p50 (MCC 22°, TT 30°), ET = 0.

**Lớp Q14_2b; δ trung vị (p10–p90, n lần cắt) ở c′ = 5, φ′ = 30, β p50, ET = 0** (`m14_2_events.csv`, `m14_2_delta.csv`):

| Cột (z) | Rosetta Ks × 1 | Rosetta Ks × 10 | CP Ks × 10 |
| --- | --- | --- | --- |
| B1 (z 100–300 cm) | `MISSED`; không cắt | `MISSED`; không cắt | `MISSED`; không cắt |
| B2(150), nền Ks/100 | `SATURATED`; 0,00 (0,00–0,01; 9) | `MISSED`; 0,00 (1) | `SATURATED`; 0,00 (0,00–0,03; 13) |
| B2(300), nền Ks/100 | `SATURATED`; 0,96 (0,46–4,90; 17) | `MISSED`; không cắt | `SATURATED`; 2,46 (1,89–5,43; 13) |
| **B2′(150), nền Ks/10** | **`PARTIAL`; 0,00 (0,00–0,00; 4)** | `MISSED`; không cắt | `PARTIAL`; 0,00 (0,00–0,00; 2) |
| B2′(300), nền Ks/10 | `MISSED`; không cắt | `MISSED`; không cắt | `MISSED`; không cắt |

**Toàn lưới (648 ô, ET = 0): không ô nào `CONSISTENT`.** Có 479 `MISSED`, 108 `SATURATED`, 43 `PARTIAL`, 18 `UNSPECIFIC`. Mọi ô `PARTIAL` và `UNSPECIFIC` chỉ trúng TT; MCC không trúng ở ô nào trong lưới. Ở c′ = 5, φ′ = 30, β p50, FS khi bão hòa đến mặt đất ở MCC (β 22°) vẫn là 1,01; ở TT (β 30°) là 0,66. Lần chạy ET 2,39 mm/ngày (B2′(150)) cho `MISSED`.

**Q14_2c (mô tả).** Tỷ số I_mô hình / I_tài liệu (Caine; Guzzetti), B2′(150), β TT:

| D (h) | Khô | Ướt |
| --- | --- | --- |
| 1 | không phá hủy (≤ 100 mm/h) | không phá hủy (≤ 100 mm/h) |
| 6 | không phá hủy (≤ 100 mm/h) | 20 mm/h (2,7; 20) |
| 24 | 20 mm/h (4,7; 37) | 5 mm/h (1,2; 9,2) |
| 72 | 5 mm/h (1,8; 15) | 5 mm/h (1,8; 15) |

- Với β MCC (22°) và với B1, không ô R-ID nào phá hủy.
- B2(150) cho kết quả tương tự. Ngoại lệ: khô, D = 24 h là `UNRESOLVED` (I 10 và 20 không hội tụ), và ướt, D = 72 h là 2 mm/h (0,7; 6,0).
- Ở B2′(150), ngưỡng mô hình cao hơn Caine 1,2–4,7 lần và cao hơn Guzzetti 9–37 lần.
- Mưa sự kiện:
  - TT 1 ngày 120 mm (5,0 mm/h trong 24 h), đúng ngưỡng ướt;
  - MCC 1 ngày 28,6 mm (1,2 mm/h).
- **W1** (ρ = 10) không bật trong 72 h trước cả 4 đợt FS < 1 của cấu hình chính (`NOT_ON`).

Hình: `m14_2_fig_events.png` (FS và θ₆₀ quanh hai sự kiện), `m14_2_fig_id.png` (I–D).

**Trạng thái các lần chạy** (`m14_2_run_status.csv`, mỗi cấu hình 14 mùa):

- **R-GPM, không hội tụ (4):**
  - CP Ks × 10 B2(150): 1 (`Error.msg`);
  - CP Ks × 10 B2(300): 3 (2 `Error.msg`, 1 quá 3600 s).
- **R-GPM, `SATURATED`:**
  - Rosetta Ks × 1: B2(150) 14/14, B2(300) 14/14;
  - CP Ks × 10: B2(150) 13, B2(300) 11.
- Mọi cấu hình B1, B2′, Rosetta Ks × 10 và ET đều `OK` 14/14.
- **R-ID:**
  - B2(150): 5 ô không hội tụ (khô, I ≥ 10 mm/h, D 12–48 h) và 4 ô `SATURATED`;
  - B2′(150): 4 ô `SATURATED`;
  - B1: tất cả `OK`.

**Số lần chạy và gate:**

- Dev 1 lần (dừng ở D14); dev bổ sung 2 lần (D16); chính thức 1 lần (3759 s, 459 lần chạy HYDRUS).
- **G1 FAIL** (D17): bản tải lại GPM `YenBai_001` lệch ở 80 ngày (ngày 1 mỗi tháng), lệch lớn nhất 2,2 mm/ngày, tổng 0,9 mm / 7 năm. Đây là sai số của pipeline tải. MCC dùng file `YenBai_001` cũ (cùng ô IMERG); TT dùng file mới.
- **G2–G5 PASS:** tái lập m14_1 với sai số 0; |WatBalR| ≤ 0,114 %; 4 ca FS kiểm tay; `pytest tests/` 199 PASS.
- **Căn cứ:** plan `3c4d4c3`; deviation D1–D18 (`artifacts/decisions/m14_2_deviations.md`); code `experiments/temporal/m14/run_m14_2_slope_fs.py`.
- **Nhãn dữ liệu:**
  - `HISTORICAL_REMOTE_SENSING`: mưa GPM, đất OpenLandMap, độ dốc SRTM;
  - `HISTORICAL_EVENT`: sự kiện Amatya;
  - `SIMULATED`: h, θ, FS của HYDRUS (`SIMULATED_SENSOR` khi đưa vào W1).

**Giới hạn** (plan mục 6, nguyên văn):

- Hai sự kiện, mỗi sự kiện một điểm GPM 0,1° và một ngày. Một phép kiểm với hai sự kiện không đủ để hiệu chỉnh hay đánh giá ngưỡng.
- Đất của một điểm từ dữ liệu toàn cầu, dùng chung cho hai vị trí. c′, φ′ là dải giả định, không phải số đo. Không có lực dính của rễ, không có lỗ rỗng lớn, không có dòng chảy ngang theo mái dốc.
- Mưa GPM ngày chia đều trong ngày, nên cường độ giờ bị làm phẳng. Mưa nửa giờ IMERG để dành cho m12_24.
- Mái dốc vô hạn chỉ hợp lệ khi chiều dài mặt trượt lớn hơn nhiều chiều sâu. Không áp được cho mô hình hộp đất thu nhỏ.
- FS < 1 ngoài cửa sổ sự kiện không chắc là sai: kho Amatya chỉ ghi sự kiện lớn có ảnh vệ tinh. Tỷ lệ ngày khác là cận trên của tỷ lệ báo sai.
- Phá hủy trong m14_2 là của mô hình (FS < 1), không phải dự báo sạt lở.

Prototype thử nghiệm, không tuyên bố vận hành. **FS < 1 là của mô hình với đất và tham số giả định, không phải dự báo sạt lở.**
