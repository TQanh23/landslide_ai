"""m16_1: data pack of the test dashboard (m16_2): every series the dashboard draws, built from the existing chain and
checked against the existing artifacts.

Plan: artifacts/decisions/m16_1_plan.md; deviations: artifacts/decisions/m16_1_deviations.md.
Imported, not copied: run_m15_2_wsr_fusion.py (check_inputs, wsr_params, context, case_a, case_b, pipeline,
states_and_timeline, wsr_health, gate_g1c), run_m15_1_fusion.py (fuse_frame via m15_2, gate_g3, durations,
level_colors), run_m14_3 (truth via m15_2 case_b), run_m12_6_ingestion_replay.py (build_envelopes, TAGS, test bench).
Three scenarios (plan section 1) x two QC dicts (PLACEHOLDER_UNCALIBRATED, CALIBRATED_THIRD_PARTY_M12_30, through
run_pipeline(..., thresholds=...)) x two moisture rules (wsr, w1):
  TT_2017   HYD_TT_2017_k0 of m15_2 case B at the 3 lsa2_8 class 1/2/3 pixels nearest the Tram Tau centre;
  MCC_S1    the 3 m13_1 S1 nodes at the 3 m15_1 sites (m15_2 case A);
  PUKRONGTA Node1, Node2 replayed as m12_6; QC, health and W1 only (no site, no fusion, no WSR).
Provenance: simulated and HYDRUS-replay nodes SIMULATED_SENSOR; Pukrongta THIRD_PARTY_SENSOR (transmission
SIMULATED_REPLAY); GPM rain HISTORICAL_REMOTE_SENSING; lsa2_8 map HISTORICAL_EVENT; HYDRUS FS m14_2 model output.
The fused level is a display state of an experimental prototype, not a warning; the truth is FS < 1 of a model, not a
real landslide. No operational claim, no new LSA content.

Run from the repo root:
    python experiments/dashboard/m16/run_m16_1_build_data.py --stage dev --out <scratch dir>  # MCC_S1, 1 node, 30 d
    python experiments/dashboard/m16/run_m16_1_build_data.py --stage official                 # writes results/m16_1/
    python experiments/dashboard/m16/run_m16_1_build_data.py --mirror                         # after the report
"""
import argparse
import contextlib
import functools
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import warnings
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))

import src.iot.quality.thresholds as thresholds_mod  # noqa: E402
from src.fusion.spatial_temporal.matrix_fusion import LEVEL_ORDER, NODE_DEGRADED  # noqa: E402
from src.fusion.spatial_temporal.spatial_lookup import CLASS_LABELS, SpatialLayer  # noqa: E402
from src.fusion.warning.node_state import node_temporal_states  # noqa: E402
from src.iot.ingestion.contract_v2 import load_contract, load_registry  # noqa: E402
from src.iot.pipeline import run_pipeline  # noqa: E402
from src.iot.simulator.params import load_simulator_config  # noqa: E402
from src.temporal.warning import detectors as det  # noqa: E402


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M152 = load_module("experiments/fusion/m15/run_m15_2_wsr_fusion.py", "run_m15_2_wsr_fusion")
M126 = load_module("experiments/iot/m12/run_m12_6_ingestion_replay.py", "run_m12_6_ingestion_replay")
M15, M3, M2 = M152.M15, M152.M3, M152.M2
log, write_text, jdump, git, sha256 = M15.log, M15.write_text, M15.jdump, M15.git, M3.sha256

OUT = "results/m16_1"
P = "m16_1_"
PLAN = "artifacts/decisions/m16_1_plan.md"
DEV = "artifacts/decisions/m16_1_deviations.md"
QC = {"PLACEHOLDER_UNCALIBRATED": None, "CALIBRATED_THIRD_PARTY_M12_30": thresholds_mod.CALIBRATED_THIRD_PARTY_M12_30}
RULES = M152.RULES
TT_CENTRE = (104.37453, 21.52829)  # plan section 1 (m14_2_sites.csv, TT)
TT_SITE, TT_YEAR, TT_NODE = "TT", 2017, "HYD_TT_2017_k0"
T_FS_EXPECTED = "2017-10-10 22:00:00"
LSA = "artifacts/results/lsa2_8"
CLASSES_TIF, OUTSIDE_TIF = f"{LSA}/lsa2_8_classes_yenbai.tif", f"{LSA}/lsa2_8_outside_domain_yenbai.tif"
LSA_MANIFEST = f"{LSA}/lsa2_8_artifact_manifest.csv"
M1230, M126_A, M152_A = "artifacts/results/m12_30", "artifacts/results/m12_6", "artifacts/results/m15_2"
GPM_TT = "data/m14_2/gpm_TT.csv"
MAP_DOWNSCALE = 4  # output pixel = 4 x the source pixel (30 m) when warped to EPSG:4326
MAP_ALPHA = {"in_domain": 200, "outside_domain": 90}
PROV = {"node": "SIMULATED_SENSOR", "pukrongta": M126.TAGS["provenance"], "rain": "HISTORICAL_REMOTE_SENSING",
        "map": "HISTORICAL_EVENT", "model": "SIMULATED"}
VALID_PROV = {"PHYSICAL_SENSOR_LAB", "THIRD_PARTY_SENSOR", "SIMULATED_SENSOR", "HISTORICAL_REMOTE_SENSING",
              "HISTORICAL_EVENT"}
SCEN_PROV = {"TT_2017": PROV["node"], "MCC_S1": PROV["node"], "PUKRONGTA": PROV["pukrongta"]}
MANDATORY = ("Mức ghép là trạng thái hiển thị của một prototype; sự thật ở đây là FS < 1 của mô hình, không phải sạt "
             "lở thật.")
