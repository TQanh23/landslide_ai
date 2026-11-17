"""pwp2_1: exploratory development and selection of the calibration-window rule (pwp2_1_plan.md, sections 2-4).

KHÁM PHÁ on data already seen (D2, D3, D4). Results only lock the procedure for pwp2_2; not confirmatory evidence.
Every record THIRD_PARTY_SENSOR. Research prototype; no forecast or landslide-warning claim. Nothing under
results/pwp1_*, experiments/pwp/pwp1_* or artifacts/gates/pwp1_* is written. Run once from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp2_1/run_pwp2_1.py
Stages: inputs -> reproduction (stops on failure) -> pass 1 (VWC, S per series; slope/S checks) -> scoring per fold
(sums on the common evaluation cells only, written per fold) -> tables, selection, blind flag, coverage -> figures.
Memory (~1.5 GB free): one fold at a time, float32 arrays, no full prediction arrays kept.
"""
import datetime as dt
import gc
import json
import pickle
import platform
import sys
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
from experiments.pwp.pwp1_3 import run_pwp1_3 as R3  # noqa: E402
from experiments.pwp.pwp2_1 import windows as W  # noqa: E402

OUT = Path("results/pwp2_1")
WORK = OUT / "work"
PA2, PA3 = R.OUT, Path("results/pwp1_3")
PROV = "THIRD_PARTY_SENSOR"
PLAN_SHA = "775da48829f2988305e19cad459a901830dd67f3"
CFGS = ["E2", "E2b"]
LIM = {"E2": (-100.0, 0.0), "E2b": (-90.0, 50.0)}
WET = {"E2": -10.0, "E2b": -2.0}
MIN_CELLS = {"E2": 4320, "E2b": 720}
EVAL_START = 90 * W.DAY
S_B = [0.90, 0.95, 0.98]
BIG_ERR, POS_KPA = 20.0, 0.5
HBIN = np.arange(0.0, 140.5, 0.5)  # |error| histogram bins (kPa)
REPRO_REF, TOL = 31.56, 0.05
FAMILY = ["W-fix", "W-range", "W-event", "W-split", "shrink"]
RULES = ([("W-fix", C) for C in (3, 7, 14, 30, 60, 90)] + [("W-range", r) for r in (0.03, 0.05, 0.08)]
         + [("W-event", k) for k in (1, 2, 3)] + [("W-split", d) for d in (0.03, 0.05)]
         + [("shrink", (C, kp)) for C in (7, 14) for kp in (1, 3, 10)])


def rlabel(fam, p):
    return f"{fam}({p[0]},{p[1]})" if fam == "shrink" else f"{fam}({p})"


RLAB = [rlabel(*r) for r in RULES]


def cand_list():
    out = []
    for (fam, _), rl in zip(RULES, RLAB):
        out += [("B0", rl, "K"), ("B1", rl, "K")] + ([("B1", rl, "K2")] if fam != "shrink" else [])
        out += [("P1", rl, "K")] + ([("P1", rl, "S")] if fam != "shrink" else [])
    return out + [("B0", "ORACLE", "K"), ("B1", "ORACLE", "K"), ("B1", "ORACLE", "K2"), ("P1", "ORACLE", "S")]


CANDS = cand_list()
CI = {c: i for i, c in enumerate(CANDS)}
B1C = [c for c in CANDS if c[0] == "B1"]
B1I = {c: i for i, c in enumerate(B1C)}


def log(*a):
    R.log(*a)


def write_csv(df, name):
    df.to_csv(OUT / name, index=False, lineterminator="\n")


# ---------------------------------------------------------------- inputs
def check_inputs():
    """Section 2: PA-1/PA-2 inputs vs pwp1_2_input_hashes.csv, PA-2 predictions vs pwp1_3_environment.json (abort on
    mismatch). Other read-only inputs are hashed and logged."""
    out = {}
    for r in pd.read_csv(PA2 / "pwp1_2_input_hashes.csv").itertuples():
        h = R.sha256(r.path)
        if h != r.sha256:
            raise SystemExit(f"SHA256 mismatch: {r.path} (pwp1_2_input_hashes.csv)")
        out[r.path] = {"sha256": h, "reference": "pwp1_2_input_hashes.csv", "match": True}
    env3 = json.loads((PA3 / "pwp1_3_environment.json").read_text(encoding="utf-8"))["input_sha256"]
    for cfg in CFGS + ["E6"]:
        for f in [f"{cfg}.parquet"] + ([f"{cfg}__b3_s29.parquet", f"{cfg}__b3_s41.parquet"] if cfg == "E2" else []):
            p = (PA2 / "preds" / f).as_posix()
            h = R.sha256(p)
            if p in env3:
                if h != env3[p]["sha256"]:
                    raise SystemExit(f"SHA256 mismatch: {p} (pwp1_3_environment.json)")
                out[p] = {"sha256": h, "reference": "pwp1_3_environment.json", "match": True}
            else:
                out[p] = {"sha256": h, "reference": "PA-2 run ea405b2 (read only, not in PA-3 env)", "match": ""}
    for p in [PA3 / "pwp1_3_p1s_params.csv", PA2 / "pwp1_2_p1_params.csv", PA2 / "pwp1_2_metrics.csv",
              PA2 / "pwp1_2_e6_units.csv"] + sorted(PA2.glob("manifests/E2__*.json")) + sorted(PA2.glob("manifests/E2b__*.json")):
        if "__b3_" in p.name:
            continue
        out[p.as_posix()] = {"sha256": R.sha256(p), "reference": "read only", "match": ""}
    return out


