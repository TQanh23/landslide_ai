"""m12_1: verify the QC/health port (src/iot/quality, src/iot/health) against M11.

Gates (plan artifacts/decisions/m12_1_plan.md, R9):
  G1 golden equivalence at 10 min, 0 mismatches
  G2 pytest, all tests pass
  G3 scratch/test_src_imports.py passes
  G4 SHA256 of every file in results/m11*/ unchanged vs the committed baseline

Run from the repo root. Writes results/m12_1/ and mirrors the gate result and report to
artifacts/gates/ and reports/. Read-only on results/m11*/.
"""
import csv
import glob
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from importlib import metadata

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("tests/iot"))

from golden_compare import run_golden_comparison  # noqa: E402

OUT_DIR = "results/m12_1"
PREFIX = "m12_1_"
PLAN = "artifacts/decisions/m12_1_plan.md"
DEVIATIONS = "artifacts/decisions/m12_1_deviations.md"
G4_BASELINE = "artifacts/hashes/m12_1_g4_baseline_m11.sha256"
PORT_FILES = [
    "src/iot/quality/thresholds.py",
    "src/iot/quality/qc_checks.py",
    "src/iot/quality/nan_aware.py",
    "src/iot/health/node_health.py",
]
SOURCE_SCRIPT = "experiments/iot/m11/run_m11_4_correction.py"
SEED = 2026


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()


def gate_g1():
    r = run_golden_comparison()
    return r, {
        "gate_id": "G1_GOLDEN_EQUIVALENCE_10MIN",
        "status": r["status"],
        "observed": f"{r['n_mismatch_rows']} mismatching rows; value array_equal(equal_nan=True)={r['value_array_equal_nan']}",
        "expected": "0 mismatches over 25200 QC rows and 25200 health rows; no tolerance",
        "evidence": "tests/fixtures/m11_golden/ (M11.4 outputs)",
    }


def gate_g2():
    log = f"{OUT_DIR}/{PREFIX}pytest_log.txt"
    junit = f"{OUT_DIR}/{PREFIX}pytest_junit.xml"
    p = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider",
                        f"--junitxml={junit}"], capture_output=True, text=True)
    write_text(log, p.stdout + p.stderr)
    summary = (p.stdout.strip().splitlines() or [""])[-1]
    return {
        "gate_id": "G2_PYTEST",
        "status": "PASS" if p.returncode == 0 else "FAIL",
        "observed": summary,
        "expected": "all tests pass (exit code 0)",
        "evidence": os.path.basename(log),
    }


def gate_g3():
    p = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    ok = p.returncode == 0 and "ALL SRC MODULE IMPORT & FUNCTIONAL TESTS PASSED!" in p.stdout
    return {
        "gate_id": "G3_SRC_SMOKE_TEST",
        "status": "PASS" if ok else "FAIL",
        "observed": f"exit code {p.returncode}",
        "expected": "exit code 0 and final PASS line",
        "evidence": "scratch/test_src_imports.py",
    }


def gate_g4():
    baseline = {}
    with open(G4_BASELINE, encoding="utf-8") as f:
        for line in f:
            digest, path = line.strip().split(" ", 1)
            baseline[path.lstrip("*")] = digest
    current = {}
    for d in sorted(glob.glob("results/m11*")):
        for root, _, files in os.walk(d):
            for name in files:
                p = os.path.join(root, name).replace("\\", "/")
                current[p] = sha256(p)
    changed = sorted(p for p in baseline if p in current and current[p] != baseline[p])
    removed = sorted(set(baseline) - set(current))
    added = sorted(set(current) - set(baseline))
    ok = not (changed or removed or added)
    return {
        "gate_id": "G4_M11_RESULTS_UNCHANGED",
        "status": "PASS" if ok else "FAIL",
        "observed": f"{len(current)} files; changed {len(changed)}, removed {len(removed)}, added {len(added)}",
        "expected": f"{len(baseline)} files identical to {G4_BASELINE}",
        "evidence": os.path.basename(G4_BASELINE),
        "details": {"changed": changed, "removed": removed, "added": added},
    }


