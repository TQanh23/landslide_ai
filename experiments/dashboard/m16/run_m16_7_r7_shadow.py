"""m16_7: the m14_7 RF (R7) in shadow mode on the test dashboard, replacing the m14_5 HGB of m16_5.

Plan: artifacts/decisions/m16_7_plan.md; deviations: artifacts/decisions/m16_7_deviations.md. R7 never enters the
display level: nothing here is passed to fuse(), node_temporal_states or the m16_1 pack. WSR stays the main rule.
R7 learned on IMERG intraday rain, so it is scored on its own m14_7 run (plan section 1), node k = 0, not on the m16_1
node HYD_TT_2017_k0 (daily rain split evenly over 24 h).
Imported, not copied: run_m14_7_hourly_rain.py (context7, runs_of, obs_of, Models7, score_run, read_json) and through
it m14_2 - m14_6 (run_rows, make_alarms, season_axis, MAIN, SPIN_START). Never imports m14_10 (it replaces node_series).
Nothing is written to results/m14_7/.
Provenance: node series SIMULATED_SENSOR (noise ranges THIRD_PARTY_SENSOR); IMERG x GPM rain HISTORICAL_REMOTE_SENSING;
h, theta, FS SIMULATED; p MODEL_OUTPUT. Truth = FS < 1 of a model, not a real landslide. Experimental prototype.

Stages (run from the repo root):
    python experiments/dashboard/m16/run_m16_7_r7_shadow.py build    # results/m16_7/: pack, G1, G2
    python experiments/dashboard/m16/run_m16_7_r7_shadow.py mirror   # artifacts/results/m16_7/ + manifest
"""
import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
from src.dashboard.data import AI_CAPTION  # noqa: E402
from src.temporal.warning.detectors import episodes  # noqa: E402


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M7 = load_module("run_m14_7_hourly_rain", "experiments/temporal/m14/run_m14_7_hourly_rain.py")  # OUT results/m14_7
M6, M5, M3, M2, M1 = M7.M6, M7.M5, M7.M3, M7.M2, M7.M1

OUT, P = "results/m16_7", "m16_7_"
MIRROR = "artifacts/results/m16_7"
PLAN = "artifacts/decisions/m16_7_plan.md"
DEV = "artifacts/decisions/m16_7_deviations.md"
M7_MIRROR = "artifacts/results/m14_7"
M11_MIRROR = "artifacts/results/m14_11"
# plan section 1 (chosen from the truth table only)
RUN, K = "TT_ROSETTA3_Ks1_B2p_150_ET0_2025", 0
MODEL, MODEL_ID = "R7", "m14_7_R7"
WSR = M7.WSR  # WSR_k1_r80
BPH = M7.BPH
G2_TOL = 1e-9
DATA_FILES = ("series.parquet", "truth.parquet", "milestones.csv", "season_summary.csv", "model_card.json")
PROV = {"provenance": "SIMULATED_SENSOR", "rain_provenance": "HISTORICAL_REMOTE_SENSING", "output_type": "MODEL_OUTPUT",
        "role": "SHADOW"}
# plan section 5, reworded by D9 (after the first build): the plan's "không thêm báo sai" said more than Q14_11a measures
CONCLUSION = ("R7 chạy song song với WSR để so sánh. Trong mô phỏng, R7 đạt các điều kiện tối thiểu đã đăng ký trước để "
              "chạy song song (m14_11): tỷ lệ nút-mùa có hơn 1 báo sai / 30 ngày là 5,2 % ở R7 và 4,7 % ở WSR, trong "
              "biên +5 điểm phần trăm đã đăng ký, và R7 chạy kịp nhịp đo. Ở từng nút, R7 có thể báo sai nhiều hơn hoặc "
              "ít hơn WSR. WSR vẫn là luật quyết định mức hiển thị. Kết quả chưa được kiểm chứng ngoài thực địa.")
LIMITS = [
    "Sự thật là FS < 1 của một mô hình với đất, c′, φ′ giả định, không phải sạt lở thật.",
    "Một nút, một mùa: số trên dashboard là mô tả, không thay kết quả gộp của m14_7, m14_11.",
    "Lần chạy R7 dùng mưa IMERG; kịch bản `TT_2017` của dashboard dùng mưa ngày chia đều. Hai hình không cùng chuỗi, "
    "không so từng ô.",
    "Nhãn Q14_7a của R7 sát ngưỡng (ΔE_12 +0,0502 so với +0,05). R7 chủ yếu dựa vào mưa (m14_9); mô hình chỉ mưa gần "
    "bằng R7 (m14_10, m14_11). Không chuyển được sang đất khác (m14_5).",
    "R7 không qua QC, health hay fusion; chạy trên chuỗi đo thô như khi học.",
]
CAPTION = AI_CAPTION  # plan section 3, the fixed text of the dashboard
STATEMENT = "Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật. Prototype thử nghiệm, không tuyên bố vận hành."
SEQ = {"n": 0}


