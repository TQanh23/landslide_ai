# m16_4 A1: materialized view `mv_node_part`, đo lại G4

Plan: `artifacts/decisions/m16_4_plan_amendment_A1.md` (commit `d9e443a`, base `main` `14ae3a4`). Deviation: `artifacts/decisions/m16_4a1_deviations.md` (A1-D1 đến A1-D13). Lần chạy chính thức 24/11 (CSDL `lews` tạo mới, PostgreSQL 16.15 cổng 5433, không Docker). Prototype thử nghiệm, không tuyên bố vận hành; mức là trạng thái hiển thị, không phải cảnh báo.

**Nhãn: `UNDETERMINED`** (runner). A1-G4, A1-G5 và A1-G6 lần 2 cùng FAIL là trường hợp mục 4 của A1 không đặt nhãn.

| Gate | Kết quả |
|---|---|
| A1-G1 lược đồ và nạp | PASS: áp `001`–`003`, lần 2 không áp gì, SHA256 `001`/`002` bằng m16_4; `mv_node_part` 243 478 dòng, đã làm mới; nạp hai lần cùng nội dung |
| A1-G2 parity | PASS: 31/31 mục (20 lát timeline, 0 ô lệch; G2-view `EXCEPT` hai chiều 0 dòng) |
| A1-G3 ràng buộc | PASS; `REFRESH` từ kết nối dashboard → 25006 |
| **A1-G4 thời gian trang** | **FAIL** (bảng dưới) |
| **A1-G5 pytest** | **FAIL**: không `LEWS_DB_URL` 3 test `tests/pwp/` hỏng; có `LEWS_DB_URL` 1 test `tests/dashboard/test_app.py` hỏng; smoke PASS (A1-D7) |
| A1-G6 Docker | lần 1 không có kết quả (engine dừng, A1-D8); lần 2 **FAIL** (`REFRESH` hết `/dev/shm` 64 MB khi nạp lại, A1-D9); sau `shm_size: 256mb` **PASS** (`55 passed`, health `ok`, A1-D11) |

**A1-G4 là kết quả quyết định về hiệu năng.** Thời gian tới biểu đồ (s), giới hạn 5,00 s, một số đo mỗi trang:

| Trang | PostgreSQL A1 (24/11) | Parquet A1 (24/11) | PostgreSQL m16_4 (23/11) |
|---|---|---|---|
| Bản đồ | 4,92 | 4,12 | 5,38 |
| Nút | **5,35** | 6,50 | 5,24 |
| Phát lại | **5,32** | 3,97 | 6,35 |
| Về hệ thống | 2,55 | 2,04 | 2,60 |

Lát `TT_2017`/`wsr`/`HYD_TT_2017_k0` (`PostgresRepository.timeline`, 5 lần, trung vị và min–max): `CALIBRATED_THIRD_PARTY_M12_30` 1,22 s (1,19–1,38), `PLACEHOLDER_UNCALIBRATED` 1,28 s (1,17–2,17); D14 (trước A1): 1,4–2,1 s. Nạp 161,3 s và 148,4 s (m16_4: 146,7 s); `mv_node_part` 121 790 464 byte.

Kết luận cho ĐATN: chế độ PostgreSQL mở trang Nút và Phát lại chậm hơn giới hạn 5 s trên máy thử nghiệm; `mv_node_part` rút ngắn lát `TT_2017` từ 1,4–2,1 s xuống khoảng 1,2–1,3 s nhưng chưa đủ. Trong cùng lần chạy, trang Nút ở chế độ parquet (không dùng CSDL) cũng 6,50 s, tức máy lúc đo chậm hơn lúc đo m16_4; ghi lại, không dùng để bỏ số đo. Không tối ưu thêm (không A2).

**Chẩn đoán G5 (A1-D12, không phải gate).** Cùng lệnh pytest, giữ junit, 25/11: không `LEWS_DB_URL` `382 passed, 55 skipped`; có `LEWS_DB_URL` `437 passed`. Không test nào hỏng lại. Thông báo lỗi của lần chính thức không còn (runner m16_4 xóa junit), nên nguyên nhân chưa xác định. A1-G5 giữ FAIL. Số dòng `lews` sau chẩn đoán khớp 17/17 (A1-D13).

**A1-G6 và `EXPLAIN` (A1-D11).** Trong container, sau nạp và `ANALYZE`, plan của `mv_node_part` có `Gather`, `Workers Planned: 2` và 10 nút `Parallel Hash Left Join`: phù hợp giả thuyết plan song song cần bộ nhớ chia sẻ động. `/dev/shm` của `db` sau sửa: 256M. `shm_size` cũng sửa lỗi nạp lại vào volume đã có dữ liệu trong Docker của m16_4.

**Bài học.** Mục 4 của A1 chỉ đặt nhãn cho các tổ hợp gate đã lường trước; plan sau nên có nhãn mặc định cho trường hợp ngoài danh sách, và G6 nên thử nạp lại vào volume đã có dữ liệu.

**Giới hạn.** Đo trên một máy, mỗi trang một số đo, không phải phép thử tải. Docker trên Windows (WSL2), RAM trống thấp lúc chạy.
