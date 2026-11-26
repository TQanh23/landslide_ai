# Datasheet: LEWS-Sim v1 (m13_3)

Theo khung *Datasheets for Datasets* (Gebru và cộng sự, 2021), như m12_15. Tệp này do `build_m13_3_sim_dataset.py`
sinh. SHA256, số dòng và seed của từng tệp nằm trong `m13_3_dataset_manifest.json`.

**Không dùng cho vận hành.** Đây là dữ liệu mô phỏng của một prototype nghiên cứu, chưa kiểm chứng ngoài thực địa. Không
được dùng để ra quyết định cảnh báo cho người hay công trình.

## Giới hạn (chốt trước ở plan mục 6, chép nguyên)
Bộ dữ liệu này hoàn toàn là mô phỏng (SIMULATED_SENSOR). Không dùng nó để tuyên bố khả năng dự báo sạt lở, độ ẩm hay áp lực nước ngoài thực tế. Mọi kết quả mô hình học trên bộ này là cận trên trong mô phỏng và phải ghi như vậy. Huấn luyện ở một nguồn rồi chấm ở nguồn khác chỉ đo khoảng cách giữa hai bộ mô phỏng, không đo khả năng chuyển sang dữ liệu thật.

Thêm:
- Ba nguồn có chế độ vật lý không chồng nhau theo thiết kế. Ghép ba nguồn là để quản lý chung (một schema, một
  datasheet, một manifest), không tạo ra một miền dữ liệu liên tục. Mức chồng lấn thật được báo ở
  `m13_3_regime_overlap.csv`.
- Ở nút, `danger` dựa trên θ₆₀ thật, nên gần với kênh đo 60 cm. Phá hủy theo một luật biến dạng giả định (m12_7), không
  phải sạt lở thật.
- HYDRUS: 635 trên 1 200 cột hội tụ, nên đất sét nặng gần như vắng mặt. Nhiễu trong cùng cấp hạt hẹp hơn trong bài
  Carsel & Parrish. Hold-out đã được nhìn (pwp3_1, pwp3_1b).
- Hộp đất: PWP là hàm của θ; IMU theo lịch đặt sẵn; nhãn là quy tắc trên kênh; chỉ có 6 kịch bản tất định, và chỉ một
  kịch bản tới SLIDING. Bản cài đặt lại đúng với code gốc ở mức G3, không được kiểm với hộp đất thật.
- Mưa: nút dùng GPM 0,1° chia theo ngày; HYDRUS dùng mưa trạm Puerto Rico và Oregon cùng GPM Yên Bái; hộp đất dùng mưa
  hằng số. Không nguồn nào là mưa đo tại một sườn dốc Việt Nam.

## Ghi công
Phần hộp đất là bản cài đặt lại mô phỏng M1–M5 của Hoàng Khắc Anh Nhật (repo HoangKhacAnhNhat/simulation, commit a11fa63); phương trình, hằng số và kịch bản là của tác giả.

Nguồn tham số từng mục (tài liệu, hoặc code với file và dòng): `m13_3_box_params_source.md`. Code của tác giả không được
chép vào repo; đầu ra của code gốc không được lưu.

## Mục đích dùng
Được dùng:
- **U1, kiểm thử hệ thống:** chạy chuỗi xử lý (QC, health, đặc trưng, cảnh báo, dashboard) ở hai thang thời gian, trên
  dữ liệu có sự thật mô hình.
- **U2, chuẩn trong mô phỏng:** huấn luyện và chấm *trong cùng một nguồn*, với tập chia ở mục Tách tập. Kết quả ghi là
  "cận trên trong mô phỏng".
- **U3, khoảng cách giữa hai mô phỏng:** huấn luyện ở một nguồn, chấm ở nguồn khác. Kết quả ghi là "khoảng cách giữa
  hai bộ mô phỏng", không phải khả năng chuyển sang dữ liệu thật.

