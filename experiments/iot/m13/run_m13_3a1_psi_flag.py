"""m13_3a1 (plan amendment artifacts/decisions/m13_3_plan_amendment_A1.md): psi_sign_flag per cell, a report-only
diagnosis of the 259 cells with psi >= 0 while theta < theta_s - 0.01 (m13_3 G4, D18), new datasheet limits.

    python experiments/iot/m13/run_m13_3a1_psi_flag.py           # diagnosis, flags, dictionary, datasheet, gates
    python experiments/iot/m13/run_m13_3a1_psi_flag.py --mirror

m13_3 is not re-run and its G4 rule is not changed; m13_3 G4 and G5 stay FAIL. Every series is SIMULATED_SENSOR.
Experimental prototype; no operational claim.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m13"))
import m13_3_dataset as DS  # noqa: E402

OUT, P = "results/m13_3a1", "m13_3a1_"
A1 = "artifacts/decisions/m13_3_plan_amendment_A1.md"
PLAN = "artifacts/decisions/m13_3_plan.md"
DEVS = "artifacts/decisions/m13_3a1_deviations.md"
BASE = "d2441d0"
M133_ART = "artifacts/results/m13_3"
M133_GATE = "artifacts/gates/m13_3_gate_result.json"
EDITABLE = {"m13_3_dataset_datasheet.md", "m13_3_channels.csv"}  # A1-G4: the only m13_3 files A1 may change
N_CELLS, N_COLS = 259, 26  # D18
TEST_DIRS = ("tests/iot", "tests/fusion", "tests/temporal", "tests/dashboard", "tests/db", "tests/lsa", "tests/pwp")
SECTION = "## Bổ sung A1"
SENTENCE2 = "G4 và G5 của m13_3 vẫn là FAIL; A1 gắn cờ, không sửa kết quả."
LOG = []


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


def blob_sha(rev, path):
    b = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True).stdout
    return hashlib.sha256(b).hexdigest()


def jdump(x, **kw):
    return json.dumps(x, ensure_ascii=False, default=lambda v: v.item() if hasattr(v, "item") else str(v), **kw)


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


# ----------------------------------------------------------------------------- A1.1 diagnosis
def reversals(th, plateau=False):
    """Hours r with theta[r] > theta[r-1] and theta[r+1] < theta[r] (A1-D1, strict). plateau=True (report only): runs
    of equal theta count as one step and r is the last hour of the step."""
    th = np.asarray(th, float)
    if not plateau:
        r = np.flatnonzero((th[1:-1] > th[:-2]) & (th[2:] < th[1:-1])) + 1
        return r
    keep = np.r_[True, th[1:] != th[:-1]]  # first hour of every step
    first = np.flatnonzero(keep)
    last = np.r_[first[1:] - 1, len(th) - 1]
    v = th[first]
    k = np.flatnonzero((v[1:-1] > v[:-2]) & (v[2:] < v[1:-1])) + 1
    return last[k]


def last_before(idx, h):
    """Largest value of the sorted array idx that is < h, or -1."""
    j = np.searchsorted(idx, h) - 1
    return idx[j] if j >= 0 else -1


def diagnose(series):
    rows = []
    for m in series.itertuples():
        df = DS.hydrus_wide(m.source_path, m._asdict())
        rain = df["rain_mm"].to_numpy()
        wet = np.flatnonzero(rain > 0)
        for d in DS.H_DEPTHS:
            th = df[f"vwc_m3m3_{d}cm_true"].to_numpy().astype(float)
            ps = df[f"psi_kpa_{d}cm_true"].to_numpy().astype(float)
            ths = DS.theta_s_at(m._asdict(), d)
            cells = np.flatnonzero(DS.psi_sign_flag(th, ps, ths))
            if not len(cells):
                continue
            assert (df[f"psi_sign_flag_{d}cm"].to_numpy()[cells]).all()
            rev, revp = reversals(th), reversals(th, plateau=True)
            twin = df[f"psinohyst_kpa_{d}cm_true"].to_numpy().astype(float)
            cls = m.bot_cls if m.layered and d > m.boundary_cm else m.top_cls
            for h in cells:
                r, rp, j = last_before(rev, h), last_before(revp, h), last_before(wet, h + 1)
                d6 = th[h] - th[h - 6] if h >= 6 else np.nan
                trev = th[r] if r >= 0 else np.nan
                trevp = th[rp] if rp >= 0 else np.nan
                ds = bool(d6 <= 0 and abs(th[h] - trev) <= 0.02)  # NaN comparisons are False -> OTHER
                rows.append({"series_id": m.series_id, "col": int(m.seed), "split": m.split, "hyst_used": m.hyst_used,
                             "soil_class": cls, "depth_cm": d, "hour": h + 1, "timestamp_utc": df["timestamp_utc"].iat[h],
                             "theta": th[h], "psi_kpa": ps[h], "theta_s": ths, "dtheta_6h": d6,
                             "theta_rev": trev, "hour_rev": r + 1 if r >= 0 else np.nan,
                             "hours_since_rain": h - j if j >= 0 else np.nan,
                             "psi_nohyst_kpa": twin[h], "class": "DRYING_SCANNING" if ds else "OTHER",
                             "class_plateau_variant": "DRYING_SCANNING" if (d6 <= 0 and abs(th[h] - trevp) <= 0.02)
                             else "OTHER"})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- A1.2 dictionary, A1.3 datasheet
def channel_rows():
    return pd.DataFrame([{"source_sim": "HYDRUS_PWP3", "table": "hydrus", "column": f"psi_sign_flag_{d}cm",
                          "quantity": "cờ: ψ thật ≥ 0 trong khi θ thật < θ_s − 0,01 (quy tắc G4 của m13_3)", "unit": "",
                          "depth_cm": float(d), "kind": "META", "physics_basis": "RICHARDS_HYDRUS",
                          "origin": "A1 (artifacts/decisions/m13_3_plan_amendment_A1.md); m13_3_dataset.psi_sign_flag",
                          "label_kind": "", "note": "259 ô ở 26 cột có trễ thủy lực; lọc bỏ khi dùng cặp θ–ψ làm sự "
                          "thật, hoặc ghi rõ đã giữ (deviation A1-D2: một cột mỗi độ sâu)"} for d in DS.H_DEPTHS])


def datasheet_section(diag):
    s = diag["strict"]
    concl = ("phù hợp với mô hình trễ Kool–Parker (`CONSISTENT_WITH_KOOL_PARKER`)" if diag["conclusion"] ==
             "CONSISTENT_WITH_KOOL_PARKER" else "chưa giải thích được (`UNEXPLAINED`)")
    return f"""
{SECTION}

