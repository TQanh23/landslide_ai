# m12_10 plan: chạy bộ mô phỏng với mưa vệ tinh GPM IMERG của vùng núi Tây Bắc Việt Nam

Ngày: 2026-10-21. Plan này được commit và mở PR trước khi viết code m12_10 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_10_deviations.md`, commit trước khi chạy tiếp. Base: `main` tại `4730cf7`. Prototype thử nghiệm; không tuyên bố vận hành (invariant 5). Không sửa `src/iot/quality/thresholds.py`, M11, m12_1–m12_9 (kể cả `run_m12_7_forecast_warning.py`, `run_m12_8_relative_warning.py`) và kết quả của chúng. Không có nội dung LSA.

Provenance: chuỗi mưa đầu vào là `HISTORICAL_REMOTE_SENSING` (GPM IMERG ngày); nút ảo, sự kiện và lần báo là `SIMULATED_SENSOR`; nhiễu cảm biến vẫn ước lượng từ nửa TRAIN Pukrongta (`THIRD_PARTY_SENSOR`) như m12_7. m12_10 không đọc nửa TEST Pukrongta.

## 0. Vì sao có m12_10

Ở m12_7 và m12_8, lớp mưa là chuỗi Markov hai trạng thái với khoảng tham số chỉnh theo Pukrongta TRAIN (Thái Lan, tháng 3–4/2025). Bài AI4CONS hướng tới công trình mái dốc ở Việt Nam, nên câu hỏi tự nhiên là kết quả m12_8 có còn đúng khi mưa là mưa mùa mưa thật của vùng núi phía Bắc hay không. m12_10 chỉ thay **lớp mưa**; mọi lớp khác giữ nguyên.

Câu hỏi:
- **QV1 (chuyển ngưỡng):** với ngưỡng m12_8 giữ nguyên (W1 ρ = 11, W2 ρ = 14, W2b ρ = 40, W3 τ = 0,4°), quy tắc Q2′ của m12_8 có còn cho W2 `EARLIER` so với W1 dưới mưa GPM không?
- **QV2 (chuyển phương pháp):** nếu chọn lại ngưỡng trên nút VAL chạy mưa GPM (đúng luật m12_8 mục 5), quy tắc Q2′ có cho W2 `EARLIER` không?
- **QV3 (mô tả):** mưa GPM đổi số sự kiện nguy hiểm, số lần phá hủy, báo giả và khoảng cách độ ẩm–góc nghiêng (Q3 của m12_8) ra sao so với cùng nút ở m12_8?

## 1. Dữ liệu mưa

Tệp (đã có trong repo, không tải lại):
`satelite_data/data/gpm_imerg_csv/{YenBai,LaiChau,SonLa}_001_gpm_imerg_data_crawl_2017-01-01_2023-12-31.csv`, cột `date, lat, lon, rainfall_mm, max_rainfall_intensity_mm_hr`, 2556 ngày mỗi điểm, không thiếu. SHA256 ghi trong G1:

| Điểm | SHA256 | lat, lon |
|---|---|---|
| YenBai_001 (tỉnh Yên Bái cũ) | `5d57ca9e…ab136` | 21,81; 104,08 |
| LaiChau_001 | `f17bbccc…585f6` | 22,25; 103,25 |
| SonLa_001 | `53ea47ee…631a6` | 21,50; 103,50 |

Mô tả đã xem trước khi viết plan (tháng 5–9, 2017–2023): mưa trung bình 8,0–10,1 mm/ngày; 65–76% số ngày ≥ 1 mm; p99 ngày 55–67 mm; cường độ lớn nhất trong ngày trung vị 3–4 mm/h, p99 18–22 mm/h. Trung bình theo nút của lớp mưa Markov m12_7 cũng khoảng 10 mm/ngày, nên khác biệt chính là **cấu trúc** mưa (đợt nhiều ngày, mưa lớn tập trung), không phải tổng lượng.

**Cửa sổ.** Mỗi nút nhận một cửa sổ 60 ngày nằm trọn trong 1/5–30/9 của một năm ở một điểm. Ngày bắt đầu rút đều trong 0–93 ngày sau 1/5 bằng `default_rng(10000 + seed)`. Chia năm để chọn ngưỡng và chấm không dùng chung mưa:
- VAL: năm 2017–2018 (6 điểm-năm).
- TEST-in, TEST-out: năm 2019–2023 (15 điểm-năm).

Nút thứ k (theo thứ tự tên) trong một tập nhận điểm-năm thứ (k mod số điểm-năm) của tập đó. Nhiều nút dùng chung một điểm-năm với ngày bắt đầu khác nhau, nên mưa giữa các nút không độc lập; báo số điểm-năm khác nhau và ghi là giới hạn.

## 2. Tách mưa ngày thành 10 phút (giả định, chốt trước)

Với mỗi ngày có R ≥ 0,1 mm (dưới mức đó coi là 0): một trận dạng tam giác, đỉnh bằng cường độ lớn nhất trong ngày I (mm/h), tổng bằng R, nên thời lượng T = 2R/I giờ, kẹp trong [10 phút, 24 h]. Giờ bắt đầu rút đều trong ngày bằng `default_rng(20000 + seed)`; phần vượt nửa đêm chảy sang ngày sau. Sau khi rời rạc hóa thành ô 10 phút, chia lại để tổng của mỗi trận đúng bằng R của ngày đó (kiểm, sai số < 1e−9 mm). Phần của trận ngày cuối vượt quá 60 ngày bị bỏ và ghi lượng mưa bị bỏ. Trên dữ liệu đã xem, T trung vị 4,2–4,7 h, p90 7,8–8,5 h, không ngày nào cần kẹp ở 24 h.

Đây là giả định, không phải số đo: IMERG ngày không cho biết trận mưa xếp thế nào trong ngày, và độ phân giải không gian của điểm lưới (khoảng 0,1–0,25°) lớn hơn một mái dốc rất nhiều. Hai cách tách khác chỉ để mô tả (ngưỡng như QV1): (a) chia đều R trên 24 h; (b) dồn R vào một khối liên tục ở cường độ I (thời lượng R/I).

## 3. Nút ảo

Chép hàm `simulate_node` của m12_7 vào script m12_10 thành `simulate_node_vn(i, seed_base, nr, rain_mm)` (m12_7 không sửa). Chỉ khối mưa đổi: các lần rút ngẫu nhiên của chuỗi Markov (`u`, trạng thái đầu, `depth`) **vẫn được rút rồi bỏ**, để mọi lần rút sau đó (offset, lắp lại, nhiễu, kẹt 100, mất gói, góc nghiêng) giống hệt nút m12_8 cùng seed. `rain_mm` được thay bằng mưa GPM của mục 2 và đi vào `hydrology`, kênh mưa `raindrop_val` và độ ẩm không khí như m12_7.

- Cùng seed và nhóm như m12_8: VAL i = 24–31 × {5000, 6000}; TEST-in i = 32–39 × {5000, 6000, 7000}; TEST-out i = 40–47 × {5000, 6000, 7000}. Đất, θ_crit, biến dạng và lớp cảm biến giống hệt m12_8, nên mọi khác biệt so với m12_8 là do mưa. Tên nút: `VN{seed_base + i}`.
- Hệ số mưa ×1,5 của TEST-out (m12_7 D3) chỉ tác động lên mưa Markov nên mất hiệu lực; TEST-out chỉ còn khác TEST-in ở thoát nước. Báo cáo ghi rõ.
- 24 nút TRAIN và bộ dự báo H nguồn S1 **giữ nguyên mưa Markov**, fit lại y hệt m12_8 (kiểm số cặp = 40 294 như m12_9). Như vậy W2 được thử ở điều kiện mưa nó chưa thấy khi huấn luyện; đó là một phần của câu hỏi.
- Kiểm tra vật lý của m12_7 (cân bằng nước < 1e−6, 1/v tuyến tính R² > 0,999 trên nút phá hủy) chạy lại trên mọi nút VN.

## 4. Sự kiện, bộ cảnh báo, chỉ số

Đúng m12_8 mục 2–4, gọi hàm của `run_m12_8_relative_warning.py` không sửa (`danger_events`, `compensate`, `baseline`, `rel_scores`, `episodes`, `score_events`, `paired`). Sự kiện có t_c < 48 h bị loại và đếm.

## 5. Chọn ngưỡng

- **QV1:** dùng nguyên `artifacts/results/m12_8/m12_8_warning_thresholds.json`. VAL không dùng.
- **QV2:** chọn lại ρ (W1, W2, W2b) và τ (W3) trên 16 nút VAL-VN, đúng luật m12_8 mục 5 (báo giả ≤ 0,5/30 ngày và thời gian báo giả ≤ 5%; phát hiện cao nhất, rồi lead trung vị, rồi báo giả thấp hơn, rồi ngưỡng cao hơn). Ghi `m12_10_thresholds_vn.json` và log trước khi chấm TEST.

## 6. Quy tắc diễn giải (chốt trước)

QV1 và QV2 dùng đúng quy tắc Q2′ của m12_8 mục 6 (ba điều kiện, cả TEST-in và TEST-out, mất gói 0%, < 5 cặp thì `NOT_EVALUABLE`), so W2 với W1 và W2 với W2b. Kết luận cho bài báo theo bảng:

| QV1 | QV2 | Diễn giải |
|---|---|---|
| EARLIER | EARLIER | Kết quả m12_8 giữ được dưới mưa GPM Tây Bắc, kể cả ngưỡng. |
| không | EARLIER | Phương pháp chuyển được, ngưỡng thì phải chọn lại theo mưa địa phương. |
| EARLIER | không | Ghi cả hai; không chọn cái thuận lợi. |
| không | không | Lợi thế 1,5 h của m12_8 gắn với mưa kiểu Pukrongta; bài báo phải nói vậy. |

Với QV1 còn báo cờ: W1, W2 có vượt ràng buộc báo giả (0,5/30 ngày, 5%) trên TEST-VN không. QV3 chỉ mô tả: số sự kiện, số phá hủy, báo giả, Q3 của m12_8, đặt cạnh cùng nút m12_8 (theo seed). Bootstrap theo nút (2000 lần, `rng(17)`) chỉ để mô tả. Không chỉnh khoảng tham số đất, biến dạng hay θ_crit cho tỷ lệ phá hủy dưới mưa GPM "đẹp" hơn: số nào ra thì báo số đó.

## 7. Giới hạn (chốt trước)

- Chỉ lớp mưa là của Việt Nam. Đất, biến dạng, θ_crit, lớp cảm biến vẫn là giả định hoặc chỉnh theo Pukrongta; kết quả không phải số đo ở Việt Nam và không chứng minh năng lực cảnh báo.
- Cách tách mưa ngày thành 10 phút là giả định (mục 2). IMERG là ước lượng vệ tinh, độ phân giải thô, có thiên lệch mưa phùn (tỷ lệ ngày có mưa cao).
- Mưa giữa các nút không độc lập (mục 1). Ba điểm lưới đều ở vùng núi Tây Bắc; không đại diện cho cả nước.
- Mức độ ẩm của nút ảo vẫn thấp hơn Pukrongta (m12_7, m12_9); m12_10 không sửa điều đó.

## 8. Gate

- G1: SHA256 ba tệp GPM khớp bảng mục 1; SHA256 Pukrongta TRAIN khớp m12_2; khoảng nhiễu bằng `m12_7_sim_check.json`.
- G2: (a) `simulate_node_vn` với `rain_mm` = chính mưa Markov của m12_7 cho ra đúng nút m12_8 (mọi cột số của `m12_8_sim_params.csv` và chuỗi X, NaN-aware); (b) tổng mỗi trận sau khi tách bằng R của ngày đó; chuỗi dài đúng 8640 ô; (c) sinh hai lần, bằng nhau; (d) H(S1) có 40 294 cặp.
- G3: `pytest tests/` và `scratch/test_src_imports.py` pass.
- G4: không rò rỉ: ngưỡng QV2 chọn trên VAL-VN (năm 2017–2018) và ghi trước TEST (thứ tự log); không đọc TEST Pukrongta.
- G5: `src/iot/quality/thresholds.py` không đổi; mọi file mới chứa `m12_10`; file m12_7, m12_8, m12_9 không đổi.
- G6: mọi bảng có cột `provenance` và `rain_source` (`HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily` hoặc `SIMULATED:markov_m12_7`).

## 9. Đầu ra

- Code: `experiments/iot/m12/run_m12_10_vn_rain.py`, import `run_m12_7_forecast_warning` và `run_m12_8_relative_warning`.
- `results/m12_10/` (prefix `m12_10_`): `rain_windows.csv` (nút, điểm, năm, ngày bắt đầu), `rain_stats.csv` (mm/ngày, tỷ lệ ô mưa, cường độ 1 h lớn nhất, mưa 3 ngày lớn nhất: GPM so với Markov TRAIN), `events.csv`, `thresholds_vn.json`, `warning_events.csv`, `warning_summary.csv` (QV1, QV2, cách tách (a), (b)), `vs_m12_8.csv` (cùng seed), `failure_descriptive.csv`, `gate_result.json`, `environment.json`, `experiment_config.json`, `run_log.txt`, `report.md` (tối đa 2 trang); hình: một cửa sổ mưa GPM đã tách cùng θ₆₀ thật và lúc bật W1/W2; hiệu cặp W2 − W1 dưới mưa Markov (m12_8) và mưa GPM.
- Bản sao: `artifacts/gates/`, `artifacts/results/m12_10/`, `reports/m12_10_report.md`.

## 10. Lịch

21/10 commit plan; Quynh viết code và chạy ở máy local (như m12_7, m12_8). Hạn nộp bài là 25/10, nên bài chỉ đưa m12_10 vào nếu báo cáo xong trước 23/10; nếu không, bài ghi "chạy với mưa vệ tinh Việt Nam" là hướng tiếp theo và m12_10 phục vụ đồ án tốt nghiệp.
