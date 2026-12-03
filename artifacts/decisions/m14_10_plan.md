# m14_10 plan: nhánh phụ "cảm biến không lỗi" và "cảm biến hoàn hảo" (cận trên, giá của lỗi cảm biến)

Ngày 2026-12-03. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_10_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `9070aee` (đã có m14_7, m14_8, m14_9). Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA. Sự thật là FS < 1 của mô hình HYDRUS, không phải sạt lở thật.

Không sửa: `src/` (kể cả `src/iot/simulator/sensor.py`); `config/`; plan, script, kết quả, mô hình của m14_1–m14_9; gói m16_1, m16_5; trang Mô phỏng m16_6. **Kết quả chính của ĐATN vẫn là m14_7 trên chuỗi đo (có lỗi).** m14_10 là nhánh phụ, không thay verdict nào của m14_7, m14_8, m14_9.

Provenance: HYDRUS h, θ, FS `SIMULATED`; chuỗi nút ảo ở mọi mức `SIMULATED_SENSOR`; mưa IMERG `HISTORICAL_REMOTE_SENSING`; dải nhiễu `THIRD_PARTY_SENSOR` (Pukrongta, qua `config/simulator_v1.yaml`). Mỗi dòng dữ liệu mới mang cột `sensor_level` ∈ {M, S1, S0}; không trộn các mức trong một bảng mà không có cột này.

## 0. Vì sao có m14_10, và những gì đã thấy trước

Ngày 3/12 Quynh hỏi: nếu bỏ phần lỗi trong mô phỏng thì sao, và muốn thử dựng dữ liệu không lỗi. Bỏ lỗi khỏi bộ dữ liệu chính sau khi đã thấy kết quả là chỉnh dữ liệu theo kết quả, nên m14_10 **giữ nguyên chuỗi đo** và thêm hai mức cảm biến làm nhánh phụ, với câu hỏi ghi trước:
1. Nếu cảm biến không lỗi (hoặc hoàn hảo), AI có hơn WSR không, khi **cả hai** được chọn lại tham số trên cùng tập SELECT, cùng quy tắc, cùng ngân sách báo sai?
2. Khi độ ẩm hoàn hảo, độ ẩm có giúp AI hơn một mô hình chỉ dùng mưa không? (m14_9: ở R7, mưa chiếm 72 % |φ| tại lúc bật.)
3. Lỗi cảm biến làm mất bao nhiêu khả năng phát hiện của WSR và của AI (giá của lỗi, dùng cho chương QC)?
4. Nếu học AI trên dữ liệu sạch rồi chạy trên chuỗi đo thì sao?

**Đã thấy trước khi viết plan:** mọi report, CSV, verdict của m14_2–m14_9. Riêng chuỗi không nhiễu (= mức S0 dưới đây) trên CONFIRM đã thấy: WSR (κ = 1, r = 80) E_12 0,203, D 0,636, FA 0,55; H7 và R7 (học trên chuỗi đo) E_12 0,094 và 0,181 (m14_7 Q14_7c). m14_8 có luật một biến trên chuỗi đo.
**Chưa xem:** mức S1 ở bất kỳ tập nào; mọi mô hình học trên S1 hoặc S0; lưới WSR ở S1, S0 với mưa m14_7; mô hình chỉ mưa RR.

## 1. Ba mức cảm biến

| Mức | Tên | Chuỗi 10 phút 20/40/60 cm | Số chuỗi mỗi lần chạy |
| --- | --- | --- | --- |
| M | đo (m14_7, không đổi) | `make_node` của m14_3 với seed cũ: offset0 + bước nhảy lắp lại + AR(1) + glitch, làm tròn %, kẹt 100 ở 20 cm, số 0 giả, mất gói Gilbert–Elliott, mất kết nối, số 0 khởi động | 5 nút |
| **S1** | **không lỗi** | 100θ + offset0 của nút + AR(1) của nút, làm tròn %, kẹp 0–100. **Bỏ:** glitch, bước nhảy lắp lại, kẹt 100, số 0 giả, mất gói, mất kết nối, số 0 khởi động | 5 nút, đúng seed của M |
| **S0** | **hoàn hảo** | 100θ đúng (chuỗi `noiseless` của m14_7: không lệch, không nhiễu, không làm tròn, không mất) | 1 |

- S1 giữ đúng các lần rút ngẫu nhiên của M để so cặp từng nút. `sensor.draw` cộng AR(1) và glitch vào một mảng, nên script m14_10 viết `draw_parts(p, rng, n, nr)` chép đúng thứ tự rút của `sensor.draw` nhưng trả AR(1) và glitch riêng. Gate G2 kiểm nó trùng `sensor.draw` từng giá trị. Không sửa `src/`.
- offset0 (lệch hiệu chuẩn) và AR(1) là sai số đo, không phải lỗi; chúng ở lại trong S1. Phần S0 − S1 là "giá của nhiễu, lệch và làm tròn"; phần S1 − M là "giá của lỗi".
- HYDRUS, mưa giờ, lần chạy, lần chạy bị bỏ, ô, sự thật, nhãn f24, 21 đặc trưng, nhân quả: đúng m14_7, đọc từ `results/m14_7/` (SHA256 so manifest m14_7). Không chạy HYDRUS.

