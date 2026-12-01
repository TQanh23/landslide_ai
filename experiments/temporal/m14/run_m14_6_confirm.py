"""m14_6: does the AI warn earlier than WSR? Confirmation on 11 rain seasons nobody has looked at (2001-2009, 2024, 2025).

Plan: artifacts/decisions/m14_6_plan.md, amendments A1, A2, A3; deviations: artifacts/decisions/m14_6_deviations.md.
Imported, not copied: m14_2 (tasks, execute, crossings, fs_infinite_slope, crawl, gate_g3), m14_3 (make_node,
truth_cells with danger_starts, cell_metrics), m14_4 (paired), m14_5 (features, Scorer, wsr_alarm, ai_alarm, models,
duplicate) and m14_5a (TimeScorer: alarm on-time). New here: the CONFIRM HYDRUS runs, the h-hour alarm hold (branch
A2), the early-detection metric E_L, RF / XGBoost / LightGBM trained once on the m14_5 TRAIN table (amendment A2) and
the bootstraps for any number of runs per stratum. HGB, LR, GRU and HGB-60R of m14_5 are frozen.
Provenance: HYDRUS h, theta, FS: SIMULATED; node series SIMULATED_SENSOR (noise ranges THIRD_PARTY_SENSOR); GPM rain
HISTORICAL_REMOTE_SENSING; Yagi landslide dates HISTORICAL_EVENT; AI probabilities are model output.
The truth is FS < 1 of a model, not a real landslide. Experimental prototype; no operational claim.

Stages (run from the repo root, in this order; every log line carries an increasing sequence number):
    python experiments/temporal/m14/run_m14_6_confirm.py extend | g2_a3 | count | dev | train_new | select | confirm | report | mirror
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
from concurrent.futures import ThreadPoolExecutor
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M5A = load_module(os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_m14_5a_alarm_time.py"),
                  "run_m14_5a_alarm_time")
M5 = M5A.M5
M4, M3, M2, M1 = M5.M4, M5.M3, M5.M2, M5.M1
sha256, jdump, git, log = M5.sha256, M5.jdump, M5.git, M5.log

OUT, DATA, P = "results/m14_6", "data/m14_6", "m14_6_"
PLAN = "artifacts/decisions/m14_6_plan.md"
AMENDMENTS = tuple(f"artifacts/decisions/m14_6_plan_amendment_A{i}.md" for i in (1, 2, 3))
DEV = "artifacts/decisions/m14_6_deviations.md"
M145, M145_MAN = "results/m14_5", "artifacts/results/m14_5/m14_5_model_manifest.json"
TRAIN_TABLE = "results/m14_5/m14_5_train_table.parquet"
BPH, K_NODES, CELL, WSR, TAU, FEATURES, TOL = (M5.BPH, M5.K_NODES, M5.CELL, M5.WSR, M5.TAU, M5.FEATURES, M5.TOL)
DOMAIN, SITES, SOILS = M5.DOMAIN, M5.SITES, M2.SOILS
# plan section 1
CONFIRM_YEARS = tuple(range(2001, 2010)) + (2024, 2025)
PERIODS = {"2001-2009": tuple(range(2001, 2010)), "2024-2025": (2024, 2025)}
RANGES = (("2001-01-01", "2009-12-31"), ("2024-01-01", "2025-12-31"))
MIN_SEASONS, MIN_POSITIVES = 6, 50
SEED_CONFIRM0 = 160000  # 160000 + 10 r + k
G2_RUN, G2_TOL, G1_TOL = M5.G2_RUN, 1e-9, 1e-9
# amendment A3: the only SATURATED runs accepted (series up to the saturation hour, m14_2 D16)
A3_SATURATED = ("TT_ROSETTA3_Ks1_B2p_150_ET0_2024", "TT_ROSETTA3_Ks1_B2p_150_ET0_2025",
                "TT_CARSEL_PARRISH_CL_Ks10_B2p_150_ET0_2024")
# plan sections 2, 3
TAU_A1 = 0.006768750009458534
HOLD_H = (0, 6, 12, 24)
DH_SELECT = 2.0  # h / 30 d above WSR on SELECT
# plan sections 4, 5; amendment A2 section 3
L_H = (6, 12, 24)
F_EP, F_DET, F_FALSE, F_DAYS, F_E6, F_E12, F_E24, F_ON = range(8)
METRICS = ("E_6", "E_12", "E_24", "D", "FA", "H", "lead_median_h")
CI_BRANCH, CI95 = (0.833, 99.167), (2.5, 97.5)
DE_MIN, DD_MIN, DFA_MAX, DH_MAX = 0.05, -0.05, 0.2, 2.0
N_BOOT, BOOT_SEED = M3.N_BOOT, M3.BOOT_SEED
# amendment A1 (frozen m14_5 models) and A2 (new models)
FROZEN = ("HGB", "LR", "GRU", "HGB60R")
NEW = ("RF", "XGB", "LGBM")
NEW_PARAMS = {
    "RF": dict(n_estimators=300, min_samples_leaf=100, max_features="sqrt", max_samples=0.5, n_jobs=-1),
    "XGB": dict(n_estimators=200, learning_rate=0.05, max_depth=6, min_child_weight=10, subsample=0.8,
                colsample_bytree=0.8, reg_lambda=1.0, tree_method="hist"),
    "LGBM": dict(n_estimators=200, learning_rate=0.05, num_leaves=31, min_child_samples=100, subsample=0.8,
                 subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbose=-1)}
NEW_SEEDS = {"RF": (17,), "XGB": M5.SEEDS, "LGBM": M5.SEEDS}
A3_TIE = 0.005
DEV_RUN = "TT_ROSETTA3_Ks1_B2p_150_ET0_2017"  # SELECT, has one main-configuration episode
MAIN_KEY = tuple(M2.MAIN[k] for k in ("soil", "column", "z_cm", "c_kpa", "phi_deg", "beta_q"))
STATEMENT = "Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật."
# plan section 6: regional dates from public sources, an illustration, not a label of any node (HISTORICAL_EVENT)
YAGI = {
    "point": {"local_time": "2024-09-09 15:30", "place": "Tân Phượng, Lục Yên, Yên Bái",
              "what": "đất đá từ quả đồi sạt xuống khu dân cư, vùi lấp 5 ngôi nhà",
              "source": "VnExpress, 'Sạt lở, ngập lụt cướp đi nhiều sinh mạng khắp các tỉnh phía Bắc', 9/9/2024",
              "url": "https://vnexpress.net/hau-qua-bao-yagi-4790589.html"},
    "interval": {"local_dates": ["2024-09-06", "2024-09-08"], "place": "Trạm Tấu và Mù Cang Chải, Yên Bái",
                 "what": "sạt taluy và sạt lở đường trong đợt mưa 19h 6/9 đến 6h 8/9 (không có giờ của từng điểm)",
                 "source": "Báo Lào Cai điện tử, 'Yên Bái đã có 1 người chết; thiệt hại trên 400 nhà, trên 600 ha cây "
                           "trồng, nhiều tuyến giao thông', 8/9/2024",
                 "url": "https://baolaocai.vn/22/328433/Yen-Bai-da-co-1-nguoi-chet-thiet-hai-tren-400-nha-tren-600-ha-"
                        "cay-trong-nhieu-tuyen-giao-thong.aspx"},
    "provenance": "HISTORICAL_EVENT", "note": "ngày của khu vực, không phải nhãn của từng nút"}
YAGI_WIN = ("2024-09-01", "2024-09-16")  # local, end of 15 September

_node_seed = M5.node_seed
M5.node_seed = lambda t, k: (SEED_CONFIRM0 + 10 * int(t["r"]) + k if t["split"] == "CONFIRM" else _node_seed(t, k))


# ----------------------------------------------------------------------------- files, log, gates
def set_out(out):
    global OUT
    OUT = out
    os.makedirs(OUT, exist_ok=True)
    M5.SEQ.update(n=None, path=os.path.join(OUT, P + "run_log.txt"))  # M5.OUT stays results/m14_5 (read only)


def path(name):
    return os.path.join(OUT, P + name)


def write_text(p, text):
    M1.write_text(p, text)


def write_json(name, obj):
    write_text(path(name), jdump(obj, indent=2) + "\n")


def read_json(name):
    with open(path(name), encoding="utf-8") as f:
        return json.load(f)


def update_json(name, key, value):
    d = read_json(name) if os.path.exists(path(name)) else {}
    d[key] = value
    write_json(name, d)


def write_csv(df, name):
    df.to_csv(path(name), index=False, lineterminator="\n")


def set_gate(gid, ok, observed):
    d = read_json("gate_result.json") if os.path.exists(path("gate_result.json")) else {"task": "m14_6", "gates": {}}
    d["gates"][gid] = {"gate_id": gid, "status": "PASS" if ok else "FAIL", "observed": observed}
    write_json("gate_result.json", d)
    log(f"{gid} {'PASS' if ok else 'FAIL'}: {jdump(observed)[:1500]}")
    if not ok:
        raise SystemExit(f"{gid} FAIL: stop, record a deviation, commit, report (plan section 8)")


def require(*names):
    miss = [n for n in names if not os.path.exists(path(n))]
    if miss:
        raise SystemExit(f"previous stage output missing: {miss}")


def require_gates(*gids):
    g = read_json("gate_result.json")["gates"]
    bad = [x for x in gids if g.get(x, {}).get("status") != "PASS"]
    if bad:
        raise SystemExit(f"gates not PASS: {bad}")


# ----------------------------------------------------------------------------- inputs, rain, runs
def check_hashes():
    out = {k: {"match": v["match"], "sha256": v.get("sha256")} for k, v in M5.check_inputs().items()}
    for f, v in json.load(open(M5A.MAN, encoding="utf-8"))["files"].items():  # every m14_5 file and model
        got = sha256(os.path.join(M145, f))
        out[f"m14_5/{f}"] = {"match": got == v["sha256"], "sha256": got}
    got = sha256(os.path.join(M145, "m14_5_model_manifest.json"))
    out["m14_5_model_manifest mirror"] = {"match": got == sha256(M145_MAN), "sha256": got}
    return out


def crawl_confirm():
    """m14_2 crawl() for MCC and TT, one call per date range (plan 1.2), centres from m14_2_sites.csv; at most 3 tries
    per range. The call also downloads the YenBai_001 check point (not used)."""
    site_df = pd.read_csv(os.path.join(M3.M142, "m14_2_sites.csv")).set_index("site", drop=False)
    saved = {k: getattr(M2, k) for k in ("GPM_START", "GPM_END", "GPM_DIR", "sites")}
    M2.sites = lambda: site_df
    tries = {}
    try:
        for a, b in RANGES:
            M2.GPM_START, M2.GPM_END, M2.GPM_DIR = a, b, os.path.join(DATA, f"{a[:4]}_{b[:4]}")
            for i in range(M5.CRAWL_TRIES):
                try:
                    M2.crawl()
                    tries[f"{a}..{b}"] = i + 1
                    break
                except (Exception, SystemExit) as e:
                    log(f"crawl {a}..{b} attempt {i + 1} failed: {e}")
            else:
                raise SystemExit(f"rain {a}..{b} not downloaded after 3 attempts: deviation needed (plan 1.2)")
    finally:
        for k, v in saved.items():
            setattr(M2, k, v)
    for s in SITES:
        d = pd.concat([pd.read_csv(os.path.join(DATA, f"{a[:4]}_{b[:4]}", f"gpm_{s}.csv")) for a, b in RANGES])
        d.sort_values("date").to_csv(os.path.join(DATA, f"gpm_{s}.csv"), index=False, lineterminator="\n")
    return tries


def load_confirm_gpm():
    g = {s: pd.read_csv(os.path.join(DATA, f"gpm_{s}.csv"), parse_dates=["date"]).set_index("date") for s in SITES}
    assert all(v.index.is_unique for v in g.values())
    return g


def season_years(gpm):
    """Years with every day of the HYDRUS season (1 April - 31 October) at both sites; the others are dropped (1.2)."""
    ok = []
    for y in CONFIRM_YEARS:
        try:
            for s in SITES:
                M1.season_rain(gpm[s], y)
            ok.append(y)
        except AssertionError:
            log(f"season {y}: missing rain days; year dropped at both sites (plan 1.2)")
    return ok


def context6():
    ctx = M5.context()
    ctx["gpm"] = load_confirm_gpm()
    return ctx


def confirm_tasks(years):
    old = M1.YEARS
    M1.YEARS = list(years)
    try:
        tl = M2.tasks("official", SITES)
    finally:
        M1.YEARS = old
    tl = [t for t in tl if t["exp"] == "R_GPM" and t["column"] in DOMAIN]
    tl.sort(key=lambda t: (SOILS.index(t["soil"]), DOMAIN.index(t["column"]), SITES.index(t["site"]), t["year"]))
    for i, t in enumerate(tl):
        t["r"] = i
    assert len(tl) == len(SOILS) * len(DOMAIN) * len(SITES) * len(years)
    return tl


def confirm_runs():
    rs = pd.read_csv(path("run_status.csv"))
    rs["split"], rs["role"], rs["year"] = "CONFIRM", "domain", rs["year"].astype(int)
    return rs


def obs_confirm():
    cols = ["run", "time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM]
    ob = pd.read_parquet(path("hydrus_obs_confirm.parquet"), columns=cols)
    return {n: g.drop(columns="run").reset_index(drop=True) for n, g in ob.groupby("run", sort=False)}


def confirm_seeds(rs):
    return {int(r): [SEED_CONFIRM0 + 10 * int(r) + k for k in range(K_NODES)] for r in rs["r"]}


def stage_extend(exe):
    if os.path.exists(path("run_status.csv")):
        raise SystemExit("extend already ran: one official run only")
    os.makedirs(DATA, exist_ok=True)
    log(f"extend start; plan commit {git('log', '-1', '--format=%h', '--', PLAN)}; exe {exe} sha256 {sha256(exe)}")
    sha = check_hashes()
    bad = [k for k, v in sha.items() if not v["match"]]
    log(f"input SHA256: {len(sha) - len(bad)}/{len(sha)} match; mismatch {bad}")
    if bad:
        raise SystemExit("input SHA256 mismatch: stop")
    if all(os.path.exists(os.path.join(DATA, f"gpm_{s}.csv")) for s in SITES):
        tries = "files exist (downloaded once)"
    else:
        tries = crawl_confirm()
    gpm = load_confirm_gpm()
    rain = {s: {"path": f"{DATA}/gpm_{s}.csv", "sha256": sha256(os.path.join(DATA, f"gpm_{s}.csv")), "rows": len(g)}
            for s, g in gpm.items()}
    years = season_years(gpm)
    log(f"rain: {jdump(rain)}; tries {tries}; seasons used {years}")
    if len(years) < MIN_SEASONS:
        write_json("verdict.json", {"verdict": "INSUFFICIENT_SEASONS", "years": years, "statement": STATEMENT})
        raise SystemExit("INSUFFICIENT_SEASONS: stop (plan 1.2)")
    tl = confirm_tasks(years)
    gpm_old = M5.context()["gpm"]
    vgd = pd.read_csv(M2.VG).set_index("config").to_dict("index")
    g2t = {"exp": "R_GPM", "name": "G2_" + G2_RUN, "site": "MCC", "year": 2017, "soil": "ROSETTA3_Ks1",
           "column": "B1", "et": 0.0}
    ws_root = os.path.abspath(os.path.join(OUT, "hydrus_ws"))
    os.makedirs(ws_root, exist_ok=True)
    t0, rows, obs = time.time(), [], {}
    with ThreadPoolExecutor(max_workers=M5.N_WORKERS) as ex:
        futs = [ex.submit(M2.execute, exe, ws_root, g2t, gpm_old, vgd)]
        futs += [ex.submit(M2.execute, exe, ws_root, t, gpm, vgd) for t in tl]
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
    cf = runs[runs["name"] != g2t["name"]].copy()
    cf["r"] = [t["r"] for t in tl]
    write_csv(cf, "run_status.csv")
    long = pd.concat([obs[t["name"]].assign(exp="R_GPM", soil=t["soil"], column=t["column"], run=t["name"])
                      for t in tl if t["name"] in obs], ignore_index=True)
    long["provenance"] = M5.PROV_MODEL
    long.to_parquet(path("hydrus_obs_confirm.parquet"), index=False)
    log(f"HYDRUS: {len(runs)} runs, status {runs['status'].value_counts().to_dict()}, {time.time() - t0:.0f} s")
    update_json("experiment_config.json", "extend", {
        "plan": {p: sha256(p) for p in (PLAN, *AMENDMENTS)}, "inputs_sha256": {k: v["sha256"] for k, v in sha.items()},
        "rain": rain, "rain_code": "m14_2 crawl() (m12_11), two date ranges; MCC = new download at the MCC centre",
        "ranges": RANGES, "crawl_tries": tries, "years": years,
        "years_dropped": sorted(set(CONFIRM_YEARS) - set(years)), "n_runs": len(tl),
        "order": "soil, column, site, year (r)", "hydrus": {"workers": M5.N_WORKERS, "exe_sha256": sha256(exe)},
        "node_seed": "160000 + 10 r + k"})
    ref = pd.read_parquet(os.path.join(M3.M142, "m14_2_hydrus_obs.parquet"), filters=[("run", "==", G2_RUN)])
    new = obs.get(g2t["name"])
    cols = ["time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM]
    same = new is not None and len(new) == len(ref) and bool(np.allclose(
        new[cols].to_numpy(float), ref[cols].to_numpy(float), atol=G2_TOL, rtol=0, equal_nan=True))
    diff = float(np.nanmax(np.abs(new[cols].to_numpy(float) - ref[cols].to_numpy(float)))) if same else None
    g3 = M2.gate_g3([r for r in rows if r["name"] != g2t["name"]])
    set_gate("G2_HYDRUS", same and bool((cf["status"] == "OK").all()) and g3["status"] == "PASS",
             {"reproduce_m14_2": {"run": G2_RUN, "rows": len(ref), "max_abs_diff": diff, "match": same},
              "confirm_runs": len(cf), "confirm_status": cf["status"].value_counts().to_dict(),
              "balance_rain_m14_2_G3": g3["observed"], "balance_status": g3["status"]})
    log("extend done")


def g2_a3_ok(status, n_hours, sat_hour):
    """Amendment A3: {run: status} is OK or one of A3_SATURATED; every series ends at the full season, or at the
    saturation hour for a SATURATED run. n_hours, sat_hour: {run: int}."""
    sat = {n for n, v in status.items() if v != "OK"}
    full = max(n_hours.values())
    return (set(status.values()) <= {"OK", "SATURATED"} and sat <= set(A3_SATURATED) and set(n_hours) == set(status)
            and all(n_hours[n] == (sat_hour[n] if n in sat else full) for n in status))


def stage_g2_a3():
    """G2 re-evaluated from the saved extend outputs (amendment A3); no HYDRUS run, the first FAIL is kept."""
    require("run_status.csv", "hydrus_obs_confirm.parquet", "gate_result.json")
    first = read_json("gate_result.json")["gates"]["G2_HYDRUS"]
    if first["status"] == "PASS":
        raise SystemExit("G2 already PASS")
    log("g2_a3 start (amendment A3)")
    rs = pd.read_csv(path("run_status.csv")).set_index("name")
    n = pd.read_parquet(path("hydrus_obs_confirm.parquet"), columns=["run"])["run"].value_counts().to_dict()
    sat = {k: int(round(24 * v)) for k, v in rs["sat_start_time_day"].dropna().items()}
    o = first["observed"]
    update_json("experiment_config.json", "amendment_A3", {
        "sha256": sha256(AMENDMENTS[2]), "saturated_runs_hours_used": {k: n[k] for k in sat}})
    ok = (o["reproduce_m14_2"]["match"] and o["balance_status"] == "PASS" and bool(rs["obs_complete"].all())
          and g2_a3_ok(rs["status"].to_dict(), n, sat))
    set_gate("G2_HYDRUS", ok, {**o, "rule": "amendment A3", "saturated_runs_hours_used": {k: n[k] for k in sat},
                               "full_season_hours": max(n.values()), "first_evaluation": "FAIL (plan section 7, D12)"})
    log("g2_a3 done")


def stage_count():
    require("hydrus_obs_confirm.parquet", "run_status.csv")
    require_gates("G2_HYDRUS")
    log("count start (truth only, no detector)")
    ctx, rs, obs = context6(), confirm_runs(), obs_confirm()
    rows = []
    for t in rs.to_dict("records"):
        cells, local, _ = M5.run_truth(t, obs[t["name"]], ctx)
        rows += [{**dict(zip(CELL, c["key"])), "site": t["site"], "year": t["year"], "t_fs_hour": int(j),
                  "t_fs_local_date": str(local[j].date())} for c in cells for j in c["k"]]
    ep = pd.DataFrame(rows, columns=CELL + ["site", "year", "t_fs_hour", "t_fs_local_date"])
    out = {"n_cell_episodes": len(ep), "min_required": MIN_POSITIVES,
           "n_distinct_rain_events_site_x_local_date": len(ep[["site", "t_fs_local_date"]].drop_duplicates()),
           "n_cells_with_episode": len(ep[CELL].drop_duplicates()),
           "by_soil_column": ep.groupby(["soil", "column"]).size().rename("n").reset_index().to_dict("records"),
           "by_site": ep.groupby("site").size().to_dict(),
           "by_year": {str(k): int(v) for k, v in ep.groupby("year").size().items()},
           "status": "OK" if len(ep) >= MIN_POSITIVES else "INSUFFICIENT_POSITIVES"}
    write_json("confirm_counts.json", out)
    write_csv(ep, "confirm_episodes_truth.csv")
    log(f"CONFIRM danger episodes by cell: {jdump(out)}")
    if out["status"] != "OK":
        write_json("verdict.json", {"verdict": "INSUFFICIENT_POSITIVES", "counts": out, "statement": STATEMENT})
        raise SystemExit("INSUFFICIENT_POSITIVES: stop before scoring (plan 1.3)")
    log("count done")


# ----------------------------------------------------------------------------- alarms, models
def hold_hours(p, tau, h, m):
    """Branch A2 (plan section 3): on at bin b if an hour k with p(k) >= tau was decided in (b - h hours, b].
    h = 0 is the m14_5 alarm (a decision holds until the next one), the same as h = 1."""
    on = (np.asarray(p) >= tau).astype(float)
    if h > 1:
        on = pd.Series(on).rolling(h, min_periods=1).max().to_numpy()
    return M5.ai_alarm(on, 0.5, m)


def gname(model, h, i):
    return f"{model}_h{h:02d}_t{i:02d}"


def fit_new(name, seed, Xd, y, w):
    if name == "RF":
        from sklearn.ensemble import RandomForestClassifier as C
    elif name == "XGB":
        from xgboost import XGBClassifier as C
    else:
        from lightgbm import LGBMClassifier as C
    return C(**NEW_PARAMS[name], random_state=seed).fit(Xd, y, sample_weight=w)


def model_names(m):
    return list(m.feature_name_) if hasattr(m, "feature_name_") else list(m.feature_names_in_)


class Models6:
    """Frozen m14_5 models (M5.Models) and the new models of m14_6_model_manifest.json."""

    def __init__(self, new=True):
        import joblib
        self.m5 = M5.Models()
        self.new = {}
        for n, v in (read_json("model_manifest.json")["models"] if new else {}).items():
            fs = []
            for f in v["files"]:
                fp = os.path.join(OUT, f["path"])
                if sha256(fp) != f["sha256"]:
                    raise SystemExit(f"model file SHA256 mismatch: {fp}")
                fs.append(joblib.load(fp))
            self.new[n] = fs

    def check_names(self):
        res = {k: v for k, v in self.m5.check_names().items() if k in FROZEN}
        res.update({n: all(model_names(m) == FEATURES for m in fs) for n, fs in self.new.items()})
        return res

    def predict(self, F, G_nodes, names):
        p = self.m5.predict(F, G_nodes, names=[n for n in names if n in FROZEN])
        for n in names:
            if n in self.new:
                p[n] = np.mean([m.predict_proba(F[FEATURES])[:, 1] for m in self.new[n]], axis=0)
        return p


# ----------------------------------------------------------------------------- scoring
class Scorer6(M5A.TimeScorer):
    """m14_5a TimeScorer (detection, lead, false alarms, on-time) folded into one array per (run, mode): cells x
    detectors x (n_ep, n_det, n_false, n_days, n early >= 6/12/24 h), and on-bins per detector. keep_rows=False (the
    SELECT grid) drops the per-episode rows and the m14_3 accumulators after each series."""

    def __init__(self, dets, keep_rows=True):
        super().__init__(full=dets)
        self.dets, self.keep_rows = list(dets), keep_rows
        self.di = {d: i for i, d in enumerate(self.dets)}
        self.A, self.on, self.cells, self.rows = {}, {}, {}, []

    def score(self, t, s, alarms, cells, ts, local, mask):
        super().score(t, s, alarms, cells, ts, local, mask)
        key = (t["name"], s["mode"])
        if key not in self.A:
            self.cells[t["name"]] = [c["key"] for c in cells]
            self.A[key] = np.zeros((len(cells), len(self.dets), 7))
            self.on[key] = np.zeros(len(self.dets))
        ci_ = {k: i for i, k in enumerate(self.cells[t["name"]])}
        A = self.A[key]
        for (ck, _, _, d), v in self.racc.items():
            A[ci_[ck], self.di[d], :4] += v
        for r in self.ep_rows:  # columns M5.EP_COLS
            if r[17]:
                A[ci_[(r[5], r[6], *r[7:11])], self.di[r[16]], 4:] += [r[18] >= L - TOL for L in L_H]
        for r in self.nodes:
            self.on[key][self.di[r["detector"]]] += r["on_bins"]
        if self.keep_rows:
            self.rows += self.ep_rows
        else:
            self.acc.clear()
        for x in (self.racc, self.ep_rows, self.nodes, self.out, self.dur):
            x.clear()


def run_pass(split, runs, obs, ctx, models, names, alarms, sc, noiseless_names=None, n_nodes=K_NODES, stash=None):
    """Every run of a split: nodes, features, probabilities of `names`, alarms(s, r72b) through the scorer. Noiseless
    series only when noiseless_names is given (the models needed there)."""
    for i, t in enumerate(runs.to_dict("records")):
        o = obs[t["name"]]
        nodes, _, cells, local, mask, r72 = M5.run_rows(t, o, ctx, n_nodes, noiseless=noiseless_names is not None)
        ts = M2.season_axis(t["year"], len(o))[0]
        r72b = np.repeat(r72, BPH)
        for mode, nm in (("noiseless", noiseless_names), ("measured", names)):
            ss = [s for s in nodes if s["mode"] == mode]
            if not ss:
                continue
            pm = models.predict(pd.concat([s["F"] for s in ss], ignore_index=True), [s["G"] for s in ss], nm)
            for j, s in enumerate(ss):
                s["p"] = {m: v[j * len(o):(j + 1) * len(o)] for m, v in pm.items()}
                s["alarms"] = alarms(s, r72b)
                sc.score(t, s, s["alarms"], cells, ts, local, mask)
                if stash is None:
                    del s["alarms"]
        if stash is not None:
            stash(t, nodes, cells, ts, ctx)
        if (i + 1) % 20 == 0:
            log(f"{split}: {i + 1}/{len(runs)} runs scored")
    log(f"{split}: {len(runs)} runs scored ({len(runs) * n_nodes} nodes)")


def make_alarms(spec, noiseless=()):
    """spec: {detector: (model, tau, h)}; WSR always. On the noiseless series only the detectors in `noiseless`."""
    def f(s, r72b):
        a = {WSR: M5.wsr_alarm(s["X"][:, 2], r72b)}
        for d, (m, tau, h) in spec.items():
            if s["mode"] == "measured" or d in noiseless:
                a[d] = hold_hours(s["p"][m], tau, h, len(s["X"]))
        return a
    return f


# ----------------------------------------------------------------------------- metrics and bootstrap (plan section 4)
class Strata:
    """Per stratum (soil, column): array (runs, scored cells, detectors, 8 fields); runs ordered by (site, year).
    keep(run) = False sets a run's counts to zero (subset by site or period)."""

    def __init__(self, sc, runs, mode, keep=None):
        self.dets, self.blocks = sc.dets, []
        for st in [(s, c) for s in SOILS for c in DOMAIN]:
            rr = runs[(runs["soil"] == st[0]) & (runs["column"] == st[1])].sort_values(["site", "year"])
            names = rr["name"].tolist()
            if not names:
                continue
            A = np.stack([np.concatenate([sc.A[(n, mode)], np.broadcast_to(sc.on[(n, mode)][None, :, None], (
                sc.A[(n, mode)].shape[0], len(sc.dets), 1))], axis=2) for n in names])
            if keep is not None:
                A = A * np.array([keep(r) for r in rr.to_dict("records")], float)[:, None, None, None]
            scored = A.sum(0)[:, 0, F_EP] > 0  # detector 0 = WSR: episodes do not depend on the detector
            cells = [c for c, k in zip(sc.cells[names[0]], scored) if k]
            self.blocks.append((st, names, cells, A[:, scored]))
        self.cells = [c for b in self.blocks for c in b[2]]

    def point(self):
        return np.concatenate([b[3].sum(0) for b in self.blocks])  # (cells, dets, 8)

    def boot_runs(self):
        n = {len(b[1]) for b in self.blocks}
        assert len(n) == 1, n
        n = n.pop()
        idx = np.random.default_rng(BOOT_SEED).integers(0, n, (N_BOOT, len(self.blocks), n))
        return np.concatenate([np.tensordot(self.weights(idx[:, i], n), b[3], (1, 0)) for i, b in
                               enumerate(self.blocks)], axis=1), idx  # (N_BOOT, cells, dets, 8)

    @staticmethod
    def weights(idx, n):
        return np.stack([(idx == j).sum(1) for j in range(n)], axis=1).astype(float)

    def boot_cells(self):
        S, C = self.point(), len(self.cells)
        idx = np.random.default_rng(BOOT_SEED).integers(0, C, (N_BOOT, C))
        return S[idx], idx


