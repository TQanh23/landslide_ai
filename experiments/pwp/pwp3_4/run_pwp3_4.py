"""pwp3_4: descriptive replication of periodic calibration on BALT1 2010-2016 (experiments/pwp/pwp3_4/pwp3_4_plan.md).
Not an H4 test (1 unit, pwp3_3). THIRD_PARTY_SENSOR; research prototype, no forecast or warning claim.

Run from the repo root, in two steps (the check step computes no RMSE):
    .venv/Scripts/python.exe experiments/pwp/pwp3_4/run_pwp3_4.py check
    .venv/Scripts/python.exe experiments/pwp/pwp3_4/run_pwp3_4.py run 2>&1 | tee results/pwp3_4/pwp3_4_run.log
Reuses pwp3_2 score / b1_on_d2 / days_ok unchanged.
"""
import hashlib
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.pwp3_2 import run_pwp3_2 as P32  # noqa: E402

A, R, F, W, AR = P32.A, P32.R, P32.F, P32.W, P32.AR
RAW = Path("data/raw/pwp3/BALT1/BALT1-nov2010-sep2016-soil-moisture-and-suction.csv")
RAW_SHA = "4c5a23bc0c716c1d7e302e203aac53f8a64ba1e69f65ae28937af8f31aa5cf6e"
PLAN = Path("experiments/pwp/pwp3_4/pwp3_4_plan.md")
PLAN_COMMIT = "1c18f70 + A1 d6de7d8"
OUT = Path("results/pwp3_4")
MPS_RANGE, VWC_RANGE, WET_END = (-500.0, -9.0), (0.0, 0.7), -9.0
G0_DAYS, G0_RANGE_DAYS, MIN_SERIES, M_KPA = 120, 30, 6, 2.0
MAIN, RIVAL = f"B1-R {AR.MAIN}", "B1 W-fix(14)"


def load():
    if hashlib.sha256(RAW.read_bytes()).hexdigest() != RAW_SHA:
        raise SystemExit("raw file SHA256 changed")
    df = pd.read_csv(RAW, skiprows=2)
    ts = df.pop(df.columns[0])
    t = (pd.to_datetime(ts, format="%m/%d/%Y %H:%M") + pd.Timedelta(hours=8)).dt.tz_localize("UTC").dt.round("15min")  # PST = UTC-8
    df.index = pd.DatetimeIndex(t)
    dup = int(df.index.duplicated().sum())
    df = df[~df.index.duplicated()]
    df.columns = [re.match(r"^([SM]\d+) ", c).group(1) for c in df.columns]
    assert sorted(df.columns) == sorted([f"S{i}" for i in range(1, 13)] + [f"M{i}" for i in range(1, 13)]), df.columns
    return df.reindex(pd.date_range(df.index.min(), df.index.max(), freq="15min")), dup


def sign_check(df):
    """Plan A1: STOP if more than half of the valid raw values of an S column are > 0 (values used as recorded)."""
    out = {c: float((df[c].dropna() < 0).mean()) for c in [f"S{i}" for i in range(1, 13)]}
    bad = {c: float((df[c].dropna() > 0).mean()) for c in out if (df[c].dropna() > 0).mean() > 0.5}
    return out, bad


def pairs(df):
    rows, ser, yraw = [], {}, {}
    depth = {1: 20.0, 2: 40.0, 3: 60.0, 0: 80.0}
    for i in range(1, 13):
        y = df[f"S{i}"].to_numpy(float)  # already negative pressure, kPa (plan A1)
        y_qc = np.where((y >= MPS_RANGE[0]) & (y <= MPS_RANGE[1]), y, np.nan)
        x_raw = df[f"M{i}"].to_numpy(float)
        x = np.where((x_raw >= VWC_RANGE[0]) & (x_raw <= VWC_RANGE[1]), x_raw, np.nan)
        both = ~np.isnan(x) & ~np.isnan(y_qc)
        co = P32.days_ok(both, df.index)
        inr = P32.days_ok(~np.isnan(y_qc) & (y_qc >= -100) & (y_qc <= WET_END), df.index)
        pid = f"BALT1|array{math.ceil(i / 4)}|S{i}|M{i}"
        r = {"pair_id": pid, "target_col": f"S{i}", "vwc_col": f"M{i}", "array_assumed": math.ceil(i / 4), "depth_cm": depth[i % 4],
             "dz_cm": 0.0, "n_target_raw_valid": int((~np.isnan(y)).sum()), "n_target_outside_mps_range": int((~np.isnan(y) & np.isnan(y_qc)).sum()),
             "n_target_wet_censored": int((~np.isnan(y) & (y > WET_END)).sum()),
             "n_vwc_outside_range": int((~np.isnan(x_raw) & np.isnan(x)).sum()),
             "co_present_days": int(co.sum()), "target_in_range_days": int(inr.sum())}
        r["g0_pass"] = bool(r["co_present_days"] >= G0_DAYS and r["target_in_range_days"] >= G0_RANGE_DAYS)
        rows.append(r)
        # D-a: rain 0 mm only to drop the rain condition of the A2 mask; B1 does not use rain
        ser[pid] = F.Series(pid, "BALT1", r["depth_cm"], P32.STEP_H, df.index, x, np.zeros(len(df)), np.clip(y_qc, *A.LIM))
        yraw[pid] = y_qc
    return pd.DataFrame(rows), ser, yraw


