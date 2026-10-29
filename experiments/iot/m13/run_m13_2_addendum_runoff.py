"""m13_2 addendum (post hoc): runoff under the triangle and uniform24h rain splits, branch C.

Written after the m13_2 results; Q13_2b (SPLIT_SENSITIVE) and every number of m13_2_report.md stay as they are.
The 64 m13_2 seeds (12024-12099) are regenerated with the configuration of run_m13_2_ensemble (imported, unchanged);
no new seed. runoff_mm and rain_in_mm are the water balance of src/iot/simulator/hydrology.py, read from
SimNode.params (note in artifacts/decisions/m13_2_deviations.md). Before any output is written, the daily p_danger of
both splits must equal m13_2_ensemble_daily.parquet (NaN-aware, |diff| <= 1e-12).
Provenance: GPM rain HISTORICAL_REMOTE_SENSING; nodes SIMULATED_SENSOR. Descriptive; no verdict. A simulated failure is
the model's (theta_crit), not a real event. Experimental prototype; no operational claim.

Run from the repo root:
    python experiments/iot/m13/run_m13_2_addendum_runoff.py            # writes results/m13_2/m13_2_addendum_*
    python experiments/iot/m13/run_m13_2_addendum_runoff.py --mirror   # after the addendum is written
"""
import argparse
import json
import os
import shutil
import sys

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m13"))

import run_m13_2_ensemble as e2  # noqa: E402  (configuration, node_summary, daily; unchanged)
from src.iot.simulator import rain as rain_mod  # noqa: E402
from src.iot.simulator.node import NodeConfig, simulate_node  # noqa: E402
from src.iot.simulator.params import PROV_SIM, load_simulator_config  # noqa: E402

OUT = e2.OUT
P = "m13_2_addendum_"
DAILY = "artifacts/results/m13_2/m13_2_ensemble_daily.parquet"
ADDENDUM = "artifacts/results/m13_2/m13_2_report_addendum.md"
SPLITS = [("C", "triangle", "S1EC_"), ("C", "uniform24h", "S1ECu_")]
assert all(c in e2.CONFIGS for c in SPLITS)
DP_MAX = e2.Q2B_P
TOL = 1e-12


def run():
    sim = load_simulator_config()
    th = sim["thresholds"]["per_site"][e2.SITE]
    rows, flags = [], {}
    for br, kind, prefix in SPLITS:
        fl = []
        for sb, i in e2.seeds(False):
            nd = simulate_node(NodeConfig(i=i, seed_base=sb, branch=br, site=e2.SITE, start_date=e2.START,
                                          n_days=e2.N_DAYS, split=kind, node_id=f"{prefix}{sb + i}"), sim)
            _, f = e2.node_summary(nd, th, e2.N_DAYS)
            fl.append(f)
            p = nd.params
            rows.append({"seed": nd.seed, "split": kind, "rain_in_mm": float(p["rain_in_mm"]),
                         "runoff_mm": float(p["runoff_mm"]), "runoff_frac": float(p["runoff_mm"] / p["rain_in_mm"]),
                         "failed": bool(nd.failed), "t_f_bin": int(p["t_f_bin"])})
        flags[kind] = fl
    return pd.DataFrame(rows), flags


