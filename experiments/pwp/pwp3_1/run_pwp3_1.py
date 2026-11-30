"""pwp3_1 runner: pretraining on the simulation corpus, G-sim, development on D2/D3/D4, selection, G-dev, freeze
(experiments/pwp/pwp3_0/pwp3_0_plan.md, sections 3-5).

KHÁM PHÁ: D2/D3/D4 were seen in PA-2 and pwp2_1, so every number here is exploratory development evidence. Simulated
records are SIMULATED_SENSOR (code checks only), field records THIRD_PARTY_SENSOR. Research prototype; no forecast or
landslide-warning claim. Nothing under results/pwp1_*, results/pwp2_*, src/iot/simulator/ or satelite_data/ is written.
Run once from the repo root, after build_sim_corpus.py:
    .venv/Scripts/python.exe experiments/pwp/pwp3_1/run_pwp3_1.py 2>&1 | tee results/pwp3_1/pwp3_1_run.log
Resume after a shutdown: run the same command again (use `tee -a` to keep the log). Checkpoints in results/pwp3_1/work/:
each simulation seed (AK_s*.pt/.json, AZ_s*.pt/.json), each G-sim scenario (gsim_rows.json), each D2 fold (d2_<station>.pkl)
and D3/D4 (d34.pkl). Work in progress inside one step (one seed, one fold) is redone; everything is seeded.
"""
import datetime as dt
import gc
import hashlib
import json
import pickle
import platform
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
from experiments.pwp.pwp1_2 import run_pwp1_2 as R  # noqa: E402
from experiments.pwp.pwp1_3 import run_pwp1_3 as R3  # noqa: E402
from experiments.pwp.pwp2_1 import run_pwp2_1 as R21  # noqa: E402
from experiments.pwp.pwp2_1 import windows as W  # noqa: E402
from experiments.pwp.pwp3_1 import build_sim_corpus as B  # noqa: E402
from experiments.pwp.pwp3_1 import models_sim2real as A  # noqa: E402

OUT, SIM = Path("results/pwp3_1"), Path("results/pwp3_1/sim")
WORK = OUT / "work"
FREEZE = Path("models/pwp3")
PLAN = Path("experiments/pwp/pwp3_0/pwp3_0_plan.md")
PLAN_COMMIT, PLAN_SHA256 = "1aa55cea46dbb54945b0fbab98a0b1e3be413b66", "d1e35aca5e585fb57e2054671f77f555e02b0e39f5d33df196631a676dec8084"
KS, K_SEL, K_GSIM = [2, 3, 5, 7, 14], 7, 14
EVAL_START = 90 * W.DAY
MIN_DAYS = 30
GSIM_RMSE, GSIM_EVAL_EVERY_H = 5.0, 24
TIE_KPA = 1.0
VARIANTS = ["A-K", "A-RK", "A-Z"]  # simplicity order (plan 5)
GRU_MODELS = ["NoSim", "A-K", "A-RK", "A-Z"]
MODELS = ["B0", "B1"] + GRU_MODELS
ORACLES = ["B1", "NoSim", "A-K", "A-RK", "A-Z"]
REF = {"pa2_cells": 31.560450706345076, "common_cells": 32.438923318686975, "n_common": 2940310}  # pwp2_1 csv values
REL_TOL = 1e-3
FLAG = {"D2": 1.0, "D3": 0.0, "D4": 0.0}  # D2 Teros 21 (MPS type); D3/D4 pressure transducers taken as tensiometer type (D4)
ERRORS = []
SMOKE = __import__("os").environ.get("PWP3_SMOKE") == "1"  # code test on the pilot corpus; never reported
if SMOKE:
    OUT, SIM = Path("results/pwp3_1/smoke"), Path("results/pwp3_1/sim_pilot")
    WORK, FREEZE = OUT / "work", OUT / "models"
    A.SEEDS, A.SIM_EPOCH, A.REAL_EPOCH, A.MAX_EPOCHS, A.FT_EPOCHS, A.VAL_N, A.NM_MAXFEV = [17], 20000, 5000, 2, 1, 5000, 3


def log(*a):
    R.log(*a)


def write_csv(df, name):
    df.to_csv(OUT / name, index=False, lineterminator="\n")


def write_json(obj, path):
    R.write_json(obj, path)


def err(kind, where, value=""):
    ERRORS.append({"kind": kind, "where": where, "value": value})


# ---------------------------------------------------------------- inputs and reproduction
def check_inputs():
    if R.sha256(PLAN) != PLAN_SHA256:
        raise SystemExit("plan SHA256 changed")
    hashes = R21.check_inputs()
    man = json.loads((SIM / "pwp3_1_sim_manifest.json").read_text(encoding="utf-8"))
    for p, h in man["files"].items():
        if R.sha256(p) != h:
            raise SystemExit(f"SHA256 mismatch: {p} (sim manifest)")
    hashes[(SIM / "pwp3_1_sim_manifest.json").as_posix()] = {"sha256": R.sha256(SIM / "pwp3_1_sim_manifest.json"),
                                                            "reference": "files checked one by one", "match": True}
    return hashes, man


def d2_folds():
    return R3.pa2_folds("E2")


COLS = ["sid", "unit", "dataset", "fold", "t", "y", "mask_base", "b0_mean", "B0", "B1", "P1"]