def extras(s, y_qc, b1, row):
    """Per series: share of cells clipped at -100, valid hours in the 14-day window, month of day 0, empty windows."""
    t, y = s.t, s.target
    day0 = W.day0_of(t, y, s.vwc)
    cells0 = F.eval_mask(s, np.ones(len(s), bool)) & np.asarray(t >= day0 + P32.P31.EVAL_START) & ~np.isnan(F.series_S(s))
    cells = cells0 & ~AR.revisit_mask(t, day0, *AR.PROTOCOLS[AR.MAIN][1:])
    pred = b1.predict(s)
    w14 = W.w_fix(day0, 14).mask(t) & ~np.isnan(y) & ~np.isnan(pred)
    out = {"day0_month": day0.strftime("%Y-%m"), "w14_valid_hours": float(w14.sum() / 4),
           "share_cells_clipped_at_-100": float(np.mean(y_qc[cells] < A.LIM[0]))}
    for name, (k, r_, T) in AR.PROTOCOLS.items():
        out[f"windows_empty {name}"] = len(AR.revisit_starts(day0, t[-1], T)) - row[f"windows_used {name}"]
    return out


def main(stage):
    OUT.mkdir(parents=True, exist_ok=True)
    df, dup = load()
    frac_neg, bad = sign_check(df)
    R.log("duplicate timestamps dropped", dup, "| span", df.index[0], df.index[-1], "| share < 0 per S column", frac_neg)
    if bad:
        raise SystemExit(f"STOP (plan A1): S columns mostly > 0: {bad}")
    pt, ser, yraw = pairs(df)
    pt.to_csv(OUT / "pwp3_4_pairs_g0.csv", index=False, lineterminator="\n")
    R.log("pairs", pt.drop(columns=["dz_cm"]).to_dict("records"))
    if stage == "check":
        return
    g0 = pt[pt.g0_pass].pair_id.tolist()
    b1, b_mean = P32.b1_on_d2()
    rows, errs = [], {}
    meta = pt.set_index("pair_id")
    for pid in g0:
        r, e = P32.score(ser[pid], b1, b_mean)
        r = {**r, "array_assumed": int(meta.array_assumed[pid]), "depth_cm": float(meta.depth_cm[pid])}
        if e is not None:
            errs[pid] = e
            r.update(extras(ser[pid], yraw[pid], b1, r))
        rows.append(r)
    sr = pd.DataFrame(rows)
    if f"RMSE {MAIN}" in sr:
        sr["delta_i_kPa"] = sr[f"RMSE {MAIN}"] - sr[f"RMSE {RIVAL}"]
    sr.to_csv(OUT / "pwp3_4_series.csv", index=False, lineterminator="\n")
    used = list(errs)
    keys = list(next(iter(errs.values()))) if errs else []
    pooled = {k: float(np.sqrt(np.mean(np.concatenate([errs[p][k] for p in used]) ** 2))) for k in keys}
    pd.DataFrame([{"method": k, "RMSE_pooled_kPa": v, "n_series": len(used), "n_cells": int(sum(len(errs[p][k]) for p in used)),
                   "role": "oracle (reference only, D10.1 clipping note)" if "oracle" in k else "main" if k in (MAIN, RIVAL) else "report only",
                   "provenance": "THIRD_PARTY_SENSOR"} for k, v in pooled.items()]).to_csv(OUT / "pwp3_4_metrics.csv", index=False, lineterminator="\n")
    n = len(used)
    n_neg = int((sr.set_index("pair_id").delta_i_kPa[used] < 0).sum()) if n else 0
    d = pooled[MAIN] - pooled[RIVAL] if n else None
    need = math.ceil(2 * n / 3)
    concl = "INSUFFICIENT" if n < MIN_SERIES else "REPLICATED_DIRECTION" if (n_neg >= need and d <= -M_KPA) else "NOT_REPLICATED"
    gate = {"milestone": "pwp3_4", "question": "direction of B1-R(7,3,60) vs B1 W-fix(14) on a third slope (not an H4 test)",
            "plan": PLAN.as_posix(), "plan_commit": PLAN_COMMIT, "plan_sha256_lf": hashlib.sha256(PLAN.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
            "raw_sha256": {RAW.name: RAW_SHA}, "duplicate_timestamps_dropped": dup, "sign_check_share_below_0": frac_neg,
            "n_candidate_pairs": len(pt), "n_g0_pass": len(g0), "n_series_used": n,
            "excluded": sr[sr.excluded].reindex(columns=["pair_id", "reason"]).to_dict("records") if len(sr) else [],
            "n_minus": n_neg, "n_minus_needed": need, "rmse_B1_R_main": pooled.get(MAIN), "rmse_B1_wfix14": pooled.get(RIVAL),
            "delta_pooled_kPa": d, "delta_by_series_kPa": dict(zip(sr.pair_id, sr.delta_i_kPa)) if "delta_i_kPa" in sr else {},
            "ci95": None, "ci_note": "no CI or p-value: 1 unit, 12 dependent series (plan 1)",
            "rule": "REPLICATED_DIRECTION: n >= 6, n_minus >= ceil(2n/3) and pooled delta <= -2 kPa; NOT_REPLICATED otherwise; "
                    "INSUFFICIENT if n < 6 (plan 1)", "conclusion": concl, "provenance": "THIRD_PARTY_SENSOR"}
    R.write_json(gate, OUT / "pwp3_4_gate_result.json")
    R.log("gate", {k: gate[k] for k in ("n_g0_pass", "n_series_used", "n_minus", "n_minus_needed", "delta_pooled_kPa", "conclusion")})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "check")
