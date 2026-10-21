# m12_10 deviations

Plan: `artifacts/decisions/m12_10_plan.md` (`e272273`, merge PR #10). File này được ghi ngày 2026-10-21, sau khi viết code nhưng trước lần chạy chính thức đầu tiên (`--stage full`). Code: `experiments/iot/m12/run_m12_10_vn_rain.py`. Kế hoạch triển khai, gồm D1–D16, đã được Quynh duyệt ngày 2026-10-21; D7 là chỗ lệch so với chữ của plan.

Code đã được chạy thử bằng `--stage dev` và `--stage devfull`. Hai lần chạy này dùng seed dev `9000 + i` và chỉ mưa năm 2017–2018 (D9). Sau các lần chạy thử, chỉ sửa hai lỗi code:
- các dòng TRAIN trong `sim_params.csv` thiếu `rain_source` (G6);
- bố cục hình.
Không tham số hay quy tắc nào được chọn hoặc đổi sau khi xem kết quả dev.

## Phát hiện khi chuẩn bị

- **D1. Hash G1 và CRLF.** Trên Windows, `core.autocrlf=true` nên bản checkout của 3 tệp GPM là CRLF. Hash byte thô vì vậy khác bảng của plan; ví dụ YenBai_001 local là `0b19c438…eb8a4`. Hash của nội dung đã đổi CRLF→LF thì bằng blob git và bằng bảng của plan.
  - G1 băm nội dung đã chuẩn hóa LF và so với hash đầy đủ: YenBai_001 `5d57ca9e3e1695694af27f275e77a24aab4a0dbfb5b494e329482703c5fab136`, LaiChau_001 `f17bbcccf4dee4c6988108c8de43153419464300e94b488e9d3c00c083e585f6`, SonLa_001 `53ea47ee9efef3eb8fca24775d0dcfddd41db87e9ee9e461fb69bf48ab9631a6`.
  - G1 cũng ghi hash byte thô và yêu cầu `git diff --quiet` trên 3 tệp.
- **D2. NaN ngày 2023-12-31.** Ở cả 3 tệp, hai cột mưa của ngày 2023-12-31 là NaN. Ngày này nằm ngoài tháng 5–9, nên câu "không thiếu" của plan vẫn đúng cho mọi cửa sổ. G1 kiểm:
  - đủ 2556 ngày liên tục từ 2017-01-01;
  - không có NaN trong tháng 5–9 của các năm 2017–2023.

## Chi tiết plan chưa nói rõ, chốt trước lần chạy

- **D3. Cửa sổ.**
  - Độ lệch ngày bắt đầu là `default_rng(10000 + seed).integers(0, 94)`, tức 0–93 ngày sau 1/5, với seed = seed_base + i. Cửa sổ có 60 ngày; độ lệch 93 cho ngày cuối là 30/9.
  - Ngày thứ d của cửa sổ là ngày mô phỏng thứ d tính từ `SIM_START` (UTC). Trục thời gian của nút giữ như m12_7, nên đặc trưng giờ của H không đổi.
  - Ngày GPM thật được ghi ở `rain_windows.csv` và dùng làm trục ngày của hình ví dụ.
- **D4. Thứ tự điểm-năm.** Năm tăng dần; trong mỗi năm, điểm theo thứ tự bảng của plan (YenBai_001, LaiChau_001, SonLa_001).
  - Chỉ số k đếm riêng trong từng tập VAL, TEST-in, TEST-out, theo tên nút.
  - VAL nhận điểm-năm thứ k mod 6. TEST-in và TEST-out nhận điểm-năm thứ k mod 15.
- **D5. Cách tách mưa.**
  - Rút trước 60 giờ bắt đầu s_d ~ U[0, 24) h bằng `default_rng(20000 + seed)`, mỗi ngày một giá trị. Chỉ ngày có R ≥ 0,1 mm dùng giá trị này.
  - Trận tam giác bắt đầu lúc 24·d + s_d (giờ), dài T = clip(2R/I, 1/6, 24) h. Lượng mưa của mỗi ô 10 phút là tích phân chính xác của tam giác trên ô đó.
  - Mỗi trận được chia lại để tổng bằng R. Phần qua nửa đêm cộng vào các ô sau. Phần vượt ô 8640 bị bỏ, và lượng bỏ được ghi theo nút.
  - Cách tách (a): R/144 trên mỗi ô của ngày đó.
  - Cách tách (b): một khối cường độ không đổi, dài clip(R/I, 1/6, 24) h, bắt đầu ở cùng s_d, chia lại về đúng R.
  - Nếu I ≤ 0 thì T = 24 h. Trên dữ liệu tháng 5–9 đã kiểm: không ngày nào có I ≤ 0 khi R ≥ 0,1, và không ngày nào bị kẹp.
- **D6. `simulate_node_vn(i, seed_base, nr, rain_mm=None)`.** Đây là bản chép của `m7.simulate_node`; chỉ khối mưa khác.
  - Với `None`: dùng mưa Markov, để kiểm G2(a).
  - Với mưa GPM: các lần rút Markov (`u`, trạng thái đầu, `rng.gamma` với đúng tham số cũ, kể cả hệ số ×1,5 của TEST-out) vẫn được rút rồi bỏ. Lý do: gamma lấy mẫu bằng loại bỏ, nên số lần rút phụ thuộc tham số.
  - Bảng tham số thêm các cột `rain_source`, `rain_split`, `site`, `year`, `start_date`, `rain_total_mm`, `dropped_mm`.
- **D7. Kiểm tra vật lý (lệch so với chữ của plan mục 3).**
  - Cân bằng nước (< 1e−6) được assert trong `m7.hydrology` cho mọi nút VN.
  - Kiểm 1/v với R² > 0,999 của m12_7 là phép thử với lực kích thích không đổi. Phép thử này chạy một lần (`m7.physics_checks()`).
  - Trên nút VN phá hủy, R² của 1/v theo t trong đợt nguy hiểm cuối (t_c cuối → t_f) chỉ được báo để mô tả, ở cột `inv_velocity_r2_last_run` của `failure_descriptive.csv`; không phải gate. Lý do: mưa thật làm θ₆₀ − θ_crit thay đổi, nên đường 1/v không bắt buộc tuyến tính.
- **D8. Thứ tự (G4).**
  1. Fit H trên 24 nút TRAIN.
  2. Chọn ngưỡng QV2 trên VAL-VN, ghi `thresholds_vn.json` và dòng log "thresholds written".
  3. Ghi dòng log "TEST warning evaluation starts".
  4. Chấm TEST cho QV1 và QV2.
  5. Sau cùng mới sinh nút TEST theo cách tách (a), (b), và chỉ chấm với ngưỡng QV1.
- **D9. Stage dev.** `--stage dev` và `--stage devfull` dùng seed dev `9000 + i` và chỉ năm 2017–2018 cho mọi tập. Như vậy mưa năm TEST chỉ được dùng lần đầu ở lần chạy chính thức.
- **D10. G5.** Base là `4730cf7`. Hai tệp chưa track có từ trước (`scratch/export_lsa2_merged_csv.py`, `scratch/export_yenbai_001_daily_csv.py`) được bỏ qua bằng danh sách tường minh, như m12_9.
- **D11. Cột (G6).**
  - `provenance`: nút, sự kiện và lần báo là `SIMULATED_SENSOR`. Các dòng mô tả chuỗi mưa GPM (`rain_windows.csv`, phần GPM của `rain_stats.csv`) là `HISTORICAL_REMOTE_SENSING`.
  - `rain_source`: chỉ hai giá trị của plan.
  - Thêm `rain_split` (`triangle` | `uniform24h` | `block` | `markov`) và `train_source` như m12_8.
- **D12. QV3 và `vs_m12_8`.**
  - `failure_descriptive.csv` báo với cả hai bộ ngưỡng (cột `threshold_set` = QV1/QV2).
  - `vs_m12_8.csv` ghép VN{s} với SIM{s} theo seed, dùng ngưỡng m12_8 cho cả hai.
  - Phía m12_8 được tính lại từ các nút sinh ở G2(a), rồi kiểm bằng `artifacts/results/m12_8/m12_8_warning_events.csv`; kết quả ghi trong `gate_result.json`.
- **D13. Bootstrap theo nút.** Dùng `m9.paired_frame` và `m9.cluster_boot` (2000 lần, `rng(17)`), chỉ để mô tả. Bootstrap theo sự kiện giữ như `m8.q2p_verdict`.
- **D14. Hình.**
  - Hình ví dụ dùng nút TEST-in có tên nhỏ nhất có ít nhất một sự kiện đánh giá được, với ngưỡng QV1. Trục ngày là ngày GPM thật.
  - Hình hiệu cặp W2 − W1 có ba hàng: mưa Markov (m12_8), GPM với QV1, GPM với QV2.
  - Nhãn tiếng Việt.
- **D15. Cờ QV1.** `fa_constraint_exceeded` trong `warning_summary.csv` đánh dấu W1, W2 có vượt ràng buộc báo giả trên TEST-VN không, theo từng nhóm: báo giả > 0,5/30 ngày hoặc thời gian báo giả > 5%.
- **D16. `rain_stats.csv`.** Tính trên chuỗi mưa đầu vào 60 ngày, trước khi cắt ở t_f:
  - mm/ngày;
  - tỷ lệ ô có mưa;
  - lượng mưa 1 h lớn nhất (tổng trượt 6 ô);
  - lượng mưa 3 ngày lớn nhất (tổng trượt 432 ô).
  Các dòng gồm GPM theo từng cách tách, Markov của 24 nút TRAIN, và Markov của cùng seed (m12_8). Có thêm dòng trung vị theo nhóm (`row_type = group_median`).

## Đầu ra thêm so với plan mục 9

- `threshold_sweep_val_vn.csv`.
- `warning_nodes.csv`.
- `sim_params.csv`.
- `sim_nodes.parquet`, không mirror sang `artifacts/`.

## Ghi sau lần chạy chính thức (`7964e61`, 2026-10-21)

- **D17. Kiểm chéo D12 ra `False` là do cách đọc CSV, không phải do kết quả khác.** `gate_result.json` ghi `m12_8_warning_events_recomputed_equal: false`. Đây không phải gate; G1–G6 đều PASS.
  - Chẩn đoán bằng một script riêng, không ghi vào `results/`: cả 288 dòng (nút, t_c, bộ báo) đều khớp, `detected` khớp hết, `lead_h` lệch tối đa 3,6e−15.
  - Nguyên nhân: code đọc `m12_8_warning_events.csv` mà không đặt `float_precision="round_trip"`, nên số thực lệch 1 ulp (như m12_6 D1). Đọc với round-trip thì `lead_h` bằng nhau tuyệt đối (sai khác 0).
  - Code và kết quả giữ nguyên; không chạy lại. `vs_m12_8.csv` không bị ảnh hưởng, vì phía m12_8 được tính từ các nút sinh lại, không từ CSV.
