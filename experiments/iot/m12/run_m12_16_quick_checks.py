"""m12_16: quick post-hoc checks for the round-2 review (M5, M6): is the earlier W2 only the positive bias of Delta^
(Q16a), forecast MAE on the wetting phase (Q16b), threshold-free detection vs false-alarm curves (Q16c).

Plan: artifacts/decisions/m12_16_plan.md; deviations: artifacts/decisions/m12_16_deviations.md.
Every analysis here was set after the results were seen and is descriptive only; nothing here changes a threshold,
model or verdict of m12_8 - m12_15. Nodes, fits, scores, thresholds, scoring and the Q2' rule are imported unchanged
from run_m12_8, run_m12_11 and run_m12_15 (and through them m12_7, m12_9, m12_10). Virtual nodes, events and alarms
are SIMULATED_SENSOR; the GPM rain is HISTORICAL_REMOTE_SENSING; noise ranges come from the TRAIN half of Pukrongta
(THIRD_PARTY_SENSOR). Nothing is evaluated on the Pukrongta TEST half.

Run from the repo root:
    python experiments/iot/m12/run_m12_16_quick_checks.py --stage dev --out <dir>   # dev seeds 9000+i, years 2017-2018
    python experiments/iot/m12/run_m12_16_quick_checks.py --stage g4               # dev twice, compare (G4)
    python experiments/iot/m12/run_m12_16_quick_checks.py --stage full             # official run
    python experiments/iot/m12/run_m12_16_quick_checks.py --mirror                 # copy to artifacts/ and reports/
Writes results/m12_16/. Experimental prototype; no operational claim. Every lead time, detection rate and false alarm
is measured on simulated scenarios only.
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
from scipy import stats

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_15_deep_baselines as m15  # noqa: E402  (fit_tabular, seed_label, holm; unchanged)

m11 = m15.m11  # run_m12_11 (nodes, fit_all, scores, select_thresholds, compare; unchanged)
m10, m7, m8, m9 = m11.m10, m11.m7, m11.m8, m11.m9
tb = m7.tb
SCRIPT = "experiments/iot/m12/run_m12_16_quick_checks.py"
OUT = "results/m12_16"
DEV_OUT = "results/m12_16_dev"
P = "m12_16_"
PLAN = "artifacts/decisions/m12_16_plan.md"
DEV = "artifacts/decisions/m12_16_deviations.md"
M8_DIR, M11_DIR, M15_DIR = "artifacts/results/m12_8", "artifacts/results/m12_11", "artifacts/results/m12_15"
PROV_SIM = m10.PROV_SIM
RS_GPM, RS_MARKOV = m10.RS_GPM, m10.RS_MARKOV
RS = {"B-MK": RS_MARKOV, "B-GPM": RS_GPM}
H6 = m11.H6
TEST_GROUPS = m8.TEST_GROUPS
# Q16a (plan section 1): (context, W2 detector, W1s detector, Delta^ key of the W2 model)
BIAS = [("B-MK", "W2", "W1s", "dhat"), ("B-GPM", "W2_G_HGB", "W1s_G_HGB", "G_HGB"),
        ("B-GPM", "W2_M_HGB", "W1s_M_HGB", "M_HGB")]
EXPLAIN_LEAD_H, EXPLAIN_DET, EXPLAIN_FA = 0.5, 0.05, 0.1
# Q16b (plan section 2)
WET_MIN = 1.0  # theta60(t + 6 h) - theta60(t) >= 1 point
MIN_WET_PAIRS = 5
Q16B = [("P0", "-"), ("P1", "-"), ("Ridge", "G"), ("RF", "G"), ("HGB", "G"), ("XGB", "G"), ("LGBM", "G"),
        ("HGB-L1", "G"), ("MLP", "G"), ("HGB", "M")]
G1_TAB = ["XGB", "LGBM", "HGB-L1", "MLP"]
# Q16c (plan section 3)
CURVES = {"B-GPM": ["W1", "W2_G_HGB", "W2_M_HGB", "W2b"], "B-MK": ["W1", "W2"]}
PAUC_PAIRS = {"B-GPM": [("W2_G_HGB", "W1"), ("W2_M_HGB", "W1")], "B-MK": [("W2", "W1")]}
FA_PAUC_MAX = 1.0
FA_LEVELS = [0.25, 0.5, 1.0]
RHO_GRID = m8.RHO_GRID
N_BOOT, BOOT_SEED = m8.N_BOOT, m8.BOOT_SEED
# G2 (plan section 5): m12_8 detections (detected/evaluable) at the m12_8 thresholds
M8_COUNTS = {("TEST_IN", "W1"): (35, 47), ("TEST_IN", "W2"): (37, 47), ("TEST_OUT", "W1"): (35, 45),
             ("TEST_OUT", "W2"): (37, 45)}
G1_DETECTORS = ["W1", "W2b", "W2_G_HGB", "W2_M_HGB"]
WARNING_GATES = {"m12_10": "artifacts/results/m12_10/m12_10_gate_result.json",
                 "m12_11": "artifacts/results/m12_11/m12_11_gate_result.json",
                 "m12_12": "artifacts/results/m12_12/m12_12_gate_result.json",
                 "m12_13": "artifacts/results/m12_13/m12_13_gate_result.json",
                 "m12_14": "results/m12_14/m12_14_gate_result.json",
                 "m12_15": "artifacts/results/m12_15/m12_15_gate_result.json"}
G4_ATOL = 1e-12  # RF of m12_11 has n_jobs=-1: tree sums in thread order differ by ~1 ulp (D20)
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


def sha256_lf(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def frames_equal(a, b, atol=0.0):
    """NaN-aware: strings exactly, numbers within atol; returns (equal, max abs numeric diff)."""
    if list(a.columns) != list(b.columns) or len(a) != len(b):
        return False, np.inf
    ok, dmax = True, 0.0
    for c in a.columns:
        x, y = a[c], b[c]
        if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
            xv, yv = x.to_numpy(float), y.to_numpy(float)
            nan = np.isnan(xv) | np.isnan(yv)
            if not (np.isnan(xv) == np.isnan(yv)).all():
                return False, np.inf
            d = float(np.max(np.abs(xv[~nan] - yv[~nan]))) if (~nan).any() else 0.0
            dmax = max(dmax, d)
            ok &= d <= atol
        else:
            ok &= x.astype(str).tolist() == y.astype(str).tolist()
    return bool(ok), dmax


# ----------------------------------------------------------------------------- evaluation helpers
def evaluate(nodes, sc, ev, thr, dets):
    """m8.run_rel / m8.aggregate_rel (unchanged) at fixed thresholds, per TEST group."""
    ev_by, agg, rows = {}, {}, []
    for grp in TEST_GROUPS:
        ns = [s for s in nodes if s["group"] == grp]
        for det in dets:
            er, nrows = m8.run_rel(ns, sc, ev, det, thr[det])
            ev_by[(grp, det)], agg[(grp, det)] = er, m8.aggregate_rel(er, nrows)
            rows += [{**r, "detector": det, "threshold": thr[det]} for r in er]
    return ev_by, agg, pd.DataFrame(rows)


def mean_dhat(val, sc, aux, w2, key):
    """Plan section 1: mean Delta^ of the W2 model over every VAL bin where the W2 score is defined (D2); the mean over
    every bin with a Delta^ is kept for the record."""
    on, all_ = [], []
    for s in val:
        dh = aux[s["node"]]["dhat"] if key == "dhat" else aux[s["node"]]["dhats"][key]
        on.append(dh[np.isfinite(sc[s["node"]][w2])])
        all_.append(dh[np.isfinite(dh)])
    on, all_ = np.concatenate(on), np.concatenate(all_)
    return float(on.mean()), {"n_bins": int(len(on)), "mean_dhat_where_dhat_defined": float(all_.mean()),
                              "n_bins_dhat_defined": int(len(all_))}


def bias_label(med_s, med_1, det_d, fa_d):
    """Plan section 1 (fixed before the run; D3 for the reading of 'at least half')."""
    if med_s is None:
        return "NOT_EVALUABLE"
    if abs(med_s) <= EXPLAIN_LEAD_H and abs(det_d) <= EXPLAIN_DET and abs(fa_d) <= EXPLAIN_FA:
        return "BIAS_EXPLAINS"
    if med_1 is not None and abs(med_s) <= 0.5 * abs(med_1):
        return "BIAS_PARTIAL"
    return "NOT_BIAS"


def bias_rows(ctx, w2, w1s, ev_by, agg, ev_df, thr, mu):
    v_s = m11.compare(ev_by, agg, w2, w1s)
    v_1 = m11.compare(ev_by, agg, w2, "W1")
    rows = []
    for grp in TEST_GROUPS:
        gs, g1 = v_s["groups"][grp], v_1["groups"][grp]
        a, b, c = agg[(grp, w2)], agg[(grp, w1s)], agg[(grp, "W1")]
        j = m9.paired_frame(ev_df, grp, w2, w1s)
        ci_node = list(m9.cluster_boot(j)) if len(j) else [None, None]
        det_d, fa_d = a["detection_rate"] - b["detection_rate"], a["fa_per_30d"] - b["fa_per_30d"]
        rows.append({"context": ctx, "group": grp, "detector_a": w2, "detector_b": w1s, "threshold_a": thr[w2],
                     "threshold_b": thr[w1s], "threshold_w1": thr["W1"], "mu_dhat_val": mu,
                     "n_paired": gs["n_paired"], "median_diff_h": gs["median_diff_h"],
                     "ci95_event_lo_h": gs["ci95_h"][0], "ci95_event_hi_h": gs["ci95_h"][1],
                     "ci95_node_lo_h": ci_node[0], "ci95_node_hi_h": ci_node[1],
                     "detection_rate_a": a["detection_rate"], "detection_rate_b": b["detection_rate"],
                     "detection_rate_w1": c["detection_rate"], "n_detected_a": a["n_detected"],
                     "n_detected_b": b["n_detected"], "n_events": a["n_events"],
                     "lead_h_median_a": a["lead_h_median"], "lead_h_median_b": b["lead_h_median"],
                     "fa_per_30d_a": a["fa_per_30d"], "fa_per_30d_b": b["fa_per_30d"], "fa_per_30d_w1": c["fa_per_30d"],
                     "fa_time_frac_a": a["fa_time_frac"], "fa_time_frac_b": b["fa_time_frac"],
                     "fa_time_frac_w1": c["fa_time_frac"], "diff_detection_rate": det_d, "diff_fa_per_30d": fa_d,
                     "n_paired_vs_w1": g1["n_paired"], "median_diff_vs_w1_h": g1["median_diff_h"],
                     "q2p_verdict_vs_w1s": v_s["verdict"], "q2p_verdict_vs_w1": v_1["verdict"],
                     "label": bias_label(gs["median_diff_h"], g1["median_diff_h"], det_d, fa_d),
                     "role": "answers_q16a" if ctx == "B-MK" else "reported_alongside",
                     "provenance": PROV_SIM, "rain_source": RS[ctx]})
    return rows


# ----------------------------------------------------------------------------- Q16b
def wet_errors(test, tab):
    """Per node x forecaster x subset (all / wetting / rest): sum |error| at 60 cm, 6 h, on the m7.pair_t pairs, with the
    forecasts of m11.forecast_mae; wetting = true theta60 rises >= 1 point over the 6 h (plan section 2)."""
    rows = []
    for s in test:
        t = m7.pair_t(s, H6, np.ones(s["n"], dtype=bool))
        if not len(t):
            continue
        X = s["X"]
        x0, y = X[t, 2], X[t + H6, 2]
        wet = s["theta"][t + H6, 2] - s["theta"][t, 2] >= WET_MIN
        preds = {("P0", "-"): x0, ("P1", "-"): np.clip(x0 + H6 * (x0 - X[t - 6, 2]) / 6, 0, 100)}
        for name, src in Q16B[2:]:
            preds[(name, src)] = np.clip(x0 + tab[(src, name, m15.seed_label(name))].predict(s["F"][t]), 0, 100)
        for (name, src), v in preds.items():
            e = np.abs(y - v)
            for sub, msk in (("all", np.ones(len(e), dtype=bool)), ("wetting", wet), ("rest", ~wet)):
                rows.append({"node_id": s["node"], "group": s["group"], "predictor": name, "train_source": src,
                             "subset": sub, "n_pairs": int(msk.sum()), "sum_abs_err": float(e[msk].sum()),
                             "mae": float(e[msk].mean()) if msk.any() else np.nan})
    return pd.DataFrame(rows)


def wet_tables(ne):
    rows = []
    for gname, gl in (("TEST_IN", ["TEST_IN"]), ("TEST_OUT", ["TEST_OUT"]), ("ALL", list(TEST_GROUPS))):
        x = ne[ne["group"].isin(gl)]
        n_all = x[(x["predictor"] == "P0") & (x["subset"] == "all")]["n_pairs"].sum()
        for (name, src) in Q16B:
            for sub in ("all", "wetting", "rest"):
                y = x[(x["predictor"] == name) & (x["train_source"] == src) & (x["subset"] == sub)]
                p0 = x[(x["predictor"] == "P0") & (x["subset"] == sub)]
                n = int(y["n_pairs"].sum())
                mae = y["sum_abs_err"].sum() / n if n else np.nan
                rows.append({"group": gname, "predictor": name, "train_source": src, "subset": sub, "n_nodes": len(y),
                             "n_nodes_with_pairs": int((y["n_pairs"] > 0).sum()), "n_pairs": n,
                             "share_of_pairs": n / n_all if n_all else np.nan, "mae_pairs": mae,
                             "mae_node_median": float(y["mae"].median()),
                             "diff_mae_pairs_vs_p0": mae - p0["sum_abs_err"].sum() / p0["n_pairs"].sum() if n else np.nan,
                             "provenance": PROV_SIM, "rain_source": RS_GPM})
    return pd.DataFrame(rows)


def wet_tests(ne):
    """Wilcoxon signed-rank, two-sided, on per-node wetting MAE (model - P0), nodes with >= 5 wetting pairs, both TEST
    groups; Holm over the 9 tests; labels as m12_15 addendum 1."""
    w = ne[ne["subset"] == "wetting"].copy()
    keep = w[(w["predictor"] == "P0") & (w["n_pairs"] >= MIN_WET_PAIRS)]["node_id"]
    w = w[w["node_id"].isin(keep)]
    p0 = w[w["predictor"] == "P0"].set_index("node_id")["mae"]
    rows = []
    for name, src in Q16B[1:]:
        m = w[(w["predictor"] == name) & (w["train_source"] == src)].set_index("node_id")["mae"].loc[p0.index]
        d = (m - p0).to_numpy()
        r = stats.wilcoxon(d, alternative="two-sided")
        rows.append({"predictor": name, "train_source": src, "subset": "wetting", "group": "ALL", "n_nodes": len(d),
                     "min_wet_pairs": MIN_WET_PAIRS, "median_node_diff_vs_p0": float(np.median(d)),
                     "statistic": float(r.statistic), "p_value": float(r.pvalue)})
    adj = m15.holm([r["p_value"] for r in rows])
    for r, a in zip(rows, adj):
        r["p_holm"] = float(a)
        r["n_tests_holm"] = len(rows)
        r["label"] = ("BETTER_THAN_P0" if a < 0.05 and r["median_node_diff_vs_p0"] < 0 else
                      "WORSE_THAN_P0" if a < 0.05 and r["median_node_diff_vs_p0"] > 0 else "NO_DIFFERENCE")
        r.update(provenance=PROV_SIM, rain_source=RS_GPM)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- Q16c
def sweep(nodes, sc, ev, det):
    """m8.run_rel / m8.aggregate_rel over m8.RHO_GRID; per node (n evaluable events, n detected, n FA, days) for the
    node bootstrap."""
    curve, arr = [], np.zeros((len(nodes), len(RHO_GRID), 4))
    for k, rho in enumerate(RHO_GRID):
        er, nrows = m8.run_rel(nodes, sc, ev, det, float(rho))
        curve.append({"threshold": float(rho), **m8.aggregate_rel(er, nrows)})
        for i, (s, nr_) in enumerate(zip(nodes, nrows)):
            assert nr_["node_id"] == s["node"]
            e = [r for r in er if r["node_id"] == s["node"] and not r["excluded"]]
            arr[i, k] = (len(e), sum(r["detected"] for r in e), nr_["n_fa"], nr_["days"])
    tot = arr.sum(axis=0)
    for k, c in enumerate(curve):  # the bootstrap sums give the pooled curve
        assert c["n_events"] == tot[k, 0] and c["n_detected"] == tot[k, 1]
        assert abs(c["fa_per_30d"] - tot[k, 2] / tot[k, 3] * 30) < 1e-9
    return curve, arr


def pauc(fa, det, fmax=FA_PAUC_MAX):
    """Partial area under detection rate vs FA/30 d on [0, fmax], divided by fmax (plan section 3, D5): the largest
    detection at each FA level, the running maximum in FA order, the point (0, 0) (no alarm), linear interpolation, flat
    after the last point."""
    fa, det = np.asarray(fa, float), np.asarray(det, float)
    if np.isnan(det).any():
        return np.nan
    u = np.unique(fa)
    y = np.maximum.accumulate(np.array([det[fa == v].max() for v in u]))
    x = u
    if x[0] > 0:
        x, y = np.r_[0.0, x], np.r_[0.0, y]
    y_end = float(np.interp(fmax, x, y))
    keep = x < fmax
    x, y = np.r_[x[keep], fmax], np.r_[y[keep], y_end]
    return float(np.trapezoid(y, x) / fmax)


def curve_rates(S):
    """S[..., rho, (events, detected, fa, days)] -> detection rate, FA/30 d."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return S[..., 1] / S[..., 0], S[..., 2] / S[..., 3] * 30


