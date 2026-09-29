# LSA v2.1 — Decision record

Date: 2026-09-28 · Scope: closes the lsa2_1 shortcut probe · Status of LSA v1.0: **SUPERSEDED**

> Experimental research prototype. Nothing here is evidence of operational or life-safety performance.

## 1. Question and gate G1
M6 reported ROC-AUC 0.9998 for ExtraTrees on the M5 dataset under 5 km spatial CV. The question was
whether this reflects landslide susceptibility or a shortcut. E5a reproduces M6 exactly (Δ = 0, identical folds).

The first hypothesis was that the 718 all-NaN rows (all 2017 positives) are the primary shortcut.
**G1 = FAIL (hypothesis rejected)**: a model on NaN artifacts alone (E1) reaches
0.741, close to the theoretical ceiling 0.787 of a flag that marks only
718 of 1252 positives, and removing the 2017 rows (E3) leaves ROC-AUC at 0.9986
(−0.0011). The NaN shortcut exists but is a secondary factor.

## 2. Decomposition on 2023 positives + local negatives
Rows: 534 positives (2023) + 111 negatives within 20 km of a 2023 positive; shared 5 km spatial CV (25 runs).

| Step | Experiment | Inputs | ROC-AUC | Gain vs previous step |
|---|---|---|---|---|
| 1 | `E10c_static` | 6 static features | 0.751 | — |
| 2 | `E10e_pixel_id_only` | ERA5 pixel identity only (one-hot, no static features) | 0.931 | +0.180 |
| 3 | `E10d_window_matched` | 6 static + 7 dynamic, negatives window-matched (< 2023-08-05) | 0.965 | +0.034 |
| 4 | `E10c_2023_local_neg_static_dynamic` | 6 static + 7 dynamic, M5 values (negatives to 2023-12-31) | 0.998 | +0.032 |

Of the 0.21 ROC-AUC gained by adding the dynamic features (E10c_static → E10d), about 0.18 is
reproduced by the ERA5 pixel identity alone (E10e); the dynamic features add about 0.03 beyond pixel
identity, and the temporal-window mismatch adds about 0.03 more (E10d → E10c). The steps are not
strictly nested (E10e has no static features), so the split is indicative.

## 3. Inflation mechanisms, by impact
1. **Negative-sample geography (largest).** Negatives are spread over the province while positives sit in a small
   western area: median distance from a negative to the nearest positive 54 km, none within
   1 km (the buffer is an exclusion zone), 59% of negatives below the lowest
   positive. Location alone (E6) gives 0.9995; elevation alone (E7) 0.786;
   static features (E2) 0.909, falling to 0.690 with local negatives only
   (E10, 20 km) and to 0.897 / 0.809 /
   0.702 with 10 / 20 / 30 km blocks (E9_E2). Evidence: E6, E7, E2, E9_E2, E10,
   `lsa2_1_negative_diagnostics.csv` (report section 6).
2. **Climate-pixel fingerprint.** The ERA5/GPM-derived dynamic features take one value per coarse climate cell
   (~11 km), so they encode location. Dynamic features alone, without 2017 rows (E8), give
   0.9995; with static + dynamic the AUC stays at
   0.991–0.997
   under 10–30 km blocks (E9_E3). In the local
   set there are only 14 ERA5 pixels (4 with positives); pixel identity
   alone (E10e) gives 0.931 vs 0.965 for window-matched features
   (E10d). Evidence: E8, E9_E3, E10d, E10e, `lsa2_1_e10d_era5_pixels.csv`.
3. **Temporal-window mismatch.** M5 negatives use 2017–2023 (cutoff 2023-12-31), 2023 positives use 2017–2022.
   Recomputing the negatives with the positives' window lowers ROC-AUC from
   0.998 (E10c) to 0.965 (E10d), and the univariate
   AUC of `rainfall_mean_annual` from 0.807 to 0.510.

The NaN shortcut (section 1) is a secondary factor. Gate G_mechanisms_identified = **PASS**
(criteria in `lsa2_1_gate_result.json`).

## 4. Limitations
- Positives are concentrated in 15 of 296 5 km blocks
  (5 with 2017, 10 with 2023 positives), so the
  number of independent clusters is small.
- E9 at 20 / 30 km has only 15/25 and 10/25 valid runs (E9_E2) and
  10/25, 10/25 (E9_E3); single-class folds are excluded.
- E10b (22/25 valid runs), E10c and E10d have skewed class ratios; read ROC-AUC, not PR-AUC.
- ERA5 pixels are identified empirically (identical raw temperature series), not from the grid definition.
- E10f / E10f_static (leave-pixel-out) are not interpretable: one pixel holds
  459 of 534 positives (86%),
  so the fold that holds it out has too few positives to learn from; E10f_static is also low
  (0.309), showing the low pooled AUC comes from the fold
  structure, not the features. More pixels with positives are needed for a meaningful leave-pixel-out test.
  E10f uses ExtraTrees random_state=17.
- `rainfall_mean_annual` is too large by ×24 in M3.7/M5 (`UNIT_BUG_CONFIRMED`, `lsa2_1_rainfall_unit_check.md`);
  a constant factor does not change the rankings above (not re-run).

| Not used as evidence | CV | ROC-AUC | Note |
|---|---|---|---|
| `E10f_leave_pixel_out` / `E10f_static` | leave-one-ERA5-pixel-out, pooled OOF | 0.422 / 0.309 | not interpretable (see 4) |

## 5. Decision
**LSA v1.0 = SUPERSEDED.** The high AUC reported for v1 reflects the geographic separation between the event area
and the rest of the province (plus climate-pixel identity and a temporal-window mismatch), not landslide
susceptibility. The v1 models and artifacts are **kept unchanged**: nothing is deleted, modified or retrained.
New LSA work goes to the lsa2_x branch.

## 6. Known defects of v1 (see `artifacts/errata/lsa_v1_errata.md`)
- `rainfall_mean_annual` unit: ×24 too large (section 4).
- `models/lsa/v1/lsa_v1_manifest.json` names `results/m5/temporally_valid_dataset.parquet` as `training_dataset`, but
  the frozen `extra_trees.joblib` has 50 features from a single-location daily series (`prepared_data/`, split by
  year). The M6 evaluation (AUC 0.9998) is therefore not a property of the frozen joblib. Details in the errata.
- Provenance of `models/lsa/v1/` (copied from `trained_models/`, a daily single-location model; no fitted M6–M9 LSA
  model exists) and the GPM duplicate-day finding are recorded in `artifacts/errata/lsa_v1_errata.md`, sections E4–E5.

## 7. Constraints for lsa2_2
- Positives: Planet-mapped points of the August 2017 event.
- Negatives: inside the event area (AOI, or convex hull of positives + 5 km), excluding ~250 m around every COOLR
  landslide point.
- Features: static only (+ ESA WorldCover, distance to river, distance to road).
- CV: spatial blocks of 2 km and 5 km; report the number of independent clusters and of single-class folds.
- Reference points: E10b (0.815) and E10c_static (0.751).
- Expected ROC-AUC 0.75–0.85. If > 0.95, re-check the negative sampling before trusting the result.
