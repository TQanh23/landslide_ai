"""m12_15: twelve 6 h soil-moisture forecasters on the m12_11 comparison (P0, P1, Ridge, RF, HGB, XGBoost, LightGBM,
HGB with absolute loss, MLP, LSTM, GRU, TCN); per-node Wilcoxon-Holm and Friedman tests; the LEWS-Sim v0 dataset
export; train-on-sim test-on-real (TSTR) on Pukrongta; rank agreement sim vs real.

Plan: artifacts/decisions/m12_15_plan.md, m12_15_plan_addendum.md and m12_15_plan_addendum2.md (the newer document wins
where they differ); deviations: artifacts/decisions/m12_15_deviations.md.
Nodes, rain windows, the HGB/RF/Ridge fits, the detector scores, the thresholds, the evaluation and the Q2' rule are
imported unchanged from run_m12_11 (and through it m12_7, m12_8, m12_10). Virtual nodes, events and alarms are
SIMULATED_SENSOR; the rain is HISTORICAL_REMOTE_SENSING (GPM IMERG V07) or the m12_7 Markov rain; noise ranges come from
the TRAIN half of Pukrongta (THIRD_PARTY_SENSOR). The Pukrongta TEST half is read only to score TSTR (addendum 2).

Run from the repo root:
    python experiments/iot/m12/run_m12_15_deep_baselines.py --stage smoke   # code test: 1 epoch, 1 seed (D-list)
    python experiments/iot/m12/run_m12_15_deep_baselines.py --stage dev     # dev seeds 9000+i, years 2017-2018; G7
    python experiments/iot/m12/run_m12_15_deep_baselines.py --stage full    # official run
Writes results/m12_15/ (dev: results/m12_15_dev/, smoke: results/m12_15_smoke/). Experimental prototype; no operational
claim. Every lead time, detection rate and false alarm is measured on simulated scenarios only.
"""
import argparse
import copy
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd
import torch
from lightgbm import LGBMRegressor
from scipy import stats
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from torch import nn
from xgboost import XGBRegressor

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_11_local_training as m11  # noqa: E402  (nodes, fits, scores, thresholds, evaluation, Q2'; unchanged)

m10, m7, m8, m9 = m11.m10, m11.m7, m11.m8, m11.m9  # unchanged
tb, racd = m7.tb, m7.racd
OUT = "results/m12_15"
STAGE_OUT = {"full": "results/m12_15", "dev": "results/m12_15_dev", "smoke": "results/m12_15_smoke"}
P = "m12_15_"
PLAN = "artifacts/decisions/m12_15_plan.md"
ADD1 = "artifacts/decisions/m12_15_plan_addendum.md"
ADD2 = "artifacts/decisions/m12_15_plan_addendum2.md"
DEV = "artifacts/decisions/m12_15_deviations.md"
BASE = "4fd6925"  # plan header
M11_DIR = "artifacts/results/m12_11"
M7_REALISM = "artifacts/results/m12_7/m12_7_realism.csv"
PROV_SIM, PROV_RS, PROV_REAL = m10.PROV_SIM, m10.PROV_RS, m7.PROV_REAL
RS_GPM, RS_MARKOV = m10.RS_GPM, m10.RS_MARKOV
RS_REAL = "THIRD_PARTY_SENSOR:Pukrongta_raindrop"  # rain of the real nodes (TSTR rows, D-list)
DS_RS = {"GPM": RS_GPM, "MARKOV": "MARKOV"}  # dataset rain_source values (addendum 2 section 1)
H6, CAP = m11.H6, m11.CAP
TEST_GROUPS = m11.TEST_GROUPS
SOURCES = m11.SOURCES
SEEDS = [17, 29, 41, 53, 67]  # project seeds (plan section 3)
FALLBACK_SEEDS = [17, 29, 41]  # plan section 3 time fallback for LSTM, TCN, GRU
SEQ_SEEDS = list(SEEDS)  # set to FALLBACK_SEEDS only when the dev run projects > 4 h (deviations)
TIME_LIMIT_S = 4 * 3600

# ---- hyper-parameters (plan section 3, addendum section 1); asserted in check_hp (G4)
MLP_HP = {"hidden_layer_sizes": (64, 64), "alpha": 1e-4, "learning_rate_init": 1e-3, "batch_size": 256, "max_iter": 200,
          "early_stopping": True, "validation_fraction": 0.2, "n_iter_no_change": 10}
HGB_L1_HP = {"loss": "absolute_error", "max_iter": 300, "learning_rate": 0.05, "random_state": 17}
XGB_HP = {"n_estimators": 300, "learning_rate": 0.05, "max_depth": 6, "subsample": 0.8, "colsample_bytree": 0.8,
          "tree_method": "hist", "random_state": 17, "n_jobs": 4}
LGBM_HP = {"n_estimators": 300, "learning_rate": 0.05, "num_leaves": 31, "subsample": 0.8, "subsample_freq": 1,
           "colsample_bytree": 0.8, "random_state": 17, "n_jobs": 4, "deterministic": True, "force_col_wise": True,
           "verbose": -1}
RNN_HP = {"num_layers": 2, "hidden_size": 64, "dropout": 0.1}  # LSTM (main) and GRU
TCN_HP = {"blocks": 4, "kernel_size": 3, "channels": 32, "dropout": 0.1, "dilations": (1, 2, 4, 8), "receptive_field": 61}
FIT_HP = {"loss": "MSE on the standardized target", "optimizer": "Adam", "lr": 1e-3, "batch_size": 256, "max_epochs": 30,
          "patience": 5, "es_nodes_i": [19, 20, 21, 22, 23], "threads": 4, "deterministic": True}
SEQ_LEN = 72  # 12 h
CHANNELS = ["d1_Soil20cm", "d1_Soil40cm", "d1_Soil60cm", "valid", "rbin", "since_div_144", "hour_sin", "hour_cos"]
CONT = [0, 1, 2, 5, 6, 7]  # standardized channels; valid and rbin stay 0/1
ES_I = set(FIT_HP["es_nodes_i"])
REAL_ES_FRAC, REAL_ES_MIN = 0.2, 200  # addendum 2 section 2
INFER_BATCH = 4096

TAB_DET = ["HGB", "RF", "Ridge", "XGB", "LGBM", "MLP"]  # tabular forecasters with a W2 detector
SEQ = ["LSTM", "GRU", "TCN"]
STOCH = ["MLP"] + SEQ  # forecast = mean over seeds
PREDICTORS = ["P0", "P1", "Ridge", "RF", "HGB", "XGB", "LGBM", "HGB-L1", "MLP", "LSTM", "GRU", "TCN"]  # addendum 2
LEARNED = PREDICTORS[2:]
DEEP_Q15A = ["MLP", "LSTM", "TCN"]  # plan section 5 (GRU is reported next to it, addendum section 1)
W2S = [f"W2_{s}_{m}" for s in SOURCES for m in TAB_DET + SEQ]
DETECTORS = ["W1", "W2b"] + W2S
DET_OF = {"P0": "W1", "P1": "W2b"}  # W1 = x~ + 0 - b (Delta^ = P0), W2b = x~ + 6 (x~ - x~_-6) - b (P1)
COMPARISONS = ([("W2_G_LSTM", "W1", "Q15b", "verdict"), ("W2_G_LSTM", "W2_G_HGB", "Q15b", "descriptive")]
               + [(f"W2_{s}_{m}", "W1", "comparison", "descriptive") for s in SOURCES for m in TAB_DET + SEQ
                  if (s, m) != ("G", "LSTM")])
MODEL_VALUES = set(LEARNED) | {"-"}
SEED_VALUES = {"-", "mean"} | {str(s) for s in SEEDS}
OLD_RE = re.compile(r"m12_(7|8|9|10|11|12|13|14)(?![0-9])")
DS_COLS = ["split", "node_id", "timestamp_utc", "soil20_meas", "soil40_meas", "soil60_meas", "tilt_meas", "rain_bin_mm",
           "label20", "label40", "label60", "packet_lost", "theta20_true", "theta40_true", "theta60_true", "D_true_mm",
           "danger", "failed_at_utc", "provenance", "rain_source", "rain_site", "rain_year"]
DS_SPLITS = ["TRAIN_M", "TRAIN_G", "VAL", "TEST_IN", "TEST_OUT"]
LOG = []
EPOCHS = FIT_HP["max_epochs"]  # smoke stage only: 1


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    LOG.append(line)
    print(line, flush=True)


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_csv(df, name):
    df.to_csv(os.path.join(OUT, P + name), index=False, lineterminator="\n")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def seed_label(model, seed=None):
    """G6 seed column: 'mean' for the seed-averaged forecast, the seed for one member, 17 for the fixed-seed trees."""
    if model in ("-", "P0", "P1", "Ridge"):
        return "-"
    if model in ["MLP"] + SEQ:
        return "mean" if seed is None else str(seed)
    return "17"


def rs_of(src):
    return {"M": RS_MARKOV, "G": RS_GPM, "Real": RS_REAL}.get(src, RS_GPM)


# ----------------------------------------------------------------------------- models
class SeedMean:
    """Forecast of a model = mean over its seeds (plan section 3)."""

    def __init__(self, members):
        self.members = members

    def predict(self, F):
        return np.mean([m.predict(F) for m in self.members], axis=0)


def make_mlp(seed):
    return make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler(),
                         MLPRegressor(**MLP_HP, random_state=seed))


TAB_NEW = {"XGB": lambda: XGBRegressor(**XGB_HP), "LGBM": lambda: LGBMRegressor(**LGBM_HP),
           "HGB-L1": lambda: HistGradientBoostingRegressor(**HGB_L1_HP)}


class RNN(nn.Module):
    """2 recurrent layers, 64 units, dropout 0.1 between them; last hidden state -> Linear(64, 1)."""

    def __init__(self, cell):
        super().__init__()
        self.rnn = cell(len(CHANNELS), RNN_HP["hidden_size"], num_layers=RNN_HP["num_layers"], dropout=RNN_HP["dropout"],
                        batch_first=True)
        self.head = nn.Linear(RNN_HP["hidden_size"], 1)

    def forward(self, x):
        o, _ = self.rnn(x)
        return self.head(o[:, -1]).squeeze(-1)


class TCNBlock(nn.Module):
    """Residual block: 2 causal Conv1d (left padding), ReLU, dropout; 1x1 conv on the skip when channels change."""

    def __init__(self, cin, cout, d):
        super().__init__()
        k, p = TCN_HP["kernel_size"], TCN_HP["dropout"]
        pad = (k - 1) * d
        self.net = nn.Sequential(nn.ConstantPad1d((pad, 0), 0.0), nn.Conv1d(cin, cout, k, dilation=d), nn.ReLU(),
                                 nn.Dropout(p), nn.ConstantPad1d((pad, 0), 0.0), nn.Conv1d(cout, cout, k, dilation=d),
                                 nn.ReLU(), nn.Dropout(p))
        self.res = nn.Conv1d(cin, cout, 1) if cin != cout else nn.Identity()

    def forward(self, x):
        return torch.relu(self.net(x) + self.res(x))


class TCN(nn.Module):
    def __init__(self):
        super().__init__()
        c = TCN_HP["channels"]
        self.blocks = nn.Sequential(*[TCNBlock(len(CHANNELS) if j == 0 else c, c, d)
                                      for j, d in enumerate(TCN_HP["dilations"])])
        self.head = nn.Linear(c, 1)

    def forward(self, x):
        return self.head(self.blocks(x.transpose(1, 2))[:, :, -1]).squeeze(-1)


def build_net(kind):
    return {"LSTM": lambda: RNN(nn.LSTM), "GRU": lambda: RNN(nn.GRU), "TCN": TCN}[kind]()