def d2_fold_df(fold):
    return pq.read_table(R.OUT / "preds" / "E2.parquet", columns=COLS, filters=[("fold", "=", fold)]).to_pandas()


def d2_cells(sl, vwc):
    t = pd.DatetimeIndex(sl.t)
    y = sl.y.to_numpy(float)
    day0 = W.day0_of(t, y, vwc)
    cells = sl.mask_base.to_numpy() & np.asarray(t >= day0 + EVAL_START) & ~np.isnan(sl.P1.to_numpy(float))
    return t, y, day0, cells


def repro():
    """(1) pwp2_1 repro() on the PA-2 cell set; (2) B1 W-fix(14) K on the common cells after day 90 (pwp2_1 code path)."""
    rows = R21.repro()
    out = []
    v1 = [r for r in rows if r["check"] == "RMSE_pooled_B1_WFIX14_K_pwp2_1_code"][0]["rerun"]
    out.append({"check": "B1_WFIX14_K_pa2_cells", "reference": REF["pa2_cells"], "rerun": v1,
                "rel_diff": abs(v1 - REF["pa2_cells"]) / REF["pa2_cells"]})
    sse = n = 0
    for fold in d2_folds():
        df = d2_fold_df(fold)
        for sid, sl in R3.by_sid(df):
            t, y, day0, cells = d2_cells(sl, R.base(sid).vwc)
            if cells.sum() < MIN_DAYS * 144:
                continue
            u, _ = W.calib_K(sl.B1.to_numpy(float), y, W.w_fix(day0, 14).mask(t), float(sl.b0_mean.iat[0]))
            u = MD.clip_pred(u, *A.LIM)
            sse += float(np.sum((u[cells] - y[cells]) ** 2))
            n += int(cells.sum())
        R._SER.clear(); R._GRID.clear()
    v2 = float(np.sqrt(sse / n))
    out.append({"check": "B1_WFIX14_K_common_cells_day90", "reference": REF["common_cells"], "rerun": v2,
                "rel_diff": abs(v2 - REF["common_cells"]) / REF["common_cells"]})
    out.append({"check": "n_common_cells", "reference": REF["n_common"], "rerun": n, "rel_diff": abs(n - REF["n_common"]) / REF["n_common"]})
    for r in out:
        r["pass"] = r["rel_diff"] < REL_TOL if r["check"] != "n_common_cells" else r["rel_diff"] == 0
    return out


# ---------------------------------------------------------------- simulation banks
def sim_tables():
    cols = pd.read_csv(SIM / "pwp3_1_sim_columns.csv")
    runs = pd.read_csv(SIM / "pwp3_1_sim_runs.csv")
    cols = cols.merge(runs[["col", "status", "hyst_used", "twin_status"]], on="col")
    return cols[cols.status == "OK"].reset_index(drop=True)


def soil_vec(row, depth):
    L = "bot" if (row.layered and depth > row.boundary_cm) else "top"
    return [getattr(row, f"{L}_thr"), getattr(row, f"{L}_ths"), np.log10(getattr(row, f"{L}_alpha")),
            getattr(row, f"{L}_n"), np.log10(getattr(row, f"{L}_Ks_cm_day"))]


def sim_bank(cols, dev, scenario="full"):
    """Preallocated GPU bank of every series (6 depths) of the given columns (rows of sim_tables)."""
    import torch
    nser, n = 6 * len(cols), B.N_OUT
    bank = A.Bank(7)
    bank.dev = dev
    bank.v = torch.empty(nser * n, dtype=torch.float32, device=dev)
    bank.y = torch.empty(nser * n, dtype=torch.float32, device=dev)
    bank.r = torch.empty(len(cols) * n, 4, dtype=torch.float32, device=dev)
    meta = []
    for i, row in enumerate(cols.itertuples()):
        df = pq.read_table(SIM / f"col_{row.col:04d}.parquet").to_pandas()
        bank.r[i * n:(i + 1) * n] = torch.tensor(A.rain_sums(df.rain_mm.to_numpy()[:n], 1), dtype=torch.float32)
        for j, (d, g) in enumerate(df.groupby("depth_cm", sort=True)):
            s = 6 * i + j
            v, y = scenario_xy(g, scenario)
            bank.v[s * n:(s + 1) * n] = torch.tensor(v, dtype=torch.float32)
            bank.y[s * n:(s + 1) * n] = torch.tensor(y, dtype=torch.float32)
            meta.append((s * n, i * n, n, 1, float(d), float(g.sensor_type.iat[0]), *soil_vec(row, d)))
        if i % 100 == 0:
            log(f"sim bank {scenario}: column {i}/{len(cols)}")
    m = np.array(meta)
    bank.voff = torch.tensor(m[:, 0], dtype=torch.long, device=dev)
    bank.roff = torch.tensor(m[:, 1], dtype=torch.long, device=dev)
    bank.len = torch.tensor(m[:, 2], dtype=torch.long, device=dev)
    bank.k = torch.tensor(m[:, 3], dtype=torch.long, device=dev)
    bank.stat = torch.tensor(m[:, 4:], dtype=torch.float32, device=dev)
    return bank


SCEN = {"clean": [], "+offset": ["e_offset"], "+gain": ["e_gain"], "+noise": ["e_noise"], "+drift": ["e_drift"],
        "+psi_sensor": [], "full": ["e_offset", "e_gain", "e_noise", "e_drift"]}


