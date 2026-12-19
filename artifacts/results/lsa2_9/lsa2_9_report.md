# lsa2_9 report: the lsa2_8 model packaged for a service

Date: 2026-12-19. Plan: `artifacts/decisions/lsa2_9_plan.md` (f8c8116), committed before running. Experimental prototype. No new model, no new metric: every gate reproduces a number that already exists in lsa2_7 or lsa2_8. Labels: `HISTORICAL_EVENT`.

**Status: PASS.** Model: `REBUILT` (the lsa2_8 file is not on this machine; refitted with the manifest params; file SHA256 `075a1cffb149…` differs from `f9b5212dc597…` because a pickle is not byte-stable across machines, while G1 shows the predictions are identical).

| Gate | Check | Result |
|---|---|---|
| G0 | SHA256 of the 2 lsa2_3 datasets, Yen Bai polygon, lsa2_5 positives | PASS |
| G1 | feature names and count, n_pos/n_neg, training prediction hash (invariant 7) | PASS |
| G1b | prediction hash on the 3,292 reference points recorded in the model card (D2; from the REBUILT model) | recorded |
| G2 | Trạm Tấu ROC-AUC 0.7982021544 = lsa2_7 0.7982021544 (n = 2122) | PASS |
| G3 | capture read from the class map at stored x, y (D1) = lsa2_8 (TT top 10% 52.07%, top 20% 72.42%; MCC 33.16%, 59.57%) | PASS |

## Map pixel versus model on the point (descriptive, rule 3)

The service has two paths: `/point` reads the lsa2_8 map pixel, `/predict` runs the model on features given by the caller. At the recorded points the map was built from pixel features, the reference file holds point features, so the two scores differ a little. This is a consistency check, not accuracy.

| Set | Label | n | Correlation | Mean abs. difference | Same class (top 10 / 10-20 / rest) |
|---|---|---|---|---|---|
| TT | 0 | 863 | 0.929 | 0.040 | 89.57% |
| TT | 1 | 1258 | 0.876 | 0.048 | 84.98% |
| MCC | 1 | 1170 | 0.886 | 0.043 | 81.79% |

By WGS84 lon/lat (D1): 14 of 3292 points get another pixel class than by stored x, y; all lie on a pixel edge (607 points within 1e-6 pixel of an edge), where the stored coordinates themselves carry ~1e-9 m of float noise. Capture by lon/lat: TT 52.31% / 72.26%, MCC 33.08% / 59.40%.

## Pack

`lsa2_9_train_encoded.parquet` (TRAIN, 15 encoded columns + label: lets a service prove that the model file it loads is the lsa2_8 model by the prediction hash), `lsa2_9_reference_points.parquet` (Trạm Tấu test rows and Mù Cang Chải positives with WGS84 and EPSG:32648 coordinates and the 9 raw features), `lsa2_9_model_card.json` (feature lists, params, hashes, training domain, thresholds, expected values, the lsa2_8 interpretation sentences).

## Interpretation (plan section 4)

The packaged model and map are the ones evaluated in lsa2_7 and lsa2_8, nothing more. The service ranks relative susceptibility inside Yên Bái; it is not a hazard map, not a probability of a landslide and not a warning. Transfer performance stays the lsa2_7 result (Trạm Tấu ROC-AUC 0,798 [0,765; 0,831]).

## D2: what G1 can and cannot show

On TRAIN the model returns the labels exactly (training predictions equal labels: True), as any fully grown ExtraTrees (bootstrap off, min_samples_leaf 1) does. The training prediction hash of the lsa2_8 manifest therefore proves that the file is a 15-feature model that memorises this TRAIN, not that it is the seed-17 model. What ties the packaged model to lsa2_7/lsa2_8 is G2: lsa2_7 reports the Trạm Tấu AUC per seed (17: 0.798202, 29: 0.798089, 41: 0.793536, 53: 0.795404, 67: 0.799063), and the match is exact. The card now also holds the prediction hash on the reference points, which the service checks; on the machine that has the lsa2_8 file, rerunning this script or `python -m lews.lsa check` with it shows whether the file and the refit agree.

## Notes

- lsa2_8 model file absent or different here; refitted with the manifest params in 0.2 s and saved to results/lsa2_9/lsa_v2_et_yenbai_lsa2_8_rebuilt.joblib (gitignored)
