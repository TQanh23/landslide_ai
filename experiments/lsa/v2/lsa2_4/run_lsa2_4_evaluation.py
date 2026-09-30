"""lsa2_4 part 1: in-event spatial CV, Gate A, out-of-event validation.

Run from the repo root:

    .venv/Scripts/python.exe experiments/lsa/v2/lsa2_4/run_lsa2_4_evaluation.py

Design: artifacts/decisions/lsa2_3_preregistration.md (16e0958) sections 5, 6, 8, 9, plus
artifacts/decisions/lsa2_3_deviations.md S1-S5, D2-D5 (N4: no border sensitivity run).
No tuning, no new features. Final model, map and SHAP are not part of this script.

Order: Gate A (ExtraTrees, 1:1, 13 km, 2018-06-23) is computed first. If mean ROC-AUC >= 0.95 the
script writes the gate result and stops. If it is in [0.90, 0.95) the negative-geography check runs
before anything else. Otherwise the full in-event grid and the out-of-event validation run.

Implementation notes (not rule changes):
- Blocks and folds come from src/lsa/evaluation/spatial_cv.py (assign_spatial_blocks with block_size_m,
  make_spatial_folds). The fold loop is local because run_spatial_cv has no single-class handling.
- A validation fold containing one class is excluded from AUC and counted (pre-registration section 5).
- One-hot: the S2 category list from the dataset manifest; classes not in the list map to "other".
  Mapping and encoding sit inside each fold's pipeline. LogisticRegression: StandardScaler on all
  encoded columns, then default LogisticRegression; ConvergenceWarnings are counted, not fixed.
- RandomForest runs with n_jobs=-1 (does not change predictions).
- Out-of-event bootstrap: 1000 resamples with replacement of the test event's 5 km blocks,
  numpy default_rng(17); the same block draws are used for all three models in one direction.
"""
import hashlib
import json
import platform
import subprocess
import sys
import warnings
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import sklearn
from scipy.stats import ks_2samp
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

sys.path.insert(0, str(Path.cwd()))
from src.lsa.evaluation.spatial_cv import (  # noqa: E402
    LOCKED_ET_PARAMS, SPATIAL_CV_SEEDS, N_SPLITS, assign_spatial_blocks, make_locked_extra_trees,
    make_spatial_folds)

P = 'lsa2_4_'
OUT_DIR = Path('results/lsa2_4')
REPORTS_DIR = Path('reports')
GATES_DIR = Path('artifacts/gates')
DATA_DIR = Path('artifacts/datasets')
MANIFEST_PATH = DATA_DIR / 'lsa2_3_dataset_manifest.json'
SELECTED, REPLICATION = '2018-06-23', '2017-10-10'
EVENTS = [SELECTED, REPLICATION]
CAT = 'landcover_2015'
OTHER = 'other'
MODELS = ['ExtraTrees', 'RandomForest', 'LogisticRegression']
RATIOS = ['1:1', '1:3']
GATE = {'event': SELECTED, 'model': 'ExtraTrees', 'ratio': '1:1', 'block': 'primary_13km'}
BOOT_REPS, BOOT_SEED, BOOT_BLOCK_M = 1000, 17, 5000
CONTEXT_ROWS = [('E10b (2017-08-02)', '0.815 ± 0.166'),
                ('E10c_static (2023)', '0.751')]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def write_json(path, obj):
    write_text(path, json.dumps(obj, indent=2, default=str) + '\n')


def write_csv(path, df):
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, lineterminator='\n')


def block_sizes(ev_manifest):
    bs = ev_manifest['block_size']
    return {'primary_13km': bs['primary_m'], '5km': 5000, '2km': 2000,
            f"prereg_{bs['prereg_estimator_m'] // 1000}km": bs['prereg_estimator_m']}


# ---------------------------------------------------------------- data

