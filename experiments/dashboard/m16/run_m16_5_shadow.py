"""m16_5: the m14_5 HGB run in shadow mode next to WSR on the test dashboard (artifacts/decisions/m16_5_plan.md).

Deviations: artifacts/decisions/m16_5_deviations.md. HGB never enters the display level: it is not passed to fuse(),
node_temporal_states or any column of the m16_1 pack. WSR stays the main rule.
Imported, not copied: run_m14_5_ai_fs.py (Models, eval_runs, obs_m142, node_series, run_truth, run_rain,
node_features, ai_alarm, Scorer, context, constants) and src/temporal/warning/detectors.py (episodes). Nothing is
written to results/m14_5/ (this script never calls the m14_5 log or writers; it only reads that folder).
Scope (plan section 1): HGB main model (mean of 5 seeds), tau i = 27 read from m14_5_selected.json, node
HYD_TT_2017_k0 of TT_2017 = node k = 0 of the SELECT run TT_ROSETTA3_Ks1_B2p_150_ET0_2017 (seed 140490).
Provenance: node series SIMULATED_SENSOR; GPM rain HISTORICAL_REMOTE_SENSING; p is MODEL_OUTPUT (not a measurement,
not a new invariant-4 label). The truth is FS < 1 of a model, not a real landslide. Experimental prototype.

Stages (run from the repo root; order D4; every log line has an increasing sequence number, never time.time()):
    python experiments/dashboard/m16/run_m16_5_shadow.py build --dev --out D:/m16_5_dev   # 7 days around t_FS
    python experiments/dashboard/m16/run_m16_5_shadow.py build          # results/m16_5/: pack, G1-G3
    python experiments/dashboard/m16/run_m16_5_shadow.py mirror-data    # pack files + m16_5_mirror_manifest.json
    python experiments/dashboard/m16/run_m16_5_shadow.py gate           # LEWS_DB_URL set: G4, G5, G6 (local), G7
    python experiments/dashboard/m16/run_m16_5_shadow.py docker --ref <hash>   # G6 Docker part, D6 reload
    python experiments/dashboard/m16/run_m16_5_shadow.py screens        # results/m16_5/screens/ (switch on)
    python experiments/dashboard/m16/run_m16_5_shadow.py mirror         # after the report
"""
import argparse
import csv
import importlib.util
import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))

from src.temporal.warning.detectors import episodes  # noqa: E402


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = load_module("run_m14_5_ai_fs", "experiments/temporal/m14/run_m14_5_ai_fs.py")  # A.OUT stays results/m14_5

OUT = "results/m16_5"
P = "m16_5_"
MIRROR = "artifacts/results/m16_5"
PLAN = "artifacts/decisions/m16_5_plan.md"
DEV = "artifacts/decisions/m16_5_deviations.md"
M145 = "results/m14_5"
M145_MANIFEST = "artifacts/results/m14_5/m14_5_mirror_manifest.json"
SCEN, NODE, QC0, RULE = "TT_2017", "HYD_TT_2017_k0", "PLACEHOLDER_UNCALIBRATED", "wsr"
RUN, SEED, K = "TT_ROSETTA3_Ks1_B2p_150_ET0_2017", 140490, 0
MODEL, TAU_I = "HGB", 27
DET = A.det_name(MODEL, TAU_I)  # HGB_t27
MODEL_ID = "m14_5_HGB_t27"
BPH, LOOK = A.BPH, 72 * A.BPH  # m16_1 window [t_FS - 72 h, t_FS] = bins [b - 432, b]
G3_TOL = 1e-9
DEV_HALF = pd.Timedelta(days=3.5)
LIMIT_S = 5.0
DATA_FILES = ("model_score.parquet", "model_episodes.csv", "milestones.csv", "season_summary.csv", "model_card.json")
PROV = {"output_type": "MODEL_OUTPUT", "input_provenance": "SIMULATED_SENSOR", "role": "SHADOW"}
CONCLUSION = ("Trên các năm dùng để chọn ngưỡng và khi so ở cùng thời gian báo bật, HGB không tốt hơn WSR, và không "
              "chuyển được sang loại đất chưa thấy; vì vậy WSR là luật chính, HGB chỉ chạy song song.")  # plan 5
DESCRIPTIVE = ("mô tả trên một nút, một mùa; τ được chọn trên các năm có 2017, nên đây không phải phép thử ngoài mẫu")
PACKAGES = ("numpy", "pandas", "pyarrow", "scikit-learn", "joblib", "torch", "streamlit", "plotly", "playwright",
            "pytest", "SQLAlchemy", "psycopg")
G6_ROOT = "D:/lews_g6"
SEQ = {"n": 0}
LOG = []


# ----------------------------------------------------------------------------- small helpers
def log(msg):
    SEQ["n"] += 1
    line = f"#{SEQ['n']:05d} {datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    with open(os.path.join(OUT, P + "run_log.txt"), "a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")
    print(line, flush=True)
    return SEQ["n"]


def start_log():
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, P + "run_log.txt")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            SEQ["n"] = max([int(x[1:6]) for x in f if x.startswith("#")], default=0)


