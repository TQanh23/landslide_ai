"""m13_4 (plan artifacts/decisions/m13_4_plan.md): software test of run_pipeline (ingest, grid, QC, health) with sensor
faults injected into the soil-box simulation.

    python experiments/iot/m13/run_m13_4_fault_injection.py

Every record is SIMULATED_SENSOR / SIMULATED_REPLAY; thresholds stay PLACEHOLDER_UNCALIBRATED. The equations, constants and
original scenarios of the soil box are by Hoang Khac Anh Nhat (m13_3_box_reimpl.py). No operational claim.
"""
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("experiments/iot/m13"))
from src.iot.ingestion.payload_v2 import SENSORS, decode_payload_v2, encode_payload_v2  # noqa: E402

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