ORDER = {lv: k for k, lv in enumerate(LEVEL_ORDER)}
BPH, LOOK = M152.BPH, M152.LOOK
COLS = {  # timeline columns and dtypes (one schema for every part)
    "scenario": "string", "qc_thresholds": "string", "rule": "string", "node_id": "string", "site_id": "string",
    "spatial_class": "string", "outside_training_domain": "boolean", "timestamp": "datetime64[ns, UTC]",
    "value_20": "float64", "value_40": "float64", "value_60": "float64", "value_tilt": "float64",
    "rain_10min": "float64", "rain_72h": "float64",
    "quality_flag_20": "string", "quality_flag_40": "string", "quality_flag_60": "string", "quality_flag_tilt": "string",
    "health_20": "string", "health_40": "string", "health_60": "string", "health_tilt": "string",
    "ws_xt60": "float64", "ws_M": "float64", "ws_score": "float64", "w1_score": "float64", "w1_alarm": "boolean",
    "w3_score": "float64", "w3_alarm": "boolean", "wsr_score": "float64", "wsr_alarm": "boolean", "rain_ok": "boolean",
    "health_ok": "boolean", "temporal_class": "string", "level": "string", "provenance": "string",
    "transmission": "string", "rain_provenance": "string", "rain_source": "string", "spatial_provenance": "string",
    "source_scenario": "string", "stage": "string"}
SEQ = []


def mark(name):
    """Execution-order counter (m12_30 D6): order checks compare seq, never time.time()."""
    SEQ.append(name)
    log(f"MARK {len(SEQ) - 1} {name}")
    return len(SEQ) - 1


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


@contextlib.contextmanager
def qc_dict(thr):
    """run_pipeline inside the m15_2 module bound to thresholds=thr for the block (m12_28 m15_2_rerun pattern)."""
    M152.run_pipeline = functools.partial(run_pipeline, thresholds=thr)
    try:
        yield
    finally:
        M152.run_pipeline = run_pipeline


def col_equal(a, b):
    a, b = pd.Series(a).reset_index(drop=True), pd.Series(b).reset_index(drop=True)
    if len(a) != len(b):
        return False
    if pd.api.types.is_datetime64_any_dtype(a):
        return bool(np.array_equal(pd.DatetimeIndex(a).as_unit("ns").asi8, pd.DatetimeIndex(b).as_unit("ns").asi8))
    if pd.api.types.is_float_dtype(a) or pd.api.types.is_float_dtype(b):
        return M152.same_nan(a.astype(float), b.astype(float))
    obj = lambda s: s.astype(object).where(s.notna(), None).tolist()  # noqa: E731
    return obj(a) == obj(b)


# ----------------------------------------------------------------------------- G1 inputs
def check_inputs():
    """m14_2, m14_3, m14_4, m15_1 as m15_2 (its check_inputs); m15_2 against its mirror manifest; m12_30 and m12_6
    mirrors against results/ (no manifest, as m15_2 D2 did for m15_1); Pukrongta against the m12_2 INPUTS; lsa2_8
    rasters against lsa2_8_artifact_manifest.csv (SpatialLayer.from_tif raises on a mismatch)."""
    sha = M152.check_inputs()
    man = json.load(open(f"{M152_A}/m15_2_mirror_manifest.json", encoding="utf-8"))["files"]
    for f, v in man.items():
        sha[f"m15_2/{f}"] = {"sha256": sha256(f"results/m15_2/{f}"), "expected": v["sha256"]}
    for name, src in (("m12_30", "results/m12_30"), ("m12_6", "results/m12_6")):
        for f in sorted(os.listdir(f"artifacts/results/{name}")):
            sha[f"{name}/{f}"] = {"sha256": sha256(f"artifacts/results/{name}/{f}"), "expected": sha256(f"{src}/{f}")}
    for node in M126.NODES:
        fname, want = M126.tb.INPUTS[node]
        sha[f"pukrongta/{fname}"] = {"sha256": sha256(os.path.join(M126.tb.RAW, fname)), "expected": want}
    for v in sha.values():
        v["match"] = v["sha256"] == v["expected"]
    return sha


# ----------------------------------------------------------------------------- sites and map
def tt_sites(layer):
    """3 valid in-domain lsa2_8 pixels of class 1, 2, 3 nearest the Tram Tau centre (nearest_valid as m15_1)."""
    rows = []
    for code in M15.SITE_ORDER:
        s = layer.nearest_valid(*TT_CENTRE, code, in_domain=True)
        assert layer.class_at(s["lon"], s["lat"]) == CLASS_LABELS[code] and not layer.flags_at(s["lon"], s["lat"])
        rows.append({"site_id": f"TT_SITE_{CLASS_LABELS[code].upper()}", **s, "crs": str(layer.crs),
                     "rule": "valid in-domain pixel of the class nearest to the Tram Tau centre (m14_2_sites.csv TT; "
                             "pixel centre, Euclidean distance in the raster CRS)",
                     "centre_lon": TT_CENTRE[0], "centre_lat": TT_CENTRE[1], "provenance": PROV["map"]})
    return pd.DataFrame(rows)


def class_colors():
    """Class -> colour of the level of a healthy node with no detector on (matrix <class>_Low of warning_config)."""
    import yaml
    cfg = yaml.safe_load(open(M152.CONFIG, encoding="utf-8"))["warning_engine"]
    col = M15.level_colors()
    return {c: {"level": cfg["fusion_rules"]["matrix"][f"{c}_Low"], "color": col[cfg["fusion_rules"]["matrix"][f"{c}_Low"]]}
            for c in ("High", "Medium", "Low")}


