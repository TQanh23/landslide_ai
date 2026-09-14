# M2.5 — Methodology Decision Freeze Gate

## 1. Purpose
The purpose of M2.5 is to convert the unresolved M2 methodological questions into an explicit, versioned experiment contract that M3 must follow exactly. This is a human-review and decision-freeze stage, not a data reconstruction, model-training, or feature-engineering stage.

## 2. Frozen M1/M2 facts
- **Target model**: Extra Trees + REDUCED-PHYSICAL
- **Features**: `elevation`, `slope`, `aspect`, `roughness`, `clay`, `gamma`, `temperature_mean`, `soil_moisture_mean`, `rainfall_mean_annual`, `rainfall_max_3d`, `B4_mean`, `B8_mean`, `NDVI_mean`.
- **Dataset**: 1,252 positive rows, 1,198 negative rows, 2,450 total rows.
- **Positive lineage**: All 1,252 positive rows have exact coordinate matches to unique COOLR events.
- **Event temporal precision**: `temporal_precision = DATE`. No event times are invented.

## 3. Decision A — cutoff
**Approved Policy**: STRICT_PRE_EVENT
The rule is `observation_date < event_date`. Observations on the same day are `SAME_DAY_AMBIGUOUS` and are excluded. The Earth Engine filter `filterDate(start, event_date)` will safely drop same-day imagery because the end bound is exclusive.

## 4. Decision B — negative pseudo-absence policy
**Approved Policy**: FIXED_GLOBAL_CUTOFF
Negative/background samples will use a fixed common cutoff (e.g. the end of the study period) rather than generating random assignment. This avoids arbitrary injection of dates and adheres to the original dataset's spatial-only background assumptions, evaluated up to the study boundary.

## 5. Decision C — partial-year policy
**Approved Policy**: COMPLETE_CALENDAR_YEARS_ONLY
To preserve the legacy "annual mean" semantics, only complete pre-event years will be used in aggregation. Partial event years are excluded from the annual means.

## 6. Decision D — rainfall_max_3d
**Approved Policy**: LEGACY_SEMANTIC_PRE_EVENT
The strict legacy semantic is preserved: calculate the annual maximum of the backward 3-day sum, resetting each calendar year. The only modification is that any days or years occurring on or after the event cutoff are strictly excluded from the "maximum across admissible years". 

## 7. Decision E — missing source policy
**Approved Policy**: RETAIN_WITH_EXPLICIT_MISSING
When an event does not have sufficient pre-event observations to reproduce the legacy feature accurately, the value is marked as missing/NaN. Imputation is allowed only if the imputation itself uses exclusively pre-event information.

## 8. Decision F — evaluation seeds
**Approved Policy**: AUDIT_SPECIFICATION_SEEDS
The spatial-CV evaluation will explicitly enforce the random seeds specified in the audit methodology: `17, 29, 41, 53, 67`, overriding the legacy `42`.

## 9. Decision matrix
A comprehensive methodology decision matrix comparing interpretations, leakage risk, legacy semantic preservation, and scientific rationale has been generated and saved at:
[`results/m2_5/methodology_decision_matrix.csv`](file:///d:/landslide_ai/results/m2_5/methodology_decision_matrix.csv)

## 10. Recommended primary configuration
The primary configuration focuses on strict temporal validity. It evaluates whether the LSA model remains valid when post-event information is completely removed, while rigidly enforcing the identical legacy feature semantics.

## 11. Alternative sensitivity configurations
Any configurations that construct new predictors (e.g., an event-centered maximum rainfall trigger replacing calendar-year maximum) or new negative-sample matching heuristics are marked as `SEPARATE_SENSITIVITY_EXPERIMENT`. The primary configuration does not include these semantic alterations.

## 12. Human approval requirements
All methodology decisions (A through F) were previously reviewed and explicitly APPROVED by the user prior to this freeze gate. 

## 13. M3 implementation contract
The final methodological constraints have been formalized into an immutable configuration contract at:
[`config/temporal_validity_contract.yaml`](file:///d:/landslide_ai/config/temporal_validity_contract.yaml)

M3 must load this exact contract and must NOT modify it. Any conflicts must halt the reconstruction rather than fallback silently.

**Final Status:** `READY_FOR_M3`
