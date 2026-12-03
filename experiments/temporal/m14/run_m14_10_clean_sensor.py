"""m14_10: side branch with a sensor without faults (S1) and a perfect sensor (S0), next to the measured series (M) of m14_7.

Plan: artifacts/decisions/m14_10_plan.md; deviations: artifacts/decisions/m14_10_deviations.md. The main result stays
m14_7 on the measured series. Imported, not copied: m14_7 (context7, score_run, Restored, Strata7, lead_boot,
start_hours, build_table, fit_model, Models7, Checkpoint, runs_of, obs_of) and through it m14_2 - m14_6. Wrapped as m14_7
wrapped node_series: M5.node_series (ctx["level"] picks M, S1 or S0) and M6.make_alarms (the 12 WSR cells of the m14_4
grid). New: draw_parts (sensor.draw with AR(1) and glitches apart), the S1 series, the level tables and verdicts.
Provenance: HYDRUS h, theta, FS SIMULATED; node series of every level SIMULATED_SENSOR (noise ranges THIRD_PARTY_SENSOR);
IMERG rain HISTORICAL_REMOTE_SENSING; probabilities are model output. Truth = FS < 1 of a model, not a real landslide.
Experimental prototype; no operational claim.

Stages (run from the repo root, in this order; a stage that was stopped goes on with the same command):
    python experiments/temporal/m14/run_m14_10_clean_sensor.py dev | train | select | confirm | xai | report | mirror
"""
import argparse
import copy
import dataclasses
import importlib.util
import json
import os
import platform
import shutil
import sys
import time
import types
import warnings
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
from src.iot.simulator import sensor  # noqa: E402
from src.iot.simulator.params import SIM_RANGES  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("run_m14_7_hourly_rain", os.path.join(HERE, "run_m14_7_hourly_rain.py"))
M7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M7)  # its OUT stays results/m14_7: the m14_7 inputs are read through it
M6, M5, M4, M3, M2, M1 = M7.M6, M7.M5, M7.M4, M7.M3, M7.M2, M7.M1
sha256, jdump, log, sha_lf = M5.sha256, M5.jdump, M5.log, M7.sha_lf

OUT, P = "results/m14_10", "m14_10_"
PLAN = "artifacts/decisions/m14_10_plan.md"
DEV = "artifacts/decisions/m14_10_deviations.md"
CODE = [os.path.abspath(__file__), *M7.CODE]
BPH, K_NODES, CELL, WSR, TAU, FEATURES, TOL = M7.BPH, M7.K_NODES, M7.CELL, M7.WSR, M7.TAU, M7.FEATURES, M7.TOL
RAIN3 = ["rain_1h", "rain_24h", "rain_72h"]
LEVELS = ("M", "S1", "S0")
# plan section 2
GRID = [f"WSR_k{k}_r{r}" for k in M3.KAPPA for r in M4.R_MM]  # 12 cells, WSR_k1_r80 = WSR among them
NEW = {"H_S1": ("H7", "S1", M5.SEEDS, FEATURES), "R_S1": ("R7", "S1", (17,), FEATURES),
       "H_S0": ("H7", "S0", M5.SEEDS, FEATURES), "R_S0": ("R7", "S0", (17,), FEATURES), "RR": ("R7", "S0", (17,), RAIN3)}
SELECT_MODELS = {"M": (), "S1": ("H_S1", "R_S1"), "S0": ("H_S0", "R_S0", "RR")}
CONFIRM_MODELS = {"M": ("H7", "R7", "H_S1", "R_S1", "H_S0", "R_S0", "RR"), "S1": ("H_S1", "R_S1", "RR"),
                  "S0": ("H_S0", "R_S0", "RR")}
FAMILY = {"HGB": {"M": "H7", "S1": "H_S1", "S0": "H_S0"}, "RF": {"M": "R7", "S1": "R_S1", "S0": "R_S0"}}
NC = "NO_CANDIDATE"
# plan section 3
CI_BRANCH, CI95, DFA_CI_MAX, L1_MAX = M7.CI_BRANCH, M6.CI95, M7.DFA_CI_MAX, M7.L1_MAX
DFA_MOIST = 0.10
G1_TOL = 1e-9
M7_FILES = ["m14_7_hydrus_obs_train.parquet", "m14_7_hydrus_obs_select.parquet", "m14_7_hydrus_obs_confirm.parquet",
            "m14_7_rain_hourly.parquet", "m14_7_run_status.csv", "m14_7_model_manifest.json", "m14_7_selected.json"]
M7_MIRROR = "artifacts/results/m14_7/m14_7_mirror_manifest.json"
STATEMENT = "Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật."


# ----------------------------------------------------------------------------- files, log, gates
def set_out(out):
    global OUT
    OUT = out
    os.makedirs(OUT, exist_ok=True)
    M5.SEQ.update(n=None, path=os.path.join(OUT, P + "run_log.txt"))
    M7.cut_torn_line(M5.SEQ["path"])


def path(name):
    return os.path.join(OUT, P + name)


def write_json(name, obj):
    M1.write_text(path(name), jdump(obj, indent=2) + "\n")


def read_json(name):
    with open(path(name), encoding="utf-8") as f:
        return json.load(f)


def write_csv(df, name):
    df.to_csv(path(name), index=False, lineterminator="\n")


def set_gate(gid, ok, observed):
    d = read_json("gate_result.json") if os.path.exists(path("gate_result.json")) else {"task": "m14_10", "gates": {}}
    d["gates"][gid] = {"gate_id": gid, "status": "PASS" if ok else "FAIL", "observed": observed}
    write_json("gate_result.json", d)
    log(f"{gid} {'PASS' if ok else 'FAIL'}: {jdump(observed)[:1500]}")
    if not ok:
        raise SystemExit(f"{gid} FAIL: stop, record a deviation, commit, report (plan section 4)")


def require_gates(*gids):
    g = read_json("gate_result.json")["gates"] if os.path.exists(path("gate_result.json")) else {}
    bad = [x for x in gids if g.get(x, {}).get("status") != "PASS"]
    if bad:
        raise SystemExit(f"gates not PASS: {bad}")


class Checkpoint(M7.Checkpoint):
    """m14_7 checkpoint (plan 6a of m14_7) in <out>/m14_10_checkpoint.jsonl."""
    file = property(lambda s: os.path.join(s.out, P + "checkpoint.jsonl"), lambda s, v: None)  # M7 sets m14_7_


def open_stage(stage, total, inputs=()):
    lock = {os.path.basename(p): sha_lf(p) for p in CODE}
    lock["plan"] = sha_lf(PLAN)
    lock |= {p.replace("\\", "/"): sha256(p) for p in inputs}
    cp = Checkpoint(OUT, stage, lock, total)
    if cp.finished:
        raise SystemExit(f"{stage} is already done: one official run")
    return cp


def m7(name):
    return os.path.join(M7.OUT, name)