def build_map(layer):
    """lsa2_8 classes 1-3 warped to EPSG:4326 (nearest), downscaled by MAP_DOWNSCALE, RGBA PNG + bounds."""
    import rasterio
    from matplotlib.colors import to_rgb
    from PIL import Image
    from rasterio.warp import Resampling, calculate_default_transform, reproject
    h, w = layer.classes.shape
    left, top = layer.transform.c, layer.transform.f
    right, bottom = left + w * layer.transform.a, top + h * layer.transform.e
    dt, dw, dh = calculate_default_transform(layer.crs, "EPSG:4326", w, h, left, bottom, right, top)
    dt = dt * rasterio.Affine.scale(MAP_DOWNSCALE)
    dw, dh = -(-dw // MAP_DOWNSCALE), -(-dh // MAP_DOWNSCALE)
    out = {}
    for name, src in (("classes", layer.classes), ("outside", layer.outside)):
        dst = np.zeros((dh, dw), dtype=np.uint8)
        reproject(src.astype(np.uint8), dst, src_transform=layer.transform, src_crs=layer.crs, dst_transform=dt,
                  dst_crs="EPSG:4326", resampling=Resampling.nearest, src_nodata=None, dst_nodata=0)
        out[name] = dst
    cc = class_colors()
    rgba = np.zeros((dh, dw, 4), dtype=np.uint8)
    for code, lab in CLASS_LABELS.items():
        m = out["classes"] == code
        rgba[m, :3] = (np.array(to_rgb(cc[lab]["color"])) * 255).round().astype(np.uint8)
        rgba[m, 3] = np.where(out["outside"][m] == 1, MAP_ALPHA["outside_domain"], MAP_ALPHA["in_domain"])
    Image.fromarray(rgba, "RGBA").save(os.path.join(OUT, P + "map.png"), optimize=True)
    west, north = dt.c, dt.f
    east, south = west + dw * dt.a, north + dh * dt.e
    bounds = {"crs": "EPSG:4326", "bounds_folium": [[south, west], [north, east]],
              "west": west, "south": south, "east": east, "north": north, "width_px": int(dw), "height_px": int(dh),
              "pixel_deg": [dt.a, -dt.e], "downscale_factor": MAP_DOWNSCALE, "resampling": "nearest",
              "source_crs": str(layer.crs), "source_shape": [h, w],
              "sources": {os.path.basename(p): v for p, v in layer.sources.items()},
              "class_colors": cc, "alpha": MAP_ALPHA, "class_0": "transparent (masked or outside the province)",
              "provenance": PROV["map"], "note": "relative susceptibility inside the province (lsa2_8), not a hazard map"}
    write_text(os.path.join(OUT, P + "map_bounds.json"), jdump(bounds, indent=2) + "\n")
    return bounds


def write_sites(sites_by_scen, nodes_by_scen):
    feats = []
    for scen, sites in sites_by_scen.items():
        for s in sites.to_dict("records"):
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [s["lon"], s["lat"]]},
                          "properties": {"scenario": scen, "site_id": s["site_id"], "spatial_class": s["class"],
                                         "class_code": int(s["class_code"]),
                                         "outside_training_domain": bool(s["outside_training_domain"]),
                                         "row": int(s["row"]), "col": int(s["col"]),
                                         "distance_km": float(s["distance_km"]), "node_ids": nodes_by_scen[scen],
                                         "node_provenance": SCEN_PROV[scen], "spatial_provenance": PROV["map"]}})
    write_text(os.path.join(OUT, P + "sites.geojson"),
               jdump({"type": "FeatureCollection", "features": feats}, indent=2) + "\n")


# ----------------------------------------------------------------------------- timeline parts
def extras(qc, nid, index, rain, st60):
    """Columns the m15_2 states do not carry: 20 / 40 cm channels, x~60 and M(t) of ws_score, 10-min rain."""
    g = qc[(qc["node_id"] == nid) & qc["sensor"].isin(["soil_moisture_20cm", "soil_moisture_40cm"])]
    out = pd.DataFrame({"node_id": nid, "timestamp": index})
    for tag in ("20", "40"):
        w = g[g["sensor"] == f"soil_moisture_{tag}cm"].set_index("timestamp").reindex(index)
        out[f"value_{tag}"] = w["value"].to_numpy(dtype=float)
        out[f"quality_flag_{tag}"] = w["quality_flag"].astype(object).where(w["quality_flag"].notna(), "MISSING").to_numpy()
        out[f"health_{tag}"] = w["health_state"].astype(object).where(w["health_state"].notna(), "MISSING").to_numpy()
    out["ws_xt60"], out["ws_M"], out["ws_score"] = det.ws_score(st60)
    out["rain_10min"] = np.asarray(rain, dtype=float) if rain is not None else np.nan
    return out


def typed(df):
    return df.reindex(columns=list(COLS)).astype(COLS)


def sim_timeline(scen, case, qc_name, qc, idx, rain, th, wsr_p, sites, src_scen, stage):
    states, tl = M152.states_and_timeline(case, qc, idx, rain, th, wsr_p, sites, src_scen)
    ex = pd.concat([extras(qc, n, ix, rain[n], states[("w1", n)]["value_60"].to_numpy()) for n, ix in idx.items()])
    tl = tl.merge(ex, on=["node_id", "timestamp"], how="left", validate="many_to_one")
    tl = tl.rename(columns={"scenario": "source_scenario"}).assign(
        scenario=scen, qc_thresholds=qc_name, transmission=M152.TRANSMISSION, stage=stage)
    return states, tl


