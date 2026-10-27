"""m12_18 addendum 2: joint Q2' pass probability (shared site-year draw) and site-year CIs for the paired lead.

Reads existing results only (artifacts/decisions/m12_18_addendum2_joint.md); no simulation is run.
Run from the repo root: python experiments/iot/m12/run_m12_18_joint.py  (then --mirror)
"""
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import time

import numpy as np
import pandas as pd

spec = importlib.util.spec_from_file_location("m18", "experiments/iot/m12/run_m12_18_interaction.py")
m18 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m18)

OUT, P, A = m18.OUT, m18.P, m18.A
GROUPS, N_BOOT, BOOT_SEED = m18.GROUPS, m18.N_BOOT, m18.BOOT_SEED
INPUTS = dict(m18.INPUTS)
INPUTS.update({
    "m18_interaction": f"{A}/m12_18/m12_18_interaction.csv",
    "m11_events": f"{A}/m12_11/m12_11_warning_events.csv",
    "m11_summary": f"{A}/m12_11/m12_11_warning_summary.csv",
    "m11_windows": f"{A}/m12_11/m12_11_rain_windows.csv",
})
RS = m18.RS
LOG = []


def log(msg):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {msg}"
    LOG.append(line)
    print(line, flush=True)


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def median_L(d, seeds):
    x = np.concatenate([d[s]["diff"] for s in seeds]) if len(seeds) else np.array([])
    return float(np.median(x)) if len(x) else np.nan


def m11_pairs(ev, grp, det_a="W2_G_HGB", det_b="W1"):
    """seed -> paired lead diffs (W2[G,HGB] - W1) on events both detected, as in m12_11."""
    x = ev[(ev["group"] == grp) & ~ev["excluded"].astype(bool)]
    a = x[x["detector"] == det_a].set_index(["seed", "t_c"])
    b = x[x["detector"] == det_b].set_index(["seed", "t_c"])
    j = a[["detected", "lead_h"]].join(b[["detected", "lead_h"]], lsuffix="_a", rsuffix="_b")
    j = j[j["detected_a"].astype(bool) & j["detected_b"].astype(bool)].reset_index()
    j["diff"] = j["lead_h_a"] - j["lead_h_b"]
    seeds = sorted(x["seed"].astype(int).unique())
    return {int(s): {"diff": j.loc[j["seed"] == s, "diff"].to_numpy(float)} for s in seeds}