def load_datasets(manifest):
    data = {}
    for ev in EVENTS:
        m = manifest['events'][ev]
        path = DATA_DIR / Path(m['dataset']['path']).name
        got = sha256(path)
        if got != m['dataset']['sha256']:
            raise SystemExit(f'STOP: SHA256 mismatch for {path}: {got} != {m["dataset"]["sha256"]}')
        df = pd.read_parquet(path)
        assert len(df) == m['dataset']['n_rows'], f'{ev}: row count differs from manifest'
        assert int(df['label'].sum()) == m['dataset']['n_pos'], f'{ev}: n_pos differs from manifest'
        assert df[m['feature_list_ordered']].notna().all().all(), f'{ev}: NaN in features'
        data[ev] = {'df': df, 'path': path.as_posix(), 'sha256': got, 'features': m['feature_list_ordered'],
                    'categories': m['s2_landcover_categories']['categories']}
    return data


def subset(df, ratio):
    return (df[df['ratio_set'] == '1:1'] if ratio == '1:1' else df).reset_index(drop=True)


# ---------------------------------------------------------------- models

def map_landcover(X, categories):
    keep = {int(c) for c in categories}
    col = X.iloc[:, 0] if hasattr(X, 'iloc') else pd.Series(np.asarray(X)[:, 0])
    return col.map(lambda v: str(int(v)) if int(v) in keep else OTHER).to_frame()


def make_pipeline(model, seed, features, categories):
    numeric = [f for f in features if f != CAT]
    cats = [str(int(c)) for c in categories] + [OTHER]
    encode = ColumnTransformer([
        ('num', 'passthrough', numeric),
        (CAT, Pipeline([('map', FunctionTransformer(partial(map_landcover, categories=categories))),
                        ('ohe', OneHotEncoder(categories=[cats], handle_unknown='error',
                                              sparse_output=False))]), [CAT]),
    ])
    if model == 'ExtraTrees':
        return Pipeline([('encode', encode), ('model', make_locked_extra_trees(seed))])
    if model == 'RandomForest':
        return Pipeline([('encode', encode), ('model', RandomForestClassifier(random_state=seed, n_jobs=-1))])
    if model == 'LogisticRegression':
        return Pipeline([('encode', encode), ('scale', StandardScaler()),
                         ('model', LogisticRegression(random_state=seed))])
    raise ValueError(model)


def fit_predict(model, seed, features, categories, X_tr, y_tr, X_te):
    pipe = make_pipeline(model, seed, features, categories)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter('always', ConvergenceWarning)
        pipe.fit(X_tr, y_tr)
    n_conv = sum(issubclass(x.category, ConvergenceWarning) for x in w)
    proba = pipe.predict_proba(X_te)[:, 1]
    assert np.isfinite(proba).all()
    return proba, n_conv


def kish_n_eff(blocks):
    nb = pd.Series(blocks).value_counts().to_numpy(dtype=float)
    return float(nb.sum() ** 2 / (nb ** 2).sum()) if len(nb) else 0.0


# ---------------------------------------------------------------- in-event CV

def run_config(ev, d, block_label, block_m, ratio, model):
    df = subset(d['df'], ratio)
    groups = assign_spatial_blocks(df, lon_col='lon', lat_col='lat', block_size_m=block_m).to_numpy()
    y = df['label'].to_numpy()
    X = df[d['features']]
    base = {'event': ev, 'block': block_label, 'block_size_m': block_m, 'ratio': ratio, 'model': model,
            'n_rows': len(df), 'n_blocks_all': int(len(np.unique(groups))),
            'n_blocks_pos': int(len(np.unique(groups[y == 1])))}
    try:
        folds = make_spatial_folds(y, groups, seeds=SPATIAL_CV_SEEDS, n_splits=N_SPLITS)
    except ValueError as e:
        return [base | {'seed': None, 'fold': None, 'status': f'NOT_RUNNABLE: {e}'}]
    rows = []
    for seed in SPATIAL_CV_SEEDS:
        for k in range(N_SPLITS):
            tr, va = folds[(seed, k)]
            y_va = y[va]
            n_pos = int(y_va.sum())
            rec = base | {'seed': seed, 'fold': k, 'n_train': len(tr), 'n_val': len(va), 'n_pos_val': n_pos,
                          'n_neg_val': int(len(va) - n_pos), 'n_val_blocks': int(len(np.unique(groups[va]))),
                          'n_val_blocks_pos': int(len(np.unique(groups[va][y_va == 1]))),
                          'n_eff_pos_val': kish_n_eff(groups[va][y_va == 1]),
                          'n_pos_train': int(y[tr].sum())}
            single_val = len(np.unique(y_va)) < 2
            single_tr = len(np.unique(y[tr])) < 2
            rec['single_class_val'] = bool(single_val)
            rec['single_class_train'] = bool(single_tr)
            if single_val or single_tr:
                rows.append(rec | {'status': 'SINGLE_CLASS_EXCLUDED', 'roc_auc': np.nan, 'pr_auc': np.nan,
                                   'n_convergence_warnings': 0})
                continue
            proba, n_conv = fit_predict(model, seed, d['features'], d['categories'],
                                        X.iloc[tr], y[tr], X.iloc[va])
            rows.append(rec | {'status': 'VALID', 'roc_auc': float(roc_auc_score(y_va, proba)),
                               'pr_auc': float(average_precision_score(y_va, proba)),
                               'n_convergence_warnings': n_conv})
    return rows


