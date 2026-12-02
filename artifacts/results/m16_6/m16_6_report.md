# m16_6: trang "Mô phỏng" chạy trực tiếp trên dashboard

Prototype thử nghiệm, không tuyên bố vận hành; không phải "digital twin". Plan `m16_6_plan.md` + amendment A1; deviation D1–D20 (`artifacts/decisions/m16_6_deviations.md`). Gate chạy trên commit `478753d`: **PASS 8/8**.

**Trang làm gì.** Trang Mô phỏng (`src/dashboard/views/simulate.py`, `sim_runner.py`) là trang duy nhất gọi hàm của `src/`; các trang khác vẫn chỉ đọc gói.
- *Bể chứa (m13, chạy trực tiếp):* chỉnh nguồn mưa (GPM `YenBai_001` hoặc Markov), nút i, seed_base, 7–60 ngày, dict QC, quy tắc `wsr`/`w1`, lớp không gian (chọn hoặc tra tọa độ lsa2_8), tiêm lỗi (mất gói thêm 0–30 %, đoạn kẹt). Chuỗi: `simulate_node` → tiêm lỗi (rng riêng 66000 + seed) → `to_envelopes` → `run_pipeline` → `node_temporal_states` → `fuse`. Hiện chuỗi đo, cờ QC/health, alarm, mức, θ thật, D và t_f (trạng thái ẩn). Không có AI ở chế độ này.
- *HYDRUS (đã chạy sẵn, m14_7):* chọn lần chạy, nút k hoặc không nhiễu, (c′, φ′, β) của lưới m14_2 hoặc bộ Sa Pa (Tran et al. 2021, chỉ FS). Hiện mưa giờ, θ và ψ theo độ sâu, độ ẩm đo, FS(t) với dải 1,3 / 1,0 và đợt FS < 1, WSR, R7 chạy song song (τ 0,0276 / 0,0377), lead. Không có nghiêng.
- Cả hai: bảng "Thông số và nguồn", mục "Tài liệu", tải `sensor.csv` / `truth.csv` / `config.json`.

**Gate.**

| Gate | Kết quả |
| --- | --- |
| G1 MCC_S1 = gói m16_1 | PASS: 2 dict QC × 2 quy tắc × 3 lớp, 8 640 ô, mức, health_ok, lớp thời gian trùng từng ô |
| G2 không ảnh hưởng | PASS: pytest 462/462 (dashboard 198, iot 144 gồm 15 test m13_1, fusion 83, temporal 37), smoke đạt, 22 ảnh, 0 request ra ngoài localhost |
| G3 thời gian | PASS: 60 ngày, 3 lần, trung vị 3,51 s (≤ 10 s) |
| G4 nhãn | PASS: mọi biểu đồ và tiêu đề con có "MÔ PHỎNG"; D, t_f, θ, ψ, FS ghi "trạng thái ẩn, chỉ có trong mô phỏng" |
| A1-G1 FS | PASS: 3 lần chạy CONFIRM, ô chính, điểm bắt đầu FS < 1 trùng `m14_7_confirm_episodes_truth.csv` từng giờ |
| A1-G2 R7 | PASS: `TT_ROSETTA3_Ks1_B2p_150_ET0_2008` k = 0: p R7, alarm WSR (src), R7 sớm/cao trùng bảng m14_8; R7 tính lại bằng `Models7` cũng trùng |
| A1-G3 tách nhãn | PASS: `sensor.csv` không có cột nào của `truth.csv` ngoài khóa, cả hai chế độ |
| A1-G4 nguồn | PASS: mọi thông số có nguồn hoặc "giả định"; bộ Sa Pa c′ 11,1, φ′ 15 |

**Thời gian.** Bể chứa 60 ngày: 3,51 / 3,93 / 3,40 s. HYDRUS: 1,15 s mỗi lần khi chuỗi m14_7 đã nạp (nạp lần đầu khoảng 5 s). Mở trang trên server nguội: 12,95 s (bể chứa), 9,08 s (HYDRUS); trang Nút cũ 5,20 s (2,97 s ở lần chạy đầu; máy đang tải nặng, D20).

**Ảnh.** `screens/m16_6_10_simulate_reservoir.png`, `m16_6_11_simulate_hydrus.png` (và bản `_full`); ảnh 01–09 là các trang cũ.

**Phần B.** Chưa làm trong PR này (D20); dòng cảnh báo H5 trên trang Nút đã thêm (D15).

**Giới hạn.** Simulator bể chứa 3 lớp; phá hủy là (θ_crit, D_fail) của mô hình, không phải sạt lở thật. Trang dùng để minh họa và kiểm thử hệ thống, không dùng để đánh giá cảnh báo. Chế độ HYDRUS đọc kết quả đã chạy, không chạy HYDRUS; đất HYDRUS là đất của lần chạy, bộ Sa Pa chỉ thay c′, φ′ và chỉ hiện FS; nghiêng, gia tốc, GNSS không có vì chuỗi HYDRUS không có mô hình biến dạng. R7 chạy song song, không đi vào mức hiển thị.
