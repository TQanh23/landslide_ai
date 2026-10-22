# m12_15 plan: so sánh thêm mô hình học sâu (MLP, LSTM, TCN) trên đúng phép so của m12_11

Ngày: 2026-10-22. Plan này được commit và mở PR trước khi viết code m12_15, và không sửa sau khi commit. Mọi sai lệch ghi vào `artifacts/decisions/m12_15_deviations.md` và commit trước lần chạy chính thức. Base: `main` tại `4fd6925`.

Đây là prototype thử nghiệm; không có tuyên bố vận hành (invariant 5). Không sửa:
- `src/iot/quality/thresholds.py`;
- M11 và m12_1–m12_14 (script, plan, kết quả).

Không có nội dung LSA.

Provenance:
- nút ảo, sự kiện và lần báo: `SIMULATED_SENSOR`;
- mưa: `HISTORICAL_REMOTE_SENSING` (GPM IMERG V07);
- nhiễu cảm biến: lấy từ nửa TRAIN Pukrongta (`THIRD_PARTY_SENSOR`), như m12_7. Không đọc nửa TEST Pukrongta.

## 0. Vì sao có m12_15

Ở m12_11, cả ba mô hình (HGB, RF, Ridge) đều có MAE cao hơn dự báo giữ nguyên P0. Không phép so W2–W1 nào đạt quy tắc Q2′. Bài AI4CONS chưa có mô hình học sâu, nên người đọc sẽ hỏi liệu một mô hình chuỗi thời gian có vượt được P0 không. Quynh yêu cầu thêm bước này ngày 2026-10-22.

m12_15 được đặt ra **sau khi xem m12_11**. Vì vậy:
- **Không có tham số nào được chọn trên TEST.** Siêu tham số của mọi mô hình được chốt ở mục 3. Early stopping chỉ dùng nút TRAIN.
- **TEST dùng lại đúng các nút TEST của m12_11.** Mục đích là đặt mô hình mới cạnh HGB/RF/Ridge trên cùng cặp và cùng sự kiện (Bảng IV của bài). Báo cáo phải ghi rõ TEST này đã được nhìn ở m12_11, nhưng chỉ với các mô hình khác.
- **Không thử thêm họ mô hình nào cho bài sau m12_15.** Nếu một mô hình ở đây "thắng", đó là kết quả mô tả. Muốn khẳng định thì phải lặp lại trên nút mới, và việc đó nằm ngoài m12_15.

Câu hỏi:
- **Q15a (chính):** có mô hình học sâu nào (nguồn G) có MAE dự báo 6 h ở 60 cm thấp hơn P0 ở **cả** TEST-in và TEST-out không?
- **Q15b:** W2 dùng mô hình chính (LSTM, nguồn G) có báo trạng thái nguy hiểm sớm hơn W1 theo quy tắc Q2′ không? MLP, TCN và nguồn M chỉ để mô tả.
- **Q15c (mô tả, giải thích):** MAE của HGB đổi thế nào khi huấn luyện bằng hàm mất mát tuyệt đối thay cho bình phương? Lý do hỏi: số đo làm tròn 1% và phần lớn Δ ở 60 cm bằng 0, nên trung vị Δ (bằng 0, tức P0) có thể là dự báo tối ưu theo MAE. Một mô hình học theo MSE sẽ dự báo trung bình, và có thể thua P0 vì lệch hàm mất mát chứ không vì thiếu năng lực.

## 1. Dữ liệu và nút

Giữ nguyên m12_11, gọi hàm của m12_11 và m12_10, không sửa, không chép:
- tệp GPM 2017–2023 và 2010–2016 (cùng SHA256 LF với m12_11 G1);
- chia năm: TRAIN-G 2017–2018, VAL 2019–2023, TEST 2010–2016;
- gán cửa sổ và cách tách mưa (tam giác);
- seed nút:
  - TRAIN-M và TRAIN-G: `3000 + i`, i = 0–23;
  - VAL: i = 24–31;
  - TEST-in: i = 32–39;
  - TEST-out: i = 40–47;
  - VAL và TEST đều × {8000, 8100, 8200};