# ----------------------------------------------------------------------------- sensor levels (plan section 1)
def draw_parts(p, rng, n, nr):
    """src/iot/simulator/sensor.draw, same draws in the same order; returns (SensorDraws, AR(1) (n, 3), glitch (n, 3))
    with noise = AR(1) + glitch."""
    R = SIM_RANGES
    offs = np.tile([p["offset0_20"], p["offset0_40"], p["offset0_60"]], (n, 1))
    n_re = int(rng.integers(R["n_reinstall"][0], R["n_reinstall"][1] + 1))
    re_rows = []
    for _ in range(n_re):
        t0 = int(rng.integers(int(0.1 * n), int(0.9 * n)))
        sel = rng.random(3) < 0.5
        if not sel.any():
            sel[int(rng.integers(0, 3))] = True
        jump = rng.uniform(*R["reinstall_jump"], 3)
        offs[t0:, sel] += jump[sel]
        re_rows.append(f"{t0}:" + "/".join(f"{x:+.1f}" if s else "0" for x, s in zip(jump, sel)))
    p["reinstalls"] = ";".join(re_rows)
    noise, ar, glitch = np.empty((n, 3)), np.empty((n, 3)), np.empty((n, 3))
    for j, d in enumerate(sensor.DEPTHS):
        g = rng.random(n) < p[f"glitch_p_{d}"]
        mag = sensor.GLITCH_MIN + rng.exponential(p[f"glitch_excess_{d}"], n)
        sign = np.where(rng.random(n) < 0.5, -1.0, 1.0)
        dur = rng.geometric(1.0 / nr["glitch_mean_len"], n)
        gl = np.zeros(n)
        for t in np.flatnonzero(g):
            gl[t:t + dur[t]] += sign[t] * mag[t]
        ar[:, j] = sensor.ar1(n, rng, p[f"noise_phi_{d}"], p[f"noise_sigma_{d}"])
        glitch[:, j] = gl
        noise[:, j] = ar[:, j] + gl
    n_st = int(rng.integers(R["n_stuck100_20cm"][0], R["n_stuck100_20cm"][1] + 1))
    stuck = []
    for _ in range(n_st):
        L = int(rng.integers(R["stuck100_len_bins"][0], R["stuck100_len_bins"][1] + 1))
        s = int(rng.integers(0, n - L))
        stuck.append((s, L))
    p["stuck100"] = ";".join(f"{s}:{L}" for s, L in stuck)
    zero = rng.random((n, 3)) < R["p_zero"]
    lost = sensor.ge_lost(n, rng, p["loss_pi_bad"], p["loss_burst_bins"])
    n_out = int(rng.integers(R["n_outage"][0], R["n_outage"][1] + 1))
    outs = []
    for _ in range(n_out):
        L = int(rng.integers(R["outage_len_bins"][0], R["outage_len_bins"][1] + 1))
        s = int(rng.integers(0, n - L))
        lost[s:s + L] = True
        outs.append(f"{s}:{L}")
    p["outages"] = ";".join(outs)
    tilt_noise = sensor.ar1(n, rng, p["tilt_noise_phi"], p["tilt_noise_sigma"])
    t_ar = sensor.ar1(n, rng, R["temp_ar_phi"], R["temp_ar_sigma"])
    h_ar = sensor.ar1(n, rng, R["rh_ar_phi"], R["rh_ar_sigma"])
    su_draw = rng.random(n)
    su_len = rng.integers(R["startup_zero_bins"][0], R["startup_zero_bins"][1] + 1, n)
    p.update(n_reinstall=n_re, n_stuck100=n_st, n_outage=n_out)
    return (sensor.SensorDraws(offs, p["reinstalls"], noise, stuck, zero, lost, p["outages"], tilt_noise, t_ar, h_ar,
                               su_draw, su_len), ar, glitch)


def same_draws(a, b):
    return all(np.array_equal(getattr(a, f.name), getattr(b, f.name)) for f in dataclasses.fields(a))


def s1_series(theta_h, off0, ar):
    """Plan section 1: clip(rint(100 theta + offset0 + AR(1)), 0, 100) up to the HYDRUS stop."""
    theta = np.repeat(100.0 * theta_h, BPH, axis=0)
    return np.clip(np.rint(theta + off0 + ar[:len(theta)]), 0, 100)


def node_levels(seed, k, theta_h, rain_bins, lh, sim, n_full, check=False):
    """M (m14_3 make_node, unchanged) and S1 of one node from the same draws: make_node runs with sensor.draw replaced
    by draw_parts. check: sensor.draw on a copy of (p, rng) gives the same draws, p and rng state (gate G2 i)."""
    box = {}

    def capture(p, rng, n, nr):
        if check:
            p_ref, rng_ref = copy.deepcopy(p), copy.deepcopy(rng)
            ref = sensor.draw(p_ref, rng_ref, n, nr)
        dr, ar, gl = draw_parts(p, rng, n, nr)
        box.update(dr=dr, ar=ar, gl=gl, off0=np.array([p["offset0_20"], p["offset0_40"], p["offset0_60"]]))
        if check:
            box["same"] = {"draws": same_draws(ref, dr), "p": jdump(p_ref) == jdump(p),
                           "rng_state": rng_ref.bit_generator.state == rng.bit_generator.state,
                           "ar_plus_glitch_is_noise": bool(np.array_equal(ar + gl, ref.noise))}
        return dr

    real, M3.sensor = M3.sensor, types.SimpleNamespace(draw=capture, apply=sensor.apply)
    try:
        X, _ = M3.make_node(seed, k, theta_h, rain_bins, lh, sim, n_full)
    finally:
        M3.sensor = real
    return X, s1_series(theta_h, box["off0"], box["ar"]), box


_ns7 = M5.node_series  # m14_7 hourly version


def level_series(t, o, ctx, n_nodes=K_NODES, noiseless=True):
    """ctx["level"]: M = the m14_7 measured nodes, S1 = the same nodes without faults, S0 = the m14_7 noiseless series;
    mode = the level. Without ctx["level"] the m14_7 code path."""
    lv = ctx.get("level")
    if lv is None:
        return _ns7(t, o, ctx, n_nodes, noiseless)
    if lv in ("M", "S0"):
        return [{**s, "mode": lv} for s in _ns7(t, o, ctx, n_nodes if lv == "M" else 0, lv == "S0")]
    th = o[M3.DEPTH_COLS].to_numpy()
    rain_bins = np.repeat(ctx["hourly"][(t["site"], int(t["year"]))] / BPH, BPH)  # as m14_7 node_series_hourly
    lh = M3.local_hour(len(rain_bins))
    out = []
    for k in range(n_nodes):
        seed = M5.node_seed(t, k)
        _, s1, _ = node_levels(seed, k, th, rain_bins, lh, ctx["sim"], len(rain_bins))
        out.append({"mode": "S1", "k": k, "seed": seed, "X": s1})
    return out


M5.node_series = level_series

_make_alarms6 = M6.make_alarms


def make_alarms(spec, noiseless=()):
    """M6.make_alarms plus the WSR cells of the m14_4 grid named in spec (model 'WSR'), on the 60 cm channel."""
    grid = [d for d in spec if d.startswith("WSR_")]
    f6 = _make_alarms6({d: v for d, v in spec.items() if d not in grid}, noiseless)

    def f(s, r72b):
        a = f6(s, r72b)
        if grid:
            g = M4.alarms(s["X"][:, 2], {}, r72b)[0]
            a |= {d: g[d] for d in grid}
        return a
    return f


M6.make_alarms = make_alarms


# ----------------------------------------------------------------------------- models
class Models:
    """H7, R7 of m14_7 (SHA256 of the m14_7 manifest) and the m14_10 models of m14_10_model_manifest.json."""

    def __init__(self, new=True):
        import joblib
        self.m = dict(M7.Models7(h5=False).m)
        self.cols = {n: FEATURES for n in self.m}
        for n, v in (read_json("model_manifest.json")["models"] if new else {}).items():
            for f in v["files"]:
                if sha256(os.path.join(OUT, f["path"])) != f["sha256"]:
                    raise SystemExit(f"model file SHA256 mismatch: {f['path']}")
            self.m[n] = [joblib.load(os.path.join(OUT, f["path"])) for f in v["files"]]
            self.cols[n] = v["features"]

    def check_names(self):
        return {n: all(list(m.feature_names_in_) == self.cols[n] for m in fs) for n, fs in self.m.items()}

    def predict(self, F, names):
        return {n: np.mean([m.predict_proba(F[self.cols[n]])[:, 1] for m in self.m[n]], axis=0)
                for n in names if n in self.m}  # 'WSR' (grid cells) has no model


def fit(name, seed, X, f):
    base, _, _, cols = NEW[name]
    return M7.fit_model(base, seed, X[cols], f)  # H7: M5.fit_hgb; R7: M6.fit_new("RF") on duplicate()


# ----------------------------------------------------------------------------- scoring of one run
def select_spec(lv):
    return {**{d: ("WSR", np.nan) for d in GRID if d != WSR},
            **{f"{n}_t{i:02d}": (n, float(TAU[i])) for n in SELECT_MODELS[lv] for i in range(len(TAU))}}


