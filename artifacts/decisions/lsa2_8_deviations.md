# lsa2_8 deviations

Plan: `artifacts/decisions/lsa2_8_plan.md` (`2b2d911`). Each deviation is committed before the run continues.

## D1: first run stopped by the C: disk guard; province raster assembled as disk-backed arrays

Date: 2026-10-07.

- **What happened.** The first run downloaded all 9 terrain sub-windows (cached in `data/lsa2_8/`) and then stopped itself with exit code 3: the plan's watchdog found C: at 1.29 GB free (limit 2 GB) and wrote `results/lsa2_8/lsa2_8_STOP_lsa2_8.json`. Nothing was deleted. The stop came before the land-cover download, the line layers, the raster check, the model fit and any scoring; no model file, manifest, score or number exists from that run. C: had 3.3 GB free before the run; the Windows pagefile on C: (system-managed) had grown to about 14.9 GB on a machine with under 2 GB of free physical memory. Whether this script or other running programs caused the growth was not established.
- **Change (plan R4).** The 9 sub-windows are still pasted on their common pixel grid into one array per band with overlapping pixels asserted identical, but each array is now a float64 `.npy` memory-mapped file in `data/lsa2_8/` (`lsa2_8_terrain_mosaic_<band>.npy`, on D:) instead of an in-memory array. Values are unchanged (same dtype, same paste). Tested on the cached sub-windows only: 3,588 × 4,508 pixels, 81,060 overlapping pixels identical.
- **Not changed.** The watchdog and its 2 GB limit, the rules, the grid, the masks, the raster check, the model, the thresholds and the reported quantities.
- **Consequence.** The run restarts from the cached sub-windows (no repeated terrain download) once C: has at least 2 GB free. The guard is not lowered or bypassed.