def metrics(S):
    """S (..., cells, dets, 8) -> {metric: (..., dets)}. E_L and D pooled over cells with an episode, FA and H medians
    over those cells (per 30 node-days)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        has = S[..., F_EP] > 0
        tot = S[..., F_EP].sum(-2)
        m = {f"E_{L}": S[..., 4 + i].sum(-2) / tot for i, L in enumerate(L_H)}
        m["D"] = S[..., F_DET].sum(-2) / tot
        d30 = S[..., F_DAYS] / M3.DAYS_PER
        m["FA"] = np.nanmedian(np.where(has, S[..., F_FALSE] / d30, np.nan), axis=-2)
        m["H"] = np.nanmedian(np.where(has, S[..., F_ON] / BPH / d30, np.nan), axis=-2)
    return m


def cell_rates(S):
    """Per-cell detection rate and false alarms per 30 d, NaN without an episode (m14_5 run_boot)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        has = S[..., F_EP] > 0
        return (np.where(has, S[..., F_DET] / S[..., F_EP], np.nan),
                np.where(has, S[..., F_FALSE] / (S[..., F_DAYS] / M3.DAYS_PER), np.nan))


def hist_median(H):
    """Median (h) of lead histograms over 10-min bins (last axis 0..432); NaN if empty."""
    n, c = H.sum(-1), np.cumsum(H, axis=-1)
    a = (c > np.floor((n - 1) / 2)[..., None]).argmax(-1)
    b = (c > np.floor(n / 2)[..., None]).argmax(-1)
    return np.where(n > 0, (a + b) / 2 / BPH, np.nan)


