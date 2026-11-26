G0 (2026-11-26): Quynh báo Anh Nhật "đồng ý dùng repo".
G0, câu hỏi (2026-11-26): "Anh Nhật đồng ý cả việc cài đặt lại M1–M5 trong repo landslide_ai và dùng trong ĐATN, có ghi công, đúng không?" Quynh trả lời: "Đúng, đồng ý cả hai."

# m13_3 deviations

Plan `artifacts/decisions/m13_3_plan.md`, SHA256 `13d2ac3ae9c322349462d4763942811c5e743e9f6caacedbbbacb9e4ecce573e`
(commit `419e52e`, merge vào `main` ở `510589b`). Plan không bị sửa. Mọi mục dưới đây được ghi **trước** khi chạy
`--stage full`, sau một lần chạy `--stage dev` (ra ngoài `results/`). Mỗi mục ghi: plan nói gì, đã làm gì, vì sao.

Lúc bắt đầu, plan chưa có trên `main` nên bước này dừng lại. Chạy tiếp khi PR #65 đã merge.

## D1. Stage dev: một site, ít nút

- **Plan:** dev chạy 1 site và 2 kịch bản hộp.
- **Đã làm:**
  - `config/simulator_v1.yaml` chỉ có một site `CALIBRATED` là `YenBai_001`, nên dev và full cùng dùng một site.
  - Dev chạy các nút i = 0, 24, 32 (mỗi tập một nút), 3 nút MCC, 2 kịch bản hộp `HIGH_40mmh_30min` và
    `LOW_20mmh_10min`, và 12 cột HYDRUS đầu.
  - Đầu ra dev đặt ngoài `results/`.

## D2. Gán năm và ngày bắt đầu cho nút

- **Plan:** "Chia tập giống m12_15".
- **Đã làm:** dùng quy tắc `rain_windows` của m12_11, quy tắc mà m12_15 dùng:
  - các cặp site–năm xếp theo năm, rồi theo site;
  - nút thứ k (xếp theo tên) nhận cặp thứ k mod số cặp;
  - ngày bắt đầu là 1/5 cộng `rng(10000 + seed).integers(0, 94)` ngày, qua `rain.window_start`.
- Có một site nên mỗi tập xoay vòng qua các năm của nó.

## D3. Tên cột cho các kênh không phải số đo hay trạng thái thật

- **Plan:** tên cột dạng `<đại lượng>_<đơn vị>[_<độ sâu>cm]_<meas|true>`.
- **Đã làm:** dùng dạng này cho mọi kênh `MEASURED_SIM` và `TRUE_STATE`. Các loại cột khác:
  - thành phần sai số của HYDRUS có đuôi `_err`, ví dụ `vwcoffset_m3m3_20cm_err`;
  - cột nhãn, meta và đầu vào giữ tên ngắn, ví dụ `label_20cm`, `danger`, `packet_lost`, `m5b_state`,
    `sensortype_20cm`, `pet_mm`, `sample_idx`.
- Mọi cột đều có một dòng trong `m13_3_channels.csv`.

## D4. Độ ẩm thật của nút giữ thang % thô

- θ thật của `simulate_node` nằm cùng thang % thô với số đo (`vwc_rawpct_{d}cm_true`), không phải m³/m³.
- Theo plan mục 3 (không quy đổi), nút không có dòng nào trong đại lượng `vwc_m3m3` của `regime_overlap`. Nút cũng không
  có áp lực nước.

## D5. `rain_t0_utc` của HYDRUS được dựng lại

- **Vấn đề:** 624 trên 635 cột OK được khôi phục ở pwp3_1 D10, nên `pwp3_1_sim_runs.csv` để trống `rain_t0_utc`. Chỉ 11
  cột có giá trị này.
- **Đã làm:** dựng lại t0 bằng chính `spec()` và `forcing()` của `experiments/pwp/pwp3_1/build_sim_corpus.py`.
  - File được đọc bằng `git show` ở commit `4073c51` của nhánh `pwp3-sim2real`, vào một file tạm, rồi import. Không chép
    vào repo.
- **Kiểm:**
  - các draw của `spec()` khớp `pwp3_1_sim_columns.csv`: nguồn mưa, chỉ số cửa sổ, hệ số mưa, cấp hạt, hold-out;
  - mưa dựng lại bằng đúng từng giá trị float32 với `rain_mm` trong parquet;
  - 11 giá trị t0 đã có khớp t0 dựng lại.
- Lệch ở bất kỳ cột nào thì G4 FAIL.
- Mưa GPM của pwp3_1 không gắn múi giờ. m13_3 coi giờ đó là UTC, như `src/iot/simulator`.

## D6. Dấu của ψ

- `psi_true_kPa`, `target_kPa` và `psi_nohyst_kPa` trong parquet pwp3_1 đã mang dấu âm khi chưa bão hòa (lực hút âm),
  nên hàm đọc **không** đổi dấu. Từ điển kênh ghi rõ điều này.
