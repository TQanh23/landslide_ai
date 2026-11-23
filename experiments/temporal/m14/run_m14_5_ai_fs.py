"""m14_5: machine-learning forecast of FS < 1 on virtual sensors, an upper bound inside the simulation.

Plan: artifacts/decisions/m14_5_plan.md; deviations: artifacts/decisions/m14_5_deviations.md.
Imported, not copied: m14_2 (tasks, execute, season_axis, crossings, fs_infinite_slope, crawl, grid constants),
m14_3 (make_node, danger_starts, truth_cells, ws_score, cell_metrics, boot, scored, summary, seed checks) and m14_4
(rain72, the WSR alarm and its selected parameters). New here: the 2010-2016 HYDRUS extension (TRAIN only), the 21
features of plan section 2, the soft label of section 3, the models, the tau selection of section 4 and the scoring of
section 5, where the AI alarms go through the same per-cell scoring loop as WSR (kappa = 1, r = 80 mm).
Provenance: HYDRUS h, theta, FS: model output (SIMULATED); node series SIMULATED_SENSOR (noise ranges
THIRD_PARTY_SENSOR, m12_7 D6); GPM rain HISTORICAL_REMOTE_SENSING; AI probabilities are model output, not measurements.
The truth is FS < 1 of a model, not a real landslide; the result is an upper bound inside the simulation, not
performance on measured data. Experimental prototype; no operational claim.

Stages (run from the repo root, in this order; each logs with an increasing sequence number to m14_5_run_log.txt):
    python experiments/temporal/m14/run_m14_5_ai_fs.py extend   # TT rain 2010-2016, 126 HYDRUS runs, G2
    python experiments/temporal/m14/run_m14_5_ai_fs.py count    # TRAIN danger episodes, stop rule
    python experiments/temporal/m14/run_m14_5_ai_fs.py dev      # 1 TRAIN + 1 SELECT run, 2 nodes (no EVAL)
    python experiments/temporal/m14/run_m14_5_ai_fs.py train
    python experiments/temporal/m14/run_m14_5_ai_fs.py select   # writes m14_5_selected.json
    python experiments/temporal/m14/run_m14_5_ai_fs.py eval
    python experiments/temporal/m14/run_m14_5_ai_fs.py report   # G6 pytest, gate_result, environment
    python experiments/temporal/m14/run_m14_5_ai_fs.py mirror   # after the report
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
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))

from src.temporal.warning.detectors import baseline, compensate, episodes, hold_alarm, layer0  # noqa: E402


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M4 = load_module(os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_m14_4_sensor_depth.py"),
                 "run_m14_4_sensor_depth")
M3, M2, M1 = M4.M3, M4.M2, M4.M1
sha256, jdump, git = M1.sha256, M1.jdump, M1.git

OUT = "results/m14_5"
DATA = "data/m14_5"
P = "m14_5_"
PLAN = "artifacts/decisions/m14_5_plan.md"
DEV = "artifacts/decisions/m14_5_deviations.md"
M144 = "results/m14_4"
M144_MANIFEST = "artifacts/results/m14_4/m14_4_mirror_manifest.json"
TT_GPM = os.path.join(DATA, "gpm_TT.csv")
PROV_MODEL, PROV_SENSOR, PROV_RAIN, PROV_THIRD = ("SIMULATED", "SIMULATED_SENSOR", "HISTORICAL_REMOTE_SENSING",
                                                  "THIRD_PARTY_SENSOR")
BPH, K_NODES, CELL = M3.BPH, M3.K_NODES, M3.CELL
DOMAIN = M3.DOMAIN_COLUMNS  # B1, B2'(150), B2'(300)
SITES = list(M2.EVENTS)
# plan section 1
TRAIN_YEARS = tuple(range(2010, 2017))
SELECT_YEARS, EVAL_YEARS = M3.SELECT_YEARS, M3.EVAL_YEARS
GPM_START, GPM_END = "2010-01-01", "2016-12-31"
N_WORKERS = 8  # HYDRUS threads (machine memory; m14_2 used 14, results do not depend on it)
CRAWL_TRIES = 3
G2_RUN = "MCC_ROSETTA3_Ks1_B1_ET0_2017"
G2_TOL = 1e-9
MIN_POSITIVES = 50
SEED_TRAIN0 = 150000  # 150000 + 10 r' + k
M143_SEEDS = range(140000, 142095)
# plan section 2
DEPTHS = (20, 40, 60)
X_WIN, R3_LAG, R24_LAG, V_WIN = 36, 18, 144, 144  # bins
FEATURES = ([f"x_{d}" for d in DEPTHS] + [f"d7_{d}" for d in DEPTHS] + [f"d30_{d}" for d in DEPTHS]
            + [f"r3_{d}" for d in DEPTHS] + [f"r24_{d}" for d in DEPTHS] + [f"valid24_{d}" for d in DEPTHS]
            + ["rain_1h", "rain_24h", "rain_72h"])
FEATURES_60R = [f"{p}_60" for p in ("x", "d7", "d30", "r3", "r24", "valid24")] + ["rain_1h", "rain_24h", "rain_72h"]
FORBIDDEN = ("c_kpa", "phi", "z_cm", "beta", "soil", "column", "site", "year", "doy", "day", "theta", "h_", "fs",
             "noiseless", "tilt", "Dv")
GRU_IN = ["xt_20", "xt_40", "xt_60", "m_20", "m_40", "m_60", "rain_1h"]
GRU_STEPS = 72
# plan section 3
H_LABEL, H_LABEL6 = 24, 6
SEEDS = (17, 29, 41, 53, 67)
HGB_PARAMS = dict(learning_rate=0.05, max_iter=200, max_leaf_nodes=31, min_samples_leaf=100, l2_regularization=1.0,
                  max_features=0.8, early_stopping=False)
GRU_CFG = {"hidden": 32, "layers": 1, "lr": 1e-3, "batch": 512, "epochs": 10, "neg_frac": 0.1, "neg_weight": 10.0}
# plan section 4
TAU = np.logspace(-4, 0, 60)
FA_SUB = 1.0
WSR = "WSR_k1_r80"
WSR_KAPPA, WSR_R = 1, 80
# plan section 5
N_BOOT, BOOT_SEED, TOL = M3.N_BOOT, M3.BOOT_SEED, M3.TOL
DDET_MIN, DFA_MAX = 0.05, 0.2
RATIO_MIN, LOSO_FA_MAX, HGB_MIN = 0.8, 1.0, 0.1
G1_TOL = 1e-9
EP_COLS = M4.EP_COLS
STATEMENT = ("Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật; kết quả là giới hạn trên trong mô phỏng, "
             "không phải hiệu năng trên dữ liệu đo.")

# ----------------------------------------------------------------------------- log with a durable sequence number
SEQ = {"n": None, "path": None}


def set_out(out):
    global OUT
    OUT = out
    os.makedirs(OUT, exist_ok=True)
    SEQ.update(n=None, path=os.path.join(OUT, P + "run_log.txt"))


def last_seq():
    if not os.path.exists(SEQ["path"]):
        return 0
    with open(SEQ["path"], encoding="utf-8") as f:
        n = [int(line[1:6]) for line in f if line.startswith("#")]
    return max(n, default=0)


def log(msg):
    """Append '#NNNNN <utc> msg' (flush, fsync); returns the sequence number (G5 uses it, not the clock)."""
    if SEQ["n"] is None:
        SEQ["n"] = last_seq()
    SEQ["n"] += 1
    line = f"#{SEQ['n']:05d} {datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    with open(SEQ["path"], "a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())
    print(line, flush=True)
    return SEQ["n"]


def write_text(path, text):
    M1.write_text(path, text)


def write_json(name, obj):
    write_text(os.path.join(OUT, P + name), jdump(obj, indent=2) + "\n")


def read_json(name):
    with open(os.path.join(OUT, P + name), encoding="utf-8") as f:
        return json.load(f)


def update_json(name, key, value):
    p = os.path.join(OUT, P + name)
    d = read_json(name) if os.path.exists(p) else {}
    d[key] = value
    write_json(name, d)


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def set_gate(gate):
    p = os.path.join(OUT, P + "gate_result.json")
    d = read_json("gate_result.json") if os.path.exists(p) else {"task": "m14_5", "gates": {}}
    d["gates"][gate["gate_id"]] = gate
    write_json("gate_result.json", d)
    log(f"{gate['gate_id']} {gate['status']}: {jdump(gate['observed'])[:1500]}")


def require(*names):
    miss = [n for n in names if not os.path.exists(os.path.join(OUT, P + n))]
    if miss:
        raise SystemExit(f"previous stage output missing: {miss}")


# ----------------------------------------------------------------------------- inputs and context
def check_inputs():
    """G1 hashes: m14_2 (6 files, m14_3 D1) and m14_3 outputs (m14_4 check_inputs), every m14_4 output; the frozen
    YenBai_001 GPM files are checked by rain.load_gpm against config/simulator_v1.yaml."""
    out = M4.check_inputs()
    man = json.load(open(M144_MANIFEST, encoding="utf-8"))["files"]
    for f, v in man.items():
        got = sha256(os.path.join(M144, f))
        out[f"m14_4/{f}"] = {"sha256": got, "expected": v["sha256"], "match": got == v["sha256"]}
    M3.rain_mod.load_gpm(M3.SITE_YB)  # raises on a SHA256 mismatch (2010-2016 and 2017-2023 files)
    out["gpm/YenBai_001 (config/simulator_v1.yaml)"] = {"match": True}
    return out


def load_tt():
    """TT rain: 2010-2016 downloaded here (data/m14_5), 2017-2023 = data/m14_2/gpm_TT.csv (read only)."""
    a = pd.read_csv(TT_GPM, parse_dates=["date"]).set_index("date")
    b = M2.load_site_gpm("TT")
    g = pd.concat([a, b]).sort_index()
    assert g.index.is_unique
    return g


def context():
    sim = M3.load_simulator_config()
    return {"sim": sim, "rho": float(sim["thresholds"]["per_site"][M3.SITE_YB]["W1_rho"]),
            "vgd": pd.read_csv(M2.VG).set_index("config").to_dict("index"),
            "gamma_d": float(pd.read_csv(M1.SOIL).iloc[0]["gamma_kN_m3"]),
            "site_df": pd.read_csv(os.path.join(M3.M142, "m14_2_sites.csv")).set_index("site"),
            "gpm": {"TT": load_tt(), "MCC": M3.rain_mod.load_gpm(M3.SITE_YB)}}  # m14_2 D17: MCC = YenBai_001


# ----------------------------------------------------------------------------- extend (plan section 1.1)
def crawl_tt():
    """m14_2 crawl() with the date range 2010-01-01 to 2016-12-31 and the folder data/m14_5; centres from
    m14_2_sites.csv (no LSA file read). Only TT and the YenBai_001 check point are requested (MCC = YenBai_001 cell)."""
    site_df = pd.read_csv(os.path.join(M3.M142, "m14_2_sites.csv")).set_index("site", drop=False)
    saved = {k: getattr(M2, k) for k in ("GPM_START", "GPM_END", "GPM_DIR", "EVENTS", "sites")}
    M2.GPM_START, M2.GPM_END, M2.GPM_DIR = GPM_START, GPM_END, DATA
    M2.EVENTS = {"TT": saved["EVENTS"]["TT"]}
    M2.sites = lambda: site_df
    try:
        for i in range(CRAWL_TRIES):
            try:
                M2.crawl()
                return i + 1
            except (Exception, SystemExit) as e:  # Earth Engine error: retry (plan section 1.1, 3 attempts)
                log(f"crawl attempt {i + 1} failed: {e}")
        return None
    finally:
        for k, v in saved.items():
            setattr(M2, k, v)


def train_tasks():
    """R-GPM ET 0 tasks of m14_2 tasks() for 2010-2016 and the domain columns, in the order (soil, column, site,
    year); r' = position. tasks() reads M1.YEARS, set for the call only."""
    old = M1.YEARS
    M1.YEARS = list(TRAIN_YEARS)
    try:
        tl = M2.tasks("official", SITES)
    finally:
        M1.YEARS = old
    tl = [t for t in tl if t["exp"] == "R_GPM" and t["column"] in DOMAIN]
    tl.sort(key=lambda t: (M2.SOILS.index(t["soil"]), DOMAIN.index(t["column"]), SITES.index(t["site"]), t["year"]))
    for i, t in enumerate(tl):
        t["r"] = i
    assert len(tl) == len(M2.SOILS) * len(DOMAIN) * len(SITES) * len(TRAIN_YEARS) == 126
    return tl


