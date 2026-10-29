"""m12_18 addendum 3: descriptive TEST-in/TEST-out mechanism reread (artifacts/decisions/m12_18_addendum3_mechanism.md).

Reads existing m12_8 / m12_10 results only. Run from the repo root:
python experiments/iot/m12/run_m12_18_mechanism.py  (then --mirror)
"""
import json
import os
import shutil
import sys

import numpy as np
import pandas as pd

OUT, P, A = "results/m12_18", "m12_18_", "artifacts/results"
RS = {"markov": "SIMULATED:markov_m12_7", "gpm": "HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily"}
GROUPS = ["TEST_IN", "TEST_OUT"]


def load(path, qv=None):
    e = pd.read_csv(path)
    if qv is not None:
        e = e[(e["threshold_set"] == qv) & (e["rain_split"] == "triangle")]
    e = e[e["detector"].isin(["W1", "W2"]) & ~e["excluded"].astype(bool)].copy()
    e["seed"] = e["seed"].astype(int)
    return e


def hodges_lehmann(d):
    w = (d[:, None] + d[None, :]) / 2
    return float(np.median(w[np.triu_indices(len(d))]))


def main():
    os.makedirs(OUT, exist_ok=True)
    sc = {"markov": load(f"{A}/m12_8/m12_8_warning_events.csv"),
          "gpm_QV1": load(f"{A}/m12_10/m12_10_warning_events.csv", "QV1"),
          "gpm_QV2": load(f"{A}/m12_10/m12_10_warning_events.csv", "QV2")}
    old = pd.read_csv(f"{A}/m12_18/m12_18_interaction.csv")
    rows, errs = [], []
    for name, e in sc.items():
        for g in GROUPS:
            x = e[e["group"] == g]
            a = x[x["detector"] == "W2"].set_index(["seed", "t_c"])
            b = x[x["detector"] == "W1"].set_index(["seed", "t_c"])
            j = a[["detected", "lead_h"]].join(b[["detected", "lead_h"]], lsuffix="2", rsuffix="1")
            d1, d2 = j["detected1"].astype(bool), j["detected2"].astype(bool)
            p = j[d1 & d2].reset_index()
            d = (p["lead_h2"] - p["lead_h1"]).to_numpy(float)
            i = p["seed"] % 1000
            slow = ((i >= 40) & (i <= 43)).to_numpy()
            fast = ((i >= 44) & (i <= 47)).to_numpy()
            r = {"scenario": name, "group": g, "n_events": len(j),
                 "det_W1": int(d1.sum()), "det_W2": int(d2.sum()),
                 "timely_W1": int((d1 & (j["lead_h1"] > 0)).sum()), "timely_W2": int((d2 & (j["lead_h2"] > 0)).sum()),
                 "n_paired": len(d), "n_W2_earlier": int((d > 0).sum()), "n_equal": int((d == 0).sum()),
                 "n_W2_later": int((d < 0).sum()),
                 "n_capped_equal": int(((p["lead_h1"] >= 24 - 1e-9) & (p["lead_h2"] >= 24 - 1e-9)).sum()),
                 "median_h": float(np.median(d)), "mean_h": float(d.mean()), "hodges_lehmann_h": hodges_lehmann(d),
                 "n_paired_slow": int(slow.sum()) if g == "TEST_OUT" else None,
                 "median_slow_h": float(np.median(d[slow])) if g == "TEST_OUT" and slow.any() else None,
                 "n_paired_fast": int(fast.sum()) if g == "TEST_OUT" else None,
                 "median_fast_h": float(np.median(d[fast])) if g == "TEST_OUT" and fast.any() else None,
                 "provenance": "SIMULATED_SENSOR", "rain_source": RS["markov" if name == "markov" else "gpm"]}
            rows.append(r)
            qv = "QV1" if name in ("markov", "gpm_QV1") else "QV2"
            ref = old[(old["threshold_set_gpm"] == qv) & (old["group"] == g)].iloc[0]
            errs.append(abs(r["median_h"] - (ref["L_markov_h"] if name == "markov" else ref["L_gpm_h"])))
    res = pd.DataFrame(rows)
    res.to_csv(f"{OUT}/{P}mechanism.csv", index=False, lineterminator="\n")
    sp = pd.read_csv(f"{A}/m12_8/m12_8_sim_params.csv")
    cols = ["k_20", "k_40", "k_60", "rain_mean_mm"]
    pr = sp.groupby("group")[cols].agg(["min", "max"])
    pr.columns = [f"{c}_{s}" for c, s in pr.columns]
    pr = pr.reset_index()
    pr["provenance"], pr["rain_source"] = "SIMULATED_SENSOR", RS["markov"]
    pr.to_csv(f"{OUT}/{P}param_ranges.csv", index=False, lineterminator="\n")
    gate = {"task": "m12_18_addendum3", "plan": "artifacts/decisions/m12_18_addendum3_mechanism.md",
            "median_matches_interaction": bool(max(errs) <= 1e-9), "max_abs_err": float(max(errs)),
            "provenance_cols": all({"provenance", "rain_source"} <= set(t.columns) for t in (res, pr))}
    gate["all_pass"] = gate["median_matches_interaction"] and gate["provenance_cols"]
    with open(f"{OUT}/{P}gate_result_mechanism.json", "w", newline="\n") as f:
        json.dump(gate, f, indent=2)
    print(res.drop(columns=["provenance", "rain_source"]).to_string())
    print(pr.round(4).to_string())
    print(gate)


def mirror():
    for fn in (f"{P}mechanism.csv", f"{P}param_ranges.csv", f"{P}gate_result_mechanism.json", f"{P}report.md"):
        shutil.copy2(f"{OUT}/{fn}", f"{A}/m12_18/{fn}")
    shutil.copy2(f"{OUT}/{P}gate_result_mechanism.json", f"artifacts/gates/{P}gate_result_mechanism.json")
    shutil.copy2(f"{OUT}/{P}report.md", f"reports/{P}report.md")


if __name__ == "__main__":
    mirror() if "--mirror" in sys.argv else main()