- stage dev dùng seed `9000 + i` và chỉ năm 2017–2018 (như m12_11 D15).

## 2. Đầu vào của mô hình

**Mô hình bảng (MLP, HGB-L1).** Dùng đúng 15 đặc trưng `m7.features` và cặp `m7.pairs` (h = 6 h, đích Δ ở 60 cm), như m12_11.

**Mô hình chuỗi (LSTM, TCN).**
- Tại mỗi thời điểm t, đầu vào là chuỗi L = 72 ô (12 h) kết thúc tại t, gồm 8 kênh:
  - Δ1 của độ ẩm ở 20, 40 và 60 cm, tức x(t) − x(t−1), tính trên chuỗi đã che R0 như `m8.delta_hat`;
  - cờ hợp lệ của ô (1 nếu ba độ sâu đều hợp lệ);
  - `rbin`;
  - `since / 144`;
  - sin giờ và cos giờ.
- Giá trị thiếu đặt bằng 0, cờ hợp lệ bằng 0.
- Kênh liên tục được chuẩn hóa bằng trung bình và độ lệch chuẩn tính trên cặp TRAIN của cùng nguồn.
- Ô trước đầu chuỗi được đệm 0, cờ hợp lệ bằng 0.
- Mức độ ẩm tuyệt đối không được dùng, cùng lý do như m12_7 (offset khi lắp lại cảm biến).

**Tập cặp.** Cặp huấn luyện và cặp đánh giá MAE là đúng tập t của `m7.pair_t` (t−18 … t+6 h hợp lệ). Mọi mô hình vì vậy được chấm trên cùng cặp. Khi tính Δ̂ cho bộ cảnh báo, mô hình chuỗi dự báo ở mọi t mà 60 cm hợp lệ sau che R0, giống `m8.delta_hat`.

## 3. Mô hình và siêu tham số (chốt trước, không tinh chỉnh)

| Mô hình | Cấu hình |
|---|---|
| MLP | `SimpleImputer(median, add_indicator=True)` → `StandardScaler` → `MLPRegressor(hidden_layer_sizes=(64, 64), alpha=1e-4, learning_rate_init=1e-3, batch_size=256, max_iter=200, early_stopping=True, validation_fraction=0.2, n_iter_no_change=10, random_state=seed)` |
| LSTM (chính) | 2 lớp LSTM, 64 đơn vị, dropout 0,1 giữa hai lớp; trạng thái ẩn ở bước cuối → `Linear(64, 1)` |
| TCN | 4 khối dư; mỗi khối có 2 lớp Conv1d nhân quả (kernel 3, 32 kênh, ReLU, dropout 0,1); dilation 1, 2, 4, 8 (trường nhìn 61 ô ≤ L); đầu ra ở bước cuối → `Linear(32, 1)` |
| HGB-L1 (Q15c) | `HistGradientBoostingRegressor(loss="absolute_error", max_iter=300, learning_rate=0.05, random_state=17)` |

**Huấn luyện LSTM/TCN (PyTorch, CPU):**
- hàm mất mát MSE trên đích Δ đã chuẩn hóa, cùng tiêu chí với HGB của m12_11;
- Adam, lr 1e-3, batch 256, tối đa 30 epoch;
- early stopping với patience 5 trên **nút TRAIN i = 19–23**: tách theo nút, không theo cặp, và không dùng VAL hay TEST; giữ trọng số tốt nhất, không fit lại;
- `torch.manual_seed(seed)`, `torch.use_deterministic_algorithms(True)`, `torch.set_num_threads(4)`.

