"""m12_3: RACD, a rain-aware cross-depth residual detector for soil-moisture sensor faults.

Plan: artifacts/decisions/m12_3_plan.md. Test bench (data loading, labels L1-L4, 10-min grid,
fault injection) is reused from run_m12_2_pukrongta_qc_eval.py. Labels are used for evaluation only.
Run from the repo root. Writes results/m12_3/. Experimental prototype; no operational claim.
"""
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, IsolationForest

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_2_pukrongta_qc_eval as tb  # noqa: E402  (test bench)

OUT = "results/m12_3"
P = "m12_3_"
PLAN = "artifacts/decisions/m12_3_plan.md"
SOIL = tb.SOIL
SEEDS = tb.SEEDS
Q = 0.995
METHODS = ["B1_QC", "B2_IF", "B3_Z", "RACD", "RACD_noRain", "RACD_noCross", "RACD_rulesOnly"]
TYPE_KEYS = [(ft, tb.level_str(lv)) for ft, lvs in tb.FAULT_LEVELS.items() for lv in lvs]
LOG = []


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def rain_bins(df, idx):
    b = df["ts"].dt.floor(tb.GRID)
    return (df.groupby(b)["Raindrop"].max().reindex(idx).fillna(0) > 0).astype(float)


def features(gg, rb, d, cross=True):
    others = [o for o in SOIL if o != d]
    f = {}
    if cross:
        for o in others:
            f[o] = gg[o]
            f[o + "_d1h"] = gg[o] - gg[o].shift(6)
            f[o + "_d6h"] = gg[o] - gg[o].shift(36)
    for w, name in ((6, "1h"), (36, "6h"), (144, "24h")):
        f["rain_" + name] = rb.rolling(w, min_periods=1).sum()
    f["Temperature"] = gg["Temperature"]
    f["Humidity"] = gg["Humidity"]
    hour = gg.index.hour + gg.index.minute / 60
    f["hsin"] = np.sin(2 * np.pi * hour / 24)
    f["hcos"] = np.cos(2 * np.pi * hour / 24)
    return pd.DataFrame(f, index=gg.index)


def layer0(x):
    x = np.asarray(x, dtype=float)
    with np.errstate(invalid="ignore"):
        return np.isnan(x) | (x == 0) | (x < 0) | (x > 100)


class RACD:
    def __init__(self, cross=True, rain_cond=True):
        self.cross, self.rain_cond = cross, rain_cond
        self.models, self.tau = {}, {}

    def fit(self, g, gl, rb, rain, train_mask):
        labs = gl[SOIL].to_numpy(dtype=object)
        ok = train_mask & (labs == "CLEAN").all(axis=1)
        self.fit_idx = np.flatnonzero(ok)
        for d in SOIL:
            X = features(g, rb, d, self.cross)
            m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=17)
            m.fit(X.to_numpy()[ok], g[d].to_numpy()[ok])
            r = np.abs(g[d].to_numpy()[ok] - m.predict(X.to_numpy()[ok]))
            self.models[d] = m
            if self.rain_cond:
                self.tau[d] = {"wet": float(np.quantile(r[rain[ok]], Q)), "dry": float(np.quantile(r[~rain[ok]], Q))}
            else:
                t = float(np.quantile(r, Q))
                self.tau[d] = {"wet": t, "dry": t}
        return self

    def predict(self, gg, rb):
        return {d: self.models[d].predict(features(gg, rb, d, self.cross).to_numpy()) for d in SOIL}

    def flags(self, gg, rb, rain):
        pred = self.predict(gg, rb)
        out = np.zeros((len(gg), 3), dtype=bool)
        l0 = {d: layer0(gg[d]) for d in SOIL}
        for j, d in enumerate(SOIL):
            x = gg[d].to_numpy(dtype=float)
            bad_in = np.zeros(len(gg), dtype=bool)
            if self.cross:
                for o in SOIL:
                    if o != d:
                        bad_in |= l0[o]
            tau = np.where(rain, self.tau[d]["wet"], self.tau[d]["dry"])
            with np.errstate(invalid="ignore"):
                l2 = (~bad_in) & (~l0[d]) & (np.abs(x - pred[d]) > tau)
            out[:, j] = l0[d] | l2
        return out


def prf(tp, fp, fn):
    return tb.prf(tp, fp, fn)


