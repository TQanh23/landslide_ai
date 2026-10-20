"""m12_6: ingestion pipeline under sensor contract v2, run on a simulated LoRa replay of the Pukrongta data.

Plan: artifacts/decisions/m12_6_plan.md. Deviations: artifacts/decisions/m12_6_deviations.md.
Each Pukrongta row (Node1, Node2) is encoded as a payload v2 envelope by a simulated gateway, then the envelopes
run through src/iot/pipeline.py (ingest -> validate -> 10-min grid -> QC v2 -> health -> causal features).
Data and labels of the m12_2 test bench are reused for the equivalence gates.

Run from the repo root. Reads data/raw/iot_physical/, writes results/m12_6/ and mirrors small files to
artifacts/results/m12_6/, artifacts/gates/, artifacts/contracts/ and reports/. Experimental prototype; no
operational claim. Data: THIRD_PARTY_SENSOR; transmission: SIMULATED_REPLAY.
"""
import hashlib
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
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_2_pukrongta_qc_eval as tb  # noqa: E402  (test bench)
from run_m12_4_dual_prediction import lora_airtime_ms  # noqa: E402
from src.iot.ingestion.contract_v2 import CONTRACT_PATH, load_contract, load_registry, sensor_names  # noqa: E402
from src.iot.ingestion.payload_v2 import PAYLOAD_LENGTH, encode_payload_v2  # noqa: E402
from src.iot.pipeline import run_pipeline  # noqa: E402
from src.iot.quality.nan_aware import nan_aware_mismatch, numeric_equal  # noqa: E402

OUT = "results/m12_6"
P = "m12_6_"
PLAN = "artifacts/decisions/m12_6_plan.md"
DEV = "artifacts/decisions/m12_6_deviations.md"
BASE_COMMIT = "049a86b"
NODES = ("Node1", "Node2")
TAGS = {"provenance": "THIRD_PARTY_SENSOR", "transmission": "SIMULATED_REPLAY"}
GATEWAY_ID = "REPLAY_PUKRONGTA"
SAMPLING_PERIOD = "10min"
FRAMES = ("packets", "grid", "long", "qc_health", "features")
# G5: SHA256 at the base commit (D6).
FROZEN = {"src/iot/quality/thresholds.py": "66dc6c2b702f2d2060244383c4c4775355ecf3fbdd02cd3b03bfc46f3f9ff976",
          "config/sensor_schema.yaml": "24debb8e9223e23da885e79b39e18ff7d2e29c1ae1ac16721a78f5170b92c80f"}
M11_BASELINE = "artifacts/hashes/m12_1_g4_baseline_m11.sha256"
ALLOWED_PREFIXES = ("src/iot/ingestion/payload_v2.py", "src/iot/ingestion/contract_v2.py", "src/iot/ingestion/ingest.py",
                    "src/iot/ingestion/regularize.py", "src/iot/ingestion/lora_parser.py", "src/iot/features/",
                    "src/iot/pipeline.py", "src/iot/quality/qc_v2.py", "tests/iot/test_payload_v2.py",
                    "tests/iot/test_ingest_quarantine.py", "tests/iot/test_contract_v2.py", "tests/iot/test_regularize.py",
                    "tests/iot/test_feature_3h_change_golden.py", "tests/iot/test_feature_causality.py",
                    "tests/iot/test_pipeline_end_to_end.py", "tests/fixtures/payload_v2_vectors.json",
                    "tests/fixtures/m11_golden/fixtures_manifest_m12_6.json",
                    "tests/fixtures/m11_golden/m11_4_sensor_simulation_roundtrip.parquet",
                    "tests/fixtures/m11_golden/m11_4_temporal_features.parquet",
                    "experiments/iot/m12/build_m12_6_golden_fixtures.py", "experiments/iot/m12/run_m12_6_ingestion_replay.py",
                    "config/sensor_contract_v2.yaml", "config/iot_node_registry.yaml",
                    "artifacts/contracts/sensor_contract_v2.yaml", "artifacts/decisions/m12_6_",
                    "artifacts/decisions/m12_5_plan.md",  # other m12_5 (sim-to-real) on main, D11
                    "artifacts/gates/m12_6_", "artifacts/results/m12_6/", "README.md", "CLAUDE.md")
MIRROR = ("quarantine.csv", "roundtrip.csv", "grid_equivalence.csv", "stage_counts.csv", "qc_summary.csv",
          "health_summary.csv", "feature_coverage.csv", "environment.json", "experiment_config.json", "run_log.txt")
LOG = []


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout


def ns(ts):
    """int64 nanoseconds of a datetime Series/Index, independent of its unit (D4)."""
    return pd.DatetimeIndex(ts).as_unit("ns").asi8


