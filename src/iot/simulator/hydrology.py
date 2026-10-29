"""Three buckets (20/40/60 cm) and exp(D/D0) deformation of the m13_1 simulator.

Ported from experiments/iot/m12/run_m12_7_forecast_warning.py (hydrology, m12_7 D1-D2), body unchanged, water
balance and theta bound assertions kept. Failure is simulated: D >= D_fail when theta60 stays above theta_crit; it is
not a real event.
"""
import math

import numpy as np

from src.iot.simulator.params import SIM_RANGES

LOCAL_UTC_OFFSET_H = 7  # diurnal forcing in local solar time (m12_7 D3)


def local_hour(n):
    """Local solar hour of bin t, for a series that starts at 00:00 UTC."""
    return ((np.arange(n) % 144) / 6.0 + LOCAL_UTC_OFFSET_H) % 24


def sun_forcing(n):
    return np.maximum(0.0, np.sin(2 * np.pi * (local_hour(n) - 6) / 24))


def hydrology(p, rain_mm, sun):
    """Returns (theta (m, 3), D (m,), t_f or None, water balance terms). Stops at failure: m = t_f."""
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
