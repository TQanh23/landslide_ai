# m12_11 deviations

Plan: `artifacts/decisions/m12_11_plan.md` (`b26973b`). File này được ghi ngày 2026-10-21, sau khi viết code và crawl tệp GPM 2010–2016, nhưng trước lần chạy chính thức đầu tiên (`--stage full`).

Code:
- `experiments/iot/m12/run_m12_11_local_training.py`;
- `experiments/iot/m12/crawl_m12_11_gpm_2010_2016.py`.

Code đã được chạy thử bằng `--stage dev` và `--stage devfull`. Hai lần chạy này dùng seed dev `9000 + i`, chỉ mưa năm 2017–2018, và không đọc tệp 2010–2016 (D15). Sau các lần chạy thử, chỉ sửa phép so của G2 cho nút VN5032 (D6). Không tham số hay quy tắc nào được chọn hoặc đổi sau khi xem kết quả dev.

## Dữ liệu mưa 2010–2016

- **D1. Crawl.** Tệp 2010–2016 có được trước 22/10 12:00, nên phương án dự phòng của plan mục 1 không dùng.
  - Script crawl chép đúng các ô 2–6 của `notebooks/exploration/GPM_IMERG_data_crawl.ipynb`: `NASA/GPM_L3/IMERG_V07`, vùng đệm 15 km, tổng ảnh nửa giờ × 0,5 h, lớn nhất trong ngày, trung bình trên vùng đệm ở scale 11132, mỗi năm một chunk, ghép rồi sắp theo ngày. Tọa độ là của 3 tệp m12_10.
  - Khác notebook ở bốn điểm, không đổi giá trị nào:
    - timeout 600 s mỗi lần tải, và deadline 600 s cho API Earth Engine (`ee.data.setDeadline`); `urlretrieve` của notebook treo hơn 7 phút ở YenBai 2011, và lời gọi `getDownloadURL` treo khoảng 48 phút ở LaiChau 2014; sau mỗi lần treo, tác vụ được dừng rồi chạy tiếp từ chunk chưa có;
    - thử lại tối đa 5 lần, và bỏ qua chunk đã tải để chạy tiếp;
    - chunk ghi vào `data/raw/gpm_m12_11_chunks/` (gitignored), không ghi cạnh tệp kết quả;
    - tệp ghi bằng xuống dòng LF.
  - Như notebook, `filterDate(START, END)` không lấy ngày END, nên ngày 2016-12-31 là NaN, cùng cơ chế với ngày 2023-12-31 ở m12_10 D2. Ngày này nằm ngoài tháng 5–9.
  - Script chỉ in số ngày, NaN và hash; không thống kê mưa nào được xem trước lần chạy chính thức.
- **D2. SHA256 (nội dung LF) của tệp mới**, commit vào repo trước lần chạy chính thức:

| Tệp | SHA256 LF |
|---|---|
| `YenBai_001_gpm_imerg_data_crawl_2010-01-01_2016-12-31.csv` | `e4e43730b6e19636e6d62d04872535fcc4d20f7862785f92811104ad5144e73d` |
| `LaiChau_001_gpm_imerg_data_crawl_2010-01-01_2016-12-31.csv` | `34a4e271a79534aa1a7a107407ac13d617f94358733594c1bcb825b097dbcbaf` |
| `SonLa_001_gpm_imerg_data_crawl_2010-01-01_2016-12-31.csv` | `8ecf3d49925aca6a4de71d9fc2fabdcb01287bb88f6b0db5752d13f88c09fc4c` |

- **D3. G1** băm nội dung đã chuẩn hóa LF, như m12_10 D1 (trên Windows, git checkout ra CRLF). G1 còn yêu cầu tệp đã được track và không đổi so với git, đủ 2557 ngày liên tục từ 2010-01-01, và không có NaN trong tháng 5–9.

## Nút ảo và kiểm tra tái lập

- **D4. Gán cửa sổ** (bản viết lại theo plan mục 1):
  - Thứ tự điểm-năm, k theo tên nút và `rng(10000 + seed)` giữ như m12_10 D3–D4.
  - Cột `group` lấy theo chỉ số i (TRAIN, VAL, TEST_IN, TEST_OUT); cột `set` ghi TRAIN_G, VAL, TEST_IN, TEST_OUT.
  - TRAIN-G có 24 nút trên 6 điểm-năm (k mod 6).
  - G2 kiểm bản viết lại với các tập của m12_10: 64 cửa sổ khớp đúng `m12_10_rain_windows.csv`.
