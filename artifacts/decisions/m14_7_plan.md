# m14_7 plan: AI còn hơn WSR không khi mưa trong ngày là mưa thật (IMERG 30 phút)?

Ngày 2026-12-01. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_7_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `e05e659` (đã có m14_6). Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA.

Không sửa: `src/`; `config/`; script, kết quả và mô hình của m14_1–m14_6; `satelite_data/data/`; `data/m14_2/`, `data/m14_5/`, `data/m14_6/`. Không chọn lại tham số WSR (κ = 1, r = 80).

Provenance: h, θ, FS của HYDRUS là `SIMULATED`; chuỗi nút ảo `SIMULATED_SENSOR`; mưa IMERG `HISTORICAL_REMOTE_SENSING`; dải nhiễu `THIRD_PARTY_SENSOR` qua `config/simulator_v1.yaml`. Xác suất của AI là đầu ra mô hình.

## 0. Vì sao có m14_7, và những gì đã thấy trước

m14_6 cho `AI_EARLIER_CONFIRMED` và `REPLICATED`. Hậu kiểm của m14_6 (D17) cho thấy phần lợi gắn với cách tạo mưa của mô phỏng: mưa GPM ngày được chia đều cho 24 giờ, nên ở giờ đầu ngày UTC, `rain_1h` × 24 đã bằng tổng mưa của cả ngày. AI nhận được một dự báo mưa 24 giờ hoàn hảo; ngoài đời không có. 67,5 % lần phát hiện của HGB bắt đầu ở giờ đầu ngày UTC (WSR 5,3 %). Bỏ các lần đó: E_12 HGB 0,152 so với WSR 0,161; D HGB 0,183 so với WSR 0,426. Phép bỏ đó thô và chỉ cho cận dưới. m14_5 dùng cùng cách chia mưa nên bị ảnh hưởng như vậy.

m14_7 đổi đúng một thứ: **hình dạng mưa trong ngày lấy từ IMERG 30 phút, tổng mưa mỗi ngày giữ nguyên** như m14_5/m14_6. Mọi thứ khác (đất, cột, lưới ô, nút, đặc trưng, nhãn, siêu tham số, quy tắc chọn τ, chỉ số, verdict) giữ như cũ. Như vậy chênh lệch giữa m14_6 và m14_7 chỉ đến từ việc AI còn biết trước mưa hay không.

**Đã thấy trước khi viết plan:** mọi report, CSV, deviation của m14_2–m14_6, gồm verdict và hậu kiểm của m14_6 trên CONFIRM. **Không còn mùa nào chưa ai thấy** (IMERG bắt đầu tháng 6/2000, HYDRUS cần từ 1/4). CONFIRM của m14_7 là các mùa đã dùng ở m14_6 với mưa chia đều; với mưa trong ngày thật thì FS, đợt nguy hiểm và báo động đều mới. Report phải ghi rõ điều này.

**Chưa xem:** mưa 30 phút ở bất kỳ mùa nào; HYDRUS, FS, đợt nguy hiểm, báo động với mưa đó.

Câu hỏi:
- **Q14_7a (verdict chính):** với mưa trong ngày thật, AI có bắt được nhiều đợt FS < 1 trước ≥ 12 h hơn WSR trên CONFIRM, ở mức báo sai và giờ bật đã chốt không? (đúng quy tắc Q14_6a)
- **Q14_7b (verdict):** AI có phát hiện nhiều hơn WSR không? (đúng quy tắc Q14_5a/Q14_6b)
- **Q14_7c (mô tả):** HGB đóng băng của m14_5 (học với mưa chia đều) làm gì khi gặp mưa thật; tỷ lệ lần bật ở giờ đầu ngày; E_6, E_24; lead; theo vị trí, cột; chuỗi không nhiễu.

## 1. Mưa

