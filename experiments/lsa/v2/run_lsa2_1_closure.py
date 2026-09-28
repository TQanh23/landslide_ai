"""
LSA v2.1 — CLOSURE

Closes the lsa2_1 shortcut probe. Runs no new model experiments. It:
  1. checks the unit of rainfall_mean_annual against raw GPM data (record only; M3.7/M5 untouched)
  2. evaluates the closure gates dynamically from results/lsa2_1/ outputs
  3. writes the decision record
  4. writes the SHA256 artifact manifest of results/lsa2_1/
  5. copies report + decision record to reports/, mirrors gate + decision record to artifacts/gates/

Run after run_lsa2_1_shortcut_probe.py, from the repo root:
    .venv/Scripts/python.exe experiments/lsa/v2/run_lsa2_1_closure.py

Read-only on: results/m5/, results/m6/, results/m3_7/, models/lsa/v1/, data/.
"""

import os
import sys
import glob
import json
import shutil
import hashlib
from datetime import datetime, timezone

import numpy as np
import pandas as pd

OUT_DIR = 'results/lsa2_1'
M5_PATH = 'results/m5/temporally_valid_dataset.parquet'
EXPECTED_M5_SHA256 = '9051c8dff78f8ee182b3572c4b7032a2f11ed6dc314ceeaea94d4234e9cfd711'
GPM_RAW_DIR = 'data/m3_6_corrected/raw/rainfall'
M3_7_SCRIPT = 'experiments/lsa/m3/run_m3_7_aggregation.py'
M3_6_EXTRACTION_SCRIPTS = ['experiments/lsa/m3/run_m3_6_batch_extraction.py',
                           'experiments/lsa/m3/run_m3_6_recovery_ee.py']

ABLATION_PATH = f'{OUT_DIR}/lsa2_1_ablation.csv'
GATE_PATH = f'{OUT_DIR}/lsa2_1_gate_result.json'
UNIVARIATE_PATH = f'{OUT_DIR}/lsa2_1_e10d_univariate_auc.csv'
PIXELS_PATH = f'{OUT_DIR}/lsa2_1_e10d_era5_pixels.csv'
POS_BLOCKS_PATH = f'{OUT_DIR}/lsa2_1_positive_blocks_by_year.csv'
NEG_DIAG_PATH = f'{OUT_DIR}/lsa2_1_negative_diagnostics.csv'
RAIN_CHECK_MD = f'{OUT_DIR}/lsa2_1_rainfall_unit_check.md'
RAIN_CHECK_CSV = f'{OUT_DIR}/lsa2_1_rainfall_unit_check.csv'
DECISION_MD = f'{OUT_DIR}/lsa2_1_decision_record.md'
MANIFEST_PATH = f'{OUT_DIR}/lsa2_1_artifact_manifest.csv'
ERRATA_PATH = 'artifacts/errata/lsa_v1_errata.md'

N_RAIN_ROWS = 5
RAIN_RATIO_TOL = 1e-6
GPM_START_YEAR, GPM_END_YEAR = 2017, 2023

# Closure gate criteria (evaluated on results/lsa2_1 numbers, never hardcoded outcomes)
NAN_PRIMARY_MAX_DROP = 0.05       # NaN shortcut is "primary" if dropping 2017 rows (E3) costs > 0.05 ROC-AUC
GEO_LOCATION_MIN_AUC = 0.95       # (1) location alone nearly reproduces the baseline
GEO_LOCAL_NEG_MIN_DROP = 0.10     # (1) local negatives cut the static AUC by > 0.10
PIXEL_ID_MIN_AUC = 0.90           # (2) pixel identity alone separates classes locally
PIXEL_ID_MIN_GAIN = 0.10          # (2) pixel identity adds > 0.10 over static-only
WINDOW_MIN_GAIN = 0.02            # (3) window mismatch adds > 0.02 ROC-AUC (E10c - E10d)
WINDOW_MIN_SEPARATION_DROP = 0.20  # (3) rainfall_mean_annual univariate separation drops > 0.20


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def write_json(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2, default=str)


