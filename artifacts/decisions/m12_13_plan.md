# m12_13 plan: mô phỏng ràng buộc bằng dữ liệu Tây Bắc (ERA5-Land, tính chất đất) và đối chiếu với sạt lở thật (COOLR)

Ngày: 2026-10-22. Plan này được commit và mở PR trước khi viết code m12_13 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_13_deviations.md`, commit trước khi chạy tiếp. Base: `main` tại `dea55c0` (sau khi merge m12_12). Đây là prototype thử nghiệm và không được tuyên bố là hệ thống vận hành (invariant 5). m12_13 phục vụ ĐATN, không thay đổi bài AI4CONS.

Không sửa:
- `src/iot/quality/thresholds.py`;
- M11, m12_1–m12_12 (kể cả các script `run_m12_7…` đến `run_m12_12…`) và kết quả của chúng;
- các tệp dữ liệu trong `satelite_data/data/`.

Không có nội dung LSA. Không đọc `master_dataset/`, Sentinel-2 hay `YenBai_LSA_spatial_dataset.csv`.

Provenance:
- Mưa GPM IMERG, độ ẩm đất và mưa ERA5-Land, tính chất đất: `HISTORICAL_REMOTE_SENSING`. ERA5-Land là tái phân tích, tức đầu ra của mô hình bề mặt, không phải đo đạc.
- Kiểm kê sạt lở COOLR: `HISTORICAL_EVENT`.
- Nút ảo, sự kiện và lần báo: `SIMULATED_SENSOR`.
- Nhiễu cảm biến ước lượng từ nửa TRAIN Pukrongta (`THIRD_PARTY_SENSOR`) như m12_7. Không đọc nửa TEST Pukrongta.

## 0. Vì sao có m12_13

Ở m12_7–m12_12, các tham số đất là giả định chung cho mọi vùng (m12_7 D3/D6):
- θ_r, θ_fc, θ_s rút đều trong khoảng rộng;
- hệ số thoát nước k rút đều, không phụ thuộc điểm.

Ba điểm Yên Bái, Lai Châu, Sơn La chỉ khác nhau ở mưa. Vì vậy hai câu hỏi chưa trả lời được bằng dữ liệu:
- đất từng vùng có phản ứng với mưa như mô phỏng giả định không;
- ngưỡng chọn ở một vùng có dùng được ở vùng khác không.

Ngoài ra, mô phỏng chưa từng được đặt cạnh một sự kiện sạt lở thật nào.

Repo có ba nguồn chưa dùng có thể bù vào:
- ERA5-Land độ ẩm đất ngày, 2017–2023, đúng ba điểm GPM;
- tính chất đất (sét, cát, dung trọng) cho Yên Bái và Sơn La;
- kiểm kê COOLR có ngày sạt lở gần hai trong ba điểm.

Trước khi viết plan, hai chỉ số đã được thử **trên ERA5 (không trên mô phỏng)** để chọn mục tiêu hiệu chỉnh:
- **Thời gian hồi phục một nửa sau trận mưa.** Bị bỏ: mùa mưa gần như ngày nào cũng mưa, nên mỗi điểm chỉ có 1–9 trận cô lập.
- **Thang thời gian nhớ T\*** (mục 2). Được chọn: xác định được ở cả ba điểm, nằm trong lưới, với ρ Spearman 0,63–0,88. T\* ở 28–100 cm là khoảng 4 ngày ở Yên Bái, 9 ngày ở Lai Châu và 10 ngày ở Sơn La.

Phép thử này là lý do chọn chỉ số và được ghi là giới hạn. Chưa có lần chạy mô phỏng nào với thiết kế này.

Câu hỏi:
- **Q13a:** khi đất được ràng buộc bằng tính chất đất và ERA5-Land, các kết luận chính của m12_11/m12_12 có giữ không?
  - tilt bắt gần hết các lần phá hủy với thời gian báo trước ≥ 6 h;
  - mức phát hiện của W1 thay đổi không quá 0,15;
  - dự báo 6 h (W2[G, HGB]) không báo sớm hơn W1 theo Q2′.
- **Q13b:** với đất khác nhau theo vùng, ngưỡng chọn trên VAL của một vùng có chuyển sang TEST của vùng khác được không, với W1, A1 và W3?
- **Q13c (mô tả):** quanh ba ngày sạt lở thật trong COOLR, mô phỏng chạy bằng mưa GPM tại điểm đó có ở trạng thái nguy hiểm nhiều hơn so với cùng thời điểm trong các năm khác không? Mô phỏng có thêm thông tin gì so với chỉ xếp hạng lượng mưa không?

## 1. Dữ liệu đầu vào

| Tệp (trong `satelite_data/data/`) | SHA256 (LF, 16 ký tự đầu) | Dùng cho |
|---|---|---|
| `era5_land_csv/YenBai_001_era5_land_data_crawl_2017-01-01_2023-12-31.csv` | `61ac8e26a278d2e2` | T\*, mục 2 |
| `era5_land_csv/LaiChau_001_…_2017-01-01_2023-12-31.csv` | `5fb7944dec699d3a` | T\* |
| `era5_land_csv/SonLa_001_…_2017-01-01_2023-12-31.csv` | `142ab1f1a7c44630` | T\* |
| `geotechnical_csv/YenBai_001_soil_properties.csv` | `ee2829fd7dd0620c` | tỷ lệ θ_fc/θ_s |
| `geotechnical_csv/SonLa_001_soil_properties.csv` | `b7757b19d47782dd` | tỷ lệ θ_fc/θ_s |
| `landslide_inventory/landslide_events_vietnam_coolr.csv` | `c561c6f16a00492b` | Q13c |
| sáu tệp GPM 2010–2016 và 2017–2023 | như m12_11 | mưa |

Các tệp ERA5 có 2556 dòng. Dòng 2023-12-31 là NaN toàn bộ và bị loại; dòng này nằm ngoài tháng 5–10 nên không ảnh hưởng. Tọa độ các điểm ERA5 trùng với tọa độ GPM.

Không dùng:
- SRTM: tệp `SonLa_001` trùng tọa độ và giá trị với `YenBai_001`, và mô hình biến dạng không có góc dốc;
- `era5_land_daily_soil_weather.csv`: số liệu Hà Nội năm 2025.

## 2. Hai ràng buộc đất (nhánh C)

Mọi lần rút ngẫu nhiên của m12_11 giữ nguyên. Các lần rút mới dùng `np.random.default_rng(40000 + seed)` theo thứ tự cố định: r₂₀, r₄₀, r₆₀, rồi u_k20, u_k40, u_k60.

**C-ĐẤT (tính chất đất).**
- Tính θ_fc/θ_s bằng hàm chuyển đổi Saxton & Rawls (2006) từ sét và cát của hai tệp đất, với chất hữu cơ OM ∈ {1, 4}%. Khoảng tính sẵn là 0,755–0,810.
- Code tính lại khoảng này và G1 kiểm tra nó khớp đến ±0,005.
- Lai Châu không có tệp đất, nên dùng chung khoảng của hai điểm kia.
- Với mỗi độ sâu d: giữ θ_fc,d đã rút, rút r_d ~ U(0,755; 0,810), đặt θ_s,d = min(θ_fc,d / r_d, 98). Từ đó θ_crit = θ_s,60 − δ như cũ.
- Giả định cần ghi trong báo cáo: thang đo % của cảm biến tỷ lệ thuận với độ ẩm thể tích, nên tỷ lệ θ_fc/θ_s giữ nguyên khi đổi thang.

**C-ERA (thoát nước theo vùng).** Hệ số thoát nước được nhân với hai hệ số theo điểm:
- k_d = u_kd × m_site,d, với u_kd ~ U(khoảng k gốc của m12_7);
- m_site,20 = m_site,40 = m_drain;
- m_site,60 = m_deep.

Nhánh C không dùng khoảng k riêng của TEST-out m12_7.

**Thang thời gian nhớ T\*.**
- Chỉ số mưa tiền kỳ ngày: API_T(t) = P(t) + e^(−1/T)·API_T(t − 1).
- T\* là giá trị T trên lưới `np.geomspace(0.5, 60, 61)` ngày làm cực đại ρ Spearman giữa API_T và độ ẩm ngày trong tháng 5–10.
- ERA5: dùng mưa và độ ẩm của chính ERA5, gộp 2017–2023. Lớp 7–28 cm ứng với cảm biến 20 cm, lớp 28–100 cm ứng với 60 cm.
- Mô phỏng: dùng mưa GPM ngày của cửa sổ và độ ẩm thật θ ngày (trung bình 144 ô), không dùng chuỗi cảm biến.
  - API được khởi động từ 30 ngày GPM trước cửa sổ.
  - ρ tính trên chuỗi ghép mọi nút CAL của điểm.
  - Nút phá hủy chỉ đóng góp phần trước t_f.

**Hiệu chỉnh.**
- Mỗi điểm dùng 32 nút CAL (mục 3), chỉ chạy thủy văn, đã áp C-ĐẤT.
- Lưới m = `np.geomspace(0.1, 10, 21)`. Hàm mục tiêu |ln T\*_sim − ln T\*_ERA|; hòa thì chọn m gần 1 hơn.
- Thứ tự tìm:
  1. tìm m_drain (20 cm ↔ 7–28 cm) với m_deep = 1;
  2. tìm m_deep (60 cm ↔ 28–100 cm) với m_drain vừa chọn;
  3. tìm lại m_drain với m_deep vừa chọn.
- Không lặp thêm.
- m ở biên lưới, hoặc |ln T\*_sim − ln T\*_ERA| > ln 1,5, được gắn cờ `CAL_LIMIT` và báo cáo. Đây không phải lỗi; vẫn dùng giá trị tốt nhất.
- Kết quả ghi vào `m12_13_calibration.json`. Code ghi dòng log "CAL done" trước khi sinh bất kỳ nút VAL, TEST, TRAIN hay nút sự kiện nào.
- Báo cáo kèm phép thử độ nhạy (không dùng để chọn m): T\*_ERA tính bằng mưa GPM thay cho mưa ERA5.

**Các nhánh:**

| Nhánh | Đất | Dùng cho |
|---|---|---|
| P | như m12_11 (không đổi) | Q13a, Q13b, Q13c |
| C1 | C-ĐẤT | Q13a (chỉ W1, W3, A1) |
| C | C-ĐẤT + C-ERA | Q13a, Q13b, Q13c |

Mỗi nút được sinh ở cả ba nhánh với cùng seed, cùng cửa sổ mưa và cùng lớp cảm biến. Lớp cảm biến của nhánh C1 và C được rút lại đúng như m12_7, vì chuỗi rng của cảm biến không đổi.

## 3. Nút và mưa

Chỉ số i dùng 24–39 (nhóm VAL/TEST_IN của m12_7) để nhánh P không dùng khoảng k của TEST-out. Seed = base + i.

| Tập | base | Seed | Năm mưa | Số nút |
|---|---|---|---|---|
| CAL | 7100, 7120, …, 7200 | 7124–7239 | 2017–2023 | 96 (32/điểm), chỉ thủy văn |
| TRAIN-G | 3000 (i = 0–23) | 3000–3023 | 2017–2018 | 24, như m12_11 |
| VAL | 7300, 7320, …, 7400 | 7324–7439 | 2019–2023 | 96 (32/điểm) |
| TEST | 7500, 7520, …, 7600 | 7524–7639 | 2010–2016 | 96 (32/điểm) |
| EVENT | 7700, 7720 | 7724–7759 | mục 4 | 32 nút × 3 sự kiện × 14 năm, chỉ thủy văn |

- Các seed này chưa dùng. Đã dùng: 3000–3047, 5000–7047, 8024–8247, 8324–8547; dev 9000+ và 9100+. Dev của m12_13 dùng 9200 + i với năm 2017–2018.
- Gán điểm và năm: trong mỗi tập, xếp nút theo seed; nút thứ k nhận điểm `SITES[k mod 3]` và năm `years[(k // 3) mod len(years)]`. Đây là quy tắc mới để mỗi điểm có đúng 32 nút; quy tắc "năm rồi điểm" của m12_10 không chia đều được theo điểm.
- Cửa sổ 60 ngày bắt đầu từ 1/5 cộng độ lệch `rng(10000 + seed)` trong 0–93 ngày. Mưa tách tam giác bằng `split_rain`/`window_rain` của m12_10, như m12_11.
- TRAIN-G ở nhánh C dùng m theo điểm của từng nút TRAIN-G.
- HGB 6 h được huấn luyện lại cho nhánh C bằng thủ tục m12_11 (`fit_all`, phần G). Nhánh P dùng mô hình m12_11 tái tạo được.
- Tên nút: `V13{nhánh}_{seed}`.

## 4. Sự kiện COOLR (Q13c)

Sự kiện được cố định ở đây. Đó là các ngày có ≥ 50 điểm sạt lở COOLR trong bán kính 25 km quanh điểm GPM:

| Mã | Điểm | Ngày E | Số điểm ≤ 25 km | Nguồn |
|---|---|---|---|---|
| EV1 | YenBai_001 | 2017-08-02 | 718 | Amatya et al. (2022), ảnh Planet |
| EV2 | LaiChau_001 | 2018-06-23 | 343 | Amatya et al. (2022) |
| EV3 | YenBai_001 | 2023-08-05 | 957 | Báo Tin Tức (kiểm kê thủ công) |

Sơn La không có sự kiện nào trong 25 km. G1 đếm lại bảng này.

Thiết kế:
- Cửa sổ kết thúc tại E + 3 ngày (bắt đầu tại E − 56 ngày).
- Cùng cửa sổ lịch được chạy cho mọi năm 2010–2023 tại cùng điểm, với cùng 32 seed, ở nhánh P và C.
- Năm đối chứng là mọi năm trừ năm có sự kiện COOLR trong 50 km và trong ±7 ngày của cùng ngày lịch. Như vậy EV1 và EV3 loại cả 2017 và 2023 (12 năm đối chứng); EV2 loại 2018 (13 năm đối chứng).
- Cửa sổ chấm: W = [E − 2 ngày, E + 1 ngày].
- D(năm) = tỷ lệ nút có θ₆₀ thật ≥ θ_crit tại ít nhất một ô trong W, hoặc phá hủy trong W. Nút đã phá hủy trước W được đếm riêng (F_trước) và không tính vào D.
- Hạng của năm sự kiện = tỷ lệ năm đối chứng có D nhỏ hơn hẳn, cộng nửa tỷ lệ năm hòa.
- Ba đối chứng chỉ dùng mưa GPM, xếp hạng cùng cách: tổng mưa 3 ngày (E − 2 … E), tổng mưa 30 ngày (E − 29 … E), và API với T\*_ERA của lớp 28–100 cm tại điểm.

## 5. Bộ báo và chỉ số

- W1, W2[G, HGB], W3, các quy tắc chọn ngưỡng (`m8.select_thresholds`/`pick`, FA ≤ 0,5/30 ngày trên VAL), chỉ số phát hiện, thời gian báo trước, FA/30 ngày và thời gian báo giả: như m12_11.
- Cách xử lý số đọc 100 là HA (giữ). Không áp biến thể bão hòa S1 của m12_12.
- A1: ngưỡng tuyệt đối chung trên x₆₀ đo, như m12_9, lưới 0–100.
- **Q2′ theo điểm:** "hai nhóm TEST" của m12_8 được thay bằng ba nhóm điểm. W2 EARLIER chỉ khi:
  - mọi điểm có ≥ 5 cặp đều thỏa đủ điều kiện Q2′;
  - có ít nhất 2 điểm như vậy.
  Nếu ít hơn 2 điểm có ≥ 5 cặp thì kết luận là NOT_EVALUABLE.
- **Q13b:** ma trận 3 × 3. Ngưỡng chọn trên 32 nút VAL của điểm A, chấm trên 32 nút TEST của điểm B.
  - Đường chéo là A = B.
  - Khoảng tin cậy 95% của mức phát hiện lấy bằng bootstrap theo nút (1000 lần, `rng(13)`).

## 6. Bảng diễn giải

**Q13a (nhánh C so với P, TEST gộp):**

| Kết luận | Giữ nếu |
|---|---|
| K1 tilt | W3 ở nhánh C phát hiện ≥ 0,9 số lần phá hủy, trung vị thời gian báo trước ≥ 6 h |
| K2 W1 | \|phát hiện W1 (C) − phát hiện W1 (P)\| ≤ 0,15 |
| K3 dự báo | kết luận Q2′ của W2[G, HGB] so với W1 giống nhau ở P và C |

- Giữ cả ba: UNCHANGED.
- Giữ một hoặc hai: PARTLY_CHANGED, kèm tên kết luận đổi.
- Không giữ cái nào: CHANGED.
- Báo C1 cạnh C để tách phần do tính chất đất và phần do ERA5.

**Q13b (nhánh C, cho từng bộ báo W1, A1, W3):**
- TRANSFERS: với mọi cặp A ≠ B, phát hiện(A→B) ≥ phát hiện(B→B) − 0,15 và FA/30 ngày (A→B) ≤ FA(B→B) + 0,1.
- NOT_TRANSFER: có ít nhất một cặp vi phạm. Liệt kê các cặp.
- Báo nhánh P cạnh nhánh C. Nếu P chuyển được mà C không, sự khác biệt đất theo vùng là nguyên nhân.
- Nếu khoảng tin cậy của đường chéo rộng hơn 0,3, ghi kết luận là mô tả.

**Q13c (nhánh C, từng sự kiện):**
- SIM_HIGH: hạng D của năm sự kiện ≥ 0,8.
- Tổng hợp: CONSISTENT nếu ≥ 2/3 sự kiện SIM_HIGH; nếu không thì NOT_CONSISTENT.
- ADDS_OVER_RAIN nếu hạng D lớn hơn hạng của cả ba đối chứng mưa ở ≥ 2/3 sự kiện; nếu không thì RAIN_EXPLAINS.
- Với 3 sự kiện, đây là mô tả, không phải kiểm định thống kê.

## 7. Giới hạn đã biết trước

- ERA5-Land là đầu ra mô hình (ô khoảng 9 km, theo ngày). Khớp T\* chỉ làm phản ứng của mô phỏng giống một mô hình khác, không giống đất thật tại một mái dốc.
- Ngày COOLR có độ bất định. Sự kiện 2023-08-05 lấy từ báo chí và có thể là ngày đưa tin. Kiểm kê chỉ phủ 2017, 2018 và 2023, nên năm đối chứng không có trong COOLR không có nghĩa là không có sạt lở. Mưa GPM tại một ô 0,1° có thể bỏ sót mưa cục bộ.
- Mô phỏng chỉ là bộ lọc mưa qua ba bể chứa, nên Q13c có thể chỉ lặp lại hạng của mưa. RAIN_EXPLAINS là kết quả có thể xảy ra và vẫn được báo.
- Năm TEST 2010–2016 đã được nhìn ở m12_11/m12_12. Các chỉ số trên ERA5 đã được thử trước khi viết plan (mục 0).
- Mỗi điểm có 32 nút TEST, nên mức phát hiện theo điểm có sai số lớn; xem quy tắc bootstrap ở mục 6.

## 8. Gate

- **G1 dữ liệu:**
  - SHA256 LF của các tệp mục 1 khớp, và các tệp không đổi so với git;
  - ERA5 có 2556 dòng, chỉ dòng 2023-12-31 có NaN;
  - GPM kiểm như m12_11;
  - bảng sự kiện mục 4 đếm lại khớp;
  - khoảng θ_fc/θ_s tính lại khớp đến ±0,005.
- **G2 tái tạo:**
  - nhánh P trên các nút m12_11 tái tạo `m12_11_warning_events.csv` với ngưỡng `m12_11_thresholds.json` (so NaN-aware, cùng thứ tự cột và dtype);
  - đường code nhánh C khi tắt cả hai ràng buộc cho ra nút giống hệt nhánh P.
- **G3 vật lý:** mọi kiểm tra cân bằng nước và biên trong `hydrology` đều qua ở cả ba nhánh; θ_s ≤ 98.
- **G4 thứ tự:**
  - "CAL done" và `m12_13_calibration.json` có trước mọi nút khác;
  - CAL không đọc năm 2010–2016, không đọc COOLR;
  - `m12_13_thresholds.json` và dòng log "TEST warning evaluation starts" có trước khi chấm TEST;
  - Q13c dùng đúng bảng sự kiện của mục 4.
- **G5 seed:** các seed của mục 3 không giao với các khoảng đã dùng (assert).
- **G6 đầu ra:** có báo cáo, gate JSON, và `mirror()` sang `artifacts/results/m12_13/`, `artifacts/gates/`, `reports/`.

## 9. Đầu ra và lịch

- Code: `experiments/iot/m12/run_m12_13_era5_coolr.py`.
  - Import m12_7, m12_8, m12_10, m12_11 (không chép, không sửa).
  - Stage `dev` (seed 9200 + i, năm 2017–2018) và `official`.
- Kết quả trong `results/m12_13/` với tiền tố `m12_13_`:
  - `calibration.json`, `tstar.csv` (ERA5 và mô phỏng theo m);
  - `thresholds.json`, `warning_events.csv`, `summary.csv`;
  - `transfer_matrix.csv`, `event_ranks.csv`;
  - `gate_result.json`, `environment.json`;
  - hình `fig_tstar` và `fig_events`;
  - `m12_13_report.md` (tối đa 2 trang, tiếng Việt).
- Lịch:
  - viết code và chạy dev sau khi nộp bài AI4CONS (sau 25/10/2026);
  - commit code và deviations trước lần chạy chính thức;
  - chạy chính thức một lần.
