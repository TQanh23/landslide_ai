# m14_5 report: AI dự báo FS < 1 trên cảm biến ảo, giới hạn trên trong mô phỏng

**Q14_5a là `AI_BETTER`, Q14_5b là `NOT_TRANSFER`. τ của HGB (chọn trên SELECT ở mức báo sai ≤ FA_WSR = 0,33 lần / 30 ngày) là 0,0068.**

**Dữ liệu huấn luyện.** TRAIN = 2010–2016, cả hai vị trí, cột B1, B2′(150), B2′(300), 126 lần chạy HYDRUS mới (đều `OK`) × 5 nút. Có 606 đợt nguy hiểm theo ô, ở 65 ô, nhưng chỉ đến từ 270 sự kiện mưa riêng biệt (vị trí × ngày): các đợt không độc lập. Theo đất: Rosetta Ks × 1 có 274 đợt, CP Ks × 10 có 301, Rosetta Ks × 10 chỉ 31. Bảng huấn luyện có 2,77 triệu dòng giờ, 1,6 % dòng có f > 0.

**EVAL** (2018, 2020, 2022): 52 ô, 310 đợt theo ô, 1550 đợt × nút. Mỗi mô hình dùng τ riêng, chọn trên SELECT ở cùng mức báo sai với WSR. Trung vị qua ô; KTC 95 % bootstrap theo ô / theo lần chạy HYDRUS (phân tầng (đất, cột)).

| Bộ báo | Chuỗi | Phát hiện (KTC ô; KTC lần chạy) | Đợt × nút bắt được | Lead trung vị (h) | Báo sai / 30 ngày |
| --- | --- | --- | --- | --- | --- |
| WSR κ = 1, r = 80 | đo | 0,74 (0,65–0,80; 0,60–0,80) | 744 / 1550 | 11 | 0,36 |
| **HGB** τ 0,0068 | đo | **1,00** (0,86–1,00; 0,90–1,00) | 965 / 1550 | 21 | **0,53** |
| LR τ 0,0058 | đo | 1,00 (1,00–1,00; 1,00–1,00) | 978 / 1550 | 23 | 0,52 |
| GRU τ 0,0050 | đo | 1,00 (0,93–1,00; 0,93–1,00) | 956 / 1550 | 23 | 0,41 |
| HGB-60R τ 0,0079 | đo | 1,00 (0,87–1,00; 0,85–1,00) | 980 / 1550 | 21 | 0,59 |
| WSR | không nhiễu | 1,00 (0,83–1,00; 0,92–1,00) | 187 / 310 | 11 | 0,38 |
| HGB τ 0,0068 | không nhiễu | 1,00 (0,80–1,00; 0,92–1,00) | 182 / 310 | 20 | 0,30 |

- **So cặp HGB − WSR** (EVAL, đo, theo ô):
  - phát hiện +0,15, KTC ô 0,13–0,19, KTC lần chạy 0,07–0,23;
  - báo sai +0,09, KTC ô 0,08–0,25, KTC lần chạy 0,02–0,28.
  - Đạt cả ba điều kiện của `AI_BETTER` (Δdet ≥ 0,05, cả hai cận dưới > 0, ΔFA trung vị ≤ 0,2). Cận trên KTC của ΔFA vượt 0,2: HGB báo sai nhiều hơn WSR, rõ rệt dù nhỏ (0,53 so với 0,36 lần / 30 ngày).
- **LOSO** (EVAL, ô của đất giữ ngoài; tỷ số = phát hiện LOSO / HGB đầy đủ):
  - Rosetta Ks × 1: 1,03 (23 ô, báo sai 0,32);
  - Rosetta Ks × 10: 0,98 (chỉ 2 ô, báo sai 0,62);
  - **CP Ks × 10: 0,40** (27 ô; LOSO 0,40 so với HGB đầy đủ 1,00; báo sai 0,13).
  - Đất Carsel–Parrish không chuyển được từ hai đất Rosetta (chỉ khác nhau ở Ks), nên Q14_5b là `NOT_TRANSFER`.
- **Theo cột** (phát hiện HGB / WSR; số ô): B1 (8) 0,47 / 0,37; B2′(150) (35) 1,00 / 0,80; B2′(300) (9) 0,32 / 0,25. Báo sai: HGB 0,41–0,54, WSR 0,34–0,41.