def environment():
    def v(pkg):
        try:
            return metadata.version(pkg)
        except metadata.PackageNotFoundError:
            return "not installed"
    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "numpy_version": v("numpy"),
        "pandas_version": v("pandas"),
        "pyarrow_version": v("pyarrow"),
        "pytest_version": v("pytest"),
        "random_seed": SEED,
        "git_head": git("rev-parse", "--short", "HEAD"),
        "plan_commit": git("log", "-1", "--format=%h", "--", PLAN),
        "deviations_commit": git("log", "-1", "--format=%h", "--", DEVIATIONS),
        "script_sha256": sha256(__file__),
        "source_script": SOURCE_SCRIPT,
        "source_script_sha256": sha256(SOURCE_SCRIPT),
        "port_files_sha256": {p: sha256(p) for p in PORT_FILES},
        "fixtures_manifest_sha256": sha256("tests/fixtures/m11_golden/fixtures_manifest.json"),
        "env_tmp": os.environ.get("TMP"),
        "execution_timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def deviation_titles():
    titles = []
    with open(DEVIATIONS, encoding="utf-8") as f:
        for line in f:
            if line.startswith("- **D"):
                titles.append(line[4:line.index("**", 4)])
    return titles


def report(gates, overall, g1, env):
    rows = "\n".join(f"| {g['gate_id']} | {g['status']} | {g['observed']} |" for g in gates)
    devs = "\n".join(f"- {t}" for t in deviation_titles())
    g1_detail = "0 sai khác." if g1["status"] == "PASS" else "\n".join(
        f"- {m['column']} / {m.get('scenario_id', '-')}: {m['n_rows']} hàng; 5 hàng đầu: {m.get('first_5')}"
        for m in g1["mismatches"])
    return f"""# m12_1 report: port QC/health M11.6 vào src/iot/

Ngày chạy (UTC): {env['execution_timestamp_utc']}. Plan `{env['plan_commit']}`, deviations `{env['deviations_commit']}`. Prototype thử nghiệm, chưa kiểm chứng thực địa; không phải hệ thống cảnh báo vận hành. Dữ liệu: `SIMULATED_SENSOR`. Ngưỡng là `PLACEHOLDER_UNCALIBRATED`.

## Kết quả: **{overall}**

| Gate | Trạng thái | Quan sát |
|---|---|---|
{rows}

G1 chi tiết: {g1_detail} Đầu vào: 5 kịch bản S0–S4 × 1008 mẫu × 5 sensor = 25200 hàng QC và 25200 hàng health; so sánh chính xác `quality_flag`, `quality_reason`, `health_state`, khóa (scenario, sensor, timestamp); `value` so với `raw_value` bằng `np.array_equal(equal_nan=True)`. Không vòng sửa R8 nào được dùng.

## Nguồn port

- `{SOURCE_SCRIPT}` (SHA256 `{env['source_script_sha256'][:16]}…`): QC dòng 251–287, health dòng 354–382, ngưỡng dòng 218–237. Logic giống hệt trong `run_m11_5_audit.py`, `run_m11_5_1_audit.py`, `run_m11_5_2_audit.py`; M11.6 chỉ đóng băng contract.
- Contract: `results/m11_6/m11_6_qc_contract.json`, `m11_6_sensor_health_contract.json`, `m11_6_sensor_interface_schema.json`. Không có mâu thuẫn code–contract (plan §1.2).
- Code port: `src/iot/quality/thresholds.py` (dict duy nhất `PLACEHOLDER_UNCALIBRATED`), `src/iot/quality/qc_checks.py` (`apply_qc`, `check_stuck_sensor`, `resolve_quality_state`), `src/iot/quality/nan_aware.py`, `src/iot/health/node_health.py` (`evaluate_node_health`). Đường import của smoke test giữ nguyên; smoke test chỉ import hai hàm này nên không cần sửa.

## Quy tắc tính theo số mẫu đã quy đổi (R3)

| Quy tắc M11 | Bản port (thời lượng) | Ở 10 phút |
|---|---|---|
| STUCK: `rolling(6, min_periods=6).var() == 0` | cửa sổ `(t − 60 min, t]`, ≥ `ceil(60 min / sampling_period)` mẫu không NaN, var == 0 | giống hệt (D1) |
| ROC: `abs(diff()) > max_roc` mỗi hàng | `abs(Δv) > max_roc × Δt / 10 min`, Δt thực | hệ số = 1.0, giống hệt (D2) |
| Health: 3 MISSING/OUTLIER liên tiếp → FAILED; STUCK +3 | chuỗi lỗi phủ ≥ 30 min → FAILED; STUCK → FAILED đến hết chuỗi | giống hệt (D3) |

QC/health M11 không có cửa sổ 3 giờ hay quy tắc khoảng trống MISSING (D4); không thêm quy tắc mới.

## Deviations

{devs}

Chi tiết: `{DEVIATIONS}`.

## Quan sát còn mở (không xử lý trong task này)

- O1: contract M11.4 mô tả ROC so với "previous valid timestamp", code M11 so với hàng liền trước; port theo code; golden không phân biệt được hai cách.
- O2: schema M11.6 ghi pressure là kPa, ngưỡng 800–1100 ở thang hPa.
- O3: `config/sensor_schema.yaml` có ngưỡng/tên sensor khác contract M11.6; cần thống nhất ở bước schema v2.
- Ngưỡng là giá trị của bộ mô phỏng, chưa hiệu chỉnh từ số đo lab.

## Môi trường

Python {env['python_version']}, numpy {env['numpy_version']}, pandas {env['pandas_version']}, pyarrow {env['pyarrow_version']}, pytest {env['pytest_version']}, seed {SEED}.
"""


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    g1_result, g1 = gate_g1()
    gates = [g1, gate_g2(), gate_g3(), gate_g4()]
    overall = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    env = environment()

    gate_doc = {"task": "m12_1", "overall_status": overall, "plan_commit": env["plan_commit"],
                "deviations_commit": env["deviations_commit"], "gates": gates,
                "g1_mismatches": g1_result["mismatches"]}
    paths = {
        "gate": f"{OUT_DIR}/{PREFIX}gate_result.json",
        "env": f"{OUT_DIR}/{PREFIX}environment.json",
        "report": f"{OUT_DIR}/{PREFIX}report.md",
        "manifest": f"{OUT_DIR}/{PREFIX}artifact_manifest.csv",
    }
    write_text(paths["gate"], json.dumps(gate_doc, indent=2, default=str) + "\n")
    write_text(paths["env"], json.dumps(env, indent=2) + "\n")
    write_text(paths["report"], report(gates, overall, g1_result, env))

    tracked = sorted(glob.glob(f"{OUT_DIR}/{PREFIX}*"))
    tracked = [p.replace("\\", "/") for p in tracked if not p.endswith("artifact_manifest.csv")]
    tracked += PORT_FILES + [os.path.relpath(__file__).replace("\\", "/")]
    tracked += sorted(p.replace("\\", "/") for p in glob.glob("tests/fixtures/m11_golden/*"))
    with open(paths["manifest"], "w", encoding="utf-8", newline="\n") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["artifact", "sha256"])
        for p in tracked:
            w.writerow([p, sha256(p)])

    os.makedirs("artifacts/gates", exist_ok=True)
    os.makedirs("reports", exist_ok=True)
    shutil.copyfile(paths["gate"], f"artifacts/gates/{PREFIX}gate_result.json")
    shutil.copyfile(paths["report"], f"reports/{PREFIX}report.md")

    for g in gates:
        print(f"{g['gate_id']}: {g['status']} ({g['observed']})")
    print(f"OVERALL: {overall}")
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
