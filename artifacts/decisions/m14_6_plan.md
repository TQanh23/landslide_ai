# m14_6 plan: AI có cảnh báo sớm hơn WSR không? Xác nhận trên 11 mùa mưa chưa ai nhìn

Ngày 2026-12-01. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_6_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `4165674`. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA.

Không sửa: `src/`; `config/`; script, kết quả và mô hình của m14_1–m14_5, m14_5a, m15_x, m16_x; `satelite_data/data/`; `data/m14_2/`, `data/m14_5/`. **Không huấn luyện lại HGB, không đổi đặc trưng, không chọn lại tham số WSR (κ = 1, r = 80).**

Provenance như m14_5: h, θ, FS của HYDRUS là `SIMULATED`; chuỗi nút ảo là `SIMULATED_SENSOR`; mưa GPM là `HISTORICAL_REMOTE_SENSING`; dải nhiễu từ TRAIN Pukrongta (`THIRD_PARTY_SENSOR`) qua `config/simulator_v1.yaml`; ngày sạt lở của bão Yagi (mục 6) là `HISTORICAL_EVENT`. Xác suất của AI là đầu ra mô hình.

## 0. Vì sao có m14_6, và những gì đã thấy trước

m14_5 cho `AI_BETTER` trên EVAL (2018, 2020, 2022): HGB phát hiện 0,62 (gộp) so với WSR 0,48, báo sai 0,53 so với 0,36 lần / 30 ngày. m14_5a cho thấy phần lợi về **số đợt bắt được** không lặp lại trên SELECT (gộp 0,33 so với 0,38). Một điểm khác lặp lại ở mọi chỗ đã xem: **HGB báo sớm hơn**. Lead trung vị trên EVAL là 21 h so với 11 h; ở cấu hình chính, 4/4 đợt HGB sớm hơn WSR 6–15 h, kể cả đợt TT 11/10/2017 thuộc SELECT (21 h so với 9 h). Lý do có thể đoán được: WSR chỉ bật khi độ ẩm 60 cm đã lên gần đỉnh 30 ngày, còn HGB dùng mưa 24–72 h và kênh 20/40 cm, nên thấy nước đang đi xuống trước khi nó tới 60 cm. Đây là chỗ một luật phản ứng theo hiện trạng yếu một cách có cấu trúc.

m14_6 kiểm giả thuyết đó trên dữ liệu mà chưa bộ báo nào, chưa người nào từng nhìn.

**Đã thấy trước khi viết plan:** toàn bộ report, CSV và deviation của m14_2–m14_5, m14_5a (TRAIN 2010–2016, SELECT năm lẻ 2017–2023, EVAL 2018/2020/2022). **Ngưỡng lead L = 12 h được chọn sau khi đã thấy lead trung vị của m14_5** (HGB 21 h, WSR 11 h). Vì vậy giả thuyết về lead chỉ có giá trị khi chấm trên tập CONFIRM dưới đây, không phải trên SELECT hay EVAL.

**Chưa xem:** mưa, HYDRUS, FS, đợt nguy hiểm và mọi báo động của các mùa 2001–2009, 2024, 2025.

Câu hỏi:
- **Q14_6a (verdict chính):** ở mức báo sai và thời gian bật không cao hơn WSR quá biên đã chốt, AI có bắt được nhiều đợt FS < 1 **trước ít nhất 12 h** hơn WSR trên CONFIRM không?
- **Q14_6b (verdict phụ, lặp lại m14_5):** với đúng quy tắc của Q14_5a, HGB có phát hiện nhiều hơn WSR (không xét lead) trên CONFIRM không?
- **Q14_6c (mô tả):** L = 6 và 24 h; chuỗi không nhiễu; theo vị trí, theo cột, theo thời kỳ IMERG (2001–2009 so với 2024–2025); phân bố lead; bão Yagi tháng 9/2024.

## 1. Dữ liệu

### 1.1 Tập CONFIRM (chốt trước)

| Tập | Mùa | Dùng để |
| --- | --- | --- |
| TRAIN | 2010–2016 | đã dùng huấn luyện HGB ở m14_5; không dùng lại |
| SELECT | 2017, 2019, 2021, 2023 | chọn (τ, h) của nhánh A2 (mục 3) |
| EVAL | 2018, 2020, 2022 | chỉ để kiểm tái lập G1; không vào verdict |
| **CONFIRM** | **2001–2009, 2024, 2025** | verdict Q14_6a, Q14_6b |

