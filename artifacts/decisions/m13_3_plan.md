# m13_3 plan: bộ dữ liệu mô phỏng ghép LEWS-Sim v1 (nút ảo, cột HYDRUS, hộp đất của Anh Nhật)

Ngày: 2026-11-26. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m13_3_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại commit mà PR của plan này được merge. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không có nội dung LSA.

Không sửa: `src/` (chỉ gọi); `config/simulator_v1.yaml`, `config/sensor_contract_v2.yaml`; `src/iot/quality/thresholds.py`; script và kết quả của m12_x, m13_1, m13_2, m14_x, m15_x, m16_x, pwp1–pwp3 (gồm `results/pwp3_1/sim/`); dữ liệu trong `satelite_data/data/`; repo của Anh Nhật.

Provenance: mọi chuỗi trong bộ dữ liệu là `SIMULATED_SENSOR`. Mưa đầu vào giữ provenance của nguồn gốc ở cột `rain_provenance` (GPM là `HISTORICAL_REMOTE_SENSING`; mưa trạm D2/D3/D4 của pwp3_1 là `THIRD_PARTY_SENSOR`; mưa hằng số của hộp đất là `SIMULATED_SENSOR`).

## 0. Vì sao có m13_3, và những gì đã biết trước

Quynh muốn ghép ba bộ mô phỏng thành một bộ dữ liệu (yêu cầu ngày 26/11). Ba nguồn mô tả ba chế độ vật lý khác nhau, ở ba thang thời gian khác nhau:

| Nguồn (`source_sim`) | Bước | Độ dài chuỗi | Chế độ | Đại lượng chính |
|---|---|---|---|---|
| `NODE_M13`: nút ảo của `src/iot/simulator` (m13_1) | 600 s | 60 ngày | sườn dốc ngoài trời, chưa bão hòa, mưa GPM | độ ẩm thô 20/40/60 cm (%), góc nghiêng, nhiệt độ, độ ẩm không khí, mưa |
| `HYDRUS_PWP3`: cột HYDRUS-1D của pwp3_1 | 3 600 s | nhiều năm | cột đất 1D, lực hút, có trễ thủy lực | θ thật, ψ thật (kPa), VWC đo có sai số tách theo nguồn |
| `BOX_NHAT_REIMPL`: hộp đất M1–M5 của Anh Nhật, cài đặt lại | 60 s (IMU 0,1 s) | vài chục phút | hộp thí nghiệm, gần bão hòa, áp lực nước dương | θ (m³/m³), PWP dương (kPa), IMU, nhãn trạng thái |

Đã biết trước khi viết plan, và là lý do của các giới hạn ở mục 6:
- pwp3_1/1b: mô hình học trên cột HYDRUS không qua G-sim (`SIM2REAL_STOPPED_SIM`).
- m14_5a: lợi thế của HGB so với WSR trên nút ảo không vững.
- M6/M5-E (10/11): hồi quy tuyến tính của Anh Nhật dự đoán PWP cao gấp 3–20 lần trên số đo Quảng Đông. Bộ quy tắc M5 đạt 3/8 (PARTIAL).
- Trong hộp đất, PWP ở M3 là θ trễ 8 phút rồi chặn ở 8 kPa, nên PWP là một hàm của θ. Trạng thái IMU ở M4 được đặt sẵn theo thời gian, không do mưa hay PWP sinh ra. Nhãn M5 là quy tắc áp lên chính các kênh M2–M4.

m13_3 chỉ dựng bộ dữ liệu, kèm datasheet và bộ kiểm. Bước này không huấn luyện mô hình và không chọn ngưỡng.

Câu hỏi (chỉ mô tả, không verdict):
- **Q13_3a:** bộ dữ liệu có qua mọi gate ở mục 7 không?
- **Q13_3b:** ba nguồn chồng lấn nhau đến đâu trên các đại lượng mà cả ba cùng có, gồm cường độ mưa, độ dài sự kiện mưa, độ ẩm và áp lực nước? Bảng `m13_3_regime_overlap.csv` trả lời câu này bằng số, để giới hạn ở mục 6 dựa vào số đo chứ không chỉ dựa vào lập luận.

## 1. Ghi công và giấy phép

