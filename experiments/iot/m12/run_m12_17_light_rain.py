"""m12_17: experiment 1 (m12_10) with every GPM day below 1.0 mm set dry; nothing else changes.

Plan: artifacts/decisions/m12_17_plan.md; deviations: artifacts/decisions/m12_17_deviations.md.
run_m12_10_vn_rain.py is imported unchanged and its module constants R_MIN, OUT, P, PLAN, DEV, BASE and RS_GPM are
overridden before any call; its functions read them at call time. main() and mirror() are copies of the m12_10 ones
because they hold m12_10 strings (log, G2, G5, gate task, mirror paths) and the m12_17 gates differ (D2); every changed
block is marked "m12_17:". No node generation or scoring function is copied. The input rain is HISTORICAL_REMOTE_SENSING
(GPM IMERG daily, days with R < 1.0 mm dry); virtual nodes, events and alarms are SIMULATED_SENSOR. Noise ranges come
from the TRAIN half of Pukrongta (THIRD_PARTY_SENSOR) as in m12_7; nothing is evaluated on the Pukrongta TEST half.

Run from the repo root:
    python experiments/iot/m12/run_m12_17_light_rain.py --stage dev      # dev seeds 9000+i, years 2017-2018, prints only
    python experiments/iot/m12/run_m12_17_light_rain.py --stage devfull --out <scratch dir>  # pipeline test
    python experiments/iot/m12/run_m12_17_light_rain.py --stage repro --out <scratch dir>    # G2(a): R_MIN = 0.1 vs m12_10
    python experiments/iot/m12/run_m12_17_light_rain.py --stage full     # official run (runs repro first, D3)
    python experiments/iot/m12/run_m12_17_light_rain.py --stage mirror   # copy results, gate and report (after the report)
Writes results/m12_17/. Experimental prototype; no operational claim. Every lead time, detection rate and false alarm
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
import tempfile
import time
from contextlib import contextmanager
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_10_vn_rain as m10  # noqa: E402  (rain windows, split, VN nodes, evaluation, tables; unchanged)
from run_m12_10_vn_rain import (  # noqa: E402  (names used by the copied main(); none of them is overridden)
    DEV_SETS, FA_MAX, FA_TIME_MAX, GPM_SHA256_LF, H6, LOG, M7_S1_PAIRS_6H, M7_SIM_CHECK, M8_DIR, MAX_OFFSET_DAYS, N,
    N_DAYS, NODE_SETS, PREEXISTING_UNTRACKED, PROV_RS, PROV_SIM, RS_MARKOV, SITES, SPLITS, START_SEED, T_MAX_H, T_MIN_H,
    TEST_GROUPS, TEST_YEARS, VAL_YEARS, WINDOW_SEED, evaluate, figures, generate_vn, git, gpm_path, group_counts,
    inv_velocity_r2, load_gpm, log, logic_checks, m7, m8, m9, make_node_vn, node_specs, params_equal_m12_8, rain_row,
    rain_windows, simulate_node_vn, summarize, tag_rows, tb, vs_m12_8, write_csv, write_text)

OUT = "results/m12_17"
P = "m12_17_"
PLAN = "artifacts/decisions/m12_17_plan.md"
DEV = "artifacts/decisions/m12_17_deviations.md"
BASE = "8ff3e6a"  # plan header
M10_DIR = "artifacts/results/m12_10"
R_MIN_M12_10, RS_GPM_M12_10 = m10.R_MIN, m10.RS_GPM  # 0.1 mm, "HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily"
R_MIN_M12_17 = 1.0  # plan section 1: the only filter level
RS_GPM_M12_17 = "HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily_Rge1mm"
FILTER_M12_10, FILTER_M12_17 = "Rge0.1mm_m12_10", "Rge1mm_m12_17"
G2A_TOL = 1e-9
G2A_FILES = ("warning_summary.csv", "warning_events.csv")
OLD_TASKS = [f"m12_{k}" for k in range(7, 17)]  # G5: m12_7..m12_16 untouched
R_MIN, RS_GPM = R_MIN_M12_17, RS_GPM_M12_17


def configure(r_min, out):
    """Set the m12_17 constants and push them into run_m12_10_vn_rain, whose functions read them at call time.
    R_MIN = 0.1 (stage repro, G2a) keeps the m12_10 rain label so the files compare column by column (D3)."""
    global R_MIN, RS_GPM, OUT
    R_MIN, OUT = r_min, out
    RS_GPM = RS_GPM_M12_17 if r_min == R_MIN_M12_17 else RS_GPM_M12_10
    m10.R_MIN, m10.RS_GPM, m10.OUT, m10.P, m10.PLAN, m10.DEV, m10.BASE = R_MIN, RS_GPM, OUT, P, PLAN, DEV, BASE


@contextmanager
def r_min(x):
    """Temporarily change the dry-day threshold seen by m10.split_rain (before-filter tables and G2b only)."""
    old = m10.R_MIN
    m10.R_MIN = x
    try:
        yield
    finally:
        m10.R_MIN = old


# ----------------------------------------------------------------------------- filter checks and tables
def window_daily(win, gpm):
    """The daily inputs of m10.window_rain: R (mm), I (mm/h) and the 60 start hours, drawn for every day (plan 1)."""
    start = pd.Timestamp(win["start_date"])
    df = gpm[win["site"]].loc[start:start + pd.Timedelta(days=N_DAYS - 1)]
    s = np.random.default_rng(START_SEED + win["seed"]).uniform(0, 24, N_DAYS)
    return df["rainfall_mm"].to_numpy(), df["max_rainfall_intensity_mm_hr"].to_numpy(), s


def filter_check(win, gpm, kind):
    """G2b (D4) on one window and split: storms are attributed to the day they start on.
    - light_storm_mm: rain of the storms of days with 0 < R < R_MIN (must be 0);
    - attribution_err: |rain - sum of the storms of the kept days| (must be < 1e-9 mm);
    - kept_vs_m12_10_err: |rain + storms of the days 0.1 <= R < R_MIN under R_MIN = 0.1 - m12_10 rain|, i.e. kept storms
      and start hours equal m12_10;
    - overflow_bins: wet bins inside light days, all from the storm of the previous kept day (descriptive)."""
    rmin = m10.R_MIN
    R, I, s = window_daily(win, gpm)
    rain, _, _ = m10.split_rain(R, I, s, kind)
    same_as_window_rain = bool(np.array_equal(rain, m10.window_rain(win, gpm, kind)[0]))
    light = (R > 0) & (R < rmin)
    solo = np.zeros(N)
    light_mm = 0.0
    for d in range(N_DAYS):
        Rd = np.where(np.arange(N_DAYS) == d, R, 0.0)
        rd, dr, _ = m10.split_rain(Rd, I, s, kind)
        if light[d]:
            light_mm += float(rd.sum() + dr)
        else:
            solo += rd
    with r_min(R_MIN_M12_10):
        rain10, _, _ = m10.split_rain(R, I, s, kind)
        rain_light10, _, _ = m10.split_rain(np.where(R < rmin, R, 0.0), I, s, kind)
    in_light = np.repeat(light, 144)
    return {"node_id": f"VN{win['seed']}", "split": kind, "same_as_window_rain": same_as_window_rain,
            "n_light_days": int(light.sum()), "light_storm_mm": light_mm,
            "attribution_err": float(np.max(np.abs(rain - solo))),
            "kept_vs_m12_10_err": float(np.max(np.abs(rain + rain_light10 - rain10))),
            "overflow_bins": int(((rain > 0) & in_light).sum())}


def filter_counts(R, rmin):
    """Window-level counts of the filter (D5); n_rain_days and rain_mm are for the threshold rmin of the row."""
    filt = (R >= R_MIN_M12_10) & (R < R_MIN_M12_17)
    return {"n_rain_days": int((R >= rmin).sum()), "rain_mm": float(R[R >= rmin].sum()),
            "n_days_light": int(((R > 0) & (R < R_MIN_M12_17)).sum()), "light_mm": float(R[(R > 0) & (R < R_MIN_M12_17)].sum()),
            "n_days_filtered_vs_m12_10": int(filt.sum()), "filtered_mm_vs_m12_10": float(R[filt].sum()),
            "rain_mm_m12_10": float(R[R >= R_MIN_M12_10].sum())}


def site_summary(rdf):
    """D6: GPM triangle rows by group x site (and site ALL) x filter."""
    g = rdf[(rdf["row_type"] == "node") & (rdf["rain_split"] == "triangle") & (rdf["rain_filter"] != "-")]
    rows = []
    for (grp, filt, rs), x in g.groupby(["group", "rain_filter", "rain_source"], sort=False):
        for site, y in [("ALL", x)] + list(x.groupby("site", sort=False)):
            rows.append({"node_id": "ALL", "group": grp, "site": site, "rain_split": "triangle", "rain_filter": filt,
                         "provenance": PROV_RS, "rain_source": rs, "row_type": "site_group_summary", "train_source": "-",
                         "n_nodes": len(y), "n_site_years": int(y[["site", "year"]].drop_duplicates().shape[0]),
                         "mm_per_day": float(y["mm_per_day"].median()), "rain_bin_frac": float(y["rain_bin_frac"].median()),
                         "max_1h_mm": float(y["max_1h_mm"].median()), "max_3d_mm": float(y["max_3d_mm"].median()),
                         "n_rain_days": float(y["n_rain_days"].mean()), "n_days_light": float(y["n_days_light"].mean()),
                         "light_mm": float(y["light_mm"].mean()),
                         "n_days_filtered_vs_m12_10": float(y["n_days_filtered_vs_m12_10"].mean()),
                         "filtered_mm_vs_m12_10": float(y["filtered_mm_vs_m12_10"].mean()),
                         "filtered_share_vs_m12_10": float(y["filtered_mm_vs_m12_10"].sum() / y["rain_mm_m12_10"].sum())})
    return pd.DataFrame(rows)


def warning_compare(summ, ev, nodes):
    """D7: per (threshold set, TEST group) and per node of one run: evaluable events, W1/W2 detections and FA, paired
    W2 - W1. Main split (triangle) only."""
    rows = []
    for tag in ("QV1", "QV2"):
        e = ev[(ev["threshold_set"] == tag) & (ev["rain_split"] == "triangle")]
        nd = nodes[(nodes["threshold_set"] == tag) & (nodes["rain_split"] == "triangle")]
        sm = summ[(summ["threshold_set"] == tag) & (summ["split"] == "triangle")]
        for grp in TEST_GROUPS:
            j = m9.paired_frame(e, grp)
            w = sm[(sm["part"] == "warning") & (sm["group"] == grp)].set_index("detector")
            pr = sm[(sm["part"] == "paired") & (sm["group"] == grp) & (sm["detector"] == "W2_vs_W1")].iloc[0]
            thr = {d: float(nd.loc[nd["detector"] == d, "threshold"].iloc[0]) for d in ("W1", "W2")}
            row = {"threshold_set": tag, "group": grp, "node_id": "ALL", "row_type": "group",
                   "W1_threshold": thr["W1"], "W2_threshold": thr["W2"], "n_events": int(w.loc["W1", "n_events"])}
            for d in ("W1", "W2"):
                row.update({f"{d}_n_detected": int(w.loc[d, "n_detected"]), f"{d}_detection_rate": w.loc[d, "detection_rate"],
                            f"{d}_n_false_alarms": int(w.loc[d, "n_false_alarms"]), f"{d}_fa_per_30d": w.loc[d, "fa_per_30d"],
                            f"{d}_fa_time_frac": w.loc[d, "fa_time_frac"]})
            row.update({"n_paired": int(pr["n_paired"]), "median_diff_W2_W1_h": pr["median_diff_h"],
                        "ci95_node_lo_h": pr["ci95_node_lo_h"], "ci95_node_hi_h": pr["ci95_node_hi_h"],
                        "verdict_W2_vs_W1": pr["verdict"]})
            rows.append(row)
            ng = nd[nd["group"] == grp]
            for node in sorted(ng["node_id"].unique()):
                x = ng[ng["node_id"] == node].set_index("detector")
                ee = e[(e["node_id"] == node) & ~e["excluded"].astype(bool)]
                jj = j[j["node_id"] == node]
                row = {"threshold_set": tag, "group": grp, "node_id": node, "row_type": "node",
                       "W1_threshold": thr["W1"], "W2_threshold": thr["W2"],
                       "n_events": int((ee["detector"] == "W1").sum())}
                for d in ("W1", "W2"):
                    row.update({f"{d}_n_detected": int(ee.loc[ee["detector"] == d, "detected"].astype(bool).sum()),
                                f"{d}_n_false_alarms": int(x.loc[d, "n_fa"]),
                                f"{d}_fa_per_30d": float(x.loc[d, "n_fa"] / x.loc[d, "days"] * 30),
                                f"{d}_fa_time_frac": float(x.loc[d, "fa_bins"] / x.loc[d, "outside_bins"])
                                if x.loc[d, "outside_bins"] else np.nan})
                row.update({"n_paired": len(jj), "median_diff_W2_W1_h": float(jj["diff"].median()) if len(jj) else np.nan})
                rows.append(row)
    df = pd.DataFrame(rows)
    df["fa_ratio_W2_W1"] = df["W2_fa_per_30d"] / df["W1_fa_per_30d"].where(df["W1_fa_per_30d"] > 0)  # NaN when W1 = 0
    return df


def vs_m12_10(summ, ev, nodes):
    """D7: m12_10 (artifacts, round-trip parse) next to this run, same node and same threshold set."""
    rd = lambda f: pd.read_csv(os.path.join(M10_DIR, f"m12_10_{f}"), float_precision="round_trip")  # noqa: E731
    a = warning_compare(rd("warning_summary.csv"), rd("warning_events.csv"), rd("warning_nodes.csv"))
    b = warning_compare(summ, ev, nodes)
    keys = ["threshold_set", "group", "node_id", "row_type"]
    m = a.merge(b, on=keys, how="outer", suffixes=("_m12_10", "_m12_17"), validate="one_to_one")
    vals = [c for c in a.columns if c not in keys]
    m = m[keys + [f"{c}_{t}" for c in vals for t in ("m12_10", "m12_17")]]
    m = m.sort_values(["threshold_set", "group", "row_type", "node_id"], key=lambda s: s.map({"group": 0, "node": 1})
                      if s.name == "row_type" else s).reset_index(drop=True)
    return m.assign(provenance=PROV_SIM, rain_source=RS_GPM, rain_split="triangle", train_source="S1 (W2)")


def compare_csv(a_path, b_path, tol=G2A_TOL):
    """G2a: same columns and rows; numbers within tol (NaN == NaN), everything else equal as text."""
    a = pd.read_csv(a_path, float_precision="round_trip")
    b = pd.read_csv(b_path, float_precision="round_trip")
    if list(a.columns) != list(b.columns) or len(a) != len(b):
        return {"equal": False, "reason": "columns or row count differ", "rows": [len(a), len(b)]}
    bad, max_abs = [], 0.0
    for c in a.columns:
        x, y = a[c], b[c]
        if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
            xv, yv = x.to_numpy(float), y.to_numpy(float)
            nan_ok = np.array_equal(np.isnan(xv), np.isnan(yv))
            diff = np.abs(xv - yv)[~np.isnan(xv) & ~np.isnan(yv)]
            d = float(diff.max()) if len(diff) else 0.0
            max_abs = max(max_abs, d)
            if not nan_ok or d > tol:
                bad.append(c)
        elif not x.astype(str).equals(y.astype(str)):
            bad.append(c)
    return {"equal": not bad, "differing_columns": bad, "rows": len(a), "max_abs_diff": max_abs}


def g2a_compare(out):
    res = {f: compare_csv(os.path.join(out, P + f), os.path.join(M10_DIR, "m12_10_" + f)) for f in G2A_FILES}
    ok = all(r["equal"] for r in res.values())
    with open(__file__, "rb") as f:
        sha = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
    rep = {"pass": ok, "r_min_mm": R_MIN_M12_10, "out": out, "reference": M10_DIR, "tolerance": G2A_TOL, "files": res,
           "script_sha256_lf": sha}
    write_text(os.path.join(out, P + "g2a.json"), json.dumps(rep, indent=2, default=str) + "\n")
    return rep


def run_g2a():
    """D3: stage repro (R_MIN = 0.1) in a fresh process and a temp dir outside the repo, then read its g2a.json."""
    out = tempfile.mkdtemp(prefix="m12_17_g2a_")
    t0 = time.time()
    pr = subprocess.run([sys.executable, os.path.abspath(__file__), "--stage", "repro", "--out", out],
                        capture_output=True, text=True)
    path = os.path.join(out, P + "g2a.json")
    if pr.returncode != 0 or not os.path.exists(path):
        return {"pass": False, "out": out, "returncode": pr.returncode, "stderr_tail": pr.stderr[-2000:]}
    with open(path, encoding="utf-8") as f:
        rep = json.load(f)
    rep.update(returncode=pr.returncode, runtime_s=round(time.time() - t0, 1))
    return rep


def q17(res):
    """Plan section 3; NOT_EVALUABLE counts as not EARLIER."""
    v = {tag: res[tag]["q2p"]["W2_vs_W1"]["verdict"] for tag in ("QV1", "QV2")}
    earlier = any(x == "EARLIER" for x in v.values())
    return {"QV1_W2_vs_W1": v["QV1"], "QV2_W2_vs_W1": v["QV2"], "any_earlier": earlier,
            "interpretation": "row 2: the W2 failure under GPM rain may come from very light rain (IMERG error or "
                              "averaging); abstract, results and conclusion must say so" if earlier else
                              "row 1: the experiment 1 conclusion does not change when days below 1 mm/day are dry; "
                              "one sentence in section 3.2 and Limitations"}


# ----------------------------------------------------------------------------- main (copy of m10.main, D2)
def main(stage, out=None):
    configure(R_MIN_M12_10 if stage == "repro" else R_MIN_M12_17, out or "results/m12_17")  # m12_17: was `global OUT`
    t_start = time.time()
    gates = []
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m12_17 start; stage {stage}; R_MIN {R_MIN} mm; rain_source {RS_GPM}; plan commit {plan_commit}; "
        f"deviations commit {dev_commit}; m12_7 SIM_ROUND {m7.SIM_ROUND}")
    m7.forecast_eval = m8.forbidden  # G4: no evaluation on the Pukrongta TEST half
    # m12_17: G2a first; the official run stops when it fails (D3)
    g2a = None
    if stage == "full":
        g2a = run_g2a()
        log(f"G2a reproduction with R_MIN {R_MIN_M12_10} vs {M10_DIR}: pass {g2a['pass']}; "
            f"{json.dumps({f: r.get('equal') for f, r in g2a.get('files', {}).items()})}; out {g2a['out']}")
        if not g2a["pass"]:
            os.makedirs(OUT, exist_ok=True)
            write_text(os.path.join(OUT, P + "gate_result.json"),
                       json.dumps({"task": "m12_17", "overall_status": "FAIL", "stopped_at": "G2a", "g2a": g2a},
                                  indent=2, default=str) + "\n")
            write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
            raise SystemExit("G2a FAIL: see gate_result.json")
    checks = logic_checks()
    phys = m7.physics_checks()
    log(f"logic checks: {checks}; m12_7 physics checks: {phys}")

    # ---- G1
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    gpm, gpm_obs, gpm_ok = load_gpm()
    if not (sha_ok and gpm_ok):
        raise SystemExit(f"G1 FAIL: pukrongta {sha_ok}, gpm {json.dumps(gpm_obs)}")
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)  # TRAIN half only (m12_7 D6)
    del real
    with open(M7_SIM_CHECK, encoding="utf-8") as f:
        nr_ok = json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"]
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if sha_ok and gpm_ok and nr_ok else "FAIL",
                  "observed": {"pukrongta_sha256": obs, "gpm": gpm_obs, "noise_ranges_equal_m12_7": nr_ok}})
    log(f"G1 {gates[0]['status']}; GPM LF sha256 ok {all(o['sha256_ok'] for o in gpm_obs.values())}; "
        f"noise ranges equal m12_7: {nr_ok}")

    dev = stage in ("dev", "devfull")
    sets = DEV_SETS if dev else NODE_SETS
    years = ({g: VAL_YEARS for g in ("VAL",) + TEST_GROUPS} if dev  # D9: dev never touches TEST years
             else {"VAL": VAL_YEARS, "TEST_IN": TEST_YEARS, "TEST_OUT": TEST_YEARS})
    wdf = rain_windows(sets, years)
    wins = {r["node_id"]: r for r in wdf.to_dict("records")}

    # ---- VN nodes (main split), counts only
    t0 = time.time()
    vn, infos = generate_vn(sets, nr, wins, gpm, "triangle")
    ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in vn}
    counts = group_counts(vn, ev)
    log(f"generated {len(vn)} VN nodes in {time.time() - t0:.0f} s; events per group (true theta60, before any "
        f"warning evaluation): {json.dumps(counts)}")
    if stage == "dev":
        rows = [{"node_id": s["node"], "group": s["group"], "site": wins[s["node"]]["site"], "year": wins[s["node"]]["year"],
                 "failed": s["failed"], "n_bins": s["n"], "rain_mm": round(float(s["rain_input"].sum()), 1),
                 "events": [e[:2] for e in ev[s["node"]]]} for s in vn]
        print(pd.DataFrame(rows).to_string())
        return
    os.makedirs(OUT, exist_ok=True)

    # ---- G2
    train = [m8.make_node(i, 3000, nr) for i in range(24)]
    sim = [make_node_vn(i, sb, nr) for _, i, sb in node_specs(sets)]  # rain_mm=None: Markov rain (m12_10 G2a)
    ref = [m8.make_node(i, sb, nr) for _, i, sb in node_specs(sets)]
    g2a_same = all(m7.same_sim(a, b) and a["node"] == b["node"] for a, b in zip(sim, ref))
    del ref
    if dev:
        g2a_params, bad = None, ["dev seeds: m12_8_sim_params.csv not comparable"]
    else:
        order = {s["node"]: k for k, s in enumerate(sim)}
        by_group = [s for g, _, _ in m7.GROUPS for s in (train if g == "TRAIN" else sorted(
            (x for x in sim if x["group"] == g), key=lambda x: order[x["node"]]))]
        g2a_params, bad = params_equal_m12_8(by_group)
    g2b_err = max(x["max_storm_sum_err"] for x in infos)
    g2b_len = all(len(s["rain_input"]) == N for s in vn)
    # m12_17: G2b filter checks on every window and split (D4)
    fchk = pd.DataFrame([filter_check(w, gpm, kind) for w in wins.values() for kind in SPLITS])
    g2b_filter = {"same_as_window_rain": bool(fchk["same_as_window_rain"].all()),
                  "max_light_storm_mm": float(fchk["light_storm_mm"].max()),
                  "max_attribution_err_mm": float(fchk["attribution_err"].max()),
                  "max_kept_vs_m12_10_err_mm": float(fchk["kept_vs_m12_10_err"].max()),
                  "n_light_days_triangle": int(fchk.loc[fchk["split"] == "triangle", "n_light_days"].sum()),
                  "overflow_bins_triangle": int(fchk.loc[fchk["split"] == "triangle", "overflow_bins"].sum())}
    g2b_ok = (g2b_filter["same_as_window_rain"] and g2b_filter["max_light_storm_mm"] == 0.0
              and g2b_filter["max_attribution_err_mm"] < 1e-9 and g2b_filter["max_kept_vs_m12_10_err_mm"] < 1e-9)
    vn2, _ = generate_vn(sets, nr, wins, gpm, "triangle")
    g2c = all(m7.same_sim(a, b) for a, b in zip(vn, vn2)) and all(
        np.array_equal(a["rain_input"], b["rain_input"]) for a, b in zip(vn, vn2))
    del vn2
    s1_ok = all(s["seed_base"] == 3000 and s["i"] < 24 for s in train) and len(train) == 24
    models, n_pairs = m7.fit_models([m7.pairs(s, H6, np.ones(s["n"], dtype=bool))[:2] for s in train])
    model60 = models[2]
    log(f"models fitted (G4 checkpoint): S1 h={H6} n_pairs {n_pairs} (m12_7: {M7_S1_PAIRS_6H}); "
        f"nodes {sorted(s['node'] for s in train)}")
    g2a_ok = g2a["pass"] if g2a is not None else None  # m12_17: G2a is the repro run (D3)
    g2 = (g2a_ok is not False and g2a_same and g2a_params is not False and g2b_err < 1e-9 and g2b_len and g2b_ok
          and g2c and n_pairs == M7_S1_PAIRS_6H)
    gates.append({"gate_id": "G2_REPRODUCE_AND_FILTER", "status": "PASS" if g2 else "FAIL",
                  "observed": {"a_repro_r_min_0p1_equals_m12_10": g2a_ok, "a_repro": g2a,
                               "m12_10_markov_path_equals_m12_8_nodes": g2a_same,
                               "m12_10_params_equal_m12_8_sim_params": g2a_params, "m12_10_differing_columns": bad,
                               "b_max_storm_sum_error_mm": g2b_err, "b_length_8640": g2b_len, "b_filter": g2b_filter,
                               "c_generated_twice_equal": g2c, "d_n_pairs": n_pairs, "d_n_pairs_m12_7": M7_S1_PAIRS_6H}})
    log(f"G2 {gates[-1]['status']}; repro {g2a_ok}; Markov path equal m12_8 {g2a_same}, params {g2a_params} {bad}; "
        f"storm sum err {g2b_err:.1e}; filter {json.dumps(g2b_filter)}; twice equal {g2c}")

    # ---- QV2 thresholds on VAL-VN (written before TEST)
    val = [s for s in vn if s["group"] == "VAL"]
    sc, aux = {}, {}
    for s in val:
        sc[s["node"]], aux[s["node"]] = m8.rel_scores(s, model60)
    thr_vn, sweep = m8.select_thresholds(val, sc, ev)
    sweep = sweep.assign(rain_source=RS_GPM, rain_split="triangle")
    write_csv(sweep, "threshold_sweep_val_vn.csv")
    write_text(os.path.join(OUT, P + "thresholds_vn.json"),
               json.dumps({"selected_on": "VAL-VN virtual nodes " + str([s["node"] for s in val]),
                           "val_site_years": sorted({(wins[s['node']]['site'], int(wins[s['node']]['year'])) for s in val}),
                           "rule": "m12_8 plan section 5 (unchanged)", "fa_max_per_30d": FA_MAX, "fa_time_max": FA_TIME_MAX,
                           "r_min_mm": R_MIN, "provenance": PROV_SIM, "rain_source": RS_GPM, "thresholds": thr_vn},
                          indent=2, default=float) + "\n")
    log(f"thresholds written (G4 checkpoint): QV2 {json.dumps({d: [v['threshold'], v['no_feasible']] for d, v in thr_vn.items()})}")
    with open(os.path.join(M8_DIR, "m12_8_warning_thresholds.json"), encoding="utf-8") as f:
        thr8 = {d: v["threshold"] for d, v in json.load(f)["thresholds"].items()}
    thr2 = {d: v["threshold"] for d, v in thr_vn.items()}

    # ---- TEST (0 % extra loss): QV1, QV2
    test = [s for s in vn if s["group"] in TEST_GROUPS]
    log("TEST warning evaluation starts")
    for s in test:
        sc[s["node"]], aux[s["node"]] = m8.rel_scores(s, model60)
    res = {}
    for tag, thr in (("QV1", thr8), ("QV2", thr2)):
        ev_by, agg, er, nrows, w3_by = evaluate(test, sc, ev, thr)
        res[tag] = {"ev_by": ev_by, "agg": agg, "ev_rows": er, "node_rows": nrows, "w3_by": w3_by,
                    "q2p": m8.q2p_verdict(ev_by, agg)}
    verdicts = {tag: {k: v["verdict"] for k, v in r["q2p"].items()} for tag, r in res.items()}
    log(f"TEST evaluation done; verdicts {json.dumps(verdicts)}")
    summ, ev_out, node_out = [], [], []
    for tag, r in res.items():
        summ += summarize(tag, "triangle", r["agg"], r["q2p"], r["ev_rows"])
        ev_out += tag_rows(r["ev_rows"], tag, "triangle")
        node_out += tag_rows(r["node_rows"], tag, "triangle")

    # ---- QV3: failures, vs m12_8, 1/v (m12_10 D7, D12)
    fd = []
    for tag, r in res.items():
        f_ = m8.failure_descriptive(test, ev, r["ev_by"], r["w3_by"])
        if len(f_):
            r2 = {s["node"]: inv_velocity_r2(s, ev[s["node"]]) for s in test if s["failed"]}
            f_["inv_velocity_r2_last_run"] = [r2[n][0] for n in f_["node_id"]]
            f_["inv_velocity_n_bins"] = [r2[n][1] for n in f_["node_id"]]
            f_ = f_.assign(threshold_set=tag, rain_source=RS_GPM, rain_split="triangle")
        fd.append(f_)
    fdf = pd.concat(fd, ignore_index=True)
    sim_test = [s for s in sim if s["group"] in TEST_GROUPS]
    ev_sim = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in sim_test}
    sc_sim = {s["node"]: m8.rel_scores(s, model60)[0] for s in sim_test}
    _, _, er_sim, _, _ = evaluate(sim_test, sc_sim, ev_sim, thr8)
    if dev:
        m8_cross = None
    else:
        old = pd.read_csv(os.path.join(M8_DIR, "m12_8_warning_events.csv"), float_precision="round_trip")  # m12_10 D17
        new = pd.DataFrame(er_sim)[["node_id", "t_c", "detector", "detected", "lead_h"]]
        mrg = old.merge(new, on=["node_id", "t_c", "detector"], suffixes=("", "_re"), how="outer", indicator=True)
        m8_cross = bool((mrg["_merge"] == "both").all() and (mrg["detected"] == mrg["detected_re"]).all()
                        and np.array_equal(mrg["lead_h"].to_numpy(float), mrg["lead_h_re"].to_numpy(float), equal_nan=True))
    vdf = vs_m12_8(test, sim_test, ev, ev_sim, res["QV1"]["ev_rows"], er_sim)
    log(f"QV3 written; m12_8 warning events recomputed equal: {m8_cross}")

    # ---- descriptive splits (a), (b): TEST only, QV1 thresholds (m12_10 D8)
    alt_infos, alt_nodes = [], {}
    for kind in ("uniform24h", "block"):
        nodes, inf = generate_vn(sets, nr, wins, gpm, kind, groups=TEST_GROUPS)
        alt_infos += inf
        alt_nodes[kind] = nodes
        ev_k = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in nodes}
        sc_k = {s["node"]: m8.rel_scores(s, model60)[0] for s in nodes}
        ev_by, agg, er, nrows, _ = evaluate(nodes, sc_k, ev_k, thr8)
        q = m8.q2p_verdict(ev_by, agg)
        summ += summarize("QV1", kind, agg, q, er)
        ev_out += tag_rows(er, "QV1", kind)
        node_out += tag_rows(nrows, "QV1", kind)
        verdicts[f"QV1_{kind}"] = {k: v["verdict"] for k, v in q.items()}
        log(f"split {kind}: events {json.dumps(group_counts(nodes, ev_k))}; verdicts {json.dumps(verdicts[f'QV1_{kind}'])}")

    # ---- tables
    write_csv(pd.DataFrame(summ), "warning_summary.csv")
    write_csv(pd.DataFrame(ev_out), "warning_events.csv")
    write_csv(pd.DataFrame(node_out), "warning_nodes.csv")
    write_csv(fdf, "failure_descriptive.csv")
    write_csv(vdf, "vs_m12_8.csv")
    # m12_17: vs_m12_10.csv (D7)
    if not dev:
        v10 = vs_m12_10(pd.DataFrame(summ), pd.DataFrame(ev_out), pd.DataFrame(node_out))
        write_csv(v10, "vs_m12_10.csv")
    drop = pd.DataFrame(infos + alt_infos).pivot(index="node_id", columns="split", values="dropped_mm")
    wdf = wdf.assign(**{f"dropped_mm_{k}": wdf["node_id"].map(drop[k]) if k in drop else np.nan for k in SPLITS})
    wdf = wdf.assign(rain_total_mm=wdf["node_id"].map({x["node_id"]: x["rain_total_mm"] for x in infos}),
                     n_rain_days=wdf["node_id"].map({x["node_id"]: x["n_rain_days"] for x in infos}),
                     provenance=PROV_RS, rain_source=RS_GPM, rain_split="-", train_source="-")
    write_csv(wdf, "rain_windows.csv")
    # m12_17: rain_stats before (R >= 0.1, m12_10) and after (R >= 1.0) the filter, with site and filter counts (D6)
    daily = {s["node"]: window_daily(wins[s["node"]], gpm)[0] for s in vn}
    with r_min(R_MIN_M12_10):
        before = {s["node"]: m10.window_rain(wins[s["node"]], gpm, "triangle")[0] for s in vn}
    gk = lambda s: {"node_id": s["node"], "group": s["group"], "site": wins[s["node"]]["site"],  # noqa: E731
                    "year": wins[s["node"]]["year"], "provenance": PROV_RS}
    rr = [rain_row(s["rain_input"], **gk(s), rain_split="triangle", rain_filter=FILTER_M12_17 if R_MIN == R_MIN_M12_17
                   else FILTER_M12_10, rain_source=RS_GPM, **filter_counts(daily[s["node"]], R_MIN)) for s in vn]
    rr += [rain_row(before[s["node"]], **gk(s), rain_split="triangle", rain_filter=FILTER_M12_10,
                    rain_source=RS_GPM_M12_10, **filter_counts(daily[s["node"]], R_MIN_M12_10)) for s in vn]
    rr += [rain_row(s["rain_input"], **gk(s), rain_split=k, rain_filter=FILTER_M12_17 if R_MIN == R_MIN_M12_17
                    else FILTER_M12_10, rain_source=RS_GPM, **filter_counts(daily[s["node"]], R_MIN))
           for k, ns in alt_nodes.items() for s in ns]
    m_train = [simulate_node_vn(i, 3000, nr)["rain_input"] for i in range(24)]
    rr += [rain_row(r, node_id=f"SIM{3000 + i}", group="TRAIN", rain_split="markov", rain_filter="-", provenance=PROV_SIM,
                    rain_source=RS_MARKOV) for i, r in enumerate(m_train)]
    rr += [rain_row(s["rain_input"], node_id=s["node"], group=s["group"], rain_split="markov", rain_filter="-",
                    provenance=PROV_SIM, rain_source=RS_MARKOV) for s in sim]
    rdf = pd.DataFrame(rr).assign(row_type="node", train_source="-")
    med = (rdf.groupby(["group", "rain_split", "rain_filter", "provenance", "rain_source"], sort=False)
           [["mm_per_day", "rain_bin_frac", "max_1h_mm", "max_3d_mm"]].median().reset_index()
           .assign(node_id="ALL", row_type="group_median", train_source="-"))
    write_csv(pd.concat([rdf, med, site_summary(rdf)], ignore_index=True), "rain_stats.csv")
    erows = []
    for s in vn:
        for k, (t_c, t_e, excl) in enumerate(ev[s["node"]]):
            erows.append({"node_id": s["node"], "group": s["group"], "seed": s["seed"], "index": s["i"],
                          "site": wins[s["node"]]["site"], "year": wins[s["node"]]["year"], "failed": s["failed"],
                          "n_bins": s["n"], "theta_crit": s["params"]["theta_crit"], "event_no": k, "t_c": t_c, "t_e": t_e,
                          "duration_h": (t_e - t_c) / 6, "excluded": excl, "provenance": PROV_SIM, "rain_source": RS_GPM,
                          "rain_split": "triangle", "train_source": "-"})
    write_csv(pd.DataFrame(erows), "events.csv")
    spt = m7.sim_params_table(train + vn)
    tr = spt["group"] == "TRAIN"
    spt.loc[tr, "rain_source"], spt.loc[tr, "rain_split"] = RS_MARKOV, "markov"  # H training nodes (Markov rain)
    write_csv(spt, "sim_params.csv")
    frames = []
    for s in val + test:
        a = aux[s["node"]]
        f = pd.DataFrame({"node_id": s["node"], "group": s["group"], "seed": s["seed"], "ts": s["index"]})
        for j, d in enumerate(m7.SOIL):
            f[d] = s["X"][:, j]
            f["label_" + d] = s["labs"][:, j]
        f["rain_mm"] = s["rain_input"][:s["n"]]
        f["theta_true_Soil60cm"], f["x_tilde_Soil60cm"], f["baseline"], f["delta_hat_6h"] = (
            s["theta"][:, 2], a["xt"], a["b"], a["dhat"])
        f["tilt"], f["D_mm"], f["provenance"], f["rain_source"] = s["tilt"], s["D"], PROV_SIM, RS_GPM
        frames.append(f)
    pd.concat(frames, ignore_index=True).to_parquet(os.path.join(OUT, P + "sim_nodes.parquet"), index=False)
    ev_df = pd.DataFrame(ev_out)
    fig_node = figures(test, ev, sc, aux, thr8, ev_df[(ev_df["threshold_set"] == "QV1") & (ev_df["rain_split"] == "triangle")],
                       ev_df[(ev_df["threshold_set"] == "QV2") & (ev_df["rain_split"] == "triangle")], wins)
    log(f"tables and figures written; example node {fig_node}")

    # ---- gates G3-G6
    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    gates.append({"gate_id": "G3_PYTEST_AND_SMOKE", "status": "PASS" if py.returncode == 0 and sm.returncode == 0 else "FAIL",
                  "observed": f"pytest exit {py.returncode} ({py.stdout.strip().splitlines()[-1] if py.stdout.strip() else ''}); "
                              f"smoke exit {sm.returncode}"})
    lines = [l.split(" ", 1)[1] for l in LOG]
    i_fit = next(i for i, l in enumerate(lines) if l.startswith("models fitted (G4 checkpoint)"))
    i_thr = next(i for i, l in enumerate(lines) if l.startswith("thresholds written (G4 checkpoint)"))
    i_test = next(i for i, l in enumerate(lines) if l.startswith("TEST warning evaluation starts"))
    val_years = sorted({int(wins[s["node"]]["year"]) for s in val})
    test_years = sorted({int(wins[s["node"]]["year"]) for s in test})
    years_ok = dev or not (set(val_years) & set(test_years))
    g4 = s1_ok and n_pairs == M7_S1_PAIRS_6H and i_fit < i_thr < i_test and years_ok
    gates.append({"gate_id": "G4_NO_LEAKAGE", "status": "PASS" if g4 else "FAIL",
                  "observed": {"H_fit_train_only": s1_ok, "log_order": {"fit": i_fit, "thresholds": i_thr, "test": i_test},
                               "pukrongta_test_evaluation": "m7.forecast_eval replaced by a guard that raises; not called",
                               "val_years": val_years, "test_years": test_years, "years_disjoint": years_ok}})
    # m12_17: G5 against the m12_17 base; m12_7..m12_16, thresholds.py and satelite_data/data untouched (D8)
    changed = set(git("diff", "--name-only", BASE).splitlines()) | set(git("ls-files", "--others", "--exclude-standard").splitlines())
    unexpected = sorted(p_ for p_ in changed if p_ and "m12_17" not in p_ and p_ not in PREEXISTING_UNTRACKED)
    old_touched = sorted(p_ for p_ in changed if any(k in p_.replace("m12_17", "") for k in OLD_TASKS))
    th = subprocess.run(["git", "diff", "--quiet", BASE, "--", "src/iot/quality/thresholds.py"]).returncode != 0
    sat = subprocess.run(["git", "diff", "--quiet", BASE, "--", "satelite_data/data"]).returncode != 0
    gates.append({"gate_id": "G5_ONLY_NEW_M12_17_FILES",
                  "status": "PASS" if not unexpected and not old_touched and not th and not sat else "FAIL",
                  "observed": {"base": BASE, "unexpected": unexpected, "m12_7_to_m12_16_touched": old_touched,
                               "thresholds_py_changed": th, "satelite_data_changed": sat,
                               "preexisting_untracked_ignored": sorted(PREEXISTING_UNTRACKED)}})
    # m12_17: G6 labels; the m12_10 label is allowed only on the before-filter rows of rain_stats.csv (D8)
    prov_bad = []
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f))
            if not {"provenance", "rain_source"} <= set(d.columns):
                prov_bad.append(f"{f}: missing column")
                continue
            rs_ok = {RS_GPM, RS_MARKOV}
            if f == P + "rain_stats.csv":
                pre = d["rain_filter"] == FILTER_M12_10
                if not set(d.loc[pre & (d["provenance"] == PROV_RS), "rain_source"]) <= {RS_GPM_M12_10}:
                    prov_bad.append(f"{f}: before-filter rows not labelled {RS_GPM_M12_10}")
                d = d[~pre]
            if not set(d["provenance"].dropna()) <= {PROV_SIM, PROV_RS} or d["provenance"].isna().any() \
                    or not set(d["rain_source"].dropna()) <= rs_ok or d["rain_source"].isna().any():
                prov_bad.append(f"{f}: {set(d['provenance'])} {set(d['rain_source'])}")
    pq = pd.read_parquet(os.path.join(OUT, P + "sim_nodes.parquet"), columns=["provenance", "rain_source"])
    if set(pq["provenance"]) != {PROV_SIM} or set(pq["rain_source"]) != {RS_GPM}:
        prov_bad.append("sim_nodes.parquet")
    gates.append({"gate_id": "G6_PROVENANCE", "status": "PASS" if not prov_bad else "FAIL", "observed": prov_bad or "ok"})
    overall = "PASS" if all(x["status"] == "PASS" for x in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_17", "stage": stage, "r_min_mm": R_MIN, "rain_source": RS_GPM,
                           "overall_status": overall, "plan_commit": plan_commit,
                           "deviations_commit": dev_commit, "gates": gates, "q17": q17(res), "events_per_group": counts,
                           "thresholds_QV1_m12_8": thr8, "thresholds_QV2_vn": thr2,
                           "no_feasible_QV2": {d: v["no_feasible"] for d, v in thr_vn.items()},
                           "m12_8_warning_events_recomputed_equal": m8_cross,
                           "verdict_QV1": res["QV1"]["q2p"], "verdict_QV2": res["QV2"]["q2p"],
                           "verdicts_all": verdicts}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "pyarrow", "matplotlib", "scipy")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "m12_7_sim_round": m7.SIM_ROUND, "node_sets": sets, "years": years, "sites": SITES,
           "gpm_files": {s: gpm_path(s) for s in SITES}, "gpm_sha256_lf": GPM_SHA256_LF,
           "window": {"days": N_DAYS, "season": "05-01..09-30", "max_offset_days": MAX_OFFSET_DAYS, "seed": f"{WINDOW_SEED} + seed"},
           "split": {"main": "triangle", "descriptive": ["uniform24h", "block"], "r_min_mm": R_MIN,
                     "r_min_mm_m12_10": R_MIN_M12_10, "duration_clip_h": [T_MIN_H, T_MAX_H],
                     "start_seed": f"{START_SEED} + seed (drawn for every day, filtered days included)"},
           "rain_source": RS_GPM, "m12_10_reference": M10_DIR, "g2a_tolerance": G2A_TOL,
           "noise_ranges": nr, "H": {"source": "S1", "h_bins": H6, "depth": "Soil60cm", "hgb": m7.HGB,
                                      "feature_names": m7.FEATURE_NAMES, "rain": RS_MARKOV},
           "thresholds_QV1": thr8, "m12_8_constants": {"J": m8.J, "baseline": [m8.BASE_LAG, m8.BASE_LEN, m8.BASE_MIN],
                                                       "merge_gap": m8.MERGE_GAP, "min_t_c": m8.MIN_TC, "pre_post": [m8.PRE, m8.POST],
                                                       "fa_pad": m8.FA_PAD},
           "logic_checks": checks, "physics_checks": phys, "provenance": [PROV_SIM, PROV_RS]}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2, default=str) + "\n")
    log(f"m12_17 done: {overall}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
    if stage == "repro":  # m12_17: G2a comparison (D3)
        rep = g2a_compare(OUT)
        print(json.dumps(rep, indent=2, default=str), flush=True)
    if stage == "full":
        mirror()


def mirror():
    """Copy of m10.mirror with the m12_17 paths; also copies the report once it exists (stage mirror)."""
    src = "results/m12_17"
    dst = "artifacts/results/m12_17"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(src)):
        if not f.endswith(".parquet"):
            shutil.copyfile(os.path.join(src, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(src, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    if os.path.exists(os.path.join(src, P + "report.md")):
        shutil.copyfile(os.path.join(src, P + "report.md"), os.path.join("reports", P + "report.md"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "devfull", "repro", "full", "mirror"], required=True)
    ap.add_argument("--out", default=None, help="output dir for --stage devfull / repro (outside results/)")
    a = ap.parse_args()
    if a.stage in ("devfull", "repro") and not a.out:
        raise SystemExit(f"--stage {a.stage} needs --out outside results/")
    if a.stage == "mirror":
        mirror()
    else:
        main(a.stage, a.out if a.stage in ("devfull", "repro") else None)
