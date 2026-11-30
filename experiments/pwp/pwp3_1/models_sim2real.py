"""pwp3_1: sim-to-real GRU models and their k-day calibrations (experiments/pwp/pwp3_0/pwp3_0_plan.md, section 4).

Fixed architecture (no tuning on real data): 1-layer GRU, 32 units, 168 hourly steps, head Linear(32 -> 1); inputs (causal,
in this order) FEATS, plus SOIL for A-Z; Adam, MSE on psi (kPa, normalised), max 30 epochs, early stopping (patience 3);
seeds [17, 29, 41, 53, 67], prediction = mean of the 5 seeds. Variants (plan 4): A-K (sim only, offset K), A-RK (sim then
fine-tune the whole net on real development data, lr 1e-4, 10 epochs, offset K), A-Z (sim with the soil vector as input; at
a site the net is frozen and the soil vector is found on the k days by Nelder-Mead from the 12 class means, then offset K),
NoSim (same net and inputs, real development data only, offset K). B0/B1 come from experiments/pwp/common (A7).

Data live in a `Bank` (GPU tensors): V = VWC per bin of each series (hourly mean of the trailing hour, filled causally as
features.sequences), R = trailing rain sums (1, 24, 72, 168 h; NaN as 0) per bin of a rain row (a simulated column shares
one rain row among its 6 depths), y = target. A sample (series, bin t) is the 168 hourly steps ending at t: bins
t - k j, j = 167..0, k = bins per hour. Steps before the series start take the first VWC, ΔVWC 0 and rain 0 (A2: every
model predicts on every common cell). Every simulated record is SIMULATED_SENSOR, every real one THIRD_PARTY_SENSOR.
"""
import time

import numpy as np
import pandas as pd

FEATS = ["vwc", "dvwc_1h", "rain_1h", "rain_24h", "rain_72h", "rain_168h", "depth_cm", "sensor_mps"]
SOIL = ["thr", "ths", "log10_alpha", "n", "log10_Ks"]
RAIN_H = [1, 24, 72, 168]
LOOKBACK, HIDDEN, LR, MAX_EPOCHS, PATIENCE, BATCH = 168, 32, 1e-3, 30, 3, 1024
FT_LR, FT_EPOCHS = 1e-4, 10
SEEDS = [17, 29, 41, 53, 67]
SIM_EPOCH, REAL_EPOCH, VAL_N = 1_000_000, 250_000, 200_000  # samples per epoch / fixed validation samples
PRED_CHUNK = 8192
NM_MAXFEV = 100
LIM = (-100.0, 0.0)


def device():
    import torch
    return "cuda" if torch.cuda.is_available() else "cpu"


# ---------------------------------------------------------------- per-bin inputs
def vwc_hourly(vwc, k):
    """Trailing 1 h mean (NaN if no valid bin), forward filled, first value back-filled (features.sequences)."""
    v = pd.Series(np.asarray(vwc, float)).rolling(k, min_periods=1).mean().ffill()
    first = v.first_valid_index()
    return v.fillna(v.iloc[first] if first is not None else np.nan).to_numpy()


def rain_sums(rain, k):
    r = pd.Series(np.nan_to_num(np.asarray(rain, float), nan=0.0))
    return np.stack([r.rolling(h * k, min_periods=1).sum().to_numpy() for h in RAIN_H], axis=1)