def lead_tables(ep, st, mode):
    """Lead histograms per (detector, stratum, run) and per (detector, cell)."""
    nb = M3.LOOK_H * BPH + 1
    ri = {n: (i, j) for i, b in enumerate(st.blocks) for j, n in enumerate(b[1])}
    ci_ = {c: i for i, c in enumerate(st.cells)}
    di = {d: i for i, d in enumerate(st.dets)}
    HR = np.zeros((len(st.dets), len(st.blocks), max(len(b[1]) for b in st.blocks), nb))
    HC = np.zeros((len(st.dets), len(st.cells), nb))
    e = ep[(ep["mode"] == mode) & ep["detected"]]
    for run, d, lead, *key in e[["run", "detector", "lead_h"] + CELL].itertuples(index=False):
        k = int(round(lead * BPH))
        HR[(di[d], *ri[run], k)] += 1
        HC[di[d], ci_[tuple(key)], k] += 1
    return HR, HC


def lead_boot(HR, HC, idx_run, idx_cell):
    n = HR.shape[2]
    br, bc = [], []
    Wc = np.stack([np.bincount(r, minlength=HC.shape[1]) for r in idx_cell]).astype(float)
    for d in range(HR.shape[0]):
        br.append(hist_median(sum(Strata.weights(idx_run[:, i], n) @ HR[d, i] for i in range(HR.shape[1]))))
        bc.append(hist_median(Wc @ HC[d]))
    return hist_median(HR.sum((1, 2))), np.array(br).T, np.array(bc).T