def confirm_spec(lv, sel):
    w, spec = sel["WSR_star"][lv], {}
    if w != NC and w["detector"] != WSR:
        spec[w["detector"]] = ("WSR", np.nan)
    for n in CONFIRM_MODELS[lv]:
        if sel["tau"][n] != NC:
            spec[n] = (n, sel["tau"][n]["tau"])
    return spec


def score_levels(t, o, ctx, models, specs, rows):
    """{level: (counts, episode rows)} by M7.score_run on the series of each level."""
    out = {lv: M7.score_run(t, o, {**ctx, "level": lv}, models, spec, noiseless=False, rows=rows)
           for lv, spec in specs.items()}
    return {lv: (c, e if rows else None) for lv, (c, e) in out.items()}


def save_levels(cp, split, name, res):
    files = {}
    for lv, (c, e) in res.items():
        rel = f"score/{split}/{name}_{lv}"
        files[rel + ".parquet"] = lambda p, c=c: c.to_parquet(p, index=False)
        if e is not None:
            files[rel + "_ep.parquet"] = lambda p, e=e: e.to_parquet(p, index=False)
    cp.save(name, files)


def restore(split, lv, dets, with_ep):
    def frames():
        for t in M7.runs_of(split).to_dict("records"):
            p = os.path.join(OUT, "score", split, f"{t['name']}_{lv}")
            yield t, pd.read_parquet(p + ".parquet"), pd.read_parquet(p + "_ep.parquet") if with_ep else None
    return M7.Restored(frames(), dets)


# ----------------------------------------------------------------------------- dev (plan sections 4, 5)
def m7_hashes():
    man = json.load(open(M7_MIRROR, encoding="utf-8"))["files"]
    files = M7_FILES + [f"models/{f}" for f in sorted(os.listdir(m7("models")))]
    return {f: sha256(m7(f)) == man[f]["sha256"] for f in files}