- **D5. "Trừ cột mưa" ở G2.** So TRAIN-G với các dòng TRAIN của `m12_7_sim_params.csv` ở mọi cột, trừ các cột phụ thuộc mưa hoặc tên:
  - `node_id`;
  - `runoff_mm`, `et_mm`, `deep_mm`, `rain_in_mm`;
  - `failed`, `t_f_bin`, `n_bins`, `t_f_utc`, `missing_frac`, `rain_bin_frac`;
  - `provenance`, `train_source`.
  Các tham số Markov đã rút (`rain_frac`…) vẫn được so, vì chúng vẫn được rút và ghi (m12_10 D6).
- **D6. G2 với nút VN5032.**
  - Bảng tham số so theo tập cột và theo giá trị, NaN-aware, bỏ qua kiểu dữ liệu. Lý do: ở `m12_10_sim_params.csv`, `year` là float vì các dòng TRAIN để trống, và thứ tự cột khác. Phép so ban đầu (`equals` theo thứ tự cột) báo sai ở lần chạy dev; đó là lỗi của phép so, không phải của dữ liệu.
  - Thêm một kiểm tra: chuỗi đo, nhãn, θ₆₀ thật, mưa, và Δ̂ của H(M, HGB) phải bằng `results/m12_10/m12_10_sim_nodes.parquet`.

## Bộ dự báo, bộ cảnh báo, quy tắc

- **D7. Các bộ W2.**
  - W2[M, HGB] lấy đúng W2 của `m8.rel_scores` với H(S1).
  - Các bộ W2 còn lại là x̃₆₀ + Δ̂ − b, đúng công thức của m8, với Δ̂ = `m8.delta_hat(nd, model)`.
  - RF và Ridge là `Pipeline(SimpleImputer(median, add_indicator=True), [StandardScaler], model)`, nên imputer chỉ fit trên cặp TRAIN của cùng nguồn.
  - Mỗi mô hình chỉ fit cho độ sâu 60 cm. HGB nguồn M cho Δ̂ bằng H(S1) của m12_8/m12_10 (đã kiểm qua VN5032).
- **D8. Quy tắc Q2′ cho cặp bất kỳ.** `m8.q2p_verdict` chỉ nhận ba cặp cố định, nên `compare()` viết lại đúng logic đó cho cặp bất kỳ, dùng `m8.paired`, `m8.bootstrap_ci` và các hằng của m8. G2 kiểm `compare()` cho đúng kết quả `m8.q2p_verdict` trên (W1, W2 = W2[M, HGB], W2b).
- **D9. Các cặp so.**
  - Q11a: W2[G, HGB] − W1.
  - Q11a′: W2[G, HGB] − W2b.
  - Q11b: W2[G, m] − W2[M, m], m = HGB (verdict), RF, Ridge (mô tả).
  - Q11c: W2[G, RF], W2[G, Ridge] − W1.
  - Mô tả thêm: W2[M, m] − W1 cho m = HGB (mốc m12_10), RF, Ridge.
- **D10. MAE dự báo (mô tả).**
  - Mọi cặp hợp lệ `m7.pair_t` trên nút TEST, dự báo trên đặc trưng chưa che như `m7.forecast_eval`.
  - "Có mưa" là `since` < 144 (trong 24 h sau lúc bắt đầu mưa, định nghĩa của m12_7); "khô" là phần còn lại.
- **D11. `failure_descriptive`** báo cho W2 := W2[G, HGB] và W2 := W2[M, HGB] (cột `w2_variant`).
- **D12. G6.** `train_source` và `model` ghi `-` cho dòng không có bộ dự báo (W1, W2b, W3, P0, P1, mưa, sự kiện).

## Khác

- **D13. G5.** Base là `6d92c76`.
  - Ba tệp GPM 2010–2016 được phép (plan mục 7); script crawl có `m12_11` trong tên.
  - Chunk nằm trong `data/` (gitignored).
  - Hai tệp chưa track có từ trước (`scratch/export_*.py`) được bỏ qua bằng danh sách tường minh, như m12_9, m12_10.
- **D14. `rain_stats.csv`** báo theo tập và theo giai đoạn: 2010–2013, 2014–2016, 2017–2023, Markov. Lý do: IMERG trước tháng 6/2014 dựa trên vệ tinh thời TRMM (plan mục 6). Mốc 2014 là xấp xỉ, vì tháng 5/2014 vẫn thuộc giai đoạn TRMM.
- **D15. Stage dev.** Seed dev `9000 + i`, chỉ năm 2017–2018 cho mọi tập, và không đọc tệp 2010–2016, như m12_10 D9.
- **D16. Đầu ra thêm.**
  - `warning_nodes.csv`.
  - Hình `fig_paired`: W2[M, HGB], W2[G, HGB], W2[G, RF], W2[G, Ridge] so với W1.
  - Hình `fig_tradeoff_val`: phát hiện theo thời gian báo giả trên VAL.
