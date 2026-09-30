"""lsa2_4 POST-HOC diagnostics (not pre-registered): feature-subset baselines and out-of-event CI sensitivity.

Run from the repo root after run_lsa2_4_evaluation.py:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_4/run_lsa2_4_posthoc.py

Plan (committed before running): artifacts/decisions/lsa2_4_posthoc_plan.md (97cbbc4).
Nothing here changes Gate A or any part 1 result. Also mirrors part 1 and post-hoc outputs to
artifacts/results/lsa2_4/.
"""
import importlib.util
import json
import shutil
import warnings
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from sklearn.compose import ColumnTransformer
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder

_spec = importlib.util.spec_from_file_location('ev', Path(__file__).with_name('run_lsa2_4_evaluation.py'))
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)

P = 'lsa2_4_posthoc_'
OUT_DIR = ev.OUT_DIR
MIRROR_DIR = Path('artifacts/results/lsa2_4')
BLOCK_LABEL, BLOCK_M, RATIO = 'primary_13km', 13000, '1:1'
TOL = 0.03
PART1_MIRROR = ['lsa2_4_part1_report.md', 'lsa2_4_cv_summary.csv', 'lsa2_4_out_of_event.csv',
                'lsa2_4_experiment_config.json', 'lsa2_4_environment.json', 'lsa2_4_artifact_manifest.csv']


def feature_sets(full):
    return {'full': list(full), 'lonlat_only': ['x', 'y'], 'elevation_only': ['elevation'],
            'all_minus_elevation': [f for f in full if f != 'elevation']}


def make_et(seed, features, categories):
    """Locked ExtraTrees; S2 one-hot inside the pipeline only when land cover is in the set."""
    if ev.CAT not in features:
        return ev.make_locked_extra_trees(seed)
    return ev.make_pipeline('ExtraTrees', seed, features, categories)


def check_xy(df):
    t = Transformer.from_crs('EPSG:4326', 'EPSG:32648', always_xy=True)
    x, y = t.transform(df['lon'].to_numpy(), df['lat'].to_numpy())
    dx, dy = np.abs(x - df['x'].to_numpy()).max(), np.abs(y - df['y'].to_numpy()).max()
    assert dx < 1.0 and dy < 1.0, f'x/y are not EPSG:32648 of lon/lat (max diff {dx:.2f}, {dy:.2f} m)'
    return float(max(dx, dy))


