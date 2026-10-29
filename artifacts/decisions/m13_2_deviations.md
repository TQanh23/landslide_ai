# m13_2 deviations

Plan: `artifacts/decisions/m13_2_plan.md` (`8abfbda`, PR #29). Base: `main` sau merge m13_1 (PR #28, `7e0d49c`) và plan (PR #29, `de5e7b0`). Prototype thử nghiệm, không tuyên bố vận hành; không có nội dung LSA.

File này được ghi ngày 2026-10-29, sau khi viết code và chạy dev, trước lần chạy chính thức. Chỉ chạy dev (D8); không tham số, ngưỡng hay quy tắc nào được chọn hoặc đổi sau khi xem kết quả dev. D1–D9 do agent ghi, chưa qua duyệt. Test `test_seed_equivalence_one_node_per_site` của m13_1 (assert `exact`) PASS trên máy này, nên không có ngoại lệ đã biết ở G5.

## Gate

- **D1. G4 kiểm theo trận, không theo ngày lịch.** Plan mục 6 ghi: "tổng mưa ô 10 phút theo ngày bằng GPM ngày". Với `triangle`, trận của ngày d bắt đầu ở giờ U[0, 24) và kéo dài tới 24 h, nên tràn sang ngày d + 1. Đó là quy tắc chia của m12_10 (D5), dùng nguyên trong m13_1.
  - Kiểm trước khi viết code trên 16 seed: theo ngày lịch, tổng lệch tới 62 mm, ở 383 ngày-nút. `uniform24h` khớp tuyệt đối.
  - G4 vì vậy kiểm, với mỗi nút và mỗi cách chia: với mỗi ngày GPM d có R_d ≥ R_MIN, trận của ngày d có tổng cộng phần rơi ra ngoài cửa sổ bằng R_d. Trận được tính bằng `src.iot.simulator.rain.split_rain` với chỉ ngày d khác 0, cùng giờ bắt đầu rng(20000 + seed).
  - Tổng các trận phải bằng `rain_input` của nút, sai số ≤ 1e−9 mm.
  - Với `uniform24h`, kiểm thêm theo ngày lịch. Chênh lệch theo ngày lịch của `triangle` được ghi để mô tả.
- **D6. G1 cho config.** SHA256 LF của `config/simulator_v1.yaml` phải bằng blob ở commit m13_1 `34fc583`. File ERA5-Land được kiểm bằng SHA256 LF 16 hex mà m12_13 đã ghi (`run_m12_13_era5_coolr.SHA16`).
- **D7. G3.** Ba nút S1 (`scenario_configs("MCC_2017-08-02")`, seed 9974–9976, ngưỡng riêng Yên Bái) được sinh lại và tóm tắt bằng hàm của m13_2. Rồi so mọi cột chung với `artifacts/results/m13_1/m13_1_scenario_S1_alarms.csv`: chuỗi so tuyệt đối, số so NaN-aware với sai số ≤ 1e−12. G3 chạy cả ở dev; nó chỉ dùng ba nút đã công bố ở m13_1.

## Chỉ số (plan mục 1–2)

- **D2. Ngày nguy hiểm, nút còn sống, bộ báo bật.**
  - Ngày d (UTC; ô 144d đến 144d + 143) là ngày nguy hiểm của một nút khi một đợt `[t_c, t_e)` của `m8.danger_events` (m12_8 mục 2) phủ ít nhất một ô của ngày đó. Đợt đã gộp gồm cả khoảng hở dưới 24 h, như m12_8. Cờ loại t_c < 48 h bị bỏ qua (plan mục 1); số nút có đợt bắt đầu trong 48 h đầu được ghi (`n_nodes_danger_start_lt_48h`).
  - Nút còn sống đầu ngày d khi nó không phá hủy, hoặc khi `t_f_bin` ≥ 144d. Nút phá hủy trong ngày d vẫn nằm trong mẫu số của ngày d; chuỗi dừng ở t_f, nên chỉ các ô trước t_f được xét.
  - `cum_failed(d)` là số nút có `t_f_bin` < 144(d + 1).
  - W1 (hoặc W3) bật trong ngày d khi `hold_alarm` (qua `w1_relative`, `w3_tilt`) cho True ở ít nhất một ô của ngày.
- **D4. Bootstrap và trung bình E.**
  - Bootstrap rút lại 64 nút có hoàn lại, 2000 lần, `rng(17)`. Cùng một bộ chỉ số rút dùng cho mọi ngày, mọi chỉ số và trung bình E / ngoài E của một nhánh. Mỗi nhánh dùng bộ rút từ `rng(17)` của riêng nó, và vì cùng 64 seed nên các bộ rút trùng nhau.
  - Tỷ lệ của một mẫu là Σ tử số / Σ số nút còn sống; nếu không còn nút nào thì là NaN. KTC là phân vị 2,5 và 97,5.
  - Trung bình E là trung bình theo ngày của p(d) trên 2017-07-31 đến 2017-08-06. "Ngoài E, sau 48 h đầu" là các ngày từ 2017-06-17 đến 2017-08-13 trừ E.
  - Nhánh P và C `uniform24h` có KTC theo cùng cách.
- **D5. Bách phân vị ERA5-Land.** Là 100 × tỷ lệ các ngày tháng 5–10 năm 2017–2023 có `soil_moisture_28_100cm_mean` ≤ giá trị của ngày. Hàng 2023-12-31 (NaN) nằm ngoài mùa.
- **D9. Q13_2b.** Lấy max |p_danger_tri(d) − p_danger_uni(d)| trên cả 60 ngày (plan không loại 48 h đầu cho Q13_2b). Phép so có thêm TOL = 1e−9 cho ngưỡng 0,10 và 6, như m12_13.

## Nút

- **D3. Tên nút.** Plan ghi `S1E{nhánh}_{seed}`, nhưng không phân biệt cách chia mưa. Tên dùng: `S1EC_{seed}` (C, `triangle`), `S1EP_{seed}` (P, `triangle`), `S1ECu_{seed}` (C, `uniform24h`).
- **D8. Dev.** Base 12500, i = 24–31 (8 nút, seed 12524–12531), cửa sổ 10 ngày 2017-06-15 đến 2017-06-24 (`NodeConfig.n_days = 10`), đủ ba cấu hình. Dev không có trung bình E và không có Q13_2b. Seed dev được kiểm không trùng cùng seed chính thức. Kết quả dev nằm ở scratch, ngoài `results/`.

Ghi chú 2026-10-29: D1–D9 được Quynh duyệt. Addendum post hoc về runoff: `m13_2_report_addendum.md`. Prompt addendum ghi đọc `runoff_mm` và `rain_in_mm` từ `SimNode.info`, nhưng `info` chỉ chứa thông tin chia mưa GPM. Cân bằng nước của `hydrology` nằm trong `SimNode.params` (`p.update(wb)` trong `src/iot/simulator/node.py`). Quynh duyệt đọc hai khóa này từ `SimNode.params`; `src/` không sửa.
