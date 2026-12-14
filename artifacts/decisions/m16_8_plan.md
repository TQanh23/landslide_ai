# m16_8 plan: gói bằng chứng lúc code freeze (cho Chương 6 ĐATN)

Ngày 2026-12-14. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m16_8_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `4bea5eb` (đã có m16_7). Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không gọi hệ thống là "digital twin".

**Vì sao.** Bản nháp ĐATN (14/12) ghi ở Bảng 6.4 "mỗi trang tải trong tối đa 5 giây", trong khi m16_4 G4 (PostgreSQL) không đạt và m16_4 A1 là `UNDETERMINED`; số test "hơn 430" lấy từ 26/11; Chương 6 thiếu cấu hình máy, phiên bản thư viện và ảnh chụp ở mã cuối cùng. m16_8 đo một lần, trên commit freeze, mọi số mà Chương 6 cần, theo một quy trình viết trước. m16_8 không sửa hệ thống.

**Không sửa:** `src/`, `tests/` (ngoài test mới của m16_8), `config/`, `db/migrations/`, mọi gói `artifacts/results/m16_*`, plan và kết quả của các bước trước. Không thêm cổng thời gian mới thay cho m16_4 G4; nhãn m16_4 giữ nguyên.

**Đã thấy trước khi viết plan:** thời gian trang của m16_2 (parquet: Bản đồ 2,8 s, Nút 3,27 s), m16_4 (PostgreSQL: Nút 5,35 s, Phát lại 5,32 s; parquet cùng lần 6,50 s), m16_7 (Nút 2,77 và 3,03 s, mô tả). **Chưa xem:** bất kỳ số nào trên commit freeze.

## 1. Khi nào chạy

Một lần chạy chính thức (`evidence`), trên máy Quynh, ở commit `main` sau PR code cuối cùng trước freeze 20/12. Cây làm việc sạch ở `src/`, `tests/`, `experiments/`, `config/`, `db/`, `dashboard/`. Có `LEWS_DB_URL` trỏ tới CSDL dev (Docker `db`). Không chạy lại sau khi thấy số. Chỉ chạy lại khi tiến trình chết (không có file kết quả), ghi deviation trước.

## 2. Các phần đo (`results/m16_8/`, tiền tố `m16_8_`)

Script `experiments/dashboard/m16/run_m16_8_freeze.py`, bước `evidence`, `report`, `mirror`. Dùng lại `screens()`, `junit_cases()` của `run_m16_2_screens.py`; không chép lại.

- **E1 môi trường** (`environment.json`): Python, hệ điều hành, CPU (`platform.processor`, số lõi), RAM (psutil nếu có, không có thì null), phiên bản các gói chính (numpy, pandas, pyarrow, scikit-learn, shap, streamlit, folium, streamlit-folium, plotly, sqlalchemy, psycopg, pytest, playwright; gói thiếu ghi null), phiên bản PostgreSQL (`SELECT version()`), `docker --version`, git HEAD, nhánh, cây sạch hay không.
- **E2 mã nguồn** (`src_lines.csv`): số dòng không trống của file `.py` theo gói con của `src/` (lsa, temporal, iot, fusion, dashboard, db) và tổng; số file test theo thư mục `tests/`.
- **E3 pytest** (`pytest_summary.csv`, JUnit XML từng lần): mỗi thư mục `tests/iot`, `fusion`, `temporal`, `dashboard`, `db`, `lsa`, `pwp` chạy riêng một tiến trình (máy ít RAM, CLAUDE.md), không có `LEWS_DB_URL` (chế độ parquet). Sau đó `tests/db` và `tests/dashboard` chạy lại có `LEWS_DB_URL` (chế độ PostgreSQL). Tiến trình chết (không có JUnit) được chạy lại, tối đa 3 lần, như m16_2. Thêm `scratch/test_src_imports.py` và `scratch/verify_frozen_integrity.py` (mã trả về, 2 dòng cuối).
- **E4 thời gian trang** (`page_timing.csv`, `page_summary.csv`): `screens()` của m16_2 (4 trang có giờ: Bản đồ, Nút, Phát lại, Về hệ thống, sau một lần mở đầu không tính), ở 2 chế độ (parquet, PostgreSQL) × 2 trạng thái công tắc AI (`?ai=1` tắt, bật; chỉ trang Nút đổi). Mỗi tổ hợp **3 vòng**, mỗi vòng một máy chủ Streamlit mới. Trước các vòng PostgreSQL: `python -m src.db.migrate` rồi `python -m src.db.load` (nạp đủ, có kiểm tra số dòng của `load.py`). Thứ tự: pytest parquet, smoke/integrity, trang parquet, nạp CSDL, trang PostgreSQL, pytest PostgreSQL.
- **E5 ảnh chụp** (`screens/<chế độ>_ai<0|1>/`): giữ ảnh của vòng 1 mỗi tổ hợp; vòng 2, 3 ghi vào thư mục tạm rồi xóa.

