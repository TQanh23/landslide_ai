"""m12_2: labelled evaluation of QC/health on the Pukrongta LoRaWAN data (Node1, Node2).

Plan: artifacts/decisions/m12_2_plan.md (8d6fe1e). Deviations: artifacts/decisions/m12_2_deviations.md (D1-D6).
Methods: M0 QC placeholder, M1 QC tuned, M2 Isolation Forest (row level), M3 rolling robust z-score,
M4 Random Forest (D1). P0 = flags published with the dataset (Node1, descriptive).
Directions: A = select on Node1 / evaluate on Node2, B = the reverse (R4).

Run from the repo root. Reads data/raw/iot_physical/, writes results/m12_2/ and mirrors to
artifacts/results/m12_2/, artifacts/gates/ and reports/. Experimental prototype; no operational claim.
"""
import copy
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier

sys.path.insert(0, os.path.abspath("."))

from src.iot.health.node_health import evaluate_node_health  # noqa: E402
from src.iot.quality.qc_checks import apply_qc  # noqa: E402
from src.iot.quality.thresholds import PLACEHOLDER_UNCALIBRATED  # noqa: E402

OUT = "results/m12_2"
P = "m12_2_"
RAW = "data/raw/iot_physical"
PLAN = "artifacts/decisions/m12_2_plan.md"
INPUTS = {
    "Node1": ("Processed_Node1.csv", "3745f1001e43964e5c647a549e5ad88600800c19d38734bc3829c07901a0091c"),
    "Node2": ("Processed_Node2.csv", "db04ec1d0055d5898624c54d921b5f0fe6f518e546844fc7919f1b72d6ec4b43"),
    "P0": ("Node1_Detected_Anomalies.csv", "e03f69517baa7fc715fe095f7e04be5b4f9e731386e8f87f286524ab226ae855"),
}
SEEDS = [17, 29, 41, 53, 67]
SEL_SEEDS, EVAL_SEEDS = [17, 29], [41, 53, 67]
DIRECTIONS = {"A": ("Node1", "Node2"), "B": ("Node2", "Node1")}
GRID = pd.Timedelta(minutes=10)
TZ_LOCAL = "Asia/Bangkok"  # D-1
SENSORS = ["Soil20cm", "Soil40cm", "Soil60cm", "Temperature", "Humidity"]
SOIL = SENSORS[:3]
NUMERIC = ["Rotation X", "Rotation Y", "Rotation Z", "Acceleration X", "Acceleration Y", "Acceleration Z",
           "Raindrop", "Vibration", "Soil20cm", "Soil40cm", "Soil60cm", "Temperature", "Humidity"]
ROT = ["Rotation X", "Rotation Y", "Rotation Z"]
PHYS = {"Soil20cm": (0, 100), "Soil40cm": (0, 100), "Soil60cm": (0, 100), "Temperature": (-10, 60), "Humidity": (0, 100)}
QC_SENSOR = {s: ("soil_moisture" if s in SOIL else s.lower()) for s in SENSORS}
QC_SCALE = {s: (0.01 if s in SOIL else 1.0) for s in SENSORS}  # R2: soil % -> fraction
M0_SENSORS = SOIL + ["Temperature"]  # humidity has no placeholder limits
FAULT_LEVELS = {
    "SPIKE": [5, 10, 20],
    "STUCK": [pd.Timedelta(hours=1), pd.Timedelta(hours=3), pd.Timedelta(hours=12)],
    "DRIFT": [5, 10, 20],
    "MISSING": [pd.Timedelta(minutes=30), pd.Timedelta(hours=2), pd.Timedelta(hours=12)],
    "ZERO": [pd.Timedelta(minutes=10), pd.Timedelta(hours=1)],
}
N_EVENTS, GAP_BINS, DRIFT_BINS = 20, 36, 144  # 20 events, >= 6 h apart, drift over 24 h
REAL_FAULT = ("FAULT_STARTUP", "FAULT_ZERO")
METHODS_CELL = ["M0", "M1", "M3", "M4"]
LOG = []


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def level_str(v):
    if isinstance(v, pd.Timedelta):
        m = int(v / pd.Timedelta(minutes=1))
        return f"{m // 60}h" if m % 60 == 0 else f"{m}min"
    return str(v)


# ----------------------------------------------------------------------------- data and labels
def load_native(node):
    df = pd.read_csv(os.path.join(RAW, INPUTS[node][0]))
    ts = pd.to_datetime(df["Date"]).dt.tz_localize(TZ_LOCAL).dt.tz_convert("UTC")
    df = df.assign(ts=ts).sort_values("ts", kind="mergesort").drop_duplicates("ts").reset_index(drop=True)
    for c in NUMERIC:
        df[c] = df[c].astype(float)
    return df


