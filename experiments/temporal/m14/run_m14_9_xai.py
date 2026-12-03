"""m14_9: does SHAP see again the 0h UTC rain shortcut of m14_6, and can R7 alarms get a template explanation?

Plan: artifacts/decisions/m14_9_plan.md; deviations: artifacts/decisions/m14_9_deviations.md. A retrospective check: the
shortcut was found in m14_6 by the start-hour analysis. No training, no new feature, tau and WSR unchanged; the saved
models are read and the feature rows rebuilt at the times to explain. Imported, not copied: m14_5 (run_rows, Models,
wsr_alarm), m14_6 (context6, confirm_runs, obs_confirm, Models6, TAU_A1, vn, md_table) and m14_7 (context7, runs_of,
obs_of, Models7, start_hours).
Provenance: HYDRUS SIMULATED; node series SIMULATED_SENSOR (noise ranges THIRD_PARTY_SENSOR); GPM / IMERG rain
HISTORICAL_REMOTE_SENSING; probabilities and SHAP values are model output, not physical causes.
The truth is FS < 1 of a model, not a real landslide. Experimental prototype; no operational claim.

Stages (run from the repo root, in this order):
    python experiments/temporal/m14/run_m14_9_xai.py onsets | explain | report | mirror
"""
import argparse
import gc
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
HERE = os.path.dirname(os.path.abspath(__file__))


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M7 = load_module(os.path.join(HERE, "run_m14_7_hourly_rain.py"), "run_m14_7_hourly_rain")
M6, M5, M2, M1 = M7.M6, M7.M5, M7.M2, M7.M1  # one module graph: the m14_7 rain patches dispatch on ctx["hourly"]
sha256, jdump, git, log = M5.sha256, M5.jdump, M5.git, M5.log
BPH, K_NODES, FEATURES = M5.BPH, M5.K_NODES, M5.FEATURES

OUT, P = "results/m14_9", "m14_9_"
PLAN, DEV = "artifacts/decisions/m14_9_plan.md", "artifacts/decisions/m14_9_deviations.md"
TEST = "tests/temporal/test_m14_9_shap.py"
N_MAX, N_GLOBAL, SEED = 1000, 5000, 17  # plan sections 1, 2
G2_MIN, ADD_TOL = 0.99, 1e-6  # plan section 5
WORKERS, CHUNK = 2, 100  # RF SHAP processes (D2)
STATEMENT = "Sự thật ở đây là FS < 1 của mô hình HYDRUS, không phải sạt lở thật. SHAP là giải thích của mô hình, không phải nguyên nhân vật lý."
# plan section 1: code -> (source, detector in episodes.csv, kind)
MODELS = {"A1": ("m14_6", "A1", "HGB"), "RF6": ("m14_6", "RF", "RF"), "R7": ("m14_7", "R7", "RF"),
          "H7": ("m14_7", "H7", "HGB")}
SETS = ("A1_0", "A1_other", "RF6_0", "RF6_other", "R7_all", "H7_all")
GROUPS = {"độ ẩm mức": ("x_",), "độ ẩm thay đổi": ("d7_", "d30_", "r3_", "r24_"), "độ hợp lệ": ("valid24_",),
          "mưa": ("rain_",)}
LABELS = {"x": "độ ẩm {d} cm (%)", "d7": "điểm W1 ở {d} cm", "d30": "điểm WS ở {d} cm", "r3": "độ ẩm tăng 3 h ở {d} cm",
          "r24": "độ ẩm tăng 24 h ở {d} cm", "valid24": "tỷ lệ dữ liệu hợp lệ 24 h ở {d} cm", "rain": "mưa {d} h (mm)"}
PHI = [f"phi_{f}" for f in FEATURES]


# ----------------------------------------------------------------------------- files, log, gates
def set_out(out):
    global OUT
    OUT = out
    os.makedirs(OUT, exist_ok=True)
    M5.SEQ.update(n=None, path=path("run_log.txt"))  # every imported log() line goes to the m14_9 log


def path(name):
    return os.path.join(OUT, P + name)


def write_json(name, obj):
    M1.write_text(path(name), jdump(obj, indent=2) + "\n")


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
    d = read_json("gate_result.json") if os.path.exists(path("gate_result.json")) else {"task": "m14_9", "gates": {}}
    d["gates"][gid] = {"gate_id": gid, "status": "PASS" if ok else "FAIL", "observed": observed}
    write_json("gate_result.json", d)
    log(f"{gid} {'PASS' if ok else 'FAIL'}: {jdump(observed)[:1500]}")
    if not ok:
        raise SystemExit(f"{gid} FAIL: stop, record a deviation, commit (plan section 5)")


def require(*names):
    miss = [n for n in names if not os.path.exists(path(n))]
    if miss:
        raise SystemExit(f"previous stage output missing: {miss}")


# ----------------------------------------------------------------------------- pure parts (tested, plan 2-4)
def shares(phi_b, phi_bm, f_b, f_bm):
    """Plan section 2: delta = f(b) - f(b-), s_j = (phi_j(b) - phi_j(b-)) / delta; rows with delta <= 0 get NaN."""
    d = np.asarray(f_b, float) - np.asarray(f_bm, float)
    return d, (np.asarray(phi_b, float) - np.asarray(phi_bm, float)) / np.where(d > 0, d, np.nan)[:, None]


