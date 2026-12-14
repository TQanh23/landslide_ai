"""m14_11: operational-readiness metrics of the AI detectors in simulation, from saved m14_7 / m14_10 outputs only.

Plan: artifacts/decisions/m14_11_plan.md; deviations: artifacts/decisions/m14_11_deviations.md. No training, no new tau,
WSR* or feature, no threshold set on CONFIRM. Reads the m14_10 CONFIRM score files of the three sensor levels
(results/m14_10/score/CONFIRM/<run>_<lv>[_ep].parquet), the m14_7 files for H5 (the m14_5 HGB that runs in shadow mode on
the m16_5 dashboard), the model files (inference time, size) and the mirrors under artifacts/results (gate G1).
Imported, not copied: m14_10 (Models, LEVELS, level series through M5.run_rows), m14_7 (runs_of, obs_of, context7,
Models7, CI_BRANCH), m14_6 (vn, md_table), m14_5 (run_rows, git), m14_2 (run_pytest), m14_1 (write_text).
Provenance: node series SIMULATED_SENSOR (noise ranges THIRD_PARTY_SENSOR); h, theta, FS SIMULATED; IMERG rain
HISTORICAL_REMOTE_SENSING; probabilities are model output. Truth = FS < 1 of a model, not a real landslide.
Experimental prototype; no operational claim.

Stages (run from the repo root, in this order):
    python experiments/temporal/m14/run_m14_11_operational.py dev | summarize | latency | report | mirror
"""
import argparse
import importlib.util
import json
import os
import platform
import shutil
import sys
import time
import warnings
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M10 = load("run_m14_10_clean_sensor")  # OUT results/m14_10: score files and models are read there
M7, M6, M5, M3, M2, M1 = M10.M7, M10.M6, M10.M5, M10.M3, M10.M2, M10.M1
sha256, jdump, log, sha_lf = M5.sha256, M5.jdump, M5.log, M7.sha_lf

OUT, P = "results/m14_11", "m14_11_"
PLAN = "artifacts/decisions/m14_11_plan.md"
DEV = "artifacts/decisions/m14_11_deviations.md"
MIRROR = {"m10": "artifacts/results/m14_10", "m10b": "artifacts/results/m14_10b", "m7": "artifacts/results/m14_7"}
PAGE_TIMING = {"m16_2": "artifacts/results/m16_2/m16_2_page_timing.csv",
               "m16_5": "artifacts/results/m16_5/m16_5_page_timing.csv",
               "m16_6": "artifacts/results/m16_6/m16_6_page_timing.csv"}
LEVELS, WSR, BPH, K_NODES, FEATURES, CELL = M10.LEVELS, M10.WSR, M10.BPH, M10.K_NODES, M10.FEATURES, M10.CELL
# plan sections 3, 4 (fixed before any result)
DAYS_PER = 30.0
HEAVY_RATE = 1.0  # node-season "heavy": more than one false alarm per 30 days
MARGIN = 0.05  # BURDEN_NOT_WORSE: CI high of the share difference <= +0.05
CI = M7.CI_BRANCH  # 97.5 % two-sided, two branches (R7, H7)
N_BOOT, BOOT_SEED = 2000, 17
LEAD_L = (2, 6, 12, 24)
LAT_ROW_MAX_S, LAT_SEASON_MAX_S = 1.0, 60.0
LAT_MODELS = ("R7", "H7", "H5")
ALL_MODELS = ("H7", "R7", "H5", "RR", "H_S1", "R_S1", "H_S0", "R_S0")
N_WARM, N_ROW, N_SEASON = 10, 200, 5
G1_TOL = 1e-9
ROLE = {WSR: "luật chính (WSR κ 1, r 80)", "WSR_k0_r80": "WSR* (chọn lại theo mức)", "R7": "ứng viên song song",
        "H7": "nhánh thứ hai", "H5": "đang chạy song song trên dashboard (m16_5)", "RR": "chỉ mưa",
        "H_S1": "học trên S1", "R_S1": "học trên S1", "H_S0": "học trên S0", "R_S0": "học trên S0"}
FAMILY = {"WSR cố định": {lv: WSR for lv in LEVELS}, "WSR*": {"M": WSR, "S1": "WSR_k0_r80", "S0": "WSR_k0_r80"},
          "HGB của mức": {"M": "H7", "S1": "H_S1", "S0": "H_S0"}, "RF của mức": {"M": "R7", "S1": "R_S1", "S0": "R_S0"},
          "RR (chỉ mưa)": {lv: "RR" for lv in LEVELS}}
STATEMENT = ("Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật. Prototype thử nghiệm, không tuyên bố vận hành. "
             "m14_11 đo mức sẵn sàng chạy song song trong mô phỏng, không chứng minh hiệu năng ngoài thực địa.")


# ----------------------------------------------------------------------------- files, log, gates
def set_out(out):
    global OUT
    OUT = out
    os.makedirs(OUT, exist_ok=True)
    M5.SEQ.update(n=None, path=os.path.join(OUT, P + "run_log.txt"))
    M7.cut_torn_line(M5.SEQ["path"])


def path(name):
    return os.path.join(OUT, P + name)


def write_json(name, obj):
    M1.write_text(path(name), jdump(obj, indent=2) + "\n")


def read_json(name):
    with open(path(name), encoding="utf-8") as f:
        return json.load(f)


def write_csv(df, name):
    df.to_csv(path(name), index=False, lineterminator="\n")