# ---------------------------------------------------------------- reproduction
def repro():
    """W-fix(14) + K on the PA-2 mask (after the 14-day window, PA-2 day 0 and cell set): B1 pooled RMSE = 31.56."""
    sse_a = sse_b = 0.0
    n = 0
    for fold in R3.pa2_folds("E2"):
        df = R3.pa2_fold("E2", fold)
        for sid, sl in R3.by_sid(df):
            y, P, _, cells, _ = R3.pa2_cells(sl, 14, -100.0, 0.0)
            sse_a += float(np.sum((P["B1"][cells] - y[cells]) ** 2))
            d0 = pd.Timestamp(sl.day0.iat[0], tz="UTC")
            win = W.w_fix(d0, 14).mask(sl.t)
            u, _ = W.calib_K(sl.B1.to_numpy(float), y, win, float(sl.b0_mean.iat[0]))
            u = MD.clip_pred(u, -100.0, 0.0)
            sse_b += float(np.sum((u[cells] - y[cells]) ** 2))
            n += int(cells.sum())
        del df
        gc.collect()
    met = pd.read_csv(PA2 / "pwp1_2_metrics.csv")
    e2 = met[(met.experiment == "E2") & (met.sensitivity == "main") & (met.unit_type == "pooled")].set_index("model")
    pa2 = float(e2.at["B1", "RMSE"])
    rows = []
    for name, sse in (("RMSE_pooled_B1_WFIX14_K_pa2_code", sse_a), ("RMSE_pooled_B1_WFIX14_K_pwp2_1_code", sse_b)):
        v = float(np.sqrt(sse / n))
        rows.append({"check": name, "reference": REPRO_REF, "pa2_metrics_csv": pa2, "rerun": v,
                     "abs_diff": abs(v - REPRO_REF), "tolerance": f"abs <= {TOL} kPa", "pass": abs(v - REPRO_REF) <= TOL})
    rows.append({"check": "n_cells_pa2_mask_C14", "reference": float(e2.at["B1", "n_cells"]),
                 "pa2_metrics_csv": float(e2.at["B1", "n_cells"]), "rerun": float(n),
                 "abs_diff": abs(n - e2.at["B1", "n_cells"]), "tolerance": "equal", "pass": n == int(e2.at["B1", "n_cells"])})
    return rows


# ---------------------------------------------------------------- pass 1: VWC and S per series
def p1_params(cfg):
    a = pd.read_csv(PA2 / "pwp1_2_p1_params.csv")
    b = pd.read_csv(PA3 / "pwp1_3_p1s_params.csv")
    keys = ["alpha", "n", "s_star", "a", "tau"]
    pk = {r.fold: {k: float(getattr(r, k)) for k in keys} for r in a[a.config == cfg].itertuples()}
    ps = {r.fold: {k: float(getattr(r, k)) for k in keys} for r in b[b.config == cfg].itertuples()}
    return pk, ps


def manifest(cfg, fold):
    return json.loads((PA2 / "manifests" / f"{cfg}__{fold}.json").read_text(encoding="utf-8"))


def p1_raw(S, prm, step_h, lo, hi):
    return MD.clip_pred(MD.m61(np.asarray(S, float), step_h=step_h, **prm), lo, hi)


def pass1(cfg):
    """VWC and causal S of every test series, aligned to the PA-2 prediction rows; checks that the manifest B1 slope
    and the PA-2 P1 parameters reproduce the stored raw predictions. Returns {sid: dict(y, vwc, S)} (float32)."""
    pk, _ = p1_params(cfg)
    lo, hi = LIM[cfg]
    store, chk = {}, []
    for fold in R3.pa2_folds(cfg):
        df = pq.read_table(PA2 / "preds" / f"{cfg}.parquet", columns=["sid", "dataset", "t", "y", "B1", "P1"],
                           filters=[("fold", "=", fold)]).to_pandas()
        b1 = manifest(cfg, fold)["models"]["B1"]
        for sid, sl in R3.by_sid(df):
            s = R.base(sid)
            assert len(s) == len(sl) and R3.same_t(s.t, sl.t), sid
            S = F.series_S(s)
            step_h = R.STEP_H[sl.dataset.iat[0]]
            rb1 = np.where(np.isnan(s.vwc), np.nan, b1["slope"] * (s.vwc - b1["vwc_mean"]))
            rp1 = p1_raw(S, pk[fold], step_h, lo, hi)
            sb1, sp1 = sl.B1.to_numpy(float), sl.P1.to_numpy(float)
            chk.append({"experiment": cfg, "fold": fold, "sid": sid,
                        "max_abs_B1_manifest_vs_stored": float(np.nanmax(np.abs(rb1 - sb1))) if (~np.isnan(sb1)).any() else 0.0,
                        "B1_nan_equal": bool(np.array_equal(np.isnan(rb1), np.isnan(sb1))),
                        "max_abs_P1_recomputed_vs_stored": float(np.nanmax(np.abs(rp1 - sp1))) if (~np.isnan(sp1)).any() else 0.0,
                        "P1_nan_equal": bool(np.array_equal(np.isnan(rp1), np.isnan(sp1)))})
            store[sid] = {"y": sl.y.to_numpy(np.float32), "vwc": s.vwc.astype(np.float32), "S": S.astype(np.float32),
                          "step_h": step_h}
            s.cache.clear()
        R._SER.clear()
        R._GRID.clear()
        del df
        gc.collect()
        log("pass1", cfg, fold)
    return store, chk


