"""m14_3: score W1 and a near-saturation rule (WS) on virtual sensors against the m14_2 model truth FS < 1.

Plan: artifacts/decisions/m14_3_plan.md; deviations: artifacts/decisions/m14_3_deviations.md.
Reads only m14_2 outputs (results/m14_2/, SHA256 against artifacts/results/m14_2/m14_2_mirror_manifest.json); HYDRUS
is not run. The FS function, the season axis (UTC+7 local dates), the crossing rule, the grid and the run order come
from experiments/temporal/m14/run_m14_2_slope_fs.py (imported, not copied). Virtual nodes: src/iot/simulator
sample_params / constrain (branch C, YenBai_001) and sensor.draw / sensor.apply, tilt off (Dv = 0). Detectors:
src/temporal/warning/detectors.py (w1_relative, compensate, layer0, hold_alarm, episodes); WS is written here.
Provenance: HYDRUS h, theta and FS are m14_2 model output (SIMULATED); node series are SIMULATED_SENSOR; noise ranges
from the Pukrongta TRAIN half (THIRD_PARTY_SENSOR, m12_7 D6) via config/simulator_v1.yaml.
The truth is FS < 1 of a model, not a real landslide. Experimental prototype; no operational claim.

Run from the repo root:
    python experiments/temporal/m14/run_m14_3_detector_truth.py --stage dev --out <scratch dir>
    python experiments/temporal/m14/run_m14_3_detector_truth.py --stage official      # writes results/m14_3/
    python experiments/temporal/m14/run_m14_3_detector_truth.py --mirror              # after the report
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
from collections import defaultdict
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m13"))

from src.iot.simulator import rain as rain_mod  # noqa: E402
from src.iot.simulator import sensor  # noqa: E402
from src.iot.simulator.hydrology import local_hour  # noqa: E402
from src.iot.simulator.params import branch_soil, constrain, load_simulator_config, sample_params  # noqa: E402
from src.temporal.warning.detectors import (compensate, episodes, hold_alarm, layer0,  # noqa: E402
                                            w1_relative)


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M2 = load_module(os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_m14_2_slope_fs.py"),
                 "run_m14_2_slope_fs")
M1 = M2.M1
log, write_text, git, sha256, jdump = M1.log, M1.write_text, M1.git, M1.sha256, M1.jdump
import run_m13_2_ensemble as M132  # noqa: E402  (seed sets only; it imports run_m13_1_port as m131)

OUT = "results/m14_3"
P = "m14_3_"
PLAN = "artifacts/decisions/m14_3_plan.md"
DEV = "artifacts/decisions/m14_3_deviations.md"
M142 = "results/m14_2"
M142_MANIFEST = "artifacts/results/m14_2/m14_2_mirror_manifest.json"
M142_INPUTS = ("m14_2_hydrus_obs.parquet", "m14_2_fs_hourly.parquet", "m14_2_events.csv", "m14_2_w1_lead.csv",
               "m14_2_run_status.csv", "m14_2_sites.csv")
PROV_MODEL, PROV_SENSOR, PROV_THIRD = "SIMULATED", "SIMULATED_SENSOR", "THIRD_PARTY_SENSOR"
SITE_YB = M2.SITE_YB
# plan section 1-2
DOMAIN_COLUMNS, DESC_COLUMNS = ("B1", "B2p_150", "B2p_300"), ("B2_150", "B2_300")
K_NODES, SEED0 = 5, 140000
NODE_I0 = 24  # sample_params index i = 24 + k (VAL range of m12_7 as m13_1; i only sets the parameter group)
BPH = M2.BINS_PER_H  # 6 ten-minute bins per hourly HYDRUS value
MERGE_H = 24
# plan section 3
SELECT_YEARS, EVAL_YEARS = (2017, 2019, 2021, 2023), (2018, 2020, 2022)
DEV_RUN = ("ROSETTA3_Ks1", "B1", "MCC", 2017)
DEV_K = 2
# plan section 4
RHO_DESC = (3.0, 5.0)
KAPPA = (0, 1, 2)
WS_SPAN, WS_LAG, WS_MIN = 30 * 144, 144, 144  # M(t) = max of valid x~60 in (t - 30 d, t - 24 h], >= 144 valid bins
FA_MAX = 1.0
# plan section 5
LOOK_H, AFTER_H, DAYS_PER = 72, 24, 30.0
Q3A_USEFUL, Q3A_WEAK, Q3B_DIFF = 0.5, 0.2, 0.2
N_BOOT, BOOT_SEED = 2000, 17
TOL = 1e-9
G1_FS_TOL = 1e-9
PROBE_SEEDS = set(range(99000, 99060))
DEPTH_COLS = ["theta_20", "theta_40", "theta_60"]


# ----------------------------------------------------------------------------- detectors (plan section 4)
def ws_score(x60):
    """x~60 after R0 and jump compensation; M(t) = max of valid x~60 in (t - 30 d, t - 24 h] (>= 144 valid bins);
    score x~60 - M (WS on when score >= -kappa)."""
    x60 = np.asarray(x60, dtype=float)
    xt, _ = compensate(x60, ~layer0(x60))
    mt = pd.Series(xt).rolling(WS_SPAN - WS_LAG, min_periods=WS_MIN).max().shift(WS_LAG).to_numpy()
    return xt, mt, xt - mt


def det_names(rho):
    return [f"W1_rho{rho:g}"] + [f"W1_rho{r:g}" for r in RHO_DESC] + [f"WS_k{k}" for k in KAPPA]


def detectors(x60, rho):
    """Alarms of every detector; W1 for several rho = hold_alarm of the one W1 score (w1_relative does the same)."""
    s1, a1 = w1_relative(x60, rho)
    xt, mt, sw = ws_score(x60)
    al = {f"W1_rho{rho:g}": a1}
    al.update({f"W1_rho{r:g}": hold_alarm(s1, r) for r in RHO_DESC})
    al.update({f"WS_k{k}": hold_alarm(sw, -float(k)) for k in KAPPA})
    return al, {"w1_score": s1, "xt": xt, "M": mt, "ws_score": sw}


# ----------------------------------------------------------------------------- truth (plan section 1)
def danger_starts(fs, mask):
    """Hours of FS crossing below 1 (m14_2 crossings, both hours in local 1 May - 31 Oct); an episode whose crossing
    follows the previous FS < 1 run after fewer than 24 hourly values with FS >= 1 is merged into it (D-list)."""
    k = M2.crossings(fs, mask)
    below = fs < 1.0
    ends = np.flatnonzero(below & ~np.r_[below[1:], False])
    out, last = [], None
    for s in k:
        e = int(ends[np.searchsorted(ends, s)])
        if last is not None and s - last - 1 < MERGE_H:
            last = max(last, e)
            continue
        out.append(int(s))
        last = e
    return np.array(out, dtype=int), len(k)


def self_check():
    fs = np.array([2, 0.5, 0.5, 2] + [2] * 10 + [0.5] + [2] * 30 + [0.5, 2], dtype=float)
    st, n = danger_starts(fs, np.ones(len(fs), bool))
    assert n == 3 and st.tolist() == [1, 45], (n, st)  # crossing at 14 merged (10 h gap), 45 kept (30 h gap)
    x = np.r_[np.full(WS_SPAN, 40.0), 45.0, np.full(200, 42.0)]  # steps < 10 points: no jump compensation
    _, mt, _ = ws_score(x)
    assert mt[WS_SPAN + 143] == 40.0 and mt[WS_SPAN + 144] == 45.0  # 45 enters M exactly 24 h later
    m300 = ws_score(np.full(300, 40.0))[1]
    assert np.isnan(m300[286]) and m300[287] == 40.0  # bins 0..142 (143 valid) -> NaN; 0..143 (144) -> defined


# ----------------------------------------------------------------------------- inputs
def check_inputs():
    man = json.load(open(M142_MANIFEST, encoding="utf-8"))["files"]
    return {f: {"sha256": sha256(os.path.join(M142, f)), "expected": man[f]["sha256"],
                "match": sha256(os.path.join(M142, f)) == man[f]["sha256"]} for f in M142_INPUTS}


def run_table():
    """Every R-GPM ET 0 run in the fixed order (soil, column, site, year); r sets the node seeds."""
    rs = pd.read_csv(os.path.join(M142, "m14_2_run_status.csv")).set_index("name")
    rows, r = [], 0
    for soil in M2.SOILS:
        for col in M2.GPM_COLUMNS:
            for site in M2.EVENTS:
                for y in M1.YEARS:
                    name = f"{site}_{soil}_{col}_ET0_{y}"
                    st = rs.loc[name, "status"]
                    rows.append({"r": r, "name": name, "soil": soil, "column": col, "site": site, "year": y,
                                 "status": st, "usable": st in ("OK", "SATURATED"),
                                 "role": "domain" if col in DOMAIN_COLUMNS else "descriptive",
                                 "split": "SELECT" if y in SELECT_YEARS else "EVAL"})
                    r += 1
    df = pd.DataFrame(rows)
    bad = df[(df["role"] == "domain") & (df["status"] != "OK")]
    if len(bad):
        raise SystemExit(f"domain runs not OK: {bad['name'].tolist()} (plan section 1): stop, record a deviation")
    return df


def seeds_of(runs):
    return {int(r): [SEED0 + 10 * int(r) + k for k in range(K_NODES)] for r in runs.loc[runs["usable"], "r"]}


def check_seeds(seeds):
    used = M132.m131.used_seeds() | M132.M131_SEEDS | PROBE_SEEDS
    used |= {sb + i for sb, i in M132.seeds(False) + M132.seeds(True)}
    new = [s for v in seeds.values() for s in v]
    clash = sorted(set(new) & used)
    obs = {"n_new": len(new), "unique": len(new) == len(set(new)), "min": min(new), "max": max(new),
           "n_used_checked": len(used), "overlap": clash,
           "checked": "run_m13_1_port.used_seeds(), m13_1 seeds (M131_SEEDS of m13_2), m13_2 official and dev seeds, "
                      "probe 99000-99059"}
    if clash or not obs["unique"]:
        raise SystemExit(f"seed overlap {clash[:10]}: stop (plan section 2)")
    return obs


def make_node(seed, k, theta_h, rain_bins, lh, sim, n_full):
    """m13_1 / node.py order on rng(seed): sample_params, constrain (rng(40000 + seed), branch C YenBai_001), the three
    Markov draws (discarded), sensor draws on the full season; apply up to the HYDRUS stop (m = 6 x hours)."""
    nr = sim["noise_ranges"]
    rng = np.random.default_rng(seed)
    soil, m = branch_soil("C", SITE_YB, sim)
    p = constrain(sample_params(NODE_I0 + k, rng, nr), seed, soil, m)
    p["seed"] = seed
    rain_mod.markov_draws(p, rng, n_full)
    dr = sensor.draw(p, rng, n_full, nr)
    theta = np.repeat(100.0 * theta_h, BPH, axis=0)
    mb = len(theta)
    out = sensor.apply(dr, p, theta, np.zeros(mb), rain_bins, lh)
    return out["X"], out["labs"]


def check_params(seeds, sim):
    """constrain raises when theta0 > theta_s; checked for every node before any series is made."""
    nr = sim["noise_ranges"]
    soil, m = branch_soil("C", SITE_YB, sim)
    for v in seeds.values():
        for k, s in enumerate(v):
            constrain(sample_params(NODE_I0 + k, np.random.default_rng(s), nr), s, soil, m)


# ----------------------------------------------------------------------------- G1 (plan section 8)
def gate_g1(sha, obs_by_run, rs_all, vgd, site_df, gamma_d):
    fsh = pd.read_parquet(os.path.join(M142, "m14_2_fs_hourly.parquet"),
                          columns=["site", "year", "soil", "column", "z_cm", "et_mm_day", "fs"])
    ref = {k: g["fs"].to_numpy() for k, g in fsh.groupby(["site", "year", "soil", "column", "z_cm", "et_mm_day"],
                                                          sort=False)}
    del fsh
    ev = pd.read_csv(os.path.join(M142, "m14_2_events.csv"))
    cross = defaultdict(int)
    max_diff, n_cmp, missing = 0.0, 0, []
    for t in rs_all[rs_all["exp"].isin(["R_GPM", "R_ET"]) & rs_all["usable"]].to_dict("records"):
        t["year"] = int(t["year"])  # float in run_status.csv (R-ID rows have no year)
        o = obs_by_run[t["name"]]
        _, _, mask = M2.season_axis(t["year"], len(o))
        vg = vgd[t["soil"]]
        for z in M2.SLIP_CM[t["column"]]:
            h, th = o[f"h_{z}"].to_numpy(), o[f"theta_{z}"].to_numpy()
            for c in M2.C_KPA:
                for phi in M2.PHI_DEG:
                    for bq in M2.BETA_Q:
                        beta = float(site_df.loc[t["site"], f"beta_p{bq}_deg"])
                        fs = M2.fs_infinite_slope(h, th, vg["thr"], vg["ths"], z, beta, c, phi, gamma_d)
                        cross[(t["soil"], t["column"], z, float(t["et"]), c, phi, bq)] += len(M2.crossings(fs, mask))
                        if (c, phi, bq) == (M2.MAIN["c_kpa"], M2.MAIN["phi_deg"], M2.MAIN["beta_q"]):
                            key = (t["site"], t["year"], t["soil"], t["column"], z, float(t["et"]))
                            if key not in ref or len(ref[key]) != len(fs):
                                missing.append(str(key))
                                continue
                            max_diff = max(max_diff, float(np.max(np.abs(ref[key] - fs))))
                            n_cmp += 1
    ev_n = {(r["soil"], r["column"], int(r["z_cm"]), float(r["et_mm_day"]), float(r["c_kpa"]), float(r["phi_deg"]),
             int(r["beta_q"])): int(r["n_crossings"]) for r in ev.to_dict("records")}
    mism = [str(k) for k in ev_n if ev_n[k] != cross.get(k, 0)]
    obs = {"sha256": sha, "fs_series_compared": n_cmp, "fs_series_expected": len(ref), "fs_missing": missing[:10],
           "fs_max_abs_diff": max_diff, "fs_tol": G1_FS_TOL, "crossing_cells_compared": len(ev_n),
           "crossing_cells_mismatch": mism[:10], "n_crossing_mismatch": len(mism),
           "n_crossings_total": int(sum(cross.values()))}
    ok = (all(v["match"] for v in sha.values()) and n_cmp == len(ref) and not missing and max_diff <= G1_FS_TOL
          and not mism)
    return {"gate_id": "G1_INPUTS_FS_CROSSINGS", "status": "PASS" if ok else "FAIL", "observed": obs}


# ----------------------------------------------------------------------------- one HYDRUS run
def nanmax(x):
    x = np.asarray(x, dtype=float)
    return float(np.nanmax(x)) if np.isfinite(x).any() else np.nan


def run_series(t, o, ctx, n_nodes=K_NODES):
    """Noiseless 100 theta60 (no rounding, noise or loss) and the measured 60 cm series of the K nodes."""
    th = o[DEPTH_COLS].to_numpy()
    out = [{"mode": "noiseless", "k": -1, "seed": -1, "x60": np.repeat(100.0 * th[:, 2], BPH), "lab60": None}]
    rain = M1.season_rain(ctx["gpm"][t["site"]], t["year"])
    n_full = BPH * 24 * len(rain)
    rain_bins = np.repeat(rain.to_numpy() / 144.0, 144)  # GPM day spread uniformly over its UTC day, as HYDRUS input
    lh = local_hour(n_full)  # bin 0 = 1 April 00:00 UTC
    for k in range(n_nodes):
        seed = SEED0 + 10 * int(t["r"]) + k
        X, labs = make_node(seed, k, th, rain_bins, lh, ctx["sim"], n_full)
        out.append({"mode": "measured", "k": k, "seed": seed, "x60": X[:, 2], "lab60": labs[:, 2]})
    return out


def truth_cells(t, o, ctx):
    vg = ctx["vgd"][t["soil"]]
    _, _, mask = M2.season_axis(t["year"], len(o))
    cells = []
    for z in M2.SLIP_CM[t["column"]]:
        h, th = o[f"h_{z}"].to_numpy(), o[f"theta_{z}"].to_numpy()
        for c in M2.C_KPA:
            for phi in M2.PHI_DEG:
                for bq in M2.BETA_Q:
                    beta = float(ctx["site_df"].loc[t["site"], f"beta_p{bq}_deg"])
                    fs = M2.fs_infinite_slope(h, th, vg["thr"], vg["ths"], z, beta, c, phi, ctx["gamma_d"])
                    k, _ = danger_starts(fs, mask)
                    cells.append({"key": (t["soil"], t["column"], z, c, phi, bq), "fs": fs, "k": k,
                                  "b": BPH * (k + 1) - 1})  # the hourly value of hour k sits in bins 6k..6k+5
    return cells


def process_run(t, o, ctx, acc, ep_rows, fa_rows, keep):
    ts, local, mask = M2.season_axis(t["year"], len(o))
    n_days = int(local[mask].nunique())
    mask_bin = np.repeat(np.asarray(mask), BPH)
    look, after = LOOK_H * BPH, AFTER_H * BPH
    cells = truth_cells(t, o, ctx)
    allb = np.unique(np.concatenate([c["b"] for c in cells])) if cells else np.array([], int)
    main_key = (M2.MAIN["soil"], M2.MAIN["column"], M2.MAIN["z_cm"], M2.MAIN["c_kpa"], M2.MAIN["phi_deg"],
                M2.MAIN["beta_q"])
    for s in run_series(t, o, ctx):
        al, sc = detectors(s["x60"], ctx["rho"])
        bad = None if s["lab60"] is None else (s["lab60"] != "CLEAN")
        eps = {d: np.array(episodes(a), dtype=int).reshape(-1, 2) for d, a in al.items()}
        base = {"run": t["name"], "site": t["site"], "year": t["year"], "split": t["split"], "role": t["role"],
                "soil": t["soil"], "column": t["column"], "mode": s["mode"], "node_k": s["k"], "seed": s["seed"]}
        for d, e in eps.items():
            ins = e[mask_bin[e[:, 0]]] if len(e) else e
            near = ((ins[:, 0, None] <= (allb + after)[None, :]) & (ins[:, 1, None] >= (allb - look)[None, :])).any(1)
            fa_rows.append({**base, "detector": d, "n_alarm_episodes": int(len(ins)), "n_season_days": n_days,
                            "n_far_from_every_cell_danger": int((~near).sum()),
                            "provenance": PROV_SENSOR})
        for c in cells:
            b = c["b"]
            for d, e in eps.items():
                st = e[:, 0]
                ins = e[mask_bin[st]] if len(e) else e
                near = ((ins[:, 0, None] <= (b + after)[None, :]) & (ins[:, 1, None] >= (b - look)[None, :])).any(1)
                a = acc[(c["key"], t["site"], t["split"], s["mode"], d)]
                a["n_false"] += int((~near).sum())
                a["n_days"] += n_days
                for j, bj in enumerate(b):
                    w = st[(st >= bj - look) & (st <= bj)]
                    lead = float((bj - w.min()) / BPH) if len(w) else np.nan
                    a["n_ep"] += 1
                    a["n_det"] += int(len(w) > 0)
                    if len(w):
                        a["leads"].append(lead)
                    lo = bj - look
                    ep_rows.append({**base, "z_cm": c["key"][2], "c_kpa": c["key"][3], "phi_deg": c["key"][4],
                                    "beta_q": c["key"][5], "t_fs_utc": str(ts[c["k"][j]]),
                                    "t_fs_local_date": str(local[c["k"][j]].date()), "detector": d,
                                    "detected": bool(len(w)), "lead_h": lead, "alarm_on_at_t_fs": bool(al[d][bj]),
                                    "frac_60_not_clean_72h": float(bad[lo:bj + 1].mean()) if bad is not None else np.nan,
                                    "ws_score_max_72h": nanmax(sc["ws_score"][lo:bj + 1]),
                                    "w1_score_max_72h": nanmax(sc["w1_score"][lo:bj + 1]),
                                    "provenance_truth": PROV_MODEL, "provenance_series": PROV_SENSOR})
        if (t["soil"], t["column"]) == main_key[:2] and s["k"] in (-1, 0):
            mc = next(c for c in cells if c["key"] == main_key)
            if len(mc["k"]):
                keep.setdefault((t["site"], t["year"]), {"ts": ts, "fs": mc["fs"], "k": mc["k"]})[s["mode"]] = {
                    "xt": sc["xt"], "M": sc["M"], **{d: al[d] for d in al}}


def cell_metrics(acc):
    rows = []
    agg = defaultdict(lambda: {"n_ep": 0, "n_det": 0, "n_false": 0, "n_days": 0, "leads": []})
    for (key, site, split, mode, d), a in acc.items():
        for s in (site, "ALL"):
            g = agg[(key, s, split, mode, d)]
            for f in ("n_ep", "n_det", "n_false", "n_days"):
                g[f] += a[f]
            g["leads"] += a["leads"]
    for (key, site, split, mode, d), a in agg.items():
        rows.append({"soil": key[0], "column": key[1], "z_cm": key[2], "c_kpa": key[3], "phi_deg": key[4],
                     "beta_q": key[5], "role": "domain" if key[1] in DOMAIN_COLUMNS else "descriptive", "site": site,
                     "split": split, "mode": mode, "detector": d, "n_episodes": a["n_ep"], "n_detected": a["n_det"],
                     "detection_rate": a["n_det"] / a["n_ep"] if a["n_ep"] else np.nan,
                     "lead_median_h": float(np.median(a["leads"])) if a["leads"] else np.nan,
                     "n_false_alarms": a["n_false"], "n_node_season_days": a["n_days"],
                     "false_per_30d": a["n_false"] / (a["n_days"] / DAYS_PER) if a["n_days"] else np.nan})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- summaries (plan section 5)
def boot(x):
    x = np.asarray(x, dtype=float)
    if not len(x):
        return {"median": None, "ci95": [None, None], "n_cells": 0}
    idx = np.random.default_rng(BOOT_SEED).integers(0, len(x), (N_BOOT, len(x)))
    m = np.median(x[idx], axis=1)
    return {"median": float(np.median(x)), "ci95": [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))],
            "n_cells": int(len(x))}


CELL = ["soil", "column", "z_cm", "c_kpa", "phi_deg", "beta_q"]


def scored(cm, split, mode, det, role="domain", site="ALL", columns=None):
    s = cm[(cm["split"] == split) & (cm["mode"] == mode) & (cm["detector"] == det) & (cm["role"] == role)
           & (cm["site"] == site) & (cm["n_episodes"] > 0)]
    return s[s["column"].isin(columns)] if columns else s


def summary(cm, ep, split, mode, det, **kw):
    s = scored(cm, split, mode, det, **kw)
    e = ep[(ep["split"] == split) & (ep["mode"] == mode) & (ep["detector"] == det) & ep["detected"]]
    if kw.get("site", "ALL") != "ALL":
        e = e[e["site"] == kw["site"]]
    e = e.merge(s[CELL], on=CELL) if len(e) else e
    return {"detector": det, "mode": mode, "split": split, "detection": boot(s["detection_rate"]),
            "false_per_30d": boot(s["false_per_30d"]), "lead_median_h": float(e["lead_h"].median()) if len(e) else None,
            "n_episodes": int(s["n_episodes"].sum()), "n_detected": int(s["n_detected"].sum())}


def paired(cm, split, det_a, det_b, mode_a, mode_b, **kw):
    """Per-cell difference a - b of the detection rate over cells scored in both."""
    a = scored(cm, split, mode_a, det_a, **kw)[CELL + ["detection_rate"]]
    b = scored(cm, split, mode_b, det_b, **kw)[CELL + ["detection_rate"]]
    m = a.merge(b, on=CELL, suffixes=("_a", "_b"))
    return boot(m["detection_rate_a"] - m["detection_rate_b"])


def select_kappa(cm, ep):
    rows = []
    for k in KAPPA:
        s = summary(cm, ep, "SELECT", "measured", f"WS_k{k}")
        rows.append({"kappa": k, "detection_median": s["detection"]["median"],
                     "false_per_30d_median": s["false_per_30d"]["median"], "n_cells": s["detection"]["n_cells"]})
    cand = [r for r in rows if r["false_per_30d_median"] is not None and r["false_per_30d_median"] <= FA_MAX + TOL]
    if not cand:
        return None, rows
    best = max(r["detection_median"] for r in cand)
    return min(r["kappa"] for r in cand if r["detection_median"] >= best - TOL), rows


def q14_3a(med):
    if med is None:
        return "NO_EPISODES"
    return "W1_USEFUL" if med >= Q3A_USEFUL - TOL else ("W1_WEAK" if med >= Q3A_WEAK - TOL else "W1_BLIND")


def q14_3b(diff, ws_fa):
    if diff["median"] is None:
        return "NO_EPISODES"
    if diff["median"] >= Q3B_DIFF - TOL and diff["ci95"][0] > 0 and ws_fa is not None and ws_fa <= FA_MAX + TOL:
        return "WS_BETTER"
    if diff["median"] <= -Q3B_DIFF + TOL and diff["ci95"][1] < 0:
        return "WS_WORSE"
    return "NO_DIFF"


# ----------------------------------------------------------------------------- G2, G3 (plan section 8)
def gate_g2(seed_obs, t, o, ctx):
    a = run_series(t, o, ctx, n_nodes=2)[1:]
    b = run_series(t, o, ctx, n_nodes=2)[1:]
    same = all(np.array_equal(x["x60"], y["x60"], equal_nan=True) and np.array_equal(x["lab60"], y["lab60"])
               for x, y in zip(a, b))
    return {"gate_id": "G2_SEEDS_DETERMINISM", "status": "PASS" if same else "FAIL",
            "observed": {"seeds": seed_obs, "run": t["name"], "nodes_compared": [x["seed"] for x in a],
                         "identical_nan_aware": same}}


def gate_g3(runs, obs_by_run, ctx):
    """Noiseless W1 (rho 10) on the m14_2 main configuration reproduces m14_2_w1_lead.csv (4 NOT_ON)."""
    ref = pd.read_csv(os.path.join(M142, "m14_2_w1_lead.csv"))
    main_key = (M2.MAIN["soil"], M2.MAIN["column"], M2.MAIN["z_cm"], M2.MAIN["c_kpa"], M2.MAIN["phi_deg"],
                M2.MAIN["beta_q"])
    got = []
    for t in runs[(runs["soil"] == main_key[0]) & (runs["column"] == main_key[1])].to_dict("records"):
        o = obs_by_run[t["name"]]
        ts, _, _ = M2.season_axis(t["year"], len(o))
        c = next(c for c in truth_cells(t, o, ctx) if c["key"] == main_key)
        if not len(c["k"]):
            continue
        al, _ = detectors(np.repeat(100.0 * o["theta_60"].to_numpy(), BPH), ctx["rho"])
        a = al[f"W1_rho{ctx['rho']:g}"]
        st = np.array([s for s, _ in episodes(a)], dtype=int)
        for kk, bj in zip(c["k"], c["b"]):
            det = bool(((st >= bj - LOOK_H * BPH) & (st <= bj)).any())
            got.append({"site": t["site"], "year": t["year"], "fs_lt_1_start_utc": str(ts[kk]),
                        "status": "DETECTED" if det else ("ON" if a[bj] else "NOT_ON")})
    exp = [{"site": r["site"], "year": int(r["year"]), "fs_lt_1_start_utc": r["fs_lt_1_start_utc"],
            "status": r["w1_status"]} for r in ref.to_dict("records")]
    ok = got == exp
    return {"gate_id": "G3_W1_REPRODUCES_M14_2", "status": "PASS" if ok else "FAIL",
            "observed": {"got": got, "expected": exp}}, got


# ----------------------------------------------------------------------------- figure
def figure(keep, kappa, rho, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    items = [(sy, v, kk) for sy, v in sorted(keep.items()) for kk in v["k"]]
    if not items:
        return
    fig, axes = plt.subplots(len(items), 1, figsize=(10, 3.2 * len(items)), squeeze=False)
    ws = f"WS_k{kappa}" if kappa is not None else "WS_k0"
    for ax, ((site, year), v, kk) in zip(axes[:, 0], items):
        lo, hi = max(0, kk - 10 * 24), min(len(v["fs"]), kk + 3 * 24)
        th = np.arange(lo, hi)
        tb = np.arange(BPH * lo, BPH * hi) / BPH
        for mode, ls in (("noiseless", "-"), ("measured", "--")):
            s = v.get(mode)
            if s is None:
                continue
            ax.plot(tb, s["xt"][BPH * lo:BPH * hi], ls, color="tab:blue", lw=1, label=f"x~60 {mode}")
            ax.plot(tb, s["M"][BPH * lo:BPH * hi], ls, color="tab:green", lw=1, label=f"M(t) {mode}")
            y0 = 0.02 if mode == "noiseless" else 0.08
            for d, col in ((f"W1_rho{rho:g}", "tab:red"), (ws, "tab:purple")):
                on = s[d][BPH * lo:BPH * hi]
                ax.fill_between(tb, y0, y0 + 0.04, where=on, color=col, alpha=0.6, transform=ax.get_xaxis_transform(),
                                label=f"{d} {mode}")
        ax2 = ax.twinx()
        ax2.plot(th, v["fs"][lo:hi], color="k", lw=1.2, label="FS")
        ax2.axhline(1.0, color="k", ls=":", lw=0.8)
        ax.axvline(kk, color="k", ls=":", lw=0.8)
        ax.set_title(f"{site} {year}: FS < 1 at {v['ts'][kk]} UTC (m14_2 main configuration, node k = 0)", fontsize=9)
        ax.set_xlabel("hour of season (from 1 April 00:00 UTC)")
        ax.set_ylabel("soil moisture (%)")
        ax2.set_ylabel("FS")
    axes[0, 0].legend(fontsize=6, ncol=4, loc="upper left")
    fig.text(0.5, 0.005, "Truth = FS < 1 of the m14_2 model, not a real landslide. SIMULATED_SENSOR.", ha="center",
             fontsize=7)
    fig.tight_layout()
    fig.savefig(path + ".png", dpi=130)
    fig.savefig(path + ".pdf")
    plt.close(fig)


# ----------------------------------------------------------------------------- main
def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def main(stage, out=None):
    global OUT
    dev = stage == "dev"
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    dirty = git("status", "--porcelain", "--", "src", "config/simulator_v1.yaml", "experiments/temporal/m14")
    log(f"m14_3 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; "
        f"src/config/m14 scripts uncommitted changes: {'yes' if dirty else 'none'}")
    self_check()
    sha = check_inputs()
    log(f"m14_2 inputs SHA256: {jdump({f: v['match'] for f, v in sha.items()})}")
    if not all(v["match"] for v in sha.values()):
        raise SystemExit("m14_2 input SHA256 mismatch: stop (plan section 1)")
    sim = load_simulator_config()
    rho = float(sim["thresholds"]["per_site"][SITE_YB]["W1_rho"])
    vgd = pd.read_csv(M2.VG).set_index("config").to_dict("index")
    gamma_d = float(pd.read_csv(M1.SOIL).iloc[0]["gamma_kN_m3"])
    site_df = pd.read_csv(os.path.join(M142, "m14_2_sites.csv")).set_index("site")
    gpm = {"TT": M2.load_site_gpm("TT"), "MCC": rain_mod.load_gpm(SITE_YB)}  # m14_2 D17: MCC uses YenBai_001
    ctx = {"sim": sim, "rho": rho, "vgd": vgd, "gamma_d": gamma_d, "site_df": site_df, "gpm": gpm}
    runs = run_table()
    seeds = seeds_of(runs)
    dets = det_names(rho)
    cfg = {"stage": stage, "plan_commit": plan_commit, "deviations_commit": dev_commit,
           "m14_2_inputs": {f: v["expected"] for f, v in sha.items()}, "m14_2_main": M2.MAIN,
           "runs": {"order": "soil, column, site, year", "soils": M2.SOILS, "columns": M2.GPM_COLUMNS,
                    "sites": list(M2.EVENTS), "years": M1.YEARS, "n": len(runs), "n_usable": int(runs["usable"].sum()),
                    "domain_columns": DOMAIN_COLUMNS, "descriptive_columns": DESC_COLUMNS,
                    "not_usable": runs.loc[~runs["usable"], ["r", "name", "status"]].to_dict("records")},
           "nodes": {"K": K_NODES, "seed": "140000 + 10 r + k", "sample_params_i": f"{NODE_I0} + k",
                     "branch": "C", "site_params": SITE_YB, "Dv": 0, "dev": {"run": DEV_RUN, "k": DEV_K} if dev else None,
                     "theta": "HYDRUS theta x 100 at 20/40/60 cm, each hourly value repeated over 6 bins",
                     "rain_mm_bins": "GPM day / 144 over its UTC day (MCC: YenBai_001 file, m14_2 D17)",
                     "local_h": "src.iot.simulator.hydrology.local_hour, bin 0 = 1 April 00:00 UTC",
                     "draws": "sensor.draw on the full season (5136 h x 6), apply up to the HYDRUS stop"},
           "grid": {"c_kpa": M2.C_KPA, "phi_deg": M2.PHI_DEG, "beta_q": M2.BETA_Q, "slip_cm": M2.SLIP_CM,
                    "beta_deg": site_df[[f"beta_p{q}_deg" for q in M2.BETA_Q]].to_dict("index")},
           "truth": {"crossing": "m14_2 crossings (FS >= 1 -> < 1, both hours in local 1 May - 31 Oct)",
                     "merge": f"< {MERGE_H} hourly values with FS >= 1 since the previous FS < 1 run"},
           "split": {"SELECT": SELECT_YEARS, "EVAL": EVAL_YEARS},
           "detectors": {"names": dets, "W1_rho": rho, "W1_rho_descriptive": RHO_DESC, "WS_kappa": KAPPA,
                         "WS_window_bins": [WS_SPAN, WS_LAG, WS_MIN], "fa_max_per_30d": FA_MAX},
           "scoring": {"look_h": LOOK_H, "after_h": AFTER_H, "days_per": DAYS_PER, "n_boot": N_BOOT,
                       "boot_seed": BOOT_SEED, "q14_3a": [Q3A_WEAK, Q3A_USEFUL], "q14_3b_diff": Q3B_DIFF},
           "provenance": {"truth": PROV_MODEL, "series": PROV_SENSOR, "noise_ranges": PROV_THIRD}}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log("experiment config written (before any node is made)")
    seed_obs = check_seeds(seeds)
    check_params(seeds, sim)
    log(f"seeds checked: {jdump(seed_obs)}; constrain OK for every node")

    rs_all = pd.read_csv(os.path.join(M142, "m14_2_run_status.csv"))
    cols = ["run", "time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM]
    ob = pd.read_parquet(os.path.join(M142, "m14_2_hydrus_obs.parquet"), columns=cols)
    obs_by_run = {n: g.drop(columns="run").reset_index(drop=True) for n, g in ob.groupby("run", sort=False)}
    del ob
    gates = [gate_g1(sha, obs_by_run, rs_all, vgd, site_df, gamma_d)]
    log(f"G1 {gates[-1]['status']}: {jdump(gates[-1]['observed'])}")
    r0 = runs[(runs["soil"] == DEV_RUN[0]) & (runs["column"] == DEV_RUN[1]) & (runs["site"] == DEV_RUN[2])
              & (runs["year"] == DEV_RUN[3])].iloc[0].to_dict()
    gates.append(gate_g2(seed_obs, r0, obs_by_run[r0["name"]], ctx))
    log(f"G2 {gates[-1]['status']}: {jdump(gates[-1]['observed'])}")
    g3, g3_rows = gate_g3(runs, obs_by_run, ctx)
    gates.append(g3)
    log(f"G3 {g3['status']}: {jdump(g3['observed'])}")
    verdict = None
    if dev:  # plan section 3: one run, 2 nodes, detectors only; no truth scoring
        ser = run_series(r0, obs_by_run[r0["name"]], ctx, n_nodes=DEV_K)
        dv = []
        for s in ser:
            al, _ = detectors(s["x60"], rho)
            dv.append({"mode": s["mode"], "k": s["k"], "seed": s["seed"], "n_bins": len(s["x60"]),
                       "frac_nan": float(np.isnan(s["x60"]).mean()),
                       "frac_60_not_clean": float((s["lab60"] != "CLEAN").mean()) if s["lab60"] is not None else None,
                       "n_alarm_episodes": {d: len(episodes(a)) for d, a in al.items()}})
        log(f"dev nodes ({r0['name']}): {jdump(dv)}")
        gates.append({"gate_id": "G4_KAPPA_BEFORE_EVAL", "status": "NOT_APPLICABLE",
                      "observed": "dev scores no truth and selects no kappa (plan section 3)"})
    else:
        acc = defaultdict(lambda: {"n_ep": 0, "n_det": 0, "n_false": 0, "n_days": 0, "leads": []})
        ep_rows, fa_rows, keep = [], [], {}
        use = runs[runs["usable"]]

        def do_pass(split):
            sel = use[use["split"] == split]
            for i, t in enumerate(sel.to_dict("records")):
                process_run(t, obs_by_run[t["name"]], ctx, acc, ep_rows, fa_rows, keep)
                if (i + 1) % 20 == 0:
                    log(f"{split}: {i + 1}/{len(sel)} runs scored")
            log(f"{split}: {len(sel)} runs scored, {len(sel) * K_NODES} nodes")

        do_pass("SELECT")
        cm = cell_metrics(acc)
        kappa, krows = select_kappa(cm, pd.DataFrame(ep_rows))
        selp = os.path.join(OUT, P + "selected.json")
        with open(selp, "w", encoding="utf-8", newline="\n") as f:
            f.write(jdump({"kappa": kappa, "status": "SELECTED" if kappa is not None else "NO_CANDIDATE",
                           "rule": "max SELECT median detection among kappa with median false <= 1.0 / 30 d; "
                                   "ties -> smaller kappa", "candidates": krows}, indent=2) + "\n")
            f.flush()
            os.fsync(f.fileno())
        t_sel = time.time()
        log(f"selected.json written: kappa {kappa}; {jdump(krows)}")
        kappa_file = json.load(open(selp, encoding="utf-8"))["kappa"]
        t_eval = time.time()
        log(f"EVAL scoring start (kappa read back from selected.json: {kappa_file})")
        n_log_sel = len(M1.LOG) - 2
        do_pass("EVAL")
        cm = cell_metrics(acc)
        ep = pd.DataFrame(ep_rows)
        fa = pd.DataFrame(fa_rows)
        fa["false_far_per_30d"] = fa["n_far_from_every_cell_danger"] / (fa["n_season_days"] / DAYS_PER)
        write_csv(ep, "episodes.csv")
        write_csv(cm, "cell_metrics.csv")
        write_csv(fa, "false_alarms.csv")
        gates.append({"gate_id": "G4_KAPPA_BEFORE_EVAL",
                      "status": "PASS" if t_sel < t_eval and kappa_file == kappa and n_log_sel >= 0 else "FAIL",
                      "observed": {"selected_written_unix": t_sel, "eval_start_unix": t_eval, "kappa": kappa,
                                   "kappa_read_back": kappa_file, "log_line_selected": n_log_sel,
                                   "log_line_eval_start": n_log_sel + 1}})

        w1 = dets[0]
        ws = f"WS_k{kappa}" if kappa is not None else None
        main_dets = [w1] + ([ws] if ws else [])
        table = {f"{d}|{m}": summary(cm, ep, "EVAL", m, d) for d in dets for m in ("measured", "noiseless")}
        a_med = table[f"{w1}|measured"]["detection"]["median"]
        if ws:
            diff = paired(cm, "EVAL", ws, w1, "measured", "measured")
            vb = q14_3b(diff, table[f"{ws}|measured"]["false_per_30d"]["median"])
        else:
            diff, vb = None, "WS_NOT_SELECTED"
        loss = {d: paired(cm, "EVAL", d, d, "noiseless", "measured") for d in main_dets}
        by_col = {f"{d}|{m}|{c}": summary(cm, ep, "EVAL", m, d, columns=[c]) for d in main_dets
                  for m in ("measured", "noiseless") for c in DOMAIN_COLUMNS}
        by_site = {f"{d}|{m}|{s}": summary(cm, ep, "EVAL", m, d, site=s) for d in main_dets
                   for m in ("measured", "noiseless") for s in M2.EVENTS}
        desc_b2 = {f"{d}|{m}|{c}": summary(cm, ep, sp, m, d, role="descriptive", columns=[c]) for d in main_dets
                   for m in ("measured", "noiseless") for c in DESC_COLUMNS for sp in ("EVAL",)}
        ev_dom = ep[(ep["split"] == "EVAL") & (ep["role"] == "domain") & (ep["mode"] == "measured")
                    & (ep["detector"] == w1)]
        main_ep = ep[(ep["soil"] == M2.MAIN["soil"]) & (ep["column"] == M2.MAIN["column"])
                     & (ep["z_cm"] == M2.MAIN["z_cm"]) & (ep["c_kpa"] == M2.MAIN["c_kpa"])
                     & (ep["phi_deg"] == M2.MAIN["phi_deg"]) & (ep["beta_q"] == M2.MAIN["beta_q"])]
        main_rows = []
        for (site, year, tfs), g in main_ep.groupby(["site", "year", "t_fs_utc"]):
            row = {"site": site, "year": int(year), "t_fs_utc": tfs, "split": g["split"].iloc[0]}
            for d in main_dets:
                n = g[(g["detector"] == d) & (g["mode"] == "noiseless")]
                m = g[(g["detector"] == d) & (g["mode"] == "measured")]
                row[f"{d}_noiseless"] = bool(n["detected"].iloc[0])
                row[f"{d}_measured_n_detected_of_{K_NODES}"] = int(m["detected"].sum())
                row[f"{d}_lead_h_noiseless"] = n["lead_h"].iloc[0]
            g1 = g[g["detector"] == w1]
            row["ws_score_max_72h_noiseless"] = float(g1[g1["mode"] == "noiseless"]["ws_score_max_72h"].iloc[0])
            row["w1_score_max_72h_noiseless"] = float(g1[g1["mode"] == "noiseless"]["w1_score_max_72h"].iloc[0])
            row["ws_score_max_72h_measured_median"] = float(g1[g1["mode"] == "measured"]["ws_score_max_72h"].median())
            main_rows.append(row)

        def dist(x):
            x = pd.Series(x).dropna()
            return {"p10": float(x.quantile(0.1)), "p50": float(x.median()), "p90": float(x.quantile(0.9)),
                    "n": int(len(x))} if len(x) else {"n": 0}

        evw = ep[(ep["split"] == "EVAL") & (ep["role"] == "domain") & (ep["detector"] == w1)]
        verdict = {
            "Q14_3a": {"verdict": q14_3a(a_med), "detector": w1, "detection": table[f"{w1}|measured"]["detection"],
                       "rule": "EVAL, measured, median over scored cells; >= 0.5 USEFUL, [0.2, 0.5) WEAK, < 0.2 BLIND"},
            "Q14_3b": {"verdict": vb, "kappa": kappa, "kappa_status": "SELECTED" if kappa is not None else
                       "NO_CANDIDATE", "diff_ws_minus_w1": diff,
                       "ws_false_per_30d": table[f"{ws}|measured"]["false_per_30d"] if ws else None,
                       "rule": "WS_BETTER: median diff >= 0.2, CI low > 0, WS median false <= 1.0/30 d; "
                               "WS_WORSE: median diff <= -0.2, CI high < 0; else NO_DIFF"},
            "Q14_3c": {"noiseless_minus_measured": loss, "by_column": by_col, "by_site": by_site,
                       "frac_60_not_clean_72h_eval_measured": float(ev_dom["frac_60_not_clean_72h"].mean())
                       if len(ev_dom) else None},
            "table_eval": table, "selection": krows,
            "descriptive": {"B2_ks100_before_saturated_stop": desc_b2, "main_config_episodes": main_rows,
                            "score_max_72h_eval_domain": {
                                m: {"ws": dist(evw[evw["mode"] == m]["ws_score_max_72h"]),
                                    "w1": dist(evw[evw["mode"] == m]["w1_score_max_72h"])}
                                for m in ("measured", "noiseless")},
                            "n_scored_cells_eval": table[f"{w1}|measured"]["detection"]["n_cells"]},
            "statement": "Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật."}
        write_text(os.path.join(OUT, P + "verdict.json"), jdump(verdict, indent=2) + "\n")
        log(f"Q14_3a {verdict['Q14_3a']['verdict']} ({jdump(verdict['Q14_3a']['detection'])}); Q14_3b {vb} "
            f"(kappa {kappa}, diff {jdump(diff)})")
        figure(keep, kappa, rho, os.path.join(OUT, P + "fig_episodes"))
    rc5, msg5 = M2.run_pytest("tests/")
    gates.append({"gate_id": "G5_PYTEST", "status": "PASS" if rc5 == 0 else "FAIL",
                  "observed": {"returncode": rc5, "summary": msg5}})
    log(f"G5 {gates[-1]['status']}: {msg5}")
    status = "PASS" if all(g["status"] in ("PASS", "NOT_APPLICABLE") for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m14_3", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates,
                      "verdict": verdict and {q: verdict[q]["verdict"] for q in ("Q14_3a", "Q14_3b")}},
                     indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "matplotlib", "pyarrow", "PyYAML")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    log(f"m14_3 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t0:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(M1.LOG) + "\n")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m14_3/m14_3_report.md first")
    dst = "artifacts/results/m14_3"
    os.makedirs(dst, exist_ok=True)
    allf = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in allf if os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]  # hash only (m14_2 D18)
    for f in allf:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "not_mirrored_over_10MB": big,
         "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(os.path.join(OUT, f))}
                   for f in allf}}, indent=2) + "\n")
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(allf) - len(big)} files to {dst}; hash only: {big}")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "dev":
        if not a.out:
            raise SystemExit("--stage dev needs --out outside results/")
        main("dev", a.out)
    elif a.stage == "official":
        main("official")
    else:
        ap.error("--stage or --mirror")
