"""pwp1_0 (PA-0): data audit and G0 gate for branch A (virtual PWP sensor from VWC and rain).

Data checks only. No model fit, no VWC-PWP correlation or lag, no VWC-vs-PWP plot
(E2 must stay blind until M6.1 is fixed in PA-1). Definitions: experiments/pwp/pwp1_0/pwp1_0_plan.md.
Run from the repo root: .venv/Scripts/python.exe experiments/pwp/pwp1_0/run_pwp1_0_data_audit.py
"""
import datetime as dt
import hashlib
import json
import platform
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path("data/raw/pwp")
OUT = Path("results/pwp1_0")
PROV = "THIRD_PARTY_SENSOR"
M_TO_KPA = 9.81
PLAN_SHA = "113f7549bf48e1fe3f8734f026d9424bec54c19b"

# QC flag bits; the first six are exclusion flags (value -> NaN in the clean copy).
FLAGS = ["RANGE", "SPIKE", "FLATLINE", "LOW_BATT", "MAINTENANCE_TIP", "FREEZE",
         "NEAR_LIMIT", "AT_LIMIT", "BARO_SUSPECT"]
BIT = {f: 1 << i for i, f in enumerate(FLAGS)}
EXCL = sum(BIT[f] for f in FLAGS[:6])

PIEZ_COLS = {"Lvl", "Lvl2", "lvl2", "waterLevel", "waterLevelTempCorr", "lvltempcorr", "lvl2tempcorr"}
SENSOR_VARS = ("vwc", "pwp", "suction")
EP_THR_KPA = 0.5
EP_MERGE = pd.Timedelta("6h")
DAY_FRAC = 0.8
G0_DAYS = 60
G0_DZ = 30.0


# ---------------------------------------------------------------- small helpers
def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def datenum_to_utc(x):
    """MATLAB datenum (days since year 0) -> UTC timestamps, rounded to the second."""
    return pd.to_datetime(np.asarray(x, dtype=float) - 719529, unit="D").round("s").tz_localize("UTC")


def m_to_kpa(x):
    return np.asarray(x, dtype=float) * M_TO_KPA


def tnp(idx):
    """UTC DatetimeIndex -> datetime64[ns] numpy array."""
    return idx.tz_localize(None).to_numpy("datetime64[ns]")


def nan_equal(a, b):
    """Element-wise equality that treats NaN == NaN as True."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return (a == b) | (np.isnan(a) & np.isnan(b))


def write_text(p, s):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


def flag_str(mask):
    return "|".join(f for f in FLAGS if mask & BIT[f])


# ---------------------------------------------------------------- D2 reader
def d2_station(name):
    m = re.match(r"^(.*?)\s*_\d{2}_\d{4}_to_", name)
    if not m:
        raise ValueError(f"cannot parse station from {name}")
    return m[1].strip()


def classify_d2(col):
    if col == "BattV_Min":
        return ("battery", np.nan, "V")
    if col == "Rain_mm_Tot":
        return ("rain", np.nan, "mm")
    if col == "air_temp":
        return ("air_temp", np.nan, "degC")
    if col in ("atmos_pressure_kPa", "atmos_pressure"):
        return ("atmos_pressure", np.nan, "kPa")
    if col.lower().startswith("pieztemp"):
        return ("soil_temp", np.nan, "degC")
    if col in PIEZ_COLS:
        return ("pwp", np.nan, "kPa")
    m = re.fullmatch(r"wc\d*_(\d+(?:\.\d+)?)cm", col)
    if m:
        return ("vwc", float(m[1]), "m3/m3")
    m = re.fullmatch(r"suction(?:\d*_)?(\d+(?:\.\d+)?)(?:cm)?", col)
    if m:
        return ("suction", float(m[1]), "kPa")
    if col == "suction":
        return ("suction", np.nan, "kPa")
    return None


def pick_piez(cols):
    """TempCorr first, else the plain level column; one per piezometer."""
    out = []
    for pref, plain in ((("lvltempcorr", "waterLevelTempCorr"), ("Lvl", "waterLevel")),
                        (("lvl2tempcorr",), ("Lvl2", "lvl2"))):
        c = next((c for c in pref if c in cols), None) or next((c for c in plain if c in cols), None)
        if c:
            out.append(c)
    return out


def read_d2_file(path):
    """Raw D2 CSV -> DataFrame with 'ts_local' (as recorded) and numeric columns (m of water kept)."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    ts = pd.to_datetime(df["TIMESTAMP"].str.strip(), format="%m/%d/%Y %H:%M", errors="coerce")
    out = pd.DataFrame({"ts_local": ts})
    n_bad = {}
    for c in df.columns:
        if c == "TIMESTAMP":
            continue
        s = df[c].str.strip()
        v = pd.to_numeric(s.where(~s.str.upper().isin(["NAN", ""])), errors="coerce")
        n_bad[c] = int((v.isna() & ~s.str.upper().isin(["NAN", ""])).sum())
        out[c] = v.astype(float)
    out.attrs["n_bad_ts"] = int(ts.isna().sum())
    out.attrs["n_bad_values"] = {k: v for k, v in n_bad.items() if v}
    return out[out["ts_local"].notna()].reset_index(drop=True)


def diurnal_peak_hour(df):
    if "air_temp" not in df:
        return None
    a = df["air_temp"].where(df["air_temp"].between(-10, 45))
    if a.notna().sum() < 288 * 7:
        return None
    return int(a.groupby(df["ts_local"].dt.hour).mean().idxmax())


def diurnal_phase_h(ts, a):
    """Hour of the maximum of the 24 h harmonic of air_temp (finer than argmax of hourly means)."""
    a = a.where(a.between(-10, 45))
    m = a.notna()
    if m.sum() < 288 * 14:
        return None
    h = (ts[m].dt.hour + ts[m].dt.minute / 60).to_numpy()
    x = a[m].to_numpy() - a[m].mean()
    ang = np.arctan2((x * np.sin(2 * np.pi * h / 24)).mean(), (x * np.cos(2 * np.pi * h / 24)).mean())
    return round(float(np.degrees(ang) % 360 / 15), 2)


