# m16_4 deviations

Plan: `artifacts/decisions/m16_4_plan.md` (`7a56c97`). Base: `main` tại `6039416` (sau merge PR #54, có plan m16_4 và m16_5). Prototype thử nghiệm, không tuyên bố vận hành. Không có nội dung LSA mới.

File này được ghi ngày 2026-11-23, sau khi viết code và chạy dev trên `lews_dev`, trước lần chạy chính thức. D1–D13 do agent ghi, chưa qua duyệt. Không sửa plan, gói m16_1, `config/`, `src/` ngoài `src/dashboard/` và `src/db/`, `views/` của dashboard, script hay kết quả của milestone trước. CSDL không tính bộ báo, mức hay ngưỡng nào.

## Gói và môi trường

- **D1. Timeline có 42 cột, không phải 43.** `pq.read_schema(m16_1_timeline.parquet)` có 42 cột (không có cột index). Plan mục 2 và gate ghi "43 cột". `v_node_timeline` trả đúng 42 cột của gói, cùng tên, cùng thứ tự; G2 so tên, thứ tự và kiểu từng cột.
- **D2. PostgreSQL 16 không Docker.** Máy có PostgreSQL 18.3 (dịch vụ `postgresql-x64-18`, cổng 5432, mật khẩu không biết), không có bản 16. Bản dùng cho dev và lần chạy chính thức là gói binaries EDB `postgresql-16.15-2-windows-x64-binaries.zip` (SHA256 `840b9d26…ecf115`), `initdb` vào `D:\lews_pg16\data` (`scram-sha-256`, `--locale=C`, `timezone = 'UTC'`), cổng **5433**, chỉ `localhost`, không cài dịch vụ. Ổ C: chỉ còn khoảng 5 GB nên binaries, dữ liệu và bản clone của G6 nằm trên D:. CSDL `lews_dev` (dev, test) và `lews` (chính thức), chủ `lews`.
- **D3. Phiên bản.**
  - Thư viện: `psycopg[binary]==3.3.8` (4/11/2026), `SQLAlchemy==2.1.8` (4/11/2026). Chọn theo quy tắc chặt hơn: phát hành ít nhất 2 tuần trước ngày làm (23/11), tức trước 9/11; plan chỉ đòi trước 17/11. `pip --dry-run`: chỉ thêm 3 gói, không nâng cấp gói nào.
  - Image: `postgres:16.15` (tag `16.16` mới đẩy ngày 19/11, chưa đủ 2 tuần), `python:3.12.16-slim`. Digest ghi vào `m16_4_environment.json` ở G6.
- **D4. `.env` chưa có trong `.gitignore`.** Dòng `.venv` không che `.env`. Đã thêm `.env` vào `.gitignore`. `.env.example` thêm `POSTGRES_PASSWORD=change_me` và `LEWS_DB_URL` mẫu (để dạng chú thích, vì đặt biến này là chuyển dashboard sang PostgreSQL).

## Lược đồ (plan mục 2)

- **D5. Cột thêm và đổi tên.** Plan nêu nội dung bảng, không nêu đủ cột. Các cột thêm đều là giá trị của gói hoặc cột kỹ thuật:
  - `scenario_id` trong `placement`, `node_state`, `episode`, `milestone`: để kiểm "cùng kịch bản" bằng **khóa ngoại kép** (`(node_id, scenario_id)` → `node`, `(run_id, scenario_id)` → `run`, `(site_id, scenario_id)` → `site`), không dùng trigger. `site_level` nối với `node_state` (run, nút, ô) và `placement` (nút, vị trí), nên cũng cùng kịch bản.
  - `site`: thêm `class_code`, `raster_row`, `raster_col`, `distance_km` để dựng lại `m16_1_sites.geojson` (G2 `sites`).
  - `sensor`: `sensor_id` = `<node_id>:<contract_sensor>`; `contract_sensor` (`soil_moisture_20cm` …, `rotation_x` cho nghiêng, như `node_state.TILT_SENSOR`); đơn vị đọc từ `config/sensor_contract_v2.yaml` (`percent_raw`, `degrees`).
  - `run`: `run_id` 1–10 theo thứ tự xuất hiện đầu tiên trong timeline; `pack_manifest_sha256` (SHA256 của `m16_1_mirror_manifest.json`); `pack_git_commit` = `git_head` trong `m16_1_environment.json` (`f0a50ae…`), vì trong container không có `.git`.
  - `qc_config.source`: nơi định nghĩa dict (`src/iot/quality/thresholds.py: <tên>`).
  - `model_truth`: giữ mọi cột của `m16_1_truth.parquet` (cột `run` đổi thành `hydrus_run`, để không lẫn với bảng `run`).
  - Đổi tên để khỏi phải đặt trong ngoặc kép hoặc trùng từ khóa: `ws_M` → `ws_m`, `milestone` → `milestone_code`, `window` → `window_rule`, `bin_timestamp_utc` → `bin_ts_utc`. View và repository đặt lại tên của gói.
  - `episode_id`, `milestone_id` = số thứ tự dòng trong CSV (từ 1), để giữ thứ tự file. Đợt FS < 1 có `run_id` NULL (gói ghi QC `n/a (model output)`, quy tắc trống); CHECK `(kind = 'FS_LT_1') = (run_id IS NULL)`.
  - Chuỗi thời gian của CSV và truth (`t_fs_utc`, `bin_timestamp_utc`, `start_utc`, `end_utc`) lưu `timestamptz`, repository định dạng lại đúng chuỗi của gói.
- **D6. Danh sách CHECK và nguồn** (`tests/db/test_schema.py`):
  - provenance: 5 nhãn đọc từ dòng invariant 4 của `CLAUDE.md`. `src/common/provenance.ProvenanceTag` chỉ có 4 nhãn kiểu cũ (`PHYSICAL_SENSOR`, không có `THIRD_PARTY_SENSOR`) nên không dùng làm nguồn;
  - health: `HEALTH_STATES` của `src/iot/health` cộng `MISSING` (`node_state.MISSING_ROW`, ô không có dòng pipeline), vì gói có `MISSING` ở cả 4 kênh;
  - mức: 7 mã của `warning_config.yaml`, gồm `SPATIAL_UNKNOWN` (`m16_1_level_durations.csv` có mức này với 0 ô);
  - quy tắc: khóa `medium_by_rule` của `warning_config.yaml`; lớp thời gian và lớp không gian: `temporal_classes`, `spatial_classes` trừ `UNKNOWN`;
  - lưới 10 phút: `mod(extract(epoch FROM ts_utc), 600) = 0`, thêm cho cả `node_rain`.
- **D7. `v_level_durations`.** Plan không có bảng mức, nên 7 mức và thứ tự của chúng là một danh sách `VALUES` trong view (test so với `warning_config.yaml`). Số giờ = số ô / 6, tỷ lệ = số ô / tổng ô (cùng phép chia float với gói). View có thêm `run_id`, `level_rank` để sắp xếp; repository chọn 11 cột của CSV và sắp theo thứ tự của file (lần chạy, nút trước `ALL`, vị trí, nút, mức).
- **D8. Chỉ mục.** Không thêm chỉ mục nào ngoài khóa chính và `UNIQUE` (plan mục 2); thêm chỉ khi G4 không đạt.

## Code (plan mục 3)

- **D9. `load.py`.**
  - 13 kiểm trước khi chuẩn hóa: 3 tính chất "giá trị lặp giống hệt" của plan mục 0 (so bằng `drop_duplicates`, NaN bằng NaN); mức có đúng khi có vị trí; Pukrongta không có vị trí; một dòng mỗi khóa; kịch bản và provenance mỗi nút, trường mưa mỗi kịch bản, trường vị trí mỗi vị trí, `stage` mỗi lần chạy là duy nhất; cặp nút–vị trí và lớp vị trí khớp `m16_1_sites.geojson`; lưới 10 phút; với gói đầy đủ thêm 8 số đếm của plan mục 0. Sai một kiểm là dừng, không nạp gì.
  - `COPY ... FROM STDIN (FORMAT csv)` theo khối 100 000 dòng; float ghi bằng `repr` nên khứ hồi đúng từng bit (G2 kiểm). Một giao dịch: `TRUNCATE` 15 bảng, `COPY`, đếm so với khung, `ANALYZE`, commit.
  - `--dev` chỉ nạp `MCC_S1`, `PLACEHOLDER_UNCALIBRATED`, `wsr` (plan mục 5) và các dòng tham chiếu đến nó.
- **D10. Repository.**
  - `ParquetRepository` là code đọc của m16_2, chuyển nguyên từ `data.py`. `data.py` giữ tên, chữ ký và `@cache`; `data.repo()` gọi `get_repository()` (import muộn, vì repository import `data`).
  - `PostgresRepository` đọc `v_node_timeline`, `v_level_durations` và các bảng bằng SQLAlchemy Core, rồi ép kiểu về kiểu của gói (`string`, `boolean`, `float64`, `datetime64[ns, UTC]` cho timeline; `str`, `int64`, `bool`, `datetime64[us, UTC]` cho truth và CSV). Sắp theo `COLLATE "C"` (thứ tự của Python).
  - Kết nối của dashboard: `-c default_transaction_read_only=on -c TimeZone=UTC`. `app.py` vẫn ghi "no database" trong docstring; không sửa vì chỉ được đổi phần đọc dữ liệu trong `data.py`.
- **D11. Test và chạy.**
  - `tests/db/conftest.py`: mỗi phiên pytest migrate và nạp đầy đủ gói một lần vào CSDL của `LEWS_DB_URL`, rồi test "nạp hai lần" nạp lần nữa. Nên `pytest` có `LEWS_DB_URL` ghi đè CSDL đó (cùng nội dung).
  - So nội dung hai lần nạp: (số dòng, tổng `hashtextextended(dòng::text, 0)`) của từng bảng.
  - G3: 6 dòng sai, mỗi dòng trong một giao dịch rollback, kiểm đúng SQLSTATE (23514 CHECK, 23503 khóa ngoại): provenance lạ, mức lạ, ô lệch lưới, nút không tồn tại, nút và vị trí khác kịch bản, truth không `SIMULATED`. Ghi vào CSDL qua kết nối của dashboard trả 25006 (`read_only_sql_transaction`).
  - `run_m16_4_db.py` dùng lại `screens`, `run_pytest`, `junit_cases` của `run_m16_2_screens.py` (G4 đo cả hai chế độ, ảnh chụp ở thư mục tạm, không giữ; pytest chạy lại tối đa 3 lần chỉ khi crash, m16_1 D12) và danh sách dòng sai của `tests/db/test_load.py`.

## Docker (plan mục 4)

- **D12. Image.** `Dockerfile` không cài phụ thuộc gốc của `pyproject.toml` (xgboost, lightgbm, shap, geopandas …), vì dashboard và `src/db` không import chúng. Cài pandas 3.0.2, numpy 2.4.4, pyarrow 25.0.1, PyYAML 6.0.3, pytest 9.1.1 (đúng bản của `.venv` đã dựng gói và chạy m16_2), rồi extra `dashboard` và `db` đọc từ `pyproject.toml`. `.dockerignore` là danh sách cho phép: `src/`, `db/`, `config/`, `.streamlit/`, `tests/conftest.py`, `tests/db/`, `CLAUDE.md` (nguồn nhãn provenance của test). `artifacts/` được mount chỉ đọc cho `loader` và `dashboard`. Hai service dùng chung image `lews-app:m16_4`. Container chạy bằng root (không đổi người dùng).

## Dev (plan mục 5)

- **D13. Dev trên `lews_dev`.** Ra scratchpad, đã xóa.
  - Dev 1 (`--stage dev`): migrate 2 lần (lần 2 không áp gì), nạp 2 lần cùng nội dung (31,5 s mỗi lần), G1, G2 (3 nút: 25 920 dòng, 42 cột, 0 ô lệch; `sites`; `v_level_durations` 84 dòng) PASS; G3 FAIL: ca "truth không `SIMULATED`" là `UPDATE` trên `model_truth` rỗng (bản dev không có `TT_2017`). Đổi thành `INSERT` (CHECK chạy trước khóa ngoại).
  - Trước dev 1, so thử: thứ tự dòng của `durations` lệch (nút trước vị trí); sửa thứ tự (D7).
  - Dev 2: G1–G3 PASS.
  - `pytest tests/db tests/dashboard/test_repository.py` với `LEWS_DB_URL` = `lews_dev` (nạp đầy đủ gói): 54 PASS, gồm G2 cả 20 tổ hợp.
- **D14. Tốc độ đọc timeline ở chế độ PostgreSQL** (đo ở dev, trước lần chạy chính thức; G4 chưa chạy).
  - Đo trang bằng `run_m16_2_screens.py --stage view` trên `lews_dev`: Bản đồ 10,4 s, Nút 5,8 s, Phát lại 11,3 s. Lát `TT_2017` (92 448 dòng × 42 cột) mất 4,0 s (parquet 0,13 s).
  - Nguyên nhân 1: view nối `sensor` với `node_state` rồi mới nối `reading`/`qc_result`, nên planner băm cả bảng (8 lần). Sửa `002_views.sql` (chưa áp ở CSDL chính thức): mỗi kênh là một truy vấn con `sensor ⋈ reading` (hoặc `⋈ qc_result`) nối trái theo (nút, ô); cùng phép nối, cùng kết quả, nhưng `node_id = hằng` tới được khóa chính. Thực thi 2,0 s → 0,6 s.
  - Nguyên nhân 2: định dạng và chuyển 92 448 dòng rộng (cột nút lặp ở 3 vị trí) và tạo đối tượng Python. `PostgresRepository.timeline` giờ đọc phần nút một lần từ `v_node_timeline` (vị trí đầu), dòng mức hẹp từ `site_level`, cột vị trí từ `site`, rồi lặp phần nút cho từng vị trí bằng `merge` (không tính gì; tính chất "cột nút giống nhau ở mọi vị trí" được `load.py` kiểm và G2 so từng ô). Hai truy vấn lớn dùng `COPY (…) TO STDOUT (FORMAT csv)` qua kết nối driver của engine SQLAlchemy (vẫn chỉ đọc), giá trị tham số được psycopg trích dẫn (`sql.Literal`), CSV đọc bằng `pyarrow.csv`. Các hàm đọc khác vẫn là SQLAlchemy Core. Lát `TT_2017`: 4,0 s → khoảng 1,4–2,1 s; `MCC_S1` 0,6 s; `PUKRONGTA` 0,4–0,7 s. 20 tổ hợp vẫn trùng từng ô.
  - Đã thử và bỏ: `work_mem` lớn hơn (2,0 → 1,8 s), chuyển nhị phân (không nhanh hơn), mảng `array_agg` một dòng (như COPY), tắt hash join (chậm hơn nhiều). Không thêm chỉ mục: thời gian còn lại nằm ở 8 phép nối của view cho 30 816 ô (0,58 s) và ở chuyển dữ liệu, không ở quét bảng.
  - Đo lại (Docker Desktop tắt): Bản đồ 5,37 s, Nút 5,33 s, Phát lại 6,75 s, các trang khác 2,6–4,5 s. Cùng ngày, chế độ parquet: Bản đồ 3,40 s, **Nút 5,04 s**, Phát lại 4,23 s (m16_2 ngày 16/11: 2,80 / 3,27 / 3,37 s), nên máy hôm nay chậm hơn lúc m16_2 đo. Vì vậy G4 có thể FAIL ở lần chạy chính thức. Không thêm tối ưu ngoài plan (ví dụ materialized view); nếu G4 FAIL thì ghi deviation và báo Quynh.
  - Lần chạy chính thức tắt Docker Desktop (không cần cho bước 4), bật lại cho G6.

## Sau lần chạy chính thức (2026-11-23)

- **D15. Lần chạy chính thức: G4 FAIL.** `run_m16_4_db.py --stage official` một lần (code `7fb770b`, CSDL `lews` mới, Docker Desktop tắt): G1, G2 (28/28 mục, 20 tổ hợp, 0 ô lệch), G3 (71 ràng buộc đã kiểm, 6 dòng sai bị từ chối đúng SQLSTATE, ghi qua kết nối dashboard trả 25006), G5 (không có `LEWS_DB_URL`: 382 PASS, 51 bỏ qua; có: 433 PASS, 0 bỏ qua; smoke PASS) đều PASS. Nạp mất 146,7 s mỗi lần.
  - **G4 FAIL** ở 3/4 trang được đo, chế độ PostgreSQL: Bản đồ 5,38 s, Nút 5,24 s, Phát lại 6,35 s, Về hệ thống 2,60 s. Cùng lần chạy, chế độ parquet: 3,31 / 4,73 / 3,63 / 2,12 s.
  - Phần thêm ở chế độ PostgreSQL là đọc lát `TT_2017` (khoảng 1,5–2 s mỗi lần, D14); trang Phát lại đọc hai lát (hai dict QC). Máy hôm nay chậm hơn lúc m16_2 đo (trang Nút parquet 4,73 s so với 3,27 s ngày 16/11).
  - Không chạy lại, không thêm chỉ mục hay materialized view. Quynh đã được báo và cho chạy tiếp bước 5 (G6). Hướng sửa nếu cần: materialized view của phần nút (một dòng mỗi lần chạy × nút × ô), hoặc nới G4; cả hai cần Quynh quyết.

- **D16. G6 FAIL vì môi trường: cổng 5432 đã bị chiếm.** `run_m16_4_db.py --stage docker` (HEAD `fca8e96`, bản clone sạch trong `D:\lews_g6`, `.env` từ `.env.example`): image dựng xong (215,9 s, digest `postgres@sha256:f9a7b9eb…029657`, `python@sha256:5e2bdb1b…4fa5b`), nhưng `docker compose up -d --build` trả mã 1 khi mở cổng của `db`, nguyên văn:

  `Error response from daemon: ports are not available: exposing port TCP 127.0.0.1:5432 -> 127.0.0.1:0: listen tcp4 127.0.0.1:5432: bind: An attempt was made to access a socket in a way forbidden by its access permissions.`

  - Nguyên nhân: dịch vụ PostgreSQL 18 của máy (`postgresql-x64-18`, `D:\PostgreSQL`) nghe `0.0.0.0:5432` (D2). Ba container dừng ở trạng thái `created`; `loader` không chạy, pytest trong container và `/_stcore/health` không thực hiện được. `docker compose down -v` đã dọn.
  - Không sửa lược đồ, code hay cổng của `docker-compose.yml` để né (plan mục 4 chốt `127.0.0.1:5432`). Agent không có quyền admin để tạm dừng dịch vụ PG18. Đã báo Quynh.
  - Sửa trong script: `loader_exit_code` ghi 0 cho container chưa từng chạy (giá trị mặc định của Docker); giờ chỉ lấy mã thoát khi `loader` ở trạng thái `exited`. Kết luận G6 FAIL không đổi.
- **D17. G6 chạy lại sau khi Quynh tạm dừng PG18: PASS.** Quynh chọn tạm dừng dịch vụ `postgresql-x64-18` (quyền admin), không đổi code hay compose. Chạy lại `--stage docker` một lần (HEAD `a7c420f`, clone sạch, `.env` từ `.env.example`): `docker compose up -d --build` mã 0 (118,7 s, có cache dựng của lần trước); `loader` thoát mã 0 (migrate 001, 002; 21 kiểm gói PASS; số dòng đúng plan mục 2); `pytest tests/db -m pg` trong container `dashboard`: 51 PASS (172,6 s, gồm G1, G2 20 tổ hợp, G3); `/_stcore/health` trả `ok`; `docker compose down -v` xong. Sau đó Quynh bật lại PG18.
