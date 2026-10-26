"""m12_18: node-paired interaction test of rain scenario x warning (Markov m12_8 vs GPM m12_10).

Reads existing results only (plan artifacts/decisions/m12_18_plan.md); no simulation is run.
Run from the repo root: python experiments/iot/m12/run_m12_18_interaction.py
"""
import hashlib
import json
import os
import platform
import shutil
import sys
import time

import numpy as np
import pandas as pd

OUT = "results/m12_18"
P = "m12_18_"
PLAN = "artifacts/decisions/m12_18_plan.md"
A = "artifacts/results"
INPUTS = {
    "m8_events": f"{A}/m12_8/m12_8_warning_events.csv",
    "m8_nodes": f"{A}/m12_8/m12_8_warning_nodes.csv",
    "m8_summary": f"{A}/m12_8/m12_8_warning_summary.csv",
    "m10_events": f"{A}/m12_10/m12_10_warning_events.csv",
    "m10_nodes": f"{A}/m12_10/m12_10_warning_nodes.csv",
    "m10_summary": f"{A}/m12_10/m12_10_warning_summary.csv",
    "m10_windows": f"{A}/m12_10/m12_10_rain_windows.csv",
}
CLUSTER = "siteyear" if "--cluster" in sys.argv and sys.argv[sys.argv.index("--cluster") + 1] == "siteyear" else "node"
SFX = "_siteyear" if CLUSTER == "siteyear" else ""  # addendum artifacts/decisions/m12_18_addendum_siteyear.md
GROUPS = ["TEST_IN", "TEST_OUT"]
N_BOOT, BOOT_SEED = 2000, 17
LEAD_MIN, FA_TOL, FA_TIME_TOL, MIN_PAIRED = 1.0, 0.1, 0.01, 5  # m12_8 plan section 6
RS = {"M": "SIMULATED:markov_m12_7", "G": "HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily"}
PROV = "SIMULATED_SENSOR"
LOG = []


def log(msg):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}"
    LOG.append(line)
    print(line, flush=True)


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def load(ev_path, nd_path, qv=None):
    """Per-scenario tables restricted to W1/W2 (QV filter and triangle split for m12_10)."""
    ev, nd = pd.read_csv(ev_path), pd.read_csv(nd_path)
    if qv is not None:
        ev = ev[(ev["threshold_set"] == qv) & (ev["rain_split"] == "triangle")]
        nd = nd[(nd["threshold_set"] == qv) & (nd["rain_split"] == "triangle")]
    ev = ev[ev["detector"].isin(["W1", "W2"])].copy()
    nd = nd[nd["detector"].isin(["W1", "W2"]) & (nd["target"] == "danger_state")].copy()
    ev["seed"] = ev["seed"].astype(int)
    nd["seed"] = nd["seed"].astype(int)
    return ev, nd


def per_seed(ev, nd, grp):
    """Arrays per seed: paired lead diffs, events, detections, FA counts, days, FA bins, outside bins."""
    x = ev[(ev["group"] == grp) & ~ev["excluded"].astype(bool)]
    a = x[x["detector"] == "W2"].set_index(["seed", "t_c"])
    b = x[x["detector"] == "W1"].set_index(["seed", "t_c"])
    j = a[["detected", "lead_h"]].join(b[["detected", "lead_h"]], lsuffix="_a", rsuffix="_b")
    j = j[j["detected_a"].astype(bool) & j["detected_b"].astype(bool)].reset_index()
    j["diff"] = j["lead_h_a"] - j["lead_h_b"]
    n = nd[nd["group"] == grp]
    out = {}
    for s in sorted(n["seed"].unique()):
        r1 = n[(n["seed"] == s) & (n["detector"] == "W1")].iloc[0]
        r2 = n[(n["seed"] == s) & (n["detector"] == "W2")].iloc[0]
        out[int(s)] = {
            "diff": j.loc[j["seed"] == s, "diff"].to_numpy(float),
            "n_ev": int(((b.reset_index()["seed"]) == s).sum()),
            "det1": int(b.reset_index().query("seed == @s")["detected"].astype(bool).sum()),
            "det2": int(a.reset_index().query("seed == @s")["detected"].astype(bool).sum()),
            "fa1": float(r1["n_fa"]), "fa2": float(r2["n_fa"]),
            "days1": float(r1["days"]), "days2": float(r2["days"]),
            "fb1": float(r1["fa_bins"]), "fb2": float(r2["fa_bins"]),
            "ob1": float(r1["outside_bins"]), "ob2": float(r2["outside_bins"]),
        }
    return out


