"""Rain input of the m13_1 simulator: the m12_7 Markov rain and GPM IMERG daily rain split into 10-min bins.

Ported from experiments/iot/m12/run_m12_7_forecast_warning.py (Markov block of simulate_node) and
run_m12_10_vn_rain.py (storm_cdf, split_rain, window_rain, the GPM SHA256 check, the season window rule).
GPM rain: HISTORICAL_REMOTE_SENSING (GPM IMERG daily, satelite_data/data/gpm_imerg_csv); the node built on it is
SIMULATED_SENSOR. A storm start hour U[0, 24) is drawn from rng(20000 + seed) for every day of the window, dry days
included, so the draws do not depend on the rain.
"""
import hashlib
import math
from functools import lru_cache

import numpy as np
import pandas as pd

from src.iot.simulator.params import load_simulator_config

BINS_PER_DAY = 144
R_MIN = 0.1  # mm/day below which a day is dry
T_MIN_H, T_MAX_H = 1 / 6, 24.0
WINDOW_SEED, START_SEED = 10000, 20000
MAX_OFFSET_DAYS = 93  # window inside 1 May - 30 Sep (153 days, 60-day window)
SPLITS = ("triangle", "uniform24h", "block")
RS_GPM, RS_MARKOV = "HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily", "SIMULATED:markov_m12_7"
GPM_COLUMNS = ["rainfall_mm", "max_rainfall_intensity_mm_hr"]


# ----------------------------------------------------------------------------- Markov rain (m12_7)
def markov_draws(p, rng, n):
    """The three Markov draws of m12_7, in order: u (n), initial state, gamma depths (n). Always drawn, so every later
    draw of a node is the same with Markov or GPM rain (m12_10 D6)."""
    u = rng.random(n)
    w = bool(rng.random() < p["rain_frac"])
    depth = rng.gamma(p["rain_gamma_shape"], p["rain_mean_mm"] / p["rain_gamma_shape"], n)
    return u, w, depth


def markov_rain(p, draws):
    """Two-state Markov chain per bin, gamma depth on wet bins (mm per 10-min bin)."""
    u, w, depth = draws
    n = len(u)
    p_dw = 1.0 / p["storm_len_bins"]
    p_wd = p["rain_frac"] * p_dw / (1 - p["rain_frac"])
    wet = np.empty(n, dtype=bool)
    for t in range(n):
        wet[t] = w
        w = (u[t] >= p_dw) if w else (u[t] < p_wd)
    return np.where(wet, depth, 0.0)


# ----------------------------------------------------------------------------- GPM rain (m12_10)
def sha256_lf(path):
    """SHA256 of the LF-normalized file content (= git blob content, m12_10 D1)."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


@lru_cache(maxsize=8)
def load_gpm(site, config_path=None):
    """Daily GPM of one site, every file listed in config/simulator_v1.yaml, each checked against its LF SHA256."""
    cfg = load_simulator_config(config_path) if config_path else load_simulator_config()
    parts = []
    for f in cfg["gpm"]["files"][site]:
        got = sha256_lf(f["path"])
        if got != f["sha256_lf"]:
            raise ValueError(f"GPM file {f['path']}: SHA256 {got} != {f['sha256_lf']}")
        df = pd.read_csv(f["path"], parse_dates=["date"])
        parts.append(df.set_index("date")[GPM_COLUMNS])
    g = pd.concat(parts).sort_index()
    if not g.index.is_unique:
        raise ValueError(f"GPM files of {site} overlap")
    return g


def window_start(seed, year):
    """m12_10 window rule: start = 1 May + offset, offset from rng(10000 + seed).integers(0, 94) days."""
    off = int(np.random.default_rng(WINDOW_SEED + seed).integers(0, MAX_OFFSET_DAYS + 1))
    return pd.Timestamp(year=year, month=5, day=1) + pd.Timedelta(days=off), off


def storm_cdf(u, kind):
    u = np.clip(u, 0.0, 1.0)
    if kind == "block":
        return u
    return np.where(u <= 0.5, 2 * u ** 2, 1 - 2 * (1 - u) ** 2)  # symmetric triangle


def split_rain(R, I, s, kind, n):
    """Daily rain R (mm), max intensity I (mm/h), start hours s (U[0, 24)) -> mm per 10-min bin over n bins.
    Returns (rain, dropped_mm, storm_sum_errors)."""
    rain = np.zeros(n)
    dropped, errs = 0.0, []
    for d in range(len(R)):
        r = float(R[d])
        if not r >= R_MIN:
            continue
        if kind == "uniform24h":
            rain[d * 144:(d + 1) * 144] += r / 144
            errs.append(abs(r / 144 * 144 - r))
            continue
        i_max = float(I[d])
        if kind == "triangle":
            T = 2 * r / i_max if i_max > 0 else T_MAX_H
        else:
            T = r / i_max if i_max > 0 else T_MAX_H
        T = min(max(T, T_MIN_H), T_MAX_H)
        a = 24.0 * d + float(s[d])
        k0, k1 = int(math.floor(a * 6)), int(math.ceil((a + T) * 6))
        edges = np.arange(k0, k1 + 1) / 6.0
        amt = r * np.diff(storm_cdf((edges - a) / T, kind))
        amt *= r / amt.sum()
        errs.append(abs(amt.sum() - r))
        idx = np.arange(k0, k1)
        keep = idx < n
        rain[idx[keep]] += amt[keep]
        dropped += float(amt[~keep].sum())
    return rain, dropped, errs


def gpm_rain(site, start, n_days, seed, kind="triangle", gpm=None):
    """10-min rain of the window [start, start + n_days - 1] at a GPM point (m12_10 window_rain).
    Returns (rain_mm, info)."""
    if kind not in SPLITS:
        raise ValueError(f"split {kind!r} not in {SPLITS}")
    g = load_gpm(site) if gpm is None else gpm
    start = pd.Timestamp(start)
    df = g.loc[start:start + pd.Timedelta(days=n_days - 1)]
    if len(df) != n_days or df.isna().any().any():
        raise ValueError(f"GPM {site} {start.date()} + {n_days} d: {len(df)} days or NaN")
    s = np.random.default_rng(START_SEED + seed).uniform(0, 24, n_days)
    rain, dropped, errs = split_rain(df["rainfall_mm"].to_numpy(), df["max_rainfall_intensity_mm_hr"].to_numpy(), s,
                                     kind, n_days * BINS_PER_DAY)
    R = df["rainfall_mm"].to_numpy()
    return rain, {"rain_total_mm": float(R[R >= R_MIN].sum()), "n_rain_days": int((R >= R_MIN).sum()),
                  "dropped_mm": dropped, "max_storm_sum_err": max(errs) if errs else 0.0}
