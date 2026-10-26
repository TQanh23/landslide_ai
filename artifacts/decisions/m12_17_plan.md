# m12_17 plan: thí nghiệm 1 (m12_10) khi bỏ mưa nhẹ dưới 1 mm/ngày

Ngày: 2026-10-26. Base: `main` tại `8ff3e6a`. Plan này được commit trước khi viết code m12_17 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_17_deviations.md`, commit trước khi chạy tiếp. Phép kiểm tra này **đặt ra sau khi xem kết quả** m12_10–m12_16, theo một bản phản biện ngoài của bài AI4CONS (26/10, ý 4). Nó chỉ kiểm tra độ nhạy của một kết luận đã có, không thay verdict của m12_10. Prototype thử nghiệm; không tuyên bố vận hành (invariant 5). Không sửa `src/iot/quality/thresholds.py`, M11, m12_1–m12_16 (kể cả `run_m12_10_vn_rain.py`) và kết quả của chúng. Không có nội dung LSA.

Provenance: mưa đầu vào là `HISTORICAL_REMOTE_SENSING` (GPM IMERG ngày, đã lọc như mục 1); nút ảo, sự kiện và lần báo là `SIMULATED_SENSOR`; nhiễu cảm biến ước lượng từ nửa TRAIN Pukrongta (`THIRD_PARTY_SENSOR`) như m12_7. Không đọc nửa TEST Pukrongta.

## 0. Vì sao có m12_17

Bài giải thích rằng W2 không đạt quy tắc dưới mưa GPM chủ yếu vì cảnh báo giả tăng: mưa GPM có mặt ở 17% số ô (Markov TRAIN: 4%), và 84–95% số ngày mùa mưa có R ≥ 0,1 mm nhưng chỉ 65–76% có R ≥ 1 mm. Phần mưa rất nhẹ này có thể là sai số của IMERG hoặc do lấy trung bình 15 km. Nếu chính nó sinh ra các đợt báo giả của W2, kết luận "lợi thế 1,5 h không chuyển giao được" có thể phản ánh sai số vệ tinh nhiều hơn là chế độ mưa.

**Q17:** khi mọi ngày có R < 1 mm được coi là không mưa, còn mọi thứ khác giữ nguyên như m12_10, quy tắc Q2′ có cho W2 `EARLIER` so với W1 ở QV1 (ngưỡng m12_8 giữ nguyên) hoặc QV2 (ngưỡng chọn lại trên VAL với mưa đã lọc) không?

## 1. Thay đổi duy nhất so với m12_10

- Ngưỡng ngày khô `R_MIN` đổi từ 0,1 lên **1,0 mm/ngày**. Ngày có R < 1,0 mm cho lượng mưa bằng 0 ở mọi ô. Ngày có R ≥ 1,0 mm được tách đúng như m12_10 mục 2: trận tam giác là cách chính, chia đều 24 h và một khối là hai cách mô tả.
- Giữ nguyên: tệp GPM 2017–2023 (cùng SHA256), cửa sổ 60 ngày (`default_rng(10000 + seed)`), giờ bắt đầu trận (`default_rng(20000 + seed)`), seed và nhóm nút (VAL 16, TEST-in 24, TEST-out 24, như m12_10), mô hình H nguồn S1 học trên 24 nút TRAIN mưa Markov, bộ cảnh báo, sự kiện, chỉ số, luật chọn ngưỡng và quy tắc Q2′.
- Chỉ có một mức lọc (1,0 mm). Không thử thêm mức nào khác và không chọn mức theo kết quả.

Giờ bắt đầu trận được rút cho mọi ngày như m12_10, kể cả ngày bị lọc, nên giờ bắt đầu của các ngày còn lại không đổi.

## 2. Ngưỡng và quy tắc

- **QV1:** ngưỡng m12_8 (W1 ρ = 11, W2 ρ = 14, W2b ρ = 40, W3 τ = 0,4°).
- **QV2:** chọn lại trên 16 nút VAL-VN chạy với mưa đã lọc, đúng luật m12_8 mục 5. Ghi `m12_17_thresholds_vn.json` và dòng log trước khi chấm TEST.
- Quy tắc Q2′ của m12_8 mục 6, không đổi: ba điều kiện ở cả TEST-in và TEST-out; dưới 5 cặp thì `NOT_EVALUABLE`. Phép so sánh chính là W2 với W1; W2 với W2b chỉ mô tả.

## 3. Diễn giải (chốt trước)

| QV1 (W2 so với W1) | QV2 (W2 so với W1) | Bài báo ghi |
|---|---|---|
| không `EARLIER` | không `EARLIER` | Kết luận của thí nghiệm 1 không đổi khi bỏ mưa dưới 1 mm/ngày. Thêm một câu vào mục 3.2 và Hạn chế. |
| `EARLIER` ở ít nhất một phương án | | Thất bại của W2 dưới mưa GPM có thể do mưa rất nhẹ (sai số IMERG hoặc lấy trung bình). Tóm tắt, Kết quả và Kết luận phải nói vậy; không được trình bày thất bại như một tính chất của mưa vùng núi phía Bắc. |

`NOT_EVALUABLE` được tính là không `EARLIER`, và báo cáo ghi rõ lý do.

**Mô tả (không vào verdict):** số đợt báo giả/30 ngày của W1 và W2 và tỷ số W2/W1 ở TEST-in và TEST-out, đặt cạnh m12_10. Giả thuyết là mưa nhẹ sinh báo giả cho W2, nên kỳ vọng tỷ số giảm. Thêm số sự kiện nguy hiểm, số phá hủy, tỷ lệ ô có mưa, số ngày bị lọc và lượng mưa bị bỏ theo điểm và nhóm. Bootstrap theo nút (2000 lần, `rng(17)`) chỉ để mô tả.

## 4. Gate

- **G1:** như m12_10 G1 (SHA256 ba tệp GPM, SHA256 Pukrongta TRAIN, khoảng nhiễu bằng `m12_7_sim_check.json`).
- **G2 (tái lập):** (a) chạy chính code m12_17 với `R_MIN = 0,1` cho ra `warning_summary.csv` và `warning_events.csv` bằng `artifacts/results/m12_10/` (so NaN-aware, sai số số thực ≤ 1e−9); (b) với `R_MIN = 1,0`, không ô nào có mưa thuộc một ngày có 0 < R < 1 mm, và tổng mỗi trận còn lại bằng R của ngày đó (sai số < 1e−9 mm); (c) sinh hai lần, bằng nhau; (d) H(S1) có 40 294 cặp.
- **G3:** `pytest tests/` và `scratch/test_src_imports.py` pass.
- **G4 (không rò rỉ):** ngưỡng QV2 chọn trên VAL-VN (năm 2017–2018) và ghi trước khi chấm TEST (theo thứ tự log); không đọc nửa TEST Pukrongta.
- **G5:** mọi file mới chứa `m12_17`; `src/iot/quality/thresholds.py` và mọi file m12_7–m12_16 không đổi.
- **G6:** mọi bảng có cột `provenance` và `rain_source`; mưa đã lọc ghi là `HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily_Rge1mm`.

Chạy chính thức một lần. Gate nào FAIL thì ghi deviation, commit, sửa rồi chạy lại; báo cáo ghi số lần chạy.

## 5. Đầu ra

- Code: `experiments/iot/m12/run_m12_17_light_rain.py`. Ưu tiên import `run_m12_10_vn_rain` và đổi hằng số (`R_MIN`, `OUT`, `P`, `PLAN`, `DEV`, nhãn `rain_source`) thay vì chép 900 dòng; nếu phải chép thì chép nguyên văn rồi chỉ sửa các chỗ trên, và ghi deviation.
- `results/m12_17/` (prefix `m12_17_`): `rain_stats.csv` (cả trước và sau lọc), `events.csv`, `thresholds_vn.json`, `warning_summary.csv`, `warning_events.csv`, `vs_m12_10.csv` (cùng nút, cùng phương án ngưỡng), `gate_result.json`, `environment.json`, `experiment_config.json`, `run_log.txt`, `report.md` (tối đa 1 trang; câu đầu trả lời Q17 theo bảng mục 3).
- Bản sao: `artifacts/gates/`, `artifacts/results/m12_17/`, `reports/m12_17_report.md`.

## 6. Giới hạn (chốt trước)

- Mức 1 mm/ngày là một lựa chọn. Nó không sửa thiên lệch cường độ của IMERG, và không phân biệt mưa nhẹ thật với mưa giả.
- Cách tách mưa ngày thành 10 phút vẫn là giả định (m12_10 mục 2); chuỗi nửa giờ gốc vẫn chưa được dùng.
- Kết quả dùng lại các tập nút và năm của thí nghiệm 1 (TEST 2019–2023), không kiểm tra lại thí nghiệm 2–6.

## 7. Lịch

26/10 commit plan; Quynh chạy ở máy local (prompt `/mnt/project-files/prompts/m12_17_light_rain_code_prompt.md`). m12_10 chạy hết vài phút, nên kết quả phải có trước 27/10 để kịp đưa vào bài nộp ngày 28/10. Nếu không kịp, bài ghi phép kiểm tra này là việc chưa làm.
