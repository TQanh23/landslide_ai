"""m12_14: per-node memory time scale T*, ERA5-Land drainage recalibrated on the same 60-day windows, Q13a and Q13b
rerun (Q14b, Q14c).

Plan: artifacts/decisions/m12_14_plan.md; deviations: artifacts/decisions/m12_14_deviations.md.
Everything except T* is imported unchanged from run_m12_13_era5_coolr (and through it m12_7/8/9/10/11): the soil
constraints (constrain, sample_params_13), hydrology-only runs (hydro13), daily_mean, api_matrix, the three-step
calibration (calibrate, run with the new per-node T* in place of m13.sim_tstar, D-list), the nodes (make_node13), the
detectors, threshold selection (select), the transfer matrix (transfer_rows, q13b), Q2' by site (compare_sites) and
the node bootstrap (boot_detection).
Provenance: GPM IMERG rain, ERA5-Land soil moisture and rain, soil properties: HISTORICAL_REMOTE_SENSING (ERA5-Land is a
reanalysis, i.e. land-surface model output); virtual nodes, events and alarms: SIMULATED_SENSOR. Noise ranges come from
the TRAIN half of Pukrongta (THIRD_PARTY_SENSOR) as in m12_7; nothing is evaluated on the Pukrongta TEST half.

Run from the repo root:
    python experiments/iot/m12/run_m12_14_tstar_fix.py --stage dev --out <scratch dir>   # dev seeds 9500+i, 2017-2018
    python experiments/iot/m12/run_m12_14_tstar_fix.py --stage official                  # official run
    python experiments/iot/m12/run_m12_14_tstar_fix.py --mirror                          # after the report: G6, mirror
Writes results/m12_14/. Experimental prototype; no operational claim. Every lead time, detection rate and false alarm
is measured on simulated scenarios only.
"""
import argparse
import contextlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_13_era5_coolr as m13  # noqa: E402  (soil constraints, CAL, nodes, warnings, transfer; unchanged)

m11, m10, m7, m8, m9 = m13.m11, m13.m10, m13.m7, m13.m8, m13.m9  # m12_11, m12_10, m12_7, m12_8, m12_9, unchanged
tb = m7.tb
OUT = "results/m12_14"
P = "m12_14_"
PLAN = "artifacts/decisions/m12_14_plan.md"
DEV = "artifacts/decisions/m12_14_deviations.md"
BASE = "ad7b80d"  # plan header
M13_SCRIPT = "experiments/iot/m12/run_m12_13_era5_coolr.py"
M13_CAL = "artifacts/results/m12_13/m12_13_calibration.json"
PROV_SIM, PROV_RS = m13.PROV_SIM, m13.PROV_RS
RS_GPM, RS_ERA = m13.RS_GPM, m13.RS_ERA
SITES, LAYERS, DEPTHS, BRANCHES = m13.SITES, m13.LAYERS, m13.DEPTHS, m13.BRANCHES
T_GRID, M_GRID, SEASON, SPIN_DAYS = m13.T_GRID, m13.M_GRID, m13.SEASON, m13.SPIN_DAYS
SHA16 = {f: h for f, h in m13.SHA16.items() if f != m13.COOLR}  # plan section 6, G1: COOLR not used
# plan section 1
MIN_DAYS, PTP_MIN = 20, 1e-6
WEAK_RHO = 0.5
# plan section 3
IDX = m13.IDX  # i = 24-39
NODE_SETS = {"CAL": [7760, 7780, 7800, 7820, 7840, 7860], "VAL": [7880, 7900, 7920, 7940, 7960, 7980],
             "TEST": [8540, 8560, 8580, 8600, 8620, 8640]}
DEV_SETS = {k: [9500] for k in NODE_SETS}
YEARS = {"CAL": list(range(2017, 2024)), "VAL": list(range(2019, 2024)), "TEST": list(range(2010, 2017))}
DEV_YEARS = {k: [2017, 2018] for k in NODE_SETS}
TRAIN_G = m13.TRAIN_G
USED_SEEDS = (set(range(3000, 3048)) | set(range(5000, 7048)) | set(range(7124, 7240)) | set(range(7324, 7440))
              | set(range(7524, 7640)) | set(range(7724, 7760)) | set(range(8024, 8248)) | set(range(8324, 8548))
              | set(range(9324, 9440)) | set(range(9000, 9048)) | set(range(9100, 9148)) | set(range(9200, 9248)))
# plan section 4
SITE_RATIO = 2.0
UNINF_DET = 0.1
DETS, TRANSFER_DETS = m13.DETS, m13.TRANSFER_DETS
K1_DET, K1_LEAD, K2_TOL, TOL = m13.K1_DET, m13.K1_LEAD, m13.K2_TOL, m13.TOL
FA_MAX, FA_TIME_MAX = m13.FA_MAX, m13.FA_TIME_MAX
LOG = []
STATS = {}  # per site and depth: dropped CAL nodes over every m evaluated


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def git_clean(path):
    return bool(m13.git("ls-files", path)) and subprocess.run(["git", "diff", "--quiet", BASE, "--", path]).returncode == 0


def jdump(x, **kw):
    return json.dumps(x, default=lambda v: v.tolist() if isinstance(v, np.ndarray) else float(v), **kw)


@contextlib.contextmanager
def patched(mod, name, fn):
    """Replace mod.name by fn for the duration of the block (m13.calibrate looks up sim_tstar at call time)."""
    old = getattr(mod, name)
    setattr(mod, name, fn)
    try:
        yield
    finally:
        setattr(mod, name, old)


# ----------------------------------------------------------------------------- T* per node (plan section 1)
def node_rho(A, y):
    """Step 3: a node is used when it has >= 20 valid days and ptp(y) > 1e-6; its rho(T) (m13.rho_curve), else None."""
    if len(y) < MIN_DAYS or np.ptp(y) <= PTP_MIN:
        return None
    return m13.rho_curve(A, y)


def median_tstar(curves):
    """Step 4: median rho(T) over the used nodes (NaN rho of a constant API ignored, D-list); T* = first T reaching the
    largest median; rho* = that median."""
    C = np.vstack(curves)
    med = np.nanmedian(C, axis=0)
    k = int(np.nanargmax(med))
    return float(T_GRID[k]), float(med[k]), med, int(np.isnan(C).sum())


def per_node(items):
    """items: (seed, A, y) per node and depth -> T*, rho*, median curve, used nodes, dropped seeds."""
    used, dropped = [], []
    for seed, A, y in items:
        rho = node_rho(A, y)
        if rho is None:
            dropped.append(int(seed))
        else:
            used.append((int(seed), rho, len(y)))
    assert used, "no CAL node left after the 20-day / ptp rule"
    T, r, med, n_nan = median_tstar([x for _, x, _ in used])
    return {"T_star": T, "rho_max": r, "rho": med, "n_days": int(sum(n for _, _, n in used)), "n_nodes_used": len(used),
            "n_nodes_dropped": len(dropped), "dropped_seeds": dropped, "n_nan_rho": n_nan,
            "nodes": [(s, x) for s, x, _ in used]}


