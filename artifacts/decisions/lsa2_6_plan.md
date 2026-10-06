# lsa2_6 plan: Spearman correlation and VIF on the v2 data (descriptive only)

Date: 2026-10-06. Status: **DESCRIPTIVE; written and committed before any computation.** This plan is never edited; a step that cannot be done as written gets a deviation note in `artifacts/decisions/lsa2_6_deviations.md`, committed before continuing. lsa2_3, lsa2_4 and lsa2_5 are closed and unchanged: no feature, model or result is changed, no model is fitted and no AUC is computed. Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.

Purpose: compute the Spearman correlation matrix and the VIF of the 9 LSA v2 features on the lsa2_3 data of both events, to replace the v1 figures (`LSA_ensemble/outputs/feature_selection/`) in the NCKH Methods section.

## 1. Rules (transcribed verbatim from the task)

1. **Dữ liệu:** `artifacts/datasets/lsa2_3_dataset_2018-06-23.parquet` và `artifacts/datasets/lsa2_3_dataset_2017-10-10.parquet`. Trước khi tính, so SHA256 từng file với `artifacts/datasets/lsa2_3_dataset_manifest.json`; lệch thì dừng và báo.
2. **Tập mẫu:** chỉ các dòng `ratio_set == "1:1"` (tập dùng cho cổng A), gộp cả nhãn 0 và 1. Báo thêm một bản chỉ trên điểm dương (`label == 1`) làm độ nhạy.
3. **Đặc trưng:** theo `feature_list_ordered` trong manifest: elevation, slope, aspect, roughness, clay, gamma, landcover_2015, dist_to_river, dist_to_road. Không dùng lon, lat, x, y.
4. **Spearman:** ma trận 8 × 8 trên 8 biến số (bỏ landcover_2015). aspect đưa vào ở dạng độ, đúng như mô hình dùng. Báo thêm sin(aspect) và cos(aspect) ở bảng phụ, vì aspect là biến vòng.
5. **VIF:** trên 8 biến số cộng landcover_2015 mã hóa one-hot theo đúng danh mục S2 của từng sự kiện trong manifest (`s2_landcover_categories`, các lớp gộp thành "other"), bỏ một lớp tham chiếu là lớp có tần suất cao nhất. Tính bằng numpy: VIF_j = 1 / (1 − R²_j), R²_j từ hồi quy OLS của biến j lên các biến còn lại có hệ số chặn. Không dùng statsmodels nếu chưa cài.
6. **Ngôn ngữ báo cáo (chỉ để mô tả):** |ρ| ≥ 0,7 là "mạnh"; VIF ≥ 5 là "đáng kể"; VIF ≥ 10 là "cao". **Không biến nào bị loại hay đổi, dù vượt ngưỡng.** Không báo p-value.
7. **So sánh với v1:** số v1 của slope–roughness là **Pearson**. Nguồn: ρ(slope, roughness) = 0,927 trong `LSA_ensemble/outputs/feature_selection/high_correlation_pairs.csv` (cột `pearson_r`); ρ(clay, sand): Pearson 0,775, Spearman 0,771 trong `REDUCED_PHYSICAL_audit_table.csv` (cột `pearson_max`, `spearman_max`). Để so cùng loại, tính thêm Pearson cho cặp slope–roughness trên v2 và đặt cạnh số v1, ghi rõ nguồn. sand không có trong v2 nên chỉ báo số của v1.

## 2. Operational definitions (fixed now)

- **Samples.** Per event: `main` = rows with `ratio_set == "1:1"` (both labels); `positives` = rows with `label == 1` (all positives are in the 1:1 set). Rows are used as stored; the datasets hold no NaN in the features (lsa2_3 S1), and the script stops if one is found.
- **Numeric features (8, manifest order):** elevation, slope, aspect, roughness, clay, gamma, dist_to_river, dist_to_road.
- **Spearman:** Pearson correlation of average ranks (`pandas.DataFrame.corr(method="spearman")`). Main table 8 × 8 with aspect in degrees.
- **Aspect sin/cos table:** `aspect_sin` = sin(radians(aspect)), `aspect_cos` = cos(radians(aspect)). The table is the Spearman matrix of [aspect_sin, aspect_cos] plus the 7 other numeric features (9 × 9); aspect in degrees is not in it.
- **One-hot for VIF.** Land cover codes in the event's `s2_landcover_categories.categories` keep their own column `landcover_2015_<code>`; every other code maps to `landcover_2015_other` (the lsa2_4 encoding). The reference level is the level (including "other") with the highest count in the sample being analysed; ties go to the level that comes first in the order [categories…, other]. The reference column is dropped. A remaining one-hot column that is constant in the sample (possible in `positives`) is dropped and listed in the output, because its VIF is undefined.
- **VIF.** Design matrix = 8 numeric features + the kept one-hot columns, aspect in degrees. For each column j: OLS of column j on all other columns plus an intercept (`numpy.linalg.lstsq`), R²_j = 1 − SSR/SST, VIF_j = 1 / (1 − R²_j). The output lists every column (numeric and one-hot) with R²_j, VIF_j and the reference level.
- **Pearson for the v1 comparison.** Pearson r of slope–roughness on each event, `main` and `positives`. The v1 values are read from the two source files named in rule 7 at run time and written next to the v2 values; the script stops if the files do not hold 0.927 (slope–roughness, `pearson_r`) and 0.775 / 0.771 (clay–sand) to 3 decimals. v1 was computed on `YenBai_LSA_spatial_dataset.csv` (2,450 rows, province-wide negatives), so the comparison is across datasets and study areas.
- **Report wording.** "strong" = |ρ| ≥ 0.7; VIF ≥ 5 "notable"; VIF ≥ 10 "high". Off-diagonal pairs only. No p-values. No feature is removed or changed whatever the values.

## 3. Outputs

- **Script:** `experiments/lsa/v2/lsa2_6/run_lsa2_6_collinearity.py`, run from the repo root with `.venv/Scripts/python.exe`.
- **Results** in `results/lsa2_6/` (text with LF):
  - `lsa2_6_spearman_<event>.csv`, `lsa2_6_spearman_aspect_sincos_<event>.csv`, `lsa2_6_vif_<event>.csv` (main sample);
  - the same three with the suffix `_positives`;
  - `lsa2_6_pearson_slope_roughness.csv` (v2 values and the v1 source values);
  - `lsa2_6_environment.json` (versions, dataset SHA256, sample sizes, this plan's commit hash);
  - `lsa2_6_report.md` (max 2 pages), also written to `reports/`.
- **Mirrors:** the report and all CSVs to `artifacts/results/lsa2_6/`.
- **No heatmap** is produced in this step.
- The report states the pairs with |ρ| ≥ 0.7, the VIFs ≥ 5, the differences between the two events, the comparison with v1, and the sentence: "Các số liệu này chỉ mô tả; bộ đặc trưng được chốt trước trong lsa2_3_preregistration (commit 16e0958) và không thay đổi."
