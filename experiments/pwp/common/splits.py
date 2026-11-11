"""Shared splitting helpers for the PWP branch (pwp1_x): rain events, calibration windows, folds.

Rules are fixed in experiments/pwp/pwp1_1/pwp1_1_plan.md (section D) and pwp1_2_plan.md.
"""
import numpy as np
import pandas as pd

EVENT_MIN_MM = 10.0
EVENT_GAP_H = 6.0
EVENT_TAIL_H = 24.0
EVENT_RAIN_VALID = 0.9
DAY_FRAC = 0.8


def bins_per_hour(step_h):
    return max(1, int(round(1.0 / step_h)))


def rain_events(rain, step_h):
    """Rain events on a regular grid. Rainy bins (> 0, NaN counted as 0) are grouped; a new event starts when the
    gap between consecutive rainy bins is >= 6 h. Kept if total >= 10 mm and rain is valid in >= 90% of the bins from
    first to last rainy bin. Returns a list of (first_rain_idx, window_end_idx_exclusive), window = last rain + 24 h."""
    r = np.asarray(rain, float)
    wet = np.flatnonzero(np.nan_to_num(r, nan=0.0) > 0)
    if len(wet) == 0:
        return []
    gap = int(round(EVENT_GAP_H / step_h))
    breaks = np.flatnonzero(np.diff(wet) >= gap)
    starts = np.r_[wet[0], wet[breaks + 1]]
    lasts = np.r_[wet[breaks], wet[-1]]
    tail = int(round(EVENT_TAIL_H / step_h))
    out = []
    for a, b in zip(starts, lasts):
        seg = r[a:b + 1]
        if np.nansum(seg) >= EVENT_MIN_MM and np.mean(~np.isnan(seg)) >= EVENT_RAIN_VALID:
            out.append((int(a), int(min(len(r), b + 1 + tail))))
    return out


def calib_day0(t, target, step_h, start=None):
    """First UTC day (from `start` if given) on which >= 80% of the day's bins have a valid target."""
    t = pd.DatetimeIndex(t)
    ok = pd.Series(~np.isnan(np.asarray(target, float)), index=t)
    if start is not None:
        ok = ok[ok.index >= pd.Timestamp(start)]
    per_day = ok.groupby(ok.index.floor("D")).sum()
    need = DAY_FRAC * 24 * bins_per_hour(step_h)
    good = per_day.index[per_day.to_numpy() >= need]
    return None if len(good) == 0 else good[0]


def calib_masks(t, day0, c_days):
    """(calibration mask, evaluation mask) for C days from day0. Bins before day0 are in neither."""
    t = pd.DatetimeIndex(t)
    end = day0 + pd.Timedelta(days=c_days)
    return np.asarray((t >= day0) & (t < end)), np.asarray(t >= end)


def next_alpha(test, pool):
    """Validation unit for B3: the training unit that follows `test` alphabetically (wraps around)."""
    cand = sorted(u for u in pool if u != test)
    after = [u for u in cand if u > test]
    return after[0] if after else cand[0]


def loso_folds(units):
    """Leave-one-unit-out folds: {test, train, val}; train never contains test."""
    units = sorted(set(units))
    folds = []
    for u in units:
        train = [x for x in units if x != u]
        folds.append({"test": u, "train": train, "val": next_alpha(u, units) if len(units) > 2 else None})
    return folds


RAIN_DEAD_OTHERS_MM = 30.0
RAIN_DEAD_COVERAGE = 0.8


def rain_dead_months(totals, coverage):
    """A3: a station-month is RAIN_DEAD when the station's total is 0 (with some valid data) and the mean total of the
    other stations with coverage >= 80% that month is >= 30 mm. totals, coverage: DataFrames (months x stations).
    Returns rows (station, month, total, coverage, n_others, others_mean_mm)."""
    rows = []
    for st in totals.columns:
        others = [c for c in totals.columns if c != st]
        for mon in totals.index:
            cov = coverage.at[mon, st]
            if not (cov > 0) or totals.at[mon, st] != 0:
                continue
            ok = [c for c in others if coverage.at[mon, c] >= RAIN_DEAD_COVERAGE]
            mean = float(np.mean([totals.at[mon, c] for c in ok])) if ok else np.nan
            if ok and mean >= RAIN_DEAD_OTHERS_MM:
                rows.append({"station": st, "month": str(mon), "total_mm": 0.0, "coverage": float(cov),
                             "n_others": len(ok), "others_mean_mm": mean})
    return rows