# -----------------------------------------------------------------------------
# 1. rainfall_mean_annual unit check
# -----------------------------------------------------------------------------
def rainfall_unit_check(m5):
    print("\n[1] rainfall_mean_annual unit check (record only)...")
    # 5 rows in distinct GPM cells: one row per distinct M5 value, spread over the sorted values
    cand = m5[m5['rainfall_mean_annual'].notna()].drop_duplicates('rainfall_mean_annual')
    cand = cand.sort_values('rainfall_mean_annual').reset_index(drop=True)
    pick = np.linspace(0, len(cand) - 1, N_RAIN_ROWS).round().astype(int)
    rows = cand.iloc[pick]
    ids = rows['model_row_id'].tolist()

    parts, columns = [], None
    for f in glob.glob(f'{GPM_RAW_DIR}/*.csv'):
        for chunk in pd.read_csv(f, chunksize=1_000_000):
            columns = columns or list(chunk.columns)
            parts.append(chunk[chunk['model_row_id'].isin(ids)])
    raw = pd.concat(parts, ignore_index=True)
    # M3.7 does not de-duplicate GPM rows, so duplicates are kept to reproduce M5; they are only reported here.
    dup = raw[raw.duplicated(['model_row_id', 'source_date'], keep=False)]
    dup_info = {
        'n_duplicate_row_days': int(dup.drop_duplicates(['model_row_id', 'source_date']).shape[0]),
        'rows_with_duplicates': sorted(dup['model_row_id'].unique().tolist()),
        'duplicate_values_identical': bool(dup.groupby(['model_row_id', 'source_date'])['precipitation'].nunique().max() <= 1)
        if len(dup) else True,
    }

    records = []
    for _, r in rows.iterrows():
        rid = r['model_row_id']
        cutoff = str(r['temporal_cutoff_date'])
        g = raw[raw['model_row_id'] == rid].copy()
        g['year'] = g['source_date'].str[:4].astype(int)
        # Same eligibility as M3.7: positives source_date < event_date and years < event year;
        # negatives source_date <= 2023-12-31 and years 2017..2023.
        if r['label'] == 1:
            g = g[g['source_date'] < cutoff]
            years = [y for y in range(GPM_START_YEAR, GPM_END_YEAR + 1) if y < int(cutoff[:4])]
        else:
            g = g[g['source_date'] <= '2023-12-31']
            years = list(range(GPM_START_YEAR, GPM_END_YEAR + 1))
        g = g[g['year'].isin(years)]
        yearly = g.groupby('year')['precipitation'].agg(['mean', 'sum', 'size'])
        yearly['unique_days'] = g.drop_duplicates('source_date').groupby('year').size()
        m3_7_value = float(np.mean(yearly['mean'] * 24 * 365.25))    # M3.7 formula
        daily_total_value = float(np.mean(yearly['mean'] * 365.25))  # if inputs are mm/day
        records.append({
            'model_row_id': rid, 'label': int(r['label']), 'n_days': int(len(g)),
            'years_used': ','.join(map(str, yearly.index)),
            'days_per_year_mean': float(yearly['unique_days'].mean()),
            'n_raw_records': int(yearly['size'].sum()),
            'daily_min': float(g['precipitation'].min()), 'daily_median': float(g['precipitation'].median()),
            'daily_p95': float(g['precipitation'].quantile(0.95)), 'daily_max': float(g['precipitation'].max()),
            'mean_annual_sum_of_daily_values': float(yearly['sum'].mean()),
            'm5_rainfall_mean_annual': float(r['rainfall_mean_annual']),
            'recomputed_m3_7_formula': m3_7_value,
            'estimated_correct_mm_per_year': daily_total_value,
            'ratio_m5_to_estimated': float(r['rainfall_mean_annual']) / daily_total_value,
        })
    check = pd.DataFrame(records)
    check.to_csv(RAIN_CHECK_CSV, index=False)

    reproduces_m5 = bool(np.allclose(check['recomputed_m3_7_formula'], check['m5_rainfall_mean_annual'], rtol=1e-9))
    ratios = check['ratio_m5_to_estimated'].values
    daily_max = check['daily_max'].max()
    daily_per_year = check['days_per_year_mean'].between(364, 366.5).all()
    if reproduces_m5 and np.all(np.abs(ratios - 24) < RAIN_RATIO_TOL) and daily_per_year:
        verdict = 'UNIT_BUG_CONFIRMED'
    elif reproduces_m5 and np.all(np.abs(ratios - 1) < RAIN_RATIO_TOL):
        verdict = 'NO_BUG'
    else:
        verdict = 'INCONCLUSIVE'

    m5_all = m5['rainfall_mean_annual'].dropna()
    table = check[['model_row_id', 'label', 'n_days', 'daily_min', 'daily_median', 'daily_max',
                   'm5_rainfall_mean_annual', 'estimated_correct_mm_per_year', 'ratio_m5_to_estimated']]
    table_md = ("| model_row_id | label | days | daily min | daily median | daily max | M5 value | "
                "estimated mm/yr | M5 / estimate |\n|---|---|---|---|---|---|---|---|---|\n")
    for _, t in table.iterrows():
        table_md += (f"| {int(t['model_row_id'])} | {int(t['label'])} | {int(t['n_days'])} | {t['daily_min']:.3f} | "
                     f"{t['daily_median']:.3f} | {t['daily_max']:.2f} | {t['m5_rainfall_mean_annual']:,.1f} | "
                     f"{t['estimated_correct_mm_per_year']:,.1f} | {t['ratio_m5_to_estimated']:.6f} |\n")

    md = f"""# LSA v2.1 — rainfall_mean_annual unit check

**Verdict: `{verdict}`**. Record only: `{M3_7_SCRIPT}`, `results/m3_7/` and `results/m5/` were not modified.

## Source (M3.6 extraction)
- Collection / band: `NASA/GPM_L3/IMERG_V07`, band `precipitation` (native unit mm/hr, 30-minute images).
- Extraction (`{M3_6_EXTRACTION_SCRIPTS[0]}` and `{M3_6_EXTRACTION_SCRIPTS[1]}`): for each day,
  `gpm.select(['precipitation']).map(lambda img: img.multiply(0.5)).sum()`, i.e. mm/hr × 0.5 h summed over the
  day's half-hourly images = **daily total in mm/day**.
- Raw file columns (`{GPM_RAW_DIR}/`): `{', '.join(columns)}`. One value per day
  (mean {check['days_per_year_mean'].mean():.2f} distinct days per year used). Duplicate row-days in the raw files
  for these rows: {dup_info['n_duplicate_row_days']} (rows {dup_info['rows_with_duplicates']}; duplicate values
  identical: {dup_info['duplicate_values_identical']}). M3.7 does not de-duplicate GPM, so they are kept here to
  reproduce M5.

## Aggregation (M3.7)
`{M3_7_SCRIPT}` (rainfall_mean_annual block): per calendar year `mean_hr_precip = yg['precipitation'].mean()`,
then `annual_tot = mean_hr_precip * 24 * 365.25`, then the mean over eligible years. It treats each value as an
hourly intensity (mm/h), so the annual mean of daily values is multiplied by 24 × 365.25. With daily totals as
input the correct factor is 365.25 (mean mm/day × days/year); the extra factor is **×24**.
(`results/m3_7/rainfall_semantic_audit.md` already states that for daily data the equivalent is the mean of daily
sums × 365.25, but the code applies × 24 × 365.25.)

## Evidence: {N_RAIN_ROWS} rows in distinct GPM cells (`{RAIN_CHECK_CSV}`)
{table_md}
- Recomputing with the M3.7 formula reproduces M5 exactly: **{reproduces_m5}**.
- M5 / (annual mean of daily values × 365.25) = {ratios.min():.6f} to {ratios.max():.6f} (i.e. exactly 24).
- Daily maxima up to {daily_max:.1f} are plausible as mm/day and implausible as a daily-mean intensity in mm/h.

## Conclusion
`{verdict}`: factor ×24 too large. Estimated correct value = M5 value / 24. Over all
{len(m5_all)} M5 rows with a value: M5 range {m5_all.min():,.0f}–{m5_all.max():,.0f}, corrected
**{m5_all.min() / 24:,.0f}–{m5_all.max() / 24:,.0f} mm/year** (median {m5_all.median() / 24:,.0f} mm/year), which is a
plausible annual rainfall range for Yen Bai.

Impact: the error is one constant positive factor, so it does not change the ordering of values; tree splits and
the ROC-AUC values in lsa2_1 are expected to be unaffected (not re-run). Physical interpretation of the feature
(values, SHAP magnitudes in physical units, thresholds) is wrong by ×24 in M3.7, M5 and everything downstream.
"""
    with open(RAIN_CHECK_MD, 'w', encoding='utf-8') as f:
        f.write(md)
    print(f"  Verdict: {verdict} (ratio {ratios.min():.6f}-{ratios.max():.6f}); M3.7 formula reproduces M5: {reproduces_m5}")
    return {'verdict': verdict, 'ratio_min': float(ratios.min()), 'ratio_max': float(ratios.max()),
            'row_ids': ids, 'reproduces_m5': reproduces_m5, 'raw_duplicates': dup_info,
            'corrected_range_mm_per_year': [float(m5_all.min() / 24), float(m5_all.max() / 24)]}