- Mùa là 1/5–31/10 giờ địa phương, như m14_3.
- 2001–2009 thuộc thời kỳ IMERG dùng vệ tinh TRMM, giống TRAIN 2010–2013. 2024–2025 là các mùa mới nhất. Hai nhóm báo riêng ở Q14_6c.
- Không gộp CONFIRM vào bất kỳ tập nào khác.

### 1.2 Mưa

- Tải một lần cho cả MCC và TT bằng `crawl()` của m14_2 (cùng sản phẩm `NASA/GPM_L3/IMERG_V07`, cùng vùng đệm, cùng cách cộng ngày), khoảng 2001-01-01 đến 2009-12-31 và 2024-01-01 đến 2025-12-31. Ghi vào `data/m14_6/gpm_{MCC,TT}.csv`, SHA256 vào `m14_6_experiment_config.json`.
- MCC dùng file mới tải (không có file `YenBai_001` cũ cho các năm này). Ghi rõ trong report: m14_2 D17 cho thấy collection đã đổi giá trị một số ngày, nên MCC của CONFIRM và MCC của SELECT/EVAL có thể khác nhau ở cách tải.
- Năm nào tải lỗi sau 3 lần thử, hoặc thiếu ngày trong mùa: bỏ năm đó ở **cả hai** vị trí, ghi deviation. Không thay bằng nguồn khác. Còn dưới 6 mùa thì ghi `INSUFFICIENT_SEASONS` và dừng.

### 1.3 HYDRUS và sự thật

- **Lưới:** 3 đất (`SOILS` của m14_2) × cột B1, B2′(150), B2′(300) × 2 vị trí × 11 năm = 198 lần chạy, ET = 0, đúng đường code của m14_5 mục 1.1 (import `tasks`, `task_inputs`, `execute`, `read_obs_all`, `season_axis`, `crossings`, `fs_infinite_slope` của `run_m14_2_slope_fs.py`; không chép lại). Thư mục làm việc trong `results/m14_6/`.
- **Đợt nguy hiểm và ô:** đúng m14_3 mục 1, D4 (`danger_starts`, gộp đợt cách nhau dưới 24 h). Ô là (đất, cột, z, c′, φ′, nhóm β).
- **Quy tắc dừng:** dưới 50 đợt nguy hiểm theo ô trên CONFIRM thì ghi `INSUFFICIENT_POSITIVES` và dừng trước khi chấm. Ghi kèm số sự kiện mưa riêng biệt (vị trí × ngày địa phương của t_FS).

### 1.4 Nút ảo

`make_node` của m14_3, K = 5, giữ ba kênh 20/40/60 cm như m14_5. Seed 160000 + 10r + k, với r là chỉ số lần chạy CONFIRM theo thứ tự (đất, cột, vị trí, năm). Trước khi sinh, kiểm không trùng mọi seed đã dùng (m14_3 D2, 140000–142094, 150000–151254). Trùng thì dừng. Không độ nghiêng, không QC hay health, như m14_5.

## 2. Bộ báo (chốt trước)

| Mã | Bộ báo | Gì được chọn, ở đâu |
| --- | --- | --- |
| **WSR** | κ = 1, r = 80 mm (`wsr` của `detectors.py`) | đã chọn ở m14_4 trên SELECT; không đổi |
| **A1** | HGB m14_5 đóng băng (5 seed, trung bình xác suất), τ = 0,006768750009458534 của `m14_5_selected.json` | không chọn gì; lặp lại thuần túy |
| **A2** | cùng mô hình A1, báo động giữ thêm h giờ (mục 3) | (τ, h) chọn trên SELECT |

- Đặc trưng: đúng 21 đặc trưng của m14_5 mục 2, dựng bằng hàm của `run_m14_5_ai_fs.py` (import, không chép lại).
- Mô hình đọc từ 5 file `HGB_s{17,29,41,53,67}.joblib` theo đường dẫn trong `artifacts/results/m14_5/m14_5_model_manifest.json` (tương đối với `results/m14_5/`), kiểm SHA256 với `m14_5_model_manifest.json` và `feature_names_in_` với danh sách đặc trưng (invariant 7).
- LR, GRU, HGB-60R, HGB-6h, LOSO của m14_5 không chạy ở m14_6.