def git(*args, cwd=None):
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd).stdout.strip()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_json(name, obj):
    write_text(os.path.join(OUT, P + name), json.dumps(obj, indent=2, ensure_ascii=False, default=str) + "\n")


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_csv_rows(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def sha256(path):
    return A.sha256(path)


def free_ram_mb():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"], capture_output=True, text=True)
    try:
        return int(int(r.stdout.strip()) / 1024)
    except ValueError:
        return None


def gate_path():
    return os.path.join(OUT, P + "gate_result.json")


def label(gates) -> str:
    """D8, from the gate statuses only."""
    st = {g["gate_id"].split("_")[0]: g for g in gates}
    need = [f"G{i}" for i in range(1, 8)]
    if any(k not in st or st[k]["status"] not in ("PASS", "FAIL") for k in need):
        return "PENDING"
    if all(st[k]["status"] == "PASS" for k in need):
        return "M16_5_PASS"
    parts = st["G5"]["observed"].get("parts", {})
    if all(st[k]["status"] == "PASS" for k in need if k != "G5") and parts.get("tests") and not parts.get("time"):
        return "M16_5_PERF_FAIL"
    return "M16_5_FAIL"


def save_gates(new, stage):
    g = read_json(gate_path()) if os.path.exists(gate_path()) else {"task": "m16_5", "gates": []}
    ids = {x["gate_id"] for x in new}
    g["gates"] = sorted([x for x in g["gates"] if x["gate_id"] not in ids] + new, key=lambda x: x["gate_id"])
    g["label"] = label(g["gates"])
    g.setdefault("stages", []).append({"stage": stage, "seq": SEQ["n"], "git_head": git("rev-parse", "HEAD")})
    g["plan_commit"] = git("log", "-1", "--format=%h", "--", PLAN)
    g["deviations_commit"] = git("log", "-1", "--format=%h", "--", DEV)
    write_json("gate_result.json", g)
    for x in new:
        log(f"{x['gate_id']} {x['status']}")
    log(f"label {g['label']}")
    return g


def plan_limits():
    """The bullets of plan section 6, verbatim."""
    lines = open(PLAN, encoding="utf-8").read().splitlines()
    k = next(i for i, x in enumerate(lines) if x.startswith("## 6."))
    out = []
    for x in lines[k + 1:]:
        if x.startswith("## "):
            break
        if x.startswith("- "):
            out.append(x[2:])
    return out


# ----------------------------------------------------------------------------- G1
def g1_inputs(models):
    rows = []
    man = read_json(M145_MANIFEST)["files"]
    for f, v in man.items():
        p = os.path.join(M145, f)
        got = sha256(p) if os.path.exists(p) else None
        rows.append({"file": f"m14_5/{f}", "expected": v["sha256"], "got": got, "match": got == v["sha256"]})
    mm = models.man["models"][MODEL]
    for f in mm["files"]:
        got = sha256(os.path.join(M145, f["path"]))
        rows.append({"file": f"m14_5/{f['path']}", "expected": f["sha256"], "got": got, "match": got == f["sha256"]})
    from src.dashboard import data
    for f, v in read_json(data.MANIFEST)["files"].items():
        got = sha256(data.MIRROR / f)
        rows.append({"file": f"m16_1/{f}", "expected": v["sha256"], "got": got, "match": got == v["sha256"]})
    names = [list(m.feature_names_in_) for m in models.m[MODEL]]
    feat_ok = len(names) == 5 and all(n == mm["features"] for n in names) and len(mm["features"]) == 21
    feat_ok = feat_ok and mm["features"] == A.FEATURES == models.man["training_table"]["predictor_columns"]
    ok = all(r["match"] for r in rows) and feat_ok
    return {"gate_id": "G1_INPUTS", "status": "PASS" if ok else "FAIL",
            "observed": {"n_files": len(rows), "n_match": sum(r["match"] for r in rows),
                         "mismatch": [r for r in rows if not r["match"]],
                         "feature_names_in_equal_manifest": feat_ok, "n_models": len(names),
                         "n_features": len(mm["features"])}}


# ----------------------------------------------------------------------------- rebuild of the node (G2, G3)
def rebuild():
    ctx = A.context()
    runs = A.eval_runs("SELECT")
    t = runs[runs["name"] == RUN].iloc[0].to_dict()
    o = A.obs_m142([RUN])[RUN]
    s = A.node_series(t, o, ctx, n_nodes=1, noiseless=False)[0]
    cells, local, mask = A.run_truth(t, o, ctx)
    ts = A.M2.season_axis(t["year"], len(o))[0]
    rain_h, r72 = A.run_rain(t, len(o), ctx)
    F, G = A.node_features(s["X"], rain_h, r72)
    return {"t": t, "s": s, "cells": cells, "local": local, "mask": mask, "ts": ts, "F": F, "G": G, "n_h": len(o)}


def pack_node():
    from src.dashboard import data
    from src.dashboard.repository import ParquetRepository
    ns = data.node_series(ParquetRepository().timeline(SCEN, QC0, RULE, NODE))
    ms = data.milestones()
    tfs = ms[(ms["qc_thresholds"] == QC0) & (ms["milestone"] == "T_FS")].iloc[0]
    return ns, ms, int(tfs["bin"])


def g2_same_node(X, ns, ts, sl):
    V = ns[["value_20", "value_40", "value_60"]].to_numpy(float)[sl]
    Xs = np.asarray(X, float)[sl]
    same = (Xs == V) | (np.isnan(Xs) & np.isnan(V))
    want = (pd.DatetimeIndex(np.repeat(pd.DatetimeIndex(ts).to_numpy(), BPH)).tz_localize("UTC")
            - pd.to_timedelta(np.tile(np.arange(BPH - 1, -1, -1) * 10 + 10, len(ts)), unit="min"))
    grid_ok = bool((pd.DatetimeIndex(ns["timestamp"]) == want).all()) and len(ns) == len(X)
    ok = bool(same.all()) and grid_ok
    return {"gate_id": "G2_SAME_NODE", "status": "PASS" if ok else "FAIL",
            "observed": {"run": RUN, "node_k": K, "cells_compared": int(same.size), "cells_differ": int((~same).sum()),
                         "max_abs_diff": float(np.nanmax(np.abs(Xs - V), initial=0.0)),
                         "nan_pattern_equal": bool((np.isnan(Xs) == np.isnan(V)).all()),
                         "bins": [int(sl.start or 0), int(sl.stop or len(X))], "n_bins_pack": len(ns),
                         "bin_6k_plus_5_is_hour_k_minus_10_min": grid_ok}}


def season_counts(a):
    e = np.array(episodes(a), dtype=int).reshape(-1, 2)
    dur = (e[:, 1] - e[:, 0] + 1) / BPH if len(e) else np.array([])
    return e, dur


# ----------------------------------------------------------------------------- build
def build(dev):
    start_log()
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    dirty = git("status", "--porcelain", "--", "src", "tests", "db", "experiments/dashboard")
    log(f"m16_5 build start; dev {dev}; plan {plan_commit}; deviations {dev_commit}; uncommitted: "
        f"{'yes' if dirty else 'none'}; out {OUT}")
    sel = read_json(os.path.join(M145, "m14_5_selected.json"))
    main = sel["chosen"][MODEL]["main"]
    if main["i"] != TAU_I or main["tau"] != float(A.TAU[TAU_I]):
        raise SystemExit(f"m14_5_selected.json HGB main tau is {main}, plan section 1 fixes i = {TAU_I}")
    tau = float(main["tau"])
    s_sel = log(f"tau read from m14_5_selected.json: i {main['i']}, tau {tau!r}")
    models = A.Models()
    g1 = g1_inputs(models)
    s_g1 = log(f"G1 {g1['status']}: {g1['observed']['n_match']}/{g1['observed']['n_files']} SHA256, "
               f"feature names {g1['observed']['feature_names_in_equal_manifest']}")
    gates = [g1]
    if g1["status"] != "PASS":
        save_gates(gates, "build")
        raise SystemExit("G1 FAIL: stop (plan section 4)")

    r = rebuild()
    s = r["s"]
    if s["seed"] != SEED or s["k"] != K:
        raise SystemExit(f"node seed {s['seed']} k {s['k']}, expected {SEED} k {K}")
    X, n_h = s["X"], r["n_h"]
    ns, ms, b = pack_node()
    stash = np.load(os.path.join(M145, "m14_5_fig_stash_select.npz"))
    p_ref = stash["TT_2017_p_hgb"]
    if dev:
        t_b = ns["timestamp"].iloc[b]
        lo_b = int(np.searchsorted(ns["timestamp"], t_b - DEV_HALF))
        hi_b = int(np.searchsorted(ns["timestamp"], t_b + DEV_HALF, side="right"))
        lo_b, hi_b = lo_b - lo_b % BPH, hi_b - hi_b % BPH
        hours = np.arange(lo_b // BPH, hi_b // BPH)
    else:
        lo_b, hi_b, hours = 0, len(X), np.arange(n_h)
    sl = slice(lo_b, hi_b)
    g2 = g2_same_node(X, ns, r["ts"], sl)
    wsr_pack = ns["wsr_alarm"].to_numpy(bool)
    g2["observed"]["wsr_alarm_pack_equals_stash"] = bool(np.array_equal(wsr_pack, stash["TT_2017_wsr"]))
    s_g2 = log(f"G2 {g2['status']}: {g2['observed']}")
    gates.append(g2)
    if g2["status"] != "PASS":
        save_gates(gates, "build")
        raise SystemExit("G2 FAIL: stop (plan section 4)")

    s_pred = log(f"HGB predict start: {len(hours)} hours, 5 seeds")
    p_h = models.predict(r["F"].iloc[hours], [], names=[MODEL])[MODEL]
    p = np.full(n_h, np.nan)
    p[hours] = p_h
    d_p = np.abs(p_h - p_ref[hours])
    m = len(X)
    alarm = A.ai_alarm(p, tau, m) if not dev else None
    obs3 = {"n_hours": int(len(hours)), "p_max_abs_diff": float(d_p.max()), "tol": G3_TOL}
    if dev:  # alarm on the window from the stash probabilities and from the new ones (same hold, same tau)
        a_new = A.ai_alarm(np.where(np.isin(np.arange(n_h), hours), p, p_ref), tau, m)[sl]
        a_ref = A.ai_alarm(p_ref, tau, m)[sl]
        obs3["alarm_bins_compared"], obs3["alarm_bins_differ"] = int(a_new.size), int((a_new != a_ref).sum())
        ok3 = obs3["p_max_abs_diff"] <= G3_TOL and obs3["alarm_bins_differ"] == 0
    else:
        sc = A.Scorer(full=[DET])
        sc.score(r["t"], {"mode": "measured", "k": K, "seed": SEED}, {DET: alarm}, r["cells"], r["ts"], r["local"],
                 r["mask"])
        ep = pd.DataFrame(sc.ep_rows, columns=A.EP_COLS)
        ref = pd.read_csv(os.path.join(M145, "m14_5_select_main_episodes.csv"))
        ref = ref[(ref["detector"] == DET) & (ref["node_k"] == K) & (ref["run"] == RUN)]
        key = ["z_cm", "c_kpa", "phi_deg", "beta_q", "t_fs_utc"]
        for df in (ep, ref):
            df[key[:4]] = df[key[:4]].astype(float)
            df["t_fs_utc"] = df["t_fs_utc"].astype(str)
        mg = ref.merge(ep, on=key, suffixes=("_ref", "_new"), how="outer", indicator=True)
        both = mg["_merge"] == "both"
        det_eq = bool((mg.loc[both, "detected_ref"].astype(bool) == mg.loc[both, "detected_new"].astype(bool)).all())
        lr, ln = mg.loc[both, "lead_h_ref"].to_numpy(float), mg.loc[both, "lead_h_new"].to_numpy(float)
        lead_eq = bool(((np.abs(lr - ln) <= G3_TOL) | (np.isnan(lr) & np.isnan(ln))).all())
        obs3.update(episode_rows_ref=len(ref), episode_rows_new=len(ep), rows_matched=int(both.sum()),
                    detected_equal=det_eq, lead_h_equal=lead_eq, n_detected=int(ep["detected"].sum()))
        ok3 = (obs3["p_max_abs_diff"] <= G3_TOL and len(ref) == len(ep) == int(both.sum()) > 0 and det_eq and lead_eq)
    g3 = {"gate_id": "G3_SAME_P_AND_ALARM", "status": "PASS" if ok3 else "FAIL", "observed": obs3}
    s_g3 = log(f"G3 {g3['status']}: {obs3}")
    gates.append(g3)
    order = {"tau_read": s_sel, "g1": s_g1, "g2": s_g2, "predict": s_pred, "g3": s_g3}
    if g3["status"] != "PASS" or dev:
        g = save_gates(gates, "build-dev" if dev else "build")
        g["order"] = order
        write_json("gate_result.json", g)
        if g3["status"] != "PASS":
            raise SystemExit("G3 FAIL: stop (plan section 4)")
        log("dev done (G1-G3 on the window); no pack written")
        return

    # ---- pack files (plan section 2)
    p_bin = np.full(m, np.nan)
    p_bin[BPH * np.arange(n_h) + BPH - 1] = p
    score = pd.DataFrame({"scenario": SCEN, "node_id": NODE, "timestamp": ns["timestamp"].to_numpy(),
                          "hour_k": np.arange(m) // BPH, "model": MODEL, "tau": tau, "p": p_bin, "score": p_bin - tau,
                          "alarm": alarm.astype(bool), **PROV})
    score["timestamp"] = pd.DatetimeIndex(score["timestamp"]).tz_convert("UTC")
    score.to_parquet(os.path.join(OUT, P + "model_score.parquet"), index=False)
    tsx = pd.DatetimeIndex(ns["timestamp"])
    e, dur = season_counts(alarm)
    pd.DataFrame({"model": MODEL, "node_id": NODE, "start_bin": e[:, 0], "end_bin": e[:, 1],
                  "start_utc": tsx[e[:, 0]].astype(str), "end_utc": tsx[e[:, 1]].astype(str), "n_hours": dur,
                  "n_bins_on": [int(alarm[a:z + 1].sum()) for a, z in e],
                  "rule_note": "episodes() of detectors.py: [start, last on bin], new episode after 6 h off; "
                               "n_hours = (end_bin - start_bin + 1) / 6"}).to_csv(
        os.path.join(OUT, P + "model_episodes.csv"), index=False, lineterminator="\n")

    lo = b - LOOK
    t_fs = ms[(ms["qc_thresholds"] == QC0) & (ms["milestone"] == "T_FS")].iloc[0]["t_fs_utc"]

    def first(a):
        on = np.flatnonzero(a[lo:b + 1])
        return int(lo + on[0]) if len(on) else None

    k_h = first(alarm)
    base = {"scenario": SCEN, "node_id": NODE, "qc_thresholds": "n/a (HGB đọc chuỗi đo thô, không qua QC)",
            "rule": "n/a", "t_fs_utc": t_fs, "window": "[t_FS - 72 h, t_FS] = bins [b - 432, b]", "site_id": None,
            "spatial_class": None, "health_ok_at_bin": None, "detector": DET, "role": "SHADOW",
            "source": "m16_5 (HGB m14_5, tau i = 27)"}
    rows = [{**base, "milestone": "HGB_ON_FIRST", "bin": k_h, "bin_timestamp_utc": str(tsx[k_h]) if k_h is not None
             else None, "lead_h": (b - k_h) / BPH if k_h is not None else None, "value": None},
            {**base, "milestone": "HGB_ON_AT_T_FS", "bin": b, "bin_timestamp_utc": str(tsx[b]), "lead_h": 0.0,
             "value": bool(alarm[b])}]
    w = ms[(ms["qc_thresholds"] == QC0) & (ms["milestone"] == "WSR_ON_FIRST")].iloc[0].to_dict()
    rows.append({**w, "detector": "WSR (alarm thô, placeholder)", "role": "MAIN_RULE",
                 "source": "m16_1_milestones.csv (chép nguyên dòng PLACEHOLDER_UNCALIBRATED)"})
    mil = pd.DataFrame(rows)[list(ms.columns) + ["detector", "role", "source"]]
    mil.to_csv(os.path.join(OUT, P + "milestones.csv"), index=False, lineterminator="\n")

    days = m / (24 * BPH)
    summ = []
    for name, a, src_, lead in ((MODEL, alarm, f"m16_5 {DET}", rows[0]["lead_h"]),
                                ("WSR", wsr_pack, "m16_1 wsr_alarm (placeholder, rule wsr, alarm thô)", w["lead_h"])):
        e_, d_ = season_counts(a)
        h_on = float(a.sum()) / BPH
        summ.append({"detector": name, "alarm_source": src_, "node_id": NODE, "n_bins": m, "days": days,
                     "hours_on": h_on, "hours_on_per_30d": h_on / (days / 30.0), "n_episodes": len(e_),
                     "episode_hours_median": float(np.median(d_)) if len(d_) else None, "lead_at_t_fs_h": lead,
                     "note": DESCRIPTIVE})
    pd.DataFrame(summ).to_csv(os.path.join(OUT, P + "season_summary.csv"), index=False, lineterminator="\n")

    man = models.man
    verdict = read_json(os.path.join(M145, "m14_5_verdict.json"))
    card = {"model_id": MODEL_ID, "milestone": "m14_5", "name": MODEL, "role": "SHADOW", **PROV,
            "model_manifest": {"path": "results/m14_5/m14_5_model_manifest.json",
                               "sha256": sha256(os.path.join(M145, "m14_5_model_manifest.json"))},
            "files": man["models"][MODEL]["files"], "features": man["models"][MODEL]["features"],
            "seeds": man["models"][MODEL]["seeds"], "params": man["models"][MODEL]["params"],
            "score": man["models"][MODEL]["score"], "label": man["models"][MODEL]["label"],
            "training_table": man["training_table"], "train_years": list(A.TRAIN_YEARS),
            "train_counts": verdict["train_counts"],
            "tau": {"i": TAU_I, "value": tau, "rule": sel["rule"], "fa_wsr_select": sel["fa_wsr_select"],
                    "source": "results/m14_5/m14_5_selected.json"},
            "feature_names_in_equal_manifest": g1["observed"]["feature_names_in_equal_manifest"],
            "verdict_m14_5": {"Q14_5a": verdict["Q14_5a"], "Q14_5b": {k: verdict["Q14_5b"][k]
                                                                      for k in ("verdict", "rule")}},
            "statement_m14_5": verdict["statement"], "conclusion": CONCLUSION, "limits": plan_limits(),
            "node": {"scenario": SCEN, "node_id": NODE, "hydrus_run": RUN, "node_k": K, "seed": SEED,
                     "split": "SELECT", "note": DESCRIPTIVE},
            "m14_5a_source": "origin/m14_5a 9793423 (chưa merge; không tóm tắt lại, D9)"}
    write_json("model_card.json", card)
    log(f"pack written: {[P + f for f in DATA_FILES]}; rows {len(score)}; HGB on {summ[0]['hours_on']:.2f} h, "
        f"WSR on {summ[1]['hours_on']:.2f} h; HGB_ON_FIRST lead {rows[0]['lead_h']}; WSR_ON_FIRST lead {w['lead_h']}")
    cfg = {"plan_commit": plan_commit, "deviations_commit": dev_commit, "run": RUN, "seed": SEED, "node": NODE,
           "tau": {"i": TAU_I, "value": tau}, "model": MODEL, "model_id": MODEL_ID, "detector": DET,
           "window_bins": LOOK, "g3_tol": G3_TOL, "page_limit_s": LIMIT_S, "data_files": [P + f for f in DATA_FILES]}
    write_json("experiment_config.json", cfg)
    env = {"python": sys.version, "platform": platform.platform(), "git_head": git("rev-parse", "HEAD"),
           "packages": {k: _ver(k) for k in PACKAGES}}
    write_json("environment.json", env)
    g = save_gates(gates, "build")
    g["order_build"] = order
    g["order_build_ok"] = s_sel < s_g1 < s_g2 < s_pred < s_g3
    write_json("gate_result.json", g)


def _ver(p):
    try:
        return metadata.version(p)
    except metadata.PackageNotFoundError:
        return None


# ----------------------------------------------------------------------------- mirror of the data files (D4)
def mirror_data():
    os.makedirs(MIRROR, exist_ok=True)
    files = {}
    for f in DATA_FILES:
        src = os.path.join(OUT, P + f)
        shutil.copyfile(src, os.path.join(MIRROR, P + f))
        files[P + f] = {"sha256": sha256(src), "bytes": os.path.getsize(src)}
        assert files[P + f]["bytes"] < 10 * 1024 ** 2
    man = {"source": OUT, "git_head_at_mirror": git("rev-parse", "HEAD"),
           "note": "SHA256 of the m16_5 pack files the dashboard reads (data.model_*); gate, report and screens "
                   "are mirrored later and are not part of the pack", "files": files}
    write_text(os.path.join(MIRROR, P + "mirror_manifest.json"), json.dumps(man, indent=2) + "\n")
    print(f"mirrored {len(files)} pack files to {MIRROR}")


# ----------------------------------------------------------------------------- gate (G4, G5, G6 local, G7)
def page_timing(mode, url, shadow):
    scr = load_module(f"m16_2_screens_{mode}_{shadow}", "experiments/dashboard/m16/run_m16_2_screens.py")
    old = os.environ.pop("LEWS_DB_URL", None)
    if url:
        os.environ["LEWS_DB_URL"] = url
    tmp = tempfile.mkdtemp(prefix="m16_5_screens_", dir="D:/")
    try:
        rows, external, seq = scr.screens(tmp, shadow=shadow)
    finally:
        os.environ.pop("LEWS_DB_URL", None)
        if old:
            os.environ["LEWS_DB_URL"] = old
        shutil.rmtree(tmp, ignore_errors=True)
    for line in scr.LOG:
        log(f"[{mode}, switch {'on' if shadow else 'off'}] {line.split(' ', 1)[1]}")
    return [{"mode": mode, "switch": "on" if shadow else "off", **r} for r in rows], external


def junit_cases(xml):
    out = []
    for tc in ET.parse(xml).getroot().iter("testcase"):
        bad = tc.find("failure") is not None or tc.find("error") is not None
        out.append({"id": f"{tc.get('classname')}::{tc.get('name')}", "pass": not bad,
                    "skipped": tc.find("skipped") is not None})
    return out


def run_pytest(mode, url):
    """D7: exactly one run per mode, junit XML kept in results/m16_5/junit/."""
    jd = os.path.join(OUT, "junit")
    os.makedirs(jd, exist_ok=True)
    xml = os.path.join(jd, f"{P}pytest_{mode}.xml")
    env = {k: v for k, v in os.environ.items() if k != "LEWS_DB_URL"}
    if url:
        env["LEWS_DB_URL"] = url
    r = subprocess.run([sys.executable, "-X", "faulthandler", "-m", "pytest", "tests/", "-q", "-rf", "-p",
                        "no:cacheprovider", f"--junitxml={xml}"], capture_output=True, text=True, env=env,
                       encoding="utf-8", errors="replace")
    lines = r.stdout.strip().splitlines() or [""]
    cases = junit_cases(xml) if os.path.exists(xml) else []
    res = {"mode": mode, "returncode": r.returncode, "completed": os.path.exists(xml), "summary": lines[-1],
           "n_tests": len(cases), "n_pass": sum(c["pass"] for c in cases),
           "n_skipped": sum(c["skipped"] for c in cases),
           "failed": [c["id"] for c in cases if not c["pass"]], "failed_lines": [x for x in lines if x.startswith("FAILED")],
           "stderr_tail": r.stderr.strip().splitlines()[-25:] if r.returncode else []}
    log(f"pytest {mode}: rc {r.returncode}, completed {res['completed']}, {lines[-1]}; failed {res['failed']}")
    return res, cases


def gate():
    start_log()
    from sqlalchemy import text
    from src.dashboard import data
    from src.dashboard.repository import ParquetRepository
    from src.db import load as L
    from src.db.connection import engine
    from src.db.migrate import migrate
    url = os.environ.get("LEWS_DB_URL")
    if not url or not url.rstrip("/").endswith("/lews"):
        raise SystemExit("set LEWS_DB_URL to the lews database (PostgreSQL 16.15, port 5433)")
    built = {g["gate_id"]: g["status"] for g in read_json(gate_path())["gates"]} if os.path.exists(gate_path()) else {}
    if any(built.get(k) != "PASS" for k in ("G1_INPUTS", "G2_SAME_NODE", "G3_SAME_P_AND_ALARM")):
        raise SystemExit(f"build has not passed G1-G3: {built}")
    log(f"m16_5 gate start; HEAD {git('rev-parse', 'HEAD')}; uncommitted: "
        f"{'yes' if git('status', '--porcelain', '--', 'src', 'tests', 'db', 'experiments/dashboard') else 'none'}")
    sha_before = data.verify(str(data.MIRROR))
    s_ld = log("lews: migrate twice, load (with the m16_5 pack)")
    eng = engine(url)
    m1, m2 = migrate(eng), migrate(eng)
    ld = L.load(eng)
    with eng.connect() as c:
        n_view = c.execute(text("SELECT count(*) FROM v_node_timeline")).scalar_one()
    eng.dispose()
    log(f"migrate {m1} then {m2}; counts {ld['counts']}; model {ld['model_counts']}; {L.MV} {ld[L.MV]}; "
        f"v_node_timeline {n_view}")

    # ---- G5 timing (D5): switch off parquet, switch on PostgreSQL (descriptive), switch on parquet (gate)
    ram = free_ram_mb()
    s_t = log(f"page timing start; free RAM {ram} MB")
    timing, ext = [], []
    for mode, u, sh in (("parquet", None, False), ("postgresql", url, True), ("parquet", None, True)):
        rows, e = page_timing(mode, u, sh)
        timing += rows
        ext += e
        log(f"{mode} switch {'on' if sh else 'off'}: {[(r['page'], r['seconds_to_chart']) for r in rows]}")
    write_csv_rows(os.path.join(OUT, P + "page_timing.csv"), timing)
    gate_rows = [r for r in timing if r["mode"] == "parquet" and r["switch"] == "on" and r["timed_gate"]]
    time_ok = len(gate_rows) == 4 and all(r["seconds_to_chart"] <= LIMIT_S for r in gate_rows)

    # ---- G7 pytest, one run per mode (D7), then the smoke test
    s_p = log("pytest start (no LEWS_DB_URL, then lews)")
    py_pq, c_pq = run_pytest("parquet", None)
    py_pg, c_pg = run_pytest("postgresql", url)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    s_end = log(f"smoke rc {sm.returncode}")

    # ---- G4: m16_1 pack unchanged, timeline equal with and without the m16_5 pack, scan tests
    sha_after = data.verify(str(data.MIRROR))
    pq = ParquetRepository()
    o = pq.options()
    combos = [(s, q, r, n) for s in data.SCENARIOS for q in o[s]["qc"] for r in o[s]["rules"] for n in o[s]["nodes"]]
    with_pack = {c: pq.timeline(*c) for c in combos}
    old = os.environ.get("M16_5_DATA_DIR")
    os.environ["M16_5_DATA_DIR"] = tempfile.mkdtemp(prefix="m16_5_nopack_", dir="D:/")
    try:
        absent = not data.model_available()
        same = {"/".join(c): bool(pq.timeline(*c).equals(with_pack[c])) for c in combos}
    finally:
        shutil.rmtree(os.environ.pop("M16_5_DATA_DIR"), ignore_errors=True)
        if old:
            os.environ["M16_5_DATA_DIR"] = old
    scan =[c for c in c_pq if c["id"].startswith("tests.dashboard.test_model_shadow.TestG4")]
    ok4 = sha_before == sha_after and len(combos) == 20 and all(same.values()) and absent and scan and \
        all(c["pass"] and not c["skipped"] for c in scan)
    g4 = {"gate_id": "G4_NOT_IN_LEVEL", "status": "PASS" if ok4 else "FAIL",
          "observed": {"m16_1_sha256_unchanged": sha_before == sha_after, "m16_1_files": len(sha_after),
                       "timeline_equal_without_m16_5_pack": same, "pack_absent_in_check": absent,
                       "scan_tests": scan}}

    # ---- G5: m16_2 tests unchanged + m16_5 dashboard tests (parquet run), and the timing
    app = [c for c in c_pq if c["id"].startswith("tests.dashboard.test_app.")]
    shadow = [c for c in c_pq if c["id"].startswith("tests.dashboard.test_model_shadow.TestG5")]
    tests_ok = bool(app) and bool(shadow) and all(c["pass"] and not c["skipped"] for c in app + shadow)
    g5 = {"gate_id": "G5_DASHBOARD", "status": "PASS" if tests_ok and time_ok else "FAIL",
          "observed": {"parts": {"tests": tests_ok, "time": time_ok},
                       "m16_2_tests": {"n": len(app), "failed": [c["id"] for c in app if not c["pass"]]},
                       "m16_5_tests": {"n": len(shadow), "failed": [c["id"] for c in shadow if not c["pass"]]},
                       "limit_s": LIMIT_S, "gate_pages_parquet_switch_on": gate_rows,
                       "descriptive_rows": [r for r in timing if r not in gate_rows],
                       "free_ram_mb_before": ram, "requests_leaving_localhost": ext,
                       "rule": "D5: parquet, switch on (?hgb=1, D11), one measurement per page, run_m16_2_screens."
                               "screens(); switch off parquet and switch on PostgreSQL are descriptive"}}

    # ---- G6 local part (the Docker part comes from the docker stage) and G7
    db = [c for c in c_pg if c["id"].startswith("tests.db.")]
    ok6l = bool(db) and all(c["pass"] and not c["skipped"] for c in db) and m2 == [] and \
        ld["model_counts"] == L.MODEL_ROWS and ld[L.MV] == L.PLAN_ROWS["node_state"] and n_view == L.PLAN_TIMELINE_ROWS
    local = {"pass": ok6l, "migrate_1": m1, "migrate_2": m2, "load_counts": ld["counts"],
             "model_counts": ld["model_counts"], "mv_node_part": ld[L.MV], "v_node_timeline": n_view,
             "tests_db": {"n": len(db), "failed": [c["id"] for c in db if not c["pass"]]}}
    prev = {g["gate_id"]: g for g in read_json(gate_path())["gates"]}.get("G6_DATABASE")
    dock = (prev or {}).get("observed", {}).get("docker")
    g6 = {"gate_id": "G6_DATABASE", "status": g6_status(local, dock), "observed": {"local": local, "docker": dock}}
    ok7 = py_pq["completed"] and py_pg["completed"] and not py_pq["failed"] and not py_pg["failed"] and \
        py_pg["n_skipped"] == 0 and py_pq["n_skipped"] > 0 and sm.returncode == 0
    g7 = {"gate_id": "G7_PYTEST_SMOKE", "status": "PASS" if ok7 else "FAIL",
          "observed": {"pytest": [py_pq, py_pg], "smoke_returncode": sm.returncode,
                       "smoke_tail": sm.stdout.strip().splitlines()[-2:], "junit_dir": "results/m16_5/junit (D7)"}}
    g = save_gates([g4, g5, g6, g7], "gate")
    g["order_gate"] = {"load": s_ld, "timing": s_t, "pytest": s_p, "end": s_end}
    g["order_gate_ok"] = s_ld < s_t < s_p < s_end
    write_json("gate_result.json", g)


def g6_status(local, dock):
    if not local["pass"] or (dock is not None and not dock.get("pass")):
        return "FAIL"
    return "PASS" if dock is not None else "PENDING"


# ----------------------------------------------------------------------------- G6 Docker part (D6)
def sh(cmd, cwd, lines, timeout=3600):
    t0 = time.perf_counter()
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout)
    lines += [f"$ {' '.join(cmd)}   # rc {r.returncode}, {time.perf_counter() - t0:.1f} s", r.stdout.rstrip(),
              r.stderr.rstrip(), ""]
    return r


def docker(ref):
    start_log()
    from src.db import load as L
    os.makedirs(G6_ROOT, exist_ok=True)
    work = os.path.join(G6_ROOT, f"m16_5_{secrets.token_hex(4)}")
    lines = [f"m16_5 G6 Docker {datetime.now(timezone.utc).isoformat(timespec='seconds')}; ref {ref}; clone {work}", ""]
    s0 = log(f"G6 docker: clone {ref} into {work}")
    sh(["git", "clone", "--quiet", "--no-hardlinks", os.path.abspath("."), work], ".", lines)
    sh(["git", "checkout", "--quiet", ref], work, lines)
    head = git("rev-parse", "HEAD", cwd=work)
    ex = open(os.path.join(work, ".env.example"), encoding="utf-8").read()
    env_txt = ex.replace("POSTGRES_PASSWORD=change_me", f"POSTGRES_PASSWORD={secrets.token_urlsafe(18)}")
    if env_txt == ex:
        raise SystemExit(".env.example has no POSTGRES_PASSWORD=change_me line")
    write_text(os.path.join(work, ".env"), env_txt)
    lines.append(".env written from .env.example (POSTGRES_PASSWORD=change_me replaced by a random value)\n")
    obs = {"ref": ref, "head": head, "clone": work,
           "pack_in_clone": os.path.exists(os.path.join(work, MIRROR, P + "mirror_manifest.json"))}
    want_model = [f"'{t}': {n}" for t, n in L.MODEL_ROWS.items()]
    try:
        s1 = log("G6 compose up -d --build")
        r = sh(["docker", "compose", "up", "-d", "--build"], work, lines)
        obs["up_returncode"] = r.returncode
        ps = sh(["docker", "compose", "ps", "-a", "--format", "json"], work, lines)
        cont = [json.loads(x) for x in ps.stdout.splitlines() if x.strip()]
        lo = next((c for c in cont if c.get("Service") == "loader"), {})
        obs["loader_exit_code"] = lo.get("ExitCode") if lo.get("State") == "exited" else None
        lg = sh(["docker", "compose", "logs", "--no-color", "loader"], work, lines).stdout
        obs["load_1_log_ok"] = f"{L.MV} refreshed, {L.PLAN_ROWS['node_state']} rows" in lg and \
            all(w in lg for w in want_model)
        s2 = log("G6 second load into the filled volume (D6)")
        r = sh(["docker", "compose", "run", "--rm", "loader"], work, lines)
        obs["reload_returncode"] = r.returncode
        obs["reload_log_ok"] = f"{L.MV} refreshed, {L.PLAN_ROWS['node_state']} rows" in r.stdout and \
            all(w in r.stdout for w in want_model)
        s3 = log("G6 pytest tests/db -m pg in the dashboard container")
        r = sh(["docker", "compose", "exec", "-T", "dashboard", "python", "-X", "faulthandler", "-m", "pytest",
                "tests/db", "-m", "pg", "-q", "-rf", "-p", "no:cacheprovider"], work, lines)
        out = r.stdout.strip().splitlines() or [""]
        obs.update(pytest_returncode=r.returncode, pytest_summary=out[-1],
                   pytest_failed=[x for x in out if x.startswith("FAILED")])
        health = None
        for _ in range(60):
            try:
                health = urllib.request.urlopen("http://127.0.0.1:8501/_stcore/health", timeout=3).read().decode()
                break
            except OSError:
                time.sleep(1)
        obs["health"] = health
        lines.append(f"GET http://127.0.0.1:8501/_stcore/health -> {health!r}\n")
        sh(["docker", "compose", "logs", "--no-color", "--tail", "40", "dashboard", "db"], work, lines)
    finally:
        s4 = log("G6 compose down -v")
        sh(["docker", "compose", "down", "-v", "--remove-orphans"], work, lines)
    obs["order"] = [s0, s1, s2, s3, s4]
    obs["pass"] = (obs["pack_in_clone"] and obs.get("up_returncode") == 0 and obs.get("loader_exit_code") == 0
                   and obs.get("load_1_log_ok") and obs.get("reload_returncode") == 0 and obs.get("reload_log_ok")
                   and obs.get("pytest_returncode") == 0 and obs.get("health") == "ok" and s0 < s1 < s2 < s3 < s4)
    write_text(os.path.join(OUT, P + "docker_build.txt"), "\n".join(lines) + "\n")
    g = {x["gate_id"]: x for x in read_json(gate_path())["gates"]}
    local = g["G6_DATABASE"]["observed"]["local"]
    save_gates([{"gate_id": "G6_DATABASE", "status": g6_status(local, obs),
                 "observed": {"local": local, "docker": obs}}], "docker")
    e = read_json(os.path.join(OUT, P + "environment.json"))
    e["docker_server"] = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"], capture_output=True,
                                        text=True).stdout.strip()
    write_json("environment.json", e)
    shutil.rmtree(work, ignore_errors=True)
    log(f"G6 docker {'PASS' if obs['pass'] else 'FAIL'}: {obs}")


