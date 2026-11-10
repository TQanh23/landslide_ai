"""m15_2: WSR (m14_4, kappa 1, r 80 mm) in src/temporal/warning and in the node temporal class of the m15_1 fusion.

Plan: artifacts/decisions/m15_2_plan.md; deviations: artifacts/decisions/m15_2_deviations.md.
Imported, not copied: run_m15_1_fusion.py (sites, fuse_frame, the class-order check, durations, S1 nodes),
run_m14_3_detector_truth.py (run_table, run_series / make_node, truth_cells, ws_score) and
run_m14_4_sensor_depth.py (check_inputs, rain72, alarms). src: detectors.ws_score / rain_sum / wsr and
node_temporal_states(rain_mm, wsr, moisture_rule).
Case A: the 3 m13_1 S1 nodes -> to_envelopes -> run_pipeline -> node_temporal_states -> fuse (as m15_1); rain = the
node's rain_input. Case B: node k = 0 of m14_3 for each season of the m14_2 main configuration with FS < 1 episodes,
built into a SimNode -> to_envelopes -> run_pipeline as case A; rain = the hourly HYDRUS input rain (m14_4).
Both cases x both moisture rules (w1, wsr) x the 3 m15_1 sites. QC, health and PLACEHOLDER_UNCALIBRATED thresholds
are used as they are.
Provenance: nodes SIMULATED_SENSOR; GPM rain HISTORICAL_REMOTE_SENSING; map HISTORICAL_EVENT (lsa2_8 as m15_1);
HYDRUS h, theta, FS m14_2 model output (SIMULATED). The truth is FS < 1 of a model, not a real landslide; the fusion
levels are display states of an experimental prototype, not calibrated against real events; no operational claim.

Run from the repo root:
    python experiments/fusion/m15/run_m15_2_wsr_fusion.py --stage dev --out <scratch dir>  # case A, 1 node, 30 d
    python experiments/fusion/m15/run_m15_2_wsr_fusion.py --stage smoke --out <scratch dir>  # synthetic truth
    python experiments/fusion/m15/run_m15_2_wsr_fusion.py --stage official                 # writes results/m15_2/
    python experiments/fusion/m15/run_m15_2_wsr_fusion.py --figure                         # redraw only (D8)
    python experiments/fusion/m15/run_m15_2_wsr_fusion.py --mirror                         # after the report
"""
import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import types
import warnings
from importlib import metadata

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, os.path.abspath("."))

from src.fusion.spatial_temporal.matrix_fusion import LEVEL_ORDER, NODE_DEGRADED  # noqa: E402
from src.fusion.warning.node_state import node_temporal_states  # noqa: E402
from src.iot.ingestion.contract_v2 import load_contract  # noqa: E402
from src.iot.pipeline import run_pipeline  # noqa: E402
from src.iot.simulator import rain as rain_mod  # noqa: E402
from src.iot.simulator import sensor  # noqa: E402
from src.iot.simulator.export import TRANSMISSION, sim_registry, to_envelopes  # noqa: E402
from src.iot.simulator.node import SimNode, scenario_configs, simulate_node  # noqa: E402
from src.iot.simulator.params import load_simulator_config  # noqa: E402
from src.temporal.warning import detectors as det  # noqa: E402


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M15 = load_module("experiments/fusion/m15/run_m15_1_fusion.py", "run_m15_1_fusion")
M4 = load_module("experiments/temporal/m14/run_m14_4_sensor_depth.py", "run_m14_4_sensor_depth")
M3, M2, M1 = M4.M3, M4.M2, M4.M1
log, write_text, jdump, git, sha256 = M15.log, M15.write_text, M15.jdump, M15.git, M3.sha256

OUT = "results/m15_2"
P = "m15_2_"
PLAN = "artifacts/decisions/m15_2_plan.md"
DEV = "artifacts/decisions/m15_2_deviations.md"
CONFIG = "config/warning_config.yaml"
SELECTED = "artifacts/results/m14_4/m14_4_selected.json"
M144_MANIFEST = "artifacts/results/m14_4/m14_4_mirror_manifest.json"
M151 = "artifacts/results/m15_1"
M151_TL, M151_SITES = f"{M151}/m15_1_fused_timeline.parquet", f"{M151}/m15_1_node_sites.csv"
M144_EPISODES = "results/m14_4/m14_4_episodes.csv"
RULES = ("w1", "wsr")
CASES = {"A": "S1 (m13_1 simulator, bucket hydrology)", "B": "HYDRUS replay (m14_2 main config, m14_3 node k = 0)"}
DEV_DAYS = 30
BPH, LOOK = M3.BPH, M3.LOOK_H * M3.BPH  # 6 bins per hour; [t_FS - 72 h, t_FS] = 432 bins
MAIN_KEY = tuple(M2.MAIN[k] for k in ("soil", "column", "z_cm", "c_kpa", "phi_deg", "beta_q"))
PROV_NODE, PROV_RAIN, PROV_MAP, PROV_MODEL = "SIMULATED_SENSOR", "HISTORICAL_REMOTE_SENSING", "HISTORICAL_EVENT", "SIMULATED"
RAIN_SOURCE_B = "HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily/24 per hour (HYDRUS input, m14_4)"
NEW_TESTS = ["tests/temporal/test_m15_2_wsr.py", "tests/fusion/test_m15_2_node_state.py"]
OLD_TESTS = ["tests/temporal/test_m13_1_detectors.py", "tests/iot/test_m13_1_simulator.py",
             "tests/fusion/test_m15_1_matrix.py", "tests/fusion/test_m15_1_node_state.py",
             "tests/fusion/test_m15_1_spatial_lookup.py"]
