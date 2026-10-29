"""m13_1: gates G1-G5 of the simulator and W1/W3 port to src/, and the replay scenario S1 (MCC_2017-08-02).

Plan: artifacts/decisions/m13_1_plan.md; deviations: artifacts/decisions/m13_1_deviations.md.
The simulator and detectors under test are src/iot/simulator and src/temporal/warning/detectors.py. This script imports
the m12 scripts only as references: windows (m12_13 windows13), the danger events and scoring (m12_8 danger_events,
score_events, aggregate_rel; m12_7 score_node, aggregate) and the seed lists. Nothing is re-selected: thresholds and
per-site m are read from config/simulator_v1.yaml (D1, D2).
Provenance: GPM IMERG rain HISTORICAL_REMOTE_SENSING; nodes, events and alarms SIMULATED_SENSOR. A simulated failure
is the model's (theta_crit, D_fail), not a real event. Experimental prototype; no operational claim.

Run from the repo root:
    python experiments/iot/m13/run_m13_1_port.py --stage dev --out <scratch dir> --fixtures <dev fixture dir>
    python experiments/iot/m13/run_m13_1_port.py --stage official     # writes results/m13_1/
    python experiments/iot/m13/run_m13_1_port.py --mirror             # after the report: mirror to artifacts/, reports/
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
from pyproj import Geod

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))
sys.path.insert(0, os.path.abspath("tests/iot"))

import m13_golden  # noqa: E402  (G1 comparator, tests/iot/m13_golden.py)
import run_m12_14_tstar_fix as m14  # noqa: E402  (reference only: windows, seeds, scoring; unchanged)
from src.iot.ingestion.contract_v2 import load_contract  # noqa: E402
from src.iot.pipeline import run_pipeline  # noqa: E402
from src.iot.simulator import rain as rain_mod  # noqa: E402
from src.iot.simulator.export import (SIMULATED_SENSORS, TRANSMISSION, channels, sim_registry,  # noqa: E402
                                      to_envelopes)
from src.iot.simulator.node import SIM_START, NodeConfig, load_scenarios, scenario_configs, simulate_node  # noqa: E402
from src.iot.simulator.params import PROV_SIM, SIM_RANGES, load_simulator_config  # noqa: E402
from src.iot.ingestion.payload_v2 import SENSORS  # noqa: E402
from src.temporal.warning.detectors import episode_starts, episodes, w1_relative, w3_tilt  # noqa: E402

m13, m11, m10, m8, m7 = m14.m13, m14.m11, m14.m10, m14.m8, m14.m7
OUT = "results/m13_1"
P = "m13_1_"
PLAN = "artifacts/decisions/m13_1_plan.md"
DEV = "artifacts/decisions/m13_1_deviations.md"
M14 = "artifacts/results/m12_14"
LSA25_POS = "artifacts/results/lsa2_5/lsa2_5_explore_20170802_positives.parquet"
SITES = m14.SITES
RS_GPM = rain_mod.RS_GPM
TOL = m13_golden.TOL
# seeds (plan section 4): i in 24-39 as m12_13 / m12_14 (VAL and TEST_IN ranges of m12_7, no TEST_OUT)
IDX = (24, 40)
G2_N, G2_BASES = 100, [9700 + 20 * j for j in range(7)]
G4_BASE, G4_IDX = 9900, range(24, 30)
DEV_BASE = 9600
YEARS_G2 = list(range(2010, 2024))
YEARS_G4 = list(range(2017, 2023))
DEV_YEARS = [2017, 2018]
M12_15_23_SEEDS = (set(range(3000, 3048)) | set(range(5000, 7048)) | set(range(8024, 8248))
                   | set(range(9000, 9048)))  # plans m12_15-m12_23 reuse these sets (no new node seeds)
SCENARIO, MAX_KM = "MCC_2017-08-02", 15.0
ALLOWED_QUARANTINE = {"DUPLICATE", "TIMESTAMP_COLLISION"}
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


def feq(a, b):
    """NaN-aware float equality within TOL."""
    a, b = float(a), float(b)
    return (np.isnan(a) and np.isnan(b)) or abs(a - b) <= TOL


# ----------------------------------------------------------------------------- seeds
def used_seeds():
    """USED_SEEDS of m12_13 and m12_14, the m12_14 CAL/VAL/TEST and dev seeds, and the m12_15-m12_23 sets."""
    s = set(m14.USED_SEEDS) | set(m13.USED_SEEDS) | M12_15_23_SEEDS
    s |= {sb + i for v in m14.NODE_SETS.values() for sb in v for i in range(*m14.IDX)}
    s |= {sb + i for v in m14.DEV_SETS.values() for sb in v for i in range(*m14.IDX)}
    s |= {sb + i for v in m13.NODE_SETS.values() for sb in v for i in range(*m13.IDX)}
    return s


def g2_specs(dev):
    if dev:
        return [(DEV_BASE, i) for i in range(*IDX)]
    out = [(b, i) for b in G2_BASES for i in range(*IDX)]
    return out[:G2_N]


def g4_specs(dev):
    return [(DEV_BASE if dev else G4_BASE, i) for i in G4_IDX]


def windows(specs, years):
    """Node k: site k mod 3, year (k // 3) mod |years|, start by the m12_10 rule (rng(10000 + seed))."""
    rows = []
    for k, (sb, i) in enumerate(specs):
        seed = sb + i
        year = years[(k // 3) % len(years)]
        start, off = rain_mod.window_start(seed, year)
        rows.append({"seed_base": sb, "i": i, "seed": seed, "site": SITES[k % 3], "year": year,
                     "start_date": str(start.date()), "start_offset_days": off})
    return rows


# ----------------------------------------------------------------------------- G1
def gate_g1(fixture_dir):
    _, _, par, man = m13_golden.load_fixtures(fixture_dir)
    import hashlib
    sha_ok = all(hashlib.sha256(open(os.path.join(fixture_dir, f), "rb").read()).hexdigest() == h
                 for f, h in man["sha256"].items())
    rows = [k for k, b in enumerate(par["branch"]) if b in ("P", "C")]
    eq = m13_golden.run_equivalence(fixture_dir, rows=rows)
    eq = eq.assign(provenance=PROV_SIM, rain_source=RS_GPM)
    first = None
    for f in m13_golden.ORDER:
        bad = eq[(eq["field"] == f) & ~eq["equal"]]
        if len(bad):
            first = {"field": f, "node_id": bad.iloc[0]["node_id"], "branch": bad.iloc[0]["branch"],
                     "first_bin": int(bad.iloc[0]["first_bin"]), "detail": bad.iloc[0]["detail"]}
            break
    obs = {"fixture_dir": fixture_dir, "fixture_stage": man["stage"], "fixture_sha256_ok": bool(sha_ok),
           "n_nodes": int(eq[["node_id", "branch"]].drop_duplicates().shape[0]),
           "seeds": sorted({int(s) for s in eq["seed"]}), "branches": sorted(set(eq["branch"])),
           "n_fields_compared": len(eq), "n_not_equal": int((~eq["equal"]).sum()),
           "all_exact": bool(eq["exact"].all()), "max_abs_diff": float(np.nanmax(eq["max_abs_diff"].to_numpy(dtype=float))),
           "tolerance": TOL, "first_mismatch": first}
    ok = sha_ok and obs["n_not_equal"] == 0
    return ok, obs, eq


# ----------------------------------------------------------------------------- G2
def gate_g2(dev, sim):
    rows, n_assert, n_theta0 = [], 0, 0
    for w in windows(g2_specs(dev), DEV_YEARS if dev else YEARS_G2):
        rec = {**w, "branch": "C"}
        try:
            nd = simulate_node(NodeConfig(i=w["i"], seed_base=w["seed_base"], branch="C", site=w["site"],
                                          start_date=w["start_date"], year=w["year"]), sim)
        except AssertionError as e:  # water balance or theta bound assertion of hydrology
            n_assert += 1
            rows.append({**rec, "status": f"ASSERTION:{e}"})
            continue
        except ValueError as e:  # theta0 > theta_s in constrain
            n_theta0 += 1
            rows.append({**rec, "status": f"THETA0_GT_THETA_S:{e}"})
            continue
        p = nd.params
        ts = np.array([p["theta_s_20"], p["theta_s_40"], p["theta_s_60"]])
        tmax = nd.theta.max(axis=0)
        rows.append({**rec, "status": "OK", "failed": nd.failed, "n_bins": nd.n,
                     "theta_max_20": tmax[0], "theta_max_40": tmax[1], "theta_max_60": tmax[2],
                     "theta_s_20": ts[0], "theta_s_40": ts[1], "theta_s_60": ts[2],
                     "theta_le_theta_s": bool((tmax <= ts + 1e-9).all()), "theta_s_le_98": bool(ts.max() <= SIM_RANGES["sat_max"]),
                     "rain_in_mm": p["rain_in_mm"], "runoff_mm": p["runoff_mm"], "et_mm": p["et_mm"],
                     "deep_mm": p["deep_mm"]})
    df = pd.DataFrame(rows)
    okr = df[df["status"] == "OK"]
    obs = {"n_nodes": len(df), "n_ok": len(okr), "n_hydrology_assertion": n_assert, "n_theta0_gt_theta_s": n_theta0,
           "theta_le_theta_s_all": bool(okr["theta_le_theta_s"].all()), "theta_s_le_98_all": bool(okr["theta_s_le_98"].all()),
           "n_failed": int(okr["failed"].sum()), "seeds": [int(df["seed"].min()), int(df["seed"].max())],
           "sites": df["site"].value_counts().to_dict(),
           "note": "water balance and theta bounds: the assertions of hydrology (|balance| < 1e-6 max(1, rain in)) on "
                   "every node; a node that raised is counted, not dropped"}
    ok = len(okr) == len(df) and obs["theta_le_theta_s_all"] and obs["theta_s_le_98_all"]
    return ok, obs, df


# ----------------------------------------------------------------------------- G3
def m14_test_nodes(sim):
    w = m13.windows13({"TEST": m14.NODE_SETS["TEST"]}, m14.YEARS)
    nodes = []
    for r in w.to_dict("records"):
        nd = simulate_node(NodeConfig(i=r["i"], seed_base=r["seed_base"], branch="C", site=r["site"],
                                      start_date=r["start_date"], year=r["year"], start_utc=SIM_START,
                                      node_id=f"V14C_{r['seed']}"), sim)
        nodes.append(nd)
    return nodes


def score(nodes, det, thr, ev):
    """src detector alarms scored with the unchanged m12_8 / m12_7 rules. Returns (event rows, node rows, aggregate)."""
    er, nrows = [], []
    for nd in nodes:
        if det == "W1":
            _, a = w1_relative(nd.X[:, 2], thr)
            rows, nr_ = m8.score_events(a, ev[nd.node_id], nd.n)
            base = {"node_id": nd.node_id, "seed": nd.seed, "failed": nd.failed}
            er += [{**base, **r} for r in rows]
            nrows.append({**base, "n_bins": nd.n, **nr_})
        else:
            _, a = w3_tilt(nd.tilt, thr)
            nrows.append({"node_id": nd.node_id, "seed": nd.seed, "failed": nd.failed, "n_bins": nd.n,
                          **m7.score_node(episode_starts(a), nd.failed, nd.n)})
    if det == "W1":
        return er, nrows, m8.aggregate_rel(er, nrows)
    return nrows, nrows, m7.aggregate(nrows)


W1_METRICS = ["n_nodes", "n_events", "n_excluded", "n_detected", "detection_rate", "lead_h_median", "lead_h_p25",
              "n_false_alarms", "node_days", "fa_per_30d", "fa_time_frac"]
W3_METRICS = ["n_nodes", "n_failed", "n_detected", "detection_rate", "lead_h_median", "lead_h_p25",
              "lead_h_median_miss0", "n_false_alarms", "node_days", "fa_per_30d"]
TM_METRICS = {"n_events_or_failures": None, "n_detected": "n_detected", "detection_rate": "detection_rate",
              "lead_h_median": "lead_h_median", "fa_per_30d": "fa_per_30d", "fa_time_frac": "fa_time_frac"}


def gate_g3(sim):
    nodes = m14_test_nodes(sim)
    ev = {nd.node_id: m8.danger_events(nd.theta[:, 2], nd.params["theta_crit"]) for nd in nodes}
    th = sim["thresholds"]
    summ = pd.read_csv(os.path.join(M14, "m12_14_summary.csv"), float_precision="round_trip")
    tm = pd.read_csv(os.path.join(M14, "m12_14_transfer_matrix.csv"), float_precision="round_trip")
    wev = pd.read_csv(os.path.join(M14, "m12_14_warning_events.csv"), float_precision="round_trip")
    wnd = pd.read_csv(os.path.join(M14, "m12_14_warning_nodes.csv"), float_precision="round_trip")
    rows = []

    def add(tset, det, scope, metric, got, ref):
        rows.append({"threshold_set": tset, "detector": det, "scope": scope, "metric": metric, "src": got,
                     "m12_14": ref, "equal": feq(got, ref)})

    # pooled thresholds (pooled.C) -> m12_14_summary.csv (scope ALL and per site), warning_events, warning_nodes
    for det, key, mets in (("W1", "W1_rho", W1_METRICS), ("W3", "W3_tau", W3_METRICS)):
        thr = th["pooled"][key]
        for scope in ["ALL"] + SITES:
            ns = nodes if scope == "ALL" else [nd for nd in nodes if nd.site == scope]
            er, nrows, ag = score(ns, det, thr, ev)
            ref = summ[(summ["part"] == "warning") & (summ["branch"] == "C") & (summ["scope"] == scope)
                       & (summ["detector"] == det)].iloc[0]
            add("pooled", det, scope, "threshold", thr, ref["threshold"])
            for mt in mets:
                add("pooled", det, scope, mt, ag[mt], ref[mt])
            if scope != "ALL":
                continue
            rn = wnd[(wnd["branch"] == "C") & (wnd["detector"] == det)].set_index("node_id")
            cols = ["n_episodes", "n_fa", "fa_bins", "outside_bins"] if det == "W1" else ["n_fa", "detected", "lead_h"]
            n_bad = sum(not feq(r[c], rn.loc[r["node_id"], c]) for r in nrows for c in cols)
            add("pooled", det, "ALL", f"node_rows_mismatch({','.join(cols)})", n_bad, 0)
            if det == "W1":
                re_ = wev[(wev["branch"] == "C") & (wev["detector"] == "W1")]
                got = pd.DataFrame(er)[["node_id", "t_c", "t_e", "excluded", "detected", "lead_h", "episode_start"]]
                ref_ = re_[got.columns].reset_index(drop=True)
                same = len(got) == len(ref_) and all(
                    all(feq(a, b) for a, b in zip(got[c].astype(float), ref_[c].astype(float))) if c != "node_id"
                    else list(got[c]) == list(ref_[c]) for c in got.columns)
                add("pooled", "W1", "ALL", "event_rows_equal_warning_events_csv", float(same), 1.0)
    # per-site thresholds (per_site.C, D2) -> m12_14_transfer_matrix.csv (branch C, every A -> B)
    for det, key in (("W1", "W1_rho"), ("W3", "W3_tau")):
        for A in SITES:
            thr = th["per_site"][A][key]
            for B in SITES:
                ns = [nd for nd in nodes if nd.site == B]
                _, _, ag = score(ns, det, thr, ev)
                ref = tm[(tm["branch"] == "C") & (tm["detector"] == det) & (tm["site_val"] == A)
                         & (tm["site_test"] == B)].iloc[0]
                add("per_site", det, f"{A}->{B}", "threshold", thr, ref["threshold"])
                for mt, k in TM_METRICS.items():
                    if k is None:
                        got = ag["n_failed"] if det == "W3" else ag["n_events"]
                    elif k not in ag:
                        continue
                    else:
                        got = ag[k]
                    add("per_site", det, f"{A}->{B}", mt, got, ref[mt])
    df = pd.DataFrame(rows).assign(provenance=PROV_SIM, rain_source=RS_GPM)
    hl = {}
    for tset, scope, A in (("pooled", "ALL", None), ("per_site", "YenBai_001->YenBai_001", "YenBai_001")):
        for det in ("W1", "W3"):
            g = df[(df["threshold_set"] == tset) & (df["scope"] == scope) & (df["detector"] == det)].set_index("metric")
            n_ev = "n_events" if (det == "W1" and tset == "pooled") else ("n_failed" if tset == "pooled" else
                                                                           "n_events_or_failures")
            hl[f"{tset}:{scope}:{det}"] = {"n_detected": g.loc["n_detected", "src"], "n": g.loc[n_ev, "src"],
                                           "fa_per_30d": g.loc["fa_per_30d", "src"]}
            if tset == "pooled":
                hl[f"{tset}:{scope}:{det}"]["n_false_alarms"] = g.loc["n_false_alarms", "src"]
    obs = {"n_nodes": len(nodes), "n_failed": int(sum(nd.failed for nd in nodes)),
           "n_events_true_theta60": int(sum(1 for v in ev.values() for e in v if not e[2])),
           "n_checks": len(df), "n_not_equal": int((~df["equal"]).sum()),
           "not_equal": df.loc[~df["equal"], ["threshold_set", "detector", "scope", "metric", "src", "m12_14"]].to_dict("records")[:20],
           "headline": hl, "thresholds": th,
           "references": ["m12_14_summary.csv", "m12_14_warning_events.csv", "m12_14_warning_nodes.csv",
                          "m12_14_transfer_matrix.csv"]}
    return obs["n_not_equal"] == 0, obs, df


# ----------------------------------------------------------------------------- G4
def gate_g4(dev, sim, contract):
    nodes = []
    for w in windows(g4_specs(dev), DEV_YEARS if dev else YEARS_G4):
        nodes.append(simulate_node(NodeConfig(i=w["i"], seed_base=w["seed_base"], branch="C", site=w["site"],
                                              start_date=w["start_date"], year=w["year"],
                                              node_id=f"G4_{w['seed']}"), sim))
    reg = sim_registry(nodes)
    envs = [e for k, nd in enumerate(nodes) for e in to_envelopes(nd, k + 1)]
    r = run_pipeline(envs, contract, reg, PROV_SIM, TRANSMISSION)
    qh, grid = r["qc_health"], r["grid"]
    rows = []
    for nd in nodes:
        keep = np.flatnonzero(~nd.lost)
        a, b = keep[0], keep[-1]
        inside = int(nd.lost[a:b + 1].sum())
        edge = int(nd.lost.sum()) - inside
        g = grid[grid["node_id"] == nd.node_id].set_index("timestamp")
        ch = channels(nd)
        for s in SENSORS:
            q = qh[(qh["node_id"] == nd.node_id) & (qh["sensor"] == s)]
            n_missing = int((q["quality_flag"] == "MISSING").sum())
            row = {"node_id": nd.node_id, "seed": nd.seed, "site": nd.site, "sensor": s,
                   "simulated": s in SIMULATED_SENSORS, "n_bins_sim": nd.n, "n_lost_sim": int(nd.lost.sum()),
                   "n_lost_inside_span": inside, "n_lost_outside_span": edge, "n_grid_bins": len(g),
                   "n_missing_qc": n_missing,
                   "qc_flags": json.dumps(q["quality_flag"].value_counts().to_dict(), sort_keys=True),
                   "health_states": json.dumps(q["health_state"].value_counts().to_dict(), sort_keys=True)}
            if s in SIMULATED_SENSORS:
                ref = pd.Series(ch[s][a:b + 1], index=nd.index[a:b + 1])
                got = g[s].reindex(ref.index)
                row["values_equal_sim"] = bool(np.array_equal(got.to_numpy(dtype=float), ref.to_numpy(dtype=float),
                                                              equal_nan=True)) and len(g) == b - a + 1
                row["missing_equals_lost"] = n_missing == inside
            else:
                row["values_equal_sim"] = bool(g[s].isna().all())  # not simulated: missing sentinel in every packet
                row["missing_equals_lost"] = n_missing == len(g)
            rows.append(row)
    df = pd.DataFrame(rows).assign(provenance=PROV_SIM, transmission=TRANSMISSION, rain_source=RS_GPM)
    qreasons = sorted(set(r["quarantine"]["reason"])) if len(r["quarantine"]) else []
    sim_rows = df[df["simulated"]]
    obs = {"n_nodes": len(nodes), "seeds": [nd.seed for nd in nodes], "n_envelopes": len(envs),
           "n_packets": len(r["packets"]), "n_quarantine": len(r["quarantine"]), "quarantine_reasons": qreasons,
           "quarantine_only_known": set(qreasons) <= ALLOWED_QUARANTINE,
           "conservation": len(r["packets"]) + len(r["quarantine"]) == len(envs),
           "simulated_sensors_missing_equals_lost": bool(sim_rows["missing_equals_lost"].all()),
           "simulated_sensors_values_equal": bool(sim_rows["values_equal_sim"].all()),
           "not_simulated_all_missing": bool(df.loc[~df["simulated"], "missing_equals_lost"].all()),
           "n_lost_inside_span": int(sim_rows.drop_duplicates("node_id")["n_lost_inside_span"].sum()),
           "n_lost_outside_span": int(sim_rows.drop_duplicates("node_id")["n_lost_outside_span"].sum()),
           "feature_rows_equal_grid_rows": len(r["features"]) == len(grid),
           "stage_counts": r["stage_counts"].groupby("stage")["rows"].sum().to_dict()}
    ok = (obs["quarantine_only_known"] and obs["conservation"] and obs["simulated_sensors_missing_equals_lost"]
          and obs["simulated_sensors_values_equal"] and obs["feature_rows_equal_grid_rows"])
    return ok, obs, df


# ----------------------------------------------------------------------------- G5
def gate_g5():
    py = sys.executable
    t = subprocess.run([py, "-m", "pytest", "tests/", "-q", "-p", "no:cacheprovider"], capture_output=True, text=True)
    s = subprocess.run([py, "scratch/test_src_imports.py"], capture_output=True, text=True)
    tail = [x for x in t.stdout.strip().splitlines() if x.strip()][-1:]
    obs = {"pytest_returncode": t.returncode, "pytest_summary": tail[0] if tail else "",
           "smoke_returncode": s.returncode, "smoke_last_line": (s.stdout.strip().splitlines() or [""])[-1]}
    return t.returncode == 0 and s.returncode == 0, obs


# ----------------------------------------------------------------------------- S1
def s1_check(sc):
    """Plan section 4: distance from the scenario GPM point to the centre of the lsa2_5 Mu Cang Chai positives."""
    pos = pd.read_parquet(LSA25_POS)
    mcc = pos[pos["district"] == "Mu Chang Chai"]
    lon, lat = float(mcc["lon"].mean()), float(mcc["lat"].mean())
    g = rain_mod.load_gpm(sc["site"])
    raw = pd.read_csv(load_simulator_config()["gpm"]["files"][sc["site"]][1]["path"], nrows=1)
    pt = (float(raw["lon"].iloc[0]), float(raw["lat"].iloc[0]))
    _, _, d = Geod(ellps="WGS84").inv(pt[0], pt[1], lon, lat)
    _, _, dmin = Geod(ellps="WGS84").inv(np.full(len(mcc), pt[0]), np.full(len(mcc), pt[1]), mcc["lon"].to_numpy(),
                                         mcc["lat"].to_numpy())
    return {"gpm_point_file": pt, "gpm_point_scenario": (sc["gpm_point"]["lon"], sc["gpm_point"]["lat"]),
            "points_equal": abs(pt[0] - sc["gpm_point"]["lon"]) < 1e-9 and abs(pt[1] - sc["gpm_point"]["lat"]) < 1e-9,
            "n_positives_mcc": len(mcc), "centre": (lon, lat), "distance_km": float(d / 1000),
            "nearest_positive_km": float(dmin.min() / 1000), "max_km": MAX_KM, "within": bool(d / 1000 <= MAX_KM),
            "source": LSA25_POS, "event_day_rain_mm": float(g.loc[sc["event_date"], "rainfall_mm"])}


def scenario_s1(sim):
    sc = load_scenarios()[SCENARIO]
    chk = s1_check(sc)
    log(f"S1 check (before nodes): {jdump(chk)}")
    if not (chk["within"] and chk["points_equal"]):
        raise SystemExit(f"S1: GPM point {chk['distance_km']:.1f} km from the MCC centre (> {MAX_KM} km) or point "
                         "mismatch: record a deviation and rename the scenario (plan section 4)")
    th = sim["thresholds"]["per_site"][sc["site"]]  # D2
    ev_day = pd.Timestamp(sc["event_date"], tz="UTC")
    wide, alarms = [], []
    for cfg in scenario_configs(SCENARIO):
        nd = simulate_node(cfg, sim)
        s1, a1 = w1_relative(nd.X[:, 2], th["W1_rho"])
        s3, a3 = w3_tilt(nd.tilt, th["W3_tau"])
        n = nd.n
        dz = m8.danger_events(nd.theta[:, 2], nd.params["theta_crit"])
        d = {"node_id": nd.node_id, "timestamp": nd.index, "rain_mm": nd.rain_input[:n]}
        for j, dep in enumerate(("20", "40", "60")):
            d[f"theta_{dep}"] = nd.theta[:, j]
            d[f"soil_moisture_{dep}cm"] = nd.X[:, j]
        d.update(D_mm=nd.D, tilt_deg=nd.tilt, temperature=nd.temp, humidity=nd.rh, rain_raw=nd.raindrop,
                 lost=nd.lost, theta_crit=nd.params["theta_crit"], w1_score=s1, w1_alarm=a1, w3_score=s3, w3_alarm=a3)
        wide.append(pd.DataFrame(d))

        def first(a):
            k = np.flatnonzero(a)
            return str(nd.index[k[0]]) if len(k) else ""

        def hours(ts):
            return round((pd.Timestamp(ts) - ev_day).total_seconds() / 3600, 2) if ts else np.nan

        e1, e3 = episodes(a1), episodes(a3)
        w1_on, w3_on = first(a1), first(a3)
        t_f = nd.params["t_f_utc"]
        alarms.append({"node_id": nd.node_id, "seed": nd.seed, "site": nd.site, "branch": nd.branch,
                       "w1_rho": th["W1_rho"], "w3_tau": th["W3_tau"], "w1_first_on_utc": w1_on,
                       "w1_first_on_h_from_event_day": hours(w1_on), "w1_n_episodes": len(e1),
                       "w1_episodes_utc": ";".join(f"{nd.index[a]}/{nd.index[b]}" for a, b in e1),
                       "w3_first_on_utc": w3_on, "w3_first_on_h_from_event_day": hours(w3_on), "w3_n_episodes": len(e3),
                       "w3_episodes_utc": ";".join(f"{nd.index[a]}/{nd.index[b]}" for a, b in e3),
                       "failed_simulated": nd.failed, "t_f_utc": t_f, "t_f_h_from_event_day": hours(t_f),
                       "danger_first_tc_utc": str(nd.index[dz[0][0]]) if dz else "", "n_danger_runs": len(dz),
                       "theta60_max": float(nd.theta[:, 2].max()), "theta_crit": nd.params["theta_crit"],
                       "n_bins": n, "n_lost": int(nd.lost.sum())})
    nodes = pd.concat(wide, ignore_index=True).assign(provenance=PROV_SIM, rain_source=RS_GPM)
    al = pd.DataFrame(alarms).assign(provenance=PROV_SIM, rain_source=RS_GPM, scenario=SCENARIO,
                                     event_date=sc["event_date"],
                                     note="failure is simulated (theta_crit), not a real event; descriptive, no verdict")
    return chk, nodes, al


# ----------------------------------------------------------------------------- main
def main(stage, out=None, fixtures=None):
    global OUT
    dev = stage == "dev"
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    t_start = time.time()
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    dirty = git("status", "--porcelain", "--", "src", "config/simulator_v1.yaml", "experiments/iot/m13", "tests")
    log(f"m13_1 start; stage {stage}; plan commit {plan_commit}; deviations commit {dev_commit}; "
        f"src/config/tests uncommitted changes: {'yes' if dirty else 'none'}")
    sim = load_simulator_config()
    contract = load_contract()
    gates = []

    # seeds (asserted before any node is made)
    used = used_seeds()
    new = {"G2": [sb + i for sb, i in g2_specs(False)], "G4": [sb + i for sb, i in g4_specs(False)],
           "S1": [c.seed for c in scenario_configs(SCENARIO)]}
    devs = sorted({sb + i for sb, i in g2_specs(True) + g4_specs(True)} | set(range(DEV_BASE + 24, DEV_BASE + 36)))
    alln = [x for v in new.values() for x in v]
    assert len(alln) == len(set(alln)) and not set(alln) & used, "new seeds overlap used seeds"
    assert not set(devs) & (used | set(alln)), "dev seeds overlap"
    seeds_obs = {k: [min(v), max(v), len(v)] for k, v in new.items()} | {"dev": [min(devs), max(devs), len(devs)],
                                                                           "n_used_checked": len(used)}
    log(f"seeds: {jdump(seeds_obs)}")

    ok1, o1, eq = gate_g1(fixtures or m13_golden.FIXTURE_DIR)
    write_csv(eq, "equivalence.csv")
    gates.append({"gate_id": "G1_EQUIVALENCE", "blocking": True, "status": "PASS" if ok1 else "FAIL", "observed": o1})
    log(f"G1 {'PASS' if ok1 else 'FAIL'}: {o1['n_nodes']} nodes, {o1['n_fields_compared']} fields, "
        f"{o1['n_not_equal']} not equal, exact {o1['all_exact']}, max |diff| {o1['max_abs_diff']}; first {o1['first_mismatch']}")
    if not ok1:
        write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
        raise SystemExit("G1 FAIL: stop (plan section 3); locate the first mismatch, do not widen the tolerance")

    ok2, o2, g2 = gate_g2(dev, sim)
    gates.append({"gate_id": "G2_PHYSICS", "status": "PASS" if ok2 else "FAIL", "observed": o2})
    log(f"G2 {'PASS' if ok2 else 'FAIL'}: {jdump(o2)}")

    ok3, o3, g3 = gate_g3(sim)
    write_csv(g3, "detector_check.csv")
    gates.append({"gate_id": "G3_DETECTORS", "status": "PASS" if ok3 else "FAIL", "observed": o3})
    log(f"G3 {'PASS' if ok3 else 'FAIL'}: {o3['n_checks']} checks, {o3['n_not_equal']} not equal; {jdump(o3['headline'])}")

    ok4, o4, g4 = gate_g4(dev, sim, contract)
    write_csv(g4, "pipeline_check.csv")
    gates.append({"gate_id": "G4_PIPELINE", "status": "PASS" if ok4 else "FAIL", "observed": o4})
    log(f"G4 {'PASS' if ok4 else 'FAIL'}: {jdump(o4)}")

    ok5, o5 = gate_g5()
    gates.append({"gate_id": "G5_TESTS", "status": "PASS" if ok5 else "FAIL", "observed": o5})
    log(f"G5 {'PASS' if ok5 else 'FAIL'}: {jdump(o5)}")

    s1 = None
    if not dev:
        chk, nodes_s1, al = scenario_s1(sim)
        nodes_s1.to_parquet(os.path.join(OUT, P + "scenario_S1_nodes.parquet"), index=False)
        write_csv(al, "scenario_S1_alarms.csv")
        s1 = {"check": chk, "alarms": al.drop(columns=["w1_episodes_utc", "w3_episodes_utc"]).to_dict("records")}
        log(f"S1 done: {jdump(s1['alarms'])}")
    s2 = {"scenario": "TT_2017-10-10", "status": "SKIPPED", "reason": load_scenarios()["TT_2017-10-10"]["reason"]}
    log(f"S2: {s2['status']} ({s2['reason']})")

    status = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m13_1", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
                      "deviations_commit": dev_commit, "gates": gates, "seeds": seeds_obs, "scenario_S1": s1,
                      "scenario_S2": s2, "thresholds_used_for_S1": sim["thresholds"]["per_site"]["YenBai_001"],
                      "config": {"path": "config/simulator_v1.yaml", "sources": sim["sources"]}}, indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scipy", "pyproj", "pyarrow", "PyYAML")},
           "git_head": git("rev-parse", "HEAD"), "git_uncommitted_src_config_tests": bool(dirty),
           "runtime_s": round(time.time() - t_start, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "fixtures": str(fixtures or m13_golden.FIXTURE_DIR), "idx": IDX,
           "g2": {"specs": g2_specs(dev), "years": DEV_YEARS if dev else YEARS_G2, "branch": "C"},
           "g4": {"specs": g4_specs(dev), "years": DEV_YEARS if dev else YEARS_G4, "branch": "C",
                  "allowed_quarantine": sorted(ALLOWED_QUARANTINE)},
           "g3": {"nodes": "m12_14 TEST (m13.windows13, NODE_SETS TEST, years 2010-2016), branch C",
                  "scoring": "m8.danger_events, m8.score_events, m8.aggregate_rel, m7.score_node, m7.aggregate (unchanged)"},
           "scenario": load_scenarios()[SCENARIO], "tolerance": TOL, "simulator_config": sim["sources"],
           "thresholds": sim["thresholds"], "sites": sim["sites"], "provenance": [PROV_SIM, "HISTORICAL_REMOTE_SENSING"]}
    write_text(os.path.join(OUT, P + "experiment_config.json"), jdump(cfg, indent=2) + "\n")
    log(f"m13_1 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}; in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def mirror():
    """Copy results/m13_1 to artifacts/results/m13_1, the gate JSON to artifacts/gates and the report to reports/."""
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m13_1/m13_1_report.md first")
    dst = "artifacts/results/m13_1"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(OUT)):
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(os.listdir(OUT))} files to {dst}; gate JSON to artifacts/gates; report to reports/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official"])
    ap.add_argument("--out", default=None, help="output dir for --stage dev (outside results/)")
    ap.add_argument("--fixtures", default=None, help="G1 fixture dir for --stage dev (built with --stage dev)")
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "dev":
        if not (a.out and a.fixtures):
            raise SystemExit("--stage dev needs --out and --fixtures outside results/ and tests/")
        main("dev", a.out, a.fixtures)
    elif a.stage == "official":
        main("official")
    else:
        ap.error("--stage or --mirror")