def flip_rows(Xb, Xbm, col="rain_1h"):
    """Rows at b with `col` taken from b- (flip_rain1h, plan section 2)."""
    X = Xb.copy()
    X[col] = Xbm[col].to_numpy()
    return X


def q9a(s, flip):
    """s, flip: {model: value} for A1 and RF6 on their hour-0 sets (plan section 3)."""
    ok = [(s[m] >= 0.5, flip[m] >= 0.5) for m in ("A1", "RF6")]
    return ("SHORTCUT_VISIBLE" if all(a and b for a, b in ok) else
            "NOT_VISIBLE" if not any(a or b for a, b in ok) else "PARTIAL")


def q9b(s):
    """s: {set: s_rain1h} (plan section 3)."""
    m = min(s["A1_0"], s["RF6_0"])
    return ("CONTRAST_CONFIRMED" if s["R7_all"] <= m / 2 and s["H7_all"] <= m / 2 else "NO_CONTRAST"), m


def label(f):
    p, d = f.rsplit("_", 1)
    return LABELS[p].format(d=d.rstrip("h"))


def value_text(f, v):
    if v is None or not np.isfinite(v):
        return "không có"
    p = f.rsplit("_", 1)[0]
    return M6.vn(float(v), 2, sign=p in ("d7", "d30", "r3", "r24")) if p != "x" and p != "rain" else M6.vn(float(v), 1)


def top3(phi, x):
    """The (feature, value, phi) of the 3 largest positive phi (D7: fewer if fewer are positive)."""
    o = [j for j in np.argsort(-np.asarray(phi), kind="stable")[:3] if phi[j] > 0]
    return [(FEATURES[j], float(x[j]), float(phi[j])) for j in o]


def sentence(when_local, node, top, wsr_on):
    """Plan section 4 template; phi of RF is a probability, shown in percentage points (x 100)."""
    parts = ", ".join(f"{label(f)} = {value_text(f, v)} (+{M6.vn(100 * phi, 2)} điểm %)" for f, v, phi in top)
    return (f"R7 (chạy song song) bật lúc {when_local:%H:%M %d/%m} tại nút {node}. Ba yếu tố đẩy điểm lên nhiều nhất: "
            f"{parts}. WSR lúc này: {'BẬT' if wsr_on else 'TẮT'}. Đây là giải thích của mô hình, không phải nguyên "
            f"nhân vật lý.")


def tree_shap(explainer, X):
    """(phi (n, 21), expected value) in the model output space: HGB log-odds, RF probability of class 1."""
    v = explainer.shap_values(X, check_additivity=True)
    ev = np.asarray(explainer.expected_value, float).reshape(-1)
    if isinstance(v, list):
        v = v[1]
    v = np.asarray(v, float)
    if v.ndim == 3:
        return v[:, :, 1], ev[1]
    return v, ev[0]


# ----------------------------------------------------------------------------- models (G1)
def model_entry(m):
    """[(file, manifest sha256)], manifest feature list, tau of a model code (plan section 1)."""
    if m == "A1":
        with open(os.path.join(M5.OUT, "m14_5_model_manifest.json"), encoding="utf-8") as f:
            v = json.load(f)["models"]["HGB"]
        root, tau = M5.OUT, M6.TAU_A1
    elif m == "RF6":
        v, root = M6.read_json("model_manifest.json")["models"]["RF"], M6.OUT
        tau = v["tau"]
    else:
        v, root = M7.read_json("model_manifest.json")["models"][m], M7.OUT
        tau = v["tau"]["Q14_7a"]["tau"]
    return [(os.path.join(root, f["path"]), f["sha256"]) for f in v["files"]], list(v["features"]), float(tau)


def gate_g1():
    obs, ok = {}, True
    for m in MODELS:
        files, feats, tau = model_entry(m)
        got = {f: sha256(f) for f, _ in files}
        o = {"files": {f: {"manifest": s, "got": got[f], "match": got[f] == s} for f, s in files},
             "manifest_features_equal": feats == FEATURES, "tau": tau}
        obs[m] = o
        ok &= all(v["match"] for v in o["files"].values()) and o["manifest_features_equal"]
    return ok, obs


# ----------------------------------------------------------------------------- onsets (plan section 1)
def onset_table(src):
    """Detected onsets of the measured series: one row per (model, run, node, t_on) (D3), start hour as m14_7
    start_hours(); the row shares are checked against start_hours() itself."""
    mod = M6 if src == "m14_6" else M7
    e = pd.read_csv(mod.path("episodes.csv"))
    dets = {v[1]: m for m, v in MODELS.items() if v[0] == src}
    e = e[e["detector"].isin(dets) & (e["mode"] == "measured")]
    x = e[e["detected"].astype(bool)]
    t_on = (pd.to_datetime(x["t_fs_utc"]) - pd.to_timedelta(x["lead_h"].astype(float), unit="h")).dt.round("10min")
    o = pd.DataFrame({"model": x["detector"].map(dets), "run": x["run"], "node_k": x["node_k"].astype(int),
                      "t_on": t_on})
    o["start_hour"] = (o["t_on"] - pd.Timedelta(minutes=10)).dt.hour
    sh, _ = M7.start_hours(e, modes=("measured",))
    rows = {dets[r["detector"]]: {"n_detected_rows": int(r["n_detected"]),
                                  "share_rows_start_hour0": float(r["share_detected_start_in_first_utc_hour"])}
            for r in sh.to_dict("records")}
    for m, g in o.groupby("model"):
        assert abs((g["start_hour"] == 0).mean() - rows[m]["share_rows_start_hour0"]) < 1e-12
    o = o.drop_duplicates().sort_values(["model", "run", "node_k", "t_on"]).reset_index(drop=True)
    for m, g in o.groupby("model"):
        rows[m] |= {"n_onsets": len(g), "n_onsets_hour0": int((g["start_hour"] == 0).sum()),
                    "share_onsets_hour0": float((g["start_hour"] == 0).mean())}
    return o, rows


