"""m12_6: test fixtures for the causal-feature golden test and the payload v2 test vectors.

1. Copies the M11.4 3h_change input/output (results/m11_4/) to tests/fixtures/m11_golden/ as parquet. CSVs are
   parsed with float_precision="round_trip" (the default C parser can differ by 1 ulp; deviation D1). The m12_1
   fixtures and their manifest are not touched; this script writes fixtures_manifest_m12_6.json.
2. Writes tests/fixtures/payload_v2_vectors.json (frozen encoder output, for the future node firmware).
Read-only on results/m11_4/. Run from the repo root.
"""
import hashlib
import json
import math
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.abspath("."))

from src.iot.ingestion.payload_v2 import SENSORS, encode_payload_v2  # noqa: E402

SRC_DIR = "results/m11_4"
OUT_DIR = "tests/fixtures/m11_golden"
VECTORS = "tests/fixtures/payload_v2_vectors.json"
FILES = {
    "m11_4_sensor_simulation": ("m11_4_sensor_simulation_roundtrip",
                                ["timestamp", "scenario_id", "soil_moisture", "pressure", "ground_displacement", "tilt"],
                                "3h_change input (wide, 5 scenarios x 1008 rows, after S0 noise), round-trip parse"),
    "m11_4_temporal_features": ("m11_4_temporal_features", None, "M11.4 C7 3h_change output, round-trip parse"),
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def golden():
    entries = []
    for stem, (out_stem, cols, role) in FILES.items():
        src = f"{SRC_DIR}/{stem}.csv"
        dst = f"{OUT_DIR}/{out_stem}.parquet"
        df = pd.read_csv(src, float_precision="round_trip")
        if cols is not None:
            df = df[cols]
        df.to_parquet(dst, index=False)
        back = pd.read_parquet(dst)
        assert back.shape == df.shape and list(back.columns) == list(df.columns)
        entries.append({"fixture": os.path.basename(dst), "role": role, "source_path": src, "source_sha256": sha256(src),
                        "fixture_sha256": sha256(dst), "rows": int(df.shape[0]), "columns": list(df.columns),
                        "provenance": "SIMULATED_SENSOR"})
    manifest = {"task": "m12_6", "source_script": "experiments/iot/m11/run_m11_4_correction.py (C7, lines 405-424)",
                "parse": "pandas.read_csv(float_precision='round_trip')", "files": entries}
    with open(f"{OUT_DIR}/fixtures_manifest_m12_6.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    return entries


def vectors():
    nan = math.nan
    cases = [
        ("pukrongta_node1_first_row", 1, 0, None,
         dict(soil_moisture_20cm=0.0, soil_moisture_40cm=0.0, soil_moisture_60cm=0.0, temperature=33.0, humidity=70.0,
              rotation_x=26.11, rotation_y=-23.61, rotation_z=-41.72, acceleration_x=0.64, acceleration_y=0.21,
              acceleration_z=0.36, rain_raw=0.0, vibration_raw=0.0)),
        ("all_missing", 2, 65535, 0, {s: nan for s in SENSORS}),
        ("extremes", 16, 1234, 600,
         dict(soil_moisture_20cm=100.0, soil_moisture_40cm=55.5, soil_moisture_60cm=0.1, temperature=-9.5, humidity=99.9,
              rotation_x=-179.99, rotation_y=179.99, rotation_z=0.0, acceleration_x=-16.0, acceleration_y=15.99,
              acceleration_z=0.01, rain_raw=4095.0, vibration_raw=1023.0)),
    ]
    out = []
    for name, node, seq, age, values in cases:
        out.append({"name": name, "node_code": node, "seq": seq, "obs_age_s": age,
                    "values": {k: (None if math.isnan(v) else v) for k, v in values.items()},
                    "payload_hex": encode_payload_v2(node, seq, values, age).hex()})
    with open(VECTORS, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"payload_version": 2, "note": "null = missing (sentinel)", "vectors": out}, f, indent=2)
        f.write("\n")
    return out


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    e = golden()
    v = vectors()
    print(f"wrote {len(e)} golden fixtures and {len(v)} payload vectors")


if __name__ == "__main__":
    main()
