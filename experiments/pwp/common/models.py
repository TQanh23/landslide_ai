"""PA-2 models for the virtual PWP sensor: B0 constant, B1 linear on VWC, B2 GBR, B3 LSTM, P1 = M6.1.

Same interface for all: `m.fit(train, val=None)` with lists of features.Series, `m.predict(series) -> np.ndarray`
(raw prediction, no offset). The common calibration offset is added by `calibrate()`.
Training samples are taken at whole hours (pwp1_2_plan.md, E.4). In PA-1 this code runs on synthetic data only.
"""
import time

import numpy as np
from scipy.optimize import least_squares
from scipy.signal import lfilter

from . import features as F

G = 9.81


def calibrate(pred, target, calib_mask, b_empty=0.0):
    """pred + mean(target - pred) over the calibration window. Empty window (or C = 0): offset b_empty, which is 0
    for B0 and P1 and the training-target mean for B1-B3 (A7: their raw output is centred on 0)."""
    m = np.asarray(calib_mask) & ~np.isnan(target) & ~np.isnan(pred)
    b = float(np.mean(target[m] - pred[m])) if m.any() else float(b_empty)
    return pred + b, b


def _train_xy(train, cols=None, demean=False):
    """Whole-hour samples with a valid target. demean: subtract each series' mean target over its samples (A7)."""
    X, y = [], []
    for s in train:
        f = F.series_features(s)
        m = F.hour_mask(s) & ~np.isnan(s.target)
        ys = s.target[m]
        X.append(f.loc[m, cols or F.FEATURES].to_numpy(float))
        y.append(ys - ys.mean() if demean and len(ys) else ys)
    return np.vstack(X), np.concatenate(y)


class B0:
    name = "B0"

    def fit(self, train, val=None):
        _, y = _train_xy(train, ["vwc"])
        self.mean_ = float(np.mean(y))
        return self

    def predict(self, s):
        return np.full(len(s), self.mean_)


class B1:
    """A7: fixed-effects regression. VWC and target are demeaned per training series, one common slope is fitted.
    Raw output = slope * (VWC - pooled training VWC mean), centred on 0; the calibration offset sets the level."""
    name = "B1"

    def fit(self, train, val=None):
        from sklearn.linear_model import LinearRegression
        V, Y = [], []
        for s in train:
            m = F.hour_mask(s) & ~np.isnan(s.target) & ~np.isnan(s.vwc)
            if m.any():
                V.append(s.vwc[m]); Y.append(s.target[m])
        self.vwc_mean_ = float(np.concatenate(V).mean())
        X = [v - v.mean() for v in V]
        y = [t - t.mean() for t in Y]
        self.lr_ = LinearRegression(fit_intercept=False).fit(np.concatenate(X)[:, None], np.concatenate(y))
        self.feature_names_ = ["vwc"]
        return self

    def predict(self, s):
        v = np.asarray(s.vwc, float)
        out = np.full(len(v), np.nan)
        ok = ~np.isnan(v)
        out[ok] = self.lr_.predict(v[ok, None] - self.vwc_mean_)
        return out


class B2:
    name = "B2"
    PARAMS = dict(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=200, random_state=17)

    def fit(self, train, val=None):
        from sklearn.ensemble import HistGradientBoostingRegressor
        X, y = _train_xy(train, demean=True)  # A7
        self.gbr_ = HistGradientBoostingRegressor(**self.PARAMS).fit(X, y)
        self.feature_names_ = list(F.FEATURES)
        return self

    def predict(self, s):
        out = self.gbr_.predict(F.series_features(s)[F.FEATURES].to_numpy(float))
        return np.where(np.isnan(s.vwc), np.nan, out)  # no VWC, no virtual sensor


