"""m13_5 (plan artifacts/decisions/m13_5_plan.md): what should an IMU node send every 10 min over LoRa? Raw (C), payload v2
instant sample (A), or payload v2 + 10-byte feature block (B). Software test and design record.

    python experiments/iot/m13/run_m13_5_edge_payload.py

Every record is SIMULATED_SENSOR (one 240-min M4 stream on a fixed time schedule). The M4 equations and constants are by
Hoang Khac Anh Nhat. No operational claim.
"""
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
import m13_5_edge as E  # noqa: E402
from src.iot.ingestion.lora_parser import parse_lora_packet  # noqa: E402
from src.iot.ingestion.payload_v2 import FIELDS, SENSORS, decode_payload_v2, encode_payload_v2  # noqa: E402

OUT, P = "artifacts/results/m13_5", "m13_5_"
PLAN = "artifacts/decisions/m13_5_plan.md"
PLAN_SHA = "cf6694824ac32923b2219118471f343794cbc2d29e96ed9b542794be70e2b9e5"
PROV, TRANS, SEED = "SIMULATED_SENSOR", "SIMULATED_REPLAY", 42
T0 = pd.Timestamp("2026-01-01T00:00:00Z")
NODE_CODE, REGISTRY = 210, {210: {"node_id": "BOX_IMU", "provenance": PROV}}
SIZES, SFS = {"A": 32, "B": 42, "C": 120}, range(7, 13)
PACKETS_PER_H = {"A": 6, "B": 6, "C": 3600}
LORAWAN_OVERHEAD, DUTY_S_PER_H, DWELL_S = 13, 36.0, 0.4
RAW_BYTES = 6 * 2 * 10 * 600
SF_MAX_RULE, VISIBLE_FACTOR = 10, 3.0
STATES = BOX.STATES


# ------------------------------------------------------------------ uplinks
def sample_values(acc, gyro):
    """Payload v2 values (A) of one instant sample in raw counts."""
    ax, ay, az = acc / E.LSB_ACC
    v = {s: math.nan for s in SENSORS}
    v.update({"acceleration_x": ax, "acceleration_y": ay, "acceleration_z": az,
              "rotation_x": float(E.tilt_deg(ax, az)), "rotation_y": float(E.tilt_deg(ay, az))})
    return v