- **Tải:** `NASA/GPM_L3/IMERG_V07`, band `precipitation` (mm/h), cùng tâm MCC và TT, cùng vùng đệm 15 km, `reduceRegion(mean, scale=11132)` như `crawl` của m12_11/m14_2, nhưng giữ **từng ảnh 30 phút** (không cộng theo ngày). Khoảng 1/4–31/10 các năm 2001–2025, mỗi yêu cầu một tháng một vị trí, có thử lại và chạy tiếp được. Lưu `data/m14_7/imerg30_{MCC,TT}.parquet` (thời điểm bắt đầu ảnh UTC, mm/h), SHA256 vào `m14_7_experiment_config.json`.
- **Giờ:** mưa giờ (mm) = tổng hai ảnh 30 phút của giờ UTC đó × 0,5.
- **Giữ tổng ngày:** với mỗi ngày UTC d, gọi D(d) là mưa ngày đã dùng làm đầu vào HYDRUS ở m14_5/m14_6 (sau `season_rain`, tức ngày < 0,1 mm thành 0; MCC 2010–2023 là file `YenBai_001` cũ như m14_2 D17). Mưa giờ của m14_7 là D(d) × s_h(d), với s_h(d) = mưa giờ IMERG / tổng 24 giờ IMERG của ngày đó. Nếu D(d) > 0 mà tổng IMERG trong ngày bằng 0 thì chia đều D(d) cho 24 giờ (như cũ) và đếm số ngày đó.
- **Gate R1:**
  - với các file tải mới (CONFIRM cả hai vị trí; TT mọi năm), tổng 30 phút trong ngày khớp mưa ngày cùng lần tải trong sai số 0,05 mm ở ≥ 99 % ngày (kiểm cách tải, không phải kiểm số liệu);
  - số ngày chia đều dự phòng ≤ 2 % số ngày mưa của mỗi tập; vượt thì dừng.
  - Báo riêng số ngày MCC 2010–2023 mà tổng IMERG mới khác D(d) > 0,05 mm (do m14_2 D17); các ngày đó vẫn dùng D(d) theo quy tắc trên.

## 2. HYDRUS, sự thật, nút

- **Lần chạy:** 3 đất × cột B1, B2′(150), B2′(300) × 2 vị trí × 25 năm (TRAIN 2010–2016, SELECT 2017/2019/2021/2023, EVAL 2018/2020/2022, CONFIRM 2001–2009/2024/2025) = 450 lần chạy, ET = 0.
- **Đầu vào khí quyển theo giờ:** `t_atm` = giờ / 24 (ngày), `Prec` = mưa giờ (mm) × 24 / 10 (cm/ngày), như đường R-ID của m14_2. Mọi thứ khác của `run_hydrus2`, `task_inputs` (h ban đầu, lưới, điểm quan trắc, in mỗi giờ) giữ nguyên. Không sửa file m14_2; viết `task_inputs_hourly` trong script m14_7.
- **Trạng thái:** `OK` hoặc `SATURATED` (m14_2 D16, cách chấm của m14_6 A3 mục 3) là dùng được. `NOT_CONVERGED` hoặc lỗi: nếu ≤ 5 % số lần chạy của mỗi tập thì bỏ các lần đó cho **mọi** bộ báo và ghi tên; nếu > 5 % thì dừng.
- **Gate G2:**
  - (a) tái lập: chạy MCC 2017 Rosetta Ks × 1 B1 và một lần chạy CONFIRM bằng đường code giờ của m14_7 nhưng với s_h = 1/24 (chia đều): chuỗi phải trùng `m14_2_hydrus_obs.parquet` và `m14_6_hydrus_obs_confirm.parquet` (NaN-aware, ≤ 1e−6). Điều này chứng minh chỉ hình dạng mưa thay đổi;
  - (b) cân bằng nước và sai số mưa như G3 của m14_2, tính với mưa giờ.
- **Sự thật:** `danger_starts`, ô, mùa như m14_3. Quy tắc dừng: dưới 50 đợt theo ô trong TRAIN hoặc trong CONFIRM thì `INSUFFICIENT_POSITIVES`.
- **Nút:** `make_node` của m14_3 với **đúng seed cũ** của từng lần chạy (TRAIN 150000+, SELECT/EVAL 140000+, CONFIRM 160000+, theo thứ tự lần chạy như m14_5/m14_6), `rain_bins` = mưa giờ / 6 cho mỗi ô 10 phút. Nhiễu cảm biến vì vậy giống hệt m14_5/m14_6.

## 3. Bộ báo (chốt trước)

