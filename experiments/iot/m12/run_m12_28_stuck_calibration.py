"""m12_28: pre-registered calibration of the QC STUCK rule (window W, coverage c) on the Pukrongta LoRaWAN data.

Plan: artifacts/decisions/m12_28_plan.md (6a3ce7d) and m12_28_plan_addendum.md (db96a7f, same force);
deviations: artifacts/decisions/m12_28_deviations.md.
Labels L1-L4, the 10-minute grid, the Asia/Bangkok assumption and the units are those of m12_2 (imported from
run_m12_2_pukrongta_qc_eval.py, unchanged). TRAIN/TEST cut points are read from artifacts/results/m12_3/m12_3_split.csv.
Rule: STUCK at t if every non-NaN value in (t - W, t] is equal and there are >= max(2, c * ceil(W / 10 min)) of them
(and x(t) is not NaN, as check_stuck_sensor); 12 pairs W in {1, 2, 3, 6, 12, 24 h} x c in {1.0, 0.5}.
Injected stuck faults (hold the first value for d in {6, 12, 24, 48 h}, NaN kept) on CLEAN/FAULT_GAP stretches.
Selection on the TRAIN part of the selection node (seeds 17, 29) is written to m12_28_selected.json before any
evaluation set is scored and before A1 (G3). Soil moisture (20/40/60 cm pooled) has the verdict; temperature is
descriptive. A1 (every verdict): the 12 pairs on value_60 of the 6 m15_2 nodes (rule wsr). A2 and S1 (only CALIBRATED
or PARTIAL, after src/ per plan section 5): m15_2 cases A, B and m15_1 S1 re-run with CALIBRATED_THIRD_PARTY_M12_28.
Provenance: original grid THIRD_PARTY_SENSOR (Pukrongta et al., CC BY 4.0); injected copies SIMULATED_SENSOR.
PLACEHOLDER_UNCALIBRATED is never changed here. Experimental prototype; no operational claim.

Run from the repo root:
    python experiments/iot/m12/run_m12_28_stuck_calibration.py --stage dev --out <scratch dir>  # seed 17, W 1/6 h, Node1 TRAIN
    python experiments/iot/m12/run_m12_28_stuck_calibration.py --stage official                 # writes results/m12_28/
    python experiments/iot/m12/run_m12_28_stuck_calibration.py --stage s1                       # after src/ (plan section 5)
    python experiments/iot/m12/run_m12_28_stuck_calibration.py --stage m15_2                    # after src/ (addendum A2)
    python experiments/iot/m12/run_m12_28_stuck_calibration.py --mirror                         # after the report
"""
import argparse
import copy
import io
import json
import math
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

import run_m12_2_pukrongta_qc_eval as tb  # noqa: E402  (labels, grid, units of m12_2; unchanged)
from src.iot.health.node_health import evaluate_node_health  # noqa: E402
from src.iot.ingestion.contract_v2 import load_contract  # noqa: E402
from src.iot.quality.qc_checks import check_stuck_sensor  # noqa: E402
from src.iot.quality.thresholds import PLACEHOLDER_UNCALIBRATED  # noqa: E402

OUT = "results/m12_28"
P = "m12_28_"
PLAN = "artifacts/decisions/m12_28_plan.md"
DEV = "artifacts/decisions/m12_28_deviations.md"
SPLIT = "artifacts/results/m12_3/m12_3_split.csv"
M152_TL = "artifacts/results/m15_2/m15_2_fused_timeline.parquet"
M152_EP = "artifacts/results/m15_2/m15_2_episode_levels.csv"
M152_WH = "artifacts/results/m15_2/m15_2_wsr_health.csv"
GRID = tb.GRID
SENSORS = tb.SOIL + ["Temperature"]
GROUPS = {"soil_moisture": tb.SOIL, "temperature": ["Temperature"]}
VERDICT_GROUP = "soil_moisture"
# plan section 2-4
WINDOWS_H = (1, 2, 3, 6, 12, 24)
COVERAGES = (1.0, 0.5)
D_H = (6, 12, 24, 48)
N_EVENTS, GAP_BINS = 20, 36
SEL_SEEDS, EVAL_SEEDS = [17, 29], [41, 53, 67]
DIRECTIONS = {"A": ("Node1", "Node2"), "B": ("Node2", "Node1")}
FS_SEL, FS_EVAL, R24_EVAL = 0.01, 0.02, 0.8
TOL = 1e-12
PROV_RAW, PROV_INJ = "THIRD_PARTY_SENSOR", "SIMULATED_SENSOR"
LOG = []


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='milliseconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()


def jdump(x, **kw):
    return json.dumps(x, default=lambda v: v.tolist() if isinstance(v, np.ndarray) else
                      (v.item() if hasattr(v, "item") else str(v)), **kw)


def qc_units(x, sensor):
    """m12_2 R2: soil % -> fraction; temperature unchanged."""
    return np.asarray(x, dtype=float) * tb.QC_SCALE[sensor]


def pairs(dev=False):
    ws = (1, 6) if dev else WINDOWS_H
    return [(w, c) for w in ws for c in COVERAGES]


def pair_name(w, c):
    return f"W{w}h_c{c:g}"