def native_labels(df):
    """L1-L3 on native rows (plan section 2). Returns per-sensor label frame and row transient flag."""
    dt = df["ts"].diff()
    session_start = df["ts"].where(dt.isna() | (dt > pd.Timedelta(hours=1))).ffill()
    startup = (df["ts"] - session_start) < pd.Timedelta(minutes=60)
    lab = pd.DataFrame(index=df.index)
    for s in SENSORS:
        v = df[s]
        out = np.full(len(df), "CLEAN", dtype=object)
        if s in SOIL:
            out[(v == 100).to_numpy()] = "AMBIGUOUS_100"
            out[((v == 0) & ~startup).to_numpy()] = "FAULT_ZERO"
            out[((v == 0) & startup).to_numpy()] = "FAULT_STARTUP"
        else:
            out[(v == 0).to_numpy()] = "FAULT_ZERO"
        lab[s] = out
    jump = (df[ROT].diff().abs() > 10).any(axis=1)
    transient = (startup & jump).to_numpy()
    return lab, transient, startup.to_numpy()


def to_grid(df, lab, transient):
    """R1: 10-minute UTC grid, last row per bin, empty bin -> NaN + FAULT_GAP."""
    b = df["ts"].dt.floor(GRID)
    last = df.groupby(b, sort=True).tail(1).index
    idx = pd.date_range(b.iloc[0], b.iloc[-1], freq=GRID)
    g = df.loc[last, NUMERIC].set_axis(b.loc[last].to_numpy()).reindex(idx)
    gl = lab.loc[last].set_axis(b.loc[last].to_numpy()).reindex(idx).fillna("FAULT_GAP")
    rain_bin = df.groupby(b)["Raindrop"].max().reindex(idx).fillna(0)
    rain = (rain_bin > 0).astype(int).rolling(7, min_periods=1).max().astype(bool).to_numpy()  # bin or 1 h before
    tr = pd.Series(transient, index=b).groupby(level=0).any().reindex(idx).fillna(False).to_numpy(dtype=bool)
    tr_last = pd.Series(transient[last], index=b.loc[last].to_numpy()).reindex(idx).fillna(False).to_numpy(dtype=bool)
    return g, gl, rain, tr_last, tr


def sensor_scale(g, gl):
    """R3: s = 1.4826 * MAD of one-step differences on CLEAN cells; quantum 1 if 0."""
    s = {}
    for c in SENSORS:
        ok = (gl[c] == "CLEAN") & (gl[c].shift() == "CLEAN")
        d = g[c].diff()[ok].dropna()
        mad = 1.4826 * np.median(np.abs(d - np.median(d))) if len(d) else 0.0
        s[c] = float(mad) if mad > 0 else 1.0
    return s


# ----------------------------------------------------------------------------- fault injection
def clean_runs_mask(lab_col):
    return (lab_col == "CLEAN").to_numpy()


def inject(g, gl, scale, node, seed, ftype, level):
    """D2: one copy per (node, seed, type, level); 5 sensors injected independently."""
    rng = np.random.default_rng([seed, SENSORS.index("Soil20cm"), list(FAULT_LEVELS).index(ftype),
                                 FAULT_LEVELS[ftype].index(level)])
    vals = g[SENSORS].to_numpy(dtype=float).copy()
    ftruth = np.zeros(vals.shape, dtype=bool)
    events = []
    n = len(g)
    if ftype == "SPIKE":
        L = 1
    elif ftype == "DRIFT":
        L = DRIFT_BINS
    else:
        L = int(level / GRID)
    for j, c in enumerate(SENSORS):
        clean = clean_runs_mask(gl[c])
        cs = np.concatenate([[0], np.cumsum(clean)])
        win_clean = (cs[L:] - cs[:-L]) == L  # window [i, i+L) fully clean
        free = np.ones(n, dtype=bool)
        placed = 0
        for _ in range(N_EVENTS):
            fs = np.concatenate([[0], np.cumsum(free)])
            cand = np.flatnonzero(win_clean & ((fs[L:] - fs[:-L]) == L))
            if len(cand) == 0:
                break
            i0 = int(rng.choice(cand))
            seg = slice(i0, i0 + L)
            orig = vals[seg, j].copy()
            lo, hi = PHYS[c]
            if ftype == "SPIKE":
                sign = rng.choice([-1.0, 1.0])
                vals[seg, j] = np.clip(orig + sign * level * scale[c], lo, hi)
                mask = np.ones(L, dtype=bool)
            elif ftype == "STUCK":
                vals[seg, j] = orig[0]
                mask = np.ones(L, dtype=bool)
            elif ftype == "DRIFT":
                off = np.arange(1, L + 1) * (level / L)
                vals[seg, j] = orig + off
                mask = off >= 1.0
            elif ftype == "MISSING":
                vals[seg, j] = np.nan
                mask = np.ones(L, dtype=bool)
            elif ftype == "ZERO":
                vals[seg, j] = 0.0
                mask = np.ones(L, dtype=bool)
            ftruth[seg, j] = mask
            unchanged = int(np.sum((vals[seg, j] == orig) & mask))
            events.append({"node": node, "seed": seed, "fault_type": ftype, "level": level_str(level), "sensor": c,
                           "event_id": placed, "start": g.index[i0 + int(np.argmax(mask))], "start_idx": i0 + int(np.argmax(mask)),
                           "end_idx": i0 + L - 1, "n_cells": int(mask.sum()), "n_cells_value_unchanged": unchanged})
            free[max(0, i0 - GAP_BINS):i0 + L + GAP_BINS] = False
            placed += 1
    gi = g.copy()
    gi[SENSORS] = vals
    return gi, ftruth, events


