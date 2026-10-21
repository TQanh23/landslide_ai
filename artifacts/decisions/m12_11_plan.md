# m12_11 plan: huấn luyện bộ dự báo trên mưa vùng núi phía Bắc, so ba mô hình, trên nút và năm mưa mới

Ngày: 2026-10-21. Plan này được commit và mở PR trước khi viết code m12_11 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_11_deviations.md`, commit trước khi chạy tiếp. Base: `main` tại `6d92c76`. Prototype thử nghiệm; không tuyên bố vận hành (invariant 5). Không sửa `src/iot/quality/thresholds.py`, M11, m12_1–m12_10 (kể cả các script `run_m12_7…`, `run_m12_8…`, `run_m12_10…`) và kết quả của chúng. Không có nội dung LSA.

Provenance: mưa đầu vào là `HISTORICAL_REMOTE_SENSING` (GPM IMERG V07); nút ảo, sự kiện và lần báo là `SIMULATED_SENSOR`; nhiễu cảm biến ước lượng từ nửa TRAIN Pukrongta (`THIRD_PARTY_SENSOR`) như m12_7. Không đọc nửa TEST Pukrongta.

## 0. Vì sao có m12_11

m12_10 (`6d92c76`) ra QV1 và QV2 đều `NOT_EARLIER`. Ở TEST-out, W2 vẫn sớm hơn W1 khoảng 1,3–1,4 h, nhưng số đợt báo giả gấp đôi. Ở TEST-in, trung vị hiệu cặp bằng 0. Giả thuyết đưa ra **sau khi xem m12_10**: H(S1) học trên mưa Markov thưa (trung vị 4% ô có mưa ở TRAIN), còn mưa GPM sau khi tách có 17% ô có mưa, nên H gặp kiểu mưa nó chưa thấy khi học. m12_11 thử giả thuyết đó, và cùng lúc so ba mô hình dự báo theo yêu cầu của Quynh (2026-10-21).

Vì thiết kế này đưa ra sau khi xem m12_10, m12_11 dùng **nút mới** (seed chưa dùng) và **năm mưa chưa dùng** cho TEST (mục 1). m12_10 giữ nguyên và được báo cùng m12_11.

Câu hỏi:
- **Q11a (chính):** khi H được huấn luyện trên nút ảo chạy mưa GPM, cảnh báo W2 có báo trạng thái nguy hiểm sớm hơn W1 dưới mưa GPM theo quy tắc Q2′ của m12_8 không? Mô hình chính là HGB, chốt trước.
- **Q11b:** với cùng mô hình, huấn luyện trên mưa GPM có tốt hơn huấn luyện trên mưa Markov không (W2[G] so với W2[M], cùng quy tắc)?
- **Q11c (mô tả):** RF và Ridge cho kết quả khác HGB ra sao? Không chọn "mô hình tốt nhất" từ TEST.

## 1. Dữ liệu mưa và năm

- Tệp 2017–2023 của m12_10 (cùng SHA256 LF).
- **Tệp mới 2010–2016** cho 3 điểm, crawl bằng đúng `notebooks/exploration/GPM_IMERG_data_crawl.ipynb` (`NASA/GPM_L3/IMERG_V07`, cùng tọa độ, cùng cột). Tên tệp `{site}_gpm_imerg_data_crawl_2010-01-01_2016-12-31.csv`. Trước lần chạy chính thức, ghi SHA256 LF của tệp mới vào deviations và commit tệp vào repo; chỉ kiểm số ngày và NaN trong tháng 5–9, không xem thống kê mưa.

Chia năm (mỗi điểm-năm là 1/5–30/9 của một năm ở một điểm):

| Tập | Năm | Điểm-năm | Ghi chú |
|---|---|---|---|
| TRAIN-G | 2017–2018 | 6 | đã dùng làm VAL ở m12_10 |
| VAL | 2019–2023 | 15 | đã dùng làm TEST ở m12_10; ở đây chỉ để chọn ngưỡng |
| TEST | 2010–2016 | 21 | chưa dùng ở bất kỳ bước nào |

Cửa sổ 60 ngày, cách tách mưa (tam giác) và gán điểm-năm theo k mod số điểm-năm: giữ như m12_10 (plan mục 1–2, D3–D5), gọi `split_rain` và `window_rain` của m12_10 không sửa. Quy tắc gán cửa sổ (m12_10 D3–D4: `rng(10000 + seed)`, thứ tự năm rồi điểm, k theo tên nút) được viết lại trong script m12_11 vì `rain_windows` của m12_10 bỏ qua TRAIN và dùng tên `VN`; G2 kiểm bản viết lại cho đúng cửa sổ m12_10 với các tập của m12_10. Loader mới chỉ đổi đường dẫn và kiểm tra cho tệp 2010–2016.

**Phương án dự phòng (chốt trước):** nếu tệp 2010–2016 không có được trước 22/10 12:00, TEST dùng 2021–2023 (9 điểm-năm), VAL dùng 2019–2020 (6 điểm-năm), ghi deviation trước khi chạy; báo cáo ghi rõ năm TEST đã được nhìn ở m12_10.

## 2. Nút ảo

`simulate_node_vn` của m12_10, gọi không sửa.
- **TRAIN-M:** 24 nút m12_7 (`3000 + i`, i = 0–23), mưa Markov. Đây là TRAIN của H(S1); kiểm 40 294 cặp.
- **TRAIN-G:** cùng 24 seed `3000 + i`, mưa GPM 2017–2018. Đất, θ_crit, biến dạng và lớp cảm biến giống hệt TRAIN-M, nên hai nguồn huấn luyện chỉ khác nhau ở mưa.
- **VAL:** i = 24–31 × `seed_base` ∈ {8000, 8100, 8200} (24 nút; m12_10 cho thấy 16 nút VAL quá ít).
- **TEST-in:** i = 32–39 × {8000, 8100, 8200} (24 nút). **TEST-out:** i = 40–47 × {8000, 8100, 8200} (24 nút).

Seed 8024–8247 chưa dùng ở m12_7–m12_10 (3000–3047, 5000–7047, dev 9000+). Tên nút `V11_{seed}`. Như m12_10, hệ số mưa ×1,5 của TEST-out không có tác dụng; TEST-out chỉ khác ở thoát nước.

## 3. Bộ dự báo

Đích, đặc trưng (15 cột của m12_7), cặp huấn luyện (`m7.pairs`, h = 6 h, độ sâu 60 cm dùng cho W2) giữ như m12_7/m12_8. 2 nguồn × 3 mô hình, siêu tham số chốt trước, không tinh chỉnh:
- **HGB:** `HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=17)` (như m12_7).
- **RF:** `RandomForestRegressor(n_estimators=300, min_samples_leaf=20, max_features=1.0, random_state=17, n_jobs=-1)`.
- **Ridge:** `Ridge(alpha=1.0)` sau `StandardScaler`.

RF và Ridge nhận đặc trưng qua `SimpleImputer(strategy="median", add_indicator=True)` fit trên cặp TRAIN của cùng nguồn; HGB nhận NaN trực tiếp như m12_7. Mỗi mô hình fit một lần cho mỗi nguồn. Ký hiệu W2[nguồn, mô hình], nguồn ∈ {M, G}.

Mô tả thêm (không verdict): MAE 6 h ở 60 cm của 6 bộ dự báo và của P0, P1 trên các cặp hợp lệ của nút TEST, tách lúc có mưa trong 24 h trước và lúc khô.

## 4. Sự kiện, bộ cảnh báo, chỉ số, chọn ngưỡng

Sự kiện, W1, W2b, W3, chỉ số, cửa sổ phát hiện: đúng m12_8 mục 2–4, gọi hàm m12_8 không sửa. Mỗi W2[nguồn, mô hình] là một bộ cảnh báo riêng như W2 của m12_8, chỉ khác Δ̂.

Ngưỡng của mọi bộ (W1, W2b, W3, 6 bộ W2) chọn trên 24 nút VAL đúng luật m12_8 mục 5, ghi `m12_11_thresholds.json` và dòng log trước dòng "TEST warning evaluation starts".

## 5. Quy tắc diễn giải (chốt trước)

Mọi phép so dùng quy tắc Q2′ của m12_8 mục 6: cả TEST-in và TEST-out, mất gói 0%, ba điều kiện (trung vị hiệu cặp ≥ 1 h; phát hiện không thấp hơn; báo giả/30 ngày ≤ +0,1 và thời gian báo giả ≤ +1 điểm %); < 5 cặp thì `NOT_EVALUABLE`.

- **Q11a:** W2[G, HGB] so với W1. Đạt thì `EARLIER`.
- **Q11a′:** W2[G, HGB] so với W2b. Chỉ khi Q11a và Q11a′ cùng đạt mới được nói phần lợi là của mô hình học máy chứ không của việc ngoại suy.
- **Q11b:** W2[G, m] so với W2[M, m], với m = HGB (chính), RF, Ridge (mô tả).
- **Q11c:** W2[G, RF], W2[G, Ridge] so với W1: báo verdict từng cái để mô tả. Không gọi mô hình nào "tốt nhất"; nếu chỉ RF hoặc Ridge đạt mà HGB không, báo cáo ghi đó là kết quả mô tả cần kiểm lại trên nút mới.

Kết luận cho bài báo:

| Q11a | Diễn giải |
|---|---|
| EARLIER | Huấn luyện trên mưa địa phương đưa lợi thế báo sớm trở lại dưới mưa vùng núi phía Bắc. |
| NOT_EARLIER | Ngay cả khi học trên mưa địa phương, dự báo 6 h không cho cảnh báo sớm hơn đo trực tiếp theo quy tắc; giá trị chính nằm ở đo độ ẩm theo độ sâu và cảm biến nghiêng. |

Bootstrap theo nút (2000 lần, `rng(17)`, như m12_10 D13) chỉ để mô tả. Không chỉnh tham số đất, biến dạng, θ_crit, cách tách mưa hay siêu tham số mô hình sau khi xem kết quả.

## 6. Giới hạn (chốt trước)

- Chỉ lớp mưa là của Việt Nam; đất, biến dạng, θ_crit và lớp cảm biến là giả định hoặc chỉnh theo Pukrongta. Kết quả không phải số đo ở Việt Nam.
- Giả thuyết của m12_11 được đưa ra sau khi xem m12_10; nút mới và năm mưa mới làm giảm nhưng không loại bỏ ảnh hưởng đó.
- Năm VAL (2019–2023) đã được nhìn ở m12_10, nhưng chỉ dùng để chọn ngưỡng.
- IMERG trước tháng 6/2014 dựa trên vệ tinh thời TRMM, chất lượng có thể khác giai đoạn sau; TRAIN-G và TEST thuộc hai giai đoạn này. Báo thống kê mưa của từng tập.
- Mưa giữa các nút không độc lập (nhiều nút chung điểm-năm); ba điểm lưới đều ở vùng núi phía Bắc.
- Mẫu nhỏ; verdict chỉ có nghĩa theo quy tắc chốt trước.

## 7. Gate

- G1: SHA256 LF tệp GPM 2017–2023 như m12_10; tệp 2010–2016 khớp hash ghi trong deviations; không NaN trong tháng 5–9; Pukrongta TRAIN và khoảng nhiễu khớp m12_7.
- G2: TRAIN-M cho đúng 40 294 cặp 6 h; tham số nút TRAIN-G (trừ cột mưa) bằng `m12_7_sim_params.csv`; `simulate_node_vn` tái tạo một nút m12_10 (VN5032) đúng từng giá trị; sinh hai lần, bằng nhau.
- G3: `pytest tests/` và `scratch/test_src_imports.py` pass.
- G4: mô hình chỉ fit trên TRAIN-M/TRAIN-G; ngưỡng chỉ chọn trên VAL và ghi trước TEST (thứ tự log); năm TEST không xuất hiện ở TRAIN-G hay VAL; không đọc TEST Pukrongta.
- G5: `src/iot/quality/thresholds.py` không đổi; mọi file mới chứa `m12_11`, trừ 3 tệp GPM 2010–2016 (ghi trong deviations); file m12_7–m12_10 không đổi.
- G6: mọi bảng có `provenance`, `rain_source`, `train_source` (`M` | `G`), `model` (`HGB` | `RF` | `Ridge` | `-`).

## 8. Đầu ra

- Code: `experiments/iot/m12/run_m12_11_local_training.py`, import m12_7, m12_8, m12_10 (không chép, không sửa). Stage `dev` dùng seed `9000 + i` và chỉ năm 2017–2018, như m12_10 D9.
- `results/m12_11/` (prefix `m12_11_`): `rain_windows.csv`, `rain_stats.csv` (TRAIN-M, TRAIN-G, VAL, TEST), `forecast_mae.csv`, `thresholds.json`, `threshold_sweep_val.csv`, `events.csv`, `warning_events.csv`, `warning_summary.csv` (mọi verdict Q11a–c), `failure_descriptive.csv`, `sim_params.csv`, `gate_result.json`, `environment.json`, `experiment_config.json`, `run_log.txt`, `report.md` (tối đa 2 trang); hình: hiệu cặp W2 − W1 cho W2[M, HGB], W2[G, HGB], W2[G, RF], W2[G, Ridge]; đường đánh đổi phát hiện–báo giả trên VAL.
- Bản sao: `artifacts/gates/`, `artifacts/results/m12_11/`, `reports/m12_11_report.md`.

## 9. Lịch

21/10 commit plan; 21–22/10 Quynh crawl tệp 2010–2016, viết code, chạy ở máy local. Hạn nộp bài 25/10: m12_11 vào bài nếu báo cáo xong trước 23/10; nếu không, bài dùng m12_10 và ghi m12_11 là hướng tiếp theo.