## 3. Gate và nhãn

- **G1_CLEAN_TREE:** `git status --porcelain` rỗng ở các thư mục của mục 1 lúc bắt đầu.
- **G2_PYTEST_PARQUET:** cả 7 thư mục chạy xong, không test nào lỗi (skip được phép: test `pg`).
- **G3_PYTEST_POSTGRESQL:** `tests/db` và `tests/dashboard` có `LEWS_DB_URL` chạy xong, không lỗi, và `tests/db` không có test `pg` nào bị skip. Không có `LEWS_DB_URL` thì FAIL (không chạy).
- **G4_SMOKE_INTEGRITY:** hai script scratch trả về 0.
- **G5_SCREENSHOTS:** mỗi tổ hợp có đủ ảnh như m16_2 (2 ảnh mỗi trang của `TIMED + EXTRA`).
- **Nhãn tổng:** `FREEZE_EVIDENCE_COMPLETE` nếu G1–G5 PASS, ngược lại `FREEZE_EVIDENCE_INCOMPLETE` (kèm danh sách gate trượt).
- **Nhãn thời gian trang (mô tả, không thay nhãn m16_4):** với công tắc tắt, lấy trung vị 3 vòng của mỗi trang có giờ. `PAGE_TIME_WITHIN_5S` nếu mọi trung vị ≤ 5,0 s ở cả hai chế độ; `PAGE_TIME_OVER_5S` nếu có trang vượt (liệt kê trang, chế độ); `PAGE_TIME_PARTIAL` nếu chỉ đo được một chế độ. Trang Nút với công tắc bật báo riêng, không vào nhãn. Ngưỡng 5 s là ngưỡng của m16_2, không đổi sau khi thấy số.

**Dự đoán (viết trước):** G2 PASS khoảng 85 %; G3 PASS khoảng 75 % (CSDL, thời gian nạp); nhãn thời gian `PAGE_TIME_OVER_5S` khoảng 50 % (máy chậm, m16_4).

## 4. Báo cáo và cách dùng trong ĐATN

`report.md` (≤ 1 trang, sinh từ file kết quả): bảng môi trường; bảng pytest theo thư mục và chế độ (số test, đạt, skip, lỗi); bảng thời gian trang (trung vị, lớn nhất, theo chế độ); nhắc lại nguyên văn m16_4 G4 FAIL và A1 `UNDETERMINED`. Chương 6 lấy số từ đây cho Bảng 6.4 và mục 6.1. Mirror vào `artifacts/results/m16_8/` (bỏ ảnh chế độ PostgreSQL, nội dung giống parquet), gate vào `artifacts/gates/`.

Câu được dùng: "Ở commit freeze, bộ test tự động có N test, đạt M, bỏ qua K (chế độ parquet); với PostgreSQL, tests/db và tests/dashboard đạt …. Thời gian mở trang (trung vị 3 lần, máy …) là …." Không được viết "hệ thống đáp ứng thời gian thực" hay "sẵn sàng vận hành".

## 5. Test

`tests/dashboard/test_m16_8_freeze.py`: các hàm thuần của script (tóm tắt JUnit theo thư mục, trung vị thời gian trang theo tổ hợp, nhãn thời gian ở cả 3 nhánh, đếm dòng `src/`) trên dữ liệu nhỏ dựng sẵn. Không chạy Streamlit, không cần CSDL.
