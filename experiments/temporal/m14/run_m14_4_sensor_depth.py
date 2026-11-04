"""m14_4: sensor depth and 72 h rain for the near-saturation rule, scored against the m14_2 model truth FS < 1.

Plan: artifacts/decisions/m14_4_plan.md; deviations: artifacts/decisions/m14_4_deviations.md.
Everything of m14_3 is imported from run_m14_3_detector_truth.py (inputs, runs, seeds, virtual nodes run_series /
make_node, truth_cells, ws_score, cell_metrics, boot, scored, summary). Only m14_3's per-cell scoring is inline in its
process_run; it is re-written here with the same rules and G1 checks it value for value against m14_3 (WS60).
Detectors (plan section 2): WS60 (kappa), WSz (same rule on a deep channel at the slip depth z of the cell), WSR
(WS60 and 72 h rain >= r, score min(ws + kappa, R72 - r) >= 0), WP (ideal noiseless pressure head h(z) >= h*,
descriptive). The deep channel is the node's own sensor.draw (same seed) applied with theta_z as the third column.
Provenance: HYDRUS h, theta and FS are m14_2 model output (SIMULATED); GPM rain HISTORICAL_REMOTE_SENSING; node
series SIMULATED_SENSOR (noise ranges THIRD_PARTY_SENSOR, m12_7 D6).
The truth is FS < 1 of a model, not a real landslide; not a validated installation recommendation. Experimental
prototype; no operational claim.

Run from the repo root:
    python experiments/temporal/m14/run_m14_4_sensor_depth.py --stage dev --out <scratch dir>
    python experiments/temporal/m14/run_m14_4_sensor_depth.py --stage official      # writes results/m14_4/
    python experiments/temporal/m14/run_m14_4_sensor_depth.py --mirror              # after the report
"""
import argparse
import importlib.util
import json
import os
import platform
import re
import shutil
import sys
import time
import warnings
from collections import defaultdict
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))

from src.temporal.warning.detectors import episodes, hold_alarm  # noqa: E402


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M3 = load_module(os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_m14_3_detector_truth.py"),
                 "run_m14_3_detector_truth")
M2, M1 = M3.M2, M3.M1
log, write_text, git, sha256, jdump = M3.log, M3.write_text, M3.git, M3.sha256, M3.jdump

OUT = "results/m14_4"
P = "m14_4_"
PLAN = "artifacts/decisions/m14_4_plan.md"
DEV = "artifacts/decisions/m14_4_deviations.md"
M143 = "results/m14_3"
M143_MANIFEST = "artifacts/results/m14_3/m14_3_mirror_manifest.json"
PROV_RAIN = "HISTORICAL_REMOTE_SENSING"
BPH, K_NODES, CELL = M3.BPH, M3.K_NODES, M3.CELL
# plan section 2
KAPPA = M3.KAPPA
R_MM = (30, 50, 80, 120)
H_STAR = (-20, -10, 0)  # cm
R_H = 72
FALLBACK = {"WS60": "WS60_k0", "WSz": "WSz_k0", "WSR": "WSR_k0_r50"}  # plan section 3 when NO_CANDIDATE
FA_MAX, TOL = M3.FA_MAX, M3.TOL
DET_MIN, Q_FA = 0.5, 1.0
G1_TOL, G3_TOL = 1e-9, 1e-9
DEV_K = 2
CM_FIELDS = ["n_episodes", "n_detected", "detection_rate", "lead_median_h", "n_false_alarms", "n_node_season_days",
             "false_per_30d"]
EP_COLS = ["run", "site", "year", "split", "role", "soil", "column", "z_cm", "c_kpa", "phi_deg", "beta_q",
           "t_fs_utc", "t_fs_local_date", "mode", "node_k", "seed", "detector", "detected", "lead_h",
           "alarm_on_at_t_fs"]


def families():
    return {"WS60": [f"WS60_k{k}" for k in KAPPA], "WSz": [f"WSz_k{k}" for k in KAPPA],
            "WSR": [f"WSR_k{k}_r{r}" for k in KAPPA for r in R_MM], "WP": [f"WP_h{h:g}" for h in H_STAR]}


def params(d):
    k, r, h = re.search(r"_k(\d+)", d), re.search(r"_r(\d+)", d), re.search(r"^WP_h(-?\d+)", d)
    return {"kappa": int(k[1]) if k else None, "r_mm": int(r[1]) if r else None,
            "h_star_cm": float(h[1]) if h else None}