def run_baselines(data):
    rows, xy_check = [], {}
    for e in ev.EVENTS:
        d = data[e]
        df = ev.subset(d['df'], RATIO)
        xy_check[e] = check_xy(df)
        groups = ev.assign_spatial_blocks(df, lon_col='lon', lat_col='lat', block_size_m=BLOCK_M).to_numpy()
        y = df['label'].to_numpy()
        folds = ev.make_spatial_folds(y, groups, seeds=ev.SPATIAL_CV_SEEDS, n_splits=ev.N_SPLITS)
        for name, feats in feature_sets(d['features']).items():
            print(f'baseline {e} {name}', flush=True)
            X = df[feats]
            for seed in ev.SPATIAL_CV_SEEDS:
                for k in range(ev.N_SPLITS):
                    tr, va = folds[(seed, k)]
                    rec = {'event': e, 'feature_set': name, 'features': ';'.join(feats), 'seed': seed, 'fold': k,
                           'n_val': len(va), 'n_pos_val': int(y[va].sum())}
                    if len(np.unique(y[va])) < 2 or len(np.unique(y[tr])) < 2:
                        rows.append(rec | {'status': 'SINGLE_CLASS_EXCLUDED', 'roc_auc': np.nan, 'pr_auc': np.nan})
                        continue
                    m = make_et(seed, feats, d['categories'])
                    m.fit(X.iloc[tr], y[tr])
                    p = m.predict_proba(X.iloc[va])[:, 1]
                    rows.append(rec | {'status': 'VALID', 'roc_auc': float(roc_auc_score(y[va], p)),
                                       'pr_auc': float(average_precision_score(y[va], p))})
    runs = pd.DataFrame(rows)

    # full model must reproduce part 1 exactly
    p1 = pd.read_csv(OUT_DIR / 'lsa2_4_cv_runs.csv')
    p1 = p1[(p1['block'] == BLOCK_LABEL) & (p1['ratio'] == RATIO) & (p1['model'] == 'ExtraTrees')]
    full = runs[runs['feature_set'] == 'full']
    chk = full.merge(p1[['event', 'seed', 'fold', 'roc_auc', 'pr_auc']], on=['event', 'seed', 'fold'],
                     suffixes=('', '_part1'))
    assert len(chk) == len(full) == 50, 'full-model reference does not align with part 1'
    max_dev = float(np.nanmax(np.abs(chk[['roc_auc', 'pr_auc']].to_numpy() -
                                     chk[['roc_auc_part1', 'pr_auc_part1']].to_numpy())))
    if max_dev > 1e-12:
        raise SystemExit(f'STOP: full model does not reproduce part 1 (max |diff| {max_dev})')

    # summary + paired differences vs full (same seed x fold)
    ref = full.set_index(['event', 'seed', 'fold'])[['roc_auc', 'pr_auc']]
    summ = []
    for (e, name), g in runs.groupby(['event', 'feature_set'], sort=False):
        v = g[g['status'] == 'VALID']
        paired = v.set_index(['event', 'seed', 'fold'])[['roc_auc', 'pr_auc']].join(ref, rsuffix='_full').dropna()
        rec = {'event': e, 'feature_set': name, 'n_valid_runs': len(v),
               'n_single_class_folds': int((g['status'] != 'VALID').sum())}
        for m in ['roc_auc', 'pr_auc']:
            diff = paired[m] - paired[f'{m}_full']
            rec |= {f'{m}_mean': v[m].mean(), f'{m}_sd': v[m].std(ddof=1),
                    f'{m}_paired_diff_mean': diff.mean(), f'{m}_paired_diff_sd': diff.std(ddof=1),
                    f'{m}_n_pairs': len(diff)}
        summ.append(rec)
    summ = pd.DataFrame(summ)
    full_mean = summ[summ['feature_set'] == 'full'].set_index('event')['roc_auc_mean']
    summ['delta_vs_full_roc_auc'] = summ['roc_auc_mean'] - summ['event'].map(full_mean)
    summ['within_0.03_of_full'] = summ['delta_vs_full_roc_auc'].abs() <= TOL
    return runs, summ, {'xy_max_abs_diff_m': xy_check, 'full_reproduces_part1_max_abs_diff': max_dev}


def rules(summ):
    out = {}
    for e in ev.EVENTS:
        s = summ[summ['event'] == e].set_index('feature_set')
        ll, el = s.loc['lonlat_only'], s.loc['elevation_only']
        r = []
        if ll['within_0.03_of_full']:
            r.append('R1: lonlat_only within 0.03 of full -> geography still dominates (main RQ2 caveat)')
        if el['within_0.03_of_full']:
            r.append('R2: elevation_only within 0.03 of full -> other features add little')
        if not r:
            r.append('R3: neither within 0.03 -> gaps reported as contribution beyond location / elevation')
        out[e] = {'rules_triggered': r, 'gap_full_minus_lonlat': float(-ll['delta_vs_full_roc_auc']),
                  'gap_full_minus_elevation': float(-el['delta_vs_full_roc_auc'])}
    return out


