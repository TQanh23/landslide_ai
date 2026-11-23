"""m16_4: PostgreSQL store and Docker Compose for the test dashboard (artifacts/decisions/m16_4_plan.md section 5).

G1 row counts = plan section 2; G2 PostgresRepository == ParquetRepository (20 combinations, NaN-aware, 0 cells
differ) and v_level_durations == m16_1_level_durations.csv; G3 constraints validated, bad rows rejected, dashboard
connection read-only; G4 every page <= 5 s in PostgreSQL mode (timed with run_m16_2_screens.screens); G5 pytest tests/
without and with LEWS_DB_URL, smoke test; G6 (stage docker) a clean clone: .env from .env.example,
`docker compose up -d --build`, loader exit 0, `pytest tests/db -m pg` in the dashboard container, health `ok`.
The database stores the m16_1 values and computes no detector, level or threshold. Order checks use a counter (mark),
never time.time(). Experimental prototype; no operational claim.

Run from the repo root, with LEWS_DB_URL set (PostgreSQL 16, not Docker, for dev and official):
    python experiments/dashboard/m16/run_m16_4_db.py --stage dev --out <scratch dir>   # lews_dev, MCC_S1 1 combo
    python experiments/dashboard/m16/run_m16_4_db.py --stage official                  # results/m16_4/
    python experiments/dashboard/m16/run_m16_4_db.py --stage docker                    # G6 on a clean clone
    python experiments/dashboard/m16/run_m16_4_db.py --mirror                          # after the report
"""
import argparse
import csv
import importlib.util
import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from importlib import metadata

sys.path.insert(0, os.path.abspath("."))

OUT = "results/m16_4"
P = "m16_4_"
PLAN = "artifacts/decisions/m16_4_plan.md"
DEV = "artifacts/decisions/m16_4_deviations.md"
LIMIT_S = 5.0
PACKAGES = ("psycopg", "psycopg-binary", "SQLAlchemy", "pandas", "pyarrow", "numpy", "streamlit", "playwright", "pytest")
IMAGES = ("postgres:16.15", "python:3.12.16-slim")
G6_ROOT = "D:/lews_g6"  # C: is almost full on this machine; the clean clone and its logs go to D:
LOG, SEQ = [], []


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def mark(name):
    SEQ.append(name)
    log(f"MARK {len(SEQ) - 1} {name}")
    return len(SEQ) - 1


def git(*args, cwd=None):
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd).stdout.strip()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def cell_diff(a, b) -> int:
    """Cells that differ, NaN equal to NaN (frames of the same shape and columns)."""
    import pandas as pd
    n = 0
    for c in a.columns:
        x, y = a[c], b[c]
        same = (x == y).fillna(False).to_numpy(dtype=bool) | (pd.isna(x).to_numpy() & pd.isna(y).to_numpy())
        n += int((~same).sum())
    return n


def frame_parity(name, a, b) -> dict:
    import pandas as pd
    ok_cols = list(a.columns) == list(b.columns)
    ok_types = ok_cols and (a.dtypes == b.dtypes).all()
    n = cell_diff(a, b) if ok_cols and len(a) == len(b) else None
    try:
        pd.testing.assert_frame_equal(a, b, check_exact=True)
        exact = True
    except AssertionError:
        exact = False
    return {"item": name, "rows_pg": len(a), "rows_parquet": len(b), "cols_pg": a.shape[1], "cols_parquet": b.shape[1],
            "same_columns_in_order": ok_cols, "same_dtypes": bool(ok_types), "cells_differ": n,
            "assert_frame_equal": exact, "pass": exact and n == 0}