# ----------------------------------------------------------------------------- helpers
def path(name):
    return os.path.join(OUT, P + name)


def log(msg):
    SEQ["n"] += 1
    line = f"#{SEQ['n']:05d} {datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    with open(path("run_log.txt"), "a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")
    print(line, flush=True)


def start_log():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(path("run_log.txt")):
        with open(path("run_log.txt"), encoding="utf-8") as f:
            SEQ["n"] = max([int(x[1:6]) for x in f if x.startswith("#")], default=0)


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()


def write_text(p, text):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_json(name, obj):
    write_text(path(name), json.dumps(obj, indent=2, ensure_ascii=False, default=str) + "\n")


def read_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def set_gate(gid, ok, observed):
    d = read_json(path("gate_result.json")) if os.path.exists(path("gate_result.json")) else {"task": "m16_7", "gates": {}}
    d["gates"][gid] = {"gate_id": gid, "status": "PASS" if ok else "FAIL", "observed": observed}
    d["overall_status"] = "PASS" if all(g["status"] == "PASS" for g in d["gates"].values()) else "FAIL"
    write_json("gate_result.json", d)
    log(f"{gid} {'PASS' if ok else 'FAIL'}: {json.dumps(observed, ensure_ascii=False, default=str)[:1500]}")
    if not ok:
        raise SystemExit(f"{gid} FAIL: stop (plan section 4)")


def main_key():
    m = M2.MAIN
    return (m["soil"], m["column"], m["z_cm"], m["c_kpa"], m["phi_deg"], m["beta_q"])


def bin_times(year, n_bins):
    """Bin b of the season = spin start + 10 b min (bin 6k + 5 = hour k of season_axis - 10 min, as m16_5 G2)."""
    t0 = pd.Timestamp(year, *M1.SPIN_START, tz="UTC")
    return t0 + pd.to_timedelta(10 * np.arange(n_bins), unit="min")


# ----------------------------------------------------------------------------- pure parts (tested)
def season_summary(alarm, n_false, n_days, days_season):
    """Hours on, hours on / 30 d, alarm episodes (6 h gap) and the m14 false alarms of the main cell for one series."""
    a = np.asarray(alarm, bool)
    e = episodes(a)
    h = a.sum() / BPH
    return {"hours_on": float(h), "hours_on_per_30d": float(h / days_season * 30.0), "n_alarm_episodes": len(e),
            "n_false_main_cell": int(n_false), "n_days_main_cell": int(n_days),
            "false_per_30d_main_cell": float(n_false / n_days * 30.0) if n_days else None}


def first_start(alarm, b, look):
    """Earliest alarm episode start (6 h gap) in [b - look, b], as the m14_3 / m14_5 scorer; None if none."""
    st = np.array([e[0] for e in episodes(np.asarray(alarm, bool))], dtype=int)
    w = st[(st >= b - look) & (st <= b)]
    return int(w.min()) if len(w) else None


def milestones(ep_main, times):
    """Main-cell episode rows (m14_7 scorer) -> t_FS (hour of season_axis), first alarm episode start in
    [t_FS - 72 h, t_FS] (bin and UTC time of the 10-min grid), lead (h)."""
    rows = []
    for r in ep_main.to_dict("records"):
        b = int(r["b"])
        det = bool(r["detected"])
        first = b - int(round(float(r["lead_h"]) * BPH)) if det else None
        rows.append({"detector": r["detector"], "t_fs_utc": str(r["t_fs_utc"]), "t_fs_bin": b, "detected": det,
                     "first_on_bin": first, "first_on_utc": str(times[first]) if det else None,
                     "lead_h": float(r["lead_h"]) if det else None, "on_at_t_fs": bool(r["alarm_on_at_t_fs"])})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- build
