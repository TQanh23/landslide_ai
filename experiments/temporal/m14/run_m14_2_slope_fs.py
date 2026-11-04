"""m14_2: infinite-slope factor of safety with suction stress on HYDRUS-1D, two 2017 Yen Bai events (MCC, TT).

Plan: artifacts/decisions/m14_2_plan.md; deviations: artifacts/decisions/m14_2_deviations.md.
HYDRUS set-up, output readers and the convergence rule come from experiments/temporal/m14/run_m14_1_hydrus.py
(imported, not copied; m14_1 D1-D13). Added here only: 400 cm column and the two-layer column B2, the new observation
depths, the initial profile from h, hourly rain for R-ID, the FS of plan section 3, and the plan section 5 tables.
GPM at the cluster centres is downloaded with crawl() of experiments/iot/m12/crawl_m12_11_gpm_2010_2016.py (the same
code path as notebooks/exploration/GPM_IMERG_data_crawl.ipynb) into data/m14_2/.
W1 is src/temporal/warning/detectors.w1_relative (called, not copied); rho from config/simulator_v1.yaml.
Provenance: GPM rain, soil (OpenLandMap) and SRTM slope: HISTORICAL_REMOTE_SENSING; Amatya dates and points:
HISTORICAL_EVENT; HYDRUS h, theta and FS: model output (SIMULATED), SIMULATED_SENSOR when fed to W1.
FS < 1 is a model failure with assumed soil and parameters, not a landslide forecast. Experimental prototype; no
operational claim. HYDRUS work folders go to <out>/hydrus_ws/ (gitignored, never mirrored).

Run from the repo root:
    python experiments/temporal/m14/run_m14_2_slope_fs.py --crawl                          # Earth Engine, data/m14_2/
    python experiments/temporal/m14/run_m14_2_slope_fs.py --stage dev --out <scratch dir>  # plan section 4 dev scope
    python experiments/temporal/m14/run_m14_2_slope_fs.py --stage official                 # writes results/m14_2/
    python experiments/temporal/m14/run_m14_2_slope_fs.py --mirror                         # after the report
"""
import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))