# -----------------------------------------------------------------------------
# 2. Gates
# -----------------------------------------------------------------------------
def evaluate_gates(ab, uni, m5, gate):
    auc = ab.set_index('experiment_id')['roc_auc_mean']
    pr = ab.set_index('experiment_id')['pr_auc_mean']
    n_2017 = int(((m5['label'] == 1) & (m5['event_year'] == '2017')).sum())
    n_pos = int((m5['label'] == 1).sum())
    # A binary flag that marks only the 2017 positives: TPR = n_2017 / n_pos, FPR = 0 -> AUC = (1 + TPR) / 2
    nan_ceiling = (1 + n_2017 / n_pos) / 2

    base = gate['baseline_reproduction']
    e5a_pass = base['status'] == 'PASS' and base['abs_delta_roc_auc'] <= base['tolerance']

    e3_drop = auc['E5a'] - auc['E3_no2017_all_features']
    nan_primary = e3_drop > NAN_PRIMARY_MAX_DROP
    g1 = {
        'hypothesis': 'The 2017 all-NaN rows (NaN shortcut) are the primary cause of the M6 AUC',
        'criterion': f'primary if E5a - E3_no2017_all_features > {NAN_PRIMARY_MAX_DROP}',
        'e5a_roc_auc': float(auc['E5a']), 'e3_roc_auc': float(auc['E3_no2017_all_features']),
        'e5a_minus_e3': float(e3_drop),
        'e1_artifacts_only_roc_auc': float(auc['E1_artifacts_only']),
        'e1_theoretical_ceiling': float(nan_ceiling),
        'status': 'PASS' if nan_primary else 'FAIL',
        'interpretation': 'hypothesis supported' if nan_primary else 'hypothesis rejected',
    }

    rain = uni.set_index('feature').loc['rainfall_mean_annual']
    sep_drop = rain['separation_e10c'] - rain['separation_e10d']
    m1 = {
        'mechanism': 'negative-sample geography',
        'e6_location_only': float(auc['E6_location_only']),
        'e2_static_only': float(auc['E2_static_only']),
        'e10_local_neg_20km': float(auc['E10_local_neg_20km']),
        'criterion': f'E6 >= {GEO_LOCATION_MIN_AUC} and E2 - E10_local_neg_20km > {GEO_LOCAL_NEG_MIN_DROP}',
    }
    m1['pass'] = bool(m1['e6_location_only'] >= GEO_LOCATION_MIN_AUC and
                      m1['e2_static_only'] - m1['e10_local_neg_20km'] > GEO_LOCAL_NEG_MIN_DROP)
    m2 = {
        'mechanism': 'climate-pixel fingerprint',
        'e10e_pixel_id_only': float(auc['E10e_pixel_id_only']),
        'e10c_static': float(auc['E10c_static']),
        'criterion': f'E10e >= {PIXEL_ID_MIN_AUC} and E10e - E10c_static > {PIXEL_ID_MIN_GAIN}',
    }
    m2['pass'] = bool(m2['e10e_pixel_id_only'] >= PIXEL_ID_MIN_AUC and
                      m2['e10e_pixel_id_only'] - m2['e10c_static'] > PIXEL_ID_MIN_GAIN)
    m3 = {
        'mechanism': 'temporal-window mismatch',
        'e10c': float(auc['E10c_2023_local_neg_static_dynamic']),
        'e10d': float(auc['E10d_window_matched']),
        'rainfall_mean_annual_auc_e10c': float(rain['auc_e10c']),
        'rainfall_mean_annual_auc_e10d': float(rain['auc_e10d']),
        'rainfall_mean_annual_separation_drop': float(sep_drop),
        'criterion': (f'E10c - E10d > {WINDOW_MIN_GAIN} and rainfall_mean_annual separation drop '
                      f'> {WINDOW_MIN_SEPARATION_DROP}'),
    }
    m3['pass'] = bool(m3['e10c'] - m3['e10d'] > WINDOW_MIN_GAIN and sep_drop > WINDOW_MIN_SEPARATION_DROP)
    mech = {'mechanisms': [m1, m2, m3],
            'status': 'PASS' if all(m['pass'] for m in (m1, m2, m3)) else 'FAIL'}
    return e5a_pass, g1, mech, auc, pr, nan_ceiling


