"""pwp1_1 (PA-1): data fixes, 10-min grids, barometric compensation, gauge check, final pairs and splits.

Blind rule: nothing here relates VWC or rain to measured pressure. Allowed and used: pressure vs barometer (2.3),
rain vs rain (2.4), single-variable statistics, joint-validity counts. Rules: experiments/pwp/pwp1_1/pwp1_1_plan.md.
Run from the repo root: .venv/Scripts/python.exe experiments/pwp/pwp1_1/run_pwp1_1_dataset.py
"""
import datetime as dt
import importlib.util
import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as pds
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.common import splits as SP  # noqa: E402

_spec = importlib.util.spec_from_file_location("pwp1_0", "experiments/pwp/pwp1_0/run_pwp1_0_data_audit.py")
A = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A)

PA0 = Path("results/pwp1_0")
LONG0 = PA0 / "pwp1_0_long.parquet"
OUT = Path("results/pwp1_1")
PROV = "THIRD_PARTY_SENSOR"
PLAN_SHA = "03199394ad6d2920caa376c6761f6061d451642e"
PLAN2_PATH = "experiments/pwp/pwp1_2/pwp1_2_plan.md"

FLAGS = A.FLAGS + ["BARO_FAIL", "BARO_UNKNOWN"]
BIT = {f: 1 << i for i, f in enumerate(FLAGS)}
EXCL = A.EXCL
D3_RANGE = (-90.0, 50.0)
D4_LOWBATT = 10.5
STEP10 = 600 * 10 ** 9
KEEP_VARS = ("vwc", "suction", "pwp", "rain")
REF_STATIONS = ("Utuado", "Toro Negro")
E3_CUT = pd.Timestamp("2024-09-01", tz="UTC")
E3_VAL = (pd.Timestamp("2024-06-01", tz="UTC"), E3_CUT)
C_DAYS = [0, 3, 14, 30]
E2B_PAIRS = {"SP1": ("VWC_50cm", "porePressure_63cm_kPa"), "SP2": ("VWC_50cm", "porePressure_70cm_kPa"),
             "SP3": ("VWC_50cm", "porePressure_63cm_kPa"), "SP4": ("VWC_75cm", "porePressure_97cm_kPa"),
             "SP5": ("VWC_50cm", "porePressure_59cm_kPa"), "SP6": ("VWC_50cm", "porePressure_61cm_kPa"),
             "SP7": ("VWC_50cm", "porePressure_63cm_kPa"), "SP8": ("VWC_50cm", "porePressure_64cm_kPa")}
E6_D4 = {"SP1": ("vwc_sp1_50cm_ccpercc", "pwp_sp1_55cm_kPa"), "SP2": ("vwc_sp2_40cm_ccpercc", "pwp_sp2_60cm_kPa")}
BARO_CLEAN7 = ["Adjuntas", "Anasco", "Ciales", "Mayaguez", "Orocovis", "San Lorenzo", "Yabucoa"]


def flag_str(m):
    return "|".join(f for f in FLAGS if m & BIT[f])


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


# ---------------------------------------------------------------- reading pwp1_0
def read(dataset, station=None, variables=None):
    f = pc.field("dataset") == dataset
    if station is not None:
        f = f & (pc.field("station") == station)
    if variables is not None:
        f = f & pc.field("variable").isin(list(variables))
    cols = ["station", "deployment", "timestamp_utc", "variable", "column", "depth_cm", "value", "value_clean", "qc_flags"]
    df = pds.dataset(LONG0).to_table(filter=f, columns=cols).to_pandas()
    u = {s: sum(BIT[x] for x in s.split("|") if x) for s in df["qc_flags"].unique()}
    df["mask"] = df["qc_flags"].map(u).astype(np.int64)
    return df


def wide(df, values):
    return df.pivot(index="timestamp_utc", columns="column", values=values).sort_index()


# ---------------------------------------------------------------- 2.4 rain tip switches
def tip_kind(v):
    k254 = np.abs(v - np.round(v / 0.254) * 0.254) < 0.002
    k2 = np.abs(v - np.round(v / 0.2) * 0.2) < 0.002
    return k254 & ~k2, k2 & ~k254