# ----------------------------------------------------------------------------- rain and channels
def rain72(t, n_hours, ctx):
    """Hourly HYDRUS rain (GPM day / 24, m14_2 D6; MCC YenBai_001, m14_2 D17); R72 at hour k = rain of hours
    k-71..k, i.e. (t - 72 h, t] for the state printed at the end of hour k. Returns (daily mm, R72 per hour)."""
    d = M1.season_rain(ctx["gpm"][t["site"]], t["year"]).to_numpy()
    cs = np.r_[0.0, np.cumsum(np.repeat(d / 24.0, 24))]
    k = np.arange(len(cs) - 1)
    return d, (cs[k + 1] - cs[np.maximum(0, k + 1 - R_H)])[:n_hours]


def channels(t, o, ctx, zs, n_nodes=K_NODES):
    """m14_3 run_series for the 60 cm channel; the deep channel at z is run_series with theta_60 replaced by theta_z
    (same seeds, so the same sensor.draw: offsets, noise, loss)."""
    base = M3.run_series(t, o, ctx, n_nodes=n_nodes)
    deep = {z: M3.run_series(t, o.assign(theta_60=o[f"theta_{z}"]), ctx, n_nodes=n_nodes) for z in zs}
    for i, s in enumerate(base):
        assert all(deep[z][i]["seed"] == s["seed"] for z in zs)
        s["xz"] = {z: deep[z][i]["x60"] for z in zs}
    return base


def alarms(x60, xz, r72b, hz=None):
    _, _, sw = M3.ws_score(x60)
    g = {f"WS60_k{k}": hold_alarm(sw, -float(k)) for k in KAPPA}
    g.update({f"WSR_k{k}_r{r}": hold_alarm(np.minimum(sw + k, r72b - r), 0.0) for k in KAPPA for r in R_MM})
    pz = {}
    for z, x in xz.items():
        swz = M3.ws_score(x)[2]
        pz[z] = {f"WSz_k{k}": hold_alarm(swz, -float(k)) for k in KAPPA}
        if hz is not None:  # WP: ideal noiseless pressure head, no sensor model (plan section 2)
            pz[z].update({f"WP_h{h:g}": hold_alarm(hz[z], float(h)) for h in H_STAR})
    return g, pz


def ep_arr(a):
    return np.array(episodes(a), dtype=int).reshape(-1, 2)


