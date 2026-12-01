"""m13_4 (plan artifacts/decisions/m13_4_plan.md): software test of run_pipeline (ingest, grid, QC, health) with sensor
faults injected into the soil-box simulation.

    python experiments/iot/m13/run_m13_4_fault_injection.py

Every record is SIMULATED_SENSOR / SIMULATED_REPLAY; thresholds stay PLACEHOLDER_UNCALIBRATED. The equations, constants and
original scenarios of the soil box are by Hoang Khac Anh Nhat (m13_3_box_reimpl.py). No operational claim.
"""
import copy
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
from importlib import metadata

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m13"))
import m13_3_box_reimpl as BOX  # noqa: E402
from src.iot.ingestion.contract_v2 import load_contract  # noqa: E402
from src.iot.ingestion.payload_v2 import SENSORS, decode_payload_v2, encode_payload_v2  # noqa: E402
from src.iot.pipeline import run_pipeline  # noqa: E402
from src.iot.quality.qc_checks import apply_qc  # noqa: E402
from src.iot.quality.thresholds import PLACEHOLDER_UNCALIBRATED  # noqa: E402

OUT, P = "artifacts/results/m13_4", "m13_4_"
PLAN = "artifacts/decisions/m13_4_plan.md"
PLAN_SHA = "8217cf9a8d1e39da25b0c4f8db51df6bd3c388c767b9626a1be5a35e4ac1441e"
SEED = 42
TRANS = "SIMULATED_REPLAY"

PROV = "SIMULATED_SENSOR"
SOIL, ROT, ACC = "soil_moisture_20cm", "rotation_x", "acceleration_z"
CHANNELS = (SOIL, ROT, ACC)
T0 = pd.Timestamp("2026-01-01T00:00:00Z")
ONSETS = (40, 150)
PAD = 5
DRIFT_MIN, DRIFT_PTS = 120, 5.0
E7_REASON = {"hex": "BAD_HEX", "len31": "BAD_LENGTH", "ver3": "BAD_VERSION", "unreg": "UNREGISTERED_NODE",
             "prov": "UNREGISTERED_NODE"}
UNREGISTERED_CODE, THIRD_PARTY_CODE = 250, 1

# (code, variant, rows of the fault, channels compared)
CASES = (
    *(("E1", f"D{d}", d, CHANNELS) for d in (5, 20, 60)),
    ("E2", "120pct", 1, (SOIL,)),
    ("E3", "+20", 1, (SOIL,)),
    ("E3", "+3", 1, (SOIL,)),
    ("E4", "H30", 30, (SOIL,)),
    ("E4", "H90", 90, (SOIL,)),
    ("E5", "+5in120", DRIFT_MIN + 1, (SOIL,)),
    ("E6", "stuck90", 90, (ROT,)),
    ("E6", "spike30", 1, (ROT,)),
    *(("E7", k, 1, CHANNELS) for k in E7_REASON),
    ("E8", "resend", 1, CHANNELS),
)


# ------------------------------------------------------------------ oracle (plan section 4; never calls src QC or health)
def oracle(code, variant, n_fault, onset, minutes):
    """Expected (flag, reason, health) per minute, from the plan section 4 table only."""
    k = np.asarray(minutes) - onset  # 0 = first faulty row
    exp = pd.DataFrame({"flag": "VALID", "reason": "NONE", "health": "VALID"}, index=np.asarray(minutes))
    if code == "E1":
        hit = (k >= 0) & (k < n_fault)
        exp.loc[hit, ["flag", "reason"]] = ["MISSING", "MISSING_VALUE"]
        exp.loc[hit, "health"] = np.where(k[hit] + 1 >= 30, "FAILED", "DEGRADED")
    elif code == "E2" or (code, variant) == ("E3", "+20"):
        exp.loc[(k == 0) | (k == 1)] = ["OUTLIER", "ROC_OUTLIER", "DEGRADED"]
    elif (code, variant) == ("E4", "H90"):
        exp.loc[(k >= 59) & (k < n_fault)] = ["STUCK", "STUCK_VARIANCE", "FAILED"]
    elif code == "E7":
        exp.loc[k == 0] = ["MISSING", "MISSING_VALUE", "DEGRADED"]
    return exp


