# m12_13 deviations

Plan: `artifacts/decisions/m12_13_plan.md` (`c107063`). File này được ghi ngày 2026-10-22, sau khi viết code và chạy dev, trước lần chạy chính thức đầu tiên (`--stage official`).

Code: `experiments/iot/m12/run_m12_13_era5_coolr.py`. Script import m12_11 (và qua đó m12_7, m12_8, m12_9, m12_10) mà không chép, không sửa.

Code đã được chạy thử bằng `--stage dev`, với seed dev `9200 + i` và mưa 2017–2018 (D20). Kết quả dev nằm ở scratch, ngoài `results/`. Sau các lần chạy thử, chỉ sửa lỗi code (liệt kê ở cuối). Không tham số, ngưỡng hay quy tắc nào được chọn hoặc đổi sau khi xem kết quả dev.

## Lịch và nhánh

- **D1. Lịch.** Plan mục 9 ghi "viết code và chạy dev sau khi nộp bài AI4CONS (sau 25/10/2026)". Code, dev và lần chạy chính thức được làm ngày 22/10/2026 theo yêu cầu của tác giả. Thiết kế không đổi.
- **D2. Base.** Plan ghi base `dea55c0`. PR #14 (plan) đã merge vào `main` (`5144c07`), và m12_13 được làm trên nhánh `m12_13` tách từ đó. G1 và G5 so file với `dea55c0`; giữa `dea55c0` và `5144c07` chỉ có file plan.

## Ràng buộc đất (plan mục 2)

- **D3. Cách áp ràng buộc.**
  - Không chép `simulate_node_vn`. Khi chạy, script bọc `m7.sample_params`: hàm gốc chạy trước với cùng `rng(seed)`, nên mọi lần rút cũ (và lớp cảm biến rút sau đó) giữ nguyên.
  - Sau đó `constrain()` rút 6 số mới từ `rng(40000 + seed)` theo thứ tự r₂₀, r₄₀, r₆₀, u_k20, u_k40, u_k60. Cả 6 số luôn được rút (kể cả ở C1, nơi u_k không dùng), để thứ tự không phụ thuộc nhánh.
  - u_k20, u_k40 ~ U(0,005; 0,05) (`k_drain`); u_k60 ~ U(0,0005; 0,005) (`k_deep`). Đây là khoảng gốc của m12_7, không dùng khoảng TEST-out.
  - "Tắt cả hai ràng buộc" (G2) nghĩa là `constrain(soil=False, m=None)`: tham số giữ nguyên. Lệnh này đi qua đúng hàm `constrain` mà nhánh C dùng.
  - θ₀ ≤ θ_s được kiểm cho từng độ sâu. Nếu sai, code dừng (không kẹp). Vì θ₀ ≤ θ_fc < θ_fc / r ≤ θ_s nên điều kiện này luôn thỏa trừ khi chạm trần 98; trần 98 không chạm được vì θ_fc ≤ 65 và r ≥ 0,755 cho θ_s ≤ 86,1.
- **D4. Saxton & Rawls (2006).** Dùng các phương trình 1–3 và 5 của bài gốc (θ₁₅₀₀, θ₃₃, θ_(S−33), θ_S, không hiệu chỉnh dung trọng), với cát và sét dạng phân số, OM ∈ {1, 4}%. θ_fc = θ₃₃. Khoảng tính được: 0,7553–0,8103 (G1, ±0,005 so với 0,755–0,810). Dung trọng trong tệp đất không dùng.
- **D5. T\*.**
  - API khởi đầu bằng 0 ở ngày đầu chuỗi: ERA5 từ 2017-01-01 (chuỗi liên tục 2017-01-01 … 2023-12-30); mô phỏng từ 30 ngày GPM trước cửa sổ.
  - Mưa GPM ngày dùng nguyên `rainfall_mm` (không áp ngưỡng 0,1 mm của bước tách mưa).
  - θ ngày của mô phỏng là trung bình 144 ô của những ngày đủ ô. Nút phá hủy chỉ góp các ngày nằm trọn trước t_f.
  - Lọc tháng 5–10 được áp cho cả mô phỏng (mọi cửa sổ đều nằm trong 1/5–30/9).
  - T\* là điểm lưới đầu tiên đạt ρ lớn nhất.
