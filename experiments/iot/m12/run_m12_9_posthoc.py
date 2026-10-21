"""m12_9: post-hoc, descriptive analyses for the AI4CONS 2026 paper (internal review); no m12_7/m12_8 verdict changes.

Plan: artifacts/decisions/m12_9_plan.md. The simulator, H, detectors and scoring are imported unchanged from
run_m12_7_forecast_warning.py and run_m12_8_relative_warning.py. Virtual nodes, events and alarms are SIMULATED_SENSOR;
Pukrongta is THIRD_PARTY_SENSOR (its TEST half was already seen in m12_7 Q1; here it is only used for out-of-sample
realism statistics, nothing is fit on it).

Run from the repo root:
    python experiments/iot/m12/run_m12_9_posthoc.py --stage full
Writes results/m12_9/. Experimental prototype; no operational claim. Every lead time, detection rate and false alarm
is measured on simulated scenarios only.
"""
import argparse
import copy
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
from scipy.stats import binomtest

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_7_forecast_warning as m7  # noqa: E402
import run_m12_8_relative_warning as m8  # noqa: E402

tb, racd = m7.tb, m7.racd
OUT = "results/m12_9"
P = "m12_9_"
PLAN = "artifacts/decisions/m12_9_plan.md"
BASE = "0e75be0"  # plan header
M8_DIR = "artifacts/results/m12_8"
M7_DIR = "artifacts/results/m12_7"
PROV_SIM, PROV_REAL = m7.PROV_SIM, m7.PROV_REAL
PRE_GRID = (72, 144, 288)  # 12, 24, 48 h
N_BOOT, BOOT_SEED = 2000, 17
ABS_GRID = np.arange(0, 101, dtype=float)
PREEXISTING_UNTRACKED = {"scratch/export_lsa2_merged_csv.py", "scratch/export_yenbai_001_daily_csv.py"}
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


# ----------------------------------------------------------------------------- A, B: real data
def clean_median(nd, mask):
    out = {}
    for j, d in enumerate(m7.SOIL):
        ok = (nd["labs"][:, j] == "CLEAN") & ~np.isnan(nd["X"][:, j]) & mask
        out[d] = float(np.median(nd["X"][ok, j])) if ok.any() else np.nan
    return out


def rain_rises(nd, mask):
    """Plan A4: per rain onset in mask, max CLEAN reading within 6 h after onset minus the last CLEAN reading before."""
    rain = nd["rain"]
    on = np.flatnonzero(rain & ~np.r_[False, rain[:-1]] & mask)
    out = {d: [] for d in ("Soil20cm", "Soil60cm")}
    for j, d in ((0, "Soil20cm"), (2, "Soil60cm")):
        ok = (nd["labs"][:, j] == "CLEAN") & ~np.isnan(nd["X"][:, j])
        for t0 in on:
            pre = np.flatnonzero(ok[max(0, t0 - 6):t0])
            post = np.flatnonzero(ok[t0:t0 + 37])
            if len(pre) and len(post):
                out[d].append(float(nd["X"][t0:t0 + 37, j][post].max() - nd["X"][max(0, t0 - 6):t0, j][pre[-1]]))
    return len(on), out


