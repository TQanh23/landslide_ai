# m16_4 amendment A1: materialized view cho phần cột của nút

Ngày: 2026-11-24. Base: `main` tại `14ae3a438d8bb23f4e3cc6185f62bddfe5acc1d0` (`14ae3a4`, sau merge PR #55). Commit trước khi viết code; không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m16_4a1_deviations.md`. Prototype thử nghiệm, không tuyên bố vận hành. Không có nội dung LSA mới.

## 1. Lý do

m16_4 G4 FAIL ở chế độ PostgreSQL (lần chạy chính thức 23/11: Bản đồ 5,38 s, Nút 5,24 s, Phát lại 6,35 s; giới hạn 5 s). Phần thêm so với parquet là đọc lát `TT_2017` (1,4–2,1 s mỗi lát; trang Phát lại đọc hai lát, hai dict QC): 8 phép nối của `v_node_timeline` cho 30 816 ô (khoảng 0,6 s) cộng chuyển dữ liệu (m16_4 D14). A1 lưu sẵn kết quả phép nối của phần cột nút trong một materialized view, để lúc mở trang chỉ còn đọc theo chỉ mục.

Quynh quyết (24/11): giữ giới hạn 5 s và cách đo; đây là sửa đổi duy nhất; đo lại một lần; vẫn FAIL thì ghi FAIL và không tối ưu thêm (không A2).

## 2. Thay đổi (chốt trước)

- **`db/migrations/003_mv_node_part.sql`** (file mới; `001`, `002` không đổi):
  - `CREATE MATERIALIZED VIEW mv_node_part AS ... WITH NO DATA`: một dòng mỗi (lần chạy, nút, ô) của `node_state`, tức 243 478 dòng. Cột: `run_id` và mọi cột của `v_node_timeline` trừ 5 cột vị trí (`site_id`, `spatial_class`, `outside_training_domain`, `level`, `spatial_provenance`), cùng tên, cùng thứ tự với `TL_COLUMNS`. Phép nối giống `v_node_timeline` (cùng các truy vấn con theo kênh, `node_rain`), bỏ nối `site_level` và `site`. Không có biểu thức nào ngoài nối, đổi tên cột và `COALESCE` đã có trong `002`.
  - `CREATE UNIQUE INDEX` trên (`scenario`, `qc_thresholds`, `rule`, `node_id`, `"timestamp"`).
  - `COMMENT ON` tiếng Việt cho view và chỉ mục, nói rõ: bản lưu của phép nối, làm mới sau mỗi lần nạp, không tính lại giá trị nào.
- **`src/db/load.py`:** trong cùng giao dịch nạp, sau `COPY` và đếm, trước `ANALYZE`: `REFRESH MATERIALIZED VIEW mv_node_part` (không `CONCURRENTLY`), rồi đếm số dòng của nó. Áp dụng cho cả `--dev`. Không còn đường nạp nào bỏ qua bước làm mới.
- **`src/dashboard/repository.py`, `PostgresRepository.timeline`:** phần cột nút đọc từ `mv_node_part` thay cho `v_node_timeline`, cả nhánh có vị trí (lặp cho từng vị trí như D14) lẫn nhánh `PUKRONGTA` (thêm 5 cột vị trí với đúng giá trị gói có cho Pukrongta, ví dụ `site_id` NULL, `spatial_class` = `NONE`; đọc giá trị thật từ gói trước khi viết, G2 kiểm). Dòng mức vẫn đọc từ `site_level`, cột vị trí từ `site`. Kết nối vẫn chỉ đọc. `ParquetRepository` không đổi.
- `v_node_timeline` giữ nguyên làm view tham chiếu (ERD, từ điển dữ liệu, G2-view bên dưới).
- `src/db/docs.py`: ERD và từ điển dữ liệu có thêm `mv_node_part` nếu cần sửa để đọc materialized view từ catalog (`pg_matviews`); nếu không cần sửa thì không sửa.

Ngoài các mục trên không thêm chỉ mục, view, cache, tham số PostgreSQL (`work_mem`, `shared_buffers` …), thay đổi Streamlit hay thay đổi trang nào.

**Số migration.** `m16_5_plan.md` đặt tên `003_model_score.sql`. A1 chạy trước m16_5 nên dùng `003`; m16_5 sẽ dùng `004_model_score.sql` và ghi deviation ở m16_5. A1 không sửa `m16_5_plan.md`.

## 3. Gate (đăng ký trước)

Chạy chính thức một lần, không Docker, PostgreSQL 16.15 cổng 5433, CSDL `lews` (xóa và tạo lại trước khi chạy), Docker Desktop tắt, như m16_4 D15.

- **A1-G1 (lược đồ và nạp):** migrate trên CSDL mới áp `001`, `002`, `003`; migrate lần 2 không áp gì; SHA256 của `001`, `002` trong `schema_migrations` bằng SHA256 lúc m16_4 áp. Số dòng mọi bảng bằng m16_4 plan mục 2; `mv_node_part` có 243 478 dòng, `pg_matviews.ispopulated` = true; `v_node_timeline` 697 366 dòng. Nạp hai lần cùng nội dung (số dòng và tổng `hashtextextended(dòng::text, 0)` của 15 bảng và `mv_node_part`).
- **A1-G2 (parity):** G2 của m16_4 chạy lại đầy đủ: 20 tổ hợp `PostgresRepository.timeline()` = `ParquetRepository.timeline()` (cùng cột, thứ tự dòng, kiểu, NaN-aware, 0 ô lệch); `options`, `sites` ×3, `truth`, `milestones`, `durations`, `v_level_durations` trùng. Thêm G2-view trong SQL: `mv_node_part` và phần cột nút của `v_node_timeline` (`SELECT DISTINCT` các cột đó; so trên cùng tập cột, bỏ `run_id`) bằng nhau theo cả hai chiều `EXCEPT` (0 dòng mỗi chiều), và số dòng `DISTINCT` = 243 478.
- **A1-G3 (ràng buộc):** G3 của m16_4 chạy lại, PASS. Thêm: kết nối của dashboard chạy `REFRESH MATERIALIZED VIEW mv_node_part` bị từ chối (SQLSTATE 25006).
- **A1-G4 (thời gian trang, quyết định):** đúng quy tắc G4 của m16_4: `run_m16_2_screens.screens()`, một lượt chế độ parquet rồi một lượt chế độ PostgreSQL, cùng máy, cùng lần chạy; trang đo gate là 4 trang `timed_gate` = True (Bản đồ, Nút, Phát lại, Về hệ thống) ở chế độ PostgreSQL; PASS khi cả 4 ≤ 5,00 s. Mỗi trang một số đo, không lấy trung vị, không bỏ số đo. Chạy lại chỉ khi trình duyệt hay Streamlit crash (không có số đo); một số đo > 5 s không phải crash.
- **A1-G5 (test):** `pytest tests/` PASS khi không đặt `LEWS_DB_URL` và khi đặt (gồm test mới cho `mv_node_part`); smoke test PASS.
- **A1-G6 (Docker):** G6 của m16_4 chạy lại một lần trên bản clone sạch nhánh `m16_4a1` (Quynh tạm dừng `postgresql-x64-18` như D17, bật lại sau): `docker compose up -d --build` mã 0, `loader` thoát 0 (áp `001`–`003`, làm mới `mv_node_part`), `pytest tests/db -m pg` trong container PASS, `/_stcore/health` = `ok`.

Chỉ báo cáo (không phải gate): thời gian `PostgresRepository.timeline("TT_2017", qc, rule, node)` cho 2 dict QC của trang Phát lại, 5 lần mỗi dict, trung vị và min–max, so với 1,4–2,1 s của D14; `EXPLAIN (ANALYZE, BUFFERS)` của truy vấn phần nút trên `mv_node_part`; thời gian nạp (so với 146,7 s) và dung lượng `mv_node_part` (`pg_total_relation_size`); tỷ lệ PostgreSQL / parquet của từng trang trong cùng lần chạy.

## 4. Kết luận (đăng ký trước)

- A1-G4 PASS và A1-G1, G2, G3, G5, G6 PASS: `A1_PASS`. G4 của m16_4 được đóng bằng A1; report ghi cả số đo 23/11 (FAIL) lẫn số đo A1.
- A1-G4 FAIL, các gate khác PASS: `A1_G4_FAIL`. Ghi FAIL, giữ `mv_node_part` (nhanh hơn và cùng kết quả), không tối ưu thêm, không nới giới hạn. ĐATN ghi: chế độ PostgreSQL mở trang chậm hơn giới hạn 5 s trên máy thử nghiệm, kèm số đo cả hai chế độ.
- A1-G2 hoặc A1-G3 FAIL: `A1_REVERT`. `PostgresRepository` quay lại đọc `v_node_timeline` (code của m16_4), ghi deviation, không merge phần repository.

## 5. Đầu ra

Code: `db/migrations/003_mv_node_part.sql`, thay đổi trong `src/db/load.py`, `src/dashboard/repository.py` (và `src/db/docs.py` nếu cần), test trong `tests/db/`, `experiments/dashboard/m16/run_m16_4a1.py` (dùng lại hàm của `run_m16_4_db.py`, không sửa file đó).

`results/m16_4a1/`: `m16_4a1_row_counts.csv`, `m16_4a1_parity.csv`, `m16_4a1_page_timing.csv`, `m16_4a1_slice_timing.csv`, `m16_4a1_explain.txt`, `m16_4a1_docker_build.txt`, `m16_4a1_erd.mmd`, `m16_4a1_data_dictionary.md`, `m16_4a1_gate_result.json`, `m16_4a1_environment.json`, `m16_4a1_experiment_config.json`, `m16_4a1_run_log.txt`, `m16_4a1_report.md` (tối đa 1 trang, tiếng Việt). Mirror sang `artifacts/results/m16_4a1/`, `artifacts/gates/`, `reports/`. Kết quả m16_4 giữ nguyên. Cập nhật `README.md` (dòng M16), `CLAUDE.md` (mục `src/db`, `repository.py`: `mv_node_part`, làm mới khi nạp), `config/project.yaml`.
