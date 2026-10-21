"""m12_12: soil-moisture sensor saturation at 40-60 cm, alarm coverage of the danger state, and simple baselines, on
fresh GPM-driven virtual nodes.

Plan: artifacts/decisions/m12_12_plan.md; deviations: artifacts/decisions/m12_12_deviations.md.
The simulator (m10.make_node_vn via m11.make_node_11), the rain windows (m11.rain_windows), the forecasters
(m11.fit_all), the relative detectors and scoring (m8) and the Q2' rule for any pair (m11.compare) are imported unchanged
from run_m12_7/8/10/11. The input rain is HISTORICAL_REMOTE_SENSING (GPM IMERG V07, 2010-2023); virtual nodes, the
saturation overlay, events and alarms are SIMULATED_SENSOR. Noise ranges come from the TRAIN half of Pukrongta
(THIRD_PARTY_SENSOR) as in m12_7; nothing is evaluated on the Pukrongta TEST half.

Run from the repo root:
    python experiments/iot/m12/run_m12_12_saturation_coverage.py --stage dev      # dev seeds 9100+i, years 2017-2018
    python experiments/iot/m12/run_m12_12_saturation_coverage.py --stage devfull --out <scratch dir>
    python experiments/iot/m12/run_m12_12_saturation_coverage.py --stage full     # official run
Writes results/m12_12/. Experimental prototype; no operational claim. Every lead time, detection rate, coverage and
false alarm is measured on simulated scenarios only.
"""
import argparse
import io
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
from numpy.lib.stride_tricks import sliding_window_view

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_11_local_training as m11  # noqa: E402  (windows, nodes, forecasters, compare; unchanged)

m10, m7, m8, m9 = m11.m10, m11.m7, m11.m8, m11.m9  # m12_10, m12_7, m12_8, m12_9, unchanged
tb, racd = m7.tb, m7.racd
OUT = "results/m12_12"
P = "m12_12_"
PLAN = "artifacts/decisions/m12_12_plan.md"
DEV = "artifacts/decisions/m12_12_deviations.md"
BASE = "534f05f"  # plan header
M11_DIR = "artifacts/results/m12_11"
PROV_SIM, PROV_RS = m10.PROV_SIM, m10.PROV_RS
RS_GPM, RS_MARKOV = m10.RS_GPM, m10.RS_MARKOV
SITES = m10.SITES
YEARS, DEV_YEARS, SET_IDX = m11.YEARS, m11.DEV_YEARS, m11.SET_IDX
NODE_SETS = {"TRAIN_G": [3000], "VAL": [8300, 8400, 8500], "TEST_IN": [8300, 8400, 8500], "TEST_OUT": [8300, 8400, 8500]}
DEV_SETS = {"TRAIN_G": [3000], "VAL": [9100], "TEST_IN": [9100], "TEST_OUT": [9100]}
M11_TEST_SETS = {"TRAIN_G": [], "VAL": [], "TEST_IN": [8000, 8100, 8200], "TEST_OUT": [8000, 8100, 8200]}
USED_SEEDS = (set(range(3000, 3048)) | set(range(5000, 7048)) | set(range(8024, 8248)) | set(range(9000, 9048)))
PREFIX = "V12_"
TEST_GROUPS = m8.TEST_GROUPS
FA_MAX, FA_TIME_MAX = m8.FA_MAX, m8.FA_TIME_MAX
VARIANTS = ["S0", "S1", "S1w"]
EPS_MAX = {"S1": 5.0, "S1w": 10.0}  # saturation margin eps ~ U(0, EPS_MAX) at 40 and 60 cm (plan section 2)
SAT_SEED, A2_SEED = 30000, 31000
SAT_RUN = 3  # HS: X60 = 100 on >= 3 consecutive valid bins (30 min)
W2S_WIN, W2S_MIN = 18, 12  # W2s: OLS slope over (t - 18, t], >= 12 valid bins
R1_WIN = 36  # R1: rain in (t - 36, t]
A2_E = [0, 5, 10]
HANDLED = ["W1", "W2_G_HGB"]  # detectors run under HA, HM and HS (plan section 2)
HA_ONLY = ["W2_M_HGB", "W2b", "W2s", "R1", "W1L"]
KEYS = [(h, d) for d in HANDLED for h in ("HA", "HM", "HS")] + [("HA", d) for d in HA_ONLY]
DUR_CLASSES = [("lt24h", 0.0, 24.0), ("24_72h", 24.0, 72.0), ("gt72h", 72.0, np.inf)]  # [lo, hi] h; lt24h is d < 24
TOL = 1e-9  # rounding guard for the 0.10 / 0.05 detection-rate rules
PREEXISTING_UNTRACKED = m11.PREEXISTING_UNTRACKED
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


def key(v, h, d):
    return f"{v}|{h}|{d}"


def det_ts(det):
    return {"W2_G_HGB": "G", "W2_M_HGB": "M"}.get(det, "-")


def meta(v, h, d):
    """G6 columns of one detector row."""
    return {"sensor_variant": v, "handling": h, "detector": d, "train_source": det_ts(d), "provenance": PROV_SIM,
            "rain_source": RS_GPM}


def dur_class(h):
    return "lt24h" if h < 24 else ("24_72h" if h <= 72 else "gt72h")


# ----------------------------------------------------------------------------- nodes and sensor variants
def generate(sets, nr, wins, gpm, prefix):
    """m11.make_node_11 (unchanged) for every set; renamed {prefix}{seed} (plan section 1)."""
    out = []
    for st, (a, b) in SET_IDX.items():
        for sb in sets.get(st, []):
            for i in range(a, b):
                name = f"{prefix}{sb + i}"
                nd = m11.make_node_11(i, sb, nr, wins[name], gpm)
                nd["params"]["node_id"] = name
                nd["node"] = name
                out.append(nd)
    return out


def eps_of(seed, v):
    """eps_40, eps_60 ~ U(0, EPS_MAX[v]) from rng(30000 + seed); S1w = 2 x S1 with the same draw (D-list)."""
    return np.random.default_rng(SAT_SEED + seed).uniform(0.0, EPS_MAX[v], 2)


def saturate(nd, v):
    """Plan section 2: X = 100 (AMBIGUOUS_100) at 40/60 cm where true theta_d >= theta_s,d - eps_d; NaN and zero bins
    and 20 cm unchanged; node rebuilt with m7.build_node, every other field kept."""
    if v == "S0":
        return nd
    eps = eps_of(nd["seed"], v)
    X, labs, p = nd["X"].copy(), nd["labs"].copy(), nd["params"]
    mask = np.zeros(X.shape, dtype=bool)
    for j, d, e in ((1, "40", eps[0]), (2, "60", eps[1])):
        with np.errstate(invalid="ignore"):
            mask[:, j] = (nd["theta"][:, j] >= p[f"theta_s_{d}"] - e) & ~np.isnan(X[:, j]) & (X[:, j] != 0)
    X[mask] = 100.0
    labs[mask] = "AMBIGUOUS_100"
    out = m7.build_node(nd["index"], X, labs, nd["raindrop"])
    out.update({k: val for k, val in nd.items() if k not in out})
    out.update(sat_mask=mask, eps=eps, variant=v)
    return out


def hm_node(nd):
    """HM: 100 at 40 and 60 cm is invalid (NaN) before compensate and the features of H."""
    X = nd["X"].copy()
    sub = X[:, 1:]
    sub[sub == 100] = np.nan
    return {**nd, "X": X}