def build_uplinks(raw):
    acc = raw[["ax_raw", "ay_raw", "az_raw"]].to_numpy().astype(float)
    gyro = raw[["gx_raw", "gy_raw", "gz_raw"]].to_numpy().astype(float)
    tilt_true, state = raw["tilt_deg"].to_numpy(), raw["state"].to_numpy()
    rows, g1, prev = [], {"payload_max_err_over_half_step": 0.0, "block_max_err_over_half_step": 0.0, "parsed": 0}, None
    for k in range(len(raw) // E.UPLINK_N):
        lo, hi = k * E.UPLINK_N, (k + 1) * E.UPLINK_N
        t = (k + 1) * 10
        vals = sample_values(acc[hi - 1], gyro[hi - 1])
        payload = encode_payload_v2(NODE_CODE, k, vals, obs_age_s=0)
        dec = decode_payload_v2(payload)
        for name, _, scale, _ in FIELDS:
            assert math.isnan(dec[name]) == math.isnan(vals[name])
            if not math.isnan(vals[name]):
                g1["payload_max_err_over_half_step"] = max(g1["payload_max_err_over_half_step"],
                                                           abs(dec[name] - vals[name]) * scale / 0.5)
        env = {"gateway_id": "SIM_GW", "received_at": (T0 + pd.Timedelta(minutes=t)).isoformat(), "rssi": None, "snr": None,
               "payload_hex": payload.hex()}
        rec = parse_lora_packet(env, REGISTRY, PROV, TRANS)  # raises PacketRejected if it would be quarantined
        g1["parsed"] += int(rec["node_id"] == "BOX_IMU" and rec["provenance"] == PROV)
        blk = E.uplink_block(acc[lo:hi], gyro[lo:hi], prev)
        prev = blk["tilt_mean_deg"]
        block = E.encode_feature_block(blk)
        bd = E.decode_feature_block(block)
        for name, _, scale, _ in E.BLOCK_FIELDS:
            g1["block_max_err_over_half_step"] = max(g1["block_max_err_over_half_step"], abs(bd[name] - blk[name]) * scale / 0.5)
        a_raw = np.array([vals[f"acceleration_{c}"] for c in "xyz"])
        a_dec = np.array([dec[f"acceleration_{c}"] for c in "xyz"])
        base = {"uplink_min": t, "state": state[hi - 1], "tilt_true_deg": tilt_true[hi - 1], "provenance": PROV,
                "transmission": TRANS}
        rows += [
            {**base, "scheme": "A", "payload_bytes": len(payload), "tilt_sent_deg": dec["rotation_x"],
             "dyn_repr_g": abs(np.linalg.norm(a_raw) - 1.0), "dyn_repr_after_decode_g": abs(np.linalg.norm(a_dec) - 1.0)},
            {**base, "scheme": "B", "payload_bytes": len(payload) + len(block), "tilt_sent_deg": bd["tilt_mean_deg"],
             "dyn_repr_g": bd["dyn_rms_max_g"], "dyn_repr_after_decode_g": bd["dyn_rms_max_g"],
             "tilt_delta_deg": bd["tilt_delta_deg"], "gyro_rms_max_degs": bd["gyro_rms_max_degs"], "n_windows": bd["n_windows"]},
            {**base, "scheme": "C", "payload_bytes": RAW_BYTES, "tilt_sent_deg": float(E.tilt_deg(a_raw[0], a_raw[2])),
             "n_windows": np.nan, "dyn_repr_g": np.nan, "dyn_repr_after_decode_g": np.nan}]
    return pd.DataFrame(rows), g1


# ------------------------------------------------------------------ airtime and retention
def airtime_table():
    rows = []
    for s, n in SIZES.items():
        for sf in SFS:
            t = E.airtime_s(n, sf)
            per_h = t * PACKETS_PER_H[s]
            rows.append({"scheme": s, "payload_bytes": n, "sf": sf, "airtime_ms": round(t * 1e3, 3),
                         "airtime_with_13B_overhead_ms": round(E.airtime_s(n + LORAWAN_OVERHEAD, sf) * 1e3, 3),
                         "packets_per_h": PACKETS_PER_H[s], "airtime_s_per_h": round(per_h, 3),
                         "duty_1pct_ok": per_h <= DUTY_S_PER_H, "dwell_400ms_ok": t <= DWELL_S,
                         "both_ok": per_h <= DUTY_S_PER_H and t <= DWELL_S, "provenance": PROV})
    return pd.DataFrame(rows)


def retention(up):
    rows = []
    for s in ("A", "B", "C"):
        g = up[up["scheme"] == s]
        stable = g.loc[g["state"] == "STABLE", "dyn_repr_g"].median()
        stable_dec = g.loc[g["state"] == "STABLE", "dyn_repr_after_decode_g"].median()
        after = g[g["uplink_min"] > BOX.STATE_START_MIN["DEFORMATION"]]
        seen = after[after["dyn_repr_g"] > VISIBLE_FACTOR * stable]["uplink_min"]
        seen_dec = after[after["dyn_repr_after_decode_g"] > VISIBLE_FACTOR * stable_dec]["uplink_min"]

        def lat(x):
            return float(x.iloc[0] - BOX.STATE_START_MIN["DEFORMATION"]) if len(x) else "không thấy"

        for st in (*STATES, "ALL"):
            h = g if st == "ALL" else g[g["state"] == st]
            e = h["tilt_sent_deg"] - h["tilt_true_deg"]
            m, md = h["dyn_repr_g"].median(), h["dyn_repr_after_decode_g"].median()
            rows.append({"scheme": s, "state": st, "n_uplinks": len(h), "tilt_rmse_deg": float(np.sqrt((e ** 2).mean())),
                         "dyn_median_g": m, "dyn_ratio_to_stable": m / stable if stable else np.nan,
                         "dyn_median_after_decode_g": md,
                         "dyn_ratio_to_stable_after_decode": md / stable_dec if stable_dec else np.nan,
                         "first_visible_latency_min": lat(seen) if s != "C" and st == "ALL" else "",
                         "first_visible_latency_min_after_decode":
                             (lat(seen_dec) if stable_dec else "không xác định") if s != "C" and st == "ALL" else "",
                         "provenance": PROV})
    return pd.DataFrame(rows)


def g3_features(raw):
    acc, gyro = (raw[[f"{p}{c}_raw" for c in "xyz"]].to_numpy() for p in ("a", "g"))
    f, m4 = E.window_features(acc, gyro), BOX.m4_features(raw)
    out = {}
    for s in STATES:
        i = (m4["state"] == s).to_numpy()
        dt = np.abs(f["tilt_deg"][i] - m4["tilt_mean_deg"].to_numpy()[i])
        dd = np.abs(f["dyn_rms_g"][i] - m4["dyn_rms_g"].to_numpy()[i])
        out[s] = {"n_windows": int(i.sum()), "tilt_abs_diff_max_deg": float(dt.max()),
                  "dyn_rms_edge_median_g": float(np.median(f["dyn_rms_g"][i])),
                  "dyn_rms_m4_median_g": float(np.median(m4["dyn_rms_g"].to_numpy()[i])),
                  "dyn_rms_abs_diff_max_g": float(dd.max())}
    return out


def compute():
    raw = BOX.m4_raw(seed=SEED)
    up, g1 = build_uplinks(raw)
    return up, airtime_table(), retention(up), g1, g3_features(raw)


# ------------------------------------------------------------------ outputs
def write_text(name, text):
    with open(os.path.join(OUT, P + name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def lf_sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def main():
    assert lf_sha(PLAN) == PLAN_SHA, "plan changed"
    os.makedirs(OUT, exist_ok=True)
    up, air, ret, g1, g3 = compute()
    again = compute()
    g4 = up.equals(again[0]) and air.equals(again[1]) and ret.equals(again[2]) and g1 == again[3] and g3 == again[4]
    ok1 = (g1["payload_max_err_over_half_step"] <= 1 + 1e-9 and g1["block_max_err_over_half_step"] <= 1 + 1e-9
           and g1["parsed"] == 24)
    hand = {(32, 7): 0.071936, (42, 10): 0.534528, (32, 12): 1.810432}  # tests/iot/test_m13_5_edge_payload.py docstring
    ok2 = (all(abs(E.airtime_s(n, sf) - t) < 1e-12 for (n, sf), t in hand.items())
           and all(E.airtime_s(n, a) < E.airtime_s(n, a + 1) for n in range(1, 223) for a in range(7, 12))
           and all(E.airtime_s(n, sf) <= E.airtime_s(n + 1, sf) for n in range(1, 222) for sf in SFS))
    ok3 = g3["STABLE"]["tilt_abs_diff_max_deg"] <= 0.1
    verdict = "M13_5_PASS" if ok1 and ok2 and ok3 and g4 else "M13_5_FINDINGS"

    b = air[air["scheme"] == "B"].set_index("sf")["both_ok"]
    low = b[b.index <= SF_MAX_RULE]
    ratio = {s: ret[ret["scheme"] == s].set_index("state")["dyn_ratio_to_stable"] for s in "AB"}
    cond2 = all(ratio["B"][st] >= ratio["A"][st] for st in ("DEFORMATION", "SLIDING"))
    fits_one = SIZES["B"] <= 51
    cond1_all, cond1_any = bool(fits_one and low.all()), bool(fits_one and low.any())
    rec = {"rule_reading_main_D1a": "B ở mọi SF 7-10", "B_fits_one_packet": fits_one, "cond1_all_sf_le_10": cond1_all,
           "cond1_any_sf_le_10": cond1_any, "cond2_visible_ratio_B_ge_A": bool(cond2),
           "recommendation": "B" if cond1_all and cond2 else "KEEP_PAYLOAD_V2",
           "recommendation_if_any_sf_reading": "B" if cond1_any and cond2 else "KEEP_PAYLOAD_V2",
           "max_sf_both_ok": {s: (int(g.index.max()) if len(g := air[(air.scheme == s) & air.both_ok].set_index("sf")) else None)
                              for s in "ABC"},
           "A_both_ok_all_sf_le_10": bool(air[(air.scheme == "A") & (air.sf <= SF_MAX_RULE)]["both_ok"].all())}
    gate = {"milestone": "m13_5", "verdict": verdict, "G1_pass": bool(ok1), "G2_pass": bool(ok2), "G3_pass": bool(ok3),
            "G4_pass": bool(g4), "G1": g1, "G3": g3, "recommendation_rule": rec,
            "C_packets_per_10min": {str(n): math.ceil(RAW_BYTES / n) for n in (51, 115, 222)}, "C_bytes_per_10min": RAW_BYTES,
            "provenance": PROV, "transmission": TRANS, "plan_sha256": PLAN_SHA}
    for name, df in (("airtime", air), ("uplinks", up), ("retention", ret)):
        write_text(name + ".csv", df.to_csv(index=False, lineterminator="\n"))
    write_text("gate_result.json", json.dumps(gate, ensure_ascii=False, indent=2) + "\n")
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    files = (PLAN, "artifacts/decisions/m13_5_deviations.md", "experiments/iot/m13/run_m13_5_edge_payload.py",
             "experiments/iot/m13/m13_5_edge.py", "experiments/iot/m13/m13_3_box_reimpl.py", "src/iot/ingestion/payload_v2.py",
             "src/iot/ingestion/lora_parser.py")
    env = {"python": platform.python_version(), "platform": platform.platform(), "seed": SEED,
           "packages": {k: metadata.version(k) for k in ("numpy", "pandas")}, "git_head_at_run": head,
           "sha256_lf": {f: lf_sha(f) for f in files}}
    write_text("environment.json", json.dumps(env, indent=2) + "\n")
    print(json.dumps(gate, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