# ----------------------------------------------------------------------------- methods
def long_frame(g, prov, sensors):
    parts = []
    for c in sensors:
        parts.append(pd.DataFrame({"node_id": "N", "sensor": QC_SENSOR[c] + "|" + c, "timestamp": g.index,
                                   "value": g[c].to_numpy(dtype=float) * QC_SCALE[c], "provenance": prov}))
    return pd.concat(parts, ignore_index=True)


def qc_thresholds(per_sensor):
    """per_sensor: {sensor: {"min","max","max_roc","stuck_window"}} -> dict per apply_qc (one call per stuck window)."""
    th = copy.deepcopy(PLACEHOLDER_UNCALIBRATED)
    th["status"] = "TUNED_THIRD_PARTY_m12_2"
    th["sensor_limits"] = {QC_SENSOR[c] + "|" + c: {k: per_sensor[c][k] for k in ("min", "max", "max_roc")} for c in per_sensor}
    return th


def run_qc(g, prov, per_sensor, with_health=False):
    """Returns flags (bins x sensors bool, NaN-col for sensors not given), and health frame if asked."""
    flags = np.zeros((len(g), len(SENSORS)), dtype=bool)
    qflag = np.full((len(g), len(SENSORS)), "", dtype=object)
    health = np.full((len(g), len(SENSORS)), "", dtype=object)
    by_window = {}
    for c, p in per_sensor.items():
        by_window.setdefault(p["stuck_window"], {})[c] = p
    for w, group in by_window.items():
        th = qc_thresholds(group)
        th["stuck_window"] = w
        lf = long_frame(g, prov, list(group))
        q = apply_qc(lf, sampling_period=GRID, thresholds=th)
        if with_health:
            q = evaluate_node_health(q, sampling_period=GRID, thresholds=th)
        for c in group:
            sub = q[q["sensor"] == QC_SENSOR[c] + "|" + c].sort_values("timestamp")
            j = SENSORS.index(c)
            qflag[:, j] = sub["quality_flag"].to_numpy()
            flags[:, j] = qflag[:, j] != "VALID"
            if with_health:
                health[:, j] = sub["health_state"].to_numpy()
    return flags, qflag, health


def m0_params():
    pl = PLACEHOLDER_UNCALIBRATED["sensor_limits"]
    out = {}
    for c in M0_SENSORS:
        lim = pl["soil_moisture"] if c in SOIL else pl["temperature"]
        out[c] = {"min": lim["min"], "max": lim["max"], "max_roc": lim["max_roc"], "stuck_window": PLACEHOLDER_UNCALIBRATED["stuck_window"]}
    return out


def m1_grid(g, gl):
    """R5 M1 grid per sensor, in QC units."""
    grids = {}
    for c in SENSORS:
        ok = (gl[c] == "CLEAN") & (gl[c].shift() == "CLEAN")
        d = (g[c].diff()[ok].dropna().abs() * QC_SCALE[c]).to_numpy()
        rocs = sorted({float(np.quantile(d, q)) * 1.1 for q in (0.99, 0.995, 0.999, 1.0)})
        rocs = [r if r > 0 else 1e-9 for r in rocs]
        lo, hi = PHYS[c]
        mins = [lo * QC_SCALE[c], (lo + 1) * QC_SCALE[c]]
        combos = []
        for r in rocs:
            for w in (30, 60, 120, 180):
                for mn in mins:
                    combos.append({"min": mn, "max": hi * QC_SCALE[c], "max_roc": r, "stuck_window": pd.Timedelta(minutes=w)})
        grids[c] = combos
    return grids


def zscore_flags(g, z):
    out = np.zeros((len(g), len(SENSORS)), dtype=bool)
    for j, c in enumerate(SENSORS):
        x = g[c]
        prev = x.shift(1)
        med = prev.rolling(36, min_periods=18).median()
        mad = prev.rolling(36, min_periods=18).apply(lambda a: np.nanmedian(np.abs(a - np.nanmedian(a))), raw=True) * 1.4826
        dev = (x - med).abs()
        with np.errstate(divide="ignore", invalid="ignore"):
            zz = np.where(mad > 0, dev / mad, np.where(dev > 0, np.inf, 0.0))
        f = (zz > z) & med.notna().to_numpy()
        out[:, j] = f | x.isna().to_numpy()
    return out


