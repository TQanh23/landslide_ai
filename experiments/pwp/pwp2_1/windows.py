"""pwp2_1: causal calibration-window rules and calibration forms K, K2, shrink (pwp2_1_plan.md, 3.1-3.3).

Exploratory (D2, D3, D4 already seen). Every rule returns a `Window`: list of [start, end) intervals in absolute
time, the tensiometer days (calendar length of the intervals, missing bins included) and flags. Adaptive rules decide
at the end of each calendar day counted from day 0 (day k = [day0 + k d, day0 + (k + 1) d)) and only read data before
the decision time. PA-2 code is imported, never modified.
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from experiments.pwp.common import models as MD
from experiments.pwp.common import splits as SP

DAY = pd.Timedelta(days=1)
CAP_DAYS = 90
K2_MIN_RANGE, G_LO, G_HI = 0.05, 0.25, 4.0
DRY_H, DRY_MM = 48.0, 1.0
SPLIT_W, SPLIT_LAST = 7, 83


@dataclass
class Window:
    intervals: list
    days: float
    flags: dict = field(default_factory=dict)

    def mask(self, t):
        t = pd.DatetimeIndex(t)
        m = np.zeros(len(t), bool)
        for a, b in self.intervals:
            m |= np.asarray((t >= a) & (t < b))
        return m


def day0_of(t, y, vwc):
    """3.1 (D2): day 0 = time of the first bin with a valid target and a valid VWC; None if there is none."""
    i = np.flatnonzero(~np.isnan(np.asarray(y, float)) & ~np.isnan(np.asarray(vwc, float)))
    return pd.DatetimeIndex(t)[i[0]] if len(i) else None


def vwc_range(vwc, m):
    """p95 - p5 of the valid VWC values in mask m; NaN if none."""
    v = np.asarray(vwc, float)[np.asarray(m, bool)]
    v = v[~np.isnan(v)]
    return float(np.percentile(v, 95) - np.percentile(v, 5)) if len(v) else np.nan


def w_fix(day0, C):
    return Window([(day0, day0 + C * DAY)], float(C))


def w_range(t, vwc, day0, r, cap=CAP_DAYS):
    """Extend to the end of the first day k (1..cap) with p95 - p5 of VWC over [day0, day0 + k d) >= r."""
    t = pd.DatetimeIndex(t)
    i0 = t.searchsorted(day0)
    for k in range(1, cap + 1):
        e = t.searchsorted(day0 + k * DAY)
        rg = vwc_range(vwc[i0:e], np.ones(e - i0, bool))
        if rg >= r:
            return Window([(day0, day0 + k * DAY)], float(k), {"cap": False})
    return Window([(day0, day0 + cap * DAY)], float(cap), {"cap": True})


def rain_event_spans(rain, step_h):
    """(first rainy bin, last rainy bin) of the pwp1 rain events (same grouping and acceptance as
    `splits.rain_events`, which returns the window end instead of the last rainy bin)."""
    r = np.asarray(rain, float)
    wet = np.flatnonzero(np.nan_to_num(r, nan=0.0) > 0)
    if len(wet) == 0:
        return []
    breaks = np.flatnonzero(np.diff(wet) >= int(round(SP.EVENT_GAP_H / step_h)))
    starts, lasts = np.r_[wet[0], wet[breaks + 1]], np.r_[wet[breaks], wet[-1]]
    out = []
    for a, b in zip(starts, lasts):
        seg = r[a:b + 1]
        if np.nansum(seg) >= SP.EVENT_MIN_MM and np.mean(~np.isnan(seg)) >= SP.EVENT_RAIN_VALID:
            out.append((int(a), int(b)))
    return out


def w_event(t, rain, day0, k, step_h, cap=CAP_DAYS):
    """Stop at the end of the calendar day containing the end of the 48 h dry period (< 1 mm, NaN as 0) that follows
    the k-th counted event starting at or after day 0. Cap at `cap` days."""
    t = pd.DatetimeIndex(t)
    rain = np.asarray(rain, float)
    i0, nd = t.searchsorted(day0), int(round(DRY_H / step_h))
    n = 0
    for a, last in rain_event_spans(rain, step_h):
        if a < i0:
            continue
        if last + 1 + nd > len(rain):
            break
        if np.nansum(rain[last + 1:last + 1 + nd]) < DRY_MM:
            n += 1
            if n == k:
                stop = t[last] + pd.Timedelta(hours=step_h) + pd.Timedelta(hours=DRY_H)
                days = int(np.ceil((stop - day0) / DAY))
                if days > cap:
                    break
                return Window([(day0, day0 + days * DAY)], float(days), {"cap": False, "n_events": n})
    return Window([(day0, day0 + cap * DAY)], float(cap), {"cap": True, "n_events": n})


def w_split(t, vwc, day0, d):
    """Window 1 = [day0, day0 + 7 d). At the end of each calendar day j = 8..82 (decision time t_j = day0 + j d), if
    |mean VWC over [t_j - 24 h, t_j) - mean VWC of window 1| >= d, window 2 = [t_j, t_j + 7 d). Else `no_revisit`."""
    t = pd.DatetimeIndex(t)
    v = np.asarray(vwc, float)
    w1 = (day0, day0 + SPLIT_W * DAY)
    a, b = t.searchsorted(w1[0]), t.searchsorted(w1[1])
    v1 = v[a:b][~np.isnan(v[a:b])]
    if len(v1):
        m1 = v1.mean()
        for j in range(SPLIT_W + 1, SPLIT_LAST):
            tj = day0 + j * DAY
            x = v[t.searchsorted(tj - DAY):t.searchsorted(tj)]
            x = x[~np.isnan(x)]
            if len(x) and abs(x.mean() - m1) >= d:
                return Window([w1, (tj, tj + SPLIT_W * DAY)], 2.0 * SPLIT_W, {"no_revisit": False, "t2": tj})
    return Window([w1], float(SPLIT_W), {"no_revisit": True})


# ---------------------------------------------------------------- calibration forms
def calib_K(raw, y, win, b_empty=0.0):
    return MD.calibrate(np.asarray(raw, float), np.asarray(y, float), win, b_empty)


def calib_K2(raw, y, win, rng, b_empty=0.0):
    """u = g raw + b by OLS over the window cells; only if VWC range >= 0.05 and g in [0.25, 4], else K.
    Returns (u, (g, b), fell_back_to_K)."""
    raw, y = np.asarray(raw, float), np.asarray(y, float)
    m = np.asarray(win, bool) & ~np.isnan(y) & ~np.isnan(raw)
    if rng >= K2_MIN_RANGE and m.sum() >= 2 and np.var(raw[m]) > 0:
        g, b = np.polyfit(raw[m], y[m], 1)
        if G_LO <= g <= G_HI:
            return g * raw + b, (float(g), float(b)), False
    u, b = calib_K(raw, y, win, b_empty)
    return u, (1.0, b), True


def shrink_weight(rng, kappa):
    n = 0.0 if np.isnan(rng) else rng / 0.01
    return 1.0 if n + kappa == 0 else n / (n + kappa)


def calib_shrink(raw, y, win, rng, kappa, b_tn, b_empty=0.0):
    """b = w b_window + (1 - w) b_prior, w = n / (n + kappa), n = VWC range / 0.01. Returns (u, b, w)."""
    _, b_cs = calib_K(raw, y, win, b_empty)
    w = shrink_weight(rng, kappa)
    b = w * b_cs + (1.0 - w) * b_tn
    return np.asarray(raw, float) + b, float(b), w
