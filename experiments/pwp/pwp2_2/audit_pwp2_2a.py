"""pwp2_2a: PA-0 style audit of the USGS Portland West Hills release (doi 10.5066/F7KK98XK), pwp2_2_plan.md A1/A2.

Metadata and single-variable statistics only. No model, no statistic or plot that uses VWC and suction values
together: pairs are checked on co-presence (both values valid) and on the suction range alone. Reads only
data/raw/pwp2/portland/. Every record THIRD_PARTY_SENSOR. Run once from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp2_2/audit_pwp2_2a.py
"""
import datetime as dt
import json
import platform
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.common import splits as SP  # noqa: E402
from experiments.pwp.pwp1_0 import run_pwp1_0_data_audit as A0  # noqa: E402

RAW = Path("data/raw/pwp2/portland")
OUT = Path("results/pwp2_2a")
MAIN = RAW / "20061106_20170123.csv"
PRELIM = RAW / "20060110_20070125.csv"
PROV = "THIRD_PARTY_SENSOR"
A1_SHA = "66211debc5db5ccc4600ca884e147ccd1df5621b"
STEP = pd.Timedelta("15min")
SPD = 96  # bins per day
G0_DZ, G0_DAYS, G0_RANGE_DAYS, WY_DAYS = 30.0, 120, 30, 90
JUMP = {"vwc": 0.15, "kPa": 20.0}  # one-step jump thresholds (VWC: PA-0 spike rule; kPa: audit definition)
# metadata (FGDC rdommin/rdommax) per column family, for the out-of-range count
DOC_RANGE = {"t": (-100, 10), "mps": (-500, -9), "vwc": (0, 0.6), "vwp": (-30, 30), "rg": (0, 27), "therm": (-6, 35)}


def write_csv(df, name):
    df.to_csv(OUT / name, index=False, lineterminator="\n")


def parse_col(c):
    """Header -> (sensor id, kind, depth cm, borehole, unit)."""
    m = re.match(r"^(t|mps|vwc|vwp)(\d+)(?:_b(\d+))?_(\d+)cm_(kPa|m.*)$", c)
    if m:
        kind = {"t": "tensiometer", "mps": "MPS (moisture potential sensor)", "vwc": "VWC", "vwp": "vibrating-wire piezometer"}[m[1]]
        return f"{m[1]}{m[2]}", kind, float(m[4]), (f"b{m[3]}" if m[3] else ""), ("kPa" if m[5] == "kPa" else "m3/m3")
    m = re.match(r"^rg_(\d+)_mm$", c)
    if m:
        return f"rg{m[1]}", "rain gauge", np.nan, "", "mm per 15 min"
    if "Therm" in c or c.endswith("degC"):
        return c, "temperature", np.nan, "", "degC"
    return c, "time" if c == "timestamp_utc" else "other", np.nan, "", ""


def family(c):
    return "therm" if "Therm" in c else re.match(r"^(t|mps|vwc|vwp|rg)", c)[1] if re.match(r"^(t|mps|vwc|vwp|rg)", c) else None


def files_table():
    rows = []
    for p in sorted(RAW.iterdir()):
        r = {"file": p.name, "bytes": p.stat().st_size, "sha256": A0.sha256(p), "n_rows": np.nan, "columns": "",
             "used_for": ""}
        if p.suffix == ".csv":
            head = pd.read_csv(p, nrows=0, encoding="latin-1").columns.tolist()
            with open(p, "rb") as f:
                r["n_rows"] = sum(1 for _ in f) - 1
            r["columns"] = "|".join(head)
            r["used_for"] = ("G0 and statistics" if p == MAIN else "listed only (no suction sensor; preliminary system)")
        else:
            r["used_for"] = "metadata"
        rows.append(r)
    return pd.DataFrame(rows)


def readme_text():
    p = next(RAW.glob("readMe*.docx"))
    x = zipfile.ZipFile(p).read("word/document.xml").decode("utf8")
    return re.sub(r"<[^>]+>", "", re.sub(r"</w:p>", "\n", x))


