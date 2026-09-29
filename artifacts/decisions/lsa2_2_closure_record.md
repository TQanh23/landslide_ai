# lsa2_2 closure record

Date: 2026-09-29. Closes lsa2_2. Gate results (commit `3aa1abf`, `artifacts/gates/lsa2_2_gate_result.json`) are unchanged: **G-label PASS, G-events FAIL.** No model runs or negative sampling were done here. Experimental prototype; no operational claim.

## 1. Selected event

**2018-06-23:** 583 in-domain Planet points, N_eff (5 km) 38.20, largest block share 0.057 (pre-registration `cec4235`, gate `3aa1abf`).
**Province split (C1, GAUL 2015):** Lai Chau 579, Lao Cai 4; Dien Bien, Son La, Hoa Binh and Yen Bai 0. The same date has 160 more Planet points outside the domain (Ha Giang 157, Yunnan 3). Following the pre-registration, these are not used. In practice the label is a Lai Chau (Sin Ho) event, not a Yen Bai one.

## 2. Out-of-event validation

Out-of-event validation is dropped from NCKH because G-events FAILed, as pre-committed. It is listed as future work.

## 3. Feature change vs plan

- **ESA WorldCover (2020/2021) is REJECTED.** It post-dates the event and can encode landslide scars, which would leak the label.
- **Land cover replacement (C2):** `COPERNICUS/Landcover/100m/Proba-V-C3/Global`, image `2017` (the collection has 2015–2019; the 2018 image spans the event, so it is not used). A 10 m alternative is a pre-event composite from `GOOGLE/DYNAMICWORLD/V1`: 125 images over the study area between 2017-06-06 and 2018-05-19 (filter 2017-06-01 to 2018-05-31).
- **OSM roads are kept, with a limitation:** current OSM may include roads and edits made after the event.
- **SRTM and OpenLandMap are unchanged.**

## 4. Study area: footprint found

**C3 source:** Amatya et al. (2022), GDJ 9:315–327, <https://doi.org/10.1002/gdj3.145>. The data are at <https://figshare.com/articles/dataset/Rainfall-induced_landslide_inventories_for_Lower_Mekong/14199227>, file `Landslides_LMR.zip` (441,516 B, SHA256 `e20b3dcb…70f2`, saved to `data/lsa2_2/`). The zip contains `Footprint.shp`, 56 polygons with only District and Satellite attributes and no date.
**Linking footprints to the event:** a footprint belongs to the event if it contains at least one in-domain 2018-06-23 point. That gives IDs 31 (Than Uyen, PlanetScope) and 33–37 (Sin Ho, RapidEye). All 583 points fall inside these, and they contain no Planet points from any other date. Footprint 32 (Tam Duong) overlaps the hull but contains no points from any date, so it is excluded.
**Decision:** lsa2_3 uses hull+5 km ∩ event footprint, which is 2786.4 km² (the hull alone is 4748.5 km²). Files: `results/lsa2_2/lsa2_2_study_area_footprint.geojson` (SHA256 `f3812dd5…f4c3`) and `data/lsa2_2/lsa2_2_event_footprint_2018-06-23.geojson` (`e6b1b885…723b`).
This is logged as deviation D1 in `lsa2_2_deviations.md`. It is the AOI substitution the pre-registration anticipated.
**Limitations:**
- The link to the event is by containment, because the footprint file has no dates.
- Sin Ho was mapped from RapidEye, a Planet-operated constellation.
- Parts of a footprint may still be cloud-masked, so some negatives may be unmapped slopes (label noise).

## 5. Exploratory replication

lsa2_4 also runs the identical v2 pipeline on 2017-10-10 (1084 points, N_eff 13.83, which is at PASS_WITH_LIMITATION level). This run is labelled exploratory. It is a replication within a second event, not cross-event validation.

## 6. Comparison caveat

E10b (0.815) and E10c_static (0.751) come from different events (2017-08-02 and the 2023 news batch). AUC differences between them and v2 cannot be attributed to design alone.

## 7. NCKH note

2017-08-02 (the E10b positives) has 5 raw blocks but N_eff is only 2.54 (largest block share 0.458). The uncertainty in E10b is therefore worse than "5 clusters" suggests.