def stage_dev():
    import sklearn
    log("dev start (G1 m14_7 inputs and SELECT reproduction at level M, G2 levels, G3 names and SELECT causality, trial "
        "fits; no CONFIRM series is read)")
    # ---- G1
    sha = m7_hashes()
    ver = {"run": sklearn.__version__, "m14_7": M7.read_json("model_manifest.json")["libraries"]["scikit-learn"]}
    models, ctx, sel7 = Models(new=False), M7.context7(), M7.read_json("selected.json")
    spec = {f"{n}_t{v['tau_i']:02d}": (n, v["tau"]) for n, v in sel7["Q14_7a"].items()}
    rs = M7.runs_of("SELECT")
    g1_runs = [M6.DEV_RUN, rs["name"].iloc[0]]
    obs, rep = M7.obs_of("SELECT", g1_runs), {}
    for n in g1_runs:
        t = rs.set_index("name", drop=False).loc[n].to_dict()
        c = score_levels(t, obs[n], ctx, models, {"M": spec}, rows=False)["M"][0]
        ref = pd.read_parquet(m7(f"score/SELECT/{n}.parquet"))
        ref = ref[ref["detector"].isin([WSR, *spec])].reset_index(drop=True)
        cols = ["node_k", *CELL, "detector"]
        num = [*M7.COUNTS, "on_bins"]
        ok = (len(c) == len(ref) and c[cols].equals(ref[cols]) and set(c["mode"]) == {"M"}
              and np.allclose(c[num].to_numpy(float), ref[num].to_numpy(float), atol=G1_TOL, rtol=0, equal_nan=True))
        rep[n] = {"rows": [len(ref), len(c)], "equal": bool(ok), "detectors": [WSR, *spec]}
    names7 = models.check_names()
    set_gate("G1_INPUTS_REPRODUCE", all(sha.values()) and ver["run"] == ver["m14_7"] and all(names7.values())
             and all(v["equal"] for v in rep.values()), {
        "sha256_vs_m14_7_mirror": {"n": len(sha), "mismatch": [k for k, v in sha.items() if not v]}, "sklearn": ver,
        "m14_7_feature_names_21": names7, "select_level_M_equals_m14_7_score_files": {"tol": G1_TOL, **rep}})
    # ---- G2: draws, S1, S0, seeds
    g2_runs = rs.iloc[:4].to_dict("records")
    obs = M7.obs_of("SELECT", [t["name"] for t in g2_runs])
    draws, s1_ok, s0_ok, cross, seeds_eq = [], [], [], [0, 0], []
    for t in g2_runs:
        o = obs[t["name"]]
        th = o[M3.DEPTH_COLS].to_numpy()
        rain_bins = np.repeat(ctx["hourly"][(t["site"], int(t["year"]))] / BPH, BPH)
        lh = M3.local_hour(len(rain_bins))
        lev = {lv: level_series(t, o, {**ctx, "level": lv}) for lv in LEVELS}
        m_ref = _ns7(t, o, ctx, K_NODES, True)
        s0_ok.append(bool(np.array_equal(lev["S0"][0]["X"], m_ref[0]["X"]) and len(lev["S0"]) == 1))
        for k in range(K_NODES):
            seed = M5.node_seed(t, k)
            X, s1, box = node_levels(seed, k, th, rain_bins, lh, ctx["sim"], len(rain_bins), check=True)
            draws.append({"seed": seed, **box["same"]})
            m_ = len(s1)
            indep = np.clip(np.rint(np.repeat(100.0 * th, BPH, axis=0) + box["off0"] + box["ar"][:m_]), 0, 100)
            s1_ok.append(bool(not np.isnan(lev["S1"][k]["X"]).any() and np.array_equal(lev["S1"][k]["X"], indep)
                              and np.array_equal(X, lev["M"][k]["X"], equal_nan=True)
                              and np.array_equal(X, m_ref[k + 1]["X"], equal_nan=True)))
            # where M has no fault, glitch or reinstall jump yet, M = S1 exactly
            clean = ((box["gl"][:m_] == 0) & (box["dr"].offsets[:m_] == box["off0"]) & ~np.isnan(X)
                     & (X != 0) & (X != 100) & (s1 != 0) & (s1 != 100))
            cross[0] += int(clean.sum())
            cross[1] += int((X[clean] != s1[clean]).sum())
            seeds_eq.append(lev["S1"][k]["seed"] == lev["M"][k]["seed"] == seed)
    rsa = pd.read_csv(m7("m14_7_run_status.csv"))
    rsa = rsa[rsa["usable"]]
    new = pd.DataFrame([(t["name"], k, M5.node_seed(t, k)) for t in rsa.to_dict("records") for k in range(K_NODES)],
                       columns=["run", "node_k", "seed_new"])
    m = new.merge(M7.seed_table(), on=["run", "node_k"], how="left")
    diff = m[m["seed"].notna() & (m["seed"] != m["seed_new"])]
    ok_draws = all(all(v for k, v in d.items() if k != "seed") for d in draws)
    set_gate("G2_LEVELS", ok_draws and len(draws) == 20 and all(s1_ok) and all(s0_ok) and cross[1] == 0
             and all(seeds_eq) and diff.empty, {
        "i_draw_parts_equals_sensor_draw": {"n_seeds": len(draws), "all_equal": ok_draws, "seeds": [d["seed"] for d in draws]},
        "ii_s1_no_nan_equals_formula_and_M_unchanged": {"n_nodes": len(s1_ok), "ok": all(s1_ok)},
        "ii_M_equals_S1_on_bins_without_fault_glitch_jump": {"n_bins": cross[0], "n_differ": cross[1]},
        "iii_s0_equals_m14_7_noiseless": {"n_runs": len(s0_ok), "ok": all(s0_ok)},
        "iv_seeds": {"s1_seed_equals_m_seed": all(seeds_eq), "n_compared_with_m14_7_seed_table": int(m["seed"].notna().sum()),
                     "n_differ": len(diff)}, "runs": [t["name"] for t in g2_runs]})
    # ---- G3: names, causality on SELECT (3 S1 nodes, 3 S0 series x 20 h), trial fits on one TRAIN run
    caus = {}
    obs = M7.obs_of("SELECT")
    for lv, n_ser in (("S1", K_NODES), ("S0", 1)):
        items = []
        for j in sorted(np.random.default_rng(M6.BOOT_SEED).choice(len(rs) * n_ser, 3, replace=False)):
            t = rs.iloc[j // n_ser].to_dict()
            s = level_series(t, obs[t["name"]], {**ctx, "level": lv})[j % n_ser]
            items.append((t, obs[t["name"]], s))
        caus[lv] = {**M5.causality_check(items, ctx), "series": [(t["name"], s["k"]) for t, _, s in items]}
    del obs
    tr = pd.read_csv(m7("m14_7_train_episodes_truth.csv")).groupby("run").size().idxmax()
    t = M7.runs_of("TRAIN").set_index("name", drop=False).loc[tr].to_dict()
    o, fits = M7.obs_of("TRAIN", [tr])[tr], {}
    for lv in ("S1", "S0"):
        nodes, lab, *_ = M5.run_rows(t, o, {**ctx, "level": lv})
        X = pd.concat([s["F"][lab["rows"]] for s in nodes], ignore_index=True)
        f = np.concatenate([lab["f24"][lab["rows"]]] * len(nodes))
        for n, (_, lv_, _, cols) in NEW.items():
            if lv_ == lv:
                t0 = time.time()
                mod = fit(n, 17, X, f)
                fits[n] = {"names_equal": list(mod.feature_names_in_) == cols, "n_features": len(cols), "rows": len(X),
                           "fit_s": round(time.time() - t0, 1)}
    man7 = M7.read_json("model_manifest.json")
    set_gate("G3_NAMES_CAUSAL_SELECT", len(FEATURES) == 21 and man7["models"]["R7"]["features"] == FEATURES
             and set(RAIN3) <= set(FEATURES) and all(v["n_changed"] == 0 for v in caus.values())
             and all(v["names_equal"] for v in fits.values()), {
        "features_21": FEATURES, "features_RR": RAIN3, "causality_select": caus, "trial_fits": {"train_run": tr, **fits}})
    write_json("dev_result.json", {"g1_runs": g1_runs, "g2_runs": [t["name"] for t in g2_runs], "train_run": tr,
                                   "fits": fits, "causality": caus})
    write_json("experiment_config.json", {
        "plan": {PLAN: sha_lf(PLAN)}, "m14_7_inputs": {f: sha256(m7(f)) for f in M7_FILES}, "levels": {
            "M": "m14_7 make_node (unchanged)", "S1": "clip(rint(100 theta + offset0 + AR(1)), 0, 100), seeds of M",
            "S0": "m14_7 noiseless (100 theta)"}, "wsr_grid": GRID, "new_models": {n: {
                "formula": b, "train_level": lv, "seeds": list(s), "features": c} for n, (b, lv, s, c) in NEW.items()},
        "fa_ref": sel7["fa_ref"], "h_ref": sel7["h_ref"], "tau_grid": TAU.tolist(), "n_boot": M6.N_BOOT,
        "boot_seed": M6.BOOT_SEED, "ci_branch": CI_BRANCH, "ci95": CI95})
    log("dev done")


# ----------------------------------------------------------------------------- train (plan section 2)
def stage_train():
    import joblib
    require_gates("G1_INPUTS_REPRODUCE", "G2_LEVELS", "G3_NAMES_CAUSAL_SELECT")
    units = [(n, s) for n, (_, _, seeds, _) in NEW.items() for s in seeds]
    cp = open_stage("train", 2 + len(units), [m7(f) for f in ("m14_7_rain_hourly.parquet", "m14_7_run_status.csv",
                                                              "m14_7_hydrus_obs_train.parquet")])
    rs = M7.runs_of("TRAIN")
    for lv in ("S1", "S0"):
        if not cp.done(f"table_{lv}"):
            tab = M7.build_table({**M7.context7(), "level": lv}, rs)
            assert set(tab["split"]) == {"TRAIN"} and ((tab["node_k"] >= 0) == (lv == "S1")).all()
            tab.insert(0, "sensor_level", lv)
            cp.save(f"table_{lv}", {P + f"train_table_{lv}.parquet": lambda p, tab=tab: tab.to_parquet(p, index=False)},
                    rows=len(tab), f24_positive_share=float((tab["f24"] > 0).mean()))
            del tab
    for lv in ("S1", "S0"):
        tab = pd.read_parquet(path(f"train_table_{lv}.parquet"), columns=FEATURES + ["f24"])
        X, f = tab[FEATURES], tab["f24"].to_numpy()
        for n, s in units:
            u = f"{n}_s{s}"
            if NEW[n][1] != lv or cp.done(u):
                continue
            t0 = time.time()
            m = fit(n, s, X, f)
            if list(m.feature_names_in_) != NEW[n][3]:
                raise SystemExit(f"{u}: model feature names differ from the training columns (invariant 7): stop")
            cp.save(u, {f"models/{u}.joblib": lambda p, m=m: joblib.dump(m, p)}, fit_s=round(time.time() - t0, 1))
            del m
        del tab, X
    cp.require_all()
    man = {"libraries": {p: metadata.version(p) for p in ("scikit-learn", "numpy", "pandas", "joblib")},
           "provenance": M5.PROV_SENSOR, "tau_selection": "SELECT of the training level, rule a (plan section 2); set by "
           "the select stage", "models": {}}
    for n, (base, lv, seeds, cols) in NEW.items():
        tu = cp.units[f"table_{lv}"]
        man["models"][n] = {
            "files": [{"path": f"models/{n}_s{s}.joblib", "seed": s,
                       "sha256": cp.units[f"{n}_s{s}"]["files"][f"models/{n}_s{s}.joblib"]} for s in seeds],
            "formula": "HGB of H7" if base == "H7" else "RF of R7", "sensor_level": lv,
            "training_table": {"path": path(f"train_table_{lv}.parquet").replace("\\", "/"),
                               "sha256": tu["files"][P + f"train_table_{lv}.parquet"], "rows": tu["rows"],
                               "f24_positive_share": tu["f24_positive_share"]},
            "features": cols, "feature_names_in_equal": True, "seeds": list(seeds), "label": "f24 (soft) -> weights "
            "with m14_5 duplicate()", "params": M5.HGB_PARAMS if base == "H7" else M6.NEW_PARAMS["RF"],
            "score": "mean probability of the seeds"}
    write_json("model_manifest.json", man)
    cp.stage_done()
    log("train done")


# ----------------------------------------------------------------------------- select (plan section 2)
def model_files():
    return [os.path.join(OUT, f["path"]) for v in read_json("model_manifest.json")["models"].values() for f in v["files"]]


def m7_inputs(split):
    return [m7(f) for f in ("m14_7_rain_hourly.parquet", f"m14_7_hydrus_obs_{split.lower()}.parquet",
                            "m14_7_run_status.csv", "m14_7_model_manifest.json", "m14_7_selected.json")]


def pick_wsr(rows):
    """Rule a for the WSR grid: highest E_12; ties -> larger r, then smaller kappa (fewer alarms)."""
    if rows.empty:
        return NC
    top = rows[rows["E_12"] >= rows["E_12"].max() - TOL]
    r = top.sort_values(["r", "kappa"], ascending=[False, True]).iloc[0]
    return {"detector": r["detector"], "kappa": int(r["kappa"]), "r": int(r["r"]),
            **{k: float(r[k]) for k in ("E_12", "D", "FA", "H")}}


def stage_select():
    require_gates("G1_INPUTS_REPRODUCE", "G2_LEVELS", "G3_NAMES_CAUSAL_SELECT")
    rs = M7.runs_of("SELECT")
    cp = open_stage("select", len(rs), [*model_files(), *m7_inputs("SELECT")])
    models = Models()
    if not all(models.check_names().values()):
        raise SystemExit("feature names differ (invariant 7)")
    specs, ctx, obs = {lv: select_spec(lv) for lv in LEVELS}, M7.context7(), M7.obs_of("SELECT")
    for t in rs.to_dict("records"):
        if not cp.done(t["name"]):
            save_levels(cp, "SELECT", t["name"], score_levels(t, obs[t["name"]], ctx, models, specs, rows=False))
    cp.require_all()
    sel7 = M7.read_json("selected.json")
    fa_ref, h_ref = sel7["fa_ref"], sel7["h_ref"]
    tabs = []
    for lv in LEVELS:
        st = M7.Strata7(restore("SELECT", lv, [WSR, *specs[lv]], False), rs, lv)
        tabs.append(pd.DataFrame({"sensor_level": lv, "detector": st.dets, **M6.metrics(st.point()),
                                  "n_cells": len(st.cells)}))
    tab = pd.concat(tabs, ignore_index=True)
    wsr = tab["detector"].str.startswith("WSR_")
    tab["model"] = np.where(wsr, "WSR", tab["detector"].str.rsplit("_t", n=1).str[0])
    tab["tau_i"] = np.where(wsr, -1, pd.to_numeric(tab["detector"].str.rsplit("_t", n=1).str[1], errors="coerce"))
    tab["tau"] = np.where(wsr, np.nan, TAU[tab["tau_i"].clip(lower=0).astype(int)])
    tab["kappa"] = np.where(wsr, tab["detector"].str.extract(r"_k(\d)_")[0].astype(float), np.nan)
    tab["r"] = np.where(wsr, tab["detector"].str.extract(r"_r(\d+)$")[0].astype(float), np.nan)
    tab["h"] = 0
    tab["eligible_rule_a"] = (tab["FA"] <= fa_ref + TOL) & (tab["H"] <= h_ref + TOL)
    write_csv(tab, "select_grid.csv")
    el = tab[tab["eligible_rule_a"]]
    wsr_star = {lv: pick_wsr(el[(el["sensor_level"] == lv) & (el["model"] == "WSR")]) for lv in LEVELS}
    tau = {n: M6.pick(el[(el["sensor_level"] == NEW[n][1]) & (el["model"] == n)]) or NC for n in NEW}
    tau |= {n: {k: v[k] for k in ("tau_i", "tau", "h", "E_12", "D", "FA", "H")} | {"source": "m14_7_selected.json Q14_7a"}
            for n, v in sel7["Q14_7a"].items()}
    seq = log("writing m14_10_selected.json")
    with open(path("selected.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(jdump({"seq": seq, "fa_ref": fa_ref, "h_ref": h_ref, "WSR_star": wsr_star, "tau": tau,
                       "n_cells_select": {lv: int(tab.loc[tab["sensor_level"] == lv, "n_cells"].iloc[0]) for lv in LEVELS},
                       "rule_a": "on SELECT of the level: FA <= FA_ref, H <= H_ref (m14_7_selected.json), max E_12, ties "
                       "-> larger tau; WSR: larger r, then smaller kappa; h = 0", "tau_grid": TAU.tolist()},
                      indent=2) + "\n")
        f.flush()
        os.fsync(f.fileno())
    log(f"m14_10_selected.json written (seq {seq}): WSR* {jdump({k: v if v == NC else v['detector'] for k, v in wsr_star.items()})}; "
        f"tau {jdump({k: v if v == NC else v['tau_i'] for k, v in tau.items()})}")
    man = read_json("model_manifest.json")
    for n in NEW:
        man["models"][n]["tau"] = tau[n]
    man["selected_sha256"] = sha256(path("selected.json"))
    write_json("model_manifest.json", man)
    cp.stage_done()
    log("select done")


