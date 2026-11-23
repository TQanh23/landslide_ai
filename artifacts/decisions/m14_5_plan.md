# m14_5 plan: AI dự báo FS < 1 trên cảm biến ảo, giới hạn trên trong mô phỏng

Ngày: 2026-11-23. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_5_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `5a05150`. Bản thiết kế: kế hoạch ĐATN (Claude Doc, 23/11), mục m14_5. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA.

Không sửa: `src/`; `config/simulator_v1.yaml`; `src/iot/quality/thresholds.py`; `config/warning_config.yaml`; script và kết quả m12_x, m13_x, m14_1–m14_4, m15_x, m16_x; `satelite_data/data/`, `data/m14_2/`. Không chọn lại tham số của WSR, WS60 hay W1.

Provenance: h, θ, FS của HYDRUS là đầu ra mô hình (`SIMULATED`, như m14_2); chuỗi nút ảo là `SIMULATED_SENSOR`; mưa GPM là `HISTORICAL_REMOTE_SENSING`; dải nhiễu từ TRAIN Pukrongta (`THIRD_PARTY_SENSOR`, m12_7 D6) qua `config/simulator_v1.yaml`. Xác suất của AI là đầu ra mô hình, không phải số đo.

## 0. Vì sao có m14_5, và những gì đã thấy trước

m14_4 chọn được WSR (κ = 1, r = 80 mm): EVAL phát hiện 0,74 (KTC 0,65–0,80), báo sai 0,36 lần / 30 ngày, trên 52 ô. WSR chỉ dùng kênh 60 cm và mưa 72 h. m14_5 hỏi: khi mô hình vật lý được coi là đúng, một mô hình học máy dùng cả ba kênh độ ẩm, lịch sử của chúng và mưa có báo đợt FS < 1 tốt hơn WSR ở cùng mức báo sai không? Kết quả là **giới hạn trên trong mô phỏng**: AI học và được chấm trên cùng một thế giới mô phỏng, nên con số không nói gì về dữ liệu đo. Khoảng cách với dữ liệu đo là tầng 2 của ĐATN (m12_3/m12_4/m12_15, PWP, M6/M5-E, pwp3_1), không thuộc m14_5.

Đã thấy trước khi viết plan:
- toàn bộ report, CSV và deviation của m14_2, m14_3, m14_4, gồm chỉ số của WSR, WS60, WSz, W1 trên SELECT (năm lẻ 2017–2023) và EVAL (2018, 2020, 2022);
- m14_2 chỉ có HYDRUS cho 2017–2023 (`YEARS` của m14_1). Bản thiết kế ngày 23/11 ghi "14 mùa 2010–2023" và "không chạy HYDRUS mới"; cả hai sai. Plan này sửa: TRAIN cần chạy thêm HYDRUS cho 2010–2016 (mục 1).

**Chưa xem:** HYDRUS, FS và đợt nguy hiểm của 2010–2016; số đợt dương trong TRAIN; kênh 20 và 40 cm của nút ảo qua bất kỳ bộ báo nào; mọi dự báo của AI trên bất kỳ tập nào.

Câu hỏi:
- **Q14_5a (verdict):** ở mức báo sai không cao hơn WSR, AI (HGB) có phát hiện nhiều đợt FS < 1 hơn WSR trên EVAL không?
- **Q14_5b (verdict):** AI huấn luyện trên hai loại đất có giữ được phát hiện trên loại đất thứ ba không?
- **Q14_5c (mô tả):** phần lợi (nếu có) đến từ đâu: thêm kênh 20/40 cm, hay cách kết hợp linh hoạt hơn; LR và GRU so với HGB; chuỗi không nhiễu; PR-AUC, lead, độ quan trọng đặc trưng.

## 1. Dữ liệu

### 1.1 Mở rộng HYDRUS sang 2010–2016 (chỉ cho TRAIN)