## 3. Nhánh A2: giữ báo động (chốt trước)

Vấn đề đã thấy ở m14_5a: báo động của HGB bật tắt nhiều lần, nên bị đếm nhiều đợt báo sai dù tổng giờ bật ít hơn WSR. A2 là một bước hậu xử lý, không đổi mô hình:

- alarm_h(b) = bật nếu có một giờ k với p(k) ≥ τ trong (b − h giờ, b]. Tức báo động giữ bật thêm h giờ sau lần cuối p ≥ τ. h = 0 trùng A1 ở cùng τ.
- Lưới: h ∈ {0, 6, 12, 24} giờ; τ trên đúng lưới 60 giá trị của m14_5.
- **Chọn (τ, h) trên SELECT, chuỗi đo:** trong các cặp có (i) trung vị báo sai qua ô ≤ FA_WSR (0,33 lần / 30 ngày, tính lại) và (ii) trung vị giờ bật qua ô ≤ giờ bật trung vị của WSR trên SELECT + 2 h / 30 ngày, lấy cặp có **phát hiện sớm gộp** (mục 4) cao nhất; hòa thì τ lớn hơn, rồi h nhỏ hơn. Không cặp nào đạt thì A2 là `NO_CANDIDATE`.
- Ghi `m14_6_selected.json` (flush, fsync, bộ đếm log tăng dần) **trước** khi tạo bất kỳ đặc trưng nào của CONFIRM.

## 4. Chỉ số (chốt trước)

Phát hiện, lead, báo sai, giờ bật: đúng hàm chấm của m14_3/m14_5 (phát hiện nếu đợt báo bắt đầu trong [t_FS − 72 h, t_FS]; lead = t_FS − lúc bắt đầu của đợt báo sớm nhất trong khoảng đó; báo sai nếu đợt báo không giao [t_FS − 72 h, t_FS + 24 h] của đợt nào của ô; giờ bật như m14_5a). AI quyết mỗi giờ, WSR mỗi 10 phút, như m14_5.

- **Phát hiện sớm gộp E_L** = số (đợt × nút) được phát hiện với lead ≥ L / tổng số (đợt × nút), trên các ô có ≥ 1 đợt. L = 12 h cho verdict.
- **Phát hiện gộp D** = như trên, không xét lead (m14_5a).
- **Báo sai FA** = trung vị qua ô, lần / 30 ngày. **Giờ bật H** = trung vị qua ô, giờ / 30 ngày.
- Chọn chỉ số gộp làm chính vì trung vị qua ô của WSR chạm trần 1,00 trên SELECT (m14_5 mục 4), và vì chính chỉ số gộp là chỗ m14_5a thấy phần lợi không lặp lại.

**Bootstrap**, 2000 lần, `rng(17)`, cùng chỉ số cho các bộ báo khi so cặp:
- **theo lần chạy HYDRUS**, phân tầng theo (đất, cột): rút có hoàn lại 22 lần chạy (2 vị trí × 11 năm) trong mỗi tầng, tính lại E_L, D, FA, H từ các lần chạy đã rút;
- **theo ô**: rút có hoàn lại các ô, tính lại các chỉ số gộp trên các ô đã rút.

Có hai nhánh AI nên mỗi nhánh dùng KTC **97,5 %** (Bonferroni, phân vị 1,25–98,75).

## 5. Verdict (chốt trước)

Mọi so sánh trên CONFIRM, chuỗi đo, Δ = AI − WSR.

**Q14_6a, cho từng nhánh a ∈ {A1, A2}:**
- `EARLY_BETTER` nếu đủ cả bốn:
  1. ΔE_12 ≥ +0,05, và cận dưới KTC 97,5 % của ΔE_12 > 0 ở **cả hai** cách bootstrap;
  2. cận dưới KTC 97,5 % của ΔD > −0,05 (theo lần chạy): không bắt được ít đợt hơn một cách đáng kể;
  3. ΔFA ≤ +0,2 lần / 30 ngày (biên của m14_5);
  4. ΔH ≤ +2 giờ / 30 ngày.
