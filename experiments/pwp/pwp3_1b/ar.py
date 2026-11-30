"""pwp3_1b: A-R (GRU on the residual of B1) and the periodic calibration protocols R(k, r, T)
(experiments/pwp/pwp3_0/pwp3_0_amendment_A1.md, A1.1 and A1.4).

A-R input = the 8 inputs of A-K plus the B1(k) channel; target = r = psi - B1(k). B1(k) = slope (vwc - vmean) + b_k, with
b_k the offset over the first k days of the series (A7 fixed-effects slope, pwp2_1 offset K). The channel over the 168-h
window uses the bank's hourly VWC (filled causally); the target and the score use the raw VWC of the bin. Prediction =
B1(k) + lambda r_hat, so lambda = 0 gives B1(k) exactly. In training k is drawn per sample from {2, 3, 5, 7, 14} by a fixed
hash of (series, bin): new samples each epoch give new k, and a fixed validation set keeps a fixed k.
"""
import numpy as np
import pandas as pd

KS = [2, 3, 5, 7, 14]
LAMBDAS = [0.0, 0.25, 0.5, 1.0]
PROTOCOLS = {"R(7,3,60)": (7, 3, 60), "R(7,3,30)": (7, 3, 30), "R(7,3,90)": (7, 3, 90), "R(14,3,60)": (14, 3, 60)}
MAIN = "R(7,3,60)"


# ---------------------------------------------------------------- B1 pieces
def b1_slope(vs, ys):
    """A7 B1 (experiments/pwp/common/models.B1): per-series demeaned VWC and target, one common slope without intercept;
    vmean = pooled mean of the VWC over the cells used. vs, ys: lists of arrays (NaN allowed)."""
    X, Y, V = [], [], []
    for v, y in zip(vs, ys):
        m = ~np.isnan(v) & ~np.isnan(y)
        if m.any():
            V.append(v[m]); X.append(v[m] - v[m].mean()); Y.append(y[m] - y[m].mean())
    x, y = np.concatenate(X), np.concatenate(Y)
    return float(x @ y / (x @ x)), float(np.concatenate(V).mean())


def offsets(braw, y, wins, fallback=None):
    """Offset K = mean(y - braw) over each window mask; an empty window takes `fallback` (default: the whole series)."""
    ok = ~np.isnan(braw) & ~np.isnan(y)
    fb = float(np.mean(y[ok] - braw[ok])) if fallback is None and ok.any() else (0.0 if fallback is None else fallback)
    out = []
    for w in wins:
        m = ok & np.asarray(w, bool)
        out.append(float(np.mean(y[m] - braw[m])) if m.any() else fb)
    return np.array(out)


class RBank:
    """A Bank (experiments/pwp/pwp3_1/models_sim2real.Bank) seen by A-R: x() returns the 8 A-K inputs plus the B1(k)
    channel and the residual target. vraw: raw VWC per bin (tensor, NaN allowed); off: (n_series, 5) offsets per k in KS.
    kfix = index in KS used for every sample (prediction); None = per-sample hash (training)."""

    def __init__(self, base, vraw, slope, vmean, off, kfix=None):
        import torch
        self.base, self.vraw, self.slope, self.vmean, self.kfix = base, vraw, float(slope), float(vmean), kfix
        self.off = torch.as_tensor(off, dtype=torch.float32, device=base.dev)
        self.dev, self.len, self.voff, self.stat, self.k = base.dev, base.len, base.voff, base.stat, base.k
        self.meta = getattr(base, "meta", None)
        self.y = base.y - self.slope * (vraw - self.vmean)  # residual without offset: NaN where y or the VWC is missing

    def kidx(self, sid, t):
        import torch
        if self.kfix is not None:
            return torch.full_like(sid, self.kfix)
        return (sid * 7919 + t * 104729) % len(KS)

    def x(self, sid, t, stat=None):
        import torch
        x, y = self.base.x(sid, t, stat)
        x = x[..., :8]
        o = self.off[sid, self.kidx(sid, t)]
        ch = self.slope * (x[..., 0] - self.vmean) + o[:, None]
        b1 = self.slope * (self.vraw[self.voff[sid] + t] - self.vmean) + o
        return torch.cat([x, ch[..., None]], dim=2), y - b1


# ---------------------------------------------------------------- periodic calibration R(k, r, T)
def revisit_starts(day0, end, T):
    """Start times day0 + j T days (j >= 1) before `end`."""
    out, j = [], 1
    while day0 + pd.Timedelta(days=j * T) < end:
        out.append(day0 + pd.Timedelta(days=j * T))
        j += 1
    return out


def revisit_mask(t, day0, r, T):
    """Cells inside any revisit window [day0 + j T, day0 + j T + r days)."""
    t = pd.DatetimeIndex(t)
    m = np.zeros(len(t), bool)
    for a in revisit_starts(day0, t[-1], T):
        m |= np.asarray((t >= a) & (t < a + pd.Timedelta(days=r)))
    return m


def periodic(pred, y, t, day0, r, T):
    """R(k, r, T) on top of a k-day-calibrated prediction: from the end of each revisit window, the offset is replaced
    by the one estimated on that window alone (pred + mean(y - pred) over the window), until the next window ends.
    A revisit window without a valid (y, pred) keeps the previous offset. Returns (u, n_windows_used)."""
    t = pd.DatetimeIndex(t)
    u = np.asarray(pred, float).copy()
    delta, used = 0.0, 0
    starts = revisit_starts(day0, t[-1], T)
    bounds = [a + pd.Timedelta(days=r) for a in starts]
    for i, (a, b) in enumerate(zip(starts, bounds)):
        w = np.asarray((t >= a) & (t < b)) & ~np.isnan(y) & ~np.isnan(pred)
        if w.any():
            delta = float(np.mean(y[w] - pred[w]))
            used += 1
        nxt = bounds[i + 1] if i + 1 < len(bounds) else t[-1] + pd.Timedelta(seconds=1)
        seg = np.asarray((t >= b) & (t < nxt))
        u[seg] = pred[seg] + delta
    return u, used


def tensiometer_days(k, r, T, years=3):
    """Days with a tensiometer in place per year since day 0 (365-day years): install k days, then r days every T."""
    out = []
    for yr in range(years):
        lo, hi = 365 * yr, 365 * (yr + 1)
        n = sum(r for j in range(1, 10_000) if lo <= j * T < hi)
        out.append(n + (k if yr == 0 else 0))
    return out