def summarize(runs):
    keys = ['event', 'block', 'block_size_m', 'ratio', 'model']
    out = []
    for key, g in runs.groupby(keys, sort=False):
        v = g[g['status'] == 'VALID']
        rec = dict(zip(keys, key)) | {
            'n_runs_total': int(g['fold'].notna().sum()), 'n_valid_runs': int(len(v)),
            'n_single_class_folds': int((g['status'] == 'SINGLE_CLASS_EXCLUDED').sum()),
            'not_runnable': bool(g['status'].str.startswith('NOT_RUNNABLE').any()),
            'n_blocks_all': int(g['n_blocks_all'].iloc[0]), 'n_blocks_pos': int(g['n_blocks_pos'].iloc[0]),
            'n_pos_val_mean': float(g['n_pos_val'].mean()) if 'n_pos_val' in g else np.nan,
            'n_eff_pos_val_mean': float(g['n_eff_pos_val'].mean()) if 'n_eff_pos_val' in g else np.nan,
            'n_eff_pos_val_min': float(g['n_eff_pos_val'].min()) if 'n_eff_pos_val' in g else np.nan,
            'n_convergence_warnings': int(g['n_convergence_warnings'].sum()) if 'n_convergence_warnings' in g else 0}
        for m in ['roc_auc', 'pr_auc']:
            vals = v[m].to_numpy(dtype=float)
            rec |= {f'{m}_mean': float(vals.mean()) if len(vals) else np.nan,
                    f'{m}_sd': float(vals.std(ddof=1)) if len(vals) > 1 else np.nan,
                    f'{m}_min': float(vals.min()) if len(vals) else np.nan,
                    f'{m}_max': float(vals.max()) if len(vals) else np.nan}
        out.append(rec)
    return pd.DataFrame(out)


# ---------------------------------------------------------------- gate A

def gate_band(auc):
    if auc >= 0.95:
        return 'STOP', 'STOP; audit negative sampling before any interpretation'
    if auc >= 0.90:
        return 'ACCEPT_WITH_NEGATIVE_GEOGRAPHY_CHECK', 'Accept, but run a negative-geography check first'
    if auc >= 0.70:
        return 'ACCEPT', 'Accept'
    if auc >= 0.65:
        return 'ACCEPT_WEAK', 'Accept; state as weak discrimination in limitations'
    return 'ACCEPT_BELOW_0.65', 'Accept as an honest result; state in limitations; no extra iterations'


def negative_geography(df):
    rows = []
    for f in ['elevation', 'slope']:
        pos, neg = df.loc[df['label'] == 1, f], df.loc[df['label'] == 0, f]
        ks = ks_2samp(pos, neg)
        rec = {'feature': f, 'ks_statistic': float(ks.statistic), 'ks_pvalue': float(ks.pvalue)}
        for name, s in [('pos', pos), ('neg', neg)]:
            q25, q50, q75 = s.quantile([0.25, 0.5, 0.75])
            rec |= {f'{name}_n': int(len(s)), f'{name}_median': float(q50), f'{name}_q25': float(q25),
                    f'{name}_q75': float(q75), f'{name}_iqr': float(q75 - q25)}
        rows.append(rec)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- out-of-event