def main():
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    gates = []
    plan_commit = subprocess.run(["git", "log", "-1", "--format=%h", "--", PLAN], capture_output=True, text=True).stdout.strip()
    log(f"m12_3 start; plan commit {plan_commit}")
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    g1 = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if g1 else "FAIL", "observed": obs})
    if not g1:
        raise SystemExit("G1 FAIL")

    nodes, split_rows = {}, []
    for node in ("Node1", "Node2"):
        df = tb.load_native(node)
        lab, transient, _ = tb.native_labels(df)
        g, gl, rain, _, tr = tb.to_grid(df, lab, transient)
        rb = rain_bins(df, g.index)
        n = len(g)
        train = np.arange(n) < n // 2
        test = ~train
        gl_inj = gl.copy()
        for c in tb.SENSORS:
            if c not in SOIL:
                gl_inj[c] = "TRAIN"
        gl_inj.loc[train, :] = "TRAIN"
        nodes[node] = dict(df=df, g=g, gl=gl, gl_inj=gl_inj, rain=rain, rb=rb, train=train, test=test, scale=tb.sensor_scale(g, gl))
        split_rows.append({"node": node, "bins": n, "train_bins": int(train.sum()), "test_bins": int(test.sum()),
                           "train_end_utc": g.index[n // 2 - 1], "test_start_utc": g.index[n // 2],
                           "test_days": test.sum() / 144, "test_rain_bins": int((rain & test).sum())})
    write_csv(pd.DataFrame(split_rows), "split.csv")
    log(f"split: {split_rows}")

    # fit everything on TRAIN only (G4)
    fitted, th_out, vs_rows = {}, {}, []
    for node, nd in nodes.items():
        g, gl, rb, rain, train, test = nd["g"], nd["gl"], nd["rb"], nd["rain"], nd["train"], nd["test"]
        racd = RACD().fit(g, gl, rb, rain, train)
        norain = RACD(rain_cond=False).fit(g, gl, rb, rain, train)
        nocross = RACD(cross=False).fit(g, gl, rb, rain, train)
        tr_rows = g[tb.NUMERIC].to_numpy(dtype=float)
        fit_rows = np.flatnonzero(train & ~np.isnan(tr_rows).any(axis=1))
        iso = IsolationForest(n_estimators=100, contamination=175 / 17410, random_state=17).fit(tr_rows[fit_rows])
        for m in (racd, norain, nocross):
            assert np.all(train[m.fit_idx]), "G4: fit on TEST"
        assert np.all(train[fit_rows])
        fitted[node] = dict(RACD=racd, RACD_noRain=norain, RACD_noCross=nocross, iso=iso)
        th_out[node] = {"RACD": racd.tau, "RACD_noRain": norain.tau, "RACD_noCross": nocross.tau,
                        "n_fit_bins": int(len(racd.fit_idx)), "quantile": Q}
        labs = gl[SOIL].to_numpy(dtype=object)
        cl = test & (labs == "CLEAN").all(axis=1)
        for name, m in (("RACD", racd), ("RACD_noCross", nocross)):
            pr = m.predict(g, rb)
            for d in SOIL:
                y, yh = g[d].to_numpy()[cl], pr[d][cl]
                ss = np.sum((y - y.mean()) ** 2)
                vs_rows.append({"node": node, "model": name, "depth": d, "n_test_clean": int(cl.sum()),
                                "mae": float(np.mean(np.abs(y - yh))), "r2": float(1 - np.sum((y - yh) ** 2) / ss) if ss > 0 else np.nan})
    write_text(os.path.join(OUT, P + "thresholds.json"), json.dumps(th_out, indent=2) + "\n")
    write_csv(pd.DataFrame(vs_rows), "virtual_sensor_fit.csv")
    log("thresholds written (G4 checkpoint); evaluation on TEST starts")

    # injection (G2)
    copies, ev_all, g2 = {}, [], True
    for node, nd in nodes.items():
        for seed in SEEDS:
            for ft, lvs in tb.FAULT_LEVELS.items():
                for lv in lvs:
                    a = tb.inject(nd["g"], nd["gl_inj"], nd["scale"], node, seed, ft, lv)
                    b = tb.inject(nd["g"], nd["gl_inj"], nd["scale"], node, seed, ft, lv)
                    g2 &= np.array_equal(a[0][tb.SENSORS].to_numpy(), b[0][tb.SENSORS].to_numpy(), equal_nan=True) and np.array_equal(a[1], b[1])
                    copies[(node, seed, ft, tb.level_str(lv))] = a
                    ev_all.extend(a[2])
    ev_df = pd.DataFrame(ev_all)
    assert ev_df["sensor"].isin(SOIL).all()
    assert all(nodes[r.node]["test"][r.start_idx] for r in ev_df.itertuples())
    gates.append({"gate_id": "G2_INJECTION_REPRODUCIBLE", "status": "PASS" if g2 else "FAIL", "observed": f"{len(copies)} copies, {len(ev_df)} events"})
    ev_df.to_parquet(os.path.join(OUT, P + "injected_faults.parquet"), index=False)
    write_csv(ev_df.groupby(["node", "seed", "fault_type", "level", "sensor"]).size().reset_index(name="n_events"), "events_placed.csv")
    log(f"injection: {len(copies)} copies, {len(ev_df)} events")

    m0 = {d: tb.m0_params()[d] for d in SOIL}

    def all_flags(node, gg, prov):
        nd, F = nodes[node], fitted[node]
        out = {}
        f, _, _ = tb.run_qc(gg, prov, m0)
        out["B1_QC"] = f[:, :3]
        xr = gg[tb.NUMERIC].to_numpy(dtype=float)
        rowf = np.ones(len(gg), dtype=bool)
        ok = ~np.isnan(xr).any(axis=1)
        rowf[ok] = F["iso"].predict(xr[ok]) == -1
        out["B2_IF"] = np.repeat(rowf[:, None], 3, axis=1)
        out["B3_Z"] = tb.zscore_flags(gg, 4)[:, :3]
        for k in ("RACD", "RACD_noRain", "RACD_noCross"):
            out[k] = F[k].flags(gg, nd["rb"], nd["rain"])
        out["RACD_rulesOnly"] = np.stack([layer0(gg[d]) for d in SOIL], axis=1)
        return out

    cell_rows, event_rows, fa_rows, amb_rows = [], [], [], []

    def score(node, seed, comp, level, fl, pos, neg):
        test = nodes[node]["test"][:, None]
        for m in METHODS:
            for j, d in list(enumerate(SOIL)) + [(None, "ALL")]:
                f = fl[m] if j is None else fl[m][:, [j]]
                pp = (pos if j is None else pos[:, [j]]) & test
                nn = (neg if j is None else neg[:, [j]]) & test
                tp, fp, fn = int((f & pp).sum()), int((f & nn).sum()), int((~f & pp).sum())
                p, r, f1 = prf(tp, fp, fn)
                cell_rows.append({"node": node, "seed": seed, "method": m, "component": comp, "level": level, "sensor": d,
                                  "tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f1})

    for node, nd in nodes.items():
        g, gl, rain, test = nd["g"], nd["gl"], nd["rain"], nd["test"]
        labs = gl[SOIL].to_numpy(dtype=object)
        clean = labs == "CLEAN"
        fl = all_flags(node, g, "THIRD_PARTY_SENSOR")
        score(node, "-", "REAL_L1L2", "", fl, np.isin(labs, tb.REAL_FAULT), clean)
        score(node, "-", "REAL_L4_GAP", "", fl, labs == "FAULT_GAP", clean)
        amb = labs == "AMBIGUOUS_100"
        for m in METHODS:
            for rname, rm in (("rain", rain), ("dry", ~rain)):
                msk = clean & (test & rm)[:, None]
                days = (test & rm).sum() / 144
                ff = int((fl[m] & msk).sum())
                fa_rows.append({"node": node, "method": m, "period": rname, "false_flags": ff, "clean_cells": int(msk.sum()),
                                "days": days, "false_flags_per_day": ff / days if days else np.nan})
            am = amb & test[:, None]
            amb_rows.append({"node": node, "method": m, "ambiguous_cells": int(am.sum()), "flagged": int((fl[m] & am).sum()),
                             "share_flagged": (fl[m] & am).sum() / am.sum() if am.sum() else np.nan})
        for seed in SEEDS:
            for ft, lv in TYPE_KEYS:
                gi, ftr, ev = copies[(node, seed, ft, lv)]
                fli = all_flags(node, gi, "SIMULATED_SENSOR")
                pos = ftr[:, :3] & clean
                neg = clean & ~ftr[:, :3]
                score(node, seed, ft, lv, fli, pos, neg)
                for e in ev:
                    j = SOIL.index(e["sensor"])
                    a, b = e["start_idx"], e["end_idx"] + 1
                    for m in METHODS:
                        f = fli[m][a:b, j]
                        hit = bool(f.any())
                        event_rows.append({"node": node, "seed": seed, "method": m, "fault_type": ft, "level": lv, "sensor": e["sensor"],
                                           "detected": hit, "latency_min": int(np.argmax(f)) * 10 if hit else np.nan})
            log(f"{node} seed {seed} evaluated")

    cm = pd.DataFrame(cell_rows)
    write_csv(cm, "metrics_cell.csv")
    em = pd.DataFrame(event_rows)
    es = em.groupby(["node", "method", "fault_type", "level"]).agg(n_events=("detected", "size"), detected=("detected", "sum"),
                                                                 median_latency_min=("latency_min", "median")).reset_index()
    es["event_recall"] = es["detected"] / es["n_events"]
    write_csv(es, "metrics_event.csv")
    write_csv(pd.DataFrame(fa_rows), "false_alarms.csv")
    write_csv(pd.DataFrame(amb_rows), "ambiguous100.csv")

    # summary: per node x method x seed, F1 per type pooled over levels and depths; macro with 2 real components
    allc = cm[cm["sensor"] == "ALL"]
    real = allc[allc["seed"] == "-"].set_index(["node", "method", "component"])["f1"]
    srows = []
    for (node, m, seed), grp in allc[allc["seed"] != "-"].groupby(["node", "method", "seed"]):
        row = {"node": node, "method": m, "seed": seed}
        for ft in tb.FAULT_LEVELS:
            s = grp[grp["component"] == ft][["tp", "fp", "fn"]].sum()
            row["f1_" + ft] = prf(int(s.tp), int(s.fp), int(s.fn))[2]
        row["f1_REAL_L1L2"] = real.get((node, m, "REAL_L1L2"), np.nan)
        row["f1_REAL_L4_GAP"] = real.get((node, m, "REAL_L4_GAP"), np.nan)
        row["macro_f1"] = float(np.nanmean([row[k] for k in row if k.startswith("f1_")]))
        srows.append(row)
    sd = pd.DataFrame(srows)
    summ = sd.drop(columns="seed").groupby(["node", "method"]).agg(["mean", "std"])
    summ.columns = [f"{a}_{b}" for a, b in summ.columns]
    summ = summ.reset_index()
    fa = pd.DataFrame(fa_rows).pivot_table(index=["node", "method"], columns="period", values="false_flags_per_day").reset_index()
    fa.columns = ["node", "method"] + [f"fa_per_day_{c}" for c in fa.columns[2:]]
    summ = summ.merge(fa, on=["node", "method"])
    write_csv(summ, "summary.csv")

    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    gates.append({"gate_id": "G3_PYTEST_AND_SMOKE", "status": "PASS" if py.returncode == 0 and sm.returncode == 0 else "FAIL",
                  "observed": f"pytest exit {py.returncode}; smoke exit {sm.returncode}"})
    sel = next(i for i, l in enumerate(LOG) if "thresholds written" in l)
    ev1 = next(i for i, l in enumerate(LOG) if "evaluated" in l)
    gates.append({"gate_id": "G4_NO_FIT_ON_TEST", "status": "PASS" if sel < ev1 else "FAIL",
                  "observed": f"fit indices asserted within TRAIN; thresholds logged at line {sel} before first evaluation at line {ev1}"})
    st = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.splitlines()
    th = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "src/iot/quality/thresholds.py"]).returncode != 0
    unexpected = [l for l in st if "m12_3" not in l]
    gates.append({"gate_id": "G5_ONLY_NEW_M12_3_FILES", "status": "PASS" if not unexpected and not th else "FAIL",
                  "observed": {"unexpected": unexpected, "thresholds_py_changed": th}})
    overall = "PASS" if all(x["status"] == "PASS" for x in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"), json.dumps({"task": "m12_3", "overall_status": overall, "plan_commit": plan_commit, "gates": gates}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "pyarrow")},
           "git_head": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(), "runtime_s": round(time.time() - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"quantile": Q, "split": "first 50% of grid bins = TRAIN", "methods": METHODS, "seeds": SEEDS,
           "hgb": {"max_iter": 300, "learning_rate": 0.05, "random_state": 17}, "zscore_z": 4,
           "if": {"n_estimators": 100, "contamination": 175 / 17410, "random_state": 17}}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2) + "\n")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
    log(f"m12_3 done: {overall} in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