def check_hp(smoke=False):
    """G4: every hyper-parameter equals the plan tables (plan section 3, addendum section 1); smoke: 1 epoch, 1 seed."""
    for name, mk, hp in (("XGB", TAB_NEW["XGB"], XGB_HP), ("LGBM", TAB_NEW["LGBM"], LGBM_HP),
                         ("HGB-L1", TAB_NEW["HGB-L1"], HGB_L1_HP)):
        got = mk().get_params()
        bad = {k: got.get(k) for k, v in hp.items() if got.get(k) != v}
        assert not bad, f"{name} hyper-parameters differ from the plan: {bad}"
    imp, sc, mlp = make_mlp(17).steps[0][1], make_mlp(17).steps[1][1], make_mlp(17).steps[2][1]
    assert isinstance(imp, SimpleImputer) and imp.strategy == "median" and imp.add_indicator and isinstance(sc, StandardScaler)
    assert all(mlp.get_params()[k] == v for k, v in MLP_HP.items()), "MLP hyper-parameters differ from the plan"
    for kind, cell in (("LSTM", nn.LSTM), ("GRU", nn.GRU)):
        net = build_net(kind)
        r = net.rnn
        assert type(r) is cell and r.num_layers == 2 and r.hidden_size == 64 and r.dropout == 0.1 and r.batch_first
        assert r.input_size == len(CHANNELS) == 8 and net.head.in_features == 64 and net.head.out_features == 1
    net = build_net("TCN")
    convs = [m for b in net.blocks for m in b.net if isinstance(m, nn.Conv1d)]
    drops = [m for b in net.blocks for m in b.net if isinstance(m, nn.Dropout)]
    assert len(net.blocks) == 4 and len(convs) == 8
    assert all(c.kernel_size == (3,) and c.out_channels == 32 for c in convs)
    assert [c.dilation[0] for c in convs] == [1, 1, 2, 2, 4, 4, 8, 8] and all(d.p == 0.1 for d in drops)
    rf = 1 + sum((c.kernel_size[0] - 1) * c.dilation[0] for c in convs)
    assert rf == TCN_HP["receptive_field"] == 61 and rf <= SEQ_LEN
    assert net.head.in_features == 32 and net.head.out_features == 1
    assert FIT_HP["max_epochs"] == 30 and FIT_HP["patience"] == 5 and FIT_HP["batch_size"] == 256 and FIT_HP["lr"] == 1e-3
    assert smoke or (set(SEQ_SEEDS) in (set(SEEDS), set(FALLBACK_SEEDS)) and EPOCHS == 30)
    return {"XGB": XGB_HP, "LGBM": LGBM_HP, "HGB-L1": HGB_L1_HP, "MLP": {**MLP_HP, "pipeline": "SimpleImputer(median, "
            "add_indicator=True) -> StandardScaler -> MLPRegressor", "seeds": SEEDS},
            "LSTM": {**RNN_HP, "head": "Linear(64, 1) on the last step", "seeds": SEQ_SEEDS},
            "GRU": {**RNN_HP, "head": "Linear(64, 1) on the last step", "seeds": SEQ_SEEDS},
            "TCN": {**TCN_HP, "head": "Linear(32, 1) on the last step", "seeds": SEQ_SEEDS},
            "sequence_training": FIT_HP, "sequence_input": {"length": SEQ_LEN, "channels": CHANNELS,
                                                           "standardized": [CHANNELS[j] for j in CONT]},
            "m12_11_models": {k: str(v()) for k, v in m11.MODELS.items()}}


# ----------------------------------------------------------------------------- tabular fits
def pair_blocks(nodes):
    blocks = [m7.pairs(s, H6, np.ones(s["n"], dtype=bool))[:2] for s in nodes]
    return np.vstack([b[0] for b in blocks]), np.concatenate([b[1][:, 2] for b in blocks])


def fit_tabular(train, tlog):
    """XGB, LGBM, HGB-L1 (one fit) and MLP (5 seeds) on the m7.pairs of each source; m12_11 models from m11.fit_all."""
    m11_models, n_pairs = m11.fit_all(train["M"], train["G"])
    tab = {}  # (src, model, seed label) -> estimator
    for (src, name), mdl in m11_models.items():
        tab[(src, name, seed_label(name))] = mdl
    for src in SOURCES:
        F, y = pair_blocks(train[src])
        assert len(F) == n_pairs[src]
        for name, mk in TAB_NEW.items():
            t0 = time.time()
            tab[(src, name, "17")] = mk().fit(F, y)
            tlog.append({"row_type": "fit", "model": name, "train_source": src, "seed": "17", "n_fit": len(F),
                         "time_s": time.time() - t0})
        members = []
        for sd in SEEDS:
            t0 = time.time()
            members.append(make_mlp(sd).fit(F, y))
            mlp = members[-1].steps[-1][1]
            tlog.append({"row_type": "fit", "model": "MLP", "train_source": src, "seed": str(sd), "n_fit": len(F),
                         "stop_epoch": mlp.n_iter_, "time_s": time.time() - t0})
            tab[(src, "MLP", str(sd))] = members[-1]
        tab[(src, "MLP", "mean")] = SeedMean(members)
    return tab, m11_models, n_pairs


def refit_equal(train, tab, val):
    """Addendum section 5 (G2): XGB and LGBM fitted twice give the same forecast (<= 1e-9) on the VAL pairs."""
    out = {}
    Fv = np.vstack([s["F"][m7.pair_t(s, H6, np.ones(s["n"], dtype=bool))] for s in val])
    for src in SOURCES:
        F, y = pair_blocks(train[src])
        for name in ("XGB", "LGBM"):
            d = float(np.max(np.abs(TAB_NEW[name]().fit(F, y).predict(Fv) - tab[(src, name, "17")].predict(Fv))))
            out[f"{src}_{name}"] = d
    return out


# ----------------------------------------------------------------------------- sequence input (plan section 2)
def seq_raw(nd):
    """8 channels on the R0-masked series (as m8.delta_hat); NaN = missing."""
    X = nd["X"]
    ok = ~racd.layer0(X)
    Xm = np.where(ok, X, np.nan)
    C = np.full((nd["n"], len(CHANNELS)), np.nan)
    C[1:, :3] = Xm[1:] - Xm[:-1]
    C[:, 3] = ok.all(axis=1)
    C[:, 4] = nd["rbin"]
    C[:, 5] = nd["since"] / CAP
    C[:, 6], C[:, 7] = nd["hs"], nd["hc"]
    return C, ok[:, 2]


def window_weights(n, t):
    """Number of windows (t - 71 .. t) that contain each bin."""
    w = np.zeros(n + 1)
    np.add.at(w, np.maximum(0, t - SEQ_LEN + 1), 1)
    np.add.at(w, t + 1, -1)
    return np.cumsum(w)[:n]


def seq_stats(items):
    """Mean and SD of each continuous channel over the cells of the TRAIN windows (padding and missing cells excluded)
    and of the target over the TRAIN pairs. items: (node, pair t, target)."""
    s0, s1, s2, ys = np.zeros(len(CONT)), np.zeros(len(CONT)), np.zeros(len(CONT)), []
    for nd, t, y in items:
        C, _ = seq_raw(nd)
        V = C[:, CONT]
        m = ~np.isnan(V)
        W = window_weights(nd["n"], t)[:, None] * m
        V0 = np.where(m, V, 0.0)
        s0 += W.sum(0)
        s1 += (W * V0).sum(0)
        s2 += (W * V0 ** 2).sum(0)
        ys.append(y)
    mu = s1 / s0
    y = np.concatenate(ys)
    return {"mu": mu, "sd": np.sqrt(s2 / s0 - mu ** 2), "y_mu": float(y.mean()), "y_sd": float(y.std()),
            "n_cells": s0.tolist(), "n_pairs": len(y)}


def seq_input(nd, st):
    """Standardized channels, missing -> 0, 71 zero rows of padding; row t of the view = bins t - 71 .. t."""
    C, ok60 = seq_raw(nd)
    C[:, CONT] = (C[:, CONT] - st["mu"]) / st["sd"]
    Z = np.vstack([np.zeros((SEQ_LEN - 1, C.shape[1])), np.nan_to_num(C, nan=0.0)]).astype(np.float32)
    return np.lib.stride_tricks.sliding_window_view(Z, (SEQ_LEN, Z.shape[1]))[:, 0], ok60


def seq_train_set(nodes, st, es_split=True):
    """Training windows at exactly the m7.pair_t pairs (asserted); early-stopping part = TRAIN nodes i = 19-23."""
    parts = {"fit": ([], []), "es": ([], [])}
    for s in nodes:
        F, Y, t = m7.pairs(s, H6, np.ones(s["n"], dtype=bool))
        assert np.array_equal(t, m7.pair_t(s, H6, np.ones(s["n"], dtype=bool)))
        Wv, _ = seq_input(s, st)
        key = "es" if es_split and s["i"] in ES_I else "fit"
        parts[key][0].append(np.ascontiguousarray(Wv[t]))
        parts[key][1].append(((Y[:, 2] - st["y_mu"]) / st["y_sd"]).astype(np.float32))
    return {k: (np.concatenate(x) if x else None, np.concatenate(y) if y else None) for k, (x, y) in parts.items()}


@torch.no_grad()
def net_out(net, Wv, idx):
    out = np.empty(len(idx))
    for a in range(0, len(idx), INFER_BATCH):
        out[a:a + INFER_BATCH] = net(torch.from_numpy(np.ascontiguousarray(Wv[idx[a:a + INFER_BATCH]]))).numpy()
    return out


def train_net(kind, seed, fit, es, tlog, meta):
    """Plan section 3: Adam 1e-3, batch 256, <= 30 epochs, early stopping patience 5 on the ES part, best weights kept
    (no refit). es = (None, None): no early stopping, exactly 30 epochs (addendum 2 section 2)."""
    torch.manual_seed(seed)
    net = build_net(kind)
    opt = torch.optim.Adam(net.parameters(), lr=FIT_HP["lr"])
    gen = torch.Generator().manual_seed(seed)
    Xf, yf = torch.from_numpy(fit[0]), torch.from_numpy(fit[1])
    use_es = es[0] is not None
    idx_es = np.arange(len(es[0])) if use_es else None
    best, best_state, best_ep, bad, t0 = np.inf, None, 0, 0, time.time()
    for ep in range(1, EPOCHS + 1):
        net.train()
        perm = torch.randperm(len(Xf), generator=gen)
        tot = 0.0
        for a in range(0, len(perm), FIT_HP["batch_size"]):
            b = perm[a:a + FIT_HP["batch_size"]]
            opt.zero_grad()
            loss = ((net(Xf[b]) - yf[b]) ** 2).mean()
            loss.backward()
            opt.step()
            tot += loss.item() * len(b)
        net.eval()
        es_loss = float(np.mean((net_out(net, es[0], idx_es) - es[1]) ** 2)) if use_es else np.nan
        tlog.append({"row_type": "epoch", **meta, "model": kind, "seed": str(seed), "epoch": ep,
                     "train_loss": tot / len(perm), "es_loss": es_loss, "elapsed_s": time.time() - t0})
        if not use_es:
            continue
        if es_loss < best:
            best, best_ep, bad, best_state = es_loss, ep, 0, copy.deepcopy(net.state_dict())
        else:
            bad += 1
            if bad >= FIT_HP["patience"]:
                break
    if best_state is not None:
        net.load_state_dict(best_state)
    net.eval()
    info = {"best_epoch": best_ep if use_es else ep, "stop_epoch": ep, "early_stopping": use_es,
            "time_s": time.time() - t0, "n_fit": len(Xf), "n_es": len(idx_es) if use_es else 0}
    tlog.append({"row_type": "fit", **meta, "model": kind, "seed": str(seed), **info})
    return net, info