def ci(x, q):
    return [float(v) for v in np.nanpercentile(np.asarray(x, dtype=float), q)]


# ----------------------------------------------------------------------------- dev (plan section 8.3, A2 section 5)
def stage_dev():
    require("confirm_counts.json", "run_status.csv")
    require_gates("G2_HYDRUS")
    import sklearn
    log("dev start (EVAL reproduction, one SELECT run x 2 nodes, trial fits on TRAIN rows; no CONFIRM series is made)")
    man5 = json.load(open(M145_MAN, encoding="utf-8"))
    sha = check_hashes()
    bad = [k for k, v in sha.items() if not v["match"]]
    models = Models6(new=False)
    sel5 = json.load(open(os.path.join(M145, "m14_5_selected.json"), encoding="utf-8"))["chosen"]
    ctx = M5.context()
    # ---- G1: EVAL reproduction of m14_5 (A1, WSR; LR, GRU, HGB60R as a check of the amendment A1 path)
    spec = {M5.det_name(m, sel5[m]["main"]["i"]): (m, float(TAU[sel5[m]["main"]["i"]]), 0) for m in FROZEN}
    d_hgb = M5.det_name("HGB", sel5["HGB"]["main"]["i"])
    runs = M5.eval_runs("EVAL")
    sc = Scorer6([WSR, *spec])
    run_pass("EVAL", runs, M5.obs_m142(runs["name"]), ctx, models, list(FROZEN), make_alarms(spec, {d_hgb}), sc, ["HGB"])
    cm = M3.cell_metrics(sc.acc)
    ref = pd.read_csv(os.path.join(M145, "m14_5_cell_metrics.csv"))
    ref = ref[ref["split"] == "EVAL"]
    ok_a, obs_a = M5A.compare_cm(cm, ref, [WSR, d_hgb])
    others = {d: M5A.compare_cm(cm, ref, [d])[0] for d in spec if d != d_hgb}
    st = Strata(sc, runs, "measured")
    pt = metrics(st.point())
    i, w = st.dets.index(d_hgb), st.dets.index(WSR)
    pooled = {d: float(pt["D"][st.dets.index(d)]) for d in (WSR, d_hgb)}
    p5a = pd.read_csv("results/m14_5a/m14_5a_pooled_detection.csv")
    p5a = p5a[(p5a["split"] == "EVAL") & (p5a["mode"] == "measured") & (p5a["column"] == "ALL")].set_index("detector")
    ok_p = all(abs(pooled[d] - p5a.loc[d, "detection_pooled"]) <= G1_TOL for d in pooled)
    dr, fa = cell_rates(st.boot_runs()[0])  # bootstrap code against m14_5_paired.csv (6 runs per stratum)
    got = ci(np.nanmedian(dr[..., i] - dr[..., w], 1), CI95) + ci(np.nanmedian(fa[..., i] - fa[..., w], 1), CI95)
    p5 = pd.read_csv(os.path.join(M145, "m14_5_paired.csv"))
    p5 = p5[(p5["comparison"] == "HGB-WSR") & (p5["tau_rule"] == "main") & (p5["mode"] == "measured")].iloc[0]
    want = [float(p5[k]) for k in ("ddet_ci_run_low", "ddet_ci_run_high", "dfa_ci_run_low", "dfa_ci_run_high")]
    ok_b = bool(np.allclose(got, want, atol=G1_TOL, rtol=0))
    tau_ok = float(TAU[sel5["HGB"]["main"]["i"]]) == TAU_A1
    ver = {"run": sklearn.__version__, "manifest": man5["libraries"]["scikit-learn"]}
    del dr, fa
    set_gate("G1_INPUTS_REPRODUCE", not bad and ok_a and ok_p and ok_b and tau_ok and ver["run"] == ver["manifest"], {
        "sha256": {"n": len(sha), "mismatch": bad}, "sklearn": ver, "tau_A1_equals_grid": tau_ok,
        "eval_cell_metrics_A1_WSR": obs_a, "eval_pooled": pooled, "eval_pooled_equals_m14_5a": ok_p,
        "run_bootstrap_equals_m14_5_paired": {"got": got, "want": want, "match": ok_b},
        "descriptive_models_equal_m14_5": others, "eval_H_median_over_cells": {
            d: float(pt["H"][st.dets.index(d)]) for d in st.dets}})
    # ---- G3: years and seeds
    rs = confirm_runs()
    seeds = confirm_seeds(rs)
    so = M3.check_seeds(seeds)
    allv = {s for v in seeds.values() for s in v}
    clash = sorted(allv & (set(range(140000, 142095)) | set(range(150000, 151255))))
    M3.check_params(seeds, ctx["sim"])
    yrs = {int(y) for y in rs["year"]}
    old = set(M5.TRAIN_YEARS) | set(M5.SELECT_YEARS) | set(M5.EVAL_YEARS)
    set_gate("G3_YEARS_SEEDS", not (yrs & old) and not clash, {"confirm_years": sorted(yrs), "overlap_years": sorted(
        yrs & old), "seeds": so, "overlap_m14_3_m14_5_seeds": clash, "constrain": "OK"})
    # ---- A2 code path on one SELECT run, 2 nodes
    sel_runs = M5.eval_runs("SELECT")
    t = sel_runs[sel_runs["name"] == DEV_RUN]
    o = M5.obs_m142([DEV_RUN])
    ii = (20, 27, 34)
    spec = {gname("HGB", h, j): ("HGB", float(TAU[j]), h) for h in HOLD_H for j in ii}
    full, comp = Scorer6([WSR, *spec]), Scorer6([WSR, *spec], keep_rows=False)

    class Both:
        def score(self, *a):
            full.score(*a)
            comp.score(*a)

    n_ep = {}
    al = make_alarms(spec)

    def alarms(s, r72b):
        a = al(s, r72b)
        for j in ii:
            assert np.array_equal(a[gname("HGB", 0, j)], M5.ai_alarm(s["p"]["HGB"], TAU[j], len(s["X"])))
        n_ep[str(s["k"])] = {d: len(M5.episodes(x)) for d, x in a.items()}
        return a

    run_pass("SELECT dev", t, o, ctx, models, ["HGB"], alarms, Both(), n_nodes=2)
    k = (DEV_RUN, "measured")
    ep = pd.DataFrame(full.rows, columns=M5.EP_COLS)
    e12 = {d: int((ep["detector"].eq(d) & (ep["lead_h"] >= 12)).sum()) for d in full.dets}
    lead = hist_median(lead_tables(ep, Strata(full, t, "measured"), "measured")[0].sum((1, 2)))
    dev = {"run": DEV_RUN, "n_nodes": 2, "compact_equals_full": bool(np.array_equal(full.A[k], comp.A[k])),
           "early12_from_rows_equal": all(int(full.A[k][:, full.di[d], F_E12].sum()) == v for d, v in e12.items()),
           "lead_median_equal": bool(np.allclose(lead, [ep.loc[ep["detector"].eq(d) & ep["detected"], "lead_h"].median()
                                                        for d in full.dets], equal_nan=True)),
           "on_bins_grow_with_h": bool(all(np.all(np.diff([full.on[k][full.di[gname("HGB", h, j)]] for h in HOLD_H])
                                                 >= 0) for j in ii)),
           "n_episode_nodes": int(full.A[k][:, 0, F_EP].sum()), "n_alarm_episodes": n_ep}
    log(f"dev A2 path: {jdump(dev)}")
    # ---- G4: names, causality (SELECT nodes here; 3 CONFIRM nodes at the start of confirm, after G5), trial fits
    tr = t.iloc[0].to_dict()
    caus = M5.causality_check([(tr, o[DEV_RUN], s) for s in M5.node_series(tr, o[DEV_RUN], ctx, 2, noiseless=False)], ctx)
    eps = pd.read_csv(os.path.join(M145, "m14_5_train_episodes.csv"))
    top = eps.groupby(["soil", "column", "site", "year"]).size().idxmax()
    tn = f"{top[2]}_{top[0]}_{top[1]}_ET0_{top[3]}"
    tab = pd.read_parquet(TRAIN_TABLE, columns=FEATURES + ["f24", "node_k"], filters=[("run", "==", tn)])
    tab = tab[tab["node_k"] < 2].reset_index(drop=True)
    Xd, y, wt = M5.duplicate(tab[FEATURES], tab["f24"].to_numpy())
    fits = {}
    for n in NEW:
        t0 = time.time()
        m = fit_new(n, NEW_SEEDS[n][0], Xd, y, wt)
        fits[n] = {"names_equal": model_names(m) == FEATURES, "fit_s": round(time.time() - t0, 2),
                   "rows": len(Xd), "p_max": float(m.predict_proba(Xd)[:, 1].max())}
    names = models.check_names()
    man_names = list(man5["models"]["HGB"]["features"]) == FEATURES and len(FEATURES) == 21
    set_gate("G4_NAMES_CAUSAL_DEV", all(names.values()) and man_names and caus["n_changed"] == 0
             and all(v["names_equal"] for v in fits.values()) and all(dev[x] for x in (
                 "compact_equals_full", "early12_from_rows_equal", "lead_median_equal", "on_bins_grow_with_h")),
             {"frozen_names_equal_manifest": names, "manifest_features_21": man_names, "causality_select_nodes": caus,
              "trial_fits_train_rows": {"run": tn, **fits}, "dev_select_run": dev})
    write_json("dev_result.json", {"dev": dev, "trial_fits": fits})
    log("dev done")