def load_main():
    df = pd.read_csv(MAIN, encoding="latin-1")  # headers carry latin-1 "³"
    ts = A0.datenum_to_utc(df.pop("timestamp_utc"))
    assert A0.datenum_to_utc([732989.40625])[0] == pd.Timestamp("2006-11-08 09:45", tz="UTC")  # readme example
    raw_t = pd.DatetimeIndex(ts)
    d = np.diff(raw_t.asi8) / 6e10  # minutes
    tinfo = {"n_rows": len(df), "first_utc": str(raw_t.min()), "last_utc": str(raw_t.max()),
             "monotonic": bool(raw_t.is_monotonic_increasing), "n_duplicate_ts": int(raw_t.duplicated().sum()),
             "n_backward_steps": int((d < 0).sum()), "frac_step_15min": float(np.mean(d == 15)),
             "top_steps_min": pd.Series(d).round(3).value_counts().head(6).to_dict(),
             "frac_on_15min_grid": float(np.mean(raw_t == raw_t.round("15min"))),
             "n_steps_60min": int((d == 60).sum())}
    g = raw_t.round("15min")
    df.index = g
    df = df[~df.index.duplicated(keep="first")]
    grid = pd.date_range(df.index.min(), df.index.max(), freq=STEP)
    tinfo["n_grid_bins"] = len(grid)
    tinfo["n_rows_dropped_duplicate_after_rounding"] = int(len(g) - len(df))
    return df.reindex(grid), tinfo


def nan_runs(valid, t, top=3):
    """Longest runs of missing bins (days, start)."""
    inv = ~valid
    if not inv.any():
        return []
    rid = np.cumsum(np.r_[True, inv[1:] != inv[:-1]])
    s = pd.Series(inv).groupby(rid)
    runs = [(int(n), int(i0)) for (k, n), i0 in zip(s.sum().items(), s.apply(lambda x: x.index[0])) if n > 0]
    runs.sort(reverse=True)
    return [f"{n / SPD:.1f} d from {t[i].date()}" for n, i in runs[:top]]


def column_stats(df):
    t = A0.tnp(df.index)
    rows = []
    for c in df.columns:
        v = df[c].to_numpy(float)
        ok = ~np.isnan(v)
        sid, kind, z, bh, unit = parse_col(c)
        fam = family(c)
        r = {"column": c, "sensor": sid, "kind": kind, "depth_cm": z, "unit": unit, "n_bins": len(v),
             "n_valid": int(ok.sum()), "frac_missing": float(1 - ok.mean())}
        if ok.any():
            q = np.percentile(v[ok], [0, 1, 50, 99, 100])
            r.update(dict(zip(["min", "p1", "p50", "p99", "max"], map(float, q))))
            idx = np.flatnonzero(ok)
            r["first_valid_utc"], r["last_valid_utc"] = str(df.index[idx[0]]), str(df.index[idx[-1]])
            r["longest_gaps"] = "; ".join(nan_runs(ok[idx[0]:idx[-1] + 1], df.index[idx[0]:idx[-1] + 1]))
            r["n_stuck_bins_24h"] = int(A0.flatline_mask(v, t, np.timedelta64(STEP.value, "ns")).sum()) if kind not in ("rain gauge", "temperature") else np.nan
            dv = np.abs(np.diff(v))
            thr = JUMP["vwc"] if fam == "vwc" else JUMP["kPa"] if unit == "kPa" else np.nan
            r["jump_threshold"] = thr
            r["n_jumps"] = int(np.nansum(dv > thr)) if not np.isnan(thr) else np.nan
            lo, hi = DOC_RANGE.get(fam, (np.nan, np.nan))
            r["doc_range"] = f"[{lo}, {hi}]" if fam else ""
            r["n_out_of_doc_range"] = int(((v[ok] < lo) | (v[ok] > hi)).sum()) if fam else np.nan
            if kind == "rain gauge":
                nz = v[ok & (v > 0)]
                r["min_nonzero_mm"] = float(nz.min()) if len(nz) else np.nan
                r["n_rain_events_pwp1"] = len(SP.rain_events(v, 0.25))
                r["total_mm"] = float(np.nansum(v))
            if fam == "mps":
                r["n_at_floor_-9"] = int((v[ok] >= -9.0).sum())
            if unit == "kPa" and fam in ("t", "mps"):
                r["n_in_-100_0"] = int(((v[ok] >= -100) & (v[ok] <= 0)).sum())
                r["n_gt_0"] = int((v[ok] > 0).sum())
                r["n_lt_-100"] = int((v[ok] < -100).sum())
        rows.append(r)
    return pd.DataFrame(rows)


def days_ok(mask, index):
    """UTC days with >= 80 % of the 96 bins satisfying mask (PA-0 rule)."""
    s = pd.Series(np.asarray(mask, float), index=index)
    return s.groupby(index.floor("D")).sum() >= A0.DAY_FRAC * SPD


