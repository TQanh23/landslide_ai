# m16_1 deviations

Plan: `artifacts/decisions/m16_1_plan.md` (`20c0931`). Base: `main` tại `285257f` (có m12_30 `107698b` và plan m16_1, m16_2). Prototype thử nghiệm, không tuyên bố vận hành. Không có nội dung LSA mới.

File này được ghi ngày 2026-11-16, sau khi viết code, chạy dev 3 lần và kiểm đường code 2 lần, trước lần chạy chính thức. D1–D11 do agent ghi, chưa qua duyệt. Không đổi kịch bản, dict QC, quy tắc, ngưỡng, ma trận hay `fuse()`. Không sửa `src/`, `config/`, script hay kết quả của milestone trước.

## Code và đầu vào

- **D1. Dùng lại, không chép.** `experiments/dashboard/m16/run_m16_1_build_data.py` import:
  - từ `run_m15_2_wsr_fusion.py`: `check_inputs`, `wsr_params`, `context`, `case_a`, `case_b`, `pipeline`, `states_and_timeline`, `wsr_health`, `gate_g1c`, `same_nan`; qua module này là m15_1 (`fuse_frame`, `gate_g3`, `durations`, `level_colors`), m14_3, m14_4;
  - từ `run_m12_6_ingestion_replay.py`: `build_envelopes`, `TAGS`, `NODES`, `SAMPLING_PERIOD`, bàn thử m12_2 (`load_native`, `INPUTS`).
  - **Đổi dict QC:** tên `run_pipeline` trong module m15_2 được gắn `thresholds=<dict>` trong lúc gọi `pipeline` (cách của `m15_2_rerun` m12_28/m12_30). Script và kết quả m15_2 không đổi.
  - **Viết lại vì nằm trong thân `main` của m12_6, không phải hàm:** 4 dòng dựng envelope Node1, Node2 và gọi `run_pipeline` (thêm `thresholds`); bảng `qc_summary` và số ô theo `health_state`.
  - **Cột thêm** (hàm `extras`): giá trị, cờ QC, health của 20 và 40 cm đọc từ `qc_health` như `node_temporal_states` đọc 60 cm; x̃₆₀ và M(t) từ `detectors.ws_score`; mưa 10 phút là mảng mưa truyền vào WSR.
- **D2. G1, 84 file khớp** (cả ở dev):
  - m14_2, m14_3, m14_4, m15_1: `check_inputs` của m15_2 (manifest như m15_2 D2);
  - m15_2: `m15_2_mirror_manifest.json` so với `results/m15_2/`;
  - m12_30, m12_6: không có manifest, nên bản mirror trong `artifacts/results/` được so với `results/` (như m15_2 D2 làm với m15_1);
  - Pukrongta: `INPUTS` của m12_2 (Node1, Node2); lsa2_8: hai raster qua `SpatialLayer.from_tif` (dừng nếu lệch manifest).
  - `data/m14_2/gpm_TT.csv` không có trong manifest nào. SHA256 (`5abe2d54…a259e`) được ghi vào `m16_1_experiment_config.json`. Kiểm gián tiếp bằng G4: số ô alarm WSR trước pipeline của `HYD_TT_2017_k0` phải bằng `m15_2_port_check.csv` (tính từ file này ngày 10/11).
  - Thứ tự: `mark()` (bộ đếm, như m12_30 D6). G1 cần `experiment config written` < `nodes start`.

## Kịch bản và bảng (plan mục 1, 2)

- **D3. Cột và tên.**
  - `scenario` là tên của plan (`TT_2017`, `MCC_S1`, `PUKRONGTA`). Cột `scenario` của m15_2 thành `source_scenario`; cột `case` bỏ. Thêm `qc_thresholds`, `transmission`, `rain_10min`, `ws_xt60`, `ws_M`, `ws_score`, kênh 20/40 cm.
  - Vị trí `MCC_S1` giữ `SITE_HIGH/MEDIUM/LOW` của m15_1 (để G2 so được); vị trí `TT_2017` là `TT_SITE_HIGH/MEDIUM/LOW`.
  - `PUKRONGTA`: chỉ quy tắc `w1` (không có mưa mm). W3, `temporal_class`, `level`, `site_id` để trống, `spatial_class` = `NONE`, cờ ngoài miền trống. `health_ok` (health 60 cm và nghiêng) được giữ như cột health. Lưới thời gian là lưới 10 phút của pipeline cho từng node.
  - Một schema cho mọi phần (`string`, `boolean`, `float64`, `datetime64[ns, UTC]`). Mỗi phần kịch bản × QC được ghi parquet rồi gộp bằng `ParquetWriter` (zstd), mỗi lần một phần trong RAM; thư mục phần bị xóa sau khi gộp.