def pauc_diff(arr_a, arr_b):
    """W2 - W1 pAUC; node bootstrap (2000, rng(17)), both curves recomputed on the same resampled nodes (D6)."""
    da, fa_a = curve_rates(arr_a.sum(0))
    db, fa_b = curve_rates(arr_b.sum(0))
    point = pauc(fa_a, da) - pauc(fa_b, db)
    rng = np.random.default_rng(BOOT_SEED)
    ix = rng.integers(0, len(arr_a), (N_BOOT, len(arr_a)))
    Da, Fa = curve_rates(arr_a[ix].sum(1))
    Db, Fb = curve_rates(arr_b[ix].sum(1))
    d = np.array([pauc(Fa[i], Da[i]) - pauc(Fb[i], Db[i]) for i in range(N_BOOT)])
    lo, hi = np.nanpercentile(d, [2.5, 97.5])
    lab = "W2_DOMINATES" if lo > 0 else "W1_DOMINATES" if hi < 0 else "NO_DIFFERENCE"
    return {"diff_pauc": point, "ci95_lo": float(lo), "ci95_hi": float(hi), "n_boot": N_BOOT,
            "n_boot_nan": int(np.isnan(d).sum()), "label": lab}


def fixed_fa(curve):
    """Smallest rho on the grid with FA/30 d <= level (plan section 3)."""
    out = []
    for lv in FA_LEVELS:
        c = next((c for c in curve if c["fa_per_30d"] <= lv), None)
        out.append({"fa_level_per_30d": lv, "threshold": c["threshold"] if c else np.nan,
                    "detection_rate": c["detection_rate"] if c else np.nan,
                    "lead_h_median": c["lead_h_median"] if c else np.nan,
                    "fa_per_30d": c["fa_per_30d"] if c else np.nan})
    return out


