"""Sensor model of the m13_1 simulator: offsets and reinstalls, AR(1) noise with glitches (m12_7 D19), stuck-at-100,
spurious zeros, Gilbert-Elliott packet loss, outages and start-up zeros, with the m12_2 labels.

Ported from experiments/iot/m12/run_m12_10_vn_rain.py (sensor block of simulate_node_vn, a copy of m12_7
simulate_node) and run_m12_7_forecast_warning.py (ge_lost, ar1, rain_ext). draw() makes every draw on the full window,
in the m12_7 order, so the draws do not depend on t_f; apply() truncates at failure. Noise ranges come from the TRAIN
half of the Pukrongta nodes (THIRD_PARTY_SENSOR, m12_7 D6); every output here is SIMULATED_SENSOR.
"""
import math
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
import pandas as pd

from src.iot.simulator.params import DEPTHS, SIM_RANGES

GLITCH_MIN = 3  # |difference| >= 3 points = glitch (excursion, labelled CLEAN as in the real data)
SESSION_GAP = 6  # bins: start-up zeros after gaps of >= 6 bins (> 1 h) and at the first bin (m12_2 session rule)
LABELS = ("CLEAN", "AMBIGUOUS_100", "FAULT_ZERO", "FAULT_STARTUP", "FAULT_GAP")


def ge_lost(n, rng, pi_bad, burst):
    """Gilbert-Elliott: loss in Bad state, none in Good; starts in the stationary distribution."""
    p_bg = 1.0 / burst
    p_gb = pi_bad * p_bg / (1 - pi_bad)
    u = rng.random(n)
    lost = np.empty(n, dtype=bool)
    bad = bool(rng.random() < pi_bad)
    for t in range(n):
        lost[t] = bad
        bad = (u[t] >= p_bg) if bad else (u[t] < p_gb)
    return lost


def ar1(n, rng, phi, sigma, z=None):
    z = rng.standard_normal(n) if z is None else z
    e = np.empty(n)
    e[0] = z[0] * sigma / math.sqrt(max(1 - phi ** 2, 1e-6))
    for t in range(1, n):
        e[t] = phi * e[t - 1] + sigma * z[t]
    return e


def rain_ext(rbin):
    """m12_2 definition: rain in the bin or the hour before."""
    return pd.Series(rbin > 0).astype(int).rolling(7, min_periods=1).max().astype(bool).to_numpy()


@dataclass
class SensorDraws:
    """Every random draw of the sensor layer of one node, on the full window (n bins)."""
    offsets: np.ndarray            # (n, 3) offset0 plus reinstall jumps
    reinstalls: str                # "t0:j20/j40/j60;..."
    noise: np.ndarray              # (n, 3) AR(1) plus glitch excursions
    stuck: List[Tuple[int, int]]   # (start, length) stuck-at-100 runs at 20 cm
    zero: np.ndarray               # (n, 3) spurious zeros
    lost: np.ndarray               # (n,) packet lost (Gilbert-Elliott and outages)
    outages: str
    tilt_noise: np.ndarray
    temp_ar: np.ndarray
    rh_ar: np.ndarray
    startup_draw: np.ndarray
    startup_len: np.ndarray