- **Lưới:** 3 đất (`SOILS` của m14_2) × cột B1, B2′(150), B2′(300) × 2 vị trí (MCC, TT) × 7 năm 2010–2016 = 126 lần chạy R-GPM, ET = 0. Không chạy B2 nền Ks/100, R-ET hay R-ID.
- **Code:** import `tasks`, `task_inputs`, `execute`, `read_obs_all`, `season_axis`, `crossings`, `fs_infinite_slope` và các hằng của `run_m14_2_slope_fs.py`. Không chép lại. Thư mục làm việc HYDRUS và mọi đầu ra nằm trong `results/m14_5/`; không ghi vào `results/m14_2/`.
- **Mưa MCC:** file đã đóng băng `satelite_data/data/gpm_imerg_csv/YenBai_001_gpm_imerg_data_crawl_2010-01-01_2016-12-31.csv`, kiểm SHA256 theo `config/simulator_v1.yaml`, đọc như m14_2 đọc file 2017–2023 (D17). MCC và `YenBai_001` cùng ô IMERG 0,1° (m14_2 D17), giống cách m14_2 dùng file `YenBai_001` 2017–2023.
- **Mưa TT:** tải một lần bằng `crawl()` của m14_2 với khoảng ngày 2010-01-01 đến 2016-12-31, ghi vào `data/m14_5/gpm_TT.csv`, ghi SHA256 vào `m14_5_experiment_config.json`. Không sửa `data/m14_2/`.
- **Nếu không tải được mưa TT** (Earth Engine lỗi sau 3 lần thử): ghi deviation, TRAIN chỉ gồm 63 lần chạy MCC. Không thay mưa TT bằng nguồn khác.
- **Đầu ra:** `results/m14_5/m14_5_hydrus_obs_train.parquet` (cùng cột với `m14_2_hydrus_obs.parquet`) và `m14_5_run_status.csv`.

### 1.2 Chia tập (chốt trước)

| Tập | Mùa | Dùng để |
| --- | --- | --- |
| TRAIN | 2010–2016, cả hai vị trí | huấn luyện; chưa bộ báo nào từng chạy trên các mùa này |
| SELECT | năm lẻ 2017, 2019, 2021, 2023 | chọn ngưỡng τ (mục 4); WSR đã chọn tham số trên chính tập này ở m14_4 |
| EVAL | 2018, 2020, 2022 | verdict Q14_5a, Q14_5b |

- EVAL đã dùng để chấm WSR ở m14_4. WSR không được chọn lại, nên con số của WSR trên EVAL là mốc cố định, không phải phép thử mới.
- Không gộp SELECT hay EVAL vào TRAIN, kể cả khi TRAIN thiếu đợt dương.

### 1.3 Sự thật và ô

Giống m14_3 mục 1 và D4: đợt nguy hiểm bắt đầu ở giờ FS cắt xuống 1 trong 1/5–31/10 địa phương, gộp đợt cách nhau dưới 24 h (`danger_starts` của m14_3). Ô là (đất, cột, z, c′, φ′, nhóm β), gộp hai vị trí. Ô được chấm trong một tập là ô có ≥ 1 đợt nguy hiểm trong tập đó. Chỉ cột B1, B2′(150), B2′(300).

**Quy tắc dừng (chốt trước):** sau khi tính FS của TRAIN, đếm số đợt nguy hiểm theo ô (mỗi (ô, vị trí, năm, t_FS) là một đợt). Nếu dưới 50, ghi `INSUFFICIENT_POSITIVES` vào `m14_5_verdict.json` và dừng trước khi huấn luyện. Ghi kèm số sự kiện mưa riêng biệt (vị trí × ngày địa phương của t_FS, gộp mọi ô) để thấy các đợt không độc lập.

### 1.4 Nút ảo

- **SELECT, EVAL:** đúng các nút của m14_3/m14_4 (seed 140000 + 10r + k, K = 5), sinh bằng `make_node` của m14_3. Giữ cả ba cột 20, 40, 60 cm (m14_3 chỉ giữ cột 60 cm).
- **TRAIN:** cùng `make_node`, K = 5, seed 150000 + 10r′ + k với r′ là chỉ số lần chạy TRAIN theo thứ tự (đất, cột, vị trí, năm). Trước khi sinh, kiểm không trùng mọi seed đã dùng (tập kiểm của m14_3 D2 và 140000–142094). Trùng thì dừng.
- Không độ nghiêng (`Dv` = 0), không QC hay health, như m14_3.

## 2. Đầu vào của AI (chốt trước)