from src.iot.simulator import rain as rain_mod  # noqa: E402
from src.iot.simulator.params import load_simulator_config  # noqa: E402
from src.temporal.warning.detectors import w1_relative  # noqa: E402


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M1 = load_module(os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_m14_1_hydrus.py"), "run_m14_1_hydrus")
log, write_text, git, sha256, jdump = M1.log, M1.write_text, M1.git, M1.sha256, M1.jdump

OUT = "results/m14_2"
P = "m14_2_"
PLAN = "artifacts/decisions/m14_2_plan.md"
DEV = "artifacts/decisions/m14_2_deviations.md"
CRAWL11 = "experiments/iot/m12/crawl_m12_11_gpm_2010_2016.py"
LSA23 = "results/lsa2_3/lsa2_3_dataset_2017-10-10.parquet"
LSA23_MAN = "results/lsa2_3/lsa2_3_dataset_manifest.json"
LSA25 = "results/lsa2_5/lsa2_5_explore_20170802_positives_features.parquet"
LSA25_MAN = "results/lsa2_5/lsa2_5_explore_20170802_artifact_manifest.parquet"
AMATYA = "results/lsa2_2/lsa2_2_amatya_event_table.csv"
VG = "results/m14_1/m14_1_vg_params.csv"
VG_MIRROR = "artifacts/results/m14_1/m14_1_vg_params.csv"
M141_WS = "results/m14_1/hydrus_ws/ROSETTA3_Ks1_ET0_2017"
GPM_DIR = "data/m14_2"
GPM_START, GPM_END = "2017-01-01", "2023-12-31"
SITE_YB, YB_LATLON = "YenBai_001", (21.81, 104.08)
PROV_RS, PROV_EV, PROV_MODEL, PROV_SENSOR = ("HISTORICAL_REMOTE_SENSING", "HISTORICAL_EVENT", "SIMULATED",
                                             "SIMULATED_SENSOR")
# plan section 1; MCC = the Mu Chang Chai district of the lsa2_5 2017-08-02 set (Muong La is Son La; D-list)
EVENTS = {"MCC": {"district": "Mu Chang Chai", "path": LSA25}, "TT": {"district": "Tram Tau", "path": LSA23}}
SLOPE_MIN_DEG = 10.0
EPSG_UTM = 32648
# plan section 2
SOILS = ("ROSETTA3_Ks1", "ROSETTA3_Ks10", "CARSEL_PARRISH_CL_Ks10")  # config names of m14_1_vg_params.csv
# soil cm, base cm, base Ks factor; B2' (B2p) = base Ks / 10 (D16)
COLUMNS = {"B1": (400, 0, None), "B2_150": (150, 100, 0.01), "B2_300": (300, 100, 0.01),
           "B2p_150": (150, 100, 0.1), "B2p_300": (300, 100, 0.1), "M14_1_150": (150, 0, None)}
GPM_COLUMNS = ("B1", "B2_150", "B2_300", "B2p_150", "B2p_300")
SLIP_CM = {"B1": (100, 150, 200, 300), "B2_150": (150,), "B2_300": (300,), "B2p_150": (150,), "B2p_300": (300,)}
OBS_CM = (20, 40, 60, 100, 150, 200, 300)
ET_SENS_MM_DAY = 2.39  # m14_1 D13
HYDRUS_TIMEOUT_S = 3600
SAT_HOURS, POLL_S = 24, 15  # D16: SATURATED = h >= 0 at every soil-layer obs node for >= 24 h
N_WORKERS = 14
MCC_GPM_OLD = True  # D17: MCC centre and YenBai_001 share the IMERG cell (2840, 681): MCC uses the old YenBai_001 file
# plan section 3
GAMMA_W = 9.81
C_KPA, PHI_DEG, BETA_Q = (2.0, 5.0, 10.0), (25.0, 30.0, 35.0), (25, 50, 75)
MAIN = {"soil": "ROSETTA3_Ks1", "column": "B2p_150", "z_cm": 150, "et": 0.0, "c_kpa": 5.0, "phi_deg": 30.0,
        "beta_q": 50}  # column B2'(150) (D16); plan main column B2(150) also gets a verdict
VERDICT_COLUMNS = ("B2p_150", "B2_150")
# plan section 4
ID_D_H, ID_I_MMH, ID_MAX_MM, ID_DRY_H = (1, 3, 6, 12, 24, 48, 72), (1, 2, 5, 10, 20, 50, 100), 600, 72
ID_INIT_H_CM = {"dry": -300.0, "wet": -50.0}  # hydrostatic, h at z
ID_COLUMNS, ID_Z_CM = ("B1", "B2_150", "B2p_150"), 150  # plan B1, B2(150) + the main column B2'(150) (D16)
DEV_ID = [(24, 1), (24, 5), (24, 20)]
# plan section 5
WIN_DAYS, LOCAL_UTC_H = (-2, 1), 7
ANALYSIS = ((5, 1), (10, 31))
DELTA_SIM = (1.5, 7.0)
OTHER_MAX, TOL = 0.02, 1e-9
CAINE, GUZZETTI = (14.82, -0.39), (2.20, -0.44)
ID_REPORT_D = (1, 6, 24, 72)
EVENT_RAIN_DAYS = (1, 3, 7)
W1_LOOKBACK_H, BINS_PER_H = 72, 6
# plan section 7
G1_GPM_TOL_MM = 1e-6
G2_TOL = 1e-6
G4_TEST = "tests/temporal/test_m14_2_fs.py"
WRITE_LOCK = threading.Lock()


# ----------------------------------------------------------------------------- factor of safety (plan section 3)
def fs_infinite_slope(h_cm, theta, thr, ths, z_cm, beta_deg, c_kpa, phi_deg, gamma_d, gamma_w=GAMMA_W):
    """Lu & Godt (2008) infinite slope with suction stress. h in cm (converted to m), z in cm, c' kPa, gamma kN/m3.
    sigma_s = gamma_w h Se (h < 0), gamma_w h (h >= 0); gamma_t = gamma_d + theta_s gamma_w (saturated, constant)."""
    h = np.asarray(h_cm, dtype=float) / 100.0
    z = z_cm / 100.0
    b, p = np.radians(beta_deg), np.radians(phi_deg)
    se = (np.asarray(theta, dtype=float) - thr) / (ths - thr)
    sig = np.where(h < 0, gamma_w * h * se, gamma_w * h)
    gt = gamma_d + ths * gamma_w
    return (np.tan(p) / np.tan(b) + 2.0 * c_kpa / (gt * z * np.sin(2.0 * b))
            - sig * (np.tan(b) + 1.0 / np.tan(b)) * np.tan(p) / (gt * z))


# ----------------------------------------------------------------------------- sites (plan section 1)
def event_table():
    ev = pd.read_csv(AMATYA)
    out = {}
    for k, e in EVENTS.items():
        r = ev[ev["District"] == e["district"]]
        assert len(r) == 1
        out[k] = r.iloc[0]
    return out


def site_points(key):
    e = EVENTS[key]
    d = pd.read_parquet(e["path"])
    if key == "TT":
        d = d[d["label"] == 1]
    return d[d["district"] == e["district"]].reset_index(drop=True)


def sites():
    """Cluster centre = mean of the positive points in EPSG:32648; beta = SRTM slope percentiles of points >= 10 deg.
    The ambiguous points of the lsa2_3 rule are already out of both sets (count = n_assigned of the event table)."""
    from pyproj import Transformer
    to_ll = Transformer.from_crs(EPSG_UTM, 4326, always_xy=True)
    to_utm = Transformer.from_crs(4326, EPSG_UTM, always_xy=True)
    yb_x, yb_y = to_utm.transform(YB_LATLON[1], YB_LATLON[0])
    evt = event_table()
    rows = []
    for key in EVENTS:
        d = site_points(key)
        e = evt[key]
        assert len(d) == int(e["n_assigned"]), (key, len(d), e["n_assigned"])
        x, y = to_utm.transform(d["lon"].to_numpy(), d["lat"].to_numpy())
        assert np.abs(x - d["x"]).max() < 1.0 and np.abs(y - d["y"]).max() < 1.0, "x, y are not EPSG:32648"
        cx, cy = float(d["x"].mean()), float(d["y"].mean())
        lon, lat = to_ll.transform(cx, cy)
        s = d.loc[d["slope"] >= SLOPE_MIN_DEG, "slope"]
        rows.append({"site": key, "district": EVENTS[key]["district"], "event_date": e["event_key"], "n_points": len(d),
                     "n_ambiguous_excluded_upstream": int(e["n_ambiguous"]), "center_x_utm48n": cx,
                     "center_y_utm48n": cy, "center_lon": lon, "center_lat": lat, "n_slope_used": len(s),
                     "n_slope_lt_10_excluded": int(len(d) - len(s)),
                     **{f"beta_p{q}_deg": float(np.percentile(s, q)) for q in BETA_Q},
                     "dist_to_YenBai_001_km": float(np.hypot(cx - yb_x, cy - yb_y) / 1000.0),
                     "points_path": EVENTS[key]["path"], "points_sha256": sha256(EVENTS[key]["path"]),
                     "provenance_points": PROV_EV, "provenance_slope": PROV_RS})
    return pd.DataFrame(rows).set_index("site", drop=False)


# ----------------------------------------------------------------------------- GPM (plan section 1)
def gpm_path(key):
    return os.path.join(GPM_DIR, f"gpm_{key}.csv")


def crawl():
    """crawl() of m12_11 with its date range and folders set to m14_2; same product, buffer and daily aggregation."""
    import ee
    c = load_module(CRAWL11, "crawl_m12_11_gpm")
    c.START_DATE, c.END_DATE, c.OUTPUT_DIR, c.CHUNK_DIR = GPM_START, GPM_END, GPM_DIR, os.path.join(GPM_DIR, "chunks")
    assert c.POINTS[SITE_YB] == YB_LATLON
    os.makedirs(c.CHUNK_DIR, exist_ok=True)
    ee.Initialize(project=c.PROJECT)
    ee.data.setDeadline(c.TIMEOUT_S * 1000)
    s = sites()
    pts = {k: (float(s.loc[k, "center_lat"]), float(s.loc[k, "center_lon"])) for k in EVENTS} | {SITE_YB: YB_LATLON}
    for key, (lat, lon) in pts.items():
        p = c.crawl(key, lat, lon)
        os.replace(p, gpm_path(key))
        print(key, gpm_path(key), c.check(gpm_path(key)), flush=True)


def gpm_check():
    """D17, one attempt: for the 3 days with the largest |new - old|, re-aggregate IMERG V07 half-hours over the
    m12_11 buffer (a) inside a yearly block (the crawl) and (b) inside a monthly block; image count and ids. IMERG
    0.1 deg cell of the MCC centre and of YenBai_001 from the collection projection."""
    import ee
    c = load_module(CRAWL11, "crawl_m12_11_gpm")
    ee.Initialize(project=c.PROJECT)
    old = pd.read_csv(load_simulator_config()["gpm"]["files"][SITE_YB][1]["path"], parse_dates=["date"]).set_index("date")
    new = load_site_gpm(SITE_YB)
    d = (new["rainfall_mm"] - old["rainfall_mm"]).dropna()
    days = d.abs().sort_values(ascending=False).index[:3]
    lat, lon = YB_LATLON
    roi = ee.Geometry.Point([lon, lat]).buffer(15000)
    col = ee.ImageCollection("NASA/GPM_L3/IMERG_V07").filterBounds(roi).select("precipitation")
    out = {"days": []}
    for day in days:
        a = ee.Date(day.strftime("%Y-%m-%d"))
        blocks = {"year_block": (ee.Date(f"{day.year}-01-01"), ee.Date(f"{day.year + 1}-01-01")),
                  "month_block": (ee.Date(day.strftime("%Y-%m-01")), ee.Date(day.strftime("%Y-%m-01")).advance(1, "month"))}
        r = {"date": str(day.date()), "old_mm": float(old.loc[day, "rainfall_mm"]), "new_mm": float(new.loc[day, "rainfall_mm"])}
        for k, (b0, b1) in blocks.items():
            imgs = col.filterDate(b0, b1).filterDate(a, a.advance(1, "day"))
            mm = imgs.map(lambda im: im.multiply(0.5)).sum().reduceRegion(ee.Reducer.mean(), roi, 11132, maxPixels=1e13)
            r[k] = {"mm": mm.get("precipitation").getInfo(), "n_images": imgs.size().getInfo(),
                    "first_last_id": [imgs.first().get("system:index").getInfo(),
                                      imgs.sort("system:time_start", False).first().get("system:index").getInfo()]}
        out["days"].append(r)
    tr = col.first().projection().getInfo()["transform"]
    s = sites()
    cell = lambda la, lo: [int(np.floor((lo - tr[2]) / tr[0])), int(np.floor((la - tr[5]) / tr[4]))]
    out["projection_transform"] = tr
    out["cell_col_row"] = {"MCC": cell(float(s.loc["MCC", "center_lat"]), float(s.loc["MCC", "center_lon"])),
                           SITE_YB: cell(*YB_LATLON), "TT": cell(float(s.loc["TT", "center_lat"]), float(s.loc["TT", "center_lon"]))}
    out["n_days_differ"] = int((d.abs() > G1_GPM_TOL_MM).sum())
    os.makedirs(OUT, exist_ok=True)
    write_text(os.path.join(OUT, P + "gpm_check.json"), jdump(out, indent=2) + "\n")
    print(jdump(out, indent=2))


def load_site_gpm(key):
    return pd.read_csv(gpm_path(key), parse_dates=["date"]).set_index("date")


# ----------------------------------------------------------------------------- HYDRUS-1D
def run_hydrus2(exe, ws, vg, column, obs_cm, h0, t_atm, prec_cm_day, et_cm_day, print_times):
    """m14_1 run_hydrus with: column (soil cm, base cm), base layer = same retention, Ks x 0.01 (B2); obs depths;
    initial h(x) from h0; atmospheric records at t_atm (days). HYDRUS called with stdout discarded and a timeout."""
    import phydrus as ps
    if os.path.isdir(ws):
        shutil.rmtree(ws)
    soil_cm, base_cm, base_f = column
    length = soil_cm + base_cm
    s = M1.SOLVER
    ml = ps.Model(exe_name=exe, ws_name=ws, name="m14_2", time_unit="days", length_unit="cm")
    ml.add_time_info(tinit=0, tmax=float(t_atm[-1]), print_array=print_times, dt=s["dt"], dtmin=s["dtmin"],
                     dtmax=M1.OBS_DT_DAY)
    ml.time_info.update({"lPrint": True, "tPrintInterval": M1.OBS_DT_DAY})
    ml.add_waterflow(model=0, maxit=s["maxit"], tolth=s["tolth"], top_bc=3, bot_bc=4)
    m = ml.get_empty_material_df(n=2 if base_cm else 1)
    m.loc[1] = [vg["thr"], vg["ths"], vg["Alfa"], vg["n"], vg["Ks_scaled_cm_day"], M1.L_PORE]
    if base_cm:
        m.loc[2] = [vg["thr"], vg["ths"], vg["Alfa"], vg["n"], vg["Ks_scaled_cm_day"] * base_f, M1.L_PORE]
    ml.add_material(m)
    prof = ps.create_profile(top=0, bot=-length, dx=M1.DX_CM, h=0.0, mat=1)
    x = prof["x"].to_numpy(dtype=float)
    prof["h"] = h0(x)
    if base_cm:
        prof.loc[x < -soil_cm - 1e-9, "Mat"] = 2  # the node at z = H belongs to the soil layer
    ml.add_profile(prof)
    ml.add_obs_nodes([-float(d) for d in obs_cm])
    n = len(t_atm)
    atm = pd.DataFrame({"tAtm": np.asarray(t_atm, dtype=float), "Prec": np.asarray(prec_cm_day, dtype=float),
                        "rSoil": np.full(n, et_cm_day)})
    ml.add_atmospheric_bc(atm, hcrits=M1.HCRITS_CM, tatm=0.0, prec=0.0, rsoil=0.0, rroot=0.0, hcrita=M1.HCRITA_CM,
                          rb=0.0, hb=0.0, ht=0.0, ttop=0.0, tbot=0.0, ampl=0.0)
    with WRITE_LOCK, pd.option_context("display.precision", 12):  # option_context is global: one writer at a time
        ml.write_input()
    soil_obs = [d for d in obs_cm if d <= soil_cm]
    p = subprocess.Popen([exe, ws, "-1"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    t0 = time.time()
    while True:
        try:
            return p.wait(timeout=POLL_S)
        except subprocess.TimeoutExpired:
            if time.time() - t0 > HYDRUS_TIMEOUT_S:
                rc = -1  # timeout: NOT_CONVERGED unless SATURATED (D1, D16)
            elif sat_start(read_obs_all(ws, obs_cm), soil_obs) is not None:
                rc = -2  # SATURATED: stopped by the script (D16)
            else:
                continue
            p.kill()
            p.wait()
            return rc


def sat_start(obs, soil_obs):
    """D16: index of the first hour of a run of >= 24 h with h >= 0 at every obs node in the soil layer; else None."""
    if obs is None or len(obs) < SAT_HOURS:
        return None
    s = (obs[[f"h_{d}" for d in soil_obs]].to_numpy() >= 0).all(axis=1)
    c = np.r_[0, np.cumsum(s)]
    k = np.flatnonzero(c[SAT_HOURS:] - c[:-SAT_HOURS] == SAT_HOURS)
    return int(k[0]) if len(k) else None


def read_obs_all(ws, obs_cm):
    """Obs_Node.out -> time, h_<d>, theta_<d> for every obs depth (3 columns h, theta, Temp per node). The node
    numbers in the header must be depth + 1 (1 cm grid, node 1 at the surface). Reads a file still being written:
    stops at the first incomplete line; None if there is no header yet."""
    path = os.path.join(ws, "Obs_Node.out")
    if not os.path.exists(path):
        return None
    rows, started, nodes = [], False, None
    k = len(obs_cm)
    with open(path, encoding="latin-1") as f:
        for line in f:
            s = line.split()
            if not s:
                continue
            if "Node(" in line and not started:
                nodes = [int(v) for v in line.replace("Node(", " ").replace(")", " ").split()]
            if s[0] == "time":
                started = True
                continue
            if started:
                if s[0].lower() == "end" or "*" in line or len(s) != 1 + 3 * k or not line.endswith("\n"):
                    break
                v = [float(x) for x in s]
                rows.append([v[0]] + [v[1 + 3 * i] for i in range(k)] + [v[2 + 3 * i] for i in range(k)])
    if nodes is None:
        return None
    assert nodes == [int(round(d / M1.DX_CM)) + 1 for d in obs_cm], (ws, nodes)
    return pd.DataFrame(rows, columns=["time"] + [f"h_{d}" for d in obs_cm] + [f"theta_{d}" for d in obs_cm])


def task_inputs(t, gpm_by_site):
    soil_cm, base_cm, _ = COLUMNS[t["column"]]
    length = soil_cm + base_cm
    if t["exp"] == "R_ID":
        nh = t["D_h"] + ID_DRY_H
        hz = ID_INIT_H_CM[t["init"]]
        return {"obs": tuple(d for d in OBS_CM if d <= length), "h0": lambda x: hz - ID_Z_CM - x,
                "t_atm": np.arange(1, nh + 1) / 24.0,
                "prec": np.r_[np.full(t["D_h"], t["I_mmh"] * 24.0 / 10.0), np.zeros(ID_DRY_H)],
                "prints": [t["D_h"] / 24.0, nh / 24.0], "n_hours": nh, "expected": None}
    rain = M1.season_rain(gpm_by_site[t["site"]], t["year"])
    n = len(rain)
    obs = M1.OBS_CM if t["exp"] == "G2" else tuple(d for d in OBS_CM if d <= length)
    return {"obs": obs, "h0": lambda x: M1.H_BOTTOM_CM - (x + length), "t_atm": np.arange(1, n + 1, dtype=float),
            "prec": rain.to_numpy() / 10.0, "prints": list(range(7, n, 7)) + [n], "n_hours": 24 * n,
            "expected": rain.to_numpy()}


def execute(exe, ws_root, t, gpm_by_site, vgd):
    inp = task_inputs(t, gpm_by_site)
    ws = os.path.join(ws_root, t["name"])
    rc = run_hydrus2(exe, ws, vgd[t["soil"]], COLUMNS[t["column"]], inp["obs"], inp["h0"], inp["t_atm"],
                     inp["prec"], t["et"] / 10.0, inp["prints"])
    status, _, st = M1.run_status(ws, rc)  # m14_1 D10: Error.msg, rc != 0 or '****'
    obs = read_obs_all(ws, inp["obs"])
    nh = inp["n_hours"]
    ks = sat_start(obs, [d for d in inp["obs"] if d <= COLUMNS[t["column"]][0]])
    if ks is not None:  # D16: SATURATED from hour ks; FS only up to that hour (later failures do not matter)
        st = {**st, "status": "SATURATED", "hydrus_status": status}
        status, obs, nh = "SATURATED", obs.iloc[:ks + 1].reset_index(drop=True), ks + 1
    ok = status in ("OK", "SATURATED")
    bal = M1.read_balance(ws) if ok else []
    obs = obs if ok else None
    # Obs_Node.out prints time with 4 decimals (days): 0.01 h tolerance
    complete = bool(ok and len(obs) == nh and np.allclose(obs["time"].to_numpy() * 24.0, np.arange(1, nh + 1),
                                                          atol=0.01))
    prec_mm = M1.read_atm_prec(ws) * 10.0
    if inp["expected"] is None:  # R-ID: hourly records in mm/day; total = I * D
        rain_diff = abs(prec_mm.sum() / 24.0 - t["I_mmh"] * t["D_h"])
    else:
        rain_diff = float(np.max(np.abs(prec_mm - inp["expected"])))
    row = {**t, "returncode": rc, **st, "usable": ok, "saturated": ks is not None,
           "sat_start_time_day": float(obs["time"].iloc[-1]) if ks is not None else np.nan,
           "n_balance_prints": len(bal),
           "max_abs_watbalr_pct": float(np.max(np.abs(bal))) if bal else np.nan, "obs_complete": complete,
           "rain_abs_diff_mm": float(rain_diff), "obs_depths_cm": ",".join(map(str, inp["obs"]))}
    return row, obs


def tasks(stage, site_keys):
    if stage == "dev2":  # D16 extra dev: MCC 2017, main config B2'(150), convergence and G3 only
        return [{"exp": "R_GPM", "name": f"MCC_{MAIN['soil']}_{MAIN['column']}_ET0_2017", "site": "MCC", "year": 2017,
                 "soil": MAIN["soil"], "column": MAIN["column"], "et": 0.0}]
    dev = stage == "dev"
    out = [{"exp": "G2", "name": "G2_YenBai_001_ROSETTA3_Ks1_M14_1_150_ET0_2017", "site": SITE_YB, "year": 2017,
            "soil": "ROSETTA3_Ks1", "column": "M14_1_150", "et": 0.0}]
    years = [2017] if dev else M1.YEARS
    soils = [MAIN["soil"]] if dev else SOILS
    cols = [MAIN["column"]] if dev else GPM_COLUMNS
    for site in site_keys:
        for y in years:
            for s in soils:
                for c in cols:
                    out.append({"exp": "R_GPM", "name": f"{site}_{s}_{c}_ET0_{y}", "site": site, "year": y,
                                "soil": s, "column": c, "et": 0.0})
            if not dev:
                out.append({"exp": "R_ET", "name": f"{site}_{MAIN['soil']}_{MAIN['column']}_ET{ET_SENS_MM_DAY:g}_{y}",
                            "site": site, "year": y, "soil": MAIN["soil"], "column": MAIN["column"],
                            "et": ET_SENS_MM_DAY})
    cells = DEV_ID if dev else [(d, i) for d in ID_D_H for i in ID_I_MMH if i * d <= ID_MAX_MM]
    for c in ([MAIN["column"]] if dev else ID_COLUMNS):
        for init in (["dry"] if dev else ID_INIT_H_CM):
            for d, i in cells:
                out.append({"exp": "R_ID", "name": f"ID_{c}_{init}_D{d}_I{i}", "soil": MAIN["soil"], "column": c,
                            "et": 0.0, "init": init, "D_h": d, "I_mmh": i})
    return out


# ----------------------------------------------------------------------------- time axes (UTC+7 local dates)
def season_axis(year, n_hours):
    ts = pd.Timestamp(year, *M1.SPIN_START) + pd.to_timedelta(np.arange(1, n_hours + 1), unit="h")
    local = (ts + pd.Timedelta(hours=LOCAL_UTC_H)).normalize()
    a, b = pd.Timestamp(year, *ANALYSIS[0]), pd.Timestamp(year, *ANALYSIS[1])
    return ts, local, (local >= a) & (local <= b)


def event_windows(site_df):
    return {k: pd.date_range(pd.Timestamp(site_df.loc[k, "event_date"]) + pd.Timedelta(days=WIN_DAYS[0]),
                             periods=WIN_DAYS[1] - WIN_DAYS[0] + 1, freq="D") for k in site_df.index}


def crossings(fs, mask):
    """Hours k with FS[k-1] >= 1 and FS[k] < 1, both in the analysis period."""
    k = np.flatnonzero(mask[1:] & mask[:-1] & (fs[:-1] >= 1.0) & (fs[1:] < 1.0)) + 1
    return k


def classify_b(status, other_rate):
    """plan section 5 Q14_2b; a NOT_CONVERGED (D7) or SATURATED (D16) event counts as not hit. With no event
    evaluable: SATURATED if any event is SATURATED, else NOT_CONVERGED."""
    if all(s in ("NOT_CONVERGED", "SATURATED") for s in status.values()):
        return "SATURATED" if "SATURATED" in status.values() else "NOT_CONVERGED"
    n_hit = sum(s == "HIT" for s in status.values())
    if n_hit == 0:
        return "MISSED"
    if other_rate > OTHER_MAX + TOL:
        return "UNSPECIFIC"
    return "CONSISTENT" if n_hit == len(status) else "PARTIAL"


def classify_a(med):
    if med is None:
        return "NO_CROSSING"
    if med < DELTA_SIM[0] - TOL:
        return "BELOW"
    if med > DELTA_SIM[1] + TOL:
        return "ABOVE"
    return "WITHIN"


def pct(x):
    x = np.asarray(x, dtype=float)
    return ({"median": float(np.median(x)), "p10": float(np.percentile(x, 10)), "p90": float(np.percentile(x, 90)),
             "n": int(len(x))} if len(x) else {"median": None, "p10": None, "p90": None, "n": 0})


# ----------------------------------------------------------------------------- R-GPM grid (plan section 5)
def grid_eval(gpm_rows, obs, vgd, site_df, gamma_d, gpm_by_site):
    """Every cell soil x column/z x ET x c' x phi' x beta: crossings (delta), event hit, other-day rate."""
    wins = event_windows(site_df)
    all_win = set().union(*[set(w) for w in wins.values()])
    runs = pd.DataFrame(gpm_rows)
    cell_rows, delta_rows, fs_main_rows, main_cross, fs_main = [], [], [], [], {}
    for (soil, col, et), g in runs.groupby(["soil", "column", "et"], sort=False):
        vg = vgd[soil]
        for z in SLIP_CM[col]:
            per = {}  # (c, phi, bq) -> accumulators
            for r in g.to_dict("records"):
                if not r["usable"]:
                    continue
                o = obs[r["name"]]
                ts, local, mask = season_axis(r["year"], len(o))
                other = mask & ~local.isin(all_win)
                ev_year = r["year"] == pd.Timestamp(site_df.loc[r["site"], "event_date"]).year
                _, local_full, _ = season_axis(r["year"], 24 * len(M1.season_rain(gpm_by_site[r["site"]], r["year"])))
                win_full = local_full.isin(wins[r["site"]]) if ev_year else np.zeros(len(local_full), bool)
                inwin = win_full[:len(o)]
                win_after_stop = bool(win_full[len(o):].any())  # D16: window (partly) after the SATURATED stop
                h, th, th60 = o[f"h_{z}"].to_numpy(), o[f"theta_{z}"].to_numpy(), o["theta_60"].to_numpy()
                n_days = int(local[mask].nunique())
                for c in C_KPA:
                    for phi in PHI_DEG:
                        for bq in BETA_Q:
                            beta = float(site_df.loc[r["site"], f"beta_p{bq}_deg"])
                            fs = fs_infinite_slope(h, th, vg["thr"], vg["ths"], z, beta, c, phi, gamma_d)
                            a = per.setdefault((c, phi, bq), {"delta": [], "other_days": 0, "days": 0,
                                                               "status": {}, "n_cross": 0})
                            k = crossings(fs, mask)
                            d = 100.0 * (vg["ths"] - th60[k])
                            a["delta"] += d.tolist()
                            a["other_days"] += int(local[other & (fs < 1.0)].nunique())
                            a["days"] += n_days
                            if inwin.any() and bool((fs[inwin] < 1.0).any()):
                                a["status"][r["site"]] = "HIT"
                            elif win_after_stop:
                                a["status"][r["site"]] = "SATURATED"
                            elif inwin.any():
                                a["status"][r["site"]] = "MISS"
                            main_mech = (c, phi, bq) == (MAIN["c_kpa"], MAIN["phi_deg"], MAIN["beta_q"])
                            if main_mech:
                                fs_main_rows.append(pd.DataFrame({
                                    "site": r["site"], "year": r["year"], "soil": soil, "column": col, "z_cm": z,
                                    "et_mm_day": et, "ts_utc": ts, "local_date": local, "fs": fs,
                                    "theta_60": th60, "theta_z": th, "h_z_cm": h}))
                                if (soil, z, et) == (MAIN["soil"], MAIN["z_cm"], MAIN["et"]) and col in VERDICT_COLUMNS:
                                    fs_main[(col, r["site"], r["year"])] = (ts, local, mask, fs, th60)
                                    main_cross += [{"column": col, "site": r["site"], "year": r["year"],
                                                    "ts_utc": str(ts[j]), "local_date": str(local[j].date()),
                                                    "delta_pp": float(dd)} for j, dd in zip(k, d)]
            for (c, phi, bq), a in per.items():
                for site in site_df.index:
                    a["status"].setdefault(site, "NOT_CONVERGED")
                rate = a["other_days"] / a["days"] if a["days"] else np.nan
                st = pct(a["delta"])
                key = {"soil": soil, "column": col, "z_cm": z, "et_mm_day": et, "c_kpa": c, "phi_deg": phi,
                       "beta_q": bq, **{f"beta_{s}_deg": float(site_df.loc[s, f"beta_p{bq}_deg"]) for s in site_df.index}}
                sat_fs = {f"fs_saturated_to_surface_{s}": float(fs_infinite_slope(
                    z, vg["ths"], vg["thr"], vg["ths"], z, key[f"beta_{s}_deg"], c, phi, gamma_d))
                    for s in site_df.index}  # D16: h(z) = z, lower bound, descriptive
                cell_rows.append({**key, **{f"event_{s}": a["status"][s] for s in site_df.index},
                                  "n_other_days_fs_lt_1": a["other_days"], "n_season_days": a["days"],
                                  "other_day_rate": rate, "class_q14_2b": classify_b(a["status"], rate),
                                  "n_crossings": st["n"], "delta_median_pp": st["median"], **sat_fs})
                delta_rows.append({"source": "R_GPM", **key, "n_crossings": st["n"], "delta_median_pp": st["median"],
                                   "delta_p10_pp": st["p10"], "delta_p90_pp": st["p90"]})
    fs_hourly = pd.concat(fs_main_rows, ignore_index=True) if fs_main_rows else pd.DataFrame()
    return pd.DataFrame(cell_rows), delta_rows, fs_hourly, main_cross, fs_main


# ----------------------------------------------------------------------------- R-ID (plan sections 4-5)
def id_threshold(cells):
    """cells: (I, converged, min FS). Threshold = smallest I with min FS < 1; lower = largest converged I below it
    with FS >= 1 (0 if none). UNRESOLVED if a non-converged cell lies between lower and the threshold (or above the
    largest converged I when no cell fails)."""
    conv = [(i, m) for i, ok, m in cells if ok]
    nc = [i for i, ok, _ in cells if not ok]
    fail = [i for i, m in conv if m < 1.0]
    if fail:
        thr = min(fail)
        lower = max([i for i, m in conv if m >= 1.0 and i < thr], default=0.0)
        status = "UNRESOLVED" if any(lower < i < thr for i in nc) else "RESOLVED"
    else:
        thr, lower = None, max([i for i, _ in conv], default=0.0)
        status = "UNRESOLVED" if any(i > lower for i in nc) else "NO_FAILURE"
    return thr, lower, status, nc


def id_eval(id_rows, obs, vgd, site_df, gamma_d):
    vg = vgd[MAIN["soil"]]
    runs = pd.DataFrame(id_rows)
    thr_rows, delta_rows, cell_rows = [], [], []
    for (col, init), g in runs.groupby(["column", "init"], sort=False):
        for s in site_df.index:
            beta = float(site_df.loc[s, f"beta_p{MAIN['beta_q']}_deg"])
            dl = []
            per_d = {}
            for r in g.to_dict("records"):
                m = np.nan
                if r["usable"]:
                    o = obs[r["name"]]
                    fs = fs_infinite_slope(o[f"h_{ID_Z_CM}"], o[f"theta_{ID_Z_CM}"], vg["thr"], vg["ths"], ID_Z_CM,
                                           beta, MAIN["c_kpa"], MAIN["phi_deg"], gamma_d)
                    m = float(np.min(fs))
                    k = crossings(fs, np.ones(len(fs), bool))
                    dl += (100.0 * (vg["ths"] - o["theta_60"].to_numpy()[k])).tolist()
                    if fs[0] < 1.0:  # failed at the first hour (no crossing from >= 1)
                        dl.append(100.0 * (vg["ths"] - o["theta_60"].iloc[0]))
                cell_rows.append({"column": col, "init": init, "beta_site": s, "beta_deg": beta, "D_h": r["D_h"],
                                  "I_mmh": r["I_mmh"], "usable": r["usable"], "min_fs": m})
                per_d.setdefault(r["D_h"], []).append((r["I_mmh"], r["usable"], m))
            for d, cells in sorted(per_d.items()):
                thr, lower, status, nc = id_threshold(cells)
                row = {"column": col, "init": init, "beta_site": s, "beta_deg": beta, "D_h": d,
                       "I_lower_mmh": lower, "I_threshold_mmh": thr, "status": status,
                       "I_not_converged": ",".join(map(str, nc))}
                for name, (a, b) in (("caine", CAINE), ("guzzetti", GUZZETTI)):
                    lit = a * d ** b
                    row[f"I_{name}_mmh"] = lit
                    row[f"ratio_threshold_{name}"] = thr / lit if thr is not None and status != "UNRESOLVED" else np.nan
                    row[f"ratio_lower_{name}"] = lower / lit if status != "UNRESOLVED" else np.nan
                thr_rows.append(row)
            st = pct(dl)
            delta_rows.append({"source": "R_ID", "soil": MAIN["soil"], "column": col, "z_cm": ID_Z_CM, "et_mm_day": 0.0,
                               "c_kpa": MAIN["c_kpa"], "phi_deg": MAIN["phi_deg"], "beta_q": MAIN["beta_q"],
                               "init": init, "beta_site": s, "n_crossings": st["n"], "delta_median_pp": st["median"],
                               "delta_p10_pp": st["p10"], "delta_p90_pp": st["p90"]})
    return pd.DataFrame(thr_rows), delta_rows, pd.DataFrame(cell_rows)


def event_rain(gpm_by_site, site_df):
    rows = []
    for s in site_df.index:
        ev = pd.Timestamp(site_df.loc[s, "event_date"])
        r = gpm_by_site[s]["rainfall_mm"]
        for n in EVENT_RAIN_DAYS:
            tot = float(r.loc[ev - pd.Timedelta(days=n - 1):ev].sum())
            rows.append({"site": s, "days": n, "D_h": 24 * n, "total_mm": tot, "I_mmh": tot / (24 * n)})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- W1 lead (plan section 5, Q14_2c)
def w1_lead(fs_main, rho):
    rows = []
    for (col, site, year), (ts, local, mask, fs, th60) in sorted(fs_main.items()):
        if col != MAIN["column"]:
            continue
        x = np.repeat(100.0 * th60, BINS_PER_H)  # hourly theta -> 6 ten-minute bins, no noise
        _, alarm = w1_relative(x, rho)
        on = np.flatnonzero(alarm & ~np.r_[False, alarm[:-1]])
        below = mask & (fs < 1.0)
        starts = np.flatnonzero(below & ~np.r_[False, below[:-1]])
        for k in starts:
            b = BINS_PER_H * (k + 1) - 1  # the hourly value at the end of hour k
            e = on[(on <= b) & (b - on <= W1_LOOKBACK_H * BINS_PER_H)]
            rows.append({"site": site, "year": year, "fs_lt_1_start_utc": str(ts[k]),
                         "local_date": str(local[k].date()),
                         "w1_lead_h": float((b - e[-1]) / BINS_PER_H) if len(e) else np.nan,
                         "w1_status": "ON_WITHIN_72H" if len(e) else ("ON_SINCE_BEFORE_72H" if alarm[b] else "NOT_ON"),
                         "w1_on_at_fs_lt_1": bool(alarm[b]), "rho": rho, "provenance_w1_input": PROV_SENSOR})
    return pd.DataFrame(rows, columns=["site", "year", "fs_lt_1_start_utc", "local_date", "w1_lead_h", "w1_status",
                                       "w1_on_at_fs_lt_1", "rho", "provenance_w1_input"])


# ----------------------------------------------------------------------------- figures
def figures(fs_main, gpm_by_site, site_df, thr, ev_rain):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "axes.labelsize": 7,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "pdf.fonttype": 42})
    fig, ax = plt.subplots(3, 2, figsize=(6.9, 4.8), sharex="col", gridspec_kw={"height_ratios": [0.7, 1, 1]})
    for j, s in enumerate(site_df.index):
        ev = pd.Timestamp(site_df.loc[s, "event_date"])
        a, b = ev - pd.Timedelta(days=30), ev + pd.Timedelta(days=10)
        r = gpm_by_site[s]["rainfall_mm"].loc[a:b]
        ax[0, j].bar(r.index + pd.Timedelta(hours=12), r.to_numpy(), width=0.8, color="#4C72B0")
        ax[0, j].set_title(f"{s} ({site_df.loc[s, 'district']}), sự kiện {ev.date()}")
        for col, ls, lab in ((MAIN["column"], "-", "B2′(150), chính"), ("B2_150", ":", "B2(150)")):
            if (col, s, ev.year) not in fs_main:
                continue
            ts, local, mask, fs, th60 = fs_main[(col, s, ev.year)]
            loc = ts + pd.Timedelta(hours=LOCAL_UTC_H)
            sel = (loc >= a) & (loc <= b + pd.Timedelta(days=1))
            ax[1, j].plot(loc[sel], 100 * th60[sel], color="k", lw=0.8, ls=ls, label=lab)
            ax[2, j].plot(loc[sel], fs[sel], color="#C44E52", lw=0.8, ls=ls, label=lab)
        ax[2, j].axhline(1.0, color="0.4", lw=0.6, ls="--")
        ax[1, j].legend(frameon=False, loc="lower left")
        for k in (1, 2):
            ax[k, j].axvspan(ev + pd.Timedelta(days=WIN_DAYS[0]), ev + pd.Timedelta(days=WIN_DAYS[1] + 1),
                             color="#FFD54F", alpha=0.35, lw=0)
    ax[0, 0].set_ylabel("GPM (mm/ngày)")
    ax[1, 0].set_ylabel("θ 60 cm (%)")
    ax[2, 0].set_ylabel("FS (cấu hình chính)")
    for j in range(2):
        ax[2, j].set_xlabel("Giờ địa phương (UTC+7); nền vàng: cửa sổ sự kiện")
        ax[2, j].tick_params(axis="x", rotation=30)
    fig.tight_layout(pad=0.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(OUT, f"{P}fig_events.{ext}"), dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(4.6, 3.4))
    d = np.geomspace(1, 168, 50)
    ax.plot(d, CAINE[0] * d ** CAINE[1], color="k", lw=1, label="Caine (1980)")
    ax.plot(d, GUZZETTI[0] * d ** GUZZETTI[1], color="k", lw=1, ls="--", label="Guzzetti et al. (2008)")
    styles = {("B1", "dry"): ("#4C72B0", "o"), ("B1", "wet"): ("#4C72B0", "s"), ("B2_150", "dry"): ("#C44E52", "o"),
              ("B2_150", "wet"): ("#C44E52", "s"), ("B2p_150", "dry"): ("#55A868", "o"),
              ("B2p_150", "wet"): ("#55A868", "s")}
    for (col, init, s), g in thr.groupby(["column", "init", "beta_site"], sort=False):
        g = g[g["status"] == "RESOLVED"]
        if g.empty:
            continue
        colr, mk = styles[(col, init)]
        off = 1.04 if s == site_df.index[1] else 0.96
        ax.errorbar(g["D_h"] * off, g["I_threshold_mmh"],
                    yerr=[g["I_threshold_mmh"] - g["I_lower_mmh"].clip(lower=0.5), np.zeros(len(g))],
                    color=colr, marker=mk, ms=3, lw=0.6, ls="-" if s == site_df.index[0] else ":",
                    mfc="none" if s == site_df.index[1] else colr,
                    label=f"HYDRUS {col}, {'khô' if init == 'dry' else 'ướt'}, β {s}")
    for s, g in ev_rain.groupby("site"):
        ax.scatter(g["D_h"], g["I_mmh"], marker="*", s=30, zorder=5, label=f"mưa sự kiện {s} (1, 3, 7 ngày)")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("D (h)")
    ax.set_ylabel("I (mm/h)")
    ax.legend(frameon=False, fontsize=5, loc="upper right")
    fig.tight_layout(pad=0.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(OUT, f"{P}fig_id.{ext}"), dpi=200)
    plt.close(fig)


# ----------------------------------------------------------------------------- gates
def gate_g1(stage, site_df):
    with open(LSA23_MAN, encoding="utf-8") as f:
        m23 = json.load(f)["events"]["2017-10-10"]["dataset"]
    m25 = pd.read_parquet(LSA25_MAN).set_index("path")
    obs = {"vg_params": [sha256(VG), sha256(VG_MIRROR)],
           "lsa2_3_dataset_2017-10-10": [sha256(LSA23), m23["sha256"]],
           "lsa2_5_positives_features_2017-08-02": [sha256(LSA25), m25.loc[LSA25, "sha256"]]}
    ok = all(a == b for a, b in obs.values()) and m23["path"] == LSA23
    rain_mod.load_gpm(SITE_YB)  # raises if the YenBai_001 GPM files differ from their config/simulator_v1.yaml SHA256
    obs["gpm_YenBai_001_files"] = "SHA256 = config/simulator_v1.yaml (rain.load_gpm)"
    old = pd.read_csv(load_simulator_config()["gpm"]["files"][SITE_YB][1]["path"],
                      parse_dates=["date"]).set_index("date")
    new = load_site_gpm(SITE_YB)
    same_idx = old.index.equals(new.index)
    a, b = old["rainfall_mm"], new["rainfall_mm"]
    nan_same = same_idx and bool((a.isna() == b.isna()).all())
    diff = float((a - b).abs().max()) if same_idx else np.nan
    obs["gpm_YenBai_001_redownload"] = {"rows": [len(old), len(new)], "same_dates": same_idx, "same_nan": nan_same,
                                        "max_abs_diff_mm": diff, "tol_mm": G1_GPM_TOL_MM}
    ok = ok and same_idx and nan_same and diff <= G1_GPM_TOL_MM
    obs["gpm_new_sha256"] = {k: sha256(gpm_path(k)) for k in list(EVENTS) + [SITE_YB]}
    obs["amatya_event_table_sha256"] = sha256(AMATYA)
    obs["note"] = "re-download differs on the 1st of each month; cause and handling in D15, D17"
    return {"gate_id": "G1_INPUT_HASHES_GPM", "status": "PASS" if ok else "FAIL", "observed": obs}


def gate_g2(row, obs):
    """m14_2 code on the m14_1 set-up (150 cm, Rosetta Ks x 1, 2017) vs the m14_1 Obs_Node.out, daily theta 20/60."""
    if not row["usable"]:
        return {"gate_id": "G2_REPRODUCES_M14_1", "status": "FAIL", "observed": {"run": row["status"]}}
    start = pd.Timestamp(2017, *M1.SPIN_START)
    ref, _ = M1.read_obs(M141_WS)
    a, _ = M1.hydrus_daily(ref, start)
    b, _ = M1.hydrus_daily(obs, start)
    diff = {d: float((a[d] - b[d]).abs().max()) for d in ("20", "60")}
    ok = a.index.equals(b.index) and all(v <= G2_TOL for v in diff.values())
    return {"gate_id": "G2_REPRODUCES_M14_1", "status": "PASS" if ok else "FAIL",
            "observed": {"reference": M141_WS + "/Obs_Node.out", "max_abs_diff_daily_theta": diff, "tol": G2_TOL,
                         "n_days": len(b)}}


def gate_g3(rows):
    df = pd.DataFrame(rows)
    conv = df[df["usable"]]
    bal_ok = bool((conv["max_abs_watbalr_pct"].abs() < M1.G1_BAL_PCT).all() and conv["obs_complete"].all())
    gpm = df[df["exp"] != "R_ID"]
    rid = df[df["exp"] == "R_ID"]
    rain_ok = bool((gpm["rain_abs_diff_mm"] <= M1.G3_TOL_MM).all() and (rid["rain_abs_diff_mm"] <= M1.G3_TOL_MM).all())
    return {"gate_id": "G3_BALANCE_RAIN", "status": "PASS" if bal_ok and rain_ok else "FAIL",
            "observed": {"n_runs": len(df), "n_converged": len(conv),
                         "max_abs_watbalr_pct_converged": float(conv["max_abs_watbalr_pct"].max()) if len(conv) else None,
                         "all_obs_complete": bool(conv["obs_complete"].all()),
                         "max_rain_diff_mm_gpm_daily": float(gpm["rain_abs_diff_mm"].max()),
                         "max_rain_diff_mm_id_total": float(rid["rain_abs_diff_mm"].max()) if len(rid) else None,
                         "tol_mm": M1.G3_TOL_MM, "limit_pct": M1.G1_BAL_PCT}}


def run_pytest(target):
    r = subprocess.run([sys.executable, "-m", "pytest", target, "-q", "-p", "no:cacheprovider"], capture_output=True,
                       text=True)
    summary = (r.stdout.strip().splitlines() or [""])[-1]
    return r.returncode, summary if r.returncode == 0 else f"{summary} | {(r.stdout + r.stderr)[-1500:]}"


# ----------------------------------------------------------------------------- main
def main(stage, exe, out=None):
    global OUT
    dev = stage in ("dev", "dev2")
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    ws_root = os.path.abspath(os.path.join(OUT, "hydrus_ws"))
    os.makedirs(ws_root, exist_ok=True)
    t0 = time.time()
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m14_2 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; exe {exe}")
    site_df = sites()
    site_keys = ["MCC"] if dev else list(EVENTS)
    gpm_by_site = {k: load_site_gpm(k) for k in EVENTS} | {SITE_YB: rain_mod.load_gpm(SITE_YB)}
    if MCC_GPM_OLD:
        gpm_by_site["MCC"] = gpm_by_site[SITE_YB]  # D17: same IMERG cell; frozen YenBai_001 input of m12_x, m14_1
    vgd = pd.read_csv(VG).set_index("config").to_dict("index")
    gamma_d = float(pd.read_csv(M1.SOIL).iloc[0]["gamma_kN_m3"])
    rho = float(load_simulator_config()["thresholds"]["per_site"][SITE_YB]["W1_rho"])
    tl = tasks(stage, site_keys)
    cfg = {"stage": stage, "plan_commit": plan_commit, "deviations_commit": dev_commit,
           "sites": site_df.drop(columns=["site"]).to_dict("index"), "site_keys_run": site_keys,
           "gpm_files": {"MCC": "YenBai_001 frozen files (config/simulator_v1.yaml), D17" if MCC_GPM_OLD
                         else gpm_path("MCC"), "TT": gpm_path("TT")},
           "years": [2017] if dev else M1.YEARS, "soils": {s: vgd[s] for s in SOILS}, "main": MAIN,
           "verdict_columns": VERDICT_COLUMNS, "columns_soil_base_cm_base_ks_factor": COLUMNS, "slip_cm": SLIP_CM,
           "interface_node": "node at z = H in the soil layer", "obs_cm": OBS_CM, "dx_cm": M1.DX_CM,
           "initial": {"R_GPM": f"hydrostatic, h = {M1.H_BOTTOM_CM:g} cm at the bottom", "R_ID": ID_INIT_H_CM},
           "spin_start": M1.SPIN_START, "season_end": M1.SEASON_END, "analysis_local_dates": ANALYSIS,
           "top_bc": "3 atmospheric with surface runoff", "bot_bc": "4 free drainage", "hCritS_cm": M1.HCRITS_CM,
           "hCritA_cm": M1.HCRITA_CM, "solver_setting_A": M1.SOLVER, "dtmax_day": M1.OBS_DT_DAY, "l": M1.L_PORE,
           "rain": "GPM daily uniform over the UTC day, < R_MIN = 0 (m14_1 D6)", "r_min_mm": rain_mod.R_MIN,
           "et_mm_day": {"main": 0.0, "sensitivity": ET_SENS_MM_DAY}, "gamma_d_kN_m3": gamma_d, "gamma_w": GAMMA_W,
           "c_kpa": C_KPA, "phi_deg": PHI_DEG, "beta_q": BETA_Q, "slope_min_deg": SLOPE_MIN_DEG,
           "id": {"D_h": ID_D_H, "I_mmh": ID_I_MMH, "max_mm": ID_MAX_MM, "dry_h": ID_DRY_H, "columns": ID_COLUMNS,
                  "z_cm": ID_Z_CM, "dev_cells": DEV_ID if stage == "dev" else None},
           "event_window_days": WIN_DAYS, "local_utc_h": LOCAL_UTC_H, "delta_sim_pp": DELTA_SIM,
           "other_day_rate_max": OTHER_MAX, "caine": CAINE, "guzzetti": GUZZETTI, "id_report_D_h": ID_REPORT_D,
           "w1": {"rho": rho, "lookback_h": W1_LOOKBACK_H, "bins_per_hour": BINS_PER_H},
           "saturated_rule": {"hours": SAT_HOURS, "poll_s": POLL_S, "rule": "h >= 0 at every soil-layer obs node (D16)"},
           "hydrus_timeout_s": HYDRUS_TIMEOUT_S, "n_workers": N_WORKERS,
           "n_runs": {e: sum(t["exp"] == e for t in tl) for e in ("G2", "R_GPM", "R_ET", "R_ID")},
           "provenance": [PROV_RS, PROV_EV, PROV_MODEL, PROV_SENSOR]}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log(f"experiment config written; runs {cfg['n_runs']}")
    write_csv(site_df, "sites.csv")

    gates = [gate_g1(stage, site_df)]
    log(f"G1 {gates[-1]['status']}: {jdump(gates[-1]['observed'])}")

    rows, obs = [], {}
    with ThreadPoolExecutor(max_workers=N_WORKERS) as ex:
        futs = [ex.submit(execute, exe, ws_root, t, gpm_by_site, vgd) for t in tl]
        for i, f in enumerate(futs):
            row, o = f.result()
            rows.append(row)
            if o is not None:
                obs[row["name"]] = o
            if row["status"] != "OK":
                log(f"run {row['name']}: {row['status']} at t {row['t_last_obs_day']:g} d"
                    + (f" (SATURATED from t {row['sat_start_time_day']:g} d)" if row["saturated"] else "")
                    + f"; {row['error_msg'][:80]}")
            if (i + 1) % 20 == 0:
                log(f"{i + 1}/{len(tl)} runs done")
    runs = pd.DataFrame(rows)
    write_csv(runs, "run_status.csv")
    log(f"HYDRUS: {len(runs)} runs, status {runs['status'].value_counts().to_dict()}, in {time.time() - t0:.0f} s")
    g2rows = runs[runs["exp"] == "G2"]
    if len(g2rows):
        g2row = g2rows.iloc[0].to_dict()
        gates.append(gate_g2(g2row, obs.get(g2row["name"])))
        log(f"G2 {gates[-1]['status']}: {jdump(gates[-1]['observed'])}")
    gates.append(gate_g3(rows))
    log(f"G3 {gates[-1]['status']}: {jdump(gates[-1]['observed'])}")
    rc4, msg4 = run_pytest(G4_TEST)
    gates.append({"gate_id": "G4_FS_HAND_CASES", "status": "PASS" if rc4 == 0 else "FAIL",
                  "observed": {"test": G4_TEST, "returncode": rc4, "summary": msg4}})
    log(f"G4 {gates[-1]['status']}: {msg4}")

    if obs:
        obs_long = pd.concat([o.assign(**{k: runs.set_index("name").loc[n, k] for k in ("exp", "soil", "column")},
                                       run=n) for n, o in obs.items()], ignore_index=True)
        obs_long["provenance"] = PROV_MODEL
        obs_long.to_parquet(os.path.join(OUT, P + "hydrus_obs.parquet"), index=False)

    id_rows = [r for r in rows if r["exp"] == "R_ID"]
    thr = id_delta = id_cells = None
    if id_rows:
        thr, id_delta, id_cells = id_eval(id_rows, obs, vgd, site_df, gamma_d)
        log("R-ID min FS per cell: " + jdump(id_cells[["column", "init", "beta_site", "D_h", "I_mmh", "usable",
                                                       "min_fs"]].to_dict("records")))
    verdict = None
    if dev:  # plan section 4, D16: dev does not compute FS in the event windows nor count FS < 1 days
        log("dev: R-GPM FS not computed (plan section 4)")
    else:
        gpm_rows = [r for r in rows if r["exp"] in ("R_GPM", "R_ET")]
        cells, delta_rows, fs_hourly, main_cross, fs_main = grid_eval(gpm_rows, obs, vgd, site_df, gamma_d,
                                                                      gpm_by_site)
        fs_hourly["provenance"] = PROV_MODEL
        fs_hourly.to_parquet(os.path.join(OUT, P + "fs_hourly.parquet"), index=False)
        write_csv(cells, "events.csv")
        write_csv(pd.DataFrame(delta_rows + id_delta), "delta.csv")
        write_csv(thr, "id_threshold.csv")
        write_csv(id_cells, "id_cells.csv")
        er = event_rain(gpm_by_site, site_df)
        write_csv(er, "event_rain.csv")
        w1 = w1_lead(fs_main, rho)
        write_csv(w1, "w1_lead.csv")
        figures(fs_main, gpm_by_site, site_df, thr, er)
        et0 = cells["et_mm_day"] == 0.0

        def verdict_for(col):
            sel = ((cells["soil"] == MAIN["soil"]) & (cells["column"] == col) & (cells["z_cm"] == MAIN["z_cm"])
                   & et0 & (cells["c_kpa"] == MAIN["c_kpa"]) & (cells["phi_deg"] == MAIN["phi_deg"])
                   & (cells["beta_q"] == MAIN["beta_q"]))
            mc = cells[sel].iloc[0].to_dict()
            dm = pct([x["delta_pp"] for x in main_cross if x["column"] == col])
            ev = {s: mc[f"event_{s}"] for s in site_df.index}
            mr = runs[(runs["exp"] == "R_GPM") & (runs["soil"] == MAIN["soil"]) & (runs["column"] == col)]
            return {"column": col,
                    "Q14_2a": {"verdict": classify_a(dm["median"]), "delta_pp": dm, "sim_range_pp": DELTA_SIM,
                               "crossings": [x for x in main_cross if x["column"] == col]},
                    "Q14_2b": {"verdict": classify_b(ev, mc["other_day_rate"]), "events": ev,
                               "other_day_rate": mc["other_day_rate"], "n_other_days": mc["n_other_days_fs_lt_1"],
                               "n_season_days": mc["n_season_days"], "limit": OTHER_MAX},
                    "season_status": mr.groupby("site")["status"].value_counts().unstack(fill_value=0)
                    .to_dict("index"),
                    "saturated_seasons": mr[mr["saturated"]][["site", "year", "sat_start_time_day"]]
                    .to_dict("records"),
                    "fs_saturated_to_surface": {s: mc[f"fs_saturated_to_surface_{s}"] for s in site_df.index}}

        per_col = {col: verdict_for(col) for col in VERDICT_COLUMNS}
        vm = per_col[MAIN["column"]]
        consistent = cells[et0 & (cells["class_q14_2b"] == "CONSISTENT")]
        rep = thr[thr["D_h"].isin(ID_REPORT_D)]
        verdict = {
            "Q14_2a": {**vm["Q14_2a"], "rule": "plan section 5; crossings in local 1 May - 31 Oct; FS up to the "
                                               "SATURATED stop (D16)"},
            "Q14_2b": vm["Q14_2b"], "main_config": MAIN, "per_column": per_col,
            "beta_main_deg": {s: float(site_df.loc[s, "beta_p50_deg"]) for s in site_df.index},
            "descriptive": {
                "q14_2b_class_counts_et0": cells[et0]["class_q14_2b"].value_counts().to_dict(),
                "consistent_region_et0": {"n_cells": len(consistent), "n_cells_total": int(et0.sum()),
                                          **{k: consistent[k].value_counts().sort_index().to_dict()
                                             for k in ("soil", "column", "z_cm", "c_kpa", "phi_deg", "beta_q")}},
                "et_sensitivity": cells[~et0 & (cells["c_kpa"] == MAIN["c_kpa"]) & (cells["phi_deg"] == MAIN["phi_deg"])
                                        & (cells["beta_q"] == MAIN["beta_q"])].to_dict("records"),
                "delta_all_grid_et0": pct(cells[et0]["delta_median_pp"].dropna()),
                "id_ratio": rep[["column", "init", "beta_site", "D_h", "I_lower_mmh", "I_threshold_mmh", "status",
                                 "ratio_threshold_caine", "ratio_threshold_guzzetti"]].to_dict("records"),
                "w1": {"n_episodes": len(w1), "status_counts": w1["w1_status"].value_counts().to_dict(),
                       "lead_h": pct(w1["w1_lead_h"].dropna())},
                "run_status": runs.groupby(["exp", "soil", "column", "et"])["status"].value_counts()
                .rename("n").reset_index().to_dict("records")},
            "statement": "FS < 1 là của mô hình với đất và tham số giả định, không phải dự báo sạt lở."}
        write_text(os.path.join(OUT, P + "verdict.json"), jdump(verdict, indent=2) + "\n")
        for col, v in per_col.items():
            log(f"{col}: Q14_2a {v['Q14_2a']['verdict']} ({jdump(v['Q14_2a']['delta_pp'])}); Q14_2b "
                f"{v['Q14_2b']['verdict']} ({jdump(v['Q14_2b']['events'])}, other {v['Q14_2b']['other_day_rate']:.4f})")
        rc5, msg5 = run_pytest("tests/")
        gates.append({"gate_id": "G5_PYTEST", "status": "PASS" if rc5 == 0 else "FAIL",
                      "observed": {"returncode": rc5, "summary": msg5}})
        log(f"G5 {gates[-1]['status']}: {msg5}")

    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m14_2", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates,
                      "verdict": verdict and {q: verdict[q]["verdict"] for q in ("Q14_2a", "Q14_2b")}},
                     indent=2) + "\n")
    import phydrus
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scipy", "phydrus", "pyproj",
                                                            "matplotlib", "pyarrow")},
           "hydrus": {"executable": exe, "sha256": sha256(exe), "computational_module_version": M1.hydrus_version(exe)},
           "phydrus_version": phydrus.__version__, "git_head": git("rev-parse", "HEAD"),
           "runtime_s": round(time.time() - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    log(f"m14_2 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t0:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(M1.LOG) + "\n")


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m14_2/m14_2_report.md first")
    dst = "artifacts/results/m14_2"
    os.makedirs(dst, exist_ok=True)
    allf = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]  # hydrus_ws not mirrored
    big = (P + "hydrus_obs.parquet", P + "fs_hourly.parquet")  # 23-25 MB each: hash only (D18)
    files = [f for f in allf if f not in big]
    for f in files:
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "not_mirrored_D18": list(big),
         "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(os.path.join(OUT, f))}
                   for f in allf}}, indent=2) + "\n")
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files)} files to {dst}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "dev2", "official"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--exe", default=os.environ.get("HYDRUS_EXE", M1.DEFAULT_EXE))
    ap.add_argument("--crawl", action="store_true")
    ap.add_argument("--check-gpm", action="store_true")
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.crawl:
        crawl()
    elif a.check_gpm:
        gpm_check()
    elif a.mirror:
        mirror()
    elif a.stage in ("dev", "dev2"):
        if not a.out:
            raise SystemExit("--stage dev needs --out outside results/")
        main(a.stage, a.exe, a.out)
    elif a.stage == "official":
        main("official", a.exe)
    else:
        ap.error("--stage, --crawl or --mirror")
