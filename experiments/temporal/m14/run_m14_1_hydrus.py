"""m14_1: HYDRUS-1D cross-check of the memory time scale T* of the bucket model (YenBai_001, GPM rain).

Plan: artifacts/decisions/m14_1_plan.md; deviations: artifacts/decisions/m14_1_deviations.md.
HYDRUS-1D (PC-Progress, Richards equation) runs through phydrus; the executable path comes from --exe or the
HYDRUS_EXE environment variable (Windows: H1D_CALC.EXE of HYDRUS-1D 4.x; Linux: a gfortran build). The bucket model is
src/iot/simulator (sample_params, constrain, rain.gpm_rain, hydrology; unchanged) on the 32 YenBai_001 CAL windows of
m12_14. The per-node T* functions are copied from experiments/iot/m12/run_m12_14_tstar_fix.py and
run_m12_13_era5_coolr.py (node_rho, median_tstar, per_node, api_matrix, rho_curve, daily_mean); scripts are not imported.
Provenance: GPM IMERG rain, soil properties (OpenLandMap) and ERA5-Land: HISTORICAL_REMOTE_SENSING; HYDRUS-1D and bucket
soil moisture: model output (SIMULATED). No slope stability, no factor of safety. Experimental prototype; no
operational claim. HYDRUS work folders are written under results/m14_1/hydrus_ws/ (gitignored, never mirrored).
Official run 1 failed (G1); its folder is results/m14_1/run1_failed/ and run 2 uses hCritS = 0 and solver setting A
for all 7 configs (D10). A config that fails in any season is NOT_CONVERGED: no T*, a different class in the count.
Run 2 also stopped at G1 (3 configs not converged); results come from its own work folders with --reuse-ws, which does
not call HYDRUS (D11). T* of a NOT_CONVERGED config on its converged seasons is descriptive only (D11).

Run from the repo root:
    python experiments/temporal/m14/run_m14_1_hydrus.py --stage dev --out <scratch dir>   # 2017, Rosetta x1 only
    python experiments/temporal/m14/run_m14_1_hydrus.py --stage official                  # writes results/m14_1/
    python experiments/temporal/m14/run_m14_1_hydrus.py --stage official --reuse-ws       # run 2 folders (D11)
    python experiments/temporal/m14/run_m14_1_hydrus.py --mirror                          # after the report
"""
import argparse
import hashlib
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd
from scipy.signal import lfilter
from scipy.stats import spearmanr

sys.path.insert(0, os.path.abspath("."))

from src.iot.simulator import rain as rain_mod  # noqa: E402
from src.iot.simulator.hydrology import hydrology, sun_forcing  # noqa: E402
from src.iot.simulator.params import constrain, load_simulator_config, sample_params  # noqa: E402

OUT = "results/m14_1"
P = "m14_1_"
PLAN = "artifacts/decisions/m14_1_plan.md"
DEV = "artifacts/decisions/m14_1_deviations.md"
CAL14 = "artifacts/results/m12_14/m12_14_calibration.json"
SOIL = "satelite_data/data/geotechnical_csv/YenBai_001_soil_properties.csv"
ERA5 = "satelite_data/data/era5_land_csv/YenBai_001_era5_land_data_crawl_2017-01-01_2023-12-31.csv"
DEFAULT_EXE = r"D:\HYDRUS-1D\H1D_CALC.EXE"
SITE = "YenBai_001"
PROV_RS, PROV_MODEL = "HISTORICAL_REMOTE_SENSING", "SIMULATED"
# plan section 2
COLUMN_CM, DX_CM, OBS_CM = 150, 1.0, (20, 40, 60)
H_BOTTOM_CM = -100.0
SPIN_START, SEASON_END = (4, 1), (10, 31)
YEARS = list(range(2017, 2024))
KS_SCALES = (0.1, 1.0, 10.0)
SOILS = ("ROSETTA3", "CARSEL_PARRISH_CL")
CP_CLAY_LOAM = {"thr": 0.095, "ths": 0.41, "Alfa": 0.019, "n": 1.31, "Ks": 6.24}  # Ks 0.26 cm/h (D3)
L_PORE = 0.5
ET_MM_DAY = (0.0, 3.0)  # no potential ET column in ERA5-Land: 0 (main), 3 mm/day (sensitivity, plan section 2; D4)
HCRITA_CM = 1e5
HCRITS_CM = 0.0  # BC 3 with surface runoff; the phydrus default 1e30 means unlimited ponding (run 1; D10)
SOLVER = {"maxit": 20, "tolth": 1e-4, "dt": 1e-5, "dtmin": 1e-8}  # setting A (D10); TolH 1 cm, dtMax 1/24 day kept
RUN1_WS = "results/m14_1/run1_failed/hydrus_ws"
OBS_DT_DAY = 1 / 24  # hourly obs-node print; daily mean of the 24 values of a day (D5)
# plan section 3 (m12_13 / m12_14 constants)
T_GRID = np.geomspace(0.5, 60, 61)
SEASON_MONTHS = (5, 10)
SPIN_DAYS, N_DAYS = 30, 60
MIN_DAYS, PTP_MIN = 20, 1e-6
CAL_BASES, IDX = [7760, 7780, 7800, 7820, 7840, 7860], (24, 40)
SITES_ORDER = ["YenBai_001", "LaiChau_001", "SonLa_001"]
LAYERS = {"20": 0, "60": 2}
STORM_MM, DRY_MM, DRY_DAYS = 20.0, 1.0, 5
# plan section 4
LN2, TOL = math.log(2.0), 1e-9
ROBUST_MIN = 4
G1_BAL_PCT, G3_TOL_MM = 1.0, 1e-6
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


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def jdump(x, **kw):
    return json.dumps(x, default=lambda v: v.tolist() if isinstance(v, np.ndarray) else
                      (v.item() if hasattr(v, "item") else str(v)), **kw)


# ----------------------------------------------------------------------------- T* (copied from m12_13 / m12_14)
def api_matrix(rain):
    """API_T(t) = P(t) + exp(-1/T) API_T(t - 1), API(-1) = 0, for every T in T_GRID; shape (61, len(rain))."""
    return np.vstack([lfilter([1.0], [1.0, -np.exp(-1.0 / T)], rain) for T in T_GRID])