def realism_holdout(real, sims_train):
    """Plan A1-A4."""
    sim = m7.channel_stats(sims_train, [np.ones(s["n"], dtype=bool) for s in sims_train],
                           [~np.isnan(s["tilt"]) & np.r_[True, np.diff(s["D"]) == 0] for s in sims_train])
    rs = {(node, half): m7.channel_stats([nd], [nd[half]], [m7.tilt_stable_ok(nd["tilt"], nd[half])])
          for node, nd in real.items() for half in ("train", "test")}
    rows = []
    for ch, metrics in sim.items():
        for met, sv in metrics.items():
            rule = m7.RULES.get(met, "ratio")
            row = {"channel": ch, "metric": met, "rule": rule, "sim_train": sv}
            for half in ("train", "test"):
                ps = []
                for node in real:
                    rv = rs[(node, half)][ch][met]
                    row[f"{node}_{half}"] = rv
                    ps.append(m7.rule_pass(rule, sv, rv))
                row[f"pass_any_{half}"], row[f"pass_both_{half}"] = any(ps), all(ps)
            rows.append({**row, "provenance": f"{PROV_SIM}|{PROV_REAL}", "train_source": "-"})
    rdf = pd.DataFrame(rows)
    lv = [{"source": "SIM_TRAIN", **{d: float(np.median([clean_median(s, np.ones(s["n"], dtype=bool))[d]
                                                         for s in sims_train])) for d in m7.SOIL},
           "provenance": PROV_SIM, "train_source": "-", "note": "median over nodes of per-node CLEAN median"}]
    for node, nd in real.items():
        for half in ("train", "test"):
            lv.append({"source": f"{node}_{half.upper()}", **clean_median(nd, nd[half]), "provenance": PROV_REAL,
                       "train_source": "-", "note": "CLEAN median"})
    rise = []
    pooled = {"Soil20cm": [], "Soil60cm": []}
    n_sim = 0
    for s in sims_train:
        n, r = rain_rises(s, np.ones(s["n"], dtype=bool))
        n_sim += n
        for d in pooled:
            pooled[d] += r[d]
    srcs = [("SIM_TRAIN", n_sim, pooled, PROV_SIM)]
    for node, nd in real.items():
        for half in ("train", "test"):
            n, r = rain_rises(nd, nd[half])
            srcs.append((f"{node}_{half.upper()}", n, r, PROV_REAL))
    for src, n, r, prov in srcs:
        for d, v in r.items():
            rise.append({"source": src, "depth": d, "n_onsets": n, "n_with_data": len(v),
                         "rise_median": float(np.median(v)) if v else np.nan,
                         "rise_p90": float(np.percentile(v, 90)) if v else np.nan, "provenance": prov, "train_source": "-"})
    return rdf, pd.DataFrame(lv), pd.DataFrame(rise)


def pair_accounting(real):
    """Plan B."""
    rows = []
    for node, nd in real.items():
        te = nd["test"]
        r24 = (nd["since"] < m7.CAP) & te
        row = {"node": node, "test_bins": int(te.sum()), "test_rain_bins": int((nd["rbin"] > 0)[te].sum()),
               "test_bins_24h_after_rain_onset": int(r24.sum()),
               "of_which_all_depths_clean": int((r24 & nd["valid"]).sum())}
        for hn, h in m7.HORIZONS.items():
            t = m7.pair_t(nd, h, te)
            row[f"pairs_{hn}"] = len(t)
            row[f"pairs_{hn}_rain24h"] = int((nd["since"][t] < m7.CAP).sum())
        lab = nd["labs"][r24]
        for j, d in enumerate(m7.SOIL):
            row[f"rain24h_{d}_amb100"] = int((lab[:, j] == "AMBIGUOUS_100").sum())
            row[f"rain24h_{d}_gap"] = int((lab[:, j] == "FAULT_GAP").sum())
        rows.append({**row, "provenance": PROV_REAL, "train_source": "-"})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- C: paired statistics (m12_8 CSV)
def paired_frame(ev, grp, a="W2", b="W1"):
    x = ev[(ev["group"] == grp) & ~ev["excluded"]]
    A = x[x["detector"] == a].set_index(["node_id", "t_c"])
    B = x[x["detector"] == b].set_index(["node_id", "t_c"])
    j = A[["detected", "lead_h"]].join(B[["detected", "lead_h"]], lsuffix="_a", rsuffix="_b")
    j = j[j["detected_a"] & j["detected_b"]].reset_index()
    j["diff"] = j["lead_h_a"] - j["lead_h_b"]
    return j


