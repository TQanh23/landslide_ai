"""m13_2: ensemble replay of the Mu Cang Chai 2017-08-02 window (GPM YenBai_001, 2017-06-15 .. 2017-08-13).

Plan: artifacts/decisions/m13_2_plan.md; deviations: artifacts/decisions/m13_2_deviations.md.
Nodes come from src/iot/simulator (simulate_node, unchanged); W1 and W3 from src/temporal/warning/detectors.py with the
YenBai_001 per-site thresholds of config/simulator_v1.yaml (m13_1 D2); the danger state is m12_8 danger_events
(run_m12_8_relative_warning, unchanged) on the true theta60, without the t_c < 48 h exclusion (plan section 1).
Seeds are checked against used_seeds() of run_m13_1_port, the m13_1 seeds and the probe seeds 99000-99059 before any
node is made.
Provenance: GPM IMERG rain and ERA5-Land soil moisture HISTORICAL_REMOTE_SENSING (ERA5-Land is land-surface model
output); nodes, danger states and alarms SIMULATED_SENSOR. A simulated failure is the model's (theta_crit, D_fail), not
a real event; a node share is a share of virtual nodes, not a landslide probability. Experimental prototype; no
operational claim.

Run from the repo root:
    python experiments/iot/m13/run_m13_2_ensemble.py --stage dev --out <scratch dir>   # base 12500, 8 nodes, 10 days
    python experiments/iot/m13/run_m13_2_ensemble.py --stage official                  # writes results/m13_2/
    python experiments/iot/m13/run_m13_2_ensemble.py --mirror                          # after the report
"""
import argparse
import hashlib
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
sys.path.insert(0, os.path.abspath("experiments/iot/m13"))

import run_m13_1_port as m131  # noqa: E402  (used_seeds, m12 references; unchanged)
from src.iot.simulator import rain as rain_mod  # noqa: E402
from src.iot.simulator.node import NodeConfig, scenario_configs, simulate_node  # noqa: E402
from src.iot.simulator.params import PROV_SIM, load_simulator_config  # noqa: E402
from src.temporal.warning.detectors import episodes, w1_relative, w3_tilt  # noqa: E402

m8, m13 = m131.m8, m131.m13
OUT = "results/m13_2"
P = "m13_2_"
PLAN = "artifacts/decisions/m13_2_plan.md"
DEV = "artifacts/decisions/m13_2_deviations.md"
M131_COMMIT = "34fc583"
CONFIG = "config/simulator_v1.yaml"
M131_ALARMS = "artifacts/results/m13_1/m13_1_scenario_S1_alarms.csv"
SITE, START, N_DAYS = "YenBai_001", "2017-06-15", 60
E_START, E_END = "2017-07-31", "2017-08-06"
EVENT_DAY = "2017-08-02"
SKIP_DAYS = 2  # "after the first 48 h"
ERA5 = m13.ERA5[SITE]
ERA5_COL = "soil_moisture_28_100cm_mean"
SEASON = (5, 10)
ERA_YEARS = (2017, 2023)
# plan section 3
IDX = (24, 40)
BASES = [12000, 12020, 12040, 12060]
DEV_BASE, DEV_IDX, DEV_DAYS = 12500, (24, 32), 10
M131_SEEDS = set(range(9624, 9640)) | set(range(9724, 9848)) | set(range(9924, 9930)) | set(range(9974, 9977))
PROBE_SEEDS = set(range(99000, 99060))
CONFIGS = [("C", "triangle", "S1EC_"), ("P", "triangle", "S1EP_"), ("C", "uniform24h", "S1ECu_")]
KEY = {("C", "triangle"): "C_triangle", ("P", "triangle"): "P_triangle", ("C", "uniform24h"): "C_uniform24h"}
# plan section 4
Q2B_P, Q2B_FAIL, TOL = 0.10, 6, 1e-9
N_BOOT, BOOT_SEED = 2000, 17
G3_TOL, G4_TOL = 1e-12, 1e-9
PARAM_COLS = ["fc_60", "theta_s_60", "theta0_60", "theta_crit", "def_delta", "k_20", "k_40", "k_60", "def_D0_mm",
              "def_Dfail_mm", "def_A", "def_n", "def_c_deg_per_mm", "m_drain", "m_deep", "rain_total_mm", "dropped_mm"]