def pick_sets(o):
    """Sets of plan section 1, each at most N_MAX onsets drawn by a new default_rng(17) (D4)."""
    out = {}
    for m, g in o.groupby("model"):
        parts = ({f"{m}_0": g[g["start_hour"] == 0], f"{m}_other": g[g["start_hour"] != 0]} if m in ("A1", "RF6")
                 else {f"{m}_all": g})
        for name, x in parts.items():
            idx = np.sort(np.random.default_rng(SEED).choice(len(x), min(len(x), N_MAX), replace=False))
            out[name] = x.iloc[idx].reset_index(drop=True).assign(set=name, oid=np.arange(len(idx)))
    return out


def global_cells(runs, obs):
    """N_GLOBAL (run, node, hour) of the measured series inside the analysis period, default_rng(17) (D4)."""
    hs = [np.flatnonzero(np.asarray(M2.season_axis(int(t["year"]), len(obs[t["name"]]))[2])) for _, t in runs.iterrows()]
    n = np.array([K_NODES * len(h) for h in hs])
    start = np.r_[0, np.cumsum(n)]
    pick = np.sort(np.random.default_rng(SEED).choice(start[-1], N_GLOBAL, replace=False))
    r = np.searchsorted(start, pick, "right") - 1
    j = pick - start[r]
    return pd.DataFrame({"run": runs["name"].to_numpy()[r], "node_k": j // np.array([len(hs[i]) for i in r]),
                         "hour": [hs[i][jj % len(hs[i])] for i, jj in zip(r, j)]})


def rebuild(src, sets, glob, runs, obs, ctx):
    """Feature rows at b, b- of every onset and at the global cells, from M5.run_rows (one call per needed run)."""
    on = pd.concat(sets.values(), ignore_index=True)
    need = sorted(set(on["run"]) | set(glob["run"]))
    out, n_first = [], 0
    for i, t in enumerate(runs[runs["name"].isin(need)].to_dict("records")):
        o = obs[t["name"]]
        nodes, _, _, _, _, r72 = M5.run_rows(t, o, ctx, K_NODES, noiseless=False)
        ts = M2.season_axis(int(t["year"]), len(o))[0]
        r72b = np.repeat(r72, BPH)
        node = {s["k"]: s for s in nodes if s["mode"] == "measured"}
        x = on[on["run"] == t["name"]]
        if len(x):
            k = ts.get_indexer(pd.DatetimeIndex(x["t_on"]))
            assert (k >= 0).all(), "t_on not on the hourly decision grid"
            wsr = {nk: M5.wsr_alarm(node[nk]["X"][:, 2], r72b) for nk in x["node_k"].unique()}
            for (_, r), kk in zip(x.iterrows(), k):
                if kk == 0:  # no b- (D5)
                    n_first += 1
                    continue
                F = node[r["node_k"]]["F"]
                base = {"kind": "onset", "src": src, "model": r["model"], "set": r["set"], "oid": r["oid"],
                        "run": t["name"], "node_k": r["node_k"], "t_on": r["t_on"], "start_hour": r["start_hour"],
                        "wsr_on": bool(wsr[r["node_k"]][BPH * kk + BPH - 1])}
                out.append({**base, "point": "b", "hour": int(kk), **F.iloc[kk].to_dict()})
                out.append({**base, "point": "bm", "hour": int(kk) - 1, **F.iloc[kk - 1].to_dict()})
        for _, g in glob[glob["run"] == t["name"]].iterrows():
            out.append({"kind": "global", "src": src, "model": "", "set": "global", "oid": -1, "run": t["name"],
                        "node_k": int(g["node_k"]), "t_on": pd.NaT, "start_hour": -1, "wsr_on": False, "point": "g",
                        "hour": int(g["hour"]), **node[int(g["node_k"])]["F"].iloc[int(g["hour"])].to_dict()})
        if (i + 1) % 20 == 0:
            log(f"{src}: rows of {i + 1}/{len(need)} runs rebuilt")
    df = pd.DataFrame(out)
    df[FEATURES] = df[FEATURES].astype(np.float32)
    return df, n_first


def score_source(src, df):
    """p (mean probability of the seeds) at every onset row and p_flip at b, by Models6 / Models7 predict."""
    df["p"], df["p_flip"] = np.nan, np.nan
    if src == "m14_6":
        models = M6.Models6()
        names = models.check_names()
        pred = {"A1": lambda F: models.predict(F, None, ["HGB"])["HGB"],
                "RF6": lambda F: models.predict(F, None, ["RF"])["RF"]}
        names = {"A1": names["HGB"], "RF6": names["RF"]}
    else:
        models = M7.Models7(h5=False)
        names = models.check_names()
        pred = {m: (lambda F, m=m: models.predict(F, [m])[m]) for m in ("R7", "H7")}
    for m, f in pred.items():
        sel = (df["kind"] == "onset") & (df["model"] == m)
        df.loc[sel, "p"] = f(df.loc[sel, FEATURES])
        b = df[sel & (df["point"] == "b")].sort_values(["set", "oid"])
        bm = df[sel & (df["point"] == "bm")].sort_values(["set", "oid"])
        assert (b["set"].to_numpy() == bm["set"].to_numpy()).all() and (b["oid"].to_numpy() == bm["oid"].to_numpy()).all()
        df.loc[b.index, "p_flip"] = f(flip_rows(b[FEATURES], bm[FEATURES]))
    del models
    gc.collect()
    return names