def rho_curve(A, y):
    """Spearman rho of each API row against y."""
    return np.array([spearmanr(a, y)[0] for a in A])


def daily_mean(theta):
    """Daily mean theta over complete days (a failed node: days entirely before t_f)."""
    nd_ = len(theta) // 144
    return theta[:nd_ * 144].reshape(nd_, 144, 3).mean(axis=1)


def node_rho(A, y):
    """A node is used when it has >= 20 valid days and ptp(y) > 1e-6; its rho(T), else None."""
    if len(y) < MIN_DAYS or np.ptp(y) <= PTP_MIN:
        return None
    return rho_curve(A, y)


def median_tstar(curves):
    """Median rho(T) over the used nodes (NaN ignored); T* = first T reaching the largest median; rho* = that median."""
    C = np.vstack(curves)
    med = np.nanmedian(C, axis=0)
    k = int(np.nanargmax(med))
    return float(T_GRID[k]), float(med[k]), med, int(np.isnan(C).sum())


def per_node(items):
    """items: (seed, A, y) per node and depth -> T*, rho*, median curve, used nodes, dropped seeds."""
    used, dropped = [], []
    for seed, A, y in items:
        rho = node_rho(A, y)
        if rho is None:
            dropped.append(int(seed))
        else:
            used.append((int(seed), rho, len(y)))
    assert used, "no CAL node left after the 20-day / ptp rule"
    T, r, med, n_nan = median_tstar([x for _, x, _ in used])
    return {"T_star": T, "rho_max": r, "rho": med, "n_days": int(sum(n for _, _, n in used)), "n_nodes_used": len(used),
            "n_nodes_dropped": len(dropped), "dropped_seeds": dropped, "n_nan_rho": n_nan,
            "nodes": [(s, x) for s, x, _ in used]}


def node_tstar_spread(res):
    """Descriptive: T at the max of each node's own rho curve (p10, p50, p90)."""
    t = [float(T_GRID[int(np.nanargmax(x))]) for _, x in res["nodes"]]
    return [float(np.percentile(t, q)) for q in (10, 50, 90)]


