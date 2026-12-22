# lsa2_9 deviations

## D1 (2026-12-21): two-stage export

First run (Quynh, Colab, `tile_scale=16`): the single `Export.table.toDrive` task (`reduceToVectors` + `reduceRegions` on the full composite graph) failed after 45 min with `Computation timed out` (about 12.5 M EECU-seconds). No candidate was produced, so no result was seen.

Change: stage A exports the change code before the size filter (1 = S2, 2 = S1) and the statistic bands, masked to changed pixels, at 10 m EPSG:32648 as an Earth Engine asset (`Export.image.toAsset`, tiled). Stage B reads that asset, applies the size filter (`connectedPixelCount` per source), vectorises and averages the statistics, and exports the GeoJSON to Drive. `tile_scale` now applies to stage B only (default back to 4). Every threshold, window, collection, filter and the sample rules of the plan are unchanged; the candidate set is the same definition, computed in two steps.

## D2 (2026-12-22): round 2 = Sentinel-2 only (rule 10 re-tune)

Round 1 (Quynh, 100 candidates, seed 17, all labelled 2026-12-22): 21 yes, 51 no, 28 unclear. Precision 0.29 (Wilson 0.20–0.41) → `NOT_USABLE`.

By source (the table rule 10 allows): S1 0 yes / 36 no / 5 unclear (precision 0.00, upper bound 0.10); S2 21 / 15 / 23 (0.58, 0.42–0.73). By shape: `shape_ok` True 0.46 (n = 13 decided), False 0.24, NA 0.26; no usable signal. By reason: most `no` were S1 cases with a clear post image of unbroken forest ("mây / bóng / lỗi ảnh"); among S2, the largest group was harvested or cleared fields and swidden plots (from the review notes; the reason column was left empty for most rows).

Change, once: `use_s1=False`. Every other threshold, window, filter, the size range and the sample rules are unchanged. Round 2: `round='r2'`, stage A/B re-exported, a new random sample of 100 from the r2 candidates that do not touch a round-1 labelled polygon (seed 29). Round 2 decides with rule 9; no threshold changes after it.

Considered and not taken: raising `slope_min_deg` (15 → 20) would have given 0.75 on the round-1 S2 rows, but slope is not in the tables rule 10 allows, the value would be chosen on the same 37 decided rows, it drops about a third of the S2 candidates (including 4 100–5 100 m² slides on 17–20° slopes), and it would select the test set on a predictor of the lsa2_8 map, which inflates part B capture. S2 field false positives stay a stated limitation.

Expected: round 2 near the round-1 S2 value (0.58), so `LIMITED` is the likely outcome; `USABLE` needs about 70 % yes among decided cases.

Also seen in round 1 (limitations for the report, no change): large debris flows are missed (> 5 ha cap or the 100 m stream buffer); one slide can split into several candidates (part B merges nearby candidates); WorldCover misses narrow streamside rice and swidden fields; JRC water stops in 2021, so 2024 flood mud on low ground passes; 3–5 px candidates near houses or under haze are mostly unclear; 12 of 16 003 r1 candidates have fewer than 3 pixels after vectorising (polygon split at stage B), none in the sample.