def stage_onsets():
    if os.path.exists(path("rows.parquet")):
        raise SystemExit("onsets already ran")
    import shap
    import sklearn
    log(f"onsets start; plan sha256 LF {M7.sha_lf(PLAN)}; plan commit {git('log', '-1', '--format=%h', '--', PLAN)}; "
        f"deviations commit {git('log', '-1', '--format=%h', '--', DEV)}")
    write_json("environment.json", {"python": sys.version, "platform": platform.platform(), "git_head": git("rev-parse", "HEAD"),
                                    "libraries": {k: metadata.version(k) for k in ("shap", "scikit-learn", "numpy", "pandas",
                                                                                     "numba", "joblib")},
                                    "shap_imported": shap.__version__, "sklearn_imported": sklearn.__version__})
    ok, g1 = gate_g1()
    set_gate("G1_MODELS", ok, g1)  # SHA256 and manifest names first; feature_names_in_ added below
    taus = {m: model_entry(m)[2] for m in MODELS}
    frames, info = [], {}
    for src in ("m14_6", "m14_7"):
        if src == "m14_6":
            ctx, runs, obs = M6.context6(), M6.confirm_runs(), M6.obs_confirm()
        else:
            ctx, runs, obs = M7.context7(), M7.runs_of("CONFIRM"), M7.obs_of("CONFIRM")
        o, rows = onset_table(src)
        sets = pick_sets(o)
        glob = global_cells(runs, obs)
        log(f"{src}: onsets {jdump(rows)}; sets {jdump({k: len(v) for k, v in sets.items()})}; {len(runs)} runs")
        df, n_first = rebuild(src, sets, glob, runs, obs, ctx)
        names = score_source(src, df)
        g1 |= {f"{m}_feature_names_in": v for m, v in names.items()}
        ok &= all(names.values())
        info[src] = {"onsets": rows, "sets": {k: len(v) for k, v in sets.items()}, "n_runs": len(runs),
                     "n_global_runs": int(glob["run"].nunique()), "n_onset_at_series_start": n_first}
        frames.append(df)
        del ctx, obs
        gc.collect()
    set_gate("G1_MODELS", ok, g1)
    df = pd.concat(frames, ignore_index=True)
    df["tau"] = df["model"].map(taus)
    b, bm = df[df["point"] == "b"].sort_values(["set", "oid"]), df[df["point"] == "bm"].sort_values(["set", "oid"])
    g2_ok = (b["p"].to_numpy() >= b["tau"].to_numpy()) & (bm["p"].to_numpy() < bm["tau"].to_numpy())
    df["g2_ok"] = df.set_index(["set", "oid"]).index.map(dict(zip(zip(b["set"], b["oid"]), g2_ok)))
    per = pd.Series(g2_ok, index=b["set"].to_numpy()).groupby(level=0).agg(["mean", "size"])
    df.to_parquet(path("rows.parquet"), index=False)
    update_json("experiment_config.json", "onsets", {
        "plan_sha256_lf": M7.sha_lf(PLAN), "deviations_sha256_lf": M7.sha_lf(DEV), "tau": taus, "n_max": N_MAX,
        "n_global": N_GLOBAL, "seed": SEED, "sources": info,
        "inputs": {f: sha256(f) for f in (M6.path("episodes.csv"), M7.path("episodes.csv"),
                                         M6.path("hydrus_obs_confirm.parquet"), M7.path("hydrus_obs_confirm.parquet"),
                                         M7.path("rain_hourly.parquet"))},
        "g2_rule": "every set >= 0.99 of its onsets with p(b) >= tau and p(b-) < tau (stricter than the pooled share)",
        "provenance": {"hydrus": "SIMULATED", "nodes": "SIMULATED_SENSOR", "noise": "THIRD_PARTY_SENSOR",
                       "rain": "HISTORICAL_REMOTE_SENSING", "shap": "model output"}})
    set_gate("G2_ONSETS", bool((per["mean"] >= G2_MIN).all()),
             {"per_set": {k: {"share": float(v["mean"]), "n": int(v["size"])} for k, v in per.iterrows()},
              "n_fail": int((~g2_ok).sum()), "min_share": G2_MIN})
    log("onsets done")


# ----------------------------------------------------------------------------- explain (plan section 2)
_W = {}


def _rf_init(p_):
    import joblib
    import shap
    _W["m"] = joblib.load(p_)
    _W["e"] = shap.TreeExplainer(_W["m"])


def _rf_chunk(X):
    v, ev = tree_shap(_W["e"], X)
    return v, ev, _W["m"].predict_proba(X)[:, 1]


