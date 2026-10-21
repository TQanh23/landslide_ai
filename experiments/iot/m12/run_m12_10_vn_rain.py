"""m12_10: the m12_7/m12_8 simulator driven by GPM IMERG daily rain from northwest Vietnam; only the rain layer changes.

Plan: artifacts/decisions/m12_10_plan.md; deviations: artifacts/decisions/m12_10_deviations.md.
The simulator blocks, H (source S1, 6 h, 60 cm), the detectors and the scoring are imported unchanged from
run_m12_7_forecast_warning.py and run_m12_8_relative_warning.py; simulate_node_vn is a copy of m7.simulate_node with
only the rain block changed (D6). The input rain is HISTORICAL_REMOTE_SENSING (GPM IMERG daily, split into 10-min bins
by an assumed storm shape, D5); virtual nodes, events and alarms are SIMULATED_SENSOR. Noise ranges come from the
TRAIN half of Pukrongta (THIRD_PARTY_SENSOR) as in m12_7; nothing is evaluated on the Pukrongta TEST half.

Run from the repo root:
    python experiments/iot/m12/run_m12_10_vn_rain.py --stage dev      # dev seeds 9000+i, years 2017-2018, prints only
    python experiments/iot/m12/run_m12_10_vn_rain.py --stage devfull --out <scratch dir>  # pipeline test (D9)
    python experiments/iot/m12/run_m12_10_vn_rain.py --stage full     # official run
Writes results/m12_10/. Experimental prototype; no operational claim. Every lead time, detection rate and false alarm
is measured on simulated scenarios only.
"""
import argparse
import hashlib
import io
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

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_7_forecast_warning as m7  # noqa: E402  (simulator blocks, H, W3; unchanged)
import run_m12_8_relative_warning as m8  # noqa: E402  (events, relative detectors, scoring, Q2' rule; unchanged)
import run_m12_9_posthoc as m9  # noqa: E402  (paired frame, node-cluster bootstrap; unchanged)

tb, racd = m7.tb, m7.racd
OUT = "results/m12_10"
P = "m12_10_"
PLAN = "artifacts/decisions/m12_10_plan.md"
DEV = "artifacts/decisions/m12_10_deviations.md"
BASE = "4730cf7"  # plan header
M8_DIR = "artifacts/results/m12_8"
M7_SIM_CHECK = "artifacts/results/m12_7/m12_7_sim_check.json"
M7_S1_PAIRS_6H = m8.M7_S1_PAIRS_6H
PROV_SIM, PROV_RS = m7.PROV_SIM, "HISTORICAL_REMOTE_SENSING"
RS_GPM, RS_MARKOV = "HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily", "SIMULATED:markov_m12_7"
H6 = m7.HORIZONS["6h"]
N = m7.N_BINS
N_DAYS = N // 144
GPM_DIR = "satelite_data/data/gpm_imerg_csv"
SITES = ["YenBai_001", "LaiChau_001", "SonLa_001"]  # plan section 1 table order (D4)
GPM_SHA256_LF = {  # plan section 1; SHA256 of the LF-normalized content = git blob (D1)
    "YenBai_001": "5d57ca9e3e1695694af27f275e77a24aab4a0dbfb5b494e329482703c5fab136",
    "LaiChau_001": "f17bbcccf4dee4c6988108c8de43153419464300e94b488e9d3c00c083e585f6",
    "SonLa_001": "53ea47ee9efef3eb8fca24775d0dcfddd41db87e9ee9e461fb69bf48ab9631a6",
}
VAL_YEARS, TEST_YEARS = [2017, 2018], [2019, 2020, 2021, 2022, 2023]
MAX_OFFSET_DAYS = 93  # window inside 1 May - 30 Sep (153 days, 60-day window)
R_MIN = 0.1  # mm/day below which a day is dry (plan section 2)
T_MIN_H, T_MAX_H = 1 / 6, 24.0
WINDOW_SEED, START_SEED = 10000, 20000
SPLITS = ["triangle", "uniform24h", "block"]  # main split, descriptive (a), (b)
NODE_SETS, DEV_SETS = m8.NODE_SETS, m8.DEV_SETS
REL, DETECTORS, TEST_GROUPS = m8.REL, m8.DETECTORS, m8.TEST_GROUPS
FA_MAX, FA_TIME_MAX = m8.FA_MAX, m8.FA_TIME_MAX
PREEXISTING_UNTRACKED = m9.PREEXISTING_UNTRACKED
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


def ts(det):
    return "S1" if det == "W2" else "-"


# ----------------------------------------------------------------------------- GPM rain
def gpm_path(site):
    return f"{GPM_DIR}/{site}_gpm_imerg_data_crawl_2017-01-01_2023-12-31.csv"


def load_gpm():
    """G1 (D1, D2): LF-normalized SHA256, file unchanged against git, 2556 contiguous days, no NaN in May-Sep."""
    data, obs = {}, {}
    for site in SITES:
        p = gpm_path(site)
        with open(p, "rb") as f:
            raw = f.read()
        lf = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
        clean = subprocess.run(["git", "diff", "--quiet", "--", p]).returncode == 0
        df = pd.read_csv(p, parse_dates=["date"])
        days = df["date"]
        contiguous = len(df) == 2556 and days.iloc[0] == pd.Timestamp("2017-01-01") and bool(
            (days.diff().dropna() == pd.Timedelta("1D")).all())
        season = df[days.dt.month.between(5, 9)]
        nan_season = int(season[["rainfall_mm", "max_rainfall_intensity_mm_hr"]].isna().sum().sum())
        nan_rows = [str(d.date()) for d in df.loc[df[["rainfall_mm", "max_rainfall_intensity_mm_hr"]].isna().any(axis=1),
                                                  "date"]]
        obs[site] = {"sha256_lf": lf, "sha256_raw": hashlib.sha256(raw).hexdigest(), "sha256_ok": lf == GPM_SHA256_LF[site],
                     "git_clean": clean, "rows": len(df), "contiguous_2017_2023": contiguous,
                     "nan_may_sep": nan_season, "nan_dates": nan_rows}
        data[site] = df.set_index("date")[["rainfall_mm", "max_rainfall_intensity_mm_hr"]]
    ok = all(o["sha256_ok"] and o["git_clean"] and o["contiguous_2017_2023"] and o["nan_may_sep"] == 0
             for o in obs.values())
    return data, obs, ok


def node_name(seed_base, i):
    return f"VN{seed_base + i}"