def g2(pg, pq, combos, readers, full) -> list:
    import pandas as pd
    from sqlalchemy import text
    rows = [frame_parity("timeline/" + "/".join(c), pg.timeline(*c), pq.timeline(*c)) for c in combos]
    for r in readers:
        if r in ("truth", "milestones", "durations"):
            rows.append(frame_parity(r, getattr(pg, r)(), getattr(pq, r)()))
    if "options" in readers:
        rows.append({"item": "options", "pass": pg.options() == pq.options()})
    if "sites" in readers:
        for s in (("TT_2017", "MCC_S1", "PUKRONGTA") if full else ("MCC_S1",)):
            rows.append({"item": f"sites/{s}", "pass": pg.sites(s) == pq.sites(s)})
    csv_ = pq.durations()
    with pg.engine.connect() as c:
        v = pd.read_sql(text("SELECT * FROM v_level_durations"), c)
    runs = set(zip(v["scenario"], v["qc_thresholds"], v["rule"]))
    csv_ = csv_[[k in runs for k in zip(csv_["scenario"], csv_["qc_thresholds"], csv_["rule"])]]
    keys = ["scenario", "qc_thresholds", "rule", "node_id", "site_id", "level"]
    v = v[list(csv_.columns)].astype(csv_.dtypes.to_dict()).sort_values(keys).reset_index(drop=True)
    rows.append(frame_parity("v_level_durations vs m16_1_level_durations.csv", v,
                             csv_.sort_values(keys).reset_index(drop=True)))
    return rows


def g3(eng) -> dict:
    from sqlalchemy import exc, text
    from src.dashboard.repository import PostgresRepository
    tl = load_module("m16_4_test_load", "tests/db/test_load.py")
    with eng.connect() as c:
        unvalidated = [r[0] for r in c.execute(text(
            "SELECT conname FROM pg_constraint WHERE connamespace = 'public'::regnamespace AND NOT convalidated"))]
        n_con = c.execute(text("SELECT count(*) FROM pg_constraint WHERE connamespace = 'public'::regnamespace"
                               )).scalar_one()
    cases = []
    for name, (stmts, state) in sorted(tl.BAD.items()):
        with eng.connect() as c:
            tr = c.begin()
            try:
                c.execute(text(stmts[-1]))
                got = None
            except exc.DBAPIError as e:
                got = e.orig.sqlstate
            finally:
                tr.rollback()
        cases.append({"case": name, "sql": stmts[-1], "expected_sqlstate": state, "sqlstate": got, "pass": got == state})
    repo = PostgresRepository()
    with repo.engine.connect() as c:
        ro = c.execute(text("SHOW default_transaction_read_only")).scalar_one()
        try:
            c.execute(text("INSERT INTO qc_config VALUES ('X_QC', 'test')"))
            ro_state = None
        except exc.DBAPIError as e:
            ro_state = e.orig.sqlstate
    repo.engine.dispose()
    ok = not unvalidated and all(x["pass"] for x in cases) and ro == "on" and ro_state == "25006"
    return {"gate_id": "G3_CONSTRAINTS_READ_ONLY", "status": "PASS" if ok else "FAIL",
            "observed": {"constraints": n_con, "not_validated": unvalidated, "bad_rows": cases,
                         "dashboard_default_transaction_read_only": ro, "dashboard_insert_sqlstate": ro_state}}


def page_timing(mode, url):
    """run_m16_2_screens.screens() in one mode; screenshots go to a temporary folder (not kept)."""
    scr = load_module("m16_2_screens", "experiments/dashboard/m16/run_m16_2_screens.py")
    old = os.environ.pop("LEWS_DB_URL", None)
    if url:
        os.environ["LEWS_DB_URL"] = url
    tmp = tempfile.mkdtemp(prefix="m16_4_screens_", dir="D:/")
    try:
        rows, external, seq = scr.screens(tmp)
    finally:
        os.environ.pop("LEWS_DB_URL", None)
        if old:
            os.environ["LEWS_DB_URL"] = old
        shutil.rmtree(tmp, ignore_errors=True)
    for line in scr.LOG:
        log(f"[{mode}] {line.split(' ', 1)[1]}")
    scr.LOG.clear()
    return [{"mode": mode, **r} for r in rows], external


