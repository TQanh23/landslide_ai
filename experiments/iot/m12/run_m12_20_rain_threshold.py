"""m12_20: cumulative-rain threshold W0 (72 h sum of the node's own rain channel) next to W1 and W2, Markov (m12_8
nodes) and GPM (m12_10 nodes, triangle split), threshold selected on VAL with the m12_8 rule, Q2'-style rule W0 vs W1.

Plan: artifacts/decisions/m12_20_plan.md (post hoc, review of paper 168ab05). Nodes, H, scores, threshold rule and
scoring are imported unchanged from m12_7/m12_8/m12_10; W1/W2 thresholds are re-selected exactly as m12_19 at k = 1.
Every node, event and alarm is SIMULATED_SENSOR; GPM rain is HISTORICAL_REMOTE_SENSING. No operational claim.

Run from the repo root: python experiments/iot/m12/run_m12_20_rain_threshold.py   (then --mirror)
"""
import json
import os
import platform
import shutil
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_7_forecast_warning as m7  # noqa: E402
import run_m12_8_relative_warning as m8  # noqa: E402
import run_m12_10_vn_rain as m10  # noqa: E402

OUT = "results/m12_20"
P = "m12_20_"
PLAN = "artifacts/decisions/m12_20_plan.md"
A = "artifacts/results"
GROUPS = m8.TEST_GROUPS
PROV = m7.PROV_SIM
RS = {"markov": m10.RS_MARKOV, "gpm": m10.RS_GPM}
WIN = {"W0": 432, "W0_24": 144}  # 72 h (verdict), 24 h (descriptive)
GRID = {"W0": np.arange(5, 301, 5, dtype=float), "W0_24": np.arange(2, 151, 2, dtype=float)}
LOG = []


def log(msg):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}"
    LOG.append(line)
    print(line, flush=True)


def mm_hat(raindrop):
    """Plan: invert raindrop = clip(round(5 + 20 mm), 1, 100) on wet bins; 0 on dry bins; lost bins (NaN) -> 0 mm."""
    r = np.nan_to_num(np.asarray(raindrop, dtype=float), nan=0.0)
    return np.where(r > 0, np.maximum(r - 5.0, 0.0) / 20.0, 0.0)


def w0_score(nd, win):
    c = np.r_[0.0, np.cumsum(mm_hat(nd["raindrop"]))]
    t = np.arange(nd["n"])
    return c[t + 1] - c[np.maximum(t + 1 - win, 0)]


def select_w0(val, sc, ev, det):
    cand = [(float(r), m8.aggregate_rel(*m8.run_rel(val, sc, ev, det, r))) for r in GRID[det]]
    best, nf = m8.pick(cand, lambda ag: ag["fa_per_30d"] <= m8.FA_MAX and ag["fa_time_frac"] <= m8.FA_TIME_MAX)
    return best[0], nf, best[1]


def verdict(ev_by, agg, a, b):
    """m8.q2p_verdict logic with a in place of W2."""
    per = {}
    for grp in GROUPS:
        d = m8.paired(ev_by[(grp, a)], ev_by[(grp, b)])
        x, y = agg[(grp, a)], agg[(grp, b)]
        row = {"n_paired": len(d), "median_diff_h": float(np.median(d)) if len(d) else None, "ci95_h": m8.bootstrap_ci(d)}
        if len(d) < m8.MIN_PAIRED:
            per[grp] = {**row, "evaluable": False}
            continue
        lead_ok = row["median_diff_h"] >= m8.LEAD_MIN
        det_ok = x["detection_rate"] >= y["detection_rate"]
        fa_ok = x["fa_per_30d"] <= y["fa_per_30d"] + m8.FA_TOL and x["fa_time_frac"] <= y["fa_time_frac"] + m8.FA_TIME_TOL
        per[grp] = {**row, "evaluable": True, "lead_ok": bool(lead_ok), "detection_ok": bool(det_ok),
                    "fa_ok": bool(fa_ok), "all_ok": bool(lead_ok and det_ok and fa_ok)}
    if not all(v["evaluable"] for v in per.values()):
        v = "NOT_EVALUABLE"
    else:
        v = f"{a}_EARLIER" if all(v["all_ok"] for v in per.values()) else f"{a}_NOT_EARLIER"
    return {"groups": per, "verdict": v}


