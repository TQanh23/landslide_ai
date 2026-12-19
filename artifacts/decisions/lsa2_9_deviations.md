# lsa2_9 deviations

## D1 (2026-12-19, after the first run): snap projected coordinates before flooring in G3

First run: G3 FAIL. 14 of the 3,292 reference points have stored EPSG:32648 coordinates exactly on a 30 m pixel edge (for example x = 437645.0). Projected back from their stored WGS84 lon/lat (which agree with x, y to about 1e-9 m), they come out as 437644.9999999998 and floor into the neighbouring pixel; lsa2_8 indexed the positives by stored x, y. Captures were off by at most 0.24 percentage points (TT top 10%: 52.31% vs 52.07%).

Change: `raster_at` rounds the projected x, y to 1e-6 m (`SNAP_DECIMALS = 6`) before flooring. The service in lews-app does the same, so a lon/lat query and the lsa2_8 index agree on edge points. Nothing else changed; the whole script was rerun.