Bổ sung `m13_3_plan_amendment_A1.md`, thêm sau khi m13_3 đã chạy. {SENTENCE2} Các đoạn ở trên không đổi.

1. **ψ dương ở cột có trễ:** 259 ô có ψ ≥ 0 khi θ < θ_s − 0,01, ở 26 cột HYDRUS có trễ thủy lực. Các ô này đã gắn cờ
   `psi_sign_flag_{{d}}cm` khi đọc bằng `load("HYDRUS_PWP3")`. Chẩn đoán A1.1, chỉ để báo cáo: {s["DRYING_SCANNING"]["cells"]}/259 ô
   ({s["frac_drying"]:.0%}) thuộc `DRYING_SCANNING`, {s["OTHER"]["cells"]} ô thuộc `OTHER`, nên kết luận là {concl}.
   Khi dùng cặp θ–ψ của HYDRUS làm sự thật, lọc bỏ các ô có cờ, hoặc ghi rõ là đã giữ chúng. Danh sách ô:
   `artifacts/results/m13_3a1/m13_3a1_psi_flags.csv`.
2. **Hộp đất không giao hai nguồn còn lại:**
   - Khoảng 5–95 % của hộp đất không giao NODE hay HYDRUS ở cường độ mưa, độ dài sự kiện mưa và áp lực nước.
   - Vì vậy, với hộp đất, chỉ dùng U1 (kiểm thử hệ thống ở thang phút).
   - U2 trong hộp đất không có nghĩa: chỉ có 6 kịch bản tất định, PWP là hàm của θ, và nhãn là quy tắc trên các kênh.
   - U3 có hộp đất ở một đầu là ngoại suy hoàn toàn ra ngoài miền huấn luyện. Không báo nó như "khoảng cách giữa hai mô phỏng".
