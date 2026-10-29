# m14_1 report: đối chiếu thủy văn bể chứa với HYDRUS-1D

**Q14_1 ở 60 cm: `SUPPORTS_C` (SENSITIVE). SENSITIVE là do 3/6 cấu hình không hội tụ, không phải do cấu hình nào ra loại khác.** Với cấu hình chính (Rosetta, Ks × 1), T\*_HYDRUS là 5,06 ngày. Số này gần nhánh C (2,67 ngày; d_C = 0,64 ≤ ln 2) hơn nhánh P (16,7 ngày; d_P = 1,20).

**Nhãn này chỉ đúng với ET = 0, nên không đủ để nói HYDRUS ủng hộ hiệu chỉnh m12_14** (D13, post hoc; nhãn vẫn tính theo plan).

- **ET không cùng điều kiện.** Bể chứa có bốc hơi bề mặt:
  - tối đa 0,9–3,7 mm/ngày khi đất ướt;
  - ET thực trên 32 cửa sổ CAL có trung vị 2,4 mm/ngày (p10–p90: 1,2–3,0).
  - Cấu hình chính của HYDRUS dùng ET = 0.
- **Ở điều kiện gần bể chứa hơn, nhãn đổi.** Lần chạy ET 3 mm/ngày ra T\* 60 cm 10,4 ngày, `SUPPORTS_P`.
- **Biên mỏng ngay ở ET = 0.** d_C = 0,64 sát ngưỡng ln 2 = 0,69.

- **Căn cứ:** plan `d3313ed`, deviation D1–D13 (`artifacts/decisions/m14_1_deviations.md`), code `experiments/temporal/m14/run_m14_1_hydrus.py`.
- **Nhãn dữ liệu:** mưa GPM, đất OpenLandMap và ERA5-Land là `HISTORICAL_REMOTE_SENSING`; θ của HYDRUS và của bể chứa là `SIMULATED`.
- Prototype thử nghiệm, không tuyên bố vận hành, không tính hệ số an toàn.

**Số lần chạy:** dev 1; chính thức 2, cả hai dừng ở G1.

- **Lần 1** (`hCritS` = 1e30, bộ giải mặc định): CP Ks × 0,1 không hội tụ; CP Ks × 1 tràn số (D10).
- **Lần 2** (`hCritS` = 0, thiết lập số học A): 3 cấu hình không hội tụ (D11). Kết quả đọc lại từ thư mục lần 2; không có lần chạy thứ 3.
- **Gate:**
  - **G1 FAIL.** CP Ks × 0,1 hội tụ 0/7 mùa; Rosetta Ks × 0,1 và CP Ks × 1 hội tụ 5/7 mùa. Các cấu hình hội tụ có |WatBalR| ≤ 0,003 %.
  - **G2 PASS.**
  - **G3 PASS** (sai số ≤ 5e−12 mm).
- **CP Ks × 0,1 không hội tụ ở mùa nào.** Đây là một kết quả: với Ks 62 mm/ngày, có 60–79 ngày mỗi mùa mưa vượt Ks.

**T\* (ngày), lần 2, 32 cửa sổ CAL Yên Bái.**

| Nguồn | T\* 20 cm | T\* 60 cm | Loại ở 60 cm |
| --- | --- | --- | --- |
| HYDRUS Rosetta Ks × 0,1 | — | — | không hội tụ (5/7 mùa) |
| **HYDRUS Rosetta Ks × 1 (chính)** | 2,67 | 5,06 | `SUPPORTS_C` |
| HYDRUS Rosetta Ks × 10 | 3,68 | 5,06 | `SUPPORTS_C` |
| HYDRUS CP Ks × 0,1 | — | — | không hội tụ (0/7 mùa) |
| HYDRUS CP Ks × 1 | — | — | không hội tụ (5/7 mùa) |
| HYDRUS CP Ks × 10 | 1,65 | 3,68 | `SUPPORTS_C` |
| Bể chứa P (m = 1) | 1,79 | 16,7 | |
| Bể chứa C (m của m12_14) | 1,30 | 2,67 | |
| ERA5-Land (m12_14) | 1,30 | 3,13 | |