def rf_features(g, scale):
    feats = []
    for j, c in enumerate(SENSORS):
        x = g[c]
        s = scale[c]
        prev = x.shift(1)
        lo, hi = PHYS[c]
        run_id = (x != x.shift()).cumsum()
        runlen = x.groupby(run_id).cumcount() + 1
        f = pd.DataFrame({
            "x_rel": x / (hi - lo),
            "d1": (x - prev) / s,
            "dev_med6h": (x - prev.rolling(36, min_periods=6).median()).abs() / s,
            "std1h": prev.rolling(6, min_periods=3).std() / s,
            "runlen": runlen.where(x.notna()),
            "is_nan": x.isna().astype(float),
            "is_zero": (x == 0).astype(float),
            "is_upper": (x == hi).astype(float),
        })
        for k in SENSORS:
            f["s_" + k] = float(k == c)
        feats.append(f.to_numpy(dtype=float))
    F = np.stack(feats, axis=1)  # bins x sensors x features
    return np.nan_to_num(F, nan=-999.0, posinf=-999.0, neginf=-999.0)


# ----------------------------------------------------------------------------- scoring helpers
def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else np.nan
    r = tp / (tp + fn) if tp + fn else np.nan
    f = 2 * p * r / (p + r) if (tp + fp) and (tp + fn) and (p + r) > 0 else 0.0 if (tp + fn) else np.nan
    return p, r, f


def cell_sets(gl, ftruth=None):
    """D3. Returns pos, neg masks (bins x sensors). Injected copy: pos = injected; REAL copy: pos = L1+L2."""
    labs = gl[SENSORS].to_numpy(dtype=object)
    clean = labs == "CLEAN"
    if ftruth is not None:
        return ftruth & clean, clean & ~ftruth
    return np.isin(labs, REAL_FAULT), clean


def row_sets(pos, neg, transient=None):
    rp = pos.any(axis=1)
    if transient is not None:
        rp = rp | transient
    rn = neg.all(axis=1) & ~rp
    return rp, rn


