# m16_4 report: CSDL PostgreSQL và Docker Compose cho dashboard thử nghiệm

**G1, G2, G3, G5, G6 PASS; G4 FAIL** (3/4 trang ở chế độ PostgreSQL mở chậm hơn 5 s). CSDL là bản nạp có kiểm của gói m16_1 (15 bảng, 2 view), không tính bộ báo, mức hay ngưỡng nào; parquet có SHA256 vẫn là nguồn gốc. Lần chạy chính thức một lần (không Docker, PostgreSQL 16.15 cổng 5433), G6 chạy lại một lần sau khi tạm dừng PG18 chiếm cổng 5432 (D16, D17).

- **Gate:**
  - G1: số dòng mọi bảng bằng plan mục 2; `v_node_timeline` 697 366 dòng; migrate lần 2 không áp gì; nạp 2 lần cùng nội dung (146,7 s mỗi lần).
  - G2: 28/28 mục trùng, 0 ô lệch: timeline 20 tổ hợp (cùng 42 cột, thứ tự dòng, kiểu; gói có 42 cột, không phải 43, D1), `options`, `sites` ×3, `truth`, `milestones`, `durations`, `v_level_durations` = `m16_1_level_durations.csv`.
  - G3: 71 ràng buộc đã kiểm; 6 dòng sai (provenance lạ, mức lạ, ô lệch lưới, nút không tồn tại, nút và vị trí khác kịch bản, truth không `SIMULATED`) bị từ chối đúng SQLSTATE; kết nối dashboard chỉ đọc (ghi trả 25006).
  - **G4 FAIL** (bảng dưới; D14, D15). G5: không có `LEWS_DB_URL` 382 PASS, 51 bỏ qua; có: 433 PASS; smoke PASS.
  - G6: clone sạch, `docker compose up -d --build` 118,7 s, `loader` thoát 0, `pytest tests/db -m pg` trong container 51 PASS, `/_stcore/health` = `ok`. Lần đầu FAIL vì cổng (D16).
- **Căn cứ:** plan `7a56c97`, deviation D1–D17. Dev trên `lews_dev` (MCC_S1, 1 tổ hợp) 2 lần, rồi đo trang và tối ưu đọc timeline (4,0 s → 1,4–2,1 s mỗi lát `TT_2017`, D14).

**Số dòng:** `scenario` 3 · `qc_config` 2 · `run` 10 · `site` 6 · `node` 6 · `placement` 12 · `sensor` 24 · `reading` 260 012 · `node_rain` 56 736 · `qc_result` 520 024 · `node_state` 243 478 · `site_level` 680 832 · `episode` 63 · `milestone` 14 · `model_truth` 5 136.

**Thời gian mở trang** (giây, `run_m16_2_screens.screens`, cùng lần chạy, máy Quynh; giới hạn 5 s):

| Chế độ | Bản đồ | Nút | Phát lại | Về hệ thống | Phát lại, mốc 6 | Bản đồ MCC_S1 | Nút MCC_S1 | Nút PUKRONGTA | Mở lần đầu |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| parquet | 3,31 | 4,73 | 3,63 | 2,12 | 3,53 | 2,89 | 2,36 | 3,68 | 7,22 |
| PostgreSQL | **5,38** | **5,24** | **6,35** | 2,60 | 3,57 | 3,44 | 2,74 | 4,86 | 6,67 |

- Phần thêm là đọc lát `TT_2017` (1,4–2,1 s); trang Phát lại đọc hai lát. Máy hôm nay chậm hơn lúc m16_2 đo (trang Nút parquet 4,73 s so với 3,27 s). Chưa thêm chỉ mục hay materialized view (cần Quynh quyết, D15).

**Cách chạy** (từ gốc repo):
- Docker: chép `.env.example` thành `.env`, đặt `POSTGRES_PASSWORD`; `docker compose up -d --build`; mở `http://127.0.0.1:8501`. `docker compose down -v` xóa dữ liệu. Cổng 5432 và 8501 trên máy phải trống.
- Không Docker: PostgreSQL 16, đặt `LEWS_DB_URL=postgresql+psycopg://…`, `pip install -e ".[dashboard,db]"`, `python -m src.db.migrate`, `python -m src.db.load`, `streamlit run src/dashboard/app.py`. Bỏ `LEWS_DB_URL` thì dashboard đọc parquet như m16_2.
- ERD và từ điển dữ liệu: `m16_4_erd.mmd`, `m16_4_data_dictionary.md` (sinh từ catalog và `COMMENT ON`).

**Giới hạn** (plan mục 6, nguyên văn):

- CSDL chỉ chứa gói m16_1: 3 kịch bản, một mùa mỗi kịch bản. Không nạp dữ liệu m14_x hay HYDRUS thô.
- Không REST API, đăng nhập, phân quyền nhiều người dùng, ghi dữ liệu thời gian thực, TimescaleDB, Kubernetes hay triển khai lên cloud. Chỉ thêm khi GVHD yêu cầu, và là milestone mới.
- Thời gian mở trang đo trên một máy; không phải phép thử tải.
- Mức ghép là trạng thái hiển thị của prototype, không phải cảnh báo; banner và quy tắc chữ cấm của m16_2 giữ nguyên.

Prototype thử nghiệm, không tuyên bố vận hành.
