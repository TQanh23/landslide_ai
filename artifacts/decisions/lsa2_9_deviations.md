# lsa2_9 deviations

## D1 (2026-12-19, after the first run): G3 reads the class map at the stored x, y; the lon/lat path is reported

First run: G3 FAIL by lon/lat. 14 of the 3,292 reference points get another pixel class by WGS84 lon/lat than by their stored EPSG:32648 x, y. All 14 lie on a 30 m pixel edge: the stored x, y themselves carry about 1e-9 m of float noise (for example x = 437729.9999999958, column 1757.99999999986), and the lon/lat round trip moves them to the other side of the edge. lsa2_8 indexed the positives by stored x, y. A second attempt, rounding the projected coordinates to 1e-6 m before flooring, made it worse (it moved the stored values that sit just below an edge): not kept.

Change: G3 reads the rasters at the stored x, y, exactly as lsa2_8 did, and passes. The lon/lat path is computed as well and reported (count of differing points, whether they all lie on pixel edges, capture by lon/lat) in the report, the gate file and the model card (`lonlat_lookup_note`). The service in lews-app accepts both lon/lat and x, y in EPSG:32648. Nothing else changed; the whole script was rerun.

## D2 (2026-12-19, after the PASS run): the training prediction hash does not identify the model; add a reference-point hash

While writing the service tests, an ExtraTrees with the card params but `random_state = 18` passed the G1 checks. Reason: with `bootstrap = False` and `min_samples_leaf = 1` every tree is grown until its leaves are pure, so `predict_proba` on TRAIN returns the TRAIN labels (0 or 1) for any seed, and `training_prediction_sha256` (the lsa2_8 manifest field, also used by `check_lsa2_8_model_match.py`) is the hash of the labels. It shows the file is a 15-feature model that memorises this TRAIN, not which model it is. The lsa2_8 results are unaffected (lsa2_8 used the saved file it had just fitted); only the strength of that check is.

Change: G1 also records `training_predictions_equal_labels`. The model card gains `reference_prediction_sha256`: the hash of the predictions on the 3,292 reference points (never fitted), which differs between seeds; it is taken from the model used here (`REBUILT`) and marked with its source. G2 (exact TT AUC; lsa2_7 lists a different AUC for each of the 5 seeds) stays the evidence that the refit is the seed-17 model. The service checks both hashes. The whole script was rerun; no gate changed.
