"""m12_30: the m12_28 STUCK calibration grid re-run with "all values equal" tested exactly (rolling max == min).

Plan: artifacts/decisions/m12_30_plan.md; deviations: artifacts/decisions/m12_30_deviations.md.
Everything except the STUCK rule is imported from run_m12_28_stuck_calibration.py (unchanged): data, labels, split,
injection, metrics, selection rule, health share, s1 and m15_2_rerun. The rule is swapped by rebinding that module's
stuck_rule name: exact_rule below (variance rule of m12_28 only for the G5 reproduction). exact_rule is written
independently of src (positional window on the regular 10-minute grid); G4 checks it equals
check_stuck_sensor(..., method="exact", min_coverage=c) of src at every pair on both nodes.
Order: m12_30_selected.json is written and fsynced before any evaluation metric and before A1 (G3).
Provenance: original grid THIRD_PARTY_SENSOR (Pukrongta et al., CC BY 4.0); injected copies and m15_2 nodes
SIMULATED_SENSOR. PLACEHOLDER_UNCALIBRATED and the default check_stuck_sensor are not changed. Experimental
prototype; no operational claim.

Run from the repo root:
    python experiments/iot/m12/run_m12_30_stuck_exact.py --stage dev --out <scratch dir>  # seed 17, W 1/6 h, Node1 TRAIN
    python experiments/iot/m12/run_m12_30_stuck_exact.py --stage official                 # writes results/m12_30/
    python experiments/iot/m12/run_m12_30_stuck_exact.py --stage recheck_g3               # D6 on official run 1
    python experiments/iot/m12/run_m12_30_stuck_exact.py --stage s1                       # only with a calibrated dict
    python experiments/iot/m12/run_m12_30_stuck_exact.py --stage m15_2                    # only with a calibrated dict
    python experiments/iot/m12/run_m12_30_stuck_exact.py --mirror                         # after the report
"""
import argparse
import contextlib
import hashlib
import io
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import time
import warnings
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_28_stuck_calibration as m28  # noqa: E402
import src.iot.quality.thresholds as thresholds_mod  # noqa: E402
from src.iot.ingestion.contract_v2 import load_contract  # noqa: E402
from src.iot.quality.qc_checks import check_stuck_sensor  # noqa: E402

OUT = "results/m12_30"
P = "m12_30_"
PLAN = "artifacts/decisions/m12_30_plan.md"
DEV = "artifacts/decisions/m12_30_deviations.md"
M128 = "artifacts/results/m12_28"
M152_MANIFEST = "artifacts/results/m15_2/m15_2_mirror_manifest.json"
PROTECTED = ["tests/fixtures", "experiments/iot/m12/run_m12_28_stuck_calibration.py", "artifacts/results/m12_28",
             "artifacts/results/m15_2", "artifacts/results/m15_1"]
