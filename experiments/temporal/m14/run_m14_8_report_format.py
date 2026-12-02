"""m14_8: the m14_7 results in the supervisor's table format, one-variable rules chosen like the AI, and a high AI level.

Plan: artifacts/decisions/m14_8_plan.md; deviations: artifacts/decisions/m14_8_deviations.md. No model is trained, no
feature added, the tau of H7/R7 (early level = Q14_7a) and WSR (kappa 1, r 80) are unchanged. Imported, not copied:
m14_7 (context7, obs_of, runs_of, Models7, Strata7, Restored, Checkpoint, lead_boot, model_files) and through it m14_6
(make_alarms, Scorer6, metrics, lead_tables, pick, ci) and m14_5 (run_rows, run_rain, causality_check). New: the rules
as pseudo-models (the variable at the hour end goes through M6.make_alarms and M6.Scorer6 like an AI probability), 6 h
rain, per-sample labels, the high level, Q14_8a.
Provenance: HYDRUS SIMULATED; node series SIMULATED_SENSOR (noise ranges THIRD_PARTY_SENSOR); IMERG
HISTORICAL_REMOTE_SENSING; AI probabilities are model output. The truth is FS < 1 of a model, not a real landslide.
Experimental prototype; no operational claim.

Stages (repo root, in this order; a stopped stage goes on with the same command):
    python experiments/temporal/m14/run_m14_8_report_format.py select | confirm | pytest | report | mirror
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
_spec = importlib.util.spec_from_file_location("run_m14_7_hourly_rain", os.path.join(HERE, "run_m14_7_hourly_rain.py"))
M7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M7)  # M7.OUT stays results/m14_7: read only
M6, M5, M3, M2, M1 = M7.M6, M7.M5, M7.M3, M7.M2, M7.M1
sha256, jdump, log = M5.sha256, M5.jdump, M5.log

OUT, P = "results/m14_8", "m14_8_"
PLAN, DEV = "artifacts/decisions/m14_8_plan.md", "artifacts/decisions/m14_8_deviations.md"
CODE = [os.path.abspath(__file__), *M7.CODE]
WSR, TOL, CELL, COUNTS, BPH, K_NODES = M7.WSR, M7.TOL, M7.CELL, M7.COUNTS, M7.BPH, M7.K_NODES
# plan section 2
AI = ("H7", "R7")
RULES = {"RAIN6": "rain_6h", "RAIN24": "rain_24h", "RAIN72": "rain_72h", "M60": "x_60"}
Q_GRID = 1 - np.geomspace(0.5, 1e-5, 60)
# plan sections 3, 4
H_SAMPLE, H_MAIN = (6, 12, 24), 12
CI = M7.CI_BRANCH  # 97.5 %: percentiles 1.25, 98.75
DFA_MAX = 0.10
M7_DETS = [WSR, "H7", "R7"]  # G1
STATEMENT = M7.STATEMENT + " Prototype thử nghiệm, không tuyên bố vận hành."


# ----------------------------------------------------------------------------- files, log, gates, checkpoint
def setup():
    os.makedirs(OUT, exist_ok=True)
    M5.SEQ.update(n=None, path=path("run_log.txt"))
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


def gates():
    return read_json("gate_result.json")["gates"] if os.path.exists(path("gate_result.json")) else {}


def set_gate(gid, ok, observed):
    d = {"task": "m14_8", "gates": gates()}
    d["gates"][gid] = {"gate_id": gid, "status": "PASS" if ok else "FAIL", "observed": observed}
    write_json("gate_result.json", d)
    log(f"{gid} {'PASS' if ok else 'FAIL'}: {jdump(observed)[:1500]}")
    if not ok:
        raise SystemExit(f"{gid} FAIL: stop, record a deviation, commit, report")


def require_gates(*gids):
    bad = [x for x in gids if gates().get(x, {}).get("status") != "PASS"]
    if bad:
        raise SystemExit(f"gates not PASS: {bad}")


class Checkpoint8(M7.Checkpoint):
    """M7.Checkpoint with its file in results/m14_8 (M7 builds the name from its own prefix)."""
    file = property(lambda s: path("checkpoint.jsonl"), lambda s, v: None)


def open_stage(stage, total, inputs=()):
    lock = {os.path.basename(p): M7.sha_lf(p) for p in CODE}
    lock["plan"] = M7.sha_lf(PLAN)
    lock |= {p.replace("\\", "/"): sha256(p) for p in inputs}
    cp = Checkpoint8(OUT, stage, lock, total)
    if cp.finished:
        raise SystemExit(f"{stage} is already done: one official run")
    return cp


# ----------------------------------------------------------------------------- rules, labels (plan sections 2, 3)
def rain_sum(rain_h, n_h):
    """Rain of the n_h hours up to and including hour k (the rain_24h form of M5.node_features), float32."""
    cs = np.r_[0.0, np.cumsum(rain_h)]
    k = np.arange(len(rain_h))
    return (cs[k + 1] - cs[np.maximum(0, k + 1 - n_h)]).astype(np.float32)


def predict8(models, F, names):
    """AI probabilities (Models7) and, for a rule, the value of its variable at the hour end (the pseudo-model)."""
    p = models.predict(F, [n for n in names if n not in RULES]) if models is not None else {}
    return p | {n: F[RULES[n]].to_numpy(np.float64) for n in names if n in RULES}


def episode_spans(fs, mask):
    """[start, end] hours of the danger episodes of M3.danger_starts (same crossings and 24 h merge rule)."""
    k = M2.crossings(fs, mask)
    below = fs < 1.0
    ends = np.flatnonzero(below & ~np.r_[below[1:], False])
    spans = []
    for s in k:
        e = int(ends[np.searchsorted(ends, s)])
        if spans and s - spans[-1][1] - 1 < M3.MERGE_H:
            spans[-1][1] = max(spans[-1][1], e)
            continue
        spans.append([int(s), e])
    return spans


def sample_labels(cells, mask, horizons=H_SAMPLE):
    """Per hour k: number of cells with y_H = 1 (a danger start in (k, k + H]) and y_H = 0, over the samples kept: hours
    in the analysis mask with k + H <= the last mask hour, outside every [start, end] episode of that cell."""
    mask = np.asarray(mask, bool)
    n, k = len(mask), np.arange(len(mask))
    last = np.flatnonzero(mask).max()
    out = {"hour": k}
    inep = []
    for c in cells:
        x = np.zeros(n, bool)
        sp = episode_spans(c["fs"], mask)
        assert [s for s, _ in sp] == np.asarray(c["k"]).tolist()
        for s, e in sp:
            x[s:e + 1] = True
        inep.append(x)
    for H in horizons:
        keep = mask & (k + H <= last)
        pos, neg = np.zeros(n, np.int16), np.zeros(n, np.int16)
        for c, x in zip(cells, inep):
            s = np.sort(c["k"])
            y = (np.searchsorted(s, k + H, "right") - np.searchsorted(s, k, "right")) > 0
            pos += keep & ~x & y
            neg += keep & ~x & ~y
        out[f"npos_{H}"], out[f"nneg_{H}"] = pos, neg
    return pd.DataFrame(out)


# ----------------------------------------------------------------------------- scoring of one run
def score_run8(t, o, ctx, models, spec, noiseless=True, rows=True, hourly=False):
    """M7.score_run with rules among the detectors and, with hourly=True, the per-hour table (scores, rule variables,
    alarm state at the hour-end bin of every detector) and the per-hour labels."""
    dets = [WSR, *spec]
    alarms = M6.make_alarms({d: (m, tau, 0) for d, (m, tau) in spec.items()}, noiseless=set(spec))
    nodes, _, cells, local, mask, r72 = M5.run_rows(t, o, ctx, K_NODES, noiseless=noiseless)
    n = len(o)
    rain_h, _ = M5.run_rain(t, n, ctx)
    r6 = rain_sum(rain_h, 6)
    for s in nodes:
        assert len(s["F"]) == n
        s["F"]["rain_6h"] = r6
    ts, r72b = M2.season_axis(t["year"], n)[0], np.repeat(r72, BPH)
    p = predict8(models, pd.concat([s["F"] for s in nodes], ignore_index=True), sorted({m for m, _ in spec.values()}))
    keys = pd.DataFrame([c["key"] for c in cells], columns=CELL)
    b = BPH * np.arange(n) + BPH - 1
    out, ep, hr = [], [], []
    for j, s in enumerate(nodes):
        s["p"] = {m: v[j * n:(j + 1) * n] for m, v in p.items()}
        a = alarms(s, r72b)
        sc = M6.Scorer6(dets, keep_rows=rows)
        sc.score(t, s, a, cells, ts, local, mask)
        A, on = sc.A[(t["name"], s["mode"])], sc.on[(t["name"], s["mode"])]
        d = keys.loc[keys.index.repeat(len(dets))].reset_index(drop=True)
        d.insert(0, "mode", s["mode"])
        d.insert(1, "node_k", s["k"])
        d["detector"] = dets * len(cells)
        d[COUNTS] = A.reshape(-1, len(COUNTS))
        d["on_bins"] = np.tile(on, len(cells))
        out.append(d)
        ep += sc.rows
        if hourly:
            h = pd.DataFrame({"run": t["name"], "mode": s["mode"], "node_k": s["k"], "hour": np.arange(n)})
            for m in AI:
                if m in s["p"]:
                    h[f"p_{m}"] = s["p"][m].astype(np.float32)
            for r, col in RULES.items():
                h[r] = s["F"][col].to_numpy()
            for dd in dets:
                h[f"a_{dd}"] = a[dd][b]
            hr.append(h)
    counts, eps = pd.concat(out, ignore_index=True), pd.DataFrame(ep, columns=M5.EP_COLS)
    if not hourly:
        return counts, eps, None, None
    return counts, eps, pd.concat(hr, ignore_index=True), sample_labels(cells, mask).assign(run=t["name"])


def restore8(split, dets, with_ep):
    def frames():
        for t in M7.runs_of(split).to_dict("records"):
            p = os.path.join(OUT, "score", split, t["name"])
            yield t, pd.read_parquet(p + ".parquet"), pd.read_parquet(p + "_ep.parquet") if with_ep else None
    return M7.Restored(frames(), dets)


def save_unit(cp, split, name, frames, **extra):
    rel = f"score/{split}/{name}"
    cp.save(name, {f"{rel}{suf}.parquet": (lambda p, df=df: df.to_parquet(p, index=False))
                   for suf, df in frames.items() if df is not None}, **extra)


# ----------------------------------------------------------------------------- select (plan section 2)
def theta_grid():
    """60 quantiles q = 1 - geomspace(0.5, 1e-5, 60) of each rule variable on the m14_7 TRAIN table (measured, every
    node, NaN left out). rain_6h from the same hourly rain as rain_24h, checked against rain_1h and rain_24h."""
    tab = pd.read_parquet(M7.path("train_table.parquet"), columns=["site", "year", "hour", *[c for c in RULES.values()
                                                                                             if c != "rain_6h"],
                                                                     "rain_1h"])
    d = pd.read_parquet(M7.path("rain_hourly.parquet"), columns=["site", "year", "hour", "rain_mm"])
    hourly = {k: g.sort_values("hour")["rain_mm"].to_numpy() for k, g in d.groupby(["site", "year"])}
    r6, ok1, ok24 = np.full(len(tab), np.nan, np.float32), True, True
    for (s, y), idx in tab.groupby(["site", "year"]).indices.items():
        h, k = hourly[(s, int(y))], tab["hour"].to_numpy()[idx]
        r6[idx] = rain_sum(h, 6)[k]
        ok1 &= np.array_equal(tab["rain_1h"].to_numpy()[idx], h[k].astype(np.float32))
        ok24 &= np.array_equal(tab["rain_24h"].to_numpy()[idx], rain_sum(h, 24)[k])
    tab["rain_6h"] = r6
    out = {}
    for r, col in RULES.items():
        v = tab[col].to_numpy(np.float64)
        out[r] = {"variable": col, "n": int(len(v)), "n_nan": int(np.isnan(v).sum()),
                  "theta": np.nanquantile(v, Q_GRID).tolist()}
    return out, {"rain_1h_equal": bool(ok1), "rain_24h_equal": bool(ok24), "rows": len(tab)}


def pick_rule(rows):
    """B*: highest SELECT E_12 among the rules with a candidate; ties -> higher D, then the order of RULES."""
    ok = {r: v for r, v in rows.items() if v != "NO_CANDIDATE"}
    if not ok:
        return None
    top = max(v["E_12"] for v in ok.values())
    tie = [r for r, v in ok.items() if v["E_12"] >= top - TOL]
    d = max(ok[r]["D"] for r in tie)
    return next(r for r in tie if ok[r]["D"] >= d - TOL)


def pick_high(g7, n, tau_i_s, fa_ref, h_ref):
    """High level (plan section 2): m14_7 SELECT grid, FA <= FA_WSR / 2, H <= H_WSR + 2, tau >= tau_S; max D, ties ->
    larger tau."""
    c = g7[(g7["model"] == n) & (g7["FA"] <= fa_ref / 2 + TOL) & (g7["H"] <= h_ref + TOL) & (g7["tau_i"] >= tau_i_s)]
    if c.empty:
        return "NO_CANDIDATE"
    r = c[c["D"] >= c["D"].max() - TOL].sort_values("tau", ascending=False).iloc[0]
    return {"tau_i": int(r["tau_i"]), "tau": float(r["tau"]), **{k: float(r[k]) for k in ("E_12", "D", "FA", "H")}}


def stage_select():
    sel7 = M7.read_json("selected.json")
    rs = M7.runs_of("SELECT")
    cp = open_stage("select", len(rs) + 1, [M7.path(f) for f in ("train_table.parquet", "rain_hourly.parquet",
                                                             "hydrus_obs_select.parquet", "run_status.csv",
                                                             "selected.json", "select_grid.csv")])
    if not cp.done("theta"):
        th, chk = theta_grid()
        if not (chk["rain_1h_equal"] and chk["rain_24h_equal"]):
            raise SystemExit(f"rain_6h source differs from the TRAIN rain columns: {chk}")
        cp.save("theta", {P + "theta_grid.json": lambda p: M1.write_text(p, jdump({"q": Q_GRID.tolist(), "rules": th,
                                                                                    "check": chk}, indent=2) + "\n")})
    th = read_json("theta_grid.json")["rules"]
    spec = {f"{r}_t{i:02d}": (r, float(v["theta"][i])) for r, v in th.items() for i in range(len(Q_GRID))}
    ctx, obs = M7.context7(), M7.obs_of("SELECT")
    for t in rs.to_dict("records"):
        if not cp.done(t["name"]):
            c, *_ = score_run8(t, obs[t["name"]], ctx, None, spec, noiseless=False, rows=False)
            save_unit(cp, "SELECT", t["name"], {"": c})
    cp.require_all()
    sc = restore8("SELECT", [WSR, *spec], False)
    st = M7.Strata7(sc, rs, "measured")
    tab = pd.DataFrame({"detector": st.dets, **M6.metrics(st.point())})
    w = tab.iloc[0]
    same = {m: abs(float(w[m]) - sel7["wsr_select"][m]) <= 1e-12 for m in ("E_12", "D", "FA", "H")}
    set_gate("G1_SELECT_WSR", all(same.values()), {"equal_to_m14_7_wsr_select": same})
    tab = tab.iloc[1:].reset_index(drop=True)
    tab["model"], tab["tau_i"], tab["h"] = tab["detector"].str[:-4], tab["detector"].str[-2:].astype(int), 0
    tab["tau"] = [spec[d][1] for d in tab["detector"]]
    fa_ref, h_ref = sel7["fa_ref"], sel7["h_ref"]
    tab["eligible"] = (tab["FA"] <= fa_ref + TOL) & (tab["H"] <= h_ref + TOL)
    write_csv(tab, "select_rules_grid.csv")
    el = tab[tab["eligible"]]
    rules = {r: M6.pick(el[el["model"] == r]) or "NO_CANDIDATE" for r in RULES}
    best = pick_rule(rules)
    g7 = pd.read_csv(M7.path("select_grid.csv"))
    high = {n: pick_high(g7, n, sel7["Q14_7a"][n]["tau_i"], fa_ref, h_ref) for n in AI}
    seq = log("writing m14_8_selected.json")
    with open(path("selected.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(jdump({"seq": seq, "fa_ref": fa_ref, "h_ref": h_ref, "rules": rules, "best_rule": best,
                       "early": {n: sel7["Q14_7a"][n] for n in AI}, "high": high,
                       "rule_a": "FA <= FA_WSR, H <= H_WSR + 2 h / 30 d, max E_12, ties -> larger theta (m14_7 rule a)",
                       "best_rule_rule": "max SELECT E_12 among rules with a candidate; ties -> higher D",
                       "high_rule": "FA <= FA_WSR / 2, H <= H_WSR + 2 h / 30 d, tau >= tau_S, max D, ties -> larger tau"},
                      indent=2) + "\n")
        f.flush()
        os.fsync(f.fileno())
    log(f"m14_8_selected.json written (seq {seq}): rules {jdump(rules)}; B* {best}; high {jdump(high)}")
    cp.stage_done()
    log("select done")


# ----------------------------------------------------------------------------- confirm (plan sections 1, 3, 5)
def confirm_spec8(sel):
    """{detector: (model, tau)}: H7, R7 early (Q14_7a), H7C, R7C high, the rules with a candidate."""
    spec = {n: (n, sel["early"][n]["tau"]) for n in AI if sel["early"][n] != "NO_CANDIDATE"}
    spec |= {f"{n}C": (n, v["tau"]) for n, v in sel["high"].items() if v != "NO_CANDIDATE"}
    return spec | {r: (r, v["tau"]) for r, v in sel["rules"].items() if v != "NO_CANDIDATE"}


def g1_equal(name, c):
    ref = pd.read_parquet(os.path.join(M7.OUT, "score", "CONFIRM", name + ".parquet"))
    cols = ["mode", "node_k", *CELL, "detector", *COUNTS, "on_bins"]
    a = ref.loc[ref["detector"].isin(M7_DETS), cols].reset_index(drop=True)
    b = c.loc[c["detector"].isin(M7_DETS), cols].reset_index(drop=True)
    try:
        pd.testing.assert_frame_equal(a, b, check_dtype=False, check_exact=True)
        return True
    except AssertionError:
        return False


def causality8(items, ctx):
    """G4: M5.causality_check (the 21 features) and the same check for the 6 h rain (rain after k set to NaN)."""
    out = M5.causality_check(items, ctx)
    rng, bad, n_cmp = np.random.default_rng(M6.BOOT_SEED), [], 0
    for t, o, s in items:
        rh, _ = M5.run_rain(t, len(o), ctx)
        r6 = rain_sum(rh, 6)
        for k in sorted(rng.choice(np.arange(len(o)), 20, replace=False)):
            rh2 = rh.astype(float).copy()
            rh2[k + 1:] = np.nan
            n_cmp += 1
            if rain_sum(rh2, 6)[k] != r6[k]:
                bad.append((t["name"], s["k"], int(k)))
    return {"features": out, "rain_6h": {"n_hours_checked": n_cmp, "n_changed": len(bad), "changed": bad[:10]}}


def stage_confirm():
    sel = read_json("selected.json")
    rs = M7.runs_of("CONFIRM")
    cp = open_stage("confirm", len(rs), [path("selected.json"), *M7.model_files(), M7.path("rain_hourly.parquet"),
                                         M7.path("hydrus_obs_confirm.parquet"), M7.path("run_status.csv")])
    models = M7.Models7(h5=False)  # stops on a model SHA256 that differs from the m14_7 manifest
    if "G2_MODELS" not in gates():
        names = models.check_names()
        man = M7.read_json("model_manifest.json")["models"]
        set_gate("G2_MODELS", all(names.values()), {"sha256_equal_manifest": True, "names_equal_21": names,
                                                    "files": [f["path"] for v in man.values() for f in v["files"]]})
    ctx, obs = M7.context7(), M7.obs_of("CONFIRM")
    if "G4_CAUSAL" not in gates():
        items = []
        for j in sorted(np.random.default_rng(M6.BOOT_SEED).choice(len(rs) * K_NODES, 3, replace=False)):
            t = rs.iloc[j // K_NODES].to_dict()
            s = [x for x in M5.node_series(t, obs[t["name"]], ctx, noiseless=False) if x["k"] == j % K_NODES][0]
            items.append((t, obs[t["name"]], s))
        c = causality8(items, ctx)
        set_gate("G4_CAUSAL", c["features"]["n_changed"] == 0 and c["rain_6h"]["n_changed"] == 0,
                 {**c, "nodes": [(t["name"], s["k"]) for t, _, s in items]})
    if "G3_SELECTED_BEFORE_CONFIRM" not in gates():
        s_c = log("CONFIRM score build start (rules, high level)")
        set_gate("G3_SELECTED_BEFORE_CONFIRM", sel["seq"] < s_c, {"selected_seq": sel["seq"], "confirm_build_seq": s_c})
    require_gates("G2_MODELS", "G4_CAUSAL", "G3_SELECTED_BEFORE_CONFIRM")
    spec = confirm_spec8(sel)
    for t in rs.to_dict("records"):
        if cp.done(t["name"]):
            continue
        c, ep, hr, lab = score_run8(t, obs[t["name"]], ctx, models, spec, hourly=True)
        if not g1_equal(t["name"], c):
            set_gate("G1_REPRODUCE", False, {"run": t["name"], "detectors": M7_DETS})
        save_unit(cp, "CONFIRM", t["name"], {"": c, "_ep": ep, "_hourly": hr, "_labels": lab}, g1_equal=True)
    cp.require_all()  # no summary before every CONFIRM run is scored
    set_gate("G1_REPRODUCE", all(u.get("g1_equal") for u in cp.units.values()),
             {"n_runs": len(cp.units), "detectors": M7_DETS, "compared": ["mode", "node_k", *CELL, *COUNTS, "on_bins"]})
    summaries(rs, spec, sel)
    cp.stage_done()
    log("confirm done")


# ----------------------------------------------------------------------------- summaries (plan sections 3, 4)
def event_table(sc, rs, mode, boot):
    st = M7.Strata7(sc, rs, mode)
    S = st.point()
    pt = M6.metrics(S)
    HR, HC = M6.lead_tables(sc.ep, st, mode)
    br = bc = None
    if boot:
        Br, ir = st.boot_runs()
        br = M6.metrics(Br)
        del Br
        Bc, ic = st.boot_cells()
        bc = M6.metrics(Bc)
        del Bc
        pt["lead_median_h"], br["lead_median_h"], bc["lead_median_h"] = M7.lead_boot(HR, HC, ir, ic)
    else:
        pt["lead_median_h"] = M6.hist_median(HR.sum((1, 2)))
    rows = []
    for i, d in enumerate(st.dets):
        e = sc.ep[(sc.ep["mode"] == mode) & (sc.ep["detector"] == d) & sc.ep["detected"].astype(bool)]["lead_h"]
        r = {"mode": mode, "detector": d, "n_cells": len(st.cells), "n_episode_nodes": int(S[:, i, M6.F_EP].sum()),
             "n_detected": int(S[:, i, M6.F_DET].sum()), "n_early12": int(S[:, i, M6.F_E12].sum()),
             "lead_p10_h": float(e.astype(float).quantile(0.1)), "lead_p90_h": float(e.astype(float).quantile(0.9)),
             **{m: float(pt[m][i]) for m in M6.METRICS}}
        for m in M6.METRICS if boot else ():
            for nm, b in (("run", br), ("cell", bc)):
                r[f"{m}_ci_{nm}_low"], r[f"{m}_ci_{nm}_high"] = M6.ci(b[m][:, i], CI)
        rows.append(r)
    return pd.DataFrame(rows), st.dets, pt, br, bc


def stable_false(rs, dets):
    """(run, cell, node) with no FS < 1 episode: share with >= 1 false alarm, per series kind and detector."""
    parts = []
    for t in rs.to_dict("records"):
        c = pd.read_parquet(os.path.join(OUT, "score", "CONFIRM", t["name"] + ".parquet"),
                            columns=["mode", "detector", "n_ep", "n_false"])
        parts.append(c[c["n_ep"] == 0])
    c = pd.concat(parts, ignore_index=True)
    g = c.assign(hit=c["n_false"] >= 1).groupby(["mode", "detector"], sort=False)["hit"]
    out = pd.DataFrame({"n_stable_node_cells": g.size(), "n_with_false": g.sum()}).reset_index()
    out["share_with_false"] = out["n_with_false"] / out["n_stable_node_cells"]
    out["detector"] = pd.Categorical(out["detector"], dets)
    return out.sort_values(["mode", "detector"]).assign(detector=lambda x: x["detector"].astype(str))


def auc_ap(s, wp, wn):
    """Weighted AUROC and average precision: every (run, node, hour) carries wp cells with y = 1 and wn with y = 0
    (the score does not depend on the cell). NaN scores rank lowest."""
    from sklearn.metrics import average_precision_score, roc_auc_score
    s = np.asarray(s, np.float64)
    nan = np.isnan(s)
    s = np.where(nan, np.nanmin(s) - 1.0, s)
    y = np.r_[np.ones(len(s)), np.zeros(len(s))]
    w = np.r_[wp, wn].astype(np.float64)
    m = w > 0
    ss = np.r_[s, s][m]
    return (float(roc_auc_score(y[m], ss, sample_weight=w[m])), float(average_precision_score(y[m], ss, sample_weight=w[m])),
            int(nan[(wp + wn) > 0].sum()))


def sample_table(rs, dets):
    """Plan section 3: AUROC, PR-AUC of the continuous scores; precision, recall, F1 of every detector's alarm state at
    the hour-end bin. Samples (run, cell, node, hour) pooled exactly by weights (no histogram needed)."""
    rows = []
    for mode in ("measured", "noiseless"):
        hs = []
        for t in rs.to_dict("records"):
            p = os.path.join(OUT, "score", "CONFIRM", t["name"])
            h = pd.read_parquet(p + "_hourly.parquet", filters=[("mode", "==", mode)])
            hs.append(h.merge(pd.read_parquet(p + "_labels.parquet").drop(columns="run"), on="hour", how="left"))
        h = pd.concat(hs, ignore_index=True)
        del hs
        for H in H_SAMPLE:
            wp, wn = h[f"npos_{H}"].to_numpy(np.int64), h[f"nneg_{H}"].to_numpy(np.int64)
            base = {"mode": mode, "H_h": H, "n_samples": int((wp + wn).sum()), "n_positive": int(wp.sum()),
                    "prevalence": float(wp.sum() / (wp + wn).sum())}
            for col in ["p_H7", "p_R7", *RULES]:
                auc, ap, nn = auc_ap(h[col].to_numpy(), wp, wn)
                rows.append({**base, "kind": "score", "name": col, "AUROC": auc, "PR_AUC": ap, "n_nan_score": nn})
            for d in dets:
                a = h[f"a_{d}"].to_numpy(bool)
                tp, fp, fn = int(wp[a].sum()), int(wn[a].sum()), int(wp[~a].sum())
                pr = tp / (tp + fp) if tp + fp else np.nan
                rc = tp / (tp + fn) if tp + fn else np.nan
                rows.append({**base, "kind": "alarm", "name": d, "precision": pr, "recall": rc,
                             "F1": 2 * pr * rc / (pr + rc) if pr + rc > 0 else np.nan, "tp": tp, "fp": fp, "fn": fn})
        del h
    return pd.DataFrame(rows)


def summaries(rs, spec, sel):
    dets = [WSR, *spec]
    sc = restore8("CONFIRM", dets, True)
    ev, st_dets, pt, br, bc = event_table(sc, rs, "measured", True)
    ev_nl = event_table(sc, rs, "noiseless", False)[0]
    sf = stable_false(rs, dets)
    m = sf[sf["mode"] == "measured"].set_index("detector")["share_with_false"]
    ev["stable_false_share"] = ev["detector"].map(m)
    ev_nl["stable_false_share"] = ev_nl["detector"].map(sf[sf["mode"] == "noiseless"].set_index("detector")[
        "share_with_false"])
    write_csv(pd.concat([ev, ev_nl], ignore_index=True), "event_table.csv")
    write_csv(sf, "stable_false.csv")
    best = sel["best_rule"]
    rows, verdict = [], {}
    if best is None:
        verdict = {"label": "NO_RULE_CANDIDATE"}
    else:
        b = st_dets.index(best)
        for x in [WSR, *[d for d in ("H7", "R7", "H7C", "R7C") if d in spec]]:
            i = st_dets.index(x)
            r = {"detector": x, "vs": best}
            for k in ("E_12", "D", "FA", "H", "lead_median_h"):
                r[f"d_{k}"] = float(pt[k][i] - pt[k][b])
                for nm, bb in (("run", br), ("cell", bc)):
                    r[f"d_{k}_ci_{nm}_low"], r[f"d_{k}_ci_{nm}_high"] = M6.ci(bb[k][:, i] - bb[k][:, b], CI)
            rows.append(r)
            if x in (WSR, "H7", "R7"):
                ok = r["d_D_ci_run_low"] > 0 and r["d_FA"] <= DFA_MAX + TOL
                verdict[x] = {"label": "BEATS_RULES" if ok else "NOT_BETTER_THAN_RULES", "dD": r["d_D"],
                              "dD_ci_run": [r["d_D_ci_run_low"], r["d_D_ci_run_high"]], "dFA": r["d_FA"],
                              "conditions": {"dD_ci_run_low_gt_0": r["d_D_ci_run_low"] > 0,
                                             "dFA_le_0.10": r["d_FA"] <= DFA_MAX + TOL}}
    write_csv(pd.DataFrame(rows), "delta_rules.csv")
    write_csv(sample_table(rs, dets), "sample_table.csv")
    write_json("verdict.json", {"Q14_8a": verdict, "best_rule": best, "ci_percentiles": CI, "dFA_max": DFA_MAX,
                                "prediction": "WSR and R7-S BEATS_RULES; H7-S uncertain (plan section 4)",
                                "selected": {k: sel[k] for k in ("rules", "best_rule", "early", "high")},
                                "n_runs": len(rs), "n_cells_scored": int(ev["n_cells"].iloc[0]), "statement": STATEMENT})
    log(f"Q14_8a vs {best}: {jdump({k: v['label'] for k, v in verdict.items() if isinstance(v, dict)})}")


# ----------------------------------------------------------------------------- report, mirror
LABEL = {WSR: "WSR", "H7": "H7 sớm", "H7C": "H7 cao", "R7": "R7 sớm", "R7C": "R7 cao", "RAIN6": "Mưa 6 h",
         "RAIN24": "Mưa 24 h", "RAIN72": "Mưa 72 h", "M60": "Độ ẩm 60 cm"}
UNIT = {"RAIN6": "mm", "RAIN24": "mm", "RAIN72": "mm", "M60": "%"}


def report_text():
    vn, md = M6.vn, M6.md_table
    sel, v, g = read_json("selected.json"), read_json("verdict.json"), gates()
    v7 = M7.read_json("verdict.json")
    ev = pd.read_csv(path("event_table.csv"))
    sm = pd.read_csv(path("sample_table.csv"))
    dl = pd.read_csv(path("delta_rules.csv"))
    best = sel["best_rule"]
    E = ev[ev["mode"] == "measured"].set_index("detector")
    cols = [d for d in (WSR, "H7", "H7C", "R7", "R7C", best) if d in E.index]

    def thr(d):
        if d == WSR:
            return "κ = 1, r = 80"
        if d in RULES:
            return f"≥ {vn(sel['rules'][d]['tau'], 1)} {UNIT[d]}"
        m, lv = (d[:2], "high") if d.endswith("C") else (d, "early")
        return f"p ≥ {vn(sel[lv][m]['tau'], 4)}"

    def samp(mode, H, d, k):
        s = sm[(sm["mode"] == mode) & (sm["H_h"] == H)]
        if k in ("AUROC", "PR_AUC"):
            col = {"H7": "p_H7", "H7C": "p_H7", "R7": "p_R7", "R7C": "p_R7"}.get(d, d)
            x = s[(s["kind"] == "score") & (s["name"] == col)]
        else:
            x = s[(s["kind"] == "alarm") & (s["name"] == d)]
        return "—" if x.empty or pd.isna(x[k].iloc[0]) else vn(float(x[k].iloc[0]), 3)

    def ev_rows(E_, ds, mode):
        return [["Ngưỡng", *(thr(d) for d in ds)],
                ["Event Recall (D)", *(f"{vn(E_.loc[d, 'D'], 3)}" for d in ds)],
                ["E_12 (báo trước ≥ 12 h)", *(vn(E_.loc[d, "E_12"], 3) for d in ds)],
                ["Lead trung vị (p10–p90), h", *(f"{vn(E_.loc[d, 'lead_median_h'], 1)} ({vn(E_.loc[d, 'lead_p10_h'], 1)}–"
                                                 f"{vn(E_.loc[d, 'lead_p90_h'], 1)})" for d in ds)],
                ["FA / 30 ngày", *(vn(E_.loc[d, "FA"]) for d in ds)],
                ["H / 30 ngày (giờ bật)", *(vn(E_.loc[d, "H"], 1) for d in ds)],
                ["Nút-mùa ổn định bị báo nhầm", *(vn(100 * E_.loc[d, "stable_false_share"], 1) + " %" for d in ds)]]

    def samp_rows(mode, H, ds):
        return [[f"{n} (H = {H} h)", *(samp(mode, H, d, k) for d in ds)] for n, k in (
            ("AUROC", "AUROC"), ("PR-AUC", "PR_AUC"), ("Precision", "precision"), ("Recall", "recall"), ("F1", "F1"))]

    head = ["Chỉ tiêu", *(LABEL[d] + (" (B*)" if d == best else "") for d in cols)]
    main = md(head, ev_rows(E, cols, "measured") + samp_rows("measured", H_MAIN, cols))
    sub_h = md(head, samp_rows("measured", 6, cols) + samp_rows("measured", 24, cols))
    N = ev[ev["mode"] == "noiseless"].set_index("detector")
    sub_nl = md(head, ev_rows(N, cols, "noiseless") + samp_rows("noiseless", H_MAIN, cols))
    rl = [r for r in RULES if r in E.index]
    sub_rules = md(["Chỉ tiêu", *(LABEL[r] for r in rl)], ev_rows(E, rl, "measured") + samp_rows("measured", H_MAIN, rl))
    nocand = [LABEL[r] for r, x in sel["rules"].items() if x == "NO_CANDIDATE"]
    s12 = sm[(sm["mode"] == "measured") & (sm["H_h"] == H_MAIN) & (sm["kind"] == "score")].set_index("name")
    auc_rules = ", ".join(f"{LABEL[r]} {vn(s12.loc[r, 'AUROC'], 3)}" for r in RULES)
    sel_rows = [[LABEL[r], "không có ứng viên" if x == "NO_CANDIDATE" else f"{vn(x['tau'], 2)} {UNIT[r]}",
                 *(("—",) * 4 if x == "NO_CANDIDATE" else (vn(x["E_12"], 3), vn(x["D"], 3), vn(x["FA"]), vn(x["H"], 1)))]
                for r, x in sel["rules"].items()]
    sel_rows += [[f"{LABEL[n + 'C']} (sớm: τ {vn(sel['early'][n]['tau'], 4)})",
                  "không có ứng viên" if x == "NO_CANDIDATE" else f"τ = {vn(x['tau'], 4)}",
                  *(("—",) * 4 if x == "NO_CANDIDATE" else (vn(x["E_12"], 3), vn(x["D"], 3), vn(x["FA"]), vn(x["H"], 1)))]
                 for n, x in sel["high"].items()]
    sel_tab = md(["Bộ báo", "Ngưỡng chọn", "E_12", "D", "FA", "H"], sel_rows)
    q = v["Q14_8a"]
    if "label" in q:
        qtxt = f"**Q14_8a: `{q['label']}`** (không luật nào có ứng viên trên SELECT; chỉ có bảng mô tả)."
        dtab = ""
    else:
        qtxt = "**Q14_8a (so với luật một biến tốt nhất B* = " + LABEL[best] + "):** " + "; ".join(
            f"{LABEL[x]} `{y['label']}` (ΔD = {vn(y['dD'], 3, True)}, KTC 97,5 % theo lần chạy "
            f"{vn(y['dD_ci_run'][0], 3, True)} … {vn(y['dD_ci_run'][1], 3, True)}; ΔFA = {vn(y['dFA'], 2, True)})"
            for x, y in q.items()) + "."
        dtab = md([f"Bộ báo − {LABEL[best]}", "ΔD (KTC theo lần chạy; theo ô)", "ΔE_12 (KTC theo lần chạy)", "ΔFA (KTC theo lần chạy)",
                   "ΔH"], [[LABEL[r["detector"]],
                             f"{vn(r['d_D'], 3, True)} ({vn(r['d_D_ci_run_low'], 3, True)} … {vn(r['d_D_ci_run_high'], 3, True)};"
                             f" {vn(r['d_D_ci_cell_low'], 3, True)} … {vn(r['d_D_ci_cell_high'], 3, True)})",
                             f"{vn(r['d_E_12'], 3, True)} ({vn(r['d_E_12_ci_run_low'], 3, True)} … {vn(r['d_E_12_ci_run_high'], 3, True)})",
                             f"{vn(r['d_FA'], 2, True)} ({vn(r['d_FA_ci_run_low'], 2, True)} … {vn(r['d_FA_ci_run_high'], 2, True)})",
                             vn(r["d_H"], 1, True)] for r in dl.to_dict("records")])
    beats = [x for x, y in q.items() if isinstance(y, dict) and y.get("label") == "BEATS_RULES"]
    allowed = ("“Bộ báo " + ", ".join(LABEL[x] for x in beats) + " vượt luật một biến chọn cùng tiêu chí (Event Recall cao hơn, "
               "báo sai không tăng quá 0,10 / 30 ngày) trên CONFIRM, chuỗi đo, in-silico.”") if beats else ""
    notb = [LABEL[x] for x, y in q.items() if isinstance(y, dict) and y.get("label") == "NOT_BETTER_THAN_RULES"]
    gl = ", ".join(f"{k} {x['status']}" for k, x in g.items())
    prev = sm[(sm["mode"] == "measured") & (sm["H_h"] == H_MAIN)].iloc[0]
    alt = max((r for r in rl if r != best), key=lambda r: E.loc[r, "D"], default=None)
    read = (f"**Cách đọc.** B* là luật có E_12 SELECT cao nhất (plan mục 2), không phải luật tốt nhất trên CONFIRM. "
            + (f"Trên CONFIRM, {LABEL[alt]} (không được chọn) có D {vn(E.loc[alt, 'D'], 3)}, E_12 {vn(E.loc[alt, 'E_12'], 3)}, "
               f"FA {vn(E.loc[alt, 'FA'])}, so với WSR D {vn(E.loc[WSR, 'D'], 3)}, FA {vn(E.loc[WSR, 'FA'])}; con số này chỉ "
               f"mô tả, không đổi nhãn. " if alt is not None and E.loc[alt, "D"] > E.loc[best, "D"] else "")
            + f"Tỷ lệ mẫu dương rất nhỏ ({vn(100 * prev['prevalence'], 3)} % ở H = {H_MAIN} h, {int(prev['n_positive'])} / "
            f"{int(prev['n_samples'])} mẫu theo ô) nên PR-AUC, Precision, F1 theo mẫu đều thấp với mọi bộ báo.")
    return f"""# m14_8 report: kết quả m14_7 theo khuôn bảng của GVHD, luật một biến, mức AI cao

