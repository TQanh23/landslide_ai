"""pwp3_1b D10: re-score NoSim on D3/D4 with the inputs that are constant on its training set dropped.

1. Check: on each of the 17 D2 folds no NoSim input is constant on the training set (else stop: Table 1 would change).
2. Retrain NoSim on all of D2 (run_pwp3_1b.train_nosim_keep: same pools and seeds; sensor_mps is dropped).
3. Re-score D3/D4 with that NoSim only and replace the NoSim keys (W-fix(k), oracle and the periodic protocols, which
   are named NoSim-R in the metrics) in results/pwp3_1b/work/d34.pkl; every other key is kept from the pickle. The
   re-scored B0/B1 keys must equal the old ones (check of the re-scoring path).
4. Check: the NoSim output has sd > 0 on every D3/D4 series. Writes results/pwp3_1b/d10/.
Then run run_pwp3_1b.py again (every step is cached) to rebuild the tables. Run from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp3_1b/fix_d10_nosim.py
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.pwp3_1b import run_pwp3_1b as RB  # noqa: E402

P31, A, R, F, MD, W, SP = RB.P31, RB.A, RB.R, RB.F, RB.MD, RB.W, RB.SP
D10 = RB.OUT / "d10"


def main():
    import torch
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    D10.mkdir(parents=True, exist_ok=True)
    dev = A.device()
    bank, idx = P31.real_bank(dev)
    ser = P31.real_series()
    # 1. the 17 D2 folds (training set of NoSim as run_d2)
    folds = P31.d2_folds()
    stations = sorted(folds)
    by_station = {}
    for pid, ds, unit in ser:
        by_station.setdefault(unit if ds == "D2" else ds, []).append(pid)
    chk = []
    for fold in folds:
        val = SP.next_alpha(fold, stations)
        train = [p for st in stations if st not in (fold, val) for p in by_station[st]] + by_station["D3"] + by_station["D4"]
        s, t = P31.pool_of(bank, idx, train)
        chk.append({"fold": fold, "dropped": [A.FEATS[i] for i in RB.constant_inputs(bank, s, t, len(A.FEATS))]})
    d2 = [p for p, ds, _ in ser if ds == "D2"]
    val = [p for p, ds, u in ser if ds == "D2" and u == "Adjuntas"]
    tr = [p for p in d2 if p not in val]
    s, t = P31.pool_of(bank, idx, tr)
    chk.append({"fold": "allD2 (NoSim for D3/D4)", "dropped": [A.FEATS[i] for i in RB.constant_inputs(bank, s, t, len(A.FEATS))]})
    pd.DataFrame([{**c, "dropped": ";".join(c["dropped"])} for c in chk]).to_csv(D10 / "pwp3_1b_d10_fold_check.csv", index=False, lineterminator="\n")
    bad = [c for c in chk[:-1] if c["dropped"]]
    RB.log("D10 fold check", chk)
    if bad:
        raise SystemExit(f"D2 folds would drop inputs, Table 1 would change: {bad}")
    # 2. NoSim on all of D2, constant inputs dropped
    nos, dropped = RB.train_nosim_keep(bank, idx, tr, val, "allD2")
    # 3. re-score D3/D4
    old_accs, old_rows = pickle.loads((RB.WORK / "d34.pkl").read_bytes())
    zinfo = (None, None, None)  # A-Z not scored (no candidate passed G-sim)
    new_accs, sdrows, it = [], [], iter(old_accs)
    for ds in ("D3", "D4"):
        pids = [(p, u) for p, d, u in ser if d == ds]
        for pid, unit in pids:
            clip = lambda yy, tt: np.clip(yy, *A.LIM)  # noqa: E731
            s_ = R.tgt(R.base(pid), clip)
            others = [R.tgt(R.base(p), clip) for p, _ in pids if p != pid]
            b1 = MD.B1().fit(others)
            b_mean = float(np.mean(np.concatenate([o.target[F.hour_mask(o) & ~np.isnan(o.target)] for o in others])))
            tt, y = pd.DatetimeIndex(s_.t), s_.target
            day0 = W.day0_of(tt, y, s_.vwc)
            cells0 = F.eval_mask(s_, np.ones(len(s_), bool)) & np.asarray(tt >= day0 + P31.EVAL_START) & ~np.isnan(F.series_S(s_))
            ncell = int((cells0 & ~RB.AR.revisit_mask(tt, day0, *RB.AR.PROTOCOLS[RB.AR.MAIN][1:])).sum())
            if ncell < P31.MIN_DAYS * 24 * SP.bins_per_hour(s_.step_h):
                continue
            a, _ = RB.score(ds, unit, pid, idx[pid], bank, tt, y, cells0, day0,
                            {"B0": np.full(len(s_), b_mean), "B1": b1.predict(s_)}, b_mean, {"NoSim": nos}, zinfo)
            old = next(it)
            assert old.unit == unit and old.n == a.n, (pid, "series order")
            for key, v in a.sse.items():
                if key[0] in ("B0", "B1", "B1-R"):
                    assert np.isclose(v, old.sse[key], rtol=1e-12, atol=0), (pid, key, v, old.sse[key])
            new = P31.Acc()
            new.n, new.unit = old.n, old.unit
            new.sse = {k: (a.sse[k] if k[0] in ("NoSim", "NoSim-R") else v) for k, v in old.sse.items()}
            new_accs.append(new)
            cells = cells0 & ~RB.AR.revisit_mask(tt, day0, *RB.AR.PROTOCOLS[RB.AR.MAIN][1:])
            p = A.predict(nos, bank, idx[pid], np.flatnonzero(cells))
            sdrows.append({"dataset": ds, "sid": pid, "nosim_raw_sd_kPa": float(np.std(p)), "nosim_raw_range_kPa": float(np.ptp(p)),
                           "nosim_raw_mean_kPa": float(np.mean(p))})
            R._SER.clear(); R._GRID.clear()
    assert next(it, None) is None
    sd = pd.DataFrame(sdrows)
    sd.to_csv(D10 / "pwp3_1b_d10_nosim_sd.csv", index=False, lineterminator="\n")
    # 4. sd > 0 on every series
    assert (sd.nosim_raw_sd_kPa > 0).all(), sd
    RB.write_bytes(RB.WORK / "d34.pkl", pickle.dumps((new_accs, old_rows)))
    RB.log("D10 done: dropped", dropped, "; NoSim sd per series", sd.nosim_raw_sd_kPa.round(3).tolist())


if __name__ == "__main__":
    main()
