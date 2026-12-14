"""m16_2: gates of the test dashboard (artifacts/decisions/m16_2_plan.md section 3).

G4/G5: start `streamlit run src/dashboard/app.py` on a local port, open every page with Playwright (chromium,
1440 x 900, device_scale_factor 2), time each page until its chart is visible (threshold 5 s), save screenshots, stop
the server. Requests that leave localhost are recorded (the dashboard must not need the network).
G1-G3, G6: one `python -X faulthandler -m pytest tests/` run with a JUnit report; G1-G3 are the tests of
tests/dashboard/test_app.py (classes TestG1/TestG2/TestG3). A run that crashes (no JUnit report) is not a PASS; it is
recorded and pytest is started again, at most 3 runs (m16_1 D12). A finished run with a failed test is a FAIL.
Order checks use a counter (mark), never time.time(). Experimental prototype; no operational claim.

Run from the repo root:
    python experiments/dashboard/m16/run_m16_2_screens.py --stage view --out <scratch dir>   # screenshots only
    python experiments/dashboard/m16/run_m16_2_screens.py --stage official                   # G1-G6, results/m16_2/
    python experiments/dashboard/m16/run_m16_2_screens.py --mirror                           # after the report
"""
import argparse
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from importlib import metadata

OUT = "results/m16_2"
P = "m16_2_"
PLAN = "artifacts/decisions/m16_2_plan.md"
DEV = "artifacts/decisions/m16_2_deviations.md"
LIMIT_S = 5.0
VIEW = {"width": 1440, "height": 900}
SEL_PLOTLY, SEL_GRAPH = ".js-plotly-plot .main-svg", "[data-testid='stGraphVizChart'] svg"
SEL_FOLIUM = "iframe[title='streamlit_folium.st_folium']"
TIMED = [("map", "", "folium"), ("node", "nut", SEL_PLOTLY), ("replay", "phat-lai", SEL_PLOTLY),
         ("about", "he-thong", SEL_GRAPH)]
WARMUP = ("cold_start", "he-thong", SEL_GRAPH)  # first open of the app: Streamlit boot, imports; not gated (D-list)
EXTRA = [("replay_step6_low", "phat-lai?step=5", SEL_PLOTLY), ("map_mcc_s1", "?scenario=MCC_S1", "folium"),
         ("node_mcc_s1", "nut?scenario=MCC_S1", SEL_PLOTLY), ("node_pukrongta", "nut?scenario=PUKRONGTA", SEL_PLOTLY),
         ("map_placeholder", "?qc=PLACEHOLDER_UNCALIBRATED", "folium")]
