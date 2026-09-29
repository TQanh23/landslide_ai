# lsa2_2 closure addendum

Date: 2026-09-29. This addendum amends `artifacts/decisions/lsa2_2_closure_record.md` (`8cd7e28`), which is not edited. It is based on lsa2_2 deviations D3 and D4 (`artifacts/decisions/lsa2_2_deviations.md`).

## Inventory correction

COOLR holds an incomplete copy of the Amatya et al. (2022) inventory. It lacks **6,148 of 10,873** Amatya Vietnam points; every COOLR Planet point matches an Amatya point at 0 m.
- **D3:** positives and study area now come from Amatya (`Landslides_LMR.shp`). The event is assigned through the manuscript's Table 1 and footprint containment, and the study area is clipped to the domain.
- **D4:** the gates were re-evaluated with unchanged thresholds.

| | G-label | G-events |
|---|---|---|
| COOLR (`3aa1abf`) | PASS (2018-06-23, n 583, N_eff 38.20) | FAIL (2 events) |
| Amatya (D4, governs) | PASS (2018-06-23, n 1149, N_eff 35.85) | PASS (4 events) |

## Superseded items

- **Item 2** (out-of-event validation dropped) is superseded. Because G-events now passes, lsa2_4 runs a real out-of-event test: train on 2018-06-23 and test on 2017-10-10, and the reverse. Details are in `artifacts/decisions/lsa2_3_preregistration.md` §8.
- **Item 5** (2017-10-10 exploratory, "not cross-event validation") is superseded the same way. The 2017-10-10 in-event CV remains a replication, and the two events now also form the out-of-event test pair.
- **Item 7 restated:** "E10b's positives (718 COOLR points) have N_eff 2.54; the full Amatya 2017-08-02 event has N_eff 6.75."

## v1 context (not gating)

26 of the 1,198 v1 negatives (M5) lie within 250 m of an Amatya point that is missing from COOLR. So do 343 of the 718 v1 Planet positives.