# ----------------------------------------------------------------------------- one HYDRUS run
def process_run(t, o, ctx, acc, ep_rows, fa_rows, keep, n_nodes=K_NODES, only=None):
    """m14_3 scoring rules (plan section 5, D4-D5) for every detector of every cell of one run."""
    ts, local, mask = M2.season_axis(t["year"], len(o))
    n_days = int(local[mask].nunique())
    mask_bin = np.repeat(np.asarray(mask), BPH)
    look, after = M3.LOOK_H * BPH, M3.AFTER_H * BPH
    cells = M3.truth_cells(t, o, ctx)
    zs = sorted({c["key"][2] for c in cells})
    allb = np.unique(np.concatenate([c["b"] for c in cells]))
    _, r72h = rain72(t, len(o), ctx)
    r72b = np.repeat(r72h, BPH)
    hz = {z: np.repeat(o[f"h_{z}"].to_numpy(), BPH) for z in zs}
    use = (lambda d: True) if only is None else (lambda d: d.startswith(only))
    main_key = tuple(M2.MAIN[k] for k in ("soil", "column", "z_cm", "c_kpa", "phi_deg", "beta_q"))

    def near(e, b):
        ins = e[mask_bin[e[:, 0]]] if len(e) else e
        return ins, ((ins[:, 0, None] <= (b + after)[None, :]) & (ins[:, 1, None] >= (b - look)[None, :])).any(1)

    for s in channels(t, o, ctx, zs, n_nodes):
        g, pz = alarms(s["x60"], s["xz"], r72b, hz if s["mode"] == "noiseless" else None)
        ge = {d: ep_arr(a) for d, a in g.items() if use(d)}
        pe = {z: {d: ep_arr(a) for d, a in v.items() if use(d)} for z, v in pz.items()}
        base = {"run": t["name"], "site": t["site"], "year": t["year"], "split": t["split"], "role": t["role"],
                "soil": t["soil"], "column": t["column"], "mode": s["mode"], "node_k": s["k"], "seed": s["seed"]}
        for z, d, e in [(None, d, e) for d, e in ge.items()] + [(z, d, e) for z, v in pe.items() for d, e in v.items()]:
            ins, nr = near(e, allb)
            fa_rows.append({**base, "z_cm": z, "detector": d, "n_alarm_episodes": int(len(ins)),
                            "n_season_days": n_days, "n_far_from_every_cell_danger": int((~nr).sum())})
        for c in cells:
            b = c["b"]
            dets = {**ge, **pe[c["key"][2]]}
            al = {**g, **pz[c["key"][2]]}
            for d, e in dets.items():
                st = e[:, 0]
                _, nr = near(e, b)
                a = acc[(c["key"], t["site"], t["split"], s["mode"], d)]
                a["n_false"] += int((~nr).sum())
                a["n_days"] += n_days
                for j, bj in enumerate(b):
                    w = st[(st >= bj - look) & (st <= bj)]
                    lead = float((bj - w.min()) / BPH) if len(w) else np.nan
                    a["n_ep"] += 1
                    a["n_det"] += int(len(w) > 0)
                    if len(w):
                        a["leads"].append(lead)
                    ep_rows.append((t["name"], t["site"], t["year"], t["split"], t["role"], t["soil"], t["column"],
                                    *c["key"][2:], str(ts[c["k"][j]]), str(local[c["k"][j]].date()), s["mode"],
                                    s["k"], s["seed"], d, bool(len(w)), lead, bool(al[d][bj])))
        if (t["soil"], t["column"]) == main_key[:2] and s["k"] in (-1, 0):
            mc = next(c for c in cells if c["key"] == main_key)
            if len(mc["k"]):
                v = keep.setdefault((t["site"], t["year"]), {"ts": ts, "fs": mc["fs"], "k": mc["k"], "r72": r72h})
                v[s["mode"]] = {"x60": s["x60"], "xz": s["xz"][main_key[2]], **g, **pz[main_key[2]]}


# ----------------------------------------------------------------------------- gates
def check_inputs():
    m3 = json.load(open(M143_MANIFEST, encoding="utf-8"))["files"]
    out = {f"m14_3/{f}": {"sha256": sha256(os.path.join(M143, f)), "expected": v["sha256"]} for f, v in m3.items()}
    for v in out.values():
        v["match"] = v["sha256"] == v["expected"]
    return {**{f"m14_2/{f}": v for f, v in M3.check_inputs().items()}, **out}


def gate_g1_run(name, ep, fa, ks):
    """Dev: WS60 of one run against m14_3_episodes.csv and m14_3_false_alarms.csv (same run, nodes ks)."""
    e3 = pd.read_csv(os.path.join(M143, "m14_3_episodes.csv"),
                     usecols=["run", "mode", "node_k", "detector", "z_cm", "c_kpa", "phi_deg", "beta_q", "t_fs_utc",
                              "detected", "lead_h"])
    e3 = e3[(e3["run"] == name) & e3["node_k"].isin(ks) & e3["detector"].str.startswith("WS_k")]
    f3 = pd.read_csv(os.path.join(M143, "m14_3_false_alarms.csv"))
    f3 = f3[(f3["run"] == name) & f3["node_k"].isin(ks) & f3["detector"].str.startswith("WS_k")]
    key = ["mode", "node_k", "detector"]
    e4 = ep[ep["detector"].str.startswith("WS60_")].assign(detector=lambda x: x["detector"].str.replace("WS60_", "WS_"))
    f4 = fa[fa["detector"].str.startswith("WS60_")].assign(detector=lambda x: x["detector"].str.replace("WS60_", "WS_"))
    mf = f3.merge(f4, on=key, suffixes=("_3", "_4"))
    fa_ok = len(mf) == len(f3) == len(f4) and all(
        (mf[c + "_3"] == mf[c + "_4"]).all() for c in ("n_alarm_episodes", "n_season_days", "n_far_from_every_cell_danger"))
    ke = key + ["z_cm", "c_kpa", "phi_deg", "beta_q", "t_fs_utc"]
    e4 = e4.astype(e3[ke].dtypes.to_dict())  # an empty episode table has object columns
    me = e3.merge(e4, on=ke, suffixes=("_3", "_4"))
    ep_ok = len(me) == len(e3) == len(e4) and bool((me["detected_3"] == me["detected_4"]).all()) and bool(
        np.allclose(me["lead_h_3"].to_numpy(float), me["lead_h_4"].to_numpy(float), equal_nan=True, atol=G1_TOL,
                    rtol=0))
    return fa_ok and ep_ok, {"run": name, "nodes": ks, "false_alarm_rows": [len(f3), len(f4), len(mf)],
                             "episode_rows": [len(e3), len(e4), len(me)], "false_alarm_match": fa_ok,
                             "episode_match": ep_ok}