# ----------------------------------------------------------------------------- train_new (amendment A2 section 1)
def stage_train_new():
    require("dev_result.json")
    require_gates("G1_INPUTS_REPRODUCE", "G3_YEARS_SEEDS", "G4_NAMES_CAUSAL_DEV")
    if os.path.exists(path("model_manifest.json")):
        raise SystemExit("m14_6_model_manifest.json exists: new models are trained once")
    import joblib
    log("train_new start (m14_5 TRAIN table only)")
    man5 = json.load(open(M145_MAN, encoding="utf-8"))["training_table"]
    tsha = sha256(TRAIN_TABLE)
    if tsha != man5["sha256"]:
        raise SystemExit("train table SHA256 mismatch")
    meta = pd.read_parquet(TRAIN_TABLE, columns=["split", "year"])
    assert set(meta["split"]) == {"TRAIN"} and set(meta["year"]) <= set(M5.TRAIN_YEARS)
    n_rows = len(meta)
    del meta
    tab = pd.read_parquet(TRAIN_TABLE, columns=FEATURES + ["f24"])
    assert list(tab.columns[:21]) == FEATURES
    Xd, y, w = M5.duplicate(tab[FEATURES], tab["f24"].to_numpy())
    del tab
    log(f"TRAIN rows {n_rows}, with duplicated positives {len(Xd)}")
    mdir = os.path.join(OUT, "models")
    os.makedirs(mdir, exist_ok=True)
    man = {"training_table": {"path": TRAIN_TABLE, "sha256": tsha, "rows": n_rows, "predictor_columns": FEATURES,
                              "label": "f24 (soft) -> weights with m14_5 duplicate()"},
           "libraries": {p: metadata.version(p) for p in ("scikit-learn", "xgboost", "lightgbm", "numpy", "pandas",
                                                          "joblib")},
           "tau_selection": "SELECT, plan section 3 rule with h = 0 (amendment A2 section 2); set by the select stage",
           "models": {}}
    for n in NEW:
        files, t0 = [], time.time()
        for s in NEW_SEEDS[n]:
            m = fit_new(n, s, Xd, y, w)
            if model_names(m) != FEATURES:
                raise SystemExit(f"{n}: model feature names differ from the 21 names (invariant 7): stop")
            fp = os.path.join(mdir, f"{n}_s{s}.joblib")
            joblib.dump(m, fp)
            files.append({"path": f"models/{n}_s{s}.joblib", "sha256": sha256(fp), "seed": s})
            log(f"{n} seed {s} fitted ({time.time() - t0:.0f} s)")
        man["models"][n] = {"files": files, "features": FEATURES, "seeds": list(NEW_SEEDS[n]), "params": NEW_PARAMS[n],
                            "label": "f24", "train_rows": "all TRAIN", "feature_names_equal": True,
                            "score": "mean probability of the seeds", "fit_s": round(time.time() - t0, 1)}
    write_json("model_manifest.json", man)
    log("train_new done")


# ----------------------------------------------------------------------------- select (plan section 3, A2 section 2)
def pick(rows):
    """Highest E_12; ties -> larger tau, then smaller h. None if empty."""
    if rows.empty:
        return None
    top = rows[rows["E_12"] >= rows["E_12"].max() - TOL]
    r = top.sort_values(["tau", "h"], ascending=[False, True]).iloc[0]
    return {"tau_i": int(r["tau_i"]), "tau": float(r["tau"]), "h": int(r["h"]),
            **{k: float(r[k]) for k in ("E_12", "D", "FA", "H")}}


def choose_a3(new):
    """Highest SELECT E_12; a model less than 0.005 below the best counts as tied, the order is RF, XGB, LGBM."""
    ok = {n: v for n, v in new.items() if v}
    if not ok:
        return None
    best = max(v["E_12"] for v in ok.values())
    return next(n for n in NEW if n in ok and best - ok[n]["E_12"] < A3_TIE - TOL)


def stage_select():
    require("model_manifest.json")
    require_gates("G1_INPUTS_REPRODUCE", "G3_YEARS_SEEDS", "G4_NAMES_CAUSAL_DEV")
    if os.path.exists(path("selected.json")):
        raise SystemExit("m14_6_selected.json exists: select runs once")
    log("select start (SELECT, measured series)")
    models = Models6()
    names = models.check_names()
    if not all(names.values()):
        raise SystemExit(f"feature names differ: {names}")
    grid = {gname("HGB", h, i): ("HGB", float(TAU[i]), h) for h in HOLD_H for i in range(len(TAU))}
    grid |= {gname(m, 0, i): (m, float(TAU[i]), 0) for m in NEW for i in range(len(TAU))}
    runs = M5.eval_runs("SELECT")
    sc = Scorer6([WSR, *grid], keep_rows=False)
    run_pass("SELECT", runs, M5.obs_m142(runs["name"]), M5.context(), models, ["HGB", *NEW], make_alarms(grid), sc)
    st = Strata(sc, runs, "measured")
    tab = pd.DataFrame({"detector": st.dets, **metrics(st.point())})
    wsr = {k: (v if k == "detector" else float(v)) for k, v in tab.iloc[0].to_dict().items()}
    tab = tab.iloc[1:].reset_index(drop=True)
    part = tab["detector"].str.extract(r"^(\w+)_h(\d+)_t(\d+)$")
    tab["model"], tab["h"], tab["tau_i"] = part[0], part[1].astype(int), part[2].astype(int)
    tab["tau"] = TAU[tab["tau_i"]]
    fa_ref, h_ref = wsr["FA"], wsr["H"] + DH_SELECT
    tab["eligible"] = (tab["FA"] <= fa_ref + TOL) & (tab["H"] <= h_ref + TOL)
    tab["fa_ref"], tab["h_ref"] = fa_ref, h_ref
    write_csv(tab[tab["model"] == "HGB"], "select_grid.csv")
    write_csv(tab[tab["model"] != "HGB"], "select_grid_new.csv")
    # consistency with m14_5: FA_WSR and A1 on SELECT
    s5 = json.load(open(os.path.join(M145, "m14_5_selected.json"), encoding="utf-8"))
    g5 = pd.read_csv(os.path.join(M145, "m14_5_selection_grid.csv"))
    g5 = g5[g5["detector"] == M5.det_name("HGB", 27)].iloc[0]
    a1 = tab[tab["detector"] == gname("HGB", 0, 27)].iloc[0]
    cons = {"fa_wsr": [fa_ref, s5["fa_wsr_select"]], "a1_fa": [float(a1["FA"]), float(g5["false_per_30d_median"])]}
    if any(abs(a - b) > G1_TOL for a, b in cons.values()):
        raise SystemExit(f"SELECT does not reproduce m14_5: {cons}")
    el = tab[tab["eligible"]]
    a2 = pick(el[el["model"] == "HGB"])
    new = {m: pick(el[el["model"] == m]) for m in NEW}
    a3 = choose_a3(new)
    seq = log("writing m14_6_selected.json")
    with open(path("selected.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(jdump({"seq": seq, "wsr_select": wsr, "fa_ref": fa_ref, "h_ref": h_ref, "hold_grid_h": HOLD_H,
                       "tau_grid": TAU.tolist(), "A1": {"model": "HGB", "tau": TAU_A1, "h": 0,
                                                        "select": {k: float(a1[k]) for k in ("E_12", "D", "FA", "H")}},
                       "A2": a2 or "NO_CANDIDATE", "new": {m: v or "NO_CANDIDATE" for m, v in new.items()},
                       "A3": a3 or "NO_CANDIDATE", "n_cells_select": len(st.cells), "consistency_m14_5": cons,
                       "rule": "plan section 3 and amendment A2 section 2"}, indent=2) + "\n")
        f.flush()
        os.fsync(f.fileno())
    log(f"m14_6_selected.json written (seq {seq}): A2 {jdump(a2)}; new {jdump(new)}; A3 {a3}; WSR {jdump(wsr)}")
    man = read_json("model_manifest.json")
    for m, v in new.items():
        man["models"][m]["tau"] = v["tau"] if v else "NO_CANDIDATE"
    write_json("model_manifest.json", man)
    update_json("experiment_config.json", "yagi", YAGI)
    log("Yagi landslide dates written to m14_6_experiment_config.json (before confirm)")
    log("select done")


