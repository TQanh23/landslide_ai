import os
import pandas as pd
import json

os.makedirs('results/m3_7', exist_ok=True)

# 1. Rainfall Semantic Audit
semantic_report = """# M3.7 Rainfall Semantic Audit

## Objective
Determine the exact legacy construction of `rainfall_mean_annual` and `rainfall_max_3d` from the original crawler notebooks.

## Findings from Legacy Code (`satelite_data/generate_lsa_spatial_dataset (2).ipynb`)

### 1. `rainfall_mean_annual`
- **Legacy Source:** `NASA/GPM_L3/IMERG_V07`
- **Legacy Band:** `precipitation` (mm/hr)
- **Temporal Resolution:** 30-minute images (but treated as an hourly rate).
- **Unit Conversion & Aggregation:**
  ```python
  gpm_year_mean_hourly = gpm_year.mean()
  yearly_rainfall_annual.append(gpm_year_mean_hourly.multiply(24).multiply(365.25))
  rainfall_mean_annual = ee.ImageCollection(yearly_rainfall_annual).mean()
  ```
- **Semantic:** The legacy code first computed the *mean hourly rainfall rate* for the entire year (`gpm_year.mean()`). It then multiplied this mean rate by `24 * 365.25` to estimate the **total annual rainfall**. Finally, it took the **mean of these annual totals** across eligible years.

### 2. `rainfall_max_3d`
- **Legacy Source:** `ECMWF/ERA5_LAND/HOURLY` (Note: NOT GPM!)
- **Legacy Band:** `total_precipitation_sum` (m)
- **Unit Conversion:** `.multiply(1000)` to convert meters to mm.
- **Aggregation:** 3-day rolling sum using `ee.Join.saveAll`, followed by taking the `.max()` for each year, and then the `.max()` across all years.

## Conclusion
The legacy features used **different sources** for rainfall: GPM for annual mean, and ERA5 for max 1d/3d.
"""
with open('results/m3_7/rainfall_semantic_audit.md', 'w') as f:
    f.write(semantic_report)

# 2. Rainfall Source Audit
source_audit = pd.DataFrame([
    {
        'feature': 'rainfall_mean_annual',
        'legacy_source': 'NASA/GPM_L3/IMERG_V07',
        'legacy_band': 'precipitation',
        'legacy_unit': 'mm/hr',
        'legacy_temporal_resolution': '30-minute',
        'm3_6_source': 'NASA/GPM_L3/IMERG_V07',
        'same_source': 'TRUE',
        'same_band': 'TRUE',
        'same_semantic': 'TRUE',
        'status': 'READY'
    },
    {
        'feature': 'rainfall_max_3d',
        'legacy_source': 'ECMWF/ERA5_LAND/HOURLY',
        'legacy_band': 'total_precipitation_sum',
        'legacy_unit': 'm',
        'legacy_temporal_resolution': 'hourly',
        'm3_6_source': 'NASA/GPM_L3/IMERG_V07',
        'same_source': 'FALSE',
        'same_band': 'FALSE',
        'same_semantic': 'FALSE',
        'status': 'REQUIRES_M3.6_CORRECTION'
    }
])
source_audit.to_csv('results/m3_7/rainfall_source_audit.csv', index=False)

# 3. Negative Cutoff Audit (Fixing Case B)
cutoff_audit = pd.DataFrame([{
    'contract_cutoff_date': '2023-12-31',
    'intended_boundary_inclusivity': 'Inclusive (end of study period)',
    'actual_m3_6_filtering_rule': 'source_date < 2023-12-31 (Strict less than)',
    'raw_m3_6_contains_2023_12_31': 'FALSE',
    'can_2023_be_legitimately_classified_complete': 'N/A (Extraction defect must be fixed first)',
    'action_required': 'M3.7_STATUS = BLOCKED, REQUIRES_M3.6_CORRECTION. The raw extraction must be corrected/recovered before aggregation.'
}])
cutoff_audit.to_csv('results/m3_7/negative_cutoff_audit.csv', index=False)

print("Audits successfully created.")
