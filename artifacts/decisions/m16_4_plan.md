# m16_4 plan: cơ sở dữ liệu PostgreSQL và triển khai bằng Docker Compose

Ngày: 2026-11-23. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m16_4_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `5a05150` (sau m16_2). Bản thiết kế: kế hoạch ĐATN (Claude Doc, 23/11), mục m16_4; Quynh chọn PostgreSQL và Docker ngày 23/11. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA mới.

Không sửa: gói m16_1 (`artifacts/results/m16_1/`, `results/m16_1/`); kết quả và script của mọi milestone trước; `src/` ngoài `src/dashboard/` và gói mới `src/db/`; ngưỡng, ma trận, dict QC, `config/warning_config.yaml`. Không có bộ báo, mức hay ngưỡng nào được tính trong CSDL: CSDL chỉ lưu giá trị m16_1 đã tính, và các view chỉ nối và đếm.

Provenance: giữ nguyên nhãn của gói m16_1 trên từng dòng (`SIMULATED_SENSOR`, `THIRD_PARTY_SENSOR`, `HISTORICAL_REMOTE_SENSING`, `HISTORICAL_EVENT`; FS của HYDRUS là `SIMULATED`). CSDL là bản nạp có kiểm của gói m16_1; parquet có SHA256 vẫn là nguồn gốc.

## 0. Vì sao có m16_4

Hệ thống hiện lưu mọi thứ trong parquet và manifest. Dashboard (m16_2) đọc thẳng `m16_1_timeline.parquet` (697 366 dòng, 43 cột, mỗi dòng lặp giá trị nút qua 3 vị trí và 4 cấu hình). m16_4 thêm lớp lưu trữ quan hệ đã chuẩn hóa, một lớp repository để dashboard không phụ thuộc nơi chứa dữ liệu, và cách dựng cả hệ thống bằng một lệnh. Mục tiêu là phần thiết kế hệ thống của ĐATN (ERD, từ điển dữ liệu, ràng buộc, chỉ mục, sơ đồ triển khai), không phải kết quả khoa học mới. Mọi con số dashboard hiện phải giữ nguyên.

Đã kiểm trên gói m16_1 trước khi viết plan (đọc, không sửa):
- giá trị 20/40/60 cm, nghiêng, mưa 10 phút và 72 h giống nhau ở mọi (QC, quy tắc, vị trí) của cùng nút và ô thời gian;
- cờ QC và health chỉ phụ thuộc cấu hình QC; điểm số, alarm, `health_ok`, lớp thời gian chỉ phụ thuộc (kịch bản, QC, quy tắc, nút, ô);
- `level` chỉ có khi có vị trí; Pukrongta không có vị trí;
- 65 003 (nút, ô 10 phút); 130 006 (nút, ô, QC); 243 478 (kịch bản, QC, quy tắc, nút, ô); 680 832 dòng có vị trí; `m16_1_episodes.csv` 63 dòng, `m16_1_milestones.csv` 14, `m16_1_level_durations.csv` 504, `m16_1_truth.parquet` 5136.

## 1. Công nghệ (chốt trước)

- PostgreSQL 16. Python: `psycopg[binary]` 3 và SQLAlchemy 2 Core (không ORM). Phiên bản ghim, phát hành ít nhất 2 tuần trước 2026-12-01, thêm vào extra `db` của `pyproject.toml` và `requirements.txt`.
- Lược đồ viết bằng file SQL đánh số trong `db/migrations/` (`001_init.sql` bảng, ràng buộc, chỉ mục, `COMMENT ON` tiếng Việt; `002_views.sql` view). `src/db/migrate.py` áp các file theo thứ tự và ghi `schema_migrations(version, sha256, applied_at)`; một file đã áp mà SHA256 đổi thì dừng. Không dùng Alembic.
- Kết nối qua biến `LEWS_DB_URL` trong `.env` (không commit). Không đặt biến thì dashboard đọc parquet đúng như hiện tại.
- Dashboard kết nối với `default_transaction_read_only = on`: dashboard không ghi được vào CSDL.