## 2. Bộ báo (chốt trước)

Ngân sách báo động chung cho mọi mức: FA_ref = 0,3954 / 30 ngày, H_ref = 7,097 h / 30 ngày (WSR κ = 1, r = 80 trên SELECT chuỗi đo, `m14_7_selected.json`). **Quy tắc a** = quy tắc Q14_7a: trên SELECT của mức đó, FA ≤ FA_ref và H ≤ H_ref, tối đa E_12, hòa thì τ lớn hơn (với WSR: r lớn hơn, rồi κ nhỏ hơn, tức ít báo động hơn); h = 0.

| Mã | Bộ báo | Học | Tham số |
| --- | --- | --- | --- |
| WSR | κ = 1, r = 80 (luật chính hiện tại) | không | không đổi; tham chiếu, mô tả |
| WSRℓ* | WSR, lưới m14_4: κ ∈ {0, 1, 2} × r ∈ {30, 50, 80, 120} mm / 72 h, trên kênh 60 cm của mức ℓ | không | quy tắc a trên SELECT ℓ |
| H7, R7 | mô hình m14_7 (học trên M) | không học lại | τ Q14_7a của m14_7, không đổi |
| H_S1, R_S1 | HGB (5 seed), RF (seed 17), đúng công thức và siêu tham số của H7, R7 | TRAIN S1 (5 nút) | quy tắc a trên SELECT S1 |
| H_S0, R_S0 | như trên | TRAIN S0 (1 chuỗi mỗi lần chạy) | quy tắc a trên SELECT S0 |
| RR | RF đúng siêu tham số R7, chỉ 3 đặc trưng `rain_1h`, `rain_24h`, `rain_72h`, nhãn f24 | TRAIN S0 (mưa giống nhau ở mọi mức) | quy tắc a trên SELECT S0 |

- Với mỗi mức ℓ ∈ {M, S1, S0}: WSRℓ* được chọn lại để không chỉ AI được chỉnh theo dữ liệu sạch.
- Manifest mô hình (invariant 7) cho H_S1, R_S1, H_S0, R_S0, RR: đường dẫn và SHA256 bảng TRAIN, tên đặc trưng theo thứ tự (21 hoặc 3), siêu tham số, seed, phiên bản thư viện, τ và cách chọn; kiểm `feature_names_in_`.
- `m14_10_selected.json` (WSRℓ* của 3 mức, τ của 5 mô hình mới, kết quả SELECT của chúng) ghi trước khi dựng bất kỳ đặc trưng CONFIRM nào của S1 hoặc S0, bộ đếm log như m14_7. Mô hình không có ứng viên: `NO_CANDIDATE`, nhánh đó chỉ còn mô tả.

## 3. Câu hỏi, verdict và dự đoán (chốt trước)

Chỉ số, bootstrap (theo lần chạy phân tầng (đất, cột) và theo ô, 2000 lần, `rng(17)`), cách chấm: đúng m14_7 (`Strata7`, `M6.Scorer6`, import). Chênh lệch giữa hai mức dùng cùng chỉ số bootstrap (cùng lần chạy, cùng ô) nên là so cặp.