# ----------------------------------------------------------------------------- windows (m12_13 windows13, copied)
def cal_windows():
    """m12_14 CAL: node k (sorted by seed) gets SITES[k mod 3], YEARS[(k // 3) mod 7]; start by the m12_10 rule."""
    rows = []
    specs = sorted((sb + i, i, sb) for sb in CAL_BASES for i in range(*IDX))
    for k, (seed, i, sb) in enumerate(specs):
        site, year = SITES_ORDER[k % 3], YEARS[(k // 3) % len(YEARS)]
        start, _ = rain_mod.window_start(seed, year)
        rows.append({"seed": seed, "i": i, "seed_base": sb, "site": site, "year": year, "start": start})
    w = pd.DataFrame(rows)
    return w[w["site"] == SITE].reset_index(drop=True)


def api_for(gpm, start):
    day = gpm["rainfall_mm"].loc[start - pd.Timedelta(days=SPIN_DAYS):start + pd.Timedelta(days=N_DAYS - 1)]
    assert len(day) == SPIN_DAYS + N_DAYS and not day.isna().any()
    return api_matrix(day.to_numpy())[:, SPIN_DAYS:]


# ----------------------------------------------------------------------------- bucket (src/iot/simulator)
def bucket(wins, gpm, m, sim):
    """Hydrology only on each CAL window (triangle split, C-SOIL, m), as m12_14 hydro13; returns per-depth items and
    the daily theta of every node."""
    nr = sim["noise_ranges"]
    items, daily = {d: [] for d in LAYERS}, {}
    for w in wins.to_dict("records"):
        rain, _ = rain_mod.gpm_rain(SITE, w["start"], N_DAYS, w["seed"], "triangle", gpm)
        p = constrain(sample_params(w["i"], np.random.default_rng(w["seed"]), nr), w["seed"], True, m)
        theta, _, t_f, _ = hydrology(p, rain, sun_forcing(N_DAYS * 144))
        dm = daily_mean(theta)
        n = len(dm)
        dates = pd.date_range(w["start"], periods=N_DAYS, freq="D")
        mon = dates[:n].month
        ok = (mon >= SEASON_MONTHS[0]) & (mon <= SEASON_MONTHS[1])
        assert ok.all()
        A = api_for(gpm, w["start"])[:, :n][:, ok]
        for d, j in LAYERS.items():
            items[d].append((w["seed"], A, dm[ok, j]))
        daily[w["seed"]] = pd.DataFrame(dm, index=dates[:n], columns=["20", "40", "60"])
    return {d: per_node(items[d]) for d in LAYERS}, daily


# ----------------------------------------------------------------------------- HYDRUS-1D
def bucket_et(wins, gpm, m, sim):
    """D13, post hoc, descriptive: actual bucket ET (mm/day) per CAL window, and its wet-soil maximum."""
    nr, et, etmax = sim["noise_ranges"], [], []
    sun = sun_forcing(N_DAYS * 144)
    for w in wins.to_dict("records"):
        rain, _ = rain_mod.gpm_rain(SITE, w["start"], N_DAYS, w["seed"], "triangle", gpm)
        p = constrain(sample_params(w["i"], np.random.default_rng(w["seed"]), nr), w["seed"], True, m)
        theta, _, _, wb = hydrology(p, rain, sun)
        et.append(wb["et_mm"] / (len(theta) / 144))
        etmax.append(p["et_max_mm"] * float(sun[:144].sum()))
    return {"actual_mm_day_median": float(np.median(et)),
            "actual_mm_day_p10_p90": [float(np.percentile(et, q)) for q in (10, 90)],
            "wet_max_mm_day_median": float(np.median(etmax)),
            "wet_max_mm_day_min_max": [float(min(etmax)), float(max(etmax))], "n_windows": len(et)}


def vg_params():
    """Rosetta 3 (SSC + BD, log10 estimates back-transformed) and Carsel & Parrish (1988) clay loam."""
    from rosetta import rosetta
    s = pd.read_csv(SOIL).iloc[0]
    sand, clay = float(s["sand_percent"]), float(s["clay_percent"])
    silt, bd = 100.0 - sand - clay, float(s["bulk_density_kg_m3"]) / 1000.0
    mean, std, code = rosetta(3, [[sand, silt, clay, bd]], estimate_type="log")
    mean, std = mean[0], std[0]
    ros = {"thr": float(mean[0]), "ths": float(mean[1]), "Alfa": float(10 ** mean[2]), "n": float(10 ** mean[3]),
           "Ks": float(10 ** mean[4])}
    raw = {"code": int(code[0]), "inputs_sand_silt_clay_pct_bd_g_cm3": [sand, silt, clay, bd],
           "log10_alpha_1_per_cm": float(mean[2]), "log10_n": float(mean[3]), "log10_Ks_cm_per_day": float(mean[4]),
           "std": {"thr": float(std[0]), "ths": float(std[1]), "log10_alpha": float(std[2]), "log10_n": float(std[3]),
                   "log10_Ks": float(std[4])}, "Lpar_rosetta": float(mean[6])}
    assert raw["code"] == 3, "Rosetta did not use the SSC+BD model"
    return {"ROSETTA3": ros, "CARSEL_PARRISH_CL": dict(CP_CLAY_LOAM)}, raw


def configs(dev):
    out = [{"soil": s, "ks_scale": k, "et_mm_day": 0.0} for s in SOILS for k in KS_SCALES]
    if dev:
        return [c for c in out if c["soil"] == "ROSETTA3" and c["ks_scale"] == 1.0]
    return out + [{"soil": "ROSETTA3", "ks_scale": 1.0, "et_mm_day": 3.0}]  # ET sensitivity (D4), descriptive


def cfg_name(c):
    return f"{c['soil']}_Ks{c['ks_scale']:g}_ET{c['et_mm_day']:g}"


def season_rain(gpm, year):
    """Daily GPM from 1 April to 31 October; days < R_MIN count as 0 (the simulator's split rule, D6)."""
    a, b = pd.Timestamp(year, *SPIN_START), pd.Timestamp(year, *SEASON_END)
    r = gpm["rainfall_mm"].loc[a:b]
    assert len(r) == (b - a).days + 1 and not r.isna().any()
    return r.where(r >= rain_mod.R_MIN, 0.0)


def run_hydrus(exe, ws, vg, c, rain_mm):
    """One season: 150 cm column, 1 cm grid, obs nodes 20/40/60 cm, atmospheric top with runoff, free drainage,
    hydrostatic start with h = -100 cm at the bottom."""
    import phydrus as ps
    if os.path.isdir(ws):
        shutil.rmtree(ws)
    n = len(rain_mm)
    ml = ps.Model(exe_name=exe, ws_name=ws, name="m14_1", time_unit="days", length_unit="cm")
    print_days = list(range(7, n, 7)) + [n]
    ml.add_time_info(tinit=0, tmax=n, print_array=print_days, dt=SOLVER["dt"], dtmin=SOLVER["dtmin"],
                     dtmax=OBS_DT_DAY)
    ml.time_info.update({"lPrint": True, "tPrintInterval": OBS_DT_DAY})
    ml.add_waterflow(model=0, maxit=SOLVER["maxit"], tolth=SOLVER["tolth"], top_bc=3, bot_bc=4)
    m = ml.get_empty_material_df(n=1)
    m.loc[1] = [vg["thr"], vg["ths"], vg["Alfa"], vg["n"], vg["Ks"] * c["ks_scale"], L_PORE]
    ml.add_material(m)
    prof = ps.create_profile(top=0, bot=-COLUMN_CM, dx=DX_CM, h=0.0, mat=1)
    prof["h"] = H_BOTTOM_CM - (prof["x"].to_numpy(dtype=float) + COLUMN_CM)  # hydrostatic, h = -100 cm at x = -150
    ml.add_profile(prof)
    ml.add_obs_nodes([-float(d) for d in OBS_CM])
    atm = pd.DataFrame({"tAtm": np.arange(1, n + 1, dtype=float), "Prec": rain_mm.to_numpy() / 10.0,
                        "rSoil": np.full(n, c["et_mm_day"] / 10.0)})
    ml.add_atmospheric_bc(atm, hcrits=HCRITS_CM, tatm=0.0, prec=0.0, rsoil=0.0, rroot=0.0, hcrita=HCRITA_CM, rb=0.0, hb=0.0, ht=0.0,
                          ttop=0.0, tbot=0.0, ampl=0.0)
    with pd.option_context("display.precision", 12):
        ml.write_input()
    r = ml.simulate()
    return r.returncode


def read_obs(ws):
    """Obs_Node.out -> (DataFrame time, theta_20, theta_40, theta_60; overflow). phydrus readers need pandas < 3.
    Reading stops at the first record with a '****' field (value out of the print format; run 1, D10)."""
    rows, started, overflow = [], False, False
    path = os.path.join(ws, "Obs_Node.out")
    if not os.path.exists(path):
        return pd.DataFrame(columns=["time", "theta_20", "theta_40", "theta_60"]), False
    with open(path, encoding="latin-1") as f:
        for line in f:
            s = line.split()
            if not s:
                continue
            if s[0] == "time":
                started = True
                continue
            if started:
                if s[0].lower() == "end":
                    break
                if "*" in line:
                    overflow = True
                    break
                v = [float(x) for x in s]
                rows.append([v[0], v[2], v[5], v[8]])
    return pd.DataFrame(rows, columns=["time", "theta_20", "theta_40", "theta_60"]), overflow


def run_status(ws, rc):
    """OK, ERROR_MSG (HYDRUS stopped and wrote Error.msg), RC_<code> or OVERFLOW (D10)."""
    obs, overflow = read_obs(ws)
    err = os.path.join(ws, "Error.msg")
    if os.path.exists(err):
        with open(err, encoding="latin-1") as f:
            msg = " ".join(f.read().split())
        status = "ERROR_MSG"
    else:
        msg = ""
        status = f"RC_{rc}" if rc != 0 else "OVERFLOW" if overflow else "OK"
    t_last = float(obs["time"].max()) if len(obs) else 0.0
    return status, obs, {"status": status, "t_last_obs_day": t_last, "error_msg": msg}


def read_balance(ws):
    with open(os.path.join(ws, "Balance.out"), encoding="latin-1") as f:
        txt = f.read()
    return [float(x) for x in re.findall(r"WatBalR\s+\[%\]\s+(-?[\d.Ee+-]+)", txt)]


def read_atm_prec(ws):
    """Prec column of ATMOSPH.IN as written (cm/day)."""
    with open(os.path.join(ws, "ATMOSPH.IN"), encoding="latin-1") as f:
        lines = f.read().splitlines()
    h = next(i for i, l in enumerate(lines) if l.split()[:2] == ["tAtm", "Prec"])
    vals = []
    for l in lines[h + 1:]:
        if l.strip().lower().startswith("end"):
            break
        vals.append(float(l.split()[1]))
    return np.array(vals)


def hydrus_daily(obs, start):
    """Daily mean of the hourly obs values in (k - 1, k] days -> index date start + k - 1."""
    t = obs["time"].to_numpy()
    k = np.ceil(t - 1e-9).astype(int)
    g = obs.assign(day=k).groupby("day")
    counts = g.size()
    d = g[["theta_20", "theta_40", "theta_60"]].mean()
    d.index = [start + pd.Timedelta(days=int(x) - 1) for x in d.index]
    d.columns = ["20", "40", "60"]
    return d, counts


def hydrus_tstar(daily_by_year, wins, gpm):
    items = {dd: [] for dd in LAYERS}
    for w in wins.to_dict("records"):
        if w["year"] not in daily_by_year:
            continue
        dates = pd.date_range(w["start"], periods=N_DAYS, freq="D")
        y = daily_by_year[w["year"]].reindex(dates)
        assert not y.isna().any().any()
        A = api_for(gpm, w["start"])
        for dd in LAYERS:
            items[dd].append((w["seed"], A, y[dd].to_numpy()))
    return {dd: per_node(items[dd]) for dd in LAYERS}


# ----------------------------------------------------------------------------- recession and lag (plan section 3)
def storm_days(gpm, dates):
    r = gpm["rainfall_mm"]
    out = []
    for d in dates:
        nxt = r.loc[d + pd.Timedelta(days=1):d + pd.Timedelta(days=DRY_DAYS)]
        if r.loc[d] >= STORM_MM and len(nxt) == DRY_DAYS and (nxt < DRY_MM).all():
            out.append(d)
    return out


def efold(x):
    """x[0] = day before the storm, x[1..6] = storm day .. 5 dry days. Peak over x[1:]; tau = days from the peak until
    the excess over x[0] falls to 1/e of the peak excess (linear interpolation); censored if not reached (D7)."""
    b, s = x[0], x[1:]
    kp = int(np.argmax(s))
    A = s[kp] - b
    if not A > 1e-9 * max(1.0, abs(b)):
        return np.nan, "NO_RESPONSE", kp
    target = b + A / math.e
    for k in range(kp + 1, len(s)):
        if s[k] <= target:
            return (k - 1 - kp) + (s[k - 1] - target) / (s[k - 1] - s[k]), "OK", kp
    return np.nan, "CENSORED", kp


def recession(source, cfg, node, daily, gpm):
    rows = []
    idx = daily.index
    for d in storm_days(gpm, idx[1:len(idx) - DRY_DAYS]):
        win = daily.loc[d - pd.Timedelta(days=1):d + pd.Timedelta(days=DRY_DAYS)]
        if len(win) != DRY_DAYS + 2 or win.isna().any().any():
            continue
        r = {}
        for dd in ("20", "60"):
            tau, st, kp = efold(win[dd].to_numpy())
            r[dd] = (tau, st, kp)
            rows.append({"source": source, "config": cfg, "node_seed": node, "storm_date": str(d.date()),
                         "rain_mm": float(gpm["rainfall_mm"].loc[d]), "depth_cm": int(dd), "tau_days": tau,
                         "status": st, "peak_day_after_storm": kp})
        rows.append({"source": source, "config": cfg, "node_seed": node, "storm_date": str(d.date()),
                     "rain_mm": float(gpm["rainfall_mm"].loc[d]), "depth_cm": -1, "tau_days": np.nan,
                     "status": "PEAK_LAG_20_TO_60", "peak_day_after_storm": r["60"][2] - r["20"][2]})
    return rows


def recession_summary(df):
    if df.empty:  # no storm meets the plan rule in the GPM series (D12)
        return {"n_storms": 0, "rule": f"GPM >= {STORM_MM:g} mm, next {DRY_DAYS} days < {DRY_MM:g} mm (D7, D12)"}
    out = {}
    for (src, cfg), g in df.groupby(["source", "config"], sort=False):
        o = {}
        for dd in (20, 60):
            x = g[g["depth_cm"] == dd]
            ok = x[x["status"] == "OK"]["tau_days"]
            o[f"tau_{dd}"] = {"median_days": float(ok.median()) if len(ok) else None, "n_ok": int(len(ok)),
                              "n_censored": int((x["status"] == "CENSORED").sum()),
                              "n_no_response": int((x["status"] == "NO_RESPONSE").sum())}
        lag = g[g["status"] == "PEAK_LAG_20_TO_60"]["peak_day_after_storm"]
        o["peak_lag_20_to_60_days"] = {"median": float(lag.median()) if len(lag) else None, "n": int(len(lag))}
        out[f"{src}:{cfg}"] = o
    return out


# ----------------------------------------------------------------------------- verdict (plan section 4)
def classify(t_h, t_c, t_p):
    dC, dP = abs(math.log(t_h) - math.log(t_c)), abs(math.log(t_h) - math.log(t_p))
    if dC < dP - TOL and dC <= LN2 + TOL:
        v = "SUPPORTS_C"
    elif dP < dC - TOL and dP <= LN2 + TOL:
        v = "SUPPORTS_P"
    elif dC > LN2 + TOL and dP > LN2 + TOL:
        v = "NEITHER"
    else:
        v = "UNCLASSIFIED"  # d_C = d_P <= ln 2: not covered by the plan table (D8)
    return v, dC, dP


def verdict_of(h, tb):
    if not h:
        return {"verdict": "NOT_CONVERGED", "d_C": None, "d_P": None, "T_star_hydrus_60": None}
    v, dC, dP = classify(h["60"]["T_star"], tb["C"]["60"]["T_star"], tb["P"]["60"]["T_star"])
    return {"verdict": v, "d_C": dC, "d_P": dP, "T_star_hydrus_60": h["60"]["T_star"]}


def partial_tstar(by_year, wins, gpm, tb):
    """D11, descriptive: T* on the CAL windows of the converged seasons only; bucket T* on the same windows is the
    median rho curve of the bucket nodes with those seeds."""
    keep = wins[wins["year"].isin(list(by_year))]
    h = hydrus_tstar(by_year, keep, gpm)
    seeds = set(keep["seed"])
    out = {"seasons_used": sorted(by_year), "seasons_dropped": sorted(set(YEARS) - set(by_year)),
           "n_windows": len(keep), "T_star": {d: h[d]["T_star"] for d in LAYERS},
           "rho_max": {d: h[d]["rho_max"] for d in LAYERS}, "rho": {d: h[d]["rho"] for d in LAYERS},
           "vs_bucket_32_windows": verdict_of(h, tb)}
    sub = {br: {d: {"T_star": median_tstar([x for sd, x in tb[br][d]["nodes"] if sd in seeds])[0]} for d in LAYERS}
           for br in ("C", "P")}
    out["bucket_same_windows"] = {br: {d: sub[br][d]["T_star"] for d in LAYERS} for br in ("C", "P")}
    out["vs_bucket_same_windows"] = verdict_of(h, sub)
    return out


def run1_rosetta(wins, gpm, tb):
    """Run 1 (failed, D10) crashed before writing any output. Status of each of its runs, and T* and the verdict class
    from its finished Rosetta seasons (hCritS 1e30, default solver), read only with the same functions."""
    runs = []
    for name in sorted(os.listdir(RUN1_WS)):
        ws = os.path.join(RUN1_WS, name)
        status, obs, st = run_status(ws, 0)  # run 1 return codes were not saved
        bal = read_balance(ws) if status == "OK" else []
        runs.append({"run": name, **st, "max_abs_watbalr_pct": float(np.max(np.abs(bal))) if bal else None})
    ros = {}
    for k in KS_SCALES:
        name = cfg_name({"soil": "ROSETTA3", "ks_scale": k, "et_mm_day": 0.0})
        by_year, bal = {}, []
        for y in YEARS:
            ws = os.path.join(RUN1_WS, f"{name}_{y}")
            status, obs, _ = run_status(ws, 0)
            assert status == "OK", (ws, status)
            d, counts = hydrus_daily(obs, pd.Timestamp(y, *SPIN_START))
            assert (counts == round(1 / OBS_DT_DAY)).all() and len(counts) == len(season_rain(gpm, y))
            by_year[y] = d
            bal += read_balance(ws)
        r = hydrus_tstar(by_year, wins, gpm)
        ros[name] = {"T_star": {d: r[d]["T_star"] for d in LAYERS}, "rho_max": {d: r[d]["rho_max"] for d in LAYERS},
                     "max_abs_watbalr_pct": float(np.max(np.abs(bal))), **verdict_of(r, tb)}
    return {"note": "official run 1, failed G1 (D10); hCritS 1e30 (phydrus default), MaxIt 10, TolTh 1e-3, dt 1e-3, "
                    "dtMin 1e-6; crashed in read_obs on CARSEL_PARRISH_CL_Ks1_ET0_2017 before writing output; "
                    "T* recomputed post hoc from its Obs_Node.out files; descriptive only",
            "runs": runs, "rosetta": ros}


# ----------------------------------------------------------------------------- figure
def figure(daily_h, bucket_daily, wins, gpm, year):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "axes.labelsize": 7,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "pdf.fonttype": 42})
    fig, ax = plt.subplots(3, 1, figsize=(6.9, 4.8), sharex=True, gridspec_kw={"height_ratios": [0.8, 1, 1]})
    a, b = pd.Timestamp(year, 5, 1), pd.Timestamp(year, *SEASON_END)
    r = gpm["rainfall_mm"].loc[a:b]
    ax[0].bar(r.index, r.to_numpy(), width=0.8, color="#4C72B0")
    ax[0].set_ylabel("Mưa GPM\n(mm/ngày)")
    yw = wins[wins["year"] == year]
    for k, dd in enumerate(("20", "60")):
        h = daily_h.loc[a:b, dd] * 100
        ax[k + 1].plot(h.index, h.to_numpy(), color="k", lw=1.0, label="HYDRUS-1D (Rosetta, Ks × 1)")
        for br, col in (("P", "#DD8452"), ("C", "#55A868")):
            for j, s in enumerate(yw["seed"]):
                x = bucket_daily[br][s][dd]
                ax[k + 1].plot(x.index, x.to_numpy(), color=col, lw=0.6, alpha=0.8,
                               label=f"bể chứa {br} ({'m = 1' if br == 'P' else 'm của m12_14'})" if j == 0 else None)
        ax[k + 1].set_ylabel(f"θ {dd} cm (%)")
    ax[1].legend(frameon=False, loc="upper left", ncol=3)
    ax[2].set_xlabel(f"Ngày, {year} (bể chứa: các cửa sổ CAL 60 ngày của m12_14 rơi vào năm {year})")
    fig.tight_layout(pad=0.4)
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(OUT, f"{P}fig_theta_{year}.{ext}"), dpi=200)
    plt.close(fig)