def set_gate(gid, ok, observed):
    d = read_json("gate_result.json") if os.path.exists(path("gate_result.json")) else {"task": "m14_11", "gates": {}}
    d["gates"][gid] = {"gate_id": gid, "status": "PASS" if ok else "FAIL", "observed": observed}
    write_json("gate_result.json", d)
    log(f"{gid} {'PASS' if ok else 'FAIL'}: {jdump(observed)[:1500]}")
    if not ok:
        raise SystemExit(f"{gid} FAIL: stop (plan section 5)")


# ----------------------------------------------------------------------------- pure functions (tested)
def unit_rates(c):
    """Counts per (run, cell, series, detector) -> false alarms per 30 days of every unit (NaN without days)."""
    c = c.copy()
    c["rate30"] = np.where(c["n_days"] > 0, c["n_false"] / c["n_days"].where(c["n_days"] > 0) * DAYS_PER, np.nan)
    c["heavy"] = c["rate30"] > HEAVY_RATE
    return c


def burden_stats(u):
    """Plan 3.1 on the units u (rows of unit_rates)."""
    nf = u["n_false"].to_numpy(float)
    if not len(nf):
        return {"n_units": 0}
    return {"n_units": int(len(u)), "season_days_mean": float(u["n_days"].mean()),
            "n_false_mean": float(nf.mean()), "n_false_median": float(np.median(nf)),
            "n_false_p75": float(np.quantile(nf, 0.75)), "n_false_p90": float(np.quantile(nf, 0.9)),
            "n_false_max": float(nf.max()), "share_zero": float((nf == 0).mean()), "share_ge1": float((nf >= 1).mean()),
            "share_heavy": float(u["heavy"].mean()),
            "fa_pooled_30d": float(nf.sum() / u["n_days"].sum() * DAYS_PER) if u["n_days"].sum() else np.nan}


def lead_stats(ep):
    """Plan 3.2 on the episode x series rows ep of one detector (columns detected, lead_h)."""
    n = len(ep)
    det = ep["detected"].astype(bool).to_numpy()
    x = ep.loc[det, "lead_h"].astype(float)
    out = {"n_episode_nodes": int(n), "n_detected": int(det.sum()), "D": det.sum() / n if n else np.nan}
    for q, nm in ((0.1, "p10"), (0.25, "p25"), (0.5, "median"), (0.75, "p75"), (0.9, "p90")):
        out[f"lead_{nm}_h"] = float(x.quantile(q)) if len(x) else np.nan
    for L in LEAD_L:
        k = int((x >= L - M5.TOL).sum())
        out[f"share_det_ge{L}h"] = k / len(x) if len(x) else np.nan
        out[f"E_{L}"] = k / n if n else np.nan
    return out


def boot_weights(strata, n_boot=N_BOOT, seed=BOOT_SEED):
    """Run weights (n_boot, runs): runs resampled with replacement inside each stratum (soil, column), as m14_7."""
    strata = np.asarray(strata)
    rng = np.random.default_rng(seed)
    W = np.zeros((n_boot, len(strata)))
    for s in sorted(set(strata.tolist())):
        idx = np.flatnonzero(strata == s)
        draw = idx[rng.integers(0, len(idx), (n_boot, len(idx)))]
        for b in range(n_boot):
            np.add.at(W[b], draw[b], 1.0)
    return W


def share_delta(W, h_a, h_b, n):
    """Point and bootstrap of share(a) - share(b); h_* heavy units per run, n units per run (same for a and b)."""
    h_a, h_b, n = (np.asarray(v, float) for v in (h_a, h_b, n))
    point = (h_a.sum() - h_b.sum()) / n.sum()
    boot = (W @ h_a - W @ h_b) / (W @ n)
    lo, hi = np.percentile(boot, CI)
    return {"point": float(point), "ci_low": float(lo), "ci_high": float(hi), "share_a": float(h_a.sum() / n.sum()),
            "share_b": float(h_b.sum() / n.sum())}


def burden_label(lo, hi):
    if hi <= MARGIN + M5.TOL:
        return "BURDEN_NOT_WORSE"
    if lo > 0:
        return "BURDEN_WORSE"
    return "BURDEN_UNCLEAR"


def latency_label(rows):
    """rows: {model: {"row_p99_s", "season_median_s"}} for LAT_MODELS."""
    bad = [m for m in LAT_MODELS if not (rows[m]["row_p99_s"] <= LAT_ROW_MAX_S and
                                         rows[m]["season_median_s"] <= LAT_SEASON_MAX_S)]
    return ("LATENCY_FEASIBLE" if not bad else "LATENCY_NOT_FEASIBLE"), bad


def overall_label(qa, qb):
    return "SHADOW_CANDIDATE_INSILICO" if qa == "BURDEN_NOT_WORSE" and qb == "LATENCY_FEASIBLE" else \
        "NOT_SHADOW_CANDIDATE"


# ----------------------------------------------------------------------------- reading the score files
def runs():
    rs = M7.runs_of("CONFIRM")
    return rs[["name", "site", "year", "soil", "column"]].copy()


def score_file(name, lv, ep):
    return os.path.join(M10.OUT, "score", "CONFIRM", f"{name}_{lv}{'_ep' if ep else ''}.parquet")


def h5_file(name, ep):
    return os.path.join(M7.OUT, "score", "CONFIRM", f"{name}{'_ep' if ep else ''}.parquet")


