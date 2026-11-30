"""pwp4_L: a small GRU pre-trained on the soil-box simulation M1-M3, blind transfer granite <-> sandstone (Guangdong flume)
(experiments/pwp/pwp4_L/pwp4_L_plan.md).

Phương trình, hằng số và kịch bản gốc của hộp đất là của Hoàng Khắc Anh Nhật (m13_3_box_reimpl). Simulated records are
SIMULATED_SENSOR, the flume records (Zenodo 10.5281/zenodo.19470865, Li et al., CC BY 4.0) THIRD_PARTY_SENSOR. Research
prototype; no failure forecast and no field claim. Run once, from the repo root:
    .venv/Scripts/python.exe experiments/pwp/pwp4_L/run_pwp4_L.py <dir with 01_Granite_slope/ and 02_Sandstone_Slope/>
"""
import copy
import datetime as dt
import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from scipy.optimize import least_squares
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import LinearRegression

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.iot.m13 import m13_3_box_reimpl as BOX  # noqa: E402

PLAN = Path("experiments/pwp/pwp4_L/pwp4_L_plan.md")
PLAN_SHA = "4c209aa7f1c75b9770ccb2eda03a4b271a68c2fb1d746e62f3fd53319f228856"
OUT = Path("results/pwp4_L")
DT = 1.0  # min
SEEDS = [17, 29, 41, 53, 67]
INPUTS = ["d_theta_points_over_10", "S"]
LOOKBACK, HIDDEN, BATCH = 60, 16, 256
N_SCEN, N_HOLD, SEED = 200, 40, 17
SIM = dict(lr=1e-3, epochs=50, patience=5)
FT = dict(lr=1e-4, epochs=20)
NOSIM = dict(lr=1e-3, epochs=50)
KMIN = (5, 10, 20)
DIRS = {"A_fit_T1_predict_T2": ("T1", "T2"), "B_fit_T2_predict_T1": ("T2", "T1")}
MODELS = ["L-Z", "L-F", "NoSim-L", "B0", "B1", "M6@1min", "B2"]
M6_10S = {"A_fit_T1_predict_T2": 0.5355029565684668, "B_fit_T2_predict_T1": 0.6213164511873391}  # m6_gate_result.json
G_DIR, S_DIR = "01_Granite_slope/01_Data/0_Sensors/", "02_Sandstone_Slope/02_sanstone_Data/0_Sensors/"
FILES = {"T1": (G_DIR + "VWC&EP_gr/Gr_medifilt_vwcdata10hz.csv", 600, G_DIR + "PWP_gr/Gr_meanfilt_pwpdata_0.1hz.csv", 6),
         "T2": (S_DIR + "VWC&EP_Ss/Sandstone_data_vwc_mean(1hz).csv", 60, S_DIR + "PWP_Ss/Ss_meanfilt_pwpdata_0.1hz.csv", 6)}
PWP_ORDER = {"T1": [0, 1, 2, 3, 4], "T2": [0, 2, 1, 3, 4]}  # sandstone file order is 1, 3, 2, 4, 5 (run_m6.py)


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def write_json(obj, path):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def csv(df, path):
    df.to_csv(path, index=False, lineterminator="\n")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def rmse(e):
    return float(np.sqrt(np.mean(np.asarray(e) ** 2)))


# ---------------------------------------------------------------- features and series
def window(name, th):
    """M6 rule on the 1-min series: T1 0-280 min; T2 until 90 min, VWC > 5 points below its running maximum, or VWC < 5 %."""
    t = np.arange(len(th)) * DT
    if name == "T1":
        return t <= 280
    bad = (t > 90) | (th < np.maximum.accumulate(th) - 5) | (th < 5)
    return np.arange(len(th)) < (np.argmax(bad) if bad.any() else len(th))


def series(sid, th, u, win):
    """theta (points) and u (kPa) of one sensor, t = 0 at rain start -> inputs d, S and target y = u - u0 (plan 3-4)."""
    th0, u0 = th[:2].mean(), u[:2].mean()
    run = np.maximum.accumulate(th)
    s = np.where(run - th0 >= 3, np.clip((th - th0) / np.maximum(run - th0, 1e-6), 0, 1), 0.0)
    return dict(sid=sid, d=th - th0, S=s, y=u - u0, win=np.asarray(win, bool))


