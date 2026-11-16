"""pwp1_3 (PA-3): exploratory, post hoc calibration forms for P1 (K kPa offset, F pF offset, S saturation shift).

Plan: experiments/pwp/pwp1_3/pwp1_3_plan.md (commit 3695e35). PA-2's verdict NOT_VALUABLE is unchanged; nothing under
results/pwp1_2/, experiments/pwp/pwp1_2/ or artifacts/gates/pwp1_2_* is written. Every record THIRD_PARTY_SENSOR.
Research prototype; no forecast or landslide-warning claim. Run once from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp1_3/run_pwp1_3.py
Stages: inputs -> 2.2 reproduction (stops on failure) -> P1-S fits (E2, E2b) -> scoring -> figures -> gate.
Memory: scoring reads PA-2 predictions one fold at a time and keeps only per-block sums (host RAM is ~2 GB free).
"""
import datetime as dt
import gc
import json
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
from experiments.pwp.pwp1_2 import run_pwp1_2 as R  # noqa: E402
from experiments.pwp.pwp1_3 import calibration as CB  # noqa: E402

OUT = Path("results/pwp1_3")
MAN, WORK = OUT / "manifests", OUT / "work"
PA2 = R.OUT
PROV = "THIRD_PARTY_SENSOR"
PLAN_SHA = "3695e3528aa318ce6ca2b4709b3b81554f1e5551"
PA2_RUN_SHA = "ea405b2"
CS = {"E2": [3, 14, 30], "E2b": [14]}
C_MAIN = 14
LIM = {"E2": (-100.0, 0.0), "E2b": (-90.0, 50.0)}
WET = {"E2": -10.0, "E2b": -2.0}
UNIT_TYPE = {"E2": "station", "E2b": "pit"}
TN_SID = "D2|Toro Negro|dep04|wc5_100cm|suction100"
VARIANTS = ["B0-K", "P1-K", "P1-F", "P1-S", "B1-K", "B1-F", "B2-K", "B2-F"]
ORACLES = ["P1-ORACLE_K", "B1-ORACLE_K", "P1-ORACLE_S"]
TOL_RMSE, TOL_REL = 0.05, 1e-4


def log(*a):
    R.log(*a)


def write_csv(df, name):
    df.to_csv(OUT / name, index=False, lineterminator="\n")


def write_json(obj, path):
    R.write_json(obj, path)


# ---------------------------------------------------------------- inputs
def check_inputs():
    """2.1: PA-1 grids vs pwp1_1_input_hashes.csv, PA-2 inputs vs pwp1_2_input_hashes.csv; abort on mismatch.
    The PA-2 prediction files read here are hashed and logged."""
    rows = []
    ref1 = pd.read_csv(R.P11 / "pwp1_1_input_hashes.csv")
    for r in ref1[ref1.path.str.startswith("results/pwp1_1/")].itertuples():
        rows.append((r.path, r.sha256, "pwp1_1_input_hashes.csv"))
    for r in pd.read_csv(PA2 / "pwp1_2_input_hashes.csv").itertuples():
        rows.append((r.path, r.sha256, "pwp1_2_input_hashes.csv"))
    out = {}
    for path, ref, src in rows:
        h = R.sha256(path)
        if h != ref:
            raise SystemExit(f"SHA256 mismatch: {path} ({src})")
        out[path] = {"sha256": h, "reference": src, "match": True}
    for cfg in CS:
        for f in [f"{cfg}.parquet", f"{cfg}__b3_s29.parquet", f"{cfg}__b3_s41.parquet"]:
            p = (PA2 / "preds" / f).as_posix()
            out[p] = {"sha256": R.sha256(p), "reference": "PA-2 run ea405b2 (read only)", "match": ""}
    return out


# ---------------------------------------------------------------- PA-2 predictions, one fold at a time
PA2_COLS = ["sid", "unit", "dataset", "fold", "day0", "t", "y", "rain", "mask_base", "b0_mean", "B0", "B1", "B2", "P1",
            "B3_17"]


def pa2_folds(cfg):
    return list(dict.fromkeys(pq.read_table(PA2 / "preds" / f"{cfg}.parquet", columns=["fold"]).column(0).to_pylist()))