| Mã | Bộ báo | Huấn luyện | τ |
| --- | --- | --- | --- |
| WSR | κ = 1, r = 80, R72 từ mưa giờ | không | không đổi |
| **H7** | HGB, đúng công thức m14_5 mục 2–3 (21 đặc trưng, nhãn mềm f24, siêu tham số, 5 seed) | TRAIN m14_7 | trên SELECT, quy tắc m14_6 mục 3 (FA ≤ FA_WSR, H ≤ H_WSR + 2 h / 30 ngày, tối đa E_12), h = 0 |
| **R7** | RF, đúng siêu tham số m14_6 A2 | TRAIN m14_7 | như H7 |
| H5 (mô tả) | HGB đóng băng của m14_5, τ m14_5 | không | không đổi |

- FA_WSR và H_WSR tính lại trên SELECT của m14_7.
- Q14_7b dùng H7 với τ chọn theo quy tắc m14_5 mục 4 (FA ≤ FA_WSR, tối đa trung bình phát hiện); τ này ghi riêng.
- Không có nhánh giữ báo động (m14_6 chọn h = 0); không XGB, LGBM, LR, GRU.
- Manifest mô hình (invariant 7): đường dẫn và SHA256 bảng TRAIN m14_7, 21 tên đặc trưng theo thứ tự, siêu tham số, seed, phiên bản thư viện, τ và cách chọn; kiểm `feature_names_in_`.
- `m14_7_selected.json` (τ của H7, R7 theo cả hai quy tắc) ghi trước khi tạo đặc trưng CONFIRM, bộ đếm log như m14_5.

## 4. Chỉ số và verdict (chốt trước)

Chỉ số, bootstrap (theo lần chạy phân tầng (đất, cột) và theo ô, 2000 lần, `rng(17)`) và cách chấm sau giờ cắt: đúng m14_6 (plan mục 4, A3 mục 3, D6, D7), dùng code của `run_m14_6_confirm.py` (import).

- **Q14_7a**, cho từng nhánh H7, R7, KTC **97,5 %** (hai nhánh): `EARLY_BETTER` nếu (1) ΔE_12 ≥ +0,05 và cận dưới > 0 ở cả hai cách bootstrap; (2) cận dưới ΔD > −0,05 (theo lần chạy); (3) ΔFA ≤ +0,2 / 30 ngày **và cận trên KTC của ΔFA ≤ +0,4**; (4) ΔH ≤ +2 h / 30 ngày. `EARLY_WORSE` nếu cận trên ΔE_12 < 0 ở cả hai cách. Còn lại `EARLY_NOT_BETTER`. Tổng: `AI_EARLIER_CONFIRMED` nếu ít nhất một nhánh `EARLY_BETTER`; `AI_EARLIER_WORSE` nếu mọi nhánh `EARLY_WORSE`; còn lại `AI_EARLIER_NOT_CONFIRMED`.
  - Điều kiện 3 có thêm cận trên vì ở m14_6 điều kiện này đạt nhờ giá trị điểm (+0,18) trong khi cận trên là +0,33. Đây là thay đổi duy nhất so với quy tắc m14_6, viết trước khi thấy dữ liệu m14_7.
- **Q14_7b** (H7, τ theo quy tắc m14_5, KTC 95 %): `REPLICATED` / `REVERSED` / `NOT_REPLICATED` đúng quy tắc Q14_6b. Report ghi thêm D gộp.
- **Kiểm lối tắt (gate L1, chốt trước):** tỷ lệ lần phát hiện có đợt báo bắt đầu ở giờ đầu ngày UTC, cho H7, R7, WSR. Nếu H7 hoặc R7 > 3 × 1/24 (12,5 %) thì nhánh đó ghi thêm hậu tố `_SHORTCUT_SUSPECT` và report phải giải thích trước khi nêu verdict. Script hậu kiểm của m14_6 dùng lại cho cả giờ bắt đầu của mọi giờ trong ngày (phân bố 24 giờ).

**Dự đoán (viết trước):**
- Q14_7a: `AI_EARLIER_NOT_CONFIRMED` (khoảng 70 %). Khi không còn biết trước mưa, AI chỉ còn lợi thế dùng mưa đã rơi và kênh 20/40 cm, nên lead của nó gần WSR hơn.
- Q14_7b: `NOT_REPLICATED` (khoảng 65 %).
- H5 (học với mưa chia đều) phát hiện kém hơn H7 và có thể kém WSR: nó đã học dựa vào `rain_1h` giờ đầu ngày.
- L1: H7, R7 dưới 12,5 %.

Không chạy lại với mô hình, đặc trưng, nhãn, τ, biên hay cách tạo mưa khác sau khi đã thấy CONFIRM của m14_7.

