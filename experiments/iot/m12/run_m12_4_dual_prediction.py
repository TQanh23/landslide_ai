"""m12_4: rain-aware dual prediction of soil moisture to cut LoRaWAN transmissions.

Plan: artifacts/decisions/m12_4_plan.md; deviations D1-D13: artifacts/decisions/m12_4_deviations.md.
Data loading, labels L1-L4 and the 10-min grid are reused from run_m12_2_pukrongta_qc_eval.py.
Transmission is simulated on real THIRD_PARTY_SENSOR data. Run from the repo root. Writes results/m12_4/.
Experimental prototype; no operational claim, airtime is not measured energy.
"""
import json
import math
import os
import platform
import subprocess
import sys
import time
import warnings
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_2_pukrongta_qc_eval as tb  # noqa: E402  (test bench)

OUT = "results/m12_4"
P = "m12_4_"
PLAN = "artifacts/decisions/m12_4_plan.md"
DEV = "artifacts/decisions/m12_4_deviations.md"
SOIL = tb.SOIL
SEEDS = tb.SEEDS
EPS = [1, 2, 3, 5]
H = 36  # heartbeat 6 h = 36 bins; max horizon
CAP = 1008  # D4: since-rain cap, 7 days
SKILL_K = [6, 18, 36]
FIXED = {"FIX10": 1, "FIX30": 3, "FIX60": 6}
CAUSES = ["after_gap", "rain_change", "eps", "heartbeat", "fixed"]
PAYLOAD = 12
TAGS = {"provenance": "THIRD_PARTY_SENSOR", "transmission": "SIMULATED"}
HGB = dict(max_iter=300, learning_rate=0.05, random_state=17)
MLP = dict(hidden_layer_sizes=(32, 32), max_iter=500, early_stopping=True)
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


def lora_airtime_ms(pl, sf, bw=125e3, cr=1, n_pre=8, crc=1, ih=0, de=0):
    """Semtech SX1276 datasheet time-on-air (D11)."""
    tsym = 2 ** sf / bw * 1000
    num = 8 * pl - 4 * sf + 28 + 16 * crc - 20 * ih
    n_pay = 8 + max(math.ceil(num / (4 * (sf - 2 * de))) * (cr + 4), 0)
    return (n_pre + 4.25) * tsym + n_pay * tsym


AIRTIME = {sf: lora_airtime_ms(PAYLOAD, sf) for sf in (7, 10)}
assert abs(AIRTIME[7] - 41.216) < 1e-6 and abs(AIRTIME[10] - 288.768) < 1e-6, AIRTIME


# ----------------------------------------------------------------------------- data
def prepare(node):
    df = tb.load_native(node)
    lab, transient, _ = tb.native_labels(df)
    g, gl, rain, _, _ = tb.to_grid(df, lab, transient)
    n = len(g)
    X = g[SOIL].to_numpy(dtype=float)
    labs = gl[SOIL].to_numpy(dtype=object)
    clean = (labs == "CLEAN").all(axis=1)
    valid = clean & ~np.isnan(X).any(axis=1)  # D1
    start = valid & ~np.r_[False, valid[:-1]]
    seg = np.where(valid, np.cumsum(start), -1)
    onset = rain & ~np.r_[False, rain[:-1]]
    last = np.maximum.accumulate(np.where(onset, np.arange(n), -1))
    since = np.where(last >= 0, np.minimum(np.arange(n) - last, CAP), CAP).astype(float)  # D4
    hour = g.index.hour + g.index.minute / 60
    train = np.arange(n) < n // 2
    amb = (labs == "AMBIGUOUS_100").any(axis=1)
    return dict(node=node, g=g, X=X, valid=valid, seg=seg, rain=rain, since=since,
                hsin=np.sin(2 * np.pi * hour / 24).to_numpy(), hcos=np.cos(2 * np.pi * hour / 24).to_numpy(),
                train=train, test=~train, n=n, n_clean_nan=int((clean & ~valid).sum()), amb=amb)


def feats(nd, x0, slope, k, t):
    """Features known to the gateway (plan section 2); rain/hour at prediction time t (D3)."""
    return np.column_stack([x0, slope, k, nd["rain"][t].astype(float), nd["since"][t], nd["hsin"][t], nd["hcos"][t]])


