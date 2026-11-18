"""pwp2_2: confirmation of the pwp2_1 calibration procedure (and H-P) on USGS Portland West Hills, run once.

Plan: experiments/pwp/pwp2_2/pwp2_2_plan.md (section 7 of pwp2_0, locked values, A1, A2, A3). G0 = PASS_TEMPORAL:
every conclusion is about temporal generalisation on one temperate slope, not transfer between sites.
Every record THIRD_PARTY_SENSOR. Research prototype; no landslide forecast or warning claim. Run from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp2_2/run_pwp2_2.py
Stages: input hashes -> D2 slope (secondary split) -> Portland grid, QC, series -> one leave-one-series-out fold at a
time (fit B1, P1; predictions written to disk) -> scoring with water-year block bootstrap -> figures, gate.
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

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.common import features as F  # noqa: E402
from experiments.pwp.common import metrics as M  # noqa: E402
from experiments.pwp.common import models as MD  # noqa: E402
from experiments.pwp.pwp1_0 import run_pwp1_0_data_audit as A0  # noqa: E402
from experiments.pwp.pwp2_1 import windows as W  # noqa: E402
from experiments.pwp.pwp2_2 import audit_pwp2_2a as AU  # noqa: E402

OUT = Path("results/pwp2_2")
WORK = OUT / "work"
P2A = Path("results/pwp2_2a")
PROV = "THIRD_PARTY_SENSOR"
SCOPE = "TEMPORAL_SINGLE_SLOPE"
SHAS = {"a1_a2": "66211debc5db5ccc4600ca884e147ccd1df5621b", "audit_pwp2_2a": "032b23c"}
STEP_H = 0.25
LO, HI = -100.0, 0.0
WET = -10.0
MIN_CELLS = 2880
MIN_TRAIN = 5
S_B, POS_KPA = 0.90, 0.5
N_BOOT, SEED = 1000, 17
SPLIT_D, FIX_C, KAPPA = 0.03, 14, 10.0
SUCTION_RANGE = {"tensiometer": (-100.0, 10.0), "MPS": (-500.0, -9.0)}
VWC_LO, VWC_HI, VWC_SPIKE = 0.01, 0.59, 0.15
MAIN = ["B1|W-split(0.03)|K", "B1|W-fix(14)|K", "P1|shrink(14,10)|K", "B1|ORACLE|K"]
B0S = ["B0|W-split(0.03)|K", "B0|W-fix(14)|K", "B0|ORACLE|K"]
SEC = ["B1D2|W-split(0.03)|K", "B1D2|W-fix(14)|K"]
CANDS = MAIN + B0S + SEC
B0_OF = {"B1|W-split(0.03)|K": "B0|W-split(0.03)|K", "B1|W-fix(14)|K": "B0|W-fix(14)|K",
         "P1|shrink(14,10)|K": "B0|W-fix(14)|K", "B1|ORACLE|K": "B0|ORACLE|K",
         "B1D2|W-split(0.03)|K": "B0|W-split(0.03)|K", "B1D2|W-fix(14)|K": "B0|W-fix(14)|K"}


def log(*a):
    import psutil
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, f"[avail {psutil.virtual_memory().available / 2**30:.1f} GB]", flush=True)


def write_csv(df, name):
    df.to_csv(OUT / name, index=False, lineterminator="\n")


def write_json(obj, name):
    A0.write_text(OUT / name, json.dumps(obj, indent=2, default=str, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- pure helpers (tested)
def merge_rain(rg2, rg1):
    """A3 1.1: rg_2, filled by rg_1 where rg_2 is NaN; NaN if both are."""
    rg2 = np.asarray(rg2, float)
    return np.where(np.isnan(rg2), np.asarray(rg1, float), rg2)


def train_ids(pairs, i):
    """A2: leave series i out and drop every series sharing its VWC or suction sensor."""
    v, s = pairs.vwc_col.iat[i], pairs.suction_col.iat[i]
    return [j for j in range(len(pairs)) if pairs.vwc_col.iat[j] != v and pairs.suction_col.iat[j] != s]


def water_year(t):
    """Hydrologic year (1 Oct - 30 Sep) labelled by the year it ends in."""
    t = pd.DatetimeIndex(t)
    return np.asarray(t.year + (t.month >= 10), dtype=np.int32)


def qc_vwc(v):
    """A3 1.2: < 0.01 or >= 0.59 -> NaN; |step| > 0.15 vs the previous bin -> NaN (PA-0 spike rule on raw values)."""
    v = np.asarray(v, float)
    bad = (v < VWC_LO) | (v >= VWC_HI)
    bad[1:] |= np.abs(np.diff(v)) > VWC_SPIKE
    return np.where(bad, np.nan, v)


def qc_suction(x, kind):
    lo, hi = SUCTION_RANGE[kind]
    x = np.asarray(x, float)
    return np.where((x >= lo) & (x <= hi), x, np.nan)


def one_per_sensor(pairs):
    """Report-only scope: per suction sensor the pair with the smallest dz, ties -> shallower VWC."""
    p = pairs.reset_index().sort_values(["suction_col", "dz_cm", "z_vwc_cm"])
    return sorted(p.groupby("suction_col").head(1)["index"].tolist())


# ---------------------------------------------------------------- inputs
def check_inputs():
    out = {}
    for r in pd.read_csv(P2A / "pwp2_2a_input_hashes.csv").itertuples():
        h = A0.sha256(r.path)
        if h != r.sha256:
            raise SystemExit(f"SHA256 mismatch: {r.path} (pwp2_2a_input_hashes.csv)")
        out[r.path] = {"sha256": h, "reference": "pwp2_2a_input_hashes.csv", "match": True}
    ref = pd.read_csv("results/pwp1_2/pwp1_2_input_hashes.csv").set_index("path")
    for p in ("results/pwp1_1/pwp1_1_d2_10min.parquet", "results/pwp1_2/pwp1_2_d2_rain_10min.parquet",
              "results/pwp1_1/pwp1_1_splits.json", "results/pwp1_1/pwp1_1_pairs_final.csv"):
        h = A0.sha256(p)
        if h != ref.at[p, "sha256"]:
            raise SystemExit(f"SHA256 mismatch: {p} (pwp1_2_input_hashes.csv)")
        out[p] = {"sha256": h, "reference": "pwp1_2_input_hashes.csv", "match": True}
    p = (P2A / "pwp2_2a_pairs.csv").as_posix()
    out[p] = {"sha256": A0.sha256(p), "reference": "read only", "match": ""}
    return out


def d2_slope():
    """1.4 secondary split: A7 fixed-effects slope on all 53 E2 series of D2 (hour samples, target clipped at -100).
    Same estimator as models.B1 (no intercept on per-series demeaned data), accumulated one series at a time
    (memory). Checked against the PA-2 manifest of fold Adjuntas (50 training series)."""
    from experiments.pwp.pwp1_2 import run_pwp1_2 as R
    st = {}
    for e in R.SPL["E2"]["series"]:
        s = R.E2_MAKE(e["pair_id"])
        m = F.hour_mask(s) & ~np.isnan(s.target) & ~np.isnan(s.vwc)
        v, y = s.vwc[m], s.target[m]
        st[s.sid] = (len(v), v.sum(), y.sum(), (v * v).sum(), (v * y).sum())
        R._SER.clear()
        R._GRID.clear()

    def fit(ids):
        n, sv, sy, svv, svy = (np.array([st[i][k] for i in ids if st[i][0]], float) for k in range(5))
        return float(np.sum(svy - sv * sy / n) / np.sum(svv - sv * sv / n)), float(sv.sum() / n.sum())

    man = json.loads(Path("results/pwp1_2/manifests/E2__Adjuntas.json").read_text(encoding="utf-8"))
    sl, vm = fit(man["train_series"])
    chk = {"fold": "Adjuntas", "slope_manifest": man["models"]["B1"]["slope"], "slope_streaming": sl,
           "vwc_mean_manifest": man["models"]["B1"]["vwc_mean"], "vwc_mean_streaming": vm}
    chk["pass"] = bool(abs(sl / chk["slope_manifest"] - 1) < 1e-6 and abs(vm / chk["vwc_mean_manifest"] - 1) < 1e-9)
    assert chk["pass"], chk
    slope, vmean = fit(list(st))
    return {"slope": slope, "vwc_mean": vmean, "n_series": sum(1 for v in st.values() if v[0]), "check": chk}


# ---------------------------------------------------------------- Portland series
def build_series(pairs):
    """Grid, QC, rain and one record per pair, truncated at its day 0 (S causal from day 0, B.2). float32 storage."""
    df, tinfo = AU.load_main()
    rain = merge_rain(df["rg_2_mm"], df["rg_1_mm"]).astype(np.float32)
    vwc = {c: qc_vwc(df[c]).astype(np.float32) for c in pairs.vwc_col.unique()}
    raw_s = {c: qc_suction(df[c], "tensiometer" if c.startswith("t") else "MPS").astype(np.float32)
             for c in pairs.suction_col.unique()}
    t_all = df.index
    qc = []
    for c in list(vwc) + list(raw_s):
        r = df[c].to_numpy(float)
        q = vwc[c] if c in vwc else raw_s[c]
        qc.append({"column": c, "n_raw_valid": int((~np.isnan(r)).sum()), "n_qc_valid": int((~np.isnan(q)).sum()),
                   "n_set_nan_by_qc": int((~np.isnan(r) & np.isnan(q)).sum())})
    del df
    gc.collect()
    ser = []
    for p in pairs.itertuples():
        v, ypre = vwc[p.vwc_col], raw_s[p.suction_col]
        y = np.clip(ypre, LO, HI)
        d0 = W.day0_of(t_all, y, v)
        i0 = int(t_all.searchsorted(d0))
        vv = v[i0:].astype(float)
        lo, hi = F.theta_bounds(vv, STEP_H)
        S = F.saturation(vv, lo, hi).astype(np.float32)
        ser.append({"sid": p.pair_id, "vwc_col": p.vwc_col, "suction_col": p.suction_col, "type": p.suction_type,
                    "z": float(p.z_vwc_cm), "t": t_all[i0:], "day0": d0, "vwc": v[i0:].copy(), "y": y[i0:].copy(),
                    "ypre": ypre[i0:].copy(), "rain": rain[i0:].copy(), "S": S})
    return ser, tinfo, pd.DataFrame(qc)


def hourly_series(r):
    """Training view at whole hours only (B1 and P1 fit on hour samples; P1 has a = 0, so psi is pointwise and
    the hourly subsample gives the same residuals as the full grid). S is precomputed from day 0; the cache entry
    'feat' keeps features.series_S from rebuilding features from the series start."""
    h = F.hour_mask(F.Series(r["sid"], "", r["z"], STEP_H, r["t"], r["vwc"], r["rain"], r["y"]))
    s = F.Series(r["sid"], r["sid"], r["z"], STEP_H, r["t"][h], r["vwc"][h].astype(float), r["rain"][h].astype(float),
                 r["y"][h].astype(float), cache={"feat": None, "S": r["S"][h].astype(float)})
    return s


def eval_cells(r, p1):
    """A2 mask (target, VWC, rain 1-72 h >= 90 % valid) after day 0 + 90 d, with a P1 prediction."""
    m = ~np.isnan(r["y"]) & ~np.isnan(r["vwc"]) & ~np.isnan(p1) & np.asarray(r["t"] >= r["day0"] + pd.Timedelta(days=90))
    for h in (1, 6, 24, 72):
        m &= ~np.isnan(F.rolling_sum(r["rain"].astype(float), F.nb(STEP_H, h)))
    return m


def p1_pred(S, params):
    return MD.clip_pred(MD.m61(np.asarray(S, float), step_h=STEP_H, **params), LO, HI)


# ---------------------------------------------------------------- one fold
def run_fold(i, ser, pairs, d2):
    r = ser[i]
    tr = train_ids(pairs, i)
    info = {"fold": i, "sid": r["sid"], "n_train": len(tr)}
    if len(tr) < MIN_TRAIN:
        return info, None, [{"kind": "fold_skipped_train_lt_5", "sid": r["sid"], "value": len(tr)}]
    H = [hourly_series(ser[j]) for j in tr]
    b0_mean = float(np.mean(np.concatenate([s.target[F.hour_mask(s) & ~np.isnan(s.target)] for s in H])))  # = models.B0
    b1 = MD.B1().fit(H)
    t0 = time.time()
    p1 = MD.P1(fix_a=True, lo=LO, hi=HI).fit(H)
    info.update({"alpha": p1.params_["alpha"], "n": p1.params_["n"], "nfev": int(p1.res_.nfev),
                 "status": int(p1.res_.status), "hit_max_nfev": bool(p1.hit_max_nfev_), "cost": float(p1.res_.cost),
                 "p1_seconds": time.time() - t0, "b1_slope": float(b1.lr_.coef_[0]), "b1_vwc_mean": b1.vwc_mean_,
                 "b0_mean": b0_mean, "train_series": "|".join(ser[j]["sid"] for j in tr),
                 "feature_check": b1.feature_names_ == ["vwc"] and b1.lr_.n_features_in_ == 1 and p1.names == ["alpha", "n"]})
    assert info["feature_check"]
    for k in ("alpha", "n"):
        info[f"{k}_at_bound"] = bool(min(abs(p1.params_[k] - MD.P1.LB[k]), abs(MD.P1.UB[k] - p1.params_[k])) < 1e-6)
    del H
    btn = []  # A1: median over training series of mean(y - yhat_P1) over the whole series; empty series left out
    for j in tr:
        q = ser[j]
        u = p1_pred(q["S"], p1.params_)
        m = ~np.isnan(q["y"]) & ~np.isnan(u)
        if m.any():
            btn.append(float(np.mean(q["y"][m] - u[m])))
    b_tn = float(np.median(btn))
    t = r["t"]
    y, v = r["y"].astype(float), r["vwc"].astype(float)
    raw_b1 = np.where(np.isnan(v), np.nan, b1.lr_.coef_[0] * (v - b1.vwc_mean_))
    raw_d2 = np.where(np.isnan(v), np.nan, d2["slope"] * (v - d2["vwc_mean"]))
    raw_p1 = p1_pred(r["S"], p1.params_)
    cells = eval_cells(r, raw_p1)
    wsp = W.w_split(t, v, r["day0"], SPLIT_D)
    wfx = W.w_fix(r["day0"], FIX_C)
    ms, mf = wsp.mask(t), wfx.mask(t)
    rng14 = W.vwc_range(v, mf)
    U = {}
    U["B1|W-split(0.03)|K"], b_s = W.calib_K(raw_b1, y, ms, b0_mean)
    U["B1|W-fix(14)|K"], b_f = W.calib_K(raw_b1, y, mf, b0_mean)
    U["P1|shrink(14,10)|K"], b_p, w_p = W.calib_shrink(raw_p1, y, mf, rng14, KAPPA, b_tn, 0.0)
    U["B1|ORACLE|K"], b_o = W.calib_K(raw_b1, y, cells, b0_mean)
    U["B0|W-split(0.03)|K"], _ = W.calib_K(np.full(len(y), b0_mean), y, ms)
    U["B0|W-fix(14)|K"], _ = W.calib_K(np.full(len(y), b0_mean), y, mf)
    U["B0|ORACLE|K"], _ = W.calib_K(np.full(len(y), b0_mean), y, cells)
    U["B1D2|W-split(0.03)|K"], _ = W.calib_K(raw_d2, y, ms, b0_mean)
    U["B1D2|W-fix(14)|K"], _ = W.calib_K(raw_d2, y, mf, b0_mean)
    errs = []
    for c in CANDS:
        U[c] = MD.clip_pred(U[c], LO, HI)
        n_nan = int(np.isnan(U[c][cells]).sum())
        if n_nan:
            errs.append({"kind": "nan_in_eval_cells", "sid": r["sid"], "candidate": c, "value": n_nan})
    assert not errs, errs  # pwp2_1 D3 lesson: never fill NaN on the common cells
    n_cells = int(cells.sum())
    info.update({"day0": r["day0"], "n_eval_cells": n_cells, "excluded": n_cells < MIN_CELLS,
                 "days_split": wsp.days, "no_revisit": wsp.flags["no_revisit"],
                 "split_intervals": ";".join(f"{a.isoformat()}/{b.isoformat()}" for a, b in wsp.intervals),
                 "vwc_range_wfix14": rng14, "shrink_w": w_p, "b_tn_P1": b_tn, "n_btn_used": len(btn),
                 "b_split": b_s, "b_fix14": b_f, "b_P1_shrink": b_p, "b_oracle": b_o})
    if info["excluded"]:
        errs.append({"kind": "series_excluded_lt_30_days", "sid": r["sid"], "value": n_cells})
    frame = pd.DataFrame({"t": t, "wy": water_year(t), "y": r["y"], "cells": cells, "S": r["S"], "ypre": r["ypre"],
                          **{c: U[c].astype(np.float32) for c in CANDS}})
    frame.to_parquet(WORK / f"fold_{i:02d}.parquet", compression="zstd")
    return info, n_cells, errs


# ---------------------------------------------------------------- scoring
def series_sums(i):
    """Per (water year) sums on the evaluation cells of series i."""
    f = pd.read_parquet(WORK / f"fold_{i:02d}.parquet")
    f = f[f.cells]
    y = f.y.to_numpy(float)
    wet = y > WET
    out = {"wy": f.wy.to_numpy(), "n": np.ones(len(f)), "n_wet": wet.astype(float)}
    for c in CANDS:
        e = f[c].to_numpy(float) - y
        out[f"sse|{c}"] = e ** 2
        out[f"aew|{c}"] = np.abs(e) * wet
    return pd.DataFrame(out).groupby("wy").sum().reset_index()


def score(blocks, label, days):
    """blocks: per (series, water year) sums of the series in scope. Water-year block bootstrap (1 000, seed 17, paired)."""
    g = blocks.drop(columns=["sid"]).groupby("wy").sum()
    n = g.n.to_numpy()
    E = g[[f"sse|{c}" for c in CANDS]].to_numpy()
    bs = M.block_bootstrap(list(range(len(g))), lambda pick: np.sqrt(E[pick].sum(0) / n[pick].sum()), N_BOOT, SEED)
    j = {c: k for k, c in enumerate(CANDS)}
    rm = np.sqrt(E.sum(0) / n.sum())
    rows = []
    for c in CANDS:
        k, b = j[c], j.get(B0_OF.get(c, c))
        ss_b = 1 - bs[:, k] / bs[:, b]
        rule = c.split("|")[1]
        d = days.get(rule)
        rows.append({**label, "candidate": c, "n_cells": int(n.sum()), "n_series": blocks.sid.nunique(), "n_wy_blocks": len(g),
                     "RMSE": float(rm[k]), "RMSE_ci_2.5": M.ci95(bs[:, k])[0], "RMSE_ci_97.5": M.ci95(bs[:, k])[1],
                     "MAE_wet": float(g[f"aew|{c}"].sum() / g.n_wet.sum()) if g.n_wet.sum() else np.nan,
                     "SS": float(1 - rm[k] / rm[b]), "SS_ci_2.5": M.ci95(ss_b)[0], "SS_ci_97.5": M.ci95(ss_b)[1],
                     "days_median": d})
    diffs = []
    for a, b in [("B1|W-split(0.03)|K", "B1|W-fix(14)|K"), ("B1|W-split(0.03)|K", "B1|ORACLE|K"),
                 ("P1|shrink(14,10)|K", "B1|W-fix(14)|K"), ("P1|shrink(14,10)|K", "B1|W-split(0.03)|K")]:
        dd = bs[:, j[a]] - bs[:, j[b]]
        diffs.append({**label, "comparison": f"{a} - {b}", "dRMSE": float(rm[j[a]] - rm[j[b]]),
                      "ci_2.5": M.ci95(dd)[0], "ci_97.5": M.ci95(dd)[1], "n_wy_blocks": len(g),
                      "role": "report only" if (a.startswith("P1") and "W-split" in b) else "hypothesis"})
    return rows, diffs


def days_for(win, sids):
    w = win[win.sid.isin(sids)]
    return {"W-split(0.03)": float(w.days_split.median()), "W-fix(14)": 14.0, "shrink(14,10)": 14.0, "ORACLE": np.nan}


# ---------------------------------------------------------------- figures
def figures(met, sel_sid, scope_note):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    x = met[met.scope == "pooled"].set_index("candidate")
    show = ["B1|W-split(0.03)|K", "B1|W-fix(14)|K", "P1|shrink(14,10)|K", "B1D2|W-split(0.03)|K", "B1D2|W-fix(14)|K"]
    lab = ["B1 W-split (chính)", "B1 W-fix(14)", "P1 shrink(14,10)", "B1 hệ số D2, W-split", "B1 hệ số D2, W-fix(14)"]
    col = ["#2a78d6", "#8a8a85", "#eb6834", "#2a78d6", "#8a8a85"]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for k, (c, l, cl) in enumerate(zip(show, lab, col)):
        r = x.loc[c]
        ax.errorbar(k, r.RMSE, yerr=[[r.RMSE - r["RMSE_ci_2.5"]], [r["RMSE_ci_97.5"] - r.RMSE]], fmt="o", ms=9,
                    color=cl, mfc=cl if k < 3 else "white", lw=1.6, capsize=4)
        ax.text(k + 0.1, r.RMSE, f"{r.RMSE:.1f}", fontsize=8, va="center")
    for c, ls, l in (("B1|ORACLE|K", "--", "oracle B1-K"), ("B0|W-fix(14)|K", ":", "B0 W-fix(14)")):
        v = float(x.loc[c].RMSE)
        ax.axhline(v, color="#444444", lw=1, ls=ls)
        ax.text(len(show) - 0.5, v, f" {l} {v:.1f}", fontsize=8, va="bottom", ha="right", color="#444444")
    ax.set_xticks(range(len(show)), lab, fontsize=8)
    ax.set_xlim(-0.5, len(show) - 0.4)
    ax.set_ylabel("RMSE gộp (kPa), CI 95% khối năm thủy văn")
    ax.set_title(f"pwp2_2 Portland West Hills ({scope_note}, THIRD_PARTY_SENSOR)", fontsize=10)
    ax.grid(axis="y", alpha=0.25, lw=0.5)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "pwp2_2_fig_rmse.png", dpi=150)
    plt.close(fig)
    i, sid = sel_sid
    f = pd.read_parquet(WORK / f"fold_{i:02d}.parquet")
    first = f.wy[f.cells].min()
    f = f[f.wy == first]
    tt = pd.DatetimeIndex(f.t)
    fig, ax = plt.subplots(figsize=(11, 4.2))
    c = f.cells.to_numpy()
    ax.plot(tt, np.where(c, f.y, np.nan), color="#111111", lw=1.6, label="đo (cắt [−100; 0])")
    for k, cl, ls, l in (("B1|W-split(0.03)|K", "#2a78d6", "-", "B1 W-split"), ("B1|W-fix(14)|K", "#8a8a85", "-", "B1 W-fix(14)"),
                         ("P1|shrink(14,10)|K", "#eb6834", "--", "P1 shrink(14,10)")):
        ax.plot(tt, np.where(c, f[k], np.nan), color=cl, lw=1.1, ls=ls, label=l)
    ax.set_ylabel("sức hút (kPa)")
    ax.set_title(f"{sid}, năm thủy văn WY{first} (chuỗi có RMSE W-split trung vị; THIRD_PARTY_SENSOR)", fontsize=9)
    ax.legend(ncol=4, fontsize=8, frameon=False, loc="lower left")
    ax.grid(alpha=0.25, lw=0.5)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "pwp2_2_fig_ts.png", dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------- main
def main():
    t0 = dt.datetime.now(dt.timezone.utc).isoformat()
    for d in (OUT, WORK):
        d.mkdir(parents=True, exist_ok=True)
    run_sha = A0.git("rev-parse", "HEAD")
    dirty = A0.git("status", "--porcelain", "experiments/pwp", "tests/pwp")
    hashes = check_inputs()
    log("inputs OK")
    d2 = d2_slope()
    log("D2 slope", d2)
    pairs = pd.read_csv(P2A / "pwp2_2a_pairs.csv")
    pairs = pairs[pairs.g0_pass].reset_index(drop=True)
    assert len(pairs) == 47
    ser, tinfo, qc = build_series(pairs)
    write_csv(qc, "pwp2_2_qc.csv")
    log("series built", len(ser))
    infos, errs = [], []
    for i in range(len(ser)):
        info, n, e = run_fold(i, ser, pairs, d2)
        infos.append(info)
        errs += e
        log("fold", i, ser[i]["sid"], "train", info["n_train"], "cells", n, "P1", info.get("alpha"), info.get("n"))
        gc.collect()
    win = pd.DataFrame(infos)
    write_csv(win.drop(columns=["alpha", "n", "nfev", "status", "hit_max_nfev", "cost", "p1_seconds", "alpha_at_bound",
                                "n_at_bound"], errors="ignore"), "pwp2_2_windows.csv")
    write_csv(win[["fold", "sid", "n_train", "alpha", "n", "alpha_at_bound", "n_at_bound", "nfev", "status",
                   "hit_max_nfev", "cost", "p1_seconds", "b1_slope", "b1_vwc_mean", "b0_mean"]], "pwp2_2_p1_params.csv")
    ok = win[(win.n_train >= MIN_TRAIN) & ~win.excluded.fillna(True).astype(bool)]
    blocks = pd.concat([series_sums(i).assign(sid=s) for i, s in zip(ok.fold, ok.sid)], ignore_index=True)
    meta = pairs.set_index("pair_id")
    met, dif = [], []
    one = [pairs.pair_id.iat[k] for k in one_per_sensor(pairs)]
    scopes = [("pooled", "all", ok.sid.tolist())]
    scopes += [("sensor_type", ty, [s for s in ok.sid if meta.at[s, "suction_type"] == ty]) for ty in ("tensiometer", "MPS")]
    scopes += [("one_per_suction_sensor", "11 pairs (min dz, shallower VWC)", [s for s in ok.sid if s in one])]
    scopes += [("vwc_sensor", v, [s for s in ok.sid if meta.at[s, "vwc_col"] == v]) for v in sorted(pairs.vwc_col.unique())]
    scopes += [("series", s, [s]) for s in ok.sid]
    for sc, name, sids in scopes:
        if not sids:
            continue
        r, d = score(blocks[blocks.sid.isin(sids)], {"scope": sc, "subset": name}, days_for(win, sids))
        met += r
        dif += d
    met, dif = pd.DataFrame(met), pd.DataFrame(dif)
    write_csv(met, "pwp2_2_metrics.csv")
    write_csv(dif, "pwp2_2_paired_diff.csv")
    pos = []  # report only: tensiometer cells > 0.5 kPa (before clipping) with S >= 0.90, whole series from day 0
    for i, r in enumerate(ser):
        if r["type"] != "tensiometer":
            continue
        yp, S = r["ypre"].astype(float), r["S"].astype(float)
        valid = ~np.isnan(yp) & ~np.isnan(S)
        p = valid & (yp > POS_KPA)
        pos.append({"sid": r["sid"], "tensiometer": r["suction_col"], "vwc": r["vwc_col"], "n_valid": int(valid.sum()),
                    "n_pos": int(p.sum()), "pct_pos_flag_on": 100 * float((S[p] >= S_B).mean()) if p.any() else np.nan,
                    "pct_time_flag_on": 100 * float((S[valid] >= S_B).mean()) if valid.any() else np.nan, "s_b": S_B})
    write_csv(pd.DataFrame(pos), "pwp2_2_positive_coverage.csv")
    errs += [{"kind": "P1_hit_max_nfev", "sid": s, "value": 1} for s in win[win.hit_max_nfev.fillna(False).astype(bool)].sid]
    write_csv(pd.DataFrame(errs, columns=["kind", "sid", "candidate", "value"]), "pwp2_2_errors.csv")
    P = met[met.scope == "pooled"].set_index("candidate")
    D = dif[dif.scope == "pooled"].set_index("comparison")
    # D1: run 1 unpacked MAIN (W-split, W-fix, P1-shrink, ORACLE) into (rs, rf, ro, rp), swapping oracle and P1
    rs, rf = float(P.at["B1|W-split(0.03)|K", "RMSE"]), float(P.at["B1|W-fix(14)|K", "RMSE"])
    rp, ro = float(P.at["P1|shrink(14,10)|K", "RMSE"]), float(P.at["B1|ORACLE|K", "RMSE"])
    da, dp = D.loc["B1|W-split(0.03)|K - B1|W-fix(14)|K"], D.loc["P1|shrink(14,10)|K - B1|W-fix(14)|K"]
    days = float(P.at["B1|W-split(0.03)|K", "days_median"])
    HA = bool(rs < rf and da["ci_97.5"] < 0)
    HB = bool(rs <= 1.25 * ro)
    HC = bool(days <= 30)
    HP = bool(rp < rf and dp["ci_97.5"] < 0)
    main_c = "PROTOCOL_CONFIRMED" if (HA and HB and HC) else "PROTOCOL_PARTIAL" if HA else "PROTOCOL_NOT_CONFIRMED"
    note = "temporal generalisation on one temperate slope, not transfer between sites"
    gate = {"milestone": "pwp2_2", "dataset": "USGS Portland West Hills 2006-2017 (doi 10.5066/F7KK98XK)",
            "scope": SCOPE, "scope_note": note, "conclusion": main_c,
            "secondary_conclusion": "P1_SHRINK_CONFIRMED" if HP else "P1_SHRINK_NOT_CONFIRMED",
            "H-A": {"rule": "RMSE(W-split) < RMSE(W-fix 14) and ci_97.5 < 0", "RMSE_W_split": rs, "RMSE_W_fix14": rf,
                    "dRMSE": float(da.dRMSE), "ci_2.5": float(da["ci_2.5"]), "ci_97.5": float(da["ci_97.5"]), "pass": HA, "note": note},
            "H-B": {"rule": "RMSE(W-split) <= 1.25 RMSE(oracle B1-K)", "RMSE_oracle": ro, "ratio": rs / ro, "pass": HB, "note": note},
            "H-C": {"rule": "median tensiometer days <= 30", "days_median": days, "pass": HC, "note": note},
            "H-P": {"rule": "RMSE(P1 shrink(14,10)) < RMSE(W-fix 14) and ci_97.5 < 0", "RMSE_P1_shrink": rp,
                    "dRMSE": float(dp.dRMSE), "ci_2.5": float(dp["ci_2.5"]), "ci_97.5": float(dp["ci_97.5"]), "pass": HP, "note": note},
            "n_series_scored": len(ok), "n_series": len(pairs), "n_suction_sensors": pairs.suction_col.nunique(),
            "n_wy_blocks": int(P.at["B1|W-split(0.03)|K", "n_wy_blocks"]), "n_cells": int(P.at["B1|W-split(0.03)|K", "n_cells"]),
            "folds_skipped": win[win.n_train < MIN_TRAIN].sid.tolist(), "series_excluded": win[win.excluded.fillna(False).astype(bool)].sid.tolist(),
            "d2_slope_secondary": d2, "commit_sha": {**SHAS, "a3": A0.git("log", "-1", "--format=%H", "--grep=amendment A3"), "run": run_sha},
            "provenance": PROV, "note": "Experimental prototype; no landslide forecast or warning claim."}
    write_json(gate, "pwp2_2_gate_result.json")
    ser_rows = met[(met.scope == "series") & (met.candidate == "B1|W-split(0.03)|K")].sort_values("RMSE").reset_index(drop=True)
    sel = ser_rows.subset.iat[(len(ser_rows) - 1) // 2]  # median; even count -> the lower of the two middle series
    figures(met, (int(win.set_index("sid").at[sel, "fold"]), sel), "tổng quát theo thời gian ở một sườn")
    env = {"milestone": "pwp2_2", "started_utc": t0, "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
           "python": sys.version, "platform": platform.platform(), "numpy": np.__version__, "pandas": pd.__version__,
           "run_commit_sha": run_sha, "dirty_at_start": dirty, "input_sha256": hashes, "time": tinfo,
           "n_boot": N_BOOT, "seed": SEED, "fig_ts_series": sel, "provenance": PROV}
    write_json(env, "pwp2_2_environment.json")
    log("done", main_c, gate["secondary_conclusion"], {k: gate[k]["pass"] for k in ("H-A", "H-B", "H-C", "H-P")})


if __name__ == "__main__":
    main()