def pa2_fold(cfg, fold):
    """PA-2 raw predictions of one fold, with the B3 seed 29/41 columns (needed only for the PA-2 cell set)."""
    df = pq.read_table(PA2 / "preds" / f"{cfg}.parquet", columns=PA2_COLS, filters=[("fold", "=", fold)]).to_pandas()
    sids = list(dict.fromkeys(df.sid))
    for seed in (29, 41):
        x = pq.read_table(PA2 / "preds" / f"{cfg}__b3_s{seed}.parquet", columns=["sid", "t", f"B3_{seed}"],
                          filters=[("sid", "in", sids)]).to_pandas()
        assert (x.sid.to_numpy() == df.sid.to_numpy()).all() and same_t(x.t, df.t)
        df[f"B3_{seed}"] = x[f"B3_{seed}"].to_numpy()
    return df


def same_t(a, b):
    return bool((pd.DatetimeIndex(a) == pd.DatetimeIndex(b)).all())


def by_sid(df):
    """Contiguous row blocks per series, in file order."""
    out = []
    for sid, idx in df.groupby("sid", sort=False).indices.items():
        assert np.all(np.diff(idx) == 1)
        out.append((sid, df.iloc[idx].reset_index(drop=True)))
    return out


def windows(sl, C):
    t = pd.DatetimeIndex(sl.t)
    day0 = pd.Timestamp(sl.day0.iat[0], tz="UTC")
    return np.asarray((t >= day0) & (t < day0 + pd.Timedelta(days=C))), day0


def pa2_cells(sl, C, lo, hi):
    """PA-2 scoring of one series (`run_pwp1_2.calibrated`): y, K-calibrated predictions, A2 mask, PA-2 cell set."""
    y, P, ev, offs = R.calibrated(sl, C, lo, hi)
    cells = ev & np.all([~np.isnan(p) for p in P.values()], axis=0)
    return y, P, ev, cells, offs


# ---------------------------------------------------------------- 2.2 reproduction
def repro():
    log("2.2 reproduction: refit B1 and P1 on E2 with the PA-2 code")
    folds = R.CFG["E2"]["folds"]()
    R._GRID.clear()
    ref = pd.read_csv(PA2 / "pwp1_2_p1_params.csv")
    ref = ref[ref.config == "E2"].set_index("fold")
    rows, preds = [], {}
    for fold in folds:
        b1 = MD.B1().fit(fold["train"])
        p1 = MD.P1(fix_a=True, lo=-100.0, hi=0.0).fit(fold["train"])
        for k in ("alpha", "n"):
            a, b = float(ref.at[fold["name"], k]), float(p1.params_[k])
            rows.append({"check": f"P1_param_{k}", "fold": fold["name"], "pa2": a, "rerun": b, "abs_diff": abs(b - a),
                         "rel_diff": abs(b - a) / abs(a), "tolerance": f"rel <= {TOL_REL}",
                         "pass": abs(b - a) / abs(a) <= TOL_REL})
        for s, _ in fold["tests"]:
            preds[s.sid] = (b1.predict(s), p1.predict(s))
        log("repro fit", fold["name"], p1.params_["alpha"], p1.params_["n"])
    del folds
    R._SER.clear()
    gc.collect()
    sse = {k: 0.0 for k in ("B1_pa2", "P1_pa2", "B1_rerun", "P1_rerun")}
    n, mx = 0, {"B1": 0.0, "P1": 0.0}
    for fold in pa2_folds("E2"):
        df = pa2_fold("E2", fold)
        for sid, sl in by_sid(df):
            rb1, rp1 = preds[sid]
            assert len(rb1) == len(sl)
            y, P, _, cells, _ = pa2_cells(sl, C_MAIN, -100.0, 0.0)
            sse["B1_pa2"] += float(np.sum((P["B1"][cells] - y[cells]) ** 2))
            sse["P1_pa2"] += float(np.sum((P["P1"][cells] - y[cells]) ** 2))
            for c, raw in (("B1", rb1), ("P1", rp1)):
                mx[c] = max(mx[c], float(np.nanmax(np.abs(raw - sl[c].to_numpy(float)))) if (~np.isnan(raw)).any() else 0.0)
                assert np.array_equal(np.isnan(raw), np.isnan(sl[c].to_numpy(float)))
            sl2 = sl.assign(B1=rb1, P1=rp1)
            y2, P2, _, cells2, _ = pa2_cells(sl2, C_MAIN, -100.0, 0.0)
            assert np.array_equal(cells, cells2)
            sse["B1_rerun"] += float(np.sum((P2["B1"][cells] - y2[cells]) ** 2))
            sse["P1_rerun"] += float(np.sum((P2["P1"][cells] - y2[cells]) ** 2))
            n += int(cells.sum())
        del df
        gc.collect()
    met = pd.read_csv(PA2 / "pwp1_2_metrics.csv")
    e2 = met[(met.experiment == "E2") & (met.sensitivity == "main") & (met.unit_type == "pooled")].set_index("model")
    for m in ("P1", "B1"):
        a, b = float(e2.at[m, "RMSE"]), float(np.sqrt(sse[f"{m}_rerun"] / n))
        rows.append({"check": f"RMSE_pooled_{m}_C14", "fold": "all", "pa2": a, "rerun": b, "abs_diff": abs(b - a),
                     "rel_diff": abs(b - a) / a, "tolerance": f"abs <= {TOL_RMSE} kPa", "pass": abs(b - a) <= TOL_RMSE})
        s = float(np.sqrt(sse[f"{m}_pa2"] / n))  # info: the per-fold scoring path on the stored PA-2 predictions
        rows.append({"check": f"RMSE_pooled_{m}_C14_stored_preds_rescored", "fold": "all", "pa2": a, "rerun": s,
                     "abs_diff": abs(s - a), "rel_diff": abs(s - a) / a, "tolerance": "info", "pass": abs(s - a) <= 1e-9})
        rows.append({"check": f"max_abs_raw_pred_diff_{m}", "fold": "all", "pa2": 0.0, "rerun": mx[m], "abs_diff": mx[m],
                     "rel_diff": np.nan, "tolerance": "info", "pass": True})
    rows.append({"check": "n_cells_C14", "fold": "all", "pa2": float(e2.at["P1", "n_cells"]), "rerun": float(n),
                 "abs_diff": abs(n - e2.at["P1", "n_cells"]), "rel_diff": np.nan, "tolerance": "equal",
                 "pass": n == int(e2.at["P1", "n_cells"])})
    df = pd.DataFrame(rows)
    write_csv(df, "pwp1_3_repro_check.csv")
    need = df[df.tolerance != "info"]
    return bool(need["pass"].all()), df