# ----------------------------------------------------------------------------- main
def main(stage, exe, out=None, reuse=False):
    global OUT
    dev = stage == "dev"
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    ws_root = os.path.abspath(os.path.join(OUT, "hydrus_ws"))
    os.makedirs(ws_root, exist_ok=True)
    t0 = time.time()
    saved = None
    if reuse:  # D11: the G1 record of run 2 holds its return codes and per-config status
        with open(os.path.join(OUT, P + "g1_stop.json"), encoding="utf-8") as f:
            saved = json.load(f)["observed"]
        saved_rc = {(r["config"], r["year"]): r["returncode"] for r in saved["per_run"]}
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m14_1 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; exe {exe}"
        + ("; --reuse-ws: run 2 work folders, HYDRUS not called (D11)" if reuse else ""))
    gates = []
    sim = load_simulator_config()
    gpm = rain_mod.load_gpm(SITE)  # LF SHA256 of both GPM files checked against config/simulator_v1.yaml (m12_10 hashes)
    with open(CAL14, encoding="utf-8") as f:
        cal = json.load(f)["sites"][SITE]
    wins = cal_windows()
    assert sorted(wins["seed"]) == cal["seeds"] and sorted(wins["year"].unique()) == cal["years"]
    years = [2017] if dev else YEARS

    # ---- bucket (G2: reproduces m12_14 T* of branch C and of m = 1)
    m_c = (sim["sites"][SITE]["m_drain"], sim["sites"][SITE]["m_deep"])
    assert m_c == (cal["m_drain"], cal["m_deep"])
    tb, bdaily = {}, {}
    for br, m in (("C", m_c), ("P", (1.0, 1.0))):
        tb[br], bdaily[br] = bucket(wins, gpm, m, sim)
    g2 = {"C": {d: [tb["C"][d]["T_star"], cal["T_star_sim_final"][d]] for d in LAYERS},
          "C_rho": {d: [tb["C"][d]["rho_max"], cal["rho_sim_final"][d]] for d in LAYERS},
          "P_m1": {d: [tb["P"][d]["T_star"], cal["T_star_sim_m1"][d]] for d in LAYERS}}
    ok2 = (all(t_index(a) == t_index(b) for a, b in g2["C"].values())
           and all(t_index(a) == t_index(b) for a, b in g2["P_m1"].values())
           and all(abs(a - b) <= 1e-12 for a, b in g2["C_rho"].values()))
    gates.append({"gate_id": "G2_BUCKET_REPRODUCES_M12_14", "status": "PASS" if ok2 else "FAIL",
                  "observed": {**g2, "rule": "same T grid point (T*_C, T*_m1) and |rho*_C diff| <= 1e-12",
                               "n_windows": len(wins)}})
    log(f"G2 {'PASS' if ok2 else 'FAIL'}: {jdump(g2)}")

    # ---- HYDRUS
    vg, ros_raw = vg_params()
    cfgs = configs(dev)
    hyd, g1_rows, g3_rows, rec_rows, daily_main, part = {}, [], [], [], {}, {}
    for c in cfgs:
        name = cfg_name(c)
        by_year = {}
        for y in years:
            ws = os.path.join(ws_root, f"{name}_{y}")
            rain = season_rain(gpm, y)
            rc = saved_rc[(name, y)] if reuse else run_hydrus(exe, ws, vg[c["soil"]], c, rain)
            status, obs, st = run_status(ws, rc)
            ok_run = status == "OK"
            bal = read_balance(ws) if ok_run else []
            prec = read_atm_prec(ws) * 10.0
            g3_rows.append({"config": name, "year": y, "n_days": len(rain),
                            "max_abs_diff_mm": float(np.max(np.abs(prec - rain.to_numpy()))),
                            "sum_input_mm": float(prec.sum()), "sum_gpm_mm": float(rain.sum())})
            start = pd.Timestamp(y, *SPIN_START)
            if ok_run:
                d, counts = hydrus_daily(obs, start)
                by_year[y] = d
                full_days = bool((counts == round(1 / OBS_DT_DAY)).all()) and len(counts) == len(rain)
            else:
                full_days = False
            g1_rows.append({"config": name, "year": y, "returncode": rc, "ok_run": ok_run, **st,
                            "n_balance_prints": len(bal),
                            "max_abs_watbalr_pct": float(np.max(np.abs(bal))) if bal else np.nan,
                            "final_watbalr_pct": bal[-1] if bal else np.nan, "hourly_obs_complete": full_days})
            if ok_run:
                season = d.loc[pd.Timestamp(y, 5, 1):pd.Timestamp(y, *SEASON_END)]
                rec_rows += recession("HYDRUS", name, -1, season, gpm)
        log(f"HYDRUS {name}: {len(by_year)}/{len(years)} seasons run"
            + "".join(f"; {r['year']} {r['status']} at t {r['t_last_obs_day']:g}" for r in g1_rows
                      if r["config"] == name and not r["ok_run"]))
        hyd[name] = hydrus_tstar(by_year, wins, gpm) if len(by_year) == len(years) else None  # else NOT_CONVERGED
        if 0 < len(by_year) < len(years):
            part[name] = by_year  # converged seasons of a NOT_CONVERGED config (descriptive, D11)
        if (c["soil"], c["ks_scale"], c["et_mm_day"]) == ("ROSETTA3", 1.0, 0.0):
            daily_main = by_year
    g1 = pd.DataFrame(g1_rows)
    g1_cfg = {}
    for name, g in g1.groupby("config", sort=False):
        conv = bool(g["ok_run"].all())
        g1_cfg[name] = {"converged": conv, "n_seasons_ok": int(g["ok_run"].sum()), "n_seasons": len(g),
                        "max_abs_watbalr_pct": float(g["max_abs_watbalr_pct"].max()) if conv else None,
                        "status": ("PASS" if (g["max_abs_watbalr_pct"] < G1_BAL_PCT).all()
                                   and g["hourly_obs_complete"].all() else "FAIL") if conv else "NOT_CONVERGED"}
    not_conv = [k for k, v in g1_cfg.items() if v["status"] == "NOT_CONVERGED"]
    bad_conv = [k for k, v in g1_cfg.items() if v["status"] == "FAIL"]
    ok1 = not not_conv and not bad_conv
    conv_names = [k for k, v in g1_cfg.items() if v["converged"]]
    gates.append({"gate_id": "G1_HYDRUS_RUNS_BALANCE", "status": "PASS" if ok1 else "FAIL",
                  "observed": {"n_runs": len(g1), "all_ok": bool(g1["ok_run"].all()),
                               "max_abs_watbalr_pct_converged":
                                   float(g1.loc[g1["config"].isin(conv_names), "max_abs_watbalr_pct"].max()),
                               "limit_pct": G1_BAL_PCT, "not_converged_configs": not_conv,
                               "converged_configs_failing_balance_or_obs": bad_conv,
                               "rule": "per config: every season OK (no Error.msg, rc 0, no '****'), |WatBalR| < 1 %, "
                                       "24 hourly obs per day; NOT_CONVERGED reported as a result (D10)",
                               "per_config": g1_cfg, "per_run": g1.to_dict("records")}})
    log(f"G1 {'PASS' if ok1 else 'FAIL'}: runs {len(g1)}, per config "
        f"{jdump({k: [v['status'], v['max_abs_watbalr_pct']] for k, v in g1_cfg.items()})}")
    main_name = cfg_name({"soil": "ROSETTA3", "ks_scale": 1.0, "et_mm_day": 0.0})
    expected = {cfg_name({"soil": "CARSEL_PARRISH_CL", "ks_scale": 0.1, "et_mm_day": 0.0}),
                cfg_name({"soil": "CARSEL_PARRISH_CL", "ks_scale": 1.0, "et_mm_day": 0.0}),
                cfg_name({"soil": "ROSETTA3", "ks_scale": 0.1, "et_mm_day": 0.0})}  # D11 (run 2)
    if reuse:
        same = ({k: v["status"] for k, v in g1_cfg.items()} == {k: v["status"] for k, v in saved["per_config"].items()}
                and g1["max_abs_watbalr_pct"].fillna(-1).tolist()
                == [-1 if r["max_abs_watbalr_pct"] is None or r["max_abs_watbalr_pct"] != r["max_abs_watbalr_pct"]
                    else r["max_abs_watbalr_pct"] for r in saved["per_run"]])
        assert same, "re-read G1 differs from the run 2 record"
        log("G1 re-read from the run 2 folders equals m14_1_g1_stop.json")
    if bad_conv or main_name in not_conv or set(not_conv) - expected:
        write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
        write_text(os.path.join(OUT, P + "g1_stop.json"), jdump(gates[-1], indent=2) + "\n")
        raise SystemExit("G1: stop condition of D10/D11 met; report to Quynh, no further fixes")
    g3 = pd.DataFrame(g3_rows)
    ok3 = bool((g3["max_abs_diff_mm"] <= G3_TOL_MM).all())
    gates.append({"gate_id": "G3_RAIN_INPUT", "status": "PASS" if ok3 else "FAIL",
                  "observed": {"max_abs_diff_mm": float(g3["max_abs_diff_mm"].max()), "tol_mm": G3_TOL_MM,
                               "rule": "ATMOSPH.IN Prec (cm/day) x 10 vs GPM daily with the R_MIN rule (D6)",
                               "per_run": g3.to_dict("records")}})
    log(f"G3 {'PASS' if ok3 else 'FAIL'}: max |Prec - GPM| {g3['max_abs_diff_mm'].max():.2e} mm")

    # ---- bucket recession (CAL windows)
    for br in ("P", "C"):
        for s, dfb in bdaily[br].items():
            rec_rows += recession(f"BUCKET_{br}", "C_SOIL_m1" if br == "P" else "C_SOIL_m_site", s, dfb, gpm)
    rec = pd.DataFrame(rec_rows, columns=["source", "config", "node_seed", "storm_date", "rain_mm", "depth_cm",
                                          "tau_days", "status", "peak_day_after_storm"])
    log(f"recession: {rec['storm_date'].nunique()} storms meet the plan rule (D12 if 0)")

    # ---- T* table and verdict
    trows, summary = [], {}
    era = {d: cal["T_star_era_window"][d] for d in LAYERS}
    src_res = {f"HYDRUS:{k}": v for k, v in hyd.items() if v} | {"BUCKET:P_m1": tb["P"], "BUCKET:C": tb["C"]}
    summary.update({f"HYDRUS:{k}": "NOT_CONVERGED" for k, v in hyd.items() if not v})
    for key, res in src_res.items():
        summary[key] = {}
        for d in LAYERS:
            r = res[d]
            summary[key][d] = {"T_star": r["T_star"], "rho_max": r["rho_max"], "n_nodes_used": r["n_nodes_used"],
                               "n_nodes_dropped": r["n_nodes_dropped"], "node_T_p10_p50_p90": node_tstar_spread(r)}
            k = int(np.nanargmax(r["rho"]))
            trows += [{"source": key, "depth_cm": int(d), "T": float(T), "rho_median": float(x), "is_T_star": j == k,
                       "provenance": PROV_MODEL, "rain_source": rain_mod.RS_GPM}
                      for j, (T, x) in enumerate(zip(T_GRID, r["rho"]))]
    summary["ERA5_LAND_window_m12_14"] = {d: {"T_star": era[d], "rho_max": cal["rho_era_window"][d]} for d in LAYERS}
    verdict = None
    if not dev:
        per = {cfg_name(c): verdict_of(hyd[cfg_name(c)], tb) for c in cfgs if c["et_mm_day"] == 0.0}
        mv = per[main_name]["verdict"]
        n_same = sum(1 for x in per.values() if x["verdict"] == mv)  # NOT_CONVERGED never equals mv (D10)
        conv7 = [k for k, x in per.items() if x["verdict"] != "NOT_CONVERGED"]
        partial = {k: partial_tstar(by_year, wins, gpm, tb) for k, by_year in part.items()}
        for k, x in partial.items():
            trows += [{"source": f"HYDRUS_PARTIAL:{k}", "depth_cm": int(d), "T": float(T), "rho_median": float(v),
                       "is_T_star": j == int(np.nanargmax(x["rho"][d])), "provenance": PROV_MODEL,
                       "rain_source": rain_mod.RS_GPM} for d in LAYERS for j, (T, v) in enumerate(zip(T_GRID, x["rho"][d]))]
            del x["rho"]
        et_name = cfg_name({"soil": "ROSETTA3", "ks_scale": 1.0, "et_mm_day": 3.0})
        ve = verdict_of(hyd[et_name], tb)
        verdict = {"question": "Q14_1", "depth_cm": 60, "role": "verdict", "main_config": main_name,
                   "verdict": mv, "robust": n_same >= ROBUST_MIN, "n_configs_same": n_same, "n_configs": len(per),
                   "label": mv if n_same >= ROBUST_MIN else f"{mv} (SENSITIVE)",
                   "sensitive_reason": (f"{len(not_conv)}/{len(per)} configs not converged (D11)"
                                        if n_same < ROBUST_MIN and not_conv else None),
                   "changed_in": [k for k, x in per.items() if x["verdict"] != mv], "per_config": per,
                   "T_star_C_60": tb["C"]["60"]["T_star"], "T_star_P_m1_60": tb["P"]["60"]["T_star"],
                   "T_star_ERA5_window_60": era["60"],
                   "et_3mm_sensitivity_descriptive": {"config": et_name, **ve},
                   "bucket_et_descriptive": {"note": "D13, post hoc: the bucket has surface ET; HYDRUS main config ET = 0",
                                             "C": bucket_et(wins, gpm, m_c, sim),
                                             "P_m1": bucket_et(wins, gpm, (1.0, 1.0), sim)},
                   "not_converged": not_conv,
                   "descriptive_converged_7of7": {"configs": conv7,
                                                  "n_same_as_main": sum(per[k]["verdict"] == mv for k in conv7)},
                   "descriptive_partial_seasons": partial,
                   "rule": "plan section 4: d = |ln T*_HYDRUS - ln T*_bucket|; robust if the same class in >= 4 of 6; "
                           "NOT_CONVERGED (fewer than 7/7 seasons) counts as a different class (D10, D11)",
                   "descriptive_only": "20 cm, recession constant, peak lag", "tstar": summary,
                   "recession": recession_summary(rec)}
        write_text(os.path.join(OUT, P + "verdict.json"), jdump(verdict, indent=2) + "\n")
        log(f"Q14_1: {verdict['label']}; per config {jdump({k: [x['verdict'], x['T_star_hydrus_60']] for k, x in per.items()})}; "
            f"T* C {tb['C']['60']['T_star']:.3g}, P(m=1) {tb['P']['60']['T_star']:.3g}; ET 3 mm/d: {ve['verdict']}")
        r1 = run1_rosetta(wins, gpm, tb)
        write_text(os.path.join(OUT, P + "run1_failed_summary.json"), jdump(r1, indent=2) + "\n")
        log(f"run 1 (failed, D10) Rosetta T* 20/60 and verdict: "
            f"{jdump({k: [v['T_star']['20'], v['T_star']['60'], v['verdict']] for k, v in r1['rosetta'].items()})}")
    log(f"T* summary: {jdump({k: {d: v[d]['T_star'] for d in LAYERS} if isinstance(v, dict) else v for k, v in summary.items()})}")

    # ---- outputs
    pd.DataFrame([{"soil": s, "ks_scale": k, "config": f"{s}_Ks{k:g}", **{kk: vv for kk, vv in vg[s].items()},
                   "Ks_scaled_cm_day": vg[s]["Ks"] * k, "l": L_PORE,
                   "source": "Rosetta 3, SSC+BD (rosetta-soil, log10 estimates)" if s == "ROSETTA3"
                   else "Carsel & Parrish (1988) clay loam", "units": "theta v/v; Alfa 1/cm; Ks cm/day",
                   "provenance": PROV_RS} for s in SOILS for k in KS_SCALES]).to_csv(
        os.path.join(OUT, P + "vg_params.csv"), index=False, lineterminator="\n")
    write_csv(pd.DataFrame(trows), "tstar.csv")
    write_csv(rec.assign(provenance=PROV_MODEL, rain_source=rain_mod.RS_GPM), "recession.csv")
    if not dev:
        figure(daily_main[min(years)], bdaily, wins, gpm, min(years))
    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m14_1", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates, "verdict": verdict and
                      {k: verdict[k] for k in ("verdict", "robust", "label", "n_configs_same", "changed_in")}},
                     indent=2) + "\n")
    import phydrus
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scipy", "phydrus", "rosetta-soil",
                                                            "matplotlib")},
           "hydrus": {"executable": exe, "sha256": sha256(exe), "computational_module_version": hydrus_version(exe),
                      "gui_installer": "Hydrus1D_4.17.0150.exe (PC-Progress)" if os.name == "nt" else "gfortran build"},
           "phydrus_version": phydrus.__version__, "git_head": git("rev-parse", "HEAD"),
           "runtime_s": round(time.time() - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "site": SITE, "years": years, "configs": [cfg_name(c) for c in cfgs],
           "column_cm": COLUMN_CM, "dx_cm": DX_CM, "obs_cm": OBS_CM, "h_bottom_initial_cm": H_BOTTOM_CM,
           "spin_start": SPIN_START, "season_end": SEASON_END, "top_bc": "3 atmospheric with surface runoff",
           "bot_bc": "4 free drainage", "hCritA_cm": HCRITA_CM, "hCritS_cm": HCRITS_CM, "solver_setting_A": SOLVER,
           "runs": {"dev": 1, "official": "2, both stopped at G1 (run 1: results/m14_1/run1_failed/, D10; run 2 with "
                                          "D10, results read back from its folders with --reuse-ws, D11)",
                    "reuse_ws": reuse}, "l": L_PORE, "obs_print_day": OBS_DT_DAY,
           "rosetta": ros_raw, "carsel_parrish_clay_loam": CP_CLAY_LOAM, "et_mm_day": ET_MM_DAY,
           "era5_columns": {"used": "none for ET (no potential evaporation column; D4)",
                            "not_used": "evaporation_sum_mm (actual evaporation, mm/day, negative = upward)",
                            "T_star_target_from_m12_14": "soil_moisture_7_28cm_mean / soil_moisture_28_100cm_mean"},
           "bucket": {"windows": "m12_14 CAL YenBai_001 (32)", "split": "triangle", "C": m_c, "P": [1.0, 1.0]},
           "t_grid": T_GRID, "storm_mm": STORM_MM, "dry_mm": DRY_MM, "dry_days": DRY_DAYS,
           "provenance": [PROV_RS, PROV_MODEL]}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log(f"m14_1 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t0:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def t_index(T):
    return int(np.argmin(np.abs(np.log(T_GRID) - np.log(T))))


def hydrus_version(exe):
    with open(exe, "rb") as f:
        m = re.search(rb"version\s+(\d+\.\d+)", f.read())
    return m.group(1).decode() if m else "unknown"


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m14_1/m14_1_report.md first")
    dst = "artifacts/results/m14_1"
    os.makedirs(dst, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]  # hydrus_ws not mirrored
    for f in files:
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files)} files to {dst}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--exe", default=os.environ.get("HYDRUS_EXE", DEFAULT_EXE))
    ap.add_argument("--mirror", action="store_true")
    ap.add_argument("--reuse-ws", action="store_true", help="read run 2 work folders, do not call HYDRUS (D11)")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "dev":
        if not a.out:
            raise SystemExit("--stage dev needs --out outside results/")
        main("dev", a.exe, a.out)
    elif a.stage == "official":
        main("official", a.exe, reuse=a.reuse_ws)
    else:
        ap.error("--stage or --mirror")