def main():
    t0 = time.time()
    gates = []
    log(f"m12_20 start; plan commit {m8.git('log', '-1', '--format=%h', '--', PLAN)}")
    m7.forecast_eval = m8.forbidden
    obs = {k: m7.tb.sha256(os.path.join(m7.tb.RAW, f)) for k, (f, _) in m7.tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in m7.tb.INPUTS.items())
    gpm, _, gpm_ok = m10.load_gpm()
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)
    del real
    with open(m8.M7_SIM_CHECK, encoding="utf-8") as f:
        ref = json.load(f)["noise_ranges"]
    cur = json.loads(json.dumps(nr))
    nr_ok = cur.keys() == ref.keys() and all(np.allclose(np.asarray(cur[k], float), np.asarray(ref[k], float),
                                                         rtol=1e-12, atol=0) for k in cur)
    gates.append({"gate_id": "G1_INPUTS", "status": "PASS" if sha_ok and gpm_ok and nr_ok else "FAIL",
                  "observed": {"pukrongta_sha256_ok": sha_ok, "gpm_ok": gpm_ok, "noise_ranges_equal_m12_7_rtol1e-12": nr_ok}})
    if gates[-1]["status"] != "PASS":
        raise SystemExit("G1 FAIL")

    sets = m8.NODE_SETS
    sims = m8.generate(sets, nr)
    years = {"VAL": m10.VAL_YEARS, "TEST_IN": m10.TEST_YEARS, "TEST_OUT": m10.TEST_YEARS}
    wins = {r["node_id"]: r for r in m10.rain_windows(sets, years).to_dict("records")}
    vn, _ = m10.generate_vn(sets, nr, wins, gpm, "triangle")
    train = [s for s in sims if s["group"] == "TRAIN"]
    models, _ = m7.fit_models([m7.pairs(s, m8.H6, np.ones(s["n"], dtype=bool))[:2] for s in train])
    model60 = models[2]

    # ---- G3 rain estimate: mm_hat vs the simulator rain input on non-lost bins
    errs = []
    for s in vn:
        ok = ~np.isnan(s["raindrop"])
        errs.append(np.abs(mm_hat(s["raindrop"])[ok] - np.minimum(s["rain_input"][:s["n"]][ok], 4.75)).max(initial=0))
    for s in sims:
        if s["group"] == "TRAIN":
            continue
        tw = m10.simulate_node_vn(s["i"], s["seed_base"], nr)  # same seed, Markov rain, keeps rain_input (m12_10 G2a)
        assert np.array_equal(np.nan_to_num(tw["raindrop"], nan=-1), np.nan_to_num(s["raindrop"], nan=-1))
        ok = ~np.isnan(s["raindrop"])
        errs.append(np.abs(mm_hat(s["raindrop"])[ok] - np.minimum(tw["rain_input"][:s["n"]][ok], 4.75)).max(initial=0))
    g3 = float(max(errs))
    gates.append({"gate_id": "G3_RAIN_ESTIMATE", "status": "PASS" if g3 <= 0.025 + 1e-12 else "FAIL",
                  "observed": {"max_abs_error_mm": g3, "n_nodes": len(errs)}})
    log(f"G3 max |mm_hat - rain| = {g3:.4f} mm over {len(errs)} nodes")

    data = {}
    for rain, nodes in (("markov", [s for s in sims if s["group"] != "TRAIN"]), ("gpm", vn)):
        ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in nodes}
        sc = {}
        for s in nodes:
            sc[s["node"]] = m8.rel_scores(s, model60)[0]
            for det, w in WIN.items():
                sc[s["node"]][det] = w0_score(s, w)
        data[rain] = {"val": [s for s in nodes if s["group"] == "VAL"],
                      "test": [s for s in nodes if s["group"] in GROUPS], "ev": ev, "sc": sc}

    # ---- thresholds on VAL, written before any TEST evaluation (G4)
    os.makedirs(OUT, exist_ok=True)
    thr = {}
    for rain in ("markov", "gpm"):
        d = data[rain]
        ch, _ = m8.select_thresholds(d["val"], d["sc"], d["ev"])
        thr[rain] = {det: ch[det]["threshold"] for det in ("W1", "W2", "W2b", "W3")}
        thr[rain]["no_feasible"] = {det: ch[det]["no_feasible"] for det in ("W1", "W2")}
        for det in WIN:
            r, nf, valag = select_w0(d["val"], d["sc"], d["ev"], det)
            thr[rain][det] = r
            thr[rain]["no_feasible"][det] = nf
            thr[rain][f"{det}_val"] = {k: valag[k] for k in ("detection_rate", "lead_h_median", "fa_per_30d", "fa_time_frac")}
    with open(os.path.join(OUT, P + "thresholds.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(thr, f, indent=2, default=float)
        f.write("\n")
    log("thresholds written (G4 checkpoint): " + json.dumps({r: {k: v[k] for k in ("W1", "W2", "W0", "W0_24")} for r, v in thr.items()}))

    # ---- TEST
    log("TEST evaluation starts")
    rows, frows = [], []
    for rain, tset, src in (("markov", "M", "markov"), ("gpm", "QV1", "markov"), ("gpm", "QV2", "gpm")):
        d = data[rain]
        t = {det: thr[src][det] for det in ("W1", "W2", "W0", "W0_24")}
        ev_by, agg = {}, {}
        for grp in GROUPS:
            nodes = [s for s in d["test"] if s["group"] == grp]
            for det in t:
                er, nrows = m8.run_rel(nodes, d["sc"], d["ev"], det, t[det])
                ev_by[(grp, det)], agg[(grp, det)] = er, m8.aggregate_rel(er, nrows)
                rows.append({"part": "warning", "rain": rain, "threshold_set": tset, "group": grp, "detector": det,
                             "threshold": t[det], **agg[(grp, det)]})
            # failure target (descriptive), m12_7 rules as W3
            for det in ("W0", "W1", "W2"):
                ag = m7.aggregate(m7.run_detector(nodes, d["sc"], det, t[det]))
                frows.append({"rain": rain, "threshold_set": tset, "group": grp, "detector": det, "threshold": t[det],
                              **{k: ag[k] for k in ("n_failed", "n_detected", "detection_rate", "lead_h_median")}})
        for a, b in (("W0", "W1"), ("W2", "W0"), ("W0_24", "W1")):
            q = verdict(ev_by, agg, a, b)
            for grp in GROUPS:
                g = q["groups"][grp]
                rows.append({"part": "paired", "rain": rain, "threshold_set": tset, "group": grp, "detector": f"{a}_vs_{b}",
                             "n_paired": g["n_paired"], "median_diff_h": g["median_diff_h"],
                             "ci_lo": g["ci95_h"][0], "ci_hi": g["ci95_h"][1], "lead_ok": g.get("lead_ok"),
                             "detection_ok": g.get("detection_ok"), "fa_ok": g.get("fa_ok"), "all_ok": g.get("all_ok"),
                             "verdict": q["verdict"], "role": "verdict" if (a, b) == ("W0", "W1") else "descriptive"})
    summ = pd.DataFrame(rows)
    summ["provenance"] = PROV
    summ["rain_source"] = summ["rain"].map(RS)
    summ.to_csv(os.path.join(OUT, P + "warning_summary.csv"), index=False, lineterminator="\n")
    fdf = pd.DataFrame(frows)
    fdf["provenance"] = PROV
    fdf.to_csv(os.path.join(OUT, P + "failure_descriptive.csv"), index=False, lineterminator="\n")

    # ---- G2: W1 equals m12_19 at k = 1
    s19 = pd.read_csv(f"{A}/m12_19/m12_19_warning_summary.csv")
    s19 = s19[(s19["k_bins"] == 1) & (s19["part"] == "warning") & (s19["detector"] == "W1")]
    mine = summ[(summ["part"] == "warning") & (summ["detector"] == "W1")]
    m = s19.merge(mine, on=["rain", "threshold_set", "group"], suffixes=("_19", ""))
    g2 = bool(len(m) == 6 and (m["n_detected_19"] == m["n_detected"]).all() and (m["n_false_alarms_19"] == m["n_false_alarms"]).all()
              and (m["threshold_19"] == m["threshold"]).all())
    gates.append({"gate_id": "G2_W1_EQUALS_M12_19", "status": "PASS" if g2 else "FAIL", "observed": {"rows_compared": len(m)}})
    gates.append({"gate_id": "G4_THRESHOLDS_BEFORE_TEST", "status": "PASS" if any(
        "thresholds written" in x for x in LOG[:LOG.index(next(x for x in LOG if "TEST evaluation starts" in x))]) else "FAIL"})
    log(f"gates: {json.dumps({g['gate_id']: g['status'] for g in gates})}")
    with open(os.path.join(OUT, P + "gate_result.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"milestone": "m12_20", "overall": "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL",
                   "gates": gates}, f, indent=2, default=str)
        f.write("\n")
    import sklearn
    with open(os.path.join(OUT, P + "environment.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                   "scikit_learn": sklearn.__version__, "runtime_s": round(time.time() - t0, 1),
                   "git_head": m8.git("rev-parse", "--short", "HEAD")}, f, indent=2)
        f.write("\n")
    report(summ, fdf, thr, gates)
    with open(os.path.join(OUT, P + "run_log.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(LOG) + "\n")


def report(summ, fdf, thr, gates):
    w = summ[summ["part"] == "warning"]
    pr = summ[summ["part"] == "paired"]
    lines = ["# m12_20 report: cumulative-rain threshold W0 next to W1 and W2", "",
             "Post hoc (plan `artifacts/decisions/m12_20_plan.md`). SIMULATED_SENSOR nodes; GPM rain "
             "HISTORICAL_REMOTE_SENSING. Experimental prototype; no operational claim. The danger state is defined on "
             "simulated 60 cm moisture, so W1/W2 have a structural advantage over W0.", "",
             f"Gates: {', '.join(g['gate_id'] + ' ' + g['status'] for g in gates)}.", "",
             "Thresholds (VAL): " + "; ".join(f"{r}: W1 {v['W1']:g}, W2 {v['W2']:g}, W0 {v['W0']:g} mm/72 h, "
                                             f"W0_24 {v['W0_24']:g} mm/24 h (no_feasible {v['no_feasible']})" for r, v in thr.items()), "",
             "## Danger-state target", "",
             "| Rain, thresholds | Group | Detector | Detected | Median lead (h) | FA/30 d | FA time |", "|---|---|---|---|---|---|---|"]
    for _, r in w.iterrows():
        lines.append(f"| {r['rain']} {r['threshold_set']} | {r['group']} | {r['detector']} | {r['n_detected']}/{r['n_events']} | "
                     f"{r['lead_h_median']:.2f} | {r['fa_per_30d']:.2f} | {r['fa_time_frac']:.3f} |")
    lines += ["", "## Paired comparisons", "", "| Rain, thresholds | Group | Pair | n | Median diff (h) | 95% CI | Group ok | Verdict | Role |",
              "|---|---|---|---|---|---|---|---|---|"]
    for _, r in pr.iterrows():
        md = "" if pd.isna(r["median_diff_h"]) else f"{r['median_diff_h']:.2f}"
        ci = "" if pd.isna(r["ci_lo"]) else f"[{r['ci_lo']:.2f}; {r['ci_hi']:.2f}]"
        lines.append(f"| {r['rain']} {r['threshold_set']} | {r['group']} | {r['detector']} | {r['n_paired']} | {md} | {ci} | "
                     f"{r['all_ok']} | {r['verdict']} | {r['role']} |")
    lines += ["", "## Failure target (descriptive, m12_7 rules)", "", "| Rain, thresholds | Group | Detector | Detected | Median lead (h) |",
              "|---|---|---|---|---|"]
    for _, r in fdf.iterrows():
        lines.append(f"| {r['rain']} {r['threshold_set']} | {r['group']} | {r['detector']} | {r['n_detected']}/{r['n_failed']} | "
                     f"{r['lead_h_median']:.1f} |")
    v = pr[(pr["detector"] == "W0_vs_W1")].drop_duplicates(["rain", "threshold_set"])
    earlier = [f"{a} {b}" for a, b, x in zip(v["rain"], v["threshold_set"], v["verdict"]) if x == "W0_EARLIER"]
    lines += ["", "## Reading (fixed in the plan)", "",
              ("W0 meets Q20 for: " + ", ".join(earlier) + ". A cumulative-rain threshold detects the danger state "
               "earlier than W1 in that case.") if earlier else
              "W0 is not earlier than W1 under either rain: a 72 h cumulative-rain threshold selected the same way was "
              "not earlier than W1.", ""]
    txt = "\n".join(lines) + "\n"
    with open(os.path.join(OUT, P + "report.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    print(txt)


def mirror():
    os.makedirs(f"{A}/m12_20", exist_ok=True)
    for fn in ("thresholds.json", "warning_summary.csv", "failure_descriptive.csv", "gate_result.json", "environment.json",
               "report.md", "run_log.txt"):
        shutil.copy2(f"{OUT}/{P}{fn}", f"{A}/m12_20/{P}{fn}")
    shutil.copy2(f"{OUT}/{P}gate_result.json", f"artifacts/gates/{P}gate_result.json")
    os.makedirs("reports", exist_ok=True)
    shutil.copy2(f"{OUT}/{P}report.md", f"reports/{P}report.md")


if __name__ == "__main__":
    mirror() if "--mirror" in sys.argv else main()
