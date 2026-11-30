"""pwp3_1b runner: A-R, the new G-sim, development on D2/D3/D4 with the periodic calibration branch
(experiments/pwp/pwp3_0/pwp3_0_plan.md + pwp3_0_amendment_A1.md, A1.1-A1.4).

KHÁM PHÁ: D2/D3/D4 were seen before (PA-2, pwp2_1, pwp3_1 reproduction), so every real-data number is exploratory
development evidence. Simulated records are SIMULATED_SENSOR (code checks only), field records THIRD_PARTY_SENSOR.
Research prototype; no forecast or landslide-warning claim. Reads the pwp3_1 corpus and A-K/A-Z weights; writes only
results/pwp3_1b/ (and models/pwp3/ only through a separate freeze step, after G-dev). Run from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp3_1b/run_pwp3_1b.py 2>&1 | tee -a results/pwp3_1b/pwp3_1b_run.log
Resume after a shutdown: run the same command. Checkpoints in results/pwp3_1b/work/: each A-R seed, each G-sim check,
the A-Z soil search of check (b) (every 20 series), each D2 fold and D3/D4.
"""
import datetime as dt
import gc
import json
import pickle
import platform
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.pwp3_1 import run_pwp3_1 as P31  # noqa: E402
from experiments.pwp.pwp3_1 import diag_gsim as DG  # noqa: E402
from experiments.pwp.pwp3_1b import ar as AR  # noqa: E402

A, B, R, R3, W, F, MD, M, SP = P31.A, P31.B, P31.R, P31.R3, P31.W, P31.F, P31.MD, P31.M, P31.SP
OUT = Path("results/pwp3_1b")
WORK = OUT / "work"
AMEND = Path("experiments/pwp/pwp3_0/pwp3_0_amendment_A1.md")
AMEND_COMMIT, AMEND_SHA256 = "971b5c4", "e97a4b5f9f999d022209a3a2d41491e89d4600b4c838dc408fa724e25fa6ffad"  # LF content
# pwp3_1 has no weights manifest (it stopped before the freeze): SHA256 recorded on 2026-11-19 from results/pwp3_1/work/
# and the identity checked by reproducing the pwp3_1 simulated RMSE values (deviation D2)
P31_WEIGHTS = {
    "AK_s17": "bcb8cacbc3372dcf1dc2e93b77f7fefc659f108d38d89af8280b9d47bb3b7ff2", "AK_s29": "fc3620c77cd0a1501544e5d16ec54c294b21b982a06babdb6b852e74c9326d08",
    "AK_s41": "ba614ccc15f78630e6027e438753e520cd74cd86b9317b91031661c3eede026a", "AK_s53": "bdca02fac95380f2933f7181e2cec73e70a95a75e6ea2a2e233fe8bf3ee95e06",
    "AK_s67": "2afca5bc7baa4150df283d0676efdb211d52b8049c2ee69fb2fd365137dad459", "AZ_s17": "6332999db4fa77d2185c39ba20d6b225d8c5f8a8d68a1decea6c58b9ac2748ff",
    "AZ_s29": "54592d92ac658c5ec6646e71a3e23c3760e8357b2b01e43d48422f51601c5175", "AZ_s41": "046365cceec7f6be73a8ed64dc5963b64d9c346e0821a910daf896fbee06a230",
    "AZ_s53": "4ddef799e8e7d95a3449e2ba69b79559cf78f86362be4281ea2a389b2f0c987c", "AZ_s67": "09a659ca1796339ba38ff9f8a57f3cf81c86b6be6a33fe6d5cb3fac98cf03b21"}
KS, LAMS = AR.KS, AR.LAMBDAS
K_SEL, K_GSIM = 7, 14
GSIM_RMSE, PERM_RISE = 5.0, 0.5
LAM_TIE, VAR_TIE = 0.5, 1.0
ERRORS = []
SMOKE = P31.SMOKE  # PWP3_SMOKE=1: code test on the pilot corpus and the pwp3_1 smoke weights; never reported
if SMOKE:
    OUT = Path("results/pwp3_1b/smoke")
    WORK = OUT / "work"
log = P31.log


def write_json(obj, path):
    """Atomic: a shutdown during the write leaves the previous file, never a truncated one."""
    tmp = Path(str(path) + ".tmp")
    R.write_json(obj, tmp)
    __import__("os").replace(tmp, path)


def load(path, kind="json"):
    """A checkpoint, or None if it is missing or unreadable (a truncated file from a shutdown is redone)."""
    try:
        return json.loads(Path(path).read_text()) if kind == "json" else pickle.loads(Path(path).read_bytes())
    except (OSError, ValueError, EOFError, pickle.UnpicklingError):
        return None


def write_bytes(path, data):
    tmp = Path(str(path) + ".tmp")
    tmp.write_bytes(data)
    __import__("os").replace(tmp, path)


def write_csv(df, name):
    df.to_csv(OUT / name, index=False, lineterminator="\n")


def err(kind, where, value=""):
    ERRORS.append({"kind": kind, "where": where, "value": value})