**Q14_5c (mô tả).**
- **Nguồn của phần lợi.** HGB-60R (chỉ kênh 60 cm và mưa, cùng loại thông tin với WSR) cho phần lợi như HGB (+0,17 phát hiện, +0,17 báo sai). Vậy phần lợi không đến từ kênh 20/40 cm mà từ cách kết hợp linh hoạt hơn.
- **Chuỗi không nhiễu.** HGB và WSR đều bắt 1,00 và Δdet = 0,00. Phần lợi trên chuỗi đo nghĩa là HGB chịu nhiễu và mất gói tốt hơn luật ngưỡng, không phải thấy được điều WSR không thấy.
- **PR-AUC theo giờ** (nhãn f > 0, tỷ lệ dương 1,8 %): HGB 0,14, LR 0,13, GRU 0,15, HGB-60R 0,13.
- **HGB-6h:** phát hiện 1,00, lead 13 h, báo sai 0,40.
- **τ phụ** (báo sai ≤ 1,0 trên SELECT): HGB phát hiện 1,00 nhưng báo sai trên EVAL 1,19.
- **5 đặc trưng quan trọng nhất** (permutation trên SELECT, tăng log-loss): `rain_1h`, `rain_72h`, `d7_60`, `rain_24h`, `x_60`. Mưa GPM ngày chia đều theo giờ, nên `rain_1h` mang mưa của ngày, không mang mưa trong ngày.

**Cấu hình chính m14_2** (B2′(150), Rosetta Ks × 1, z = 150 cm, c′ = 5, φ′ = 30, β p50; giờ địa phương). Số nút đo bắt được trên 5 và lead trung vị, WSR / HGB:

| Đợt | WSR | HGB |
| --- | --- | --- |
| TT 11/10/2017 05:00 (SELECT) | 5/5, 9 h | 5/5, 21 h |
| TT 25/6/2018 07:00 | 5/5, 17 h | 5/5, 23 h |
| TT 30/8/2018 23:00 | 5/5, 9 h | 5/5, 15 h |
| TT 26/8/2022 07:00 | 3/5, 8 h | 5/5, 23 h |

Hình: `m14_5_fig_episodes.png`.

**Gate và căn cứ:**
- G1–G6 PASS:
  - G1: SHA256 32/32; WSR tái lập `m14_4_cell_metrics.csv` trên SELECT và EVAL, 2916 dòng mỗi tập, sai số ≤ 1e−16, gồm 0,74 / 0,36.
  - G2: MCC 2017 chạy lại trùng m14_2 với sai số 0; |WatBalR| ≤ 0,014 %.
  - G3: các tập không chung năm; seed 150000–151254 không trùng.
  - G4: 21 tên; 60 giờ kiểm nhân quả không đổi; `feature_names_in_` = manifest.
  - G5: `selected.json` ở số thứ tự log 54, ma trận EVAL ở 59.
  - G6: `pytest` 379 PASS.
- Lần chạy: dev 2 lần (lần 1 lỗi code); một lần kiểm đường code trên tập nhỏ, không đọc EVAL (D13); mỗi bước chính thức một lần.
- Plan `7a56c97`; deviation D1–D15.
- Nhãn dữ liệu:
  - `SIMULATED`: h, θ, FS của HYDRUS;
  - `SIMULATED_SENSOR`: chuỗi nút;
  - `HISTORICAL_REMOTE_SENSING`: mưa GPM;
  - `THIRD_PARTY_SENSOR`: dải nhiễu.
  - Xác suất của AI là đầu ra mô hình.

**Giới hạn** (plan mục 6, nguyên văn):

- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định (m14_2). AI học và được chấm trong cùng thế giới đó: kết quả là giới hạn trên trong mô phỏng, không phải hiệu năng thật, và không phải dự báo sạt lở.
- Nhiều ô dùng chung một chuỗi đo, và nhiều đợt nguy hiểm đến từ cùng một trận mưa; các ô và các đợt không độc lập. Bootstrap theo lần chạy giảm nhưng không bỏ được vấn đề này (chỉ 6 lần chạy mỗi tầng).
- Mưa GPM ngày chia đều theo giờ, nên `rain_1h` không mang thông tin trong ngày. Mưa của AI và WSR là chính mưa đầu vào HYDRUS, không có sai số giữa mưa đo và mưa tác động.
- Mưa MCC 2010–2016 là file `YenBai_001` tải trước đây; mưa TT 2010–2016 tải mới. Collection IMERG trên Earth Engine đã đổi giá trị ngày 1 mỗi tháng sau lần tải cũ (m14_2 D17), nên hai vị trí có thể lệch nhau ở các ngày đó.
- Dải nhiễu từ hai nút Pukrongta mùa khô; kênh 20 và 40 cm dùng cùng mô hình nhiễu với 60 cm.
- Nhãn mềm gộp mọi ô của lưới, kể cả ô không bao giờ phá hủy, nên xác suất của AI phụ thuộc cách chọn lưới c′ × φ′ × β × z của m14_2.
- Không QC, health hay fusion. Không độ nghiêng. GRU chỉ là mô tả, cấu hình nhỏ, không tinh chỉnh.

Về giới hạn thứ tư: lần tải này, `YenBai_001` 2010–2016 trùng tuyệt đối file cũ (0 ngày lệch, D2).

Prototype thử nghiệm, không tuyên bố vận hành. **Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật; kết quả là giới hạn trên trong mô phỏng, không phải hiệu năng trên dữ liệu đo.**