def scenario_xy(g, sc):
    """VWC and target of one series under a scenario: clean = theta_true and clip(psi_true); +x adds one VWC error
    component; +psi_sensor uses the sensor target; full = vwc_obs and the sensor target. *_nohyst: twin run."""
    if sc.endswith("_nohyst"):
        return g.theta_nohyst.to_numpy(float), np.clip(g.psi_nohyst_kPa.to_numpy(float), *A.LIM)
    if sc == "full":
        return g.vwc_obs.to_numpy(float), g.target_kPa.to_numpy(float)
    v = g.theta_true.to_numpy(float) + sum(g[c].to_numpy(float) for c in SCEN[sc])
    y = g.target_kPa.to_numpy(float) if sc == "+psi_sensor" else np.clip(g.psi_true_kPa.to_numpy(float), *A.LIM)
    return v, y


def soil_bounds_starts(cols):
    z = np.array([soil_vec(r, d) for r in cols[cols.split == "train"].itertuples() for d in B.DEPTHS])
    starts = np.array([[thr, ths, np.log10(a), n, np.log10(ks)] for thr, ths, a, n, ks in B.CP.values()])
    return z.min(0), z.max(0), starts


def train_sim(cols, dev):
    """A-K (8 inputs) and A-Z (13 inputs), 5 seeds each; early stopping on fixed hold-out samples. Checkpoint: each
    seed is saved as soon as it is trained (work/AK_s17.pt + .json); a restart skips saved seeds. The validation and
    normalisation samples are drawn before the loop with a fixed generator, so skipping seeds changes nothing."""
    import torch
    paths = {(v, s): WORK / f"{v}_s{s}.pt" for v in ("AK", "AZ") for s in A.SEEDS}
    done = lambda k: paths[k].exists() and paths[k].with_suffix(".json").exists()  # noqa: E731
    out, info = {}, {}
    banks = None
    for v, n_in in (("AK", len(A.FEATS)), ("AZ", len(A.FEATS) + len(A.SOIL))):
        for s in A.SEEDS:
            key = (v, s)
            if done(key):
                out[key] = A.load_net(paths[key], dev)
                info[f"{v}_s{s}"] = json.loads(paths[key].with_suffix(".json").read_text())
                continue
            if banks is None:
                tr = sim_bank(cols[cols.split == "train"], dev)
                ho = sim_bank(cols[cols.split == "holdout"], dev)
                gen = torch.Generator(device="cpu").manual_seed(17)
                pool = A.Pool(tr, sids=torch.arange(tr.stat.shape[0], device=dev))
                vs, vt = A.Pool(ho, sids=torch.arange(ho.stat.shape[0], device=dev)).draw(A.VAL_N, gen)
                ns, nt = pool.draw(A.VAL_N, gen)
                banks = (tr, ho)
            torch.manual_seed(s)
            net = A.make_net(n_in).to(dev)
            A.set_norm(net, tr, ns, nt)
            net, hist = A.fit(net, pool, (vs, vt, ho), A.MAX_EPOCHS, A.LR, A.SIM_EPOCH, s, log=log, tag=v)
            rec = {"val_rmse_history_kPa": hist, "epochs": len(hist),
                   "check": A.check_inputs(net, A.FEATS + (A.SOIL if v == "AZ" else []))}
            assert rec["check"]["ok"]
            A.save_net(net, paths[key])
            write_json(rec, paths[key].with_suffix(".json"))
            out[key], info[f"{v}_s{s}"] = net, rec
    if banks is not None:
        del banks, tr, ho, pool
        gc.collect(); torch.cuda.empty_cache()
    write_json(info, WORK / "sim_fit.json")
    return out, info


# ---------------------------------------------------------------- G-sim and the mechanism decomposition
def sim_eval(nets, cols, dev, scenario, only=None):
    """A-K, k = 14 days from hour 0; cells = hours >= day 90, one every 24 h, with a target. Pooled RMSE (kPa)."""
    import torch
    c = cols[cols.split == "holdout"]
    if only is not None:
        c = c[only(c)]
    if not len(c):
        return np.nan, 0
    bank = sim_bank(c.reset_index(drop=True), dev, scenario)
    win = np.arange(0, K_GSIM * 24)
    ev = np.arange(90 * 24, B.N_OUT, GSIM_EVAL_EVERY_H)
    t1 = np.r_[win, ev]
    ns = bank.stat.shape[0]
    ys = bank.y.view(ns, B.N_OUT)[:, torch.as_tensor(t1, device=dev)].cpu().numpy()
    P = A.predict(nets, bank, np.repeat(np.arange(ns), len(t1)), np.tile(t1, ns)).reshape(ns, len(t1))
    w = np.r_[np.ones(len(win), bool), np.zeros(len(ev), bool)]
    sse = n = 0
    for s_ in range(ns):
        u, _ = A.calib_K(P[s_], ys[s_], w)
        e = np.clip(u, *A.LIM)[~w] - ys[s_, ~w]
        sse += float(np.nansum(e ** 2))
        n += int((~np.isnan(e)).sum())
    del bank
    gc.collect(); torch.cuda.empty_cache()
    return float(np.sqrt(sse / n)), n