def b_prior(cfg, store):
    """3.2 shrink: b_tn per fold = median over the fold's training series of mean(y - yhat) over the whole series
    (bins with valid y and yhat), yhat = the fold's B1 (manifest slope) or P1 (PA-2 parameters); no refit. A training
    series without any such bin has no mean and is left out (D3: Toro Negro 50 cm has no P1 prediction)."""
    pk, _ = p1_params(cfg)
    lo, hi = LIM[cfg]
    out = {}
    for fold in R3.pa2_folds(cfg):
        man = manifest(cfg, fold)
        b1 = man["models"]["B1"]
        vb, vp = [], []
        for sid in man["train_series"]:
            d = store[sid]
            y, v = d["y"].astype(float), d["vwc"].astype(float)
            m = ~np.isnan(y) & ~np.isnan(v)
            if m.any():
                vb.append(float(np.mean(y[m] - b1["slope"] * (v[m] - b1["vwc_mean"]))))
            p = p1_raw(d["S"].astype(float), pk[fold], d["step_h"], lo, hi)
            m = ~np.isnan(y) & ~np.isnan(p)
            if m.any():
                vp.append(float(np.mean(y[m] - p[m])))
        out[fold] = {"B1": float(np.median(vb)), "P1": float(np.median(vp)), "n_train": len(man["train_series"]),
                     "n_used_B1": len(vb), "n_used_P1": len(vp)}
        assert not np.isnan([out[fold]["B1"], out[fold]["P1"]]).any(), (cfg, fold, out[fold])
    return out


# ---------------------------------------------------------------- windows and candidates of one series
def make_window(fam, p, t, vwc, rain, day0, step_h):
    if fam == "W-fix":
        return W.w_fix(day0, p)
    if fam == "W-range":
        return W.w_range(t, vwc, day0, p)
    if fam == "W-event":
        return W.w_event(t, rain, day0, p, step_h)
    if fam == "W-split":
        return W.w_split(t, vwc, day0, p)
    return W.w_fix(day0, p[0])


class Acc:
    """Per-series sums on the common evaluation cells."""

    def __init__(self, unit, sid):
        k, kb = len(CANDS), len(B1C)
        self.unit, self.sid = unit, sid
        self.n = self.n_wet = 0
        self.n_on = np.zeros(len(S_B))
        self.sse, self.aew = np.zeros(k), np.zeros(k)
        self.sse_on, self.nbig, self.nbig_on = np.zeros((kb, len(S_B))), np.zeros(kb), np.zeros((kb, len(S_B)))
        self.h_on, self.h_off = np.zeros((kb, len(S_B), len(HBIN) - 1)), np.zeros((kb, len(S_B), len(HBIN) - 1))

    def add(self, c, e, wet, on):
        i = CI[c]
        self.sse[i] += float(np.sum(e ** 2))
        self.aew[i] += float(np.sum(np.abs(e[wet])))
        if c in B1I:
            j, a = B1I[c], np.abs(e)
            big = a > BIG_ERR
            self.nbig[j] += int(big.sum())
            for q in range(len(S_B)):
                self.sse_on[j, q] += float(np.sum(e[on[q]] ** 2))
                self.nbig_on[j, q] += int((big & on[q]).sum())
                self.h_on[j, q] += np.histogram(np.minimum(a[on[q]], HBIN[-1] - 1e-9), HBIN)[0]
                self.h_off[j, q] += np.histogram(np.minimum(a[~on[q]], HBIN[-1] - 1e-9), HBIN)[0]