def a2_mask_rain(df):
    """A2 needs every rain feature (1-72 h) >= 90 % valid. Audit only: rain valid = either gauge valid (D2)."""
    r = df[["rg_1_mm", "rg_2_mm"]].notna().any(axis=1).astype(float)
    return (r.rolling(72 * 4, min_periods=1).mean() >= 0.9).to_numpy()


def pairs_table(df):
    vwc = [c for c in df.columns if parse_col(c)[1] == "VWC"]
    suc = [c for c in df.columns if parse_col(c)[1] in ("tensiometer", "MPS (moisture potential sensor)")]
    rain_any = df[["rg_1_mm", "rg_2_mm"]].notna().any(axis=1).to_numpy()
    rain_ok = a2_mask_rain(df)
    idx = df.index
    rows, eval_masks = [], {}
    for s in suc:
        ys = df[s].to_numpy(float)
        sid_s, kind, zs, _, _ = parse_col(s)
        inr = days_ok(~np.isnan(ys) & (ys >= -100) & (ys <= 0), idx)
        for v in vwc:
            sid_v, _, zv, _, _ = parse_col(v)
            dz = abs(zv - zs)
            if dz > G0_DZ:
                continue
            both = ~np.isnan(ys) & ~df[v].isna().to_numpy()
            co = days_ok(both, idx)
            first = np.flatnonzero(both)
            r = {"pair_id": f"{sid_v}_{int(zv)}cm|{sid_s}_{int(zs)}cm", "vwc_col": v, "suction_col": s,
                 "suction_type": "tensiometer" if kind == "tensiometer" else "MPS", "z_vwc_cm": zv, "z_suction_cm": zs,
                 "dz_cm": dz, "unit": "slope (single site, A2)", "same_pit_documented": False,
                 "rain_on_site": True, "rain_coverage_co_present_days": float(rain_any[both].mean()) if both.any() else np.nan,
                 "co_present_days": int(co.sum()), "suction_in_range_days": int(inr.sum()),
                 "first_co_present_utc": str(idx[first[0]]) if len(first) else "", "last_co_present_utc": str(idx[first[-1]]) if len(first) else ""}
            r["g0_dz"] = dz <= G0_DZ
            r["g0_rain"] = True
            r["g0_days"] = r["co_present_days"] >= G0_DAYS
            r["g0_range"] = r["suction_in_range_days"] >= G0_RANGE_DAYS
            r["g0_pass"] = r["g0_dz"] and r["g0_rain"] and r["g0_days"] and r["g0_range"]
            if len(first):  # A2 evaluation-cell co-presence: after day 0 + 90 d, rain features valid
                eval_masks[r["pair_id"]] = both & np.asarray(idx >= idx[first[0]] + pd.Timedelta(days=90)) & rain_ok
            rows.append(r)
    p = pd.DataFrame(rows)
    p["n_pairs_sharing_vwc"] = p.groupby("vwc_col").pair_id.transform("size")
    p["n_pairs_sharing_suction"] = p.groupby("suction_col").pair_id.transform("size")
    return p, eval_masks, idx


def water_years(p, eval_masks, idx):
    """A2: hydrologic years (1 Oct - 30 Sep) in which >= half of the G0 series have >= 90 co-present days of
    evaluation cells. Co-presence only."""
    g0 = p[p.g0_pass].pair_id.tolist()
    wy = np.where(idx.month >= 10, idx.year + 1, idx.year)
    rows = []
    for y in sorted(set(wy)):
        sel = wy == y
        n = {pid: int(days_ok(eval_masks[pid][sel], idx[sel]).sum()) for pid in g0}
        k = sum(d >= WY_DAYS for d in n.values())
        rows.append({"water_year": f"WY{y} ({y - 1}-10-01..{y}-09-30)", "n_g0_series": len(g0),
                     "n_series_ge_90d": k, "qualifies": bool(len(g0) and k >= np.ceil(len(g0) / 2)),
                     **{f"days|{pid}": d for pid, d in n.items()}})
    return pd.DataFrame(rows)