- **Q14_10a (verdict, S1):** H_S1 và R_S1 so với WSR_S1*, trên CONFIRM S1, **đúng điều kiện (1)–(4) của Q14_7a**, KTC 97,5 % (hai nhánh), cả hai cách bootstrap. Nhãn nhánh `EARLY_BETTER` / `EARLY_WORSE` / `EARLY_NOT_BETTER`; tổng `S1_AI_EARLIER_CONFIRMED` / `S1_AI_EARLIER_WORSE` / `S1_AI_EARLIER_NOT_CONFIRMED`. Gate L1 của m14_7 (> 12,5 % lần phát hiện bật ở giờ đầu ngày UTC → hậu tố `_SHORTCUT_SUSPECT`).
- **Q14_10b (verdict, S0):** như Q14_10a cho H_S0, R_S0 so với WSR_S0*, nhãn tiền tố `S0_`.
- **Q14_10c (verdict, S0):** R_S0 so với RR trên CONFIRM S0. `MOISTURE_ADDS` nếu cận dưới KTC 95 % của ΔD > 0 ở cả hai cách bootstrap **và** ΔFA điểm ≤ +0,10 / 30 ngày; `MOISTURE_HURTS` nếu cận trên ΔD < 0 ở cả hai cách; còn lại `MOISTURE_ADDS_NOTHING`. Cùng phép so ở S1 (R_S1 vs RR) và M (R7 vs RR) chỉ mô tả.
- **Q14_10d (mô tả, giá của lỗi):** E_12, D, FA, H, lead trung vị của WSR, WSRℓ*, mô hình HGB và RF của từng mức (M: H7, R7) ở M, S1, S0; Δ(S1 − M) và Δ(S0 − S1) với KTC 95 % so cặp. Báo riêng cho WSR (κ = 1, r = 80) vì đây là luật trong hệ thống.
- **Q14_10e (mô tả, học sạch chạy trên đo):** H_S1, R_S1, H_S0, R_S0 với τ của chính chúng, chấm trên CONFIRM M; so với H7, R7 và WSR trên M.
- **Q14_10f (mô tả, tùy chọn):** nếu code m14_9 import được mà không sửa, tỷ lệ nhóm đặc trưng (độ ẩm mức, độ ẩm thay đổi, độ hợp lệ, mưa) của trung bình |φ| tại lúc bật cho R_S1, R_S0 (≤ 1000 lần bật mỗi mô hình, `default_rng(17)`), đặt cạnh R7 của m14_9. Không vào verdict.

**Dự đoán (viết trước):**
- Q14_10a: `S1_AI_EARLIER_NOT_CONFIRMED` (khoảng 60 %). Bỏ lỗi giúp WSR nhiều như giúp AI, và WSR được chọn lại.
- Q14_10b: `S0_AI_EARLIER_NOT_CONFIRMED` (khoảng 60 %). WSR κ = 1, r = 80 trên S0 đã có E_12 0,203.
- Q14_10c: `MOISTURE_ADDS` (khoảng 55 %); nếu có thì phần cộng thêm nhỏ (ΔD < +0,05).
- Q14_10d: WSR được lợi từ dữ liệu sạch nhiều hơn RF (đã biết ΔD ≈ +0,14 cho WSR κ = 1, r = 80 từ M lên S0); phần lớn giá nằm ở S1 − M (lỗi) chứ không ở S0 − S1 (nhiễu) (khoảng 60 %).
- Q14_10e: R_S0 chạy trên M kém R7 trên M về D hoặc FA (khoảng 75 %): mô hình chưa từng thấy số 0, 100, chỗ trống.

Không chạy lại với mức cảm biến, mô hình, đặc trưng, nhãn, τ hay quy tắc khác sau khi đã thấy CONFIRM của S1 hoặc S0. Không đổi định nghĩa S1 (thêm hay bớt thành phần lỗi) sau khi đã thấy SELECT.

## 4. Gate

- **G1:** SHA256 đầu vào m14_7 (`hydrus_obs_{train,select,confirm}.parquet`, `rain_hourly.parquet`, `run_status.csv`, mô hình và `model_manifest.json`, `selected.json`); scikit-learn bằng phiên bản m14_7. Tái lập trên SELECT: chấm lại 2 lần chạy SELECT ở mức M với WSR, H7, R7 (τ m14_7) phải trùng file `results/m14_7/score/SELECT/{name}.parquet` của các bộ báo đó (NaN-aware, ≤ 1e−9).
- **G2:** (i) `draw_parts` trùng `sensor.draw` ở mọi trường với 20 seed, và AR(1) + glitch = `noise` đúng từng giá trị; (ii) chuỗi S1 không có NaN, bằng `clip(rint(100θ + offset0 + AR(1)), 0, 100)` tính độc lập; (iii) chuỗi S0 trùng chuỗi `noiseless` của `node_series` m14_7; (iv) nút S1 dùng đúng seed nút M (so bảng seed m14_7 G3).
- **G3:** tên đặc trưng (21 cho HGB, RF; 3 cho RR); kiểm nhân quả như m14_5 G4 trên 3 chuỗi × 20 giờ ở S1 và S0 (SELECT trong `dev`, CONFIRM ở đầu `confirm`).
- **G4:** `m14_10_selected.json` trước đặc trưng CONFIRM của S1, S0.
- **G5:** `pytest tests/temporal` PASS, gồm test mới `tests/temporal/test_m14_10_clean.py`: G2 (i)–(ii) trên chuỗi ngắn; checkpoint chạy tiếp như m14_7 6a.
- Quy tắc dừng: gate FAIL thì dừng, ghi deviation, báo Quynh.

## 5. Thứ tự chạy