def read_level(rs, lv):
    """Counts and episode rows of every CONFIRM run at level lv (m14_10), with run, site, soil, column."""
    cs, es = [], []
    for t in rs.to_dict("records"):
        c = pd.read_parquet(score_file(t["name"], lv, False))
        cs.append(c.assign(run=t["name"], site=t["site"], soil_run=t["soil"], column_run=t["column"]))
        es.append(pd.read_parquet(score_file(t["name"], lv, True)))
    c, e = pd.concat(cs, ignore_index=True), pd.concat(es, ignore_index=True)
    assert set(c["mode"]) == {lv} and set(e["mode"]) <= {lv}, (lv, set(c["mode"]), set(e["mode"]))
    return c, e


def read_h5(rs):
    """H5 on the measured series of m14_7 (mode measured -> M)."""
    cs, es = [], []
    for t in rs.to_dict("records"):
        c = pd.read_parquet(h5_file(t["name"], False))
        c = c[(c["mode"] == "measured") & (c["detector"] == "H5")]
        cs.append(c.assign(mode="M", run=t["name"], site=t["site"], soil_run=t["soil"], column_run=t["column"]))
        e = pd.read_parquet(h5_file(t["name"], True))
        es.append(e[(e["mode"] == "measured") & (e["detector"] == "H5")].assign(mode="M"))
    return pd.concat(cs, ignore_index=True), pd.concat(es, ignore_index=True)


def read_all(rs):
    C, E = {}, {}
    for lv in LEVELS:
        C[lv], E[lv] = read_level(rs, lv)
    c5, e5 = read_h5(rs)
    C["M"], E["M"] = pd.concat([C["M"], c5], ignore_index=True), pd.concat([E["M"], e5], ignore_index=True)
    return C, E


def detectors(C, lv):
    return list(dict.fromkeys(C[lv]["detector"]))


# ----------------------------------------------------------------------------- G1
def g1(C, E, n_runs=None):
    """Plan section 5, G1. n_runs: only the first n runs, mirror-episode check only (dev)."""
    rep, ok = {}, True
    ep7 = pd.read_csv(os.path.join(MIRROR["m7"], "m14_7_episodes.csv"))
    ep7 = ep7[ep7["mode"] == "measured"]
    if n_runs is not None:
        names = set(E["M"]["run"])
        ep7 = ep7[ep7["run"].isin(names)]
    for d in (WSR, "H7", "R7", "H5"):
        a = E["M"][E["M"]["detector"] == d]
        b = ep7[ep7["detector"] == d]
        la = np.sort(a.loc[a["detected"].astype(bool), "lead_h"].astype(float).to_numpy())
        lb = np.sort(b.loc[b["detected"].astype(bool), "lead_h"].astype(float).to_numpy())
        same = len(a) == len(b) and len(la) == len(lb) and bool(np.allclose(la, lb, atol=G1_TOL, rtol=0))
        rep[f"m14_7_episodes_{d}"] = {"rows": [len(a), len(b)], "detected": [len(la), len(lb)], "equal": same}
        ok &= same
    if n_runs is not None:
        return ok, rep
    main = pd.read_csv(os.path.join(MIRROR["m10"], "m14_10_main_table.csv"))
    m7 = pd.read_csv(os.path.join(MIRROR["m7"], "m14_7_main_table.csv")).set_index("detector").loc[["H5"]].assign(
        sensor_level="M").reset_index()
    for r in pd.concat([main, m7], ignore_index=True).to_dict("records"):
        lv, d = r["sensor_level"], r["detector"]
        c = C[lv][C[lv]["detector"] == d]
        s = lead_stats(E[lv][E[lv]["detector"] == d])
        n_ep = int(c["n_ep"].sum())
        got = {"n_episode_nodes": n_ep, "n_detected": int(c["n_det"].sum()), "n_early12": int(c["n_early12"].sum()),
               "E_6": c["n_early6"].sum() / n_ep, "E_12": c["n_early12"].sum() / n_ep,
               "E_24": c["n_early24"].sum() / n_ep, "D": c["n_det"].sum() / n_ep, "lead_median_h": s["lead_median_h"],
               "lead_p10_h": s["lead_p10_h"], "lead_p90_h": s["lead_p90_h"]}
        bad = {k: [v, r[k]] for k, v in got.items() if not (
            v == r[k] if isinstance(v, int) else abs(float(v) - float(r[k])) <= G1_TOL)}
        bad |= {f"ep_vs_counts_{k}": [s[k], got[k]] for k in ("E_6", "E_12", "E_24", "D")
                if abs(s[k] - got[k]) > G1_TOL}
        rep[f"main_{lv}_{d}"] = bad or "equal"
        ok &= not bad
    sf = pd.read_csv(os.path.join(MIRROR["m10b"], "m14_10b_stable_false.csv"))
    for r in sf.to_dict("records"):
        c = C[r["sensor_level"]]
        u = c[(c["detector"] == r["detector"]) & (c["n_ep"] == 0)]
        got = [int(len(u)), int((u["n_false"] >= 1).sum())]
        same = got == [r["n_stable_node_cells"], r["n_with_false"]]
        rep[f"stable_false_{r['sensor_level']}_{r['detector']}"] = "equal" if same else [got, r["n_stable_node_cells"],
                                                                                         r["n_with_false"]]
        ok &= same
    return ok, rep


# ----------------------------------------------------------------------------- models (G2) and timing helpers
def model_set():
    """H7, R7 (m14_7), the m14_10 models and H5 (m14_5 HGB); SHA256 against the manifests is checked on load."""
    models = M10.Models()
    models.m["H5"] = M7.Models7(new=False, h5=True).m["H5"]
    models.cols["H5"] = FEATURES
    return models