# ----------------------------------------------------------------------------- new detectors
def dhat_s(xt):
    """W2s: 36 x OLS slope of x~ over valid bins in (t - 18, t]; NaN with < 12 valid bins (plan section 3)."""
    n = len(xt)
    W = sliding_window_view(np.r_[np.full(W2S_WIN - 1, np.nan), xt], W2S_WIN)
    ok = ~np.isnan(W)
    k = np.broadcast_to(np.arange(W2S_WIN, dtype=float), W.shape)
    kk, xx = np.where(ok, k, 0.0), np.where(ok, W, 0.0)
    c = ok.sum(axis=1).astype(float)
    sk, sx, skk, skx = kk.sum(1), xx.sum(1), (kk * kk).sum(1), (kk * xx).sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        slope = (c * skx - sk * sx) / (c * skk - sk * sk)
    out = np.where(c >= W2S_MIN, 36.0 * slope, np.nan)
    assert out.shape == (n,)
    return out


def r1_score(xt, b, raindrop):
    """R1: x~ - b where some valid bin in (t - 36, t] has raindrop > 0, otherwise a valid 'off' (-inf); NaN = hold."""
    wet = np.nan_to_num(raindrop, nan=0.0) > 0
    c = np.r_[0, np.cumsum(wet)]
    idx = np.arange(len(xt))
    recent = (c[idx + 1] - c[np.maximum(0, idx + 1 - R1_WIN)]) > 0
    s = xt - b
    return np.where(np.isnan(s), np.nan, np.where(recent, s, -np.inf))


def w1l_alarm(xt, b, rho):
    """W1L: on when x~ - b >= rho (b held at its value then); off when x~ - b_held < rho / 2; invalid bins hold."""
    out = np.zeros(len(xt), dtype=bool)
    on, hold, half = False, 0.0, rho / 2
    for t, (x, bb) in enumerate(zip(xt.tolist(), b.tolist())):
        if x == x:  # not NaN
            if on:
                if x - hold < half:
                    on = False
            elif bb == bb and x - bb >= rho:
                on, hold = True, bb
        out[t] = on
    return out


def sat_alarm(x60):
    """HS flag: X60 = 100 on >= 3 consecutive valid bins (R0-valid bins, gaps skipped); invalid bins hold (m12_7 D9)."""
    v = np.flatnonzero(~racd.layer0(x60))
    run, r = np.zeros(len(v), dtype=int), 0
    for k, is100 in enumerate((x60[v] == 100).tolist()):
        r = r + 1 if is100 else 0
        run[k] = r
    s = np.full(len(x60), np.nan)
    s[v] = (run >= SAT_RUN).astype(float)
    return m7.alarm(s, 0.5)


def a2_levels(nd):
    """A2(e): theta_crit + offset0_60 + u, u ~ U(-e, e) from rng(31000 + seed) (plan section 3)."""
    p = nd["params"]
    return {e: p["theta_crit"] + p["offset0_60"] + float(np.random.default_rng(A2_SEED + nd["seed"]).uniform(-e, e))
            for e in A2_E}


def node_aux(nd, models):
    """Scores of one node in one sensor variant: HA and HM through m8.rel_scores (unchanged, H = W2[G, HGB]);
    W2[M, HGB], W2s, R1, A2 on the HA x~ and b; the HS flag on the measured X60."""
    hg, hmod = models[("G", "HGB")], models[("M", "HGB")]
    out, w2b = {}, None
    for h, x in (("HA", nd), ("HM", hm_node(nd))):
        s, a = m8.rel_scores(x, hg)
        out[h] = {"W1": s["W1"], "W2_G_HGB": s["W2"], "xt": a["xt"], "b": a["b"], "n_jumps": a["n_jumps"]}
        out[f"W3_{h}"] = s["W3"]
        w2b = s["W2b"] if h == "HA" else w2b
    ha = out["HA"]
    xt, b = ha["xt"], ha["b"]
    ha["W2b"] = w2b
    ha["W2_M_HGB"] = xt + m8.delta_hat(nd, hmod) - b  # as W2 in m8.rel_scores
    ha["W2s"] = xt + dhat_s(xt) - b
    ha["R1"] = r1_score(xt, b, nd["raindrop"])
    for e, lev in a2_levels(nd).items():
        ha[f"A2_e{e}"] = xt - lev
    out["W3"] = out["W3_HA"]
    out["flag"] = sat_alarm(nd["X"][:, 2])
    return out


def alarm_of(ax, h, det, thr):
    if det == "W1L":
        return w1l_alarm(ax["HA"]["xt"], ax["HA"]["b"], thr)
    if h == "HS":
        return m7.alarm(ax["HA"][det], thr) | ax["flag"]
    return m7.alarm(ax[h][det], thr)


def run(nodes, AX, ev, v, h, det, thr, cover=False):
    """m8.run_rel with the alarm from alarm_of (equal to m8.run_rel for HA detectors; checked in G2); with cover,
    per-event coverage of [t_c, t_e) and the baseline rise b(t_e - 1) - b(t_c) (plan section 4)."""
    ev_rows, node_rows = [], []
    for nd in nodes:
        ax = AX[(nd["node"], v)]
        a = alarm_of(ax, h, det, thr)
        rows, nr_ = m8.score_events(a, ev[nd["node"]], nd["n"])
        base = {"node_id": nd["node"], "group": nd["group"], "seed": nd["seed"], "failed": nd["failed"]}
        if cover:
            b = ax["HM" if h == "HM" else "HA"]["b"]
            for r in rows:
                dh = (r["t_e"] - r["t_c"]) / 6
                r.update(duration_h=dh, duration_class=dur_class(dh), coverage=float(a[r["t_c"]:r["t_e"]].mean()),
                         baseline_rise=float(b[r["t_e"] - 1] - b[r["t_c"]]))
        ev_rows += [{**base, **r} for r in rows]
        node_rows.append({**base, "n_bins": nd["n"], **nr_})
    return ev_rows, node_rows


# ----------------------------------------------------------------------------- jump compensation audit
def jump_steps(x, ok):
    """The steps m8.compensate subtracts: (later valid bin p, previous valid bin q, step d)."""
    v = np.flatnonzero(ok)
    if len(v) < 2:
        return np.array([], int), np.array([], int), np.array([])
    d = np.diff(x[v])
    k = np.flatnonzero(np.abs(d) >= m8.J)
    return v[k + 1], v[k], d[k]


def reinstalls_60(p, n):
    """60 cm reinstalls in the series: [(t0, jump)] from params['reinstalls'] ('t0:j20/j40/j60', '0' = not moved)."""
    out = []
    for item in filter(None, p["reinstalls"].split(";")):
        t0, js = item.split(":")
        j60 = js.split("/")[2]
        if j60 != "0" and int(t0) < n:
            out.append((int(t0), float(j60)))
    return out