def sha_lf(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# ---------------------------------------------------------------- inputs
def check_inputs():
    if R.sha256(P31.PLAN) != P31.PLAN_SHA256:
        raise SystemExit("plan SHA256 changed")
    if sha_lf(AMEND) != AMEND_SHA256:
        raise SystemExit("amendment A1 SHA256 changed")
    hashes, man = P31.check_inputs()
    for k, h in ({} if SMOKE else P31_WEIGHTS).items():
        p = P31.WORK / f"{k}.pt"
        got = R.sha256(p)
        if got != h:
            raise SystemExit(f"pwp3_1 weights changed: {p}")
        hashes[p.as_posix()] = {"sha256": got, "reference": "recorded 2026-11-19 (D2)", "match": True}
    return hashes, man


def nets_of(tag, dev):
    return [A.load_net(P31.WORK / f"{tag}_s{s}.pt", dev) for s in A.SEEDS]


# ---------------------------------------------------------------- simulation: B1 and A-R
def sim_rbank(bank, slope, vmean, kfix=None):
    """RBank over a simulated bank: raw VWC = the bank's VWC; offsets over the first k days of each series' own target."""
    import torch
    ns, n = bank.stat.shape[0], B.N_OUT
    v, y = bank.v.view(ns, n), bank.y.view(ns, n)
    off = torch.empty(ns, len(KS), device=bank.dev)
    for i in range(0, ns, 256):  # row chunks: GPU memory counts against the Windows commit limit
        d = y[i:i + 256] - slope * (v[i:i + 256] - vmean)
        o = torch.stack([torch.nanmean(d[:, :24 * k], dim=1) for k in KS], dim=1)
        off[i:i + 256] = torch.where(torch.isnan(o), torch.nanmean(d, dim=1)[:, None].expand_as(o), o)
    del d
    torch.cuda.empty_cache()
    return AR.RBank(bank, bank.v, slope, vmean, off, kfix)


def sim_b1(tr):
    """AR.b1_slope on the GPU (the 512 x 6 training series do not fit in RAM as float64)."""
    import torch
    ns, n = tr.stat.shape[0], B.N_OUT
    sxy = sxx = sv = cn = 0.0
    for i in range(0, ns, 256):  # row chunks (GPU memory counts against the Windows commit limit)
        v, y = tr.v.view(ns, n)[i:i + 256].double(), tr.y.view(ns, n)[i:i + 256].double()
        m = ~torch.isnan(v) & ~torch.isnan(y)
        v0, y0 = torch.where(m, v, 0.0), torch.where(m, y, 0.0)
        cnt = m.sum(1, keepdim=True).clamp(min=1)
        x = torch.where(m, v0 - v0.sum(1, keepdim=True) / cnt, 0.0)
        yy = torch.where(m, y0 - y0.sum(1, keepdim=True) / cnt, 0.0)
        sxy += float((x * yy).sum()); sxx += float((x * x).sum()); sv += float(v0.sum()); cn += float(m.sum())
    del v, y, m, v0, y0, x, yy
    torch.cuda.empty_cache()
    return sxy / sxx, sv / cn


def train_ar(cols, dev):
    """A-R: 9 inputs, residual target on the full-noise training columns, k drawn per sample, 5 seeds, the A-K
    hyper-parameters; early stopping on fixed hold-out samples. Checkpoint per seed."""
    import torch
    b1p = WORK / "ar_b1_sim.json"
    paths = {s: WORK / f"AR_s{s}.pt" for s in A.SEEDS}
    done = lambda s: paths[s].exists() and paths[s].with_suffix(".json").exists()  # noqa: E731 (.json is written last)
    if b1p.exists() and all(done(s) for s in A.SEEDS):
        b1 = json.loads(b1p.read_text())
        return [A.load_net(paths[s], dev) for s in A.SEEDS], b1
    tr = P31.sim_bank(cols[cols.split == "train"], dev)
    ho = P31.sim_bank(cols[cols.split == "holdout"], dev)
    if b1p.exists():  # resume: the seeds already trained used this slope
        b1 = json.loads(b1p.read_text())
        slope, vmean = b1["slope_kPa_per_m3m3"], b1["vwc_mean"]
        assert np.allclose(sim_b1(tr), (slope, vmean), rtol=1e-9), "sim B1 changed"
    else:
        slope, vmean = sim_b1(tr)
        b1 = {"slope_kPa_per_m3m3": slope, "vwc_mean": vmean, "fit": "A7 fixed effects on the 512 training columns, full noise"}
        write_json(b1, b1p)
    log("sim B1", b1)
    rtr, rho = sim_rbank(tr, slope, vmean), sim_rbank(ho, slope, vmean)
    gen = torch.Generator(device="cpu").manual_seed(17)
    vs, vt = A.Pool(rho, sids=torch.arange(ho.stat.shape[0], device=dev)).draw(A.VAL_N, gen)
    pool = A.Pool(rtr, sids=torch.arange(tr.stat.shape[0], device=dev))
    ns_, nt_ = pool.draw(A.VAL_N, gen)
    out, info = [], {}
    for s in A.SEEDS:
        if done(s):
            out.append(A.load_net(paths[s], dev))
            continue
        torch.manual_seed(s)
        net = A.make_net(len(A.FEATS) + 1).to(dev)
        A.set_norm(net, rtr, ns_, nt_)
        net, hist = A.fit(net, pool, (vs, vt, rho), A.MAX_EPOCHS, A.LR, A.SIM_EPOCH, s, log=log, tag="AR")
        chk = A.check_inputs(net, A.FEATS + ["b1_k"])
        assert chk["ok"], chk
        A.save_net(net, str(paths[s]) + ".tmp")
        __import__("os").replace(str(paths[s]) + ".tmp", paths[s])
        write_json({"val_rmse_residual_history_kPa": hist, "check": chk}, paths[s].with_suffix(".json"))
        out.append(net)
    del tr, ho, rtr, rho, pool
    gc.collect(); torch.cuda.empty_cache()
    return out, b1


# ---------------------------------------------------------------- G-sim (A1.2)
def ev_cells():
    return np.arange(0, K_GSIM * 24), np.arange(90 * 24, B.N_OUT, P31.GSIM_EVAL_EVERY_H)


def by_class(E, cls):
    return {k: DG.rmse(E, np.broadcast_to((cls == k)[:, None], E.shape))[0] for k in sorted(set(cls))}


def permute_v(bank, seed=17):
    """Permute the VWC of each series in time, in place (A1.2 (d))."""
    import torch
    ns, n = bank.stat.shape[0], B.N_OUT
    v = bank.v.view(ns, n)
    g = torch.Generator(device="cpu").manual_seed(seed)
    for s in range(ns):
        v[s] = v[s][torch.randperm(n, generator=g).to(v.device)]


def az_eval(az, bank, zs):
    """A-Z with one soil vector per series, offset K over the first 14 days; errors on the G-sim cells."""
    win, ev = ev_cells()
    t1 = np.r_[win, ev]
    ns = bank.stat.shape[0]
    ys = bank.y.view(ns, B.N_OUT)[:, :].cpu().numpy()[:, t1]
    st = bank.stat.cpu().numpy()
    E = np.full((ns, len(ev)), np.nan)
    w = np.r_[np.ones(len(win), bool), np.zeros(len(ev), bool)]
    for s in range(ns):
        p = A.predict(az, bank, s, t1, np.r_[st[s, :2], zs[s]])
        u, _ = A.calib_K(p, ys[s], w)
        E[s] = np.clip(u, *A.LIM)[~w] - ys[s, ~w]
    return E


def ar_eval(arn, rb):
    """A-R (lambda = 1) and B1 on the G-sim cells, k = 14 (rb.kfix = 14): errors (A-R, B1)."""
    _, ev = ev_cells()
    ns, n = rb.stat.shape[0], B.N_OUT
    rhat = A.predict(arn, rb, np.repeat(np.arange(ns), len(ev)), np.tile(ev, ns)).reshape(ns, len(ev))
    v, y = rb.vraw.view(ns, n).cpu().numpy()[:, ev], rb.base.y.view(ns, n).cpu().numpy()[:, ev]
    b1 = rb.slope * (v - rb.vmean) + rb.off[:, KS.index(K_GSIM)].cpu().numpy()[:, None]
    return np.clip(b1 + rhat, *A.LIM) - y, np.clip(b1, *A.LIM) - y


def g_sim(cols, ak, az, arn, b1, dev):
    path = WORK / "gsim.json"
    if load(path) is not None:
        return load(path)
    part = WORK / "gsim_part.json"
    g = load(part) or {}
    c = cols[cols.split == "holdout"].reset_index(drop=True)
    cls = np.repeat(c.top_cls.to_numpy(), 6)
    z_lo, z_hi, starts = P31.soil_bounds_starts(cols)
    if SMOKE:
        g["pwp3_1_identity"] = {"match": True, "note": "smoke"}
    if "pwp3_1_identity" not in g:  # D2: same weights as pwp3_1
        ref = pd.read_csv("artifacts/gates/pwp3_1_gsim_diagnosis.csv").set_index("check").RMSE_kPa
        e_ak = DG.rmse(DG.errors(c, ak, dev, "clean")[0])[0]
        g["pwp3_1_identity"] = {"AK_clean": e_ak, "AK_clean_pwp3_1": float(ref["A-K clean (G-sim check 1)"]),
                                "match": bool(abs(e_ak - ref["A-K clean (G-sim check 1)"]) < 1e-6)}
        write_json(g, part)
    if "a" not in g:
        E = DG.errors(c, az, dev, "clean")[0]
        r = DG.rmse(E)[0]
        g["a"] = {"check": "A-Z, true soil vector, noise off, k = 14", "RMSE_kPa": r, "pass": bool(r < GSIM_RMSE),
                  "RMSE_by_class": by_class(E, cls)}
        write_json(g, part)
    log("G-sim (a)", g["a"]["RMSE_kPa"])
    bank = P31.sim_bank(c, dev, "clean")
    ns = bank.stat.shape[0]
    zp = WORK / "gsim_b_z.json"
    zs = load(zp) or []
    if "b" not in g:
        win, _ = ev_cells()
        y = bank.y.view(ns, B.N_OUT).cpu().numpy()
        t0 = time.time()
        for s in range(len(zs), ns):
            z, fobj, nev = A.az_search(az, bank, s, win, y[s, win], z_lo, z_hi, starts)
            zs.append([float(x) for x in z])
            if (s + 1) % 20 == 0 or s + 1 == ns:
                write_json(zs, zp)
                log(f"G-sim (b) soil search {s + 1}/{ns}, {time.time() - t0:.0f} s")
        Z = np.array(zs)
        edge = (np.isclose(Z, z_lo, atol=1e-6) | np.isclose(Z, z_hi, atol=1e-6))
        E = az_eval(az, bank, Z)
        r = DG.rmse(E)[0]
        g["b"] = {"check": "A-Z, soil vector found on the first 14 days (Nelder-Mead), noise off, k = 14", "RMSE_kPa": r,
                  "pass": bool(r < GSIM_RMSE), "RMSE_by_class": by_class(E, cls),
                  "share_series_soil_vector_at_bound": float(edge.any(1).mean()),
                  "share_at_bound_by_parameter": dict(zip(A.SOIL, edge.mean(0).round(4).tolist()))}
        write_json(g, part)
    log("G-sim (b)", g["b"]["RMSE_kPa"], g["b"]["share_series_soil_vector_at_bound"])
    if "c" not in g:
        rb = sim_rbank(bank, b1["slope_kPa_per_m3m3"], b1["vwc_mean"], KS.index(K_GSIM))
        Ear, Eb1 = ar_eval(arn, rb)
        same = np.isfinite(Ear) & np.isfinite(Eb1)
        ra, rb1 = DG.rmse(Ear, same)[0], DG.rmse(Eb1, same)[0]
        g["c"] = {"check": "A-R lambda = 1 vs B1 (simulation slope), noise off, k = 14, same cells", "RMSE_kPa": ra,
                  "RMSE_B1_sim_kPa": rb1, "pass": bool(ra < rb1), "RMSE_by_class": by_class(Ear, cls),
                  "RMSE_B1_by_class": by_class(Eb1, cls)}
        write_json(g, part)
    log("G-sim (c)", g["c"]["RMSE_kPa"], g["c"]["RMSE_B1_sim_kPa"])
    del bank
    gc.collect()
    if "d" not in g:
        g["d"] = {}
        pb = P31.sim_bank(c, dev, "clean")
        permute_v(pb)
        if g["b"]["pass"]:
            E = az_eval(az, pb, np.array(zs))
            r = DG.rmse(E)[0]
            g["d"]["A-Z"] = {"RMSE_permuted_kPa": r, "RMSE_unpermuted_kPa": g["b"]["RMSE_kPa"],
                             "rise": r / g["b"]["RMSE_kPa"] - 1, "pass": bool(r >= (1 + PERM_RISE) * g["b"]["RMSE_kPa"]),
                             "RMSE_by_class": by_class(E, cls), "soil_vector": "found in (b) on the unpermuted series"}
        if g["c"]["pass"]:
            rb = sim_rbank(pb, b1["slope_kPa_per_m3m3"], b1["vwc_mean"], KS.index(K_GSIM))  # B1 sees the permuted VWC too
            Ear, _ = ar_eval(arn, rb)
            r = DG.rmse(Ear)[0]
            ob = P31.sim_bank(c, dev, "clean")  # info only: the net sees the permuted VWC, the B1 term the true one
            rb2 = sim_rbank(ob, b1["slope_kPa_per_m3m3"], b1["vwc_mean"], KS.index(K_GSIM))
            rb2.base = pb
            Enet, _ = ar_eval(arn, rb2)
            g["d"]["A-R"] = {"RMSE_permuted_kPa": r, "RMSE_unpermuted_kPa": g["c"]["RMSE_kPa"],
                             "rise": r / g["c"]["RMSE_kPa"] - 1, "pass": bool(r >= (1 + PERM_RISE) * g["c"]["RMSE_kPa"]),
                             "RMSE_by_class": by_class(Ear, cls),
                             "info_net_inputs_only_permuted_RMSE_kPa": DG.rmse(Enet)[0]}
            del ob, rb2
        del pb
        gc.collect()
        write_json(g, part)
    g["candidates"] = [v for v, ok in (("A-Z", g["b"]["pass"] and g["d"].get("A-Z", {}).get("pass", False)),
                                       ("A-R", g["c"]["pass"] and g["d"].get("A-R", {}).get("pass", False))) if ok]
    g["rule"] = "a: code check; a variant passes with (b)+(d) for A-Z or (c)+(d) for A-R (A1.2)"
    write_json(g, path)
    return g


# ---------------------------------------------------------------- real data
def real_info(bank, idx):
    """Raw VWC per bin (tensor, NaN kept) and, per series, the k-day window bin ranges from day 0 and the whole-hour
    mask (for the B1 slope fit)."""
    import torch
    vr = torch.full_like(bank.y, float("nan"))
    info = {}
    for pid, sid in idx.items():
        s = R.base(pid)
        o, n = int(bank.meta[sid][0]), int(bank.meta[sid][2])
        vr[o:o + n] = torch.as_tensor(np.asarray(s.vwc, np.float32), device=bank.dev)
        t, y = pd.DatetimeIndex(s.t), np.clip(s.target, *A.LIM)
        day0 = W.day0_of(t, y, s.vwc)
        rng = [(0, 0)] * len(KS) if day0 is None else [(int(t.searchsorted(day0)), int(t.searchsorted(day0 + k * W.DAY))) for k in KS]
        info[pid] = {"win": rng, "hour": np.asarray((t.minute == 0) & (t.second == 0))}
        R._SER.clear(); R._GRID.clear()
    return vr, info


def real_rbank(bank, idx, vr, info, slope, vmean):
    """RBank over the real bank with one B1 slope; offsets per series and k over its own k-day window."""
    import torch
    off = np.zeros((len(idx), len(KS)), np.float32)
    y_all, v_all = bank.y.cpu().numpy(), vr.cpu().numpy()
    for pid, sid in idx.items():
        o, n = int(bank.meta[sid][0]), int(bank.meta[sid][2])
        y, br = y_all[o:o + n].astype(float), slope * (v_all[o:o + n].astype(float) - vmean)
        wins = []
        for a, b in info[pid]["win"]:
            w = np.zeros(n, bool); w[a:b] = True; wins.append(w)
        off[sid] = AR.offsets(br, y, wins)
    return AR.RBank(bank, vr, slope, vmean, torch.as_tensor(off))


def slope_of(raw_b1, vwc):
    """(slope, vmean) of an A7 B1 raw prediction (= slope (vwc - vmean)), recovered exactly from the series."""
    m = ~np.isnan(raw_b1) & ~np.isnan(vwc)
    g, c = np.polyfit(vwc[m], raw_b1[m], 1)
    vmean = -c / g
    assert np.nanmax(np.abs(g * (vwc[m] - vmean) - raw_b1[m])) < 1e-4 * max(1.0, np.nanmax(np.abs(raw_b1[m]))), "B1 not linear"
    return float(g), float(vmean)


SD_MIN = 1e-8  # D10: an input with sd below this on the training set is dropped (constant during training)


def norm_sample(bank, sid, t):
    """The sub-sample models_sim2real.set_norm uses for its statistics (same generator, seed 17)."""
    import torch
    if len(sid) > 20000:
        i = torch.randperm(len(sid), generator=torch.Generator().manual_seed(17))[:20000].to(sid.device)
        sid, t = sid[i], t[i]
    return bank.x(sid, t)


def constant_inputs(bank, sid, t, n_in):
    """Indices of the first n_in inputs whose sd on the normalisation sample is < SD_MIN."""
    import torch
    with torch.no_grad():
        x, _ = norm_sample(bank, sid, t)
        sd = x[:, -1, :n_in].double().std(0)
    return [i for i in range(n_in) if float(sd[i]) < SD_MIN]


def make_keep_net(keep):
    """models_sim2real.make_net on the kept input channels only (D10): same GRU(32) and head, the dropped channels are
    never seen. Buffers mu/sd over the kept channels; `keep` is saved with the state."""
    import torch
    import torch.nn as nn

    class KeepNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = nn.GRU(len(keep), A.HIDDEN, num_layers=1, batch_first=True)
            self.head = nn.Linear(A.HIDDEN, 1)
            self.register_buffer("keep", torch.tensor(keep, dtype=torch.long))
            for b in ("mu", "sd"):
                self.register_buffer(b, torch.zeros(len(keep)))
            self.register_buffer("ymu", torch.zeros(()))
            self.register_buffer("ysd", torch.ones(()))

        def forward(self, x):
            _, h = self.gru((x[..., self.keep] - self.mu) / self.sd)
            return self.head(h[-1]).squeeze(1)

    return KeepNet()


def train_nosim_keep(bank, idx, train, val, tag, n_in=len(A.FEATS)):
    """NoSim as P31.train_real (same pools, seeds, fit), but inputs constant on the training set are dropped (D10)."""
    import torch
    s, t = P31.pool_of(bank, idx, train)
    vs, vt = P31.pool_of(bank, idx, val, cap=50_000)
    drop = constant_inputs(bank, s, t, n_in)
    keep = [i for i in range(n_in) if i not in drop]
    log(f"NoSim {tag}: inputs dropped (sd < {SD_MIN} on the training set): {[A.FEATS[i] for i in drop]}")
    nets = []
    for seed in A.SEEDS:
        torch.manual_seed(seed)
        net = make_keep_net(keep).to(bank.dev)
        with torch.no_grad():
            x, y = norm_sample(bank, s, t)
            last = x[:, -1, keep].double()
            net.mu.copy_(last.mean(0).float())
            net.sd.copy_((last.std(0) + 1e-6).float())
            net.ymu.copy_(y.double().mean().float())
            net.ysd.copy_((y.double().std() + 1e-6).float())
        nets.append(A.fit(net, A.Pool(bank, s, t), (vs, vt), A.MAX_EPOCHS, A.LR, A.REAL_EPOCH, seed, log=log, tag=f"NoSim {tag}")[0])
    return nets, [A.FEATS[i] for i in drop]


def train_nosim_r(rb, idx, train, val, tag):
    import torch
    s, t = P31.pool_of(rb, idx, train)
    vs, vt = P31.pool_of(rb, idx, val, cap=50_000)
    nets = []
    for seed in A.SEEDS:
        torch.manual_seed(seed)
        net = A.make_net(len(A.FEATS) + 1).to(rb.dev)
        A.set_norm(net, rb, s, t)
        nets.append(A.fit(net, A.Pool(rb, s, t), (vs, vt), A.MAX_EPOCHS, A.LR, A.REAL_EPOCH, seed, log=log, tag=f"NoSim-R {tag}")[0])
    return nets


def score(ds, unit, pid, sid, bank, t, y, cells0, day0, raw_b, b_empty_b1, nets, zinfo):
    """Every model x k, the residual models x lambda x k, the oracles and the periodic protocols, on cells = cells0
    minus the revisit windows of the main protocol. Returns (Acc, row dict)."""
    t = pd.DatetimeIndex(t)
    rev_main = AR.revisit_mask(t, day0, *AR.PROTOCOLS[AR.MAIN][1:])
    cells = cells0 & ~rev_main
    acc = P31.Acc()
    acc.n = int(cells.sum())
    yc = y[cells]
    rev_any = np.zeros(len(t), bool)
    for _, r_, T in AR.PROTOCOLS.values():
        rev_any |= AR.revisit_mask(t, day0, r_, T)
    wins = {k: W.w_fix(day0, k).mask(t) for k in KS}
    need = np.flatnonzero(cells0 | wins[max(KS)] | rev_any)  # predictions are needed on cells and every window

    def full(p):
        a = np.full(len(t), np.nan)
        a[need] = p
        return a

    gru = [m for m in ("NoSim", "A-K", "A-RK") if m in nets]
    raw = {m: full(A.predict(nets[m], bank, sid, need)) for m in gru}
    bempty = {"B0": 0.0, "B1": b_empty_b1}
    fixed = {}  # (model, lam, k) -> calibrated prediction over the series
    z_lo, z_hi, starts = zinfo
    zrow = {}
    for k in KS:
        win = wins[k]
        for m in ("B0", "B1"):
            fixed[(m, None, k)] = A.calib_K(raw_b[m], y, win, bempty[m])[0]
        for m in gru:
            fixed[(m, None, k)] = A.calib_K(raw[m], y, win)[0]
        if "A-Z" in nets:
            wh = np.flatnonzero(win & np.asarray((t.minute == 0) & (t.second == 0)))
            z, fobj, _ = A.az_search(nets["A-Z"], bank, sid, wh, y[wh], z_lo, z_hi, starts)
            if np.isnan(fobj):
                err("AZ_EMPTY_WINDOW", f"{pid} k={k}", len(wh))
            zrow[k] = {"z": [float(v) for v in z], "at_bound": bool((np.isclose(z, z_lo, atol=1e-6) | np.isclose(z, z_hi, atol=1e-6)).any())}
            r = full(A.predict(nets["A-Z"], bank, sid, need, np.r_[bank.stat[sid].cpu().numpy()[:2], z]))
            fixed[("A-Z", None, k)] = A.calib_K(r, y, win)[0]
            if k == K_SEL:
                raw["A-Z"] = r
        b1k, b = A.calib_K(raw_b["B1"], y, win, bempty["B1"])
        for m in ("A-R", "NoSim-R"):
            if m not in nets:
                continue
            rbm = nets[m + "_rb"]
            rbm.off[sid, :] = float(b)  # the series' own B1(k) offset: lambda = 0 is B1(k) exactly
            rbm.kfix = KS.index(k)
            rh = full(A.predict(nets[m], rbm, sid, need))
            rbm.kfix = None
            for lam in LAMS:
                fixed[(m, lam, k)] = b1k + lam * rh
            if k == K_SEL:
                raw[(m, "rhat")] = rh
    for key, u in fixed.items():
        uc = np.clip(u, *A.LIM)[cells]
        if np.isnan(uc).any():
            err("NAN_ON_COMMON_CELLS", f"{pid} {key}", int(np.isnan(uc).sum()))
            raise SystemExit(f"NaN prediction on common cells: {pid} {key}")  # A2 of pwp1_2: every model on every cell
        acc.add(key, uc - yc)
    orc = {("B1", None): raw_b["B1"], **{(m, None): raw[m] for m in ("NoSim", "A-K", "A-RK", "A-Z") if m in raw}}
    for m in ("A-R", "NoSim-R"):
        if (m, "rhat") in raw:
            for lam in LAMS:
                orc[(m, lam)] = raw_b["B1"] + lam * raw[(m, "rhat")]
    for (m, lam), rr in orc.items():
        u, _ = A.calib_K(rr, y, cells, bempty.get(m, 0.0))
        acc.add((m, lam, "oracle"), np.clip(u, *A.LIM)[cells] - yc)
    for name, (k, r_, T) in AR.PROTOCOLS.items():
        for (m, lam, kk), u in fixed.items():
            if kk == k and m != "B0":
                up, _ = AR.periodic(u, y, t, day0, r_, T)
                acc.add((m + "-R", lam, name), np.clip(up, *A.LIM)[cells] - yc)
    row = {"dataset": ds, "unit": unit, "sid": pid, "day0": day0, "n_cells_pwp3_0": int(cells0.sum()),
           "n_cells": int(cells.sum()), "n_dropped_revisit_R(7,3,60)": int((cells0 & rev_main).sum()),
           **{f"az_z_k{k}": json.dumps(v["z"]) for k, v in zrow.items()},
           **{f"az_at_bound_k{k}": v["at_bound"] for k, v in zrow.items()}}
    return acc, row


def model_nets(fold_nets, sim, cand):
    nets = {"NoSim": fold_nets["NoSim"], "A-RK": fold_nets["A-RK"], "A-K": sim["A-K"]}
    if "A-Z" in cand:
        nets["A-Z"] = sim["A-Z"]
    if "A-R" in cand:
        nets["A-R"], nets["A-R_rb"] = sim["A-R"], fold_nets["rb_ar"]
        nets["NoSim-R"], nets["NoSim-R_rb"] = fold_nets["NoSim-R"], fold_nets["rb"]
    return nets


def run_d2(bank, idx, vr, info, sim, zinfo, cand):
    folds = P31.d2_folds()
    stations = sorted(folds)
    by_station = {}
    for pid, ds, unit in P31.real_series():
        by_station.setdefault(unit if ds == "D2" else ds, []).append(pid)
    other = by_station["D3"] + by_station["D4"]
    accs, rows = [], []
    for fold in (folds[:1] if SMOKE else folds):
        cache = WORK / f"d2_{fold}.pkl"
        if load(cache, "pkl") is not None:
            a, r = load(cache, "pkl")
            accs += a; rows += r
            continue
        t0 = time.time()
        val = SP.next_alpha(fold, stations)
        train = [p for st in stations if st not in (fold, val) for p in by_station[st]] + other
        nos, ark = P31.train_real(bank, idx, train, by_station[val], train + by_station[val], sim["A-K"], fold)
        df = P31.d2_fold_df(fold)
        blocks = R3.by_sid(df)
        sl0 = blocks[0][1]
        slope, vmean = slope_of(sl0.B1.to_numpy(float), np.asarray(R.base(blocks[0][0]).vwc, float))
        fn = {"NoSim": nos, "A-RK": ark}
        if "A-R" in cand:
            fn["rb"] = real_rbank(bank, idx, vr, info, slope, vmean)
            fn["NoSim-R"] = train_nosim_r(fn["rb"], idx, train, by_station[val], fold)
            fn["rb_ar"] = real_rbank(bank, idx, vr, info, slope, vmean)
        nets = model_nets(fn, sim, cand)
        fa, fr = [], []
        for pid, sl in blocks:
            s = R.base(pid)
            t, y, day0, cells0 = P31.d2_cells(sl, s.vwc)
            g, vm = slope_of(sl.B1.to_numpy(float), np.asarray(s.vwc, float))
            assert abs(g - slope) < 1e-4 * abs(slope) and abs(vm - vmean) < 1e-4, (pid, "one B1 model per fold")
            ncell = int((cells0 & ~AR.revisit_mask(t, day0, *AR.PROTOCOLS[AR.MAIN][1:])).sum())
            excl = ncell < P31.MIN_DAYS * 144
            if excl:
                fr.append({"dataset": "D2", "unit": fold, "sid": pid, "n_cells": ncell, "excluded": True})
            else:
                a, r = score("D2", fold, pid, idx[pid], bank, t, y, cells0, day0,
                             {"B0": sl.B0.to_numpy(float), "B1": sl.B1.to_numpy(float)}, float(sl.b0_mean.iat[0]), nets, zinfo)
                a.unit = fold
                fa.append(a); fr.append({**r, "excluded": False})
            R._SER.clear(); R._GRID.clear()
        write_bytes(cache, pickle.dumps((fa, fr)))
        accs += fa; rows += fr
        log(f"D2 fold {fold}: {len(fa)} series scored, {time.time() - t0:.0f} s")
        del nets, fn, nos, ark, df
        gc.collect()
        __import__("torch").cuda.empty_cache()
    return accs, rows


def run_d34(bank, idx, vr, info, sim, zinfo, cand):
    """D3, D4 (report only): NoSim, A-RK and NoSim-R trained on all of D2 (NoSim early stopping on Adjuntas, E4 of PA-1);
    B1 (A7) refitted on the other series of the same dataset (as pwp3_1); NoSim-R targets use B1 fitted on all of D2."""
    cache = WORK / "d34.pkl"
    if load(cache, "pkl") is not None:
        return load(cache, "pkl")
    ser = P31.real_series()
    d2 = [p for p, ds, _ in ser if ds == "D2"]
    val = [p for p, ds, u in ser if ds == "D2" and u == "Adjuntas"]
    tr = [p for p in d2 if p not in val]
    _, ark = P31.train_real(bank, idx, tr, val, d2, sim["A-K"], "allD2")
    nos, _ = train_nosim_keep(bank, idx, tr, val, "allD2")  # D10: sensor_mps is 1 on every D2 series
    fn = {"NoSim": nos, "A-RK": ark}
    if "A-R" in cand:
        yv, vv = bank.y.cpu().numpy(), vr.cpu().numpy()
        V, Y = [], []
        for p in d2:
            o, n = int(bank.meta[idx[p]][0]), int(bank.meta[idx[p]][2])
            h = info[p]["hour"]
            V.append(vv[o:o + n][h].astype(float)); Y.append(yv[o:o + n][h].astype(float))
        sl2, vm2 = AR.b1_slope(V, Y)
        fn["NoSim-R"] = train_nosim_r(real_rbank(bank, idx, vr, info, sl2, vm2), idx, tr, val, "allD2")
    accs, rows = [], []
    for ds in ("D3", "D4"):
        pids = [(p, u) for p, d, u in ser if d == ds]
        for pid, unit in pids:
            clip = lambda yy, tt: np.clip(yy, *A.LIM)  # noqa: E731
            s = R.tgt(R.base(pid), clip)
            others = [R.tgt(R.base(p), clip) for p, _ in pids if p != pid]
            b1 = MD.B1().fit(others)
            b_mean = float(np.mean(np.concatenate([o.target[F.hour_mask(o) & ~np.isnan(o.target)] for o in others])))
            t, y = pd.DatetimeIndex(s.t), s.target
            day0 = W.day0_of(t, y, s.vwc)
            cells0 = F.eval_mask(s, np.ones(len(s), bool)) & np.asarray(t >= day0 + P31.EVAL_START) & ~np.isnan(F.series_S(s))
            if "A-R" in cand:  # the test series' B1 is this dataset's B1
                slope, vmean = float(b1.lr_.coef_[0]), float(b1.vwc_mean_)
                fn["rb"] = fn["rb_ar"] = real_rbank(bank, idx, vr, info, slope, vmean)
            nets = model_nets(fn, sim, cand)
            ncell = int((cells0 & ~AR.revisit_mask(t, day0, *AR.PROTOCOLS[AR.MAIN][1:])).sum())
            excl = ncell < P31.MIN_DAYS * 24 * SP.bins_per_hour(s.step_h)
            if excl:
                rows.append({"dataset": ds, "unit": unit, "sid": pid, "n_cells": ncell, "excluded": True})
            else:
                a, r = score(ds, unit, pid, idx[pid], bank, t, y, cells0, day0,
                             {"B0": np.full(len(s), b_mean), "B1": b1.predict(s)}, b_mean, nets, zinfo)
                a.unit = unit
                accs.append(a); rows.append({**r, "excluded": False})
            R._SER.clear(); R._GRID.clear()
    res = (accs, rows)
    write_bytes(cache, pickle.dumps(res))
    return res


# ---------------------------------------------------------------- tables and gates
def metric_table(ds, accs):
    units = sorted({a.unit for a in accs})
    keys = sorted({k for a in accs for k in a.sse}, key=str)
    n = np.array([sum(a.n for a in accs if a.unit == u) for u in units], float)
    sse = np.array([[sum(a.sse.get(key, np.nan) for a in accs if a.unit == u) for key in keys] for u in units])
    rm = np.sqrt(sse.sum(0) / n.sum())
    bs = M.block_bootstrap(list(range(len(units))), lambda pick: np.sqrt(sse[pick].sum(0) / n[pick].sum()),
                           n_boot=R.N_BOOT, seed=R.BOOT_SEED)
    rows = []
    for i, (m, lam, k) in enumerate(keys):
        lo, hi = M.ci95(bs[:, i])
        proto = isinstance(k, str) and k.startswith("R(")
        rows.append({"dataset": ds, "model": m, "lambda": lam, "k": None if proto else k, "protocol": k if proto else "W-fix(k)" if k != "oracle" else "oracle",
                     "RMSE": float(rm[i]), "RMSE_ci_2.5": lo, "RMSE_ci_97.5": hi, "n_cells": int(n.sum()),
                     "n_series": len(accs), "n_units": len(units), "provenance": "THIRD_PARTY_SENSOR", "analysis": "EXPLORATORY_DEV"})
    return pd.DataFrame(rows), bs, keys


def rm_of(met, model, k, lam=None, protocol=None):
    d = met[(met.dataset == "D2") & (met.model == model)]
    d = d[d["lambda"].isna()] if lam is None else d[d["lambda"] == lam]
    d = d[d.protocol == protocol] if protocol else d[d.k == k]
    return float(d.RMSE.iat[0])


def pick_lambda(met, model):
    r = {lam: rm_of(met, model, K_SEL, lam) for lam in LAMS}
    best = min(r.values())
    return min(lam for lam in LAMS if r[lam] - best < LAM_TIE), r  # smaller lambda within 0.5 kPa of the best


def gates(met, bs, keys, cand):
    out = {"candidates_after_G_sim": cand}
    d = lambda a, b: M.ci95(bs[:, keys.index(a)] - bs[:, keys.index(b)])  # noqa: E731
    b1_7, b1_14 = rm_of(met, "B1", K_SEL), rm_of(met, "B1", 14)
    if cand:
        sel = {}
        if "A-R" in cand:
            lam, r = pick_lambda(met, "A-R")
            sel["A-R"] = rm_of(met, "A-R", K_SEL, lam)
            out["lambda"] = {"selected": lam, "rmse_k7_by_lambda": r, "rule": "lowest RMSE at k = 7; < 0.5 kPa apart -> smaller lambda"}
            lam_n, rn = pick_lambda(met, "NoSim-R")
            out["NoSim_R_lambda"] = {"selected": lam_n, "rmse_k7_by_lambda": rn, "rule": "same rule as A-R (A1.1)"}
        if "A-Z" in cand:
            sel["A-Z"] = rm_of(met, "A-Z", K_SEL)
        pick = min(sel, key=sel.get)
        if len(sel) == 2 and abs(sel["A-Z"] - sel["A-R"]) < VAR_TIE:
            pick = "A-R"  # closer to B1
        lam = out.get("lambda", {}).get("selected") if pick == "A-R" else None
        out["selection"] = {"selected": pick, "rmse_k7": sel, "rule": "lower RMSE at k = 7; < 1 kPa apart -> A-R (A1.3)"}
        auto_fail = pick == "A-R" and lam == 0.0
        out["G_dev"] = {"rule": "RMSE(selected, k = 7) < RMSE(B1, k = 7) on D2", "rmse_selected": sel[pick], "rmse_B1": b1_7,
                        "diff": sel[pick] - b1_7, "diff_ci95_unit_bootstrap": d((pick, lam, K_SEL), ("B1", None, K_SEL)),
                        "lambda_zero_auto_fail": auto_fail, "pass": bool(sel[pick] < b1_7 and not auto_fail)}
        nos = ("NoSim-R", out["NoSim_R_lambda"]["selected"]) if pick == "A-R" else ("NoSim", None)
        out["NoSim_form"] = {"model": nos[0], "lambda": nos[1], "rmse_k7": rm_of(met, nos[0], K_SEL, nos[1])}
    else:
        out["G_dev"] = {"pass": False, "note": "no variant passed G-sim: AI branch SIM2REAL_STOPPED_SIM"}
    rr = rm_of(met, "B1-R", None, protocol=AR.MAIN)
    out["G_dev_R"] = {"rule": "RMSE(B1-R(7,3,60)) < RMSE(B1 W-fix(14)) on D2", "rmse_B1_R": rr, "rmse_B1_wfix14": b1_14,
                      "diff": rr - b1_14, "diff_ci95_unit_bootstrap": d(("B1-R", None, AR.MAIN), ("B1", None, 14)),
                      "pass": bool(rr < b1_14)}
    out["H4_dev_exploratory"] = {"delta": rr - b1_14, "ci95": out["G_dev_R"]["diff_ci95_unit_bootstrap"],
                                 "would_pass_m2": bool(rr - b1_14 <= -2 and out["G_dev_R"]["diff_ci95_unit_bootstrap"][1] < 0)}
    if cand and out["G_dev"]["pass"]:
        pick, lam = out["selection"]["selected"], out.get("lambda", {}).get("selected") if out["selection"]["selected"] == "A-R" else None
        ai = rm_of(met, pick + "-R", None, lam, AR.MAIN)
        out["H5_dev_exploratory"] = {"delta": ai - rr, "ci95": d((pick + "-R", lam, AR.MAIN), ("B1-R", None, AR.MAIN))}
    out["conclusion_AI"] = ("SIM2REAL_STOPPED_SIM" if not cand else
                            "SIM2REAL_NOT_SUPPORTED_DEV" if not out["G_dev"]["pass"] else "PASSED_G_DEV")
    out["conclusion_recal"] = "PASSED_G_DEV_R" if out["G_dev_R"]["pass"] else "STOP_AT_G_DEV_R"
    return out


def environment(t0, hashes, extra):
    import scipy
    import torch
    env = {"milestone": "pwp3_1b", "analysis_type": "EXPLORATORY_DEV", "started_utc": t0,
           "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "python": sys.version, "platform": platform.platform(),
           "packages": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__, "torch": torch.__version__},
           "device": A.device(), "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
           "cudnn_deterministic": True, "seeds": A.SEEDS, "plan": P31.PLAN.as_posix(), "plan_commit": P31.PLAN_COMMIT,
           "plan_sha256": P31.PLAN_SHA256, "amendment": AMEND.as_posix(), "amendment_commit": AMEND_COMMIT,
           "amendment_sha256_lf": AMEND_SHA256, "amendment_sha256_working_copy": R.sha256(AMEND),
           "run_commit": R.git("rev-parse", "HEAD"), "input_sha256": hashes, "n_boot": R.N_BOOT, "boot_seed": R.BOOT_SEED, **extra}
    write_json(env, OUT / "pwp3_1b_environment.json")