class B3:
    """1-layer LSTM (hidden 32) over 72 hourly (VWC, rain) means, plus static (VWC(t), depth)."""
    name = "B3"

    def __init__(self, seed=17, max_epochs=15, patience=3, batch=512, lr=1e-3, hidden=32, device=None):
        self.seed, self.max_epochs, self.patience, self.batch, self.lr, self.hidden = seed, max_epochs, patience, batch, lr, hidden
        self.device = device

    def _samples(self, series_list):
        S, Z, Y = [], [], []
        for s in series_list:
            idx = np.flatnonzero(F.hour_mask(s) & ~np.isnan(s.target))
            seq, stat, ok = F.sequences(s, idx)
            y = s.target[idx][ok]
            S.append(seq[ok].astype(np.float32)); Z.append(stat[ok]); Y.append(y - y.mean() if len(y) else y)  # A7: demean
        return np.concatenate(S), np.concatenate(Z), np.concatenate(Y)

    def _net(self):
        import torch.nn as nn

        class Net(nn.Module):
            def __init__(self, hidden):
                super().__init__()
                self.lstm = nn.LSTM(2, hidden, num_layers=1, batch_first=True)
                self.head = nn.Linear(hidden + 2, 1)

            def forward(self, seq, stat):
                _, (h, _) = self.lstm(seq)
                import torch
                return self.head(torch.cat([h[-1], stat], dim=1)).squeeze(1)

        return Net(self.hidden)

    def fit(self, train, val=None):
        import torch
        t0 = time.time()
        torch.manual_seed(self.seed)
        np.random.seed(self.seed)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
        dev = self.device or ("cuda" if torch.cuda.is_available() else "cpu")
        seq, stat, y = self._samples(train)
        self.mu_ = (seq.reshape(-1, 2).mean(0, dtype=np.float64), stat.mean(0), y.mean())  # float64 statistics
        self.sd_ = (seq.reshape(-1, 2).std(0, dtype=np.float64) + 1e-9, stat.std(0) + 1e-9, y.std() + 1e-9)
        tens = lambda a: torch.tensor(a, dtype=torch.float32, device=dev)
        Xs, Xz, Y = tens(self._norm_seq(seq)), tens(self._norm_stat(stat)), tens((y - self.mu_[2]) / self.sd_[2])
        if val:
            vs, vz, vy = self._samples(val)
            Vs, Vz, Vy = tens(self._norm_seq(vs)), tens(self._norm_stat(vz)), tens((vy - self.mu_[2]) / self.sd_[2])
        net = self._net().to(dev)
        opt = torch.optim.Adam(net.parameters(), lr=self.lr)
        gen = torch.Generator(device="cpu").manual_seed(self.seed)
        best, best_state, bad, self.history_ = np.inf, None, 0, []
        for ep in range(self.max_epochs):
            net.train()
            perm = torch.randperm(len(Y), generator=gen).to(dev)
            for i in range(0, len(Y), self.batch):
                b = perm[i:i + self.batch]
                opt.zero_grad()
                loss = torch.mean((net(Xs[b], Xz[b]) - Y[b]) ** 2)
                loss.backward()
                opt.step()
            if not val:
                continue
            net.eval()
            with torch.no_grad():
                sse = sum(float(torch.sum((net(Vs[i:i + 4096], Vz[i:i + 4096]) - Vy[i:i + 4096]) ** 2))
                          for i in range(0, len(Vy), 4096))  # chunked: the whole set at once exceeds GPU memory
                vl = float(np.sqrt(sse / len(Vy)))
            self.history_.append(vl)
            if vl < best - 1e-6:
                best, bad = vl, 0
                best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
            else:
                bad += 1
                if bad >= self.patience:
                    break
        if best_state is not None:
            net.load_state_dict(best_state)
        self.net_, self.dev_ = net.eval(), dev
        self.fit_seconds_ = time.time() - t0
        return self

    def _norm_seq(self, a):  # float32: a float64 copy of ~500k x 72 x 2 training sequences exhausted host memory
        return (a.astype(np.float32, copy=False) - self.mu_[0].astype(np.float32)) / self.sd_[0].astype(np.float32)

    def _norm_stat(self, a):
        return (a - self.mu_[1]) / self.sd_[1]

    def predict(self, s, chunk=4096):  # 65536 sequences per call needed ~11 GiB of cuDNN memory on a 4 GiB GPU
        import torch
        out = np.full(len(s), np.nan)
        idx = np.arange(len(s))
        for i in range(0, len(idx), chunk):
            j = idx[i:i + chunk]
            seq, stat, ok = F.sequences(s, j)
            if not ok.any():
                continue
            with torch.no_grad():
                p = self.net_(torch.tensor(self._norm_seq(seq[ok]), dtype=torch.float32, device=self.dev_),
                              torch.tensor(self._norm_stat(stat[ok]), dtype=torch.float32, device=self.dev_))
            out[j[ok]] = p.cpu().numpy() * self.sd_[2] + self.mu_[2]
        return out


