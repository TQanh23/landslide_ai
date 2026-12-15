# Dọn dẹp 3: giảm dung lượng repo (debloat)

Ngày 2026-12-15. Base: `main` tại `637032c` (sau m16_8). Không phải thí nghiệm: không ghi `results/`, không đổi gate, nhãn milestone, gói `artifacts/results/` hay manifest nào. Không sửa `src/`, `tests/`, `config/`, `db/`, `experiments/`, nên kết quả test của commit freeze `6dce3d7` (m16_8) vẫn đúng cho cây sau PR này. Không viết lại lịch sử git.

## 1. Đo trước khi sửa (clone đầy đủ, 525 commit)

| Mục | Dung lượng |
|---|---|
| `.git` (pack) | 142,7 MiB |
| File đang track | 2 002 file, 348,6 MB chưa nén |
| Blob chỉ còn trong lịch sử (không có ở `HEAD`) | 592 blob, 6,6 MB nén |

Phần nặng nằm ở cây hiện tại, không ở lịch sử. Theo thư mục (MB nén trong pack / MB chưa nén):

| Thư mục | Nén | Chưa nén | Ghi chú |
|---|---|---|---|
| `artifacts/` | 89,4 | 167,2 | Bằng chứng milestone, có manifest SHA256; dashboard đọc `m16_1`, `m16_5`, `m16_7`, `lsa2_8` |
| `wsn_data/` | 12,3 | 25,1 | Bản gốc Pukrongta (xlsx) + `wsn_landslide_data*.csv` (bảng tĩnh, m12_2 plan ghi không dùng) |
| `LSA_ensemble/` | 10,5 | 17,1 | `outputs/` được lsa2_1, lsa2_6 đọc; notebook là bản sao của `notebooks/lsa/` |
| `satelite_data/` | 9,4 | 46,8 | `satelite_data/data/` là đầu vào sống của M2, M3, M5, M10.5 |
| `notebooks/` | 6,4 | 9,9 | |
| `HN_data/` | 5,1 | 37,4 | Thời tiết Hà Nội, khám phá ban đầu; không script nào đọc |
| `tests/` | 4,3 | 5,9 | Fixture m13_1 golden |
| `shap_outputs/` | 3,5 | 3,7 | SHAP của LSA v1 (đã superseded) |
| `sapa_data/` | 1,4 | 14,4 | Khám phá ban đầu; không script nào đọc |

Có 179 nhóm file trùng byte, 24,6 MB bản sao thừa trong cây làm việc. Git lưu mỗi blob một lần, nên bản sao chỉ tốn chỗ khi checkout, không tốn trong `.git`.

## 2. Các tầng

**Tầng 1 (PR này).** Xóa 54 file là bản sao byte của một file ở chỗ chính thức (`notebooks/`, `experiments/`, `archive/legacy/`), tổng 9,5 MB chưa nén:

- 10 notebook trong `LSA_ensemble/` giống hệt `notebooks/lsa/`;
- 9 notebook trong `HN_data/`, 6 trong `wsn_data/`, 12 trong `satelite_data/` (ngoài `satelite_data/data/`) giống hệt `notebooks/exploration/` hoặc `notebooks/iot/`;
- 2 notebook trong `image_data/` giống hệt `experiments/auxiliary/computer_vision/`;
- 15 file trong `scratch/` giống hệt `archive/legacy/`.

Cách chọn: so blob trong git (`git ls-tree -r HEAD`). Giữ lại mọi file có tên đường dẫn xuất hiện trong một file khác còn lại trong repo (`git grep -F <path>`, trừ `archive/legacy/` và `artifacts/hashes/`): vì vậy vẫn giữ `LSA_ensemble/04_spatial_susceptibility_models_v2.ipynb` (lsa2_1), `LSA_ensemble/03_feature_selection.ipynb`, 4 notebook `satelite_data/` mà script M3 nhắc tên, `scratch/baseline_hashes.json` (đọc bởi `verify_frozen_integrity.py`), `scratch/create_src_modules.py`, `scratch/verify_frozen_integrity.py`, `scratch/test_src_imports.py`. Không đụng `LSA_ensemble/outputs/`, `satelite_data/data/`, `trained_models/`, `prepared_data/`, `models/` (invariant 1).

Kèm theo:

- Bỏ khóa API viết cứng (OpenWeather, OpenTopography) trong `notebooks/exploration/openweather_logger.ipynb`, `notebooks/exploration/slope_evelation.ipynb`, `HN_data/openweather_logger.py`; đọc từ biến môi trường `OPENWEATHER_API_KEY`, `OPENTOPOGRAPHY_API_KEY` (thêm dòng thứ hai vào `.env.example`). Khóa cũ vẫn còn trong lịch sử git, nên phải đổi khóa ở nhà cung cấp.
- `.gitignore`: thêm `*.stackdump`.

**Tầng 2 (chờ Quynh quyết).** Xóa khỏi `HEAD` các dữ liệu khám phá cũ không script nào đọc: `HN_data/` (11 file còn lại, 37,0 MB), `sapa_data/` (14,4 MB), `wsn_data/wsn_landslide_data*.csv` và ảnh PNG (6,8 MB). Giữ `wsn_data/Raw_Sensor_Data_Landslide_Monitoring.xlsx` (bản gốc Pukrongta, CC BY 4.0) và `shap_outputs/` (bản ghi LSA v1). Đặt tag `legacy-data-2026-12-15` trước khi xóa để lấy lại được. Lưu ý: `git pull` sẽ xóa các file này khỏi máy local.

**Tầng 3 (không làm).** Viết lại lịch sử (`git filter-repo`). Chỉ có 6,6 MB nằm riêng trong lịch sử; muốn `.git` nhỏ đi đáng kể phải xóa cả các file tầng 2 khỏi mọi commit (thêm khoảng 19 MB nén, tức khoảng 15 % pack). Việc này đổi SHA của mọi commit, kể cả `6dce3d7` mà Chương 6 ĐATN trích, và làm hỏng các liên kết PR. Không đáng trước khi bảo vệ.

**Không làm:** `artifacts/` (63 % pack). Đây là chuỗi bằng chứng; xóa hoặc đổi định dạng file (ví dụ CSV sang parquet) sẽ làm lệch manifest SHA256 của m16_8 và các mirror. Gợi ý cho milestone sau freeze: lưu bảng lớn bằng parquet ngay từ đầu.

## 3. Kiểm tra

- `git diff --stat origin/main` chỉ có: các file xóa ở trên, 3 file bỏ khóa, `.gitignore`, file plan này.
- Không có thay đổi dưới `src/`, `tests/`, `config/`, `db/`, `experiments/`, `artifacts/results/`.
- `python scratch/test_src_imports.py` vẫn chạy được.
- `git grep -F` cho từng đường dẫn đã xóa không còn kết quả ngoài `archive/legacy/` và `artifacts/hashes/`.
