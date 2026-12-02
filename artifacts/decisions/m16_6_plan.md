# m16_6 plan: trang "Mô phỏng" chạy trực tiếp trên dashboard

Ngày 2026-12-02. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m16_6_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `c37ee27`. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA mới. Hạn: xong trước code freeze 20/12.

Không sửa: `src/iot/simulator/` (thứ tự rng giữ nguyên, G1 m13_1), `src/iot/quality/`, `src/iot/health/`, `src/temporal/warning/detectors.py`, `src/fusion/`, `config/`, dict QC, ngưỡng, `fuse()`; gói m16_1, m16_5; các trang hiện có (`map`, `node`, `replay`, `about`) ngoài một dòng liên kết. Không thêm detector, ngưỡng hay mô hình.

Provenance: nút là `SIMULATED_SENSOR`; mưa Markov là mô phỏng, mưa GPM là `HISTORICAL_REMOTE_SENSING`; lỗi tiêm vào là mô phỏng.

## 0. Vì sao có m16_6

Ví dụ GVHD gửi ngày 2/12 là một trang mô phỏng tương tác: chỉnh thông số, chạy theo thời gian, xem cảm biến, trạng thái và mức cảnh báo. Dashboard m16_2 chỉ phát lại gói m16_1 dựng sẵn. Code để làm việc đó đã có trong `src/` (simulator m13_1, pipeline m12_6, QC/health, detectors, `node_temporal_states`, `fuse`, `SpatialLayer`). m16_6 thêm một trang gọi chuỗi đó trực tiếp. Đây là phần hệ thống, không phải kết quả khoa học mới.

Điều này đổi một nguyên tắc của m16_2 ("dashboard không tính detector"): **chỉ trang Mô phỏng** được gọi hàm của `src/`, và chỉ qua các hàm đã kiểm thử. Các trang khác vẫn chỉ đọc gói.

## 1. Phạm vi trang (chốt trước)

- **Điều khiển (sidebar riêng của trang):** nguồn mưa (Markov hoặc GPM YenBai_001 với ngày bắt đầu trong khoảng có file), chỉ số nút i (0–47), seed_base, số ngày (7–60), cấu hình QC (`PLACEHOLDER_UNCALIBRATED` mặc định, hoặc `CALIBRATED_THIRD_PARTY_M12_30`), quy tắc độ ẩm (`wsr` mặc định, `w1`), lớp không gian (chọn LOW/MEDIUM/HIGH, hoặc tra theo tọa độ bằng `SpatialLayer`), tiêm lỗi tùy chọn: mất gói thêm (0–30 %, rng riêng seed 66000 + seed nút) và một đoạn kẹt giá trị (cảm biến, thời điểm, độ dài) áp lên chuỗi đo sau khi simulator chạy xong, trong `sim_runner.py`; không chạm rng của simulator.
- **Chuỗi xử lý:** `simulate_node(NodeConfig)` → `to_long_v2` → `run_pipeline` (QC, health, đặc trưng) → `detectors` (W3, `ws_score`, `rain_sum`, `wsr`) → `node_temporal_states(moisture_rule=…)` → `fuse`. Đúng các bước mà `run_m16_1_build_data.py` dùng cho `MCC_S1` (qua module m15_2). Trang chỉ import từ `src/`; bước nào hiện chỉ có trong script m15_2 thì `sim_runner.py` viết lại bằng hàm của `src/`, và G1 chứng minh kết quả bằng nhau (ghi deviation).
- **Hiển thị:** thanh thời gian (kéo tay và nút chạy/tạm dừng như trang Phát lại); biểu đồ mưa, độ ẩm 20/40/60 cm, nghiêng, biến dạng D (trạng thái ẩn, ghi rõ "chỉ mô phỏng mới có"), dải QC/health, dải mức hiển thị; thẻ số: mức hiện tại, mất gói, thời điểm phá hủy mô phỏng t_f nếu có, lần đầu WSR bật và lead đến t_f; bảng tóm tắt và nút tải CSV (chuỗi đo, nhãn ẩn tách riêng, cấu hình JSON).
- **Hiệu năng:** cache theo bộ tham số (`st.cache_data`); một lần chạy 60 ngày một nút ≤ 10 s trên máy của Quynh (đo, ghi vào report; vượt thì ghi deviation, không cắt chức năng).
- **Không có AI trên trang này.** Simulator m13 là mô hình bể chứa, ngoài miền huấn luyện của mọi mô hình HYDRUS (m14_5, m14_7). Trang ghi một dòng lý do.

