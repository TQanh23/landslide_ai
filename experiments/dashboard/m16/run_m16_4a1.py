"""m16_4 amendment A1: materialized view mv_node_part, page timing measured again
(artifacts/decisions/m16_4_plan_amendment_A1.md sections 3-5).

A1-G1 migrate applies 001-003 on a new database, nothing the second time, 001/002 with the m16_4 SHA256; row counts
of plan section 2, mv_node_part 243 478 rows and populated, v_node_timeline 697 366; two loads, same digests.
A1-G2 m16_4 G2 in full, plus mv_node_part = node part of v_node_timeline (EXCEPT both ways, DISTINCT count).
A1-G3 m16_4 G3, plus REFRESH from the dashboard connection rejected (25006).
A1-G4 run_m16_2_screens.screens(), parquet then PostgreSQL; the 4 timed_gate pages in PostgreSQL mode <= 5.00 s.
A1-G5 pytest tests/ without and with LEWS_DB_URL, smoke test. A1-G6 (stage docker) m16_4 G6 on a clean clone.
Report only: TT_2017 slice timing (2 QC dicts x 5), EXPLAIN of the node-part query, load time, mv size.
Reuses the functions of run_m16_4_db.py (not edited); order checks use its counter (mark), never time.time().
The database stores the m16_1 values and computes no detector, level or threshold. Experimental prototype.

Run from the repo root, with LEWS_DB_URL set (PostgreSQL 16.15 on 5433, not Docker, for dev and official):
    python experiments/dashboard/m16/run_m16_4a1.py --stage dev --out <D: temp dir>   # lews_dev, MCC_S1 subset
    python experiments/dashboard/m16/run_m16_4a1.py --stage official                 # results/m16_4a1/
    python experiments/dashboard/m16/run_m16_4a1.py --stage docker                   # A1-G6 on a clean clone
    python experiments/dashboard/m16/run_m16_4a1.py --stage docker --after-fix       # A1-G6 after shm_size (A1-D11)
    python experiments/dashboard/m16/run_m16_4a1.py --stage g5diag                   # A1-D12, not a gate
    python experiments/dashboard/m16/run_m16_4a1.py --stage rowcheck                 # A1-D13, not a gate
    python experiments/dashboard/m16/run_m16_4a1.py --mirror                         # after the report
"""
import argparse
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import time
from importlib import metadata

