"""m12_21: classify W1/W2 alarm episodes as DETECT / FA / MID_DANGER / MID_POST and recompute the Q2' FA condition
with FA' = FA + MID_POST (descriptive sensitivity), Markov (m12_8 nodes) and GPM (m12_10 nodes, triangle split).

Plan: artifacts/decisions/m12_21_plan.md (post hoc, review 28/10/2026 item 3.4). Nodes, scores, thresholds and scoring
as m12_20 (m12_19 at k = 1). Every node, event and alarm is SIMULATED_SENSOR; GPM rain is HISTORICAL_REMOTE_SENSING.
No operational claim.

Run from the repo root: python experiments/iot/m12/run_m12_21_mid_zone.py   (then --mirror)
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

OUT = "results/m12_21"
P = "m12_21_"
PLAN = "artifacts/decisions/m12_21_plan.md"
A = "artifacts/results"
GROUPS = m8.TEST_GROUPS
PROV = m7.PROV_SIM
RS = {"markov": m10.RS_MARKOV, "gpm": m10.RS_GPM}
DETS = ("W1", "W2")
CLASSES = ("DETECT", "FA", "MID_DANGER", "MID_POST")
LOG = []


def log(msg):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}"
    LOG.append(line)
    print(line, flush=True)


def classify(a, events, n):
    """Plan: one class per episode (all events, excluded included, as m8.score_events); LATE per non-excluded event."""
    eps = m8.episodes(a)
    cnt = dict.fromkeys(CLASSES, 0)
    for s, e in eps:
        if any(s <= min(t_c + m8.POST, n - 1) and e >= max(t_c - m8.PRE, 0) for t_c, _, _ in events):
            cnt["DETECT"] += 1
            continue
        cov = [(t_c, t_e) for t_c, t_e, _ in events if s < min(t_e + m8.FA_PAD, n) and e >= max(t_c - m8.FA_PAD, 0)]
        if not cov:
            cnt["FA"] += 1
        elif any(s <= t_e for _, t_e in cov):
            cnt["MID_DANGER"] += 1
        else:
            cnt["MID_POST"] += 1
    late = 0
    for t_c, t_e, excl in events:
        if excl:
            continue
        det = any(s <= min(t_c + m8.POST, n - 1) and e >= max(t_c - m8.PRE, 0) for s, e in eps)
        if not det and any(t_c + m8.POST < s <= t_e for s, _ in eps):
            late += 1
    return cnt, late, len(eps)


def main():
    t0 = time.time()
    gates = []
    log(f"m12_21 start; plan commit {m8.git('log', '-1', '--format=%h', '--', PLAN)}")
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

    sets = m8.NODE_SETS
    sims = m8.generate(sets, nr)
    years = {"VAL": m10.VAL_YEARS, "TEST_IN": m10.TEST_YEARS, "TEST_OUT": m10.TEST_YEARS}
    wins = {r["node_id"]: r for r in m10.rain_windows(sets, years).to_dict("records")}
    vn, _ = m10.generate_vn(sets, nr, wins, gpm, "triangle")
    train = [s for s in sims if s["group"] == "TRAIN"]
    models, _ = m7.fit_models([m7.pairs(s, m8.H6, np.ones(s["n"], dtype=bool))[:2] for s in train])
    model60 = models[2]

    data, thr = {}, {}
    for rain, nodes in (("markov", [s for s in sims if s["group"] != "TRAIN"]), ("gpm", vn)):
        ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in nodes}
        sc = {s["node"]: m8.rel_scores(s, model60)[0] for s in nodes}
        data[rain] = {"val": [s for s in nodes if s["group"] == "VAL"],
                      "test": [s for s in nodes if s["group"] in GROUPS], "ev": ev, "sc": sc}
        ch, _ = m8.select_thresholds(data[rain]["val"], sc, ev)
        thr[rain] = {det: ch[det]["threshold"] for det in DETS}
    with open(f"{A}/m12_20/m12_20_thresholds.json", encoding="utf-8") as f:
        t20 = json.load(f)
    thr_ok = all(thr[r][d] == t20[r][d] for r in thr for d in DETS)
    log(f"thresholds {json.dumps(thr)}; equal m12_20: {thr_ok}")

    rows, srows, part_ok = [], [], True
    for rain, tset, src in (("markov", "M", "markov"), ("gpm", "QV1", "markov"), ("gpm", "QV2", "gpm")):
        d = data[rain]
        ev_by, agg = {}, {}
        for grp in GROUPS:
            nodes = [s for s in d["test"] if s["group"] == grp]
            for det in DETS:
                t = thr[src][det]
                er, nrows = m8.run_rel(nodes, d["sc"], d["ev"], det, t)
                ev_by[(grp, det)], ag = er, m8.aggregate_rel(er, nrows)
                tot, late, neps = dict.fromkeys(CLASSES, 0), 0, 0
                for nd in nodes:
                    c, lt, ne = classify(m7.alarm(d["sc"][nd["node"]][det], t), d["ev"][nd["node"]], nd["n"])
                    part_ok &= sum(c.values()) == ne
                    for k in CLASSES:
                        tot[k] += c[k]
                    late += lt
                    neps += ne
                days = ag["node_days"]
                fa_p = (tot["FA"] + tot["MID_POST"]) / days * 30
                agg[(grp, det)] = {**ag, "fa_prime_per_30d": fa_p}
                rows.append({"rain": rain, "threshold_set": tset, "group": grp, "detector": det, "threshold": t,
                             "n_episodes": neps, **{f"n_{k.lower()}": tot[k] for k in CLASSES},
                             **{f"{k.lower()}_per_30d": tot[k] / days * 30 for k in CLASSES},
                             "n_events": ag["n_events"], "n_detected": ag["n_detected"], "n_late_events": late,
                             "n_false_alarms_m8": ag["n_false_alarms"], "fa_per_30d": ag["fa_per_30d"],
                             "fa_prime_per_30d": fa_p, "node_days": days})
        for grp in GROUPS:
            dd = m8.paired(ev_by[(grp, "W2")], ev_by[(grp, "W1")])
            x, y = agg[(grp, "W2")], agg[(grp, "W1")]
            lead_ok = len(dd) >= m8.MIN_PAIRED and float(np.median(dd)) >= m8.LEAD_MIN
            det_ok = x["detection_rate"] >= y["detection_rate"]
            ft_ok = x["fa_time_frac"] <= y["fa_time_frac"] + m8.FA_TIME_TOL
            fa_ok = x["fa_per_30d"] <= y["fa_per_30d"] + m8.FA_TOL and ft_ok
            fap_ok = x["fa_prime_per_30d"] <= y["fa_prime_per_30d"] + m8.FA_TOL and ft_ok
            srows.append({"rain": rain, "threshold_set": tset, "group": grp, "n_paired": len(dd),
                          "median_diff_h": float(np.median(dd)) if len(dd) else np.nan, "lead_ok": lead_ok,
                          "detection_ok": det_ok, "fa_ok_original": fa_ok, "fa_ok_prime": fap_ok,
                          "group_ok_original": lead_ok and det_ok and fa_ok, "group_ok_prime": lead_ok and det_ok and fap_ok})
    cls = pd.DataFrame(rows)
    cls["provenance"] = PROV
    cls["rain_source"] = cls["rain"].map(RS)
    sens = pd.DataFrame(srows)
    v = sens.groupby(["rain", "threshold_set"]).agg(orig=("group_ok_original", "all"), prime=("group_ok_prime", "all")).reset_index()
    sens = sens.merge(v, on=["rain", "threshold_set"])
    sens["verdict_original"] = np.where(sens["orig"], "W2_EARLIER", "W2_NOT_EARLIER")
    sens["verdict_prime"] = np.where(sens["prime"], "W2_EARLIER", "W2_NOT_EARLIER")
    sens = sens.drop(columns=["orig", "prime"])
    sens["provenance"] = PROV
    os.makedirs(OUT, exist_ok=True)
    cls.to_csv(os.path.join(OUT, P + "episode_classes.csv"), index=False, lineterminator="\n")
    sens.to_csv(os.path.join(OUT, P + "sensitivity.csv"), index=False, lineterminator="\n")

    s20 = pd.read_csv(f"{A}/m12_20/m12_20_warning_summary.csv")
    s20 = s20[(s20["part"] == "warning") & s20["detector"].isin(DETS)]
    m = s20.merge(cls, on=["rain", "threshold_set", "group", "detector"], suffixes=("_20", ""))
    w1 = m[m["detector"] == "W1"]
    g2 = bool(thr_ok and len(m) == 12 and (w1["n_detected_20"] == w1["n_detected"]).all()
              and (m["n_false_alarms"] == m["n_false_alarms_m8"]).all())
    gates.append({"gate_id": "G2_EQUALS_M12_20", "status": "PASS" if g2 else "FAIL",
                  "observed": {"rows_compared": len(m), "thresholds_equal": thr_ok}})
    gates.append({"gate_id": "G3_PARTITION", "status": "PASS" if part_ok else "FAIL"})
    log(f"gates: {json.dumps({g['gate_id']: g['status'] for g in gates})}")
    with open(os.path.join(OUT, P + "gate_result.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"milestone": "m12_21", "overall": "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL",
                   "gates": gates}, f, indent=2, default=str)
        f.write("\n")
    import sklearn
    with open(os.path.join(OUT, P + "environment.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                   "scikit_learn": sklearn.__version__, "runtime_s": round(time.time() - t0, 1),
                   "git_head": m8.git("rev-parse", "--short", "HEAD")}, f, indent=2)
        f.write("\n")
    report(cls, sens, gates)
    with open(os.path.join(OUT, P + "run_log.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(LOG) + "\n")


def report(cls, sens, gates):
    lines = ["# m12_21 report: alarm episodes between the detection and false-alarm windows", "",
             "Post hoc (plan `artifacts/decisions/m12_21_plan.md`). SIMULATED_SENSOR nodes; GPM rain "
             "HISTORICAL_REMOTE_SENSING. Experimental prototype; no operational claim.", "",
             f"Gates: {', '.join(g['gate_id'] + ' ' + g['status'] for g in gates)}.", "",
             "## Episode classes (per 30 node-days in brackets)", "",
             "| Rain, thresholds | Group | Det | Episodes | DETECT | FA | MID_DANGER | MID_POST | Late events | FA/30 d | FA'/30 d |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in cls.iterrows():
        lines.append(f"| {r['rain']} {r['threshold_set']} | {r['group']} | {r['detector']} | {r['n_episodes']} | {r['n_detect']} | "
                     f"{r['n_fa']} | {r['n_mid_danger']} ({r['mid_danger_per_30d']:.2f}) | {r['n_mid_post']} ({r['mid_post_per_30d']:.2f}) | "
                     f"{r['n_late_events']}/{r['n_events']} | {r['fa_per_30d']:.2f} | {r['fa_prime_per_30d']:.2f} |")
    lines += ["", "## Q2' with FA' = FA + MID_POST (descriptive)", "",
              "| Rain, thresholds | Group | n | Median diff (h) | FA ok | FA' ok | Verdict | Verdict FA' |", "|---|---|---|---|---|---|---|---|"]
    for _, r in sens.iterrows():
        lines.append(f"| {r['rain']} {r['threshold_set']} | {r['group']} | {r['n_paired']} | {r['median_diff_h']:.2f} | "
                     f"{r['fa_ok_original']} | {r['fa_ok_prime']} | {r['verdict_original']} | {r['verdict_prime']} |")
    same = (sens["verdict_original"] == sens["verdict_prime"]).all()
    lines += ["", "## Reading (fixed in the plan)", "",
              "Counting post-danger alarms as false alarms does not change any verdict." if same else
              "At least one verdict changes when post-danger alarms count as false alarms: "
              + ", ".join(sorted({f"{a} {b}" for a, b, x, y in zip(sens['rain'], sens['threshold_set'], sens['verdict_original'],
                                                                     sens['verdict_prime']) if x != y})) + ".", ""]
    txt = "\n".join(lines) + "\n"
    with open(os.path.join(OUT, P + "report.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    print(txt)


def mirror():
    os.makedirs(f"{A}/m12_21", exist_ok=True)
    for fn in ("episode_classes.csv", "sensitivity.csv", "gate_result.json", "environment.json", "report.md", "run_log.txt"):
        shutil.copy2(f"{OUT}/{P}{fn}", f"{A}/m12_21/{P}{fn}")
    shutil.copy2(f"{OUT}/{P}gate_result.json", f"artifacts/gates/{P}gate_result.json")
    os.makedirs("reports", exist_ok=True)
    shutil.copy2(f"{OUT}/{P}report.md", f"reports/{P}report.md")


if __name__ == "__main__":
    mirror() if "--mirror" in sys.argv else main()
