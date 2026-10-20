"""m12_7: ML soil-moisture forecasting for early warning on a slope IoT node; simulation plus Pukrongta LoRaWAN data.

Plan: artifacts/decisions/m12_7_plan.md; deviations: artifacts/decisions/m12_7_deviations.md.
Data loading, labels L1-L4 and the 10-min grid are reused from run_m12_2_pukrongta_qc_eval.py; the rule layer R0
and per-bin rain from run_m12_3_racd.py. Virtual nodes and their failures are SIMULATED_SENSOR (failures are not
HISTORICAL_EVENT); Pukrongta is THIRD_PARTY_SENSOR (Pukrongta et al., CC BY 4.0).

Run from the repo root:
    python experiments/iot/m12/run_m12_7_forecast_warning.py --stage dev   # dev seeds 9000+i, prints only (D3)
    python experiments/iot/m12/run_m12_7_forecast_warning.py --stage sim   # generate, G2, failure rate, gate R
    python experiments/iot/m12/run_m12_7_forecast_warning.py --stage full  # everything
    python experiments/iot/m12/run_m12_7_forecast_warning.py --stage devfull --out <scratch dir>
        # pipeline test: dev seeds, real TEST half untouched (TRAIN half split 70/30), no mirroring
Writes results/m12_7/. Experimental prototype; no operational claim. Warning lead times, detection rates and false
alarms are measured on simulated scenarios only; only evaluation A uses measured data.
"""
import argparse
import json
import math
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
from sklearn.ensemble import HistGradientBoostingRegressor

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_2_pukrongta_qc_eval as tb  # noqa: E402  (test bench)
import run_m12_3_racd as racd  # noqa: E402  (R0 rule layer, per-bin rain)

OUT = "results/m12_7"
P = "m12_7_"
PLAN = "artifacts/decisions/m12_7_plan.md"
DEV = "artifacts/decisions/m12_7_deviations.md"
BASE = "739a161"  # plan section 0
SOIL = tb.SOIL
SEEDS = tb.SEEDS
PROV_SIM, PROV_REAL = "SIMULATED_SENSOR", "THIRD_PARTY_SENSOR"
HORIZONS = {"3h": 18, "6h": 36}
LAGS = (1, 6, 18)  # 10 min, 1 h, 3 h
RAIN_WIN = (6, 36, 144)  # 1 h, 6 h, 24 h
CAP = 144  # since-rain-onset cap
HGB = dict(max_iter=300, learning_rate=0.05, random_state=17)
N_BINS = 60 * 144
SIM_START = pd.Timestamp("2025-01-01 00:00", tz="UTC")
LOCAL_UTC_OFFSET_H = 7  # diurnal forcing in local solar time (Pukrongta: Asia/Bangkok, D3)
GROUPS = [("TRAIN", 0, 24), ("VAL", 24, 32), ("TEST_IN", 32, 40), ("TEST_OUT", 40, 48)]
N_NODES = 48
SEED_BASE, DEV_SEED_BASE = 3000, 9000
WIN = 432  # detection window 72 h
EP_GAP = 36  # an episode ends after 6 h without alarm
TILT_LAG = 144  # 24 h
FA_MAX = 0.5  # false alarms per 30 days (VAL constraint)
THETA_GRID = np.arange(0, 101, dtype=float)
TAU_GRID = np.round(np.arange(1, 101) * 0.05, 2)
DETECTORS = ["W1", "W2", "W2b", "W3"]
LOSS_GE = {"p_bg": 1 / 3, "p_gb": 1 / 12}  # D12: mean burst 3 packets, stationary loss 0.2

SIM_ROUND = 1
SIM_RANGES = {
    "rain_frac": (0.01, 0.15),
    "storm_len_bins": (24, 96),
    "rain_gamma_shape": (0.5, 1.5),
    "rain_mean_mm": (0.3, 1.5),
    "rain_scale_test_out": 1.5,
    "layer_mm": 100.0,
    "theta_r": (2, 10),
    "fc": (20, 65),
    "sat_minus_fc": (10, 30),
    "sat_max": 98.0,
    "theta0_below_fc": (0, 10),
    "k_drain": (0.005, 0.05),
    "k_drain_test_out_slow": (0.001, 0.004),
    "k_drain_test_out_fast": (0.06, 0.1),
    "k_deep": (0.0005, 0.005),
    "k_deep_test_out_slow": (0.0001, 0.0004),
    "k_deep_test_out_fast": (0.006, 0.012),
    "et_max_mm": (0.02, 0.08),
    "offset0": (-10, 10),
    "n_reinstall": (0, 3),
    "reinstall_jump": (-40, 40),
    "n_stuck100_20cm": (0, 3),
    "stuck100_len_bins": (36, 432),
    "loss_pi_bad": (0.02, 0.12),
    "loss_burst_bins": (2, 8),
    "n_outage": (0, 1),
    "outage_len_bins": (144, 432),
    "p_startup_zero": 0.5,
    "startup_zero_bins": (1, 3),
    "p_zero": 0.0005,
    "temp_mean": (24, 30), "temp_amp": (4, 8), "temp_ar_phi": 0.95, "temp_ar_sigma": 0.3,
    "rh_mean": (65, 80), "rh_amp": (8, 15), "rh_rain_boost": (5, 15), "rh_ar_phi": 0.95, "rh_ar_sigma": 1.0,
    "def_A_log10": (-4.0, -2.0),
    "def_n": (1.0, 2.0),
    "def_D0_mm": (5, 20),
    "def_Dfail_over_D0": (5, 10),
    "def_c_deg_per_mm": (0.01, 0.05),
    "def_delta": (1.5, 7),
    "tilt0_deg": (-2, 2),
}
NOISE_PHI_GRID = np.r_[np.arange(0, 0.95, 0.05), 0.95, 0.98]  # D6 simulated method of moments
NOISE_SIGMA_GRID = np.geomspace(0.01, 3.0, 40)
NOISE_CAL_BINS, NOISE_CAL_OFFSETS, NOISE_CAL_SEED = 20000, 8, 0
NOISE_ACF_WEIGHT = 0.1  # the zero-difference fraction is matched first
GLITCH_MIN = 3  # |difference| >= 3 points = glitch (excursion, labelled CLEAN as in the real data)
GLITCH_RETURN_TOL, GLITCH_CENSOR = 1, 11  # D19: back within 1 point of the pre-jump level; censored after 11 bins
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


def group_of(i):
    return next(g for g, a, b in GROUPS if a <= i < b)


def ids(group):
    a, b = next((a, b) for g, a, b in GROUPS if g == group)
    return list(range(a, b))


# ----------------------------------------------------------------------------- shared node structure
def rain_ext(rbin):
    """m12_2 definition: rain in the bin or the hour before."""
    return pd.Series(rbin > 0).astype(int).rolling(7, min_periods=1).max().astype(bool).to_numpy()


def features(X, rbin, since, hs, hc):
    """D7: 3-depth differences over 10 min, 1 h, 3 h; rain bins in 1/6/24 h; since rain onset; hour. No levels."""
    n = len(X)
    cols = []
    for lag in LAGS:
        d = np.full((n, 3), np.nan)
        d[lag:] = X[lag:] - X[:-lag]
        cols.append(d)
    c = np.r_[0.0, np.cumsum(rbin)]
    idx = np.arange(n)
    for w in RAIN_WIN:
        cols.append((c[idx + 1] - c[np.maximum(0, idx + 1 - w)])[:, None])
    cols += [since[:, None], hs[:, None], hc[:, None]]
    return np.hstack(cols)


FEATURE_NAMES = ([f"d{lag}_{d}" for lag in LAGS for d in SOIL] + [f"rain_bins_{w}" for w in RAIN_WIN]
                 + ["since_rain_onset", "hour_sin", "hour_cos"])


def build_node(index, X, labs, raindrop):
    n = len(X)
    rbin = (np.nan_to_num(raindrop, nan=0.0) > 0).astype(float)
    rain = rain_ext(rbin)
    valid = (labs == "CLEAN").all(axis=1) & ~np.isnan(X).any(axis=1)  # m12_4 D1
    start = valid & ~np.r_[False, valid[:-1]]
    seg = np.where(valid, np.cumsum(start), -1)
    onset = rain & ~np.r_[False, rain[:-1]]
    last = np.maximum.accumulate(np.where(onset, np.arange(n), -1))
    since = np.where(last >= 0, np.minimum(np.arange(n) - last, CAP), CAP).astype(float)
    hour = np.asarray(index.hour + index.minute / 60, dtype=float)
    hs, hc = np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24)
    return dict(n=n, index=index, X=X, labs=labs, valid=valid, seg=seg, rbin=rbin, rain=rain, since=since, hs=hs, hc=hc,
                F=features(X, rbin, since, hs, hc))


