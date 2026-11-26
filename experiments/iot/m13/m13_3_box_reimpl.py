"""m13_3 BOX_NHAT_REIMPL: re-implementation of the soil-box simulation M1-M5 of Hoang Khac Anh Nhat.

Phần hộp đất là bản cài đặt lại mô phỏng M1–M5 của Hoàng Khắc Anh Nhật (repo HoangKhacAnhNhat/simulation, commit
a11fa63); phương trình, hằng số và kịch bản là của tác giả.

Written from results/m13_3/m13_3_box_params_source.md (the author's document, and his code only where the document
lacks a detail; every such item is listed there with file and line). No code was copied; no physics added, no constant
changed. Every output is SIMULATED_SENSOR; the PWP is a function of theta (M3), the IMU follows a fixed time schedule
(M4-A1) and the M5 labels are rules on the M2-M4 channels. Experimental prototype; no operational claim.
"""
import numpy as np
import pandas as pd

# ---- scenarios and clock (params source section 1-2)
INTENSITIES = {"LOW": 20.0, "HIGH": 40.0}  # mm/h
DURATIONS = (10.0, 20.0, 30.0)  # min
DT_MIN, T_RAIN0, POST_MIN = 1.0, 10.0, 120.0
# ---- M2 (section 3)
TH_MIN, TH_MAX, TH0, R_REF, K_IN, K_D = 0.10, 0.45, 0.15, 40.0, 0.025, 0.003
# ---- M3 (section 4)
TAU_MIN, TH_CRIT, K_G, K_R, U_CAP, U0 = 8.0, 0.18, 0.18, 0.008, 8.0, 0.0
# ---- M4-A1/A2 (section 5-6)
M4_SEED, FS_HZ, M4_TOTAL_MIN, WIN_N, G = 42, 10, 240, 100, 9.80665
STATES = ("STABLE", "WATER_ACCUMULATION", "DEFORMATION", "SLIDING")
STATE_START_MIN = {"WATER_ACCUMULATION": 10.0, "DEFORMATION": 180.0, "SLIDING": 230.0}
RAMP_MIN = {"DEFORMATION": 8.0, "SLIDING": 1.5}
AMP = {"STABLE": 0.003, "WATER_ACCUMULATION": 0.004, "DEFORMATION": 0.025, "SLIDING": 0.18}
F1, F2 = 0.7, 2.0
SD_ACC, SD_GYRO = 0.002, 0.03
LSB_ACC, LSB_GYRO = 16384.0, 131.0
# ---- C2 (section 7)
U_ONSET, U_FULL, TAU_M = 0.5, 3.2, 2.0
# ---- M5 (section 8)
A_DEF, A_SLIDE, W_THR, U_THR = 0.25, 0.75, 0.01, 0.05
DEF_ON, DEF_OFF, SLIDE_ON, SLIDE_OFF, DWELL_MIN = 0.25, 0.15, 0.75, 0.60, 2.0


def scenarios():
    """{scenario_id: (intensity mm/h, duration min)} in sorted id order (= fold_loso 0-5)."""
    out = {f"{lvl}_{r:g}mmh_{d:g}min": (r, d) for lvl, r in INTENSITIES.items() for d in DURATIONS}
    return dict(sorted(out.items()))


def m1_rain(intensity, duration):
    """Time axis 0 .. t_s + T_r + 120 min (both ends) and constant rain on [t_s, t_s + T_r)."""
    t = np.arange(0.0, T_RAIN0 + duration + POST_MIN + DT_MIN, DT_MIN)
    r = np.where((t >= T_RAIN0) & (t < T_RAIN0 + duration), intensity, 0.0)
    return t, r


def m2_theta(r):
    th = np.empty(len(r))
    th[0] = TH0
    for i in range(1, len(r)):
        rate = K_IN * (r[i - 1] / R_REF) * (TH_MAX - th[i - 1]) - K_D * (th[i - 1] - TH_MIN)
        th[i] = min(max(th[i - 1] + DT_MIN * rate, TH_MIN), TH_MAX)
    return th


def wetness(thd):
    return np.clip((thd - TH_CRIT) / (TH_MAX - TH_CRIT), 0.0, 1.0)


def m3_pressure(t, th):
    """Delayed theta (tau) and positive pore pressure u driven by the wetness of the delayed theta (explicit Euler)."""
    n = len(th)
    thd, u = np.empty(n), np.empty(n)
    thd[0], u[0] = th[0], U0
    for i in range(1, n):
        dt = t[i] - t[i - 1]
        thd[i] = min(max(thd[i - 1] + dt * (th[i - 1] - thd[i - 1]) / TAU_MIN, 0.0), TH_MAX)
        w_prev = wetness(thd[i - 1])
        u[i] = min(max(u[i - 1] + dt * (K_G * w_prev * (1.0 - u[i - 1] / U_CAP) - K_R * u[i - 1]), 0.0), U_CAP)
    w = wetness(thd)
    return thd, w, u, K_G * w * (1.0 - u / U_CAP), K_R * u