# ---------------------------------------------------------------- P1-S fits
def at_bound(v, lb, ub):
    e = 1e-6 * (ub - lb)
    return bool(v - lb < e or ub - v < e)


def fit_p1s(cfg, hashes):
    P = R.CFG[cfg]
    lo, hi = LIM[cfg]
    folds = P["folds"]()
    R._GRID.clear()
    S_frames, params, theta, prow = [], {}, [], []
    for fold in folds:
        t0 = time.time()
        m = CB.P1S(fix_a=P["fix_a"], lo=lo, hi=hi).fit(fold["train"])
        sec = time.time() - t0
        lb, ub = m.bounds_
        k = len(m.names)
        dlist = list(m.deltas_.values())
        check = (len(m.res_.x) == k + len(m.deltas_) and m.names == (["alpha", "n"] if P["fix_a"] else
                 ["alpha", "n", "s_star", "a", "tau"]) and set(m.deltas_) <= {s.sid for s in fold["train"]})
        man = {"config": cfg, "fold": fold["name"], "provenance": PROV, "model": "P1-S (M6.1 with per-series saturation "
               "shift delta_i in place of the offset b_i)", "selection": "none: fixed bounds and start (A8); no threshold",
               "train_parquet": {p: hashes[p]["sha256"] for p in R.train_files(fold["train"])},
               "train_series": [s.sid for s in fold["train"]], "test_series": [s.sid for s, _ in fold["tests"]],
               "features": ["S(vwc)"], "fitted": m.names + [f"delta[{s}]" for s in m.deltas_], "params": m.params_,
               "deltas": m.deltas_, "fix_a": P["fix_a"], "lo": lo, "hi": hi, "nfev": int(m.res_.nfev),
               "status": int(m.res_.status), "hit_max_nfev": bool(m.hit_max_nfev_), "cost": float(m.res_.cost),
               "seconds": sec, "feature_check": bool(check)}
        assert check
        write_json(man, MAN / f"{cfg}__{fold['name']}.json")
        params[fold["name"]] = m.params_
        row = {"config": cfg, "fold": fold["name"], **{n: m.params_[n] for n in ["alpha", "n", "s_star", "a", "tau"]},
               "fitted": "+".join(m.names), "n_delta": len(dlist), "delta_min": min(dlist), "delta_median": float(np.median(dlist)),
               "delta_max": max(dlist), "n_delta_at_bound": sum(at_bound(d, CB.D_LB, CB.D_UB) for d in dlist),
               "nfev": int(m.res_.nfev), "status": int(m.res_.status), "hit_max_nfev": bool(m.hit_max_nfev_),
               "cost": float(m.res_.cost), "seconds": sec}
        for j, n in enumerate(m.names):
            row[f"{n}_at_bound"] = at_bound(m.res_.x[j], lb[j], ub[j])
        prow.append(row)
        for s, day0 in fold["tests"]:
            S = F.series_S(s)
            S_frames.append(pd.DataFrame({"sid": s.sid, "t": s.t, "S": S}))
            tr, ts = F.theta_bounds(s.vwc, s.step_h)
            for C in CS[cfg]:
                e = int(s.t.searchsorted(pd.Timestamp(day0, tz="UTC") + pd.Timedelta(days=C))) - 1
                theta.append({"experiment": cfg, "sid": s.sid, "C": C, "theta_r_end": tr[e] if e >= 0 else np.nan,
                              "theta_s_end": ts[e] if e >= 0 else np.nan})
        log("P1-S", cfg, fold["name"], {k_: round(v, 5) for k_, v in m.params_.items()}, f"nfev {m.res_.nfev}",
            f"status {m.res_.status}", f"{sec:.0f}s", f"delta [{min(dlist):.3f}, {max(dlist):.3f}]")
        del m
        gc.collect()
    pd.concat(S_frames, ignore_index=True).to_parquet(WORK / f"{cfg}_S.parquet", compression="zstd")
    del folds, S_frames
    R._SER.clear()
    gc.collect()
    return params, pd.DataFrame(theta), pd.DataFrame(prow)