- `EARLY_WORSE` nếu cận trên KTC 97,5 % của ΔE_12 < 0 ở cả hai cách bootstrap.
- `EARLY_NOT_BETTER`: còn lại. A2 không có cặp (τ, h) thì `NO_CANDIDATE`.

**Q14_6a tổng:** `AI_EARLIER_CONFIRMED` nếu ít nhất một nhánh `EARLY_BETTER` (report ghi rõ nhánh nào); `AI_EARLIER_WORSE` nếu mọi nhánh có ứng viên đều `EARLY_WORSE`; còn lại `AI_EARLIER_NOT_CONFIRMED`.

**Q14_6b** (A1, đúng quy tắc Q14_5a, KTC 95 %, bootstrap theo ô và theo lần chạy như m14_5 nhưng với 22 lần chạy mỗi tầng):
- `REPLICATED` nếu Δdet trung vị qua ô ≥ +0,05, cận dưới KTC > 0 ở cả hai cách, và ΔFA ≤ +0,2;
- `REVERSED` nếu cận trên KTC của Δdet < 0 ở cả hai cách;
- `NOT_REPLICATED`: còn lại.
- Report ghi thêm D gộp của A1 và WSR, vì đó là chỉ số m14_5a thấy không lặp lại.

**Dự đoán (viết trước khi chạy):**
- Q14_6a: `AI_EARLIER_CONFIRMED`, nhiều khả năng qua A1 (mình ước khoảng 65 %). Lý do: lead dài hơn là đặc tính có cấu trúc của mô hình dùng mưa, đã thấy ở cả SELECT lẫn EVAL. Rủi ro chính là điều kiện 3 (báo sai) với A1 và điều kiện 4 (giờ bật) với A2.
- Q14_6b: `NOT_REPLICATED` (khoảng 55 %), vì phần lợi về số đợt đã không lặp lại trên SELECT.

**Không chạy lại** với L, biên, lưới h, mô hình hay đặc trưng khác sau khi đã thấy CONFIRM. Mọi phân tích thêm sau khi thấy CONFIRM ghi là mô tả hậu kiểm.

## 6. Mô tả (không vào verdict)

- E_6, E_24; lead trung vị và phân vị 10–90 của từng bộ báo.
- A1, A2, WSR trên chuỗi không nhiễu.
- Theo vị trí (MCC, TT), theo cột, theo thời kỳ IMERG (2001–2009 / 2024–2025).
- **Bão Yagi (9/2024):** với cấu hình chính m14_2 (B2′(150), Rosetta Ks × 1, z = 150 cm, c′ = 5, φ′ = 30, β p50) ở MCC và TT, vẽ mưa, FS, và thời điểm bật của WSR, A1, A2 trên 5 nút từ 1/9 đến 15/9/2024 giờ địa phương. Ngày có sạt lở thật ở Yên Bái lấy từ một nguồn công khai, ghi tên nguồn, URL và ngày vào `m14_6_experiment_config.json` **trước** khi chạy bước `confirm`. Đây là minh họa: sự thật của m14_6 vẫn là FS < 1 của mô hình, và ngày sạt lở khu vực không phải nhãn của từng nút.

## 7. Gate

- **G1:** SHA256 đầu vào khớp manifest (m14_2, m14_3, m14_4, m14_5: parquet, CSV, `*_selected.json`, 5 file `HGB_s*.joblib`). Phiên bản scikit-learn bằng phiên bản trong `m14_5_model_manifest.json`; khác thì dừng. A1 và WSR tái lập đúng `m14_5_cell_metrics.csv` trên EVAL (sai số ≤ 1e−9), gồm 0,62 / 0,48 gộp (m14_5a).
- **G2:** chạy lại MCC 2017, Rosetta Ks × 1, B1 bằng đường code của m14_6 cho chuỗi trùng `m14_2_hydrus_obs.parquet` (NaN-aware, ≤ 1e−9). Mọi lần chạy CONFIRM `OK` với ngưỡng cân bằng nước như G3 của m14_2.
- **G3:** CONFIRM không chung năm với TRAIN, SELECT, EVAL; seed nút không trùng (mục 1.4).
- **G4:** `feature_names_in_` của 5 mô hình bằng 21 tên trong manifest; kiểm nhân quả như G4 của m14_5 trên 3 nút × 20 giờ của CONFIRM (thay ô sau b bằng NaN, đặc trưng tại b không đổi).
- **G5:** `m14_6_selected.json` được ghi trước khi tạo đặc trưng CONFIRM, kiểm bằng bộ đếm log.
- **G6:** `pytest tests/temporal` PASS.

