"""m14_10b: per-sample metrics (precision, recall, F1, AUROC, PR-AUC) for the m14_10 detectors at the levels M, S1, S0,
next to the m14_10 event metrics. Descriptive appendix: no new verdict, no training, tau and WSR* of m14_10.

Addendum: artifacts/decisions/m14_10b_addendum.md; deviations: artifacts/decisions/m14_10b_deviations.md. Imported, not
copied: m14_10 (level series, WSR grid alarms, Models, confirm_spec, selected) and through it m14_7 (score_run,
Checkpoint, runs_of, obs_of, context7); m14_8 (episode_spans, sample_labels, auc_ap, stable_false). score_run of m14_10 is
run unchanged; two recorders keep what it computes (run_rows output, alarms and probabilities per series) for the hourly
table, so nothing is computed twice.
Provenance: HYDRUS SIMULATED; node series SIMULATED_SENSOR at every level; IMERG HISTORICAL_REMOTE_SENSING. Truth = FS < 1
of a model, not a real landslide. Experimental prototype; no operational claim.

Stages (run from the repo root):
    python experiments/temporal/m14/run_m14_10b_sample_metrics.py dev | confirm | report | mirror
"""
import argparse
import importlib.util
import json
import os
import platform
import shutil
import sys
import warnings
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M10 = load("run_m14_10_clean_sensor")  # its OUT stays results/m14_10: models, selected and score files are read there
M8 = load("run_m14_8_report_format")  # pure functions only, and stable_false pointed at the m14_10 score files
M7, M6, M5, M2, M1 = M10.M7, M10.M6, M10.M5, M10.M2, M10.M1
sha256, jdump, log, sha_lf = M5.sha256, M5.jdump, M5.log, M7.sha_lf

OUT, P = "results/m14_10b", "m14_10b_"
ADD = "artifacts/decisions/m14_10b_addendum.md"
DEV = "artifacts/decisions/m14_10b_deviations.md"
CODE = [os.path.abspath(__file__), os.path.join(HERE, "run_m14_10_clean_sensor.py"),
        os.path.join(HERE, "run_m14_8_report_format.py"), *M7.CODE]
LEVELS, WSR, BPH, H_SAMPLE, H_MAIN = M10.LEVELS, M10.WSR, M10.BPH, M8.H_SAMPLE, M8.H_MAIN
G1_RUNS = 2
STATEMENT = M10.STATEMENT + " Prototype thử nghiệm, không tuyên bố vận hành. m14_10b là phụ lục mô tả; kết quả chính là m14_7."


# ----------------------------------------------------------------------------- files, log, gates
def set_out(out):
    global OUT
    OUT = out
    os.makedirs(OUT, exist_ok=True)
    M5.SEQ.update(n=None, path=os.path.join(OUT, P + "run_log.txt"))
    M7.cut_torn_line(M5.SEQ["path"])


def path(name):
    return os.path.join(OUT, P + name)


def write_json(name, obj):
    M1.write_text(path(name), jdump(obj, indent=2) + "\n")


def read_json(name):
    with open(path(name), encoding="utf-8") as f:
        return json.load(f)


def write_csv(df, name):
    df.to_csv(path(name), index=False, lineterminator="\n")


def set_gate(gid, ok, observed):
    d = read_json("gate_result.json") if os.path.exists(path("gate_result.json")) else {"task": "m14_10b", "gates": {}}
    d["gates"][gid] = {"gate_id": gid, "status": "PASS" if ok else "FAIL", "observed": observed}
    write_json("gate_result.json", d)
    log(f"{gid} {'PASS' if ok else 'FAIL'}: {jdump(observed)[:1500]}")
    if not ok:
        raise SystemExit(f"{gid} FAIL: stop (addendum, Gate)")


class Checkpoint(M7.Checkpoint):
    """m14_7 checkpoint (m14_7 plan 6a) in <out>/m14_10b_checkpoint.jsonl."""
    file = property(lambda s: os.path.join(s.out, P + "checkpoint.jsonl"), lambda s, v: None)


# ----------------------------------------------------------------------------- recorders around m14_10 score_run
REC = {"rows": None, "alarms": []}
_run_rows, _make_alarms = M5.run_rows, M6.make_alarms  # the m14_10 versions (level series, WSR grid)


def run_rows_rec(*a, **k):
    REC["rows"] = _run_rows(*a, **k)
    return REC["rows"]