- **G4 kiểm:** ψ thật < 0 ở mọi giờ và độ sâu có θ < θ_s − 0,01. Với cột hai lớp, θ_s là của lớp chứa độ sâu đó (lớp
  dưới khi độ sâu > `boundary_cm`, như `write_hydrus` của pwp3_1).

## D7. Bảng hộp đất 1 phút bắt đầu ở t = 1

- C1 gốc chỉ giữ khoảng chung với trục M4. Tâm cửa sổ 10 s đầu ở 0,0825 phút, nên t = 0 bị bỏ.
- Bảng tích hợp gốc có 900 dòng, t = 1 … t_end. m13_3 giữ đúng các dòng này, để nhãn M5 trùng 100 % (G3).
- Giá trị M2/M3 ở t = 0 chỉ dùng trong so sánh G3.

## D8. IMU: một chuỗi chung, tổng hợp theo phút của tác giả

- **Plan:** "tổng hợp IMU theo phút (RMS, góc nghiêng trung bình)".
- **Đã làm:** M4-A1 gốc sinh **một** chuỗi 240 phút (seed 42), và C1 nội suy cùng chuỗi đó cho cả 6 kịch bản. Vì vậy:
  - bảng 10 Hz chỉ có một chuỗi `B_IMU_M4A1`, `fold_loso = -1`;
  - các cột IMU ở bảng 1 phút là đặc trưng cửa sổ 10 s nội suy tuyến tính về phút, đúng như C1 gốc, chứ không phải một
    phép tổng hợp mới. `origin` ghi rõ điều này.
- Chuỗi IMU dùng chung, nên chia kiểu bỏ một kịch bản không tách được IMU. Datasheet có ghi.

## D9. Thời gian của bảng IMU 10 Hz

- `t_rel_s` là int64 nên không giữ được bước 0,1 s.
- **Đã làm:**
  - `t_rel_s = sample_idx // 10`;
  - thêm cột `sample_idx` (int64);
  - `timestamp_utc` giữ độ chính xác 100 ms;
  - `rain_mm = 0` và `rain_provenance = SIMULATED_SENSOR`, vì M4-A1 không có đầu vào mưa và cột bắt buộc không được
    null.

## D10. Nhãn hộp đất và `failed`

- Bảng hộp đất có cả M5-A (`m5a_state`) và M5-B (`m5b_state`, là `event_label` của tác giả theo TL §7.5), cùng
  `m4_state` và `c2_state`. Cả bốn có trong bảng đối chiếu nhãn.
- `failed` của hộp đất để trống: SLIDING là nhãn quy tắc, không phải một lần phá hủy được mô phỏng như ở nút.

## D11. Cách tính `regime_overlap`

Plan không ghi chi tiết. Đã chốt như sau:
- **Cường độ mưa:** chỉ tính các bước có mưa, `rain_mm` chia cho độ dài bước (giờ).
- **Độ dài sự kiện mưa:** một sự kiện là một chuỗi liên tục các bước có mưa. Độ dài tính bằng giờ, nên phụ thuộc vào bước
  của từng nguồn.
- **Độ ẩm (m³/m³) và áp lực nước (kPa):**
  - dùng trạng thái thật;
  - với HYDRUS, lấy mọi độ sâu, cứ 6 giờ một mẫu, để giới hạn bộ nhớ.
- **Phần giao:** độ rộng của giao giữa hai khoảng 5–95 %, và tỉ lệ của độ rộng đó so với khoảng của từng nguồn.

## D12. Chạy code gốc của Anh Nhật

- Code gốc chạy đúng một lần trên một bản `git archive a11fa63`, đặt ở `%TEMP%\m13_3_nhat_run`, để clone ở
  `%TEMP%\m13_3_nhat` không bị sửa (G1).
- Lệnh chạy: M1+M2, rồi M3, rồi `module_4_motion_model.py --stage ALL`.
- G3 đọc đầu ra từ thư mục đó và kiểm ba file `.py` trùng byte với clone. Không có đầu ra nào được chép vào repo hay
  `results/`.
- Code gốc đặt seed (42) nên G3 so IMU ở mức ≤ 1e-9, không cần nhánh 5 % của plan mục 7.

## D13. Tham số thêm của hàm đọc

- `load(source, split=None, table="main", series=None, root=None, verify=True)`:
  - `table="imu_10hz"` để đọc bảng IMU;
  - `series` để đọc một phần HYDRUS. Đọc cả 635 cột cần vài GB bộ nhớ.
- `load_many` giữ đúng hành vi của plan.

## D14. G2: so thêm với file của m13_1

- **Plan:** so 3 nút MCC với `to_long_v2`.
- **Đã làm:** so với `to_long_v2` của chính các nút đó, và thêm với `results/m13_1/m13_1_scenario_S1_nodes.parquet` khi
  file này có. File m13_1 gọi kênh nghiêng là `tilt_deg`.

