# lsa2_9 deviations

## D1 (2026-12-21): two-stage export

First run (Quynh, Colab, `tile_scale=16`): the single `Export.table.toDrive` task (`reduceToVectors` + `reduceRegions` on the full composite graph) failed after 45 min with `Computation timed out` (about 12.5 M EECU-seconds). No candidate was produced, so no result was seen.

Change: stage A exports the change code before the size filter (1 = S2, 2 = S1) and the statistic bands, masked to changed pixels, at 10 m EPSG:32648 as an Earth Engine asset (`Export.image.toAsset`, tiled). Stage B reads that asset, applies the size filter (`connectedPixelCount` per source), vectorises and averages the statistics, and exports the GeoJSON to Drive. `tile_scale` now applies to stage B only (default back to 4). Every threshold, window, collection, filter and the sample rules of the plan are unchanged; the candidate set is the same definition, computed in two steps.