def draw(p, rng, n, nr):
    """All sensor draws, in the m12_7 order: reinstalls, noise and glitches per depth, stuck-at-100, zeros, packet
    loss, outages, tilt noise, temperature and humidity AR(1), start-up zeros. Writes reinstalls, stuck100 and
    outages to p as m12_7 does."""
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
    noise = np.empty((n, 3))
    for j, d in enumerate(DEPTHS):
        g = rng.random(n) < p[f"glitch_p_{d}"]
        mag = GLITCH_MIN + rng.exponential(p[f"glitch_excess_{d}"], n)
        sign = np.where(rng.random(n) < 0.5, -1.0, 1.0)
        dur = rng.geometric(1.0 / nr["glitch_mean_len"], n)  # m12_7 D19: excursion length (bins)
        gl = np.zeros(n)
        for t in np.flatnonzero(g):
            gl[t:t + dur[t]] += sign[t] * mag[t]
        noise[:, j] = ar1(n, rng, p[f"noise_phi_{d}"], p[f"noise_sigma_{d}"]) + gl
    n_st = int(rng.integers(R["n_stuck100_20cm"][0], R["n_stuck100_20cm"][1] + 1))
    stuck = []
    for _ in range(n_st):
        L = int(rng.integers(R["stuck100_len_bins"][0], R["stuck100_len_bins"][1] + 1))
        s = int(rng.integers(0, n - L))
        stuck.append((s, L))
    p["stuck100"] = ";".join(f"{s}:{L}" for s, L in stuck)
    zero = rng.random((n, 3)) < R["p_zero"]
    lost = ge_lost(n, rng, p["loss_pi_bad"], p["loss_burst_bins"])
    n_out = int(rng.integers(R["n_outage"][0], R["n_outage"][1] + 1))
    outs = []
    for _ in range(n_out):
        L = int(rng.integers(R["outage_len_bins"][0], R["outage_len_bins"][1] + 1))
        s = int(rng.integers(0, n - L))
        lost[s:s + L] = True
        outs.append(f"{s}:{L}")
    p["outages"] = ";".join(outs)
    tilt_noise = ar1(n, rng, p["tilt_noise_phi"], p["tilt_noise_sigma"])
    t_ar = ar1(n, rng, R["temp_ar_phi"], R["temp_ar_sigma"])
    h_ar = ar1(n, rng, R["rh_ar_phi"], R["rh_ar_sigma"])
    su_draw = rng.random(n)
    su_len = rng.integers(R["startup_zero_bins"][0], R["startup_zero_bins"][1] + 1, n)
    p.update(n_reinstall=n_re, n_stuck100=n_st, n_outage=n_out)
    return SensorDraws(offs, p["reinstalls"], noise, stuck, zero, lost, p["outages"], tilt_noise, t_ar, h_ar, su_draw,
                       su_len)


def apply(dr, p, theta, Dv, rain_mm, local_h):
    """Measured series up to failure (m = len(theta)): X (soil %, 3 depths), labels, raindrop, tilt (deg),
    temperature, humidity; lost bins are NaN."""
    R = SIM_RANGES
    raindrop_val = np.clip(np.rint(5 + 20 * rain_mm), 1, 100)
    m = len(theta)
    sl = slice(0, m)
    X = np.clip(np.rint(theta + dr.offsets[sl] + dr.noise[sl]), 0, 100)
    for s, L in dr.stuck:
        X[s:min(s + L, m), 0] = 100.0
    X[dr.zero[sl]] = 0.0
    lost_m = dr.lost[sl]
    sess = np.zeros(m, dtype=bool)
    run = SESSION_GAP
    for t in range(m):
        if lost_m[t]:
            run += 1
            continue
        sess[t] = run >= SESSION_GAP
        run = 0
    for t in np.flatnonzero(sess):
        if dr.startup_draw[t] < R["p_startup_zero"]:
            e = min(t + int(dr.startup_len[t]), m)
            X[t:e][~lost_m[t:e]] = 0.0
    X[lost_m] = np.nan
    # labels with m12_2 rules (m12_7 D5)
    sess_start = np.maximum.accumulate(np.where(sess, np.arange(m), 0))
    startup = (np.arange(m) - sess_start) < SESSION_GAP
    labs = np.full((m, 3), "CLEAN", dtype=object)
    labs[X == 100] = "AMBIGUOUS_100"
    labs[(X == 0) & ~startup[:, None]] = "FAULT_ZERO"
    labs[(X == 0) & startup[:, None]] = "FAULT_STARTUP"
    labs[np.isnan(X)] = "FAULT_GAP"
    raindrop = np.where(rain_mm[sl] > 0, raindrop_val[sl], 0.0)
    raindrop[lost_m] = np.nan
    tilt = np.round(p["tilt0_deg"] + p["def_c_deg_per_mm"] * Dv + dr.tilt_noise[sl], 2)
    tilt[lost_m] = np.nan
    rext = rain_ext((rain_mm[sl] > 0).astype(float)).astype(float)
    hh = local_h[sl]
    temp = np.rint(p["temp_mean"] + p["temp_amp"] * np.sin(2 * np.pi * (hh - 9) / 24) - 1.5 * rext + dr.temp_ar[sl])
    rh = np.clip(np.rint(p["rh_mean"] - p["rh_amp"] * np.sin(2 * np.pi * (hh - 9) / 24) + p["rh_rain_boost"] * rext
                         + dr.rh_ar[sl]), 0, 100)
    temp[lost_m] = np.nan
    rh[lost_m] = np.nan
    return {"X": X, "labs": labs, "raindrop": raindrop, "tilt": tilt, "temp": temp, "rh": rh, "lost": lost_m}