def gate_g1_cells(cm):
    """Official: WS60 cell metrics equal m14_3_cell_metrics.csv (WS_k, SELECT and EVAL, every site, both modes)."""
    c3 = pd.read_csv(os.path.join(M143, "m14_3_cell_metrics.csv"))
    c3 = c3[c3["detector"].str.startswith("WS_k")]
    c4 = cm[cm["detector"].str.startswith("WS60_")].assign(detector=lambda x: x["detector"].str.replace("WS60_", "WS_"))
    key = CELL + ["site", "split", "mode", "detector"]
    m = c3.merge(c4, on=key, suffixes=("_3", "_4"))
    diff = {f: float(np.nanmax(np.abs(m[f + "_3"].to_numpy(float) - m[f + "_4"].to_numpy(float)), initial=0.0))
            for f in CM_FIELDS}
    nan_eq = {f: bool((m[f + "_3"].isna() == m[f + "_4"].isna()).all()) for f in CM_FIELDS}
    ok = len(m) == len(c3) == len(c4) and all(v <= G1_TOL for v in diff.values()) and all(nan_eq.values())
    return ok, {"rows": [len(c3), len(c4), len(m)], "max_abs_diff": diff, "nan_pattern_equal": nan_eq}


def gate_g2(t, o, ctx):
    zs = list(M2.SLIP_CM[t["column"]])
    a, b = channels(t, o, ctx, zs, DEV_K), channels(t, o, ctx, zs, DEV_K)
    same = all(np.array_equal(x["xz"][z], y["xz"][z], equal_nan=True) for x, y in zip(a, b) for z in zs)
    fake = channels(t, o.assign(**{f"theta_{z}": o["theta_60"] for z in zs}), ctx, zs, DEV_K)
    z60 = all(np.array_equal(s["xz"][z], s["x60"], equal_nan=True) for s in fake for z in zs)
    return {"gate_id": "G2_DEEP_CHANNEL", "status": "PASS" if same and z60 else "FAIL",
            "observed": {"run": t["name"], "z_cm": zs, "series": [(s["mode"], s["k"], s["seed"]) for s in a],
                         "deep_identical_nan_aware": same, "deep_with_theta60_equals_60cm": z60}}


