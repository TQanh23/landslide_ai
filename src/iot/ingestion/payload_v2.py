"""Uplink payload v2 (m12_6): 32 bytes, big-endian, independent of the transport (LoRa P2P or LoRaWAN).

Layout: config/sensor_contract_v2.yaml (payload); decision record artifacts/decisions/m12_6_plan.md section 2.
Each sensor value is an integer scaled by a fixed factor. Decoding divides by the factor: IEEE-754 division is
correctly rounded, so a value with at most log10(scale) decimals decodes to the float its decimal text parses to.
Missing values use a sentinel (0xFFFF for uint16, 0x7FFF for int16). Pure functions: no file I/O.
"""
import math
import struct

PAYLOAD_VERSION = 2
PAYLOAD_LENGTH = 32
OBS_AGE_UNKNOWN = 0xFFFF

# (sensor, struct code, scale, missing sentinel), in payload order after the 6-byte header.
FIELDS = (
    ("soil_moisture_20cm", "H", 10, 0xFFFF),
    ("soil_moisture_40cm", "H", 10, 0xFFFF),
    ("soil_moisture_60cm", "H", 10, 0xFFFF),
    ("temperature", "h", 10, 0x7FFF),
    ("humidity", "H", 10, 0xFFFF),
    ("rotation_x", "h", 100, 0x7FFF),
    ("rotation_y", "h", 100, 0x7FFF),
    ("rotation_z", "h", 100, 0x7FFF),
    ("acceleration_x", "h", 100, 0x7FFF),
    ("acceleration_y", "h", 100, 0x7FFF),
    ("acceleration_z", "h", 100, 0x7FFF),
    ("rain_raw", "H", 1, 0xFFFF),
    ("vibration_raw", "H", 1, 0xFFFF),
)
SENSORS = tuple(f[0] for f in FIELDS)
_STRUCT = struct.Struct(">BBHH" + "".join(f[1] for f in FIELDS))
# Encodable integer range per struct code; the sentinel is reserved.
_RANGE = {"H": (0, 0xFFFE), "h": (-0x8000, 0x7FFE)}
assert _STRUCT.size == PAYLOAD_LENGTH


class PayloadError(ValueError):
    """Payload cannot be encoded or decoded. `reason` is a quarantine reason code."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason


def _is_missing(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


def encode_payload_v2(node_code: int, seq: int, values: dict, obs_age_s=None) -> bytes:
    """Reference encoder (what the node firmware sends). values: {sensor: float or NaN/None}; all 13 required."""
    if not 0 <= node_code <= 0xFF:
        raise PayloadError("VALUE_OUT_OF_RANGE", f"node_code {node_code}")
    if not 0 <= seq <= 0xFFFF:
        raise PayloadError("VALUE_OUT_OF_RANGE", f"seq {seq}")
    if obs_age_s is None:
        age = OBS_AGE_UNKNOWN
    elif 0 <= obs_age_s < OBS_AGE_UNKNOWN:
        age = int(obs_age_s)
    else:
        raise PayloadError("VALUE_OUT_OF_RANGE", f"obs_age_s {obs_age_s}")
    missing_keys = [s for s in SENSORS if s not in values]
    if missing_keys:
        raise PayloadError("MISSING_FIELD", f"no value for {missing_keys}")
    ints = []
    for name, code, scale, sentinel in FIELDS:
        v = values[name]
        if _is_missing(v):
            ints.append(sentinel)
            continue
        n = round(float(v) * scale)
        lo, hi = _RANGE[code]
        if not lo <= n <= hi:
            raise PayloadError("VALUE_OUT_OF_RANGE", f"{name}={v}")
        ints.append(n)
    return _STRUCT.pack(PAYLOAD_VERSION, node_code, seq, age, *ints)


def decode_payload_v2(payload: bytes) -> dict:
    """bytes -> {version, node_code, seq, obs_age_s (None if unknown), sensor: float (NaN if missing)}."""
    if len(payload) == 0:
        raise PayloadError("BAD_LENGTH", "empty payload")
    if payload[0] != PAYLOAD_VERSION:
        raise PayloadError("BAD_VERSION", f"version {payload[0]}")
    if len(payload) != PAYLOAD_LENGTH:
        raise PayloadError("BAD_LENGTH", f"{len(payload)} bytes, expected {PAYLOAD_LENGTH}")
    raw = _STRUCT.unpack(payload)
    out = {"version": raw[0], "node_code": raw[1], "seq": raw[2],
           "obs_age_s": None if raw[3] == OBS_AGE_UNKNOWN else raw[3]}
    for (name, _, scale, sentinel), n in zip(FIELDS, raw[4:]):
        out[name] = math.nan if n == sentinel else n / scale
    return out