def ramp(x, x0, width):
    z = np.clip((x - x0) / width, 0.0, 1.0)
    return z * z * (3.0 - 2.0 * z)


def m4_raw(seed=M4_SEED):
    """M4-A1: one 240-min 10 Hz stream (shared by all scenarios; independent of rain and PWP)."""
    rng = np.random.default_rng(seed)
    n = int(M4_TOTAL_MIN * 60 * FS_HZ)
    ts = np.arange(n, dtype=np.float64) / FS_HZ
    tm = ts / 60.0
    state = np.full(n, STATES[0], dtype=object)
    for s in STATES[1:]:
        state[tm >= STATE_START_MIN[s]] = s
    tilt = (0.15 + 0.05 * np.sin(2 * np.pi * ts / 180.0)
            + 4.0 * ramp(tm, STATE_START_MIN["DEFORMATION"], RAMP_MIN["DEFORMATION"])
            + 8.0 * ramp(tm, STATE_START_MIN["SLIDING"], RAMP_MIN["SLIDING"]))
    phi = np.deg2rad(tilt)
    amp = np.array([AMP[s] for s in state])
    ph = rng.uniform(0, 2 * np.pi, size=3)
    w1, w2 = 2 * np.pi * F1 * ts, 2 * np.pi * F2 * ts
    acc = np.column_stack([G * np.sin(phi) + amp * (np.sin(w1 + ph[0]) + 0.25 * np.sin(w2 + ph[1])),
                           amp * 0.7 * np.sin(w1 + ph[1]),
                           G * np.cos(phi) + amp * 0.5 * np.sin(w2 + ph[2])])
    gyro = np.column_stack([0.015 * np.sin(2 * np.pi * 0.15 * ts) + amp * 8 * np.sin(w1),
                            np.gradient(tilt, 1.0 / FS_HZ) + amp * 5 * np.sin(w2 + ph[1]),
                            0.01 * np.cos(2 * np.pi * 0.1 * ts) + amp * 3 * np.sin(w1 + ph[2])])
    acc = acc + rng.normal(0, SD_ACC, size=(n, 3))
    gyro = gyro + rng.normal(0, SD_GYRO, size=(n, 3))

    def counts(x):
        return np.clip(np.rint(x), -32768, 32767).astype(np.int16)

    out = pd.DataFrame({"time_s": ts, "time_min": tm, "state": state, "tilt_deg": tilt})
    for k, ax in enumerate("xyz"):
        out[f"a{ax}_ms2"] = acc[:, k]
    for k, ax in enumerate("xyz"):
        out[f"g{ax}_degs"] = gyro[:, k]
    for k, ax in enumerate("xyz"):
        out[f"a{ax}_raw"] = counts(acc[:, k] / G * LSB_ACC)
    for k, ax in enumerate("xyz"):
        out[f"g{ax}_raw"] = counts(gyro[:, k] * LSB_GYRO)
    return out


def m4_features(raw):
    """M4-A2: non-overlapping windows of 100 samples (10 s)."""
    n_win = len(raw) // WIN_N
    assert n_win * WIN_N == len(raw)

    def win(x):
        return np.asarray(x, float).reshape(n_win, WIN_N)

    phi = np.deg2rad(raw["tilt_deg"].to_numpy())
    a = raw[["ax_ms2", "ay_ms2", "az_ms2"]].to_numpy()
    dyn = np.sqrt((a[:, 0] - G * np.sin(phi)) ** 2 + a[:, 1] ** 2 + (a[:, 2] - G * np.cos(phi)) ** 2)
    mag = np.sqrt((a ** 2).sum(1))
    gm = np.sqrt((raw[["gx_degs", "gy_degs", "gz_degs"]].to_numpy() ** 2).sum(1))
    st = raw["state"].to_numpy().reshape(n_win, WIN_N)
    assert (st == st[:, :1]).all(), "a window crosses a state boundary"
    d2, d1 = win(dyn ** 2).mean(1), win(dyn).mean(1)
    return pd.DataFrame({"time_min": win(raw["time_min"]).mean(1), "state": st[:, 0],
                         "acc_mean_g": win(mag).mean(1) / G, "dyn_rms_g": np.sqrt(d2) / G,
                         "dyn_var_m2s4": np.maximum(d2 - d1 ** 2, 0.0), "gyro_rms_degs": np.sqrt(win(gm ** 2).mean(1)),
                         "tilt_mean_deg": win(raw["tilt_deg"]).mean(1)})


FEAT_COLS = ("acc_mean_g", "dyn_rms_g", "dyn_var_m2s4", "gyro_rms_degs", "tilt_mean_deg")