def gate_g3(runs, obs_by_run, ctx):
    """R72 at the end of each UTC season day d (hour 24 d + 23) = GPM of days d-2..d, for every usable run."""
    worst, n = 0.0, 0
    for t in runs[runs["usable"]].to_dict("records"):
        nh = len(obs_by_run[t["name"]])
        d, r72 = rain72(t, nh, ctx)
        days = np.arange(2, nh // 24)
        got = r72[24 * days + 23]
        exp = np.array([d[x - 2:x + 1].sum() for x in days])
        worst, n = max(worst, float(np.max(np.abs(got - exp)))), n + len(days)
    return {"gate_id": "G3_RAIN72", "status": "PASS" if worst <= G3_TOL else "FAIL",
            "observed": {"n_day_ends": n, "max_abs_diff_mm": worst, "tol_mm": G3_TOL}}


# ----------------------------------------------------------------------------- summaries (plan section 3)
def select(cm, ep, dets):
    rows = []
    for d in dets:
        s = M3.summary(cm, ep, "SELECT", "measured", d)
        rows.append({"detector": d, **params(d), "detection_median": s["detection"]["median"],
                     "false_per_30d_median": s["false_per_30d"]["median"], "n_cells": s["detection"]["n_cells"]})
    cand = [r for r in rows if r["false_per_30d_median"] is not None and r["false_per_30d_median"] <= FA_MAX + TOL]
    if not cand:
        return None, rows
    best = max(r["detection_median"] for r in cand)
    top = [r for r in cand if r["detection_median"] >= best - TOL]
    return sorted(top, key=lambda r: (r["kappa"], -(r["r_mm"] or 0)))[0]["detector"], rows


def verdict_class(sel, s):
    if sel is None:
        return "NO_CANDIDATE"
    ok = (s["detection"]["median"] is not None and s["detection"]["median"] >= DET_MIN - TOL
          and s["false_per_30d"]["median"] <= Q_FA + TOL)
    return "PASS" if ok else "FAIL_EVAL"


def paired(cm, split, da, db, ma, mb, metric):
    a = M3.scored(cm, split, ma, da)[CELL + [metric]]
    b = M3.scored(cm, split, mb, db)[CELL + [metric]]
    m = a.merge(b, on=CELL, suffixes=("_a", "_b"))
    return M3.boot(m[metric + "_a"] - m[metric + "_b"])


# ----------------------------------------------------------------------------- figure
def figure(keep, used, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    items = [(sy, v, kk) for sy, v in sorted(keep.items()) for kk in v["k"]]
    if not items:
        return
    fig, axes = plt.subplots(len(items), 1, figsize=(10, 3.4 * len(items)), squeeze=False)
    colors = ["tab:purple", "tab:orange", "tab:red", "tab:brown", "tab:gray", "tab:olive"]
    for ax, ((site, year), v, kk) in zip(axes[:, 0], items):
        lo, hi = max(0, kk - 10 * 24), min(len(v["fs"]), kk + 3 * 24)
        tb = np.arange(BPH * lo, BPH * hi) / BPH
        for mode, ls in (("noiseless", "-"), ("measured", "--")):
            s = v.get(mode)
            if s is None:
                continue
            ax.plot(tb, s["x60"][BPH * lo:BPH * hi], ls, color="tab:blue", lw=1, label=f"theta60 {mode}")
            ax.plot(tb, s["xz"][BPH * lo:BPH * hi], ls, color="tab:green", lw=1, label=f"theta_z {mode}")
            y0 = 0.02 if mode == "noiseless" else 0.02 + 0.05 * (len(used) + 1)
            for i, d in enumerate(used):
                if d not in s:
                    continue
                ax.fill_between(tb, y0 + 0.05 * i, y0 + 0.05 * i + 0.04, where=s[d][BPH * lo:BPH * hi],
                                color=colors[i % len(colors)], alpha=0.6, transform=ax.get_xaxis_transform(),
                                label=f"{d} {mode}")
        ax2 = ax.twinx()
        ax2.plot(np.arange(lo, hi), v["fs"][lo:hi], color="k", lw=1.2, label="FS")
        ax2.axhline(1.0, color="k", ls=":", lw=0.8)
        ax3 = ax.twinx()
        ax3.spines["right"].set_position(("outward", 45))
        ax3.plot(np.arange(lo, hi), v["r72"][lo:hi], color="tab:cyan", lw=1, label="R72 (mm)")
        ax3.set_ylabel("R72 (mm)", color="tab:cyan")
        ax.axvline(kk, color="k", ls=":", lw=0.8)
        ax.set_title(f"{site} {year}: FS < 1 at {v['ts'][kk]} UTC (m14_2 main configuration, z = 150 cm, node k = 0)",
                     fontsize=9)
        ax.set_xlabel("hour of season (from 1 April 00:00 UTC)")
        ax.set_ylabel("soil moisture (%)")
        ax2.set_ylabel("FS")
    axes[0, 0].legend(fontsize=6, ncol=4, loc="upper left")
    fig.text(0.5, 0.004, "Truth = FS < 1 of the m14_2 model, not a real landslide. SIMULATED_SENSOR; rain GPM.",
             ha="center", fontsize=7)
    fig.tight_layout()
    fig.savefig(path + ".png", dpi=120)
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
    log(f"m14_4 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; "
        f"src/config/m14 scripts uncommitted changes: {'yes' if dirty else 'none'}")
    M3.self_check()
    sha = check_inputs()
    log(f"inputs SHA256 (m14_2 and m14_3 manifests): {sum(v['match'] for v in sha.values())}/{len(sha)} match")
    if not all(v["match"] for v in sha.values()):
        raise SystemExit("input SHA256 mismatch: stop (prompt step 0)")
    sim = M3.load_simulator_config()
    rho = float(sim["thresholds"]["per_site"][M3.SITE_YB]["W1_rho"])
    vgd = pd.read_csv(M2.VG).set_index("config").to_dict("index")
    gamma_d = float(pd.read_csv(M1.SOIL).iloc[0]["gamma_kN_m3"])
    site_df = pd.read_csv(os.path.join(M3.M142, "m14_2_sites.csv")).set_index("site")
    gpm = {"TT": M2.load_site_gpm("TT"), "MCC": M3.rain_mod.load_gpm(M3.SITE_YB)}  # m14_2 D17
    ctx = {"sim": sim, "rho": rho, "vgd": vgd, "gamma_d": gamma_d, "site_df": site_df, "gpm": gpm}
    runs = M3.run_table()
    seeds = M3.seeds_of(runs)
    fam = families()
    cfg = {"stage": stage, "plan_commit": plan_commit, "deviations_commit": dev_commit,
           "inputs": {f: v["expected"] for f, v in sha.items()}, "m14_3_imported": "run_m14_3_detector_truth.py",
           "runs": {"n": len(runs), "n_usable": int(runs["usable"].sum()), "as": "m14_3 run_table"},
           "nodes": {"K": K_NODES, "seed": "140000 + 10 r + k (m14_3)", "dev": DEV_K if dev else None,
                     "deep_channel": "m14_3 run_series with theta_60 replaced by theta_z (same seed, same draws)"},
           "detectors": fam, "kappa": KAPPA, "r_mm": R_MM, "h_star_cm": H_STAR, "rain_window_h": R_H,
           "rain": "GPM day / 24 per hour (HYDRUS input, m14_2 D6); MCC YenBai_001 (m14_2 D17), TT data/m14_2",
           "wsr_score": "min(ws_score + kappa, R72 - r), hold_alarm threshold 0",
           "wp": "noiseless HYDRUS h(z) >= h*, descriptive", "fallback_if_no_candidate": FALLBACK,
           "selection": "SELECT, measured: max median detection among params with median false <= 1.0 / 30 d; "
                        "ties -> smaller kappa, then larger r",
           "verdict": {"detection_min": DET_MIN, "false_max_per_30d": Q_FA},
           "split": {"SELECT": M3.SELECT_YEARS, "EVAL": M3.EVAL_YEARS},
           "provenance": {"truth": M3.PROV_MODEL, "series": M3.PROV_SENSOR, "rain": PROV_RAIN,
                          "noise_ranges": M3.PROV_THIRD}}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log("experiment config written (before any node is made)")
    seed_obs = M3.check_seeds(seeds)
    M3.check_params(seeds, sim)
    log(f"seeds checked (m14_3 set): {jdump(seed_obs)}")
    cols = ["run", "time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM]
    ob = pd.read_parquet(os.path.join(M3.M142, "m14_2_hydrus_obs.parquet"), columns=cols)
    obs_by_run = {n: g.drop(columns="run").reset_index(drop=True) for n, g in ob.groupby("run", sort=False)}
    del ob
    r0 = runs[(runs["soil"] == M3.DEV_RUN[0]) & (runs["column"] == M3.DEV_RUN[1]) & (runs["site"] == M3.DEV_RUN[2])
              & (runs["year"] == M3.DEV_RUN[3])].iloc[0].to_dict()
    gates = []
    g2 = gate_g2(r0, obs_by_run[r0["name"]], ctx)
    g3 = gate_g3(runs, obs_by_run, ctx)
    acc = defaultdict(lambda: {"n_ep": 0, "n_det": 0, "n_false": 0, "n_days": 0, "leads": []})
    ep_rows, fa_rows, keep = [], [], {}
    verdict = None
    if dev:  # one SELECT run, 2 nodes, WS60 only (compared with m14_3); no EVAL, no selection
        process_run(r0, obs_by_run[r0["name"]], ctx, acc, ep_rows, fa_rows, keep, n_nodes=DEV_K, only="WS60")
        ok1, o1 = gate_g1_run(r0["name"], pd.DataFrame(ep_rows, columns=EP_COLS), pd.DataFrame(fa_rows),
                              [-1] + list(range(DEV_K)))
        gates.append({"gate_id": "G1_INPUTS_WS60", "status": "PASS" if ok1 else "FAIL",
                      "observed": {"sha256_all_match": True, "n_files": len(sha), "ws60_vs_m14_3": o1}})
        gates += [g2, g3, {"gate_id": "G4_PARAMS_BEFORE_EVAL", "status": "NOT_APPLICABLE",
                           "observed": "dev selects no parameter and scores no EVAL"}]
    else:
        use = runs[runs["usable"]]

        def do_pass(split):
            sel = use[use["split"] == split]
            for i, t in enumerate(sel.to_dict("records")):
                process_run(t, obs_by_run[t["name"]], ctx, acc, ep_rows, fa_rows, keep)
                if (i + 1) % 20 == 0:
                    log(f"{split}: {i + 1}/{len(sel)} runs scored")
            log(f"{split}: {len(sel)} runs scored")

        do_pass("SELECT")
        cm = M3.cell_metrics(acc)
        ep = pd.DataFrame(ep_rows, columns=EP_COLS)
        chosen, cand = {}, {}
        for f in ("WS60", "WSz", "WSR"):
            chosen[f], cand[f] = select(cm, ep, fam[f])
        selp = os.path.join(OUT, P + "selected.json")
        with open(selp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(jdump({"selected": chosen, "status": {f: "SELECTED" if v else "NO_CANDIDATE"
                                                           for f, v in chosen.items()},
                            "rule": cfg["selection"], "candidates": cand}, indent=2) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        t_sel = time.time()
        log(f"selected.json written: {jdump(chosen)}")
        back = json.load(open(selp, encoding="utf-8"))["selected"]
        t_eval = time.time()
        log(f"EVAL scoring start (parameters read back from selected.json: {jdump(back)})")
        n_log_sel = len(M1.LOG) - 2
        do_pass("EVAL")
        cm = M3.cell_metrics(acc)
        ep = pd.DataFrame(ep_rows, columns=EP_COLS)
        del ep_rows
        fa = pd.DataFrame(fa_rows)
        ok1, o1 = gate_g1_cells(cm)
        gates.append({"gate_id": "G1_INPUTS_WS60", "status": "PASS" if ok1 else "FAIL",
                      "observed": {"sha256_all_match": True, "n_files": len(sha), "ws60_vs_m14_3_cell_metrics": o1}})
        gates += [g2, g3, {"gate_id": "G4_PARAMS_BEFORE_EVAL",
                           "status": "PASS" if t_sel < t_eval and back == chosen else "FAIL",
                           "observed": {"selected_written_unix": t_sel, "eval_start_unix": t_eval, "selected": chosen,
                                        "read_back": back, "log_line_selected": n_log_sel,
                                        "log_line_eval_start": n_log_sel + 1}}]
        write_csv(cm, "cell_metrics.csv")
        write_csv(ep, "episodes.csv")
        write_csv(fa, "false_alarms.csv")

        used = {f: chosen[f] or FALLBACK[f] for f in ("WS60", "WSz", "WSR")}
        modes = ("measured", "noiseless")
        table = {f"{d}|{m}": M3.summary(cm, ep, "EVAL", m, d) for f in ("WS60", "WSz", "WSR") for d in fam[f]
                 for m in modes}
        table.update({f"{d}|noiseless": M3.summary(cm, ep, "EVAL", "noiseless", d) for d in fam["WP"]})
        q = {f: verdict_class(chosen[f], table[f"{chosen[f]}|measured"] if chosen[f] else None) for f in ("WSz", "WSR")}
        prow = []
        for name, a, b, ma, mb in [("WSz-WS60", used["WSz"], used["WS60"], "measured", "measured"),
                                   ("WSR-WS60", used["WSR"], used["WS60"], "measured", "measured"),
                                   ("WSz-WSR", used["WSz"], used["WSR"], "measured", "measured"),
                                   ("WSz noiseless-measured", used["WSz"], used["WSz"], "noiseless", "measured"),
                                   ("WSR noiseless-measured", used["WSR"], used["WSR"], "noiseless", "measured")]:
            for metric in ("detection_rate", "false_per_30d"):
                bt = paired(cm, "EVAL", a, b, ma, mb, metric)
                prow.append({"comparison": name, "a": f"{a}|{ma}", "b": f"{b}|{mb}", "metric": metric,
                             "median_diff": bt["median"], "ci95_low": bt["ci95"][0], "ci95_high": bt["ci95"][1],
                             "n_cells": bt["n_cells"],
                             "params_from": {d: "selected" if d in chosen.values() else "fallback (plan section 3)"
                                             for d in (a, b)}})
        pdf = pd.DataFrame(prow)
        write_csv(pdf, "paired.csv")
        by_cz = {}
        groups = [("B1", z) for z in M2.SLIP_CM["B1"]] + [("B2p_150", 150), ("B2p_300", 300)]
        for c, z in groups:
            cmf = cm[(cm["column"] == c) & (cm["z_cm"] == z)]
            for d in list(used.values()) + fam["WP"]:
                for m in (modes if not d.startswith("WP") else ("noiseless",)):
                    by_cz[f"{d}|{m}|{c}|{z}"] = M3.summary(cmf, ep, "EVAL", m, d)
        mk = M2.MAIN
        me = ep[(ep["soil"] == mk["soil"]) & (ep["column"] == mk["column"]) & (ep["z_cm"] == mk["z_cm"])
                & (ep["c_kpa"] == mk["c_kpa"]) & (ep["phi_deg"] == mk["phi_deg"]) & (ep["beta_q"] == mk["beta_q"])]
        main_rows = []
        for (site, year, tfs), g in me.groupby(["site", "year", "t_fs_utc"]):
            row = {"site": site, "year": int(year), "t_fs_utc": tfs, "t_fs_local_date": g["t_fs_local_date"].iloc[0],
                   "split": g["split"].iloc[0]}
            for d in list(used.values()) + fam["WP"]:
                n = g[(g["detector"] == d) & (g["mode"] == "noiseless")]
                m = g[(g["detector"] == d) & (g["mode"] == "measured")]
                row[f"{d}|noiseless_detected"] = bool(n["detected"].iloc[0])
                row[f"{d}|noiseless_lead_h"] = float(n["lead_h"].iloc[0])
                if len(m):
                    row[f"{d}|measured_n_detected_of_{K_NODES}"] = int(m["detected"].sum())
            main_rows.append(row)
        verdict = {
            "Q14_4a": {"verdict": q["WSz"], "selected": chosen["WSz"],
                       "eval": table[f"{chosen['WSz']}|measured"] if chosen["WSz"] else None},
            "Q14_4b": {"verdict": q["WSR"], "selected": chosen["WSR"],
                       "eval": table[f"{chosen['WSR']}|measured"] if chosen["WSR"] else None},
            "WS60_reference": {"selected": chosen["WS60"]},
            "rule": "PASS: selected, EVAL measured median detection >= 0.5 and median false <= 1.0 / 30 d; "
                    "FAIL_EVAL: selected but not both; NO_CANDIDATE: none selected on SELECT",
            "used_for_descriptive": used, "selection": cand, "table_eval": table,
            "Q14_4c": {"paired": prow, "by_column_z": by_cz, "main_config_episodes": main_rows},
            "statement": "Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật; đây không phải khuyến nghị lắp "
                         "đặt đã kiểm chứng."}
        write_text(os.path.join(OUT, P + "verdict.json"), jdump(verdict, indent=2) + "\n")
        log(f"Q14_4a {q['WSz']} ({chosen['WSz']}); Q14_4b {q['WSR']} ({chosen['WSR']}); WS60 {chosen['WS60']}")
        figure(keep, list(used.values()) + ["WP_h0"], os.path.join(OUT, P + "fig_episodes"))
    for g in gates:
        log(f"{g['gate_id']} {g['status']}: {jdump(g['observed'])[:1500]}")
    rc5, msg5 = M2.run_pytest("tests/")
    gates.append({"gate_id": "G5_PYTEST", "status": "PASS" if rc5 == 0 else "FAIL",
                  "observed": {"returncode": rc5, "summary": msg5}})
    log(f"G5 {gates[-1]['status']}: {msg5}")
    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] in ("PASS", "NOT_APPLICABLE") for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m14_4", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates,
                      "verdict": verdict and {q_: verdict[q_]["verdict"] for q_ in ("Q14_4a", "Q14_4b")}},
                     indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "matplotlib", "pyarrow", "PyYAML")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    log(f"m14_4 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t0:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(M1.LOG) + "\n")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m14_4/m14_4_report.md first")
    dst = "artifacts/results/m14_4"
    os.makedirs(dst, exist_ok=True)
    allf = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in allf if os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]  # hash only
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