def score_series(cfg, sl, d, prm_s, btn):
    lo, hi = LIM[cfg]
    t = pd.DatetimeIndex(sl.t)
    y = sl.y.to_numpy(float)
    vwc, S = d["vwc"].astype(float), d["S"].astype(float)
    step_h = d["step_h"]
    rain = sl.rain.to_numpy(float)
    raw = {"B0": sl.B0.to_numpy(float), "B1": sl.B1.to_numpy(float), "P1": sl.P1.to_numpy(float)}
    bemp = {"B0": 0.0, "B1": float(sl.b0_mean.iat[0]), "P1": 0.0}
    day0 = W.day0_of(t, y, vwc)
    pa2_day0 = pd.Timestamp(sl.day0.iat[0], tz="UTC")
    cells = sl.mask_base.to_numpy() & np.asarray(t >= day0 + EVAL_START) & ~np.isnan(raw["P1"])
    n_cells = int(cells.sum())
    base = {"experiment": cfg, "sid": sl.sid.iat[0], "unit": sl.unit.iat[0], "day0": day0, "pa2_day0": pa2_day0,
            "n_eval_cells": n_cells, "excluded": n_cells < MIN_CELLS[cfg]}
    wrows, errs = [], []
    acc = None
    if not base["excluded"]:
        acc = Acc(sl.unit.iat[0], sl.sid.iat[0])
        yc = y[cells]
        wet = yc > WET[cfg]
        on = [S[cells] >= sb for sb in S_B]
        acc.n, acc.n_wet = n_cells, int(wet.sum())
        acc.n_on = np.array([o.sum() for o in on], float)

    def put(c, u):
        u = MD.clip_pred(u, lo, hi)[cells]
        # D3: run 1 filled NaN with lo and hid a NaN prior; a NaN on the common cells is now fatal
        assert not np.isnan(u).any(), (cfg, base["sid"], c, int(np.isnan(u).sum()))
        acc.add(c, u - yc, wet, on)

    for (fam, p), rl in zip(RULES, RLAB):
        w = make_window(fam, p, t, vwc, rain, day0, step_h)
        win = w.mask(t)
        rng = W.vwc_range(vwc, win)
        row = {**base, "rule": rl, "family": fam, "days": w.days,
               "intervals": ";".join(f"{a.isoformat()}/{b.isoformat()}" for a, b in w.intervals),
               "vwc_range": rng, "n_window_cells_B1": int((win & ~np.isnan(y) & ~np.isnan(raw["B1"])).sum()),
               "cap": w.flags.get("cap", False), "no_revisit": w.flags.get("no_revisit", False),
               "n_events_counted": w.flags.get("n_events", np.nan)}
        if fam == "shrink":
            uB0, _ = W.calib_K(raw["B0"], y, win)
            uB1, bB1, wB1 = W.calib_shrink(raw["B1"], y, win, rng, p[1], btn["B1"], bemp["B1"])
            uP1, bP1, _ = W.calib_shrink(raw["P1"], y, win, rng, p[1], btn["P1"], bemp["P1"])
            row.update({"shrink_w": wB1, "b_tn_B1": btn["B1"], "b_tn_P1": btn["P1"], "b_B1": bB1, "b_P1_K": bP1})
            if acc:
                put(("B0", rl, "K"), uB0), put(("B1", rl, "K"), uB1), put(("P1", rl, "K"), uP1)
        else:
            uB0, _ = W.calib_K(raw["B0"], y, win)
            uB1, bB1 = W.calib_K(raw["B1"], y, win, bemp["B1"])
            uK2, (g, b2), fb = W.calib_K2(raw["B1"], y, win, rng, bemp["B1"])
            uP1, bP1 = W.calib_K(raw["P1"], y, win)
            uS, dS, ok = CB.calib_S(S, y, win, prm_s, step_h, lo, hi)
            if not ok:
                errs.append({"experiment": cfg, "sid": base["sid"], "candidate": f"P1|{rl}|S", "kind": "minimize_scalar_failed", "value": 1})
            row.update({"b_B1": bB1, "K2_fallback_B1": fb, "g_K2": g, "b_K2": b2, "b_P1_K": bP1, "delta_P1_S": dS})
            if acc:
                put(("B0", rl, "K"), uB0), put(("B1", rl, "K"), uB1), put(("B1", rl, "K2"), uK2)
                put(("P1", rl, "K"), uP1), put(("P1", rl, "S"), uS)
        wrows.append(row)
    if acc:  # oracle: calibration parameters estimated on the evaluation cells themselves
        rng = W.vwc_range(vwc, cells)
        put(("B0", "ORACLE", "K"), W.calib_K(raw["B0"], y, cells)[0])
        put(("B1", "ORACLE", "K"), W.calib_K(raw["B1"], y, cells, bemp["B1"])[0])
        uK2, (g, _), fb = W.calib_K2(raw["B1"], y, cells, rng, bemp["B1"])
        put(("B1", "ORACLE", "K2"), uK2)
        uS, dS, ok = CB.calib_S(S, y, cells, prm_s, step_h, lo, hi)
        put(("P1", "ORACLE", "S"), uS)
        wrows.append({**base, "rule": "ORACLE", "family": "ORACLE", "days": np.nan, "intervals": "eval_cells",
                      "vwc_range": rng, "K2_fallback_B1": fb, "g_K2": g, "delta_P1_S": dS})
    return acc, wrows, errs


def score_cfg(cfg, store, btn):
    _, ps = p1_params(cfg)
    accs, wrows, errs = [], [], []
    cols = ["sid", "unit", "dataset", "fold", "day0", "t", "y", "rain", "mask_base", "b0_mean", "B0", "B1", "P1"]
    for fold in R3.pa2_folds(cfg):
        df = pq.read_table(PA2 / "preds" / f"{cfg}.parquet", columns=cols, filters=[("fold", "=", fold)]).to_pandas()
        fa, fw, fe = [], [], []
        for sid, sl in R3.by_sid(df):
            a, w, e = score_series(cfg, sl, store[sid], ps[fold], btn[fold])
            fa += [a] if a else []
            fw += [{**r, "fold": fold} for r in w]
            fe += e
        with open(WORK / f"{cfg}__{fold}.pkl", "wb") as f:  # per-fold results on disk (memory note in section 2)
            pickle.dump((fa, fw, fe), f)
        accs += fa
        wrows += fw
        errs += fe
        del df
        gc.collect()
        log("score", cfg, fold, f"{len(fa)} series scored")
    return accs, wrows, errs


