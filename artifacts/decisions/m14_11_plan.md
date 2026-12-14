# m14_11 plan: chỉ số sẵn sàng vận hành của AI trong mô phỏng (từ kết quả đã có)

Ngày 2026-12-13. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_11_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `f8117f7` (đã có m14_7, m14_8, m14_9, m14_10, m14_10b). Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Sự thật là FS < 1 của mô hình HYDRUS, không phải sạt lở thật. Không có nội dung LSA.

**Không học lại, không chọn lại τ hay WSR*, không thêm đặc trưng, không đặt ngưỡng mới trên CONFIRM.** m14_11 chỉ đọc file chấm, mô hình và mirror đã có. Không sửa `src/`, `config/`, plan, script, kết quả, mô hình của m14_1–m14_10b, gói m16_1, m16_5, dashboard. Kết quả chính của chương AI vẫn là m14_7 trên chuỗi đo; m14_11 không thay verdict nào.

Provenance: chuỗi nút `SIMULATED_SENSOR` (dải nhiễu `THIRD_PARTY_SENSOR`), h, θ, FS `SIMULATED`, mưa IMERG `HISTORICAL_REMOTE_SENSING`; xác suất là đầu ra mô hình. Mọi bảng có cột `sensor_level` ∈ {M, S1, S0}.

## 0. Vì sao có m14_11, và những gì đã thấy trước

Ngày 13/12 Quynh cần chỉ số cho thấy AI có thể dùng trong thực tế. Không có dữ liệu sạt lở đo tại hiện trường, nên không chỉ số nào chứng minh được điều đó. m14_11 đo cái chứng minh được: **mức sẵn sàng để chạy song song (shadow) trong mô phỏng**, bằng những chỉ số người vận hành dùng: số lần báo sai mỗi nút mỗi mùa, thời gian báo trước, mức giảm khi cảm biến lỗi, thời gian suy luận và kích thước mô hình.

**Đã thấy trước khi viết plan:** mọi report, CSV, verdict của m14_2–m14_10b, m16_1–m16_6. Cụ thể: bảng chính m14_7 và m14_10 (E_6/12/24, D, FA là trung vị qua ô, H, lead trung vị, p10, p90), giá của lỗi (`m14_10_price_of_faults.csv`), học sạch chạy trên đo, tỷ lệ nút-mùa ổn định có ít nhất một báo nhầm (m14_10b), thời gian trang dashboard (m16_2, m16_5, m16_6). Mô hình đang chạy song song trên dashboard là HGB của m14_5 (m16_5, `m14_5_HGB_t27`), tức H5 của m14_7 (FA 5,55, H 19,9 / 30 ngày với mưa trong ngày thật).
**Chưa xem:** phân bố số báo sai theo từng nút-mùa (trung vị, p90, tỷ lệ nút-mùa "nặng") của bất kỳ bộ báo nào; tứ phân vị lead và tỷ lệ lead ≥ 2/6/12/24 h trong số đợt bắt được; thời gian suy luận và kích thước của mọi mô hình.

## 1. Đầu vào (chỉ đọc)

| Nguồn | File | Dùng cho |
| --- | --- | --- |
| m14_10 (máy Quynh) | `results/m14_10/score/CONFIRM/<run>_<lv>.parquet`, `<run>_<lv>_ep.parquet`, lv ∈ {M, S1, S0} | mọi bộ báo của CONFIRM ở 3 mức (đúng spec `confirm_spec` của m14_10) |
| m14_7 (máy Quynh) | `results/m14_7/score/CONFIRM/<run>.parquet`, `<run>_ep.parquet`, chỉ `mode == measured`, bộ báo `H5` | H5 = mô hình đang chạy song song trên dashboard |
| mô hình | `results/m14_7/models/` (H7, R7), `results/m14_10/models/` (H_S1, R_S1, H_S0, R_S0, RR), mô hình HGB của m14_5 (H5) | thời gian suy luận, kích thước; SHA256 và tên đặc trưng so manifest (invariant 7) |
| mirror (repo) | `m14_10_main_table.csv`, `m14_10b_stable_false.csv`, `m14_7_main_table.csv`, `m14_7_episodes.csv`, `m14_10_price_of_faults.csv`, `m14_10_clean_on_measured.csv`, `m16_*_page_timing.csv` | G1, và chép lại (không tính mới) |

