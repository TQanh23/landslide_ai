"""m12_11: train the 6 h soil-moisture forecaster on GPM-driven virtual nodes; compare HGB, RF and Ridge; fresh nodes
and unseen rain years for TEST.

Plan: artifacts/decisions/m12_11_plan.md; deviations: artifacts/decisions/m12_11_deviations.md.
The simulator (m10.simulate_node_vn), the rain split (m10.window_rain), the events, the relative detectors and the
scoring (m8) are imported unchanged from run_m12_7/8/10. The input rain is HISTORICAL_REMOTE_SENSING (GPM IMERG V07,
2010-2023); virtual nodes, events and alarms are SIMULATED_SENSOR. Noise ranges come from the TRAIN half of Pukrongta
(THIRD_PARTY_SENSOR) as in m12_7; nothing is evaluated on the Pukrongta TEST half.

Run from the repo root:
    python experiments/iot/m12/run_m12_11_local_training.py --stage dev      # dev seeds 9000+i, years 2017-2018
    python experiments/iot/m12/run_m12_11_local_training.py --stage devfull --out <scratch dir>
    python experiments/iot/m12/run_m12_11_local_training.py --stage full     # official run
Writes results/m12_11/. Experimental prototype; no operational claim. Every lead time, detection rate and false alarm
is measured on simulated scenarios only.
"""
import argparse
import hashlib
import io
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
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_10_vn_rain as m10  # noqa: E402  (simulate_node_vn, window_rain, GPM 2017-2023 loader; unchanged)

m7, m8, m9 = m10.m7, m10.m8, m10.m9  # m12_7, m12_8, m12_9, unchanged
tb = m7.tb
OUT = "results/m12_11"
P = "m12_11_"
PLAN = "artifacts/decisions/m12_11_plan.md"
DEV = "artifacts/decisions/m12_11_deviations.md"
BASE = "6d92c76"  # plan header
M7_PARAMS = "artifacts/results/m12_7/m12_7_sim_params.csv"
M10_DIR = "artifacts/results/m12_10"
M10_PARQUET = "results/m12_10/m12_10_sim_nodes.parquet"
PROV_SIM, PROV_RS = m10.PROV_SIM, m10.PROV_RS
RS_GPM, RS_MARKOV = m10.RS_GPM, m10.RS_MARKOV
H6, CAP = m10.H6, m7.CAP
SITES = m10.SITES
GPM_OLD_DIR = m10.GPM_DIR
GPM_NEW = {s: f"{GPM_OLD_DIR}/{s}_gpm_imerg_data_crawl_2010-01-01_2016-12-31.csv" for s in SITES}
GPM_NEW_SHA256_LF = {  # recorded in m12_11_deviations.md before the official run (plan section 1)
    "YenBai_001": "e4e43730b6e19636e6d62d04872535fcc4d20f7862785f92811104ad5144e73d",
    "LaiChau_001": "34a4e271a79534aa1a7a107407ac13d617f94358733594c1bcb825b097dbcbaf",
    "SonLa_001": "8ecf3d49925aca6a4de71d9fc2fabdcb01287bb88f6b0db5752d13f88c09fc4c",
}
YEARS = {"TRAIN_G": [2017, 2018], "VAL": [2019, 2020, 2021, 2022, 2023],
         "TEST_IN": list(range(2010, 2017)), "TEST_OUT": list(range(2010, 2017))}
DEV_YEARS = {k: [2017, 2018] for k in YEARS}  # dev never touches VAL/TEST years (as m12_10 D9)
SET_IDX = {"TRAIN_G": (0, 24), "VAL": (24, 32), "TEST_IN": (32, 40), "TEST_OUT": (40, 48)}
NODE_SETS = {"TRAIN_G": [3000], "VAL": [8000, 8100, 8200], "TEST_IN": [8000, 8100, 8200], "TEST_OUT": [8000, 8100, 8200]}
DEV_SETS = {"TRAIN_G": [3000], "VAL": [9000], "TEST_IN": [9000], "TEST_OUT": [9000]}
USED_SEEDS = set(range(3000, 3048)) | set(range(5000, 7048)) | set(range(9000, 9048))
PREFIX = "V11_"
MODELS = {
    "HGB": lambda: HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=17),
    "RF": lambda: make_pipeline(SimpleImputer(strategy="median", add_indicator=True),
                                RandomForestRegressor(n_estimators=300, min_samples_leaf=20, max_features=1.0,
                                                      random_state=17, n_jobs=-1)),
    "Ridge": lambda: make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler(),
                                   Ridge(alpha=1.0)),
}
SOURCES = ["M", "G"]
W2S = [f"W2_{s}_{m}" for s in SOURCES for m in MODELS]
DETECTORS = ["W1", "W2b"] + W2S
TEST_GROUPS = m8.TEST_GROUPS
FA_MAX, FA_TIME_MAX = m8.FA_MAX, m8.FA_TIME_MAX
COMPARISONS = [  # (a, b, question, role); plan section 5
    ("W2_G_HGB", "W1", "Q11a", "verdict"), ("W2_G_HGB", "W2b", "Q11a_prime", "verdict"),
    ("W2_G_HGB", "W2_M_HGB", "Q11b", "verdict"), ("W2_G_RF", "W2_M_RF", "Q11b", "descriptive"),
    ("W2_G_Ridge", "W2_M_Ridge", "Q11b", "descriptive"), ("W2_G_RF", "W1", "Q11c", "descriptive"),
    ("W2_G_Ridge", "W1", "Q11c", "descriptive"), ("W2_M_HGB", "W1", "reference_m12_10", "descriptive"),
    ("W2_M_RF", "W1", "Q11c", "descriptive"), ("W2_M_Ridge", "W1", "Q11c", "descriptive"),
]
PREEXISTING_UNTRACKED = m10.PREEXISTING_UNTRACKED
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


