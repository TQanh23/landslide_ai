# m12_17 deviations

Plan: `artifacts/decisions/m12_17_plan.md` (`b129aa1`, merge PR #22). File này được ghi ngày 2026-10-26, sau khi viết code và chạy thử, nhưng **trước lần chạy chính thức** (`--stage full`). Code: `experiments/iot/m12/run_m12_17_light_rain.py`.

Đã chạy thử ba lần:
- `--stage dev` (seed `9000 + i`, chỉ năm 2017–2018, chỉ in số sự kiện);
- `--stage devfull` (cùng seed dev, ghi ra scratchpad), G1–G6 PASS;
- `--stage repro` (G2a, mục D3), PASS: `warning_summary.csv` (56 dòng) và `warning_events.csv` (1176 dòng) bằng `artifacts/results/m12_10/`, sai khác lớn nhất 0,0.

Lần dev chạm mưa năm 2017–2018 với `R_MIN = 1,0`; mưa năm TEST với `R_MIN = 1,0` chỉ được dùng lần đầu ở lần chạy chính thức. Lần repro dùng năm TEST nhưng với `R_MIN = 0,1`, tức là chạy lại đúng m12_10 đã công bố. Không tham số, quy tắc hay mức lọc nào được chọn hoặc đổi sau khi xem kết quả dev.

## Nhánh, cách dùng lại m12_10

- **D1. Nhánh và base.** PR #22 (plan) đã merge vào `main` (`0a4380c`). Code viết trên `claude/project-thread-dni6oa`, fast-forward lên `main`. Base của G5 là `8ff3e6a` như header plan. Hai tệp `scratch/export_*.py` chưa track có từ trước, được bỏ qua như m12_10 D10.
- **D2. `main()` và `mirror()` được chép từ m12_10.** Lý do: hai hàm này có chuỗi `m12_10` viết cứng (dòng log đầu và cuối, `task` trong gate, tên gate G5 và phép lọc `"m12_10" not in p_`, danh sách file cũ m12_7–m12_9, đường dẫn mirror), và G2 của m12_17 khác G2 của m12_10.
  - Các hằng số `R_MIN`, `OUT`, `P`, `PLAN`, `DEV`, `BASE`, `RS_GPM` được ghi đè trong module `run_m12_10_vn_rain` (`configure`). Các hàm m12_10 đọc chúng lúc gọi, không chép sang biến khác lúc import. Đã kiểm: `split_rain`, `window_rain`, `make_node_vn`, `summarize`, `tag_rows`, `vs_m12_8`, `write_csv`, `figures` đều đọc giá trị mới.
  - Không chép hàm sinh nút, tách mưa, chấm điểm hay chọn ngưỡng. `split_rain` và `window_rain` không đổi: giờ bắt đầu vẫn rút cho cả 60 ngày (`default_rng(20000 + seed).uniform(0, 24, 60)`), kể cả ngày bị lọc.
  - Các khối sửa trong `main()` có ghi chú `m12_17:`. Đó là: dòng log; G2a (D3); kiểm lọc G2b (D4); `vs_m12_10.csv` (D7); phần bổ sung của `rain_stats.csv` (D6); G5, G6 (D8); `q17` trong gate (D9).
  - Kiểm chéo m12_8 (m12_10 D12) đọc CSV với `float_precision="round_trip"`, theo chẩn đoán của m12_10 D17. Đây không phải gate.

## Gate

- **D3. G2a (tái lập).**
  - `--stage repro --out <dir>` chạy chính `main()` của m12_17 với `R_MIN = 0,1`, dùng seed và năm chính thức. Sau đó so `m12_17_warning_summary.csv` và `m12_17_warning_events.csv` với `artifacts/results/m12_10/m12_10_*.csv`. Kết quả ghi vào `m12_17_g2a.json`, kèm SHA256 (LF) của script.
  - Cách so: cùng cột, cùng thứ tự dòng, đọc round-trip. Cột số so NaN-aware với sai số tuyệt đối ≤ 1e−9; cột khác so bằng hệt dạng chuỗi.
  - Khi `R_MIN = 0,1`, nhãn `rain_source` giữ nhãn m12_10 (`HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily`), vì đó đúng là mưa m12_10. Nhờ vậy hai bảng so được mọi cột, kể cả `rain_source`. Khi `R_MIN = 1,0`, nhãn là `HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily_Rge1mm`.
  - `--stage full` chạy repro trước tiên, trong một tiến trình mới và một thư mục tạm ngoài repo (`tempfile.mkdtemp`). Nếu G2a FAIL thì dừng trước khi sinh nút, và chỉ ghi `gate_result.json` cùng `run_log.txt`.
  - Các kiểm tra G2a của m12_10 (nhánh mưa Markov cho đúng nút m12_8, bảng tham số khớp `m12_8_sim_params.csv`) vẫn chạy và vẫn vào trạng thái G2.
- **D4. G2b: đọc "không ô nào có mưa thuộc một ngày có 0 < R < 1 mm".**
  - Một trận bắt đầu muộn trong ngày trước có thể chảy qua nửa đêm sang ngày bị lọc (m12_10 mục 2). Vì vậy câu này được hiểu theo **trận**: không ô nào nhận mưa từ trận của một ngày có 0 < R < 1 mm. Một ô ướt trong ngày bị lọc là được, nếu mưa ở đó đến từ trận của ngày trước (R ≥ 1 mm).
  - Với mỗi cửa sổ và mỗi cách tách (tam giác, chia đều 24 h, khối), tách từng ngày riêng rồi kiểm:
    - lượng mưa của các trận ngày nhẹ bằng 0;
    - |chuỗi − tổng các trận của ngày còn lại| < 1e−9 mm;
    - |chuỗi + các trận ngày 0,1 ≤ R < 1 (tách với `R_MIN = 0,1`) − chuỗi m12_10| < 1e−9 mm. Phép này cho thấy các trận còn lại và giờ bắt đầu không đổi so với m12_10;
    - chuỗi tính lại bằng chuỗi của `m10.window_rain`.
  - Tổng mỗi trận bằng R (< 1e−9 mm) và độ dài 8640 ô được kiểm như m12_10. Số ô ướt trong ngày nhẹ (do trận ngày trước tràn sang) được ghi để mô tả (`overflow_bins_triangle`).

## Bảng

- **D5. Định nghĩa.** Trên chuỗi R ngày của cửa sổ 60 ngày:
  - "ngày bị lọc" là ngày có 0,1 ≤ R < 1,0 mm, tức có mưa ở m12_10 và khô ở m12_17 (`n_days_filtered_vs_m12_10`);
  - "lượng mưa bị bỏ" là tổng R của các ngày đó (`filtered_mm_vs_m12_10`). Tên khác `dropped_mm` của m12_10, là phần trận vượt quá ngày cuối cửa sổ;
  - ghi thêm số ngày và lượng mưa có 0 < R < 1 mm (`n_days_light`, `light_mm`), gồm cả ngày dưới 0,1 mm vốn đã khô ở m12_10.
- **D6. `rain_stats.csv`.**
  - Giữ mọi dòng của m12_10, giờ là sau lọc. Thêm cột `site`, `year`, `rain_filter` và các số đếm D5.
  - Thêm dòng trước lọc cho mọi nút VN, cách tách tam giác (`rain_filter = Rge0.1mm_m12_10`).
  - Dòng `group_median` được nhóm thêm theo `rain_filter`.
  - Dòng `site_group_summary`: theo nhóm (VAL, TEST_IN, TEST_OUT) × điểm (3 điểm và `ALL`) × bộ lọc. Gồm số nút, số điểm-năm, trung vị mm/ngày, trung vị tỷ lệ ô có mưa, mưa 1 h và 3 ngày; trung bình theo nút của số ngày mưa, ngày bị lọc, lượng mưa bị bỏ; và tỷ phần mưa bị bỏ (tổng bị bỏ / tổng mưa m12_10). Nhiều nút dùng chung một điểm-năm, nên đây là trung bình theo nút, không phải tổng theo ngày lịch.
- **D7. `vs_m12_10.csv`.**
  - Phía m12_10 đọc từ `artifacts/results/m12_10/` (round-trip), chỉ cách tách tam giác, QV1 và QV2. Ghép theo (bộ ngưỡng, nhóm, nút); tên nút VN{seed} giống nhau ở hai lần chạy.
  - Dòng `group` (TEST_IN, TEST_OUT) lấy từ `warning_summary.csv`: ngưỡng W1, W2; số sự kiện đánh giá được; với W1, W2: số phát hiện, tỷ lệ phát hiện, số đợt báo giả, báo giả/30 ngày, thời gian báo giả; tỷ số báo giả W2/W1; số cặp, trung vị hiệu cặp W2 − W1, KTC 95% bootstrap theo nút, verdict.
  - Dòng `node`: cùng các cột ở mức nút; trung vị hiệu cặp trên các cặp của nút đó. Tỷ số W2/W1 là NaN khi W1 không có báo giả.

## G5, G6 và cách ghi Q17

- **D8. G5, G6.**
  - G5: mọi file đổi hoặc mới so với `8ff3e6a` phải chứa `m12_17`. Không file nào có `m12_7` … `m12_16` trong đường dẫn được đổi. `src/iot/quality/thresholds.py` và `satelite_data/data/` không đổi.
  - G6: mọi CSV có `provenance` và `rain_source`. Mưa GPM sau lọc mang nhãn `…GPM_IMERG_daily_Rge1mm`; nhãn m12_10 chỉ được phép ở các dòng trước lọc của `rain_stats.csv` (`rain_filter = Rge0.1mm_m12_10`).
- **D9. Q17 trong gate.** `gate_result.json` có `q17`: verdict W2 so với W1 ở QV1 và QV2, và hàng của bảng diễn giải (plan mục 3). `NOT_EVALUABLE` được tính là không `EARLIER`. Đây chỉ là cách ghi, không phải gate.

## Đầu ra thêm so với plan mục 5

Các tệp sau do `main()` của m12_10 sinh ra, nên vẫn còn (prefix `m12_17_`):
- `rain_windows.csv`, `threshold_sweep_val_vn.csv`, `warning_nodes.csv`, `failure_descriptive.csv`, `vs_m12_8.csv`, `sim_params.csv`;
- hình `fig_example`, `fig_paired`. Hàm `figures` không chép nên nhãn hình vẫn ghi "mưa GPM", không ghi phần lọc;
- `sim_nodes.parquet`, không mirror sang `artifacts/`;
- `g2a.json`, nằm trong thư mục tạm của lần repro, được chép vào `gate_result.json` (G2).

`--stage mirror` chép `results/m12_17/` (trừ parquet) sang `artifacts/results/m12_17/`, gate sang `artifacts/gates/`, và `m12_17_report.md` sang `reports/`. Bước này chạy sau khi viết báo cáo.
