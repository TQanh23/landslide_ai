"""m15_1: fuse the lsa2_8 Yen Bai class map with the node temporal class (W1, W3, health) of the m13_1 S1 nodes.

Plan: artifacts/decisions/m15_1_plan.md (d3313ed); deviations: artifacts/decisions/m15_1_deviations.md.
Chain: lsa2_8 rasters (SHA256 vs lsa2_8_artifact_manifest.csv) -> SpatialLayer; S1 nodes (src.iot.simulator) ->
to_envelopes -> run_pipeline (m12_6) -> node_temporal_states (W1, W3 on the pipeline values; health from
evaluate_node_health) -> fuse() at 3 sites (one per class); every node is evaluated at every site (D2).
Gates: G1 raster (hashes; class of the lsa2_8 Tram Tau / Mu Cang Chai positives vs lsa2_8_capture.csv), G2 fusion
pytest, G3 end to end (fused level at the class 1 site >= class 2 site >= class 3 site for the same node series,
NODE_DEGRADED excluded), G4 all tests and the smoke test.
Provenance: nodes SIMULATED_SENSOR, rain HISTORICAL_REMOTE_SENSING (GPM), map and positives HISTORICAL_EVENT. A technical
check of the fusion; it does not assess warning skill. The fusion thresholds are illustrative, not calibrated against
real events; a failure is the simulator's (theta_crit), not a real event. Experimental prototype; no operational claim.

Run from the repo root:
    python experiments/fusion/m15/run_m15_1_fusion.py --stage dev --out <scratch dir>   # dev seeds, 10 days
    python experiments/fusion/m15/run_m15_1_fusion.py --stage official                  # writes results/m15_1/
    python experiments/fusion/m15/run_m15_1_fusion.py --mirror                          # after the report
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m13"))

from src.fusion.spatial_temporal.matrix_fusion import LEVEL_ORDER, NODE_DEGRADED, SPATIAL_UNKNOWN, fuse  # noqa: E402
from src.fusion.spatial_temporal.spatial_lookup import CLASS_LABELS, SpatialLayer, sha256  # noqa: E402
from src.fusion.warning.node_state import node_temporal_states  # noqa: E402
from src.iot.ingestion.contract_v2 import load_contract  # noqa: E402
from src.iot.pipeline import run_pipeline  # noqa: E402
from src.iot.simulator import rain as rain_mod  # noqa: E402
from src.iot.simulator.export import TRANSMISSION, sim_registry, to_envelopes  # noqa: E402
from src.iot.simulator.node import NodeConfig, load_scenarios, scenario_configs, simulate_node  # noqa: E402
from src.iot.simulator.params import load_simulator_config  # noqa: E402

OUT = "results/m15_1"
P = "m15_1_"
PLAN = "artifacts/decisions/m15_1_plan.md"
DEV = "artifacts/decisions/m15_1_deviations.md"
LSA = "artifacts/results/lsa2_8"
CLASSES_TIF = f"{LSA}/lsa2_8_classes_yenbai.tif"
OUTSIDE_TIF = f"{LSA}/lsa2_8_outside_domain_yenbai.tif"
MANIFEST = f"{LSA}/lsa2_8_artifact_manifest.csv"
CAPTURE = f"{LSA}/lsa2_8_capture.csv"
DS_MANIFEST = "artifacts/datasets/lsa2_3_dataset_manifest.json"
DS_DIR = "artifacts/datasets"
MCC_FILE = "artifacts/results/lsa2_5/lsa2_5_explore_20170802_positives_features.parquet"  # lsa2_7 MCC_FILE
YB_PATH = "artifacts/decisions/lsa2_7_yenbai_gaul2015.geojson"  # lsa2_7 YB_PATH
TT_EVENT, MCC_DISTRICT = "2017-10-10", "Mu Chang Chai"  # lsa2_7 E17, MCC_DISTRICT
TT_SET, MCC_SET = "Tram Tau positives (2017-10-10)", "Mu Cang Chai positives (2017-08-02)"
M13_1_S1 = "artifacts/results/m13_1/m13_1_scenario_S1_nodes.parquet"
SCENARIO, SITE = "MCC_2017-08-02", "YenBai_001"
DEV_BASE, DEV_DAYS = 15500, 10  # dev seeds 15524-15526 (D8)
M131_SEEDS = set(range(9624, 9640)) | set(range(9724, 9848)) | set(range(9924, 9930)) | set(range(9974, 9977))
M132_SEEDS = set(range(12024, 12100)) | set(range(12524, 12532))
PROBE_SEEDS = set(range(99000, 99060))
SITE_ORDER = (1, 2, 3)  # class codes: High, Medium, Low
ALLOWED_QUARANTINE = {"DUPLICATE", "TIMESTAMP_COLLISION"}
PROV_NODE, PROV_MAP = "SIMULATED_SENSOR", "HISTORICAL_EVENT"
MANDATORY = "Ngưỡng ghép mang tính minh họa, chưa hiệu chỉnh với sự kiện thật. Phá hủy là của mô phỏng."
LOG = []


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()


def jdump(x, **kw):
    return json.dumps(x, default=lambda v: v.tolist() if isinstance(v, np.ndarray) else
                      (v.item() if hasattr(v, "item") else str(v)), **kw)


# ----------------------------------------------------------------------------- G1 raster (plan section 3)
def yenbai_utm():
    """lsa2_7 yenbai_polygon(): GAUL 2015 polygon (SHA256 file), to EPSG:32648, made valid if needed."""
    import geopandas as gpd
    import shapely
    from shapely.geometry import shape
    digest = sha256(YB_PATH)
    with open(YB_PATH + ".sha256", encoding="utf-8") as f:
        if digest != f.read().split()[0]:
            raise SystemExit(f"STOP: SHA256 mismatch for {YB_PATH}")
    with open(YB_PATH, encoding="utf-8") as f:
        wgs = shape(json.load(f)["features"][0]["geometry"])
    utm = gpd.GeoSeries([wgs], crs=4326).to_crs("EPSG:32648").iloc[0]
    if not utm.is_valid:
        utm = shapely.make_valid(utm)
    shapely.prepare(utm)
    return utm


def positives():
    """Tram Tau and Mu Cang Chai positives exactly as lsa2_8 main(): lsa2_3 2017-10-10 dataset (SHA256 vs its
    manifest), 1:1 subset, inside Yen Bai, label 1; lsa2_5 MCC file, district Mu Chang Chai, inside Yen Bai (D9)."""
    import shapely
    with open(DS_MANIFEST, encoding="utf-8") as f:
        m = json.load(f)["events"][TT_EVENT]["dataset"]
    path = os.path.join(DS_DIR, os.path.basename(m["path"]))
    if sha256(path) != m["sha256"]:
        raise SystemExit(f"STOP: SHA256 mismatch for {path}")
    d17 = pd.read_parquet(path)
    d17 = d17[d17["ratio_set"] == "1:1"].reset_index(drop=True)
    yb = yenbai_utm()
    in_yb = lambda df: shapely.contains_xy(yb, df["x"].to_numpy(), df["y"].to_numpy())  # noqa: E731
    tt = d17[in_yb(d17)]
    tt_pos = tt[tt["label"] == 1].reset_index(drop=True)
    m5 = pd.read_parquet(MCC_FILE)
    mcc_all = m5[m5["district"] == MCC_DISTRICT].reset_index(drop=True)
    mcc = mcc_all[in_yb(mcc_all)].reset_index(drop=True)
    return {TT_SET: tt_pos, MCC_SET: mcc}, {"lsa2_3_dataset": {"path": path, "sha256": m["sha256"]},
                                            "mcc_file": {"path": MCC_FILE, "sha256": sha256(MCC_FILE)},
                                            "yenbai_polygon": {"path": YB_PATH, "sha256": sha256(YB_PATH)}}


def gate_g1(layer):
    rows = [{"check": "sha256", "item": os.path.basename(p), "observed": h, "expected": "lsa2_8_artifact_manifest.csv",
             "pass": True} for p, h in layer.sources.items()]  # from_tif raised on a mismatch
    rows.append({"check": "crs", "item": "lsa2_8_classes_yenbai.tif", "observed": str(layer.crs),
                 "expected": "read from file (plan: EPSG:32648)", "pass": layer.crs.to_epsg() == 32648})
    cap = pd.read_csv(CAPTURE)
    pos, src = positives()
    for name, df in pos.items():
        lk_xy = layer.lookup_xy(df["x"].to_numpy(), df["y"].to_numpy())  # gate: stored x, y as lsa2_8 (D9)
        lk_ll = layer.lookup(df["lon"].to_numpy(), df["lat"].to_numpy())  # descriptive: class_at path
        n_pix_diff = int(((lk_ll["row"] != lk_xy["row"]) | (lk_ll["col"] != lk_xy["col"])).sum())
        n = len(df)
        for path, lk in (("xy", lk_xy), ("lonlat", lk_ll)):
            code = lk["class_code"]
            for q, sel in ((0.1, code == 1), (0.2, (code == 1) | (code == 2))):
                ref = cap[(cap["set"] == name) & np.isclose(cap["top_q"], q)].iloc[0]
                want = int(round(ref["capture"] * ref["n_positives"]))
                got = int(sel.sum())
                ok = got == want and n == int(ref["n_positives"])
                rows.append({"check": f"capture_top{int(q * 100)}_{path}", "item": name, "observed": got,
                             "expected": want, "pass": ok if path == "xy" else None, "role": "gate" if path == "xy"
                             else "descriptive (D9)", "n_positives": n, "n_positives_capture_csv": int(ref["n_positives"]),
                             "capture_observed": got / n, "capture_csv": float(ref["capture"]),
                             "n_unknown": int((code == 0).sum()),
                             "n_outside_training_domain": int(sum(1 for f in lk["outside_training_domain"] if f)),
                             "n_pixel_lonlat_vs_xy_differ": n_pix_diff})
    df = pd.DataFrame(rows)
    return bool(df.loc[df["pass"].notna(), "pass"].astype(bool).all()), df, src


# ----------------------------------------------------------------------------- sites (plan section 3, D7)
def node_sites(layer, gpm_lon, gpm_lat):
    rows = []
    for code in SITE_ORDER:
        s = layer.nearest_valid(gpm_lon, gpm_lat, code, in_domain=True)
        assert layer.class_at(s["lon"], s["lat"]) == CLASS_LABELS[code] and not layer.flags_at(s["lon"], s["lat"])
        rows.append({"site_id": f"SITE_{CLASS_LABELS[code].upper()}", **s, "crs": str(layer.crs),
                     "rule": "valid in-domain pixel of the class nearest to the GPM point YenBai_001 (pixel centre, "
                             "Euclidean distance in the raster CRS)", "gpm_lon": gpm_lon, "gpm_lat": gpm_lat,
                     "provenance": PROV_MAP})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- nodes (S1)
def check_dev_seeds(cfgs):
    import run_m13_1_port as m131  # used_seeds(); unchanged
    used = m131.used_seeds() | M131_SEEDS | M132_SEEDS | PROBE_SEEDS
    clash = sorted({c.seed for c in cfgs} & used)
    if clash:
        raise SystemExit(f"dev seed overlap {clash}: stop and record a deviation")
    return {"dev_seeds": [c.seed for c in cfgs], "n_used_checked": len(used)}


def node_configs(dev):
    cfgs = scenario_configs(SCENARIO)
    if not dev:
        return cfgs, {"seeds": [c.seed for c in cfgs], "source": "src/iot/simulator/scenarios.yaml S1 (m13_1)"}
    d = [NodeConfig(i=c.i, seed_base=DEV_BASE, branch=c.branch, site=c.site, start_date=c.start_date,
                    n_days=DEV_DAYS, node_id=f"DEV_{DEV_BASE + c.i}") for c in cfgs]
    return d, check_dev_seeds(d)


def m13_1_equal(nodes):
    """Official: the S1 nodes made here equal the m13_1 S1 nodes (60 cm reading, tilt, lost) value for value."""
    ref = pd.read_parquet(M13_1_S1)
    out = {}
    for nd in nodes:
        r = ref[ref["node_id"] == nd.node_id]
        same = (len(r) == len(nd.index)
                and np.array_equal(r["soil_moisture_60cm"].to_numpy(), nd.X[:, 2], equal_nan=True)
                and np.array_equal(r["tilt_deg"].to_numpy(), nd.tilt, equal_nan=True)
                and np.array_equal(r["lost"].to_numpy(), nd.lost))
        out[nd.node_id] = bool(same)
    return out


# ----------------------------------------------------------------------------- fusion and G3
def fuse_frame(st, site):
    keys = list(zip(st["temporal_class"], st["w3_alarm"].astype(bool), st["health_ok"].astype(bool)))
    lv = [fuse(site["class"], t, w3, h) for t, w3, h in keys]
    return st.assign(site_id=site["site_id"], spatial_class=site["class"],
                     outside_training_domain=bool(site["outside_training_domain"]), level=lv)


def gate_g3(tl, sites):
    order = {lv: k for k, lv in enumerate(LEVEL_ORDER)}
    ids = [sites.loc[sites["class_code"] == c, "site_id"].iloc[0] for c in SITE_ORDER]
    w = tl.pivot_table(index=["node_id", "timestamp"], columns="site_id", values="level", aggfunc="first")[ids]
    deg = (w == NODE_DEGRADED)
    deg_same = bool((deg.all(axis=1) | ~deg.any(axis=1)).all())  # NODE_DEGRADED depends on the node only
    ok = ~deg.any(axis=1)
    r = w[ok].apply(lambda col: col.map(order))
    viol = int(((r[ids[0]] < r[ids[1]]) | (r[ids[1]] < r[ids[2]])).sum())
    no_unknown = bool(not (tl["level"] == SPATIAL_UNKNOWN).any())
    distinct = sorted(sites["class_code"]) == sorted(SITE_ORDER)
    obs = {"n_node_bins": int(len(w)), "n_node_bins_degraded": int((~ok).sum()), "n_ordered_bins": int(ok.sum()),
           "n_violations": viol, "degraded_same_at_every_site": deg_same, "no_spatial_unknown": no_unknown,
           "one_site_per_class": distinct, "rule": "level(class 1 site) >= level(class 2 site) >= level(class 3 site) "
           "per node and bin, NODE_DEGRADED excluded; LEVEL_ORDER " + " < ".join(LEVEL_ORDER)}
    return viol == 0 and deg_same and no_unknown and distinct, obs


def durations(tl, sp_min=10):
    rows = []
    for (site, node), g in list(tl.groupby(["site_id", "node_id"], sort=True)) + [
            ((s, "ALL"), g) for s, g in tl.groupby("site_id", sort=True)]:
        n = len(g)
        for lv in list(LEVEL_ORDER) + [NODE_DEGRADED, SPATIAL_UNKNOWN]:
            k = int((g["level"] == lv).sum())
            rows.append({"site_id": site, "spatial_class": g["spatial_class"].iloc[0], "node_id": node, "level": lv,
                         "n_bins": k, "hours": k * sp_min / 60, "share": k / n if n else np.nan, "n_bins_total": n})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- figures
def level_colors():
    import yaml
    with open("config/warning_config.yaml", encoding="utf-8") as f:
        return {lv["code"]: lv["color"] for lv in yaml.safe_load(f)["warning_engine"]["levels"]}


def figures(layer, sites, tl, rain, gpm_lon, gpm_lat):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "xtick.labelsize": 6,
                         "ytick.labelsize": 6, "pdf.fonttype": 42})
    ccols = ["#FFFFFF", "#B2182B", "#F4A582", "#D1E5F0"]  # 0 none, 1 High, 2 Medium, 3 Low
    cmap = ListedColormap(ccols)
    t = layer.transform
    h, w = layer.classes.shape
    ext = (t.c, t.c + w * t.a, t.f + h * t.e, t.f)
    gx, gy = layer._to_crs.transform(gpm_lon, gpm_lat)
    fig, ax = plt.subplots(1, 2, figsize=(6.9, 3.2), gridspec_kw={"width_ratios": [1.15, 1]})
    s = 8
    ax[0].imshow(layer.classes[::s, ::s], cmap=cmap, vmin=0, vmax=3, extent=ext, interpolation="nearest")
    ax[0].plot(gx, gy, "k*", ms=8)
    half = 1500.0
    ax[0].add_patch(plt.Rectangle((gx - half, gy - half), 2 * half, 2 * half, fill=False, ec="k", lw=0.8))
    ax[0].set_title("lsa2_8, Yên Bái (lớp nhạy cảm tương đối)")
    r0, r1 = int((t.f - (gy + half)) / -t.e), int((t.f - (gy - half)) / -t.e)
    c0, c1 = int((gx - half - t.c) / t.a), int((gx + half - t.c) / t.a)
    sub = layer.classes[r0:r1, c0:c1]
    out = layer.outside[r0:r1, c0:c1]
    sub_ext = (t.c + c0 * t.a, t.c + c1 * t.a, t.f + r1 * t.e, t.f + r0 * t.e)
    ax[1].imshow(sub, cmap=cmap, vmin=0, vmax=3, interpolation="nearest", extent=sub_ext)
    ax[1].imshow(np.ma.masked_where(out != 1, out), cmap=ListedColormap(["#555555"]), alpha=0.45,
                 interpolation="nearest", extent=sub_ext)
    ax[1].plot(gx, gy, "k*", ms=9, label="điểm GPM YenBai_001")
    for mk, (_, srow) in zip(("o", "s", "^"), sites.iterrows()):
        ax[1].plot(srow["x"], srow["y"], mk, mfc="white", mec="k", ms=6,
                   label=f"{srow['site_id']} ({srow['distance_km'] * 1000:.0f} m)")
    ax[1].set_title("Vùng 3 × 3 km quanh điểm GPM: 3 vị trí node")
    ax[1].legend(loc="lower left", frameon=True, framealpha=0.9)
    for a in ax:
        a.set_xticks([])
        a.set_yticks([])
    fig.legend(handles=[Patch(fc=ccols[1], label="lớp 1 (top 10%)"), Patch(fc=ccols[2], label="lớp 2 (top 10–20%)"),
                        Patch(fc=ccols[3], label="lớp 3"), Patch(fc="white", ec="k", label="che / ngoài tỉnh"),
                        Patch(fc="#555555", alpha=0.45, label="ngoài miền huấn luyện")],
               loc="lower center", ncol=5, frameon=False)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    for ext_ in ("png", "pdf"):
        fig.savefig(os.path.join(OUT, f"{P}fig_map.{ext_}"), dpi=200)
    plt.close(fig)

    cols = level_colors()
    lv_list = list(LEVEL_ORDER) + [NODE_DEGRADED, SPATIAL_UNKNOWN]
    code = {lv: k for k, lv in enumerate(lv_list)}
    cm = ListedColormap([cols[lv] for lv in lv_list])
    order = [(s_, n_) for s_ in sites["site_id"] for n_ in sorted(tl["node_id"].unique())]
    ts = np.sort(tl["timestamp"].unique())
    M = np.vstack([tl[(tl["site_id"] == s_) & (tl["node_id"] == n_)].sort_values("timestamp")["level"].map(code)
                   .to_numpy() for s_, n_ in order])
    fig, ax = plt.subplots(2, 1, figsize=(6.9, 3.6), sharex=True, gridspec_kw={"height_ratios": [0.6, 2]})
    rd = rain.resample("1D").sum()
    ax[0].bar(rd.index, rd.to_numpy(), width=0.8, align="edge", color="#4C72B0")
    ax[0].set_ylabel("Mưa GPM\n(mm/ngày)")
    t0, t1 = pd.Timestamp(ts[0]), pd.Timestamp(ts[-1]) + pd.Timedelta(minutes=10)
    ax[1].imshow(M, aspect="auto", cmap=cm, vmin=-0.5, vmax=len(lv_list) - 0.5, interpolation="nearest",
                 extent=(matplotlib.dates.date2num(t0), matplotlib.dates.date2num(t1), len(order) - 0.5, -0.5))
    ax[1].set_yticks(range(len(order)))
    ax[1].set_yticklabels([f"{s_.replace('SITE_', '')} · {n_}" for s_, n_ in order])
    for k in (2.5, 5.5):
        ax[1].axhline(k, color="k", lw=0.6)
    ax[1].xaxis_date()
    present = [lv for lv in lv_list if (tl["level"] == lv).any()]
    ax[1].legend(handles=[Patch(fc=cols[lv], label=lv) for lv in present], loc="upper center",
                 bbox_to_anchor=(0.5, -0.12), ncol=len(present), frameon=False)
    ax[1].set_title("Mức ghép theo ô 10 phút (vị trí · node mô phỏng S1)")
    fig.tight_layout()
    for ext_ in ("png", "pdf"):
        fig.savefig(os.path.join(OUT, f"{P}fig_levels.{ext_}"), dpi=200)
    plt.close(fig)


# ----------------------------------------------------------------------------- main
def run_tests():
    r2 = subprocess.run([sys.executable, "-m", "pytest", "tests/fusion", "-q"], capture_output=True, text=True)
    r4 = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    last = lambda r: (r.stdout.strip().splitlines() or [""])[-1]  # noqa: E731
    return ({"returncode": r2.returncode, "summary": last(r2)},
            {"pytest_returncode": r4.returncode, "pytest_summary": last(r4), "smoke_returncode": sm.returncode,
             "smoke_tail": sm.stdout.strip().splitlines()[-3:]})


def main(stage, out=None):
    global OUT
    dev = stage == "dev"
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    log(f"m15_1 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}")
    gates = []

    # ---- G1
    layer = SpatialLayer.from_tif(CLASSES_TIF, OUTSIDE_TIF, MANIFEST)  # ValueError (stop) on a SHA256 mismatch
    ok1, rc, src = gate_g1(layer)
    write_csv(rc, "raster_check.csv")
    gates.append({"gate_id": "G1_RASTER", "status": "PASS" if ok1 else "FAIL",
                  "observed": {"rows": rc.to_dict("records"), "sources": src}})
    log(f"G1 {'PASS' if ok1 else 'FAIL'}: {jdump(rc[['check', 'item', 'observed', 'expected', 'pass']].to_dict('records'))}")

    # ---- sites
    sc = load_scenarios()[SCENARIO]
    gpm_lon, gpm_lat = float(sc["gpm_point"]["lon"]), float(sc["gpm_point"]["lat"])
    sites = node_sites(layer, gpm_lon, gpm_lat)
    write_csv(sites, "node_sites.csv")
    log(f"sites: {jdump(sites[['site_id', 'row', 'col', 'lon', 'lat', 'distance_km']].to_dict('records'))}")

    # ---- nodes -> pipeline -> node states
    sim = load_simulator_config()
    th = sim["thresholds"]["per_site"][SITE]
    cfgs, seed_info = node_configs(dev)
    gpm = rain_mod.load_gpm(SITE)
    nodes = [simulate_node(c, sim, gpm) for c in cfgs]
    same = None if dev else m13_1_equal(nodes)
    if same is not None and not all(same.values()):
        raise SystemExit(f"S1 nodes differ from m13_1: {same}")
    log(f"nodes {[nd.node_id for nd in nodes]}; seeds {jdump(seed_info)}; equal to m13_1 S1: {same}; "
        f"W1 rho {th['W1_rho']}, W3 tau {th['W3_tau']}")
    contract = load_contract()
    envs = [e for k, nd in enumerate(nodes) for e in to_envelopes(nd, k + 1)]
    pr = run_pipeline(envs, contract, sim_registry(nodes), PROV_NODE, TRANSMISSION)
    q = pr["quarantine"]
    reasons = sorted(set(q["reason"])) if len(q) and "reason" in q else []
    if set(reasons) - ALLOWED_QUARANTINE:
        raise SystemExit(f"unexpected quarantine reasons {reasons}")
    n_days = cfgs[0].n_days
    index = pd.date_range(pd.Timestamp(cfgs[0].start_date, tz="UTC"), periods=n_days * 144, freq="10min")
    states = {nd.node_id: node_temporal_states(pr["qc_health"], nd.node_id, index, th["W1_rho"], th["W3_tau"])
              for nd in nodes}
    hrows = []
    for nid, st in states.items():
        r = {"node_id": nid, "n_bins": len(st), "n_health_ok": int(st["health_ok"].sum())}
        for col in ("health_60", "health_tilt", "quality_flag_60", "quality_flag_tilt"):
            r.update({f"{col}_{k}": int(v) for k, v in st[col].value_counts().items()})
        hrows.append(r)
    write_csv(pd.DataFrame(hrows).fillna(0).assign(provenance=PROV_NODE), "node_health_summary.csv")  # D10
    for nid, st in states.items():
        log(f"{nid}: bins {len(st)}, health_ok {int(st['health_ok'].sum())}, temporal "
            f"{jdump(st['temporal_class'].value_counts().to_dict())}, W1 on {int(st['w1_alarm'].sum())}, "
            f"W3 on {int(st['w3_alarm'].sum())}")

    # ---- fusion
    tl = pd.concat([fuse_frame(st, srow) for st in states.values() for _, srow in sites.iterrows()],
                   ignore_index=True)
    tl = tl.assign(provenance=PROV_NODE, spatial_provenance=PROV_MAP, rain_source=rain_mod.RS_GPM, scenario=SCENARIO,
                   stage=stage)
    cols = ["node_id", "site_id", "spatial_class", "outside_training_domain", "timestamp", "level", "temporal_class",
            "w1_alarm", "w3_alarm", "health_ok", "health_60", "health_tilt", "quality_flag_60", "quality_flag_tilt",
            "value_60", "value_tilt", "w1_score", "w3_score", "provenance", "spatial_provenance", "rain_source",
            "scenario", "stage"]
    tl = tl[cols].sort_values(["site_id", "node_id", "timestamp"]).reset_index(drop=True)
    tl.to_parquet(os.path.join(OUT, P + "fused_timeline.parquet"), index=False)
    dur = durations(tl)
    write_csv(dur, "level_durations.csv")
    ok3, o3 = gate_g3(tl, sites)
    gates.append({"gate_id": "G3_END_TO_END", "status": "PASS" if ok3 else "FAIL",
                  "observed": {**o3, "quarantine_reasons": reasons, "n_quarantine": int(len(q)),
                               "nodes_equal_m13_1_S1": same}})
    log(f"G3 {'PASS' if ok3 else 'FAIL'}: {jdump(o3)}")

    # ---- G2, G4
    g2, g4 = run_tests()
    gates.append({"gate_id": "G2_FUSION_TABLE", "status": "PASS" if g2["returncode"] == 0 else "FAIL", "observed": g2})
    gates.append({"gate_id": "G4_TESTS_SMOKE", "status": "PASS" if g4["pytest_returncode"] == 0
                  and g4["smoke_returncode"] == 0 else "FAIL", "observed": g4})
    log(f"G2 {gates[-2]['status']}: {g2['summary']}; G4 {gates[-1]['status']}: {g4['pytest_summary']}; "
        f"smoke rc {g4['smoke_returncode']}")

    rain = pd.Series(np.concatenate([nodes[0].rain_input]), index=index[:len(nodes[0].rain_input)])
    figures(layer, sites, tl, rain, gpm_lon, gpm_lat)

    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    summ = dur[dur["node_id"] == "ALL"].pivot(index="site_id", columns="level", values="hours")
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m15_1", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates, "mandatory_sentence": MANDATORY,
                      "level_hours_all_nodes": summ.to_dict("index")}, indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "rasterio", "pyproj", "shapely",
                                                            "geopandas", "matplotlib", "pyarrow")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "scenario": SCENARIO, "site": SITE, "nodes": [nd.node_id for nd in nodes],
           "seeds": seed_info, "n_days": n_days, "start": str(index[0]), "thresholds": th,
           "thresholds_source": "config/simulator_v1.yaml thresholds.per_site (m12_14 VAL, branch C)",
           "rasters": {os.path.basename(k): v for k, v in layer.sources.items()}, "crs": str(layer.crs),
           "gpm_point": [gpm_lon, gpm_lat], "sites": sites[["site_id", "row", "col", "lon", "lat"]].to_dict("records"),
           "fusion": "src/fusion/spatial_temporal/matrix_fusion.py fuse(); config/warning_config.yaml",
           "provenance": {"nodes": PROV_NODE, "rain": rain_mod.RS_GPM, "map_and_positives": PROV_MAP}}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log(f"m15_1 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t0:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m15_1/m15_1_report.md first")
    dst = "artifacts/results/m15_1"
    os.makedirs(dst, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    for f in files:
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files)} files to {dst}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "dev":
        if not a.out:
            raise SystemExit("--stage dev needs --out outside results/")
        main("dev", a.out)
    elif a.stage == "official":
        main("official")
    else:
        ap.error("--stage or --mirror")
