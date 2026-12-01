"""m14_6 amendment A3 section 4 (main): S1 and S2, descriptive, no verdict changes. Written after confirm (deviation D18).

S1: Q14_6a without the 3 SATURATED runs. The measured CONFIRM series are scored again with the official spec; the run
stops unless every count equals the official m14_6_cell_metrics.csv. Same tau, h, A3 model, metrics, bounds and 98.33 %
CIs. Strata have 22, 21 or 20 runs, so the run indices are drawn stratum by stratum from one rng(17).
S2: analytic FS with the soil saturated to the surface (h(z) = z) for every cell of the 3 runs; nothing is scored there.

    python experiments/temporal/m14/run_m14_6_a3_sensitivity.py
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_m14_6_confirm as M6  # noqa: E402

M2, M3, WSR = M6.M2, M6.M3, M6.WSR


def q14_6a(st, spec, branches):
    """The Q14_6a numbers of M6.tables() for strata of unequal size."""
    rng = np.random.default_rng(M6.BOOT_SEED)
    Br = np.concatenate([np.tensordot(st.weights(rng.integers(0, len(b[1]), (M6.N_BOOT, len(b[1]))), len(b[1])), b[3],
                                      (1, 0)) for b in st.blocks], axis=1)
    pt, br, bc = M6.metrics(st.point()), M6.metrics(Br), M6.metrics(st.boot_cells()[0])
    w, out = st.dets.index(WSR), {}
    for b, d in branches.items():
        i = st.dets.index(d)
        dl = {m: float(pt[m][i] - pt[m][w]) for m in ("E_12", "D", "FA", "H")}
        c = {(m, n): M6.ci(x[m][:, i] - x[m][:, w], M6.CI_BRANCH) for m in ("E_12", "D") for n, x in (("run", br),
                                                                                                    ("cell", bc))}
        v, cond = M6.branch_verdict(dl["E_12"], c["E_12", "run"], c["E_12", "cell"], c["D", "run"], dl["FA"], dl["H"])
        out[b] = {"verdict": v, "detector": d, "spec": spec[d], "conditions": cond, "delta": dl,
                  "E_12": [float(pt["E_12"][w]), float(pt["E_12"][i])], "dE12_ci_run": c["E_12", "run"],
                  "dE12_ci_cell": c["E_12", "cell"], "dD_ci_run": c["D", "run"]}
    return {"overall": M6.overall_verdict({b: v["verdict"] for b, v in out.items()}), "branches": out,
            "n_cells": len(st.cells), "n_episode_nodes": int(st.point()[:, 0, M6.F_EP].sum()),
            "runs_per_stratum": {"|".join(b[0]): len(b[1]) for b in st.blocks}}


def main():
    M6.set_out("results/m14_6")
    log = M6.log
    log("A3 sensitivity S1/S2 start (descriptive, after confirm)")
    sel, ver = M6.read_json("selected.json"), M6.read_json("verdict.json")
    spec = {d: v for d, v in M6.detector_spec(sel).items() if d in ("A1", "A2", sel["A3"])}
    branches = {"A1": "A1", "A2": "A2", "A3": sel["A3"]}
    ctx, runs, obs = M6.context6(), M6.confirm_runs(), M6.obs_confirm()
    sc = M6.Scorer6([WSR, *spec])
    M6.run_pass("CONFIRM (S1)", runs, obs, ctx, M6.Models6(), sorted({v[0] for v in spec.values()}),
                M6.make_alarms(spec), sc)
    ref = pd.read_csv(M6.path("cell_metrics.csv"))
    ref = ref[ref["mode"] == "measured"]
    same, obs_cmp = M6.M5A.compare_cm(M3.cell_metrics(sc.acc), ref, [WSR, *spec])
    log(f"rescored measured series equal the official cell metrics: {same}")
    if not same:
        raise SystemExit(f"rescoring differs from confirm: {obs_cmp}")
    sat = set(M6.A3_SATURATED)
    s1 = q14_6a(M6.Strata(sc, runs[~runs["name"].isin(sat)].reset_index(drop=True), "measured"), spec, branches)
    s1["label_differs_from_main"] = {b: v["verdict"] != ver["Q14_6a"]["branches"][b]["verdict"]
                                     for b, v in s1["branches"].items()}
    # S2
    s2 = []
    for t in runs[runs["name"].isin(sat)].to_dict("records"):
        vg = ctx["vgd"][t["soil"]]
        n_sat = n_at_s = n_before = n_unseen = 0
        cells = M3.truth_cells(t, obs[t["name"]], ctx)
        for c in cells:
            _, _, z, coh, phi, bq = c["key"]
            fs = float(M2.fs_infinite_slope(z, vg["ths"], vg["thr"], vg["ths"], z,
                                            float(ctx["site_df"].loc[t["site"], f"beta_p{bq}_deg"]), coh, phi,
                                            ctx["gamma_d"]))
            n_sat += fs < 1
            n_at_s += c["fs"][-1] < 1
            n_before += len(c["k"]) > 0
            n_unseen += fs < 1 and not c["fs"][-1] < 1
        s2.append({"run": t["name"], "sat_hour": len(obs[t["name"]]), "n_cells": len(cells),
                   "n_cells_fs_saturated_lt_1": int(n_sat), "n_cells_fs_lt_1_at_cut": int(n_at_s),
                   "n_cells_fs_saturated_lt_1_but_not_at_cut": int(n_unseen),
                   "n_cells_with_episode_before_cut": int(n_before)})
    M6.write_json("a3_sensitivity.json", {"S1": s1, "S2": s2, "rescore_equals_official": obs_cmp,
                                          "note": "descriptive; amendment A3 (main) section 4; after confirm, D18"})
    log(f"S1 {s1['overall']} { {b: v['verdict'] for b, v in s1['branches'].items()} }; S2 {M6.jdump(s2)}")


if __name__ == "__main__":
    main()