def build():
    start_log()
    log(f"build start: run {RUN}, node k = {K}, model {MODEL} (plan sections 1, 2)")
    run = M7.runs_of("CONFIRM").set_index("name").loc[RUN]
    t = {**run.to_dict(), "name": RUN}
    models = M7.Models7(h5=False)  # SHA256 of every file against m14_7_model_manifest.json (SystemExit otherwise)
    man = M7.read_json("model_manifest.json")["models"][MODEL]
    tau = float(man["tau"]["Q14_7a"]["tau"])
    sel_tau = M7.read_json("verdict.json")["Q14_7a"]["branches"][MODEL]["tau"]
    names = models.check_names()
    set_gate("G1_MODEL", names[MODEL] and len(M7.FEATURES) == 21 and abs(tau - sel_tau) <= 1e-15, {
        "model": MODEL, "files_sha256_equal_manifest": True, "feature_names_equal": names[MODEL],
        "n_features": len(M7.FEATURES), "tau": tau, "tau_verdict": sel_tau})
    ctx = M7.context7()
    o = M7.obs_of("CONFIRM", [RUN])[RUN]
    # G2: the m14_7 scorer on this run, node 0, WSR and R7
    counts, ep = M7.score_run(t, o, ctx, models, {MODEL: (MODEL, tau)}, noiseless=False, rows=True, n_nodes=1)
    ref = pd.read_csv(os.path.join(M7_MIRROR, "m14_7_episodes.csv"))
    ref = ref[(ref["run"] == RUN) & (ref["mode"] == "measured") & (ref["node_k"] == K) &
              ref["detector"].isin([WSR, MODEL])]
    key = ["detector", "z_cm", "c_kpa", "phi_deg", "beta_q", "t_fs_utc"]
    a = ep.assign(t_fs_utc=ep["t_fs_utc"].astype(str)).sort_values(key).reset_index(drop=True)
    b = ref.assign(t_fs_utc=ref["t_fs_utc"].astype(str)).sort_values(key).reset_index(drop=True)
    same = len(a) == len(b) and len(a) > 0
    if same:
        same = (a[key].astype(str).equals(b[key].astype(str)) and
                (a["detected"].astype(bool).to_numpy() == b["detected"].astype(bool).to_numpy()).all() and
                np.allclose(a["lead_h"].astype(float), b["lead_h"].astype(float), atol=G2_TOL, rtol=0, equal_nan=True))
    # the series and alarms of the pack, from the same functions
    nodes, _, cells, _, _, r72 = M5.run_rows(t, o, ctx, 1, noiseless=False)
    s = nodes[0]
    assert s["mode"] == "measured" and s["k"] == K, (s["mode"], s["k"])
    p = models.predict(s["F"], [MODEL])[MODEL]
    s["p"] = {MODEL: p}
    r72b = np.repeat(r72, BPH)
    al = M6.make_alarms({MODEL: (MODEL, tau, 0)})(s, r72b)
    # alarms of the pack give the same main-cell detections as the scorer (G2, second part)
    mk = main_key()
    cmain = next(c for c in cells if c["key"] == mk)
    epm = ep[(ep["z_cm"] == mk[2]) & (ep["c_kpa"] == mk[3]) & (ep["phi_deg"] == mk[4]) & (ep["beta_q"] == mk[5])].copy()
    bins = {str(pd.Timestamp(x)): int(bb) for x, bb in zip(M2.season_axis(t["year"], len(o))[0][cmain["k"]], cmain["b"])}
    epm["b"] = [bins[str(pd.Timestamp(x))] for x in epm["t_fs_utc"]]
    look = M3.LOOK_H * BPH
    pack_ok = True
    for r in epm.to_dict("records"):
        st = first_start(al[r["detector"]], r["b"], look)
        pack_ok &= (st is not None) == bool(r["detected"])
        if st is not None and r["detected"]:
            pack_ok &= abs((r["b"] - st) / BPH - float(r["lead_h"])) <= G2_TOL
    set_gate("G2_REPRODUCE", bool(same) and pack_ok and len(epm) > 0, {
        "run": RUN, "node_k": K, "episode_rows": [len(a), len(b)], "rows_equal_m14_7_episodes": bool(same),
        "main_cell_rows": len(epm), "pack_alarms_give_main_cell_detections": bool(pack_ok)})
    # ---- pack
    n = len(s["X"])
    times = bin_times(int(t["year"]), n)
    hourly = ctx["hourly"][(t["site"], int(t["year"]))]
    p_bin = np.full(n, np.nan)
    p_bin[BPH * np.arange(len(p)) + BPH - 1] = p
    series = pd.DataFrame({"timestamp": times, "hour_k": np.arange(n) // BPH,
                           "value_20": s["X"][:, 0], "value_40": s["X"][:, 1], "value_60": s["X"][:, 2],
                           "rain_10min": np.repeat(hourly / BPH, BPH)[:n], "rain_72h": r72b[:n],
                           "wsr_alarm": al[WSR].astype(bool), "model": MODEL, "tau": tau, "p": p_bin,
                           "score": p_bin - tau, "r7_alarm": al[MODEL].astype(bool), **PROV,
                           "run": RUN, "node_k": K, "seed": int(s["seed"])})
    series.to_parquet(path("series.parquet"), index=False)
    ts_h = M2.season_axis(t["year"], len(o))[0]
    truth = pd.DataFrame({"timestamp_utc": pd.DatetimeIndex(ts_h).tz_localize("UTC") - pd.Timedelta(minutes=10),
                          "hour_k": np.arange(len(o)), "fs": cmain["fs"], "is_t_fs": False,
                          "provenance": "SIMULATED"})
    truth.loc[cmain["k"], "is_t_fs"] = True
    truth.to_parquet(path("truth.parquet"), index=False)
    ms = milestones(epm, times)
    ms.to_csv(path("milestones.csv"), index=False, lineterminator="\n")
    cm = counts[(counts["z_cm"] == mk[2]) & (counts["c_kpa"] == mk[3]) & (counts["phi_deg"] == mk[4]) &
                (counts["beta_q"] == mk[5])].set_index("detector")
    days = n / BPH / 24
    summ = pd.DataFrame([{"detector": d, **season_summary(al[d], cm.loc[d, "n_false"], cm.loc[d, "n_days"], days),
                          "note": "mô tả trên một nút, một mùa (CONFIRM 2025, ngoài mẫu chọn ngưỡng)"}
                         for d in (WSR, MODEL)])
    summ.to_csv(path("season_summary.csv"), index=False, lineterminator="\n")
    write_json("model_card.json", card(man, tau, t, s))
    write_json("environment.json", {
        "python": sys.version, "platform": platform.platform(),
        "packages": {q: metadata.version(q) for q in ("numpy", "pandas", "pyarrow", "scikit-learn", "joblib")},
        "git_head": git("rev-parse", "HEAD"), "plan_sha256_lf": M7.sha_lf(PLAN)})
    log(f"build done: {n} bins, {len(ms)} main-cell episode rows")


