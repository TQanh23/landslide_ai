"""pwp3_1b: why NoSim has exactly the RMSE of B0 on D3 (report-only table, deviation D10). THIRD_PARTY_SENSOR,
exploratory. Retrains NoSim on all of D2 exactly as run_pwp3_1b.run_d34 (same code path and seeds), checks that the
D3 RMSE reproduces pwp3_1b_dev_metrics.csv, then looks at the NoSim output and its normalised inputs on D3.
Writes results/pwp3_1b/pwp3_1b_nosim_d3_check.csv. Run from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp3_1b/diag_nosim_d3.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.pwp3_1b import run_pwp3_1b as RB  # noqa: E402

P31, A, R, F, MD, W = RB.P31, RB.A, RB.R, RB.F, RB.MD, RB.W


def main():
    import torch
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    dev = A.device()
    bank, idx = P31.real_bank(dev)
    ser = P31.real_series()
    d2 = [p for p, ds, _ in ser if ds == "D2"]
    val = [p for p, ds, u in ser if ds == "D2" and u == "Adjuntas"]
    ak = RB.nets_of("AK", dev)
    nos, _ = P31.train_real(bank, idx, [p for p in d2 if p not in val], val, d2, ak, "allD2")
    s_tr, t_tr = P31.pool_of(bank, idx, [p for p in d2 if p not in val], cap=20_000)
    x_tr, _ = bank.x(s_tr, t_tr)
    names = A.FEATS
    rows, sse = [], {"NoSim": 0.0, "B0": 0.0}
    ncell = 0
    pids = [(p, u) for p, d, u in ser if d == "D3"]
    for pid, unit in pids:
        clip = lambda yy, tt: np.clip(yy, *A.LIM)  # noqa: E731
        s = R.tgt(R.base(pid), clip)
        others = [R.tgt(R.base(p), clip) for p, _ in pids if p != pid]
        b_mean = float(np.mean(np.concatenate([o.target[F.hour_mask(o) & ~np.isnan(o.target)] for o in others])))
        t, y = pd.DatetimeIndex(s.t), s.target
        day0 = W.day0_of(t, y, s.vwc)
        cells0 = F.eval_mask(s, np.ones(len(s), bool)) & np.asarray(t >= day0 + P31.EVAL_START) & ~np.isnan(F.series_S(s))
        cells = cells0 & ~RB.AR.revisit_mask(t, day0, 3, 60)
        need = np.flatnonzero(cells | W.w_fix(day0, 14).mask(t))
        sid = idx[pid]
        per_seed = []
        for net in nos:
            p = np.full(len(t), np.nan)
            p[need] = A.predict([net], bank, sid, need)
            per_seed.append(p)
        raw = np.mean(per_seed, axis=0)
        win = W.w_fix(day0, 7).mask(t)
        u_n = np.clip(A.calib_K(raw, y, win)[0], *A.LIM)[cells]
        u_b = np.clip(A.calib_K(np.full(len(t), b_mean), y, win, 0.0)[0], *A.LIM)[cells]
        sse["NoSim"] += float(np.sum((u_n - y[cells]) ** 2)); sse["B0"] += float(np.sum((u_b - y[cells]) ** 2))
        ncell += int(cells.sum())
        tt = torch.as_tensor(need[:: max(1, len(need) // 5000)], device=dev)
        x, _ = bank.x(torch.full_like(tt, sid), tt)
        z = ((x[:, -1, :len(names)] - nos[0].mu) / nos[0].sd).abs().cpu().numpy()
        rows.append({"sid": pid, "unit": unit, "n_cells": int(cells.sum()),
                     "nosim_raw_sd_kPa": float(np.nanstd(raw[cells])), "nosim_raw_range_kPa": float(np.nanmax(raw[cells]) - np.nanmin(raw[cells])),
                     "nosim_raw_mean_kPa": float(np.nanmean(raw[cells])), "target_sd_kPa": float(np.nanstd(y[cells])),
                     "vwc_mean": float(np.nanmean(s.vwc)), "vwc_sd": float(np.nanstd(s.vwc)),
                     **{f"max_abs_z_{n}": float(z[:, i].max()) for i, n in enumerate(names)},
                     "rmse_nosim_k7": float(np.sqrt(np.mean((u_n - y[cells]) ** 2))), "rmse_b0_k7": float(np.sqrt(np.mean((u_b - y[cells]) ** 2)))})
        R._SER.clear(); R._GRID.clear()
    ztr = ((x_tr[:, -1, :len(names)] - nos[0].mu) / nos[0].sd).abs().cpu().numpy()
    rows.append({"sid": "D2 training sample (20 000 windows)", "vwc_mean": float(x_tr[:, -1, 0].mean()), "vwc_sd": float(x_tr[:, -1, 0].std()),
                 **{f"max_abs_z_{n}": float(np.percentile(ztr[:, i], 99)) for i, n in enumerate(names)}})
    df = pd.DataFrame(rows)
    df.to_csv(RB.OUT / "pwp3_1b_nosim_d3_check.csv", index=False, lineterminator="\n")
    met = pd.read_csv(RB.OUT / "pwp3_1b_dev_metrics.csv")
    ref = met[(met.dataset == "D3") & (met.model.isin(["NoSim", "B0"])) & (met.k.astype(str).isin(["7", "7.0"]))].set_index("model").RMSE
    print("pooled D3 k=7: NoSim", np.sqrt(sse["NoSim"] / ncell), "B0", np.sqrt(sse["B0"] / ncell), "| metrics file:", ref.to_dict())
    pd.set_option("display.width", 250)
    print(df.round(4).to_string(index=False))
    print("NoSim normalisation: mu", nos[0].mu.cpu().numpy().round(4).tolist(), "sd", nos[0].sd.cpu().numpy().round(4).tolist())


if __name__ == "__main__":
    main()
