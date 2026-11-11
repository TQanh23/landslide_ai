"""Metrics for PA-2: RMSE, skill vs B0, wet-region MAE, pF (A1), mask coverage (A2), event metrics (v2, A5),
block bootstrap."""
import numpy as np

POS_KPA = 0.5


def nan_equal(a, b):
    """Element-wise equality with NaN == NaN."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    return (a == b) | (np.isnan(a) & np.isnan(b))


def rmse(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    m = ~np.isnan(y) & ~np.isnan(p)
    return float(np.sqrt(np.mean((y[m] - p[m]) ** 2))) if m.any() else np.nan


def skill(rmse_model, rmse_b0):
    return 1.0 - rmse_model / rmse_b0


def mae_wet(y, p, wet_above):
    y, p = np.asarray(y, float), np.asarray(p, float)
    m = ~np.isnan(y) & ~np.isnan(p) & (y > wet_above)
    return float(np.mean(np.abs(y[m] - p[m]))) if m.any() else np.nan


def is_positive(x, relative, step_h):
    """v2: relative (D2 piezometer): max - value at window start > 0.5 kPa; absolute (D3, D4): max > 0.5 kPa.
    The start value is the first valid value in the first hour of the window; None if not evaluable."""
    x = np.asarray(x, float)
    if np.isnan(x).all():
        return None
    if relative:
        head = x[: max(1, int(round(1.0 / step_h)))]
        first = head[~np.isnan(head)]
        return bool(np.nanmax(x) - first[0] > POS_KPA) if len(first) else None
    return bool(np.nanmax(x) > POS_KPA)


def event_metrics(y, p, events, step_h, relative):
    """Per observed positive event: captured (prediction also positive by the same rule), peak timing error (h,
    pred - obs) and peak error (kPa, pred - obs; relative to the window start for relative=True)."""
    rows = []
    k1 = max(1, int(round(1.0 / step_h)))
    for a, b in events:
        yo, po = np.asarray(y[a:b], float), np.asarray(p[a:b], float)
        if np.mean(~np.isnan(yo)) < 0.8:
            continue
        if relative:
            hy, hp = yo[:k1][~np.isnan(yo[:k1])], po[:k1][~np.isnan(po[:k1])]
            if not len(hy) or not len(hp):
                continue
            ry, rp = yo - hy[0], po - hp[0]
        else:
            ry, rp = yo, po
        if not np.nanmax(ry) > POS_KPA:
            continue
        cap = bool(np.nanmax(rp) > POS_KPA) if not np.isnan(rp).all() else False
        rows.append({"start": a, "captured": cap,
                     "peak_time_err_h": (np.nanargmax(rp) - np.nanargmax(ry)) * step_h if not np.isnan(rp).all() else np.nan,
                     "peak_err_kPa": float(np.nanmax(rp) - np.nanmax(ry)) if not np.isnan(rp).all() else np.nan})
    return rows


def pf(psi_kpa):
    """A1 sensitivity scale: pF = log10(10.2 * max(-psi, 0.1)), psi in kPa (10.2 cm of water per kPa)."""
    return np.log10(10.2 * np.maximum(-np.asarray(psi_kpa, float), 0.1))


def missing_in_mask(pred, mask):
    """A2: bins of the common evaluation mask without a prediction. Logged as an error; never dropped per model."""
    return int((np.asarray(mask, bool) & np.isnan(np.asarray(pred, float))).sum())


def _window(y, a, b, step_h):
    """Window values and the start value (first valid value in the first hour); None if < 80% valid or no start."""
    w = np.asarray(y[a:b], float)
    if np.mean(~np.isnan(w)) < 0.8:
        return None, None
    k1 = max(1, int(round(1.0 / step_h)))
    head = w[:k1][~np.isnan(w[:k1])]
    return (w, head[0]) if len(head) else (w, None)


def frac_positive(y, events, step_h, relative):
    """(n evaluable events, n positive v2 events) of one series."""
    n_eval = n_pos = 0
    for a, b in events:
        w, start = _window(y, a, b, step_h)
        if w is None or (relative and start is None):
            continue
        n_eval += 1
        n_pos += int((np.nanmax(w) - start if relative else np.nanmax(w)) > POS_KPA)
    return n_eval, n_pos


def event_rise_errors(y, p, events, step_h):
    """A5 (E6): for every evaluable rain event, rise error = (max - start) predicted - (max - start) observed (kPa)
    and peak timing error = t(max predicted) - t(max observed) (h)."""
    rows = []
    for a, b in events:
        w, s0 = _window(y, a, b, step_h)
        q, p0 = _window(p, a, b, step_h)
        if w is None or q is None or s0 is None or p0 is None:
            continue
        rows.append({"start": a, "rise_obs_kPa": float(np.nanmax(w) - s0), "rise_pred_kPa": float(np.nanmax(q) - p0),
                     "rise_err_kPa": float((np.nanmax(q) - p0) - (np.nanmax(w) - s0)),
                     "peak_time_err_h": float((np.nanargmax(q) - np.nanargmax(w)) * step_h)})
    return rows


def block_bootstrap(blocks, stat, n_boot=1000, seed=17):
    """blocks: list of block payloads; stat(list_of_blocks) -> float or dict. Resample blocks with replacement.
    Returns array (or dict of arrays) of n_boot statistics."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(blocks), len(blocks))
        out.append(stat([blocks[i] for i in pick]))
    if out and isinstance(out[0], dict):
        return {k: np.array([o[k] for o in out]) for k in out[0]}
    return np.array(out)


def ci95(x):
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    return (float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))) if len(x) else (np.nan, np.nan)