def explain_model(m, X):
    """phi (n, 21), E (n,), f (n,) in the SHAP space: HGB log-odds averaged over the 5 seeds, RF probability."""
    import joblib
    import shap
    files, _, _ = model_entry(m)
    for f, s in files:
        if sha256(f) != s:
            raise SystemExit(f"model file SHA256 mismatch: {f}")
    if MODELS[m][2] == "HGB":
        phi, E, fx = [], [], []
        for f, _ in files:
            est = joblib.load(f)
            assert list(est.feature_names_in_) == FEATURES
            v, ev = tree_shap(shap.TreeExplainer(est), X)
            phi.append(v), E.append(np.full(len(X), ev)), fx.append(est.decision_function(X))
        return np.mean(phi, 0), np.mean(E, 0), np.mean(fx, 0)
    (f, _), = files
    chunks = [X.iloc[i:i + CHUNK] for i in range(0, len(X), CHUNK)]
    res, t0 = [], time.time()
    with ProcessPoolExecutor(WORKERS, initializer=_rf_init, initargs=(f,)) as ex:
        for i, r in enumerate(ex.map(_rf_chunk, chunks)):
            res.append(r)
            if (i + 1) % 5 == 0 or i + 1 == len(chunks):
                log(f"{m}: SHAP chunk {i + 1}/{len(chunks)} ({time.time() - t0:.0f} s)")
    return (np.concatenate([r[0] for r in res]), np.concatenate([np.full(len(r[0]), r[1]) for r in res]),
            np.concatenate([r[2] for r in res]))


def stage_explain():
    require("rows.parquet", "gate_result.json")
    g = read_json("gate_result.json")["gates"]
    if any(g.get(x, {}).get("status") != "PASS" for x in ("G1_MODELS", "G2_ONSETS")):
        raise SystemExit("G1 / G2 not PASS")
    df = pd.read_parquet(path("rows.parquet"))
    os.makedirs(os.path.join(OUT, "parts"), exist_ok=True)
    timing = {}
    for m, (src, _, kind) in MODELS.items():
        part = os.path.join(OUT, "parts", f"{P}shap_{m}.parquet")
        if os.path.exists(part):
            continue
        sel = df[((df["kind"] == "onset") & (df["model"] == m) & df["g2_ok"].astype(bool))
                 | ((df["kind"] == "global") & (df["src"] == src))]
        log(f"{m}: SHAP on {len(sel)} rows ({kind})")
        t0 = time.time()
        phi, E, fx = explain_model(m, sel[FEATURES])
        timing[m] = {"rows": len(sel), "seconds": time.time() - t0, "s_per_row": (time.time() - t0) / len(sel)}
        out = sel.drop(columns=FEATURES).copy()
        out["model"], out["E"], out["f"] = m, E, fx
        out[PHI] = phi
        out[FEATURES] = sel[FEATURES].to_numpy()
        out.to_parquet(part + ".part", index=False)
        os.replace(part + ".part", part)
        log(f"{m}: done {jdump(timing[m])}")
    if timing:
        update_json("experiment_config.json", f"explain_timing_{time.strftime('%Y%m%dT%H%M%S')}", timing)
    sh = pd.concat([pd.read_parquet(os.path.join(OUT, "parts", f"{P}shap_{m}.parquet")) for m in MODELS],
                   ignore_index=True)
    err = np.abs(sh[PHI].to_numpy().sum(1) + sh["E"].to_numpy() - sh["f"].to_numpy())
    set_gate("G3_ADDITIVITY", bool(err.max() <= ADD_TOL),
             {"max_abs": float(err.max()), "tol": ADD_TOL, "rows": len(sh),
              "by_model": sh.assign(e=err).groupby("model")["e"].max().to_dict()})
    on = sh[sh["kind"] == "onset"]
    on.to_parquet(path("onset_shap.parquet"), index=False)
    summary(sh)
    log("explain done")


