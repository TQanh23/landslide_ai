# lsa2_8 report addendum

Addendum viết sau khi có kết quả; không thay đổi số nào trong report lsa2_8 (`f987487`).

Không fit mô hình, không chấm điểm lại, không tính capture, lift hay AUC mới, không gọi Earth Engine. Nguyên mẫu nghiên cứu; không có tuyên bố vận hành. Nhãn: `HISTORICAL_EVENT`. Code: `experiments/lsa/v2/lsa2_8/run_lsa2_8_addendum_nodata.py`.

## A1. Lift toàn tỉnh và lift trong vùng nghiên cứu

Lift tính theo ngưỡng toàn tỉnh (Mù Cang Chải top 20%: 2,94; Trạm Tấu top 20%: 3,58) cao hơn lift trong vùng nghiên cứu ở lsa2_7 (Mù Cang Chải top 20%: 1,54) vì vùng tham chiếu toàn tỉnh gồm cả các thung lũng thấp phía đông có điểm số thấp. Các số này mô tả bản đồ, không đánh giá mô hình; hiệu năng chuyển giao là số của lsa2_7 (Trạm Tấu ROC-AUC 0,798 [0,765; 0,831]; Mù Cang Chải lift top 20% 1,54). Capture và lift toàn tỉnh của Trạm Tấu không được trích dẫn như hiệu năng mô hình.

Đối chiếu (mọi số trong đoạn trên được đọc từ file nguồn và assert khớp ở đúng số chữ số đã viết):

| Số trong đoạn | Giá trị nguồn | File nguồn |
|---|---|---|
| lift toàn tỉnh, Mù Cang Chải top 20%: 2,94 | 2.941322 | `lsa2_8_capture.csv` |
| lift toàn tỉnh, Trạm Tấu top 20%: 3,58 | 3.575472 | `lsa2_8_capture.csv` |
| lift vùng nghiên cứu lsa2_7, Mù Cang Chải top 20%: 1,54 | 1.535630 | `lsa2_7_mcc_capture.csv` |
| Trạm Tấu ROC-AUC: 0,798 | 0.798202 | `lsa2_7_tt_metrics.csv` |
| Trạm Tấu ROC-AUC, CI dưới: 0,765 | 0.765250 | `lsa2_7_tt_metrics.csv` |
| Trạm Tấu ROC-AUC, CI trên: 0,831 | 0.831113 | `lsa2_7_tt_metrics.csv` |

Các dòng nguồn: `lsa2_8_capture.csv` (`top_q` = 0,2, cột `lift`); `lsa2_7_mcc_capture.csv` và `lsa2_7_tt_metrics.csv` (`model` = ExtraTrees, `buffer_km` = 13).

## A2. Giới hạn của mặt nạ ngoại suy

Mặt nạ ngoài miền huấn luyện xét từng biến riêng lẻ (khoảng [min, max] của TRAIN). Một pixel có mọi biến nằm trong khoảng vẫn có thể mang tổ hợp giá trị không có trong TRAIN, nên vùng không đánh dấu không có nghĩa là chắc chắn tin cậy. Điểm số thấp ở các huyện phía đông phản ánh cả địa hình thoải hơn lẫn việc mô hình chưa học kiểu địa hình này.

## A3. Nguồn của pixel thiếu dữ liệu

**Quy tắc đếm:** thiếu ít nhất một lớp và không bị che là nước (LC100 lớp 80). Vì một pixel có thể thiếu ở nhiều lớp, các cột theo từng lớp có thể cộng lại lớn hơn 192.850; cột "ít nhất một lớp" bằng đúng 192.850 (assert), và khớp `n_masked_nodata` của `lsa2_8_district_summary.csv` ở từng huyện (assert).

**Mặt nạ xét những lớp nào (đọc từ code, không suy ra).** Mặt nạ thiếu dữ liệu của lsa2_8 được dựng tại `experiments/lsa/v2/lsa2_8/run_lsa2_8_yenbai_map.py:481-485`: `nan_px = f[feats].isna().any(axis=1)` rồi `nan_all = nan_px & ~water`. `feats` là cả 9 đặc trưng (`experiments/lsa/v2/lsa2_8/run_lsa2_8_yenbai_map.py:342-343`; danh sách tại `experiments/lsa/v2/lsa2_3/run_lsa2_3_feature_extraction.py:57-58`), **gồm cả `dist_to_river` và `dist_to_road`**. Vì mặt nạ có xét hai lớp này nên chúng được đếm thật, không gán bằng 0: toàn bộ đặc trưng của mọi pixel trong tỉnh được dựng lại bằng chính `FeatureSource.at` mà lsa2_8 dùng, từ raster đã cache trong `data/lsa2_8/` (SHA256 khớp `lsa2_8_experiment_config.json`), sông đã cache và đường từ ảnh chụp OSM 2016-01-01. Hai lớp khoảng cách được tính tại `experiments/lsa/v2/lsa2_4/run_lsa2_4_part2.py:188-189`, bằng `Lines.dist` (`experiments/lsa/v2/lsa2_4/run_lsa2_4_part2.py:164-170`), trả về khoảng cách tới đường gần nhất cho mọi điểm.

**Kết quả theo lớp (toàn tỉnh, 7.646.156 pixel trong ranh; 112.656 pixel bị che là nước không tính ở đây):**

| Lớp | Số pixel thiếu | Tỷ lệ trong số pixel thiếu dữ liệu |
|---|---|---|
| Ít nhất một lớp | 192.850 | 100,0% |
| Địa hình (ít nhất một trong elevation, slope, aspect, roughness) | 0 | 0,0% |
| `elevation` | 0 | 0,0% |
| `slope` | 0 | 0,0% |
| `aspect` | 0 | 0,0% |
| `roughness` | 0 | 0,0% |
| `clay` | 192.850 | 100,0% |
| `gamma` | 192.850 | 100,0% |
| `landcover_2015` | 0 | 0,0% |
| `dist_to_river` | 0 | 0,0% |
| `dist_to_road` | 0 | 0,0% |
| Thiếu ở từ hai lớp trở lên | 192.850 | 100,0% |

**Theo huyện** (chỉ các lớp có ít nhất một pixel thiếu; số đầy đủ ở `lsa2_8_addendum_nodata_by_layer.csv`):

| Huyện (GAUL 2015) | Ít nhất một lớp | `clay` | `gamma` |
|---|---|---|---|
| Luc Yen | 42.769 | 42.769 | 42.769 |
| Mu Cang Chai | 0 | 0 | 0 |
| Nghia Lo Township | 0 | 0 | 0 |
| Tram Tau | 0 | 0 | 0 |
| Tran Yen | 14.548 | 14.548 | 14.548 |
| Van Chan | 0 | 0 | 0 |
| Van Yen | 18.069 | 18.069 | 18.069 |
| Yen Bai City | 1.718 | 1.718 | 1.718 |
| Yen Binh | 115.746 | 115.746 | 115.746 |
| Yen Bai (province) | 192.850 | 192.850 | 192.850 |

Các lớp không thiếu ở pixel nào ngoài vùng nước: `elevation`, `slope`, `aspect`, `roughness`, `landcover_2015`, `dist_to_river`, `dist_to_road`.
Bảng này chỉ mô tả nguồn của mặt nạ; không số nào của report lsa2_8 thay đổi.