def box_scenarios():
    """200 scenarios outside the author's 6 (only the rain input changes) and the 80/20 split, both with seed 17."""
    rng = np.random.default_rng(SEED)
    inten, dur = rng.uniform(10, 60, N_SCEN), rng.uniform(10, 300, N_SCEN)
    hold = np.zeros(N_SCEN, bool)
    hold[np.random.default_rng(SEED).permutation(N_SCEN)[:N_HOLD]] = True
    return pd.DataFrame({"scenario": [f"sim_{i:03d}" for i in range(N_SCEN)], "intensity_mmh": inten, "duration_min": dur,
                         "split": np.where(hold, "holdout", "train"), "provenance": "SIMULATED_SENSOR"})


def box_m123(intensity, duration):
    t, r = BOX.m1_rain(intensity, duration)
    th = BOX.m2_theta(r)
    return t, th, BOX.m3_pressure(t, th)[2]


def box_series(sid, intensity, duration):
    t, th, u = box_m123(intensity, duration)
    on = t >= BOX.T_RAIN0
    return series(sid, th[on] * 100.0, u[on], np.ones(int(on.sum())))


def load(root):
    """Files and column order of run_m6.py, averaged per minute."""
    out = {}
    for name, (fv, nv, fp, np_) in FILES.items():
        v = pd.read_csv(Path(root) / fv, header=None)
        v = v.groupby(np.arange(len(v)) // nv).mean().to_numpy()
        p = pd.read_csv(Path(root) / fp, header=None)
        p = p.groupby(np.arange(len(p)) // np_).mean().to_numpy()[:, PWP_ORDER[name]]
        n = min(len(v), len(p))
        out[name] = [series(f"{k + 1}#", v[:n, k], p[:n, k], window(name, v[:n, k])) for k in range(5)]
    return out


# ---------------------------------------------------------------- network
class Net(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.gru = torch.nn.GRU(len(INPUTS), HIDDEN, num_layers=1, batch_first=True)
        self.head = torch.nn.Linear(HIDDEN, 1)

    def forward(self, x):
        return self.head(self.gru(x)[1][-1]).squeeze(1)


def check_inputs(net):
    """Invariant 7."""
    return {"gru_input_size": net.gru.input_size, "inputs": INPUTS, "ok": net.gru.input_size == len(INPUTS) and net.head.in_features == HIDDEN}


def windows(s):
    """(n, 60, 2): the 60 minutes ending at each minute, zeros before t = 0."""
    x = np.c_[s["d"] / 10.0, s["S"]]
    x = np.vstack([np.zeros((LOOKBACK - 1, x.shape[1])), x])
    return np.lib.stride_tricks.sliding_window_view(x, LOOKBACK, axis=0).transpose(0, 2, 1).astype(np.float32)


def samples(ser):
    return (torch.tensor(np.concatenate([windows(s)[s["win"]] for s in ser])),
            torch.tensor(np.concatenate([s["y"][s["win"]] for s in ser]).astype(np.float32)))


def forward(net, x):
    with torch.no_grad():
        return torch.cat([net(x[i:i + 8192]) for i in range(0, len(x), 8192)])


def fit(net, xy, seed, lr, epochs, val=None, patience=None):
    """Adam, MSE, batch 256. With val: early stopping, best state kept; without: exactly `epochs`."""
    x, y = xy
    gen = torch.Generator().manual_seed(seed)
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    best, best_state, bad, hist = np.inf, None, 0, []
    for _ in range(epochs):
        perm = torch.randperm(len(x), generator=gen)
        for i in range(0, len(x), BATCH):
            b = perm[i:i + BATCH]
            opt.zero_grad()
            torch.mean((net(x[b]) - y[b]) ** 2).backward()
            opt.step()
        if val is not None:
            hist.append(rmse((forward(net, val[0]) - val[1]).numpy()))
            if hist[-1] < best:
                best, bad, best_state = hist[-1], 0, copy.deepcopy(net.state_dict())
            else:
                bad += 1
                if bad >= patience:
                    break
    if best_state is not None:
        net.load_state_dict(best_state)
    return net, hist


def new_net(seed):
    torch.manual_seed(seed)
    net = Net()
    assert check_inputs(net)["ok"]
    return net


def predict(nets, s):
    """Mean of the seeds over the whole series (kPa)."""
    x = torch.tensor(windows(s))
    return np.mean([forward(n, x).numpy().astype(float) for n in nets], axis=0)


# ---------------------------------------------------------------- rivals
def phys(p, s):
    """Copied from run_m6.py (fork HoangKhacAnhNhat/simulation, validation/guangdong/m6_physics_pwp/run_m6.py, SHA256
    ae562486...42, written for M6), with DT = 1 min; form, bounds and starting points unchanged."""
    a, n, tau = p
    h = np.zeros(len(s["S"]))
    for i in range(1, len(h)):
        h[i] = max(h[i - 1] + DT * (a * s["S"][i - 1] ** n - h[i - 1] / tau), 0)
    return h


def fit_phys(tr):
    """Copied from run_m6.py (see phys)."""
    f = lambda p: np.concatenate([(phys(p, s) - s["y"])[s["win"]] for s in tr])  # noqa: E731
    best = None
    for x0 in ([0.05, 4, 30], [0.01, 2, 200], [0.2, 10, 10]):
        r = least_squares(f, x0, bounds=([0, 1, 1], [1, 20, 1000]))
        if best is None or r.cost < best.cost:
            best = r
    return best.x


def conclude(pooled):
    """Plan section 5; pooled = {direction: {model: RMSE}}."""
    beat = {d: r["L-F"] < min(r["B0"], r["B1"], r["M6@1min"]) for d, r in pooled.items()}
    nosim = {d: r["L-F"] < r["NoSim-L"] for d, r in pooled.items()}
    n = sum(beat.values())
    c = "L_PASS" if n == 2 and all(nosim.values()) else "L_PARTIAL" if n == 1 else "L_FAIL"
    return c, {"beats_min_B0_B1_M6": beat, "beats_NoSim_L": nosim}


# ---------------------------------------------------------------- run
def run_direction(tr, te, lz):
    """Every model fitted on the training slope, predicting the target slope: {model: [prediction per sensor]}."""
    xy = samples(tr)
    lf = [fit(copy.deepcopy(n), xy, s, **FT)[0] for n, s in zip(lz, SEEDS)]
    nos = [fit(new_net(s), xy, s, **NOSIM)[0] for s in SEEDS]
    d = np.concatenate([s["d"][s["win"]] for s in tr])[:, None]
    ds = np.vstack([np.c_[s["d"], s["S"]][s["win"]] for s in tr])
    y = np.concatenate([s["y"][s["win"]] for s in tr])
    lr = LinearRegression().fit(d, y)
    gb = GradientBoostingRegressor(random_state=17).fit(ds, y)
    p = fit_phys(tr)
    pred = {"L-Z": [predict(lz, s) for s in te], "L-F": [predict(lf, s) for s in te], "NoSim-L": [predict(nos, s) for s in te],
            "B0": [np.zeros(len(s["y"])) for s in te], "B1": [lr.predict(s["d"][:, None]) for s in te],
            "M6@1min": [phys(p, s) for s in te], "B2": [gb.predict(np.c_[s["d"], s["S"]]) for s in te]}
    return pred, {"M6_params_a_n_tau": [float(x) for x in p], "B1_coef_intercept": [float(lr.coef_[0]), float(lr.intercept_)]}, lf, nos


def sensor_table(direction, te, pred):
    rows = []
    for j, s in enumerate(te):
        w = s["win"]
        y = s["y"][w]
        r = {"direction": direction, "sensor": s["sid"], "n": int(w.sum()), "window_min": float(w.sum() * DT),
             **{f"RMSE {m}": rmse(pred[m][j][w] - y) for m in MODELS},
             "range_measured_kPa": float(np.ptp(y)), "range_L-Z_kPa": float(np.ptp(pred["L-Z"][j][w])),
             "max_measured_kPa": float(y.max()), "max_L-Z_kPa": float(pred["L-Z"][j][w].max())}
        r["amplitude_ratio_L-Z"] = r["range_L-Z_kPa"] / r["range_measured_kPa"]
        rows.append({**r, "provenance": "THIRD_PARTY_SENSOR"})
    return rows


def pool(te, pr, mask=lambda s: s["win"]):
    return rmse(np.concatenate([(p - s["y"])[mask(s)] for s, p in zip(te, pr)]))


def calibrated(te, pr, k):
    """Offset = mean residual over the first k minutes of each sensor, scored on the rest of its window (plan 6)."""
    n = int(k / DT)
    off = [float(np.mean((s["y"] - p)[:n][s["win"][:n]])) for s, p in zip(te, pr)]
    late = lambda s: s["win"] & (np.arange(len(s["y"])) >= n)  # noqa: E731
    return pool(te, [p + o for p, o in zip(pr, off)], late), pool(te, pr, late), off


def main(root):
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(4)
    t0 = time.time()
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    if sha(PLAN.read_bytes().replace(b"\r\n", b"\n")) != PLAN_SHA:
        raise SystemExit("STOP: plan SHA256 changed")
    (OUT / "work").mkdir(parents=True, exist_ok=True)
    # simulation corpus
    sc = box_scenarios()
    csv(sc, OUT / "pwp4_L_box_scenarios.csv")
    box = [box_series(r.scenario, r.intensity_mmh, r.duration_min) for r in sc.itertuples()]
    orig = [box_series(i, *p) for i, p in BOX.scenarios().items()]
    corpus = OUT / "pwp4_L_box_corpus.parquet"
    pd.concat([pd.DataFrame({"scenario": s["sid"], "t_min": np.arange(len(s["y"])) * DT, "d_theta_points": s["d"], "S": s["S"],
                             "dU_kPa": s["y"], "provenance": "SIMULATED_SENSOR"}) for s in box + orig]).to_parquet(corpus, index=False)
    train = [s for s, h in zip(box, sc.split) if h == "train"]
    hold = [s for s, h in zip(box, sc.split) if h == "holdout"]
    xtr, xho = samples(train), samples(hold)
    lz, hist = [], {}
    for s in SEEDS:
        net, h = fit(new_net(s), xtr, s, val=xho, **SIM)
        torch.save(net.state_dict(), OUT / "work" / f"LZ_s{s}.pt")
        lz.append(net)
        hist[str(s)] = h
        log(f"L-Z seed {s}: {len(h)} epochs, best hold-out RMSE {min(h):.4f} kPa, {time.time() - t0:.0f} s")
    r1 = {"note": "kiểm code; PWP của M3 là hàm của θ, nên dự đoán PWP từ θ trên hộp đất không phải là kiểm chứng (m13_3, F5).",
          "L-Z_holdout_40": pool(hold, [predict(lz, s) for s in hold]), "L-Z_original_6": pool(orig, [predict(lz, s) for s in orig]),
          "B0_holdout_40": pool(hold, [np.zeros(len(s["y"])) for s in hold]), "B0_original_6": pool(orig, [np.zeros(len(s["y"])) for s in orig]),
          "max_dU_holdout_kPa": float(max(s["y"].max() for s in hold)), "max_dU_original_kPa": float(max(s["y"].max() for s in orig)),
          "provenance": "SIMULATED_SENSOR"}
    # flume
    data = load(root)
    rows, pooled, params, calib, pred_rows = [], {}, {}, [], []
    for name, (a, b) in DIRS.items():
        te = data[b]
        pred, params[name], lf, nos = run_direction(data[a], te, lz)
        for tag, nets in (("LF", lf), ("NoSimL", nos)):
            for s, n in zip(SEEDS, nets):
                torch.save(n.state_dict(), OUT / "work" / f"{tag}_{name[0]}_s{s}.pt")
        rows += sensor_table(name, te, pred)
        pooled[name] = {m: pool(te, pred[m]) for m in MODELS}
        for k in KMIN:
            for m in ("L-Z", "B1"):
                c, u, off = calibrated(te, pred[m], k)
                calib.append({"direction": name, "target": b, "model": m, "k_min": k, "RMSE_calibrated": c, "RMSE_uncalibrated_same_cells": u,
                              **{f"offset_{s['sid']}": o for s, o in zip(te, off)}, "provenance": "THIRD_PARTY_SENSOR"})
        pred_rows += [pd.DataFrame({"direction": name, "sensor": s["sid"], "t_min": np.arange(len(s["y"])) * DT, "in_window": s["win"],
                                    "dU_measured": s["y"], **{m: pred[m][j] for m in MODELS}, "provenance": "THIRD_PARTY_SENSOR"})
                      for j, s in enumerate(te)]
        log(name, {m: round(v, 3) for m, v in pooled[name].items()})
    ps = pd.DataFrame(rows)
    csv(ps, "artifacts/gates/pwp4_L_per_sensor.csv")
    csv(ps, OUT / "pwp4_L_per_sensor.csv")
    csv(pd.DataFrame(calib), OUT / "pwp4_L_kmin_calibration.csv")
    csv(pd.DataFrame([{"direction": d, **r, "provenance": "THIRD_PARTY_SENSOR"} for d, r in pooled.items()]), OUT / "pwp4_L_pooled.csv")
    pd.concat(pred_rows).to_parquet(OUT / "pwp4_L_predictions.parquet", index=False)
    gap = {}
    for name, (_, b) in DIRS.items():
        g = ps[ps.direction == name]
        gap[b] = {"L-Z_RMSE": pooled[name]["L-Z"], "minus_R1_holdout": pooled[name]["L-Z"] - r1["L-Z_holdout_40"],
                  "minus_R1_original": pooled[name]["L-Z"] - r1["L-Z_original_6"],
                  "amplitude_ratio_mean_of_ranges": float(g["range_L-Z_kPa"].mean() / g["range_measured_kPa"].mean()),
                  "amplitude_ratio_median_by_sensor": float(g["amplitude_ratio_L-Z"].median())}
    concl, why = conclude(pooled)
    gate = {"milestone": "pwp4_L", "analysis_type": "EXPLORATORY_DESCRIPTIVE", "plan": PLAN.as_posix(), "plan_sha256_lf": PLAN_SHA,
            "conclusion": concl, **why, "rule": "L_PASS: both directions L-F < min(B0, B1, M6@1min) and L-F < NoSim-L; L_PARTIAL: L-F beats "
            "min(B0, B1, M6@1min) in exactly one direction; L_FAIL otherwise (plan 5); B2 report only; no CI (two experiments)",
            "pooled_rmse_kPa": pooled, "params": params, "R1": r1, "sim_to_real": gap, "kmin_calibration": calib,
            "M6_10s_reference": M6_10S, "M6_1min_minus_10s": {d: pooled[d]["M6@1min"] - M6_10S[d] for d in pooled},
            "n_by_sensor": {d: ps[ps.direction == d].set_index("sensor").n.to_dict() for d in pooled}, "provenance": "THIRD_PARTY_SENSOR"}
    write_json(gate, OUT / "pwp4_L_gate_result.json")
    write_json(gate, "artifacts/gates/pwp4_L_gate_result.json")
    import scipy
    import sklearn
    git = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    write_json({"milestone": "pwp4_L", "started_utc": started, "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "python": sys.version,
                "platform": platform.platform(), "packages": {"numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__,
                                                             "scikit-learn": sklearn.__version__, "torch": torch.__version__},
                "device": "cpu", "deterministic_algorithms": torch.are_deterministic_algorithms_enabled(), "torch_threads": 4, "seeds": SEEDS,
                "run_commit": git, "plan_sha256_lf": PLAN_SHA,
                "box_code_sha256_lf": sha(Path(BOX.__file__).read_bytes().replace(b"\r\n", b"\n")),
                "input_sha256": {f: sha((Path(root) / f).read_bytes()) for v in FILES.values() for f in (v[0], v[2])},
                "manifest_invariant_7": {"training_dataset": corpus.as_posix(), "training_dataset_sha256": sha(corpus.read_bytes()),
                                         "training_split": "160 of 200 scenarios (L-Z); target slope excluded (L-F, NoSim-L)", "inputs_ordered": INPUTS,
                                         "input_check": check_inputs(lz[0]), "target": "u - u0, kPa",
                                         "threshold_selection": "no threshold; L-Z early stopping on the 40 held-out scenarios",
                                         "weights_sha256": {p.name: sha(p.read_bytes()) for p in sorted((OUT / "work").glob("*.pt"))}},
                "LZ_holdout_rmse_history_kPa": hist}, "artifacts/hashes/pwp4_L_environment.json")
    log("conclusion", concl, why, f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main(sys.argv[1])
