# m16_8: gói bằng chứng lúc code freeze

**FREEZE_EVIDENCE_COMPLETE** (gate trượt: không). Thời gian trang: **PAGE_TIME_WITHIN_5S** .

Commit `6dce3d7`, Python 3.12.7, Windows-11-10.0.26300-SP0, 16 lõi, RAM 15.7 GiB, PostgreSQL PostgreSQL 16.15 (Debian 16.15-1.pgdg13+2) on x86_64-pc-linux-gnu.

| Chế độ | Thư mục | Test | Đạt | Bỏ qua | Lỗi |
|---|---|---|---|---|---|
| parquet | tests/iot | 144 | 144 | 0 | 0 |
| parquet | tests/fusion | 83 | 83 | 0 | 0 |
| parquet | tests/temporal | 56 | 56 | 0 | 0 |
| parquet | tests/dashboard | 214 | 214 | 0 | 0 |
| parquet | tests/db | 67 | 2 | 65 | 0 |
| parquet | tests/lsa | 4 | 4 | 0 | 0 |
| parquet | tests/pwp | 63 | 63 | 0 | 0 |
| postgresql | tests/db | 67 | 67 | 0 | 0 |
| postgresql | tests/dashboard | 214 | 214 | 0 | 0 |

Tổng chế độ parquet: 631 test, 566 đạt, 65 bỏ qua, 0 lỗi.

| Chế độ | Công tắc AI | Trang | Trung vị (s) | Lớn nhất (s) |
|---|---|---|---|---|
| parquet | tắt | Về hệ thống | 1,33 | 1,35 |
| parquet | tắt | Bản đồ | 1,74 | 2,42 |
| parquet | tắt | Nút | 3,09 | 3,12 |
| parquet | tắt | Phát lại | 2,55 | 3,18 |
| parquet | bật | Về hệ thống | 1,29 | 1,39 |
| parquet | bật | Bản đồ | 1,71 | 1,71 |
| parquet | bật | Nút | 3,03 | 3,04 |
| parquet | bật | Phát lại | 2,57 | 3,04 |
| postgresql | tắt | Về hệ thống | 2,03 | 2,62 |
| postgresql | tắt | Bản đồ | 2,7 | 2,74 |
| postgresql | tắt | Nút | 3,05 | 4,31 |
| postgresql | tắt | Phát lại | 3,55 | 3,73 |
| postgresql | bật | Về hệ thống | 1,46 | 2,05 |
| postgresql | bật | Bản đồ | 2,73 | 2,73 |
| postgresql | bật | Nút | 2,68 | 2,78 |
| postgresql | bật | Phát lại | 3,75 | 3,87 |

`src/`: 57 file .py, 4054 dòng không trống.

Lịch sử giữ nguyên: m16_4 G4 (thời gian trang, PostgreSQL) FAIL, m16_4 A1 UNDETERMINED. Số ở đây đo một lần trên commit freeze, 3 vòng mỗi tổ hợp, không chạy lại sau khi thấy số. Prototype thử nghiệm, không tuyên bố vận hành.