def pukrongta(thr, qc_name, th, contract, registry, stage):
    """m12_6 replay (its build_envelopes, TAGS, 10 min); main() of m12_6 is not a function, so the 4 lines that build
    envelopes and call run_pipeline are written again (D-list). QC, health and W1 only."""
    code_of = {v["node_id"]: k for k, v in registry.items()}
    envs = [e for n in M126.NODES for e in M126.build_envelopes(M126.tb.load_native(n), code_of[n], contract)]
    pr = run_pipeline(envs, contract, registry, sampling_period=M126.SAMPLING_PERIOD, thresholds=thr, **M126.TAGS)
    qh = pr["qc_health"]
    parts, states = [], {}
    for n in M126.NODES:
        index = pd.DatetimeIndex(pr["grid"].loc[pr["grid"]["node_id"] == n, "timestamp"]).unique().sort_values()
        st = node_temporal_states(qh, n, index, th["W1_rho"], th["W3_tau"])
        ex = extras(qh, n, index, None, st["value_60"].to_numpy())
        t = st.merge(ex, on=["node_id", "timestamp"], validate="one_to_one").assign(
            w3_score=np.nan, w3_alarm=None, temporal_class=None, level=None, site_id=None, spatial_class="NONE",
            outside_training_domain=None, rule="w1", scenario="PUKRONGTA", qc_thresholds=qc_name,
            provenance=PROV["pukrongta"], transmission=M126.TAGS["transmission"], rain_provenance=None,
            rain_source=None, spatial_provenance=None, source_scenario="m12_6 replay", stage=stage)
        states[n] = t  # W3 and the class left empty here too (plan: QC, health, W1 only)
        parts.append(t)
    return pr, states, pd.concat(parts, ignore_index=True)


def m12_6_summaries(qh):
    """qc_summary and health state counts of m12_6 main() (not functions there; D-list)."""
    qs = qh.groupby(["node_id", "sensor", "qc_profile", "quality_flag", "quality_reason"]).size().rename("n").reset_index()
    hs = qh.groupby(["node_id", "sensor", "health_state"]).size().rename("n").reset_index()
    return qs, hs.rename(columns={"health_state": "value"})


# ----------------------------------------------------------------------------- gates
def gate_g2(tl, dev, last_rx):
    """MCC_S1, placeholder, both rules = m15_2 case A on every common column (NaN-aware); m15_2 'scenario' is
    m16_1 'source_scenario'; 'case' and 'stage' are not compared (D-list)."""
    ref = pd.read_parquet(f"{M152_A}/m15_2_fused_timeline.parquet")
    ref = ref[ref["case"] == "A"].rename(columns={"scenario": "source_scenario"})
    mine = tl.copy()
    if dev:  # common part, as m15_2 D7: the dev node up to its last received packet of the 30-day cut
        ref = ref[ref["node_id"].isin(mine["node_id"].unique()) & (ref["timestamp"] <= last_rx)]
        mine = mine[mine["timestamp"] <= last_rx]
    cols = [c for c in ref.columns if c not in ("case", "stage")]
    key = ["rule", "site_id", "node_id", "timestamp"]
    a = ref.sort_values(key).reset_index(drop=True)
    b = mine.sort_values(key).reset_index(drop=True)
    diff = [c for c in cols if not col_equal(a[c], b[c])] if len(a) == len(b) else cols
    ok = len(a) == len(b) and not diff
    return {"gate_id": "G2_MCC_S1_EQUALS_M15_2_CASE_A", "status": "PASS" if ok else "FAIL",
            "observed": {"rows_m15_2": len(a), "rows_m16_1": len(b), "columns_compared": cols, "columns_differ": diff,
                         "scope": f"common part up to {last_rx} (dev)" if dev else "3 S1 nodes x 3 sites x 60 d x 2 rules"}}


def g3_rows(case, states, tl, nodes, ref_rerun):
    wh = M152.wsr_health({case: states})
    deg = tl.assign(d=tl["level"] == NODE_DEGRADED).groupby(["rule", "node_id"])["d"].mean()
    rows = []
    for nid in nodes:
        r = wh[wh["node_id"] == nid].iloc[0].to_dict()
        for rule in RULES:
            r[f"node_degraded_share_rule_{rule}"] = (float(tl.loc[tl["rule"] == rule, "level"].eq(NODE_DEGRADED).mean())
                                                     if nid == "ALL" else float(deg[(rule, nid)]))
        ref = ref_rerun[(ref_rerun["case"] == case) & (ref_rerun["node_id"] == nid)].iloc[0].to_dict()
        cols = ["n_bins", "n_wsr_on", "n_wsr_on_health_ok", "n_wsr_on_rain_ok", "n_health_ok",
                "node_degraded_share_rule_w1", "node_degraded_share_rule_wsr"] + \
               sorted(c for c in set(ref) | set(r) if c.startswith(("qf60_", "health60_")))
        v = lambda d, c: 0.0 if pd.isna(d.get(c, 0)) else float(d.get(c, 0))  # noqa: E731
        # counts exact; shares to 1e-12 relative: m12_30 wrote them to CSV with 16 significant digits (D-list)
        bad = {c: (v(r, c), v(ref, c)) for c in cols
               if not (np.isclose(v(r, c), v(ref, c), rtol=1e-12, atol=0) if "share" in c else v(r, c) == v(ref, c))}
        rows.append({"check": "m12_30_m15_2_rerun", "case": case, "node_id": nid, "columns": cols, "differ": bad,
                     "pass": not bad})
    return rows


def gate_g3(st_mcc, tl_mcc, st_tt, tl_tt):
    cal = "CALIBRATED_THIRD_PARTY_M12_30"
    rr = pd.read_csv(f"{M1230}/m12_30_m15_2_rerun.csv")
    rr = rr[rr["thresholds"] == cal]
    rows = g3_rows("A", st_mcc, tl_mcc, ["ALL"] + sorted(tl_mcc["node_id"].unique()), rr)
    rows += g3_rows("B", st_tt, tl_tt, [TT_NODE], rr)  # TT_2017: the node row only (location-free part)
    s1 = pd.read_csv(f"{M1230}/m12_30_s1_fusion.csv")
    s1 = s1[s1["thresholds"] == cal]
    w1 = tl_mcc[tl_mcc["rule"] == "w1"]
    dur = M15.durations(w1)
    dur = dur[dur["node_id"] == "ALL"][["site_id", "level", "n_bins"]]
    dur = pd.concat([dur, pd.DataFrame([{"site_id": "ALL", "level": NODE_DEGRADED + "_share_all_bins",
                                         "n_bins": int((w1["level"] == NODE_DEGRADED).sum())}])])
    mm = s1.merge(dur, on=["site_id", "level"], suffixes=("_m12_30", "_m16_1"))
    ok_s1 = len(mm) == len(s1) == len(dur) and bool((mm["n_bins_m12_30"] == mm["n_bins_m16_1"]).all())
    rows.append({"check": "m12_30_s1_fusion (rule w1)", "n_rows": len(mm), "pass": ok_s1,
                 "differ": mm.loc[mm["n_bins_m12_30"] != mm["n_bins_m16_1"], ["site_id", "level"]].to_dict("records")})
    ok = all(r["pass"] for r in rows)
    return {"gate_id": "G3_M12_30_DICT_REPRODUCED", "status": "PASS" if ok else "FAIL", "observed": rows}