def rain_windows(sets, years):
    """D3, D4: node k (by name) of a set gets site-year k mod |site-years|; start offset 0-93 days after 1 May."""
    rows = []
    for g, a, b in m7.GROUPS:
        if g == "TRAIN":
            continue
        sy = [(y, s) for y in years[g] for s in SITES]
        names = sorted(node_name(sb, i) for sb in sets[g] for i in range(a, b))
        for k, name in enumerate(names):
            seed = int(name[2:])
            year, site = sy[k % len(sy)]
            off = int(np.random.default_rng(WINDOW_SEED + seed).integers(0, MAX_OFFSET_DAYS + 1))
            start = pd.Timestamp(year=year, month=5, day=1) + pd.Timedelta(days=off)
            rows.append({"node_id": name, "group": g, "seed": seed, "k": k, "n_site_years": len(sy), "site": site,
                         "year": year, "start_offset_days": off, "start_date": str(start.date()),
                         "end_date": str((start + pd.Timedelta(days=N_DAYS - 1)).date())})
    return pd.DataFrame(rows)


def storm_cdf(u, kind):
    u = np.clip(u, 0.0, 1.0)
    if kind == "block":
        return u
    return np.where(u <= 0.5, 2 * u ** 2, 1 - 2 * (1 - u) ** 2)  # symmetric triangle


def split_rain(R, I, s, kind):
    """D5: daily rain R (mm), max intensity I (mm/h), start hours s (U[0, 24)) -> mm per 10-min bin over N bins.
    Returns (rain, dropped_mm, storm_sum_errors)."""
    rain = np.zeros(N)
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
        keep = idx < N
        rain[idx[keep]] += amt[keep]
        dropped += float(amt[~keep].sum())
    return rain, dropped, errs


def window_rain(win, gpm, kind):
    start = pd.Timestamp(win["start_date"])
    df = gpm[win["site"]].loc[start:start + pd.Timedelta(days=N_DAYS - 1)]
    assert len(df) == N_DAYS and not df.isna().any().any()
    s = np.random.default_rng(START_SEED + win["seed"]).uniform(0, 24, N_DAYS)
    rain, dropped, errs = split_rain(df["rainfall_mm"].to_numpy(), df["max_rainfall_intensity_mm_hr"].to_numpy(), s, kind)
    R = df["rainfall_mm"].to_numpy()
    return rain, {"rain_total_mm": float(R[R >= R_MIN].sum()), "n_rain_days": int((R >= R_MIN).sum()),
                  "dropped_mm": dropped, "max_storm_sum_err": max(errs) if errs else 0.0}


# ----------------------------------------------------------------------------- simulator (copy of m7.simulate_node)
def simulate_node_vn(i, seed_base, nr, rain_mm=None):
    """m7.simulate_node with only the rain block changed (D6). rain_mm=None: the m12_7 Markov rain (G2a).
    Otherwise the Markov draws (u, initial state, gamma depths with the same arguments) are drawn and discarded, so
    every later draw equals the m12_8 node with the same seed."""
    rng = np.random.default_rng(seed_base + i)
    p = m7.sample_params(i, rng, nr)
    p["seed"] = seed_base + i
    R = m7.SIM_RANGES
    n = m7.N_BINS
    index = pd.date_range(m7.SIM_START, periods=n, freq=tb.GRID)
    local_h = ((np.arange(n) % 144) / 6.0 + m7.LOCAL_UTC_OFFSET_H) % 24
    sun = np.maximum(0.0, np.sin(2 * np.pi * (local_h - 6) / 24))
    # rain: two-state Markov chain per bin, gamma depth on wet bins (drawn in every case)
    p_dw = 1.0 / p["storm_len_bins"]
    p_wd = p["rain_frac"] * p_dw / (1 - p["rain_frac"])
    u = rng.random(n)
    w = bool(rng.random() < p["rain_frac"])
    depth = rng.gamma(p["rain_gamma_shape"], p["rain_mean_mm"] / p["rain_gamma_shape"], n)
    if rain_mm is None:
        wet = np.empty(n, dtype=bool)
        for t in range(n):
            wet[t] = w
            w = (u[t] >= p_dw) if w else (u[t] < p_wd)
        rain_mm = np.where(wet, depth, 0.0)
    else:
        rain_mm = np.asarray(rain_mm, dtype=float)
        assert rain_mm.shape == (n,)
    theta, Dv, t_f, wb = m7.hydrology(p, rain_mm, sun)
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
        mag = m7.GLITCH_MIN + rng.exponential(p[f"glitch_excess_{d}"], n)
        sign = np.where(rng.random(n) < 0.5, -1.0, 1.0)
        dur = rng.geometric(1.0 / nr["glitch_mean_len"], n)  # D19: excursion length (bins)
        gl = np.zeros(n)
        for t in np.flatnonzero(g):
            gl[t:t + dur[t]] += sign[t] * mag[t]
        noise[:, j] = m7.ar1(n, rng, p[f"noise_phi_{d}"], p[f"noise_sigma_{d}"]) + gl
    n_st = int(rng.integers(R["n_stuck100_20cm"][0], R["n_stuck100_20cm"][1] + 1))
    stuck = []
    for _ in range(n_st):
        L = int(rng.integers(R["stuck100_len_bins"][0], R["stuck100_len_bins"][1] + 1))
        s = int(rng.integers(0, n - L))
        stuck.append((s, L))
    p["stuck100"] = ";".join(f"{s}:{L}" for s, L in stuck)
    zero = rng.random((n, 3)) < R["p_zero"]
    lost = m7.ge_lost(n, rng, p["loss_pi_bad"], p["loss_burst_bins"])
    n_out = int(rng.integers(R["n_outage"][0], R["n_outage"][1] + 1))
    outs = []
    for _ in range(n_out):
        L = int(rng.integers(R["outage_len_bins"][0], R["outage_len_bins"][1] + 1))
        s = int(rng.integers(0, n - L))
        lost[s:s + L] = True
        outs.append(f"{s}:{L}")
    p["outages"] = ";".join(outs)
    tilt_noise = m7.ar1(n, rng, p["tilt_noise_phi"], p["tilt_noise_sigma"])
    t_ar = m7.ar1(n, rng, R["temp_ar_phi"], R["temp_ar_sigma"])
    h_ar = m7.ar1(n, rng, R["rh_ar_phi"], R["rh_ar_sigma"])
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
    rext = m7.rain_ext((rain_mm[sl] > 0).astype(float)).astype(float)
    hh = local_h[sl]
    temp = np.rint(p["temp_mean"] + p["temp_amp"] * np.sin(2 * np.pi * (hh - 9) / 24) - 1.5 * rext + t_ar[sl])
    rh = np.clip(np.rint(p["rh_mean"] - p["rh_amp"] * np.sin(2 * np.pi * (hh - 9) / 24) + p["rh_rain_boost"] * rext
                         + h_ar[sl]), 0, 100)
    temp[lost_m] = np.nan
    rh[lost_m] = np.nan
    p.update(failed=t_f is not None, t_f_bin=t_f if t_f is not None else -1, n_bins=m,
             t_f_utc=str(index[t_f]) if t_f is not None else "", missing_frac=float(lost_m.mean()),
             rain_bin_frac=float((rain_mm[sl] > 0).mean()), n_reinstall=n_re, n_stuck100=n_st, n_outage=n_out)
    nd = m7.build_node(index[sl], X, labs, raindrop)
    nd.update(node=p["node_id"], i=i, group=p["group"], params=p, tilt=tilt, theta=theta, D=Dv, temp=temp, rh=rh,
              raindrop=raindrop, failed=t_f is not None, t_f=m, rain_input=rain_mm)
    return nd