# ----------------------------------------------------------------------------- simulated gateway
def build_envelopes(df, node_code, contract):
    """One envelope per native row: payload v2, seq = row number mod 65536, sample age unknown (D5)."""
    cols = {s: spec["source_column"] for s, spec in contract["sensors"].items()}
    vals = df[list(cols.values())].to_numpy(dtype=float)
    names = list(cols)
    out = []
    for i, (ts, row) in enumerate(zip(df["ts"], vals)):
        payload = encode_payload_v2(node_code, i % 65536, dict(zip(names, row)), obs_age_s=None)
        out.append({"gateway_id": GATEWAY_ID, "received_at": ts.isoformat(), "rssi": None, "snr": None,
                    "payload_hex": payload.hex()})
    return out


def transitions(states):
    s = pd.Series(states)
    prev = s.shift()
    ch = s[(prev.notna()) & (s != prev)]
    return pd.Series(list(zip(prev[ch.index], ch))).value_counts()


def main():
    t_start = time.time()
    os.makedirs(OUT, exist_ok=True)
    # The plan was committed as m12_5_plan.md and renamed (D11): report the commit that first added it.
    plan_commit = git("log", "--follow", "--diff-filter=A", "--format=%h", "--", PLAN).split()[-1]
    dev_commit = git("log", "-1", "--format=%h", "--", DEV).strip()
    log(f"m12_6 start; plan {plan_commit}, deviations {dev_commit}, HEAD {git('rev-parse', '--short', 'HEAD').strip()}")
    gates = []

    # ---- G1 input hashes (plan m12_2 section 1)
    g1 = {}
    for node in NODES:
        fname, expected = tb.INPUTS[node]
        g1[node] = {"file": fname, "expected": expected, "observed": sha256(os.path.join(tb.RAW, fname))}
    ok1 = all(v["expected"] == v["observed"] for v in g1.values())
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if ok1 else "FAIL", "observed": g1})
    if not ok1:
        raise SystemExit("G1 FAIL: input SHA256 mismatch")
    log("G1 input SHA256 PASS")

    contract = load_contract()
    registry = load_registry()
    code_of = {v["node_id"]: k for k, v in registry.items()}
    sensors = sensor_names(contract)
    src_col = {s: contract["sensors"][s]["source_column"] for s in sensors}

    # ---- simulated gateway
    t0 = time.time()
    native, envs = {}, []
    for node in NODES:
        df = tb.load_native(node)
        native[node] = df
        e = build_envelopes(df, code_of[node], contract)
        with open(os.path.join(OUT, f"{P}envelopes_{node}.jsonl"), "w", encoding="utf-8", newline="\n") as f:
            for x in e:
                f.write(json.dumps(x) + "\n")
        envs.extend(e)
        log(f"{node}: {len(df)} native rows -> {len(e)} envelopes")
    t_encode = time.time() - t0

    # ---- pipeline
    t0 = time.time()
    r = run_pipeline(envs, contract, registry, sampling_period=SAMPLING_PERIOD, **TAGS)
    t_pipeline = time.time() - t0
    log(f"pipeline done in {t_pipeline:.1f} s: {len(r['packets'])} packets, {len(r['quarantine'])} quarantined, "
        f"{len(r['grid'])} grid bins, {len(r['qc_health'])} QC rows, {len(r['features'])} feature rows")

    # ---- G2 conservation and round trip
    rt_rows = []
    packets = r["packets"]
    for node in NODES:
        df = native[node]
        pk = packets[packets["node_id"] == node].reset_index(drop=True)
        same_len = len(pk) == len(df)
        for s in sensors:
            mism = int(nan_aware_mismatch(pk[s], df[src_col[s]]).sum()) if same_len else len(df)
            eq = same_len and numeric_equal(pk[s], df[src_col[s]])
            rt_rows.append({"node": node, "column": s, "source_column": src_col[s], "n_source": len(df), "n_decoded": len(pk),
                            "mismatches": mism, "numeric_equal": bool(eq)})
        ts_eq = same_len and np.array_equal(ns(pk["timestamp"]), ns(df["ts"]))
        rt_rows.append({"node": node, "column": "timestamp", "source_column": "Date (Asia/Bangkok -> UTC)", "n_source": len(df),
                        "n_decoded": len(pk), "mismatches": 0 if ts_eq else len(df), "numeric_equal": bool(ts_eq)})
    rt = pd.DataFrame(rt_rows)
    write_csv(rt, "roundtrip.csv")
    conserved = len(envs) == len(packets) + len(r["quarantine"])
    ok2 = conserved and len(r["quarantine"]) == 0 and bool(rt["numeric_equal"].all())
    gates.append({"gate_id": "G2_CONSERVATION_ROUNDTRIP", "status": "PASS" if ok2 else "FAIL",
                  "observed": {"envelopes": len(envs), "packets": len(packets), "quarantined": len(r["quarantine"]),
                               "columns_not_equal": rt.loc[~rt["numeric_equal"], ["node", "column"]].to_dict("records")}})
    log(f"G2 {'PASS' if ok2 else 'FAIL'}")

    # ---- G3 grid equivalence with the m12_2 test bench
    ge_rows = []
    grid = r["grid"]
    for node in NODES:
        df = native[node]
        lab, transient, _ = tb.native_labels(df)
        g_tb = tb.to_grid(df, lab, transient)[0]
        g = grid[grid["node_id"] == node].reset_index(drop=True)
        idx_eq = len(g) == len(g_tb) and np.array_equal(ns(g["timestamp"]), ns(g_tb.index))
        ge_rows.append({"node": node, "column": "index", "n_pipeline": len(g), "n_m12_2": len(g_tb),
                        "mismatches": 0 if idx_eq else max(len(g), len(g_tb))})
        for s in sensors:
            mism = int(nan_aware_mismatch(pd.Series(g[s].to_numpy()), pd.Series(g_tb[src_col[s]].to_numpy())).sum()) \
                if idx_eq else max(len(g), len(g_tb))
            ge_rows.append({"node": node, "column": s, "n_pipeline": len(g), "n_m12_2": len(g_tb), "mismatches": mism})
    ge = pd.DataFrame(ge_rows)
    write_csv(ge, "grid_equivalence.csv")
    ok3 = int(ge["mismatches"].sum()) == 0
    gates.append({"gate_id": "G3_GRID_EQUIVALENCE_M12_2", "status": "PASS" if ok3 else "FAIL",
                  "observed": {"total_mismatches": int(ge["mismatches"].sum()),
                               "bins": {n: int(ge[(ge["node"] == n) & (ge["column"] == "index")]["n_pipeline"].iloc[0]) for n in NODES}}})
    log(f"G3 {'PASS' if ok3 else 'FAIL'}")

    # ---- G6 provenance
    g6 = {}
    for name in FRAMES:
        df = r[name]
        g6[name] = {"provenance": sorted(map(str, pd.unique(df["provenance"]))),
                    "transmission": sorted(map(str, pd.unique(df["transmission"])))}
    removed = sorted(set(r["long"]["sensor"]) & set(contract["removed_sensors"]))
    ok6 = all(v["provenance"] == [TAGS["provenance"]] and v["transmission"] == [TAGS["transmission"]] for v in g6.values()) \
        and not removed
    gates.append({"gate_id": "G6_PROVENANCE", "status": "PASS" if ok6 else "FAIL",
                  "observed": {"frames": g6, "removed_sensors_present": removed}})
    log(f"G6 {'PASS' if ok6 else 'FAIL'}")

    # ---- descriptive tables
    qh = r["qc_health"]
    qc_summary = (qh.groupby(["node_id", "sensor", "qc_profile", "quality_flag", "quality_reason"]).size()
                  .rename("n").reset_index())
    qc_summary["share"] = qc_summary["n"] / qc_summary.groupby(["node_id", "sensor"])["n"].transform("sum")
    write_csv(qc_summary, "qc_summary.csv")
    h_rows = []
    for (node, s), g in qh.groupby(["node_id", "sensor"], sort=True):
        g = g.sort_values("timestamp")
        for st, n in g["health_state"].value_counts().items():
            h_rows.append({"node_id": node, "sensor": s, "kind": "state", "value": st, "n": int(n)})
        for (a, b), n in transitions(g["health_state"].to_numpy()).items():
            h_rows.append({"node_id": node, "sensor": s, "kind": "transition", "value": f"{a}->{b}", "n": int(n)})
    health = pd.DataFrame(h_rows)
    write_csv(health, "health_summary.csv")
    f = r["features"]
    fcols = [c for c in f.columns if c not in ("node_id", "timestamp", "prediction_timestamp", "obs_timestamp",
                                                 "provenance", "transmission")]
    cov = []
    for node, g in f.groupby("node_id"):
        for c in fcols:
            cov.append({"node_id": node, "feature": c, "n": len(g), "nan_share": float(g[c].isna().mean()),
                        "mean": float(g[c].mean())})
    write_csv(pd.DataFrame(cov), "feature_coverage.csv")
    causal_viol = int((f["obs_timestamp"].notna() & (f["obs_timestamp"] > f["prediction_timestamp"])).sum())
    stage = r["stage_counts"]
    write_csv(stage, "stage_counts.csv")
    write_csv(r["quarantine"], "quarantine.csv")
    log(f"descriptive tables written; causal violations (obs > prediction timestamp): {causal_viol}")

    # ---- datasets
    for name, fname in (("packets", "packets.parquet"), ("long", "grid_long.parquet"), ("qc_health", "qc_health.parquet"),
                        ("features", "features.parquet")):
        r[name].to_parquet(os.path.join(OUT, P + fname), index=False)
    log("parquet written")

    # ---- airtime (descriptive, D9)
    days = {n: (native[n]["ts"].iloc[-1] - native[n]["ts"].iloc[0]) / pd.Timedelta(days=1) for n in NODES}
    airtime = {"payload_bytes": PAYLOAD_LENGTH, "ms_per_packet": {f"SF{sf}": lora_airtime_ms(PAYLOAD_LENGTH, sf) for sf in (7, 10)},
               "native_packets_per_day": {n: len(native[n]) / days[n] for n in NODES}, "grid_packets_per_day": 144}
    airtime["ms_per_day_native"] = {n: {k: v * airtime["native_packets_per_day"][n] for k, v in airtime["ms_per_packet"].items()}
                                    for n in NODES}
    airtime["ms_per_day_grid"] = {k: v * 144 for k, v in airtime["ms_per_packet"].items()}

    # ---- G4 pytest and smoke test
    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    py_tail = py.stdout.strip().splitlines()[-1] if py.stdout.strip() else ""
    gates.append({"gate_id": "G4_PYTEST_AND_SMOKE", "status": "PASS" if py.returncode == 0 and sm.returncode == 0 else "FAIL",
                  "observed": f"pytest exit {py.returncode} ({py_tail}); smoke exit {sm.returncode}"})
    log(f"G4 pytest: {py_tail}; smoke exit {sm.returncode}")

    # ---- G5 frozen files and changed paths (D6)
    frozen = {p: {"expected": h, "observed": sha256(p)} for p, h in FROZEN.items()}
    base = {}
    with open(M11_BASELINE, encoding="utf-8") as fh:
        for line in fh:
            h, p = line.strip().split(" ", 1)
            base[p.lstrip("*")] = h
    m11_bad = [p for p, h in base.items() if not os.path.exists(p) or sha256(p) != h]
    changed = set(git("diff", "--name-only", BASE_COMMIT).split())
    changed |= {l[3:].strip() for l in git("status", "--porcelain", "--untracked-files=all").splitlines() if l.startswith("??")}
    unexpected = sorted(p for p in changed if not p.startswith(ALLOWED_PREFIXES))
    ok5 = all(v["expected"] == v["observed"] for v in frozen.values()) and not m11_bad and not unexpected
    gates.append({"gate_id": "G5_FROZEN_AND_SCOPE", "status": "PASS" if ok5 else "FAIL",
                  "observed": {"frozen": frozen, "m11_files_checked": len(base), "m11_changed_or_missing": m11_bad,
                               "changed_paths_vs_base": sorted(changed), "unexpected": unexpected}})
    log(f"G5 {'PASS' if ok5 else 'FAIL'}")

    gates.sort(key=lambda g: g["gate_id"])
    overall = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_6", "overall_status": overall, "plan_commit": plan_commit, "deviations_commit": dev_commit,
                           "base_commit": BASE_COMMIT, "gates": gates, **TAGS}, indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "pyarrow", "PyYAML", "scikit-learn", "pytest")},
           "git_head": git("rev-parse", "HEAD").strip(),
           "runtime_s": {"envelope_encoding": round(t_encode, 1), "pipeline": round(t_pipeline, 1),
                         "total": round(time.time() - t_start, 1)}}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"contract": CONTRACT_PATH, "contract_version": contract["contract_version"], "registry": "config/iot_node_registry.yaml",
           "sampling_period": SAMPLING_PERIOD, "gateway_id": GATEWAY_ID, "seq_rule": "native row number mod 65536",
           "obs_age_s": "unknown (0xFFFF) -> timestamp_source GATEWAY_RECEIVE", "tz_assumption": tb.TZ_LOCAL,
           "inputs": {n: tb.INPUTS[n] for n in NODES}, "airtime": airtime, "causal_violations": causal_viol,
           "feature_sensors": sorted({c.split("_change_3h")[0] for c in fcols if c.endswith("_change_3h")}), **TAGS}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2, default=str) + "\n")
    log(f"m12_6 done: {overall} in {time.time() - t_start:.0f} s")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")

    # ---- mirrors (the report is written after the run and copied separately)
    os.makedirs("artifacts/results/m12_6", exist_ok=True)
    for name in MIRROR:
        shutil.copyfile(os.path.join(OUT, P + name), os.path.join("artifacts/results/m12_6", P + name))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), "artifacts/gates/m12_6_gate_result.json")
    shutil.copyfile(CONTRACT_PATH, "artifacts/contracts/sensor_contract_v2.yaml")


if __name__ == "__main__":
    main()