def stats(d, seeds):
    """L, F, T and the Q2' pass flag for a (re)sampled list of seeds."""
    diffs = np.concatenate([d[s]["diff"] for s in seeds])
    days = sum(d[s]["days1"] for s in seeds)
    fa1 = sum(d[s]["fa1"] for s in seeds) / days * 30
    fa2 = sum(d[s]["fa2"] for s in seeds) / days * 30
    ob1, ob2 = sum(d[s]["ob1"] for s in seeds), sum(d[s]["ob2"] for s in seeds)
    ft1 = sum(d[s]["fb1"] for s in seeds) / ob1 if ob1 else np.nan
    ft2 = sum(d[s]["fb2"] for s in seeds) / ob2 if ob2 else np.nan
    nev = sum(d[s]["n_ev"] for s in seeds)
    dr1 = sum(d[s]["det1"] for s in seeds) / nev if nev else np.nan
    dr2 = sum(d[s]["det2"] for s in seeds) / nev if nev else np.nan
    L = float(np.median(diffs)) if len(diffs) else np.nan
    ok = (len(diffs) >= MIN_PAIRED and L >= LEAD_MIN and dr2 >= dr1
          and fa2 <= fa1 + FA_TOL and ft2 <= ft1 + FA_TIME_TOL)
    return {"L": L, "n_paired": len(diffs), "fa1": fa1, "fa2": fa2, "F": fa2 - fa1,
            "ft1": ft1, "ft2": ft2, "T": ft2 - ft1, "dr1": dr1, "dr2": dr2, "pass": bool(ok)}


def ci(v):
    v = np.asarray([x for x in v if np.isfinite(x)])
    return float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))


def reading(lo, hi, bad_sign):
    """Plan section 2: 'worse' if the CI excludes 0 in the bad direction, 'better' if in the other."""
    if bad_sign < 0:
        return "WORSE" if hi < 0 else ("BETTER" if lo > 0 else "NOT_DISTINGUISHABLE")
    return "WORSE" if lo > 0 else ("BETTER" if hi < 0 else "NOT_DISTINGUISHABLE")


def site_years():
    """seed -> (site, year) of the node's GPM window (addendum); one row per node."""
    w = pd.read_csv(INPUTS["m10_windows"])
    w = w[w["group"].isin(GROUPS)]
    assert not w["seed"].duplicated().any()
    return {int(r.seed): (r.site, int(r.year)) for r in w.itertuples()}