def jump_audit(test, NODES, ev):
    """Plan section 4: steps subtracted by compensate that match no 60 cm reinstall (q <= t0 <= p + 1, i.e. +-1 bin
    without a gap), overall and inside [t_c, t_e) of a danger run."""
    rows = []
    for s in test:
        runs = ev[s["node"]]
        for v in VARIANTS:
            nd = NODES[(s["node"], v)]
            for h, x in (("HA", nd["X"][:, 2]), ("HM", hm_node(nd)["X"][:, 2])):
                ok = ~racd.layer0(x)
                p_, q_, d_ = jump_steps(x, ok)
                assert len(p_) == m8.compensate(x, ok)[1]
                re = reinstalls_60(s["params"], s["n"])
                match = np.array([any(q <= t0 <= p + 1 for t0, _ in re) for p, q in zip(p_, q_)], dtype=bool)
                in_ev = np.array([any(a <= p < b for a, b, _ in runs) for p in p_], dtype=bool)
                at100 = np.array([x[p] == 100 or x[q] == 100 for p, q in zip(p_, q_)], dtype=bool)
                found = [any(q <= t0 <= p + 1 for p, q in zip(p_, q_)) for t0, _ in re]
                rows.append({"node_id": s["node"], "group": s["group"], "seed": s["seed"], "row_type": "node",
                             "n_steps": len(p_), "n_steps_up": int((d_ > 0).sum()), "n_steps_down": int((d_ < 0).sum()),
                             "n_matched_reinstall": int(match.sum()), "n_false": int((~match).sum()),
                             "n_false_at_100": int((~match & at100).sum()), "n_steps_in_event": int(in_ev.sum()),
                             "n_false_in_event": int((~match & in_ev).sum()), "n_reinstall_60": len(re),
                             "n_reinstall_60_ge_J": sum(abs(j) >= m8.J for _, j in re),
                             "n_reinstall_60_found": int(sum(found)), **meta(v, h, "compensate")})
    df = pd.DataFrame(rows)
    num = [c for c in df.columns if c.startswith("n_")]
    summ = (df.groupby(["group", "sensor_variant", "handling"], sort=False)[num].sum().reset_index()
            .assign(node_id="ALL", row_type="sum", seed=-1, detector="compensate", train_source="-",
                    provenance=PROV_SIM, rain_source=RS_GPM))
    return pd.concat([df, summ], ignore_index=True)


# ----------------------------------------------------------------------------- thresholds, evaluation, rules
def select_thresholds(val, AX, ev, variants):
    """m8 plan section 5 (m8.pick, m8.aggregate_rel unchanged) for every (variant, handling, detector); W3 on the S0
    tilt (identical in every variant, G2) with the m12_7 failure target, as m12_11."""
    sweep, chosen = [], {}
    for v in variants:
        for h, det in KEYS:
            cand = []
            for thr in m8.RHO_GRID:
                ag = m8.aggregate_rel(*run(val, AX, ev, v, h, det, thr))
                cand.append((float(thr), ag))
                sweep.append({"threshold": float(thr), "target": "danger_state", **ag, **meta(v, h, det)})
            best, nf = m8.pick(cand, lambda ag: ag["fa_per_30d"] <= FA_MAX and ag["fa_time_frac"] <= FA_TIME_MAX)
            chosen[key(v, h, det)] = {"threshold": best[0], "no_feasible": nf, "target": "danger_state", "val": best[1]}
    sc = {s["node"]: {"W3": AX[(s["node"], "S0")]["W3"]} for s in val}
    cand = []
    for thr in m8.TAU_GRID:
        ag = m7.aggregate(m7.run_detector(val, sc, "W3", thr))
        cand.append((float(thr), ag))
        sweep.append({"threshold": float(thr), "target": "failure_m12_7", **ag, **meta("-", "-", "W3")})
    best, nf = m8.pick(cand, lambda ag: ag["fa_per_30d"] <= FA_MAX)
    chosen["W3"] = {"threshold": best[0], "no_feasible": nf, "target": "failure_m12_7", "val": best[1]}
    return chosen, pd.DataFrame(sweep)


def evaluate(test, AX, ev, thr, variants):
    ev_by, agg, ev_rows, w3_by = {}, {}, [], {}
    specs = [(v, h, d, thr[key(v, h, d)]) for v in variants for h, d in KEYS]
    specs += [(v, "HA", f"A2_e{e}", 0.0) for v in variants for e in A2_E]  # A2: no threshold selection
    for grp in TEST_GROUPS:
        nodes = [s for s in test if s["group"] == grp]
        for v, h, d, t in specs:
            er, nrows = run(nodes, AX, ev, v, h, d, t, cover=True)
            k = key(v, h, d)
            ev_by[(grp, k)], agg[(grp, k)] = er, m8.aggregate_rel(er, nrows)
            ev_rows += [{**r, "key": k, "threshold": t, **meta(v, h, d)} for r in er]
        sc = {s["node"]: {"W3": AX[(s["node"], "S0")]["W3"]} for s in nodes}
        w3 = m7.run_detector(nodes, sc, "W3", thr["W3"])
        agg[(grp, "W3")] = m7.aggregate(w3)
        w3_by.update({r["node_id"]: r for r in w3})
    return ev_by, agg, ev_rows, w3_by


def comparisons(variants):
    """(a, b, question, role); plan section 5."""
    C = []
    for v in variants:
        C.append((key(v, "HA", "W2_G_HGB"), key(v, "HA", "W1"), "Q12a_W2_vs_W1", "verdict" if v != "S1w" else "descriptive"))
        C += [(key(v, h, "W2_G_HGB"), key(v, h, "W1"), "Q12a_W2_vs_W1", "descriptive") for h in ("HM", "HS")]
    C += [(key("S0", "HA", a), key("S0", "HA", b), "Q12c", "verdict")
          for a, b in (("W2s", "W1"), ("R1", "W1"), ("W2_G_HGB", "W2s"), ("W2_G_HGB", "R1"))]
    C += [(key("S0", "HA", a), key("S0", "HA", b), "descriptive", "descriptive")
          for a, b in (("W2b", "W1"), ("W1L", "W1"), ("W2_M_HGB", "W1"), ("W2_G_HGB", "W2b"))]
    C += [(key(v, "HA", a), key(v, "HA", "W1"), "Q12c_under_saturation", "descriptive")
          for v in variants if v != "S0" for a in ("W2s", "R1")]
    return C


def q12a(agg, verdicts, variants):
    """Plan section 5, Q12a (S1 verdict, S1w descriptive) and Q12a' (HM, HS vs HA under the saturated variant)."""
    out = {}
    v2 = {v: verdicts[(key(v, "HA", "W2_G_HGB"), key(v, "HA", "W1"), "Q12a_W2_vs_W1",
                       "verdict" if v != "S1w" else "descriptive")]["verdict"] for v in variants}
    for v in variants:
        if v == "S0":
            continue
        role = "verdict" if v == "S1" else "descriptive"
        for det in HANDLED:
            drop = {g: agg[(g, key("S0", "HA", det))]["detection_rate"] - agg[(g, key(v, "HA", det))]["detection_rate"]
                    for g in TEST_GROUPS}
            sens = any(d >= 0.10 - TOL for d in drop.values()) or v2["S0"] != v2[v]
            out[f"Q12a:{v}:{det}"] = {"role": role, "verdict": "SENSITIVE" if sens else "ROBUST", "_meta": (v, "HA", det),
                                      "detection_drop_S0_minus_S": drop, "q2p_W2_vs_W1_S0": v2["S0"],
                                      f"q2p_W2_vs_W1_{v}": v2[v]}
            for h in ("HM", "HS"):
                per = {}
                for g in TEST_GROUPS:
                    x, y = agg[(g, key(v, h, det))], agg[(g, key(v, "HA", det))]
                    det_ok = x["detection_rate"] >= y["detection_rate"] + 0.05 - TOL
                    fa_ok = x["fa_per_30d"] <= y["fa_per_30d"] + m8.FA_TOL
                    ft_ok = x["fa_time_frac"] <= y["fa_time_frac"] + m8.FA_TIME_TOL
                    per[g] = {"detection_diff": x["detection_rate"] - y["detection_rate"],
                              "fa_diff": x["fa_per_30d"] - y["fa_per_30d"], "fa_time_diff": x["fa_time_frac"] - y["fa_time_frac"],
                              "detection_ok": bool(det_ok), "fa_ok": bool(fa_ok), "fa_time_ok": bool(ft_ok),
                              "all_ok": bool(det_ok and fa_ok and ft_ok)}
                out[f"Q12a_prime:{v}:{det}:{h}_vs_HA"] = {
                    "role": role, "groups": per, "_meta": (v, h, det),
                    "verdict": "IMPROVES" if all(p_["all_ok"] for p_ in per.values()) else "NO_IMPROVEMENT"}
    return out


