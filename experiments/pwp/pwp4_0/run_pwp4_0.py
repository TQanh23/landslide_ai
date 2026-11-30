"""pwp4_0: A-R (GRU trained on the HYDRUS corpus, pwp3_1b weights, never retrained) with periodic calibration (AI-R)
against B1-R (experiments/pwp/pwp4_0/pwp4_0_plan.md).

EXPLORATORY: A-R did not pass G-sim (d) in pwp3_1b and every real series was seen before. Simulated records are
SIMULATED_SENSOR, field records THIRD_PARTY_SENSOR. Research prototype; no forecast or landslide-warning claim.
Imports the pwp3_1b / pwp3_2 / pwp3_4 code unchanged; writes results/pwp4_0/ and artifacts/*/pwp4_0_*. From the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp4_0/run_pwp4_0.py check   # inputs, G-sim (c) and B1 reproduction
    .venv/Scripts/python.exe experiments/pwp/pwp4_0/run_pwp4_0.py dev     # step D (checkpoint per fold), G-dev, freeze file
    .venv/Scripts/python.exe experiments/pwp/pwp4_0/run_pwp4_0.py final   # step E, once, only after the freeze commit
Resume after a shutdown: run the same stage again.
"""
import copy
import datetime as dt
import gc
import json
import math
import pickle
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.pwp.pwp3_1b import ar as AR  # noqa: E402
from experiments.pwp.pwp3_1b import run_pwp3_1b as RB  # noqa: E402
from experiments.pwp.pwp3_2 import run_pwp3_2 as P32  # noqa: E402
from experiments.pwp.pwp3_4 import run_pwp3_4 as P34  # noqa: E402

P31, A, R, R3, F, W, M, SP, DG = RB.P31, RB.A, RB.R, RB.R3, RB.F, RB.W, RB.M, RB.SP, RB.DG
log = RB.log
PLAN = Path("experiments/pwp/pwp4_0/pwp4_0_plan.md")
PLAN_SHA = "759f05afae05da238c78a7d7c3514380368ac2e3fd446b31d6e9896c8db2533c"
OUT = Path("results/pwp4_0")
WORK = OUT / "work"
GATES, HASHES = Path("artifacts/gates"), Path("artifacts/hashes")
FROZEN, TABLE_D, ENV = GATES / "pwp4_0_frozen.json", GATES / "pwp4_0_table_d.csv", HASHES / "pwp4_0_environment.json"
REL = 1e-6
M_KPA, K_R1 = 2.0, 14
INPUTS = A.FEATS + ["b1_k"]
MPS_FLAG = {"Mukilteo": 0.0, "BALT1": 1.0}  # UMS T8 tensiometers / Decagon MPS-1
NAMES = {"A-R-R": "AI-R", "NoSim-R-R": "NoSim-R (periodic)"}


def csv(df, path):
    df.to_csv(path, index=False, lineterminator="\n")


def weights():
    return {s: RB.WORK / f"AR_s{s}.pt" for s in A.SEEDS}


def ar_nets(dev):
    """The existing A-R weights and the simulation B1 they were trained with; never trains."""
    ref = json.loads(ENV.read_text(encoding="utf-8"))["ar_weights_sha256"] if ENV.exists() else None
    for p in weights().values():
        if not p.exists():
            raise SystemExit(f"STOP: missing weights {p}")
        if ref and R.sha256(p) != ref[p.as_posix()]:
            raise SystemExit(f"STOP: weights changed {p}")
    nets = [A.load_net(p, dev) for p in weights().values()]
    for n in nets:
        chk = A.check_inputs(n, INPUTS)
        assert chk["ok"], chk
    return nets, json.loads((RB.WORK / "ar_b1_sim.json").read_text())


def scaled(nets, lam):
    """The nets with their residual output multiplied by lam (RB.ar_eval has lambda = 1 built in)."""
    out = copy.deepcopy(nets)
    for n in out:
        n.gru.flatten_parameters()
        n.ymu.mul_(lam)
        n.ysd.mul_(lam)
    return out