**Mô tả, không có verdict:**

- **Cấu hình đủ 7/7 mùa:** cả 3/3 cùng loại với cấu hình chính.
- **5 mùa hội tụ:**
  - Rosetta Ks × 0,1 (bỏ 2020 và 2023; 23 cửa sổ): 1,65 / 3,98 ngày.
  - CP Ks × 1 (bỏ 2018 và 2020; 22 cửa sổ): 1,53 / 3,13 ngày.
  - Cả hai gần C hơn P, dù so với bể chứa trên 32 cửa sổ hay trên đúng các cửa sổ còn lại.
  - Mùa bị bỏ là mùa có trận mưa lớn làm HYDRUS dừng: mưa ngày lớn nhất trong 2 ngày trước lúc dừng là 45,8–61,5 mm.
- **Lần 1, Rosetta** (`hCritS` = 1e30, không runoff):

  | Ks | T\* 20 cm | T\* 60 cm | Loại ở 60 cm |
  | --- | --- | --- | --- |
  | × 0,1 | 1,65 | 3,39 | `SUPPORTS_C` |
  | × 1 | 2,67 | 5,06 | `SUPPORTS_C` |
  | × 10 | 3,68 | 5,06 | `SUPPORTS_C` |

  Với Ks × 1 và × 10, T\* lần 1 trùng lần 2 trên lưới T. Verdict không đổi.
- **ET 3 mm/ngày** (Rosetta Ks × 1): 3,98 / 10,4 ngày, `SUPPORTS_P` (d_P = 0,48, d_C = 1,36).
  - Cấu hình này không tính vào phép đếm.
  - Nó cho thấy kết luận phụ thuộc vào ET. ERA5-Land không có bốc hơi tiềm năng, nên cấu hình chính dùng ET = 0 theo plan. Mức 3 mm/ngày nằm trong dải ET thực của bể chứa (D13).
- **Hằng số suy giảm và độ trễ đỉnh: không có giá trị.** Không trận nào trong GPM tháng 5–10, 2017–2023 thỏa định nghĩa của plan (≥ 20 mm, 5 ngày sau < 1 mm) (D12).

![θ(t) ở 20 và 60 cm, mùa 2017: HYDRUS Rosetta Ks × 1 và bể chứa P, C trên các cửa sổ CAL](m14_1_fig_theta_2017.png)

**Giới hạn** (plan mục 5, nguyên văn):

- Tính chất đất của một điểm, từ dữ liệu toàn cầu (OpenLandMap qua file geotechnical), không phải mẫu đất thật.
- Cột 1D đồng nhất, không có dòng chảy ngang theo mái dốc, không có lỗ rỗng lớn. Không suy ra ổn định mái dốc.
- HYDRUS-1D cũng là một mô hình, nên kết quả là "hai mô hình độc lập cùng hướng" chứ không phải kiểm chứng bằng đo đạc. Kiểm chứng thật cần số đo từ node lab (ĐATN chương 3) hoặc trạm thực địa.

**Giới hạn thêm (D11):** với biên có runoff, HYDRUS chỉ hội tụ chắc chắn khi mưa ngày thấp hơn Ks rõ rệt.

- Bốn cấu hình đủ 7/7 mùa có Ks ≥ 478 mm/ngày, tức ≥ 4 lần mưa ngày lớn nhất (112 mm).
- Khi Ks xấp xỉ mưa ngày, có mùa dừng và có mùa vẫn chạy hết.
- Vì vậy phép kiểm tra chỉ đủ 7/7 mùa ở các cấu hình Ks lớn của plan. Ở các cấu hình còn lại, nó bỏ đúng các mùa mưa lớn nhất.