class Bank:
    """Series on the GPU. add(vwc, rain_or_row, y, k, static) -> series id; static = depth, flag[, soil vector]."""

    def __init__(self, n_static):
        self.V, self.R, self.Y, self.meta, self.n_static = [], [], [], [], n_static
        self.nv = self.nr = 0

    def add_rain(self, rain, k):
        self.R.append(rain_sums(rain, k).astype(np.float32))
        r0 = self.nr
        self.nr += len(rain)
        return r0

    def add(self, vwc, y, k, static, rain=None, r_off=None, raw_vwc=False):
        if r_off is None:
            r_off = self.add_rain(rain, k)
        v = np.asarray(vwc, np.float32) if raw_vwc else vwc_hourly(vwc, k).astype(np.float32)
        self.V.append(v)
        self.Y.append(np.asarray(y, np.float32))
        self.meta.append((self.nv, r_off, len(v), k, *[float(s) for s in static]))
        self.nv += len(v)
        return len(self.meta) - 1

    def to_device(self, dev):
        import torch
        self.dev = dev
        self.v = torch.tensor(np.concatenate(self.V), device=dev)
        self.r = torch.tensor(np.concatenate(self.R), device=dev)
        self.y = torch.tensor(np.concatenate(self.Y), device=dev)
        m = np.array(self.meta, dtype=np.float64)
        self.voff = torch.tensor(m[:, 0], dtype=torch.long, device=dev)
        self.roff = torch.tensor(m[:, 1], dtype=torch.long, device=dev)
        self.len = torch.tensor(m[:, 2], dtype=torch.long, device=dev)
        self.k = torch.tensor(m[:, 3], dtype=torch.long, device=dev)
        self.stat = torch.tensor(m[:, 4:], dtype=torch.float32, device=dev)
        self.V = self.R = self.Y = None
        return self

    def x(self, sid, t, stat=None):
        """(n, 168, F) raw inputs and (n,) targets for samples (sid, t) (long tensors)."""
        import torch
        k = self.k[sid][:, None]
        j = torch.arange(LOOKBACK - 1, -1, -1, device=self.dev)[None, :]
        tt = t[:, None] - k * j
        before = tt < 0
        ttc = tt.clamp(min=0)
        vi = self.voff[sid][:, None]
        v = self.v[vi + ttc]
        vprev = self.v[vi + (ttc - k).clamp(min=0)]
        dv = torch.where(before | (ttc - k < 0), torch.zeros_like(v), v - vprev)
        r = self.r[self.roff[sid][:, None] + ttc]
        r = torch.where(before[..., None], torch.zeros_like(r), r)
        s = self.stat[sid] if stat is None else stat
        s = s[:, None, :].expand(-1, LOOKBACK, -1)
        return torch.cat([v[..., None], dv[..., None], r, s], dim=2), self.y[self.voff[sid] + t]


# ---------------------------------------------------------------- network
def make_net(n_in):
    import torch
    import torch.nn as nn

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = nn.GRU(n_in, HIDDEN, num_layers=1, batch_first=True)
            self.head = nn.Linear(HIDDEN, 1)
            for b in ("mu", "sd"):
                self.register_buffer(b, torch.zeros(n_in))
            self.register_buffer("ymu", torch.zeros(()))
            self.register_buffer("ysd", torch.ones(()))

        def forward(self, x):  # raw x (FEATS + SOIL; the first n_in are used) -> normalised psi
            _, h = self.gru((x[..., :n_in] - self.mu) / self.sd)
            return self.head(h[-1]).squeeze(1)

    return Net()


def save_net(net, path):
    import torch
    torch.save({"n_in": net.gru.input_size, "state": net.state_dict()}, path)


def load_net(path, dev):
    import torch
    d = torch.load(path, map_location=dev, weights_only=True)
    net = make_net(d["n_in"]).to(dev)
    net.load_state_dict(d["state"])
    return net.eval()


def set_norm(net, bank, sid, t):
    """Input and target mean/sd from a sample of training windows (last step of each window)."""
    import torch
    with torch.no_grad():
        if len(sid) > 20000:  # statistics from a fixed sub-sample (memory)
            i = torch.randperm(len(sid), generator=torch.Generator().manual_seed(17))[:20000].to(sid.device)
            sid, t = sid[i], t[i]
        x, y = bank.x(sid, t)
        last = x[:, -1, :net.gru.input_size].double()
        net.mu.copy_(last.mean(0).float())
        net.sd.copy_((last.std(0) + 1e-6).float())
        net.ymu.copy_(y.double().mean().float())
        net.ysd.copy_((y.double().std() + 1e-6).float())


class Pool:
    """Training samples: either an explicit list (sid, t) or uniform draws over all bins of a bank (sim)."""

    def __init__(self, bank, sid=None, t=None, sids=None):
        self.bank, self.sid, self.t, self.sids = bank, sid, t, sids

    def draw(self, n, gen):
        import torch
        dev = self.bank.dev
        if self.sid is not None:
            i = torch.randperm(len(self.sid), generator=gen)[:n].to(dev)
            return self.sid[i], self.t[i]
        out_s, out_t, got = [], [], 0
        while got < n:  # uniform over (series, bin); bins with a NaN target are rejected
            m = int(1.3 * (n - got)) + 1024
            s = self.sids[torch.randint(len(self.sids), (m,), generator=gen).to(dev)]
            t = (torch.rand(m, generator=gen).to(dev) * self.bank.len[s]).long()
            ok = ~torch.isnan(self.bank.y[self.bank.voff[s] + t])
            out_s.append(s[ok]); out_t.append(t[ok])
            got += int(ok.sum())
        return torch.cat(out_s)[:n], torch.cat(out_t)[:n]