# ---------------------------------------------------------------- scoring
def series_variants(cfg, sl, S, prm, C, oracle):
    """All PA-3 variants for one test series and calibration length. Returns y, preds, A2 mask, cells, params, errors."""
    lo, hi = LIM[cfg]
    step_h = R.STEP_H[sl.dataset.iat[0]]
    y, P2, ev, cells2, offs = pa2_cells(sl, C, lo, hi)
    win, _ = windows(sl, C)
    b = dict(zip(offs.model, offs.b))
    raw = {c: sl[c].to_numpy(float) for c in ("P1", "B1", "B2")}
    yhat = {"P1": raw["P1"], "B1": raw["B1"] + sl.b0_mean.iat[0], "B2": raw["B2"] + sl.b0_mean.iat[0]}  # note 1
    U = {"B0-K": P2["B0"], "P1-K": P2["P1"], "B1-K": P2["B1"], "B2-K": P2["B2"]}
    par = {"B0-K": b["B0"], "P1-K": b["P1"], "B1-K": b["B1"], "B2-K": b["B2"]}
    for c in ("P1", "B1", "B2"):
        u, bf = CB.calib_F(yhat[c], y, win)
        U[f"{c}-F"], par[f"{c}-F"] = MD.clip_pred(u, lo, hi), bf
    U["P1-S"], par["P1-S"], ok = CB.calib_S(S, y, win, prm, step_h, lo, hi)
    errs = [] if ok else [{"kind": "minimize_scalar_failed", "variant": "P1-S"}]
    base = cells2 & np.all([~np.isnan(U[v]) for v in VARIANTS], axis=0)
    if oracle:  # 2.4: calibration parameter estimated on the evaluation cells of the test series
        u, bo = MD.calibrate(raw["P1"], y, base, 0.0)
        U["P1-ORACLE_K"], par["P1-ORACLE_K"] = MD.clip_pred(u, lo, hi), bo
        u, bo = MD.calibrate(raw["B1"], y, base, sl.b0_mean.iat[0])
        U["B1-ORACLE_K"], par["B1-ORACLE_K"] = MD.clip_pred(u, lo, hi), bo
        U["P1-ORACLE_S"], par["P1-ORACLE_S"], ok = CB.calib_S(S, y, base, prm, step_h, lo, hi)
        if not ok:
            errs.append({"kind": "minimize_scalar_failed", "variant": "P1-ORACLE_S"})
    cells = base & np.all([~np.isnan(u) for u in U.values()], axis=0)
    Sv = np.asarray(S, float)
    wS = win & ~np.isnan(y) & ~np.isnan(Sv)
    sinfo = {"n_window_cells": int((win & ~np.isnan(y) & ~np.isnan(U["P1-S"])).sum()),
             "S_mean_window": float(np.mean(Sv[wS])) if wS.any() else np.nan,
             "S_mean_eval": float(np.mean(Sv[cells])) if cells.any() else np.nan}
    return y, U, ev, cells, cells2, par, sinfo, errs


