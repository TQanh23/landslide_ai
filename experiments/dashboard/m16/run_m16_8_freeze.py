"""m16_8: freeze evidence pack for chapter 6 of the thesis (artifacts/decisions/m16_8_plan.md).

Measures once, on the freeze commit, without changing the system: environment (E1), src/ line counts (E2), pytest per
tests/ folder in parquet mode and tests/db + tests/dashboard in PostgreSQL mode (E3), page time with the m16_2
screens() in both modes x AI switch off/on, 3 rounds each (E4), screenshots of round 1 (E5). Gates G1-G5 and a
descriptive page-time label (plan section 3). Order checks use a counter (mark), never time.time().
Experimental prototype; no operational claim.

Run from the repo root (LEWS_DB_URL set to a dev database, Docker `db` up):
    python experiments/dashboard/m16/run_m16_8_freeze.py evidence
    python experiments/dashboard/m16/run_m16_8_freeze.py report
    python experiments/dashboard/m16/run_m16_8_freeze.py mirror
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib import metadata

OUT = "results/m16_8"
P = "m16_8_"
PLAN = "artifacts/decisions/m16_8_plan.md"
DEV = "artifacts/decisions/m16_8_deviations.md"
MIRROR = "artifacts/results/m16_8"
LIMIT_S = 5.0
ROUNDS = 3
FOLDERS = ("iot", "fusion", "temporal", "dashboard", "db", "lsa", "pwp")
PG_FOLDERS = ("db", "dashboard")
SRC_PACKAGES = ("lsa", "temporal", "iot", "fusion", "dashboard", "db")
CLEAN_DIRS = ("src", "tests", "experiments", "config", "db", "dashboard")
PACKAGES = ("numpy", "pandas", "pyarrow", "scikit-learn", "shap", "streamlit", "folium", "streamlit-folium", "plotly",
            "sqlalchemy", "psycopg", "psycopg2-binary", "pytest", "playwright")
TIMED_PAGES = ("map", "node", "replay", "about")
LOG, SEQ = [], {"n": 0}


# ----------------------------------------------------------------------------- small helpers
def log(msg):
    SEQ["n"] += 1
    line = f"#{SEQ['n']:05d} {datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def mark(name):
    log(f"mark: {name}")
    return SEQ["n"]


def git(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    return r.stdout.strip()


def path(name):
    return os.path.join(OUT, P + name)


def write_text(p, text):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_json(name, obj):
    write_text(path(name), json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def write_rows(name, rows):
    if not rows:
        write_text(path(name), "")
        return
    with open(path(name), "w", encoding="utf-8", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def load_module(name, p):
    spec = importlib.util.spec_from_file_location(name, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@contextmanager
def db_env(url):
    """LEWS_DB_URL set to url (PostgreSQL mode) or removed (parquet mode) for the block; restored after."""
    old = os.environ.pop("LEWS_DB_URL", None)
    if url:
        os.environ["LEWS_DB_URL"] = url
    try:
        yield
    finally:
        os.environ.pop("LEWS_DB_URL", None)
        if old is not None:
            os.environ["LEWS_DB_URL"] = old


# ----------------------------------------------------------------------------- pure functions (tested)
def src_line_counts(root="src", packages=SRC_PACKAGES):
    """Non-blank lines of .py files per src/ sub-package, plus files at the src/ top level and the total."""
    rows = []
    for pkg in packages + ("(top level)",):
        base = root if pkg == "(top level)" else os.path.join(root, pkg)
        n_files = n_lines = 0
        walker = [(base, [], [f for f in os.listdir(base) if os.path.isfile(os.path.join(base, f))])] \
            if pkg == "(top level)" else os.walk(base)
        for d, _, files in walker:
            for f in files:
                if f.endswith(".py"):
                    with open(os.path.join(d, f), encoding="utf-8") as fh:
                        n_lines += sum(1 for x in fh if x.strip())
                    n_files += 1
        rows.append({"package": pkg, "py_files": n_files, "nonblank_lines": n_lines})
    rows.append({"package": "TOTAL", "py_files": sum(r["py_files"] for r in rows),
                 "nonblank_lines": sum(r["nonblank_lines"] for r in rows)})
    return rows


def pytest_row(mode, folder, cases, runs):
    """One summary row from junit_cases() output and the attempt list of run_folder()."""
    n = len(cases)
    return {"mode": mode, "folder": folder, "completed": bool(runs) and runs[-1]["completed"],
            "attempts": len(runs), "n_tests": n, "n_pass": sum(c["pass"] and not c["skipped"] for c in cases),
            "n_skipped": sum(c["skipped"] for c in cases), "n_failed": sum(not c["pass"] for c in cases),
            "failed": ";".join(f"{c['classname']}::{c['name']}" for c in cases if not c["pass"])}


def page_summary(rows):
    """Median and max of seconds_to_chart over rounds, per (mode, ai, page), timed pages only."""
    groups = {}
    for r in rows:
        if r["page"] in TIMED_PAGES:
            groups.setdefault((r["mode"], r["ai"], r["page"]), []).append(float(r["seconds_to_chart"]))
    return [{"mode": m, "ai": a, "page": p, "n_rounds": len(v), "median_s": round(statistics.median(v), 2),
             "max_s": round(max(v), 2), "limit_s": LIMIT_S} for (m, a, p), v in sorted(groups.items())]


def page_label(summary, modes=("parquet", "postgresql")):
    """Plan section 3: switch off, median of every timed page <= LIMIT_S in both modes."""
    off = [s for s in summary if int(s["ai"]) == 0]
    over = [f"{s['mode']}:{s['page']} {s['median_s']} s" for s in off if s["median_s"] > LIMIT_S]
    if over:
        return "PAGE_TIME_OVER_5S", over
    missing = [m for m in modes if {s["page"] for s in off if s["mode"] == m} != set(TIMED_PAGES)]
    if missing:
        return "PAGE_TIME_PARTIAL", missing
    return "PAGE_TIME_WITHIN_5S", []


def overall_label(gates):
    bad = [g["gate_id"] for g in gates if g["status"] != "PASS"]
    return ("FREEZE_EVIDENCE_COMPLETE" if not bad else "FREEZE_EVIDENCE_INCOMPLETE"), bad


# ----------------------------------------------------------------------------- measurements
def environment():
    pk = {}
    for p in PACKAGES:
        try:
            pk[p] = metadata.version(p)
        except metadata.PackageNotFoundError:
            pk[p] = None
    try:
        import psutil
        ram = round(psutil.virtual_memory().total / 2 ** 30, 1)
    except ImportError:
        ram = None
    try:
        docker = subprocess.run(["docker", "--version"], capture_output=True, text=True).stdout.strip() or None
    except OSError:
        docker = None
    pg = None
    if os.environ.get("LEWS_DB_URL"):
        try:
            from sqlalchemy import text
            from src.db.connection import engine
            with engine(read_only=True).connect() as c:
                pg = c.execute(text("SELECT version()")).scalar()
        except Exception as e:  # recorded, not fatal
            pg = f"error: {type(e).__name__}: {e}"
    return {"python": sys.version, "platform": platform.platform(), "processor": platform.processor(),
            "cpu_count": os.cpu_count(), "ram_gib": ram, "packages": pk, "postgresql": pg, "docker": docker,
            "git_head": git("rev-parse", "HEAD"), "git_branch": git("rev-parse", "--abbrev-ref", "HEAD")}


def run_folder(folder, out_dir, mode, attempts=3):
    runs = []
    for k in range(1, attempts + 1):
        xml = os.path.join(out_dir, f"{P}pytest_{mode}_{folder}_run{k}.xml")
        r = subprocess.run([sys.executable, "-X", "faulthandler", "-m", "pytest", f"tests/{folder}", "-q", "-rf",
                            "-p", "no:cacheprovider", f"--junitxml={xml}"], capture_output=True, text=True)
        lines = r.stdout.strip().splitlines() or [""]
        done = os.path.exists(xml)
        runs.append({"run": k, "returncode": r.returncode, "completed": done, "summary": lines[-1], "xml": xml})
        log(f"pytest {mode} tests/{folder} run {k}: rc {r.returncode}, completed {done}, {lines[-1]}")
        if done:  # a finished run decides; only a crash (no report) starts another run (m16_2)
            break
    return runs


def pytest_mode(scr, mode, folders, url):
    rows = []
    with db_env(url):
        for f in folders:
            runs = run_folder(f, OUT, mode)
            cases = scr.junit_cases(runs[-1]["xml"]) if runs[-1]["completed"] else []
            rows.append(pytest_row(mode, f, cases, runs))
    return rows


def scratch_check(script):
    r = subprocess.run([sys.executable, script], capture_output=True, text=True)
    tail = (r.stdout.strip().splitlines() or [""])[-2:]
    log(f"{script}: rc {r.returncode}; {tail}")
    return {"script": script, "returncode": r.returncode, "tail": tail}


def page_rounds(scr, mode, url):
    rows, shots = [], {}
    with db_env(url):
        for ai in (0, 1):
            for rnd in range(1, ROUNDS + 1):
                keep = rnd == 1
                d = os.path.join(OUT, "screens", f"{mode}_ai{ai}") if keep else tempfile.mkdtemp(prefix="m16_8_")
                os.makedirs(d, exist_ok=True)
                try:
                    r, external, _ = scr.screens(d, shadow=bool(ai))
                finally:
                    for line in scr.LOG:
                        log(f"[{mode} ai{ai} round {rnd}] {line.split(' ', 1)[1]}")
                    scr.LOG.clear()
                    if keep:
                        # screens() writes into <d>/screens; flatten one level
                        sub = os.path.join(d, "screens")
                        for f in os.listdir(sub):
                            shutil.move(os.path.join(sub, f), os.path.join(d, f))
                        os.rmdir(sub)
                        shots[f"{mode}_ai{ai}"] = sorted(os.listdir(d))
                    else:
                        shutil.rmtree(d, ignore_errors=True)
                rows += [{"mode": mode, "ai": ai, "round": rnd, **x, "n_external_requests": len(external)} for x in r]
    return rows, shots


def load_db():
    out = []
    for mod in ("src.db.migrate", "src.db.load"):
        r = subprocess.run([sys.executable, "-m", mod], capture_output=True, text=True)
        tail = (r.stdout.strip().splitlines() or [""])[-3:]
        log(f"python -m {mod}: rc {r.returncode}; {tail}")
        out.append({"module": mod, "returncode": r.returncode, "tail": tail})
    return out


# ----------------------------------------------------------------------------- stages
def stage_evidence():
    os.makedirs(OUT, exist_ok=True)
    sys.path.insert(0, os.path.abspath("."))
    scr = load_module("m16_2_screens_m16_8", "experiments/dashboard/m16/run_m16_2_screens.py")
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "none"
    dirty = git("status", "--porcelain", "--", *CLEAN_DIRS)
    url = os.environ.get("LEWS_DB_URL")
    log(f"m16_8 evidence start; plan {plan_commit}; deviations {dev_commit}; HEAD {git('rev-parse', '--short', 'HEAD')}; "
        f"uncommitted in {CLEAN_DIRS}: {'yes' if dirty else 'none'}; LEWS_DB_URL {'set' if url else 'not set'}")
    gates = [{"gate_id": "G1_CLEAN_TREE", "status": "PASS" if not dirty else "FAIL",
              "observed": {"dirs": list(CLEAN_DIRS), "porcelain": dirty.splitlines()[:40]}}]
    write_json("environment.json", environment())
    write_rows("src_lines.csv", src_line_counts())
    tests_files = [{"folder": f, "test_files": sum(1 for x in os.listdir(f"tests/{f}") if x.startswith("test_"))}
                   for f in FOLDERS]
    write_rows("test_files.csv", tests_files)

    s1 = mark("E3 pytest parquet start")
    py = pytest_mode(scr, "parquet", FOLDERS, None)
    pq = [r for r in py if r["mode"] == "parquet"]
    gates.append({"gate_id": "G2_PYTEST_PARQUET",
                  "status": "PASS" if len(pq) == len(FOLDERS) and all(r["completed"] and r["n_failed"] == 0 for r in pq)
                  else "FAIL", "observed": {"rows": pq}})
    checks = [scratch_check("scratch/test_src_imports.py"), scratch_check("scratch/verify_frozen_integrity.py")]
    gates.append({"gate_id": "G4_SMOKE_INTEGRITY", "status": "PASS" if all(c["returncode"] == 0 for c in checks)
                  else "FAIL", "observed": {"checks": checks}})

    s2 = mark("E4 page time parquet start")
    pages, shots = page_rounds(scr, "parquet", None)
    db_load = None
    if url:
        s3 = mark("database load (migrate, load) start")
        db_load = load_db()
        if all(x["returncode"] == 0 for x in db_load):
            mark("E4 page time postgresql start")
            p2, sh2 = page_rounds(scr, "postgresql", url)
            pages += p2
            shots |= sh2
        else:
            log("database load failed: PostgreSQL page time not measured")
        mark("E3 pytest postgresql start")
        py += pytest_mode(scr, "postgresql", PG_FOLDERS, url)
    pg = [r for r in py if r["mode"] == "postgresql"]
    db_row = next((r for r in pg if r["folder"] == "db"), None)
    gates.append({"gate_id": "G3_PYTEST_POSTGRESQL",
                  "status": "PASS" if url and len(pg) == len(PG_FOLDERS)
                  and all(r["completed"] and r["n_failed"] == 0 for r in pg) and db_row and db_row["n_skipped"] == 0
                  else "FAIL", "observed": {"lews_db_url_set": bool(url), "rows": pg, "db_load": db_load}})
    write_rows("pytest_summary.csv", py)
    write_rows("page_timing.csv", pages)
    summ = page_summary(pages)
    write_rows("page_summary.csv", summ)

    scr_expect = 2 * len(scr.TIMED + scr.EXTRA)
    want = [f"{m}_ai{a}" for m in (("parquet", "postgresql") if url else ("parquet",)) for a in (0, 1)]
    gates.append({"gate_id": "G5_SCREENSHOTS",
                  "status": "PASS" if all(len(shots.get(k, [])) == scr_expect for k in want) else "FAIL",
                  "observed": {"expected_per_combination": scr_expect, "files": {k: len(v) for k, v in shots.items()}}})
    gates.sort(key=lambda g: g["gate_id"])
    label, bad = overall_label(gates)
    plabel, pdetail = page_label(summ)
    for g in gates:
        log(f"{g['gate_id']} {g['status']}")
    log(f"overall {label} {bad}; page time {plabel} {pdetail}")
    write_json("gate_result.json", {"task": "m16_8", "stage": "evidence", "overall_status": "PASS" if not bad else "FAIL",
                                    "plan_commit": plan_commit, "deviations_commit": dev_commit,
                                    "order": {"pytest_parquet": s1, "page_time_parquet": s2}, "gates": gates})
    write_json("verdict.json", {"overall": label, "failed_gates": bad, "page_time": plabel, "page_time_detail": pdetail,
                                "page_time_rule": "switch off, median of 3 rounds per timed page <= 5.0 s, both modes",
                                "m16_4_history": "m16_4 G4_PAGE_TIME_POSTGRESQL FAIL (Nut 5.35 s, Phat lai 5.32 s; "
                                                 "parquet same run 6.50 s); m16_4 A1 UNDETERMINED. Labels unchanged."})
    write_text(path("run_log.txt"), "\n".join(LOG) + "\n")


def stage_report():
    """report.md (Vietnamese, <= 1 page) from the result files only."""
    env = json.load(open(path("environment.json"), encoding="utf-8"))
    v = json.load(open(path("verdict.json"), encoding="utf-8"))
    py = list(csv.DictReader(open(path("pytest_summary.csv"), encoding="utf-8")))
    pg = list(csv.DictReader(open(path("page_summary.csv"), encoding="utf-8")))
    lines_ = list(csv.DictReader(open(path("src_lines.csv"), encoding="utf-8")))
    vn = {"map": "Bản đồ", "node": "Nút", "replay": "Phát lại", "about": "Về hệ thống"}
    f = lambda x: str(x).replace(".", ",")  # noqa: E731
    out = [f"# m16_8: gói bằng chứng lúc code freeze", "",
           f"**{v['overall']}** (gate trượt: {', '.join(v['failed_gates']) or 'không'}). "
           f"Thời gian trang: **{v['page_time']}** {'; '.join(v['page_time_detail'])}.", "",
           f"Commit `{env['git_head'][:7]}`, Python {env['python'].split()[0]}, {env['platform']}, "
           f"{env['cpu_count']} lõi, RAM {env['ram_gib'] if env['ram_gib'] is not None else 'không đo'} GiB, "
           f"PostgreSQL {str(env['postgresql']).split(',')[0] if env['postgresql'] else 'không đo'}.", "",
           "| Chế độ | Thư mục | Test | Đạt | Bỏ qua | Lỗi |", "|---|---|---|---|---|---|"]
    for r in py:
        out.append(f"| {r['mode']} | tests/{r['folder']} | {r['n_tests']} | {r['n_pass']} | {r['n_skipped']} | "
                   f"{r['n_failed']} |")
    tot = [r for r in py if r["mode"] == "parquet"]
    out += ["", f"Tổng chế độ parquet: {sum(int(r['n_tests']) for r in tot)} test, "
                f"{sum(int(r['n_pass']) for r in tot)} đạt, {sum(int(r['n_skipped']) for r in tot)} bỏ qua, "
                f"{sum(int(r['n_failed']) for r in tot)} lỗi.", "",
            "| Chế độ | Công tắc AI | Trang | Trung vị (s) | Lớn nhất (s) |", "|---|---|---|---|---|"]
    for r in pg:
        out.append(f"| {r['mode']} | {'bật' if r['ai'] == '1' else 'tắt'} | {vn.get(r['page'], r['page'])} | "
                   f"{f(r['median_s'])} | {f(r['max_s'])} |")
    total = next(r for r in lines_ if r["package"] == "TOTAL")
    out += ["", f"`src/`: {total['py_files']} file .py, {total['nonblank_lines']} dòng không trống.", "",
            "Lịch sử giữ nguyên: m16_4 G4 (thời gian trang, PostgreSQL) FAIL, m16_4 A1 UNDETERMINED. Số ở đây đo một "
            "lần trên commit freeze, 3 vòng mỗi tổ hợp, không chạy lại sau khi thấy số. Prototype thử nghiệm, không "
            "tuyên bố vận hành.", ""]
    write_text(path("report.md"), "\n".join(out))
    print(path("report.md"))


def stage_mirror():
    if not os.path.exists(path("report.md")):
        raise SystemExit("run report first")
    if os.path.isdir(MIRROR):
        shutil.rmtree(MIRROR)
    shutil.copytree(OUT, MIRROR, ignore=shutil.ignore_patterns("*.xml", "postgresql_ai*"))
    man = {}
    for d, _, files in os.walk(MIRROR):
        for fn in files:
            p = os.path.join(d, fn)
            man[os.path.relpath(p, MIRROR).replace(os.sep, "/")] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    write_text(os.path.join(MIRROR, P + "mirror_manifest.json"), json.dumps(man, indent=2, sort_keys=True) + "\n")
    os.makedirs("artifacts/gates", exist_ok=True)
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    os.makedirs("reports", exist_ok=True)
    shutil.copyfile(path("report.md"), os.path.join("reports", P + "report.md"))
    print(f"mirror done: {MIRROR} ({len(man)} files), artifacts/gates, reports/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["evidence", "report", "mirror"])
    a = ap.parse_args()
    {"evidence": stage_evidence, "report": stage_report, "mirror": stage_mirror}[a.stage]()