Không được dùng:
- **F1:** để tuyên bố khả năng dự báo sạt lở, độ ẩm hay áp lực nước ngoài thực tế.
- **F2:** để chọn ngưỡng cảnh báo rồi báo cáo ngưỡng đó như đã kiểm định.
- **F3:** để gộp với dữ liệu `THIRD_PARTY_SENSOR` hay `PHYSICAL_SENSOR_LAB` mà không giữ nhãn nguồn.
- **F4:** để huấn luyện mô hình dự đoán nhãn M5 từ kênh M2–M4 rồi gọi đó là học được trạng thái mái dốc. Nhãn M5 là quy
  tắc trên chính các kênh đó.
- **F5:** để dự đoán PWP của hộp đất từ θ rồi gọi đó là cảm biến ảo đã kiểm chứng. PWP ở M3 là một hàm của θ.

## Thành phần
| Tệp | Nguồn | Tập | Chuỗi | Dòng |
|---|---|---|---|---|
| `m13_3_node_train.parquet` | NODE_M13 | TRAIN | 24 | 170 241 |
| `m13_3_node_val.parquet` | NODE_M13 | VAL | 8 | 69 120 |
| `m13_3_node_test.parquet` | NODE_M13 | TEST | 16 | 119 100 |
| `m13_3_node_scenario.parquet` | NODE_M13 | SCENARIO | 3 | 25 920 |
| `m13_3_box_1min.parquet` | BOX_NHAT_REIMPL | ALL | 6 | 900 |
| `m13_3_box_imu_10hz.parquet` | BOX_NHAT_REIMPL | ALL | 1 | 144 000 |
| `(reference) results/pwp3_1/sim/col_*.parquet` | HYDRUS_PWP3 | TRAIN | 512 | 13 455 360 |
| `(reference) results/pwp3_1/sim/col_*.parquet` | HYDRUS_PWP3 | HOLDOUT | 123 | 3 232 440 |

Bảng đi kèm: `m13_3_series.parquet` (một dòng mỗi chuỗi: seed, site hoặc kịch bản, tham số, `clock_kind`, ngày bắt đầu,
số bước, `failed`, `fold_loso`; với HYDRUS thêm đường dẫn và SHA256 của file pwp3_1), `m13_3_channels.csv` (từ điển
kênh: đại lượng, đơn vị, độ sâu, `kind`, `physics_basis`, `origin`, `label_kind`), `m13_3_label_crosswalk.csv` (mọi nhãn;
`equivalent_to` để trống: không nhãn nào của hai nguồn được coi là tương đương), `m13_3_regime_overlap.csv`.

Schema chung: mọi bảng có `source_sim`, `provenance` (luôn `SIMULATED_SENSOR`), `regime`, `series_id` (tiền tố `N_`,
`H_`, `B_`), `split`, `t_rel_s`, `timestamp_utc`, `sampling_s`, `rain_mm` (mưa đầu vào của bước, không bị che khi mất
gói), `rain_provenance`. Tên kênh: `<đại lượng>_<đơn vị>[_<độ sâu>cm]_<meas|true>`; thành phần sai số có đuôi `_err`.
Không quy đổi đơn vị giữa các nguồn: độ ẩm của nút là % thô chưa hiệu chuẩn. Áp lực nước có dấu: dương là áp lực nước lỗ
rỗng, âm là lực hút; ψ của HYDRUS đã có dấu âm trong file gốc; PWP hộp đất ≥ 0. Nguồn nào không có đại lượng thì không có
cột đó.

Đọc: `experiments/iot/m13/m13_3_dataset.py` — `load(source, split=None)`; `load_many(sources, allow_mixed=False)` báo
`ValueError` khi trộn nguồn mà không đặt cờ, và khi đặt cờ thì chỉ nối bảng (không lấy mẫu lại, không điền cột).
HYDRUS không được chép: hàm đọc kiểm SHA256 rồi ánh xạ file pwp3_1 sang schema chung lúc đọc.

