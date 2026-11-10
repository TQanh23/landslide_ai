# m14_4 report: độ sâu cảm biến và mưa 72 h cho quy tắc gần bão hòa

**Q14_4a là `NO_CANDIDATE`: WSz không có κ nào đạt báo sai ≤ 1,0 lần / 30 ngày trên SELECT. Q14_4b là `PASS`: WSR κ = 1, r = 80 mm, EVAL phát hiện 0,74 (0,65–0,80), báo sai 0,36 lần / 30 ngày. Lần chạy chính thức có overall FAIL vì G4 (độ phân giải đồng hồ, D7); giữ kết quả, không chạy lại.**

**Chọn trên SELECT** (51 ô, chuỗi đo; phát hiện / báo sai mỗi 30 ngày, trung vị qua ô):

- WS60 κ = 0/1/2: 0,60 / 1,70; 1,00 / 2,88; 1,00 / 3,97 (`NO_CANDIDATE`, như m14_3).
- WSz κ = 0/1/2: 0,31 / 2,77; 0,40 / 3,79; 0,36 / 4,75 (`NO_CANDIDATE`).
- WSR κ = 1: r = 30: 1,00 / 1,57; r = 50: 1,00 / 0,92; r = 80: 1,00 / 0,33; r = 120: 0,00 / 0,04. Hai r đạt (50, 80) hòa ở phát hiện; quy tắc hòa (κ nhỏ, rồi r lớn) chọn r = 80. κ = 0 cho 0,60 ở r = 30–80.

**EVAL** (2018, 2020, 2022): 52 ô, 310 đợt nguy hiểm theo ô, 5 nút mỗi lần chạy. Trung vị qua ô, KTC 95 % bootstrap theo ô. WS60 và WSz dùng κ = 0 (plan mục 3, vì `NO_CANDIDATE`).

| Bộ báo | Chuỗi | Phát hiện (KTC 95 %) | Lead trung vị (h) | Báo sai / 30 ngày |
| --- | --- | --- | --- | --- |
| WS60 κ = 0 | đo / không nhiễu | 0,60 (0,57–0,70) / 0,80 (0,73–0,83) | 17 / 20 | 1,59 / 1,01 |
| WSz κ = 0 | đo / không nhiễu | 0,21 (0,20–0,30) / 1,00 (1,00–1,00) | 19 / 9 | 2,49 / 0,91 |
| **WSR κ = 1, r = 80** | đo / không nhiễu | **0,74 (0,65–0,80)** / 1,00 (0,83–1,00) | 11 / 11 | **0,36** / 0,38 |
| WP h* = −20 / −10 / 0 cm | không nhiễu | 0,76 / 1,00 / 1,00 | 13 / 10 / 7 | 1,28 / 1,09 / 0,08 |

- **Q14_4c, theo cặp ô** (EVAL, đo; chênh trung vị, KTC 95 %): WSR − WS60: phát hiện +0,04 (0,00; 0,06), báo sai −1,23 (−1,32; −1,15). WSz − WS60: −0,30 (−0,41; −0,25), +0,95 (0,87; 0,97). WSz − WSR: −0,36 (−0,55; −0,30), +2,12 (2,11; 2,23).
- **Không nhiễu − đo:** WSz +0,60 phát hiện, −1,56 báo sai; WSR +0,14, +0,04. Nhiễu làm WSz mất phần lớn phát hiện; WSR gần như không đổi. Nguyên nhân chưa kiểm.
- **Theo cột và z** (WS60 / WSz / WSR, phát hiện; số ô): B1 150 (1) 0,42 / 0,31 / 0,47; B1 200 (2) 0,44 / 0,31 / 0,61; B1 300 (5) 0,31 / 0,20 / 0,27; B2′(150) (35) 0,70 / 0,20 / 0,80; B2′(300) (9) 0,36 / 0,30 / 0,25. WSR báo sai 0,34–0,41 ở mọi nhóm.
- **WP h* = 0** (cận trên, không nhiễu) chỉ tốt ở B2′(150) (1,00 / 0,14); ở B1 và B2′(300) phát hiện 0,00–0,08.

**Cấu hình chính m14_2** (B2′(150), Rosetta Ks × 1, c′ = 5, φ′ = 30, β p50; giờ địa phương). Lead trên chuỗi không nhiễu WS60 κ0 / WSz κ0 / WSR / WP h* = 0; số nút đo bắt được trên 5:

- TT 11/10/2017 05:00 (SELECT): 16 / 8 / 9 / 7 h; nút 5 / 0 / 5.
- TT 25/6/2018 07:00: 26 / 17 / 17 / 13 h; nút 5 / 1 / 5.
- TT 30/8/2018 23:00: 10 / 7 / 9 / 7 h; nút 5 / 1 / 5.
- TT 26/8/2022 07:00: 17 / 11 / 8 / 9 h; nút 3 / 2 / 3.

Hình: `m14_4_fig_episodes.png`.

**Gate và căn cứ:**

- G1, G2, G3, G5 PASS: SHA256 18/18 khớp; WS60 tái lập `m14_3_cell_metrics.csv` 23 328 dòng (max |Δ| ≤ 1e−14); kênh sâu tái lập, và trùng kênh 60 cm khi θ_z = θ₆₀; R72 khớp tổng GPM 3 ngày ở 37 179 cuối ngày (max |Δ| = 7,7e−12 mm); `pytest` 199 PASS.
- **G4 FAIL** (D7): hai lần `time.time()` trả về cùng giá trị, nên phép kiểm ngặt t_sel < t_eval trượt. Thứ tự đúng theo log (dòng 10 trước dòng 11), tham số đọc lại khớp, mtime của `m14_4_selected.json` trước mốc EVAL. Quynh quyết giữ lần chạy (2026-11-10), như m14_2 G1 / D17.
- Lần chạy: dev 1 lần, chính thức 1 lần (356 s, 1030 nút). Plan `c8c64f3`; deviation D1–D6 (`4683822`), D7 (`a77628f`).
- Nhãn dữ liệu: `SIMULATED` (h, θ, FS của HYDRUS), `SIMULATED_SENSOR` (chuỗi nút), `HISTORICAL_REMOTE_SENSING` (mưa GPM), dải nhiễu `THIRD_PARTY_SENSOR`.

**Giới hạn** (plan mục 4, nguyên văn):

- Mọi giới hạn của m14_3 mục 7 vẫn áp dụng: sự thật là FS < 1 của mô hình, các ô không độc lập, mưa ngày chia đều.
- Kênh sâu dùng nhiễu của cảm biến 60 cm Pukrongta; chưa có số đo nào cho cảm biến chôn ở 1–3 m. Lắp cảm biến ở độ sâu đó tốn công và có thể làm xáo trộn đất, điều này không được mô hình hóa.
- Mặt trượt z là giả định của lưới. Trong thực tế độ sâu mặt trượt không biết trước, nên WSz đo giá trị của việc "đặt đúng độ sâu", là cận trên cho cảm biến sâu.
- Mưa của WSR là chính mưa đầu vào HYDRUS (cùng điểm GPM), nên WSR được lợi vì không có sai số giữa mưa đo và mưa tác động. Máy đo mưa thật tại sườn dốc sẽ khác GPM 0,1°.
- WP không có nhiễu, không có mất gói: chỉ là cận trên.
- WS60 đã được chấm trên EVAL ở m14_3; kết quả của nó trong m14_4 không phải phép thử mới.

Prototype thử nghiệm, không tuyên bố vận hành. **Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật; đây không phải khuyến nghị lắp đặt đã kiểm chứng.**
