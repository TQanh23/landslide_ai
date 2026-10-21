# m12_12 deviations

Plan: `artifacts/decisions/m12_12_plan.md` (`e495d4e`). File này được ghi ngày 2026-10-21, sau khi viết code nhưng trước lần chạy chính thức đầu tiên (`--stage full`).

Code: `experiments/iot/m12/run_m12_12_saturation_coverage.py`. Script import m12_11 (và qua đó m12_7, m12_8, m12_9, m12_10) mà không chép, không sửa.

Code đã được chạy thử bằng `--stage dev` và `--stage devfull`. Hai lần chạy này dùng seed dev `9100 + i` (i = 24–47) và chỉ mưa năm 2017–2018 cho các nút m12_12 (D17). Sau các lần chạy thử, chỉ sửa:
- cách đọc CSV tham chiếu của m12_11 trong G2 (D3);
- dung sai cho các dòng RF trong phép so MAE (D3);
- hình (bỏ trống ô R0 ở panel X60, rút ngắn tiêu đề);
- thêm cột `key` vào `abs_oracle.csv`.

Không tham số, ngưỡng hay quy tắc nào được chọn hoặc đổi sau khi xem kết quả dev.

## Nút, bộ dự báo, kiểm tra tái lập

- **D1. Nút.**
  - Mọi nút được sinh bằng `m11.make_node_11` (gọi `m10.window_rain` và `m10.make_node_vn`, cách tách tam giác), rồi đổi tên thành `V12_{seed}`.
  - Cửa sổ mưa lấy từ `m11.rain_windows` với prefix `V12_`. k chỉ phụ thuộc thứ tự tên trong từng tập, nên đổi prefix không đổi cửa sổ.
  - TRAIN-G là 24 seed `3000 + i` với mưa 2017–2018, đúng như m12_11 (tên `V12_3000`…`V12_3023`). G2 kiểm số cặp 33 937.
  - TRAIN-M là `m8.make_node(i, 3000, nr)`, i = 0–23, như m12_11.
- **D2. H.**
  - Bộ dự báo được fit bằng `m11.fit_all` (không sửa). Hàm này fit cả 6 mô hình của m12_11. m12_12 chỉ dùng H = (G, HGB) cho W2, và (M, HGB) cho W2[M, HGB] (mô tả).
  - RF và Ridge chỉ dùng trong phép so MAE của G2 (D3).
- **D3. G2: tái tạo m12_11 và kiểm Δ̂.**
  - m12_11 không ghi chuỗi Δ̂, nên không so Δ̂ từng giá trị trên một nút m12_11 được. G2 thay bằng ba phép so:
    1. **VN5032.** Δ̂ của H(M, HGB) trên nút m12_10 VN5032 khớp từng giá trị với `results/m12_10/m12_10_sim_nodes.parquet`, qua `m11.reproduce_vn5032`. Hàm này cũng so bảng tham số và chuỗi đo của nút.
    2. **Cảnh báo m12_11.** Trên 48 nút TEST của m12_11 (`V11_`, seed 8000/8100/8200, sinh lại), với ngưỡng trong `m12_11_thresholds.json`, đường tính của m12_12 (`node_aux`, `run`) tái tạo đúng:
       - các dòng W1, W2_G_HGB, W2b của `m12_11_warning_events.csv`;
       - các dòng W3 của `m12_11_warning_nodes.csv` (`warning_events.csv` không có dòng W3, vì W3 chấm trên đích phá hủy).
    3. **MAE m12_11.** `m11.forecast_mae` trên chính các nút đó cho đúng `m12_11_forecast_mae.csv`.
  - CSV tham chiếu được đọc với `float_precision="round_trip"`. Bộ đọc float mặc định của pandas lệch 1 ulp, và đó là nguyên nhân phép so báo sai ở lần chạy devfull đầu.
  - **Dung sai cho RF.** Các dòng RF được so với dung sai 1e-12. Lý do: `RandomForestRegressor(n_jobs=-1)` cộng dự báo của các cây theo thứ tự luồng, nên bit cuối có thể đổi giữa hai lần chạy (lệch quan sát được: 2,2e-16). Mọi dòng khác (P0, P1, HGB, Ridge) và mọi cột khác của RF phải bằng đúng.
- **D4. Các kiểm tra G2 khác.**
  - S1 và S1w chỉ đổi X ở 40/60 cm tại các ô của mặt nạ bão hòa. Các ô đó đọc 100 và có nhãn `AMBIGUOUS_100`.
  - Các trường sau giống S0: cột 20 cm, tilt, θ, D, mưa, raindrop, nhiệt độ, độ ẩm không khí, `rbin`, `since`, params, t_f.
  - Mặt nạ của S1 nằm trong mặt nạ của S1w (D6).
  - W3 giống hệt giữa S0, S1, S1w và giữa HA, HM.
  - Sinh nút và lớp bão hòa hai lần cho kết quả bằng nhau.
  - `m11.compare` cho đúng `m8.q2p_verdict` trên (W1, W2[M, HGB], W2b) của S0.
  - Phép tái tạo m12_11 chạy sau khi fit H, trước khi chọn ngưỡng VAL. Nó chỉ dùng nút và ngưỡng của m12_11.

