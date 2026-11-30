# pwp3_1: nguồn tham số của bộ mô phỏng

Nhãn: `SIMULATED_SENSOR`. Đây chỉ là kiểm code, không phải bằng chứng.

## Carsel & Parrish (1988), trung bình theo cấp hạt USDA

Nguồn gốc: Carsel, R.F. & Parrish, R.S. (1988). Developing joint probability distributions of soil water retention
characteristics. *Water Resources Research* 24(5), 755–769. Bảng giá trị trung bình được chép lại trong danh mục
đất (soil catalog) của HYDRUS-1D.

| cấp hạt | θr | θs | α (1/cm) | n | Ks (cm/ngày) |
|---|---|---|---|---|---|
| sand | 0,045 | 0,43 | 0,145 | 2,68 | 712,8 |
| loamy sand | 0,057 | 0,41 | 0,124 | 2,28 | 350,2 |
| sandy loam | 0,065 | 0,41 | 0,075 | 1,89 | 106,1 |
| loam | 0,078 | 0,43 | 0,036 | 1,56 | 24,96 |
| silt | 0,034 | 0,46 | 0,016 | 1,37 | 6,0 |
| silt loam | 0,067 | 0,45 | 0,020 | 1,41 | 10,8 |
| sandy clay loam | 0,100 | 0,39 | 0,059 | 1,48 | 31,44 |
| clay loam | 0,095 | 0,41 | 0,019 | 1,31 | 6,24 |
| silty clay loam | 0,089 | 0,43 | 0,010 | 1,23 | 1,68 |
| sandy clay | 0,100 | 0,38 | 0,027 | 1,23 | 2,88 |
| silty clay | 0,070 | 0,36 | 0,005 | 1,09 | 0,48 |
| clay | 0,068 | 0,38 | 0,008 | 1,09 | 4,8 |

**Mức độ kiểm tra (đọc kỹ):**
- Clay loam khớp từng số với `CP_CLAY_LOAM` mà m14_1 đã dùng. `build_sim_corpus.check_table()` assert điều này mỗi lần chạy.
- 11 cấp còn lại **chưa được đối chiếu với một bản in độc lập trong bước này**:
  - trang VS2DTI của USGS (các loại đất "CP") trả HTTP 403;
  - chương 7 của EPA 3MRA chỉ nêu tên nguồn, không có bảng số;
  - trang medfate (rdrr.io) không có bảng;
  - bản cài HYDRUS-1D trên máy chỉ có các file chạy tính toán, không có danh mục đất của GUI.
- **Cập nhật 19/11/2026:** đã đối chiếu cả 12 hàng, tất cả khớp; xem mục Đối chiếu 19/11.
- Các số trên là bảng chuẩn như được chép trong danh mục đất của HYDRUS-1D. Quynh nên đối chiếu với Bảng 3 của bài
  gốc (hoặc danh mục đất trong GUI HYDRUS-1D) trước pwp3_2, và ghi lại kết quả.

**Nhiễu trong lớp** (plan mục 3): log10 α + N(0; 0,2), log10 Ks + N(0; 0,4), n + N(0; 0,05·n) rồi cắt n ≥ 1,05. θr, θs
giữ ở giá trị trung bình của cấp hạt.

## Hysteresis

Dùng tùy chọn của HYDRUS-1D: iModel = 0, iHyst = 1 (hysteresis chỉ ở đường giữ nước), iKappa = −1 (bắt đầu từ nhánh
khô). Bảng vật liệu có 10 cột `thr ths Alfa n Ks l thm thsW AlfaW KsW`, với thm = thsW = θs, AlfaW = 2·α, KsW = Ks.
`phydrus` 0.2.0 có tham số `hysteresis` nhưng chỉ chấp nhận 6 cột vật liệu, nên bảng được gán trực tiếp vào
`ml.materials`. Định dạng 10 cột đã được đối chiếu với ví dụ `Examples/Direct/2HYSTER/Selector.in` của bản cài HYDRUS.
Không dùng xấp xỉ hai đường khô/ướt.

## Mưa

| nguồn | file | kiểm SHA256 |
|---|---|---|
| D2 Puerto Rico, các trạm có ≥ 3 năm | `results/pwp1_2/pwp1_2_d2_rain_10min.parquet` | so với `results/pwp1_2/pwp1_2_input_hashes.csv` |
| D3 Oregon (RG_mm, chung cho mọi hố) | `results/pwp1_1/pwp1_1_d3_1h.parquet` | như trên |
| D4 Sitka (precip_mm) | `results/pwp1_1/pwp1_1_d4_10min.parquet` | như trên |
| GPM IMERG ngày, YenBai_001 | `satelite_data/data/gpm_imerg_csv/YenBai_001_*` | SHA256 LF so với `config/simulator_v1.yaml` (quy tắc m12_10, trong `rain.load_gpm`) |

- Chọn nhóm nguồn đều nhau (D2, D3, D4, GPM), rồi chọn trạm và một cửa sổ 3 năm có ≥ 90% số giờ hợp lệ. NaN → 0.
- Mưa ngày GPM được tách ra bước 10 phút bằng `rain.gpm_rain` (dạng tam giác), rồi cộng lại theo giờ.
- Hệ số nhân U(0,7; 1,3).
- Năm spin-up là năm đầu của cửa sổ, lặp lại trước cửa sổ.

## Nhiễu VWC (Pukrongta TRAIN)

Lấy từ khóa `noise_ranges` của `config/simulator_v1.yaml` (m12_7, `THIRD_PARTY_SENSOR`, nửa TRAIN). File này không bị
sửa.
- Mỗi chuỗi rút đều trong khoảng của độ sâu 20/40/60 cm. Độ sâu > 60 cm dùng khoảng của 60 cm.
- AR(1) của `src/iot/simulator/sensor.ar1` được lấy mẫu theo giờ: φ^6, giữ nguyên độ lệch chuẩn dừng.
- Glitch theo giờ với xác suất 1 − (1 − p)^6, độ lớn 3 + Exp(excess), dài 1 giờ.
- Đơn vị "soil %" của Pukrongta được đổi thành m³/m³ bằng cách nhân 0,01.

## Đối chiếu 19/11/2026

Chép nguyên A1.6 của `experiments/pwp/pwp3_0/pwp3_0_amendment_A1.md` (`971b5c4`); không đổi số nào trong bảng trên.

- **Bảng Carsel & Parrish: đã xong (19/11/2026).** Cả 12 hàng đã được đối chiếu với các bảng 2–5 của bài gốc (bản PDF Quynh tải lên) và đều khớp:
  - θs lấy từ Bảng 2, θr từ Bảng 3;
  - Ks (cm/h, nhân 24) và α lấy từ Bảng 4;
  - n lấy từ Bảng 5.

  Việc "đối chiếu trước khi đóng băng" coi như đóng. Ghi kết quả này vào `pwp3_1_sim_params_source.md`.
- `pwp3_2_plan.md` chép nguyên mục 6–7 của plan, cộng A1.1–A1.5 và các giá trị đã chốt.