def g_sim(nets_ak, cols, dev):
    path = WORK / "gsim.json"
    if path.exists():
        return json.loads(path.read_text())
    part = WORK / "gsim_rows.json"  # checkpoint: one row per finished scenario
    rows = json.loads(part.read_text()) if part.exists() else []
    hy = lambda c: (c.hyst_used == True) & (c.twin_status == "OK")  # noqa: E712,E731
    todo = [("holdout", sc, None) for sc in SCEN] + [("holdout hysteresis columns with twin", sc, hy)
                                                     for sc in ("clean", "clean_nohyst")]
    for subset, sc, only in todo:
        name = sc.replace("clean_nohyst", "clean, twin without hysteresis")
        if any(r["subset"] == subset and r["scenario"] == name for r in rows):
            continue
        r, n = sim_eval(nets_ak, cols, dev, sc, only)
        rows.append({"subset": subset, "scenario": name, "RMSE_kPa": r, "n_cells": n})
        write_json(rows, part)
        log("sim eval", subset, sc, r)
    d = {r["scenario"]: r["RMSE_kPa"] for r in rows if r["subset"] == "holdout"}
    g = {"rule": f"A-K k={K_GSIM}: RMSE(noise off) < {GSIM_RMSE} kPa and RMSE(full noise) > RMSE(noise off)",
         "rmse_noise_off": d["clean"], "rmse_full": d["full"],
         "check1_pass": bool(d["clean"] < GSIM_RMSE), "check2_pass": bool(d["full"] > d["clean"]),
         "eval_cells": f"hold-out columns, hours >= day 90 every {GSIM_EVAL_EVERY_H} h (code check, D-gsim)", "rows": rows}
    g["pass"] = g["check1_pass"] and g["check2_pass"]
    write_json(g, path)
    return g


# ---------------------------------------------------------------- real banks
def real_series():
    """(pair id, dataset, unit) of every development series: D2 E2 (53), D3 E2b (8), D4 Sitka (2)."""
    out = [(e["pair_id"], "D2", e["station"]) for e in R.SPL["E2"]["series"]]
    out += [(e["pair_id"], "D3", e["station"]) for e in R.SPL["E2b"]["series"]]
    out += [(p, "D4", "Sitka") for p in R.PAIRS.index[R.PAIRS.dataset == "D4"]]
    return out


def real_bank(dev):
    bank = A.Bank(2)
    idx = {}
    for pid, ds, unit in real_series():
        s = R.base(pid)
        k = SP.bins_per_hour(s.step_h)
        y = np.clip(s.target, *A.LIM)
        idx[pid] = bank.add(s.vwc, y, k, (s.depth_cm, FLAG[ds]), rain=s.rain)
        R._SER.clear(); R._GRID.clear()
    bank.to_device(dev)
    return bank, idx


def pool_of(bank, idx, pids, cap=None, seed=17):
    """Whole-hour bins with a valid training target of the given series (k = bins per hour)."""
    import torch
    S, T = [], []
    y = bank.y.cpu().numpy()
    for p in pids:
        sid = idx[p]
        off, _, n, k = [int(x) for x in bank.meta[sid][:4]]
        t = np.arange(0, n, k)
        t = t[~np.isnan(y[off + t])]
        S.append(np.full(len(t), sid)); T.append(t)
    s, t = np.concatenate(S), np.concatenate(T)
    if cap and len(s) > cap:
        i = np.random.default_rng(seed).choice(len(s), cap, replace=False)
        s, t = s[i], t[i]
    return torch.tensor(s, dtype=torch.long, device=bank.dev), torch.tensor(t, dtype=torch.long, device=bank.dev)


def train_real(bank, idx, nosim_train, nosim_val, ark_train, ak_nets, tag):
    """NoSim: from scratch on nosim_train, early stopping on nosim_val (a station left out of its training, as B3 of
    PA-2). A-RK: each A-K seed fine-tuned on ark_train (= nosim_train + the validation station), 10 epochs, no early
    stopping."""
    import copy
    import torch
    s, t = pool_of(bank, idx, nosim_train)
    vs, vt = pool_of(bank, idx, nosim_val, cap=50_000)
    rs, rt = pool_of(bank, idx, ark_train)
    nos, ark = [], []
    for i, seed in enumerate(A.SEEDS):
        torch.manual_seed(seed)
        net = A.make_net(len(A.FEATS)).to(bank.dev)
        A.set_norm(net, bank, s, t)
        nos.append(A.fit(net, A.Pool(bank, s, t), (vs, vt), A.MAX_EPOCHS, A.LR, A.REAL_EPOCH, seed, log=log,
                         tag=f"NoSim {tag}")[0])
        ft = copy.deepcopy(ak_nets[i])
        ft.gru.flatten_parameters()
        ark.append(A.fit(ft, A.Pool(bank, rs, rt), None, A.FT_EPOCHS, A.FT_LR, A.REAL_EPOCH, seed, log=log,
                         tag=f"A-RK {tag}")[0])
    return nos, ark


# ---------------------------------------------------------------- scoring one series
class Acc:
    def __init__(self):
        self.n, self.sse = 0, {}

    def add(self, key, e):
        self.sse[key] = self.sse.get(key, 0.0) + float(np.sum(e ** 2))