def make_node_vn(i, seed_base, nr, rain_mm=None, win=None, split="markov", winfo=None):
    """As m8.make_node; name VN{seed} with GPM rain, SIM{seed} with the Markov rain (G2a)."""
    nd = simulate_node_vn(i, seed_base, nr, rain_mm)
    gpm = rain_mm is not None
    name = node_name(seed_base, i) if gpm else f"SIM{seed_base + i}"
    p = nd["params"]
    p["node_id"] = name
    winfo = winfo or {}
    p.update(rain_source=RS_GPM if gpm else RS_MARKOV, rain_split=split, site=win["site"] if gpm else "",
             year=win["year"] if gpm else -1, start_date=win["start_date"] if gpm else "",
             rain_total_mm=winfo.get("rain_total_mm", float(np.sum(nd["rain_input"]))),
             dropped_mm=winfo.get("dropped_mm", 0.0))
    nd.update(node=name, seed=seed_base + i, seed_base=seed_base, rain_source=p["rain_source"], rain_split=split)
    return nd


def node_specs(sets):
    return [(g, i, sb) for g, a, b in m7.GROUPS if g != "TRAIN" for sb in sets[g] for i in range(a, b)]


def generate_vn(sets, nr, wins, gpm, kind, groups=None):
    nodes, infos = [], []
    for g, i, sb in node_specs(sets):
        if groups and g not in groups:
            continue
        w = wins[node_name(sb, i)]
        rain, info = window_rain(w, gpm, kind)
        nodes.append(make_node_vn(i, sb, nr, rain, w, kind, info))
        infos.append({"node_id": node_name(sb, i), "split": kind, **info})
    return nodes, infos


# ----------------------------------------------------------------------------- tables and checks
def rain_row(rain, **kw):
    r1 = np.convolve(rain, np.ones(6), "valid")
    r3 = np.convolve(rain, np.ones(432), "valid")
    return {**kw, "mm_per_day": float(rain.sum() / N_DAYS), "rain_bin_frac": float((rain > 0).mean()),
            "max_1h_mm": float(r1.max()), "max_3d_mm": float(r3.max())}


def inv_velocity_r2(nd, events):
    """D7 (descriptive): R^2 of 1/v against t over the last danger run (last t_c to t_f) of a failed node."""
    if not nd["failed"] or not events:
        return np.nan, 0
    t_c = max(events)[0]
    v = np.diff(np.r_[0.0, nd["D"]])[t_c:]
    t = np.arange(len(v))
    ok = v > 0
    if ok.sum() < 3:
        return np.nan, int(ok.sum())
    return float(np.corrcoef(t[ok], 1 / v[ok])[0, 1] ** 2), int(ok.sum())


def params_equal_m12_8(nodes):
    """G2a: params of the rain_mm=None nodes equal m12_8_sim_params.csv in every m12_8 column (round-trip parse)."""
    buf = io.StringIO()
    m7.sim_params_table(nodes).to_csv(buf, index=False, lineterminator="\n")
    buf.seek(0)
    new = pd.read_csv(buf, float_precision="round_trip")
    old = pd.read_csv(os.path.join(M8_DIR, "m12_8_sim_params.csv"), float_precision="round_trip")
    if len(new) != len(old) or not set(old.columns) <= set(new.columns):
        return False, ["row count or columns differ"]
    bad = [c for c in old.columns if not new[c].equals(old[c])]
    return not bad, bad


def logic_checks():
    """Rain split on synthetic days (D5) and window bounds (D3)."""
    a, T, r = 3.37, 5.0, 10.0
    edges = np.arange(int(a * 6), int(math.ceil((a + T) * 6)) + 1) / 6.0
    exact = r * np.diff(storm_cdf((edges - a) / T, "triangle"))
    fine = np.linspace(a, a + T, 2_000_001)
    dens = np.interp(fine, [a, a + T / 2, a + T], [0, 2 * r / T, 0])
    num = np.array([np.trapezoid(dens[(fine >= e0) & (fine <= e1)], fine[(fine >= e0) & (fine <= e1)])
                    for e0, e1 in zip(edges[:-1], edges[1:])])
    assert np.max(np.abs(exact - num)) < 1e-3, np.max(np.abs(exact - num))
    R = np.zeros(N_DAYS)
    I = np.ones(N_DAYS)
    R[[0, 10, 59]] = [12.0, 0.05, 30.0]
    I[[0, 10, 59]] = [3.0, 1.0, 2.0]
    s = np.full(N_DAYS, 23.0)
    for kind in SPLITS:
        rain, dropped, errs = split_rain(R, I, s, kind)
        assert max(errs) < 1e-9 and len(rain) == N
        assert abs(rain.sum() + dropped - 42.0) < 1e-9, (kind, rain.sum(), dropped)
        assert rain[10 * 144:11 * 144].sum() == 0.0  # 0.05 mm < R_MIN: dry
    rain, dropped, _ = split_rain(R, I, s, "triangle")
    assert dropped > 0 and rain[24 * 6:].sum() > 0  # storm of day 0 (T = 8 h from 23:00) flows into day 1
    for off in (0, MAX_OFFSET_DAYS):
        st = pd.Timestamp("2019-05-01") + pd.Timedelta(days=off)
        en = st + pd.Timedelta(days=N_DAYS - 1)
        assert st >= pd.Timestamp("2019-05-01") and en <= pd.Timestamp("2019-09-30")
    assert pd.Timestamp("2019-05-01") + pd.Timedelta(days=MAX_OFFSET_DAYS + N_DAYS - 1) == pd.Timestamp("2019-09-30")
    return {"triangle_integral": "ok", "storm_sums": "ok", "dry_threshold": "ok", "midnight_overflow": "ok",
            "window_bounds": "ok"}