def figure(curves, thr_sel):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 7, "axes.labelsize": 7,
                         "xtick.labelsize": 7, "ytick.labelsize": 7, "pdf.fonttype": 42})
    style = {"W1": ("k", "W1 (đo)"), "W2_G_HGB": ("#55A868", "W2, HGB mưa GPM"),
             "W2_M_HGB": ("#8172B2", "W2, HGB mưa Markov")}
    fig, axes = plt.subplots(1, 2, figsize=(3.45, 2.1), sharey=True)
    for ax, grp in zip(axes, TEST_GROUPS):
        for det, (col, lab) in style.items():
            c = pd.DataFrame(curves[("B-GPM", grp, det)])
            ax.plot(c["fa_per_30d"], c["detection_rate"], "-", lw=0.9, color=col, label=lab)
            sel = c[c["threshold"] == thr_sel[det]]
            ax.plot(sel["fa_per_30d"], sel["detection_rate"], "s", ms=3.5, mfc="none", color=col)
        ax.axvline(FA_PAUC_MAX, color="0.6", lw=0.6, ls=":")
        ax.set_xlim(0, 2)
        ax.set_ylim(0, 1)
        ax.set_title("TEST-in" if grp == "TEST_IN" else "TEST-out")
        ax.set_xlabel("báo giả (đợt/30 ngày)")
    axes[0].set_ylabel("tỷ lệ phát hiện")
    axes[1].legend(frameon=False, loc="lower right", handlelength=1.2)
    fig.tight_layout(pad=0.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(OUT, f"{P}fig_tradeoff.{ext}"), dpi=200)
    plt.close(fig)