## 2. Lược đồ (chốt trước)

Khóa chính in đậm. Mọi thời điểm là `timestamptz` UTC. Giá trị thiếu là `NULL` (gói m16_1 ghi NaN); dòng có giá trị thiếu vẫn được giữ, đúng hợp đồng cảm biến (invariant 6).

| Bảng | Khóa | Nội dung | Số dòng dự kiến |
| --- | --- | --- | --- |
| `scenario` | **`scenario_id`** | `TT_2017`, `MCC_S1`, `PUKRONGTA`; `source_scenario`, `transmission`, `rain_source`, `rain_provenance` | 3 |
| `qc_config` | **`qc_config_id`** | `PLACEHOLDER_UNCALIBRATED`, `CALIBRATED_THIRD_PARTY_M12_30` | 2 |
| `run` | **`run_id`** | (kịch bản, QC, quy tắc `w1`/`wsr`), `milestone` = `m16_1`, `stage`, SHA256 manifest gói, commit | 10 |
| `site` | **`site_id`** | thuộc kịch bản; lon, lat, `spatial_class`, `outside_training_domain`, `spatial_provenance` (từ `m16_1_sites.geojson`) | 6 |
| `node` | **`node_id`** | thuộc kịch bản; `provenance` | 6 |
| `placement` | **(`node_id`, `site_id`)** | nút đặt ở vị trí nào | 12 |
| `sensor` | **`sensor_id`** | thuộc nút; kênh `20`/`40`/`60`/`tilt`, độ sâu (cm), đơn vị | 24 |
| `reading` | **(`sensor_id`, `ts_utc`)** | giá trị đo | 260 012 |
| `node_rain` | **(`node_id`, `ts_utc`)** | mưa 10 phút, mưa 72 h | 56 736 |
| `qc_result` | **(`qc_config_id`, `sensor_id`, `ts_utc`)** | cờ QC, health của kênh | 520 024 |
| `node_state` | **(`run_id`, `node_id`, `ts_utc`)** | `ws_xt60`, `ws_M`, `ws_score`, điểm và alarm W1/W3/WSR, `rain_ok`, `health_ok`, `temporal_class` | 243 478 |
| `site_level` | **(`run_id`, `node_id`, `site_id`, `ts_utc`)** | mức ghép | 680 832 |
| `episode` | **`episode_id`** | đợt báo và đợt FS < 1 (`m16_1_episodes.csv`) | 63 |
| `milestone` | **`milestone_id`** | mốc phát lại (`m16_1_milestones.csv`) | 14 |
| `model_truth` | **(`node_id`, `ts_utc`)** | FS theo giờ của mô hình, `is_t_fs`, `provenance` = `SIMULATED` | 5136 |

Ràng buộc:
- khóa ngoại đầy đủ; `placement` và `site_level` cùng kịch bản với nút (kiểm bằng khóa ngoại kép hoặc trigger, ghi trong deviation nếu chọn trigger);
- CHECK: `node.provenance` thuộc 5 nhãn của invariant 4; `model_truth.provenance` = `SIMULATED`; `rule` ∈ {`w1`, `wsr`}; mức ∈ mã trong `warning_config.yaml`; `temporal_class` ∈ {`Low`, `Medium`, `High`, `UNKNOWN`}; cờ QC và health thuộc tập nhãn của `src/iot/quality` và `src/iot/health`; `spatial_class` ∈ {`High`, `Medium`, `Low`}; `ts_utc` của `reading`, `qc_result`, `node_state`, `site_level` nằm đúng lưới 10 phút;
- test so các danh sách CHECK với nguồn của chúng (`warning_config.yaml`, code QC và health), để lược đồ không lệch khỏi code.