def c2_coupling(t, u):
    drive = np.clip((np.maximum(u, 0.0) - U_ONSET) / (U_FULL - U_ONSET), 0.0, 1.0)
    act = np.zeros(len(u))
    for i in range(1, len(u)):
        alpha = 1.0 - np.exp(-max(t[i] - t[i - 1], 0.0) / TAU_M)
        act[i] = act[i - 1] + alpha * (drive[i] - act[i - 1])
    state = np.select([act >= 0.75, act >= 0.25, act > 0],
                      ["SLIDING_RESPONSE", "DEFORMATION_RESPONSE", "EARLY_RESPONSE"], "NO_MOTION_RESPONSE")
    return {"drive": drive, "act": act, "rms": 0.00052 + 0.002445 * act + 0.017430 * act ** 2,
            "gyro": 0.060 + 0.18 * act + 1.20 * act ** 2, "tilt": 0.15 + 4.0 * act + 8.0 * act ** 2, "state": state}


def m5a(act, w, u, r):
    return np.select([act >= A_SLIDE, act >= A_DEF, (r > 0) | (w > W_THR) | (u >= U_THR)],
                     ["SLIDING", "DEFORMATION", "WATER_ACCUMULATION"], "STABLE")


def _m5b_next(cur, act, w, u, r):
    """Adjacent candidate state from the current state (entry and exit thresholds differ: hysteresis)."""
    wet = r > 0 or w > W_THR or u >= U_THR
    if cur == "STABLE":
        return "WATER_ACCUMULATION" if wet else cur
    if cur == "WATER_ACCUMULATION":
        return "DEFORMATION" if act >= DEF_ON else ("STABLE" if not wet else cur)
    if cur == "DEFORMATION":
        return "SLIDING" if act >= SLIDE_ON else ("WATER_ACCUMULATION" if act < DEF_OFF else cur)
    return "DEFORMATION" if act < SLIDE_OFF else cur


def m5b(t, act, w, u, r):
    """State machine with a 2-min continuous dwell before a candidate is accepted; first row STABLE."""
    out = [STATES[0]]
    cur, cand, held = STATES[0], None, 0.0
    for i in range(1, len(t)):
        nxt = _m5b_next(cur, act[i], w[i], u[i], r[i])
        if nxt == cur:
            cand, held = None, 0.0
        else:
            if nxt != cand:
                cand, held = nxt, 0.0
            held += t[i] - t[i - 1]
            if held + 1e-12 >= DWELL_MIN:
                cur, cand, held = nxt, None, 0.0
        out.append(cur)
    return np.array(out, dtype=object)


def run_scenario(sid, feats, intensity, duration):
    """Full M1-M3 axis (t = 0 ..) and the integrated 1-min frame (t in the common interval with M4, i.e. t >= 1)."""
    t, r = m1_rain(intensity, duration)
    th = m2_theta(r)
    thd, w, u, gen, rel = m3_pressure(t, th)
    c2 = c2_coupling(t, u)
    full = pd.DataFrame({"scenario_id": sid, "time_min": t, "rain_mmh": r, "rain_cum_mm": np.cumsum(r * DT_MIN / 60.0),
                         "theta": th, "theta_rate": np.gradient(th, DT_MIN), "theta_d": thd, "wetness": w, "u": u,
                         "u_gen": gen, "u_rel": rel, "c2_drive": c2["drive"], "c2_act": c2["act"],
                         "c2_rms_g": c2["rms"], "c2_gyro_degs": c2["gyro"], "c2_tilt_deg": c2["tilt"],
                         "c2_state": c2["state"]})
    t4 = feats["time_min"].to_numpy()
    keep = (t >= t4.min()) & (t <= t4.max())
    g = full[keep].reset_index(drop=True)
    tt = g["time_min"].to_numpy()
    for c in FEAT_COLS:
        g[f"m4_{c}"] = np.interp(tt, t4, feats[c].to_numpy())
    g["m4_state"] = feats["state"].to_numpy()[np.abs(t4[None, :] - tt[:, None]).argmin(1)]
    a, ww, uu, rr = (g[c].to_numpy() for c in ("c2_act", "wetness", "u", "rain_mmh"))
    g["m5a_state"] = m5a(a, ww, uu, rr)
    g["m5b_state"] = m5b(tt, a, ww, uu, rr)
    return full, g


def run_all(seed=M4_SEED, only=None):
    """{'raw', 'feats', 'full': {sid: frame}, 'box': {sid: frame}} for every scenario (or the ids in `only`)."""
    raw = m4_raw(seed)
    feats = m4_features(raw)
    full, box = {}, {}
    for sid, (r0, d) in scenarios().items():
        if only is None or sid in only:
            full[sid], box[sid] = run_scenario(sid, feats, r0, d)
    return {"raw": raw, "feats": feats, "full": full, "box": box}