## 5. Gate

- **G1:** SHA256 đầu vào (m14_2–m14_6 như m14_6 G1; file GPM ngày đã dùng); scikit-learn bằng phiên bản m14_5; tái lập: WSR và HGB m14_5 trên EVAL m14_5 trùng `m14_5_cell_metrics.csv` (code chấm không đổi).
- **R1, G2:** mục 1, 2.
- **G3:** tập không chung năm; seed nút đúng seed cũ của từng lần chạy (so với bảng seed của m14_5/m14_6).
- **G4:** 21 tên đặc trưng; kiểm nhân quả như m14_5 G4 trên 3 nút × 20 giờ của SELECT (và CONFIRM ở đầu bước `confirm`, như m14_6 D3).
- **G5:** `m14_7_selected.json` trước đặc trưng CONFIRM.
- **G6:** `pytest tests/temporal` PASS, gồm test mới: (i) mưa giờ cộng lại đúng D(d) mọi ngày; (ii) s_h = 1/24 cho đúng mưa chia đều của m14_5; (iii) checkpoint và chạy tiếp (mục 6a).

## 6. Thứ tự chạy

Script `experiments/temporal/m14/run_m14_7_hourly_rain.py`, các bước:
1. `rain`: tải IMERG 30 phút, dựng mưa giờ, R1.
2. `extend`: 450 lần HYDRUS, G2.
3. `count`: sự thật TRAIN và CONFIRM, quy tắc dừng.
4. `dev`: 1 lần chạy TRAIN + 1 lần chạy SELECT, 2 nút; G1, G3, G4; fit thử HGB, RF trên dòng dev. Không đọc CONFIRM.
5. Ghi deviation, commit code + test + deviation, push.
6. `train` → `select` (ghi `m14_7_selected.json`) → `confirm` → `report` → `mirror`. Mỗi bước chạy chính thức một lần. Gate FAIL thì dừng, ghi deviation, báo Quynh.

## 6a. Checkpoint và chạy tiếp (chốt trước)

Các bước dài (`rain`, `extend`, `train`, `select`, `confirm`) phải dừng được bất kỳ lúc nào (tắt máy, mất điện, Ctrl+C) và chạy tiếp từ chỗ dừng, không làm lại phần đã xong. Chạy tiếp không được trở thành cách chạy lại một bước sau khi đã thấy kết quả.

- **Đơn vị checkpoint:**

| Bước | Một đơn vị | Lưu khi xong đơn vị |
| --- | --- | --- |
| `rain` | (vị trí, tháng) | `data/m14_7/chunks/{site}_{yyyy_mm}.parquet` |
| `extend` | một lần chạy HYDRUS | `results/m14_7/hydrus/{name}.parquet` + một dòng trạng thái |
| `train` | (mô hình, seed) | `results/m14_7/models/{model}_s{seed}.joblib` |
| `select`, `confirm` | (lần chạy, bộ báo) | `results/m14_7/score/{split}/{name}.parquet`: số đợt, phát hiện theo lead, báo sai, giờ bật, ngày nút-mùa của từng ô và từng nút |