def model_paths():
    m7 = M7.read_json("model_manifest.json")["models"]
    m10 = M10.read_json("model_manifest.json")["models"]
    m5 = M5.read_json("model_manifest.json")["models"]["HGB"]
    out = {n: [os.path.join(M7.OUT, f["path"]) for f in v["files"]] for n, v in m7.items()}
    out |= {n: [os.path.join(M10.OUT, f["path"]) for f in v["files"]] for n, v in m10.items()}
    out["H5"] = [os.path.join(M5.OUT, f["path"]) for f in m5["files"]]
    return out


def tree_stats(fs):
    n_trees, n_nodes = 0, 0
    for m in fs:
        if hasattr(m, "estimators_"):
            n_trees += len(m.estimators_)
            n_nodes += sum(e.tree_.node_count for e in m.estimators_)
        else:
            n_trees += sum(len(it) for it in m._predictors)
            n_nodes += sum(len(p.nodes) for it in m._predictors for p in it)
    return n_trees, n_nodes


def one_job(fs):
    for m in fs:
        if hasattr(m, "n_jobs"):
            m.n_jobs = 1


def timeit(f, n, warm=0):
    for _ in range(warm):
        f()
    out = []
    for _ in range(n):
        t0 = time.perf_counter()
        f()
        out.append(time.perf_counter() - t0)
    return np.asarray(out)


def g2(models, F):
    names = models.check_names()
    eq = {}
    for n in ALL_MODELS:
        p0 = models.predict(F, [n])[n]
        one_job(models.m[n])
        p1 = models.predict(F, [n])[n]
        eq[n] = float(np.nanmax(np.abs(p0 - p1)))
    ok = all(names.get(n, False) for n in ALL_MODELS) and all(v <= 1e-12 for v in eq.values())
    set_gate("G2_MODELS", ok, {"sha256_equal_manifests": True, "feature_names_equal": {n: names.get(n) for n in ALL_MODELS},
                               "n_jobs1_max_abs_diff": eq})


def first_features():
    """Feature rows (one per hour) of the 5 measured nodes of the first CONFIRM run, by the m14_10 run_rows (level M)."""
    rs = M7.runs_of("CONFIRM")
    t = rs.iloc[0].to_dict()
    o = M7.obs_of("CONFIRM", [t["name"]])[t["name"]]
    ctx = M7.context7()
    t0 = time.perf_counter()
    nodes = M5.run_rows(t, o, {**ctx, "level": "M"}, K_NODES, noiseless=False)[0]
    prep = time.perf_counter() - t0
    rain_bins = np.repeat(ctx["hourly"][(t["site"], int(t["year"]))] / BPH, BPH)
    return t, nodes, prep, rain_bins


# ----------------------------------------------------------------------------- stages
def stage_dev():
    log("dev start (input files, G2 models, G1 episode check on two runs; no summary)")
    rs = runs()
    miss = [p for t in rs["name"] for lv in LEVELS for p in (score_file(t, lv, False), score_file(t, lv, True))
            if not os.path.exists(p)] + [p for t in rs["name"] for p in (h5_file(t, False), h5_file(t, True))
                                         if not os.path.exists(p)]
    set_gate("G0_INPUTS", not miss and len(rs) == 192, {"n_runs": len(rs), "missing": miss[:20], "n_missing": len(miss)})
    t, nodes, _, _ = first_features()
    g2(model_set(), nodes[0]["F"])
    sub = rs.iloc[:2]
    C, E = {}, {}
    C["M"], E["M"] = read_level(sub, "M")
    c5, e5 = read_h5(sub)
    E["M"] = pd.concat([E["M"], e5], ignore_index=True)
    ok, rep = g1(C, E, n_runs=2)
    set_gate("G1_REPRODUCE_DEV", ok, rep)
    log("dev done")


