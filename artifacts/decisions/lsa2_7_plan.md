# lsa2_7 plan: Northwest-trained models evaluated on Yen Bai (6 models)

Date: 2026-10-07. This plan is written, committed and pushed before any lsa2_7 analysis runs, and is not edited afterwards. Deviations go to `artifacts/decisions/lsa2_7_deviations.md` (D1, D2, …), committed before continuing. Base: `2732c1b`. lsa2_2 to lsa2_6, the lsa2_3 datasets, `models/lsa/v2/`, the figure set and every LSA v1 file stay untouched. Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.

## 1. Bối cảnh (nguyên văn từ đề bài)

Nghiên cứu chính đặt ở tỉnh Yên Bái cũ (theo ranh GAUL 2015; từ 1/7/2025 Yên Bái thuộc tỉnh Lào Cai mới). Trong Yên Bái chỉ có hai cụm điểm Amatya: Trạm Tấu (sự kiện 2017-10-10, 1.258 điểm dương, đã có điểm âm trong lsa2_3) và Mù Cang Chải (2017-08-02, 1.171 điểm dương trong lsa2_5, chưa có điểm âm). N_eff Kish trên điểm dương ở khối 5 km là 6,3 và 2,9, dưới ngưỡng 10 của lsa2_2. Vì vậy mô hình **học trên phần Tây Bắc ngoài Yên Bái** và **đánh giá trên Yên Bái**.

## 2. Quy tắc (pre-registration, nguyên văn từ đề bài)

1. **Ranh Yên Bái.** `FAO/GAUL/2015/level1`, `ADM0_NAME == "Viet Nam"`, `ADM1_NAME == "Yen Bai"`, cùng nguồn với miền lsa2_2. Lưu `artifacts/decisions/lsa2_7_yenbai_gaul2015.geojson` kèm SHA256. Một điểm thuộc Yên Bái nếu nằm trong polygon (EPSG:32648). Không dùng cột `district` để chia điểm âm (điểm âm không có `district`).
2. **Dữ liệu.** `artifacts/datasets/lsa2_3_dataset_2018-06-23.parquet`, `..._2017-10-10.parquet` (so SHA256 với `lsa2_3_dataset_manifest.json`), và `artifacts/results/lsa2_5/lsa2_5_explore_20170802_positives_features.parquet`. Chỉ dùng dòng `ratio_set == "1:1"`. Lệch hash thì dừng.
3. **Tập huấn luyện (TRAIN).** Toàn bộ dòng 1:1 của 2018-06-23, cộng các dòng 1:1 của 2017-10-10 nằm ngoài Yên Bái. **Vùng đệm chính:** loại khỏi TRAIN mọi dòng cách điểm gần nhất của bất kỳ tập test nào (TT và MCC, cả dương lẫn âm) dưới 13 km (bằng cỡ khối chính lsa2_4). Báo số dòng bị loại theo nhãn và sự kiện. **Độ nhạy:** chạy lại toàn bộ với vùng đệm 0 km.
4. **Tập test.**
   - **TT (chính):** các dòng 1:1 của 2017-10-10 nằm trong Yên Bái, gồm điểm dương Trạm Tấu và mọi điểm âm trong Yên Bái. Báo số dương/âm và tỷ lệ dương thực tế.
   - **MCC (phụ, chỉ capture):** các dòng `district == "Mu Chang Chai"` của file lsa2_5 ở mục 2 (dự kiến 1.171; báo số thực và số điểm nằm ngoài ranh Yên Bái, nếu có thì loại), chấm điểm trên bản đồ vùng nghiên cứu lsa2_5 cắt theo ranh Yên Bái, dùng lại code raster của lsa2_4 phần 2 và lsa2_5 (kể cả raster check; FAIL thì dừng).
5. **Đặc trưng.** Đúng 9 biến trong `feature_list_ordered` của manifest lsa2_3. `landcover_2015` one-hot theo danh mục S2 `[40, 111, 112, 116, 122, 126]` + `other` (giống nhau ở cả hai sự kiện; assert điều này). Không thêm, bớt hay biến đổi biến.
6. **Mô hình (6, siêu tham số chốt, không tinh chỉnh):**
   - ExtraTrees: `make_locked_extra_trees` (mô hình chính).
   - RandomForest, LogisticRegression (StandardScaler): đúng như `make_pipeline` của lsa2_4.
   - XGBoost: `XGBClassifier(n_estimators=300, learning_rate=0.1, max_depth=6, subsample=0.8, colsample_bytree=0.8, eval_metric="logloss", tree_method="hist")`.
   - SVM: StandardScaler + `SVC(kernel="rbf", C=1.0, gamma="scale", probability=True)`.
   - Frequency Ratio (baseline thống kê): biến số chia 10 bin theo phân vị của TRAIN, `landcover_2015` theo danh mục ở mục 5; FR = (tỷ lệ điểm dương trong bin) / (tỷ lệ điểm trong bin) tính trên TRAIN, bin rỗng hoặc chưa thấy thì FR = 1; điểm số = tổng FR của 9 biến.
   Ghi phiên bản thư viện. Thiếu `xgboost` thì cài bằng pip và ghi vào environment; không thay bằng thư viện khác.
