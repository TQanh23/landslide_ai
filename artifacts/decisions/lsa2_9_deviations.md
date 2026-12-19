# lsa2_9 deviations

## D1 (2026-12-19, after the first run): G3 reads the class map at the stored x, y; the lon/lat path is reported

First run: G3 FAIL by lon/lat. 14 of the 3,292 reference points get another pixel class by WGS84 lon/lat than by their stored EPSG:32648 x, y. All 14 lie on a 30 m pixel edge: the stored x, y themselves carry about 1e-9 m of float noise (for example x = 437729.9999999958, column 1757.99999999986), and the lon/lat round trip moves them to the other side of the edge. lsa2_8 indexed the positives by stored x, y. A second attempt, rounding the projected coordinates to 1e-6 m before flooring, made it worse (it moved the stored values that sit just below an edge): not kept.

Change: G3 reads the rasters at the stored x, y, exactly as lsa2_8 did, and passes. The lon/lat path is computed as well and reported (count of differing points, whether they all lie on pixel edges, capture by lon/lat) in the report, the gate file and the model card (`lonlat_lookup_note`). The service in lews-app accepts both lon/lat and x, y in EPSG:32648. Nothing else changed; the whole script was rerun.