def sensors_table(stats):
    src = {"tensiometer": "header tX_Ycm_kPa; xml attrdef 'Tensiometer pore pressure measurement from sensor X (1-7), at depth Y in centimeters, in kilopascals (kPa)', rdom -100..10",
           "MPS (moisture potential sensor)": "header mpsX_Ycm_kPa; xml attrdef 'Soil suction measurement from moisture potential sensor (mps) X, at depth Y', rdom -500..-9",
           "VWC": "header vwcX_Ycm; xml attrdef 'Volumetric water content (vwc) measurement from sensor X, at depth Y', rdom 0..0.6",
           "vibrating-wire piezometer": "header vwpX_bZ_Ycm_kPa; xml attrdef 'Pressure measurement from vibrating-wire piezometer (vwp) X, in borehole Z', rdom -30..30",
           "rain gauge": "header rg_X_mm; xml 'Amount of rainfall in millimeters collected since previous scan at rain gage (rg) X', rdom 0..27 mm per 15 min"}
    s = stats[stats.kind.isin(src)].copy()
    s["pit_or_borehole"] = [parse_col(c)[3] or "not documented (A2: whole slope = 1 unit)" for c in s.column]
    s["documented_range"] = s.doc_range
    s["source"] = s.kind.map(src)
    s["provenance"] = PROV
    return s[["sensor", "column", "kind", "depth_cm", "pit_or_borehole", "unit", "documented_range",
              "first_valid_utc", "last_valid_utc", "frac_missing", "source", "provenance"]]


def main():
    t0 = dt.datetime.now(dt.timezone.utc).isoformat()
    OUT.mkdir(parents=True, exist_ok=True)
    run_sha = A0.git("rev-parse", "HEAD")
    files = files_table()
    write_csv(files, "pwp2_2a_files.csv")
    write_csv(files[["file", "bytes", "sha256"]].assign(path=[(RAW / f).as_posix() for f in files.file]),
              "pwp2_2a_input_hashes.csv")
    rm = readme_text()
    df, tinfo = load_main()
    stats = column_stats(df)
    write_csv(stats, "pwp2_2a_column_stats.csv")
    write_csv(sensors_table(stats), "pwp2_2a_sensors.csv")
    p, em, idx = pairs_table(df)
    write_csv(p, "pwp2_2a_pairs.csv")
    wy = water_years(p, em, idx)
    write_csv(wy, "pwp2_2a_water_years.csv")
    n_g0, n_units, n_wy = int(p.g0_pass.sum()), 1, int(wy.qualifies.sum())
    if n_g0 == 0:
        verdict = "FAIL"
    elif n_g0 >= 6 and n_units >= 3:
        verdict = "PASS_SPATIAL"
    elif n_g0 >= 6 and n_wy >= 4:
        verdict = "PASS_TEMPORAL"
    else:
        verdict = "DESCRIPTIVE_ONLY"
    gate = {"milestone": "pwp2_2a", "dataset": "USGS Portland West Hills 2006-2017 (doi 10.5066/F7KK98XK)",
            "file": MAIN.name, "verdict": verdict, "n_candidate_pairs": len(p), "n_g0_series": n_g0,
            "n_g0_tensiometer": int((p.g0_pass & (p.suction_type == "tensiometer")).sum()),
            "n_g0_mps": int((p.g0_pass & (p.suction_type == "MPS")).sum()),
            "n_independent_units": n_units, "units_rule": "A2: no pit or cluster spacing in readme/metadata -> whole slope = 1 unit",
            "n_water_years_qualifying": n_wy, "water_years": wy[["water_year", "n_series_ge_90d", "qualifies"]].to_dict("records"),
            "g0_rules": {"dz_cm_max": G0_DZ, "co_present_days_min": G0_DAYS, "suction_in_-100_0_days_min": G0_RANGE_DAYS,
                         "day": ">= 80 % of 96 bins", "rain": "on-site gauges rg_1, rg_2"},
            "strict_same_pit_reading": "if 'same pit' required documentation, no pair would pass (FAIL); see deviation D1",
            "time": tinfo, "a1_commit_sha": A1_SHA, "run_commit_sha": run_sha, "provenance": PROV,
            "note": "Metadata and single-variable statistics only; no joint VWC-suction analysis. Research prototype; "
                    "no landslide forecast or warning claim."}
    A0.write_text(OUT / "pwp2_2a_gate_result.json", json.dumps(gate, indent=2, default=str, ensure_ascii=False) + "\n")
    env = {"milestone": "pwp2_2a", "started_utc": t0, "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
           "python": sys.version, "platform": platform.platform(), "numpy": np.__version__, "pandas": pd.__version__,
           "run_commit_sha": run_sha, "a1_commit_sha": A1_SHA, "provenance": PROV,
           "readme_mentions_pit_or_spacing": bool(re.search(r"\b(pit|cluster|spacing|apart|meters? from)\b", rm, re.I))}
    A0.write_text(OUT / "pwp2_2a_environment.json", json.dumps(env, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: gate[k] for k in ("verdict", "n_candidate_pairs", "n_g0_series", "n_g0_tensiometer",
                                           "n_g0_mps", "n_water_years_qualifying")}, indent=1))


if __name__ == "__main__":
    main()