def sim_tstar14(specs, nr, m):
    """Plan section 1: T*_sim at 20 and 60 cm with C-SOIL and m = (m_drain, m_deep). Per CAL node: true theta daily mean
    (144 bins, complete days before t_f; m13.hydro13, m13.daily_mean) against the API of the GPM rain spun up 30 days
    before the window; median over nodes. Same keys as m13.sim_tstar, so m13.calibrate uses it unchanged."""
    items = {d: [] for d in LAYERS}
    for sp in specs:
        _, theta, _ = m13.hydro13(sp["i"], sp["seed_base"], nr, sp["rain"], True, m, "CAL")
        dm = m13.daily_mean(theta)
        n = len(dm)
        mon = sp["dates"][:n].month
        ok = (mon >= SEASON[0]) & (mon <= SEASON[1])
        assert ok.all()  # every window lies in 1 May - 30 Sep
        A = sp["api"][:, :n][:, ok]
        for d, (_, j) in LAYERS.items():
            items[d].append((sp["seed"], A, dm[ok, j]))
    out = {d: per_node(items[d]) for d in LAYERS}
    site = specs[0]["site"]
    for d in LAYERS:
        st = STATS.setdefault(site, {}).setdefault(d, {"n_evaluations": 0, "n_with_dropped": 0, "max_dropped": 0,
                                                       "n_nan_rho": 0})
        st["n_evaluations"] += 1
        st["n_with_dropped"] += out[d]["n_nodes_dropped"] > 0
        st["max_dropped"] = max(st["max_dropped"], out[d]["n_nodes_dropped"])
        st["n_nan_rho"] += out[d]["n_nan_rho"]
    return out


def era_window_tstar(specs, era):
    """Plan section 1: ERA5 target on the same 60-day window of every CAL node: ERA5 soil moisture (7-28 cm for 20 cm,
    28-100 cm for 60 cm) against the API of the ERA5 rain spun up 30 days before the window; median over nodes."""
    items = {d: [] for d in LAYERS}
    for sp in specs:
        df = era[sp["site"]]
        start = sp["dates"][0]
        rain = df["precipitation_sum_mm"].loc[start - pd.Timedelta(days=SPIN_DAYS):sp["dates"][-1]]
        assert len(rain) == SPIN_DAYS + m10.N_DAYS and not rain.isna().any()
        A = m13.api_matrix(rain.to_numpy())[:, SPIN_DAYS:]
        mon = sp["dates"].month
        assert ((mon >= SEASON[0]) & (mon <= SEASON[1])).all()
        for d, (col, _) in LAYERS.items():
            y = df[col].reindex(sp["dates"])
            assert not y.isna().any()
            items[d].append((sp["seed"], A, y.to_numpy()))
    return {d: per_node(items[d]) for d in LAYERS}


# ----------------------------------------------------------------------------- Q14a (plan sections 1, 4)
def t_index(T):
    return int(np.argmin(np.abs(np.log(T_GRID) - np.log(T))))


def cal_flags(res):
    """CAL_LIMIT (m13.calibrate, unchanged: objective > ln 1.5 or m at the grid edge), WEAK (rho*_sim < 0.5), EDGE_T
    (T*_sim first or last T); per depth: 20 cm with m_drain, 60 cm with m_deep. Verdict by the number of flagged depths."""
    flags = {}
    for d, name in (("20", "m_drain"), ("60", "m_deep")):
        f = []
        if any(x.startswith(name + ":") for x in res["CAL_LIMIT"]):
            f.append("CAL_LIMIT")
        if res["rho_sim_final"][d] < WEAK_RHO:
            f.append("WEAK")
        if t_index(res["T_star_sim_final"][d]) in (0, len(T_GRID) - 1):
            f.append("EDGE_T")
        flags[d] = f
    n = sum(bool(v) for v in flags.values())
    return flags, ("CALIBRATED", "PARTIAL", "FAILED")[n]


def q14a(cal):
    """SITES_DIFFER if max m_deep / min m_deep >= 2 over the sites that are not FAILED, else SITES_SIMILAR; Q14c is
    NOT_INFORMATIVE with fewer than 2 such sites."""
    ok = [s for s in SITES if cal[s]["Q14a_verdict"] != "FAILED"]
    md = [cal[s]["m_deep"] for s in ok]
    ratio = max(md) / min(md) if len(md) >= 2 else None
    sites = "SITES_DIFFER" if ratio is not None and ratio >= SITE_RATIO - TOL else "SITES_SIMILAR"
    return {"role": "verdict", "per_site": {s: {"verdict": cal[s]["Q14a_verdict"], "flags": cal[s]["flags"],
                                               "m_drain": cal[s]["m_drain"], "m_deep": cal[s]["m_deep"]} for s in SITES},
            "sites_not_failed": ok, "m_deep_ratio_not_failed": ratio, "sites": sites,
            "q14c_informative": len(ok) >= 2}


# ----------------------------------------------------------------------------- nodes (plan section 3)
def make_node14(br, i, sb, nr, win, gpm, M):
    """m13.make_node13 (unchanged; asserts CAL done) renamed V14{branch}_{seed}."""
    nd = m13.make_node13(br, i, sb, nr, win, gpm, M)
    name = f"V14{br}_{sb + i}"
    nd["params"]["node_id"] = name
    nd["node"] = name
    return nd


# ----------------------------------------------------------------------------- Q14c (plan section 4)
def q14c(tm, qa):
    """m13.q13b (TRANSFERS / NOT_TRANSFER, descriptive when a diagonal CI is wider than 0.3), then: UNINFORMATIVE when
    detection <= 0.1 in every diagonal cell; soil difference is the cause only when P TRANSFERS, C NOT_TRANSFER and
    Q14a SITES_DIFFER; NOT_INFORMATIVE (branch C) with fewer than 2 sites not FAILED."""
    base = m13.q13b(tm)
    out = {}
    for det in TRANSFER_DETS:
        v = {}
        for br in ("P", "C"):
            b = base[f"Q13b:{br}:{det}"]
            g = tm[(tm["branch"] == br) & (tm["detector"] == det) & tm["diagonal"]]
            diag = {r["site_test"]: r["detection_rate"] for r in g.to_dict("records")}
            uninf = all(np.isfinite(x) and x <= UNINF_DET + TOL for x in diag.values())
            v[br] = "UNINFORMATIVE" if uninf else b["verdict"]
            out[f"Q14c:{br}:{det}"] = {**{k: x for k, x in b.items() if k not in ("verdict", "_meta")},
                                       "verdict_m12_13_rule": b["verdict"], "diagonal_detection": diag,
                                       "uninformative": bool(uninf), "verdict": v[br], "_meta": (br, det)}
        c = out[f"Q14c:C:{det}"]
        c["soil_difference_is_cause"] = bool(v["P"] == "TRANSFERS" and v["C"] == "NOT_TRANSFER"
                                             and qa["sites"] == "SITES_DIFFER")
        if not qa["q14c_informative"]:
            c["verdict_computed"], c["verdict"] = c["verdict"], "NOT_INFORMATIVE"
    return out


