"""m13_1 G1 golden fixtures: nodes built by the m12_14 script code (make_node14 -> m12_13 make_node13 -> m12_11
make_node_11 -> m12_10 simulate_node_vn), saved for the value-for-value comparison with src/iot/simulator.

Plan: artifacts/decisions/m13_1_plan.md section 3 (G1); deviations: artifacts/decisions/m13_1_deviations.md.
Official: 12 TEST seeds of m12_14 (4 per site, rule D3), branches P and C, plus one Markov node (m12_7 TRAIN seed 3000,
test only). Every params row is checked against artifacts/results/m12_14/m12_14_sim_params.csv (the official m12_14
run) before it is saved. Inputs are checked as in m12_14: GPM LF SHA256 (m10.load_gpm, m11.load_gpm_new) and the noise
ranges estimated on the Pukrongta TRAIN half equal m12_7_sim_check.json.
m_drain, m_deep come from m12_14_calibration.json (Q14a.per_site), the values make_node14 used after CAL.
Provenance: GPM rain HISTORICAL_REMOTE_SENSING; nodes SIMULATED_SENSOR; noise ranges from THIRD_PARTY_SENSOR (TRAIN half).
Run from the repo root:
    python experiments/iot/m13/build_m13_1_golden_fixtures.py --stage official   # tests/fixtures/m13_1_golden/
    python experiments/iot/m13/build_m13_1_golden_fixtures.py --stage dev --out <scratch dir>   # dev seeds 9600 + i
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_14_tstar_fix as m14  # noqa: E402  (unchanged)

m13, m11, m10, m7, m8 = m14.m13, m14.m11, m14.m10, m14.m7, m14.m8
OUT = "tests/fixtures/m13_1_golden"
CAL = "artifacts/results/m12_14/m12_14_calibration.json"
PARAMS14 = "artifacts/results/m12_14/m12_14_sim_params.csv"
SITES = m14.SITES
BRANCHES = ("P", "C")
DEV_BASE, DEV_YEARS = 9600, [2017, 2018]
N_PER_SITE = 4
MARKOV = (0, 3000)  # (i, seed_base): m12_7 TRAIN node SIM3000, Markov rain, branch P
SERIES = ["theta_20", "theta_40", "theta_60", "D", "X_20", "X_40", "X_60", "lab_20", "lab_40", "lab_60", "raindrop",
          "tilt", "temp", "rh"]


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def jdefault(v):
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, (np.floating, np.bool_)):
        return v.item()
    raise TypeError(type(v))


def setup():
    """As m12_14 main: soil constraints through m7.sample_params, no Pukrongta TEST evaluation; inputs checked."""
    m7.forecast_eval = m8.forbidden
    m7.sample_params = m13.sample_params_13
    gpm, _, ok1 = m10.load_gpm()
    gnew, _, ok2 = m11.load_gpm_new()
    assert ok1 and ok2, "GPM SHA256 / content check failed"
    gpm = {s: pd.concat([gnew[s], gpm[s]]).sort_index() for s in SITES}
    real = {node: m7.prepare_real(node) for node in ("Node1", "Node2")}
    _, nr = m7.estimate_noise(real)  # TRAIN half only (m12_7 D6)
    with open(m10.M7_SIM_CHECK, encoding="utf-8") as f:
        assert json.loads(json.dumps(nr)) == json.load(f)["noise_ranges"], "noise ranges differ from m12_7"
    with open(CAL, encoding="utf-8") as f:
        per = json.load(f)["Q14a"]["per_site"]
    M = {s: {"m_drain": per[s]["m_drain"], "m_deep": per[s]["m_deep"]} for s in SITES}
    m13.STATE["cal_done"] = True  # make_node13 asserts CAL done; m comes from the m12_14 calibration (above)
    return gpm, nr, M


def pick_official():
    """D3: per site, among the m12_14 TEST seeds sorted, the first 2 that fail in branch C and the first 2 that do not."""
    w = m13.windows13({"TEST": m14.NODE_SETS["TEST"]}, m14.YEARS)
    p = pd.read_csv(PARAMS14)
    failed = dict(zip(p.loc[(p["set"] == "TEST") & (p["branch"] == "C"), "seed"],
                      p.loc[(p["set"] == "TEST") & (p["branch"] == "C"), "failed"]))
    keep = []
    for s in SITES:
        seeds = sorted(w.loc[w["site"] == s, "seed"])
        keep += [x for x in seeds if failed[x]][:2] + [x for x in seeds if not failed[x]][:2]
    assert len(keep) == N_PER_SITE * len(SITES)
    return w[w["seed"].isin(keep)].sort_values("seed").reset_index(drop=True)


def pick_dev():
    w = m13.windows13({"TEST": [DEV_BASE]}, {"TEST": DEV_YEARS})
    return w.sort_values("seed").head(N_PER_SITE * len(SITES)).reset_index(drop=True)


def check_params(nodes):
    """Every params value of a fixture node equals its row in m12_14_sim_params.csv (NaN-aware, round trip)."""
    ref = pd.read_csv(PARAMS14, float_precision="round_trip", keep_default_na=False, na_values=[""])
    bad = []
    for br, nd in nodes:
        row = ref[(ref["branch"] == br) & (ref["node_id"] == nd["node"])]
        assert len(row) == 1, (br, nd["node"])
        r = row.iloc[0]
        for k, v in nd["params"].items():
            x = r[k]
            if isinstance(v, str):
                same = str(x) == v or (v == "" and pd.isna(x))
            elif isinstance(v, (bool, np.bool_)):
                same = bool(x) == bool(v)
            else:
                same = (np.isnan(v) and pd.isna(x)) if isinstance(v, float) and np.isnan(v) else float(x) == float(v)
            if not same:
                bad.append((br, nd["node"], k, v, x))
    return bad


def frames(items):
    """items: (branch, script node dict) -> series, rain and params frames."""
    ser, rain, par = [], [], []
    for br, nd in items:
        n = len(nd["theta"])
        d = {"node_id": nd["node"], "branch": br, "seed": int(nd["seed"]), "t": np.arange(n)}
        for j, dep in enumerate(("20", "40", "60")):
            d[f"theta_{dep}"] = nd["theta"][:, j]
            d[f"X_{dep}"] = nd["X"][:, j]
            d[f"lab_{dep}"] = nd["labs"][:, j].astype(str)
        d.update(D=nd["D"], raindrop=nd["raindrop"], tilt=nd["tilt"], temp=nd["temp"], rh=nd["rh"])
        assert n == nd["n"] == nd["t_f"]
        ser.append(pd.DataFrame(d)[["node_id", "branch", "seed", "t", *SERIES]])
        rain.append(pd.DataFrame({"node_id": nd["node"], "branch": br, "t": np.arange(len(nd["rain_input"])),
                                  "rain_mm": nd["rain_input"]}))
        p = nd["params"]
        par.append({"node_id": nd["node"], "branch": br, "seed": int(nd["seed"]), "i": int(nd["i"]),
                    "seed_base": int(nd["seed_base"]), "site": p.get("site", ""), "start_date": p.get("start_date", ""),
                    "year": int(p.get("year", -1)), "failed": bool(nd["failed"]), "t_f": int(nd["t_f"]),
                    "params_json": json.dumps(p, default=jdefault, sort_keys=True)})
    return pd.concat(ser, ignore_index=True), pd.concat(rain, ignore_index=True), pd.DataFrame(par)


def main(stage, out):
    os.makedirs(out, exist_ok=True)
    gpm, nr, M = setup()
    wins = pick_official() if stage == "official" else pick_dev()
    items = []
    for w in wins.to_dict("records"):
        for br in BRANCHES:
            items.append((br, m14.make_node14(br, w["i"], w["seed_base"], nr, w, gpm, M)))
    bad = check_params(items) if stage == "official" else []
    assert not bad, f"fixture params differ from m12_14_sim_params.csv: {bad[:5]}"
    mk = m10.make_node_vn(MARKOV[0], MARKOV[1], nr)  # Markov rain, no soil context (branch P)
    items.append(("M", mk))
    ser, rain, par = frames(items)
    files = {"series": ser, "rain": rain, "params": par}
    for k, df in files.items():
        df.to_parquet(os.path.join(out, f"{k}.parquet"), index=False)
    man = {"task": "m13_1", "stage": stage, "built_by": "experiments/iot/m13/build_m13_1_golden_fixtures.py",
           "git_head": git("rev-parse", "HEAD"),
           "script": {"path": "experiments/iot/m12/run_m12_14_tstar_fix.py",
                      "git_blob": git("rev-parse", "HEAD:experiments/iot/m12/run_m12_14_tstar_fix.py")},
           "seed_rule": "D3: per site, first 2 TEST seeds failing in branch C and first 2 not failing"
                        if stage == "official" else f"dev: first 12 seeds of base {DEV_BASE}, years {DEV_YEARS}",
           "windows": wins[["seed", "i", "seed_base", "site", "year", "start_date"]].to_dict("records"),
           "branches": list(BRANCHES), "markov_node": {"i": MARKOV[0], "seed_base": MARKOV[1], "branch": "P"},
           "m": M, "params_checked_against": PARAMS14 if stage == "official" else None,
           "n_failed": {br: int(sum(nd["failed"] for b, nd in items if b == br)) for br in (*BRANCHES, "M")},
           "provenance": "SIMULATED_SENSOR", "rain_source": [m10.RS_GPM, m10.RS_MARKOV],
           "sha256": {f"{k}.parquet": sha256(os.path.join(out, f"{k}.parquet")) for k in files}}
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(man, indent=2, default=jdefault) + "\n")
    print(f"fixtures written to {out}: {len(par)} nodes; failed {man['n_failed']}; params check "
          f"{'ok' if stage == 'official' else 'skipped (dev)'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "official"], required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    if a.stage == "dev" and not a.out:
        raise SystemExit("--stage dev needs --out (scratch)")
    main(a.stage, a.out or OUT)
