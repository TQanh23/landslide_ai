# lsa2_2 decision record: gate pre-registration (label and event gates)

Date: 2026-09-29. Status: **PRE-REGISTERED. Written before any landslide record was counted, filtered, grouped or plotted.**
Access before writing this: COOLR column names/dtypes and the unique values of `source_name` only; GAUL 2015 province names.
Experimental prototype; no operational claim (invariant 5).

## 1. Purpose

Decide (a) whether a single Planet-mapped event gives enough independent spatial clusters to train and spatially cross-validate LSA v2, and (b) whether enough Planet events exist for an out-of-event check.

## 2. Definitions

- **Inventory:** `satelite_data/data/landslide_inventory/landslide_events_vietnam_coolr.csv`; coordinates `event_lon`, `event_lat` (EPSG:4326); date `event_date` (string column).
- **Planet record:** `source_name == "Rainfall-induced landslide inventories for Lower Mekong"` (exact string). The other two values, `"Bao Tin Tuc"` and `"Floodlist"`, are excluded. See open item O1.
- **Domain:** union of GAUL 2015 level-1 provinces (`FAO/GAUL/2015/level1`, `ADM0_NAME == "Viet Nam"`) with `ADM1_NAME` in `"Lai Chau"`, `"Dien Bien"`, `"Son La"`, `"Hoa Binh"`, `"Lao Cai"`, `"Yen Bai"`. File: `data/lsa2_2/northwest_domain_gaul2015.geojson` (single Polygon, union maxError 1 m), SHA256 `0a105df4320fd2538e6f1febce9a698199829e487eda874a4dce18f69b5dd864`. A point is in-domain if it lies within this polygon. No bounding box is used.
- **Event:** in-domain Planet records sharing the same `event_date` value (exact string match). *Sensitivity only:* merge dates within 7 days (single-linkage on sorted dates). This is reported and does not change any gate outcome.
- **Block:** EPSG:32648, id = (floor(x/5000), floor(y/5000)), the same construction as M6 and `src/lsa/evaluation/spatial_cv.py::assign_spatial_blocks`.
- **Study area of an event:** convex hull of its in-domain points plus a 5 km buffer, unless an official Planet AOI is found (if so, the AOI is used and the substitution is logged).
- **Effective number of blocks:** N_eff = (Σ_b n_b)² / Σ_b n_b², where n_b is the number of positives of that event in block b. Also reported: raw block count, the largest block's share of points, and the same three metrics for 2 km blocks.

## 3. Gates

**G-label**, evaluated on the best event by N_eff (5 km blocks):

| Outcome | Condition |
|---|---|
| PASS | points ≥ 300 **and** N_eff ≥ 15 (≥ 3 effective blocks per test fold in 5-fold CV) |
| PASS_WITH_LIMITATION | points ≥ 300 **and** 10 ≤ N_eff < 15 (2 per fold) |
| FAIL | N_eff < 10 (fewer than 2 per fold, so fold AUC measures about one site, as in E10b with 5 blocks: AUC 0.815 ± 0.166) **or** points < 300 |

The 300-point threshold is a floor, not the binding constraint. The Hanley–McNeil SE of AUC ≈ 0.8 with 300/300 is about 0.02, far below the between-cluster variation.

**G-events:** PASS if ≥ 3 distinct events each have ≥ 50 in-domain points **and** N_eff ≥ 3 (5 km blocks); otherwise FAIL. Rationale: at 50/50 and AUC 0.75 the Hanley–McNeil SE is about 0.05 (CI about ±0.1) before accounting for spatial autocorrelation, so 50 is a lower bound. Fewer than 3 events gives too few held-out estimates.

**2 km metrics are reported only and cannot change any gate outcome.** Smaller blocks do not make points from the same rainfall event independent. The block size for lsa2_4 will be chosen separately, from the spatial autocorrelation range of the predictors.

## 4. Pre-committed actions

- **G-label PASS:** proceed to lsa2_3 with that event.
- **G-label PASS_WITH_LIMITATION:** proceed. lsa2_4 must report per-fold AUC and per-fold block counts, and the NCKH report must state the limitation.
- **G-label FAIL:** E10b is the primary LSA result, reported with its 5-cluster limitation. LSA v2 may still be built but is reported as exploratory.
- **G-events FAIL:** out-of-event validation is dropped from NCKH and listed as future work.
- Thresholds are not edited after the count. Any deviation is logged as a separate, dated deviation entry with a reason. It is not an edit to this record.

## 5. Open items (resolve before the count; do not alter thresholds)

- **O1. Planet source string.** No `source_name` value names Amatya or Planet. The Lower Mekong inventory string is the only candidate, identified by its title. The mapping has not been checked against `citation`/`method`, which were outside the permitted access for this step. Confirm before counting. If it is wrong, log a deviation redefining "Planet record" only.
- **O2. GAUL 2015** is flagged as deprecated in Earth Engine (superseded by GAUL 2025). The 2015 version is used as specified; the frozen file and hash above define the domain.
- **O3.** `event_date` is stored as a string. "Exact match" means string equality with no normalization. Any need to parse or normalize formats is logged as a deviation.
