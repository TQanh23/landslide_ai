# lsa2_6 report: Spearman correlation and VIF of the LSA v2 features (DESCRIPTIVE)

Date: 2026-10-06. Plan: `artifacts/decisions/lsa2_6_plan.md` (4b8456b), committed before running. Deviations: none. No model was fitted and no AUC was computed; lsa2_3, lsa2_4 and lsa2_5 are unchanged. Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.

**Các số liệu này chỉ mô tả; bộ đặc trưng được chốt trước trong lsa2_3_preregistration (commit 16e0958) và không thay đổi.**

Wording: |ρ| ≥ 0.7 = strong; VIF ≥ 5 = notable; VIF ≥ 10 = high. No p-values. Main sample = `ratio_set == "1:1"` (both labels); sensitivity = positives only. Dataset SHA256 matched the manifest for both events.

## Spearman (8 numeric features, aspect in degrees)

| Event | Sample | n | Pairs with abs(ρ) ≥ 0.7 | Largest other abs(ρ) |
|---|---|---|---|---|
| 2018-06-23 | main | 2298 | elevation–gamma -0.757; slope–roughness +0.951 | elevation–dist_to_river +0.467 |
| 2018-06-23 | positives | 1149 | elevation–gamma -0.704; slope–roughness +0.925 | elevation–clay -0.404 |
| 2017-10-10 | main | 6820 | elevation–gamma -0.856; slope–roughness +0.953 | elevation–dist_to_river +0.422 |
| 2017-10-10 | positives | 3410 | elevation–gamma -0.843; slope–roughness +0.930 | elevation–dist_to_road -0.483 |

Full main-sample matrices (ρ, lower triangle):

**2018-06-23**

| | elevation | slope | aspect | roughness | clay | gamma | dist_to_river |
|---|---|---|---|---|---|---|---|
| slope | +0.19 |  |  |  |  |  |  |
| aspect | +0.00 | -0.03 |  |  |  |  |  |
| roughness | +0.19 | +0.95 | -0.02 |  |  |  |  |
| clay | -0.32 | -0.07 | -0.06 | -0.07 |  |  |  |
| gamma | -0.76 | -0.19 | +0.04 | -0.20 | +0.14 |  |  |
| dist_to_river | +0.47 | +0.10 | -0.03 | +0.09 | +0.02 | -0.26 |  |
| dist_to_road | +0.22 | +0.07 | -0.09 | +0.07 | -0.01 | -0.28 | +0.10 |

**2017-10-10**

| | elevation | slope | aspect | roughness | clay | gamma | dist_to_river |
|---|---|---|---|---|---|---|---|
| slope | +0.12 |  |  |  |  |  |  |
| aspect | -0.03 | -0.02 |  |  |  |  |  |
| roughness | +0.12 | +0.95 | -0.02 |  |  |  |  |
| clay | -0.20 | -0.06 | +0.02 | -0.06 |  |  |  |
| gamma | -0.86 | -0.13 | +0.03 | -0.13 | +0.21 |  |  |
| dist_to_river | +0.42 | +0.02 | -0.01 | +0.02 | +0.12 | -0.30 |  |
| dist_to_road | -0.21 | +0.10 | +0.03 | +0.10 | +0.07 | +0.12 | +0.04 |

## Aspect as sin / cos (secondary table, main sample)

| Event | Largest abs(ρ) of aspect_sin with another feature | Largest abs(ρ) of aspect_cos with another feature | ρ(aspect_sin, aspect_cos) | Largest abs(ρ) of aspect (degrees) |
|---|---|---|---|---|
| 2018-06-23 | dist_to_road +0.107 | roughness -0.148 | +0.059 | dist_to_road -0.090 |
| 2017-10-10 | gamma -0.050 | roughness -0.184 | +0.077 | elevation -0.035 |

## VIF (8 numeric features + one-hot land cover, reference level dropped)

| Feature | 2018-06-23 main | 2018-06-23 positives | 2017-10-10 main | 2017-10-10 positives |
|---|---|---|---|---|
| elevation | 3.17 | 2.59 | 3.76 | 3.91 |
| slope | **9.12** | **6.78** | **9.35** | **7.00** |
| aspect | 1.01 | 1.06 | 1.00 | 1.03 |
| roughness | **9.01** | **6.84** | **9.26** | **7.00** |
| clay | 1.32 | 1.33 | 1.19 | 1.19 |
| gamma | 2.19 | 1.86 | 2.96 | 2.70 |
| dist_to_river | 1.45 | 1.33 | 1.36 | 1.44 |
| dist_to_road | 1.09 | 1.12 | 1.20 | 1.47 |
| landcover_2015_40 | 1.02 | 1.02 | 1.13 | 1.05 |
| landcover_2015_111 | 1.09 | 1.05 | 1.05 | 1.03 |
| landcover_2015_116 | 1.03 | 1.04 | 1.03 | 1.04 |
| landcover_2015_122 | 1.02 | 1.02 | 1.03 | 1.03 |
| landcover_2015_126 | 1.10 | 1.08 | 1.13 | 1.11 |
| landcover_2015_other | 1.02 | 1.00 | 1.01 | 1.01 |

VIF ≥ 5 (bold above): 2018-06-23 main: slope 9.12 (notable); 2018-06-23 main: roughness 9.01 (notable); 2018-06-23 positives: slope 6.78 (notable); 2018-06-23 positives: roughness 6.84 (notable); 2017-10-10 main: slope 9.35 (notable); 2017-10-10 main: roughness 9.26 (notable); 2017-10-10 positives: slope 7.00 (notable); 2017-10-10 positives: roughness 7.00 (notable).

## Comparison with v1 (across datasets; not the same study area or negatives)

| Pair | Statistic | v1 | v2 2018-06-23 (main / positives) | v2 2017-10-10 (main / positives) |
|---|---|---|---|---|
| slope–roughness | Pearson | 0.927 | 0.941 / 0.922 | 0.944 / 0.925 |
| slope–roughness | Spearman (context, not in the planned comparison) | 0.962 (roughness) (audit table, `spearman_max` of slope) | 0.951 / 0.925 | 0.953 / 0.930 |
| clay–sand | Pearson / Spearman | 0.775 / 0.771 | sand is not a v2 feature | sand is not a v2 feature |

v1 sources: `LSA_ensemble/outputs/feature_selection/high_correlation_pairs.csv` (column `pearson_r`) and `LSA_ensemble/outputs/feature_selection/REDUCED_PHYSICAL_audit_table.csv` (columns `pearson_max`, `spearman_max`), both computed on `YenBai_LSA_spatial_dataset.csv` (2,450 rows, province-wide negatives).

## Notes

- Aspect in degrees is a circular variable, so its Spearman values and its VIF describe the encoding the model uses, not a monotonic relation.
- VIF is computed on the one-hot design with the most frequent land-cover level as reference: 2018-06-23 main: 112; 2018-06-23 positives: 112; 2017-10-10 main: 112; 2017-10-10 positives: 112.
- The 1:1 sample mixes positives and sampled negatives, so its correlations describe that sample, not the study-area terrain.

Outputs: `results/lsa2_6/lsa2_6_*` (mirrored to `artifacts/results/lsa2_6/`).