def ooe_ci_sensitivity(data):
    p1 = pd.read_csv(OUT_DIR / 'lsa2_4_out_of_event.csv')
    rows = []
    for tr_ev, te_ev in [(ev.SELECTED, ev.REPLICATION), (ev.REPLICATION, ev.SELECTED)]:
        tr, te = ev.subset(data[tr_ev]['df'], '1:1'), ev.subset(data[te_ev]['df'], '1:1')
        feats, cats = data[tr_ev]['features'], data[tr_ev]['categories']
        y_te = te['label'].to_numpy()
        blocks = ev.assign_spatial_blocks(te, lon_col='lon', lat_col='lat', block_size_m=BLOCK_M).to_numpy()
        ub = np.unique(blocks)
        idx = {b: np.flatnonzero(blocks == b) for b in ub}
        rng = np.random.default_rng(ev.BOOT_SEED)
        draws = [np.concatenate([idx[b] for b in rng.choice(ub, size=len(ub), replace=True)])
                 for _ in range(ev.BOOT_REPS)]
        for model in ev.MODELS:
            print(f'ooe 13 km {tr_ev} -> {te_ev} {model}', flush=True)
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', ConvergenceWarning)
                proba, _ = ev.fit_predict(model, ev.BOOT_SEED, feats, cats, tr[feats], tr['label'].to_numpy(), te[feats])
            ref = p1[(p1['train_event'] == tr_ev) & (p1['model'] == model)].iloc[0]
            roc, pr = roc_auc_score(y_te, proba), average_precision_score(y_te, proba)
            if abs(roc - ref['roc_auc']) > 1e-12 or abs(pr - ref['pr_auc']) > 1e-12:
                raise SystemExit(f'STOP: out-of-event point AUC differs from part 1 ({tr_ev} {model})')
            b_roc, b_pr, skip = [], [], 0
            for ix in draws:
                if len(np.unique(y_te[ix])) < 2:
                    skip += 1
                    continue
                b_roc.append(roc_auc_score(y_te[ix], proba[ix]))
                b_pr.append(average_precision_score(y_te[ix], proba[ix]))
            rows.append({'train_event': tr_ev, 'test_event': te_ev, 'model': model, 'roc_auc': roc, 'pr_auc': pr,
                         'n_test_blocks_13km': len(ub),
                         'roc_auc_ci95_lo_13km': np.percentile(b_roc, 2.5), 'roc_auc_ci95_hi_13km': np.percentile(b_roc, 97.5),
                         'pr_auc_ci95_lo_13km': np.percentile(b_pr, 2.5), 'pr_auc_ci95_hi_13km': np.percentile(b_pr, 97.5),
                         'n_boot_valid_13km': len(b_roc), 'n_boot_single_class_13km': skip,
                         'n_test_blocks_5km': int(ref['n_test_blocks_5km']),
                         'roc_auc_ci95_lo_5km': ref['roc_auc_ci95_lo'], 'roc_auc_ci95_hi_5km': ref['roc_auc_ci95_hi'],
                         'pr_auc_ci95_lo_5km': ref['pr_auc_ci95_lo'], 'pr_auc_ci95_hi_5km': ref['pr_auc_ci95_hi']})
    return pd.DataFrame(rows)