def det_meta(det):
    """train_source and model columns (G6); '-' for detectors without a forecaster."""
    if det.startswith("W2_"):
        _, s, m = det.split("_")
        return {"train_source": s, "model": m}
    return {"train_source": "-", "model": "-"}


# ----------------------------------------------------------------------------- GPM
def load_gpm_new():
    """G1 for the 2010-2016 files: LF SHA256 as recorded in the deviations, file unchanged against git, contiguous days,
    no NaN in May-Sep."""
    data, obs = {}, {}
    for site, p in GPM_NEW.items():
        with open(p, "rb") as f:
            raw = f.read()
        lf = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
        tracked = bool(git("ls-files", p))
        clean = tracked and subprocess.run(["git", "diff", "--quiet", "--", p]).returncode == 0
        df = pd.read_csv(p, parse_dates=["date"])
        days = df["date"]
        contiguous = (len(df) == 2557 and days.iloc[0] == pd.Timestamp("2010-01-01")
                      and bool((days.diff().dropna() == pd.Timedelta("1D")).all()))
        season = df[days.dt.month.between(5, 9)]
        nan_season = int(season[["rainfall_mm", "max_rainfall_intensity_mm_hr"]].isna().sum().sum())
        nan_rows = [str(d.date()) for d in df.loc[df[["rainfall_mm", "max_rainfall_intensity_mm_hr"]].isna().any(axis=1),
                                                  "date"]]
        obs[site] = {"sha256_lf": lf, "sha256_ok": lf == GPM_NEW_SHA256_LF[site], "git_tracked_clean": clean,
                     "rows": len(df), "contiguous_2010_2016": contiguous, "nan_may_sep": nan_season, "nan_dates": nan_rows}
        data[site] = df.set_index("date")[["rainfall_mm", "max_rainfall_intensity_mm_hr"]]
    ok = all(o["sha256_ok"] and o["git_tracked_clean"] and o["contiguous_2010_2016"] and o["nan_may_sep"] == 0
             for o in obs.values())
    return data, obs, ok


def rain_windows(sets, years, prefix):
    """m12_10 D3-D4 rewritten for any set (plan section 1): site-years by year then site, node k by name, k mod
    |site-years|, start offset rng(10000 + seed).integers(0, 94) days after 1 May."""
    rows = []
    for st, (a, b) in SET_IDX.items():
        if st not in sets:
            continue
        sy = [(y, s) for y in years[st] for s in SITES]
        specs = sorted((f"{prefix}{sb + i}", sb + i, i) for sb in sets[st] for i in range(a, b))
        for k, (name, seed, i) in enumerate(specs):
            year, site = sy[k % len(sy)]
            off = int(np.random.default_rng(m10.WINDOW_SEED + seed).integers(0, m10.MAX_OFFSET_DAYS + 1))
            start = pd.Timestamp(year=year, month=5, day=1) + pd.Timedelta(days=off)
            rows.append({"node_id": name, "set": st, "group": m7.group_of(i), "seed": seed, "k": k, "n_site_years": len(sy), "site": site, "year": year,
                         "start_offset_days": off, "start_date": str(start.date()),
                         "end_date": str((start + pd.Timedelta(days=m10.N_DAYS - 1)).date())})
    return pd.DataFrame(rows)


def windows_match_m12_10():
    """G2: the rewritten rule gives the m12_10 windows for the m12_10 sets."""
    sets = {k: v for k, v in m10.NODE_SETS.items() if k != "TRAIN"}
    yrs = {"VAL": m10.VAL_YEARS, "TEST_IN": m10.TEST_YEARS, "TEST_OUT": m10.TEST_YEARS}
    new = rain_windows(sets, yrs, "VN")
    old = pd.read_csv(os.path.join(M10_DIR, "m12_10_rain_windows.csv"))
    cols = ["node_id", "group", "seed", "k", "n_site_years", "site", "year", "start_offset_days", "start_date", "end_date"]
    new = new.sort_values("node_id").reset_index(drop=True)[cols]
    old = old.sort_values("node_id").reset_index(drop=True)[cols]
    return bool(new.equals(old)), new


# ----------------------------------------------------------------------------- nodes
def make_node_11(i, seed_base, nr, win, gpm):
    rain, info = m10.window_rain(win, gpm, "triangle")
    nd = m10.make_node_vn(i, seed_base, nr, rain, win, "triangle", info)
    name = f"{PREFIX}{seed_base + i}"
    nd["params"]["node_id"] = name
    nd.update(node=name, set=win["set"], info=info)
    return nd


def generate(sets, nr, wins, gpm):
    return [make_node_11(i, sb, nr, wins[f"{PREFIX}{sb + i}"], gpm)
            for st, (a, b) in SET_IDX.items() for sb in sets[st] for i in range(a, b)]