## 2. Phần B (tùy chọn, chỉ làm sau khi phần A đạt gate): mô hình chạy song song trên trang Nút

Trang Nút hiện chạy song song HGB của m14_5 (H5). m14_6 D17 và m14_7 cho thấy H5 hưởng lợi từ rò rỉ mưa ngày (mưa ngày chia đều, giờ 0 UTC lộ tổng ngày); dưới mưa trong ngày thật H5 báo sai 5,55 lần / 30 ngày. Gói TT_2017 dùng mưa chia đều nên lớp H5 trên dashboard đang hiển thị đúng lối tắt đó.

Phần B: thêm R7 (RF của m14_7, τ Q14_7a) vào lớp chạy song song cho `TT_2017`, dùng đúng 21 đặc trưng mà m16_5 dựng cho H5; H5 bị tắt mặc định và có dòng cảnh báo "mô hình đã biết hưởng lợi từ rò rỉ mưa (m14_6 D17)". Gói mới `results/m16_6/` (không sửa gói m16_5); thêm một dòng `model` cho R7 trong PostgreSQL bằng migration mới `005_*.sql` nếu cần (không sửa 001–004). R7 vẫn không đi vào `fuse()` hay mức hiển thị. Report ghi: TT_2017 dùng mưa chia đều, khác miền huấn luyện của R7 (hình dạng IMERG), nên đây là minh họa, không phải đánh giá.

Nếu đến 16/12 phần B chưa đạt gate thì bỏ phần B và ghi trong report; H5 vẫn phải có dòng cảnh báo (sửa một dòng chữ trong `views/node.py`, ghi deviation).

## 3. Gate

- **G1 tương đương:** với `MCC_S1` (cùng seed, cùng QC, `wsr`), chuỗi mức, `health_ok`, lớp thời gian mà trang tính bằng đúng chuỗi mức của gói m16_1 (NaN-aware, từng ô). Không trùng thì dừng.
- **G2 không ảnh hưởng:** `pytest tests/dashboard tests/iot tests/fusion tests/temporal` đạt; G1 golden m13_1 đạt; các trang cũ hiển thị như trước (ảnh chụp bằng `run_m16_2_screens.py`).
- **G3 thời gian:** đo thời gian chạy một nút 60 ngày, 3 lần, trung vị ghi report.
- **G4 nhãn:** mọi biểu đồ của trang có chữ "MÔ PHỎNG", D và t_f ghi "trạng thái ẩn, chỉ có trong mô phỏng".
- **G5 (phần B):** điểm R7 trên TT_2017 tính lại bằng `Models7` khớp với tính độc lập trên 3 giờ ngẫu nhiên; SHA256 mô hình khớp manifest m14_7; R7 không xuất hiện trong bất kỳ cột nào của gói m16_1.

## 4. Đầu ra

Code: `src/dashboard/views/simulate.py`, phần dùng chung trong `src/dashboard/sim_runner.py` (hàm thuần, kiểm thử được), một dòng trong `app.py`. Kiểm thử: `tests/dashboard/test_simulate.py` (G1 trên `MCC_S1` rút gọn, tham số biên, cache). Script gate: `experiments/dashboard/m16/run_m16_6_sim_page.py`. Kết quả: `results/m16_6/` (`m16_6_gate_result.json`, `environment.json`, `report.md` ≤ 1 trang, ảnh chụp trang), mirror `artifacts/results/m16_6/`, report vào `reports/`. README dashboard thêm mục trang Mô phỏng.

## 5. Giới hạn

Simulator bể chứa 3 lớp, phá hủy là (θ_crit, D_fail) của mô hình, không phải sạt lở thật. Trang dùng để minh họa và kiểm thử hệ thống, không dùng để đánh giá cảnh báo. Không gọi là "digital twin".