def conclude(delta, by_series):
    """Plan section 4, Mukilteo only."""
    if len(by_series) != 5:
        raise SystemExit(f"STOP: {len(by_series)} Mukilteo series, the plan has 5")
    return "SIM_AI_BETTER_DIRECTION" if delta <= -M_KPA and sum(d < 0 for d in by_series) >= 4 else "SIM_AI_NOT_BETTER"


def rel_check(name, got, ref):
    r = {"check": name, "reference": ref, "rerun": got, "rel_diff": abs(got - ref) / abs(ref)}
    r["pass"] = bool(r["rel_diff"] <= REL)
    log("reproduction", r)
    if not r["pass"]:
        raise SystemExit(f"STOP: {name} does not reproduce: {got} vs {ref}")
    return r


def gate_ref(step):
    return json.loads((GATES / f"{step}_gate_result.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- simulation (G-sim (c), (d), R1)
def holdout(cols):
    return cols[cols.split == "holdout"].reset_index(drop=True)


def sim_errors(nets, b1, c, dev, scenario, lam, permute=False):
    """(A-R(lam), B1) errors on the G-sim cells of the hold-out columns, k = 14."""
    bank = P31.sim_bank(c, dev, scenario)
    if permute:
        RB.permute_v(bank)
    rb = RB.sim_rbank(bank, b1["slope_kPa_per_m3m3"], b1["vwc_mean"], RB.KS.index(K_R1))
    e, eb = RB.ar_eval(scaled(nets, lam), rb)
    del bank, rb
    gc.collect()
    __import__("torch").cuda.empty_cache()
    return e, eb


def same_rmse(e, eb):
    same = np.isfinite(e) & np.isfinite(eb)
    return DG.rmse(e, same)[0], DG.rmse(eb, same)[0]


# ---------------------------------------------------------------- stage check
def stage_check(dev):
    import scipy
    import torch
    if RB.sha_lf(PLAN) != PLAN_SHA:
        raise SystemExit("STOP: plan SHA256 changed")
    hashes, _ = RB.check_inputs()  # pwp3_0 plan and A1, D2 inputs, every file of the simulation corpus, A-K/A-Z weights
    env1b = json.loads((HASHES / "pwp3_1b_environment.json").read_text(encoding="utf-8"))["input_sha256"]
    bad = [p for p, h in env1b.items() if R.sha256(p) != h["sha256"]]
    if bad:
        raise SystemExit(f"STOP: inputs changed since pwp3_1b: {bad}")
    log("inputs match pwp3_1b", len(env1b))
    nets, b1 = ar_nets(dev)
    ref = gate_ref("pwp3_1b")
    ra, rb = same_rmse(*sim_errors(nets, b1, holdout(P31.sim_tables()), dev, "clean", 1.0))
    rep = [rel_check("G-sim (c) A-R lambda=1 noise off", ra, ref["G_sim"]["c"]["RMSE_kPa"]),
           rel_check("G-sim (c) B1 sim", rb, ref["G_sim"]["c"]["RMSE_B1_sim_kPa"])]
    sse = n = 0
    for fold in P31.d2_folds():
        for pid, sl in R3.by_sid(P31.d2_fold_df(fold)):
            t, y, day0, cells = P31.d2_cells(sl, R.base(pid).vwc)
            cells = cells & ~AR.revisit_mask(t, day0, *AR.PROTOCOLS[AR.MAIN][1:])
            if cells.sum() >= P31.MIN_DAYS * 144:
                u, _ = A.calib_K(sl.B1.to_numpy(float), y, W.w_fix(day0, 14).mask(t), float(sl.b0_mean.iat[0]))
                e = np.clip(u, *A.LIM)[cells] - y[cells]
                sse += float(e @ e)
                n += int(cells.sum())
            R._SER.clear(); R._GRID.clear()
    rep.append(rel_check("B1 W-fix(14) on D2", math.sqrt(sse / n), ref["G_dev_R"]["rmse_B1_wfix14"]))
    csv(pd.DataFrame(rep), OUT / "pwp4_0_repro_check.csv")
    RB.write_json({"milestone": "pwp4_0", "analysis_type": "EXPLORATORY", "checked_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                   "python": sys.version, "platform": platform.platform(),
                   "packages": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__, "torch": torch.__version__},
                   "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None, "seeds": A.SEEDS,
                   "plan": PLAN.as_posix(), "plan_sha256_lf": PLAN_SHA, "run_commit": R.git("rev-parse", "HEAD"),
                   "ar_weights_sha256": {p.as_posix(): R.sha256(p) for p in weights().values()},
                   "ar_b1_sim": b1, "reproduction": rep, "n_inputs_matching_pwp3_1b_environment": len(env1b),
                   "input_sha256": {p: h["sha256"] for p, h in hashes.items()}}, ENV)


# ---------------------------------------------------------------- stage dev (step D)
def run_d2(nets, dev):
    """As pwp3_1b run_d2, but only B0/B1, A-R and NoSim-R; NoSim-R trains on the D2 stations of the fold only (plan 3.2)."""
    bank, idx = P31.real_bank(dev)
    vr, info = RB.real_info(bank, idx)
    folds = P31.d2_folds()
    stations = sorted(folds)
    by = {}
    for pid, ds, unit in P31.real_series():
        if ds == "D2":
            by.setdefault(unit, []).append(pid)
    accs, rows = [], []
    for fold in folds:
        cache = WORK / f"d2_{fold}.pkl"
        got = RB.load(cache, "pkl")
        if got is None:
            t0 = time.time()
            val = SP.next_alpha(fold, stations)
            train = [p for st in stations if st not in (fold, val) for p in by[st]]
            blocks = R3.by_sid(P31.d2_fold_df(fold))
            slope, vmean = RB.slope_of(blocks[0][1].B1.to_numpy(float), np.asarray(R.base(blocks[0][0]).vwc, float))
            rb = RB.real_rbank(bank, idx, vr, info, slope, vmean)
            m = {"NoSim-R": RB.train_nosim_r(rb, idx, train, by[val], fold), "NoSim-R_rb": rb,
                 "A-R": nets, "A-R_rb": RB.real_rbank(bank, idx, vr, info, slope, vmean)}
            fa, fr = [], []
            for pid, sl in blocks:
                s = R.base(pid)
                t, y, day0, cells0 = P31.d2_cells(sl, s.vwc)
                g, vm = RB.slope_of(sl.B1.to_numpy(float), np.asarray(s.vwc, float))
                assert abs(g - slope) < 1e-4 * abs(slope) and abs(vm - vmean) < 1e-4, (pid, "one B1 model per fold")
                if (cells0 & ~AR.revisit_mask(t, day0, *AR.PROTOCOLS[AR.MAIN][1:])).sum() >= P31.MIN_DAYS * 144:
                    a, r = RB.score("D2", fold, pid, idx[pid], bank, t, y, cells0, day0,
                                    {"B0": sl.B0.to_numpy(float), "B1": sl.B1.to_numpy(float)}, float(sl.b0_mean.iat[0]), m, (None,) * 3)
                    a.unit = fold
                    fa.append(a); fr.append({**r, "depth_cm": s.depth_cm})
                R._SER.clear(); R._GRID.clear()
            got = (fa, fr)
            RB.write_bytes(cache, pickle.dumps(got))
            log(f"D2 fold {fold}: {len(fa)} series, {time.time() - t0:.0f} s")
            del m, rb
            gc.collect()
            __import__("torch").cuda.empty_cache()
        accs += got[0]; rows += got[1]
    return accs, rows


def pooled(accs, key):
    return math.sqrt(sum(a.sse[key] for a in accs) / sum(a.n for a in accs))


def rmse_row(accs, want):
    return {"n_series": len(accs), "n_cells": sum(a.n for a in accs), **{f"RMSE {n}": pooled(accs, k) for n, k in want.items()}}


def check_b1_table(met):
    """Every B1 and B1-R value of step D equals the pwp3_1b table (same cells)."""
    ref = pd.read_csv(GATES / "pwp3_1b_dev_metrics.csv")
    ref = ref[(ref.dataset == "D2") & ref.model.isin(["B1", "B1-R"])]
    got = {(r.model, r.protocol, str(r.k)): r for r in met[met.model.isin(["B1", "B1-R"])].itertuples()}
    for r in ref.itertuples():
        k = r.k if isinstance(r.k, str) and r.k == "oracle" else "None" if pd.isna(r.k) else str(int(float(r.k)))
        g = [v for (m, p, kk), v in got.items() if m == r.model and p == r.protocol and (kk == k or (k == "None" and kk in ("None", "nan")))]
        if len(g) != 1 or g[0].n_cells != r.n_cells or abs(g[0].RMSE - r.RMSE) > REL * r.RMSE:
            raise SystemExit(f"STOP: B1 table differs from pwp3_1b: {r} vs {g}")
    log("B1 table equals pwp3_1b", len(ref))


def stage_dev(dev):
    if FROZEN.exists():
        raise SystemExit("already frozen: lambda is not selected again")
    nets, b1sim = ar_nets(dev)
    accs, rows = run_d2(nets, dev)
    met, bs, keys = RB.metric_table("D2", accs)
    csv(met, OUT / "pwp4_0_d2_metrics_all_lambda.csv")
    check_b1_table(met)
    lam, by_lam = RB.pick_lambda(met, "A-R")
    lam_n, by_lam_n = RB.pick_lambda(met, "NoSim-R")
    b1_7, ar_7 = RB.rm_of(met, "B1", 7), RB.rm_of(met, "A-R", 7, lam)
    ci = lambda a, b: list(M.ci95(bs[:, keys.index(a)] - bs[:, keys.index(b)]))  # noqa: E731
    gdev = {"rule": "RMSE(A-R, k = 7) < RMSE(B1, k = 7) on D2 and lambda != 0", "rmse_A_R": ar_7, "rmse_B1": b1_7,
            "diff": ar_7 - b1_7, "diff_ci95_unit_bootstrap": ci(("A-R", lam, 7), ("B1", None, 7)), "lambda": lam,
            "pass": bool(ar_7 < b1_7 and lam != 0)}
    d5 = {"delta": RB.rm_of(met, "A-R-R", None, lam, AR.MAIN) - RB.rm_of(met, "B1-R", None, protocol=AR.MAIN),
          "ci95": ci(("A-R-R", lam, AR.MAIN), ("B1-R", None, AR.MAIN)), "note": "optimistic: lambda was chosen on D2; description only"}
    sel = met[((met.model.isin(["B1", "B1-R"])) | (met.model.isin(["A-R", "A-R-R"]) & (met["lambda"] == lam))
               | (met.model.isin(["NoSim-R", "NoSim-R-R"]) & (met["lambda"] == lam_n))) & (met.protocol != "oracle")]
    csv(sel.replace({"model": NAMES}), TABLE_D)
    csv(sel.replace({"model": NAMES}), OUT / "pwp4_0_table_d.csv")
    # section 6, report only: D2 has one suction sensor type, so the sensor table has one row
    want = {"B1 W-fix(14)": ("B1", None, 14), "A-R W-fix(14)": ("A-R", lam, 14), "B1-R(7,3,60)": ("B1-R", None, AR.MAIN),
            "AI-R(7,3,60)": ("A-R-R", lam, AR.MAIN), "NoSim-R(7,3,60)": ("NoSim-R-R", lam_n, AR.MAIN)}
    grp = [{"group": "sensor", "value": "Teros 21 (MPS type), all D2", **rmse_row(accs, want)}]
    for d in sorted({r["depth_cm"] for r in rows}):
        grp.append({"group": "depth_cm", "value": d, **rmse_row([a for a, r in zip(accs, rows) if r["depth_cm"] == d], want)})
    csv(pd.DataFrame(grp), OUT / "pwp4_0_d2_groups.csv")
    csv(pd.DataFrame([{**r, **rmse_row([a], want)} for a, r in zip(accs, rows)]), OUT / "pwp4_0_d2_series.csv")
    # R1 and G-sim (d) with the selected lambda
    c = holdout(P31.sim_tables())
    cls = np.repeat(c.top_cls.to_numpy(), 6)
    r1 = {"note": "cận trên trong mô phỏng (kiểm code); hold-out columns, k = 14, cells every 24 h from day 90", "lambda": lam}
    for sc, name in (("full", "noise_on"), ("clean", "noise_off")):
        e, eb = sim_errors(nets, b1sim, c, dev, sc, lam)
        ra, rb = same_rmse(e, eb)
        r1[name] = {"A_R": ra, "B1": rb, "A_R_by_class": RB.by_class(e, cls), "B1_by_class": RB.by_class(eb, cls)}
        log("R1", name, ra, rb)
    ep, epb = sim_errors(nets, b1sim, c, dev, "clean", lam, permute=True)
    rp, rpb = DG.rmse(ep)[0], DG.rmse(epb)[0]
    gd = {"lambda": lam, "RMSE_permuted_kPa": rp, "RMSE_unpermuted_kPa": r1["noise_off"]["A_R"], "rise": rp / r1["noise_off"]["A_R"] - 1,
          "B1_permuted_kPa": rpb, "B1_rise": rpb / r1["noise_off"]["B1"] - 1}
    gate = {"milestone": "pwp4_0", "analysis_type": "EXPLORATORY", "plan_sha256_lf": PLAN_SHA,
            "n_series_D2": len(accs), "n_units_D2": len({a.unit for a in accs}), "n_cells_D2": sum(a.n for a in accs),
            "lambda": {"selected": lam, "rmse_k7_by_lambda": by_lam, "rule": "lowest RMSE at k = 7; < 0.5 kPa apart -> smaller lambda"},
            "NoSim_R_lambda": {"selected": lam_n, "rmse_k7_by_lambda": by_lam_n, "rule": "same rule"},
            "G_dev": gdev, "delta5_D2": d5, "R1": r1, "G_sim_d_rerun": gd,
            "R2": {"A_R_wfix14": RB.rm_of(met, "A-R", 14, lam), "AI_R_main": RB.rm_of(met, "A-R-R", None, lam, AR.MAIN),
                   "B1_wfix14": RB.rm_of(met, "B1", 14), "B1_R_main": RB.rm_of(met, "B1-R", None, protocol=AR.MAIN)},
            "reproduction": json.loads(ENV.read_text(encoding="utf-8"))["reproduction"],
            "conclusion": "PENDING_STEP_E" if gdev["pass"] else "SIM_AI_NO_GAIN_DEV"}
    RB.write_json(gate, OUT / "pwp4_0_dev_gate.json")
    if gdev["pass"]:
        freeze(gate, nets, b1sim)
    else:
        finish(gate, None)
    log("dev", {k: gate[k] for k in ("lambda", "G_dev", "delta5_D2", "conclusion")})


def freeze(gate, nets, b1sim):
    simman = P31.SIM / "pwp3_1_sim_manifest.json"
    RB.write_json({"milestone": "pwp4_0", "lambda": gate["lambda"]["selected"], "lambda_selection": gate["lambda"], "G_dev": gate["G_dev"],
                   "ar_weights_sha256": json.loads(ENV.read_text(encoding="utf-8"))["ar_weights_sha256"],
                   "table_d": TABLE_D.as_posix(), "table_d_sha256_lf": RB.sha_lf(TABLE_D),
                   "manifest": {"training_dataset": P31.SIM.as_posix(), "training_dataset_manifest": simman.as_posix(),
                                "training_dataset_manifest_sha256": R.sha256(simman), "training_split": "train (512 columns x 6 depths)",
                                "target": "psi - B1(k), kPa", "b1_sim": b1sim, "inputs_ordered": INPUTS,
                                "input_check_per_seed": {str(s): A.check_inputs(n, INPUTS) for s, n in zip(A.SEEDS, nets)},
                                "threshold_selection": "no threshold; lambda by the rule above on D2 (leave one station out)"},
                   "code_sha256_lf": {p: RB.sha_lf(p) for p in ("experiments/pwp/pwp3_1b/ar.py", "experiments/pwp/pwp3_1b/run_pwp3_1b.py",
                                                                "experiments/pwp/pwp4_0/run_pwp4_0.py")}}, FROZEN)


# ---------------------------------------------------------------- stage final (step E)
def datasets():
    """{name: (series dict, G0 pair ids)} with the pwp3_2 / pwp3_4 loaders, QC and pairs."""
    pt, ser = P32.pairs(P32.load()[0])
    df = P34.load()[0]
    if P34.sign_check(df)[1]:
        raise SystemExit("STOP: BALT1 sign check")
    pt4, ser4, _ = P34.pairs(df)
    return {"Mukilteo": (ser, pt[pt.g0_pass].pair_id.tolist()), "BALT1": (ser4, pt4[pt4.g0_pass].pair_id.tolist())}


def score_ai(name, sers, nets, b1, b_mean, dev):
    """A-R and AI-R through RB.score on the pwp3_2 cells of each series."""
    import torch
    bank = A.Bank(2)
    for s in sers:
        bank.add(s.vwc, s.target, SP.bins_per_hour(s.step_h), (s.depth_cm, MPS_FLAG[name]), rain=s.rain)
    bank.to_device(dev)
    vr = torch.tensor(np.concatenate([np.asarray(s.vwc, np.float32) for s in sers]), device=dev)
    rb = AR.RBank(bank, vr, float(b1.lr_.coef_[0]), float(b1.vwc_mean_), np.zeros((len(sers), len(RB.KS)), np.float32))
    accs = []
    for sid, s in enumerate(sers):
        t, y = pd.DatetimeIndex(s.t), s.target
        day0 = W.day0_of(t, y, s.vwc)
        cells0 = F.eval_mask(s, np.ones(len(s), bool)) & np.asarray(t >= day0 + P31.EVAL_START) & ~np.isnan(F.series_S(s))
        a, _ = RB.score(name, s.station, s.sid, sid, bank, t, y, cells0, day0, {"B0": np.zeros(len(t)), "B1": b1.predict(s)},
                        b_mean, {"A-R": nets, "A-R_rb": rb}, (None,) * 3)
        accs.append(a)
    return accs


def stage_final(dev):
    done = OUT / "pwp4_0_final.json"
    if done.exists():
        raise SystemExit("step E already ran (once)")
    git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True)  # noqa: E731
    if (git("cat-file", "-e", f"HEAD:{FROZEN.as_posix()}").returncode
            or git("diff", "--quiet", "HEAD", "--", FROZEN.as_posix(), TABLE_D.as_posix()).returncode):
        raise SystemExit("STOP: commit the freeze first")
    fz = json.loads(FROZEN.read_text(encoding="utf-8"))
    nets, _ = ar_nets(dev)
    assert fz["ar_weights_sha256"] == {p.as_posix(): R.sha256(p) for p in weights().values()}
    for p, h in fz["code_sha256_lf"].items():
        if RB.sha_lf(p) != h:
            raise SystemExit(f"STOP: code changed since the freeze: {p}")
    lam = fz["lambda"]
    gate = json.loads((OUT / "pwp4_0_dev_gate.json").read_text(encoding="utf-8"))
    data = datasets()
    b1, b_mean = P32.b1_on_d2()
    ref, rep, errs = {"Mukilteo": gate_ref("pwp3_2"), "BALT1": gate_ref("pwp3_4")}, [], {}
    for name, (ser, g0) in data.items():  # B1 first, on both sets, before any AI prediction
        errs[name] = {p: e for p in g0 for e in [P32.score(ser[p], b1, b_mean)[1]] if e is not None}
        for key, rk in ((f"B1-R {AR.MAIN}", "rmse_B1_R_main"), ("B1 W-fix(14)", "rmse_B1_wfix14")):
            rep.append(rel_check(f"{name} {key}", float(np.sqrt(np.mean(np.concatenate([e[key] for e in errs[name].values()]) ** 2))), ref[name][rk]))
    RB.LAMS = [lam]  # only the frozen lambda is scored
    res, rows, met = {}, [], []
    lab = {"B1 W-fix(14)": ("B1", None, 14), "A-R W-fix(14)": ("A-R", lam, 14), "B1-R(7,3,60)": ("B1-R", None, AR.MAIN),
           "AI-R(7,3,60)": ("A-R-R", lam, AR.MAIN)}
    for name, es in errs.items():
        accs = score_ai(name, [data[name][0][p] for p in es], nets, b1, b_mean, dev)
        for (p, e), a in zip(es.items(), accs):  # the AI path must score B1 on the same cells with the same errors
            assert a.n == len(e["B1 W-fix(14)"]), p
            for key, k2 in ((("B1", None, 14), "B1 W-fix(14)"), (("B1-R", None, AR.MAIN), f"B1-R {AR.MAIN}")):
                assert math.isclose(a.sse[key], float(np.sum(e[k2] ** 2)), rel_tol=1e-9), (p, key)
            r = {"dataset": name, "pair_id": p, **rmse_row([a], lab)}
            r["delta5_i"] = r["RMSE AI-R(7,3,60)"] - r["RMSE B1-R(7,3,60)"]
            rows.append(r)
        for m, l_, k in accs[0].sse:
            met.append({"dataset": name, "model": NAMES.get(m, m), "lambda": l_, "k": k if isinstance(k, int) else None,
                        "protocol": "W-fix(k)" if isinstance(k, int) else k, "RMSE": pooled(accs, (m, l_, k)), "n_cells": sum(a.n for a in accs),
                        "n_series": len(accs), "provenance": "THIRD_PARTY_SENSOR",
                        "analysis": "REPORT_ONLY" if name == "BALT1" else "EXPLORATORY_DESCRIPTIVE"})
        res[name] = {"n_series": len(accs), "n_cells": sum(a.n for a in accs), "A_R_wfix14": pooled(accs, lab["A-R W-fix(14)"]),
                     "AI_R_main": pooled(accs, lab["AI-R(7,3,60)"]), "B1_wfix14": pooled(accs, lab["B1 W-fix(14)"]),
                     "B1_R_main": pooled(accs, lab["B1-R(7,3,60)"])}
        res[name]["delta5_pooled"] = res[name]["AI_R_main"] - res[name]["B1_R_main"]
    csv(pd.DataFrame(rows), OUT / "pwp4_0_step_e_series.csv")
    d5i = [r["delta5_i"] for r in rows if r["dataset"] == "Mukilteo"]
    gate["R3"] = res
    gate["step_E"] = {"freeze_commit": git("log", "-1", "--format=%H", "--", FROZEN.as_posix()).stdout.strip(), "lambda": lam,
                      "reproduction": rep, "series": rows, "n_series_delta5_negative_mukilteo": sum(d < 0 for d in d5i),
                      "role": "Mukilteo: conclusion (descriptive, no CI); BALT1: report only (no rain, out of the training domain)"}
    gate["conclusion"] = conclude(res["Mukilteo"]["delta5_pooled"], d5i)
    RB.write_json(gate, done)
    finish(gate, pd.DataFrame(met))