- **D4. Nút `TT_2017`.** `case_b` của m15_2 dựng cả 3 mùa có đợt của cấu hình chính. 3 nút đi qua một lần `run_pipeline` như m15_2 (và m12_30 A2); chỉ giữ `HYD_TT_2017_k0`. Mưa giờ đặt vào ô 6k (m15_2 D3). Ô b = 6(k + 1) − 1 có thời điểm t_FS − 10 phút (m14_3 D3).
- **D5. Mốc phát lại** (`m16_1_milestones.csv`, quy tắc `wsr`, mỗi cấu hình QC). Cửa sổ là [b − 432, b], như m15_2.
  - `T_FS_MINUS_72H` = ô b − 432; `R72_GE_80MM_FIRST` = ô đầu tiên trong cửa sổ có R72 ≥ r; `WSR_ON_FIRST` = ô đầu tiên trong cửa sổ có `wsr_alarm` (alarm thô, trước health); `LEVEL_GE_ADVISORY_FIRST` = ô đầu tiên trong cửa sổ có mức ≥ `ADVISORY`, mỗi vị trí một dòng; `T_FS` = ô b.
  - Cột: ô, `bin_timestamp_utc`, `t_fs_utc`, lead = (b − ô) / 6 giờ, giá trị (R72, mức hoặc FS), `health_ok` tại ô.
- **D6. Đợt** (`m16_1_episodes.csv`).
  - Đợt báo: `detectors.episodes` trên alarm thô W1, W3, WSR, theo kịch bản × QC × quy tắc × nút (không lọc health).
  - Đợt FS < 1: bắt đầu là t_FS của m14_3 (`danger_starts`), kết thúc là giờ cuối của chuỗi giờ liên tiếp FS < 1. Cột QC và quy tắc ghi `n/a`, vì đó là đầu ra mô hình.
- **D7. Bản đồ.**
  - `warning_config.yaml` chỉ có màu theo mức, không có màu theo lớp. Mỗi lớp lấy màu của mức mà một nút khỏe, không bộ báo nào bật, sẽ có ở lớp đó (ô `<lớp>_Low` của ma trận): High → WATCH, Medium → ADVISORY, Low → NORMAL.
  - Lớp 0 trong suốt. Pixel ngoài miền huấn luyện có alpha 90, pixel trong miền 200.
  - Chiếu sang EPSG:4326 bằng `reproject` (nearest), mỗi pixel ra bằng 4 pixel 30 m (hệ số ghi vào config và `m16_1_map_bounds.json`). Ở kiểm đường code: 1078 × 859 px, 133 KB.

## Gate (plan mục 3)

- **D8. G2.** So mọi cột của `m15_2_fused_timeline.parquet` ca A trừ `case`, `stage`; `scenario` của m15_2 so với `source_scenario`. Cả hai quy tắc. Ở dev, so phần chung đến gói nhận cuối của đoạn cắt 30 ngày (m15_2 D7).
- **D9. G3.**
  - So với các dòng `CALIBRATED_THIRD_PARTY_M12_30` của `m12_30_m15_2_rerun.csv`: `n_bins`, `n_wsr_on`, `n_wsr_on_health_ok`, `n_wsr_on_rain_ok`, `n_health_ok`, mọi cột `qf60_*`, `health60_*` (số đếm, so tuyệt đối) và `node_degraded_share_rule_{w1,wsr}`. `MCC_S1`: 3 nút và dòng `ALL`; `TT_2017`: chỉ dòng `HYD_TT_2017_k0`. Tính bằng `wsr_health` của m15_2; tỷ lệ `NODE_DEGRADED` theo nút từ timeline (không phụ thuộc vị trí).
  - **Tỷ lệ so với rtol 1e−12.** m12_30 ghi CSV với 16 chữ số có nghĩa, nên lần kiểm đường code 1 lệch ở chữ số cuối (ví dụ 0,07488425925925926 và 0,0748842592592592), giống m12_6 D1. Số đếm vẫn so tuyệt đối.
  - `m12_30_s1_fusion.csv`: thời lượng (`n_bins`) mỗi mức ở mỗi vị trí, nút `ALL`, quy tắc `w1`, và số ô `NODE_DEGRADED`.