def coverage_rows(ev_by):
    rows = []
    for (grp, k), er in ev_by.items():
        v, h, d = k.split("|")
        er = [r for r in er if not r["excluded"]]
        for sub in ("all", "detected"):
            sel = [r for r in er if sub == "all" or r["detected"]]
            for dc in ["all"] + [c for c, _, _ in DUR_CLASSES]:
                x = [r for r in sel if dc == "all" or r["duration_class"] == dc]
                cov = np.array([r["coverage"] for r in x], dtype=float)
                rise = np.array([r["baseline_rise"] for r in x], dtype=float)
                rows.append({"group": grp, "subset": sub, "duration_class": dc, "n_events": len(x),
                             "coverage_median": float(np.median(cov)) if len(x) else np.nan,
                             "coverage_mean": float(np.mean(cov)) if len(x) else np.nan,
                             "baseline_rise_median": float(np.nanmedian(rise)) if np.isfinite(rise).any() else np.nan,
                             "duration_h_median": float(np.median([r["duration_h"] for r in x])) if len(x) else np.nan,
                             **meta(v, h, d)})
    return pd.DataFrame(rows)


def q12b(cov):
    """Plan section 5: under S0, W1 (HA) median coverage over all events < 0.5 and median coverage of > 72 h events
    below that of < 24 h events, on both TEST groups; NaN fails the condition."""
    c = cov[(cov["sensor_variant"] == "S0") & (cov["handling"] == "HA") & (cov["detector"] == "W1")
            & (cov["subset"] == "all")].set_index(["group", "duration_class"])["coverage_median"]
    per = {}
    for g in TEST_GROUPS:
        a, lo, hi = c[(g, "all")], c[(g, "lt24h")], c[(g, "gt72h")]
        per[g] = {"median_all": a, "median_lt24h": lo, "median_gt72h": hi, "all_lt_0.5": bool(a < 0.5),
                  "gt72h_lt_lt24h": bool(hi < lo), "ok": bool(a < 0.5 and hi < lo)}
    return {"role": "verdict", "groups": per, "_meta": ("S0", "HA", "W1"),
            "verdict": "SUPPORTED" if all(p_["ok"] for p_ in per.values()) else "NOT_SUPPORTED"}


def q12c(verdicts):
    """Plan section 5 table for Q12c (under S0)."""
    w2s = verdicts[(key("S0", "HA", "W2s"), key("S0", "HA", "W1"), "Q12c", "verdict")]["verdict"]
    r1 = verdicts[(key("S0", "HA", "R1"), key("S0", "HA", "W1"), "Q12c", "verdict")]["verdict"]
    w2g = verdicts[(key("S0", "HA", "W2_G_HGB"), key("S0", "HA", "W1"), "Q12a_W2_vs_W1", "verdict")]["verdict"]
    if "NOT_EVALUABLE" in (w2s, r1):
        lab = "NOT_EVALUABLE"
    elif w2s != "EARLIER" and r1 != "EARLIER":
        lab = "BASELINES_NOT_EARLIER"
    elif w2g != "EARLIER":
        lab = "SIMPLE_RULE_EARLIER_ML_NOT"
    else:
        lab = "SIMPLE_RULE_AND_ML_EARLIER"  # not in the plan table; reported as is
    return {"role": "verdict", "verdict": lab, "W2s_vs_W1": w2s, "R1_vs_W1": r1, "W2_G_HGB_vs_W1": w2g,
            "_meta": ("S0", "HA", "W2s,R1,W2_G_HGB_vs_W1")}


def summary_rows(agg, verdicts, ev_rows, rules):
    rows = []
    for (grp, k), a in agg.items():
        v, h, d = k.split("|") if k != "W3" else ("-", "-", "W3")
        flag = (a["fa_per_30d"] > FA_MAX or a.get("fa_time_frac", 0.0) > FA_TIME_MAX) if d != "W3" else None
        rows.append({"part": "warning", "group": grp, "key": k, **a, "fa_constraint_exceeded": flag, **meta(v, h, d)})
    df = pd.DataFrame(ev_rows)
    dk = df.assign(detector=df["key"])
    for (a, b, q, role), vd in verdicts.items():
        va, ha, da = a.split("|")
        for grp, g in vd["groups"].items():
            j = m9.paired_frame(dk, grp, a, b)
            ci = list(m9.cluster_boot(j)) if len(j) else [None, None]
            d = j["diff"].to_numpy() if len(j) else np.array([])
            rows.append({"part": "paired", "question": q, "role": role, "group": grp, "key": f"{a}_vs_{b}",
                         "n_paired": g["n_paired"], "n_paired_nodes": int(j["node_id"].nunique()) if len(j) else 0,
                         "median_diff_h": g["median_diff_h"], "ci95_event_lo_h": g["ci95_h"][0],
                         "ci95_event_hi_h": g["ci95_h"][1], "ci95_node_lo_h": ci[0], "ci95_node_hi_h": ci[1],
                         "n_a_earlier": int((d > 0).sum()), "n_equal": int((d == 0).sum()), "n_a_later": int((d < 0).sum()),
                         "lead_ok": g.get("lead_ok"), "detection_ok": g.get("detection_ok"), "fa_ok": g.get("fa_ok"),
                         "all_ok": g.get("all_ok"), "verdict": vd["verdict"],
                         **meta(va, ha, f"{da}_vs_{b.split('|')[2]}"), "train_source": det_ts(da),
                         "train_source_b": det_ts(b.split("|")[2])})
    for name, r in rules.items():
        v, h, d = r["_meta"]
        detail = {k: v_ for k, v_ in r.items() if k not in ("role", "verdict", "_meta")}
        rows.append({"part": "rule", "question": name.split(":")[0], "role": r["role"], "group": "BOTH", "key": name,
                     "verdict": r["verdict"], "rule_detail": json.dumps(detail, default=float), **meta(v, h, d)})
    return rows


# ----------------------------------------------------------------------------- G2 helpers
def same_node_except_sat(s0, s1):
    """G2: S1 changes X only at 40/60 cm in the overlay cells (which read 100, AMBIGUOUS_100); everything else equal."""
    diff = ~((s0["X"] == s1["X"]) | (np.isnan(s0["X"]) & np.isnan(s1["X"])))
    lab_diff = s0["labs"] != s1["labs"]
    ok = (not diff[:, 0].any() and not (diff & ~s1["sat_mask"]).any() and not (lab_diff & ~s1["sat_mask"]).any()
          and bool((s1["X"][s1["sat_mask"]] == 100).all()) and bool((s1["labs"][s1["sat_mask"]] == "AMBIGUOUS_100").all()))
    for k in ("tilt", "theta", "D", "raindrop", "temp", "rh", "rain_input", "rbin", "since"):
        ok &= np.array_equal(s0[k], s1[k], equal_nan=True)
    ok &= s0["params"] == s1["params"] and s0["n"] == s1["n"] and s0["t_f"] == s1["t_f"] and s0["failed"] == s1["failed"]
    return bool(ok), int(diff.sum())


