"""pwp1_3 (PA-3): the three calibration forms K, F, S and the P1-S fit (pwp1_3_plan.md, 2.3 and implementation notes).

Exploratory, post hoc after PA-2. Every function takes the raw prediction yhat (no offset), the target y and the
calibration-window mask `win` of one test series, and returns (u, parameter). An empty window (or C = 0) returns yhat
unchanged with parameter 0. PA-2 code is imported, never modified.
"""
import numpy as np
from scipy.optimize import least_squares, minimize_scalar

from experiments.pwp.common import features as F
from experiments.pwp.common import metrics as M
from experiments.pwp.common import models as MD

D_LB, D_UB = -0.5, 0.5
S_MIN = 1e-3
KPA_CM = 10.2


def _win(win, y, yhat):
    return np.asarray(win, bool) & ~np.isnan(y) & ~np.isnan(yhat)


def calib_K(yhat, y, win, b_empty=0.0):
    """K: u = yhat + mean(y - yhat) over the window (PA-2 offset, `models.calibrate`)."""
    return MD.calibrate(yhat, y, win, b_empty)


def calib_F(yhat, y, win):
    """F: u = -10^(pf(yhat) + b_F) / 10.2, b_F = mean(pf(y) - pf(yhat)) over the window."""
    m = _win(win, y, yhat)
    if not m.any():
        return np.asarray(yhat, float).copy(), 0.0
    b = float(np.mean(M.pf(y[m]) - M.pf(yhat[m])))
    return -(10.0 ** (M.pf(yhat) + b)) / KPA_CM, b


def shift_S(S, d):
    return np.clip(np.asarray(S, float) + d, S_MIN, 1.0)  # NaN stays NaN


def p1s_curve(S, params, step_h, lo, hi, d=0.0):
    """u = clip(M6.1(clip(S + d, 0.001, 1)), lo, hi); the perched store (a > 0) runs on the shifted S from the start."""
    return MD.clip_pred(MD.m61(shift_S(S, d), step_h=step_h, **params), lo, hi)


def calib_S(S, y, win, params, step_h, lo, hi):
    """S: delta = argmin sum (u(delta) - y)^2 over the window cells, bounded [-0.5, 0.5]. Returns (u, delta, success)."""
    y = np.asarray(y, float)
    u0 = p1s_curve(S, params, step_h, lo, hi)
    m = _win(win, y, u0)
    if not m.any():
        return u0, 0.0, True
    if params["a"] == 0.0:  # pointwise: only the window cells are needed
        Sw, yw = np.asarray(S, float)[m], y[m]
        obj = lambda d: float(np.sum((p1s_curve(Sw, params, step_h, lo, hi, d) - yw) ** 2))  # noqa: E731
    else:
        obj = lambda d: float(np.sum((p1s_curve(S, params, step_h, lo, hi, d)[m] - y[m]) ** 2))  # noqa: E731
    r = minimize_scalar(obj, method="bounded", bounds=(D_LB, D_UB))
    d = float(r.x)
    return p1s_curve(S, params, step_h, lo, hi, d), d, bool(r.success)


class P1S(MD.P1):
    """P1 with a saturation shift delta_i per training series in place of the offset b_i (fitted jointly)."""
    name = "P1S"

    def _resid(self, x, data):
        k = len(self.names)
        p = self._full(x[:k])
        out = []
        for (S, y, m, step_h, Sm, ym), d in zip(data, x[k:]):
            if p["a"] == 0.0:  # psi is pointwise: same values as the full-series evaluation at the samples
                pred = MD.vg_psi(shift_S(Sm, d), p["alpha"], p["n"])
            else:
                pred = MD.m61(shift_S(S, d), step_h=step_h, **p)[m]
            out.append(ym - MD.clip_pred(pred, self.lo, self.hi))
        return np.concatenate(out)

    def fit(self, train, val=None):
        data, sids = [], []
        for s in train:
            S = F.series_S(s)
            m = F.hour_mask(s) & ~np.isnan(s.target) & ~np.isnan(S)
            if m.any():  # a series without samples has no identifiable delta
                data.append((S, s.target, m, s.step_h, S[m], s.target[m]))
                sids.append(s.sid)
        k = len(self.names)
        x0 = [self.X0[n] for n in self.names] + [0.0] * len(data)
        lb = [self.LB[n] for n in self.names] + [D_LB] * len(data)
        ub = [self.UB[n] - 1e-9 if n == "s_star" else self.UB[n] for n in self.names] + [D_UB] * len(data)
        self.res_ = least_squares(self._resid, x0, bounds=(lb, ub), loss="linear", x_scale="jac", max_nfev=500,
                                  args=(data,))
        self.hit_max_nfev_ = self.res_.status == 0
        self.params_ = self._full(self.res_.x[:k])
        self.deltas_ = dict(zip(sids, map(float, self.res_.x[k:])))
        self.bounds_ = (lb, ub)
        return self

    def predict(self, s, d=0.0):
        return p1s_curve(F.series_S(s), self.params_, s.step_h, self.lo, self.hi, d)