def fit(net, pool, val, epochs, lr, epoch_n, seed, patience=PATIENCE, log=print, tag=""):
    """Adam on MSE of normalised psi. val = (sid, t) or None (fixed epochs). Keeps the best-val state."""
    import torch
    torch.manual_seed(seed)
    gen = torch.Generator(device="cpu").manual_seed(seed)
    bank = pool.bank
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    best, best_state, bad, hist = np.inf, None, 0, []
    t0 = time.time()
    for ep in range(epochs):
        net.train()
        s, t = pool.draw(epoch_n, gen)
        for i in range(0, len(s), BATCH):
            x, y = bank.x(s[i:i + BATCH], t[i:i + BATCH])
            opt.zero_grad()
            loss = torch.mean((net(x) - (y - net.ymu) / net.ysd) ** 2)
            loss.backward()
            opt.step()
        if val is None:
            hist.append(float(loss))
            continue
        vl = val_rmse(net, val[2] if len(val) > 2 else bank, val[0], val[1])
        hist.append(vl)
        if vl < best - 1e-6:
            best, bad = vl, 0
            best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= patience:
                break
    if best_state is not None:
        net.load_state_dict(best_state)
    log(f"fit {tag} seed {seed}: {len(hist)} epochs, {time.time() - t0:.0f} s, history {np.round(hist, 3).tolist()}")
    return net.eval(), hist


def val_rmse(net, bank, sid, t):
    import torch
    net.eval()
    sse, n = 0.0, 0
    with torch.no_grad():
        for i in range(0, len(sid), PRED_CHUNK):
            x, y = bank.x(sid[i:i + PRED_CHUNK], t[i:i + PRED_CHUNK])
            p = net(x) * net.ysd + net.ymu
            sse += float(torch.sum((p - y) ** 2))
            n += len(y)
    return float(np.sqrt(sse / n))  # kPa


def predict(nets, bank, sid, t, stat=None):
    """Mean over the seeds of the de-normalised prediction (kPa) at bins t (np int array) of series sid (int, or an
    array as long as t)."""
    import torch
    t = torch.as_tensor(np.asarray(t), dtype=torch.long, device=bank.dev)
    sid = torch.as_tensor(np.broadcast_to(np.asarray(sid), (len(t),)).copy(), dtype=torch.long, device=bank.dev)
    out = np.empty(len(t))
    with torch.inference_mode():
        for i in range(0, len(t), PRED_CHUNK):
            tc = t[i:i + PRED_CHUNK]
            s = sid[i:i + PRED_CHUNK]
            st = None if stat is None else torch.as_tensor(stat, dtype=torch.float32, device=bank.dev)[None, :].expand(len(tc), -1)
            x, _ = bank.x(s, tc, st)
            out[i:i + len(tc)] = np.mean([(n(x) * n.ysd + n.ymu).cpu().numpy() for n in nets], axis=0)
    return out


def check_inputs(net, names):
    """Invariant 7: the net's input count equals the ordered input list."""
    return {"gru_input_size": net.gru.input_size, "n_inputs": len(names), "inputs": list(names),
            "head_in_features": net.head.in_features, "ok": net.gru.input_size == len(names) and net.head.in_features == HIDDEN}


# ---------------------------------------------------------------- calibration
def calib_K(raw, y, win, b_empty=0.0):
    """Offset K (pwp2_1 windows.calib_K): raw + mean(y - raw) over the window cells with both values."""
    m = np.asarray(win, bool) & ~np.isnan(y) & ~np.isnan(raw)
    b = float(np.mean(y[m] - raw[m])) if m.any() else float(b_empty)
    return raw + b, b


def az_search(nets, bank, sid, t_win, y_win, z_lo, z_hi, starts, log=None):
    """A-Z: soil vector minimising the offset-profiled squared error over the window samples (raw soil units),
    Nelder-Mead from each of the 12 class-mean starts (maxfev 100 each), z clipped to the simulated training range.
    The stat vector is (depth, flag, z). Returns (best z, best objective, n evaluations)."""
    from scipy.optimize import minimize
    base = bank.stat[sid].cpu().numpy()[:2]
    ok = ~np.isnan(y_win)
    t_win, y_win = t_win[ok], y_win[ok]
    if len(t_win) < 2:
        return np.mean(starts, axis=0), np.nan, 0
    nev = [0]

    def obj(z):
        nev[0] += 1
        zc = np.clip(z, z_lo, z_hi)
        r = y_win - predict(nets, bank, sid, t_win, np.r_[base, zc])
        return float(np.mean((r - r.mean()) ** 2))

    best = (None, np.inf)
    for z0 in starts:
        res = minimize(obj, z0, method="Nelder-Mead", options={"maxfev": NM_MAXFEV, "xatol": 1e-4, "fatol": 1e-4})
        if res.fun < best[1]:
            best = (np.clip(res.x, z_lo, z_hi), float(res.fun))
    return best[0], best[1], nev[0]
