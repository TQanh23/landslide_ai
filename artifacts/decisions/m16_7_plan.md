# m16_7 plan: đổi mô hình chạy song song trên dashboard từ HGB m14_5 (H5) sang R7 (RF m14_7)

Ngày 2026-12-14. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m16_7_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `1cc045c` (đã có m14_11). Quynh chọn phương án "Đổi sang R7 (m16_7 mới)" ngày 14/12. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không gọi trang hay tầng nào là digital twin. Sự thật là FS < 1 của mô hình HYDRUS, không phải sạt lở thật.

Không sửa: plan, kết quả, mô hình, script của m14_1–m14_11; gói m16_1, m16_5 (giữ nguyên, kể cả bảng `model`, `model_score` trong PostgreSQL); `fuse()`, `node_temporal_states`, ma trận, ngưỡng, dict QC, `config/`, `src/` ngoài `src/dashboard/`; `db/migrations/`. **Không học lại, không chọn lại τ.** R7 không đi vào `fuse()`, mức hiển thị hay bất kỳ cột nào của gói m16_1; WSR vẫn là luật chính.

Provenance: chuỗi nút `SIMULATED_SENSOR` (dải nhiễu `THIRD_PARTY_SENSOR`), mưa IMERG 30 phút × GPM ngày `HISTORICAL_REMOTE_SENSING`, h, θ, FS `SIMULATED`, xác suất R7 `MODEL_OUTPUT`.

## 0. Vì sao, và những gì đã thấy trước

Dashboard (m16_5) đang hiện H5 = HGB của m14_5. Trên nút `HYD_TT_2017_k0` H5 trông bình thường (8,1 giờ bật / 30 ngày) vì nút này dùng mưa ngày chia đều 24 giờ, đúng loại dữ liệu có lối tắt (m14_6 D17, `artifacts/errata/m14_rain_shortcut.md`). Với mưa trong ngày thật, H5 có 100 % nút-mùa nặng và trung vị 32 báo sai mỗi nút-mùa (m14_11). R7 là nhánh duy nhất đạt Q14_7a và có nhãn `SHADOW_CANDIDATE_INSILICO` (m14_11).

R7 học trên mưa IMERG trong ngày nên **không chấm trên nút `HYD_TT_2017_k0`** (mưa chia đều; chấm ở đó là đưa R7 ra ngoài miền dữ liệu của nó, lỗi ngược với H5). m16_7 hiện R7 trên **một lần chạy riêng của m14_7**, cùng cấu hình chính, mưa IMERG, trong một tầng riêng của trang Nút; kịch bản `TT_2017` và mức ghép của m16_1 giữ nguyên.

**Đã thấy trước khi viết plan:** mọi kết quả gộp của m14_7, m14_10, m14_11; bảng sự thật `m14_7_confirm_episodes_truth.csv` (số đợt FS < 1 theo năm và ô, không có bộ báo nào), dùng để chọn lần chạy ở mục 1. **Chưa xem:** chuỗi, xác suất, alarm hay dòng đợt của bất kỳ bộ báo nào ở lần chạy được chọn.

## 1. Lần chạy hiển thị (chọn chỉ theo sự thật)

Quy tắc: trong các lần chạy CONFIRM dùng được của m14_7 ở TT, đất `ROSETTA3_Ks1`, cột `B2p_150` (cấu hình chính m14_2, D16), lấy **năm muộn nhất** có ít nhất một đợt FS < 1 ở ô chính (z = 150, c′ = 5, φ′ = 30, β p50). Theo bảng sự thật: **`TT_ROSETTA3_Ks1_B2p_150_ET0_2025`** (1 đợt ở ô chính). Nút k = 0 (seed m14_7), mùa 1/4–31/10/2025. CONFIRM nằm ngoài mẫu với cả R7 và WSR (τ, κ, r chọn trên SELECT). Không đổi lần chạy sau khi đã xem chuỗi.

## 2. Gói m16_7 (`results/m16_7/`, dựng trên máy Quynh)