# ----------------------------------------------------------------------------- checks
def logic_checks():
    """Node rule (20 days, ptp), first argmax of the median, m13.calibrate with a patched sim_tstar (three steps,
    restored afterwards), flags and verdicts, the m_deep ratio rule, UNINFORMATIVE."""
    rng = np.random.default_rng(0)
    A = m13.api_matrix(rng.gamma(0.5, 10, 30))
    assert node_rho(A[:, :19], rng.normal(size=19)) is None
    assert node_rho(A[:, :25], np.full(25, 3.0)) is None
    assert node_rho(A[:, :20], rng.normal(size=20)) is not None
    c = np.zeros(len(T_GRID))
    c[[5, 9]] = 0.7
    T, r, _, _ = median_tstar([c, c, np.zeros(len(T_GRID))])
    assert T == T_GRID[5] and r == 0.7
    a_t, b_t, calls = 13, 5, []

    def fake(specs, nr, m):
        calls.append(m)
        return {"20": {"T_star": 2.0 * m[0], "rho_max": 0.9, "rho": c, "n_days": 1},
                "60": {"T_star": 4.0 * m[1] * (1 + 0.01 * (m[0] != M_GRID[a_t])), "rho_max": 0.4, "rho": c, "n_days": 1}}

    orig = m13.sim_tstar
    with patched(m13, "sim_tstar", fake):
        res, _ = m13.calibrate("X", [], None, {"20": 2.0 * M_GRID[a_t], "60": 4.0 * M_GRID[b_t]})
    assert m13.sim_tstar is orig and calls
    assert res["m_drain"] == M_GRID[a_t] and res["m_deep"] == M_GRID[b_t] and res["CAL_LIMIT"] == []
    assert calls[0] == (M_GRID[0], M_GRID[m13.M_ONE])  # step 1: m_deep = 1
    fl, v = cal_flags(res)
    assert fl == {"20": [], "60": ["WEAK"]} and v == "PARTIAL"
    fl, v = cal_flags({**res, "CAL_LIMIT": ["m_drain:grid_edge"], "T_star_sim_final": {"20": 1.0, "60": float(T_GRID[-1])}})
    assert fl == {"20": ["CAL_LIMIT"], "60": ["WEAK", "EDGE_T"]} and v == "FAILED"
    cal = {s: {"Q14a_verdict": "PARTIAL", "flags": {}, "m_drain": 1.0, "m_deep": md}
           for s, md in zip(SITES, (1.0, float(M_GRID[13]), 0.5))}
    assert q14a(cal)["sites"] == "SITES_DIFFER"  # 1.995 / 0.5 >= 2
    cal[SITES[2]]["Q14a_verdict"] = "FAILED"
    assert q14a(cal)["sites"] == "SITES_SIMILAR" and q14a(cal)["q14c_informative"]  # 10^0.3 = 1.995 < 2
    cal[SITES[1]]["m_deep"] = float(M_GRID[14])
    assert q14a(cal)["sites"] == "SITES_DIFFER"  # 10^0.4 = 2.51
    cal[SITES[1]]["Q14a_verdict"] = "FAILED"
    assert q14a(cal)["sites"] == "SITES_SIMILAR" and not q14a(cal)["q14c_informative"]
    rows = [{"branch": br, "detector": det, "site_val": A_, "site_test": B, "diagonal": A_ == B,
             "detection_rate": 0.2 if (br, det) == ("C", "W1") and A_ != B else {"W1": 0.5, "A1": 0.05, "W3": 0.9}[det],
             "ci95_lo": 0.0, "ci95_hi": 0.1, "fa_per_30d": 0.0}
            for br in ("P", "C") for det in TRANSFER_DETS for A_ in SITES for B in SITES]
    out = q14c(pd.DataFrame(rows), {"sites": "SITES_DIFFER", "q14c_informative": True})
    assert out["Q14c:C:A1"]["verdict"] == "UNINFORMATIVE" and out["Q14c:P:W1"]["verdict"] == "TRANSFERS"
    assert out["Q14c:C:W1"]["verdict"] == "NOT_TRANSFER" and out["Q14c:C:W1"]["soil_difference_is_cause"]
    assert out["Q14c:C:W3"]["verdict"] == "TRANSFERS" and not out["Q14c:C:W3"]["soil_difference_is_cause"]
    out = q14c(pd.DataFrame(rows), {"sites": "SITES_SIMILAR", "q14c_informative": False})
    assert out["Q14c:C:W1"]["verdict"] == "NOT_INFORMATIVE" and not out["Q14c:C:W1"]["soil_difference_is_cause"]
    return {"node_rule": "ok", "median_first_argmax": "ok", "calibrate_patched_and_restored": "ok", "flags": "ok",
            "m_deep_ratio": "ok", "uninformative": "ok"}


def g2a(nr, gpm_cal):
    """G2(a): m13.sim_tstar (original) on the m12_13 CAL nodes with the final m12_13 m gives T_star_sim_final and
    rho_sim_final of m12_13_calibration.json exactly."""
    with open(M13_CAL, encoding="utf-8") as f:
        ref = json.load(f)["sites"]
    wcal = m13.windows13({"CAL": m13.NODE_SETS["CAL"]}, m13.YEARS)
    obs, ok = {}, True
    for s in SITES:
        specs = m13.cal_specs(wcal[wcal["site"] == s], gpm_cal)
        assert sorted(int(sp["seed"]) for sp in specs) == ref[s]["seeds"]
        r = m13.sim_tstar(specs, nr, (ref[s]["m_drain"], ref[s]["m_deep"]))
        got_T = {d: r[d]["T_star"] for d in LAYERS}
        got_r = {d: r[d]["rho_max"] for d in LAYERS}
        eq = got_T == ref[s]["T_star_sim_final"] and got_r == ref[s]["rho_sim_final"]
        obs[s] = {"m": [ref[s]["m_drain"], ref[s]["m_deep"]], "T_star_sim": got_T, "rho_sim": got_r,
                  "T_star_sim_m12_13": ref[s]["T_star_sim_final"], "rho_sim_m12_13": ref[s]["rho_sim_final"],
                  "max_abs_rho_diff": max(abs(got_r[d] - ref[s]["rho_sim_final"][d]) for d in LAYERS), "equal": eq}
        ok &= eq
    return obs, bool(ok)