def score_series(ds, unit, pid, sid, bank, t, y, vwc, cells, day0, raw_b, b_empty_b1, nets, zinfo):
    """Every model x k on the common cells of one series. raw_b = {'B0': raw, 'B1': raw}. Returns (Acc, rows)."""
    acc = Acc()
    acc.n = int(cells.sum())
    yc = y[cells]
    win14 = W.w_fix(day0, max(KS)).mask(t)
    need = np.flatnonzero(cells | win14)
    raw = {}
    for m in ("NoSim", "A-K", "A-RK"):
        r = np.full(len(t), np.nan)
        r[need] = A.predict(nets[m], bank, sid, need)
        raw[m] = r
    bempty = {"B0": 0.0, "B1": b_empty_b1, "NoSim": 0.0, "A-K": 0.0, "A-RK": 0.0, "A-Z": 0.0}
    rows = []
    z_lo, z_hi, starts = zinfo
    zk = {}
    for k in KS:
        win = W.w_fix(day0, k).mask(t)
        wh = np.flatnonzero(win & np.asarray((t.minute == 0) & (t.second == 0)))  # A-Z search on whole hours (D-az)
        z, fobj, nev = A.az_search(nets["A-Z"], bank, sid, wh, y[wh], z_lo, z_hi, starts)
        zk[k] = z
        if np.isnan(fobj):
            err("AZ_EMPTY_WINDOW", f"{pid} k={k}", len(wh))
        r = np.full(len(t), np.nan)
        r[need] = A.predict(nets["A-Z"], bank, sid, need, np.r_[bank.stat[sid].cpu().numpy()[:2], z])
        for m in MODELS:
            rr = r if m == "A-Z" else raw_b[m] if m in raw_b else raw[m]
            u, b = A.calib_K(rr, y, win, bempty[m])
            u = np.clip(u, *A.LIM)[cells]
            if np.isnan(u).any():
                err("NAN_ON_COMMON_CELLS", f"{pid} {m} k={k}", int(np.isnan(u).sum()))
                raise SystemExit(f"NaN prediction on common cells: {pid} {m} k={k}")  # A2
            acc.add((m, k), u - yc)
            rows.append({"dataset": ds, "unit": unit, "sid": pid, "model": m, "k": k, "offset_b": b,
                         "n_window_cells": int((win & ~np.isnan(y) & ~np.isnan(rr)).sum()),
                         "az_objective": fobj if m == "A-Z" else np.nan, "az_nfev": nev if m == "A-Z" else np.nan,
                         **({f"z_{n}": v for n, v in zip(A.SOIL, z)} if m == "A-Z" else {})})
        if k == K_SEL:
            raw["A-Z"] = r
    for m in ORACLES:
        rr = raw_b["B1"] if m == "B1" else raw[m]
        u, _ = A.calib_K(rr, y, cells, bempty[m])
        acc.add((m, "oracle"), np.clip(u, *A.LIM)[cells] - yc)
    return acc, rows


# ---------------------------------------------------------------- development runs
def run_d2(bank, idx, nets_sim, zinfo):
    folds = d2_folds()
    stations = sorted(folds)
    accs, rows, series = [], [], []
    by_station = {}
    for pid, ds, unit in real_series():
        by_station.setdefault(unit if ds == "D2" else ds, []).append(pid)
    other = by_station["D3"] + by_station["D4"]
    for fold in (folds[:1] if SMOKE else folds):
        cache = WORK / f"d2_{fold}.pkl"
        if cache.exists():
            a, r, se = pickle.loads(cache.read_bytes())
            accs += a; rows += r; series += se
            continue
        t0 = time.time()
        val = SP.next_alpha(fold, stations)
        train = [p for st in stations if st not in (fold, val) for p in by_station[st]] + other
        nos, ark = train_real(bank, idx, train, by_station[val], train + by_station[val], nets_sim["A-K"], fold)
        nets = {"NoSim": nos, "A-RK": ark, "A-K": nets_sim["A-K"], "A-Z": nets_sim["A-Z"]}
        df = d2_fold_df(fold)
        fa, fr, fs = [], [], []
        for pid, sl in R3.by_sid(df):
            s = R.base(pid)
            t, y, day0, cells = d2_cells(sl, s.vwc)
            excl = int(cells.sum()) < MIN_DAYS * 144
            fs.append({"dataset": "D2", "unit": fold, "sid": pid, "day0": day0, "n_cells": int(cells.sum()), "excluded": excl})
            if not excl:
                a, r = score_series("D2", fold, pid, idx[pid], bank, t, y, s.vwc, cells, day0,
                                    {"B0": sl.B0.to_numpy(float), "B1": sl.B1.to_numpy(float)}, float(sl.b0_mean.iat[0]), nets, zinfo)
                a.unit = fold
                fa.append(a); fr += r
            R._SER.clear(); R._GRID.clear()
        cache.write_bytes(pickle.dumps((fa, fr, fs)))
        accs += fa; rows += fr; series += fs
        log(f"D2 fold {fold}: {len(fa)} series scored, {time.time() - t0:.0f} s")
        del nets, nos, ark, df
        gc.collect()
    return accs, rows, series


