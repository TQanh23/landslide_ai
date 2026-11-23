# m16_5 plan: HGB chạy song song (shadow mode) trên dashboard

Ngày: 2026-11-23. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m16_5_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `e5629e7` (sau m14_5). Bắt đầu code sau khi m16_4 đã merge và GVHD đồng ý (kế hoạch ĐATN, 23/11: m16_5 thay m16_3, 13–18/12, tùy chọn). Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA mới.

Không sửa: plan, kết quả, mô hình và script m14_5 (`results/m14_5/`, `artifacts/results/m14_5/`); gói m16_1; kết quả m16_4; `src/` ngoài `src/dashboard/` và `src/db/`; `fuse()`, ma trận, ngưỡng, dict QC, `config/`. Không huấn luyện lại, không chọn lại τ, không thêm mô hình hay đặc trưng.

Provenance: chuỗi nút là `SIMULATED_SENSOR` (như m16_1); mưa GPM là `HISTORICAL_REMOTE_SENSING`; xác suất HGB là đầu ra mô hình (`MODEL_OUTPUT`), không phải số đo và không phải nhãn mới của invariant 4.

## 0. Vì sao có m16_5, và đã thấy gì

m14_5 cho Q14_5a `AI_BETTER` theo quy tắc đã đăng ký, nhưng phụ lục mô tả m14_5a cho thấy lợi thế không ổn định (trên SELECT, HGB 0,33 thấp hơn WSR 0,38; ở cùng thời gian báo bật, HGB kém hơn), và Q14_5b `NOT_TRANSFER`. Kết luận đã chốt (kế hoạch ĐATN, 23/11): WSR vẫn là luật chính; HGB chỉ chạy song song để so sánh. m16_5 đưa kết luận đó vào sản phẩm: HGB hiện trên dashboard cạnh WSR nhưng **không bao giờ đi vào mức hiển thị**.

Đã kiểm trước khi viết plan (đọc, không sửa):
- Nút `HYD_TT_2017_k0` của m16_1 chính là nút k = 0 của lần chạy SELECT `TT_ROSETTA3_Ks1_B2p_150_ET0_2017` trong m14_5 (seed 140490): `value_20/40/60` của gói m16_1 bằng `TT_2017_X` trong `m14_5_fig_stash_select.npz` (cùng mẫu NaN, sai khác 0); `wsr_alarm` của m16_1 (placeholder, `wsr`) bằng `TT_2017_wsr` của stash (375 ô); mưa 72 h lệch ≤ 7e−12 mm.
- Stash đã có `TT_2017_p_hgb` (5136 giờ) của HGB 5 seed. Vì vậy xác suất mà m16_5 hiển thị đã có từ m14_5; m16_5 tính lại để kiểm, không tạo mô hình mới.
- Năm 2017 thuộc SELECT: HGB không học năm này, nhưng τ = 0,0068 được chọn trên các năm SELECT có 2017. Trang phải ghi điều này.

## 1. Phạm vi (chốt trước)

- **Mô hình:** chỉ HGB chính của m14_5 (5 seed, trung bình xác suất), τ chính i = 27 (0,006768750009458534) từ `m14_5_selected.json`. Không hiện LR, GRU, HGB-60R, HGB-6h hay τ phụ.
- **Kịch bản:** chỉ `TT_2017`, nút `HYD_TT_2017_k0`, mùa 1/4–31/10/2017. Đây là kịch bản duy nhất nằm trong miền của m14_5 (HYDRUS-1D, cảm biến ảo của m14_3) và có FS để đối chiếu.
  - `MCC_S1` là nút của simulator bể chứa (m13_1), ngoài miền huấn luyện: không chấm, trang ghi lý do.
  - `PUKRONGTA` không có mưa mm: không dựng được 3 đặc trưng mưa, không chấm.
- **Đầu vào của HGB:** chuỗi đo thô như m14_5 (`node_features` xử lý tầng 0 và ô mất), không qua QC của pipeline. Do đó điểm HGB giống nhau ở hai cấu hình QC và không phụ thuộc `health_ok`. Dải health vẫn vẽ cạnh dải HGB.
- **Alarm HGB:** `ai_alarm(p, τ, m)` của m14_5 (điểm p − τ tại ô cuối giờ b = 6k + 5, giữ alarm bằng `hold_alarm`), đợt báo bằng `episodes` của `detectors.py` (khe 6 h), như m14_5.
- **Không đi vào mức:** HGB không được truyền vào `fuse()`, `node_temporal_states` hay bất kỳ cột nào của gói m16_1. Mức hiển thị, lớp thời gian và mốc của m16_1 giữ nguyên từng giá trị.

## 2. Gói dữ liệu m16_5 (`results/m16_5/`)