# ----------------------------------------------------------------------------- main
def main():
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    gates = []
    plan_commit = subprocess.run(["git", "log", "-1", "--format=%h", "--", PLAN], capture_output=True, text=True).stdout.strip()
    log(f"m12_2 start; plan commit {plan_commit}")

    # G1
    obs = {k: sha256(os.path.join(RAW, f)) for k, (f, _) in INPUTS.items()}
    g1 = all(obs[k] == h for k, (_, h) in INPUTS.items())
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if g1 else "FAIL", "observed": obs,
                  "expected": {k: h for k, (_, h) in INPUTS.items()}})
    if not g1:
        raise SystemExit("G1 FAIL: input SHA256 mismatch")

    nodes = {}
    label_rows = []
    for node in ("Node1", "Node2"):
        df = load_native(node)
        lab, transient, startup = native_labels(df)
        g, gl, rain, tr_last, tr_any = to_grid(df, lab, transient)
        scale = sensor_scale(g, gl)
        nodes[node] = {"df": df, "lab": lab, "transient": transient, "g": g, "gl": gl, "rain": rain, "tr": tr_any, "scale": scale}
        for c in SENSORS:
            for where, series in (("native", lab[c]), ("grid", gl[c])):
                for k, v in series.value_counts().items():
                    label_rows.append({"node": node, "level": where, "sensor": c, "label": k, "n": int(v)})
        label_rows.append({"node": node, "level": "native", "sensor": "ROW", "label": "ROW_STARTUP_TRANSIENT", "n": int(transient.sum())})
        label_rows.append({"node": node, "level": "grid", "sensor": "ROW", "label": "ROW_STARTUP_TRANSIENT", "n": int(tr_any.sum())})
        label_rows.append({"node": node, "level": "grid", "sensor": "ROW", "label": "BINS_TOTAL", "n": len(g)})
        label_rows.append({"node": node, "level": "grid", "sensor": "ROW", "label": "BINS_RAIN", "n": int(rain.sum())})
        log(f"{node}: native {len(df)} rows, grid {len(g)} bins ({len(g) / 144:.1f} days), scale {scale}")
    write_csv(pd.DataFrame(label_rows), "label_counts.csv")

    # Injection (+ G2 reproducibility)
    copies = {}
    events_all = []
    g2_ok = True
    for node in nodes:
        nd = nodes[node]
        for seed in SEEDS:
            for ftype, levels in FAULT_LEVELS.items():
                for level in levels:
                    gi, ft, ev = inject(nd["g"], nd["gl"], nd["scale"], node, seed, ftype, level)
                    gi2, ft2, _ = inject(nd["g"], nd["gl"], nd["scale"], node, seed, ftype, level)
                    same = np.array_equal(gi[SENSORS].to_numpy(), gi2[SENSORS].to_numpy(), equal_nan=True) and np.array_equal(ft, ft2)
                    g2_ok &= bool(same)
                    copies[(node, seed, ftype, level_str(level))] = (gi, ft, ev)
                    events_all.extend(ev)
    ev_df = pd.DataFrame(events_all)
    ev_df.to_parquet(os.path.join(OUT, P + "injected_faults.parquet"), index=False)
    gates.append({"gate_id": "G2_INJECTION_REPRODUCIBLE", "status": "PASS" if g2_ok else "FAIL",
                  "observed": f"{len(copies)} copies regenerated, identical={g2_ok}"})
    log(f"injection: {len(copies)} copies, {len(ev_df)} events")
    placed = ev_df.groupby(["node", "seed", "fault_type", "level", "sensor"]).size().reset_index(name="n_events")
    write_csv(placed, "events_placed.csv")

    type_keys = [(ft, level_str(lv)) for ft, lvs in FAULT_LEVELS.items() for lv in lvs]

    # ---------------- selection (per direction) -> write thresholds before evaluation (G5)
    selected = {}
    for dname, (sel_node, ev_node) in DIRECTIONS.items():
        nd = nodes[sel_node]
        g, gl = nd["g"], nd["gl"]
        days = len(g) / 144
        sel_copies = [(seed, ft, lv) for seed in SEL_SEEDS for ft, lv in type_keys]
        real_pos, real_neg = cell_sets(gl)
        gap = (gl[SENSORS].to_numpy(dtype=object) == "FAULT_GAP")

        def score_cfg(flag_fn):
            """flag_fn(gcopy, prov) -> bins x sensors bool. Returns per-sensor macro-F1 and false alarms/day."""
            comp = {c: {} for c in SENSORS}
            for seed, ft, lv in sel_copies:
                gi, ftr, _ = copies[(sel_node, seed, ft, lv)]
                fl = flag_fn(gi, "SIMULATED_SENSOR")
                pos, neg = cell_sets(gl, ftr)
                for j, c in enumerate(SENSORS):
                    comp[c].setdefault(ft, [0, 0, 0])
                    a = comp[c][ft]
                    a[0] += int((fl[:, j] & pos[:, j]).sum()); a[1] += int((fl[:, j] & neg[:, j]).sum()); a[2] += int((~fl[:, j] & pos[:, j]).sum())
            fl = flag_fn(g, "THIRD_PARTY_SENSOR")
            out = {}
            for j, c in enumerate(SENSORS):
                fs = [prf(*comp[c][ft])[2] for ft in FAULT_LEVELS]
                for pos_m in (real_pos, gap):
                    tp = int((fl[:, j] & pos_m[:, j]).sum()); fp = int((fl[:, j] & real_neg[:, j]).sum()); fn = int((~fl[:, j] & pos_m[:, j]).sum())
                    fs.append(prf(tp, fp, fn)[2])
                fa = int((fl[:, j] & real_neg[:, j]).sum()) / days
                out[c] = (float(np.nanmean(fs)), fa)
            return out

        # M1
        grids = m1_grid(g, gl)
        n_cfg = max(len(v) for v in grids.values())
        best = {}
        for k in range(n_cfg):
            per = {c: grids[c][k] for c in SENSORS if k < len(grids[c])}
            res = score_cfg(lambda gg, prov, per=per: run_qc(gg, prov, per)[0])
            for c, (mf1, fa) in res.items():
                if c not in per:  # grids differ in length when roc quantiles coincide
                    continue
                key = (mf1, -fa, per[c]["stuck_window"])
                if c not in best or key > best[c][0]:
                    best[c] = (key, per[c])
        m1 = {c: best[c][1] for c in SENSORS}
        # M3
        bestz = {}
        for z in (3, 4, 5, 6):
            res = score_cfg(lambda gg, prov, z=z: zscore_flags(gg, z))
            for c, (mf1, fa) in res.items():
                key = (mf1, -fa, -z)
                if c not in bestz or key > bestz[c][0]:
                    bestz[c] = (key, z)
        m3 = {c: bestz[c][1] for c in SENSORS}
        # M4 training
        Xs, ys = [], []
        for seed, ft, lv in sel_copies:
            gi, ftr, _ = copies[(sel_node, seed, ft, lv)]
            pos, neg = cell_sets(gl, ftr)
            pos = pos | real_pos | gap
            F = rf_features(gi, nd["scale"])
            m = pos | neg
            Xs.append(F[m]); ys.append(pos[m])
        X, y = np.concatenate(Xs), np.concatenate(ys)
        rf = RandomForestClassifier(n_estimators=200, min_samples_leaf=5, class_weight="balanced_subsample", random_state=17, n_jobs=-1)
        rf.fit(X, y)
        selected[dname] = {"selection_node": sel_node, "evaluation_node": ev_node,
                           "M1": {c: {"min": p["min"], "max": p["max"], "max_roc": p["max_roc"], "stuck_window_min": int(p["stuck_window"] / pd.Timedelta(minutes=1)),
                                      "selection_macro_f1": best[c][0][0], "selection_false_alarms_per_day": -best[c][0][1]} for c, p in m1.items()},
                           "M3": {c: {"z": z, "selection_macro_f1": bestz[c][0][0]} for c, z in m3.items()},
                           "M4": {"n_train_cells": int(len(y)), "n_pos": int(y.sum()), "rf_feature_count": int(X.shape[1])},
                           "_rf": rf, "_m1": m1, "_m3": m3}
        log(f"direction {dname}: thresholds selected on {sel_node}: M1 {selected[dname]['M1']} M3 {m3}")
    sel_json = {d: {k: v for k, v in s.items() if not k.startswith("_")} for d, s in selected.items()}
    sel_json["status"] = "TUNED_THIRD_PARTY_m12_2 (not lab thresholds)"
    write_text(os.path.join(OUT, P + "selected_thresholds.json"), json.dumps(sel_json, indent=2, default=str) + "\n")
    t_sel = time.time()
    log("selected thresholds written (G5 checkpoint); evaluation starts")

    # ---------------- evaluation
    cell_rows, row_rows, event_rows, fa_rows, health_rows, amb_rows = [], [], [], [], [], []
    m0 = m0_params()
    for dname, (sel_node, ev_node) in DIRECTIONS.items():
        S = selected[dname]
        nd = nodes[ev_node]
        g, gl, rain, tr = nd["g"], nd["gl"], nd["rain"], nd["tr"]
        days = len(g) / 144
        labs = gl[SENSORS].to_numpy(dtype=object)
        sel_g = nodes[sel_node]["g"]
        for seed in EVAL_SEEDS:
            iso = IsolationForest(n_estimators=100, contamination=175 / 17410, random_state=seed)
            iso.fit(sel_g[NUMERIC].dropna().to_numpy())

            def flags_all(gg, prov, health=False):
                out = {}
                f0, _, h0 = run_qc(gg, prov, m0, with_health=health)
                f0[:, SENSORS.index("Humidity")] = False
                out["M0"] = f0
                f1, _, h1 = run_qc(gg, prov, S["_m1"], with_health=health)
                out["M1"] = f1
                zf = np.zeros_like(f1)
                for z in sorted(set(S["_m3"].values())):
                    fz = zscore_flags(gg, z)
                    for j, c in enumerate(SENSORS):
                        if S["_m3"][c] == z:
                            zf[:, j] = fz[:, j]
                out["M3"] = zf
                out["M4"] = S["_rf"].predict_proba(rf_features(gg, nd["scale"]).reshape(-1, rf_features(gg, nd["scale"]).shape[2]))[:, 1].reshape(len(gg), len(SENSORS)) >= 0.5
                xr = gg[NUMERIC].to_numpy(dtype=float)
                nan_row = np.isnan(xr).any(axis=1)
                rowf = np.ones(len(gg), dtype=bool)
                ok = ~nan_row
                rowf[ok] = iso.predict(xr[ok]) == -1
                out["M2_row"] = rowf
                return out, (h0, h1)

            # REAL copy (uninjected)
            fl, (h0, h1) = flags_all(g, "THIRD_PARTY_SENSOR", health=True)
            pos, neg = cell_sets(gl)
            gap = labs == "FAULT_GAP"
            amb = labs == "AMBIGUOUS_100"
            for m in METHODS_CELL:
                for comp, pm in (("REAL_L1L2", pos), ("REAL_L4_GAP", gap)):
                    sens = M0_SENSORS if m == "M0" else SENSORS
                    for c in sens + ["ALL"]:
                        js = [SENSORS.index(c)] if c != "ALL" else [SENSORS.index(k) for k in sens]
                        f, pp, nn = fl[m][:, js], pm[:, js], neg[:, js]
                        tp, fp, fn = int((f & pp).sum()), int((f & nn).sum()), int((~f & pp).sum())
                        pr, rc, f1 = prf(tp, fp, fn)
                        cell_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": m, "component": comp, "level": "", "sensor": c,
                                          "tp": tp, "fp": fp, "fn": fn, "precision": pr, "recall": rc, "f1": f1})
                for c in (M0_SENSORS if m == "M0" else SENSORS):
                    j = SENSORS.index(c)
                    for rname, rm in (("rain", rain), ("no_rain", ~rain)):
                        nd_days = rm.sum() / 144
                        fa_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": m, "unit": "cell", "sensor": c, "period": rname,
                                        "false_flags": int((fl[m][:, j] & neg[:, j] & rm).sum()), "clean_cells": int((neg[:, j] & rm).sum()),
                                        "days": nd_days, "false_flags_per_day": int((fl[m][:, j] & neg[:, j] & rm).sum()) / nd_days if nd_days else np.nan})
                    amb_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": m, "sensor": c,
                                     "ambiguous_cells": int(amb[:, j].sum()), "flagged": int((fl[m][:, j] & amb[:, j]).sum())})
            rp, rn = row_sets(pos | gap, neg, tr)
            amb_row = amb.any(axis=1)
            for m in METHODS_CELL + ["M2"]:
                rf_ = fl["M2_row"] if m == "M2" else fl[m].any(axis=1)
                tp, fp, fn = int((rf_ & rp).sum()), int((rf_ & rn).sum()), int((~rf_ & rp).sum())
                pr, rc, f1 = prf(tp, fp, fn)
                row_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": m, "component": "REAL", "level": "",
                                 "tp": tp, "fp": fp, "fn": fn, "precision": pr, "recall": rc, "f1": f1})
                for rname, rm in (("rain", rain), ("no_rain", ~rain)):
                    nd_days = rm.sum() / 144
                    fa_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": m, "unit": "row", "sensor": "ROW", "period": rname,
                                    "false_flags": int((rf_ & rn & rm).sum()), "clean_cells": int((rn & rm).sum()), "days": nd_days,
                                    "false_flags_per_day": int((rf_ & rn & rm).sum()) / nd_days if nd_days else np.nan})
                if m == "M2":
                    amb_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": "M2", "sensor": "ROW",
                                     "ambiguous_cells": int(amb_row.sum()), "flagged": int((rf_ & amb_row).sum())})
            for hm, H in (("M0", h0), ("M1", h1)):
                for c in (M0_SENSORS if hm == "M0" else SENSORS):
                    j = SENSORS.index(c)
                    hs = H[:, j]
                    entry = (hs == "FAILED") & np.concatenate([[True], hs[:-1] != "FAILED"])
                    health_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": hm, "sensor": c, "fault_type": "REAL_CLEAN",
                                        "level": "", "n_events": np.nan, "events_reaching_failed": np.nan, "median_time_to_failed_min": np.nan,
                                        "failed_entries_on_clean_per_day": int((entry & neg[:, j]).sum()) / days})

            # injected copies
            for ft, lv in type_keys:
                gi, ftr, ev = copies[(ev_node, seed, ft, lv)]
                fl, (h0, h1) = flags_all(gi, "SIMULATED_SENSOR", health=ft in ("STUCK", "MISSING"))
                pos, neg = cell_sets(gl, ftr)
                for m in METHODS_CELL:
                    sens = M0_SENSORS if m == "M0" else SENSORS
                    for c in sens + ["ALL"]:
                        js = [SENSORS.index(c)] if c != "ALL" else [SENSORS.index(k) for k in sens]
                        f, pp, nn = fl[m][:, js], pos[:, js], neg[:, js]
                        tp, fp, fn = int((f & pp).sum()), int((f & nn).sum()), int((~f & pp).sum())
                        pr, rc, f1 = prf(tp, fp, fn)
                        cell_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": m, "component": ft, "level": lv, "sensor": c,
                                          "tp": tp, "fp": fp, "fn": fn, "precision": pr, "recall": rc, "f1": f1})
                rp, rn = row_sets(pos, neg)
                for m in METHODS_CELL + ["M2"]:
                    rf_ = fl["M2_row"] if m == "M2" else fl[m].any(axis=1)
                    tp, fp, fn = int((rf_ & rp).sum()), int((rf_ & rn).sum()), int((~rf_ & rp).sum())
                    pr, rc, f1 = prf(tp, fp, fn)
                    row_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": m, "component": ft, "level": lv,
                                     "tp": tp, "fp": fp, "fn": fn, "precision": pr, "recall": rc, "f1": f1})
                for e in ev:
                    j = SENSORS.index(e["sensor"])
                    a, b = e["start_idx"], e["end_idx"] + 1
                    for m in METHODS_CELL + ["M2"]:
                        if m == "M0" and e["sensor"] not in M0_SENSORS:
                            continue
                        f = fl["M2_row"][a:b] if m == "M2" else fl[m][a:b, j]
                        hit = bool(f.any())
                        event_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": m, "fault_type": ft, "level": lv,
                                           "sensor": e["sensor"], "event_id": e["event_id"], "detected": hit,
                                           "latency_min": int(np.argmax(f)) * 10 if hit else np.nan})
                if ft in ("STUCK", "MISSING"):
                    for hm, H in (("M0", h0), ("M1", h1)):
                        for c in (M0_SENSORS if hm == "M0" else SENSORS):
                            j = SENSORS.index(c)
                            tt = []
                            for e in ev:
                                if e["sensor"] != c:
                                    continue
                                hs = H[e["start_idx"]:e["end_idx"] + 1, j]
                                tt.append(int(np.argmax(hs == "FAILED")) * 10 if (hs == "FAILED").any() else np.nan)
                            tt = np.array(tt, dtype=float)
                            health_rows.append({"direction": dname, "eval_node": ev_node, "seed": seed, "method": hm, "sensor": c, "fault_type": ft, "level": lv,
                                                "n_events": len(tt), "events_reaching_failed": int(np.sum(~np.isnan(tt))),
                                                "median_time_to_failed_min": float(np.nanmedian(tt)) if np.any(~np.isnan(tt)) else np.nan,
                                                "failed_entries_on_clean_per_day": np.nan})
            log(f"direction {dname} seed {seed} evaluated")
    write_csv(pd.DataFrame(cell_rows), "metrics_cell.csv")
    write_csv(pd.DataFrame(row_rows), "metrics_row.csv")
    ev_m = pd.DataFrame(event_rows)
    write_csv(ev_m, "metrics_event_detail.csv")
    ev_sum = ev_m.groupby(["direction", "eval_node", "method", "fault_type", "level"]).agg(
        n_events=("detected", "size"), detected=("detected", "sum"), median_latency_min=("latency_min", "median"),
        p90_latency_min=("latency_min", lambda s: s.quantile(0.9))).reset_index()
    ev_sum["event_recall"] = ev_sum["detected"] / ev_sum["n_events"]
    write_csv(ev_sum, "metrics_event.csv")
    write_csv(pd.DataFrame(fa_rows), "false_alarms.csv")
    write_csv(pd.DataFrame(health_rows), "health.csv")
    amb_df = pd.DataFrame(amb_rows)
    amb_df["share_flagged"] = amb_df["flagged"] / amb_df["ambiguous_cells"].replace(0, np.nan)
    write_csv(amb_df, "ambiguous100.csv")

    # ---------------- IF reproduction and P0 (descriptive)
    df1 = nodes["Node1"]["df"]
    p0 = pd.read_csv(os.path.join(RAW, INPUTS["P0"][0]))
    p0_ts = set(pd.to_datetime(p0["Date"]).dt.tz_localize(TZ_LOCAL).dt.tz_convert("UTC"))
    iso = IsolationForest(n_estimators=100, contamination=175 / 17410, random_state=17).fit(df1[NUMERIC].to_numpy())
    ours = set(df1.loc[iso.predict(df1[NUMERIC].to_numpy()) == -1, "ts"])
    inter = len(ours & p0_ts)
    write_csv(pd.DataFrame([{"published_flags": len(p0_ts), "reproduced_flags": len(ours), "intersection": inter,
                             "jaccard": inter / len(ours | p0_ts) if ours | p0_ts else np.nan}]), "if_reproduction.csv")
    lab1, tr1 = nodes["Node1"]["lab"], nodes["Node1"]["transient"]
    is_p0 = df1["ts"].isin(p0_ts).to_numpy()
    cat = np.where(tr1, "ROW_STARTUP_TRANSIENT",
          np.where(np.isin(lab1[SENSORS].to_numpy(dtype=object), REAL_FAULT).any(axis=1), "REAL_FAULT_L1L2",
          np.where((lab1[SENSORS].to_numpy(dtype=object) == "AMBIGUOUS_100").any(axis=1), "AMBIGUOUS_100_ONLY", "CLEAN")))
    rain1 = (df1["Raindrop"] > 0).to_numpy()
    p0_rows = []
    for k in ("ROW_STARTUP_TRANSIENT", "REAL_FAULT_L1L2", "AMBIGUOUS_100_ONLY", "CLEAN"):
        for rname, rm in (("raindrop_gt0", rain1), ("raindrop_0", ~rain1)):
            msk = (cat == k) & rm
            p0_rows.append({"category": k, "rain": rname, "rows_total": int(msk.sum()), "rows_flagged_by_P0": int((msk & is_p0).sum())})
    write_csv(pd.DataFrame(p0_rows), "p0_original_flags.csv")
    log(f"IF reproduction: published {len(p0_ts)}, ours {len(ours)}, intersection {inter}")

    # ---------------- gates G3, G4, G5
    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    write_text(os.path.join(OUT, P + "pytest_log.txt"), py.stdout[-4000:] + "\n--- smoke ---\n" + sm.stdout[-2000:] + sm.stderr[-2000:])
    gates.append({"gate_id": "G3_PYTEST_AND_SMOKE", "status": "PASS" if py.returncode == 0 and sm.returncode == 0 else "FAIL",
                  "observed": f"pytest exit {py.returncode}: {py.stdout.strip().splitlines()[-1] if py.stdout.strip() else ''}; smoke exit {sm.returncode}"})
    diff = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.splitlines()
    th_changed = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "src/iot/quality/thresholds.py"]).returncode != 0
    unexpected = [l for l in diff if "m12_2" not in l]
    gates.append({"gate_id": "G4_ONLY_NEW_M12_2_FILES", "status": "PASS" if not unexpected and not th_changed else "FAIL",
                  "observed": {"unexpected_changes": unexpected, "thresholds_py_changed": th_changed}})
    sel_idx = next(i for i, l in enumerate(LOG) if "selected thresholds written" in l)
    eval_idx = next(i for i, l in enumerate(LOG) if "evaluated" in l)
    gates.append({"gate_id": "G5_THRESHOLDS_WRITTEN_BEFORE_EVAL", "status": "PASS" if sel_idx < eval_idx else "FAIL",
                  "observed": f"log line {sel_idx} (selection written) < log line {eval_idx} (first evaluation)"})
    overall = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"), json.dumps({"task": "m12_2", "overall_status": overall, "plan_commit": plan_commit,
               "gates": gates}, indent=2, default=str) + "\n")

    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "pyarrow")},
           "git_head": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
           "runtime_s": round(time.time() - t0, 1), "selection_done_at_s": round(t_sel - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"grid": "10min", "tz_local": TZ_LOCAL, "sensors": SENSORS, "seeds": SEEDS, "selection_seeds": SEL_SEEDS, "evaluation_seeds": EVAL_SEEDS,
           "directions": DIRECTIONS, "fault_levels": {k: [level_str(v) for v in vs] for k, vs in FAULT_LEVELS.items()},
           "n_events": N_EVENTS, "event_gap_bins": GAP_BINS, "drift_bins": DRIFT_BINS, "scales": {n: nodes[n]["scale"] for n in nodes},
           "if": {"n_estimators": 100, "contamination": 175 / 17410}, "rf": {"n_estimators": 200, "min_samples_leaf": 5, "class_weight": "balanced_subsample", "random_state": 17}}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2, default=str) + "\n")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
    log(f"m12_2 done: {overall} in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