## Lớp bão hòa và cách xử lý số đọc 100

- **D5. S1.**
  - ε = `np.random.default_rng(30000 + seed).uniform(0, 5, 2)`; phần tử đầu là ε₄₀, phần tử sau là ε₆₀.
  - Ô được đặt 100 khi θ_d thật ≥ θ_s,d − ε_d, X không phải NaN và X ≠ 0. Ô đã bằng 100 từ trước vẫn nằm trong mặt nạ.
  - Nút được dựng lại bằng `m7.build_node`; mọi trường khác được giữ nguyên.
- **D6. S1w.** ε lấy từ cùng `rng(30000 + seed)` với `uniform(0, 10, 2)`, nên ε(S1w) = 2·ε(S1) đúng từng nút. Vì vậy ô bão hòa của S1 là tập con của S1w, và hai biến thể chỉ khác nhau ở biên độ của cùng một lần rút.
- **D7. HM.**
  - Ô X = 100 ở 40 và 60 cm được đặt NaN trước `m8.rel_scores`. Hàm này gồm `compensate`, `baseline` và Δ̂ (đặc trưng của H qua R0).
  - Ô NaN làm điểm số NaN, nên `m7.alarm` giữ quyết định gần nhất (m12_7 D9).
  - Ở 20 cm, 100 vẫn là số đọc hợp lệ.
- **D8. HS.**
  - Cờ bão hòa bật tại một ô hợp lệ khi X₆₀ = 100 ở ô đó và ở hai ô hợp lệ liền trước. Ô hợp lệ là ô không bị R0 gắn cờ; ô mất gói hoặc bằng 0 bị bỏ qua, không làm đứt chuỗi.
  - Ở ô không hợp lệ, cờ giữ trạng thái gần nhất.
  - Cảnh báo HS = cảnh báo HA (cùng ρ) OR cờ. ρ của HS được chọn riêng trên VAL với cảnh báo đã OR.
- **D9. Biến thể × cách xử lý.**
  - W1 và W2[G, HGB] chạy với HA, HM, HS. Các bộ còn lại (W2[M, HGB], W2b, W2s, R1, W1L, A2) chỉ chạy với HA.
  - Mọi bộ chạy trên cả S0, S1, S1w.
  - Ở S0, HM và HS khác HA chỉ tại các ô 100 tự nhiên (offset, lắp lại cảm biến, nhiễu bị cắt ở 100).

## Bộ cảnh báo mới

- **D10. W2s.**
  - Cửa sổ (t − 18, t] gồm 18 ô t − 17 … t, sát đầu chuỗi thì ngắn hơn. Hồi quy OLS trên các ô x̃ không NaN, cần ít nhất 12 ô; độ dốc tính theo ô.
  - Δ̂s = 36 × độ dốc. Logic check so với `np.polyfit` trên chuỗi tổng hợp.
- **D11. R1.**
  - Điều kiện mưa: ít nhất một ô trong (t − 36, t] có `raindrop` > 0. Ô mất gói có `raindrop` = NaN và không được tính là mưa.
  - Khi x̃ − b hợp lệ mà không có mưa, quyết định là "tắt" (điểm −∞), không phải giữ trạng thái.
  - Khi x̃ − b là NaN, bộ báo giữ trạng thái gần nhất như W1.
- **D12. W1L.**
  - Khi tắt: bật nếu x̃ − b ≥ ρ, với cả hai đều hợp lệ; lúc đó b_giữ = b(t).
  - Khi bật: tắt nếu x̃ hợp lệ và x̃ − b_giữ < ρ/2. Ở ô vừa tắt không xét bật lại; việc đó chờ ô hợp lệ kế tiếp.
  - Ô không hợp lệ giữ trạng thái. Trước ô hợp lệ đầu tiên thì không báo.
- **D13. A2(e).**
  - So trên x̃ HA: bật khi x̃ ≥ θ_crit + offset0_60 + u.
  - u = `default_rng(31000 + seed).uniform(−e, e)`, mỗi e một rng mới, nên u_e = e·z với cùng z cho mọi e.
  - Ngưỡng cố định, không chọn trên VAL. A2 cũng chạy trên S1 và S1w (mô tả).

## Chỉ số và quy tắc