192 lần chạy CONFIRM dùng được (6/198 `ERROR_MSG` bị bỏ như m14_7).

## 2. Bộ báo và vai trò

Đúng các bộ báo đã chấm trên CONFIRM ở mỗi mức trong m14_10, cộng H5 ở M:

| Mã | Vai trò trong m14_11 |
| --- | --- |
| WSR (κ 1, r 80) | luật chính hiện tại; mốc so sánh |
| WSR* (κ 0, r 80 ở S1, S0) | WSR chọn lại theo mức; mô tả |
| **R7** | **ứng viên chạy song song** (nhánh duy nhất đạt Q14_7a, sát ngưỡng) |
| H7 | nhánh thứ hai |
| H5 | mô hình đang chạy song song trên dashboard (m16_5); mô tả |
| RR | chỉ mưa; mốc "AI không cần cảm biến" |
| H_S1, R_S1, H_S0, R_S0 | học trên dữ liệu sạch; ở M cho thấy độ giòn khi gặp lỗi; mô tả |

## 3. Chỉ số

**3.1 Báo sai theo nút-mùa (mới).** Đơn vị u = (lần chạy, ô, chuỗi): một nút (S0: một chuỗi) theo dõi một cấu hình mái dốc trong một mùa 1/4–31/10. Từ file đếm: `n_false`, `n_days`, `n_ep`. Tốc độ r_u = n_false / n_days × 30. Báo, theo mức × bộ báo, cho mọi đơn vị và riêng đơn vị ổn định (n_ep = 0): số đơn vị; trung bình, trung vị, p75, p90, max của n_false mỗi nút-mùa; tỷ lệ đơn vị có 0 báo sai; tỷ lệ có ≥ 1; **tỷ lệ "nút-mùa nặng" r_u > 1** (hơn một báo sai mỗi tháng); FA gộp = Σ n_false / Σ n_days × 30. Tách thêm theo vị trí (MCC, TT).

**3.2 Thời gian báo trước (mới phần phân bố).** Từ file đợt: các dòng (đợt × chuỗi) được bắt (`detected`), `lead_h`. Báo: số đợt × chuỗi, D, p10, p25, trung vị, p75, p90 của lead; trong số đợt bắt được, tỷ lệ lead ≥ 2, 6, 12, 24 h; E_L = số bắt với lead ≥ L / mọi đợt × chuỗi, L ∈ {2, 6, 12, 24}. Tách theo vị trí và theo cột (B1, B2′150, B2′300).

**3.3 Thời gian bật H / 30 ngày:** chép bảng chính m14_10 (không tính mới).

**3.4 Chịu lỗi cảm biến (mô tả):** bảng mức × họ bộ báo (WSR cố định, WSR*, HGB của mức, RF của mức, RR) với D, E_12, FA gộp, tỷ lệ nút-mùa nặng, lead trung vị của 3.1–3.2; tỷ số giữ lại D(M)/D(S0) và D(M)/D(S1); chép KTC từ `m14_10_price_of_faults.csv` và dòng học sạch chạy trên đo từ `m14_10_clean_on_measured.csv`. Không nhãn (đã thấy giá của lỗi ở m14_10).

**3.5 Thời gian suy luận và kích thước (mới).** Với H7, R7, H5, RR, H_S1, R_S1, H_S0, R_S0 (đủ mọi seed, điểm = trung bình xác suất các seed như khi chấm): tổng byte file joblib; số seed; số cây hoặc vòng lặp; tổng số nút cây. Thời gian (`time.perf_counter`, một tiến trình, `n_jobs = 1` cho RF; đặt thuộc tính, không đổi dự đoán): (a) một bin 10 phút của một nút (1 dòng): 10 lần khởi động bỏ đi, 200 lần đo, báo p50, p99; (b) một nút-mùa (mọi bin 10 phút của nút đầu tiên, lần chạy CONFIRM đầu tiên, mức M): 5 lần, báo trung vị. Ma trận đặc trưng lấy bằng `M5.run_rows` của m14_10 (mức M) cho lần chạy CONFIRM đầu tiên; thời gian dựng chuỗi và đặc trưng cho 5 nút một mùa báo riêng (cận trên vì gồm cả sinh chuỗi). WSR: thời gian `src.temporal.warning.detectors.wsr` trên kênh 60 cm và mưa 10 phút của cùng nút-mùa (5 lần, trung vị). Ghi CPU, RAM, hệ điều hành, phiên bản thư viện.

