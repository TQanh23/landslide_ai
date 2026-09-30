"""lsa2_4 post-hoc 2: shared setup (temp dirs, disk watchdog, block bootstrap, writers).

Import this module FIRST in every post-hoc 2 script: it sets TMP, TEMP and JOBLIB_TEMP_FOLDER before
numpy/sklearn/joblib are imported. Plan: artifacts/decisions/lsa2_4_posthoc2_plan.md.
"""
import os
import tempfile

TMP_DIR = r'D:\claude_tmp\posthoc2'
os.makedirs(TMP_DIR, exist_ok=True)
for _k in ('TMP', 'TEMP', 'JOBLIB_TEMP_FOLDER'):
    os.environ[_k] = TMP_DIR
tempfile.tempdir = TMP_DIR

import importlib.util  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

PLAN_PATH = Path('artifacts/decisions/lsa2_4_posthoc2_plan.md')
DEVIATIONS_PATH = Path('artifacts/decisions/lsa2_4_posthoc2_deviations.md')
P = 'lsa2_4_posthoc2_'
OUT_DIR = Path('results/lsa2_4_posthoc2')
REPORTS_DIR = Path('reports')
MIRROR_DIR = Path('artifacts/results/lsa2_4_posthoc2')
SENS_DIR = Path('models/lsa/v2/sensitivity')
ART_SENS_DIR = Path('artifacts/models/sensitivity')
DATA_DIR = Path('data/lsa2_4_posthoc2')
BLOCK_M = 13000
BOOT_REPS = 2000
BOOT_SEED = 17
C_MIN_BYTES = 2 * 1024 ** 3
WATCH_S = 15
HERE = Path(__file__).resolve().parent


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def plan_commit():
    h = subprocess.run(['git', 'log', '-1', '--format=%H', '--', str(PLAN_PATH)],
                       capture_output=True, text=True).stdout.strip()
    if not h:
        raise SystemExit('STOP: plan is not committed')
    dirty = subprocess.run(['git', 'status', '--porcelain', '--', str(PLAN_PATH)],
                           capture_output=True, text=True).stdout.strip()
    if dirty:
        raise SystemExit('STOP: plan file differs from its commit')
    return h


def git_head():
    return subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()


def disk_free():
    return {d: shutil.disk_usage(f'{d}:\\').free for d in ('C', 'D')}


def disk_log(stage):
    f = disk_free()
    rec = {'stage': stage, 'utc': now(), 'C_free_GB': round(f['C'] / 1024 ** 3, 3),
           'D_free_GB': round(f['D'] / 1024 ** 3, 3)}
    print(f'disk {stage}: C {rec["C_free_GB"]} GB, D {rec["D_free_GB"]} GB', flush=True)
    return rec


class Watchdog:
    """Every WATCH_S seconds: if C: has < 2 GB free, write a STOP note and exit the process (code 3)."""

    def __init__(self, script):
        self.script = script
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.check()
        self._t.start()
        return self

    def stop(self):
        self._stop.set()

    def check(self):
        c = disk_free()['C']
        if c < C_MIN_BYTES:
            note = {'status': 'STOP: C: below 2 GB', 'script': self.script, 'utc': now(),
                    'C_free_bytes': c, 'D_free_bytes': disk_free()['D']}
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            write_text(OUT_DIR / f'{P}STOP_{self.script}.json', json.dumps(note, indent=2) + '\n')
            print(f'STOP: C: has {c / 1024 ** 3:.2f} GB free (< 2 GB); nothing deleted', flush=True)
            os._exit(3)

    def _run(self):
        while not self._stop.wait(WATCH_S):
            self.check()


# ---------------------------------------------------------------- writers (LF)

def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def write_json(path, obj):
    write_text(path, json.dumps(obj, indent=2, default=_json_default) + '\n')


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return str(o)


def write_parquet(path, df, plan_hash):
    """Tables are parquet; every table carries the plan commit hash in a `plan_commit` column."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.assign(plan_commit=plan_hash).to_parquet(path, index=False)


def tag_tif(path, plan_hash):
    import rasterio
    with rasterio.open(path, 'r+') as dst:
        dst.update_tags(plan=PLAN_PATH.as_posix(), plan_commit=plan_hash)


def mirror(names):
    MIRROR_DIR.mkdir(parents=True, exist_ok=True)
    for n in names:
        shutil.copyfile(OUT_DIR / n, MIRROR_DIR / n)


# ---------------------------------------------------------------- block bootstrap

def block_draws(groups, reps=BOOT_REPS, seed=BOOT_SEED):
    """Block-count matrix W (reps x n_blocks): W[r, b] = times block b is drawn in rep r.

    Each rep draws len(blocks) blocks with replacement via rng.choice (default_rng(seed)).
    """
    groups = np.asarray(groups)
    ub = np.unique(groups)
    rng = np.random.default_rng(seed)
    W = np.zeros((reps, len(ub)), dtype=np.int64)
    for r in range(reps):
        W[r] = np.bincount(rng.choice(len(ub), size=len(ub), replace=True), minlength=len(ub))
    member = np.searchsorted(ub, groups)
    return ub, member, W


def block_sums(member, n_blocks, values):
    return np.bincount(member, weights=np.asarray(values, float), minlength=n_blocks)


def ci(a):
    a = np.asarray(a, float)
    a = a[np.isfinite(a)]
    return float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5)), int(len(a))


def circ_dist(a, b):
    d = np.abs((np.asarray(a, float) - np.asarray(b, float)) % 360.0)
    return np.minimum(d, 360.0 - d)