def pair_t(nd, h, mask):
    """t with t-18 .. t+h all valid in one segment and inside mask (D7)."""
    n, seg = nd["n"], nd["seg"]
    t = np.arange(LAGS[-1], max(LAGS[-1], n - h))
    a, b = t - LAGS[-1], t + h
    ok = (seg[a] >= 0) & (seg[a] == seg[b]) & mask[a] & mask[b]
    return t[ok]


# ----------------------------------------------------------------------------- real data
def prepare_real(node, pipeline_test=False):
    """TRAIN = first 50 % of grid bins, TEST = the rest (m12_4). pipeline_test (stage devfull only): the real TEST
    half is not touched; the TRAIN half is split 70/30 into pseudo-TRAIN/pseudo-TEST to exercise the code."""
    df = tb.load_native(node)
    lab, transient, _ = tb.native_labels(df)
    g, gl, rain, _, _ = tb.to_grid(df, lab, transient)
    rb = racd.rain_bins(df, g.index).to_numpy()
    nd = build_node(g.index, g[SOIL].to_numpy(dtype=float), gl[SOIL].to_numpy(dtype=object), rb)
    assert np.array_equal(nd["rain"], rain), "rain definition differs from m12_2"
    n = nd["n"]
    idx = np.arange(n)
    nd.update(node=node, g=g, tilt=g["Rotation X"].to_numpy(dtype=float), train=idx < n // 2, test=idx >= n // 2)
    if pipeline_test:
        cut = int(0.7 * (n // 2))
        nd.update(train=idx < cut, test=(idx >= cut) & (idx < n // 2))
    return nd


def stable_windows(x, ok, min_len=36):
    """Non-overlapping 36-bin windows inside runs of ok of length >= min_len."""
    out = []
    edges = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))
    for a, b in zip(edges[::2], edges[1::2]):
        if b - a >= min_len:
            for s in range(a, b - min_len + 1, min_len):
                out.append(x[s:s + min_len])
    return out


def ar1_fit(windows):
    """Pooled AR(1) on linearly detrended windows (D6)."""
    num = den = 0.0
    res = []
    for w in windows:
        tt = np.arange(len(w))
        r = w - np.polyval(np.polyfit(tt, w, 1), tt)
        num += float(np.sum(r[1:] * r[:-1]))
        den += float(np.sum(r[:-1] ** 2))
        res.append(r)
    r = np.concatenate(res)
    phi = num / den if den > 0 else 0.0
    sigma = float(np.std(r) * math.sqrt(max(1 - phi ** 2, 0.0)))
    return phi, sigma, len(windows)


def tilt_stable_ok(tilt, mask):
    ok = ~np.isnan(tilt) & mask
    jump = np.r_[False, np.abs(np.diff(tilt)) > 1.0]
    return ok & ~jump


def diff_moments(windows):
    """Background moments on small differences (|d| < GLITCH_MIN): zero fraction and lag-1 ACF.
    Glitch moments on all differences: fraction with |d| >= GLITCH_MIN and their mean |d|."""
    d0, a1, a2 = [], [], []
    for w in windows:
        d = np.diff(w)
        d0.append(d)
        ok = (np.abs(d[1:]) < GLITCH_MIN) & (np.abs(d[:-1]) < GLITCH_MIN)
        a1.append(d[1:][ok])
        a2.append(d[:-1][ok])
    d0, a1, a2 = np.concatenate(d0), np.concatenate(a1), np.concatenate(a2)
    small = d0[np.abs(d0) < GLITCH_MIN]
    big = np.abs(d0[np.abs(d0) >= GLITCH_MIN])
    acf = float(np.corrcoef(a1, a2)[0, 1]) if np.std(a1) > 0 and np.std(a2) > 0 else 0.0
    return {"zero_frac_small": float(np.mean(small == 0)), "acf1_small": acf, "big_frac": float(len(big) / len(d0)),
            "big_mean": float(big.mean()) if len(big) else float(GLITCH_MIN)}


def glitch_durations(windows):
    """D19: bins until the level is back within GLITCH_RETURN_TOL of the pre-jump value, after a jump >= GLITCH_MIN.
    Only jumps with GLITCH_CENSOR + 1 bins of window after them; not back by then = right-censored."""
    obs, n_cens = [], 0
    for w in windows:
        d = np.diff(w)
        nxt = 0
        for b in np.flatnonzero(np.abs(d) >= GLITCH_MIN):
            if b < nxt or b + 1 + GLITCH_CENSOR >= len(w):
                continue
            seg = np.abs(w[b + 1:b + 2 + GLITCH_CENSOR] - w[b]) <= GLITCH_RETURN_TOL
            if seg.any():
                L = int(np.argmax(seg))
                obs.append(L)
                nxt = b + 1 + L
            else:
                n_cens += 1
                nxt = b + 1 + GLITCH_CENSOR
    return obs, n_cens


def noise_moment_table():
    """Rounded Gaussian AR(1) noise on a random level: (phi, sigma) -> background moments."""
    offs = (np.arange(NOISE_CAL_OFFSETS) + 0.5) / NOISE_CAL_OFFSETS
    z = np.random.default_rng(NOISE_CAL_SEED).standard_normal(NOISE_CAL_BINS)
    rows = []
    for phi in NOISE_PHI_GRID:
        e = ar1(NOISE_CAL_BINS, None, phi, 1.0, z=z)
        for sig in NOISE_SIGMA_GRID:
            mo = diff_moments([np.rint(o + sig * e) for o in offs])
            rows.append((float(phi), float(sig), mo["zero_frac_small"], mo["acf1_small"]))
    return rows


def estimate_noise(real):
    """D6: noise ranges from stable segments of the TRAIN half only.

    Soil: simulated method of moments on the 1 %-rounded data (zero-difference fraction and lag-1 ACF of differences).
    Tilt: AR(1) on linearly detrended 6 h windows (rounding 0.01 deg is negligible against the noise).
    """
    table = noise_moment_table()
    rows = []
    dur_obs, dur_cens = [], 0
    for node, nd in real.items():
        tr = nd["train"]
        for j, d in enumerate(SOIL):
            ok = (nd["labs"][:, j] == "CLEAN") & ~np.isnan(nd["X"][:, j]) & ~nd["rain"] & tr
            assert not (ok & ~tr).any(), "G4: noise estimated outside TRAIN"
            ws = stable_windows(nd["X"][:, j], ok)
            mo = diff_moments(ws)
            o, c = glitch_durations(ws)
            dur_obs += o
            dur_cens += c
            phi, sig, mz, ma = min(table, key=lambda r: (r[2] - mo["zero_frac_small"]) ** 2
                                   + NOISE_ACF_WEIGHT * (r[3] - mo["acf1_small"]) ** 2)
            rows.append({"node": node, "channel": d, "phi": phi, "sigma": sig, "glitch_p": mo["big_frac"] / 2,
                         "glitch_excess_mean": max(mo["big_mean"] - GLITCH_MIN, 0.5), "n_windows": len(ws),
                         "method": "moments", "real_zero_frac_small": mo["zero_frac_small"], "real_acf1_small": mo["acf1_small"],
                         "real_big_frac": mo["big_frac"], "real_big_mean": mo["big_mean"],
                         "fit_zero_frac_small": mz, "fit_acf1_small": ma})
        ok = tilt_stable_ok(nd["tilt"], tr)
        assert not (ok & ~tr).any(), "G4: noise estimated outside TRAIN"
        phi, sig, nw = ar1_fit(stable_windows(nd["tilt"], ok))
        rows.append({"node": node, "channel": "tilt", "phi": phi, "sigma": sig, "n_windows": nw, "method": "ar1_detrended"})
    est = pd.DataFrame(rows)
    ranges = {}
    for ch, key in [(d, d.replace("Soil", "").replace("cm", "")) for d in SOIL] + [("tilt", "tilt")]:
        e = est[est["channel"] == ch]
        ranges[f"phi_{key}"] = (float(e["phi"].min()), float(e["phi"].max()))
        ranges[f"sigma_{key}"] = (float(e["sigma"].min()), float(e["sigma"].max()))
        if key != "tilt":
            ranges[f"glitch_p_{key}"] = (float(e["glitch_p"].min()), float(e["glitch_p"].max()))
            ranges[f"glitch_excess_{key}"] = (float(e["glitch_excess_mean"].min()), float(e["glitch_excess_mean"].max()))
    # D19: pooled geometric duration (support 1, 2, ...), MLE with right-censoring at GLITCH_CENSOR
    ranges["glitch_mean_len"] = (sum(dur_obs) + GLITCH_CENSOR * dur_cens) / max(len(dur_obs), 1)
    ranges["glitch_dur_n_obs"], ranges["glitch_dur_n_censored"] = len(dur_obs), dur_cens
    return est, ranges


# ----------------------------------------------------------------------------- simulator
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


def sample_params(i, rng, nr):
    R = SIM_RANGES
    grp = group_of(i)

    def u(key):
        return float(rng.uniform(*R[key]))

    p = {"node_id": f"SIM{i:02d}", "index": i, "group": grp}
    p["rain_frac"] = u("rain_frac")
    p["storm_len_bins"] = u("storm_len_bins")
    p["rain_gamma_shape"] = u("rain_gamma_shape")
    p["rain_mean_mm"] = u("rain_mean_mm") * (R["rain_scale_test_out"] if grp == "TEST_OUT" else 1.0)
    out = "" if grp != "TEST_OUT" else ("_test_out_slow" if i < 44 else "_test_out_fast")
    for d in ("20", "40", "60"):
        tr = u("theta_r")
        fc = u("fc")
        ts = min(fc + u("sat_minus_fc"), R["sat_max"])
        p[f"theta_r_{d}"], p[f"fc_{d}"], p[f"theta_s_{d}"] = tr, fc, ts
        p[f"theta0_{d}"] = max(fc - u("theta0_below_fc"), tr + 1)
        p[f"k_{d}"] = u(("k_deep" if d == "60" else "k_drain") + out)  # 20->40, 40->60, 60->deep
    p["et_max_mm"] = u("et_max_mm")
    for d in ("20", "40", "60"):
        p[f"offset0_{d}"] = u("offset0")
        p[f"noise_phi_{d}"] = float(rng.uniform(*nr[f"phi_{d}"]))
        p[f"noise_sigma_{d}"] = float(rng.uniform(*nr[f"sigma_{d}"]))
        p[f"glitch_p_{d}"] = float(rng.uniform(*nr[f"glitch_p_{d}"]))
        p[f"glitch_excess_{d}"] = float(rng.uniform(*nr[f"glitch_excess_{d}"]))
    p["tilt_noise_phi"] = float(rng.uniform(*nr["phi_tilt"]))
    p["tilt_noise_sigma"] = float(rng.uniform(*nr["sigma_tilt"]))
    p["loss_pi_bad"] = u("loss_pi_bad")
    p["loss_burst_bins"] = u("loss_burst_bins")
    for key in ("temp_mean", "temp_amp", "rh_mean", "rh_amp", "rh_rain_boost"):
        p[key] = u(key)
    p["def_A"] = 10 ** u("def_A_log10")
    p["def_n"] = u("def_n")
    p["def_D0_mm"] = u("def_D0_mm")
    p["def_Dfail_mm"] = p["def_D0_mm"] * u("def_Dfail_over_D0")
    p["def_c_deg_per_mm"] = u("def_c_deg_per_mm")
    p["def_delta"] = u("def_delta")
    p["theta_crit"] = p["theta_s_60"] - p["def_delta"]  # D1
    p["tilt0_deg"] = u("tilt0_deg")
    return p


def hydrology(p, rain_mm, sun):
    """Three buckets (20/40/60 cm) plus exp(D/D0) deformation (D2). Stops at failure."""
    Z = SIM_RANGES["layer_mm"]
    tr = [p["theta_r_20"], p["theta_r_40"], p["theta_r_60"]]
    fc = [p["fc_20"], p["fc_40"], p["fc_60"]]
    ts = [p["theta_s_20"], p["theta_s_40"], p["theta_s_60"]]
    k = [p["k_20"], p["k_40"], p["k_60"]]
    th = [p["theta0_20"], p["theta0_40"], p["theta0_60"]]
    s0 = sum(th) * Z / 100
    A, nx, D0, Df, crit, etm = p["def_A"], p["def_n"], p["def_D0_mm"], p["def_Dfail_mm"], p["theta_crit"], p["et_max_mm"]
    n = len(rain_mm)
    theta = np.empty((n, 3))
    Dv = np.empty(n)
    D = 0.0
    runoff = et = deep = 0.0
    t_f = None
    for t in range(n):
        P_ = rain_mm[t]
        cap = (ts[0] - th[0]) * Z / 100
        inf = P_ if P_ <= cap else max(cap, 0.0)
        runoff += P_ - inf
        th[0] += inf * 100 / Z
        frac = (th[0] - tr[0]) / (fc[0] - tr[0])
        e = etm * sun[t] * (0.0 if frac <= 0 else (1.0 if frac >= 1 else frac))
        e = min(e, max(th[0] - tr[0], 0.0) * Z / 100)
        th[0] -= e * 100 / Z
        et += e
        for j in (0, 1):
            q = k[j] * (th[j] - fc[j]) if th[j] > fc[j] else 0.0
            room = ts[j + 1] - th[j + 1]
            q = q if q <= room else max(room, 0.0)
            th[j] -= q
            th[j + 1] += q
        q = k[2] * (th[2] - fc[2]) if th[2] > fc[2] else 0.0
        th[2] -= q
        deep += q * Z / 100
        theta[t] = th
        ex = th[2] - crit
        if ex > 0:
            D += A * ex ** nx * math.exp(D / D0)
        Dv[t] = D
        if D >= Df:
            t_f = t
            break
    m = n if t_f is None else t_f
    rain_in = float(np.sum(rain_mm[:t_f + 1])) if t_f is not None else float(np.sum(rain_mm))
    s1 = sum(th) * Z / 100
    bal = rain_in - runoff - et - deep - (s1 - s0)
    assert abs(bal) < 1e-6 * max(1.0, rain_in), f"water balance {bal}"
    th_all = theta[:m + (0 if t_f is None else 1)]
    for j in range(3):
        assert th_all[:, j].max() <= ts[j] + 1e-9 and th_all[:, j].min() >= min(tr[j], th_all[0, j]) - 1e-9
    return theta[:m], Dv[:m], t_f, {"runoff_mm": runoff, "et_mm": et, "deep_mm": deep, "rain_in_mm": rain_in}


def simulate_node(i, seed_base, nr):
    rng = np.random.default_rng(seed_base + i)
    p = sample_params(i, rng, nr)
    p["seed"] = seed_base + i
    R = SIM_RANGES
    n = N_BINS
    index = pd.date_range(SIM_START, periods=n, freq=tb.GRID)
    local_h = ((np.arange(n) % 144) / 6.0 + LOCAL_UTC_OFFSET_H) % 24
    sun = np.maximum(0.0, np.sin(2 * np.pi * (local_h - 6) / 24))
    # rain: two-state Markov chain per bin, gamma depth on wet bins
    p_dw = 1.0 / p["storm_len_bins"]
    p_wd = p["rain_frac"] * p_dw / (1 - p["rain_frac"])
    u = rng.random(n)
    wet = np.empty(n, dtype=bool)
    w = bool(rng.random() < p["rain_frac"])
    for t in range(n):
        wet[t] = w
        w = (u[t] >= p_dw) if w else (u[t] < p_wd)
    depth = rng.gamma(p["rain_gamma_shape"], p["rain_mean_mm"] / p["rain_gamma_shape"], n)
    rain_mm = np.where(wet, depth, 0.0)
    theta, Dv, t_f, wb = hydrology(p, rain_mm, sun)
    p.update(wb)
    # sensor model (drawn on the full 60 days so draws do not depend on t_f)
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
    for j, d in enumerate(("20", "40", "60")):
        g = rng.random(n) < p[f"glitch_p_{d}"]
        mag = GLITCH_MIN + rng.exponential(p[f"glitch_excess_{d}"], n)
        sign = np.where(rng.random(n) < 0.5, -1.0, 1.0)
        dur = rng.geometric(1.0 / nr["glitch_mean_len"], n)  # D19: excursion length (bins)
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
    raindrop_val = np.clip(np.rint(5 + 20 * rain_mm), 1, 100)
    # truncate at failure (series stops at t_f)
    m = len(theta)
    sl = slice(0, m)
    X = np.clip(np.rint(theta + offs[sl] + noise[sl]), 0, 100)
    for s, L in stuck:
        X[s:min(s + L, m), 0] = 100.0
    X[zero[sl]] = 0.0
    lost_m = lost[sl]
    # startup zeros after gaps of >= 6 bins (> 1 h) and at the first bin (m12_2 session rule)
    sess = np.zeros(m, dtype=bool)
    run = 6
    for t in range(m):
        if lost_m[t]:
            run += 1
            continue
        sess[t] = run >= 6
        run = 0
    for t in np.flatnonzero(sess):
        if su_draw[t] < R["p_startup_zero"]:
            e = min(t + int(su_len[t]), m)
            X[t:e][~lost_m[t:e]] = 0.0
    X[lost_m] = np.nan
    # labels with m12_2 rules (D5)
    sess_start = np.maximum.accumulate(np.where(sess, np.arange(m), 0))
    startup = (np.arange(m) - sess_start) < 6
    labs = np.full((m, 3), "CLEAN", dtype=object)
    labs[X == 100] = "AMBIGUOUS_100"
    labs[(X == 0) & ~startup[:, None]] = "FAULT_ZERO"
    labs[(X == 0) & startup[:, None]] = "FAULT_STARTUP"
    labs[np.isnan(X)] = "FAULT_GAP"
    raindrop = np.where(rain_mm[sl] > 0, raindrop_val[sl], 0.0)
    raindrop[lost_m] = np.nan
    tilt = np.round(p["tilt0_deg"] + p["def_c_deg_per_mm"] * Dv + tilt_noise[sl], 2)
    tilt[lost_m] = np.nan
    rext = rain_ext((rain_mm[sl] > 0).astype(float)).astype(float)
    hh = local_h[sl]
    temp = np.rint(p["temp_mean"] + p["temp_amp"] * np.sin(2 * np.pi * (hh - 9) / 24) - 1.5 * rext + t_ar[sl])
    rh = np.clip(np.rint(p["rh_mean"] - p["rh_amp"] * np.sin(2 * np.pi * (hh - 9) / 24) + p["rh_rain_boost"] * rext
                         + h_ar[sl]), 0, 100)
    temp[lost_m] = np.nan
    rh[lost_m] = np.nan
    p.update(failed=t_f is not None, t_f_bin=t_f if t_f is not None else -1, n_bins=m,
             t_f_utc=str(index[t_f]) if t_f is not None else "", missing_frac=float(lost_m.mean()),
             rain_bin_frac=float((rain_mm[sl] > 0).mean()), n_reinstall=n_re, n_stuck100=n_st, n_outage=n_out)
    nd = build_node(index[sl], X, labs, raindrop)
    nd.update(node=p["node_id"], i=i, group=p["group"], params=p, tilt=tilt, theta=theta, D=Dv, temp=temp, rh=rh,
              raindrop=raindrop, failed=t_f is not None, t_f=m)
    return nd


def overlay_loss(nd, seed):
    """D12: extra Gilbert-Elliott loss on top of the simulator's own loss; lost bin -> every channel NaN."""
    rng = np.random.default_rng([seed, nd["i"]])
    n = nd["n"]
    pi_bad = LOSS_GE["p_gb"] / (LOSS_GE["p_gb"] + LOSS_GE["p_bg"])
    lost = ge_lost(n, rng, pi_bad, 1 / LOSS_GE["p_bg"])
    X = nd["X"].copy()
    X[lost] = np.nan
    labs = nd["labs"].copy()
    labs[lost] = "FAULT_GAP"
    rd = nd["raindrop"].copy()
    rd[lost] = np.nan
    tilt = nd["tilt"].copy()
    tilt[lost] = np.nan
    out = build_node(nd["index"], X, labs, rd)
    out.update(node=nd["node"], i=nd["i"], group=nd["group"], tilt=tilt, failed=nd["failed"], t_f=nd["t_f"],
               extra_loss=float(lost.mean()))
    return out


def physics_checks():
    """Internal checks: 1/v linear under constant forcing (D2); GE loss fraction and burst length (D12)."""
    a, D0, Df = 0.01, 10.0, 100.0
    D, v = 0.0, []
    while D < Df and len(v) < 10_000:
        vv = a * math.exp(D / D0)
        v.append(vv)
        D += vv
    inv = 1 / np.array(v)
    tt = np.arange(len(inv))
    r2 = np.corrcoef(tt, inv)[0, 1] ** 2
    lost = ge_lost(1_000_000, np.random.default_rng(1), 0.2, 3.0)
    frac = float(lost.mean())
    edges = np.flatnonzero(np.diff(np.r_[0, lost.astype(int), 0]))
    burst = float(np.mean(edges[1::2] - edges[::2]))
    assert r2 > 0.999, f"inverse velocity not linear: R2={r2}"
    assert abs(frac - 0.2) < 0.02 and abs(burst - 3) < 0.3, (frac, burst)
    return {"inverse_velocity_r2": r2, "inverse_velocity_steps": len(v), "ge_loss_frac": frac, "ge_mean_burst": burst}


def same_sim(a, b):
    """G2: NaN-aware equality of every generated array."""
    for k in ("X", "tilt", "theta", "D", "raindrop", "temp", "rh"):
        if not np.array_equal(a[k], b[k], equal_nan=True):
            return False
    return np.array_equal(a["labs"], b["labs"]) and a["t_f"] == b["t_f"]


# ----------------------------------------------------------------------------- realism (gate R, D14)
def diff_stats(nodes, d, masks):
    """Pooled one-step differences on CLEAN-CLEAN pairs, lag-1 ACF of those differences."""
    dd, a1, a2 = [], [], []
    for nd, m in zip(nodes, masks):
        x = nd["X"][:, d]
        cl = (nd["labs"][:, d] == "CLEAN") & m
        ok = cl[1:] & cl[:-1]
        df_ = np.diff(x)
        dd.append(df_[ok])
        ok2 = ok[1:] & ok[:-1]
        a1.append(df_[1:][ok2])
        a2.append(df_[:-1][ok2])
    dd, a1, a2 = np.concatenate(dd), np.concatenate(a1), np.concatenate(a2)
    ad = np.abs(dd)
    return {"absdiff_q50": float(np.quantile(ad, 0.5)), "absdiff_q90": float(np.quantile(ad, 0.9)),
            "absdiff_q99": float(np.quantile(ad, 0.99)), "diff_acf1": float(np.corrcoef(a1, a2)[0, 1]),
            "zero_diff_frac": float(np.mean(dd == 0))}


def channel_stats(nodes, masks, tilt_masks):
    out = {}
    for j, d in enumerate(SOIL):
        s = diff_stats(nodes, j, masks)
        labs = np.concatenate([nd["labs"][m, j] for nd, m in zip(nodes, masks)])
        s["missing_frac"] = float(np.mean(labs == "FAULT_GAP"))
        s["amb100_frac"] = float(np.mean(labs == "AMBIGUOUS_100"))
        out[d] = s
    rb = [nd["rbin"][m] for nd, m in zip(nodes, masks)]
    runs = []
    for r in rb:
        e = np.flatnonzero(np.diff(np.r_[0, r.astype(int), 0]))
        runs.append(e[1::2] - e[::2])
    runs = np.concatenate(runs)
    out["rain"] = {"rain_bin_frac": float(np.mean(np.concatenate(rb))),
                   "mean_wet_run_bins": float(runs.mean()) if len(runs) else 0.0}
    td = []
    for nd, tm in zip(nodes, tilt_masks):
        ok = tm[1:] & tm[:-1]
        td.append(np.abs(np.diff(nd["tilt"]))[ok])
    td = np.concatenate(td)
    out["tilt"] = {f"absdiff_q{q}": float(np.quantile(td, q / 100)) for q in (50, 90, 99)}
    return out


RULES = {"absdiff_q50": "ratio", "absdiff_q90": "ratio", "absdiff_q99": "ratio", "diff_acf1": "abs0.2",
         "zero_diff_frac": "abs0.15", "missing_frac": "ratio_frac", "amb100_frac": "ratio_frac",
         "rain_bin_frac": "ratio", "mean_wet_run_bins": "ratio"}


def rule_pass(rule, s, r):
    if rule == "abs0.2":
        return abs(s - r) <= 0.2
    if rule == "abs0.15":
        return abs(s - r) <= 0.15
    if r == 0:
        return s == 0 if rule == "ratio" else s <= 0.005  # D14: real value 0
    return 0.5 * r <= s <= 2 * r


def realism(sims, real):
    tr_nodes = [s for s in sims if s["group"] == "TRAIN"]
    sim = channel_stats(tr_nodes, [np.ones(s["n"], dtype=bool) for s in tr_nodes],
                        [~np.isnan(s["tilt"]) & np.r_[True, np.diff(s["D"]) == 0] for s in tr_nodes])
    rs = {}
    for node, nd in real.items():
        rs[node] = channel_stats([nd], [nd["train"]], [tilt_stable_ok(nd["tilt"], nd["train"])])
        assert not (tilt_stable_ok(nd["tilt"], nd["train"]) & ~nd["train"]).any()
    rows = []
    for ch, metrics in sim.items():
        for met, sv in metrics.items():
            rule = RULES.get(met, "ratio")
            passes = [rule_pass(rule, sv, rs[nn][ch][met]) for nn in real]
            rows.append({"channel": ch, "metric": met, "source": "SIM_TRAIN", "value": sv, "rule": rule,
                         "pass_vs_Node1": passes[0], "pass_vs_Node2": passes[1], "pass": any(passes),
                         "provenance": PROV_SIM, "train_source": "-"})
            for nn in real:
                rows.append({"channel": ch, "metric": met, "source": f"{nn}_TRAIN", "value": rs[nn][ch][met], "rule": rule,
                             "pass_vs_Node1": None, "pass_vs_Node2": None, "pass": None,
                             "provenance": PROV_REAL, "train_source": "-"})
    df = pd.DataFrame(rows)
    ok = bool(df.loc[df["source"] == "SIM_TRAIN", "pass"].all())
    return df, ok


def failure_rate(sims):
    tv = [s for s in sims if s["group"] in ("TRAIN", "VAL")]
    rate = float(np.mean([s["failed"] for s in tv]))
    by = {g: int(sum(s["failed"] for s in sims if s["group"] == g)) for g, _, _ in GROUPS}
    return rate, by


# ----------------------------------------------------------------------------- forecasting
def pairs(nd, h, mask):
    t = pair_t(nd, h, mask)
    return nd["F"][t], nd["X"][t + h] - nd["X"][t], t


def fit_models(blocks):
    """blocks: list of (F, Y). Returns 3 HGB (one per depth)."""
    F = np.vstack([b[0] for b in blocks])
    Y = np.vstack([b[1] for b in blocks])
    return [HistGradientBoostingRegressor(**HGB).fit(F, Y[:, j]) for j in range(3)], len(F)


def predict_delta(models, F):
    return np.column_stack([m.predict(F) for m in models])


def forecast_eval(real, models):
    rows = []
    for node, nd in real.items():
        for hn, h in HORIZONS.items():
            t = pair_t(nd, h, nd["test"])
            X = nd["X"]
            x0, y = X[t], X[t + h]
            preds = {("P0", "-"): x0, ("P1", "-"): np.clip(x0 + h * (x0 - X[t - 6]) / 6, 0, 100)}
            for src in ("S0", "S1", "S2"):
                preds[("H", src)] = (np.clip(x0 + predict_delta(models[(src, node, h)], nd["F"][t]), 0, 100)
                                     if len(t) else x0)
            rain24 = nd["since"][t] < CAP
            for (pred, src), yh in preds.items():
                err = np.abs(y - yh)
                for sub, m in (("all", np.ones(len(t), dtype=bool)), ("dry", ~rain24), ("rain24h", rain24)):
                    for j, d in enumerate(SOIL + ["mean3"]):
                        e = err[m].mean(axis=1) if d == "mean3" else err[m, j]
                        rows.append({"node": node, "horizon": hn, "h_bins": h, "predictor": pred, "train_source": src,
                                     "subset": sub, "depth": d, "n_pairs": int(m.sum()),
                                     "mae": float(e.mean()) if m.any() else np.nan, "provenance": PROV_REAL})
    df = pd.DataFrame(rows)
    p0 = df[df["predictor"] == "P0"].set_index(["node", "horizon", "subset", "depth"])["mae"]
    df["skill_vs_P0"] = [1 - r.mae / p0[(r.node, r.horizon, r.subset, r.depth)]
                         if p0[(r.node, r.horizon, r.subset, r.depth)] > 0 else np.nan for r in df.itertuples()]
    return df


def q1_verdict(fdf):
    a = fdf[(fdf["subset"] == "all") & (fdf["depth"] == "mean3")]
    mae = {(r.node, r.horizon, r.predictor, r.train_source): r.mae for r in a.itertuples()}
    cells = [(nd, hn) for nd in ("Node1", "Node2") for hn in HORIZONS]
    out = {}
    for src in ("S0", "S1", "S2"):
        wins = {f"{nd}|{hn}": bool(mae[(nd, hn, "H", src)] < mae[(nd, hn, "P0", "-")]
                                   and mae[(nd, hn, "H", src)] < mae[(nd, hn, "P1", "-")]) for nd, hn in cells}
        out[f"H_{src}_better_than_P0_P1"] = {"cells": wins, "verdict": "BETTER" if all(wins.values()) else "NOT_BETTER"}
    for src in ("S1", "S2"):
        wins = {f"{nd}|{hn}": bool(mae[(nd, hn, "H", src)] < mae[(nd, hn, "H", "S0")]) for nd, hn in cells}
        out[f"H_{src}_better_than_S0"] = {"cells": wins, "verdict": "BETTER" if all(wins.values()) else "NOT_BETTER"}
    useful = any(out[f"H_{s}_better_than_S0"]["verdict"] == "BETTER" for s in ("S1", "S2"))
    out["simulation_useful"] = "YES" if useful else "NO"
    return out


# ----------------------------------------------------------------------------- warnings
def scores(nd, model60):
    """Detector inputs (D9); NaN where the detector has no valid input at t.
    R0-flagged cells are not used: they become missing features for H (HGB handles missing values natively)."""
    X, n = nd["X"], nd["n"]
    ok = ~racd.layer0(X)
    Xm = np.where(ok, X, np.nan)
    s = {"W1": Xm[:, 2]}
    pred = np.full(n, np.nan)
    idx = np.flatnonzero(ok[:, 2])
    if len(idx):
        Fm = features(Xm, nd["rbin"], nd["since"], nd["hs"], nd["hc"])
        pred[idx] = np.clip(Xm[idx, 2] + model60.predict(Fm[idx]), 0, 100)
    s["W2"] = pred
    ok6 = ok[:, 2].copy()
    ok6[6:] &= ok[:-6, 2]
    ok6[:6] = False
    w2b = np.full(n, np.nan)
    w2b[6:] = X[6:, 2] + 6 * (X[6:, 2] - X[:-6, 2])
    s["W2b"] = np.where(ok6, np.clip(w2b, 0, 100), np.nan)
    d = np.full(n, np.nan)
    d[TILT_LAG:] = np.abs(nd["tilt"][TILT_LAG:] - nd["tilt"][:-TILT_LAG])
    s["W3"] = d
    return s


def alarm(s, thr):
    """Hold the last valid decision; off before the first valid bin (D9)."""
    n = len(s)
    valid = ~np.isnan(s)
    last = np.maximum.accumulate(np.where(valid, np.arange(n), -1))
    dec = np.zeros(n, dtype=bool)
    dec[valid] = s[valid] >= thr
    return np.where(last >= 0, dec[np.maximum(last, 0)], False)


def episode_starts(a):
    c = np.r_[0, np.cumsum(a)]
    t = np.arange(len(a))
    return np.flatnonzero(a & ((c[t] - c[np.maximum(0, t - EP_GAP)]) == 0))


def score_node(starts, failed, n):
    """D10 (plan section 5, literal)."""
    if failed:
        w0 = n - WIN
        inwin = starts[starts >= w0]
        det = len(inwin) > 0
        return {"detected": det, "lead_h": (n - inwin[0]) / 6 if det else np.nan, "n_fa": int((starts < w0).sum()),
                "days": n / 144}
    return {"detected": np.nan, "lead_h": np.nan, "n_fa": int(len(starts)), "days": n / 144}


def aggregate(rows):
    failed = [r for r in rows if r["failed"]]
    det = [r for r in failed if r["detected"]]
    leads = [r["lead_h"] for r in det]
    lead0 = [r["lead_h"] if r["detected"] else 0.0 for r in failed]
    days = sum(r["days"] for r in rows)
    return {"n_nodes": len(rows), "n_failed": len(failed), "n_detected": len(det),
            "detection_rate": len(det) / len(failed) if failed else np.nan,
            "lead_h_median": float(np.median(leads)) if leads else np.nan,
            "lead_h_p25": float(np.percentile(leads, 25)) if leads else np.nan,
            "lead_h_median_miss0": float(np.median(lead0)) if lead0 else np.nan,
            "n_false_alarms": int(sum(r["n_fa"] for r in rows)), "node_days": days,
            "fa_per_30d": sum(r["n_fa"] for r in rows) / days * 30}


def run_detector(nodes, sc, det, thr):
    rows = []
    for nd in nodes:
        st = episode_starts(alarm(sc[nd["node"]][det], thr))
        rows.append({"node_id": nd["node"], "group": nd["group"], "failed": nd["failed"], "n_bins": nd["n"],
                     **score_node(st, nd["failed"], nd["n"])})
    return rows


def select_thresholds(val, sc):
    """D11: maximize median lead (miss = 0) s.t. FA <= 0.5 / 30 days on VAL."""
    sweep, chosen = [], {}
    for det in DETECTORS:
        grid = TAU_GRID if det == "W3" else THETA_GRID
        cand = []
        for thr in grid:
            ag = aggregate(run_detector(val, sc, det, thr))
            sweep.append({"detector": det, "threshold": float(thr), **ag, "provenance": PROV_SIM,
                          "train_source": "S1" if det == "W2" else "-"})
            cand.append((float(thr), ag))
        feas = [c for c in cand if c[1]["fa_per_30d"] <= FA_MAX]
        if feas:
            best = max(feas, key=lambda c: (np.nan_to_num(c[1]["lead_h_median_miss0"], nan=-1), -c[1]["fa_per_30d"], c[0]))
            rule = "max median lead (miss=0) s.t. FA <= 0.5/30d; ties: lower FA, higher threshold"
        else:
            best = max(cand, key=lambda c: (-c[1]["fa_per_30d"], np.nan_to_num(c[1]["lead_h_median_miss0"], nan=-1), c[0]))
            rule = "no feasible threshold: min FA, then max median lead, then higher threshold"
        chosen[det] = {"threshold": best[0], "rule": rule, "val": best[1]}
    return chosen, pd.DataFrame(sweep)


def q2_verdict(agg):
    """Plan section 5: W2 earlier than W1 at 0% loss on both TEST-in and TEST-out."""
    out = {}
    for a, b in (("W2", "W1"), ("W2b", "W1"), ("W2", "W2b")):
        per = {}
        for grp in ("TEST_IN", "TEST_OUT"):
            x, y = agg[(grp, a)], agg[(grp, b)]
            if not x["n_failed"]:
                per[grp] = {"evaluable": False}
                continue
            lx, ly = x["lead_h_median"], y["lead_h_median"]
            lead_ok = (not np.isnan(lx)) and (np.isnan(ly) or lx - ly >= 1.0)
            det_ok = x["detection_rate"] >= y["detection_rate"]
            fa_ok = x["fa_per_30d"] <= y["fa_per_30d"]
            per[grp] = {"evaluable": True, "lead_diff_h": lx - ly if not (np.isnan(lx) or np.isnan(ly)) else None,
                        "lead_ok": bool(lead_ok), "detection_ok": bool(det_ok), "fa_ok": bool(fa_ok),
                        "all_ok": bool(lead_ok and det_ok and fa_ok)}
        if not all(v["evaluable"] for v in per.values()):
            v = "NOT_EVALUABLE"
        else:
            v = "EARLIER" if all(v["all_ok"] for v in per.values()) else "NOT_EARLIER"
        out[f"{a}_vs_{b}"] = {"groups": per, "verdict": v}
    return out


# ----------------------------------------------------------------------------- figures
def figures(real, sims, fdf, sc_test, thr, model60):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # 1. simulated TRAIN node next to the real Node2 TRAIN half (first 7 days)
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.5), sharey=True)
    for ax, nd, title in ((axes[0], real["Node2"], f"Pukrongta Node2, TRAIN ({PROV_REAL})"),
                          (axes[1], sims[0], f"{sims[0]['node']}, TRAIN ({PROV_SIM})")):
        k = min(7 * 144, nd["n"])
        ts = nd["index"][:k]
        ax.fill_between(ts, 0, 1, where=nd["rbin"][:k] > 0, transform=ax.get_xaxis_transform(), color="0.85", lw=0,
                        label="rain bin")
        for j, d in enumerate(SOIL):
            ax.plot(ts, nd["X"][:k, j], lw=0.9, label=d)
        ax.set_title(title, fontsize=9)
        ax.set_ylabel("soil moisture (%)")
    axes[0].legend(fontsize=7, ncol=4, loc="lower left")
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(OUT, f"{P}fig_sim_vs_real.{ext}"), dpi=200)
    plt.close(fig)

    # 2. failure scenario: lowest-index TEST_IN node that failed (rule, not hand-picked)
    ex = next((s for s in sims if s["group"] == "TEST_IN" and s["failed"]), None)
    if ex is not None:
        k0 = max(0, ex["n"] - 5 * 144)
        ts = ex["index"][k0:]
        sc = sc_test[ex["node"]]
        fig, axes = plt.subplots(3, 1, figsize=(9, 7), sharex=True)
        axes[0].plot(ts, ex["X"][k0:, 2], color="k", lw=1, label="Soil60cm measured (W1 input)")
        axes[0].plot(ts, sc["W2"][k0:], color="#55A868", lw=0.9, label="forecast +6 h, H(S1) (W2 input)")
        axes[0].plot(ts, ex["theta"][k0:, 2], color="0.6", lw=0.8, ls="--", label="true θ60 (not observed)")
        for det, c in (("W1", "k"), ("W2", "#55A868")):
            axes[0].axhline(thr[det]["threshold"], color=c, lw=0.6, ls=":")
        axes[0].set_ylabel("%")
        axes[0].legend(fontsize=7)
        axes[1].plot(ts, ex["tilt"][k0:], color="#C44E52", lw=0.9, label="tilt (W3 input)")
        axes[1].set_ylabel("tilt (°)")
        axes[1].legend(fontsize=7)
        axes[2].plot(ts, ex["D"][k0:], color="#8172B2", lw=0.9, label="displacement D (not observed)")
        axes[2].set_ylabel("D (mm)")
        axes[2].legend(fontsize=7)
        tf = ex["index"][-1] + tb.GRID
        for ax in axes:
            ax.axvline(tf, color="r", lw=1)
            ax.axvline(tf - pd.Timedelta(hours=72), color="r", lw=0.6, ls="--")
        for det, c in (("W1", "k"), ("W2", "#55A868"), ("W2b", "#DD8452"), ("W3", "#C44E52")):
            st = episode_starts(alarm(sc[det], thr[det]["threshold"]))
            st = st[st >= k0]
            axes[0].plot(ex["index"][st], np.full(len(st), 0.03 + 0.05 * DETECTORS.index(det)), "v", color=c, ms=6,
                         transform=axes[0].get_xaxis_transform(), label=None)
        axes[0].set_title(f"{ex['node']} (TEST_IN, {PROV_SIM}); red = simulated failure, dashed = t_f − 72 h; "
                          "triangles = alarm episode starts W1/W2/W2b/W3", fontsize=8)
        fig.tight_layout()
        for ext in ("png", "pdf"):
            fig.savefig(os.path.join(OUT, f"{P}fig_failure_example.{ext}"), dpi=200)
        plt.close(fig)

    # 3. forecast skill on Pukrongta TEST
    a = fdf[(fdf["subset"] == "all") & (fdf["depth"] == "mean3")]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    names = [("P1", "-"), ("H", "S0"), ("H", "S1"), ("H", "S2")]
    for ax, node in zip(axes, ("Node1", "Node2")):
        for k, hn in enumerate(HORIZONS):
            vals = [a[(a["node"] == node) & (a["horizon"] == hn) & (a["predictor"] == p_) & (a["train_source"] == s_)]
                    ["skill_vs_P0"].iloc[0] for p_, s_ in names]
            ax.bar(np.arange(len(names)) + 0.38 * k, vals, width=0.36, label=f"h = {hn}")
        ax.axhline(0, color="k", lw=0.8)
        ax.set_xticks(np.arange(len(names)) + 0.19)
        ax.set_xticklabels(["P1", "H S0", "H S1", "H S2"])
        ax.set_title(f"{node} TEST ({PROV_REAL})", fontsize=9)
    axes[0].set_ylabel("skill = 1 − MAE / MAE(P0)")
    axes[1].legend(fontsize=7)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(OUT, f"{P}fig_forecast_skill.{ext}"), dpi=200)
    plt.close(fig)