**3.6 Pipeline và dashboard:** chép thời gian trang của m16_2, m16_5, m16_6 (kể cả G4 FAIL của m16_4/m16_4a1) từ mirror. Không đo lại.

## 4. Nhãn (chốt trước)

- **Q14_11a, gánh nặng báo sai (verdict, M):** Δ = tỷ lệ nút-mùa nặng (r_u > 1) của AI − của WSR, trên mọi đơn vị u ở mức M. Bootstrap theo lần chạy, phân tầng (đất, cột) như m14_7, 2000 lần, `rng(17)`, KTC 97,5 % (phân vị 1,25 và 98,75; hai nhánh R7, H7). Nhãn nhánh: `BURDEN_NOT_WORSE` nếu cận trên ≤ +0,05; `BURDEN_WORSE` nếu cận dưới > 0; còn lại `BURDEN_UNCLEAR`. Q14_11a = nhãn của nhánh R7; H7 báo cạnh. H5 − WSR cùng cách, chỉ mô tả.
- **Q14_11b, thời gian suy luận (verdict):** `LATENCY_FEASIBLE` nếu với mỗi mô hình R7, H7, H5: p99 của (a) ≤ 1,0 s và trung vị của (b) ≤ 60 s (ngân sách là 600 s giữa hai bin); ngược lại `LATENCY_NOT_FEASIBLE` (ghi mô hình nào).
- **Tổng:** `SHADOW_CANDIDATE_INSILICO` nếu Q14_11a = `BURDEN_NOT_WORSE` và Q14_11b = `LATENCY_FEASIBLE`; ngược lại `NOT_SHADOW_CANDIDATE`. Nhãn này chỉ có nghĩa: trong mô phỏng, R7 không làm người vận hành chịu thêm báo sai so với WSR và chạy kịp nhịp 10 phút, nên đủ điều kiện tối thiểu để chạy song song. Nó không nói R7 tốt hơn WSR, không nói hệ thống sẵn sàng ngoài thực địa.
- Thời gian báo trước, chịu lỗi, theo vị trí, theo cột: mô tả, không nhãn.

**Dự đoán (viết trước):** Q14_11a `BURDEN_NOT_WORSE` (khoảng 60 %; FA trung vị qua ô của R7 bằng WSR, H ngắn hơn, nhưng R7 có tỷ lệ nút-mùa ổn định bị báo nhầm cao hơn: 98,8 % so với 92,2 %). Q14_11b `LATENCY_FEASIBLE` (khoảng 95 %; RF 300 cây, một dòng, dưới 0,1 s). Tỷ lệ nút-mùa nặng của H5 ít nhất gấp 3 lần WSR (khoảng 85 %). Trong số đợt R7 bắt được, dưới một nửa có lead ≥ 6 h ở cột B2′150 (khoảng 80 %).

Không chạy lại với ngưỡng "nặng", biên +0,05, giới hạn thời gian hay đơn vị khác sau khi đã thấy kết quả. Ngưỡng khác chỉ được báo như độ nhạy mô tả, ghi deviation, không đổi nhãn.

## 5. Gate

- **G1 (tái lập):** từ file chấm, tính lại đúng từng giá trị: n_episode_nodes, n_detected, n_early12, E_6/12/24, D, lead trung vị, p10, p90 của mọi dòng `m14_10_main_table.csv`; tỷ lệ của `m14_10b_stable_false.csv`; dòng H5 (đo) của `m14_7_main_table.csv`; và phân bố lead của WSR, H7, R7, H5 ở M trùng `m14_7_episodes.csv` (chế độ `measured`). Sai thì dừng.
- **G2 (invariant 7):** SHA256 mọi file mô hình khớp manifest m14_5, m14_7, m14_10; `feature_names_in_` khớp danh sách đặc trưng; dự đoán với `n_jobs = 1` trùng dự đoán mặc định trên ma trận dùng cho 3.5 (≤ 1e−12).
- **G3:** `pytest tests/temporal` PASS, gồm test mới `tests/temporal/test_m14_11_ops.py` (hàm phân bố, tỷ lệ nặng, bootstrap trên dữ liệu nhỏ; lead của WSR M từ mirror trùng bảng chính m14_10).
- Gate FAIL: dừng, ghi deviation, báo Quynh.

