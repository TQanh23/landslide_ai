"""m12_6: payload v2 encode/decode (src/iot/ingestion/payload_v2.py)."""
import json
import math
from pathlib import Path

import numpy as np
import pytest
import yaml

from src.iot.ingestion.payload_v2 import (FIELDS, PAYLOAD_LENGTH, SENSORS, PayloadError, decode_payload_v2,
                                          encode_payload_v2)

ROOT = Path(__file__).resolve().parents[2]
VECTORS = ROOT / "tests" / "fixtures" / "payload_v2_vectors.json"


def _values(**kw):
    v = {s: 1.0 for s in SENSORS}
    v.update(kw)
    return v


def test_all_missing_vector_derived_by_hand():
    p = encode_payload_v2(2, 0xFFFF, {s: math.nan for s in SENSORS}, obs_age_s=0)
    expected = "0202ffff0000" + "ffff" * 3 + "7fff" + "ffff" + "7fff" * 6 + "ffff" * 2
    assert p.hex() == expected
    d = decode_payload_v2(p)
    assert d["node_code"] == 2 and d["seq"] == 0xFFFF and d["obs_age_s"] == 0
    assert all(math.isnan(d[s]) for s in SENSORS)


def test_round_trip_exact_on_two_decimal_values():
    rng = np.random.default_rng(2026)
    for _ in range(500):
        vals = {}
        for name, code, scale, _ in FIELDS:
            lo, hi = (0, 6000) if code == "H" else (-18000, 18000)
            n = int(rng.integers(lo, hi))
            vals[name] = float(f"{n / scale:.{len(str(scale)) - 1}f}")  # decimal text, parsed as a CSV would be
        d = decode_payload_v2(encode_payload_v2(1, 7, vals))
        assert all(d[s] == vals[s] for s in SENSORS)
        assert d["obs_age_s"] is None


def test_length_and_version_errors():
    p = encode_payload_v2(1, 1, _values())
    assert len(p) == PAYLOAD_LENGTH
    for bad, reason in ((p[:-1], "BAD_LENGTH"), (p + b"\x00", "BAD_LENGTH"), (b"", "BAD_LENGTH"),
                        (b"\x03" + p[1:], "BAD_VERSION")):
        with pytest.raises(PayloadError) as e:
            decode_payload_v2(bad)
        assert e.value.reason == reason


def test_encoder_rejects_out_of_range_and_missing_fields():
    with pytest.raises(PayloadError):
        encode_payload_v2(1, 1, _values(temperature=4000.0))  # int16 x10 overflow
    with pytest.raises(PayloadError):
        encode_payload_v2(1, 1, _values(soil_moisture_20cm=-1.0))  # uint16 cannot be negative
    with pytest.raises(PayloadError):
        encode_payload_v2(1, 70000, _values())
    v = _values()
    del v["humidity"]
    with pytest.raises(PayloadError):
        encode_payload_v2(1, 1, v)


def test_frozen_vectors():
    vec = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert vec["payload_version"] == 2
    for case in vec["vectors"]:
        vals = {k: (math.nan if v is None else v) for k, v in case["values"].items()}
        assert encode_payload_v2(case["node_code"], case["seq"], vals, case["obs_age_s"]).hex() == case["payload_hex"]
        d = decode_payload_v2(bytes.fromhex(case["payload_hex"]))
        assert np.array_equal([d[s] for s in SENSORS], [vals[s] for s in SENSORS], equal_nan=True)


def test_layout_matches_contract():
    c = yaml.safe_load((ROOT / "config" / "sensor_contract_v2.yaml").read_text(encoding="utf-8"))["payload"]
    assert c["version"] == 2 and c["length_bytes"] == PAYLOAD_LENGTH
    fields = {f["name"]: f for f in c["fields"]}
    offset = 6
    for name, code, scale, sentinel in FIELDS:
        f = fields[name]
        assert f["offset"] == offset and f["scale"] == scale and f["missing"] == sentinel
        assert f["type"] == ("uint16" if code == "H" else "int16")
        offset += 2
    assert offset == PAYLOAD_LENGTH