# ----------------------------------------------------------------------------- evaluation
def evaluate(test, sc, ev, thr):
    """m8 main, TEST part at 0 % loss, for a threshold dict {detector: value}."""
    ev_by, agg, ev_rows, node_rows, w3_by = {}, {}, [], [], {}
    for grp in TEST_GROUPS:
        nodes = [s for s in test if s["group"] == grp]
        for det in REL:
            er, nrows = m8.run_rel(nodes, sc, ev, det, thr[det])
            ev_by[(grp, det)], agg[(grp, det)] = er, m8.aggregate_rel(er, nrows)
            ev_rows += [{**r, "detector": det, "threshold": thr[det]} for r in er]
            node_rows += [{**r, "detector": det, "threshold": thr[det], "target": "danger_state"} for r in nrows]
        w3 = m7.run_detector(nodes, sc, "W3", thr["W3"])
        agg[(grp, "W3")] = m7.aggregate(w3)
        w3_by.update({r["node_id"]: r for r in w3})
        node_rows += [{**r, "detector": "W3", "threshold": thr["W3"], "target": "failure_m12_7"} for r in w3]
    return ev_by, agg, ev_rows, node_rows, w3_by


def summarize(tag, split, agg, q2p, ev_rows):
    """Rows of warning_summary.csv: per group x detector, then the paired Q2' rows with the node-cluster CI (D13)."""
    rows = []
    rs = RS_GPM
    for (grp, det), a in agg.items():
        flag = (a["fa_per_30d"] > FA_MAX or a.get("fa_time_frac", 0.0) > FA_TIME_MAX) if det in ("W1", "W2") else None
        rows.append({"part": "warning", "threshold_set": tag, "split": split, "group": grp, "detector": det,
                     "target": "failure_m12_7" if det == "W3" else "danger_state", **a,
                     "fa_constraint_exceeded": flag, "provenance": PROV_SIM, "rain_source": rs, "rain_split": split,
                     "train_source": ts(det)})
    df = pd.DataFrame(ev_rows)
    for k, v in q2p.items():
        a, b = k.split("_vs_")
        for grp, g in v["groups"].items():
            j = m9.paired_frame(df, grp, a, b)
            ci_node = list(m9.cluster_boot(j)) if len(j) else [None, None]
            d = j["diff"].to_numpy() if len(j) else np.array([])
            rows.append({"part": "paired", "threshold_set": tag, "split": split, "group": grp, "detector": k,
                         "n_paired": g["n_paired"], "n_paired_nodes": int(j["node_id"].nunique()) if len(j) else 0,
                         "median_diff_h": g["median_diff_h"], "ci95_event_lo_h": g["ci95_h"][0],
                         "ci95_event_hi_h": g["ci95_h"][1], "ci95_node_lo_h": ci_node[0], "ci95_node_hi_h": ci_node[1],
                         "n_a_earlier": int((d > 0).sum()), "n_equal": int((d == 0).sum()), "n_a_later": int((d < 0).sum()),
                         "lead_ok": g.get("lead_ok"), "detection_ok": g.get("detection_ok"), "fa_ok": g.get("fa_ok"),
                         "all_ok": g.get("all_ok"), "verdict": v["verdict"], "role": v["role"], "provenance": PROV_SIM,
                         "rain_source": rs, "rain_split": split, "train_source": "S1" if "W2" in k else "-"})
    return rows


def tag_rows(rows, tag, split):
    return [{**r, "threshold_set": tag, "provenance": PROV_SIM, "rain_source": RS_GPM if split != "markov" else RS_MARKOV,
             "rain_split": split, "train_source": ts(r["detector"])} for r in rows]


def group_counts(nodes, ev):
    out = {}
    for g in ("VAL",) + TEST_GROUPS:
        ss = [s for s in nodes if s["group"] == g]
        evs = [e for s in ss for e in ev[s["node"]]]
        out[g] = {"nodes": len(ss), "failed": int(sum(s["failed"] for s in ss)),
                  "events": sum(1 for e in evs if not e[2]), "excluded": sum(1 for e in evs if e[2])}
    return out


def vs_m12_8(vn, sim, ev_vn, ev_sim, er_vn, er_sim):
    """D12: VN{s} next to SIM{s} (same seed), m12_8 thresholds on both."""
    def per_node(er):
        df = pd.DataFrame(er)
        df = df[~df["excluded"].astype(bool)]
        return {(r.node_id, r.detector): r for r in
                df.groupby(["node_id", "detector"]).agg(n_det=("detected", "sum"), lead_med=("lead_h", "median")).reset_index().itertuples()}
    a, b = per_node(er_vn), per_node(er_sim)
    sim_by = {s["seed"]: s for s in sim}
    rows = []
    for s in vn:
        o = sim_by[s["seed"]]
        row = {"seed": s["seed"], "group": s["group"], "node_vn": s["node"], "node_m12_8": o["node"],
               "theta_crit": s["params"]["theta_crit"], "theta_crit_equal": s["params"]["theta_crit"] == o["params"]["theta_crit"]}
        for tag, nd, ev, d in (("vn", s, ev_vn, a), ("m12_8", o, ev_sim, b)):
            evs = ev[nd["node"]]
            row.update({f"{tag}_failed": nd["failed"], f"{tag}_t_f_h": nd["n"] / 6 if nd["failed"] else np.nan,
                        f"{tag}_n_events": sum(1 for e in evs if not e[2]), f"{tag}_n_excluded": sum(1 for e in evs if e[2]),
                        f"{tag}_rain_mm": float(np.sum(nd["rain_input"]))})
            for det in REL:
                r = d.get((nd["node"], det))
                row[f"{tag}_{det}_n_detected"] = int(r.n_det) if r is not None else 0
                row[f"{tag}_{det}_lead_median_h"] = float(r.lead_med) if r is not None else np.nan
        rows.append({**row, "provenance": PROV_SIM, "rain_source": RS_GPM, "rain_split": "triangle", "train_source": "S1 (W2)"})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- figures
