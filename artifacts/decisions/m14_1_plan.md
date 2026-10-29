# m14_1 plan: đối chiếu lớp thủy văn bể chứa với HYDRUS-1D

Ngày: 2026-10-29. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_1_deviations.md`. Base: `main` sau khi merge m13_1. Prototype thử nghiệm, không tuyên bố vận hành. Không tính hệ số an toàn mái dốc, không dùng GeoStudio hay PLAXIS.

Không sửa: `src/iot/simulator/` (chỉ gọi); kết quả m12_x và m13_1; dữ liệu trong `satelite_data/data/`.

## 0. Vì sao có m14_1

m12_14 hiệu chỉnh mô hình bể chứa theo T\* của ERA5-Land. Để khớp ERA5 ở Yên Bái, lớp 60 cm phải thoát nước nhanh hơn 4–8 lần so với dải gốc của m12_7. ERA5-Land cũng là một mô hình (ô khoảng 9 km, đất tổng quát), nên kết luận này mới dựa trên một nguồn. HYDRUS-1D giải phương trình Richards với tính chất đất lấy từ chính điểm Yên Bái, nên là một kiểm tra độc lập.

**Q14_1:** với cùng chuỗi mưa GPM tại Yên Bái, thang nhớ T\* ở 20 cm và 60 cm của HYDRUS-1D gần nhánh C (đã hiệu chỉnh) hay nhánh P (chưa hiệu chỉnh) hơn?

## 1. Công cụ

- HYDRUS-1D (miễn phí, PC-Progress) chạy qua thư viện Python `phydrus`.
- Trên Linux: biên dịch mã nguồn Fortran của HYDRUS-1D bằng `gfortran`, theo hướng dẫn của `phydrus`. Nếu không biên dịch được, ghi deviation và chuyển sang chạy trên máy Windows của Quynh (`hydrus.exe` + `phydrus`). Code phải chạy được trên cả hai.
- Ghi phiên bản HYDRUS, phiên bản `phydrus` và SHA256 của file thực thi vào `m14_1_environment.json`.

## 2. Thiết lập (chốt trước)

- **Cột đất:** 150 cm, lưới 1 cm, điểm quan trắc ở 20, 40, 60 cm, một lớp đất đồng nhất.
- **Đất:** cát 33%, sét 38%, dung trọng 1,11 g/cm³ (`YenBai_001_soil_properties.csv`). Tham số van Genuchten (θr, θs, α, n, Ks) tính bằng Rosetta 3 (gói `rosetta-soil`, mô hình SSC+BD). Phương án thay thế: giá trị trung bình lớp đất sét pha thịt (clay loam) của Carsel & Parrish (1988).
- **Độ nhạy:** Ks × {0,1; 1; 10}, cùng hai bộ tham số đất, tức 6 cấu hình. Không chạy thêm cấu hình nào khác.
- **Biên trên:** khí quyển. Mưa là GPM ngày `YenBai_001` chia đều theo giờ (HYDRUS dùng bước thời gian thay đổi). Bốc thoát hơi tiềm năng lấy từ cột ERA5-Land tương ứng trong `satelite_data/data/era5_land_csv/` nếu có. Nếu không có cột đó, dùng 0 và thêm 3 mm/ngày làm độ nhạy, ghi deviation.
- **Biên dưới:** thoát nước tự do.
- **Ban đầu:** cột thủy tĩnh h = −100 cm ở đáy, khởi động từ 1/4 mỗi năm.
- **Mùa:** 1/5–31/10, các năm 2017–2023 (cùng các năm CAL của m12_14).

## 3. So sánh

Ba nguồn trên cùng chuỗi mưa: HYDRUS-1D (6 cấu hình), bể chứa nhánh P (m = 1) và nhánh C (m của m12_14 cho Yên Bái), chạy bằng `src/iot/simulator/hydrology` với θ_fc, θ_s suy từ Saxton & Rawls như C-ĐẤT. Bể chứa chạy trên 32 bộ tham số (seed CAL của m12_14, điểm Yên Bái) để có dải.

Chỉ số cho mỗi độ sâu 20 cm và 60 cm:
1. T\*: tính đúng cách m12_14 (ρ Spearman giữa API_T và θ trong từng cửa sổ 60 ngày, lấy trung vị qua các cửa sổ, cùng lưới T).
2. Hằng số suy giảm: thời gian e-folding của θ sau các trận ≥ 20 mm/ngày mà 5 ngày sau đó khô (< 1 mm/ngày). Báo trung vị.
3. Độ trễ đỉnh từ 20 cm xuống 60 cm.

## 4. Bảng diễn giải (chốt trước)

Xét ở 60 cm, với cấu hình chính (Rosetta, Ks × 1). Gọi d_C = |ln T\*_HYDRUS − ln T\*_C| và d_P = |ln T\*_HYDRUS − ln T\*_P|, trong đó T\*_C, T\*_P là trung vị qua 32 bộ tham số.
- `SUPPORTS_C`: d_C < d_P và d_C ≤ ln 2.
- `SUPPORTS_P`: d_P < d_C và d_P ≤ ln 2.
- `NEITHER`: cả hai > ln 2.

Kết luận được coi là **bền** nếu cùng loại ở ít nhất 4 trong 6 cấu hình. Nếu không thì ghi `SENSITIVE`, kèm cấu hình nào đổi kết luận. Ở 20 cm và với chỉ số 2, 3 thì chỉ báo mô tả, không có verdict.

## 5. Giới hạn (chốt trước)

- Tính chất đất của một điểm, từ dữ liệu toàn cầu (OpenLandMap qua file geotechnical), không phải mẫu đất thật.
- Cột 1D đồng nhất, không có dòng chảy ngang theo mái dốc, không có lỗ rỗng lớn. Không suy ra ổn định mái dốc.
- HYDRUS-1D cũng là một mô hình, nên kết quả là "hai mô hình độc lập cùng hướng" chứ không phải kiểm chứng bằng đo đạc. Kiểm chứng thật cần số đo từ node lab (ĐATN chương 3) hoặc trạm thực địa.

## 6. Gate

- G1: HYDRUS chạy xong cả 6 cấu hình, cân bằng nước của HYDRUS (sai số khối lượng trong output) < 1%.
- G2: bể chứa trong `src/` cho T\*_C khớp T\* nhánh C của m12_14 trong sai số làm tròn của lưới T (cùng cửa sổ, cùng seed).
- G3: mưa đầu vào HYDRUS cộng theo ngày bằng GPM ngày (sai số ≤ 1e−6 mm).

## 7. Đầu ra

`experiments/temporal/m14/run_m14_1_hydrus.py`; `results/m14_1/`: `m14_1_vg_params.csv`, `m14_1_tstar.csv`, `m14_1_recession.csv`, `m14_1_verdict.json`, hình θ(t) ở 20/60 cm của ba nguồn cho một mùa (năm nhỏ nhất), `m14_1_gate_result.json`, `m14_1_environment.json`, `m14_1_experiment_config.json`, `m14_1_report.md` (tối đa 1 trang). Mirror như thường lệ. Không commit file nhị phân HYDRUS; chỉ ghi hash.