def rule_reference(tenths):
    """Independent restatement of the soil rules on encoded tenths of a point (None = missing); used only to classify
    mismatches (D5). ROC: > 50 tenths per 1-min step; STUCK: 60 equal samples in a row; FAILED: 30 bad rows or STUCK."""
    out, run, bad, stuck_seen = [], 0, 0, False
    for i, x in enumerate(tenths):
        prev = tenths[i - 1] if i else None
        run = 0 if x is None else (run + 1 if x == prev else 1)
        if x is None:
            f = ("MISSING", "MISSING_VALUE")
        elif prev is not None and abs(x - prev) > 50:
            f = ("OUTLIER", "ROC_OUTLIER")
        elif not 0 <= x <= 1000:
            f = ("OUTLIER", "RANGE_OUTLIER")
        elif run >= 60:
            f = ("STUCK", "STUCK_VARIANCE")
        else:
            f = ("VALID", "NONE")
        if f[0] == "VALID":
            bad, stuck_seen, h = 0, False, "VALID"
        else:
            bad += 1
            stuck_seen |= f[0] == "STUCK"
            h = "FAILED" if stuck_seen or bad >= 30 else "DEGRADED"
        out.append((*f, h))
    return out


# ------------------------------------------------------------------ clean signal and fault injection
def clean_values(box):
    """1-min frame indexed by minute with the three channels the plan feeds into payload v2."""
    return pd.DataFrame({SOIL: box["theta"].to_numpy() * 100, ROT: box["m4_tilt_mean_deg"].to_numpy(),
                         ACC: box["m4_acc_mean_g"].to_numpy()}, index=box["time_min"].to_numpy().astype(int))


def packet(node_code, minute, values, delay_s=0):
    payload = encode_payload_v2(node_code, int(minute), {s: values.get(s, math.nan) for s in SENSORS}, obs_age_s=0)
    at = T0 + pd.Timedelta(minutes=int(minute), seconds=delay_s)
    return {"gateway_id": "SIM_GW", "received_at": at.isoformat(), "rssi": None, "snr": None,
            "payload_hex": payload.hex()}


def inject(vals, node_code, code=None, variant=None, n_fault=0, onset=None):
    """Envelopes of one run with exactly one fault (code None = clean run)."""
    v = vals.copy()
    if code == "E2":
        v.loc[onset, SOIL] = 120.0
    elif code == "E3":
        v.loc[onset, SOIL] += float(variant)
    elif code == "E4":
        v.loc[onset:onset + n_fault - 1, SOIL] = v.at[onset, SOIL]
    elif code == "E5":
        v[SOIL] += DRIFT_PTS * np.clip((v.index.to_numpy() - onset) / DRIFT_MIN, 0.0, 1.0)
    elif (code, variant) == ("E6", "stuck90"):
        v.loc[onset:onset + n_fault - 1, ROT] = v.at[onset, ROT]
    elif (code, variant) == ("E6", "spike30"):
        v.loc[onset, ROT] += 30.0
    env = []
    for m, row in zip(v.index, v.to_dict("records")):
        if code == "E1" and onset <= m < onset + n_fault:
            continue
        e = packet(node_code, m, row)
        if code == "E7" and m == onset:
            h = e["payload_hex"]
            e["payload_hex"] = {"hex": "zz" + h[2:], "len31": h[:-2], "ver3": "03" + h[2:],
                                "unreg": f"{h[:2]}{UNREGISTERED_CODE:02x}{h[4:]}",
                                "prov": f"{h[:2]}{THIRD_PARTY_CODE:02x}{h[4:]}"}[variant]
        env.append(e)
        if code == "E8" and m == onset:
            env.append(packet(node_code, m, {**row, SOIL: row[SOIL] + 1.0}, delay_s=30))
    return env