Phần `BOX_NHAT_REIMPL` dựa trên repo `HoangKhacAnhNhat/simulation` (commit `a11fa63`) của Hoàng Khắc Anh Nhật. Repo không có giấy phép, nên:
- **Không chép mã.** Code mới được viết lại từ phương trình, hằng số và kịch bản trong tài liệu `image/Tai_lieu_luong_mo_phong_sat_lo_va_AI_cam_bien_ao.md`. Chỉ đọc code của Anh Nhật khi tài liệu thiếu chi tiết. Mỗi chỗ như vậy được ghi vào `m13_3_box_params_source.md`, gồm hằng số, file và dòng.
- **G0 (trước mọi bước khác):** Quynh xác nhận Anh Nhật đồng ý cho (a) cài đặt lại trong repo `landslide_ai` và (b) dùng trong ĐATN với ghi công. Câu trả lời ghi ở dòng đầu của deviations.
  - Nếu chưa đồng ý: dựng bộ dữ liệu chỉ với `NODE_M13` và `HYDRUS_PWP3`, ghi `BOX_PENDING_PERMISSION`, và không commit code hay dữ liệu của phần hộp đất.
- Câu ghi công bắt buộc, có trong datasheet, report và mọi hình có dữ liệu hộp đất: "Phần hộp đất là bản cài đặt lại mô phỏng M1–M5 của Hoàng Khắc Anh Nhật (repo HoangKhacAnhNhat/simulation, commit a11fa63); phương trình, hằng số và kịch bản là của tác giả."

## 2. Ba nguồn

**`NODE_M13`.**
- Gọi `simulate_node(NodeConfig)` của `src/iot/simulator`, nhánh C, mưa GPM chia theo `triangle`, ngưỡng và nhiễu theo `config/simulator_v1.yaml`, và chỉ dùng các site `CALIBRATED`.
- Seed mới `13300 + i`. Kiểm không trùng với mọi seed của m12_7 đến m16_x, theo cách kiểm của `experiments/iot/m13/run_m13_1_port.py`. Trùng thì dừng.
- Chia tập giống m12_15, cho mỗi site:
  - TRAIN: i = 0–23, năm GPM 2017–2018;
  - VAL: i = 24–31, năm 2019–2023;
  - TEST: i = 32–47, năm 2010–2016.
- Thêm kịch bản `MCC_2017-08-02` của `scenarios.yaml` với seed gốc, `split = SCENARIO`.
- Chuỗi dừng ở lúc phá hủy, như simulator.

**`HYDRUS_PWP3`.**
- Đọc các cột `OK` trong `results/pwp3_1/sim/`, kiểm SHA256 từng file với manifest của pwp3_1.
- **Không chép dữ liệu.** m13_3 lưu theo tham chiếu: bảng chuỗi, bản đồ cột và hàm đọc ánh xạ sang schema chung lúc đọc.
- Giữ nguyên cách chia của pwp3_1:
  - `TRAIN` là các cột không thuộc hold-out;
  - `HOLDOUT` là 20 % số cột, chọn theo seed 17.
- Ghi rõ: hold-out đã được nhìn ở pwp3_1 và pwp3_1b.

**`BOX_NHAT_REIMPL`.**
- Cài đặt lại M1–M5 trong `experiments/iot/m13/m13_3_box_reimpl.py`:
  - 6 kịch bản mưa: 20 hoặc 40 mm/h, kéo dài 10, 20 hoặc 30 phút;
  - M2: bể chứa một lớp (kin 0,025, kd 0,003, θ trong 0,10–0,45);
  - M3: θ trễ τ = 8 phút, chặn ở u_cap = 8 kPa;
  - M4: IMU MPU6050 ở 10 Hz;
  - M5: nhãn theo quy tắc và máy trạng thái STABLE/WATER/DEFORMATION/SLIDING.
- Giá trị nào khác các số trên thì lấy theo tài liệu của Anh Nhật, ghi ở `m13_3_box_params_source.md`.
- Không thêm vật lý mới, không đổi hằng số. Seed của M4 giữ như bản gốc; nếu bản gốc không đặt seed thì dùng 17 và ghi deviation.
- `split = ALL`. Sáu kịch bản quá ít để tách một tập TEST, nên datasheet chỉ gợi ý chia kiểu bỏ một kịch bản (`fold_loso` = 0–5).

## 3. Schema chung