def monthly_rain(t, v):
    """Per UTC month: total (clean), coverage (valid 5-min samples / expected), tip class."""
    s = pd.Series(v, index=t)
    mon = s.index.tz_localize(None).to_period("M")
    g = s.groupby(mon)
    out = pd.DataFrame({"total": g.sum(), "n_valid": g.count()})
    out["coverage"] = out["n_valid"] / (out.index.days_in_month * 288)
    pos = s[s > 0]
    a, b = tip_kind(pos.to_numpy())
    pm = pos.index.tz_localize(None).to_period("M")
    share = pd.DataFrame({"a": a, "b": b}, index=pm).groupby(level=0).mean()
    cls = pd.Series(np.where(share.a > 0.9, "0.254", np.where(share.b > 0.9, "0.2", "mixed")), index=share.index)
    out["tip_class"] = cls.reindex(out.index)
    return out


def detect_switches(mr):
    """Transitions between consecutive non-mixed classified months; switch months = mixed months in between, or the
    first month of the new class if none."""
    seq = mr["tip_class"].dropna()
    events, last_cls, mixed = [], None, []
    for m, c in seq.items():
        if c == "mixed":
            if last_cls is not None:
                mixed.append(m)
            continue
        if last_cls is not None and c != last_cls:
            events.append({"from": last_cls, "to": c, "switch_months": mixed or [m]})
        last_cls = c
        mixed = []
    first = seq[seq != "mixed"]
    return events, (first.iloc[0] if len(first) else None)


def classify_events(station, mr, ref, events):
    first_m, last_m = mr.index.min(), mr.index.max()
    rows = []
    for i, e in enumerate(events):
        sw0, sw1 = e["switch_months"][0], e["switch_months"][-1]
        lower = max(first_m, events[i - 1]["switch_months"][-1] + 1) if i > 0 else first_m
        upper = min(last_m, events[i + 1]["switch_months"][0] - 1) if i + 1 < len(events) else last_m
        av_b, av_a = (sw0 - 1 - lower).n + 1, (upper - (sw1 + 1)).n + 1
        L = 12 if min(av_b, av_a) >= 12 else (6 if min(av_b, av_a) >= 6 else 0)
        row = {"station": station, "from_mm": e["from"], "to_mm": e["to"],
               "switch_months": ",".join(str(m) for m in e["switch_months"]),
               "months_available_before": av_b, "months_available_after": av_a, "window_months": L}
        R, nvalid = {}, {}
        if L:
            for side, months in (("before", [sw0 - k for k in range(L, 0, -1)]), ("after", [sw1 + k for k in range(1, L + 1)])):
                st = mr.reindex(months)
                rf = ref.reindex(months)
                ok = (st["coverage"] >= 0.9) & rf["ref_total"].notna()
                nvalid[side] = int(ok.sum())
                R[side] = float(st.loc[ok, "total"].sum() / rf.loc[ok, "ref_total"].sum()) if ok.sum() and rf.loc[ok, "ref_total"].sum() > 0 else np.nan
                row[f"{side}_months"] = f"{months[0]}..{months[-1]}"
        row.update({"n_valid_months_before": nvalid.get("before", 0), "n_valid_months_after": nvalid.get("after", 0),
                    "R_before": R.get("before", np.nan), "R_after": R.get("after", np.nan)})
        if L == 0 or min(nvalid.values(), default=0) < 4 or not all(np.isfinite(list(R.values()))):
            row.update(q=np.nan, cls="UNRESOLVED", note="insufficient window or valid months")
        else:
            q = R["after"] / R["before"] if e["to"] == "0.2" else R["before"] / R["after"]
            cls = "COEF_ERROR" if 0.70 <= q < 0.88 else ("GAUGE_SWAP" if 0.88 <= q <= 1.15 else "UNRESOLVED")
            row.update(q=q, cls=cls, note="6-month windows" if L == 6 else "")
        rows.append(row)
    return rows


def rain_periods(mr, events, ev_rows, first_cls):
    """[(first_month, last_month, tip, corr_class)] covering the station's months."""
    first_m, last_m = mr.index.min(), mr.index.max()
    if not events:
        tip = first_cls or "unknown"
        return [(first_m, last_m, tip, "NO_SWITCH_02" if tip == "0.2" else ("NATIVE_0254" if tip == "0.254" else "UNKNOWN_TIP"))]
    bounds = [first_m] + [e["switch_months"][0] for e in events] + [last_m + 1]
    tips = [events[0]["from"]] + [e["to"] for e in events]
    out = []
    for k in range(len(tips)):
        a, b, tip = bounds[k], bounds[k + 1] - 1, tips[k]
        if tip == "0.254":
            cls = "NATIVE_0254"
        else:
            start = ev_rows[k - 1]["cls"] if k >= 1 else None
            end = ev_rows[k]["cls"] if k < len(ev_rows) else None
            cls = start if start not in (None, "UNRESOLVED") else (end if end not in (None, "UNRESOLVED") else "UNRESOLVED")
        out.append((a, b, tip, cls))
    return out