RAIN_OUTCOME_COLS = {"node_id", "runoff_mm", "et_mm", "deep_mm", "rain_in_mm", "failed", "t_f_bin", "n_bins", "t_f_utc",
                     "missing_frac", "rain_bin_frac", "provenance", "train_source"}


def train_g_matches_m12_7(nodes):
    """G2: TRAIN-G params equal m12_7_sim_params.csv except the columns that depend on rain (D-list in deviations)."""
    buf = io.StringIO()
    m7.sim_params_table(nodes).to_csv(buf, index=False, lineterminator="\n")
    buf.seek(0)
    new = pd.read_csv(buf, float_precision="round_trip")
    old = pd.read_csv(M7_PARAMS, float_precision="round_trip")
    old = old[old["group"] == "TRAIN"].reset_index(drop=True)
    cols = [c for c in old.columns if c not in RAIN_OUTCOME_COLS]
    bad = [c for c in cols if not new[c].equals(old[c])]
    return len(new) == len(old) == 24 and not bad, bad, cols


def col_equal(a, b):
    """Value equality, NaN-aware for numeric columns; dtype is ignored (m12_10 stores year as float because its TRAIN
    rows have no year)."""
    if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
        return len(a) == len(b) and np.array_equal(a.to_numpy(float), b.to_numpy(float), equal_nan=True)
    return a.astype(str).tolist() == b.astype(str).tolist()


def reproduce_vn5032(nr, gpm, model_m_hgb):
    """G2: simulate_node_vn reproduces m12_10 node VN5032 (params row, series, and Delta^ of H(S1))."""
    ok_w, wdf = windows_match_m12_10()
    win = wdf[wdf["node_id"] == "VN5032"].iloc[0].to_dict()
    rain, info = m10.window_rain(win, gpm, "triangle")
    nd = m10.make_node_vn(32, 5000, nr, rain, win, "triangle", info)
    buf = io.StringIO()
    m7.sim_params_table([nd]).to_csv(buf, index=False, lineterminator="\n")
    buf.seek(0)
    new = pd.read_csv(buf, float_precision="round_trip")
    old = pd.read_csv(os.path.join(M10_DIR, "m12_10_sim_params.csv"), float_precision="round_trip")
    old = old[old["node_id"] == "VN5032"].reset_index(drop=True)
    params_ok = set(new.columns) == set(old.columns) and all(col_equal(new[c], old[c]) for c in old.columns)
    series_ok = None
    if os.path.exists(M10_PARQUET):
        pq = pd.read_parquet(M10_PARQUET)
        pq = pq[pq["node_id"] == "VN5032"].reset_index(drop=True)
        dh = m8.delta_hat(nd, model_m_hgb)
        series_ok = (len(pq) == nd["n"]
                     and all(np.array_equal(pq[d].to_numpy(float), nd["X"][:, j], equal_nan=True) for j, d in enumerate(m7.SOIL))
                     and all((pq["label_" + d].to_numpy() == nd["labs"][:, j]).all() for j, d in enumerate(m7.SOIL))
                     and np.array_equal(pq["theta_true_Soil60cm"].to_numpy(), nd["theta"][:, 2])
                     and np.array_equal(pq["rain_mm"].to_numpy(), nd["rain_input"][:nd["n"]])
                     and np.array_equal(pq["delta_hat_6h"].to_numpy(), dh, equal_nan=True))
    return {"windows_equal_m12_10": ok_w, "vn5032_params_equal": bool(params_ok), "vn5032_series_and_dhat_equal": series_ok}


# ----------------------------------------------------------------------------- forecasters
def fit_all(train_m, train_g):
    """2 sources x 3 models, 60 cm, h = 6 h; pairs as m7.pairs (plan section 3)."""
    models, n_pairs = {}, {}
    for src, nodes in (("M", train_m), ("G", train_g)):
        blocks = [m7.pairs(s, H6, np.ones(s["n"], dtype=bool))[:2] for s in nodes]
        F = np.vstack([b[0] for b in blocks])
        y = np.concatenate([b[1][:, 2] for b in blocks])
        n_pairs[src] = len(F)
        for name, make in MODELS.items():
            models[(src, name)] = make().fit(F, y)
    return models, n_pairs


def scores(nd, models):
    """W1, W2b, W3 and xt, b from m8.rel_scores (unchanged, H = W2_M_HGB); every W2 variant = xt + Delta^ - b."""
    s, aux = m8.rel_scores(nd, models[("M", "HGB")])
    out = {"W1": s["W1"], "W2b": s["W2b"], "W3": s["W3"], "W2_M_HGB": s["W2"]}
    aux["dhats"] = {"M_HGB": aux["dhat"]}
    for (src, name), mdl in models.items():
        if (src, name) != ("M", "HGB"):
            dh = m8.delta_hat(nd, mdl)
            out[f"W2_{src}_{name}"] = aux["xt"] + dh - aux["b"]  # as W2 in m8.rel_scores
            aux["dhats"][f"{src}_{name}"] = dh
    return out, aux