def figures(test, ev, sc, aux, thr1, ev_vn_df, ev_qv2_df, wins):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "axes.labelsize": 7,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "pdf.fonttype": 42})
    W = 3.45

    def save(fig, name):
        fig.tight_layout(pad=0.5)
        for ext in ("pdf", "png"):
            fig.savefig(os.path.join(OUT, f"{P}{name}.{ext}"), dpi=200)
        plt.close(fig)

    # 1. lowest-name TEST_IN node with an evaluable event (D14), m12_8 thresholds
    cands = sorted((s for s in test if s["group"] == "TEST_IN" and any(not e[2] for e in ev[s["node"]])),
                   key=lambda s: s["node"])
    chosen = None
    if cands:
        ex = cands[0]
        chosen = ex["node"]
        t_c, t_e, _ = next(e for e in ev[ex["node"]] if not e[2])
        k0, k1 = max(0, t_c - 5 * 144), min(t_e + 2 * 144, ex["n"])
        real = pd.Timestamp(wins[ex["node"]]["start_date"]) + (ex["index"] - m7.SIM_START)  # GPM dates (D14)
        t = real[k0:k1]
        a = aux[ex["node"]]
        fig, axes = plt.subplots(3, 1, figsize=(W, 3.8), sharex=True, gridspec_kw={"height_ratios": [0.8, 1.6, 1]})
        axes[0].bar(t, ex["rain_input"][k0:k1], width=1 / 144, color="#4C72B0", lw=0)
        axes[0].set_ylabel("mm")
        axes[0].set_title(f"mưa GPM IMERG ({wins[ex['node']]['site'].split('_')[0]}, {wins[ex['node']]['year']}), "
                          "tách theo ô 10 phút")
        ax = axes[1]
        ax.plot(t, a["xt"][k0:k1], color="k", lw=0.8, label="x̃₆₀ (W1)")
        ax.plot(t, (a["xt"] + a["dhat"])[k0:k1], color="#55A868", lw=0.6, label="x̃₆₀ + Δ̂ (W2)")
        ax.plot(t, a["b"][k0:k1], color="0.55", lw=0.8, label="nền b(t)")
        for det, c in (("W1", "k"), ("W2", "#55A868")):
            ax.plot(t, (a["b"] + thr1[det])[k0:k1], color=c, lw=0.6, ls=":", label=f"b + ρ ({det}, ρ = {thr1[det]:g})")
        for k, (det, c) in enumerate((("W1", "k"), ("W2", "#55A868"))):
            st = m7.episode_starts(m7.alarm(sc[ex["node"]][det], thr1[det]))
            st = st[(st >= k0) & (st < k1)]
            ax.plot(real[st], np.full(len(st), 0.05 + 0.08 * k), "v", color=c, ms=4,
                    transform=ax.get_xaxis_transform())
        ax.set_ylabel("%")
        ax.legend(ncol=2, loc="upper left", frameon=False)
        axes[2].plot(t, ex["theta"][k0:k1, 2], color="0.3", lw=0.8, label="θ₆₀ thật")
        axes[2].axhline(ex["params"]["theta_crit"], color="#C44E52", lw=0.8, ls="--", label="θ_cr")
        axes[2].set_ylabel("%")
        axes[2].legend(loc="lower right", frameon=False)
        for s0, e0, _x in ev[ex["node"]]:
            if e0 > k0 and s0 < k1:
                for axx in axes:
                    axx.axvspan(real[max(s0, k0)], real[min(e0, k1) - 1], color="#C44E52", alpha=0.12, lw=0)
        axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
        fig.align_ylabels(axes)
        save(fig, "fig_example")

    # 2. paired W2 - W1 under Markov rain (m12_8) and GPM rain (QV1, QV2)
    ev8 = pd.read_csv(os.path.join(M8_DIR, "m12_8_warning_events.csv"))
    rows = (("mưa Markov\n(vòng hai)", ev8), ("mưa GPM,\nngưỡng giữ nguyên", ev_vn_df),
            ("mưa GPM,\nngưỡng chọn lại", ev_qv2_df))
    fig, axes = plt.subplots(3, 2, figsize=(W, 4.2), sharex=True, sharey=True)
    for r, (name, df) in enumerate(rows):
        for c, grp in enumerate(TEST_GROUPS):
            ax = axes[r, c]
            d = m9.paired_frame(df, grp)["diff"].to_numpy()
            ax.hist(np.clip(d, -15, 15), bins=np.arange(-15.5, 16, 1), color="#55A868")
            ax.axvline(0, color="k", lw=0.7)
            if len(d):
                ax.axvline(np.median(d), color="#C44E52", lw=1.0)
            med = f"{np.median(d):.1f}".replace(".", ",") if len(d) else "–"
            ax.text(0.03, 0.95, f"n = {len(d)}\nTV {med} h", transform=ax.transAxes, va="top")
            if r == 0:
                ax.set_title("TEST-in" if grp == "TEST_IN" else "TEST-out")
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        axes[r, 0].set_ylabel(f"{name}\nsố sự kiện")
    for c in range(2):
        axes[2, c].set_xlabel("lead W2 − lead W1 (h)")
    save(fig, "fig_paired")
    return chosen