## 8. Thứ tự chạy

Script `experiments/temporal/m14/run_m14_6_confirm.py`, mỗi bước ghi log và dừng nếu bước trước chưa có đầu ra:
1. `extend`: tải mưa CONFIRM, chạy 198 lần HYDRUS, kiểm G2.
2. `count`: tính FS và đợt nguy hiểm của CONFIRM, áp quy tắc dừng. Bước này chỉ đếm sự thật, không chạy bộ báo nào.
3. `dev`: một lần chạy SELECT, 2 nút; kiểm G1, G3, G4 và đường code của A2. Dev không đọc báo động hay chỉ số nào của CONFIRM.
4. Ghi deviation, commit code và deviation.
5. `select` (A2, ghi `m14_6_selected.json`) → ghi nguồn ngày Yagi → `confirm` → `report`. Mỗi bước chạy chính thức một lần. Gate FAIL thì ghi deviation, commit, báo Quynh trước khi chạy lại.

## 9. Đầu ra

- `results/m14_6/`: `m14_6_hydrus_obs_confirm.parquet`, `m14_6_run_status.csv`, `m14_6_select_grid.csv`, `m14_6_selected.json`, `m14_6_cell_metrics.csv`, `m14_6_episodes.csv` (mỗi đợt × nút × bộ báo: phát hiện, lead), `m14_6_verdict.json`, `m14_6_gate_result.json`, `m14_6_experiment_config.json`, `m14_6_environment.json`, `m14_6_report.md`, `m14_6_fig_yagi.png/pdf`, `m14_6_fig_lead.png/pdf`.
- Mirror trong `artifacts/results/m14_6/` (không mirror parquet lớn), gate trong `artifacts/gates/`, report trong `reports/m14_6_report.md`.
- Text LF; dataset parquet.

## 10. Cách đọc cho ĐATN (viết trước)

- `AI_EARLIER_CONFIRMED`: trong mô phỏng, AI cảnh báo sớm hơn luật WSR ở cùng mức báo sai, và điều này giữ trên 11 mùa mưa chưa dùng. Đây là đóng góp chính của phần AI: không phải "bắt nhiều hơn" mà "bắt sớm hơn". WSR vẫn là luật chính của hệ thống vì chưa có kiểm chứng trên dữ liệu đo; AI chạy song song (m16_5).
- `AI_EARLIER_NOT_CONFIRMED`: phần lợi của m14_5 là đặc thù của các mùa đã dùng. Kết luận của chương AI là phương pháp đánh giá (tách tập, đăng ký trước, xác nhận ngoài mẫu) cho thấy AI chưa vượt luật có thể giải thích.
- `AI_EARLIER_WORSE`: như trên, kèm phân tích nguyên nhân.
- Q14_6b được báo cáo cùng, bất kể kết quả: nếu `NOT_REPLICATED`, ĐATN không được viết "AI phát hiện nhiều hơn WSR".

## 11. Giới hạn (chốt trước, chép vào report)

- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định. AI và WSR được chấm trong cùng thế giới mô phỏng mà AI đã học: kết quả là giới hạn trên trong mô phỏng, không phải hiệu năng thật, không phải dự báo sạt lở.
- Mưa GPM ngày chia đều theo giờ; mưa của bộ báo chính là mưa đầu vào HYDRUS, không có sai số giữa mưa đo và mưa tác động. Phần lợi về lead dựa trên mưa vì vậy là trường hợp tốt nhất cho AI.
- Các ô dùng chung chuỗi đo; nhiều đợt đến từ cùng một trận mưa. Bootstrap theo lần chạy có 22 lần chạy mỗi tầng, tốt hơn 6 của m14_5 nhưng các đợt trong một mùa vẫn không độc lập.
- L = 12 h được chọn sau khi thấy lead của m14_5 (mục 0).
- Dải nhiễu từ hai nút Pukrongta mùa khô. Không QC, health, fusion hay độ nghiêng.