def forecast_mae(test, models):
    """Descriptive MAE of the 6 h forecast at 60 cm on valid TEST pairs (plan section 3)."""
    rows = []
    for grp in TEST_GROUPS:
        nodes = [s for s in test if s["group"] == grp]
        err = {}
        since = []
        for s in nodes:
            t = m7.pair_t(s, H6, np.ones(s["n"], dtype=bool))
            if not len(t):
                continue
            X = s["X"]
            x0, y = X[t, 2], X[t + H6, 2]
            preds = {("P0", "-", "-"): x0, ("P1", "-", "-"): np.clip(x0 + H6 * (x0 - X[t - 6, 2]) / 6, 0, 100)}
            for (src, name), mdl in models.items():
                preds[("H", src, name)] = np.clip(x0 + mdl.predict(s["F"][t]), 0, 100)
            for k, v in preds.items():
                err.setdefault(k, []).append(np.abs(y - v))
            since.append(s["since"][t])
        since = np.concatenate(since) if since else np.array([])
        for (pred, src, name), e in err.items():
            e = np.concatenate(e)
            for sub, msk in (("all", np.ones(len(e), dtype=bool)), ("dry", since >= CAP), ("rain24h", since < CAP)):
                rows.append({"group": grp, "predictor": pred, "train_source": src, "model": name, "subset": sub,
                             "n_pairs": int(msk.sum()), "mae": float(e[msk].mean()) if msk.any() else np.nan,
                             "provenance": PROV_SIM, "rain_source": RS_GPM})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- thresholds, evaluation, rule
def select_thresholds(val, sc, ev):
    """m8 plan section 5 for every detector (m8.pick, m8.run_rel, m8.aggregate_rel unchanged); W3 on the m12_7 target."""
    sweep, chosen = [], {}
    for det in DETECTORS:
        cand = []
        for thr in m8.RHO_GRID:
            ag = m8.aggregate_rel(*m8.run_rel(val, sc, ev, det, thr))
            cand.append((float(thr), ag))
            sweep.append({"detector": det, "threshold": float(thr), "target": "danger_state", **ag, **det_meta(det)})
        best, nf = m8.pick(cand, lambda ag: ag["fa_per_30d"] <= FA_MAX and ag["fa_time_frac"] <= FA_TIME_MAX)
        chosen[det] = {"threshold": best[0], "no_feasible": nf, "target": "danger_state", "val": best[1]}
    cand = []
    for thr in m8.TAU_GRID:
        ag = m7.aggregate(m7.run_detector(val, sc, "W3", thr))
        cand.append((float(thr), ag))
        sweep.append({"detector": "W3", "threshold": float(thr), "target": "failure_m12_7", **ag, **det_meta("W3")})
    best, nf = m8.pick(cand, lambda ag: ag["fa_per_30d"] <= FA_MAX)
    chosen["W3"] = {"threshold": best[0], "no_feasible": nf, "target": "failure_m12_7", "val": best[1]}
    return chosen, pd.DataFrame(sweep)


def evaluate(test, sc, ev, thr):
    ev_by, agg, ev_rows, node_rows, w3_by = {}, {}, [], [], {}
    for grp in TEST_GROUPS:
        nodes = [s for s in test if s["group"] == grp]
        for det in DETECTORS:
            er, nrows = m8.run_rel(nodes, sc, ev, det, thr[det])
            ev_by[(grp, det)], agg[(grp, det)] = er, m8.aggregate_rel(er, nrows)
            ev_rows += [{**r, "detector": det, "threshold": thr[det], **det_meta(det)} for r in er]
            node_rows += [{**r, "detector": det, "threshold": thr[det], "target": "danger_state", **det_meta(det)}
                          for r in nrows]
        w3 = m7.run_detector(nodes, sc, "W3", thr["W3"])
        agg[(grp, "W3")] = m7.aggregate(w3)
        w3_by.update({r["node_id"]: r for r in w3})
        node_rows += [{**r, "detector": "W3", "threshold": thr["W3"], "target": "failure_m12_7", **det_meta("W3")}
                      for r in w3]
    return ev_by, agg, ev_rows, node_rows, w3_by


def compare(ev_by, agg, a, b):
    """Q2' rule of m12_8 plan section 6 for any detector pair (the logic of m8.q2p_verdict; checked equal to it in G2)."""
    per = {}
    for grp in TEST_GROUPS:
        d = m8.paired(ev_by[(grp, a)], ev_by[(grp, b)])
        x, y = agg[(grp, a)], agg[(grp, b)]
        row = {"n_paired": len(d), "median_diff_h": float(np.median(d)) if len(d) else None, "ci95_h": m8.bootstrap_ci(d)}
        if len(d) < m8.MIN_PAIRED:
            per[grp] = {**row, "evaluable": False}
            continue
        lead_ok = row["median_diff_h"] >= m8.LEAD_MIN
        det_ok = x["detection_rate"] >= y["detection_rate"]
        fa_ok = x["fa_per_30d"] <= y["fa_per_30d"] + m8.FA_TOL and x["fa_time_frac"] <= y["fa_time_frac"] + m8.FA_TIME_TOL
        per[grp] = {**row, "evaluable": True, "lead_ok": bool(lead_ok), "detection_ok": bool(det_ok),
                    "fa_ok": bool(fa_ok), "all_ok": bool(lead_ok and det_ok and fa_ok)}
    if not all(v["evaluable"] for v in per.values()):
        v = "NOT_EVALUABLE"
    else:
        v = "EARLIER" if all(v["all_ok"] for v in per.values()) else "NOT_EARLIER"
    return {"groups": per, "verdict": v}


