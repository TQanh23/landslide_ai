# m12_14 plan: sửa cách tính thang thời gian nhớ T\* theo từng nút, hiệu chỉnh lại thoát nước theo ERA5-Land, chạy lại Q13a và Q13b

Ngày: 2026-10-22. Plan này được commit và mở PR trước khi viết code m12_14 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_14_deviations.md`, commit trước khi chạy tiếp. Base: `main` tại `ad7b80d` (sau khi merge m12_13). Đây là prototype thử nghiệm và không được tuyên bố là hệ thống vận hành (invariant 5). m12_14 phục vụ ĐATN, không thay đổi bài AI4CONS.

Không sửa:
- `src/iot/quality/thresholds.py`;
- M11, m12_1–m12_13 (kể cả `run_m12_13_era5_coolr.py`) và kết quả của chúng;
- dữ liệu trong `satelite_data/data/`.

Không có nội dung LSA.

Provenance như m12_13: GPM, ERA5-Land và tính chất đất là `HISTORICAL_REMOTE_SENSING` (ERA5-Land là đầu ra mô hình); nút ảo, sự kiện và lần báo là `SIMULATED_SENSOR`; nhiễu cảm biến lấy từ nửa TRAIN Pukrongta (`THIRD_PARTY_SENSOR`).

## 0. Vì sao có m12_14

m12_13 (`75bfd24`) hiệu chỉnh hệ số thoát nước bằng T\*. Plan m12_13 mục 2 yêu cầu tính ρ Spearman trên **chuỗi ghép** của 32 nút CAL mỗi điểm. Mỗi nút có θ_fc rút trong khoảng 20–65, nên chênh lệch mức độ ẩm **giữa các nút** lấn át phản ứng với mưa **trong từng nút**. Hậu quả:
- ρ của mô phỏng chỉ 0,06–0,31, trong khi ERA5 đạt 0,63–0,88;
- đường ρ(T) ở 60 cm gần như phẳng;
- T\*_sim ở Yên Bái bằng 60 ngày, đúng mép lưới T;
- cả ba m_deep bị gắn cờ `CAL_LIMIT`.

Như vậy các hệ số m của nhánh C trong m12_13 không mang thông tin từ ERA5. Q13a vẫn đọc được như một phép thử độ bền, nhưng Q13b không trả lời được câu hỏi "khác biệt đất theo vùng có làm ngưỡng không chuyển được không". Lỗi nằm ở plan, không phải ở code: `sim_tstar` làm đúng như plan viết.

Một thử nghiệm nhanh đã được chạy **trước khi viết plan này**, để chắc cách tính mới xác định được T\*:
- seed dev 9324–9439 (i = 24–39 × base 9300, 9320, …, 9400), năm CAL 2017–2023, chỉ chạy thủy văn, đã áp C-ĐẤT;
- không có bộ báo, không có VAL hay TEST;
- dải nhiễu cảm biến là giá trị giả, vì không ảnh hưởng thủy văn.

Kết quả:

| Cách tính (m = 1) | ρ_max 20 cm | ρ_max 60 cm |
|---|---|---|
| Ghép chuỗi (như m12_13) | 0,28–0,35 | 0,22–0,37 |
| Trung vị ρ theo từng nút | 0,73–0,77 | 0,65–0,71 |
| ERA5 trên cùng cửa sổ 60 ngày | 0,68–0,84 | 0,53–0,82 |

T\* theo từng nút ở 60 cm đổi theo m: khoảng 60 ngày ở m = 0,3, 10–55 ngày ở m = 1, 3–4 ngày ở m = 3. T\* của ERA5 tính trên cùng cửa sổ 60 ngày là 1,5–2,9 ngày ở 7–28 cm và 3,7–9,6 ngày ở 28–100 cm.

Thử nghiệm này dùng seed không được dùng lại (mục 3). Nó là lý do chọn cách tính và được ghi là giới hạn.

Câu hỏi:
- **Q14a:** với T\* tính theo từng nút, hiệu chỉnh có đạt ở từng điểm không, và hệ số thoát nước có khác nhau giữa các điểm không?
- **Q14b (lặp Q13a):** với nhánh C đã hiệu chỉnh lại, ba kết luận K1–K3 có còn giữ không?
- **Q14c (lặp Q13b):** ngưỡng chọn trên VAL của một vùng có chuyển sang TEST của vùng khác được không, với W1, A1 và W3? Nếu P chuyển được mà C không, khác biệt đất theo vùng là nguyên nhân.

Q13c (đối chiếu COOLR) không lặp lại. Kết quả `RAIN_EXPLAINS` của m12_13 không phụ thuộc vào cách tính T\*.

## 1. Thay đổi so với m12_13

Chỉ đổi cách tính T\*. Mọi thứ khác giữ như m12_13 và plan m12_13:
- C-ĐẤT: tỷ lệ θ_fc/θ_s 0,755–0,810, rút từ `rng(40000 + seed)`;
- công thức API, lưới T `np.geomspace(0.5, 60, 61)`, lưới m `np.geomspace(0.1, 10, 21)`;
- thứ tự tìm m 3 bước, quy tắc hòa (gần 1, rồi nhỏ hơn, D6 của m12_13);
- bộ báo, chọn ngưỡng, Q2′ theo điểm, ma trận chuyển giao, bootstrap theo nút.

**T\* mới (cho cả mô phỏng và ERA5):**
1. Với mỗi nút CAL, lấy chuỗi độ ẩm ngày trong cửa sổ 60 ngày (mô phỏng: θ thật trung bình 144 ô, chỉ các ngày nằm trọn trước t_f).
2. Với mỗi T, tính ρ Spearman giữa API_T và độ ẩm **trong nút đó**. API khởi động từ 30 ngày trước cửa sổ.
3. Bỏ nút có ít hơn 20 ngày hợp lệ hoặc độ ẩm không đổi (ptp ≤ 1e−6), và đếm số nút bị bỏ.
4. Lấy **trung vị ρ(T) qua các nút** của điểm. T\* là T đầu tiên đạt trung vị lớn nhất; ρ\* là giá trị trung vị đó.

**Mục tiêu ERA5 tính trên cùng cửa sổ.** Với mỗi nút CAL, dùng đúng 60 ngày của cửa sổ đó: độ ẩm ERA5 (7–28 cm cho 20 cm, 28–100 cm cho 60 cm) và API từ mưa ERA5, khởi động 30 ngày. Rồi tính T\*_ERA và ρ\*_ERA như các bước 2–4. Mục tiêu này không phụ thuộc m, nên được tính một lần cho mỗi điểm.

T\*_ERA trên toàn chuỗi 2017–2023 (như m12_13) được báo cạnh nhưng không dùng để chọn m.

**Cờ hiệu chỉnh (mỗi điểm, mỗi độ sâu):**
- `CAL_LIMIT`: |ln T\*_sim − ln T\*_ERA| > ln 1,5, hoặc m nằm ở mép lưới m (giữ như m12_13);
- `WEAK`: ρ\*_sim < 0,5;
- `EDGE_T`: T\*_sim là phần tử đầu hoặc cuối của lưới T.

## 2. Nhánh

| Nhánh | Đất | Dùng cho |
|---|---|---|
| P | như m12_11 | Q14b, Q14c |
| C1 | C-ĐẤT | Q14b (W1, A1, W3) |
| C | C-ĐẤT + C-ERA với m hiệu chỉnh lại | Q14b, Q14c |

Mỗi nút được sinh ở cả ba nhánh với cùng seed, cùng cửa sổ mưa và cùng lớp cảm biến. HGB 6 h được huấn luyện lại cho nhánh C trên TRAIN-G (seed 3000–3023, cửa sổ như m12_11, m theo điểm của từng nút; như D8 của m12_13). Nhánh P dùng mô hình m12_11 tái tạo được.

## 3. Nút

Chỉ số i = 24–39, seed = base + i, gán điểm và năm theo quy tắc k mod 3 của m12_13.

| Tập | base | Seed | Năm mưa | Số nút |
|---|---|---|---|---|
| CAL | 7760, 7780, …, 7860 | 7784–7899 | 2017–2023 | 96 (32/điểm), chỉ thủy văn |
| VAL | 7880, 7900, …, 7980 | 7904–8019 | 2019–2023 | 96 (32/điểm) |
| TEST | 8540, 8560, …, 8640 | 8564–8679 | 2010–2016 | 96 (32/điểm) |

- Các seed này chưa dùng ở m12_7–m12_13. Đã dùng: 3000–3047, 5000–7047, 7124–7239, 7324–7439, 7524–7639, 7724–7759, 8024–8247, 8324–8547. Seed thử nghiệm 9324–9439 và dev 9000+, 9100+, 9200+ cũng đã dùng.
- Dev của m12_14 dùng 9500 + i, năm 2017–2018.
- Tên nút: `V14{nhánh}_{seed}`.

## 4. Bảng diễn giải

**Q14a (mỗi điểm):**
- CALIBRATED: cả 20 và 60 cm không có cờ nào.
- PARTIAL: chỉ một độ sâu có cờ.
- FAILED: cả hai độ sâu có cờ.

Khác biệt giữa điểm: `SITES_DIFFER` nếu m_deep lớn nhất / m_deep nhỏ nhất ≥ 2 trong số các điểm không FAILED. Nếu không thì `SITES_SIMILAR`.

Nếu ít hơn 2 điểm không FAILED, kết luận Q14c là `NOT_INFORMATIVE`. Q14b vẫn chạy và được ghi là phép thử độ bền.

**Q14b (nhánh C so với P, TEST gộp):** giữ đúng bảng K1–K3 của plan m12_13 mục 6.
- K1: W3 ở C phát hiện ≥ 0,9 số lần phá hủy, trung vị lead ≥ 6 h.
- K2: |phát hiện W1 (C) − phát hiện W1 (P)| ≤ 0,15.
- K3: kết luận Q2′ của W2[G, HGB] so với W1 giống nhau ở P và C.

Kết luận: UNCHANGED, PARTLY_CHANGED (nêu tên kết luận đổi) hoặc CHANGED. Báo C1 cạnh C.

**Q14c (cho từng bộ báo W1, A1, W3):** giữ quy tắc TRANSFERS / NOT_TRANSFER của plan m12_13 mục 6, gồm ngưỡng 0,15 về phát hiện, 0,1/30 ngày về báo giả, và quy tắc "mô tả" khi KTC đường chéo rộng hơn 0,3.

Thêm hai trường hợp:
- Nếu một bộ báo có mức phát hiện ≤ 0,1 ở mọi ô đường chéo, ghi `UNINFORMATIVE`, không ghi TRANSFERS.
- Nguyên nhân do đất: chỉ kết luận "khác biệt đất là nguyên nhân" khi P là TRANSFERS, C là NOT_TRANSFER, và Q14a là `SITES_DIFFER`.

## 5. Giới hạn đã biết trước

- ERA5-Land là đầu ra mô hình ở ô khoảng 9 km. Khớp T\* chỉ làm phản ứng của mô phỏng giống một mô hình khác.
- Cửa sổ 60 ngày giới hạn T\* dài. Ở 60 cm, đường ρ(T) có thể bằng phẳng ở phía T lớn (cờ `EDGE_T`).
- Cách tính T\* được chọn sau khi xem kết quả m12_13 và một thử nghiệm trên seed dev (mục 0).
- Năm TEST 2010–2016 đã được nhìn ở m12_11–m12_13.
- Mỗi điểm chỉ có 32 nút TEST.

## 6. Gate

- **G1 dữ liệu:** như G1 của m12_13 (SHA256 LF, git clean, số dòng ERA5, GPM, khoảng θ_fc/θ_s), trừ bảng COOLR vì không dùng.
- **G2 tái tạo:**
  - (a) Dùng hàm `sim_tstar` của m12_13 trên nút CAL của m12_13 với m cuối của m12_13: phải ra đúng `T_star_sim_final` và `rho_sim_final` trong `m12_13_calibration.json`.
  - (b) Nhánh C khi tắt cả hai ràng buộc cho ra nút giống hệt P.
  - (c) Lớp cảm biến giống nhau giữa các nhánh.
- **G3 vật lý:** mọi lần chạy `hydrology` đều qua kiểm tra cân bằng nước và biên; θ_s ≤ 98.
- **G4 thứ tự:**
  - `m12_14_calibration.json` và dòng log "CAL done" có trước khi sinh bất kỳ nút nào khác;
  - CAL chỉ đọc năm 2017–2023;
  - `m12_14_thresholds.json` và dòng log "TEST warning evaluation starts" có trước khi chấm TEST.
- **G5 seed:** các seed ở mục 3 không giao với các khoảng đã dùng, kể cả seed thử nghiệm (assert).
- **G6 đầu ra:** có báo cáo, gate JSON, cột provenance, và đã `mirror()`.

## 7. Đầu ra

- Code: `experiments/iot/m12/run_m12_14_tstar_fix.py`. Import m12_7, m12_8, m12_10, m12_11 và m12_13 (không chép, không sửa); chỉ thêm hàm T\* mới, mục tiêu ERA5 trên cửa sổ, và quy tắc diễn giải mới. Có stage `dev` và `official`.
- Kết quả trong `results/m12_14/` với tiền tố `m12_14_`:
  - `calibration.json`, `tstar.csv` (đường ρ(T) trung vị và theo nút, cho mô phỏng và ERA5);
  - `thresholds.json`, `warning_events.csv`, `summary.csv`, `transfer_matrix.csv`;
  - `gate_result.json`, `environment.json`;
  - hình `fig_tstar` (ρ(T) trung vị, ERA5 so với mô phỏng tại m đã chọn, theo điểm và độ sâu);
  - `m12_14_report.md` (tối đa 2 trang, tiếng Việt). Báo cáo đặt kết quả m12_13 cạnh kết quả m12_14.
- Commit code và deviations trước lần chạy chính thức. Chạy chính thức một lần.