def summary(sh):
    on = sh[sh["kind"] == "onset"]
    rows, srain, flip = [], {}, {}
    full = pd.read_parquet(path("rows.parquet"), columns=["kind", "set", "oid", "point", "g2_ok", "start_hour"])
    full = full[(full["kind"] == "onset") & (full["point"] == "b")]
    for s in SETS:
        b = on[(on["set"] == s) & (on["point"] == "b")].sort_values("oid")
        bm = on[(on["set"] == s) & (on["point"] == "bm")].sort_values("oid")
        m = b["model"].iloc[0]
        d, sj = shares(b[PHI].to_numpy(), bm[PHI].to_numpy(), b["f"].to_numpy(), bm["f"].to_numpy())
        keep = d > 0
        med = np.nanmedian(sj[keep], axis=0)
        srain[s] = float(med[FEATURES.index("rain_1h")])
        flip[s] = float((b["p_flip"] < b["tau"]).mean())
        top = np.argsort(-med, kind="stable")[:3]
        grp = {g: float(np.nanmedian(sj[keep][:, [i for i, f in enumerate(FEATURES) if f.startswith(p)]].sum(1)))
               for g, p in GROUPS.items()}
        x = full[full["set"] == s]
        rows.append({"set": s, "model": m, "n_selected": len(x), "n_g2_fail": int((~x["g2_ok"].astype(bool)).sum()),
                     "n_explained": len(b), "n_dropped_delta_le0": int((~keep).sum()), "n_used": int(keep.sum()),
                     "s_rain1h": srain[s], "s_rain1h_iqr": [float(v) for v in
                                                            np.nanpercentile(sj[keep][:, FEATURES.index("rain_1h")],
                                                                             [25, 75])],
                     "flip_rain1h": flip[s], "top3": "; ".join(f"{FEATURES[j]} {med[j]:.2f}" for j in top),
                     **{f"s_group_{g}": v for g, v in grp.items()},
                     **{f"s_med_{f}": float(med[j]) for j, f in enumerate(FEATURES)}})
    tab = pd.DataFrame(rows)
    write_csv(tab, "onset_summary.csv")
    imp = []
    for m in MODELS:
        for where, x in (("global", sh[(sh["kind"] == "global") & (sh["model"] == m)]),
                         ("onset_b", on[(on["model"] == m) & (on["point"] == "b")])):
            a = np.abs(x[PHI].to_numpy()).mean(0)
            imp += [{"model": m, "where": where, "level": "feature", "name": f, "mean_abs_phi": float(a[j]),
                     "share": float(a[j] / a.sum())} for j, f in enumerate(FEATURES)]
            for g, p in GROUPS.items():
                v = sum(a[j] for j, f in enumerate(FEATURES) if f.startswith(p))
                imp.append({"model": m, "where": where, "level": "group", "name": g, "mean_abs_phi": float(v),
                            "share": float(v / a.sum())})
    write_csv(pd.DataFrame(imp), "global_importance.csv")
    va, vb = q9a({m: srain[f"{m}_0"] for m in ("A1", "RF6")}, {m: flip[f"{m}_0"] for m in ("A1", "RF6")}), q9b(srain)
    r7(on)
    write_json("verdict.json", {
        "Q14_9a": {"verdict": va, "s_rain1h": {k: srain[k] for k in ("A1_0", "RF6_0")},
                   "flip_rain1h": {k: flip[k] for k in ("A1_0", "RF6_0")},
                   "rule": "SHORTCUT_VISIBLE if both models s >= 0.5 and flip >= 0.5; NOT_VISIBLE if both miss both"},
        "Q14_9b": {"verdict": vb[0], "m": vb[1], "half_m": vb[1] / 2,
                   "s_rain1h": {k: srain[k] for k in ("R7_all", "H7_all")},
                   "rule": "CONTRAST_CONFIRMED if s_rain1h of R7 and H7 <= min(s A1_0, s RF6_0) / 2"},
        "prediction_registered": {"Q14_9a": "SHORTCUT_VISIBLE (about 70 %)", "Q14_9b": "CONTRAST_CONFIRMED"},
        "all_sets": {"s_rain1h": srain, "flip_rain1h": flip}, "statement": STATEMENT})
    log(f"Q14_9a {va}; Q14_9b {vb[0]} (m {vb[1]:.3f}); s_rain1h {jdump(srain)}; flip {jdump(flip)}")


def r7(on):
    """Top-3 frequency of R7 onsets, 20 example sentences (seed 17), time to build one sentence (plan section 4)."""
    b = on[(on["model"] == "R7") & (on["point"] == "b")].sort_values("oid").reset_index(drop=True)
    phi, X = b[PHI].to_numpy(), b[FEATURES].to_numpy(float)
    tops = [top3(phi[i], X[i]) for i in range(len(b))]
    freq = pd.DataFrame([{"feature": f, "rank": r + 1} for t in tops for r, (f, _, _) in enumerate(t)])
    tab = (freq.groupby("feature")["rank"].agg(n_top3="size", n_rank1=lambda r: int((r == 1).sum()))
           .reindex(pd.Index(FEATURES, name="feature"), fill_value=0).reset_index())
    tab["label"] = tab["feature"].map(label)
    tab["share_top3"], tab["share_rank1"] = tab["n_top3"] / len(b), tab["n_rank1"] / len(b)
    tab["n_onsets"] = len(b)
    write_csv(tab.sort_values(["n_top3", "n_rank1"], ascending=False), "r7_top3.csv")

    def make(i):
        r = b.iloc[i]
        return sentence(pd.Timestamp(r["t_on"]) + pd.Timedelta(hours=7), f"k{int(r['node_k'])} · {r['run']}",
                        top3(phi[i], X[i]), bool(r["wsr_on"]))
    t0 = time.perf_counter()
    for i in range(len(b)):
        make(i)
    per = (time.perf_counter() - t0) / len(b)
    ex = np.sort(np.random.default_rng(SEED).choice(len(b), 20, replace=False))
    t_rf = [v for k, v in read_json("experiment_config.json").items() if k.startswith("explain_timing")]
    rf_s = next((v["R7"]["s_per_row"] for v in t_rf if "R7" in v), None)
    lines = ["# m14_9: 20 câu giải thích ví dụ của R7 (chạy song song)", "",
             "Câu ghép theo mẫu cố định của plan mục 4, không dùng LLM. Giờ là giờ Việt Nam (UTC+7) của điểm quyết "
             "định (D7). φ của RF là xác suất, ghi bằng điểm phần trăm. " + STATEMENT, "",
             f"Thời gian ghép một câu khi đã có φ: {per * 1e6:.0f} µs (trung bình trên {len(b)} onset). "
             + (f"Thời gian SHAP của một hàng R7 (RF 300 cây, 2 tiến trình): {M6.vn(rf_s, 2)} s." if rf_s else ""), ""]
    lines += [f"{n + 1}. {make(i)}" for n, i in enumerate(ex)]
    M1.write_text(path("r7_sentences.md"), "\n".join(lines) + "\n")
    update_json("experiment_config.json", "sentences", {"n": len(b), "s_per_sentence": per, "examples_idx": ex.tolist()})