# ----------------------------------------------------------------------------- confirm (plan section 3)
def stage_confirm():
    require_gates("G1_INPUTS_REPRODUCE", "G2_LEVELS", "G3_NAMES_CAUSAL_SELECT")
    rs, sel = M7.runs_of("CONFIRM"), read_json("selected.json")
    cp = open_stage("confirm", len(rs), [path("selected.json"), *model_files(), *m7_inputs("CONFIRM")])
    ctx, models = M7.context7(), Models()
    gates = read_json("gate_result.json")["gates"]
    if "G4_SELECTED_BEFORE_CONFIRM" not in gates:
        s_c = log("CONFIRM S1 / S0 feature build start")
        set_gate("G4_SELECTED_BEFORE_CONFIRM", sel["seq"] < s_c, {"selected_seq": sel["seq"], "confirm_seq": s_c})
    obs = M7.obs_of("CONFIRM")
    if "G3_NAMES_CAUSAL_CONFIRM" not in gates:
        caus = {}
        for lv, n_ser in (("S1", K_NODES), ("S0", 1)):
            items = []
            for j in sorted(np.random.default_rng(M6.BOOT_SEED).choice(len(rs) * n_ser, 3, replace=False)):
                t = rs.iloc[j // n_ser].to_dict()
                items.append((t, obs[t["name"]], level_series(t, obs[t["name"]], {**ctx, "level": lv})[j % n_ser]))
            caus[lv] = {**M5.causality_check(items, ctx), "series": [(t["name"], s["k"]) for t, _, s in items]}
        names = models.check_names()
        set_gate("G3_NAMES_CAUSAL_CONFIRM", all(v["n_changed"] == 0 for v in caus.values()) and all(names.values()),
                 {"causality": caus, "names_equal": names})
    require_gates("G4_SELECTED_BEFORE_CONFIRM", "G3_NAMES_CAUSAL_CONFIRM")
    specs = {lv: confirm_spec(lv, sel) for lv in LEVELS}
    for t in rs.to_dict("records"):
        if not cp.done(t["name"]):
            save_levels(cp, "CONFIRM", t["name"], score_levels(t, obs[t["name"]], ctx, models, specs, rows=True))
    cp.require_all()  # no summary of any kind before every CONFIRM run is scored (m14_7 plan 6a)
    del obs
    summary(rs, sel, specs)
    cp.stage_done()
    log("confirm done")


def summary(rs, sel, specs):
    """Point values and the two bootstraps per level (same run and cell indices at every level: paired), tables and
    verdicts."""
    R, cms, eps, shs, sh24 = {}, [], [], [], []
    for lv in LEVELS:
        sc = restore("CONFIRM", lv, [WSR, *specs[lv]], True)
        cms.append(M3.cell_metrics(sc.acc))
        eps.append(sc.ep)
        a, b = M7.start_hours(sc.ep, modes=(lv,))
        shs.append(a)
        sh24.append(b)
        st = M7.Strata7(sc, rs, lv)
        S = st.point()
        pt = M6.metrics(S)
        Br, idx_r = st.boot_runs()
        br = M6.metrics(Br)
        del Br
        Bc, idx_c = st.boot_cells()
        bc = M6.metrics(Bc)
        del Bc
        HR, HC = M6.lead_tables(sc.ep, st, lv)
        pt["lead_median_h"], br["lead_median_h"], bc["lead_median_h"] = M7.lead_boot(HR, HC, idx_r, idx_c)
        R[lv] = {"dets": st.dets, "pt": pt, "run": br, "cell": bc, "S": S, "cells": st.cells,
                 "idx": (np.asarray(idx_r) if isinstance(idx_r, np.ndarray) else [np.asarray(x) for x in idx_r], idx_c)}
        del sc
    for lv in LEVELS[1:]:  # paired: same cells and the same bootstrap indices at every level
        assert R[lv]["cells"] == R["M"]["cells"]
        assert np.array_equal(R[lv]["idx"][1], R["M"]["idx"][1])
        assert all(np.array_equal(a, b) for a, b in zip(R[lv]["idx"][0], R["M"]["idx"][0]))
    write_csv(pd.concat(cms, ignore_index=True).assign(sensor_level=lambda d: d["mode"]), "cell_metrics.csv")
    ep = pd.concat(eps, ignore_index=True)
    write_csv(ep.assign(sensor_level=ep["mode"]), "episodes.csv")
    sh = pd.concat(shs, ignore_index=True)
    write_csv(sh.assign(sensor_level=sh["mode"]), "start_hour.csv")
    write_csv(pd.concat(sh24, ignore_index=True).assign(sensor_level=lambda d: d["mode"]), "start_hour_24h.csv")
    first = {(r["mode"], r["detector"]): r["share_detected_start_in_first_utc_hour"] for r in sh.to_dict("records")}
    wstar = {lv: (WSR if sel["WSR_star"][lv] == NC else sel["WSR_star"][lv]["detector"]) for lv in LEVELS}

    def has(lv, d):
        return d in R[lv]["dets"]

    def delta(a, b, m, q):
        i, j = R[a[0]]["dets"].index(a[1]), R[b[0]]["dets"].index(b[1])
        return {"point": float(R[a[0]]["pt"][m][i] - R[b[0]]["pt"][m][j]),
                **{nm: M6.ci(R[a[0]][nm][m][:, i] - R[b[0]][nm][m][:, j], q) for nm in ("run", "cell")}}

    # ---- main table: level x detector
    rows = []
    for lv in LEVELS:
        S, pt = R[lv]["S"], R[lv]["pt"]
        for i, d in enumerate(R[lv]["dets"]):
            e = ep[(ep["mode"] == lv) & (ep["detector"] == d) & ep["detected"].astype(bool)]["lead_h"].astype(float)
            role = ("WSR" if d == WSR else "") + (" WSR*" if d == wstar[lv] else "")
            rows.append({"sensor_level": lv, "detector": d, "role": role.strip() or d,
                         "tau": np.nan if d.startswith("WSR_") else specs[lv][d][1],
                         "n_episode_nodes": int(S[:, i, M6.F_EP].sum()), "n_detected": int(S[:, i, M6.F_DET].sum()),
                         "n_early12": int(S[:, i, M6.F_E12].sum()), **{m: float(pt[m][i]) for m in M6.METRICS},
                         "lead_p10_h": float(e.quantile(0.1)), "lead_p90_h": float(e.quantile(0.9)),
                         "share_start_first_utc_hour": float(first[(lv, d)])})
    write_csv(pd.DataFrame(rows), "main_table.csv")
    # ---- Q14_10a, Q14_10b: H_l, R_l vs WSR_l* on CONFIRM l, the Q14_7a rule
    qa = {}
    for lv in ("S1", "S0"):
        br = {}
        for fam in ("HGB", "RF"):
            n = FAMILY[fam][lv]
            if sel["WSR_star"][lv] == NC or not has(lv, n):
                br[n] = {"verdict": NC, "label": NC}
                continue
            e, dd, fa, h = (delta((lv, n), (lv, wstar[lv]), m, CI_BRANCH) for m in ("E_12", "D", "FA", "H"))
            v, cond = M6.branch_verdict(e["point"], e["run"], e["cell"], dd["run"], fa["point"], h["point"])
            cond["3b_dFA_ci_high"] = fa["run"][1] <= DFA_CI_MAX + TOL
            if v == "EARLY_BETTER" and not cond["3b_dFA_ci_high"]:
                v = "EARLY_NOT_BETTER"
            sus = bool(first[(lv, n)] > L1_MAX)
            br[n] = {"verdict": v, "label": v + ("_SHORTCUT_SUSPECT" if sus else ""), "tau": specs[lv][n][1],
                     "reference": wstar[lv], "conditions": cond, "dE12": e, "dD": dd, "dFA": fa, "dH": h,
                     "L1_share_first_utc_hour": float(first[(lv, n)]), "L1_suspect": sus}
        overall = NC if sel["WSR_star"][lv] == NC else M6.overall_verdict({b: v["verdict"] for b, v in br.items()})
        qa[lv] = {"verdict": f"{lv}_{overall}", "branches": br, "WSR_star": sel["WSR_star"][lv]}
    # ---- Q14_10c: RF of the level vs RR (verdict at S0; S1, M descriptive)
    qc = {}
    for lv in LEVELS:
        rf = FAMILY["RF"][lv]
        if not (has(lv, rf) and has(lv, "RR")):
            qc[lv] = {"verdict": NC}
            continue
        dd, fa = delta((lv, rf), (lv, "RR"), "D", CI95), delta((lv, rf), (lv, "RR"), "FA", CI95)
        adds = dd["run"][0] > 0 and dd["cell"][0] > 0 and fa["point"] <= DFA_MOIST + TOL
        hurts = dd["run"][1] < 0 and dd["cell"][1] < 0
        qc[lv] = {"verdict": "MOISTURE_ADDS" if adds else "MOISTURE_HURTS" if hurts else "MOISTURE_ADDS_NOTHING",
                  "compare": f"{rf} - RR", "dD": dd, "dFA": fa, "dE12": delta((lv, rf), (lv, "RR"), "E_12", CI95)}
    # ---- Q14_10d: price of the faults and of the noise
    fam_det = {"WSR": {lv: WSR for lv in LEVELS}, "WSR*": wstar, **FAMILY}
    drows = []
    for fam, by in fam_det.items():
        if not all(has(lv, by[lv]) for lv in LEVELS):
            continue
        for m in ("E_12", "D", "FA", "H", "lead_median_h"):
            r = {"family": fam, "metric": m, **{f"{lv}_detector": by[lv] for lv in LEVELS},
                 **{lv: float(R[lv]["pt"][m][R[lv]["dets"].index(by[lv])]) for lv in LEVELS}}
            for a, b in (("S1", "M"), ("S0", "S1"), ("S0", "M")):
                x = delta((a, by[a]), (b, by[b]), m, CI95)
                r |= {f"d_{a}_{b}": x["point"], f"d_{a}_{b}_ci_run_low": x["run"][0], f"d_{a}_{b}_ci_run_high": x["run"][1],
                      f"d_{a}_{b}_ci_cell_low": x["cell"][0], f"d_{a}_{b}_ci_cell_high": x["cell"][1]}
            drows.append(r)
    write_csv(pd.DataFrame(drows), "price_of_faults.csv")
    # ---- Q14_10e: models trained on clean series, run on the measured series
    erows = []
    for n in ("H_S1", "R_S1", "H_S0", "R_S0", "RR"):
        if not has("M", n):
            continue
        refs = [WSR, "R7" if n[0] in "R" else "H7"]
        for ref in refs:
            if not has("M", ref):
                continue
            for m in ("E_12", "D", "FA", "H", "lead_median_h"):
                x = delta(("M", n), ("M", ref), m, CI95)
                erows.append({"model": n, "reference": ref, "metric": m, "point_model": float(
                    R["M"]["pt"][m][R["M"]["dets"].index(n)]), "d": x["point"], "d_ci_run_low": x["run"][0],
                    "d_ci_run_high": x["run"][1], "d_ci_cell_low": x["cell"][0], "d_ci_cell_high": x["cell"][1]})
    write_csv(pd.DataFrame(erows), "clean_on_measured.csv")
    write_json("verdict.json", {
        "Q14_10a": qa["S1"], "Q14_10b": qa["S0"], "Q14_10c": {"verdict": qc["S0"]["verdict"], "S0": qc["S0"],
                                                             "descriptive": {lv: qc[lv] for lv in ("S1", "M")}},
        "L1": {"max_share": L1_MAX, "share_first_utc_hour": {f"{lv}/{d}": float(v) for (lv, d), v in first.items()}},
        "bounds": {"dE12_min": M6.DE_MIN, "dD_min": M6.DD_MIN, "dFA_max": M6.DFA_MAX, "dFA_ci_run_high_max": DFA_CI_MAX,
                   "dH_max": M6.DH_MAX, "ci_branch": CI_BRANCH, "ci95": CI95, "Q14_10c_dFA_max": DFA_MOIST},
        "WSR_star": sel["WSR_star"], "tau": sel["tau"], "n_runs": len(rs), "n_cells_scored": len(R["M"]["cells"]),
        "statement": STATEMENT + " Prototype thử nghiệm, không tuyên bố vận hành. m14_10 là nhánh phụ; kết quả chính là m14_7."})
    log(f"Q14_10a {qa['S1']['verdict']} {jdump({b: v['label'] for b, v in qa['S1']['branches'].items()})}; Q14_10b "
        f"{qa['S0']['verdict']} {jdump({b: v['label'] for b, v in qa['S0']['branches'].items()})}; Q14_10c {qc['S0']['verdict']}")


# ----------------------------------------------------------------------------- Q14_10f (descriptive, optional; D14)
XAI_MODELS, XAI_N = ("R_S1", "R_S0"), 1000


def stage_xai():
    """Share of the mean |phi| by feature group at the detected onsets of R_S1 (on S1) and R_S0 (on S0), next to R7 of
    m14_9. Onset = one turn-on of a series, (run, node, t_on), as m14_9 D3; at most 1000 by default_rng(17); TreeSHAP and
    the groups of m14_9 (imported)."""
    import joblib
    import shap
    s9 = importlib.util.spec_from_file_location("run_m14_9_xai", os.path.join(HERE, "run_m14_9_xai.py"))
    X9 = importlib.util.module_from_spec(s9)
    s9.loader.exec_module(X9)
    man, ctx, rs = read_json("model_manifest.json")["models"], M7.context7(), M7.runs_of("CONFIRM")
    ep = pd.read_csv(path("episodes.csv"), usecols=["run", "mode", "detector", "node_k", "detected", "t_fs_utc", "lead_h"])
    rows = []
    for n in XAI_MODELS:
        lv, (f,) = NEW[n][1], man[n]["files"]
        x = ep[(ep["mode"] == lv) & (ep["detector"] == n) & ep["detected"].astype(bool)]
        t_on = (pd.to_datetime(x["t_fs_utc"]) - pd.to_timedelta(x["lead_h"].astype(float), unit="h")).dt.round("10min")
        o = pd.DataFrame({"run": x["run"], "node_k": x["node_k"].astype(int), "t_on": t_on}).drop_duplicates()
        o = o.sort_values(["run", "node_k", "t_on"]).reset_index(drop=True)
        o = o.iloc[np.sort(np.random.default_rng(M6.BOOT_SEED).choice(len(o), min(len(o), XAI_N), replace=False))]
        obs, F = M7.obs_of("CONFIRM", sorted(set(o["run"]))), []
        for t in rs[rs["name"].isin(o["run"])].to_dict("records"):
            nodes = {s["k"]: s["F"] for s in M5.run_rows(t, obs[t["name"]], {**ctx, "level": lv})[0]}
            g = o[o["run"] == t["name"]]
            k = M2.season_axis(int(t["year"]), len(obs[t["name"]]))[0].get_indexer(pd.DatetimeIndex(g["t_on"]))
            assert (k >= 0).all(), "t_on not on the hourly decision grid"
            F += [nodes[nk].iloc[[kk]] for nk, kk in zip(g["node_k"], k)]
        X = pd.concat(F, ignore_index=True)[FEATURES]
        if sha256(os.path.join(OUT, f["path"])) != f["sha256"]:
            raise SystemExit(f"model file SHA256 mismatch: {f['path']}")
        m = joblib.load(os.path.join(OUT, f["path"]))
        t0 = time.time()
        phi, _ = X9.tree_shap(shap.TreeExplainer(m), X)  # check_additivity=True inside
        a = np.abs(phi).mean(0)
        log(f"{n}: SHAP of {len(X)} onsets in {time.time() - t0:.0f} s")
        rows += [{"model": n, "sensor_level": lv, "n_onsets": len(X), "group": gname,
                  "share": float(sum(a[j] for j, c in enumerate(FEATURES) if c.startswith(p)) / a.sum())}
                 for gname, p in X9.GROUPS.items()]
        del m
    g9 = pd.read_csv("results/m14_9/m14_9_global_importance.csv")
    g9 = g9[(g9["model"] == "R7") & (g9["where"] == "onset_b") & (g9["level"] == "group")]
    rows += [{"model": "R7 (m14_9)", "sensor_level": "M", "n_onsets": 1000, "group": r["name"], "share": r["share"]}
             for r in g9.to_dict("records")]
    write_csv(pd.DataFrame(rows), "xai_group_shares.csv")
    log("xai done")


# ----------------------------------------------------------------------------- report
LABEL_LV ={"M": "M (đo)", "S1": "S1 (không lỗi)", "S0": "S0 (hoàn hảo)"}
COLORS = {"WSR": "#4a3aa7", "WSR*": "#8a7fd0", "HGB": "#e34948", "RF": "#1baf7a", "RR": "#eda100"}


def figures(sel):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ep = pd.read_csv(path("episodes.csv"))
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.4), sharey=True)
    x = np.arange(0, 72.1, 1)
    for ax, lv in zip(axes, LEVELS):
        w = sel["WSR_star"][lv]
        dets = {"WSR": WSR, "WSR*": None if w == NC or w["detector"] == WSR else w["detector"],
                "HGB": FAMILY["HGB"][lv], "RF": FAMILY["RF"][lv], "RR": "RR"}
        for fam, d in dets.items():
            g = ep[(ep["mode"] == lv) & (ep["detector"] == d)]
            if d is None or g.empty:
                continue
            ld = g.loc[g["detected"], "lead_h"].to_numpy()
            ax.plot(x, [(ld >= L - TOL).sum() / len(g) for L in x], lw=2, color=COLORS[fam], label=f"{fam} ({d})")
        ax.axvline(12, color="0.5", ls=":", lw=1)
        ax.set(xlabel="required lead L (h)", xlim=(0, 72), title=f"level {lv}")
        ax.grid(alpha=0.25)
        ax.legend(frameon=False, fontsize=7)
    axes[0].set_ylabel("E_L: share of episode x series detected with lead >= L")
    axes[0].set_ylim(0, None)
    fig.text(0.5, 0.004, "CONFIRM. Truth = FS < 1 of the model, not a real landslide. SIMULATED_SENSOR at every level; "
             "M = measured (m14_7), S1 = no faults, S0 = perfect.", ha="center", fontsize=7)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    for ext in ("png", "pdf"):
        fig.savefig(path(f"fig_lead_by_level.{ext}"), dpi=130)
    plt.close(fig)