def block_sums(sl, cells, y, U, wet_thr):
    """Per rain-event block (B.11) sums: n, n_wet, squared error and wet absolute error per variant."""
    k = R.event_blocks(sl, cells) % 10**6
    dep = sl.sid.iat[0].split("|")[2]
    kc = k[cells]
    uniq, inv = np.unique(kc, return_inverse=True)  # k is non-decreasing: sorted = first-appearance order
    w = y[cells] > wet_thr
    d = {"unit": sl.unit.iat[0], "dep": dep, "k": uniq, "n": np.bincount(inv, minlength=len(uniq)).astype(float),
         "n_wet": np.bincount(inv, weights=w.astype(float), minlength=len(uniq))}
    for v, u in U.items():
        e = u[cells] - y[cells]
        d[f"sse|{v}"] = np.bincount(inv, weights=e ** 2, minlength=len(uniq))
        d[f"aew|{v}"] = np.bincount(inv, weights=np.abs(e) * w, minlength=len(uniq))
    return pd.DataFrame(d)


def score_cfg(cfg, params):
    """Per-block sums, calibration parameters, error counts and the Toro Negro window for every C of one config."""
    Sdf = pd.read_parquet(WORK / f"{cfg}_S.parquet")
    Sidx = Sdf.groupby("sid", sort=False).indices
    blocks = {C: [] for C in CS[cfg]}
    cps, errs, ts = [], [], {}
    for fold in pa2_folds(cfg):
        df = pa2_fold(cfg, fold)
        miss = {}
        for sid, sl in by_sid(df):
            i = Sidx[sid]
            assert len(i) == len(sl) and same_t(Sdf.t.iloc[i], sl.t)
            S = Sdf.S.to_numpy()[i]
            for C in CS[cfg]:
                y, U, ev, cells, cells2, par, sinfo, er = series_variants(cfg, sl, S, params[fold], C, C == C_MAIN)
                blocks[C].append(block_sums(sl, cells, y, U, WET[cfg]))
                for v, u in U.items():
                    miss.setdefault((C, v), [0, 0])
                    miss[(C, v)][0] += M.missing_in_mask(u, ev)
                    miss[(C, v)][1] += int(ev.sum())
                miss.setdefault((C, "dropped_all_vs_pa2_cells"), [0, 0])
                miss[(C, "dropped_all_vs_pa2_cells")][0] += int((cells2 & ~cells).sum())
                miss[(C, "dropped_all_vs_pa2_cells")][1] += int(cells2.sum())
                for e in er:
                    errs.append({"experiment": cfg, "C_days": C, "fold": fold, "sid": sid, **e, "value": 1, "n_mask": np.nan})
                for v, p in par.items():
                    model, calib = v.split("-", 1)
                    cps.append({"experiment": cfg, "C_days": C, "window": "eval_cells" if "ORACLE" in calib else f"C{C}",
                                "fold": fold, "sid": sid, "unit": sl.unit.iat[0], "model": model, "calib": calib,
                                "param": {"K": "b", "F": "b_F", "S": "delta", "ORACLE_K": "b", "ORACLE_S": "delta"}[calib],
                                "value": p, **sinfo})
                if cfg == "E2" and sid == TN_SID and C == C_MAIN:
                    ts = {"t": pd.DatetimeIndex(sl.t), "y": y, "cells": cells, "day0": sl.day0.iat[0],
                          **{v: U[v] for v in ("P1-K", "P1-S", "B1-K")}}
        for (C, v), (a, n) in miss.items():
            errs.append({"experiment": cfg, "C_days": C, "fold": fold, "sid": "", "kind": v if v.startswith("dropped") else "missing_in_mask",
                         "variant": "" if v.startswith("dropped") else v, "value": a, "n_mask": n})
        log("score", cfg, fold)
        del df
        gc.collect()
    return {C: pd.concat(b, ignore_index=True) for C, b in blocks.items()}, pd.DataFrame(cps), pd.DataFrame(errs), ts


def boot(blk, V, diffs=()):
    """Paired block bootstrap (seed 17, 1 000 draws) of SS vs B0-K for every variant and of RMSE differences."""
    E = blk[[f"sse|{v}" for v in V]].to_numpy()
    n = blk.n.to_numpy()
    j = {v: i for i, v in enumerate(V)}

    def stat(pick):
        pick = np.asarray(pick)
        r = np.sqrt(E[pick].sum(0) / n[pick].sum())
        o = {f"SS|{v}": 1 - r[j[v]] / r[j["B0-K"]] for v in V}
        for a, b in diffs:
            o[f"d|{a}|{b}"] = r[j[a]] - r[j[b]]
        return o
    return M.block_bootstrap(list(range(len(blk))), stat, n_boot=R.N_BOOT, seed=R.BOOT_SEED)