DICT_NAME = "CALIBRATED_THIRD_PARTY_M12_30"
GRID, VAR_RULE, log, jdump, git = m28.GRID, m28.stuck_rule, m28.log, m28.jdump, m28.git


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# ----------------------------------------------------------------------------- rule (plan section 1)
def exact_rule(x, index, w_h, c):
    """STUCK at t: the non-NaN values of the last k = W / 10 min bins have max == min (no tolerance), there are
    >= max(2, ceil(c k)) of them, and x(t) is not NaN. Positional window: the grid must be regular."""
    x = np.asarray(x, dtype=float)
    ix = pd.DatetimeIndex(index)
    if len(ix) > 1 and not (ix[1:] - ix[:-1] == GRID).all():
        raise ValueError("exact_rule needs a regular 10-minute grid")
    k = int(pd.Timedelta(hours=w_h) / GRID)
    need = max(2, math.ceil(c * k - 1e-9))
    v = sliding_window_view(np.concatenate([np.full(k - 1, np.nan), x]), k)
    n = (~np.isnan(v)).sum(axis=1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN windows; they fail n >= need anyway
        mx, mn = np.nanmax(v, axis=1), np.nanmin(v, axis=1)
    return (n >= need) & (mx == mn) & ~np.isnan(x)


@contextlib.contextmanager
def rule(fn):
    """Rebind the STUCK rule used by every m12_28 function."""
    m28.stuck_rule = fn
    try:
        yield
    finally:
        m28.stuck_rule = VAR_RULE


# ----------------------------------------------------------------------------- grid metrics (m12_28 sections 4, 6)
def directions(dev):
    return {"A": m28.DIRECTIONS["A"]} if dev else m28.DIRECTIONS


def selection_rows(nodes, copies, ev, flags, prs, dev):
    rows, selected = [], {}
    seeds = [17] if dev else m28.SEL_SEEDS
    for dname, (sn, _) in directions(dev).items():
        nd = nodes[sn]
        trm = nd["train"][:len(nd["g"][nd["train"]])] if dev else nd["train"]
        for grp, sens in m28.GROUPS.items():
            rs = [{"direction": dname, "set": "selection", "node": sn, "part": "TRAIN", "sensor_group": grp,
                   "W_h": w, "c": c, "pair": m28.pair_name(w, c), "seeds": ",".join(map(str, seeds)),
                   **m28.fs_stats(nd, flags[(sn, w, c)], trm, sens, dev),
                   **m28.event_stats(ev[ev["node"] == sn], copies, w, c, seeds, ["TRAIN"], sens)} for w, c in prs]
            s = m28.select(rs)
            selected[f"{dname}:{grp}"] = s or "NO_CANDIDATE"
            rows += rs
    return rows, selected


def evaluation_rows(nodes, copies, ev, flags, prs, health):
    rows = []
    for dname, (sn, on) in m28.DIRECTIONS.items():
        for setname, node, part, mask_key, parts in (("eval_same_node_test", sn, "TEST", "test", ["TEST"]),
                                                     ("eval_other_node_full", on, "FULL", None,
                                                      ["TRAIN", "TEST", "STRADDLE"])):
            nd = nodes[node]
            msk = nd[mask_key] if mask_key else np.ones(len(nd["g"]), dtype=bool)
            for grp, sens in m28.GROUPS.items():
                for w, c in prs:
                    rows.append({"direction": dname, "set": setname, "node": node, "part": part, "sensor_group": grp,
                                 "W_h": w, "c": c, "pair": m28.pair_name(w, c), "seeds": "41,53,67",
                                 **m28.fs_stats(nd, flags[(node, w, c)], msk, sens),
                                 **m28.event_stats(ev[ev["node"] == node], copies, w, c, m28.EVAL_SEEDS, parts, sens)})
    if not health:
        return rows, None
    hrows = []  # descriptive: health FAILED on CLEAN cells, whole node (m12_28 D4)
    for node, nd in nodes.items():
        qf = m28.placeholder_qflags(nd)
        for w, c in prs:
            h = m28.health_failed_clean(node, nd, qf, w, c)
            for grp, sens in m28.GROUPS.items():
                num = den = 0
                for s in sens:
                    clean = (nd["gl"][s].to_numpy() == "CLEAN") & nd["g"][s].notna().to_numpy()
                    num += int((h[s][clean] == "FAILED").sum())
                    den += int(clean.sum())
                hrows.append({"node": node, "sensor_group": grp, "W_h": w, "c": c,
                              "clean_health_failed_share": num / den if den else np.nan})
    return rows, pd.DataFrame(hrows)


def verdict_of(gm, selected):
    """m12_28 sections 4-5: a direction passes when its selected pair has FS <= 2 % and R24 >= 0.8 on both
    evaluation sets; CALIBRATED both, PARTIAL one, NOT_CALIBRATED none; final pair: larger W, then c = 1.0."""
    per = {}
    for grp in m28.GROUPS:
        per[grp] = {}
        for dname in m28.DIRECTIONS:
            s = selected[f"{dname}:{grp}"]
            if not isinstance(s, dict):
                per[grp][dname] = {"selected": "NO_CANDIDATE", "pass": False}
                continue
            e = gm[(gm["direction"] == dname) & (gm["sensor_group"] == grp) & (gm["set"] != "selection")
                   & (gm["W_h"] == s["W_h"]) & (gm["c"] == s["c"])]
            sets = {r["set"]: {"FS": r["FS"], "R24": r["R24"], "pass": bool(r["FS"] <= m28.FS_EVAL + m28.TOL
                                                                         and r["R24"] >= m28.R24_EVAL - m28.TOL)}
                    for r in e.to_dict("records")}
            per[grp][dname] = {"selected": s, "eval": sets, "pass": len(sets) == 2 and all(x["pass"] for x in sets.values())}
    a, b = per[m28.VERDICT_GROUP]["A"]["pass"], per[m28.VERDICT_GROUP]["B"]["pass"]
    v = "CALIBRATED" if a and b else ("PARTIAL" if a or b else "NOT_CALIBRATED")
    final = None
    if v != "NOT_CALIBRATED":
        ok = [per[m28.VERDICT_GROUP][d]["selected"] for d in ("A", "B") if per[m28.VERDICT_GROUP][d]["pass"]]
        ok.sort(key=lambda s: (-s["W_h"], -s["c"]))
        final = {"W_h": ok[0]["W_h"], "c": ok[0]["c"], "method": "exact"}
    lat = None
    if final:
        r = gm[(gm["sensor_group"] == m28.VERDICT_GROUP) & (gm["W_h"] == final["W_h"]) & (gm["c"] == final["c"])]
        lat = r[["direction", "set", "latency_median_h_d24"]].to_dict("records")
    return {"question": "Q30", "method": "exact", "sensor_group": m28.VERDICT_GROUP, "verdict": v, "final_pair": final,
            "directions": per[m28.VERDICT_GROUP], "temperature_descriptive": per["temperature"],
            "latency_median_h_d24_final_pair": lat,
            "rule": "m12_28 sections 4-5 unchanged; STUCK = rolling max == min of the non-NaN values (m12_30 section 1)"}


# ----------------------------------------------------------------------------- A1 (m12_28 addendum A1)
def a1_shares(prs, fn):
    """The m12_28 A1 table for rule fn: value_60 of the 6 m15_2 nodes (rule wsr, one site, x qc_scale), share of
    wsr_alarm bins flagged STUCK per case and in [b - 432, b] of the 4 case-B episodes (b = t_FS - 10 min).
    m12_28 a1_stuck_on_wsr cannot take the exact rule: its W1h c1 check asserts equality with the variance STUCK
    label of m15_2 (D3). This copy is checked against the m12_28 table with the variance rule (G5)."""
    tl = pd.read_parquet(m28.M152_TL, columns=["case", "rule", "site_id", "node_id", "timestamp", "value_60",
                                               "wsr_alarm", "quality_flag_60"])
    tl = tl[(tl["rule"] == "wsr") & (tl["site_id"] == tl["site_id"].min())].sort_values(["node_id", "timestamp"])
    ep = pd.read_csv(m28.M152_EP)
    ep = ep[ep["rule"] == "wsr"]
    scale = load_contract()["sensors"]["soil_moisture_60cm"]["qc_scale"]
    nodes = {n: g.reset_index(drop=True) for n, g in tl.groupby("node_id", sort=True)}
    on = {n: g["wsr_alarm"].to_numpy(bool) for n, g in nodes.items()}
    scopes = [(f"case_{c}_all_bins", c, [(n, slice(None)) for n in sorted(tl.loc[tl["case"] == c, "node_id"].unique())])
              for c in ("A", "B")]
    eps = []
    for r in ep.to_dict("records"):
        b = int(np.flatnonzero(nodes[r["node_id"]]["timestamp"] == pd.Timestamp(r["t_fs_utc"], tz="UTC") - GRID)[0])
        eps.append((r["node_id"], slice(b - 432, b + 1)))
        scopes.append((f"episode {r['node_id']} t_FS {r['t_fs_utc']}", "B", [eps[-1]]))
    scopes.append(("case_B_4_episode_windows", "B", eps))
    rows, superset = [], []
    for w, c in prs:
        st = {n: fn(g["value_60"].to_numpy(float) * scale, g["timestamp"], w, c) for n, g in nodes.items()}
        if (w, c) == (1, 1.0):  # every m15_2 STUCK label (variance, placeholder) is also flagged here
            superset += [bool(not ((g["quality_flag_60"].to_numpy(object) == "STUCK") & ~st[n]).any())
                         for n, g in nodes.items()]
        for scope, case, parts in scopes:
            o = sum(int(on[n][s].sum()) for n, s in parts)
            k = sum(int((on[n] & st[n])[s].sum()) for n, s in parts)
            nb = sum(len(on[n][s]) for n, s in parts)
            rows.append({"pair": m28.pair_name(w, c), "W_h": w, "c": c, "scope": scope, "case": case, "n_bins": nb,
                         "n_wsr_on": o, "n_wsr_on_stuck": k, "share_wsr_on_stuck": k / o if o else np.nan})
    return pd.DataFrame(rows).assign(rule="wsr", source=m28.M152_TL, provenance="SIMULATED_SENSOR"), superset


# ----------------------------------------------------------------------------- gates
SEQ = []


def mark(name):
    """D6: G3 compares execution order (a counter), not time.time(), whose ~15 ms resolution on Windows made
    selected_written == a1_start in official run 1 (D5). perf_counter_ns is kept for information."""
    m = {"seq": len(SEQ), "name": name, "perf_counter_ns": time.perf_counter_ns(), "unix": time.time()}
    SEQ.append(m)
    log(f"MARK {m['seq']} {name}")
    return m


G3_LOG_MARKS = {"selected_written": "SELECTED written", "a1_start": "A1 start", "evaluation_start": "evaluation start"}


def recheck_g3():
    """D6 applied to official run 1 (D5) without re-running anything: the order of its run log lines (the log is
    appended in execution order) is the sequence. The original G3 result is kept; the recheck is added beside it."""
    lines = open(os.path.join(OUT, P + "run_log.txt"), encoding="utf-8").read().splitlines()
    seq = {k: next(i + 1 for i, l in enumerate(lines) if v in l) for k, v in G3_LOG_MARKS.items()}
    ok = seq["selected_written"] < seq["a1_start"] and seq["selected_written"] < seq["evaluation_start"]
    path = os.path.join(OUT, P + "gate_result.json")
    gr = json.load(open(path, encoding="utf-8"))
    g3 = next(g for g in gr["gates"] if g["gate_id"].startswith("G3"))
    if "recheck_D6" in g3:
        raise SystemExit("G3 already rechecked")
    g3["status_original_run"] = g3["status"]
    g3["recheck_D6"] = {"status": "PASS" if ok else "FAIL", "log_line_numbers": seq,
                        "source": os.path.join(OUT, P + "run_log.txt"),
                        "rule": "line number of 'SELECTED written' < 'A1 start' and < 'evaluation start' (D6); "
                                "original status kept (time.time() equal, D5)"}
    others = all(g["status"] in ("PASS", "NOT_APPLICABLE") for g in gr["gates"] if g is not g3)
    gr["overall_status_original_run"] = gr["overall_status"]
    gr["overall_status_after_D6"] = "PASS" if others and ok else "FAIL"
    m28.write_text(path, jdump(gr, indent=2) + "\n")
    print(f"G3 recheck (D6): {g3['recheck_D6']['status']} {seq}; original {g3['status_original_run']}; "
          f"overall after D6 {gr['overall_status_after_D6']}")


def gate_g1():
    ok, rows = m28.gate_g1()
    for f in ("m12_28_selected.json", "m12_28_grid_metrics.csv", "m12_28_events_placed.csv",
              "m12_28_m15_2_stuck_on_wsr.csv"):  # m12_28 has no manifest: mirror = results/m12_28 (as m15_2 D2)
        rows.append({"file": f"{M128}/{f}", "observed": sha256(f"{M128}/{f}"),
                     "expected": sha256(f"results/m12_28/{f}") if os.path.exists(f"results/m12_28/{f}") else None})
    man = json.load(open(M152_MANIFEST, encoding="utf-8"))["files"]
    for f in ("m15_2_fused_timeline.parquet", "m15_2_episode_levels.csv", "m15_2_wsr_health.csv"):
        rows.append({"file": f"artifacts/results/m15_2/{f}", "observed": sha256(f"artifacts/results/m15_2/{f}"),
                     "expected": man[f]["sha256"]})
    for r in rows:
        r["pass"] = r["observed"] == r["expected"]
    return all(r["pass"] for r in rows), rows


def gate_g4(nodes, prs, dev):
    """Script exact rule = src check_stuck_sensor(method="exact", min_coverage=c) at every pair; default call =
    method "variance", min_coverage 1.0 = the m12_28 rule; exactly constant windows not flagged by exact = 0."""
    rows = []
    for node, nd in nodes.items():
        g = nd["g"][nd["train"]] if dev else nd["g"]
        for s in m28.SENSORS:
            x = m28.qc_units(g[s], s)
            ser = pd.Series(x, index=g.index)
            for w, c in prs:
                W = pd.Timedelta(hours=w)
                mine = exact_rule(x, g.index, w, c)
                ref = check_stuck_sensor(ser, GRID, W, min_coverage=c, method="exact").to_numpy()
                row = {"node": node, "sensor": s, "W_h": w, "c": c, "n_bins": len(x), "n_exact_script": int(mine.sum()),
                       "n_exact_src": int(ref.sum()), "n_differ_exact": int((mine != ref).sum())}
                if c == 1.0:
                    dflt = check_stuck_sensor(ser, GRID, W).to_numpy()
                    var = check_stuck_sensor(ser, GRID, W, min_coverage=1.0, method="variance").to_numpy()
                    ex = m28.exact_equal(x, w)
                    row.update({"n_default": int(dflt.sum()), "n_differ_default_vs_variance": int((dflt != var).sum()),
                                "n_differ_default_vs_m12_28_rule": int((dflt != VAR_RULE(x, g.index, w, 1.0)).sum()),
                                "n_exact_equal_windows": int(ex.sum()),
                                "n_exact_equal_not_flagged_exact": int((ex & ~mine).sum()),
                                "n_exact_equal_not_flagged_variance": int((ex & ~dflt).sum())})
                rows.append(row)
    df = pd.DataFrame(rows)
    ok = bool((df["n_differ_exact"] == 0).all() and (df["n_differ_default_vs_variance"].fillna(0) == 0).all()
              and (df["n_differ_default_vs_m12_28_rule"].fillna(0) == 0).all()
              and (df["n_exact_equal_not_flagged_exact"].fillna(0) == 0).all())
    return ok, df


def gate_g5(gm_var, a1_var, ref_path=f"{M128}/m12_28_grid_metrics.csv"):
    """Variance rule through this script = m12_28_grid_metrics.csv (FS, R24, every pair and set) and = the m12_28 A1
    table (counts), to <= 1e-12. Dev: the grid of an m12_28 --stage dev run (same code, same subset), no A1."""
    ref = pd.read_csv(ref_path)
    key = ["direction", "set", "sensor_group", "W_h", "c"]
    m = ref.merge(gm_var, on=key, suffixes=("_m12_28", "_m12_30"), how="outer", indicator=True)
    d = {f: float(np.nanmax(np.abs(m[f"{f}_m12_28"] - m[f"{f}_m12_30"]))) for f in ("FS", "R24")}
    nan_same = all(bool((m[f"{f}_m12_28"].isna() == m[f"{f}_m12_30"].isna()).all()) for f in ("FS", "R24"))
    a1_same, n_a1 = True, 0
    if a1_var is not None:
        ra = pd.read_csv(f"{M128}/m12_28_m15_2_stuck_on_wsr.csv")
        n_a1 = len(ra)
        ma = ra.merge(a1_var, on=["pair", "scope"], suffixes=("_m12_28", "_m12_30"), how="outer", indicator=True)
        a1_same = bool((ma["_merge"] == "both").all() and all((ma[f"{f}_m12_28"] == ma[f"{f}_m12_30"]).all()
                                                              for f in ("n_bins", "n_wsr_on", "n_wsr_on_stuck")))
    ok = bool((m["_merge"] == "both").all() and len(m) == len(ref) and nan_same and max(d.values()) <= 1e-12 and a1_same)
    return ok, {"rows_m12_28": len(ref), "rows_matched": int((m["_merge"] == "both").sum()), "max_abs_diff": d,
                "nan_pattern_equal": nan_same, "reference": ref_path, "a1_rows": n_a1, "a1_counts_equal": a1_same}


def gate_g6(snap):
    r = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q"], capture_output=True, text=True)
    changed = git("diff", "--name-only", "main", "--", *PROTECTED)
    same = thresholds_mod.PLACEHOLDER_UNCALIBRATED == snap
    ok = r.returncode == 0 and not changed and same
    return ok, {"pytest_returncode": r.returncode, "pytest_summary": (r.stdout.strip().splitlines() or [""])[-1],
                "protected_changed_vs_main": changed or "none", "placeholder_unchanged": bool(same)}


# ----------------------------------------------------------------------------- main
def main(stage, out=None, g5_ref=None):
    global OUT
    dev = stage == "dev"
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    m28.OUT, m28.P = OUT, P  # every m12_28 writer now writes results/m12_30/m12_30_*
    t0 = time.time()
    snap = m28.placeholder_snapshot()
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m12_30 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; "
        f"src/tests uncommitted changes: {'yes' if git('status', '--porcelain', '--', 'src', 'tests') else 'none'}")
    gates = []
    ok1, g1 = gate_g1()
    gates.append({"gate_id": "G1_SHA256", "status": "PASS" if ok1 else "FAIL", "observed": g1})
    log(f"G1 {'PASS' if ok1 else 'FAIL'}: {sum(r['pass'] for r in g1)}/{len(g1)} files")
    if not ok1:
        raise SystemExit("G1 FAIL: input SHA256 mismatch: stop")

    nodes = m28.load_nodes()
    if dev:
        nodes = {"Node1": nodes["Node1"]}
    prs = m28.pairs(dev)
    seeds_by_node = {"Node1": [17]} if dev else {n: m28.tb.SEEDS for n in nodes}

    ok4, g4 = gate_g4(nodes, prs, dev)
    gates.append({"gate_id": "G4_RULE_EQUALS_SRC", "status": "PASS" if ok4 else "FAIL",
                  "observed": {"n_differ_exact": int(g4["n_differ_exact"].sum()),
                               "n_differ_default_vs_variance": int(g4["n_differ_default_vs_variance"].sum()),
                               "n_differ_default_vs_m12_28_rule": int(g4["n_differ_default_vs_m12_28_rule"].sum()),
                               "n_exact_equal_windows": int(g4["n_exact_equal_windows"].sum()),
                               "n_exact_equal_not_flagged_exact": int(g4["n_exact_equal_not_flagged_exact"].sum()),
                               "n_exact_equal_not_flagged_variance": int(g4["n_exact_equal_not_flagged_variance"].sum()),
                               "rows": g4.to_dict("records")}})
    log(f"G4 {gates[-1]['status']}: {jdump({k: v for k, v in gates[-1]['observed'].items() if k != 'rows'})}")

    ok2, o2, copies, ev = m28.gate_g2(nodes, seeds_by_node, dev)
    if not dev:  # same seeds, same function -> the m12_28 event table
        ref = pd.read_csv(f"{M128}/m12_28_events_placed.csv")
        mine = pd.read_csv(io.StringIO(ev.to_csv(index=False, lineterminator="\n")))
        o2["equals_m12_28_events_placed"] = bool(mine.equals(ref))
        ok2 = ok2 and o2["equals_m12_28_events_placed"]
    gates.append({"gate_id": "G2_INJECTION_REPRODUCIBLE", "status": "PASS" if ok2 else "FAIL", "observed": o2})
    log(f"G2 {'PASS' if ok2 else 'FAIL'}: {jdump(o2)}")
    m28.write_csv(ev, "events_placed.csv")

    # ---- selection (exact rule, TRAIN of the selection node)
    with rule(exact_rule):
        flags = m28.base_flags(nodes, prs, dev)
        sel_rows, selected = selection_rows(nodes, copies, ev, flags, prs, dev)
    sel_path = os.path.join(OUT, P + "selected.json")
    m28.write_text(sel_path, jdump({"stage": stage, "method": "exact", "selected": selected,
                                    "rule": "FS <= 1 % on TRAIN, then max R24 (mean over seeds 17, 29), ties smaller W "
                                            "then c = 1.0 (m12_28 section 4)",
                                    "written_utc": datetime.now(timezone.utc).isoformat()}, indent=2) + "\n")
    t_sel = mark("selected_written")
    log(f"SELECTED written {sel_path}: {jdump(selected)}")

    # ---- A1, evaluation (after the selection file)
    t_a1 = t_eval = None
    if not dev:
        t_a1 = mark("a1_start")
        log("A1 start (m15_2 value_60, rule wsr, exact)")
        a1, sup = a1_shares(prs, exact_rule)
        if not all(sup):
            raise SystemExit(f"A1: exact misses m15_2 STUCK labels at W1h c1: {sup}")
        m28.write_csv(a1, "m15_2_stuck_on_wsr.csv")
        log(f"A1 done: {len(a1)} rows; exact W1h c1 covers every m15_2 STUCK label ({len(sup)} nodes)")
        t_eval = mark("evaluation_start")
        log("evaluation start")
        with rule(exact_rule):
            eval_rows, hdf = evaluation_rows(nodes, copies, ev, flags, prs, health=True)
    gm = pd.DataFrame(sel_rows + (eval_rows if not dev else []))
    if not dev:
        gm = gm.merge(hdf, on=["node", "sensor_group", "W_h", "c"], how="left")
        gm["selected"] = [isinstance(selected.get(f"{d}:{g}"), dict)
                          and (w, c) == (selected[f"{d}:{g}"]["W_h"], selected[f"{d}:{g}"]["c"])
                          for d, g, w, c in zip(gm["direction"], gm["sensor_group"], gm["W_h"], gm["c"])]
    gm = gm.assign(method="exact", provenance=f"{m28.PROV_RAW} (FS, original grid); {m28.PROV_INJ} (R, injected copies)")
    m28.write_csv(gm, "grid_metrics.csv")
    ok3 = dev or (t_sel["seq"] < t_a1["seq"] and t_sel["seq"] < t_eval["seq"])  # D6: execution order, not clock
    gates.append({"gate_id": "G3_SELECTION_BEFORE_EVALUATION_AND_A1", "status": "PASS" if ok3 else "FAIL",
                  "observed": {"selected_written": t_sel, "a1_start": t_a1, "evaluation_start": t_eval,
                               "rule": "sequence number of selected.json written (fsynced) < A1 start and < "
                                       "evaluation start (D6)"}})
    log(f"G3 {gates[-1]['status']}")

    verdict = None
    if not dev:
        verdict = verdict_of(gm, selected)
        m28.write_text(os.path.join(OUT, P + "verdict.json"), jdump(verdict, indent=2) + "\n")
        log(f"Q30: {verdict['verdict']}; final {verdict['final_pair']}; per direction "
            f"{jdump({d: [x['selected'], x['pass']] for d, x in verdict['directions'].items()})}")

    # ---- G5: the variance rule through this script reproduces m12_28 (after the exact results)
    if dev and not g5_ref:
        raise SystemExit("--stage dev needs --g5-ref <grid_metrics.csv of an m12_28 --stage dev run>")
    with rule(VAR_RULE):
        fv = m28.base_flags(nodes, prs, dev)
        sv, _ = selection_rows(nodes, copies, ev, fv, prs, dev)
        evv = [] if dev else evaluation_rows(nodes, copies, ev, fv, prs, health=False)[0]
    a1v = None if dev else a1_shares(prs, VAR_RULE)[0]
    cols = ["direction", "set", "sensor_group", "W_h", "c", "FS", "R24"]
    ok5, o5 = gate_g5(pd.DataFrame(sv + evv)[cols], a1v, *([g5_ref] if dev else []))
    gates.append({"gate_id": "G5_REPRODUCES_M12_28", "status": "PASS" if ok5 else "FAIL", "observed": o5})
    log(f"G5 {gates[-1]['status']}: {jdump(o5)}")

    ok6, o6 = gate_g6(snap)
    gates.append({"gate_id": "G6_TESTS_PLACEHOLDER", "status": "PASS" if ok6 else "FAIL", "observed": o6})
    log(f"G6 {gates[-1]['status']}: {jdump(o6)}")

    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] in ("PASS", "NOT_APPLICABLE") for g in gates) else "FAIL"
    m28.write_text(os.path.join(OUT, P + "gate_result.json"),
                   jdump({"task": "m12_30", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                          "deviations_commit": dev_commit, "gates": gates,
                          "verdict": verdict and {k: verdict[k] for k in ("verdict", "final_pair")}}, indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "pyarrow")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t0, 1)}
    m28.write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "method": "exact", "pairs": [m28.pair_name(w, c) for w, c in prs], "d_h": m28.D_H,
           "n_events_max": m28.N_EVENTS, "gap_bins": m28.GAP_BINS, "seeds_selection": m28.SEL_SEEDS,
           "seeds_evaluation": m28.EVAL_SEEDS, "directions": m28.DIRECTIONS, "fs_select": m28.FS_SEL,
           "fs_eval": m28.FS_EVAL, "r24_eval": m28.R24_EVAL, "split": m28.SPLIT,
           "imported": "experiments/iot/m12/run_m12_28_stuck_calibration.py (stuck_rule rebound)",
           "inputs": {k: v for k, v in m28.tb.INPUTS.items()}, "provenance": {"original": m28.PROV_RAW,
                                                                              "injected": m28.PROV_INJ}}
    m28.write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log(f"m12_30 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t0:.0f} s")
    m28.write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(m28.LOG) + "\n")