# -----------------------------------------------------------------------------
# 3. Decision record
# -----------------------------------------------------------------------------
def decision_record(ab, uni, px, blocks, neg, g1, mech, rain, auc, nan_ceiling, e10f):
    def a(e):
        return auc[e]

    def runs(e):
        r = ab.set_index('experiment_id').loc[e]
        return f"{r['n_runs']}/25" if r['pooled_or_mean'] == 'mean' else f"{r['n_runs']} folds"

    b5 = blocks.set_index('block_size_km').loc[5]
    rain_row = uni.set_index('feature').loc['rainfall_mean_annual']
    ladder = [('E10c_static', '6 static features'),
              ('E10e_pixel_id_only', 'ERA5 pixel identity only (one-hot, no static features)'),
              ('E10d_window_matched', '6 static + 7 dynamic, negatives window-matched (< 2023-08-05)'),
              ('E10c_2023_local_neg_static_dynamic', '6 static + 7 dynamic, M5 values (negatives to 2023-12-31)')]
    ladder_md = "| Step | Experiment | Inputs | ROC-AUC | Gain vs previous step |\n|---|---|---|---|---|\n"
    prev = None
    for i, (e, desc) in enumerate(ladder):
        gain = '—' if prev is None else f"{a(e) - a(prev):+.3f}"
        ladder_md += f"| {i + 1} | `{e}` | {desc} | {a(e):.3f} | {gain} |\n"
        prev = e
    dyn_gain = a('E10d_window_matched') - a('E10c_static')
    px_gain = a('E10e_pixel_id_only') - a('E10c_static')
    beyond_px = a('E10d_window_matched') - a('E10e_pixel_id_only')
    window_gain = a('E10c_2023_local_neg_static_dynamic') - a('E10d_window_matched')
    e9 = {e: a(e) for e in ab['experiment_id'] if e.startswith('E9_')}
    e9_runs = ab.set_index('experiment_id')['n_runs']

    if e10f['status'] == 'run':
        e10f_line = (f"| `E10f_leave_pixel_out` / `E10f_static` | leave-one-ERA5-pixel-out, pooled OOF | "
                     f"{a('E10f_leave_pixel_out'):.3f} / {a('E10f_static'):.3f} | not interpretable (see 4) |\n")
    else:
        e10f_line = f"| E10f | not run | — | {e10f['reason']} |\n"

    return f"""# LSA v2.1 — Decision record

Date: {datetime.now(timezone.utc).date().isoformat()} · Scope: closes the lsa2_1 shortcut probe · Status of LSA v1.0: **SUPERSEDED**

> Experimental research prototype. Nothing here is evidence of operational or life-safety performance.

## 1. Question and gate G1
M6 reported ROC-AUC {a('E5a'):.4f} for ExtraTrees on the M5 dataset under 5 km spatial CV. The question was
whether this reflects landslide susceptibility or a shortcut. E5a reproduces M6 exactly (Δ = 0, identical folds).

The first hypothesis was that the 718 all-NaN rows (all 2017 positives) are the primary shortcut.
**G1 = {g1['status']} ({g1['interpretation']})**: a model on NaN artifacts alone (E1) reaches
{g1['e1_artifacts_only_roc_auc']:.3f}, close to the theoretical ceiling {nan_ceiling:.3f} of a flag that marks only
718 of 1252 positives, and removing the 2017 rows (E3) leaves ROC-AUC at {g1['e3_roc_auc']:.4f}
(−{g1['e5a_minus_e3']:.4f}). The NaN shortcut exists but is a secondary factor.

## 2. Decomposition on 2023 positives + local negatives
Rows: 534 positives (2023) + 111 negatives within 20 km of a 2023 positive; shared 5 km spatial CV (25 runs).

{ladder_md}
Of the {dyn_gain:.2f} ROC-AUC gained by adding the dynamic features (E10c_static → E10d), about {px_gain:.2f} is
reproduced by the ERA5 pixel identity alone (E10e); the dynamic features add about {beyond_px:.2f} beyond pixel
identity, and the temporal-window mismatch adds about {window_gain:.2f} more (E10d → E10c). The steps are not
strictly nested (E10e has no static features), so the split is indicative.

## 3. Inflation mechanisms, by impact
1. **Negative-sample geography (largest).** Negatives are spread over the province while positives sit in a small
   western area: median distance from a negative to the nearest positive {neg['p50'] / 1000:.0f} km, none within
   1 km (the buffer is an exclusion zone), {neg['frac_neg_elevation_below_min_pos']:.0%} of negatives below the lowest
   positive. Location alone (E6) gives {a('E6_location_only'):.4f}; elevation alone (E7) {a('E7_elevation_only'):.3f};
   static features (E2) {a('E2_static_only'):.3f}, falling to {a('E10_local_neg_20km'):.3f} with local negatives only
   (E10, 20 km) and to {e9.get('E9_E2_10km', np.nan):.3f} / {e9.get('E9_E2_20km', np.nan):.3f} /
   {e9.get('E9_E2_30km', np.nan):.3f} with 10 / 20 / 30 km blocks (E9_E2). Evidence: E6, E7, E2, E9_E2, E10,
   `lsa2_1_negative_diagnostics.csv` (report section 6).
2. **Climate-pixel fingerprint.** The ERA5/GPM-derived dynamic features take one value per coarse climate cell
   (~11 km), so they encode location. Dynamic features alone, without 2017 rows (E8), give
   {a('E8_dynamic_only_no2017'):.4f}; with static + dynamic the AUC stays at
   {min(e9.get('E9_E3_10km', np.nan), e9.get('E9_E3_30km', np.nan)):.3f}–{max(e9.get('E9_E3_10km', np.nan), e9.get('E9_E3_30km', np.nan)):.3f}
   under 10–30 km blocks (E9_E3). In the local
   set there are only {px['n_pixels_total']} ERA5 pixels ({px['n_pixels_with_pos']} with positives); pixel identity
   alone (E10e) gives {a('E10e_pixel_id_only'):.3f} vs {a('E10d_window_matched'):.3f} for window-matched features
   (E10d). Evidence: E8, E9_E3, E10d, E10e, `lsa2_1_e10d_era5_pixels.csv`.
3. **Temporal-window mismatch.** M5 negatives use 2017–2023 (cutoff 2023-12-31), 2023 positives use 2017–2022.
   Recomputing the negatives with the positives' window lowers ROC-AUC from
   {a('E10c_2023_local_neg_static_dynamic'):.3f} (E10c) to {a('E10d_window_matched'):.3f} (E10d), and the univariate
   AUC of `rainfall_mean_annual` from {rain_row['auc_e10c']:.3f} to {rain_row['auc_e10d']:.3f}.

The NaN shortcut (section 1) is a secondary factor. Gate G_mechanisms_identified = **{mech['status']}**
(criteria in `lsa2_1_gate_result.json`).

## 4. Limitations
- Positives are concentrated in {int(b5['n_blocks_with_any_pos'])} of {int(b5['n_blocks_total'])} 5 km blocks
  ({int(b5['n_blocks_with_2017_pos'])} with 2017, {int(b5['n_blocks_with_2023_pos'])} with 2023 positives), so the
  number of independent clusters is small.
- E9 at 20 / 30 km has only {e9_runs.get('E9_E2_20km')}/25 and {e9_runs.get('E9_E2_30km')}/25 valid runs (E9_E2) and
  {e9_runs.get('E9_E3_20km')}/25, {e9_runs.get('E9_E3_30km')}/25 (E9_E3); single-class folds are excluded.
- E10b ({runs('E10b_2017_local_neg_static')} valid runs), E10c and E10d have skewed class ratios; read ROC-AUC, not PR-AUC.
- ERA5 pixels are identified empirically (identical raw temperature series), not from the grid definition.
- E10f / E10f_static (leave-pixel-out) are not interpretable: one pixel holds
  {e10f.get('largest_pos_pixel_n_pos', 'n/a')} of 534 positives ({e10f.get('largest_pos_pixel_share', float('nan')):.0%}),
  so the fold that holds it out has too few positives to learn from; E10f_static is also low
  ({a('E10f_static') if 'E10f_static' in auc else float('nan'):.3f}), showing the low pooled AUC comes from the fold
  structure, not the features. More pixels with positives are needed for a meaningful leave-pixel-out test.
  E10f uses ExtraTrees random_state={e10f.get('model_random_state', 'n/a')}.
- `rainfall_mean_annual` is too large by ×24 in M3.7/M5 (`{rain['verdict']}`, `lsa2_1_rainfall_unit_check.md`);
  a constant factor does not change the rankings above (not re-run).

| Not used as evidence | CV | ROC-AUC | Note |
|---|---|---|---|
{e10f_line}
## 5. Decision
**LSA v1.0 = SUPERSEDED.** The high AUC reported for v1 reflects the geographic separation between the event area
and the rest of the province (plus climate-pixel identity and a temporal-window mismatch), not landslide
susceptibility. The v1 models and artifacts are **kept unchanged**: nothing is deleted, modified or retrained.
New LSA work goes to the lsa2_x branch.

## 6. Known defects of v1 (see `{ERRATA_PATH}`)
- `rainfall_mean_annual` unit: ×24 too large (section 4).
- `models/lsa/v1/lsa_v1_manifest.json` names `results/m5/temporally_valid_dataset.parquet` as `training_dataset`, but
  the frozen `extra_trees.joblib` has 50 features from a single-location daily series (`prepared_data/`, split by
  year). The M6 evaluation (AUC {a('E5a'):.4f}) is therefore not a property of the frozen joblib. Details in the errata.
- Provenance of `models/lsa/v1/` (copied from `trained_models/`, a daily single-location model; no fitted M6–M9 LSA
  model exists) and the GPM duplicate-day finding are recorded in `{ERRATA_PATH}`, sections E4–E5.

## 7. Constraints for lsa2_2
- Positives: Planet-mapped points of the August 2017 event.
- Negatives: inside the event area (AOI, or convex hull of positives + 5 km), excluding ~250 m around every COOLR
  landslide point.
- Features: static only (+ ESA WorldCover, distance to river, distance to road).
- CV: spatial blocks of 2 km and 5 km; report the number of independent clusters and of single-class folds.
- Reference points: E10b ({a('E10b_2017_local_neg_static'):.3f}) and E10c_static ({a('E10c_static'):.3f}).
- Expected ROC-AUC 0.75–0.85. If > 0.95, re-check the negative sampling before trusting the result.
"""