def fit_sequence(train, stats_by, tlog):
    """LSTM, GRU, TCN x sources x seeds; seed-major order, so the dev run can project the full run time."""
    sets = {src: seq_train_set(train[src], stats_by[src]) for src in SOURCES}
    for src in SOURCES:
        n_all = len(sets[src]["fit"][0]) + len(sets[src]["es"][0])
        assert n_all == stats_by[src]["n_pairs"]
    nets, t0 = {}, time.time()
    for r, seed in enumerate(SEQ_SEEDS):
        for src in SOURCES:
            for kind in SEQ:
                nets[(src, kind, seed)], info = train_net(kind, seed, sets[src]["fit"], sets[src]["es"], tlog,
                                                          {"train_source": src, "real_node": "-"})
                log(f"trained {kind} {src} seed {seed}: best epoch {info['best_epoch']}, stop {info['stop_epoch']}, "
                    f"{info['time_s']:.0f} s")
        if r == 0:
            el = time.time() - t0
            log(f"sequence training round 1 took {el:.0f} s; projected sequence training {el * len(SEQ_SEEDS):.0f} s "
                f"for {len(SEQ_SEEDS)} seeds")
    return nets, sets


def seq_dhat(nodes, nets, stats_by, seeds, pair_seeds=True):
    """Delta^ of every sequence model at every t with valid 60 cm after R0 (as m8.delta_hat), mean over seeds; per-seed
    values at the m7.pair_t pairs."""
    dh, per = {}, {}
    for s in nodes:
        t = m7.pair_t(s, H6, np.ones(s["n"], dtype=bool))
        for src in SOURCES:
            Wv, ok60 = seq_input(s, stats_by[src])
            idx = np.flatnonzero(ok60)
            pos = np.searchsorted(idx, t)
            assert np.array_equal(idx[pos], t), "a pair t without valid 60 cm after R0"
            for kind in SEQ:
                acc = np.zeros(len(idx))
                for seed in seeds:
                    p = net_out(nets[(src, kind, seed)], Wv, idx) * stats_by[src]["y_sd"] + stats_by[src]["y_mu"]
                    acc += p
                    if pair_seeds:
                        per[(s["node"], src, kind, str(seed))] = p[pos]
                out = np.full(s["n"], np.nan)
                out[idx] = acc / len(seeds)
                dh[(s["node"], src, kind)] = out
    return dh, per


# ----------------------------------------------------------------------------- scores and MAE
def scores15(nd, det_models, dh):
    """m11.scores (W1, W2b, W3, tabular W2; unchanged) + the sequence W2 = x~ + Delta^ - b (as W2 in m8.rel_scores)."""
    out, aux = m11.scores(nd, det_models)
    for src in SOURCES:
        for kind in SEQ:
            d = dh[(nd["node"], src, kind)]
            out[f"W2_{src}_{kind}"] = aux["xt"] + d - aux["b"]
            aux["dhats"][f"{src}_{kind}"] = d
    return out, aux


def node_errors(nodes, tab, dh, per):
    """Per node x forecaster x subset: n pairs and sum |error| at 60 cm, 6 h, on the m7.pair_t pairs (as m11.forecast_mae)."""
    rows = []
    for s in nodes:
        t = m7.pair_t(s, H6, np.ones(s["n"], dtype=bool))
        if not len(t):
            continue
        X = s["X"]
        x0, y = X[t, 2], X[t + H6, 2]
        preds = {("P0", "-", "-"): x0, ("P1", "-", "-"): np.clip(x0 + H6 * (x0 - X[t - 6, 2]) / 6, 0, 100)}
        for (src, name, sl), mdl in tab.items():
            preds[(name, src, sl)] = np.clip(x0 + mdl.predict(s["F"][t]), 0, 100)
        for src in SOURCES:
            for kind in SEQ:
                preds[(kind, src, "mean")] = np.clip(x0 + dh[(s["node"], src, kind)][t], 0, 100)
                for seed in SEQ_SEEDS:
                    preds[(kind, src, str(seed))] = np.clip(x0 + per[(s["node"], src, kind, str(seed))], 0, 100)
        dry = s["since"][t] >= CAP
        for (model, src, sl), v in preds.items():
            e = np.abs(y - v)
            for sub, msk in (("all", np.ones(len(e), dtype=bool)), ("dry", dry), ("rain24h", ~dry)):
                rows.append({"node_id": s["node"], "group": s["group"], "predictor": model if model in DET_OF else "H",
                             "model": "-" if model in DET_OF else model, "train_source": src, "seed": sl,
                             "subset": sub, "n_pairs": int(msk.sum()), "sum_abs_err": float(e[msk].sum()),
                             "mae": float(e[msk].mean()) if msk.any() else np.nan})
    df = pd.DataFrame(rows)
    df["name"] = np.where(df["predictor"] == "H", df["model"], df["predictor"])
    return df


def pooled(df, keys):
    g = df.groupby(keys, sort=False)[["n_pairs", "sum_abs_err"]].sum().reset_index()
    g["mae"] = np.where(g["n_pairs"] > 0, g["sum_abs_err"] / g["n_pairs"].where(g["n_pairs"] > 0), np.nan)
    return g


def is_final(model, seed):
    """The forecast of a model: the seed mean for MLP and the sequence models, the single fit otherwise."""
    return seed == "mean" if model in STOCH else seed in ("-", "17")


def final(df):
    stoch = df["model"].isin(STOCH)
    return df[(stoch & (df["seed"] == "mean")) | (~stoch & df["seed"].isin(["-", "17"]))]


def m11_mae_match(test, m11_models, ne):
    """G2: m11.forecast_mae (P0, P1, HGB/RF/Ridge refit) equals m12_11_forecast_mae.csv (<= 1e-9); and the pooled node
    table of this script equals m11.forecast_mae for every tabular model."""
    ref = pd.read_csv(os.path.join(M11_DIR, "m12_11_forecast_mae.csv"), keep_default_na=False, na_values=[""])
    new = m11.forecast_mae(test, m11_models)
    key = ["group", "predictor", "train_source", "model", "subset"]
    j = ref.merge(new, on=key, suffixes=("_ref", "_new"), how="outer", indicator=True)
    both = (j["_merge"] == "both").all()
    d = np.abs(j["mae_ref"] - j["mae_new"]).max()
    n_ok = bool((j["n_pairs_ref"] == j["n_pairs_new"]).all())
    mine = pooled(final(ne), ["group", "predictor", "train_source", "model", "subset"])
    jj = new.merge(mine, on=key, suffixes=("_m11", "_mine"))
    d2 = float(np.abs(jj["mae_m11"] - jj["mae_mine"]).max())
    return {"rows": len(ref), "rows_matched": bool(both), "max_abs_mae_diff": float(d), "n_pairs_equal": n_ok,
            "pass": bool(both and n_ok and d <= 1e-9), "node_table_vs_m11_forecast_mae_max_diff": d2,
            "node_table_consistent": bool(len(jj) == len(new) and d2 <= 1e-9)}


# ----------------------------------------------------------------------------- comparison (addendum section 3)
def holm(p):
    p = np.asarray(p, dtype=float)
    o = np.argsort(p)
    adj = np.empty(len(p))
    run = 0.0
    for r, i in enumerate(o):
        run = max(run, min(1.0, (len(p) - r) * p[i]))
        adj[i] = run
    return adj


def node_matrix(ne, src, subset, groups):
    """48 nodes x 12 forecasters (MAE per node); P0, P1 have no source."""
    x = final(ne)
    x = x[(x["subset"] == subset) & x["group"].isin(groups) & ((x["train_source"] == src) | (x["predictor"] != "H"))]
    return x.pivot_table(index="node_id", columns="name", values="mae", aggfunc="first")[PREDICTORS]


def mean_ranks(M):
    M = M.dropna()
    R = np.vstack([stats.rankdata(r) for r in M.to_numpy()])
    return pd.Series(R.mean(axis=0), index=M.columns), R


def boot_diff(ne_g, name, src, rng_seed=m8.BOOT_SEED):
    """Node bootstrap (2000, rng(17)) of pooled MAE(model) - MAE(P0); same pairs for both."""
    a = ne_g[(ne_g["name"] == name) & ((ne_g["train_source"] == src) | (ne_g["predictor"] != "H"))].set_index("node_id")
    b = ne_g[ne_g["name"] == "P0"].set_index("node_id").loc[a.index]
    sa, sb, n = a["sum_abs_err"].to_numpy(), b["sum_abs_err"].to_numpy(), a["n_pairs"].to_numpy()
    rng = np.random.default_rng(rng_seed)
    ix = rng.integers(0, len(n), (m8.N_BOOT, len(n)))
    d = (sa[ix].sum(1) - sb[ix].sum(1)) / n[ix].sum(1)
    return float((sa.sum() - sb.sum()) / n.sum()), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def comparison(ne, agg, verdicts):
    """model_comparison rows, Friedman / Nemenyi, Wilcoxon-Holm vs P0, bootstrap; G source tested, M descriptive."""
    fin = final(ne)
    groups = {"TEST_IN": ["TEST_IN"], "TEST_OUT": ["TEST_OUT"], "ALL": list(TEST_GROUPS)}
    Mall = node_matrix(ne, "G", "all", TEST_GROUPS)
    assert not Mall.isna().any().any(), "a TEST node without valid pairs"
    fr = stats.friedmanchisquare(*[Mall[c].to_numpy() for c in PREDICTORS])
    ranks_all, _ = mean_ranks(Mall)
    k, N = len(PREDICTORS), len(Mall.dropna())
    q = float(stats.studentized_range.ppf(0.95, k, np.inf) / np.sqrt(2))
    cd = q * np.sqrt(k * (k + 1) / (6 * N))
    order = ranks_all.sort_values()
    nem = [{"a": a, "b": b, "rank_diff": float(abs(ranks_all[a] - ranks_all[b])),
            "significant": bool(abs(ranks_all[a] - ranks_all[b]) > cd)}
           for i, a in enumerate(PREDICTORS) for b in PREDICTORS[i + 1:]]
    top2 = list(order.index[:2])
    fried = {"statistic": float(fr.statistic), "p_value": float(fr.pvalue), "k": k, "n_nodes": N,
             "significant": bool(fr.pvalue < 0.05), "mean_rank": {c: float(v) for c, v in ranks_all.items()},
             "nemenyi_q_alpha_0.05": q, "critical_difference": float(cd),
             "nemenyi_pairs": nem if fr.pvalue < 0.05 else None,
             "rank1_rank2": {"rank1": top2[0], "rank2": top2[1], "rank_diff": float(order.iloc[1] - order.iloc[0]),
                             "significant": bool(order.iloc[1] - order.iloc[0] > cd) if fr.pvalue < 0.05 else False},
             "train_source": "G", "subset": "all", "provenance": PROV_SIM, "rain_source": RS_GPM}
    wil = {}
    for c in PREDICTORS[1:]:
        d = (Mall[c] - Mall["P0"]).to_numpy()
        w = stats.wilcoxon(d, alternative="two-sided")
        wil[c] = {"p": float(w.pvalue), "stat": float(w.statistic), "median_diff": float(np.median(d))}
    adj = holm([wil[c]["p"] for c in PREDICTORS[1:]])
    for c, a in zip(PREDICTORS[1:], adj):
        lab = ("BETTER_THAN_P0" if a < 0.05 and wil[c]["median_diff"] < 0 else
               "WORSE_THAN_P0" if a < 0.05 and wil[c]["median_diff"] > 0 else "NO_DIFFERENCE")
        wil[c].update(p_holm=float(a), label=lab)
    rows, boots = [], []
    seedmm = pooled(ne[ne["model"].isin(STOCH) & (ne["seed"] != "mean")],
                    ["group", "name", "train_source", "seed", "subset"])
    for src in SOURCES:
        for gname, gl in groups.items():
            sub = fin[fin["group"].isin(gl)]
            pm = pooled(sub, ["name", "train_source", "subset"])
            Mg = node_matrix(ne, src, "all", gl)
            rk, _ = mean_ranks(Mg)
            for c in PREDICTORS:
                if src == "M" and c in DET_OF:
                    continue  # P0, P1 rows once (source G block)
                ts_ = "-" if c in DET_OF else src
                pr = pm[(pm["name"] == c) & (pm["train_source"] == ts_)].set_index("subset")["mae"]
                node_mae = Mg[c]
                row = {"predictor": c, "model": "-" if c in DET_OF else c, "train_source": ts_, "seed": seed_label(c),
                       "group": gname, "n_nodes": int(node_mae.notna().sum()), "mae_pairs": pr.get("all"),
                       "mae_node_median": float(node_mae.median()), "mae_dry": pr.get("dry"),
                       "mae_rain24h": pr.get("rain24h"), "mean_rank": float(rk[c])}
                if c != "P0":
                    diff, lo, hi = boot_diff(sub[sub["subset"] == "all"], c, src)
                    row.update(diff_vs_p0=diff, diff_ci95_lo=lo, diff_ci95_hi=hi)
                    boots.append({"group": gname, "model": row["model"], "predictor": c, "train_source": ts_,
                                  "seed": row["seed"], "subset": "all", "diff_mae_vs_p0": diff, "ci95_lo": lo,
                                  "ci95_hi": hi, "n_nodes": row["n_nodes"], "n_boot": m8.N_BOOT})
                if c in ["MLP"] + SEQ and gname != "ALL":
                    s_ = seedmm[(seedmm["name"] == c) & (seedmm["train_source"] == src) & (seedmm["group"] == gname)
                                & (seedmm["subset"] == "all")]["mae"]
                    row.update(mae_seed_min=float(s_.min()), mae_seed_max=float(s_.max()), n_seeds=len(s_))
                if src == "G" and gname == "ALL" and c != "P0":
                    row.update(wilcoxon_p=wil[c]["p"], wilcoxon_p_holm=wil[c]["p_holm"], label_vs_p0=wil[c]["label"],
                               node_median_diff_vs_p0=wil[c]["median_diff"])
                det = DET_OF.get(c, f"W2_{src}_{c}" if c in TAB_DET + SEQ else None)
                if det and gname != "ALL":
                    a = agg[(gname, det)]
                    row.update(detector=det, detection_rate=a["detection_rate"], fa_per_30d=a["fa_per_30d"],
                               fa_time_frac=a["fa_time_frac"])
                    v = verdicts.get((det, "W1"))
                    if v:
                        g = v["groups"][gname]
                        row.update(paired_n_vs_w1=g["n_paired"], paired_median_diff_vs_w1_h=g["median_diff_h"],
                                   q2p_verdict_vs_w1=v["verdict"])
                rows.append({**row, "provenance": PROV_SIM, "rain_source": RS_GPM})
    return pd.DataFrame(rows), pd.DataFrame(boots), fried, wil, Mall


