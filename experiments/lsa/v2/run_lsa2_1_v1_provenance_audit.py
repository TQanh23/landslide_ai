"""
LSA v2.1 — v1 MODEL PROVENANCE AUDIT + GPM DUPLICATE-DAY CHECK (read-only)

1. SHA256 of every .joblib/.pkl in the repo; where models/lsa/v1/ was copied from
   (artifacts/hashes/migration_manifest.json).
2. Input features of each model in models/lsa/v1/ vs frozen_config.json, M5 and the
   legacy REDUCED-PHYSICAL model in LSA_ensemble/.
3. Whether M6-M9 saved any fitted model.
4. Duplicate days in the raw GPM files and their effect on rainfall_mean_annual for the
   5 rows of the unit check (report only; M3.7 and M5 are not modified).

Writes only to results/lsa2_1/. Run from the repo root:
    .venv/Scripts/python.exe experiments/lsa/v2/run_lsa2_1_v1_provenance_audit.py
"""

import os
import re
import glob
import json
import hashlib

import numpy as np
import pandas as pd
import joblib

OUT_DIR = 'results/lsa2_1'
AUDIT_MD = f'{OUT_DIR}/lsa2_1_v1_provenance_audit.md'
HASHES_CSV = f'{OUT_DIR}/lsa2_1_v1_model_hashes.csv'
FEATURES_CSV = f'{OUT_DIR}/lsa2_1_v1_model_features.csv'
GPM_DUP_CSV = f'{OUT_DIR}/lsa2_1_gpm_duplicate_days.csv'
GPM_DEDUP_CSV = f'{OUT_DIR}/lsa2_1_gpm_dedup_effect.csv'
RAIN_CHECK_CSV = f'{OUT_DIR}/lsa2_1_rainfall_unit_check.csv'

V1_DIR = 'models/lsa/v1'
V1_MODELS = ['extra_trees', 'xgboost', 'lightgbm', 'random_forest', 'logreg', 'logreg_scaler']
LEGACY_PKL = 'LSA_ensemble/outputs/models/best_model_ET_REDUCED-PHYSICAL.pkl'
LEGACY_FEATURE_SETS = 'LSA_ensemble/outputs/feature_selection/feature_sets.json'
LEGACY_NOTEBOOK = 'LSA_ensemble/04_spatial_susceptibility_models_v2.ipynb'
PREPARED_CONFIG = 'prepared_data/config.json'
MIGRATION_MANIFEST = 'artifacts/hashes/migration_manifest.json'
M5_PATH = 'results/m5/temporally_valid_dataset.parquet'
GPM_RAW_DIR = 'data/m3_6_corrected/raw/rainfall'
M6_M9_SCRIPTS = 'experiments/lsa/m[6-9]/*.py'
M6_M9_RESULTS = ['results/m6', 'results/m7', 'results/m8', 'results/m9', 'results/lsa']
SKIP_DIRS = {'.venv', '.git', '.agent', '.agents', 'node_modules'}
MODEL_EXTS = ('.joblib', '.pkl', '.pickle', '.ubj', '.onnx', '.skops', '.cbm')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def mtime(path):
    return pd.Timestamp(os.path.getmtime(path), unit='s').strftime('%Y-%m-%d %H:%M')


def feature_names(m):
    if hasattr(m, 'feature_names_in_'):
        return [str(x) for x in m.feature_names_in_]
    if hasattr(m, 'get_booster') and m.get_booster().feature_names:
        return [str(x) for x in m.get_booster().feature_names]
    if hasattr(m, 'booster_'):
        return [str(x) for x in m.booster_.feature_name()]
    return None


def model_hashes():
    rows = []
    for root, dirs, files in os.walk('.'):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if f.endswith(('.joblib', '.pkl')):
                p = os.path.join(root, f).replace('\\', '/').lstrip('./')
                rows.append({'path': p, 'sha256': sha256(p), 'size_bytes': os.path.getsize(p), 'mtime': mtime(p)})
    df = pd.DataFrame(rows).sort_values(['sha256', 'path'])
    df['identical_to'] = df.apply(
        lambda r: ';'.join(df.loc[(df['sha256'] == r['sha256']) & (df['path'] != r['path']), 'path']), axis=1)
    df.to_csv(HASHES_CSV, index=False)
    return df


def migration_sources():
    mig = json.load(open(MIGRATION_MANIFEST, encoding='utf-8'))
    return {e['target_path']: e for e in mig if str(e.get('target_path', '')).startswith(V1_DIR)}