MANDATORY = ("Mức ghép là trạng thái hiển thị của một prototype; sự thật ở đây là FS < 1 của mô hình, không phải sạt "
             "lở thật, và ngưỡng ghép chưa hiệu chỉnh với sự kiện thật.")
ORDER = {lv: k for k, lv in enumerate(LEVEL_ORDER)}
SMOKE = False


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def pytest(*targets):
    r = subprocess.run([sys.executable, "-m", "pytest", *targets, "-q", "-p", "no:cacheprovider"], capture_output=True,
                       text=True)
    return {"returncode": r.returncode, "summary": (r.stdout.strip().splitlines() or [""])[-1]}


def same_nan(a, b):
    return bool(np.array_equal(np.asarray(a, float), np.asarray(b, float), equal_nan=True))


# ----------------------------------------------------------------------------- inputs and G1(d)
def check_inputs():
    """m14_2 (6 files) and m14_3 against their manifests (m14_4 check_inputs), m14_4 against its manifest, the m15_1
    mirror against results/m15_1 (m15_1 has no manifest)."""
    sha = M4.check_inputs()
    for f, v in json.load(open(M144_MANIFEST, encoding="utf-8"))["files"].items():
        sha[f"m14_4/{f}"] = {"sha256": sha256(os.path.join("results/m14_4", f)), "expected": v["sha256"]}
    for f in sorted(os.listdir(M151)):
        sha[f"m15_1/{f}"] = {"sha256": sha256(os.path.join(M151, f)), "expected": sha256(os.path.join("results/m15_1", f))}
    for v in sha.values():
        v["match"] = v["sha256"] == v["expected"]
    return sha


def wsr_params():
    """G1(d): temporal_detectors.WSR of warning_config.yaml = m14_4_selected.json (and its SHA256); WS and rain windows
    of src = the m14_3 / m14_4 scripts."""
    w = yaml.safe_load(open(CONFIG, encoding="utf-8"))["temporal_detectors"]["WSR"]
    sel = json.load(open(SELECTED, encoding="utf-8"))
    name = sel["selected"]["WSR"]
    row = next(c for c in sel["candidates"]["WSR"] if c["detector"] == name)
    checks = {"status_selected": sel["status"]["WSR"] == "SELECTED", "name": name == w["source_selected"],
              "kappa": row["kappa"] == w["kappa"], "r_mm": row["r_mm"] == w["r_mm"],
              "rain_window": w["rain_window_h"] == M4.R_H and w["rain_window_h"] * BPH == det.RAIN_BINS,
              "source_sha256": sha256(SELECTED) == w["source_sha256"] and w["source"] == SELECTED,
              "ws_window": (det.WS_SPAN, det.WS_LAG, det.WS_MIN) == (M3.WS_SPAN, M3.WS_LAG, M3.WS_MIN)}
    obs = {"config": w, "selected": name, "selected_row": row, "checks": checks}
    return all(checks.values()), obs, {"kappa": w["kappa"], "r_mm": w["r_mm"], "rain_provenance": w["rain_provenance"]}


# ----------------------------------------------------------------------------- case A (S1, as m15_1)
def case_a(dev, sim):
    cfgs = scenario_configs(M15.SCENARIO)[:1 if dev else None]
    nodes = [simulate_node(c, sim, rain_mod.load_gpm(M15.SITE)) for c in cfgs]
    same = M15.m13_1_equal(nodes)
    if not all(same.values()):
        raise SystemExit(f"S1 nodes differ from m13_1: {same}")
    n_bins = (DEV_DAYS if dev else cfgs[0].n_days) * rain_mod.BINS_PER_DAY
    index = pd.date_range(pd.Timestamp(cfgs[0].start_date, tz="UTC"), periods=n_bins, freq="10min")
    envs = [e for k, nd in enumerate(nodes) for e in to_envelopes(nd, k + 1)]
    if dev:  # first 30 days of the 60-day S1 node (D-list): the same node, cut before the pipeline
        envs = [e for e in envs if pd.Timestamp(e["received_at"]) <= index[-1]]
    rain = {nd.node_id: nd.rain_input[:n_bins] for nd in nodes}
    last_rx = max(pd.Timestamp(e["received_at"]) for e in envs)  # the m12_6 grid ends at the last packet (D-list)
    return nodes, index, envs, rain, {nd.node_id: index for nd in nodes}, same, last_rx


