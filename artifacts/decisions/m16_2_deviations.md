# m16_2 deviations

Plan: `artifacts/decisions/m16_2_plan.md` (`0dbf6bc`). Base: `main` tại `29ccc9b` (sau merge m16_1). Prototype thử nghiệm, không tuyên bố vận hành. Không có nội dung LSA mới.

File này được ghi ngày 2026-11-16, sau khi viết code, chạy app và chụp thử nhiều lần, chạy `tests/dashboard` (117 PASS), trước lần chạy gate chính thức. D1–D13 do agent ghi, chưa qua duyệt. Không sửa gói m16_1, `src/` ngoài `src/dashboard/`, `config/`, ngưỡng, ma trận hay dict QC. Dashboard không tính lại bộ báo, mức hay ngưỡng nào.

## Dữ liệu và cấu trúc

- **D1. Nguồn dữ liệu.**
  - Mặc định là bản mirror đã commit `artifacts/results/m16_1/`, để ai clone repo cũng chạy được. Biến môi trường `M16_1_DATA_DIR` đổi sang bản khác (ví dụ `results/m16_1`).
  - `data.verify` kiểm SHA256 của cả 13 file trong `m16_1_mirror_manifest.json` trước khi đọc; thiếu hoặc lệch thì `ValueError`.
  - Mỗi lát kịch bản × QC × quy tắc × nút được đọc bằng bộ lọc parquet, bọc `st.cache_data`. Cả gói không được nạp vào RAM một lần. Khóa cache không chứa thư mục, vì biến môi trường cố định trong một tiến trình.
  - `options()` tính min/max thời gian bằng `group_by` của pyarrow (0,05 s thay vì 0,3 s).
- **D2. Trang.**
  - `st.navigation` với 4 file trong `src/dashboard/views/` (không đặt tên `pages/`, để Streamlit không tự nhận dạng MPA kiểu cũ).
  - Module dùng chung: `ui.py` (banner, thanh bên, chú giải), `charts.py` (hình Plotly).
  - Trang mặc định (Bản đồ) nằm ở `/`, không ở `/ban-do`: Streamlit bỏ `url_path` của trang mặc định.
  - `app.py` import `plotly` và `folium` lúc khởi động, để lần mở trang Bản đồ đầu tiên không phải trả chi phí import.
- **D3. Smoke test.** `scratch/test_src_imports.py` gọi `get_system_status` của stub cũ. `app.py` giờ là điểm vào Streamlit (chạy khi import), nên smoke test kiểm `data.verify` (13 file) thay vào đó.
- **D4. Phụ thuộc.**
  - Cài mới: `streamlit==1.66.1` (21/10/2026), `streamlit-folium==0.27.4` (3/8/2026), `playwright==1.64.1` (22/10/2026), chromium build 1248.
  - Giữ bản đã cài sẵn: `folium==0.20.0` (16/6/2025), `plotly==6.7.0` (cũ hơn 7.1.0 của 15/9/2026). Cả hai đều phát hành trước 2/11/2026.
  - `pip --dry-run` cho thấy chỉ thêm gói, không nâng cấp gói nào. Phiên bản được ghim trong extra `dashboard` của `pyproject.toml` và trong `requirements.txt`.

## Hiển thị

- **D5. Không kết nối mạng.**
  - Folium mặc định nạp Leaflet, jQuery, Bootstrap, awesome-markers từ 4 CDN; lần chụp đầu ghi 30 request ra ngoài localhost.
  - Bản đồ giờ không có bản đồ nền (`tiles=None`). Chỉ nạp Leaflet 1.9.3 và jQuery 3.7.1 (đúng bản Folium dùng; script của Folium gọi `$`) từ `src/dashboard/static/`, qua static serving của Streamlit. Hash SRI khớp giá trị công bố (`src/dashboard/static/README.md`). Bootstrap và awesome-markers không cần, vì bản đồ không dùng icon.
  - `.streamlit/config.toml`: `localhost`, `gatherUsageStats = false`, `enableStaticServing = true`, `toolbarMode = "viewer"` (không có nút Deploy).
  - G4 ghi mọi request ra ngoài localhost. Ở các lần chụp sau khi sửa: 0 request.
- **D6. Bản đồ.**
  - Ba vị trí cách nhau dưới 60 m, nên bản đồ mở ở mức zoom vị trí.
  - Nền PNG đã giảm độ phân giải 4× (pixel khoảng 120 m, m16_1 D7), nên màu nền dưới marker có thể khác lớp 30 m của vị trí. Popup và bảng bên cạnh ghi lớp của vị trí; chú thích có nói điều này.
  - Chú giải tách "màu lớp nhạy cảm của bản đồ" và "mức của nút". Marker có viền đen dày 4 px.