# ----------------------------------------------------------------------------- confirm (plan sections 4-6)
def detector_spec(sel):
    s5 = json.load(open(os.path.join(M145, "m14_5_selected.json"), encoding="utf-8"))["chosen"]
    spec = {"A1": ("HGB", TAU_A1, 0)}
    if sel["A2"] != "NO_CANDIDATE":
        spec["A2"] = ("HGB", sel["A2"]["tau"], sel["A2"]["h"])
    spec |= {m: (m, v["tau"], 0) for m, v in sel["new"].items() if v != "NO_CANDIDATE"}
    spec |= {m: (m, s5[m]["main"]["tau"], 0) for m in ("LR", "GRU", "HGB60R")}
    return spec


def branch_verdict(de, de_run, de_cell, dd_run, dfa, dh):
    """EARLY_BETTER / EARLY_WORSE / EARLY_NOT_BETTER (plan section 5); *_run, *_cell are CIs [low, high]."""
    cond = {"1_dE12": de >= DE_MIN - TOL and de_run[0] > 0 and de_cell[0] > 0, "2_dD_not_lower": dd_run[0] > DD_MIN,
            "3_dFA": dfa <= DFA_MAX + TOL, "4_dH": dh <= DH_MAX + TOL}
    v = ("EARLY_BETTER" if all(cond.values()) else
         "EARLY_WORSE" if de_run[1] < 0 and de_cell[1] < 0 else "EARLY_NOT_BETTER")
    return v, cond


def overall_verdict(branches):
    vs = [v for v in branches.values() if v != "NO_CANDIDATE"]
    if "EARLY_BETTER" in vs:
        return "AI_EARLIER_CONFIRMED"
    return "AI_EARLIER_WORSE" if vs and all(v == "EARLY_WORSE" for v in vs) else "AI_EARLIER_NOT_CONFIRMED"