def cluster_boot(j):
    rng = np.random.default_rng(BOOT_SEED)
    nodes = j["node_id"].unique()
    by = {n: j.loc[j["node_id"] == n, "diff"].to_numpy() for n in nodes}
    med = []
    for _ in range(N_BOOT):
        pick = rng.choice(nodes, len(nodes), replace=True)
        med.append(np.median(np.concatenate([by[n] for n in pick])))
    return float(np.percentile(med, 2.5)), float(np.percentile(med, 97.5))


def event_boot(d):
    rng = np.random.default_rng(BOOT_SEED)
    med = np.median(d[rng.integers(0, len(d), (N_BOOT, len(d)))], axis=1)
    return float(np.percentile(med, 2.5)), float(np.percentile(med, 97.5))


def paired_stats():
    ev = pd.read_csv(os.path.join(M8_DIR, "m12_8_warning_events.csv"))
    rows = []
    for grp in m8.TEST_GROUPS:
        j = paired_frame(ev, grp)
        d = j["diff"].to_numpy()
        pos, neg = int((d > 0).sum()), int((d < 0).sum())
        rows.append({"group": grp, "n_paired": len(d), "n_nodes": int(j["node_id"].nunique()),
                     "median_diff_h": float(np.median(d)), "ci95_event_boot": event_boot(d),
                     "ci95_node_cluster_boot": cluster_boot(j), "n_w2_earlier": pos, "n_equal": int((d == 0).sum()),
                     "n_w2_later": neg, "sign_test_p": float(binomtest(pos, pos + neg, 0.5).pvalue),
                     "provenance": PROV_SIM, "train_source": "S1"})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- D, E: simulations
def generate_nontrain(sets, nr):
    return [m8.make_node(i, sb, nr) for g, a, b in m7.GROUPS if g != "TRAIN" for sb in sets[g] for i in range(a, b)]


VARIANTS = {
    "V0_full": ({}, {}),
    "V1_no_offset_no_reinstall": ({"offset0": (0.0, 0.0), "reinstall_jump": (0.0, 0.0)}, {}),
    "V2_ideal_sensor": ({"offset0": (0.0, 0.0), "reinstall_jump": (0.0, 0.0), "n_stuck100_20cm": (0, 0),
                         "p_zero": 0.0, "loss_pi_bad": (0.0, 0.0), "n_outage": (0, 0), "p_startup_zero": 0.0},
                        {"sigma": (0.0, 0.0), "glitch_p": (0.0, 0.0)}),
}


def variant_nodes(name, nr):
    sim_over, nr_over = VARIANTS[name]
    saved = copy.deepcopy(m7.SIM_RANGES)
    nr2 = dict(nr)
    for d in ("20", "40", "60"):
        for k, v in nr_over.items():
            nr2[f"{k}_{d}"] = v
    try:
        m7.SIM_RANGES.update(sim_over)
        return generate_nontrain(m8.NODE_SETS, nr2)
    finally:
        m7.SIM_RANGES.clear()
        m7.SIM_RANGES.update(saved)


def abs_score(nd):
    X = nd["X"]
    return np.where(~racd.layer0(X), X, np.nan)[:, 2]


def select(val, sc, ev, det, grid):
    cand = [(float(t), m8.aggregate_rel(*m8.run_rel(val, sc, ev, det, t))) for t in grid]
    best, nf = m8.pick(cand, lambda ag: ag["fa_per_30d"] <= m8.FA_MAX and ag["fa_time_frac"] <= m8.FA_TIME_MAX)
    return best[0], nf, best[1]


def evaluate(nodes, sc, ev, dets_thr):
    agg, ev_by = {}, {}
    for grp in m8.TEST_GROUPS:
        ns = [s for s in nodes if s["group"] == grp]
        for det, thr in dets_thr.items():
            er, nrows = m8.run_rel(ns, sc, ev, det, thr)
            ev_by[(grp, det)], agg[(grp, det)] = er, m8.aggregate_rel(er, nrows)
    return agg, ev_by


