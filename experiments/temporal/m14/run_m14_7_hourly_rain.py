"""m14_7: does the AI still beat WSR when the rain within the day is real (IMERG 30 min) instead of the day spread evenly?

Plan: artifacts/decisions/m14_7_plan.md; deviations: artifacts/decisions/m14_7_deviations.md. Only the shape of the rain
within a UTC day changes; the daily totals are those of m14_5 / m14_6. Imported, not copied: m14_2 (tasks, execute,
run_hydrus2, season_axis), m14_3 (make_node, truth_cells, cell_metrics), m14_4 (paired), m14_5 (run_rows, features,
duplicate, fit_hgb, choose_tau, causality_check, Models) and m14_6 (Scorer6, make_alarms, Strata, metrics, bootstrap,
pick, branch_verdict, fit_new). New: hourly rain, hourly task inputs / node rain / R72, the checkpoint of plan 6a.
Provenance: HYDRUS h, theta, FS: SIMULATED; node series SIMULATED_SENSOR (noise ranges THIRD_PARTY_SENSOR); IMERG
HISTORICAL_REMOTE_SENSING; AI probabilities are model output.
The truth is FS < 1 of a model, not a real landslide. Experimental prototype; no operational claim.

Stages (run from the repo root, in this order; a stage that was stopped goes on with the same command):
    python experiments/temporal/m14/run_m14_7_hourly_rain.py rain | extend | count | dev | train | select | confirm | report | mirror
"""
import argparse
import hashlib
import importlib.util
import json
import logging
import os
import platform
import shutil
import sys
import time
import urllib.request
import warnings
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HERE = os.path.dirname(os.path.abspath(__file__))
M6 = load_module(os.path.join(HERE, "run_m14_6_confirm.py"), "run_m14_6_confirm")  # its OUT stays results/m14_6: only
M5A, M5, M4, M3, M2, M1 = M6.M5A, M6.M5, M6.M4, M6.M3, M6.M2, M6.M1  # functions that write no file are used
sha256, jdump, git, log = M5.sha256, M5.jdump, M5.git, M5.log

OUT, DATA, P = "results/m14_7", "data/m14_7", "m14_7_"
PLAN = "artifacts/decisions/m14_7_plan.md"
DEV = "artifacts/decisions/m14_7_deviations.md"
CODE = [os.path.join(HERE, f) for f in ("run_m14_7_hourly_rain.py", "run_m14_6_confirm.py", "run_m14_5a_alarm_time.py",
                                        "run_m14_5_ai_fs.py", "run_m14_4_sensor_depth.py",
                                        "run_m14_3_detector_truth.py", "run_m14_2_slope_fs.py", "run_m14_1_hydrus.py")]
BPH, K_NODES, CELL, WSR, TAU, FEATURES, TOL = M5.BPH, M5.K_NODES, M5.CELL, M5.WSR, M5.TAU, M5.FEATURES, M5.TOL
DOMAIN, SITES, SOILS = M5.DOMAIN, M5.SITES, M2.SOILS
# plan sections 1, 2
YEARS = tuple(range(2001, 2026))
SPLIT_YEARS = {"TRAIN": M5.TRAIN_YEARS, "SELECT": M5.SELECT_YEARS, "EVAL": M5.EVAL_YEARS, "CONFIRM": M6.CONFIRM_YEARS}
MONTHS = tuple(range(4, 11))
EE_COLLECTION, EE_PROJECT, EE_WORKERS, EE_TRIES, EE_TIMEOUT_S = ("NASA/GPM_L3/IMERG_V07", "annular-text-470908-b6", 4, 6,
                                                                 600)
R1_TOL_MM, R1_SHARE, FALLBACK_MAX, BAD_RUNS_MAX, MIN_POSITIVES = 0.05, 0.99, 0.02, 0.05, 50
T_ATM_EPS = 1e-9  # day, added to the records inside a day (deviation D2)
G2_TOL, G1_TOL = 1e-6, 1e-9
G2_CONFIRM = "TT_ROSETTA3_Ks1_B2p_150_ET0_2001"
# plan section 3
MODELS = {"H7": M5.SEEDS, "R7": (17,)}
DFA_CI_MAX, L1_MAX, CI_BRANCH = 0.4, 3 / 24, (1.25, 98.75)
COUNTS = ["n_ep", "n_det", "n_false", "n_days", "n_early6", "n_early12", "n_early24"]
STATEMENT = "Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật."


# ----------------------------------------------------------------------------- files, log, gates
def set_out(out, data=None):
    global OUT, DATA
    OUT, DATA = out, data or DATA
    os.makedirs(OUT, exist_ok=True)
    M5.SEQ.update(n=None, path=os.path.join(OUT, P + "run_log.txt"))  # M5.OUT stays results/m14_5 (read only)
    cut_torn_line(M5.SEQ["path"])


def cut_torn_line(p):
    """Drop a last line without newline (power cut while appending)."""
    if os.path.exists(p):
        with open(p, "r+b") as f:
            f.truncate(f.read().rfind(b"\n") + 1)


def path(name):
    return os.path.join(OUT, P + name)


def write_json(name, obj):
    M1.write_text(path(name), jdump(obj, indent=2) + "\n")


def read_json(name):
    with open(path(name), encoding="utf-8") as f:
        return json.load(f)


def update_json(name, key, value):
    d = read_json(name) if os.path.exists(path(name)) else {}
    d[key] = value
    write_json(name, d)


def write_csv(df, name):
    df.to_csv(path(name), index=False, lineterminator="\n")


def write_parquet(df, p):
    df.to_parquet(p + ".part", index=False)
    os.replace(p + ".part", p)


def set_gate(gid, ok, observed):
    d = read_json("gate_result.json") if os.path.exists(path("gate_result.json")) else {"task": "m14_7", "gates": {}}
    d["gates"][gid] = {"gate_id": gid, "status": "PASS" if ok else "FAIL", "observed": observed}
    write_json("gate_result.json", d)
    log(f"{gid} {'PASS' if ok else 'FAIL'}: {jdump(observed)[:1500]}")
    if not ok:
        raise SystemExit(f"{gid} FAIL: stop, record a deviation, commit, report (plan section 6)")


def require(*names):
    miss = [n for n in names if not os.path.exists(path(n))]
    if miss:
        raise SystemExit(f"previous stage output missing: {miss}")


def require_gates(*gids):
    g = read_json("gate_result.json")["gates"] if os.path.exists(path("gate_result.json")) else {}
    bad = [x for x in gids if g.get(x, {}).get("status") != "PASS"]
    if bad:
        raise SystemExit(f"gates not PASS: {bad}")