# ----------------------------------------------------------------------------- TSTR (addendum 2 section 2)
def tstr(real, tab, nets, stats_by, tlog):
    """Sim = the TRAIN-M models (no refit); Real = every model refit on the TRAIN half of the same real node (as S0 of
    m12_7). Scored on the m7.pair_t pairs of the real TEST half, 60 cm, 6 h."""
    rows, leak = [], {}
    for name, nd in real.items():
        n, X = nd["n"], nd["X"]
        idx = np.arange(n)
        t_te = m7.pair_t(nd, H6, nd["test"])
        x0, y = X[t_te, 2], X[t_te + H6, 2]
        test_start = int(np.flatnonzero(nd["test"])[0])
        F_te = nd["F"][t_te]

        def tab_pred(mdl):  # a real half without valid pair (dev pipeline test) gives an empty forecast
            return mdl.predict(F_te) if len(F_te) else np.zeros(0)
        preds = {("P0", "-", "-"): x0, ("P1", "-", "-"): np.clip(x0 + H6 * (x0 - X[t_te - 6, 2]) / 6, 0, 100)}
        for (src, model, sl), mdl in tab.items():
            if src == "M":
                preds[(model, "Sim", sl)] = np.clip(x0 + tab_pred(mdl), 0, 100)
        Wv, _ = seq_input(nd, stats_by["M"])
        for kind in SEQ:
            ps = [net_out(nets[("M", kind, sd)], Wv, t_te) * stats_by["M"]["y_sd"] + stats_by["M"]["y_mu"]
                  for sd in SEQ_SEEDS]
            for sd, p in zip(SEQ_SEEDS, ps):
                preds[(kind, "Sim", str(sd))] = np.clip(x0 + p, 0, 100)
            preds[(kind, "Sim", "mean")] = np.clip(x0 + np.mean(ps, axis=0), 0, 100)
        # Real: TRAIN half only (G9)
        F, Y, t_tr = m7.pairs(nd, H6, nd["train"])
        y_tr = Y[:, 2]
        meta = {"train_source": "Real", "real_node": name}
        for mname, mk in [("HGB", m11.MODELS["HGB"]), ("RF", m11.MODELS["RF"]), ("Ridge", m11.MODELS["Ridge"])] + \
                list(TAB_NEW.items()):
            t0 = time.time()
            mdl = mk().fit(F, y_tr)
            tlog.append({"row_type": "fit", **meta, "model": mname, "seed": seed_label(mname), "n_fit": len(F),
                         "time_s": time.time() - t0})
            preds[(mname, "Real", seed_label(mname))] = np.clip(x0 + tab_pred(mdl), 0, 100)
        members = []
        for sd in SEEDS:
            t0 = time.time()
            members.append(make_mlp(sd).fit(F, y_tr))
            tlog.append({"row_type": "fit", **meta, "model": "MLP", "seed": str(sd), "n_fit": len(F),
                         "stop_epoch": members[-1].steps[-1][1].n_iter_, "time_s": time.time() - t0})
            preds[("MLP", "Real", str(sd))] = np.clip(x0 + tab_pred(members[-1]), 0, 100)
        preds[("MLP", "Real", "mean")] = np.clip(x0 + tab_pred(SeedMean(members)), 0, 100)
        st = seq_stats([(nd, t_tr, y_tr)])
        train_end = int(nd["train"].sum())
        assert nd["train"][:train_end].all() and not nd["train"][train_end:].any()
        cut = int((1 - REAL_ES_FRAC) * train_end)
        t_fit = m7.pair_t(nd, H6, nd["train"] & (idx < cut))
        t_es = m7.pair_t(nd, H6, nd["train"] & (idx >= cut))
        use_es = len(t_es) >= REAL_ES_MIN
        if not use_es:
            t_fit = t_tr
        Wr, _ = seq_input(nd, st)

        def part(t):
            return (np.ascontiguousarray(Wr[t]),
                    ((X[t + H6, 2] - X[t, 2] - st["y_mu"]) / st["y_sd"]).astype(np.float32))
        fit = part(t_fit)
        es = part(t_es) if use_es else (None, None)
        for kind in SEQ:
            ps = []
            for sd in SEQ_SEEDS:
                net, info = train_net(kind, sd, fit, es, tlog, meta)
                ps.append(net_out(net, Wr, t_te) * st["y_sd"] + st["y_mu"])
                preds[(kind, "Real", str(sd))] = np.clip(x0 + ps[-1], 0, 100)
            preds[(kind, "Real", "mean")] = np.clip(x0 + np.mean(ps, axis=0), 0, 100)
        used = np.r_[t_tr, t_fit, t_es if use_es else []].astype(int)
        leak[name] = {"train_end_bin": train_end, "test_start_bin": test_start,
                      "max_bin_used_in_training": int(used.max() + H6) if len(used) else -1,
                      "n_train_pairs": len(t_tr), "n_seq_fit_pairs": len(t_fit), "n_seq_es_pairs": len(t_es),
                      "seq_early_stopping": use_es, "n_test_pairs": len(t_te),
                      "ok": bool(len(used) == 0 or used.max() + H6 < test_start)}
        dry = nd["since"][t_te] >= CAP
        for (model, src, sl), v in preds.items():
            e = np.abs(y - v)
            rows.append({"real_node": name, "predictor": model if model in DET_OF else "H",
                         "name": model, "model": "-" if model in DET_OF else model, "train_source": src, "seed": sl,
                         "n_pairs": len(e), "n_dry": int(dry.sum()), "sum_abs_err": float(e.sum()),
                         "mae": float(e.mean()) if len(e) else np.nan, "provenance": PROV_REAL, "rain_source": RS_REAL})
        log(f"TSTR {name}: {len(t_te)} TEST pairs ({int(dry.sum())} dry), {len(t_tr)} TRAIN pairs, sequence early "
            f"stopping {use_es} ({len(t_es)} ES pairs)")
    df = pd.DataFrame(rows)
    fin = final(df)
    out, ok_by = {}, {}
    for c in LEARNED:
        r = fin[fin["name"] == c].set_index(["real_node", "train_source"])["mae"]
        ok = {nd: bool(r[(nd, "Sim")] <= r[(nd, "Real")]) for nd in real}
        ratio = {nd: float(r[(nd, "Sim")] / r[(nd, "Real")]) if r[(nd, "Real")] > 0 else np.nan for nd in real}
        out[c] = {"sim_le_real": ok, "ratio_tstr_trtr": ratio, "TSTR_OK": all(ok.values())}
    n_ok = sum(v["TSTR_OK"] for v in out.values())
    per_node = {nd: sum(out[c]["sim_le_real"][nd] for c in LEARNED) for nd in real}
    e3 = "SUPPORTED" if n_ok >= 5 else "PARTIAL" if any(v >= 5 for v in per_node.values()) else "NOT_SUPPORTED"
    df["ratio_tstr_trtr"] = [out[r.name]["ratio_tstr_trtr"][r.real_node] if r.name in out and r.train_source == "Sim"
                             and is_final(r.model, r.seed) else np.nan for r in df.itertuples()]
    df["tstr_ok"] = [out[r.name]["TSTR_OK"] if r.name in out and is_final(r.model, r.seed) and r.train_source != "-"
                     else None for r in df.itertuples()]
    return df, {"models": out, "n_tstr_ok": n_ok, "n_models": len(LEARNED), "sim_le_real_per_node": per_node,
                "E3": e3}, leak


def rank_agreement(ne, tdf, fried):
    """Addendum 2 section 3: E4a (Friedman), stability (TEST-in vs TEST-out, G), agreement sim (M, TEST-in, dry) vs
    real (Sim source, MAE pooled over both real nodes) with a node bootstrap (2000, rng(17))."""
    rin, _ = mean_ranks(node_matrix(ne, "G", "all", ["TEST_IN"]))
    rout, _ = mean_ranks(node_matrix(ne, "G", "all", ["TEST_OUT"]))
    tau_st = stats.kendalltau(rin[PREDICTORS], rout[PREDICTORS])
    Ms = node_matrix(ne, "M", "dry", ["TEST_IN"]).dropna()
    rs, R = mean_ranks(Ms)
    fin = final(tdf)
    fin = fin[(fin["train_source"] == "Sim") | (fin["train_source"] == "-")]
    pr = fin.groupby("name")[["sum_abs_err", "n_pairs"]].sum()
    real_mae = (pr["sum_abs_err"] / pr["n_pairs"])[PREDICTORS]
    real_rank = pd.Series(stats.rankdata(real_mae.to_numpy()), index=PREDICTORS)
    tau = stats.kendalltau(rs[PREDICTORS], real_rank)
    rng = np.random.default_rng(m8.BOOT_SEED)
    taus = []
    for _ in range(m8.N_BOOT):
        ix = rng.integers(0, len(R), len(R))
        taus.append(stats.kendalltau(R[ix].mean(axis=0), real_rank.to_numpy()).statistic)
    taus = np.array(taus, dtype=float)
    lo, hi = float(np.nanpercentile(taus, 2.5)), float(np.nanpercentile(taus, 97.5))
    e4b = "RANK_AGREES" if tau.statistic >= 0.5 and not (lo <= 0 <= hi) else "RANK_DIFFERS"
    return {"E4a": "DISCRIMINATES" if fried["p_value"] < 0.05 else "NOT_DISCRIMINATES",
            "friedman_p": fried["p_value"],
            "stability_test_in_vs_test_out": {"kendall_tau": float(tau_st.statistic), "p": float(tau_st.pvalue),
                                              "mean_rank_test_in": rin[PREDICTORS].to_dict(),
                                              "mean_rank_test_out": rout[PREDICTORS].to_dict(),
                                              "train_source": "G", "role": "descriptive"},
            "agreement_sim_vs_real": {"kendall_tau": float(tau.statistic), "p": float(tau.pvalue),
                                      "ci95_node_bootstrap": [lo, hi], "n_boot": m8.N_BOOT,
                                      "n_boot_nan": int(np.isnan(taus).sum()), "n_sim_nodes": len(R),
                                      "sim_mean_rank": rs[PREDICTORS].to_dict(), "real_rank": real_rank.to_dict(),
                                      "real_mae_pooled": real_mae.to_dict(),
                                      "sim": "train_source M, TEST-in nodes, dry pairs (since >= 144)",
                                      "real": "train_source Sim (TRAIN-M models), Pukrongta TEST half, MAE pooled over "
                                              "Node1 and Node2", "threshold_tau": 0.5,
                                      "note": "2 real nodes: no interval on the real side"},
            "E4b": e4b, "provenance": [PROV_SIM, PROV_REAL]}