def stage_confirm():
    require("selected.json", "confirm_counts.json", "experiment_config.json", "model_manifest.json")
    require_gates("G1_INPUTS_REPRODUCE", "G2_HYDRUS", "G3_YEARS_SEEDS", "G4_NAMES_CAUSAL_DEV")
    if os.path.exists(path("verdict.json")) or os.path.exists(path("episodes.csv")):
        raise SystemExit("confirm already ran: one official run only")
    if "yagi" not in read_json("experiment_config.json"):
        raise SystemExit("Yagi source missing in the experiment config")
    sel = read_json("selected.json")
    s_c = log("CONFIRM feature matrix build start")
    set_gate("G5_SELECTED_BEFORE_CONFIRM", sel["seq"] < s_c, {"selected_seq": sel["seq"], "confirm_matrix_seq": s_c})
    ctx, runs, obs = context6(), confirm_runs(), obs_confirm()
    rng = np.random.default_rng(BOOT_SEED)
    items = []
    for j in sorted(rng.choice(len(runs) * K_NODES, 3, replace=False)):
        t = runs.iloc[j // K_NODES].to_dict()
        s = [x for x in M5.node_series(t, obs[t["name"]], ctx, noiseless=False) if x["k"] == j % K_NODES][0]
        items.append((t, obs[t["name"]], s))
    caus = M5.causality_check(items, ctx)
    models = Models6()
    names = models.check_names()
    set_gate("G4_NAMES_CAUSAL_CONFIRM", caus["n_changed"] == 0 and all(names.values()),
             {"causality": caus, "nodes": [(t["name"], s["k"]) for t, _, s in items], "names_equal": names})
    spec = detector_spec(sel)
    branches = {"A1": "A1", "A2": "A2" if "A2" in spec else None, "A3": None if sel["A3"] == "NO_CANDIDATE" else sel["A3"]}
    nl = {d for d in branches.values() if d}
    yagi = {}

    def stash(t, nodes, cells, ts, ctx_):
        if (t["soil"], t["column"]) != MAIN_KEY[:2] or t["year"] != 2024:
            return
        mc = next(c for c in cells if c["key"] == MAIN_KEY)
        local = ts + pd.Timedelta(hours=7)  # value of the hour ending at this local time
        w = np.asarray((local > YAGI_WIN[0]) & (local <= YAGI_WIN[1]))
        wb = np.repeat(w, BPH)
        rain = np.repeat(M1.season_rain(ctx_["gpm"][t["site"]], 2024).to_numpy() / 24.0, 24)[:len(w)]
        yagi[f"{t['site']}_fs"], yagi[f"{t['site']}_rain"] = mc["fs"][w], rain[w]
        yagi[f"{t['site']}_local"] = local[w].to_numpy().astype("datetime64[s]").astype("int64")
        for d in (WSR, "A1", "A2"):
            if d in spec or d == WSR:
                yagi[f"{t['site']}_{d}"] = np.stack([s["alarms"][d][wb] for s in nodes if s["mode"] == "measured"])

    sc = Scorer6([WSR, *spec])
    run_pass("CONFIRM", runs, obs, ctx, models, sorted({v[0] for v in spec.values()}), make_alarms(spec, nl), sc,
             sorted({spec[d][0] for d in nl}), stash=stash)
    cm = M3.cell_metrics(sc.acc)
    ep = pd.DataFrame(sc.rows, columns=M5.EP_COLS)
    write_csv(cm, "cell_metrics.csv")
    write_csv(ep, "episodes.csv")
    np.savez_compressed(path("fig_stash_yagi.npz"), **yagi)
    log(f"cell_metrics {len(cm)} rows, episodes {len(ep)} rows written")
    tables(sc, cm, ep, runs, spec, branches, sel)
    log("confirm done")


def tables(sc, cm, ep, runs, spec, branches, sel):
    st = Strata(sc, runs, "measured")
    w = st.dets.index(WSR)
    S = st.point()
    pt = metrics(S)
    Br, idx_r = st.boot_runs()
    br = metrics(Br)
    dr_run, fa_run = cell_rates(Br)
    del Br
    Bc, idx_c = st.boot_cells()
    bc = metrics(Bc)
    del Bc
    HR, HC = lead_tables(ep, st, "measured")
    pt["lead_median_h"], br["lead_median_h"], bc["lead_median_h"] = lead_boot(HR, HC, idx_r, idx_c)
    info = {d: {"model": "WSR", "tau": None, "h_hold": None} if d == WSR else
            dict(zip(("model", "tau", "h_hold"), spec[d])) for d in st.dets}
    # ---- main table: branches, 98.33 % CIs of delta = AI - WSR
    rows = []
    for label, d in {"WSR": WSR, **{b: d for b, d in branches.items() if d}}.items():
        i = st.dets.index(d)
        e = ep[(ep["mode"] == "measured") & (ep["detector"] == d) & ep["detected"]]["lead_h"]
        r = {"branch": label, "detector": d, **info[d], "n_episode_nodes": int(S[:, i, F_EP].sum()),
             "n_detected": int(S[:, i, F_DET].sum()), "n_early12": int(S[:, i, F_E12].sum()),
             "lead_p10_h": float(e.quantile(0.1)), "lead_p90_h": float(e.quantile(0.9)),
             **{m: float(pt[m][i]) for m in METRICS}}
        if d != WSR:
            for m in METRICS:
                r[f"d_{m}"] = float(pt[m][i] - pt[m][w])
                for nm, b in (("run", br), ("cell", bc)):
                    r[f"d_{m}_ci_{nm}_low"], r[f"d_{m}_ci_{nm}_high"] = ci(b[m][:, i] - b[m][:, w], CI_BRANCH)
        rows.append(r)
    write_csv(pd.DataFrame(rows), "main_table.csv")
    # ---- Q14_6a
    qa = {}
    for b, d in branches.items():
        if d is None:
            qa[b] = {"verdict": "NO_CANDIDATE"}
            continue
        r = next(x for x in rows if x["branch"] == b)

        def ci_of(m, nm):
            return [r[f"d_{m}_ci_{nm}_low"], r[f"d_{m}_ci_{nm}_high"]]

        v, cond = branch_verdict(r["d_E_12"], ci_of("E_12", "run"), ci_of("E_12", "cell"), ci_of("D", "run"),
                                 r["d_FA"], r["d_H"])
        qa[b] = {"verdict": v, "detector": d, **info[d], "conditions": cond, "dE12": r["d_E_12"],
                 "dE12_ci_run": ci_of("E_12", "run"), "dE12_ci_cell": ci_of("E_12", "cell"), "dD": r["d_D"],
                 "dD_ci_run": ci_of("D", "run"), "dFA": r["d_FA"], "dH": r["d_H"]}
    q6a = overall_verdict({b: v["verdict"] for b, v in qa.items()})
    # ---- Q14_6b: rule of Q14_5a for A1
    i = st.dets.index("A1")
    dd, df = (M4.paired(cm, "CONFIRM", "A1", WSR, "measured", "measured", f) for f in ("detection_rate",
                                                                                        "false_per_30d"))
    dr_ci = ci(np.nanmedian(dr_run[..., i] - dr_run[..., w], 1), CI95)
    df_ci = ci(np.nanmedian(fa_run[..., i] - fa_run[..., w], 1), CI95)
    rep = (dd["median"] >= M5.DDET_MIN - TOL and dd["ci95"][0] > 0 and dr_ci[0] > 0
           and df["median"] <= M5.DFA_MAX + TOL)
    rev = dd["ci95"][1] < 0 and dr_ci[1] < 0
    q6b = {"verdict": "REPLICATED" if rep else "REVERSED" if rev else "NOT_REPLICATED", "ddet_median": dd["median"],
           "ddet_ci95_cell": dd["ci95"], "ddet_ci95_run": dr_ci, "dfa_median": df["median"], "dfa_ci95_cell": df["ci95"],
           "dfa_ci95_run": df_ci, "n_cells": dd["n_cells"], "D_pooled": {"A1": float(pt["D"][i]),
                                                                       "WSR": float(pt["D"][w])},
           "detection_median": {d: float(M3.scored(cm, "CONFIRM", "measured", d)["detection_rate"].median())
                                for d in ("A1", WSR)}}
    # ---- model comparison (amendment A1, descriptive, 95 %)
    rows = []
    for j, d in enumerate(st.dets):
        for m in METRICS:
            for nm, b in (("run", br), ("cell", bc)):
                lo, hi = ci(b[m][:, j], CI95)
                dlo, dhi = ci(b[m][:, j] - b[m][:, w], CI95)
                rows.append({"detector": d, **info[d], "metric": m, "bootstrap": nm, "value": float(pt[m][j]),
                             "ci95_low": lo, "ci95_high": hi, "delta_vs_WSR": float(pt[m][j] - pt[m][w]),
                             "delta_ci95_low": dlo, "delta_ci95_high": dhi})
    write_csv(pd.DataFrame(rows), "model_compare.csv")
    # ---- descriptive: noiseless, by site, column, IMERG period
    desc = []

    def add(group, mode, keep=None, col=None):
        rr = runs if col is None else runs[runs["column"] == col]
        s_ = Strata(sc, rr, mode, keep)
        if not s_.cells:
            return
        P_ = s_.point()
        m_ = metrics(P_)
        used = {r["name"] for r in rr.to_dict("records") if keep is None or keep(r)}
        for j, d in enumerate(s_.dets):
            if P_[:, j, F_EP].sum() == 0:  # detector not run on this series
                continue
            e = ep[(ep["mode"] == mode) & (ep["detector"] == d) & ep["detected"] & ep["run"].isin(used)]["lead_h"]
            desc.append({"group": group, "mode": mode, "detector": d, "n_cells": len(s_.cells),
                         "n_episode_nodes": int(P_[:, j, F_EP].sum()), **{k: float(v[j]) for k, v in m_.items()},
                         **{f"lead_{n}_h": float(e.quantile(q)) for n, q in (("p10", .1), ("median", .5), ("p90", .9))}})

    add("ALL", "measured")
    add("ALL", "noiseless")
    for s in SITES:
        add(f"vị trí {s}", "measured", keep=lambda r, s=s: r["site"] == s)
    for c in DOMAIN:
        add(f"cột {c}", "measured", col=c)
    for p, ys in PERIODS.items():
        add(f"thời kỳ {p}", "measured", keep=lambda r, ys=ys: r["year"] in ys)
    write_csv(pd.DataFrame(desc), "descriptive.csv")
    write_json("verdict.json", {
        "Q14_6a": {"verdict": q6a, "branches": qa, "better_branches": [b for b, v in qa.items()
                                                                      if v["verdict"] == "EARLY_BETTER"],
                   "ci_percentiles": CI_BRANCH, "bounds": {"dE12_min": DE_MIN, "dD_min": DD_MIN, "dFA_max": DFA_MAX,
                                                           "dH_max": DH_MAX}},
        "Q14_6b": q6b, "A3_is": branches["A3"], "selected": {k: sel[k] for k in ("A1", "A2", "A3", "new")},
        "n_cells_scored": len(st.cells), "counts": read_json("confirm_counts.json"),
        "statement": STATEMENT + " Prototype thử nghiệm, không tuyên bố vận hành."})
    log(f"Q14_6a {q6a} {jdump({b: v['verdict'] for b, v in qa.items()})}; Q14_6b {q6b['verdict']}")


# ----------------------------------------------------------------------------- figures
COLORS = {"WSR": "#4a3aa7", "A1": "#e34948", "A2": "#eb6834", "A3": "#1baf7a"}
MODEL_COLORS = {"WSR": "#000000", "HGB (A1)": "#e34948", "RF": "#1baf7a", "XGB": "#2a78d6", "LGBM": "#eda100",
                "LR": "#4a3aa7", "GRU": "#e87ba4", "HGB60R": "#008300"}


def figures(v):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    ep = pd.read_csv(path("episodes.csv"))
    ep = ep[ep["mode"] == "measured"]
    note = "Truth = FS < 1 of the model, not a real landslide. SIMULATED_SENSOR; rain GPM IMERG V07."
    tot = int((ep["detector"] == WSR).sum())
    have = set(ep["detector"])

    def curves(ax, items, colors):
        x = np.arange(0, 72.1, 1)
        for k, d in items.items():
            ld = ep.loc[(ep["detector"] == d) & ep["detected"], "lead_h"].to_numpy()
            ax.plot(x, [(ld >= L - TOL).sum() / tot for L in x], lw=2, label=k, color=colors[k])
        ax.axvline(12, color="0.5", ls=":", lw=1)
        ax.set_xlabel("required lead L (h)")
        ax.set_ylabel("E_L: share of episode x node detected with lead >= L")
        ax.set_xlim(0, 72)
        ax.set_ylim(0, None)
        ax.grid(alpha=0.25)
        ax.legend(frameon=False)

    def save(fig, name):
        fig.text(0.5, 0.004, note, ha="center", fontsize=7)
        fig.tight_layout(rect=(0, 0.02, 1, 1))
        for ext in ("png", "pdf"):
            fig.savefig(path(f"{name}.{ext}"), dpi=130)
        plt.close(fig)

    lab = {k: d for k, d in {"WSR": WSR, "A1": "A1", "A2": "A2", "A3": v["A3_is"]}.items() if d in have}
    names = {k: (f"A3 ({d})" if k == "A3" else k) for k, d in lab.items()}
    fig, ax = plt.subplots(figsize=(8, 4.8))
    curves(ax, {names[k]: d for k, d in lab.items()}, {names[k]: COLORS[k] for k in lab})
    ax.set_title("CONFIRM, measured series: early detection by required lead (dotted: L = 12 h)", fontsize=10)
    save(fig, "fig_lead")
    fig, ax = plt.subplots(figsize=(8, 4.8))
    curves(ax, {k: d for k, d in {"WSR": WSR, "HGB (A1)": "A1", **{m: m for m in (*NEW, *FROZEN[1:])}}.items()
                if d in have}, MODEL_COLORS)
    ax.set_title("CONFIRM, measured series: every model (descriptive, not a test)", fontsize=10)
    save(fig, "fig_lead_models")
    z = np.load(path("fig_stash_yagi.npz"))
    sites = [s for s in SITES if f"{s}_fs" in z.files]
    if not sites:
        return
    fig, axes = plt.subplots(3 * len(sites), 1, figsize=(10, 5 * len(sites)), sharex=True, squeeze=False,
                             height_ratios=[1, 1, 1.4] * len(sites))
    cfg = read_json("experiment_config.json")["yagi"]
    for n, s in enumerate(sites):
        tt = z[f"{s}_local"].astype("datetime64[s]")
        tb = tt[0] - np.timedelta64(3600, "s") + np.arange(1, len(tt) * BPH + 1) * np.timedelta64(600, "s")
        a0, a1, a2 = axes[3 * n:3 * n + 3, 0]
        a0.bar(tt, z[f"{s}_rain"], width=-1 / 24, align="edge", color="#2a78d6")
        a0.set_ylabel("rain (mm/h)")
        a0.set_title(f"{s}: main m14_2 configuration (B2'(150), Rosetta Ks x 1, z 150 cm, c' 5, phi' 30, beta p50)",
                     fontsize=9)
        a1.plot(tt, z[f"{s}_fs"], color="k", lw=1.4)
        a1.axhline(1, color="0.4", ls=":", lw=1)
        a1.set_ylabel("FS")
        y, ticks = 0.0, []
        for d, k in ((WSR, "WSR"), ("A1", "A1"), ("A2", "A2")):
            if f"{s}_{d}" not in z.files:
                continue
            ticks.append((y - 1.6, k))
            for row in z[f"{s}_{d}"]:
                a2.fill_between(tb, y, y + 0.8, where=row, color=COLORS[k], lw=0, step="pre")
                y -= 1
            y -= 0.6
        a2.set_yticks([t for t, _ in ticks], [k for _, k in ticks])
        a2.set_ylim(y + 0.6, 1)
        a2.set_ylabel("alarm on, 5 nodes")
        for ax in (a0, a1, a2):
            ax.axvline(np.datetime64(cfg["point"]["local_time"].replace(" ", "T")), color="#d03b3b", lw=1.2)
            d0, d1 = cfg["interval"]["local_dates"]
            ax.axvspan(np.datetime64(d0 + "T19:00"), np.datetime64(d1 + "T06:00"), color="0.5", alpha=0.15, lw=0)
            ax.set_xlim(np.datetime64(YAGI_WIN[0]), np.datetime64(YAGI_WIN[1]))
            if tt[-1] < np.datetime64(YAGI_WIN[1]):  # amendment A3: series cut at the saturation hour
                ax.axvline(tt[-1], color="0.3", ls="--", lw=1)
                if ax is a1:
                    ax.annotate("series ends: soil layer saturated", (tt[-1], 0.9), xytext=(4, 0), fontsize=8,
                                xycoords=("data", "axes fraction"), textcoords="offset points", va="top")
    axes[-1, 0].xaxis.set_major_locator(mdates.DayLocator())
    axes[-1, 0].xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    axes[-1, 0].set_xlabel("local time, September 2024. Red line: reported landslide, Tan Phuong, Luc Yen, 9/9 15:30; "
                           "grey: rain period of the slides reported in Tram Tau / Mu Cang Chai", fontsize=8)
    save(fig, "fig_yagi")


# ----------------------------------------------------------------------------- report tables
def vn(x, nd=2, sign=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "n/a"
    return f"{x:{'+' if sign else ''}.{nd}f}".replace(".", ",")


def md_table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |",
                      *("| " + " | ".join(str(c) for c in r) + " |" for r in rows)])


