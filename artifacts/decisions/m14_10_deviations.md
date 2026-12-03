# m14_10 deviations

SHA256 (LF) của văn bản đăng ký trước:

| File | SHA256 |
| --- | --- |
| `artifacts/decisions/m14_10_plan.md` | `b76c8e7103a88f8b3f04b0902214ede1037186cf160bd59dba11d14158a4faf8` |

Nhánh `m14_10` tạo từ `origin/main` tại `c37f1cb` (đã có plan, PR #92). Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật. m14_10 là nhánh phụ; kết quả chính vẫn là m14_7 trên chuỗi đo.

D1–D13 do agent ghi ngày 2026-12-03, sau bước `dev` (G1, G2, G3 PASS) và trước bước `train`. Chưa qua duyệt. Các điểm này là chỗ nối plan chưa nói hoặc cách viết code; không đổi định nghĩa mức cảm biến, mô hình, siêu tham số, lưới τ, lưới WSR, quy tắc a, biên hay bảng verdict.

## Trước khi chạy

- **D1. Dùng lại code.** Script import `run_m14_7_hourly_rain.py` (và qua đó m14_2–m14_6), không chép lại: `context7`, `score_run`, `Restored`, `Strata7`, `lead_boot`, `start_hours`, `build_table`, `fit_model`, `Models7`, `Checkpoint`, `runs_of`, `obs_of`, `seed_table`; `M6.metrics`, `M6.branch_verdict`, `M6.overall_verdict`, `M6.pick`, `M6.lead_tables`, `M6.ci`; `M5.run_rows`, `M5.causality_check`; `M4.alarms`; `M3.make_node`. Bọc ba chỗ, cùng cách m14_7 bọc `node_series`:
  - `M5.node_series`: khi `ctx["level"]` có giá trị thì M = 5 nút đo của m14_7 (không đổi), S1 = 5 nút không lỗi, S0 = chuỗi `noiseless` của m14_7; không có `level` thì đi đúng đường code m14_7.
  - `M6.make_alarms`: thêm 11 ô còn lại của lưới WSR m14_4 (`M4.alarms` trên kênh 60 cm của mức, R72 giờ của m14_7) khi bộ báo có tên `WSR_k*_r*`. Ô κ = 1, r = 80 chính là bộ báo WSR luôn có sẵn.
  - Nút S1: `make_node` của m14_3 chạy với `sensor.draw` thay bằng `draw_parts` (gán tạm `M3.sensor` một namespace có `draw` = `draw_parts`, `apply` = `sensor.apply` gốc). Vì vậy S1 đi qua đúng `sample_params`, `constrain`, `markov_draws` và seed của M. Không sửa file nào trong `src/`. Chuỗi M vẫn trùng m14_7 (G1, G2 ii).
- **D2. Cột mức.** Cột `mode` trong file chấm mang tên mức (`M`, `S1`, `S0`) thay cho `measured`/`noiseless` của m14_7. Mọi bảng mới có thêm cột `sensor_level` (= `mode`); bảng TRAIN S1, S0 có `sensor_level` và `provenance` = `SIMULATED_SENSOR`.
- **D3. Đơn vị checkpoint.** Lớp `Checkpoint` của m14_7, chỉ đổi tên file thành `results/m14_10/m14_10_checkpoint.jsonl`.
  - `train`: 2 đơn vị bảng (`table_S1`, `table_S0`) và 13 đơn vị (mô hình, seed): H_S1 × 5 seed, R_S1, H_S0 × 5 seed, R_S0, RR.
  - `select`, `confirm`: một đơn vị là một lần chạy, gồm 3 file `score/{split}/{run}_{mức}.parquet` (và với `confirm` thêm `{run}_{mức}_ep.parquet`).
  - Khóa cấu hình: SHA256 (LF) của script m14_10 và mọi script m14_7 import, của plan m14_10, của các file đầu vào m14_7 của bước, và với `select`/`confirm` của file mô hình m14_10 (và `m14_10_selected.json` cho `confirm`), như m14_7 D5.
- **D4. Bộ báo chấm ở mỗi mức.**
  - SELECT: M chỉ lưới WSR 12 ô (H7, R7 giữ τ của m14_7, không chọn lại); S1: lưới WSR + H_S1, R_S1 × 60 τ; S0: lưới WSR + H_S0, R_S0, RR × 60 τ.
  - CONFIRM: M: WSR, WSR_M*, H7, R7, H_S1, R_S1, H_S0, R_S0, RR (cho Q14_10c mô tả ở M và Q14_10e); S1: WSR, WSR_S1*, H_S1, R_S1, RR; S0: WSR, WSR_S0*, H_S0, R_S0, RR. Plan không yêu cầu H7, R7 ở S1, S0 nên không chấm.
- **D5. Quy tắc a cho lưới WSR.** Ô đủ điều kiện: FA ≤ FA_ref, H ≤ H_ref (`m14_7_selected.json`, sai số 1e−9); tối đa E_12; hòa (trong 1e−9) thì r lớn hơn, rồi κ nhỏ hơn. Nếu một mức không có ô WSR nào đủ điều kiện: WSRℓ* = `NO_CANDIDATE`, verdict của mức đó `NO_CANDIDATE`, và họ "WSR*" trong bảng giá lỗi dùng WSR (κ = 1, r = 80) ở mức đó. Mô hình không có ứng viên: `NO_CANDIDATE` như plan.
- **D6. Δ và KTC.** Mọi Δ là hiệu hai chỉ số (`M6.metrics`: E_L, D gộp theo ô; FA, H trung vị theo ô; lead trung vị từ histogram) tính trên cùng chỉ số bootstrap. Ở mọi mức, tập ô được chấm và chỉ số bootstrap theo lần chạy và theo ô giống nhau (script kiểm bằng `assert`), nên Δ giữa hai mức là so cặp.
  - KTC 97,5 % = phân vị 1,25 và 98,75 (m14_7 D6); điều kiện 3b dùng cận trên theo lần chạy.
  - Q14_10c: ΔD là hiệu D gộp, KTC 95 % (phân vị 2,5 và 97,5) theo lần chạy và theo ô; ΔFA là giá trị điểm.
  - Q14_10d, Q14_10e: KTC 95 % theo cả hai cách. Q14_10d báo thêm Δ(S0 − M).
- **D7. G1.** SHA256 13 file m14_7 (`hydrus_obs_{train,select,confirm}`, `rain_hourly`, `run_status.csv`, `model_manifest.json`, `selected.json`, 6 file mô hình) so `artifacts/results/m14_7/m14_7_mirror_manifest.json`. Tái lập trên 2 lần chạy SELECT: `TT_ROSETTA3_Ks1_B2p_150_ET0_2017` (lần chạy dev của m14_6) và `MCC_ROSETTA3_Ks1_B1_ET0_2017` (lần chạy SELECT đầu tiên); so các dòng `WSR_k1_r80`, `H7_t38`, `R7_t36` của file chấm m14_7.
- **D8. G2.**
  - (i) 20 seed = 5 nút của 4 lần chạy SELECT đầu tiên. `sensor.draw` chạy trên bản sao của (p, rng) ngay trong `make_node`; so mọi trường của `SensorDraws`, p sau khi rút, trạng thái rng sau khi rút, và AR(1) + glitch = `noise` đúng từng giá trị.
  - (ii) "Tính độc lập": gate tính lại `clip(rint(100θ + offset0 + AR(1)), 0, 100)` từ các phần rút, so với chuỗi S1 mà pipeline dùng. Kiểm chéo thêm với `sensor.apply` gốc: ở các ô không mất gói, không bằng 0 hay 100, không có glitch và chưa lắp lại, M bằng S1 đúng từng giá trị.
  - (iv) seed nút S1 bằng seed nút M; seed của mọi lần chạy dùng được so bảng seed của m14_7 G3.
- **D9. G3, G4.** Nhân quả: S1 3 nút, S0 3 chuỗi (S0 chỉ có một chuỗi mỗi lần chạy), mỗi chuỗi 20 giờ, chọn bằng `rng(17)`. Tên gate: `G3_NAMES_CAUSAL_SELECT` (trong `dev`), `G3_NAMES_CAUSAL_CONFIRM` (đầu `confirm`). G4 = `G4_SELECTED_BEFORE_CONFIRM`: số log khi ghi `m14_10_selected.json` nhỏ hơn số log lúc bắt đầu dựng đặc trưng CONFIRM. G5 = `G5_PYTEST` ở bước `report`.
- **D10. S0 có một chuỗi mỗi lần chạy.** Số "đợt × chuỗi" ở S0 bằng 1/5 của M và S1. E_12, D vẫn là tỷ lệ gộp; FA, H là trung vị theo ô trên ít chuỗi hơn.
- **D11. RR.** Học trên bảng TRAIN S0, chọn τ trên SELECT S0, chấm ở cả ba mức. Xác suất của RR không phụ thuộc mức (3 cột mưa giống nhau); chỉ số khác nhau giữa các mức chỉ vì số chuỗi.
- **D12. Kiểm đường code trước khi chạy.** Sau `dev`, một driver tạm ngoài repo chạy `train` → `select` → `confirm` → `report` trên 4 lần chạy TRAIN và 2 × 12 lần chạy SELECT (một nửa đóng vai CONFIRM), mô hình học trên 4 lần chạy đó. Không đọc file CONFIRM nào. Số của driver không dùng và không vào report.
- **D13. Q14_10f** (mô tả, tùy chọn): quyết định sau bước `confirm`, ghi deviation trước khi chạy. Không vào verdict.
- **D14. Q14_10f chạy, dưới dạng bước `xai`** (ghi 2026-12-03 khi `train` đang chạy, trước `select`). Từ m14_9 chỉ import `tree_shap` (TreeSHAP mặc định, `check_additivity=True`) và `GROUPS`; phần lấy lần bật của m14_9 gắn với nguồn m14_6/m14_7 nên script m14_10 viết lại theo đúng định nghĩa m14_9 D3: một lần bật = (lần chạy, nút, t_on) của các dòng phát hiện trong `m14_10_episodes.csv`, R_S1 trên mức S1, R_S0 trên mức S0, tối đa 1 000 lần bật bằng `default_rng(17)`. Tỷ lệ nhóm = tổng trung bình |φ| của nhóm / tổng trung bình |φ| (như `global_importance` của m14_9, `where = onset_b`); R7 lấy từ `results/m14_9/m14_9_global_importance.csv`. Chạy sau `confirm`, trước `report`; một tiến trình. Thử đường code trên 30 lần bật của driver D12 (mô hình nhỏ); số của lần thử không dùng.