- `m16_5_model_score.parquet`: một dòng mỗi ô 10 phút của nút (30 816 dòng). Cột: `scenario`, `node_id`, `timestamp` (UTC, lưới 10 phút), `hour_k`, `model` = `HGB`, `tau`, `p` (xác suất của giờ k, chỉ có tại ô b = 6k + 5, NaN ở ô khác), `score` (p − τ, cùng chỗ), `alarm` (bool, sau `hold_alarm`), `output_type` = `MODEL_OUTPUT`, `input_provenance` = `SIMULATED_SENSOR`, `role` = `SHADOW`.
- `m16_5_model_episodes.csv`: đợt báo HGB của nút (bắt đầu, kết thúc, số giờ).
- `m16_5_milestones.csv`: hai mốc mới trong cửa sổ [t_FS − 72 h, t_FS] của m16_1: `HGB_ON_FIRST` (ô alarm HGB bật đầu tiên, lead đến t_FS) và `HGB_ON_AT_T_FS` (alarm tại ô t_FS); kèm dòng `WSR_ON_FIRST` chép từ `m16_1_milestones.csv` để so cạnh nhau.
- `m16_5_season_summary.csv` (mô tả, một nút, không verdict): với HGB và WSR (alarm thô, placeholder) trên cả mùa: số giờ bật, giờ bật mỗi 30 ngày, số đợt, thời lượng đợt trung vị, lead tại t_FS.
- `m16_5_model_card.json`: nguồn mô hình (`m14_5_model_manifest.json`, SHA256 từng file, 21 đặc trưng theo thứ tự, seed, τ, quy tắc chọn τ), verdict m14_5 nguyên văn (Q14_5a, Q14_5b), câu kết luận đã chốt, giới hạn mục 6.
- `m16_5_gate_result.json`, `m16_5_environment.json`, `m16_5_experiment_config.json`, `m16_5_run_log.txt`, `m16_5_mirror_manifest.json`, `m16_5_report.md` (tối đa 1 trang, tiếng Việt).

Kết quả mới duy nhất là `m16_5_season_summary.csv` và hai mốc HGB của một nút. Report ghi đó là mô tả trên một nút, một mùa, không thay kết luận của m14_5.

## 3. Code (chốt trước)

- `experiments/dashboard/m16/run_m16_5_shadow.py`, các bước `build`, `gate`, `mirror`. Import từ `run_m14_5_ai_fs.py` (`Models`, `node_series`, `node_features`, `run_rain`, `ai_alarm`, `read_json`, hằng) và từ `src/temporal/warning/detectors.py` (`episodes`); không chép lại, không sửa script m14_5. Nếu cần gói lại một hàm (ví dụ để đọc `results/m14_5/` mà không ghi vào đó), gói trong m16_5.
- `src/dashboard/data.py`: thêm `model_scores(scenario, node)`, `model_milestones()`, `model_summary()`, `model_card()`; kiểm SHA256 theo `m16_5_mirror_manifest.json`. Không có gói m16_5 thì các hàm trả rỗng và dashboard chạy như m16_2. Các hàm đọc gói m16_1 không đổi.
- `src/dashboard/charts.py`: `node_figure(..., model=None)` thêm một tầng "HGB · chạy song song" (đường p theo giờ, vạch τ, dải alarm). `model=None` cho hình y như hiện tại.
- `views/node.py`: công tắc "Hiện HGB chạy song song", **mặc định tắt**, chỉ có ở `TT_2017`; ở kịch bản khác hiện một dòng lý do. Chú thích cố định dưới tầng: "HGB chạy song song để so sánh, không dùng cho mức hiển thị. Học trên cảm biến ảo của HYDRUS (m14_5); 2017 là năm dùng để chọn ngưỡng."
- `views/replay.py`: thêm một khối dưới hai cột QC: lead `WSR_ON_FIRST` và `HGB_ON_FIRST` cạnh nhau, giờ bật cả mùa của hai bộ báo, cùng câu chú thích.
- `views/about.py`: mục "AI chạy song song": cách HGB được huấn luyện và chấm (m14_5), verdict nguyên văn, kết luận đã chốt, giới hạn; số lấy từ `m16_5_model_card.json`, không gõ tay.
- **CSDL (nếu m16_4 đã merge):** `db/migrations/003_model_score.sql`:
  - `model` (**`model_id`**; `milestone` = `m14_5`, `name`, `tau`, SHA256 manifest mô hình, danh sách đặc trưng `jsonb`, `role` CHECK = `SHADOW`);
  - `model_score` (**(`model_id`, `node_id`, `ts_utc`)**; `p`, `score`, `alarm`; khóa ngoại tới `model`, `node`; CHECK `p` trong [0, 1] hoặc NULL, `ts_utc` đúng lưới 10 phút);
  - `COMMENT ON` tiếng Việt; `load.py` nạp thêm gói m16_5 trong cùng giao dịch; `Repository.model_scores()` ở cả `ParquetRepository` và `PostgresRepository`; `docs.py` sinh lại ERD và từ điển dữ liệu.
  - Không có view nào nối `model_score` vào `site_level` hay `node_state`.
  - Nếu đến 15/12 m16_4 chưa merge: làm phần parquet, bỏ phần CSDL, ghi deviation.

## 4. Gate