def stage_extend(exe):
    os.makedirs(DATA, exist_ok=True)
    log(f"extend start; plan commit {git('log', '-1', '--format=%h', '--', PLAN)}; exe {exe}")
    sha = check_inputs()
    log(f"G1 input SHA256: {sum(v['match'] for v in sha.values())}/{len(sha)} match")
    if not all(v["match"] for v in sha.values()):
        raise SystemExit("input SHA256 mismatch: stop (prompt step 0)")
    if os.path.exists(TT_GPM):
        tries = "file exists (downloaded once)"
    else:
        tries = crawl_tt()
        if tries is None:
            raise SystemExit("TT rain not downloaded after 3 attempts: record a deviation (TRAIN = 63 MCC runs)")
    log(f"TT rain 2010-2016: {TT_GPM} sha256 {sha256(TT_GPM)} ({tries})")
    yb_new = pd.read_csv(os.path.join(DATA, f"gpm_{M3.SITE_YB}.csv"), parse_dates=["date"]).set_index("date")
    yb_old = M3.rain_mod.load_gpm(M3.SITE_YB).loc[GPM_START:GPM_END]
    d = (yb_new["rainfall_mm"] - yb_old["rainfall_mm"]).dropna()
    yb_chk = {"n_days": int(len(d)), "n_days_differ_gt_1e-6": int((d.abs() > 1e-6).sum()),
              "n_differ_on_day_1": int(((d.abs() > 1e-6) & (d.index.day == 1)).sum()),
              "max_abs_diff_mm": float(d.abs().max()), "sum_old_mm": float(yb_old["rainfall_mm"].sum()),
              "sum_new_mm": float(yb_new["rainfall_mm"].sum()),
              "note": "descriptive: YenBai_001 re-download vs the frozen file (m14_2 D15/D17); not used as input"}
    log(f"YenBai_001 2010-2016 re-download vs frozen file: {jdump(yb_chk)}")
    ctx = context()
    tl = train_tasks()
    g2t = {"exp": "R_GPM", "name": "G2_" + G2_RUN, "site": "MCC", "year": 2017, "soil": "ROSETTA3_Ks1",
           "column": "B1", "et": 0.0}
    ws_root = os.path.abspath(os.path.join(OUT, "hydrus_ws"))
    os.makedirs(ws_root, exist_ok=True)
    t0 = time.time()
    rows, obs = [], {}
    with ThreadPoolExecutor(max_workers=N_WORKERS) as ex:
        futs = [ex.submit(M2.execute, exe, ws_root, t, ctx["gpm"], ctx["vgd"]) for t in [g2t] + tl]
        for i, f in enumerate(futs):
            row, o = f.result()
            rows.append(row)
            if o is not None:
                obs[row["name"]] = o
            if row["status"] != "OK":
                log(f"run {row['name']}: {row['status']}; {str(row.get('error_msg', ''))[:80]}")
            if (i + 1) % 20 == 0:
                log(f"{i + 1}/{len(futs)} HYDRUS runs done")
    runs = pd.DataFrame(rows)
    tr = runs[runs["name"] != g2t["name"]].copy()
    tr["r"] = [t["r"] for t in tl]
    write_csv(tr, "run_status.csv")
    log(f"HYDRUS: {len(runs)} runs ({len(tr)} TRAIN + G2), status {runs['status'].value_counts().to_dict()}, "
        f"{time.time() - t0:.0f} s")
    long = pd.concat([o.assign(exp="R_GPM", soil=t["soil"], column=t["column"], run=t["name"])
                      for t in tl if t["name"] in obs for o in [obs[t["name"]]]], ignore_index=True)
    long["provenance"] = PROV_MODEL
    long.to_parquet(os.path.join(OUT, P + "hydrus_obs_train.parquet"), index=False)
    # G2: m14_5 code path reproduces m14_2 on MCC 2017 Rosetta Ks x 1 B1; every TRAIN run OK; balance and rain (G3 m14_2)
    ref = pd.read_parquet(os.path.join(M3.M142, "m14_2_hydrus_obs.parquet"))
    ref = ref[ref["run"] == G2_RUN].reset_index(drop=True)
    new = obs.get(g2t["name"])
    cols = ["time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM]
    same = new is not None and len(new) == len(ref) and bool(np.allclose(
        new[cols].to_numpy(float), ref[cols].to_numpy(float), atol=G2_TOL, rtol=0, equal_nan=True))
    diff = float(np.nanmax(np.abs(new[cols].to_numpy(float) - ref[cols].to_numpy(float)))) if same else None
    g3 = M2.gate_g3([r for r in rows if r["name"] != g2t["name"]])
    all_ok = bool((tr["status"] == "OK").all())
    set_gate({"gate_id": "G2_HYDRUS_EXTENSION", "status": "PASS" if same and all_ok and g3["status"] == "PASS"
              else "FAIL", "observed": {"reproduce_m14_2": {"run": G2_RUN, "rows": [len(ref), 0 if new is None
                                                                                  else len(new)],
                                                            "max_abs_diff": diff, "tol": G2_TOL, "match": same},
                                        "train_runs": len(tr), "train_status": tr["status"].value_counts().to_dict(),
                                        "balance_rain_m14_2_G3": g3["observed"], "balance_rain_status": g3["status"]}})
    update_json("experiment_config.json", "extend", {
        "plan_commit": git("log", "-1", "--format=%h", "--", PLAN), "inputs_sha256": {k: v.get("expected")
                                                                                       for k, v in sha.items()},
        "train_runs": {"soils": M2.SOILS, "columns": DOMAIN, "sites": SITES, "years": TRAIN_YEARS, "n": len(tl),
                       "order": "soil, column, site, year (r')", "exp": "R_GPM, ET 0, m14_2 tasks/execute"},
        "rain": {"MCC": "frozen YenBai_001 2010-2016 file (config/simulator_v1.yaml, m14_2 D17)",
                 "TT": {"path": TT_GPM, "sha256": sha256(TT_GPM), "range": [GPM_START, GPM_END],
                        "code": "m14_2 crawl() (m12_11 crawl), date range and folder set for the call"},
                 "TT_2017_2023": M2.gpm_path("TT"), "YenBai_001_redownload_check": yb_chk},
        "hydrus": {"workers": N_WORKERS, "timeout_s": M2.HYDRUS_TIMEOUT_S, "g2_run": G2_RUN}})
    log("extend done")


# ----------------------------------------------------------------------------- runs, nodes
def train_runs():
    rs = pd.read_csv(os.path.join(OUT, P + "run_status.csv"))
    rs["split"], rs["role"] = "TRAIN", "domain"
    rs["year"] = rs["year"].astype(int)
    return rs


def obs_train():
    cols = ["run", "time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM]
    ob = pd.read_parquet(os.path.join(OUT, P + "hydrus_obs_train.parquet"), columns=cols)
    return {n: g.drop(columns="run").reset_index(drop=True) for n, g in ob.groupby("run", sort=False)}


def obs_m142(names):
    cols = ["run", "time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM]
    ob = pd.read_parquet(os.path.join(M3.M142, "m14_2_hydrus_obs.parquet"), columns=cols,
                         filters=[("run", "in", list(names))])
    return {n: g.drop(columns="run").reset_index(drop=True) for n, g in ob.groupby("run", sort=False)}


def eval_runs(split):
    """SELECT / EVAL runs of m14_3 run_table (r sets the m14_3 seeds), domain columns only."""
    rt = M3.run_table()
    return rt[(rt["split"] == split) & (rt["role"] == "domain") & rt["usable"]].reset_index(drop=True)


def node_seed(t, k):
    return (SEED_TRAIN0 if t["split"] == "TRAIN" else M3.SEED0) + 10 * int(t["r"]) + k


def node_series(t, o, ctx, n_nodes=K_NODES, noiseless=True):
    """m14_3 run_series with the three channels kept: noiseless 100 theta (20/40/60, 6 bins per hour) and the
    measured X of K nodes made by m14_3 make_node with the same inputs (seed 140000 + 10 r + k or 150000 + 10 r' + k)."""
    th = o[M3.DEPTH_COLS].to_numpy()
    out = [{"mode": "noiseless", "k": -1, "seed": -1, "X": np.repeat(100.0 * th, BPH, axis=0)}] if noiseless else []
    rain = M1.season_rain(ctx["gpm"][t["site"]], t["year"])
    n_full = BPH * 24 * len(rain)
    rain_bins = np.repeat(rain.to_numpy() / 144.0, 144)
    lh = M3.local_hour(n_full)
    for k in range(n_nodes):
        seed = node_seed(t, k)
        X, _ = M3.make_node(seed, k, th, rain_bins, lh, ctx["sim"], n_full)
        out.append({"mode": "measured", "k": k, "seed": seed, "X": X})
    return out


# ----------------------------------------------------------------------------- truth and labels (plan 1.3, 3)
def run_truth(t, o, ctx):
    cells = M3.truth_cells(t, o, ctx)
    _, local, mask = M2.season_axis(t["year"], len(o))
    return cells, local, np.asarray(mask)


def soft_label(cells, n_hours, horizon):
    """f(k) = share of the run's grid cells (every z, c', phi', beta, failing or not) with a danger start in
    (k, k + horizon]."""
    k = np.arange(n_hours)
    hit = np.zeros(n_hours)
    for c in cells:
        s = np.sort(c["k"])
        hit += (np.searchsorted(s, k + horizon, "right") - np.searchsorted(s, k, "right")) > 0
    return hit / len(cells)


def label_rows(mask, n_hours):
    """Hours in local 1 May - 31 Oct with the full 24 h after them inside the HYDRUS series."""
    k = np.arange(n_hours)
    return mask & (k + H_LABEL <= n_hours - 1)


def stage_count():
    require("hydrus_obs_train.parquet", "run_status.csv")
    log("count start")
    ctx = context()
    rs = train_runs()
    obs = obs_train()
    rows = []
    for t in rs.to_dict("records"):
        o = obs[t["name"]]
        cells, local, _ = run_truth(t, o, ctx)
        for c in cells:
            for j in c["k"]:
                rows.append({**dict(zip(CELL, c["key"])), "site": t["site"], "year": t["year"],
                             "t_fs_hour": int(j), "t_fs_local_date": str(local[j].date())})
    ep = pd.DataFrame(rows, columns=CELL + ["site", "year", "t_fs_hour", "t_fs_local_date"])
    n = len(ep)
    out = {"n_cell_episodes": n, "min_required": MIN_POSITIVES,
           "n_distinct_rain_events_site_x_local_date": int(ep[["site", "t_fs_local_date"]].drop_duplicates().shape[0]),
           "n_cells_with_episode": int(ep[CELL].drop_duplicates().shape[0]) if n else 0,
           "by_soil_column": ep.groupby(["soil", "column"]).size().rename("n").reset_index().to_dict("records"),
           "by_site": ep.groupby("site").size().to_dict(), "by_year": ep.groupby("year").size().to_dict(),
           "status": "OK" if n >= MIN_POSITIVES else "INSUFFICIENT_POSITIVES"}
    write_json("train_counts.json", out)
    write_csv(ep, "train_episodes.csv")
    log(f"TRAIN danger episodes by cell: {n}; distinct rain events {out['n_distinct_rain_events_site_x_local_date']}; "
        f"status {out['status']}")
    if n < MIN_POSITIVES:
        write_json("verdict.json", {"verdict": "INSUFFICIENT_POSITIVES", "train_counts": out, "statement": STATEMENT})
        raise SystemExit("INSUFFICIENT_POSITIVES: stop before training (plan section 1.3)")
    log("count done")


# ----------------------------------------------------------------------------- features (plan section 2)
def node_features(X, rain_h, r72):
    """X: (6 n, 3) node bins 20/40/60 cm; rain_h: hourly HYDRUS rain (mm); r72: m14_4 rain72 per hour.
    Row k is decided at bin b = 6k + 5 from bins <= b only. x~ = R0 (layer0) + jump compensation, as ws_score.
    Returns (DataFrame of FEATURES, GRU input array (n, 7): x~ at b, valid mask at b, rain_1h)."""
    n = X.shape[0] // BPH
    b = BPH * np.arange(n) + BPH - 1
    F, G = {}, np.zeros((n, len(GRU_IN)), dtype=np.float32)
    for j, d in enumerate(DEPTHS):
        x = np.asarray(X[:, j], dtype=float)
        ok = ~layer0(x)
        xt, _ = compensate(x, ok)
        last = pd.Series(xt).ffill(limit=X_WIN - 1).to_numpy()  # last valid x~ in (b - 36, b]
        F[f"x_{d}"] = last[b]
        F[f"d7_{d}"] = (xt - baseline(xt))[b]  # the W1 score at b
        F[f"d30_{d}"] = M3.ws_score(x)[2][b]  # the WS score at b

        def lag(L):
            return np.where(b - L >= 0, xt[np.maximum(b - L, 0)], np.nan)

        F[f"r3_{d}"] = xt[b] - lag(R3_LAG)
        F[f"r24_{d}"] = xt[b] - lag(R24_LAG)
        c = np.r_[0, np.cumsum(ok)]
        F[f"valid24_{d}"] = (c[b + 1] - c[np.maximum(b + 1 - V_WIN, 0)]) / V_WIN
        G[:, j] = xt[b]
        G[:, 3 + j] = ok[b]
    k = np.arange(n)
    cs = np.r_[0.0, np.cumsum(rain_h[:n])]
    F["rain_1h"] = rain_h[:n]
    F["rain_24h"] = cs[k + 1] - cs[np.maximum(0, k + 1 - 24)]
    F["rain_72h"] = r72[:n]
    G[:, 6] = rain_h[:n]
    return pd.DataFrame(F)[FEATURES].astype(np.float32), G


def run_rain(t, n_hours, ctx):
    d, r72 = M4.rain72(t, n_hours, ctx)
    return np.repeat(d / 24.0, 24)[:n_hours], r72


def causality_check(items, ctx):
    """G4: for (t, o, node) items, 20 hours each from rng(17): bins after b (and rain after k) set to NaN leave the
    features (and the GRU input) at b unchanged."""
    rng = np.random.default_rng(BOOT_SEED)
    n_cmp, bad = 0, []
    for t, o, s in items:
        rain_h, r72 = run_rain(t, len(o), ctx)
        F, G = node_features(s["X"], rain_h, r72)
        for k in sorted(rng.choice(np.arange(GRU_STEPS, len(o)), 20, replace=False)):
            b = BPH * k + BPH - 1
            X2 = s["X"].astype(float).copy()
            X2[b + 1:] = np.nan
            rh2, r722 = rain_h.copy(), r72.copy()
            rh2[k + 1:], r722[k + 1:] = np.nan, np.nan
            F2, G2 = node_features(X2, rh2, r722)
            same = (np.array_equal(F.iloc[k].to_numpy(), F2.iloc[k].to_numpy(), equal_nan=True)
                    and np.array_equal(G[k - GRU_STEPS + 1:k + 1], G2[k - GRU_STEPS + 1:k + 1], equal_nan=True))
            n_cmp += 1
            if not same:
                bad.append((t["name"], s["k"], int(k)))
    return {"n_nodes": len(items), "n_hours_checked": n_cmp, "n_changed": len(bad), "changed": bad[:10]}


def g4_names():
    bad = [f for f in FEATURES if any(x.lower() in f.lower() for x in FORBIDDEN)]
    return {"n_features": len(FEATURES), "order_as_plan": FEATURES, "forbidden_hits": bad,
            "hgb60r_subset": all(f in FEATURES for f in FEATURES_60R), "ok": len(FEATURES) == 21 and not bad}


# ----------------------------------------------------------------------------- rows of one run
def run_rows(t, o, ctx, n_nodes=K_NODES, noiseless=False):
    """Features of every node and hour of one run, the soft labels f24 and f6 and the label-row mask."""
    cells, local, mask = run_truth(t, o, ctx)
    nh = len(o)
    rain_h, r72 = run_rain(t, nh, ctx)
    lab = {"f24": soft_label(cells, nh, H_LABEL), "f6": soft_label(cells, nh, H_LABEL6),
           "rows": label_rows(mask, nh)}
    out = []
    for s in node_series(t, o, ctx, n_nodes, noiseless=noiseless):
        F, G = node_features(s["X"], rain_h, r72)
        out.append({**s, "F": F, "G": G})
    return out, lab, cells, local, mask, r72


def meta_cols(t, s, rows):
    return pd.DataFrame({"run": t["name"], "r": int(t["r"]), "split": t["split"], "soil": t["soil"],
                         "column": t["column"], "site": t["site"], "year": int(t["year"]), "node_k": s["k"],
                         "seed": s["seed"], "hour": np.flatnonzero(rows)})


# ----------------------------------------------------------------------------- models (plan section 3)
MODELS = ["HGB", "LR", "GRU", "HGB60R", "HGB6h"] + [f"LOSO_{s}" for s in M2.SOILS]


def duplicate(X, f):
    """f = 0: one sample y 0 weight 1; f > 0: y 1 weight f and y 0 weight 1 - f (weighted log-loss = soft log-loss)."""
    pos = f > 0
    Xd = pd.concat([X, X[pos]], ignore_index=True)
    y = np.r_[pos.astype(int), np.zeros(int(pos.sum()), dtype=int)]
    w = np.r_[np.where(pos, f, 1.0), 1.0 - f[pos]]
    return Xd, y, w


def fit_hgb(X, f, seed):
    from sklearn.ensemble import HistGradientBoostingClassifier
    Xd, y, w = duplicate(X, f)
    return HistGradientBoostingClassifier(**HGB_PARAMS, random_state=seed).fit(Xd, y, sample_weight=w)


def fit_lr(X, f):
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    Xd, y, w = duplicate(X, f)
    pipe = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler(),
                         LogisticRegression(C=1.0, max_iter=2000))
    return pipe.fit(Xd, y, logisticregression__sample_weight=w)


def gru_net():
    import torch

    class GRUNet(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = torch.nn.GRU(len(GRU_IN), GRU_CFG["hidden"], num_layers=GRU_CFG["layers"], batch_first=True)
            self.out = torch.nn.Linear(GRU_CFG["hidden"], 1)

        def forward(self, x):
            _, h = self.gru(x)
            return torch.sigmoid(self.out(h[-1]))[:, 0]

    return GRUNet()


def gru_norm_fit(G_all):
    """Mean / std of x~ (valid values) and rain_1h over every TRAIN node hour."""
    st = {}
    for j, c in enumerate(GRU_IN[:3]):
        v = G_all[..., j][G_all[..., 3 + j] > 0]
        st[c] = [float(v.mean()), float(v.std())]
    v = G_all[..., 6].ravel()
    st["rain_1h"] = [float(v.mean()), float(v.std())]
    return st


def gru_norm(G, st):
    G = G.copy()
    for j, c in enumerate(GRU_IN[:3]):
        G[..., j] = np.where(G[..., 3 + j] > 0, (G[..., j] - st[c][0]) / st[c][1], 0.0)
    G[..., 6] = (G[..., 6] - st["rain_1h"][0]) / st["rain_1h"][1]
    return np.nan_to_num(G, nan=0.0).astype(np.float32)


def gru_windows(Gpad, nodes, hours, torch):
    """Window of the 72 hours <= k of node n; Gpad has 71 zero hours in front."""
    idx = hours[:, None] + torch.arange(GRU_STEPS, device=Gpad.device)[None, :]
    return Gpad[nodes[:, None], idx]


def fit_gru(Gn, node_idx, hours, f, seed, device):
    """All rows f > 0 and 10 % of rows f = 0 (weight 10); BCE with the soft label; Adam 1e-3, batch 512, 10 epochs."""
    import torch
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    pos = np.flatnonzero(f > 0)
    neg = np.flatnonzero(f == 0)
    neg = rng.choice(neg, int(round(GRU_CFG["neg_frac"] * len(neg))), replace=False)
    sel = np.r_[pos, neg]
    w = np.r_[np.ones(len(pos)), np.full(len(neg), GRU_CFG["neg_weight"])].astype(np.float32)
    Gpad = torch.cat([torch.zeros(Gn.shape[0], GRU_STEPS - 1, Gn.shape[2]), torch.from_numpy(Gn)], 1).to(device)
    nd = torch.from_numpy(node_idx[sel]).long().to(device)
    hr = torch.from_numpy(hours[sel]).long().to(device)
    yy = torch.from_numpy(f[sel].astype(np.float32)).to(device)
    ww = torch.from_numpy(w).to(device)
    net = gru_net().to(device)
    opt = torch.optim.Adam(net.parameters(), lr=GRU_CFG["lr"])
    gen = torch.Generator(device="cpu").manual_seed(seed)
    losses = []
    for _ in range(GRU_CFG["epochs"]):
        perm = torch.randperm(len(sel), generator=gen).to(device)
        tot = 0.0
        for i in range(0, len(sel), GRU_CFG["batch"]):
            j = perm[i:i + GRU_CFG["batch"]]
            p = net(gru_windows(Gpad, nd[j], hr[j], torch)).clamp(1e-7, 1 - 1e-7)
            loss = (ww[j] * torch.nn.functional.binary_cross_entropy(p, yy[j], reduction="none")).sum() / ww[j].sum()
            opt.zero_grad()
            loss.backward()
            opt.step()
            tot += float(loss) * len(j)
        losses.append(tot / len(sel))
    return net.cpu().eval(), {"n_pos": int(len(pos)), "n_neg_sampled": int(len(neg)), "epoch_loss": losses}


def gru_predict(nets, Gn_nodes, device):
    import torch
    out = []
    with torch.no_grad():
        for G in Gn_nodes:
            Gpad = torch.cat([torch.zeros(GRU_STEPS - 1, G.shape[1]), torch.from_numpy(G)], 0).to(device)
            win = Gpad.unfold(0, GRU_STEPS, 1).permute(0, 2, 1)
            out.append(np.mean([net.to(device)(win).cpu().numpy() for net in nets], axis=0))
    return np.concatenate(out)


class Models:
    """Loaded models of the train stage; predict() gives the hourly probability of every model."""

    def __init__(self):
        import joblib
        import torch
        self.man = read_json("model_manifest.json")
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.m = {}
        for name, v in self.man["models"].items():
            if v.get("status") == "GRU_NOT_RUN":
                continue
            fs = []
            for f in v["files"]:
                path = os.path.join(OUT, f["path"])
                if sha256(path) != f["sha256"]:
                    raise SystemExit(f"model file SHA256 mismatch: {path}")
                if path.endswith(".pt"):
                    d = torch.load(path, map_location="cpu", weights_only=False)
                    net = gru_net()
                    net.load_state_dict(d["state_dict"])
                    fs.append(net.eval())
                else:
                    fs.append(joblib.load(path))
            self.m[name] = fs
        self.gru_norm = self.man["models"].get("GRU", {}).get("normalization")

    def check_names(self):
        """G4 / invariant 7: feature_names_in_ (GRU: input columns) equal the manifest list of each model."""
        res = {}
        for name, fs in self.m.items():
            want = self.man["models"][name]["features"]
            got = [list(GRU_IN) if name == "GRU" else list(f.feature_names_in_) for f in fs]
            res[name] = all(g == want for g in got)
        return res

    def predict(self, F, G_nodes, names=None):
        p = {}
        for name, fs in self.m.items():
            if names is not None and name not in names:
                continue
            if name == "GRU":
                p[name] = gru_predict(fs, [gru_norm(G, self.gru_norm) for G in G_nodes], self.device)
            else:
                cols = self.man["models"][name]["features"]
                p[name] = np.mean([f.predict_proba(F[cols])[:, 1] for f in fs], axis=0)
        return p


# ----------------------------------------------------------------------------- alarms and scoring (plan 4, 5)
def wsr_alarm(x60, r72b):
    """m14_4 WSR (kappa 1, r 80): hold_alarm(min(ws_score + kappa, R72 - r), 0)."""
    return hold_alarm(np.minimum(M3.ws_score(x60)[2] + WSR_KAPPA, r72b - WSR_R), 0.0)


def ai_alarm(p, tau, m):
    """Score p(b) - tau at the hour-end bin b = 6k + 5, NaN elsewhere; alarm = hold_alarm(score, 0)."""
    s = np.full(m, np.nan)
    s[BPH * np.arange(len(p)) + BPH - 1] = p - tau
    return hold_alarm(s, 0.0)


def det_name(model, i):
    return f"{model}_t{i:02d}"


class Scorer:
    """m14_3 / m14_4 scoring rules (m14_3 D4-D5) for every alarm series of a run. 'full' detectors fill the m14_3
    accumulators (cell_metrics, leads, episode rows) and per-run counts (run bootstrap); 'grid' detectors (tau grid on
    SELECT) keep detection and false-alarm counts only. WSR and the AI go through the same loop."""

    def __init__(self, full, grid=()):
        self.full = set(full)
        self.grid = {g: i for i, g in enumerate(grid)}
        self.acc = defaultdict(lambda: {"n_ep": 0, "n_det": 0, "n_false": 0, "n_days": 0, "leads": []})
        self.racc = defaultdict(lambda: np.zeros(4))  # (cell, run, mode, det) -> n_ep, n_det, n_false, n_days
        self.g_det = defaultdict(lambda: np.zeros(len(self.grid)))
        self.g_false = defaultdict(lambda: np.zeros(len(self.grid)))
        self.g_ep, self.g_days = defaultdict(int), defaultdict(int)
        self.ep_rows = []

    def score(self, t, s, alarms, cells, ts, local, mask):
        n_days = int(local[mask].nunique())
        mask_bin = np.repeat(np.asarray(mask), BPH)
        look, after = M3.LOOK_H * BPH, M3.AFTER_H * BPH
        groups = {}
        for ci, c in enumerate(cells):
            groups.setdefault(c["b"].tobytes(), (c["b"], []))[1].append(ci)
        if s["mode"] == "measured" and self.grid:
            for c in cells:
                self.g_ep[c["key"]] += len(c["b"])
                self.g_days[c["key"]] += n_days
        for d, a in alarms.items():
            e = np.array(episodes(a), dtype=int).reshape(-1, 2)
            st = e[:, 0]
            ins = e[mask_bin[st]] if len(e) else e
            full, gi = d in self.full, self.grid.get(d)
            for b, cl in groups.values():
                nr = ((ins[:, 0, None] <= (b + after)[None, :]) & (ins[:, 1, None] >= (b - look)[None, :])).any(1)
                nf = int((~nr).sum())
                det, lead = [], []
                for bj in b:
                    w = st[(st >= bj - look) & (st <= bj)]
                    det.append(len(w) > 0)
                    lead.append(float((bj - w.min()) / BPH) if len(w) else np.nan)
                for ci in cl:
                    c = cells[ci]
                    if gi is not None and s["mode"] == "measured":
                        self.g_det[c["key"]][gi] += sum(det)
                        self.g_false[c["key"]][gi] += nf
                    if not full:
                        continue
                    ac = self.acc[(c["key"], t["site"], t["split"], s["mode"], d)]
                    ac["n_false"] += nf
                    ac["n_days"] += n_days
                    ac["n_ep"] += len(b)
                    ac["n_det"] += sum(det)
                    ac["leads"] += [x for x in lead if not np.isnan(x)]
                    self.racc[(c["key"], t["name"], s["mode"], d)] += [len(b), sum(det), nf, n_days]
                    for j, bj in enumerate(b):
                        self.ep_rows.append((t["name"], t["site"], t["year"], t["split"], t["role"], t["soil"],
                                             t["column"], *c["key"][2:], str(ts[c["k"][j]]),
                                             str(local[c["k"][j]].date()), s["mode"], s["k"], s["seed"], d, det[j],
                                             lead[j], bool(a[bj])))

    def grid_table(self, keys=None):
        """Per detector of the grid: mean / median detection and median false alarms over scored cells (n_ep > 0)."""
        ks = [k for k in self.g_ep if self.g_ep[k] > 0 and (keys is None or k in keys)]
        if not ks:
            return pd.DataFrame({"detector": list(self.grid), "n_cells": 0, "detection_mean": np.nan,
                                 "detection_median": np.nan, "false_per_30d_median": np.nan})
        det = np.array([self.g_det[k] / self.g_ep[k] for k in ks])
        fa = np.array([self.g_false[k] / (self.g_days[k] / M3.DAYS_PER) for k in ks])
        return pd.DataFrame({"detector": list(self.grid), "n_cells": len(ks),
                             "detection_mean": det.mean(0), "detection_median": np.median(det, 0),
                             "false_per_30d_median": np.median(fa, 0)})


def choose_tau(gt, model, fa_ref):
    """Among tau with median false <= fa_ref: highest mean detection; ties -> larger tau. None = NO_CANDIDATE."""
    rows = gt[gt["detector"].str.startswith(model + "_t")].copy()
    rows["i"] = rows["detector"].str[-2:].astype(int)
    rows["tau"] = TAU[rows["i"]]
    cand = rows[rows["false_per_30d_median"] <= fa_ref + TOL]
    if cand.empty:
        return None, rows
    best = cand["detection_mean"].max()
    top = cand[cand["detection_mean"] >= best - TOL]
    return int(top.loc[top["tau"].idxmax(), "i"]), rows


def g1_compare(cm, split):
    """WSR (kappa 1, r 80) cell metrics equal m14_4_cell_metrics.csv on the domain cells of the split."""
    c4 = pd.read_csv(os.path.join(M144, "m14_4_cell_metrics.csv"))
    c4 = c4[(c4["detector"] == WSR) & (c4["split"] == split) & (c4["role"] == "domain")]
    c5 = cm[(cm["detector"] == WSR) & (cm["split"] == split)]
    key = CELL + ["site", "split", "mode", "detector"]
    m = c4.merge(c5, on=key, suffixes=("_4", "_5"))
    diff = {f: float(np.nanmax(np.abs(m[f + "_4"].to_numpy(float) - m[f + "_5"].to_numpy(float)), initial=0.0))
            for f in M4.CM_FIELDS}
    nan_eq = {f: bool((m[f + "_4"].isna() == m[f + "_5"].isna()).all()) for f in M4.CM_FIELDS}
    ok = len(m) == len(c4) == len(c5) and all(v <= G1_TOL for v in diff.values()) and all(nan_eq.values())
    return ok, {"split": split, "rows": [len(c4), len(c5), len(m)], "max_abs_diff": diff, "nan_pattern_equal": nan_eq}


# ----------------------------------------------------------------------------- bootstrap by HYDRUS run (plan 5)
def run_boot(racc, dets, mode, cells, runs, rng_seed=BOOT_SEED):
    """Resample with replacement the 6 runs (2 sites x 3 years) of every (soil, column) stratum; per iteration recompute
    each cell's counts from the drawn runs, drop cells with no episode, take the median over cells. The same indices
    for every detector. Returns {det: (det_rate, fa_rate) arrays (iterations, cells)} and the cell list."""
    strata = [(s, c) for s in M2.SOILS for c in DOMAIN]
    rr = {st: runs[(runs["soil"] == st[0]) & (runs["column"] == st[1])].sort_values(["site", "year"])["name"].tolist()
          for st in strata}
    assert all(len(v) == 6 for v in rr.values()), {k: len(v) for k, v in rr.items()}
    idx = np.random.default_rng(rng_seed).integers(0, 6, (N_BOOT, len(strata), 6))
    out = {}
    for d in dets:
        dr, fr = [], []
        for si, st in enumerate(strata):
            ks = [k for k in cells if (k[0], k[1]) == st]
            if not ks:
                continue
            A = np.array([[racc.get((k, n, mode, d), np.zeros(4)) for n in rr[st]] for k in ks])  # (C, 6, 4)
            S = A[:, idx[:, si, :], :].sum(2)  # (C, N_BOOT, 4)
            with np.errstate(invalid="ignore", divide="ignore"):
                dr.append(np.where(S[..., 0] > 0, S[..., 1] / S[..., 0], np.nan))
                fr.append(np.where(S[..., 0] > 0, S[..., 2] / (S[..., 3] / M3.DAYS_PER), np.nan))
        out[d] = (np.concatenate(dr).T, np.concatenate(fr).T)
    return out


def ci(x):
    x = np.asarray(x, dtype=float)
    return [float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))]


def nanmed(a):
    return np.nanmedian(a, axis=1)


# ----------------------------------------------------------------------------- dev (plan section 8.3)
def stage_dev():
    require_out = os.path.join(os.path.dirname(OUT), P + "train_counts.json")
    if not os.path.exists(require_out):
        raise SystemExit("count stage output missing")
    log("dev start (1 TRAIN run + 1 SELECT run, 2 nodes; no EVAL read)")
    base = os.path.dirname(OUT)
    ctx = context()
    rs = pd.read_csv(os.path.join(base, P + "run_status.csv"))
    rs["split"], rs["role"], rs["year"] = "TRAIN", "domain", rs["year"].astype(int)
    ep = pd.read_csv(os.path.join(base, P + "train_episodes.csv"))
    top = ep.groupby(["soil", "column", "site", "year"]).size().idxmax()  # TRAIN run with most episodes (TRAIN only)
    t_tr = rs[(rs["soil"] == top[0]) & (rs["column"] == top[1]) & (rs["site"] == top[2])
              & (rs["year"] == top[3])].iloc[0].to_dict()
    ob = pd.read_parquet(os.path.join(base, P + "hydrus_obs_train.parquet"), filters=[("run", "==", t_tr["name"])])
    o_tr = ob.drop(columns="run")[["time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM]]
    sel = eval_runs("SELECT")
    t_se = sel[(sel["soil"] == M3.DEV_RUN[0]) & (sel["column"] == M3.DEV_RUN[1]) & (sel["site"] == M3.DEV_RUN[2])
               & (sel["year"] == M3.DEV_RUN[3])].iloc[0].to_dict()
    o_se = obs_m142([t_se["name"]])[t_se["name"]]
    # G3 on dev: splits disjoint, dev TRAIN year in 2010-2016, seeds
    seeds = {int(t_tr["r"]): [node_seed(t_tr, k) for k in range(2)]}
    so = M3.check_seeds(seeds)
    clash = sorted(set(seeds[int(t_tr["r"])]) & set(M143_SEEDS))
    g3 = {"years_disjoint": not (set(TRAIN_YEARS) & set(SELECT_YEARS) | set(TRAIN_YEARS) & set(EVAL_YEARS)
                                 | set(SELECT_YEARS) & set(EVAL_YEARS)),
          "train_year": t_tr["year"], "seeds": so, "overlap_m14_3_seeds": clash}
    tr, lab, *_ = run_rows(t_tr, o_tr, ctx, n_nodes=2)
    rows = lab["rows"]
    X = pd.concat([s["F"][rows] for s in tr], ignore_index=True)
    f = np.concatenate([lab["f24"][rows]] * 2)
    g3["ok"] = g3["years_disjoint"] and TRAIN_YEARS[0] <= t_tr["year"] <= TRAIN_YEARS[-1] and not clash
    set_gate({"gate_id": "G3_SPLITS_SEEDS", "status": "PASS" if g3["ok"] else "FAIL", "observed": g3})
    m = fit_hgb(X, f, SEEDS[0])
    caus = causality_check([(t_tr, o_tr, s) for s in tr] + [(t_se, o_se, s) for s in
                            node_series(t_se, o_se, ctx, 1, noiseless=False)], ctx)
    g4 = {"names": g4_names(), "hgb_feature_names_in_equal": list(m.feature_names_in_) == FEATURES,
          "causality": caus}
    set_gate({"gate_id": "G4_FEATURES_CAUSAL", "status": "PASS" if g4["names"]["ok"] and caus["n_changed"] == 0
              and g4["hgb_feature_names_in_equal"] else "FAIL", "observed": g4})
    log(f"dev TRAIN run {t_tr['name']}: {int(rows.sum())} label rows x 2 nodes, f > 0 share "
        f"{float((f > 0).mean()):.4f}, f mean {float(f.mean()):.5f}")
    se, _, cells, local, mask, r72 = run_rows(t_se, o_se, ctx, n_nodes=2, noiseless=True)
    ts = M2.season_axis(t_se["year"], len(o_se))[0]
    r72b = np.repeat(r72, BPH)
    sc = Scorer(full=[WSR, "HGB_dev"], grid=[WSR] + [det_name("HGB_dev", i) for i in range(len(TAU))])
    n_ep = {}
    for s in se:
        al = {WSR: wsr_alarm(s["X"][:, 2], r72b)}
        p = m.predict_proba(s["F"])[:, 1]
        al["HGB_dev"] = ai_alarm(p, TAU[30], len(s["X"]))
        if s["mode"] == "measured":
            al.update({det_name("HGB_dev", i): ai_alarm(p, tau, len(s["X"])) for i, tau in enumerate(TAU)})
        n_ep[f"{s['mode']}_{s['k']}"] = {d: len(episodes(a)) for d, a in al.items() if not d.startswith("HGB_dev_t")}
        sc.score(t_se, s, al, cells, ts, local, mask)
    # WSR of the dev SELECT run against m14_4 (run has no danger episode: compare false alarms per node)
    fa4 = pd.read_csv(os.path.join(M144, "m14_4_false_alarms.csv"))
    fa4 = fa4[(fa4["run"] == t_se["name"]) & (fa4["detector"] == WSR) & fa4["node_k"].isin([-1, 0, 1])]
    want = {m_: int(g["n_far_from_every_cell_danger"].sum()) for m_, g in fa4.groupby("mode")}
    got = {m_: sorted({v["n_false"] for (k, _, _, mm, d), v in sc.acc.items() if d == WSR and mm == m_})
           for m_ in ("measured", "noiseless")}
    g1 = {"dev_select_run": t_se["name"], "wsr_false_m14_4": want, "wsr_false_m14_5_per_cell": got,
          "n_danger_episodes_run": int(sum(len(c["k"]) for c in cells)),
          "match": all(got[m_] == [want[m_]] for m_ in want)}
    gt = sc.grid_table()
    g1["grid_vs_full_consistent"] = bool(all(sc.g_false[k][0] == sc.acc[(k, t_se["site"], "SELECT", "measured",
                                                                          WSR)]["n_false"] for k in sc.g_ep))
    set_gate({"gate_id": "G1_DEV_WSR_RUN", "status": "PASS" if g1["match"] and g1["grid_vs_full_consistent"]
              else "FAIL", "observed": g1})
    log(f"dev SELECT run {t_se['name']} alarm episodes (no truth scoring of the AI): {jdump(n_ep)}; grid rows {len(gt)}")
    # G5 on dev: selected file written with its sequence number, then the 'EVAL matrix' step checks it (no EVAL read)
    seq = log("dev: writing dev_selected.json")
    p = os.path.join(OUT, P + "dev_selected.json")
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(jdump({"seq": seq, "dev": True}, indent=2) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    s_eval = log("dev: EVAL feature matrix step (dev builds none)")
    back = json.load(open(p, encoding="utf-8"))["seq"]
    set_gate({"gate_id": "G5_SELECTED_BEFORE_EVAL", "status": "PASS" if back < s_eval else "FAIL",
              "observed": {"selected_seq": back, "eval_matrix_seq": s_eval, "dev": True}})
    log("dev done")


# ----------------------------------------------------------------------------- train (plan section 3)
def stage_train():
    require("train_counts.json")
    if read_json("train_counts.json")["status"] != "OK":
        raise SystemExit("INSUFFICIENT_POSITIVES: no training (plan section 1.3)")
    import joblib
    import sklearn
    import torch
    log("train start")
    ctx = context()
    rs = train_runs()
    seeds = {int(t["r"]): [node_seed(t, k) for k in range(K_NODES)] for t in rs.to_dict("records")}
    so = M3.check_seeds(seeds)
    clash = sorted({s for v in seeds.values() for s in v} & set(M143_SEEDS))
    if clash:
        raise SystemExit(f"TRAIN seeds overlap m14_3 seeds {clash[:5]}: stop (plan section 1.4)")
    M3.check_params(seeds, ctx["sim"])
    log(f"TRAIN seeds checked: {jdump(so)}; no overlap with 140000-142094; constrain OK")
    obs = obs_train()
    metas, Fs, f24, f6, Gs, gidx = [], [], [], [], [], []
    caus_items = []
    rng = np.random.default_rng(BOOT_SEED)
    pick = set(map(tuple, rng.choice(len(rs) * K_NODES, 3, replace=False).reshape(-1, 1)))
    for i, t in enumerate(rs.to_dict("records")):
        o = obs[t["name"]]
        nodes, lab, *_ = run_rows(t, o, ctx)
        rows = lab["rows"]
        for s in nodes:
            metas.append(meta_cols(t, s, rows))
            Fs.append(s["F"][rows])
            f24.append(lab["f24"][rows])
            f6.append(lab["f6"][rows])
            Gs.append(s["G"])
            gidx.append(np.flatnonzero(rows))
            if (i * K_NODES + s["k"],) in pick:
                caus_items.append((t, o, s))
        if (i + 1) % 20 == 0:
            log(f"TRAIN features: {i + 1}/{len(rs)} runs")
    tab = pd.concat([pd.concat(metas, ignore_index=True), pd.concat(Fs, ignore_index=True)], axis=1)
    tab["f24"], tab["f6"] = np.concatenate(f24), np.concatenate(f6)
    tab["provenance"] = PROV_SENSOR
    del Fs
    tpath = os.path.join(OUT, P + "train_table.parquet")
    tab.to_parquet(tpath, index=False)
    tsha = sha256(tpath)
    G_all = np.stack(Gs)
    node_idx = np.concatenate([np.full(len(g), n) for n, g in enumerate(gidx)])
    hours = np.concatenate(gidx)
    del Gs
    g3 = {"years_disjoint": not (set(TRAIN_YEARS) & set(SELECT_YEARS) or set(TRAIN_YEARS) & set(EVAL_YEARS)
                                 or set(SELECT_YEARS) & set(EVAL_YEARS)),
          "train_table_years": sorted(tab["year"].unique().tolist()), "seeds": so, "overlap_m14_3_seeds": clash}
    g3["ok"] = g3["years_disjoint"] and set(g3["train_table_years"]) <= set(TRAIN_YEARS) and not clash
    set_gate({"gate_id": "G3_SPLITS_SEEDS", "status": "PASS" if g3["ok"] else "FAIL", "observed": g3})
    caus = causality_check(caus_items, ctx)
    log(f"TRAIN table: {len(tab)} rows, f24 > 0 share {float((tab['f24'] > 0).mean()):.4f}; causality {jdump(caus)}")
    X = tab[FEATURES]
    f = tab["f24"].to_numpy()
    mdir = os.path.join(OUT, "models")
    os.makedirs(mdir, exist_ok=True)
    man = {"training_table": {"path": tpath, "sha256": tsha, "rows": len(tab),
                              "predictor_columns": FEATURES, "label": "f24 (soft, plan section 3)"},
           "libraries": {p_: metadata.version(p_) for p_ in ("scikit-learn", "numpy", "pandas", "torch", "joblib")},
           "models": {}}

    def save(name, objs, feats, seeds_, label, rows, extra=None):
        files = []
        for s_, ob in zip(seeds_, objs):
            path = os.path.join(mdir, f"{name}_s{s_}.joblib")
            joblib.dump(ob, path)
            files.append({"path": os.path.relpath(path, OUT).replace("\\", "/"), "sha256": sha256(path), "seed": s_})
        man["models"][name] = {"files": files, "features": feats, "seeds": list(seeds_), "label": label,
                               "train_rows": rows, "feature_names_in_equal": all(list(o.feature_names_in_) == feats
                                                                                for o in objs), **(extra or {})}
        log(f"model {name}: {len(objs)} fit(s) saved")

    t0 = time.time()
    save("HGB", [fit_hgb(X, f, s) for s in SEEDS], FEATURES, SEEDS, "f24", "all TRAIN",
         {"params": HGB_PARAMS, "score": "mean probability of the seeds"})
    log(f"HGB fitted in {time.time() - t0:.0f} s")
    save("LR", [fit_lr(X, f)], FEATURES, [0], "f24", "all TRAIN",
         {"params": "SimpleImputer(median, add_indicator) -> StandardScaler -> LogisticRegression(C=1, max_iter=2000)"})
    save("HGB60R", [fit_hgb(tab[FEATURES_60R], f, SEEDS[0])], FEATURES_60R, [SEEDS[0]], "f24", "all TRAIN",
         {"params": HGB_PARAMS})
    save("HGB6h", [fit_hgb(X, tab["f6"].to_numpy(), SEEDS[0])], FEATURES, [SEEDS[0]], "f6 (6 h horizon)",
         "all TRAIN", {"params": HGB_PARAMS})
    for soil in M2.SOILS:
        keep = (tab["soil"] != soil).to_numpy()
        save(f"LOSO_{soil}", [fit_hgb(X[keep].reset_index(drop=True), f[keep], s) for s in SEEDS], FEATURES, SEEDS,
             "f24", f"TRAIN without {soil}", {"params": HGB_PARAMS, "held_out_soil": soil})
    log(f"CPU models done in {time.time() - t0:.0f} s")
    del X
    # GRU (GPU after the CPU fits; machine memory)
    norm = gru_norm_fit(G_all)
    Gn = gru_norm(G_all, norm)
    del G_all
    dev_ = "cuda" if torch.cuda.is_available() else "cpu"
    files, info = [], []
    for s in SEEDS:
        net, inf = fit_gru(Gn, node_idx, hours, f, s, dev_)
        path = os.path.join(mdir, f"GRU_s{s}.pt")
        torch.save({"state_dict": net.state_dict(), "columns": GRU_IN, "normalization": norm, "seed": s}, path)
        files.append({"path": os.path.relpath(path, OUT).replace("\\", "/"), "sha256": sha256(path), "seed": s})
        info.append(inf)
        log(f"GRU seed {s}: {jdump(inf)}")
    man["models"]["GRU"] = {"files": files, "features": GRU_IN, "seeds": list(SEEDS), "label": "f24",
                            "train_rows": "all f24 > 0 rows + 10 % of f24 = 0 rows (weight 10), per seed",
                            "steps_h": GRU_STEPS, "config": GRU_CFG, "normalization": norm, "device": dev_,
                            "fit_info": info, "feature_names_in_equal": True}
    man["tau_selection"] = "set by the select stage (plan section 4)"
    write_json("model_manifest.json", man)
    write_json("features.json", {"features": FEATURES, "hgb60r": FEATURES_60R, "gru_input": GRU_IN,
                                 "gru_steps_h": GRU_STEPS, "definitions": {
                                     "x_d": "last valid x~_d in (b - 36, b] (bins)", "d7_d": "W1 score at b",
                                     "d30_d": "WS score at b", "r3_d": "x~(b) - x~(b - 18)",
                                     "r24_d": "x~(b) - x~(b - 144)", "valid24_d": "valid share of bins (b - 144, b]",
                                     "rain_1h/24h/72h": "HYDRUS input rain in (t - 1/24/72 h, t]"},
                                 "x_tilde": "layer0 (R0) + compensate (detectors.py), as ws_score"})
    names = Models().check_names()
    g4 = {"names": g4_names(), "model_feature_names_equal_manifest": names, "causality": caus,
          "training_table_predictors": list(tab.columns[tab.columns.isin(FEATURES)]) == FEATURES}
    set_gate({"gate_id": "G4_FEATURES_CAUSAL", "status": "PASS" if g4["names"]["ok"] and all(names.values())
              and caus["n_changed"] == 0 and g4["training_table_predictors"] else "FAIL", "observed": g4})
    update_json("experiment_config.json", "train", {
        "features": FEATURES, "hgb60r": FEATURES_60R, "label": {"horizon_h": H_LABEL, "horizon_6h": H_LABEL6,
                                                               "rows": "local 1 May - 31 Oct, 24 h after in series"},
        "hgb": HGB_PARAMS, "seeds": SEEDS, "gru": GRU_CFG, "train_table": {"path": tpath, "sha256": tsha,
                                                                         "rows": len(tab)},
        "nodes": {"K": K_NODES, "seed": "150000 + 10 r' + k", "make_node": "m14_3"}, "sklearn": sklearn.__version__})
    log("train done")


# ----------------------------------------------------------------------------- select (plan section 4)
def pass_runs(split, models, sc, fn_alarms, collect=None, stash=None):
    """Score every run of a split: nodes and features, model probabilities, alarms through the shared scorer."""
    ctx = context()
    runs = eval_runs(split)
    obs = obs_m142(runs["name"])
    main_key = tuple(M2.MAIN[k] for k in ("soil", "column", "z_cm", "c_kpa", "phi_deg", "beta_q"))
    for i, t in enumerate(runs.to_dict("records")):
        o = obs[t["name"]]
        nodes, lab, cells, local, mask, r72 = run_rows(t, o, ctx, noiseless=True)
        ts = M2.season_axis(t["year"], len(o))[0]
        r72b = np.repeat(r72, BPH)
        meas = [s for s in nodes if s["mode"] == "measured"]
        pm = models.predict(pd.concat([s["F"] for s in meas], ignore_index=True), [s["G"] for s in meas])
        n_h = len(o)
        for j, s in enumerate(meas):
            s["p"] = {m: v[j * n_h:(j + 1) * n_h] for m, v in pm.items()}
        nl = nodes[0]
        nl["p"] = models.predict(nl["F"], [nl["G"]], names=["HGB"])
        for s in nodes:
            sc.score(t, s, fn_alarms(s, r72b), cells, ts, local, mask)
        if collect is not None:
            collect(t, meas, lab)
        if stash is not None and (t["soil"], t["column"]) == main_key[:2]:
            mc = next(c for c in cells if c["key"] == main_key)
            if len(mc["k"]):
                s0 = meas[0]
                stash[(t["site"], int(t["year"]))] = {
                    "ts": ts, "k": mc["k"], "fs": mc["fs"], "r72": r72, "X": s0["X"], "p_hgb": s0["p"]["HGB"],
                    "p_hgb_noiseless": nl["p"]["HGB"], "wsr": wsr_alarm(s0["X"][:, 2], r72b),
                    "nodes": [{"X": s["X"], "p": s["p"], "k": s["k"], "seed": s["seed"]} for s in meas],
                    "X_noiseless": nl["X"], "t": t, "cells": cells, "local": local, "mask": mask}
        if (i + 1) % 10 == 0:
            log(f"{split}: {i + 1}/{len(runs)} runs scored")
    log(f"{split}: {len(runs)} runs scored ({len(runs) * K_NODES} nodes)")
    return runs


def importance(models, F, f):
    """Permutation importance of the HGB ensemble on SELECT rows: increase of the soft log-loss (= weighted log-loss
    of section 3), 5 repeats, rng(17)."""
    def loss(p):
        p = np.clip(p, 1e-15, 1 - 1e-15)
        return float(-np.mean(f * np.log(p) + (1 - f) * np.log(1 - p)))
    base = loss(models.predict(F, [], names=["HGB"])["HGB"])
    rng = np.random.default_rng(BOOT_SEED)
    rows = []
    for c in FEATURES:
        inc = []
        for _ in range(5):
            F2 = F.copy()
            F2[c] = F[c].to_numpy()[rng.permutation(len(F))]
            inc.append(loss(models.predict(F2, [], names=["HGB"])["HGB"]) - base)
        rows.append({"feature": c, "logloss_increase_mean": float(np.mean(inc)), "logloss_increase_std": float(np.std(inc)),
                     "base_logloss": base, "n_rows": len(F), "split": "SELECT", "repeats": 5})
    return pd.DataFrame(rows).sort_values("logloss_increase_mean", ascending=False)


def stage_select():
    require("model_manifest.json", "train_table.parquet")
    log("select start")
    models = Models()
    names = models.check_names()
    log(f"models loaded {list(models.m)}; feature names equal manifest: {jdump(names)}")
    if not all(names.values()):
        raise SystemExit("model feature names differ from the manifest (invariant 7)")
    mods = [m for m in MODELS if m in models.m]
    grid = [WSR] + [det_name(m, i) for m in mods for i in range(len(TAU))]
    sc = Scorer(full=[WSR], grid=grid)

    def alarms(s, r72b):
        a = {WSR: wsr_alarm(s["X"][:, 2], r72b)}
        if s["mode"] == "measured":
            m_ = len(s["X"])
            a.update({det_name(m, i): ai_alarm(s["p"][m], tau, m_) for m in mods for i, tau in enumerate(TAU)})
        return a

    imp = {"F": [], "f": []}

    def collect(t, meas, lab):
        for s in meas:
            imp["F"].append(s["F"][lab["rows"]])
            imp["f"].append(lab["f24"][lab["rows"]])

    stash = {}
    runs = pass_runs("SELECT", models, sc, alarms, collect, stash)
    cm = M3.cell_metrics(sc.acc)
    ep = pd.DataFrame(sc.ep_rows, columns=EP_COLS)
    ok1, o1 = g1_compare(cm, "SELECT")
    wsr_sel = M3.summary(cm, ep, "SELECT", "measured", WSR)
    fa_wsr = wsr_sel["false_per_30d"]["median"]
    gt_all = sc.grid_table()
    consistent = bool(np.isclose(gt_all.loc[gt_all["detector"] == WSR, "false_per_30d_median"].iloc[0], fa_wsr,
                                 atol=1e-12))
    log(f"G1 SELECT: WSR vs m14_4 {ok1}; FA_WSR = {fa_wsr}; WSR SELECT {jdump(wsr_sel)}; grid = full {consistent}")
    chosen, tables = {}, []
    for m in mods:
        if m.startswith("LOSO_"):
            soils = [s for s in M2.SOILS if s != m[5:]]
            keys = {k for k in sc.g_ep if k[0] in soils}
            ref = float(np.median([sc.g_false[k][0] / (sc.g_days[k] / M3.DAYS_PER) for k in keys if sc.g_ep[k] > 0]))
            gt = sc.grid_table(keys)
        else:
            soils, ref, gt = list(M2.SOILS), fa_wsr, gt_all
        i_main, rows = choose_tau(gt, m, ref)
        i_sub, _ = choose_tau(gt, m, FA_SUB)
        chosen[m] = {"main": None if i_main is None else {"i": i_main, "tau": float(TAU[i_main])},
                     "sub": None if i_sub is None else {"i": i_sub, "tau": float(TAU[i_sub])},
                     "status": "SELECTED" if i_main is not None else "NO_CANDIDATE",
                     "fa_ref_main": ref, "fa_ref_sub": FA_SUB, "select_soils": soils}
        tables.append(rows.assign(model=m, fa_ref_main=ref))
    grid_df = pd.concat(tables, ignore_index=True)
    write_csv(grid_df, "selection_grid.csv")
    seq = log("writing m14_5_selected.json")
    selp = os.path.join(OUT, P + "selected.json")
    with open(selp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(jdump({"seq": seq, "fa_wsr_select": fa_wsr, "tau_grid": TAU.tolist(), "chosen": chosen,
                        "rule": "SELECT, measured: among tau with median false (over SELECT cells) <= FA_WSR, highest "
                                "mean detection; ties -> larger tau. Sub tau: same rule with false <= 1.0 / 30 d. "
                                "LOSO: SELECT cells of the two training soils, FA_WSR on the same cells.",
                        "wsr_select": wsr_sel}, indent=2) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    log(f"m14_5_selected.json written (seq {seq}): {jdump({m: v['main'] for m, v in chosen.items()})}")
    set_gate({"gate_id": "G1_INPUTS_WSR", "status": "PASS" if ok1 and consistent else "FAIL",
              "observed": {"select": o1, "fa_wsr_select": fa_wsr, "grid_equals_full": consistent,
                           "eval": "set by the eval stage"}})
    # after selected.json: SELECT episode rows of the chosen tau for the m14_2 main configuration run (figure, table)
    full = {det_name(m, v[w]["i"]) for m, v in chosen.items() for w in ("main", "sub") if v[w]}
    sc2 = Scorer(full=full | {WSR})
    for (site, year), v in stash.items():
        t = v["t"]
        r72b = np.repeat(v["r72"], BPH)
        for s in v["nodes"]:
            al = {WSR: wsr_alarm(s["X"][:, 2], r72b)}
            al.update({d: ai_alarm(s["p"][d.rsplit("_t", 1)[0]], TAU[int(d[-2:])], len(s["X"])) for d in full})
            sc2.score(t, {"mode": "measured", **s}, al, v["cells"], v["ts"], v["local"], v["mask"])
    write_csv(pd.DataFrame(sc2.ep_rows, columns=EP_COLS), "select_main_episodes.csv")
    np.savez_compressed(os.path.join(OUT, P + "fig_stash_select.npz"),
                        **{f"{s}_{y}_{k}": np.asarray(v[k]) for (s, y), v in stash.items()
                           for k in ("k", "fs", "r72", "X", "p_hgb", "wsr")})
    write_csv(cm, "cell_metrics_select.csv")
    log("SELECT permutation importance start (HGB, 5 repeats)")
    F = pd.concat(imp["F"], ignore_index=True)
    f = np.concatenate(imp["f"])
    del imp
    write_csv(importance(models, F, f), "importance.csv")
    log("select done")


# ----------------------------------------------------------------------------- eval (plan section 5)
def stage_eval():
    require("selected.json", "model_manifest.json")
    sel = read_json("selected.json")
    s_eval = log("EVAL feature matrix build start")
    g5 = {"selected_seq": sel["seq"], "eval_matrix_seq": s_eval, "selected_exists": True}
    set_gate({"gate_id": "G5_SELECTED_BEFORE_EVAL", "status": "PASS" if sel["seq"] < s_eval else "FAIL",
              "observed": g5})
    if sel["seq"] >= s_eval:
        raise SystemExit("G5 FAIL: selected.json is not older than the EVAL matrix")
    models = Models()
    chosen = sel["chosen"]
    full = {WSR}
    for m, v in chosen.items():
        for w in ("main", "sub"):
            if v[w]:
                full.add(det_name(m, v[w]["i"]))
    hgb_noiseless = {det_name("HGB", chosen["HGB"][w]["i"]) for w in ("main", "sub") if chosen["HGB"][w]}
    sc = Scorer(full=full)

    def alarms(s, r72b):
        a = {WSR: wsr_alarm(s["X"][:, 2], r72b)}
        for d in (full - {WSR}) if s["mode"] == "measured" else hgb_noiseless:
            a[d] = ai_alarm(s["p"][d.rsplit("_t", 1)[0]], TAU[int(d[-2:])], len(s["X"]))
        return a

    pr = defaultdict(list)

    def collect(t, meas, lab):
        rows = lab["rows"]
        for s in meas:
            pr["soil"].append(np.full(int(rows.sum()), t["soil"]))
            pr["f24"].append(lab["f24"][rows])
            pr["f6"].append(lab["f6"][rows])
            for m, p in s["p"].items():
                pr[m].append(p[rows])

    stash = {}
    runs = pass_runs("EVAL", models, sc, alarms, collect, stash)
    cm = pd.concat([pd.read_csv(os.path.join(OUT, P + "cell_metrics_select.csv")), M3.cell_metrics(sc.acc)],
                   ignore_index=True)
    ep = pd.DataFrame(sc.ep_rows, columns=EP_COLS)
    write_csv(cm, "cell_metrics.csv")
    write_csv(ep, "episodes.csv")
    ok1, o1 = g1_compare(cm, "EVAL")
    wsr_ev = M3.summary(cm, ep, "EVAL", "measured", WSR)
    g1 = read_json("gate_result.json")["gates"]["G1_INPUTS_WSR"]
    g1["observed"]["eval"] = {**o1, "wsr_eval_measured": wsr_ev}
    g1["status"] = "PASS" if g1["status"] == "PASS" and ok1 else "FAIL"
    set_gate(g1)
    # ---- tables
    scored_e = M3.scored(cm, "EVAL", "measured", WSR)
    cells_e = [tuple(r[c] for c in CELL) for _, r in scored_e.iterrows()]
    dets = sorted(full)
    rb = run_boot(sc.racc, dets, "measured", cells_e, runs)
    rbn = run_boot(sc.racc, sorted(hgb_noiseless | {WSR}), "noiseless", cells_e, runs)
    table = []

    def row(label, d, mode, tau=None, boot=None, **kw):
        s = M3.summary(cm, ep, "EVAL", mode, d, **kw)
        b = boot.get(d) if boot else None
        return {"model": label, "detector": d, "mode": mode, "tau": tau, "n_cells": s["detection"]["n_cells"],
                "detection_median": s["detection"]["median"], "det_ci_cell": s["detection"]["ci95"],
                "det_ci_run": ci(nanmed(b[0])) if b else None, "lead_median_h": s["lead_median_h"],
                "false_per_30d_median": s["false_per_30d"]["median"], "fa_ci_cell": s["false_per_30d"]["ci95"],
                "n_episodes": s["n_episodes"], "n_detected": s["n_detected"]}

    table.append(row("WSR", WSR, "measured", boot=rb))
    table.append(row("WSR", WSR, "noiseless", boot=rbn))
    for m in [x for x in MODELS if x in chosen and not x.startswith("LOSO_")]:
        for w in ("main", "sub"):
            if chosen[m][w]:
                d = det_name(m, chosen[m][w]["i"])
                table.append({**row(m, d, "measured", chosen[m][w]["tau"], rb), "tau_rule": w})
                if m == "HGB":
                    table.append({**row(m, d, "noiseless", chosen[m][w]["tau"], rbn), "tau_rule": w})
            else:
                table.append({"model": m, "tau_rule": w, "status": "NO_CANDIDATE"})
    tab = pd.DataFrame(table)
    write_csv(tab, "eval_table.csv")
    # ---- Q14_5a
    prow = []
    q_a = {"verdict": "NO_CANDIDATE"}
    for m in [x for x in MODELS if x in chosen and not x.startswith("LOSO_")]:
        for w in ("main", "sub"):
            if not chosen[m][w]:
                continue
            d = det_name(m, chosen[m][w]["i"])
            modes = ("measured", "noiseless") if m == "HGB" else ("measured",)
            for mode in modes:
                bb = rb if mode == "measured" else rbn
                dd = M4.paired(cm, "EVAL", d, WSR, mode, mode, "detection_rate")
                df = M4.paired(cm, "EVAL", d, WSR, mode, mode, "false_per_30d")
                diff_run = nanmed(bb[d][0] - bb[WSR][0])
                fa_run = nanmed(bb[d][1] - bb[WSR][1])
                r_ = {"comparison": f"{m}-WSR", "tau_rule": w, "mode": mode, "a": d, "b": WSR,
                      "ddet_median": dd["median"], "ddet_ci_cell_low": dd["ci95"][0], "ddet_ci_cell_high": dd["ci95"][1],
                      "ddet_ci_run_low": ci(diff_run)[0], "ddet_ci_run_high": ci(diff_run)[1],
                      "dfa_median": df["median"], "dfa_ci_cell_low": df["ci95"][0], "dfa_ci_cell_high": df["ci95"][1],
                      "dfa_ci_run_low": ci(fa_run)[0], "dfa_ci_run_high": ci(fa_run)[1], "n_cells": dd["n_cells"]}
                prow.append(r_)
                if (m, w, mode) == ("HGB", "main", "measured"):
                    better = (r_["ddet_median"] >= DDET_MIN - TOL and r_["ddet_ci_cell_low"] > 0
                              and r_["ddet_ci_run_low"] > 0 and r_["dfa_median"] <= DFA_MAX + TOL)
                    worse = r_["ddet_ci_cell_high"] < 0 and r_["ddet_ci_run_high"] < 0
                    q_a = {"verdict": "AI_BETTER" if better else ("AI_WORSE" if worse else "AI_NOT_BETTER"),
                           "tau": chosen["HGB"]["main"]["tau"], **r_}
    write_csv(pd.DataFrame(prow), "paired.csv")
    # ---- Q14_5b (LOSO)
    lrows = []
    for soil in M2.SOILS:
        m = f"LOSO_{soil}"
        cms = cm[cm["soil"] == soil]
        full_s = M3.summary(cms, ep, "EVAL", "measured", det_name("HGB", chosen["HGB"]["main"]["i"])) \
            if chosen["HGB"]["main"] else None
        lo = M3.summary(cms, ep, "EVAL", "measured", det_name(m, chosen[m]["main"]["i"])) if chosen.get(m, {}).get(
            "main") else None
        hd = full_s["detection"]["median"] if full_s else None
        ld = lo["detection"]["median"] if lo else None
        lf = lo["false_per_30d"]["median"] if lo else None
        lrows.append({"held_out_soil": soil, "loso_tau": chosen.get(m, {}).get("main"), "n_cells":
                      lo["detection"]["n_cells"] if lo else 0, "hgb_full_detection": hd, "loso_detection": ld,
                      "loso_false_per_30d": lf, "loso_lead_median_h": lo["lead_median_h"] if lo else None,
                      "ratio": ld / hd if (hd is not None and ld is not None and hd >= HGB_MIN - TOL) else None,
                      "assessable": hd is not None and hd >= HGB_MIN - TOL})
    lo_df = pd.DataFrame(lrows)
    write_csv(lo_df, "loso.csv")
    bad = any((r["ratio"] is not None and r["ratio"] < RATIO_MIN - TOL) or
              (r["loso_false_per_30d"] is not None and r["loso_false_per_30d"] > LOSO_FA_MAX + TOL) or
              r["loso_tau"] is None for r in lrows)
    q_b = ("NOT_TRANSFER" if bad else "NOT_ASSESSABLE" if not all(r["assessable"] for r in lrows)
           else "TRANSFERS_SOIL")
    # ---- PR-AUC
    from sklearn.metrics import average_precision_score
    soil_arr = np.concatenate(pr["soil"])
    y24, y6 = np.concatenate(pr["f24"]) > 0, np.concatenate(pr["f6"]) > 0
    arows = []
    for m in [x for x in MODELS if x in pr]:
        p = np.concatenate(pr[m])
        sel_ = soil_arr == m[5:] if m.startswith("LOSO_") else np.ones(len(p), bool)
        for lab, y in (("f24>0", y24), ("f6>0", y6)):
            if lab == "f6>0" and m != "HGB6h":
                continue
            arows.append({"model": m, "label": lab, "rows": int(sel_.sum()), "positive_share": float(y[sel_].mean()),
                          "pr_auc": float(average_precision_score(y[sel_], p[sel_])),
                          "subset": f"held-out soil {m[5:]}" if m.startswith("LOSO_") else "all EVAL rows"})
    write_csv(pd.DataFrame(arows), "pr_auc.csv")
    # ---- by column, main configuration episodes
    hgb_d = det_name("HGB", chosen["HGB"]["main"]["i"]) if chosen["HGB"]["main"] else None
    by_col = {f"{d}|{c}": M3.summary(cm, ep, "EVAL", "measured", d, columns=[c]) for d in [WSR, hgb_d] if d
              for c in DOMAIN}
    sm = pd.read_csv(os.path.join(OUT, P + "select_main_episodes.csv"))
    mk = M2.MAIN
    me = pd.concat([sm, ep], ignore_index=True)
    me = me[(me["soil"] == mk["soil"]) & (me["column"] == mk["column"]) & (me["z_cm"] == mk["z_cm"])
            & (me["c_kpa"] == mk["c_kpa"]) & (me["phi_deg"] == mk["phi_deg"]) & (me["beta_q"] == mk["beta_q"])]
    main_rows = []
    for (site, year, tfs), g in me.groupby(["site", "year", "t_fs_utc"]):
        r_ = {"site": site, "year": int(year), "t_fs_utc": tfs, "t_fs_local_date": g["t_fs_local_date"].iloc[0],
              "split": g["split"].iloc[0]}
        for d in [WSR, hgb_d]:
            gm = g[(g["detector"] == d) & (g["mode"] == "measured")]
            r_[f"{d}|measured_n_detected_of_{K_NODES}"] = int(gm["detected"].sum())
            r_[f"{d}|measured_lead_median_h"] = float(gm["lead_h"].median()) if gm["detected"].any() else None
        main_rows.append(r_)
    write_csv(pd.DataFrame(main_rows), "main_config_episodes.csv")
    np.savez_compressed(os.path.join(OUT, P + "fig_stash_eval.npz"),
                        **{f"{s}_{y}_{k}": np.asarray(v[k]) for (s, y), v in stash.items()
                           for k in ("k", "fs", "r72", "X", "p_hgb", "wsr")})
    figure(chosen)
    verdict = {
        "Q14_5a": {**q_a, "rule": "EVAL, measured, HGB at the same-false-alarm tau: AI_BETTER if median ddet >= 0.05, "
                                  "CI low > 0 in both bootstraps and median dFA <= 0.2 / 30 d; AI_WORSE if CI high < 0 "
                                  "in both; else AI_NOT_BETTER; NO_CANDIDATE if no tau on SELECT"},
        "Q14_5b": {"verdict": q_b, "per_soil": lrows,
                   "rule": "ratio = median detection LOSO / full HGB on the held-out soil's EVAL cells; TRANSFERS_SOIL "
                           "if every ratio >= 0.8 and LOSO median false <= 1.0; NOT_TRANSFER if one ratio < 0.8 or "
                           "false > 1.0; NOT_ASSESSABLE if full HGB detection < 0.1 on a soil"},
        "Q14_5c": {"eval_table": table, "paired": prow, "pr_auc": arows, "by_column": by_col,
                   "main_config_episodes": main_rows,
                   "importance_top5": pd.read_csv(os.path.join(OUT, P + "importance.csv")).head(5).to_dict("records")},
        "wsr_eval": wsr_ev, "fa_wsr_select": sel["fa_wsr_select"], "selected": chosen,
        "train_counts": read_json("train_counts.json"), "statement": STATEMENT}
    write_json("verdict.json", verdict)
    log(f"Q14_5a {q_a['verdict']}; Q14_5b {q_b}; HGB tau {chosen['HGB']['main']}")
    log("eval done")


def figure(chosen):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    items = []
    for split in ("select", "eval"):
        z = np.load(os.path.join(OUT, P + f"fig_stash_{split}.npz"))
        keys = sorted({k.rsplit("_", 1)[0] for k in z.files if k.endswith("_fs")})
        for sy in keys:
            v = {k: z[f"{sy}_{k}"] for k in ("k", "fs", "r72", "X", "p_hgb", "wsr")}
            items += [(sy, v, int(kk)) for kk in v["k"]]
    if not items:
        return
    tau = chosen["HGB"]["main"]["tau"] if chosen["HGB"]["main"] else None
    fig, axes = plt.subplots(len(items), 1, figsize=(10, 3.4 * len(items)), squeeze=False)
    for ax, (sy, v, kk) in zip(axes[:, 0], items):
        lo, hi = max(0, kk - 10 * 24), min(len(v["fs"]), kk + 3 * 24)
        tb = np.arange(BPH * lo, BPH * hi) / BPH
        for j, (d, col) in enumerate(zip(DEPTHS, ("tab:olive", "tab:green", "tab:blue"))):
            x = v["X"][:, j].astype(float)
            xt, _ = compensate(x, ~layer0(x))
            ax.plot(tb, xt[BPH * lo:BPH * hi], color=col, lw=0.8, label=f"x~{d} (node k = 0)")
        ax.fill_between(tb, 0.02, 0.06, where=v["wsr"][BPH * lo:BPH * hi], color="tab:purple", alpha=0.6,
                        transform=ax.get_xaxis_transform(), label="WSR alarm")
        if tau is not None:
            al = ai_alarm(v["p_hgb"], tau, len(v["X"]))
            ax.fill_between(tb, 0.08, 0.12, where=al[BPH * lo:BPH * hi], color="tab:red", alpha=0.6,
                            transform=ax.get_xaxis_transform(), label="HGB alarm")
        ax2 = ax.twinx()
        ax2.plot(np.arange(lo, hi), v["fs"][lo:hi], color="k", lw=1.2, label="FS")
        ax2.axhline(1.0, color="k", ls=":", lw=0.8)
        ax3 = ax.twinx()
        ax3.spines["right"].set_position(("outward", 45))
        ax3.plot(np.arange(lo, hi), v["r72"][lo:hi], color="tab:cyan", lw=1, label="R72 (mm)")
        ax3.set_ylabel("R72 (mm)", color="tab:cyan")
        ax4 = ax.twinx()
        ax4.spines["right"].set_position(("outward", 90))
        ax4.plot(np.arange(lo, hi), np.clip(v["p_hgb"][lo:hi], 1e-5, 1), color="tab:red", lw=1, label="p HGB")
        if tau is not None:
            ax4.axhline(tau, color="tab:red", ls="--", lw=0.8, label=f"tau = {tau:.3g}")
        ax4.set_yscale("log")
        ax4.set_ylim(1e-5, 1)
        ax4.set_ylabel("p HGB (log)", color="tab:red")
        ax.axvline(kk, color="k", ls=":", lw=0.8)
        ax.set_title(f"{sy}: FS < 1 at season hour {kk} (m14_2 main configuration, z = 150 cm, node k = 0)", fontsize=9)
        ax.set_xlabel("hour of season (from 1 April 00:00 UTC)")
        ax.set_ylabel("soil moisture (%)")
        ax2.set_ylabel("FS")
        hs = [h for a in (ax, ax2, ax4) for h in a.get_legend_handles_labels()[0]]
        ls = [lb for a in (ax, ax2, ax4) for lb in a.get_legend_handles_labels()[1]]
        ax.legend(hs, ls, fontsize=6, ncol=4, loc="upper left")
    fig.text(0.5, 0.004, "Truth = FS < 1 of the m14_2 model, not a real landslide; upper bound inside the simulation. "
                         "SIMULATED_SENSOR; rain GPM.", ha="center", fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, P + "fig_episodes.png"), dpi=120)
    fig.savefig(os.path.join(OUT, P + "fig_episodes.pdf"))
    plt.close(fig)


# ----------------------------------------------------------------------------- report, mirror
def stage_report():
    require("verdict.json", "gate_result.json")
    log("report start")
    rc, msg = M2.run_pytest("tests/")
    set_gate({"gate_id": "G6_PYTEST", "status": "PASS" if rc == 0 else "FAIL",
              "observed": {"returncode": rc, "summary": msg}})
    d = read_json("gate_result.json")
    d["overall_status"] = "PASS" if all(g["status"] == "PASS" for g in d["gates"].values()) else "FAIL"
    d["plan_commit"] = git("log", "-1", "--format=%h", "--", PLAN)
    d["deviations_commit"] = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    v = read_json("verdict.json")
    d["verdict"] = {q: v[q]["verdict"] for q in ("Q14_5a", "Q14_5b")}
    write_json("gate_result.json", d)
    import phydrus
    import sklearn
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("numpy", "pandas", "scikit-learn", "torch", "phydrus",
                                                            "pyarrow", "matplotlib", "joblib")},
           "sklearn": sklearn.__version__, "phydrus": phydrus.__version__, "git_head": git("rev-parse", "HEAD"),
           "hydrus_exe_sha256": sha256(M1.DEFAULT_EXE) if os.path.exists(M1.DEFAULT_EXE) else None}
    write_json("environment.json", env)
    log(f"report done: overall {d['overall_status']}; {jdump({k: g['status'] for k, g in d['gates'].items()})}")


def stage_mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m14_5/m14_5_report.md first")
    dst = "artifacts/results/m14_5"
    os.makedirs(dst, exist_ok=True)
    allf = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in allf if os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]  # hash only
    for f in allf:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    mdir = os.path.join(OUT, "models")
    models = sorted(os.listdir(mdir)) if os.path.isdir(mdir) else []
    write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "not_mirrored_over_10MB": big, "models_hash_only": [f"models/{m}" for m in models],
         "files": {**{f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(os.path.join(OUT, f))}
                      for f in allf},
                   **{f"models/{m}": {"sha256": sha256(os.path.join(mdir, m)),
                                      "bytes": os.path.getsize(os.path.join(mdir, m))} for m in models}}},
        indent=2) + "\n")
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(allf) - len(big)} files to {dst}; hash only: {big} + {len(models)} model files")


# ----------------------------------------------------------------------------- main
STAGES = {"dev": stage_dev, "train": stage_train, "select": stage_select, "eval": stage_eval, "report": stage_report,
          "mirror": stage_mirror}

if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["extend", "count", "dev", "train", "select", "eval", "report", "mirror"])
    ap.add_argument("--exe", default=os.environ.get("HYDRUS_EXE", M1.DEFAULT_EXE))
    a = ap.parse_args()
    set_out(os.path.join(OUT, "dev") if a.stage == "dev" else OUT)
    if a.stage == "extend":
        stage_extend(a.exe)
    elif a.stage == "count":
        stage_count()
    else:
        STAGES[a.stage]()