def sha_lf(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


# ----------------------------------------------------------------------------- checkpoint (plan section 6a)
class Checkpoint:
    """Units of one stage in <out>/m14_7_checkpoint.jsonl. A unit is done when each of its files exists with the SHA256
    of its line. The first line of a stage is the config lock; another lock stops the stage."""

    def __init__(self, out, stage, lock, total):
        self.file, self.out, self.stage, self.total = os.path.join(out, P + "checkpoint.jsonl"), out, stage, total
        lines = [x for x in self.read() if x["stage"] == stage]
        old = next((x["lock"] for x in lines if x["type"] == "lock"), None)
        if old is None:
            self.append({"type": "lock", "lock": lock})
        elif old != lock:
            diff = sorted(k for k in {**old, **lock} if old.get(k) != lock.get(k))
            raise SystemExit(f"{stage}: config lock differs in {diff}; stop (plan 6a: deviation, then delete the "
                             f"checkpoint of this stage and run it from the start)")
        self.finished = any(x["type"] == "stage_done" for x in lines)
        self.units = {x["unit"]: x for x in lines if x["type"] == "unit"}
        for u, x in list(self.units.items()):
            if not all(os.path.exists(os.path.join(out, f)) and sha256(os.path.join(out, f)) == s
                       for f, s in x["files"].items()):
                del self.units[u]
        n = 1 + sum(x["type"] == "start" for x in lines)
        self.append({"type": "start", "launch": n, "units_done": len(self.units), "total": total})
        print(f"{stage}: launch {n}, {len(self.units)}/{total} units already done", flush=True)

    def read(self):
        """Lines of the file; a torn last line (power cut while appending) is cut off."""
        if not os.path.exists(self.file):
            return []
        cut_torn_line(self.file)
        with open(self.file, encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def append(self, d):
        seq = log(f"checkpoint {self.stage} {d['type']} {d.get('unit', '')}".rstrip())
        with open(self.file, "a", encoding="utf-8", newline="\n") as f:
            f.write(jdump({"type": d["type"], "stage": self.stage, "seq": seq, **d}) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def done(self, unit):
        return unit in self.units

    def save(self, unit, files, **extra):
        """files: {path under out: writer(path)}; every file goes through .part and os.replace, then the line."""
        shas = {}
        for rel, write in files.items():
            p = os.path.join(self.out, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if os.path.exists(p + ".part"):
                os.remove(p + ".part")
            write(p + ".part")
            os.replace(p + ".part", p)
            shas[rel] = sha256(p)
        self.append({"type": "unit", "unit": unit, "files": shas, **extra})
        self.units[unit] = {"unit": unit, "files": shas, **extra}
        print(f"{self.stage}: {len(self.units)}/{self.total} units done", flush=True)

    def require_all(self):
        """Before any summary of the stage."""
        if len(self.units) != self.total:
            raise SystemExit(f"{self.stage}: {self.total - len(self.units)} units missing")

    def stage_done(self):
        self.require_all()
        self.append({"type": "stage_done"})


def open_stage(stage, total, inputs=()):
    """Checkpoint of a stage with the config lock: script and imported scripts, plan, main input files."""
    lock = {os.path.basename(p): sha_lf(p) for p in CODE}
    lock["plan"] = sha_lf(PLAN)
    lock |= {p.replace("\\", "/"): sha256(p) for p in inputs}
    cp = Checkpoint(OUT, stage, lock, total)
    if cp.finished:
        raise SystemExit(f"{stage} is already done: one official run")
    return cp


# ----------------------------------------------------------------------------- rain (plan section 1)
def daily_rain():
    """Daily rain used by m14_5 / m14_6: MCC 2010-2023 the frozen YenBai_001 files (m14_2 D17), TT 2010-2023 m14_5 and
    m14_2 files, other years data/m14_6."""
    old = {"TT": M5.load_tt(), "MCC": M3.rain_mod.load_gpm(M3.SITE_YB)}
    new = M6.load_confirm_gpm()
    out = {}
    for s in SITES:
        g = pd.concat([old[s], new[s]]).sort_index()
        assert g.index.is_unique
        out[s] = g
    return out


def hours_from_imerg(slots, year):
    """slots: Series mm/h indexed by the UTC start of the 30-min image -> hourly mm of 1 April - 31 October."""
    a, b = pd.Timestamp(year, *M1.SPIN_START), pd.Timestamp(year, *M1.SEASON_END) + pd.Timedelta(days=1)
    h = slots.loc[a:b - pd.Timedelta(minutes=1)].fillna(0.0) * 0.5
    h = h.groupby(h.index.floor("h")).sum()
    return h.reindex(pd.date_range(a, b, freq="h", inclusive="left"), fill_value=0.0).to_numpy()


def scale_to_daily(hours, daily):
    """Plan section 1: D(d) x s_h(d), s_h = hour / IMERG day total; D(d) > 0 with an IMERG total of 0 is spread evenly.
    Returns (hourly mm, mask of the evenly spread days)."""
    h, d = hours.reshape(-1, 24), np.asarray(daily, dtype=float)
    tot = h.sum(1)
    even = (d > 0) & (tot <= 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = d[:, None] * h / tot[:, None]
    out[even] = (d / 24.0)[even, None]
    out[d == 0] = 0.0
    return out.ravel(), even


def imerg_month(ee, lat, lon, y, m):
    """One row per 30-min image of the month: UTC start, mean mm/h over the 15 km buffer (crawl of m12_11 without the
    daily sum)."""
    roi = ee.Geometry.Point([lon, lat]).buffer(15000)
    a = f"{y}-{m:02d}-01"
    b = f"{y + (m == 12)}-{m % 12 + 1:02d}-01"
    col = ee.ImageCollection(EE_COLLECTION).filterBounds(roi).filterDate(a, b).select("precipitation")

    def feat(im):
        # crs: the grid of crawl's daily sum image (EPSG:4326), not the native IMERG grid (D12, D13)
        r = im.reduceRegion(reducer=ee.Reducer.mean(), geometry=roi, crs="EPSG:4326", scale=11132, maxPixels=1e13)
        return ee.Feature(None, {"t_ms": im.date().millis(), "mm_h": r.get("precipitation")})

    fc = ee.FeatureCollection(col.map(feat))
    for i in range(EE_TRIES):
        try:
            url = fc.getDownloadURL(filetype="csv", selectors=["t_ms", "mm_h"])
            with urllib.request.urlopen(url, timeout=EE_TIMEOUT_S) as r:
                d = pd.read_csv(r)
            break
        except Exception as e:  # transient Earth Engine or network error
            print(f"{y}-{m:02d} attempt {i + 1} failed: {str(e)[:150]}", flush=True)
            time.sleep(10 * (i + 1))
    else:
        raise SystemExit(f"IMERG {y}-{m:02d}: not downloaded after {EE_TRIES} attempts; run the same command again")
    t = pd.to_datetime(d["t_ms"].astype("int64"), unit="ms")
    d = pd.DataFrame({"time_utc": t.astype("datetime64[ms]"), "mm_h": d["mm_h"].astype(float)})
    d = d.sort_values("time_utc").reset_index(drop=True)
    assert d["time_utc"].is_unique and (d["time_utc"].dt.month == m).all() and (d["time_utc"].dt.minute % 30 == 0).all()
    return d


def stage_rain():
    sites = os.path.join(M3.M142, "m14_2_sites.csv")
    centre = pd.read_csv(sites).set_index("site")
    units = [(s, y, m) for s in SITES for y in YEARS for m in MONTHS]
    cp = open_stage("rain", len(units), [sites])
    todo = [u for u in units if not cp.done("{}_{}_{:02d}".format(*u))]
    if todo:
        import ee
        ee.Initialize(project=EE_PROJECT)
        ee.data.setDeadline(EE_TIMEOUT_S * 1000)
        ex = ThreadPoolExecutor(max_workers=EE_WORKERS)
        futs = {ex.submit(imerg_month, ee, float(centre.loc[s, "center_lat"]), float(centre.loc[s, "center_lon"]), y,
                          m): (s, y, m) for s, y, m in todo}
        try:
            for f in as_completed(futs):
                s, y, m = futs[f]
                u = f"{s}_{y}_{m:02d}"
                d = f.result()
                rel = os.path.relpath(os.path.join(DATA, "chunks", u + ".parquet"), OUT)
                cp.save(u, {rel: lambda p, d=d: d.to_parquet(p, index=False)}, n_images=len(d))
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
    cp.require_all()
    daily, imerg, sha = daily_rain(), {}, {}
    for s in SITES:
        g = pd.concat([pd.read_parquet(os.path.join(DATA, "chunks", f"{s}_{y}_{m:02d}.parquet"))
                       for y in YEARS for m in MONTHS], ignore_index=True)
        p = os.path.join(DATA, f"imerg30_{s}.parquet")
        write_parquet(g.assign(site=s, provenance=M5.PROV_RAIN), p)
        imerg[s], sha[s] = g.set_index("time_utc")["mm_h"], {"path": p, "sha256": sha256(p), "rows": len(g)}
    rows, r1, n_img, fb, mcc = [], defaultdict(list), {}, defaultdict(lambda: [0, 0]), []
    for s in SITES:
        for y in YEARS:
            a = pd.Timestamp(y, *M1.SPIN_START)
            days = pd.date_range(a, pd.Timestamp(y, *M1.SEASON_END), freq="D")
            slot = imerg[s].loc[f"{y}-04-01":f"{y}-10-31 23:59"]
            n_img[f"{s}_{y}"] = {"n_images": len(slot), "expected": 48 * len(days), "n_nan": int(slot.isna().sum())}
            hours = hours_from_imerg(imerg[s], y)
            d, raw = M1.season_rain(daily[s], y).to_numpy(), daily[s]["rainfall_mm"].loc[days].to_numpy()
            out, even = scale_to_daily(hours, d)
            assert np.allclose(out.reshape(-1, 24).sum(1), d, atol=1e-9, rtol=0)
            split = next(k for k, v in SPLIT_YEARS.items() if y in v)
            fb[split][0] += int(even.sum())
            fb[split][1] += int((d > 0).sum())
            tot = hours.reshape(-1, 24).sum(1)
            if s == "MCC" and split != "CONFIRM":
                mcc += [(str(t.date()), float(x), float(z), float(w)) for t, x, z, w in zip(days, tot, d, raw)
                        if abs(x - z) > R1_TOL_MM]
            else:
                r1[f"{s} {'CONFIRM' if split == 'CONFIRM' else '2010-2023'}"] += np.abs(tot - raw).tolist()
            rows.append(pd.DataFrame({"site": s, "year": y, "hour": np.arange(len(out)), "rain_mm": out,
                                      "imerg_mm": hours, "spread_evenly": np.repeat(even, 24)}))
    write_parquet(pd.concat(rows, ignore_index=True).assign(provenance=M5.PROV_RAIN), path("rain_hourly.parquet"))
    share = {k: {"n_days": len(v), "share_within_tol": float(np.mean(np.array(v) <= R1_TOL_MM)),
                 "max_abs_diff_mm": float(np.max(v))} for k, v in r1.items()}
    pooled = float(np.mean(np.concatenate([np.array(v) for v in r1.values()]) <= R1_TOL_MM))
    fall = {k: {"n_even": a, "n_rain_days": b, "share": a / b} for k, (a, b) in fb.items()}
    bad_img = {k: v for k, v in n_img.items() if v["n_images"] != v["expected"] or v["n_nan"]}
    update_json("experiment_config.json", "rain", {
        "plan": {PLAN: sha_lf(PLAN)}, "imerg30": sha, "rain_hourly": {"path": path("rain_hourly.parquet"), "sha256": sha256(
            path("rain_hourly.parquet"))}, "collection": EE_COLLECTION, "buffer_m": 15000, "scale_m": 11132,
        "site_years_with_missing_or_nan_images": bad_img,
        "mcc_2010_2023_days_imerg_differs_from_D": {"n": len(mcc), "n_days": 214 * 14, "max_abs_mm": max(
            (abs(x - z) for _, x, z, _ in mcc), default=0.0), "n_raw_daily_differs": sum(abs(x - w) > R1_TOL_MM for _, x, _, w
                                                                                       in mcc), "days": mcc}})
    set_gate("R1_RAIN", pooled >= R1_SHARE and all(v["share"] <= FALLBACK_MAX for v in fall.values()), {
        "new_downloads_daily_match": {"tol_mm": R1_TOL_MM, "pooled_share": pooled, "by_file": share},
        "even_fallback_days": fall, "mcc_2010_2023_days_differ_gt_tol": len(mcc),
        "site_years_with_missing_or_nan_images": bad_img})
    cp.stage_done()
    log("rain done")


def context7():
    """m14_5 context with the daily files of all years and the hourly rain of m14_7 (ctx['hourly'])."""
    ctx = M5.context()
    ctx["gpm"] = daily_rain()
    d = pd.read_parquet(path("rain_hourly.parquet"), columns=["site", "year", "hour", "rain_mm"])
    ctx["hourly"] = {k: g.sort_values("hour")["rain_mm"].to_numpy() for k, g in d.groupby(["site", "year"])}
    return ctx


# ----------------------------------------------------------------------------- hourly versions, active when ctx / rain
# carry "hourly"; the m14_5 code path (gate G1) is untouched without it
_task_inputs, _run_rain, _node_series = M2.task_inputs, M5.run_rain, M5.node_series


def task_inputs_hourly(t, rain):
    """m14_2 task_inputs with hourly atmospheric records (the R-ID form): t_atm = hour / 24 day, Prec in cm/day."""
    a = _task_inputs(t, rain["daily"])
    h = rain["hourly"][(t["site"], t["year"])]
    k = np.arange(1, len(h) + 1)
    assert len(h) == a["n_hours"]
    return {**a, "t_atm": k / 24.0 + np.where(k % 24 == 0, 0.0, T_ATM_EPS), "prec": h * 24.0 / 10.0, "expected": h * 24.0}


def rain72_hourly(t, n_hours, ctx):
    """Hourly rain of the run and R72 per hour (m14_4 rain72 with the hourly series)."""
    h = ctx["hourly"][(t["site"], int(t["year"]))]
    cs = np.r_[0.0, np.cumsum(h)]
    k = np.arange(len(h))
    return h[:n_hours], (cs[k + 1] - cs[np.maximum(0, k + 1 - M4.R_H)])[:n_hours]


def node_series_hourly(t, o, ctx, n_nodes=K_NODES, noiseless=True):
    """m14_5 node_series with rain_bins = hourly rain / 6; same seeds."""
    th = o[M3.DEPTH_COLS].to_numpy()
    out = [{"mode": "noiseless", "k": -1, "seed": -1, "X": np.repeat(100.0 * th, BPH, axis=0)}] if noiseless else []
    rain_bins = np.repeat(ctx["hourly"][(t["site"], int(t["year"]))] / BPH, BPH)
    n_full = len(rain_bins)
    lh = M3.local_hour(n_full)
    for k in range(n_nodes):
        seed = M5.node_seed(t, k)
        X, _ = M3.make_node(seed, k, th, rain_bins, lh, ctx["sim"], n_full)
        out.append({"mode": "measured", "k": k, "seed": seed, "X": X})
    return out


M2.task_inputs = lambda t, g: task_inputs_hourly(t, g) if "hourly" in g else _task_inputs(t, g)
M5.run_rain = lambda t, n, ctx: rain72_hourly(t, n, ctx) if "hourly" in ctx else _run_rain(t, n, ctx)
M5.node_series = lambda t, o, ctx, n_nodes=K_NODES, noiseless=True: (
    node_series_hourly if "hourly" in ctx else _node_series)(t, o, ctx, n_nodes, noiseless)


# ----------------------------------------------------------------------------- extend (plan section 2)
def all_tasks():
    """450 runs in the fixed order (site, year, soil, column); r = the position that gave the node seeds in m14_5
    (TRAIN), m14_3 (SELECT, EVAL) and m14_6 (CONFIRM)."""
    old, M1.YEARS = M1.YEARS, list(YEARS)
    try:
        tl = M2.tasks("official", SITES)
    finally:
        M1.YEARS = old
    tl = [t for t in tl if t["exp"] == "R_GPM" and t["column"] in DOMAIN]
    r = {}
    for split, years in SPLIT_YEARS.items():
        if split in ("SELECT", "EVAL"):
            x = M5.eval_runs(split)
            r |= dict(zip(x["name"], x["r"]))
        else:
            f = (M5.train_tasks if split == "TRAIN" else lambda: M6.confirm_tasks(years))
            r |= {t["name"]: t["r"] for t in f()}
    for t in tl:
        t["split"], t["r"] = next(k for k, v in SPLIT_YEARS.items() if t["year"] in v), int(r[t["name"]])
    tl.sort(key=lambda t: (SITES.index(t["site"]), t["year"], SOILS.index(t["soil"]), DOMAIN.index(t["column"])))
    assert len(tl) == 450
    return tl


def check_hashes():
    """m14_6 G1 inputs (m14_2 - m14_5), the m14_6 files (the two changed by the m14_6 follow-up excepted, D8), daily GPM."""
    out = {k: v["match"] for k, v in M6.check_hashes().items()}
    for f, v in json.load(open("artifacts/results/m14_6/m14_6_mirror_manifest.json", encoding="utf-8"))["files"].items():
        if f not in ("m14_6_report.md", "m14_6_posthoc_start_hour.csv"):
            out[f"m14_6/{f}"] = sha256(os.path.join("results/m14_6", f)) == v["sha256"]
    c6 = json.load(open("results/m14_6/m14_6_experiment_config.json", encoding="utf-8"))["extend"]["rain"]
    out |= {v["path"]: sha256(v["path"]) == v["sha256"] for v in c6.values()}
    c5 = json.load(open("results/m14_5/m14_5_experiment_config.json", encoding="utf-8"))["extend"]["rain"]["TT"]
    out["data/m14_5/gpm_TT.csv"] = sha256(M5.TT_GPM) == c5["sha256"]
    g2 = jdump(json.load(open("results/m14_2/m14_2_gate_result.json", encoding="utf-8")))
    out["data/m14_2/gpm_TT.csv"] = sha256(M2.gpm_path("TT")) in g2
    return out


def stage_extend(exe):
    require("rain_hourly.parquet")
    require_gates("R1_RAIN")
    sha = check_hashes()
    bad = [k for k, v in sha.items() if not v]
    if bad:
        raise SystemExit(f"input SHA256 mismatch: {bad}")
    ctx = context7()
    rain = {"daily": ctx["gpm"], "hourly": ctx["hourly"]}
    uniform = {"daily": ctx["gpm"], "hourly": {
        (s, y): np.repeat(M1.season_rain(ctx["gpm"][s], y).to_numpy() / 24.0, 24) for s in SITES for y in YEARS}}
    tl = all_tasks()
    g2 = [{**next(t for t in tl if t["name"] == n), "name": "G2_" + n} for n in (M5.G2_RUN, G2_CONFIRM)]
    units = [(t, uniform) for t in g2] + [(t, rain) for t in tl]
    cp = open_stage("extend", len(units), [path("rain_hourly.parquet"), M2.VG, exe])
    logging.disable(logging.INFO)  # phydrus prints one line per file
    root = os.path.abspath(os.path.join(OUT, "hydrus_ws"))
    shutil.rmtree(root, ignore_errors=True)  # unfinished runs of an earlier launch
    ws = os.path.join(root, str(os.getpid()))
    os.makedirs(ws, exist_ok=True)

    def work(t, g):
        row, o = M2.execute(exe, ws, t, g, ctx["vgd"])
        shutil.rmtree(os.path.join(ws, t["name"]), ignore_errors=True)
        return row, o

    todo = [(t, g) for t, g in units if not cp.done(t["name"])]
    ex = ThreadPoolExecutor(max_workers=M5.N_WORKERS)
    futs = {ex.submit(work, t, g): t["name"] for t, g in todo}
    try:
        for f in as_completed(futs):
            row, o = f.result()
            o = pd.DataFrame({"time": pd.Series(dtype=float)}) if o is None else o
            cp.save(futs[f], {f"hydrus/{futs[f]}.parquet": lambda p, o=o: o.to_parquet(p, index=False)}, row=row)
    finally:
        ex.shutdown(wait=True, cancel_futures=True)
    shutil.rmtree(root, ignore_errors=True)
    cp.require_all()
    rs = pd.DataFrame([cp.units[t["name"]]["row"] for t in tl])
    rs["role"] = "domain"
    write_csv(rs, "run_status.csv")
    for split, g in rs[rs["usable"]].groupby("split"):
        write_parquet(pd.concat([pd.read_parquet(os.path.join(OUT, "hydrus", n + ".parquet")).assign(run=n)
                                 for n in g["name"]], ignore_index=True).assign(provenance=M5.PROV_MODEL),
                      path(f"hydrus_obs_{split.lower()}.parquet"))
    rep = {}
    for t in g2:
        n = t["name"][3:]
        src = ("results/m14_6/m14_6_hydrus_obs_confirm.parquet" if t["split"] == "CONFIRM" else
               os.path.join(M3.M142, "m14_2_hydrus_obs.parquet"))
        ref = pd.read_parquet(src, filters=[("run", "==", n)])
        new = pd.read_parquet(os.path.join(OUT, "hydrus", t["name"] + ".parquet"))
        cols = [c for c in ["time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM] if ref[c].notna().any()]
        d = np.abs(new[cols].to_numpy(float) - ref[cols].to_numpy(float)) if len(new) == len(ref) else np.array([np.inf])
        rep[n] = {"rows": [len(ref), len(new)], "columns": len(cols), "max_abs_diff": float(np.nanmax(d)),
                  "nan_pattern_equal": bool(len(new) == len(ref) and (new[cols].isna() == ref[cols].isna().to_numpy())
                                            .to_numpy().all())}
    g3 = M2.gate_g3(rs.to_dict("records"))
    bad = {s: g.loc[~g["usable"], "name"].tolist() for s, g in rs.groupby("split")}
    share = {s: len(v) / int((rs["split"] == s).sum()) for s, v in bad.items()}
    update_json("experiment_config.json", "extend", {
        "n_runs": len(tl), "order": "site, year, soil, column", "t_atm_eps_day": T_ATM_EPS, "hydrus": {
            "exe_sha256": sha256(exe), "workers": M5.N_WORKERS}, "inputs_sha256_ok": f"{len(sha)}/{len(sha)}",
        "status_by_split": {s: g["status"].value_counts().to_dict() for s, g in rs.groupby("split")},
        "unusable": bad, "saturated": rs.loc[rs["status"] == "SATURATED", ["name", "sat_start_time_day"]].to_dict("records")})
    set_gate("G2_HYDRUS", all(v["max_abs_diff"] <= G2_TOL and v["nan_pattern_equal"] for v in rep.values())
             and g3["status"] == "PASS" and all(v <= BAD_RUNS_MAX for v in share.values()), {
        "reproduce_with_even_rain": {"tol": G2_TOL, **rep}, "balance_rain_m14_2_G3": g3["observed"],
        "balance_status": g3["status"], "status": rs["status"].value_counts().to_dict(),
        "unusable_share_by_split": share, "unusable": bad})
    cp.stage_done()
    log("extend done")


def runs_of(split):
    rs = pd.read_csv(path("run_status.csv"))
    rs["year"] = rs["year"].astype(int)
    return rs[(rs["split"] == split) & rs["usable"]].reset_index(drop=True)


def obs_of(split, names=None):
    cols = ["run", "time"] + [f"{v}_{d}" for v in ("h", "theta") for d in M2.OBS_CM]
    ob = pd.read_parquet(path(f"hydrus_obs_{split.lower()}.parquet"), columns=cols,
                         filters=None if names is None else [("run", "in", list(names))])
    return {n: g.drop(columns="run").reset_index(drop=True) for n, g in ob.groupby("run", sort=False)}


# ----------------------------------------------------------------------------- count
def stage_count():
    require("run_status.csv")
    require_gates("G2_HYDRUS")
    log("count start (truth only, no detector)")
    ctx, res = context7(), {}
    for split in ("TRAIN", "CONFIRM"):
        rs, obs, rows = runs_of(split), obs_of(split), []
        for t in rs.to_dict("records"):
            cells, local, _ = M5.run_truth(t, obs[t["name"]], ctx)
            rows += [{"run": t["name"], **dict(zip(CELL, c["key"])), "site": t["site"], "year": t["year"],
                      "t_fs_hour": int(j), "t_fs_local_date": str(local[j].date())} for c in cells for j in c["k"]]
        ep = pd.DataFrame(rows, columns=["run"] + CELL + ["site", "year", "t_fs_hour", "t_fs_local_date"])
        res[split] = {"n_runs": len(rs), "n_cell_episodes": len(ep), "min_required": MIN_POSITIVES,
                      "n_distinct_rain_events_site_x_local_date": len(ep[["site", "t_fs_local_date"]].drop_duplicates()),
                      "n_cells_with_episode": len(ep[CELL].drop_duplicates()), "by_site": ep.groupby("site").size().to_dict(),
                      "by_soil_column": ep.groupby(["soil", "column"]).size().rename("n").reset_index().to_dict("records"),
                      "by_year": {str(k): int(v) for k, v in ep.groupby("year").size().items()}}
        write_csv(ep, f"{split.lower()}_episodes_truth.csv")
    ok = all(v["n_cell_episodes"] >= MIN_POSITIVES for v in res.values())
    write_json("counts.json", {**res, "status": "OK" if ok else "INSUFFICIENT_POSITIVES"})
    log(f"danger episodes by cell: {jdump({k: v['n_cell_episodes'] for k, v in res.items()})}")
    if not ok:
        write_json("verdict.json", {"verdict": "INSUFFICIENT_POSITIVES", "counts": res, "statement": STATEMENT})
        raise SystemExit("INSUFFICIENT_POSITIVES: stop (plan section 2)")
    log("count done")


# ----------------------------------------------------------------------------- models, scoring of one run
class Models7:
    """m14_7 models of m14_7_model_manifest.json and, as H5, the frozen m14_5 HGB."""

    def __init__(self, new=True, h5=True):
        import joblib
        self.m = {}
        if h5:
            self.m["H5"] = M5.Models().m["HGB"]
        for n, v in (read_json("model_manifest.json")["models"] if new else {}).items():
            for f in v["files"]:
                if sha256(os.path.join(OUT, f["path"])) != f["sha256"]:
                    raise SystemExit(f"model file SHA256 mismatch: {f['path']}")
            self.m[n] = [joblib.load(os.path.join(OUT, f["path"])) for f in v["files"]]

    def check_names(self):
        return {n: all(list(m.feature_names_in_) == FEATURES for m in fs) for n, fs in self.m.items()}

    def predict(self, F, names):
        return {n: np.mean([m.predict_proba(F[FEATURES])[:, 1] for m in self.m[n]], axis=0) for n in names}


def score_run(t, o, ctx, models, spec, noiseless=True, rows=True, n_nodes=K_NODES):
    """One unit of select / confirm: counts per (mode, node, cell, detector) and the episode rows, by M6.Scorer6."""
    dets = [WSR, *spec]
    alarms = M6.make_alarms({d: (m, tau, 0) for d, (m, tau) in spec.items()}, noiseless=set(spec))
    nodes, _, cells, local, mask, r72 = M5.run_rows(t, o, ctx, n_nodes, noiseless=noiseless)
    ts, r72b = M2.season_axis(t["year"], len(o))[0], np.repeat(r72, BPH)
    p = models.predict(pd.concat([s["F"] for s in nodes], ignore_index=True), sorted({m for m, _ in spec.values()}))
    keys = pd.DataFrame([c["key"] for c in cells], columns=CELL)
    out, ep = [], []
    for j, s in enumerate(nodes):
        s["p"] = {m: v[j * len(o):(j + 1) * len(o)] for m, v in p.items()}
        sc = M6.Scorer6(dets, keep_rows=rows)
        sc.score(t, s, alarms(s, r72b), cells, ts, local, mask)
        A, on = sc.A[(t["name"], s["mode"])], sc.on[(t["name"], s["mode"])]
        d = keys.loc[keys.index.repeat(len(dets))].reset_index(drop=True)
        d.insert(0, "mode", s["mode"])
        d.insert(1, "node_k", s["k"])
        d["detector"] = dets * len(cells)
        d[COUNTS] = A.reshape(-1, len(COUNTS))
        d["on_bins"] = np.tile(on, len(cells))
        out.append(d)
        ep += sc.rows
    return pd.concat(out, ignore_index=True), pd.DataFrame(ep, columns=M5.EP_COLS)


def save_run(cp, split, name, counts, ep):
    rel = f"score/{split}/{name}"
    files = {rel + ".parquet": lambda p: counts.to_parquet(p, index=False)}
    if ep is not None:
        files[rel + "_ep.parquet"] = lambda p: ep.to_parquet(p, index=False)
    cp.save(name, files)


class Restored:
    """The scorer fields that M6.Strata and M3.cell_metrics read, rebuilt from the unit files of a split."""

    def __init__(self, frames, dets):
        """frames: iterable of (run dict, counts, episode rows or None)."""
        self.dets, self.A, self.on, self.cells, eps = list(dets), {}, {}, {}, []
        self.acc = defaultdict(lambda: {"n_ep": 0, "n_det": 0, "n_false": 0, "n_days": 0, "leads": []})
        nd = len(self.dets)
        for t, c, e in frames:
            n = t["name"]
            for mode, g in c.groupby("mode", sort=False):
                nk = g["node_k"].nunique()
                nc = len(g) // (nk * nd)
                assert g["detector"].tolist() == self.dets * (nc * nk)
                A = g[COUNTS].to_numpy().reshape(nk, nc, nd, len(COUNTS)).sum(0)
                self.A[(n, mode)] = A
                self.on[(n, mode)] = g["on_bins"].to_numpy().reshape(nk, nc, nd)[:, 0].sum(0)
                self.cells[n] = [tuple(x) for x in g[CELL].iloc[:nc * nd:nd].itertuples(index=False, name=None)]
                for i, key in enumerate(self.cells[n]):
                    for j, d in enumerate(self.dets):
                        a = self.acc[(key, t["site"], t["split"], mode, d)]
                        for q, f in enumerate(("n_ep", "n_det", "n_false", "n_days")):
                            a[f] += int(A[i, j, q])
            if e is not None and len(e):
                eps.append(e)
                for mode, d, lead, *key in e.loc[e["detected"], ["mode", "detector", "lead_h"] + CELL].itertuples(
                        index=False, name=None):
                    self.acc[(tuple(key), t["site"], t["split"], mode, d)]["leads"].append(lead)
        self.ep = pd.concat(eps, ignore_index=True) if eps else pd.DataFrame(columns=M5.EP_COLS)


def restore(split, dets, with_ep):
    def frames():
        for t in runs_of(split).to_dict("records"):
            p = os.path.join(OUT, "score", split, t["name"])
            yield t, pd.read_parquet(p + ".parquet"), pd.read_parquet(p + "_ep.parquet") if with_ep else None
    return Restored(frames(), dets)


class Strata7(M6.Strata):
    """M6.Strata; with dropped runs (strata of unequal size) the indices are drawn stratum by stratum (m14_6 D18)."""

    def boot_runs(self):
        if len({len(b[1]) for b in self.blocks}) == 1:
            return super().boot_runs()
        rng = np.random.default_rng(M6.BOOT_SEED)
        idx = [rng.integers(0, len(b[1]), (M6.N_BOOT, len(b[1]))) for b in self.blocks]
        return np.concatenate([np.tensordot(self.weights(i, len(b[1])), b[3], (1, 0)) for i, b in
                               zip(idx, self.blocks)], axis=1), idx


def lead_boot(HR, HC, idx_run, idx_cell):
    """M6.lead_boot, with its run indices as an array (N, strata, n) or a list per stratum."""
    if isinstance(idx_run, np.ndarray):
        return M6.lead_boot(HR, HC, idx_run, idx_cell)
    Wc = np.stack([np.bincount(r, minlength=HC.shape[1]) for r in idx_cell]).astype(float)
    br = [M6.hist_median(sum(M6.Strata.weights(x, HR.shape[2]) @ HR[d, i] for i, x in enumerate(idx_run)))
          for d in range(HR.shape[0])]
    return M6.hist_median(HR.sum((1, 2))), np.array(br).T, np.array([M6.hist_median(Wc @ h) for h in HC]).T


def start_hours(ep, modes=("measured", "noiseless")):
    """UTC start hour of the detecting alarms per series and detector (m14_6 D17, D19). An alarm starting in hour h is on
    from a bin that ends in (h:00, h+1:00]; the hourly models decide hour h at h+1:00."""
    rows, rows24 = [], []
    for (mode, d), g in ep[ep["mode"].isin(modes)].groupby(["mode", "detector"], sort=False):
        x = g[g["detected"].astype(bool)]
        t_on = (pd.to_datetime(x["t_fs_utc"]) - pd.to_timedelta(x["lead_h"].astype(float), unit="h")).dt.round("10min")
        h = (t_on - pd.Timedelta(minutes=10)).dt.hour
        f, early = h == 0, x["lead_h"].astype(float) >= 12 - TOL
        rows.append({"mode": mode, "detector": d, "n_episode_nodes": len(g), "n_detected": len(x),
                     "share_detected_start_in_first_utc_hour": float(f.mean()) if len(x) else np.nan,
                     "uniform_share": 1 / 24, "n_early12": int(early.sum()),
                     "share_early12_start_in_first_utc_hour": float(f[early].mean()) if early.any() else np.nan,
                     "E_12": early.sum() / len(g), "E_12_without_first_utc_hour_starts": (early & ~f).sum() / len(g),
                     "D": len(x) / len(g), "D_without_first_utc_hour_starts": (~f).sum() / len(g)})
        rows24 += [{"mode": mode, "detector": d, "utc_hour": k, "n_detected": int((h == k).sum()),
                    "share_detected": float((h == k).mean()) if len(x) else np.nan,
                    "n_early12": int((early & (h == k)).sum())} for k in range(24)]
    return pd.DataFrame(rows), pd.DataFrame(rows24)


# ----------------------------------------------------------------------------- dev (plan section 6.4)
def seed_table():
    """Node seeds already used, from the m14_5 TRAIN table, m14_3 (SELECT), m14_5 (EVAL) and m14_6 (CONFIRM) episodes."""
    tr = pd.read_parquet(M6.TRAIN_TABLE, columns=["run", "node_k", "seed"]).drop_duplicates()
    out = [tr]
    for f in ("results/m14_3/m14_3_episodes.csv", "results/m14_5/m14_5_episodes.csv", "results/m14_6/m14_6_episodes.csv"):
        e = pd.read_csv(f, usecols=["run", "node_k", "seed", "mode"])
        out.append(e.loc[e["mode"] == "measured", ["run", "node_k", "seed"]].drop_duplicates())
    return pd.concat(out).drop_duplicates()


def stage_dev():
    require("counts.json")
    require_gates("R1_RAIN", "G2_HYDRUS")
    import sklearn
    log("dev start (EVAL reproduction of m14_5, one TRAIN and one SELECT run, 2 nodes; no CONFIRM series is read)")
    man5 = json.load(open(M6.M145_MAN, encoding="utf-8"))
    sha = check_hashes()
    bad = [k for k, v in sha.items() if not v]
    # ---- G1: the m14_5 code path (no hourly rain) and the unit files reproduce m14_5 on EVAL
    models = Models7(new=False)
    sel5 = json.load(open(os.path.join(M6.M145, "m14_5_selected.json"), encoding="utf-8"))["chosen"]
    i5 = sel5["HGB"]["main"]["i"]
    d5 = M5.det_name("HGB", i5)
    runs = M5.eval_runs("EVAL")
    obs, ctx5 = M5.obs_m142(runs["name"]), M5.context()

    def frames():
        for t in runs.to_dict("records"):
            yield (t, *score_run(t, obs[t["name"]], ctx5, models, {d5: ("H5", float(TAU[i5]))}))

    sc = Restored(frames(), [WSR, d5])
    ref = pd.read_csv(os.path.join(M6.M145, "m14_5_cell_metrics.csv"))
    ok_a, obs_a = M5A.compare_cm(M3.cell_metrics(sc.acc), ref[ref["split"] == "EVAL"], [WSR, d5])
    dr, fa = M6.cell_rates(Strata7(sc, runs, "measured").boot_runs()[0])
    got = M6.ci(np.nanmedian(dr[..., 1] - dr[..., 0], 1), M6.CI95) + M6.ci(np.nanmedian(fa[..., 1] - fa[..., 0], 1), M6.CI95)
    p5 = pd.read_csv(os.path.join(M6.M145, "m14_5_paired.csv"))
    p5 = p5[(p5["comparison"] == "HGB-WSR") & (p5["tau_rule"] == "main") & (p5["mode"] == "measured")].iloc[0]
    want = [float(p5[k]) for k in ("ddet_ci_run_low", "ddet_ci_run_high", "dfa_ci_run_low", "dfa_ci_run_high")]
    ok_b = bool(np.allclose(got, want, atol=G1_TOL, rtol=0))
    del dr, fa, sc
    a, a24 = start_hours(pd.read_csv("results/m14_6/m14_6_episodes.csv"))
    r6 = pd.read_csv("results/m14_6/m14_6_posthoc_start_hour.csv")
    ok_h = bool(np.allclose(a[[c for c in r6.columns[2:]]].to_numpy(float), r6.iloc[:, 2:].to_numpy(float), atol=1e-12))
    ver = {"run": sklearn.__version__, "manifest": man5["libraries"]["scikit-learn"]}
    set_gate("G1_INPUTS_REPRODUCE", not bad and ok_a and ok_b and ok_h and ver["run"] == ver["manifest"], {
        "sha256": {"n": len(sha), "mismatch": bad}, "sklearn": ver, "eval_cell_metrics_WSR_HGB_m14_5": obs_a,
        "run_bootstrap_equals_m14_5_paired": {"got": got, "want": want, "match": ok_b},
        "start_hours_equal_m14_6_posthoc": ok_h})
    # ---- G3: years and seeds
    rs = pd.read_csv(path("run_status.csv"))
    yrs = {s: set(g["year"].astype(int)) for s, g in rs.groupby("split")}
    over = [(a_, b_) for a_ in yrs for b_ in yrs if a_ < b_ and yrs[a_] & yrs[b_]]
    new = pd.DataFrame([(t["name"], k, M5.node_seed(t, k)) for t in rs.to_dict("records") for k in range(K_NODES)],
                       columns=["run", "node_k", "seed_new"])
    m = new.merge(seed_table(), on=["run", "node_k"], how="left")
    diff = m[m["seed"].notna() & (m["seed"] != m["seed_new"])]
    seen = m[m["seed"].notna()].assign(split=lambda d: d["run"].map(dict(zip(rs["name"], rs["split"]))))
    set_gate("G3_YEARS_SEEDS", not over and diff.empty and new["seed_new"].is_unique and len(m) == len(new), {
        "overlap_years": over, "years": {s: sorted(v) for s, v in yrs.items()}, "n_seeds": len(new),
        "unique": bool(new["seed_new"].is_unique), "n_compared_with_old_tables": seen.groupby("split").size().to_dict(),
        "n_differ": len(diff), "constrain": M3.check_params(new.groupby("run")["seed_new"].apply(list).to_dict(), ctx5["sim"]) or "OK"})
    # ---- G4: names, causality on 3 SELECT nodes, trial fits on TRAIN rows, unit file = direct scorer
    ctx = context7()
    tr_ep = pd.read_csv(path("train_episodes_truth.csv"))
    trn = tr_ep.groupby("run").size().idxmax()
    t = runs_of("TRAIN").set_index("name", drop=False).loc[trn].to_dict()
    nodes, lab, *_ = M5.run_rows(t, obs_of("TRAIN", [trn])[trn], ctx, 2)
    X = pd.concat([s["F"][lab["rows"]] for s in nodes], ignore_index=True)
    f = np.concatenate([lab["f24"][lab["rows"]]] * 2)
    fits = {}
    for n in MODELS:
        t0 = time.time()
        mod = fit_model(n, 17, X, f)
        models.m[n] = [mod]
        fits[n] = {"names_equal": list(mod.feature_names_in_) == FEATURES, "fit_s": round(time.time() - t0, 1),
                   "rows": len(X)}
    seln = M6.DEV_RUN
    s_ = runs_of("SELECT").set_index("name", drop=False)
    if seln not in s_.index:
        seln = s_.index[0]
    t, o = s_.loc[seln].to_dict(), obs_of("SELECT", [seln])[seln]
    caus = M5.causality_check([(t, o, x) for x in M5.node_series(t, o, ctx, 3, noiseless=False)], ctx)
    spec = {f"{n}_t{i:02d}": (n, float(TAU[i])) for n in MODELS for i in (20, 30)}
    c, e = score_run(t, o, ctx, models, spec, noiseless=False, n_nodes=2)
    r_ = Restored([(t, c, e)], [WSR, *spec])
    direct = M6.Scorer6([WSR, *spec])

    class Pred:
        def predict(self, F, G, names):
            return models.predict(F, names)

    M6.run_pass("SELECT dev", pd.DataFrame([t]), {seln: o}, ctx, Pred(), sorted(MODELS), M6.make_alarms(
        {d: (m_, tau, 0) for d, (m_, tau) in spec.items()}), direct, n_nodes=2)
    k_, key = (seln, "measured"), CELL + ["site", "split", "mode", "detector"]
    cms = [M3.cell_metrics(x.acc).sort_values(key).reset_index(drop=True) for x in (r_, direct)]
    same = bool(np.array_equal(r_.A[k_], direct.A[k_]) and np.array_equal(r_.on[k_], direct.on[k_])
                and r_.cells[seln] == direct.cells[seln] and cms[0].equals(cms[1]))
    names = models.check_names()
    set_gate("G4_NAMES_CAUSAL_DEV", len(FEATURES) == 21 and man5["models"]["HGB"]["features"] == FEATURES
             and all(names.values()) and caus["n_changed"] == 0 and same and all(v["names_equal"] for v in fits.values()), {
        "features_21": FEATURES, "model_names_equal": names, "causality_select": caus, "select_run": seln,
        "unit_files_equal_direct_scorer": same, "n_episode_nodes": int(r_.A[k_][:, 0, 0].sum()),
        "trial_fits": {"train_run": trn, **fits}})
    write_json("dev_result.json", {"train_run": trn, "select_run": seln, "fits": fits, "causality": caus})
    log("dev done")


def fit_model(name, seed, X, f):
    if name == "H7":
        return M5.fit_hgb(X, f, seed)
    return M6.fit_new("RF", seed, *M5.duplicate(X, f))


# ----------------------------------------------------------------------------- train (plan section 3)
def build_table(ctx, rs):
    obs, parts = obs_of("TRAIN"), []
    for i, t in enumerate(rs.to_dict("records")):
        nodes, lab, *_ = M5.run_rows(t, obs[t["name"]], ctx)
        rows = lab["rows"]
        for s in nodes:
            parts.append(pd.concat([M5.meta_cols(t, s, rows), s["F"][rows].reset_index(drop=True)], axis=1).assign(
                f24=lab["f24"][rows]))
        if (i + 1) % 20 == 0:
            log(f"TRAIN features: {i + 1}/{len(rs)} runs")
    return pd.concat(parts, ignore_index=True).assign(provenance=M5.PROV_SENSOR)


def stage_train():
    import joblib
    require("dev_result.json")
    require_gates("R1_RAIN", "G1_INPUTS_REPRODUCE", "G2_HYDRUS", "G3_YEARS_SEEDS", "G4_NAMES_CAUSAL_DEV")
    units = [(n, s) for n, seeds in MODELS.items() for s in seeds]
    cp = open_stage("train", 1 + len(units), [path("rain_hourly.parquet"), path("run_status.csv"),
                                              path("hydrus_obs_train.parquet")])
    tab_rel = P + "train_table.parquet"
    rs = runs_of("TRAIN")
    if not cp.done("table"):
        tab = build_table(context7(), rs)
        assert set(tab["split"]) == {"TRAIN"} and set(tab["year"]) <= set(M5.TRAIN_YEARS)
        cp.save("table", {tab_rel: lambda p: tab.to_parquet(p, index=False)}, rows=len(tab),
                f24_positive_share=float((tab["f24"] > 0).mean()))
        del tab
    tab = pd.read_parquet(path("train_table.parquet"), columns=FEATURES + ["f24"])
    assert list(tab.columns[:21]) == FEATURES
    X, f = tab[FEATURES], tab["f24"].to_numpy()
    for n, s in units:
        u = f"{n}_s{s}"
        if cp.done(u):
            continue
        t0 = time.time()
        m = fit_model(n, s, X, f)
        if list(m.feature_names_in_) != FEATURES:
            raise SystemExit(f"{u}: model feature names differ from the 21 names (invariant 7): stop")
        cp.save(u, {f"models/{u}.joblib": lambda p, m=m: joblib.dump(m, p)}, fit_s=round(time.time() - t0, 1))
        del m
    cp.require_all()
    tu = cp.units["table"]
    man = {"training_table": {"path": path("train_table.parquet").replace("\\", "/"), "sha256": tu["files"][tab_rel],
                              "rows": tu["rows"], "f24_positive_share": tu["f24_positive_share"],
                              "predictor_columns": FEATURES, "label": "f24 (soft) -> weights with m14_5 duplicate()"},
           "libraries": {p: metadata.version(p) for p in ("scikit-learn", "numpy", "pandas", "joblib")},
           "tau_selection": "SELECT (m14_7 rain), plan section 3; set by the select stage", "models": {
               n: {"files": [{"path": f"models/{n}_s{s}.joblib", "seed": s,
                              "sha256": cp.units[f"{n}_s{s}"]["files"][f"models/{n}_s{s}.joblib"]} for s in seeds],
                   "features": FEATURES, "feature_names_in_equal": True, "seeds": list(seeds), "label": "f24",
                   "params": M5.HGB_PARAMS if n == "H7" else M6.NEW_PARAMS["RF"], "train_rows": "all TRAIN",
                   "score": "mean probability of the seeds"} for n, seeds in MODELS.items()}}
    write_json("model_manifest.json", man)
    cp.stage_done()
    log("train done")


# ----------------------------------------------------------------------------- select (plan section 3)
def model_files():
    """Model files as lock inputs (the manifest itself gets the tau at the end of select)."""
    return [os.path.join(OUT, f["path"]) for v in read_json("model_manifest.json")["models"].values() for f in v["files"]]


def grid_spec():
    return {f"{n}_t{i:02d}": (n, float(TAU[i])) for n in MODELS for i in range(len(TAU))}


def stage_select():
    require("model_manifest.json")
    require_gates("G1_INPUTS_REPRODUCE", "G2_HYDRUS", "G3_YEARS_SEEDS", "G4_NAMES_CAUSAL_DEV")
    rs = runs_of("SELECT")
    cp = open_stage("select", len(rs), [*model_files(), path("rain_hourly.parquet"), path("hydrus_obs_select.parquet"),
                                        path("run_status.csv")])
    models = Models7(h5=False)
    if not all(models.check_names().values()):
        raise SystemExit("feature names differ (invariant 7)")
    spec, ctx, obs = grid_spec(), context7(), obs_of("SELECT")
    for t in rs.to_dict("records"):
        if not cp.done(t["name"]):
            c, _ = score_run(t, obs[t["name"]], ctx, models, spec, noiseless=False, rows=False)
            save_run(cp, "SELECT", t["name"], c, None)
    cp.require_all()
    sc = restore("SELECT", [WSR, *spec], False)
    st = Strata7(sc, rs, "measured")
    S = st.point()
    dr, _ = M6.cell_rates(S)
    tab = pd.DataFrame({"detector": st.dets, **M6.metrics(S), "detection_mean": np.nanmean(dr, axis=0)})
    tab["false_per_30d_median"] = tab["FA"]
    wsr = {k: (v if k == "detector" else float(v)) for k, v in tab.iloc[0].to_dict().items()}
    tab = tab.iloc[1:].reset_index(drop=True)
    tab["model"], tab["tau_i"], tab["h"] = tab["detector"].str[:2], tab["detector"].str[-2:].astype(int), 0
    tab["tau"] = TAU[tab["tau_i"]]
    fa_ref, h_ref = wsr["FA"], wsr["H"] + M6.DH_SELECT
    tab["eligible_14_7a"] = (tab["FA"] <= fa_ref + TOL) & (tab["H"] <= h_ref + TOL)
    tab["eligible_14_7b"] = tab["FA"] <= fa_ref + TOL
    write_csv(tab, "select_grid.csv")
    el = tab[tab["eligible_14_7a"]]
    rule_a = {n: M6.pick(el[el["model"] == n]) or "NO_CANDIDATE" for n in MODELS}
    rule_b = {}
    for n in MODELS:
        i, _ = M5.choose_tau(tab, n, fa_ref)
        rule_b[n] = "NO_CANDIDATE" if i is None else {"tau_i": i, "tau": float(TAU[i])}
    s5 = json.load(open(os.path.join(M6.M145, "m14_5_selected.json"), encoding="utf-8"))["chosen"]["HGB"]["main"]
    seq = log("writing m14_7_selected.json")
    with open(path("selected.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(jdump({"seq": seq, "wsr_select": wsr, "fa_ref": fa_ref, "h_ref": h_ref, "tau_grid": TAU.tolist(),
                       "Q14_7a": rule_a, "Q14_7b": rule_b, "H5": {"tau": float(s5["tau"]), "tau_i": s5["i"]},
                       "n_cells_select": len(st.cells), "rule_a": "FA <= FA_WSR, H <= H_WSR + 2 h / 30 d, max E_12, "
                       "ties -> larger tau (m14_6 plan section 3, h = 0)", "rule_b": "FA <= FA_WSR, max mean detection, "
                       "ties -> larger tau (m14_5 plan section 4)"}, indent=2) + "\n")
        f.flush()
        os.fsync(f.fileno())
    log(f"m14_7_selected.json written (seq {seq}): a {jdump(rule_a)}; b {jdump(rule_b)}; WSR {jdump(wsr)}")
    man = read_json("model_manifest.json")
    for n in MODELS:
        man["models"][n]["tau"] = {"Q14_7a": rule_a[n], "Q14_7b": rule_b[n]}
    man["selected_sha256"] = sha256(path("selected.json"))
    write_json("model_manifest.json", man)
    cp.stage_done()
    log("select done")


# ----------------------------------------------------------------------------- confirm (plan section 4)
def confirm_spec(sel):
    """{detector: (model, tau)}: H7, R7 with the Q14_7a tau, H7b = H7 with the Q14_7b tau, H5 = m14_5 frozen."""
    spec = {n: (n, v["tau"]) for n, v in sel["Q14_7a"].items() if v != "NO_CANDIDATE"}
    if sel["Q14_7b"]["H7"] != "NO_CANDIDATE":
        spec["H7b"] = ("H7", sel["Q14_7b"]["H7"]["tau"])
    spec["H5"] = ("H5", sel["H5"]["tau"])
    return spec


def stage_confirm():
    require("selected.json", "counts.json", "model_manifest.json")
    require_gates("G1_INPUTS_REPRODUCE", "G2_HYDRUS", "G3_YEARS_SEEDS", "G4_NAMES_CAUSAL_DEV")
    rs, sel = runs_of("CONFIRM"), read_json("selected.json")
    cp = open_stage("confirm", len(rs), [path("selected.json"), *model_files(), path("rain_hourly.parquet"),
                                         path("hydrus_obs_confirm.parquet"), path("run_status.csv")])
    ctx, models = context7(), Models7()
    gates = read_json("gate_result.json")["gates"]
    if "G5_SELECTED_BEFORE_CONFIRM" not in gates:
        s_c = log("CONFIRM feature matrix build start")
        set_gate("G5_SELECTED_BEFORE_CONFIRM", sel["seq"] < s_c, {"selected_seq": sel["seq"], "confirm_matrix_seq": s_c})
    obs = obs_of("CONFIRM")
    if "G4_NAMES_CAUSAL_CONFIRM" not in gates:
        items = []
        for j in sorted(np.random.default_rng(M6.BOOT_SEED).choice(len(rs) * K_NODES, 3, replace=False)):
            t = rs.iloc[j // K_NODES].to_dict()
            s = [x for x in M5.node_series(t, obs[t["name"]], ctx, noiseless=False) if x["k"] == j % K_NODES][0]
            items.append((t, obs[t["name"]], s))
        caus, names = M5.causality_check(items, ctx), models.check_names()
        set_gate("G4_NAMES_CAUSAL_CONFIRM", caus["n_changed"] == 0 and all(names.values()),
                 {"causality": caus, "nodes": [(t["name"], s["k"]) for t, _, s in items], "names_equal": names})
    require_gates("G5_SELECTED_BEFORE_CONFIRM", "G4_NAMES_CAUSAL_CONFIRM")
    spec = confirm_spec(sel)
    for t in rs.to_dict("records"):
        if not cp.done(t["name"]):
            save_run(cp, "CONFIRM", t["name"], *score_run(t, obs[t["name"]], ctx, models, spec))
    cp.require_all()  # no summary of any kind before every CONFIRM run is scored (plan 6a)
    sc = restore("CONFIRM", [WSR, *spec], True)
    write_csv(M3.cell_metrics(sc.acc), "cell_metrics.csv")
    write_csv(sc.ep, "episodes.csv")
    sh, sh24 = start_hours(sc.ep)
    write_csv(sh, "start_hour.csv")
    write_csv(sh24, "start_hour_24h.csv")
    tables(sc, rs, spec, sel, sh)
    cp.stage_done()
    log("confirm done")


def tables(sc, runs, spec, sel, sh):
    st = Strata7(sc, runs, "measured")
    w, S = st.dets.index(WSR), st.point()
    pt = M6.metrics(S)
    Br, idx_r = st.boot_runs()
    br = M6.metrics(Br)
    dr_run, fa_run = M6.cell_rates(Br)
    del Br
    Bc, idx_c = st.boot_cells()
    bc = M6.metrics(Bc)
    del Bc
    HR, HC = M6.lead_tables(sc.ep, st, "measured")
    pt["lead_median_h"], br["lead_median_h"], bc["lead_median_h"] = lead_boot(HR, HC, idx_r, idx_c)
    first = sh[sh["mode"] == "measured"].set_index("detector")["share_detected_start_in_first_utc_hour"]
    rows = []
    for i, d in enumerate(st.dets):
        e = sc.ep[(sc.ep["mode"] == "measured") & (sc.ep["detector"] == d) & sc.ep["detected"].astype(bool)]["lead_h"].astype(float)
        r = {"detector": d, "model": "WSR" if d == WSR else spec[d][0], "tau": None if d == WSR else spec[d][1],
             "n_episode_nodes": int(S[:, i, M6.F_EP].sum()), "n_detected": int(S[:, i, M6.F_DET].sum()),
             "n_early12": int(S[:, i, M6.F_E12].sum()), "lead_p10_h": float(e.quantile(0.1)),
             "lead_p90_h": float(e.quantile(0.9)), "share_start_first_utc_hour": float(first[d]),
             **{m: float(pt[m][i]) for m in M6.METRICS}}
        for m in M6.METRICS if d != WSR else ():
            r[f"d_{m}"] = float(pt[m][i] - pt[m][w])
            for nm, b in (("run", br), ("cell", bc)):
                r[f"d_{m}_ci_{nm}_low"], r[f"d_{m}_ci_{nm}_high"] = M6.ci(b[m][:, i] - b[m][:, w], CI_BRANCH)
        rows.append(r)
    write_csv(pd.DataFrame(rows), "main_table.csv")
    # ---- Q14_7a and L1
    qa = {}
    for n in MODELS:
        if n not in spec:
            qa[n] = {"verdict": "NO_CANDIDATE", "label": "NO_CANDIDATE"}
            continue
        r = next(x for x in rows if x["detector"] == n)

        def c(m, nm):
            return [r[f"d_{m}_ci_{nm}_low"], r[f"d_{m}_ci_{nm}_high"]]

        v, cond = M6.branch_verdict(r["d_E_12"], c("E_12", "run"), c("E_12", "cell"), c("D", "run"), r["d_FA"], r["d_H"])
        cond["3b_dFA_ci_high"] = c("FA", "run")[1] <= DFA_CI_MAX + TOL
        if v == "EARLY_BETTER" and not cond["3b_dFA_ci_high"]:
            v = "EARLY_NOT_BETTER"
        sus = bool(first[n] > L1_MAX)
        qa[n] = {"verdict": v, "label": v + ("_SHORTCUT_SUSPECT" if sus else ""), "tau": spec[n][1], "conditions": cond,
                 "dE12": r["d_E_12"], "dE12_ci_run": c("E_12", "run"), "dE12_ci_cell": c("E_12", "cell"), "dD": r["d_D"],
                 "dD_ci_run": c("D", "run"), "dFA": r["d_FA"], "dFA_ci_run": c("FA", "run"), "dFA_ci_cell": c("FA", "cell"),
                 "dH": r["d_H"], "L1_share_first_utc_hour": float(first[n]), "L1_suspect": sus}
    q7a = M6.overall_verdict({b: v["verdict"] for b, v in qa.items()})
    # ---- Q14_7b: rule of Q14_6b, H7 with the m14_5 tau
    if "H7b" in spec:
        i, cm = st.dets.index("H7b"), M3.cell_metrics(sc.acc)
        dd, df = (M4.paired(cm, "CONFIRM", "H7b", WSR, "measured", "measured", f) for f in ("detection_rate",
                                                                                              "false_per_30d"))
        dr_ci = M6.ci(np.nanmedian(dr_run[..., i] - dr_run[..., w], 1), M6.CI95)
        df_ci = M6.ci(np.nanmedian(fa_run[..., i] - fa_run[..., w], 1), M6.CI95)
        rep = (dd["median"] >= M5.DDET_MIN - TOL and dd["ci95"][0] > 0 and dr_ci[0] > 0 and df["median"] <= M5.DFA_MAX + TOL)
        rev = dd["ci95"][1] < 0 and dr_ci[1] < 0
        q7b = {"verdict": "REPLICATED" if rep else "REVERSED" if rev else "NOT_REPLICATED", "tau": spec["H7b"][1],
               "ddet_median": dd["median"], "ddet_ci95_cell": dd["ci95"], "ddet_ci95_run": dr_ci, "dfa_median": df["median"],
               "dfa_ci95_cell": df["ci95"], "dfa_ci95_run": df_ci, "n_cells": dd["n_cells"],
               "D_pooled": {d: float(pt["D"][st.dets.index(d)]) for d in ("H7b", WSR)},
               "detection_median": {d: float(M3.scored(cm, "CONFIRM", "measured", d)["detection_rate"].median())
                                    for d in ("H7b", WSR)}}
    else:
        q7b = {"verdict": "NO_CANDIDATE"}
    # ---- descriptive (Q14_7c): noiseless, by site, by column
    desc = []

    def add(group, mode, keep=None, col=None):
        rr = runs if col is None else runs[runs["column"] == col]
        s_ = Strata7(sc, rr, mode, keep)
        if not s_.cells:
            return
        P_, used = s_.point(), {r["name"] for r in rr.to_dict("records") if keep is None or keep(r)}
        m_ = M6.metrics(P_)
        for j, d in enumerate(s_.dets):
            e = sc.ep[(sc.ep["mode"] == mode) & (sc.ep["detector"] == d) & sc.ep["detected"].astype(bool)
                      & sc.ep["run"].isin(used)]["lead_h"].astype(float)
            desc.append({"group": group, "mode": mode, "detector": d, "n_cells": len(s_.cells),
                         "n_episode_nodes": int(P_[:, j, M6.F_EP].sum()), **{k: float(v[j]) for k, v in m_.items()},
                         **{f"lead_{n}_h": float(e.quantile(q)) for n, q in (("p10", .1), ("median", .5), ("p90", .9))}})

    add("ALL", "measured")
    add("ALL", "noiseless")
    for s in SITES:
        add(f"vị trí {s}", "measured", keep=lambda r, s=s: r["site"] == s)
    for c_ in DOMAIN:
        add(f"cột {c_}", "measured", col=c_)
    write_csv(pd.DataFrame(desc), "descriptive.csv")
    write_json("verdict.json", {
        "Q14_7a": {"verdict": q7a, "branches": qa, "better_branches": [b for b, v in qa.items() if v["verdict"] ==
                                                                      "EARLY_BETTER"], "ci_percentiles": CI_BRANCH,
                   "bounds": {"dE12_min": M6.DE_MIN, "dD_min": M6.DD_MIN, "dFA_max": M6.DFA_MAX,
                              "dFA_ci_run_high_max": DFA_CI_MAX, "dH_max": M6.DH_MAX}},
        "Q14_7b": q7b, "L1": {"max_share": L1_MAX, "share_first_utc_hour": {d: float(first[d]) for d in st.dets},
                              "suspect": [n for n, v in qa.items() if v.get("L1_suspect")]},
        "selected": {k: sel[k] for k in ("Q14_7a", "Q14_7b", "H5")}, "n_runs": len(runs), "n_cells_scored": len(st.cells),
        "statement": STATEMENT + " Prototype thử nghiệm, không tuyên bố vận hành."})
    log(f"Q14_7a {q7a} {jdump({b: v['label'] for b, v in qa.items()})}; Q14_7b {q7b['verdict']}; L1 {jdump(first.to_dict())}")


# ----------------------------------------------------------------------------- report
LABEL = {WSR: "WSR κ = 1, r = 80", "H7": "H7 (HGB)", "R7": "R7 (RF)", "H7b": "H7 (τ quy tắc m14_5)", "H5": "H5 (HGB m14_5 đóng băng)"}
COLORS = {WSR: "#4a3aa7", "H7": "#e34948", "R7": "#1baf7a", "H5": "#eda100"}


def figures():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ep = pd.read_csv(path("episodes.csv"))
    ep = ep[ep["mode"] == "measured"]
    sh = pd.read_csv(path("start_hour_24h.csv"))
    note = "Truth = FS < 1 of the model, not a real landslide. SIMULATED_SENSOR; rain IMERG V07 30 min, daily totals of m14_6."
    have = [d for d in COLORS if d in set(ep["detector"])]

    def save(fig, name):
        fig.text(0.5, 0.004, note, ha="center", fontsize=7)
        fig.tight_layout(rect=(0, 0.02, 1, 1))
        for ext in ("png", "pdf"):
            fig.savefig(path(f"{name}.{ext}"), dpi=130)
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.8))
    x = np.arange(0, 72.1, 1)
    for d in have:
        g = ep[ep["detector"] == d]
        ld = g.loc[g["detected"], "lead_h"].to_numpy()
        ax.plot(x, [(ld >= L - TOL).sum() / len(g) for L in x], lw=2, color=COLORS[d], label=d)
    ax.axvline(12, color="0.5", ls=":", lw=1)
    ax.set(xlabel="required lead L (h)", ylabel="E_L: share of episode x node detected with lead >= L", xlim=(0, 72))
    ax.set_ylim(0, None)
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    ax.set_title("CONFIRM, measured series, rain within the day from IMERG (dotted: L = 12 h)", fontsize=10)
    save(fig, "fig_lead")
    fig, axes = plt.subplots(len(have), 1, figsize=(8, 2 * len(have)), sharex=True, sharey=True, squeeze=False)
    for ax, d in zip(axes[:, 0], have):
        g = sh[(sh["mode"] == "measured") & (sh["detector"] == d)]
        ax.bar(g["utc_hour"], g["share_detected"], color=COLORS[d], width=0.8)
        ax.axhline(1 / 24, color="0.4", ls="--", lw=1)
        ax.set_title(d, fontsize=9, loc="left")
        ax.set_ylabel("share")
        ax.grid(axis="y", alpha=0.25)
    axes[-1, 0].set_xlabel("UTC hour in which the detecting alarm starts (dashed: 1/24)")
    axes[-1, 0].set_xticks(range(0, 24, 3))
    save(fig, "fig_start_hour")


def report_tables(v):
    vn, md = M6.vn, M6.md_table
    main = pd.read_csv(path("main_table.csv"))
    rows = main.to_dict("records")

    def span(r, m, nm, nd):
        return f"{vn(r[f'd_{m}_ci_{nm}_low'], nd, True)} … {vn(r[f'd_{m}_ci_{nm}_high'], nd, True)}"

    out = {"main": md(["Bộ báo", "τ", "E_12", "D", "FA / 30 ngày", "H / 30 ngày", "Lead trung vị (p10–p90), h", "Bật ở giờ đầu ngày UTC"], [
        [LABEL[r["detector"]], "n/a" if pd.isna(r["tau"]) else vn(r["tau"], 4),
         f"{vn(r['E_12'], 3)} ({r['n_early12']} / {r['n_episode_nodes']})", f"{vn(r['D'], 3)} ({r['n_detected']})",
         vn(r["FA"]), vn(r["H"], 1), f"{vn(r['lead_median_h'], 1)} ({vn(r['lead_p10_h'], 1)}–{vn(r['lead_p90_h'], 1)})",
         vn(100 * r["share_start_first_utc_hour"], 1) + " %"] for r in rows])}
    out["delta"] = md(["Bộ báo − WSR", "Δ", "Điểm", "KTC 97,5 % theo lần chạy", "KTC 97,5 % theo ô"], [
        [r["detector"], n, vn(r[f"d_{m}"], nd, True), span(r, m, "run", nd), span(r, m, "cell", nd)]
        for r in rows if r["detector"] != WSR for m, n, nd in (
            ("E_12", "ΔE_12", 3), ("D", "ΔD", 3), ("FA", "ΔFA", 2), ("H", "ΔH", 2), ("lead_median_h", "Δlead trung vị (h)", 1))])
    out["conditions"] = md(["Nhánh", "1: ΔE_12", "2: ΔD", "3: ΔFA", "4: ΔH", "3b: cận trên ΔFA", "Nhãn"], [
        [b, *(("đạt" if x else "không") for x in r.get("conditions", {}).values()), *([""] * (0 if "conditions" in r else 5)),
         f"`{r['label']}`"] for b, r in v["Q14_7a"]["branches"].items()])
    b = v["Q14_7b"]
    if "ddet_median" in b:
        out["q7b"] = md(["H7 − WSR, so cặp theo ô", "Trung vị", "KTC 95 % theo ô", "KTC 95 % theo lần chạy"], [
            [n, vn(b[k + "_median"], nd, True), *(" … ".join(vn(x, nd, True) for x in b[f"{k}_ci95_{c}"]) for c in ("cell", "run"))]
            for n, k, nd in (("Δ phát hiện", "ddet", 3), ("Δ báo sai / 30 ngày", "dfa", 2))])
    m6 = pd.read_csv("results/m14_6/m14_6_main_table.csv").set_index("detector")
    p6 = pd.read_csv("results/m14_6/m14_6_posthoc_start_hour.csv")
    p6 = p6[p6["mode"] == "measured"].set_index("detector")["share_detected_start_in_first_utc_hour"]
    m7, cmp_ = main.set_index("detector"), []
    for lab, a, c in (("WSR", WSR, WSR), ("HGB (m14_6 A1, m14_7 H7)", "A1", "H7"), ("HGB đóng băng (m14_6 A1, m14_7 H5)", "A1", "H5")):
        if c in m7.index:
            for n, k, nd in (("E_12", "E_12", 3), ("D", "D", 3), ("FA / 30 ngày", "FA", 2), ("H / 30 ngày", "H", 1),
                             ("Lead trung vị, h", "lead_median_h", 1), ("Bật ở giờ đầu ngày UTC", None, 3)):
                x, y = (p6[a], m7.loc[c, "share_start_first_utc_hour"]) if k is None else (m6.loc[a, k], m7.loc[c, k])
                cmp_.append([lab, n, vn(float(x), nd), vn(float(y), nd), vn(float(y - x), nd, True)])
    out["compare_m14_6"] = md(["Bộ báo", "Chỉ số", "m14_6 (mưa chia đều)", "m14_7 (mưa trong ngày thật)", "Chênh lệch"], cmp_)
    desc = pd.read_csv(path("descriptive.csv"))
    out["descriptive"] = md(["Nhóm", "Bộ báo", "Ô", "Đợt × nút", "E_6", "E_12", "E_24", "D", "FA", "H", "Lead trung vị (p10–p90), h"], [
        [f"{r['group']}, {'đo' if r['mode'] == 'measured' else 'không nhiễu'}", LABEL[r["detector"]], r["n_cells"],
         r["n_episode_nodes"], *(vn(r[k]) for k in ("E_6", "E_12", "E_24", "D", "FA")), vn(r["H"], 1),
         f"{vn(r['lead_median_h'], 1)} ({vn(r['lead_p10_h'], 1)}–{vn(r['lead_p90_h'], 1)})"] for r in desc.to_dict("records")])
    sh = pd.read_csv(path("start_hour.csv"))
    out["start_hour"] = md(["Bộ báo", "Chuỗi", "Giờ đầu ngày UTC", "Riêng lead ≥ 12 h", "E_12", "E_12 bỏ các lần đó", "D", "D bỏ các lần đó"], [
        [LABEL[r["detector"]], "đo" if r["mode"] == "measured" else "không nhiễu", vn(100 * r["share_detected_start_in_first_utc_hour"], 1)
         + " %", vn(100 * r["share_early12_start_in_first_utc_hour"], 1) + " %", vn(r["E_12"], 3),
         vn(r["E_12_without_first_utc_hour_starts"], 3), vn(r["D"], 3), vn(r["D_without_first_utc_hour_starts"], 3)]
        for r in sh.to_dict("records")])
    with open(path("checkpoint.jsonl"), encoding="utf-8") as f:
        starts = [x for x in map(json.loads, f) if x["type"] == "start"]
    out["launches"] = md(["Bước", "Lần khởi động", "Đơn vị", "Đơn vị bỏ qua khi khởi động (theo lần)"], [
        [s, len(x), x[0]["total"], ", ".join(str(y["units_done"]) for y in x)] for s in dict.fromkeys(y["stage"] for y in starts)
        for x in [[y for y in starts if y["stage"] == s]]])
    return out


def stage_report():
    require("verdict.json", "gate_result.json", "main_table.csv", "descriptive.csv")
    log("report start")
    rc, msg = M2.run_pytest("tests/temporal")
    d, v = read_json("gate_result.json"), read_json("verdict.json")
    d["gates"]["G6_PYTEST"] = {"gate_id": "G6_PYTEST", "status": "PASS" if rc == 0 else "FAIL",
                               "observed": {"returncode": rc, "summary": msg}}
    d["overall_status"] = "PASS" if all(g["status"] == "PASS" for g in d["gates"].values()) else "FAIL"
    d["plan_commit"] = git("log", "-1", "--format=%h", "--", PLAN)
    d["deviations_commit"] = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    d["verdict"] = {q: v[q]["verdict"] for q in ("Q14_7a", "Q14_7b")}
    write_json("gate_result.json", d)
    log(f"G6_PYTEST {d['gates']['G6_PYTEST']['status']}: {msg}")
    write_json("environment.json", {
        "python": sys.version, "platform": platform.platform(), "packages": {p: metadata.version(p) for p in (
            "numpy", "pandas", "scikit-learn", "phydrus", "pyarrow", "matplotlib", "joblib", "earthengine-api")},
        "git_head": git("rev-parse", "HEAD"), "hydrus_exe_sha256": sha256(M1.DEFAULT_EXE)})
    figures()
    M1.write_text(path("report_tables.md"), "\n\n".join(f"## {k}\n\n{x}" for k, x in report_tables(v).items()) + "\n")
    log(f"report done: overall {d['overall_status']}; {jdump({k: g['status'] for k, g in d['gates'].items()})}")


def stage_mirror():
    require("report.md", "gate_result.json")
    dst = "artifacts/results/m14_7"
    os.makedirs(dst, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in files if f.endswith(".parquet") or os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]
    for f in files:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    models = [f"models/{m}" for m in sorted(os.listdir(os.path.join(OUT, "models")))]
    M1.write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "hash_only": big + models, "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(
            os.path.join(OUT, f))} for f in files + models}}, indent=2) + "\n")
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(path("report.md"), os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files) - len(big)} files to {dst}; hash only {big} and {len(models)} models")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["rain", "extend", "count", "dev", "train", "select", "confirm", "report", "mirror"])
    ap.add_argument("--exe", default=os.environ.get("HYDRUS_EXE", M1.DEFAULT_EXE))
    a_ = ap.parse_args()
    set_out(OUT)
    if a_.stage == "extend":
        stage_extend(a_.exe)
    else:
        {"rain": stage_rain, "count": stage_count, "dev": stage_dev, "train": stage_train, "select": stage_select,
         "confirm": stage_confirm, "report": stage_report, "mirror": stage_mirror}[a_.stage]()
