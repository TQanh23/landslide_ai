# lsa2_5: 2017-08-02 exploratory capture (EXPLORATORY)

Date: 2026-09-30. Plan: `artifacts/decisions/lsa2_5_explore_20170802_plan.md` (7fd9446), committed before running. **EXPLORATORY (N_eff ≈ 6.75): no AUC, no negatives.** Experimental prototype; the map ranks pixels and is not a hazard map. Labels: `HISTORICAL_EVENT`.

**Caveats (mandatory).** The final 2018-06-23 model was trained in other districts (Lai Chau), so event transfer and spatial transfer are mixed. The Planet illumination caveat from lsa2_4 applies (post-hoc 2: aspect UNRESOLVED; both events mapped from Planet imagery under winter sun). This result is not comparable numerically with E10b (0.815 is an AUC, not a capture rate).

## Setup

- Temporal admissibility: earliest pre-event image 2016-02-09 (Table 2) → branch **final 2018 model as is**; model `models/lsa/v2/lsa_v2_et_2018-06-23.joblib` (match check PASS).
- Study area: 1782.1 km² (lsa2_2 D3 rule via lsa2_3 event setup; footprints 41,42,43,44).
- Positives (full set): 1922 (in study area: 1922; on masked pixels: 0). COOLR subset: 718 v1 positives, rule "lsa2_2: nearest Amatya point < 1.0 m (EPSG:32648)", 718 matched, 718 in the full set.
- Raster check (part 2 code and criteria, 1922 positives): **PASS**.

| Feature | Max abs diff | % of range | Map pixel median / p95 |
|---|---|---|---|
| elevation | 0 | 0.000% | 0 / 20 |
| slope | 0 | 0.000% | 0 / 9 |
| aspect | 0 | 0.000% | 0 / 33 |
| roughness | 0 | 0.000% | 0 / 12 |
| clay | 0 | 0.000% | 0 / 1 |
| gamma | 0 | 0.000% | 0 / 0.196 |
| dist_to_river | 21.2 | 0.615% | 6.97 / 15 |
| dist_to_road | 21.21 | 0.087% | 6.75 / 15.7 |
| landcover_2015 | 0.00% of points differ | — | 1.93% of points |

## Capture (thresholds from this raster's own score distribution)

| Set | Top | Threshold | Real area | Capture | 95% CI | Lift | Lift 95% CI | Blocks 13 km | N_eff 13 km / 5 km |
|---|---|---|---|---|---|---|---|---|---|
| full set | 10% | 0.680 | 10.6% | 18.2% | [15.5%, 27.1%] | 1.72 | [1.47, 2.57] | 15 | 3.50 / 6.75 |
| full set | 20% | 0.580 | 20.1% | 34.9% | [31.6%, 47.1%] | 1.74 | [1.58, 2.35] | 15 | 3.50 / 6.75 |
| COOLR subset | 10% | 0.680 | 10.6% | 13.6% | [13.5%, 16.7%] | 1.29 | [1.28, 1.58] | 2 | 1.07 / 2.54 |
| COOLR subset | 20% | 0.580 | 20.1% | 27.4% | [27.2%, 33.3%] | 1.37 | [1.36, 1.66] | 2 | 1.07 / 2.54 |

**Rule (full set, top 20%): ABOVE_CHANCE** (ABOVE_CHANCE if the lift lower CI > 1; INCONCLUSIVE otherwise). COOLR subset: descriptive only.

## Aspect (descriptive; slope ≥ 5°)

Median post-event sun at 10:30 UTC+7 on ['2017-12-22']: azimuth 152.3°, elevation 39.5° (post-hoc 2 A2 method and assumptions).

| Sector | Positives | Share of positives | Share of pixels | Ratio |
|---|---|---|---|---|
| N | 16 | 0.8% | 12.9% | 0.06 |
| NE | 48 | 2.5% | 11.5% | 0.22 |
| E | 165 | 8.6% | 9.5% | 0.91 |
| SE | 455 | 23.8% | 11.7% | 2.03 |
| S | 726 | 38.0% | 15.4% | 2.47 |
| SW | 373 | 19.5% | 15.9% | 1.23 |
| W | 107 | 5.6% | 12.2% | 0.46 |
| NW | 20 | 1.0% | 10.9% | 0.10 |

## Log and assumptions

- Sun geometry: post-hoc 2 A2 method and assumptions (District post-image date from the lsa2_2 Table 2 transcription; nominal 10:30 UTC+7; NOAA algorithm, pvlib not installed; footprint centroid of the lowest-index own-District footprint).
- 394 positives lie in more than one own-District footprint; the lowest-index footprint is used.
- Capture denominator: all positives of the set; positives on masked pixels count as not captured (part 2 capture()).
- Raster check scope: positives with complete point features and not on class 80 (0 excluded for NaN, 0 for class 80).
- Event setup (lsa2_3 code) wrote its files to results/lsa2_5/; the positives file is renamed to the lsa2_5 prefix.

Disk: start C 3.797 GB / D 43.678 GB; after raster check C 3.796 GB / D 43.664 GB; after map C 3.763 GB / D 43.661 GB; end C 3.763 GB / D 43.661 GB
