"""m13_1: write config/simulator_v1.yaml from the m12_14 and m12_7 artifacts (plan section 2, deviation D1).

Sources (SHA256 of the file bytes recorded in the YAML):
  artifacts/results/m12_14/m12_14_calibration.json  Q14a.per_site: m_drain, m_deep, verdict, flags
  artifacts/results/m12_14/m12_14_thresholds.json   branch C: W1 rho and W3 tau, per site (D2) and pooled
  artifacts/results/m12_7/m12_7_sim_check.json      noise_ranges (TRAIN half of Pukrongta, m12_7 D6)
GPM files: the LF SHA256 recorded in run_m12_10 (2017-2023) and run_m12_11 (2010-2016), recomputed here.
When results/m12_14/ exists, its calibration and threshold files must equal the artifacts copies (D1).
Nothing is chosen or recomputed: values are copied. Run from the repo root:
    python experiments/iot/m13/build_m13_1_simulator_config.py
"""
import hashlib
import json
import os
import sys

import yaml

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m12"))

import run_m12_11_local_training as m11  # noqa: E402  (GPM paths and LF SHA256, unchanged)

m10 = m11.m10
OUT = "config/simulator_v1.yaml"
A14 = "artifacts/results/m12_14"
R14 = "results/m12_14"
CAL = f"{A14}/m12_14_calibration.json"
THR = f"{A14}/m12_14_thresholds.json"
SIM7 = "artifacts/results/m12_7/m12_7_sim_check.json"
SITES = m10.SITES
EXPECTED = {"YenBai_001": (0.7943, 3.9811, "CALIBRATED"), "LaiChau_001": (0.7943, 7.9433, "PARTIAL"),
            "SonLa_001": (10.0, 3.9811, "FAILED")}  # D1 text; the JSON value is used, a mismatch stops the build


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    copies = {}
    if os.path.isdir(R14):
        for f in (CAL, THR):
            r = os.path.join(R14, os.path.basename(f))
            copies[os.path.basename(f)] = sha256(r) == sha256(f)
        assert all(copies.values()), f"D1: results/m12_14 differs from artifacts: {copies}"
    with open(CAL, encoding="utf-8") as f:
        per = json.load(f)["Q14a"]["per_site"]
    with open(THR, encoding="utf-8") as f:
        thr = json.load(f)
    with open(SIM7, encoding="utf-8") as f:
        nr = json.load(f)["noise_ranges"]
    sites = {}
    for s in SITES:
        v = per[s]
        e = EXPECTED[s]
        assert (round(v["m_drain"], 4), round(v["m_deep"], 4), v["verdict"]) == e, (s, v)
        sites[s] = {"m_drain": float(v["m_drain"]), "m_deep": float(v["m_deep"]), "verdict": v["verdict"],
                    "flags": v["flags"]}
    gpm = {}
    for s in SITES:
        files = []
        for path, h in ((m11.GPM_NEW[s], m11.GPM_NEW_SHA256_LF[s]), (m10.gpm_path(s), m10.GPM_SHA256_LF[s])):
            with open(path, "rb") as f:
                lf = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
            assert lf == h, f"GPM {path}: {lf} != {h}"
            files.append({"path": path, "sha256_lf": h})
        gpm[s] = files
    pooled = thr["pooled"]["C"]
    cfg = {
        "config_version": "1.0",
        "milestone": "m13_1",
        "provenance": "SIMULATED_SENSOR",
        "sources": {"calibration": {"path": CAL, "sha256": sha256(CAL), "key": "Q14a.per_site"},
                    "thresholds": {"path": THR, "sha256": sha256(THR), "key": "per_site.C, pooled.C"},
                    "noise_ranges": {"path": SIM7, "sha256": sha256(SIM7), "key": "noise_ranges"},
                    "results_m12_14_copies_equal": copies or "results/m12_14 not present"},
        "noise_ranges": nr,
        "sites": sites,
        "thresholds": {
            "branch": "C",
            "use": "per_site",
            "rule": "m12_14 VAL selection (m12_8 plan section 5); not re-selected in m13_1",
            "per_site": {s: {"W1_rho": float(thr["per_site"]["C"][s]["W1"]["threshold"]),
                             "W3_tau": float(thr["per_site"]["C"][s]["W3"]["threshold"])} for s in SITES},
            "pooled": {"W1_rho": float(pooled["W1"]["threshold"]), "W3_tau": float(pooled["W3"]["threshold"])},
        },
        "gpm": {"provenance": "HISTORICAL_REMOTE_SENSING", "rain_source": "HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily",
                "files": gpm},
    }
    assert cfg["thresholds"]["per_site"]["YenBai_001"] == {"W1_rho": 10.0, "W3_tau": 0.4}  # D2
    assert cfg["thresholds"]["pooled"]["W1_rho"] == 9.0
    head = ("# Simulator v1 (m13_1): values copied from the m12_14 and m12_7 artifacts by\n"
            "# experiments/iot/m13/build_m13_1_simulator_config.py. Do not edit by hand.\n"
            "# Plan: artifacts/decisions/m13_1_plan.md; deviations D1 (source), D2 (per-site thresholds).\n"
            "# Scenarios use CALIBRATED sites only. Experimental prototype; no operational claim.\n")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(head + yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
    with open(OUT, encoding="utf-8") as f:
        back = yaml.safe_load(f)
    assert back["noise_ranges"] == nr and back["sites"] == sites, "YAML round trip changed a value"
    print(f"wrote {OUT}; sites {json.dumps({s: [v['m_drain'], v['m_deep'], v['verdict']] for s, v in sites.items()})}")


if __name__ == "__main__":
    main()