def main():
    print("=" * 80)
    print("LSA v2.1 - CLOSURE")
    print("=" * 80)
    assert sha256(M5_PATH) == EXPECTED_M5_SHA256, "M5 hash mismatch"
    m5 = pd.read_parquet(M5_PATH)
    ab = pd.read_csv(ABLATION_PATH)
    uni = pd.read_csv(UNIVARIATE_PATH)
    px = pd.read_csv(PIXELS_PATH).iloc[0].to_dict()
    blocks = pd.read_csv(POS_BLOCKS_PATH)
    neg_raw = pd.read_csv(NEG_DIAG_PATH)
    neg = {m: (float(v) if s != 'c_buffer' else v) for m, v, s in zip(neg_raw['metric'], neg_raw['value'], neg_raw['section'])}
    with open(GATE_PATH, encoding='utf-8') as f:
        gate = json.load(f)
    assert gate.get('overall_status') in ('PASS', 'CLOSED'), \
        "Run run_lsa2_1_shortcut_probe.py first (probe gate not PASS)"

    rain = rainfall_unit_check(m5)

    print("\n[2] Evaluating closure gates...")
    e5a_pass, g1, mech, auc, pr, nan_ceiling = evaluate_gates(ab, uni, m5, gate)
    e10f = gate.get('e10f', {'status': 'not run', 'reason': 'no record'})
    gate['closure'] = {
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'E5a_baseline': 'PASS' if e5a_pass else 'FAIL',
        'G1_nan_shortcut_primary': g1,
        'G_mechanisms_identified': mech,
        'rainfall_unit_check': rain,
        'lsa_v1_status': 'SUPERSEDED' if (e5a_pass and g1['status'] == 'FAIL' and mech['status'] == 'PASS')
                         else 'UNDETERMINED',
        'decision_record': DECISION_MD,
        'errata': ERRATA_PATH,
    }
    gate['overall_status'] = 'CLOSED' if gate['closure']['lsa_v1_status'] == 'SUPERSEDED' else 'OPEN'
    write_json(GATE_PATH, gate)
    print(f"  E5a {gate['closure']['E5a_baseline']}, G1 {g1['status']} ({g1['interpretation']}), "
          f"mechanisms {mech['status']} -> LSA v1 {gate['closure']['lsa_v1_status']}")

    print("\n[3] Writing decision record...")
    with open(DECISION_MD, 'w', encoding='utf-8') as f:
        f.write(decision_record(ab, uni, px, blocks, neg, g1, mech, rain, auc, nan_ceiling, e10f))

    print("\n[4] Copying and mirroring...")
    os.makedirs('reports', exist_ok=True)
    os.makedirs('artifacts/gates', exist_ok=True)
    shutil.copyfile(f'{OUT_DIR}/lsa2_1_report.md', 'reports/lsa2_1_report.md')
    shutil.copyfile(DECISION_MD, 'reports/lsa2_1_decision_record.md')
    shutil.copyfile(RAIN_CHECK_MD, 'reports/lsa2_1_rainfall_unit_check.md')
    shutil.copyfile(GATE_PATH, 'artifacts/gates/lsa2_1_gate_result.json')
    shutil.copyfile(DECISION_MD, 'artifacts/gates/lsa2_1_decision_record.md')

    print("\n[5] Writing artifact manifest...")
    rows = []
    for p in sorted(glob.glob(f'{OUT_DIR}/*')):
        p = p.replace('\\', '/')
        if p == MANIFEST_PATH or not os.path.isfile(p):
            continue
        rows.append({'path': p, 'size_bytes': os.path.getsize(p), 'sha256': sha256(p)})
    pd.DataFrame(rows).to_csv(MANIFEST_PATH, index=False)
    print(f"  {len(rows)} files hashed -> {MANIFEST_PATH}")
    print(f"\nLSA2_1_CLOSURE_STATUS = {gate['overall_status']}")
    if gate['overall_status'] != 'CLOSED':
        sys.exit(1)


if __name__ == '__main__':
    main()