**Seed và nguồn:**
- Mỗi mô hình học sâu (MLP, LSTM, TCN) huấn luyện với 5 seed của dự án [17, 29, 41, 53, 67] trên mỗi nguồn (M, G).
- Dự báo của mô hình là **trung bình 5 seed**. Báo thêm MAE của từng seed (khoảng min–max) để mô tả.
- HGB-L1 là cây tất định: một lần fit, chỉ nguồn G.

**Phương án dự phòng thời gian (chốt trước).** Nếu lần chạy dev cho thấy lần chạy chính thức sẽ quá 4 h trên máy local, giảm số seed của LSTM/TCN xuống [17, 29, 41]. Mọi thứ khác giữ nguyên. Ghi deviation trước khi chạy chính thức.

Ký hiệu: H[nguồn, mô hình], W2[nguồn, mô hình] = x̃₆₀ + Δ̂ − b (đúng công thức của m8, như m12_11 D7).

## 4. Bộ cảnh báo, ngưỡng, chỉ số

Giữ đúng m12_11 mục 4: sự kiện, W1, W2b, W3, chỉ số và cửa sổ phát hiện của m12_8.

Ngưỡng của 6 bộ W2 mới (3 mô hình học sâu × 2 nguồn) được chọn trên 24 nút VAL theo luật m12_8 mục 5. Ghi `m12_15_thresholds.json` và dòng log trước dòng "TEST warning evaluation starts". Ngưỡng W1 và W2b phải trùng m12_11 (G2).

HGB-L1 chỉ được báo MAE, không có bộ cảnh báo.

## 5. Quy tắc diễn giải (chốt trước)

**Q15a.**
- Một mô hình được gọi `BEATS_P0` khi MAE (mọi cặp hợp lệ) của H[G, mô hình] thấp hơn P0 ở cả TEST-in và TEST-out.
- Q15a = `YES` nếu ít nhất một trong MLP, LSTM, TCN đạt `BEATS_P0`, ngược lại `NO`.
- Khoảng tin cậy bootstrap theo nút (2000 lần, `rng(17)`) cho hiệu MAE(mô hình) − MAE(P0) chỉ để mô tả.
- Báo thêm phần "khô" và "có mưa trong 24 h", như m12_11 D10.

**Q15b.** Theo quy tắc Q2′ của m12_8 mục 6, hàm `compare` của m12_11 (D8):
- W2[G, LSTM] so với W1: verdict.
- W2[G, LSTM] so với W2[G, HGB]: mô tả.
- W2[G, MLP], W2[G, TCN], W2[M, ·] so với W1: mô tả.

**Q15c.** MAE của H[G, HGB-L1] so với H[G, HGB] (lấy lại từ m12_11) và với P0: mô tả, không verdict.

**Đưa vào bài báo:**

| Kết quả | Câu trong bài |
|---|---|
| Q15a = NO, Q15b = NOT_EARLIER | Kết quả âm mở rộng sang học sâu: MLP, LSTM và TCN cũng không vượt dự báo giữ nguyên, và W2 dùng LSTM không sớm hơn W1. |
| Q15a = YES (một mô hình) | Báo mô hình đó cùng mức chênh và khoảng tin cậy; ghi là phân tích đặt ra sau khi xem kết quả, cần lặp lại trên nút mới. Sửa ý 2 của mục Hàm ý cho phù hợp. |
| Q15b = EARLIER | Báo là kết quả dương mô tả, chưa lặp lại; không đổi kết luận chính nếu Q15a = NO. |

**Q15c.** Nếu HGB-L1 có MAE ≈ P0 (chênh không quá 0,02 điểm), bài được thêm một câu: thua P0 về MAE phần lớn do học theo bình phương sai số trên dữ liệu làm tròn, không phải do mô hình yếu. Ngưỡng 0,02 chỉ dùng để chọn câu viết, không phải phép kiểm định.

Không chỉnh tham số đất, biến dạng, θ_crit, cách tách mưa hay siêu tham số sau khi xem kết quả.

## 6. Giới hạn (chốt trước)

