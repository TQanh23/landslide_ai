"""m12_19: debounce rule (alarm only after k consecutive bins above threshold) for W1 and W2, Markov (m12_8 nodes)
and GPM (m12_10 nodes, triangle split), thresholds re-selected on VAL per k, Q2' unchanged.

Plan: artifacts/decisions/m12_19_plan.md (post hoc, review of paper 0c80909). Nodes, H, scores, threshold rule,
scoring and Q2' are imported unchanged from m12_7/m12_8/m12_10; only the alarm array is debounced. Every node, event
and alarm is SIMULATED_SENSOR; GPM rain is HISTORICAL_REMOTE_SENSING. Experimental prototype; no operational claim.

Run from the repo root: python experiments/iot/m12/run_m12_19_debounce.py   (then --mirror)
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

OUT = "results/m12_19"
P = "m12_19_"
PLAN = "artifacts/decisions/m12_19_plan.md"
A = "artifacts/results"
KS = [1, 3, 6]
GROUPS = m8.TEST_GROUPS
PROV = m7.PROV_SIM
RS = {"markov": m10.RS_MARKOV, "gpm": m10.RS_GPM}
LOG = []
_RUN_REL = m8.run_rel


def log(msg):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}"
    LOG.append(line)
    print(line, flush=True)


def debounce(a, k):
    """Plan: a_k[t] = a[t] & ... & a[t-k+1]; False for t < k-1."""
    if k == 1:
        return a
    c = np.r_[0, np.cumsum(a.astype(int))]
    t = np.arange(len(a))
    out = np.zeros(len(a), dtype=bool)
    ok = t >= k - 1
    out[ok] = (c[t[ok] + 1] - c[t[ok] + 1 - k]) == k
    return out


def set_k(k):
    """Route m8.run_rel (used by select_thresholds and m10.evaluate) through the debounced alarm."""
    def run_rel(nodes, sc, ev, det, thr):
        ev_rows, node_rows = [], []
        for nd in nodes:
            rows, nr_ = m8.score_events(debounce(m7.alarm(sc[nd["node"]][det], thr), k), ev[nd["node"]], nd["n"])
            base = {"node_id": nd["node"], "group": nd["group"], "seed": nd["seed"], "failed": nd["failed"]}
            ev_rows += [{**base, **r} for r in rows]
            node_rows.append({**base, "n_bins": nd["n"], **nr_})
        return ev_rows, node_rows
    m8.run_rel = _RUN_REL if k == 1 else run_rel


def logic_checks():
    a = np.array([0, 1, 1, 1, 0, 1, 1, 0, 1, 1, 1, 1], dtype=bool)
    assert np.array_equal(debounce(a, 1), a)
    assert np.flatnonzero(debounce(a, 3)).tolist() == [3, 10, 11]  # 3-bin run fires at its 3rd bin; 2-bin run never
    assert not debounce(np.ones(2, dtype=bool), 3).any()
    assert debounce(np.ones(6, dtype=bool), 6).tolist() == [False] * 5 + [True]
    return "ok"


def summary_rows(rain, tset, k, thr, agg, q2p):
    rows = []
    for grp in GROUPS:
        for det in ("W1", "W2"):
            x = agg[(grp, det)]
            rows.append({"part": "warning", "rain": rain, "threshold_set": tset, "k_bins": k, "debounce_min": 0 if k == 1 else 10 * k,
                         "group": grp, "detector": det, "threshold": thr[det], **x})
        g = q2p["W2_vs_W1"]["groups"][grp]
        rows.append({"part": "paired", "rain": rain, "threshold_set": tset, "k_bins": k, "debounce_min": 0 if k == 1 else 10 * k,
                     "group": grp, "detector": "W2_vs_W1", "n_paired": g["n_paired"], "median_diff_h": g["median_diff_h"],
                     "lead_ok": g.get("lead_ok"), "detection_ok": g.get("detection_ok"), "fa_ok": g.get("fa_ok"),
                     "all_ok": g.get("all_ok"), "verdict": q2p["W2_vs_W1"]["verdict"]})
    for r in rows:
        r.update({"provenance": PROV, "rain_source": RS[rain]})
    return rows


def main():
    t0 = time.time()
    gates = []
    log(f"m12_19 start; plan commit {m8.git('log', '-1', '--format=%h', '--', PLAN)}")
    m7.forecast_eval = m8.forbidden
    gates.append({"gate_id": "G3_DEBOUNCE_LOGIC", "status": "PASS" if logic_checks() == "ok" else "FAIL"})
    # ---- G1 inputs
    obs = {k: m7.tb.sha256(os.path.join(m7.tb.RAW, f)) for k, (f, _) in m7.tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in m7.tb.INPUTS.items())
    gpm, gpm_obs, gpm_ok = m10.load_gpm()
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)
    del real
    with open(m8.M7_SIM_CHECK, encoding="utf-8") as f:
        ref = json.load(f)["noise_ranges"]
    cur = json.loads(json.dumps(nr))
    nr_exact = cur == ref
    # D1: equal up to 1e-12 relative (last-digit float differences across platforms), see m12_19_deviations.md
    nr_ok = cur.keys() == ref.keys() and all(np.allclose(np.asarray(cur[k], float), np.asarray(ref[k], float),
                                                         rtol=1e-12, atol=0) for k in cur)
    gates.append({"gate_id": "G1_INPUTS", "status": "PASS" if sha_ok and gpm_ok and nr_ok else "FAIL",
                  "observed": {"pukrongta_sha256_ok": sha_ok, "gpm_ok": gpm_ok, "noise_ranges_equal_m12_7_rtol1e-12": nr_ok, "noise_ranges_bitwise_equal": nr_exact}})
    if gates[-1]["status"] != "PASS":
        raise SystemExit("G1 FAIL")

    # ---- nodes, H, scores (unchanged functions)
    sets = m8.NODE_SETS
    sims = m8.generate(sets, nr)
    years = {"VAL": m10.VAL_YEARS, "TEST_IN": m10.TEST_YEARS, "TEST_OUT": m10.TEST_YEARS}
    wins = {r["node_id"]: r for r in m10.rain_windows(sets, years).to_dict("records")}
    vn, _ = m10.generate_vn(sets, nr, wins, gpm, "triangle")
    train = [s for s in sims if s["group"] == "TRAIN"]
    models, n_pairs = m7.fit_models([m7.pairs(s, m8.H6, np.ones(s["n"], dtype=bool))[:2] for s in train])
    model60 = models[2]
    log(f"generated {len(sims)} Markov + {len(vn)} GPM nodes; H n_pairs {n_pairs} (m12_7 {m8.M7_S1_PAIRS_6H})")
    data = {}
    for rain, nodes in (("markov", [s for s in sims if s["group"] != "TRAIN"]), ("gpm", vn)):
        ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in nodes}
        sc = {s["node"]: m8.rel_scores(s, model60)[0] for s in nodes}
        data[rain] = {"val": [s for s in nodes if s["group"] == "VAL"],
                      "test": [s for s in nodes if s["group"] in GROUPS], "ev": ev, "sc": sc}

    # ---- thresholds on VAL for every k, written before any TEST evaluation (G4)
    os.makedirs(OUT, exist_ok=True)
    thr = {}
    for k in KS:
        set_k(k)
        for rain in ("markov", "gpm"):
            d = data[rain]
            ch, _ = m8.select_thresholds(d["val"], d["sc"], d["ev"])
            thr[(rain, k)] = {det: ch[det]["threshold"] for det in ("W1", "W2", "W2b", "W3")}
            thr[(rain, k)]["no_feasible"] = {det: ch[det]["no_feasible"] for det in ("W1", "W2")}
    with open(os.path.join(OUT, P + "thresholds.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({f"{rain}_k{k}": v for (rain, k), v in thr.items()}, f, indent=2, default=float)
        f.write("\n")
    log("thresholds written (G4 checkpoint): " + json.dumps(
        {f"{r}_k{k}": [v["W1"], v["W2"]] for (r, k), v in thr.items()}))

    # ---- TEST
    log("TEST evaluation starts")
    rows, ev_keep = [], {}
    for k in KS:
        set_k(k)
        for rain, tset, src in (("markov", "M", "markov"), ("gpm", "QV1", "markov"), ("gpm", "QV2", "gpm")):
            d = data[rain]
            t = {det: thr[(src, k)][det] for det in ("W1", "W2", "W2b", "W3")}
            ev_by, agg, er, nrows, _ = m10.evaluate(d["test"], d["sc"], d["ev"], t)
            q = m8.q2p_verdict(ev_by, agg)
            rows += summary_rows(rain, tset, k, t, agg, q)
            if k == 1:
                ev_keep[(rain, tset)] = (pd.DataFrame(er), pd.DataFrame(nrows))
    set_k(1)
    summ = pd.DataFrame(rows)
    summ.to_csv(os.path.join(OUT, P + "warning_summary.csv"), index=False, lineterminator="\n")

    # ---- G2 reproduction at k = 1
    obs2 = {}
    t8 = json.load(open(f"{A}/m12_8/m12_8_warning_thresholds.json", encoding="utf-8"))["thresholds"]
    t10 = json.load(open(f"{A}/m12_10/m12_10_thresholds_vn.json", encoding="utf-8"))["thresholds"]
    obs2["thr_markov_equal_m12_8"] = all(thr[("markov", 1)][d] == t8[d]["threshold"] for d in ("W1", "W2"))
    obs2["thr_gpm_equal_m12_10_qv2"] = all(thr[("gpm", 1)][d] == t10[d]["threshold"] for d in ("W1", "W2"))

    def same(new, old_ev, old_nd, dets=("W1", "W2")):
        e, n = new
        old_ev, old_nd = old_ev[old_ev["detector"].isin(dets)], old_nd[old_nd["detector"].isin(dets)]
        e, n = e[e["detector"].isin(dets)], n[n["detector"].isin(dets)]
        e = e[e["detector"].isin(["W1", "W2"])][["node_id", "t_c", "detector", "detected", "lead_h"]]
        o = old_ev[old_ev["detector"].isin(["W1", "W2"])][["node_id", "t_c", "detector", "detected", "lead_h"]]
        m = o.merge(e, on=["node_id", "t_c", "detector"], suffixes=("", "_re"), how="outer", indicator=True)
        ev_ok = bool((m["_merge"] == "both").all() and (m["detected"] == m["detected_re"]).all()
                     and np.allclose(m["lead_h"].to_numpy(float), m["lead_h_re"].to_numpy(float), equal_nan=True))
        n = n[n["detector"].isin(["W1", "W2"])].groupby(["group", "detector"])["n_fa"].sum()
        on = old_nd[old_nd["detector"].isin(["W1", "W2"]) & (old_nd["target"] == "danger_state")]
        on = on.groupby(["group", "detector"])["n_fa"].sum()
        return ev_ok and bool((n.sort_index() == on.sort_index()).all())

    ev8, nd8 = pd.read_csv(f"{A}/m12_8/m12_8_warning_events.csv"), pd.read_csv(f"{A}/m12_8/m12_8_warning_nodes.csv")
    if "loss" in nd8.columns:
        nd8 = nd8[nd8["loss"] == 0]
    obs2["markov_events_fa_equal_m12_8"] = same(ev_keep[("markov", "M")], ev8, nd8)
    obs2["markov_W1_only_equal_m12_8"] = same(ev_keep[("markov", "M")], ev8, nd8, ("W1",))
    ev10, nd10 = pd.read_csv(f"{A}/m12_10/m12_10_warning_events.csv"), pd.read_csv(f"{A}/m12_10/m12_10_warning_nodes.csv")
    for tset in ("QV1", "QV2"):
        f = lambda df: df[(df["threshold_set"] == tset) & (df["rain_split"] == "triangle")]  # noqa: E731
        obs2[f"gpm_{tset}_events_fa_equal_m12_10"] = same(ev_keep[("gpm", tset)], f(ev10), f(nd10))
        obs2[f"gpm_{tset}_W1_only_equal_m12_10"] = same(ev_keep[("gpm", tset)], f(ev10), f(nd10), ("W1",))
    gates.append({"gate_id": "G2_REPRODUCE_K1", "status": "PASS" if all(obs2.values()) else "FAIL", "observed": obs2, "note": "D2: W2 differs because H is refit with scikit-learn 1.9.1 (m12_8/m12_10: 1.8.0)"})
    gates.append({"gate_id": "G4_THRESHOLDS_BEFORE_TEST", "status": "PASS" if any(
        "thresholds written" in x for x in LOG[:LOG.index(next(x for x in LOG if "TEST evaluation starts" in x))]) else "FAIL"})
    log(f"gates: {json.dumps({g['gate_id']: g['status'] for g in gates})}; G2 {json.dumps(obs2)}")

    with open(os.path.join(OUT, P + "gate_result.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"milestone": "m12_19", "overall": "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL",
                   "gates": gates}, f, indent=2, default=str)
        f.write("\n")
    with open(os.path.join(OUT, P + "environment.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                   "runtime_s": round(time.time() - t0, 1), "git_head": m8.git("rev-parse", "--short", "HEAD")}, f, indent=2)
        f.write("\n")
    report(summ, thr, gates)
    with open(os.path.join(OUT, P + "run_log.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(LOG) + "\n")


def report(summ, thr, gates):
    pr = summ[summ["part"] == "paired"]
    w = summ[summ["part"] == "warning"].set_index(["rain", "threshold_set", "k_bins", "group", "detector"])
    lines = ["# m12_19 report: debounce rule for W1 and W2", "",
             "Post hoc (plan `artifacts/decisions/m12_19_plan.md`). SIMULATED_SENSOR nodes; GPM rain "
             "HISTORICAL_REMOTE_SENSING. Experimental prototype; no operational claim.", "",
             f"Gates: {', '.join(g['gate_id'] + ' ' + g['status'] for g in gates)}.", "",
             "| Rain, thresholds | k (min) | ρ W1/W2 | Group | Det. W1→W2 | FA/30 d W1→W2 | FA time W1→W2 | Paired n | Median W2−W1 (h) | Q2′ group | Verdict |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in pr.iterrows():
        key = (r["rain"], r["threshold_set"], r["k_bins"], r["group"])
        a, b = w.loc[key + ("W1",)], w.loc[key + ("W2",)]
        lines.append(f"| {r['rain']} {r['threshold_set']} | {r['debounce_min']} | {a['threshold']:g}/{b['threshold']:g} | "
                     f"{r['group']} | {a['n_detected']}/{a['n_events']}→{b['n_detected']}/{b['n_events']} | "
                     f"{a['fa_per_30d']:.2f}→{b['fa_per_30d']:.2f} | {a['fa_time_frac']:.3f}→{b['fa_time_frac']:.3f} | "
                     f"{r['n_paired']} | {r['median_diff_h'] if r['median_diff_h'] is None else round(r['median_diff_h'], 2)} | "
                     f"{'ok' if r['all_ok'] else 'fail'} | {r['verdict']} |")
    gp = pr[(pr["rain"] == "gpm") & (pr["k_bins"] > 1)]
    rescued = sorted({f"{t} k={k}" for t, k, v in zip(gp["threshold_set"], gp["k_bins"], gp["verdict"]) if v == "EARLIER"})
    lines += ["", "## Reading (fixed in the plan)", "",
              ("W2 meets Q2' under GPM with debounce for: " + ", ".join(rescued) + ". The GPM 'fail' depends on the "
               "absence of a debounce rule.") if rescued else
              "W2 fails Q2' under GPM for k = 3 and k = 6 with both threshold sets: the conclusion holds with a 30 or 60 "
              "min debounce rule.", ""]
    txt = "\n".join(lines) + "\n"
    with open(os.path.join(OUT, P + "report.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    print(txt)


def mirror():
    os.makedirs(f"{A}/m12_19", exist_ok=True)
    for fn in ("thresholds.json", "warning_summary.csv", "gate_result.json", "environment.json", "report.md", "run_log.txt"):
        shutil.copy2(f"{OUT}/{P}{fn}", f"{A}/m12_19/{P}{fn}")
    shutil.copy2(f"{OUT}/{P}gate_result.json", f"artifacts/gates/{P}gate_result.json")
    os.makedirs("reports", exist_ok=True)
    shutil.copy2(f"{OUT}/{P}report.md", f"reports/{P}report.md")


if __name__ == "__main__":
    mirror() if "--mirror" in sys.argv else main()