def rho_sweep(test, sc, ev):
    rows = []
    for grp in m8.TEST_GROUPS:
        ns = [s for s in test if s["group"] == grp]
        for det in ("W1", "W2"):
            for rho in m8.RHO_GRID:
                rows.append({"split": grp, "detector": det, "threshold": float(rho),
                             **m8.aggregate_rel(*m8.run_rel(ns, sc, ev, det, rho)), "provenance": PROV_SIM,
                             "train_source": m8.ts(det)})
    return pd.DataFrame(rows)


def window_sensitivity(val, test, sc, ev):
    rows, check = [], {}
    saved = m8.PRE
    try:
        for pre in PRE_GRID:
            m8.PRE = pre
            thr = {det: select(val, sc, ev, det, m8.RHO_GRID) for det in ("W1", "W2")}
            agg, ev_by = evaluate(test, sc, ev, {d: v[0] for d, v in thr.items()})
            for grp in m8.TEST_GROUPS:
                d = m8.paired(ev_by[(grp, "W2")], ev_by[(grp, "W1")])
                x, y = agg[(grp, "W2")], agg[(grp, "W1")]
                med = float(np.median(d)) if len(d) else np.nan
                ok = (len(d) >= m8.MIN_PAIRED and med >= m8.LEAD_MIN and x["detection_rate"] >= y["detection_rate"]
                      and x["fa_per_30d"] <= y["fa_per_30d"] + m8.FA_TOL
                      and x["fa_time_frac"] <= y["fa_time_frac"] + m8.FA_TIME_TOL)
                rows.append({"pre_h": pre / 6, "group": grp, "rho_W1": thr["W1"][0], "rho_W2": thr["W2"][0],
                             "no_feasible_W1": thr["W1"][1], "no_feasible_W2": thr["W2"][1], "n_paired": len(d),
                             "median_diff_h": med, "det_W1": y["detection_rate"], "det_W2": x["detection_rate"],
                             "lead_W1": y["lead_h_median"], "lead_W2": x["lead_h_median"], "fa30_W1": y["fa_per_30d"],
                             "fa30_W2": x["fa_per_30d"], "fatime_W1": y["fa_time_frac"], "fatime_W2": x["fa_time_frac"],
                             "q2prime_conditions_met": bool(ok), "provenance": PROV_SIM, "train_source": "S1 (W2)"})
                if pre == 144:
                    check[grp] = med
            if pre == 144:
                check["rho"] = (thr["W1"][0], thr["W2"][0])
    finally:
        m8.PRE = saved
    return pd.DataFrame(rows), check


def ablation(var_nodes, ev, model60):
    rows, theta_eq = [], True
    ref = var_nodes["V0_full"]
    for name, nodes in var_nodes.items():
        for a, b in zip(ref, nodes):
            theta_eq &= a["node"] == b["node"] and np.array_equal(a["theta"], b["theta"]) and np.array_equal(a["D"], b["D"])
        sc = {}
        for s in nodes:
            rel, _ = m8.rel_scores(s, model60)
            sc[s["node"]] = {"A1": abs_score(s), "W1": rel["W1"], "W2": rel["W2"]}
        val = [s for s in nodes if s["group"] == "VAL"]
        test = [s for s in nodes if s["group"] in m8.TEST_GROUPS]
        for det, grid in (("A1", ABS_GRID), ("W1", m8.RHO_GRID), ("W2", m8.RHO_GRID)):
            thr, nf, vag = select(val, sc, ev, det, grid)
            agg, _ = evaluate(test, sc, ev, {det: thr})
            for grp in m8.TEST_GROUPS:
                g = agg[(grp, det)]
                rows.append({"variant": name, "detector": det, "threshold": thr, "no_feasible": nf, "group": grp,
                             "val_detection_rate": vag["detection_rate"], **g, "provenance": PROV_SIM,
                             "train_source": m8.ts(det)})
    return pd.DataFrame(rows), bool(theta_eq)