# ----------------------------------------------------------------------------- case B (HYDRUS replay)
def main_seasons(ctx):
    runs = M3.run_table()
    main = runs[(runs["soil"] == MAIN_KEY[0]) & (runs["column"] == MAIN_KEY[1]) & runs["usable"]]
    cols = ["run", "time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM]
    ob = pd.read_parquet(os.path.join(M3.M142, "m14_2_hydrus_obs.parquet"), columns=cols,
                         filters=[("run", "in", main["name"].tolist())])
    obs = {n: g.drop(columns="run").reset_index(drop=True) for n, g in ob.groupby("run", sort=False)}
    items = []
    for t in main.to_dict("records"):
        o = obs[t["name"]]
        c = next(c for c in M3.truth_cells(t, o, ctx) if c["key"] == MAIN_KEY)
        if len(c["k"]):
            ts, _, _ = M2.season_axis(t["year"], len(o))
            items.append({"t": t, "o": o, "cell": c, "ts": ts})
    ref = pd.read_csv(os.path.join(M3.M142, "m14_2_w1_lead.csv"))
    got = [(it["t"]["site"], int(it["t"]["year"]), str(it["ts"][k])) for it in items for k in it["cell"]["k"]]
    exp = [(r["site"], int(r["year"]), r["fs_lt_1_start_utc"]) for r in ref.to_dict("records")]
    if got != exp:
        raise SystemExit(f"main-config FS < 1 episodes {got} differ from m14_2_w1_lead.csv {exp}: stop")
    if SMOKE:  # code-path check on a synthetic truth (hour 1440 of each season, D-list); its outputs are discarded
        for it in items:
            it["cell"] = {**it["cell"], "k": np.array([1440]), "b": np.array([BPH * 1441 - 1])}
    return items, main[["r", "name", "site", "year", "status"]].to_dict("records")


def hydrus_node(it, ctx):
    """m14_3 run_series(n_nodes=1) with sensor.apply wrapped to keep every channel it returns (make_node returns only
    X and labs); the k = 0 node becomes a SimNode, bin 0 = 1 April 00:00 UTC (m14_3 D3)."""
    t, o = it["t"], it["o"]
    cap = {}

    def apply(dr, p, theta, Dv, rain_mm, local_h):
        out = sensor.apply(dr, p, theta, Dv, rain_mm, local_h)
        cap.update(p=dict(p), theta=theta, Dv=Dv, rain_mm=rain_mm, out=out)
        return out

    M3.sensor = types.SimpleNamespace(draw=sensor.draw, apply=apply)
    try:
        ser = M3.run_series(t, o, ctx, n_nodes=1)
    finally:
        M3.sensor = sensor
    meas, out = ser[1], cap["out"]
    assert same_nan(out["X"][:, 2], meas["x60"])
    m = len(cap["theta"])
    index = pd.date_range(pd.Timestamp(int(t["year"]), *M1.SPIN_START, tz="UTC"), periods=m, freq="10min")
    nd = SimNode(node_id=f"HYD_{t['site']}_{t['year']}_k0", seed=meas["seed"], i=M3.NODE_I0, branch="C",
                 site=t["site"], params=cap["p"], index=index, rain_input=cap["rain_mm"], theta=cap["theta"],
                 D=cap["Dv"], X=out["X"], labs=out["labs"], raindrop=out["raindrop"], tilt=out["tilt"],
                 temp=out["temp"], rh=out["rh"], lost=out["lost"], failed=False, t_f=m, rain_source=rain_mod.RS_GPM,
                 info={"run": t["name"], "r": int(t["r"]), "status": t["status"]})
    return nd, ser


def hourly_rain_bins(t, ctx, m):
    """HYDRUS hourly rain (GPM day / 24, m14_4 rain72); hour k's rain sits in bin 6k, the first bin of the state at the
    end of hour k, so rain_sum over 432 bins = the m14_4 R72 of hour k on bins 6k..6k+5 (D-list)."""
    d = M1.season_rain(ctx["gpm"][t["site"]], int(t["year"])).to_numpy()
    r = np.zeros(BPH * 24 * len(d))
    r[::BPH] = np.repeat(d / 24.0, 24)
    return r[:m]


def case_b(ctx, wsr_p):
    items, run_rows = main_seasons(ctx)
    nodes, ports, rain = [], [], {}
    for it in items:
        nd, ser = hydrus_node(it, ctx)
        t, o = it["t"], it["o"]
        wr = hourly_rain_bins(t, ctx, len(nd.index))
        r72b = np.repeat(M4.rain72(t, len(o), ctx)[1], BPH)
        ref_name = f"WSR_k{wsr_p['kappa']}_r{wsr_p['r_mm']}"
        for s in ser:  # G1(b): src wsr vs the m14_4 alarms() on the same node series (pre-pipeline)
            ref = M4.alarms(s["x60"], {}, r72b)[0][ref_name]
            mine = det.wsr(s["x60"], wr, wsr_p["kappa"], wsr_p["r_mm"])[1]
            r72 = det.rain_sum(wr)
            ok_r = np.isfinite(r72)
            ports.append({"check": "G1b_wsr_alarm_vs_m14_4", "item": f"{nd.node_id}|{s['mode']}", "n_bins": len(mine),
                          "n_alarm_src": int(mine.sum()), "n_alarm_m14_4": int(ref.sum()),
                          "n_differ": int((mine != ref).sum()), "pass": bool(np.array_equal(mine, ref)),
                          "r72_max_abs_diff_mm_full_window": float(np.max(np.abs(r72[ok_r] - r72b[ok_r]))),
                          "n_bins_r72_nan_src": int((~ok_r).sum())})
            if s["mode"] == "measured":
                it["alarm_sensor"] = mine
        nodes.append(nd)
        rain[nd.node_id] = wr
        it["node"] = nd
    envs = [e for k, nd in enumerate(nodes) for e in to_envelopes(nd, k + 1)]
    return nodes, items, envs, rain, {nd.node_id: nd.index for nd in nodes}, ports, run_rows


def gate_g1c(items, wsr_p):
    """Detection and lead of WSR (src alarm on the k = 0 sensor series) at the main-config episodes = m14_4_episodes."""
    name = f"WSR_k{wsr_p['kappa']}_r{wsr_p['r_mm']}"
    e4 = pd.read_csv(M144_EPISODES, usecols=["run", "mode", "node_k", "detector", "z_cm", "c_kpa", "phi_deg",
                                             "beta_q", "t_fs_utc", "detected", "lead_h"])
    e4 = e4[(e4["detector"] == name) & (e4["mode"] == "measured") & (e4["node_k"] == 0) & (e4["z_cm"] == MAIN_KEY[2])
            & (e4["c_kpa"] == MAIN_KEY[3]) & (e4["phi_deg"] == MAIN_KEY[4]) & (e4["beta_q"] == MAIN_KEY[5])]
    rows = []
    for it in items:
        st = M4.ep_arr(it["alarm_sensor"])[:, 0]
        for k, b in zip(it["cell"]["k"], it["cell"]["b"]):
            w = st[(st >= b - LOOK) & (st <= b)]
            lead = float((b - w.min()) / BPH) if len(w) else np.nan
            r = e4[(e4["run"] == it["t"]["name"]) & (e4["t_fs_utc"] == str(it["ts"][k]))]
            ok = len(r) == 1 and bool(r["detected"].iloc[0]) == bool(len(w)) and same_nan([r["lead_h"].iloc[0]], [lead])
            rows.append({"check": "G1c_detection_lead_vs_m14_4_episodes", "item": f"{it['t']['name']}|{it['ts'][k]}",
                         "detected_src": bool(len(w)), "lead_h_src": lead,
                         "detected_m14_4": bool(r["detected"].iloc[0]) if len(r) else None,
                         "lead_h_m14_4": float(r["lead_h"].iloc[0]) if len(r) else None, "pass": ok})
    return rows


# ----------------------------------------------------------------------------- shared chain
def pipeline(nodes, envs):
    pr = run_pipeline(envs, load_contract(), sim_registry(nodes), PROV_NODE, TRANSMISSION)
    q = pr["quarantine"]
    reasons = sorted(set(q["reason"])) if len(q) and "reason" in q else []
    if set(reasons) - M15.ALLOWED_QUARANTINE:
        raise SystemExit(f"unexpected quarantine reasons {reasons}")
    return pr["qc_health"], {"n_quarantine": int(len(q)), "reasons": reasons}


def states_and_timeline(case, qc, idx, rain, th, wsr_p, sites, scen):
    states, parts = {}, []
    for rule in RULES:
        for nid, ix in idx.items():
            st = node_temporal_states(qc, nid, ix, th["W1_rho"], th["W3_tau"], rain_mm=rain[nid], wsr=wsr_p,
                                      moisture_rule=rule)
            states[(rule, nid)] = st
            for _, srow in sites.iterrows():
                parts.append(M15.fuse_frame(st, srow).assign(case=case, rule=rule, scenario=scen[nid]))
    tl = pd.concat(parts, ignore_index=True).assign(
        provenance=PROV_NODE, spatial_provenance=PROV_MAP,
        rain_source=rain_mod.RS_GPM if case == "A" else RAIN_SOURCE_B)
    return states, tl


def g1a_rows(case, nodes, states, n_bins):
    """G1(a): src ws_score = m14_3 ws_score (x~60, M, score), NaN-aware, on the sensor and the pipeline 60 cm series."""
    rows = []
    for nd in nodes:
        for what, x in (("sensor_X60", nd.X[:n_bins, 2]), ("pipeline_value_60", states[("w1", nd.node_id)]["value_60"])):
            a, b = det.ws_score(x), M3.ws_score(x)
            ok = all(same_nan(u, v) for u, v in zip(a, b))
            rows.append({"check": "G1a_ws_score_vs_m14_3", "item": f"case {case}|{nd.node_id}|{what}",
                         "n_bins": len(x), "n_score_finite": int(np.isfinite(a[2]).sum()), "pass": ok})
    return rows


def gate_g2(tl_a, dev, last_rx):
    ref = pd.read_parquet(M151_TL)
    mine = tl_a[tl_a["rule"] == "w1"]
    if dev:  # common part: bins up to the last packet of the 30-day cut, which the cut pipeline covers (D-list)
        ref = ref[ref["node_id"].isin(mine["node_id"].unique()) & (ref["timestamp"] <= last_rx)]
        mine = mine[mine["timestamp"] <= last_rx]
    cols = [c for c in ref.columns if c != "stage"]
    key = ["site_id", "node_id", "timestamp"]
    a = ref.sort_values(key).reset_index(drop=True)[cols]
    b = mine.sort_values(key).reset_index(drop=True)[cols]
    diff = {}
    if len(a) == len(b):
        for c in cols:
            try:
                pd.testing.assert_series_equal(a[c], b[c], check_dtype=False, check_exact=True, check_names=False)
            except AssertionError:
                diff[c] = int((a[c].astype(object) != b[c].astype(object)).sum())
    unchanged = git("diff", "--name-only", "main", "--", *OLD_TESTS)
    old = pytest(*OLD_TESTS)
    ok = len(a) == len(b) and not diff and not unchanged and old["returncode"] == 0
    return {"gate_id": "G2_BACKWARD_COMPATIBLE", "status": "PASS" if ok else "FAIL",
            "observed": {"rows_m15_1": len(a), "rows_m15_2_case_A_w1": len(b), "columns_compared": cols,
                         "columns_differ": diff, "old_tests": old, "old_tests_changed_vs_main": unchanged or "none",
                         "scope": f"S1_9974 up to its last packet of the first 30 days, {last_rx} (dev)" if dev else "3 S1 nodes x 3 sites x 60 days"}}


def gate_g4(tl, sites):
    obs, ok = {}, True
    for (case, rule), g in tl.groupby(["case", "rule"], sort=True):
        o3_ok, o3 = M15.gate_g3(g, sites)
        on = g[g["wsr_alarm"].astype(bool) & g["health_ok"].astype(bool)] if rule == "wsr" else g.iloc[:0]
        low = int((~on["level"].map(ORDER).fillna(-1).ge(ORDER["ADVISORY"])).sum())
        obs[f"{case}|{rule}"] = {**o3, "n_wsr_health_ok_rows": int(len(on)), "n_wsr_health_ok_below_advisory": low}
        ok = ok and o3_ok and low == 0
    return {"gate_id": "G4_END_TO_END", "status": "PASS" if ok else "FAIL", "observed": obs}


# ----------------------------------------------------------------------------- descriptive tables
def level_durations(tl):
    d = pd.concat([M15.durations(g).assign(case=c, rule=r) for (c, r), g in tl.groupby(["case", "rule"], sort=True)],
                  ignore_index=True)
    k = ["case", "site_id", "spatial_class", "node_id", "level"]
    w = d.pivot_table(index=k, columns="rule", values=["n_bins", "hours", "share"], aggfunc="first")
    diff = pd.DataFrame({f: w[(f, "wsr")] - w[(f, "w1")] for f in ("n_bins", "hours", "share")}).reset_index()
    return pd.concat([d, diff.assign(rule="wsr_minus_w1")], ignore_index=True)


def wsr_health(states_by_case):
    rows = []
    for case, states in states_by_case.items():
        for nid in ["ALL"] + sorted({n for _, n in states}):
            sts = [s for (r, n), s in states.items() if r == "wsr" and nid in (n, "ALL")]
            st = pd.concat(sts, ignore_index=True)
            on = st["wsr_alarm"].astype(bool)
            row = {"case": case, "node_id": nid, "n_bins": len(st), "n_wsr_on": int(on.sum()),
                   "n_wsr_on_health_ok": int((on & st["health_ok"]).sum()),
                   "share_wsr_on_health_ok": float((on & st["health_ok"]).sum() / on.sum()) if on.sum() else np.nan,
                   "n_wsr_on_rain_ok": int((on & st["rain_ok"]).sum()), "n_health_ok": int(st["health_ok"].sum()),
                   "rule": "wsr (health_ok includes rain_ok)"}
            row.update({f"qf60_{k}": int(v) for k, v in st.loc[on, "quality_flag_60"].value_counts().items()})
            row.update({f"health60_{k}": int(v) for k, v in st.loc[on, "health_60"].value_counts().items()})
            rows.append(row)
    df = pd.DataFrame(rows)
    fc = [c for c in df if c.startswith(("qf60_", "health60_"))]
    df[fc] = df[fc].fillna(0).astype(int)
    return df


def episode_levels(items, states, tl, sites):
    rows = []
    for it in items:
        nid = it["node"].node_id
        for k, b in zip(it["cell"]["k"], it["cell"]["b"]):
            lo = b - LOOK
            for rule in RULES:
                st = states[(rule, nid)].iloc[lo:b + 1]
                on = st["wsr_alarm"].to_numpy(bool)
                ok = st["health_ok"].to_numpy(bool)
                row = {"site": it["t"]["site"], "year": int(it["t"]["year"]), "run": it["t"]["name"], "node_id": nid,
                       "t_fs_utc": str(it["ts"][k]), "split": it["t"]["split"], "rule": rule,
                       "window": "[t_FS - 72 h, t_FS]", "n_bins_window": int(len(st)),
                       "wsr_on_any": bool(on.any()), "n_bins_wsr_on": int(on.sum()),
                       "n_bins_wsr_on_health_ok": int((on & ok).sum()), "n_bins_health_ok": int(ok.sum()),
                       "wsr_on_sensor_series_any": bool(it["alarm_sensor"][lo:b + 1].any()),
                       "masked": bool(on.any() and not (on & ok).any())}
                g = tl[(tl["case"] == "B") & (tl["rule"] == rule) & (tl["node_id"] == nid)]
                for sid in sites["site_id"]:
                    lv = g[g["site_id"] == sid].set_index("timestamp")["level"].iloc[lo:b + 1].to_numpy()
                    ordered = [x for x in lv if x in ORDER]
                    row[f"max_level_{sid}"] = max(ordered, key=ORDER.get) if ordered else NODE_DEGRADED
                    adv = np.flatnonzero([ORDER.get(x, -1) >= ORDER["ADVISORY"] for x in lv])
                    row[f"lead_h_advisory_{sid}"] = float((len(lv) - 1 - adv[0]) / BPH) if len(adv) else np.nan
                rows.append(row)
    return pd.DataFrame(rows)


def q15_2b(ep):
    e = ep[ep["rule"] == "wsr"]
    n_on, n_mask = int(e["wsr_on_any"].sum()), int(e["masked"].sum())
    label = "WSR_NOT_ON" if n_on < 2 else ("WSR_MASKED" if n_mask >= 2 else "WSR_VISIBLE")
    return {"label": label, "n_episodes": int(len(e)), "n_wsr_on": n_on, "n_masked": n_mask,
            "rule": "masked: WSR on >= 1 bin in [t_FS - 72 h, t_FS] but no bin WSR on and health_ok; WSR_VISIBLE: <= 1 "
                    "masked among episodes with WSR on; WSR_MASKED: >= 2 masked; WSR_NOT_ON: WSR on in < 2 episodes"}


# ----------------------------------------------------------------------------- figure
def figure(items, states, tl, sites, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    plt.rcParams.update({"font.size": 7, "pdf.fonttype": 42})
    cols = M15.level_colors()
    lv_list = list(LEVEL_ORDER) + [NODE_DEGRADED]
    code = {lv: k for k, lv in enumerate(lv_list)}
    eps = [(it, k, b) for it in items for k, b in zip(it["cell"]["k"], it["cell"]["b"])]
    fig, axes = plt.subplots(2 * len(eps), 1, figsize=(7.5, 3.0 * len(eps)), squeeze=False,
                             gridspec_kw={"height_ratios": [2, 1] * len(eps)})
    for j, (it, k, b) in enumerate(eps):
        ax, axl = axes[2 * j, 0], axes[2 * j + 1, 0]
        nid = it["node"].node_id
        st = states[("wsr", nid)]
        lo, hi = max(0, b - 10 * 144), min(len(st), b + 3 * 144)
        tb = (np.arange(lo, hi) - b) / BPH
        xt, mt, _ = det.ws_score(st["value_60"].to_numpy())
        ax.plot(tb, xt[lo:hi], color="tab:blue", lw=0.8, label="x~60 (pipeline)")
        ax.plot(tb, mt[lo:hi], color="tab:green", lw=0.8, label="M(t)")
        ax.set_ylabel("độ ẩm 60 cm (%)")
        a2 = ax.twinx()
        a2.plot(tb, st["rain_72h"].iloc[lo:hi], color="tab:cyan", lw=0.8, label="mưa 72 h (mm)")
        a2.axhline(80, color="tab:cyan", ls=":", lw=0.6)
        a2.set_ylabel("mưa 72 h (mm)", color="tab:cyan")
        a3 = ax.twinx()
        a3.spines["right"].set_position(("outward", 38))
        fs = it["cell"]["fs"]
        hb = np.arange(lo // BPH, min(len(fs), hi // BPH + 1))
        a3.plot((BPH * (hb + 1) - 1 - b) / BPH, fs[hb], color="k", lw=1, label="FS")
        a3.axhline(1, color="k", ls=":", lw=0.6)
        a3.set_ylabel("FS")
        ax.axvline(0, color="k", ls=":", lw=0.8)
        ax.axvspan(-72, 0, color="0.9", zorder=-1)
        ax.set_title(f"{it['t']['site']} {it['t']['year']}: FS < 1 lúc {it['ts'][k]} UTC (cấu hình chính m14_2, "
                     f"nút k = 0, quy tắc wsr)")
        if j == 0:
            hs = [h for a in (ax, a2, a3) for h in a.get_legend_handles_labels()[0]]
            ax.legend(hs, [h.get_label() for h in hs], fontsize=6, ncol=4, loc="upper left")
        g = tl[(tl["case"] == "B") & (tl["rule"] == "wsr") & (tl["node_id"] == nid)]
        lvm = np.vstack([g[g["site_id"] == s].sort_values("timestamp")["level"].map(code).to_numpy()[lo:hi]
                         for s in sites["site_id"]])
        strips = np.vstack([np.where(st["wsr_alarm"].iloc[lo:hi], code["DANGER"], code["NORMAL"]),
                            np.where(st["health_ok"].iloc[lo:hi], code["NORMAL"], code[NODE_DEGRADED]), lvm])
        axl.imshow(strips, aspect="auto", interpolation="nearest", cmap=ListedColormap([cols[x] for x in lv_list]),
                   vmin=-0.5, vmax=len(lv_list) - 0.5, extent=(tb[0], tb[-1] + 1 / BPH, len(strips) - 0.5, -0.5))
        axl.set_yticks(range(len(strips)))
        axl.set_yticklabels(["wsr_alarm", "health_ok"] + [s.replace("SITE_", "") for s in sites["site_id"]])
        axl.axvline(0, color="k", ls=":", lw=0.8)
        axl.axvline(-72, color="k", ls=":", lw=0.5)
        axl.set_xlim(ax.get_xlim())
        axl.set_xlabel("giờ so với t_FS")
    fig.legend(handles=[Patch(fc=cols[x], label=x) for x in lv_list], loc="lower center", ncol=len(lv_list),
               frameon=False, bbox_to_anchor=(0.5, 0.012))
    fig.text(0.5, 0.003, "wsr_alarm: tím = bật; health_ok: xám = không. Sự thật là FS < 1 của mô hình m14_2, không phải "
             "sạt lở thật. SIMULATED_SENSOR; mưa GPM.", ha="center", fontsize=6)
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    for ext in ("png", "pdf"):
        fig.savefig(f"{path}.{ext}", dpi=150)
    plt.close(fig)


# ----------------------------------------------------------------------------- main
def context(sim, th):
    """m14_4 main() context, the same six inputs (not a function there)."""
    return {"sim": sim, "rho": float(th["W1_rho"]), "vgd": pd.read_csv(M2.VG).set_index("config").to_dict("index"),
            "gamma_d": float(pd.read_csv(M1.SOIL).iloc[0]["gamma_kN_m3"]),
            "site_df": pd.read_csv(os.path.join(M3.M142, "m14_2_sites.csv")).set_index("site"),
            "gpm": {"TT": M2.load_site_gpm("TT"), "MCC": rain_mod.load_gpm(M3.SITE_YB)}}


def refigure():
    """Layout-only redraw of the episode figure from the official fused timeline (D8): no node, pipeline, detector or
    level is recomputed; FS comes from m14_3 truth_cells as in the run."""
    sim = load_simulator_config()
    items, _ = main_seasons(context(sim, sim["thresholds"]["per_site"][M15.SITE]))
    tl = pd.read_parquet(os.path.join(OUT, P + "fused_timeline.parquet"))
    sites = pd.read_csv(M151_SITES)
    b = tl[(tl["case"] == "B") & (tl["rule"] == "wsr") & (tl["site_id"] == sites["site_id"].iloc[0])]
    states = {}
    for it in items:
        nid = f"HYD_{it['t']['site']}_{it['t']['year']}_k0"
        it["node"] = types.SimpleNamespace(node_id=nid)
        states[("wsr", nid)] = b[b["node_id"] == nid].sort_values("timestamp").reset_index(drop=True)
    figure(items, states, tl, sites, os.path.join(OUT, P + "fig_episodes"))
    print("figure redrawn from", os.path.join(OUT, P + "fused_timeline.parquet"))


def main(stage, out=None):
    global OUT, SMOKE
    SMOKE = stage == "smoke"
    dev = stage == "dev"
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    dirty = git("status", "--porcelain", "--", "src", "config", "experiments/fusion/m15", "tests")
    log(f"m15_2 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; "
        f"src/config/m15 scripts/tests uncommitted changes: {'yes' if dirty else 'none'}")
    sha = check_inputs()
    log(f"inputs SHA256: {sum(v['match'] for v in sha.values())}/{len(sha)} match")
    if not all(v["match"] for v in sha.values()):
        raise SystemExit(f"input SHA256 mismatch {[f for f, v in sha.items() if not v['match']]}: stop")
    ok_d, obs_d, wsr_p = wsr_params()
    log(f"G1(d) {'PASS' if ok_d else 'FAIL'}: {jdump(obs_d['checks'])}; WSR {jdump(wsr_p)}")
    if not ok_d:
        raise SystemExit("warning_config.yaml WSR != m14_4_selected.json: stop, do not re-select")
    sim = load_simulator_config()
    th = sim["thresholds"]["per_site"][M15.SITE]
    sites = pd.read_csv(M151_SITES)
    ctx = None if dev else context(sim, th)
    cfg = {"stage": stage, "plan_commit": plan_commit, "deviations_commit": dev_commit,
           "inputs_sha256": {f: v["expected"] for f, v in sha.items()}, "wsr": wsr_p, "wsr_config": obs_d["config"],
           "w1_w3": th, "w1_w3_source": "config/simulator_v1.yaml thresholds.per_site.YenBai_001 (m12_14 VAL)",
           "rules": RULES, "cases": CASES if not dev else {"A": CASES["A"] + f", node S1 i 24 (seed 9974), first "
                                                                             f"{DEV_DAYS} days"},
           "sites": sites[["site_id", "class_code", "class", "row", "col", "lon", "lat"]].to_dict("records"),
           "case_A": {"scenario": M15.SCENARIO, "rain": "SimNode.rain_input (GPM, simulator split)"},
           "case_B": {"config": M2.MAIN, "node": "m14_3 run_series k = 0 (seed 140000 + 10 r), Dv = 0",
                      "rain": "hourly HYDRUS rain (GPM day / 24), hour k in bin 6k (D-list)",
                      "truth": "m14_3 truth_cells, main cell; t_FS bin b = 6 (k + 1) - 1",
                      "window": "[b - 432, b]"} if not dev else None,
           "qc_health": "src/iot pipeline m12_6 as is (PLACEHOLDER_UNCALIBRATED)",
           "fusion": "src/fusion/spatial_temporal/matrix_fusion.py fuse() unchanged",
           "provenance": {"nodes": PROV_NODE, "rain": PROV_RAIN, "map": PROV_MAP, "hydrus": PROV_MODEL}}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log("experiment config written (before any node is made)")

    gates, ports = [], []
    # ---- case A
    nodes_a, index_a, envs, rain_a, idx_a, same, last_rx = case_a(dev, sim)
    qc, qa = pipeline(nodes_a, envs)
    states_a, tl_a = states_and_timeline("A", qc, idx_a, rain_a, th, wsr_p, sites,
                                         {nd.node_id: M15.SCENARIO for nd in nodes_a})
    ports += g1a_rows("A", nodes_a, states_a, len(index_a))
    log(f"case A: nodes {list(idx_a)} equal m13_1 {same}; quarantine {jdump(qa)}; "
        f"WSR on {[int(states_a[('wsr', n)]['wsr_alarm'].sum()) for n in idx_a]}")
    gates.append(gate_g2(tl_a, dev, last_rx))
    log(f"G2 {gates[-1]['status']}: {jdump(gates[-1]['observed'])}")
    tl, states_by_case, items = [tl_a], {"A": states_a}, []
    if not dev:
        nodes_b, items, envs_b, rain_b, idx_b, pb, run_rows = case_b(ctx, wsr_p)
        ports += pb + gate_g1c(items, wsr_p)
        qc_b, qb = pipeline(nodes_b, envs_b)
        states_b, tl_b = states_and_timeline("B", qc_b, idx_b, rain_b, th, wsr_p, sites,
                                             {nd.node_id: nd.info["run"] for nd in nodes_b})
        ports += g1a_rows("B", nodes_b, states_b, max(len(i) for i in idx_b.values()))
        log(f"case B: runs {jdump(run_rows)}; nodes {list(idx_b)}; quarantine {jdump(qb)}")
        tl.append(tl_b)
        states_by_case["B"] = states_b
    tl = pd.concat(tl, ignore_index=True).assign(stage=stage)
    ports.append({"check": "G1d_params_vs_m14_4_selected", "item": SELECTED, "pass": ok_d,
                  **{f"d_{k}": v for k, v in obs_d["checks"].items()}})
    pc = pd.DataFrame(ports)
    write_csv(pc, "port_check.csv")
    parts = {"a": pc["check"].str.startswith("G1a"), "b": pc["check"].str.startswith("G1b"),
             "c": pc["check"].str.startswith("G1c"), "d": pc["check"].str.startswith("G1d")}
    g1 = {k: ("PASS" if pc.loc[m, "pass"].astype(bool).all() else "FAIL") if m.any() else "NOT_APPLICABLE"
          for k, m in parts.items()}
    gates.append({"gate_id": "G1_PORT", "status": "FAIL" if "FAIL" in g1.values() else "PASS",
                  "observed": {"parts": g1, "rows": pc.to_dict("records")}})
    log(f"G1 {gates[-1]['status']}: {jdump(g1)}")
    gates.append({"gate_id": "G3_NEW_TESTS", **(lambda r: {"status": "PASS" if r["returncode"] == 0 else "FAIL",
                                                          "observed": {**r, "files": NEW_TESTS}})(pytest(*NEW_TESTS))})
    log(f"G3 {gates[-1]['status']}: {gates[-1]['observed']['summary']}")

    cols = ["case", "rule", "node_id", "site_id", "spatial_class", "outside_training_domain", "timestamp", "level",
            "temporal_class", "w1_alarm", "w3_alarm", "wsr_alarm", "health_ok", "rain_ok", "health_60", "health_tilt",
            "quality_flag_60", "quality_flag_tilt", "value_60", "value_tilt", "w1_score", "w3_score", "wsr_score",
            "rain_72h", "provenance", "spatial_provenance", "rain_source", "rain_provenance", "scenario", "stage"]
    tl = tl[cols].sort_values(["case", "rule", "site_id", "node_id", "timestamp"]).reset_index(drop=True)
    tl.to_parquet(os.path.join(OUT, P + "fused_timeline.parquet"), index=False)
    verdict = None
    if dev:
        gates.append({"gate_id": "G4_END_TO_END", "status": "NOT_APPLICABLE",
                      "observed": "dev checks G1(a), G1(d), G2, G3, G5 only (plan section 4)"})
    else:
        gates.append(gate_g4(tl, sites))
        log(f"G4 {gates[-1]['status']}: {jdump(gates[-1]['observed'])}")
        write_csv(level_durations(tl), "level_durations.csv")
        write_csv(wsr_health(states_by_case), "wsr_health.csv")
        ep = episode_levels(items, states_by_case["B"], tl, sites)
        write_csv(ep, "episode_levels.csv")
        vb = q15_2b(ep)
        verdict = {"Q15_2a": {"G1": gates[[g["gate_id"] for g in gates].index("G1_PORT")]["status"],
                              "G2": gates[[g["gate_id"] for g in gates].index("G2_BACKWARD_COMPATIBLE")]["status"]},
                   "Q15_2b": vb, "statement": MANDATORY}
        write_text(os.path.join(OUT, P + "verdict.json"), jdump(verdict, indent=2) + "\n")
        log(f"Q15_2b {jdump(vb)}")
        figure(items, states_by_case["B"], tl, sites, os.path.join(OUT, P + "fig_episodes"))
    r5 = pytest("tests/")
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    gates.append({"gate_id": "G5_TESTS_SMOKE", "status": "PASS" if r5["returncode"] == 0 and sm.returncode == 0
                  else "FAIL", "observed": {"pytest": r5, "smoke_returncode": sm.returncode,
                                            "smoke_tail": sm.stdout.strip().splitlines()[-3:]}})
    log(f"G5 {gates[-1]['status']}: {r5['summary']}; smoke rc {sm.returncode}")
    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] in ("PASS", "NOT_APPLICABLE") for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m15_2", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates,
                      "verdict": verdict and verdict["Q15_2b"]["label"], "mandatory_sentence": MANDATORY},
                     indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "rasterio", "matplotlib", "pyarrow",
                                                            "PyYAML")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    log(f"m15_2 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t0:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(M15.LOG) + "\n")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m15_2/m15_2_report.md first")
    dst = "artifacts/results/m15_2"
    os.makedirs(dst, exist_ok=True)
    allf = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in allf if os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]  # hash only
    for f in allf:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "not_mirrored_over_10MB": big,
         "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(os.path.join(OUT, f))}
                   for f in allf}}, indent=2) + "\n")
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(allf) - len(big)} files to {dst}; hash only: {big}")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "smoke", "official"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--mirror", action="store_true")
    ap.add_argument("--figure", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.figure:
        refigure()
    elif a.stage in ("dev", "smoke"):
        if not a.out:
            raise SystemExit(f"--stage {a.stage} needs --out outside results/m15_2")
        main(a.stage, a.out)
    elif a.stage == "official":
        main("official")
    else:
        ap.error("--stage or --mirror")