def main():
    df, flags = run()
    ref = pd.read_parquet(DAILY)
    dates = pd.date_range(e2.START, periods=e2.N_DAYS, freq="D")
    res = {}
    for kind in ("triangle", "uniform24h"):
        r, _ = e2.daily(flags[kind], e2.N_DAYS)
        a = r["p_danger"]
        b = ref[ref["config"] == f"C_{kind}"].sort_values("date")["p_danger"].to_numpy()
        same = a.shape == b.shape and bool(np.all((np.isnan(a) & np.isnan(b)) | (np.abs(a - b) <= TOL)))
        if not same:
            raise SystemExit(f"reproduction FAIL for C_{kind}: daily p_danger differs from {DAILY}; stop")
        res[kind] = r
    print("reproduction ok: daily p_danger of C_triangle and C_uniform24h equal m13_2_ensemble_daily.parquet")
    gpm = rain_mod.load_gpm(e2.SITE)["rainfall_mm"].reindex(dates).to_numpy()
    dd = pd.DataFrame({"date": dates.date.astype(str), "n_alive_triangle": res["triangle"]["n_alive"].astype(int),
                       "n_alive_uniform24h": res["uniform24h"]["n_alive"].astype(int),
                       "p_danger_triangle": res["triangle"]["p_danger"],
                       "p_danger_uniform24h": res["uniform24h"]["p_danger"]})
    dd["dp"] = dd["p_danger_uniform24h"] - dd["p_danger_triangle"]
    dd["gpm_rain_mm"] = gpm
    big = dd[dd["dp"].abs() > DP_MAX]
    e0 = int(np.flatnonzero(dates == pd.Timestamp(e2.E_START))[0])
    tri = df[df["split"] == "triangle"].set_index("seed")
    uni = df[df["split"] == "uniform24h"].set_index("seed")
    w = wilcoxon(tri["runoff_frac"], uni.loc[tri.index, "runoff_frac"])
    summ = {"role": "descriptive (post hoc), no verdict", "branch": "C", "seeds": [int(tri.index.min()), int(tri.index.max()), len(tri)],
            "runoff_frac": {k: {"median": float(g["runoff_frac"].median()), "q25": float(g["runoff_frac"].quantile(0.25)),
                                "q75": float(g["runoff_frac"].quantile(0.75)), "mean": float(g["runoff_frac"].mean())}
                            for k, g in (("triangle", tri), ("uniform24h", uni))},
            "runoff_mm_mean": {"triangle": float(tri["runoff_mm"].mean()), "uniform24h": float(uni["runoff_mm"].mean())},
            "runoff_mm_median": {"triangle": float(tri["runoff_mm"].median()),
                                 "uniform24h": float(uni["runoff_mm"].median())},
            "rain_in_mm_mean": {"triangle": float(tri["rain_in_mm"].mean()), "uniform24h": float(uni["rain_in_mm"].mean())},
            "n_seeds_runoff_frac_tri_gt_uni": int((tri["runoff_frac"] > uni.loc[tri.index, "runoff_frac"]).sum()),
            "n_failed": {"triangle": int(tri["failed"].sum()), "uniform24h": int(uni["failed"].sum())},
            "days_abs_dp_gt_0.10": {"n": len(big), "n_days": e2.N_DAYS, "n_dp_positive": int((big["dp"] > 0).sum()),
                                    "n_dp_negative": int((big["dp"] < 0).sum()), "dates": big["date"].tolist(),
                                    "dp": big["dp"].round(6).tolist()},
            "rain_days_dp_sign": {"rule": f"GPM day >= R_MIN ({rain_mod.R_MIN} mm)",
                                  "n": int((dd["gpm_rain_mm"] >= rain_mod.R_MIN).sum()),
                                  "n_dp_positive": int(((dd["gpm_rain_mm"] >= rain_mod.R_MIN) & (dd["dp"] > 0)).sum()),
                                  "n_dp_negative": int(((dd["gpm_rain_mm"] >= rain_mod.R_MIN) & (dd["dp"] < 0)).sum())},
            "max_abs_dp": {"value": float(dd["dp"].abs().max()), "date": dd.loc[dd["dp"].abs().idxmax(), "date"]},
            "n_alive_start_of_E": {"date": e2.E_START, "triangle": int(dd["n_alive_triangle"].iloc[e0]),
                                   "uniform24h": int(dd["n_alive_uniform24h"].iloc[e0])},
            "wilcoxon_paired_runoff_frac": {"statistic": float(w.statistic), "p_value": float(w.pvalue), "n_pairs": len(tri),
                                            "note": "scipy.stats.wilcoxon, two-sided, paired by seed; descriptive"},
            "reproduction": {"reference": DAILY, "tolerance": TOL, "equal": True},
            "runoff_source": "SimNode.params (water balance of hydrology); deviation note 2026-10-29",
            "provenance": PROV_SIM, "rain_source": rain_mod.RS_GPM}
    df.assign(provenance=PROV_SIM, rain_source=rain_mod.RS_GPM).to_csv(os.path.join(OUT, P + "runoff.csv"), index=False,
                                                                       lineterminator="\n")
    dd.assign(provenance=PROV_SIM, rain_source=rain_mod.RS_GPM).to_csv(os.path.join(OUT, P + "daily_diff.csv"),
                                                                       index=False, lineterminator="\n")
    with open(os.path.join(OUT, P + "summary.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(summ, indent=2) + "\n")
    print(json.dumps({k: summ[k] for k in ("runoff_frac", "runoff_mm_mean", "days_abs_dp_gt_0.10", "n_alive_start_of_E",
                                           "wilcoxon_paired_runoff_frac", "n_seeds_runoff_frac_tri_gt_uni")}, indent=1))


def mirror():
    if not os.path.exists(ADDENDUM):
        raise SystemExit(f"write {ADDENDUM} first")
    dst = "artifacts/results/m13_2"
    for f in ("runoff.csv", "daily_diff.csv", "summary.json"):
        shutil.copyfile(os.path.join(OUT, P + f), os.path.join(dst, P + f))
    shutil.copyfile(ADDENDUM, os.path.join("reports", "m13_2_report_addendum.md"))
    shutil.copyfile(ADDENDUM, os.path.join(OUT, "m13_2_report_addendum.md"))
    print("mirror done")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args()
    mirror() if a.mirror else main()