def gate_g4(item, ports_tt, g1c):
    ref = pd.read_csv(f"{M152_A}/m15_2_port_check.csv")
    ref = ref[(ref["check"] == "G1b_wsr_alarm_vs_m14_4") & ref["item"].str.startswith(TT_NODE + "|")]
    t_fs = [str(item["ts"][k]) for k in item["cell"]["k"]]
    g1b = [{"item": p["item"], "pass_vs_m14_4": p["pass"], "n_alarm_src": p["n_alarm_src"],
            "n_alarm_m15_2": int(ref.loc[ref["item"] == p["item"], "n_alarm_src"].iloc[0])} for p in ports_tt]
    ok = (t_fs == [T_FS_EXPECTED] and len(g1b) == len(ref) == 2
          and all(r["pass_vs_m14_4"] and r["n_alarm_src"] == r["n_alarm_m15_2"] for r in g1b)
          and len(g1c) == 1 and all(r["pass"] for r in g1c))
    return {"gate_id": "G4_TT_2017_TRUTH_AND_WSR", "status": "PASS" if ok else "FAIL",
            "observed": {"t_fs_utc": t_fs, "expected": T_FS_EXPECTED, "g1b_pre_pipeline": g1b, "g1c_m14_4_episodes": g1c}}


def gate_g6(tls, sites_by_scen):
    obs, ok = {}, True
    for (scen, qcn, rule), g in tls:
        o_ok, o = M15.gate_g3(g, sites_by_scen[scen])
        obs[f"{scen}|{qcn}|{rule}"] = o
        ok = ok and o_ok
    tt = sites_by_scen["TT_2017"]
    tt_ok = sorted(tt["class_code"]) == [1, 2, 3] and not tt["outside_training_domain"].any() and \
        list(tt["class"]) == [CLASS_LABELS[c] for c in tt["class_code"]]
    obs["TT_2017_sites"] = tt[["site_id", "class_code", "class", "outside_training_domain", "lon", "lat",
                               "distance_km"]].to_dict("records")
    return {"gate_id": "G6_CLASS_ORDER", "status": "PASS" if ok and tt_ok else "FAIL", "observed": obs}


def gate_g7(prov_rows, pipe_prov):
    pv = pd.DataFrame(prov_rows)
    checks = {
        "provenance_valid": bool(pv["provenance"].isin(VALID_PROV).all()),
        "one_provenance_per_scenario_node": bool(pv.groupby(["scenario", "node_id"])["provenance"].nunique().le(1).all()),
        "scenario_provenance": bool((pv["provenance"] == pv["scenario"].map(SCEN_PROV)).all()),
        "rain_provenance_valid": bool(pv["rain_provenance"].dropna().isin({PROV["rain"]}).all()),
        "spatial_provenance_valid": bool(pv["spatial_provenance"].dropna().isin({PROV["map"]}).all()),
        "pukrongta_no_rain_no_site": bool(pv.loc[pv["scenario"] == "PUKRONGTA", ["rain_provenance", "spatial_provenance"]]
                                         .isna().all().all()),
        "pipeline_provenance_equals_rows": all(v == [SCEN_PROV[s]] for s, v in pipe_prov.items())}
    t = subprocess.run([sys.executable, "-X", "faulthandler", "-m", "pytest", "tests/", "-q", "-rf", "-p",
                        "no:cacheprovider"], capture_output=True, text=True)
    lines = t.stdout.strip().splitlines() or [""]
    r = {"returncode": t.returncode, "summary": lines[-1], "failed": [x for x in lines if x.startswith("FAILED")],
         "stderr_tail": t.stderr.strip().splitlines()[-25:] if t.returncode else []}
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    ok = all(checks.values()) and r["returncode"] == 0 and sm.returncode == 0
    return {"gate_id": "G7_PROVENANCE_TESTS", "status": "PASS" if ok else "FAIL",
            "observed": {"checks": checks, "combinations": pv.drop_duplicates().to_dict("records"),
                         "pipeline_provenance": pipe_prov, "pytest": r, "smoke_returncode": sm.returncode,
                         "smoke_tail": sm.stdout.strip().splitlines()[-3:]}}


# ----------------------------------------------------------------------------- descriptive tables
def alarm_episodes(scen, qcn, rule, nid, st):
    rows = []
    ts = st["timestamp"].to_numpy()
    for name in ("w1", "w3", "wsr"):
        col = st.get(f"{name}_alarm")
        if col is None or col.isna().all():
            continue
        for s, e in det.episodes(col.fillna(False).to_numpy(bool)):
            rows.append({"scenario": scen, "qc_thresholds": qcn, "rule": rule, "node_id": nid, "kind": "ALARM",
                         "detector": name.upper(), "start_utc": pd.Timestamp(ts[s]), "end_utc": pd.Timestamp(ts[e]),
                         "start_bin": s, "end_bin": e, "n_bins_on": int(col.iloc[s:e + 1].fillna(False).sum()),
                         "rule_note": "detectors.episodes: a new episode after 6 h without alarm (raw alarm, before "
                                      "health)"})
    return rows