def label6(d, a3):
    n = {WSR: "WSR κ = 1, r = 80", "A1": "A1 (HGB m14_5)", "A2": "A2 (HGB + giữ báo động)", "HGB60R": "HGB-60R"}.get(d, d)
    return f"A3 ({d})" if d == a3 else n


def report_tables(v):
    main = pd.read_csv(path("main_table.csv")).to_dict("records")
    mc = pd.read_csv(path("model_compare.csv"))
    desc = pd.read_csv(path("descriptive.csv"))
    a3 = v["A3_is"]

    def span(lo, hi, nd=2, sign=True):
        return f"{vn(lo, nd, sign)} … {vn(hi, nd, sign)}"

    out = {"main": md_table(
        ["Bộ báo", "τ; h", "E_12", "D", "FA / 30 ngày", "H / 30 ngày", "Lead trung vị (p10–p90), h"],
        [[label6(r["detector"], a3), "n/a" if pd.isna(r["tau"]) else f"{vn(r['tau'], 4)}; {int(r['h_hold'])}",
          f"{vn(r['E_12'], 3)} ({r['n_early12']} / {r['n_episode_nodes']})", f"{vn(r['D'], 3)} ({r['n_detected']})",
          vn(r["FA"]), vn(r["H"], 1), f"{vn(r['lead_median_h'], 1)} ({vn(r['lead_p10_h'], 1)}–{vn(r['lead_p90_h'], 1)})"]
         for r in main])}
    out["delta"] = md_table(["Nhánh", "Δ", "Điểm", "KTC 98,33 % theo lần chạy", "KTC 98,33 % theo ô"], [
        [r["branch"], n, vn(r[f"d_{m}"], nd, True),
         *(span(r[f"d_{m}_ci_{b}_low"], r[f"d_{m}_ci_{b}_high"], nd) for b in ("run", "cell"))]
        for r in main if r["branch"] != "WSR"
        for m, n, nd in (("E_12", "ΔE_12", 3), ("D", "ΔD", 3), ("FA", "ΔFA", 2), ("H", "ΔH", 2),
                         ("lead_median_h", "Δlead trung vị (h)", 1))])
    out["conditions"] = md_table(["Nhánh", "1: ΔE_12", "2: ΔD", "3: ΔFA", "4: ΔH", "Verdict nhánh"], [
        [b, *(("đạt" if x else "không") for x in r.get("conditions", {}).values()), *([""] * (0 if "conditions" in r else 4)),
         f"`{r['verdict']}`"] for b, r in v["Q14_6a"]["branches"].items()])
    b = v["Q14_6b"]
    out["q6b"] = md_table(["A1 − WSR, so cặp theo ô", "Trung vị", "KTC 95 % theo ô", "KTC 95 % theo lần chạy"], [
        ["Δ phát hiện", vn(b["ddet_median"], 3, True), span(*b["ddet_ci95_cell"], 3), span(*b["ddet_ci95_run"], 3)],
        ["Δ báo sai / 30 ngày", vn(b["dfa_median"], 2, True), span(*b["dfa_ci95_cell"]), span(*b["dfa_ci95_run"])]])
    out["q6b_pooled"] = (f"D gộp: A1 {vn(b['D_pooled']['A1'], 3)}, WSR {vn(b['D_pooled']['WSR'], 3)}. Trung vị phát hiện "
                         f"qua ô: A1 {vn(b['detection_median']['A1'])}, WSR {vn(b['detection_median'][WSR])}. "
                         f"Số ô được chấm: {b['n_cells']}.")
    rows = []
    for d, g in mc[mc["bootstrap"] == "run"].groupby("detector", sort=False):
        g = g.set_index("metric")
        rows.append([label6(d, a3), *(f"{vn(g.loc[m, 'value'], nd)} ({vn(g.loc[m, 'ci95_low'], nd)}–"
                                      f"{vn(g.loc[m, 'ci95_high'], nd)})"
                                      for m, nd in (("E_6", 2), ("E_12", 2), ("E_24", 2), ("D", 2), ("FA", 2), ("H", 1),
                                                    ("lead_median_h", 1)))])
    out["models"] = md_table(["Bộ báo", "E_6", "E_12", "E_24", "D", "FA", "H", "Lead (h)"], rows)
    show = [d for d in (WSR, "A1", "A2", a3) if d]
    out["descriptive"] = md_table(
        ["Nhóm", "Bộ báo", "Ô", "Đợt × nút", "E_6", "E_12", "E_24", "D", "FA", "H", "Lead trung vị (p10–p90), h"],
        [[f"{r['group']}, {'đo' if r['mode'] == 'measured' else 'không nhiễu'}", label6(r["detector"], a3), r["n_cells"],
          r["n_episode_nodes"], *(vn(r[k]) for k in ("E_6", "E_12", "E_24", "D", "FA")), vn(r["H"], 1),
          f"{vn(r['lead_median_h'], 1)} ({vn(r['lead_p10_h'], 1)}–{vn(r['lead_p90_h'], 1)})"]
         for r in desc[desc["detector"].isin(show)].to_dict("records")])
    return out


def stage_report():
    require("verdict.json", "gate_result.json", "main_table.csv", "model_compare.csv", "descriptive.csv")
    log("report start")
    rc, msg = M2.run_pytest("tests/temporal")
    d = read_json("gate_result.json")
    d["gates"]["G6_PYTEST"] = {"gate_id": "G6_PYTEST", "status": "PASS" if rc == 0 else "FAIL",
                               "observed": {"returncode": rc, "summary": msg}}
    v = read_json("verdict.json")
    d["overall_status"] = "PASS" if all(g["status"] == "PASS" for g in d["gates"].values()) else "FAIL"
    d["plan_commit"] = git("log", "-1", "--format=%h", "--", PLAN)
    d["deviations_commit"] = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    d["verdict"] = {q: v[q]["verdict"] for q in ("Q14_6a", "Q14_6b")}
    write_json("gate_result.json", d)
    log(f"G6_PYTEST {d['gates']['G6_PYTEST']['status']}: {msg}")
    write_json("environment.json", {
        "python": sys.version, "platform": platform.platform(),
        "packages": {p: metadata.version(p) for p in ("numpy", "pandas", "scikit-learn", "xgboost", "lightgbm", "torch",
                                                      "phydrus", "pyarrow", "matplotlib", "joblib")},
        "git_head": git("rev-parse", "HEAD"), "hydrus_exe_sha256": sha256(M1.DEFAULT_EXE)})
    figures(v)
    t = report_tables(v)
    write_text(path("report_tables.md"), "\n\n".join(f"## {k}\n\n{x}" for k, x in t.items()) + "\n")
    log(f"report done: overall {d['overall_status']}; {jdump({k: g['status'] for k, g in d['gates'].items()})}")


def stage_mirror():
    require("report.md", "gate_result.json")
    dst = "artifacts/results/m14_6"
    os.makedirs(dst, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in files if f.endswith(".parquet") or os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]
    for f in files:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    models = [f"models/{m}" for m in sorted(os.listdir(os.path.join(OUT, "models")))]
    write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "hash_only": big + models,
         "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(os.path.join(OUT, f))}
                   for f in files + models}}, indent=2) + "\n")
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(path("report.md"), os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files) - len(big)} files to {dst}; hash only {big} and {len(models)} models")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["extend", "g2_a3", "count", "dev", "train_new", "select", "confirm", "report", "mirror"])
    ap.add_argument("--exe", default=os.environ.get("HYDRUS_EXE", M1.DEFAULT_EXE))
    a = ap.parse_args()
    set_out(OUT)
    if a.stage == "extend":
        stage_extend(a.exe)
    else:
        {"g2_a3": stage_g2_a3, "count": stage_count, "dev": stage_dev, "train_new": stage_train_new, "select": stage_select,
         "confirm": stage_confirm, "report": stage_report, "mirror": stage_mirror}[a.stage]()