View (chỉ nối và đếm):
- `v_node_timeline`: dựng lại đúng 43 cột của `m16_1_timeline.parquet`, cùng tên, cùng thứ tự; Pukrongta ra một dòng mỗi ô với `site_id` NULL và `spatial_class` = `NONE`, như gói.
- `v_level_durations`: số ô và số giờ của mỗi mức theo (kịch bản, QC, quy tắc, nút, vị trí), gồm mức có 0 ô; phải trùng `m16_1_level_durations.csv`.

Chỉ mục: khóa chính đã phủ truy vấn timeline theo (run, nút, thời gian). Thêm chỉ mục chỉ khi G4 không đạt, ghi deviation.

## 3. Code (chốt trước)

- `src/db/`: `connection.py` (engine từ `LEWS_DB_URL`), `migrate.py`, `load.py`, `docs.py`.
  - `load.py`: kiểm SHA256 gói m16_1 bằng `data.verify()`; kiểm các tính chất của mục 0 trước khi chuẩn hóa (giá trị lặp giống hệt; sai thì dừng, không chọn một bản); chuẩn hóa; nạp bằng `COPY` trong một giao dịch (xóa dữ liệu cũ, nạp, đếm, commit). Chạy hai lần cho cùng kết quả.
  - `docs.py`: sinh `m16_4_erd.mmd` (Mermaid `erDiagram`) và `m16_4_data_dictionary.md` từ catalog của PostgreSQL và `COMMENT ON`, để chương 3 lấy thẳng.
- `src/dashboard/repository.py`: giao diện `Repository` với các hàm đọc bảng mà các trang dùng (`options`, `timeline`, `sites`, `truth`, `milestones`, `durations`); `ParquetRepository` gói code đọc hiện có; `PostgresRepository` truy vấn view và bảng bằng SQLAlchemy Core, đổi NULL về NaN hoặc `<NA>` như kiểu của gói; `get_repository()` chọn theo `LEWS_DB_URL`.
- `src/dashboard/data.py`: các hàm đọc bảng gọi `get_repository()`, giữ nguyên tên và chữ ký. Các trang (`views/`) không đổi. File tĩnh (`m16_1_map.png`, `map_bounds`, `experiment_config`, report) vẫn đọc từ file.
- `experiments/dashboard/m16/run_m16_4_db.py`: chạy migrate, load, các gate và ghi `results/m16_4/`.

## 4. Docker Compose (chốt trước)

`docker-compose.yml`, `Dockerfile`, `.dockerignore` ở gốc repo. Ba service:
- **`db`:** image `postgres:16.x` ghim đúng tag (ghi digest vào `m16_4_environment.json`), volume có tên cho dữ liệu, healthcheck `pg_isready`, mật khẩu từ `.env` (compose báo lỗi nếu thiếu, không có mật khẩu mặc định).
- **`loader`:** dựng từ `Dockerfile`, chạy một lần `migrate` rồi `load`, chỉ bắt đầu khi `db` healthy, `restart: "no"`.
- **`dashboard`:** dựng từ `Dockerfile` (`python:3.12.x-slim` ghim, cài extra `dashboard` và `db`), chạy Streamlit, chỉ bắt đầu khi `loader` kết thúc thành công; mount `artifacts/` chỉ đọc.

Cổng chỉ mở trên máy: `127.0.0.1:5432` và `127.0.0.1:8501`. Trong container Streamlit nghe `0.0.0.0` (ghi đè `.streamlit/config.toml` bằng tham số dòng lệnh), còn phía máy chủ chỉ có localhost, nên chính sách chỉ chạy cục bộ của m16_2 vẫn giữ. Cập nhật `.env.example` với `POSTGRES_PASSWORD` và `LEWS_DB_URL` mẫu. Không đưa `data/`, `results/`, `.venv/`, `.git/` vào image.

Chạy không Docker vẫn được: PostgreSQL 16 cài tay, đặt `LEWS_DB_URL`, chạy `run_m16_4_db.py`; hoặc bỏ biến để đọc parquet.

## 5. Gate