def make_pairs(nd, mask, rng):
    """(t0, t0+k) pairs, both valid, same segment, inside mask; previous packet at t0-j (D3)."""
    valid, seg, X, n = nd["valid"], nd["seg"], nd["X"], nd["n"]
    T0 = np.flatnonzero(valid & mask)
    t0s, ts, ks = [], [], []
    for k in range(1, H + 1):
        t = T0 + k
        ok = t < n
        t0k, tk = T0[ok], t[ok]
        ok = valid[tk] & mask[tk] & (seg[tk] == seg[t0k])
        t0s.append(t0k[ok])
        ts.append(tk[ok])
        ks.append(np.full(ok.sum(), k))
    t0 = np.concatenate(t0s)
    t = np.concatenate(ts)
    k = np.concatenate(ks).astype(float)
    j = rng.integers(1, H + 1, size=len(t0))
    prev = t0 - j
    has = prev >= 0
    has[has] = (seg[prev[has]] == seg[t0[has]]) & mask[prev[has]]
    slope = np.zeros((len(t0), 3))
    slope[has] = (X[t0[has]] - X[prev[has]]) / j[has, None]
    F = feats(nd, X[t0], slope, k, t)
    Y = X[t] - X[t0]
    used = np.unique(np.concatenate([t0, t, prev[has]]))
    return dict(F=F, Y=Y, t0=t0, t=t, k=k, x0=X[t0], slope=slope, used=used)


# ----------------------------------------------------------------------------- predictors
class Learned:
    def __init__(self, kind, seed=17):
        self.kind, self.seed, self.models, self.n_conv_warn = kind, seed, [], 0

    def fit(self, F, Y):
        if self.kind == "P3":
            self.scaler = StandardScaler().fit(F)  # D10
            F = self.scaler.transform(F)
        for d in range(3):
            if self.kind == "P2":
                m = HistGradientBoostingRegressor(**HGB)
            else:
                m = MLPRegressor(random_state=self.seed, **MLP)
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always", ConvergenceWarning)
                m.fit(F, Y[:, d])
            self.n_conv_warn += sum(issubclass(x.category, ConvergenceWarning) for x in w)
            self.models.append(m)
        return self

    def delta(self, F):
        if self.kind == "P3":
            F = self.scaler.transform(F)
        return np.column_stack([m.predict(F) for m in self.models])


def horizon(nd, name, model, t0, prev_t):
    """x_hat for t0+1 .. t0+H from the last packet at t0 and the one before it (prev_t or None)."""
    X, n = nd["X"], nd["n"]
    ks = np.arange(1, H + 1, dtype=float)
    t = np.minimum(t0 + np.arange(1, H + 1), n - 1)
    x0 = np.repeat(X[t0][None, :], H, axis=0)
    slope = np.zeros((H, 3)) if prev_t is None else np.repeat(((X[t0] - X[prev_t]) / (t0 - prev_t))[None, :], H, axis=0)
    if name == "P0":
        return x0
    if name == "P1":
        return np.clip(x0 + slope * ks[:, None], 0, 100)
    return np.clip(x0 + model.delta(feats(nd, x0, slope, ks, t)), 0, 100)  # D5


def simulate(nd, name, model, eps):
    """Dual prediction over TEST bins (plan section 1, D6). Returns reconstruction, sent flag, cause."""
    X, valid, rain, n = nd["X"], nd["valid"], nd["rain"], nd["n"]
    rec = np.full((n, 3), np.nan)
    cause = np.full(n, "", dtype=object)
    last_t = prev_t = prev_rain = Hx = None
    for t in np.flatnonzero(nd["test"]):
        if not valid[t]:
            last_t = prev_t = prev_rain = None
            continue
        x, c = X[t], None
        if last_t is None:
            c = "after_gap"
        elif rain[t] != prev_rain:
            c = "rain_change"
        else:
            k = t - last_t
            xh = Hx[k - 1]
            if (np.abs(x - xh) > eps).any():
                c = "eps"
            elif k >= H:
                c = "heartbeat"
        if c:
            rec[t] = x
            cause[t] = c
            prev_t, last_t = last_t, t
            Hx = horizon(nd, name, model, t, prev_t)
        else:
            rec[t] = xh
        prev_rain = rain[t]
    return rec, cause