Mỗi nút ra một dòng mỗi giờ, tại ô cuối giờ b = 6k + 5, chỉ dùng dữ liệu ở ô ≤ b. Với mỗi kênh d ∈ {20, 40, 60} cm, x̃_d là chuỗi đo sau R0 và bù bước nhảy (`layer0`, `compensate` của `detectors.py`), như `ws_score`.

| Đặc trưng | Định nghĩa | Số cột |
| --- | --- | --- |
| `x_d` | giá trị hợp lệ cuối cùng của x̃_d trong (b − 36, b]; NaN nếu không có | 3 |
| `d7_d` | x̃_d − `baseline` (trung vị (t − 7 ngày, t − 24 h], đúng điểm số W1) | 3 |
| `d30_d` | x̃_d − M(t) (max (t − 30 ngày, t − 24 h], đúng điểm số WS) | 3 |
| `r3_d`, `r24_d` | x̃_d(b) − x̃_d(b − 18) và x̃_d(b) − x̃_d(b − 144); NaN nếu một trong hai ô không hợp lệ | 6 |
| `valid24_d` | tỷ lệ ô hợp lệ của kênh d trong 24 h trước | 3 |
| `rain_1h`, `rain_24h`, `rain_72h` | mưa đầu vào HYDRUS trong (t − 1 h, t], (t − 24 h, t], (t − 72 h, t] (như `rain72` của m14_4) | 3 |

Tổng 21 đặc trưng, theo đúng thứ tự trên. **Không dùng:** c′, φ′, z, β, tên đất, tên cột, vị trí, năm, ngày trong mùa, h, θ hay FS của HYDRUS, chuỗi không nhiễu, độ nghiêng. β bị loại vì chỉ có 6 giá trị (2 vị trí × 3 nhóm) nên không học được hiệu ứng tổng quát, và để báo động của AI ở mức nút như WSR. Ngoài thực tế c′, φ′ và độ sâu mặt trượt không biết trước.

Mô tả thêm (không vào verdict): **HGB-60R** chỉ dùng 7 đặc trưng của kênh 60 cm và 3 đặc trưng mưa, tức cùng loại thông tin với WSR.

## 3. Nhãn và mô hình (chốt trước)

**Nhãn mềm.** Với lần chạy (đất, cột, vị trí, năm) và giờ k: f(k) = tỷ lệ ô lưới của lần chạy đó (mọi z × c′ × φ′ × β, kể cả ô không bao giờ có FS < 1) có một đợt nguy hiểm bắt đầu trong (k, k + 24 h]. Mọi nút của lần chạy mang cùng f. f là xác suất "một cấu hình cường độ đất rút ngẫu nhiên trong lưới sắp phá hủy", nên AI phải báo khi chưa biết cường độ đất. Chỉ lấy giờ trong 1/5–31/10 địa phương có đủ 24 h phía sau trong chuỗi HYDRUS.

Huấn luyện với nhãn mềm bằng trọng số: dòng có f = 0 là một mẫu y = 0 trọng số 1; dòng có f > 0 thành hai mẫu, y = 1 trọng số f và y = 0 trọng số 1 − f. Log-loss có trọng số bằng log-loss với nhãn mềm. Không cân bằng lớp; τ lo phần ngưỡng.

**Mô hình**, siêu tham số cố định, không tinh chỉnh:
- **HGB (chính):** `HistGradientBoostingClassifier(learning_rate=0.05, max_iter=200, max_leaf_nodes=31, min_samples_leaf=100, l2_regularization=1.0, max_features=0.8, early_stopping=False, random_state=s)`, s ∈ [17, 29, 41, 53, 67]. Điểm số của HGB là trung bình xác suất của 5 mô hình. Cần scikit-learn ≥ 1.4 (`max_features`); thấp hơn thì dừng.
- **LR (đối chứng):** `SimpleImputer(median, add_indicator=True)` → `StandardScaler` → `LogisticRegression(C=1.0, max_iter=2000)`. Một lần fit.
- **GRU (phụ, chỉ mô tả):** đầu vào là 72 giờ gần nhất của x̃_20, x̃_40, x̃_60 (chuẩn hóa theo TRAIN, NaN → 0 kèm 3 kênh mặt nạ) và `rain_1h`; GRU 1 lớp, 32 đơn vị, đầu ra sigmoid; BCE với nhãn mềm; Adam lr 1e−3, batch 512, 10 epoch. Huấn luyện trên mọi dòng f > 0 cùng 10 % dòng f = 0 rút ngẫu nhiên (trọng số 10). 5 seed, lấy trung bình. Không có `torch` thì ghi `GRU_NOT_RUN`, không phải lỗi.
- **HGB-60R, HGB-6h (mô tả):** HGB với đặc trưng HGB-60R; HGB với nhãn tầm 6 h. Một seed (17).
- **LOSO (Q14_5b):** HGB như trên, huấn luyện trên TRAIN của hai đất, 5 seed; ba lần, mỗi lần giữ ngoài một đất.