# ---------------------------------------------------------------- tables
def units_sum(accs):
    """Per-unit (station / pit) sums: the bootstrap blocks."""
    us = sorted({a.unit for a in accs})
    U = {u: [a for a in accs if a.unit == u] for u in us}
    n = np.array([sum(a.n for a in U[u]) for u in us], float)
    nw = np.array([sum(a.n_wet for a in U[u]) for u in us], float)
    sse = np.array([sum(a.sse for a in U[u]) for u in us])
    aew = np.array([sum(a.aew for a in U[u]) for u in us])
    return us, n, nw, sse, aew


def bootstrap_rmse(n, sse):
    """(1 000, K) pooled RMSE per draw, paired over unit blocks (seed 17, `metrics.block_bootstrap`)."""
    return M.block_bootstrap(list(range(len(n))), lambda pick: np.sqrt(sse[pick].sum(0) / n[pick].sum()),
                             n_boot=R.N_BOOT, seed=R.BOOT_SEED)


def b0_of(c):
    return CI[("B0", c[1], "K")]


def candidate_table(cfg, accs, wdf):
    us, n, nw, sse, aew = units_sum(accs)
    rm = np.sqrt(sse.sum(0) / n.sum())
    mae = aew.sum(0) / nw.sum() if nw.sum() else np.full(len(CANDS), np.nan)
    bs = bootstrap_rmse(n, sse)
    inc = wdf[(wdf.experiment == cfg) & ~wdf.excluded]
    rows = []
    for c in CANDS:
        i, j = CI[c], b0_of(c)
        ss_bs = 1 - bs[:, i] / bs[:, j]
        wr = inc[inc.rule == c[1]]
        fam = c[1].split("(")[0]
        role = ("oracle" if c[1] == "ORACLE" else "baseline" if c[0] == "B0" else
                "select" if (c[0] == "B1" and cfg == "E2") else "report")
        fb = int(wr.K2_fallback_B1.fillna(False).astype(bool).sum()) if (c[0] == "B1" and c[2] == "K2") else 0
        rows.append({"experiment": cfg, "model": c[0], "rule": c[1], "family": fam,
                     "param": c[1][len(fam) + 1:-1] if c[1] != "ORACLE" else "", "calib": c[2], "role": role,
                     "n_cells": int(n.sum()), "n_series": len(accs), "n_units": len(us), "RMSE": float(rm[i]),
                     "RMSE_ci_2.5": M.ci95(bs[:, i])[0], "RMSE_ci_97.5": M.ci95(bs[:, i])[1], "MAE_wet": float(mae[i]),
                     "SS": float(1 - rm[i] / rm[j]), "SS_ci_2.5": M.ci95(ss_bs)[0], "SS_ci_97.5": M.ci95(ss_bs)[1],
                     "days_median": float(wr.days.median()) if c[1] != "ORACLE" else np.nan,
                     "days_p90": float(wr.days.quantile(0.9)) if c[1] != "ORACLE" else np.nan,
                     "days_max": float(wr.days.max()) if c[1] != "ORACLE" else np.nan,
                     "n_cap": int(wr.cap.fillna(False).astype(bool).sum()) if c[1] != "ORACLE" else 0,
                     "n_no_revisit": int(wr.no_revisit.fillna(False).astype(bool).sum()) if c[1] != "ORACLE" else 0,
                     "n_fallback_K": fb})
    return pd.DataFrame(rows), bs


def simplicity(r):
    return (FAMILY.index(r.family), 0 if r.calib == "K" else 1)


def select(cand):
    """Section 4, steps 1-3 (E2, B1 only)."""
    e2 = cand[(cand.experiment == "E2") & (cand.role == "select")]
    ok = e2[e2.days_median <= 30].sort_values("RMSE").reset_index(drop=True)
    best, nxt = ok.iloc[0], ok.iloc[1]
    gap = float(nxt.RMSE - best.RMSE)
    step3 = "not applied (gap >= 1 kPa)"
    pick = best
    if gap < 1.0:
        if nxt.days_median != best.days_median:
            pick = min((best, nxt), key=lambda r: r.days_median)
            step3 = "gap < 1 kPa: fewer median tensiometer days"
        else:
            sb, sn = simplicity(best), simplicity(nxt)
            pick = nxt if sn < sb else best
            step3 = "gap < 1 kPa, equal median days: simpler rule" if sn != sb else "gap < 1 kPa, full tie: lower RMSE"
    info = {"step1_n_eligible": int(len(ok)), "step1_n_excluded_days_gt_30": int((e2.days_median > 30).sum()),
            "step1_excluded": e2[e2.days_median > 30][["rule", "calib", "days_median"]].to_dict("records"),
            "step2_best": {k: best[k] for k in ("rule", "calib", "RMSE", "days_median")},
            "step2_next": {k: nxt[k] for k in ("rule", "calib", "RMSE", "days_median")},
            "step3_gap_kPa": gap, "step3_outcome": step3,
            "ranking_top10": ok.head(10)[["rule", "calib", "RMSE", "days_median"]].to_dict("records")}
    return ("B1", pick.rule, pick.calib), info