- TEST đã được nhìn ở m12_11 với HGB, RF và Ridge; m12_15 không chọn gì trên TEST, nhưng câu hỏi được đặt ra sau khi biết các mô hình đó thua.
- Mọi mô hình học trên cùng một bộ sinh thủy văn với TEST, và chỉ 24 nút TRAIN (khoảng 40 nghìn cặp). Học sâu thường cần nhiều dữ liệu hơn, nên kết quả âm ở đây không chứng minh học sâu vô ích với dữ liệu thật lớn.
- Siêu tham số không được tinh chỉnh; một cấu hình khác có thể cho kết quả khác. Đổi lại, kết quả không bị chọn theo TEST.
- Không có hiệu chỉnh đa so sánh; verdict chỉ có nghĩa theo quy tắc chốt trước.

## 7. Gate

- **G1.** SHA256 LF của các tệp GPM như m12_11 G1; Pukrongta TRAIN và khoảng nhiễu khớp m12_7.
- **G2.** Nút sinh lại khớp m12_11:
  - MAE của P0 và của H[G, HGB] (fit lại) trên TEST bằng `m12_11_forecast_mae.csv` (sai số ≤ 1e-9);
  - ngưỡng W1, W2b, W2[G, HGB] bằng `m12_11_thresholds.json`;
  - số sự kiện TEST bằng m12_11.
- **G3.** `pytest tests/` và `scratch/test_src_imports.py` pass.
- **G4.**
  - Mô hình chỉ fit trên TRAIN-M hoặc TRAIN-G; early stopping chỉ dùng nút TRAIN i = 19–23.
  - Ngưỡng chọn trên VAL và ghi trước TEST (thứ tự log).
  - Siêu tham số trong `experiment_config.json` bằng bảng mục 3 (assert trong code).
- **G5.** `src/iot/quality/thresholds.py` không đổi; file m12_7–m12_14 không đổi; mọi file mới chứa `m12_15` trong tên.
- **G6.** Mọi bảng có `provenance`, `rain_source`, `train_source` (`M` | `G` | `-`), `model`, và `seed` (`mean` cho dự báo trung bình).
- **G7 (tái lập).** Ở stage dev, huấn luyện LSTM nguồn G seed 17 hai lần; dự báo trên một nút VAL dev khác nhau không quá 1e-5.

## 8. Đầu ra

**Code.** `experiments/iot/m12/run_m12_15_deep_baselines.py`:
- import m12_7, m12_8, m12_10 và m12_11, không chép, không sửa;
- stage `dev` và `full`.

**Kết quả** trong `results/m12_15/`, tiền tố `m12_15_`:
- `forecast_mae.csv` (mọi mô hình, P0, P1, dự báo trung bình và từng seed);
- `mae_bootstrap.csv`;
- `training_log.csv` (loss theo epoch, epoch dừng, thời gian);
- `thresholds.json`, `threshold_sweep_val.csv`;
- `warning_events.csv`, `warning_summary.csv` (verdict Q15a, Q15b);
- `gate_result.json`, `environment.json` (có phiên bản torch), `experiment_config.json`, `run_log.txt`;
- `report.md` (tối đa 2 trang, tiếng Việt);
- hình: MAE theo mô hình so với P0, tách TEST-in/TEST-out.

**Bản sao:** `artifacts/gates/`, `artifacts/results/m12_15/`, `reports/m12_15_report.md`.

**Phụ thuộc.** `torch>=2.0` (đã có trong `requirements.txt`). Chỉ chạy CPU.

## 9. Lịch

- 22/10: commit plan; Quynh viết code (hoặc chạy prompt) và chạy dev.
- 23/10: chạy chính thức.

Bài AI4CONS chỉ thêm m12_15 nếu báo cáo xong trước **24/10 12:00**: hai dòng vào Bảng IV, một câu ở mục Kết quả, và câu Q15c nếu có. Nếu xong muộn hơn, m12_15 dành cho ĐATN.