def point(blk, V):
    n, nw = blk.n.sum(), blk.n_wet.sum()
    rm = {v: float(np.sqrt(blk[f"sse|{v}"].sum() / n)) for v in V}
    ma = {v: float(blk[f"aew|{v}"].sum() / nw) if nw else np.nan for v in V}
    return rm, ma


def metrics_rows(blk, V, lab, diffs=()):
    rm, ma = point(blk, V)
    bs = boot(blk, V, diffs)
    rows = []
    for v in V:
        model, calib = v.split("-", 1)
        lo, hi = M.ci95(bs[f"SS|{v}"])
        rows.append({**lab, "model": model, "calib": calib, "n_cells": int(blk.n.sum()), "n_blocks": len(blk),
                     "RMSE": rm[v], "MAE_wet": ma[v], "SS": 1 - rm[v] / rm["B0-K"], "SS_ci_2.5": lo, "SS_ci_97.5": hi,
                     "source": "PA-3"})
    drows = []
    for a, b in diffs:
        lo, hi = M.ci95(bs[f"d|{a}|{b}"])
        drows.append({**lab, "comparison": f"{a} - {b}", "n_cells": int(blk.n.sum()), "n_blocks": len(blk),
                      "dRMSE": rm[a] - rm[b], "ci_2.5": lo, "ci_97.5": hi})
    return rows, drows, rm


def score_tables(cfg, blocks):
    met, dif = [], []
    for C, blk in blocks.items():
        V = VARIANTS + (ORACLES if C == C_MAIN else [])
        lab = {"experiment": cfg, "C_days": C}
        g = blk.groupby(["unit", "dep", "k"], sort=False).sum(numeric_only=True).reset_index()  # shared event blocks
        pooled = g.drop(columns=["dep", "k"]).groupby("unit", sort=False).sum().reset_index()
        rm, _ = point(pooled, V)
        b1s = min(("B1-K", "B1-F"), key=lambda v: rm[v])
        diffs = [("P1-S", "P1-K"), ("P1-S", b1s), ("P1-S", "B1-K"), ("P1-F", "P1-K")]
        rows, drows, _ = metrics_rows(pooled, V, {**lab, "unit_type": "pooled", "unit": "all"}, diffs)
        for d in drows:
            d["B1_star"] = b1s
        met += rows
        dif += drows
        for u in sorted(g.unit.unique()):
            r, _, _ = metrics_rows(g[g.unit == u].reset_index(drop=True), V, {**lab, "unit_type": UNIT_TYPE[cfg], "unit": u})
            met += r
        log("tables", cfg, C, {v: round(x, 3) for v, x in rm.items()})
    return met, dif


def b3_reference():
    """B3 is not rerun (2.3): its PA-2 metric rows are copied for reference."""
    met = pd.read_csv(PA2 / "pwp1_2_metrics.csv")
    sens = {("E2", 14): "main", ("E2", 3): "C3", ("E2", 30): "C30", ("E2b", 14): "main"}
    out = []
    for (cfg, C), s in sens.items():
        x = met[(met.experiment == cfg) & (met.sensitivity == s) & (met.model == "B3")]
        for _, r in x.iterrows():
            out.append({"experiment": cfg, "C_days": C, **{k: r[k] for k in ("unit_type", "unit", "n_cells", "n_blocks",
                        "RMSE", "MAE_wet", "SS", "SS_ci_2.5", "SS_ci_97.5")}, "model": "B3", "calib": "K",
                        "source": "PA-2 (not rerun; mean of 3 seeds)"})
    return out


# ---------------------------------------------------------------- figures
COL = {"P1": "#2a78d6", "B1": "#eb6834", "B0": "#8a8a85"}
STY = {"K": dict(ls="-", marker="o"), "F": dict(ls="--", marker="s"), "S": dict(ls="-", marker="D", lw=2.4)}