- **D10. G4–G7.**
  - G4: t_FS của `TT_2017` là đúng một thời điểm, 2017-10-10 22:00; hai dòng G1(b) (noiseless, measured) PASS so với m14_4 và cùng số ô alarm với `m15_2_port_check.csv`; `gate_g1c` của m15_2 cho đợt này PASS (`m14_4_episodes.csv`).
  - G5: số ô theo (node, sensor, `qc_profile`, cờ, lý do) và theo `health_state` so với `m12_6_qc_summary.csv` và các dòng `state` của `m12_6_health_summary.csv`, ghép ngoài (thiếu dòng cũng là lệch).
  - G6: `gate_g3` của m15_1 cho từng kịch bản × QC × quy tắc có ghép; 3 vị trí `TT_2017` có lớp 1, 2, 3, đúng nhãn, trong miền.
  - G7: mọi `provenance` thuộc invariant 4; một provenance mỗi (kịch bản, nút) và đúng nhãn của kịch bản; provenance trong `qc_health` của pipeline bằng nhãn của dòng; `rain_provenance` chỉ là `HISTORICAL_REMOTE_SENSING`, `spatial_provenance` chỉ là `HISTORICAL_EVENT`, cả hai trống ở `PUKRONGTA`; `pytest tests/` và smoke test.

## Dev và kiểm đường code (plan mục 3)

- **D11. Dev 3 lần, kiểm đường code 2 lần.** Ra scratchpad, đã xóa.
  - **Dev 1:** G1 (84/84), G2 (24 768 dòng) PASS; G7 FAIL: `pytest tests/` báo 1 test hỏng, nhưng script chỉ giữ dòng tổng kết nên không biết tên test. Chạy riêng `pytest tests/` 4 lần sau đó: đều 238 PASS. Script từ đó ghi các dòng `FAILED`.
  - **Dev 2:** G1, G2, G7 PASS.
  - **Kiểm đường code 1** (`main("pathcheck", <scratch>)`: đủ 3 kịch bản × 2 QC, như kiểm đường code của m15_2 D7): G1, G2 (155 520 dòng), G4, G5, G6 PASS; G3 FAIL vì độ chính xác CSV (D9); G7 FAIL vì tiến trình pytest con dừng với mã `0xC0000005` (access violation) ở test thứ 8 (`test_m15_1_matrix`, thuần Python). Chạy riêng ổn định, nên lỗi gắn với tiến trình cha đang giữ nhiều dữ liệu.
  - **Sửa:** phần dựng dữ liệu tách thành `build()`; pytest và smoke chạy sau khi `build()` trả về và `gc.collect()` (có `mark`). pytest chạy với `-X faulthandler` và ghi 25 dòng cuối stderr nếu hỏng. Không chạy lại test để "lấy PASS"; một lần chạy mỗi lượt.
  - **Kiểm đường code 2:** G1–G7 PASS; timeline 697 366 dòng, 5,5 MB. **Dev 3** (code sau khi sửa): G1, G2, G7 PASS.
  - Kiểm đường code chạy đúng chuỗi của lần chính thức, nên đã thấy cùng các số (code tất định). m16_1 không có verdict; report chỉ dùng lần chạy chính thức.

## Sau lần chạy chính thức (2026-11-16)

- **D12. Lần chạy chính thức và nguyên nhân crash pytest.** Lần chạy chính thức (`f0a50ae`, 100 s): G1–G7 PASS, 238 test và smoke test PASS trong G7.
  - Ở bước 4, một lần `pytest tests/` chạy độc lập (không có tiến trình cha nặng) cũng dừng giữa chừng: đầu ra chỉ có dấu chấm, không có dòng tổng kết. Chạy lại với `-X faulthandler`: 238 PASS.
  - Vậy nhận định ở D11 ("lỗi gắn với tiến trình cha đang giữ nhiều dữ liệu") không đúng: pytest đôi khi crash trên máy này, kể cả khi chạy riêng. Nguyên nhân chưa rõ, không do code m16_1 (lần crash ở D11 xảy ra ở test thứ 8, thuần Python).
  - Cách tách `build()` và chạy test sau `gc.collect()` vẫn giữ; nó vô hại. Kết quả chính thức không đổi, không chạy lại.