3. **NODE và HYDRUS:** hai nguồn chồng nhau ở mưa, nhưng không có chung một kênh đo nào. Độ ẩm của NODE là % thô, còn
   HYDRUS dùng m³/m³ và ψ. U3 giữa hai nguồn chỉ có nghĩa cho bài toán mà đầu vào chung là mưa.
4. **IMU hộp đất:** cả 6 kịch bản dùng chung một chuỗi IMU 240 phút (D8), nên IMU không mang thông tin về kịch bản.
5. **Một site:** mọi nút `NODE_M13` cùng ở `YenBai_001`, site `CALIBRATED` duy nhất (D1).
"""


def old_loader():
    """m13_3_dataset.py at d2441d0 (before A1), from `git show` into a temp file."""
    src = subprocess.run(["git", "show", f"{BASE}:experiments/iot/m13/m13_3_dataset.py"], capture_output=True).stdout
    tmp = os.path.join(tempfile.mkdtemp(prefix="m13_3a1_"), "m13_3_dataset_d2441d0.py")
    open(tmp, "wb").write(src)
    spec = importlib.util.spec_from_file_location("m13_3_dataset_d2441d0", tmp)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def frames_equal_nan(a, b):
    if list(a.columns) != list(b.columns) or len(a) != len(b):
        return False, "columns or length"
    for c in a.columns:
        x, y = a[c].to_numpy(), b[c].to_numpy()
        if x.dtype.kind in "fc":
            same = (np.isnan(x) == np.isnan(y)).all() and (x[~np.isnan(x)] == y[~np.isnan(y)]).all()
        else:
            same = bool((x == y).all())
        if not same:
            return False, c
    return True, ""


def main():
    os.makedirs(OUT, exist_ok=True)
    head = git("rev-parse", "HEAD")
    log(f"m13_3a1 start; HEAD {head}; A1 {DS.sha256(A1)}; plan {DS.sha256(PLAN)}")
    gates = []
    # A1-G4 part 1: m13_3 files vs d2441d0, before anything is written
    m133_files = sorted(git("ls-tree", "--name-only", f"{BASE}", f"{M133_ART}/").splitlines()) + [M133_GATE]
    pre = {p: {"sha256_d2441d0": blob_sha(BASE, p), "sha256_before_a1": DS.sha256(p)} for p in m133_files}
    assert all(v["sha256_d2441d0"] == v["sha256_before_a1"] for v in pre.values()), "m13_3 files changed before A1"

    series = pd.read_parquet(os.path.join(DS.OUT, DS.SERIES))
    hyd = series[series["source_sim"] == "HYDRUS_PWP3"]
    flags = diagnose(hyd)
    flags.to_csv(os.path.join(OUT, P + "psi_flags.csv"), index=False, lineterminator="\n")
    n_cells, n_cols = len(flags), flags["series_id"].nunique()
    d18 = json.load(open(M133_GATE, encoding="utf-8"))
    d18_cols = next(g for g in d18["gates"] if g["gate_id"] == "G4_SCHEMA")["observed"]["hydrus_sign"]["series_with_violation"]
    if n_cells != N_CELLS or n_cols != N_COLS:
        write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
        raise SystemExit(f"{n_cells} cells in {n_cols} columns, not {N_CELLS} in {N_COLS}: stop (prompt step 1)")

    def by(col):
        return {k: {"cells": int((flags[col] == k).sum()), "columns": int(flags.loc[flags[col] == k, "series_id"].nunique())}
                for k in ("DRYING_SCANNING", "OTHER")}

    strict, plat = by("class"), by("class_plateau_variant")
    strict["frac_drying"] = strict["DRYING_SCANNING"]["cells"] / n_cells
    twin = flags[flags["psi_nohyst_kpa"].notna()]
    diag = {"n_cells": n_cells, "n_columns": n_cols, "strict": strict,
            "conclusion": "CONSISTENT_WITH_KOOL_PARKER" if strict["frac_drying"] >= 0.9 else "UNEXPLAINED",
            "rule": "DRYING_SCANNING: dtheta_6h <= 0 and |theta - theta_rev| <= 0.02 (A1.1; reversal strict, A1-D1)",
            "plateau_variant_report_only": plat,
            "twin_holdout": {"cells": len(twin), "columns": int(twin["series_id"].nunique()),
                             "psi_nohyst_kpa_min": float(twin["psi_nohyst_kpa"].min()) if len(twin) else None,
                             "psi_nohyst_kpa_max": float(twin["psi_nohyst_kpa"].max()) if len(twin) else None,
                             "n_psi_nohyst_ge_0": int((twin["psi_nohyst_kpa"] >= 0).sum())},
            "by_split": flags.groupby("split").size().to_dict(), "by_soil_class": flags.groupby("soil_class").size().to_dict(),
            "by_depth_cm": {int(k): int(v) for k, v in flags.groupby("depth_cm").size().items()},
            "psi_kpa": [float(flags["psi_kpa"].min()), float(flags["psi_kpa"].max())],
            "theta_s_minus_theta": [float((flags["theta_s"] - flags["theta"]).min()),
                                    float((flags["theta_s"] - flags["theta"]).max())],
            "dtheta_6h_le_0": int((flags["dtheta_6h"] <= 0).sum()),
            "abs_theta_minus_rev_le_0.02": int(((flags["theta"] - flags["theta_rev"]).abs() <= 0.02).sum()),
            "hours_since_rain_median": float(flags["hours_since_rain"].median()),
            "all_hyst_used": bool(flags["hyst_used"].all()), "note": "report only, not a gate (A1.1)"}
    write_text(os.path.join(OUT, P + "diagnosis.json"), jdump(diag, indent=2) + "\n")
    log(f"diagnosis: {jdump(diag)}")

    # A1-G1
    nflag, cols_flag = 0, set()
    for m in hyd.itertuples():
        df = DS.hydrus_wide(m.source_path, m._asdict())
        k = int(sum(df[f"psi_sign_flag_{d}cm"].sum() for d in DS.H_DEPTHS))
        nflag += k
        if k:
            cols_flag.add(m.series_id)
    o1 = {"flagged_cells": nflag, "flagged_columns": len(cols_flag), "columns_equal_d18": sorted(cols_flag) == sorted(d18_cols)}
    ok1 = nflag == N_CELLS and len(cols_flag) == N_COLS and o1["columns_equal_d18"]
    gates.append({"gate_id": "A1_G1_FLAG_COUNT", "status": "PASS" if ok1 else "FAIL", "observed": o1})
    log(f"A1-G1 {gates[-1]['status']}: {jdump(o1)}")

    # A1-G2: 6 flagged + 6 unflagged columns chosen with rng(17), cell by cell vs the d2441d0 reader
    rng = np.random.default_rng(17)
    fl = sorted(cols_flag)
    nf = sorted(set(hyd["series_id"]) - cols_flag)
    pick = [fl[i] for i in sorted(rng.choice(len(fl), 6, replace=False))] + \
           [nf[i] for i in sorted(rng.choice(len(nf), 6, replace=False))]
    OLD = old_loader()
    res = []
    for sid in pick:
        new = DS.load("HYDRUS_PWP3", series=[sid])
        old = OLD.load("HYDRUS_PWP3", series=[sid])
        added = sorted(set(new.columns) - set(old.columns))
        eq, col = frames_equal_nan(new.drop(columns=added), old)
        res.append({"series_id": sid, "flagged": sid in cols_flag, "rows": len(new), "added_columns": added,
                    "equal": eq, "first_diff": col})
    o2 = {"rule": "rng = default_rng(17); 6 of the sorted flagged ids, then 6 of the sorted unflagged ids",
          "old_reader": f"{BASE}:experiments/iot/m13/m13_3_dataset.py", "columns": res}
    want_added = [f"psi_sign_flag_{d}cm" for d in DS.H_DEPTHS]
    ok2 = all(r["equal"] and r["added_columns"] == sorted(want_added) for r in res)
    gates.append({"gate_id": "A1_G2_UNCHANGED_VALUES", "status": "PASS" if ok2 else "FAIL", "observed": o2})
    log(f"A1-G2 {gates[-1]['status']}: {jdump([(r['series_id'], r['equal']) for r in res])}")

    # dictionary (A1.2) and datasheet (A1.3): results/m13_3 and the artifacts copies
    for root in (DS.OUT, M133_ART):
        cp = os.path.join(root, "m13_3_channels.csv")
        ch = pd.read_csv(cp, keep_default_na=False)
        if not ch["column"].str.startswith("psi_sign_flag").any():
            pd.concat([ch, channel_rows().astype(str)], ignore_index=True).to_csv(cp, index=False, lineterminator="\n")
        dp = os.path.join(root, "m13_3_dataset_datasheet.md")
        text = open(dp, encoding="utf-8").read()
        if SECTION not in text:
            write_text(dp, text.rstrip("\n") + "\n" + datasheet_section(diag))

    # A1-G3
    tests = []
    for d in TEST_DIRS:
        r = subprocess.run([sys.executable, "-m", "pytest", d, "-q", "-p", "no:cacheprovider"], capture_output=True,
                           text=True)
        tests.append({"target": d, "returncode": r.returncode, "summary": (r.stdout.strip().splitlines() or [""])[-1]})
    diff = git("diff", "--name-only", "main", "--", "src/", "config/")
    o3 = {"pytest": tests, "git_diff_main_src_config": diff.splitlines()}
    ok3 = all(t["returncode"] == 0 for t in tests) and diff == ""
    gates.append({"gate_id": "A1_G3_TESTS", "status": "PASS" if ok3 else "FAIL", "observed": o3})
    log(f"A1-G3 {gates[-1]['status']}: {jdump(o3)}")

    # A1-G4 part 2
    post = {p: {**v, "sha256_after_a1": DS.sha256(p), "editable": os.path.basename(p) in EDITABLE}
            for p, v in pre.items()}
    ok4 = all(v["sha256_after_a1"] == v["sha256_d2441d0"] for v in post.values() if not v["editable"])
    gates.append({"gate_id": "A1_G4_M13_3_UNCHANGED", "status": "PASS" if ok4 else "FAIL", "observed": {"files": post}})
    log(f"A1-G4 {gates[-1]['status']}")

    status = "PASS" if all(g["status"] == "PASS" for g in gates) else "FAIL"
    write_text(os.path.join(OUT, P + "gate_result.json"),
               jdump({"task": "m13_3a1", "overall_status": status, "a1_commit": git("log", "-1", "--format=%h", "--", A1),
                      "deviations_commit": git("log", "-1", "--format=%h", "--", DEVS) or "uncommitted",
                      "m13_3_gates_unchanged": "G4 and G5 of m13_3 stay FAIL", "diagnosis_conclusion": diag["conclusion"],
                      "gates": gates}, indent=2) + "\n")
    env = {"python": sys.version, "platform": platform.platform(), "git_head": head, "base": BASE,
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "pyarrow", "pytest")},
           "a1": {"path": A1, "sha256": DS.sha256(A1)}, "plan_m13_3": {"path": PLAN, "sha256": DS.sha256(PLAN)},
           "m13_3_files_sha256_before_a1": {p: v["sha256_before_a1"] for p, v in pre.items()}}
    write_text(os.path.join(OUT, P + "environment.json"), jdump(env, indent=2) + "\n")
    log(f"m13_3a1 done: {[(g['gate_id'], g['status']) for g in gates]}; overall {status}")
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")


def mirror():
    rpath = os.path.join(OUT, P + "report.md")
    if not os.path.exists(rpath):
        raise SystemExit(f"write {rpath} first")
    dst = "artifacts/results/m13_3a1"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(OUT)):
        shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    for f in sorted(EDITABLE):  # updated dictionary and datasheet are already written to both copies in main()
        assert open(os.path.join(DS.OUT, f), "rb").read() == open(os.path.join(M133_ART, f), "rb").read(), f
    print(f"mirror done: {len(os.listdir(OUT))} files to {dst}; gate JSON to artifacts/gates")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    mirror() if a.mirror else main()