# ----------------------------------------------------------------------------- section 4
def warning_comparisons():
    """Number of warning comparisons (Q2' rule) recorded in the m12_10 - m12_15 gate files (plan section 4)."""
    out = {}
    for m, p in WARNING_GATES.items():
        if not os.path.exists(p):
            out[m] = {"file": p, "n": None}
            continue
        with open(p, encoding="utf-8") as f:
            g = json.load(f)
        if "verdicts_all" in g:
            n, roles = sum(len(v) for v in g["verdicts_all"].values()), {}
        elif "verdicts" in g:
            n = len(g["verdicts"])
            roles = pd.Series([v.get("role") for v in g["verdicts"].values()]).value_counts().to_dict()
        else:
            n, roles = sum(1 for k in g if k.startswith("q2p_")), {}
        out[m] = {"file": p, "n": n, "roles": roles}
    out["total"] = sum(v["n"] or 0 for v in out.values())
    return out


# ----------------------------------------------------------------------------- main
def main(stage, out=None):
    global OUT
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    dev = stage == "dev"
    t_start = time.time()
    gates = []
    commits = {"plan": git("log", "-1", "--format=%h", "--", PLAN),
               "deviations": git("log", "-1", "--format=%h", "--", DEV) or "uncommitted",
               "head": git("rev-parse", "--short", "HEAD")}
    log(f"m12_16 start; stage {stage}; commits {json.dumps(commits)}")
    m7.forecast_eval = m8.forbidden  # G3: no evaluation on the Pukrongta TEST half

    # ---- inputs (as m12_11)
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    gpm, _, gpm_ok = m10.load_gpm()
    if not dev:
        gnew, _, new_ok = m11.load_gpm_new()
        gpm = {s: pd.concat([gnew[s], gpm[s]]).sort_index() for s in m11.SITES}
    else:
        new_ok = True
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)  # TRAIN half only (m12_7 D6)
    del real
    with open(m10.M7_SIM_CHECK, encoding="utf-8") as f:
        nr_ok = json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"]
    if not (sha_ok and gpm_ok and new_ok and nr_ok):
        raise SystemExit(f"inputs differ: pukrongta {sha_ok}, gpm {gpm_ok} {new_ok}, noise ranges {nr_ok}")
    log(f"inputs ok (Pukrongta SHA256, GPM, noise ranges equal m12_7)")

    # ---- B-MK nodes and H (m12_8)
    t0 = time.time()
    sims = m8.generate(m8.DEV_SETS if dev else m8.NODE_SETS, nr)
    ev_mk = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in sims
             if s["group"] != "TRAIN"}
    s1 = [s for s in sims if s["group"] == "TRAIN"]
    val_mk = [s for s in sims if s["group"] == "VAL"]
    test_mk = [s for s in sims if s["group"] in TEST_GROUPS]
    models_mk, n_pairs_mk = m7.fit_models([m7.pairs(s, H6, np.ones(s["n"], dtype=bool))[:2] for s in s1])
    model60 = models_mk[2]
    log(f"B-MK: {len(sims)} nodes, H(S1) fitted on {n_pairs_mk} pairs in {time.time() - t0:.0f} s")

    # ---- B-GPM nodes and forecasters (m12_11, m12_15)
    t0 = time.time()
    sets, years = (m11.DEV_SETS, m11.DEV_YEARS) if dev else (m11.NODE_SETS, m11.YEARS)
    wdf = m11.rain_windows(sets, years, m11.PREFIX)
    wins = {r["node_id"]: r for r in wdf.to_dict("records")}
    nodes = m11.generate(sets, nr, wins, gpm)
    train_g = [s for s in nodes if s["set"] == "TRAIN_G"]
    val_g = [s for s in nodes if s["set"] == "VAL"]
    test_g = [s for s in nodes if s["set"] in TEST_GROUPS]
    ev_g = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in val_g + test_g}
    train_m = [m8.make_node(i, 3000, nr) for i in range(24)]
    tab, m11_models, n_pairs_g = m15.fit_tabular({"M": train_m, "G": train_g}, [])
    log(f"models fitted: B-GPM {len(nodes)} nodes, pairs {json.dumps(n_pairs_g)}, in {time.time() - t0:.0f} s")

    # ---- VAL: thresholds and mu (G3: before TEST)
    sc_mk, aux_mk, sc_g, aux_g = {}, {}, {}, {}
    for s in val_mk:
        sc_mk[s["node"]], aux_mk[s["node"]] = m8.rel_scores(s, model60)
    thr_mk_full, _ = m8.select_thresholds(val_mk, sc_mk, ev_mk)
    for s in val_g:
        sc_g[s["node"]], aux_g[s["node"]] = m11.scores(s, m11_models)
    thr_g_full, _ = m11.select_thresholds(val_g, sc_g, ev_g)
    thr = {"B-MK": {d: v["threshold"] for d, v in thr_mk_full.items()},
           "B-GPM": {d: v["threshold"] for d, v in thr_g_full.items()}}
    mu, mu_info = {}, {}
    for ctx, w2, w1s, key in BIAS:
        v, sc_, aux_ = (val_mk, sc_mk, aux_mk) if ctx == "B-MK" else (val_g, sc_g, aux_g)
        mu[(ctx, w2)], mu_info[f"{ctx}:{w2}"] = mean_dhat(v, sc_, aux_, w2, key)
        thr[ctx][w1s] = thr[ctx][w2] - mu[(ctx, w2)]  # real-valued, not rounded
        mu_info[f"{ctx}:{w2}"].update(mu=mu[(ctx, w2)], rho_w2=thr[ctx][w2], rho_w1s=thr[ctx][w1s])
    log(f"mu written (VAL only, G3 checkpoint): {json.dumps(mu_info)}")
    log(f"thresholds (VAL): {json.dumps(thr)}")

    # ---- TEST
    log("TEST evaluation starts")
    for s in test_mk:
        sc_mk[s["node"]], aux_mk[s["node"]] = m8.rel_scores(s, model60)
    for s in test_g:
        sc_g[s["node"]], aux_g[s["node"]] = m11.scores(s, m11_models)
    for ctx, w2, w1s, _k in BIAS:  # W1s = the W1 score (x~ - b) at the threshold rho_W2 - mu
        for sc_ in (sc_mk if ctx == "B-MK" else sc_g).values():
            sc_[w1s] = sc_["W1"]
    dets_mk = ["W1", "W2", "W2b", "W1s"]
    dets_g = ["W1", "W2b", "W2_G_HGB", "W2_M_HGB", "W1s_G_HGB", "W1s_M_HGB"]
    ev_by_mk, agg_mk, evdf_mk = evaluate(test_mk, sc_mk, ev_mk, thr["B-MK"], dets_mk)
    ev_by_g, agg_g, evdf_g = evaluate(test_g, sc_g, ev_g, thr["B-GPM"], dets_g)

    ne = wet_errors(test_g, tab)
    wmae = wet_tables(ne)

    # ---- G1, G2 (official nodes only)
    if dev:
        gates.append({"gate_id": "G1_REPRODUCE_B_GPM", "status": "NOT_APPLICABLE", "observed": "dev nodes"})
        gates.append({"gate_id": "G2_REPRODUCE_B_MK", "status": "NOT_APPLICABLE", "observed": "dev nodes"})
    else:
        with open(os.path.join(M11_DIR, "m12_11_thresholds.json"), encoding="utf-8") as f:
            thr11 = {d: v["threshold"] for d, v in json.load(f)["thresholds"].items()}
        thr_ok = all(thr["B-GPM"][d] == v for d, v in thr11.items())
        ref = pd.read_csv(os.path.join(M11_DIR, "m12_11_warning_events.csv"), keep_default_na=False, na_values=[""], float_precision="round_trip")
        cols = ["node_id", "group", "seed", "failed", "t_c", "t_e", "excluded", "detected", "lead_h", "episode_start",
                "detector", "threshold"]
        ev_eq = {}
        for det in G1_DETECTORS:
            a = evdf_g[evdf_g["detector"] == det][cols].reset_index(drop=True)
            b = ref[ref["detector"] == det][cols].reset_index(drop=True)
            ev_eq[det] = frames_equal(a, b)[0]
        m11_mae = pd.read_csv(os.path.join(M11_DIR, "m12_11_forecast_mae.csv"), keep_default_na=False, na_values=[""], float_precision="round_trip")
        mae_d = {}
        for grp in TEST_GROUPS:
            x = ne[(ne["group"] == grp) & (ne["subset"] == "all")]
            for name, src in (("P0", "-"), ("HGB", "M"), ("HGB", "G")):
                y = x[(x["predictor"] == name) & (x["train_source"] == src)]
                r = m11_mae[(m11_mae["group"] == grp) & (m11_mae["predictor"] == ("P0" if name == "P0" else "H"))
                            & (m11_mae["train_source"] == src) & (m11_mae["model"] == ("-" if name == "P0" else name))
                            & (m11_mae["subset"] == "all")].iloc[0]
                mae_d[f"{grp}:{name}_{src}"] = [abs(y["sum_abs_err"].sum() / y["n_pairs"].sum() - r["mae"]),
                                                int(y["n_pairs"].sum()) == int(r["n_pairs"])]
        mc = pd.read_csv(os.path.join(M15_DIR, "m12_15_model_comparison.csv"), float_precision="round_trip")
        for name in G1_TAB:
            for gname in ("TEST_IN", "TEST_OUT", "ALL"):
                y = wmae[(wmae["group"] == gname) & (wmae["predictor"] == name) & (wmae["train_source"] == "G")
                         & (wmae["subset"] == "all")].iloc[0]
                r = mc[(mc["predictor"] == name) & (mc["train_source"] == "G") & (mc["group"] == gname)].iloc[0]
                mae_d[f"{gname}:{name}_G"] = [abs(y["mae_pairs"] - r["mae_pairs"]), True]
        mae_ok = all(ok and d <= (1e-6 if k.endswith("MLP_G") else 1e-9) for k, (d, ok) in mae_d.items())
        g1 = thr_ok and all(ev_eq.values()) and mae_ok
        gates.append({"gate_id": "G1_REPRODUCE_B_GPM", "status": "PASS" if g1 else "FAIL",
                      "observed": {"thresholds_equal_m12_11": thr_ok, "warning_events_equal_m12_11": ev_eq,
                                   "mae_abs_diff_and_n_pairs_equal": mae_d,
                                   "tolerance": {"default": 1e-9, "MLP": 1e-6}}})
        with open(os.path.join(M8_DIR, "m12_8_warning_thresholds.json"), encoding="utf-8") as f:
            thr8 = {d: v["threshold"] for d, v in json.load(f)["thresholds"].items()}
        with open(os.path.join(M8_DIR, "m12_8_gate_result.json"), encoding="utf-8") as f:
            q8 = json.load(f)["verdict_Q2prime"]["W2_vs_W1"]["groups"]
        counts = {f"{g}:{d}": [agg_mk[(g, d)]["n_detected"], agg_mk[(g, d)]["n_events"]] for g, d in M8_COUNTS}
        counts_ok = all(tuple(counts[f"{g}:{d}"]) == v for (g, d), v in M8_COUNTS.items())
        v8 = m11.compare(ev_by_mk, agg_mk, "W2", "W1")["groups"]
        med = {g: [v8[g]["median_diff_h"], q8[g]["median_diff_h"]] for g in TEST_GROUPS}
        med_ok = all(v8[g]["median_diff_h"] == q8[g]["median_diff_h"] and v8[g]["n_paired"] == q8[g]["n_paired"]
                     for g in TEST_GROUPS)
        thr8_ok = all(thr["B-MK"][d] == v for d, v in thr8.items())
        g2 = counts_ok and med_ok and thr8_ok and n_pairs_mk == m8.M7_S1_PAIRS_6H
        gates.append({"gate_id": "G2_REPRODUCE_B_MK", "status": "PASS" if g2 else "FAIL",
                      "observed": {"detected_of_evaluable": counts, "expected": {f"{g}:{d}": list(v) for (g, d), v in
                                                                                 M8_COUNTS.items()},
                                   "paired_median_w2_minus_w1_h": med, "thresholds_equal_m12_8": thr8_ok,
                                   "h_s1_pairs": n_pairs_mk}})
        log(f"G1 {gates[0]['status']}; G2 {gates[1]['status']}")
        if not (g1 and g2):  # plan section 5: stop before any Q16 table
            log("reproduction failed: stop (plan section 5)")
            write_text(os.path.join(OUT, P + "gate_result.json"),
                       json.dumps({"task": "m12_16", "stage": stage, "overall_status": "FAIL", "commits": commits,
                                   "gates": gates}, indent=2, default=str) + "\n")
            write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
            raise SystemExit("G1/G2 FAIL")

    # ---- Q16a
    brows = []
    for ctx, w2, w1s, _k in BIAS:
        e, a, d = (ev_by_mk, agg_mk, evdf_mk) if ctx == "B-MK" else (ev_by_g, agg_g, evdf_g)
        brows += bias_rows(ctx, w2, w1s, e, a, d, thr[ctx], mu[(ctx, w2)])
    bias = pd.DataFrame(brows)
    write_csv(bias, "bias_check.csv")
    log(f"Q16a: {json.dumps({f'{r.context}:{r.detector_a}:{r.group}': [r.median_diff_h, r.label] for r in bias.itertuples()})}")

    # ---- Q16b
    wtest = wet_tests(ne)
    write_csv(wmae, "wetting_mae.csv")
    write_csv(wtest, "wetting_tests.csv")
    log(f"Q16b: {json.dumps({f'{r.predictor}_{r.train_source}': [round(r.p_holm, 4), r.label] for r in wtest.itertuples()})}")

    # ---- Q16c
    curves, arrs, crow, prow, frow = {}, {}, [], [], []
    for ctx, dets in CURVES.items():
        tn, sc_, ev_ = (test_mk, sc_mk, ev_mk) if ctx == "B-MK" else (test_g, sc_g, ev_g)
        for grp in TEST_GROUPS:
            ns = [s for s in tn if s["group"] == grp]
            for det in dets:
                c, arr = sweep(ns, sc_, ev_, det)
                curves[(ctx, grp, det)], arrs[(ctx, grp, det)] = c, arr
                base = {"context": ctx, "group": grp, "detector": det, "threshold_val": thr[ctx][det]}
                crow += [{**base, **r, "selected_on_val": r["threshold"] == thr[ctx][det], "provenance": PROV_SIM,
                          "rain_source": RS[ctx]} for r in c]
                dr, fa = curve_rates(arr.sum(0))
                prow.append({**base, "row_type": "detector", "detector_b": "-", "pauc": pauc(fa, dr),
                             "fa_max_per_30d": FA_PAUC_MAX, "n_nodes": len(ns), "provenance": PROV_SIM,
                             "rain_source": RS[ctx]})
                frow += [{**base, **r, "provenance": PROV_SIM, "rain_source": RS[ctx]} for r in fixed_fa(c)]
            for a, b in PAUC_PAIRS[ctx]:
                prow.append({"context": ctx, "group": grp, "detector": a, "threshold_val": thr[ctx][a],
                             "row_type": "diff", "detector_b": b, **pauc_diff(arrs[(ctx, grp, a)], arrs[(ctx, grp, b)]),
                             "fa_max_per_30d": FA_PAUC_MAX, "n_nodes": len(ns), "provenance": PROV_SIM,
                             "rain_source": RS[ctx]})
    pdf = pd.DataFrame(prow)
    write_csv(pd.DataFrame(crow), "tradeoff_curves.csv")
    write_csv(pdf, "pauc.csv")
    write_csv(pd.DataFrame(frow), "fixed_fa.csv")
    figure(curves, thr["B-GPM"])
    d_ = pdf[pdf["row_type"] == "diff"]
    log(f"Q16c: {json.dumps({f'{r.context}:{r.detector}:{r.group}': [round(r.diff_pauc, 4), round(r.ci95_lo, 4), round(r.ci95_hi, 4), r.label] for r in d_.itertuples()})}")

    # ---- G3
    lines = [l.split(" ", 1)[1] for l in LOG]
    i_mu = next(i for i, l in enumerate(lines) if l.startswith("mu written (VAL only, G3 checkpoint)"))
    i_test = next(i for i, l in enumerate(lines) if l.startswith("TEST evaluation starts"))
    gates.append({"gate_id": "G3_NO_LEAKAGE", "status": "PASS" if i_mu < i_test else "FAIL",
                  "observed": {"log_order": {"mu": i_mu, "test": i_test}, "mu": mu_info,
                               "pukrongta_test_evaluation": "m7.forecast_eval replaced by a guard that raises; not called"}})

    # ---- G4 (read from --stage g4)
    if dev:
        gates.append({"gate_id": "G4_REPRODUCIBLE", "status": "NOT_APPLICABLE", "observed": "dev run"})
    else:
        p4 = os.path.join(DEV_OUT, P + "g4.json")
        g4 = json.load(open(p4, encoding="utf-8")) if os.path.exists(p4) else None
        ok4 = bool(g4 and g4["pass"] and g4["script_sha256_lf"] == sha256_lf(SCRIPT))
        gates.append({"gate_id": "G4_REPRODUCIBLE", "status": "PASS" if ok4 else "FAIL",
                      "observed": g4 or f"{p4} missing"})

    # ---- G5
    bad = []
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f), keep_default_na=False, na_values=[""], float_precision="round_trip")
            if not {"provenance", "rain_source"} <= set(d.columns):
                bad.append(f"{f}: missing column")
            elif set(d["provenance"]) != {PROV_SIM} or not set(d["rain_source"]) <= {RS_GPM, RS_MARKOV}:
                bad.append(f"{f}: {set(d['provenance'])} {set(d['rain_source'])}")
    gates.append({"gate_id": "G5_PROVENANCE", "status": "PASS" if not bad else "FAIL", "observed": bad or "ok"})

    applicable = [g for g in gates if g["status"] != "NOT_APPLICABLE"]
    overall = "PASS" if all(g["status"] == "PASS" for g in applicable) else "FAIL"
    wc = warning_comparisons()
    summary = {
        "q16a": {f"{r.context}:{r.detector_a}_vs_{r.detector_b}:{r.group}": {
            "median_diff_h": r.median_diff_h, "median_diff_vs_w1_h": r.median_diff_vs_w1_h, "label": r.label,
            "role": r.role} for r in bias.itertuples()},
        "q16b": {f"{r.predictor}_{r.train_source}": {"p_holm": r.p_holm, "label": r.label} for r in wtest.itertuples()},
        "q16c": {f"{r.context}:{r.detector}_vs_{r.detector_b}:{r.group}": {
            "diff_pauc": r.diff_pauc, "ci95": [r.ci95_lo, r.ci95_hi], "label": r.label} for r in d_.itertuples()}}
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_16", "stage": stage, "overall_status": overall, "commits": commits,
                           "gates": gates, "thresholds": thr, "mu": mu_info, "results": summary,
                           "warning_comparisons_m12_10_to_15": wc}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "scipy", "xgboost",
                                                            "lightgbm", "torch", "matplotlib")},
           "git_head": git("rev-parse", "HEAD"), "script_sha256_lf": sha256_lf(SCRIPT),
           "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "b_mk_node_sets": m8.DEV_SETS if dev else m8.NODE_SETS, "b_gpm_node_sets": sets,
           "b_gpm_years": years, "bias_pairs": BIAS,
           "bias_rule": {"explains_lead_h": EXPLAIN_LEAD_H, "explains_detection": EXPLAIN_DET,
                         "explains_fa_per_30d": EXPLAIN_FA, "partial": "|median W2 - W1s| <= 0.5 |median W2 - W1|"},
           "mu_bins": "VAL bins where the W2 score is defined (D2)", "wet_min_points": WET_MIN,
           "min_wet_pairs": MIN_WET_PAIRS, "q16b_predictors": Q16B, "curves": CURVES, "pauc_pairs": PAUC_PAIRS,
           "rho_grid": [float(RHO_GRID[0]), float(RHO_GRID[-1]), 1.0], "pauc_fa_max_per_30d": FA_PAUC_MAX,
           "fa_levels": FA_LEVELS, "n_boot": N_BOOT, "boot_seed": BOOT_SEED,
           "hyper_parameters": {"m12_11": {k: str(v()) for k, v in m11.MODELS.items()}, "XGB": m15.XGB_HP,
                                "LGBM": m15.LGBM_HP, "HGB-L1": m15.HGB_L1_HP, "MLP": m15.MLP_HP,
                                "MLP_seeds": m15.SEEDS, "H_S1_m12_8": m7.HGB},
           "noise_ranges": nr, "provenance": PROV_SIM, "rain_source": [RS_MARKOV, RS_GPM]}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2, default=str) + "\n")
    log(f"m12_16 done: {overall}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def g4():
    """Plan section 5 G4: stage dev twice in fresh processes; every CSV equal (NaN-aware, numbers within G4_ATOL, D20)."""
    runs = [os.path.join(DEV_OUT, f"run{k}") for k in (1, 2)]
    for r in runs:
        if os.path.isdir(r):
            shutil.rmtree(r)
        subprocess.run([sys.executable, SCRIPT, "--stage", "dev", "--out", r], check=True)
    files = sorted(f for f in os.listdir(runs[0]) if f.endswith(".csv"))
    res = {}
    for f in files:
        a = pd.read_csv(os.path.join(runs[0], f), keep_default_na=False, na_values=[""], float_precision="round_trip")
        b = pd.read_csv(os.path.join(runs[1], f), keep_default_na=False, na_values=[""], float_precision="round_trip")
        eq, d = frames_equal(a, b, G4_ATOL)
        res[f] = {"equal": eq, "max_abs_diff": d, "exact": bool(eq and d == 0.0)}
    same_files = files == sorted(f for f in os.listdir(runs[1]) if f.endswith(".csv"))
    out = {"script_sha256_lf": sha256_lf(SCRIPT), "runs": runs, "files": res, "same_file_set": same_files,
           "atol": G4_ATOL,
           "pass": bool(same_files and all(v["equal"] for v in res.values()))}
    write_text(os.path.join(DEV_OUT, P + "g4.json"), json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


def mirror():
    dst = "artifacts/results/m12_16"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(OUT)):
        if os.path.isfile(os.path.join(OUT, f)) and not f.endswith(".parquet"):
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    if os.path.exists(os.path.join(OUT, P + "report.md")):
        os.makedirs("reports", exist_ok=True)
        shutil.copyfile(os.path.join(OUT, P + "report.md"), os.path.join("reports", P + "report.md"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "g4", "full"])
    ap.add_argument("--out", default=None, help="output dir for --stage dev")
    ap.add_argument("--mirror", action="store_true", help="only copy results/m12_16 to artifacts/ and reports/")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "g4":
        g4()
    elif a.stage == "dev":
        if not a.out:
            ap.error("--stage dev needs --out")
        main("dev", a.out)
    elif a.stage == "full":
        main("full")
    else:
        ap.error("--stage or --mirror is required")