Mỗi nguồn lưu bảng rộng riêng ở bước gốc của nó. Mọi bảng có đủ các cột bắt buộc dưới đây, không có giá trị null ở các cột này:

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| `source_sim` | str | `NODE_M13`, `HYDRUS_PWP3` hoặc `BOX_NHAT_REIMPL` |
| `provenance` | str | luôn là `SIMULATED_SENSOR` |
| `regime` | str | `FIELD_SLOPE_10MIN`, `SOIL_COLUMN_1D_HOURLY` hoặc `LAB_BOX_1MIN` |
| `series_id` | str | duy nhất trong toàn bộ dữ liệu, có tiền tố nguồn (`N_`, `H_`, `B_`) |
| `split` | str | theo mục 2 |
| `t_rel_s` | int64 | giây tính từ đầu chuỗi |
| `timestamp_utc` | datetime UTC | đồng hồ mô phỏng (xem `clock_kind`) |
| `sampling_s` | float | 600, 3 600, 60 hoặc 0,1 |
| `rain_mm` | float | mưa đầu vào trong bước (mm), không bị che khi mất gói |
| `rain_provenance` | str | xem đầu plan |

Các bảng đi kèm:
- **Bảng chuỗi** `m13_3_series.parquet`, mỗi chuỗi một dòng. Gồm `series_id`, `source_sim`, `split`, seed, site hoặc kịch bản, tham số đất hoặc hộp, `clock_kind`, ngày bắt đầu, số bước, `failed`, `fold_loso`, đường dẫn và SHA256 của file nguồn với `HYDRUS_PWP3`. Ba giá trị của `clock_kind`:
  - `SIM_GPM_DATE`: nút, bắt đầu ở ngày GPM thật;
  - `SIM_RAIN_T0`: HYDRUS, bắt đầu ở `rain_t0_utc`;
  - `SIM_ARBITRARY`: hộp đất, bắt đầu ở 2025-01-01 00:00 UTC.
- **Từ điển kênh** `m13_3_channels.csv`, mỗi cột dữ liệu một dòng:
  - `source_sim`, `column`, `quantity`, `unit`, `depth_cm`;
  - `kind`: `MEASURED_SIM`, `TRUE_STATE`, `INPUT`, `LABEL`, `ERROR_COMPONENT` hoặc `META`;
  - `physics_basis`: `BUCKET_MODEL`, `RICHARDS_HYDRUS`, `DELAY_FORMULA`, `TIME_SCHEDULE`, `DEFORMATION_LAW`, `RULE_ON_CHANNELS`, `NOISE_MODEL` hoặc `RAIN_INPUT`;
  - `origin`: file và hàm sinh ra cột;
  - `label_kind` cho nhãn: `MODEL_TRUTH` hoặc `RULE_ON_CHANNELS`.
- **Bảng đối chiếu nhãn** `m13_3_label_crosswalk.csv`, liệt kê mọi nhãn của ba nguồn (nút: `danger`, `failed`, nhãn lỗi m12_2; hộp đất: trạng thái M5; HYDRUS: không có nhãn). Mỗi nhãn ghi định nghĩa, cột nó dựa vào và `label_kind`. Cột `equivalent_to` để trống ở mọi dòng: plan này không coi nhãn của hai nguồn là tương đương.

Quy ước tên và đơn vị:
- Tên cột dạng `<đại lượng>_<đơn vị>[_<độ sâu>cm]_<meas|true>`, ví dụ `vwc_rawpct_60cm_meas`, `vwc_m3m3_true`, `pwp_kpa_true`.
- **Không quy đổi đơn vị giữa các nguồn.** Độ ẩm thô (%) của nút là số đo chưa hiệu chuẩn, không được đổi sang m³/m³.
- Áp lực nước có dấu: dương là áp lực nước lỗ rỗng, âm là lực hút. ψ của HYDRUS giữ dấu âm khi chưa bão hòa. PWP của hộp đất ≥ 0.
- Nguồn nào không có đại lượng thì không có cột đó, không điền NaN cho đủ.

## 4. Thang thời gian và chế độ vật lý

- **Không lấy mẫu lại giữa các chế độ.** Mỗi nguồn giữ bước gốc. IMU 10 Hz của hộp đất nằm ở bảng riêng. Bảng hộp đất 1 phút có thêm tổng hợp IMU theo phút (RMS, góc nghiêng trung bình), với `origin` ghi rõ cách tổng hợp.
- **Hàm đọc** `experiments/iot/m13/m13_3_dataset.py`:
  - `load(source, split=None)` trả về bảng của một nguồn theo schema chung.
  - `load_many(sources, allow_mixed=False)` báo lỗi `ValueError` khi `sources` có nhiều hơn một nguồn mà `allow_mixed` không được đặt.
  - Khi `allow_mixed=True`, hàm chỉ nối bảng, giữ `source_sim`, `regime` và `sampling_s`, không lấy mẫu lại, không điền cột.