LOG = []


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()


def jdump(x, **kw):
    return json.dumps(x, default=lambda v: v.tolist() if isinstance(v, np.ndarray) else
                      (v.item() if hasattr(v, "item") else str(v)), **kw)


def sha_lf(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


# ----------------------------------------------------------------------------- seeds (plan section 3)
def seeds(dev):
    if dev:
        return [(DEV_BASE, i) for i in range(*DEV_IDX)]
    return [(b, i) for b in BASES for i in range(*IDX)]


def check_seeds():
    used = m131.used_seeds() | M131_SEEDS | PROBE_SEEDS
    off = [sb + i for sb, i in seeds(False)]
    dv = [sb + i for sb, i in seeds(True)]
    assert len(off) == 64 and len(set(off)) == 64, "plan section 3: 64 nodes"
    assert min(off) == 12024 and max(off) == 12099
    clash = sorted(set(off) & used)
    clash_dev = sorted(set(dv) & (used | set(off)))
    if clash or clash_dev:
        raise SystemExit(f"seed overlap {clash} {clash_dev}: stop and record a deviation (plan section 3)")
    return {"official": [min(off), max(off), len(off)], "dev": [min(dv), max(dv), len(dv)], "n_used_checked": len(used),
            "includes": "run_m13_1_port.used_seeds(), m13_1 seeds 9624-9639, 9724-9847, 9924-9929, 9974-9976, "
                        "probe 99000-99059", "overlap": []}


# ----------------------------------------------------------------------------- inputs (G1)
def gate_g1(seed_obs):
    sim = load_simulator_config()
    gpm_ok, gpm_obs = True, {}
    for f in sim["gpm"]["files"][SITE]:
        got = rain_mod.sha256_lf(f["path"])
        gpm_obs[f["path"]] = got == f["sha256_lf"]
        gpm_ok &= got == f["sha256_lf"]
    with open(CONFIG, "rb") as f:
        cur = sha_lf(f.read())
    ref = sha_lf(subprocess.run(["git", "show", f"{M131_COMMIT}:{CONFIG}"], capture_output=True).stdout)
    with open(ERA5, "rb") as f:
        era16 = sha_lf(f.read())[:16]
    era_ok = era16 == m13.SHA16[ERA5]
    site = sim["sites"][SITE]
    thr = sim["thresholds"]["per_site"][SITE]
    obs = {"gpm_sha256_lf": gpm_obs, "config_sha256_lf": cur, "config_equals_m13_1": cur == ref,
           "era5_sha16": era16, "era5_ok": era_ok, "site": {k: site[k] for k in ("m_drain", "m_deep", "verdict")},
           "thresholds": thr, "seeds": seed_obs}
    ok = gpm_ok and cur == ref and era_ok and site["verdict"] == "CALIBRATED" and thr == {"W1_rho": 10.0, "W3_tau": 0.4}
    return ok, obs, sim


def load_era5():
    df = pd.read_csv(ERA5, parse_dates=["date"]).set_index("date")
    x = df[ERA5_COL]
    season = x[(x.index.month >= SEASON[0]) & (x.index.month <= SEASON[1])
               & (x.index.year >= ERA_YEARS[0]) & (x.index.year <= ERA_YEARS[1])]
    assert not season.isna().any()
    return x, season.to_numpy()


# ----------------------------------------------------------------------------- nodes
def node_summary(nd, th, n_days):
    """Per-node record: danger runs (m8.danger_events), W1, W3, failure, and day flags for the daily metrics."""
    n = nd.n
    s1, a1 = w1_relative(nd.X[:, 2], th["W1_rho"])
    s3, a3 = w3_tilt(nd.tilt, th["W3_tau"])
    dz = m8.danger_events(nd.theta[:, 2], nd.params["theta_crit"])
    danger = np.zeros(n, dtype=bool)
    for a, b, _ in dz:
        danger[a:b] = True
    days = np.arange(n) // 144
    flags = {}
    for name, x in (("danger", danger), ("w1", a1), ("w3", a3)):
        f = np.zeros(n_days, dtype=bool)
        f[np.unique(days[x])] = True
        flags[name] = f
    t_f_bin = nd.params["t_f_bin"]
    alive = np.array([(not nd.failed) or t_f_bin >= 144 * d for d in range(n_days)])
    failed_by = np.array([nd.failed and t_f_bin < 144 * (d + 1) for d in range(n_days)])
    ev = pd.Timestamp(EVENT_DAY, tz="UTC")

    def first(a):
        k = np.flatnonzero(a)
        return str(nd.index[k[0]]) if len(k) else ""

    def hours(ts):
        return round((pd.Timestamp(ts) - ev).total_seconds() / 3600, 2) if ts else np.nan

    e1, e3 = episodes(a1), episodes(a3)
    w1_on, w3_on, t_f = first(a1), first(a3), nd.params["t_f_utc"]
    rec = {"node_id": nd.node_id, "seed": nd.seed, "site": nd.site, "branch": nd.branch,
           "w1_rho": th["W1_rho"], "w3_tau": th["W3_tau"], "w1_first_on_utc": w1_on,
           "w1_first_on_h_from_event_day": hours(w1_on), "w1_n_episodes": len(e1),
           "w3_first_on_utc": w3_on, "w3_first_on_h_from_event_day": hours(w3_on), "w3_n_episodes": len(e3),
           "failed_simulated": nd.failed, "t_f_utc": t_f, "t_f_h_from_event_day": hours(t_f),
           "danger_first_tc_utc": str(nd.index[dz[0][0]]) if dz else "", "n_danger_runs": len(dz),
           "n_danger_runs_tc_lt_48h": int(sum(1 for e in dz if e[2])),
           "theta60_max": float(nd.theta[:, 2].max()), "theta_crit": nd.params["theta_crit"], "n_bins": n,
           "n_lost": int(nd.lost.sum())}
    return rec, {"alive": alive, "failed_by": failed_by, **flags}


def gate_g2_g4(nd, kind, n_days):
    """G4 per node: storms rebuilt day by day with src split_rain (D1); the G2 assertions ran inside simulate_node."""
    g = rain_mod.load_gpm(SITE)
    df = g.loc[START:pd.Timestamp(START) + pd.Timedelta(days=n_days - 1)]
    R, I = df["rainfall_mm"].to_numpy(), df["max_rainfall_intensity_mm_hr"].to_numpy()
    s = np.random.default_rng(rain_mod.START_SEED + nd.seed).uniform(0, 24, n_days)
    n = n_days * 144
    total, worst_storm = np.zeros(n), 0.0
    for d in np.flatnonzero(R >= rain_mod.R_MIN):
        Rd = np.zeros(n_days)
        Rd[d] = R[d]
        storm, dropped, _ = rain_mod.split_rain(Rd, I, s, kind, n)
        worst_storm = max(worst_storm, abs(storm.sum() + dropped - R[d]))
        total += storm
    rebuild = float(np.max(np.abs(total - nd.rain_input)))
    cal = np.abs(nd.rain_input.reshape(n_days, 144).sum(axis=1) - np.where(R >= rain_mod.R_MIN, R, 0.0))
    return {"node_id": nd.node_id, "split": kind, "max_storm_sum_err_mm": worst_storm, "max_rebuild_err_mm": rebuild,
            "max_calendar_day_diff_mm": float(cal.max()), "n_calendar_days_diff_gt_1e9": int((cal > G4_TOL).sum()),
            "dropped_mm": nd.params["dropped_mm"],
            "ok": worst_storm <= G4_TOL and rebuild <= G4_TOL and (kind != "uniform24h" or cal.max() <= G4_TOL)}


def run_configs(sim, dev):
    th = sim["thresholds"]["per_site"][SITE]
    n_days = DEV_DAYS if dev else N_DAYS
    out = {}
    g2_fail, g4_rows = [], []
    for br, kind, prefix in CONFIGS:
        recs, fl = [], []
        for sb, i in seeds(dev):
            cfg = NodeConfig(i=i, seed_base=sb, branch=br, site=SITE, start_date=START, n_days=n_days, split=kind,
                             node_id=f"{prefix}{sb + i}")
            try:
                nd = simulate_node(cfg, sim)
            except AssertionError as e:  # G2: water balance or theta bounds
                g2_fail.append({"node_id": cfg.node_id, "error": str(e)})
                continue
            rec, f = node_summary(nd, th, n_days)
            p = nd.params
            ts = np.array([p["theta_s_20"], p["theta_s_40"], p["theta_s_60"]])
            rec.update({"split": kind, "config": KEY[(br, kind)], **{c: p.get(c, np.nan) for c in PARAM_COLS},
                        "theta_le_theta_s": bool((nd.theta.max(axis=0) <= ts + 1e-9).all())})
            recs.append(rec)
            fl.append(f)
            g4_rows.append({**gate_g2_g4(nd, kind, n_days), "config": KEY[(br, kind)]})
        out[KEY[(br, kind)]] = (pd.DataFrame(recs), fl)
    return out, g2_fail, pd.DataFrame(g4_rows), n_days


# ----------------------------------------------------------------------------- daily metrics and bootstrap
def daily(fl, n_days):
    A = np.array([f["alive"] for f in fl], dtype=float)
    num = {k: np.array([f[k] for f in fl], dtype=float) * A for k in ("danger", "w1", "w3")}
    idx = np.random.default_rng(BOOT_SEED).integers(0, len(fl), (N_BOOT, len(fl)))
    a_b = A[idx].sum(axis=1)  # (N_BOOT, n_days)
    res = {"n_alive": A.sum(axis=0), "cum_failed": np.array([f["failed_by"] for f in fl], dtype=float).sum(axis=0)}
    boots = {}
    for k, x in num.items():
        with np.errstate(invalid="ignore", divide="ignore"):
            p = x.sum(axis=0) / A.sum(axis=0)
            pb = x[idx].sum(axis=1) / a_b
        res[f"p_{k}"] = p
        res[f"p_{k}_lo"] = np.nanpercentile(pb, 2.5, axis=0)
        res[f"p_{k}_hi"] = np.nanpercentile(pb, 97.5, axis=0)
        boots[k] = pb
    return res, boots


def window_means(res, boots, dates):
    """Q13_2a: mean daily share inside E and outside E after the first 48 h (D4), with bootstrap CI."""
    inE = (dates >= pd.Timestamp(E_START)) & (dates <= pd.Timestamp(E_END))
    outE = (np.arange(len(dates)) >= SKIP_DAYS) & ~inE
    out = {}
    for k in ("danger", "w1", "w3"):
        for name, m in (("E", inE), ("outside_E_after_48h", outE)):
            mb = np.nanmean(boots[k][:, m], axis=1)
            out[f"p_{k}:{name}"] = {"mean": float(np.nanmean(res[f"p_{k}"][m])), "ci95": [float(np.percentile(mb, 2.5)),
                                    float(np.percentile(mb, 97.5))], "n_days": int(m.sum())}
    return out


# ----------------------------------------------------------------------------- G3
def gate_g3(sim):
    th = sim["thresholds"]["per_site"]["YenBai_001"]
    ref = pd.read_csv(M131_ALARMS, keep_default_na=False, na_values=[""])
    rows = []
    for cfg in scenario_configs("MCC_2017-08-02"):
        rec, _ = node_summary(simulate_node(cfg, sim), th, cfg.n_days)
        r = ref[ref["node_id"] == rec["node_id"]].iloc[0]
        for c, v in rec.items():
            if c not in ref.columns:
                continue
            x = r[c]
            if isinstance(v, str):
                same = (v == "" and pd.isna(x)) or str(x) == v
            elif isinstance(v, (bool, np.bool_)):
                same = bool(x) == bool(v)
            else:
                same = (pd.isna(x) and np.isnan(float(v))) or (not pd.isna(x) and abs(float(x) - float(v)) <= G3_TOL)
            rows.append({"node_id": rec["node_id"], "column": c, "m13_2": v, "m13_1": x, "equal": bool(same)})
    df = pd.DataFrame(rows)
    return bool(df["equal"].all()) and len(df) > 0, {"n_nodes": int(df["node_id"].nunique()), "n_values": len(df),
                                                     "n_not_equal": int((~df["equal"]).sum()),
                                                     "columns": sorted(set(df["column"])), "reference": M131_ALARMS}


def gate_g5():
    t = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q", "-p", "no:cacheprovider"], capture_output=True,
                       text=True)
    tail = [x for x in t.stdout.strip().splitlines() if x.strip()][-1:]
    return t.returncode == 0, {"pytest_returncode": t.returncode, "pytest_summary": tail[0] if tail else "",
                               "known_exceptions": "none (m13_1 test_seed_equivalence_one_node_per_site passes here)"}