def reproduce_m12_11(nr, gpm, models):
    """G2: S0 on the m12_11 TEST nodes with the m12_11 thresholds gives m12_11_warning_events.csv (W1, W2[G, HGB], W2b)
    and the W3 rows of m12_11_warning_nodes.csv; m11.forecast_mae gives m12_11_forecast_mae.csv."""
    wdf = m11.rain_windows(M11_TEST_SETS, YEARS, m11.PREFIX)
    wins = {r["node_id"]: r for r in wdf.to_dict("records")}
    nodes = generate(M11_TEST_SETS, nr, wins, gpm, m11.PREFIX)
    ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in nodes}
    AX = {(s["node"], "S0"): node_aux(s, models) for s in nodes}
    with open(os.path.join(M11_DIR, "m12_11_thresholds.json"), encoding="utf-8") as f:
        thr11 = {d: v["threshold"] for d, v in json.load(f)["thresholds"].items()}
    old = pd.read_csv(os.path.join(M11_DIR, "m12_11_warning_events.csv"), float_precision="round_trip")
    cols = ["node_id", "group", "seed", "failed", "t_c", "t_e", "excluded", "detected", "lead_h", "episode_start",
            "detector", "threshold"]
    res = {}
    for det in ("W1", "W2_G_HGB", "W2b"):
        rows = []
        for grp in TEST_GROUPS:
            er, _ = run([s for s in nodes if s["group"] == grp], AX, ev, "S0", "HA", det, thr11[det])
            rows += [{**r, "detector": det, "threshold": thr11[det]} for r in er]
        new = pd.DataFrame(rows)[cols].reset_index(drop=True)
        o = old[old["detector"] == det][cols].reset_index(drop=True)
        res[f"warning_events_{det}_equal"] = bool(len(new) == len(o) and all(m11.col_equal(new[c], o[c]) for c in cols))
    oldn = pd.read_csv(os.path.join(M11_DIR, "m12_11_warning_nodes.csv"), float_precision="round_trip")
    oldn = oldn[oldn["detector"] == "W3"].reset_index(drop=True)
    w3 = []
    for grp in TEST_GROUPS:
        ns = [s for s in nodes if s["group"] == grp]
        w3 += m7.run_detector(ns, {s["node"]: {"W3": AX[(s["node"], "S0")]["W3"]} for s in ns}, "W3", thr11["W3"])
    w3 = pd.DataFrame(w3)
    c3 = ["node_id", "group", "failed", "n_bins", "detected", "lead_h", "n_fa", "days"]
    res["warning_nodes_W3_equal"] = bool(len(w3) == len(oldn) and all(m11.col_equal(w3[c], oldn[c]) for c in c3))
    buf = io.StringIO()
    m11.forecast_mae(nodes, models).to_csv(buf, index=False, lineterminator="\n")
    buf.seek(0)
    new = pd.read_csv(buf, float_precision="round_trip", keep_default_na=False, na_values=[""])
    o = pd.read_csv(os.path.join(M11_DIR, "m12_11_forecast_mae.csv"), float_precision="round_trip",
                    keep_default_na=False, na_values=[""])
    same = list(new.columns) == list(o.columns) and len(new) == len(o)
    rf = (new["model"] == "RF").to_numpy() if same else None
    res["forecast_mae_equal_except_rf"] = bool(same and all(m11.col_equal(new.loc[~rf, c], o.loc[~rf, c]) for c in o.columns))
    # RF (n_jobs=-1) sums tree predictions in thread order, so its last bits may change between runs (D-list)
    res["forecast_mae_rf_max_abs_diff"] = float(np.max(np.abs(new.loc[rf, "mae"].to_numpy() - o.loc[rf, "mae"].to_numpy())))
    res["forecast_mae_rf_within_1e-12"] = bool(same and res["forecast_mae_rf_max_abs_diff"] <= 1e-12
                                               and all(m11.col_equal(new.loc[rf, c], o.loc[rf, c])
                                                       for c in o.columns if c != "mae"))
    res["n_nodes"] = len(nodes)
    return res


def logic_checks():
    """New logic on synthetic arrays: W2s slope vs np.polyfit, R1 rain window, W1L hold, HS run, jump audit."""
    rng = np.random.default_rng(0)
    x = np.cumsum(rng.normal(0, 1, 400)) + 50
    x[rng.random(400) < 0.25] = np.nan
    ds = dhat_s(x)
    for t in range(400):
        w = x[max(0, t - 17):t + 1]
        k = np.arange(max(0, t - 17), t + 1)[~np.isnan(w)]
        w = w[~np.isnan(w)]
        ref = 36 * np.polyfit(k, w, 1)[0] if len(w) >= W2S_MIN else np.nan
        assert (np.isnan(ref) and np.isnan(ds[t])) or abs(ref - ds[t]) < 1e-8, (t, ref, ds[t])
    rd = np.zeros(100)
    rd[10] = 7
    rd[11] = np.nan
    s = r1_score(np.full(100, 20.0), np.full(100, 5.0), rd)
    assert (s[10:46] == 15).all() and np.isneginf(s[:10]).all() and np.isneginf(s[46:]).all()
    xt = np.array([50, 50, 62, np.nan, 65, 65, 65, 56, 54, 54, 63], dtype=float)
    b = np.array([50, 50, 50, 50, 60, 60, 60, 60, 60, 52, 52], dtype=float)
    assert w1l_alarm(xt, b, 10.0).tolist() == [0, 0, 1, 1, 1, 1, 1, 1, 0, 0, 1]
    x60 = np.array([99, 100, 100, np.nan, 100, 100, 0, 100, 98, 100, 100, 100], dtype=float)
    assert sat_alarm(x60).tolist() == [0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 1]
    xj = np.r_[np.full(10, 40.0), np.full(10, 70.0), [82.0, 82.0], np.full(5, 70.0), [75.0]]
    ok = np.ones(len(xj), dtype=bool)
    ok[12:14] = False
    p_, q_, d_ = jump_steps(xj, ok)
    assert p_.tolist() == [10, 20, 22] and q_.tolist() == [9, 19, 21] and d_.tolist() == [30.0, 12.0, -12.0]
    assert reinstalls_60({"reinstalls": "900:0/+12.0/-3.5;100:+1.0/0/0;9000:0/0/+20.0"}, 8640) == [(900, -3.5)]
    return {"w2s_vs_polyfit": "ok", "r1_window": "ok", "w1l_hold": "ok", "hs_run": "ok", "jump_steps": "ok"}