# ----------------------------------------------------------------------------- rule (plan section 2)
def stuck_rule(x, index, w_h, c):
    """STUCK mask of the (W, c) rule on QC-unit values (m12_2 R2) indexed by the grid timestamps: rolling variance
    (ddof=1) over (t - W, t] exactly 0 with at least max(2, c * ceil(W / 10 min)) non-NaN values, and x(t) not NaN.
    With c = 1.0 this is the computation of check_stuck_sensor (D2: "all equal" is tested as that QC tests it)."""
    window = pd.Timedelta(hours=w_h)
    k = -(-window.value // GRID.value)
    need = max(2, math.ceil(c * k - 1e-9))
    s = pd.Series(np.asarray(x, dtype=float), index=index)
    var = s.rolling(window, min_periods=need).var()
    return (var.to_numpy() == 0) & s.notna().to_numpy()


def exact_equal(x, w_h):
    """Descriptive (D2): every value in the last k bins non-NaN and exactly equal (max == min), no variance."""
    k = int(pd.Timedelta(hours=w_h) / GRID)
    r = pd.Series(np.asarray(x, dtype=float)).rolling(k, min_periods=k)
    with np.errstate(invalid="ignore"):
        return (r.max() == r.min()).to_numpy()


# ----------------------------------------------------------------------------- data
def load_nodes():
    split = pd.read_csv(SPLIT).set_index("node")
    nodes = {}
    for node in ("Node1", "Node2"):
        df = tb.load_native(node)
        lab, transient, _ = tb.native_labels(df)
        g, gl, _, _, _ = tb.to_grid(df, lab, transient)
        te, ts = pd.Timestamp(split.loc[node, "train_end_utc"]), pd.Timestamp(split.loc[node, "test_start_utc"])
        train = (g.index <= te)
        test = (g.index >= ts)
        assert int(train.sum()) == int(split.loc[node, "train_bins"]) and int(test.sum()) == int(split.loc[node, "test_bins"])
        assert len(g) == int(split.loc[node, "bins"]) and not (train & test).any() and (train | test).all()
        nodes[node] = {"g": g, "gl": gl, "train": train, "test": test, "train_end": te, "test_start": ts}
    return nodes


# ----------------------------------------------------------------------------- injection (plan section 3)
def inject_stuck(g, gl, node, seed, d_h, train, test):
    """One copy per (node, seed, d); the sensors are injected independently (m12_2 D2). An event covers L = d bins
    of CLEAN or FAULT_GAP cells whose first cell is CLEAN; non-NaN cells take the first value, NaN cells stay NaN;
    <= 20 events per sensor, >= 6 h apart."""
    rng = np.random.default_rng(seed)
    L = int(pd.Timedelta(hours=d_h) / GRID)
    vals = g[SENSORS].to_numpy(dtype=float).copy()
    n = len(g)
    events = []
    for j, c in enumerate(SENSORS):
        lab = gl[c].to_numpy()
        ok = np.isin(lab, ["CLEAN", "FAULT_GAP"])
        first_ok = (lab == "CLEAN") & ~np.isnan(vals[:, j])
        cs = np.concatenate([[0], np.cumsum(ok)])
        win = np.zeros(n, dtype=bool)
        win[:n - L + 1] = ((cs[L:] - cs[:-L]) == L) & first_ok[:n - L + 1]
        free = np.ones(n, dtype=bool)
        for e in range(N_EVENTS):
            fs = np.concatenate([[0], np.cumsum(free)])
            fr = np.zeros(n, dtype=bool)
            fr[:n - L + 1] = (fs[L:] - fs[:-L]) == L
            cand = np.flatnonzero(win & fr)
            if not len(cand):
                break
            i0 = int(rng.choice(cand))
            seg = slice(i0, i0 + L)
            orig = vals[seg, j].copy()
            vals[seg, j] = np.where(np.isnan(orig), np.nan, orig[0])
            i1 = i0 + L - 1
            part = "TRAIN" if train[i1] else ("TEST" if test[i0] else "STRADDLE")
            events.append({"node": node, "seed": seed, "d_h": d_h, "sensor": c, "event_id": e, "start_idx": i0,
                           "end_idx": i1, "start_utc": g.index[i0], "n_cells": L,
                           "n_nan_cells": int(np.isnan(orig).sum()), "value": float(orig[0]), "part": part,
                           "provenance": PROV_INJ})
            free[max(0, i0 - GAP_BINS):i0 + L + GAP_BINS] = False
    return vals, events


def all_copies(nodes, seeds_by_node, dev=False):
    copies, ev = {}, []
    for node, seeds in seeds_by_node.items():
        nd = nodes[node]
        g, gl = nd["g"], nd["gl"]
        if dev:  # dev: Node1 TRAIN only
            g, gl = g[nd["train"]], gl[nd["train"]]
        tr, te = nd["train"][:len(g)], nd["test"][:len(g)]
        for seed in seeds:
            for d in D_H:
                vals, e = inject_stuck(g, gl, node, seed, d, tr, te)
                copies[(node, seed, d)] = (vals, g.index)
                ev += e
    return copies, pd.DataFrame(ev)


# ----------------------------------------------------------------------------- metrics (plan sections 4, 6)
def base_flags(nodes, prs, dev=False):
    """Rule mask on the original grid: {(node, w, c): bins x SENSORS bool}."""
    out = {}
    for node, nd in nodes.items():
        g = nd["g"][nd["train"]] if dev else nd["g"]
        for w, c in prs:
            out[(node, w, c)] = np.column_stack([stuck_rule(qc_units(g[s], s), g.index, w, c) for s in SENSORS])
    return out


def placeholder_qflags(nd):
    """quality_flag per bin and sensor of apply_qc with the placeholder limits (m12_2 run_qc, M0 parameters)."""
    _, qflag, _ = tb.run_qc(nd["g"], PROV_RAW, {s: tb.m0_params()[s] for s in SENSORS})
    return {s: qflag[:, tb.SENSORS.index(s)] for s in SENSORS}


def health_failed_clean(node, nd, qflags, w, c):
    """Health per sensor when STUCK comes from the (w, c) rule; MISSING and OUTLIER from the placeholder QC,
    health from evaluate_node_health (unchanged)."""
    g = nd["g"]
    rows = []
    for s in SENSORS:
        st = stuck_rule(qc_units(g[s], s), g.index, w, c)
        q = qflags[s].copy()
        keep = np.isin(q, ["MISSING", "OUTLIER"])
        q[~keep] = np.where(st[~keep], "STUCK", "VALID")
        rows.append(pd.DataFrame({"node_id": node, "sensor": s, "timestamp": g.index, "quality_flag": q,
                                  "provenance": PROV_RAW}))
    h = evaluate_node_health(pd.concat(rows, ignore_index=True), GRID, thresholds=PLACEHOLDER_UNCALIBRATED)
    return {s: h[h["sensor"] == s].sort_values("timestamp")["health_state"].to_numpy() for s in SENSORS}


def fs_stats(nd, flags, mask, sensors, dev=False):
    g = nd["g"][nd["train"]] if dev else nd["g"]
    gl = nd["gl"][nd["train"]] if dev else nd["gl"]
    num = den = amb_n = amb_d = 0
    for s in sensors:
        j = SENSORS.index(s)
        clean = (gl[s].to_numpy() == "CLEAN") & g[s].notna().to_numpy() & mask
        num += int(flags[clean, j].sum())
        den += int(clean.sum())
        amb = (gl[s].to_numpy() == "AMBIGUOUS_100") & mask
        amb_n += int(flags[amb, j].sum())
        amb_d += int(amb.sum())
    return {"FS": num / den if den else np.nan, "n_clean": den, "n_clean_flagged": num,
            "ambiguous100_flag_share": amb_n / amb_d if amb_d else np.nan, "n_ambiguous100": amb_d}


def event_stats(ev, copies, w, c, seeds, parts, sensors):
    """Per d: recall = mean over seeds of (detected / placed) pooled over sensors; latency median over detected
    events pooled over seeds (hours from the event start to its first STUCK cell)."""
    out = {}
    for d in D_H:
        rec, lat, n_ev = [], [], 0
        for seed in seeds:
            e = ev[(ev["seed"] == seed) & (ev["d_h"] == d) & ev["part"].isin(parts) & ev["sensor"].isin(sensors)]
            if not len(e):
                rec.append(np.nan)
                continue
            vals, idx = copies[(e["node"].iloc[0], seed, d)]
            det = 0
            for s, es in e.groupby("sensor"):
                f = stuck_rule(qc_units(vals[:, SENSORS.index(s)], s), idx, w, c)
                for a, b in zip(es["start_idx"], es["end_idx"]):
                    hit = np.flatnonzero(f[a:b + 1])
                    if len(hit):
                        det += 1
                        lat.append(hit[0] / 6.0)
            rec.append(det / len(e))
            n_ev += len(e)
        out[f"R{d}"] = float(np.nanmean(rec)) if np.isfinite(rec).any() else np.nan
        out[f"n_events_d{d}"] = n_ev
        out[f"latency_median_h_d{d}"] = float(np.median(lat)) if lat else np.nan
    return out


def select(rows):
    """Plan section 4: FS <= 1 %, then highest R24, ties: smaller W, then c = 1.0."""
    cand = [r for r in rows if r["FS"] <= FS_SEL + TOL]
    if not cand:
        return None
    best = max(r["R24"] for r in cand)
    tied = [r for r in cand if abs(r["R24"] - best) <= TOL]
    tied.sort(key=lambda r: (r["W_h"], -r["c"]))
    return {"W_h": tied[0]["W_h"], "c": tied[0]["c"], "FS": tied[0]["FS"], "R24": tied[0]["R24"]}


# ----------------------------------------------------------------------------- A1 (addendum, descriptive)
def a1_stuck_on_wsr(prs):
    """The (W, c) rule on the m15_2 pipeline value_60 in QC units (contract v2 qc_scale), rule wsr, one site per node
    (value_60 does not depend on the site). Share of wsr_alarm bins flagged STUCK per case and in [t_FS - 72 h, t_FS]
    of the 4 case-B episodes (bin b = t_FS - 10 min, m14_3 D3). Checks (stop on failure): W1h c1 = the m15_2 STUCK
    label where QC did not say MISSING/OUTLIER; WSR-on counts = m15_2_wsr_health.csv and m15_2_episode_levels.csv."""
    tl = pd.read_parquet(M152_TL, columns=["case", "rule", "site_id", "node_id", "timestamp", "value_60", "wsr_alarm",
                                           "quality_flag_60"])
    tl = tl[(tl["rule"] == "wsr") & (tl["site_id"] == tl["site_id"].min())].sort_values(["node_id", "timestamp"])
    ep = pd.read_csv(M152_EP)
    ep = ep[ep["rule"] == "wsr"]
    wh = pd.read_csv(M152_WH).set_index(["case", "node_id"])["n_wsr_on"]
    scale = load_contract()["sensors"]["soil_moisture_60cm"]["qc_scale"]
    nodes = {n: g.reset_index(drop=True) for n, g in tl.groupby("node_id", sort=True)}
    scopes = []  # (scope, case, node, slice)
    for case in ("A", "B"):
        ids = sorted(tl.loc[tl["case"] == case, "node_id"].unique())
        scopes.append((f"case_{case}_all_bins", case, ids, None))
    for r in ep.to_dict("records"):
        ts = nodes[r["node_id"]]["timestamp"]
        b = int(np.flatnonzero(ts == pd.Timestamp(r["t_fs_utc"], tz="UTC") - GRID)[0])
        scopes.append((f"episode {r['node_id']} t_FS {r['t_fs_utc']}", "B", [r["node_id"]], slice(b - 432, b + 1)))
    scopes.append(("case_B_4_episode_windows", "B", None, None))
    checks, rows = [], []
    for w, c in prs:
        st = {n: stuck_rule(g["value_60"].to_numpy(float) * scale, pd.DatetimeIndex(g["timestamp"]), w, c)
              for n, g in nodes.items()}
        if (w, c) == (1, 1.0):
            for n, g in nodes.items():
                q = g["quality_flag_60"].to_numpy(object)
                m = ~np.isin(q, ["MISSING", "OUTLIER"])
                checks.append(bool(np.array_equal(st[n][m], q[m] == "STUCK")))
        ep_on = ep_st = 0
        for scope, case, ids, sl in scopes:
            if ids is None:
                on, k = ep_on, ep_st
                n_bins = 433 * len(ep)
            else:
                on = sum(int(nodes[n]["wsr_alarm"].to_numpy(bool)[sl or slice(None)].sum()) for n in ids)
                k = sum(int((nodes[n]["wsr_alarm"].to_numpy(bool) & st[n])[sl or slice(None)].sum()) for n in ids)
                n_bins = sum(len(nodes[n]) if sl is None else sl.stop - sl.start for n in ids)
                if sl is not None:
                    ep_on, ep_st = ep_on + on, ep_st + k
            rows.append({"pair": pair_name(w, c), "W_h": w, "c": c, "scope": scope, "case": case, "n_bins": n_bins,
                         "n_wsr_on": on, "n_wsr_on_stuck": k, "share_wsr_on_stuck": k / on if on else np.nan})
    df = pd.DataFrame(rows).assign(rule="wsr", source=M152_TL, provenance="SIMULATED_SENSOR")
    d1 = df[df["pair"] == pair_name(1, 1.0)]
    checks += [int(d1.loc[d1["scope"] == f"case_{x}_all_bins", "n_wsr_on"].iloc[0]) == int(wh[(x, "ALL")]) for x in "AB"]
    checks += [int(d1.loc[d1["scope"] == f"episode {r['node_id']} t_FS {r['t_fs_utc']}", "n_wsr_on"].iloc[0])
               == int(r["n_bins_wsr_on"]) for r in ep.to_dict("records")]
    if not all(checks):
        raise SystemExit(f"A1 checks failed: {checks}")
    return df, len(checks)


# ----------------------------------------------------------------------------- gates
def gate_g1():
    rows = [{"file": f, "observed": tb.sha256(os.path.join(tb.RAW, f)), "expected": h} for f, h in tb.INPUTS.values()]
    for r in rows:
        r["pass"] = r["observed"] == r["expected"]
    return all(r["pass"] for r in rows), rows


def gate_g2(nodes, seeds_by_node, dev):
    c1, e1 = all_copies(nodes, seeds_by_node, dev)
    c2, e2 = all_copies(nodes, seeds_by_node, dev)
    same_ev = e1.equals(e2)
    same_v = all(np.array_equal(c1[k][0], c2[k][0], equal_nan=True) and c1[k][1].equals(c2[k][1]) for k in c1)
    return same_ev and same_v, {"events_equal": bool(same_ev), "values_equal_nan_aware": bool(same_v),
                                "n_copies": len(c1), "n_events": int(len(e1))}, c1, e1


def gate_g5(nodes, prs, dev):
    rows = []
    for node, nd in nodes.items():
        g = nd["g"][nd["train"]] if dev else nd["g"]
        for w in sorted({w for w, _ in prs}):
            for s in SENSORS:
                x = qc_units(g[s], s)
                ref = check_stuck_sensor(pd.Series(x, index=g.index), GRID, pd.Timedelta(hours=w)).to_numpy()
                mine = stuck_rule(x, g.index, w, 1.0)
                ex = exact_equal(x, w)
                rows.append({"node": node, "W_h": w, "sensor": s, "n_bins": len(x), "n_ref": int(ref.sum()),
                             "n_rule": int(mine.sum()), "n_differ": int((ref != mine).sum()),
                             "n_exact_equal_windows": int(ex.sum()),
                             "n_exact_equal_not_flagged_float_residue": int((ex & ~ref).sum())})
    df = pd.DataFrame(rows)
    return bool((df["n_differ"] == 0).all()), df


def placeholder_snapshot():
    return copy.deepcopy(PLACEHOLDER_UNCALIBRATED)


# ----------------------------------------------------------------------------- main
def main(stage, out=None):
    global OUT
    dev = stage == "dev"
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    snap = placeholder_snapshot()
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m12_28 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}")
    gates = []
    ok1, g1 = gate_g1()
    gates.append({"gate_id": "G1_SHA256", "status": "PASS" if ok1 else "FAIL", "observed": g1})
    log(f"G1 {'PASS' if ok1 else 'FAIL'}")
    if not ok1:
        raise SystemExit("G1 FAIL: input SHA256 differs from m12_2 section 1")

    nodes = load_nodes()
    if dev:
        nodes = {"Node1": nodes["Node1"]}
    log("split (m12_3_split.csv): " + jdump({k: [str(v["train_end"]), str(v["test_start"]), int(v["train"].sum()),
                                                  int(v["test"].sum())] for k, v in nodes.items()}))
    prs = pairs(dev)
    seeds_by_node = {"Node1": [17]} if dev else {n: tb.SEEDS for n in nodes}

    ok5, g5 = gate_g5(nodes, prs, dev)
    gates.append({"gate_id": "G5_RULE_EQUALS_CHECK_STUCK_SENSOR", "status": "PASS" if ok5 else "FAIL",
                  "observed": {"n_compared": int(g5["n_bins"].sum()), "n_differ": int(g5["n_differ"].sum()),
                               "rows": g5.to_dict("records")}})
    log(f"G5 {'PASS' if ok5 else 'FAIL'}: differ {int(g5['n_differ'].sum())} of {int(g5['n_bins'].sum())}; "
        f"exactly equal windows not flagged by var == 0 (float residue, D2): "
        f"{int(g5['n_exact_equal_not_flagged_float_residue'].sum())} of {int(g5['n_exact_equal_windows'].sum())}")

    ok2, o2, copies, ev = gate_g2(nodes, seeds_by_node, dev)
    gates.append({"gate_id": "G2_INJECTION_REPRODUCIBLE", "status": "PASS" if ok2 else "FAIL", "observed": o2})
    log(f"G2 {'PASS' if ok2 else 'FAIL'}: {jdump(o2)}")
    write_csv(ev, "events_placed.csv")
    log("events placed (node, seed, d -> n): " + jdump(ev.groupby(["node", "d_h", "part"]).size().reset_index()
                                                       .to_dict("records")))
    flags = base_flags(nodes, prs, dev)

    # ---- selection (TRAIN of the selection node, seeds 17, 29)
    sel_rows, selected = [], {}
    dirs = {"A": DIRECTIONS["A"]} if dev else DIRECTIONS
    sel_seeds = [17] if dev else SEL_SEEDS
    for dname, (sn, _) in dirs.items():
        nd = nodes[sn]
        trm = nd["train"][:len(nd["g"][nd["train"]])] if dev else nd["train"]
        for grp, sens in GROUPS.items():
            rows = []
            for w, c in prs:
                r = {"direction": dname, "set": "selection", "node": sn, "part": "TRAIN", "sensor_group": grp,
                     "W_h": w, "c": c, "pair": pair_name(w, c), "seeds": "17,29" if not dev else "17",
                     **fs_stats(nd, flags[(sn, w, c)], trm, sens, dev),
                     **event_stats(ev[ev["node"] == sn], copies, w, c, sel_seeds, ["TRAIN"], sens)}
                rows.append(r)
            s = select(rows)
            selected[f"{dname}:{grp}"] = s or "NO_CANDIDATE"
            for r in rows:
                r["selected"] = bool(s and (r["W_h"], r["c"]) == (s["W_h"], s["c"]))
            sel_rows += rows
    sel_path = os.path.join(OUT, P + "selected.json")
    write_text(sel_path, jdump({"stage": stage, "selected": selected, "rule": "FS <= 1 % on TRAIN, then max R24 "
                                "(mean over seeds 17, 29), ties smaller W then c = 1.0 (plan section 4)",
                                "written_utc": datetime.now(timezone.utc).isoformat()}, indent=2) + "\n")
    t_sel = time.time()
    log(f"SELECTED written {sel_path}: {jdump(selected)}")

    # ---- A1 (addendum): after the pairs are written, every verdict
    t_a1 = time.time()
    log("A1 start (m15_2 value_60, rule wsr)")
    a1, n_chk = a1_stuck_on_wsr(prs)
    write_csv(a1, "m15_2_stuck_on_wsr.csv")
    log(f"A1 done: {len(a1)} rows; {n_chk} consistency checks PASS (W1h c1 = m15_2 STUCK label, WSR-on counts = m15_2)")

    # ---- evaluation (after the selection file is written)
    eval_rows = []
    t_eval = None
    if not dev:
        t_eval = time.time()
        log("evaluation start")
        for dname, (sn, on) in DIRECTIONS.items():
            for (setname, node, part, mask_key, parts) in (
                    ("eval_same_node_test", sn, "TEST", "test", ["TEST"]),
                    ("eval_other_node_full", on, "FULL", None, ["TRAIN", "TEST", "STRADDLE"])):
                nd = nodes[node]
                m = nd[mask_key] if mask_key else np.ones(len(nd["g"]), dtype=bool)
                for grp, sens in GROUPS.items():
                    for w, c in prs:
                        eval_rows.append({"direction": dname, "set": setname, "node": node, "part": part,
                                          "sensor_group": grp, "W_h": w, "c": c, "pair": pair_name(w, c),
                                          "seeds": "41,53,67", **fs_stats(nd, flags[(node, w, c)], m, sens),
                                          **event_stats(ev[ev["node"] == node], copies, w, c, EVAL_SEEDS, parts, sens)})
        # descriptive: health FAILED on CLEAN cells, per node and pair, original grid (whole node)
        hrows = []
        for node, nd in nodes.items():
            qf = placeholder_qflags(nd)
            for w, c in prs:
                h = health_failed_clean(node, nd, qf, w, c)
                for grp, sens in GROUPS.items():
                    num = den = 0
                    for s in sens:
                        clean = (nd["gl"][s].to_numpy() == "CLEAN") & nd["g"][s].notna().to_numpy()
                        num += int((h[s][clean] == "FAILED").sum())
                        den += int(clean.sum())
                    hrows.append({"node": node, "sensor_group": grp, "W_h": w, "c": c,
                                  "clean_health_failed_share": num / den if den else np.nan})
        hdf = pd.DataFrame(hrows)
    gm = pd.DataFrame(sel_rows + eval_rows)
    if not dev:
        gm = gm.merge(hdf, on=["node", "sensor_group", "W_h", "c"], how="left")
        gm["selected"] = gm.apply(lambda r: isinstance(selected.get(f"{r['direction']}:{r['sensor_group']}"), dict)
                                  and (r["W_h"], r["c"]) == (selected[f"{r['direction']}:{r['sensor_group']}"]["W_h"],
                                                             selected[f"{r['direction']}:{r['sensor_group']}"]["c"]),
                                  axis=1)
    gm = gm.assign(provenance=f"{PROV_RAW} (FS, original grid); {PROV_INJ} (R, injected copies)")
    write_csv(gm, "grid_metrics.csv")
    ok3 = t_sel < t_a1 and (dev or (t_eval is not None and t_sel < t_eval))
    gates.append({"gate_id": "G3_SELECTION_BEFORE_EVALUATION", "status": "PASS" if ok3 else "FAIL",
                  "observed": {"selected_written_unix": t_sel, "a1_start_unix": t_a1, "evaluation_start_unix": t_eval,
                               "rule": "selected.json written and fsynced before the first evaluation metric and A1"}})
    log(f"G3 {'PASS' if ok3 else 'FAIL'}")

    # ---- verdict (plan section 5), soil moisture; temperature descriptive with the same procedure
    verdict = None
    if not dev:
        per = {}
        for grp in GROUPS:
            per[grp] = {}
            for dname in DIRECTIONS:
                s = selected[f"{dname}:{grp}"]
                if not isinstance(s, dict):
                    per[grp][dname] = {"selected": "NO_CANDIDATE", "pass": False}
                    continue
                ev_r = gm[(gm["direction"] == dname) & (gm["sensor_group"] == grp) & (gm["set"] != "selection")
                          & (gm["W_h"] == s["W_h"]) & (gm["c"] == s["c"])]
                sets = {r["set"]: {"FS": r["FS"], "R24": r["R24"], "pass": bool(r["FS"] <= FS_EVAL + TOL
                                                                               and r["R24"] >= R24_EVAL - TOL)}
                        for r in ev_r.to_dict("records")}
                per[grp][dname] = {"selected": s, "eval": sets, "pass": all(x["pass"] for x in sets.values())
                                   and len(sets) == 2}
        a, b = per[VERDICT_GROUP]["A"]["pass"], per[VERDICT_GROUP]["B"]["pass"]
        v = "CALIBRATED" if a and b else ("PARTIAL" if a or b else "NOT_CALIBRATED")
        final = None
        if v != "NOT_CALIBRATED":
            ok = [per[VERDICT_GROUP][d]["selected"] for d in ("A", "B") if per[VERDICT_GROUP][d]["pass"]]
            ok.sort(key=lambda s: (-s["W_h"], -s["c"]))  # larger W; same W -> c = 1.0
            final = {"W_h": ok[0]["W_h"], "c": ok[0]["c"]}
        lat = None
        if final:
            r = gm[(gm["sensor_group"] == VERDICT_GROUP) & (gm["W_h"] == final["W_h"]) & (gm["c"] == final["c"])]
            lat = r[["direction", "set", "latency_median_h_d24"]].to_dict("records")
        verdict = {"question": "Q28", "sensor_group": VERDICT_GROUP, "verdict": v, "final_pair": final,
                   "directions": per[VERDICT_GROUP], "temperature_descriptive": per["temperature"],
                   "latency_median_h_d24_final_pair": lat,
                   "rule": "direction passes when both evaluation sets have FS <= 2 % and R24 >= 0.8 (mean of seeds "
                           "41, 53, 67); CALIBRATED both, PARTIAL one, NOT_CALIBRATED none (plan section 5)"}
        write_text(os.path.join(OUT, P + "verdict.json"), jdump(verdict, indent=2) + "\n")
        log(f"Q28: {v}; final {final}; per direction {jdump({d: [x['selected'], x['pass']] for d, x in per[VERDICT_GROUP].items()})}")

    # ---- G4
    if not dev:
        r4 = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q"], capture_output=True, text=True)
        same = placeholder_snapshot() == snap
        gates.append({"gate_id": "G4_TESTS_PLACEHOLDER", "status": "PASS" if r4.returncode == 0 and same else "FAIL",
                      "observed": {"pytest_returncode": r4.returncode,
                                   "pytest_summary": (r4.stdout.strip().splitlines() or [""])[-1],
                                   "placeholder_unchanged": bool(same)}})
        log(f"G4 {gates[-1]['status']}: {gates[-1]['observed']['pytest_summary']}; placeholder unchanged {same}")

    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m12_28", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates,
                      "verdict": verdict and {k: verdict[k] for k in ("verdict", "final_pair")}}, indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "pairs": [pair_name(w, c) for w, c in prs], "d_h": D_H, "n_events_max": N_EVENTS,
           "gap_bins": GAP_BINS, "seeds_selection": SEL_SEEDS, "seeds_evaluation": EVAL_SEEDS,
           "directions": DIRECTIONS, "fs_select": FS_SEL, "fs_eval": FS_EVAL, "r24_eval": R24_EVAL,
           "sensors": SENSORS, "groups": GROUPS, "split": SPLIT, "labels_grid_units": "run_m12_2_pukrongta_qc_eval.py",
           "inputs": {k: v for k, v in tb.INPUTS.items()}, "placeholder_stuck_window": str(snap["stuck_window"]),
           "provenance": {"original": PROV_RAW, "injected": PROV_INJ}}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log(f"m12_28 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t0:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


# ----------------------------------------------------------------------------- S1 and A2 with the new dict
def s1():
    """Plan section 6: the m15_1 S1 chain (its functions, unchanged) with run_pipeline(..., thresholds=
    CALIBRATED_THIRD_PARTY_M12_28): nodes -> run_pipeline -> node_temporal_states (W1, W3) -> fuse at the m15_1 sites
    (read from m15_1_node_sites.csv, as m15_2 D1). The placeholder pass must equal m15_1_level_durations.csv."""
    sys.path.insert(0, os.path.abspath("experiments/fusion/m15"))
    import run_m15_1_fusion as f15
    from src.fusion.spatial_temporal.matrix_fusion import NODE_DEGRADED
    from src.fusion.warning.node_state import node_temporal_states
    from src.iot.pipeline import run_pipeline
    from src.iot.quality.thresholds import CALIBRATED_THIRD_PARTY_M12_28 as cal
    from src.iot.simulator import rain as rain_mod
    from src.iot.simulator.export import TRANSMISSION, sim_registry, to_envelopes
    from src.iot.simulator.node import simulate_node
    from src.iot.simulator.params import load_simulator_config
    sim = load_simulator_config()
    th = sim["thresholds"]["per_site"][f15.SITE]
    cfgs, _ = f15.node_configs(False)
    nodes = [simulate_node(c, sim, rain_mod.load_gpm(f15.SITE)) for c in cfgs]
    assert all(f15.m13_1_equal(nodes).values())
    contract = load_contract()
    envs = [e for k, nd in enumerate(nodes) for e in to_envelopes(nd, k + 1)]
    sites = pd.read_csv("artifacts/results/m15_1/m15_1_node_sites.csv")
    index = pd.date_range(pd.Timestamp(cfgs[0].start_date, tz="UTC"), periods=cfgs[0].n_days * 144, freq="10min")
    rows = []
    for name, thr in (("PLACEHOLDER_UNCALIBRATED", None), ("CALIBRATED_THIRD_PARTY_M12_28", cal)):
        pr = run_pipeline(envs, contract, sim_registry(nodes), f15.PROV_NODE, TRANSMISSION, thresholds=thr)
        tl = pd.concat([f15.fuse_frame(node_temporal_states(pr["qc_health"], nd.node_id, index, th["W1_rho"],
                                                            th["W3_tau"]), srow)
                        for nd in nodes for _, srow in sites.iterrows()], ignore_index=True)
        dur = f15.durations(tl)
        rows += [{"thresholds": name, **r} for r in dur[dur["node_id"] == "ALL"].to_dict("records")]
        rows.append({"thresholds": name, "site_id": "ALL", "spatial_class": "ALL", "node_id": "ALL",
                     "level": NODE_DEGRADED + "_share_all_bins", "n_bins": int((tl["level"] == NODE_DEGRADED).sum()),
                     "hours": np.nan, "share": float((tl["level"] == NODE_DEGRADED).mean()), "n_bins_total": len(tl)})
    df = pd.DataFrame(rows).assign(provenance=f15.PROV_NODE, scenario=f15.SCENARIO,
                                   stuck_window_h=pd.Timedelta(cal["stuck_window"]) / pd.Timedelta(hours=1),
                                   stuck_min_coverage=cal["stuck_min_coverage"])
    ref = pd.read_csv("artifacts/results/m15_1/m15_1_level_durations.csv")
    ref = ref[ref["node_id"] == "ALL"]
    mine = df[(df["thresholds"] == "PLACEHOLDER_UNCALIBRATED") & (df["site_id"] != "ALL")]
    mm = mine.merge(ref, on=["site_id", "level"], suffixes=("", "_m15_1"))
    if not (len(mm) == len(ref) and (mm["n_bins"] == mm["n_bins_m15_1"]).all()):
        raise SystemExit("placeholder S1 differs from m15_1_level_durations.csv: stop")
    os.makedirs(OUT, exist_ok=True)
    write_csv(df, "s1_fusion.csv")
    sh = df[df["level"] == NODE_DEGRADED + "_share_all_bins"][["thresholds", "share"]].to_dict("records")
    print(f"S1 NODE_DEGRADED share: {sh}; placeholder pass equals m15_1_level_durations.csv")


def m15_2_rerun():
    """Addendum A2: m15_2 cases A and B, rules w1 and wsr, through the m15_2 script's own functions (check_inputs,
    wsr_params, context, case_a, case_b, pipeline, states_and_timeline, wsr_health, episode_levels, q15_2b). Only the
    run_pipeline name inside that module is bound to thresholds=<dict> for each pass; the script, its results and the
    WSR parameters are not changed. The placeholder pass must equal m15_2_wsr_health.csv and m15_2_episode_levels.csv."""
    import functools
    import importlib.util
    from src.fusion.spatial_temporal.matrix_fusion import NODE_DEGRADED
    from src.iot.pipeline import run_pipeline
    from src.iot.quality.thresholds import CALIBRATED_THIRD_PARTY_M12_28 as cal
    from src.iot.simulator.params import load_simulator_config
    spec = importlib.util.spec_from_file_location("run_m15_2_wsr_fusion", "experiments/fusion/m15/run_m15_2_wsr_fusion.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    sha = m.check_inputs()
    if not all(v["match"] for v in sha.values()):
        raise SystemExit("m15_2 input SHA256 mismatch: stop")
    ok_d, _, wsr_p = m.wsr_params()
    if not ok_d:
        raise SystemExit("warning_config.yaml WSR != m14_4_selected.json: stop")
    sim = load_simulator_config()
    th = sim["thresholds"]["per_site"][m.M15.SITE]
    sites = pd.read_csv(m.M151_SITES)
    nodes_a, _, envs_a, rain_a, idx_a, same, _ = m.case_a(False, sim)
    if not all(same.values()):
        raise SystemExit("S1 nodes differ from m13_1: stop")
    nodes_b, items, envs_b, rain_b, idx_b, _, _ = m.case_b(m.context(sim, th), wsr_p)
    runs = (("A", nodes_a, envs_a, idx_a, rain_a, {nd.node_id: m.M15.SCENARIO for nd in nodes_a}),
            ("B", nodes_b, envs_b, idx_b, rain_b, {nd.node_id: nd.info["run"] for nd in nodes_b}))
    whs, eps = [], []
    for name, thr in (("PLACEHOLDER_UNCALIBRATED", None), ("CALIBRATED_THIRD_PARTY_M12_28", cal)):
        m.run_pipeline = functools.partial(run_pipeline, thresholds=thr)
        try:
            st_by, tls = {}, []
            for case, nodes, envs, idx, rain, scen in runs:
                qc, _ = m.pipeline(nodes, envs)
                st_by[case], tl = m.states_and_timeline(case, qc, idx, rain, th, wsr_p, sites, scen)
                tls.append(tl)
        finally:
            m.run_pipeline = run_pipeline
        tl = pd.concat(tls, ignore_index=True)
        wh = m.wsr_health(st_by)
        ep = m.episode_levels(items, st_by["B"], tl, sites)
        if name == "PLACEHOLDER_UNCALIBRATED":
            for got, f in ((wh, M152_WH), (ep, M152_EP)):
                ref = pd.read_csv(f)
                pd.testing.assert_frame_equal(pd.read_csv(io.StringIO(got.to_csv(index=False)))[ref.columns], ref,
                                              check_dtype=False)
        deg = tl.assign(deg=tl["level"] == NODE_DEGRADED)
        nd = deg.groupby(["case", "rule", "node_id"])["deg"].mean()
        nd_all = deg.groupby(["case", "rule"])["deg"].mean()
        for rule in m.RULES:
            wh[f"node_degraded_share_rule_{rule}"] = [nd_all[(r["case"], rule)] if r["node_id"] == "ALL" else
                                                      nd[(r["case"], rule, r["node_id"])] for r in wh.to_dict("records")]
        q = m.q15_2b(ep)
        whs.append(wh.assign(thresholds=name, q15_2b_label_recomputed=q["label"], q15_2b_n_masked=q["n_masked"]))
        eps.append(ep.assign(thresholds=name))
        alls = wh[wh["node_id"] == "ALL"][["case", "share_wsr_on_health_ok"]].to_dict("records")
        print(f"{name}: WSR on with health_ok {jdump(alls)}; Q15_2b recomputed {q['label']} (masked {q['n_masked']})",
              flush=True)
    meta = {"provenance": m.PROV_NODE, "stuck_window_h": pd.Timedelta(cal["stuck_window"]) / pd.Timedelta(hours=1),
            "stuck_min_coverage": cal["stuck_min_coverage"], "descriptive": "no new verdict (addendum A2)"}
    os.makedirs(OUT, exist_ok=True)
    write_csv(pd.concat(whs, ignore_index=True).assign(**meta), "m15_2_rerun.csv")
    write_csv(pd.concat(eps, ignore_index=True).assign(**meta), "m15_2_episodes.csv")
    print("A2 done; placeholder pass equals m15_2_wsr_health.csv and m15_2_episode_levels.csv")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m12_28/m12_28_report.md first")
    dst = "artifacts/results/m12_28"
    os.makedirs(dst, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    for f in files:
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files)} files to {dst}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official", "s1", "m15_2"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "dev":
        if not a.out:
            raise SystemExit("--stage dev needs --out outside results/")
        main("dev", a.out)
    elif a.stage == "official":
        main("official")
    elif a.stage == "s1":
        s1()
    elif a.stage == "m15_2":
        m15_2_rerun()
    else:
        ap.error("--stage or --mirror")