7. **Seed.** Mô hình có ngẫu nhiên chạy với `random_state = 17` cho kết quả chính; chạy thêm 5 seed `[17, 29, 41, 53, 67]` và báo min–max AUC theo seed.
8. **Chỉ số trên TT.** ROC-AUC (chính) và PR-AUC (kèm tỷ lệ dương). CI 95% bằng block bootstrap: khối 5 km trên tập TT, 1.000 lần, `default_rng(17)`, giống `out_of_event` của lsa2_4; bỏ lần rút chỉ có một lớp và báo số lần bỏ. **So sánh mô hình:** hiệu AUC của từng mô hình trừ ExtraTrees, tính trên cùng các lần rút (paired), báo CI 95% của hiệu.
9. **Chỉ số trên MCC.** Capture và lift ở top 10% và top 20% theo ngưỡng phân vị điểm số trên các pixel hợp lệ của vùng MCC, CI 95% bằng block bootstrap trên khối 13 km của điểm dương, như lsa2_5. Không tính AUC.
10. **Quy tắc diễn giải (chốt từ bây giờ).**
    - Báo kết quả đúng như ra, kể cả khi ExtraTrees không đứng đầu.
    - Chỉ nói hai mô hình "khác nhau" khi CI 95% của hiệu AUC không chứa 0. Nếu không có cặp nào như vậy, kết luận là "chưa phân biệt được các mô hình trên Yên Bái", không chọn mô hình "tốt nhất".
    - Câu bắt buộc trong report: N_eff của tập test (báo số thực ở 5 km và 13 km) thấp hơn ngưỡng 10 của lsa2_2, nên CI rộng và kết quả là bằng chứng chuyển giao có hạn chế.
    - Câu bắt buộc: hai sự kiện Yên Bái dùng ảnh RapidEye sau sự kiện tháng 12/2017, nên lưu ý chiếu sáng của lsa2_4 vẫn áp dụng; vai trò của aspect vẫn UNRESOLVED.
    - Kết quả lsa2_4 (cổng A 0,784, ngoài sự kiện 0,803/0,814) giữ nguyên, chỉ dùng làm bối cảnh.
    - Không thêm phân tích nào dựa trên kết quả này trong cùng bước.

## 3. Readings fixed before running (where the rules leave a choice)

Checked read-only before this plan (no outcome was computed): dataset hashes match the manifest; 1:1 rows are 1,149 + 1,149 (2018-06-23) and 3,410 + 3,410 (2017-10-10); the lsa2_5 file has 1,171 `Mu Chang Chai` rows; `xgboost` 3.2.0 is installed.

- **R1 (rule 5).** `feature_list_ordered` is stored per event in the manifest; the two lists are asserted equal and used. The S2 category lists of both events are asserted equal to `[40, 111, 112, 116, 122, 126]`.
- **R2 (rule 2).** The `ratio_set == "1:1"` filter applies to the two lsa2_3 datasets; the lsa2_5 positives file has no `ratio_set` column and is filtered only by `district` and the Yen Bai polygon.
- **R3 (rule 3).** Buffer distance is Euclidean in EPSG:32648 (dataset columns `x`, `y`) from each TRAIN candidate to the nearest point of TT ∪ MCC (TT positives and negatives, MCC positives inside Yen Bai). A row is removed if distance < 13,000 m. No class rebalancing after removal; class counts are reported.
- **R4 (rule 6).** ExtraTrees, RandomForest and LogisticRegression are `ev.make_pipeline(model, seed, features, categories)` from `run_lsa2_4_evaluation.py`, unchanged. XGBoost and SVM use the same `encode` step taken from that function, followed by the estimator exactly as written in rule 6 (SVM: `StandardScaler` on all encoded columns, as lsa2_4 does for LogisticRegression), with `random_state = seed` added to both. Score = `predict_proba[:, 1]`.
- **R5 (rule 6, Frequency Ratio).** Bin edges for a numeric feature are the TRAIN quantiles at 0.1, …, 0.9 (`np.quantile`, default method), duplicates removed; bin index = `np.searchsorted(edges, value, side="right")`, so values beyond the TRAIN range fall in the first or last bin. FR(bin) = (n_pos_bin / n_pos) / (n_bin / n); a bin with no TRAIN row, or a land-cover category with no TRAIN row, gets FR = 1. `landcover_2015` uses the 7 encoded categories (6 + `other`). Score = sum of the 9 FR values. No seed.
- **R6 (rule 7).** Main results use seed 17. The 5-seed run refits each model on the same TRAIN set and reports min and max ROC-AUC (and PR-AUC) on TT; deterministic models (LogisticRegression, Frequency Ratio) are run once and reported with min = max. The MCC maps use seed 17 only.
- **R7 (rule 8).** Blocks: `assign_spatial_blocks(TT, block_size_m=5000)`; `rng = default_rng(17)`; each rep draws `len(blocks)` blocks with replacement (code copied from `out_of_event`). The same 1,000 draws are used for all models and both buffers (TT does not depend on the buffer). Percentile 2.5/97.5. Paired difference = AUC(model) − AUC(ExtraTrees) per rep within the same buffer.
- **R8 (rule 9).** MCC map area = lsa2_5 study area (`artifacts/results/lsa2_5/lsa2_5_explore_20170802_study_area.geojson`) ∩ Yen Bai polygon, 30 m EPSG:32648 grid (`p2.map_grid`), water (class 80) and missing-data pixels masked as in part 2. Features from the cached lsa2_5 rasters (`data/lsa2_5/*.npz`), lsa2_5 rivers and `fx.read_roads` on the lsa2_5 line bbox. Thresholds: `p2.thresholds` on valid pixels, per model and buffer. A positive's score is the value of the map pixel containing it; a positive on a masked pixel counts as not captured (as lsa2_5). Bootstrap: `pc.block_draws` on 13 km blocks of the MCC positives, 2,000 reps, seed 17 (as lsa2_5). Computed for all 6 models and both buffers; ExtraTrees at 13 km is the headline row. No score GeoTIFF is saved.
- **R9 (raster check).** `p2.raster_check` with its criteria unchanged, at the MCC positives inside Yen Bai with complete features and not on class 80 (as lsa2_5). It runs before any model is fitted; FAIL stops the whole run.
- **R10 (N_eff).** Kish N_eff of positives is reported for TT and MCC at 5 km and 13 km (the lsa2_2 threshold of 10 refers to positives); N_eff over all TT rows is reported next to it. If a number is not below 10 the report says so instead of the mandatory sentence's "below 10" for that number.
- **R11 (rule 10).** The comparisons that can be called "different" are the five model-minus-ExtraTrees differences on TT. The 13 km buffer is the primary result; the 0 km buffer is a sensitivity run and is reported with the same rule applied separately. `lsa2_7_gate_result.json` records these outcomes only (no performance PASS/FAIL).
- **R12 (report language).** The report is in English like the other lsa2_x reports; the two mandatory sentences are given in English with the actual numbers.