- **D7. Trang Nút: chỉ thu cửa sổ vẽ, không giảm mẫu.**
  - Vẽ cả mùa `TT_2017` (30 816 ô) tạo JSON 23 MB và mất 22 s.
  - Đã sửa:
    - trục x là mili-giây epoch dạng số trên trục `date`, nên Plotly mã hóa base64;
    - y là `float32`;
    - dải là `int8`, bỏ chuỗi hover từng ô (đã có chú giải màu bên dưới);
    - đường dùng SVG khi ≤ 5 000 ô, WebGL khi dài hơn (Chromium headless vẽ WebGL bằng phần mềm).
  - Kết quả: cả mùa còn 9,3 MB.
  - Mặc định trang vẽ ±7 ngày quanh thời điểm đang chọn ở độ phân giải 10 phút đầy đủ. Công tắc "Vẽ cả chuỗi" vẽ mọi ô. Không bỏ hay gộp dữ liệu.
  - Mưa 10 phút của `TT_2017` có dạng răng lược: đó là mưa giờ đặt vào ô đầu giờ (m15_2 D3). Trang có ghi chú điều này.
- **D8. Trang Phát lại.**
  - Trang luôn dùng `TT_2017`, quy tắc `wsr`, cả hai dict QC; không dùng bộ lọc kịch bản/QC của thanh bên (có ghi trên trang).
  - Bảy mốc theo thứ tự file, chọn bằng thanh trượt. Hình vẽ cửa sổ t_FS − 96 h đến t_FS + 24 h.
  - Tỷ lệ `NODE_DEGRADED` là tỷ lệ cả mùa trong `m16_1_level_durations.csv`, như nhau ở mọi vị trí.
  - Câu về lead (72 h ở HIGH/MEDIUM từ bản đồ; LOW 7,3 / 8,8 h từ WSR) lấy số từ CSV, không gõ tay.
- **D9. Trang Về hệ thống.**
  - Câu "khoảng 92 % mùa 2017 (4 705,7 / 5 136 h)" được tính từ `m16_1_level_durations.csv`.
  - Giới hạn được trích nguyên văn lúc chạy, từ các report mirror trong `artifacts/results/` (`reports/` bị gitignore).
- **D10. Tham số URL.** `?scenario=`, `?qc=` (ở lần chạy đầu của phiên) và `?step=` (trang Phát lại), để G4 chụp đủ kịch bản. Đây chỉ là bộ lọc, không phải nhập liệu.

## Gate

- **D11. G1–G3 và G6.**
  - G1–G3 là các lớp `TestG1`, `TestG2`, `TestG3` trong `tests/dashboard/test_app.py`. Trạng thái của chúng đọc từ báo cáo JUnit của chính lần chạy G6 (`python -X faulthandler -m pytest tests/`), không chạy riêng.
    - G1: 4 trang × 20 tổ hợp hợp lệ = 80 ca.
    - G2: banner, tên dict QC, provenance trong chú thích và trong tiêu đề hình, không hình nào có cả `SIMULATED_SENSOR` và `THIRD_PARTY_SENSOR`, chữ cấm trong file và trong chữ hiển thị.
    - G3: 7 mốc × 2 dict, so với CSV bằng cách đọc lại số hiển thị.
  - AppTest chỉ đổi trang sau lần `run()` đầu tiên, nên mỗi ca chạy trang mặc định trước.
  - Danh sách chữ cấm chỉ nằm trong test, vì nếu nằm trong `src/dashboard/` thì chính nó bị quét trúng. Phép quét gồm cả file Leaflet/jQuery.
  - G6 (m16_1 D12): một lần chạy không có báo cáo JUnit (crash) không phải PASS. Khi đó pytest được chạy lại, tối đa 3 lần, và mọi lần đều được ghi. Một lần chạy trọn mà có test hỏng là FAIL, không chạy lại.
- **D12. G4, G5.**
  - Một context trình duyệt, như một người mở lần lượt các trang. Mỗi `goto` là một phiên Streamlit mới.
  - Trước khi đo có một lần mở ứng dụng không tính giờ (trang Về hệ thống, không đọc lát dữ liệu của các trang được đo). Lần mở này gánh chi phí khởi động Streamlit và import; nó mất 4,7–5,5 s ở mọi trang, kể cả trang nhẹ nhất. Thời gian của nó được ghi trong `m16_2_page_timing.csv` (dòng `cold_start`) và trong report, nhưng không thuộc gate.
  - Mỗi trang được đo vẫn đọc lát dữ liệu của chính nó khi cache còn lạnh.
  - Đo từ `goto` đến khi biểu đồ của trang hiện (Plotly `.main-svg`, lớp ảnh Leaflet trong iframe, SVG Graphviz) và app hết trạng thái chạy.
  - Ảnh: khung 1440 × 900, `device_scale_factor` 2. Vì Streamlit cuộn bên trong khối chính, có thêm một ảnh `_full` với khung nhìn kéo dài bằng chiều cao nội dung.
- **D13. Chạy thử trước gate** (thư mục scratchpad, đã xóa). 7 lần chụp ở chế độ `view`. Các lỗi tìm thấy và đã sửa:
  - "Page not found" ở `/ban-do` (D2);
  - 30 request CDN (D5);
  - trang Nút 22 s (D7);
  - iframe bản đồ trống khi thiếu jQuery (D5);
  - nhãn dải bị lược và thứ tự vị trí theo bảng chữ cái;
  - ô thời gian bị cắt chữ;
  - `nan` trong bảng mốc;
  - tiêu đề hàng độ ẩm của Pukrongta.

  Lần chụp cuối: các trang được đo 1,8–4,3 s, lần mở lạnh 5,5 s, 0 request ra ngoài. `tests/dashboard`: 117 PASS.
