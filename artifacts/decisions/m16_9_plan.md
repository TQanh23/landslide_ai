# m16_9 plan: hiện bản đồ mức nhạy cảm lsa2_8 toàn tỉnh trên trang Bản đồ

Ngày 2026-12-15. Plan được commit trước khi viết code và không sửa sau khi commit; deviation ghi vào `artifacts/decisions/m16_9_deviations.md`. Base: `main` tại `637032c` (sau m16_8). Quynh yêu cầu ngày 15/12 ("dashboard không hiện map phân vùng sạt lở") sau khi được báo rằng thêm code sau code freeze `6dce3d7` làm số của m16_8 không còn ứng với `main`. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5).

## 0. Vì sao

Trang Bản đồ (m16_2) đã phủ `m16_1_map.png` (lsa2_8, giảm 4×, ô ~125 m) nhưng mở ở zoom 15 và `fit_bounds` ±0,004° quanh các vị trí nút (~1 km). Ở khung đó chỉ thấy khoảng 8 × 8 ô vuông màu, không nhận ra được bản đồ phân vùng tỉnh Yên Bái. Ảnh chụp trên `637032c` (TT_2017) xác nhận điều này. Lớp nền và gói m16_1 không sai; chỉ thiếu khung nhìn toàn tỉnh.

## 1. Thay đổi (chỉ `src/dashboard/`)

- `views/map.py`: thêm nút chọn **"Phạm vi bản đồ"** (`key="map_scope"`): `Toàn tỉnh` (mặc định) và `Quanh các nút` (khung cũ của m16_2, không đổi).
  - `Toàn tỉnh`: khung = `bounds_folium` của `m16_1_map_bounds.json`; vị trí nút vẽ chấm nhỏ màu mức; một hình chữ nhật viền đen đánh dấu khung `Quanh các nút`.
  - Thêm `folium.LayerControl` để bật/tắt lớp nền (Leaflet có sẵn, không thêm JS hay CDN).
  - Tên lớp và chú giải: **"Mức nhạy cảm (LSA v2, mô hình không gian)"**; High = 10 % điểm cao nhất toàn tỉnh, Medium = 10–20 %, Low = phần còn lại (`lsa2_8_thresholds.csv`); pixel nhạt = ngoài miền huấn luyện (16,6 % diện tích hợp lệ, `lsa2_8_report.md`); trống = nước (hồ Thác Bà, sông Hồng) hoặc thiếu dữ liệu. Câu cố định: "Đây là mức nhạy cảm tương đối của địa hình, không phải mức cảnh báo và không phải xác suất sạt lở."
  - Tooltip của nút ghi cả lớp không gian của vị trí (từ raster gốc 30 m, đã có trong `m16_1_sites.geojson`) và mức ghép.
- `ui.py`: hàm thuần `map_extent(scope, feats, bounds)` trả khung `fit_bounds` và hình chữ nhật nút, để test được không cần trình duyệt.

**Không sửa:** gói `artifacts/results/m16_1/` (PNG, bounds, SHA256), `m16_1` D7 (màu lớp dùng lại màu mức), `src/` ngoài `src/dashboard/views/map.py` và `src/dashboard/ui.py`, QC, health, WSR, R7, `fuse()`, `node_temporal_states`, `config/`, `db/migrations/`, các test hiện có. Không đọc raster `.tif` trong dashboard (giữ nguyên quy tắc chỉ đọc gói).

## 2. Gate

- **G1 (dựng trang):** `tests/dashboard/test_app.py` G1–G3 PASS không sửa; trang Bản đồ dựng không lỗi ở cả hai phạm vi, với `MCC_S1` và `TT_2017`; `PUKRONGTA` vẫn dừng như cũ.
- **G2 (nhãn):** test mới `tests/dashboard/test_map_scope.py`: mặc định là `Toàn tỉnh`; chữ trên trang có "LSA v2", "không phải mức cảnh báo", "16,6"; 16,6 khớp `lsa2_8_report.md`; không chữ cấm của m16_2.
- **G3 (khung):** `map_extent("Toàn tỉnh")` = `bounds_folium`; `map_extent("Quanh các nút")` = khung ±0,004/±0,006° của m16_2; mọi vị trí nút nằm trong cả hai khung.
- **G4 (không đổi số):** `data.verify()` PASS (gói m16_1 không đổi byte).
- Thời gian trang: không đo ở đây. Sau khi merge, **chạy lại m16_8** trên `main` mới (`/mnt/project-files/prompts/m16_8_freeze_prompt.md`, máy Quynh); số của Chương 6 lấy từ lần chạy đó, commit freeze mới thay `6dce3d7`.

**Dự đoán (viết trước):** G1–G4 PASS khoảng 95 %. Thời gian trang Bản đồ gần như không đổi (cùng PNG 133 KB, chỉ khác khung nhìn), dưới 5 s khoảng 90 %.