def stage_summarize():
    log("summarize start")
    rs = runs()
    C, E = read_all(rs)
    ok, rep = g1(C, E)
    set_gate("G1_REPRODUCE", ok, rep)  # no summary before G1 passes
    main = pd.read_csv(os.path.join(MIRROR["m10"], "m14_10_main_table.csv"))
    # 3.1 burden
    rows, rows_site = [], []
    for lv in LEVELS:
        u = unit_rates(C[lv])
        for d in detectors(C, lv):
            ud = u[u["detector"] == d]
            for subset, x in (("all", ud), ("stable", ud[ud["n_ep"] == 0])):
                rows.append({"sensor_level": lv, "detector": d, "role": ROLE.get(d, d), "subset": subset,
                             **burden_stats(x)})
                for site, xs in x.groupby("site"):
                    rows_site.append({"sensor_level": lv, "detector": d, "subset": subset, "site": site,
                                      **burden_stats(xs)})
    burden = pd.DataFrame(rows)
    write_csv(burden, "burden.csv")
    write_csv(pd.DataFrame(rows_site), "burden_site.csv")
    # 3.2 lead
    rows, rows_st = [], []
    for lv in LEVELS:
        for d in detectors(C, lv):
            e = E[lv][E[lv]["detector"] == d]
            rows.append({"sensor_level": lv, "detector": d, "role": ROLE.get(d, d), **lead_stats(e)})
            for by in ("site", "column"):
                for k, g in e.groupby(by):
                    rows_st.append({"sensor_level": lv, "detector": d, "stratum": by, "value": k, **lead_stats(g)})
    lead = pd.DataFrame(rows)
    write_csv(lead, "lead.csv")
    write_csv(pd.DataFrame(rows_st), "lead_strata.csv")
    # 3.4 robustness (descriptive)
    rows = []
    for fam, by in FAMILY.items():
        vals = {}
        for lv in LEVELS:
            d = by[lv]
            b = burden[(burden["sensor_level"] == lv) & (burden["detector"] == d) & (burden["subset"] == "all")].iloc[0]
            le = lead[(lead["sensor_level"] == lv) & (lead["detector"] == d)].iloc[0]
            mt = main[(main["sensor_level"] == lv) & (main["detector"] == d)].iloc[0]
            vals[lv] = le["D"]
            rows.append({"family": fam, "sensor_level": lv, "detector": d, "D": le["D"], "E_12": le["E_12"],
                         "lead_median_h": le["lead_median_h"], "fa_pooled_30d": b["fa_pooled_30d"],
                         "FA_median_cells_30d": mt["FA"], "H_30d": mt["H"], "share_heavy": b["share_heavy"],
                         "n_false_p90": b["n_false_p90"]})
        for r in rows[-3:]:
            r["D_M_over_D_S1"], r["D_M_over_D_S0"] = vals["M"] / vals["S1"], vals["M"] / vals["S0"]
    write_csv(pd.DataFrame(rows), "robustness.csv")
    # Q14_11a
    u = unit_rates(C["M"])
    keys = ["run", "node_k", *CELL]
    per = {}
    for d in (WSR, "R7", "H7", "H5"):
        x = u[u["detector"] == d].sort_values(keys)
        per[d] = x.groupby("run", sort=True).agg(h=("heavy", "sum"), n=("heavy", "size"))
        if d != WSR:
            assert per[d]["n"].equals(per[WSR]["n"]), d
            assert x[keys].reset_index(drop=True).equals(
                u[u["detector"] == WSR].sort_values(keys)[keys].reset_index(drop=True)), d
    strata = rs.set_index("name").loc[per[WSR].index, ["soil", "column"]].astype(str).agg("|".join, axis=1)
    W = boot_weights(strata.to_numpy())
    br = {}
    for d in ("R7", "H7", "H5"):
        s = share_delta(W, per[d]["h"], per[WSR]["h"], per[WSR]["n"])
        br[d] = {**s, "label": burden_label(s["ci_low"], s["ci_high"]) if d != "H5" else "DESCRIPTIVE",
                 "reference": WSR}
    v = {"Q14_11a": {"verdict": br["R7"]["label"], "branches": br, "unit": "(run, cell, node), level M",
                     "heavy": f"false alarms per 30 d > {HEAVY_RATE}", "margin": MARGIN, "ci": list(CI),
                     "bootstrap": f"runs within (soil, column), {N_BOOT}, rng({BOOT_SEED})"}}
    write_json("verdict.json", v)
    log(f"summarize done: Q14_11a {v['Q14_11a']['verdict']}")