- **G1:** SHA256 đầu vào khớp `m14_5_mirror_manifest.json`, `m14_5_model_manifest.json` (từng file mô hình) và `m16_1_mirror_manifest.json`; `feature_names_in_` của 5 mô hình HGB bằng danh sách 21 đặc trưng của manifest (invariant 7).
- **G2 (cùng nút):** `node_series` của m14_5 cho lần chạy `TT_ROSETTA3_Ks1_B2p_150_ET0_2017`, k = 0, seed 140490 bằng `value_20/40/60` của `HYD_TT_2017_k0` trong gói m16_1 (NaN-aware, 0 lệch).
- **G3 (cùng xác suất và alarm):** `p` tính lại bằng `Models.predict` khớp `TT_2017_p_hgb` của `m14_5_fig_stash_select.npz`, sai khác tuyệt đối ≤ 1e−9; alarm dựng lại cho node k = 0 tái lập `detected` và `lead_h` của mọi dòng `HGB_t27`, `node_k` = 0 trong `m14_5_select_main_episodes.csv` (mọi ô của lần chạy này), dùng `truth_cells` và cách chấm của m14_3 như m14_5. Lệch thì dừng.
- **G4 (không đi vào mức):** SHA256 gói m16_1 không đổi sau khi chạy; `data.timeline()` cho mọi tổ hợp giống hệt khi có và không có gói m16_5; test quét `src/fusion/` và phần dựng mức không tham chiếu `model_score` hay gói m16_5.
- **G5 (dashboard):** toàn bộ test m16_2 PASS không sửa; AppTest dựng trang Nút với công tắc HGB bật và tắt ở mọi kịch bản không có exception; tầng HGB chỉ xuất hiện ở `TT_2017`; câu chú thích có mặt; quét chữ cấm của m16_2 PASS; số trên trang Phát lại và Về hệ thống bằng số trong gói m16_5; mỗi trang mở ≤ 5 s với công tắc bật (đo như m16_2).
- **G6 (CSDL, nếu có):** `003` áp hai lần không lỗi; `model_score` có 30 816 dòng; `PostgresRepository.model_scores()` bằng `ParquetRepository.model_scores()` (NaN-aware, 0 lệch); chèn `role` khác `SHADOW`, `p` ngoài [0, 1], ô lệch lưới đều bị từ chối; G1–G6 của m16_4 vẫn PASS, gồm `docker compose up` trên bản clone sạch.
- **G7:** `pytest tests/` PASS (cả hai chế độ nếu có CSDL); smoke test PASS.
- Mọi kiểm thứ tự trong log dùng bộ đếm tăng dần, không dùng `time.time()`.

Dev: tính p cho 7 ngày quanh t_FS, kiểm G2 và G3 trên đoạn đó, dựng trang Nút với công tắc bật. Rồi ghi deviation, commit, chạy chính thức một lần.

## 5. Quy tắc hiển thị (chốt trước)

- Tên tầng luôn là "HGB · chạy song song"; không gọi là cảnh báo, không tô màu mức. Alarm HGB dùng một màu trung tính riêng, khác màu của W1, W3, WSR và của mức.
- Khi hiện HGB, luôn hiện WSR trên cùng trục thời gian.
- Không có số nào nói HGB "tốt hơn" WSR. Trang Về hệ thống ghi verdict m14_5 nguyên văn cùng câu kết luận: "Trên các năm dùng để chọn ngưỡng và khi so ở cùng thời gian báo bật, HGB không tốt hơn WSR, và không chuyển được sang loại đất chưa thấy; vì vậy WSR là luật chính, HGB chỉ chạy song song."
- Banner và chữ cấm của m16_2 giữ nguyên.

## 6. Giới hạn (chốt trước)

- Mọi giới hạn của m14_5 (mục 6 của plan m14_5) và m16_1 áp dụng. Sự thật là FS < 1 của mô hình, không phải sạt lở thật.
- Một nút, một mùa. τ được chọn trên các năm có 2017, nên phần hiển thị này không phải phép thử ngoài mẫu.
- HGB học trên cảm biến ảo có nhiễu lấy từ Pukrongta mùa khô; chưa có bằng chứng HGB dùng được trên cảm biến thật.
- HGB bỏ qua QC và health của pipeline; trên hệ thống thật cần quy tắc riêng cho ô mất và cảm biến hỏng.
- Shadow mode ở đây là hiển thị song song trên dữ liệu phát lại, không phải chạy trực tuyến.

## 7. Đầu ra

Code: `experiments/dashboard/m16/run_m16_5_shadow.py`, thay đổi trong `src/dashboard/` (`data.py`, `charts.py`, `views/node.py`, `views/replay.py`, `views/about.py`), `tests/dashboard/test_model_shadow.py`; nếu có CSDL: `db/migrations/003_model_score.sql`, thay đổi trong `src/db/`, `src/dashboard/repository.py`, `tests/db/`.

Mirror `results/m16_5/` sang `artifacts/results/m16_5/` (mọi file < 10 MB), `artifacts/gates/`, `reports/`. Ảnh chụp trang Nút (công tắc bật) và trang Phát lại bằng `run_m16_2_screens.py` vào `results/m16_5/screens/`. Cập nhật dòng M16 trong `README.md`, mục `src/dashboard` trong `CLAUDE.md` và `config/project.yaml`.