def main():
    os.makedirs(OUT, exist_ok=True)
    log("m12_18 addendum 2 start (reads existing m12_8 / m12_10 / m12_11 results only)")
    h0 = {k: sha(v) for k, v in INPUTS.items()}
    gates = {}
    sy = m18.site_years()

    m_ev, m_nd = m18.load(INPUTS["m8_events"], INPUTS["m8_nodes"])
    M = {g: m18.per_seed(m_ev, m_nd, g) for g in GROUPS}
    clus_g = {g: sorted({sy[s] for s in M[g]}) for g in GROUPS}
    clus = clus_g[GROUPS[0]]
    mem = {g: {c: [s for s in sorted(M[g]) if sy[s] == c] for c in clus} for g in GROUPS}
    gates["J-G2"] = {"pass": all(len(clus_g[g]) == 15 for g in GROUPS) and clus_g[GROUPS[0]] == clus_g[GROUPS[1]]
                     and all(sum(len(v) for v in mem[g].values()) == len(M[g]) for g in GROUPS),
                     "n_clusters": {g: len(clus_g[g]) for g in GROUPS}}

    old = pd.read_csv(INPUTS["m18_interaction"])
    jrows, lrows, g1 = [], [], []
    for qv in ["QV1", "QV2"]:
        g_ev, g_nd = m18.load(INPUTS["m10_events"], INPUTS["m10_nodes"], qv)
        G = {g: m18.per_seed(g_ev, g_nd, g) for g in GROUPS}
        rng = np.random.default_rng(BOOT_SEED)
        flags = {(sc, g): [] for sc in ("M", "G") for g in GROUPS}
        Ls = {(sc, g): [] for sc in ("M", "G") for g in GROUPS}
        for _ in range(N_BOOT):
            idx = rng.choice(len(clus), len(clus), replace=True)
            for g in GROUPS:
                pick = [s for i in idx for s in mem[g][clus[i]]]
                for sc, D in (("M", M), ("G", G)):
                    st = m18.stats(D[g], pick)
                    flags[(sc, g)].append(st["pass"])
                    Ls[(sc, g)].append(st["L"])
        for sc in ("M", "G"):
            if sc == "M" and qv != "QV1":
                continue
            fi, fo = np.array(flags[(sc, "TEST_IN")]), np.array(flags[(sc, "TEST_OUT")])
            D = M if sc == "M" else G
            full = {g: m18.stats(D[g], list(D[g]))["pass"] for g in GROUPS}
            jrows.append({"scenario": "markov" if sc == "M" else f"gpm_{qv}", "n_boot": N_BOOT,
                          "pass_point_TEST_IN": full["TEST_IN"], "pass_point_TEST_OUT": full["TEST_OUT"],
                          "p_pass_TEST_IN": float(fi.mean()), "p_pass_TEST_OUT": float(fo.mean()),
                          "p_joint": float((fi & fo).mean()),
                          "p_product_if_independent": float(fi.mean() * fo.mean()),
                          "resampling_unit": "siteyear_shared_across_groups",
                          "provenance": m18.PROV, "rain_source": RS[sc]})
            for g in GROUPS:
                v = np.array(Ls[(sc, g)], float)
                ok = v[np.isfinite(v)]
                L = median_L(D[g], list(D[g]))
                ref = old[(old["threshold_set_gpm"] == qv) & (old["group"] == g)].iloc[0]
                g1.append(abs(L - (ref["L_markov_h"] if sc == "M" else ref["L_gpm_h"])))
                lrows.append({"experiment": "m12_8" if sc == "M" else "m12_10",
                              "scenario": "markov" if sc == "M" else f"gpm_{qv}", "comparison": "W2_vs_W1",
                              "group": g, "n_paired": int(sum(len(D[g][s]["diff"]) for s in D[g])),
                              "L_h": L, "ci_lo_h": float(np.percentile(ok, 2.5)), "ci_hi_h": float(np.percentile(ok, 97.5)),
                              "boot_skipped": int((~np.isfinite(v)).sum()), "n_clusters": len(clus),
                              "provenance": m18.PROV, "rain_source": RS[sc]})

    # experiment 2 (m12_11): W2[G,HGB] vs W1, per group, own draw
    e11 = pd.read_csv(INPUTS["m11_events"])
    e11["seed"] = e11["seed"].astype(int)
    w11 = pd.read_csv(INPUTS["m11_windows"])
    sy11 = {int(r.seed): (r.site, int(r.year)) for r in w11[w11["group"].isin(GROUPS)].itertuples()}
    s11 = pd.read_csv(INPUTS["m11_summary"])
    rng = np.random.default_rng(BOOT_SEED)
    g2_11 = {}
    for g in GROUPS:
        D = m11_pairs(e11, g)
        c11 = sorted({sy11[s] for s in D})
        mm = {c: [s for s in sorted(D) if sy11[s] == c] for c in c11}
        g2_11[g] = {"n_clusters": len(c11), "all_seeds_one_cluster": sum(len(v) for v in mm.values()) == len(D)}
        v = []
        for _ in range(N_BOOT):
            idx = rng.choice(len(c11), len(c11), replace=True)
            v.append(median_L(D, [s for i in idx for s in mm[c11[i]]]))
        v = np.array(v, float)
        ok = v[np.isfinite(v)]
        L = median_L(D, list(D))
        ref = s11[(s11["part"] == "paired") & (s11["group"] == g) & (s11["detector"] == "W2_G_HGB_vs_W1")].iloc[0]
        g1.append(abs(L - ref["median_diff_h"]))
        lrows.append({"experiment": "m12_11", "scenario": "gpm_trainG_HGB", "comparison": "W2_G_HGB_vs_W1",
                      "group": g, "n_paired": int(sum(len(D[s]["diff"]) for s in D)),
                      "L_h": L, "ci_lo_h": float(np.percentile(ok, 2.5)), "ci_hi_h": float(np.percentile(ok, 97.5)),
                      "boot_skipped": int((~np.isfinite(v)).sum()), "n_clusters": len(c11),
                      "ci_node_lo_h_m12_11": float(ref["ci95_node_lo_h"]), "ci_node_hi_h_m12_11": float(ref["ci95_node_hi_h"]),
                      "provenance": m18.PROV, "rain_source": RS["G"]})
    gates["J-G2"]["m12_11"] = g2_11
    gates["J-G2"]["pass"] = gates["J-G2"]["pass"] and all(r["all_seeds_one_cluster"] for r in g2_11.values())
    gates["J-G1"] = {"pass": bool(max(g1) <= 1e-9), "max_abs_err": float(max(g1))}

    jp, lc = pd.DataFrame(jrows), pd.DataFrame(lrows)
    jp.to_csv(f"{OUT}/{P}joint_pass.csv", index=False, lineterminator="\n")
    lc.to_csv(f"{OUT}/{P}lead_ci_siteyear.csv", index=False, lineterminator="\n")
    gates["J-G3"] = {"pass": h0 == {k: sha(v) for k, v in INPUTS.items()}, "sha256": h0}
    gates["J-G4"] = {"pass": all({"provenance", "rain_source"} <= set(d.columns) for d in (jp, lc))}
    gate = {"task": "m12_18_addendum2", "plan": "artifacts/decisions/m12_18_addendum2_joint.md",
            "all_pass": all(v["pass"] for v in gates.values()), "gates": gates}
    with open(f"{OUT}/{P}gate_result_joint.json", "w", newline="\n") as f:
        json.dump(gate, f, indent=2, default=str)
    log(jp.to_string())
    log(lc.to_string())
    log(f"gates: {', '.join(f'{k}={v['pass']}' for k, v in gates.items())}")
    log("m12_18 addendum 2 end")
    with open(f"{OUT}/{P}run_log_joint.txt", "w", newline="\n") as f:
        f.write("\n".join(LOG) + "\n")


def mirror():
    os.makedirs(f"{A}/m12_18", exist_ok=True)
    for fn in (f"{P}joint_pass.csv", f"{P}lead_ci_siteyear.csv", f"{P}gate_result_joint.json",
               f"{P}run_log_joint.txt", f"{P}report.md"):
        shutil.copy2(f"{OUT}/{fn}", f"{A}/m12_18/{fn}")
    shutil.copy2(f"{OUT}/{P}gate_result_joint.json", f"artifacts/gates/{P}gate_result_joint.json")
    os.makedirs("reports", exist_ok=True)
    shutil.copy2(f"{OUT}/{P}report.md", f"reports/{P}report.md")


if __name__ == "__main__":
    mirror() if "--mirror" in sys.argv else main()