- **D6. Hòa khi chọn m.** Plan: "hòa thì chọn m gần 1 hơn". Lưới m đối xứng quanh 1 (m và 1/m cách 1 bằng nhau theo |ln m|), nên nếu vẫn hòa thì chọn **m nhỏ hơn**.
- **D7. CAL_LIMIT.** Cờ được tính trên giá trị cuối: m_drain (bước 3) với mục tiêu ở 20 cm, m_deep (bước 2) với mục tiêu ở 60 cm, cả hai tính tại (m_drain cuối, m_deep).

## Nút (plan mục 3)

- **D8. TRAIN-G.** TRAIN-G giữ cửa sổ của m12_11 (`m11.rain_windows`, quy tắc "năm rồi điểm"), không dùng quy tắc k mod 3 mới. Lý do: plan ghi TRAIN-G "như m12_11" và nhánh P phải dùng mô hình m12_11 tái tạo được (G2 kiểm 33 937 cặp). Ở nhánh C, mỗi nút TRAIN-G dùng m của điểm của nó.
- **D9. Nhóm.** Nút VAL/TEST có `group` = điểm (ba nhóm điểm thay hai nhóm TEST của m12_8); tập (VAL/TEST) nằm ở cột `set`.
- **D10. Mưa của nút CAL và nút sự kiện.** Dùng `m10.window_rain` (tam giác, giờ bắt đầu từ `rng(20000 + seed)`) như mọi nút khác. Nhánh P và C của một nút sự kiện dùng cùng chuỗi mưa.

## Sự kiện COOLR (plan mục 4)

- **D11. Khoảng cách.** Dùng khoảng cách geodesic WGS84 (`pyproj.Geod`). Với haversine (R = 6371 km), EV2 có 342 điểm thay vì 343; với WGS84 bảng đếm lại khớp plan (718, 343, 957).
- **D12. Năm đối chứng.** Tính lại từ COOLR (điểm trong 50 km và trong ±7 ngày của cùng ngày lịch). G1 kiểm kết quả khớp plan: EV1, EV3 loại 2017 và 2023; EV2 loại 2018.
- **D13. Ghi chú về phủ thời gian của COOLR.** Tệp COOLR còn có bản ghi năm 2020 (957) và 2021 (12), không chỉ 2017, 2018, 2023 như plan mục 7. Không có bản ghi 2020–2021 nào trong 50 km của ba điểm, nên năm đối chứng không đổi.
- **D14. D(năm).**
  - W = 4 ngày cửa sổ E − 2 … E + 1, tức các ô [54·144, 58·144) của cửa sổ 60 ngày bắt đầu tại E − 56.
  - Nút phá hủy trước W bị loại khỏi cả tử và mẫu của D, và được báo ở cột `n_failed_before_W`. Phá hủy trong W nghĩa là t_f ∈ W.
- **D15. Đối chứng API.** API tính trên chuỗi GPM liên tục 2010-01-01 … 2023-12-31, khởi đầu bằng 0, với T = T\*_ERA (28–100 cm, mưa ERA5) của điểm. Hai ngày NaN của tệp GPM (2016-12-31, 2023-12-31) được coi là 0 mm; cả hai nằm ngoài mùa mưa và cách ngày sự kiện gần nhất hơn 5 tháng.

## Bộ báo và chỉ số (plan mục 5–6)

- **D16. Ngưỡng cho Q13a.** Mỗi nhánh chọn ngưỡng trên 96 nút VAL gộp (W1, W2[G, HGB], A1, W3 ở P và C; W1, A1, W3 ở C1). Q2′ theo điểm và K1, K2 dùng các ngưỡng gộp này. Nhánh C1 dùng H của nhánh P để tính điểm (W2 không dùng ở C1).
- **D17. K1.** "Trung vị thời gian báo trước" là `lead_h_median` của `m7.aggregate` (trung vị trên các lần phá hủy được phát hiện).
- **D18. Q13b.**
  - Ngưỡng của mỗi điểm A chọn bằng cùng quy tắc trên 32 nút VAL của A.
  - Bootstrap: với mỗi ô (A, B), `rng(13)` được khởi tạo lại; 1000 lần lấy lại nút TEST của B; tỷ lệ phát hiện = tổng phát hiện / tổng sự kiện (W3: tổng phá hủy được phát hiện / tổng nút phá hủy); khoảng 2,5–97,5 phần trăm.
  - Một cặp có tỷ lệ phát hiện NaN (không có sự kiện hoặc phá hủy) là không chấm được, không tính là vi phạm. Mọi cặp NaN: `NOT_EVALUABLE`. Khoảng tin cậy đường chéo NaN được tính là rộng hơn 0,3 (kết luận chỉ mô tả).
  - Có dung sai làm tròn 1e-9 cho các ngưỡng 0,15, 0,1 và 0,9 (như m12_12).