# ----------------------------------------------------------------------------- figure
def figures(tera_full, CAL):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "axes.labelsize": 7,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "pdf.fonttype": 42})
    W = 3.45
    fig, axes = plt.subplots(2, 3, figsize=(2 * W, 3.3), sharex=True, sharey="row")
    for c, s in enumerate(SITES):
        for r, d in enumerate(LAYERS):
            ax = axes[r, c]
            x = tera_full[("ERA5", s, d)]
            ax.plot(T_GRID, x["rho"], color="0.6", ls="--", lw=0.8, label="ERA5-Land, toàn chuỗi (báo cạnh)")
            for key_, col, lab in (("era_window", "k", "ERA5-Land, cửa sổ (mục tiêu)"),
                                   ("final", "#55A868", "mô phỏng, m chọn"), ("m1", "#DD8452", "mô phỏng, m = 1")):
                rho = CAL[s]["curves"][key_][d]
                ax.plot(T_GRID, rho, color=col, lw=0.9, label=lab)
                ax.axvline(T_GRID[int(np.nanargmax(rho))], color=col, lw=0.6, ls=":")
            ax.set_xscale("log")
            if r == 0:
                ax.set_title(f"{s}: {CAL[s]['Q14a_verdict']}\n(m_drain {CAL[s]['m_drain']:.2f}, "
                             f"m_deep {CAL[s]['m_deep']:.2f})".replace(".", ","))
            if c == 0:
                ax.set_ylabel(f"ρ trung vị, {d} cm\n(ERA5 {'7–28' if d == '20' else '28–100'} cm)")
            if r == 1:
                ax.set_xlabel("T (ngày)")
    h, lab = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, lab, frameon=False, loc="lower center", ncol=4)
    fig.tight_layout(pad=0.5, rect=(0, 0.06, 1, 1))
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(OUT, f"{P}fig_tstar.{ext}"), dpi=200)
    plt.close(fig)