def out_of_event(data):
    rows, boot_rows = [], []
    for tr_ev, te_ev in [(SELECTED, REPLICATION), (REPLICATION, SELECTED)]:
        tr, te = subset(data[tr_ev]['df'], '1:1'), subset(data[te_ev]['df'], '1:1')
        feats = data[tr_ev]['features']
        assert feats == data[te_ev]['features']
        cats = data[tr_ev]['categories']  # S2: training event's list
        y_te = te['label'].to_numpy()
        blocks = assign_spatial_blocks(te, lon_col='lon', lat_col='lat', block_size_m=BOOT_BLOCK_M).to_numpy()
        ub = np.unique(blocks)
        idx_by_block = {b: np.flatnonzero(blocks == b) for b in ub}
        rng = np.random.default_rng(BOOT_SEED)
        draws = [np.concatenate([idx_by_block[b] for b in rng.choice(ub, size=len(ub), replace=True)])
                 for _ in range(BOOT_REPS)]
        for model in MODELS:
            proba, n_conv = fit_predict(model, BOOT_SEED, feats, cats, tr[feats], tr['label'].to_numpy(), te[feats])
            b_roc, b_pr, n_skip = [], [], 0
            for r, ix in enumerate(draws):
                yb = y_te[ix]
                if len(np.unique(yb)) < 2:
                    n_skip += 1
                    boot_rows.append({'train_event': tr_ev, 'test_event': te_ev, 'model': model, 'rep': r,
                                      'roc_auc': np.nan, 'pr_auc': np.nan, 'single_class': True})
                    continue
                b_roc.append(roc_auc_score(yb, proba[ix]))
                b_pr.append(average_precision_score(yb, proba[ix]))
                boot_rows.append({'train_event': tr_ev, 'test_event': te_ev, 'model': model, 'rep': r,
                                  'roc_auc': b_roc[-1], 'pr_auc': b_pr[-1], 'single_class': False})
            rows.append({'train_event': tr_ev, 'test_event': te_ev, 'model': model, 'model_random_state': BOOT_SEED,
                         'n_train': len(tr), 'n_test': len(te), 'n_test_pos': int(y_te.sum()),
                         'n_test_blocks_5km': int(len(ub)), 'one_hot_categories_from': tr_ev,
                         'roc_auc': float(roc_auc_score(y_te, proba)),
                         'pr_auc': float(average_precision_score(y_te, proba)),
                         'roc_auc_ci95_lo': float(np.percentile(b_roc, 2.5)),
                         'roc_auc_ci95_hi': float(np.percentile(b_roc, 97.5)),
                         'pr_auc_ci95_lo': float(np.percentile(b_pr, 2.5)),
                         'pr_auc_ci95_hi': float(np.percentile(b_pr, 97.5)),
                         'n_boot_valid': len(b_roc), 'n_boot_single_class': n_skip,
                         'n_convergence_warnings': n_conv})
    return pd.DataFrame(rows), pd.DataFrame(boot_rows)


# ---------------------------------------------------------------- outputs

def environment():
    try:
        commit = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = None
    return {'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'git_head': commit,
            'python': sys.version, 'platform': platform.platform(),
            'packages': {'numpy': np.__version__, 'pandas': pd.__version__, 'scikit-learn': sklearn.__version__,
                         'scipy': scipy.__version__}}


def config(manifest, data):
    return {'preregistration': 'artifacts/decisions/lsa2_3_preregistration.md (16e0958)',
            'deviations': 'artifacts/decisions/lsa2_3_deviations.md: S1-S5, D2-D5 applied; N4 (no border sensitivity)',
            'inputs': {ev: {'path': d['path'], 'sha256': d['sha256'], 'features': d['features'],
                            'one_hot_categories': d['categories']} for ev, d in data.items()},
            'dataset_manifest': {'path': MANIFEST_PATH.as_posix(), 'sha256': sha256(MANIFEST_PATH)},
            'block_sizes_m': {ev: block_sizes(manifest['events'][ev]) for ev in EVENTS},
            'ratios': RATIOS, 'models': {'ExtraTrees': LOCKED_ET_PARAMS | {'random_state': 'seed'},
                                         'RandomForest': 'sklearn defaults, random_state=seed, n_jobs=-1',
                                         'LogisticRegression': 'StandardScaler + sklearn defaults, random_state=seed'},
            'cv': {'splitter': 'StratifiedGroupKFold(shuffle=True)', 'n_splits': N_SPLITS,
                   'seeds': SPATIAL_CV_SEEDS, 'groups': 'assign_spatial_blocks(block_size_m)'},
            'gate_a': GATE | {'metric': 'mean ROC-AUC over valid runs'},
            'out_of_event': {'fit': 'all 1:1 rows of training event', 'test': 'all 1:1 rows of test event',
                             'bootstrap': {'reps': BOOT_REPS, 'seed': BOOT_SEED, 'rng': 'numpy default_rng',
                                           'unit': '5 km blocks of test event', 'ci': 'percentile 2.5/97.5'}},
            'provenance': 'HISTORICAL_EVENT'}