## D15. Danh sách seed đã dùng

- **Plan:** kiểm seed "theo cách kiểm của `run_m13_1_port.py`".
- **Đã làm:** dùng `run_m13_1_port.used_seeds()`, cộng thêm seed của:
  - m13_1: 9624–9639, 9724–9847, 9924–9929, 9974–9976;
  - m13_2: 12024–12099, 12524–12531;
  - probe: 99000–99059;
  - m14_3/m14_4: 140000–142094;
  - m14_5: 150000–159999, cận trên rộng;
  - m15_1: 15500–15599.
- Seed mới 13300–13347 không trùng seed nào.
- Seed MCC 9974–9976 là seed gốc của `scenarios.yaml`, theo plan, nên không nằm trong phép kiểm này.

## D16. Một sửa sau lần chạy dev, trước khi chạy chính thức

- **Lần chạy dev đầu:** G4 FAIL vì phép kiểm "mỗi tập một nguồn" đã gộp theo tên tập. NODE và HYDRUS cùng có tập
  `TRAIN`.
- **Plan mục 4** cấm một tập chứa chuỗi của hai nguồn, không cấm hai nguồn dùng chung tên tập.
- **Đã sửa:** kiểm rằng mỗi bảng chỉ có một `source_sim`. Ngưỡng của gate không đổi.

## Sau lần chạy chính thức (`--stage full`, code `c545b85`)

`m13_3_gate_result.json` của lần chạy này được giữ nguyên văn. Kết quả: G0 PASS, G1 PASS, G2 PASS, G3 PASS,
**G4 FAIL**, **G5 FAIL**, G6 PASS, overall FAIL. Không đổi ngưỡng gate nào và không chạy lại stage full.

### D17. G5 FAIL do lỗi trong test của m13_3, đã sửa sau lần chạy

- **Lỗi:** `tests/iot/test_m13_3_dataset.py::test_built_tables_one_source_per_split_and_required_columns` báo
  `TypeError: expected a string or tuple, not Series`. Test gọi `str.startswith` với một Series. Đây là lỗi trong code
  của test, không phải của bộ dữ liệu. Sáu thư mục test còn lại đều PASS trong lần chạy đó.
- **Sửa:** so tiền tố từng dòng bằng `zip`. Phép kiểm không đổi.
- **Chạy lại `pytest` từng thư mục sau khi sửa:**
  - iot 126 passed, fusion 83, temporal 13, dashboard 166, db 2 passed và 65 skipped (`pg`), lsa 4, pwp 48;
  - tổng 442 passed và 65 skipped;
  - `scratch/test_src_imports.py` PASS;
  - `git diff main -- src/ config/` rỗng.
- File gate vẫn ghi G5 FAIL, vì đó là kết quả của lần chạy chính thức.

### D18. G4 FAIL ở phép kiểm dấu ψ của HYDRUS: chưa sửa, giữ nguyên

- **Quy tắc G4 (plan mục 7):** ψ HYDRUS < 0 khi θ < θ_s − 0,01.
- **Quan sát:** quy tắc được kiểm trên 98 857 857 ô (giờ × độ sâu). Có 259 ô có ψ ≥ 0, nằm ở 26 cột:
  - 22 cột TRAIN và 4 cột HOLDOUT;
  - **cả 26 cột đều chạy với trễ thủy lực** (`hyst_used = True`; tổng số cột có trễ là 160);
  - không cột nào chạy không trễ bị vi phạm.
- **Ví dụ:**
  - `H_col_0028` (silt): θ = 0,298 trong khi θ_s = 0,46, ψ = +0,017 kPa;
  - `H_col_0318` (sandy clay loam): θ = 0,201 trong khi θ_s = 0,39, ψ = +0,043 kPa.
- Các giá trị ψ dương đều nhỏ, từ 0,01 đến 0,2 kPa.
- **Diễn giải (giả thuyết, chưa kiểm):** đường làm ướt của mô hình trễ trong HYDRUS (iHyst = 1, pwp3_1 D1) có thể chạm
  h ≥ 0 khi θ còn dưới θ_s. Nếu đúng, đây là tính chất của dữ liệu nguồn pwp3_1, không phải lỗi đọc hay lỗi đổi dấu.
  - Hàm đọc không đổi dấu: D6.
  - θ_s lấy đúng lớp chứa từng độ sâu, như `write_hydrus`.
- **Không làm:**
  - không đổi ngưỡng 0,01;
  - không loại 26 cột;
  - không sửa dữ liệu.
- **Quynh quyết định một trong ba hướng**, ở một bước sau, có deviation hoặc plan mới:
  - (a) giữ như hiện nay và ghi giới hạn này vào datasheet;
  - (b) gắn cờ 26 cột;
  - (c) viết lại quy tắc dấu cho cột có trễ thủy lực.