def fs_episodes(item):
    """FS < 1 episodes of the main config: start = m14_3 danger start (t_FS), end = last hour of that FS < 1 run."""
    fs, rows = item["cell"]["fs"], []
    below = fs < 1.0
    for k in item["cell"]["k"]:
        e = int(k)
        while e + 1 < len(fs) and below[e + 1]:
            e += 1
        rows.append({"scenario": "TT_2017", "qc_thresholds": "n/a (model output)", "rule": "n/a", "node_id": TT_NODE,
                     "kind": "FS_LT_1", "detector": "FS (m14_2 main config)",
                     "start_utc": pd.Timestamp(item["ts"][k], tz="UTC"), "end_utc": pd.Timestamp(item["ts"][e], tz="UTC"), "start_bin": int(BPH * (k + 1) - 1), "end_bin": int(BPH * (e + 1) - 1),
                     "n_bins_on": int(BPH * (e - k + 1)), "rule_note": "m14_3 danger_starts; end = last consecutive "
                                                                       "hour with FS < 1; truth is a model output"})
    return rows


def truth_table(item):
    fs, ts = item["cell"]["fs"], item["ts"]
    _, _, mask = M2.season_axis(TT_YEAR, len(fs))
    t_fs = [ts[k] for k in item["cell"]["k"]]
    return pd.DataFrame({"timestamp_utc": pd.DatetimeIndex(ts).tz_localize("UTC"), "hour_k": np.arange(len(fs)),
                         "bin_end_of_hour": BPH * (np.arange(len(fs)) + 1) - 1, "fs": fs, "fs_lt_1": fs < 1.0,
                         "in_analysis_season": np.asarray(mask), "is_t_fs": pd.DatetimeIndex(ts).isin(t_fs),
                         "t_fs_utc": str(t_fs[0]), "node_id": TT_NODE, "run": item["t"]["name"],
                         "config": jdump(M2.MAIN), "provenance": PROV["model"],
                         "source": "m14_2 HYDRUS-1D main config (c' 5, phi' 30, beta p50, z 150) via m14_3 truth_cells"})


def milestones(item, states, tl, sites, qcn, r_mm):
    b = int(item["cell"]["b"][0])
    lo = b - LOOK
    st = states[("wsr", TT_NODE)]
    ix = st["timestamp"]
    base = {"scenario": "TT_2017", "node_id": TT_NODE, "qc_thresholds": qcn, "rule": "wsr",
            "t_fs_utc": str(item["ts"][item["cell"]["k"][0]]), "window": "[t_FS - 72 h, t_FS] = bins [b - 432, b]"}

    def row(name, k, site=None, cls=None, value=None):
        ok = k is not None
        return {**base, "milestone": name, "site_id": site, "spatial_class": cls, "bin": k if ok else None,
                "bin_timestamp_utc": ix.iloc[k] if ok else None, "lead_h": (b - k) / BPH if ok else None,
                "value": value, "health_ok_at_bin": bool(st["health_ok"].iloc[k]) if ok else None}

    first = lambda m: int(lo + np.flatnonzero(m)[0]) if np.any(m) else None  # noqa: E731
    r72 = st["rain_72h"].to_numpy()[lo:b + 1]
    k_r = first(r72 >= r_mm)
    k_w = first(st["wsr_alarm"].to_numpy(bool)[lo:b + 1])
    rows = [row("T_FS_MINUS_72H", lo, value=float(r72[0])), row("R72_GE_80MM_FIRST", k_r,
                                                                   value=None if k_r is None else float(st["rain_72h"].iloc[k_r])),
            row("WSR_ON_FIRST", k_w)]
    for s in sites.to_dict("records"):
        lv = tl[(tl["rule"] == "wsr") & (tl["site_id"] == s["site_id"])].sort_values("timestamp")["level"].to_numpy()
        k_a = first([ORDER.get(x, -1) >= ORDER["ADVISORY"] for x in lv[lo:b + 1]])
        rows.append(row("LEVEL_GE_ADVISORY_FIRST", k_a, s["site_id"], s["class"], None if k_a is None else lv[k_a]))
    rows.append(row("T_FS", b, value=float(item["cell"]["fs"][item["cell"]["k"][0]])))
    return rows


