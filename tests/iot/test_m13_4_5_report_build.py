"""m13_4 / m13_5: the committed report scripts rebuild the committed reports byte for byte."""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("m", ["m13_4", "m13_5"])
def test_report_rebuilds_byte_for_byte(m, tmp_path):
    out = tmp_path / "report.md"
    r = subprocess.run([sys.executable, f"experiments/iot/m13/build_{m}_report.py", "--out", str(out)], cwd=ROOT,
                       env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    want = (ROOT / f"artifacts/results/{m}/{m}_report.md").read_bytes()
    assert hashlib.sha256(out.read_bytes()).hexdigest() == hashlib.sha256(want).hexdigest()