## 4. Implementation: what comes from where

| Need | Source |
|---|---|
| Dataset load + SHA256 stop, `subset`, `make_pipeline`, writers, `environment` | `experiments/lsa/v2/lsa2_4/run_lsa2_4_evaluation.py` (imported as `ev`) |
| `make_locked_extra_trees`, `assign_spatial_blocks` | `src/lsa/evaluation/spatial_cv.py` (via `ev`) |
| TT block bootstrap | copied from `ev.out_of_event` (the function itself fits whole events) |
| Raster windows, `FeatureSource`, `Lines`, `raster_check`, `map_grid`, `thresholds`, `encode` | `experiments/lsa/v2/lsa2_4/run_lsa2_4_part2.py` (imported as `p2`) |
| `read_roads`, `buffered_bbox`, `FEATURES` | `experiments/lsa/v2/lsa2_3/run_lsa2_3_feature_extraction.py` (via `p2.fx`) |
| `block_draws`, `block_sums`, `ci`, `plan_commit` | `experiments/lsa/v2/lsa2_4/posthoc2_common.py` (imported as `pc`) |
| Chunked map scoring, `capture_set`, `n_eff` | copied from `experiments/lsa/v2/lsa2_5/run_lsa2_5_explore_20170802.py` (importing that script would re-run its module setup) |

Yen Bai polygon: fetched once from Earth Engine (`fc.geometry()` of the single matching feature), written as GeoJSON with LF; its SHA256 goes to `lsa2_7_experiment_config.json` and `lsa2_7_yenbai_gaul2015.geojson.sha256`. On later runs the stored file is used and its hash checked.

Checks before the result commit: no row in both TRAIN and TT or MCC (by `point_id` and by coordinates); minimum TRAIN-to-test distance ≥ 13 km in the primary run (printed); ExtraTrees at 0 km printed next to `lsa2_4_out_of_event.csv` (2018→2017) for reference only; `git diff --stat` shows only new lsa2_7 files.

## 5. Outputs

- Code: `experiments/lsa/v2/lsa2_7/run_lsa2_7_yenbai_transfer.py` (run from the repo root).
- `results/lsa2_7/`: `lsa2_7_split_counts.csv`, `lsa2_7_tt_metrics.csv`, `lsa2_7_tt_bootstrap.parquet`, `lsa2_7_tt_paired_diff.csv`, `lsa2_7_mcc_capture.csv`, `lsa2_7_mcc_raster_check.csv`, `lsa2_7_gate_result.json`, `lsa2_7_environment.json`, `lsa2_7_experiment_config.json`, `lsa2_7_report.md` (at most 2 pages).
- Mirrors: report, CSV and JSON to `artifacts/results/lsa2_7/`; report to `reports/lsa2_7_report.md`.
- No `.joblib` model is saved in this step (a province-wide map is a later step with its own plan).