# ----------------------------------------------------------------------------- screenshots, final mirror
def screens():
    start_log()
    scr = load_module("m16_2_screens_pics", "experiments/dashboard/m16/run_m16_2_screens.py")
    os.environ.pop("LEWS_DB_URL", None)
    tmp = tempfile.mkdtemp(prefix="m16_5_pics_", dir="D:/")
    try:
        rows, _, _ = scr.screens(tmp, shadow=True)
        dst = os.path.join(OUT, "screens")
        os.makedirs(dst, exist_ok=True)
        for f in sorted(os.listdir(os.path.join(tmp, "screens"))):
            if "_node" in f and "mcc" not in f and "pukrongta" not in f or "_replay" in f and "step" not in f:
                shutil.copyfile(os.path.join(tmp, "screens", f), os.path.join(dst, f.replace("m16_2_", P)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    log(f"screens (switch on, parquet, not a gate): {sorted(os.listdir(os.path.join(OUT, 'screens')))}")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m16_5/m16_5_report.md first")
    man = read_json(os.path.join(MIRROR, P + "mirror_manifest.json"))["files"]
    for f, v in man.items():
        if sha256(os.path.join(OUT, f)) != v["sha256"]:
            raise SystemExit(f"{f} changed after mirror-data")
    for root, _, files in os.walk(OUT):
        if os.path.basename(root) == "junit":
            continue
        for f in files:
            src = os.path.join(root, f)
            rel = os.path.relpath(src, OUT)
            if os.path.getsize(src) >= 10 * 1024 ** 2:
                raise SystemExit(f"{rel} is >= 10 MB")
            if rel in man:
                continue
            os.makedirs(os.path.dirname(os.path.join(MIRROR, rel)) or MIRROR, exist_ok=True)
            shutil.copyfile(src, os.path.join(MIRROR, rel))
    shutil.copyfile(gate_path(), os.path.join("artifacts/gates", P + "gate_result.json"))
    os.makedirs("reports", exist_ok=True)
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done to {MIRROR}, artifacts/gates, reports/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["build", "mirror-data", "gate", "docker", "screens", "mirror"])
    ap.add_argument("--dev", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--ref", default=None)
    a = ap.parse_args()
    if a.out:
        OUT = a.out
    if a.stage == "build":
        if a.dev and not a.out:
            raise SystemExit("build --dev needs --out outside results/m16_5")
        build(a.dev)
    elif a.stage == "mirror-data":
        mirror_data()
    elif a.stage == "gate":
        gate()
    elif a.stage == "docker":
        if not a.ref:
            raise SystemExit("docker needs --ref <commit of the mirrored pack>")
        docker(a.ref)
    elif a.stage == "screens":
        screens()
    else:
        mirror()
