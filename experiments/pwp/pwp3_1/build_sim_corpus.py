"""pwp3_1: HYDRUS-1D simulation corpus for sim-to-real pretraining (experiments/pwp/pwp3_0/pwp3_0_plan.md, section 3).

Every output record is SIMULATED_SENSOR. Results on this corpus are code checks, never evidence. Rain comes from the D2/D3/D4
gauges (THIRD_PARTY_SENSOR, development data) and GPM Yen Bai (HISTORICAL_REMOTE_SENSING, via src/iot/simulator/rain.py);
no variable of any validation set is read. Research prototype; no forecast or landslide-warning claim.

Run from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp3_1/build_sim_corpus.py --pilot       # 24 columns -> results/pwp3_1/sim_pilot
    .venv/Scripts/python.exe experiments/pwp/pwp3_1/build_sim_corpus.py --n 1200      # -> results/pwp3_1/sim
Resume after a shutdown: run the same command again. Finished columns (sim/_runs/col_XXXX.json, OK or FAILED) are
skipped; a column cut off mid-run is rerun from scratch (seeded, so the result is the same).

Column c (0..n-1): top soil class = CLASSES[c % 12], so every prefix 0..12k-1 is balanced (pilot = first 24). All draws of
column c come from np.random.default_rng([17, c]) in a fixed order (`spec`), noise series from default_rng([17, c, j]).
Hold-out (20 %, by column, seed 17) = np.random.default_rng(17).permutation(n)[: n // 5]. Hold-out columns with hysteresis
also get a twin run without hysteresis (theta_nohyst, psi_nohyst_kPa) for the mechanism decomposition (report only).
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

PROV = "SIMULATED_SENSOR"
EXE = os.environ.get("HYDRUS_EXE", r"D:\HYDRUS-1D\H1D_CALC.EXE")
H_YEAR, N_YEARS_OUT = 8760, 3
N_OUT = H_YEAR * N_YEARS_OUT  # 26 280 output hours (365-day years)
N_RUN = H_YEAR + N_OUT        # 1 spin-up year + 3 years
DEPTHS = [20, 40, 60, 90, 120, 150]
COLUMN_CM, DX_CM, H_BOTTOM_CM = 200, 1.0, -100.0
HCRITA_CM, L_PORE = 1e5, 0.5  # hCritA as m14_1
# Pilot (D-solver): runoff BC 3 with hCritS 0 and a 1 cm grid did not converge for most columns under hourly gauge rain;
# a surface water layer (BC 2, hCritS 2 cm) and 0.25 cm nodes over the top 20 cm fixed part of them.
# Fine-textured, low-Ks columns still fail under hourly gauge rain (pilot diagnostics in pwp3_1_deviations.md D3: model 3,
# deeper ponding, Ks-capped rain, daily forcing, table range and tighter or looser tolerances did not fix them); they are
# excluded and counted per class, never redrawn.
_S1 = dict(maxit=50, tolth=1e-3, tolh=1.0, dt=1e-4, dtmin=1e-7, dtmax=1.0, top_bc=2, hcrits=2.0, fine=True, model=0)
SOLVERS = [dict(_S1, name="S1"), dict(_S1, name="S2", maxit=100, tolh=2.0, dtmax=0.25)]
ATTEMPT_S = 300  # wall-time cap per HYDRUS attempt (a crawling run counts as not converged)
KPA_PER_CM = 0.0980665
# Carsel & Parrish (1988), class means: theta_r, theta_s, alpha (1/cm), n, Ks (cm/day). Source note:
# results/pwp3_1/pwp3_1_sim_params_source.md. Clay loam equals m14_1 CP_CLAY_LOAM (checked in `check_table`).
CP = {"sand": (0.045, 0.43, 0.145, 2.68, 712.8), "loamy_sand": (0.057, 0.41, 0.124, 2.28, 350.2),
      "sandy_loam": (0.065, 0.41, 0.075, 1.89, 106.1), "loam": (0.078, 0.43, 0.036, 1.56, 24.96),
      "silt": (0.034, 0.46, 0.016, 1.37, 6.0), "silt_loam": (0.067, 0.45, 0.020, 1.41, 10.8),
      "sandy_clay_loam": (0.100, 0.39, 0.059, 1.48, 31.44), "clay_loam": (0.095, 0.41, 0.019, 1.31, 6.24),
      "silty_clay_loam": (0.089, 0.43, 0.010, 1.23, 1.68), "sandy_clay": (0.100, 0.38, 0.027, 1.23, 2.88),
      "silty_clay": (0.070, 0.36, 0.005, 1.09, 0.48), "clay": (0.068, 0.38, 0.008, 1.09, 4.8)}
CLASSES = list(CP)
SD_LOG_ALPHA, SD_LOG_KS, SD_N_REL, N_MIN = 0.2, 0.4, 0.05, 1.05
P_LAYERED, BOUND_CM, P_HYST, ALPHA_WET = 0.3, (40.0, 120.0), 0.5, 2.0
RAIN_SCALE, PET_MEAN, PET_AMPL, PET_PEAK_DOY = (0.7, 1.3), (1.0, 4.0), 0.5, 172
OFFSET, GAIN, DRIFT_PER_YR = (-0.03, 0.03), (0.9, 1.1), (-0.02, 0.02)
TENS_RANGE, TENS_SD, MPS_RANGE, MPS_REL = (-85.0, 0.0), 0.5, (-500.0, -9.0), 0.05
TARGET = (-100.0, 0.0)
GLITCH_MIN_PCT = 3.0  # src/iot/simulator/sensor.py GLITCH_MIN (Pukrongta "soil %" points)
RAIN_GROUPS = ["D2", "D3", "D4", "GPM"]
MIN_COVER = 0.9
P11, P12 = Path("results/pwp1_1"), Path("results/pwp1_2")
RAIN_FILES = {"D2": P12 / "pwp1_2_d2_rain_10min.parquet", "D3": P11 / "pwp1_1_d3_1h.parquet",
              "D4": P11 / "pwp1_1_d4_10min.parquet"}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def check_table():
    from experiments.temporal.m14 import run_m14_1_hydrus as M14
    c = M14.CP_CLAY_LOAM
    assert CP["clay_loam"] == (c["thr"], c["ths"], c["Alfa"], c["n"], c["Ks"]), "CP clay loam != m14_1"


# ---------------------------------------------------------------- rain sources (hourly, mm)
def check_rain_hashes():
    """D2/D3/D4 rain files vs results/pwp1_2/pwp1_2_input_hashes.csv; GPM vs config/simulator_v1.yaml (m12_10 LF rule,
    inside rain.load_gpm). Abort on mismatch."""
    ref = pd.read_csv(P12 / "pwp1_2_input_hashes.csv").set_index("path").sha256
    out = {}
    for p in RAIN_FILES.values():
        h = sha256(p)
        if h != ref[p.as_posix()]:
            raise SystemExit(f"SHA256 mismatch: {p}")
        out[p.as_posix()] = {"sha256": h, "reference": "results/pwp1_2/pwp1_2_input_hashes.csv", "match": True}
    return out


def hourly(t, v):
    """10-min or hourly gauge -> hourly sums over (h - 1, h], NaN if the hour has no valid bin."""
    s = pd.Series(np.asarray(v, float), index=pd.DatetimeIndex(t))
    return s.resample("1h", label="right", closed="right").sum(min_count=1)


def rain_sources():
    """{name: hourly Series} of every gauge with >= 3 years, and the daily GPM frame of YenBai_001."""
    import pyarrow.parquet as pq
    from src.iot.simulator import rain as rain_mod
    out = {}
    d2 = pq.read_table(RAIN_FILES["D2"], columns=["station", "deployment", "timestamp_utc", "rain_mm"]).to_pandas()
    for (st, dep), g in d2.groupby(["station", "deployment"]):
        if (g.timestamp_utc.max() - g.timestamp_utc.min()).days >= 3 * 365:
            g = g.sort_values("timestamp_utc")
            out[f"D2|{st}|{dep}"] = hourly(g.timestamp_utc, g.rain_mm)
    for ds, st, col in (("D3", "SP1", "RG_mm"), ("D4", "SP1", "precip_mm")):
        g = pq.read_table(RAIN_FILES[ds], columns=["timestamp_utc", "value"],
                          filters=[("station", "=", st), ("column", "=", col)]).to_pandas().sort_values("timestamp_utc")
        out[f"{ds}|{st}|{col}"] = hourly(g.timestamp_utc, g.value)
    gpm = rain_mod.load_gpm("YenBai_001")
    return out, gpm


def window_starts(s):
    """Day-aligned start positions of 3-year windows with >= 90 % valid hours."""
    v = s.notna().to_numpy().astype(float)
    c = np.r_[0.0, np.cumsum(v)]
    first = int(np.argmax(np.asarray(s.index.hour == 0)))
    starts = np.arange(first, len(v) - N_OUT + 1, 24)
    return starts[(c[starts + N_OUT] - c[starts]) / N_OUT >= MIN_COVER]


def gpm_starts(gpm):
    """Start days of 3-year GPM windows without a missing day (rain.gpm_rain refuses NaN)."""
    bad = gpm[["rainfall_mm", "max_rainfall_intensity_mm_hr"]].isna().any(axis=1).to_numpy().astype(float)
    c, n = np.r_[0.0, np.cumsum(bad)], N_OUT // 24
    st = np.arange(len(bad) - n + 1)
    return st[c[st + n] - c[st] == 0]


# ---------------------------------------------------------------- per-column draws
def draw_layer(cls, rng):
    thr, ths, a, n, ks = CP[cls]
    return {"cls": cls, "thr": thr, "ths": ths, "alpha": a * 10 ** rng.normal(0, SD_LOG_ALPHA),
            "n": max(n + rng.normal(0, SD_N_REL * n), N_MIN), "Ks_cm_day": ks * 10 ** rng.normal(0, SD_LOG_KS)}


def spec(c, n_cols, src_names, n_starts):
    """Every draw of column c, in a fixed order (all drawn even when unused, so later draws never shift)."""
    rng = np.random.default_rng([17, c])
    top = draw_layer(CLASSES[c % 12], rng)
    layered = bool(rng.random() < P_LAYERED)
    bot = draw_layer(CLASSES[int(rng.integers(12))], rng)
    bound = float(rng.uniform(*BOUND_CM))
    hyst = bool(rng.random() < P_HYST)
    group = RAIN_GROUPS[int(rng.integers(4))]
    names = [s for s in src_names if s.startswith(group)]
    src = names[int(rng.integers(len(names)))] if group != "GPM" else "GPM|YenBai_001"
    u = float(rng.random())
    start = int(u * n_starts[src])
    scale = float(rng.uniform(*RAIN_SCALE))
    pet = float(rng.uniform(*PET_MEAN))
    sens = []
    for j, d in enumerate(DEPTHS):
        sens.append({"depth_cm": d, "offset": float(rng.uniform(*OFFSET)), "gain": float(rng.uniform(*GAIN)),
                     "drift_per_yr": float(rng.uniform(*DRIFT_PER_YR)), "u_phi": float(rng.random()),
                     "u_sigma": float(rng.random()), "u_gp": float(rng.random()), "u_gx": float(rng.random()),
                     "sensor_type": int(rng.random() < 0.5)})  # 1 = MPS, 0 = tensiometer
    return {"col": c, "top": top, "layered": layered, "bot": bot if layered else None,
            "boundary_cm": bound if layered else np.nan, "hyst": hyst, "rain_source": src, "rain_start": start,
            "rain_scale": scale, "pet_mean_mm_day": pet, "sensors": sens}


def holdout(n_cols):
    return set(np.random.default_rng(17).permutation(n_cols)[: n_cols // 5].tolist())


# ---------------------------------------------------------------- forcing
def forcing(sp, sources, gpm):
    """Hourly rain (mm) and PET (mm) for N_RUN hours: spin-up = first year of the 3-year window, then the window."""
    if sp["rain_source"].startswith("GPM"):
        from src.iot.simulator import rain as rain_mod
        start = gpm.index[int(gpm_starts(gpm)[sp["rain_start"]])]
        r10, _ = rain_mod.gpm_rain("YenBai_001", start, N_OUT // 24, sp["col"], "triangle", gpm)
        r = r10.reshape(-1, 6).sum(1)
        times = pd.date_range(start + pd.Timedelta(hours=1), periods=N_OUT, freq="1h")
    else:
        s = sources[sp["rain_source"]]
        i0 = window_starts(s)[sp["rain_start"]]
        w = s.iloc[i0:i0 + N_OUT]
        r, times = np.nan_to_num(w.to_numpy(float), nan=0.0), w.index
    r = r * sp["rain_scale"]
    rain = np.r_[r[:H_YEAR], r]
    doy = np.r_[times[:H_YEAR].dayofyear, times.dayofyear].astype(float)
    pet = sp["pet_mean_mm_day"] * (1 + PET_AMPL * np.sin(2 * np.pi * (doy - PET_PEAK_DOY) / 365.25 + np.pi / 2)) / 24
    return rain, pet, times


# ---------------------------------------------------------------- HYDRUS
def material_row(L, hyst):
    ks = L["Ks_cm_day"] / 24.0  # cm/h
    row = [L["thr"], L["ths"], L["alpha"], L["n"], ks, L_PORE]
    return row + [L["ths"], L["ths"], ALPHA_WET * L["alpha"], ks] if hyst else row  # thm thsW AlfaW KsW


def grid_x(fine):
    """Node depths (cm, <= 0): uniform 1 cm, or 0.25 cm over the top 20 cm (sharp wetting fronts on dry or
    low-Ks surfaces did not converge at 1 cm in the pilot, D-solver)."""
    if not fine:
        return -np.arange(0.0, COLUMN_CM + 0.5 * DX_CM, DX_CM)
    return -np.r_[np.arange(0.0, 20.0, 0.25), np.arange(20.0, COLUMN_CM + 0.5, 1.0)]


def run_hydrus(ws, sp, rain, pet, hyst, solver, run=True):
    write_hydrus(ws, sp, rain, pet, hyst, solver)
    if not run:
        return 0
    return subprocess.run([EXE, ws, "-1"], capture_output=True, text=True, timeout=ATTEMPT_S).returncode  # = ml.simulate()


def write_hydrus(ws, sp, rain, pet, hyst, solver):
    import phydrus as ps
    if os.path.isdir(ws):
        shutil.rmtree(ws)
    ml = ps.Model(exe_name=EXE, ws_name=ws, name="pwp3_1", time_unit="hours", length_unit="cm")
    ml.add_time_info(tinit=0, tmax=N_RUN, print_array=[N_RUN], dt=solver["dt"], dtmin=solver["dtmin"],
                     dtmax=solver["dtmax"])
    ml.time_info.update({"lPrint": True, "tPrintInterval": 1.0})
    ml.add_waterflow(model=solver["model"], maxit=solver["maxit"], tolth=solver["tolth"], tolh=solver["tolh"],
                     top_bc=solver["top_bc"], bot_bc=4, hysteresis=1 if hyst else 0, ikappa=-1)
    names = ["thr", "ths", "Alfa", "n", "Ks", "l"] + (["thm", "thsW", "AlfaW", "KsW"] if hyst else [])
    rows = [material_row(sp["top"], hyst)] + ([material_row(sp["bot"], hyst)] if sp["layered"] else [])
    ml.materials = pd.DataFrame(rows, columns=pd.MultiIndex.from_arrays([["water"] * len(names), names]),
                                index=np.arange(1, len(rows) + 1), dtype=float)  # phydrus 0.2 only checks 6 columns
    x = grid_x(solver["fine"])
    p0 = ps.create_profile(top=0, bot=-COLUMN_CM, dx=DX_CM, h=0.0, mat=1)
    prof = pd.concat([p0.iloc[[0]]] * len(x), ignore_index=True)
    prof.index = np.arange(1, len(x) + 1)
    prof["x"] = x
    prof["h"] = H_BOTTOM_CM - (x + COLUMN_CM)
    if sp["layered"]:
        prof.loc[x < -sp["boundary_cm"], "Mat"] = 2
    ml.add_profile(prof)
    ml.add_obs_nodes([-float(d) for d in DEPTHS])
    atm = pd.DataFrame({"tAtm": np.arange(1, N_RUN + 1, dtype=float), "Prec": rain / 10.0, "rSoil": pet / 10.0})
    ml.add_atmospheric_bc(atm, hcrits=solver["hcrits"], tatm=0.0, prec=0.0, rsoil=0.0, rroot=0.0, hcrita=HCRITA_CM, rb=0.0,
                          hb=0.0, ht=0.0, ttop=0.0, tbot=0.0, ampl=0.0)
    with pd.option_context("display.precision", 12):
        ml.write_input()


def read_obs(ws):
    """Obs_Node.out -> (time, h (n, 6) cm, theta (n, 6)); None on a '****' overflow."""
    rows = []
    with open(os.path.join(ws, "Obs_Node.out"), encoding="latin-1") as f:
        started = False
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
                    return None
                rows.append([float(v) for v in s])
    a = np.array(rows)
    return a[:, 0], a[:, 1::3][:, :len(DEPTHS)], a[:, 2::3][:, :len(DEPTHS)]


def simulate(ws, sp, rain, pet, hyst):
    """S1, then S2; a hysteresis column that fails both is retried without hysteresis (D-solver). Returns (status,
    solver, h_out, theta_out, seconds, hysteresis actually used); out = the 3 output years."""
    t0 = time.time()
    for hy, solver in [(h_, s_) for h_ in ([True, False] if hyst else [False]) for s_ in SOLVERS]:
        out = attempt(ws, sp, rain, pet, hy, solver)
        if out is not None:
            return "OK", solver["name"], *out, time.time() - t0, hy
    return "FAILED", "", None, None, time.time() - t0, False


def attempt(ws, sp, rain, pet, hy, solver):
    """One HYDRUS run; (h, theta) over the 3 output years, or None if it timed out or did not converge."""
    try:
        rc = run_hydrus(ws, sp, rain, pet, hy, solver)
    except subprocess.TimeoutExpired:
        return None
    err = os.path.join(ws, "Error.msg")
    if rc != 0 or (os.path.exists(err) and os.path.getsize(err) > 0) or not os.path.exists(os.path.join(ws, "Obs_Node.out")):
        return None
    obs = read_obs(ws)
    if obs is None:
        return None
    t, h, th = obs
    keep = (t > H_YEAR + 0.5) & (np.abs(t - np.round(t)) < 1e-6)
    if keep.sum() != N_OUT or abs(t[-1] - N_RUN) > 1e-6:
        return None
    return h[keep], th[keep]


# ---------------------------------------------------------------- sensor layer
def noise_params(s, nr, d):
    b = 20 if d <= 20 else 40 if d <= 40 else 60  # Pukrongta TRAIN depths 20/40/60 cm; deeper sensors take 60 cm
    lerp = lambda key, u: nr[f"{key}_{b}"][0] + u * (nr[f"{key}_{b}"][1] - nr[f"{key}_{b}"][0])  # noqa: E731
    return lerp("phi", s["u_phi"]), lerp("sigma", s["u_sigma"]), lerp("glitch_p", s["u_gp"]), lerp("glitch_excess", s["u_gx"])


def vwc_noise(n, rng, phi, sigma, gp, gx):
    """Pukrongta AR(1) + glitch noise (src/iot/simulator/sensor.py, 10-min bins, soil % points) seen hourly:
    AR(1) sampled every 6th bin (phi^6, same stationary sd); glitch hour with prob 1 - (1 - p)^6, 1 h long.
    % points -> m3/m3 (x 0.01). shortcut: 1-h glitches, upgrade if glitch duration matters."""
    from src.iot.simulator.sensor import ar1
    ph = phi ** 6
    sd = sigma / np.sqrt(max(1 - phi ** 2, 1e-6))
    e = ar1(n, rng, ph, sd * np.sqrt(max(1 - ph ** 2, 1e-12)))
    g = rng.random(n) < 1 - (1 - gp) ** 6
    mag = (GLITCH_MIN_PCT + rng.exponential(gx, n)) * np.where(rng.random(n) < 0.5, -1.0, 1.0)
    return 0.01 * (e + np.where(g, mag, 0.0))


def sensor_layer(sp, theta, psi_true, nr):
    """Long frame (6 depths x N_OUT hours) with every error component in its own column."""
    t_yr = np.arange(1, N_OUT + 1) / H_YEAR
    out = []
    for j, s in enumerate(sp["sensors"]):
        rng = np.random.default_rng([17, sp["col"], j])
        th = theta[:, j]
        e_noise = vwc_noise(N_OUT, rng, *noise_params(s, nr, s["depth_cm"]))
        e_gain = (s["gain"] - 1.0) * th
        e_off = np.full(N_OUT, s["offset"])
        e_drift = s["drift_per_yr"] * t_yr
        p = psi_true[:, j]
        if s["sensor_type"] == 1:  # MPS: 5 % noise, wet end reads -9 kPa, below -500 kPa no reading
            pn = rng.normal(0, 1, N_OUT) * MPS_REL * np.abs(p)
            raw = p + pn
            obs = np.where(raw < MPS_RANGE[0], np.nan, np.minimum(raw, MPS_RANGE[1]))
        else:  # tensiometer: 0.5 kPa noise, no reading below -85 kPa (cavitation), positive capped at 0
            pn = rng.normal(0, TENS_SD, N_OUT)
            raw = p + pn
            obs = np.where(raw < TENS_RANGE[0], np.nan, np.minimum(raw, TENS_RANGE[1]))
        out.append(pd.DataFrame({
            "hour": np.arange(1, N_OUT + 1, dtype=np.int32), "depth_cm": np.int16(s["depth_cm"]),
            "theta_true": th.astype(np.float32), "psi_true_kPa": p.astype(np.float32),
            "e_offset": e_off.astype(np.float32), "e_gain": e_gain.astype(np.float32),
            "e_drift": e_drift.astype(np.float32), "e_noise": e_noise.astype(np.float32),
            "vwc_obs": (th + e_off + e_gain + e_drift + e_noise).astype(np.float32),
            "psi_noise_kPa": pn.astype(np.float32),
            "target_kPa": np.clip(obs, *TARGET).astype(np.float32),
            "sensor_type": np.int8(s["sensor_type"])}))
    return pd.concat(out, ignore_index=True)


# ---------------------------------------------------------------- one column (worker)
_W = {}


def _init(sim_dir):
    import pickle
    with open(Path(sim_dir) / "_sources.pkl", "rb") as f:
        _W.update(pickle.load(f))
    from src.iot.simulator.params import load_simulator_config
    _W["nr"] = load_simulator_config()["noise_ranges"]


def run_column(sp, out_dir, ws_root, twin):
    rain, pet, times = forcing(sp, _W["sources"], _W["gpm"])
    ws = os.path.join(ws_root, f"col_{sp['col']:04d}")
    st, solver, h, th, sec, hy = simulate(ws, sp, rain, pet, sp["hyst"])
    info = {"col": sp["col"], "status": st, "solver": solver, "seconds": sec, "hyst_drawn": sp["hyst"], "hyst_used": hy,
            "twin_status": "", "twin_seconds": 0.0,
            "rain_t0_utc": str(times[0]), "rain_total_mm_out": float(rain[H_YEAR:].sum())}
    if st != "OK":
        return info  # work folder kept for diagnosis (results/ is gitignored)
    df = sensor_layer(sp, th, h * KPA_PER_CM, _W["nr"])
    df.insert(0, "col", np.int16(sp["col"]))
    df["hyst"] = hy
    df["rain_mm"] = np.tile(rain[H_YEAR:], len(DEPTHS)).astype(np.float32)
    df["pet_mm"] = np.tile(pet[H_YEAR:], len(DEPTHS)).astype(np.float32)
    df["theta_nohyst"] = np.float32(np.nan)
    df["psi_nohyst_kPa"] = np.float32(np.nan)
    shutil.rmtree(ws, ignore_errors=True)
    if twin and hy:
        st2, _, h2, th2, sec2, _ = simulate(ws + "_twin", sp, rain, pet, False)
        info.update(twin_status=st2, twin_seconds=sec2)
        if st2 == "OK":
            df["theta_nohyst"] = th2.T.reshape(-1).astype(np.float32)
            df["psi_nohyst_kPa"] = (h2 * KPA_PER_CM).T.reshape(-1).astype(np.float32)
            shutil.rmtree(ws + "_twin", ignore_errors=True)
    df["provenance"] = pd.Categorical([PROV] * len(df))
    p = Path(out_dir) / f"col_{sp['col']:04d}.parquet"
    tmp = p.with_suffix(".parquet.tmp")
    df.to_parquet(tmp, index=False, compression="zstd")
    os.replace(tmp, p)  # atomic: a shutdown never leaves a half-written column
    info.update(path=p.as_posix(), sha256=sha256(p))
    return info


# ---------------------------------------------------------------- checkpoint (resume after a shutdown)
def save_checkpoint(sim, info):
    d = sim / "_runs"
    d.mkdir(exist_ok=True)
    tmp = d / f"col_{info['col']:04d}.json.tmp"
    tmp.write_text(json.dumps(info, default=str), encoding="utf-8")
    os.replace(tmp, d / f"col_{info['col']:04d}.json")


def load_checkpoint(sim):
    """{col: info} of finished columns: one JSON per column in sim/_runs/ (OK or FAILED). A complete parquet without a
    JSON (written before checkpoints existed) is recovered as OK with solver 'recovered'. Anything else is rerun; every
    draw is seeded per column, so a rerun gives the same result."""
    import pyarrow.parquet as pq
    out = {}
    for f in sorted((sim / "_runs").glob("col_*.json")):
        info = json.loads(f.read_text(encoding="utf-8"))
        if info["status"] != "OK" or (Path(info["path"]).exists() and sha256(info["path"]) == info["sha256"]):
            out[int(info["col"])] = info
    for p in sorted(sim.glob("col_*.parquet")):
        c = int(p.stem.split("_")[1])
        if c in out:
            continue
        try:
            if pq.read_metadata(p).num_rows != len(DEPTHS) * N_OUT:
                continue
            t = pq.read_table(p, columns=["hyst", "theta_nohyst"]).to_pandas()
        except Exception:
            continue  # unreadable (interrupted write): rerun
        info = {"col": c, "status": "OK", "solver": "recovered", "seconds": np.nan, "hyst_drawn": np.nan,
                "hyst_used": bool(t.hyst.iat[0]), "twin_status": "OK" if t.theta_nohyst.notna().any() else "",
                "twin_seconds": np.nan, "rain_t0_utc": "", "rain_total_mm_out": np.nan, "path": p.as_posix(), "sha256": sha256(p)}
        save_checkpoint(sim, info)
        out[c] = info
    ws = Path("results/pwp3_1/hydrus_ws") / sim.name
    for d in sorted(ws.glob("col_[0-9][0-9][0-9][0-9]")):  # failed for good: every attempt rebuilds its folder first,
        c = int(d.name.split("_")[1])                       # so Error.msg is only left by the last, failed attempt
        e = d / "Error.msg"
        if c not in out and e.exists() and e.stat().st_size > 0 and not (sim / f"{d.name}.parquet").exists():
            info = {"col": c, "status": "FAILED", "solver": "recovered", "seconds": np.nan, "hyst_drawn": np.nan,
                    "hyst_used": False, "twin_status": "", "twin_seconds": np.nan, "rain_t0_utc": "", "rain_total_mm_out": np.nan}
            save_checkpoint(sim, info)
            out[c] = info
    return out


# ---------------------------------------------------------------- main
def hydrus_version(exe):
    with open(exe, "rb") as f:
        m = re.search(rb"version\s+(\d+\.\d+)", f.read())
    return m.group(1).decode() if m else "unknown"


def flat_spec(sp, split):
    r = {"col": sp["col"], "split": split, "layered": sp["layered"], "boundary_cm": sp["boundary_cm"], "hyst": sp["hyst"],
         "rain_source": sp["rain_source"], "rain_start_idx": sp["rain_start"], "rain_scale": sp["rain_scale"],
         "pet_mean_mm_day": sp["pet_mean_mm_day"]}
    for k, L in (("top", sp["top"]), ("bot", sp["bot"] or {})):
        for f in ("cls", "thr", "ths", "alpha", "n", "Ks_cm_day"):
            r[f"{k}_{f}"] = L.get(f, np.nan if f != "cls" else "")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1200)
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    n = 24 if a.pilot else a.n
    assert n % 12 == 0 and (a.pilot or n >= 600), "n must be a multiple of 12 and >= 600 (plan floor)"
    sim = Path("results/pwp3_1") / ("sim_pilot" if a.pilot else "sim")
    ws_root = Path("results/pwp3_1/hydrus_ws") / sim.name
    sim.mkdir(parents=True, exist_ok=True)
    ws_root.mkdir(parents=True, exist_ok=True)
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    check_table()
    hashes = check_rain_hashes()
    sources, gpm = rain_sources()
    n_starts = {k: len(window_starts(v)) for k, v in sources.items()}
    sources = {k: v for k, v in sources.items() if n_starts[k] > 0}
    n_starts["GPM|YenBai_001"] = len(gpm_starts(gpm))
    import pickle
    with open(sim / "_sources.pkl", "wb") as f:
        pickle.dump({"sources": sources, "gpm": gpm}, f)
    hold = holdout(n)
    specs = [spec(c, n, sorted(sources), n_starts) for c in range(n)]
    pd.DataFrame([flat_spec(s, "holdout" if s["col"] in hold else "train") for s in specs]).to_csv(
        sim / "pwp3_1_sim_columns.csv", index=False, lineterminator="\n")
    pd.DataFrame([{"col": s["col"], **x} for s in specs for x in s["sensors"]]).to_csv(
        sim / "pwp3_1_sim_sensors.csv", index=False, lineterminator="\n")
    t0 = time.time()
    done = load_checkpoint(sim)
    for c, info in done.items():
        info["hyst_drawn"] = specs[c]["hyst"]
    infos, todo, restarts = list(done.values()), [s for s in specs if s["col"] not in done], 0
    print(f"checkpoint: {len(done)} columns already done, {len(todo)} to run", flush=True)
    from concurrent.futures.process import BrokenProcessPool
    while todo:  # a worker killed by the OS (low free RAM) breaks the pool: restart it for the unfinished columns
        try:
            with ProcessPoolExecutor(a.workers, initializer=_init, initargs=(str(sim),)) as ex:
                futs = {ex.submit(run_column, s, str(sim), str(ws_root), s["col"] in hold): s["col"] for s in todo}
                for fu in as_completed(futs):
                    infos.append(fu.result())
                    save_checkpoint(sim, infos[-1])
                    todo = [s for s in todo if s["col"] != futs[fu]]
                    if len(infos) % 24 == 0 or len(infos) == n:
                        print(dt.datetime.now().strftime("%H:%M:%S"), f"{len(infos)}/{n} columns, {time.time() - t0:.0f} s",
                              flush=True)
        except BrokenProcessPool:
            restarts += 1
            print(f"process pool broken ({restarts}); {len(todo)} columns left", flush=True)
            if restarts > 20:
                raise
    wall = time.time() - t0
    inf = pd.DataFrame(infos).sort_values("col")
    inf.to_csv(sim / "pwp3_1_sim_runs.csv", index=False, lineterminator="\n")
    import phydrus
    cpu = float(np.nansum(inf.seconds) + np.nansum(inf.twin_seconds))
    man = {"milestone": "pwp3_1", "provenance": PROV, "role": "simulation pretraining corpus (code checks only, not evidence)",
           "started_utc": started, "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "n_columns": n,
           "n_ok": int((inf.status == "OK").sum()), "n_failed": int((inf.status != "OK").sum()),
           "n_hyst_drawn": int(inf.hyst_drawn.sum()), "n_hyst_used": int((inf.hyst_used & (inf.status == "OK")).sum()),
           "failed_cols": inf[inf.status != "OK"].col.tolist(),
           "solver_counts": inf[inf.status == "OK"].solver.value_counts().to_dict(), "n_twins": int((inf.twin_status != "").sum()),
           "n_twin_failed": int(((inf.twin_status != "") & (inf.twin_status != "OK")).sum()),
           "wall_seconds": wall, "cpu_seconds_hydrus": cpu, "workers": a.workers, "n_from_checkpoint": len(done),
           # after a resume, wall/cpu cover only this run (recovered columns have no seconds): no estimate
           "seconds_per_column_wall": None if done else wall / n,
           "estimate_1200_columns_hours": None if done else wall / n * 1200 / 3600,
           "estimate_1200_columns_hours_throughput": None if done else cpu / a.workers / n * 1200 / 3600,
           "seed_rule": "column c: default_rng([17, c]); noise: default_rng([17, c, j]); holdout: default_rng(17).permutation(n)[:n//5]",
           "holdout_cols": sorted(hold), "hydrus": {"executable": EXE, "sha256": sha256(EXE),
           "computational_module_version": hydrus_version(EXE), "phydrus_version": phydrus.__version__},
           "solvers": SOLVERS, "column_cm": COLUMN_CM, "dx_cm": DX_CM, "obs_depths_cm": DEPTHS, "hours_out": N_OUT,
           "spinup_hours": H_YEAR, "rain_sources": {k: {"n_window_starts": n_starts[k]} for k in sorted(n_starts)},
           "rain_input_sha256": hashes, "gpm": "YenBai_001 via src/iot/simulator/rain.load_gpm (LF SHA256 vs config/simulator_v1.yaml)",
           "noise_ranges": "config/simulator_v1.yaml noise_ranges (Pukrongta TRAIN, m12_7), sha256 " + sha256("config/simulator_v1.yaml"),
           "python": sys.version, "platform": platform.platform(),
           "packages": {p: metadata.version(p) for p in ("numpy", "pandas", "pyarrow", "phydrus")},
           "files": {r.path: r.sha256 for r in inf.itertuples() if isinstance(getattr(r, "path", None), str)}}
    for f in ("pwp3_1_sim_columns.csv", "pwp3_1_sim_sensors.csv", "pwp3_1_sim_runs.csv"):
        man["files"][(sim / f).as_posix()] = sha256(sim / f)
    (sim / "pwp3_1_sim_manifest.json").write_text(json.dumps(man, indent=2, default=str) + "\n", encoding="utf-8", newline="\n")
    (sim / "_sources.pkl").unlink()
    print(json.dumps({k: man[k] for k in ("n_ok", "n_failed", "n_hyst_drawn", "n_hyst_used", "solver_counts", "wall_seconds",
                                          "estimate_1200_columns_hours", "failed_cols")}))


if __name__ == "__main__":
    main()