def figures(met, ts):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pa2 = pd.read_csv(PA2 / "pwp1_2_metrics.csv")
    c0 = pa2[(pa2.experiment == "E2") & (pa2.sensitivity == "C0") & (pa2.unit_type == "pooled")].set_index("model").RMSE
    e2 = met[(met.experiment == "E2") & (met.unit_type == "pooled") & (met.source == "PA-3")]
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    b0 = float(e2[(e2.C_days == C_MAIN) & (e2.model == "B0")].RMSE.iloc[0])
    ax.axhline(b0, color=COL["B0"], lw=1.2, ls=":", zorder=1)
    ax.text(30.4, b0, f"B0 (C = 14) {b0:.1f}", color="#444444", fontsize=8, va="center")
    for model, calib in [("P1", "K"), ("P1", "F"), ("P1", "S"), ("B1", "K"), ("B1", "F")]:
        x = e2[(e2.model == model) & (e2.calib == calib)].sort_values("C_days")
        xs, ys = [0] + x.C_days.tolist(), [float(c0[model])] + x.RMSE.tolist()
        st = STY[calib]
        ax.plot(xs, ys, color=COL[model], lw=st.get("lw", 1.6), ls=st["ls"], marker=st["marker"], ms=7,
                markeredgecolor="white", markeredgewidth=0.8, label=f"{model}-{calib}", zorder=3)
        ax.text(30.4, ys[-1], f"{model}-{calib} {ys[-1]:.1f}", color="#222222", fontsize=8, va="center")
    ax.set_xticks([0, 3, 14, 30])
    ax.set_xlim(-1, 36)
    ax.set_xlabel("độ dài cửa sổ hiệu chuẩn C (ngày); C = 0 lấy từ PA-2 (mọi cách hiệu chuẩn trùng nhau)")
    ax.set_ylabel("RMSE gộp (kPa)")
    ax.set_title("E2, D2 bỏ một trạm: RMSE theo cách hiệu chuẩn (KHÁM PHÁ, THIRD_PARTY_SENSOR)", fontsize=10)
    ax.grid(axis="y", alpha=0.25, lw=0.5)
    ax.legend(ncol=5, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.16))
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "pwp1_3_fig_rmse_by_calib.png", dpi=150)
    plt.close(fig)
    t = ts["t"]
    start = pd.Timestamp(ts["day0"], tz="UTC") + pd.Timedelta(days=C_MAIN)
    w = np.asarray((t >= start) & (t < start + pd.Timedelta(days=90)))
    c = ts["cells"][w]
    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.plot(t[w], np.where(c, ts["y"][w], np.nan), color="#111111", lw=1.6, label="đo", zorder=5)
    for v, col, ls in (("P1-K", COL["P1"], "-"), ("P1-S", "#0b3f8a", "--"), ("B1-K", COL["B1"], "-")):
        ax.plot(t[w], np.where(c, ts[v][w], np.nan), color=col, lw=1.1, ls=ls, label=v)
    ax.set_ylabel("sức hút (kPa, cắt −100)")
    ax.set_title(f"E2 {TN_SID}, 90 ngày đầu sau cửa sổ 14 ngày (KHÁM PHÁ)", fontsize=10, pad=24)
    ax.grid(alpha=0.25, lw=0.5)
    ax.legend(ncol=4, fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.12))
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "pwp1_3_fig_ts_toronegro.png", dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------- gate, environment
def gate(met, dif, run_sha):
    e2 = met[(met.experiment == "E2") & (met.C_days == C_MAIN) & (met.unit_type == "pooled") & (met.source == "PA-3")]
    r = {f"{a}-{b}": float(x) for a, b, x in zip(e2.model, e2.calib, e2.RMSE)}
    d = dif[(dif.experiment == "E2") & (dif.C_days == C_MAIN)].set_index("comparison")
    b1s = d.B1_star.iloc[0]
    dk = d.loc["P1-S - P1-K"]
    h1 = bool(r["P1-S"] < r["P1-K"] and dk["ci_97.5"] < 0)
    ratio = r["P1-S"] / r[b1s]
    h2 = bool(ratio <= 1.05)
    g = {"milestone": "pwp1_3", "step": "PA-3", "analysis_type": "EXPLORATORY_POST_HOC",
         "pa2_verdict_unchanged": "NOT_VALUABLE", "experiment": "E2", "C_days": C_MAIN,
         "outcome": "M6_2_CANDIDATE" if (h1 and h2) else "M6_2_DROP",
         "H1": {"rule": "RMSE(P1-S) < RMSE(P1-K) and ci_97.5(P1-S - P1-K) < 0", "RMSE_P1_S": r["P1-S"],
                "RMSE_P1_K": r["P1-K"], "dRMSE": float(dk.dRMSE), "ci_2.5": float(dk["ci_2.5"]),
                "ci_97.5": float(dk["ci_97.5"]), "pass": h1},
         "H2": {"rule": "RMSE(P1-S) <= 1.05 * RMSE(B1*)", "B1_star": b1s, "RMSE_P1_S": r["P1-S"], "RMSE_B1_star": r[b1s],
                "RMSE_B1_K": r["B1-K"], "RMSE_B1_F": r["B1-F"], "ratio": ratio, "pass": h2},
         "rmse_kpa": {k: v for k, v in r.items() if "ORACLE" not in k},
         "P1_F_better_than_P1_S": bool(r["P1-F"] < r["P1-S"]),
         "note_F": "If P1-F beats P1-S it is only recorded; M6.2 is not switched to F (plan section 3).",
         "n_cells": int(e2.n_cells.iloc[0]), "plan_commit_sha": PLAN_SHA, "run_commit_sha": run_sha,
         "pa2_run_commit_sha": PA2_RUN_SHA, "provenance": PROV,
         "note": "Post hoc analysis on the same 17 stations after seeing PA-2; any good result may be overfitting to "
                 "design choices. Experimental prototype; not an operational system; no landslide forecast or warning claim."}
    write_json(g, OUT / "pwp1_3_gate_result.json")
    return g


