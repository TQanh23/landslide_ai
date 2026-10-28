"""m12_23: forecaster-vs-P0 tests with the rain site-year as the independent unit, from the stored m12_15 per-node errors
(no simulation, no refit). Plan: artifacts/decisions/m12_23_plan.md (post hoc, review 28/10/2026 item 3.1).
Every node and forecast error is SIMULATED_SENSOR; GPM rain is HISTORICAL_REMOTE_SENSING. No operational claim.

Run from the repo root: python experiments/iot/m12/run_m12_23_cluster_tests.py   (then --mirror)
"""
import json
import os
import platform
import shutil
import subprocess
import sys
import time

import numpy as np
import pandas as pd
from scipy import stats

OUT = "results/m12_23"
P = "m12_23_"
A = "artifacts/results"
PREDICTORS = ["P0", "P1", "Ridge", "RF", "HGB", "XGB", "LGBM", "HGB-L1", "MLP", "LSTM", "GRU", "TCN"]
STOCH = ["MLP", "LSTM", "GRU", "TCN"]
PROV = "SIMULATED_SENSOR"
N_BOOT, SEED = 2000, 17


def holm(p):
    p = np.asarray(p, dtype=float)
    o = np.argsort(p)
    adj = np.empty(len(p))
    run = 0.0
    for r, i in enumerate(o):
        run = max(run, min(1.0, (len(p) - r) * p[i]))
        adj[i] = run
    return adj


def label(p, med):
    return "BETTER_THAN_P0" if p < 0.05 and med < 0 else "WORSE_THAN_P0" if p < 0.05 and med > 0 else "NO_DIFFERENCE"


def wil_labels(D):
    """D: units x 11 differences vs P0 -> {name: (p, p_holm, median, label)}."""
    ps, meds = [], []
    for c in PREDICTORS[1:]:
        d = D[c].to_numpy()
        ps.append(float(stats.wilcoxon(d, alternative="two-sided").pvalue))
        meds.append(float(np.median(d)))
    adj = holm(ps)
    return {c: (p, a, m, label(a, m)) for c, p, a, m in zip(PREDICTORS[1:], ps, adj, meds)}