def compare_matches_m8(ev_by, agg):
    """G2: compare() equals m8.q2p_verdict on (W1, W2 = W2_M_HGB, W2b)."""
    ren = {"W1": "W1", "W2": "W2_M_HGB", "W2b": "W2b"}
    e2 = {(g, k): ev_by[(g, v)] for g in TEST_GROUPS for k, v in ren.items()}
    a2 = {(g, k): agg[(g, v)] for g in TEST_GROUPS for k, v in ren.items()}
    ref = m8.q2p_verdict(e2, a2)
    ok = True
    for a, b in (("W2", "W1"), ("W2", "W2b"), ("W2b", "W1")):
        mine = compare(ev_by, agg, ren[a], ren[b])
        r = ref[f"{a}_vs_{b}"]
        ok &= json.dumps(mine, sort_keys=True, default=str) == json.dumps(
            {"groups": r["groups"], "verdict": r["verdict"]}, sort_keys=True, default=str)
    return bool(ok)


def summary_rows(agg, verdicts, ev_rows):
    rows = []
    for (grp, det), a in agg.items():
        flag = (a["fa_per_30d"] > FA_MAX or a.get("fa_time_frac", 0.0) > FA_TIME_MAX) if det != "W3" else None
        rows.append({"part": "warning", "group": grp, "detector": det, **a, "fa_constraint_exceeded": flag,
                     "provenance": PROV_SIM, "rain_source": RS_GPM, **det_meta(det)})
    df = pd.DataFrame(ev_rows)
    for (a, b, q, role), v in verdicts.items():
        for grp, g in v["groups"].items():
            j = m9.paired_frame(df, grp, a, b)
            ci = list(m9.cluster_boot(j)) if len(j) else [None, None]
            d = j["diff"].to_numpy() if len(j) else np.array([])
            ma, mb = det_meta(a), det_meta(b)
            rows.append({"part": "paired", "question": q, "role": role, "group": grp, "detector": f"{a}_vs_{b}",
                         "n_paired": g["n_paired"], "n_paired_nodes": int(j["node_id"].nunique()) if len(j) else 0,
                         "median_diff_h": g["median_diff_h"], "ci95_event_lo_h": g["ci95_h"][0],
                         "ci95_event_hi_h": g["ci95_h"][1], "ci95_node_lo_h": ci[0], "ci95_node_hi_h": ci[1],
                         "n_a_earlier": int((d > 0).sum()), "n_equal": int((d == 0).sum()), "n_a_later": int((d < 0).sum()),
                         "lead_ok": g.get("lead_ok"), "detection_ok": g.get("detection_ok"), "fa_ok": g.get("fa_ok"),
                         "all_ok": g.get("all_ok"), "verdict": v["verdict"], "provenance": PROV_SIM,
                         "rain_source": RS_GPM, "train_source": ma["train_source"], "model": ma["model"],
                         "train_source_b": mb["train_source"], "model_b": mb["model"]})
    return rows


# ----------------------------------------------------------------------------- figures
def figures(ev_df, sweep, thr):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "axes.labelsize": 7,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "pdf.fonttype": 42})
    W = 3.45

    def save(fig, name):
        fig.tight_layout(pad=0.5)
        for ext in ("pdf", "png"):
            fig.savefig(os.path.join(OUT, f"{P}{name}.{ext}"), dpi=200)
        plt.close(fig)

    names = {"W2_M_HGB": "HGB, học trên\nmưa Markov", "W2_G_HGB": "HGB, học trên\nmưa GPM",
             "W2_G_RF": "RF, học trên\nmưa GPM", "W2_G_Ridge": "Ridge, học trên\nmưa GPM"}
    fig, axes = plt.subplots(4, 2, figsize=(W, 5.2), sharex=True, sharey=True)
    for r, (det, name) in enumerate(names.items()):
        for c, grp in enumerate(TEST_GROUPS):
            ax = axes[r, c]
            d = m9.paired_frame(ev_df, grp, det, "W1")["diff"].to_numpy()
            ax.hist(np.clip(d, -15, 15), bins=np.arange(-15.5, 16, 1), color="#55A868")
            ax.axvline(0, color="k", lw=0.7)
            if len(d):
                ax.axvline(np.median(d), color="#C44E52", lw=1.0)
            med = f"{np.median(d):.1f}".replace(".", ",") if len(d) else "–"
            ax.text(0.03, 0.95, f"n = {len(d)}\nTV {med} h", transform=ax.transAxes, va="top")
            if r == 0:
                ax.set_title("TEST-in" if grp == "TEST_IN" else "TEST-out")
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        axes[r, 0].set_ylabel(f"{name}\nsố sự kiện")
    for c in range(2):
        axes[3, c].set_xlabel("lead W2 − lead W1 (h)")
    save(fig, "fig_paired")

    fig, ax = plt.subplots(figsize=(W, 2.4))
    style = {"W1": ("k", "W1 (đo)"), "W2_M_HGB": ("#8172B2", "W2 HGB, mưa Markov"), "W2_G_HGB": ("#55A868", "W2 HGB, mưa GPM"),
             "W2_G_RF": ("#DD8452", "W2 RF, mưa GPM"), "W2_G_Ridge": ("#4C72B0", "W2 Ridge, mưa GPM")}
    for det, (c, lab) in style.items():
        x = sweep[sweep["detector"] == det].sort_values("threshold")
        ax.plot(100 * x["fa_time_frac"], x["detection_rate"], "-o", ms=1.5, lw=0.8, color=c, label=lab)
        sel = x[x["threshold"] == thr[det]]
        ax.plot(100 * sel["fa_time_frac"], sel["detection_rate"], "s", ms=4, mfc="none", color=c)
    ax.axvline(100 * FA_TIME_MAX, color="0.6", lw=0.6, ls=":")
    ax.set_xlim(0, 15)
    ax.set_xlabel("thời gian báo giả trên VAL (%)")
    ax.set_ylabel("tỷ lệ phát hiện trên VAL")
    ax.legend(frameon=False, loc="lower right")
    save(fig, "fig_tradeoff_val")