def pytest_mode(mode, url):
    scr = load_module("m16_2_screens_pt", "experiments/dashboard/m16/run_m16_2_screens.py")
    old = os.environ.pop("LEWS_DB_URL", None)
    if url:
        os.environ["LEWS_DB_URL"] = url
    tmp = tempfile.mkdtemp(prefix="m16_4_pytest_", dir="D:/")
    try:
        runs, xml = scr.run_pytest(tmp)
        cases = scr.junit_cases(xml) if xml else []
    finally:
        os.environ.pop("LEWS_DB_URL", None)
        if old:
            os.environ["LEWS_DB_URL"] = old
        shutil.rmtree(tmp, ignore_errors=True)
    for line in scr.LOG:
        log(f"[pytest {mode}] {line.split(' ', 1)[1]}")
    n_pg = sum(1 for c in cases if c["classname"].startswith("tests.db"))
    return {"mode": mode, "runs": runs, "n_tests": len(cases), "n_pass": sum(c["pass"] for c in cases),
            "n_skipped": sum(c["skipped"] for c in cases), "n_tests_db": n_pg,
            "failed": [f"{c['classname']}::{c['name']}" for c in cases if not c["pass"]],
            "completed": bool(xml), "pass": bool(xml) and all(c["pass"] for c in cases)}