def simulate_fixed(nd, period):
    """D7: send every `period` bins (grid index) plus first valid bin after a gap; hold last value."""
    X, valid, n = nd["X"], nd["valid"], nd["n"]
    rec = np.full((n, 3), np.nan)
    cause = np.full(n, "", dtype=object)
    held = None
    for t in np.flatnonzero(nd["test"]):
        if not valid[t]:
            held = None
            continue
        if held is None or t % period == 0:
            cause[t] = "after_gap" if held is None else "fixed"
            held = X[t]
        rec[t] = held
    return rec, cause


# ----------------------------------------------------------------------------- scoring
def score(nd, rec, cause, eps):
    X, valid, rain, test = nd["X"], nd["valid"], nd["rain"], nd["test"]
    m = valid & test
    err = np.abs(X - rec)[m]
    if eps is not None:
        assert np.all(err <= eps + 1e-9), f"G2: error bound violated ({np.nanmax(err)} > {eps})"
    assert not np.isnan(err).any()
    sent = cause != ""
    days = test.sum() / 144
    days_rain = (test & rain).sum() / 144
    days_dry = (test & ~rain).sum() / 144
    n_pk = int(sent.sum())
    pk = {"packets": n_pk, "packets_per_day": n_pk / days, "test_days": days}
    for c in CAUSES:
        pk["n_" + c] = int((cause == c).sum())
    pk["packets_rain"] = int((sent & rain).sum())
    pk["packets_dry"] = int((sent & ~rain).sum())
    pk["packets_per_day_rain"] = pk["packets_rain"] / days_rain if days_rain else np.nan
    pk["packets_per_day_dry"] = pk["packets_dry"] / days_dry if days_dry else np.nan
    for sf, a in AIRTIME.items():
        pk[f"airtime_ms_per_day_sf{sf}"] = pk["packets_per_day"] * a
    er = np.abs(X - rec)
    mr = m & rain
    rc = {"n_cells": int(m.sum()) * 3, "mae": float(err.mean()), "max_err": float(err.max()),
          "n_cells_rain": int(mr.sum()) * 3, "mae_rain": float(er[mr].mean()) if mr.any() else np.nan}
    for j, d in enumerate(SOIL):
        rc["mae_" + d] = float(err[:, j].mean())
    return pk, rc