# ----------------------------------------------------------------------------- main
def build(stage, out=None):
    """Everything except the pytest / smoke part of G7; returns what main needs, so the nodes, states and pipeline
    frames are freed before the test subprocesses start (D-list: the pytest child crashed under a heavy parent)."""
    global OUT
    dev = stage == "dev"
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    parts_dir = os.path.join(OUT, "_parts")
    os.makedirs(parts_dir, exist_ok=True)
    t0 = time.time()
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    dirty = git("status", "--porcelain", "--", "src", "config", "experiments", "tests")
    log(f"m16_1 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; "
        f"src/config/experiments/tests uncommitted changes: {'yes' if dirty else 'none'}")
    gates = []

    # ---- G1 inputs, spatial layer, sites, WSR parameters
    sha = check_inputs()
    log(f"inputs SHA256: {sum(v['match'] for v in sha.values())}/{len(sha)} match")
    layer = SpatialLayer.from_tif(CLASSES_TIF, OUTSIDE_TIF, LSA_MANIFEST)  # ValueError (stop) on a SHA256 mismatch
    for p, h in layer.sources.items():
        sha[f"lsa2_8/{os.path.basename(p)}"] = {"sha256": h, "expected": "lsa2_8_artifact_manifest.csv", "match": True}
    bad = [f for f, v in sha.items() if not v["match"]]
    if bad:
        raise SystemExit(f"input SHA256 mismatch {bad}: stop")
    ok_d, obs_d, wsr_p = M152.wsr_params()
    if not ok_d:
        raise SystemExit("warning_config.yaml WSR != m14_4_selected.json: stop, do not re-select")
    sim = load_simulator_config()
    th = sim["thresholds"]["per_site"][M15.SITE]
    sites = {"MCC_S1": pd.read_csv(M152.M151_SITES)}
    if not dev:
        sites["TT_2017"] = tt_sites(layer)
        log(f"TT_2017 sites: {jdump(sites['TT_2017'][['site_id', 'row', 'col', 'lon', 'lat', 'distance_km']].to_dict('records'))}")
    scenarios = ["MCC_S1"] if dev else ["TT_2017", "MCC_S1", "PUKRONGTA"]
    qcs = ["PLACEHOLDER_UNCALIBRATED"] if dev else list(QC)
    cfg = {"stage": stage, "plan_commit": plan_commit, "deviations_commit": dev_commit,
           "inputs_sha256": {f: v["sha256"] for f, v in sha.items()},
           "recorded_without_manifest": {GPM_TT: sha256(GPM_TT)} if not dev else {},
           "scenarios": scenarios, "qc_thresholds": {k: QC[k] for k in qcs}, "rules": RULES,
           "wsr": wsr_p, "w1_w3": th, "w1_w3_source": "config/simulator_v1.yaml thresholds.per_site.YenBai_001",
           "sites": {k: v.drop(columns=["rule"]).to_dict("records") for k, v in sites.items()},
           "tt_centre": TT_CENTRE, "t_fs_expected": T_FS_EXPECTED,
           "map": {"downscale_factor": MAP_DOWNSCALE, "alpha": MAP_ALPHA, "crs": "EPSG:4326", "resampling": "nearest"},
           "dev": "MCC_S1, node S1_9974, first 30 days, PLACEHOLDER_UNCALIBRATED (m15_2 case_a dev)" if dev else None,
           "provenance": PROV, "statement": MANDATORY}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    seq_cfg = mark("experiment config written")

    # ---- nodes (built once; QC dicts only change run_pipeline)
    seq_nodes = mark("nodes start")
    nodes_a, index_a, envs_a, rain_a, idx_a, same, last_rx = M152.case_a(dev, sim)
    log(f"MCC_S1 nodes {list(idx_a)}; equal to m13_1 S1: {same}")
    if not dev:
        nodes_b, items, envs_b, rain_b, idx_b, ports_b, _ = M152.case_b(M152.context(sim, th), wsr_p)
        item = next(it for it in items if it["t"]["site"] == TT_SITE and int(it["t"]["year"]) == TT_YEAR)
        ports_tt = [p for p in ports_b if p["item"].startswith(TT_NODE + "|")]
        g1c = M152.gate_g1c([item], wsr_p)
        log(f"TT_2017 node {item['node'].node_id}; t_FS {[str(item['ts'][k]) for k in item['cell']['k']]}")
    gates.append({"gate_id": "G1_INPUTS", "status": "PASS" if seq_cfg < seq_nodes else "FAIL",
                  "observed": {"n_files": len(sha), "n_match": sum(v["match"] for v in sha.values()),
                               "files": sha, "order": {"experiment_config_written": seq_cfg, "nodes_start": seq_nodes},
                               "wsr_params_vs_m14_4_selected": obs_d["checks"],
                               "recorded_without_manifest": cfg["recorded_without_manifest"]}})
    log(f"G1 {gates[-1]['status']}")

    # ---- scenario x QC parts
    part_files, prov_rows, pipe_prov, g6_groups = [], [], {}, []
    keep = {}  # (scen, qc) -> (states, timeline) kept only for the small location-free checks of G3, milestones
    epi, durs, miles = [], [], []
    contract, registry = load_contract(), load_registry()
    for scen in scenarios:
        for qcn in qcs:
            thr = QC[qcn]
            if scen == "MCC_S1":
                with qc_dict(thr):
                    qc, _ = M152.pipeline(nodes_a, envs_a)
                st, tl = sim_timeline(scen, "A", qcn, qc, idx_a, rain_a, th, wsr_p, sites[scen],
                                      {n: M15.SCENARIO for n in idx_a}, stage)
            elif scen == "TT_2017":
                with qc_dict(thr):
                    qc, _ = M152.pipeline(nodes_b, envs_b)  # the 3 case B nodes in one run, as m15_2
                st, tl = sim_timeline(scen, "B", qcn, qc, {TT_NODE: idx_b[TT_NODE]}, {TT_NODE: rain_b[TT_NODE]}, th,
                                      wsr_p, sites[scen], {TT_NODE: item["t"]["name"]}, stage)
                miles += milestones(item, st, tl, sites[scen], qcn, wsr_p["r_mm"])
            else:
                pr, st_p, tl = pukrongta(thr, qcn, th, contract, registry, stage)
                qc = pr["qc_health"]
                if qcn == "PLACEHOLDER_UNCALIBRATED":
                    keep["G5"] = m12_6_summaries(qc)
                st = {("w1", n): s for n, s in st_p.items()}
            pipe_prov[scen] = sorted(set(pipe_prov.get(scen, [])) | set(map(str, qc.loc[
                qc["node_id"].isin(tl["node_id"].unique()), "provenance"].unique())))
            if scen != "PUKRONGTA":
                g6_groups += [((scen, qcn, r), g) for r, g in tl.groupby("rule", sort=True)]
                durs.append(pd.concat([M15.durations(g).assign(rule=r) for r, g in tl.groupby("rule", sort=True)])
                            .assign(scenario=scen, qc_thresholds=qcn))
                if scen == "MCC_S1" and qcn == "PLACEHOLDER_UNCALIBRATED":
                    gates.append(gate_g2(tl, dev, last_rx))
                    log(f"G2 {gates[-1]['status']}: {jdump({k: v for k, v in gates[-1]['observed'].items() if k != 'columns_compared'})}")
                if qcn == "CALIBRATED_THIRD_PARTY_M12_30":
                    keep[scen] = (st, tl)
            for (rule, n), s in st.items():
                epi += alarm_episodes(scen, qcn, rule, n, s)
            prov_rows += tl[["scenario", "node_id", "provenance", "rain_provenance", "spatial_provenance"]] \
                .drop_duplicates().astype(object).where(lambda d: d.notna(), None).to_dict("records")
            f = os.path.join(parts_dir, f"{scen}__{qcn}.parquet")
            typed(tl).to_parquet(f, index=False)
            part_files.append(f)
            log(f"part {scen} | {qcn}: {len(tl)} rows -> {f}")
            del tl, st, qc

    # ---- merge parts into one parquet (streamed: one part in memory at a time)
    import pyarrow.parquet as pq
    tl_path = os.path.join(OUT, P + "timeline.parquet")
    writer, n_rows = None, 0
    for f in part_files:
        t = pq.read_table(f)
        writer = writer or pq.ParquetWriter(tl_path, t.schema, compression="zstd")
        writer.write_table(t.cast(writer.schema))
        n_rows += t.num_rows
    writer.close()
    shutil.rmtree(parts_dir)
    log(f"timeline: {n_rows} rows, {os.path.getsize(tl_path) / 1e6:.1f} MB")

    # ---- gates G3-G6 and descriptive tables
    if dev:
        for gid in ("G3_M12_30_DICT_REPRODUCED", "G4_TT_2017_TRUTH_AND_WSR", "G5_PUKRONGTA_EQUALS_M12_6",
                    "G6_CLASS_ORDER"):
            gates.append({"gate_id": gid, "status": "NOT_APPLICABLE", "observed": "dev checks G1, G2, G7 only (plan 3)"})
    else:
        gates.append(gate_g3(keep["MCC_S1"][0], keep["MCC_S1"][1], keep["TT_2017"][0], keep["TT_2017"][1]))
        log(f"G3 {gates[-1]['status']}")
        gates.append(gate_g4(item, ports_tt, g1c))
        log(f"G4 {gates[-1]['status']}: {jdump(gates[-1]['observed'])}")
        qs, hs = keep["G5"]
        rq = pd.read_csv(f"{M126_A}/m12_6_qc_summary.csv")
        rh = pd.read_csv(f"{M126_A}/m12_6_health_summary.csv")
        rh = rh[rh["kind"] == "state"].drop(columns="kind")
        kq, kh = ["node_id", "sensor", "qc_profile", "quality_flag", "quality_reason"], ["node_id", "sensor", "value"]
        mq = rq.merge(qs, on=kq, how="outer", suffixes=("_m12_6", "_m16_1"), indicator=True)
        mh = rh.merge(hs, on=kh, how="outer", suffixes=("_m12_6", "_m16_1"), indicator=True)
        dq = mq[(mq["_merge"] != "both") | (mq["n_m12_6"] != mq["n_m16_1"])]
        dh = mh[(mh["_merge"] != "both") | (mh["n_m12_6"] != mh["n_m16_1"])]
        gates.append({"gate_id": "G5_PUKRONGTA_EQUALS_M12_6", "status": "PASS" if dq.empty and dh.empty else "FAIL",
                      "observed": {"qc_rows": len(mq), "qc_differ": dq[kq].astype(str).to_dict("records"),
                                   "health_state_rows": len(mh), "health_differ": dh[kh].astype(str).to_dict("records"),
                                   "qc_thresholds": "PLACEHOLDER_UNCALIBRATED"}})
        log(f"G5 {gates[-1]['status']}: qc rows {len(mq)}, health rows {len(mh)}")
        gates.append(gate_g6(g6_groups, sites))
        log(f"G6 {gates[-1]['status']}")
        epi += fs_episodes(item)
        truth_table(item).to_parquet(os.path.join(OUT, P + "truth.parquet"), index=False)
        write_csv(pd.DataFrame(miles), "milestones.csv")
        build_map(layer)
        write_sites(sites, {"MCC_S1": sorted(idx_a), "TT_2017": [TT_NODE]})
    del g6_groups, keep
    write_csv(pd.DataFrame(epi), "episodes.csv")
    write_csv(pd.concat(durs, ignore_index=True), "level_durations.csv")
    return {"gates": gates, "prov_rows": prov_rows, "pipe_prov": pipe_prov, "n_rows": n_rows, "t0": t0,
            "plan_commit": plan_commit, "dev_commit": dev_commit}