# ----------------------------------------------------------------------------- dataset (addendum 2 section 1)
def dataset_frame(nd, split, win):
    p, n = nd["params"], nd["n"]
    gpm = split != "TRAIN_M"
    tf = pd.Timestamp(p["t_f_utc"]) if p["t_f_utc"] else pd.NaT
    X, th = nd["X"], nd["theta"]
    assert len(th) == n and len(nd["D"]) == n and len(nd["rain_input"]) >= n
    df = pd.DataFrame({
        "split": split, "node_id": nd["node"], "timestamp_utc": nd["index"],
        "soil20_meas": X[:, 0], "soil40_meas": X[:, 1], "soil60_meas": X[:, 2], "tilt_meas": nd["tilt"],
        "rain_bin_mm": nd["rain_input"][:n],
        "label20": nd["labs"][:, 0].astype(str), "label40": nd["labs"][:, 1].astype(str),
        "label60": nd["labs"][:, 2].astype(str), "packet_lost": np.isnan(nd["raindrop"]),
        "theta20_true": th[:, 0], "theta40_true": th[:, 1], "theta60_true": th[:, 2], "D_true_mm": nd["D"],
        "danger": th[:, 2] >= p["theta_crit"],
        "failed_at_utc": pd.Series([tf] * n, dtype="datetime64[ns, UTC]"),
        "provenance": PROV_SIM, "rain_source": DS_RS["GPM" if gpm else "MARKOV"],
        "rain_site": win["site"] if gpm else None,
        "rain_year": pd.array([int(win["year"]) if gpm else pd.NA] * n, dtype="Int64")})
    return df[DS_COLS]


def ds_node(split, i, sb, nr, wins, gpm):
    if split == "TRAIN_M":
        return m10.make_node_vn(i, sb, nr)  # m12_7 Markov node with its rain (equal to m8.make_node; checked)
    return m11.make_node_11(i, sb, nr, wins[f"{m11.PREFIX}{sb + i}"], gpm)


def ds_specs(sets):
    specs = [("TRAIN_M", i, 3000) for i in range(24)]
    for st in DS_SPLITS[1:]:
        a, b = m11.SET_IDX[st]
        specs += [(st, i, sb) for sb in sets[st] for i in range(a, b)]
    return specs


def export_dataset(nodes_by, wins, specs, nr, gpm, sets, years, commits):
    d = os.path.join(OUT, "dataset")
    os.makedirs(d, exist_ok=True)
    files, all_nodes = {}, []
    for split in DS_SPLITS:
        nds = nodes_by[split]
        frames = [dataset_frame(s, split, wins.get(s["node"])) for s in nds]
        df = pd.concat(frames, ignore_index=True)
        fn = f"{P}dataset_{split.lower()}.parquet"
        df.to_parquet(os.path.join(d, fn), index=False)
        files[fn] = {"split": split, "rows": len(df), "nodes": len(nds), "n_failed": int(sum(s["failed"] for s in nds)),
                     "seeds": sorted(int(s["seed"]) for s in nds), "danger_bins": int(df["danger"].sum()),
                     "packet_lost_frac": float(df["packet_lost"].mean())}
        del df, frames
        all_nodes += [{**s["params"], "split": split, "provenance": PROV_SIM} for s in nds]
    ndf = pd.DataFrame(all_nodes)
    for c in ndf.columns:
        if ndf[c].dtype == object:
            ndf[c] = ndf[c].astype(str)
    fn = f"{P}dataset_nodes.parquet"
    ndf.to_parquet(os.path.join(d, fn), index=False)
    files[fn] = {"split": "ALL", "rows": len(ndf), "nodes": len(ndf)}
    for fn in files:
        files[fn]["sha256"] = sha256(os.path.join(d, fn))
    man = {"name": "LEWS-Sim v0", "task": "m12_15", "files": files, "columns": DS_COLS,
           "node_sets_seed_bases": {**{k: v for k, v in sets.items()}, "TRAIN_M": [3000]}, "years": years,
           "commits": commits, "generator": "experiments/iot/m12/run_m12_15_deep_baselines.py (simulator m12_10 "
                                            "simulate_node_vn, m12_7 simulate_node)",
           "noise_ranges": nr, "gpm_sha256_lf": {**m10.GPM_SHA256_LF, **m11.GPM_NEW_SHA256_LF},
           "provenance": PROV_SIM, "rain_source_values": list(DS_RS.values()), "operational_use": "not allowed",
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "pyarrow")}}
    write_text(os.path.join(d, P + "dataset_manifest.json"), json.dumps(man, indent=2, default=str) + "\n")
    return man, ndf


def g8_check(specs, nr, wins, gpm, man):
    """Addendum 2 G8: 3 nodes drawn with rng(17) regenerated from seed equal the parquet in every column (NaN-aware);
    manifest SHA256 equal the files."""
    d = os.path.join(OUT, "dataset")
    pick = np.random.default_rng(17).choice(len(specs), 3, replace=False)
    res = []
    for k in pick:
        split, i, sb = specs[int(k)]
        nd = ds_node(split, i, sb, nr, wins, gpm)
        new = dataset_frame(nd, split, wins.get(nd["node"]))
        old = pd.read_parquet(os.path.join(d, f"{P}dataset_{split.lower()}.parquet"),
                              filters=[("node_id", "==", nd["node"])]).reset_index(drop=True)
        try:
            pd.testing.assert_frame_equal(new, old, check_exact=True)
            ok = True
        except AssertionError:
            ok = False
        res.append({"split": split, "node_id": nd["node"], "rows": len(new), "equal": ok})
    sha_ok = {fn: sha256(os.path.join(d, fn)) == v["sha256"] for fn, v in man["files"].items()}
    return {"nodes": res, "sha256_equal": sha_ok, "pass": all(r["equal"] for r in res) and all(sha_ok.values())}


def schema_check(man):
    """E2: every label column of addendum 2 section 1 present and non-null where it must be."""
    d = os.path.join(OUT, "dataset")
    out = {}
    for fn, v in man["files"].items():
        if v["split"] == "ALL":
            continue
        df = pd.read_parquet(os.path.join(d, fn))
        truth = ["theta20_true", "theta40_true", "theta60_true", "D_true_mm", "danger", "label20", "label40", "label60"]
        out[fn] = {"columns_equal": list(df.columns) == DS_COLS,
                   "truth_non_null": bool(df[truth].notna().all().all()),
                   "failed_at_consistent": bool(df.groupby("node_id")["failed_at_utc"].nunique(dropna=False).max() == 1)}
        del df
    nd = pd.read_parquet(os.path.join(d, f"{P}dataset_nodes.parquet"))
    need = ["theta_r_60", "fc_60", "theta_s_60", "k_60", "def_A", "def_n", "def_D0_mm", "def_Dfail_mm", "theta_crit"]
    out["nodes_params_present"] = bool(set(need) <= set(nd.columns))
    return {"files": out, "pass": all(v["columns_equal"] and v["truth_non_null"] and v["failed_at_consistent"]
                                      for k, v in out.items() if k != "nodes_params_present")
            and out["nodes_params_present"]}


def datasheet(man, commits, e, sets):
    rows = "\n".join(f"| `{fn}` | {v['split']} | {v['nodes']} | {v['rows']:,} | {v.get('n_failed', '–')} |"
                     for fn, v in man["files"].items()).replace(",", " ")
    txt = f"""# Datasheet: LEWS-Sim v0 (m12_15)

Theo khung *Datasheets for Datasets* (Gebru và cộng sự, 2021). Tệp này do `run_m12_15_deep_baselines.py` sinh; SHA256,
số dòng và seed của từng tệp nằm trong `{P}dataset_manifest.json`.

**Không dùng cho vận hành.** Đây là dữ liệu mô phỏng của một prototype nghiên cứu, chưa kiểm chứng ngoài thực địa; không
được dùng để ra quyết định cảnh báo cho người hay công trình.

## Mục đích
Bộ dữ liệu cho phép thử chuỗi xử lý IoT cảnh báo sạt lở (QC, dự báo độ ẩm 6 h, cảnh báo) trên các nút LoRaWAN ảo có
**nhãn sự thật** mà dữ liệu thật không có: độ ẩm thật θ ở 20/40/60 cm, trạng thái nguy hiểm (θ₆₀ ≥ θ_cr), thời điểm phá
hủy, nhãn lỗi từng ô và tham số đất, biến dạng của từng nút.

## Thành phần
| Tệp | Tập | Nút | Dòng | Nút phá hủy |
|---|---|---|---|---|
{rows}

Một dòng = một nút × một ô 10 phút (chuỗi dừng tại lúc phá hủy). Cột: {", ".join(f"`{c}`" for c in DS_COLS)}.
`soil*_meas` là số đo (làm tròn 1%, NaN khi mất gói); `label*` theo bộ nhãn m12_7 (`CLEAN`, `AMBIGUOUS_100`,
`FAULT_ZERO`, `FAULT_STARTUP`, `FAULT_GAP`); `rain_bin_mm` là lượng mưa đầu vào của ô (mm), không bị che khi mất gói;
`danger` = θ₆₀ thật ≥ θ_cr của nút; `failed_at_utc` là NaT nếu nút không phá hủy. `timestamp_utc` là đồng hồ mô phỏng bắt
đầu 2025-01-01 00:00 UTC cho mọi nút; ngày thật của cửa sổ mưa GPM nằm ở `rain_year` và cột `start_date` của
`{P}dataset_nodes.parquet`.

## Cách sinh
Bốn lớp, mỗi nút một seed (`numpy.random.default_rng(seed)`):
1. **Mưa:** TRAIN-M dùng chuỗi Markov ướt/khô với cường độ gamma của m12_7 (`rain_source = MARKOV`). Các tập còn lại
   dùng GPM IMERG V07 ngày ở 3 điểm lưới (Yên Bái, Lai Châu, Sơn La), cửa sổ 60 ngày trong mùa mưa, tách thành ô
   10 phút theo dạng trận tam giác (m12_10); TRAIN-G 2017–2018, VAL 2019–2023, TEST 2010–2016.
2. **Thủy văn:** ba bể đất 20/40/60 cm có field capacity, bão hòa, thấm xuống và bốc thoát hơi theo ngày.
3. **Biến dạng:** v = A·max(0, θ₆₀ − θ_crit)ⁿ·(1 + D/D₀); phá hủy khi D ≥ D_fail; góc nghiêng = góc đầu + c·D + nhiễu.
4. **Cảm biến:** offset, 0–3 lần lắp lại (nhảy ±40 điểm), nhiễu AR(1) và gai, kẹt 100 ở 20 cm, mất gói
   Gilbert–Elliott, mất nhiều ngày, số 0 khi khởi động.

Seed: TRAIN-M và TRAIN-G `3000 + i` (i = 0–23; cùng đất, khác mưa); VAL i = 24–31, TEST-in i = 32–39, TEST-out
i = 40–47, mỗi nhóm × `seed_base` {{8000, 8100, 8200}}. Commit: plan `{commits['plan']}`, addendum `{commits['addendum']}`,
addendum 2 `{commits['addendum2']}`, deviations `{commits['deviations']}`, code `{commits['head']}`.

## Phần hiệu chỉnh từ dữ liệu và phần giả định
- **Hiệu chỉnh từ nửa TRAIN của Pukrongta (Node1, Node2):** khoảng tham số nhiễu AR(1), xác suất và độ lớn gai, độ dài
  gai, nhiễu góc nghiêng (phương pháp mô-men mô phỏng, m12_7 D6); các thống kê kênh đo được so với dữ liệu thật trước
  mọi đánh giá (m12_7, `m12_7_realism.csv`).
- **Dữ liệu lịch sử:** mưa ngày GPM IMERG V07 (`HISTORICAL_REMOTE_SENSING`).
- **Giả định:** khoảng tham số đất và thoát nước, bốc thoát hơi, luật biến dạng và θ_crit = θ_s,60 − δ, offset và
  nhảy khi lắp lại, kẹt 100, mất gói và mất nhiều ngày, cách tách mưa ngày thành 10 phút, nhiệt độ và độ ẩm không khí
  (không xuất trong v0).

## Tách tập và lý do
Năm mưa TEST (2010–2016) không có ở TRAIN-G hay VAL; seed VAL/TEST không trùng seed TRAIN. TEST-out khác TEST-in ở tốc
độ thoát nước nằm ngoài khoảng TRAIN, để thử mô hình ngoài miền. VAL chỉ dùng để chọn ngưỡng.

## Giới hạn
- Đáp ứng của độ ẩm với mưa chưa được kiểm chứng với số đo thật lúc mưa (nửa TEST Pukrongta hoàn toàn khô).
- Mất dữ liệu có thể bị đánh giá thấp so với nút thật triển khai dài ngày.
- Không có trạng thái bão hòa trong v0 (θ_s ≤ 98% và không mô phỏng mực nước ngầm).
- Chỉ lớp mưa là của Việt Nam; đất, biến dạng và lớp cảm biến là giả định hoặc chỉnh theo 2 nút ở Thái Lan.
- Các nút dùng chung điểm-năm mưa nên không độc lập hoàn toàn.

## Bằng chứng (m12_15)
E1 (độ giống thật, m12_7): {e['E1']}. E2 (nhãn sự thật): {e['E2']}. E3 (TSTR): {e['E3']}. E4a: {e['E4a']}; E4b: {e['E4b']}.
E3 và E4b chỉ kiểm được chế độ khô.

## Giấy phép và trích dẫn
Nhiễu cảm biến hiệu chỉnh từ bộ dữ liệu LoRaWAN của Pukrongta và cộng sự (CC BY 4.0); mưa từ NASA GPM IMERG V07
(Huffman và cộng sự, NASA GES DISC). Khi dùng bộ dữ liệu, ghi công cả hai nguồn. Việc công bố bộ dữ liệu chưa được quyết
định (addendum 2 mục 1); bộ dữ liệu không được commit vào repo.
"""
    write_text(os.path.join(OUT, "dataset", P + "dataset_datasheet.md"), txt)