def card(man, tau, t, s):
    v7 = M7.read_json("verdict.json")["Q14_7a"]
    v11 = read_json(os.path.join(M11_MIRROR, "m14_11_verdict.json"))
    bu = pd.read_csv(os.path.join(M11_MIRROR, "m14_11_burden.csv"))
    le = pd.read_csv(os.path.join(M11_MIRROR, "m14_11_lead.csv"))
    la = pd.read_csv(os.path.join(M11_MIRROR, "m14_11_latency.csv")).set_index("model")
    b = bu[(bu["sensor_level"] == "M") & (bu["subset"] == "all")].set_index("detector")
    l_ = le[le["sensor_level"] == "M"].set_index("detector")

    def nums(d):
        return {"n_false_median": float(b.loc[d, "n_false_median"]), "n_false_p90": float(b.loc[d, "n_false_p90"]),
                "share_heavy": float(b.loc[d, "share_heavy"]), "fa_pooled_30d": float(b.loc[d, "fa_pooled_30d"]),
                "D": float(l_.loc[d, "D"]), "lead_median_h": float(l_.loc[d, "lead_median_h"]),
                "share_det_ge6h": float(l_.loc[d, "share_det_ge6h"])}
    tr = M7.read_json("model_manifest.json")["training_table"]
    return {
        "model_id": MODEL_ID, "milestone": "m14_7", "name": "RF (Random Forest)", "role": "SHADOW",
        "output_type": "MODEL_OUTPUT", "input_provenance": "SIMULATED_SENSOR",
        "model_manifest": {"path": "results/m14_7/m14_7_model_manifest.json",
                           "sha256": M5.sha256(os.path.join(M7.OUT, "m14_7_model_manifest.json"))},
        "files": man["files"], "seeds": man["seeds"], "params": man["params"], "label": man["label"],
        "score": man["score"], "score_vi": "trung bình xác suất của các seed", "features": list(M7.FEATURES),
        "training_table": {"rows": tr["rows"], "sha256": tr["sha256"], "path": tr["path"], "label": tr["label"],
                           "years": "TRAIN của m14_7 (cùng năm TRAIN của m14_5)"},
        "tau": {"value": tau, "i": man["tau"]["Q14_7a"]["tau_i"], "rule": M7.read_json("model_manifest.json")["tau_selection"]},
        "verdict_m14_7": {"Q14_7a": v7["verdict"], "R7_branch": v7["branches"][MODEL]["label"],
                          "dE12": v7["branches"][MODEL]["dE12"], "dE12_min": v7["bounds"]["dE12_min"]},
        "verdict_m14_11": {"Q14_11a": v11["Q14_11a"]["verdict"], "Q14_11b": v11["Q14_11b"]["verdict"],
                           "overall": v11["overall"]["verdict"], "meaning": v11["overall"]["meaning"],
                           "R7_heavy_delta": v11["Q14_11a"]["branches"][MODEL]},
        "readiness_m14_11": {"WSR": nums(WSR), "R7": nums(MODEL), "H5": nums("H5"),
                             "R7_row_p99_s": float(la.loc[MODEL, "row_p99_s"]), "R7_bytes": int(la.loc[MODEL, "bytes"])},
        "h5_history": ("H5 (HGB của m14_5) chạy song song ở m16_5. Mưa ngày chia đều 24 giờ làm lộ tổng mưa trong ngày "
                       "ở giờ đầu ngày UTC (m14_6 D17, artifacts/errata/m14_rain_shortcut.md). Với mưa trong ngày thật, "
                       "H5 có 100 % nút-mùa nặng (hơn 1 báo sai / 30 ngày) và trung vị 32 báo sai mỗi nút-mùa "
                       "(m14_11), nên m16_7 thay nó bằng R7."),
        "node": {"run": RUN, "node_k": K, "seed": int(s["seed"]), "site": t["site"], "year": int(t["year"]),
                 "split": t["split"], "rule": "năm CONFIRM muộn nhất của cấu hình chính ở TT có đợt FS < 1 ở ô chính "
                                              "(chọn chỉ theo sự thật, plan m16_7 mục 1)",
                 "main_cell": dict(zip(("soil", "column", "z_cm", "c_kpa", "phi_deg", "beta_q"), main_key()))},
        "caption": CAPTION, "conclusion": CONCLUSION, "limits": LIMITS, "statement": STATEMENT}