def main(stage, out=None):
    import gc
    b = build(stage, out)
    gc.collect()
    gates, n_rows, t0, plan_commit, dev_commit = b["gates"], b["n_rows"], b["t0"], b["plan_commit"], b["dev_commit"]
    mark("data built, memory released; tests start")
    gates.append(gate_g7(b["prov_rows"], b["pipe_prov"]))
    log(f"G7 {gates[-1]['status']}: {jdump(gates[-1]['observed']['checks'])}; "
        f"{gates[-1]['observed']['pytest']['summary']}; smoke rc {gates[-1]['observed']['smoke_returncode']}")

    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] in ("PASS", "NOT_APPLICABLE") for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m16_1", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates, "timeline_rows": n_rows,
                      "mandatory_sentence": MANDATORY}, indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "rasterio", "pyarrow", "PyYAML",
                                                            "pillow", "matplotlib")},
           "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t0, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    log(f"m16_1 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t0:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(M15.LOG) + "\n")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m16_1/m16_1_report.md first")
    dst = "artifacts/results/m16_1"
    os.makedirs(dst, exist_ok=True)
    allf = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in allf if os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]  # hash only
    for f in allf:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "not_mirrored_over_10MB": big,
         "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(os.path.join(OUT, f))}
                   for f in allf}}, indent=2) + "\n")
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(allf) - len(big)} files to {dst}; hash only: {big}")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "dev":
        if not a.out:
            raise SystemExit("--stage dev needs --out outside results/m16_1")
        main("dev", a.out)
    elif a.stage == "official":
        main("official")
    else:
        ap.error("--stage or --mirror")