m14_8 trình bày lại m14_7 theo khuôn của GVHD; không huấn luyện mới; verdict m14_7 giữ nguyên (Q14_7a `{v7['Q14_7a']['verdict']}`, Q14_7b `{v7['Q14_7b']['verdict']}`). Mọi bộ báo được chấm lại trên CONFIRM ({v['n_runs']} lần chạy, {v['n_cells_scored']} ô có đợt, 5 nút) bằng đúng code m14_7; đếm của WSR, H7, R7 trùng m14_7 từng giá trị (G1). {STATEMENT}

{qtxt} Dự đoán ghi trước: WSR và R7 sớm `BEATS_RULES`, H7 sớm không chắc.

{read}

## Ngưỡng chọn trên SELECT (trước khi chấm CONFIRM, G3)

Luật: θ trong 60 phân vị TRAIN, quy tắc a của m14_7 (FA ≤ FA_WSR = {vn(sel['fa_ref'])}, H ≤ H_WSR + 2 = {vn(sel['h_ref'], 1)} giờ / 30 ngày, tối đa E_12). Mức cao: lưới τ m14_7, FA ≤ FA_WSR / 2, cùng biên H, tối đa D, τ ≥ τ sớm. Luật tốt nhất B* = **{LABEL[best] if best else 'không có'}**{(' (không có ứng viên: ' + ', '.join(nocand) + ')') if nocand else ''}.