Script `experiments/dashboard/m16/run_m16_7_r7_shadow.py`, bước `build`, `mirror`. Import từ `run_m14_7_hourly_rain.py` (`context7`, `runs_of`, `obs_of`, `Models7`, `score_run`) và qua đó m14_2–m14_6 (`run_rows`, `make_alarms`, `season_axis`); không chép lại, không import m14_10 (nó thay `node_series`).

- `m16_7_series.parquet`: một dòng mỗi ô 10 phút của nút: `timestamp` (UTC), `hour_k`, `value_20/40/60` (chuỗi đo M của m14_7), `rain_10min` (mưa giờ IMERG / 6), `rain_72h`, `wsr_alarm` (WSR κ 1, r 80 của m14_5 trên chuỗi này), `p` (R7, ô cuối giờ, NaN ở ô khác), `score` = p − τ, `r7_alarm`, `provenance`, `rain_provenance`, `output_type`, `role` = `SHADOW`.
- `m16_7_truth.parquet`: FS theo giờ của ô chính, cờ đầu đợt (t_FS).
- `m16_7_milestones.csv`: mỗi đợt FS < 1 ở ô chính: t_FS, lần bật đầu tiên của WSR và của R7 trong [t_FS − 72 h, t_FS], lead (h); alarm tại t_FS.
- `m16_7_season_summary.csv` (mô tả, một nút, một mùa): với WSR và R7: giờ bật, giờ bật / 30 ngày, số đợt alarm, số đợt alarm xa mọi đợt nguy hiểm của ô chính.
- `m16_7_model_card.json`: manifest R7 (`m14_7_model_manifest.json` SHA256, file, seed, siêu tham số, 21 đặc trưng theo thứ tự, bảng TRAIN), τ và quy tắc chọn (`m14_7_selected.json`), nhánh R7 của Q14_7a nguyên văn (`m14_7_verdict.json`), Q14_11a/b và nhãn tổng (`m14_11_verdict.json`), các số của thẻ sẵn sàng m14_11 cho WSR, R7, H5, lần chạy và quy tắc chọn (mục 1), câu kết luận và giới hạn (mục 5, nguyên văn).
- `m16_7_gate_result.json`, `m16_7_environment.json`, `m16_7_run_log.txt`, `m16_7_report.md` (≤ 1 trang), `m16_7_mirror_manifest.json`. Mirror vào `artifacts/results/m16_7/` (gói nhỏ, mirror toàn bộ), gate vào `artifacts/gates/`. Không mirror file mô hình (214 MB): dashboard chỉ đọc điểm đã chấm.

## 3. Dashboard (`src/dashboard/`)

- `data.py`: hàm đọc gói m16_7 (`shadow_available`, `shadow_series`, `shadow_truth`, `shadow_milestones`, `shadow_summary`, `shadow_card`), SHA256 so `m16_7_mirror_manifest.json`, `M16_7_DATA_DIR` để đổi thư mục, `st.cache_data`. Đọc từ file ở cả chế độ parquet và PostgreSQL (như file tĩnh; không thêm bảng, không migration). Không có gói → trang như trước m16_7 trừ tầng H5.
- `views/node.py`: công tắc `node_shadow` đổi nhãn thành "Hiện AI chạy song song (R7)", mặc định tắt, `?ai=1` bật khi mở phiên; chỉ ở `TT_2017`. Bật thì vẽ **một hình thứ hai** dưới hình chính (`charts.shadow_figure`): độ ẩm 20/40/60, mưa 10 phút và 72 h, p của R7 với vạch τ, dải alarm WSR và R7 cạnh nhau (màu trung tính, không màu mức), FS ô chính với t_FS; tiêu đề ghi rõ lần chạy (TT 2025, mưa IMERG, m14_7), không phải nút của hình chính. Hình chính và `charts.node_figure` không còn tầng H5 (`model` = None).
- `views/replay.py`: bỏ khối H5 so với WSR. `views/about.py`: mục "AI chạy song song" lấy mọi số từ `m16_7_model_card.json`; thêm đoạn lịch sử H5 (lối tắt mưa ngày, số m14_11 của H5) từ cùng card.
- Gói m16_5 và bảng `model`, `model_score` giữ nguyên làm hồ sơ; dashboard không đọc nữa. Không xóa code đọc m16_5 trong `repository.py` (test m16_4/m16_5 của DB giữ nguyên).
- Chữ cố định dưới tầng: "R7 chạy song song để so sánh, không dùng cho mức hiển thị; WSR là luật chính. Học trên cảm biến ảo của HYDRUS với mưa IMERG trong ngày (m14_7); 2025 là năm kiểm (CONFIRM), không dùng để chọn ngưỡng." Không dùng chữ cấm của m16_2.