def make_alarms_rec(spec, noiseless=()):
    f = _make_alarms(spec, noiseless)

    def g(s, r72b):
        a = f(s, r72b)
        REC["alarms"].append((s, a))
        return a
    return g


M5.run_rows, M6.make_alarms = run_rows_rec, make_alarms_rec


def score_hourly(t, o, ctx, models, lv, spec):
    """m14_10 score_run of one level (counts for G1) and the per-hour table: probability of every model and the alarm
    state at the hour-end bin of every detector, per series (as m14_8 score_run8(hourly=True))."""
    REC["alarms"] = []
    c, _ = M7.score_run(t, o, {**ctx, "level": lv}, models, spec, noiseless=False, rows=False)
    _, _, cells, _, mask, _ = REC["rows"]
    n = len(o)
    b = BPH * np.arange(n) + BPH - 1
    hr = []
    for s, a in REC["alarms"]:
        h = pd.DataFrame({"run": t["name"], "mode": s["mode"], "node_k": s["k"], "hour": np.arange(n)})
        for m, v in s["p"].items():
            h[f"p_{m}"] = v.astype(np.float32)
        for d, x in a.items():
            h[f"a_{d}"] = x[b]
        hr.append(h)
    return c, pd.concat(hr, ignore_index=True), cells, mask


def g1_equal(name, lv, c):
    ref = pd.read_parquet(os.path.join(M10.OUT, "score", "CONFIRM", f"{name}_{lv}.parquet"))
    try:
        pd.testing.assert_frame_equal(ref, c, check_exact=True)
        return True
    except AssertionError:
        return False


def models_g2():
    models = M10.Models()  # stops on a SHA256 that differs from the m14_10 / m14_7 manifests
    names = models.check_names()
    set_gate("G2_MODELS", all(names.values()), {"sha256_equal_manifests": True, "feature_names_equal": names,
                                                "n_features": {n: len(c) for n, c in models.cols.items()}})
    return models


# ----------------------------------------------------------------------------- dev: G1 on two CONFIRM runs
def stage_dev():
    log("dev start (G2 models, G1 on the first two CONFIRM runs; nothing saved)")
    models, sel = models_g2(), M10.read_json("selected.json")
    specs, ctx, rs = {lv: M10.confirm_spec(lv, sel) for lv in LEVELS}, M7.context7(), M7.runs_of("CONFIRM").iloc[:G1_RUNS]
    obs, rep = M7.obs_of("CONFIRM", list(rs["name"])), {}
    for t in rs.to_dict("records"):
        for lv in LEVELS:
            c, h, cells, mask = score_hourly(t, obs[t["name"]], ctx, models, lv, specs[lv])
            rep[f"{t['name']}_{lv}"] = {"counts_equal": g1_equal(t["name"], lv, c), "hourly_rows": len(h)}
    set_gate("G1_REPRODUCE_DEV", all(v["counts_equal"] for v in rep.values()), rep)
    log("dev done")


# ----------------------------------------------------------------------------- confirm
def stage_confirm():
    sel, rs = M10.read_json("selected.json"), M7.runs_of("CONFIRM")
    lock = {os.path.basename(p): sha_lf(p) for p in CODE} | {"addendum": sha_lf(ADD)}
    lock |= {p.replace("\\", "/"): sha256(p) for p in [M10.path("selected.json"), *M10.model_files(),
                                                       *M10.m7_inputs("CONFIRM")]}
    cp = Checkpoint(OUT, "confirm", lock, len(rs))
    if cp.finished:
        raise SystemExit("confirm is already done: one official run")
    models = models_g2()
    specs, ctx, obs = {lv: M10.confirm_spec(lv, sel) for lv in LEVELS}, M7.context7(), M7.obs_of("CONFIRM")
    for t in rs.to_dict("records"):
        if cp.done(t["name"]):
            continue
        files, lab = {}, None
        for lv in LEVELS:
            c, h, cells, mask = score_hourly(t, obs[t["name"]], ctx, models, lv, specs[lv])
            if not g1_equal(t["name"], lv, c):
                set_gate("G1_REPRODUCE", False, {"run": t["name"], "level": lv})
            files[f"score/CONFIRM/{t['name']}_{lv}_hourly.parquet"] = lambda p, h=h: h.to_parquet(p, index=False)
            if lab is None:  # labels depend on the truth only: the same at every level
                lab = M8.sample_labels(cells, mask)
        files[f"score/CONFIRM/{t['name']}_labels.parquet"] = lambda p, lab=lab: lab.to_parquet(p, index=False)
        cp.save(t["name"], files, g1_equal=True)  # a mismatch stopped above
    cp.require_all()  # no summary before every CONFIRM run is scored
    set_gate("G1_REPRODUCE", all(u.get("g1_equal") for u in cp.units.values()),
             {"n_runs": len(cp.units), "levels": list(LEVELS), "compared": "whole m14_10 score file, exact"})
    del obs, models  # free the forests before the summaries (D10)
    summaries(rs, specs)
    cp.stage_done()
    log("confirm done")


