# m16_9 deviations

## D1 (2026-12-15): bỏ phạm vi "Quanh các nút", trang Bản đồ chỉ còn toàn tỉnh

Sau khi PR #104 merge, Quynh hỏi khung "Quanh các nút" có tác dụng gì khi chỉ thấy các ô pixel. Ở khung ~1 km, nền là ảnh giảm 4× (ô ~125 m), không có bản đồ nền, và lớp của nút lấy từ raster gốc 30 m nên có thể khác màu ô bên dưới; màu lớp còn trùng màu mức (m16_1 D7). Quynh chọn "Bỏ hẳn khung quanh nút" (thẻ quyết định, 15/12 05:03 UTC).

Thay đổi so với plan mục 1: bỏ nút chọn `map_scope`, bỏ `ui.MAP_SCOPES`, `ui.NODE_PAD`, `ui.map_extent` và hình chữ nhật khung nút. Trang Bản đồ luôn mở ở `bounds_folium` của `m16_1_map_bounds.json`; vị trí nút vẫn là chấm nhỏ màu mức ghép, tooltip ghi lớp nhạy cảm (raster 30 m) và mức; mức của từng vị trí đọc ở bảng bên phải. Giữ `LayerControl`, chú giải và câu "không phải mức cảnh báo".

Gate thay theo: G1 trang dựng không lỗi ở `MCC_S1`, `TT_2017`, `PUKRONGTA` dừng như cũ, không còn radio `map_scope`; G2 giữ nguyên; G3 mọi vị trí nút nằm trong `bounds_folium`; G4 giữ nguyên. Mất hình minh hoạ "cùng chuỗi đo, khác lớp → khác mức" trên bản đồ; bảng "Mức tại thời điểm đang chọn" vẫn cho thấy điều đó.
