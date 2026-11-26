"""m13_3: LEWS-Sim v1, one simulated dataset from three simulators (plan artifacts/decisions/m13_3_plan.md).

    python experiments/iot/m13/build_m13_3_sim_dataset.py --stage dev --out <dir outside results/> --nhat-run <dir>
    python experiments/iot/m13/build_m13_3_sim_dataset.py --stage full --nhat-run <dir>
    python experiments/iot/m13/build_m13_3_sim_dataset.py --mirror

Sources (every series SIMULATED_SENSOR; rain keeps its own provenance in rain_provenance):
- NODE_M13: src/iot/simulator simulate_node (called, not copied), branch C, GPM rain split "triangle", CALIBRATED sites
  of config/simulator_v1.yaml only, new seeds 13300 + i, splits as m12_15 (m12_11 rain_windows rule), plus the
  MCC_2017-08-02 replay of scenarios.yaml with its own seeds (split SCENARIO).
- HYDRUS_PWP3: the OK columns of results/pwp3_1/sim, by reference (path + SHA256); the reader maps them at read time.
  rain_t0_utc is rebuilt with pwp3_1's own forcing() (branch pwp3-sim2real, loaded read-only) and checked.
- BOX_NHAT_REIMPL: m13_3_box_reimpl.py (re-implementation of Hoang Khac Anh Nhat's M1-M5), checked against one run
  of his original code outside the repo (G3); no output of the original code is written anywhere in the repo.
No model is trained and no threshold is chosen. Experimental prototype; no operational claim.
"""
import argparse
import dataclasses
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m13"))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))
sys.path.insert(0, os.path.abspath("tests/iot"))

import m13_3_box_reimpl as BOX  # noqa: E402
import m13_3_dataset as DS  # noqa: E402
from src.iot.ingestion.contract_v2 import load_contract  # noqa: E402
from src.iot.simulator import rain as rain_mod  # noqa: E402
from src.iot.simulator.export import SIMULATED_SENSORS, to_long_v2  # noqa: E402
from src.iot.simulator.node import NodeConfig, load_scenarios, scenario_configs, simulate_node  # noqa: E402
from src.iot.simulator.params import load_simulator_config  # noqa: E402

OUT, P = DS.OUT, DS.P
PLAN = "artifacts/decisions/m13_3_plan.md"
DEV = "artifacts/decisions/m13_3_deviations.md"
PLAN_SHA256 = "13d2ac3ae9c322349462d4763942811c5e743e9f6caacedbbbacb9e4ecce573e"  # main 510589b, recorded in env
NHAT_REPO, NHAT_COMMIT = "https://github.com/HoangKhacAnhNhat/simulation", "a11fa63"
NHAT_CLONE = os.path.join(tempfile.gettempdir(), "m13_3_nhat")
NHAT_FILES = ("rainfall_moisture_simulation_v2.py", "pore_pressure_module_3.py", "module_4_motion_model.py")
PWP_BRANCH, PWP_COMMIT = "origin/pwp3-sim2real", "4073c5137a8b1dd890c654c761ab5f0df29fe6c8"
PWP_SCRIPT = "experiments/pwp/pwp3_1/build_sim_corpus.py"
PWP_SIM = "results/pwp3_1/sim"
M131_S1 = "results/m13_1/m13_1_scenario_S1_nodes.parquet"
SCENARIO = "MCC_2017-08-02"
SEED_BASE = 13300
SPLIT_IDX = {"TRAIN": (0, 24), "VAL": (24, 32), "TEST": (32, 48)}
YEARS = {"TRAIN": [2017, 2018], "VAL": list(range(2019, 2024)), "TEST": list(range(2010, 2017))}
DEV_I = (0, 24, 32)
DEV_BOX = ("HIGH_40mmh_30min", "LOW_20mmh_10min")  # the only SLIDING scenario and the mildest one
DEV_HYDRUS_N = 12
BOX_T0 = pd.Timestamp("2025-01-01 00:00", tz="UTC")
TOL_G2, TOL_G3 = 1e-12, 1e-9
H_SUB = 6  # overlap: every 6th HYDRUS hour (memory), all depths
RAIN_PROV = {"D2": "THIRD_PARTY_SENSOR", "D3": "THIRD_PARTY_SENSOR", "D4": "THIRD_PARTY_SENSOR",
             "GPM": "HISTORICAL_REMOTE_SENSING"}
ATTRIBUTION = ("Phần hộp đất là bản cài đặt lại mô phỏng M1–M5 của Hoàng Khắc Anh Nhật (repo "
               "HoangKhacAnhNhat/simulation, commit a11fa63); phương trình, hằng số và kịch bản là của tác giả.")
LIMITS = ("Bộ dữ liệu này hoàn toàn là mô phỏng (SIMULATED_SENSOR). Không dùng nó để tuyên bố khả năng dự báo sạt lở, "
          "độ ẩm hay áp lực nước ngoài thực tế. Mọi kết quả mô hình học trên bộ này là cận trên trong mô phỏng và phải "
          "ghi như vậy. Huấn luyện ở một nguồn rồi chấm ở nguồn khác chỉ đo khoảng cách giữa hai bộ mô phỏng, không đo "
          "khả năng chuyển sang dữ liệu thật.")
TEST_DIRS = ("tests/iot", "tests/fusion", "tests/temporal", "tests/dashboard", "tests/db", "tests/lsa", "tests/pwp")
LOG = []


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def git(*args, cwd=None):
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd).stdout.strip()


def jdump(x, **kw):
    return json.dumps(x, ensure_ascii=False, default=lambda v: v.tolist() if isinstance(v, np.ndarray) else
                      (v.item() if hasattr(v, "item") else str(v)), **kw)


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def nan_equal(a, b, tol=0.0):
    """NaN-aware equality of two arrays (invariant 6: NaN == NaN here); numbers within tol, others exactly."""
    a, b = np.asarray(a), np.asarray(b)
    if a.shape != b.shape:
        return False
    if a.dtype.kind in "fc" or b.dtype.kind in "fc":
        a, b = a.astype(float), b.astype(float)
        na, nb = np.isnan(a), np.isnan(b)
        return bool((na == nb).all() and (np.abs(a[~na] - b[~na]) <= tol).all())
    return bool((a == b).all())


def frames_equal(x, y, tol=0.0):
    if list(x.columns) != list(y.columns) or len(x) != len(y):
        return False, "columns or length"
    for c in x.columns:
        if not nan_equal(x[c].to_numpy(), y[c].to_numpy(), tol):
            return False, c
    return True, ""


# ----------------------------------------------------------------------------- G1 inputs
def gate_g1(dev):
    sim = load_simulator_config()
    gpm = {}
    for site, files in sim["gpm"]["files"].items():
        for f in files:
            got = rain_mod.sha256_lf(f["path"])
            gpm[f["path"]] = {"sha256_lf": got, "match": got == f["sha256_lf"]}
    man = json.load(open(os.path.join(PWP_SIM, "pwp3_1_sim_manifest.json"), encoding="utf-8"))
    files = list(man["files"].items())
    bad = [p for p, h in files if not os.path.exists(p) or DS.sha256(p) != h]
    runs = pd.read_csv(os.path.join(PWP_SIM, "pwp3_1_sim_runs.csv"))
    ok = runs[runs["status"] == "OK"]
    runs_vs_man = bool((ok["sha256"].to_numpy() == np.array([man["files"].get(p) for p in ok["path"]])).all())
    clone_head = git("rev-parse", "HEAD", cwd=NHAT_CLONE)
    clone_dirty = git("status", "--porcelain", cwd=NHAT_CLONE)
    repo = os.path.abspath(".")
    outside = not os.path.abspath(NHAT_CLONE).lower().startswith(repo.lower())
    obs = {"gpm_files": len(gpm), "gpm_all_match": all(v["match"] for v in gpm.values()),
           "pwp3_1_manifest_files": len(files), "pwp3_1_files_mismatch": bad[:10], "pwp3_1_n_mismatch": len(bad),
           "pwp3_1_n_ok_columns": int(len(ok)), "runs_sha_equal_manifest": runs_vs_man,
           "nhat_clone": NHAT_CLONE, "nhat_head": clone_head, "nhat_clone_unmodified": clone_dirty == "",
           "nhat_clone_outside_repo": outside}
    ok1 = (obs["gpm_all_match"] and not bad and runs_vs_man and clone_head.startswith(NHAT_COMMIT)
           and clone_dirty == "" and outside)
    return ok1, obs, gpm, man


# ----------------------------------------------------------------------------- seeds
def used_seeds():
    """Every node seed of m12_7-m16_x: run_m13_1_port.used_seeds() (m12_7-m12_23), the m13_1 and m13_2 sets, probe
    seeds, m14_3/m14_4 (140000 + 10 r + k), m14_5 (150000 + 10 r' + k, bounded by 160000), m15_1 dev seeds."""
    import run_m13_1_port as M131  # experiments/iot/m13 (imports the m12 scripts; reference only, unchanged)
    s = set(M131.used_seeds())
    s |= set(range(9624, 9640)) | set(range(9724, 9848)) | set(range(9924, 9930)) | set(range(9974, 9977))  # m13_1
    s |= set(range(12024, 12100)) | set(range(12524, 12532))  # m13_2
    s |= set(range(99000, 99060)) | set(range(140000, 142095)) | set(range(150000, 160000)) | set(range(15500, 15600))
    return s


def calibrated_sites(sim):
    return [s for s, v in sim["sites"].items() if v["verdict"] == "CALIBRATED"]


def node_specs(sites, dev):
    """m12_11 rain_windows rule with the CALIBRATED sites: site-years by year then site; node k (by name) gets site-year
    k mod |site-years|; start = 1 May + rng(10000 + seed).integers(0, 94) days (rain.window_start)."""
    rows = []
    for split, (a, b) in SPLIT_IDX.items():
        sy = [(y, s) for y in YEARS[split] for s in sites]
        idx = [i for i in range(a, b) if not dev or i in DEV_I]
        for k, i in enumerate(sorted(idx, key=lambda i: f"N_{SEED_BASE + i}")):
            seed = SEED_BASE + i
            year, site = sy[k % len(sy)]
            start, off = rain_mod.window_start(seed, year)
            rows.append({"split": split, "i": i, "seed": seed, "site": site, "year": year, "start_offset_days": off,
                         "start_date": str(start.date()), "node_id": f"N_{seed}"})
    return rows