def report_tables(v, sel):
    vn, md = M6.vn, M6.md_table
    main = pd.read_csv(path("main_table.csv"))

    def span(x, nd):
        return f"{vn(x[0], nd, True)} … {vn(x[1], nd, True)}"

    out = {"main": md(["Mức", "Bộ báo", "Vai trò", "τ", "E_12", "D", "FA / 30 ngày", "H / 30 ngày",
                       "Lead trung vị (p10–p90), h", "Bật ở giờ đầu ngày UTC"], [
        [LABEL_LV[r["sensor_level"]], r["detector"], r["role"], "n/a" if pd.isna(r["tau"]) else vn(r["tau"], 4),
         f"{vn(r['E_12'], 3)} ({r['n_early12']} / {r['n_episode_nodes']})", f"{vn(r['D'], 3)} ({r['n_detected']})",
         vn(r["FA"]), vn(r["H"], 1), f"{vn(r['lead_median_h'], 1)} ({vn(r['lead_p10_h'], 1)}–{vn(r['lead_p90_h'], 1)})",
         vn(100 * r["share_start_first_utc_hour"], 1) + " %"] for r in main.to_dict("records")])}
    qrows = []
    for q in ("Q14_10a", "Q14_10b"):
        for b, r in v[q]["branches"].items():
            if r["verdict"] == NC:
                qrows.append([q, b, *[""] * 5, f"`{r['label']}`"])
                continue
            qrows.append([q, f"{b} − {r['reference']}", f"{vn(r['dE12']['point'], 3, True)} (lần chạy {span(r['dE12']['run'], 3)}; "
                          f"ô {span(r['dE12']['cell'], 3)})", f"{vn(r['dD']['point'], 3, True)} ({span(r['dD']['run'], 3)})",
                          f"{vn(r['dFA']['point'], 2, True)} ({span(r['dFA']['run'], 2)})", vn(r["dH"]["point"], 2, True),
                          vn(100 * r["L1_share_first_utc_hour"], 1) + " %", f"`{r['label']}`"])
    out["verdict_ab"] = md(["Câu", "So sánh", "ΔE_12 (KTC 97,5 %)", "ΔD (KTC 97,5 % lần chạy)", "ΔFA (KTC lần chạy)", "ΔH",
                            "Bật giờ đầu", "Nhãn"], qrows)
    crow = []
    for lv, r in [("S0", v["Q14_10c"]["S0"]), *v["Q14_10c"]["descriptive"].items()]:
        if r["verdict"] == NC:
            crow.append([LABEL_LV[lv], "", "", "", "", f"`{NC}`"])
            continue
        crow.append([LABEL_LV[lv], r["compare"], f"{vn(r['dD']['point'], 3, True)} (lần chạy {span(r['dD']['run'], 3)}; ô "
                     f"{span(r['dD']['cell'], 3)})", f"{vn(r['dE12']['point'], 3, True)} ({span(r['dE12']['run'], 3)})",
                     f"{vn(r['dFA']['point'], 2, True)} ({span(r['dFA']['run'], 2)})",
                     f"`{r['verdict']}`" + ("" if lv == "S0" else " (mô tả)")])
    out["verdict_c"] = md(["Mức", "So sánh", "ΔD (KTC 95 %)", "ΔE_12 (KTC 95 % lần chạy)", "ΔFA (KTC 95 % lần chạy)", "Nhãn"], crow)
    pf = pd.read_csv(path("price_of_faults.csv"))
    nd = {"E_12": 3, "D": 3, "FA": 2, "H": 1, "lead_median_h": 1}
    out["price"] = md(["Họ", "Chỉ số", "M", "S1", "S0", "Δ(S1 − M) (KTC 95 % lần chạy; ô)", "Δ(S0 − S1) (KTC 95 % lần chạy; ô)"], [
        [f"{r['family']} ({r['M_detector']} / {r['S1_detector']} / {r['S0_detector']})", r["metric"],
         *(vn(r[lv], nd[r["metric"]]) for lv in LEVELS),
         *(f"{vn(r[f'd_{a}_{b}'], nd[r['metric']], True)} ({span([r[f'd_{a}_{b}_ci_run_low'], r[f'd_{a}_{b}_ci_run_high']], nd[r['metric']])}; "
           f"{span([r[f'd_{a}_{b}_ci_cell_low'], r[f'd_{a}_{b}_ci_cell_high']], nd[r['metric']])})" for a, b in (("S1", "M"), ("S0", "S1")))]
        for r in pf.to_dict("records")])
    ce = pd.read_csv(path("clean_on_measured.csv"))
    out["clean_on_measured"] = md(["Mô hình (chạy trên M)", "So với", "Chỉ số", "Giá trị", "Δ (KTC 95 % lần chạy; ô)"], [
        [r["model"], r["reference"], r["metric"], vn(r["point_model"], nd[r["metric"]]),
         f"{vn(r['d'], nd[r['metric']], True)} ({span([r['d_ci_run_low'], r['d_ci_run_high']], nd[r['metric']])}; "
         f"{span([r['d_ci_cell_low'], r['d_ci_cell_high']], nd[r['metric']])})"] for r in ce.to_dict("records")])
    g = pd.read_csv(path("select_grid.csv"))
    out["select"] = md(["Mức", "Bộ báo được chọn", "E_12", "D", "FA", "H"], [
        [lv, "NO_CANDIDATE" if w == NC else w["detector"], *(("",) * 4 if w == NC else
                                                             (vn(w["E_12"], 3), vn(w["D"], 3), vn(w["FA"]), vn(w["H"], 1)))]
        for lv, w in sel["WSR_star"].items()] + [
        [NEW[n][1] if n in NEW else "M", f"{n} τ = {'n/a' if x == NC else vn(x['tau'], 4)}",
         *(("",) * 4 if x == NC else (vn(x["E_12"], 3), vn(x["D"], 3), vn(x["FA"]), vn(x["H"], 1)))]
        for n, x in sel["tau"].items()])
    out["select_wsr_grid"] = md(["Mức", "Ô WSR", "E_12", "D", "FA", "H", "Đủ điều kiện"], [
        [r["sensor_level"], r["detector"], vn(r["E_12"], 3), vn(r["D"], 3), vn(r["FA"]), vn(r["H"], 1),
         "có" if r["eligible_rule_a"] else "không"] for r in g[g["model"] == "WSR"].to_dict("records")])
    if os.path.exists(path("xai_group_shares.csv")):
        x = pd.read_csv(path("xai_group_shares.csv")).pivot(index=["model", "n_onsets"], columns="group", values="share")
        out["xai"] = md(["Mô hình", "Lần bật", *x.columns], [[m, n, *(vn(100 * v, 0) + " %" for v in r)]
                                                             for (m, n), r in zip(x.index, x.to_numpy())])
    with open(path("checkpoint.jsonl"), encoding="utf-8") as f:
        starts = [x for x in map(json.loads, f) if x["type"] == "start"]
    out["launches"] = md(["Bước", "Lần khởi động", "Đơn vị", "Đơn vị bỏ qua khi khởi động (theo lần)"], [
        [s, len(x), x[0]["total"], ", ".join(str(y["units_done"]) for y in x)] for s in dict.fromkeys(y["stage"] for y in starts)
        for x in [[y for y in starts if y["stage"] == s]]])
    return out