- **D14. Độ phủ.**
  - Độ phủ = trung bình cảnh báo trên [t_c, t_e), chỉ với sự kiện đánh giá được.
  - Nhóm độ dài: < 24 h; 24–72 h (gồm cả hai đầu); > 72 h.
  - Độ tăng nền là b(t_e − 1) − b(t_c) của chính nền mà bộ báo dùng: nền HM cho HM, nền HA cho các bộ còn lại, kể cả W1L (nền sống). Nếu một đầu là NaN thì độ tăng là NaN, và trung vị bỏ qua NaN.
  - Q12b: trung vị NaN (nhóm độ dài rỗng) làm điều kiện tương ứng không đạt.
- **D15. Quy tắc Q12a–c.**
  - **Q12a.** Ngưỡng 0,10 được so với dung sai làm tròn 1e-9. Vế "verdict Q2′ của W2[G, HGB] so với W1 khác giữa S0 và S1" dùng chung cho Q12a(W1) và Q12a(W2[G, HGB]). Q12a được báo riêng cho từng bộ; bảng diễn giải của bài báo dùng Q12a(W1).
  - **Q12a′.** Ngưỡng 0,05 cũng dùng dung sai 1e-9; các ngưỡng báo giả dùng phép so của m8 (không dung sai). Q12a′ được tính cho cả S1w nhưng chỉ là mô tả.
  - **Q12c.** Nhãn:
    - `BASELINES_NOT_EARLIER`: W2s và R1 đều không `EARLIER` so với W1 (dòng 1 của bảng plan);
    - `SIMPLE_RULE_EARLIER_ML_NOT`: dòng 2 của bảng plan;
    - `NOT_EVALUABLE`: W2s − W1 hoặc R1 − W1 là `NOT_EVALUABLE`;
    - `SIMPLE_RULE_AND_ML_EARLIER`: trường hợp không có trong bảng plan; nếu xảy ra thì báo nguyên trạng.
  - **Các phép so Q2′ mô tả thêm** (không verdict):
    - W2[G, HGB] − W1 dưới HM, HS và dưới S1w;
    - W2b − W1, W1L − W1, W2[M, HGB] − W1, W2[G, HGB] − W2b (S0);
    - W2s − W1, R1 − W1 dưới S1 và S1w.
- **D16. Bù bước nhảy nhầm.**
  - Một bước của `compensate` nằm giữa ô hợp lệ trước q và ô hợp lệ sau p. Bước được coi là trùng một lần lắp lại 60 cm ở t0 khi q ≤ t0 ≤ p + 1; khi không có khoảng mất gói, điều này đúng là ±1 ô.
  - Lần lắp lại 60 cm là các mục của `params["reinstalls"]` có thành phần 60 cm khác `0` và t0 < số ô của chuỗi.
  - "Trong sự kiện" dùng mọi đợt nguy hiểm, kể cả đợt bị loại.
  - Báo theo nút và tổng theo nhóm, cho S0, S1, S1w × HA, HM. Báo thêm số bước nhầm có một đầu bằng 100, số lần lắp lại có |bước| ≥ J, và số lần lắp lại được bù.

## Khác

- **D17. Stage dev và devfull.**
  - Seed dev `9100 + i`. Nút m12_12 chỉ dùng mưa 2017–2018. Stage dev chỉ in bảng nút và tỷ lệ ô bằng 100, không chấm cảnh báo.
  - Stage devfull có đọc tệp GPM 2010–2016, vì G2 cần sinh lại nút TEST của m12_11 (D3). Phép so đó chỉ báo đúng/sai so với kết quả m12_11 đã công bố.
- **D18. G5.**
  - Base là `534f05f`.
  - Hai tệp chưa track có từ trước (`scratch/export_*.py`) được bỏ qua như m12_9–m12_11.
  - File chứa `m12_7` … `m12_11` trong tên không được đổi.
- **D19. G6.**
  - `sensor_variant` và `handling` ghi `-` cho các bảng không phụ thuộc biến thể: sự kiện, tham số nút, ngưỡng và dòng W3.
  - `handling` cũng ghi `-` cho `saturation.csv`.
  - `train_source` là `G` cho W2[G, HGB], `M` cho W2[M, HGB], `-` cho các bộ khác.
- **D20. Đầu ra thêm.**
  - `warning_events.csv` có thêm độ phủ, độ dài, nhóm độ dài và độ tăng nền của từng sự kiện.
  - `failure_descriptive.csv` báo W1 cùng một bộ thứ hai (cột `w2_variant`) cho mọi biến thể và cách xử lý: W2[G, HGB] với HA/HM/HS, và W2[M, HGB], W2b, W2s, R1, W1L với HA.
  - **Hình ví dụ** chọn theo quy tắc: nút TEST-in có tên nhỏ nhất mà sự kiện đánh giá được đầu tiên có ô bão hòa S1 ở 60 cm. Hình có 4 panel: θ₆₀; X₆₀ S0/S1; x̃ và nền (S0 HA, S1 HA, S1 HM); dải cảnh báo W1 (S0 HA, S1 HA/HM/HS).
  - **Hình độ phủ** báo trung vị trên mọi sự kiện, dưới S0, HA.