def run_d34(bank, idx, nets_sim, zinfo):
    """D3, D4 (report only): NoSim and A-RK trained on all of D2 (validation station Adjuntas for NoSim early stopping,
    as E4 of PA-1); B1 (A7) refitted on the other series of the same dataset."""
    cache = WORK / "d34.pkl"
    if cache.exists():
        return pickle.loads(cache.read_bytes())
    ser = real_series()
    d2 = [p for p, ds, _ in ser if ds == "D2"]
    val = [p for p, ds, u in ser if ds == "D2" and u == "Adjuntas"]
    nos, ark = train_real(bank, idx, [p for p in d2 if p not in val], val, d2, nets_sim["A-K"], "allD2")
    nets = {"NoSim": nos, "A-RK": ark, "A-K": nets_sim["A-K"], "A-Z": nets_sim["A-Z"]}
    accs, rows, series = [], [], []
    for ds in ("D3", "D4"):
        pids = [(p, u) for p, d, u in ser if d == ds]
        for pid, unit in pids:
            clip = lambda yy, tt: np.clip(yy, *A.LIM)  # noqa: E731
            s = R.tgt(R.base(pid), clip)
            others = [R.tgt(R.base(p), clip) for p, _ in pids if p != pid]
            b1 = MD.B1().fit(others)
            b_mean = float(np.mean(np.concatenate([o.target[F.hour_mask(o) & ~np.isnan(o.target)] for o in others])))
            t, y = pd.DatetimeIndex(s.t), s.target
            day0 = W.day0_of(t, y, s.vwc)
            cells = F.eval_mask(s, np.ones(len(s), bool)) & np.asarray(t >= day0 + EVAL_START) & ~np.isnan(F.series_S(s))
            min_cells = MIN_DAYS * 24 * SP.bins_per_hour(s.step_h)
            excl = int(cells.sum()) < min_cells
            series.append({"dataset": ds, "unit": unit, "sid": pid, "day0": day0, "n_cells": int(cells.sum()), "excluded": excl})
            if not excl:
                a, r = score_series(ds, unit, pid, idx[pid], bank, t, y, s.vwc, cells, day0,
                                    {"B0": np.full(len(s), b_mean), "B1": b1.predict(s)}, b_mean, nets, zinfo)
                a.unit = unit
                accs.append(a); rows += r
            R._SER.clear(); R._GRID.clear()
    res = (accs, rows, series)
    cache.write_bytes(pickle.dumps(res))
    return res


# ---------------------------------------------------------------- tables, selection, gate
def metric_table(ds, accs):
    units = sorted({a.unit for a in accs})
    keys = [(m, k) for m in MODELS for k in KS] + [(m, "oracle") for m in ORACLES]
    n = np.array([sum(a.n for a in accs if a.unit == u) for u in units], float)
    sse = np.array([[sum(a.sse[key] for a in accs if a.unit == u) for key in keys] for u in units])
    rm = np.sqrt(sse.sum(0) / n.sum())
    bs = M.block_bootstrap(list(range(len(units))), lambda pick: np.sqrt(sse[pick].sum(0) / n[pick].sum()),
                           n_boot=R.N_BOOT, seed=R.BOOT_SEED)
    rows = []
    for i, (m, k) in enumerate(keys):
        lo, hi = M.ci95(bs[:, i])
        rows.append({"dataset": ds, "model": m, "k": k, "RMSE": float(rm[i]), "RMSE_ci_2.5": lo, "RMSE_ci_97.5": hi,
                     "n_cells": int(n.sum()), "n_series": len(accs), "n_units": len(units),
                     "role": "oracle" if k == "oracle" else "candidate" if m in VARIANTS else "comparison",
                     "provenance": "THIRD_PARTY_SENSOR", "analysis": "EXPLORATORY_DEV"})
    return pd.DataFrame(rows), bs, keys


def select(met):
    d = met[(met.dataset == "D2") & (met.k == K_SEL) & met.model.isin(VARIANTS)].set_index("model").RMSE
    best = d.idxmin()
    pick = best
    for v in VARIANTS:  # simpler first: within 1 kPa of the best, the simpler one wins
        if d[v] - d[best] < TIE_KPA:
            pick = v
            break
    return pick, {v: float(d[v]) for v in VARIANTS}, best


def paired(bs, keys, a, b):
    lo, hi = M.ci95(bs[:, keys.index(a)] - bs[:, keys.index(b)])
    return lo, hi


# ---------------------------------------------------------------- freeze (only after G-dev passes)
def plan_sections(lo, hi):
    """Verbatim text of plan sections lo..hi (headings '## N.')."""
    txt = PLAN.read_text(encoding="utf-8")
    a = txt.index(f"\n## {lo}.")
    b = txt.index(f"\n## {hi + 1}.")
    return txt[a + 1:b].rstrip() + "\n"