- **D19. Q13c với số sự kiện.** "≥ 2/3 sự kiện" được tính trên số sự kiện có trong lần chạy (3 ở chính thức).

## Kiểm tra, gate và đầu ra

- **D20. Dev.** Stage `dev` dùng base `9200` cho CAL, VAL, TEST và EVENT (i = 24–39, cùng seed ở mọi tập), năm 2017–2018 cho mọi tập. EV3 (2023) bị bỏ qua ở dev. Dev đọc GPM 2010–2016 chỉ để tái tạo m12_11 trong G2 (kết quả đã công bố), không chấm TEST mới.
- **D21. G2.**
  - Tái tạo m12_11: 48 nút TEST của m12_11 (seed 8000/8100/8200, sinh lại qua nhánh P), cả 6 mô hình của `m11.fit_all`, ngưỡng `m12_11_thresholds.json`, `m11.scores` và `m11.evaluate`. Mọi dòng của `m12_11_warning_events.csv` (8 bộ báo, gồm RF và Ridge) được so: cùng thứ tự cột, cùng dtype, giá trị so NaN-aware.
  - `compare_sites` trên hai nhóm của m12_11 phải cho đúng kết quả của `m11.compare`.
  - Thêm ba kiểm tra: sinh nút hai lần cho kết quả bằng nhau; mọi tham số rút (trừ θ_s, k, θ_crit và cột kết quả) và mưa giống nhau giữa P, C1, C; θ của đường "chỉ thủy văn" (CAL, EVENT) giống θ của nút đầy đủ.
  - G2 FAIL thì code dừng trước khi chọn ngưỡng.
- **D22. G3.** Các kiểm tra cân bằng nước và biên là `assert` trong `m7.hydrology`; một lần chạy hoàn tất là đã qua. G3 ghi số lần chạy theo nhánh (P, C1, C, CAL, EVENT_P, EVENT_C), max θ_s theo nhánh, và θ₀ ≤ θ_s.
- **D23. G4.**
  - GPM 2010–2016 và COOLR được đọc sau dòng "CAL done". SHA256 của tệp COOLR được tính trước CAL (chỉ đọc byte, không phân tích).
  - CAL chỉ nhận chuỗi GPM 2017–2023.
  - Mọi nút VAL/TEST/TRAIN-G được sinh qua `make_node13`, hàm này assert CAL đã xong.
- **D24. G6 và mirror.** Báo cáo được viết sau lần chạy, nên G6 được chấm ở bước riêng `--mirror`. Bước này kiểm báo cáo, gate JSON và cột provenance/rain_source của mọi CSV, rồi cập nhật trạng thái tổng và sao sang `artifacts/results/m12_13/`, `artifacts/gates/` và `reports/`. Stage chính thức tên là `official` (m12_12 dùng `full`).
- **D25. Đầu ra thêm.** Ngoài danh sách của plan mục 9: `warning_nodes.csv` (W3 và số liệu theo nút), `threshold_sweep_val.csv`, `sim_params.csv`, `experiment_config.json`, `run_log.txt`. `tstar.csv` chứa cả đường ρ(T) đầy đủ. `event_ranks.csv` chứa bảng COOLR, D và mưa theo năm, và các hạng.

## Thay đổi sau lần chạy dev

Lần dev đầu chạy hết pipeline (G1–G5 PASS ở dev, G2 tái tạo đủ 936 dòng của `m12_11_warning_events.csv`). Sau đó chỉ sửa:
- hình `fig_events`: tiêu đề ngắn lại, chú thích bằng ô màu riêng;
- `--mirror`: chấm G6 sau khi sao, kể cả kiểm các tệp đích đã có, rồi ghi gate JSON cuối vào cả hai nơi (thử trên bản sao của thư mục dev, với lệnh sao bị thay bằng hàm ghi lại).

Đã xem T\*_sim theo m ở dev để kiểm lỗi (không chọn gì): quy tắc ba bước và quy tắc hòa chạy đúng. T\*_sim không đơn điệu theo m; đó là tính chất của mô hình ba bể, không sửa.