# ----------------------------------------------------------------------------- main
def main(stage, out=None):
    global OUT
    if out:
        OUT = out  # devfull only
    t_start = time.time()
    gates = []
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m12_10 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; "
        f"m12_7 SIM_ROUND {m7.SIM_ROUND}")
    m7.forecast_eval = m8.forbidden  # G4: no evaluation on the Pukrongta TEST half
    checks = logic_checks()
    phys = m7.physics_checks()
    log(f"logic checks: {checks}; m12_7 physics checks: {phys}")

    # ---- G1
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    gpm, gpm_obs, gpm_ok = load_gpm()
    if not (sha_ok and gpm_ok):
        raise SystemExit(f"G1 FAIL: pukrongta {sha_ok}, gpm {json.dumps(gpm_obs)}")
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)  # TRAIN half only (m12_7 D6)
    del real
    with open(M7_SIM_CHECK, encoding="utf-8") as f:
        nr_ok = json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"]
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if sha_ok and gpm_ok and nr_ok else "FAIL",
                  "observed": {"pukrongta_sha256": obs, "gpm": gpm_obs, "noise_ranges_equal_m12_7": nr_ok}})
    log(f"G1 {gates[0]['status']}; GPM LF sha256 ok {all(o['sha256_ok'] for o in gpm_obs.values())}; "
        f"noise ranges equal m12_7: {nr_ok}")

    dev = stage in ("dev", "devfull")
    sets = DEV_SETS if dev else NODE_SETS
    years = ({g: VAL_YEARS for g in ("VAL",) + TEST_GROUPS} if dev  # D9: dev never touches TEST years
             else {"VAL": VAL_YEARS, "TEST_IN": TEST_YEARS, "TEST_OUT": TEST_YEARS})
    wdf = rain_windows(sets, years)
    wins = {r["node_id"]: r for r in wdf.to_dict("records")}

    # ---- VN nodes (main split), counts only
    t0 = time.time()
    vn, infos = generate_vn(sets, nr, wins, gpm, "triangle")
    ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in vn}
    counts = group_counts(vn, ev)
    log(f"generated {len(vn)} VN nodes in {time.time() - t0:.0f} s; events per group (true theta60, before any "
        f"warning evaluation): {json.dumps(counts)}")
    if stage == "dev":
        rows = [{"node_id": s["node"], "group": s["group"], "site": wins[s["node"]]["site"], "year": wins[s["node"]]["year"],
                 "failed": s["failed"], "n_bins": s["n"], "rain_mm": round(float(s["rain_input"].sum()), 1),
                 "events": [e[:2] for e in ev[s["node"]]]} for s in vn]
        print(pd.DataFrame(rows).to_string())
        return
    os.makedirs(OUT, exist_ok=True)

    # ---- G2
    train = [m8.make_node(i, 3000, nr) for i in range(24)]
    sim = [make_node_vn(i, sb, nr) for _, i, sb in node_specs(sets)]  # rain_mm=None: Markov rain (G2a)
    ref = [m8.make_node(i, sb, nr) for _, i, sb in node_specs(sets)]
    g2a_same = all(m7.same_sim(a, b) and a["node"] == b["node"] for a, b in zip(sim, ref))
    del ref
    if dev:
        g2a_params, bad = None, ["dev seeds: m12_8_sim_params.csv not comparable"]
    else:
        order = {s["node"]: k for k, s in enumerate(sim)}
        by_group = [s for g, _, _ in m7.GROUPS for s in (train if g == "TRAIN" else sorted(
            (x for x in sim if x["group"] == g), key=lambda x: order[x["node"]]))]
        g2a_params, bad = params_equal_m12_8(by_group)
    g2b_err = max(x["max_storm_sum_err"] for x in infos)
    g2b_len = all(len(s["rain_input"]) == N for s in vn)
    vn2, _ = generate_vn(sets, nr, wins, gpm, "triangle")
    g2c = all(m7.same_sim(a, b) for a, b in zip(vn, vn2)) and all(
        np.array_equal(a["rain_input"], b["rain_input"]) for a, b in zip(vn, vn2))
    del vn2
    s1_ok = all(s["seed_base"] == 3000 and s["i"] < 24 for s in train) and len(train) == 24
    models, n_pairs = m7.fit_models([m7.pairs(s, H6, np.ones(s["n"], dtype=bool))[:2] for s in train])
    model60 = models[2]
    log(f"models fitted (G4 checkpoint): S1 h={H6} n_pairs {n_pairs} (m12_7: {M7_S1_PAIRS_6H}); "
        f"nodes {sorted(s['node'] for s in train)}")
    g2 = g2a_same and g2a_params is not False and g2b_err < 1e-9 and g2b_len and g2c and n_pairs == M7_S1_PAIRS_6H
    gates.append({"gate_id": "G2_REPRODUCE_AND_SPLIT", "status": "PASS" if g2 else "FAIL",
                  "observed": {"a_markov_path_equals_m12_8_nodes": g2a_same, "a_params_equal_m12_8_sim_params": g2a_params,
                               "a_differing_columns": bad, "b_max_storm_sum_error_mm": g2b_err, "b_length_8640": g2b_len,
                               "c_generated_twice_equal": g2c, "d_n_pairs": n_pairs, "d_n_pairs_m12_7": M7_S1_PAIRS_6H}})
    log(f"G2 {gates[-1]['status']}; Markov path equal m12_8 {g2a_same}, params {g2a_params} {bad}; "
        f"storm sum err {g2b_err:.1e}; twice equal {g2c}")

    # ---- QV2 thresholds on VAL-VN (written before TEST)
    val = [s for s in vn if s["group"] == "VAL"]
    sc, aux = {}, {}
    for s in val:
        sc[s["node"]], aux[s["node"]] = m8.rel_scores(s, model60)
    thr_vn, sweep = m8.select_thresholds(val, sc, ev)
    sweep = sweep.assign(rain_source=RS_GPM, rain_split="triangle")
    write_csv(sweep, "threshold_sweep_val_vn.csv")
    write_text(os.path.join(OUT, P + "thresholds_vn.json"),
               json.dumps({"selected_on": "VAL-VN virtual nodes " + str([s["node"] for s in val]),
                           "val_site_years": sorted({(wins[s['node']]['site'], int(wins[s['node']]['year'])) for s in val}),
                           "rule": "m12_8 plan section 5 (unchanged)", "fa_max_per_30d": FA_MAX, "fa_time_max": FA_TIME_MAX,
                           "provenance": PROV_SIM, "rain_source": RS_GPM, "thresholds": thr_vn}, indent=2, default=float) + "\n")
    log(f"thresholds written (G4 checkpoint): QV2 {json.dumps({d: [v['threshold'], v['no_feasible']] for d, v in thr_vn.items()})}")
    with open(os.path.join(M8_DIR, "m12_8_warning_thresholds.json"), encoding="utf-8") as f:
        thr8 = {d: v["threshold"] for d, v in json.load(f)["thresholds"].items()}
    thr2 = {d: v["threshold"] for d, v in thr_vn.items()}

    # ---- TEST (0 % extra loss): QV1, QV2
    test = [s for s in vn if s["group"] in TEST_GROUPS]
    log("TEST warning evaluation starts")
    for s in test:
        sc[s["node"]], aux[s["node"]] = m8.rel_scores(s, model60)
    res = {}
    for tag, thr in (("QV1", thr8), ("QV2", thr2)):
        ev_by, agg, er, nrows, w3_by = evaluate(test, sc, ev, thr)
        res[tag] = {"ev_by": ev_by, "agg": agg, "ev_rows": er, "node_rows": nrows, "w3_by": w3_by,
                    "q2p": m8.q2p_verdict(ev_by, agg)}
    verdicts = {tag: {k: v["verdict"] for k, v in r["q2p"].items()} for tag, r in res.items()}
    log(f"TEST evaluation done; verdicts {json.dumps(verdicts)}")
    summ, ev_out, node_out = [], [], []
    for tag, r in res.items():
        summ += summarize(tag, "triangle", r["agg"], r["q2p"], r["ev_rows"])
        ev_out += tag_rows(r["ev_rows"], tag, "triangle")
        node_out += tag_rows(r["node_rows"], tag, "triangle")

    # ---- QV3: failures, vs m12_8, 1/v (D7, D12)
    fd = []
    for tag, r in res.items():
        f_ = m8.failure_descriptive(test, ev, r["ev_by"], r["w3_by"])
        if len(f_):
            r2 = {s["node"]: inv_velocity_r2(s, ev[s["node"]]) for s in test if s["failed"]}
            f_["inv_velocity_r2_last_run"] = [r2[n][0] for n in f_["node_id"]]
            f_["inv_velocity_n_bins"] = [r2[n][1] for n in f_["node_id"]]
            f_ = f_.assign(threshold_set=tag, rain_source=RS_GPM, rain_split="triangle")
        fd.append(f_)
    fdf = pd.concat(fd, ignore_index=True)
    sim_test = [s for s in sim if s["group"] in TEST_GROUPS]
    ev_sim = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in sim_test}
    sc_sim = {s["node"]: m8.rel_scores(s, model60)[0] for s in sim_test}
    _, _, er_sim, _, _ = evaluate(sim_test, sc_sim, ev_sim, thr8)
    if dev:
        m8_cross = None
    else:
        old = pd.read_csv(os.path.join(M8_DIR, "m12_8_warning_events.csv"))
        new = pd.DataFrame(er_sim)[["node_id", "t_c", "detector", "detected", "lead_h"]]
        mrg = old.merge(new, on=["node_id", "t_c", "detector"], suffixes=("", "_re"), how="outer", indicator=True)
        m8_cross = bool((mrg["_merge"] == "both").all() and (mrg["detected"] == mrg["detected_re"]).all()
                        and np.array_equal(mrg["lead_h"].to_numpy(float), mrg["lead_h_re"].to_numpy(float), equal_nan=True))
    vdf = vs_m12_8(test, sim_test, ev, ev_sim, res["QV1"]["ev_rows"], er_sim)
    log(f"QV3 written; m12_8 warning events recomputed equal: {m8_cross}")

    # ---- descriptive splits (a), (b): TEST only, QV1 thresholds (D8)
    alt_infos, alt_nodes = [], {}
    for kind in ("uniform24h", "block"):
        nodes, inf = generate_vn(sets, nr, wins, gpm, kind, groups=TEST_GROUPS)
        alt_infos += inf
        alt_nodes[kind] = nodes
        ev_k = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in nodes}
        sc_k = {s["node"]: m8.rel_scores(s, model60)[0] for s in nodes}
        ev_by, agg, er, nrows, _ = evaluate(nodes, sc_k, ev_k, thr8)
        q = m8.q2p_verdict(ev_by, agg)
        summ += summarize("QV1", kind, agg, q, er)
        ev_out += tag_rows(er, "QV1", kind)
        node_out += tag_rows(nrows, "QV1", kind)
        verdicts[f"QV1_{kind}"] = {k: v["verdict"] for k, v in q.items()}
        log(f"split {kind}: events {json.dumps(group_counts(nodes, ev_k))}; verdicts {json.dumps(verdicts[f'QV1_{kind}'])}")

    # ---- tables
    write_csv(pd.DataFrame(summ), "warning_summary.csv")
    write_csv(pd.DataFrame(ev_out), "warning_events.csv")
    write_csv(pd.DataFrame(node_out), "warning_nodes.csv")
    write_csv(fdf, "failure_descriptive.csv")
    write_csv(vdf, "vs_m12_8.csv")
    drop = pd.DataFrame(infos + alt_infos).pivot(index="node_id", columns="split", values="dropped_mm")
    wdf = wdf.assign(**{f"dropped_mm_{k}": wdf["node_id"].map(drop[k]) if k in drop else np.nan for k in SPLITS})
    wdf = wdf.assign(rain_total_mm=wdf["node_id"].map({x["node_id"]: x["rain_total_mm"] for x in infos}),
                     n_rain_days=wdf["node_id"].map({x["node_id"]: x["n_rain_days"] for x in infos}),
                     provenance=PROV_RS, rain_source=RS_GPM, rain_split="-", train_source="-")
    write_csv(wdf, "rain_windows.csv")
    rr = [rain_row(s["rain_input"], node_id=s["node"], group=s["group"], rain_split="triangle", provenance=PROV_RS,
                   rain_source=RS_GPM) for s in vn]
    rr += [rain_row(s["rain_input"], node_id=s["node"], group=s["group"], rain_split=k, provenance=PROV_RS,
                    rain_source=RS_GPM) for k, ns in alt_nodes.items() for s in ns]
    m_train = [simulate_node_vn(i, 3000, nr)["rain_input"] for i in range(24)]
    rr += [rain_row(r, node_id=f"SIM{3000 + i}", group="TRAIN", rain_split="markov", provenance=PROV_SIM,
                    rain_source=RS_MARKOV) for i, r in enumerate(m_train)]
    rr += [rain_row(s["rain_input"], node_id=s["node"], group=s["group"], rain_split="markov", provenance=PROV_SIM,
                    rain_source=RS_MARKOV) for s in sim]
    rdf = pd.DataFrame(rr).assign(row_type="node", train_source="-")
    med = (rdf.groupby(["group", "rain_split", "provenance", "rain_source"], sort=False)
           [["mm_per_day", "rain_bin_frac", "max_1h_mm", "max_3d_mm"]].median().reset_index()
           .assign(node_id="ALL", row_type="group_median", train_source="-"))
    write_csv(pd.concat([rdf, med], ignore_index=True), "rain_stats.csv")
    erows = []
    for s in vn:
        for k, (t_c, t_e, excl) in enumerate(ev[s["node"]]):
            erows.append({"node_id": s["node"], "group": s["group"], "seed": s["seed"], "index": s["i"],
                          "site": wins[s["node"]]["site"], "year": wins[s["node"]]["year"], "failed": s["failed"],
                          "n_bins": s["n"], "theta_crit": s["params"]["theta_crit"], "event_no": k, "t_c": t_c, "t_e": t_e,
                          "duration_h": (t_e - t_c) / 6, "excluded": excl, "provenance": PROV_SIM, "rain_source": RS_GPM,
                          "rain_split": "triangle", "train_source": "-"})
    write_csv(pd.DataFrame(erows), "events.csv")
    spt = m7.sim_params_table(train + vn)
    tr = spt["group"] == "TRAIN"
    spt.loc[tr, "rain_source"], spt.loc[tr, "rain_split"] = RS_MARKOV, "markov"  # H training nodes (Markov rain)
    write_csv(spt, "sim_params.csv")
    frames = []
    for s in val + test:
        a = aux[s["node"]]
        f = pd.DataFrame({"node_id": s["node"], "group": s["group"], "seed": s["seed"], "ts": s["index"]})
        for j, d in enumerate(m7.SOIL):
            f[d] = s["X"][:, j]
            f["label_" + d] = s["labs"][:, j]
        f["rain_mm"] = s["rain_input"][:s["n"]]
        f["theta_true_Soil60cm"], f["x_tilde_Soil60cm"], f["baseline"], f["delta_hat_6h"] = (
            s["theta"][:, 2], a["xt"], a["b"], a["dhat"])
        f["tilt"], f["D_mm"], f["provenance"], f["rain_source"] = s["tilt"], s["D"], PROV_SIM, RS_GPM
        frames.append(f)
    pd.concat(frames, ignore_index=True).to_parquet(os.path.join(OUT, P + "sim_nodes.parquet"), index=False)
    ev_df = pd.DataFrame(ev_out)
    fig_node = figures(test, ev, sc, aux, thr8, ev_df[(ev_df["threshold_set"] == "QV1") & (ev_df["rain_split"] == "triangle")],
                       ev_df[(ev_df["threshold_set"] == "QV2") & (ev_df["rain_split"] == "triangle")], wins)
    log(f"tables and figures written; example node {fig_node}")

    # ---- gates G3-G6
    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    gates.append({"gate_id": "G3_PYTEST_AND_SMOKE", "status": "PASS" if py.returncode == 0 and sm.returncode == 0 else "FAIL",
                  "observed": f"pytest exit {py.returncode} ({py.stdout.strip().splitlines()[-1] if py.stdout.strip() else ''}); "
                              f"smoke exit {sm.returncode}"})
    lines = [l.split(" ", 1)[1] for l in LOG]
    i_fit = next(i for i, l in enumerate(lines) if l.startswith("models fitted (G4 checkpoint)"))
    i_thr = next(i for i, l in enumerate(lines) if l.startswith("thresholds written (G4 checkpoint)"))
    i_test = next(i for i, l in enumerate(lines) if l.startswith("TEST warning evaluation starts"))
    val_years = sorted({int(wins[s["node"]]["year"]) for s in val})
    test_years = sorted({int(wins[s["node"]]["year"]) for s in test})
    years_ok = dev or not (set(val_years) & set(test_years))
    g4 = s1_ok and n_pairs == M7_S1_PAIRS_6H and i_fit < i_thr < i_test and years_ok
    gates.append({"gate_id": "G4_NO_LEAKAGE", "status": "PASS" if g4 else "FAIL",
                  "observed": {"H_fit_train_only": s1_ok, "log_order": {"fit": i_fit, "thresholds": i_thr, "test": i_test},
                               "pukrongta_test_evaluation": "m7.forecast_eval replaced by a guard that raises; not called",
                               "val_years": val_years, "test_years": test_years, "years_disjoint": years_ok}})
    changed = set(git("diff", "--name-only", BASE).splitlines()) | set(git("ls-files", "--others", "--exclude-standard").splitlines())
    unexpected = sorted(p_ for p_ in changed if p_ and "m12_10" not in p_ and p_ not in PREEXISTING_UNTRACKED)
    old_touched = sorted(p_ for p_ in changed if any(k in p_ for k in ("m12_7", "m12_8", "m12_9")))
    th = subprocess.run(["git", "diff", "--quiet", BASE, "--", "src/iot/quality/thresholds.py"]).returncode != 0
    gates.append({"gate_id": "G5_ONLY_NEW_M12_10_FILES", "status": "PASS" if not unexpected and not old_touched and not th else "FAIL",
                  "observed": {"base": BASE, "unexpected": unexpected, "m12_7_8_9_touched": old_touched,
                               "thresholds_py_changed": th, "preexisting_untracked_ignored": sorted(PREEXISTING_UNTRACKED)}})
    prov_bad = []
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f))
            if not {"provenance", "rain_source"} <= set(d.columns):
                prov_bad.append(f"{f}: missing column")
            elif not set(d["provenance"].dropna()) <= {PROV_SIM, PROV_RS} or d["provenance"].isna().any() \
                    or not set(d["rain_source"].dropna()) <= {RS_GPM, RS_MARKOV} or d["rain_source"].isna().any():
                prov_bad.append(f"{f}: {set(d['provenance'])} {set(d['rain_source'])}")
    pq = pd.read_parquet(os.path.join(OUT, P + "sim_nodes.parquet"), columns=["provenance", "rain_source"])
    if set(pq["provenance"]) != {PROV_SIM} or set(pq["rain_source"]) != {RS_GPM}:
        prov_bad.append("sim_nodes.parquet")
    gates.append({"gate_id": "G6_PROVENANCE", "status": "PASS" if not prov_bad else "FAIL", "observed": prov_bad or "ok"})
    overall = "PASS" if all(x["status"] == "PASS" for x in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_10", "overall_status": overall, "plan_commit": plan_commit,
                           "deviations_commit": dev_commit, "gates": gates, "events_per_group": counts,
                           "thresholds_QV1_m12_8": thr8, "thresholds_QV2_vn": thr2,
                           "no_feasible_QV2": {d: v["no_feasible"] for d, v in thr_vn.items()},
                           "m12_8_warning_events_recomputed_equal": m8_cross,
                           "verdict_QV1": res["QV1"]["q2p"], "verdict_QV2": res["QV2"]["q2p"],
                           "verdicts_all": verdicts}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "pyarrow", "matplotlib", "scipy")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "m12_7_sim_round": m7.SIM_ROUND, "node_sets": sets, "years": years, "sites": SITES,
           "gpm_files": {s: gpm_path(s) for s in SITES}, "gpm_sha256_lf": GPM_SHA256_LF,
           "window": {"days": N_DAYS, "season": "05-01..09-30", "max_offset_days": MAX_OFFSET_DAYS, "seed": f"{WINDOW_SEED} + seed"},
           "split": {"main": "triangle", "descriptive": ["uniform24h", "block"], "r_min_mm": R_MIN,
                     "duration_clip_h": [T_MIN_H, T_MAX_H], "start_seed": f"{START_SEED} + seed"},
           "noise_ranges": nr, "H": {"source": "S1", "h_bins": H6, "depth": "Soil60cm", "hgb": m7.HGB,
                                      "feature_names": m7.FEATURE_NAMES, "rain": RS_MARKOV},
           "thresholds_QV1": thr8, "m12_8_constants": {"J": m8.J, "baseline": [m8.BASE_LAG, m8.BASE_LEN, m8.BASE_MIN],
                                                       "merge_gap": m8.MERGE_GAP, "min_t_c": m8.MIN_TC, "pre_post": [m8.PRE, m8.POST],
                                                       "fa_pad": m8.FA_PAD},
           "logic_checks": checks, "physics_checks": phys, "provenance": [PROV_SIM, PROV_RS]}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2, default=str) + "\n")
    log(f"m12_10 done: {overall}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
    if stage == "full":
        mirror()


def mirror():
    dst = "artifacts/results/m12_10"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(OUT)):
        if not f.endswith(".parquet"):
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "devfull", "full"], required=True)
    ap.add_argument("--out", default=None, help="output dir for --stage devfull (pipeline test on dev seeds)")
    a = ap.parse_args()
    if a.stage == "devfull" and not a.out:
        raise SystemExit("--stage devfull needs --out outside results/")
    main(a.stage, a.out if a.stage == "devfull" else None)