def main():
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    log(f"m12_18 start (reads existing m12_8 / m12_10 results only; resampling unit = {CLUSTER})")
    sy = site_years()
    h0 = {k: sha(v) for k, v in INPUTS.items()}
    gates = {}

    m_ev, m_nd = load(INPUTS["m8_events"], INPUTS["m8_nodes"])
    s8 = pd.read_csv(INPUTS["m8_summary"])
    s10 = pd.read_csv(INPUTS["m10_summary"])

    # G1/G2 on the Markov side once
    M = {g: per_seed(m_ev, m_nd, g) for g in GROUPS}
    g1, g2 = [], []
    for g in GROUPS:
        full = stats(M[g], list(M[g]))
        pr = s8[(s8["part"] == "Q2prime_paired") & (s8["group"] == g) & (s8["detector"] == "W2_vs_W1")].iloc[0]
        w1 = s8[(s8["part"] == "Q2prime_warning") & (s8["group"] == g) & (s8["detector"] == "W1")].iloc[0]
        w2 = s8[(s8["part"] == "Q2prime_warning") & (s8["group"] == g) & (s8["detector"] == "W2")].iloc[0]
        g1.append({"scenario": "M", "group": g,
                   "L": abs(full["L"] - pr["median_diff_h"]), "n_paired": abs(full["n_paired"] - pr["n_paired"]),
                   "fa1": abs(full["fa1"] - w1["fa_per_30d_mean"]), "fa2": abs(full["fa2"] - w2["fa_per_30d_mean"]),
                   "ft1": abs(full["ft1"] - w1["fa_time_frac_mean"]), "ft2": abs(full["ft2"] - w2["fa_time_frac_mean"]),
                   "dr1": abs(full["dr1"] - w1["detection_rate_mean"]), "dr2": abs(full["dr2"] - w2["detection_rate_mean"])})
        g2.append({"scenario": "M", "group": g, "n_seeds": len(M[g]),
                   "days_equal": all(M[g][s]["days1"] == M[g][s]["days2"] for s in M[g])})

    rows, g5 = [], []
    for qv in ["QV1", "QV2"]:
        g_ev, g_nd = load(INPUTS["m10_events"], INPUTS["m10_nodes"], qv)
        G = {g: per_seed(g_ev, g_nd, g) for g in GROUPS}
        for g in GROUPS:
            full = stats(G[g], list(G[g]))
            pr = s10[(s10["part"] == "paired") & (s10["threshold_set"] == qv) & (s10["split"] == "triangle")
                     & (s10["group"] == g) & (s10["detector"] == "W2_vs_W1")].iloc[0]
            ww = s10[(s10["part"] == "warning") & (s10["threshold_set"] == qv) & (s10["split"] == "triangle")
                     & (s10["group"] == g)]
            w1, w2 = ww[ww["detector"] == "W1"].iloc[0], ww[ww["detector"] == "W2"].iloc[0]
            g1.append({"scenario": f"G_{qv}", "group": g,
                       "L": abs(full["L"] - pr["median_diff_h"]), "n_paired": abs(full["n_paired"] - pr["n_paired"]),
                       "fa1": abs(full["fa1"] - w1["fa_per_30d"]), "fa2": abs(full["fa2"] - w2["fa_per_30d"]),
                       "ft1": abs(full["ft1"] - w1["fa_time_frac"]), "ft2": abs(full["ft2"] - w2["fa_time_frac"]),
                       "dr1": abs(full["dr1"] - w1["detection_rate"]), "dr2": abs(full["dr2"] - w2["detection_rate"])})
            g2.append({"scenario": f"G_{qv}", "group": g, "n_seeds": len(G[g]),
                       "same_seeds": sorted(G[g]) == sorted(M[g]),
                       "days_equal": all(G[g][s]["days1"] == G[g][s]["days2"] for s in G[g])})

        # bootstrap: same seed draw for both scenarios (plan section 1); one rng stream per threshold set
        rng = np.random.default_rng(BOOT_SEED)
        for g in GROUPS:
            seeds = np.array(sorted(M[g]))
            fm, fg = stats(M[g], list(seeds)), stats(G[g], list(seeds))
            clus = sorted({sy[int(s)] for s in seeds})
            members = {c: [int(s) for s in seeds if sy[int(s)] == c] for c in clus}
            g5.append({"threshold_set": qv, "group": g, "n_clusters": len(clus),
                       "all_seeds_one_cluster": sum(len(v) for v in members.values()) == len(seeds)})
            dl, df, dt, pm, pg, pmg, skipped = [], [], [], [], [], [], 0
            for _ in range(N_BOOT):
                if CLUSTER == "siteyear":
                    idx = rng.choice(len(clus), len(clus), replace=True)
                    pick = [s for i in idx for s in members[clus[i]]]
                else:
                    pick = list(rng.choice(seeds, len(seeds), replace=True))
                a, b = stats(M[g], pick), stats(G[g], pick)
                if np.isfinite(a["L"]) and np.isfinite(b["L"]):
                    dl.append(b["L"] - a["L"])
                else:
                    skipped += 1
                df.append(b["F"] - a["F"])
                dt.append(b["T"] - a["T"])
                pm.append(a["pass"]); pg.append(b["pass"]); pmg.append(a["pass"] and not b["pass"])
            (l_lo, l_hi), (f_lo, f_hi), (t_lo, t_hi) = ci(dl), ci(df), ci(dt)
            rows.append({
                "threshold_set_gpm": qv, "group": g, "role": "primary" if qv == "QV1" else "descriptive",
                "n_seeds": len(seeds), **({"resampling_unit": CLUSTER, "n_clusters": len(clus)} if SFX else {}),
                "L_markov_h": fm["L"], "L_gpm_h": fg["L"], "n_paired_markov": fm["n_paired"], "n_paired_gpm": fg["n_paired"],
                "dL_h": fg["L"] - fm["L"], "dL_ci_lo_h": l_lo, "dL_ci_hi_h": l_hi, "dL_reading": reading(l_lo, l_hi, -1),
                "F_markov_per30d": fm["F"], "F_gpm_per30d": fg["F"],
                "dF_per30d": fg["F"] - fm["F"], "dF_ci_lo": f_lo, "dF_ci_hi": f_hi, "dF_reading": reading(f_lo, f_hi, +1),
                "T_markov": fm["T"], "T_gpm": fg["T"], "dT": fg["T"] - fm["T"], "dT_ci_lo": t_lo, "dT_ci_hi": t_hi,
                "boot_skipped_L": skipped,
                "p_pass_markov": float(np.mean(pm)), "p_pass_gpm": float(np.mean(pg)),
                "p_markov_pass_gpm_fail": float(np.mean(pmg)),
                "provenance": PROV, "rain_source": f"{RS['M']} | {RS['G']}",
            })
    log("bootstrap done")
    res = pd.DataFrame(rows)
    res.to_csv(f"{OUT}/{P}interaction{SFX}.csv", index=False, lineterminator="\n")

    max_err = max(v for r in g1 for k, v in r.items() if k not in ("scenario", "group"))
    gates["G1"] = {"pass": bool(max_err <= 1e-9), "max_abs_err": float(max_err), "rows": g1}
    gates["G2"] = {"pass": all(r["n_seeds"] == 24 and r["days_equal"] and r.get("same_seeds", True) for r in g2),
                   "rows": g2}
    h1 = {k: sha(v) for k, v in INPUTS.items()}
    gates["G3"] = {"pass": h0 == h1, "sha256": h0}
    gates["G4"] = {"pass": bool({"provenance", "rain_source"} <= set(res.columns))}
    if CLUSTER == "siteyear":
        old = pd.read_csv(f"{A}/m12_18/{P}interaction.csv")
        cols = ["L_markov_h", "L_gpm_h", "dL_h", "F_markov_per30d", "F_gpm_per30d", "dF_per30d", "dT"]
        pt = float((res[cols].to_numpy() - old[cols].to_numpy()).__abs__().max())
        gates["G5"] = {"pass": all(r["n_clusters"] == 15 and r["all_seeds_one_cluster"] for r in g5) and pt <= 1e-12,
                       "rows": g5, "point_estimates_max_abs_diff_vs_40da52f": pt}

    # plan section 2 table, QV1 only
    prim = res[res["role"] == "primary"]
    sig = {r["group"]: (r["dL_reading"] == "WORSE" or r["dF_reading"] == "WORSE") for _, r in prim.iterrows()}
    n_sig = sum(sig.values())
    row = {2: "row 1: degradation significant at node level in both groups",
           1: f"row 2: degradation significant only in {[g for g, v in sig.items() if v][0] if n_sig == 1 else ''}",
           0: "row 3: Markov-pass vs GPM-fail not statistically distinguishable at node level"}[n_sig]
    q18 = {"per_group": {r["group"]: {"dL": r["dL_reading"], "dF": r["dF_reading"]} for _, r in prim.iterrows()},
           "plan_row": row}
    log(f"Q18: {row}")

    gate = {"task": "m12_18", "plan": PLAN, "resampling_unit": CLUSTER, "all_pass": all(v["pass"] for v in gates.values()),
            "gates": gates, "q18": q18}
    with open(f"{OUT}/{P}gate_result{SFX}.json", "w", newline="\n") as f:
        json.dump(gate, f, indent=2, default=str)
    if SFX:
        log(f"gates: {', '.join(f'{k}={v['pass']}' for k, v in gates.items())}")
        log("m12_18 end")
        with open(f"{OUT}/{P}run_log{SFX}.txt", "w", newline="\n") as f:
            f.write("\n".join(LOG) + "\n")
        return
    with open(f"{OUT}/{P}environment.json", "w", newline="\n") as f:
        json.dump({"python": sys.version, "platform": platform.platform(), "numpy": np.__version__,
                   "pandas": pd.__version__, "runtime_s": round(time.time() - t0, 1)}, f, indent=2)
    with open(f"{OUT}/{P}experiment_config.json", "w", newline="\n") as f:
        json.dump({"inputs": INPUTS, "groups": GROUPS, "n_boot": N_BOOT, "boot_seed": BOOT_SEED,
                   "q2prime": {"lead_min_h": LEAD_MIN, "fa_tol_per_30d": FA_TOL, "fa_time_tol": FA_TIME_TOL,
                               "min_paired": MIN_PAIRED},
                   "thresholds": {"markov": {"W1": 11, "W2": 14}, "QV1": {"W1": 11, "W2": 14}, "QV2": {"W1": 12, "W2": 15}},
                   "provenance": PROV, "rain_source": RS}, f, indent=2)
    log(f"gates: {', '.join(f'{k}={v['pass']}' for k, v in gates.items())}")
    log("m12_18 end")
    with open(f"{OUT}/{P}run_log.txt", "w", newline="\n") as f:
        f.write("\n".join(LOG) + "\n")


def mirror():
    os.makedirs(f"{A}/m12_18", exist_ok=True)
    for fn in os.listdir(OUT):
        shutil.copy2(f"{OUT}/{fn}", f"{A}/m12_18/{fn}")
    for sfx in ("", "_siteyear"):
        if os.path.exists(f"{OUT}/{P}gate_result{sfx}.json"):
            shutil.copy2(f"{OUT}/{P}gate_result{sfx}.json", f"artifacts/gates/{P}gate_result{sfx}.json")
    if os.path.exists(f"{OUT}/{P}report.md"):
        os.makedirs("reports", exist_ok=True)
        shutil.copy2(f"{OUT}/{P}report.md", f"reports/{P}report.md")


if __name__ == "__main__":
    if "--mirror" in sys.argv:
        mirror()
    else:
        main()