def main():
    t0 = time.time()
    gates = []
    ne = pd.read_csv(f"{A}/m12_15/m12_15_node_mae.csv", keep_default_na=False, na_values=[""])
    ne["seed"] = ne["seed"].astype(str)
    ne["name"] = np.where(ne["predictor"] == "H", ne["model"], ne["predictor"])
    stoch = ne["name"].isin(STOCH)
    ne = ne[(stoch & (ne["seed"] == "mean")) | (~stoch & ne["seed"].isin(["-", "17"]))]
    ne = ne[(ne["subset"] == "all") & ne["group"].isin(["TEST_IN", "TEST_OUT"])
            & ((ne["train_source"] == "G") | (ne["predictor"] != "H"))]
    w = pd.read_csv(f"{A}/m12_11/m12_11_rain_windows.csv")
    w = w[w["group"].isin(["TEST_IN", "TEST_OUT"])][["node_id", "site", "year"]]
    ne = ne.merge(w, on="node_id", how="left")
    ne["cluster"] = ne["site"] + "_" + ne["year"].astype(str)
    cnt = ne.groupby(["node_id", "name"]).size()
    g1 = bool(ne["cluster"].notna().all() and ne["node_id"].nunique() == 48 and set(ne["name"]) == set(PREDICTORS)
              and (cnt == 1).all() and ne["mae"].notna().all())
    gates.append({"gate_id": "G1_INPUTS", "status": "PASS" if g1 else "FAIL",
                  "observed": {"nodes": int(ne["node_id"].nunique()), "clusters": int(ne["cluster"].nunique())}})
    if not g1:
        raise SystemExit("G1 FAIL")

    # node level (G2)
    M = ne.pivot_table(index="node_id", columns="name", values="mae", aggfunc="first")[PREDICTORS]
    nodelab = wil_labels(M[PREDICTORS[1:]].sub(M["P0"], axis=0))
    ref = pd.read_csv(f"{A}/m12_15/m12_15_model_comparison.csv")
    ref = ref[(ref["group"] == "ALL") & ref["label_vs_p0"].notna()].set_index("predictor")["label_vs_p0"]
    g2 = all(ref.get(c) == nodelab[c][3] for c in PREDICTORS[1:])
    gates.append({"gate_id": "G2_NODE_LABELS_EQUAL_M12_15", "status": "PASS" if g2 else "FAIL",
                  "observed": {c: [nodelab[c][3], ref.get(c)] for c in PREDICTORS[1:]}})

    # cluster level
    S = ne.pivot_table(index="cluster", columns="name", values="sum_abs_err", aggfunc="sum")[PREDICTORS]
    Nn = ne.pivot_table(index="cluster", columns="name", values="n_pairs", aggfunc="sum")[PREDICTORS]
    C = S / Nn
    D = C[PREDICTORS[1:]].sub(C["P0"], axis=0)
    cl = wil_labels(D)
    rng = np.random.default_rng(SEED)
    ix = rng.integers(0, len(C), (N_BOOT, len(C)))
    rows = []
    for c in PREDICTORS[1:]:
        sa, sb, n = S[c].to_numpy(), S["P0"].to_numpy(), Nn[c].to_numpy()
        bd = (sa[ix].sum(1) - sb[ix].sum(1)) / n[ix].sum(1)
        p, a, m, lab = cl[c]
        rows.append({"predictor": c, "n_clusters": len(C), "pooled_diff_vs_p0": float((sa.sum() - sb.sum()) / n.sum()),
                     "ci95_lo": float(np.percentile(bd, 2.5)), "ci95_hi": float(np.percentile(bd, 97.5)),
                     "cluster_median_diff": m, "n_clusters_better": int((D[c] < 0).sum()),
                     "wilcoxon_p": p, "wilcoxon_p_holm": a, "label_cluster": lab, "label_node_m12_15": nodelab[c][3],
                     "provenance": PROV})
    comp = pd.DataFrame(rows)
    R = np.vstack([stats.rankdata(r) for r in C.to_numpy()])
    fr = stats.friedmanchisquare(*[C[c].to_numpy() for c in PREDICTORS])
    k, N = len(PREDICTORS), len(C)
    q = float(stats.studentized_range.ppf(0.95, k, np.inf) / np.sqrt(2))
    cd = q * np.sqrt(k * (k + 1) / (6 * N))
    mr = dict(zip(PREDICTORS, R.mean(axis=0).tolist()))
    fried = {"n_clusters": N, "statistic": float(fr.statistic), "p_value": float(fr.pvalue), "critical_difference": cd,
             "mean_rank": mr, "p0_rank1": min(mr, key=mr.get) == "P0",
             "not_distinguishable_from_best": [c for c in PREDICTORS if mr[c] - min(mr.values()) <= cd]}
    loso = []
    for site in sorted(ne["site"].unique()):
        keep = [x for x in C.index if not x.startswith(site + "_")]
        lab = wil_labels(D.loc[keep])
        for c in PREDICTORS[1:]:
            loso.append({"site_removed": site, "n_clusters": len(keep), "predictor": c, "wilcoxon_p_holm": lab[c][1],
                         "cluster_median_diff": lab[c][2], "label": lab[c][3], "provenance": PROV})
    loso = pd.DataFrame(loso)
    os.makedirs(OUT, exist_ok=True)
    comp.to_csv(os.path.join(OUT, P + "cluster_comparison.csv"), index=False, lineterminator="\n")
    loso.to_csv(os.path.join(OUT, P + "loso.csv"), index=False, lineterminator="\n")
    with open(os.path.join(OUT, P + "friedman.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(fried, f, indent=2)
        f.write("\n")
    with open(os.path.join(OUT, P + "gate_result.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"milestone": "m12_23", "overall": "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL",
                   "gates": gates}, f, indent=2, default=str)
        f.write("\n")
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    with open(os.path.join(OUT, P + "environment.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                   "scipy": __import__("scipy").__version__, "runtime_s": round(time.time() - t0, 1), "git_head": head}, f, indent=2)
        f.write("\n")
    better = comp[comp["label_cluster"] == "BETTER_THAN_P0"]["predictor"].tolist()
    changed = comp[comp["label_cluster"] != comp["label_node_m12_15"]]["predictor"].tolist()
    lines = ["# m12_23 report: forecaster-vs-P0 tests with the rain site-year as unit", "",
             "Post hoc (plan `artifacts/decisions/m12_23_plan.md`). SIMULATED_SENSOR; GPM rain HISTORICAL_REMOTE_SENSING. "
             "No operational claim.", "",
             f"Gates: {', '.join(g['gate_id'] + ' ' + g['status'] for g in gates)}. Clusters: {N}.", "",
             "| Forecaster | Pooled diff vs P0 | 95% CI (cluster boot) | Clusters better | p Holm | Label (cluster) | Label (node, m12_15) |",
             "|---|---|---|---|---|---|---|"]
    for _, r in comp.iterrows():
        lines.append(f"| {r['predictor']} | {r['pooled_diff_vs_p0']:.3f} | [{r['ci95_lo']:.3f}; {r['ci95_hi']:.3f}] | "
                     f"{r['n_clusters_better']}/{N} | {r['wilcoxon_p_holm']:.3g} | {r['label_cluster']} | {r['label_node_m12_15']} |")
    lines += ["", f"Friedman (clusters): p = {fried['p_value']:.3g}, CD = {cd:.2f}; mean rank P0 = {mr['P0']:.2f}; "
              f"not distinguishable from best: {', '.join(fried['not_distinguishable_from_best'])}.", "",
              "Leave-one-site-out labels: " + "; ".join(
                  f"{s}: " + ", ".join(f"{r['predictor']} {r['label']}" for _, r in loso[loso['site_removed'] == s].iterrows()
                                      if r['label'] != 'NO_DIFFERENCE') for s in loso['site_removed'].unique()), "",
              "## Reading (fixed in the plan)", "",
              ("No forecaster is better than P0 with the site-year as unit." if not better else
               "BETTER at cluster level: " + ", ".join(better) + "."),
              ("Labels unchanged from m12_15." if not changed else "Labels changed: " + ", ".join(changed) + "."), ""]
    txt = "\n".join(lines) + "\n"
    with open(os.path.join(OUT, P + "report.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    print(txt)


def mirror():
    os.makedirs(f"{A}/m12_23", exist_ok=True)
    for fn in ("cluster_comparison.csv", "loso.csv", "friedman.json", "gate_result.json", "environment.json", "report.md"):
        shutil.copy2(f"{OUT}/{P}{fn}", f"{A}/m12_23/{P}{fn}")
    shutil.copy2(f"{OUT}/{P}gate_result.json", f"artifacts/gates/{P}gate_result.json")
    os.makedirs("reports", exist_ok=True)
    shutil.copy2(f"{OUT}/{P}report.md", f"reports/{P}report.md")


if __name__ == "__main__":
    mirror() if "--mirror" in sys.argv else main()