# ----------------------------------------------------------------------------- NODE_M13
def node_frame(nd, split):
    n = nd.n
    t_rel = np.arange(n, dtype=np.int64) * 600
    df = pd.DataFrame({"source_sim": "NODE_M13", "provenance": DS.PROV, "regime": DS.REGIME["NODE_M13"],
                       "series_id": nd.node_id, "split": split, "t_rel_s": t_rel, "timestamp_utc": nd.index,
                       "sampling_s": 600.0, "rain_mm": np.asarray(nd.rain_input[:n], float),
                       "rain_provenance": "HISTORICAL_REMOTE_SENSING"})
    for k, d in enumerate((20, 40, 60)):
        df[f"vwc_rawpct_{d}cm_meas"] = nd.X[:, k]
        df[f"vwc_rawpct_{d}cm_true"] = nd.theta[:, k]
        df[f"label_{d}cm"] = nd.labs[:, k].astype(str)
    df["tilt_deg_meas"] = nd.tilt
    df["temp_degc_meas"] = nd.temp
    df["rh_pct_meas"] = nd.rh
    df["raindrop_score_meas"] = nd.raindrop
    df["deformation_mm_true"] = nd.D
    df["packet_lost"] = nd.lost.astype(bool)
    df["danger"] = nd.theta[:, 2] >= nd.params["theta_crit"]
    return df


def node_series_row(nd, split, spec):
    p = nd.params
    return {"series_id": nd.node_id, "source_sim": "NODE_M13", "regime": DS.REGIME["NODE_M13"], "split": split,
            "seed": int(nd.seed), "seed_rule": "simulate_node(NodeConfig): rng(seed), constrain rng(40000 + seed), "
            "GPM start hours rng(20000 + seed), window rng(10000 + seed)", "site_or_scenario": spec,
            "clock_kind": "SIM_GPM_DATE", "start_utc": nd.index[0], "n_steps": int(nd.n), "sampling_s": 600.0,
            "failed": bool(nd.failed), "failed_at_utc": p["t_f_utc"] or None, "fold_loso": -1,
            "rain_source": f"GPM|{nd.site}", "rain_provenance": "HISTORICAL_REMOTE_SENSING",
            "params_json": jdump({k: v for k, v in p.items() if not isinstance(v, (list, dict))}, sort_keys=True)}


def build_nodes(sim, dev):
    specs = node_specs(calibrated_sites(sim), dev)
    cfgs = [(s["split"], f"{s['site']} {s['year']}", NodeConfig(i=s["i"], seed_base=SEED_BASE, branch="C",
                                                                 site=s["site"], start_date=s["start_date"],
                                                                 year=s["year"], node_id=s["node_id"]))
            for s in specs]
    cfgs += [("SCENARIO", SCENARIO, dataclasses.replace(c, node_id=f"N_{c.node_id}")) for c in scenario_configs(SCENARIO)]
    frames, rows, nodes, g2 = {s: [] for s in DS.NODE_SPLITS}, [], [], []
    for split, spec, cfg in cfgs:
        nd = simulate_node(cfg, sim)
        df = node_frame(nd, split)
        eq, col = frames_equal(df, node_frame(simulate_node(cfg, sim), split))  # G2: same seed twice, exact
        g2.append({"series_id": nd.node_id, "seed": nd.seed, "rows": len(df), "rerun_equal": eq, "first_diff": col})
        frames[split].append(df)
        rows.append(node_series_row(nd, split, spec))
        if split == "SCENARIO":
            nodes.append(nd)
    return specs, {k: pd.concat(v, ignore_index=True) for k, v in frames.items() if v}, rows, nodes, pd.DataFrame(g2)


def mcc_check(nodes, frame, contract):
    """G2: measured channels of the 3 MCC nodes equal to_long_v2 of the same nodes (and the m13_1 S1 file)."""
    cmap = {"soil_moisture_20cm": "vwc_rawpct_20cm_meas", "soil_moisture_40cm": "vwc_rawpct_40cm_meas",
            "soil_moisture_60cm": "vwc_rawpct_60cm_meas", "temperature": "temp_degc_meas", "humidity": "rh_pct_meas",
            "rotation_x": "tilt_deg_meas", "rain_raw": "raindrop_score_meas"}
    assert set(cmap) == set(SIMULATED_SENSORS)
    m131 = pd.read_parquet(M131_S1) if os.path.exists(M131_S1) else None
    out = []
    for nd in nodes:
        lv = to_long_v2(nd, contract)
        mine = frame[frame["series_id"] == nd.node_id].reset_index(drop=True)
        for s, col in cmap.items():
            v = lv[lv["sensor"] == s].sort_values("timestamp")
            same_t = bool((v["timestamp"].to_numpy() == mine["timestamp_utc"].to_numpy()).all())
            d = np.abs(v["value"].to_numpy() - mine[col].to_numpy())
            row = {"series_id": nd.node_id, "seed": nd.seed, "sensor": s, "column": col, "n": len(v),
                   "timestamps_equal": same_t, "nan_pattern_equal": nan_equal(np.isnan(v["value"].to_numpy()),
                                                                             np.isnan(mine[col].to_numpy())),
                   "max_abs_diff": float(np.nanmax(d)) if np.isfinite(d).any() else 0.0}
            if m131 is not None:
                r = m131[m131["node_id"] == nd.node_id.removeprefix("N_")].sort_values("timestamp")
                fcol = "tilt_deg" if s == "rotation_x" else s  # m13_1 S1 file names the tilt channel tilt_deg
                row["m13_1_file_equal"] = nan_equal(r[fcol].to_numpy(), mine[col].to_numpy(), TOL_G2)
            out.append(row)
    df = pd.DataFrame(out)
    ok = bool(df["timestamps_equal"].all() and df["nan_pattern_equal"].all() and (df["max_abs_diff"] <= TOL_G2).all()
              and (m131 is None or df["m13_1_file_equal"].all()))
    return ok, df