# ---------------------------------------------------------------- P1 = M6.1
def vg_psi(S, alpha, n):
    """Van Genuchten suction branch (kPa, <= 0); psi(1) = 0. S clipped to [0.001, 1] to avoid infinity."""
    m = 1.0 - 1.0 / n
    Sc = np.clip(S, 1e-3, 1.0)
    return -(1.0 / alpha) * (Sc ** (-1.0 / m) - 1.0) ** (1.0 / n)


def perched(S, a, s_star, tau, step_h):
    """Perched store h (m): h_k = phi h_{k-1} + a tau (1 - phi) g_k, phi = exp(-dt/tau) (exact for a source held
    constant over the step; pwp1_2_plan.md E.3). g = max(S - S*, 0) / (1 - S*), 0 where S is NaN. h >= 0."""
    if a == 0.0:
        return np.zeros(len(S))
    g = np.where(np.isnan(S), 0.0, np.maximum(S - s_star, 0.0) / max(1.0 - s_star, 1e-6))
    phi = np.exp(-step_h / tau)
    return lfilter([a * tau * (1.0 - phi)], [1.0, -phi], g)


def m61(S, alpha, n, s_star, a, tau, step_h):
    """u = psi(S) + 9.81 h (kPa), without the offset b."""
    return vg_psi(S, alpha, n) + G * perched(S, a, s_star, tau, step_h)


class P1:
    name = "P1"
    X0 = dict(alpha=0.05, n=1.5, s_star=0.9, a=0.01, tau=12.0)
    LB = dict(alpha=0.001, n=1.05, s_star=0.5, a=0.0, tau=0.5)
    UB = dict(alpha=1.0, n=4.0, s_star=1.0, a=0.5, tau=240.0)

    def __init__(self, fix_a=False, lo=None, hi=None):
        self.fix_a = fix_a  # E2/E3/E4: a = 0, only alpha and n are fitted
        self.lo, self.hi = lo, hi  # admissible target range; the same clip is used in the fit and in predict
        self.names = ["alpha", "n"] if fix_a else ["alpha", "n", "s_star", "a", "tau"]

    def _full(self, x):
        p = dict(self.X0, a=0.0) if self.fix_a else dict(self.X0)
        p.update(zip(self.names, x))
        return p

    def _resid(self, x, data):
        p = self._full(x)
        out = []
        for S, y, m, step_h in data:
            r = y[m] - clip_pred(m61(S, step_h=step_h, **p)[m], self.lo, self.hi)
            r = r[~np.isnan(r)]
            if len(r):
                out.append(r - r.mean())  # per-series offset b_i profiled out
        return np.concatenate(out)

    def fit(self, train, val=None):
        data = []
        for s in train:
            S = F.series_S(s)
            m = F.hour_mask(s) & ~np.isnan(s.target) & ~np.isnan(S)
            data.append((S, s.target, m, s.step_h))
        x0 = [self.X0[k] for k in self.names]
        lb = [self.LB[k] for k in self.names]
        ub = [self.UB[k] for k in self.names]
        ub = [u - 1e-9 if k == "s_star" else u for k, u in zip(self.names, ub)]  # 1 - S* > 0
        self.res_ = least_squares(self._resid, x0, bounds=(lb, ub), loss="linear",  # A8
                                  x_scale="jac", max_nfev=500, args=(data,))
        self.hit_max_nfev_ = self.res_.status == 0  # logged, never raised after seeing results (A8)
        self.params_ = self._full(self.res_.x)
        return self

    def predict(self, s):
        return clip_pred(m61(F.series_S(s), step_h=s.step_h, **self.params_), self.lo, self.hi)


def clip_pred(pred, lo=None, hi=None):
    out = np.asarray(pred, float).copy()
    if lo is not None:
        out = np.where(out < lo, lo, out)
    if hi is not None:
        out = np.where(out > hi, hi, out)
    return out