def freeze(pick, bank, idx, nets_sim, man, gate):
    """Selected variant + NoSim, 5 seeds each, trained on all development data (D2 + D3 + D4; NoSim early stopping on
    Adjuntas, as E4 of PA-1), weights in models/pwp3/ (gitignored, SHA256 in the manifest), invariant 7 checks."""
    import torch
    FREEZE.mkdir(parents=True, exist_ok=True)
    ser = real_series()
    dev_all = [p for p, _, _ in ser]
    val = [p for p, ds, u in ser if ds == "D2" and u == "Adjuntas"]
    nos, ark = train_real(bank, idx, [p for p in dev_all if p not in val], val, dev_all, nets_sim["A-K"], "freeze")
    sel = {"A-K": nets_sim["A-K"], "A-Z": nets_sim["A-Z"], "A-RK": ark}[pick]
    names = A.FEATS + (A.SOIL if pick == "A-Z" else [])
    files = {}
    for tag, nets, inp in ((pick, sel, names), ("NoSim", nos, A.FEATS)):
        for s, net in zip(A.SEEDS, nets):
            p = FREEZE / f"pwp3_{tag.replace('-', '')}_s{s}.pt"
            A.save_net(net, p)
            chk = A.check_inputs(A.load_net(p, bank.dev), inp)
            z = torch.zeros(1, 2 + len(A.SOIL), device=bank.dev) if tag == "A-Z" else None
            x, _ = bank.x(torch.zeros(1, dtype=torch.long, device=bank.dev), torch.zeros(1, dtype=torch.long, device=bank.dev), z)
            chk["dataset_features"] = int(x.shape[-1])  # features the input builder makes from a development series
            chk["ok"] = chk["ok"] and chk["dataset_features"] == len(inp)
            assert chk["ok"], (tag, s, chk)
            files[p.as_posix()] = {"sha256": R.sha256(p), "model": tag, "seed": s, "check": chk}
    simman = SIM / "pwp3_1_sim_manifest.json"
    mf = {"milestone": "pwp3_1", "frozen_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "selected_variant": pick,
          "comparison_model": "NoSim", "architecture": {"type": "GRU", "layers": 1, "hidden": A.HIDDEN, "lookback_h": A.LOOKBACK,
          "head": "Linear(32 -> 1)", "inputs_ordered": names, "nosim_inputs_ordered": A.FEATS,
          "target": "psi kPa clipped to [-100, 0], MSE on the normalised target", "seeds": A.SEEDS,
          "prediction": "mean of the 5 seeds", "calibration": "offset K over W-fix(k) cells; A-Z: Nelder-Mead soil vector"},
          "training": {"simulation_manifest": simman.as_posix(), "simulation_manifest_sha256": R.sha256(simman),
                       "simulation_n_columns_ok": man["n_ok"], "development_series": dev_all,
                       "development_inputs_sha256": "see results/pwp3_1/pwp3_1_environment.json input_sha256"},
          "threshold_selection": "none (regression); offset calibration from k tensiometer days",
          "provenance": {"simulation": "SIMULATED_SENSOR", "development": "THIRD_PARTY_SENSOR"},
          "files": files, "gate": {k: gate[k] for k in ("selection", "G_dev")},
          "note": "Experimental prototype; not a deployable or life-safety system."}
    write_json(mf, FREEZE / "pwp3_manifest.json")
    plan2 = OUT / "pwp3_2_plan.md" if SMOKE else Path("experiments/pwp/pwp3_2/pwp3_2_plan.md")
    plan2.parent.mkdir(parents=True, exist_ok=True)
    sha_lines = "\n".join(f"  - `{Path(k).name}`: `{v['sha256']}`" for k, v in files.items())
    plan2.write_text(
        "# pwp3_2: kiểm định, chạy một lần (chốt từ pwp3_1)\n\n"
        f"Kế hoạch tổng: `{PLAN.as_posix()}` (commit `{PLAN_COMMIT[:7]}`). Mục A chép nguyên mục 6–7 của plan; mục B là các "
        "giá trị đã chốt ở pwp3_1 (khám phá trên D2/D3/D4). Nguyên mẫu nghiên cứu; không có tuyên bố dự báo hay cảnh báo.\n\n"
        "## A. Mục 6–7 của `pwp3_0_plan.md` (chép nguyên)\n\n" + plan_sections(6, 7) +
        "\n## B. Giá trị đã chốt\n\n"
        f"- Biến thể: **{pick}** (RMSE D2 k = 7: " + ", ".join(f"{k} {v:.2f}" for k, v in gate["selection"]["rmse_k7"].items()) + " kPa).\n"
        f"- G-dev: RMSE({pick}, k = 7) = {gate['G_dev']['rmse_selected']:.2f} < RMSE(B1, k = 7) = {gate['G_dev']['rmse_B1']:.2f} kPa.\n"
        f"- Manifest: `models/pwp3/pwp3_manifest.json` (SHA256 `{R.sha256(FREEZE / 'pwp3_manifest.json')}`).\n"
        "- Trọng số (gitignored), SHA256:\n" + sha_lines + "\n"
        f"- Corpus mô phỏng: `{simman.as_posix()}` (SHA256 `{R.sha256(simman)}`).\n"
        f"- Commit chạy pwp3_1: `{R.git('rev-parse', 'HEAD')}`.\n", encoding="utf-8", newline="\n")
    return files


# ---------------------------------------------------------------- main
def environment(t0, hashes, extra):
    import scipy
    import sklearn
    import torch
    env = {"milestone": "pwp3_1", "analysis_type": "EXPLORATORY_DEV", "started_utc": t0,
           "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "python": sys.version, "platform": platform.platform(),
           "packages": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                        "scikit-learn": sklearn.__version__, "torch": torch.__version__},
           "device": A.device(), "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
           "cudnn_deterministic": True, "seeds": A.SEEDS, "plan": PLAN.as_posix(), "plan_commit": PLAN_COMMIT,
           "plan_sha256": PLAN_SHA256, "run_commit": R.git("rev-parse", "HEAD"), "input_sha256": hashes,
           "n_boot": R.N_BOOT, "boot_seed": R.BOOT_SEED, **extra}
    write_json(env, OUT / "pwp3_1_environment.json")


