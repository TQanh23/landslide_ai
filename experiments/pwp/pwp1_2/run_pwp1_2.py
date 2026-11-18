"""pwp1_2 (PA-2): fit and evaluate the virtual PWP sensor models (B0-B3, P1 = M6.1) on the frozen PA-1 data.

Plan: experiments/pwp/pwp1_2/pwp1_2_plan.md (A, B, A1-A8). Every record THIRD_PARTY_SENSOR. Research prototype; no
forecast or landslide-warning claim. Run from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp1_2/run_pwp1_2.py            # everything
    .venv/Scripts/python.exe experiments/pwp/pwp1_2/run_pwp1_2.py --force E3 # refit one config after a code fix
Stages: fit (raw predictions per config -> results/pwp1_2/preds/), score (metrics, CIs, events), figures, gate.
"""
import argparse
import datetime as dt
import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.common import features as F  # noqa: E402
from experiments.pwp.common import metrics as M  # noqa: E402
from experiments.pwp.common import models as MD  # noqa: E402
from experiments.pwp.common import splits as SP  # noqa: E402

OUT = Path("results/pwp1_2")
PRED, MAN, SCORE = OUT / "preds", OUT / "manifests", OUT / "scores"
CK = PRED / "ckpt"  # per-fold predictions; a crashed run resumes at the first unfinished fold (models are deterministic)
P11 = Path("results/pwp1_1")
PARQ = {"D2": P11 / "pwp1_1_d2_10min.parquet", "D3": P11 / "pwp1_1_d3_1h.parquet", "D4": P11 / "pwp1_1_d4_10min.parquet"}
RAIN = OUT / "pwp1_2_d2_rain_10min.parquet"
SPLITS, PAIRS_CSV = P11 / "pwp1_1_splits.json", P11 / "pwp1_1_pairs_final.csv"
STEP = {"D2": "10min", "D3": "1h", "D4": "10min"}
STEP_H = {"D2": 1 / 6, "D3": 1.0, "D4": 1 / 6}
PROV = "THIRD_PARTY_SENSOR"
PLAN_SHAS = {"pa2_plan": "bb3e5fbf55612b4083870b37851e5d63ce131297",
             "amendments_a1_a6": "efd01f8f59af39531b821b60df24436b1320d951",
             "amendments_a7_a8": "7e8bfe39b90e873e50d5b3708b3f5f3d0f905f86"}
SEEDS, B3_CAP_S = [17, 29, 41], 6 * 3600
MODELS = ["B0", "B1", "B2", "B3", "P1"]
CUT, V0 = pd.Timestamp("2024-09-01", tz="UTC"), pd.Timestamp("2024-06-01", tz="UTC")
C_MAIN, C_SENS = 14, [0, 3, 30]
N_BOOT, BOOT_SEED = 1000, 17
ORDER = ["E2", "E2b", "E3", "E4_D2toD3", "E4_D3toD2", "E6", "S_rain127", "S_baro6", "S_pF"]


def log(*a):
    import psutil
    rss = f"[rss {psutil.Process().memory_info().rss / 2**30:.1f} GB, avail {psutil.virtual_memory().available / 2**30:.1f} GB]"
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, rss, flush=True)


def free():
    import gc
    import torch
    gc.collect()
    torch.cuda.empty_cache()


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


def write_csv(df, name):
    df.to_csv(OUT / name, index=False, lineterminator="\n")