# ----------------------------------------------------------------------------- figure (plan section 7)
def figure(day_df, dates):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "axes.labelsize": 7,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "pdf.fonttype": 42})
    c = day_df[day_df["config"] == "C_triangle"].set_index("date")
    pP = day_df[day_df["config"] == "P_triangle"].set_index("date")
    fig, ax = plt.subplots(3, 1, figsize=(6.9, 4.6), sharex=True, gridspec_kw={"height_ratios": [1, 1.6, 1]})
    x = c.index
    for a in ax:
        a.axvspan(pd.Timestamp(E_START) - pd.Timedelta(hours=12), pd.Timestamp(E_END) + pd.Timedelta(hours=12),
                  color="0.9", lw=0)
    ax[0].bar(x, c["gpm_rain_mm"], width=0.8, color="#4C72B0")
    ax[0].set_ylabel("Mưa GPM\n(mm/ngày)")
    for k, col, lab in (("danger", "#C44E52", "nguy hiểm (θ60 ≥ θ_crit)"), ("w1", "#4C72B0", "W1 bật"),
                        ("w3", "#55A868", "W3 bật")):
        ax[1].plot(x, c[f"p_{k}"], color=col, lw=1.0, label=f"{lab}, C")
        ax[1].fill_between(x, c[f"p_{k}_lo"], c[f"p_{k}_hi"], color=col, alpha=0.2, lw=0)
        ax[1].plot(x, pP[f"p_{k}"], color=col, lw=0.6, ls="--")
    ax[1].set_ylabel("Tỷ lệ nút ảo\ncòn sống")
    ax[1].set_ylim(0, 1)
    ax[1].legend(frameon=False, loc="upper left", ncol=3)
    ax[1].text(0.995, 0.97, "nét đứt: nhánh P", transform=ax[1].transAxes, ha="right", va="top", fontsize=6)
    ax[2].step(x, c["cum_failed"], where="mid", color="k", lw=1.0, label="C")
    ax[2].step(x, pP["cum_failed"], where="mid", color="k", lw=0.6, ls="--", label="P")
    ax[2].set_ylabel("Số nút ảo\nđã phá hủy")
    ax[2].legend(frameon=False, loc="upper left")
    ax[2].set_xlabel("Ngày (UTC), 2017; nền xám: cửa sổ E 31/7–6/8")
    fig.tight_layout(pad=0.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(OUT, f"{P}fig_ensemble.{ext}"), dpi=200)
    plt.close(fig)