Script `experiments/temporal/m14/run_m14_10_clean_sensor.py`, import từ `run_m14_7_hourly_rain.py` (và qua đó m14_2–m14_6); không chép lại `run_rows`, `node_features`, `Scorer6`, `Strata7`, `score_run`, `context7`. Các bước:
1. `dev`: G1, G2, G3 (SELECT), fit thử trên dòng của 1 lần chạy TRAIN. Không đọc CONFIRM.
2. Ghi deviation, commit code + test + deviation, push.
3. `train` (bảng TRAIN S1, S0; 5 mô hình mới) → `select` (lưới τ của m14_7 cho mô hình, lưới WSR 12 ô cho mỗi mức; ghi `m14_10_selected.json`) → `confirm` (M, S1, S0) → `report` → `mirror`. Mỗi bước chạy chính thức một lần.
4. Checkpoint và chạy tiếp: đúng mục 6a của plan m14_7 (đơn vị, ghi nguyên tử, khóa cấu hình bằng SHA256 script, plan, selected, đầu vào; không in chỉ số tổng hợp nào của `confirm` trước khi đủ mọi lần chạy).

Ước tính trên máy Quynh: dựa trên m14_7, `train` khoảng 30 phút (RF trên 2,75 triệu dòng S1 khoảng 17 phút), `select` và `confirm` mỗi bước dưới 30 phút.

## 6. Đầu ra

`results/m14_10/`: `m14_10_train_table_{S1,S0}.parquet` (bộ dữ liệu sạch, có `sensor_level`, `provenance`, khóa lần chạy, nút, giờ, 21 đặc trưng, f24), `models/`, `m14_10_model_manifest.json`, `m14_10_select_grid.csv`, `m14_10_selected.json`, `m14_10_cell_metrics.csv`, `m14_10_episodes.csv`, `m14_10_start_hour.csv`, `m14_10_verdict.json`, `m14_10_gate_result.json`, `m14_10_experiment_config.json`, `m14_10_environment.json`, `m14_10_report.md`, hình lead theo mức. Mirror vào `artifacts/results/m14_10/` (không mirror parquet lớn, mô hình; ghi hash), gate vào `artifacts/gates/`, report vào `reports/`. Text LF.

Report có bảng chính dạng 3 mức × bộ báo (E_12, D, FA, H, lead) và bảng "giá của lỗi" Δ(S1 − M), Δ(S0 − S1).

## 7. Cách đọc cho ĐATN (viết trước)

- Mọi kết quả: chương AI vẫn dùng m14_7 (chuỗi đo) làm kết quả chính. m14_10 viết là "cận trên khi cảm biến tốt hơn" và "giá của lỗi cảm biến", đặt sau m14_7, không thay nó. Report và ĐATN nêu cả ba mức, không chỉ mức có số đẹp nhất.
- **AI không hơn WSR ở S1 và S0:** kể cả khi cảm biến không lỗi, AI không hơn luật WSR được chọn lại cùng quy tắc; phần lợi nhỏ của R7 ở m14_7 là do chịu lỗi tốt hơn, không phải do thấy điều WSR không thấy.
- **AI hơn WSR ở S1 hoặc S0:** "trong mô phỏng, nếu cảm biến không lỗi thì AI có thể hơn WSR"; đây là lập luận cho đầu tư vào QC và chất lượng cảm biến, không phải kết quả hiệu năng của hệ thống. Không đưa mô hình học trên S1 hoặc S0 vào dashboard hay `fuse()`.
- **Q14_10c `MOISTURE_ADDS_NOTHING`:** trong mô phỏng này, kể cả độ ẩm hoàn hảo cũng không giúp AI hơn mô hình chỉ dùng mưa; viết như một giới hạn của cách đặt bài toán (FS < 1 của HYDRUS do mưa điều khiển, kênh 20–60 cm nông).
- Giá của lỗi (Q14_10d) đi vào chương QC: con số cho thấy QC và health cần thiết đến đâu, kèm giới hạn mục 8.
- **Không được viết:** "bỏ lỗi thì AI tốt hơn" như một kết quả của hệ thống; "dữ liệu sạch" như dữ liệu đo thật; AI tốt hơn hoặc báo sớm hơn WSR (trừ đúng câu có điều kiện ở trên).

## 8. Giới hạn (chốt trước, chép vào report)

- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định; mọi số là giới hạn trên trong mô phỏng.
- S0 không có cảm biến thật nào đạt được; S1 giả định QC loại hết lỗi mà không mất dữ liệu, cũng là giả định lạc quan.
- Thành phần lỗi lấy dải từ hai nút Pukrongta mùa khô; giá của lỗi phụ thuộc dải đó.
- CONFIRM là các mùa đã dùng ở m14_6, m14_7; chuỗi S0 trên CONFIRM đã thấy một phần (mục 0).
- Hai verdict Q14_10a, Q14_10b dùng KTC 97,5 % cho hai nhánh mỗi verdict, không hiệu chỉnh thêm giữa các mức.
- Các ô dùng chung chuỗi đo; các đợt trong một mùa không độc lập. Không QC, health, fusion hay độ nghiêng.
