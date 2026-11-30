"""pwp3_1b D10.1: why NoSim on D4 beats its oracle at k = 2 (report-only table). THIRD_PARTY_SENSOR, exploratory.

Retrains NoSim on all of D2 exactly as fix_d10_nosim.py (train_nosim_keep, same seeds), then for every D3/D4 series
and for NoSim and B1: the evaluation cells, the k-day window of k = 2, 7, 14 (start, end, hours with a target), the
offset, and the RMSE before and after clipping to [-100, 0], for each k and for the oracle (offset fitted on the
evaluation cells of that series, as score()). Writes results/pwp3_1b/d10/pwp3_1b_d10_1_oracle_check.csv.
    .venv/Scripts/python.exe experiments/pwp/pwp3_1b/diag_d4_oracle.py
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
    nos, _ = RB.train_nosim_keep(bank, idx, [p for p in d2 if p not in val], val, "allD2")
    rows = []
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
            cells = cells0 & ~RB.AR.revisit_mask(t, day0, 3, 60)
            need = np.flatnonzero(cells | W.w_fix(day0, 14).mask(t))
            raw_n = np.full(len(t), np.nan)
            raw_n[need] = A.predict(nos, bank, idx[pid], need)
            yc = y[cells]
            for m, raw, be in (("NoSim", raw_n, 0.0), ("B1", b1.predict(s), b_mean)):
                for k in (2, 7, 14, "oracle"):
                    win = cells if k == "oracle" else W.w_fix(day0, k).mask(t)
                    u, b = A.calib_K(raw, y, win, be)
                    used = win & ~np.isnan(y) & ~np.isnan(raw)
                    uc, uu = np.clip(u, *A.LIM)[cells], u[cells]
                    rows.append({"dataset": ds, "sid": pid, "model": m, "k": k, "n_cells": int(cells.sum()),
                                 "cells_sha": hash(cells.tobytes()) & 0xFFFFFFFF,
                                 "win_start": t[used][0] if used.any() else None, "win_end": t[used][-1] if used.any() else None,
                                 "win_hours_with_target": float(used.sum() / RB.SP.bins_per_hour(s.step_h)), "offset_kPa": b,
                                 "rmse_clipped": float(np.sqrt(np.mean((uc - yc) ** 2))),
                                 "rmse_unclipped": float(np.sqrt(np.mean((uu - yc) ** 2))),
                                 "share_pred_above_0": float(np.mean(uu > 0)),
                                 "target_mean": float(yc.mean()), "target_sd": float(yc.std()), "target_share_eq_0": float(np.mean(yc == 0)),
                                 "raw_sd": float(np.nanstd(raw[cells]))})
            R._SER.clear(); R._GRID.clear()
    df = pd.DataFrame(rows)
    df.to_csv(RB.OUT / "d10" / "pwp3_1b_d10_1_oracle_check.csv", index=False, lineterminator="\n")
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(df.drop(columns=["win_start", "win_end"]).round(3).to_string(index=False))
    print(df[df.k != "oracle"][["dataset", "sid", "model", "k", "win_start", "win_end", "win_hours_with_target"]].to_string(index=False))


if __name__ == "__main__":
    main()