# ----------------------------------------------------------------------------- S1 and A2 with a dict (plan section 3)
def with_dict(stage, cal, label, out=None, quiet=False):
    """m12_28 s1 / m15_2_rerun with dict cal: they import CALIBRATED_THIRD_PARTY_M12_28 from thresholds.py by name, so
    that name is bound to cal for the call only (thresholds.py is not changed); their label of the calibrated pass is
    rewritten to `label` in the written CSV (D3)."""
    m28.OUT, m28.P = out or OUT, P
    had = hasattr(thresholds_mod, "CALIBRATED_THIRD_PARTY_M12_28")
    old = getattr(thresholds_mod, "CALIBRATED_THIRD_PARTY_M12_28", None)
    thresholds_mod.CALIBRATED_THIRD_PARTY_M12_28 = cal
    try:
        with contextlib.redirect_stdout(io.StringIO()) if quiet else contextlib.nullcontext():
            (m28.s1 if stage == "s1" else m28.m15_2_rerun)()
    finally:
        if had:
            thresholds_mod.CALIBRATED_THIRD_PARTY_M12_28 = old
        else:
            del thresholds_mod.CALIBRATED_THIRD_PARTY_M12_28
    files = ["s1_fusion.csv"] if stage == "s1" else ["m15_2_rerun.csv", "m15_2_episodes.csv"]
    for f in files:
        p = os.path.join(m28.OUT, P + f)
        df = pd.read_csv(p)
        df["thresholds"] = df["thresholds"].replace("CALIBRATED_THIRD_PARTY_M12_28", label)
        df.assign(stuck_method=cal.get("stuck_method", "variance")).to_csv(p, index=False, lineterminator="\n")
    return [os.path.join(m28.OUT, P + f) for f in files]