# ----------------------------------------------------------------------------- figures
def figures(comp, Mall, fried):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7, "legend.fontsize": 6, "axes.labelsize": 7,
                         "xtick.labelsize": 6, "ytick.labelsize": 6, "pdf.fonttype": 42})
    W = 3.45

    def save(fig, name):
        fig.tight_layout(pad=0.5)
        for ext in ("pdf", "png"):
            fig.savefig(os.path.join(OUT, f"{P}{name}.{ext}"), dpi=200)
        plt.close(fig)

    g = comp[(comp["train_source"].isin(["G", "-"]))]
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.6), sharey=True)
    for ax, grp, title in zip(axes, TEST_GROUPS, ("TEST-in", "TEST-out")):
        x = g[g["group"] == grp].set_index("predictor").loc[PREDICTORS[::-1]]
        ax.barh(range(len(x)), x["mae_pairs"], color=["#C44E52" if c == "P0" else "#4C72B0" for c in x.index])
        ax.axvline(float(x.loc["P0", "mae_pairs"]), color="k", lw=0.7, ls="--")
        ax.set_yticks(range(len(x)))
        ax.set_yticklabels(x.index)
        ax.set_title(title)
        ax.set_xlabel("MAE 6 h, 60 cm (điểm %)")
    save(fig, "fig_mae")
    fig, ax = plt.subplots(figsize=(W, 2.4))
    ax.boxplot([Mall[c].dropna().to_numpy() for c in PREDICTORS], showfliers=False, widths=0.6)
    ax.axhline(float(Mall["P0"].median()), color="#C44E52", lw=0.8, ls="--", label="trung vị P0")
    ax.set_xticks(range(1, len(PREDICTORS) + 1))
    ax.set_xticklabels(PREDICTORS, rotation=45, ha="right")
    ax.set_ylabel("MAE theo nút (48 nút TEST)")
    ax.legend(frameon=False)
    save(fig, "fig_node_box")
    if fried["significant"]:
        r = pd.Series(fried["mean_rank"]).sort_values()
        cd = fried["critical_difference"]
        fig, ax = plt.subplots(figsize=(W, 1.9))
        lo, hi = 1, len(PREDICTORS)
        ax.hlines(0, lo, hi, color="k", lw=0.7)
        for k in range(lo, hi + 1):
            ax.vlines(k, -0.05, 0.05, color="k", lw=0.5)
            ax.text(k, 0.12, str(k), ha="center")
        for j, (c, v) in enumerate(r.items()):
            y = -0.25 - 0.13 * (j % 6)
            ax.plot([v, v], [0, y], color="0.4", lw=0.5)
            ax.text(v, y - 0.02, c, ha="center", va="top", fontsize=5.5)
        ax.plot([lo, lo + cd], [0.35, 0.35], color="#C44E52", lw=1.5)
        ax.text(lo + cd / 2, 0.42, f"CD = {cd:.2f}".replace(".", ","), ha="center", color="#C44E52")
        vals = r.to_numpy()
        lines, y = [], -1.15
        for i in range(len(vals)):
            j = max(k for k in range(i, len(vals)) if vals[k] - vals[i] <= cd)
            if j > i and not any(a <= i and j <= b for a, b in lines):
                lines.append((i, j))
        for n_, (i, j) in enumerate(lines):
            ax.hlines(y - 0.08 * n_, vals[i] - 0.05, vals[j] + 0.05, color="k", lw=1.6)
        ax.set_xlim(0.5, hi + 0.5)
        ax.set_ylim(y - 0.1 - 0.08 * len(lines), 0.55)
        ax.axis("off")
        ax.set_title("Hạng trung bình (48 nút, nguồn G); thanh đen = không khác biệt theo Nemenyi")
        save(fig, "fig_cd")


