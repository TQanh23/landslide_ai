# m16_5 deviations

Plan: `artifacts/decisions/m16_5_plan.md` (commit `1cae613`, không sửa). Base: `main` tại `1150aa0` (sau m16_4 PR #55 và A1 PR #56). Mỗi mục được commit trước khi chạy phần liên quan.

## D0. Thời điểm và GVHD

- Bắt đầu ngày 25/11/2026, sớm hơn khung 13–18/12 của plan.
- Câu trả lời của Quynh (25/11, Bước 0.2):
  - GVHD đã đồng ý làm m16_5 chưa? **Chưa, nhưng Quynh vẫn muốn chạy.** Plan yêu cầu GVHD đồng ý trước khi viết code; điều kiện này chưa có.
  - Chạy bây giờ thay vì 13–18/12 được không? **Chạy bây giờ.**
- SHA256 đầu vào (Bước 0.3, trước khi viết code): 110 file (`m14_5_mirror_manifest.json` trên `results/m14_5/` và `artifacts/results/m14_5/`, 5 file HGB theo `m14_5_model_manifest.json`, gói m16_1 theo `m16_1_mirror_manifest.json`), 0 lệch.
- Mốc pytest (Bước 0.4): ghi ở D0a.

## D0a. Mốc pytest trên `main` `1150aa0` (25/11, trước khi viết code)

- Không đặt `LEWS_DB_URL` (`D:\m16_5_junit\baseline_parquet.xml`): **lượt chết giữa chừng.** Nguyên văn đầu ra: các dòng tiến độ đến khoảng 98 %, dòng cuối `..........................F...F..................F............`, không có dòng tổng kết, không ghi được junit XML, mã thoát 1 (khoảng 3 phút). Windows không ghi lỗi ứng dụng; RAM trống sau đó 3,9 GB. Tên 3 test `F` không biết được.
- `LEWS_DB_URL` = `lews` cổng 5433 (`baseline_postgresql.xml`): `437 passed in 564.32s`, mã thoát 0. Bằng số của A1-D12.
- Đã báo Quynh; Quynh chọn chạy chẩn đoán một lần (`-X faulthandler -rf`, `baseline_parquet_diag.xml`, ghi riêng, không thay mốc): `382 passed, 55 skipped in 152.58s`, mã thoát 0. Như A1-D12, lỗi không lặp lại; nguyên nhân lượt chết chưa biết. Một lệnh nặng chạy song song với lượt chẩn đoán gặp `The paging file is too small` (máy thiếu bộ nhớ), nên từ đây không chạy hai việc nặng cùng lúc.
- `.env` của máy đặt `LEWS_DB_URL` vào `lews_dev`; mốc và gate dùng cùng tài khoản với tên CSDL `lews`.

## D1. Số migration `004_model_score.sql`

Thay `003_model_score.sql` của plan mục 3, vì A1 đã dùng `003` (`003_mv_node_part.sql`, A1 mục 2). Nội dung bảng như plan mục 3. `004` không tạo, sửa hay tham chiếu `mv_node_part`, `v_node_timeline`, `site_level`, `node_state`.

## D2. Cách nạp sau A1

- `load.py` giữ nguyên `TABLES` và `PLAN_ROWS` của m16_4 (15 bảng); thêm `MODEL_TABLES = ["model", "model_score"]` và số dòng kỳ vọng riêng (`model` 1, `model_score` 30 816). Test m16_4 trong `tests/db/` chạy không sửa.
- Hai bảng mới nạp trong cùng giao dịch với 15 bảng, trước `REFRESH MATERIALIZED VIEW mv_node_part`. `REFRESH` và kiểm 243 478 dòng giữ nguyên.
- Không có gói m16_5 thì `load.py` bỏ hai bảng, ghi một dòng log `m16_5 pack absent, model tables empty`, và vẫn thành công. G6 yêu cầu có gói.
- Nếu một test m16_4 vẫn hỏng vì thêm bảng, dừng và báo Quynh; không sửa test m16_4.
- **Đã thấy trước khi viết code (25/11):** `tests/db/test_schema.py::test_migrate_twice_applies_nothing_the_second_time` khẳng định tập migration đã áp **bằng đúng** `{001_init.sql, 002_views.sql, 003_mv_node_part.sql}`. Có `004_model_score.sql` thì test này FAIL ở chế độ PostgreSQL (G7) và trong Docker (G6). Đã báo Quynh; Quynh chọn **giữ test, chấp nhận FAIL**. Test không được sửa; G6 và G7 sẽ ghi FAIL này nguyên văn, và theo D8 nhãn tổng là `M16_5_FAIL` nếu không có lý do khác.

## D3. Nơi đọc gói và repository

Gói m16_5 đọc từ `artifacts/results/m16_5/` (đổi bằng `M16_5_DATA_DIR`), SHA256 theo `m16_5_mirror_manifest.json`. `data.model_scores()` đi qua `repo().model_scores()` (`ParquetRepository` đọc parquet; `PostgresRepository` đọc `model_score`, kết nối chỉ đọc). `model_milestones()`, `model_summary()`, `model_card()` luôn đọc file của gói, như file tĩnh của m16_4.

## D4. Thứ tự build, mirror, gate

G6 chạy `docker compose up` trên clone sạch, và container mount `./artifacts` của clone. Vì vậy: `build` → mirror các file dữ liệu sang `artifacts/results/m16_5/` → commit, push → `gate` (G6 trên clone của hash đó) → mirror gate, report. Plan ghi `build`, `gate`, `mirror`; đây là thay đổi thứ tự, không đổi kiểm.

## D5. G5 đo thời gian trang

- Giữ đúng plan: chế độ parquet, công tắc bật, mỗi trang ≤ 5,00 s, một số đo mỗi trang, đo bằng `run_m16_2_screens.screens()`.
- `screens()` thêm tham số `shadow=False`; mặc định cho kết quả y như m16_2. Bật thì tick công tắc ở trang Nút trước khi đo.
- Cùng lần chạy, ngay trước số đo gate, đo thêm công tắc tắt (parquet) và công tắc bật ở chế độ PostgreSQL. Hai số này chỉ để mô tả, không vào gate, không dùng để bỏ số đo gate.
- Lý do ghi trước: trong A1 (24/11), trang Nút ở parquet đã 6,50 s trên máy này, nên G5 có thể FAIL vì máy, không vì m16_5. Số đo công tắc tắt trong cùng lần chạy cho phép tách hai nguyên nhân.
- Ghi RAM trống trước khi đo. Đóng ứng dụng nặng nếu được.

## D6. G6 thêm thử nạp lại vào volume đã có dữ liệu (bài học A1)

Sau `docker compose up -d --build` và `loader` thoát 0, chạy `docker compose run --rm loader` lần hai trên cùng volume; phải thoát 0, log có `mv_node_part refreshed, 243478 rows` và đủ số dòng hai bảng mới. Các kiểm khác của G6 m16_4 và A1-D5 giữ nguyên.

## D7. pytest (G7)

Mỗi chế độ chạy đúng một lần, `--junitxml` giữ ở `results/m16_5/junit/` (không mirror). FAIL thì giữ FAIL; được chạy chẩn đoán một lần nữa, ghi riêng, không thay kết quả gate.

## D8. Nhãn tổng (bài học A1: mọi tổ hợp đều có nhãn)

- `M16_5_PASS`: G1–G7 đều PASS.
- `M16_5_PERF_FAIL`: chỉ phần thời gian của G5 FAIL; mọi kiểm khác của G5 và G1–G4, G6, G7 PASS.
- `M16_5_FAIL`: mọi trường hợp còn lại.

Runner tính nhãn từ gate result, không gõ tay.

## D9. Nguồn m14_5a

Report m14_5a đọc từ `origin/m14_5a` (`9793423`), chưa merge. Model card trích verdict m14_5 nguyên văn và câu kết luận của plan mục 5 nguyên văn; không tự tóm tắt lại m14_5a.

## D10. Kết quả dev (25/11, `build --dev --out D:/m16_5_dev`, một lần)

Cửa sổ 7 ngày quanh t_FS (ô 27 270–28 283, 169 giờ). Nút dựng lại bằng `node_series` của m14_5 (seed 140490, k = 0).
- G1: 79/79 SHA256 khớp (61 file `m14_5_mirror_manifest.json` trên `results/m14_5/`, 5 file HGB, 13 file gói m16_1); `feature_names_in_` của 5 mô hình bằng 21 đặc trưng của manifest.
- G2: 3 042 ô so (1 014 ô × 3 độ sâu), 0 lệch, sai khác lớn nhất 0,0, cùng mẫu NaN; ô b = 6k + 5 mang nhãn giờ k − 10 phút ở mọi ô; `wsr_alarm` của gói m16_1 bằng `TT_2017_wsr` của stash.
- G3: 169 giờ, sai khác tuyệt đối p lớn nhất 0,0 (ngưỡng 1e−9); alarm trên 1 014 ô của cửa sổ, 0 lệch. Phần `m14_5_select_main_episodes.csv` (mọi ô của lần chạy) chỉ kiểm ở lần chạy chính thức, vì cần cả chuỗi.

## D11. Cách "tick công tắc" khi đo, và cách ghép G6 (ghi trước khi chạy gate)

- Mỗi `page.goto` của `screens()` mở một phiên Streamlit mới, nên không tick được công tắc rồi giữ nó qua lần mở trang. `views/node.py` đọc `?hgb=1` ở lần chạy đầu của phiên để đặt công tắc bật (cùng cách `?step=` của trang Phát lại, `?scenario=` của thanh bên); `screens(shadow=True)` mở trang Nút bằng `nut?hgb=1`. Đây là cách thực hiện "tick công tắc trước khi đo" của D5; không đổi cách đo hay ngưỡng. Không có `?hgb=1` thì công tắc mặc định tắt.
- G6 có hai phần trong một gate: phần trên `lews` (migrate hai lần, nạp, số dòng, mọi test `tests/db` trong lượt pytest PostgreSQL của G7, gồm test m16_4) và phần Docker (bước `docker`, D6). G6 PASS khi cả hai PASS. Như D2, `test_migrate_twice_applies_nothing_the_second_time` của m16_4 sẽ FAIL ở cả hai phần.
- Bước dev "dựng trang Nút với công tắc bật" (plan mục 4) cần gói; nó được làm sau `build` và `mirror-data` chính thức, trước `gate`, và chỉ là kiểm hiển thị (không phải gate). Kết quả ghi ở D12.

## D12. Build chính thức và kiểm dev trang Nút (25/11)

- `build` một lần (log #00001–#00011): G1 PASS (79/79 SHA256, tên đặc trưng); G2 PASS (92 448 ô, 0 lệch, sai khác 0,0); G3 PASS (5 136 giờ, sai khác p lớn nhất 0,0; 24/24 dòng `HGB_t27`, `node_k` = 0 của `m14_5_select_main_episodes.csv` tái lập `detected` và `lead_h`; 21 dòng phát hiện).
- `mirror-data`: 5 file gói sang `artifacts/results/m16_5/` với `m16_5_mirror_manifest.json`; `.gitattributes` có `artifacts/** -text`, nên clone giữ đúng byte.
- Kiểm dev (không phải gate, không đặt `LEWS_DB_URL`): `pytest tests/dashboard/test_model_shadow.py -k "TestG4 or TT_2017 or default or replay or about"`: 14 passed. Trang Nút của `TT_2017` dựng được với công tắc bật và tắt, tầng HGB chỉ có khi bật.

## D13. Kết quả `gate` (25/11, `Start-Process`, `lews` cổng 5433, HEAD `464f513`, một lần)

- Nạp `lews`: migrate áp `004_model_score.sql` rồi lần hai `[]`; 15 bảng đúng `PLAN_ROWS`; `model` 1, `model_score` 30 816; `mv_node_part` 243 478; `v_node_timeline` 697 366.
- G4 PASS: SHA256 13 file gói m16_1 không đổi; 20/20 tổ hợp `timeline()` bằng nhau khi có và không có gói m16_5; 3 test quét của `TestG4` PASS.
- G5 PASS: 107 test m16_2 (`test_app.py`) và 43 test `TestG5` PASS; RAM trống 2 580 MB trước khi đo; 0 request ra ngoài localhost. Thời gian (giây, một số đo mỗi trang):

  | Trang | Tắt, parquet (mô tả) | **Bật, parquet (gate)** | Bật, PostgreSQL (mô tả) |
  | --- | --- | --- | --- |
  | Bản đồ | 2,36 | **1,76** | 3,35 |
  | Nút | 5,02 | **3,24** | 3,59 |
  | Phát lại | 3,24 | **3,71** | 4,10 |
  | Về hệ thống | 2,60 | **1,37** | 2,04 |

- G6 FAIL (phần `lews`): 65 test `tests/db`, 1 FAIL: `tests.db.test_schema::test_migrate_twice_applies_nothing_the_second_time` (test m16_4 liệt kê đúng 001–003, như đã thấy ở D2; không sửa). Phần Docker chạy ở bước `docker`.
- G7 FAIL, nguyên văn:
  - không đặt `LEWS_DB_URL`: `rc 3, completed True, 2 failed, 387 passed, 65 skipped in 215.90s`; hỏng `tests.pwp.test_pwp1_2_a7_a8::test_a7_b2_b3_trained_on_demeaned_targets` (`RuntimeError: [enforce fail at alloc_cpu.cpp:117] data. DefaultCPUAllocator: not enough memory: you tried to allocate 109491832 bytes.`), `tests.pwp.test_pwp1_2_amendments::test_a2_mask_and_every_model_predicts_on_it` (`numpy._core._exceptions._ArrayMemoryError: Unable to allocate 796. KiB for an array with shape (708, 72, 2)`), và `INTERNALERROR` của pytest (`MemoryError` khi in traceback), nên lượt dừng sau 455 test. Cả ba là hết bộ nhớ, ở test `tests/pwp` mà m16_5 không động tới;
  - `LEWS_DB_URL` = `lews`: `rc 1, completed True, 1 failed, 492 passed in 638.89s`; hỏng đúng test m16_4 ở trên;
  - smoke test rc 0.
- Nhãn runner: **`M16_5_FAIL`**. Thứ tự log đúng (build #00002 < … < #00006; gate nạp #00013 < đo #00015 < pytest #00058 < kết thúc #00061).
- Chẩn đoán D7 (một lần, ghi riêng, không thay gate): lượt không đặt `LEWS_DB_URL` chạy lại, RAM trống 2 418 MB: `428 passed, 65 skipped in 199.07s`, 0 hỏng (`results/m16_5/junit/m16_5_pytest_parquet_diag.xml`). Như D0a và A1-D12, lỗi bộ nhớ không lặp lại.

## D14. Kết quả G6 phần Docker (25/11, clone sạch của `464f513` trong `D:\lews_g6\m16_5_6da8b95f`, một lần)

- Trước khi chạy: cổng 5432 trống, `postgresql-x64-18` đã dừng (Quynh), `docker version` trả server 29.6.2 trong 20 s, không có project hay volume `lews`.
- `docker compose up -d --build` rc 0; `loader` thoát 0; log có `mv_node_part refreshed, 243478 rows` và `model rows {'model': 1, 'model_score': 30816}`.
- D6: `docker compose run --rm loader` lần hai trên cùng volume rc 0, log như trên.
- `pytest tests/db -m pg` trong container dashboard: `1 failed, 64 passed in 157.74s`; hỏng `tests/db/test_schema.py::test_migrate_twice_applies_nothing_the_second_time` (D2). Health `ok`.
- `docker compose down -v` đã chạy; clone đã xóa. G6 FAIL (cả hai phần, cùng một test m16_4). Không chạy lại (prompt Bước 5.3). Nhãn runner: **`M16_5_FAIL`**.

## Sau khi có kết quả (2026-11-25, Quynh quyết)

## D15. Sửa test migrate của m16_4 và đường dẫn ảnh trong report

- Nhánh `m16_5_fix` từ `origin/main` `dcd55c9`, vì PR #57 đã merge vào `main` lúc 08:52 UTC ngày 25/11. PR mở vào `main`.
- **Lý do.** `tests/db/test_schema.py::test_migrate_twice_applies_nothing_the_second_time` (m16_4, sửa ở A1) kiểm hai việc:
  - (a) lần migrate thứ hai không áp gì;
  - (b) tập migration đúng bằng `{"001_init.sql", "002_views.sql", "003_mv_node_part.sql"}`.

  (b) đúng ở m16_4, nhưng sai từ khi có migration mới, dù migration đó hợp lệ. Thông báo lỗi nguyên văn (lượt PostgreSQL của G7 m16_5, cùng test hỏng trong Docker ở D14):

  ```
  AssertionError: assert {'001_init.sq...el_score.sql'} == {'001_init.sq...ode_part.sql'}
    Extra items in the left set:
    '004_model_score.sql'
  ```
- **Cách sửa.**
  - Chỉ đổi (b) thành kiểm tổng quát: `M.files()` không rỗng; tên file không trùng; tập đã áp bằng đúng tập file trên đĩa (không thiếu, không thừa); SHA256 ghi trong `schema_migrations` của từng file bằng SHA256 của file, tính như `migrate.py` tính (`hashlib.sha256(f.read_bytes())`; `migrate.py` không có hàm riêng cho việc này).
  - (a) là ý định gốc của test và giữ nguyên. Tên test, fixture và marker không đổi.
- **Không đổi kết quả.**
  - Nhãn m16_5 vẫn `M16_5_FAIL`; G6 và G7 của m16_5 vẫn FAIL; `m16_5_gate_result.json` không sửa.
  - Kết quả gate của m16_4 và A1 không đổi.
  - pytest dưới đây chỉ để kiểm sau sửa: không phải gate, không thay G6 hay G7.
- **Report.**
  - Chỉ sửa `reports/m16_5_report.md`: `screens/` thành `../artifacts/results/m16_5/screens/`.
  - `artifacts/results/m16_5/m16_5_report.md` giữ nguyên, vì từ thư mục đó `screens/...` trỏ đúng ảnh. Hai bản chỉ khác nhau ở đường dẫn ảnh.
  - `reports/` bị gitignore, nên file được thêm bằng `git add -f` như `reports/m16_4_report.md`.
- **Grep `tests/` tìm tên migration viết cứng.** Không có test nào khác hỏng vì có thêm migration:
  - `tests/db/test_model_score.py:34` kiểm `"004_model_score.sql" in got` (là phần tử của tập, không phải bằng tập).
  - `tests/db/test_mv_node_part.py:17-18` (`M16_4_SHA`) chỉ so SHA256 của `001` và `002`.
  - `tests/db/test_schema.py:49,51` dùng `002_views.sql` làm file mẫu để sửa trong `test_migrate_stops_when_an_applied_file_changed`.

### Kiểm sau sửa (25/11, HEAD `304f4d5`, `Start-Process`, hai lượt tuần tự, mỗi lượt một lần)

Không phải gate; không thay G6 hay G7 của m16_5; không ghi vào `m16_5_gate_result.json`. Log: `D:\m16_5_fix\pytest_log.txt`.

| Lượt | RAM trống trước lượt | passed | failed | errors | skipped | Thời gian |
| --- | --- | --- | --- | --- | --- | --- |
| 1. không đặt `LEWS_DB_URL` (`no_db.xml`) | 3 386 MB | 428 | 0 | 0 | 65 | 173,67 s |
| 2. `LEWS_DB_URL` = `lews` cổng 5433 (`with_db.xml`) | 3 799 MB | 493 | 0 | 0 | 0 | 587,27 s |

- Không lượt nào hết bộ nhớ, không có `INTERNALERROR`, không chạy lại.
- Trước lượt 2, `pg_ctl status`: `server is running (PID: 33488)`.
- `test_migrate_twice_applies_nothing_the_second_time` bị bỏ qua ở lượt 1 (marker `pg`) và PASS ở lượt 2.
- Sau lượt 2, số dòng `lews`: `mv_node_part` 243 478, `model_score` 30 816.