## Cách sinh
- **`NODE_M13`** (`FIELD_SLOPE_10MIN`, 600 s, 60 ngày): `simulate_node` của `src/iot/simulator` (m13_1), nhánh C, mưa
  GPM IMERG ngày tách 10 phút dạng tam giác, ngưỡng và nhiễu theo `config/simulator_v1.yaml`, chỉ site `CALIBRATED`
  (YenBai_001). Seed `13300 + i`, kiểm không trùng seed m12_7–m16_x. Chuỗi dừng ở lúc phá hủy.
  Thêm 3 nút `MCC_2017-08-02` của `scenarios.yaml` với seed gốc 9974–9976 (split `SCENARIO`). Đồng hồ `SIM_GPM_DATE`.
- **`HYDRUS_PWP3`** (`SOIL_COLUMN_1D_HOURLY`, 3 600 s, 3 năm): 635 cột HYDRUS-1D OK của pwp3_1 (Richards, Mualem–van
  Genuchten, 25 % có trễ thủy lực), lớp cảm biến có từng thành phần sai số. Đồng hồ `SIM_RAIN_T0` = giờ đầu ra đầu tiên
  của cửa sổ mưa; 624 cột khôi phục ở pwp3_1 D10 không ghi giá trị này nên m13_3 dựng lại bằng `forcing()` của pwp3_1
  và kiểm với mưa trong parquet (deviation).
- **`BOX_NHAT_REIMPL`** (`LAB_BOX_1MIN`, 60 s; IMU 0,1 s): M1 mưa hằng số; M2 bể chứa một lớp; M3 θ trễ τ = 8 phút và
  PWP dương chặn ở 8 kPa; M4 IMU kiểu MPU6050 ở 10 Hz theo lịch trạng thái đặt sẵn (seed 42 của tác giả), một chuỗi
  240 phút dùng chung cho cả 6 kịch bản; C2 liên kết giả thuyết PWP → chuyển động; M5-A và M5-B nhãn theo quy tắc. Đồng
  hồ `SIM_ARBITRARY` (2025-01-01 00:00 UTC).

## Tách tập và lý do
- Nút: TRAIN i = 0–23 (GPM 2017–2018), VAL i = 24–31 (2019–2023), TEST i = 32–47 (2010–2016), theo quy tắc cửa sổ của
  m12_11/m12_15; SCENARIO = 3 nút MCC.
- HYDRUS: giữ cách chia của pwp3_1: `HOLDOUT` = 20 % số cột chọn theo seed 17 (123 cột OK), `TRAIN` = phần còn lại.
  Hold-out đã được nhìn ở pwp3_1 và pwp3_1b.
- Hộp đất: `split = ALL`. Sáu kịch bản quá ít để tách TEST; gợi ý bỏ một kịch bản (`fold_loso` 0–5 trong bảng chuỗi).
  Chuỗi IMU dùng chung cho mọi kịch bản (`fold_loso = -1`).
- Không trộn tập theo chiều ngang: mỗi TRAIN/VAL/TEST/HOLDOUT chỉ chứa chuỗi của một nguồn.

## Chồng lấn giữa các chế độ (Q13_3b, chi tiết ở `m13_3_regime_overlap.csv`)
Độ rộng phần giao của khoảng 5–95 và tỉ lệ so với khoảng của mỗi nguồn:

| Đại lượng | Cặp | Độ rộng giao | Tỉ lệ của A | Tỉ lệ của B |
|---|---|---|---|---|
| rain_intensity | BOX_NHAT_REIMPL × HYDRUS_PWP3 | 0 | 0.00 | 0.00 |
| rain_intensity | BOX_NHAT_REIMPL × NODE_M13 | 0 | 0.00 | 0.00 |
| rain_intensity | HYDRUS_PWP3 × NODE_M13 | 4.88 | 1.00 | 0.71 |
| rain_event_duration | BOX_NHAT_REIMPL × HYDRUS_PWP3 | 0 | 0.00 | 0.00 |
| rain_event_duration | BOX_NHAT_REIMPL × NODE_M13 | 0 | 0.00 | 0.00 |
| rain_event_duration | HYDRUS_PWP3 × NODE_M13 | 8.17 | 0.82 | 1.00 |
| vwc_m3m3 | BOX_NHAT_REIMPL × HYDRUS_PWP3 | 0.128 | 1.00 | 0.39 |
| water_pressure_kpa | BOX_NHAT_REIMPL × HYDRUS_PWP3 | 0 | 0.00 | 0.00 |