def report(summ, rule_out, ci, checks):
    f = lambda m, s: f'{m:.3f} ± {s:.3f}'
    L = ['# lsa2_4 post-hoc diagnostics (POST-HOC, not pre-registered)', '',
         f'Date: {datetime.now(timezone.utc).date()}. Plan committed before running: '
         '`artifacts/decisions/lsa2_4_posthoc_plan.md` (97cbbc4). Gate A (0.7843, ACCEPT) and all part 1 results '
         'are unchanged. Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`.', '',
         '## Feature-subset baselines (POST-HOC)', '',
         'ExtraTrees (locked), 1:1, 13 km blocks, 5 folds × 5 seeds; identical folds to Gate A. '
         'Paired Δ = baseline − full per seed × fold (mean ± sd over 25 pairs). '
         f'The full model reproduces part 1 exactly (max |diff| {checks["full_reproduces_part1_max_abs_diff"]:.1e}).', '',
         '| Event | Feature set | ROC-AUC | Paired Δ ROC-AUC | PR-AUC | Valid runs |', '|---|---|---|---|---|---|']
    for _, r in summ.iterrows():
        d = '—' if r['feature_set'] == 'full' else f(r['roc_auc_paired_diff_mean'], r['roc_auc_paired_diff_sd'])
        L.append(f'| {r["event"]} | {r["feature_set"]} | {f(r["roc_auc_mean"], r["roc_auc_sd"])} | {d} | '
                 f'{f(r["pr_auc_mean"], r["pr_auc_sd"])} | {r["n_valid_runs"]} |')
    L += ['', 'Interpretation rules (fixed in the plan; |Δ| ≤ 0.03 = "within"):', '']
    for e, o in rule_out.items():
        L.append(f'- **{e}:** ' + '; '.join(o['rules_triggered']) +
                 f'. Gap full − lonlat_only = {o["gap_full_minus_lonlat"]:.3f}; '
                 f'full − elevation_only = {o["gap_full_minus_elevation"]:.3f}.')
    L += ['', '## Out-of-event CI sensitivity (POST-HOC)', '',
          'Same predictions as part 1; bootstrap unit changed from 5 km to 13 km blocks of the test event '
          '(1000 reps, default_rng(17)). **The 5 km CIs remain the pre-registered result.**', '',
          '| Train → test | Model | ROC-AUC | 95% CI, 5 km (pre-reg) | 95% CI, 13 km | PR-AUC CI 5 km | PR-AUC CI 13 km |',
          '|---|---|---|---|---|---|---|']
    for _, r in ci.iterrows():
        L.append(f'| {r["train_event"]} → {r["test_event"]} | {r["model"]} | {r["roc_auc"]:.3f} | '
                 f'[{r["roc_auc_ci95_lo_5km"]:.3f}, {r["roc_auc_ci95_hi_5km"]:.3f}] | '
                 f'[{r["roc_auc_ci95_lo_13km"]:.3f}, {r["roc_auc_ci95_hi_13km"]:.3f}] | '
                 f'[{r["pr_auc_ci95_lo_5km"]:.3f}, {r["pr_auc_ci95_hi_5km"]:.3f}] | '
                 f'[{r["pr_auc_ci95_lo_13km"]:.3f}, {r["pr_auc_ci95_hi_13km"]:.3f}] |')
    blk = ci.groupby('test_event')[['n_test_blocks_5km', 'n_test_blocks_13km']].first()
    L += ['', 'Test-event blocks (5 km / 13 km): ' +
          '; '.join(f'{e}: {int(r.n_test_blocks_5km)} / {int(r.n_test_blocks_13km)}' for e, r in blk.iterrows()) +
          '. Caveats from part 1 apply: spatial and event transfer are confounded; OSM completeness differs (C1).', '']
    return '\n'.join(L)


def main():
    manifest = json.loads(ev.MANIFEST_PATH.read_text(encoding='utf-8'))
    data = ev.load_datasets(manifest)
    runs, summ, checks = run_baselines(data)
    rule_out = rules(summ)
    ci = ooe_ci_sensitivity(data)

    ev.write_csv(OUT_DIR / f'{P}baselines_runs.csv', runs)
    ev.write_csv(OUT_DIR / f'{P}baselines_summary.csv', summ)
    ev.write_csv(OUT_DIR / f'{P}ooe_ci_sensitivity.csv', ci)
    ev.write_json(OUT_DIR / f'{P}result.json', {'status': 'POST-HOC', 'plan': 'artifacts/decisions/lsa2_4_posthoc_plan.md (97cbbc4)',
                                               'gate_a_unchanged': 0.7842931962820302, 'checks': checks,
                                               'rules': rule_out, 'tolerance': TOL})
    ev.write_json(OUT_DIR / f'{P}environment.json', ev.environment())
    text = report(summ, rule_out, ci, checks)
    ev.write_text(OUT_DIR / f'{P}report.md', text)
    rows = [{'path': p.as_posix(), 'sha256': ev.sha256(p), 'bytes': p.stat().st_size}
            for p in sorted(OUT_DIR.glob(f'{P}*')) if p.name != f'{P}artifact_manifest.csv']
    ev.write_csv(OUT_DIR / f'{P}artifact_manifest.csv', pd.DataFrame(rows))

    # mirrors (byte copies of LF files)
    MIRROR_DIR.mkdir(parents=True, exist_ok=True)
    for name in PART1_MIRROR + sorted(p.name for p in OUT_DIR.glob(f'{P}*')):
        shutil.copyfile(OUT_DIR / name, MIRROR_DIR / name)

    print(summ[['event', 'feature_set', 'roc_auc_mean', 'roc_auc_sd', 'roc_auc_paired_diff_mean',
                'roc_auc_paired_diff_sd', 'delta_vs_full_roc_auc', 'within_0.03_of_full', 'n_valid_runs']].to_string())
    print(json.dumps(rule_out, indent=1))
    print(ci.to_string())


if __name__ == '__main__':
    main()