## 4. Báo động và chọn τ (chốt trước)

- **Báo động:** điểm số tại ô b là p(b) − τ, NaN ở các ô khác trong giờ; alarm = `hold_alarm(score, 0)`, đợt báo = `episodes` (6 h). AI quyết mỗi giờ, WSR quyết mỗi 10 phút; AI có thể chậm tối đa 50 phút.
- **Lưới τ:** 60 giá trị cách đều theo log10 từ 10⁻⁴ đến 1.
- **Mốc báo sai:** FA_WSR = trung vị qua ô SELECT của báo sai WSR (κ = 1, r = 80), tính lại trong G1 (m14_4: 0,33 lần / 30 ngày).
- **Chọn τ cho verdict (cùng mức báo sai):** trên SELECT, chuỗi đo, trong các τ có trung vị báo sai qua ô ≤ FA_WSR, lấy τ có trung bình phát hiện qua ô cao nhất; hòa thì lấy τ lớn hơn. Dùng trung bình thay trung vị vì trên SELECT trung vị phát hiện của WSR đã là 1,00. Không τ nào đạt thì ghi `NO_CANDIDATE`.
- **τ phụ (mô tả):** cùng quy tắc với ngưỡng báo sai ≤ 1,0 lần / 30 ngày, đúng ngưỡng m14_4 đã dùng để chọn WSR.
- Mỗi mô hình (HGB, LR, GRU, HGB-60R, HGB-6h, từng LOSO) có τ riêng, chọn cùng cách. LOSO chọn τ trên ô SELECT của hai đất huấn luyện, với FA_WSR tính trên cùng các ô đó.
- Ghi `m14_5_selected.json` (flush và fsync) trước khi tạo ma trận đặc trưng của EVAL.

## 5. Chấm và verdict (chốt trước)

Phát hiện, lead, báo sai và tổng hợp theo ô: đúng m14_3 mục 5 và D4–D5 (phát hiện nếu đợt báo bắt đầu trong [t_FS − 72 h, t_FS]; báo sai nếu đợt báo không giao [t_FS − 72 h, t_FS + 24 h] của đợt nào của ô đó). Import hàm chấm của m14_3/m14_4 và đưa báo động của AI vào cùng vòng chấm với WSR.

**Hai cách bootstrap**, cả hai 2000 lần, `rng(17)`, cùng chỉ số cho AI và WSR khi so cặp:
- **theo ô** (như m14_3, m14_4);
- **theo lần chạy HYDRUS, phân tầng theo (đất, cột):** mỗi lần lặp rút có hoàn lại 6 lần chạy (2 vị trí × 3 năm) trong mỗi tầng, tính lại số đợt, số phát hiện, số báo sai và số ngày của từng ô từ các lần chạy đã rút; ô không còn đợt nào bị bỏ khỏi lần lặp đó. Cách này tính đến việc nhiều ô dùng chung một chuỗi đo.

Δdet = trung vị qua ô của (phát hiện AI − phát hiện WSR); ΔFA = trung vị qua ô của (báo sai AI − báo sai WSR). EVAL, chuỗi đo, HGB với τ cùng mức báo sai.

**Q14_5a:**
- `AI_BETTER`: Δdet ≥ +0,05, cận dưới KTC 95 % của Δdet > 0 ở **cả hai** cách bootstrap, **và** ΔFA ≤ +0,2 lần / 30 ngày.
- `AI_WORSE`: cận trên KTC 95 % của Δdet < 0 ở cả hai cách bootstrap.
- `AI_NOT_BETTER`: còn lại.
- `NO_CANDIDATE`: không chọn được τ trên SELECT.