def main():
    import torch
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    t0 = dt.datetime.now(dt.timezone.utc).isoformat()
    WORK.mkdir(parents=True, exist_ok=True)
    dev = A.device()
    hashes, man = check_inputs()
    log("inputs OK", dev)
    rep = P31.repro()
    write_csv(pd.DataFrame(rep), "pwp3_1b_repro_check.csv")
    log("reproduction", rep)
    gate = {"milestone": "pwp3_1b", "analysis_type": "EXPLORATORY_DEV", "plan_commit": P31.PLAN_COMMIT,
            "amendment_commit": AMEND_COMMIT, "reproduction": rep, "reproduction_pass": all(r["pass"] for r in rep)}
    fin = lambda stop: (write_json(gate, OUT / "pwp3_1b_gate_result.json"),  # noqa: E731
                        pd.DataFrame(ERRORS, columns=["kind", "where", "value"]).to_csv(OUT / "pwp3_1b_errors.csv", index=False, lineterminator="\n"),
                        environment(t0, hashes, {"stopped": stop}))
    if not gate["reproduction_pass"]:
        fin("reproduction failed")
        raise SystemExit("reproduction failed: stop and report")
    cols = P31.sim_tables()
    sim = {"A-K": nets_of("AK", dev), "A-Z": nets_of("AZ", dev)}
    sim["A-R"], b1sim = train_ar(cols, dev)
    gs = g_sim(cols, sim["A-K"], sim["A-Z"], sim["A-R"], b1sim, dev)
    gate["G_sim"] = gs
    gate["sim_B1"] = b1sim
    log("G-sim", {k: gs[k].get("pass") if isinstance(gs[k], dict) and "pass" in gs[k] else gs[k] for k in ("a", "b", "c", "candidates")})
    if not gs["pwp3_1_identity"]["match"]:
        fin("pwp3_1 weights do not reproduce")
        raise SystemExit("A-K does not reproduce pwp3_1: stop (D2)")
    if not gs["a"]["pass"] and not SMOKE:
        fin("G-sim (a) failed: code defect")
        raise SystemExit("G-sim (a) failed: find the code defect (A1.2)")
    cand = ["A-Z", "A-R"] if SMOKE else gs["candidates"]
    zinfo = P31.soil_bounds_starts(cols)
    bank, idx = P31.real_bank(dev)
    vr, info = real_info(bank, idx)
    accs2, rows2 = run_d2(bank, idx, vr, info, sim, zinfo, cand)
    accs34, rows34 = run_d34(bank, idx, vr, info, sim, zinfo, cand)
    mets, bss = [], {}
    for ds, accs in (("D2", accs2), ("D3", [a for a in accs34 if a.unit != "Sitka"]), ("D4", [a for a in accs34 if a.unit == "Sitka"])):
        if accs:
            mt, bs, keys = metric_table(ds, accs)
            mets.append(mt); bss[ds] = (bs, keys)
    met = pd.concat(mets, ignore_index=True)
    write_csv(met, "pwp3_1b_dev_metrics.csv")
    write_csv(pd.DataFrame(rows2 + rows34), "pwp3_1b_dev_series.csv")
    write_csv(pd.DataFrame([{"protocol": n, "k": k, "r": r_, "T": T, **{f"days_year{i + 1}": d for i, d in enumerate(AR.tensiometer_days(k, r_, T))}}
                            for n, (k, r_, T) in AR.PROTOCOLS.items()] + [{"protocol": "W-fix(14)", "k": 14, "r": 0, "T": None,
                                                                          "days_year1": 14, "days_year2": 0, "days_year3": 0}]),
              "pwp3_1b_protocol_cost.csv")
    gate.update(gates(met, *bss["D2"], cand))
    log("gates", {k: gate[k] for k in ("conclusion_AI", "conclusion_recal")})
    fin(None)
    log("done")


if __name__ == "__main__":
    main()