def stage_latency():
    log("latency start")
    if not os.path.exists(path("verdict.json")):
        raise SystemExit("run summarize first")
    t, nodes, prep, rain_bins = first_features()
    models = model_set()
    F = nodes[0]["F"]
    g2(models, F)  # also sets n_jobs = 1
    mp = model_paths()
    row = F.iloc[[len(F) // 2]]
    rows = []
    for n in ALL_MODELS:
        a = timeit(lambda: models.predict(row, [n]), N_ROW, N_WARM)
        b = timeit(lambda: models.predict(F, [n]), N_SEASON, 1)
        nt, nn = tree_stats(models.m[n])
        rows.append({"model": n, "role": ROLE.get(n, n), "n_seeds": len(models.m[n]), "n_features": len(models.cols[n]),
                     "bytes": int(sum(os.path.getsize(p) for p in mp[n])), "n_trees": nt, "n_tree_nodes": nn,
                     "row_p50_s": float(np.median(a)), "row_p99_s": float(np.quantile(a, 0.99)),
                     "season_rows": len(F), "season_median_s": float(np.median(b))})
    from src.temporal.warning import detectors as det
    n = min(len(nodes[0]["X"]), len(rain_bins))
    x60, rb = nodes[0]["X"][:n, 2], rain_bins[:n]
    w = timeit(lambda: det.wsr(x60, rb, 1, 80), N_SEASON, 1)
    rows.append({"model": "WSR (src.temporal.warning.detectors.wsr)", "role": ROLE[WSR], "n_seeds": 0, "n_features": 2,
                 "bytes": 0, "n_trees": 0, "n_tree_nodes": 0, "row_p50_s": np.nan, "row_p99_s": np.nan,
                 "season_rows": len(x60), "season_median_s": float(np.median(w))})
    lat = pd.DataFrame(rows)
    lat["prep_5_nodes_season_s"] = prep
    write_csv(lat, "latency.csv")
    lab, bad = latency_label({r["model"]: r for r in rows})
    v = read_json("verdict.json")
    v["Q14_11b"] = {"verdict": lab, "failing": bad, "row_max_s": LAT_ROW_MAX_S, "season_max_s": LAT_SEASON_MAX_S,
                    "models": list(LAT_MODELS), "run": t["name"], "node_k": int(nodes[0]["k"])}
    v["overall"] = {"verdict": overall_label(v["Q14_11a"]["verdict"], lab),
                    "meaning": "đủ điều kiện tối thiểu để chạy song song với WSR trong mô phỏng; không phải sẵn sàng ngoài thực địa"}
    write_json("verdict.json", v)
    write_json("environment.json", {
        "python": sys.version, "platform": platform.platform(), "processor": platform.processor(),
        "cpu_count": os.cpu_count(), "ram_bytes": ram_bytes(),
        "packages": {p: metadata.version(p) for p in ("numpy", "pandas", "scikit-learn", "pyarrow", "joblib")},
        "git_head": M5.git("rev-parse", "HEAD"), "plan_sha256_lf": sha_lf(PLAN)})
    log(f"latency done: Q14_11b {lab}; overall {v['overall']['verdict']}")


def ram_bytes():
    try:
        import psutil
        return int(psutil.virtual_memory().total)
    except ImportError:
        try:
            return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
        except (ValueError, AttributeError, OSError):
            return None


# ----------------------------------------------------------------------------- report
LV_NAME = {"M": "M (đo, có lỗi)", "S1": "S1 (không lỗi)", "S0": "S0 (hoàn hảo)"}
CARD_DETS = (WSR, "R7", "H7", "H5", "RR")


def fmt_pct(x):
    return M6.vn(100 * x, 1) + " %"


def figures(burden_units, E):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for d in CARD_DETS[:4]:
        x = np.sort(burden_units[burden_units["detector"] == d]["n_false"].to_numpy(float))
        ax[0].step(x, np.arange(1, len(x) + 1) / len(x), where="post", label=d)
    ax[0].set_xlabel("Số báo sai mỗi nút-mùa (CONFIRM, mức M)")
    ax[0].set_ylabel("Tỷ lệ nút-mùa tích lũy")
    ax[0].set_xlim(0, 30)
    ax[0].legend()
    data, labels = [], []
    for lv in LEVELS:
        for d in (FAMILY["WSR cố định"][lv], FAMILY["RF của mức"][lv]):
            e = E[lv][(E[lv]["detector"] == d) & E[lv]["detected"].astype(bool)]
            data.append(e["lead_h"].astype(float).to_numpy())
            labels.append(f"{lv}\n{d.replace('WSR_k1_r80', 'WSR')}")
    ax[1].boxplot(data, showfliers=False)
    ax[1].set_xticks(range(1, len(labels) + 1), labels, fontsize=8)
    ax[1].set_ylabel("Thời gian báo trước, h (đợt bắt được)")
    fig.suptitle("m14_11, mô phỏng (sự thật = FS < 1 của mô hình)")
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(path(f"fig_burden_lead.{ext}"), dpi=150)
    plt.close(fig)


def card(burden, lead, lat, rob, v):
    vn, md = M6.vn, M6.md_table
    b = burden[(burden["sensor_level"] == "M") & (burden["subset"] == "all")].set_index("detector")
    le = lead[lead["sensor_level"] == "M"].set_index("detector")
    la = lat.set_index("model")
    def d_at(d, lv):
        fam = next((f for f, by in FAMILY.items() if by["M"] == d), None)  # WSR: the fixed rule
        if fam is None:
            return "n/a"
        return vn(rob[(rob["family"] == fam) & (rob["sensor_level"] == lv)]["D"].iloc[0], 3)

    rows = [["Báo sai mỗi nút-mùa: trung vị (p90)"] + [f"{vn(b.loc[d, 'n_false_median'], 0)} ({vn(b.loc[d, 'n_false_p90'], 0)})"
                                                       for d in CARD_DETS],
            ["Nút-mùa nặng (> 1 báo sai / 30 ngày)"] + [fmt_pct(b.loc[d, "share_heavy"]) for d in CARD_DETS],
            ["FA gộp / 30 ngày"] + [vn(b.loc[d, "fa_pooled_30d"]) for d in CARD_DETS],
            ["D (tỷ lệ đợt × nút bắt được)"] + [vn(le.loc[d, "D"], 3) for d in CARD_DETS],
            ["Lead trung vị (IQR), h"] + [f"{vn(le.loc[d, 'lead_median_h'], 1)} ({vn(le.loc[d, 'lead_p25_h'], 1)}–"
                                          f"{vn(le.loc[d, 'lead_p75_h'], 1)})" for d in CARD_DETS],
            ["Đợt bắt được có lead ≥ 6 h"] + [fmt_pct(le.loc[d, "share_det_ge6h"]) for d in CARD_DETS],
            ["D ở S1 / S0 (cùng họ, học lại theo mức)"] + [f"{d_at(d, 'S1')} / {d_at(d, 'S0')}" for d in CARD_DETS],
            ["Suy luận 1 dòng, p99"] + ["n/a" if d == WSR else f"{vn(1000 * la.loc[d, 'row_p99_s'], 1)} ms"
                                        for d in CARD_DETS],
            ["Kích thước"] + ["luật, không file" if d == WSR else f"{vn(la.loc[d, 'bytes'] / 2 ** 20, 1)} MB"
                              for d in CARD_DETS],
            ["Vai trò"] + ["quyết định cảnh báo", "ứng viên song song", "nhánh thứ hai",
                           "đang chạy song song trên dashboard", "mốc chỉ mưa"]]
    head = ["Chỉ số (CONFIRM, mức M)", "WSR", "R7 (RF)", "H7 (HGB)", "H5 (HGB m14_5)", "RR (chỉ mưa)"]
    return (f"# m14_11 thẻ sẵn sàng (mô phỏng)\n\nNhãn tổng: **`{v['overall']['verdict']}`** "
            f"(Q14_11a `{v['Q14_11a']['verdict']}`, Q14_11b `{v['Q14_11b']['verdict']}`). {v['overall']['meaning']}.\n\n"
            + md(head, rows) + f"\n\n{STATEMENT}\n")


def stage_report():
    log("report start")
    vn, md = M6.vn, M6.md_table
    v = read_json("verdict.json")
    if "Q14_11b" not in v:
        raise SystemExit("run latency first")
    rc, msg = M2.run_pytest("tests/temporal")
    d = read_json("gate_result.json")
    d["gates"]["G3_PYTEST"] = {"gate_id": "G3_PYTEST", "status": "PASS" if rc == 0 else "FAIL",
                               "observed": {"returncode": rc, "summary": msg}}
    d["overall_status"] = "PASS" if all(g["status"] == "PASS" for g in d["gates"].values()) else "FAIL"
    d["plan_commit"] = M5.git("log", "-1", "--format=%h", "--", PLAN)
    d["deviations_commit"] = M5.git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    d["statement"] = STATEMENT
    write_json("gate_result.json", d)
    burden, lead, lat, rob = (pd.read_csv(path(f)) for f in ("burden.csv", "lead.csv", "latency.csv", "robustness.csv"))
    rs = runs()
    C, E = read_all(rs)
    figures(unit_rates(C["M"]), E)
    M1.write_text(path("readiness_card.md"), card(burden, lead, lat, rob, v))
    a = v["Q14_11a"]["branches"]
    bt = md(["Mức", "Bộ báo", "Tập", "Nút-mùa", "Báo sai TB", "Trung vị", "p75", "p90", "Max", "0 báo sai", "≥ 1",
             "Nặng (> 1/30 ngày)", "FA gộp / 30 ngày"],
            [[r["sensor_level"], r["detector"], r["subset"], r["n_units"], vn(r["n_false_mean"], 2),
              vn(r["n_false_median"], 0), vn(r["n_false_p75"], 0), vn(r["n_false_p90"], 0), vn(r["n_false_max"], 0),
              fmt_pct(r["share_zero"]), fmt_pct(r["share_ge1"]), fmt_pct(r["share_heavy"]), vn(r["fa_pooled_30d"])]
             for r in burden.to_dict("records")])
    lt = md(["Mức", "Bộ báo", "Đợt × chuỗi", "D", "p10", "p25", "Trung vị", "p75", "p90", "≥ 2 h", "≥ 6 h", "≥ 12 h",
             "≥ 24 h", "E_6", "E_12"],
            [[r["sensor_level"], r["detector"], r["n_episode_nodes"], vn(r["D"], 3), vn(r["lead_p10_h"], 1),
              vn(r["lead_p25_h"], 1), vn(r["lead_median_h"], 1), vn(r["lead_p75_h"], 1), vn(r["lead_p90_h"], 1),
              fmt_pct(r["share_det_ge2h"]), fmt_pct(r["share_det_ge6h"]), fmt_pct(r["share_det_ge12h"]),
              fmt_pct(r["share_det_ge24h"]), vn(r["E_6"], 3), vn(r["E_12"], 3)] for r in lead.to_dict("records")])
    rt = md(["Họ", "Mức", "Bộ báo", "D", "E_12", "Lead trung vị", "FA gộp", "FA trung vị ô", "H", "Nặng", "D(M)/D(S1)",
             "D(M)/D(S0)"],
            [[r["family"], r["sensor_level"], r["detector"], vn(r["D"], 3), vn(r["E_12"], 3), vn(r["lead_median_h"], 1),
              vn(r["fa_pooled_30d"]), vn(r["FA_median_cells_30d"]), vn(r["H_30d"], 1), fmt_pct(r["share_heavy"]),
              vn(r["D_M_over_D_S1"], 2), vn(r["D_M_over_D_S0"], 2)] for r in rob.to_dict("records")])
    ltt = md(["Mô hình", "Seed", "Đặc trưng", "MB", "Cây", "Nút cây", "1 dòng p50, ms", "1 dòng p99, ms", "Dòng / nút-mùa",
              "Nút-mùa, s"],
             [[r["model"], r["n_seeds"], r["n_features"], vn(r["bytes"] / 2 ** 20, 1), r["n_trees"], r["n_tree_nodes"],
               vn(1000 * r["row_p50_s"], 2), vn(1000 * r["row_p99_s"], 2), r["season_rows"],
               vn(r["season_median_s"], 3)] for r in lat.to_dict("records")])
    qa = md(["Nhánh", "Tỷ lệ nặng AI", "Tỷ lệ nặng WSR", "Δ", "KTC 97,5 %", "Nhãn"],
            [[k, fmt_pct(x["share_a"]), fmt_pct(x["share_b"]), vn(x["point"], 3),
              f"{vn(x['ci_low'], 3)} … {vn(x['ci_high'], 3)}", x["label"]] for k, x in a.items()])
    pages = []
    for k, p in PAGE_TIMING.items():
        t = pd.read_csv(p)
        t = t[t["mode"] == "parquet"] if "mode" in t.columns else t
        pages.append(f"{k}: " + ", ".join(f"{r['page']} {vn(r['seconds_to_chart'], 2)} s" for r in t.to_dict("records")
                                          if r.get("timed_gate") in (True, "True")))
    rep = f"""# m14_11 report: chỉ số sẵn sàng vận hành của AI trong mô phỏng

**Nhãn tổng `{v['overall']['verdict']}`: Q14_11a (gánh nặng báo sai, R7 so với WSR) `{v['Q14_11a']['verdict']}`, Q14_11b (thời gian suy luận) `{v['Q14_11b']['verdict']}`.** {v['overall']['meaning'][0].upper() + v['overall']['meaning'][1:]}.

{STATEMENT} Không học lại, không chọn lại τ hay WSR*, không ngưỡng mới trên CONFIRM; plan `{PLAN}` (SHA256 LF `{sha_lf(PLAN)[:8]}…`), deviation `{DEV}`. Gate: {', '.join(f"{g} {x['status']}" for g, x in d['gates'].items())}.

Thẻ sẵn sàng: `m14_11_readiness_card.md`. Hình: `m14_11_fig_burden_lead.png`.

## Q14_11a: gánh nặng báo sai theo nút-mùa (mức M)

Đơn vị = (lần chạy, ô, nút), một mùa 1/4–31/10. "Nặng" = hơn {vn(HEAVY_RATE, 0)} báo sai / 30 ngày. Bootstrap theo lần chạy phân tầng (đất, cột), {N_BOOT} lần, rng({BOOT_SEED}). `BURDEN_NOT_WORSE` nếu cận trên ≤ +{vn(MARGIN, 2)}. H5 chỉ mô tả.

{qa}

## 3.1 Báo sai mỗi nút-mùa (mọi mức, mọi bộ báo)

"stable" = nút-mùa không có đợt FS < 1. Theo vị trí: `m14_11_burden_site.csv`.

{bt}

## 3.2 Thời gian báo trước

Trong số đợt × chuỗi bắt được. Theo vị trí và cột: `m14_11_lead_strata.csv`.

{lt}

## 3.4 Chịu lỗi cảm biến (mô tả, không nhãn)

WSR cố định là cùng một luật ở ba mức; các họ khác học lại hoặc chọn lại theo mức (m14_10). KTC so cặp của giá lỗi: `m14_10_price_of_faults.csv`; học sạch chạy trên đo: `m14_10_clean_on_measured.csv` (R_S0 trên M: FA 4,15 / 30 ngày).

{rt}

## 3.5 Thời gian suy luận và kích thước

Một tiến trình, RF `n_jobs = 1`; điểm = trung bình xác suất các seed. Đặc trưng là theo giờ (một dòng mỗi giờ), nên một nút-mùa có {int(lat['season_rows'].iloc[0])} dòng. Dựng chuỗi và đặc trưng cho 5 nút một mùa (gồm cả sinh chuỗi): {vn(lat['prep_5_nodes_season_s'].iloc[0], 1)} s. Máy: `m14_11_environment.json`.

{ltt}

## 3.6 Dashboard (chép từ m16, không đo lại)

{chr(10).join('- ' + x for x in pages)}

## Mô hình đang chạy song song trên dashboard

Dashboard (m16_5) đang hiện H5, HGB của m14_5. Trên CONFIRM mức M, H5 có tỷ lệ nút-mùa nặng {fmt_pct(a['H5']['share_a'])} so với {fmt_pct(a['H5']['share_b'])} của WSR. Đổi mô hình song song trên dashboard là quyết định riêng, ngoài m14_11.

## Cách viết cho ĐATN (plan mục 7)

- Câu được phép theo nhãn tổng: xem plan mục 7.
- Không viết: "AI cảnh báo sớm hơn WSR", "AI phát hiện nhiều hơn" như kết luận, "chứng minh thực tiễn", "sẵn sàng vận hành", "đã kiểm chứng ngoài thực địa".

## Giới hạn (plan mục 8, nguyên văn)

- Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định; mọi số là giới hạn trên trong mô phỏng, không phải hiệu năng thật.
- Không chuyển được sang đất khác (m14_5 Q14_5b `NOT_TRANSFER`); mô hình nhớ đường cong giữ nước của 3 loại đất (m14_10).
- R7 chủ yếu dựa vào mưa: ở lúc bật, mưa chiếm 72–84 % |φ| (m14_9); RR chỉ mưa đạt D gần R7.
- Nhãn Q14_7a của R7 sát ngưỡng (ΔE_12 +0,0502 so với +0,05); 6/198 lần chạy CONFIRM bị bỏ (`ERROR_MSG`), có cấu hình chính TT 2003.
- Nút-mùa là đơn vị mô phỏng: các ô dùng chung chuỗi đo, các đợt trong một mùa không độc lập. Dải lỗi từ hai nút Pukrongta mùa khô. Không QC, health, fusion hay độ nghiêng trong chuỗi chấm.
- Thời gian suy luận đo trên máy của Quynh, không trên gateway hay vi điều khiển thật.
"""
    M1.write_text(path("report.md"), rep)
    log(f"report done: G3_PYTEST {'PASS' if rc == 0 else 'FAIL'} ({msg}); overall {d['overall_status']}")


def stage_mirror():
    for n in ("report.md", "gate_result.json", "readiness_card.md"):
        if not os.path.exists(path(n)):
            raise SystemExit(f"missing: {n}")
    dst = "artifacts/results/m14_11"
    os.makedirs(dst, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in files if f.endswith(".parquet") or os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]
    for f in files:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    M1.write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "hash_only": big, "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(
            os.path.join(OUT, f))} for f in files}}, indent=2) + "\n")
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    os.makedirs("reports", exist_ok=True)
    shutil.copyfile(path("report.md"), os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files) - len(big)} files to {dst}; hash only {big}")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["dev", "summarize", "latency", "report", "mirror"])
    a_ = ap.parse_args()
    set_out(OUT)
    {"dev": stage_dev, "summarize": stage_summarize, "latency": stage_latency, "report": stage_report,
     "mirror": stage_mirror}[a_.stage]()