# ----------------------------------------------------------------------------- mirror
def mirror():
    for f in DATA_FILES + ("gate_result.json",):
        if not os.path.exists(path(f)):
            raise SystemExit(f"missing: {P + f} (run build)")
    g = read_json(path("gate_result.json"))
    if g.get("overall_status") != "PASS":
        raise SystemExit("gates not PASS")
    rep = report()
    write_text(path("report.md"), rep)
    os.makedirs(MIRROR, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    for f in files:
        shutil.copyfile(os.path.join(OUT, f), os.path.join(MIRROR, f))
    write_text(os.path.join(MIRROR, P + "mirror_manifest.json"), json.dumps(
        {"source": OUT, "files": {P + f: {"sha256": M5.sha256(path(f)), "bytes": os.path.getsize(path(f))}
                                  for f in DATA_FILES}}, indent=2) + "\n")
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    os.makedirs("reports", exist_ok=True)
    shutil.copyfile(path("report.md"), os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files)} files to {MIRROR}")


def report():
    c = read_json(path("model_card.json"))
    ms = pd.read_csv(path("milestones.csv"))
    su = pd.read_csv(path("season_summary.csv")).set_index("detector")
    g = read_json(path("gate_result.json"))

    def f(x, nd=1):
        return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{nd}f}".replace(".", ",")
    rows = "\n".join(f"| {r['detector']} | {r['t_fs_utc']} | {'có' if r['detected'] else 'không'} | {f(r['lead_h'])} | "
                     f"{'có' if r['on_at_t_fs'] else 'không'} |" for r in ms.to_dict("records"))
    srows = "\n".join(f"| {d} | {f(su.loc[d, 'hours_on'])} | {f(su.loc[d, 'hours_on_per_30d'])} | "
                      f"{int(su.loc[d, 'n_alarm_episodes'])} | {int(su.loc[d, 'n_false_main_cell'])} |" for d in su.index)
    return f"""# m16_7 report: R7 chạy song song trên dashboard (thay HGB m14_5)

Gate: {', '.join(f"{k} {v['status']}" for k, v in g['gates'].items())}. Plan `{PLAN}`, deviation `{DEV}`.

Lần chạy hiển thị: `{c['node']['run']}`, nút k = {c['node']['node_k']} (seed {c['node']['seed']}), {c['node']['rule']}. τ R7 = {c['tau']['value']:.6f}. R7 không đi vào `fuse()` hay mức hiển thị; dashboard chỉ đọc điểm đã chấm, không nạp mô hình.

**Mốc ở ô chính (mô tả, một nút, một mùa)**

| Bộ báo | t_FS (UTC) | Bật trong 72 h trước | Lead, h | Bật tại t_FS |
| --- | --- | --- | --- | --- |
{rows}

**Cả mùa**

| Bộ báo | Giờ bật | Giờ bật / 30 ngày | Đợt alarm | Báo sai (ô chính, cách chấm m14) |
| --- | --- | --- | --- | --- |
{srows}

{c['conclusion']}

Giới hạn (plan mục 5, nguyên văn):
{chr(10).join('- ' + x for x in c['limits'])}

{STATEMENT}
"""