def main():
    import torch
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    t0 = dt.datetime.now(dt.timezone.utc).isoformat()
    WORK.mkdir(parents=True, exist_ok=True)
    dev = A.device()
    hashes, man = check_inputs()
    log("inputs OK", dev)
    rep = repro()
    write_csv(pd.DataFrame(rep), "pwp3_1_repro_check.csv")
    log("reproduction", rep)
    gate = {"milestone": "pwp3_1", "analysis_type": "EXPLORATORY_DEV", "plan_commit": PLAN_COMMIT,
            "reproduction": rep, "reproduction_pass": all(r["pass"] for r in rep)}
    if not gate["reproduction_pass"]:
        write_json(gate, OUT / "pwp3_1_gate_result.json")
        environment(t0, hashes, {"stopped": "reproduction failed"})
        raise SystemExit("reproduction failed: stop and report")
    cols = sim_tables()
    sim_nets, sim_info = train_sim(cols, dev)
    nets_sim = {"A-K": [sim_nets[("AK", s)] for s in A.SEEDS], "A-Z": [sim_nets[("AZ", s)] for s in A.SEEDS]}
    gs = g_sim(nets_sim["A-K"], cols, dev)
    gate["G_sim"] = {k: v for k, v in gs.items() if k != "rows"}
    write_csv(pd.DataFrame(gs["rows"]).assign(provenance="SIMULATED_SENSOR", note="mechanism only, not evidence"),
              "pwp3_1_sim_decomposition.csv")
    log("G-sim", gate["G_sim"])
    if not gs["pass"] and not SMOKE:
        write_json(gate, OUT / "pwp3_1_gate_result.json")
        environment(t0, hashes, {"stopped": "G-sim failed"})
        raise SystemExit("G-sim failed: fix the code (plan 3), log a deviation, rerun")
    zinfo = soil_bounds_starts(cols)
    bank, idx = real_bank(dev)
    accs2, rows2, ser2 = run_d2(bank, idx, nets_sim, zinfo)
    accs34, rows34, ser34 = run_d34(bank, idx, nets_sim, zinfo)
    mets, bss = [], {}
    for ds, accs in (("D2", accs2), ("D3", [a for a in accs34 if a.unit != "Sitka"]),
                     ("D4", [a for a in accs34 if a.unit == "Sitka"])):
        if accs:
            m, bs, keys = metric_table(ds, accs)
            mets.append(m); bss[ds] = (bs, keys)
    met = pd.concat(mets, ignore_index=True)
    write_csv(met, "pwp3_1_dev_metrics.csv")
    write_csv(pd.DataFrame(rows2 + rows34), "pwp3_1_dev_calibration.csv")
    write_csv(pd.DataFrame(ser2 + ser34), "pwp3_1_dev_series.csv")
    pick, by_var, best = select(met)
    d2 = met[met.dataset == "D2"].set_index(["model", "k"]).RMSE
    bs, keys = bss["D2"]
    lo, hi = paired(bs, keys, (pick, K_SEL), ("B1", K_SEL))
    gate["selection"] = {"rule": f"lowest pooled D2 RMSE at k={K_SEL}; within {TIE_KPA} kPa the simpler (A-K < A-RK < A-Z)",
                         "rmse_k7": by_var, "lowest": best, "selected": pick}
    gate["G_dev"] = {"rule": f"RMSE(selected, k={K_SEL}) < RMSE(B1, k={K_SEL}) on D2, any margin",
                     "rmse_selected": float(d2[(pick, K_SEL)]), "rmse_B1": float(d2[("B1", K_SEL)]),
                     "diff": float(d2[(pick, K_SEL)] - d2[("B1", K_SEL)]), "diff_ci95_unit_bootstrap": [lo, hi],
                     "rmse_NoSim": float(d2[("NoSim", K_SEL)]), "rmse_oracle_selected": float(d2[(pick, "oracle")])}
    gate["G_dev"]["pass"] = gate["G_dev"]["rmse_selected"] < gate["G_dev"]["rmse_B1"]
    gate["conclusion"] = "G_DEV_PASS_FREEZE" if gate["G_dev"]["pass"] else "SIM2REAL_NOT_SUPPORTED_DEV"
    gate["note"] = ("Exploratory: D2/D3/D4 were seen in PA-2 and pwp2_1; selection and gate on the same data. "
                    "Experimental prototype; no landslide forecast or warning claim.")
    if gate["G_dev"]["pass"] or SMOKE:  # smoke always exercises the freeze code (into results/pwp3_1/smoke)
        gate["frozen_files"] = freeze(pick, bank, idx, nets_sim, man, gate)
    write_json(gate, OUT / "pwp3_1_gate_result.json")
    write_csv(pd.DataFrame(ERRORS, columns=["kind", "where", "value"]), "pwp3_1_errors.csv")
    environment(t0, hashes, {"selected": pick, "G_dev_pass": gate["G_dev"]["pass"], "sim_fit": sim_info,
                             "sim_manifest_n_ok": man["n_ok"], "n_errors": len(ERRORS)})
    log("done", gate["conclusion"], gate["G_dev"])


if __name__ == "__main__":
    main()