def artifact_manifest():
    rows = [{'path': p.as_posix(), 'sha256': sha256(p), 'bytes': p.stat().st_size}
            for p in sorted(OUT_DIR.glob(f'{P}*')) if p.name != f'{P}artifact_manifest.csv']
    write_csv(OUT_DIR / f'{P}artifact_manifest.csv', pd.DataFrame(rows))


def fmt(m, s=None, n=None):
    if pd.isna(m):
        return 'n/a'
    out = f'{m:.3f}' if s is None or pd.isna(s) else f'{m:.3f} ± {s:.3f}'
    return out if n is None else f'{out} ({n})'


def in_event_table(summary, metric):
    short = {'ExtraTrees': 'ET', 'RandomForest': 'RF', 'LogisticRegression': 'LR'}
    lines = ['| Event | Block | ' + ' | '.join(f'{short[m]} {r}' for r in RATIOS for m in MODELS) + ' |',
             '|---|---|' + '---|' * (len(RATIOS) * len(MODELS))]
    for ev in EVENTS:
        s_ev = summary[summary['event'] == ev]
        for blk in s_ev['block'].unique():
            cells = []
            for r in RATIOS:
                for m in MODELS:
                    row = s_ev[(s_ev['block'] == blk) & (s_ev['ratio'] == r) & (s_ev['model'] == m)].iloc[0]
                    cells.append(fmt(row[f'{metric}_mean'], row[f'{metric}_sd'], int(row['n_valid_runs'])))
            lines.append(f'| {ev} | {blk} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def report(gate, summary=None, ooe=None, neg_geo=None):
    auc = gate['value']
    L = ['# lsa2_4 part 1 report: in-event CV, Gate A, out-of-event validation', '',
         f'Date: {gate["generated_utc"][:10]}. Design: `artifacts/decisions/lsa2_3_preregistration.md` (16e0958) '
         'with deviations S1–S5 and D2–D5 (`artifacts/decisions/lsa2_3_deviations.md`). '
         'Experimental prototype; no operational claim. Labels: `HISTORICAL_EVENT`. '
         'No tuning; final model, map and SHAP are not part of part 1.', '',
         '## Gate A', '',
         f'ExtraTrees, 1:1, 13 km blocks, 2018-06-23: **mean ROC-AUC {auc:.4f}** '
         f'(sd {gate["sd"]:.3f}, min {gate["min"]:.3f}, max {gate["max"]:.3f}; '
         f'{gate["n_valid_runs"]} of 25 runs valid, {gate["n_single_class_folds"]} single-class folds excluded). '
         f'Band: {gate["band"]}. Outcome: **{gate["outcome"]}** ({gate["action"]}).', '']
    if gate['outcome'] == 'STOP':
        L += ['Per the pre-registered table the evaluation stopped after computing Gate A. '
              'Nothing else was run.', '']
        return '\n'.join(L)
    if neg_geo is not None:
        L += ['Negative-geography check (2018-06-23, 1:1; run before interpretation):', '',
              '| Feature | Pos median [IQR] | Neg median [IQR] | KS |', '|---|---|---|---|']
        for _, r in neg_geo.iterrows():
            L.append(f'| {r["feature"]} | {r["pos_median"]:.1f} [{r["pos_q25"]:.1f}–{r["pos_q75"]:.1f}] | '
                     f'{r["neg_median"]:.1f} [{r["neg_q25"]:.1f}–{r["neg_q75"]:.1f}] | {r["ks_statistic"]:.3f} |')
        L.append('')
    L += ['## In-event spatial CV', '',
          'Mean ROC-AUC ± sd over valid runs (valid runs of 25 in brackets). ET = ExtraTrees (locked), '
          'RF = RandomForest (defaults), LR = LogisticRegression (StandardScaler, default C). '
          'Block "primary_13km" is D2; "prereg_*" is the pre-registered estimator (reported, not gated). '
          'The 2017-10-10 replication has positive N_eff 9.17 at 13 km (< 10, limitation).', '',
          in_event_table(summary, 'roc_auc'), '',
          'PR-AUC (mean ± sd; prevalence baseline 0.50 at 1:1, 0.25 at 1:3):', '',
          in_event_table(summary, 'pr_auc'), '']
    nr = summary[summary['not_runnable']]
    if len(nr):
        L += [f'Not runnable (fewer blocks than folds): {", ".join(nr["event"] + " " + nr["block"] + " " + nr["ratio"])}.', '']
    conv = int(summary['n_convergence_warnings'].sum())
    L += [f'LogisticRegression ConvergenceWarnings (default max_iter, not changed): {conv} across the grid. '
          'Per-run values, per-fold n_pos, positive N_eff and single-class flags are in `lsa2_4_cv_runs.csv`.', '',
          '## Out-of-event validation', '',
          'Fit on all 1:1 rows of the training event; predict all 1:1 rows of the test event; one-hot list from '
          'the training event. 95% CI: 1000 bootstrap resamples of the test event\'s 5 km blocks (seed 17).', '',
          '| Train → test | Model | ROC-AUC [95% CI] | PR-AUC [95% CI] |', '|---|---|---|---|']
    for _, r in ooe.iterrows():
        L.append(f'| {r["train_event"]} → {r["test_event"]} | {r["model"]} | {r["roc_auc"]:.3f} '
                 f'[{r["roc_auc_ci95_lo"]:.3f}, {r["roc_auc_ci95_hi"]:.3f}] | {r["pr_auc"]:.3f} '
                 f'[{r["pr_auc_ci95_lo"]:.3f}, {r["pr_auc_ci95_hi"]:.3f}] |')
    L += ['', 'Caveats: (1) the events lie in different districts, so spatial transfer and event transfer are '
          'confounded; (2) OSM completeness at 2016-01-01 differs between events (0.878 for 2018-06-23, '
          '0.565 for 2017-10-10; C1), so dist_to_road quality differs. Out-of-event results do not affect Gate A.', '',
          '## Context (not comparable by design)', '',
          '| Reference | ROC-AUC |', '|---|---|']
    L += [f'| {name} | {v} |' for name, v in CONTEXT_ROWS]
    L += ['', 'These come from different events (and pipelines); differences from v2 are not attributed to '
          'design alone (pre-registration section 9).', '',
          '## Implementation specifications (not rule changes)', '',
          '- Blocks and folds: `assign_spatial_blocks(block_size_m)` and `make_spatial_folds` from '
          '`src/lsa/evaluation/spatial_cv.py`; the fold loop is local because `run_spatial_cv` has no '
          'single-class handling. The module is unchanged.',
          '- One-hot: S2 list from the dataset manifest, mapping to "other" and encoding inside each fold\'s pipeline. '
          'LR: StandardScaler on all encoded columns. RF: `n_jobs=-1` (prediction-invariant).',
          '- Out-of-event fits use `random_state=17` (first project seed). Bootstrap: numpy `default_rng(17)`, '
          'percentile CI; the same block draws are used for all models in one direction.', '',
          '## Limitations', '',
          f'- Few clusters: at 13 km the mean positive N_eff per validation fold is {gate["n_eff_pos_val_mean"]:.2f} '
          f'(2018-06-23, 1:1); Gate A rests on {gate["n_blocks_pos"]} positive blocks.',
          '- Labels are changes within image windows (Sin Ho 2016-02 to 2019-02); footprints are image extents.',
          '- Streams below the HydroRIVERS threshold are missing. Border sensitivity not run (N4: China snapshot used).', '']
    return '\n'.join(L)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding='utf-8'))
    data = load_datasets(manifest)
    write_json(OUT_DIR / f'{P}environment.json', environment())
    write_json(OUT_DIR / f'{P}experiment_config.json', config(manifest, data))

    # 1. Gate A first
    gate_bs = block_sizes(manifest['events'][SELECTED])[GATE['block']]
    gate_runs = pd.DataFrame(run_config(SELECTED, data[SELECTED], GATE['block'], gate_bs, GATE['ratio'], GATE['model']))
    g = summarize(gate_runs).iloc[0]
    auc = float(g['roc_auc_mean'])
    outcome, action = gate_band(auc)
    band = ('>= 0.95' if auc >= 0.95 else '[0.90, 0.95)' if auc >= 0.90 else '[0.70, 0.90)' if auc >= 0.70
            else '[0.65, 0.70)' if auc >= 0.65 else '< 0.65')
    gate = {'milestone': 'lsa2_4', 'gate': 'A', 'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'preregistration': 'artifacts/decisions/lsa2_3_preregistration.md (16e0958) section 6',
            'definition': GATE | {'block_size_m': gate_bs, 'metric': 'mean ROC-AUC over valid runs'},
            'value': auc, 'sd': float(g['roc_auc_sd']), 'min': float(g['roc_auc_min']), 'max': float(g['roc_auc_max']),
            'pr_auc_mean': float(g['pr_auc_mean']), 'n_valid_runs': int(g['n_valid_runs']),
            'n_single_class_folds': int(g['n_single_class_folds']),
            'n_blocks_pos': int(g['n_blocks_pos']), 'n_eff_pos_val_mean': float(g['n_eff_pos_val_mean']),
            'n_eff_pos_val_min': float(g['n_eff_pos_val_min']), 'band': band, 'outcome': outcome,
            'action': action, 'inputs': {ev: {'path': d['path'], 'sha256': d['sha256']} for ev, d in data.items()}}
    print(f'Gate A: mean ROC-AUC {auc:.4f} -> {outcome}')

    if outcome == 'STOP':
        write_csv(OUT_DIR / f'{P}cv_runs.csv', gate_runs)
        write_json(OUT_DIR / f'{P}gate_result.json', gate)
        write_json(GATES_DIR / f'{P}gate_result.json', gate)
        write_text(OUT_DIR / f'{P}part1_report.md', report(gate))
        write_text(REPORTS_DIR / f'{P}part1_report.md', report(gate))
        artifact_manifest()
        return

    neg_geo = None
    if outcome == 'ACCEPT_WITH_NEGATIVE_GEOGRAPHY_CHECK':
        neg_geo = negative_geography(subset(data[SELECTED]['df'], '1:1'))
        write_csv(OUT_DIR / f'{P}negative_geography.csv', neg_geo)
        gate['negative_geography_check'] = neg_geo.to_dict('records')
        print(neg_geo.to_string())

    # 2. Full in-event grid (the Gate A configuration is reused, not refitted)
    all_runs = []
    for ev in EVENTS:
        for blk, bm in block_sizes(manifest['events'][ev]).items():
            for ratio in RATIOS:
                for model in MODELS:
                    if (ev, blk, ratio, model) == (GATE['event'], GATE['block'], GATE['ratio'], GATE['model']):
                        all_runs.append(gate_runs)
                        continue
                    print(f'CV {ev} {blk} {ratio} {model}', flush=True)
                    all_runs.append(pd.DataFrame(run_config(ev, data[ev], blk, bm, ratio, model)))
    runs = pd.concat(all_runs, ignore_index=True)
    summary = summarize(runs)
    write_csv(OUT_DIR / f'{P}cv_runs.csv', runs)
    write_csv(OUT_DIR / f'{P}cv_summary.csv', summary)

    # 3. Out-of-event
    ooe, boot = out_of_event(data)
    write_csv(OUT_DIR / f'{P}out_of_event.csv', ooe)
    write_csv(OUT_DIR / f'{P}out_of_event_bootstrap.csv', boot)
    print(ooe.to_string())

    # 4. Gate result, report, manifest
    write_json(OUT_DIR / f'{P}gate_result.json', gate)
    write_json(GATES_DIR / f'{P}gate_result.json', gate)
    text = report(gate, summary, ooe, neg_geo)
    write_text(OUT_DIR / f'{P}part1_report.md', text)
    write_text(REPORTS_DIR / f'{P}part1_report.md', text)
    artifact_manifest()
    print(summary[['event', 'block', 'ratio', 'model', 'n_valid_runs', 'n_single_class_folds',
                   'roc_auc_mean', 'roc_auc_sd', 'pr_auc_mean']].to_string())


if __name__ == '__main__':
    main()