- **G1:** số dòng mọi bảng bằng cột "số dòng dự kiến" ở mục 2; `v_node_timeline` có 697 366 dòng.
- **G2:** với mọi (kịch bản, QC, quy tắc, nút) có trong gói (20 tổ hợp), `PostgresRepository.timeline()` bằng `ParquetRepository.timeline()` (cùng cột, cùng thứ tự dòng, so NaN-aware, 0 lệch); `options`, `sites`, `truth`, `milestones`, `durations` cũng bằng nhau; `v_level_durations` trùng `m16_1_level_durations.csv`.
- **G3:** không vi phạm khóa ngoại hay CHECK sau khi nạp; test chèn dòng sai (provenance lạ, mức lạ, ô lệch lưới, nút không tồn tại) bị từ chối, trong giao dịch rollback; dashboard không ghi được (giao dịch chỉ đọc).
- **G4:** mỗi trang mở trong ≤ 5 s ở chế độ PostgreSQL trên máy Quynh, đo bằng cách đo thời gian của m16_2 (`run_m16_2_screens.py`).
- **G5:** `pytest tests/` PASS khi không đặt `LEWS_DB_URL` (toàn bộ test hiện có không đổi kết quả) và khi đặt (thêm test có marker `pg` trong `tests/db/`, marker đăng ký trong `tests/conftest.py`, tự bỏ qua khi không có biến); smoke test PASS.
- **G6:** trên một bản clone sạch: tạo `.env` từ `.env.example`, `docker compose up -d --build` dựng xong, `loader` thoát mã 0, G1–G2 PASS khi chạy bên trong container `dashboard`, và `http://127.0.0.1:8501/_stcore/health` trả `ok`. Ghi thời gian dựng.
- Mọi kiểm thứ tự trong log dùng bộ đếm tăng dần, không dùng `time.time()`.

Dev: CSDL `lews_dev`, chỉ `MCC_S1` một tổ hợp (QC placeholder, `wsr`), kiểm migrate, load, G2 trên tổ hợp đó và G3. Rồi ghi deviation, commit, chạy chính thức một lần (không Docker), sau đó G6.

## 6. Giới hạn và ngoài phạm vi (chốt trước)

- CSDL chỉ chứa gói m16_1: 3 kịch bản, một mùa mỗi kịch bản. Không nạp dữ liệu m14_x hay HYDRUS thô.
- Không REST API, đăng nhập, phân quyền nhiều người dùng, ghi dữ liệu thời gian thực, TimescaleDB, Kubernetes hay triển khai lên cloud. Chỉ thêm khi GVHD yêu cầu, và là milestone mới.
- Thời gian mở trang đo trên một máy; không phải phép thử tải.
- Mức ghép là trạng thái hiển thị của prototype, không phải cảnh báo; banner và quy tắc chữ cấm của m16_2 giữ nguyên.

## 7. Đầu ra

Code và cấu hình: `db/migrations/`, `src/db/`, `src/dashboard/repository.py`, thay đổi nhỏ ở `src/dashboard/data.py`, `tests/db/`, `tests/dashboard/test_repository.py`, `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, extra `db`.

`results/m16_4/`:
- `m16_4_row_counts.csv`, `m16_4_parity.csv`, `m16_4_page_timing.csv`, `m16_4_docker_build.txt`;
- `m16_4_erd.mmd`, `m16_4_data_dictionary.md`;
- `m16_4_gate_result.json`, `m16_4_environment.json` (phiên bản PostgreSQL, digest image, phiên bản thư viện), `m16_4_experiment_config.json`, `m16_4_run_log.txt`;
- `m16_4_report.md`, tối đa 1 trang, tiếng Việt: gate, số dòng, thời gian trang, cách chạy.

Mirror sang `artifacts/results/m16_4/`, `artifacts/gates/`, `reports/`. Cập nhật `README.md` (dòng M16, và dòng "Not used" vì CSDL và Docker nay có dùng), `CLAUDE.md` (mục `src/db`, `src/dashboard/repository.py`, Docker) và `config/project.yaml`.