# ----------------------------------------------------------------------------- figures
def figures(test, ev, NODES, AX, thr, cov):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "axes.labelsize": 7,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "pdf.fonttype": 42})
    W = 3.45

    def save(fig, name):
        fig.tight_layout(pad=0.5)
        for ext in ("pdf", "png"):
            fig.savefig(os.path.join(OUT, f"{P}{name}.{ext}"), dpi=200)
        plt.close(fig)

    # 1. lowest-name TEST_IN node whose first evaluable event has S1 saturation at 60 cm (rule, not hand-picked)
    ex = None
    for s in sorted((s for s in test if s["group"] == "TEST_IN"), key=lambda s: s["node"]):
        s1 = NODES[(s["node"], "S1")]
        e = next(((a, b) for a, b, x in ev[s["node"]] if not x and s1["sat_mask"][a:b, 2].any()), None)
        if e:
            ex = (s, s1, e)
            break
    if ex:
        s, s1, (t_c, t_e) = ex
        k0, k1 = max(0, t_c - 3 * 144), min(t_e + 2 * 144, s["n"])
        hh = (np.arange(k0, k1) - t_c) / 6
        fig, axes = plt.subplots(4, 1, figsize=(W, 5.0), sharex=True, gridspec_kw={"height_ratios": [1, 1, 1.2, 0.7]})
        p = s["params"]
        ax = axes[0]
        ax.plot(hh, s["theta"][k0:k1, 2], color="0.3", lw=0.9, label="θ60 thật")
        ax.axhline(p["theta_crit"], color="#C44E52", lw=0.7, ls="--", label="θ_crit")
        ax.axhline(p["theta_s_60"] - s1["eps"][1], color="#DD8452", lw=0.7, ls=":", label="θ_s − ε (S1)")
        ax.set_ylabel("%")
        ax.legend(frameon=False, loc="lower right", ncol=3)
        ax = axes[1]
        for nd_, c, lab in ((s, "k", "X60, S0"), (s1, "#DD8452", "X60, S1")):
            x = nd_["X"][k0:k1, 2]
            ax.plot(hh, np.where(racd.layer0(x), np.nan, x), color=c, lw=0.8, label=lab)
        ax.set_ylabel("% (ô R0 bỏ trống)")
        ax.legend(frameon=False, loc="lower right", ncol=2)
        ax = axes[2]
        for (v, h), (c, lab) in {("S0", "HA"): ("k", "S0"), ("S1", "HA"): ("#DD8452", "S1, HA"),
                                 ("S1", "HM"): ("#4C72B0", "S1, HM")}.items():
            a = AX[(s["node"], v)][h]
            ax.plot(hh, a["xt"][k0:k1], color=c, lw=0.8, label=f"x̃60 {lab}")
            ax.plot(hh, a["b"][k0:k1], color=c, lw=0.6, ls=":")
        ax.set_ylabel("% (chấm: nền b)")
        ax.legend(frameon=False, loc="lower right", ncol=3)
        ax = axes[3]
        strips = [("S0", "HA"), ("S1", "HA"), ("S1", "HM"), ("S1", "HS")]
        for r, (v, h) in enumerate(strips):
            a = alarm_of(AX[(s["node"], v)], h, "W1", thr[key(v, h, "W1")])[k0:k1]
            ax.fill_between(hh, r + 0.1, r + 0.9, where=a, color="#55A868", lw=0, step="post")
        ax.set_yticks(np.arange(len(strips)) + 0.5)
        ax.set_yticklabels([f"W1 {v} {h}" for v, h in strips])
        ax.set_ylim(0, len(strips))
        ax.set_xlabel("giờ tính từ t_c")
        for a_, b_, _x in ev[s["node"]]:
            if b_ > k0 and a_ < k1:
                for axx in axes:
                    axx.axvspan((max(a_, k0) - t_c) / 6, (min(b_, k1) - t_c) / 6, color="#C44E52", alpha=0.10, lw=0)
        axes[0].set_title(f"{s['node']} (TEST-in, mô phỏng); đỏ nhạt = nguy hiểm")
        save(fig, "fig_example_saturation")

    # 2. coverage of W1, W2[G, HGB], R1, W1L by event length (S0, HA)
    dets = [("W1", "k"), ("W2_G_HGB", "#55A868"), ("R1", "#4C72B0"), ("W1L", "#DD8452")]
    classes = [c for c, _, _ in DUR_CLASSES]
    fig, axes = plt.subplots(1, 2, figsize=(W, 1.9), sharey=True)
    for ax, grp in zip(axes, TEST_GROUPS):
        x = cov[(cov["group"] == grp) & (cov["sensor_variant"] == "S0") & (cov["handling"] == "HA")
                & (cov["subset"] == "all")]
        for k, (d, c) in enumerate(dets):
            y = x[x["detector"] == d].set_index("duration_class").reindex(classes)
            ax.bar(np.arange(3) + 0.2 * k - 0.3, y["coverage_median"].fillna(0), width=0.2, color=c,
                   label=d.replace("_G_HGB", "[G, HGB]"))
        n = x[x["detector"] == "W1"].set_index("duration_class").reindex(classes)["n_events"]
        ax.set_xticks(np.arange(3))
        ax.set_xticklabels([f"{lab}\n(n = {int(v)})" for lab, v in zip(["< 24 h", "24–72 h", "> 72 h"], n.fillna(0))])
        ax.set_title("TEST-in" if grp == "TEST_IN" else "TEST-out")
        ax.set_ylim(0, 1)
    axes[0].set_ylabel("độ phủ trung vị")
    axes[1].legend(frameon=False, loc="upper right")
    save(fig, "fig_coverage")