# ----------------------------------------------------------------------------- main
def main(stage):
    global OUT, EPOCHS, SEQ_SEEDS
    OUT = STAGE_OUT[stage]
    os.makedirs(OUT, exist_ok=True)
    smoke, dev = stage == "smoke", stage in ("dev", "smoke")
    if smoke:
        EPOCHS, SEQ_SEEDS = 1, [17]
    torch.manual_seed(0)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(FIT_HP["threads"])
    t_start = time.time()
    gates = []
    commits = {"plan": git("log", "-1", "--format=%h", "--", PLAN), "addendum": git("log", "-1", "--format=%h", "--", ADD1),
               "addendum2": git("log", "-1", "--format=%h", "--", ADD2),
               "deviations": git("log", "-1", "--format=%h", "--", DEV) or "uncommitted",
               "head": git("rev-parse", "--short", "HEAD")}
    log(f"m12_15 start; stage {stage}; commits {json.dumps(commits)}; sequence seeds {SEQ_SEEDS}")
    m7.forecast_eval = m8.forbidden  # the m12_7 Pukrongta TEST evaluation is not called
    hp = check_hp(smoke)
    log("hyper-parameters equal the plan tables (G4 assert)")

    # ---- G1 (as m12_11)
    obs = {k: tb.sha256(os.path.join(tb.RAW, f)) for k, (f, _) in tb.INPUTS.items()}
    sha_ok = all(obs[k] == h for k, (_, h) in tb.INPUTS.items())
    gpm, gpm_obs, gpm_ok = m10.load_gpm()
    if dev:
        new_obs, new_ok = "not read (dev: 2017-2018 only)", True
    else:
        gnew, new_obs, new_ok = m11.load_gpm_new()
        gpm = {s: pd.concat([gnew[s], gpm[s]]).sort_index() for s in m11.SITES}
        assert all(g.index.is_unique for g in gpm.values())
    real_full = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real_full)  # TRAIN half only (m12_7 D6)
    with open(m10.M7_SIM_CHECK, encoding="utf-8") as f:
        nr_ok = json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"]
    real = real_full if not dev else {node: m7.prepare_real(node, pipeline_test=True) for node in ("Node1", "Node2")}
    del real_full
    g1 = sha_ok and gpm_ok and new_ok and nr_ok
    gates.append({"gate_id": "G1_INPUT_SHA256", "status": "PASS" if g1 else "FAIL",
                  "observed": {"pukrongta_sha256": obs, "gpm_2017_2023": gpm_obs, "gpm_2010_2016": new_obs,
                               "noise_ranges_equal_m12_7": nr_ok}})
    log(f"G1 {gates[0]['status']}; gpm 2017-2023 ok {gpm_ok}; gpm 2010-2016 ok {new_ok}; noise ranges equal m12_7 {nr_ok}")
    if not g1:
        raise SystemExit("G1 FAIL")

    # ---- nodes (m12_11 functions)
    sets = m11.DEV_SETS if dev else m11.NODE_SETS
    years = m11.DEV_YEARS if dev else m11.YEARS
    wdf = m11.rain_windows(sets, years, m11.PREFIX)
    wins = {r["node_id"]: r for r in wdf.to_dict("records")}
    t0 = time.time()
    nodes = m11.generate(sets, nr, wins, gpm)
    train_g = [s for s in nodes if s["set"] == "TRAIN_G"]
    val = [s for s in nodes if s["set"] == "VAL"]
    test = [s for s in nodes if s["set"] in TEST_GROUPS]
    ev = {s["node"]: m8.danger_events(s["theta"][:, 2], s["params"]["theta_crit"]) for s in val + test}
    counts = {st: {"nodes": len(ns), "failed": int(sum(s["failed"] for s in ns)),
                   "events": sum(1 for s in ns for e in ev.get(s["node"], []) if not e[2]),
                   "excluded": sum(1 for s in ns for e in ev.get(s["node"], []) if e[2])}
              for st, ns in (("TRAIN_G", train_g), ("VAL", val), ("TEST_IN", [s for s in test if s["group"] == "TEST_IN"]),
                             ("TEST_OUT", [s for s in test if s["group"] == "TEST_OUT"]))}
    train_m = [m8.make_node(i, 3000, nr) for i in range(24)]
    train = {"M": train_m, "G": train_g}
    log(f"generated {len(nodes) + len(train_m)} nodes in {time.time() - t0:.0f} s; events per set (true theta60, before "
        f"any warning evaluation): {json.dumps(counts)}")

    # ---- forecasters (G4: TRAIN-M / TRAIN-G only; sequence early stopping on TRAIN nodes i = 19-23)
    fit_ok = (all(s["seed_base"] == 3000 and s["i"] < 24 for s in train_m + train_g)
              and len(train_m) == len(train_g) == 24)
    tlog = []
    t0 = time.time()
    tab, m11_models, n_pairs = fit_tabular(train, tlog)
    log(f"tabular models fitted in {time.time() - t0:.0f} s; pairs {json.dumps(n_pairs)}")
    stats_by = {src: seq_stats([(s, t, y[:, 2]) for s in train[src]
                                for _, y, t in [m7.pairs(s, H6, np.ones(s["n"], dtype=bool))]]) for src in SOURCES}
    t0 = time.time()
    nets, sets_seq = fit_sequence(train, stats_by, tlog)
    es_nodes = {src: sorted({int(s["i"]) for s in train[src] if s["i"] in ES_I}) for src in SOURCES}
    es_ok = all(v == FIT_HP["es_nodes_i"] for v in es_nodes.values())
    t_seq = time.time() - t0
    log(f"models fitted (G4 checkpoint): sequence training {t_seq:.0f} s; pairs {json.dumps(n_pairs)}; "
        f"sequence fit/ES pairs {json.dumps({s: [len(sets_seq[s]['fit'][0]), len(sets_seq[s]['es'][0])] for s in SOURCES})}")
    del sets_seq

    g7 = None
    if stage == "dev":  # G7: LSTM, source G, seed 17 trained twice; forecast on one dev VAL node
        s = val[0]
        Wv, ok60 = seq_input(s, stats_by["G"])
        idx = np.flatnonzero(ok60)
        st2 = seq_train_set(train["G"], stats_by["G"])
        net2, _ = train_net("LSTM", 17, st2["fit"], st2["es"], [], {"train_source": "G", "real_node": "-"})
        del st2
        d = float(np.max(np.abs(net_out(nets[("G", "LSTM", 17)], Wv, idx) - net_out(net2, Wv, idx)))) * stats_by["G"]["y_sd"]
        g7 = {"node": s["node"], "n_bins": len(idx), "max_abs_diff": d, "tolerance": 1e-5, "pass": bool(d <= 1e-5)}
        write_text(os.path.join(OUT, P + "g7.json"), json.dumps(g7, indent=2) + "\n")
        log(f"G7: {json.dumps(g7)}")

    # ---- G2 part 1: XGB / LGBM twice; event counts
    twice = refit_equal(train, tab, val)
    twice_ok = all(v <= 1e-9 for v in twice.values())
    with open(os.path.join(M11_DIR, "m12_11_gate_result.json"), encoding="utf-8") as f:
        m11_gate = json.load(f)
    ev_ok = counts == m11_gate["events_per_set"]
    pairs_ok = n_pairs["M"] == m8.M7_S1_PAIRS_6H and n_pairs["G"] == 33937

    # ---- thresholds on VAL (written before TEST)
    det_models = {(src, name): tab[(src, name, seed_label(name))] for src in SOURCES for name in TAB_DET}
    t0 = time.time()
    dh_val, _ = seq_dhat(val, nets, stats_by, SEQ_SEEDS, pair_seeds=False)
    sc, aux = {}, {}
    for s in val:
        sc[s["node"]], aux[s["node"]] = scores15(s, det_models, dh_val)
    del dh_val
    m11.DETECTORS = DETECTORS  # runtime rebinding (D-list): m11.select_thresholds / m11.evaluate loop over it
    thr_full, sweep = m11.select_thresholds(val, sc, ev)
    sweep = sweep.assign(provenance=PROV_SIM, rain_source=RS_GPM, seed=[seed_label(m) for m in sweep["model"]])
    write_csv(sweep, "threshold_sweep_val.csv")
    write_text(os.path.join(OUT, P + "thresholds.json"),
               json.dumps({"selected_on": "VAL virtual nodes " + str([s["node"] for s in val]),
                           "val_years": years["VAL"], "rule": "m12_8 plan section 5 (unchanged, via m12_11)",
                           "fa_max_per_30d": m11.FA_MAX, "fa_time_max": m11.FA_TIME_MAX, "provenance": PROV_SIM,
                           "rain_source": RS_GPM, "thresholds": thr_full}, indent=2, default=float) + "\n")
    thr = {d: v["threshold"] for d, v in thr_full.items()}
    log(f"thresholds written (G4 checkpoint): {json.dumps({d: [v['threshold'], v['no_feasible']] for d, v in thr_full.items()})}")
    with open(os.path.join(M11_DIR, "m12_11_thresholds.json"), encoding="utf-8") as f:
        thr11 = {d: v["threshold"] for d, v in json.load(f)["thresholds"].items()}
    thr_ok = all(thr[d] == v for d, v in thr11.items())
    g2_obs = {"train_m_n_pairs": n_pairs["M"], "train_g_n_pairs": n_pairs["G"], "pairs_equal_m12_11": pairs_ok,
              "events_per_set_equal_m12_11": ev_ok, "thresholds_equal_m12_11": thr_ok,
              "thresholds_m12_11": thr11, "xgb_lgbm_refit_max_abs_diff": twice, "xgb_lgbm_refit_equal": twice_ok}
    log(f"G2 checks before TEST: {json.dumps(g2_obs)}")
    if not dev and not (pairs_ok and ev_ok and thr_ok and twice_ok):
        gates.append({"gate_id": "G2_REPRODUCE", "status": "FAIL", "observed": g2_obs})
        write_text(os.path.join(OUT, P + "gate_result.json"), json.dumps({"task": "m12_15", "overall_status": "FAIL",
                                                                          "gates": gates}, indent=2, default=str) + "\n")
        write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
        raise SystemExit("G2 FAIL before TEST (m12_11 not reproduced)")

    # ---- TEST
    log("TEST warning evaluation starts")
    dh_test, per_test = seq_dhat(test, nets, stats_by, SEQ_SEEDS)
    for s in test:
        sc[s["node"]], aux[s["node"]] = scores15(s, det_models, dh_test)
    ev_by, agg, ev_rows, node_rows, w3_by = m11.evaluate(test, sc, ev, thr)
    verdicts = {(a, b): m11.compare(ev_by, agg, a, b) for a, b, _q, _r in COMPARISONS}
    log(f"TEST evaluation done ({time.time() - t0:.0f} s since VAL inference); Q15b W2_G_LSTM vs W1 "
        f"{verdicts[('W2_G_LSTM', 'W1')]['verdict']}")
    ne = node_errors(test, tab, dh_test, per_test)
    mm = m11_mae_match(test, m11_models, ne) if not dev else {"pass": None, "note": "dev nodes differ from m12_11"}
    g2 = (pairs_ok and ev_ok and thr_ok and twice_ok and bool(mm["pass"])) if not dev else None
    gates.append({"gate_id": "G2_REPRODUCE", "status": "PASS" if g2 else ("NOT_CHECKED_DEV" if dev else "FAIL"),
                  "observed": {**g2_obs, "forecast_mae_equal_m12_11": mm}})
    log(f"G2 MAE vs m12_11: {json.dumps(mm)}")
    if not dev and not g2:
        write_text(os.path.join(OUT, P + "gate_result.json"), json.dumps({"task": "m12_15", "overall_status": "FAIL",
                                                                          "gates": gates}, indent=2, default=str) + "\n")
        write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
        raise SystemExit("G2 FAIL (forecast MAE differs from m12_11)")

    # ---- MAE tables, comparison, Q15a-c
    fmae = pooled(ne, ["group", "predictor", "model", "train_source", "seed", "subset"]).assign(
        provenance=PROV_SIM, rain_source=RS_GPM)
    write_csv(fmae.drop(columns="sum_abs_err"), "forecast_mae.csv")
    write_csv(ne.drop(columns="name").assign(provenance=PROV_SIM, rain_source=RS_GPM), "node_mae.csv")
    comp, boots, fried, wil, Mall = comparison(ne, agg, verdicts)
    write_csv(comp, "model_comparison.csv")
    write_csv(boots.assign(provenance=PROV_SIM, rain_source=RS_GPM), "mae_bootstrap.csv")
    write_text(os.path.join(OUT, P + "friedman.json"), json.dumps(fried, indent=2) + "\n")
    fin = pooled(final(ne)[final(ne)["subset"] == "all"], ["group", "name", "train_source"])
    mae = {(r.group, r.name, r.train_source): r.mae for r in fin.itertuples()}
    beats = {m: {grp: bool(mae[(grp, m, "G")] < mae[(grp, "P0", "-")]) for grp in TEST_GROUPS} for m in LEARNED}
    q15a = "YES" if any(all(beats[m].values()) for m in DEEP_Q15A) else "NO"
    q15b = verdicts[("W2_G_LSTM", "W1")]["verdict"]
    l1 = {grp: {"HGB-L1": mae[(grp, "HGB-L1", "G")], "HGB": mae[(grp, "HGB", "G")], "P0": mae[(grp, "P0", "-")],
                "HGB-L1_minus_P0": mae[(grp, "HGB-L1", "G")] - mae[(grp, "P0", "-")]} for grp in TEST_GROUPS}
    q15c_near = all(abs(v["HGB-L1_minus_P0"]) <= 0.02 for v in l1.values())
    q = {"Q15a": {"verdict": q15a, "BEATS_P0": {m: all(v.values()) for m, v in beats.items()}, "by_group": beats,
                  "rule": "MAE(H[G, m]) < MAE(P0) on TEST-in and TEST-out, m in MLP, LSTM, TCN"},
         "Q15b": {"verdict": q15b, "comparison": "W2_G_LSTM vs W1 (Q2' rule)"},
         "Q15c": {"role": "descriptive", "mae": l1, "within_0.02_of_P0": q15c_near}}
    log(f"Q15a {q15a}; Q15b {q15b}; Q15c HGB-L1 within 0.02 of P0 {q15c_near}")

    # ---- warning tables
    ev_df = pd.DataFrame(ev_rows).assign(provenance=PROV_SIM, rain_source=RS_GPM)
    ev_df["seed"] = [seed_label(m) for m in ev_df["model"]]
    write_csv(ev_df, "warning_events.csv")
    nd_df = pd.DataFrame(node_rows).assign(provenance=PROV_SIM, rain_source=RS_GPM)
    nd_df["seed"] = [seed_label(m) for m in nd_df["model"]]
    write_csv(nd_df, "warning_nodes.csv")
    vq = {(a, b, qq, r): verdicts[(a, b)] for a, b, qq, r in COMPARISONS}
    ws = pd.DataFrame(m11.summary_rows(agg, vq, ev_rows))
    ws["seed"] = [seed_label(m) for m in ws["model"]]
    ws["seed_b"] = [seed_label(m) if isinstance(m, str) else None for m in ws.get("model_b", pd.Series([None] * len(ws)))]
    vr = [{"part": "verdict", "question": k, "verdict": v["verdict"], "provenance": PROV_SIM, "rain_source": RS_GPM,
           "train_source": "G", "model": "LSTM" if k == "Q15b" else "-", "seed": "mean" if k == "Q15b" else "-"}
          for k, v in q.items() if "verdict" in v]
    write_csv(pd.concat([ws, pd.DataFrame(vr)], ignore_index=True), "warning_summary.csv")

    # ---- TSTR, rank agreement
    t0 = time.time()
    tdf, e3, leak = tstr(real, tab, nets, stats_by, tlog)
    write_csv(tdf, "tstr.csv")
    log(f"TSTR done in {time.time() - t0:.0f} s; E3 {e3['E3']} ({e3['n_tstr_ok']}/10 TSTR_OK)")
    ra = rank_agreement(ne, tdf, fried)
    log(f"E4a {ra['E4a']}; E4b {ra['E4b']}; tau {ra['agreement_sim_vs_real']['kendall_tau']:.3f}")

    # ---- dataset
    t0 = time.time()
    specs = ds_specs(sets)
    ds_train_m = [m10.make_node_vn(i, 3000, nr) for i in range(24)]
    tm_equal = all(m7.same_sim(a, b) for a, b in zip(ds_train_m, train_m))
    nodes_by = {"TRAIN_M": ds_train_m, **{st: [s for s in nodes if s["set"] == st] for st in DS_SPLITS[1:]}}
    man, ndf = export_dataset(nodes_by, wins, specs, nr, gpm, sets, years, commits)
    del ds_train_m, nodes_by
    g8 = g8_check(specs, nr, wins, gpm, man)
    g8["train_m_equal_m8_make_node"] = tm_equal
    g8["pass"] = g8["pass"] and tm_equal
    sch = schema_check(man)
    log(f"dataset written in {time.time() - t0:.0f} s; G8 {json.dumps(g8)}; schema {sch['pass']}")
    real_ism = pd.read_csv(M7_REALISM)
    sim_rows = real_ism[real_ism["source"] == "SIM_TRAIN"]
    e1 = f"{int(sim_rows['pass'].astype(bool).sum())}/{len(sim_rows)} chỉ số kênh đo đạt quy tắc của m12_7"
    evidence = {"E1": e1, "E2": "PASS" if sch["pass"] else "FAIL", "E3": e3["E3"], "E4a": ra["E4a"], "E4b": ra["E4b"]}
    datasheet(man, commits, evidence, sets)
    ra.update(evidence=evidence, E3_detail=e3, schema_check=sch, train_source_values=["Sim", "Real", "M", "G"])
    write_text(os.path.join(OUT, P + "rank_agreement.json"), json.dumps(ra, indent=2, default=str) + "\n")

    # ---- training log, figures
    tl = pd.DataFrame(tlog)
    tl["provenance"] = np.where(tl["train_source"] == "Real", PROV_REAL, PROV_SIM)
    tl["rain_source"] = [rs_of(s) for s in tl["train_source"]]
    write_csv(tl, "training_log.csv")
    figures(comp, Mall, fried)
    log("tables and figures written")

    # ---- gates G3-G9
    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/"], capture_output=True, text=True)
    sm = subprocess.run([sys.executable, "scratch/test_src_imports.py"], capture_output=True, text=True)
    gates.append({"gate_id": "G3_PYTEST_AND_SMOKE", "status": "PASS" if py.returncode == 0 and sm.returncode == 0 else "FAIL",
                  "observed": f"pytest exit {py.returncode} ({py.stdout.strip().splitlines()[-1] if py.stdout.strip() else ''}); "
                              f"smoke exit {sm.returncode}"})
    lines = [l.split(" ", 1)[1] for l in LOG]
    i_fit = next(i for i, l in enumerate(lines) if l.startswith("models fitted (G4 checkpoint)"))
    i_thr = next(i for i, l in enumerate(lines) if l.startswith("thresholds written (G4 checkpoint)"))
    i_test = next(i for i, l in enumerate(lines) if l.startswith("TEST warning evaluation starts"))
    g4 = fit_ok and es_ok and i_fit < i_thr < i_test
    gates.append({"gate_id": "G4_NO_LEAKAGE", "status": "PASS" if g4 else "FAIL",
                  "observed": {"models_fit_on_train_m_train_g_only": fit_ok, "sequence_es_nodes_i": es_nodes,
                               "es_nodes_ok": es_ok, "log_order": {"fit": i_fit, "thresholds": i_thr, "test": i_test},
                               "hyper_parameters_asserted": True}})
    changed = set(git("diff", "--name-only", BASE).splitlines()) | set(git("ls-files", "--others", "--exclude-standard").splitlines())
    unexpected = sorted(p_ for p_ in changed if p_ and "m12_15" not in p_ and p_ not in m11.PREEXISTING_UNTRACKED)
    old_touched = sorted(p_ for p_ in changed if OLD_RE.search(p_))
    th = subprocess.run(["git", "diff", "--quiet", BASE, "--", "src/iot/quality/thresholds.py"]).returncode != 0
    sat = subprocess.run(["git", "diff", "--quiet", BASE, "--", "satelite_data/data"]).returncode != 0
    gates.append({"gate_id": "G5_ONLY_NEW_M12_15_FILES",
                  "status": "PASS" if not unexpected and not old_touched and not th and not sat else "FAIL",
                  "observed": {"base": BASE, "unexpected": unexpected, "m12_7_to_14_touched": old_touched,
                               "thresholds_py_changed": th, "satelite_data_changed": sat,
                               "preexisting_untracked_ignored": sorted(m11.PREEXISTING_UNTRACKED)}})
    bad6 = []
    allowed = {"provenance": {PROV_SIM, PROV_RS, PROV_REAL}, "rain_source": {RS_GPM, RS_MARKOV, RS_REAL},
               "train_source": {"M", "G", "-", "Sim", "Real"}, "model": MODEL_VALUES, "seed": SEED_VALUES}
    for f in sorted(os.listdir(OUT)):
        if f.endswith(".csv"):
            d = pd.read_csv(os.path.join(OUT, f), keep_default_na=False, na_values=[""], dtype=str)
            miss = set(allowed) - set(d.columns)
            if miss:
                bad6.append(f"{f}: missing {sorted(miss)}")
                continue
            for c, ok in allowed.items():
                vals = set(d[c].dropna())
                if not vals <= ok:
                    bad6.append(f"{f}: {c} {sorted(vals - ok)}")
    if os.path.exists(os.path.join(OUT, P + "tstr.csv")):
        t_ = pd.read_csv(os.path.join(OUT, P + "tstr.csv"))
        if set(t_["provenance"]) != {PROV_REAL}:
            bad6.append("tstr.csv: provenance not THIRD_PARTY_SENSOR")
    gates.append({"gate_id": "G6_PROVENANCE", "status": "PASS" if not bad6 else "FAIL", "observed": bad6 or "ok"})
    if g7 is None:
        p7 = os.path.join(STAGE_OUT["dev"], P + "g7.json")
        g7 = json.load(open(p7, encoding="utf-8")) if os.path.exists(p7) else {"pass": False, "note": "dev G7 file missing"}
        g7["source"] = p7
    gates.append({"gate_id": "G7_SEQ_REPRODUCIBLE", "status": "PASS" if g7.get("pass") else "FAIL", "observed": g7})
    gates.append({"gate_id": "G8_DATASET_REPRODUCIBLE", "status": "PASS" if g8["pass"] else "FAIL", "observed": g8})
    ids = {st: {s["node"] for s in (train_m if st == "TRAIN_M" else [x for x in nodes if x["set"] == st])} for st in DS_SPLITS}
    overlap = [[a, b] for i, a in enumerate(DS_SPLITS) for b in DS_SPLITS[i + 1:] if ids[a] & ids[b]]
    seeds_by = {st: {s["seed"] for s in (train_m if st == "TRAIN_M" else [x for x in nodes if x["set"] == st])}
                for st in DS_SPLITS}
    seed_ov = [[a, b] for i, a in enumerate(DS_SPLITS) for b in DS_SPLITS[i + 1:]
               if seeds_by[a] & seeds_by[b] and {a, b} != {"TRAIN_M", "TRAIN_G"}]
    yrs = {st: sorted({int(wins[s["node"]]["year"]) for s in nodes if s["set"] == st}) for st in DS_SPLITS[1:]}
    test_years = set(yrs["TEST_IN"]) | set(yrs["TEST_OUT"])
    years_ok = dev or not (test_years & (set(yrs["TRAIN_G"]) | set(yrs["VAL"])))
    tstr_ok = all(v["ok"] for v in leak.values())
    g9 = not overlap and not seed_ov and years_ok and tstr_ok
    gates.append({"gate_id": "G9_NO_LEAKAGE_DATASET_TSTR", "status": "PASS" if g9 else "FAIL",
                  "observed": {"node_id_overlap": overlap, "seed_overlap_except_train_m_train_g": seed_ov,
                               "train_m_train_g_share_seeds_by_design": bool(seeds_by["TRAIN_M"] == seeds_by["TRAIN_G"]),
                               "years": yrs, "test_years_disjoint": years_ok, "tstr_training_before_test_half": leak}})
    overall = "PASS" if all(x["status"] in ("PASS", "NOT_CHECKED_DEV") for x in gates) else "FAIL"
    gates.sort(key=lambda x: x["gate_id"])
    write_text(os.path.join(OUT, P + "gate_result.json"),
               json.dumps({"task": "m12_15", "stage": stage, "overall_status": overall, "commits": commits,
                           "gates": gates, "events_per_set": counts, "thresholds": thr,
                           "no_feasible": {d: v["no_feasible"] for d, v in thr_full.items()},
                           "questions": q, "E3": e3["E3"], "E4a": ra["E4a"], "E4b": ra["E4b"],
                           "verdicts": {f"{qq}:{a}_vs_{b}": {"role": r, **verdicts[(a, b)]} for a, b, qq, r in COMPARISONS}},
                          indent=2, default=str) + "\n")
    env = {"python": sys.version, "platform": platform.platform(),
           "packages": {p_: metadata.version(p_) for p_ in ("pandas", "numpy", "scikit-learn", "scipy", "pyarrow",
                                                              "matplotlib", "torch", "xgboost", "lightgbm")},
           "torch_threads": torch.get_num_threads(), "torch_deterministic": torch.are_deterministic_algorithms_enabled(),
           "device": "cpu", "git_head": git("rev-parse", "HEAD"), "runtime_s": round(time.time() - t_start, 1),
           "sequence_training_s": round(t_seq, 1)}
    write_text(os.path.join(OUT, P + "environment.json"), json.dumps(env, indent=2) + "\n")
    cfg = {"stage": stage, "node_sets": sets, "years": years, "set_index": m11.SET_IDX, "sites": m11.SITES,
           "split": "triangle (m12_10 D5)", "hyper_parameters": hp, "sequence_seeds": SEQ_SEEDS, "epochs": EPOCHS,
           "predictors": PREDICTORS, "detectors": DETECTORS, "comparisons": COMPARISONS, "target": "Delta Soil60cm over 6 h",
           "feature_names": m7.FEATURE_NAMES, "sequence_stats": {s: {k: (v.tolist() if hasattr(v, "tolist") else v)
                                                                    for k, v in st.items()} for s, st in stats_by.items()},
           "noise_ranges": nr, "tstr": {"es_frac": REAL_ES_FRAC, "es_min_pairs": REAL_ES_MIN},
           "bootstrap": {"n": m8.N_BOOT, "seed": m8.BOOT_SEED}, "provenance": [PROV_SIM, PROV_RS, PROV_REAL]}
    write_text(os.path.join(OUT, P + "experiment_config.json"), json.dumps(cfg, indent=2, default=str) + "\n")
    proj = time.time() - t_start
    log(f"m12_15 done: {overall}; in {proj:.0f} s" + (f"; projected full run {proj:.0f} s, fallback rule (> 4 h) "
                                                      f"{'applies' if proj > TIME_LIMIT_S else 'does not apply'}"
                                                      if stage == "dev" else ""))
    write_text(os.path.join(OUT, P + "run_log.txt"), "\n".join(LOG) + "\n")
    if stage == "full":
        mirror()


def mirror():
    dst = "artifacts/results/m12_15"
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(OUT)):
        if os.path.isfile(os.path.join(OUT, f)) and not f.endswith(".parquet"):
            shutil.copyfile(os.path.join(OUT, f), os.path.join(dst, f))
    for f in (P + "dataset_manifest.json", P + "dataset_datasheet.md"):
        shutil.copyfile(os.path.join(OUT, "dataset", f), os.path.join(dst, f))
    shutil.copyfile(os.path.join(OUT, P + "gate_result.json"), os.path.join("artifacts/gates", P + "gate_result.json"))
    if os.path.exists(os.path.join(OUT, P + "report.md")):
        os.makedirs("reports", exist_ok=True)
        shutil.copyfile(os.path.join(OUT, P + "report.md"), os.path.join("reports", P + "report.md"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["smoke", "dev", "full"])
    ap.add_argument("--mirror", action="store_true", help="only copy results/m12_15 to artifacts/ and reports/")
    a = ap.parse_args()
    if a.mirror:
        mirror()
    elif a.stage:
        main(a.stage)
    else:
        ap.error("--stage or --mirror is required")