## 6. Thứ tự chạy và đầu ra

Script `experiments/temporal/m14/run_m14_11_operational.py`, import m14_10, m14_7, m14_8 (không chép lại `score_run`, `run_rows`, `Models`). Bước: `dev` (G2, G1 trên 2 lần chạy, không ghi số tổng hợp) → commit code, test, deviation → `summarize` (đọc 192 × 3 + 192 file, G1 toàn bộ, 3.1–3.4, Q14_11a) → `latency` (3.5, Q14_11b) → `report` → `mirror`. Mỗi bước chính thức chạy một lần; không in chỉ số tổng hợp trước khi G1 toàn bộ đạt.

`results/m14_11/`: `m14_11_burden.csv`, `m14_11_burden_site.csv`, `m14_11_lead.csv`, `m14_11_lead_strata.csv`, `m14_11_robustness.csv`, `m14_11_latency.csv`, `m14_11_readiness_card.md`, `m14_11_verdict.json`, `m14_11_gate_result.json`, `m14_11_environment.json`, `m14_11_report.md`, hình phân bố báo sai mỗi nút-mùa và lead theo mức. Mirror vào `artifacts/results/m14_11/`, report vào `reports/`. Text LF. Dự kiến dưới 30 phút trên máy Quynh.

**Thẻ sẵn sàng** (`m14_11_readiness_card.md`, cho chương 5 và slide): một bảng, mỗi hàng một chỉ số (báo sai mỗi nút-mùa: trung vị, p90, tỷ lệ nặng; lead: trung vị, IQR, tỷ lệ ≥ 6 h; D ở M/S1/S0; thời gian suy luận; kích thước; trạng thái shadow; giới hạn), cột WSR, R7, H7, H5, RR.

## 7. Cách viết cho ĐATN (chốt trước)

- `SHADOW_CANDIDATE_INSILICO`: "Trong mô phỏng, R7 đạt các điều kiện tối thiểu đã đăng ký trước để chạy song song với luật WSR: không thêm báo sai cho người vận hành và chạy kịp nhịp đo 10 phút. WSR vẫn là luật quyết định cảnh báo."
- `NOT_SHADOW_CANDIDATE`: nêu điều kiện nào không đạt và giữ AI ở mức nghiên cứu.
- Mọi trường hợp: nêu H5 (mô hình đang chạy song song trên dashboard) với số của nó; đổi mô hình song song trên dashboard là quyết định riêng, ngoài m14_11.
- **Không được viết:** "AI cảnh báo sớm hơn WSR", "AI phát hiện nhiều hơn" như kết luận, "chứng minh thực tiễn", "sẵn sàng vận hành", "đã kiểm chứng ngoài thực địa".

## 8. Giới hạn (chốt trước, chép vào report)

- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định; mọi số là giới hạn trên trong mô phỏng, không phải hiệu năng thật.
- Không chuyển được sang đất khác (m14_5 Q14_5b `NOT_TRANSFER`); mô hình nhớ đường cong giữ nước của 3 loại đất (m14_10).
- R7 chủ yếu dựa vào mưa: ở lúc bật, mưa chiếm 72–84 % |φ| (m14_9); RR chỉ mưa đạt D gần R7.
- Nhãn Q14_7a của R7 sát ngưỡng (ΔE_12 +0,0502 so với +0,05); 6/198 lần chạy CONFIRM bị bỏ (`ERROR_MSG`), có cấu hình chính TT 2003.
- Nút-mùa là đơn vị mô phỏng: các ô dùng chung chuỗi đo, các đợt trong một mùa không độc lập. Dải lỗi từ hai nút Pukrongta mùa khô. Không QC, health, fusion hay độ nghiêng trong chuỗi chấm.
- Thời gian suy luận đo trên máy của Quynh, không trên gateway hay vi điều khiển thật.