def main(stage, out=None):
    global OUT
    import pandas as pd
    from sqlalchemy import text
    from src.dashboard import data
    from src.dashboard.repository import ParquetRepository, PostgresRepository
    from src.db import docs, load as L
    from src.db.connection import engine
    from src.db.migrate import migrate
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    url = os.environ.get("LEWS_DB_URL")
    if not url:
        raise SystemExit("set LEWS_DB_URL (PostgreSQL 16, not Docker) first")
    dev = stage == "dev"
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    dirty = git("status", "--porcelain", "--", "src", "tests", "db", "experiments/dashboard")
    eng = engine(url)
    with eng.connect() as c:
        server = c.execute(text("SHOW server_version")).scalar_one()
        dbname = c.execute(text("SELECT current_database()")).scalar_one()
    log(f"m16_4 start; stage {stage}; plan {plan_commit}; deviations {dev_commit}; uncommitted: "
        f"{'yes' if dirty else 'none'}; PostgreSQL {server}, database {dbname}")
    cfg = {"stage": stage, "plan_commit": plan_commit, "deviations_commit": dev_commit, "database": dbname,
           "postgresql_server_version": server, "load_only": list(L.DEV_ONLY) if dev else None,
           "pack_dir": str(data.pack_dir()), "page_limit_s": LIMIT_S, "plan_rows": L.PLAN_ROWS,
           "plan_timeline_rows": L.PLAN_TIMELINE_ROWS, "images": list(IMAGES)}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2) + "\n")
    s_cfg = mark("experiment config written")
    gates = []

    s_m = mark("migrate 1")
    m1 = migrate(eng)
    m2 = migrate(eng)
    log(f"migrate 1 applied {m1}; migrate 2 applied {m2}")
    s_l = mark("load 1")
    t0 = time.perf_counter()
    r1 = L.load(eng, only=L.DEV_ONLY if dev else None)
    t_load = time.perf_counter() - t0
    with eng.connect() as c:
        d1 = {t: L.digest(c, t) for t in L.TABLES}
    mark("load 2")
    r2 = L.load(eng, only=L.DEV_ONLY if dev else None)
    with eng.connect() as c:
        d2 = {t: L.digest(c, t) for t in L.TABLES}
        n_view = c.execute(text("SELECT count(*) FROM v_node_timeline")).scalar_one()
    log(f"load: {len(r1['checks'])} pack checks PASS, {t_load:.1f} s; twice same content: {d1 == d2}")
    want = {t: d1[t][0] for t in L.TABLES} if dev else L.PLAN_ROWS
    rc = [{"table": t, "rows": r1["counts"][t], "plan_rows": L.PLAN_ROWS[t], "pass": r1["counts"][t] == want[t]}
          for t in L.TABLES]
    rc.append({"table": "v_node_timeline", "rows": n_view, "plan_rows": L.PLAN_TIMELINE_ROWS,
               "pass": dev or n_view == L.PLAN_TIMELINE_ROWS})
    write_csv(os.path.join(OUT, P + "row_counts.csv"), rc)
    ok1 = all(r["pass"] for r in rc) and d1 == d2 and r1["counts"] == r2["counts"] and m2 == []
    gates.append({"gate_id": "G1_ROW_COUNTS", "status": "PASS" if ok1 else "FAIL",
                  "observed": {"rows": rc, "pack_checks": r1["checks"], "migrate_1": m1, "migrate_2": m2,
                               "load_twice_same_digest": d1 == d2, "load_s": round(t_load, 1),
                               "rule": "dev: counts equal the loaded frames (subset); official: plan section 2"}})

    s_2 = mark("G2 parity")
    pq_, pg_ = ParquetRepository(), PostgresRepository(url)
    o = pq_.options()
    combos = [L.DEV_ONLY + (n,) for n in o["MCC_S1"]["nodes"]] if dev else \
        [(s, q, r, n) for s in data.SCENARIOS for q in o[s]["qc"] for r in o[s]["rules"] for n in o[s]["nodes"]]
    readers = ["sites"] if dev else ["options", "sites", "truth", "milestones", "durations"]
    par = g2(pg_, pq_, combos, readers, full=not dev)
    pg_.engine.dispose()
    write_csv(os.path.join(OUT, P + "parity.csv"),
              [{k: r.get(k, "") for k in ("item", "rows_pg", "rows_parquet", "cols_pg", "cols_parquet",
                                          "same_columns_in_order", "same_dtypes", "cells_differ", "assert_frame_equal",
                                          "pass")} for r in par])
    n_tl = sum(1 for r in par if r["item"].startswith("timeline/"))
    ok2 = all(r["pass"] for r in par) and (dev or n_tl == 20)
    gates.append({"gate_id": "G2_PARITY", "status": "PASS" if ok2 else "FAIL",
                  "observed": {"timeline_combinations": n_tl, "items": par,
                               "rule": "assert_frame_equal(check_exact) and 0 cells differ (NaN equal to NaN)"}})
    log(f"G2 {gates[-1]['status']}: {sum(r['pass'] for r in par)}/{len(par)} items")

    s_3 = mark("G3 constraints")
    gates.append(g3(eng))
    log(f"G3 {gates[-1]['status']}")
    paths = docs.write(OUT, eng)
    log(f"docs: {[str(p) for p in paths.values()]}")
    eng.dispose()

    timing = []
    if not dev:
        s_4 = mark("G4 page timing (parquet, then PostgreSQL)")
        for mode, u in (("parquet", None), ("postgresql", url)):
            rows, ext = page_timing(mode, u)
            timing += rows
            log(f"{mode}: {[(r['page'], r['seconds_to_chart']) for r in rows]}; external requests {len(ext)}")
        write_csv(os.path.join(OUT, P + "page_timing.csv"), timing)
        timed = [r for r in timing if r["mode"] == "postgresql" and r["timed_gate"]]
        gates.append({"gate_id": "G4_PAGE_TIME_POSTGRESQL",
                      "status": "PASS" if timed and all(r["seconds_to_chart"] <= LIMIT_S for r in timed) else "FAIL",
                      "observed": {"limit_s": LIMIT_S, "postgresql_timed_pages": timed,
                                   "all_rows": "m16_4_page_timing.csv",
                                   "rule": "run_m16_2_screens.screens(): seconds from goto until the chart is visible "
                                           "after one untimed first open (m16_2 D12), in each mode"}})
        s_5 = mark("G5 pytest (no LEWS_DB_URL, then LEWS_DB_URL)")
        py = [pytest_mode("parquet", None), pytest_mode("postgresql", url)]
        sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
        ok5 = all(p["pass"] for p in py) and py[0]["n_tests_db"] > 0 and py[1]["n_skipped"] == 0 and sm.returncode == 0
        gates.append({"gate_id": "G5_PYTEST_BOTH_MODES", "status": "PASS" if ok5 else "FAIL",
                      "observed": {"pytest": py, "smoke_returncode": sm.returncode,
                                   "smoke_tail": sm.stdout.strip().splitlines()[-2:],
                                   "rule": "without LEWS_DB_URL the pg tests are skipped; with it none is skipped"}})
        for g in gates[-2:]:
            log(f"{g['gate_id']} {g['status']}")
        order_ok = s_cfg < s_m < s_l < s_2 < s_3 < s_4 < s_5
    else:
        order_ok = s_cfg < s_m < s_l < s_2 < s_3
    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] == "PASS" for g in gates) and order_ok else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"), json.dumps(
        {"task": "m16_4", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
         "deviations_commit": dev_commit, "order_ok": order_ok, "order": SEQ,
         "m16_1_pack": {"dir": r1["pack_dir"], "sha256_checked": len(data.verify(str(data.pack_dir())))},
         "gates": gates}, indent=2, ensure_ascii=False, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(), "postgresql_server_version": server,
           "postgresql_install": "EDB binaries zip postgresql-16.15-2-windows-x64 (initdb, port 5433; not Docker)",
           "packages": {p: metadata.version(p) for p in PACKAGES}, "git_head": git("rev-parse", "HEAD"),
           "images": "filled by --stage docker"}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    log(f"m16_4 done: {[(g['gate_id'], g['status']) for g in gates]}; order {order_ok}; overall {status}")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def sh(cmd, cwd, lines, timeout=3600):
    t0 = time.perf_counter()
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout)
    dt = time.perf_counter() - t0
    lines += [f"$ {' '.join(cmd)}   # rc {r.returncode}, {dt:.1f} s", r.stdout.rstrip(), r.stderr.rstrip(), ""]
    return r, dt