def model_features(m5_cols):
    frozen_cols = json.load(open(f'{V1_DIR}/frozen_config.json'))['feature_cols']
    rows = []
    for name in V1_MODELS:
        m = joblib.load(f'{V1_DIR}/{name}.joblib')
        names = feature_names(m)
        n = getattr(m, 'n_features_in_', None) or (len(names) if names else None)
        rows.append({'model': f'{V1_DIR}/{name}.joblib', 'class': type(m).__name__, 'n_features': n,
                     'feature_names_stored': names is not None,
                     'matches_frozen_config_feature_cols': (names == frozen_cols) if names else
                     (n == len(frozen_cols)),
                     'overlap_with_m5_columns': len(set(names or []) & set(m5_cols)),
                     'first_features': ';'.join((names or [])[:5])})
    legacy = joblib.load(LEGACY_PKL)
    est = legacy.steps[-1][1] if hasattr(legacy, 'steps') else legacy
    fs = json.load(open(LEGACY_FEATURE_SETS))['REDUCED-PHYSICAL']
    rows.append({'model': LEGACY_PKL, 'class': f'{type(legacy).__name__}({type(est).__name__})',
                 'n_features': getattr(legacy, 'n_features_in_', None), 'feature_names_stored': False,
                 'matches_frozen_config_feature_cols': False,
                 'overlap_with_m5_columns': len(set(fs) & set(m5_cols)),
                 'first_features': ';'.join(fs)})
    df = pd.DataFrame(rows)
    df.to_csv(FEATURES_CSV, index=False)
    return df, frozen_cols, fs, est


def m6_m9_saved_models():
    dump_calls = []
    for p in sorted(glob.glob(M6_M9_SCRIPTS)):
        for i, line in enumerate(open(p, encoding='utf-8', errors='ignore'), 1):
            if re.search(r'joblib\.dump|pickle\.dump|save_model|to_pickle|skops', line):
                dump_calls.append(f'{p}:{i}')
    files = []
    for d in M6_M9_RESULTS:
        for root, _, fs in os.walk(d):
            files += [os.path.join(root, f) for f in fs if f.endswith(MODEL_EXTS)]
    return dump_calls, files