def gap(g):
    """R2 - R1 and R3 - R1 (kPa) for each R1 noise setting; B1 on the same sets alongside."""
    levels = {"R2_D2": g["R2"], **{f"R3_{n}": v for n, v in g.get("R3", {}).items()}}
    out = {}
    for lv, v in levels.items():
        for sc in ("noise_on", "noise_off"):
            out[f"{lv} - R1_{sc}"] = {"A_R_wfix14": v["A_R_wfix14"] - g["R1"][sc]["A_R"], "AI_R_main": v["AI_R_main"] - g["R1"][sc]["A_R"],
                                      "B1_wfix14": v["B1_wfix14"] - g["R1"][sc]["B1"], "B1_R_main": v["B1_R_main"] - g["R1"][sc]["B1"]}
    return out


def finish(gate, step_e):
    gate["sim_to_real_gap"] = gap(gate)
    d2 = pd.read_csv(OUT / "pwp4_0_d2_metrics_all_lambda.csv").replace({"model": NAMES})
    sim = pd.DataFrame([{"dataset": "HOLDOUT", "model": m, "lambda": gate["R1"]["lambda"] if m == "A-R" else None, "k": 14,
                         "protocol": f"W-fix(k) {sc}", "RMSE": gate["R1"][sc][m.replace("-", "_")], "provenance": "SIMULATED_SENSOR",
                         "analysis": "CODE_CHECK"} for sc in ("noise_on", "noise_off") for m in ("A-R", "B1")])
    allm = pd.concat([d for d in (d2, sim, step_e) if d is not None], ignore_index=True)
    for d in (GATES, OUT):
        RB.write_json(gate, d / "pwp4_0_gate_result.json")
        csv(allm, d / "pwp4_0_metrics.csv")
    log("conclusion", gate["conclusion"])


def main():
    import torch
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    WORK.mkdir(parents=True, exist_ok=True)
    {"check": stage_check, "dev": stage_dev, "final": stage_final}[sys.argv[1]](A.device())


if __name__ == "__main__":
    main()