def docker_g6():
    """G6 on a clean clone of the committed branch; appends to m16_4_gate_result.json and environment.json."""
    head = git("rev-parse", "HEAD")
    if git("status", "--porcelain", "--", "src", "tests", "db", "Dockerfile", "docker-compose.yml", ".dockerignore",
           ".env.example", "pyproject.toml"):
        raise SystemExit("commit the code first: G6 runs on a clean clone of HEAD")
    os.makedirs(G6_ROOT, exist_ok=True)
    work = tempfile.mkdtemp(prefix="clone_", dir=G6_ROOT)
    lines = [f"m16_4 G6 {datetime.now(timezone.utc).isoformat(timespec='seconds')}; HEAD {head}; clone {work}", ""]
    s0 = mark("G6 clone")
    r, _ = sh(["git", "clone", "--quiet", "--no-hardlinks", os.path.abspath("."), work], ".", lines)
    sh(["git", "checkout", "--quiet", head], work, lines)
    ex = open(os.path.join(work, ".env.example"), encoding="utf-8").read()
    pw = secrets.token_urlsafe(18)
    env_txt = ex.replace("POSTGRES_PASSWORD=change_me", f"POSTGRES_PASSWORD={pw}")
    if env_txt == ex:
        raise SystemExit(".env.example has no POSTGRES_PASSWORD=change_me line")
    write_text(os.path.join(work, ".env"), env_txt)
    lines.append(".env written from .env.example (POSTGRES_PASSWORD=change_me replaced by a random value)\n")
    obs = {"head": head, "clone": work}
    try:
        s1 = mark("G6 compose up")
        r, dt = sh(["docker", "compose", "up", "-d", "--build"], work, lines)
        obs.update(up_returncode=r.returncode, up_build_s=round(dt, 1))
        ps, _ = sh(["docker", "compose", "ps", "-a", "--format", "json"], work, lines)
        cont = [json.loads(x) for x in ps.stdout.splitlines() if x.strip()]
        lo = next((c for c in cont if c.get("Service") == "loader"), {})
        # a container that never ran reports ExitCode 0 too: only an exited loader counts
        obs["loader_exit_code"] = lo.get("ExitCode") if lo.get("State") == "exited" else None
        obs["services"] = {c.get("Service"): c.get("State") for c in cont}
        sh(["docker", "compose", "logs", "--no-color", "loader"], work, lines)
        s2 = mark("G6 pytest in dashboard container")
        r, dt = sh(["docker", "compose", "exec", "-T", "dashboard", "python", "-X", "faulthandler", "-m", "pytest",
                    "tests/db", "-m", "pg", "-q", "-p", "no:cacheprovider"], work, lines)
        tail = (r.stdout.strip().splitlines() or [""])[-1]
        obs.update(pytest_returncode=r.returncode, pytest_summary=tail, pytest_s=round(dt, 1))
        health = None
        for _ in range(60):
            try:
                health = urllib.request.urlopen("http://127.0.0.1:8501/_stcore/health", timeout=3).read().decode()
                break
            except OSError:
                time.sleep(1)
        obs["health"] = health
        lines.append(f"GET http://127.0.0.1:8501/_stcore/health -> {health!r}\n")
        digests = {}
        for img in IMAGES:
            r, _ = sh(["docker", "image", "inspect", img, "--format", "{{json .RepoDigests}}"], work, lines)
            digests[img] = json.loads(r.stdout or "[]")
        obs["image_digests"] = digests
        sh(["docker", "compose", "logs", "--no-color", "--tail", "40", "dashboard", "db"], work, lines)
    finally:
        s3 = mark("G6 compose down -v")
        sh(["docker", "compose", "down", "-v", "--remove-orphans"], work, lines)
    ok = (obs.get("up_returncode") == 0 and obs.get("loader_exit_code") == 0 and obs.get("pytest_returncode") == 0
          and "failed" not in obs.get("pytest_summary", "") and obs.get("health") == "ok" and s0 < s1 < s2 < s3)
    gate = {"gate_id": "G6_DOCKER_CLEAN_CLONE", "status": "PASS" if ok else "FAIL",
            "observed": {**obs, "log": "m16_4_docker_build.txt", "order": [s0, s1, s2, s3]}}
    write_text(os.path.join(OUT, P + "docker_build.txt"), "\n".join(lines) + "\n")
    gp = os.path.join(OUT, P + "gate_result.json")
    g = json.load(open(gp, encoding="utf-8"))
    g["gates"] = [x for x in g["gates"] if x["gate_id"] != gate["gate_id"]] + [gate]
    g["gates"].sort(key=lambda x: x["gate_id"])
    g["overall_status"] = "PASS" if all(x["status"] == "PASS" for x in g["gates"]) and g["order_ok"] else "FAIL"
    write_text(gp, json.dumps(g, indent=2, ensure_ascii=False, default=str) + "\n")
    ep = os.path.join(OUT, P + "environment.json")
    e = json.load(open(ep, encoding="utf-8"))
    e["images"] = obs.get("image_digests")
    e["docker"] = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"], capture_output=True,
                                 text=True).stdout.strip()
    write_text(ep, json.dumps(e, indent=2) + "\n")
    log(f"G6 {gate['status']}: {obs}")
    with open(os.path.join(OUT, P + "run_log.txt"), "a", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(LOG) + "\n")
    shutil.rmtree(work, ignore_errors=True)


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m16_4/m16_4_report.md first")
    dst = "artifacts/results/m16_4"
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(OUT, dst, ignore=shutil.ignore_patterns("*.xml", "screens*"))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    print(f"mirror done to {dst}, artifacts/gates, reports/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official", "docker"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "dev":
        if not a.out:
            raise SystemExit("--stage dev needs --out outside results/m16_4")
        main("dev", a.out)
    elif a.stage == "official":
        main("official")
    elif a.stage == "docker":
        docker_g6()
    else:
        ap.error("--stage or --mirror")