def paired(cfg, cand, bs, sel):
    rows = []
    for ref in [("B1", "W-fix(14)", "K"), ("B1", "ORACLE", "K")]:
        d = bs[:, CI[sel]] - bs[:, CI[ref]]
        r = cand[(cand.experiment == cfg)].set_index(["model", "rule", "calib"]).RMSE
        lo, hi = M.ci95(d)
        rows.append({"experiment": cfg, "comparison": f"{'|'.join(sel)} - {'|'.join(ref)}",
                     "RMSE_selected": float(r[sel]), "RMSE_ref": float(r[ref]), "dRMSE": float(r[sel] - r[ref]),
                     "ci_2.5": lo, "ci_97.5": hi, "n_boot": R.N_BOOT, "seed": R.BOOT_SEED, "blocks": "unit"})
    return rows


def blind_table(accs, sel):
    """3.5 on E2 evaluation cells, B1 with the selected candidate (and W-fix(14) K for reference)."""
    rows = []
    n = sum(a.n for a in accs)
    n_on = sum(a.n_on for a in accs)
    for c in [sel, ("B1", "W-fix(14)", "K")]:
        j, i = B1I[c], CI[c]
        sse = sum(a.sse[i] for a in accs)
        sse_on = sum(a.sse_on[j] for a in accs)
        nbig, nbig_on = sum(a.nbig[j] for a in accs), sum(a.nbig_on[j] for a in accs)
        for q, sb in enumerate(S_B):
            rows.append({"experiment": "E2", "candidate": "|".join(c), "s_b": sb, "n_cells": n,
                         "n_flag_on": int(n_on[q]), "frac_time_flag_on": n_on[q] / n,
                         "RMSE_flag_on": float(np.sqrt(sse_on[q] / n_on[q])) if n_on[q] else np.nan,
                         "RMSE_flag_off": float(np.sqrt((sse - sse_on[q]) / (n - n_on[q]))),
                         "n_abs_err_gt_20": int(nbig), "pct_abs_err_gt_20_in_flag_on": 100 * nbig_on[q] / nbig if nbig else np.nan})
    return pd.DataFrame(rows)


def choose_sb(bt, sel):
    x = bt[bt.candidate == "|".join(sel)]
    ok = x[x.frac_time_flag_on <= 0.20]
    if len(ok):
        return float(ok.s_b.min()), "smallest s_b with flag-on time <= 20 % on E2"
    return 0.98, "no s_b with flag-on time <= 20 % on E2: 0.98 taken (section 4, step 4)"


def positive_coverage(e2b_store):
    """3.5: whole series, no calibration. D3 (E2b) pits with positive cells (SP7 always), D4 Sitka SP1/SP2 and the
    D2 piezometer columns of E6 (12 E6 units = 11 D2 stations + Sitka). Positive = target > 0.5 kPa."""
    units = pd.read_csv(PA2 / "pwp1_2_e6_units.csv").set_index("sid")
    rows = []

    def one(sid, unit, ds, y, S, src):
        valid = ~np.isnan(y) & ~np.isnan(S)
        pos = (y > POS_KPA) & valid
        r = {"source": src, "dataset": ds, "unit": unit, "sid": sid, "n_valid_cells": int(valid.sum()),
             "n_pos_cells": int(pos.sum()), "n_pos_cells_S_nan": int(((y > POS_KPA) & np.isnan(S)).sum()),
             "frac_pos_events_A5": float(units.at[sid, "frac_pos_full"]) if sid in units.index else np.nan}
        r["note"] = ("positive all year (frac_pos_events_A5 = 1): coverage does not discriminate" if unit == "Sitka" and "SP2" in sid
                     else ">= 80 % of A5 events positive: coverage does not discriminate" if r["frac_pos_events_A5"] >= 0.8 else "")
        for sb in S_B:
            on = S >= sb
            r[f"pct_time_on_{sb}"] = 100 * float(on[valid].mean()) if valid.any() else np.nan
            r[f"pct_pos_on_{sb}"] = 100 * float(on[pos].mean()) if pos.any() else np.nan
        rows.append(r)

    for sid, d in e2b_store.items():
        y, S = d["y"].astype(float), d["S"].astype(float)
        unit = sid.split("|")[1]
        if (y > POS_KPA).any() or unit == "SP7":
            one(sid, unit, "D3", y, S, "E2b (D3 pit)")
    df = pq.read_table(PA2 / "preds" / "E6.parquet", columns=["sid", "unit", "dataset", "t", "y"]).to_pandas()
    for sid, sl in R3.by_sid(df):
        s = R.base(sid)
        assert len(s) == len(sl) and R3.same_t(s.t, sl.t), sid
        one(sid, sl.unit.iat[0], sl.dataset.iat[0], sl.y.to_numpy(float), F.series_S(s), "E6 (D2 piezometer / D4)")
        R._SER.clear()
        R._GRID.clear()
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- figures
FCOL = {"W-fix": "#2a78d6", "W-range": "#eb6834", "W-event": "#1baf7a", "W-split": "#eda100", "shrink": "#e87ba4"}
FMARK = {"K": "o", "K2": "^"}


def style(ax):
    ax.grid(alpha=0.25, lw=0.5)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)