# ----------------------------------------------------------------------------- report, mirror
def figure(tab):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2, c = "#191919", "#666666", "#257de0"
    fig, axs = plt.subplots(1, 2, figsize=(9, 5.2), sharey=True)
    for ax, s, title in zip(axs, ("A1_0", "R7_all"), ("A1 (HGB m14_5), onset giờ UTC 0", "R7 (RF m14_7), mọi onset")):
        v = np.array([tab.set_index("set").loc[s, f"s_med_{f}"] for f in FEATURES])
        y = np.arange(len(FEATURES))[::-1]
        ax.barh(y, v, color=c, height=0.7)
        ax.axvline(0, color=ink2, lw=0.8)
        ax.set_title(title, fontsize=10, color=ink, loc="left")
        ax.set_yticks(y, FEATURES, fontsize=8, color=ink)
        ax.tick_params(axis="x", labelsize=8, colors=ink2)
        ax.grid(axis="x", color="#e5e5e5", lw=0.6)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax.set_xlabel("trung vị s_j (phần tăng điểm từ b⁻ đến b)", fontsize=8, color=ink2)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(path(f"fig_sj.{ext}"), dpi=150)
    plt.close(fig)


def stage_report():
    require("onset_summary.csv", "verdict.json", "global_importance.csv", "r7_top3.csv", "r7_sentences.md")
    tab, v = pd.read_csv(path("onset_summary.csv")), read_json("verdict.json")
    imp, cfg = pd.read_csv(path("global_importance.csv")), read_json("experiment_config.json")
    figure(tab)
    vn = M6.vn
    gd = read_json("gate_result.json")["gates"]
    gates = ", ".join(f"{k.split('_')[0]} {g['status']}" for k, g in gd.items()) + ("" if "G4_TESTS" in gd else ", G4 chưa chạy")
    n_dev = max(int(x) for x in re.findall(r"\*\*D(\d+)\.", open("artifacts/decisions/m14_9_deviations.md", encoding="utf-8").read()))
    r7_s = [v for k, v in cfg.items() if k.startswith("explain_timing") and "R7" in v][-1]["R7"]["s_per_row"]
    on6, on7 = cfg["onsets"]["sources"]["m14_6"]["onsets"], cfg["onsets"]["sources"]["m14_7"]["onsets"]
    t1 = M6.md_table(["Tập", "n onset", "n bỏ (Δ ≤ 0)", "s_rain1h (IQR)", "flip_rain1h", "top-3 (trung vị s_j)"],
                     [[r["set"], r["n_explained"], r["n_dropped_delta_le0"],
                       f"{vn(r['s_rain1h'])} ({' … '.join(vn(x) for x in json.loads(r['s_rain1h_iqr']))})",
                       vn(r["flip_rain1h"]), r["top3"].replace(".", ",")] for r in tab.to_dict("records")])
    g = imp[imp["level"] == "group"]
    t2 = M6.md_table(["Mô hình", "Chỗ đo"] + list(GROUPS),
                     [[m, "5 000 ô ngẫu nhiên" if w == "global" else "tại onset (b)"]
                      + [f"{vn(100 * x['share'].iloc[0], 0)} %" for x in (gr[gr["name"] == k] for k in GROUPS)]
                      for (m, w), gr in g.groupby(["model", "where"], sort=False)])
    top = pd.read_csv(path("r7_top3.csv")).head(5)
    t3 = ", ".join(f"{r['label']} ({vn(100 * r['share_top3'], 0)} %)" for r in top.to_dict("records"))
    sent = [ln for ln in open(path("r7_sentences.md"), encoding="utf-8").read().splitlines() if ln[:2] in
            ("1.", "2.", "3.", "4.", "5.")]
    a, b = v["Q14_9a"], v["Q14_9b"]
    allowed = ("Giải thích SHAP thấy lại lối tắt mưa 0h UTC đã phát hiện bằng phân tích giờ bắt đầu (m14_6)."
               if a["verdict"] == "SHORTCUT_VISIBLE" else
               "Giải thích SHAP thấy lại một phần lối tắt mưa 0h UTC đã phát hiện bằng phân tích giờ bắt đầu (m14_6)."
               if a["verdict"] == "PARTIAL" else
               "Giải thích SHAP không thấy lại lối tắt mưa 0h UTC đã phát hiện bằng phân tích giờ bắt đầu (m14_6).")
    md = f"""# m14_9: thử khả thi SHAP cho cảnh báo AI chạy song song

m14_9 kiểm tra hồi cứu: lối tắt mưa 0h UTC đã được phát hiện ở m14_6 bằng phân tích giờ bắt đầu; m14_9 hỏi SHAP có thấy lại nó không.

Plan `artifacts/decisions/m14_9_plan.md` (SHA256 LF `{cfg['onsets']['plan_sha256_lf'][:12]}…`), deviation D1–D{n_dev}. Không huấn luyện, không đổi τ, WSR hay đặc trưng; chỉ đọc mô hình đã lưu (SHA256 và 21 tên khớp manifest, G1). SHAP `TreeExplainer` mặc định (path-dependent); A1, H7 trên log-odds trung bình 5 seed, RF6, R7 trên xác suất. Onset = một lần bật của một nút (D3): A1 {on6['A1']['n_onsets']} ({vn(100 * on6['A1']['share_onsets_hour0'], 1)} % giờ 0; theo dòng episodes {vn(100 * on6['A1']['share_rows_start_hour0'], 1)} %), RF6 {on6['RF6']['n_onsets']} ({vn(100 * on6['RF6']['share_onsets_hour0'], 1)} %; {vn(100 * on6['RF6']['share_rows_start_hour0'], 1)} %), R7 {on7['R7']['n_onsets']} (lấy 1 000), H7 {on7['H7']['n_onsets']}. Gate: {gates} (G2: mọi onset dựng lại có điểm ≥ τ ở b và < τ ở b⁻; G3: sai số cộng tối đa ≤ 1e−6).

## Kết quả theo tập onset

s_rain1h = trung vị phần của `rain_1h` trong mức tăng điểm từ b⁻ đến b; flip_rain1h = tỷ lệ onset tắt khi đặt `rain_1h`(b) = `rain_1h`(b⁻) (không phụ thuộc SHAP).

{t1}

Nhóm đặc trưng, tỷ lệ của trung bình |φ| (D6):

{t2}

![Trung vị s_j của A1 giờ 0 và R7](m14_9_fig_sj.png)

## Verdict

- **Q14_9a: `{a['verdict']}`.** A1 giờ 0: s_rain1h {vn(a['s_rain1h']['A1_0'])}, flip {vn(a['flip_rain1h']['A1_0'])}; RF6 giờ 0: s_rain1h {vn(a['s_rain1h']['RF6_0'])}, flip {vn(a['flip_rain1h']['RF6_0'])} (ngưỡng 0,5 cho cả hai). Dự đoán ghi trước: `SHORTCUT_VISIBLE`.
- **Q14_9b: `{b['verdict']}`.** m = {vn(b['m'])}, m / 2 = {vn(b['half_m'])}; R7 s_rain1h {vn(b['s_rain1h']['R7_all'])}, H7 {vn(b['s_rain1h']['H7_all'])}. Dự đoán ghi trước: `CONTRAST_CONFIRMED`.
- **Q14_9c (mô tả).** Yếu tố hay vào top-3 φ(b) của R7: {t3}. Ghép một câu khi đã có φ mất {vn(cfg['sentences']['s_per_sentence'] * 1e6, 0)} µs; SHAP của một hàng R7 khoảng 1 s trên một tiến trình (đo {vn(r7_s, 2)} s/hàng với {WORKERS} tiến trình; RF 300 cây sâu), nên muốn đưa lên dashboard cần tính trước vào gói, không tính khi mở trang. Năm câu ví dụ (đủ 20 câu trong `m14_9_r7_sentences.md`):

{(chr(10) + '>' + chr(10)).join('> ' + s[3:] for s in sent)}

## Được và không được viết

Được viết: "{allowed}" Không được viết: XAI phát hiện ra lối tắt (đã biết trước từ m14_6); giải thích làm AI đáng tin hơn; AI tốt hơn hoặc báo sớm hơn WSR; SHAP là nguyên nhân vật lý. WSR vẫn là luật chính; R7 chỉ chạy song song.

## Giới hạn

In-silico: sự thật là FS < 1 của HYDRUS, không phải sạt lở thật. Lối tắt đã biết trước nên Q14_9a là kiểm tra hồi cứu, không phải phát hiện mù. SHAP path-dependent chia phần giữa các đặc trưng tương quan (độ ẩm các độ sâu, mưa 1/24/72 h) không duy nhất; vì vậy có thêm flip_rain1h. Với A1, H7, SHAP giải thích log-odds trung bình, còn cảnh báo dùng xác suất trung bình. CONFIRM là các mùa đã dùng ở m14_6/m14_7. Prototype thử nghiệm, không tuyên bố vận hành.
"""
    M1.write_text(path("report.md"), md)
    log("report done")