- **Không trộn tập theo chiều ngang.** Với mỗi nguồn, TRAIN, VAL và TEST/HOLDOUT chỉ chứa chuỗi của chính nguồn đó. Không có tập TRAIN nào gộp hai nguồn.
- `m13_3_regime_overlap.csv` (Q13_3b) cho từng đại lượng chung (cường độ mưa mm/h theo bước, độ dài sự kiện mưa, độ ẩm theo m³/m³ nếu có, áp lực nước kPa) ghi:
  - các bách phân vị 5, 50 và 95 theo nguồn;
  - phần giao của khoảng 5–95 giữa từng cặp nguồn.

## 5. Mục đích dùng

Được dùng:
- **U1, kiểm thử hệ thống:** chạy chuỗi xử lý (QC, health, đặc trưng, cảnh báo, dashboard) ở hai thang thời gian, trên dữ liệu có sự thật mô hình.
- **U2, chuẩn trong mô phỏng:** huấn luyện và chấm *trong cùng một nguồn*, với tập chia ở mục 2. Kết quả ghi là "cận trên trong mô phỏng".
- **U3, khoảng cách giữa hai mô phỏng:** huấn luyện ở một nguồn, chấm ở nguồn khác. Kết quả ghi là "khoảng cách giữa hai bộ mô phỏng", không phải khả năng chuyển sang dữ liệu thật.

Không được dùng:
- **F1:** để tuyên bố khả năng dự báo sạt lở, độ ẩm hay áp lực nước ngoài thực tế.
- **F2:** để chọn ngưỡng cảnh báo rồi báo cáo ngưỡng đó như đã kiểm định.
- **F3:** để gộp với dữ liệu `THIRD_PARTY_SENSOR` hay `PHYSICAL_SENSOR_LAB` mà không giữ nhãn nguồn.
- **F4:** để huấn luyện mô hình dự đoán nhãn M5 từ kênh M2–M4 rồi gọi đó là học được trạng thái mái dốc. Nhãn M5 là quy tắc trên chính các kênh đó.
- **F5:** để dự đoán PWP của hộp đất từ θ rồi gọi đó là cảm biến ảo đã kiểm chứng. PWP ở M3 là một hàm của θ.

## 6. Giới hạn (chốt trước, chép nguyên vào datasheet)

"Bộ dữ liệu này hoàn toàn là mô phỏng (SIMULATED_SENSOR). Không dùng nó để tuyên bố khả năng dự báo sạt lở, độ ẩm hay áp lực nước ngoài thực tế. Mọi kết quả mô hình học trên bộ này là cận trên trong mô phỏng và phải ghi như vậy. Huấn luyện ở một nguồn rồi chấm ở nguồn khác chỉ đo khoảng cách giữa hai bộ mô phỏng, không đo khả năng chuyển sang dữ liệu thật."

Thêm:
- Ba nguồn có chế độ vật lý không chồng nhau theo thiết kế. Ghép ba nguồn là để quản lý chung (một schema, một datasheet, một manifest), không tạo ra một miền dữ liệu liên tục. Mức chồng lấn thật được báo ở `m13_3_regime_overlap.csv`.
- Ở nút, `danger` dựa trên θ₆₀ thật, nên gần với kênh đo 60 cm. Phá hủy theo một luật biến dạng giả định (m12_7), không phải sạt lở thật.
- HYDRUS: 635 trên 1 200 cột hội tụ, nên đất sét nặng gần như vắng mặt. Nhiễu trong cùng cấp hạt hẹp hơn trong bài Carsel & Parrish. Hold-out đã được nhìn.
- Hộp đất: PWP là hàm của θ; IMU theo lịch đặt sẵn; nhãn là quy tắc trên kênh; chỉ có 6 kịch bản tất định, và chỉ một kịch bản tới SLIDING. Bản cài đặt lại đúng với code gốc ở mức G3, không được kiểm với hộp đất thật.
- Mưa: nút dùng GPM 0,1° chia theo ngày; HYDRUS dùng mưa trạm Puerto Rico và Oregon cùng GPM Yên Bái; hộp đất dùng mưa hằng số. Không nguồn nào là mưa đo tại một sườn dốc Việt Nam.