def dev_dict_check(out):
    """Plan section 3: one code-path run of s1 and m15_2 on a dummy dict (W 6 h, c 1.0, exact); outputs not read."""
    import copy
    cal = {**copy.deepcopy(thresholds_mod.PLACEHOLDER_UNCALIBRATED), "status": "DUMMY_DEV_M12_30",
           "stuck_window": pd.Timedelta(hours=6), "stuck_min_coverage": 1.0, "stuck_method": "exact"}
    for st in ("s1", "m15_2"):
        t = time.time()
        files = with_dict(st, cal, "DUMMY_DEV_M12_30", out=out, quiet=True)
        for f in files:
            os.remove(f)
        print(f"dev code path {st}: OK in {time.time() - t:.0f} s (placeholder pass equals m15_1/m15_2; outputs deleted)")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m12_30/m12_30_report.md first")
    dst = "artifacts/results/m12_30"
    os.makedirs(dst, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    for f in files:
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files)} files to {dst}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "dev_dict", "official", "recheck_g3", "s1", "m15_2"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--mirror", action="store_true")
    ap.add_argument("--g5-ref", default=None)
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage in ("dev", "dev_dict"):
        if not a.out:
            raise SystemExit("--stage dev needs --out outside results/")
        main("dev", a.out, a.g5_ref) if a.stage == "dev" else dev_dict_check(a.out)
    elif a.stage == "official":
        main("official")
    elif a.stage == "recheck_g3":
        recheck_g3()
    elif a.stage in ("s1", "m15_2"):
        cal = getattr(thresholds_mod, DICT_NAME, None)
        if cal is None:
            raise SystemExit(f"{DICT_NAME} not in thresholds.py: only after CALIBRATED or PARTIAL (plan section 3)")
        with_dict(a.stage, cal, DICT_NAME)
    else:
        ap.error("--stage or --mirror")
