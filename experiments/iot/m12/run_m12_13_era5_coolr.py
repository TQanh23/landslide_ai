"""m12_13: soil constrained by soil properties (Saxton & Rawls 2006) and by the ERA5-Land memory time scale T*, cross-site
threshold transfer, and a descriptive check against three COOLR landslide days.

Plan: artifacts/decisions/m12_13_plan.md; deviations: artifacts/decisions/m12_13_deviations.md.
The simulator (m10.make_node_vn via m11.make_node_11, m7.sample_params, m7.hydrology), the rain windows and split
(m10.window_rain), the forecasters (m11.fit_all), the relative detectors and scoring (m8), W3 (m7) and A1 (m9.abs_score)
are imported unchanged from run_m12_7/8/9/10/11. The soil constraints are applied by wrapping m7.sample_params at run
time: the m12_11 draws are kept and the new draws come from rng(40000 + seed) (plan section 2).
Provenance: GPM IMERG rain, ERA5-Land soil moisture and rain, soil properties: HISTORICAL_REMOTE_SENSING (ERA5-Land is a
reanalysis, i.e. land-surface model output); COOLR inventory: HISTORICAL_EVENT; virtual nodes, events and alarms:
SIMULATED_SENSOR. Noise ranges come from the TRAIN half of Pukrongta (THIRD_PARTY_SENSOR) as in m12_7; nothing is
evaluated on the Pukrongta TEST half.

Run from the repo root:
    python experiments/iot/m12/run_m12_13_era5_coolr.py --stage dev --out <scratch dir>   # dev seeds 9200+i, 2017-2018
    python experiments/iot/m12/run_m12_13_era5_coolr.py --stage official                  # official run
    python experiments/iot/m12/run_m12_13_era5_coolr.py --mirror                          # after the report: G6, mirror
Writes results/m12_13/. Experimental prototype; no operational claim. Every lead time, detection rate and false alarm
is measured on simulated scenarios only.
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd
from pyproj import Geod
from scipy.signal import lfilter
from scipy.stats import spearmanr

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_11_local_training as m11  # noqa: E402  (windows, nodes, forecasters, compare; unchanged)

m10, m7, m8, m9 = m11.m10, m11.m7, m11.m8, m11.m9  # m12_10, m12_7, m12_8, m12_9, unchanged
tb = m7.tb
OUT = "results/m12_13"
P = "m12_13_"
PLAN = "artifacts/decisions/m12_13_plan.md"
DEV = "artifacts/decisions/m12_13_deviations.md"
BASE = "dea55c0"  # plan header
M11_DIR = "artifacts/results/m12_11"
PROV_SIM, PROV_RS, PROV_EVENT = m10.PROV_SIM, m10.PROV_RS, "HISTORICAL_EVENT"
RS_GPM, RS_MARKOV, RS_ERA = m10.RS_GPM, m10.RS_MARKOV, "HISTORICAL_REMOTE_SENSING:ERA5_Land_daily"
SITES = m10.SITES
DATA = "satelite_data/data"
ERA5 = {s: f"{DATA}/era5_land_csv/{s}_era5_land_data_crawl_2017-01-01_2023-12-31.csv" for s in SITES}
SOIL_FILES = {s: f"{DATA}/geotechnical_csv/{s}_soil_properties.csv" for s in ("YenBai_001", "SonLa_001")}
COOLR = f"{DATA}/landslide_inventory/landslide_events_vietnam_coolr.csv"
SHA16 = {ERA5["YenBai_001"]: "61ac8e26a278d2e2", ERA5["LaiChau_001"]: "5fb7944dec699d3a",
         ERA5["SonLa_001"]: "142ab1f1a7c44630", SOIL_FILES["YenBai_001"]: "ee2829fd7dd0620c",
         SOIL_FILES["SonLa_001"]: "b7757b19d47782dd", COOLR: "c561c6f16a00492b"}  # plan section 1 (LF, 16 hex)
ERA5_ROWS = 2556
DEPTHS = ("20", "40", "60")
# plan section 2
RATIO = (0.755, 0.810)  # theta_fc / theta_s, Saxton & Rawls (2006), OM in {1, 4} %
RATIO_TOL, OM = 0.005, (1.0, 4.0)
SOIL_SEED = 40000
T_GRID = np.geomspace(0.5, 60, 61)
M_GRID = np.geomspace(0.1, 10, 21)
M_ONE = 10  # M_GRID[10] = 1
SEASON = (5, 10)
SPIN_DAYS = 30
CAL_LIMIT_OBJ = float(np.log(1.5))
LAYERS = {"20": ("soil_moisture_7_28cm_mean", 0), "60": ("soil_moisture_28_100cm_mean", 2)}  # sensor depth: ERA5, column
BRANCHES = ["P", "C1", "C"]
# plan section 3
IDX = (24, 40)
NODE_SETS = {"CAL": [7100, 7120, 7140, 7160, 7180, 7200], "VAL": [7300, 7320, 7340, 7360, 7380, 7400],
             "TEST": [7500, 7520, 7540, 7560, 7580, 7600], "EVENT": [7700, 7720]}
DEV_SETS = {k: [9200] for k in NODE_SETS}
YEARS = {"CAL": list(range(2017, 2024)), "VAL": list(range(2019, 2024)), "TEST": list(range(2010, 2017)),
         "EVENT": list(range(2010, 2024))}
DEV_YEARS = {"CAL": [2017, 2018], "VAL": [2017, 2018], "TEST": [2017, 2018], "EVENT": [2017, 2018]}
TRAIN_G = {"TRAIN_G": [3000]}  # i = 0-23, 2017-2018, windows as m12_11
USED_SEEDS = (set(range(3000, 3048)) | set(range(5000, 7048)) | set(range(8024, 8248)) | set(range(8324, 8548))
              | set(range(9000, 9048)) | set(range(9100, 9148)))
# plan section 4
EVENTS = [
    {"event": "EV1", "site": "YenBai_001", "date": "2017-08-02", "n_25km": 718, "source": "Amatya et al. (2022), Planet"},
    {"event": "EV2", "site": "LaiChau_001", "date": "2018-06-23", "n_25km": 343, "source": "Amatya et al. (2022)"},
    {"event": "EV3", "site": "YenBai_001", "date": "2023-08-05", "n_25km": 957, "source": "Bao Tin Tuc (manual)"},
]
PLAN_EXCLUDED = {"EV1": [2017, 2023], "EV2": [2018], "EV3": [2017, 2023]}
EV_RADIUS_KM, EV_MIN_POINTS, CTRL_RADIUS_KM, CTRL_DAYS = 25.0, 50, 50.0, 7
EV_BEFORE, EV_AFTER = 56, 3  # window [E - 56 d, E + 3 d]
W_LO, W_HI = -2, 1  # scoring window [E - 2 d, E + 1 d]
SIM_HIGH = 0.8
# plan section 5-6
FA_MAX, FA_TIME_MAX = m8.FA_MAX, m8.FA_TIME_MAX
DETS = {"P": ["W1", "W2_G_HGB", "A1", "W3"], "C1": ["W1", "A1", "W3"], "C": ["W1", "W2_G_HGB", "A1", "W3"]}
TRANSFER_DETS = ["W1", "A1", "W3"]
N_BOOT13, BOOT13_SEED = 1000, 13
TRANSFER_DET_TOL, TRANSFER_FA_TOL, CI_WIDE = 0.15, 0.1, 0.3
K1_DET, K1_LEAD, K2_TOL = 0.9, 6.0, 0.15
TOL = 1e-9  # rounding guard for the 0.15 / 0.1 / 0.9 rules
PREEXISTING_UNTRACKED = m11.PREEXISTING_UNTRACKED
GEOD = Geod(ellps="WGS84")
LOG = []
CTX = {}
STATE = {"cal_done": False, "hydro_runs": {}, "max_theta_s": 0.0, "theta0_le_theta_s": True}
_SAMPLE_PARAMS = m7.sample_params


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


def sha_lf(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def git_clean(path):
    return bool(git("ls-files", path)) and subprocess.run(["git", "diff", "--quiet", BASE, "--", path]).returncode == 0


# ----------------------------------------------------------------------------- soil constraints (plan section 2)
def saxton_rawls(sand, clay, om):
    """Saxton & Rawls (2006) eqs. 1-3, 5 (sand, clay as fractions, OM in %): theta_1500, theta_33, theta_s (v/v)."""
    t1500t = (-0.024 * sand + 0.487 * clay + 0.006 * om + 0.005 * sand * om - 0.013 * clay * om + 0.068 * sand * clay
              + 0.031)
    t1500 = t1500t + (0.14 * t1500t - 0.02)
    t33t = (-0.251 * sand + 0.195 * clay + 0.011 * om + 0.006 * sand * om - 0.027 * clay * om + 0.452 * sand * clay
            + 0.299)
    t33 = t33t + (1.283 * t33t ** 2 - 0.374 * t33t - 0.015)
    ts33t = (0.278 * sand + 0.034 * clay + 0.022 * om - 0.018 * sand * om - 0.027 * clay * om - 0.584 * sand * clay
             + 0.078)
    ts33 = ts33t + (0.636 * ts33t - 0.107)
    return t1500, t33, t33 + ts33 - 0.097 * sand + 0.043


def soil_ratio_rows():
    rows = []
    for site, f in SOIL_FILES.items():
        d = pd.read_csv(f).iloc[0]
        for om in OM:
            t1500, t33, ts = saxton_rawls(d["sand_percent"] / 100, d["clay_percent"] / 100, om)
            rows.append({"site": site, "sand_percent": float(d["sand_percent"]), "clay_percent": float(d["clay_percent"]),
                         "om_percent": om, "theta_1500": t1500, "theta_33": t33, "theta_s": ts, "ratio_fc_s": t33 / ts})
    return rows


def constrain(p, seed, soil, m):
    """Plan section 2: with soil, theta_s,d = min(theta_fc,d / r_d, 98); with m = (m_drain, m_deep), k_d = u_kd x m_site,d;
    theta_crit recomputed. The six new draws come from rng(40000 + seed) in the order r20, r40, r60, u_k20, u_k40, u_k60
    and are always drawn. Both off: p unchanged."""
    if not soil and m is None:
        return p
    R = m7.SIM_RANGES
    rng = np.random.default_rng(SOIL_SEED + seed)
    r = [float(rng.uniform(*RATIO)) for _ in DEPTHS]
    uk = [float(rng.uniform(*R["k_drain"])), float(rng.uniform(*R["k_drain"])), float(rng.uniform(*R["k_deep"]))]
    for j, d in enumerate(DEPTHS):
        if soil:
            p[f"theta_s_{d}"] = min(p[f"fc_{d}"] / r[j], R["sat_max"])
            p[f"soil_r_{d}"] = r[j]
        if m is not None:
            p[f"u_k_{d}"] = uk[j]
            p[f"k_{d}"] = uk[j] * (m[1] if d == "60" else m[0])
        if not p[f"theta0_{d}"] <= p[f"theta_s_{d}"]:
            STATE["theta0_le_theta_s"] = False  # plan: record a deviation, never clip
            raise SystemExit(f"theta0_{d} > theta_s_{d} for seed {seed}: record a deviation")
    if m is not None:
        p["m_drain"], p["m_deep"] = float(m[0]), float(m[1])
    p["theta_crit"] = p["theta_s_60"] - p["def_delta"]
    STATE["max_theta_s"] = max(STATE["max_theta_s"], *(p[f"theta_s_{d}"] for d in DEPTHS))
    return p


def sample_params_13(i, rng, nr):
    """m7.sample_params (all m12_11 draws, same rng) followed by constrain() when a soil context is set."""
    p = _SAMPLE_PARAMS(i, rng, nr)
    return constrain(p, CTX["seed"], CTX["soil"], CTX["m"]) if CTX else p


@contextlib.contextmanager
def soil_ctx(seed, soil, m):
    CTX.update(seed=seed, soil=soil, m=m)
    try:
        yield
    finally:
        CTX.clear()


def branch_cfg(br, site, M):
    if br == "P":
        return False, None
    if br == "C1":
        return True, None
    return True, (M[site]["m_drain"], M[site]["m_deep"])


# ----------------------------------------------------------------------------- nodes (plan section 3)
def windows13(sets, years):
    """Plan section 3: inside a set, nodes sorted by seed; node k gets SITES[k mod 3] and years[(k // 3) mod |years|];
    start offset rng(10000 + seed) in 0-93 days after 1 May (m12_10 rule)."""
    rows = []
    for st, bases in sets.items():
        if st == "EVENT":
            continue
        specs = sorted((sb + i, i, sb) for sb in bases for i in range(*IDX))
        for k, (seed, i, sb) in enumerate(specs):
            site, year = SITES[k % 3], years[st][(k // 3) % len(years[st])]
            off = int(np.random.default_rng(m10.WINDOW_SEED + seed).integers(0, m10.MAX_OFFSET_DAYS + 1))
            start = pd.Timestamp(year=year, month=5, day=1) + pd.Timedelta(days=off)
            rows.append({"set": st, "seed": seed, "i": i, "seed_base": sb, "k": k, "site": site, "year": year,
                         "start_offset_days": off, "start_date": str(start.date()),
                         "end_date": str((start + pd.Timedelta(days=m10.N_DAYS - 1)).date())})
    return pd.DataFrame(rows)


def make_node13(br, i, sb, nr, win, gpm, M):
    """m11.make_node_11 (unchanged) under the soil context of the branch; renamed V13{branch}_{seed}."""
    assert STATE["cal_done"], "G4: no VAL/TEST/TRAIN node before CAL done"
    soil, m = branch_cfg(br, win["site"], M)
    with soil_ctx(sb + i, soil, m):
        nd = m11.make_node_11(i, sb, nr, win, gpm)
    name = f"V13{br}_{sb + i}"
    nd["params"]["node_id"] = name
    nd.update(node=name, branch=br, site=win["site"], year=int(win["year"]), set=win["set"],
              group=win["site"] if win["set"] != "TRAIN_G" else "TRAIN_G")
    STATE["hydro_runs"][br] = STATE["hydro_runs"].get(br, 0) + 1
    return nd


SUN = np.maximum(0.0, np.sin(2 * np.pi * ((((np.arange(m7.N_BINS) % 144) / 6.0 + m7.LOCAL_UTC_OFFSET_H) % 24) - 6) / 24))


def hydro13(i, sb, nr, rain, soil, m, tag):
    """Hydrology only (CAL, EVENT): m7.sample_params on rng(seed), constrain(), m7.hydrology on the window rain; equals
    the theta of the full node with the same seed and rain (checked in G2)."""
    seed = sb + i
    with soil_ctx(seed, soil, m):
        p = m7.sample_params(i, np.random.default_rng(seed), nr)
    theta, _, t_f, _ = m7.hydrology(p, rain, SUN)
    STATE["hydro_runs"][tag] = STATE["hydro_runs"].get(tag, 0) + 1
    return p, theta, t_f


def daily_mean(theta):
    """Daily mean theta over complete days (a failed node: days entirely before t_f)."""
    nd_ = len(theta) // 144
    return theta[:nd_ * 144].reshape(nd_, 144, 3).mean(axis=1)


# ----------------------------------------------------------------------------- T* (plan section 2)
def api_matrix(rain):
    """API_T(t) = P(t) + exp(-1/T) API_T(t - 1), API(-1) = 0, for every T in T_GRID; shape (61, len(rain))."""
    return np.vstack([lfilter([1.0], [1.0, -np.exp(-1.0 / T)], rain) for T in T_GRID])


def rho_curve(A, y):
    """Spearman rho of each API row against y."""
    return np.array([spearmanr(a, y)[0] for a in A])


def load_era5():
    data, obs = {}, {}
    for s, f in ERA5.items():
        df = pd.read_csv(f, parse_dates=["date"])
        nan_dates = [str(d.date()) for d in df.loc[df.drop(columns=["location_id"]).isna().any(axis=1), "date"]]
        obs[s] = {"rows": len(df), "nan_dates": nan_dates, "lat": float(df["lat"].iloc[0]), "lon": float(df["lon"].iloc[0])}
        data[s] = df[df["date"] != pd.Timestamp("2023-12-31")].set_index("date")
    ok = all(o["rows"] == ERA5_ROWS and o["nan_dates"] == ["2023-12-31"] for o in obs.values())
    return data, obs, ok


def era_tstar(era, gpm):
    """T*_ERA per site and layer with ERA5 rain (the target) and with GPM rain (sensitivity, not used to choose m)."""
    out, rows = {}, []
    for s in SITES:
        df = era[s]
        mon = df.index.month
        season = (mon >= SEASON[0]) & (mon <= SEASON[1])
        g = gpm[s]["rainfall_mm"].reindex(df.index)
        assert not g.isna().any()
        for src, rain, rs in (("ERA5", df["precipitation_sum_mm"].to_numpy(), RS_ERA), ("ERA5_sm_GPM_rain", g.to_numpy(), RS_GPM)):
            A = api_matrix(rain)[:, season]
            for d, (col, _) in LAYERS.items():
                rho = rho_curve(A, df[col].to_numpy()[season])
                k = int(np.argmax(rho))
                out[(src, s, d)] = {"T_star": float(T_GRID[k]), "rho_max": float(rho[k]), "rho": rho}
                rows += [{"source": src, "site": s, "depth_cm": int(d), "step": "-", "m_drain": np.nan, "m_deep": np.nan,
                          "T": float(T), "rho": float(r), "is_T_star": j == k, "provenance": PROV_RS, "rain_source": rs}
                         for j, (T, r) in enumerate(zip(T_GRID, rho))]
    return out, rows


def cal_specs(wins, gpm):
    """CAL nodes of one stage: 10-min rain (m10.window_rain), daily GPM rain from 30 days before the window, the API
    matrix of that daily rain, and the window day dates."""
    specs = []
    for w in wins.to_dict("records"):
        assert w["year"] >= 2017  # G4: CAL reads 2017-2023 only
        rain, _ = m10.window_rain(w, gpm, "triangle")
        start = pd.Timestamp(w["start_date"])
        day = gpm[w["site"]]["rainfall_mm"].loc[start - pd.Timedelta(days=SPIN_DAYS):start + pd.Timedelta(days=m10.N_DAYS - 1)]
        assert len(day) == SPIN_DAYS + m10.N_DAYS and not day.isna().any()
        specs.append({**w, "rain": rain, "api": api_matrix(day.to_numpy())[:, SPIN_DAYS:],
                      "dates": pd.date_range(start, periods=m10.N_DAYS, freq="D")})
    return specs


def sim_tstar(specs, nr, m):
    """T*_sim at 20 and 60 cm with C-SOIL and m = (m_drain, m_deep): rho on the pooled daily (API, theta) of the CAL nodes
    of one site; a failed node contributes its days before t_f."""
    A, Y = [], {d: [] for d in LAYERS}
    for sp in specs:
        _, theta, _ = hydro13(sp["i"], sp["seed_base"], nr, sp["rain"], True, m, "CAL")
        dm = daily_mean(theta)
        n = len(dm)
        mon = sp["dates"][:n].month
        ok = (mon >= SEASON[0]) & (mon <= SEASON[1])
        A.append(sp["api"][:, :n][:, ok])
        for d, (_, j) in LAYERS.items():
            Y[d].append(dm[ok, j])
    A = np.hstack(A)
    out = {}
    for d in LAYERS:
        rho = rho_curve(A, np.concatenate(Y[d]))
        k = int(np.argmax(rho))
        out[d] = {"T_star": float(T_GRID[k]), "rho_max": float(rho[k]), "rho": rho, "n_days": int(A.shape[1])}
    return out


def choose_m(t_sim, t_era):
    """argmin |ln T*_sim - ln T*_ERA| over M_GRID; ties: m closer to 1 (|ln m|), then the smaller m (D-list)."""
    obj = [abs(np.log(t) - np.log(t_era)) for t in t_sim]
    k = min(range(len(M_GRID)), key=lambda j: (round(obj[j], 12), round(abs(np.log(M_GRID[j])), 12), M_GRID[j]))
    return k, obj


def calibrate(site, specs, nr, tera):
    """Plan section 2: (1) m_drain with m_deep = 1; (2) m_deep with that m_drain; (3) m_drain again; no more."""
    cache, rows = {}, []

    def ts(a, b, step):
        if (a, b) not in cache:
            cache[(a, b)] = sim_tstar(specs, nr, (M_GRID[a], M_GRID[b]))
        r = cache[(a, b)]
        for d in LAYERS:
            k = int(np.argmax(r[d]["rho"]))
            rows.extend({"source": "SIM", "site": site, "depth_cm": int(d), "step": step, "m_drain": float(M_GRID[a]),
                         "m_deep": float(M_GRID[b]), "T": float(T), "rho": float(x), "is_T_star": j == k,
                         "provenance": PROV_SIM, "rain_source": RS_GPM}
                        for j, (T, x) in enumerate(zip(T_GRID, r[d]["rho"])))
        return r

    t1 = [ts(a, M_ONE, "1")["20"]["T_star"] for a in range(len(M_GRID))]
    a1, o1 = choose_m(t1, tera["20"])
    t2 = [ts(a1, b, "2")["60"]["T_star"] for b in range(len(M_GRID))]
    b2, o2 = choose_m(t2, tera["60"])
    t3 = [ts(a, b2, "3")["20"]["T_star"] for a in range(len(M_GRID))]
    a3, o3 = choose_m(t3, tera["20"])
    steps = {"1_m_drain_with_m_deep_1": {"T_star_sim": t1, "objective": o1, "chosen": float(M_GRID[a1])},
             "2_m_deep": {"T_star_sim": t2, "objective": o2, "chosen": float(M_GRID[b2])},
             "3_m_drain": {"T_star_sim": t3, "objective": o3, "chosen": float(M_GRID[a3])}}
    fin = ts(a3, b2, "final")
    res = {"m_drain": float(M_GRID[a3]), "m_deep": float(M_GRID[b2]), "T_star_era": tera,
           "T_star_sim_final": {d: fin[d]["T_star"] for d in LAYERS}, "rho_sim_final": {d: fin[d]["rho_max"] for d in LAYERS},
           "T_star_sim_m1": {d: ts(M_ONE, M_ONE, "m1")[d]["T_star"] for d in LAYERS},
           "objective_final": {d: abs(np.log(fin[d]["T_star"]) - np.log(tera[d])) for d in LAYERS},
           "n_days_pooled": fin["20"]["n_days"], "steps": steps}
    flags = []
    for name, idx, d in (("m_drain", a3, "20"), ("m_deep", b2, "60")):
        edge = idx in (0, len(M_GRID) - 1)
        far = res["objective_final"][d] > CAL_LIMIT_OBJ
        if edge or far:
            flags.append(f"{name}:" + ",".join(x for x, c in (("grid_edge", edge), ("objective_gt_ln1.5", far)) if c))
    res["CAL_LIMIT"] = flags
    return res, rows


# ----------------------------------------------------------------------------- COOLR (plan section 4)
def gpm_points():
    out = {}
    for s in SITES:
        g = pd.read_csv(m10.gpm_path(s), nrows=1)
        out[s] = (float(g["lat"].iloc[0]), float(g["lon"].iloc[0]))
    return out


def coolr_check(pts, years):
    """Recount the event table (>= 50 COOLR points within 25 km of the GPM point on one day; WGS84 geodesic) and the
    control-year exclusions (a COOLR point within 50 km and +-7 days of the same calendar day)."""
    co = pd.read_csv(COOLR)
    co["event_date"] = pd.to_datetime(co["event_date"])
    found, dist = [], {}
    for s, (la, lo) in pts.items():
        _, _, d = GEOD.inv(np.full(len(co), lo), np.full(len(co), la), co["event_lon"].to_numpy(), co["event_lat"].to_numpy())
        dist[s] = d / 1000
        c = co.loc[dist[s] <= EV_RADIUS_KM, "event_date"].value_counts()
        found += [{"site": s, "date": str(k.date()), "n_25km": int(v)} for k, v in c.items() if v >= EV_MIN_POINTS]
    found = sorted(found, key=lambda r: r["date"])
    table_ok = found == [{k: e[k] for k in ("site", "date", "n_25km")} for e in sorted(EVENTS, key=lambda e: e["date"])]
    excl = {}
    for e in EVENTS:
        near = co.loc[dist[e["site"]] <= CTRL_RADIUS_KM, "event_date"]
        E = pd.Timestamp(e["date"])
        excl[e["event"]] = [y for y in years if (abs(near - E.replace(year=y)) <= pd.Timedelta(days=CTRL_DAYS)).any()]
    excl_ok = all(excl[k] == [y for y in PLAN_EXCLUDED[k] if y in years] for k in excl)
    years_by = co["event_date"].dt.year.value_counts().sort_index()
    return {"events_found": found, "table_equal_plan": bool(table_ok), "excluded_years": excl,
            "excluded_equal_plan": bool(excl_ok), "coolr_rows_by_year": {int(k): int(v) for k, v in years_by.items()}}


def rank(x, ctrl):
    """Share of control years with a strictly smaller value plus half the share of ties."""
    c = np.asarray(ctrl, dtype=float)
    return float((c < x).mean() + 0.5 * (c == x).mean()) if len(c) else np.nan


def event_analysis(bases, years, nr, gpm, M, excl):
    """Plan section 4: every event x year x seed, hydrology only, branches P and C; D(year) and three rain controls."""
    seeds = sorted((sb + i, i, sb) for sb in bases for i in range(*IDX))
    rows = []
    w0, w1 = (EV_BEFORE + W_LO) * 144, (EV_BEFORE + W_HI + 1) * 144
    for e in EVENTS:
        E = pd.Timestamp(e["date"])
        if E.year not in years:
            continue  # dev: EV3 (2023) is outside the dev years
        s = e["site"]
        day = gpm[s]["rainfall_mm"].fillna(0.0)  # Dec-31 NaN rows of the GPM files count as 0 mm (D-list)
        api = pd.Series(lfilter([1.0], [1.0, -np.exp(-1.0 / M[s]["T_star_era"]["60"])], day.to_numpy()), index=day.index)
        for y in years:
            Ey = E.replace(year=y)
            start = Ey - pd.Timedelta(days=EV_BEFORE)
            role = "event" if y == E.year else ("excluded" if y in excl[e["event"]] else "control")
            rain_ctl = {"rain_3d_mm": float(day.loc[Ey - pd.Timedelta(days=2):Ey].sum()),
                        "rain_30d_mm": float(day.loc[Ey - pd.Timedelta(days=29):Ey].sum()), "api_T_era_60": float(api.loc[Ey])}
            cnt = {br: {"n_failed_before_W": 0, "n_failed_in_W": 0, "n_flag": 0} for br in ("P", "C")}
            for seed, i, sb in seeds:
                win = {"site": s, "year": y, "seed": seed, "start_date": str(start.date()), "set": "EVENT"}
                rain, _ = m10.window_rain(win, gpm, "triangle")
                for br in ("P", "C"):
                    soil, m = branch_cfg(br, s, M)
                    p, theta, t_f = hydro13(i, sb, nr, rain, soil, m, f"EVENT_{br}")
                    c = cnt[br]
                    if t_f is not None and t_f < w0:  # failed before W: counted apart, not in D
                        c["n_failed_before_W"] += 1
                        continue
                    fail_w = t_f is not None and w0 <= t_f < w1
                    c["n_failed_in_W"] += fail_w
                    c["n_flag"] += bool(fail_w or (theta[w0:w1, 2] >= p["theta_crit"]).any())
            for br, c in cnt.items():
                n_eval = len(seeds) - c["n_failed_before_W"]
                rows.append({"event": e["event"], "site": s, "event_date": e["date"], "branch": br, "year": y, "role": role,
                             "n_nodes": len(seeds), **c, "D": c["n_flag"] / n_eval if n_eval else np.nan, **rain_ctl})
    return pd.DataFrame(rows)


def event_ranks(er):
    out, rules = [], {}
    for (ev, br), g in er.groupby(["event", "branch"], sort=False):
        x = g[g["role"] == "event"].iloc[0]
        c = g[g["role"] == "control"]
        r = {q: rank(x[q], c[q]) for q in ("D", "rain_3d_mm", "rain_30d_mm", "api_T_era_60")}
        sim_high = r["D"] >= SIM_HIGH - TOL
        adds = all(r["D"] > r[q] for q in ("rain_3d_mm", "rain_30d_mm", "api_T_era_60"))
        rules[(ev, br)] = {"ranks": r, "SIM_HIGH": bool(sim_high), "adds_over_rain": bool(adds), "n_control": len(c),
                           "D_event": float(x["D"])}
        out += [{"event": ev, "site": x["site"], "event_date": x["event_date"], "branch": br, "quantity": q, "rank": v,
                 "n_control_years": len(c), "event_value": float(x[q]), "SIM_HIGH": bool(sim_high) if q == "D" else None,
                 "adds_over_rain": bool(adds) if q == "D" else None} for q, v in r.items()]
    q13c = {}
    for br in ("P", "C"):
        per = {ev: v for (ev, b), v in rules.items() if b == br}
        n = len(per)
        hi = sum(v["SIM_HIGH"] for v in per.values())
        ad = sum(v["adds_over_rain"] for v in per.values())
        q13c[br] = {"role": "verdict" if br == "C" else "descriptive", "events": per, "n_events": n,
                    "n_SIM_HIGH": hi, "n_adds_over_rain": ad,
                    "verdict": "CONSISTENT" if n and hi >= 2 / 3 * n - TOL else "NOT_CONSISTENT",
                    "verdict_rain": "ADDS_OVER_RAIN" if n and ad >= 2 / 3 * n - TOL else "RAIN_EXPLAINS"}
    return pd.DataFrame(out), q13c


# ----------------------------------------------------------------------------- warnings (plan section 5)
def scores13(nd, model):
    """W1, W2[G, HGB], W3 from m8.rel_scores (unchanged), A1 = m9.abs_score (R0-masked X60)."""
    s, _ = m8.rel_scores(nd, model)
    return {"W1": s["W1"], "W2_G_HGB": s["W2"], "W3": s["W3"], "A1": m9.abs_score(nd)}


def run_det(nodes, sc, ev, det, thr):
    if det == "W3":
        rows = m7.run_detector(nodes, sc, "W3", thr)
        return rows, rows, m7.aggregate(rows)
    er, nrows = m8.run_rel(nodes, sc, ev, det, thr)
    return er, nrows, m8.aggregate_rel(er, nrows)


def select(val, sc, ev, det, meta):
    """m8 plan section 5 (m8.pick unchanged): W1, W2 on RHO_GRID, A1 on 0-100 (m12_9), danger-state target with
    FA <= 0.5/30 d and FA time <= 5 %; W3 on TAU_GRID, m12_7 failure target, FA <= 0.5/30 d."""
    grid = {"W3": m8.TAU_GRID, "A1": m9.ABS_GRID}.get(det, m8.RHO_GRID)
    cand = [(float(t), run_det(val, sc, ev, det, t)[2]) for t in grid]
    if det == "W3":
        best, nf = m8.pick(cand, lambda ag: ag["fa_per_30d"] <= FA_MAX)
    else:
        best, nf = m8.pick(cand, lambda ag: ag["fa_per_30d"] <= FA_MAX and ag["fa_time_frac"] <= FA_TIME_MAX)
    target = "failure_m12_7" if det == "W3" else "danger_state"
    sweep = [{**meta, "detector": det, "threshold": t, "target": target, **ag} for t, ag in cand]
    return {"threshold": best[0], "no_feasible": nf, "target": target, "val": best[1]}, sweep


def boot_detection(det, rows, nodes):
    """95 % percentile interval of the detection rate, resampling nodes (1000 x, rng(13)) (plan section 5)."""
    if det == "W3":
        num = np.array([float(r["failed"] and r["detected"] is True) for r in rows])
        den = np.array([float(r["failed"]) for r in rows])
    else:
        by = {nd["node"]: [0.0, 0.0] for nd in nodes}
        for r in rows:
            if not r["excluded"]:
                by[r["node_id"]][1] += 1
                by[r["node_id"]][0] += r["detected"]
        num, den = np.array([v[0] for v in by.values()]), np.array([v[1] for v in by.values()])
    if not den.sum():
        return [np.nan, np.nan]
    idx = np.random.default_rng(BOOT13_SEED).integers(0, len(num), (N_BOOT13, len(num)))
    with np.errstate(invalid="ignore", divide="ignore"):
        r = num[idx].sum(axis=1) / den[idx].sum(axis=1)
    r = r[np.isfinite(r)]
    return [float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))]


def compare_sites(ev_by, agg, a, b, groups):
    """Plan section 5, Q2' by site: m11.compare per group; EARLIER only if every group with >= 5 pairs passes and there
    are >= 2 such groups; fewer than 2: NOT_EVALUABLE."""
    per = {}
    for g in groups:
        d = m8.paired(ev_by[(g, a)], ev_by[(g, b)])
        x, y = agg[(g, a)], agg[(g, b)]
        row = {"n_paired": len(d), "median_diff_h": float(np.median(d)) if len(d) else None, "ci95_h": m8.bootstrap_ci(d)}
        if len(d) < m8.MIN_PAIRED:
            per[g] = {**row, "evaluable": False}
            continue
        lead_ok = row["median_diff_h"] >= m8.LEAD_MIN
        det_ok = x["detection_rate"] >= y["detection_rate"]
        fa_ok = x["fa_per_30d"] <= y["fa_per_30d"] + m8.FA_TOL and x["fa_time_frac"] <= y["fa_time_frac"] + m8.FA_TIME_TOL
        per[g] = {**row, "evaluable": True, "lead_ok": bool(lead_ok), "detection_ok": bool(det_ok),
                  "fa_ok": bool(fa_ok), "all_ok": bool(lead_ok and det_ok and fa_ok)}
    ok = [v for v in per.values() if v["evaluable"]]
    if len(ok) < 2:
        v = "NOT_EVALUABLE"
    else:
        v = "EARLIER" if all(x["all_ok"] for x in ok) else "NOT_EARLIER"
    return {"groups": per, "verdict": v}


def transfer_rows(br, nodes_test, sc, ev, thr):
    """Plan section 5, Q13b: thresholds chosen on the 32 VAL nodes of site A (thr[(A, det)]), scored on the 32 TEST
    nodes of site B; detection CI by node bootstrap."""
    rows = []
    for det in TRANSFER_DETS:
        for A in SITES:
            for B in SITES:
                tb_ = [s for s in nodes_test if s["site"] == B]
                t = thr[(A, det)]["threshold"]
                er, _, ag = run_det(tb_, sc, ev, det, t)
                ci = boot_detection(det, er, tb_)
                rows.append({"branch": br, "detector": det, "site_val": A, "site_test": B, "diagonal": A == B,
                             "threshold": t, "no_feasible": thr[(A, det)]["no_feasible"],
                             "n_events_or_failures": ag["n_failed"] if det == "W3" else ag["n_events"],
                             "n_detected": ag["n_detected"], "detection_rate": ag["detection_rate"], "ci95_lo": ci[0],
                             "ci95_hi": ci[1], "lead_h_median": ag["lead_h_median"], "fa_per_30d": ag["fa_per_30d"],
                             "fa_time_frac": ag.get("fa_time_frac", np.nan)})
    return rows


def q13b(tm):
    """Plan section 6: TRANSFERS when every A != B has det(A->B) >= det(B->B) - 0.15 and FA(A->B) <= FA(B->B) + 0.1.
    A pair with a NaN detection rate is not evaluable and is not a violation (D-list); all pairs NaN: NOT_EVALUABLE."""
    out = {}
    for (br, det), g in tm.groupby(["branch", "detector"], sort=False):
        cell = {(r["site_val"], r["site_test"]): r for r in g.to_dict("records")}
        viol, nan_pairs = [], []
        for A in SITES:
            for B in SITES:
                if A == B:
                    continue
                x, d = cell[(A, B)], cell[(B, B)]
                if np.isnan(x["detection_rate"]) or np.isnan(d["detection_rate"]):
                    nan_pairs.append(f"{A}->{B}")
                    continue
                why = []
                if x["detection_rate"] < d["detection_rate"] - TRANSFER_DET_TOL - TOL:
                    why.append(f"detection {x['detection_rate']:.3f} < {d['detection_rate']:.3f} - 0.15")
                if x["fa_per_30d"] > d["fa_per_30d"] + TRANSFER_FA_TOL + TOL:
                    why.append(f"FA {x['fa_per_30d']:.3f} > {d['fa_per_30d']:.3f} + 0.1")
                if why:
                    viol.append({"pair": f"{A}->{B}", "why": why})
        n_pairs = len(SITES) * (len(SITES) - 1)
        if len(nan_pairs) == n_pairs:
            v = "NOT_EVALUABLE"
        else:
            v = "NOT_TRANSFER" if viol else "TRANSFERS"
        widths = {B: cell[(B, B)]["ci95_hi"] - cell[(B, B)]["ci95_lo"] for B in SITES}
        wide = any(not np.isfinite(w) or w > CI_WIDE for w in widths.values())
        out[f"Q13b:{br}:{det}"] = {"role": "verdict" if br == "C" else "descriptive", "verdict": v, "violations": viol,
                                   "not_evaluable_pairs": nan_pairs, "diagonal_ci_width": widths,
                                   "descriptive_only_ci_gt_0.3": bool(wide), "_meta": (br, det)}
    return out


# ----------------------------------------------------------------------------- G2 helpers
def reproduce_m12_11(nr, gpm, models_p):
    """G2: branch P (soil context off) on the m12_11 TEST nodes with m12_11_thresholds.json gives
    m12_11_warning_events.csv (same column order and dtypes, NaN-aware values); compare_sites on the two m12_11 groups
    equals m11.compare."""
    sets = {"TEST_IN": [8000, 8100, 8200], "TEST_OUT": [8000, 8100, 8200]}
    wdf = m11.rain_windows(sets, m11.YEARS, m11.PREFIX)
    nodes = []
    for w in wdf.to_dict("records"):
        i = w["seed"] % 100  # seed = base (8000, 8100, 8200) + i, i = 32-47
        with soil_ctx(w["seed"], False, None):
            nodes.append(m11.make_node_11(i, w["seed"] - i, nr, w, gpm))
    ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in nodes}
    sc = {s["node"]: m11.scores(s, models_p)[0] for s in nodes}
    with open(os.path.join(M11_DIR, "m12_11_thresholds.json"), encoding="utf-8") as f:
        thr11 = {d: v["threshold"] for d, v in json.load(f)["thresholds"].items()}
    ev_by, agg, ev_rows, _, _ = m11.evaluate(nodes, sc, ev, thr11)
    buf = io.StringIO()
    pd.DataFrame(ev_rows).assign(provenance=PROV_SIM, rain_source=RS_GPM).to_csv(buf, index=False, lineterminator="\n")
    buf.seek(0)
    new = pd.read_csv(buf, float_precision="round_trip")
    old = pd.read_csv(os.path.join(M11_DIR, "m12_11_warning_events.csv"), float_precision="round_trip")
    cols_ok = list(new.columns) == list(old.columns)
    dtypes_ok = cols_ok and list(new.dtypes) == list(old.dtypes)
    vals_ok = cols_ok and len(new) == len(old) and all(m11.col_equal(new[c], old[c]) for c in old.columns)
    bad = [c for c in old.columns if c in new.columns and not (len(new) == len(old) and m11.col_equal(new[c], old[c]))]
    cmp_ok = all(json.dumps(compare_sites(ev_by, agg, a, b, m8.TEST_GROUPS), sort_keys=True, default=str)
                 == json.dumps(m11.compare(ev_by, agg, a, b), sort_keys=True, default=str)
                 for a, b in (("W2_G_HGB", "W1"), ("W2_M_HGB", "W1"), ("W2_G_HGB", "W2b")))
    return {"n_nodes": len(nodes), "n_rows": len(new), "n_rows_m12_11": len(old), "columns_equal": cols_ok,
            "dtypes_equal": dtypes_ok, "values_equal_nan_aware": bool(vals_ok), "differing_columns": bad,
            "compare_sites_equals_m11_compare_on_two_groups": bool(cmp_ok)}


SENSOR_SAME_EXCLUDE = {"node_id", "runoff_mm", "et_mm", "deep_mm", "rain_in_mm", "failed", "t_f_bin", "n_bins", "t_f_utc",
                       "missing_frac", "rain_bin_frac", "theta_crit", "m_drain", "m_deep"} | {
    f"{k}_{d}" for k in ("theta_s", "k", "soil_r", "u_k") for d in DEPTHS}


def sensor_layer_same(a, b):
    """G2: every drawn parameter except the constrained soil ones (and outcome columns) is equal between branches."""
    ka = {k: v for k, v in a["params"].items() if k not in SENSOR_SAME_EXCLUDE}
    kb = {k: v for k, v in b["params"].items() if k not in SENSOR_SAME_EXCLUDE}
    return ka == kb and np.array_equal(a["rain_input"], b["rain_input"])


def logic_checks():
    """API filter against the explicit recursion, rank with ties, Saxton & Rawls ordering, constrain() off."""
    r = np.random.default_rng(0).gamma(0.5, 10, 200)
    A = api_matrix(r)
    for k in (0, 30, 60):
        ref, a = [], 0.0
        for x in r:
            a = x + np.exp(-1 / T_GRID[k]) * a
            ref.append(a)
        assert np.allclose(A[k], ref)
    assert rank(5, [1, 5, 7, 2]) == 0.625 and rank(0, [1, 2]) == 0.0 and rank(3, [3, 3]) == 0.5
    for s, c in ((0.33, 0.38), (0.32, 0.40), (0.8, 0.05)):
        for om in OM:
            a, b, ts = saxton_rawls(s, c, om)
            assert 0 < a < b < ts < 1
    p = {"x": 1}
    assert constrain(p, 1, False, None) is p and p == {"x": 1}
    assert abs(M_GRID[M_ONE] - 1) < 1e-12 and T_GRID[0] == 0.5 and abs(T_GRID[-1] - 60) < 1e-9
    k, _ = choose_m([2.0] * len(M_GRID), 2.0)
    assert k == M_ONE
    return {"api_recursion": "ok", "rank_ties": "ok", "saxton_rawls_order": "ok", "constrain_off": "ok", "choose_m_tie": "ok"}


# ----------------------------------------------------------------------------- figures
def figures(tera_all, CAL, er):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "axes.labelsize": 7,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "pdf.fonttype": 42})
    W = 3.45

    def save(fig, name):
        fig.tight_layout(pad=0.5)
        for ext in ("pdf", "png"):
            fig.savefig(os.path.join(OUT, f"{P}{name}.{ext}"), dpi=200)
        plt.close(fig)

    fig, axes = plt.subplots(2, 3, figsize=(2 * W, 3.2), sharex=True, sharey="row")
    for c, s in enumerate(SITES):
        for r, d in enumerate(LAYERS):
            ax = axes[r, c]
            for src, col, ls, lab in (("ERA5", "k", "-", "ERA5-Land"), ("ERA5_sm_GPM_rain", "0.5", "--", "ERA5, mưa GPM")):
                x = tera_all[(src, s, d)]
                ax.plot(T_GRID, x["rho"], color=col, ls=ls, lw=0.9, label=lab)
                if src == "ERA5":
                    ax.axvline(x["T_star"], color=col, lw=0.6, ls=":")
            for key_, col, lab in (("final", "#55A868", "mô phỏng, m chọn"), ("m1", "#DD8452", "mô phỏng, m = 1")):
                rho = CAL[s]["curves"][key_][d]
                ax.plot(T_GRID, rho, color=col, lw=0.9, label=lab)
                ax.axvline(T_GRID[int(np.argmax(rho))], color=col, lw=0.6, ls=":")
            ax.set_xscale("log")
            if r == 0:
                ax.set_title(f"{s} (m_drain {CAL[s]['m_drain']:.2f}, m_deep {CAL[s]['m_deep']:.2f})".replace(".", ","))
            if c == 0:
                ax.set_ylabel(f"ρ Spearman, {d} cm\n(ERA5 {'7–28' if d == '20' else '28–100'} cm)")
            if r == 1:
                ax.set_xlabel("T (ngày)")
    axes[0, 0].legend(frameon=False, loc="lower right")
    save(fig, "fig_tstar")

    evs = [e["event"] for e in EVENTS if e["event"] in set(er["event"])]
    fig, axes = plt.subplots(len(evs), 1, figsize=(W, 1.4 * len(evs) + 0.3), squeeze=False)
    for ax, ev in zip(axes[:, 0], evs):
        g = er[er["event"] == ev]
        for k, (br, col) in enumerate((("P", "0.6"), ("C", "#55A868"))):
            x = g[g["branch"] == br].sort_values("year")
            colors = [{"event": "#C44E52", "excluded": "0.85"}.get(ro, col) for ro in x["role"]]
            ax.bar(x["year"] + (k - 0.5) * 0.4, x["D"], width=0.4, color=colors, edgecolor=col, lw=0.6)
        e = next(e for e in EVENTS if e["event"] == ev)
        ax.set_title(f"{ev}: {e['site']}, {e['date']}")
        ax.set_ylabel("D")
        ax.set_ylim(0, 1.3)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1])
        ax.set_xticks(sorted(g["year"].unique()))
        ax.tick_params(axis="x", rotation=90)
    from matplotlib.patches import Patch
    axes[0, 0].legend(handles=[Patch(color="0.6", label="P (trái)"), Patch(color="#55A868", label="C (phải)"),
                               Patch(color="#C44E52", label="năm sự kiện"), Patch(color="0.85", label="năm loại")],
                      frameon=False, loc="upper center", ncol=4)
    save(fig, "fig_events")


# ----------------------------------------------------------------------------- main
def main(stage, out=None):
    global OUT
    if out:
        OUT = out  # dev only
    os.makedirs(OUT, exist_ok=True)
    t_start = time.time()
    gates = []
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m12_13 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}")
    m7.forecast_eval = m8.forbidden  # G4: no evaluation on the Pukrongta TEST half
    m7.sample_params = sample_params_13  # soil constraints (plan section 2); off outside a soil context
    dev = stage == "dev"
    checks = logic_checks()
    log(f"logic checks: {checks}")
    sets = DEV_SETS if dev else NODE_SETS
    years = DEV_YEARS if dev else YEARS

    # ---- G1 (inputs used before CAL; COOLR and GPM 2010-2016 are parsed after CAL done, G4)
    sha = {f: sha_lf(f)[:16] for f in SHA16}
    sha_ok = all(sha[f] == h for f, h in SHA16.items())
    clean = {f: git_clean(f) for f in SHA16}
    era, era_obs, era_ok = load_era5()
    ratios = soil_ratio_rows()
    rr = [r["ratio_fc_s"] for r in ratios]
    ratio_ok = abs(min(rr) - RATIO[0]) <= RATIO_TOL and abs(max(rr) - RATIO[1]) <= RATIO_TOL
    gpm, gpm_obs, gpm_ok = m10.load_gpm()
    pts = gpm_points()
    pts_ok = all(abs(pts[s][0] - era_obs[s]["lat"]) < 1e-9 and abs(pts[s][1] - era_obs[s]["lon"]) < 1e-9 for s in SITES)
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    puk_ok = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)  # TRAIN half only (m12_7 D6)
    del real
    with open(m10.M7_SIM_CHECK, encoding="utf-8") as f:
        nr_ok = json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"]
    g1a = {"sha256_lf_16": sha, "sha256_ok": sha_ok, "git_tracked_unchanged_since_base": clean, "era5": era_obs,
           "era5_ok": era_ok, "soil_ratio_rows": ratios, "ratio_range": [min(rr), max(rr)], "ratio_range_ok": ratio_ok,
           "gpm_2017_2023": gpm_obs, "gpm_2017_2023_ok": gpm_ok, "era5_points_equal_gpm": pts_ok,
           "pukrongta_sha256_ok": puk_ok, "noise_ranges_equal_m12_7": nr_ok}
    g1a_ok = sha_ok and all(clean.values()) and era_ok and ratio_ok and gpm_ok and pts_ok and puk_ok and nr_ok
    log(f"G1 (before CAL): {'ok' if g1a_ok else 'FAIL'}; ratio range {min(rr):.4f}-{max(rr):.4f}; sha {sha_ok}; "
        f"git clean {all(clean.values())}; era5 {era_ok}; gpm 2017-2023 {gpm_ok}")
    if not g1a_ok:
        raise SystemExit(f"G1 FAIL: {json.dumps(g1a, default=str)}")

    # ---- T*_ERA and CAL (2017-2023 only, hydrology only)
    tera_all, trows = era_tstar(era, gpm)
    tera = {s: {d: tera_all[("ERA5", s, d)]["T_star"] for d in LAYERS} for s in SITES}
    log(f"T*_ERA (days): {json.dumps(tera)}; with GPM rain: "
        f"{json.dumps({s: {d: tera_all[('ERA5_sm_GPM_rain', s, d)]['T_star'] for d in LAYERS} for s in SITES})}")
    t0 = time.time()
    wcal = windows13({"CAL": sets["CAL"]}, years)
    gpm_cal = {s: g.loc[:"2023-12-31"] for s, g in gpm.items()}
    assert all(g.index.min() >= pd.Timestamp("2017-01-01") for g in gpm_cal.values())
    CAL, M = {}, {}
    for s in SITES:
        specs = cal_specs(wcal[wcal["site"] == s], gpm_cal)
        res, rows = calibrate(s, specs, nr, tera[s])
        trows += rows
        curves = {"final": sim_tstar(specs, nr, (res["m_drain"], res["m_deep"])),
                  "m1": sim_tstar(specs, nr, (1.0, 1.0))}
        CAL[s] = {**res, "n_cal_nodes": len(specs), "seeds": sorted(int(x) for x in wcal.loc[wcal["site"] == s, "seed"]),
                  "years": sorted(int(x) for x in wcal.loc[wcal["site"] == s, "year"].unique()),
                  "curves": {k: {d: v[d]["rho"] for d in LAYERS} for k, v in curves.items()}}
        M[s] = {"m_drain": res["m_drain"], "m_deep": res["m_deep"], "T_star_era": tera[s]}
        log(f"CAL {s}: m_drain {res['m_drain']:.4g}, m_deep {res['m_deep']:.4g}; T*_sim {res['T_star_sim_final']} vs "
            f"T*_ERA {tera[s]}; CAL_LIMIT {res['CAL_LIMIT']}")
    cal_json = {"stage": stage, "rule": "plan section 2 (three steps, objective |ln T*_sim - ln T*_ERA|, ties: m closer "
                                        "to 1, then smaller m)", "m_grid": M_GRID, "t_grid": T_GRID,
                "season_months": SEASON, "spin_up_days": SPIN_DAYS, "soil_ratio_range": RATIO,
                "T_star_era": tera, "T_star_era_gpm_rain_sensitivity":
                    {s: {d: tera_all[("ERA5_sm_GPM_rain", s, d)]["T_star"] for d in LAYERS} for s in SITES},
                "rho_era": {s: {d: tera_all[("ERA5", s, d)]["rho_max"] for d in LAYERS} for s in SITES},
                "sites": {s: {k: v for k, v in c.items() if k != "curves"} for s, c in CAL.items()},
                "provenance": [PROV_RS, PROV_SIM], "rain_source": [RS_ERA, RS_GPM]}
    write_text(os.path.join(OUT, P + "calibration.json"), json.dumps(cal_json, indent=2, default=lambda x: x.tolist()
               if isinstance(x, np.ndarray) else float(x)) + "\n")
    write_csv(pd.DataFrame(trows), "tstar.csv")
    STATE["cal_done"] = True
    log(f"CAL done in {time.time() - t0:.0f} s: {json.dumps({s: [M[s]['m_drain'], M[s]['m_deep'], CAL[s]['CAL_LIMIT']] for s in SITES})}")

    # ---- G1 (after CAL): GPM 2010-2016 and COOLR
    gnew, new_obs, new_ok = m11.load_gpm_new()
    gpm = {s: pd.concat([gnew[s], gpm[s]]).sort_index() for s in SITES}
    assert all(g.index.is_unique for g in gpm.values())
    coolr = coolr_check(pts, years["EVENT"])
    log(f"COOLR read: events {coolr['events_found']}; excluded years {coolr['excluded_years']}; "
        f"table equal plan {coolr['table_equal_plan']}; exclusions equal plan {coolr['excluded_equal_plan']}")
    g1 = g1a_ok and new_ok and coolr["table_equal_plan"] and coolr["excluded_equal_plan"]
    gates.append({"gate_id": "G1_DATA", "status": "PASS" if g1 else "FAIL",
                  "observed": {**g1a, "gpm_2010_2016": new_obs, "gpm_2010_2016_ok": new_ok, "coolr": coolr}})
    if not g1:
        raise SystemExit("G1 FAIL")

    # ---- nodes: TRAIN-G (P, C), VAL and TEST (P, C1, C)
    t0 = time.time()
    wtg = m11.rain_windows(TRAIN_G, m11.YEARS, m11.PREFIX)
    wvt = windows13({"VAL": sets["VAL"], "TEST": sets["TEST"]}, years)
    NODES = {br: {"TRAIN_G": [], "VAL": [], "TEST": []} for br in BRANCHES}
    for br in ("P", "C"):
        for w in wtg.to_dict("records"):
            NODES[br]["TRAIN_G"].append(make_node13(br, w["seed"] - 3000, 3000, nr, w, gpm, M))
    for br in BRANCHES:
        for w in wvt.to_dict("records"):
            NODES[br][w["set"]].append(make_node13(br, w["i"], w["seed_base"], nr, w, gpm, M))
    ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"])
          for br in BRANCHES for st in ("VAL", "TEST") for s in NODES[br][st]}
    counts = {br: {f"{st}:{site}": {"nodes": len(ns), "failed": int(sum(s["failed"] for s in ns)),
                                    "events": sum(1 for s in ns for e in ev[s["node"]] if not e[2]),
                                    "excluded": sum(1 for s in ns for e in ev[s["node"]] if e[2])}
                   for st in ("VAL", "TEST") for site in SITES
                   for ns in [[s for s in NODES[br][st] if s["site"] == site]]} for br in BRANCHES}
    log(f"generated {sum(len(v) for b in NODES.values() for v in b.values())} nodes in {time.time() - t0:.0f} s; "
        f"events (true theta60, before any warning evaluation): {json.dumps(counts)}")

    # ---- forecasters (TRAIN-M, TRAIN-G only)
    train_m = [m8.make_node(i, 3000, nr) for i in range(24)]
    models, n_pairs = {}, {}
    for br in ("P", "C"):
        models[br], n_pairs[br] = m11.fit_all(train_m, NODES[br]["TRAIN_G"])
    fit_ok = all(s["seed_base"] == 3000 and s["i"] < 24 for br in ("P", "C") for s in train_m + NODES[br]["TRAIN_G"])
    log(f"models fitted (G4 checkpoint): pairs {json.dumps(n_pairs)}; H = (G, HGB) per branch")

    # ---- G2
    rep11 = reproduce_m12_11(nr, gpm, models["P"])
    twice = True
    for br in BRANCHES:
        for w in wvt.to_dict("records"):
            a = next(s for s in NODES[br][w["set"]] if s["seed"] == w["seed"])
            b = make_node13(br, w["i"], w["seed_base"], nr, w, gpm, M)
            twice &= m7.same_sim(a, b) and np.array_equal(a["rain_input"], b["rain_input"]) and a["params"] == b["params"]
    off_same, sensor_same, hydro_same = True, True, True
    for w in wvt.to_dict("records"):
        p_ = next(s for s in NODES["P"][w["set"]] if s["seed"] == w["seed"])
        with soil_ctx(w["seed"], False, None):  # branch C code path (constrain) with both constraints off
            off = m11.make_node_11(w["i"], w["seed_base"], nr, w, gpm)
        off_same &= m7.same_sim(off, p_) and {**off["params"], "node_id": p_["params"]["node_id"]} == p_["params"]
        for br in ("C1", "C"):
            c_ = next(s for s in NODES[br][w["set"]] if s["seed"] == w["seed"])
            sensor_same &= sensor_layer_same(p_, c_)
            soil, m = branch_cfg(br, w["site"], M)
            _, th, t_f = hydro13(w["i"], w["seed_base"], nr, c_["rain_input"], soil, m, "G2")
            hydro_same &= np.array_equal(th, c_["theta"]) and (t_f is not None) == c_["failed"]
    g2_obs = {"train_m_n_pairs": n_pairs["P"]["M"], "train_g_n_pairs_P": n_pairs["P"]["G"],
              "train_g_n_pairs_C": n_pairs["C"]["G"], "m12_11_reproduction": rep11, "generated_twice_equal": bool(twice),
              "branch_C_path_constraints_off_equals_P": bool(off_same),
              "sensor_draws_equal_across_branches": bool(sensor_same), "hydrology_only_equals_full_node": bool(hydro_same)}
    g2 = (n_pairs["P"]["M"] == m8.M7_S1_PAIRS_6H and n_pairs["P"]["G"] == 33937 and rep11["columns_equal"]
          and rep11["dtypes_equal"] and rep11["values_equal_nan_aware"] and rep11["compare_sites_equals_m11_compare_on_two_groups"]
          and twice and off_same and sensor_same and hydro_same)
    gates.append({"gate_id": "G2_REPRODUCE", "status": "PASS" if g2 else "FAIL", "observed": g2_obs})
    log(f"G2 {'PASS' if g2 else 'FAIL'}: {json.dumps(g2_obs, default=str)}")
    if not g2:
        write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
        raise SystemExit("G2 FAIL: stop (plan / prompt)")

    # ---- scores and thresholds on VAL (written before TEST)
    model = {"P": models["P"][("G", "HGB")], "C1": models["P"][("G", "HGB")], "C": models["C"][("G", "HGB")]}
    sc = {}
    for br in BRANCHES:
        for s in NODES[br]["VAL"]:
            sc[s["node"]] = scores13(s, model[br])
    thr_pool, thr_site, sweep = {}, {}, []
    for br in BRANCHES:
        thr_pool[br] = {}
        for det in DETS[br]:
            thr_pool[br][det], sw = select(NODES[br]["VAL"], sc, ev, det, {"branch": br, "threshold_from": "VAL_ALL"})
            sweep += sw
    TM_THR = {}
    for br in ("P", "C"):
        sel = {}
        for A in SITES:
            va = [s for s in NODES[br]["VAL"] if s["site"] == A]
            for det in TRANSFER_DETS:
                sel[(A, det)], sw_ = select(va, sc, ev, det, {"branch": br, "threshold_from": f"VAL_{A}"})
                sweep += sw_
        TM_THR[br] = sel
        thr_site[br] = {A: {det: sel[(A, det)] for det in TRANSFER_DETS} for A in SITES}
    write_csv(pd.DataFrame(sweep).assign(provenance=PROV_SIM, rain_source=RS_GPM), "threshold_sweep_val.csv")
    write_text(os.path.join(OUT, P + "thresholds.json"),
               json.dumps({"selected_on": "VAL virtual nodes (pooled, and per site for Q13b)", "val_years": years["VAL"],
                           "rule": "m12_8 plan section 5 (m8.pick unchanged); A1 grid 0-100 (m12_9)",
                           "fa_max_per_30d": FA_MAX, "fa_time_max": FA_TIME_MAX, "provenance": PROV_SIM,
                           "rain_source": RS_GPM, "pooled": thr_pool, "per_site": thr_site}, indent=2, default=float) + "\n")
    log(f"thresholds written (G4 checkpoint): pooled "
        f"{json.dumps({br: {d: [v['threshold'], v['no_feasible']] for d, v in x.items()} for br, x in thr_pool.items()})}; "
        f"per site {json.dumps({br: {A: {d: v['threshold'] for d, v in x.items()} for A, x in y.items()} for br, y in thr_site.items()})}")

    # ---- TEST
    log("TEST warning evaluation starts")
    for br in BRANCHES:
        for s in NODES[br]["TEST"]:
            sc[s["node"]] = scores13(s, model[br])
    ev_by, agg, ev_rows, node_rows = {}, {}, [], []
    for br in BRANCHES:
        test = NODES[br]["TEST"]
        for det in DETS[br]:
            t = thr_pool[br][det]["threshold"]
            for scope in ["ALL"] + SITES:
                ns = test if scope == "ALL" else [s for s in test if s["site"] == scope]
                er, nrows, ag = run_det(ns, sc, ev, det, t)
                ev_by[(br, scope, det)], agg[(br, scope, det)] = er, ag
                if scope == "ALL":
                    site_of = {s["node"]: s["site"] for s in ns}
                    if det != "W3":
                        ev_rows += [{**r, "site": site_of[r["node_id"]], "branch": br, "detector": det, "threshold": t}
                                    for r in er]
                    node_rows += [{**r, "site": site_of[r["node_id"]], "branch": br, "detector": det, "threshold": t,
                                   "target": "failure_m12_7" if det == "W3" else "danger_state"} for r in nrows]
    q2p = {}
    for br in ("P", "C"):
        q2p[br] = compare_sites({(g, d): ev_by[(br, g, d)] for g in SITES for d in ("W1", "W2_G_HGB")},
                                {(g, d): agg[(br, g, d)] for g in SITES for d in ("W1", "W2_G_HGB")}, "W2_G_HGB", "W1", SITES)
    rules = {}
    k1 = {br: {"detection_rate": agg[(br, "ALL", "W3")]["detection_rate"], "lead_h_median": agg[(br, "ALL", "W3")]["lead_h_median"],
               "n_failed": agg[(br, "ALL", "W3")]["n_failed"]} for br in BRANCHES}
    for br in BRANCHES:
        k1[br]["holds"] = bool(k1[br]["detection_rate"] >= K1_DET - TOL and k1[br]["lead_h_median"] >= K1_LEAD)
    k2 = {br: agg[(br, "ALL", "W1")]["detection_rate"] - agg[("P", "ALL", "W1")]["detection_rate"] for br in ("C1", "C")}
    held = {"K1_tilt": k1["C"]["holds"], "K2_W1": abs(k2["C"]) <= K2_TOL + TOL,
            "K3_forecast": q2p["P"]["verdict"] == q2p["C"]["verdict"]}
    n_held = sum(held.values())
    rules["Q13a"] = {"role": "verdict", "verdict": "UNCHANGED" if n_held == 3 else ("CHANGED" if n_held == 0 else "PARTLY_CHANGED"),
                     "held": held, "changed": [k for k, v in held.items() if not v], "K1": k1,
                     "K2_detection_diff_vs_P": k2, "K3_q2p_W2_vs_W1": {br: q2p[br]["verdict"] for br in ("P", "C")},
                     "C1_W1_A1_W3": {d: agg[("C1", "ALL", d)] for d in ("W1", "A1", "W3")}, "_meta": ("C", "W1,W2_G_HGB,W3")}
    tm = pd.DataFrame([r for br in ("P", "C") for r in transfer_rows(br, NODES[br]["TEST"], sc, ev, TM_THR[br])])
    rules.update(q13b(tm))
    log(f"TEST evaluation done; Q2' {json.dumps({br: v['verdict'] for br, v in q2p.items()})}; Q13a {rules['Q13a']['verdict']} "
        f"{json.dumps(held, default=bool)}; Q13b {json.dumps({k: v['verdict'] for k, v in rules.items() if k.startswith('Q13b')})}")

    # ---- Q13c (EVENT nodes, hydrology only)
    t0 = time.time()
    er_ = event_analysis(sets["EVENT"], years["EVENT"], nr, gpm, M, coolr["excluded_years"])
    eranks, q13c = event_ranks(er_)
    for br, v in q13c.items():
        rules[f"Q13c:{br}"] = {**v, "_meta": (br, "D")}
    log(f"Q13c done in {time.time() - t0:.0f} s: {json.dumps({br: [v['verdict'], v['verdict_rain']] for br, v in q13c.items()})}; "
        f"ranks {json.dumps({f'{ev}:{br}': v['ranks'] for br, x in q13c.items() for ev, v in x['events'].items()})}")

    # ---- tables
    write_csv(pd.DataFrame(ev_rows).assign(provenance=PROV_SIM, rain_source=RS_GPM), "warning_events.csv")
    write_csv(pd.DataFrame(node_rows).assign(provenance=PROV_SIM, rain_source=RS_GPM), "warning_nodes.csv")
    srows = [{"part": "warning", "branch": br, "scope": sc_, "detector": d, "threshold": thr_pool[br][d]["threshold"], **a}
             for (br, sc_, d), a in agg.items()]
    for br, v in q2p.items():
        for g, x in v["groups"].items():
            srows.append({"part": "paired_q2p", "branch": br, "scope": g, "detector": "W2_G_HGB_vs_W1",
                          "n_paired": x["n_paired"], "median_diff_h": x["median_diff_h"], "ci95_event_lo_h": x["ci95_h"][0],
                          "ci95_event_hi_h": x["ci95_h"][1], "evaluable": x["evaluable"], "lead_ok": x.get("lead_ok"),
                          "detection_ok": x.get("detection_ok"), "fa_ok": x.get("fa_ok"), "all_ok": x.get("all_ok"),
                          "verdict": v["verdict"]})
    for name, r in rules.items():
        br, d = r["_meta"]
        srows.append({"part": "rule", "branch": br, "scope": "-", "detector": d, "question": name.split(":")[0], "key": name,
                      "role": r["role"], "verdict": r["verdict"] if not name.startswith("Q13c") else
                      f"{r['verdict']};{r['verdict_rain']}",
                      "rule_detail": json.dumps({k: v for k, v in r.items() if k not in ("role", "verdict", "_meta")},
                                                default=float)})
    write_csv(pd.DataFrame(srows).assign(provenance=PROV_SIM, rain_source=RS_GPM), "summary.csv")
    write_csv(tm.assign(provenance=PROV_SIM, rain_source=RS_GPM), "transfer_matrix.csv")
    er_long = er_.assign(part="year", provenance=PROV_SIM, rain_source=RS_GPM)
    erk = eranks.assign(part="rank", provenance=[PROV_SIM if q == "D" else PROV_RS for q in eranks["quantity"]],
                        rain_source=RS_GPM)
    ecl = pd.DataFrame([{**e, "part": "coolr_event", "provenance": PROV_EVENT, "rain_source": "-"} for e in EVENTS])
    write_csv(pd.concat([ecl, er_long, erk], ignore_index=True), "event_ranks.csv")
    spt = []
    for br in BRANCHES:
        for st in ("TRAIN_G", "VAL", "TEST"):
            spt += [{**s["params"], "branch": br, "set": st, "site": s["site"], "year": s["year"]} for s in NODES[br][st]]
    write_csv(pd.DataFrame(spt).assign(provenance=PROV_SIM, rain_source=RS_GPM), "sim_params.csv")
    figures(tera_all, CAL, er_)
    log("tables and figures written")

    # ---- gates G3-G5 (G6 after the report, --mirror)
    spt_df = pd.DataFrame(spt)
    max_ts = {br: float(spt_df.loc[spt_df["branch"] == br, [f"theta_s_{d}" for d in DEPTHS]].to_numpy().max())
              for br in BRANCHES}
    max_ts["CAL_EVENT_constrained"] = STATE["max_theta_s"]
    g3_obs = {"hydrology_runs_without_assertion": STATE["hydro_runs"], "max_theta_s": max_ts,
              "theta_s_le_98": max(max_ts.values()) <= m7.SIM_RANGES["sat_max"],
              "theta0_le_theta_s": STATE["theta0_le_theta_s"]}
    g3 = g3_obs["theta_s_le_98"] and g3_obs["theta0_le_theta_s"] and all(
        STATE["hydro_runs"].get(k, 0) > 0 for k in ("P", "C1", "C", "CAL", "EVENT_P", "EVENT_C"))
    gates.append({"gate_id": "G3_PHYSICS", "status": "PASS" if g3 else "FAIL", "observed": g3_obs})
    lines = [l.split(" ", 1)[1] for l in LOG]

    def first(prefix):
        return next(i for i, l in enumerate(lines) if l.startswith(prefix))

    i_cal, i_coolr, i_gen = first("CAL done"), first("COOLR read"), first("generated ")
    i_fit, i_thr, i_test = first("models fitted (G4 checkpoint)"), first("thresholds written (G4 checkpoint)"), \
        first("TEST warning evaluation starts")
    events_ok = [{k: e[k] for k in ("site", "date", "n_25km")} for e in sorted(EVENTS, key=lambda e: e["date"])] == \
        coolr["events_found"] and sorted(set(er_["event"])) == sorted(e["event"] for e in EVENTS if
                                                                       int(e["date"][:4]) in years["EVENT"])
    g4_obs = {"log_order": {"cal_done": i_cal, "coolr_read": i_coolr, "nodes_generated": i_gen, "fit": i_fit,
                            "thresholds": i_thr, "test": i_test},
              "cal_years": sorted({y for s in SITES for y in CAL[s]["years"]}), "cal_gpm_max_date": "2023-12-31",
              "calibration_json_written_before_nodes": True, "q13c_event_table_equal_plan": bool(events_ok),
              "pukrongta_test_evaluation": "m7.forecast_eval replaced by a guard that raises; not called"}
    g4 = (i_cal < i_coolr < i_gen < i_fit < i_thr < i_test and min(g4_obs["cal_years"]) >= 2017 and events_ok and fit_ok)
    gates.append({"gate_id": "G4_ORDER", "status": "PASS" if g4 else "FAIL", "observed": g4_obs})
    new_seeds = {k: sorted({sb + i for sb in sets[k] for i in range(*IDX)}) for k in NODE_SETS}
    allnew = [x for v in new_seeds.values() for x in v]
    seeds_ok = dev or (not (set(allnew) & USED_SEEDS) and len(allnew) == len(set(allnew)))
    gates.append({"gate_id": "G5_SEEDS", "status": "PASS" if seeds_ok else "FAIL",
                  "observed": {k: [min(v), max(v), len(v)] for k, v in new_seeds.items()} | {"disjoint_from_used": seeds_ok}})
    gates.append({"gate_id": "G6_OUTPUTS", "status": "PENDING", "observed": "set by --mirror after the report"})
    gates.sort(key=lambda x: x["gate_id"])
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_13", "stage": stage, "overall_status": "PENDING_G6", "plan_commit": plan_commit,
                           "deviations_commit": dev_commit, "gates": gates, "events_per_set": counts,
                           "calibration": {s: {k: CAL[s][k] for k in ("m_drain", "m_deep", "T_star_era", "T_star_sim_final",
                                                                      "CAL_LIMIT")} for s in SITES},
                           "thresholds_pooled": {br: {d: v["threshold"] for d, v in x.items()} for br, x in thr_pool.items()},
                           "q2p_W2_G_HGB_vs_W1": q2p, "rules": rules}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "scipy", "pyproj", "matplotlib")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "node_sets": sets, "years": years, "idx": IDX, "sites": SITES, "branches": BRANCHES,
           "train_g": "m11.rain_windows TRAIN_G [3000], i = 0-23, 2017-2018", "soil_seed": SOIL_SEED, "ratio": RATIO,
           "om": OM, "t_grid": T_GRID, "m_grid": M_GRID, "events": EVENTS, "plan_excluded_years": PLAN_EXCLUDED,
           "event_window_days": [-EV_BEFORE, EV_AFTER], "scoring_window_days": [W_LO, W_HI], "detectors": DETS,
           "transfer_detectors": TRANSFER_DETS, "n_boot": N_BOOT13, "boot_seed": BOOT13_SEED, "logic_checks": checks,
           "noise_ranges": nr, "distance": "WGS84 geodesic (pyproj)",
           "provenance": [PROV_SIM, PROV_RS, PROV_EVENT]}
    write_text(os.path.join(OUT, P + "experiment_config.json"),
               json.dumps(cfg, indent=2, default=lambda x: x.tolist() if isinstance(x, np.ndarray) else str(x)) + "\n")
    log(f"m12_13 done: G1-G5 {[g['status'] for g in gates]}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def mirror():
    """G6 (report, gate JSON, provenance columns), then copy results/m12_13 to artifacts/results/m12_13,
    the gate JSON to artifacts/gates and the report to reports/."""
    gpath, rpath = os.path.join(OUT, P + "gate_result.json"), os.path.join(OUT, P + "report.md")
    with open(gpath, encoding="utf-8") as f:
        gr = json.load(f)
    bad = []
    allowed = {"provenance": {PROV_SIM, PROV_RS, PROV_EVENT}, "rain_source": {RS_GPM, RS_MARKOV, RS_ERA, "-"}}
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f), keep_default_na=False, na_values=[""], low_memory=False)
            for c, ok_vals in allowed.items():
                if c not in d.columns:
                    bad.append(f"{f}: missing {c}")
                elif not set(d[c].astype(str)) <= ok_vals:
                    bad.append(f"{f}: {c} {sorted(set(d[c].astype(str)) - ok_vals)}")
    dst = "artifacts/results/m12_13"
    targets = [os.path.join(dst, P + "report.md"), os.path.join("artifacts/gates", P + "gate_result.json"),
               os.path.join("reports", P + "report.md")]
    os.makedirs(dst, exist_ok=True)
    if os.path.exists(rpath):
        shutil.copyfile(rpath, targets[2])
    files = [f for f in sorted(os.listdir(OUT)) if not f.endswith(".parquet")]
    for f in files:
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(gpath, targets[1])
    missing = [t for t in targets + [os.path.join(dst, f) for f in files] if not os.path.exists(t)]
    obs = {"report_exists": os.path.exists(rpath), "gate_json_exists": True, "provenance_columns": bad or "ok",
           "mirror_targets": targets, "n_files_mirrored": len(files), "missing_after_mirror": missing}
    ok = obs["report_exists"] and not bad and not missing
    for g in gr["gates"]:
        if g["gate_id"] == "G6_OUTPUTS":
            g.update(status="PASS" if ok else "FAIL", observed=obs)
    gr["overall_status"] = "PASS" if all(g["status"] == "PASS" for g in gr["gates"]) else "FAIL"
    write_text(gpath, json.dumps(gr, indent=2, default=str) + "\n")
    for t in (os.path.join(dst, P + "gate_result.json"), targets[1]):  # the final gate JSON in both mirrors
        shutil.copyfile(gpath, t)
    print(f"mirror done; G6 {'PASS' if ok else 'FAIL'}; overall {gr['overall_status']}; missing {missing}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official"])
    ap.add_argument("--out", default=None, help="output dir for --stage dev (outside results/)")
    ap.add_argument("--mirror", action="store_true", help="G6 and mirror after the report is written")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "dev":
        if not a.out:
            raise SystemExit("--stage dev needs --out outside results/")
        main("dev", a.out)
    elif a.stage == "official":
        main("official")
    else:
        ap.error("--stage or --mirror")