{sel_tab}

## Bảng chính: CONFIRM, chuỗi đo (khuôn của GVHD)

{main}

Theo sự kiện là chính; theo mẫu (H = 12 h, mẫu = lần chạy × ô × nút × giờ, bỏ giờ trong đợt và 12 h cuối mùa) là phụ. Mẫu cùng đợt, cùng lần chạy phụ thuộc nhau nên chỉ số theo mẫu không có KTC và không thay kết luận theo sự kiện. WSR chỉ có trạng thái báo/không nên không có AUROC. AUROC của 4 biến luật (H = 12 h): {auc_rules}.

{dtab}

## Bảng phụ

Theo mẫu, H = 6 và 24 h, chuỗi đo:

{sub_h}

Chuỗi không nhiễu (mô tả):

{sub_nl}

Bốn luật một biến, CONFIRM, chuỗi đo:

{sub_rules}

## Câu được và không được viết

- Được viết: {allowed or '(không bộ báo nào `BEATS_RULES`)'}{(' ' + ', '.join(notb) + ' không hơn luật một biến tốt nhất theo tiêu chí trên.') if notb else ''}
- Không được viết từ m14_8: "AI hơn WSR". So AI với WSR vẫn theo m14_7. Không được dùng AUROC, F1 theo mẫu thay cho kết luận theo sự kiện.