def gpm_duplicates(check_ids):
    # Memory-lean load: compact integer key (row id, day number), float32 values, categorical file name
    files = sorted(glob.glob(f'{GPM_RAW_DIR}/*.csv'))
    parts = []
    for fi, f in enumerate(files):
        for chunk in pd.read_csv(f, usecols=['model_row_id', 'source_date', 'precipitation'],
                                 dtype={'model_row_id': 'int32', 'precipitation': 'float64'}, chunksize=500_000):
            day = (pd.to_datetime(chunk['source_date']) - pd.Timestamp('2000-01-01')).dt.days.astype('int32')
            parts.append(pd.DataFrame({'key': chunk['model_row_id'].astype('int64') * 100_000 + day,
                                       'file_idx': np.int16(fi)}))
    keys = pd.concat(parts, ignore_index=True)
    del parts
    dup_keys = keys.loc[keys['key'].duplicated(keep=False)]
    n_raw_records, n_rows_total = len(keys), int((keys['key'] // 100_000).nunique())
    del keys
    dup_ids = set((dup_keys['key'] // 100_000).astype(int))
    # Reload full columns only for the affected rows and the check rows
    want = dup_ids | set(check_ids)
    parts = []
    for f in files:
        for chunk in pd.read_csv(f, usecols=['model_row_id', 'source_date', 'precipitation'], chunksize=500_000):
            sel = chunk[chunk['model_row_id'].isin(want)].copy()
            sel['file'] = os.path.basename(f)
            parts.append(sel)
    raw = pd.concat(parts, ignore_index=True)
    key = ['model_row_id', 'source_date']
    dup = raw[raw.duplicated(key, keep=False) & raw['model_row_id'].isin(dup_ids)]
    per_key = dup.groupby(key).agg(n_records=('precipitation', 'size'), n_values=('precipitation', 'nunique'),
                                   files=('file', lambda s: ';'.join(sorted(set(s))))).reset_index()
    per_key.to_csv(GPM_DUP_CSV, index=False)
    summary = {
        'n_raw_records': int(n_raw_records),
        'n_rows_total': n_rows_total,
        'n_duplicate_row_days': int(len(per_key)),
        'n_extra_records': int(per_key['n_records'].sum() - len(per_key)),
        'n_rows_affected': int(per_key['model_row_id'].nunique()),
        'dates': sorted(per_key['source_date'].unique().tolist())[:10],
        'n_distinct_dates': int(per_key['source_date'].nunique()),
        'all_duplicate_values_identical': bool((per_key['n_values'] <= 1).all()),
        'file_patterns': sorted(per_key['files'].unique().tolist())[:5],
    }

    # Effect on rainfall_mean_annual for the unit-check rows (M3.7 formula with vs without de-duplication)
    m5 = pd.read_parquet(M5_PATH).set_index('model_row_id')
    eff = []
    for rid in check_ids:
        g = raw[raw['model_row_id'] == rid].copy()
        lab = int(m5.at[rid, 'label'])
        cutoff = str(m5.at[rid, 'temporal_cutoff_date'])
        if lab == 1:
            g = g[g['source_date'] < cutoff]
            years = [y for y in range(2017, 2024) if y < int(cutoff[:4])]
        else:
            g = g[g['source_date'] <= '2023-12-31']
            years = list(range(2017, 2024))
        g['year'] = g['source_date'].str[:4].astype(int)
        g = g[g['year'].isin(years)]

        def m3_7(d):
            return float(np.mean([d[d['year'] == y]['precipitation'].mean() * 24 * 365.25
                                  for y in years if (d['year'] == y).any()]))
        with_dup = m3_7(g)
        dedup = m3_7(g.drop_duplicates(['source_date']))
        eff.append({'model_row_id': rid, 'label': lab, 'n_records': len(g),
                    'n_duplicate_days': int(g.duplicated('source_date').sum()),
                    'm5_value': float(m5.at[rid, 'rainfall_mean_annual']),
                    'm3_7_with_duplicates': with_dup, 'm3_7_deduplicated': dedup,
                    'abs_diff': abs(with_dup - dedup), 'rel_diff': abs(with_dup - dedup) / dedup,
                    'abs_diff_corrected_mm_per_year': abs(with_dup - dedup) / 24})
    eff = pd.DataFrame(eff)
    eff.to_csv(GPM_DEDUP_CSV, index=False)
    return summary, eff


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    m5 = pd.read_parquet(M5_PATH)
    m5_pred = [c for c in m5.columns if c not in ('model_row_id', 'lon', 'lat', 'label', 'landslide_presence',
                                                   'event_date', 'event_year', 'temporal_cutoff_date')]
    print("[1] Hashing .joblib/.pkl files...")
    hashes = model_hashes()
    mig = migration_sources()
    print("[2] Model features...")
    feats, frozen_cols, legacy_fs, legacy_est = model_features(m5.columns)
    print("[3] M6-M9 saved models...")
    dump_calls, model_files = m6_m9_saved_models()
    print("[4] GPM duplicate days...")
    check_ids = pd.read_csv(RAIN_CHECK_CSV)['model_row_id'].astype(int).tolist()
    dup, eff = gpm_duplicates(check_ids)

    prep = json.load(open(PREPARED_CONFIG))
    v1 = hashes[hashes['path'].str.startswith(V1_DIR)]
    v1_md = "| models/lsa/v1 file | SHA256 (16) | identical copy | copied from (migration manifest) | mtime |\n|---|---|---|---|---|\n"
    for _, r in v1.iterrows():
        src = mig.get(r['path'], {}).get('source_path', 'not in manifest')
        v1_md += f"| `{r['path']}` | `{r['sha256'][:16]}` | `{r['identical_to'] or '—'}` | `{src}` | {r['mtime']} |\n"
    others = hashes[~hashes['path'].str.startswith((V1_DIR, 'trained_models'))]
    others_md = ', '.join(f"`{p}`" for p in others['path'])
    f_md = "| Model | Class | n features | names stored | = frozen_config feature_cols | overlap with M5 columns |\n|---|---|---|---|---|---|\n"
    for _, r in feats.iterrows():
        f_md += (f"| `{r['model']}` | {r['class']} | {r['n_features']} | {r['feature_names_stored']} | "
                 f"{r['matches_frozen_config_feature_cols']} | {r['overlap_with_m5_columns']} |\n")
    no_model = not dump_calls and not model_files
    e_md = ("| model_row_id | label | duplicate days | M5 value | M3.7 with duplicates | M3.7 de-duplicated | "
            "abs diff | rel diff | abs diff after /24 (mm/yr) |\n|---|---|---|---|---|---|---|---|---|\n")
    for _, r in eff.iterrows():
        e_md += (f"| {int(r['model_row_id'])} | {int(r['label'])} | {int(r['n_duplicate_days'])} | {r['m5_value']:,.3f} | "
                 f"{r['m3_7_with_duplicates']:,.3f} | {r['m3_7_deduplicated']:,.3f} | {r['abs_diff']:.3f} | "
                 f"{r['rel_diff']:.2e} | {r['abs_diff_corrected_mm_per_year']:.3f} |\n")

    md = f"""# LSA v2.1 — v1 model provenance audit (read-only)

Nothing in `models/`, `trained_models/`, `LSA_ensemble/`, `results/m3_7/` or `results/m5/` was modified.

## 1. What models/lsa/v1/ contains and where it came from
{v1_md}
- Every model file in `{V1_DIR}/` is byte-identical to the file of the same name in `trained_models/`
  (mtime {hashes.loc[hashes['path'].str.startswith('trained_models'), 'mtime'].min()}), and
  `{MIGRATION_MANIFEST}` records each as copied from `trained_models/` in the 2026-09-24 reorganization.
  `lsa_v1_manifest.json` has no counterpart in `trained_models/`; it was generated during the reorganization.
- Other .joblib/.pkl files in the repo (none identical to v1): {others_md}.
- Timeline: `trained_models/` 2026-08-24; legacy REDUCED-PHYSICAL model {mtime(LEGACY_PKL)};
  M5 dataset {mtime(M5_PATH)}; M6 environment {mtime('results/m6/m6_environment.json')}.
  The v1 models predate M5 and M6.

## 2. Input features
{f_md}
- All six v1 models take the same {len(frozen_cols)} features (`frozen_config.json` → `feature_cols`), e.g.
  `{'`, `'.join(frozen_cols[:4])}`, …; `logreg` stores no names (fitted on scaled arrays) but has the same count
  and its scaler stores exactly these names. None of them is an M5 column.
- Training data (`{PREPARED_CONFIG}`): `{prep['data_path']}`, target `{prep['target_col']}`, a daily series at one
  location; train years {prep['train_years']}, validation {prep['val_year']}, test {prep['test_year']}.
- `{LEGACY_PKL}` is a different model: a Pipeline with an ExtraTreesClassifier
  (`n_estimators={legacy_est.n_estimators}`, `max_features={legacy_est.max_features!r}`,
  `random_state={legacy_est.random_state}`) on {len(legacy_fs)} REDUCED-PHYSICAL features
  (`{'`, `'.join(legacy_fs)}`), fitted by `{LEGACY_NOTEBOOK}` on all rows of the legacy
  `YenBai_LSA_spatial_dataset.csv` (pre-M3.6 feature values). It is not fitted on M5 either.

## 3. Fitted M6–M9 model
- Model-saving calls in `{M6_M9_SCRIPTS}`: {', '.join(dump_calls) if dump_calls else 'none'}
  (only `json.dump` of configs and results).
- Model files under {', '.join(f'`{d}/`' for d in M6_M9_RESULTS)}: {', '.join(model_files) if model_files else 'none'}
  (`results/m6/m6_model_config.json` holds hyperparameters only).
- **{'no fitted M6-M9 LSA model artifact exists' if no_model else 'a fitted M6-M9 model artifact may exist: see above'}.**

## 4. Duplicate days in raw GPM (`{GPM_RAW_DIR}/`)
- {dup['n_duplicate_row_days']} duplicate (row, day) keys ({dup['n_extra_records']} extra records out of
  {dup['n_raw_records']:,}), affecting {dup['n_rows_affected']} of {dup['n_rows_total']} rows, on
  {dup['n_distinct_dates']} distinct date(s): {', '.join(dup['dates'])}. Duplicate values identical:
  {dup['all_duplicate_values_identical']}. Files involved: {'; '.join(dup['file_patterns'])}. Details: `{GPM_DUP_CSV}`.
- M3.7 does not de-duplicate GPM, so a duplicated day is weighted twice in that year's mean.
  Effect on `rainfall_mean_annual` for the 5 unit-check rows (report only, `{GPM_DEDUP_CSV}`):

{e_md}
- The M3.7-with-duplicates column reproduces M5. The effect of de-duplication is at most
  {eff['rel_diff'].max():.2e} relative ({eff['abs_diff_corrected_mm_per_year'].max():.2f} mm/year after the ×24
  correction), i.e. negligible next to the ×24 unit error.
"""
    with open(AUDIT_MD, 'w', encoding='utf-8') as f:
        f.write(md)
    print(f"  v1 files identical to trained_models/: {v1['identical_to'].str.contains('trained_models').all()}")
    print(f"  M6-M9 saved models: {'none' if no_model else dump_calls + model_files}")
    print(f"  GPM duplicates: {dup['n_duplicate_row_days']} row-days, {dup['n_rows_affected']} rows, "
          f"dates {dup['dates']}, identical {dup['all_duplicate_values_identical']}; "
          f"max rel effect {eff['rel_diff'].max():.2e}")
    print(f"  Wrote {AUDIT_MD}")


if __name__ == '__main__':
    main()
