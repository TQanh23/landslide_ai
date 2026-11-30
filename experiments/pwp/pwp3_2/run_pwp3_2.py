"""pwp3_2: one-look validation of the periodic calibration branch (H4) on USGS Mukilteo 2015-2016
(experiments/pwp/pwp3_2/pwp3_2_plan.md, sections C and D; deviations results/pwp3_2/pwp3_2_deviations.md D0-D4).

THIRD_PARTY_SENSOR. Run exactly once, from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp3_2/run_pwp3_2.py 2>&1 | tee results/pwp3_2/pwp3_2_run.log
H4: delta = RMSE(B1-R(7,3,60)) - RMSE(B1 W-fix(14)) <= -2 kPa and upper CI bound < 0. Research prototype; no
forecast or landslide-warning claim.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.pwp3_1 import run_pwp3_1 as P31  # noqa: E402
from experiments.pwp.pwp3_1b import ar as AR  # noqa: E402

A, R, F, MD, W, M = P31.A, P31.R, P31.F, P31.MD, P31.W, P31.M
RAW = Path("data/raw/pwp3/Mukilteo/20150711_20160809.csv")
RAW_SHA = "41a0bad23662ffc9fd151ec1bf55a13f9a03491ddaa7edd8a2886f3589be9a0f"
PLAN = Path("experiments/pwp/pwp3_2/pwp3_2_plan.md")
OUT = Path("results/pwp3_2")
STEP_H, SPD = 0.25, 96
G0_DZ, G0_DAYS, G0_RANGE_DAYS, DAY_FRAC, WY_DAYS = 30.0, 120, 30, 0.8, 90
MIN_SERIES, MIN_UNITS, MIN_WY, M_KPA = 6, 3, 4, 2.0
TENS_RANGE, VWC_RANGE = (-85.0, 100.0), (0.0, 0.7)  # UMS T8 (OFR 2017-1095); PA-0 VWC rule
KS = AR.KS
DATENUM_1970 = 719529  # MATLAB datenum of 1970-01-01


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load():
    if sha(RAW) != RAW_SHA:
        raise SystemExit("raw file SHA256 changed")
    df = pd.read_csv(RAW)
    t = pd.to_datetime((df.pop("timestamp_utc") - DATENUM_1970) * 86400.0, unit="s", utc=True).dt.round("15min")
    df.index = t
    dup = int(df.index.duplicated().sum())
    df = df[~df.index.duplicated()]
    grid = pd.date_range(df.index.min(), df.index.max(), freq="15min")
    return df.reindex(grid), dup


def parse(col):
    """(kind, cluster, sub, depth_cm) from vwc_LS3b_115cm / swp_VH2_122cm_kPa."""
    m = re.fullmatch(r"(vwc|swp|pwp)_(LS|VH)(\d)([ab]?)_(\d+)cm(_kPa)?", col)
    return (m.group(1), m.group(2) + m.group(3), m.group(4), float(m.group(5))) if m else None


def days_ok(mask, index):
    s = pd.Series(np.asarray(mask, float), index=index)
    return s.groupby(index.floor("D")).sum() >= DAY_FRAC * SPD


def pairs(df):
    """D1: every VWC of the same cluster within 30 cm of a tensiometer; QC D3; G0 as pwp2_2a."""
    cols = {c: parse(c) for c in df.columns}
    vwc = [c for c, p in cols.items() if p and p[0] == "vwc"]
    swp = [c for c, p in cols.items() if p and p[0] == "swp"]
    rows, ser = [], {}
    for s in swp:
        _, cl, _, zs = cols[s]
        site = cl[:2]
        y_raw = df[s].to_numpy(float)
        y_qc = np.where((y_raw >= TENS_RANGE[0]) & (y_raw <= TENS_RANGE[1]), y_raw, np.nan)
        rain = df[f"precip_{site}_mm"].to_numpy(float)
        for v in vwc:
            _, clv, _, zv = cols[v]
            if clv != cl or abs(zv - zs) > G0_DZ:
                continue
            x = df[v].to_numpy(float)
            x = np.where((x >= VWC_RANGE[0]) & (x <= VWC_RANGE[1]), x, np.nan)
            both = ~np.isnan(x) & ~np.isnan(y_qc)
            co, inr = days_ok(both, df.index), days_ok(~np.isnan(y_qc) & (y_qc >= -100) & (y_qc <= 0), df.index)
            pid = f"Mukilteo|{site}|{cl}|{v}|{s}"
            r = {"pair_id": pid, "site_unit": site, "cluster": cl, "vwc_col": v, "target_col": s, "z_vwc_cm": zv, "z_target_cm": zs,
                 "dz_cm": abs(zv - zs), "rain_col": f"precip_{site}_mm", "rain_bins_valid": int((~np.isnan(rain)).sum()),
                 "n_tens_raw_valid": int((~np.isnan(y_raw)).sum()), "n_tens_outside_range": int((~np.isnan(y_raw) & np.isnan(y_qc)).sum()),
                 "n_vwc_outside_range": int((~np.isnan(df[v].to_numpy(float)) & np.isnan(x)).sum()),
                 "co_present_days": int(co.sum()), "target_in_range_days": int(inr.sum())}
            r["g0_pass"] = bool(r["rain_bins_valid"] > 0 and r["co_present_days"] >= G0_DAYS and r["target_in_range_days"] >= G0_RANGE_DAYS)
            rows.append(r)
            ser[pid] = F.Series(pid, site, zv, STEP_H, df.index, x, rain, np.clip(y_qc, *A.LIM))
    return pd.DataFrame(rows), ser


def water_years(ser, g0):
    """A2 of pwp2_2: hydrologic years (1 Oct - 30 Sep) in which >= half of the G0 series have >= 90 co-present days."""
    out = {}
    for pid in g0:
        s = ser[pid]
        both = ~np.isnan(s.vwc) & ~np.isnan(s.target)
        d = days_ok(both, s.t)
        wy = (d.index + pd.DateOffset(months=3)).year
        for y, n in d.groupby(wy).sum().items():
            out.setdefault(int(y), []).append(int(n))
    return {y: n for y, n in out.items() if sum(x >= WY_DAYS for x in n) >= len(g0) / 2}


def b1_on_d2():
    clip = lambda yy, tt: np.clip(yy, *A.LIM)  # noqa: E731
    d2 = [R.tgt(R.base(p), clip) for p, ds, _ in P31.real_series() if ds == "D2"]
    b1 = MD.B1().fit(d2)
    b_mean = float(np.mean(np.concatenate([o.target[F.hour_mask(o) & ~np.isnan(o.target)] for o in d2])))
    R._SER.clear(); R._GRID.clear()
    return b1, b_mean


def score(s, b1, b_mean):
    """Per series: errors of B0/B1 W-fix(k), B1-R protocols and the oracle on the common cells minus the revisit
    windows of R(7,3,60) (pwp3_1b D5). Returns (row, {method: error array}) or (row, None) if excluded."""
    t, y = s.t, s.target
    day0 = W.day0_of(t, y, s.vwc)
    last = t[np.flatnonzero(~np.isnan(y))[-1]] if day0 is not None else None
    row = {"pair_id": s.sid, "day0": str(day0), "last_target": str(last),
           "length_days": float((last - day0) / pd.Timedelta(days=1)) if day0 is not None else 0.0}
    if day0 is None or row["length_days"] < 90 + 30:
        return {**row, "excluded": True, "reason": "shorter than 90 + 30 days (D.3)"}, None
    cells0 = F.eval_mask(s, np.ones(len(s), bool)) & np.asarray(t >= day0 + P31.EVAL_START) & ~np.isnan(F.series_S(s))
    rev = AR.revisit_mask(t, day0, *AR.PROTOCOLS[AR.MAIN][1:])
    cells = cells0 & ~rev
    row.update(n_cells_common=int(cells0.sum()), n_dropped_revisit=int((cells0 & rev).sum()), n_cells=int(cells.sum()))
    if cells.sum() < P31.MIN_DAYS * SPD:
        return {**row, "excluded": True, "reason": "fewer than 30 days of cells"}, None
    raw = {"B0": np.zeros(len(t)), "B1": b1.predict(s)}
    fixed, err = {}, {}
    for k in KS:
        for m in raw:
            fixed[(m, k)] = A.calib_K(raw[m], y, W.w_fix(day0, k).mask(t), b_mean)[0]
            err[f"{m} W-fix({k})"] = np.clip(fixed[(m, k)], *A.LIM)[cells] - y[cells]
    for name, (k, r_, T) in AR.PROTOCOLS.items():
        u, used = AR.periodic(fixed[("B1", k)], y, t, day0, r_, T)
        err[f"B1-R {name}"] = np.clip(u, *A.LIM)[cells] - y[cells]
        row[f"windows_used {name}"] = used
    for m in raw:
        err[f"{m} oracle"] = np.clip(A.calib_K(raw[m], y, cells, b_mean)[0], *A.LIM)[cells] - y[cells]
    for key, e in err.items():
        if np.isnan(e).any():
            raise SystemExit(f"NaN on common cells: {s.sid} {key}")
    return {**row, "excluded": False, **{f"RMSE {k}": float(np.sqrt(np.mean(e ** 2))) for k, e in err.items()}}, err


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    plan_sha = hashlib.sha256(PLAN.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    df, dup = load()
    pt, ser = pairs(df)
    pt.to_csv(OUT / "pwp3_2_pairs_g0.csv", index=False, lineterminator="\n")
    g0 = pt[pt.g0_pass].pair_id.tolist()
    R.log("pairs", pt[["pair_id", "co_present_days", "target_in_range_days", "g0_pass"]].to_dict("records"))
    b1, b_mean = b1_on_d2()
    rows, errs = [], {}
    for pid in g0:
        r, e = score(ser[pid], b1, b_mean)
        rows.append({**r, "site_unit": pt.set_index("pair_id").site_unit[pid]})
        if e is not None:
            errs[pid] = e
    sr = pd.DataFrame(rows)
    main_key, rival = f"B1-R {AR.MAIN}", "B1 W-fix(14)"
    if f"RMSE {main_key}" in sr:
        sr["delta_H4_kPa"] = sr[f"RMSE {main_key}"] - sr[f"RMSE {rival}"]
    sr.to_csv(OUT / "pwp3_2_series.csv", index=False, lineterminator="\n")
    used = list(errs)
    units = sorted({pt.set_index("pair_id").site_unit[p] for p in used})
    wys = water_years(ser, used) if used else {}
    keys = list(next(iter(errs.values()))) if errs else []
    pooled = {k: float(np.sqrt(np.mean(np.concatenate([errs[p][k] for p in used]) ** 2))) for k in keys}
    cost = {n: AR.tensiometer_days(*v) for n, v in AR.PROTOCOLS.items()}
    met = pd.DataFrame([{"method": k, "RMSE_pooled_kPa": v, "n_series": len(used), "n_cells": int(sum(len(errs[p][k]) for p in used)),
                         "tensiometer_days_year1_year2": (cost[k.split(" ", 1)[1]][:2] if k.startswith("B1-R") else
                                                          [14, 0] if k == rival else None),
                         "role": "oracle (reference only, D.4)" if "oracle" in k else "H4" if k in (main_key, rival) else "report only",
                         "provenance": "THIRD_PARTY_SENSOR"} for k, v in pooled.items()])
    met.to_csv(OUT / "pwp3_2_metrics.csv", index=False, lineterminator="\n")
    descriptive = len(used) < MIN_SERIES or (len(units) < MIN_UNITS and len(wys) < MIN_WY)
    gate = {"milestone": "pwp3_2", "hypothesis": "H4", "plan": PLAN.as_posix(), "plan_sha256_lf": plan_sha,
            "plan_amendment_commit": "34bb21b", "raw_sha256": {RAW.name: RAW_SHA}, "duplicate_timestamps_dropped": dup,
            "n_candidate_pairs": len(pt), "n_g0_pass": len(g0), "n_series_used": len(used), "units": units,
            "water_years_A2": {str(k): v for k, v in wys.items()},
            "excluded": sr[sr.excluded].reindex(columns=["pair_id", "reason"]).to_dict("records") if len(sr) else [],
            "rmse_B1_R_main": pooled.get(main_key), "rmse_B1_wfix14": pooled.get(rival),
            "delta_pooled_kPa": (pooled[main_key] - pooled[rival]) if pooled else None,
            "delta_by_series_kPa": dict(zip(sr.pair_id, sr.delta_H4_kPa)) if len(sr) and "delta_H4_kPa" in sr else {},
            "rule": "H4_CONFIRMED: delta <= -2 kPa and CI 97.5 % < 0 (block bootstrap by unit, 1000, seed 17); "
                    "DESCRIPTIVE_ONLY if < 6 G0 series or (< 3 units and < 4 water years) (plan D.1)"}
    if descriptive:
        gate.update(ci95=None, conclusion="DESCRIPTIVE_ONLY",
                    reason=f"{len(used)} series (< {MIN_SERIES}) " if len(used) < MIN_SERIES else f"{len(units)} units, {len(wys)} water years")
    else:
        # shortcut: unit blocks only; the water-year branch (< 3 units and >= 4 years) cannot occur with ~13 months of data
        assert len(units) >= MIN_UNITS
        stat = lambda pick: (np.sqrt(np.mean(np.concatenate([errs[p][main_key] for u in pick for p in used if p.split("|")[1] == u]) ** 2))  # noqa: E731
                             - np.sqrt(np.mean(np.concatenate([errs[p][rival] for u in pick for p in used if p.split("|")[1] == u]) ** 2)))
        bs = M.block_bootstrap(units, stat, n_boot=R.N_BOOT, seed=R.BOOT_SEED)
        lo, hi = M.ci95(bs)
        ok = gate["delta_pooled_kPa"] <= -M_KPA and hi < 0
        gate.update(ci95=[lo, hi], conclusion="H4_CONFIRMED" if ok else "H4_NOT_CONFIRMED")
    R.write_json(gate, OUT / "pwp3_2_gate_result.json")
    R.log("gate", {k: gate[k] for k in ("n_g0_pass", "n_series_used", "units", "delta_pooled_kPa", "ci95", "conclusion")})


if __name__ == "__main__":
    main()