## Giới hạn

Mọi kết quả là in-silico; sự thật là FS < 1 của HYDRUS, không phải sạt lở thật. CONFIRM là các mùa đã dùng ở m14_6, m14_7. Mức cao được chọn từ lưới SELECT đã thấy (tiêu chí chốt trước khi xem CONFIRM ở τ đó). Luật một biến chỉ là mốc dưới; WSR vẫn là luật chính, AI chỉ chạy song song. Prototype thử nghiệm, không tuyên bố vận hành.

Gate: {gl}. Deviation: `artifacts/decisions/m14_8_deviations.md`.
"""


def stage_report():
    require_gates("G1_SELECT_WSR", "G1_REPRODUCE", "G2_MODELS", "G3_SELECTED_BEFORE_CONFIRM", "G4_CAUSAL", "G5_PYTEST")
    M1.write_text(path("report.md"), report_text())
    log("report written")


def stage_pytest():
    rc, summary = M2.run_pytest("tests/temporal")
    set_gate("G5_PYTEST", rc == 0, {"target": "tests/temporal", "returncode": rc, "summary": summary})


def stage_mirror():
    require_gates("G1_SELECT_WSR", "G1_REPRODUCE", "G2_MODELS", "G3_SELECTED_BEFORE_CONFIRM", "G4_CAUSAL", "G5_PYTEST")
    dst = "artifacts/results/m14_8"
    os.makedirs(dst, exist_ok=True)
    files = sorted(f for f in os.listdir(OUT) if os.path.isfile(os.path.join(OUT, f)) and not f.endswith(".part"))
    big = [f for f in files if f.endswith(".parquet") or os.path.getsize(os.path.join(OUT, f)) > 10 * 1024 * 1024]
    for f in files:
        if f not in big:
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    score = sorted(os.path.relpath(os.path.join(r, f), OUT).replace("\\", "/") for r, _, fs in os.walk(os.path.join(
        OUT, "score")) for f in fs if f.endswith(".parquet"))
    M1.write_text(os.path.join(dst, P + "mirror_manifest.json"), jdump(
        {"source": OUT, "hash_only": big + score, "files": {f: {"sha256": sha256(os.path.join(OUT, f)), "bytes":
                                                                 os.path.getsize(os.path.join(OUT, f))}
                                                             for f in files + score}}, indent=2) + "\n")
    shutil.copyfile(path("gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    shutil.copyfile(path("report.md"), os.path.join("reports", P + "report.md"))
    print(f"mirror done: {len(files) - len(big)} files to {dst}; hash only {len(big) + len(score)}")


def write_env_config():
    write_json("environment.json", {"python": sys.version, "platform": platform.platform(), "git_head": M5.git(),
                                    "libraries": {p: metadata.version(p) for p in ("numpy", "pandas", "scikit-learn",
                                                                                   "pyarrow", "joblib")},
                                    "m14_7_environment": M7.read_json("environment.json")["packages"]})
    write_json("experiment_config.json", {
        "plan": PLAN, "plan_sha256_lf": M7.sha_lf(PLAN), "inputs": M7.OUT, "rules": RULES, "q_grid": Q_GRID.tolist(),
        "ai": list(AI), "wsr": WSR, "horizons_h": H_SAMPLE, "h_main": H_MAIN, "ci_percentiles": CI, "dFA_max": DFA_MAX,
        "g1_detectors": M7_DETS, "n_boot": M6.N_BOOT, "boot_seed": M6.BOOT_SEED, "statement": STATEMENT})


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice")
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["select", "confirm", "pytest", "report", "mirror"])
    a_ = ap.parse_args()
    setup()
    if a_.stage in ("select", "confirm"):
        write_env_config()
    {"select": stage_select, "confirm": stage_confirm, "pytest": stage_pytest, "report": stage_report,
     "mirror": stage_mirror}[a_.stage]()
