# lsa2_8 report: Yen Bai province susceptibility map (lsa2_7 ExtraTrees, 13 km TRAIN)

Date: 2026-10-07. Plan: `artifacts/decisions/lsa2_8_plan.md` (2b2d911), committed and pushed before running. Experimental prototype. **The map ranks relative susceptibility inside the province; it is not a hazard map, not a probability of landslide occurrence, and not for warning.** Labels: `HISTORICAL_EVENT`. No new AUC is computed in this step.

## Model and checks

ExtraTrees `make_locked_extra_trees(17)` on the lsa2_7 13 km TRAIN set (5,924 rows: 2,908 positives / 3,016 negatives; counts by event and label equal `lsa2_7_split_counts.csv`; no Tram Tau or Mu Cang Chai point). It reproduces the lsa2_7 pipeline: identical encoded matrix and predictions, TT ROC-AUC 0.798202 = lsa2_7 value. Model match check (invariant 7): **PASS**. Model `models/lsa/v2/lsa_v2_et_yenbai_lsa2_8.joblib` (SHA256 `f9b5212dc597…`), manifest `models/lsa/v2/lsa_v2_yenbai_lsa2_8_manifest.json`; no classification threshold, the map only ranks.

Raster check (part 2 code and criteria) at the lsa2_7 test points: **PASS** (all 3292 points, TT 2122, MCC 1170; largest continuous difference 0.756% of range, land cover differs at 0.00% of points at most).

## Map

Yen Bai GAUL 2015 polygon, 30 m EPSG:32648 grid: 7,646,156 pixels; 112,656 masked as water (class 80), 192,850 masked for missing data; **7,340,650 valid pixels = 6,606.6 km²**, all scored. Province-wide thresholds (`thresholds()` of part 2): top 10% score ≥ 0.60 (realised 10.4% of valid area), top 20% score ≥ 0.47 (realised 20.3%); the differences from 10% and 20% come from tied scores.

**Outside the training domain: 16.6% of the valid area** (at least one numeric feature outside the TRAIN [min, max], or a land-cover class absent from TRAIN). These pixels are scored but marked on the map and are less reliable.

| Feature | TRAIN min | TRAIN max | Below min | Above max | Outside |
|---|---|---|---|---|---|
| elevation | 118 | 2797 | 16.5% | 0.0% | 16.5% |
| slope | 0 | 67 | 0.0% | 0.0% | 0.0% |
| aspect | 0 | 359 | 0.0% | 0.0% | 0.0% |
| roughness | 0 | 124 | 0.0% | 0.0% | 0.0% |
| clay | 25 | 45 | 0.0% | 0.0% | 0.0% |
| gamma | 7.946 | 15.79 | 0.0% | 0.0% | 0.0% |
| dist_to_river | 0.2097 | 3250 | 0.0% | 0.0% | 0.1% |
| dist_to_road | 0.9986 | 2.215e+04 | 0.0% | 0.0% | 0.0% |
| landcover_2015 | classes in TRAIN: 30 40 50 60 90 111 112 114 115 116 121 122 126 | | | | 0.1% (classes 0:18 20:6336 124:30) |

## Districts (GAUL 2015 level 2; description of the map only)

| District | Valid area (km²) | In province top 10% | In province top 20% | Outside training domain |
|---|---|---|---|---|
| Luc Yen | 767.4 | 5.2% | 11.7% | 25.9% |
| Mu Cang Chai | 1,197.4 | 21.4% | 38.2% | 0.3% |
| Nghia Lo Township | 11.1 | 0.4% | 1.1% | 0.1% |
| Tram Tau | 744.2 | 19.4% | 34.0% | 0.4% |
| Tran Yen | 674.9 | 3.9% | 9.3% | 42.0% |
| Van Chan | 1,225.3 | 8.5% | 17.6% | 1.1% |
| Van Yen | 1,370.8 | 7.4% | 16.5% | 17.7% |
| Yen Bai City | 53.3 | 0.0% | 0.4% | 95.9% |
| Yen Binh | 562.2 | 2.5% | 5.9% | 54.0% |
| Yen Bai (province) | 6,606.6 | 10.4% | 20.3% | 16.6% |

This table describes the map. It is not a ranking or comparison of districts by risk.

## Capture of recorded positives at the province-wide thresholds

| Set | Top | Capture [95% CI] | Lift [95% CI] | On masked pixels | Blocks 13 km / N_eff |
|---|---|---|---|---|---|
| Tram Tau positives (2017-10-10) (n = 1258) | 10% | 52.1% [43.4%, 56.6%] | 5.01 [4.17, 5.44] | 0 | 7 / 1.96 |
| Tram Tau positives (2017-10-10) (n = 1258) | 20% | 72.4% [67.7%, 79.8%] | 3.58 [3.34, 3.94] | 0 | 7 / 1.96 |
| Mu Cang Chai positives (2017-08-02) (n = 1170) | 10% | 33.2% [30.7%, 62.3%] | 3.19 [2.95, 6.00] | 0 | 9 / 1.60 |
| Mu Cang Chai positives (2017-08-02) (n = 1170) | 20% | 59.6% [57.0%, 86.2%] | 2.94 [2.81, 4.25] | 0 | 9 / 1.60 |

CI: 2,000 draws of 13 km blocks of the positives, seed 17 (lsa2_5 method). **Province-wide thresholds differ from the study-area thresholds of lsa2_7, so these numbers are not directly comparable with lsa2_7.**

## Interpretation (rules fixed in the plan, section 1 rule 8)

- The map ranks relative susceptibility within the province; it is not a hazard map, not a probability of landslide occurrence, and must not be used for warning.
- "Mô hình học từ các sự kiện ngoài Yên Bái; hiệu năng chuyển giao đã báo ở lsa2_7 (Trạm Tấu ROC-AUC 0,798 [0,765; 0,831]; Mù Cang Chải lift top 20% khoảng 1,5). Vùng ngoài miền huấn luyện được đánh dấu và kém tin cậy hơn." (The model learned from events outside Yen Bai; transfer performance is the lsa2_7 result; areas outside the training domain are marked and less reliable.)
- "Bản đồ ưu tiên sườn hướng nam; vai trò của aspect chưa giải quyết (UNRESOLVED)." (The map favours south-facing slopes; the role of aspect is UNRESOLVED.) Basis: the lsa2_4 post-hoc 2 sector result (favoured sectors SE, S, SW in both training events); this was not tested on this map (plan R12).
- Districts are not ranked or compared as a conclusion about risk.
- Results are reported as obtained; no further analysis is part of this step.