# ----------------------------------------------------------------------------- main
def generate(seed_base, nr):
    return [simulate_node(i, seed_base, nr) for i in range(N_NODES)]


def sim_params_table(sims):
    rows = []
    for s in sims:
        rows.append({**s["params"], "provenance": PROV_SIM, "train_source": "-"})
    return pd.DataFrame(rows)


def main(stage, out=None):
    global OUT
    if out:
        OUT = out  # devfull only
    t_start = time.time()
    gates = []
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV)
    log(f"m12_7 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; SIM_ROUND {SIM_ROUND}")
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    g1 = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if g1 else "FAIL", "observed": obs})
    if not g1:
        raise SystemExit("G1 FAIL")
    real = {node: prepare_real(node, pipeline_test=stage == "devfull") for node in ("Node1", "Node2")}
    noise_est, nr = estimate_noise(real)
    log(f"noise ranges from TRAIN half: {json.dumps(nr)}")
    phys = physics_checks()
    log(f"physics checks: {phys}")

    base = DEV_SEED_BASE if stage in ("dev", "devfull") else SEED_BASE
    t0 = time.time()
    sims = generate(base, nr)
    log(f"generated {N_NODES} virtual nodes (seed base {base}) in {time.time() - t0:.0f} s")
    rate, by = failure_rate(sims)
    fr_ok = 0.4 <= rate <= 0.6
    log(f"failure rate TRAIN+VAL {rate:.3f} ({'PASS' if fr_ok else 'FAIL'}, target 0.40-0.60); failed per group {by}")
    rdf, r_ok = realism(sims, real)
    log(f"gate R: {'PASS' if r_ok else 'FAIL'}; failing items: "
        f"{rdf[(rdf['source'] == 'SIM_TRAIN') & ~rdf['pass'].astype(bool)][['channel', 'metric', 'value']].values.tolist()}")
    if stage == "dev":
        pd.set_option("display.width", 250)
        piv = rdf.pivot_table(index=["channel", "metric"], columns="source", values="value", aggfunc="first")
        print(piv.join(rdf[rdf["source"] == "SIM_TRAIN"].set_index(["channel", "metric"])["pass"]))
        sp = sim_params_table(sims)
        print(sp[["node_id", "group", "failed", "t_f_bin", "theta_s_60", "theta_crit", "fc_60", "rain_frac",
                  "rain_mean_mm", "missing_frac"]].to_string())
        return

    os.makedirs(OUT, exist_ok=True)
    sims2 = generate(base, nr)
    g2 = all(same_sim(a, b) for a, b in zip(sims, sims2))
    del sims2
    gates.append({"gate_id": "G2_SIM_REPRODUCIBLE", "status": "PASS" if g2 else "FAIL",
                  "observed": f"{N_NODES} nodes generated twice with seeds {SEED_BASE}+i; NaN-aware equality"})
    log(f"G2 {'PASS' if g2 else 'FAIL'}")
    sp = sim_params_table(sims)
    write_csv(sp, "sim_params.csv")
    write_csv(rdf, "realism.csv")
    noise_est["provenance"] = PROV_REAL
    noise_est["train_source"] = "-"
    write_csv(noise_est, "noise_estimates.csv")
    frames = []
    for s in sims:
        f = pd.DataFrame({"node_id": s["node"], "group": s["group"], "ts": s["index"]})
        for j, d in enumerate(SOIL):
            f[d] = s["X"][:, j]
            f["label_" + d] = s["labs"][:, j]
            f["theta_true_" + d] = s["theta"][:, j]
        f["Raindrop"], f["Temperature"], f["Humidity"], f["tilt"], f["D_mm"] = s["raindrop"], s["temp"], s["rh"], s["tilt"], s["D"]
        f["provenance"] = PROV_SIM
        frames.append(f)
    pd.concat(frames, ignore_index=True).to_parquet(os.path.join(OUT, P + "sim_nodes.parquet"), index=False)
    sim_check = {"stage": stage, "sim_round": SIM_ROUND, "plan_commit": plan_commit, "deviations_commit": dev_commit,
                 "G1": gates[0]["status"], "G2": "PASS" if g2 else "FAIL",
                 "failure_rate_train_val": rate, "failure_rate_ok": fr_ok, "failed_per_group": by,
                 "gate_R": "PASS" if r_ok else "FAIL", "noise_ranges": nr, "physics_checks": phys}
    write_text(os.path.join(OUT, P + "sim_check.json"), json.dumps(sim_check, indent=2) + "\n")
    if stage == "sim":
        log(f"m12_7 sim stage done in {time.time() - t_start:.0f} s")
        write_text(os.path.join(OUT, P + "sim_run_log.txt"), "\n".join(LOG) + "\n")
        return

    # ---- fit H (G4: S0 inside Pukrongta TRAIN, S1 = virtual TRAIN nodes only)
    train_ids = set(ids("TRAIN"))
    s1_nodes = [s for s in sims if s["group"] == "TRAIN"]
    assert {s["i"] for s in s1_nodes} <= train_ids, "G4: S1 uses non-TRAIN virtual nodes"
    models, fit_rows = {}, []
    for hn, h in HORIZONS.items():
        s1_blocks = [pairs(s, h, np.ones(s["n"], dtype=bool))[:2] for s in s1_nodes]
        m1, n1 = fit_models(s1_blocks)
        for node, nd in real.items():
            F0, Y0, t = pairs(nd, h, nd["train"])
            assert (t + h).max() < nd["n"] // 2 and (t - LAGS[-1]).min() >= 0, "G4: S0 uses TEST bins"
            m0, n0 = fit_models([(F0, Y0)])
            m2, n2 = fit_models([(F0, Y0)] + s1_blocks)
            models[("S0", node, h)], models[("S1", node, h)], models[("S2", node, h)] = m0, m1, m2
            fit_rows += [{"source": "S0", "node": node, "h": h, "n_pairs": n0, "max_bin_used": int((t + h).max()),
                          "train_last_bin": nd["n"] // 2 - 1},
                         {"source": "S1", "node": node, "h": h, "n_pairs": n1, "sim_nodes": sorted(s["i"] for s in s1_nodes)},
                         {"source": "S2", "node": node, "h": h, "n_pairs": n2}]
        models[("S1", "sim", h)] = m1
    log(f"models fitted (G4 checkpoint): {[(r['source'], r['node'], r['h'], r['n_pairs']) for r in fit_rows]}")

    # ---- evaluation A: forecasting on Pukrongta TEST (Q1)
    fdf = forecast_eval(real, models)
    write_csv(fdf, "forecast_real.csv")
    q1 = q1_verdict(fdf)
    log(f"evaluation A written; Q1: {json.dumps(q1)}")

    # ---- thresholds on VAL (written before TEST)
    model60 = models[("S1", "sim", HORIZONS["6h"])][2]
    val = [s for s in sims if s["group"] == "VAL"]
    sc_val = {s["node"]: scores(s, model60) for s in val}
    thr, sweep = select_thresholds(val, sc_val)
    write_csv(sweep, "threshold_sweep_val.csv")
    thr_json = {d: {"threshold": v["threshold"], "rule": v["rule"], "val": v["val"]} for d, v in thr.items()}
    write_text(os.path.join(OUT, P + "warning_thresholds.json"),
               json.dumps({"selected_on": "VAL virtual nodes " + str(ids("VAL")), "fa_max_per_30d": FA_MAX,
                           "provenance": PROV_SIM, "thresholds": thr_json}, indent=2, default=float) + "\n")
    log(f"thresholds written (G4 checkpoint): {json.dumps({d: v['threshold'] for d, v in thr.items()})}")

    # ---- evaluation B: warnings on TEST virtual nodes (Q2)
    test = [s for s in sims if s["group"] in ("TEST_IN", "TEST_OUT")]
    log("TEST warning evaluation starts")
    sc_test = {s["node"]: scores(s, model60) for s in test}
    node_rows, agg = [], {}
    for det in DETECTORS:
        rows = run_detector(test, sc_test, det, thr[det]["threshold"])
        for r in rows:
            node_rows.append({**r, "detector": det, "threshold": thr[det]["threshold"], "loss": 0.0,
                              "provenance": PROV_SIM, "train_source": "S1" if det == "W2" else "-"})
        for grp in ("TEST_IN", "TEST_OUT"):
            agg[(grp, det)] = aggregate([r for r in rows if r["group"] == grp])
    write_csv(pd.DataFrame(node_rows), "warning_sim.csv")
    q2 = q2_verdict(agg)
    log(f"evaluation B written; Q2: {json.dumps(q2, default=str)}")

    loss_rows = []
    for grp in ("TEST_IN", "TEST_OUT"):
        for det in DETECTORS:
            loss_rows.append({"loss_mean": 0.0, "seed": "-", "group": grp, "detector": det,
                              "threshold": thr[det]["threshold"], **agg[(grp, det)], "extra_loss_observed": 0.0,
                              "provenance": PROV_SIM, "train_source": "S1" if det == "W2" else "-"})
    for seed in SEEDS:
        lossy = [overlay_loss(s, seed) for s in test]
        sc_l = {s["node"]: scores(s, model60) for s in lossy}
        obs_loss = float(np.mean([s["extra_loss"] for s in lossy]))
        for det in DETECTORS:
            rows = run_detector(lossy, sc_l, det, thr[det]["threshold"])
            for grp in ("TEST_IN", "TEST_OUT"):
                loss_rows.append({"loss_mean": 0.2, "seed": seed, "group": grp, "detector": det,
                                  "threshold": thr[det]["threshold"], **aggregate([r for r in rows if r["group"] == grp]),
                                  "extra_loss_observed": obs_loss, "provenance": PROV_SIM,
                                  "train_source": "S1" if det == "W2" else "-"})
        log(f"packet-loss overlay seed {seed}: observed extra loss {obs_loss:.3f}")
    ldf = pd.DataFrame(loss_rows)
    write_csv(ldf, "warning_loss.csv")

    # ---- summary
    summ = []
    a = fdf[(fdf["subset"] == "all") & (fdf["depth"] == "mean3")]
    for r in a.itertuples():
        summ.append({"part": "Q1_forecast_real", "node": r.node, "horizon": r.horizon, "predictor": r.predictor,
                     "train_source": r.train_source, "n_pairs": r.n_pairs, "mae_mean3": r.mae, "skill_vs_P0": r.skill_vs_P0,
                     "provenance": PROV_REAL})
    cols = ["detection_rate", "lead_h_median", "lead_h_p25", "lead_h_median_miss0", "fa_per_30d"]
    g = ldf.groupby(["loss_mean", "group", "detector"], sort=False)
    for (loss, grp, det), x in g:
        row = {"part": "Q2_warning_sim", "group": grp, "detector": det, "loss_mean": loss,
               "threshold": x["threshold"].iloc[0], "n_runs": len(x), "n_failed": x["n_failed"].iloc[0],
               "train_source": "S1" if det == "W2" else "-", "provenance": PROV_SIM}
        for c in cols:
            row[c + "_mean"] = float(x[c].mean())
            row[c + "_sd"] = float(x[c].std()) if len(x) > 1 else np.nan
        summ.append(row)
    summ.append({"part": "verdict", "predictor": "Q1", "verdict": json.dumps(q1), "provenance": PROV_REAL,
                 "train_source": "S0|S1|S2"})
    summ.append({"part": "verdict", "predictor": "Q2", "verdict": json.dumps(q2, default=str), "provenance": PROV_SIM,
                 "train_source": "S1"})
    write_csv(pd.DataFrame(summ), "summary.csv")

    figures(real, sims, fdf, sc_test, thr, model60)
    log("figures written")

    # ---- gates G3-G6, R
    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    gates.append({"gate_id": "G3_PYTEST_AND_SMOKE", "status": "PASS" if py.returncode == 0 and sm.returncode == 0 else "FAIL",
                  "observed": f"pytest exit {py.returncode} ({py.stdout.strip().splitlines()[-1] if py.stdout.strip() else ''}); "
                              f"smoke exit {sm.returncode}"})
    lines = [l.split(" ", 1)[1] for l in LOG]
    i_fit = next(i for i, l in enumerate(lines) if l.startswith("models fitted (G4 checkpoint)"))
    i_a = next(i for i, l in enumerate(lines) if l.startswith("evaluation A written"))
    i_thr = next(i for i, l in enumerate(lines) if l.startswith("thresholds written (G4 checkpoint)"))
    i_test = next(i for i, l in enumerate(lines) if l.startswith("TEST warning evaluation starts"))
    s0_ok = all(r["max_bin_used"] <= r["train_last_bin"] for r in fit_rows if r["source"] == "S0")
    s1_ok = all(set(r["sim_nodes"]) <= train_ids for r in fit_rows if r["source"] == "S1")
    g4 = i_fit < i_a and i_thr < i_test and s0_ok and s1_ok
    gates.append({"gate_id": "G4_NO_LEAKAGE", "status": "PASS" if g4 else "FAIL",
                  "observed": {"fit": fit_rows, "log_order": {"fit": i_fit, "eval_A": i_a, "thresholds": i_thr, "test_B": i_test},
                               "noise_and_realism_on_train_half_only": True}})
    changed = set(git("diff", "--name-only", BASE).splitlines()) | set(git("ls-files", "--others", "--exclude-standard").splitlines())
    allowed_extra = {"artifacts/decisions/m12_5_deviations.md", "README.md"}
    unexpected = sorted(p_ for p_ in changed if p_ and "m12_7" not in p_ and p_ not in allowed_extra)
    th = subprocess.run(["git", "diff", "--quiet", BASE, "--", "src/iot/quality/thresholds.py"]).returncode != 0
    gates.append({"gate_id": "G5_ONLY_NEW_M12_7_FILES", "status": "PASS" if not unexpected and not th else "FAIL",
                  "observed": {"base": BASE, "unexpected": unexpected, "thresholds_py_changed": th}})
    prov_bad = []
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f))
            if "provenance" not in d.columns or "train_source" not in d.columns:
                prov_bad.append(f"{f}: missing column")
                continue
            vals = set(d["provenance"].dropna())
            if not vals <= {PROV_SIM, PROV_REAL}:
                prov_bad.append(f"{f}: {vals}")
            if f in (P + "sim_params.csv", P + "warning_sim.csv", P + "warning_loss.csv", P + "threshold_sweep_val.csv") \
                    and vals != {PROV_SIM}:
                prov_bad.append(f"{f}: expected only {PROV_SIM}")
            if f in (P + "forecast_real.csv", P + "noise_estimates.csv") and vals != {PROV_REAL}:
                prov_bad.append(f"{f}: expected only {PROV_REAL}")
    pq = pd.read_parquet(os.path.join(OUT, P + "sim_nodes.parquet"), columns=["provenance"])
    if set(pq["provenance"]) != {PROV_SIM}:
        prov_bad.append("sim_nodes.parquet")
    gates.append({"gate_id": "G6_PROVENANCE", "status": "PASS" if not prov_bad else "FAIL", "observed": prov_bad or "ok"})
    overall = "PASS" if all(x["status"] == "PASS" for x in gates) else "FAIL"
    gate_r = {"gate_id": "R_REALISM", "status": "PASS" if r_ok else "FAIL", "sim_round": SIM_ROUND,
              "failing": rdf[(rdf["source"] == "SIM_TRAIN") & ~rdf["pass"].astype(bool)][["channel", "metric", "value"]]
              .to_dict("records")}
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_7", "overall_status": overall, "plan_commit": plan_commit, "deviations_commit": dev_commit,
                           "gates": gates, "gate_R": gate_r, "failure_rate_train_val": rate, "failed_per_group": by,
                           "verdict_Q1": q1, "verdict_Q2": q2}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "pyarrow", "matplotlib")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"sim_round": SIM_ROUND, "sim_ranges": SIM_RANGES, "noise_ranges": nr, "n_bins": N_BINS, "sim_start": str(SIM_START),
           "local_utc_offset_h": LOCAL_UTC_OFFSET_H, "groups": GROUPS, "seed_base": SEED_BASE, "horizons": HORIZONS,
           "feature_names": FEATURE_NAMES, "since_cap": CAP, "hgb": HGB, "window_bins": WIN, "episode_gap_bins": EP_GAP,
           "tilt_lag_bins": TILT_LAG, "fa_max_per_30d": FA_MAX, "theta_grid": [0, 100, 1], "tau_grid": [0.05, 5.0, 0.05],
           "loss_ge": LOSS_GE, "seeds": SEEDS, "deformation": "v = A*max(0, theta60 - theta_crit)^n * exp(D/D0) (D2)",
           "theta_crit": "theta_s_60 - delta (D1)", "physics_checks": phys, "provenance_sim": PROV_SIM,
           "provenance_real": PROV_REAL}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2, default=str) + "\n")
    log(f"m12_7 done: {overall}; R {'PASS' if r_ok else 'FAIL'}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
    if stage == "full":
        mirror()


def mirror():
    dst = "artifacts/results/m12_7"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(OUT)):
        if not f.endswith(".parquet"):
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "sim", "full", "devfull"], required=True)
    ap.add_argument("--out", default=None, help="output dir for --stage devfull (pipeline test on dev seeds)")
    a = ap.parse_args()
    if a.stage == "devfull" and not a.out:
        raise SystemExit("--stage devfull needs --out outside results/")
    main(a.stage, a.out if a.stage == "devfull" else None)
