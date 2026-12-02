"""m16_6: gates of the Mô phỏng page (artifacts/decisions/m16_6_plan.md section 3, amendment A1 section 4).

G1  MCC_S1 through sim_runner = the m16_1 pack (both QC dicts, rules wsr and w1, 3 spatial classes): level, health_ok,
    temporal class per bin, NaN-aware. A mismatch stops the run.
G2  pytest tests/dashboard, tests/iot (m13_1 golden G1 inside), tests/fusion, tests/temporal, one folder at a time
    (low-memory machine); screenshots of the old pages and of the new page (run_m16_2_screens.screens, imported).
G3  run_simulation, one node, 60 days, 3 times; median recorded (plan limit 10 s, a breach is a deviation, no cut).
G4  every chart of the page says MÔ PHỎNG, D and t_f say hidden state: tests/dashboard/test_simulate.py TestLabels.
A1-G1 FS < 1 starts of 3 CONFIRM runs, main cell, = m14_7_confirm_episodes_truth.csv hour for hour.
A1-G2 R7 p and WSR alarm shown for 1 CONFIRM run = the m14_8 hourly table, NaN-aware; R7 also recomputed with
      m14_7 Models7 (independent of the table).
A1-G3 / A1-G4 tests TestA1 (sensor / truth split, sources, Sa Pa c' 11,1, phi' 15).
Experimental prototype; the truth is a model state, not a real landslide. No operational claim.

Run from the repo root:
    python experiments/dashboard/m16/run_m16_6_sim_page.py --stage official   # results/m16_6/
    python experiments/dashboard/m16/run_m16_6_sim_page.py --mirror           # after the report
"""
import argparse
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import time
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))

from src.dashboard import data, sim_runner as sr  # noqa: E402

spec = importlib.util.spec_from_file_location("run_m16_2_screens", "experiments/dashboard/m16/run_m16_2_screens.py")
M162 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M162)
log, mark, git, write_text = M162.log, M162.mark, M162.git, M162.write_text

OUT, P = "results/m16_6", "m16_6_"
PLAN, A1 = "artifacts/decisions/m16_6_plan.md", "artifacts/decisions/m16_6_plan_amendment_A1.md"
DEV = "artifacts/decisions/m16_6_deviations.md"
TEST_DIRS = ("tests/dashboard", "tests/iot", "tests/fusion", "tests/temporal")
LIMIT_S, N_TIMING = 10.0, 3
A1G2_RUN = "TT_ROSETTA3_Ks1_B2p_150_ET0_2008"
SIM_PAGES = [("simulate_reservoir", "mo-phong", M162.SEL_PLOTLY), ("simulate_hydrus", "mo-phong?mode=hydrus",
                                                                    M162.SEL_PLOTLY)]
PACKAGES = ("streamlit", "plotly", "playwright", "pandas", "pyarrow", "numpy", "pytest", "scikit-learn")