def main():
    t_start = time.time()
    os.makedirs(OUT, exist_ok=True)
    gates = []
    plan_commit = subprocess.run(["git", "log", "-1", "--format=%h", "--", PLAN], capture_output=True, text=True).stdout.strip()
    dev_commit = subprocess.run(["git", "log", "-1", "--format=%h", "--", DEV], capture_output=True, text=True).stdout.strip()
    log(f"m12_4 start; plan commit {plan_commit}; deviations commit {dev_commit}; airtime ms {AIRTIME}")
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    g1 = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if g1 else "FAIL", "observed": obs})
    if not g1:
        raise SystemExit("G1 FAIL")

    nodes, split_rows = {}, []
    for node in ("Node1", "Node2"):
        nd = prepare(node)
        nodes[node] = nd
        v, r, tr, te = nd["valid"], nd["rain"], nd["train"], nd["test"]
        split_rows.append({"node": node, "bins": nd["n"], "train_bins": int(tr.sum()), "test_bins": int(te.sum()),
                           "train_end_utc": nd["g"].index[nd["n"] // 2 - 1], "test_start_utc": nd["g"].index[nd["n"] // 2],
                           "test_days": te.sum() / 144, "train_valid": int((v & tr).sum()), "test_valid": int((v & te).sum()),
                           "train_valid_rain": int((v & tr & r).sum()), "test_valid_rain": int((v & te & r).sum()),
                           "test_rain_bins": int((te & r).sum()), "test_segments": int(len(np.unique(nd["seg"][v & te]))),
                           "test_amb100_rain": int((nd["amb"] & te & r).sum()), "test_amb100_dry": int((nd["amb"] & te & ~r).sum()),
                           "clean_but_nan": nd["n_clean_nan"], **TAGS})
    write_csv(pd.DataFrame(split_rows), "split.csv")
    log(f"split: {split_rows}")

    # ---- fit (G4: within-node fit indices must lie in TRAIN)
    models, fit_rows = {}, []
    for node, nd in nodes.items():
        pr = make_pairs(nd, nd["train"], np.random.default_rng(17))
        assert np.all(nd["train"][pr["used"]]), "G4: fit on TEST"
        models[("within", node, "P2", 17)] = Learned("P2").fit(pr["F"], pr["Y"])
        for s in SEEDS:
            models[("within", node, "P3", s)] = Learned("P3", s).fit(pr["F"], pr["Y"])
        fit_rows.append({"protocol": "within", "fit_node": node, "eval_node": node, "n_pairs": len(pr["t0"]),
                         "n_bins_used": len(pr["used"]), "max_bin_used": int(pr["used"].max()), "train_last_bin": nd["n"] // 2 - 1})
        log(f"{node} within-node models fitted on {len(pr['t0'])} TRAIN pairs")
    for a, b in (("Node1", "Node2"), ("Node2", "Node1")):
        nd = nodes[a]
        pr = make_pairs(nd, np.ones(nd["n"], dtype=bool), np.random.default_rng(17))
        models[("cross", b, "P2", 17)] = Learned("P2").fit(pr["F"], pr["Y"])
        for s in SEEDS:
            models[("cross", b, "P3", s)] = Learned("P3", s).fit(pr["F"], pr["Y"])
        fit_rows.append({"protocol": "cross", "fit_node": a, "eval_node": b, "n_pairs": len(pr["t0"]),
                         "n_bins_used": len(pr["used"]), "max_bin_used": int(pr["used"].max()), "train_last_bin": -1})
        log(f"cross models fitted on all of {a} ({len(pr['t0'])} pairs), to score {b}")
    conv = {f"{k[0]}|{k[1]}|{k[2]}|{k[3]}": m.n_conv_warn for k, m in models.items() if m.kind == "P3"}
    log(f"models fitted (G4 checkpoint); MLP convergence warnings: {sum(conv.values())}; TEST simulation starts")

    # ---- forecast skill on TEST pairs (D9)
    skill_rows = []
    for node, nd in nodes.items():
        pr = make_pairs(nd, nd["test"], np.random.default_rng(17))
        y = pr["Y"]
        preds = {"P0": np.zeros_like(y), "P1": np.clip(pr["x0"] + pr["slope"] * pr["k"][:, None], 0, 100) - pr["x0"]}
        for key, m in models.items():
            if key[1] == node:
                preds[(key[0], key[2], key[3])] = np.clip(pr["x0"] + m.delta(pr["F"]), 0, 100) - pr["x0"]
        for k in SKILL_K:
            sel = pr["k"] == k
            for key, yh in preds.items():
                proto, name, seed = ("within", key, "-") if isinstance(key, str) else key
                skill_rows.append({"node": node, "protocol": proto, "predictor": name, "seed": seed, "k": k,
                                   "n_pairs": int(sel.sum()), "mae": float(np.abs(y[sel] - yh[sel]).mean()), **TAGS})
    write_csv(pd.DataFrame(skill_rows), "forecast_skill.csv")
    log("forecast skill written")

    # ---- transmission simulation
    pk_rows, rc_rows, traces = [], [], {}
    runs = []
    for node in nodes:
        for name, per in FIXED.items():
            runs.append((node, "within", name, "-", None, per))
        for eps in EPS:
            runs.append((node, "within", "P0", "-", eps, None))
            runs.append((node, "within", "P1", "-", eps, None))
            for proto in ("within", "cross"):
                runs.append((node, proto, "P2", 17, eps, None))
                for s in SEEDS:
                    runs.append((node, proto, "P3", s, eps, None))
    for node, proto, name, seed, eps, per in runs:
        nd = nodes[node]
        if per is not None:
            rec, cause = simulate_fixed(nd, per)
        else:
            rec, cause = simulate(nd, name, models.get((proto, node, name, seed)), eps)
        pk, rc = score(nd, rec, cause, eps)
        key = {"node": node, "protocol": proto, "predictor": name, "seed": seed, "eps": eps if eps is not None else "-"}
        pk_rows.append({**key, **pk, **TAGS})
        rc_rows.append({**key, **rc, **TAGS})
        if node == "Node2" and proto == "within" and eps == 2 and name in ("P0", "P1", "P2"):
            traces[name] = (rec, cause)
        log(f"simulated {node} {proto} {name} seed={seed} eps={eps}: {pk['packets_per_day']:.1f} packets/day")
    gates.append({"gate_id": "G2_ERROR_BOUND", "status": "PASS",
                  "observed": f"|x - x_hat| <= eps asserted on every valid TEST cell for {sum(r[4] is not None for r in runs)} runs"})

    pkd = pd.DataFrame(pk_rows)
    ref = pkd[pkd["protocol"] == "within"]
    p0 = ref[ref["predictor"] == "P0"].set_index(["node", "eps"])["packets_per_day"]
    f10 = ref[ref["predictor"] == "FIX10"].set_index("node")["packets_per_day"]
    pkd["saving_vs_P0"] = [1 - r.packets_per_day / p0[(r.node, r.eps)] if r.eps != "-" else np.nan for r in pkd.itertuples()]
    pkd["saving_vs_FIX10"] = [1 - r.packets_per_day / f10[r.node] for r in pkd.itertuples()]
    write_csv(pkd, "packets.csv")
    write_csv(pd.DataFrame(rc_rows), "reconstruction.csv")

    # ---- summary (mean +- sd over seeds) and verdict (plan section 5, D8)
    rcd = pd.DataFrame(rc_rows)
    both = pkd.merge(rcd, on=["node", "protocol", "predictor", "seed", "eps", "provenance", "transmission"])
    cols = ["packets_per_day", "packets_per_day_rain", "packets_per_day_dry", "airtime_ms_per_day_sf7",
            "airtime_ms_per_day_sf10", "saving_vs_P0", "saving_vs_FIX10", "mae", "max_err", "mae_rain"]
    summ = both.groupby(["node", "protocol", "predictor", "eps"], sort=False)[cols].agg(["mean", "std"])
    summ.columns = [f"{a}_{b}" for a, b in summ.columns]
    summ = summ.reset_index()
    w = summ[summ["protocol"] == "within"].set_index(["node", "predictor", "eps"])["packets_per_day_mean"]
    verdict = {}
    for name in ("P2", "P3"):
        per_node = {}
        for node in nodes:
            wins = [e for e in EPS if w[(node, name, e)] < w[(node, "P0", e)] and w[(node, name, e)] < w[(node, "P1", e)]]
            per_node[node] = {"eps_won": wins, "n_won": len(wins), "ok": len(wins) >= 3}
        n_ok = sum(v["ok"] for v in per_node.values())
        verdict[name] = {"per_node": per_node, "verdict": "BETTER" if n_ok == 2 else ("INCONSISTENT" if n_ok == 1 else "NOT_BETTER")}
    summ["verdict"] = summ["predictor"].map(lambda p: verdict[p]["verdict"] if p in verdict else "")
    for k_, v_ in TAGS.items():
        summ[k_] = v_
    write_csv(summ, "summary.csv")
    log(f"verdict: {json.dumps(verdict)}")

    # ---- trace and figures
    nd = nodes["Node2"]
    tr = pd.DataFrame({"ts": nd["g"].index, "rain": nd["rain"], "valid": nd["valid"], "test": nd["test"]})
    for j, d in enumerate(SOIL):
        tr[d] = nd["X"][:, j]
        for name, (rec, cause) in traces.items():
            tr[f"{name}_{d}"] = rec[:, j]
    for name, (rec, cause) in traces.items():
        tr[f"{name}_cause"] = cause
    tr["eps"] = 2
    for k_, v_ in TAGS.items():
        tr[k_] = v_
    tr.to_parquet(os.path.join(OUT, P + "trace_node2.parquet"), index=False)
    figures(summ, pkd, tr)
    log("figures written")

    # ---- gates G3-G5
    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    gates.append({"gate_id": "G3_PYTEST_AND_SMOKE", "status": "PASS" if py.returncode == 0 and sm.returncode == 0 else "FAIL",
                  "observed": f"pytest exit {py.returncode}; smoke exit {sm.returncode}"})
    fit_line = next(i for i, l in enumerate(LOG) if "models fitted (G4 checkpoint)" in l)
    sim_line = next(i for i, l in enumerate(LOG) if l.split(" ", 1)[1].startswith("simulated"))
    g4 = fit_line < sim_line and all(r["max_bin_used"] <= r["train_last_bin"] for r in fit_rows if r["protocol"] == "within")
    gates.append({"gate_id": "G4_NO_FIT_ON_TEST", "status": "PASS" if g4 else "FAIL",
                  "observed": {"fit": fit_rows, "fit_log_line": fit_line, "first_simulation_log_line": sim_line}})
    st = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.splitlines()
    th = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "src/iot/quality/thresholds.py"]).returncode != 0
    unexpected = [l for l in st if "m12_4" not in l]
    gates.append({"gate_id": "G5_ONLY_NEW_M12_4_FILES", "status": "PASS" if not unexpected and not th else "FAIL",
                  "observed": {"unexpected": unexpected, "thresholds_py_changed": th}})
    overall = "PASS" if all(x["status"] == "PASS" for x in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_4", "overall_status": overall, "plan_commit": plan_commit, "deviations_commit": dev_commit,
                           "gates": gates, "verdict": verdict}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "pyarrow", "matplotlib")},
           "git_head": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
           "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"eps": EPS, "heartbeat_bins": H, "since_rain_cap_bins": CAP, "skill_k": SKILL_K, "fixed_periods_bins": FIXED,
           "split": "first 50% of grid bins = TRAIN", "seeds": SEEDS, "hgb": HGB, "mlp": {**MLP, "hidden_layer_sizes": [32, 32]},
           "pair_prev_j": "uniform 1..36, np.random.default_rng(17) (D3)", "payload_bytes": PAYLOAD,
           "lora": {"bw_hz": 125000, "cr": "4/5", "preamble": 8, "explicit_header": True, "crc": True, "de": 0},
           "airtime_ms": AIRTIME, "cause_priority": CAUSES[:4], "mlp_convergence_warnings": conv, **TAGS}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2) + "\n")
    log(f"m12_4 done: {overall} in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def figures(summ, pkd, tr):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"P0": "#4C72B0", "P1": "#DD8452", "P2": "#55A868", "P3": "#C44E52"}
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    w = summ[summ["protocol"] == "within"]
    for ax, node in zip(axes, ("Node1", "Node2")):
        for name in ("P0", "P1", "P2", "P3"):
            s = w[(w["node"] == node) & (w["predictor"] == name)]
            ax.errorbar(s["eps"].astype(float), s["packets_per_day_mean"], yerr=s["packets_per_day_std"].fillna(0),
                        marker="o", ms=4, capsize=2, color=colors[name], label=name)
        for name, ls in (("FIX10", ":"), ("FIX30", "--"), ("FIX60", "-.")):
            v = pkd[(pkd["node"] == node) & (pkd["predictor"] == name)]["packets_per_day"].iloc[0]
            ax.axhline(v, color="0.5", ls=ls, lw=1, label=name.replace("FIX", "fixed ") + " min")
        ax.set_title(node)
        ax.set_xlabel("ε (percentage points)")
        ax.set_xticks(EPS)
        ax.set_yscale("log")
    axes[0].set_ylabel("packets / day (TEST)")
    axes[1].legend(fontsize=7, ncol=2)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(OUT, f"{P}fig_packets_vs_eps.{ext}"), dpi=200)
    plt.close(fig)

    t = tr[(tr["ts"] >= pd.Timestamp("2025-04-06 12:00", tz="UTC")) & (tr["ts"] < pd.Timestamp("2025-04-09 00:00", tz="UTC"))]
    fig, axes = plt.subplots(3, 1, figsize=(9, 7), sharex=True)
    for ax, d in zip(axes, SOIL):
        ax.fill_between(t["ts"], 0, 1, where=t["rain"], transform=ax.get_xaxis_transform(), color="0.85", lw=0, label="rain")
        ax.plot(t["ts"], t[d], color="k", lw=1.2, label="measured")
        for i, name in enumerate(("P0", "P1", "P2")):
            ax.plot(t["ts"], t[f"{name}_{d}"], color=colors[name], lw=0.9, label=f"{name} reconstruction")
            sent = t[t[f"{name}_cause"] != ""]
            ax.plot(sent["ts"], np.full(len(sent), 0.02 + 0.04 * i), "|", color=colors[name], ms=6,
                    transform=ax.get_xaxis_transform())
        ax.set_ylabel(f"{d} (%)")
    axes[0].legend(fontsize=7, ncol=5, loc="upper left")
    axes[0].set_title("Node2 TEST, ε = 2; ticks at bottom = packets sent")
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(OUT, f"{P}fig_node2_rain_trace.{ext}"), dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