def period_class(periods, ts):
    mon = ts.tz_localize(None).to_period("M")
    cls = np.full(len(ts), periods[0][3], dtype=object)
    for a, b, _tip, c in periods:
        cls[(mon >= a) & (mon <= b)] = c
    cls[mon > periods[-1][1]] = periods[-1][3]
    return cls


# ---------------------------------------------------------------- 2.5 grid
def tnp_ns(idx):
    return idx.tz_localize(None).to_numpy("datetime64[ns]").astype(np.int64)


def grid10(vals, masks, cols, rain_cols):
    """Bins (t - 10 min, t], label t. Valid with >= 2 clean samples; mean (rain: sum). Flags OR-ed."""
    lab = -(-tnp_ns(vals.index) // STEP10) * STEP10
    starts = np.flatnonzero(np.r_[True, lab[1:] != lab[:-1]])
    idx = pd.to_datetime(lab[starts], utc=True)
    v_out, n_out, m_out = {}, {}, {}
    for c in cols:
        v = vals[c].to_numpy(float)
        ok = ~np.isnan(v)
        n = np.add.reduceat(ok.astype(np.int64), starts)
        s = np.add.reduceat(np.where(ok, v, 0.0), starts)
        val = s if c in rain_cols else s / np.maximum(n, 1)
        v_out[c] = np.where(n >= 2, val, np.nan)
        n_out[c] = n
        m_out[c] = np.bitwise_or.reduceat(masks[c].to_numpy(np.int64), starts)
    return pd.DataFrame(v_out, index=idx), pd.DataFrame(n_out, index=idx), pd.DataFrame(m_out, index=idx)


def long_rows(dataset, station, dep, g, n, m, meta, baro_ver=None, rain_cls=None):
    parts = []
    for c in g.columns:
        var, depth = meta[c]
        u, inv = np.unique(m[c].to_numpy(), return_inverse=True)
        parts.append(pd.DataFrame({
            "dataset": dataset, "station": station, "deployment": dep, "timestamp_utc": g.index, "variable": var,
            "column": c, "depth_cm": depth, "value": g[c].to_numpy(float), "n_samples": n[c].to_numpy(np.int32),
            "qc_flags": np.array([flag_str(int(x)) for x in u], dtype=object)[inv], "provenance": PROV,
            "baro_version": (baro_ver or {}).get(c, ""),
            "rain_corr_class": rain_cls if (var == "rain" and rain_cls is not None) else ("NA" if var == "rain" else "")}))
    return pd.concat(parts, ignore_index=True)


SCHEMA = pa.schema([("dataset", pa.string()), ("station", pa.string()), ("deployment", pa.string()),
                    ("timestamp_utc", pa.timestamp("ns", tz="UTC")), ("variable", pa.string()), ("column", pa.string()),
                    ("depth_cm", pa.float64()), ("value", pa.float64()), ("n_samples", pa.int32()),
                    ("qc_flags", pa.string()), ("provenance", pa.string()), ("baro_version", pa.string()),
                    ("rain_corr_class", pa.string())])


def write_part(writer, df):
    assert (df["provenance"] == PROV).all()
    writer.write_table(pa.Table.from_pandas(df, preserve_index=False).cast(SCHEMA))


# ---------------------------------------------------------------- 2.3 barometric compensation
def baro_check(pwp, atm, rain, step):
    """pwp, atm, rain: clean 5-min Series (kPa, kPa, mm). Returns r_raw, r_comp, n, comp series."""
    if atm is None or atm.notna().sum() == 0:
        return np.nan, np.nan, 0, None
    comp = pwp - (atm - atm.median())  # Lvl_c = Lvl - (P - median P)/9.81 m, here in kPa
    dry = A.dry_mask(rain, step)
    ok = dry & pwp.notna() & atm.notna()
    n = int(ok.sum())
    if n < 288:
        return np.nan, np.nan, n, comp
    r_raw = float(np.corrcoef(pwp[ok], atm[ok])[0, 1]) if pwp[ok].std() > 0 else np.nan
    r_comp = float(np.corrcoef(comp[ok], atm[ok])[0, 1]) if comp[ok].std() > 0 else np.nan
    return r_raw, r_comp, n, comp


# ---------------------------------------------------------------- per-series quantities (no pressure-VWC relation)
def regular(g, step):
    full = pd.date_range(g.index[0], g.index[-1], freq=step)
    return g.reindex(full)


def joint_days(g, cols, step):
    joint = pd.Series(np.all([g[c].notna().to_numpy() for c in cols], axis=0), index=g.index)
    return A.valid_days(joint, step), joint


def pos_events(g, rain_col, target_col, step, relative):
    """Rain events and v2 positive events (single-variable statistic of the target inside rain-event windows)."""
    gr = regular(g[[rain_col, target_col]], step)
    step_h = step / pd.Timedelta("1h")
    ev = SP.rain_events(gr[rain_col].to_numpy(), step_h)
    y = gr[target_col].to_numpy(float)
    k1 = max(1, int(round(1 / step_h)))
    n_eval = n_pos = 0
    for a, b in ev:
        w = y[a:b]
        if np.mean(~np.isnan(w)) < 0.8:
            continue
        if relative:
            head = w[:k1][~np.isnan(w[:k1])]
            if not len(head):
                continue
            pos = np.nanmax(w) - head[0] > 0.5
        else:
            pos = np.nanmax(w) > 0.5
        n_eval += 1
        n_pos += int(pos)
    return len(ev), n_eval, n_pos


def main():
    t0 = dt.datetime.now(dt.timezone.utc)
    OUT.mkdir(parents=True, exist_ok=True)
    pairs0 = pd.read_csv(PA0 / "pwp1_0_pairs.csv")
    cstats = pd.read_csv(PA0 / "pwp1_0_column_stats.csv")
    d2_stations = sorted(cstats.loc[cstats.dataset == "D2", "station"].unique())

    # ---- 2.4 pass 1: monthly rain, tip classes, switches
    monthly = {}
    for st in d2_stations:
        r = read("D2", st, ["rain"]).sort_values("timestamp_utc")
        monthly[st] = monthly_rain(pd.DatetimeIndex(r["timestamp_utc"]), r["value_clean"].to_numpy(float))
    refs = [monthly[s][["total", "coverage"]].rename(columns=lambda c: f"{c}_{s}") for s in REF_STATIONS]
    ref = pd.concat(refs, axis=1)
    tot = np.column_stack([np.where(ref[f"coverage_{s}"] >= 0.9, ref[f"total_{s}"], np.nan) for s in REF_STATIONS])
    with np.errstate(all="ignore"):
        import warnings
        warnings.simplefilter("ignore", RuntimeWarning)
        ref["ref_total"] = np.nanmean(tot, axis=1)  # NaN when no reference month is valid
    ref["n_ref"] = (~np.isnan(tot)).sum(axis=1)
    sw_rows, periods = [], {}
    for st in d2_stations:
        ev, first_cls = detect_switches(monthly[st])
        rows = classify_events(st, monthly[st], ref, ev)
        sw_rows += rows
        periods[st] = rain_periods(monthly[st], ev, rows, first_cls)
    sw = pd.DataFrame(sw_rows)
    per_rows = [{"station": st, "first_month": str(a), "last_month": str(b), "tip_mm": tip, "rain_corr_class": c}
                for st, ps in periods.items() for a, b, tip, c in ps]
    sw.to_csv(OUT / "pwp1_1_rain_switch.csv", index=False, lineterminator="\n")
    pd.DataFrame(per_rows).to_csv(OUT / "pwp1_1_rain_periods.csv", index=False, lineterminator="\n")
    ref.to_csv(OUT / "pwp1_1_rain_reference_monthly.csv", lineterminator="\n")

    # ---- D2 pass 2: baro, rain correction, grid
    writers = {k: pq.ParquetWriter(OUT / f"pwp1_1_{k}.parquet", SCHEMA, compression="zstd")
               for k in ("d2_10min", "d3_1h", "d4_10min")}
    grids, metas, baro_rows, rescue_rows, lowbatt_rows = {}, {}, [], [], []
    for st in d2_stations:
        df = read("D2", st, ["vwc", "suction", "pwp", "rain", "atmos_pressure"])
        for dep, d in df.groupby("deployment"):
            vals, masks = wide(d, "value_clean"), wide(d, "mask").fillna(0).astype(np.int64)
            meta = d.drop_duplicates("column").set_index("column")[["variable", "depth_cm"]]
            meta = {c: (r.variable, r.depth_cm) for c, r in meta.iterrows()}
            step = pd.Timedelta(np.median(np.diff(tnp_ns(vals.index))))
            rain_col = next((c for c, m in meta.items() if m[0] == "rain"), None)
            atm_col = next((c for c, m in meta.items() if m[0] == "atmos_pressure"), None)
            # rain correction (2.4)
            cls_ts = period_class(periods[st], vals.index)
            if rain_col:
                v = vals[rain_col].to_numpy(float).copy()
                _k254, k2 = tip_kind(np.nan_to_num(v))
                fix = (cls_ts == "COEF_ERROR") & (v > 0) & k2
                v[fix] *= 0.254 / 0.2
                vals[rain_col] = v
            # baro (2.3)
            baro_ver = {}
            for c, (var, _d) in meta.items():
                if var != "pwp":
                    continue
                atm = vals[atm_col] if atm_col else None
                r_raw, r_comp, n, comp = baro_check(vals[c], atm, vals[rain_col], step)
                if not np.isfinite(r_raw) and not np.isfinite(r_comp):
                    ver, flag = "raw", "BARO_UNKNOWN"
                else:
                    ver = "compensated" if abs(r_comp) < abs(r_raw) else "raw"
                    flag = "BARO_FAIL" if np.nanmin([abs(r_raw), abs(r_comp)]) > 0.5 else "OK"
                cov = float(comp[vals[c].notna()].notna().mean()) if comp is not None and vals[c].notna().any() else 0.0
                baro_rows.append({"station": st, "deployment": dep, "column": c, "has_atmos": atm_col is not None,
                                  "n_dry": n, "r_raw": r_raw, "r_comp": r_comp, "version": ver, "flag": flag,
                                  "comp_coverage_of_valid_pwp": cov})
                if ver == "compensated":
                    vals[c] = comp
                baro_ver[c] = ver
                if flag in ("BARO_FAIL", "BARO_UNKNOWN"):
                    masks[c] = masks[c] | BIT[flag]
            keep = [c for c, m in meta.items() if m[0] in KEEP_VARS]
            g, n, m = grid10(vals, masks, keep, [rain_col] if rain_col else [])
            rc = period_class(periods[st], g.index) if rain_col else None
            write_part(writers["d2_10min"], long_rows("D2", st, dep, g, n, m, meta, baro_ver, rc))
            grids[("D2", st, dep)] = g
            metas[("D2", st, dep)] = {"meta": meta, "rain_col": rain_col, "step": pd.Timedelta("10min"),
                                      "rain_cls": sorted(set(rc)) if rc is not None else [], "baro": baro_ver}
        print("D2", st, flush=True)

    # ---- D3: RANGE [-90, 50] for pore pressure, 1 h kept
    d3 = read("D3")
    for (st, dep), d in d3.groupby(["station", "deployment"]):
        d = d.copy()
        p = d["variable"] == "pwp"
        old = (d["mask"] & BIT["RANGE"]) > 0
        newr = p & ((d["value"] < D3_RANGE[0]) | (d["value"] > D3_RANGE[1]))
        d.loc[p, "mask"] = (d.loc[p, "mask"] & ~BIT["RANGE"]) | np.where(newr[p], BIT["RANGE"], 0)
        clean = d["value"].where((d["mask"] & EXCL) == 0)
        d["value_clean"] = np.where(p, clean, d["value_clean"])
        for c, dc in d[p].groupby("column"):
            o = old[dc.index]
            rescue_rows.append({"station": st, "column": c, "range_pa0": int(o.sum()),
                                "range_pa1": int(newr[dc.index].sum()),
                                "hours_rescued": int((o & ~newr[dc.index] & ((dc["mask"] & EXCL) == 0)).sum())})
        d = d[d["variable"].isin(KEEP_VARS)]
        vals, masks = wide(d, "value_clean"), wide(d, "mask").fillna(0).astype(np.int64)
        meta = {c: (r.variable, r.depth_cm) for c, r in d.drop_duplicates("column").set_index("column").iterrows()}
        n = vals.notna().astype(np.int32)
        rain_col = next(c for c, m in meta.items() if m[0] == "rain")
        write_part(writers["d3_1h"], long_rows("D3", st, dep, vals, n, masks, meta, None, "NA"))
        grids[("D3", st, dep)] = vals
        metas[("D3", st, dep)] = {"meta": meta, "rain_col": rain_col, "step": pd.Timedelta("1h"), "rain_cls": ["NA"], "baro": {}}

    # ---- D4: LOW_BATT at 10.5 V, then 10-min grid
    d4 = read("D4")
    for (st, dep), d in d4.groupby(["station", "deployment"]):
        d = d.copy()
        bat = d[d["column"] == "battery_V"].set_index("timestamp_utc")["value"]
        low_ts = bat.index[bat < D4_LOWBATT]
        old_low = (d["mask"] & BIT["LOW_BATT"]) > 0
        is_low = d["timestamp_utc"].isin(low_ts) & d["value"].notna()
        d["mask"] = (d["mask"] & ~BIT["LOW_BATT"]) | np.where(is_low, BIT["LOW_BATT"], 0)
        d["value_clean"] = d["value"].where((d["mask"] & EXCL) == 0)
        for c, dc in d[d["variable"].isin(("vwc", "pwp"))].groupby("column"):
            lowbatt_rows.append({"station": st, "column": c, "lowbatt_pa0": int(old_low[dc.index].sum()),
                                 "lowbatt_pa1": int(is_low[dc.index].sum()),
                                 "clean_valid_pa1": int(dc["value_clean"].notna().sum())})
        d = d[d["variable"].isin(KEEP_VARS)]
        vals, masks = wide(d, "value_clean"), wide(d, "mask").fillna(0).astype(np.int64)
        meta = {c: (r.variable, r.depth_cm) for c, r in d.drop_duplicates("column").set_index("column").iterrows()}
        rain_col = next(c for c, m in meta.items() if m[0] == "rain")
        g, n, m = grid10(vals, masks, list(meta), [rain_col])
        write_part(writers["d4_10min"], long_rows("D4", st, dep, g, n, m, meta, None, "NA"))
        grids[("D4", st, dep)] = g
        metas[("D4", st, dep)] = {"meta": meta, "rain_col": rain_col, "step": pd.Timedelta("10min"), "rain_cls": ["NA"], "baro": {}}
    for w in writers.values():
        w.close()

    baro = pd.DataFrame(baro_rows)
    baro.to_csv(OUT / "pwp1_1_baro.csv", index=False, lineterminator="\n")
    pd.DataFrame(rescue_rows).to_csv(OUT / "pwp1_1_d3_range_rescue.csv", index=False, lineterminator="\n")
    pd.DataFrame(lowbatt_rows).to_csv(OUT / "pwp1_1_d4_lowbatt.csv", index=False, lineterminator="\n")

    # ---- final pairs
    cand = []
    for _, r in pairs0[pairs0.dataset == "D2"].iterrows():
        cand.append(dict(r))
    for st, (v, p) in E2B_PAIRS.items():
        cand.append(dict(pairs0[(pairs0.dataset == "D3") & (pairs0.station == st) & (pairs0.vwc_col == v) & (pairs0.pwp_col == p)].iloc[0]))
    for st, (v, p) in E6_D4.items():
        cand.append(dict(pairs0[(pairs0.dataset == "D4") & (pairs0.station == st) & (pairs0.vwc_col == v) & (pairs0.pwp_col == p)].iloc[0]))
    rows = []
    for r in cand:
        key = (r["dataset"], r["station"], r["deployment"])
        g, mt = grids[key], metas[key]
        step = mt["step"]
        v, p, rc = r["vwc_col"], r["pwp_col"], mt["rain_col"]
        pid = f"{key[0]}|{key[1]}|{key[2]}|{v}|{p}"
        out = {"pair_id": pid, "dataset": key[0], "station": key[1], "deployment": key[2], "vwc_col": v,
               "target_col": p, "kind": r["kind"], "z_v": r["z_v"], "z_p": r["z_p"], "dz": r["dz"],
               "dz_unknown": bool(r["dz_unknown"]), "calib_day0": "", "calib_day0_e3": ""}
        fail = []
        if not isinstance(v, str) or not v:
            fail.append("no VWC column")
            nd, frac, joint = 0, np.nan, None
        else:
            nd, joint = joint_days(g, [v, p, rc] if rc else [v, p], step)
            if not rc or g[rc].notna().sum() == 0:
                fail.append("no station rain")
            frac = np.nan
            if r["kind"] == "suction":
                s = g.loc[joint.to_numpy(), p]
                frac = float(((s >= -100) & (s <= -5)).mean()) if len(s) else 0.0
        out["n_days_valid_overlap"] = nd
        out["frac_suction_in_range"] = frac
        if not out["dz_unknown"] and not (r["dz"] <= 30):
            fail.append(f"dz {r['dz']:g} > 30 cm")
        if out["dz_unknown"] and r["kind"] == "suction":
            fail.append("suction depth unknown")
        if nd < 60:
            fail.append(f"{nd} valid days < 60")
        if r["kind"] == "suction" and not (frac >= 0.2):
            fail.append(f"frac_suction_in_range {frac:.2f} < 0.20")
        out["g0_pass"] = "no" if fail else ("conditional" if out["dz_unknown"] else "yes")
        bv = mt["baro"].get(p, "")
        bflag = ""
        if key[0] == "D2" and r["kind"] == "positive":
            b = baro[(baro.station == key[1]) & (baro.deployment == key[2]) & (baro.column == p)]
            bflag = b["flag"].iloc[0] if len(b) else ""
        out["baro_version"], out["baro_flag"] = bv, bflag
        out["rain_corr_classes"] = ";".join(mt["rain_cls"])
        roles, e3_test, nd_after = [], "", np.nan
        if key[0] == "D2" and r["kind"] == "suction" and out["g0_pass"] == "yes":
            roles += ["E2", "E3", "E4"]
            after = joint[joint.index >= E3_CUT]
            nd_after = A.valid_days(after, step) if len(after) else 0
            e3_test = "yes" if nd_after >= 30 else "no"
        if key[0] == "D3" and out["g0_pass"] == "yes":
            roles += ["E2b", "E4"]
        if key[0] == "D2" and r["kind"] == "positive" and out["g0_pass"] != "no" and bflag == "OK":
            roles.append("E6")
        if key[0] == "D4" and out["g0_pass"] == "yes":
            roles.append("E6")
        out["roles"] = ";".join(roles)
        out["e3_test"] = e3_test
        out["n_days_valid_after_2024_09_01"] = nd_after
        out["n_rain_events"] = out["n_events_evaluable"] = out["n_pos_events_v2"] = np.nan
        if ("E2b" in roles or "E6" in roles) and rc:
            out["n_rain_events"], out["n_events_evaluable"], out["n_pos_events_v2"] = pos_events(
                g, rc, p, step, relative=(key[0] == "D2"))
        tgt = g[p].copy()
        if roles:
            d0 = SP.calib_day0(g.index, tgt.to_numpy(), step / pd.Timedelta("1h"))
            out["calib_day0"] = str(d0.date()) if d0 is not None else ""
            if "E3" in roles:
                d3_ = SP.calib_day0(g.index, tgt.to_numpy(), step / pd.Timedelta("1h"), start=E3_CUT)
                out["calib_day0_e3"] = str(d3_.date()) if d3_ is not None else ""
        reason = "; ".join(fail) if fail else ("ok, dz unknown" if out["dz_unknown"] else "ok")
        if key[0] == "D2" and r["kind"] == "positive" and out["g0_pass"] != "no" and bflag != "OK":
            reason += f"; not E6: {bflag}"
        out["reason"] = reason
        rows.append(out)
    pf = pd.DataFrame(rows)
    pf.to_csv(OUT / "pwp1_1_pairs_final.csv", index=False, lineterminator="\n")

    # ---- splits
    def unit(r):
        return "Sitka" if r["dataset"] == "D4" else r["station"]

    def series(df, day_col="calib_day0"):
        return [{"pair_id": r.pair_id, "station": unit(r), "deployment": r.deployment, "calib_day0": r[day_col],
                 "calib_windows": {str(c): [r[day_col], str((pd.Timestamp(r[day_col]) + pd.Timedelta(days=c)).date())]
                                   for c in C_DAYS} if r[day_col] else {}} for _, r in df.iterrows()]

    has = lambda role: pf[pf["roles"].str.split(";").apply(lambda x: role in x)]
    e2, e2b, e3, e6 = has("E2"), has("E2b"), has("E3"), has("E6")
    splits = {"C_days": C_DAYS, "C_primary": 14, "plan_pa1": PLAN_SHA,
              "E2": {"unit": "station", "folds": SP.loso_folds(e2.station), "series": series(e2)},
              "E2_baro_clean7": {"unit": "station", "stations": [s for s in BARO_CLEAN7 if s in set(e2.station)],
                                 "folds": SP.loso_folds([s for s in BARO_CLEAN7 if s in set(e2.station)])},
              "E2b": {"unit": "pit", "folds": SP.loso_folds(e2b.station), "series": series(e2b)},
              "E3": {"cut_utc": str(E3_CUT), "b3_val_window_utc": [str(E3_VAL[0]), str(E3_VAL[1])],
                     "train_series": list(e3.pair_id), "test_series": series(e3[e3.e3_test == "yes"], "calib_day0_e3")},
              "E4": {"D2_to_D3": {"train": sorted(set(e2.station)), "test": sorted(set(e2b.station)),
                                  "val": sorted(set(e2.station))[0] if len(e2) else None, "target": "<= 0 kPa only"},
                     "D3_to_D2": {"train": sorted(set(e2b.station)), "test": sorted(set(e2.station)),
                                  "val": sorted(set(e2b.station))[0] if len(e2b) else None, "target": "<= 0 kPa only"}},
              "E6": {"unit": "station (D4 SP1+SP2 = Sitka)", "folds": SP.loso_folds([unit(r) for _, r in e6.iterrows()]),
                     "series": series(e6)}}
    A.write_text(OUT / "pwp1_1_splits.json", json.dumps(splits, indent=2, default=str) + "\n")

    # ---- gate
    n_e2, n_e2b = e2.station.nunique(), e2b.station.nunique()
    status = "PASS" if n_e2 >= 10 and n_e2b >= 6 else ("PARTIAL" if n_e2 >= 10 or n_e2b >= 6 else "FAIL")
    gate = {"milestone": "pwp1_1", "step": "PA-1", "status": status,
            "E2_stations": {"n": n_e2, "need": 10, "stations": sorted(e2.station.unique()), "series": len(e2)},
            "E2b_pits": {"n": n_e2b, "need": 6, "pits": sorted(e2b.station.unique())},
            "E3": {"train_series": len(e3), "test_series": int((e3.e3_test == "yes").sum()),
                   "test_stations": sorted(e3[e3.e3_test == "yes"].station.unique())},
            "E6": {"series": len(e6), "units": sorted({unit(r) for _, r in e6.iterrows()}),
                   "n_pos_events_v2": int(e6["n_pos_events_v2"].sum())},
            "E2b_n_pos_events_v2": int(e2b["n_pos_events_v2"].sum()),
            "baro": baro["flag"].value_counts().to_dict(), "baro_version": baro["version"].value_counts().to_dict(),
            "rain_switch": sw["cls"].value_counts().to_dict() if len(sw) else {},
            "plan_pa1_commit_sha": PLAN_SHA, "plan_pa2_commit_sha": git("log", "-1", "--format=%H", "--", PLAN2_PATH),
            "run_commit_sha": git("rev-parse", "HEAD"), "input_hashes_file": "results/pwp1_1/pwp1_1_input_hashes.csv",
            "blind_rule": "no VWC/rain vs measured-pressure quantity computed; models not run on real data",
            "provenance": PROV, "note": "Experimental prototype; not an operational system."}
    A.write_text(OUT / "pwp1_1_gate_result.json", json.dumps(gate, indent=2, default=str) + "\n")

    hashes = [{"path": p.as_posix(), "size_bytes": p.stat().st_size, "sha256": A.sha256(p)}
              for p in [LONG0, PA0 / "pwp1_0_pairs.csv"] + [OUT / f"pwp1_1_{k}.parquet" for k in ("d2_10min", "d3_1h", "d4_10min")]]
    pd.DataFrame(hashes).to_csv(OUT / "pwp1_1_input_hashes.csv", index=False, lineterminator="\n")
    import sklearn
    import scipy
    import torch
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {"pandas": pd.__version__, "numpy": np.__version__, "pyarrow": pa.__version__,
                        "scipy": scipy.__version__, "sklearn": sklearn.__version__, "torch": torch.__version__},
           "run_start_utc": t0.isoformat(), "run_end_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
           "git_head": git("rev-parse", "HEAD"), "git_branch": git("branch", "--show-current")}
    A.write_text(OUT / "pwp1_1_environment.json", json.dumps(env, indent=2) + "\n")
    print("status", status, "E2", n_e2, "E2b", n_e2b)


if __name__ == "__main__":
    main()
