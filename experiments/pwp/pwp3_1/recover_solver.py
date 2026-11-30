"""pwp3_1: recover the solver (S1/S2) of OK columns whose checkpoint was rebuilt from a parquet (solver 'recovered').

The first corpus run (2026-11-18) wrote no per-column record before it was stopped (deviation D10). An OK column used
S1 or, if S1 failed, S2, with the hysteresis setting stored in its parquet (`hyst`). So one S1 run with that setting
decides it: S1 converges -> 'S1' (and its output must equal the parquet's theta_true / psi_true_kPa); otherwise 'S2'.
Updates sim/_runs/col_XXXX.json in place and writes results/pwp3_1/pwp3_1_solver_recovery.csv. Resumable: columns
already updated are skipped. Run from the repo root, after the corpus build has finished (not in parallel with it):
    .venv/Scripts/python.exe experiments/pwp/pwp3_1/recover_solver.py --workers 8
"""
import argparse
import json
import pickle
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_sim_corpus as B  # noqa: E402

SIM = Path("results/pwp3_1/sim")
WS = Path("results/pwp3_1/hydrus_ws/solver_check")
OUT = Path("results/pwp3_1/pwp3_1_solver_recovery.csv")


def check_column(sp, hy):
    rain, pet, _ = B.forcing(sp, B._W["sources"], B._W["gpm"])
    ws = str(WS / f"col_{sp['col']:04d}")
    out = B.attempt(ws, sp, rain, pet, hy, B.SOLVERS[0])
    row = {"col": sp["col"], "hyst": hy, "s1_converged": out is not None, "solver": "S1" if out is not None else "S2",
           "max_abs_diff_theta": np.nan, "max_abs_diff_psi_kPa": np.nan, "equal_to_parquet": None}
    if out is not None:
        h, th = out
        df = pd.read_parquet(SIM / f"col_{sp['col']:04d}.parquet", columns=["theta_true", "psi_true_kPa"])
        th_p = df.theta_true.to_numpy().reshape(len(B.DEPTHS), -1).T  # parquet: sensor blocks of N_OUT hours
        ps_p = df.psi_true_kPa.to_numpy().reshape(len(B.DEPTHS), -1).T
        th_r, ps_r = th.astype(np.float32), (h * B.KPA_PER_CM).astype(np.float32)
        row.update(max_abs_diff_theta=float(np.nanmax(np.abs(th_r - th_p))),
                   max_abs_diff_psi_kPa=float(np.nanmax(np.abs(ps_r - ps_p))),
                   equal_to_parquet=bool(np.array_equal(th_r, th_p, equal_nan=True) and np.array_equal(ps_r, ps_p, equal_nan=True)))
        shutil.rmtree(ws, ignore_errors=True)  # failed runs keep their folder for diagnosis
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    n = 1200
    sources, gpm = B.rain_sources()
    n_starts = {k: len(B.window_starts(v)) for k, v in sources.items()}
    sources = {k: v for k, v in sources.items() if n_starts[k] > 0}
    n_starts["GPM|YenBai_001"] = len(B.gpm_starts(gpm))
    specs = [B.spec(c, n, sorted(sources), n_starts) for c in range(n)]
    WS.mkdir(parents=True, exist_ok=True)
    with open(WS / "_sources.pkl", "wb") as f:
        pickle.dump({"sources": sources, "gpm": gpm}, f)
    rows = pd.read_csv(OUT).to_dict("records") if OUT.exists() else []
    seen = {r["col"] for r in rows}
    todo = []
    for f in sorted((SIM / "_runs").glob("col_*.json")):
        info = json.loads(f.read_text(encoding="utf-8"))
        if info["status"] == "OK" and info["solver"] == "recovered" and info["col"] not in seen:
            todo.append((specs[info["col"]], bool(info["hyst_used"])))
    print(f"{len(todo)} columns to check", flush=True)
    with ProcessPoolExecutor(a.workers, initializer=B._init, initargs=(str(WS),)) as ex:
        futs = [ex.submit(check_column, sp, hy) for sp, hy in todo]
        for i, fu in enumerate(as_completed(futs), 1):
            rows.append(fu.result())
            pd.DataFrame(rows).sort_values("col").to_csv(OUT, index=False, lineterminator="\n")  # checkpoint
            if i % 24 == 0 or i == len(todo):
                print(f"{i}/{len(todo)}", flush=True)
    res = pd.DataFrame(rows).sort_values("col")
    for r in res.itertuples():
        p = SIM / "_runs" / f"col_{r.col:04d}.json"
        info = json.loads(p.read_text(encoding="utf-8"))
        if info["solver"] == "recovered":
            info.update(solver=r.solver, solver_source="recover_solver.py: S1 rerun (D10)")
            B.save_checkpoint(SIM, info)
    (WS / "_sources.pkl").unlink()
    s1 = res[res.s1_converged]
    print(json.dumps({"checked": len(res), "solver_counts": res.solver.value_counts().to_dict(),
                      "s1_equal_to_parquet": int(s1.equal_to_parquet.sum()), "s1_not_equal": int((~s1.equal_to_parquet.astype(bool)).sum()),
                      "max_abs_diff_psi_kPa": float(s1.max_abs_diff_psi_kPa.max()) if len(s1) else None}))


if __name__ == "__main__":
    main()