**Q14_5b** (EVAL, chuỗi đo, ô của đất giữ ngoài): tỷ số = trung vị phát hiện của mô hình LOSO / trung vị phát hiện của HGB đầy đủ trên cùng các ô.
- `TRANSFERS_SOIL`: cả ba đất có tỷ số ≥ 0,8 và trung vị báo sai của LOSO ≤ 1,0 lần / 30 ngày.
- `NOT_TRANSFER`: có ít nhất một đất tỷ số < 0,8 hoặc báo sai > 1,0.
- `NOT_ASSESSABLE`: không thuộc hai trường hợp trên vì có đất mà HGB đầy đủ phát hiện < 0,1 (tỷ số không xác định).
- Hai đất Rosetta chỉ khác Ks (× 1 và × 10), nên chuyển giữa chúng dễ hơn chuyển sang Carsel–Parrish. Report nêu tỷ số của từng đất.

**Q14_5c (mô tả):** cùng chỉ số cho LR, GRU, HGB-60R, HGB-6h và cho τ phụ; HGB và WSR trên chuỗi không nhiễu (mô hình huấn luyện trên chuỗi đo, áp lên chuỗi không nhiễu, nên có lệch phân phối); PR-AUC theo giờ trên EVAL với nhãn f > 0; lead trung vị; permutation importance của HGB trên SELECT (log-loss, 5 lần lặp); theo cột (B1, B2′(150), B2′(300)); cấu hình chính m14_2 (4 đợt, mỗi đợt một dòng).

**Cách đọc cho ĐATN** (chương 5):
- `AI_BETTER`: trong điều kiện lý tưởng, kết hợp nhiều kênh giúp phát hiện nhiều hơn luật một kênh ở cùng mức báo sai; tầng 2 cho thấy phần lợi này chưa chắc còn khi gặp dữ liệu đo.
- `AI_NOT_BETTER`: ngay cả khi mô hình vật lý đúng, WSR đã lấy gần hết thông tin; đây là căn cứ để hệ thống giữ luật có thể giải thích.
- `AI_WORSE`: như dòng trên, kèm phân tích vì sao (ít đợt dương, các ô không độc lập, nhãn mềm).

Cả ba đều viết được. Không chạy lại với mô hình, đặc trưng, nhãn hay lưới τ khác sau khi đã thấy EVAL.

## 6. Giới hạn (chốt trước)

- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định (m14_2). AI học và được chấm trong cùng thế giới đó: kết quả là giới hạn trên trong mô phỏng, không phải hiệu năng thật, và không phải dự báo sạt lở.
- Nhiều ô dùng chung một chuỗi đo, và nhiều đợt nguy hiểm đến từ cùng một trận mưa; các ô và các đợt không độc lập. Bootstrap theo lần chạy giảm nhưng không bỏ được vấn đề này (chỉ 6 lần chạy mỗi tầng).
- Mưa GPM ngày chia đều theo giờ, nên `rain_1h` không mang thông tin trong ngày. Mưa của AI và WSR là chính mưa đầu vào HYDRUS, không có sai số giữa mưa đo và mưa tác động.
- Mưa MCC 2010–2016 là file `YenBai_001` tải trước đây; mưa TT 2010–2016 tải mới. Collection IMERG trên Earth Engine đã đổi giá trị ngày 1 mỗi tháng sau lần tải cũ (m14_2 D17), nên hai vị trí có thể lệch nhau ở các ngày đó.
- Dải nhiễu từ hai nút Pukrongta mùa khô; kênh 20 và 40 cm dùng cùng mô hình nhiễu với 60 cm.
- Nhãn mềm gộp mọi ô của lưới, kể cả ô không bao giờ phá hủy, nên xác suất của AI phụ thuộc cách chọn lưới c′ × φ′ × β × z của m14_2.
- Không QC, health hay fusion. Không độ nghiêng. GRU chỉ là mô tả, cấu hình nhỏ, không tinh chỉnh.

## 7. Gate

