"""m12_8: warning of the dangerous state from forecast soil moisture, with per-node relative thresholds, on fresh
simulated VAL/TEST nodes.

Plan: artifacts/decisions/m12_8_plan.md; deviations: artifacts/decisions/m12_8_deviations.md.
The simulator, H (source S1, 6 h, 60 cm), the W3 tilt detector and the packet-loss overlay are imported unchanged
from run_m12_7_forecast_warning.py. Every node, event and alarm here is SIMULATED_SENSOR (events are not
HISTORICAL_EVENT). The noise ranges are estimated from the TRAIN half of Pukrongta (THIRD_PARTY_SENSOR) exactly as in
m12_7; nothing is evaluated on the Pukrongta TEST half.

Run from the repo root:
    python experiments/iot/m12/run_m12_8_relative_warning.py --stage dev      # dev seeds 9000+i, prints only (D14)
    python experiments/iot/m12/run_m12_8_relative_warning.py --stage devfull --out <scratch dir>  # pipeline test
    python experiments/iot/m12/run_m12_8_relative_warning.py --stage full     # official run
Writes results/m12_8/. Experimental prototype; no operational claim. Every lead time, detection rate and false alarm
is measured on simulated scenarios only.
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_7_forecast_warning as m7  # noqa: E402  (simulator, H, W3, loss overlay; unchanged)

tb, racd = m7.tb, m7.racd
OUT = "results/m12_8"
P = "m12_8_"
PLAN = "artifacts/decisions/m12_8_plan.md"
DEV = "artifacts/decisions/m12_8_deviations.md"
BASE = "20cfcaa"  # plan header
M7_PARAMS = "artifacts/results/m12_7/m12_7_sim_params.csv"
M7_SIM_CHECK = "artifacts/results/m12_7/m12_7_sim_check.json"
M7_S1_PAIRS_6H = 40294  # m12_7 G4 record: S1 pairs for h = 36
PROV_SIM = m7.PROV_SIM
H6 = m7.HORIZONS["6h"]
NODE_SETS = {"TRAIN": [3000], "VAL": [5000, 6000], "TEST_IN": [5000, 6000, 7000], "TEST_OUT": [5000, 6000, 7000]}
DEV_SETS = {"TRAIN": [3000], "VAL": [9000], "TEST_IN": [9000], "TEST_OUT": [9000]}
M7_SEEDS = set(range(3000, 3048)) | set(range(9000, 9048))
J = 10.0  # jump compensation (plan section 3)
BASE_LAG, BASE_LEN, BASE_MIN = 144, 864, 144  # baseline window (t - 7 d, t - 24 h], >= 144 valid bins (D5)
MERGE_GAP = 144  # danger runs < 24 h apart are merged
MIN_TC = 288  # events with t_c < 48 h are excluded
PRE, POST = 144, 36  # detection window [t_c - 24 h, t_c + 6 h]
FA_PAD = 144  # an episode is a false alarm when it overlaps no [t_c - 24 h, t_e + 24 h)
RHO_GRID = np.arange(1, 41, dtype=float)
TAU_GRID = m7.TAU_GRID
FA_MAX, FA_TIME_MAX = 0.5, 0.05  # VAL constraint (plan section 5)
LEAD_MIN, FA_TOL, FA_TIME_TOL, MIN_PAIRED = 1.0, 0.1, 0.01, 5  # plan section 6
N_BOOT, BOOT_SEED = 2000, 17
REL = ["W1", "W2", "W2b"]
DETECTORS = REL + ["W3"]
TEST_GROUPS = ("TEST_IN", "TEST_OUT")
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


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()


def ts(det):
    return "S1" if det == "W2" else "-"


def forbidden(*args, **kwargs):
    raise RuntimeError("G4: m12_8 must not evaluate on the Pukrongta TEST half (D2)")


# ----------------------------------------------------------------------------- nodes and events
def make_node(i, seed_base, nr):
    """m12_7 simulate_node, unchanged; named SIM{seed}; the group follows the index i (plan section 1, D1)."""
    nd = m7.simulate_node(i, seed_base, nr)
    name = f"SIM{seed_base + i}"
    nd["params"]["node_id"] = name
    nd.update(node=name, seed=seed_base + i, seed_base=seed_base)
    return nd


def generate(sets, nr):
    return [make_node(i, sb, nr) for g, a, b in m7.GROUPS for sb in sets[g] for i in range(a, b)]


def danger_events(theta60, crit):
    """Plan section 2 on true theta60: runs >= theta_crit, runs < 24 h apart merged; (t_c, t_e, excluded) (D7)."""
    e = np.flatnonzero(np.diff(np.r_[0, (theta60 >= crit).astype(int), 0]))
    runs = []
    for a, b in zip(e[::2], e[1::2]):
        if runs and a - runs[-1][1] < MERGE_GAP:
            runs[-1][1] = b
        else:
            runs.append([a, b])
    return [(int(a), int(b), bool(a < MIN_TC)) for a, b in runs]


def train_matches_m12_7(path):
    """G2: the 24 TRAIN rows equal m12_7_sim_params.csv in every column except node_id (D1)."""
    new = pd.read_csv(path, float_precision="round_trip")
    old = pd.read_csv(M7_PARAMS, float_precision="round_trip")
    new = new[new["group"] == "TRAIN"].reset_index(drop=True)
    old = old[old["group"] == "TRAIN"].reset_index(drop=True)
    if list(new.columns) != list(old.columns) or len(new) != len(old) or len(new) != 24:
        return False, ["columns or row count differ"]
    bad = [c for c in old.columns if c != "node_id" and not new[c].equals(old[c])]
    return not bad, bad


# ----------------------------------------------------------------------------- relative detectors
def compensate(x, ok):
    """Plan section 3: a step |d| >= J between consecutive valid bins is subtracted from every later bin (D4)."""
    xt = np.full(len(x), np.nan)
    v = np.flatnonzero(ok)
    if not len(v):
        return xt, 0
    d = np.r_[0.0, np.diff(x[v])]
    jump = np.abs(d) >= J
    xt[v] = x[v] - np.cumsum(np.where(jump, d, 0.0))
    return xt, int(jump.sum())


def baseline(xt):
    """b(t) = median of valid x~ in bins (t - 1008, t - 144]; NaN with fewer than 144 valid bins (D5)."""
    return pd.Series(xt).rolling(BASE_LEN, min_periods=BASE_MIN).median().shift(BASE_LAG).to_numpy()


def delta_hat(nd, model60):
    """Delta^ of H(S1, 6 h, 60 cm) on the R0-masked series, as W2 in m7.scores (m12_7 D9); not clipped (D3)."""
    X = nd["X"]
    ok = ~racd.layer0(X)
    Xm = np.where(ok, X, np.nan)
    out = np.full(nd["n"], np.nan)
    idx = np.flatnonzero(ok[:, 2])
    if len(idx):
        out[idx] = model60.predict(m7.features(Xm, nd["rbin"], nd["since"], nd["hs"], nd["hc"])[idx])
    return out


def rel_scores(nd, model60):
    """Plan section 3: W1, W2, W2b relative to b(t) (not clipped, D3, D6); W3 is the m12_7 detector."""
    xt, n_jumps = compensate(nd["X"][:, 2], ~racd.layer0(nd["X"][:, 2]))
    b = baseline(xt)
    dh = delta_hat(nd, model60)
    lag = np.full(nd["n"], np.nan)
    lag[6:] = xt[:-6]
    s = {"W1": xt - b, "W2": xt + dh - b, "W2b": xt + 6 * (xt - lag) - b, "W3": m7.scores(nd, model60)["W3"]}
    return s, {"xt": xt, "b": b, "dhat": dh, "n_jumps": n_jumps}


def episodes(a):
    """Alarm episodes [s, last on bin]; a new episode starts after 6 h without alarm (m12_7 D10, D8)."""
    st = m7.episode_starts(a)
    on = np.flatnonzero(a)
    ends = [int(on[np.searchsorted(on, s) - 1]) for s in st[1:]] + ([int(on[-1])] if len(on) else [])
    return list(zip(st.tolist(), ends))


def score_events(a, events, n):
    """D8: detected = an episode overlaps [t_c - 24 h, t_c + 6 h]; lead from the earliest such episode, in [-6, 24] h.
    False alarm = an episode overlapping no [t_c - 24 h, t_e + 24 h), excluded events included (D7)."""
    eps = episodes(a)
    rows = []
    for t_c, t_e, excl in events:
        w0, w1 = max(t_c - PRE, 0), min(t_c + POST, n - 1)
        hit = [s for s, e in eps if s <= w1 and e >= w0]
        rows.append({"t_c": t_c, "t_e": t_e, "excluded": excl, "detected": bool(hit),
                     "lead_h": (t_c - max(hit[0], t_c - PRE)) / 6 if hit else np.nan,
                     "episode_start": hit[0] if hit else -1})
    cover = np.zeros(n, dtype=bool)
    for t_c, t_e, _ in events:
        cover[max(t_c - FA_PAD, 0):min(t_e + FA_PAD, n)] = True
    n_fa = sum(1 for s, e in eps if not cover[s:e + 1].any())
    return rows, {"n_episodes": len(eps), "n_fa": n_fa, "fa_bins": int((a & ~cover).sum()),
                  "outside_bins": int((~cover).sum()), "days": n / 144}


def run_rel(nodes, sc, ev, det, thr):
    ev_rows, node_rows = [], []
    for nd in nodes:
        rows, nr_ = score_events(m7.alarm(sc[nd["node"]][det], thr), ev[nd["node"]], nd["n"])
        base = {"node_id": nd["node"], "group": nd["group"], "seed": nd["seed"], "failed": nd["failed"]}
        ev_rows += [{**base, **r} for r in rows]
        node_rows.append({**base, "n_bins": nd["n"], **nr_})
    return ev_rows, node_rows


def aggregate_rel(ev_rows, node_rows):
    """Pooled per group (plan section 4): evaluable events only; FA time over bins outside every event interval."""
    ev = [r for r in ev_rows if not r["excluded"]]
    leads = [r["lead_h"] for r in ev if r["detected"]]
    days = sum(r["days"] for r in node_rows)
    out_bins = sum(r["outside_bins"] for r in node_rows)
    n_fa = sum(r["n_fa"] for r in node_rows)
    return {"n_nodes": len(node_rows), "n_events": len(ev), "n_excluded": len(ev_rows) - len(ev), "n_detected": len(leads),
            "detection_rate": len(leads) / len(ev) if ev else np.nan,
            "lead_h_median": float(np.median(leads)) if leads else np.nan,
            "lead_h_p25": float(np.percentile(leads, 25)) if leads else np.nan,
            "n_false_alarms": int(n_fa), "node_days": days, "fa_per_30d": n_fa / days * 30,
            "fa_time_frac": sum(r["fa_bins"] for r in node_rows) / out_bins if out_bins else np.nan}


# ----------------------------------------------------------------------------- thresholds on VAL
def pick(cand, feasible):
    """Plan section 5 (D9): max detection rate, max median lead, lower FA/30 d, higher threshold.
    No feasible threshold: lowest FA/30 d first, then the same order; flagged no_feasible."""
    def key(c):
        ag = c[1]
        dr, ld = ag["detection_rate"], ag["lead_h_median"]
        return (-1.0 if np.isnan(dr) else dr, -np.inf if np.isnan(ld) else ld, -ag["fa_per_30d"], c[0])

    feas = [c for c in cand if feasible(c[1])]
    if feas:
        return max(feas, key=key), False
    low = min(c[1]["fa_per_30d"] for c in cand)
    return max([c for c in cand if c[1]["fa_per_30d"] == low], key=key), True


def select_thresholds(val, sc, ev):
    sweep, chosen = [], {}
    for det in REL:
        cand = []
        for thr in RHO_GRID:
            ag = aggregate_rel(*run_rel(val, sc, ev, det, thr))
            cand.append((float(thr), ag))
            sweep.append({"detector": det, "threshold": float(thr), "target": "danger_state", **ag,
                          "provenance": PROV_SIM, "train_source": ts(det)})
        best, nf = pick(cand, lambda ag: ag["fa_per_30d"] <= FA_MAX and ag["fa_time_frac"] <= FA_TIME_MAX)
        chosen[det] = {"threshold": best[0], "no_feasible": nf, "target": "danger_state", "val": best[1]}
    cand = []
    for thr in TAU_GRID:  # W3: failure target with the m12_7 metrics (plan section 5, D9)
        ag = m7.aggregate(m7.run_detector(val, sc, "W3", thr))
        cand.append((float(thr), ag))
        sweep.append({"detector": "W3", "threshold": float(thr), "target": "failure_m12_7", **ag,
                      "provenance": PROV_SIM, "train_source": "-"})
    best, nf = pick(cand, lambda ag: ag["fa_per_30d"] <= FA_MAX)
    chosen["W3"] = {"threshold": best[0], "no_feasible": nf, "target": "failure_m12_7", "val": best[1]}
    return chosen, pd.DataFrame(sweep)


# ----------------------------------------------------------------------------- Q2', Q3
def paired(ea, eb):
    """lead_a - lead_b on evaluable events detected by both detectors."""
    assert len(ea) == len(eb)
    d = []
    for ra, rb in zip(ea, eb):
        assert (ra["node_id"], ra["t_c"]) == (rb["node_id"], rb["t_c"])
        if not ra["excluded"] and ra["detected"] and rb["detected"]:
            d.append(ra["lead_h"] - rb["lead_h"])
    return np.array(d, dtype=float)


def bootstrap_ci(d):
    """95 % percentile interval of the median, resampling events; descriptive only (D10)."""
    if not len(d):
        return [None, None]
    rng = np.random.default_rng(BOOT_SEED)
    med = np.median(d[rng.integers(0, len(d), (N_BOOT, len(d)))], axis=1)
    return [float(np.percentile(med, 2.5)), float(np.percentile(med, 97.5))]


def q2p_verdict(ev_by, agg):
    """Plan section 6 (D10): a beats b when, on both TEST groups at 0 % loss, the median paired lead difference is
    >= 1 h, the detection rate is >= b, FA/30 d <= b + 0.1 and FA time <= b + 1 point."""
    out = {}
    for a, b in (("W2", "W1"), ("W2", "W2b"), ("W2b", "W1")):
        per = {}
        for grp in TEST_GROUPS:
            d = paired(ev_by[(grp, a)], ev_by[(grp, b)])
            x, y = agg[(grp, a)], agg[(grp, b)]
            row = {"n_paired": len(d), "median_diff_h": float(np.median(d)) if len(d) else None,
                   "ci95_h": bootstrap_ci(d)}
            if len(d) < MIN_PAIRED:
                per[grp] = {**row, "evaluable": False}
                continue
            lead_ok = row["median_diff_h"] >= LEAD_MIN
            det_ok = x["detection_rate"] >= y["detection_rate"]
            fa_ok = x["fa_per_30d"] <= y["fa_per_30d"] + FA_TOL and x["fa_time_frac"] <= y["fa_time_frac"] + FA_TIME_TOL
            per[grp] = {**row, "evaluable": True, "lead_ok": bool(lead_ok), "detection_ok": bool(det_ok),
                        "fa_ok": bool(fa_ok), "all_ok": bool(lead_ok and det_ok and fa_ok)}
        if not all(v["evaluable"] for v in per.values()):
            v = "NOT_EVALUABLE"
        else:
            v = "EARLIER" if all(v["all_ok"] for v in per.values()) else "NOT_EARLIER"
        out[f"{a}_vs_{b}"] = {"groups": per, "verdict": v, "role": "descriptive" if a == "W2b" else "verdict"}
    return out


def failure_descriptive(test, ev, ev_by, w3_by):
    """Q3 (D12): on failed TEST nodes, time from the start of the W1/W2 episode that detects the last event to t_f,
    next to the m12_7 W3 lead time."""
    rows = []
    for nd in test:
        if not nd["failed"]:
            continue
        evs = ev[nd["node"]]
        last = max(evs) if evs else None
        row = {"node_id": nd["node"], "group": nd["group"], "seed": nd["seed"], "t_f_bin": nd["n"],
               "last_t_c": last[0] if last else -1, "last_t_e": last[1] if last else -1,
               "danger_before_failure_h": (nd["n"] - last[0]) / 6 if last else np.nan,
               "last_event_excluded": last[2] if last else None}
        for det in ("W1", "W2"):
            r = next((x for x in ev_by[(nd["group"], det)] if x["node_id"] == nd["node"] and x["t_c"] == last[0]),
                     None) if last else None
            if last is None:
                tt, why = np.nan, "no_event"
            elif last[2]:
                tt, why = np.nan, "event_excluded"
            elif not r["detected"]:
                tt, why = np.nan, "missed"
            else:
                tt, why = (nd["n"] - r["episode_start"]) / 6, "ok"
            row[f"{det}_time_to_failure_h"], row[f"{det}_reason"] = tt, why
        w = w3_by[nd["node"]]
        row.update(W3_detected=bool(w["detected"]), W3_lead_h_m12_7=w["lead_h"], provenance=PROV_SIM,
                   train_source="S1 (W2)")
        rows.append(row)
    return pd.DataFrame(rows)


def lossy_node(nd, seed):
    """D11: the m12_7 overlay (m12_7 D12) keyed by the node seed, so nodes sharing the index i get different masks."""
    out = m7.overlay_loss({**nd, "i": nd["seed"]}, seed)
    out.update(i=nd["i"], seed=nd["seed"])
    return out


# ----------------------------------------------------------------------------- internal checks
def logic_checks():
    """New warning logic on synthetic arrays (D4, D5, D7, D8, D9)."""
    x = np.r_[np.full(10, 40.0), np.full(10, 70.0), [82.0, 82.0], np.full(5, 70.0), [75.0]]
    ok = np.ones(len(x), dtype=bool)
    ok[12:14] = False
    xt, nj = compensate(x, ok)
    assert nj == 3 and np.isnan(xt[~ok]).all() and np.allclose(xt[ok][:-1], 40.0) and xt[-1] == 45.0, xt
    rng = np.random.default_rng(0)
    y = rng.normal(50, 5, 3000)
    y[rng.random(3000) < 0.3] = np.nan
    y[1500:1900] = np.nan
    b = baseline(y)
    kinds = set()
    for t in (0, 143, 287, 300, 1000, 1700, 2000, 2400, 2999):
        w = y[max(0, t - 1007):max(0, t - 143)]
        w = w[~np.isnan(w)]
        ref = float(np.median(w)) if len(w) >= BASE_MIN else np.nan
        assert (np.isnan(ref) and np.isnan(b[t])) or abs(ref - b[t]) < 1e-9, (t, ref, b[t])
        kinds.add(bool(np.isnan(ref)))
    assert kinds == {True, False}
    th = np.zeros(2000)
    th[100:120] = th[300:310] = th[453:470] = th[614:700] = 1
    assert danger_events(th, 1.0) == [(100, 120, True), (300, 470, False), (614, 700, False)]
    n = 3000
    events = [(1000, 1100, False), (2000, 2050, False), (2600, 2700, False)]
    a = np.zeros(n, dtype=bool)
    a[700:1001] = a[1020] = True  # starts before t_c - 24 h, one episode -> lead 24 h
    a[2036:2041] = True  # starts at t_c + 6 h -> lead -6 h
    a[2190:2196] = True  # overlaps [t_c - 24 h, t_e + 24 h) -> not a false alarm
    a[2400:2411] = True  # false alarm
    a[2637] = True  # t_c + 37: not a detection, not a false alarm
    rows, nr_ = score_events(a, events, n)
    assert [(r["detected"], r["lead_h"]) for r in rows[:2]] == [(True, 24.0), (True, -6.0)] and not rows[2]["detected"]
    assert rows[0]["episode_start"] == 700 and episodes(a)[0] == (700, 1020)
    # FA time counts every alarm bin outside the intervals: 700-855 (episode began early), 2194-2195, 2400-2410
    assert nr_ == {"n_episodes": 5, "n_fa": 1, "fa_bins": 156 + 2 + 11, "outside_bins": n - 388 - 338 - 388,
                   "days": n / 144}, nr_
    ag = {"detection_rate": 0.5, "lead_h_median": 3.0, "fa_per_30d": 0.2, "fa_time_frac": 0.01}
    assert pick([(4.0, ag), (5.0, ag)], lambda g: True) == ((5.0, ag), False)
    assert pick([(4.0, {**ag, "fa_per_30d": 0.9}), (5.0, {**ag, "fa_per_30d": 1.0})], lambda g: g["fa_per_30d"] <= 0.5) \
        == ((4.0, {**ag, "fa_per_30d": 0.9}), True)
    return {"compensate": "ok", "baseline_vs_bruteforce": "ok", "event_merge": "ok", "episode_scoring": "ok",
            "threshold_pick": "ok"}


# ----------------------------------------------------------------------------- figures
def figures(test, ev, sc, aux, thr, ev_by):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"W1": "k", "W2": "#55A868", "W3": "#C44E52"}
    # 1. lowest-name TEST_IN node with an evaluable event, around its first evaluable event (rule, D13)
    cands = sorted((s for s in test if s["group"] == "TEST_IN" and any(not e[2] for e in ev[s["node"]])),
                   key=lambda s: s["node"])
    if cands:
        ex = cands[0]
        t_c, t_e, _ = next(e for e in ev[ex["node"]] if not e[2])
        k0, k1 = max(0, t_c - 5 * 144), min(t_e + 2 * 144, ex["n"])
        tt = ex["index"][k0:k1]
        a = aux[ex["node"]]
        fig, axes = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
        ax = axes[0]
        ax.plot(tt, a["xt"][k0:k1], color="k", lw=1, label="x̃60, jump-compensated (W1 input)")
        ax.plot(tt, (a["xt"] + a["dhat"])[k0:k1], color=colors["W2"], lw=0.9, label="x̃60 + Δ̂ 6 h, H(S1) (W2 input)")
        ax.plot(tt, a["b"][k0:k1], color="0.55", lw=0.9, label="baseline b(t)")
        for det in ("W1", "W2"):
            ax.plot(tt, (a["b"] + thr[det]["threshold"])[k0:k1], color=colors[det], lw=0.7, ls=":",
                    label=f"b + ρ, {det} (ρ = {thr[det]['threshold']:g})")
        for s0, e0, _x in ev[ex["node"]]:
            if e0 > k0 and s0 < k1:
                for axx in axes:
                    axx.axvspan(ex["index"][max(s0, k0)], ex["index"][min(e0, k1) - 1], color="#C44E52", alpha=0.12, lw=0)
        for k, det in enumerate(("W1", "W2", "W3")):
            st = m7.episode_starts(m7.alarm(sc[ex["node"]][det], thr[det]["threshold"]))
            st = st[(st >= k0) & (st < k1)]
            ax.plot(ex["index"][st], np.full(len(st), 0.04 + 0.06 * k), "v", color=colors[det], ms=6,
                    transform=ax.get_xaxis_transform())
        ax.set_ylabel("%")
        ax.legend(fontsize=7, loc="upper left")
        ax.set_title(f"{ex['node']} (TEST_IN, {PROV_SIM}); shaded = dangerous state (true θ60 ≥ θ_crit); "
                     "triangles = alarm episode starts W1/W2/W3", fontsize=8)
        axes[1].plot(tt, ex["theta"][k0:k1, 2], color="0.3", lw=0.9, label="true θ60 (not observed)")
        axes[1].axhline(ex["params"]["theta_crit"], color="#C44E52", lw=0.8, ls="--", label="θ_crit")
        if ex["failed"] and ex["n"] <= k1:
            for axx in axes:
                axx.axvline(ex["index"][-1] + tb.GRID, color="r", lw=1)
        axes[1].set_ylabel("%")
        axes[1].legend(fontsize=7, loc="upper left")
        fig.tight_layout()
        for ext in ("png", "pdf"):
            fig.savefig(os.path.join(OUT, f"{P}fig_example.{ext}"), dpi=200)
        plt.close(fig)

    # 2. paired lead differences W2 - W1 on events both detected
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.2), sharey=True)
    for ax, grp in zip(axes, TEST_GROUPS):
        d = paired(ev_by[(grp, "W2")], ev_by[(grp, "W1")])
        ax.hist(d, bins=np.arange(-30.5, 31, 1), color=colors["W2"])
        ax.axvline(0, color="k", lw=0.8)
        ax.axvline(LEAD_MIN, color="k", lw=0.8, ls=":")
        if len(d):
            ax.axvline(np.median(d), color="#C44E52", lw=1.2, label=f"median {np.median(d):.1f} h (n = {len(d)})")
            ax.legend(fontsize=7)
        ax.set_title(f"{grp} ({PROV_SIM})", fontsize=9)
        ax.set_xlabel("lead W2 − lead W1 (h)")
    axes[0].set_ylabel("events")
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(OUT, f"{P}fig_paired_lead.{ext}"), dpi=200)
    plt.close(fig)


# ----------------------------------------------------------------------------- main
def group_counts(sims, ev):
    out = {}
    for g, _, _ in m7.GROUPS[1:]:
        ss = [s for s in sims if s["group"] == g]
        evs = [e for s in ss for e in ev[s["node"]]]
        out[g] = {"nodes": len(ss), "failed": int(sum(s["failed"] for s in ss)),
                  "events": sum(1 for e in evs if not e[2]), "excluded": sum(1 for e in evs if e[2])}
    return out


def main(stage, out=None):
    global OUT
    if out:
        OUT = out  # devfull only
    t_start = time.time()
    gates = []
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV)
    log(f"m12_8 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; "
        f"m12_7 SIM_ROUND {m7.SIM_ROUND}")
    m7.forecast_eval = forbidden  # G4: no evaluation on the Pukrongta TEST half (D2)
    checks = logic_checks()
    log(f"logic checks: {checks}")
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    if not sha_ok:
        raise SystemExit("G1 FAIL")
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)  # TRAIN half only (m12_7 D6)
    del real
    with open(M7_SIM_CHECK, encoding="utf-8") as f:
        nr_ok = json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"]
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if sha_ok and nr_ok else "FAIL",
                  "observed": {"sha256": obs, "noise_ranges_equal_m12_7": nr_ok}})
    log(f"G1 {gates[0]['status']}; noise ranges equal m12_7: {nr_ok}")

    sets = DEV_SETS if stage in ("dev", "devfull") else NODE_SETS
    t0 = time.time()
    sims = generate(sets, nr)
    log(f"generated {len(sims)} virtual nodes (seed bases {sets}) in {time.time() - t0:.0f} s")
    ev = {s["node"]: danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in sims if s["group"] != "TRAIN"}
    counts = group_counts(sims, ev)
    log(f"events per group (true theta60, before any warning evaluation): {json.dumps(counts)}")
    if stage == "dev":
        rows = [{"node_id": s["node"], "group": s["group"], "failed": s["failed"], "n_bins": s["n"],
                 "theta_crit": round(s["params"]["theta_crit"], 1), "events": [e[:2] for e in ev[s["node"]]]}
                for s in sims if s["group"] != "TRAIN"]
        print(pd.DataFrame(rows).to_string())
        return

    os.makedirs(OUT, exist_ok=True)
    sims2 = generate(sets, nr)
    g2_same = all(m7.same_sim(a, b) for a, b in zip(sims, sims2))
    del sims2
    write_csv(m7.sim_params_table(sims), "sim_params.csv")
    g2_train, bad = train_matches_m12_7(os.path.join(OUT, P + "sim_params.csv"))
    gates.append({"gate_id": "G2_SIM_REPRODUCIBLE", "status": "PASS" if g2_same and g2_train else "FAIL",
                  "observed": {"generated_twice_equal": g2_same, "n_nodes": len(sims),
                               "train_rows_equal_m12_7_sim_params": g2_train, "differing_columns": bad}})
    log(f"G2 {gates[-1]['status']}; twice equal {g2_same}; TRAIN rows equal m12_7 {g2_train} {bad}")

    # ---- H(S1, 6 h), refit as in m12_7 (G4: TRAIN virtual nodes only)
    s1 = [s for s in sims if s["group"] == "TRAIN"]
    s1_ok = all(s["seed_base"] == 3000 and s["i"] < 24 for s in s1) and len(s1) == 24
    models, n_pairs = m7.fit_models([m7.pairs(s, H6, np.ones(s["n"], dtype=bool))[:2] for s in s1])
    model60 = models[2]
    log(f"models fitted (G4 checkpoint): S1 h={H6} n_pairs {n_pairs} (m12_7: {M7_S1_PAIRS_6H}); "
        f"nodes {sorted(s['node'] for s in s1)}")

    # ---- thresholds on VAL (written before TEST)
    val = [s for s in sims if s["group"] == "VAL"]
    sc, aux = {}, {}
    for s in val:
        sc[s["node"]], aux[s["node"]] = rel_scores(s, model60)
    thr, sweep = select_thresholds(val, sc, ev)
    write_csv(sweep, "threshold_sweep_val.csv")
    write_text(os.path.join(OUT, P + "warning_thresholds.json"),
               json.dumps({"selected_on": "VAL virtual nodes " + str([s["node"] for s in val]),
                           "rule": "plan section 5: s.t. FA <= 0.5/30 d and FA time <= 5 % (W3: FA only, D9); max "
                                   "detection rate, then max median lead, then lower FA/30 d, then higher threshold",
                           "fa_max_per_30d": FA_MAX, "fa_time_max": FA_TIME_MAX, "provenance": PROV_SIM,
                           "thresholds": thr}, indent=2, default=float) + "\n")
    log(f"thresholds written (G4 checkpoint): {json.dumps({d: [v['threshold'], v['no_feasible']] for d, v in thr.items()})}")

    # ---- TEST, 0 % extra loss (Q2')
    test = [s for s in sims if s["group"] in TEST_GROUPS]
    log("TEST warning evaluation starts")
    for s in test:
        sc[s["node"]], aux[s["node"]] = rel_scores(s, model60)
    ev_by, agg, ev_rows, node_rows, w3_by = {}, {}, [], [], {}
    for grp in TEST_GROUPS:
        nodes = [s for s in test if s["group"] == grp]
        for det in REL:
            er, nrows = run_rel(nodes, sc, ev, det, thr[det]["threshold"])
            ev_by[(grp, det)], agg[(grp, det)] = er, aggregate_rel(er, nrows)
            extra = {"detector": det, "threshold": thr[det]["threshold"], "provenance": PROV_SIM, "train_source": ts(det)}
            ev_rows += [{**r, **extra} for r in er]
            node_rows += [{**r, **extra, "target": "danger_state", "n_jumps": aux[r["node_id"]]["n_jumps"]} for r in nrows]
        w3 = m7.run_detector(nodes, sc, "W3", thr["W3"]["threshold"])
        agg[(grp, "W3")] = m7.aggregate(w3)
        w3_by.update({r["node_id"]: r for r in w3})
        node_rows += [{**r, "detector": "W3", "threshold": thr["W3"]["threshold"], "provenance": PROV_SIM,
                       "train_source": "-", "target": "failure_m12_7"} for r in w3]
    write_csv(pd.DataFrame(ev_rows), "warning_events.csv")
    write_csv(pd.DataFrame(node_rows), "warning_nodes.csv")
    q2p = q2p_verdict(ev_by, agg)
    log(f"TEST evaluation written; Q2': {json.dumps({k: v['verdict'] for k, v in q2p.items()})}")

    # ---- packet loss 20 % (descriptive, VAL thresholds reused)
    loss_rows = [{"loss_mean": 0.0, "seed": "-", "group": grp, "detector": det, "threshold": thr[det]["threshold"],
                  **agg[(grp, det)], "extra_loss_observed": 0.0, "provenance": PROV_SIM, "train_source": ts(det)}
                 for grp in TEST_GROUPS for det in DETECTORS]
    for seed in m7.SEEDS:
        lossy = [lossy_node(s, seed) for s in test]
        sc_l = {lo["node"]: rel_scores(lo, model60)[0] for lo in lossy}
        obs_loss = float(np.mean([lo["extra_loss"] for lo in lossy]))
        for grp in TEST_GROUPS:
            nodes = [lo for lo in lossy if lo["group"] == grp]
            for det in DETECTORS:
                ag = (m7.aggregate(m7.run_detector(nodes, sc_l, det, thr[det]["threshold"])) if det == "W3"
                      else aggregate_rel(*run_rel(nodes, sc_l, ev, det, thr[det]["threshold"])))
                loss_rows.append({"loss_mean": 0.2, "seed": seed, "group": grp, "detector": det,
                                  "threshold": thr[det]["threshold"], **ag, "extra_loss_observed": obs_loss,
                                  "provenance": PROV_SIM, "train_source": ts(det)})
        log(f"packet-loss overlay seed {seed}: observed extra loss {obs_loss:.3f}")
    ldf = pd.DataFrame(loss_rows)
    write_csv(ldf, "warning_loss.csv")

    # ---- Q3, events, summary, node series
    fdf = failure_descriptive(test, ev, ev_by, w3_by)
    write_csv(fdf, "failure_descriptive.csv")
    erows = []
    for s in val + test:
        for k, (t_c, t_e, excl) in enumerate(ev[s["node"]]):
            erows.append({"node_id": s["node"], "group": s["group"], "seed": s["seed"], "index": s["i"],
                          "failed": s["failed"], "n_bins": s["n"], "theta_crit": s["params"]["theta_crit"],
                          "event_no": k, "t_c": t_c, "t_e": t_e, "t_c_utc": str(s["index"][t_c]),
                          "duration_h": (t_e - t_c) / 6, "excluded": excl, "provenance": PROV_SIM, "train_source": "-"})
    write_csv(pd.DataFrame(erows), "events.csv")
    summ = []
    cols = ["detection_rate", "lead_h_median", "lead_h_p25", "fa_per_30d", "fa_time_frac"]
    for (loss, grp, det), x in ldf.groupby(["loss_mean", "group", "detector"], sort=False):
        row = {"part": "Q2prime_warning", "group": grp, "detector": det, "loss_mean": loss,
               "target": "failure_m12_7" if det == "W3" else "danger_state", "threshold": x["threshold"].iloc[0],
               "n_runs": len(x), "n_events": x["n_events"].iloc[0] if det != "W3" else np.nan,
               "n_failed": x["n_failed"].iloc[0] if det == "W3" else np.nan, "train_source": ts(det),
               "provenance": PROV_SIM}
        for c in cols:
            if c in x:
                row[c + "_mean"] = float(x[c].mean())
                row[c + "_sd"] = float(x[c].std()) if len(x) > 1 else np.nan
        summ.append(row)
    for k, v in q2p.items():
        for grp, g in v["groups"].items():
            summ.append({"part": "Q2prime_paired", "group": grp, "detector": k, "n_paired": g["n_paired"],
                         "median_diff_h": g["median_diff_h"], "ci95_lo_h": g["ci95_h"][0], "ci95_hi_h": g["ci95_h"][1],
                         "verdict": v["verdict"], "train_source": "S1" if k.startswith("W2_") else "-",
                         "provenance": PROV_SIM})
    write_csv(pd.DataFrame(summ), "warning_summary.csv")
    frames = []
    for s in val + test:
        a = aux[s["node"]]
        f = pd.DataFrame({"node_id": s["node"], "group": s["group"], "seed": s["seed"], "ts": s["index"]})
        for j, d in enumerate(m7.SOIL):
            f[d] = s["X"][:, j]
            f["label_" + d] = s["labs"][:, j]
        f["theta_true_Soil60cm"], f["x_tilde_Soil60cm"], f["baseline"], f["delta_hat_6h"] = (
            s["theta"][:, 2], a["xt"], a["b"], a["dhat"])
        f["tilt"], f["D_mm"], f["provenance"] = s["tilt"], s["D"], PROV_SIM
        frames.append(f)
    pd.concat(frames, ignore_index=True).to_parquet(os.path.join(OUT, P + "sim_nodes.parquet"), index=False)
    figures(test, ev, sc, aux, thr, ev_by)
    log("figures written")

    # ---- gates G3-G6
    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    gates.append({"gate_id": "G3_PYTEST_AND_SMOKE", "status": "PASS" if py.returncode == 0 and sm.returncode == 0 else "FAIL",
                  "observed": f"pytest exit {py.returncode} ({py.stdout.strip().splitlines()[-1] if py.stdout.strip() else ''}); "
                              f"smoke exit {sm.returncode}"})
    lines = [l.split(" ", 1)[1] for l in LOG]
    i_fit = next(i for i, l in enumerate(lines) if l.startswith("models fitted (G4 checkpoint)"))
    i_thr = next(i for i, l in enumerate(lines) if l.startswith("thresholds written (G4 checkpoint)"))
    i_test = next(i for i, l in enumerate(lines) if l.startswith("TEST warning evaluation starts"))
    new_seeds = sorted(s["seed"] for s in sims if s["group"] != "TRAIN")
    seeds_ok = not (set(new_seeds) & M7_SEEDS)
    g4 = s1_ok and n_pairs == M7_S1_PAIRS_6H and i_fit < i_thr < i_test and seeds_ok
    gates.append({"gate_id": "G4_NO_LEAKAGE", "status": "PASS" if g4 else "FAIL",
                  "observed": {"H_fit_nodes": sorted(s["node"] for s in s1), "H_fit_train_only": s1_ok,
                               "n_pairs": n_pairs, "n_pairs_m12_7": M7_S1_PAIRS_6H,
                               "log_order": {"fit": i_fit, "thresholds": i_thr, "test": i_test},
                               "pukrongta_test_evaluation": "m7.forecast_eval replaced by a guard that raises; not called",
                               "val_test_seeds_disjoint_from_m12_7": seeds_ok, "val_test_seeds": new_seeds}})
    changed = set(git("diff", "--name-only", BASE).splitlines()) | set(git("ls-files", "--others", "--exclude-standard").splitlines())
    unexpected = sorted(p_ for p_ in changed if p_ and "m12_8" not in p_)
    m12_7_touched = sorted(p_ for p_ in changed if "m12_7" in p_)
    th = subprocess.run(["git", "diff", "--quiet", BASE, "--", "src/iot/quality/thresholds.py"]).returncode != 0
    gates.append({"gate_id": "G5_ONLY_NEW_M12_8_FILES",
                  "status": "PASS" if not unexpected and not m12_7_touched and not th else "FAIL",
                  "observed": {"base": BASE, "unexpected": unexpected, "m12_7_touched": m12_7_touched,
                               "thresholds_py_changed": th}})
    prov_bad = []
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f))
            if "provenance" not in d.columns or "train_source" not in d.columns:
                prov_bad.append(f"{f}: missing column")
            elif set(d["provenance"].dropna()) != {PROV_SIM} or d["provenance"].isna().any():
                prov_bad.append(f"{f}: {set(d['provenance'])}")
    pq = pd.read_parquet(os.path.join(OUT, P + "sim_nodes.parquet"), columns=["provenance"])
    if set(pq["provenance"]) != {PROV_SIM}:
        prov_bad.append("sim_nodes.parquet")
    gates.append({"gate_id": "G6_PROVENANCE", "status": "PASS" if not prov_bad else "FAIL", "observed": prov_bad or "ok"})
    overall = "PASS" if all(x["status"] == "PASS" for x in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_8", "overall_status": overall, "plan_commit": plan_commit,
                           "deviations_commit": dev_commit, "gates": gates, "events_per_group": counts,
                           "thresholds": {d: v["threshold"] for d, v in thr.items()},
                           "verdict_Q2prime": q2p}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "pyarrow", "matplotlib")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "m12_7_sim_round": m7.SIM_ROUND, "node_sets": sets, "groups": m7.GROUPS, "noise_ranges": nr,
           "H": {"source": "S1", "h_bins": H6, "depth": "Soil60cm", "hgb": m7.HGB, "feature_names": m7.FEATURE_NAMES},
           "jump_J": J, "baseline": {"lag_bins": BASE_LAG, "len_bins": BASE_LEN, "min_valid": BASE_MIN},
           "event": {"merge_gap_bins": MERGE_GAP, "min_t_c_bins": MIN_TC}, "detection_window_bins": [-PRE, POST],
           "fa_pad_bins": FA_PAD, "episode_gap_bins": m7.EP_GAP, "tilt_lag_bins": m7.TILT_LAG,
           "rho_grid": [1, 40, 1], "tau_grid": [0.05, 5.0, 0.05], "fa_max_per_30d": FA_MAX, "fa_time_max": FA_TIME_MAX,
           "q2prime": {"lead_min_h": LEAD_MIN, "fa_tol_per_30d": FA_TOL, "fa_time_tol": FA_TIME_TOL,
                       "min_paired": MIN_PAIRED, "n_boot": N_BOOT, "boot_seed": BOOT_SEED},
           "loss_ge": m7.LOSS_GE, "loss_seeds": m7.SEEDS, "logic_checks": checks, "provenance": PROV_SIM}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2, default=str) + "\n")
    log(f"m12_8 done: {overall}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
    if stage == "full":
        mirror()


def mirror():
    dst = "artifacts/results/m12_8"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(OUT)):
        if not f.endswith(".parquet"):
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "devfull", "full"], required=True)
    ap.add_argument("--out", default=None, help="output dir for --stage devfull (pipeline test on dev seeds)")
    a = ap.parse_args()
    if a.stage == "devfull" and not a.out:
        raise SystemExit("--stage devfull needs --out outside results/")
    main(a.stage, a.out if a.stage == "devfull" else None)