def encoded_soil_tenths(envelopes, node_code, minutes):
    """Integer tenths of the soil value of the last decodable packet of this node per minute (None = no packet)."""
    last = {}
    for e in envelopes:
        try:
            d = decode_payload_v2(bytes.fromhex(e["payload_hex"]))
        except ValueError:
            continue
        if d["node_code"] == node_code:
            last[int((pd.Timestamp(e["received_at"]) - T0) // pd.Timedelta(minutes=1))] = round(d[SOIL] * 10)
    return [last.get(m) for m in minutes]


def fits(code, n_fault, onset, t_end):
    """D1: the whole fault, plus one row after it (not for the drift), lies inside the stream."""
    return onset + n_fault - 1 + (code != "E5") <= t_end


def onset_alt(code, n_fault, t_end):
    return t_end - (n_fault - 1) - (0 if code == "E5" else PAD)


def plan_runs(t_end):
    """[(slot, onset, status, case)] of one scenario: the plan slots 40/150, and one ALT run per case that cannot run."""
    out = []
    for case in CASES:
        code, _, n, _ = case
        ran = set()
        for o in ONSETS:
            ok = fits(code, n, o, t_end)
            out.append((str(o), o, "RUN" if ok else "NOT_RUN", case))
            if ok:
                ran.add(o)
        alt = onset_alt(code, n, t_end)
        if len(ran) < len(ONSETS) and alt not in ran:
            out.append(("ALT", alt, "RUN", case))
    return out


# ------------------------------------------------------------------ running and scoring
def exact_thresholds():
    return {**copy.deepcopy(PLACEHOLDER_UNCALIBRATED), "stuck_method": "exact"}


def pipeline(env, contract, registry, sp="1min", thresholds=None):
    return run_pipeline(env, contract, registry, PROV, TRANS, sampling_period=sp, thresholds=thresholds)


def to_minute(ts):
    return ((ts - T0) / pd.Timedelta(minutes=1)).astype(int).to_numpy()


def channel_frame(res, channel):
    """flag, reason, health of one channel indexed by minute."""
    q = res["qc_health"]
    q = q[q["sensor"] == channel]
    return pd.DataFrame({"flag": q["quality_flag"].to_numpy(), "reason": q["quality_reason"].to_numpy(),
                         "health": q["health_state"].to_numpy()}, index=to_minute(q["timestamp"]))


def flagged(res, channel):
    f = channel_frame(res, channel)
    return {int(m) for m in f.index[f["flag"] != "VALID"]}


def spans(minutes):
    """[40, 41, 42, 50] -> '40-42,50'"""
    out = []
    for m in sorted(minutes):
        if out and m == out[-1][1] + 1:
            out[-1][1] = m
        else:
            out.append([m, m])
    return ",".join(f"{a}-{b}" if a < b else str(a) for a, b in out)


def mismatch_rows(res, channels, exp):
    """{channel: {minute: 'expected -> got'}} over the comparison window."""
    out = {}
    for ch in channels:
        got = channel_frame(res, ch).reindex(exp.index)
        bad = ~(got == exp).all(axis=1)
        out[ch] = {int(m): "/".join(exp.loc[m]) + " -> " + "/".join(map(str, got.loc[m])) for m in exp.index[bad]}
    return out


def side_checks(code, variant, res, env, onset):
    """Quarantine and grid expectations of E7/E8 (D4); '' when they hold."""
    q, g = res["quarantine"], res["grid"]
    row = g[g["timestamp"] == T0 + pd.Timedelta(minutes=onset)]
    got = f"quarantine {list(q['reason'])}, n_packets {row['n_packets_in_bin'].tolist()}, soil {row[SOIL].tolist()}"
    if code == "E7":
        ok = list(q["reason"]) == [E7_REASON[variant]] and row["n_packets_in_bin"].tolist() == [0]
    elif code == "E8":
        late = next(e for e in env if e["received_at"].endswith(":30+00:00"))
        sent = decode_payload_v2(bytes.fromhex(late["payload_hex"]))[SOIL]
        ok = q.empty and row["n_packets_in_bin"].tolist() == [2] and row[SOIL].tolist() == [sent]
    else:
        ok = q.empty
    return "" if ok else got


def tilt_profile(res, thresholds):
    """Report only (plan section 6): rotation_x through the 'tilt' profile, by a direct apply_qc call."""
    lg = res["long"]
    d = lg[lg["sensor"] == ROT].assign(sensor="tilt")
    q = apply_qc(d[["node_id", "sensor", "timestamp", "value", "provenance"]], "1min", thresholds=thresholds)
    return {int(m) for m in to_minute(q["timestamp"])[(q["quality_flag"] != "VALID").to_numpy()]}


def run_everything(contract):
    """One full pass: cases, clean rows, G1 rows, coverage, and the frames for the cell-by-cell G3 comparison."""
    sims = BOX.run_all(seed=SEED)["box"]
    registry = {200 + i: {"node_id": f"BOX_{sid}", "provenance": PROV} for i, sid in enumerate(sims)}
    registry[THIRD_PARTY_CODE] = {"node_id": "Node1", "provenance": "THIRD_PARTY_SENSOR"}
    ex = exact_thresholds()
    cases, clean_rows, g1, frames, cov = [], [], [], [], {}

    def keep(key, res):
        frames.append((key, res["qc_health"], res["grid"], res["quarantine"], res["features"]))

    def all_runs(env):
        return {"variance": pipeline(env, contract, registry), "exact": pipeline(env, contract, registry, thresholds=ex),
                "10min": pipeline(env, contract, registry, "10min")}

    for i, (sid, box) in enumerate(sims.items()):
        code_n, vals = 200 + i, clean_values(box)
        minutes, t_end = vals.index.to_numpy(), int(vals.index[-1])
        env = inject(vals, code_n)
        base = all_runs(env)
        res = base["variance"]
        for k, r in base.items():
            keep((sid, "clean", k), r)
            for s in contract["sensors"]:
                f = channel_frame(r, s)["flag"]
                clean_rows.append({"scenario_id": sid, "run": k, "sensor": s,
                                   "channel": "data" if s in CHANNELS else "empty", "n_rows": len(f),
                                   **{x: int((f == x).sum()) for x in ("MISSING", "OUTLIER", "STUCK")},
                                   "flag_minutes": spans(f.index[f != "VALID"]) if s in CHANNELS else "",
                                   "provenance": PROV, "transmission": TRANS})
        n, ns = len(env), len(contract["sensors"])
        rows = {k: len(res[k]) for k in ("packets", "quarantine", "grid", "long", "qc_health", "features")}
        want = {"packets": n, "quarantine": 0, "grid": n, "long": n * ns, "qc_health": n * ns, "features": n}
        tags = all(set(res[k]["provenance"]) == {PROV} and set(res[k]["transmission"]) == {TRANS}
                   for k in ("packets", "grid", "long", "qc_health", "features"))
        g1.append({"scenario_id": sid, "rows": rows, "expected": want, "tags_ok": tags, "pass": rows == want and tags})
        base_flag = {(k, ch): flagged(r, ch) for k, r in base.items() for ch in CHANNELS}
        base_tilt = {"variance": tilt_profile(res, PLACEHOLDER_UNCALIBRATED), "exact": tilt_profile(res, ex)}
        for k, m in base_tilt.items():
            clean_rows.append({"scenario_id": sid, "run": f"tilt_profile_{k}", "sensor": ROT, "channel": "report_only",
                               "n_rows": len(minutes), "flag_minutes": spans(m), "provenance": PROV,
                               "transmission": TRANS})

        for slot, onset, status, (code, variant, n_fault, channels) in plan_runs(t_end):
            c = {"scenario_id": sid, "code": code, "variant": variant, "slot": slot, "onset_min": onset,
                 "n_fault_rows": n_fault, "status": status, "provenance": PROV, "transmission": TRANS}
            cases.append(c)
            if status != "RUN":
                continue
            env = inject(vals, code_n, code, variant, n_fault, onset)
            runs = all_runs(env)
            for k, r in runs.items():
                keep((sid, code, variant, onset, k), r)
            end = onset + n_fault - 1
            win = minutes[(minutes >= onset - PAD) & (minutes <= end + PAD)]
            exp = oracle(code, variant, n_fault, onset, win)
            method = "exact" if (code, variant) == ("E4", "H90") else "variance"
            main = runs[method]
            bad = mismatch_rows(main, channels, exp)
            side = side_checks(code, variant, main, env, onset)
            n_bad = sum(map(len, bad.values()))
            f_all = {ch: flagged(main, ch) for ch in channels}
            hits = [m for ch in channels for m in f_all[ch] if m >= onset and m in set(win)]
            c.update({"method": method, "window": f"{win[0]}-{win[-1]}", "match": n_bad == 0 and not side,
                      "n_mismatch_rows": n_bad, "latency_min": min(hits) - onset if hits else np.nan,
                      "n_flags_outside_window": sum(m not in set(win) for ch in channels for m in f_all[ch]),
                      "quarantine_reason": "|".join(main["quarantine"]["reason"])})
            if (code, variant) == ("E4", "H90"):
                st = {k: int((channel_frame(runs[k], SOIL).loc[onset:end, "flag"] == "STUCK").sum())
                      for k in ("exact", "variance")}
                c.update({"stuck_rows_exact": st["exact"], "stuck_rows_variance": st["variance"],
                          "stuck_rows_missed_by_variance": st["exact"] - st["variance"]})
            c["classification"], c["mismatch_detail"] = "", ""
            if not c["match"]:
                ref = pd.DataFrame(rule_reference(encoded_soil_tenths(env, code_n, minutes)), index=minutes,
                                   columns=["flag", "reason", "health"]).loc[win]
                rule_ok = bool((channel_frame(runs["exact"], SOIL).reindex(win) == ref).all(axis=None))
                other = any(bad[ch] for ch in channels if ch != SOIL)
                c["classification"] = "luật không bao phủ" if rule_ok and not other and not side else "lỗi code"
                parts = [f"{ch} {spans([m for m, v in d.items() if v == t])}: {t}"
                         for ch, d in bad.items() for t in dict.fromkeys(d.values())]
                c["mismatch_detail"] = "; ".join(parts + ([side] if side else []))
            after = set(range(onset, end + 2))
            bins = set(range(onset // 10 * 10, (end + 1) // 10 * 10 + 1, 10))
            for ch in channels:
                a = cov.setdefault((code, variant, ch), {"n_runs": 0, "variance": 0, "exact": 0, "10min": 0, "tilt": 0})
                a["n_runs"] += 1
                for k in ("variance", "exact", "10min"):
                    got = bool((flagged(runs[k], ch) - base_flag[k, ch]) & (bins if k == "10min" else after))
                    a[k] += got
                    c[f"caught_{k}"] = c.get(f"caught_{k}", False) or got
                if ch == ROT and code == "E6":
                    fl = {"exact": tilt_profile(runs["exact"], ex), "variance": tilt_profile(runs["variance"], PLACEHOLDER_UNCALIBRATED)}
                    fl = {k: (v - base_tilt[k]) & after for k, v in fl.items()}
                    c.update({f"tilt_profile_flags_{k}": spans(v) for k, v in fl.items()})
                    a["tilt"] += bool(fl["variance"])

    def word(k, n):
        return "bắt được" if k == n else ("không bắt được" if k == 0 else "một phần")

    cov = [{"code": code, "variant": variant, "channel": ch, "n_runs": a["n_runs"], "caught_1min_variance": a["variance"],
            "caught_1min_exact": a["exact"], "caught_10min": a["10min"], "result_1min": word(a["variance"], a["n_runs"]),
            "result_10min": word(a["10min"], a["n_runs"]),
            "caught_tilt_profile_direct": str(a["tilt"]) if (ch == ROT and code == "E6") else "",
            "provenance": PROV, "transmission": TRANS} for (code, variant, ch), a in cov.items()]
    return pd.DataFrame(cases), pd.DataFrame(clean_rows), g1, pd.DataFrame(cov), frames


def frames_equal(a, b):
    return len(a) == len(b) and all(x[0] == y[0] and all(p.equals(q) for p, q in zip(x[1:], y[1:])) for x, y in zip(a, b))


# ------------------------------------------------------------------ outputs
def write_text(name, text):
    with open(os.path.join(OUT, P + name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def lf_sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def by_code(cases):
    out = []
    for code, g in cases.groupby("code"):
        r = g[g["status"] == "RUN"]
        ok = r["match"].astype(bool)
        lit = r["slot"] != "ALT"
        out.append({"code": code, "n_run": len(r), "n_match": int(ok.sum()), "n_mismatch": int((~ok).sum()),
                    "plan_slots_run": int(lit.sum()), "plan_slots_mismatch": int((~ok & lit).sum()),
                    "alt_run": int((~lit).sum()), "alt_mismatch": int((~ok & ~lit).sum()),
                    "n_not_run": int((g["status"] == "NOT_RUN").sum())})
    return out


def main():
    assert lf_sha(PLAN) == PLAN_SHA, "plan changed"
    os.makedirs(OUT, exist_ok=True)
    contract = load_contract()
    cases, clean, g1, cov, fr1 = run_everything(contract)
    cases2, clean2, g1b, cov2, fr2 = run_everything(contract)
    g3 = frames_equal(fr1, fr2) and cases.equals(cases2) and clean.equals(clean2) and cov.equals(cov2) and g1 == g1b
    ran = cases[cases["status"] == "RUN"]
    ok = ran["match"].astype(bool)
    ok_g1, ok_g2 = all(x["pass"] for x in g1), bool(ok.all())
    verdict = "M13_4_PASS" if ok_g1 and ok_g2 and g3 else "M13_4_FINDINGS"
    data = clean[clean["channel"] == "data"]
    gate = {"milestone": "m13_4", "verdict": verdict, "G1_pass": ok_g1, "G2_pass": ok_g2, "G3_pass": bool(g3),
            "n_cases_run": len(ran), "n_match": int(ok.sum()), "n_mismatch": int((~ok).sum()),
            "n_not_run": int((cases["status"] == "NOT_RUN").sum()),
            "mismatch_by_class": ran.loc[~ok, "classification"].value_counts().to_dict(), "by_code": by_code(cases),
            "clean_flags_on_data_channels": {k: {x: int(g[x].sum()) for x in ("MISSING", "OUTLIER", "STUCK")}
                                             for k, g in data.groupby("run")},
            "G1": g1, "n_pipeline_runs_compared_G3": len(fr1), "thresholds": PLACEHOLDER_UNCALIBRATED["status"],
            "provenance": PROV, "transmission": TRANS, "plan_sha256": PLAN_SHA}
    for name, df in (("cases", cases), ("coverage", cov), ("clean_flags", clean)):
        write_text(name + ".csv", df.to_csv(index=False, lineterminator="\n"))
    write_text("gate_result.json", json.dumps(gate, ensure_ascii=False, indent=2) + "\n")
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    files = (PLAN, "artifacts/decisions/m13_4_deviations.md", "experiments/iot/m13/run_m13_4_fault_injection.py",
             "experiments/iot/m13/m13_3_box_reimpl.py", "config/sensor_contract_v2.yaml", "src/iot/pipeline.py",
             "src/iot/quality/qc_checks.py", "src/iot/quality/qc_v2.py", "src/iot/quality/thresholds.py",
             "src/iot/health/node_health.py", "src/iot/ingestion/ingest.py", "src/iot/ingestion/regularize.py")
    env = {"python": platform.python_version(), "platform": platform.platform(), "seed": SEED,
           "packages": {k: metadata.version(k) for k in ("numpy", "pandas", "pyyaml")}, "git_head_at_run": head,
           "sha256_lf": {f: lf_sha(f) for f in files}}
    write_text("environment.json", json.dumps(env, indent=2) + "\n")
    print(json.dumps({k: v for k, v in gate.items() if k != "G1"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