- **G1:** SHA256 đầu vào khớp manifest (m14_2: hai parquet và các CSV như m14_3 D1; m14_3, m14_4: CSV và `*_selected.json`; file GPM `YenBai_001` 2010–2016 theo `config/simulator_v1.yaml`). WSR (κ = 1, r = 80) tái lập đúng dòng của `m14_4_cell_metrics.csv` trên SELECT và EVAL (sai số ≤ 1e−9), gồm 0,74 / 0,36 trên EVAL.
- **G2:** mở rộng HYDRUS tái lập được: chạy lại MCC 2017, Rosetta Ks × 1, B1 bằng đúng đường code của m14_5 cho chuỗi trùng `m14_2_hydrus_obs.parquet` (so NaN-aware, ≤ 1e−9). Mọi lần chạy TRAIN `OK`, với ngưỡng cân bằng nước và sai số mưa như G3 của m14_2.
- **G3:** TRAIN, SELECT, EVAL không chung năm; mọi dòng huấn luyện có năm trong 2010–2016; seed nút không trùng (mục 1.4).
- **G4:** danh sách đặc trưng đúng 21 tên của mục 2 theo thứ tự, không chứa tên bị cấm (kiểm theo tên cột); với mỗi mô hình, `feature_names_in_` (hoặc danh sách cột của GRU) bằng danh sách trong manifest. Kiểm tính nhân quả: với 3 nút × 20 giờ chọn bằng `rng(17)`, thay mọi ô sau b bằng NaN thì đặc trưng tại b không đổi.
- **G5:** `m14_5_selected.json` được ghi trước khi tạo ma trận EVAL, kiểm bằng bộ đếm tăng dần trong log, không dùng `time.time()` (m14_4 D7, m12_30 D5).
- **G6:** `pytest tests/` PASS.
- **Manifest mô hình** (invariant 7): mỗi mô hình có đường dẫn và SHA256 của bảng huấn luyện, danh sách đặc trưng theo thứ tự, cách chọn τ và τ đã chọn, seed, phiên bản thư viện.

## 8. Thứ tự chạy

Script có các bước riêng, mỗi bước ghi log và dừng nếu bước trước chưa có đầu ra:
1. `extend`: tải mưa TT, chạy 126 lần HYDRUS, kiểm G2.
2. `count`: tính FS và đợt nguy hiểm của TRAIN, áp quy tắc dừng.
3. `dev`: một lần chạy TRAIN và một lần chạy SELECT, 2 nút; dựng đặc trưng, fit HGB seed 17 trên dòng dev; kiểm G3, G4, G5 trên dev. Dev không đọc EVAL.
4. Ghi deviation, commit code và deviation.
5. `train` → `select` (ghi `m14_5_selected.json`) → `eval` → `report`, mỗi bước chạy chính thức một lần. Gate FAIL thì ghi deviation, commit, báo Quynh trước khi chạy lại.

## 9. Đầu ra

`experiments/temporal/m14/run_m14_5_ai_fs.py`; `results/m14_5/`:
- `m14_5_hydrus_obs_train.parquet`, `m14_5_run_status.csv`, `m14_5_train_counts.json`;
- `models/*.joblib` và `models/*.pt` (gitignored), `m14_5_model_manifest.json`, `m14_5_features.json`;
- `m14_5_selected.json`, `m14_5_cell_metrics.csv`, `m14_5_episodes.csv`, `m14_5_paired.csv`, `m14_5_loso.csv`, `m14_5_importance.csv`, `m14_5_pr_auc.csv`, `m14_5_verdict.json`;
- `m14_5_gate_result.json`, `m14_5_environment.json`, `m14_5_experiment_config.json`, `m14_5_run_log.txt`;
- hình: x̃_20/40/60, mưa 72 h, p của HGB, τ, WSR và FS quanh 4 đợt của cấu hình chính;
- `m14_5_report.md`, tối đa 2 trang, tiếng Việt. Câu bắt buộc: "Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật; kết quả là giới hạn trên trong mô phỏng, không phải hiệu năng trên dữ liệu đo." Không dùng "AI dự báo sạt lở", "digital twin", "kiểm chứng thực nghiệm".

Mirror sang `artifacts/results/m14_5/`, `artifacts/gates/`, `reports/`. File > 10 MB và file mô hình chỉ ghi SHA256 trong manifest. Cập nhật dòng M14 trong `README.md`.