# ----------------------------------------------------------------------------- main
def main(stage, out=None):
    global OUT
    if out:
        OUT = out  # devfull only
    t_start = time.time()
    gates = []
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m12_11 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}")
    m7.forecast_eval = m8.forbidden  # G4: no evaluation on the Pukrongta TEST half
    dev = stage in ("dev", "devfull")

    # ---- G1
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    gpm, gpm_obs, gpm_ok = m10.load_gpm()
    if dev:
        new_obs, new_ok = "not read (dev: 2017-2018 only)", True
    else:
        gnew, new_obs, new_ok = load_gpm_new()
        gpm = {s: pd.concat([gnew[s], gpm[s]]).sort_index() for s in SITES}
        assert all(g.index.is_unique for g in gpm.values())
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)  # TRAIN half only (m12_7 D6)
    del real
    with open(m10.M7_SIM_CHECK, encoding="utf-8") as f:
        nr_ok = json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"]
    g1 = sha_ok and gpm_ok and new_ok and nr_ok
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if g1 else "FAIL",
                  "observed": {"pukrongta_sha256": obs, "gpm_2017_2023": gpm_obs, "gpm_2010_2016": new_obs,
                               "noise_ranges_equal_m12_7": nr_ok}})
    log(f"G1 {gates[0]['status']}; gpm 2017-2023 ok {gpm_ok}; gpm 2010-2016 ok {new_ok}; noise ranges equal m12_7 {nr_ok}")
    if not g1:
        raise SystemExit("G1 FAIL")

    sets = DEV_SETS if dev else NODE_SETS
    years = DEV_YEARS if dev else YEARS
    wdf = rain_windows(sets, years, PREFIX)
    wins = {r["node_id"]: r for r in wdf.to_dict("records")}
    t0 = time.time()
    nodes = generate(sets, nr, wins, gpm)
    train_g = [s for s in nodes if s["set"] == "TRAIN_G"]
    val = [s for s in nodes if s["set"] == "VAL"]
    test = [s for s in nodes if s["set"] in TEST_GROUPS]
    ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in val + test}
    counts = {st: {"nodes": len(ns), "failed": int(sum(s["failed"] for s in ns)),
                   "events": sum(1 for s in ns for e in ev.get(s["node"], []) if not e[2]),
                   "excluded": sum(1 for s in ns for e in ev.get(s["node"], []) if e[2])}
              for st, ns in (("TRAIN_G", train_g), ("VAL", val), ("TEST_IN", [s for s in test if s["group"] == "TEST_IN"]),
                             ("TEST_OUT", [s for s in test if s["group"] == "TEST_OUT"]))}
    log(f"generated {len(nodes)} nodes in {time.time() - t0:.0f} s; events per set (true theta60, before any warning "
        f"evaluation): {json.dumps(counts)}")
    if stage == "dev":
        print(pd.DataFrame([{"node_id": s["node"], "set": s["set"], "site": wins[s["node"]]["site"],
                             "year": wins[s["node"]]["year"], "failed": s["failed"], "n_bins": s["n"]} for s in nodes]).to_string())
        return
    os.makedirs(OUT, exist_ok=True)

    # ---- forecasters (G4: TRAIN-M / TRAIN-G only)
    train_m = [m8.make_node(i, 3000, nr) for i in range(24)]
    fit_ok = (all(s["seed_base"] == 3000 and s["i"] < 24 for s in train_m + train_g)
              and len(train_m) == len(train_g) == 24)
    models, n_pairs = fit_all(train_m, train_g)
    log(f"models fitted (G4 checkpoint): pairs {json.dumps(n_pairs)} (TRAIN-M m12_7: {m8.M7_S1_PAIRS_6H}); "
        f"models {sorted(f'{s}_{m}' for s, m in models)}")

    # ---- G2
    g2_train, bad, cols = train_g_matches_m12_7(train_g)
    nodes2 = generate(sets, nr, wins, gpm)
    twice = all(m7.same_sim(a, b) and np.array_equal(a["rain_input"], b["rain_input"]) for a, b in zip(nodes, nodes2))
    del nodes2
    rep = reproduce_vn5032(nr, gpm, models[("M", "HGB")])
    g2 = (n_pairs["M"] == m8.M7_S1_PAIRS_6H and g2_train and twice and rep["windows_equal_m12_10"]
          and rep["vn5032_params_equal"] and rep["vn5032_series_and_dhat_equal"] is not False)
    g2_obs = {"train_m_n_pairs": n_pairs["M"], "train_g_n_pairs": n_pairs["G"],
              "train_g_params_equal_m12_7_except_rain_columns": g2_train, "differing_columns": bad,
              "excluded_rain_columns": sorted(RAIN_OUTCOME_COLS), "generated_twice_equal": twice, **rep}
    log(f"G2 checks: {json.dumps(g2_obs)}")

    # ---- thresholds on VAL (written before TEST)
    sc, aux = {}, {}
    for s in val:
        sc[s["node"]], aux[s["node"]] = scores(s, models)
    thr_full, sweep = select_thresholds(val, sc, ev)
    sweep = sweep.assign(provenance=PROV_SIM, rain_source=RS_GPM)
    write_csv(sweep, "threshold_sweep_val.csv")
    write_text(os.path.join(OUT, P + "thresholds.json"),
               json.dumps({"selected_on": "VAL virtual nodes " + str([s["node"] for s in val]),
                           "val_years": years["VAL"], "rule": "m12_8 plan section 5 (unchanged)",
                           "fa_max_per_30d": FA_MAX, "fa_time_max": FA_TIME_MAX, "provenance": PROV_SIM,
                           "rain_source": RS_GPM, "thresholds": thr_full}, indent=2, default=float) + "\n")
    thr = {d: v["threshold"] for d, v in thr_full.items()}
    log(f"thresholds written (G4 checkpoint): {json.dumps({d: [v['threshold'], v['no_feasible']] for d, v in thr_full.items()})}")

    # ---- TEST
    log("TEST warning evaluation starts")
    for s in test:
        sc[s["node"]], aux[s["node"]] = scores(s, models)
    ev_by, agg, ev_rows, node_rows, w3_by = evaluate(test, sc, ev, thr)
    verdicts = {c: compare(ev_by, agg, c[0], c[1]) for c in COMPARISONS}
    cmp_ok = compare_matches_m8(ev_by, agg)
    log(f"TEST evaluation done; verdicts {json.dumps({f'{q}:{a}_vs_{b}': v['verdict'] for (a, b, q, _r), v in verdicts.items()})}")
    g2 = g2 and cmp_ok
    gates.append({"gate_id": "G2_REPRODUCE", "status": "PASS" if g2 else "FAIL",
                  "observed": {**g2_obs, "compare_rule_equals_m8_q2p_verdict": cmp_ok}})
    mae = forecast_mae(test, models)
    write_csv(mae, "forecast_mae.csv")

    # ---- tables
    ev_df = pd.DataFrame(ev_rows).assign(provenance=PROV_SIM, rain_source=RS_GPM)
    write_csv(ev_df, "warning_events.csv")
    write_csv(pd.DataFrame(node_rows).assign(provenance=PROV_SIM, rain_source=RS_GPM), "warning_nodes.csv")
    write_csv(pd.DataFrame(summary_rows(agg, verdicts, ev_rows)), "warning_summary.csv")
    fd = []
    for w2 in ("W2_G_HGB", "W2_M_HGB"):
        view = {(g, "W1"): ev_by[(g, "W1")] for g in TEST_GROUPS}
        view.update({(g, "W2"): ev_by[(g, w2)] for g in TEST_GROUPS})
        f_ = m8.failure_descriptive(test, ev, view, w3_by)
        if len(f_):
            f_ = f_.assign(w2_variant=w2, rain_source=RS_GPM, model=det_meta(w2)["model"],
                           train_source=det_meta(w2)["train_source"])
        fd.append(f_)
    write_csv(pd.concat(fd, ignore_index=True), "failure_descriptive.csv")
    wdf = wdf.assign(rain_total_mm=[s["info"]["rain_total_mm"] for s in nodes], n_rain_days=[s["info"]["n_rain_days"] for s in nodes],
                     dropped_mm=[s["info"]["dropped_mm"] for s in nodes], provenance=PROV_RS, rain_source=RS_GPM,
                     train_source="-", model="-")
    write_csv(wdf, "rain_windows.csv")
    rr = [m10.rain_row(m10.simulate_node_vn(i, 3000, nr)["rain_input"], node_id=f"SIM{3000 + i}", set="TRAIN_M",
                       group="TRAIN", year=-1, provenance=PROV_SIM, rain_source=RS_MARKOV) for i in range(24)]
    rr += [m10.rain_row(s["rain_input"], node_id=s["node"], set=s["set"], group=s["group"], year=wins[s["node"]]["year"],
                        provenance=PROV_RS, rain_source=RS_GPM) for s in nodes]
    rdf = pd.DataFrame(rr).assign(row_type="node", train_source="-", model="-")
    rdf["period"] = np.where(rdf["year"] < 0, "markov", np.where(rdf["year"] <= 2013, "2010-2013", np.where(
        rdf["year"] <= 2016, "2014-2016", "2017-2023")))
    med = (rdf.groupby(["set", "period", "provenance", "rain_source"], sort=False)
           [["mm_per_day", "rain_bin_frac", "max_1h_mm", "max_3d_mm"]].median().reset_index()
           .assign(node_id="ALL", row_type="median", train_source="-", model="-"))
    write_csv(pd.concat([rdf, med], ignore_index=True), "rain_stats.csv")
    erows = []
    for s in val + test:
        for k, (t_c, t_e, excl) in enumerate(ev[s["node"]]):
            erows.append({"node_id": s["node"], "set": s["set"], "group": s["group"], "seed": s["seed"],
                          "site": wins[s["node"]]["site"], "year": wins[s["node"]]["year"], "failed": s["failed"],
                          "n_bins": s["n"], "theta_crit": s["params"]["theta_crit"], "event_no": k, "t_c": t_c, "t_e": t_e,
                          "duration_h": (t_e - t_c) / 6, "excluded": excl, "provenance": PROV_SIM, "rain_source": RS_GPM,
                          "train_source": "-", "model": "-"})
    write_csv(pd.DataFrame(erows), "events.csv")
    spt = m7.sim_params_table(nodes)
    spt = spt.assign(set=[s["set"] for s in nodes], model="-")
    write_csv(spt, "sim_params.csv")
    figures(ev_df, sweep, thr)
    log("tables and figures written")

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
    yrs = {st: sorted({int(wins[s["node"]]["year"]) for s in nodes if s["set"] == st}) for st in SET_IDX}
    test_years = set(yrs["TEST_IN"]) | set(yrs["TEST_OUT"])
    years_ok = dev or not (test_years & (set(yrs["TRAIN_G"]) | set(yrs["VAL"])))
    new_seeds = sorted(s["seed"] for s in val + test)
    seeds_ok = dev or not (set(new_seeds) & USED_SEEDS)
    g4 = fit_ok and i_fit < i_thr < i_test and years_ok and seeds_ok
    gates.append({"gate_id": "G4_NO_LEAKAGE", "status": "PASS" if g4 else "FAIL",
                  "observed": {"models_fit_on_train_m_train_g_only": fit_ok,
                               "log_order": {"fit": i_fit, "thresholds": i_thr, "test": i_test}, "years": yrs,
                               "test_years_disjoint": years_ok, "val_test_seeds_unused_before": seeds_ok,
                               "pukrongta_test_evaluation": "m7.forecast_eval replaced by a guard that raises; not called"}})
    changed = set(git("diff", "--name-only", BASE).splitlines()) | set(git("ls-files", "--others", "--exclude-standard").splitlines())
    allowed = set(GPM_NEW.values())
    unexpected = sorted(p_ for p_ in changed if p_ and "m12_11" not in p_ and p_ not in PREEXISTING_UNTRACKED
                        and p_ not in allowed)
    old_touched = sorted(p_ for p_ in changed if any(k in p_ for k in ("m12_7", "m12_8", "m12_9", "m12_10")))
    th = subprocess.run(["git", "diff", "--quiet", BASE, "--", "src/iot/quality/thresholds.py"]).returncode != 0
    gates.append({"gate_id": "G5_ONLY_NEW_M12_11_FILES", "status": "PASS" if not unexpected and not old_touched and not th else "FAIL",
                  "observed": {"base": BASE, "unexpected": unexpected, "m12_7_to_10_touched": old_touched,
                               "thresholds_py_changed": th, "allowed_gpm_files": sorted(allowed),
                               "preexisting_untracked_ignored": sorted(PREEXISTING_UNTRACKED)}})
    bad6 = []
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f), keep_default_na=False, na_values=[""])
            need = {"provenance", "rain_source", "train_source", "model"}
            if not need <= set(d.columns):
                bad6.append(f"{f}: missing {sorted(need - set(d.columns))}")
            elif (not set(d["provenance"]) <= {PROV_SIM, PROV_RS} or not set(d["rain_source"]) <= {RS_GPM, RS_MARKOV}
                  or not set(d["train_source"].astype(str)) <= {"M", "G", "-"}
                  or not set(d["model"].astype(str)) <= {"HGB", "RF", "Ridge", "-"}):
                bad6.append(f"{f}: {set(d['provenance'])} {set(d['rain_source'])} {set(d['train_source'])} {set(d['model'])}")
    gates.append({"gate_id": "G6_PROVENANCE", "status": "PASS" if not bad6 else "FAIL", "observed": bad6 or "ok"})
    overall = "PASS" if all(x["status"] == "PASS" for x in gates) else "FAIL"
    gates.sort(key=lambda x: x["gate_id"])
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_11", "overall_status": overall, "plan_commit": plan_commit,
                           "deviations_commit": dev_commit, "gates": gates, "events_per_set": counts, "thresholds": thr,
                           "no_feasible": {d: v["no_feasible"] for d, v in thr_full.items()},
                           "verdicts": {f"{q}:{a}_vs_{b}": {"role": r, **v} for (a, b, q, r), v in verdicts.items()}},
                          indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "pyarrow", "matplotlib", "scipy")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "node_sets": sets, "years": years, "set_index": SET_IDX, "sites": SITES,
           "gpm_files_2010_2016": GPM_NEW, "gpm_2010_2016_sha256_lf": GPM_NEW_SHA256_LF,
           "split": "triangle (m12_10 D5)", "models": {"HGB": str(MODELS["HGB"]()), "RF": str(MODELS["RF"]()),
                                                      "Ridge": str(MODELS["Ridge"]())},
           "target": "Delta Soil60cm over 6 h", "feature_names": m7.FEATURE_NAMES, "noise_ranges": nr,
           "comparisons": COMPARISONS, "rain_outcome_columns_excluded_in_G2": sorted(RAIN_OUTCOME_COLS),
           "provenance": [PROV_SIM, PROV_RS]}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2, default=str) + "\n")
    log(f"m12_11 done: {overall}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
    if stage == "full":
        mirror()


def mirror():
    dst = "artifacts/results/m12_11"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(OUT)):
        if not f.endswith(".parquet"):
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "devfull", "full"], required=True)
    ap.add_argument("--out", default=None, help="output dir for --stage devfull (pipeline test on dev seeds)")
    a = ap.parse_args()
    if a.stage == "devfull" and not a.out:
        raise SystemExit("--stage devfull needs --out outside results/")
    main(a.stage, a.out if a.stage == "devfull" else None)
