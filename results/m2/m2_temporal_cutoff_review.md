# M2 — Temporal Cutoff and Source Availability Specification

## 1. Objective
The objective of M2 is to establish a scientifically defensible temporal cutoff, event-to-sample lineage, source availability, and reconstruction specification without reconstructing the final temporally valid model dataset yet.

## 2. Positive event lineage
- Total positive model rows: 1252
- Matched coordinates: 1252 (Exact match)
- Multiple COOLR event matches: 0
- Unique COOLR event IDs: 1252

All 1,252 positive rows have been successfully reconciled to COOLR events via exact coordinate matching.

## 3. Negative-sample status
Negative pseudo-absence rows have no event date. For these rows, the `event_date_status` has been recorded as `NO_EVENT_DATE`.

**Policy Proposal for M3/M4:**
Since negative pseudo-absences represent areas without recorded landslides, assigning them random dates or using sample-generation dates introduces temporal leakage or dataset bias. The recommended policy for negatives is to compute dynamic features up to a fixed, globally conservative cutoff date (e.g., the end of the study period or a specific year), provided it aligns with the training goals, or to sample dates from the distribution of positive events. This requires user review (Decision B).

## 4. Event temporal precision
The COOLR inventory contains `event_date` but no exact time of day. Therefore, the temporal precision is restricted to `DATE`.
The candidate cutoff rule selected is a **Strict Pre-Event Cutoff**: any source observation must have occurred on a date strictly before the `event_date`.
- Default conservative candidate: `< event_date`
- Same-day observations are marked as `SAME_DAY_AMBIGUOUS` to prevent data leakage.

## 5. Candidate cutoff rule
The candidate cutoff rule relies solely on dates prior to the recorded `event_date`.

## 6. Earth Engine date-boundary verification
When using Earth Engine's `ee.ImageCollection.filterDate(start, end)`:
- The `start` boundary is **inclusive**.
- The `end` boundary is **exclusive**.
Therefore, calling `filterDate('2017-01-01', event_date)` will safely include all imagery up to 23:59:59 the day before `event_date`, aligning perfectly with the conservative strict pre-event cutoff requirement.

## 7. Static feature provenance
- **elevation**: USGS/SRTMGL1_003 (Static)
- **slope**: ee.Terrain.products(USGS/SRTMGL1_003).slope (Static)
- **aspect**: ee.Terrain.products(USGS/SRTMGL1_003).aspect (Static)
- **roughness**: Derived from USGS/SRTMGL1_003 (Static)
- **clay**: OpenLandMap/SOL/SOL_CLAY-WFRACTION_USDA-3A1A1A_M/v02 (Static)
- **gamma**: Derived from OpenLandMap/SOL/SOL_BULKDENS-FINEEARTH_USDA-4A1H_M/v02 (Static)

The static feature sources have been confirmed against the original semantics without upgrading provenance confidence.

## 8. Dynamic feature availability
Observations prior to the `event_date` for ERA5-Land (Temperature, Soil Moisture, Rainfall) and NASA GPM (Rainfall) are tracked. See `temporal_source_availability.csv` for detailed availability status per event.

## 9. Sentinel-2 source provenance
- **B4_mean** & **B8_mean**: Source is `COPERNICUS/S2_SR_HARMONIZED`.
- Cloud masking relies on QA60 (bits 10 and 11) and `CLOUDY_PIXEL_PERCENTAGE < 20`.
- The temporal provenance has been evaluated against these exact semantics without switching to Cloud Score+.

## 10. Rainfall semantics
- **rainfall_mean_annual**: Requires annual mean hourly precipitation annualized by 24 × 365.25. How to handle partial years remains ambiguous.
- **rainfall_max_3d**: Requires max across years of annual max of backward 3-day sum. Its interaction with an event-centered cutoff versus a calendar-year reset is ambiguous.

## 11. NDVI dependency
- **NDVI_mean**: Will only be calculated as `(B8_mean - B4_mean) / (B8_mean + B4_mean)` *after* admissible inputs for B4 and B8 are temporally reconstructed.

## 12. Temporal admissibility summary
For every event, source observations have been evaluated as `PRE_EVENT`, `POST_EVENT`, or `SAME_DAY_AMBIGUOUS` (stored in `temporal_admissibility_matrix.parquet`).

## 13. Reconstruction feasibility
Most static features are **RECONSTRUCTABLE**.
Most dynamic features are marked as **SEMANTICALLY_AMBIGUOUS** due to partial-year aggregation logic needing user resolution.

## 14. Unresolved methodological decisions
- Partial-year aggregations for annual mean features.
- Negative pseudo-absence temporal assignment.
- Calendar year reset for `rainfall_max_3d`.
- Discrepancy in evaluation seeds (42 vs 17, 29, 41, 53, 67).

## 15. M3/M4 prerequisites
M3/M4 reconstruction is halted pending explicit human approval of the following decisions.

---

# Mandatory Human-Review Decisions

**Decision A — Date-only cutoff**
What conservative cutoff should be used when only event_date is known? (Proposed: Strict pre-event cutoff, excluding same-day data).

**Decision B — Negative pseudo-absence policy**
How should negatives be handled when they have no event date? (Proposed: Sample dates randomly from positive event distribution or use a fixed end-of-study-period date).

**Decision C — Partial-year aggregation**
How should incomplete event years be treated for annual features? (e.g., exclude partial years, use available months only, or calculate a running annual metric?)

**Decision D — rainfall_max_3d**
How should the legacy calendar-year-reset maximum interact with an event cutoff?

**Decision E — Missing source observations**
What policy should apply when an event does not have enough pre-event observations to reproduce the original feature semantic?

**Decision F — Evaluation seed discrepancy**
M1 found that the existing spatial-CV notebook uses random_state=42, while the audit specification calls for seeds 17, 29, 41, 53, 67. How should this discrepancy be resolved before M7?