def stage_mirror():
    require("report.md", "gate_result.json", "verdict.json")
    r = subprocess.run([sys.executable, "-m", "pytest", TEST, "-q", "-p", "no:cacheprovider"], capture_output=True,
                       encoding="utf-8", errors="replace")
    last = (r.stdout.strip().splitlines() or [""])[-1]
    d = read_json("gate_result.json")
    d["gates"]["G4_TESTS"] = {"gate_id": "G4_TESTS", "status": "PASS" if r.returncode == 0 else "FAIL",
                              "observed": {"pytest": TEST, "summary": last}}
    d["status"] = "PASS" if all(g["status"] == "PASS" for g in d["gates"].values()) else "FAIL"
    write_json("gate_result.json", d)
    log(f"G4_TESTS {d['gates']['G4_TESTS']['status']}: {last}")
    stage_report()  # report states the gates, so rewrite it once G4 is known
    dst = "artifacts/results/m14_9"
    os.makedirs(dst, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in files if f.endswith(".parquet")]
    for f in files:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    M1.write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "hash_only": big, "files": {f: {"sha256": sha256(os.path.join(OUT, f)),
                                                         "bytes": os.path.getsize(os.path.join(OUT, f))} for f in files}},
        indent=2) + "\n")
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(path("report.md"), os.path.join("reports", P + "report.md"))
    shutil.copyfile(path("fig_sj.png"), os.path.join("reports", P + "fig_sj.png"))
    log(f"mirror done: {len(files) - len(big)} files to {dst}; hash only {big}")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["onsets", "explain", "report", "mirror"])
    a_ = ap.parse_args()
    set_out(OUT)
    {"onsets": stage_onsets, "explain": stage_explain, "report": stage_report, "mirror": stage_mirror}[a_.stage]()
