"""pwp3_1: diagnosis of the failed G-sim gate (deviation D11). Code checks only, SIMULATED_SENSOR, not evidence.

Uses the trained A-K / A-Z nets in results/pwp3_1/work and the G-sim protocol of run_pwp3_1.sim_eval (hold-out
columns, K from the first 14 days, cells = hours >= day 90 every 24 h). Writes results/pwp3_1/pwp3_1_gsim_diagnosis.csv.
    .venv/Scripts/python.exe experiments/pwp/pwp3_1/diag_gsim.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_sim_corpus as B  # noqa: E402
import models_sim2real as A  # noqa: E402
import run_pwp3_1 as R  # noqa: E402

BANDS = [-101, -50, -20, -9, -2, 0.1]


def errors(c, nets, dev, sc, shift=0):
    """(series x eval cell) error after K calibration, the target, and each series' stat row."""
    bank = R.sim_bank(c, dev, sc)
    ns, n = bank.stat.shape[0], B.N_OUT
    win, ev = np.arange(0, R.K_GSIM * 24), np.arange(90 * 24, n, R.GSIM_EVAL_EVERY_H)
    t1 = np.r_[win, ev]
    ty = np.clip(t1 + shift, 0, n - 1)  # shift the target in time to test alignment
    ys = bank.y.view(ns, n)[:, torch.as_tensor(ty, device=dev)].cpu().numpy()
    P = A.predict(nets, bank, np.repeat(np.arange(ns), len(t1)), np.tile(t1, ns)).reshape(ns, len(t1))
    w = np.r_[np.ones(len(win), bool), np.zeros(len(ev), bool)]
    E = np.full((ns, len(ev)), np.nan)
    for s in range(ns):
        u, _ = A.calib_K(P[s], ys[s], w)
        E[s] = np.clip(u, *A.LIM)[~w] - ys[s, ~w]
    st = bank.stat.cpu().numpy()
    del bank
    torch.cuda.empty_cache()
    return E, ys[:, ~w], st


def rmse(E, m=None):
    e = E if m is None else np.where(m, E, np.nan)
    return float(np.sqrt(np.nanmean(e ** 2))), int(np.isfinite(e).sum())


def main():
    dev = torch.device("cuda")
    ak = [A.load_net(R.WORK / f"AK_s{s}.pt", dev) for s in A.SEEDS]
    az = [A.load_net(R.WORK / f"AZ_s{s}.pt", dev) for s in A.SEEDS]
    cols = R.sim_tables()
    c = cols[cols.split == "holdout"].reset_index(drop=True)
    cls = np.repeat(c.top_cls.to_numpy(), 6)
    rows = []
    add = lambda check, group, r: rows.append({"check": check, "group": group, "RMSE_kPa": r[0], "n_cells": r[1]})  # noqa: E731
    Ec, Yc, st = errors(c, ak, dev, "clean")
    Ef, Yf, _ = errors(c, ak, dev, "full")
    add("A-K clean (G-sim check 1)", "all", rmse(Ec))
    add("A-K full (G-sim check 2)", "all", rmse(Ef))
    for sh in (-1, 1):
        add("A-K clean, target shifted in time", f"{sh:+d} h", rmse(errors(c, ak, dev, "clean", sh)[0]))
    same = np.isfinite(Ec) & np.isfinite(Ef)
    add("A-K clean, cells valid in both scenarios", "same cells", rmse(Ec, same))
    add("A-K full, cells valid in both scenarios", "same cells", rmse(Ef, same))
    for name, (E, Y) in (("A-K clean", (Ec, Yc)), ("A-K full", (Ef, Yf))):
        for lo, hi in zip(BANDS[:-1], BANDS[1:]):
            add(f"{name}, by target band (kPa)", f"({lo}, {hi}]", rmse(E, (Y > lo) & (Y <= hi)))
        for m in (0, 1):
            add(f"{name}, by sensor", "MPS" if m else "tensiometer", rmse(E, np.broadcast_to((st[:, 1] == m)[:, None], E.shape)))
        for k in sorted(set(cls)):
            add(f"{name}, by top soil class", k, rmse(E, np.broadcast_to((cls == k)[:, None], E.shape)))
    add("A-Z clean (same pipeline, true soil vector)", "all", rmse(errors(c, az, dev, "clean")[0]))
    add("A-Z full (same pipeline, true soil vector)", "all", rmse(errors(c, az, dev, "full")[0]))
    df = pd.DataFrame(rows).assign(provenance="SIMULATED_SENSOR", note="code check, not evidence")
    df.to_csv(R.OUT / "pwp3_1_gsim_diagnosis.csv", index=False, lineterminator="\n")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