# ----------------------------------------------------------------------------- main
def main(stage, out=None):
    global OUT
    dev = stage == "dev"
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    dirty = git("status", "--porcelain", "--", "experiments/iot/m13/run_m13_2_ensemble.py", DEV)
    log(f"m13_2 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; "
        f"uncommitted script/deviations: {'yes' if dirty else 'none'}")
    gates = []
    seed_obs = check_seeds()  # before any node is made
    log(f"seeds checked: {jdump(seed_obs)}")
    ok1, o1, sim = gate_g1(seed_obs)
    gates.append({"gate_id": "G1_DATA", "status": "PASS" if ok1 else "FAIL", "observed": o1})
    log(f"G1 {'PASS' if ok1 else 'FAIL'}: {jdump(o1)}")
    if not ok1:
        raise SystemExit("G1 FAIL: stop")

    ok3, o3 = gate_g3(sim)
    gates.append({"gate_id": "G3_REPRODUCE_S1", "status": "PASS" if ok3 else "FAIL", "observed": o3})
    log(f"G3 {'PASS' if ok3 else 'FAIL'}: {jdump(o3)}")

    res, g2_fail, g4, n_days = run_configs(sim, dev)
    dates = pd.date_range(START, periods=n_days, freq="D")
    nodes = pd.concat([r for r, _ in res.values()], ignore_index=True)
    ok2 = not g2_fail and bool(nodes["theta_le_theta_s"].all()) and len(nodes) == len(CONFIGS) * len(seeds(dev))
    o2 = {"n_nodes": len(nodes) + len(g2_fail), "n_assertion_failures": len(g2_fail), "failures": g2_fail,
          "theta_le_theta_s_all": bool(nodes["theta_le_theta_s"].all())}
    gates.append({"gate_id": "G2_PHYSICS", "status": "PASS" if ok2 else "FAIL", "observed": o2})
    log(f"G2 {'PASS' if ok2 else 'FAIL'}: {jdump(o2)}")
    ok4 = bool(g4["ok"].all())
    o4 = {"n_node_splits": len(g4), "max_storm_sum_err_mm": float(g4["max_storm_sum_err_mm"].max()),
          "max_rebuild_err_mm": float(g4["max_rebuild_err_mm"].max()), "tolerance_mm": G4_TOL,
          "uniform24h_max_calendar_day_diff_mm": float(g4.loc[g4["split"] == "uniform24h", "max_calendar_day_diff_mm"].max()),
          "triangle_max_calendar_day_diff_mm_descriptive": float(g4.loc[g4["split"] == "triangle", "max_calendar_day_diff_mm"].max()),
          "triangle_node_days_spilling_descriptive": int(g4.loc[g4["split"] == "triangle", "n_calendar_days_diff_gt_1e9"].sum()),
          "rule": "D1: per storm (GPM day) and rebuilt rain_input; calendar-day check for uniform24h only"}
    gates.append({"gate_id": "G4_RAIN_TOTALS", "status": "PASS" if ok4 else "FAIL", "observed": o4})
    log(f"G4 {'PASS' if ok4 else 'FAIL'}: {jdump(o4)}")

    # daily metrics
    g = rain_mod.load_gpm(SITE)["rainfall_mm"].reindex(dates)
    era, season = load_era5()
    ev = era.reindex(dates)
    pct = np.array([100.0 * (season <= v).mean() for v in ev.to_numpy()])
    rows, means, summ = [], {}, {}
    for key, (rec, fl) in res.items():
        r, boots = daily(fl, n_days)
        df = pd.DataFrame({"date": dates, "config": key, **r, "gpm_rain_mm": g.to_numpy(),
                           "era5_sm_28_100cm": ev.to_numpy(), "era5_sm_28_100cm_pct_season_2017_2023": pct})
        df["branch"], df["split"] = key.split("_")
        df["in_E"] = (dates >= pd.Timestamp(E_START)) & (dates <= pd.Timestamp(E_END))
        rows.append(df)
        if not dev:
            means[key] = window_means(r, boots, dates)
        summ[key] = {"n_nodes": len(rec), "n_failed": int(rec["failed_simulated"].sum()),
                     "n_nodes_with_danger": int((rec["n_danger_runs"] > 0).sum()),
                     "n_nodes_danger_start_lt_48h": int((rec["n_danger_runs_tc_lt_48h"] > 0).sum()),
                     "n_nodes_w1": int((rec["w1_n_episodes"] > 0).sum()), "n_nodes_w3": int((rec["w3_n_episodes"] > 0).sum())}
    day_df = pd.concat(rows, ignore_index=True).assign(provenance=PROV_SIM, rain_source=rain_mod.RS_GPM,
                                                       era5_provenance="HISTORICAL_REMOTE_SENSING:ERA5_Land_daily")
    log(f"counts: {jdump(summ)}")

    q2b = None
    if not dev:
        a = day_df[day_df["config"] == "C_triangle"].set_index("date")["p_danger"]
        b = day_df[day_df["config"] == "C_uniform24h"].set_index("date")["p_danger"]
        diff = (a - b).abs()
        dfail = summ["C_triangle"]["n_failed"] - summ["C_uniform24h"]["n_failed"]
        c1 = bool(diff.max() <= Q2B_P + TOL)
        c2 = bool(abs(dfail) <= Q2B_FAIL + TOL)
        q2b = {"question": "Q13_2b", "role": "verdict",
               "verdict": "SPLIT_INSENSITIVE" if c1 and c2 else "SPLIT_SENSITIVE",
               "max_abs_p_danger_diff": float(diff.max()), "day_of_max_diff": str(diff.idxmax().date()),
               "p_danger_tri_at_max": float(a[diff.idxmax()]), "p_danger_uni_at_max": float(b[diff.idxmax()]),
               "n_failed_tri": summ["C_triangle"]["n_failed"], "n_failed_uni": summ["C_uniform24h"]["n_failed"],
               "n_failed_diff": int(dfail), "cond_p_danger_le_0.10": c1, "cond_failed_diff_le_6": c2,
               "rule": "plan section 4 (max over all 60 days, D9)", "q13_2a_window_means": means, "counts": summ}
        write_text(os.path.join(OUT, P + "q13_2b.json"), jdump(q2b, indent=2) + "\n")
        log(f"Q13_2b {q2b['verdict']}: max |dp| {q2b['max_abs_p_danger_diff']:.4f} on {q2b['day_of_max_diff']}; "
            f"failed tri {q2b['n_failed_tri']} uni {q2b['n_failed_uni']}; Q13_2a means {jdump(means)}")

    ok5, o5 = gate_g5()
    gates.append({"gate_id": "G5_TESTS", "status": "PASS" if ok5 else "FAIL", "observed": o5})
    log(f"G5 {'PASS' if ok5 else 'FAIL'}: {jdump(o5)}")

    day_df.to_parquet(os.path.join(OUT, P + "ensemble_daily.parquet"), index=False)
    write_csv(nodes.drop(columns=["theta_le_theta_s"]).assign(provenance=PROV_SIM, rain_source=rain_mod.RS_GPM),
              "nodes.csv")
    write_csv(g4.assign(provenance=PROV_SIM, rain_source=rain_mod.RS_GPM), "rain_check.csv")
    if not dev:
        figure(day_df, dates)
    gates.sort(key=lambda x: x["gate_id"])
    status = "PASS" if all(x["status"] == "PASS" for x in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m13_2", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates, "q13_2b": q2b, "counts": summ}, indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scipy", "pyarrow", "PyYAML", "matplotlib")},
           "git_head": git("rev-parse", "HEAD"), "uncommitted_script_or_deviations": bool(dirty),
           "runtime_s": round(time.time() - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "site": SITE, "start": START, "n_days": n_days, "event_window_E": [E_START, E_END],
           "skip_days_outside_E": SKIP_DAYS, "configs": [{"branch": b, "split": k, "prefix": p_} for b, k, p_ in CONFIGS],
           "seeds": seeds(dev), "thresholds": sim["thresholds"]["per_site"][SITE], "site_params": sim["sites"][SITE],
           "danger": "m8.danger_events on true theta60 (merge < 24 h); t_c < 48 h exclusion not applied (plan section 1)",
           "bootstrap": {"n": N_BOOT, "seed": BOOT_SEED, "unit": "node"}, "q13_2b": {"p_max": Q2B_P, "failed_max": Q2B_FAIL},
           "era5": {"file": ERA5, "column": ERA5_COL, "season_months": SEASON, "years": ERA_YEARS},
           "provenance": [PROV_SIM, "HISTORICAL_REMOTE_SENSING"]}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log(f"m13_2 done: {[(x['gate_id'], x['status']) for x in gates]}; overall {status}; in {time.time() - t0:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m13_2/m13_2_report.md first")
    dst = "artifacts/results/m13_2"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(OUT)):
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(os.listdir(OUT))} files to {dst}")


if __name__ == "__main__":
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