def rain_tip_periods(ts, r):
    """Monthly tip-size class of positive rain values (0.2 vs 0.254 mm multiples), compressed into periods."""
    pos = r > 0
    v, mon = r[pos].to_numpy(), ts[pos].dt.strftime("%Y-%m").to_numpy()
    if len(v) == 0:
        return "-"
    k254 = np.abs(v - np.round(v / 0.254) * 0.254) < 0.002
    k2 = np.abs(v - np.round(v / 0.2) * 0.2) < 0.002
    df = pd.DataFrame({"m": mon, "a": k254 & ~k2, "b": k2 & ~k254})
    g = df.groupby("m")[["a", "b"]].mean()
    cls = np.where(g.a > 0.9, "0.254", np.where(g.b > 0.9, "0.2", "mixed"))
    out, start = [], 0
    for i in range(1, len(cls) + 1):
        if i == len(cls) or cls[i] != cls[start]:
            out.append(f"{cls[start]} {g.index[start]}..{g.index[i - 1]}")
            start = i
    return "; ".join(out)


# ---------------------------------------------------------------- D3 / D4 readers
def read_d3_file(path):
    df = pd.read_csv(path)
    out = pd.DataFrame({"ts": datenum_to_utc(df["timestamp_utc"])})
    meta = {}
    for c in df.columns[1:]:
        if re.fullmatch(r"RG\d*_mm", c):
            meta[c] = ("rain", np.nan, "mm")
        elif m := re.fullmatch(r"VWC_(\d+)cm", c):
            meta[c] = ("vwc", float(m[1]), "m3/m3")
        elif m := re.fullmatch(r"porePressure_(\d+)cm_kPa", c):
            meta[c] = ("pwp", float(m[1]), "kPa")
        else:
            raise ValueError(f"unknown D3 column {c}")
        out[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    return out, meta


def read_d4(path):
    df = pd.read_csv(path, na_values=["NAN"])
    ts = pd.to_datetime(df["timestamp_utc"], format="%m/%d/%Y %H:%M").dt.tz_localize("UTC")
    ts_num = datenum_to_utc(df["timeNumber_utc"])
    out = pd.DataFrame({"ts": ts})
    out.attrs["n_ts_mismatch_gt_1min"] = int((abs(ts - ts_num) > pd.Timedelta("1min")).sum())
    meta = {}
    for c in df.columns[2:]:
        if c == "panelTemp_degC":
            continue
        site = "SITE"
        if c == "battery_V":
            v = ("battery", np.nan, "V")
        elif c == "precip_mm":
            v = ("rain", np.nan, "mm")
        elif c == "airTemp_degC":
            v = ("air_temp", np.nan, "degC")
        elif m := re.fullmatch(r"(vwc|pwp|soilTemp|mp)_(sp\d)_(\d+)cm_(?:ccpercc|kPa|degC)", c):
            var = {"vwc": "vwc", "pwp": "pwp", "soilTemp": "soil_temp", "mp": "suction"}[m[1]]
            unit = {"vwc": "m3/m3", "pwp": "kPa", "soil_temp": "degC", "suction": "kPa"}[var]
            v, site = (var, float(m[3]), unit), m[2].upper()
        else:
            raise ValueError(f"unknown D4 column {c}")
        meta[c] = v + (site,)
        out[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    return out, meta


# ---------------------------------------------------------------- QC
def runs_of_equal(v, t, step):
    """Run id over consecutive valid equal values; NaN or a time gap > 1.5 step cuts the run."""
    same = np.zeros(len(v), bool)
    same[1:] = (v[1:] == v[:-1]) & ~np.isnan(v[1:]) & (np.diff(t) <= 1.5 * step)
    return np.cumsum(~same)


def flatline_mask(v, t, step):
    if len(v) == 0:
        return np.zeros(0, bool)
    rid = runs_of_equal(v, t, step)
    ti = t.astype("int64")
    first = pd.Series(ti).groupby(rid).transform("min").to_numpy()
    last = pd.Series(ti).groupby(rid).transform("max").to_numpy()
    return ~np.isnan(v) & ((last - first) >= pd.Timedelta("24h").value)


def spike_mask(v, t, step):
    m = np.zeros(len(v), bool)
    if len(v) > 1:
        m[1:] = (np.abs(np.diff(v)) > 0.15) & (np.diff(t) == step)
    return m


def qc_dep(dep):
    df, meta, step = dep["df"], dep["meta"], dep["step"]
    t = tnp(df.index)
    stp = np.timedelta64(step.value, "ns")
    flags = {c: np.zeros(len(df), np.uint16) for c in meta}
    low = np.zeros(len(df), bool)
    if dep.get("batt_col"):
        low = (df[dep["batt_col"]] < dep.get("batt_thr", 11.5)).to_numpy().copy()
    freeze = np.zeros(len(df), bool)
    if dep["dataset"] == "D4":
        freeze = (df["airTemp_degC"] < 0).to_numpy().copy()
        for c in dep["freeze_soil_cols"]:
            freeze |= (df[c] <= 0).to_numpy()
    maint = np.zeros(len(df), bool)
    for a, b in dep.get("maintenance", []):
        maint |= (df.index >= a) & (df.index < b)
    for c, (var, *_rest) in meta.items():
        v = df[c].to_numpy(float)
        f = flags[c]
        if var == "vwc":
            f[(v < 0) | (v > 0.7)] |= BIT["RANGE"]
            f[spike_mask(v, t, stp)] |= BIT["SPIKE"]
        elif var == "pwp":
            f[(v < -20) | (v > 50)] |= BIT["RANGE"]
        elif var == "suction":
            f[(v < -1e5) | (v > 0)] |= BIT["RANGE"]
            if dep["dataset"] == "D2":
                f[(v > -5) & (v <= 0)] |= BIT["NEAR_LIMIT"]
            if dep["dataset"] == "D4":
                f[v >= -9.05] |= BIT["AT_LIMIT"]
        elif var == "atmos_pressure":
            f[(v < 80) | (v > 110)] |= BIT["RANGE"]
        elif var == "rain":
            f[maint & ~np.isnan(v)] |= BIT["MAINTENANCE_TIP"]
        if var in SENSOR_VARS:
            f[flatline_mask(v, t, stp)] |= BIT["FLATLINE"]
            f[freeze & ~np.isnan(v)] |= BIT["FREEZE"]
        f[low & ~np.isnan(v)] |= BIT["LOW_BATT"]
    return flags


def clean_frame(dep, flags):
    df = dep["df"]
    return pd.DataFrame({c: df[c].where((flags[c] & EXCL) == 0) for c in dep["meta"]}, index=df.index)


# ---------------------------------------------------------------- episodes, overlap, baro
def count_episodes(s, thr, step, min_dur):
    """s: clean series on a sorted UTC index. Runs above thr with no NaN/gap > 1 step inside,
    kept if n*step >= min_dur, then merged when start_next - end_prev < 6 h."""
    v = s.to_numpy(float)
    t = tnp(s.index)
    above = v > thr
    if not above.any():
        return 0
    cont = np.zeros(len(v), bool)
    cont[1:] = above[1:] & above[:-1] & (np.diff(t) <= np.timedelta64(int(1.5 * step.value), "ns"))
    idx = np.flatnonzero(above)
    rid = np.cumsum(above & ~cont)[idx]  # samples of one run are contiguous in idx
    _, first = np.unique(rid, return_index=True)
    last = np.r_[first[1:], len(idx)] - 1
    eps = [(t[idx[a]], t[idx[b]]) for a, b in zip(first, last) if (b - a + 1) * step >= min_dur]
    merged = 0
    prev_end = None
    for a, b in eps:
        if prev_end is None or (a - prev_end) >= np.timedelta64(EP_MERGE.value, "ns"):
            merged += 1
        prev_end = b
    return merged


def baseline(s, step):
    spd = int(round(pd.Timedelta("1D") / step))
    return s.rolling("30D", center=True, min_periods=spd).median()


def valid_days(joint, step):
    spd = int(round(pd.Timedelta("1D") / step))
    per_day = joint.groupby(joint.index.floor("D")).sum()
    return int((per_day >= DAY_FRAC * spd).sum())


def dry_mask(rain, step):
    n = int(round(pd.Timedelta("72h") / step))
    r = rain.rolling("72h")
    cnt = r.count()
    return (r.sum() == 0) & (cnt >= 0.9 * n) & (rain.isna().astype(float).rolling("72h").max() == 0)


# ---------------------------------------------------------------- loading datasets
def load_d2():
    files = sorted((RAW / "d2_puerto_rico").glob("*.csv"))
    frames, file_rows, tz_rows = {}, [], []
    for f in files:
        df = read_d2_file(f)
        frames[f.name] = df
        tz_rows.append({"file": f.name, "peak_hour_local": diurnal_peak_hour(df)})
    peaks = [r["peak_hour_local"] for r in tz_rows if r["peak_hour_local"] is not None]
    med = float(np.median(peaks)) if peaks else np.nan
    if 13 <= med <= 17:
        tz, offset = "AST (UTC-4); UTC = recorded + 4 h", 4
    elif 17 < med <= 21:
        tz, offset = "UTC", 0
    else:
        tz, offset = "tz_undetermined (kept as recorded)", 0
    tzinfo = {"conclusion": tz, "offset_h": offset, "median_peak_hour": med, "per_file": tz_rows}

    by_station = {}
    for f in files:
        by_station.setdefault(d2_station(f.name), []).append(f.name)
    deps = []
    for station, names in sorted(by_station.items()):
        names = sorted(names, key=lambda n: (frames[n]["ts_local"].min(), n))
        sig_of, parts = {}, []
        for n in names:
            df = frames[n]
            cols = [c for c in df.columns if c != "ts_local"]
            unknown = [c for c in cols if classify_d2(c) is None]
            if unknown:
                raise ValueError(f"{n}: unclassified columns {unknown}")
            piez = pick_piez(cols)
            dropped_piez = [c for c in cols if c in PIEZ_COLS and c not in piez]
            keep = [c for c in cols if c not in dropped_piez]
            sig = frozenset(c for c in keep if classify_d2(c)[0] in SENSOR_VARS)
            sig_of[n] = sig
            p = df[["ts_local"] + keep].copy()
            p["source_file"] = n
            parts.append(p)
            rain = df.get("Rain_mm_Tot")
            pos = rain[rain > 0] if rain is not None else pd.Series(dtype=float)
            pre = (df["ts_local"] < pd.Timestamp("2023-08-21 13:05")).to_numpy()
            dts = df["ts_local"].diff()
            back = (dts < pd.Timedelta(0)).to_numpy()
            file_rows.append({
                "dataset": "D2", "station": station, "file": n, "rows": len(df),
                "first_ts_local": df["ts_local"].min(), "last_ts_local": df["ts_local"].max(),
                "piez_used": ",".join(piez), "piez_dropped": ",".join(dropped_piez),
                "rain_min_pos_mm": float(pos.min()) if len(pos) else np.nan,
                "pwp_median_kPa": {c: float(df[c].median() * M_TO_KPA) for c in piez},
                "n_bad_ts": df.attrs["n_bad_ts"], "n_bad_values": df.attrs["n_bad_values"],
                "air_phase_h_pre_20230821": diurnal_phase_h(df["ts_local"][pre], df["air_temp"][pre]) if "air_temp" in df else None,
                "air_phase_h_post_20230821": diurnal_phase_h(df["ts_local"][~pre], df["air_temp"][~pre]) if "air_temp" in df else None,
                "clock_backsteps": "; ".join(f"{t:%Y-%m-%d %H:%M} ({x / pd.Timedelta('1min'):+.0f} min)"
                                             for t, x in zip(df["ts_local"][back], dts[back])),
                "rain_tip_periods": rain_tip_periods(df["ts_local"], rain) if rain is not None else "-",
            })
        cat = pd.concat(parts, ignore_index=True)
        dup = cat.duplicated("ts_local", keep="first").to_numpy()
        kept = cat[~dup].set_index("ts_local")
        for r in file_rows:
            if r["station"] != station:
                continue
            m = dup & (cat["source_file"] == r["file"]).to_numpy()
            r["dup_rows_dropped"] = int(m.sum())
            if m.any():
                d = cat[m]
                cols = [c for c in sig_of[r["file"]]]
                other = kept.loc[d["ts_local"], [c for c in cols if c in kept]]
                same = np.ones(len(d), bool)
                for c in cols:
                    if c in other:
                        same &= nan_equal(d[c].to_numpy(), other[c].to_numpy())
                    else:
                        same &= False
                r["dup_rows_differing"] = int((~same).sum())
                r["dup_kept_from"] = ",".join(sorted(set(kept.loc[d["ts_local"], "source_file"])))
            else:
                r["dup_rows_differing"] = 0
                r["dup_kept_from"] = ""
        cat = cat[~dup]
        sigs = []
        for n in names:
            if sig_of[n] not in sigs:
                sigs.append(sig_of[n])
        cat["sig"] = cat["source_file"].map({n: sigs.index(sig_of[n]) for n in names})
        order = sorted(range(len(sigs)), key=lambda i: cat.loc[cat["sig"] == i, "ts_local"].min())
        for k, si in enumerate(order, 1):
            sig = sigs[si]
            d = cat[cat["sig"] == si].drop(columns="sig").sort_values("ts_local")
            d = d.dropna(axis=1, how="all").copy()  # aux columns absent in some files
            d.index = pd.DatetimeIndex(d.pop("ts_local") + pd.Timedelta(hours=offset)).tz_localize("UTC")
            d.index.name = "timestamp_utc"
            meta = {}
            for c in d.columns:
                if c == "source_file":
                    continue
                meta[c] = classify_d2(c)
                if meta[c][0] == "pwp":
                    d[c] = m_to_kpa(d[c])
            for c in sig:  # keep all-NaN sensor columns so they show in pairs
                if c not in d:
                    d[c] = np.nan
                    meta[c] = classify_d2(c)
            deps.append({
                "dataset": "D2", "station": station, "deployment": f"dep{k:02d}", "df": d, "meta": meta,
                "step": pd.Timedelta(np.median(np.diff(tnp(d.index)))),
                "files": sorted(set(d["source_file"])), "rain_col": "Rain_mm_Tot" if "Rain_mm_Tot" in d else None,
                "batt_col": "BattV_Min" if "BattV_Min" in d else None,
                "atmos_col": next((c for c in d.columns if c.startswith("atmos_pressure")), None),
            })
    return deps, file_rows, tzinfo


def load_d3():
    deps, file_rows, rains = [], [], {}
    for f in sorted((RAW / "d3_oregon").glob("SP*.txt")):
        df, meta = read_d3_file(f)
        st = f.stem
        d = df.set_index("ts")
        d.index.name = "timestamp_utc"
        d["source_file"] = f.name
        rc = next(c for c, m in meta.items() if m[0] == "rain")
        rains[st] = d[rc]
        pos = d[rc][d[rc] > 0]
        file_rows.append({"dataset": "D3", "station": st, "file": f.name, "rows": len(d),
                          "first_ts_local": d.index.min(), "last_ts_local": d.index.max(),
                          "rain_min_pos_mm": float(pos.min()) if len(pos) else np.nan,
                          "dup_rows_dropped": int(d.index.duplicated().sum())})
        d = d[~d.index.duplicated()].sort_index()
        deps.append({"dataset": "D3", "station": st, "deployment": "dep01", "df": d, "meta": meta,
                     "step": pd.Timedelta(np.median(np.diff(tnp(d.index)))), "files": [f.name],
                     "rain_col": rc, "batt_col": None, "atmos_col": None})
    ref = rains["SP1"]
    rain_same = {st: bool(r.index.equals(ref.index) and nan_equal(r.to_numpy(), ref.to_numpy()).all())
                 for st, r in rains.items()}
    return deps, file_rows, rain_same


def load_d4():
    path = RAW / "d4_sitka" / "akSitka_5m.csv"
    df, meta = read_d4(path)
    n_mismatch = df.attrs["n_ts_mismatch_gt_1min"]
    d = df.set_index("ts")
    d.index.name = "timestamp_utc"
    n_dup = int(d.index.duplicated().sum())
    d = d[~d.index.duplicated()].sort_index()
    d["source_file"] = path.name
    soil = [c for c, m in meta.items() if m[0] == "soil_temp"]
    maint = [(pd.Timestamp("2020-10-29", tz="UTC"), pd.Timestamp("2020-10-30 09:00", tz="UTC")),
             (pd.Timestamp("2023-03-01", tz="UTC"), pd.Timestamp("2023-03-02 09:00", tz="UTC"))]
    deps = []
    for st in ("SP1", "SP2"):
        cols = [c for c, m in meta.items() if m[3] in ("SITE", st)]
        sub = d[cols + ["source_file"]].copy()
        deps.append({"dataset": "D4", "station": st, "deployment": "dep01", "df": sub,
                     "meta": {c: meta[c][:3] for c in cols},
                     "step": pd.Timedelta(np.median(np.diff(tnp(sub.index)))), "files": [path.name],
                     "rain_col": "precip_mm", "batt_col": "battery_V", "atmos_col": None,
                     "freeze_soil_cols": soil, "maintenance": maint})
        sub["airTemp_degC"] = d["airTemp_degC"]
        for c in soil:
            sub[c] = d[c]  # freeze check uses every soil temperature of the site
    pos = d["precip_mm"][d["precip_mm"] > 0]
    file_rows = [{"dataset": "D4", "station": "SP1+SP2", "file": path.name, "rows": len(df),
                  "first_ts_local": d.index.min(), "last_ts_local": d.index.max(),
                  "rain_min_pos_mm": float(pos.min()), "dup_rows_dropped": n_dup,
                  "ts_mismatch_vs_timeNumber_gt_1min": n_mismatch}]
    return deps, file_rows


# ---------------------------------------------------------------- per-deployment analysis
def gaps_of(index, mask, step, label):
    """Gaps > 1 day: row gaps (mask None) or NaN runs of a column."""
    out = []
    t = tnp(index)
    if mask is None:
        dtv = np.diff(t)
        for i in np.flatnonzero(dtv > np.timedelta64(1, "D")):
            out.append((label, pd.Timestamp(t[i]), pd.Timestamp(t[i + 1])))
        return out
    valid_t = t[mask]
    if len(valid_t) == 0:
        return [(label, pd.Timestamp(t[0]), pd.Timestamp(t[-1]))]
    dtv = np.diff(valid_t)
    for i in np.flatnonzero(dtv > np.timedelta64(1, "D")):
        out.append((label, pd.Timestamp(valid_t[i]), pd.Timestamp(valid_t[i + 1])))
    return out


def analyse(dep):
    df, meta, step = dep["df"], dep["meta"], dep["step"]
    flags = qc_dep(dep)
    clean = clean_frame(dep, flags)
    idx = df.index
    min_dur = pd.Timedelta("1h") if dep["dataset"] == "D3" else pd.Timedelta("30min")
    n_exp = int((idx[-1] - idx[0]) / step) + 1
    key = (dep["dataset"], dep["station"], dep["deployment"])

    # baro check (D2): raw-unit pwp (clean) vs atmos pressure (clean) in dry periods
    baro = {}
    if dep["atmos_col"] and dep["rain_col"]:
        dry = dry_mask(df[dep["rain_col"]], step)
        a = clean[dep["atmos_col"]]
        for c, m in meta.items():
            if m[0] == "pwp":
                ok = dry & a.notna() & clean[c].notna()
                n = int(ok.sum())
                r = float(np.corrcoef(clean[c][ok], a[ok])[0, 1]) if n >= 288 and clean[c][ok].std() > 0 else np.nan
                baro[c] = (r, n)
    baro_suspect = any(abs(r) > 0.5 for r, _ in baro.values() if np.isfinite(r))
    if baro_suspect:
        for c, m in meta.items():
            if m[0] == "pwp":
                flags[c][~np.isnan(df[c].to_numpy())] |= BIT["BARO_SUSPECT"]

    col_rows, gaps, ep = [], [], {}
    gaps += [key + g for g in gaps_of(idx, None, step, "rows")]
    for c, (var, depth, unit) in meta.items():
        raw_ok = df[c].notna().to_numpy()
        cl_ok = clean[c].notna().to_numpy()
        row = {"dataset": key[0], "station": key[1], "deployment": key[2], "column": c, "variable": var,
               "depth_cm": depth, "unit": unit, "n_expected": n_exp, "n_raw_valid": int(raw_ok.sum()),
               "n_clean_valid": int(cl_ok.sum()), "missing_raw": 1 - raw_ok.sum() / n_exp,
               "missing_clean": 1 - cl_ok.sum() / n_exp}
        for fl in FLAGS:
            row[f"n_{fl}"] = int(((flags[c] & BIT[fl]) > 0).sum())
        if var in ("pwp", "suction"):
            row["median_clean"] = float(clean[c].median())
        if var == "pwp":
            b = baseline(clean[c], step)
            row["baseline_median"] = float(b.median())
            row["n_pos_episodes"] = count_episodes(clean[c] - b, EP_THR_KPA, step, min_dur)
            row["n_pos_episodes_abs"] = count_episodes(clean[c], EP_THR_KPA, step, min_dur)
            row["baro_r"], row["baro_n_dry"] = baro.get(c, (np.nan, 0))
            ep[c] = (row["n_pos_episodes"], row["n_pos_episodes_abs"])
        if var == "rain":
            row["rain_total_mm"] = float(clean[c].sum())
        col_rows.append(row)
        if var in SENSOR_VARS + ("rain",):
            gaps += [key + g for g in gaps_of(idx, cl_ok, step, c)]
    return flags, clean, col_rows, gaps, ep, baro_suspect


def make_pairs(dep, clean, ep):
    meta, step = dep["meta"], dep["step"]
    vwc = sorted([c for c, m in meta.items() if m[0] == "vwc"], key=lambda c: -meta[c][1])
    pwp = [c for c, m in meta.items() if m[0] == "pwp"]
    suc = [c for c, m in meta.items() if m[0] == "suction"]
    cand = []  # (vwc_col, pwp_col, kind, z_v, z_p, dz_unknown, note)
    if dep["dataset"] == "D2":
        usable = [c for c in vwc if clean[c].notna().any()]
        for p in pwp:
            if usable:
                v = usable[0]
                note = "" if v == vwc[0] else f"deepest {vwc[0]} has no valid value"
                cand.append((v, p, "positive", meta[v][1], np.nan, True, note))
            else:
                cand.append(("", p, "positive", np.nan, np.nan, True, "no valid VWC"))
        for s in suc:
            zs = meta[s][1]
            if np.isnan(zs) or not vwc:
                cand.append(("", s, "suction", np.nan, zs, True, "suction depth unknown"))
                continue
            v = min(vwc, key=lambda c: abs(meta[c][1] - zs))
            cand.append((v, s, "suction", meta[v][1], zs, False, ""))
    elif dep["dataset"] in ("D3", "D4"):
        for v in sorted(vwc, key=lambda c: meta[c][1]):
            for p in pwp:
                cand.append((v, p, "positive", meta[v][1], meta[p][1], False, ""))
    rows = []
    rc = dep["rain_col"]
    has_rain = rc is not None and clean[rc].notna().any()
    for v, p, kind, zv, zp, dzu, note in cand:
        dz = abs(zp - zv) if not dzu else np.nan
        if v and has_rain:
            joint = clean[v].notna() & clean[p].notna() & clean[rc].notna()
        else:
            joint = pd.Series(False, index=clean.index)
        nd = valid_days(joint, step)
        frac = np.nan
        if kind == "suction":
            s = clean[p][joint]
            frac = float(((s >= -100) & (s <= -5)).mean()) if len(s) else 0.0
        fail = []
        if not v:
            fail.append(note)
        if not dzu and dz > G0_DZ:
            fail.append(f"dz {dz:g} > 30 cm")
        if dzu and kind == "suction":
            fail.append("suction depth unknown")
        if not has_rain:
            fail.append("no station rain")
        if nd < G0_DAYS:
            fail.append(f"{nd} valid days < 60")
        if kind == "suction" and not (frac >= 0.2):
            fail.append(f"frac_suction_in_range {frac:.2f} < 0.20")
        g0 = "no" if fail else ("conditional" if dzu else "yes")
        n_ep, n_ep_abs = ep.get(p, (np.nan, np.nan)) if kind == "positive" else (np.nan, np.nan)
        elig = "yes" if g0 != "no" and kind == "positive" and n_ep >= 3 else "no"
        reason = "; ".join(fail) if fail else ("ok, dz unknown (piezometer depth not in metadata)" if dzu else "ok")
        if note and v:
            reason += f"; {note}"
        rows.append({"dataset": dep["dataset"], "station": dep["station"], "deployment": dep["deployment"],
                     "vwc_col": v, "pwp_col": p, "kind": kind, "z_v": zv, "z_p": zp, "dz": dz,
                     "dz_unknown": dzu, "n_days_valid_overlap": nd, "n_pos_episodes": n_ep,
                     "n_pos_episodes_abs": n_ep_abs, "frac_suction_in_range": frac,
                     "g0_pass": g0, "episode_eligible": elig, "g0_reason": reason})
    return rows


def to_long(dep, flags, clean):
    df, meta = dep["df"], dep["meta"]
    masks_cache = {}
    parts = []
    for c, (var, depth, unit) in meta.items():
        f = flags[c]
        u, inv = np.unique(f, return_inverse=True)
        for m in u:
            masks_cache.setdefault(int(m), flag_str(int(m)))
        parts.append(pd.DataFrame({
            "dataset": dep["dataset"], "station": dep["station"], "deployment": dep["deployment"],
            "timestamp_utc": df.index, "variable": var, "column": c, "depth_cm": depth,
            "value": df[c].to_numpy(float), "value_clean": clean[c].to_numpy(float), "unit": unit,
            "qc_flags": np.array([masks_cache[int(m)] for m in u], dtype=object)[inv],
            "provenance": PROV, "source_file": df["source_file"].to_numpy()}))
    return pd.concat(parts, ignore_index=True)


# ---------------------------------------------------------------- outputs
def coverage_plot(cov, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.dates import date2num
    colors = {"vwc": "#2a78b5", "suction": "#9b59b6", "pwp": "#d35400", "rain": "#27ae60"}
    order = ["vwc", "suction", "pwp", "rain"]
    groups = [(ds, sorted(k for k in cov if k[0] == ds)) for ds in ("D2", "D3", "D4")]
    heights = [max(len(g), 1) for _, g in groups]
    fig, axes = plt.subplots(3, 1, figsize=(12, 0.16 * sum(heights) + 3),
                             gridspec_kw={"height_ratios": heights})
    titles = {"D2": "D2 Puerto Rico (5 min)", "D3": "D3 Oregon (1 h)", "D4": "D4 Sitka (5 min)"}
    for ax, (ds, keys) in zip(axes, groups):
        keys = sorted(keys, key=lambda k: (k[1], order.index(k[2])))
        for i, k in enumerate(keys):
            days = np.array(sorted(cov[k]), dtype="datetime64[D]")
            if len(days) == 0:
                continue
            brk = np.flatnonzero(np.diff(days) > np.timedelta64(1, "D"))
            st = np.r_[days[0], days[brk + 1]]
            en = np.r_[days[brk], days[-1]] + np.timedelta64(1, "D")
            s = date2num(st.astype("datetime64[s]"))
            e = date2num(en.astype("datetime64[s]"))
            ax.broken_barh(list(zip(s, e - s)), (i - 0.4, 0.8), color=colors[k[2]])
        ax.set_yticks(range(len(keys)))
        ax.set_yticklabels([f"{k[1]} · {k[2]}" for k in keys], fontsize=6)
        ax.set_ylim(len(keys) - 0.5, -0.5)
        ax.xaxis_date()
        ax.set_title(titles[ds] + ": days with at least one valid (clean) sample", fontsize=9, loc="left")
        ax.grid(axis="x", alpha=0.3)
    handles = [plt.Rectangle((0, 0), 1, 1, color=colors[v]) for v in order]
    fig.legend(handles, order, loc="upper right", ncol=4, fontsize=8)
    fig.suptitle("pwp1_0 data coverage (coverage only, no values); THIRD_PARTY_SENSOR", fontsize=10, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=130)
    plt.close(fig)


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


def main():
    t0 = dt.datetime.now(dt.timezone.utc)
    OUT.mkdir(parents=True, exist_ok=True)

    hrows = [{"path": p.as_posix(), "size_bytes": p.stat().st_size, "sha256": sha256(p)}
             for p in sorted(RAW.rglob("*")) if p.is_file()]
    pd.DataFrame(hrows).to_csv(OUT / "pwp1_0_input_hashes.csv", index=False, lineterminator="\n")

    d2, fr2, tzinfo = load_d2()
    d3, fr3, d3_rain_same = load_d3()
    d4, fr4 = load_d4()
    deps = d2 + d3 + d4

    import pyarrow as pa
    import pyarrow.parquet as pq
    schema = pa.schema([("dataset", pa.string()), ("station", pa.string()), ("deployment", pa.string()),
                        ("timestamp_utc", pa.timestamp("ns", tz="UTC")), ("variable", pa.string()),
                        ("column", pa.string()), ("depth_cm", pa.float64()), ("value", pa.float64()),
                        ("value_clean", pa.float64()), ("unit", pa.string()), ("qc_flags", pa.string()),
                        ("provenance", pa.string()), ("source_file", pa.string())])
    writer = pq.ParquetWriter(OUT / "pwp1_0_long.parquet", schema, compression="zstd")
    col_rows, gaps, pairs, cov, dep_rows = [], [], [], {}, []
    n_long = 0
    for dep in deps:
        flags, clean, cr, gp, ep, bs = analyse(dep)
        col_rows += cr
        gaps += gp
        pairs += make_pairs(dep, clean, ep)
        lt = to_long(dep, flags, clean)
        assert (lt["provenance"] == PROV).all()
        n_long += len(lt)
        writer.write_table(pa.Table.from_pandas(lt, preserve_index=False).cast(schema))
        days = clean.index.floor("D")
        for c, m in dep["meta"].items():
            if m[0] in ("vwc", "suction", "pwp", "rain"):
                k = (dep["dataset"], dep["station"], m[0])
                cov.setdefault(k, set()).update(
                    days[clean[c].notna().to_numpy()].unique().tz_localize(None).to_numpy().astype("datetime64[D]").tolist())
        dep_rows.append({"dataset": dep["dataset"], "station": dep["station"], "deployment": dep["deployment"],
                         "files": "; ".join(dep["files"]), "start_utc": dep["df"].index.min(),
                         "end_utc": dep["df"].index.max(), "step": str(dep["step"]), "baro_suspect": bs,
                         "n_rows": len(dep["df"])})
        print(f"{dep['dataset']} {dep['station']} {dep['deployment']}: {len(dep['df'])} rows", flush=True)
    writer.close()

    # sensitivity only (not the primary result): D4 runs near 11.1 V, so re-check its pairs at LOW_BATT < 10.5 V
    sens = []
    for dep in d4:
        alt = dict(dep, batt_thr=10.5)
        _f, cl, _c, _g, ep, _b = analyse(alt)
        sens += [dict(r, batt_thr_V=10.5) for r in make_pairs(alt, cl, ep)]
    pd.DataFrame(sens).to_csv(OUT / "pwp1_0_sensitivity_d4_lowbatt_10p5.csv", index=False, lineterminator="\n")

    cols = pd.DataFrame(col_rows)
    cols.to_csv(OUT / "pwp1_0_column_stats.csv", index=False, lineterminator="\n")
    gdf = pd.DataFrame(gaps, columns=["dataset", "station", "deployment", "what", "gap_start_utc", "gap_end_utc"])
    gdf["gap_days"] = (gdf["gap_end_utc"] - gdf["gap_start_utc"]) / pd.Timedelta("1D")
    gdf.to_csv(OUT / "pwp1_0_gaps.csv", index=False, lineterminator="\n")
    pdf = pd.DataFrame(pairs)
    pdf.to_csv(OUT / "pwp1_0_pairs.csv", index=False, lineterminator="\n")
    deps_df = pd.DataFrame(dep_rows)
    files_df = pd.DataFrame(fr2 + fr3 + fr4)
    files_df.to_csv(OUT / "pwp1_0_files.csv", index=False, lineterminator="\n")
    coverage_plot(cov, OUT / "pwp1_0_coverage.png")

    # ---- gate
    ok = pdf["g0_pass"].isin(["yes", "conditional"])
    d2_st = sorted(pdf.loc[ok & (pdf.dataset == "D2") & (pdf.kind == "positive"), "station"].unique())
    n_elig = int((pdf["episode_eligible"] == "yes").sum())
    cond_a, cond_b = len(d2_st) >= 5, n_elig >= 3
    status = "PASS" if cond_a and cond_b else ("FAIL" if not ok.any() else "PARTIAL")
    per_ds = {ds: {"pairs": int((pdf.dataset == ds).sum()),
                   "g0_yes": int(((pdf.dataset == ds) & (pdf.g0_pass == "yes")).sum()),
                   "g0_conditional": int(((pdf.dataset == ds) & (pdf.g0_pass == "conditional")).sum()),
                   "episode_eligible": int(((pdf.dataset == ds) & (pdf.episode_eligible == "yes")).sum()),
                   "stations_with_g0_pair": sorted(pdf.loc[ok & (pdf.dataset == ds), "station"].unique()),
                   "stations_episode_eligible": sorted(pdf.loc[(pdf.dataset == ds) & (pdf.episode_eligible == "yes"), "station"].unique())}
              for ds in ("D2", "D3", "D4")}
    gate = {"milestone": "pwp1_0", "step": "PA-0", "status": status,
            "condition_a_d2_piezometer_stations_ge5": {"met": cond_a, "n": len(d2_st), "stations": d2_st},
            "condition_b_episode_eligible_ge3": {"met": cond_b, "n": n_elig},
            "per_dataset": per_ds,
            "d2_suction_pairs_g0": int((ok & (pdf.dataset == "D2") & (pdf.kind == "suction")).sum()),
            "plan_commit_sha": PLAN_SHA, "run_commit_sha": git("rev-parse", "HEAD"),
            "input_hashes_file": "results/pwp1_0/pwp1_0_input_hashes.csv",
            "d2_timezone": {k: tzinfo[k] for k in ("conclusion", "offset_h", "median_peak_hour")},
            "thresholds": {"episode_kPa": EP_THR_KPA, "episode_min_duration": "30 min (D3: 1 h)",
                           "episode_merge_gap": "6 h", "baseline": "30-day centred rolling median",
                           "g0_dz_cm": G0_DZ, "g0_valid_days": G0_DAYS, "valid_day_fraction": DAY_FRAC,
                           "suction_in_range_frac": 0.2},
            "provenance": PROV, "long_table_rows": n_long,
            "note": "Data audit only. No model, no VWC-PWP relation computed. Not an operational system."}
    write_text(OUT / "pwp1_0_gate_result.json", json.dumps(gate, indent=2, default=str) + "\n")

    import matplotlib
    import pyarrow
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {"pandas": pd.__version__, "numpy": np.__version__, "pyarrow": pyarrow.__version__,
                        "matplotlib": matplotlib.__version__},
           "run_start_utc": t0.isoformat(), "run_end_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
           "git_head": git("rev-parse", "HEAD"), "git_branch": git("branch", "--show-current"),
           "plan_commit_sha": PLAN_SHA}
    write_text(OUT / "pwp1_0_environment.json", json.dumps(env, indent=2) + "\n")
    write_text(OUT / "pwp1_0_data_card.md", data_card(deps_df, cols, gdf, files_df, pdf, tzinfo, d3_rain_same))
    write_text(OUT / "pwp1_0_d2_timezone.json", json.dumps(tzinfo, indent=2, default=str) + "\n")
    print("status", status, "| D2 stations", len(d2_st), "| eligible", n_elig)


def _fmt_depths(cols, dep_key, var):
    s = cols[(cols.dataset == dep_key[0]) & (cols.station == dep_key[1]) & (cols.deployment == dep_key[2]) & (cols.variable == var)]
    d = sorted(s["depth_cm"].tolist(), key=lambda x: (np.isnan(x), x))
    return ", ".join("?" if np.isnan(x) else f"{x:g}" for x in d) or "-"


def data_card(deps_df, cols, gdf, files_df, pdf, tzinfo, d3_rain_same):
    L = ["# pwp1_0 data card (PA-0)", "",
         "Provenance of every record: `THIRD_PARTY_SENSOR`. Times are UTC. Missing fractions are against the",
         "nominal grid between first and last timestamp of the deployment (absent rows count as missing).",
         "'clean' = after exclusion flags (RANGE, SPIKE, FLATLINE, LOW_BATT, MAINTENANCE_TIP, FREEZE).",
         "Episode counts: PWP − 30-day centred median > 0.5 kPa (base) and PWP > 0.5 kPa (abs).",
         "Full per-column numbers: `pwp1_0_column_stats.csv`; all gaps: `pwp1_0_gaps.csv`; files: `pwp1_0_files.csv`.", "",
         "D1 Quảng Đông: not re-audited here; see the existing M6/M5-E data card.", ""]
    for ds, title in (("D2", "D2 Puerto Rico (USGS 10.5066/P14VYVGF, CC0)"),
                      ("D3", "D3 Oregon, Elliott State Forest (USGS OFR 2013-1283)"),
                      ("D4", "D4 Sitka, Alaska (USGS 10.5066/P9GFA6PC)")):
        L += [f"## {title}", ""]
        if ds == "D2":
            pf = [r for r in tzinfo["per_file"] if r["peak_hour_local"] is not None]
            L += [f"**Time zone.** {tzinfo['conclusion']}. Evidence: hour of maximum mean air_temp (values in "
                  f"[−10, 45] °C, recorded clock) in {len(pf)} files with ≥ 7 days of air_temp: "
                  + ", ".join(f"{r['file'].replace('.csv','')}={r['peak_hour_local']}" for r in pf)
                  + f"; median {tzinfo['median_peak_hour']:g} h. Metadata states no time zone. The conclusion is "
                  "applied to every D2 file, including files without air_temp.", ""]
        if ds == "D3":
            L += [f"**Rain identical in every pit (NaN-aware, vs SP1):** {d3_rain_same}.", ""]
        L += ["| station | dep | start (UTC) | end (UTC) | step | VWC depths | suction depths | PWP depths | rows gaps >1 d | rain total mm | gauge res mm | BARO |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        sub = deps_df[deps_df.dataset == ds]
        for _, r in sub.iterrows():
            key = (r.dataset, r.station, r.deployment)
            files = r.files.split("; ")
            res = files_df[files_df.file.isin(files)]["rain_min_pos_mm"].dropna().unique()
            rt = cols[(cols.dataset == ds) & (cols.station == r.station) & (cols.deployment == r.deployment) & (cols.variable == "rain")]
            ng = int(((gdf.dataset == ds) & (gdf.station == r.station) & (gdf.deployment == r.deployment) & (gdf.what == "rows")).sum())
            L.append(f"| {r.station} | {r.deployment} | {r.start_utc:%Y-%m-%d %H:%M} | {r.end_utc:%Y-%m-%d %H:%M} | {r.step} | "
                     f"{_fmt_depths(cols, key, 'vwc')} | {_fmt_depths(cols, key, 'suction')} | {_fmt_depths(cols, key, 'pwp')} | "
                     f"{ng} | {rt['rain_total_mm'].sum():.0f} | {', '.join(f'{x:g}' for x in sorted(res)) or '-'} | {'yes' if r.baro_suspect else 'no'} |")
        L += ["", "Missing fraction (raw → clean, min–max over columns) and flag counts per deployment:", "",
              "| station | dep | vwc | suction | pwp | rain | flags (all columns) |", "|---|---|---|---|---|---|---|"]
        for _, r in sub.iterrows():
            c = cols[(cols.dataset == ds) & (cols.station == r.station) & (cols.deployment == r.deployment)]
            cells = []
            for var in ("vwc", "suction", "pwp", "rain"):
                v = c[c.variable == var]
                cells.append("-" if v.empty else f"{v.missing_raw.min():.2f}–{v.missing_raw.max():.2f} → {v.missing_clean.min():.2f}–{v.missing_clean.max():.2f}")
            fl = ", ".join(f"{f} {int(c[f'n_{f}'].sum())}" for f in FLAGS if c[f"n_{f}"].sum() > 0) or "none"
            L.append(f"| {r.station} | {r.deployment} | " + " | ".join(cells) + f" | {fl} |")
        L += ["", "PWP columns (kPa): clean median, baseline median, episodes base/abs, baro r (n dry samples):", "",
              "| station | dep | column | depth | clean median | baseline median | episodes base | episodes abs | baro r (n) |",
              "|---|---|---|---|---|---|---|---|---|"]
        p = cols[(cols.dataset == ds) & (cols.variable == "pwp")]
        for _, r in p.iterrows():
            br = "-" if np.isnan(r.get("baro_r", np.nan)) else f"{r.baro_r:.2f} ({int(r.baro_n_dry)})"
            L.append(f"| {r.station} | {r.deployment} | {r.column} | {'?' if np.isnan(r.depth_cm) else f'{r.depth_cm:g}'} | "
                     f"{r.median_clean:.2f} | {r.baseline_median:.2f} | {int(r.n_pos_episodes)} | {int(r.n_pos_episodes_abs)} | {br} |")
        g = gdf[(gdf.dataset == ds)].sort_values("gap_days", ascending=False)
        L += ["", "Longest gaps > 1 day (rows = timestamps absent; column = no clean value), top 12:", ""]
        for _, r in g.head(12).iterrows():
            L.append(f"- {r.station} {r.deployment} {r.what}: {r.gap_start_utc:%Y-%m-%d %H:%M} → {r.gap_end_utc:%Y-%m-%d %H:%M} ({r.gap_days:.1f} d)")
        L.append("")
        if ds == "D2":
            L += ["Per-file notes (piezometer column used, PWP median in kPa per file = offset at installation, "
                  "duplicate rows dropped / differing from the kept row):", ""]
            for _, r in files_df[files_df.dataset == "D2"].iterrows():
                med = ", ".join(f"{k} {v:.2f}" for k, v in r.pwp_median_kPa.items())
                extra = f"; dropped piezometer columns: {r.piez_dropped}" if r.piez_dropped else ""
                bad = f"; non-numeric values {r.n_bad_values}" if r.n_bad_values else ""
                ph = ""
                if pd.notna(r.air_phase_h_pre_20230821) or pd.notna(r.air_phase_h_post_20230821):
                    ph = f"; air_temp 24 h phase pre/post 2023-08-21: {r.air_phase_h_pre_20230821}/{r.air_phase_h_post_20230821} h"
                bk = f"; clock back-steps: {r.clock_backsteps}" if r.clock_backsteps else ""
                L.append(f"- `{r.file}`: {r.first_ts_local:%Y-%m-%d %H:%M} → {r.last_ts_local:%Y-%m-%d %H:%M} (recorded clock), "
                         f"{r.rows} rows; PWP {r.piez_used} median {med or '-'}; duplicates dropped {r.dup_rows_dropped} "
                         f"(differing {r.dup_rows_differing}){extra}{bad}{bk}{ph}; rain tips: {r.rain_tip_periods}")
            L.append("")
    L += ["## Notes carried from the source documentation", "",
          "- D2: piezometer (Geokon 4500AL-70kPa) measures *total fluid pressure* at the maximum excavation depth, "
          "zeroed at installation; that depth is not in the metadata, so every D2 piezometer pair has `dz_unknown`. "
          "Atmospheric pressure was measured by a second Geokon piezometer or a CS106 barometer (metadata). "
          "Teros 21 accuracy holds from −100 to −5 kPa only; values in (−5, 0] carry `NEAR_LIMIT`.",
          "- D3: README says the data were processed but faulty-instrument errors remain, described in OFR 2013-1283, "
          "which is not in the zip and could not be retrieved (pubs.usgs.gov returned HTTP 403). Whether the "
          "`porePressure_*` sensors are tensiometers or piezometers is therefore **not confirmed**. Hourly step, not resampled.",
          "- D4: the readme gives the SP2 shallow VWC at 25 cm while the column says 20 cm; the column name is used. "
          "`mp_sp1_25cm` sits at the MPS-6 limit (−9 kPa) almost all the time (`AT_LIMIT`), not used for the suction branch. "
          "Pore pressure by vibrating-wire piezometers (Campbell CS-451, readme). Rain gauge 0.2 mm/tip (readme). "
          "Gauge-cleaning tips on 2020-10-29 and 2023-03-01 are `MAINTENANCE_TIP`.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    main()