PACKAGES = ("streamlit", "folium", "streamlit-folium", "plotly", "playwright", "pandas", "pyarrow", "numpy", "pytest")
LOG, SEQ = [], []


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def mark(name):
    SEQ.append(name)
    log(f"MARK {len(SEQ) - 1} {name}")
    return len(SEQ) - 1


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(port):
    cmd = [sys.executable, "-m", "streamlit", "run", "src/dashboard/app.py", "--server.port", str(port),
           "--server.address", "localhost", "--server.headless", "true", "--browser.gatherUsageStats", "false",
           "--server.enableStaticServing", "true"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(120):
        try:
            if urllib.request.urlopen(f"http://localhost:{port}/_stcore/health", timeout=2).read() == b"ok":
                return proc
        except OSError:
            time.sleep(0.5)
    proc.kill()
    raise SystemExit("streamlit did not start")


def wait_ready(page, sel):
    if sel == "folium":
        page.wait_for_selector(SEL_FOLIUM, state="visible", timeout=60000)
        page.frame_locator(SEL_FOLIUM).locator(".leaflet-container img.leaflet-image-layer").first.wait_for(
            state="visible", timeout=60000)
    else:
        page.wait_for_selector(sel, state="visible", timeout=60000)
    page.wait_for_selector("[data-testid='stStatusWidget']", state="detached", timeout=60000)


def screens(out_dir, timed=True, shadow=False):
    """shadow (m16_5 D5, D11): the node page opens with the shadow switch on; default = m16_2. m16_7 renamed the
    query parameter from ?hgb=1 (H5, m16_5) to ?ai=1 (R7); the m16_5 timings were taken with ?hgb=1."""
    from playwright.sync_api import sync_playwright
    pages = [(n, u + "?ai=1" if shadow and n == "node" else u, s) for n, u, s in TIMED]
    shots = os.path.join(out_dir, "screens")
    os.makedirs(shots, exist_ok=True)
    port = free_port()
    seq_start = mark(f"server start (port {port})")
    proc = start_server(port)
    rows, external = [], []
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch()
            # one browser context, as one viewer opening the pages in turn (browser cache kept; every goto is a new
            # Streamlit session, so ?scenario= applies); the first page also pays the cold server data cache
            ctx = br.new_context(viewport=VIEW, device_scale_factor=2)
            page = ctx.new_page()
            t0 = time.perf_counter()
            page.goto(f"http://localhost:{port}/{WARMUP[1]}")
            wait_ready(page, WARMUP[2])
            dt = time.perf_counter() - t0
            rows.append({"order": 0, "page": WARMUP[0], "url": f"/{WARMUP[1]}", "seconds_to_chart": round(dt, 2),
                         "timed_gate": False, "cold_cache": True, "limit_s": LIMIT_S, "pass": dt <= LIMIT_S})
            log(f"page {WARMUP[0]} (first open of the app, not gated): {dt:.2f} s")
            page.close()
            seq_warm = mark("cold start done")
            for i, (name, url, sel) in enumerate(pages + EXTRA):
                page = ctx.new_page()
                page.on("request", lambda r, n=name: external.append({"page": n, "url": r.url})
                        if r.url.split(":")[0] in ("http", "https", "ws", "wss")
                        and not r.url.split("//")[1].startswith(("localhost", "127.0.0.1")) else None)
                t0 = time.perf_counter()
                page.goto(f"http://localhost:{port}/{url}")
                wait_ready(page, sel)
                dt = time.perf_counter() - t0
                page.wait_for_timeout(1500)  # let late layout settle before the picture (not timed)
                page.screenshot(path=os.path.join(shots, f"{P}{i + 1:02d}_{name}.png"))
                # Streamlit scrolls inside its main block, so full_page shows only the frame: a second picture with
                # the viewport stretched to the content height (not timed)
                h = page.evaluate("() => Math.max(...[...document.querySelectorAll('[data-testid=stMain], "
                                  "[data-testid=stMainBlockContainer]')].map(e => e.scrollHeight), 900)")
                page.set_viewport_size({"width": VIEW["width"], "height": min(int(h) + 80, 6000)})
                page.wait_for_timeout(1500)
                page.screenshot(path=os.path.join(shots, f"{P}{i + 1:02d}_{name}_full.png"))
                rows.append({"order": i + 1, "page": name, "url": f"/{url}", "seconds_to_chart": round(dt, 2),
                             "timed_gate": i < len(TIMED), "cold_cache": False, "limit_s": LIMIT_S,
                             "pass": dt <= LIMIT_S})
                log(f"page {name}: {dt:.2f} s")
                page.close()
            ctx.close()
            br.close()
    finally:
        proc.terminate()
        proc.wait(timeout=30)
    seq_stop = mark("server stopped")
    return rows, external, {"server_start": seq_start, "cold_start_done": seq_warm, "server_stop": seq_stop}


def run_pytest(out_dir, attempts=3):
    runs = []
    for k in range(1, attempts + 1):
        xml = os.path.join(out_dir, f"{P}pytest_run{k}.xml")
        r = subprocess.run([sys.executable, "-X", "faulthandler", "-m", "pytest", "tests/", "-q", "-rf", "-p",
                            "no:cacheprovider", f"--junitxml={xml}"], capture_output=True, text=True)
        lines = r.stdout.strip().splitlines() or [""]
        done = os.path.exists(xml)
        runs.append({"run": k, "returncode": r.returncode, "completed": done, "summary": lines[-1],
                     "failed": [x for x in lines if x.startswith("FAILED")],
                     "stderr_tail": r.stderr.strip().splitlines()[-25:] if r.returncode else []})
        log(f"pytest run {k}: rc {r.returncode}, completed {done}, {lines[-1]}")
        if done:  # a finished run decides; only a crash (no report) starts another run
            return runs, xml
    return runs, None


def junit_cases(xml):
    cases = []
    for tc in ET.parse(xml).getroot().iter("testcase"):
        bad = tc.find("failure") is not None or tc.find("error") is not None
        cases.append({"classname": tc.get("classname"), "name": tc.get("name"), "pass": not bad,
                      "skipped": tc.find("skipped") is not None})
    return cases


def main(stage, out=None):
    global OUT
    if out:
        OUT = out
    os.makedirs(OUT, exist_ok=True)
    plan_commit = git("log", "-1", "--format=%h", "--", PLAN)
    dev_commit = git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    dirty = git("status", "--porcelain", "--", "src", "tests", "experiments/dashboard", "dashboard")
    log(f"m16_2 start; stage {stage}; plan {plan_commit}; deviations {dev_commit}; uncommitted: {'yes' if dirty else 'none'}")
    sys.path.insert(0, os.path.abspath("."))
    from src.dashboard import data
    sha = data.verify(str(data.pack_dir()))
    log(f"m16_1 pack SHA256: {len(sha)} files match m16_1_mirror_manifest.json ({data.pack_dir()})")
    rows, external, seq = screens(OUT)
    import csv
    with open(os.path.join(OUT, P + "page_timing.csv"), "w", encoding="utf-8", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    if stage == "view":
        log(f"view done; external requests {len(external)}: {sorted({e['url'].split('/')[2] for e in external})}")
        write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
        return
    gates = []
    shots = sorted(os.listdir(os.path.join(OUT, "screens")))
    gates.append({"gate_id": "G4_SCREENSHOTS", "status": "PASS" if len(shots) == 2 * len(TIMED + EXTRA) else "FAIL",
                  "observed": {"files": shots, "viewport": VIEW, "device_scale_factor": 2, "browser": "chromium",
                               "order": seq, "requests_leaving_localhost": external}})
    timed = [r for r in rows if r["timed_gate"]]
    gates.append({"gate_id": "G5_PAGE_TIME", "status": "PASS" if timed and all(r["pass"] for r in timed) else "FAIL",
                  "observed": {"limit_s": LIMIT_S, "pages": timed, "extra_pages": [r for r in rows if not r["timed_gate"]],
                               "cold_start": [r for r in rows if r["page"] == WARMUP[0]],
                               "rule": "seconds from goto until the page's chart is visible and the app is idle, after "
                                       "one untimed first open of the app (about page: Streamlit boot and imports, no "
                                       "data slice of the timed pages); every timed page still reads its own data "
                                       "slice cold"}})
    seq_t = mark("pytest start")
    runs, xml = run_pytest(OUT)
    cases = junit_cases(xml) if xml else []
    for gid, cls in (("G1_APPTEST_ALL_PAGES", "TestG1"), ("G2_BANNER_PROVENANCE_WORDS", "TestG2"),
                     ("G3_REPLAY_NUMBERS", "TestG3")):
        cs = [c for c in cases if c["classname"].endswith(cls)]
        gates.append({"gate_id": gid, "status": "PASS" if cs and all(c["pass"] and not c["skipped"] for c in cs) else "FAIL",
                      "observed": {"n_tests": len(cs), "n_pass": sum(c["pass"] for c in cs),
                                   "failed": [c["name"] for c in cs if not c["pass"]], "source": "tests/dashboard/test_app.py"}})
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    ok6 = bool(xml) and all(c["pass"] for c in cases) and sm.returncode == 0
    gates.append({"gate_id": "G6_PYTEST_SMOKE", "status": "PASS" if ok6 else "FAIL",
                  "observed": {"pytest_runs": runs, "n_tests": len(cases), "n_pass": sum(c["pass"] for c in cases),
                               "smoke_returncode": sm.returncode, "smoke_tail": sm.stdout.strip().splitlines()[-2:],
                               "order": {"screens_done": seq["server_stop"], "pytest_start": seq_t}}})
    for g in gates:
        log(f"{g['gate_id']} {g['status']}")
    gates.sort(key=lambda g: g["gate_id"])
    status = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"), json.dumps(
        {"task": "m16_2", "stage": stage, "overall_status": status, "plan_commit": plan_commit,
         "deviations_commit": dev_commit, "m16_1_pack": {"dir": str(data.pack_dir()), "sha256_checked": len(sha)},
         "gates": gates}, indent=2, ensure_ascii=False) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p: metadata.version(p) for p in PACKAGES}, "git_head": git("rev-parse", "HEAD"),
           "chromium": "playwright bundled (ms-playwright)", "pins": "pyproject.toml extra 'dashboard', requirements.txt"}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    log(f"m16_2 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit("write results/m16_2/m16_2_report.md first")
    dst = "artifacts/results/m16_2"
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(OUT, dst, ignore=shutil.ignore_patterns("*.xml"))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    os.makedirs("reports/screens", exist_ok=True)
    shutil.copyfile(rpath, os.path.join("reports", P + "report.md"))
    for f in os.listdir(os.path.join(OUT, "screens")):
        shutil.copyfile(os.path.join(OUT, "screens", f), os.path.join("reports/screens", f))
    print(f"mirror done to {dst}, artifacts/gates, reports/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["view", "official"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage == "view":
        if not a.out:
            raise SystemExit("--stage view needs --out outside results/m16_2")
        main("view", a.out)
    elif a.stage == "official":
        main("official")
    else:
        ap.error("--stage or --mirror")
