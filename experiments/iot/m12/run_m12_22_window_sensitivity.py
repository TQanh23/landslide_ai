"""m12_22: W2-vs-W1 Q2' verdict across event-merge gap G in {12, 24, 48} h x detection-window end POST in {3, 6, 12} h,
thresholds fixed at the m12_20/m12_21 values, Markov (m12_8 nodes) and GPM (m12_10 nodes, triangle split).

Plan: artifacts/decisions/m12_22_plan.md (post hoc, review 28/10/2026 item 2.2). Only m8.MERGE_GAP and m8.POST change.
Every node, event and alarm is SIMULATED_SENSOR; GPM rain is HISTORICAL_REMOTE_SENSING. No operational claim.

Run from the repo root: python experiments/iot/m12/run_m12_22_window_sensitivity.py   (then --mirror)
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

OUT = "results/m12_22"
P = "m12_22_"
PLAN = "artifacts/decisions/m12_22_plan.md"
A = "artifacts/results"
GROUPS = m8.TEST_GROUPS
PROV = m7.PROV_SIM
GAPS_H = (12, 24, 48)
POSTS_H = (3, 6, 12)
DETS = ("W1", "W2")
LOG = []


def log(msg):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}"
    LOG.append(line)
    print(line, flush=True)


def main():
    t0 = time.time()
    gates = []
    log(f"m12_22 start; plan commit {m8.git('log', '-1', '--format=%h', '--', PLAN)}")
    m7.forecast_eval = m8.forbidden
    obs = {k: m7.tb.sha256(os.path.join(m7.tb.RAW, f)) for k, (f, _) in m7.tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in m7.tb.INPUTS.items())
    gpm, _, gpm_ok = m10.load_gpm()
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)
    del real
    gates.append({"gate_id": "G1_INPUTS", "status": "PASS" if sha_ok and gpm_ok else "FAIL",
                  "observed": {"pukrongta_sha256_ok": sha_ok, "gpm_ok": gpm_ok}})
    if gates[-1]["status"] != "PASS":
        raise SystemExit("G1 FAIL")
    with open(f"{A}/m12_20/m12_20_thresholds.json", encoding="utf-8") as f:
        t20 = json.load(f)
    thr = {r: {d: t20[r][d] for d in DETS} for r in ("markov", "gpm")}
    log(f"thresholds fixed (m12_20): {json.dumps(thr)}")

    sets = m8.NODE_SETS
    sims = m8.generate(sets, nr)
    years = {"VAL": m10.VAL_YEARS, "TEST_IN": m10.TEST_YEARS, "TEST_OUT": m10.TEST_YEARS}
    wins = {r["node_id"]: r for r in m10.rain_windows(sets, years).to_dict("records")}
    vn, _ = m10.generate_vn(sets, nr, wins, gpm, "triangle")
    train = [s for s in sims if s["group"] == "TRAIN"]
    models, _ = m7.fit_models([m7.pairs(s, m8.H6, np.ones(s["n"], dtype=bool))[:2] for s in train])
    model60 = models[2]
    data = {}
    for rain, nodes in (("markov", [s for s in sims if s["group"] != "TRAIN"]), ("gpm", vn)):
        test = [s for s in nodes if s["group"] in GROUPS]
        data[rain] = {"test": test, "sc": {s["node"]: m8.rel_scores(s, model60)[0] for s in test}}

    base_gap, base_post = m8.MERGE_GAP, m8.POST
    rows = []
    for g in GAPS_H:
        for po in POSTS_H:
            m8.MERGE_GAP, m8.POST = g * 6, po * 6
            for rain, tset, src in (("markov", "M", "markov"), ("gpm", "QV1", "markov"), ("gpm", "QV2", "gpm")):
                d = data[rain]
                ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in d["test"]}
                grp_rows = []
                for grp in GROUPS:
                    nodes = [s for s in d["test"] if s["group"] == grp]
                    er, ag = {}, {}
                    for det in DETS:
                        e, nrows = m8.run_rel(nodes, d["sc"], ev, det, thr[src][det])
                        er[det], ag[det] = e, m8.aggregate_rel(e, nrows)
                    dd = m8.paired(er["W2"], er["W1"])
                    x, y = ag["W2"], ag["W1"]
                    ok_n = len(dd) >= m8.MIN_PAIRED
                    med = float(np.median(dd)) if len(dd) else np.nan
                    lead_ok = ok_n and med >= m8.LEAD_MIN
                    det_ok = x["detection_rate"] >= y["detection_rate"]
                    fa_ok = (x["fa_per_30d"] <= y["fa_per_30d"] + m8.FA_TOL
                             and x["fa_time_frac"] <= y["fa_time_frac"] + m8.FA_TIME_TOL)
                    r = {"merge_gap_h": g, "post_h": po, "base": (g, po) == (24, 6), "rain": rain, "threshold_set": tset,
                         "group": grp, "evaluable": ok_n, "n_paired": len(dd), "median_diff_h": med,
                         "lead_ok": lead_ok, "detection_ok": det_ok, "fa_ok": fa_ok,
                         "group_ok": bool(lead_ok and det_ok and fa_ok)}
                    for det in DETS:
                        a = ag[det]
                        r.update({f"{det}_n_events": a["n_events"], f"{det}_n_detected": a["n_detected"],
                                  f"{det}_n_missed": a["n_events"] - a["n_detected"], f"{det}_n_fa": a["n_false_alarms"],
                                  f"{det}_fa_per_30d": a["fa_per_30d"], f"{det}_fa_time": a["fa_time_frac"],
                                  f"{det}_lead_h_median": a["lead_h_median"]})
                    grp_rows.append(r)
                ev_ok = all(r["evaluable"] for r in grp_rows)
                v = "NOT_EVALUABLE" if not ev_ok else ("W2_EARLIER" if all(r["group_ok"] for r in grp_rows) else "W2_NOT_EARLIER")
                for r in grp_rows:
                    r["verdict"] = v
                rows += grp_rows
    m8.MERGE_GAP, m8.POST = base_gap, base_post
    df = pd.DataFrame(rows)
    df["provenance"] = PROV
    os.makedirs(OUT, exist_ok=True)
    df.to_csv(os.path.join(OUT, P + "sensitivity.csv"), index=False, lineterminator="\n")

    c21 = pd.read_csv(f"{A}/m12_21/m12_21_episode_classes.csv")
    s21 = pd.read_csv(f"{A}/m12_21/m12_21_sensitivity.csv")
    b = df[df["base"]]
    ok = True
    for _, r in b.iterrows():
        for det in DETS:
            c = c21[(c21["rain"] == r["rain"]) & (c21["threshold_set"] == r["threshold_set"]) & (c21["group"] == r["group"])
                    & (c21["detector"] == det)].iloc[0]
            ok &= int(c["n_detected"]) == int(r[f"{det}_n_detected"]) and int(c["n_false_alarms_m8"]) == int(r[f"{det}_n_fa"])
        s = s21[(s21["rain"] == r["rain"]) & (s21["threshold_set"] == r["threshold_set"]) & (s21["group"] == r["group"])].iloc[0]
        ok &= s["verdict_original"] == r["verdict"]
    gates.append({"gate_id": "G2_BASE_EQUALS_M12_21", "status": "PASS" if ok else "FAIL", "observed": {"rows": len(b)}})
    log(f"gates: {json.dumps({g['gate_id']: g['status'] for g in gates})}")
    with open(os.path.join(OUT, P + "gate_result.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"milestone": "m12_22", "overall": "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL",
                   "gates": gates}, f, indent=2, default=str)
        f.write("\n")
    import sklearn
    with open(os.path.join(OUT, P + "environment.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                   "scikit_learn": sklearn.__version__, "runtime_s": round(time.time() - t0, 1),
                   "git_head": m8.git("rev-parse", "--short", "HEAD")}, f, indent=2)
        f.write("\n")
    report(df, gates)
    with open(os.path.join(OUT, P + "run_log.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(LOG) + "\n")


def report(df, gates):
    lines = ["# m12_22 report: W2-vs-W1 verdict across event-merge gap and detection window", "",
             "Post hoc (plan `artifacts/decisions/m12_22_plan.md`). Thresholds fixed at m12_20 values. SIMULATED_SENSOR "
             "nodes; GPM rain HISTORICAL_REMOTE_SENSING. Experimental prototype; no operational claim.", "",
             f"Gates: {', '.join(g['gate_id'] + ' ' + g['status'] for g in gates)}.", "",
             "| Gap (h) | POST (h) | Rain, thr | Group | Events | W1 det | W2 det | W1 FA/30 d | W2 FA/30 d | n | Median diff (h) | Group ok | Verdict |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        md = "" if pd.isna(r["median_diff_h"]) else f"{r['median_diff_h']:.2f}"
        lines.append(f"| {r['merge_gap_h']} | {r['post_h']} | {r['rain']} {r['threshold_set']} | {r['group']} | {r['W1_n_events']} | "
                     f"{r['W1_n_detected']} | {r['W2_n_detected']} | {r['W1_fa_per_30d']:.2f} | {r['W2_fa_per_30d']:.2f} | "
                     f"{r['n_paired']} | {md} | {r['group_ok']} | {r['verdict']} |")
    v = df.drop_duplicates(["merge_gap_h", "post_h", "rain", "threshold_set"])
    base = v[v["base"]].set_index(["rain", "threshold_set"])["verdict"]
    diff = [f"{r['merge_gap_h']} h/{r['post_h']} h {r['rain']} {r['threshold_set']}: {r['verdict']}"
            for _, r in v.iterrows() if r["verdict"] != base[(r["rain"], r["threshold_set"])]]
    lines += ["", "## Reading (fixed in the plan)", "",
              "Every configuration gives the base verdict in every set." if not diff else
              "Verdict differs from the base in: " + "; ".join(diff) + ".", ""]
    txt = "\n".join(lines) + "\n"
    with open(os.path.join(OUT, P + "report.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    print(txt)


def mirror():
    os.makedirs(f"{A}/m12_22", exist_ok=True)
    for fn in ("sensitivity.csv", "gate_result.json", "environment.json", "report.md", "run_log.txt"):
        shutil.copy2(f"{OUT}/{P}{fn}", f"{A}/m12_22/{P}{fn}")
    shutil.copy2(f"{OUT}/{P}gate_result.json", f"artifacts/gates/{P}gate_result.json")
    os.makedirs("reports", exist_ok=True)
    shutil.copy2(f"{OUT}/{P}report.md", f"reports/{P}report.md")


if __name__ == "__main__":
    mirror() if "--mirror" in sys.argv else main()