def sha_lf(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def same(a, b):
    a, b = pd.Series(a).reset_index(drop=True), pd.Series(b).reset_index(drop=True)
    return len(a) == len(b) and a.astype(object).where(a.notna(), None).tolist() == \
        b.astype(object).where(b.notna(), None).tolist()


def gate_g1():
    rows = []
    for qc in sr.QC:
        for rule in sr.RULES:
            st = sr.run_simulation({"node_id": "S1_9974", "qc": qc, "rule": rule})["states"]
            tl = data.timeline("MCC_S1", qc, rule, "S1_9974")
            for cls in sr.SPATIAL:
                ref = tl[tl["spatial_class"] == cls].sort_values("timestamp").reset_index(drop=True)
                rows.append({"qc_thresholds": qc, "rule": rule, "spatial_class": cls, "n_bins_pack": len(ref),
                             "n_bins_page": len(st), "timestamp": same(ref["timestamp"], st["timestamp"]),
                             "level": same(ref["level"], sr.levels(st, cls)),
                             "health_ok": same(ref["health_ok"], st["health_ok"]),
                             "temporal_class": same(ref["temporal_class"], st["temporal_class"])})
    df = pd.DataFrame(rows)
    df["pass"] = df[["timestamp", "level", "health_ok", "temporal_class"]].all(axis=1)
    df.to_csv(os.path.join(OUT, P + "g1_mcc_s1.csv"), index=False, lineterminator="\n")
    return {"gate_id": "G1_MCC_S1_EQUALS_M16_1", "status": "PASS" if df["pass"].all() else "FAIL",
            "observed": {"rows": rows, "node": "S1_9974 (seed 9974, i 24, GPM YenBai_001 from 2017-06-15, 60 d)",
                         "pack": str(data.pack_dir())}}


def gate_g3():
    t = []
    for _ in range(N_TIMING):
        t0 = time.perf_counter()
        sr.run_simulation({"node_id": "S1_9974"})
        t.append(time.perf_counter() - t0)
    hy = []
    for k in range(N_TIMING):
        t0 = time.perf_counter()
        sr.run_hydrus({"run": A1G2_RUN, "node_k": 0, "z_cm": 150 if k else None})
        hy.append(time.perf_counter() - t0)
    med = statistics.median(t)
    return {"gate_id": "G3_TIME", "status": "PASS" if med <= LIMIT_S else "FAIL",
            "observed": {"reservoir_60d_seconds": [round(x, 2) for x in t], "median_s": round(med, 2), "limit_s": LIMIT_S,
                         "hydrus_seconds_first_then_warm": [round(x, 2) for x in hy],
                         "note": "reservoir: one node, 60 days, run_simulation without the page cache; HYDRUS: first "
                                 "call loads the m14_7 script chain (D7), later calls reuse it",
                         "machine": platform.platform()}}


def gate_a1_g1():
    ep = pd.read_csv("results/m14_7/m14_7_confirm_episodes_truth.csv")
    main = ep[(ep["c_kpa"] == sr.MAIN_CELL["c_kpa"]) & (ep["phi_deg"] == sr.MAIN_CELL["phi_deg"])
              & (ep["beta_q"] == sr.MAIN_CELL["beta_q"])]
    runs = sorted(main["run"].unique())[:3]
    rows = []
    for run in runs:
        for z in sorted(main.loc[main["run"] == run, "z_cm"].unique()):
            r = sr.run_hydrus({"run": run, "node_k": 0, "z_cm": int(z)})
            exp = sorted(int(k) for k in main.loc[(main["run"] == run) & (main["z_cm"] == z), "t_fs_hour"])
            rows.append({"run": run, "z_cm": int(z), "starts_truth": exp, "starts_page": r["summary"]["fs_lt_1_start_hours"],
                         "pass": exp == r["summary"]["fs_lt_1_start_hours"]})
    ok = len(runs) == 3 and all(x["pass"] for x in rows)
    return {"gate_id": "A1_G1_FS_STARTS", "status": "PASS" if ok else "FAIL",
            "observed": {"cell": {**sr.MAIN_CELL}, "runs": rows,
                         "rule": "first 3 CONFIRM runs (sorted by name) with a main-cell episode"}}


def gate_a1_g2():
    r = sr.run_hydrus({"run": A1G2_RUN, "node_k": 0})
    h = pd.read_parquet(f"results/m14_8/score/CONFIRM/{A1G2_RUN}_hourly.parquet",
                        filters=[("mode", "==", "measured"), ("node_k", "==", 0)]).sort_values("hour")
    hr = r["hourly"]
    m7 = sr.hydrus_modules()
    t = sr.hydrus_runs().set_index("name").loc[A1G2_RUN].to_dict() | {"name": A1G2_RUN}
    o = m7.obs_of(t["split"], [A1G2_RUN])[A1G2_RUN]
    s = next(s for s in m7.M5.run_rows(t, o, sr.hydrus_context(), m7.K_NODES, noiseless=True)[0] if s["k"] == 0)
    p_ind = sr.hydrus_models().predict(s["F"], ["R7"])["R7"].astype(np.float32)
    names = sr.hydrus_models().check_names()
    checks = {
        "p_R7_page_eq_table": bool(np.array_equal(h["p_R7"].to_numpy(np.float64), hr["p_R7"].to_numpy(), equal_nan=True)),
        "wsr_alarm_src_eq_table": bool(np.array_equal(h["a_WSR_k1_r80"].to_numpy(), hr["wsr_alarm"].to_numpy())),
        "r7_alarm_early_eq_a_R7": bool(np.array_equal(h["a_R7"].to_numpy(), hr["r7_alarm_sớm"].to_numpy())),
        "r7_alarm_high_eq_a_R7C": bool(np.array_equal(h["a_R7C"].to_numpy(), hr["r7_alarm_cao"].to_numpy())),
        "p_R7_models7_eq_table_float32": bool(np.array_equal(p_ind, h["p_R7"].to_numpy(np.float32), equal_nan=True)),
        "models7_feature_names": bool(names.get("R7"))}
    return {"gate_id": "A1_G2_R7_WSR", "status": "PASS" if all(checks.values()) else "FAIL",
            "observed": {"run": A1G2_RUN, "node_k": 0, "n_hours": len(hr), "checks": checks,
                         "n_wsr_on_hours": int(hr["wsr_alarm"].sum()), "tau": sr.r7_selected(),
                         "r7_source_on_page": r["summary"]["r7_source"]}}


def pytest_dirs():
    out, cases = [], []
    for d in TEST_DIRS:
        xml = os.path.join(OUT, f"{P}pytest_{d.split('/')[-1]}.xml")
        r = subprocess.run([sys.executable, "-X", "faulthandler", "-m", "pytest", d, "-q", "-rf", "-p",
                            "no:cacheprovider", f"--junitxml={xml}"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        lines = r.stdout.strip().splitlines() or [""]
        c = M162.junit_cases(xml) if os.path.exists(xml) else []
        cases += [{**x, "dir": d} for x in c]
        out.append({"dir": d, "returncode": r.returncode, "summary": lines[-1], "completed": os.path.exists(xml),
                    "failed": [x for x in lines if x.startswith("FAILED")]})
        log(f"pytest {d}: rc {r.returncode}, {lines[-1]}")
    return out, cases


def from_cases(gid, cases, cls):
    cs = [c for c in cases if c["classname"].endswith(cls)]
    ok = bool(cs) and all(c["pass"] and not c["skipped"] for c in cs)
    return {"gate_id": gid, "status": "PASS" if ok else "FAIL",
            "observed": {"n_tests": len(cs), "n_pass": sum(c["pass"] for c in cs), "tests": [c["name"] for c in cs],
                         "failed": [c["name"] for c in cs if not c["pass"]],
                         "source": f"tests/dashboard/test_simulate.py {cls}"}}


def sim_screens(out_dir, first):
    """The two modes of Mô phỏng (D17): same server and readiness helpers as m16_2; the viewport picture at scale 2,
    the full-height picture at scale 1 (Chromium could not capture this long page at 1440 x 6000 x 2)."""
    from playwright.sync_api import sync_playwright
    shots = os.path.join(out_dir, "screens")
    port = M162.free_port()
    proc = M162.start_server(port)
    rows = []
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch()
            for i, (name, url, sel) in enumerate(SIM_PAGES):
                for full in (False, True):
                    ctx = br.new_context(viewport=M162.VIEW, device_scale_factor=1 if full else 2)
                    page = ctx.new_page()
                    t0 = time.perf_counter()
                    page.goto(f"http://localhost:{port}/{url}")
                    M162.wait_ready(page, sel)
                    dt = time.perf_counter() - t0
                    page.wait_for_timeout(1500)
                    if full:
                        h = page.evaluate("() => Math.max(...[...document.querySelectorAll('[data-testid=stMain], "
                                          "[data-testid=stMainBlockContainer]')].map(e => e.scrollHeight), 900)")
                        page.set_viewport_size({"width": M162.VIEW["width"], "height": min(int(h) + 80, 6000)})
                        page.wait_for_timeout(1500)
                    page.screenshot(path=os.path.join(shots, f"{P}{first + i:02d}_{name}{'_full' if full else ''}.png"))
                    if not full:
                        rows.append({"order": first + i, "page": name, "url": f"/{url}", "seconds_to_chart": round(dt, 2),
                                     "timed_gate": False, "cold_cache": False, "limit_s": M162.LIMIT_S,
                                     "pass": dt <= M162.LIMIT_S})
                        log(f"page {name}: {dt:.2f} s")
                    ctx.close()
            br.close()
    finally:
        proc.terminate()
        proc.wait(timeout=30)
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    M162.P = P  # screenshot names m16_6_NN_<page>.png
    plan_sha = {PLAN: sha_lf(PLAN), A1: sha_lf(A1)}
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    dirty = git("status", "--porcelain", "--", "src", "tests", "experiments/dashboard", "config")
    log(f"m16_6 start; plan LF SHA256 {plan_sha}; deviations {dev_commit}; uncommitted: {'yes' if dirty else 'none'}")
    if not sr.hydrus_available():
        raise SystemExit("results/m14_7 or results/m14_8 missing: stop and report (A1)")
    sha = data.verify(str(data.pack_dir()))
    log(f"m16_1 pack SHA256: {len(sha)} files match")
    gates = [gate_g1()]
    log(f"G1 {gates[-1]['status']}")
    if gates[-1]["status"] != "PASS":
        raise SystemExit("G1 FAIL: stop (plan section 3)")
    gates.append(gate_a1_g1())
    log(f"A1-G1 {gates[-1]['status']}: {json.dumps(gates[-1]['observed']['runs'])}")
    gates.append(gate_a1_g2())
    log(f"A1-G2 {gates[-1]['status']}: {gates[-1]['observed']['checks']}")
    gates.append(gate_g3())
    log(f"G3 {gates[-1]['status']}: {gates[-1]['observed']}")
    rows, external, seq = M162.screens(OUT)
    rows += sim_screens(OUT, len(M162.TIMED + M162.EXTRA) + 1)
    pd.DataFrame(rows).to_csv(os.path.join(OUT, P + "page_timing.csv"), index=False, lineterminator="\n")
    shots = sorted(os.listdir(os.path.join(OUT, "screens")))
    seq_t = mark("pytest start")
    runs, cases = pytest_dirs()
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    golden = [c for c in cases if "m13_1" in c["classname"]]
    ok2 = (all(r["completed"] and r["returncode"] == 0 for r in runs) and all(c["pass"] for c in cases)
           and sm.returncode == 0 and golden and all(c["pass"] for c in golden)
           and len(shots) == 2 * len(M162.TIMED + M162.EXTRA + SIM_PAGES))
    gates.append({"gate_id": "G2_NO_EFFECT", "status": "PASS" if ok2 else "FAIL",
                  "observed": {"pytest": runs, "n_tests": len(cases), "n_pass": sum(c["pass"] for c in cases),
                               "n_skipped": sum(c["skipped"] for c in cases),
                               "m13_1_tests": {"n": len(golden), "n_pass": sum(c["pass"] for c in golden)},
                               "smoke_returncode": sm.returncode, "screens": shots,
                               "page_timing": rows, "requests_leaving_localhost": external,
                               "order": {"screens_done": seq["server_stop"], "pytest_start": seq_t}}})
    gates.append(from_cases("G4_LABELS", cases, "TestLabels"))
    a1 = [c for c in cases if c["classname"].endswith("TestA1")]
    for gid, names in (("A1_G3_SENSOR_TRUTH_SPLIT", ("test_g3_sensor_truth_split_reservoir", "test_g3_g4_hydrus_and_sapa")),
                       ("A1_G4_SOURCES", ("test_g4_sources_reservoir", "test_references_listed",
                                          "test_g3_g4_hydrus_and_sapa"))):
        cs = [c for c in a1 if c["name"] in names]
        gates.append({"gate_id": gid, "status": "PASS" if len(cs) == len(names) and all(
            c["pass"] and not c["skipped"] for c in cs) else "FAIL",
            "observed": {"tests": [c["name"] for c in cs], "n_pass": sum(c["pass"] for c in cs),
                         "source": "tests/dashboard/test_simulate.py TestA1"}})
    for g in gates:
        log(f"{g['gate_id']} {g['status']}")
    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"), json.dumps(
        {"task": "m16_6", "part": "A + A1 (part B not run)", "overall_status": status, "plan_sha256_lf": plan_sha,
         "deviations_commit": dev_commit, "m16_1_pack": {"dir": str(data.pack_dir()), "sha256_checked": len(sha)},
         "gates": gates}, indent=2, ensure_ascii=False, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p: metadata.version(p) for p in PACKAGES}, "git_head": git("rev-parse", "HEAD")}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    log(f"m16_6 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(M162.LOG) + "\n")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m16_6/m16_6_report.md first")
    dst = "artifacts/results/m16_6"
    os.makedirs(os.path.join(dst, "screens"), exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f)) and not f.endswith(".xml")]
    shots = [f"screens/{f}" for f in sorted(os.listdir(os.path.join(OUT, "screens"))) if not f.endswith("_full.png")]
    for f in files + shots:
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    man = {"source": OUT, "files": {f: {"sha256": data.sha256(os.path.join(OUT, f)),
                                        "bytes": os.path.getsize(os.path.join(OUT, f))} for f in files + shots},
           "not_mirrored": "pytest JUnit XML and *_full.png screenshots (kept in results/m16_6)"}
    write_text(os.path.join(dst, P + "mirror_manifest.json"), json.dumps(man, indent=2) + "\n")
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files) + len(shots)} files to {dst}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["official"])
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "official":
        main()
    else:
        ap.error("--stage official or --mirror")