def event_levels(nodes, ev):
    rows = []
    for s in nodes:
        if s["group"] not in m8.TEST_GROUPS:
            continue
        for t_c, t_e, excl in ev[s["node"]]:
            if excl:
                continue
            x = s["X"][max(0, t_c - 6):t_c + 1, 2]
            x = x[~np.isnan(x) & (x > 0)]
            rows.append({"node_id": s["node"], "group": s["group"], "t_c": t_c, "theta_crit": s["params"]["theta_crit"],
                         "theta60_true_tc": float(s["theta"][t_c, 2]), "x60_measured_tc": float(x[-1]) if len(x) else np.nan,
                         "provenance": PROV_SIM, "train_source": "-"})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- F: figures (Vietnamese labels)
def figures(real, m7_ex, m7_thr, ex8, ev8, sc8, aux8, thr8, sweep_test, model60):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "axes.labelsize": 7,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "pdf.fonttype": 42})
    W = 3.45
    cols = {"Soil20cm": "#4C72B0", "Soil40cm": "#DD8452", "Soil60cm": "#55A868"}
    lab = {"Soil20cm": "20 cm", "Soil40cm": "40 cm", "Soil60cm": "60 cm"}

    def save(fig, name):
        fig.tight_layout(pad=0.5)
        for ext in ("pdf", "png"):
            fig.savefig(os.path.join(OUT, f"{P}{name}.{ext}"), dpi=200)
        plt.close(fig)

    # 1. real data
    import matplotlib.dates as mdates
    fig, axes = plt.subplots(2, 1, figsize=(W, 3.0), sharey=True)
    for ax, (node, nd) in zip(axes, real.items()):
        t = nd["index"]
        ax.fill_between(t, 0, 1, where=nd["rbin"] > 0, transform=ax.get_xaxis_transform(), color="0.8", lw=0,
                        label="mưa")
        for j, d in enumerate(m7.SOIL):
            x = np.where(nd["labs"][:, j] == "CLEAN", nd["X"][:, j], np.nan)
            ax.plot(t, x, lw=0.7, color=cols[d], label=lab[d])
        ax.axvline(t[nd["n"] // 2], color="k", lw=0.7, ls="--")
        ax.set_ylabel(f"{node}: độ ẩm (%)")
        ax.set_ylim(0, 102)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
        ax.text(0.01, 0.04, "TRAIN", transform=ax.transAxes)
        ax.text(0.99, 0.04, "TEST", transform=ax.transAxes, ha="right")
    axes[0].legend(ncol=4, loc="lower center", bbox_to_anchor=(0.5, 1.0), frameon=False)
    save(fig, "fig_data")

    # 2. round one example (m12_7 SIM32)
    ex = m7_ex
    k0 = max(0, ex["n"] - 5 * 144)
    t = ex["index"][k0:]
    sc = m7.scores(ex, model60)
    fig, axes = plt.subplots(3, 1, figsize=(W, 3.6), sharex=True, gridspec_kw={"height_ratios": [1.5, 1, 1]})
    axes[0].plot(t, ex["X"][k0:, 2], color="k", lw=0.8, label="đo, 60 cm")
    axes[0].plot(t, sc["W2"][k0:], color="#55A868", lw=0.6, label="đo + dự báo 6 h")
    axes[0].plot(t, ex["theta"][k0:, 2], color="0.45", lw=0.8, ls="--", label="θ₆₀ thật")
    axes[0].axhline(ex["params"]["theta_crit"], color="#C44E52", lw=0.8, ls=":", label="θ_cr")
    axes[0].axhline(m7_thr["W1"], color="k", lw=0.6, ls="-.", label=f"ngưỡng chung = {m7_thr['W1']:g}")
    axes[0].set_ylabel("%")
    axes[0].legend(ncol=2, loc="center left", frameon=False)
    axes[1].plot(t, ex["tilt"][k0:], color="#C44E52", lw=0.6)
    axes[1].set_ylabel("nghiêng (°)")
    axes[2].plot(t, ex["D"][k0:], color="#8172B2", lw=0.8)
    axes[2].set_ylabel("D (mm)")
    tf = ex["index"][-1] + tb.GRID
    for ax in axes:
        ax.axvline(tf, color="r", lw=0.9)
        ax.axvline(tf - pd.Timedelta(hours=72), color="r", lw=0.6, ls="--")
    st = m7.episode_starts(m7.alarm(sc["W3"], m7_thr["W3"]))
    st = st[st >= k0]
    axes[1].plot(ex["index"][st], np.full(len(st), 0.9), "v", color="#C44E52", ms=4, transform=axes[1].get_xaxis_transform())
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    fig.align_ylabels(axes)
    save(fig, "fig_round1")

    # 3. round two example (m12_8 SIM5032)
    t_c, t_e, _ = next(e for e in ev8[ex8["node"]] if not e[2])
    k0, k1 = max(0, t_c - 5 * 144), min(t_e + 2 * 144, ex8["n"])
    t = ex8["index"][k0:k1]
    a = aux8[ex8["node"]]
    fig, axes = plt.subplots(2, 1, figsize=(W, 3.2), sharex=True, gridspec_kw={"height_ratios": [1.6, 1]})
    ax = axes[0]
    ax.plot(t, a["xt"][k0:k1], color="k", lw=0.8, label="x̃₆₀ (W1)")
    ax.plot(t, (a["xt"] + a["dhat"])[k0:k1], color="#55A868", lw=0.6, label="x̃₆₀ + Δ̂ (W2)")
    ax.plot(t, a["b"][k0:k1], color="0.55", lw=0.8, label="nền b(t)")
    for det, c in (("W1", "k"), ("W2", "#55A868")):
        ax.plot(t, (a["b"] + thr8[det])[k0:k1], color=c, lw=0.6, ls=":", label=f"b + ρ ({det}, ρ = {thr8[det]:g})")
    for k, (det, c) in enumerate((("W1", "k"), ("W2", "#55A868"))):
        st = m7.episode_starts(m7.alarm(sc8[ex8["node"]][det], thr8[det]))
        st = st[(st >= k0) & (st < k1)]
        ax.plot(ex8["index"][st], np.full(len(st), 0.05 + 0.08 * k), "v", color=c, ms=4, transform=ax.get_xaxis_transform())
    ax.set_ylabel("%")
    ax.legend(ncol=2, loc="upper left", frameon=False)
    axes[1].plot(t, ex8["theta"][k0:k1, 2], color="0.3", lw=0.8, label="θ₆₀ thật")
    axes[1].axhline(ex8["params"]["theta_crit"], color="#C44E52", lw=0.8, ls="--", label="θ_cr")
    axes[1].set_ylabel("%")
    axes[1].legend(loc="lower right", frameon=False)
    for s0, e0, _x in ev8[ex8["node"]]:
        if e0 > k0 and s0 < k1:
            for axx in axes:
                axx.axvspan(ex8["index"][max(s0, k0)], ex8["index"][min(e0, k1) - 1], color="#C44E52", alpha=0.12, lw=0)
    axes[1].xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    save(fig, "fig_round2")

    # 4. paired differences
    ev = pd.read_csv(os.path.join(M8_DIR, "m12_8_warning_events.csv"))
    fig, axes = plt.subplots(1, 2, figsize=(W, 1.7), sharey=True)
    for ax, grp in zip(axes, m8.TEST_GROUPS):
        d = paired_frame(ev, grp)["diff"].to_numpy()
        ax.hist(np.clip(d, -15, 15), bins=np.arange(-15.5, 16, 1), color="#55A868")
        ax.axvline(0, color="k", lw=0.7)
        ax.axvline(np.median(d), color="#C44E52", lw=1.0)
        ax.set_title(f"{grp.replace('_', '-')}: n = {len(d)}, TV {np.median(d):.1f} h".replace(".", ","))
        ax.set_xlabel("lead W2 − lead W1 (h)")
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    axes[0].set_ylabel("số sự kiện")
    save(fig, "fig_paired")

    # 5. threshold trade-off on VAL and TEST
    sv = pd.read_csv(os.path.join(M8_DIR, "m12_8_threshold_sweep_val.csv"))
    fig, axes = plt.subplots(1, 3, figsize=(7.1, 1.9), sharey=True)
    for ax, (split, df) in zip(axes, (("VAL", sv), ("TEST_IN", sweep_test), ("TEST_OUT", sweep_test))):
        for det, c in (("W1", "k"), ("W2", "#55A868")):
            x = df[(df["detector"] == det)] if split == "VAL" else df[(df["detector"] == det) & (df["split"] == split)]
            x = x.sort_values("threshold")
            ax.plot(100 * x["fa_time_frac"], x["detection_rate"], "-o", ms=1.5, lw=0.8, color=c, label=det)
            sel = x[x["threshold"] == thr8[det]]
            ax.plot(100 * sel["fa_time_frac"], sel["detection_rate"], "s", ms=4, mfc="none", color=c)
        ax.axvline(100 * m8.FA_TIME_MAX, color="0.6", lw=0.6, ls=":")
        ax.set_xlim(0, 15)
        ax.set_title(split.replace("_", "-"))
        ax.set_xlabel("thời gian báo giả (%)")
    axes[0].set_ylabel("tỷ lệ phát hiện")
    axes[0].legend(frameon=False, loc="lower right")
    save(fig, "fig_tradeoff")


# ----------------------------------------------------------------------------- main
def main():
    t_start = time.time()
    gates = []
    log(f"m12_9 start; plan commit {git('log', '-1', '--format=%h', '--', PLAN) or 'uncommitted'}; head {git('rev-parse', '--short', 'HEAD')}")
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    if not sha_ok:
        raise SystemExit("G1 FAIL")
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)
    with open(os.path.join(M7_DIR, "m12_7_sim_check.json"), encoding="utf-8") as f:
        nr_ok = json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"]
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if nr_ok else "FAIL",
                  "observed": {"sha256": obs, "noise_ranges_equal_m12_7": nr_ok}})
    os.makedirs(OUT, exist_ok=True)

    # ---- nodes: m12_8 set (V0), TRAIN for H and realism
    t0 = time.time()
    sims = m8.generate(m8.NODE_SETS, nr)
    write_csv(m7.sim_params_table(sims), "sim_params.csv")
    new = pd.read_csv(os.path.join(OUT, P + "sim_params.csv"), float_precision="round_trip")
    old = pd.read_csv(os.path.join(M8_DIR, "m12_8_sim_params.csv"), float_precision="round_trip")
    params_eq = list(new.columns) == list(old.columns) and len(new) == len(old) and all(new[c].equals(old[c]) for c in old.columns)
    log(f"generated {len(sims)} nodes in {time.time() - t0:.0f} s; params equal m12_8: {params_eq}")
    train = [s for s in sims if s["group"] == "TRAIN"]
    models, n_pairs = m7.fit_models([m7.pairs(s, m8.H6, np.ones(s["n"], dtype=bool))[:2] for s in train])
    model60 = models[2]
    log(f"H refit: n_pairs {n_pairs} (m12_8: {m8.M7_S1_PAIRS_6H})")

    # ---- A, B, C
    rdf, lvdf, risedf = realism_holdout(real, train)
    write_csv(rdf, "realism_holdout.csv")
    write_csv(lvdf, "levels.csv")
    write_csv(risedf, "rain_response.csv")
    pdf = pair_accounting(real)
    write_csv(pdf, "q1_pair_accounting.csv")
    ps = paired_stats()
    write_csv(ps, "paired_stats.csv")
    log("A, B, C written")

    # ---- D
    nontrain = [s for s in sims if s["group"] != "TRAIN"]
    ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in nontrain}
    sc, aux = {}, {}
    for s in nontrain:
        sc[s["node"]], aux[s["node"]] = m8.rel_scores(s, model60)
    val = [s for s in nontrain if s["group"] == "VAL"]
    test = [s for s in nontrain if s["group"] in m8.TEST_GROUPS]
    sweep = rho_sweep(test, sc, ev)
    write_csv(sweep, "rho_sweep_test.csv")
    wdf, wcheck = window_sensitivity(val, test, sc, ev)
    write_csv(wdf, "window_sensitivity.csv")
    with open(os.path.join(M8_DIR, "m12_8_gate_result.json"), encoding="utf-8") as f:
        g8 = json.load(f)
    m8_med = {grp: g8["verdict_Q2prime"]["W2_vs_W1"]["groups"][grp]["median_diff_h"] for grp in m8.TEST_GROUPS}
    repro = (wcheck["rho"] == (g8["thresholds"]["W1"], g8["thresholds"]["W2"])
             and all(abs(wcheck[g] - m8_med[g]) < 1e-9 for g in m8.TEST_GROUPS))
    log(f"D written; PRE = 24 h reproduces m12_8: {repro} ({wcheck})")

    # ---- E
    var_nodes = {"V0_full": nontrain}
    for name in ("V1_no_offset_no_reinstall", "V2_ideal_sensor"):
        t0 = time.time()
        var_nodes[name] = variant_nodes(name, nr)
        log(f"variant {name}: {len(var_nodes[name])} nodes in {time.time() - t0:.0f} s")
    adf, theta_eq = ablation(var_nodes, ev, model60)
    write_csv(adf, "ablation.csv")
    eldf = event_levels(nontrain, ev)
    write_csv(eldf, "event_levels.csv")
    log(f"E written; theta and D equal across variants: {theta_eq}")
    gates.append({"gate_id": "G2_REPRODUCE", "status": "PASS" if params_eq and n_pairs == m8.M7_S1_PAIRS_6H and repro and theta_eq else "FAIL",
                  "observed": {"params_equal_m12_8": params_eq, "n_pairs": n_pairs, "pre24_reproduces_m12_8": repro,
                               "theta_D_equal_across_variants": theta_eq}})

    # ---- F
    m7_ex = m7.simulate_node(32, m7.SEED_BASE, nr)
    with open(os.path.join(M7_DIR, "m12_7_warning_thresholds.json"), encoding="utf-8") as f:
        m7_thr = {d: v["threshold"] for d, v in json.load(f)["thresholds"].items()}
    ex8 = next(s for s in test if s["node"] == "SIM5032")
    figures(real, m7_ex, m7_thr, ex8, ev, sc, aux, {d: g8["thresholds"][d] for d in ("W1", "W2")}, sweep, model60)
    log("figures written")

    # ---- gates
    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    gates.append({"gate_id": "G3_PYTEST_AND_SMOKE", "status": "PASS" if py.returncode == 0 and sm.returncode == 0 else "FAIL",
                  "observed": f"pytest exit {py.returncode}; smoke exit {sm.returncode}"})
    changed = set(git("diff", "--name-only", BASE).splitlines()) | set(git("ls-files", "--others", "--exclude-standard").splitlines())
    unexpected = sorted(p_ for p_ in changed if p_ and "m12_9" not in p_ and p_ not in PREEXISTING_UNTRACKED)
    gates.append({"gate_id": "G5_ONLY_NEW_M12_9_FILES", "status": "PASS" if not unexpected else "FAIL",
                  "observed": {"base": BASE, "unexpected": unexpected, "preexisting_untracked_ignored": sorted(PREEXISTING_UNTRACKED)}})
    bad = []
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f))
            if "provenance" not in d.columns or "train_source" not in d.columns or d["provenance"].isna().any():
                bad.append(f)
    gates.append({"gate_id": "G6_PROVENANCE", "status": "PASS" if not bad else "FAIL", "observed": bad or "ok"})
    overall = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_9", "posthoc": True, "overall_status": overall, "gates": gates}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "scipy", "matplotlib")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    log(f"m12_9 done: {overall}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
    dst = "artifacts/results/m12_9"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(OUT)):
        if not f.endswith(".parquet"):
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["full"], required=True)
    ap.parse_args()
    main()