# ----------------------------------------------------------------------------- BOX_NHAT_REIMPL
def box_tables(res):
    parts = []
    for k, (sid, g) in enumerate(sorted(res["box"].items())):
        t_rel = np.rint(g["time_min"].to_numpy() * 60).astype(np.int64)
        df = pd.DataFrame({"source_sim": "BOX_NHAT_REIMPL", "provenance": DS.PROV, "regime": DS.REGIME["BOX_NHAT_REIMPL"],
                           "series_id": f"B_{sid}", "split": "ALL", "t_rel_s": t_rel,
                           "timestamp_utc": BOX_T0 + pd.to_timedelta(t_rel, unit="s"), "sampling_s": 60.0,
                           "rain_mm": g["rain_mmh"].to_numpy() * BOX.DT_MIN / 60.0,
                           "rain_provenance": "SIMULATED_SENSOR",
                           "vwc_m3m3_true": g["theta"], "vwcdelayed_m3m3_true": g["theta_d"],
                           "wetness_01_true": g["wetness"], "pwp_kpa_true": g["u"],
                           "accmag_g_meas": g["m4_acc_mean_g"], "dynrms_g_meas": g["m4_dyn_rms_g"],
                           "dynvar_m2s4_meas": g["m4_dyn_var_m2s4"], "gyrorms_degs_meas": g["m4_gyro_rms_degs"],
                           "tiltref_deg_true": g["m4_tilt_mean_deg"], "m4_state": g["m4_state"].astype(str),
                           "c2drive_01_true": g["c2_drive"], "c2activation_01_true": g["c2_act"],
                           "c2rms_g_true": g["c2_rms_g"], "c2gyro_degs_true": g["c2_gyro_degs"],
                           "c2tilt_deg_true": g["c2_tilt_deg"], "c2_state": g["c2_state"].astype(str),
                           "m5a_state": g["m5a_state"].astype(str), "m5b_state": g["m5b_state"].astype(str)})
        parts.append(df)
    box = pd.concat(parts, ignore_index=True)
    raw = res["raw"]
    idx = np.arange(len(raw), dtype=np.int64)
    imu = pd.DataFrame({"source_sim": "BOX_NHAT_REIMPL", "provenance": DS.PROV, "regime": DS.REGIME["BOX_NHAT_REIMPL"],
                        "series_id": "B_IMU_M4A1", "split": "ALL", "t_rel_s": idx // BOX.FS_HZ,
                        "timestamp_utc": BOX_T0 + pd.to_timedelta(idx * (1000 // BOX.FS_HZ), unit="ms"),
                        "sampling_s": 1.0 / BOX.FS_HZ, "rain_mm": 0.0, "rain_provenance": "SIMULATED_SENSOR",
                        "sample_idx": idx, "tiltref_deg_true": raw["tilt_deg"], "m4_state": raw["state"].astype(str)})
    for k in ("ax", "ay", "az"):
        imu[f"{k}_ms2_meas"] = raw[f"{k}_ms2"]
    for k in ("gx", "gy", "gz"):
        imu[f"{k}_degs_meas"] = raw[f"{k}_degs"]
    for k in ("ax", "ay", "az", "gx", "gy", "gz"):
        imu[f"{k}_count_meas"] = raw[f"{k}_raw"]
    return box, imu


def box_series_rows(res):
    rows = []
    for k, (sid, g) in enumerate(sorted(BOX.scenarios().items())):
        if sid not in res["box"]:
            continue
        r0, d = g
        rows.append({"series_id": f"B_{sid}", "source_sim": "BOX_NHAT_REIMPL", "regime": DS.REGIME["BOX_NHAT_REIMPL"],
                     "split": "ALL", "seed": -1, "seed_rule": "deterministic M1-M3, C2, M5; M4 features from the "
                     "B_IMU_M4A1 stream (seed 42)", "site_or_scenario": sid, "clock_kind": "SIM_ARBITRARY",
                     "start_utc": BOX_T0 + pd.Timedelta(minutes=1), "n_steps": len(res["box"][sid]), "sampling_s": 60.0,
                     "failed": None, "fold_loso": k,  # SLIDING is a rule label (m5b_state), not a modelled failure
                     "rain_source": "CONSTANT", "rain_provenance": "SIMULATED_SENSOR",
                     "params_json": jdump({"intensity_mm_h": r0, "duration_min": d, "t_rain_start_min": BOX.T_RAIN0,
                                           "post_rain_min": BOX.POST_MIN, "theta0": BOX.TH0}, sort_keys=True)})
    rows.append({"series_id": "B_IMU_M4A1", "source_sim": "BOX_NHAT_REIMPL", "regime": DS.REGIME["BOX_NHAT_REIMPL"],
                 "split": "ALL", "seed": BOX.M4_SEED, "seed_rule": "numpy default_rng(42): phases, then acc noise, then "
                 "gyro noise (author's M4 seed)", "site_or_scenario": "M4-A1 schedule (shared by all 6 scenarios)",
                 "clock_kind": "SIM_ARBITRARY", "start_utc": BOX_T0, "n_steps": len(res["raw"]),
                 "sampling_s": 1.0 / BOX.FS_HZ, "failed": None, "fold_loso": -1, "rain_source": "NONE",
                 "rain_provenance": "SIMULATED_SENSOR",
                 "params_json": jdump({"fs_hz": BOX.FS_HZ, "total_min": BOX.M4_TOTAL_MIN, "amp": BOX.AMP,
                                       "state_start_min": BOX.STATE_START_MIN}, sort_keys=True)})
    return rows


def gate_g3(res, run_dir, only):
    """Re-implementation vs one run of the original code (outside the repo); nothing of that run is saved."""
    src_same = all(open(os.path.join(run_dir, f), "rb").read() == open(os.path.join(NHAT_CLONE, f), "rb").read()
                   for f in NHAT_FILES)
    rd3, rd4 = os.path.join(run_dir, "results_module_3"), os.path.join(run_dir, "results_module_4")
    o3 = pd.read_csv(os.path.join(rd3, "module_1_2_3_all_scenarios.csv"))
    k = ["scenario_id", "time_min"]
    c4 = pd.read_csv(os.path.join(rd4, "M4_C4_integrated_dataset.csv")).sort_values(k)
    m5a = pd.read_csv(os.path.join(rd4, "M5_event_dataset.csv")).sort_values(k)
    m5b = pd.read_csv(os.path.join(rd4, "M5B_event_dataset.csv")).sort_values(k)
    d = {"theta_m2": 0.0, "pwp_m3": 0.0, "theta_d_wetness_m3": 0.0, "c1_c2": 0.0}
    lab = {"m5a_rows": 0, "m5a_equal": 0, "m5b_rows": 0, "m5b_equal": 0, "m4_c2_state_equal": True}
    feat = dict(zip(BOX.FEAT_COLS, ["acc_magnitude_mean_g", "dynamic_rms_g", "dynamic_variance_m_s4",
                                    "gyro_rms_deg_s", "tilt_reference_mean_deg"]))
    for sid in only:
        f, g = res["full"][sid], o3[o3["scenario_id"] == sid].sort_values("time_min")
        assert len(f) == len(g)
        d["theta_m2"] = max(d["theta_m2"], float(np.abs(f["theta"].to_numpy() - g["moisture_vwc_m3_m3"].to_numpy()).max()))
        d["pwp_m3"] = max(d["pwp_m3"], float(np.abs(f["u"].to_numpy()
                                                     - g["pore_pressure_positive_kpa_synthetic"].to_numpy()).max()))
        d["theta_d_wetness_m3"] = max(d["theta_d_wetness_m3"], float(max(
            np.abs(f["theta_d"].to_numpy() - g["delayed_moisture_vwc_m3_m3"].to_numpy()).max(),
            np.abs(f["wetness"].to_numpy() - g["wetness_drive_0_1"].to_numpy()).max())))
        b = res["box"][sid]
        cc = c4[c4["scenario_id"] == sid]
        assert len(b) == len(cc) and (b["time_min"].to_numpy() == cc["time_min"].to_numpy()).all()
        pairs = [(f"m4_{a}", f"m4_{o}") for a, o in feat.items()] + [
            ("c2_drive", "c2_pressure_drive_0_1"), ("c2_act", "c2_motion_activation_0_1"),
            ("c2_rms_g", "c2_dynamic_rms_g_synthetic"), ("c2_gyro_degs", "c2_gyro_rms_deg_s_synthetic"),
            ("c2_tilt_deg", "c2_tilt_deg_synthetic")]
        d["c1_c2"] = max([d["c1_c2"]] + [float(np.abs(b[a].to_numpy() - cc[o].to_numpy()).max()) for a, o in pairs])
        lab["m4_c2_state_equal"] &= bool((b["m4_state"].to_numpy() == cc["motion_state"].to_numpy()).all()
                                         and (b["c2_state"].to_numpy() == cc["c2_motion_state"].to_numpy()).all())
        a_ = m5a[m5a["scenario_id"] == sid]["event_state"].to_numpy()
        b_ = m5b[m5b["scenario_id"] == sid]["event_state_m5b"].to_numpy()
        lab["m5a_rows"] += len(a_)
        lab["m5a_equal"] += int((b["m5a_state"].to_numpy() == a_).sum())
        lab["m5b_rows"] += len(b_)
        lab["m5b_equal"] += int((b["m5b_state"].to_numpy() == b_).sum())
    raw = pd.read_csv(os.path.join(rd4, "M4_A1_raw_signals.csv"))
    r = res["raw"]
    phys = [("tilt_deg", "tilt_reference_deg")] + [(f"a{x}_ms2", f"a{x}_m_s2") for x in "xyz"] + [
        (f"g{x}_degs", f"g{x}_deg_s") for x in "xyz"]
    imu = {"n_samples": len(r), "n_samples_original": len(raw),
           "max_abs_diff_physical": float(max(np.abs(r[a].to_numpy() - raw[o].to_numpy()).max() for a, o in phys)),
           "raw_counts_equal": bool(all((r[f"{k}{x}_raw"].to_numpy() == raw[f"{k}{x}_raw"].to_numpy()).all()
                                        for k in "ag" for x in "xyz")),
           "state_equal": bool((r["state"].to_numpy() == raw["state"].to_numpy()).all())}
    fo = pd.read_csv(os.path.join(rd4, "M4_A2_features_10s.csv"))
    imu["max_abs_diff_features_10s"] = float(max(np.abs(res["feats"][a].to_numpy() - fo[o].to_numpy()).max()
                                                 for a, o in feat.items()))
    obs = {"run_dir": run_dir, "run_sources_equal_clone": src_same, "scenarios": list(only), "max_abs_diff": d,
           "labels": lab, "imu_seeded": True, "imu": imu, "tolerance": TOL_G3}
    ok = (src_same and all(v <= TOL_G3 for v in d.values()) and lab["m5a_equal"] == lab["m5a_rows"] > 0
          and lab["m5b_equal"] == lab["m5b_rows"] > 0 and lab["m4_c2_state_equal"] and len(r) == len(raw)
          and imu["max_abs_diff_physical"] <= TOL_G3 and imu["raw_counts_equal"] and imu["state_equal"]
          and imu["max_abs_diff_features_10s"] <= TOL_G3)
    return ok, obs


# ----------------------------------------------------------------------------- HYDRUS_PWP3
def load_pwp_module():
    """pwp3_1 build_sim_corpus.py at a pinned commit of pwp3-sim2real, read with `git show` into a temp file and
    imported read-only (its rain_sources / spec / forcing / holdout are called; nothing is copied into the repo)."""
    src = git("show", f"{PWP_COMMIT}:{PWP_SCRIPT}")
    assert src, f"cannot read {PWP_SCRIPT} at {PWP_COMMIT}"
    tmp = os.path.join(tempfile.mkdtemp(prefix="m13_3_pwp_"), "pwp3_1_build_sim_corpus.py")
    write_text(tmp, src + "\n")
    spec = importlib.util.spec_from_file_location("pwp3_1_build_sim_corpus", tmp)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, DS.sha256(tmp)


def hydrus_series(dev, man):
    """Series rows of the OK columns, with the rebuilt rain_t0_utc and its checks."""
    bsc, bsc_sha = load_pwp_module()
    hashes = bsc.check_rain_hashes()
    sources, gpm = bsc.rain_sources()
    n_starts = {k: len(bsc.window_starts(v)) for k, v in sources.items()}
    sources = {k: v for k, v in sources.items() if n_starts[k] > 0}
    n_starts["GPM|YenBai_001"] = len(bsc.gpm_starts(gpm))
    runs = pd.read_csv(os.path.join(PWP_SIM, "pwp3_1_sim_runs.csv")).set_index("col")
    cols = pd.read_csv(os.path.join(PWP_SIM, "pwp3_1_sim_columns.csv")).set_index("col")
    n_cols = int(man["n_columns"])
    hold = bsc.holdout(n_cols)
    ok_cols = [int(c) for c in runs.index[runs["status"] == "OK"]]
    if dev:
        ok_cols = ok_cols[:DEV_HYDRUS_N]
    rows, chk = [], []
    for c in ok_cols:
        sp = bsc.spec(c, n_cols, sorted(sources), n_starts)
        cr, rr = cols.loc[c], runs.loc[c]
        spec_ok = (sp["rain_source"] == cr["rain_source"] and sp["rain_start"] == cr["rain_start_idx"]
                   and abs(sp["rain_scale"] - cr["rain_scale"]) < 1e-12 and sp["top"]["cls"] == cr["top_cls"]
                   and (c in hold) == (cr["split"] == "holdout"))
        rain, pet, times = bsc.forcing(sp, sources, gpm)
        t0 = pd.Timestamp(times[0])
        t0 = t0.tz_localize("UTC") if t0.tzinfo is None else t0.tz_convert("UTC")
        import pyarrow.parquet as pq
        rp = pq.read_table(rr["path"], columns=["rain_mm"]).column(0).to_numpy()[:bsc.N_OUT]
        rain_eq = bool((rp == rain[bsc.H_YEAR:].astype(np.float32)).all())
        known = rr["rain_t0_utc"]
        t0_known_eq = None if pd.isna(known) else bool(
            (pd.Timestamp(known).tz_localize("UTC") if pd.Timestamp(known).tzinfo is None else pd.Timestamp(known)) == t0)
        grp = sp["rain_source"].split("|")[0]
        layered = bool(cr["layered"])
        rows.append({"series_id": f"H_col_{c:04d}", "source_sim": "HYDRUS_PWP3", "regime": DS.REGIME["HYDRUS_PWP3"],
                     "split": "HOLDOUT" if cr["split"] == "holdout" else "TRAIN", "seed": c,
                     "seed_rule": "pwp3_1: column default_rng([17, col]); noise default_rng([17, col, j]); holdout "
                     "default_rng(17).permutation(1200)[:240]", "site_or_scenario": sp["rain_source"],
                     "clock_kind": "SIM_RAIN_T0", "start_utc": t0, "n_steps": int(bsc.N_OUT), "sampling_s": 3600.0,
                     "failed": None, "fold_loso": -1, "rain_source": sp["rain_source"], "rain_provenance": RAIN_PROV[grp],
                     "source_path": rr["path"], "source_sha256": rr["sha256"], "pwp3_1_split": cr["split"],
                     "top_cls": cr["top_cls"], "bot_cls": cr["bot_cls"] if layered else None, "layered": layered,
                     "boundary_cm": float(cr["boundary_cm"]) if layered else np.nan,
                     "top_ths": float(cr["top_ths"]), "bot_ths": float(cr["bot_ths"]) if layered else np.nan,
                     "hyst_drawn": bool(rr["hyst_drawn"]), "hyst_used": bool(rr["hyst_used"]), "solver": rr["solver"],
                     "twin_status": rr["twin_status"] if isinstance(rr["twin_status"], str) else "",
                     "params_json": jdump({k: cr[k] for k in cols.columns if pd.notna(cr[k])}, sort_keys=True)})
        chk.append({"col": c, "spec_equal_columns_csv": bool(spec_ok), "rain_equal_parquet": rain_eq,
                    "t0_utc": str(t0), "t0_known_equal": t0_known_eq})
    chk = pd.DataFrame(chk)
    obs = {"pwp_commit": PWP_COMMIT, "pwp_script_sha256": bsc_sha, "rain_input_hashes_match": all(
        v["match"] for v in hashes.values()), "n_series": len(rows), "spec_all_equal": bool(chk["spec_equal_columns_csv"].all()),
           "rain_all_equal": bool(chk["rain_equal_parquet"].all()), "n_t0_known": int(chk["t0_known_equal"].notna().sum()),
           "t0_known_all_equal": bool(chk["t0_known_equal"].dropna().astype(bool).all()),
           "holdout_seen_note": "hold-out columns were seen in pwp3_1 and pwp3_1b"}
    ok = obs["rain_input_hashes_match"] and obs["spec_all_equal"] and obs["rain_all_equal"] and obs["t0_known_all_equal"]
    return ok, obs, rows, chk


# ----------------------------------------------------------------------------- dictionary, crosswalk
def ch(source, table, column, quantity, unit, depth, kind, basis, origin, label_kind="", note=""):
    return {"source_sim": source, "table": table, "column": column, "quantity": quantity, "unit": unit,
            "depth_cm": depth, "kind": kind, "physics_basis": basis, "origin": origin, "label_kind": label_kind,
            "note": note}


def common_channels(source, table, rain_origin, rain_note):
    B = "experiments/iot/m13/build_m13_3_sim_dataset.py"
    meta = [("source_sim", "nguồn mô phỏng"), ("provenance", "nhãn nguồn (luôn SIMULATED_SENSOR)"),
            ("regime", "chế độ vật lý"), ("series_id", "mã chuỗi"), ("split", "tập"),
            ("t_rel_s", "giây từ đầu chuỗi"), ("timestamp_utc", "đồng hồ mô phỏng (clock_kind ở bảng chuỗi)"),
            ("rain_provenance", "provenance của mưa đầu vào")]
    unit = {"t_rel_s": "s", "timestamp_utc": "UTC"}
    basis = {"t_rel_s": "TIME_SCHEDULE", "timestamp_utc": "TIME_SCHEDULE", "rain_provenance": "RAIN_INPUT"}
    rows = [ch(source, table, c, q, unit.get(c, ""), np.nan, "META", basis.get(c, ""), B) for c, q in meta]
    rows.append(ch(source, table, "sampling_s", "bước lấy mẫu", "s", np.nan, "META", "TIME_SCHEDULE", B))
    rows.append(ch(source, table, "rain_mm", "mưa đầu vào trong bước", "mm", np.nan, "INPUT", "RAIN_INPUT",
                   rain_origin, note=rain_note))
    return rows


def channels():
    N, Nf = "src/iot/simulator/node.py simulate_node", "experiments/iot/m13/build_m13_3_sim_dataset.py node_frame"
    rows = common_channels("NODE_M13", "node", f"{N} (rain.gpm_rain, triangle)",
                           "không bị che khi mất gói")
    for d in (20, 40, 60):
        rows += [ch("NODE_M13", "node", f"vwc_rawpct_{d}cm_meas", "độ ẩm đất thô", "percent_raw", d, "MEASURED_SIM",
                    "NOISE_MODEL", f"{N} -> sensor.apply (X)", note="chưa hiệu chuẩn, không đổi sang m³/m³; NaN khi mất gói"),
                 ch("NODE_M13", "node", f"vwc_rawpct_{d}cm_true", "độ ẩm đất thật (thang % thô của cảm biến)",
                    "percent_raw", d, "TRUE_STATE", "BUCKET_MODEL", f"{N} -> hydrology (theta)"),
                 ch("NODE_M13", "node", f"label_{d}cm", "nhãn ô m12_2", "", d, "LABEL", "RULE_ON_CHANNELS",
                    f"{N} -> sensor.apply (labs)", "RULE_ON_CHANNELS",
                    "CLEAN, AMBIGUOUS_100, FAULT_ZERO, FAULT_STARTUP, FAULT_GAP theo số đo")]
    rows += [ch("NODE_M13", "node", "tilt_deg_meas", "góc nghiêng", "deg", np.nan, "MEASURED_SIM", "DEFORMATION_LAW",
                f"{N} -> sensor.apply (tilt = tilt0 + c·D + nhiễu)"),
             ch("NODE_M13", "node", "temp_degc_meas", "nhiệt độ không khí", "degC", np.nan, "MEASURED_SIM", "NOISE_MODEL",
                f"{N} -> sensor.apply (temp)"),
             ch("NODE_M13", "node", "rh_pct_meas", "độ ẩm không khí", "percent_rh", np.nan, "MEASURED_SIM",
                "NOISE_MODEL", f"{N} -> sensor.apply (rh)"),
             ch("NODE_M13", "node", "raindrop_score_meas", "cảm biến giọt mưa", "raw_score", np.nan, "MEASURED_SIM",
                "RAIN_INPUT", f"{N} -> sensor.apply (raindrop)"),
             ch("NODE_M13", "node", "deformation_mm_true", "biến dạng", "mm", np.nan, "TRUE_STATE", "DEFORMATION_LAW",
                f"{N} -> hydrology (D, luật m12_7)"),
             ch("NODE_M13", "node", "packet_lost", "mất gói", "", np.nan, "META", "NOISE_MODEL",
                f"{N} -> sensor.draw (Gilbert–Elliott, mất nhiều ngày)"),
             ch("NODE_M13", "node", "danger", "θ₆₀ thật ≥ θ_crit", "", 60, "LABEL", "BUCKET_MODEL", Nf,
                "MODEL_TRUTH", "định nghĩa m12_15; gần với kênh đo 60 cm")]
    H = "results/pwp3_1/sim col_NNNN.parquet (pwp3_1 build_sim_corpus.py, branch pwp3-sim2real); mapped by m13_3_dataset.hydrus_wide"
    rows += common_channels("HYDRUS_PWP3", "hydrus", f"{H} rain_mm (forcing × rain_scale)",
                            "mưa trạm D2/D3/D4 (THIRD_PARTY_SENSOR) hoặc GPM YenBai_001 (HISTORICAL_REMOTE_SENSING)")
    rows.append(ch("HYDRUS_PWP3", "hydrus", "pet_mm", "bốc hơi tiềm năng", "mm", np.nan, "INPUT", "RAIN_INPUT",
                   f"{H} pet_mm", note="đất trống, hình sin theo năm (pwp3_1 D5)"))
    hd = {"theta_true": ("độ ẩm thể tích thật", "m3/m3", "TRUE_STATE", "RICHARDS_HYDRUS", ""),
          "psi_true_kPa": ("áp lực nước thật ψ", "kPa", "TRUE_STATE", "RICHARDS_HYDRUS",
                           "có dấu: âm = lực hút; file gốc đã lưu dấu âm nên không đổi dấu lúc đọc"),
          "vwc_obs": ("độ ẩm đo", "m3/m3", "MEASURED_SIM", "NOISE_MODEL", "θ + offset + gain + drift + noise"),
          "target_kPa": ("ψ đo (tensiometer hoặc MPS)", "kPa", "MEASURED_SIM", "NOISE_MODEL",
                         "cắt về [−100; 0]; NaN khi ngoài dải đo (pwp3_1 D5)"),
          "e_offset": ("thành phần sai số offset", "m3/m3", "ERROR_COMPONENT", "NOISE_MODEL", ""),
          "e_gain": ("thành phần sai số gain", "m3/m3", "ERROR_COMPONENT", "NOISE_MODEL", ""),
          "e_drift": ("thành phần sai số trôi", "m3/m3", "ERROR_COMPONENT", "NOISE_MODEL", ""),
          "e_noise": ("thành phần nhiễu AR(1) + gai", "m3/m3", "ERROR_COMPONENT", "NOISE_MODEL", ""),
          "psi_noise_kPa": ("nhiễu ψ", "kPa", "ERROR_COMPONENT", "NOISE_MODEL", ""),
          "sensor_type": ("loại cảm biến ψ", "", "META", "NOISE_MODEL", "1 = MPS, 0 = tensiometer"),
          "theta_nohyst": ("độ ẩm thật, bản chạy đối chứng không trễ thủy lực", "m3/m3", "TRUE_STATE",
                           "RICHARDS_HYDRUS", "NaN nếu cột không có bản đối chứng"),
          "psi_nohyst_kPa": ("ψ thật, bản chạy đối chứng không trễ thủy lực", "kPa", "TRUE_STATE", "RICHARDS_HYDRUS",
                             "NaN nếu cột không có bản đối chứng; có dấu")}
    for src, pat in DS.H_PER_DEPTH.items():
        q, u, k, b, note = hd[src]
        rows += [ch("HYDRUS_PWP3", "hydrus", pat.format(d=d), q, u, d, k, b, f"{H} {src}", note=note) for d in DS.H_DEPTHS]
    R = "experiments/iot/m13/m13_3_box_reimpl.py"
    rows += common_channels("BOX_NHAT_REIMPL", "box_1min", f"{R} m1_rain (R·Δt/60)", "mưa hằng số theo kịch bản")
    rows += [ch("BOX_NHAT_REIMPL", "box_1min", "vwc_m3m3_true", "độ ẩm thể tích θ", "m3/m3", np.nan, "TRUE_STATE",
                "BUCKET_MODEL", f"{R} m2_theta (M2)"),
             ch("BOX_NHAT_REIMPL", "box_1min", "vwcdelayed_m3m3_true", "độ ẩm trễ θ_d (τ = 8 phút)", "m3/m3", np.nan,
                "TRUE_STATE", "DELAY_FORMULA", f"{R} m3_pressure (M3)"),
             ch("BOX_NHAT_REIMPL", "box_1min", "wetness_01_true", "kích hoạt ẩm W", "0-1", np.nan, "TRUE_STATE",
                "DELAY_FORMULA", f"{R} m3_pressure (M3)"),
             ch("BOX_NHAT_REIMPL", "box_1min", "pwp_kpa_true", "áp lực nước lỗ rỗng dương u", "kPa", np.nan,
                "TRUE_STATE", "DELAY_FORMULA", f"{R} m3_pressure (M3)", note="≥ 0; là một hàm của θ (F5)"),
             ch("BOX_NHAT_REIMPL", "box_1min", "accmag_g_meas", "|a| trung bình", "g", np.nan, "MEASURED_SIM",
                "TIME_SCHEDULE", f"{R} m4_features + run_scenario",
                note="đặc trưng cửa sổ 10 s của B_IMU_M4A1 nội suy tuyến tính về phút (C1 gốc)"),
             ch("BOX_NHAT_REIMPL", "box_1min", "dynrms_g_meas", "RMS gia tốc động", "g", np.nan, "MEASURED_SIM",
                "TIME_SCHEDULE", f"{R} m4_features + run_scenario", note="cửa sổ 10 s nội suy về phút (C1 gốc)"),
             ch("BOX_NHAT_REIMPL", "box_1min", "dynvar_m2s4_meas", "phương sai |a_dyn|", "m2/s4", np.nan,
                "MEASURED_SIM", "TIME_SCHEDULE", f"{R} m4_features + run_scenario", note="cửa sổ 10 s nội suy về phút"),
             ch("BOX_NHAT_REIMPL", "box_1min", "gyrorms_degs_meas", "RMS vận tốc góc", "deg/s", np.nan,
                "MEASURED_SIM", "TIME_SCHEDULE", f"{R} m4_features + run_scenario", note="cửa sổ 10 s nội suy về phút"),
             ch("BOX_NHAT_REIMPL", "box_1min", "tiltref_deg_true", "góc nghiêng tham chiếu trung bình", "deg", np.nan,
                "TRUE_STATE", "TIME_SCHEDULE", f"{R} m4_features + run_scenario", note="cửa sổ 10 s nội suy về phút"),
             ch("BOX_NHAT_REIMPL", "box_1min", "m4_state", "trạng thái tham chiếu M4-A1", "", np.nan, "LABEL",
                "TIME_SCHEDULE", f"{R} m4_raw (lịch 10/180/230 phút), cửa sổ gần nhất", "MODEL_TRUTH",
                "đặt sẵn theo thời gian, không do mưa hay PWP"),
             ch("BOX_NHAT_REIMPL", "box_1min", "c2drive_01_true", "PWP chuẩn hóa D (C2)", "0-1", np.nan,
                "TRUE_STATE", "DEFORMATION_LAW", f"{R} c2_coupling", note="giả thuyết liên kết PWP → chuyển động"),
             ch("BOX_NHAT_REIMPL", "box_1min", "c2activation_01_true", "kích hoạt chuyển động A (C2)", "0-1", np.nan,
                "TRUE_STATE", "DEFORMATION_LAW", f"{R} c2_coupling", note="giả thuyết, trễ τ_m = 2 phút"),
             ch("BOX_NHAT_REIMPL", "box_1min", "c2rms_g_true", "RMS chuyển động theo C2", "g", np.nan, "TRUE_STATE",
                "DEFORMATION_LAW", f"{R} c2_coupling", note="ánh xạ minh họa từ A, không nhiễu"),
             ch("BOX_NHAT_REIMPL", "box_1min", "c2gyro_degs_true", "RMS gyro theo C2", "deg/s", np.nan, "TRUE_STATE",
                "DEFORMATION_LAW", f"{R} c2_coupling", note="ánh xạ minh họa từ A"),
             ch("BOX_NHAT_REIMPL", "box_1min", "c2tilt_deg_true", "góc nghiêng theo C2", "deg", np.nan, "TRUE_STATE",
                "DEFORMATION_LAW", f"{R} c2_coupling", note="ánh xạ minh họa từ A"),
             ch("BOX_NHAT_REIMPL", "box_1min", "c2_state", "trạng thái đáp ứng C2", "", np.nan, "LABEL",
                "RULE_ON_CHANNELS", f"{R} c2_coupling", "RULE_ON_CHANNELS", "ngưỡng 0 / 0,25 / 0,75 trên A"),
             ch("BOX_NHAT_REIMPL", "box_1min", "m5a_state", "trạng thái M5-A (tức thời)", "", np.nan, "LABEL",
                "RULE_ON_CHANNELS", f"{R} m5a", "RULE_ON_CHANNELS", "quy tắc trên A, W, u, R"),
             ch("BOX_NHAT_REIMPL", "box_1min", "m5b_state", "trạng thái M5-B (= event_label của tác giả)", "", np.nan,
                "LABEL", "RULE_ON_CHANNELS", f"{R} m5b", "RULE_ON_CHANNELS",
                "máy trạng thái, hysteresis, dwell 2 phút trên A, W, u, R (F4)")]
    rows += common_channels("BOX_NHAT_REIMPL", "box_imu_10hz", f"{R} (M4-A1 không có đầu vào mưa)",
                            "luôn 0: M4-A1 không có mưa; 0 theo quy ước để cột bắt buộc không null")
    rows += [ch("BOX_NHAT_REIMPL", "box_imu_10hz", "sample_idx", "chỉ số mẫu 10 Hz", "", np.nan, "META",
                "TIME_SCHEDULE", f"{R} m4_raw", note="t_rel_s = sample_idx // 10 (int64 không giữ được 0,1 s)"),
             ch("BOX_NHAT_REIMPL", "box_imu_10hz", "tiltref_deg_true", "góc nghiêng tham chiếu φ", "deg", np.nan,
                "TRUE_STATE", "TIME_SCHEDULE", f"{R} m4_raw"),
             ch("BOX_NHAT_REIMPL", "box_imu_10hz", "m4_state", "trạng thái tham chiếu M4-A1", "", np.nan, "LABEL",
                "TIME_SCHEDULE", f"{R} m4_raw", "MODEL_TRUTH", "lịch đặt sẵn 10/180/230 phút")]
    for ax in ("ax", "ay", "az"):
        rows.append(ch("BOX_NHAT_REIMPL", "box_imu_10hz", f"{ax}_ms2_meas", f"gia tốc {ax[1]}", "m/s2", np.nan,
                       "MEASURED_SIM", "TIME_SCHEDULE", f"{R} m4_raw", note="trọng lực + động + nhiễu Gauss"))
    for ax in ("gx", "gy", "gz"):
        rows.append(ch("BOX_NHAT_REIMPL", "box_imu_10hz", f"{ax}_degs_meas", f"vận tốc góc {ax[1]}", "deg/s", np.nan,
                       "MEASURED_SIM", "TIME_SCHEDULE", f"{R} m4_raw", note="dφ/dt + dao động + nhiễu Gauss"))
    for ax in ("ax", "ay", "az", "gx", "gy", "gz"):
        rows.append(ch("BOX_NHAT_REIMPL", "box_imu_10hz", f"{ax}_count_meas", f"số đếm RAW {ax}", "count", np.nan,
                       "MEASURED_SIM", "TIME_SCHEDULE", f"{R} m4_raw", note="±2 g → 16 384 LSB/g; ±250 °/s → 131 LSB/(°/s)"))
    return pd.DataFrame(rows)


def crosswalk():
    rows = [("NODE_M13", "danger", "θ₆₀ thật ≥ θ_crit của nút (m12_15)", "vwc_rawpct_60cm_true, params theta_crit",
             "MODEL_TRUTH"),
            ("NODE_M13", "failed / failed_at_utc (bảng chuỗi)", "D ≥ D_fail khi θ₆₀ ở trên θ_crit; chuỗi dừng ở lúc "
             "phá hủy (luật biến dạng giả định m12_7, không phải sạt lở thật)", "deformation_mm_true", "MODEL_TRUTH"),
            ("NODE_M13", "label_20cm / label_40cm / label_60cm", "nhãn ô m12_2: CLEAN, AMBIGUOUS_100 (= 100), "
             "FAULT_ZERO, FAULT_STARTUP (0 trong 6 ô đầu phiên), FAULT_GAP (mất gói)", "vwc_rawpct_*_meas, packet_lost",
             "RULE_ON_CHANNELS"),
            ("BOX_NHAT_REIMPL", "m4_state", "STABLE / WATER_ACCUMULATION / DEFORMATION / SLIDING theo lịch 10/180/230 "
             "phút của M4-A1; mọi kịch bản dài ≤ 160 phút nên chỉ có STABLE và WATER_ACCUMULATION", "thời gian",
             "MODEL_TRUTH"),
            ("BOX_NHAT_REIMPL", "c2_state", "NO_MOTION / EARLY / DEFORMATION / SLIDING_RESPONSE theo A ở 0; 0,25; "
             "0,75", "c2activation_01_true", "RULE_ON_CHANNELS"),
            ("BOX_NHAT_REIMPL", "m5a_state", "M5-A: SLIDING khi A ≥ 0,75; DEFORMATION khi A ≥ 0,25; WATER khi R > 0 "
             "hoặc W > 0,01 hoặc u ≥ 0,05 kPa; ngược lại STABLE", "c2activation_01_true, wetness_01_true, "
             "pwp_kpa_true, rain_mm", "RULE_ON_CHANNELS"),
            ("BOX_NHAT_REIMPL", "m5b_state", "M5-B (event_label của tác giả): máy trạng thái liền kề, hysteresis "
             "0,25/0,15 và 0,75/0,60, dwell 2 phút", "c2activation_01_true, wetness_01_true, pwp_kpa_true, rain_mm",
             "RULE_ON_CHANNELS"),
            ("HYDRUS_PWP3", "(không có nhãn)", "pwp3_1 không sinh nhãn; mục tiêu học của pwp3_1 là ψ đo", "", "")]
    return pd.DataFrame(rows, columns=["source_sim", "label", "definition", "based_on", "label_kind"]).assign(
        equivalent_to="")


# ----------------------------------------------------------------------------- overlap (Q13_3b)
def wet_runs(rain_mm, sampling_s):
    """Intensities (mm/h) of wet steps and durations (h) of maximal runs of wet steps."""
    r = np.asarray(rain_mm, float)
    wet = r > 0
    inten = r[wet] / (sampling_s / 3600.0)
    if not wet.any():
        return inten, np.array([])
    d = np.diff(np.r_[0, wet.astype(int), 0])
    return inten, (np.flatnonzero(d == -1) - np.flatnonzero(d == 1)) * sampling_s / 3600.0


def overlap_table(samples):
    """samples: {quantity: (unit, {source: values})} -> per-source percentiles and pairwise 5-95 intersections."""
    rows = []
    for q, (unit, by) in samples.items():
        pct = {}
        for s, v in by.items():
            v = np.concatenate(v) if isinstance(v, list) else np.asarray(v)
            v = v[np.isfinite(v)]
            p5, p50, p95 = np.percentile(v, [5, 50, 95])
            pct[s] = (p5, p95)
            rows.append({"quantity": q, "unit": unit, "row_kind": "SOURCE", "source_a": s, "source_b": "", "n": len(v),
                         "p5": p5, "p50": p50, "p95": p95})
        names = sorted(pct)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                lo, hi = max(pct[a][0], pct[b][0]), min(pct[a][1], pct[b][1])
                w = max(hi - lo, 0.0)
                rows.append({"quantity": q, "unit": unit, "row_kind": "PAIR", "source_a": a, "source_b": b,
                             "inter_lo": lo if w > 0 else np.nan, "inter_hi": hi if w > 0 else np.nan,
                             "inter_width": w, "frac_of_a": w / (pct[a][1] - pct[a][0]) if pct[a][1] > pct[a][0] else np.nan,
                             "frac_of_b": w / (pct[b][1] - pct[b][0]) if pct[b][1] > pct[b][0] else np.nan})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- G4
def table_checks(df, name, chans, table):
    bad = DS.check_required(df)
    want = set(chans.loc[chans["table"] == table, "column"])
    have = set(df.columns)
    if have - want:
        bad.append(f"columns without dictionary row: {sorted(have - want)}")
    if want - have:
        bad.append(f"dictionary rows without column: {sorted(want - have)}")
    return {"table": name, "rows": len(df), "problems": bad}


def hydrus_pass(rows, chans, samples):
    """One read per HYDRUS file: schema, dictionary, sign (psi < 0 where theta < theta_s - 0.01), overlap samples."""
    checks, sign = [], {"n_checked": 0, "n_violations": 0, "series_with_violation": []}
    for m in rows:
        df = DS.hydrus_wide(m["source_path"], m)
        checks.append(table_checks(df, m["series_id"], chans, "hydrus"))
        nv = 0
        for d in DS.H_DEPTHS:
            ths = m["bot_ths"] if m["layered"] and d > m["boundary_cm"] else m["top_ths"]
            th, ps = df[f"vwc_m3m3_{d}cm_true"].to_numpy(), df[f"psi_kpa_{d}cm_true"].to_numpy()
            sel = th < ths - 0.01
            sign["n_checked"] += int(sel.sum())
            nv += int((ps[sel] >= 0).sum())
        sign["n_violations"] += nv
        if nv:
            sign["series_with_violation"].append(m["series_id"])
        inten, dur = wet_runs(df["rain_mm"].to_numpy(), 3600.0)
        samples["rain_intensity"][1].setdefault("HYDRUS_PWP3", []).append(inten)
        samples["rain_event_duration"][1].setdefault("HYDRUS_PWP3", []).append(dur)
        samples["vwc_m3m3"][1].setdefault("HYDRUS_PWP3", []).append(
            np.concatenate([df[f"vwc_m3m3_{d}cm_true"].to_numpy()[::H_SUB] for d in DS.H_DEPTHS]).astype(float))
        samples["water_pressure_kpa"][1].setdefault("HYDRUS_PWP3", []).append(
            np.concatenate([df[f"psi_kpa_{d}cm_true"].to_numpy()[::H_SUB] for d in DS.H_DEPTHS]).astype(float))
    return checks, sign


# ----------------------------------------------------------------------------- G5
def gate_g5(dev):
    dirs = ["tests/iot/test_m13_3_dataset.py"] if dev else list(TEST_DIRS)
    res = []
    for d in dirs:  # one folder at a time (low-memory machine, CLAUDE.md)
        r = subprocess.run([sys.executable, "-m", "pytest", d, "-q", "-p", "no:cacheprovider"], capture_output=True,
                           text=True)
        tail = (r.stdout.strip().splitlines() or [""])[-1]
        res.append({"target": d, "returncode": r.returncode, "summary": tail})
    diff = git("diff", "--name-only", "main", "--", "src/", "config/")
    ok = all(x["returncode"] == 0 for x in res) and diff == ""
    return ok, {"pytest": res, "git_diff_main_src_config": diff.splitlines()}


# ----------------------------------------------------------------------------- datasheet, manifest
def datasheet(stats, gates, man, overlap):
    def g(gid):
        return next(x["status"] for x in gates if x["gate_id"] == gid)

    comp = "\n".join(f"| `{r['file']}` | {r['source']} | {r['split']} | {r['series']} | {r['rows']:,} |".replace(",", " ")
                     for r in stats)
    ov = overlap[overlap["row_kind"] == "PAIR"]
    ovl = "\n".join(f"| {r.quantity} | {r.source_a} × {r.source_b} | {r.inter_width:.3g} | "
                    f"{r.frac_of_a:.2f} | {r.frac_of_b:.2f} |" for r in ov.itertuples())
    return f"""# Datasheet: LEWS-Sim v1 (m13_3)

Theo khung *Datasheets for Datasets* (Gebru và cộng sự, 2021), như m12_15. Tệp này do `build_m13_3_sim_dataset.py`
sinh. SHA256, số dòng và seed của từng tệp nằm trong `m13_3_dataset_manifest.json`.

**Không dùng cho vận hành.** Đây là dữ liệu mô phỏng của một prototype nghiên cứu, chưa kiểm chứng ngoài thực địa. Không
được dùng để ra quyết định cảnh báo cho người hay công trình.

## Giới hạn (chốt trước ở plan mục 6, chép nguyên)
{LIMITS}

Thêm:
- Ba nguồn có chế độ vật lý không chồng nhau theo thiết kế. Ghép ba nguồn là để quản lý chung (một schema, một
  datasheet, một manifest), không tạo ra một miền dữ liệu liên tục. Mức chồng lấn thật được báo ở
  `m13_3_regime_overlap.csv`.
- Ở nút, `danger` dựa trên θ₆₀ thật, nên gần với kênh đo 60 cm. Phá hủy theo một luật biến dạng giả định (m12_7), không
  phải sạt lở thật.
- HYDRUS: 635 trên 1 200 cột hội tụ, nên đất sét nặng gần như vắng mặt. Nhiễu trong cùng cấp hạt hẹp hơn trong bài
  Carsel & Parrish. Hold-out đã được nhìn (pwp3_1, pwp3_1b).
- Hộp đất: PWP là hàm của θ; IMU theo lịch đặt sẵn; nhãn là quy tắc trên kênh; chỉ có 6 kịch bản tất định, và chỉ một
  kịch bản tới SLIDING. Bản cài đặt lại đúng với code gốc ở mức G3, không được kiểm với hộp đất thật.
- Mưa: nút dùng GPM 0,1° chia theo ngày; HYDRUS dùng mưa trạm Puerto Rico và Oregon cùng GPM Yên Bái; hộp đất dùng mưa
  hằng số. Không nguồn nào là mưa đo tại một sườn dốc Việt Nam.

## Ghi công
{ATTRIBUTION}

Nguồn tham số từng mục (tài liệu, hoặc code với file và dòng): `m13_3_box_params_source.md`. Code của tác giả không được
chép vào repo; đầu ra của code gốc không được lưu.

## Mục đích dùng
Được dùng:
- **U1, kiểm thử hệ thống:** chạy chuỗi xử lý (QC, health, đặc trưng, cảnh báo, dashboard) ở hai thang thời gian, trên
  dữ liệu có sự thật mô hình.
- **U2, chuẩn trong mô phỏng:** huấn luyện và chấm *trong cùng một nguồn*, với tập chia ở mục Tách tập. Kết quả ghi là
  "cận trên trong mô phỏng".
- **U3, khoảng cách giữa hai mô phỏng:** huấn luyện ở một nguồn, chấm ở nguồn khác. Kết quả ghi là "khoảng cách giữa
  hai bộ mô phỏng", không phải khả năng chuyển sang dữ liệu thật.

Không được dùng:
- **F1:** để tuyên bố khả năng dự báo sạt lở, độ ẩm hay áp lực nước ngoài thực tế.
- **F2:** để chọn ngưỡng cảnh báo rồi báo cáo ngưỡng đó như đã kiểm định.
- **F3:** để gộp với dữ liệu `THIRD_PARTY_SENSOR` hay `PHYSICAL_SENSOR_LAB` mà không giữ nhãn nguồn.
- **F4:** để huấn luyện mô hình dự đoán nhãn M5 từ kênh M2–M4 rồi gọi đó là học được trạng thái mái dốc. Nhãn M5 là quy
  tắc trên chính các kênh đó.
- **F5:** để dự đoán PWP của hộp đất từ θ rồi gọi đó là cảm biến ảo đã kiểm chứng. PWP ở M3 là một hàm của θ.

## Thành phần
| Tệp | Nguồn | Tập | Chuỗi | Dòng |
|---|---|---|---|---|
{comp}

Bảng đi kèm: `m13_3_series.parquet` (một dòng mỗi chuỗi: seed, site hoặc kịch bản, tham số, `clock_kind`, ngày bắt đầu,
số bước, `failed`, `fold_loso`; với HYDRUS thêm đường dẫn và SHA256 của file pwp3_1), `m13_3_channels.csv` (từ điển
kênh: đại lượng, đơn vị, độ sâu, `kind`, `physics_basis`, `origin`, `label_kind`), `m13_3_label_crosswalk.csv` (mọi nhãn;
`equivalent_to` để trống: không nhãn nào của hai nguồn được coi là tương đương), `m13_3_regime_overlap.csv`.

Schema chung: mọi bảng có `source_sim`, `provenance` (luôn `SIMULATED_SENSOR`), `regime`, `series_id` (tiền tố `N_`,
`H_`, `B_`), `split`, `t_rel_s`, `timestamp_utc`, `sampling_s`, `rain_mm` (mưa đầu vào của bước, không bị che khi mất
gói), `rain_provenance`. Tên kênh: `<đại lượng>_<đơn vị>[_<độ sâu>cm]_<meas|true>`; thành phần sai số có đuôi `_err`.
Không quy đổi đơn vị giữa các nguồn: độ ẩm của nút là % thô chưa hiệu chuẩn. Áp lực nước có dấu: dương là áp lực nước lỗ
rỗng, âm là lực hút; ψ của HYDRUS đã có dấu âm trong file gốc; PWP hộp đất ≥ 0. Nguồn nào không có đại lượng thì không có
cột đó.

Đọc: `experiments/iot/m13/m13_3_dataset.py` — `load(source, split=None)`; `load_many(sources, allow_mixed=False)` báo
`ValueError` khi trộn nguồn mà không đặt cờ, và khi đặt cờ thì chỉ nối bảng (không lấy mẫu lại, không điền cột).
HYDRUS không được chép: hàm đọc kiểm SHA256 rồi ánh xạ file pwp3_1 sang schema chung lúc đọc.

## Cách sinh
- **`NODE_M13`** (`FIELD_SLOPE_10MIN`, 600 s, 60 ngày): `simulate_node` của `src/iot/simulator` (m13_1), nhánh C, mưa
  GPM IMERG ngày tách 10 phút dạng tam giác, ngưỡng và nhiễu theo `config/simulator_v1.yaml`, chỉ site `CALIBRATED`
  ({", ".join(man["node"]["sites"])}). Seed `13300 + i`, kiểm không trùng seed m12_7–m16_x. Chuỗi dừng ở lúc phá hủy.
  Thêm 3 nút `MCC_2017-08-02` của `scenarios.yaml` với seed gốc 9974–9976 (split `SCENARIO`). Đồng hồ `SIM_GPM_DATE`.
- **`HYDRUS_PWP3`** (`SOIL_COLUMN_1D_HOURLY`, 3 600 s, 3 năm): 635 cột HYDRUS-1D OK của pwp3_1 (Richards, Mualem–van
  Genuchten, 25 % có trễ thủy lực), lớp cảm biến có từng thành phần sai số. Đồng hồ `SIM_RAIN_T0` = giờ đầu ra đầu tiên
  của cửa sổ mưa; 624 cột khôi phục ở pwp3_1 D10 không ghi giá trị này nên m13_3 dựng lại bằng `forcing()` của pwp3_1
  và kiểm với mưa trong parquet (deviation).
- **`BOX_NHAT_REIMPL`** (`LAB_BOX_1MIN`, 60 s; IMU 0,1 s): M1 mưa hằng số; M2 bể chứa một lớp; M3 θ trễ τ = 8 phút và
  PWP dương chặn ở 8 kPa; M4 IMU kiểu MPU6050 ở 10 Hz theo lịch trạng thái đặt sẵn (seed 42 của tác giả), một chuỗi
  240 phút dùng chung cho cả 6 kịch bản; C2 liên kết giả thuyết PWP → chuyển động; M5-A và M5-B nhãn theo quy tắc. Đồng
  hồ `SIM_ARBITRARY` (2025-01-01 00:00 UTC).

## Tách tập và lý do
- Nút: TRAIN i = 0–23 (GPM 2017–2018), VAL i = 24–31 (2019–2023), TEST i = 32–47 (2010–2016), theo quy tắc cửa sổ của
  m12_11/m12_15; SCENARIO = 3 nút MCC.
- HYDRUS: giữ cách chia của pwp3_1: `HOLDOUT` = 20 % số cột chọn theo seed 17 (123 cột OK), `TRAIN` = phần còn lại.
  Hold-out đã được nhìn ở pwp3_1 và pwp3_1b.
- Hộp đất: `split = ALL`. Sáu kịch bản quá ít để tách TEST; gợi ý bỏ một kịch bản (`fold_loso` 0–5 trong bảng chuỗi).
  Chuỗi IMU dùng chung cho mọi kịch bản (`fold_loso = -1`).
- Không trộn tập theo chiều ngang: mỗi TRAIN/VAL/TEST/HOLDOUT chỉ chứa chuỗi của một nguồn.

## Chồng lấn giữa các chế độ (Q13_3b, chi tiết ở `m13_3_regime_overlap.csv`)
Độ rộng phần giao của khoảng 5–95 và tỉ lệ so với khoảng của mỗi nguồn:

| Đại lượng | Cặp | Độ rộng giao | Tỉ lệ của A | Tỉ lệ của B |
|---|---|---|---|---|
{ovl}

## Bằng chứng (m13_3)
G0 {g("G0_PERMISSION")}, G1 {g("G1_INPUTS")}, G2 {g("G2_NODE")}, G3 {g("G3_BOX_REIMPL")}, G4 {g("G4_SCHEMA")},
G5 {g("G5_TESTS")}, G6 {g("G6_DATASHEET_MANIFEST")} (`m13_3_gate_result.json`). Bước này không huấn luyện mô hình và
không chọn ngưỡng.

## Giấy phép và trích dẫn
Hộp đất: xem Ghi công; repo của tác giả không có giấy phép, nên chỉ có bản cài đặt lại từ phương trình, có sự đồng ý của
tác giả (G0). Mưa nút: NASA GPM IMERG V07 (Huffman và cộng sự, NASA GES DISC). Nhiễu cảm biến nút và HYDRUS: bộ dữ liệu
LoRaWAN của Pukrongta và cộng sự (CC BY 4.0). HYDRUS: mưa trạm của pwp1 (D2/D3/D4) và tham số đất Carsel & Parrish (1988).
Bộ dữ liệu không được commit vào repo.
"""


# ----------------------------------------------------------------------------- main
def main(stage, out, run_dir):
    global OUT
    dev = stage == "dev"
    OUT = out or DS.OUT
    os.makedirs(OUT, exist_ok=True)
    t_start = time.time()
    plan_sha = DS.sha256(PLAN)
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    head = git("rev-parse", "HEAD")
    dirty = git("status", "--porcelain", "--", "src", "config", "experiments/iot/m13", "tests")
    log(f"m13_3 start; stage {stage}; out {OUT}; plan {plan_commit} sha256 {plan_sha}; deviations {dev_commit}; "
        f"HEAD {head}; uncommitted src/config/m13/tests: {'yes' if dirty else 'none'}")
    assert plan_sha == PLAN_SHA256, "plan file changed"
    sim, contract = load_simulator_config(), load_contract()
    gates = []

    # G0
    first = open(DEV, encoding="utf-8").read().splitlines()[:2]
    ok0 = (len(first) == 2 and first[0].startswith("G0 (2026-11-26): Quynh báo Anh Nhật \"đồng ý dùng repo\"")
           and "Đúng, đồng ý cả hai" in first[1])
    gates.append({"gate_id": "G0_PERMISSION", "status": "PASS" if ok0 else "FAIL", "observed": {"first_lines": first}})
    log(f"G0 {gates[-1]['status']}: {first}")
    if not ok0:
        raise SystemExit("G0 FAIL: plan section 1 (BOX_PENDING_PERMISSION path not implemented in this run)")

    # G1
    ok1, o1, gpm_sha, pman = gate_g1(dev)
    gates.append({"gate_id": "G1_INPUTS", "status": "PASS" if ok1 else "FAIL", "observed": o1})
    log(f"G1 {gates[-1]['status']}: {jdump(o1)}")
    if not ok1:
        write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
        raise SystemExit("G1 FAIL: input mismatch, stop (prompt step 0.4)")

    # seeds (before any node is made)
    used = used_seeds()
    specs = node_specs(calibrated_sites(sim), dev)
    new = [s["seed"] for s in specs]
    full_new = [SEED_BASE + i for i in range(48)]
    seed_ok = len(set(full_new)) == 48 and not set(full_new) & used and all(s in full_new for s in new)
    seeds_obs = {"new": [min(full_new), max(full_new), len(full_new)], "n_used_checked": len(used),
                 "overlap": sorted(set(full_new) & used), "scenario_seeds": [c.seed for c in scenario_configs(SCENARIO)],
                 "sites": calibrated_sites(sim)}
    log(f"seeds: {jdump(seeds_obs)}")
    if not seed_ok:
        raise SystemExit("seed overlap with an earlier step: stop (plan section 2)")

    # NODE_M13 + G2
    t1 = time.time()
    specs, node_tabs, node_rows, mcc_nodes, g2rows = build_nodes(sim, dev)
    okm, mcc = mcc_check(mcc_nodes, node_tabs["SCENARIO"], contract)
    mcc.to_csv(os.path.join(OUT, P + "g2_mcc_check.csv"), index=False, lineterminator="\n")
    g2rows.to_csv(os.path.join(OUT, P + "g2_rerun_check.csv"), index=False, lineterminator="\n")
    ok2 = bool(g2rows["rerun_equal"].all()) and okm and seed_ok
    o2 = {"n_nodes": len(g2rows), "rerun_all_equal": bool(g2rows["rerun_equal"].all()), "seeds": seeds_obs,
          "mcc_equal_to_long_v2": okm, "mcc_max_abs_diff": float(mcc["max_abs_diff"].max()),
          "mcc_m13_1_file_compared": "m13_1_file_equal" in mcc, "tolerance": TOL_G2,
          "seconds": round(time.time() - t1, 1)}
    gates.append({"gate_id": "G2_NODE", "status": "PASS" if ok2 else "FAIL", "observed": o2})
    log(f"G2 {gates[-1]['status']}: {jdump(o2)}")
    stats = []
    for split, df in node_tabs.items():
        name = DS.FILES["NODE_M13"][split]
        df.to_parquet(os.path.join(OUT, name), index=False)
        stats.append({"file": name, "source": "NODE_M13", "split": split, "series": df["series_id"].nunique(),
                      "rows": len(df), "seeds": sorted(int(r["seed"]) for r in node_rows if r["split"] == split)})

    # BOX_NHAT_REIMPL + G3
    only = DEV_BOX if dev else tuple(BOX.scenarios())
    res = BOX.run_all(only=only)
    ok3, o3 = gate_g3(res, run_dir, only)
    gates.append({"gate_id": "G3_BOX_REIMPL", "status": "PASS" if ok3 else "FAIL", "observed": o3})
    log(f"G3 {gates[-1]['status']}: {jdump(o3)}")
    box, imu = box_tables(res)
    box_rows = box_series_rows(res)
    for tab, df in (("main", box), ("imu_10hz", imu)):
        name = DS.FILES["BOX_NHAT_REIMPL"][tab]
        df.to_parquet(os.path.join(OUT, name), index=False)
        stats.append({"file": name, "source": "BOX_NHAT_REIMPL", "split": "ALL", "series": df["series_id"].nunique(),
                      "rows": len(df), "seeds": [BOX.M4_SEED]})

    # HYDRUS_PWP3 (by reference)
    okh, oh, h_rows, h_chk = hydrus_series(dev, pman)
    h_chk.to_csv(os.path.join(OUT, P + "hydrus_t0_check.csv"), index=False, lineterminator="\n")
    log(f"HYDRUS series: {'OK' if okh else 'FAIL'} {jdump(oh)}")

    # series table, dictionary, crosswalk
    series = pd.DataFrame(node_rows + h_rows + box_rows)
    series["start_utc"] = pd.to_datetime(series["start_utc"], utc=True)
    series.to_parquet(os.path.join(OUT, DS.SERIES), index=False)
    chans = channels()
    chans.to_csv(os.path.join(OUT, P + "channels.csv"), index=False, lineterminator="\n")
    xw = crosswalk()
    xw.to_csv(os.path.join(OUT, P + "label_crosswalk.csv"), index=False, lineterminator="\n")

    # G4 + overlap samples
    samples = {"rain_intensity": ("mm/h", {}), "rain_event_duration": ("h", {}), "vwc_m3m3": ("m3/m3", {}),
               "water_pressure_kpa": ("kPa", {})}
    checks = []
    for split, df in node_tabs.items():
        checks.append(table_checks(df, f"node_{split}", chans, "node"))
        for _, g in df.groupby("series_id"):
            i, d = wet_runs(g["rain_mm"].to_numpy(), 600.0)
            samples["rain_intensity"][1].setdefault("NODE_M13", []).append(i)
            samples["rain_event_duration"][1].setdefault("NODE_M13", []).append(d)
    checks.append(table_checks(box, "box_1min", chans, "box_1min"))
    checks.append(table_checks(imu, "box_imu_10hz", chans, "box_imu_10hz"))
    for _, g in box.groupby("series_id"):
        i, d = wet_runs(g["rain_mm"].to_numpy(), 60.0)
        samples["rain_intensity"][1].setdefault("BOX_NHAT_REIMPL", []).append(i)
        samples["rain_event_duration"][1].setdefault("BOX_NHAT_REIMPL", []).append(d)
    samples["vwc_m3m3"][1]["BOX_NHAT_REIMPL"] = box["vwc_m3m3_true"].to_numpy()
    samples["water_pressure_kpa"][1]["BOX_NHAT_REIMPL"] = box["pwp_kpa_true"].to_numpy()
    t4 = time.time()
    hchecks, sign = hydrus_pass(h_rows, chans, samples)
    log(f"HYDRUS read pass: {len(hchecks)} series in {time.time() - t4:.0f} s; sign {jdump(sign)}")
    overlap = overlap_table(samples)
    overlap.to_csv(os.path.join(OUT, P + "regime_overlap.csv"), index=False, lineterminator="\n")
    h_bad = [c for c in hchecks if c["problems"]]
    try:
        DS.load_many(["NODE_M13", "BOX_NHAT_REIMPL"], root=OUT)
        mixed_refused = False
    except ValueError:
        mixed_refused = True
    one = DS.load("BOX_NHAT_REIMPL", root=OUT)
    load_ok = len(one) == len(box) and DS.load_many(["BOX_NHAT_REIMPL", "BOX_NHAT_REIMPL"], root=OUT).shape == box.shape
    sid_unique = bool(series["series_id"].is_unique)
    # plan section 4: every table (and so every TRAIN/VAL/TEST/HOLDOUT set) holds one source; split names may repeat
    split_pure = all(df["source_sim"].nunique() == 1 for df in [*node_tabs.values(), box, imu])
    o4 = {"tables": [c for c in checks if c["problems"]] or f"{len(checks)} tables OK",
          "hydrus_tables_checked": len(hchecks), "hydrus_tables_with_problems": h_bad[:5],
          "series_id_unique": sid_unique, "n_series": len(series), "box_pwp_min": float(box["pwp_kpa_true"].min()),
          "hydrus_sign": sign, "load_many_mixed_refused": mixed_refused, "load_box_ok": bool(load_ok),
          "each_split_one_source": split_pure, "hydrus_reference_checks": oh}
    ok4 = (not any(c["problems"] for c in checks) and not h_bad and sid_unique and o4["box_pwp_min"] >= 0
           and sign["n_violations"] == 0 and sign["n_checked"] > 0 and mixed_refused and load_ok and split_pure and okh)
    gates.append({"gate_id": "G4_SCHEMA", "status": "PASS" if ok4 else "FAIL", "observed": o4})
    log(f"G4 {gates[-1]['status']}: {jdump(o4)}")
    for split in ("TRAIN", "HOLDOUT"):
        sub = series[(series["source_sim"] == "HYDRUS_PWP3") & (series["split"] == split)]
        stats.append({"file": f"(reference) {PWP_SIM}/col_*.parquet", "source": "HYDRUS_PWP3", "split": split,
                      "series": len(sub), "rows": int(sub["n_steps"].sum()), "seeds": sorted(int(x) for x in sub["seed"])})

    # G5
    ok5, o5 = gate_g5(dev)
    gates.append({"gate_id": "G5_TESTS", "status": "PASS" if ok5 else "FAIL", "observed": o5})
    log(f"G5 {gates[-1]['status']}: {jdump(o5)}")

    # manifest + datasheet + G6
    files = {}
    for s in stats:
        if s["file"].startswith("(reference)"):
            continue
        files[s["file"]] = {"source_sim": s["source"], "split": s["split"], "rows": s["rows"], "series": s["series"],
                            "seeds": s["seeds"], "sha256": DS.sha256(os.path.join(OUT, s["file"]))}
    for name in (DS.SERIES, P + "channels.csv", P + "label_crosswalk.csv", P + "regime_overlap.csv"):
        files[name] = {"rows": int(len(pd.read_parquet(os.path.join(OUT, name)) if name.endswith("parquet")
                                       else pd.read_csv(os.path.join(OUT, name)))),
                       "sha256": DS.sha256(os.path.join(OUT, name))}
    hyd = series[series["source_sim"] == "HYDRUS_PWP3"]
    man = {"name": "LEWS-Sim v1", "task": "m13_3", "stage": stage, "provenance": DS.PROV, "files": files,
           "hydrus_by_reference": {"n_series": len(hyd), "rows_per_series": DS.H_N_HOURS,
                                   "files": {r.source_path: {"series_id": r.series_id, "split": r.split,
                                                             "sha256": r.source_sha256, "seed": int(r.seed)}
                                             for r in hyd.itertuples()},
                                   "pwp3_1_manifest_sha256": DS.sha256(os.path.join(PWP_SIM, "pwp3_1_sim_manifest.json"))},
           "node": {"sites": calibrated_sites(sim), "seed_rule": "13300 + i", "splits": SPLIT_IDX, "years": YEARS,
                    "scenario": SCENARIO, "scenario_seeds": seeds_obs["scenario_seeds"]},
           "box": {"m4_seed": BOX.M4_SEED, "scenarios": list(only), "nhat_repo": NHAT_REPO, "nhat_commit": NHAT_COMMIT},
           "gpm_sha256_lf": gpm_sha, "commits": {"plan": plan_commit, "deviations": dev_commit, "code_head": head,
                                                 "pwp3_1_script": PWP_COMMIT},
           "simulator_config": sim["sources"], "operational_use": "NONE (experimental prototype; no operational claim)"}
    write_text(os.path.join(OUT, DS.MANIFEST), jdump(man, indent=2) + "\n")
    ds_text = datasheet([s for s in stats], gates + [{"gate_id": "G6_DATASHEET_MANIFEST", "status": "PENDING"}], man,
                        overlap)
    plan_text = open(PLAN, encoding="utf-8").read()
    assert LIMITS in plan_text and ATTRIBUTION in plan_text, "verbatim texts differ from the plan"
    o6 = {"limits_verbatim": LIMITS in ds_text, "attribution_verbatim": ATTRIBUTION in ds_text,
          "manifest_files_with_sha_rows_seeds": all({"sha256", "rows"} <= set(v) for v in files.values()) and all(
              "seeds" in files[s["file"]] for s in stats if not s["file"].startswith("(reference)")),
          "manifest_commits": man["commits"]}
    ok6 = o6["limits_verbatim"] and o6["attribution_verbatim"] and o6["manifest_files_with_sha_rows_seeds"]
    gates.append({"gate_id": "G6_DATASHEET_MANIFEST", "status": "PASS" if ok6 else "FAIL", "observed": o6})
    ds_text = datasheet(stats, gates, man, overlap)
    assert LIMITS in ds_text and ATTRIBUTION in ds_text
    write_text(os.path.join(OUT, P + "dataset_datasheet.md"), ds_text)
    log(f"G6 {gates[-1]['status']}: {jdump(o6)}")

    status = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m13_3", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates,
                      "counts": [{k: v for k, v in s.items() if k != "seeds"} for s in stats]}, indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "pyarrow", "PyYAML", "pytest")},
           "git_head": head, "git_uncommitted_src_config_m13_tests": bool(dirty),
           "plan": {"path": PLAN, "sha256": plan_sha, "commit": plan_commit, "main_commit": "510589b"},
           "nhat": {"repo": NHAT_REPO, "commit": git("rev-parse", "HEAD", cwd=NHAT_CLONE), "clone_dir": NHAT_CLONE,
                    "original_run_dir": run_dir, "original_run": "git archive a11fa63 into the run dir; python "
                    "rainfall_moisture_simulation_v2.py; python pore_pressure_module_3.py; python "
                    "module_4_motion_model.py --stage ALL (MPLBACKEND=Agg); outputs read by G3, never copied"},
           "pwp3_1": {"branch": PWP_BRANCH, "commit": PWP_COMMIT, "script": PWP_SCRIPT,
                      "script_sha256": oh["pwp_script_sha256"]}, "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), jdump(env, indent=2) + "\n")
    cfg = {"stage": stage, "node": {"seed_base": SEED_BASE, "split_idx": SPLIT_IDX, "years": YEARS, "dev_i": DEV_I,
                                    "branch": "C", "rain_split": "triangle", "n_days": 60, "scenario": SCENARIO,
                                    "scenario_config": load_scenarios()[SCENARIO]},
           "box": {"scenarios": list(only), "t0": str(BOX_T0), "m4_seed": BOX.M4_SEED},
           "hydrus": {"dev_n": DEV_HYDRUS_N if dev else None, "rain_provenance": RAIN_PROV},
           "overlap": {"rain_intensity": "wet steps only, rain_mm / step (h)",
                       "rain_event_duration": "maximal runs of wet steps x step (h)",
                       "vwc_m3m3": "true state; HYDRUS every 6th hour, all depths; NODE excluded (raw %, not converted)",
                       "water_pressure_kpa": "true state; HYDRUS psi every 6th hour, all depths; box PWP; NODE has none",
                       "pair": "intersection of the 5-95 % ranges, width and fraction of each source's 5-95 range"},
           "tolerances": {"G2": TOL_G2, "G3": TOL_G3}, "test_dirs": TEST_DIRS}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log(f"m13_3 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def mirror():
    """Plan section 8: datasheet, manifest, channels, crosswalk, overlap, box_params_source -> artifacts/results/m13_3;
    gate JSON -> artifacts/gates; report -> reports/. No parquet."""
    rpath = os.path.join(DS.OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m13_3/m13_3_report.md first")
    dst = "artifacts/results/m13_3"
    os.makedirs(dst, exist_ok=True)
    names = ["dataset_datasheet.md", "dataset_manifest.json", "channels.csv", "label_crosswalk.csv",
             "regime_overlap.csv", "box_params_source.md"]
    for n in names:
        shutil.copyfile(os.path.join(DS.OUT, P + n), os.path.join(dst, P + n))
    shutil.copyfile(os.path.join(DS.OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(names)} files to {dst}; gate JSON to artifacts/gates; report to reports/")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Vietnamese log lines on a cp1258 console
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "full"])
    ap.add_argument("--out", default=None, help="output dir for --stage dev (outside results/)")
    ap.add_argument("--nhat-run", default=os.path.join(tempfile.gettempdir(), "m13_3_nhat_run"),
                    help="directory of the one run of the original code (outside the repo)")
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "dev":
        if not a.out or os.path.abspath(a.out).startswith(os.path.abspath("results")):
            raise SystemExit("--stage dev needs --out outside results/")
        main("dev", a.out, a.nhat_run)
    elif a.stage == "full":
        main("full", None, a.nhat_run)
    else:
        ap.error("--stage or --mirror")