# ----------------------------------------------------------------------------- summaries
def prf(a, wp, wn):
    """Precision, recall, F1 of the alarm state a (bool per series-hour) with wp / wn cells of y = 1 / 0 per row."""
    tp, fp, fn = int(wp[a].sum()), int(wn[a].sum()), int(wp[~a].sum())
    pr = tp / (tp + fp) if tp + fp else np.nan
    rc = tp / (tp + fn) if tp + fn else np.nan
    return {"precision": pr, "recall": rc, "F1": 2 * pr * rc / (pr + rc) if pr + rc > 0 else np.nan, "tp": tp, "fp": fp,
            "fn": fn}


def level_hourly(rs, lv, H):
    """Hourly table of a level at horizon H with the per-hour labels (every series of a run has the same labels). Only
    rows with a sample at H are kept: a zero-weight row changes no count, and auc_ap drops it (D10, memory)."""
    hs, wp, wn = [], f"npos_{H}", f"nneg_{H}"
    for t in rs.to_dict("records"):
        p = os.path.join(OUT, "score", "CONFIRM", t["name"])
        lab = pd.read_parquet(p + "_labels.parquet", columns=["hour", wp, wn])  # no run column: D9
        hs.append(pd.read_parquet(f"{p}_{lv}_hourly.parquet").merge(lab[(lab[wp] + lab[wn]) > 0], on="hour"))
    return pd.concat(hs, ignore_index=True)


def sample_table(rs, specs):
    """Addendum: AUROC, PR-AUC of every model probability (auc_ap of m14_8); precision, recall, F1 of every detector."""
    rows = []
    for lv in LEVELS:
        for H in H_SAMPLE:
            h = level_hourly(rs, lv, H)
            wp, wn = h[f"npos_{H}"].to_numpy(np.int64), h[f"nneg_{H}"].to_numpy(np.int64)
            base = {"sensor_level": lv, "H_h": H, "n_samples": int((wp + wn).sum()), "n_positive": int(wp.sum()),
                    "prevalence": float(wp.sum() / (wp + wn).sum())}
            for col in [c for c in h.columns if c.startswith("p_")]:
                auc, ap, nn = M8.auc_ap(h[col].to_numpy(), wp, wn)
                rows.append({**base, "kind": "score", "name": col[2:], "AUROC": auc, "PR_AUC": ap, "n_nan_score": nn})
            for d in [WSR, *specs[lv]]:
                rows.append({**base, "kind": "alarm", "name": d, **prf(h[f"a_{d}"].to_numpy(bool), wp, wn)})
            del h, wp, wn
    return pd.DataFrame(rows)


def summaries(rs, specs):
    write_csv(sample_table(rs, specs), "sample_table.csv")
    dets = list(dict.fromkeys(d for lv in LEVELS for d in [WSR, *specs[lv]]))
    M8.OUT = M10.OUT  # stable_false reads <OUT>/score/CONFIRM/<name>.parquet: the m14_10 files <run>_<level>
    sf = M8.stable_false(pd.concat([rs.assign(name=rs["name"] + f"_{lv}") for lv in LEVELS]), dets)
    write_csv(sf.rename(columns={"mode": "sensor_level"}), "stable_false.csv")
    ev = pd.read_csv(M10.path("main_table.csv"))
    ev = ev[["sensor_level", "detector", "role", "tau", "D", "E_12", "lead_median_h", "FA", "H", "n_episode_nodes"]]
    write_csv(ev.merge(sf.rename(columns={"mode": "sensor_level", "share_with_false": "stable_false_share"})[
        ["sensor_level", "detector", "stable_false_share"]], on=["sensor_level", "detector"], how="left"), "event_table.csv")
    log("summaries written")


# ----------------------------------------------------------------------------- report
LABEL_LV = M10.LABEL_LV


