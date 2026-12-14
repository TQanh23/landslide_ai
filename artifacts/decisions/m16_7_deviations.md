# m16_7 deviations

Plan: `artifacts/decisions/m16_7_plan.md` (commit `45ca68f`, không sửa). Base: `main` tại `1cc045c` (sau m14_11 PR #96). Code viết trên máy cloud; máy này không có `results/m14_7/` và file mô hình, nên `build` chưa chạy lần nào. Mọi mục dưới đây ghi trước khi chạy `build`.

## D1. Thêm bước `check` cho G3, G4 và thời gian trang

Plan mục 4 nêu G3, G4 và thời gian trang Nút nhưng mục 2 chỉ có bước `build`, `mirror`. Builder thêm bước `check`, chạy sau `mirror` (test đọc gói thật từ `artifacts/results/m16_7/`):

- `pytest tests/dashboard` với junit XML (`m16_7_pytest_dashboard.xml`), bỏ biến `M16_7_DATA_DIR` để test đọc gói thật.
- G3 = mọi test `test_shadow_r7.py::TestG3` PASS và có ít nhất một test. G4 = mã thoát 0, không test nào failure hay error, có test của `test_shadow_r7.py`.
- Thời gian trang (mô tả, không phải gate): `run_m16_2_screens.screens` với công tắc tắt và bật, ghi `m16_7_page_time.csv`. Thiếu trình duyệt thì ghi một dòng log, gate không đổi.
- Sau đó chép gate vào `artifacts/gates/` và mirror; nếu mọi gate PASS thì gọi lại `mirror` để report có đủ G1–G4.

Thứ tự trên máy Quynh: `build` → `mirror` → `check`.

## D2. Tham số URL `?hgb=1` đổi thành `?ai=1`

Công tắc cũ bật bằng `?hgb=1` (m16_5 D11). Tên đó gắn với HGB nên đổi thành `?ai=1`. `run_m16_2_screens.screens(shadow=True)` giờ mở `nut?ai=1`. Số thời gian của m16_5 đã đo với `?hgb=1` và giữ nguyên trong gói m16_5.

## D3. Manifest gói đọc từ chính thư mục gói

`data.verify_shadow(d)` so SHA256 với `m16_7_mirror_manifest.json` nằm trong thư mục gói `d` (mặc định `artifacts/results/m16_7/`, hoặc `M16_7_DATA_DIR`). Nhờ vậy test dùng được gói giả trong `tmp_path` có manifest riêng. m16_5 đọc manifest ở mirror cố định.

## D4. Test m16_5 G5 bỏ, G4 m16_5 giữ

Plan mục 4 cho phép đổi test m16_5 G5 theo thiết kế mới. `TestG5` trong `tests/dashboard/test_model_shadow.py` kiểm tầng H5 trên trang Nút, phần mà m16_7 bỏ đi, nên test bị bỏ (có ghi chú trong file). Test mới `test_shadow_r7.py::TestG4` kiểm trang Nút, Phát lại, Về hệ thống theo thiết kế m16_7. `TestG4` của m16_5 (đọc gói m16_5, bảng DB) giữ nguyên.

## D5. Trang Phát lại chỉ còn một dòng trỏ sang trang Nút

Plan mục 3 viết "bỏ khối H5 so với WSR". Trang Phát lại đang ở kịch bản `TT_2017` (mưa ngày chia đều), là nơi R7 không được chấm (plan mục 0). Vì vậy trang này không có bảng R7 so với WSR, chỉ có một dòng chú thích trỏ sang công tắc ở trang Nút.

## D6. `charts.node_figure(..., model=None)` giữ tham số

Tham số `model` của `node_figure` (m16_5) giữ nguyên chữ ký để không đổi test cũ. Trang Nút luôn gọi với `model=None`. Hình R7 là hàm riêng `charts.shadow_figure`.

## D7. Gói test là gói giả

Test G3, G4 trên máy cloud chạy với gói giả 3 ngày (`write_pack` trong `test_shadow_r7.py`), có cùng cột và khóa card với builder. Số trên ảnh chụp cloud là số giả. Số thật chỉ có sau `build` trên máy Quynh, và `check` chạy lại cùng các test đó trên gói thật.

Kết quả trên cloud (14/12, Python 3.13, streamlit 1.66.1, không đặt `LEWS_DB_URL`): `pytest tests/dashboard` 201 passed, 5 skipped trước khi thêm D1, và `test_shadow_r7.py` 51 passed sau D1 (file test không đổi).

## D8. Card có thêm `score_vi`

`m14_7_model_manifest.json` ghi cách tính điểm bằng tiếng Anh ("mean probability of the seeds"). Card thêm khóa `score_vi` = "trung bình xác suất của các seed" để trang Về hệ thống hiện tiếng Việt. Khóa `score` gốc giữ nguyên.

## D9. Câu kết luận viết lại sau lần chạy đầu; trang Nút hiện số báo sai của nút (14/12, sau PR #98)

**Ghi sau khi đã thấy số.** PR #98 (lần chạy đầu của Quynh, G1–G4 PASS) cho thấy trên lần chạy hiển thị R7 có 5 đợt báo sai, WSR 2 (184 ngày, ô chính, cách chấm m14_7). Câu kết luận của plan mục 5 lại viết R7 "không thêm báo sai cho người vận hành".

Câu đó nói nhiều hơn những gì Q14_11a đo được, ngay cả ở số gộp. Q14_11a đo tỷ lệ nút-mùa có hơn 1 báo sai / 30 ngày: R7 5,2 %, WSR 4,7 %, KTC trên +3,0 điểm phần trăm, trong biên +5. Báo sai gộp của R7 cũng cao hơn một chút (0,53 so với 0,51 / 30 ngày, m14_11). Plan m14_11 mục kết luận dùng cùng cụm từ đó. Plan ấy giữ nguyên; file câu chữ chương 5 (`m14_11_cau_viet_chuong5.md`) đã dùng số tỷ lệ nút-mùa.

Sửa:
- `CONCLUSION` của builder đổi thành: "R7 chạy song song với WSR để so sánh. Trong mô phỏng, R7 đạt các điều kiện tối thiểu đã đăng ký trước để chạy song song (m14_11): tỷ lệ nút-mùa có hơn 1 báo sai / 30 ngày là 5,2 % ở R7 và 4,7 % ở WSR, trong biên +5 điểm phần trăm đã đăng ký, và R7 chạy kịp nhịp đo. Ở từng nút, R7 có thể báo sai nhiều hơn hoặc ít hơn WSR. WSR vẫn là luật quyết định mức hiển thị. Kết quả chưa được kiểm chứng ngoài thực địa."
- Trang Nút thêm một dòng dưới bảng mốc, đọc từ `m16_7_season_summary.csv` đã có trong gói: số đợt báo sai và giờ bật của WSR và R7 cả mùa ở lần chạy này.
- Test mới: câu kết luận không còn "không thêm báo sai"; trang Nút có dòng số báo sai của từng bộ báo.

Không đổi:
- lần chạy hiển thị, τ, cách chấm, gate;
- giới hạn của plan mục 5;
- số trong gói (series, truth, milestones, season_summary).

Chỉ card (`conclusion`) và report đổi. Vì vậy chạy lại `build` → `mirror` → `check` (tất định, G2 so lại với `m14_7_episodes.csv`).

Hướng sửa là nói ít hơn, không nói nhiều hơn. Không có lựa chọn nào khác được thử.

## D10. Lần chạy lại của D9: `series.parquet` lệch ở mức làm tròn, so bằng dung sai (14/12, trước khi chạy `check`)

**Ghi sau `build` và `mirror` của lần chạy lại, trước `check`.** Đã thấy: G1, G2 PASS (56/56 dòng đợt) và mọi số của gói, trùng lần chạy đầu. Quynh duyệt cách xử lý này trước khi chạy tiếp.

Prompt của lần chạy lại đòi `m16_7_series.parquet` có SHA256 giống hệt bản của PR #98. Thực tế SHA256 khác (`cd3b1c28…` so với `1fc0d10c…`), nên lần chạy đã dừng trước `check`. So hai bản:

- Chỉ 2 trong 20 cột khác: `p` (1652 trong 5136 giờ) và `score` = p − τ (225 giờ). Lệch tuyệt đối lớn nhất 1,4e−17.
- Giờ có p gần τ nhất cách τ 1,1e−4. `p ≥ τ`, `wsr_alarm`, `r7_alarm` giống hệt ở mọi ô.
- `truth.parquet`, `milestones.csv`, `season_summary.csv` giống hệt từng byte.

Nguyên nhân: R7 được lưu với `n_jobs = -1`, nên thứ tự cộng xác suất của 300 cây đổi theo luồng. Gọi `predict_proba` 8 lần trên cùng dữ liệu ra 8 kết quả khác nhau ở mức bit với `n_jobs = -1`, và 1 kết quả với `n_jobs = 1`. Chữ "tất định" ở D9 vì vậy chỉ đúng tới sai số làm tròn.

Xử lý: khi so `series.parquet` giữa hai lần chạy, `p` và `score` được lệch tối đa 1e−12, các cột khác phải giống hệt. Ba file dữ liệu còn lại vẫn phải giống hệt SHA256. Không sửa code, không chạy lại `build`; chạy tiếp `check`. Gate, lần chạy hiển thị, τ và cách chấm không đổi. Manifest của gói ghi SHA256 của bản mới.