def stage_report():
    for n in ("verdict.json", "gate_result.json", "main_table.csv", "price_of_faults.csv"):
        if not os.path.exists(path(n)):
            raise SystemExit(f"previous stage output missing: {n}")
    log("report start")
    rc, msg = M2.run_pytest("tests/temporal")
    d, v, sel = read_json("gate_result.json"), read_json("verdict.json"), read_json("selected.json")
    d["gates"]["G5_PYTEST"] = {"gate_id": "G5_PYTEST", "status": "PASS" if rc == 0 else "FAIL",
                               "observed": {"returncode": rc, "summary": msg}}
    d["overall_status"] = "PASS" if all(g["status"] == "PASS" for g in d["gates"].values()) else "FAIL"
    d["plan_commit"] = M5.git("log", "-1", "--format=%h", "--", PLAN)
    d["deviations_commit"] = M5.git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    d["verdict"] = {q: v[q]["verdict"] for q in ("Q14_10a", "Q14_10b", "Q14_10c")}
    write_json("gate_result.json", d)
    log(f"G5_PYTEST {d['gates']['G5_PYTEST']['status']}: {msg}")
    write_json("environment.json", {
        "python": sys.version, "platform": platform.platform(), "packages": {p: metadata.version(p) for p in (
            "numpy", "pandas", "scikit-learn", "pyarrow", "matplotlib", "joblib")}, "git_head": M5.git("rev-parse", "HEAD")})
    figures(sel)
    M1.write_text(path("report_tables.md"), "\n\n".join(f"## {k}\n\n{x}" for k, x in report_tables(v, sel).items()) + "\n")
    log(f"report done: overall {d['overall_status']}; {jdump({k: g['status'] for k, g in d['gates'].items()})}")


def stage_mirror():
    for n in ("report.md", "gate_result.json"):
        if not os.path.exists(path(n)):
            raise SystemExit(f"missing: {n}")
    dst = "artifacts/results/m14_10"
    os.makedirs(dst, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in files if f.endswith(".parquet") or os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]
    for f in files:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    models = [f"models/{m}" for m in sorted(os.listdir(os.path.join(OUT, "models")))]
    M1.write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "hash_only": big + models, "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(
            os.path.join(OUT, f))} for f in files + models}}, indent=2) + "\n")
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(path("report.md"), os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files) - len(big)} files to {dst}; hash only {big} and {len(models)} models")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["dev", "train", "select", "confirm", "xai", "report", "mirror"])
    a_ = ap.parse_args()
    set_out(OUT)
    {"dev": stage_dev, "train": stage_train, "select": stage_select, "confirm": stage_confirm, "xai": stage_xai, "report": stage_report,
     "mirror": stage_mirror}[a_.stage]()
