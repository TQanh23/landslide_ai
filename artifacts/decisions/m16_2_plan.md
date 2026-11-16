# m16_2 plan: dashboard thử nghiệm (Streamlit + Folium + Plotly)

Ngày: 2026-11-16. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m16_2_deviations.md`. Base: `main` sau khi merge m16_1. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA mới.

Không sửa: kết quả m16_1 và mọi milestone trước; `src/` ngoài `src/dashboard/`; ngưỡng, ma trận, dict QC. Dashboard không tính lại bất kỳ bộ báo hay mức nào: nó chỉ đọc `results/m16_1/` (hoặc bản mirror).

## 1. Code và chạy

- `src/dashboard/` (thay stub `app.py`): `app.py` (điểm vào), `data.py` (đọc gói m16_1, kiểm SHA256 theo manifest m16_1), một module cho mỗi trang.
- Chạy: `streamlit run src/dashboard/app.py`. Phụ thuộc thêm vào extra `dashboard` của `pyproject.toml` và `requirements.txt`, ghim phiên bản: `streamlit`, `folium`, `streamlit-folium`, `plotly`.
- Viết lại `dashboard/backend/README.md`, `dashboard/frontend/README.md`: bỏ "real-time", "emergency response teams", "LSA v1.0", FastAPI.

## 2. Bốn trang (chốt trước)

Thanh bên chung: kịch bản, cấu hình QC (mặc định `CALIBRATED_THIRD_PARTY_M12_30`, công tắc sang placeholder), quy tắc độ ẩm (mặc định `wsr`), nút, thanh trượt thời gian bước 10 phút có nút phát/tạm dừng. Tên dict QC đang dùng luôn hiện.

1. **Bản đồ:** Folium, lớp lsa2_8 (`m16_1_map.png`), nút tô theo mức ghép tại thời điểm đang chọn, popup lớp không gian, cờ ngoài miền, provenance. `PUKRONGTA` không có trên bản đồ.
2. **Nút:** Plotly nhiều tầng chung trục thời gian: độ ẩm 20/40/60 cm và M(t); mưa 10 phút và 72 h với vạch r = 80 mm; nghiêng; dải cờ QC và health; dải alarm W1/W3/WSR; dải mức ghép ở các vị trí. `TT_2017` thêm FS và vạch t_FS. `PUKRONGTA` chỉ có giá trị, QC, health.
3. **Phát lại TT 10/2017:** đi theo `m16_1_milestones.csv`, mỗi mốc một bước, có chú thích ngắn. So sánh hai cấu hình QC cạnh nhau.
4. **Về hệ thống:** sơ đồ chuỗi xử lý; bảng nguồn dữ liệu và provenance; tham số đang dùng (ρ, τ, κ, r, dict QC) và nguồn của chúng; giới hạn trích nguyên văn từ report m14_4, m15_2, m12_30, m16_1.

Quy tắc hiển thị:
- Banner cố định ở mọi trang: "Prototype thử nghiệm. Mức hiển thị không phải cảnh báo. Sự thật trong các kịch bản là FS < 1 của mô hình, không phải sạt lở thật."
- Mỗi biểu đồ ghi provenance của chuỗi nó vẽ. Không đặt chuỗi `SIMULATED_SENSOR` và `THIRD_PARTY_SENSOR` trên cùng một trục.
- Màu và tên mức lấy từ `config/warning_config.yaml`. Không dùng các chữ "real-time", "emergency", "evacuat", "báo động", "sơ tán", "khẩn cấp".
- Không có nhập liệu người dùng ngoài bộ lọc, không kết nối mạng, không cơ sở dữ liệu, không triển khai công khai.

## 3. Gate

- G1: `streamlit.testing.v1.AppTest` dựng mọi trang ở mọi tổ hợp kịch bản × QC × quy tắc mà không có exception.
- G2: test kiểm banner và nhãn provenance có mặt trên mọi trang; quét `src/dashboard/` và `dashboard/` không còn chữ cấm.
- G3: số hiển thị ở trang Phát lại (t_FS, mốc, lead, tỷ lệ `NODE_DEGRADED`) bằng số trong `m16_1_milestones.csv` và `m16_1_level_durations.csv`.
- G4: ảnh chụp mọi trang bằng Playwright headless (deviceScaleFactor 2), lưu `results/m16_2/screens/`, mirror sang `artifacts/results/m16_2/`.
- G5: thời gian mở mỗi trang ≤ 5 s trên máy Quynh với gói đầy đủ; vượt thì giảm mẫu khi vẽ (ghi deviation), không bỏ dữ liệu.
- G6: `pytest tests/` (gồm test mới trong `tests/dashboard/`) và smoke test PASS.

## 4. Đầu ra

Code `src/dashboard/`, `tests/dashboard/`; `results/m16_2/`: `m16_2_gate_result.json`, `m16_2_environment.json`, `m16_2_page_timing.csv`, `screens/`, `m16_2_report.md` (tối đa 1 trang, tiếng Việt, có ảnh). Video demo (2–5/12) là bản dự phòng cho buổi bảo vệ, không phải gate. Cập nhật dòng M16 trong `README.md` và mục `src/dashboard` trong `CLAUDE.md`.
