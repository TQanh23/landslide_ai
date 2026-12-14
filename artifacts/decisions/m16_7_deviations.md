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