# ----------------------------------------------------------------------------- check (after mirror)
def junit_cases(xml):
    import xml.etree.ElementTree as ET
    out = []
    for c in ET.parse(xml).getroot().iter("testcase"):
        st = "passed"
        for tag in ("failure", "error", "skipped"):
            if c.find(tag) is not None:
                st = tag
        out.append({"file": c.get("classname", ""), "name": c.get("name", ""), "status": st})
    return out


def page_timing():
    """Plan section 4: node page time with the switch off and on (?ai=1), descriptive only, m16_2 screens."""
    import tempfile
    scr = load_module("m16_2_screens_m16_7", "experiments/dashboard/m16/run_m16_2_screens.py")
    rows = []
    for shadow in (False, True):
        tmp = tempfile.mkdtemp(prefix="m16_7_screens_")
        try:
            r, _, _ = scr.screens(tmp, shadow=shadow)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rows += [{"switch": "on" if shadow else "off", **x} for x in r]
    return pd.DataFrame(rows)


def check():
    """G3 + G4 (plan section 4): pytest tests/dashboard over the mirrored real pack, then page time (descriptive)."""
    start_log()
    if not os.path.exists(os.path.join(MIRROR, P + "mirror_manifest.json")):
        raise SystemExit("run mirror first: the tests read the real pack from " + MIRROR)
    xml = path("pytest_dashboard.xml")
    env = {k: v for k, v in os.environ.items() if k != "M16_7_DATA_DIR"}
    r = subprocess.run([sys.executable, "-m", "pytest", "tests/dashboard", "-q", "-p", "no:cacheprovider",
                        f"--junitxml={xml}"], capture_output=True, text=True, env=env)
    tail = r.stdout.strip().splitlines()[-1:] if r.stdout.strip() else []
    log(f"pytest tests/dashboard rc {r.returncode}: {tail}")
    cases = junit_cases(xml) if os.path.exists(xml) else []
    bad = [c for c in cases if c["status"] in ("failure", "error")]
    new = [c for c in cases if "test_shadow_r7" in c["file"]]
    g3 = [c for c in new if ".TestG3" in c["file"]]
    set_gate("G3_NOT_IN_LEVELS", bool(g3) and all(c["status"] == "passed" for c in g3),
             {"cases": len(g3), "not_passed": [c["name"] for c in g3 if c["status"] != "passed"]})
    set_gate("G4_DASHBOARD", r.returncode == 0 and not bad and len(new) > 0, {
        "rc": r.returncode, "summary": tail, "cases": len(cases), "test_shadow_r7_cases": len(new),
        "failed": [f"{c['file']}::{c['name']}" for c in bad],
        "skipped": sum(c["status"] == "skipped" for c in cases)})
    try:
        t = page_timing()
        t.to_csv(path("page_time.csv"), index=False, lineterminator="\n")
        node = t[t["page"] == "node"]
        log("node page seconds_to_chart (descriptive, not a gate): "
            + ", ".join(f"switch {a.switch} {a.seconds_to_chart:.2f} s" for a in node.itertuples()))
    except Exception as e:  # timing is descriptive; a missing browser must not hide the gates
        log(f"page timing not measured: {type(e).__name__}: {e}")
    os.makedirs("artifacts/gates", exist_ok=True)
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(path("gate_result.json"), os.path.join(MIRROR, P + "gate_result.json"))
    g = read_json(path("gate_result.json"))
    states = ", ".join(f"{k} {v['status']}" for k, v in g["gates"].items())
    log(f"gates: {states}; overall {g['overall_status']}")
    if g["overall_status"] == "PASS":
        mirror()



if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["build", "mirror", "check"])
    a_ = ap.parse_args()
    {"build": build, "mirror": mirror, "check": check}[a_.stage]()
