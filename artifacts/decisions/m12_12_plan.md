# m12_12 plan: độ ẩm bão hòa ở 40–60 cm, độ phủ cảnh báo và các đối chứng đơn giản, trên nút mới

Ngày: 2026-10-21. Plan này được commit và mở PR trước khi viết code m12_12 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_12_deviations.md`, commit trước khi chạy tiếp. Base: nhánh `m12_11` tại `534f05f`. Đây là prototype thử nghiệm và không được tuyên bố là hệ thống vận hành (invariant 5).

Không sửa:
- `src/iot/quality/thresholds.py`;
- M11, m12_1–m12_11 (kể cả các script `run_m12_7…`, `run_m12_8…`, `run_m12_10…`, `run_m12_11…`) và kết quả của chúng.

Không có nội dung LSA.

Provenance:
- Mưa đầu vào là `HISTORICAL_REMOTE_SENSING` (GPM IMERG V07, ba tệp 2010–2016 và ba tệp 2017–2023 của m12_10/m12_11).
- Nút ảo, sự kiện và lần báo là `SIMULATED_SENSOR`.
- Nhiễu cảm biến ước lượng từ nửa TRAIN Pukrongta (`THIRD_PARTY_SENSOR`) như m12_7.
- Không đọc nửa TEST Pukrongta. Các con số Node2 TEST dưới đây chỉ là lý do đặt câu hỏi, không dùng để hiệu chỉnh.

## 0. Vì sao có m12_12

Phản biện nội bộ bài AI4CONS (2026-10-21) nêu ba điểm cần thí nghiệm. Cả ba đều được đưa ra **sau khi xem m12_7–m12_11**.

- **M2, bão hòa.** Trên dữ liệu thật, Node2 TEST có 54% số ô bằng 100 ở 40 cm và 41% ở 60 cm. Mức đo thật ở 60 cm là 72–99%, còn ở nút ảo là 44% (m12_9). Nút ảo không bao giờ đọc 100 ở 40–60 cm. Số đọc 100 xuất hiện lúc đất ướt, đúng lúc cần cảnh báo, nên kết quả W1/W2 có thể phụ thuộc vào điều bộ mô phỏng bỏ qua.
  - Pipeline hiện tại coi 100 là số đọc hợp lệ, vì `racd.layer0` chỉ loại NaN, ≤ 0 và > 100.
  - Phép bù bước nhảy (m12_8, J = 10) sẽ trừ đi một bước nhảy lên 100 nếu bước đó ≥ 10.
- **M4, độ phủ.** Ngưỡng tương đối so với nền 7 ngày có thể "nuốt" trạng thái nguy hiểm kéo dài, vì nền tăng theo độ ẩm. m12_11 cho thấy cảnh báo độ ẩm chỉ bắt được đợt nguy hiểm cuối trên 1/13 và 6/13 nút phá hủy. Bài báo hiện chỉ nêu cơ chế này như giả thuyết, và chưa có chỉ số đo tỷ lệ thời gian nguy hiểm có cảnh báo.
- **M6, đối chứng.** Kết luận "dự báo 6 h không giúp" mới so với W1 (đo) và W2b (ngoại suy 1 h). Kết luận này cần thêm các đối chứng đơn giản mà người thiết kế sẽ thử trước: ngoại suy có làm trơn, luật mưa và độ ẩm, và ngưỡng tuyệt đối theo từng nút. Thêm vào đó là phép đếm lần bù bước nhảy nhầm (mục phụ 2 của phản biện).

Vì mọi thiết kế ở đây đưa ra sau khi xem kết quả, m12_12 dùng **nút mới** (seed chưa dùng) và báo mọi biến thể. Năm mưa TEST 2010–2016 đã được nhìn ở m12_11, và điều này được ghi là giới hạn.

Câu hỏi:
- **Q12a (M2):** khi cảm biến ở 40–60 cm đọc 100 lúc đất gần bão hòa, kết quả của W1 và W2[G, HGB] có thay đổi đáng kể không? Cách xử lý số đọc 100 nào giữ được phát hiện?
- **Q12b (M4):** cảnh báo độ ẩm phủ được bao nhiêu phần thời gian nguy hiểm, và độ phủ có giảm với các đợt nguy hiểm dài không?
- **Q12c (M6):** đối chứng đơn giản (W2s, R1) có báo sớm hơn W1 theo quy tắc Q2′ không? W2[G, HGB] có hơn chúng không?
- **Q12d (mô tả):** ngưỡng tuyệt đối theo từng nút với θ_crit biết trước có sai số (A2), và số lần bù bước nhảy nhầm.

## 1. Nút và mưa

Bộ mô phỏng, đất, biến dạng, θ_crit, lớp cảm biến và quy tắc gán cửa sổ mưa được giữ như m12_11:
- `make_node_11` gọi `m10.make_node_vn` với cách tách tam giác;
- cửa sổ 60 ngày theo `rng(10000 + seed)`;
- thứ tự năm rồi điểm.

Các tập nút:

| Tập | Chỉ số i | `seed_base` | Năm mưa | Số nút |
|---|---|---|---|---|
| VAL | 24–31 | 8300, 8400, 8500 | 2019–2023 | 24 |
| TEST-in | 32–39 | 8300, 8400, 8500 | 2010–2016 | 24 |
| TEST-out | 40–47 | 8300, 8400, 8500 | 2010–2016 | 24 |

- Seed 8324–8547 chưa dùng ở m12_7–m12_11. Các khoảng đã dùng: 3000–3047, 5000–7047, 8024–8247; dev dùng 9000+.
- Tên nút là `V12_{seed}`.
- Như m12_11, TEST-out chỉ khác ở thoát nước.

## 2. Biến thể cảm biến

- **S0:** lớp cảm biến m12_7, không đổi.
- **S1 (bão hòa, chính):** hậu xử lý trên chuỗi đo X của nút S0, giữ nguyên mọi lần rút ngẫu nhiên khác.
  - Mỗi nút rút ε₄₀, ε₆₀ ~ U(0, 5) điểm θ từ `np.random.default_rng(30000 + seed)`.
  - Ở độ sâu d ∈ {40, 60}, mọi ô có θ_d thật ≥ θ_s,d − ε_d được đặt X = 100 và gán nhãn `AMBIGUOUS_100`.
  - Ô mất gói (NaN), ô bằng 0 (`FAULT_ZERO`, `FAULT_STARTUP`) và 20 cm (đã có đoạn kẹt 100) giữ nguyên.
  - Nút được dựng lại bằng `m7.build_node` trên X và nhãn mới; tilt, θ, D, mưa giữ nguyên.
  - Lý do chọn U(0, 5): cùng cỡ với δ = θ_s,60 − θ_crit ∈ [1,5; 7], nên bão hòa thường bắt đầu quanh lúc vào trạng thái nguy hiểm. Đây là **giả định**: nửa TRAIN thật có gần 0 ô bằng 100 ở 40–60 cm, nên không hiệu chỉnh được.
- **S1w (mô tả):** như S1 nhưng ε ~ U(0, 10), tức bão hòa bắt đầu trước trạng thái nguy hiểm. Các bảng của S1w được báo kèm, nhưng không có verdict.

Ba cách xử lý số đọc 100 ở 60 cm, áp cho W1 và W2[G, HGB]:
- **HA (như hiện tại):** 100 là số đọc hợp lệ; `compensate`, `baseline`, Δ̂ của m12_8 không đổi.
- **HM (loại):** ô 100 ở 40 và 60 cm được coi là không hợp lệ trước khi vào `compensate` và đặc trưng của H. Bộ báo giữ trạng thái gần nhất như m12_7 D9.
- **HS (bão hòa là cờ):** cảnh báo bật nếu W1 (hoặc W2) theo HA bật, hoặc X₆₀ = 100 ở ít nhất 3 ô hợp lệ liên tiếp (30 phút). Bộ "W1S" là tên của W1 với HS.

W3 dùng góc nghiêng, không phụ thuộc cảm biến độ ẩm, nên giống hệt giữa S0, S1 và S1w. Code kiểm điều này, và nó không được tính là kết quả.

## 3. Bộ dự báo và bộ cảnh báo

- **H:** HGB fit lại đúng như m12_11, trên TRAIN-G (24 seed `3000 + i`, mưa GPM 2017–2018, S0) và trên TRAIN-M (mô tả).
  - H **không** được fit lại trên dữ liệu S1, để mô phỏng tình huống bộ dự báo học trên cảm biến không bão hòa rồi gặp cảm biến bão hòa khi lắp đặt.
  - G2 kiểm Δ̂ của H trên một nút m12_11 trùng từng giá trị.
- **W1, W2[G, HGB], W2b, W3:** như m12_8 và m12_11, gọi hàm không sửa.
- **W2s (ngoại suy làm trơn):**
  - Δ̂s(t) = 36 × độ dốc hồi quy OLS của x̃ trên các ô hợp lệ trong (t − 18, t], cần ít nhất 12 ô hợp lệ, nếu không thì NaN.
  - W2s = x̃ + Δ̂s − b.
- **R1 (mưa và độ ẩm):**
  - Bật khi có ít nhất một ô hợp lệ với `raindrop` > 0 trong (t − 36, t], và đồng thời x̃ − b ≥ ρ′.
  - Mưa lấy từ kênh mưa của chính nút. Bộ này không dùng dự báo.
- **A2(e) (ngưỡng tuyệt đối theo từng nút, chuẩn trên):**
  - Bật khi x̃ ≥ θ_crit + offset0_60 + u, với u ~ U(−e, e) từ `rng(31000 + seed)` và e ∈ {0, 5, 10}.
  - Bộ này giả định người thiết kế biết θ_crit và offset ban đầu của cảm biến với sai số e. Không chọn ngưỡng. Chỉ mô tả.
- **W1L (mô tả, ứng viên sửa M4):**
  - Như W1, nhưng khi cảnh báo bật thì nền được giữ ở giá trị lúc bật.
  - Cảnh báo tắt khi x̃ − b_giữ < ρ/2.
  - Ngưỡng ρ chọn trên VAL.

Ngưỡng của W1, W2[G, HGB], W2b, W2s, R1 và W1L chọn trên 24 nút VAL đúng luật m12_8 mục 5 (`RHO_GRID`, FA ≤ 0,5/30 ngày, thời gian báo giả ≤ 5%):
- chọn riêng cho từng biến thể (S0, S1, S1w) và từng cách xử lý (HA, HM, HS);
- ghi vào `m12_12_thresholds.json` trước dòng log "TEST warning evaluation starts".

W3 dùng τ chọn trên VAL như m12_11.

## 4. Chỉ số

- Sự kiện, phát hiện, thời gian báo trước, đợt báo giả và thời gian báo giả: đúng m12_8 mục 2–4.
- **Độ phủ (mới):**
  - Với mỗi sự kiện đánh giá được, độ phủ = tỷ lệ ô trong [t_c, t_e) có cảnh báo bật.
  - Báo trung vị và trung bình trên mọi sự kiện, và trên các sự kiện được phát hiện.
  - Tách theo độ dài sự kiện: < 24 h, 24–72 h, > 72 h (chốt trước).
  - Kèm độ tăng nền trong sự kiện: b(t_e − 1) − b(t_c), trung vị.
- **Đợt cuối trước phá hủy:** số nút phá hủy mà đợt nguy hiểm cuối được phát hiện, như m12_11 `failure_descriptive`.
- **Bù bước nhảy nhầm:**
  - Trên mọi nút TEST S0 và S1, đếm số bước bị `compensate` trừ đi mà không trùng (±1 ô) với một lần lắp lại cảm biến ghi trong `params["reinstalls"]` ở 60 cm.
  - Báo riêng các bước nằm trong [t_c, t_e) của một sự kiện.

## 5. Quy tắc diễn giải (chốt trước)

Quy tắc Q2′ của m12_8 mục 6:
- áp trên cả TEST-in và TEST-out, mất gói 0%;
- ba điều kiện: trung vị hiệu cặp ≥ 1 h; phát hiện không thấp hơn; báo giả/30 ngày ≤ +0,1 và thời gian báo giả ≤ +1 điểm %;
- dưới 5 cặp thì `NOT_EVALUABLE`.

**Q12a (bão hòa).** Với W1 và W2[G, HGB] theo HA:
- `SENSITIVE` nếu tỷ lệ phát hiện ở S1 thấp hơn S0 ít nhất 0,10 ở ít nhất một nhóm TEST, hoặc verdict Q2′ của W2[G, HGB] so với W1 khác giữa S0 và S1.
- Ngược lại là `ROBUST`.

**Q12a′ (cách xử lý, chỉ dưới S1).** HM hoặc HS là `IMPROVES` so với HA khi đạt cả ba điều kiện ở cả hai nhóm TEST:
- tỷ lệ phát hiện cao hơn ít nhất 0,05;
- báo giả/30 ngày không cao hơn quá +0,1;
- thời gian báo giả không cao hơn quá +1 điểm %.

Ngược lại là `NO_IMPROVEMENT`. Không chọn cách xử lý "tốt nhất" từ TEST; bài báo báo cả ba.

| Q12a (W1) | Diễn giải cho bài báo |
|---|---|
| ROBUST | Kết luận về W1 và W2 không đổi khi cảm biến bão hòa ở 40–60 cm. |
| SENSITIVE | Kết luận về cảnh báo độ ẩm phụ thuộc vào việc bão hòa có được mô hình hóa hay không; bài báo báo cả hai và hướng dẫn xử lý riêng số đọc 100 dựa trên Q12a′. |

**Q12b (độ phủ).** Bài báo được viết "nền 7 ngày phủ kém các trạng thái nguy hiểm kéo dài" chỉ khi cả hai điều kiện sau đúng ở cả hai nhóm TEST, dưới S0:
- độ phủ trung vị của W1 trên mọi sự kiện < 0,5;
- độ phủ trung vị nhóm > 72 h thấp hơn nhóm < 24 h.

Nếu không, bài báo bỏ giả thuyết này. W1L chỉ được mô tả là hướng sửa cần kiểm trên nút mới, không gọi là đã sửa được.

**Q12c (đối chứng, dưới S0).** Q2′ cho các phép so W2s − W1, R1 − W1, W2[G, HGB] − W2s, W2[G, HGB] − R1.

| Kết quả | Diễn giải |
|---|---|
| W2s và R1 đều NOT_EARLIER so với W1 | Không bộ ngoại suy hay luật mưa đơn giản nào, cũng như bộ dự báo học máy, báo sớm hơn độ ẩm đo theo quy tắc. Kết luận "dự báo không giúp" đứng vững với các đối chứng này. |
| W2s hoặc R1 EARLIER so với W1, W2[G, HGB] thì không | Một luật đơn giản làm được điều bộ dự báo học máy không làm được. Bài báo phải nói rõ và đưa luật đó vào hướng dẫn. |
| NOT_EVALUABLE | Báo số cặp; không kết luận. |

**Q12d** chỉ mô tả.
- A2(0) là mức trần khi biết θ_crit và offset chính xác. Bài báo không được dùng A2 như một thiết kế khả thi khi chưa hiệu chỉnh tại hiện trường.
- Kết quả bù nhầm được viết vào Giới hạn hoặc Thảo luận.

Bootstrap theo nút (2000 lần, `rng(17)`, như m12_10 D13) chỉ để mô tả. Không chỉnh ε, tham số đất, biến dạng, θ_crit, cách tách mưa, siêu tham số H, cửa sổ của W2s, R1, W1L hay ngưỡng HS sau khi xem kết quả.

## 6. Giới hạn (chốt trước)

- Mọi thiết kế ở đây đưa ra sau khi xem m12_7–m12_11. Nút mới làm giảm nhưng không loại bỏ ảnh hưởng đó. Năm mưa TEST 2010–2016 đã được nhìn ở m12_11.
- Quy luật bão hòa (ngưỡng θ_s − ε, U(0, 5)) là giả định, không hiệu chỉnh được từ nửa TRAIN thật. Nó không mô tả cơ chế vật lý của cảm biến điện dung, mà chỉ đặt số đọc 100 vào đúng lúc đất ướt.
- H và các nút vẫn dùng chung một bộ sinh thủy văn. m12_12 không kiểm chuyển giao giữa các mô hình thấm.
- A2 dùng thông tin mà hiện trường không có (θ_crit, offset). Nó chỉ là mức trần.
- Mẫu nhỏ; verdict chỉ có nghĩa theo quy tắc chốt trước.

## 7. Gate

- **G1:** SHA256 LF của 6 tệp GPM khớp m12_11 D2. Pukrongta TRAIN và khoảng nhiễu khớp m12_7.
- **G2:**
  - TRAIN-M cho đúng 40 294 cặp và TRAIN-G 33 937 cặp.
  - S0 trên các nút TEST m12_11 (seed 8000/8100/8200), với ngưỡng trong `m12_11_thresholds.json`, tái tạo đúng `m12_11_warning_events.csv` cho W1, W2[G, HGB], W2b, W3. So từng dòng, NaN-aware.
  - S1 chỉ đổi X ở 40/60 cm tại các ô ghi trong bảng bão hòa. Mọi trường khác của nút giống S0. W3 giống hệt giữa các biến thể.
  - Sinh hai lần, kết quả bằng nhau.
- **G3:** `pytest tests/` và `scratch/test_src_imports.py` pass.
- **G4:**
  - H chỉ fit trên TRAIN-M/TRAIN-G.
  - Ngưỡng chỉ chọn trên VAL, và được ghi trước TEST (theo thứ tự log).
  - Seed m12_12 không trùng seed đã dùng.
  - Không đọc TEST Pukrongta.
- **G5:**
  - `src/iot/quality/thresholds.py` không đổi.
  - Mọi file mới chứa `m12_12`.
  - File m12_7–m12_11 không đổi.
- **G6:** mọi bảng có các cột `provenance`, `rain_source`, `train_source` (`M` | `G` | `-`), `sensor_variant` (`S0` | `S1` | `S1w`), `handling` (`HA` | `HM` | `HS` | `-`).

## 8. Đầu ra

- **Code:** `experiments/iot/m12/run_m12_12_saturation_coverage.py`, import m12_7, m12_8, m12_10, m12_11 (không chép, không sửa). Stage `dev` dùng seed `9100 + i` và chỉ năm 2017–2018.
- **`results/m12_12/`** (prefix `m12_12_`):
  - `saturation.csv` (ε và tỷ lệ ô bằng 100 theo nút và độ sâu);
  - `thresholds.json`, `threshold_sweep_val.csv`;
  - `events.csv`, `warning_events.csv`, `warning_summary.csv` (mọi verdict Q12a–c);
  - `coverage.csv`, `failure_descriptive.csv`, `jump_compensation.csv`, `abs_oracle.csv`;
  - `sim_params.csv`, `gate_result.json`, `environment.json`, `experiment_config.json`, `run_log.txt`;
  - `report.md` (tối đa 2 trang).
- **Hình:**
  - một nút ví dụ S0 so với S1: θ₆₀ thật, X₆₀, nền b, cảnh báo W1 theo HA/HM/HS;
  - độ phủ của W1, W2[G, HGB], R1, W1L theo nhóm độ dài sự kiện.
- **Bản sao:** `artifacts/gates/`, `artifacts/results/m12_12/`, `reports/m12_12_report.md`.

## 9. Lịch và dùng trong bài

- 21/10: commit plan.
- 22/10: Quynh viết code và chạy ở máy local.
- Hạn nộp bài là 25/10. Bài đang ở giới hạn 8 trang, nên kết quả m12_12 thay chữ chứ không thêm trang:
  - Q12a vào đoạn "Giá trị của bộ mô phỏng" và hướng dẫn 5;
  - Q12b thay câu giả thuyết trong "Vì sao ngưỡng độ ẩm nhạy với năm mưa";
  - Q12c thêm một dòng vào bảng của phép thử thứ hai, hoặc một câu;
  - Q12d vào Giới hạn.
- Nếu báo cáo m12_12 chưa xong trước 23/10 12:00, bài giữ bản `review-fixes` và ghi m12_12 là hướng tiếp theo.
