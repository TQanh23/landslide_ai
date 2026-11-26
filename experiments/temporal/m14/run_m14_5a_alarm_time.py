"""m14_5a: descriptive appendix to m14_5 - alarm on-time and pooled detection (written after EVAL was seen).

Descriptive only: no verdict changes, no new tau for the main result, no retraining, no new features. Everything of
m14_5 is imported from run_m14_5_ai_fs.py (saved models, node features, pass_runs, Scorer, alarms, run lists); the
m14_5 script and its outputs are read only. The alarms are rebuilt from the saved models and checked against
m14_5_cell_metrics.csv (EVAL, every detector; SELECT, WSR) and m14_5_selection_grid.csv (SELECT, main tau) (gate A2).
Metrics (prompt, fixed before computing): on-time share of season bins per node, hours on per 30 days, alarm episode
length, on-time outside every [t_FS - 72 h, t_FS + 24 h] of a scored cell, pooled / mean detection, and a descriptive
HGB tau whose SELECT on-time share is closest to WSR's.
The truth is FS < 1 of a model, not a real landslide; upper bound inside the simulation. Experimental prototype.

Run from the repo root:
    python experiments/temporal/m14/run_m14_5a_alarm_time.py run
    python experiments/temporal/m14/run_m14_5a_alarm_time.py mirror   # after the report
"""
import argparse
import importlib.util
import json
import os
import shutil
import sys
import warnings
from collections import defaultdict

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M5 = load_module(os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_m14_5_ai_fs.py"), "run_m14_5_ai_fs")
M3, M4, M2 = M5.M3, M5.M4, M5.M2
sha256, jdump = M5.sha256, M5.jdump

OUT = "results/m14_5a"
P = "m14_5a_"
M145 = "results/m14_5"
MAN = "artifacts/results/m14_5/m14_5_mirror_manifest.json"
BPH, CELL, WSR, TAU = M5.BPH, M5.CELL, M5.WSR, M5.TAU
LOOK, AFTER = M3.LOOK_H * BPH, M3.AFTER_H * BPH
MAIN_MODELS = ["HGB", "LR", "GRU", "HGB60R"]
TOL = 1e-9
HOURS_30D = 30 * 24
NOTE = "Phụ lục viết sau khi đã thấy EVAL; chỉ mô tả, không phải phép thử đăng ký trước."


class TimeScorer(M5.Scorer):
    """m14_5 Scorer plus on-time per node, alarm episode lengths and on-time outside the danger zones of each cell."""

    def __init__(self, full, grid=()):
        super().__init__(full, grid)
        self.nodes = []
        self.dur = defaultdict(list)
        self.out = defaultdict(lambda: np.zeros(3))  # (cell, split, mode, det) -> on bins, outside bins, season days

    def score(self, t, s, alarms, cells, ts, local, mask):
        super().score(t, s, alarms, cells, ts, local, mask)
        mb = np.repeat(np.asarray(mask), BPH)
        n_days = int(local[mask].nunique())
        zones = {}
        for c in cells:
            kb = c["b"].tobytes()
            if kb not in zones:
                z = np.zeros(len(mb), bool)
                for b in c["b"]:
                    z[max(0, b - LOOK):b + AFTER + 1] = True
                zones[kb] = (z, [])
            zones[kb][1].append(c["key"])
        for d, a in alarms.items():
            on = a & mb
            n_on = int(on.sum())
            e = np.array(M5.episodes(a), dtype=int).reshape(-1, 2)
            e = e[mb[e[:, 0]]] if len(e) else e
            self.dur[(t["split"], s["mode"], d)] += ((e[:, 1] - e[:, 0] + 1) / BPH).tolist()
            self.nodes.append({"split": t["split"], "mode": s["mode"], "detector": d, "run": t["name"],
                               "column": t["column"], "node_k": s["k"], "on_bins": n_on,
                               "season_bins": int(mb.sum()), "n_alarm_episodes": int(len(e))})
            for z, keys in zones.values():
                outside = int((on & ~z).sum())
                for k in keys:
                    self.out[(k, t["split"], s["mode"], d)] += [n_on, outside, n_days]


def model_of(d):
    return "WSR" if d == WSR else d.rsplit("_t", 1)[0]


def tau_of(d):
    return None if d == WSR else float(TAU[int(d[-2:])])


def q(x, p):
    x = np.asarray(x, dtype=float)
    return float(np.percentile(x, p)) if len(x) else None


def gate_a1(models):
    man = json.load(open(MAN, encoding="utf-8"))["files"]
    bad = [f for f, v in man.items() if sha256(os.path.join(M145, f)) != v["sha256"]]
    names = models.check_names()
    ok = not bad and all(names.values())
    return {"gate_id": "A1_INPUTS_MODELS", "status": "PASS" if ok else "FAIL",
            "observed": {"n_files": len(man), "sha256_mismatch": bad, "feature_names_equal_manifest": names}}


def compare_cm(cm, ref, dets):
    r = ref[ref["detector"].isin(dets)]
    c = cm[cm["detector"].isin(dets)]
    key = CELL + ["site", "split", "mode", "detector"]
    m = r.merge(c, on=key, suffixes=("_r", "_c"))
    diff = {f: float(np.nanmax(np.abs(m[f + "_r"].to_numpy(float) - m[f + "_c"].to_numpy(float)), initial=0.0))
            for f in M4.CM_FIELDS}
    nan_eq = all(bool((m[f + "_r"].isna() == m[f + "_c"].isna()).all()) for f in M4.CM_FIELDS)
    return (len(m) == len(r) and all(v <= TOL for v in diff.values()) and nan_eq,
            {"rows_ref": len(r), "rows_rebuilt_matched": len(m), "max_abs_diff": diff, "nan_pattern_equal": nan_eq})


def alarm_time(sc, cm, dets_modes):
    nd = pd.DataFrame(sc.nodes)
    nd["on_frac"] = nd["on_bins"] / nd["season_bins"]
    rows = []
    for split, mode, d in dets_modes:
        g = nd[(nd["split"] == split) & (nd["mode"] == mode) & (nd["detector"] == d)]
        scored = M3.scored(cm, split, mode, d) if d in sc.full else None
        keys = ({tuple(r[c] for c in CELL) for _, r in scored.iterrows()} if scored is not None
                else {k for k in sc.g_ep if sc.g_ep[k] > 0})
        o = [sc.out[(k, split, mode, d)] for k in keys]
        of = [v[1] / v[0] for v in o if v[0] > 0]
        oh = [v[1] / BPH / (v[2] / 30.0) for v in o if v[2] > 0]
        du = sc.dur[(split, mode, d)]
        rows.append({"split": split, "mode": mode, "model": model_of(d), "detector": d, "tau": tau_of(d),
                     "n_nodes": len(g), "on_frac_median": q(g["on_frac"], 50), "on_frac_p10": q(g["on_frac"], 10),
                     "on_frac_p90": q(g["on_frac"], 90), "on_frac_pooled": float(g["on_bins"].sum() / g["season_bins"].sum()),
                     "hours_on_per_30d_median": q(g["on_frac"] * HOURS_30D, 50),
                     "hours_on_per_30d_p10": q(g["on_frac"] * HOURS_30D, 10),
                     "hours_on_per_30d_p90": q(g["on_frac"] * HOURS_30D, 90),
                     "n_alarm_episodes": len(du), "episode_h_median": q(du, 50), "episode_h_p90": q(du, 90),
                     "n_scored_cells": len(keys), "outside_frac_median": q(of, 50), "outside_frac_p10": q(of, 10),
                     "outside_frac_p90": q(of, 90), "outside_hours_per_30d_median": q(oh, 50)})
    return pd.DataFrame(rows)


def pooled(cm, dets_modes):
    rows = []
    for split, mode, d in dets_modes:
        for col in ["ALL"] + list(M5.DOMAIN):
            s = M3.scored(cm, split, mode, d, columns=None if col == "ALL" else [col])
            if s.empty:
                continue
            rows.append({"split": split, "mode": mode, "model": model_of(d), "detector": d, "tau": tau_of(d),
                         "column": col, "n_cells": len(s), "n_episode_nodes": int(s["n_episodes"].sum()),
                         "n_detected": int(s["n_detected"].sum()),
                         "detection_pooled": float(s["n_detected"].sum() / s["n_episodes"].sum()),
                         "detection_mean": float(s["detection_rate"].mean()),
                         "detection_median": float(s["detection_rate"].median()),
                         "share_cells_detection_1": float((s["detection_rate"] >= 1 - TOL).mean()),
                         "false_per_30d_median": float(s["false_per_30d"].median())})
    return pd.DataFrame(rows)


def run():
    os.makedirs(OUT, exist_ok=True)
    M5.SEQ.update(n=None, path=os.path.join(OUT, P + "run_log.txt"))  # m14_5a log; M5.OUT stays results/m14_5 (read)
    log = M5.log
    log(f"m14_5a start (descriptive appendix). {NOTE}")
    models = M5.Models()
    gates = [gate_a1(models)]
    log(f"{gates[0]['gate_id']} {gates[0]['status']}: {jdump(gates[0]['observed'])[:800]}")
    if gates[0]["status"] != "PASS":
        raise SystemExit("A1 FAIL: stop")
    sel = M5.read_json("selected.json")
    ch = sel["chosen"]
    main = {m: M5.det_name(m, v["main"]["i"]) for m, v in ch.items() if v["main"]}
    full_eval = {WSR} | {M5.det_name(m, v[w]["i"]) for m, v in ch.items() for w in ("main", "sub") if v[w]}
    hgb_nl = {M5.det_name("HGB", ch["HGB"][w]["i"]) for w in ("main", "sub") if ch["HGB"][w]}
    hgb_grid = [M5.det_name("HGB", i) for i in range(len(TAU))]

    # ---- SELECT: WSR + main tau of every model (full), HGB tau grid (counts and on-time)
    grid = sorted(set(main.values()) | set(hgb_grid))
    sc_s = TimeScorer(full={WSR} | set(main.values()), grid=grid)

    def alarms_s(s, r72b):
        a = {WSR: M5.wsr_alarm(s["X"][:, 2], r72b)}
        if s["mode"] == "measured":
            for d in grid:
                a[d] = M5.ai_alarm(s["p"][model_of(d)], TAU[int(d[-2:])], len(s["X"]))
        else:
            for d in hgb_nl & {main["HGB"]}:
                a[d] = M5.ai_alarm(s["p"]["HGB"], TAU[int(d[-2:])], len(s["X"]))
        return a

    M5.pass_runs("SELECT", models, sc_s, alarms_s)
    cm_s = M3.cell_metrics(sc_s.acc)
    ref = pd.read_csv(os.path.join(M145, "m14_5_cell_metrics.csv"))
    ok_s, obs_s = compare_cm(cm_s, ref[ref["split"] == "SELECT"], [WSR])
    sg = pd.read_csv(os.path.join(M145, "m14_5_selection_grid.csv"))
    grid_chk = {}
    for m, d in main.items():
        keys = {k for k in sc_s.g_ep if k[0] != m[5:]} if m.startswith("LOSO_") else None
        got = sc_s.grid_table(keys).set_index("detector").loc[d]
        want = sg[(sg["model"] == m) & (sg["detector"] == d)].iloc[0]
        grid_chk[m] = max(abs(got[f] - want[f]) for f in ("detection_mean", "detection_median", "false_per_30d_median"))
    ok_g = all(v <= TOL for v in grid_chk.values())
    log(f"A2 SELECT: WSR cell metrics {ok_s}; main tau vs selection_grid {ok_g} {jdump(grid_chk)}")
    # ---- descriptive HGB tau with SELECT on-time share closest to WSR (median over nodes)
    at_s = alarm_time(sc_s, cm_s, [("SELECT", "measured", d) for d in [WSR] + hgb_grid])
    w_on = at_s.loc[at_s["detector"] == WSR, "on_frac_median"].iloc[0]
    hg = at_s[at_s["model"] == "HGB"].assign(gap=lambda x: (x["on_frac_median"] - w_on).abs())
    best = hg[hg["gap"] <= hg["gap"].min() + TOL].sort_values("tau").iloc[-1]
    d_match = best["detector"]
    log(f"matched on-time (descriptive): WSR SELECT median on-share {w_on:.5f}; HGB {d_match} tau {best['tau']:.5g} "
        f"on-share {best['on_frac_median']:.5f}")

    # ---- EVAL: m14_5 full set + matched tau
    sc_e = TimeScorer(full=full_eval | {d_match})

    def alarms_e(s, r72b):
        a = {WSR: M5.wsr_alarm(s["X"][:, 2], r72b)}
        for d in (full_eval - {WSR}) | {d_match} if s["mode"] == "measured" else hgb_nl:
            a[d] = M5.ai_alarm(s["p"][model_of(d)], TAU[int(d[-2:])], len(s["X"]))
        return a

    M5.pass_runs("EVAL", models, sc_e, alarms_e)
    cm_e = M3.cell_metrics(sc_e.acc)
    ok_e, obs_e = compare_cm(cm_e, ref[ref["split"] == "EVAL"], sorted(full_eval))
    a2 = {"gate_id": "A2_ALARMS_REPRODUCE_M14_5", "status": "PASS" if ok_s and ok_g and ok_e else "FAIL",
          "observed": {"select_wsr_cell_metrics": obs_s, "select_main_tau_vs_selection_grid_max_abs": grid_chk,
                       "eval_cell_metrics_all_detectors": obs_e, "tol": TOL}}
    gates.append(a2)
    log(f"{a2['gate_id']} {a2['status']}: {jdump(a2['observed'])[:1500]}")
    if a2["status"] != "PASS":
        M5.write_text(os.path.join(OUT, P + "gate_result.json"), jdump({"task": "m14_5a", "gates": gates}, indent=2) + "\n")
        raise SystemExit("A2 FAIL: rebuilt alarms differ from m14_5: stop")

    # ---- tables
    cm = pd.concat([cm_s, cm_e], ignore_index=True)
    dm = ([(sp, "measured", main[m]) for sp in ("SELECT", "EVAL") for m in MAIN_MODELS]
          + [(sp, "measured", WSR) for sp in ("SELECT", "EVAL")]
          + [(sp, "noiseless", d) for sp in ("SELECT", "EVAL") for d in (WSR, main["HGB"])])
    dm.sort(key=lambda x: (x[0] != "SELECT", x[1], x[2]))
    at = pd.concat([alarm_time(sc_s, cm_s, [x for x in dm if x[0] == "SELECT"]),
                    alarm_time(sc_e, cm_e, [x for x in dm if x[0] == "EVAL"] + [("EVAL", "measured", d_match)])],
                   ignore_index=True)
    pdt = pooled(cm, dm + [("EVAL", "measured", d_match)])
    at.to_csv(os.path.join(OUT, P + "alarm_time.csv"), index=False, lineterminator="\n")
    pdt.to_csv(os.path.join(OUT, P + "pooled_detection.csv"), index=False, lineterminator="\n")
    mrows = []
    for d, role in ((WSR, "WSR"), (main["HGB"], "HGB main tau"), (d_match, "HGB tau matched on-time (descriptive)")):
        for sp in ("SELECT", "EVAL"):
            a_ = at_s if sp == "SELECT" else at
            a_ = a_[(a_["split"] == sp) & (a_["mode"] == "measured") & (a_["detector"] == d)]
            p_ = pdt[(pdt["split"] == sp) & (pdt["mode"] == "measured") & (pdt["detector"] == d) & (pdt["column"] == "ALL")]
            g_ = sc_s.grid_table().set_index("detector") if sp == "SELECT" else None
            row = {"role": role, "detector": d, "tau": tau_of(d), "split": sp,
                   "on_frac_median": a_["on_frac_median"].iloc[0] if len(a_) else None,
                   "hours_on_per_30d_median": a_["hours_on_per_30d_median"].iloc[0] if len(a_) else None}
            if len(p_):
                row.update({k: p_[k].iloc[0] for k in ("detection_median", "detection_mean", "detection_pooled",
                                                        "false_per_30d_median")})
            elif g_ is not None and d in g_.index:
                row.update({"detection_median": g_.loc[d, "detection_median"], "detection_mean": g_.loc[d, "detection_mean"],
                            "false_per_30d_median": g_.loc[d, "false_per_30d_median"]})
            mrows.append(row)
    pd.DataFrame(mrows).to_csv(os.path.join(OUT, P + "matched_ontime.csv"), index=False, lineterminator="\n")
    rc, msg = M2.run_pytest("tests/")
    gates.append({"gate_id": "A3_PYTEST", "status": "PASS" if rc == 0 else "FAIL",
                  "observed": {"returncode": rc, "summary": msg}})
    log(f"A3_PYTEST {gates[-1]['status']}: {msg}")
    M5.write_text(os.path.join(OUT, P + "gate_result.json"), jdump(
        {"task": "m14_5a", "overall_status": "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL",
         "note": NOTE, "gates": gates, "matched_tau": {"detector": d_match, "tau": tau_of(d_match),
                                                       "wsr_select_on_frac_median": w_on},
         "definitions": {
             "on_frac": "alarm-on 10-min bins in local 1 May - 31 Oct / season bins, per node",
             "episode_h": "(last on bin - start bin + 1) / 6 of each alarm episode starting in the season (6 h gap)",
             "outside_frac": "per scored cell: on bins outside every [b - 432, b + 144] of the cell's danger episodes "
                             "in the run / on bins, pooled over nodes and runs; median over scored cells",
             "matched_tau": "HGB tau of the plan grid whose SELECT median on_frac is closest to WSR's; ties -> larger"}},
        indent=2) + "\n")
    log("m14_5a done")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m14_5a/m14_5a_report.md first")
    dst = "artifacts/results/m14_5a"
    os.makedirs(dst, exist_ok=True)
    allf = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    for f in allf:
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    M5.write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(os.path.join(OUT, f))}
                                  for f in allf}}, indent=2) + "\n")
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(allf)} files to {dst}")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["run", "mirror"])
    a = ap.parse_args()
    run() if a.stage == "run" else mirror()