# ----------------------------------------------------------------------------- main
def main(stage, out=None):
    global OUT
    if out:
        OUT = out  # devfull only
    t_start = time.time()
    gates = []
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m12_12 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}")
    m7.forecast_eval = m8.forbidden  # G4: no evaluation on the Pukrongta TEST half
    dev = stage in ("dev", "devfull")
    checks = logic_checks()
    log(f"logic checks: {checks}")

    # ---- G1
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    gpm, gpm_obs, gpm_ok = m10.load_gpm()
    if stage == "dev":
        new_obs, new_ok = "not read (dev: 2017-2018 only)", True
    else:
        gnew, new_obs, new_ok = m11.load_gpm_new()
        gpm = {s: pd.concat([gnew[s], gpm[s]]).sort_index() for s in SITES}
        assert all(g.index.is_unique for g in gpm.values())
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)  # TRAIN half only (m12_7 D6)
    del real
    with open(m10.M7_SIM_CHECK, encoding="utf-8") as f:
        nr_ok = json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"]
    g1 = sha_ok and gpm_ok and new_ok and nr_ok
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if g1 else "FAIL",
                  "observed": {"pukrongta_sha256": obs, "gpm_2017_2023": gpm_obs, "gpm_2010_2016": new_obs,
                               "noise_ranges_equal_m12_7": nr_ok}})
    log(f"G1 {gates[0]['status']}; gpm 2017-2023 ok {gpm_ok}; gpm 2010-2016 ok {new_ok}; noise ranges equal m12_7 {nr_ok}")
    if not g1:
        raise SystemExit("G1 FAIL")

    sets = DEV_SETS if dev else NODE_SETS
    years = DEV_YEARS if dev else YEARS
    wdf = m11.rain_windows(sets, years, PREFIX)
    wins = {r["node_id"]: r for r in wdf.to_dict("records")}
    t0 = time.time()
    nodes = generate(sets, nr, wins, gpm, PREFIX)
    train_g = [s for s in nodes if s["set"] == "TRAIN_G"]
    val = [s for s in nodes if s["set"] == "VAL"]
    test = [s for s in nodes if s["set"] in TEST_GROUPS]
    ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in val + test}
    NODES = {(s["node"], v): saturate(s, v) for s in val + test for v in VARIANTS}
    counts = {st: {"nodes": len(ns), "failed": int(sum(s["failed"] for s in ns)),
                   "events": sum(1 for s in ns for e in ev.get(s["node"], []) if not e[2]),
                   "excluded": sum(1 for s in ns for e in ev.get(s["node"], []) if e[2])}
              for st, ns in (("TRAIN_G", train_g), ("VAL", val), ("TEST_IN", [s for s in test if s["group"] == "TEST_IN"]),
                             ("TEST_OUT", [s for s in test if s["group"] == "TEST_OUT"]))}
    log(f"generated {len(nodes)} nodes and {len(NODES)} sensor-variant nodes in {time.time() - t0:.0f} s; events per set "
        f"(true theta60, before any warning evaluation): {json.dumps(counts)}")

    # saturation table (plan section 8), no warning result
    srows = []
    for s in val + test:
        runs = np.zeros(s["n"], dtype=bool)
        for a, b, _x in ev[s["node"]]:
            runs[a:b] = True
        for v in VARIANTS:
            nd = NODES[(s["node"], v)]
            for j, d in ((1, "40"), (2, "60")):
                x = nd["X"][:, j]
                obs_ = ~np.isnan(x)
                srows.append({"node_id": s["node"], "set": s["set"], "group": s["group"], "seed": s["seed"], "depth_cm": int(d),
                              "eps": float(nd["eps"][j - 1]) if v != "S0" else np.nan,
                              "theta_s": s["params"][f"theta_s_{d}"], "theta_crit": s["params"]["theta_crit"],
                              "n_set_100": int(nd["sat_mask"][:, j].sum()) if v != "S0" else 0,
                              "n_obs": int(obs_.sum()), "n_100": int((x == 100).sum()),
                              "frac_100": float((x == 100).sum() / obs_.sum()) if obs_.any() else np.nan,
                              "frac_100_in_danger": float((x[runs & obs_] == 100).mean()) if (runs & obs_).any() else np.nan,
                              "row_type": "node", **meta(v, "-", "-")})
    sat = pd.DataFrame(srows)
    smed = (sat.groupby(["set", "sensor_variant", "depth_cm"], sort=False)[["frac_100", "frac_100_in_danger", "eps"]]
            .median().reset_index())
    log(f"saturation (median frac of bins = 100 by set, variant, depth): "
        f"{json.dumps(smed[['set', 'sensor_variant', 'depth_cm', 'frac_100']].round(4).values.tolist())}")
    if stage == "dev":
        print(pd.DataFrame([{"node_id": s["node"], "set": s["set"], "site": wins[s["node"]]["site"],
                             "year": wins[s["node"]]["year"], "failed": s["failed"], "n_bins": s["n"]} for s in nodes]).to_string())
        print(smed.to_string())
        return
    os.makedirs(OUT, exist_ok=True)

    # ---- forecasters (G4: TRAIN-M / TRAIN-G only)
    train_m = [m8.make_node(i, 3000, nr) for i in range(24)]
    fit_ok = (all(s["seed_base"] == 3000 and s["i"] < 24 for s in train_m + train_g)
              and len(train_m) == len(train_g) == 24)
    models, n_pairs = m11.fit_all(train_m, train_g)
    log(f"models fitted (G4 checkpoint): pairs {json.dumps(n_pairs)}; models {sorted(f'{s}_{m}' for s, m in models)}; "
        f"H = G_HGB, descriptive M_HGB")

    # ---- G2
    nodes2 = generate(sets, nr, wins, gpm, PREFIX)
    twice = all(m7.same_sim(a, b) and np.array_equal(a["rain_input"], b["rain_input"]) for a, b in zip(nodes, nodes2))
    sat_twice = all(np.array_equal(saturate(b, v)["X"], NODES[(b["node"], v)]["X"], equal_nan=True)
                    for b in nodes2 if b["set"] != "TRAIN_G" for v in VARIANTS)
    del nodes2
    sat_ok, n_changed = True, {}
    for s in val + test:
        for v in ("S1", "S1w"):
            ok_, nch = same_node_except_sat(s, NODES[(s["node"], v)])
            sat_ok &= ok_
            n_changed[v] = n_changed.get(v, 0) + nch
    n_set = {v: int(sat.loc[sat["sensor_variant"] == v, "n_set_100"].sum()) for v in ("S1", "S1w")}
    superset = all(not (NODES[(s["node"], "S1")]["sat_mask"] & ~NODES[(s["node"], "S1w")]["sat_mask"]).any()
                   for s in val + test)
    rep11 = reproduce_m12_11(nr, gpm, models)
    vn = m11.reproduce_vn5032(nr, gpm, models[("M", "HGB")])
    g2_obs = {"train_m_n_pairs": n_pairs["M"], "train_g_n_pairs": n_pairs["G"], "generated_twice_equal": twice,
              "saturation_twice_equal": sat_twice, "S1_S1w_change_only_overlay_cells": sat_ok,
              "n_cells_changed": n_changed, "n_cells_in_overlay": n_set, "S1_overlay_subset_of_S1w": superset,
              "m12_11_reproduction": rep11, "vn5032_m12_10": vn}
    log(f"G2 checks before thresholds: {json.dumps(g2_obs)}")

    # ---- scores and thresholds on VAL (written before TEST)
    AX = {}
    for s in val:
        for v in VARIANTS:
            AX[(s["node"], v)] = node_aux(NODES[(s["node"], v)], models)
    thr_full, sweep = select_thresholds(val, AX, ev, VARIANTS)
    write_csv(sweep, "threshold_sweep_val.csv")
    write_text(os.path.join(OUT, P + "thresholds.json"),
               json.dumps({"selected_on": "VAL virtual nodes " + str([s["node"] for s in val]),
                           "val_years": years["VAL"], "rule": "m12_8 plan section 5 (unchanged), per sensor variant "
                                                              "and handling (plan section 3); A2 has no threshold",
                           "fa_max_per_30d": FA_MAX, "fa_time_max": FA_TIME_MAX, "provenance": PROV_SIM,
                           "rain_source": RS_GPM, "thresholds": thr_full}, indent=2, default=float) + "\n")
    thr = {d: v["threshold"] for d, v in thr_full.items()}
    log(f"thresholds written (G4 checkpoint): {json.dumps({d: [v['threshold'], v['no_feasible']] for d, v in thr_full.items()})}")

    # ---- TEST
    log("TEST warning evaluation starts")
    for s in test:
        for v in VARIANTS:
            AX[(s["node"], v)] = node_aux(NODES[(s["node"], v)], models)
    w3_same = all(np.array_equal(AX[(s["node"], v)][f"W3_{h}"], AX[(s["node"], "S0")]["W3"], equal_nan=True)
                  for s in val + test for v in VARIANTS for h in ("HA", "HM"))
    ev_by, agg, ev_rows, w3_by = evaluate(test, AX, ev, thr, VARIANTS)
    verdicts = {c: m11.compare(ev_by, agg, c[0], c[1]) for c in comparisons(VARIANTS)}
    ev_df = pd.DataFrame(ev_rows)
    cov = coverage_rows(ev_by)
    rules = {**q12a(agg, verdicts, VARIANTS), "Q12b:S0:W1": q12b(cov), "Q12c:S0": q12c(verdicts)}
    log(f"TEST evaluation done; rules {json.dumps({k: v['verdict'] for k, v in rules.items()})}; Q2' "
        f"{json.dumps({f'{q}:{a}_vs_{b}': v['verdict'] for (a, b, q, _r), v in verdicts.items()})}")
    m8_dets = ("W1", "W2_M_HGB", "W2b")  # the names m11.compare_matches_m8 expects
    cmp_ok = m11.compare_matches_m8({(g, d): ev_by[(g, key("S0", "HA", d))] for g in TEST_GROUPS for d in m8_dets},
                                    {(g, d): agg[(g, key("S0", "HA", d))] for g in TEST_GROUPS for d in m8_dets})
    g2 = (n_pairs["M"] == m8.M7_S1_PAIRS_6H and n_pairs["G"] == 33937 and twice and sat_twice and sat_ok and superset
          and all(v for k, v in rep11.items() if k not in ("n_nodes", "forecast_mae_rf_max_abs_diff"))
          and vn["windows_equal_m12_10"]
          and vn["vn5032_params_equal"] and vn["vn5032_series_and_dhat_equal"] is not False and w3_same and cmp_ok)
    gates.append({"gate_id": "G2_REPRODUCE", "status": "PASS" if g2 else "FAIL",
                  "observed": {**g2_obs, "W3_identical_across_variants_and_handlings": w3_same,
                               "compare_rule_equals_m8_q2p_verdict": cmp_ok}})

    # ---- tables
    write_csv(ev_df, "warning_events.csv")
    write_csv(pd.DataFrame(summary_rows(agg, verdicts, ev_rows, rules)), "warning_summary.csv")
    write_csv(cov, "coverage.csv")
    ab = []
    for (grp, k), a in agg.items():
        if "|A2_e" in k or k.endswith("|HA|W1"):
            v, h, d = k.split("|")
            c = cov[(cov["group"] == grp) & (cov["sensor_variant"] == v) & (cov["handling"] == h) & (cov["detector"] == d)
                    & (cov["subset"] == "all") & (cov["duration_class"] == "all")]["coverage_median"].iloc[0]
            ab.append({"group": grp, "key": k, "e": int(d.split("_e")[1]) if "A2" in d else np.nan, **a,
                       "coverage_median": c,
                       "fa_constraint_exceeded": a["fa_per_30d"] > FA_MAX or a["fa_time_frac"] > FA_TIME_MAX,
                       **meta(v, h, d)})
    write_csv(pd.DataFrame(ab), "abs_oracle.csv")
    fd = []
    for v in VARIANTS:
        slots = [(h, "W2_G_HGB") for h in ("HA", "HM", "HS")] + [("HA", d) for d in HA_ONLY]
        for h, w2 in slots:
            view = {(g, "W1"): ev_by[(g, key(v, h, "W1"))] for g in TEST_GROUPS}
            view.update({(g, "W2"): ev_by[(g, key(v, h, w2))] for g in TEST_GROUPS})
            f_ = m8.failure_descriptive(test, ev, view, w3_by)
            if len(f_):
                f_ = f_.assign(w2_variant=w2, sensor_variant=v, handling=h, detector=f"W1,{w2}", train_source=det_ts(w2),
                               rain_source=RS_GPM, provenance=PROV_SIM)
            fd.append(f_)
    fd = pd.concat(fd, ignore_index=True)
    write_csv(fd, "failure_descriptive.csv")
    write_csv(jump_audit(test, NODES, ev), "jump_compensation.csv")
    sat_all = pd.concat([sat, smed.assign(node_id="ALL", row_type="median", group="-", seed=-1, depth_cm=smed["depth_cm"],
                                          handling="-", detector="-", train_source="-", provenance=PROV_SIM,
                                          rain_source=RS_GPM)], ignore_index=True)
    write_csv(sat_all, "saturation.csv")
    erows = []
    for s in val + test:
        for k, (t_c, t_e, excl) in enumerate(ev[s["node"]]):
            erows.append({"node_id": s["node"], "set": s["set"], "group": s["group"], "seed": s["seed"],
                          "site": wins[s["node"]]["site"], "year": wins[s["node"]]["year"], "failed": s["failed"],
                          "n_bins": s["n"], "theta_crit": s["params"]["theta_crit"], "event_no": k, "t_c": t_c, "t_e": t_e,
                          "duration_h": (t_e - t_c) / 6, "duration_class": dur_class((t_e - t_c) / 6), "excluded": excl,
                          **meta("-", "-", "-")})
    write_csv(pd.DataFrame(erows), "events.csv")
    spt = m7.sim_params_table(nodes)
    spt = spt.assign(set=[s["set"] for s in nodes], sensor_variant="-", handling="-", detector="-")
    for v in ("S1", "S1w"):
        for j, d in enumerate(("40", "60")):
            spt[f"eps_{d}_{v}"] = [float(eps_of(s["seed"], v)[j]) if s["set"] != "TRAIN_G" else np.nan for s in nodes]
    write_csv(spt, "sim_params.csv")
    figures(test, ev, NODES, AX, thr, cov)
    log("tables and figures written")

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
    new_seeds = sorted(s["seed"] for s in val + test)
    seeds_ok = dev or not (set(new_seeds) & USED_SEEDS)
    g4 = fit_ok and i_fit < i_thr < i_test and seeds_ok
    gates.append({"gate_id": "G4_NO_LEAKAGE", "status": "PASS" if g4 else "FAIL",
                  "observed": {"models_fit_on_train_m_train_g_only": fit_ok,
                               "log_order": {"fit": i_fit, "thresholds": i_thr, "test": i_test},
                               "val_test_seeds": [min(new_seeds), max(new_seeds)], "val_test_seeds_unused_before": seeds_ok,
                               "pukrongta_test_evaluation": "m7.forecast_eval replaced by a guard that raises; not called"}})
    changed = set(git("diff", "--name-only", BASE).splitlines()) | set(git("ls-files", "--others", "--exclude-standard").splitlines())
    unexpected = sorted(p_ for p_ in changed if p_ and "m12_12" not in p_ and p_ not in PREEXISTING_UNTRACKED)
    old_touched = sorted(p_ for p_ in changed if any(k in p_ for k in ("m12_7", "m12_8", "m12_9", "m12_10", "m12_11")))
    th = subprocess.run(["git", "diff", "--quiet", BASE, "--", "src/iot/quality/thresholds.py"]).returncode != 0
    gates.append({"gate_id": "G5_ONLY_NEW_M12_12_FILES", "status": "PASS" if not unexpected and not old_touched and not th else "FAIL",
                  "observed": {"base": BASE, "unexpected": unexpected, "m12_7_to_11_touched": old_touched,
                               "thresholds_py_changed": th, "preexisting_untracked_ignored": sorted(PREEXISTING_UNTRACKED)}})
    bad6 = []
    allowed = {"provenance": {PROV_SIM, PROV_RS}, "rain_source": {RS_GPM, RS_MARKOV}, "train_source": {"M", "G", "-"},
               "sensor_variant": set(VARIANTS) | {"-"}, "handling": {"HA", "HM", "HS", "-"}}
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f), keep_default_na=False, na_values=[""], low_memory=False)
            miss = sorted(set(allowed) - set(d.columns))
            if miss:
                bad6.append(f"{f}: missing {miss}")
                continue
            for c, ok_vals in allowed.items():
                if not set(d[c].astype(str)) <= ok_vals:
                    bad6.append(f"{f}: {c} {sorted(set(d[c].astype(str)) - ok_vals)}")
    gates.append({"gate_id": "G6_PROVENANCE", "status": "PASS" if not bad6 else "FAIL", "observed": bad6 or "ok"})
    overall = "PASS" if all(x["status"] == "PASS" for x in gates) else "FAIL"
    gates.sort(key=lambda x: x["gate_id"])
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_12", "overall_status": overall, "plan_commit": plan_commit,
                           "deviations_commit": dev_commit, "gates": gates, "events_per_set": counts, "thresholds": thr,
                           "no_feasible": {d: v["no_feasible"] for d, v in thr_full.items()}, "rules": rules,
                           "verdicts": {f"{q}:{a}_vs_{b}": {"role": r, **v} for (a, b, q, r), v in verdicts.items()}},
                          indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "pyarrow", "matplotlib", "scipy")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "node_sets": sets, "years": years, "set_index": SET_IDX, "sites": SITES, "prefix": PREFIX,
           "variants": VARIANTS, "eps_max": EPS_MAX, "sat_seed": SAT_SEED, "a2_seed": A2_SEED, "a2_e": A2_E,
           "hs_run_bins": SAT_RUN, "w2s": {"window_bins": W2S_WIN, "min_valid": W2S_MIN, "horizon_bins": 36},
           "r1_window_bins": R1_WIN, "w1l_off": "x~ - b_held < rho / 2", "keys": KEYS, "duration_classes_h": DUR_CLASSES,
           "H": "m11.fit_all; W2 uses (G, HGB), W2_M_HGB descriptive", "jump_J": m8.J,
           "comparisons": comparisons(VARIANTS), "detection_rule_tolerance": TOL, "logic_checks": checks,
           "noise_ranges": nr, "provenance": [PROV_SIM, PROV_RS]}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2, default=str) + "\n")
    log(f"m12_12 done: {overall}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
    if stage == "full":
        mirror()


def mirror():
    dst = "artifacts/results/m12_12"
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