def report_tables():
    vn, md = M6.vn, M6.md_table
    ev, st = pd.read_csv(path("event_table.csv")), pd.read_csv(path("sample_table.csv"))
    out = {}
    for lv in LEVELS:
        s = st[(st["sensor_level"] == lv) & (st["H_h"] == H_MAIN)]
        al, sc = s[s["kind"] == "alarm"].set_index("name"), s[s["kind"] == "score"].set_index("name")
        prev = s["prevalence"].iloc[0]
        rows = []
        for r in ev[ev["sensor_level"] == lv].to_dict("records"):
            d, m = r["detector"], None if r["detector"].startswith("WSR_") else r["detector"]
            a = al.loc[d]
            rows.append([r["role"] if r["role"] != d else d, vn(r["D"], 3), vn(r["E_12"], 3), vn(r["lead_median_h"], 1),
                         vn(r["FA"]), vn(100 * r["stable_false_share"], 1) + " %", vn(a["precision"], 4),
                         vn(a["recall"], 3), vn(a["F1"], 4), "n/a" if m is None else vn(sc.loc[m, "AUROC"], 3),
                         "n/a" if m is None else vn(sc.loc[m, "PR_AUC"], 4)])
        n_s = f"{int(s['n_samples'].iloc[0]):,}".replace(",", " ")
        out[f"table1_{lv}"] = (f"{LABEL_LV[lv]}: {n_s} mẫu, tỷ lệ dương (H = 12 h) "
                               f"{vn(100 * prev, 3)} %\n\n" + md(
            ["Bộ báo", "Event Recall (D)", "E_12", "Lead trung vị, h", "FA / 30 ngày", "Nút-mùa ổn định bị báo nhầm",
             "Precision", "Recall", "F1", "AUROC", "PR-AUC"], rows))
    out["table2_all_H"] = md(["Mức", "H, h", "Tỷ lệ dương", "Bộ báo", "Precision", "Recall", "F1", "AUROC", "PR-AUC"], [
        [r["sensor_level"], r["H_h"], vn(100 * r["prevalence"], 3) + " %", r["name"],
         *((vn(r["precision"], 4), vn(r["recall"], 3), vn(r["F1"], 4), "", "") if r["kind"] == "alarm" else
           ("", "", "", vn(r["AUROC"], 3), vn(r["PR_AUC"], 4)))] for r in st.to_dict("records")])
    return out


def stage_report():
    log("report start")
    rc, msg = M2.run_pytest("tests/temporal")
    d = read_json("gate_result.json")
    d["gates"]["G3_PYTEST"] = {"gate_id": "G3_PYTEST", "status": "PASS" if rc == 0 else "FAIL",
                               "observed": {"returncode": rc, "summary": msg}}
    d["overall_status"] = "PASS" if all(g["status"] == "PASS" for g in d["gates"].values()) else "FAIL"
    d["addendum_commit"] = M5.git("log", "-1", "--format=%h", "--", ADD)
    d["deviations_commit"] = M5.git("log", "-1", "--format=%h", "--", DEV) or "uncommitted"
    d["statement"] = STATEMENT
    write_json("gate_result.json", d)
    write_json("environment.json", {
        "python": sys.version, "platform": platform.platform(), "packages": {p: metadata.version(p) for p in (
            "numpy", "pandas", "scikit-learn", "pyarrow", "joblib")}, "git_head": M5.git("rev-parse", "HEAD"),
        "addendum_sha256_lf": sha_lf(ADD)})
    M1.write_text(path("report_tables.md"), "\n\n".join(f"## {k}\n\n{x}" for k, x in report_tables().items()) + "\n")
    log(f"report done: G3_PYTEST {'PASS' if rc == 0 else 'FAIL'} ({msg}); overall {d['overall_status']}")


def stage_mirror():
    for n in ("report.md", "gate_result.json"):
        if not os.path.exists(path(n)):
            raise SystemExit(f"missing: {n}")
    dst = "artifacts/results/m14_10b"
    os.makedirs(dst, exist_ok=True)
    files = [f for f in sorted(os.listdir(OUT)) if os.path.isfile(os.path.join(OUT, f))]
    big = [f for f in files if f.endswith(".parquet") or os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]
    for f in files:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    M1.write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "hash_only": big, "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes": os.path.getsize(
            os.path.join(OUT, f))} for f in files}}, indent=2) + "\n")
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(path("report.md"), os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files) - len(big)} files to {dst}; hash only {big}")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["dev", "confirm", "report", "mirror"])
    a_ = ap.parse_args()
    set_out(OUT)
    {"dev": stage_dev, "confirm": stage_confirm, "report": stage_report, "mirror": stage_mirror}[a_.stage]()
