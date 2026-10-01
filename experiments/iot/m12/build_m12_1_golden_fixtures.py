"""m12_1: copy the M11.4 golden input/output tables to tests/fixtures/m11_golden/ as parquet.

Read-only on results/m11_4/. Run from the repo root.
"""
import hashlib
import json
import os

import pandas as pd

SRC_DIR = "results/m11_4"
OUT_DIR = "tests/fixtures/m11_golden"
FILES = {
    "m11_4_sensor_simulation": "input stream (wide, 5 scenarios x 1008 rows, after S0 noise)",
    "m11_4_quality_control": "M11.4 QC output (long)",
    "m11_4_sensor_health": "M11.4 health output (long)",
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    entries = []
    for stem, role in FILES.items():
        src = f"{SRC_DIR}/{stem}.csv"
        dst = f"{OUT_DIR}/{stem}.parquet"
        df = pd.read_csv(src)
        df.to_parquet(dst, index=False)
        back = pd.read_parquet(dst)
        assert back.shape == df.shape and list(back.columns) == list(df.columns)
        entries.append({
            "fixture": os.path.basename(dst),
            "role": role,
            "source_path": src,
            "source_sha256": sha256(src),
            "fixture_sha256": sha256(dst),
            "rows": int(df.shape[0]),
            "columns": list(df.columns),
            "provenance": "SIMULATED_SENSOR",
        })
    total = sum(os.path.getsize(f"{OUT_DIR}/{e['fixture']}") for e in entries)
    manifest = {
        "task": "m12_1",
        "source_script": "experiments/iot/m11/run_m11_4_correction.py",
        "scenarios": "all five (S0-S4), complete; no scenario truncated",
        "total_fixture_bytes": total,
        "files": entries,
    }
    with open(f"{OUT_DIR}/fixtures_manifest.json", "w", newline="\n") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    print(f"wrote {len(entries)} fixtures, {total} bytes")


if __name__ == "__main__":
    main()