## 7. Gate

- **G0.** Câu trả lời của Quynh về sự đồng ý của Anh Nhật được ghi ở dòng đầu deviations (mục 1).
- **G1.** SHA256 của tệp GPM khớp m13_1. Từng file `results/pwp3_1/sim/` khớp manifest của pwp3_1. Clone của Anh Nhật ở đúng `a11fa63`, nằm ngoài repo và không bị sửa.
- **G2 (nút).** Hai lần sinh cùng seed cho bảng giống hệt, so sánh có xử lý NaN. Không trùng seed với các bước trước. Với 3 nút `MCC_2017-08-02`, số đo khớp `to_long_v2` của m13_1 với cùng seed (≤ 1e-12).
- **G3 (cài đặt lại hộp đất).** Chạy code gốc của Anh Nhật một lần, trong thư mục tạm ngoài repo, rồi so với bản cài đặt lại trên cả 6 kịch bản:
  - θ (M2) và PWP (M3): sai lệch tuyệt đối lớn nhất ≤ 1e-9;
  - nhãn M5: trùng 100 %;
  - IMU (M4): trùng ≤ 1e-9 nếu code gốc có đặt seed. Nếu không, trung bình và độ lệch chuẩn của RMS theo từng trạng thái phải lệch không quá 5 %, và ghi deviation.
  - Không chạy được code gốc: so với các số trong tài liệu của Anh Nhật, ghi deviation và ghi G3 = `PARTIAL`.
  - Không lưu đầu ra của code gốc vào repo hay `results/`.
- **G4 (schema).** Mọi bảng đủ cột bắt buộc, không null. `provenance` chỉ có một giá trị. `series_id` duy nhất. Mọi cột dữ liệu có một dòng trong từ điển kênh, và ngược lại. Kiểm dấu: PWP hộp đất ≥ 0; ψ HYDRUS < 0 khi θ < θ_s − 0,01. `load_many` báo lỗi khi trộn nguồn mà không đặt cờ.
- **G5.** `pytest tests/` PASS, gồm `tests/iot/test_m13_3_dataset.py` mới (kiểm `load_many`, cột bắt buộc, dấu, seed). `git diff main -- src/ config/` rỗng.
- **G6.** Datasheet có đủ đoạn giới hạn ở mục 6 và câu ghi công ở mục 1, chép nguyên (code assert). Manifest có SHA256, số dòng và seed của từng file, cùng các commit.

## 8. Đầu ra

**Code:**
- `experiments/iot/m13/build_m13_3_sim_dataset.py` (stage `dev` chạy 1 site và 2 kịch bản hộp; stage `full`);
- `experiments/iot/m13/m13_3_box_reimpl.py`;
- `experiments/iot/m13/m13_3_dataset.py`;
- `tests/iot/test_m13_3_dataset.py`.

**Kết quả** trong `results/m13_3/`:
- dữ liệu: `m13_3_node_{train,val,test,scenario}.parquet`, `m13_3_box_1min.parquet`, `m13_3_box_imu_10hz.parquet`; HYDRUS chỉ có tham chiếu trong bảng chuỗi;
- bảng đi kèm: `m13_3_series.parquet`, `m13_3_channels.csv`, `m13_3_label_crosswalk.csv`, `m13_3_regime_overlap.csv`, `m13_3_box_params_source.md`;
- `m13_3_dataset_datasheet.md` theo khung Gebru và cộng sự (2021), giống m12_15;
- `m13_3_dataset_manifest.json`, `m13_3_gate_result.json`, `m13_3_environment.json`, `m13_3_experiment_config.json`, `m13_3_run_log.txt`;
- `m13_3_report.md`, tối đa 1 trang, tiếng Việt. Câu đầu nêu kết quả gate và số chuỗi theo nguồn. Câu thứ hai, chép nguyên: "Đây là bộ dữ liệu mô phỏng để kiểm thử hệ thống và làm chuẩn trong mô phỏng; nó không phải bằng chứng về khả năng dự báo ngoài thực tế."

**Mirror** datasheet, manifest, từ điển kênh, bảng đối chiếu nhãn, bảng chồng lấn và `box_params_source` sang `artifacts/results/m13_3/`; gate sang `artifacts/gates/`; report sang `reports/`. Không commit parquet. Cập nhật dòng M13 trong `README.md`.