## 4. Gate

- **G1 (invariant 7):** `Models7` nạp R7 với SHA256 khớp `m14_7_model_manifest.json`; `feature_names_in_` = 21 đặc trưng của manifest; τ = τ R7 của `m14_7_selected.json`.
- **G2 (tái lập):** `score_run` của m14_7 trên lần chạy mục 1, nút k = 0, bộ báo WSR và R7: mọi dòng đợt (ô, t_FS, `detected`, `lead_h`) trùng `m14_7_episodes.csv` (mirror, chế độ `measured`, `node_k` = 0), NaN-aware, ≤ 1e−9; và `r7_alarm`, `wsr_alarm` của `m16_7_series.parquet` sinh ra đúng các đợt đó. Lệch thì dừng.
- **G3 (không đi vào mức):** code mức (`src/fusion`, `src/temporal`, hàm mức của `data.py`, `repository.py`, `db/migrations/002–004`) không nhắc gói m16_7; timeline m16_1 như nhau khi có và không có gói.
- **G4 (dashboard):** `pytest tests/dashboard` PASS, gồm test mới `tests/dashboard/test_shadow_r7.py`: trang Nút dựng ở mọi kịch bản × QC × luật × nút với công tắc bật và tắt, không exception; hình thứ hai chỉ có ở `TT_2017` khi bật, luôn có WSR và câu cố định; không còn tầng H5; số ở trang Về hệ thống bằng card; quét chữ cấm. Test m16_5 G5 đổi theo thiết kế mới (D trước khi chạy); G4 m16_5 giữ.
- Thời gian trang Nút với công tắc bật: đo như m16_2, chỉ mô tả (máy Quynh đã cho G4 thời gian FAIL ở m16_4, m16_5 vì máy chậm).
- Gate FAIL: dừng, ghi deviation, báo Quynh.

## 5. Kết luận và giới hạn (chốt trước, chép vào card và report)

Câu kết luận: "R7 chạy song song với WSR để so sánh. Trong mô phỏng, R7 đạt các điều kiện tối thiểu đã đăng ký trước để chạy song song (m14_11): không thêm báo sai cho người vận hành và chạy kịp nhịp đo. WSR vẫn là luật quyết định mức hiển thị. Kết quả chưa được kiểm chứng ngoài thực địa."

Giới hạn:
- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định, không phải sạt lở thật.
- Một nút, một mùa: số trên dashboard là mô tả, không thay kết quả gộp của m14_7, m14_11.
- Lần chạy R7 dùng mưa IMERG; kịch bản `TT_2017` của dashboard dùng mưa ngày chia đều. Hai hình không cùng chuỗi, không so từng ô.
- Nhãn Q14_7a của R7 sát ngưỡng (ΔE_12 +0,0502 so với +0,05). R7 chủ yếu dựa vào mưa (m14_9); mô hình chỉ mưa gần bằng R7 (m14_10, m14_11). Không chuyển được sang đất khác (m14_5).
- R7 không qua QC, health hay fusion; chạy trên chuỗi đo thô như khi học.

**Không được viết:** "AI cảnh báo sớm hơn WSR", "AI phát hiện nhiều hơn" như kết luận, "chứng minh thực tiễn", "sẵn sàng vận hành", "digital twin".

## 6. Thứ tự và thời hạn

1. Commit plan (PR riêng). 2. Viết builder, sửa dashboard, test (máy cloud; test dashboard chạy với gói giả trong `tmp_path` vì gói thật chỉ có sau `build`). 3. Commit code, deviation; PR. 4. Quynh merge, chạy `build` → `mirror` → `pytest tests/dashboard` theo prompt `prompts/m16_7_r7_shadow_prompt.md`, mở PR kết quả. Xong trước đóng băng code 20/12.