# ----------------------------------------------------------------------------- main
def main(stage, out=None):
    global OUT
    if out:
        OUT = out  # dev only
    os.makedirs(OUT, exist_ok=True)
    t_start = time.time()
    gates = []
    plan_commit = m13.git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = m13.git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m12_14 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}")
    m7.forecast_eval = m8.forbidden  # G4: no evaluation on the Pukrongta TEST half
    m7.sample_params = m13.sample_params_13  # soil constraints (m12_13 plan section 2); off outside a soil context
    dev = stage == "dev"
    sets = DEV_SETS if dev else NODE_SETS
    years = DEV_YEARS if dev else YEARS

    # ---- G5 (assert, before anything is generated)
    new_seeds = {k: sorted({sb + i for sb in v for i in range(*IDX)}) for k, v in NODE_SETS.items()}
    allnew = [x for v in new_seeds.values() for x in v]
    dev_seeds = sorted({sb + i for v in DEV_SETS.values() for sb in v for i in range(*IDX)})
    m13_seeds = {sb + i for k, v in m13.NODE_SETS.items() for sb in v for i in range(*IDX)} | m13.USED_SEEDS
    assert m13_seeds <= USED_SEEDS, "G5: a seed used by m12_13 is missing from USED_SEEDS"
    assert not set(allnew) & USED_SEEDS and len(allnew) == len(set(allnew)), "G5: official seeds overlap used seeds"
    assert not set(dev_seeds) & (USED_SEEDS | set(allnew)), "G5: dev seeds overlap"
    assert [min(new_seeds[k]) for k in NODE_SETS] == [7784, 7904, 8564] and \
        [max(new_seeds[k]) for k in NODE_SETS] == [7899, 8019, 8679]
    g5_obs = {k: [min(v), max(v), len(v)] for k, v in new_seeds.items()} | {
        "dev": [min(dev_seeds), max(dev_seeds), len(dev_seeds)], "disjoint_from_used_incl_trial_9324_9439": True,
        "m12_13_seeds_in_used": True}
    gates.append({"gate_id": "G5_SEEDS", "status": "PASS", "observed": g5_obs})
    checks = {**m13.logic_checks(), **logic_checks()}
    log(f"logic checks: {checks}")

    # ---- G1 (inputs used before CAL; GPM 2010-2016 is parsed after CAL done, G4)
    sha = {f: m13.sha_lf(f)[:16] for f in SHA16}
    sha_ok = all(sha[f] == h for f, h in SHA16.items())
    clean = {f: git_clean(f) for f in list(SHA16) + [M13_SCRIPT, M13_CAL]}
    era, era_obs, era_ok = m13.load_era5()
    ratios = m13.soil_ratio_rows()
    rr = [r["ratio_fc_s"] for r in ratios]
    ratio_ok = abs(min(rr) - m13.RATIO[0]) <= m13.RATIO_TOL and abs(max(rr) - m13.RATIO[1]) <= m13.RATIO_TOL
    gpm, gpm_obs, gpm_ok = m10.load_gpm()
    pts = m13.gpm_points()
    pts_ok = all(abs(pts[s][0] - era_obs[s]["lat"]) < 1e-9 and abs(pts[s][1] - era_obs[s]["lon"]) < 1e-9 for s in SITES)
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    puk_ok = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)  # TRAIN half only (m12_7 D6)
    del real
    with open(m10.M7_SIM_CHECK, encoding="utf-8") as f:
        nr_ok = json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"]
    g1a = {"sha256_lf_16": sha, "sha256_ok": sha_ok, "git_tracked_unchanged_since_base": clean, "era5": era_obs,
           "era5_ok": era_ok, "soil_ratio_rows": ratios, "ratio_range": [min(rr), max(rr)], "ratio_range_ok": ratio_ok,
           "gpm_2017_2023": gpm_obs, "gpm_2017_2023_ok": gpm_ok, "era5_points_equal_gpm": pts_ok,
           "pukrongta_sha256_ok": puk_ok, "noise_ranges_equal_m12_7": nr_ok}
    g1a_ok = sha_ok and all(clean.values()) and era_ok and ratio_ok and gpm_ok and pts_ok and puk_ok and nr_ok
    log(f"G1 (before CAL): {'ok' if g1a_ok else 'FAIL'}; ratio range {min(rr):.4f}-{max(rr):.4f}; sha {sha_ok}; "
        f"git clean {all(clean.values())}; era5 {era_ok}; gpm 2017-2023 {gpm_ok}")
    if not g1a_ok:
        raise SystemExit(f"G1 FAIL: {json.dumps(g1a, default=str)}")
    gpm_cal = {s: g.loc[:"2023-12-31"] for s, g in gpm.items()}
    assert all(g.index.min() >= pd.Timestamp("2017-01-01") for g in gpm_cal.values())

    # ---- G2(a): m12_13 sim_tstar reproduces m12_13_calibration.json; stop on a mismatch
    n0 = m13.STATE["hydro_runs"].get("CAL", 0)
    g2a_obs, g2a_ok = g2a(nr, gpm_cal)
    n_g2a = m13.STATE["hydro_runs"].get("CAL", 0) - n0
    log(f"G2a {'PASS' if g2a_ok else 'FAIL'}: {jdump({s: [v['T_star_sim'], v['equal']] for s, v in g2a_obs.items()})}")
    if not g2a_ok:
        write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
        raise SystemExit(f"G2a FAIL: stop (plan section 6): {jdump(g2a_obs)}")

    # ---- T*_ERA full series (side report), ERA5 window target and CAL (2017-2023 only, hydrology only)
    tera_full, trows = m13.era_tstar(era, gpm)
    trows = [{**r, "curve": "full_series", "node_seed": -1} for r in trows]
    t0 = time.time()
    wcal = m13.windows13({"CAL": sets["CAL"]}, years)
    CAL, M = {}, {}
    for s in SITES:
        specs = m13.cal_specs(wcal[wcal["site"] == s], gpm_cal)
        ew = era_window_tstar(specs, era)
        tera = {d: ew[d]["T_star"] for d in LAYERS}
        with patched(m13, "sim_tstar", sim_tstar14):
            res, rows = m13.calibrate(s, specs, nr, tera)
        trows += [{**r, "curve": "median", "node_seed": -1} for r in rows]
        curves = {"final": sim_tstar14(specs, nr, (res["m_drain"], res["m_deep"])), "m1": sim_tstar14(specs, nr, (1.0, 1.0)),
                  "era_window": ew}
        for key_, cv in curves.items():
            src, rs = ("ERA5_WINDOW", RS_ERA) if key_ == "era_window" else ("SIM", RS_GPM)
            md, mp = (np.nan, np.nan) if key_ == "era_window" else ((res["m_drain"], res["m_deep"]) if key_ == "final"
                                                                    else (1.0, 1.0))
            for d in LAYERS:
                lines = [(-1, "median", cv[d]["rho"])] if key_ == "era_window" else []
                lines += [(sd, "node", x) for sd, x in cv[d]["nodes"]]
                for sd, cname, rho in lines:
                    k = int(np.nanargmax(rho))
                    trows += [{"source": src, "site": s, "depth_cm": int(d), "step": key_, "m_drain": md, "m_deep": mp,
                               "T": float(T), "rho": float(x), "is_T_star": j == k,
                               "provenance": PROV_RS if key_ == "era_window" else PROV_SIM, "rain_source": rs,
                               "curve": cname, "node_seed": sd} for j, (T, x) in enumerate(zip(T_GRID, rho))]
        flags, verdict = cal_flags(res)
        CAL[s] = {**res, "T_star_era_window": tera, "rho_era_window": {d: ew[d]["rho_max"] for d in LAYERS},
                  "T_star_era_full_series": {d: tera_full[("ERA5", s, d)]["T_star"] for d in LAYERS},
                  "rho_era_full_series": {d: tera_full[("ERA5", s, d)]["rho_max"] for d in LAYERS},
                  "era_window_nodes": {d: {k: ew[d][k] for k in ("n_nodes_used", "n_nodes_dropped", "dropped_seeds",
                                                                 "n_nan_rho")} for d in LAYERS},
                  "sim_nodes_final": {d: {k: curves["final"][d][k] for k in ("n_nodes_used", "n_nodes_dropped",
                                                                             "dropped_seeds", "n_nan_rho")} for d in LAYERS},
                  "sim_nodes_m1": {d: {k: curves["m1"][d][k] for k in ("n_nodes_used", "n_nodes_dropped")} for d in LAYERS},
                  "sim_dropped_over_all_m": STATS[s], "flags": flags, "Q14a_verdict": verdict, "n_cal_nodes": len(specs),
                  "seeds": sorted(int(x) for x in wcal.loc[wcal["site"] == s, "seed"]),
                  "years": sorted(int(x) for x in wcal.loc[wcal["site"] == s, "year"].unique()),
                  "curves": {k: {d: v[d]["rho"] for d in LAYERS} for k, v in curves.items()}}
        M[s] = {"m_drain": res["m_drain"], "m_deep": res["m_deep"], "T_star_era": tera}
        log(f"CAL {s}: m_drain {res['m_drain']:.4g}, m_deep {res['m_deep']:.4g}; T*_sim {res['T_star_sim_final']} "
            f"rho* {jdump(res['rho_sim_final'])} vs T*_ERA,window {tera} rho* {jdump(CAL[s]['rho_era_window'])}; "
            f"flags {flags}; {verdict}; dropped (final, ERA) "
            f"{jdump({d: [curves['final'][d]['n_nodes_dropped'], ew[d]['n_nodes_dropped']] for d in LAYERS})}")
    QA = q14a(CAL)
    cal_json = {"stage": stage, "rule": "plan section 1 (T* per node: Spearman rho(T) within each CAL node, nodes with "
                                        "< 20 valid days or ptp <= 1e-6 dropped, median over nodes, first T at the "
                                        "largest median) and m12_13 plan section 2 (three steps, objective |ln T*_sim - "
                                        "ln T*_ERA,window|, ties: m closer to 1, then smaller m)",
                "m_grid": M_GRID, "t_grid": T_GRID, "season_months": SEASON, "spin_up_days": SPIN_DAYS,
                "min_valid_days": MIN_DAYS, "ptp_min": PTP_MIN, "weak_rho": WEAK_RHO, "soil_ratio_range": m13.RATIO,
                "T_star_era_window": {s: CAL[s]["T_star_era_window"] for s in SITES},
                "T_star_era_full_series_side_report": {s: CAL[s]["T_star_era_full_series"] for s in SITES},
                "T_star_era_full_series_gpm_rain_sensitivity":
                    {s: {d: tera_full[("ERA5_sm_GPM_rain", s, d)]["T_star"] for d in LAYERS} for s in SITES},
                "Q14a": QA, "sites": {s: {k: v for k, v in c.items() if k != "curves"} for s, c in CAL.items()},
                "G2a_m12_13_reproduction": g2a_obs, "provenance": [PROV_RS, PROV_SIM], "rain_source": [RS_ERA, RS_GPM]}
    cal_path = os.path.join(OUT, P + "calibration.json")
    write_text(cal_path, jdump(cal_json, indent=2) + "\n")
    write_csv(pd.DataFrame(trows).drop_duplicates(), "tstar.csv")  # m13.calibrate logs step "m1" once per depth
    with open(cal_path, encoding="utf-8") as f:
        cal_written = json.load(f)["Q14a"]["sites"] == QA["sites"]
    m13.STATE["cal_done"] = True
    log(f"CAL done in {time.time() - t0:.0f} s: Q14a {jdump({s: [M[s]['m_drain'], M[s]['m_deep'], CAL[s]['flags'], CAL[s]['Q14a_verdict']] for s in SITES})}; "
        f"{QA['sites']} (m_deep ratio {QA['m_deep_ratio_not_failed']}); Q14c informative {QA['q14c_informative']}")

    # ---- G1 (after CAL): GPM 2010-2016
    gnew, new_obs, new_ok = m11.load_gpm_new()
    gpm = {s: pd.concat([gnew[s], gpm[s]]).sort_index() for s in SITES}
    assert all(g.index.is_unique for g in gpm.values())
    log(f"GPM 2010-2016 read: ok {new_ok}")
    g1 = g1a_ok and new_ok
    gates.append({"gate_id": "G1_DATA", "status": "PASS" if g1 else "FAIL",
                  "observed": {**g1a, "gpm_2010_2016": new_obs, "gpm_2010_2016_ok": new_ok}})
    if not g1:
        raise SystemExit("G1 FAIL")

    # ---- nodes: TRAIN-G (P, C), VAL and TEST (P, C1, C)
    t0 = time.time()
    wtg = m11.rain_windows(TRAIN_G, m11.YEARS, m11.PREFIX)
    wvt = m13.windows13({"VAL": sets["VAL"], "TEST": sets["TEST"]}, years)
    NODES = {br: {"TRAIN_G": [], "VAL": [], "TEST": []} for br in BRANCHES}
    for br in ("P", "C"):
        for w in wtg.to_dict("records"):
            NODES[br]["TRAIN_G"].append(make_node14(br, w["seed"] - 3000, 3000, nr, w, gpm, M))
    for br in BRANCHES:
        for w in wvt.to_dict("records"):
            NODES[br][w["set"]].append(make_node14(br, w["i"], w["seed_base"], nr, w, gpm, M))
    ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"])
          for br in BRANCHES for st in ("VAL", "TEST") for s in NODES[br][st]}
    counts = {br: {f"{st}:{site}": {"nodes": len(ns), "failed": int(sum(s["failed"] for s in ns)),
                                    "events": sum(1 for s in ns for e in ev[s["node"]] if not e[2]),
                                    "excluded": sum(1 for s in ns for e in ev[s["node"]] if e[2])}
                   for st in ("VAL", "TEST") for site in SITES
                   for ns in [[s for s in NODES[br][st] if s["site"] == site]]} for br in BRANCHES}
    log(f"generated {sum(len(v) for b in NODES.values() for v in b.values())} nodes in {time.time() - t0:.0f} s; "
        f"events (true theta60, before any warning evaluation): {json.dumps(counts)}")

    # ---- forecasters (TRAIN-M, TRAIN-G only)
    train_m = [m8.make_node(i, 3000, nr) for i in range(24)]
    models, n_pairs = {}, {}
    for br in ("P", "C"):
        models[br], n_pairs[br] = m11.fit_all(train_m, NODES[br]["TRAIN_G"])
    fit_ok = all(s["seed_base"] == 3000 and s["i"] < 24 for br in ("P", "C") for s in train_m + NODES[br]["TRAIN_G"])
    log(f"models fitted (G4 checkpoint): pairs {json.dumps(n_pairs)}; H = (G, HGB) per branch")

    # ---- G2 (b), (c)
    off_same, sensor_same, hydro_same = True, True, True
    for w in wvt.to_dict("records"):
        p_ = next(s for s in NODES["P"][w["set"]] if s["seed"] == w["seed"])
        with m13.soil_ctx(w["seed"], False, None):  # branch C code path (constrain) with both constraints off
            off = m11.make_node_11(w["i"], w["seed_base"], nr, w, gpm)
        off_same &= m7.same_sim(off, p_) and {**off["params"], "node_id": p_["params"]["node_id"]} == p_["params"]
        for br in ("C1", "C"):
            c_ = next(s for s in NODES[br][w["set"]] if s["seed"] == w["seed"])
            sensor_same &= m13.sensor_layer_same(p_, c_)
            soil, m = m13.branch_cfg(br, w["site"], M)
            _, th, t_f = m13.hydro13(w["i"], w["seed_base"], nr, c_["rain_input"], soil, m, "G2")
            hydro_same &= np.array_equal(th, c_["theta"]) and (t_f is not None) == c_["failed"]
    g2_obs = {"a_m12_13_sim_tstar_reproduction": g2a_obs, "a_hydrology_runs": n_g2a,
              "b_branch_C_path_constraints_off_equals_P": bool(off_same),
              "c_sensor_draws_equal_across_branches": bool(sensor_same),
              "hydrology_only_equals_full_node": bool(hydro_same), "train_m_n_pairs": n_pairs["P"]["M"],
              "train_g_n_pairs_P": n_pairs["P"]["G"], "train_g_n_pairs_C": n_pairs["C"]["G"]}
    g2 = (g2a_ok and off_same and sensor_same and hydro_same and n_pairs["P"]["M"] == m8.M7_S1_PAIRS_6H
          and n_pairs["P"]["G"] == 33937)
    gates.append({"gate_id": "G2_REPRODUCE", "status": "PASS" if g2 else "FAIL", "observed": g2_obs})
    log(f"G2 {'PASS' if g2 else 'FAIL'}: {jdump({k: v for k, v in g2_obs.items() if k != 'a_m12_13_sim_tstar_reproduction'})}")
    if not g2:
        write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
        raise SystemExit("G2 FAIL: stop")

    # ---- scores and thresholds on VAL (written before TEST)
    model = {"P": models["P"][("G", "HGB")], "C1": models["P"][("G", "HGB")], "C": models["C"][("G", "HGB")]}
    sc = {}
    for br in BRANCHES:
        for s in NODES[br]["VAL"]:
            sc[s["node"]] = m13.scores13(s, model[br])
    thr_pool, thr_site, sweep = {}, {}, []
    for br in BRANCHES:
        thr_pool[br] = {}
        for det in DETS[br]:
            thr_pool[br][det], sw = m13.select(NODES[br]["VAL"], sc, ev, det, {"branch": br, "threshold_from": "VAL_ALL"})
            sweep += sw
    TM_THR = {}
    for br in ("P", "C"):
        sel = {}
        for A in SITES:
            va = [s for s in NODES[br]["VAL"] if s["site"] == A]
            for det in TRANSFER_DETS:
                sel[(A, det)], sw_ = m13.select(va, sc, ev, det, {"branch": br, "threshold_from": f"VAL_{A}"})
                sweep += sw_
        TM_THR[br] = sel
        thr_site[br] = {A: {det: sel[(A, det)] for det in TRANSFER_DETS} for A in SITES}
    write_csv(pd.DataFrame(sweep).assign(provenance=PROV_SIM, rain_source=RS_GPM), "threshold_sweep_val.csv")
    write_text(os.path.join(OUT, P + "thresholds.json"),
               json.dumps({"selected_on": "VAL virtual nodes (pooled, and per site for Q14c)", "val_years": years["VAL"],
                           "rule": "m12_8 plan section 5 (m8.pick unchanged); A1 grid 0-100 (m12_9)",
                           "fa_max_per_30d": FA_MAX, "fa_time_max": FA_TIME_MAX, "provenance": PROV_SIM,
                           "rain_source": RS_GPM, "pooled": thr_pool, "per_site": thr_site}, indent=2, default=float) + "\n")
    log(f"thresholds written (G4 checkpoint): pooled "
        f"{json.dumps({br: {d: [v['threshold'], v['no_feasible']] for d, v in x.items()} for br, x in thr_pool.items()})}; "
        f"per site {json.dumps({br: {A: {d: v['threshold'] for d, v in x.items()} for A, x in y.items()} for br, y in thr_site.items()})}")

    # ---- TEST
    log("TEST warning evaluation starts")
    for br in BRANCHES:
        for s in NODES[br]["TEST"]:
            sc[s["node"]] = m13.scores13(s, model[br])
    ev_by, agg, ev_rows, node_rows = {}, {}, [], []
    for br in BRANCHES:
        test = NODES[br]["TEST"]
        for det in DETS[br]:
            t = thr_pool[br][det]["threshold"]
            for scope in ["ALL"] + SITES:
                ns = test if scope == "ALL" else [s for s in test if s["site"] == scope]
                er, nrows, ag = m13.run_det(ns, sc, ev, det, t)
                ev_by[(br, scope, det)], agg[(br, scope, det)] = er, ag
                if scope == "ALL":
                    site_of = {s["node"]: s["site"] for s in ns}
                    if det != "W3":
                        ev_rows += [{**r, "site": site_of[r["node_id"]], "branch": br, "detector": det, "threshold": t}
                                    for r in er]
                    node_rows += [{**r, "site": site_of[r["node_id"]], "branch": br, "detector": det, "threshold": t,
                                   "target": "failure_m12_7" if det == "W3" else "danger_state"} for r in nrows]
    q2p = {}
    for br in ("P", "C"):
        q2p[br] = m13.compare_sites({(g, d): ev_by[(br, g, d)] for g in SITES for d in ("W1", "W2_G_HGB")},
                                    {(g, d): agg[(br, g, d)] for g in SITES for d in ("W1", "W2_G_HGB")},
                                    "W2_G_HGB", "W1", SITES)
    rules = {"Q14a": {**QA, "verdict": {s: v["verdict"] for s, v in QA["per_site"].items()} | {"sites": QA["sites"]},
                      "_meta": ("C", "T_star")}}
    k1 = {br: {"detection_rate": agg[(br, "ALL", "W3")]["detection_rate"],
               "lead_h_median": agg[(br, "ALL", "W3")]["lead_h_median"], "n_failed": agg[(br, "ALL", "W3")]["n_failed"]}
          for br in BRANCHES}
    for br in BRANCHES:
        k1[br]["holds"] = bool(k1[br]["detection_rate"] >= K1_DET - TOL and k1[br]["lead_h_median"] >= K1_LEAD)
    k2 = {br: agg[(br, "ALL", "W1")]["detection_rate"] - agg[("P", "ALL", "W1")]["detection_rate"] for br in ("C1", "C")}
    held = {"K1_tilt": k1["C"]["holds"], "K2_W1": abs(k2["C"]) <= K2_TOL + TOL,
            "K3_forecast": q2p["P"]["verdict"] == q2p["C"]["verdict"]}
    n_held = sum(held.values())
    rules["Q14b"] = {"role": "verdict", "verdict": "UNCHANGED" if n_held == 3 else ("CHANGED" if n_held == 0 else "PARTLY_CHANGED"),
                     "held": held, "changed": [k for k, v in held.items() if not v], "K1": k1,
                     "K2_detection_diff_vs_P": k2, "K3_q2p_W2_vs_W1": {br: q2p[br]["verdict"] for br in ("P", "C")},
                     "C1_W1_A1_W3": {d: agg[("C1", "ALL", d)] for d in ("W1", "A1", "W3")}, "_meta": ("C", "W1,W2_G_HGB,W3")}
    tm = pd.DataFrame([r for br in ("P", "C") for r in m13.transfer_rows(br, NODES[br]["TEST"], sc, ev, TM_THR[br])])
    rules.update(q14c(tm, QA))
    log(f"TEST evaluation done; Q2' {json.dumps({br: v['verdict'] for br, v in q2p.items()})}; Q14b {rules['Q14b']['verdict']} "
        f"{json.dumps(held, default=bool)}; Q14c {json.dumps({k: v['verdict'] for k, v in rules.items() if k.startswith('Q14c')})}; "
        f"soil cause {json.dumps({k: v['soil_difference_is_cause'] for k, v in rules.items() if k.startswith('Q14c:C')})}")

    # ---- tables
    write_csv(pd.DataFrame(ev_rows).assign(provenance=PROV_SIM, rain_source=RS_GPM), "warning_events.csv")
    write_csv(pd.DataFrame(node_rows).assign(provenance=PROV_SIM, rain_source=RS_GPM), "warning_nodes.csv")
    srows = [{"part": "warning", "branch": br, "scope": sc_, "detector": d, "threshold": thr_pool[br][d]["threshold"], **a}
             for (br, sc_, d), a in agg.items()]
    for br, v in q2p.items():
        for g, x in v["groups"].items():
            srows.append({"part": "paired_q2p", "branch": br, "scope": g, "detector": "W2_G_HGB_vs_W1",
                          "n_paired": x["n_paired"], "median_diff_h": x["median_diff_h"], "ci95_event_lo_h": x["ci95_h"][0],
                          "ci95_event_hi_h": x["ci95_h"][1], "evaluable": x["evaluable"], "lead_ok": x.get("lead_ok"),
                          "detection_ok": x.get("detection_ok"), "fa_ok": x.get("fa_ok"), "all_ok": x.get("all_ok"),
                          "verdict": v["verdict"]})
    for name, r in rules.items():
        br, d = r["_meta"]
        srows.append({"part": "rule", "branch": br, "scope": "-", "detector": d, "question": name.split(":")[0], "key": name,
                      "role": r["role"], "verdict": json.dumps(r["verdict"]) if isinstance(r["verdict"], dict) else r["verdict"],
                      "rule_detail": json.dumps({k: v for k, v in r.items() if k not in ("role", "verdict", "_meta")},
                                                default=float)})
    write_csv(pd.DataFrame(srows).assign(provenance=PROV_SIM, rain_source=RS_GPM), "summary.csv")
    write_csv(tm.assign(provenance=PROV_SIM, rain_source=RS_GPM), "transfer_matrix.csv")
    spt = []
    for br in BRANCHES:
        for st in ("TRAIN_G", "VAL", "TEST"):
            spt += [{**s["params"], "branch": br, "set": st, "site": s["site"], "year": s["year"]} for s in NODES[br][st]]
    write_csv(pd.DataFrame(spt).assign(provenance=PROV_SIM, rain_source=RS_GPM), "sim_params.csv")
    figures(tera_full, CAL)
    log("tables and figures written")

    # ---- gates G3, G4 (G5 asserted at start; G6 after the report, --mirror)
    spt_df = pd.DataFrame(spt)
    max_ts = {br: float(spt_df.loc[spt_df["branch"] == br, [f"theta_s_{d}" for d in DEPTHS]].to_numpy().max())
              for br in BRANCHES}
    max_ts["CAL_constrained"] = m13.STATE["max_theta_s"]
    g3_obs = {"hydrology_runs_without_assertion": m13.STATE["hydro_runs"], "max_theta_s": max_ts,
              "theta_s_le_98": max(max_ts.values()) <= m7.SIM_RANGES["sat_max"],
              "theta0_le_theta_s": m13.STATE["theta0_le_theta_s"]}
    g3 = g3_obs["theta_s_le_98"] and g3_obs["theta0_le_theta_s"] and all(
        m13.STATE["hydro_runs"].get(k, 0) > 0 for k in ("P", "C1", "C", "CAL"))
    gates.append({"gate_id": "G3_PHYSICS", "status": "PASS" if g3 else "FAIL", "observed": g3_obs})
    lines = [l.split(" ", 1)[1] for l in LOG]

    def first(prefix):
        return next(i for i, l in enumerate(lines) if l.startswith(prefix))

    i_cal, i_gpm, i_gen = first("CAL done"), first("GPM 2010-2016 read"), first("generated ")
    i_fit, i_thr, i_test = first("models fitted (G4 checkpoint)"), first("thresholds written (G4 checkpoint)"), \
        first("TEST warning evaluation starts")
    g4_obs = {"log_order": {"cal_done": i_cal, "gpm_2010_2016_read": i_gpm, "nodes_generated": i_gen, "fit": i_fit,
                            "thresholds": i_thr, "test": i_test},
              "cal_years": sorted({y for s in SITES for y in CAL[s]["years"]}), "cal_gpm_max_date": "2023-12-31",
              "calibration_json_with_q14a_written_before_nodes": bool(cal_written),
              "pukrongta_test_evaluation": "m7.forecast_eval replaced by a guard that raises; not called"}
    g4 = (i_cal < i_gpm < i_gen < i_fit < i_thr < i_test and min(g4_obs["cal_years"]) >= 2017
          and max(g4_obs["cal_years"]) <= 2023 and cal_written and fit_ok)
    gates.append({"gate_id": "G4_ORDER", "status": "PASS" if g4 else "FAIL", "observed": g4_obs})
    gates.append({"gate_id": "G6_OUTPUTS", "status": "PENDING", "observed": "set by --mirror after the report"})
    gates.sort(key=lambda x: x["gate_id"])
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_14", "stage": stage, "overall_status": "PENDING_G6", "plan_commit": plan_commit,
                           "deviations_commit": dev_commit, "gates": gates, "events_per_set": counts,
                           "calibration": {s: {k: CAL[s][k] for k in ("m_drain", "m_deep", "T_star_era_window",
                                                                      "T_star_sim_final", "rho_sim_final",
                                                                      "rho_era_window", "CAL_LIMIT", "flags",
                                                                      "Q14a_verdict")} for s in SITES},
                           "thresholds_pooled": {br: {d: v["threshold"] for d, v in x.items()} for br, x in thr_pool.items()},
                           "q2p_W2_G_HGB_vs_W1": q2p, "rules": rules}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "scipy", "pyproj", "matplotlib")},
           "git_head": m13.git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "node_sets": sets, "years": years, "idx": IDX, "sites": SITES, "branches": BRANCHES,
           "train_g": "m11.rain_windows TRAIN_G [3000], i = 0-23, 2017-2018", "soil_seed": m13.SOIL_SEED,
           "ratio": m13.RATIO, "t_grid": T_GRID, "m_grid": M_GRID, "min_valid_days": MIN_DAYS, "ptp_min": PTP_MIN,
           "weak_rho": WEAK_RHO, "site_ratio": SITE_RATIO, "uninformative_detection": UNINF_DET, "detectors": DETS,
           "transfer_detectors": TRANSFER_DETS, "n_boot": m13.N_BOOT13, "boot_seed": m13.BOOT13_SEED,
           "logic_checks": checks, "noise_ranges": nr, "provenance": [PROV_SIM, PROV_RS]}
    write_text(os.path.join(OUT, P + "experiment_config.json"),
               json.dumps(cfg, indent=2, default=lambda x: x.tolist() if isinstance(x, np.ndarray) else str(x)) + "\n")
    log(f"m12_14 done: G1-G6 {[g['status'] for g in gates]}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def mirror():
    """G6 (report, gate JSON, provenance columns), then copy results/m12_14 to artifacts/results/m12_14,
    the gate JSON to artifacts/gates and the report to reports/."""
    gpath, rpath = os.path.join(OUT, P + "gate_result.json"), os.path.join(OUT, P + "report.md")
    with open(gpath, encoding="utf-8") as f:
        gr = json.load(f)
    bad = []
    allowed = {"provenance": {PROV_SIM, PROV_RS}, "rain_source": {RS_GPM, RS_ERA, "-"}}
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f), keep_default_na=False, na_values=[""], low_memory=False)
            for c, ok_vals in allowed.items():
                if c not in d.columns:
                    bad.append(f"{f}: missing {c}")
                elif not set(d[c].astype(str)) <= ok_vals:
                    bad.append(f"{f}: {c} {sorted(set(d[c].astype(str)) - ok_vals)}")
    dst = "artifacts/results/m12_14"
    targets = [os.path.join(dst, P + "report.md"), os.path.join("artifacts/gates", P + "gate_result.json"),
               os.path.join("reports", P + "report.md")]
    os.makedirs(dst, exist_ok=True)
    if os.path.exists(rpath):
        shutil.copyfile(rpath, targets[2])
    files = [f for f in sorted(os.listdir(OUT)) if not f.endswith(".parquet")]
    for f in files:
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(gpath, targets[1])
    missing = [t for t in targets + [os.path.join(dst, f) for f in files] if not os.path.exists(t)]
    obs = {"report_exists": os.path.exists(rpath), "gate_json_exists": True, "provenance_columns": bad or "ok",
           "mirror_targets": targets, "n_files_mirrored": len(files), "missing_after_mirror": missing}
    ok = obs["report_exists"] and not bad and not missing
    for g in gr["gates"]:
        if g["gate_id"] == "G6_OUTPUTS":
            g.update(status="PASS" if ok else "FAIL", observed=obs)
    gr["overall_status"] = "PASS" if all(g["status"] == "PASS" for g in gr["gates"]) else "FAIL"
    write_text(gpath, json.dumps(gr, indent=2, default=str) + "\n")
    for t in (os.path.join(dst, P + "gate_result.json"), targets[1]):  # the final gate JSON in both mirrors
        shutil.copyfile(gpath, t)
    print(f"mirror done; G6 {'PASS' if ok else 'FAIL'}; overall {gr['overall_status']}; missing {missing}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official"])
    ap.add_argument("--out", default=None, help="output dir for --stage dev (outside results/)")
    ap.add_argument("--mirror", action="store_true", help="G6 and mirror after the report is written")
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
