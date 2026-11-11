"""Causal input features for the virtual PWP sensor (PA-2 common inputs). Every value at bin i uses bins <= i only.

A series is a regular grid (10 min for D2/D4, 1 h for D3) with arrays vwc, rain, target; see `Series`.
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

FEATURES = ["vwc", "dvwc_1h", "dvwc_6h", "rain_1h", "rain_6h", "rain_24h", "rain_72h", "t_since_sat_h", "depth_cm"]
THETA_INIT_DAYS = 14
SEQ_HOURS = 72


@dataclass
class Series:
    sid: str
    station: str
    depth_cm: float
    step_h: float
    t: pd.DatetimeIndex
    vwc: np.ndarray
    rain: np.ndarray
    target: np.ndarray
    cache: dict = field(default_factory=dict, repr=False)

    def __len__(self):
        return len(self.t)


def nb(step_h, hours):
    return max(1, int(round(hours / step_h)))


def theta_bounds(vwc, step_h):
    """theta_r(t), theta_s(t): expanding 1% / 99% quantiles of VWC from the series start to t. During the first
    14 days: expanding min / max (causal; pinned in pwp1_2_plan.md, E.2)."""
    s = pd.Series(np.asarray(vwc, float))
    lo = s.expanding(min_periods=1).quantile(0.01).to_numpy().copy()
    hi = s.expanding(min_periods=1).quantile(0.99).to_numpy().copy()
    init = np.arange(len(s)) < nb(step_h, THETA_INIT_DAYS * 24)
    lo[init] = s.expanding(min_periods=1).min().to_numpy()[init]
    hi[init] = s.expanding(min_periods=1).max().to_numpy()[init]
    return lo, hi


def saturation(vwc, lo, hi):
    v = np.asarray(vwc, float)
    span = hi - lo
    with np.errstate(invalid="ignore", divide="ignore"):
        S = np.clip((v - lo) / span, 0.0, 1.0)
    S[~(span >= 0.01)] = np.nan
    S[np.isnan(v)] = np.nan
    return S


def rolling_sum(x, k):
    """Trailing sum over k bins; NaN unless >= 90% of the bins are valid."""
    return pd.Series(x).rolling(k, min_periods=int(np.ceil(0.9 * k))).sum().to_numpy()


def lag_diff(x, k):
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    out[k:] = x[k:] - x[:-k]
    return out


def time_since_touch(vwc, hi, step_h):
    """Hours since the last bin j <= i with VWC_j >= theta_s(j); NaN before the first touch."""
    touch = np.asarray(vwc) >= hi
    idx = np.where(touch, np.arange(len(touch)), -1)
    last = np.maximum.accumulate(idx)
    out = (np.arange(len(touch)) - last) * step_h
    return np.where(last >= 0, out, np.nan)


def series_features(s: Series):
    if "feat" in s.cache:
        return s.cache["feat"]
    lo, hi = theta_bounds(s.vwc, s.step_h)
    f = pd.DataFrame({
        "vwc": s.vwc,
        "dvwc_1h": lag_diff(s.vwc, nb(s.step_h, 1)),
        "dvwc_6h": lag_diff(s.vwc, nb(s.step_h, 6)),
        "rain_1h": rolling_sum(s.rain, nb(s.step_h, 1)),
        "rain_6h": rolling_sum(s.rain, nb(s.step_h, 6)),
        "rain_24h": rolling_sum(s.rain, nb(s.step_h, 24)),
        "rain_72h": rolling_sum(s.rain, nb(s.step_h, 72)),
        "t_since_sat_h": time_since_touch(s.vwc, hi, s.step_h),
        "depth_cm": float(s.depth_cm),
    })[FEATURES]
    s.cache["feat"] = f
    s.cache["S"] = saturation(s.vwc, lo, hi)
    return f


def series_S(s: Series):
    series_features(s)
    return s.cache["S"]


def hourly_means(x, step_h):
    """Trailing 1 h mean at every bin (NaN if the hour has no valid bin)."""
    k = nb(step_h, 1)
    return pd.Series(np.asarray(x, float)).rolling(k, min_periods=1).mean().to_numpy()


def sequences(s: Series, idx):
    """LSTM input for bins idx: (n, 72, 2) hourly means of (VWC, rain) for the 72 hours ending at the bin (oldest
    first), and (n, 2) static (VWC(t), depth). Gaps are filled causally (A2: every model must predict on the common
    mask): an hour without VWC takes the last earlier hourly VWC; hours before the first VWC of the series take that
    first value (it is <= t whenever VWC(t) is valid); an hour without rain, or before the series start, is 0 mm.
    Rows still containing NaN (no VWC at or before t, or VWC(t) missing) are flagged False in the returned mask."""
    k = nb(s.step_h, 1)
    hv = pd.Series(hourly_means(s.vwc, s.step_h)).ffill().to_numpy().copy()
    first = np.flatnonzero(~np.isnan(hv))
    if len(first):
        hv[: first[0]] = hv[first[0]]
    hr = np.nan_to_num(hourly_means(s.rain, s.step_h), nan=0.0)
    idx = np.asarray(idx)
    offs = k * np.arange(SEQ_HOURS - 1, -1, -1)
    pos = idx[:, None] - offs[None, :]
    before = pos < 0
    pos = np.clip(pos, 0, None)
    seq = np.stack([hv[pos], np.where(before, 0.0, hr[pos])], axis=-1)
    stat = np.stack([s.vwc[idx], np.full(len(idx), float(s.depth_cm))], axis=-1)
    ok = ~np.isnan(seq).any(axis=(1, 2)) & ~np.isnan(stat).any(axis=1)
    if len(first):
        ok &= idx >= first[0]
    return seq, stat, ok


RAIN_FEATS = ["rain_1h", "rain_6h", "rain_24h", "rain_72h"]


def eval_mask(s: Series, after_calib):
    """A2 common evaluation mask: target valid, VWC valid, every rain feature valid, after the calibration window."""
    f = series_features(s)
    m = ~np.isnan(s.target) & ~np.isnan(s.vwc) & np.asarray(after_calib, bool)
    for c in RAIN_FEATS:
        m &= f[c].notna().to_numpy()
    return m


def hour_mask(s: Series):
    """Training samples are taken at whole hours."""
    return np.asarray((s.t.minute == 0) & (s.t.second == 0))