def environment(run_sha, t0, hashes, repro_ok):
    import matplotlib
    import pyarrow
    import scipy
    import sklearn
    env = {"milestone": "pwp1_3", "started_utc": t0, "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
           "python": sys.version, "platform": platform.platform(),
           "packages": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                        "scikit-learn": sklearn.__version__, "pyarrow": pyarrow.__version__,
                        "matplotlib": matplotlib.__version__},
           "run_commit_sha": run_sha, "plan_commit_sha": PLAN_SHA, "pa2_run_commit_sha": PA2_RUN_SHA,
           "input_sha256": hashes, "repro_pass": repro_ok, "n_boot": R.N_BOOT, "boot_seed": R.BOOT_SEED, "provenance": PROV}
    write_json(env, OUT / "pwp1_3_environment.json")


def main():
    t0 = dt.datetime.now(dt.timezone.utc).isoformat()
    for d in (OUT, MAN, WORK):
        d.mkdir(parents=True, exist_ok=True)
    run_sha = R.git("rev-parse", "HEAD")
    if R.git("status", "--porcelain", "experiments/pwp", "tests/pwp"):
        log("WARNING: uncommitted changes under experiments/pwp or tests/pwp")
    hashes = check_inputs()
    ok, rep = repro()
    log("reproduction", "PASS" if ok else "FAIL")
    print(rep.to_string(), flush=True)
    if not ok:
        environment(run_sha, t0, hashes, ok)
        raise SystemExit("2.2 reproduction failed: stop (write pwp1_3_deviations.md and report back)")
    met, dif, cps, errs, prow, theta, ts = [], [], [], [], [], [], {}
    for cfg in CS:
        params, th, pr = fit_p1s(cfg, hashes)
        theta.append(th)
        prow.append(pr)
        blocks, cp, er, t_ = score_cfg(cfg, params)
        ts = ts or t_
        cps.append(cp)
        errs.append(er)
        m, d = score_tables(cfg, blocks)
        met += m
        dif += d
        del blocks
        gc.collect()
    met = pd.DataFrame(met + b3_reference())
    dif = pd.DataFrame(dif)
    write_csv(met, "pwp1_3_metrics.csv")
    write_csv(dif, "pwp1_3_paired_diff.csv")
    cp = pd.concat(cps, ignore_index=True).merge(pd.concat(theta, ignore_index=True).rename(columns={"C": "C_days"}),
                                                 on=["experiment", "sid", "C_days"], how="left")
    write_csv(cp, "pwp1_3_calib_params.csv")
    pr = pd.concat(prow, ignore_index=True)
    write_csv(pr, "pwp1_3_p1s_params.csv")
    fit_err = pr.assign(experiment=pr.config, C_days=np.nan, sid="", kind="P1S_max_nfev", variant="P1-S",
                        value=pr.hit_max_nfev.astype(int), n_mask=np.nan)[
        ["experiment", "C_days", "fold", "sid", "kind", "variant", "value", "n_mask"]]
    write_csv(pd.concat(errs + [fit_err], ignore_index=True), "pwp1_3_errors.csv")
    figures(met, ts)
    g = gate(met, dif, run_sha)
    environment(run_sha, t0, hashes, ok)
    log("outcome", g["outcome"], json.dumps({"H1": g["H1"], "H2": g["H2"]}))


if __name__ == "__main__":
    main()