def figures(cand, sel, accs, cov, sb):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    e2 = cand[cand.experiment == "E2"].set_index(["model", "rule", "calib"])
    x = cand[(cand.experiment == "E2") & (cand.role == "select")]
    fig, ax = plt.subplots(figsize=(9, 5))
    for fam in FAMILY:
        for cal in ("K", "K2"):
            z = x[(x.family == fam) & (x.calib == cal)]
            if len(z):
                ax.scatter(z.days_median, z.RMSE, s=60, color=FCOL[fam], marker=FMARK[cal], edgecolor="white",
                           linewidth=1.5, zorder=3, label=f"{fam} {cal}")
    s = e2.loc[sel]
    ax.scatter([s.days_median], [s.RMSE], s=220, facecolor="none", edgecolor="#111111", lw=1.4, zorder=4)
    ax.annotate(f"chọn: {sel[1]} {sel[2]} ({s.RMSE:.1f})", (s.days_median, s.RMSE), xytext=(10, -16),
                textcoords="offset points", fontsize=8, color="#111111")
    for key, lab in ((("B1", "ORACLE", "K"), "oracle B1-K"), (("B0", "W-fix(14)", "K"), "B0 W-fix(14)")):
        v = float(e2.loc[key].RMSE)
        ax.axhline(v, color="#8a8a85", lw=1.2, ls=":" if "B0" in lab else "--", zorder=1)
        ax.text(1, v, f"{lab} {v:.1f}", fontsize=8, va="bottom", color="#444444")
    ax.axvline(30, color="#444444", lw=1.0, ls="-", alpha=0.6, zorder=1)
    ax.text(30.5, ax.get_ylim()[1], "trung vị 30 ngày", fontsize=8, va="top", color="#444444")
    ax.set_xlim(0, 104)
    ax.set_xlabel("trung vị số ngày tensiometer theo chuỗi")
    ax.set_ylabel("RMSE gộp E2 (kPa)")
    ax.set_title("E2 (D2, bỏ một trạm), B1: RMSE theo số ngày tensiometer (KHÁM PHÁ, THIRD_PARTY_SENSOR)", fontsize=10)
    style(ax)
    ax.legend(ncol=5, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    fig.tight_layout()
    fig.savefig(OUT / "pwp2_1_fig_rmse_vs_days.png", dpi=150)
    plt.close(fig)

    q = S_B.index(sb)
    j = B1I[sel]
    h_on, h_off = sum(a.h_on[j, q] for a in accs), sum(a.h_off[j, q] for a in accs)
    mid = HBIN[1:]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.6), gridspec_kw={"width_ratios": [1, 1.3]})
    for h, lab, col in ((h_off, "cờ tắt", "#2a78d6"), (h_on, "cờ bật", "#eb6834")):
        a1.plot(mid, np.cumsum(h) / h.sum(), color=col, lw=2, label=f"{lab} (n = {int(h.sum()):,})".replace(",", " "))
    a1.axvline(BIG_ERR, color="#8a8a85", lw=1, ls=":")
    a1.set_xlim(0, 100)
    a1.set_xlabel("|sai số| B1 (kPa)")
    a1.set_ylabel("tỉ lệ ô tích lũy")
    a1.set_title(f"E2, {sel[1]} {sel[2]}, s_b = {sb}", fontsize=10)
    a1.legend(frameon=False, fontsize=8, loc="lower right")
    style(a1)
    c = cov.copy()
    c["lab"] = c.dataset + " " + c.sid.str.split("|").str[1] + " " + c.sid.str.split("|").str[3].str.replace("_", " ")
    yy = np.arange(len(c))
    a2.barh(yy + 0.2, c[f"pct_pos_on_{sb}"], height=0.38, color="#eb6834", label="% ô dương khi cờ bật")
    a2.barh(yy - 0.2, c[f"pct_time_on_{sb}"], height=0.38, color="#8a8a85", label="% thời gian cờ bật")
    a2.set_yticks(yy, [f"{l} (n+ = {n})" + (" *" if note else "") for l, n, note in zip(c.lab, c.n_pos_cells, c.note)],
                  fontsize=7)
    a2.invert_yaxis()
    a2.set_xlim(0, 100)
    a2.set_xlabel("%  (* = độ bao không phân biệt được, xem báo cáo)")
    a2.set_title("độ bao áp lực dương (> 0,5 kPa), toàn chuỗi", fontsize=10)
    a2.legend(frameon=False, fontsize=8, loc="lower right")
    style(a2)
    fig.suptitle("Cờ mù S(t) ≥ s_b (KHÁM PHÁ, THIRD_PARTY_SENSOR)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "pwp2_1_fig_blind_flag.png", dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------- main
def environment(run_sha, t0, hashes, extra):
    import matplotlib
    import pyarrow
    import scipy
    env = {"milestone": "pwp2_1", "analysis_type": "EXPLORATORY_DEV", "started_utc": t0,
           "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "python": sys.version,
           "platform": platform.platform(), "packages": {"numpy": np.__version__, "pandas": pd.__version__,
           "scipy": scipy.__version__, "pyarrow": pyarrow.__version__, "matplotlib": matplotlib.__version__},
           "run_commit_sha": run_sha, "plan_commit_sha": PLAN_SHA, "input_sha256": hashes, "n_boot": R.N_BOOT,
           "boot_seed": R.BOOT_SEED, "provenance": PROV, **extra}
    R.write_json(env, OUT / "pwp2_1_environment.json")


def main():
    t0 = dt.datetime.now(dt.timezone.utc).isoformat()
    for d in (OUT, WORK):
        d.mkdir(parents=True, exist_ok=True)
    run_sha = R.git("rev-parse", "HEAD")
    dirty = R.git("status", "--porcelain", "experiments/pwp", "tests/pwp")
    if dirty:
        log("WARNING: uncommitted changes under experiments/pwp or tests/pwp:", dirty)
    hashes = check_inputs()
    log("inputs OK")
    rep = repro()
    log("reproduction", rep)
    ok = all(r["pass"] for r in rep)
    if not ok:
        write_csv(pd.DataFrame(rep), "pwp2_1_repro_check.csv")
        environment(run_sha, t0, hashes, {"repro_pass": False})
        raise SystemExit("reproduction failed: stop and report back")
    accs_all, wrows, errs, cands, bss, stores, chk = {}, [], [], [], {}, {}, []
    for cfg in CFGS:
        store, ck = pass1(cfg)
        chk += ck
        btn = b_prior(cfg, store)
        R.write_json(btn, WORK / f"{cfg}_b_prior.json")
        accs, w, e = score_cfg(cfg, store, btn)
        accs_all[cfg] = accs
        wrows += w
        errs += e
        if cfg == "E2b":
            stores[cfg] = store
        else:
            del store
        gc.collect()
    ckdf = pd.DataFrame(chk)
    rep += [{"check": "max_abs_B1_manifest_slope_vs_stored_raw", "reference": 0.0, "pa2_metrics_csv": np.nan,
             "rerun": float(ckdf.max_abs_B1_manifest_vs_stored.max()), "abs_diff": float(ckdf.max_abs_B1_manifest_vs_stored.max()),
             "tolerance": "info (<= 1e-9 expected)", "pass": bool(ckdf.max_abs_B1_manifest_vs_stored.max() <= 1e-9 and ckdf.B1_nan_equal.all())},
            {"check": "max_abs_P1_recomputed_S_vs_stored_raw", "reference": 0.0, "pa2_metrics_csv": np.nan,
             "rerun": float(ckdf.max_abs_P1_recomputed_vs_stored.max()), "abs_diff": float(ckdf.max_abs_P1_recomputed_vs_stored.max()),
             "tolerance": "info (<= 1e-9 expected)", "pass": bool(ckdf.max_abs_P1_recomputed_vs_stored.max() <= 1e-9 and ckdf.P1_nan_equal.all())}]
    write_csv(pd.DataFrame(rep), "pwp2_1_repro_check.csv")
    wdf = pd.DataFrame(wrows)
    for cfg in CFGS:
        c, bs = candidate_table(cfg, accs_all[cfg], wdf)
        cands.append(c)
        bss[cfg] = bs
    cand = pd.concat(cands, ignore_index=True)
    write_csv(cand, "pwp2_1_candidates.csv")
    write_csv(wdf, "pwp2_1_windows.csv")
    sel, sinfo = select(cand)
    log("selected", sel, sinfo["step3_outcome"])
    pdiff = pd.DataFrame(sum((paired(cfg, cand, bss[cfg], sel) for cfg in CFGS), []))
    write_csv(pdiff, "pwp2_1_paired_diff.csv")
    bt = blind_table(accs_all["E2"], sel)
    sb, sb_note = choose_sb(bt, sel)
    bt["selected_s_b"] = bt.s_b == sb
    write_csv(bt, "pwp2_1_blind_flag.csv")
    cov = positive_coverage(stores["E2b"])
    cov["selected_s_b"] = sb
    write_csv(cov, "pwp2_1_positive_coverage.csv")
    write_csv(pd.DataFrame(errs, columns=["experiment", "sid", "candidate", "kind", "value"]), "pwp2_1_errors.csv")
    figures(cand, sel, accs_all["E2"], cov, sb)
    excl = wdf[wdf.excluded & (wdf.rule == RLAB[0])][["experiment", "sid", "n_eval_cells"]].to_dict("records")
    r = cand[cand.experiment == "E2"].set_index(["model", "rule", "calib"])
    selection = {"milestone": "pwp2_1", "analysis_type": "EXPLORATORY_DEV", "provenance": PROV,
                 "selected": {"model": sel[0], "rule": sel[1], "calib": sel[2], "RMSE_E2": float(r.loc[sel].RMSE),
                              "days_median_E2": float(r.loc[sel].days_median)},
                 "s_b": sb, "s_b_rule": sb_note,
                 "s_b_values": bt[bt.candidate == "|".join(sel)][["s_b", "frac_time_flag_on"]].to_dict("records"),
                 "selection_steps": sinfo, "excluded_series": excl,
                 "day0": "first bin with valid target and valid VWC (deviation D2)",
                 "eval_cells": "A2 mask, t >= day0 + 90 d, P1 prediction present; same cells for every candidate",
                 "series_exclusion": "< 30 days of evaluation cells (4 320 bins D2, 720 bins D3)",
                 "plan_commit_sha": PLAN_SHA, "run_commit_sha": run_sha,
                 "note": "Selected and evaluated on the same data: numbers are optimistic. Confirmation only from "
                         "pwp2_2. Experimental prototype; no landslide forecast or warning claim."}
    R.write_json(selection, OUT / "pwp2_1_selection.json")
    environment(run_sha, t0, hashes, {"repro_pass": True, "dirty_at_start": dirty,
                                      "n_errors": len(errs), "selected": "|".join(sel), "s_b": sb})
    log("done", sel, sb)


if __name__ == "__main__":
    main()