def write_json(obj, path):
    Path(path).write_text(json.dumps(obj, indent=2, default=str, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- inputs
def check_inputs():
    """SHA256 of the PA-1 grids vs pwp1_1_input_hashes.csv (abort on mismatch); other inputs are hashed and logged."""
    ref = pd.read_csv(P11 / "pwp1_1_input_hashes.csv")
    rows = []
    for r in ref.itertuples():
        if not r.path.startswith("results/pwp1_1/"):
            continue  # pwp1_0 files are not read by PA-2
        h = sha256(r.path)
        if h != r.sha256:
            raise SystemExit(f"SHA256 mismatch: {r.path}")
        rows.append({"path": r.path, "sha256": h, "reference": "pwp1_1_input_hashes.csv", "match": True})
    for p in (RAIN, SPLITS, PAIRS_CSV, P11 / "pwp1_1_rain_periods.csv", OUT / "pwp1_2_rain_dead.csv"):
        rows.append({"path": p.as_posix(), "sha256": sha256(p), "reference": "", "match": ""})
    df = pd.DataFrame(rows)
    write_csv(df, "pwp1_2_input_hashes.csv")
    return dict(zip(df.path, df.sha256))


PAIRS = pd.read_csv(PAIRS_CSV).set_index("pair_id")
SPL = json.loads(SPLITS.read_text(encoding="utf-8"))
_GRID, _SER = {}, {}


def grid(ds, st, dep):
    key = (ds, st, dep)
    if key not in _GRID:
        t = pq.read_table(PARQ[ds], filters=[("station", "=", st), ("deployment", "=", dep)],
                          columns=["timestamp_utc", "variable", "column", "value"]).to_pandas()
        g = t.pivot(index="timestamp_utc", columns="column", values="value")
        full = pd.date_range(g.index.min(), g.index.max(), freq=STEP[ds])
        g = g.reindex(full)
        if ds == "D2":  # A3/A4 rain replaces the PA-1 D2 rain rows
            r = pq.read_table(RAIN, filters=[("station", "=", st), ("deployment", "=", dep)],
                              columns=["timestamp_utc", "rain_mm", "rain_mm_x127"]).to_pandas().set_index("timestamp_utc")
            rain = {k: r[k].reindex(full).to_numpy(float) for k in ("rain_mm", "rain_mm_x127")}
        else:
            rc = t.loc[t.variable == "rain", "column"].unique()
            assert len(rc) == 1, (key, rc)
            v = g[rc[0]].to_numpy(float)
            rain = {"rain_mm": v, "rain_mm_x127": v}
        _GRID[key] = (g, rain)
    return _GRID[key]


def base(pid, rain_kind="rain_mm"):
    key = (pid, rain_kind)
    if key not in _SER:
        r = PAIRS.loc[pid]
        g, rain = grid(r.dataset, r.station, r.deployment)
        unit = "Sitka" if r.dataset == "D4" else r.station
        _SER[key] = F.Series(pid, unit, float(r.z_v), STEP_H[r.dataset], g.index, np.array(g[r.vwc_col], float),
                             np.array(rain[rain_kind], float), np.array(g[r.target_col], float))
    return _SER[key]


def tgt(s, fn):
    """Same series, new target; shares the feature cache (features never depend on the target)."""
    return F.Series(s.sid, s.station, s.depth_cm, s.step_h, s.t, s.vwc, s.rain, fn(s.target.copy(), s.t), cache=s.cache)


clip100 = lambda y, t: np.maximum(y, -100.0)  # noqa: E731  (A1; NaN stays NaN)
le0 = lambda y, t: np.where(y <= 0, y, np.nan)  # noqa: E731  (E4: suction part only)


# ---------------------------------------------------------------- configs and folds
def loso(split, entries, make):
    by = {}
    for e in entries:
        by.setdefault(e["station"], []).append(e)
    folds = []
    for f in split["folds"]:
        train = [make(e["pair_id"]) for u in f["train"] for e in by.get(u, [])]
        val = [make(e["pair_id"]) for e in by.get(f["val"], [])] if f["val"] else None
        folds.append({"name": f["test"], "train": train, "b3_train": [s for s in train if s.station != f["val"]],
                      "b3_val": val, "tests": [(make(e["pair_id"]), e["calib_day0"]) for e in by[f["test"]]]})
    return folds


def e4(direction):
    src, dst = (SPL["E2"]["series"], SPL["E2b"]["series"]) if direction == "D2_to_D3" else (SPL["E2b"]["series"], SPL["E2"]["series"])
    sp = SPL["E4"][direction]
    mk = lambda pid: tgt(base(pid), lambda y, t: le0(clip100(y, t), t))  # noqa: E731
    train = [mk(e["pair_id"]) for e in src]
    return [{"name": direction, "train": train, "b3_train": [s for s in train if s.station != sp["val"]],
             "b3_val": [s for s in train if s.station == sp["val"]], "tests": [(mk(e["pair_id"]), e["calib_day0"]) for e in dst]}]


def e3():
    sp = SPL["E3"]
    before = lambda lim: (lambda y, t: np.where(np.asarray(t < lim), np.maximum(y, -100.0), np.nan))  # noqa: E731
    inval = lambda y, t: np.where(np.asarray((t >= V0) & (t < CUT)), np.maximum(y, -100.0), np.nan)  # noqa: E731
    train = [tgt(base(p), before(CUT)) for p in sp["train_series"]]
    return [{"name": "E3", "train": train, "b3_train": [tgt(base(p), before(V0)) for p in sp["train_series"]],
             "b3_val": [tgt(base(p), inval) for p in sp["train_series"]],
             "tests": [(tgt(base(e["pair_id"]), clip100), e["calib_day0"]) for e in sp["test_series"]]}]


E2_MAKE = lambda pid: tgt(base(pid), clip100)  # noqa: E731
CFG = {
    "E2": dict(lo=-100.0, hi=0.0, fix_a=True, folds=lambda: loso(SPL["E2"], SPL["E2"]["series"], E2_MAKE)),
    "E2b": dict(lo=-90.0, hi=50.0, fix_a=False, folds=lambda: loso(SPL["E2b"], SPL["E2b"]["series"], base)),
    "E3": dict(lo=-100.0, hi=0.0, fix_a=True, folds=e3),
    "E4_D2toD3": dict(lo=-100.0, hi=0.0, fix_a=True, folds=lambda: e4("D2_to_D3")),
    "E4_D3toD2": dict(lo=-100.0, hi=0.0, fix_a=True, folds=lambda: e4("D3_to_D2")),
    "E6": dict(lo=-20.0, hi=50.0, fix_a=False, folds=lambda: loso(SPL["E6"], SPL["E6"]["series"], base)),
    "S_rain127": dict(lo=-100.0, hi=0.0, fix_a=True, folds=lambda: loso(
        SPL["E2"], SPL["E2"]["series"], lambda pid: tgt(base(pid, "rain_mm_x127"), clip100))),
    "S_baro6": dict(lo=-100.0, hi=0.0, fix_a=True, folds=lambda: loso(
        SPL["E2_baro_clean7"], [e for e in SPL["E2"]["series"] if e["station"] in SPL["E2_baro_clean7"]["stations"]], E2_MAKE)),
    "S_pF": dict(lo=None, hi=0.0, fix_a=True, folds=lambda: loso(SPL["E2"], SPL["E2"]["series"], base)),  # A1: unclipped kPa
}


# ---------------------------------------------------------------- fit
def train_files(series):
    ds = sorted({PAIRS.loc[s.sid, "dataset"] for s in series})
    return [PARQ[d].as_posix() for d in ds] + ([RAIN.as_posix()] if "D2" in ds else [])


def b3_checks(m):
    return {"lstm_input_size": m.net_.lstm.input_size, "head_in_features": m.net_.head.in_features,
            "ok": m.net_.lstm.input_size == 2 and m.net_.head.in_features == m.hidden + 2}


def fit_b3(seed, fold, tests, tries=3):
    """B3 is deterministic (fixed seeds, cudnn.deterministic), so a refit after a transient CUDA OOM (GPU shared with
    other apps) gives the same result as an uninterrupted run."""
    import torch
    for k in range(tries):
        try:
            return _fit_b3(seed, fold, tests)
        except torch.OutOfMemoryError:
            if k == tries - 1:
                raise
            log(f"CUDA OOM in B3 s{seed} fold {fold['name']}; retry {k + 1}")
            free()
            time.sleep(30)


def _fit_b3(seed, fold, tests):
    t0 = time.time()
    m = MD.B3(seed=seed).fit(fold["b3_train"], val=fold["b3_val"])
    preds = [m.predict(s) for s, _ in tests]
    info = {"seed": seed, "seconds": time.time() - t0, "fit_seconds": m.fit_seconds_, "val_rmse_history": m.history_,
            "epochs": len(m.history_), "feature_check": b3_checks(m),
            "train_series": [s.sid for s in fold["b3_train"]], "val_series": [s.sid for s in fold["b3_val"] or []]}
    assert info["feature_check"]["ok"]
    return preds, info


def test_frame(cfg, fold, s, day0):
    return pd.DataFrame({"sid": s.sid, "unit": s.station, "dataset": PAIRS.loc[s.sid, "dataset"], "fold": fold["name"],
                         "day0": day0, "t": s.t, "y": s.target, "rain": s.rain,
                         "mask_base": F.eval_mask(s, np.ones(len(s), bool))})


def fit_config(cfg, hashes):
    P = CFG[cfg]
    frames = []
    folds = P["folds"]()
    _GRID.clear()  # raw wide grids are no longer needed once the series exist (host memory)
    for k in [k for k in _SER if k[1] == "rain_mm_x127" and cfg != "S_rain127"]:
        del _SER[k]
    for fold in folds:
        ck = CK / f"{cfg}__{fold['name']}.parquet"
        if ck.exists() and (MAN / f"{cfg}__{fold['name']}.json").exists():
            frames.append(pd.read_parquet(ck))
            log(cfg, fold["name"], "resumed from checkpoint")
            continue
        log(cfg, fold["name"], "fit: train", len(fold["train"]), "series, test", len(fold["tests"]))
        tests = fold["tests"]
        n0 = len(frames)
        b0 = MD.B0().fit(fold["train"])
        b1 = MD.B1().fit(fold["train"])
        b2 = MD.B2().fit(fold["train"])
        t0 = time.time()
        p1 = MD.P1(fix_a=P["fix_a"], lo=P["lo"], hi=P["hi"]).fit(fold["train"])
        p1_s = time.time() - t0
        b3p, b3i = fit_b3(17, fold, tests)
        man = {"config": cfg, "fold": fold["name"], "provenance": PROV, "selection": "none: fixed hyperparameters "
               "(B3: early stopping on the validation unit); no threshold",
               "train_parquet": {p: hashes[p] for p in train_files(fold["train"])},
               "train_series": [s.sid for s in fold["train"]], "test_series": [s.sid for s, _ in tests],
               "models": {
                   "B0": {"features": [], "mean": b0.mean_},
                   "B1": {"features": b1.feature_names_, "slope": float(b1.lr_.coef_[0]), "vwc_mean": b1.vwc_mean_,
                          "feature_check": b1.feature_names_ == ["vwc"] and b1.lr_.n_features_in_ == 1},
                   "B2": {"features": b2.feature_names_, "params": MD.B2.PARAMS,
                          "feature_check": b2.feature_names_ == F.FEATURES and b2.gbr_.n_features_in_ == len(F.FEATURES)},
                   "B3_s17": {"features": {"sequence": ["vwc_hourly_mean", "rain_hourly_mean"], "static": ["vwc", "depth_cm"]}, **b3i},
                   "P1": {"features": ["S(vwc)"], "fitted": p1.names, "params": p1.params_, "fix_a": P["fix_a"],
                          "lo": P["lo"], "hi": P["hi"], "nfev": int(p1.res_.nfev), "status": int(p1.res_.status),
                          "hit_max_nfev": bool(p1.hit_max_nfev_), "cost": float(p1.res_.cost), "seconds": p1_s,
                          "feature_check": p1.names == (["alpha", "n"] if P["fix_a"] else ["alpha", "n", "s_star", "a", "tau"])}}}
        assert all(man["models"][k]["feature_check"] for k in ("B1", "B2", "P1"))
        write_json(man, MAN / f"{cfg}__{fold['name']}.json")
        for i, (s, day0) in enumerate(tests):
            f = test_frame(cfg, fold, s, day0)
            f["b0_mean"] = b0.mean_
            f["B0"], f["B1"], f["B2"], f["P1"], f["B3_17"] = b0.predict(s), b1.predict(s), b2.predict(s), p1.predict(s), b3p[i]
            frames.append(f)
        pd.concat(frames[n0:], ignore_index=True).to_parquet(ck, compression="zstd")
        del b0, b1, b2, p1, b3p
        free()
        log(cfg, fold["name"], f"P1 {man['models']['P1']['params']} nfev {man['models']['P1']['nfev']}; "
            f"B3 {b3i['seconds']:.0f}s {b3i['epochs']} ep")
    pd.concat(frames, ignore_index=True).to_parquet(PRED / f"{cfg}.parquet", compression="zstd")
    for f in CK.glob(f"{cfg}__*.parquet"):
        f.unlink()


def fit_config_b3(cfg, seed):
    frames = []
    folds = CFG[cfg]["folds"]()
    _GRID.clear()
    for fold in folds:
        ck, mf = CK / f"{cfg}__b3_s{seed}__{fold['name']}.parquet", MAN / f"{cfg}__{fold['name']}__b3_s{seed}.json"
        if ck.exists() and mf.exists():
            frames.append(pd.read_parquet(ck))
            continue
        preds, info = fit_b3(seed, fold, fold["tests"])
        write_json({"config": cfg, "fold": fold["name"], "provenance": PROV, f"B3_s{seed}": info}, mf)
        frames.append(pd.concat([pd.DataFrame({"sid": s.sid, "t": s.t, f"B3_{seed}": p})
                                 for (s, _), p in zip(fold["tests"], preds)], ignore_index=True))
        frames[-1].to_parquet(ck, compression="zstd")
        free()
        log(cfg, fold["name"], f"B3 s{seed} {info['seconds']:.0f}s")
    pd.concat(frames, ignore_index=True).to_parquet(PRED / f"{cfg}__b3_s{seed}.parquet", compression="zstd")
    for f in CK.glob(f"{cfg}__b3_s{seed}__*.parquet"):
        f.unlink()


def b3_seconds(seed=17):
    tot = 0.0
    for p in MAN.glob("*.json"):
        j = json.loads(p.read_text(encoding="utf-8"))
        b = j.get("models", {}).get(f"B3_s{seed}") or j.get(f"B3_s{seed}")
        tot += b["seconds"] if b else 0.0
    return tot


# ---------------------------------------------------------------- score
def load_preds(cfg):
    df = pd.read_parquet(PRED / f"{cfg}.parquet")
    for seed in SEEDS[1:]:
        p = PRED / f"{cfg}__b3_s{seed}.parquet"
        if p.exists():
            x = pd.read_parquet(p)
            assert (x.sid.to_numpy() == df.sid.to_numpy()).all() and (x.t.to_numpy() == df.t.to_numpy()).all()
            df[f"B3_{seed}"] = x[f"B3_{seed}"].to_numpy()
    return df


def pcols(df):
    return ["B0", "B1", "B2", "P1"] + [c for c in df.columns if c.startswith("B3_")]


def calibrated(df, C, lo, hi):
    """Calibrated, clipped predictions per column; A2 evaluation mask after the C-day window; calibration offsets."""
    t = pd.DatetimeIndex(df.t)
    day0 = pd.DatetimeIndex(pd.to_datetime(df.day0).dt.tz_localize("UTC"))
    end = day0 + pd.Timedelta(days=C)
    cal = np.asarray((t >= day0) & (t < end))
    ev = df.mask_base.to_numpy() & np.asarray(t >= end)
    y = df.y.to_numpy(float)
    out, offs = {}, []
    for c in pcols(df):
        raw = df[c].to_numpy(float)
        o = np.full(len(df), np.nan)
        for sid, idx in df.groupby("sid", sort=False).indices.items():
            b_empty = 0.0 if c in ("B0", "P1") else float(df.b0_mean.iat[idx[0]])
            p, b = MD.calibrate(raw[idx], y[idx], cal[idx], b_empty)
            o[idx] = MD.clip_pred(p, lo, hi)
            offs.append({"sid": sid, "model": c, "C": C, "b": b})
        out[c] = o
    return y, out, ev, pd.DataFrame(offs)


def model_view(rm, ma):
    """Per-column metrics -> per-model (B3 = mean of its seeds) dict."""
    seeds = [c for c in rm if c.startswith("B3_")]
    v = {m: (rm[m], ma[m]) for m in ("B0", "B1", "B2", "P1")}
    v["B3"] = (float(np.mean([rm[c] for c in seeds])), float(np.mean([ma[c] for c in seeds])))
    return v, seeds


def block_stats(E, n, cols):
    """E: (B, K) squared-error sums per block, n: (B,) counts. Returns stat(list of block ids) for the bootstrap."""
    j = {c: i for i, c in enumerate(cols)}
    seeds = [c for c in cols if c.startswith("B3_")]

    def stat(pick):
        pick = np.asarray(pick)
        r = np.sqrt(E[pick].sum(0) / n[pick].sum())
        rb0 = r[j["B0"]]
        o = {f"SS_{c}": 1 - r[j[c]] / rb0 for c in cols}
        o["SS_B3"] = float(np.mean([o[f"SS_{c}"] for c in seeds]))
        rb3 = float(np.mean([r[j[c]] for c in seeds]))
        for m in ("B0", "B1", "B2"):
            o[f"d_P1_{m}"] = r[j["P1"]] - r[j[m]]
        o["d_P1_B3"] = r[j["P1"]] - rb3
        return o
    return stat


def score_cells(y, P, cells, wet, block, label):
    """Metrics rows (per model and per B3 seed) for one unit (or pooled) with block-bootstrap CIs."""
    cols = list(P)
    err = np.column_stack([(P[c][cells] - y[cells]) ** 2 for c in cols])
    ae = np.column_stack([np.abs(P[c][cells] - y[cells]) for c in cols])
    w = wet[cells]
    rm = {c: float(np.sqrt(err[:, i].mean())) for i, c in enumerate(cols)}
    ma = {c: float(ae[w, i].mean()) if w.any() else np.nan for i, c in enumerate(cols)}
    codes, uniq = pd.factorize(block[cells])
    E = np.zeros((len(uniq), len(cols)))
    np.add.at(E, codes, err)
    n = np.bincount(codes, minlength=len(uniq)).astype(float)
    bs = M.block_bootstrap(list(range(len(uniq))), block_stats(E, n, cols), n_boot=N_BOOT, seed=BOOT_SEED)
    view, seeds = model_view(rm, ma)
    view.update({c: (rm[c], ma[c]) for c in seeds})
    ss = {m: 1 - v[0] / rm["B0"] for m, v in view.items()}
    ss["B3"] = float(np.mean([ss[c] for c in seeds]))  # B.8: B3 metrics = mean over seeds
    rows = []
    for m in MODELS + seeds:
        lo, hi = M.ci95(bs[f"SS_{m}"])
        rows.append({**label, "model": m if m in MODELS else f"B3_seed{m[3:]}", "n_cells": int(cells.sum()),
                     "n_blocks": len(uniq), "RMSE": view[m][0], "MAE_wet": view[m][1], "SS": ss[m],
                     "SS_ci_2.5": lo, "SS_ci_97.5": hi, "n_b3_seeds": len(seeds)})
    diffs = []
    for m in ("B1", "B2", "B3", "B0"):
        lo, hi = M.ci95(bs[f"d_P1_{m}"])
        diffs.append({**label, "comparison": f"P1-{m}", "n_cells": int(cells.sum()), "n_blocks": len(uniq),
                      "dRMSE": view["P1"][0] - view[m][0], "ci_2.5": lo, "ci_97.5": hi})
    return rows, diffs


def event_blocks(df, cells):
    """Block id per row: (deployment, number of rain-event starts <= row) within each series (B.11)."""
    # integer ids (unit-deployment code * 1e6 + k): 7M Python strings exhausted RAM; same equality, same factorize codes
    blk = np.empty(len(df), dtype=np.int64)
    ud = {}
    for sid, idx in df.groupby("sid", sort=False).indices.items():
        ds = df.dataset.iat[idx[0]]
        starts = np.array([a for a, _ in SP.rain_events(df.rain.to_numpy(float)[idx], STEP_H[ds])], dtype=int)
        k = np.searchsorted(starts, np.arange(len(idx)), side="right")
        g = ud.setdefault((df.unit.iat[idx[0]], sid.split("|")[2]), len(ud))
        assert k.max() < 10**6
        blk[idx] = g * 10**6 + k
    return blk


def score_config(cfg, C, sens):
    """Metrics (pooled + per unit), paired diffs and error counts for one config and calibration length."""
    P0 = CFG[cfg]
    df = load_preds(cfg)
    y, P, ev, _ = calibrated(df, C, P0["lo"], P0["hi"])
    ykpa = y
    wet_thr = np.where(df.dataset.to_numpy() == "D3", -2.0, -10.0)
    wet = ykpa > wet_thr
    if cfg == "S_pF":
        y, P = M.pf(y), {c: M.pf(p) for c, p in P.items()}
    errs = []
    for fold, idx in df.groupby("fold", sort=False).indices.items():
        for c, p in P.items():
            errs.append({"config": cfg, "sensitivity": sens, "fold": fold, "model": c, "kind": "missing_in_mask",
                         "value": M.missing_in_mask(p[idx], ev[idx]), "n_mask": int(ev[idx].sum())})
    cells = ev & np.all([~np.isnan(p) for p in P.values()], axis=0)
    exp = "E2" if cfg.startswith("S_") else cfg
    unit_type = "pit" if cfg == "E2b" else ("pit" if cfg == "E4_D2toD3" else "station")
    lab = {"experiment": exp, "sensitivity": sens, "C_days": C}
    rows, diffs = score_cells(y, P, cells, wet, df.unit.to_numpy(object), {**lab, "unit_type": "pooled", "unit": "all"})
    blk = event_blocks(df, cells)
    for u in sorted(df.unit.unique()):
        cu = cells & (df.unit.to_numpy() == u)
        if cu.sum() == 0:
            continue
        r, _ = score_cells(y, P, cu, wet, blk, {**lab, "unit_type": unit_type, "unit": u})
        rows += r
    return pd.DataFrame(rows), pd.DataFrame(diffs), pd.DataFrame(errs), (df, y, P, cells)


def events_e2b(df, y, P, cells):
    rows = []
    for sid, idx in df.groupby("sid", sort=False).indices.items():
        if df.unit.iat[idx[0]] != "SP7":
            continue
        rain, ye = df.rain.to_numpy(float)[idx], np.where(cells[idx], y[idx], np.nan)
        first = np.flatnonzero(cells[idx])[0]
        evs = [e for e in SP.rain_events(rain, 1.0) if e[0] >= first]
        t = pd.DatetimeIndex(df.t.iloc[idx])
        for c, p in P.items():
            for r in M.event_metrics(ye, np.where(cells[idx], p[idx], np.nan), evs, 1.0, relative=False):
                rows.append({"experiment": "E2b", "unit": "SP7", "sid": sid, "model": c, "kind": "positive_event",
                             "event_start_utc": t[r["start"]], "captured": r["captured"],
                             "peak_time_err_h": r["peak_time_err_h"], "peak_err_kPa": r["peak_err_kPa"]})
    return rows


def events_e6(df, y, P, cells):
    rows, units = [], []
    for sid, idx in df.groupby("sid", sort=False).indices.items():
        ds, unit = df.dataset.iat[idx[0]], df.unit.iat[idx[0]]
        step_h, rel = STEP_H[ds], ds == "D2"
        rain = df.rain.to_numpy(float)[idx]
        all_ev = SP.rain_events(rain, step_h)
        n_eval, n_pos = M.frac_positive(y[idx], all_ev, step_h, rel)  # A5: whole observed series (PA-1 counts)
        cap_ok = n_eval > 0 and n_pos / n_eval < 0.8
        first = np.flatnonzero(cells[idx])
        evs = [e for e in all_ev if len(first) and e[0] >= first[0]]
        ye = np.where(cells[idx], y[idx], np.nan)
        t = pd.DatetimeIndex(df.t.iloc[idx])
        units.append({"sid": sid, "unit": unit, "n_events_evaluable_full": n_eval, "n_pos_full": n_pos,
                      "frac_pos_full": n_pos / n_eval if n_eval else np.nan, "capture_reported": cap_ok,
                      "n_events_after_calib": len(evs)})
        for c, p in P.items():
            pe = np.where(cells[idx], p[idx], np.nan)
            for r in M.event_rise_errors(ye, pe, evs, step_h):
                rows.append({"experiment": "E6", "unit": unit, "sid": sid, "model": c, "kind": "rain_event",
                             "event_start_utc": t[r["start"]], "rise_obs_kPa": r["rise_obs_kPa"],
                             "rise_pred_kPa": r["rise_pred_kPa"], "rise_err_kPa": r["rise_err_kPa"],
                             "peak_time_err_h": r["peak_time_err_h"]})
            if cap_ok:
                for r in M.event_metrics(ye, pe, evs, step_h, relative=rel):
                    rows.append({"experiment": "E6", "unit": unit, "sid": sid, "model": c, "kind": "positive_event",
                                 "event_start_utc": t[r["start"]], "captured": r["captured"],
                                 "peak_time_err_h": r["peak_time_err_h"], "peak_err_kPa": r["peak_err_kPa"]})
    return rows, units


def events_summary(ev):
    ev = ev.copy()
    for c in ("captured", "peak_err_kPa", "rise_err_kPa"):
        if c not in ev:
            ev[c] = np.nan
    ev["captured"] = ev.captured.astype(float)
    ev["model"] = ev.model.where(~ev.model.str.startswith("B3_"), "B3")  # B3 = mean over seeds via pooling of rows
    g = ev.groupby(["experiment", "kind", "unit", "model"])
    out = g.agg(n_events=("event_start_utc", "size"), capture_rate=("captured", "mean"),
                median_peak_time_err_h=("peak_time_err_h", "median"), median_abs_peak_time_err_h=("peak_time_err_h", lambda x: x.abs().median()),
                median_peak_err_kPa=("peak_err_kPa", "median"), median_rise_err_kPa=("rise_err_kPa", "median"),
                median_abs_rise_err_kPa=("rise_err_kPa", lambda x: x.abs().median())).reset_index()
    return out


def score_all():
    """Rebuild every output table from the prediction files present (called after each fitted config)."""
    SCORE.mkdir(parents=True, exist_ok=True)
    met, dif, err, ev, units = [], [], [], [], []
    plan = [("E2", C_MAIN, "main")] + [("E2", c, f"C{c}") for c in C_SENS] + [
        ("E2b", C_MAIN, "main"), ("E3", C_MAIN, "main"), ("E4_D2toD3", C_MAIN, "main"), ("E4_D3toD2", C_MAIN, "main"),
        ("S_rain127", C_MAIN, "rain_x1.27"), ("S_baro6", C_MAIN, "baro_clean6"), ("S_pF", C_MAIN, "pF_unclipped")]
    for cfg, C, sens in plan:
        if not (PRED / f"{cfg}.parquet").exists():
            continue
        m, d, e, r = cached(cfg, sens, lambda: score_one(cfg, C, sens))
        met.append(m), err.append(e)
        if sens == "main" and cfg in ("E2", "E2b", "E3", "E4_D2toD3", "E4_D3toD2"):
            dif.append(d)
        ev += r
    if (PRED / "E6.parquet").exists():
        r, units, e = cached("E6", "main", score_e6)
        ev += r
        err += e
    if met:
        write_csv(pd.concat(met, ignore_index=True), "pwp1_2_metrics.csv")
    if dif:
        write_csv(pd.concat(dif, ignore_index=True), "pwp1_2_paired_diff.csv")
    if ev:
        evd = pd.DataFrame(ev)
        write_csv(evd, "pwp1_2_events.csv")
        write_csv(events_summary(evd), "pwp1_2_events_summary.csv")
    if units:
        write_csv(pd.DataFrame(units), "pwp1_2_e6_units.csv")
    write_csv(pd.concat(err + [fit_errors()], ignore_index=True), "pwp1_2_errors.csv")
    write_csv(p1_params(), "pwp1_2_p1_params.csv")


def cached(cfg, sens, fn):
    """Score once per (config, sensitivity, number of B3 seed files); scores depend only on the prediction files."""
    n = 1 + sum((PRED / f"{cfg}__b3_s{s}.parquet").exists() for s in SEEDS[1:])
    p = SCORE / f"{cfg}__{sens}__b3x{n}.pkl"
    if p.exists():
        return pd.read_pickle(p)
    log("score", cfg, sens, f"b3 seeds {n}")
    r = fn()
    pd.to_pickle(r, p)
    free()
    return r


def score_one(cfg, C, sens):
    m, d, e, (df, y, P, cells) = score_config(cfg, C, sens)
    if cfg.startswith("E4"):
        m["experiment"] = d["experiment"] = cfg
    return m, d, e, events_e2b(df, y, P, cells) if cfg == "E2b" else []


def score_e6():
    err = []
    df = load_preds("E6")
    y, P, ev6, _ = calibrated(df, C_MAIN, CFG["E6"]["lo"], CFG["E6"]["hi"])
    cells = ev6 & np.all([~np.isnan(p) for p in P.values()], axis=0)
    for fold, idx in df.groupby("fold", sort=False).indices.items():
        for c, p in P.items():
            err.append(pd.DataFrame([{"config": "E6", "sensitivity": "main", "fold": fold, "model": c,
                                      "kind": "missing_in_mask", "value": M.missing_in_mask(p[idx], ev6[idx]),
                                      "n_mask": int(ev6[idx].sum())}]))
    r, units = events_e6(df, y, P, cells)
    return r, units, err


def manifests():
    for p in sorted(MAN.glob("*.json")):
        yield json.loads(p.read_text(encoding="utf-8"))


def fit_errors():
    rows = []
    for j in manifests():
        if "models" in j:
            p1 = j["models"]["P1"]
            rows.append({"config": j["config"], "sensitivity": "", "fold": j["fold"], "model": "P1", "kind": "max_nfev",
                         "value": int(p1["hit_max_nfev"]), "n_mask": np.nan, "nfev": p1["nfev"], "status": p1["status"]})
        for k, b in [(k, v) for k, v in (j.get("models", {}) | j).items() if str(k).startswith("B3_s")]:
            rows.append({"config": j["config"], "sensitivity": "", "fold": j["fold"], "model": k, "kind": "b3_runtime_s",
                         "value": round(b["seconds"], 1), "n_mask": np.nan, "epochs": b["epochs"]})
    return pd.DataFrame(rows)


def p1_params():
    rows = []
    for j in manifests():
        if "models" in j:
            p = j["models"]["P1"]
            rows.append({"config": j["config"], "fold": j["fold"], **p["params"], "fitted": "+".join(p["fitted"]),
                         "nfev": p["nfev"], "status": p["status"], "hit_max_nfev": p["hit_max_nfev"], "cost": p["cost"]})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- figures
COL = {"B0": "#8a8a85", "B1": "#eb6834", "B2": "#1baf7a", "B3": "#eda100", "P1": "#2a78d6"}
MARK = {"B0": "o", "B1": "s", "B2": "^", "B3": "D", "P1": "P"}


def _plot_ts(ax, t, y, P, cells, ylab):
    ax.plot(t, np.where(cells, y, np.nan), color="#111111", lw=1.6, label="đo", zorder=5)
    for m in MODELS:
        c = m if m != "B3" else "B3_17"
        ax.plot(t, np.where(cells, P[c], np.nan), color=COL[m], lw=1.0, label=m + (" (seed 17)" if m == "B3" else ""),
                ls="--" if m == "B0" else "-")
    ax.set_ylabel(ylab)
    ax.grid(alpha=0.25, lw=0.5)
    ax.legend(ncol=6, fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.12))
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)