- **Ghi nguyên tử:** mọi file ghi vào `*.part` rồi `os.replace`. Một đơn vị chỉ coi là xong khi file chính tồn tại **và** có dòng trong `results/m14_7/m14_7_checkpoint.jsonl` (tên đơn vị, SHA256 file, số thứ tự log). `.part` còn sót khi khởi động lại thì xóa và làm lại đơn vị đó.
- **Một lần chạy HYDRUS dở dang** không chạy tiếp giữa chừng được: xóa thư mục làm việc của nó và chạy lại riêng lần chạy đó. Kết quả tất định nên giống hệt.
- **Khóa cấu hình:** dòng đầu của `m14_7_checkpoint.jsonl` cho mỗi bước ghi SHA256 của script, của plan, của `m14_7_selected.json` (với `confirm`) và của file đầu vào chính. Khi chạy tiếp, script so lại; khác bất kỳ cái nào thì **dừng** và báo, không trộn đơn vị cũ với code mới. Muốn đổi code thì ghi deviation, xóa checkpoint của bước đó và chạy bước đó lại từ đầu; report ghi số lần như vậy.
- **"Chạy chính thức một lần"** (mục 6) = một chuỗi các lần khởi động cùng khóa cấu hình, mỗi đơn vị được tính đúng một lần. Các lần khởi động và số đơn vị bỏ qua vì đã xong ghi vào log và report.
- **Tổng hợp tách khỏi tính toán:** bootstrap, verdict, bảng, hình chỉ chạy khi mọi đơn vị của bước đã xong, đọc từ các file checkpoint. Bước `confirm` không in hay ghi bất kỳ chỉ số tổng hợp nào trước khi đủ 198 lần chạy, để không ai thấy kết quả dở dang.
- **Thứ tự cố định:** đơn vị được xử lý theo thứ tự cố định (vị trí, năm, đất, cột), seed và `rng` gắn với đơn vị chứ không với thứ tự chạy, nên kết quả không phụ thuộc lúc dừng. Bootstrap chạy một lần trên toàn bộ, `rng(17)`.
- **Test** (`tests/temporal/test_m14_7_checkpoint.py`): giả lập ngắt giữa chừng một bước nhỏ (3 đơn vị giả, dừng sau đơn vị 2 và khi đang ghi `.part`), chạy tiếp, kết quả trùng từng byte với chạy liền một mạch; đổi SHA script thì bước dừng.
- Mỗi bước in ra số đơn vị đã xong / tổng khi khởi động và sau mỗi đơn vị, để biết còn bao lâu.

## 7. Đầu ra

`results/m14_7/` (mưa giờ, `m14_7_hydrus_obs_*.parquet`, `m14_7_run_status.csv`, `m14_7_train_table.parquet`, `models/`, `m14_7_select_grid.csv`, `m14_7_selected.json`, `m14_7_cell_metrics.csv`, `m14_7_episodes.csv`, `m14_7_start_hour.csv`, `m14_7_verdict.json`, `m14_7_gate_result.json`, `m14_7_experiment_config.json`, `m14_7_environment.json`, `m14_7_model_manifest.json`, `m14_7_report.md`, hình lead và phân bố giờ bật). Mirror vào `artifacts/results/m14_7/` (không mirror parquet lớn, mô hình), gate vào `artifacts/gates/`, report vào `reports/`. Text LF.

Report có một bảng ba cột đặt cạnh nhau: m14_6 (mưa chia đều) / m14_7 (mưa trong ngày thật) / chênh lệch, cho E_12, D, FA, H, lead trung vị, tỷ lệ bật ở giờ đầu ngày, của WSR và HGB.

## 8. Cách đọc cho ĐATN (viết trước)

- **`AI_EARLIER_NOT_CONFIRMED` hoặc `NOT_REPLICATED`:** phần lợi của AI ở m14_5/m14_6 đến từ việc mô phỏng lộ trước mưa trong ngày. Khi mưa trong ngày thật, AI không còn hơn luật WSR. Chương AI trình bày chuỗi: kết quả dương → chẩn đoán lối tắt → kiểm lại với mưa thật → kết luận. WSR giữ vai trò luật chính.
- **`AI_EARLIER_CONFIRMED` không có `_SHORTCUT_SUSPECT`:** trong mô phỏng với mưa trong ngày thật, AI vẫn báo sớm hơn WSR ở cùng mức báo sai; đây là kết quả AI dương duy nhất của ĐATN, vẫn là giới hạn trên trong mô phỏng và chưa kiểm trên dữ liệu đo.
- Mọi trường hợp: report và ĐATN nêu cả m14_6 và m14_7, không chỉ bản có số đẹp hơn.

## 9. Giới hạn (chốt trước, chép vào report)

- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định; kết quả là giới hạn trên trong mô phỏng, không phải hiệu năng thật, không phải dự báo sạt lở.
- IMERG 30 phút là ước lượng vệ tinh trên ô 0,1°, trung bình vùng đệm 15 km; cường độ trong ngày bị làm mượt so với mưa tại điểm. Mưa của bộ báo vẫn chính là mưa đầu vào HYDRUS.
- Tổng ngày giữ theo m14_5/m14_6, kể cả chỗ lệch tải của MCC (m14_2 D17).
- Không còn mùa nào chưa thấy; CONFIRM đã được dùng ở m14_6 với mưa chia đều.
- Các ô dùng chung chuỗi đo; các đợt trong một mùa không độc lập.
- Dải nhiễu từ hai nút Pukrongta mùa khô. Không QC, health, fusion hay độ nghiêng.