sys.path.insert(0, os.path.abspath("."))
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("run_m16_4_db", "experiments/dashboard/m16/run_m16_4_db.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

OUT = "results/m16_4a1"
P = "m16_4a1_"
PLAN = "artifacts/decisions/m16_4_plan_amendment_A1.md"
DEV = "artifacts/decisions/m16_4a1_deviations.md"
M.OUT, M.P = OUT, P  # docker_g6 writes OUT/P files
REPLAY = ("TT_2017", "wsr", "HYD_TT_2017_k0")  # src/dashboard/views/replay.py: SCEN, RULE, NODE
N_SLICE = 5
D14_SLICE_S = "1.4-2.1"
M16_4_LOAD_S = 146.7
M16_4_G4 = {"map": 5.38, "node": 5.24, "replay": 6.35, "about": 2.60}  # m16_4 D15, PostgreSQL mode, 23/11
log, mark = M.log, M.mark


def label(gates) -> str:
    st = {g["gate_id"]: g["status"] for g in gates}
    if any(st.get(k) == "FAIL" for k in ("A1_G2_PARITY", "A1_G3_CONSTRAINTS")):
        return "A1_REVERT"
    need = ["A1_G1_SCHEMA_LOAD", "A1_G2_PARITY", "A1_G3_CONSTRAINTS", "A1_G4_PAGE_TIME_POSTGRESQL",
            "A1_G5_PYTEST", "A1_G6_DOCKER"]
    if any(k not in st for k in need):
        return "PENDING"
    others = all(st[k] == "PASS" for k in need if k != "A1_G4_PAGE_TIME_POSTGRESQL")
    if others:
        return "A1_PASS" if st["A1_G4_PAGE_TIME_POSTGRESQL"] == "PASS" else "A1_G4_FAIL"
    return "UNDETERMINED"  # a gate other than G2/G3/G4 failed: A1 section 4 names no label for it


def slice_timing(url, qcs) -> list:
    from src.dashboard.repository import PostgresRepository
    pg = PostgresRepository(url)
    rows = []
    for qc in qcs:
        ts = []
        for _ in range(N_SLICE):
            t0 = time.perf_counter()
            n = len(pg.timeline(REPLAY[0], qc, *REPLAY[1:]))
            ts.append(time.perf_counter() - t0)
        rows.append({"scenario": REPLAY[0], "qc_thresholds": qc, "rule": REPLAY[1], "node_id": REPLAY[2], "rows": n,
                     "n": N_SLICE, "median_s": round(statistics.median(ts), 3), "min_s": round(min(ts), 3),
                     "max_s": round(max(ts), 3), "all_s": " ".join(f"{t:.3f}" for t in ts),
                     "m16_4_d14_s": D14_SLICE_S})
    pg.engine.dispose()
    return rows


def explain(eng, qc) -> str:
    from psycopg import sql
    from src.dashboard.repository import TL_COLUMNS, TL_SITE
    cols = ", ".join(f'"{c}"' for c in TL_COLUMNS if c not in TL_SITE)
    q = sql.SQL("EXPLAIN (ANALYZE, BUFFERS) SELECT " + cols + " FROM mv_node_part WHERE scenario = {} AND "
                "qc_thresholds = {} AND rule = {} AND node_id = {} ORDER BY \"timestamp\"").format(
        *map(sql.Literal, (REPLAY[0], qc) + REPLAY[1:]))
    with eng.connect() as c:
        raw = c.connection.driver_connection
        with raw.cursor() as cur:
            text_q = q.as_string(raw)
            plan = [r[0] for r in cur.execute(q).fetchall()]
    return text_q + "\n\n" + "\n".join(plan) + "\n"


def g2_view(eng) -> list:
    from sqlalchemy import text
    t = M.load_module("m16_4a1_test_mv", "tests/db/test_mv_node_part.py")
    with eng.connect() as c:
        n_ns = c.execute(text("SELECT count(*) FROM node_state")).scalar_one()
        got = {k: c.execute(text(s)).scalar_one() for k, s in (("mv EXCEPT view", t.SQL_MV_MINUS_VIEW),
                                                               ("view EXCEPT mv", t.SQL_VIEW_MINUS_MV),
                                                               ("view DISTINCT node part", t.SQL_VIEW_DISTINCT))}
    return [{"item": "G2-view: mv_node_part EXCEPT node part of v_node_timeline", "rows_pg": got["mv EXCEPT view"],
             "pass": got["mv EXCEPT view"] == 0},
            {"item": "G2-view: node part of v_node_timeline EXCEPT mv_node_part", "rows_pg": got["view EXCEPT mv"],
             "pass": got["view EXCEPT mv"] == 0},
            {"item": "G2-view: DISTINCT node part of v_node_timeline rows = node_state rows",
             "rows_pg": got["view DISTINCT node part"], "rows_parquet": n_ns,
             "pass": got["view DISTINCT node part"] == n_ns}]


def g3_refresh(url):
    from sqlalchemy import exc, text
    from src.dashboard.repository import PostgresRepository
    repo = PostgresRepository(url)
    with repo.engine.connect() as c:
        try:
            c.execute(text("REFRESH MATERIALIZED VIEW mv_node_part"))
            state = None
        except exc.DBAPIError as e:
            state = e.orig.sqlstate
    repo.engine.dispose()
    return state


def main(stage, out=None):
    global OUT
    import pandas as pd  # noqa: F401  (pandas import before the repositories, as run_m16_4_db)
    from sqlalchemy import text
    from src.dashboard import data
    from src.dashboard.repository import ParquetRepository, PostgresRepository
    from src.db import docs, load as L
    from src.db.connection import engine
    from src.db.migrate import files, migrate
    t_mv = M.load_module("m16_4a1_test_mv_sha", "tests/db/test_mv_node_part.py")
    if out:
        OUT = M.OUT = out
    os.makedirs(OUT, exist_ok=True)
    url = os.environ.get("LEWS_DB_URL")
    if not url:
        raise SystemExit("set LEWS_DB_URL (PostgreSQL 16.15 on 5433, not Docker) first")
    dev = stage == "dev"
    plan_commit = M.git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = M.git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    dirty = M.git("status", "--porcelain", "--", "src", "tests", "db", "experiments/dashboard", ".gitattributes")
    eng = engine(url)
    with eng.connect() as c:
        server = c.execute(text("SHOW server_version")).scalar_one()
        dbname = c.execute(text("SELECT current_database()")).scalar_one()
        n_rel = c.execute(text("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                               "WHERE n.nspname = 'public'")).scalar_one()
    log(f"m16_4a1 start; stage {stage}; plan A1 {plan_commit}; deviations {dev_commit}; uncommitted: "
        f"{'yes' if dirty else 'none'}; PostgreSQL {server}, database {dbname}, public relations before {n_rel}")
    cfg = {"stage": stage, "plan_commit": plan_commit, "deviations_commit": dev_commit, "database": dbname,
           "postgresql_server_version": server, "public_relations_before_migrate": n_rel,
           "load_only": list(L.DEV_ONLY) if dev else None, "pack_dir": str(data.pack_dir()),
           "page_limit_s": M.LIMIT_S, "plan_rows": L.PLAN_ROWS, "plan_timeline_rows": L.PLAN_TIMELINE_ROWS,
           "mv_rows": L.PLAN_ROWS["node_state"], "m16_4_migration_sha256": t_mv.M16_4_SHA,
           "slice_timing": {"slice": REPLAY, "repeats_per_qc": N_SLICE}, "m16_4_g4_postgresql_s": M16_4_G4}
    M.write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2) + "\n")
    s_cfg = mark("experiment config written")
    gates = []

    # A1-G1
    s_m = mark("migrate 1")
    m1 = migrate(eng)
    m2 = migrate(eng)
    with eng.connect() as c:
        shas = dict(c.execute(text("SELECT version, sha256 FROM schema_migrations")).fetchall())
    log(f"migrate 1 applied {m1}; migrate 2 applied {m2}; schema_migrations {shas}")
    s_l = mark("load 1")
    t0 = time.perf_counter()
    r1 = L.load(eng, only=L.DEV_ONLY if dev else None)
    t_load = time.perf_counter() - t0
    with eng.connect() as c:
        d1 = {t: L.digest(c, t) for t in L.TABLES + [L.MV]}
    mark("load 2")
    t0 = time.perf_counter()
    r2 = L.load(eng, only=L.DEV_ONLY if dev else None)
    t_load2 = time.perf_counter() - t0
    with eng.connect() as c:
        d2 = {t: L.digest(c, t) for t in L.TABLES + [L.MV]}
        n_view = c.execute(text("SELECT count(*) FROM v_node_timeline")).scalar_one()
        n_mv = c.execute(text("SELECT count(*) FROM mv_node_part")).scalar_one()
        populated = c.execute(text("SELECT ispopulated FROM pg_matviews WHERE matviewname = 'mv_node_part'")
                              ).scalar_one()
        mv_bytes = c.execute(text("SELECT pg_total_relation_size('mv_node_part')")).scalar_one()
    log(f"load: {len(r1['checks'])} pack checks PASS, {t_load:.1f} s and {t_load2:.1f} s; mv_node_part {n_mv} rows "
        f"(populated {populated}, {mv_bytes} bytes); twice same content: {d1 == d2}")
    want = {t: d1[t][0] for t in L.TABLES} if dev else L.PLAN_ROWS
    rc = [{"table": t, "rows": r1["counts"][t], "plan_rows": L.PLAN_ROWS[t], "pass": r1["counts"][t] == want[t]}
          for t in L.TABLES]
    rc.append({"table": "v_node_timeline", "rows": n_view, "plan_rows": L.PLAN_TIMELINE_ROWS,
               "pass": dev or n_view == L.PLAN_TIMELINE_ROWS})
    rc.append({"table": "mv_node_part", "rows": n_mv, "plan_rows": L.PLAN_ROWS["node_state"],
               "pass": populated and n_mv == r1[L.MV] == r2[L.MV] == r1["counts"]["node_state"]
               and (dev or n_mv == L.PLAN_ROWS["node_state"])})
    M.write_csv(os.path.join(OUT, P + "row_counts.csv"), rc)
    want_m1 = [f.name for f in files()]
    sha_ok = all(shas.get(k) == v for k, v in t_mv.M16_4_SHA.items())
    ok1 = (all(r["pass"] for r in rc) and d1 == d2 and r1["counts"] == r2["counts"] and m2 == []
           and m1 == want_m1 == ["001_init.sql", "002_views.sql", "003_mv_node_part.sql"] and sha_ok)
    gates.append({"gate_id": "A1_G1_SCHEMA_LOAD", "status": "PASS" if ok1 else "FAIL",
                  "observed": {"rows": rc, "migrate_1": m1, "migrate_2": m2, "schema_migrations": shas,
                               "m16_4_sha256_equal": sha_ok, "mv_populated": populated,
                               "load_twice_same_digest": d1 == d2, "digests": {k: list(v) for k, v in d1.items()},
                               "load_s": [round(t_load, 1), round(t_load2, 1)], "m16_4_load_s": M16_4_LOAD_S,
                               "mv_node_part_bytes": mv_bytes, "pack_checks": r1["checks"],
                               "rule": "new database: migrate applies 001-003, then nothing; dev: counts equal the "
                                       "loaded frames (subset); official: plan section 2"}})
    log(f"A1-G1 {gates[-1]['status']}")

    # A1-G2
    s_2 = mark("A1-G2 parity")
    pq_, pg_ = ParquetRepository(), PostgresRepository(url)
    o = pq_.options()
    combos = [L.DEV_ONLY + (n,) for n in o["MCC_S1"]["nodes"]] if dev else \
        [(s, q, r, n) for s in data.SCENARIOS for q in o[s]["qc"] for r in o[s]["rules"] for n in o[s]["nodes"]]
    readers = ["sites"] if dev else ["options", "sites", "truth", "milestones", "durations"]
    par = M.g2(pg_, pq_, combos, readers, full=not dev)
    pg_.engine.dispose()
    par += g2_view(eng)
    M.write_csv(os.path.join(OUT, P + "parity.csv"),
                [{k: r.get(k, "") for k in ("item", "rows_pg", "rows_parquet", "cols_pg", "cols_parquet",
                                            "same_columns_in_order", "same_dtypes", "cells_differ",
                                            "assert_frame_equal", "pass")} for r in par])
    n_tl = sum(1 for r in par if r["item"].startswith("timeline/"))
    ok2 = all(r["pass"] for r in par) and (dev or n_tl == 20)
    gates.append({"gate_id": "A1_G2_PARITY", "status": "PASS" if ok2 else "FAIL",
                  "observed": {"timeline_combinations": n_tl, "items": par,
                               "rule": "assert_frame_equal(check_exact) and 0 cells differ (NaN equal to NaN); "
                                       "G2-view EXCEPT both ways 0 rows, DISTINCT rows = node_state rows"}})
    log(f"A1-G2 {gates[-1]['status']}: {sum(r['pass'] for r in par)}/{len(par)} items")

    # A1-G3
    s_3 = mark("A1-G3 constraints")
    g = M.g3(eng)
    refresh_state = g3_refresh(url)
    g["gate_id"] = "A1_G3_CONSTRAINTS"
    g["observed"]["dashboard_refresh_sqlstate"] = refresh_state
    g["status"] = "PASS" if g["status"] == "PASS" and refresh_state == "25006" else "FAIL"
    gates.append(g)
    log(f"A1-G3 {g['status']} (dashboard REFRESH sqlstate {refresh_state})")
    paths = docs.write(OUT, eng, prefix=P)
    log(f"docs: {[str(p) for p in paths.values()]}")

    # report only
    s_r = mark("slice timing and EXPLAIN (report only)")
    if dev:
        pg = PostgresRepository(url)  # dev: the loaded subset has no TT_2017; one MCC_S1 slice checks the code runs
        t0 = time.perf_counter()
        n = len(pg.timeline(*L.DEV_ONLY, o["MCC_S1"]["nodes"][0]))
        sl = [{"slice": "/".join(L.DEV_ONLY + (o["MCC_S1"]["nodes"][0],)), "rows": n,
               "s": round(time.perf_counter() - t0, 3)}]
        pg.engine.dispose()
        M.write_csv(os.path.join(OUT, P + "slice_timing.csv"), sl)
    else:
        qcs = o["TT_2017"]["qc"]
        sl = slice_timing(url, qcs)
        M.write_csv(os.path.join(OUT, P + "slice_timing.csv"), sl)
        M.write_text(os.path.join(OUT, P + "explain.txt"), "\n".join(explain(eng, q) for q in qcs))
    log(f"slice timing: {sl}")
    eng.dispose()

    if not dev:
        s_4 = mark("A1-G4 page timing (parquet, then PostgreSQL)")
        timing = []
        for mode, u in (("parquet", None), ("postgresql", url)):
            rows, ext = M.page_timing(mode, u)
            timing += rows
            log(f"{mode}: {[(r['page'], r['seconds_to_chart']) for r in rows]}; external requests {len(ext)}")
        pq_s = {r["page"]: r["seconds_to_chart"] for r in timing if r["mode"] == "parquet"}
        for r in timing:
            r["ratio_pg_parquet"] = (round(r["seconds_to_chart"] / pq_s[r["page"]], 3)
                                     if r["mode"] == "postgresql" and pq_s.get(r["page"]) else "")
            r["m16_4_postgresql_s"] = M16_4_G4.get(r["page"], "") if r["mode"] == "postgresql" else ""
        M.write_csv(os.path.join(OUT, P + "page_timing.csv"), timing)
        timed = [r for r in timing if r["mode"] == "postgresql" and r["timed_gate"]]
        gates.append({"gate_id": "A1_G4_PAGE_TIME_POSTGRESQL",
                      "status": "PASS" if len(timed) == 4 and all(r["seconds_to_chart"] <= M.LIMIT_S for r in timed)
                      else "FAIL",
                      "observed": {"limit_s": M.LIMIT_S, "postgresql_timed_pages": timed,
                                   "m16_4_postgresql_s_2026_11_23": M16_4_G4, "all_rows": P + "page_timing.csv",
                                   "rule": "run_m16_2_screens.screens(): seconds from goto until the chart is visible "
                                           "after one untimed first open (m16_2 D12); one measurement per page"}})
        log(f"A1-G4 {gates[-1]['status']}")
        s_5 = mark("A1-G5 pytest (no LEWS_DB_URL, then LEWS_DB_URL)")
        py = [M.pytest_mode("parquet", None), M.pytest_mode("postgresql", url)]
        sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
        ok5 = all(p["pass"] for p in py) and py[0]["n_tests_db"] > 0 and py[1]["n_skipped"] == 0 \
            and sm.returncode == 0
        gates.append({"gate_id": "A1_G5_PYTEST", "status": "PASS" if ok5 else "FAIL",
                      "observed": {"pytest": py, "smoke_returncode": sm.returncode,
                                   "smoke_tail": sm.stdout.strip().splitlines()[-2:],
                                   "rule": "without LEWS_DB_URL the pg tests are skipped; with it none is skipped "
                                           "(tests/db/test_mv_node_part.py included)"}})
        log(f"A1-G5 {gates[-1]['status']}")
        order_ok = s_cfg < s_m < s_l < s_2 < s_3 < s_r < s_4 < s_5
    else:
        order_ok = s_cfg < s_m < s_l < s_2 < s_3 < s_r
    gates.sort(key=lambda x: x["gate_id"])
    status = "PASS" if all(x["status"] == "PASS" for x in gates) and order_ok else "FAIL"
    M.write_text(os.path.join(OUT, P + "gate_result.json"), json.dumps(
        {"task": "m16_4a1", "stage": stage, "overall_status": status, "conclusion": label(gates),
         "plan_commit": plan_commit, "deviations_commit": dev_commit, "order_ok": order_ok, "order": M.SEQ,
         "m16_1_pack": {"dir": r1["pack_dir"], "sha256_checked": len(data.verify(str(data.pack_dir())))},
         "gates": gates}, indent=2, ensure_ascii=False, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(), "postgresql_server_version": server,
           "postgresql_install": "EDB binaries zip postgresql-16.15-2-windows-x64 (initdb, port 5433; not Docker)",
           "packages": {p: metadata.version(p) for p in M.PACKAGES}, "git_head": M.git("rev-parse", "HEAD"),
           "images": "filled by --stage docker"}
    M.write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    log(f"m16_4a1 done: {[(x['gate_id'], x['status']) for x in gates]}; order {order_ok}; overall {status}; "
        f"conclusion {label(gates)}")
    M.write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(M.LOG) + "\n")


def docker(after_fix=False):
    """m16_4 docker_g6 on a clean clone (writes OUT/P files), then the A1 loader checks from its log.
    after_fix (A1-D11): the run after shm_size gets its own gate id and build log; A1_G6_DOCKER (run 2) is kept."""
    gid = "A1_G6_DOCKER_AFTER_FIX" if after_fix else "A1_G6_DOCKER"
    build = os.path.join(OUT, P + "docker_build.txt")
    keep = build + ".run2" if after_fix and os.path.exists(build) else None
    if keep:
        shutil.copyfile(build, keep)  # docker_g6() overwrites the run-2 log
    M.docker_g6()
    if keep:
        os.replace(build, os.path.join(OUT, P + "docker_build_after_fix.txt"))
        os.replace(keep, build)
        build = os.path.join(OUT, P + "docker_build_after_fix.txt")
    gp = os.path.join(OUT, P + "gate_result.json")
    g = json.load(open(gp, encoding="utf-8"))
    g6 = next(x for x in g["gates"] if x["gate_id"] == "G6_DOCKER_CLEAN_CLONE")
    txt = open(build, encoding="utf-8").read()
    applied = "migrate: applied ['001_init.sql', '002_views.sql', '003_mv_node_part.sql']" in txt
    refreshed = "mv_node_part refreshed, 243478 rows" in txt
    g6.update(gate_id=gid, status="PASS" if g6["status"] == "PASS" and applied and refreshed else "FAIL")
    g6["observed"].update(loader_applied_001_003=applied, loader_refreshed_mv_243478=refreshed,
                          log=os.path.basename(build))
    g["gates"] = sorted([x for x in g["gates"] if x is g6 or x["gate_id"] != gid], key=lambda x: x["gate_id"])
    g["overall_status"] = "PASS" if all(x["status"] == "PASS" for x in g["gates"]) and g["order_ok"] else "FAIL"
    g["conclusion"] = label(g["gates"])
    M.write_text(gp, json.dumps(g, indent=2, ensure_ascii=False, default=str) + "\n")
    msg = f"{gid} {g6['status']} (applied 001-003 {applied}, mv refreshed {refreshed}); conclusion {g['conclusion']}"
    print(msg)
    with open(os.path.join(OUT, P + "run_log.txt"), "a", encoding="utf-8", newline="\n") as f:
        f.write(msg + "\n")


def g5diag():
    """A1-D12, not a gate: the pytest command of pytest_mode() -> run_m16_2_screens.run_pytest(), once per mode,
    junit kept in results/m16_4a1/g5diag/. Writes m16_4a1_g5diag.csv and _summary.txt, never the gate file."""
    import csv
    import xml.etree.ElementTree as ET
    url = os.environ.get("LEWS_DB_URL")
    if not url or not url.endswith("/lews"):
        raise SystemExit("set LEWS_DB_URL to the lews database (PostgreSQL 16, port 5433)")
    d = os.path.join(OUT, "g5diag")
    os.makedirs(d, exist_ok=True)
    rows, summary = [], []
    for mode, u in (("parquet", None), ("postgresql", url)):
        env = {k: v for k, v in os.environ.items() if k != "LEWS_DB_URL"}
        if u:
            env["LEWS_DB_URL"] = u
        xml = os.path.join(d, f"{P}g5diag_{mode}.xml")
        s = mark(f"g5diag pytest {mode}")
        r = subprocess.run([sys.executable, "-X", "faulthandler", "-m", "pytest", "tests/", "-q", "-rf", "-p",
                            "no:cacheprovider", f"--junitxml={xml}"], capture_output=True, text=True, env=env)
        last = (r.stdout.strip().splitlines() or [""])[-1]
        line = f"{mode}: rc {r.returncode}, junit {os.path.exists(xml)}, {last}"
        log(f"g5diag {line} (mark {s})")
        summary.append(line)
        if not os.path.exists(xml):
            summary += ["  stderr tail:"] + ["  " + x for x in r.stderr.strip().splitlines()[-25:]]
            continue
        for tc in ET.parse(xml).getroot().iter("testcase"):
            bad = tc.find("failure") if tc.find("failure") is not None else tc.find("error")
            out = "skipped" if tc.find("skipped") is not None else ("passed" if bad is None else bad.tag)
            msg = "" if bad is None else " ".join((bad.get("message") or "").split())[:300]
            rows.append({"mode": mode, "test": f"{tc.get('classname')}::{tc.get('name')}", "outcome": out,
                         "message": msg})
            if bad is not None:
                summary.append(f"  {out.upper()} {tc.get('classname')}::{tc.get('name')}: {msg}")
    M.write_csv(os.path.join(OUT, P + "g5diag.csv"), rows)
    M.write_text(os.path.join(OUT, P + "g5diag_summary.txt"),
                 "m16_4a1 A1-D12 G5 diagnosis (not a gate; A1-G5 stays FAIL)\n" + "\n".join(summary) + "\n")
    with open(os.path.join(OUT, P + "run_log.txt"), "a", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(M.LOG) + "\n")
    M.LOG.clear()
    print("\n".join(summary))


def rowcheck():
    """A1-D13, not a gate: row counts of lews after the g5diag PostgreSQL pass."""
    from sqlalchemy import text
    from src.db import load as L
    from src.db.connection import engine
    eng = engine(os.environ["LEWS_DB_URL"])
    with eng.connect() as c:
        n = {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar_one() for t in L.TABLES}
        n["v_node_timeline"] = c.execute(text("SELECT count(*) FROM v_node_timeline")).scalar_one()
        n["mv_node_part"] = c.execute(text("SELECT count(*) FROM mv_node_part")).scalar_one()
        pop = c.execute(text("SELECT ispopulated FROM pg_matviews WHERE matviewname = 'mv_node_part'")).scalar_one()
    eng.dispose()
    want = {**L.PLAN_ROWS, "v_node_timeline": L.PLAN_TIMELINE_ROWS, "mv_node_part": L.PLAN_ROWS["node_state"]}
    rows = [{"table": t, "rows": n[t], "plan_rows": want[t], "pass": n[t] == want[t]} for t in want]
    rows[-1]["pass"] = rows[-1]["pass"] and pop is True
    rows[-1]["table"] = f"mv_node_part (ispopulated {pop})"
    M.write_csv(os.path.join(OUT, P + "row_counts_recheck.csv"), rows)
    bad = [r for r in rows if not r["pass"]]
    print(f"rowcheck: {len(rows) - len(bad)}/{len(rows)} match" + (f"; MISMATCH {bad}" if bad else ""))


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit(f"write {rpath} first")
    dst = "artifacts/results/m16_4a1"
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(OUT, dst, ignore=shutil.ignore_patterns("*.xml", "screens*"))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done to {dst}, artifacts/gates, reports/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official", "docker", "g5diag", "rowcheck"])
    ap.add_argument("--after-fix", action="store_true", help="docker: A1_G6_DOCKER_AFTER_FIX (A1-D11)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "dev":
        if not a.out:
            raise SystemExit("--stage dev needs --out outside results/m16_4a1")
        main("dev", a.out)
    elif a.stage == "official":
        main("official")
    elif a.stage == "docker":
        docker(a.after_fix)
    elif a.stage == "g5diag":
        g5diag()
    elif a.stage == "rowcheck":
        rowcheck()
    else:
        ap.error("--stage or --mirror")
