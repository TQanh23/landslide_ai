# m12_5 deviations

Plan: `artifacts/decisions/m12_5_plan.md` (`dbcd688`, merge PR #4).

## D1. Dừng m12_5 trước khi viết code (2026-10-20)

Quynh quyết định (2026-10-20) không viết bài AI4CONS theo hướng phát hiện lỗi, mà theo hướng ghép AI dự báo độ ẩm đất với cảnh báo sớm. m12_5 dừng trước khi viết code, trước khi sinh dữ liệu mô phỏng và trước khi fit mô hình nào, nên không có kết quả m12_5 nào. Phần bộ mô phỏng nút (plan m12_5 mục 1, 2) được dùng lại và mở rộng trong `artifacts/decisions/m12_7_plan.md`. Số m12_6 đã dùng cho pipeline ingestion v2 (merge trên `main`), nên bước mới là m12_7.