## Bằng chứng (m13_3)
G0 PASS, G1 PASS, G2 PASS, G3 PASS, G4 FAIL,
G5 FAIL, G6 PASS (`m13_3_gate_result.json`). Bước này không huấn luyện mô hình và
không chọn ngưỡng.

## Giấy phép và trích dẫn
Hộp đất: xem Ghi công; repo của tác giả không có giấy phép, nên chỉ có bản cài đặt lại từ phương trình, có sự đồng ý của
tác giả (G0). Mưa nút: NASA GPM IMERG V07 (Huffman và cộng sự, NASA GES DISC). Nhiễu cảm biến nút và HYDRUS: bộ dữ liệu
LoRaWAN của Pukrongta và cộng sự (CC BY 4.0). HYDRUS: mưa trạm của pwp1 (D2/D3/D4) và tham số đất Carsel & Parrish (1988).
Bộ dữ liệu không được commit vào repo.

## Bổ sung A1

Bổ sung `m13_3_plan_amendment_A1.md`, thêm sau khi m13_3 đã chạy. G4 và G5 của m13_3 vẫn là FAIL; A1 gắn cờ, không sửa kết quả. Các đoạn ở trên không đổi.

1. **ψ dương ở cột có trễ:** 259 ô có ψ ≥ 0 khi θ < θ_s − 0,01, ở 26 cột HYDRUS có trễ thủy lực. Các ô này đã gắn cờ
   `psi_sign_flag_{d}cm` khi đọc bằng `load("HYDRUS_PWP3")`. Chẩn đoán A1.1, chỉ để báo cáo: 119/259 ô
   (46%) thuộc `DRYING_SCANNING`, 140 ô thuộc `OTHER`, nên kết luận là chưa giải thích được (`UNEXPLAINED`).
   Khi dùng cặp θ–ψ của HYDRUS làm sự thật, lọc bỏ các ô có cờ, hoặc ghi rõ là đã giữ chúng. Danh sách ô:
   `artifacts/results/m13_3a1/m13_3a1_psi_flags.csv`.
2. **Hộp đất không giao hai nguồn còn lại:**
   - Khoảng 5–95 % của hộp đất không giao NODE hay HYDRUS ở cường độ mưa, độ dài sự kiện mưa và áp lực nước.
   - Vì vậy, với hộp đất, chỉ dùng U1 (kiểm thử hệ thống ở thang phút).
   - U2 trong hộp đất không có nghĩa: chỉ có 6 kịch bản tất định, PWP là hàm của θ, và nhãn là quy tắc trên các kênh.
   - U3 có hộp đất ở một đầu là ngoại suy hoàn toàn ra ngoài miền huấn luyện. Không báo nó như "khoảng cách giữa hai mô phỏng".
3. **NODE và HYDRUS:** hai nguồn chồng nhau ở mưa, nhưng không có chung một kênh đo nào. Độ ẩm của NODE là % thô, còn
   HYDRUS dùng m³/m³ và ψ. U3 giữa hai nguồn chỉ có nghĩa cho bài toán mà đầu vào chung là mưa.
4. **IMU hộp đất:** cả 6 kịch bản dùng chung một chuỗi IMU 240 phút (D8), nên IMU không mang thông tin về kịch bản.
5. **Một site:** mọi nút `NODE_M13` cùng ở `YenBai_001`, site `CALIBRATED` duy nhất (D1).