def figures():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    met = pd.read_csv(OUT / "pwp1_2_metrics.csv")
    st = met[(met.experiment == "E2") & (met.sensitivity == "main") & (met.unit_type == "station")]
    # 1 SS by station
    piv = st.pivot(index="unit", columns="model", values="SS")
    fig, ax = plt.subplots(figsize=(11, 4.2))
    x = np.arange(len(piv))
    ax.axhline(0, color="#8a8a85", lw=1, ls="--")
    for k, m in enumerate(MODELS):
        ax.scatter(x + (k - 2) * 0.12, piv[m], s=36, color=COL[m], marker=MARK[m], label=m, zorder=3,
                   edgecolor="white", linewidth=0.6)
    ax.set_xticks(x, piv.index, rotation=45, ha="right")
    ax.set_ylabel("SS = 1 − RMSE/RMSE(B0)")
    ax.set_title("E2, C = 14 ngày: chỉ số kỹ năng theo trạm kiểm tra (THIRD_PARTY_SENSOR)", fontsize=10)
    ax.grid(axis="y", alpha=0.25, lw=0.5)
    ax.legend(ncol=5, frameon=False, fontsize=8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "pwp1_2_fig_ss_by_station.png", dpi=150)
    plt.close(fig)
    # 2 E2 station with median RMSE(P1); depth with most wet cells; first 90 days after the calibration window
    p1 = st[st.model == "P1"].sort_values(["RMSE", "unit"]).reset_index(drop=True)
    med = p1.unit.iloc[(len(p1) - 1) // 2]  # odd: the median; even: the lower of the two middle stations
    df = load_preds("E2")
    y, P, ev, _ = calibrated(df, C_MAIN, -100.0, 0.0)
    cells = ev & np.all([~np.isnan(p) for p in P.values()], axis=0)
    um = (df.unit == med).to_numpy()
    sub = df[um].assign(wet=(cells & (y > -10))[um])
    sub["depth"] = sub.sid.map(lambda s: PAIRS.loc[s, "z_v"])
    depth = sub.groupby("depth").wet.sum().sort_values(ascending=False, kind="stable").index[0]
    sid = sub[sub.depth == depth].groupby("sid").wet.sum().sort_values(ascending=False, kind="stable").index[0]
    idx = np.flatnonzero(df.sid.to_numpy() == sid)
    t = pd.DatetimeIndex(df.t.iloc[idx])
    start = pd.Timestamp(df.day0.iat[idx[0]], tz="UTC") + pd.Timedelta(days=C_MAIN)
    w = idx[np.asarray((t >= start) & (t < start + pd.Timedelta(days=90)))]
    fig, ax = plt.subplots(figsize=(11, 4.2))
    _plot_ts(ax, pd.DatetimeIndex(df.t.iloc[w]), y[w], {c: p[w] for c, p in P.items()}, cells[w], "sức hút (kPa, cắt −100)")
    ax.set_title(f"E2 {sid} (trạm có RMSE(P1) trung vị), 90 ngày đầu sau cửa sổ hiệu chuẩn", fontsize=10, pad=24)
    fig.tight_layout()
    fig.savefig(OUT / "pwp1_2_fig_ts_median.png", dpi=150)
    plt.close(fig)
    # 3 E2b SP7: the 90-day window with the most observed positive events
    df = load_preds("E2b")
    y, P, ev, _ = calibrated(df, C_MAIN, -90.0, 50.0)
    cells = ev & np.all([~np.isnan(p) for p in P.values()], axis=0)
    evs = pd.read_csv(OUT / "pwp1_2_events.csv", parse_dates=["event_start_utc"])
    starts = pd.DatetimeIndex(evs[(evs.experiment == "E2b") & (evs.model == "P1")].event_start_utc).sort_values()
    counts = [((starts >= s) & (starts < s + pd.Timedelta(days=90))).sum() for s in starts]
    s0 = starts[int(np.argmax(counts))]
    idx = np.flatnonzero(df.unit.to_numpy() == "SP7")
    t = pd.DatetimeIndex(df.t.iloc[idx])
    w = idx[np.asarray((t >= s0) & (t < s0 + pd.Timedelta(days=90)))]
    fig, ax = plt.subplots(figsize=(11, 4.2))
    _plot_ts(ax, pd.DatetimeIndex(df.t.iloc[w]), y[w], {c: p[w] for c, p in P.items()}, cells[w], "áp lực (kPa)")
    ax.axhline(0.5, color="#555555", lw=0.6, ls=":")
    ax.set_title(f"E2b SP7, 90 ngày có nhiều đợt dương nhất ({max(counts)} đợt), từ {s0.date()}", fontsize=10, pad=24)
    fig.tight_layout()
    fig.savefig(OUT / "pwp1_2_fig_ts_e2b_sp7.png", dpi=150)
    plt.close(fig)
    return {"ts_median_station": med, "ts_median_series": sid, "ts_median_depth_cm": float(depth),
            "e2b_sp7_window_start": str(s0), "e2b_sp7_window_n_pos": int(max(counts))}


# ---------------------------------------------------------------- gate, environment
def gate(run_sha, b3_info, fig_info):
    met = pd.read_csv(OUT / "pwp1_2_metrics.csv")
    e2 = met[(met.experiment == "E2") & (met.sensitivity == "main") & (met.unit_type == "pooled")].set_index("model")
    r = e2.RMSE
    c1a = bool(e2.at["P1", "SS_ci_2.5"] > 0)
    c1b = bool(r["P1"] < r["B1"])
    ratio = float(r["P1"] / min(r["B2"], r["B3"]))
    c2 = bool(ratio <= 1.10)
    g = {"milestone": "pwp1_2", "step": "PA-2", "experiment": "E2", "C_days": C_MAIN,
         "verdict": "VALUABLE" if (c1a and c1b and c2) else "NOT_VALUABLE",
         "conditions": {
             "1a_SS_P1_ci_2.5_gt_0": {"SS_P1": float(e2.at["P1", "SS"]), "ci_2.5": float(e2.at["P1", "SS_ci_2.5"]),
                                      "ci_97.5": float(e2.at["P1", "SS_ci_97.5"]), "pass": c1a},
             "1b_RMSE_P1_lt_B1": {"RMSE_P1": float(r["P1"]), "RMSE_B1": float(r["B1"]), "pass": c1b},
             "2_RMSE_P1_le_1.10_min_B2_B3": {"RMSE_B2": float(r["B2"]), "RMSE_B3": float(r["B3"]), "ratio": ratio,
                                             "pass": c2}},
         "rmse_kpa": {m: float(r[m]) for m in MODELS}, "n_cells": int(e2.at["P1", "n_cells"]),
         "n_b3_seeds": int(e2.at["B3", "n_b3_seeds"]), "b3": b3_info, "figures": fig_info,
         "plan_commit_shas": PLAN_SHAS, "run_commit_sha": run_sha, "provenance": PROV,
         "note": "P1 in E2 is a Van Genuchten curve with an offset (a = 0). Experimental prototype; not an operational "
                 "system; no landslide forecast or warning claim."}
    write_json(g, OUT / "pwp1_2_gate_result.json")
    return g


def environment(run_sha, t0, hashes, b3_info):
    import matplotlib
    import pyarrow
    import scipy
    import sklearn
    import torch
    env = {"milestone": "pwp1_2", "started_utc": t0, "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
           "python": sys.version, "platform": platform.platform(),
           "packages": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                        "scikit-learn": sklearn.__version__, "torch": torch.__version__, "pyarrow": pyarrow.__version__,
                        "matplotlib": matplotlib.__version__},
           "cuda": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
           "cudnn": torch.backends.cudnn.version(), "run_commit_sha": run_sha, "plan_commit_shas": PLAN_SHAS,
           "input_sha256": hashes, "b3": b3_info, "n_boot": N_BOOT, "boot_seed": BOOT_SEED, "provenance": PROV}
    write_json(env, OUT / "pwp1_2_environment.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", nargs="*", default=[], help="configs to refit (after a code fix)")
    a = ap.parse_args()
    t0 = dt.datetime.now(dt.timezone.utc).isoformat()
    for d in (PRED, MAN, SCORE, CK):
        d.mkdir(parents=True, exist_ok=True)
    run_sha = git("rev-parse", "HEAD")
    if git("status", "--porcelain", "experiments/pwp", "tests/pwp"):
        log("WARNING: uncommitted changes under experiments/pwp or tests/pwp")
    hashes = check_inputs()
    for cfg in ORDER:  # pass 1: every config, B3 seed 17
        if cfg in a.force:
            for p in list(PRED.glob(f"{cfg}*.parquet")) + list(MAN.glob(f"{cfg}__*.json")) + list(SCORE.glob(f"{cfg}__*.pkl")) + list(CK.glob(f"{cfg}__*")):
                p.unlink()
        if not (PRED / f"{cfg}.parquet").exists():
            fit_config(cfg, hashes)
            score_all()
    t17 = b3_seconds(17)
    three = 3 * t17 <= B3_CAP_S
    log(f"B3 seed 17 total {t17 / 3600:.2f} h; 3 seeds projected {3 * t17 / 3600:.2f} h -> {'3 seeds' if three else 'seed 17 only'}")
    if three:  # pass 2
        for cfg in ORDER:
            for seed in SEEDS[1:]:
                if not (PRED / f"{cfg}__b3_s{seed}.parquet").exists():
                    fit_config_b3(cfg, seed)
    score_all()
    b3_info = {"seed17_total_s": t17, "projected_3_seeds_s": 3 * t17, "cap_s": B3_CAP_S,
               "seeds_used": SEEDS if three else [17], "total_s_all_seeds": sum(b3_seconds(s) for s in SEEDS)}
    fig_info = figures()
    g = gate(run_sha, b3_info, fig_info)
    environment(run_sha, t0, hashes, b3_info)
    log("verdict", g["verdict"], json.dumps(g["conditions"]))


if __name__ == "__main__":
    main()
