"""m13_5 (plan artifacts/decisions/m13_5_plan.md): reference code for an IMU node: features from raw int16 counts, the
10-byte feature block, and LoRa time-on-air (Semtech AN1200.13). Pure functions; no file I/O.

Every record is SIMULATED_SENSOR. The M4 equations and constants are by Hoang Khac Anh Nhat. There is no firmware; this
is a Python reference only. No operational claim.
"""
import math
import struct

import numpy as np

from src.iot.ingestion.payload_v2 import PayloadError

LSB_ACC, LSB_GYRO = 16384.0, 131.0  # counts per g, counts per deg/s (MPU6050, +-2 g, +-250 deg/s)
FS_HZ, WIN_N, N_WIN = 10, 100, 60  # 10 s windows, 60 windows per 10-min uplink
UPLINK_N = WIN_N * N_WIN

# ------------------------------------------------------------------ features from raw counts


def tilt_deg(a_x, a_z):
    return np.degrees(np.arctan2(a_x, a_z))


def window_features(acc_raw, gyro_raw):
    """acc_raw, gyro_raw: (n, 3) raw counts, n a multiple of WIN_N. Returns dict of one value per 10 s window."""
    n_win = len(acc_raw) // WIN_N
    if n_win * WIN_N != len(acc_raw) or len(gyro_raw) != len(acc_raw):
        raise ValueError("length must be a multiple of the window")
    a = np.asarray(acc_raw, dtype=float).reshape(n_win, WIN_N, 3) / LSB_ACC
    g = np.asarray(gyro_raw, dtype=float).reshape(n_win, WIN_N, 3) / LSB_GYRO
    m = a.mean(axis=1)
    tilt = tilt_deg(m[:, 0], m[:, 2])
    phi = np.radians(tilt)[:, None]
    dyn2 = (a[..., 0] - np.sin(phi)) ** 2 + a[..., 1] ** 2 + (a[..., 2] - np.cos(phi)) ** 2
    return {"tilt_deg": tilt, "dyn_rms_g": np.sqrt(dyn2.mean(axis=1)),
            "gyro_rms_degs": np.sqrt((g ** 2).sum(axis=2).mean(axis=1))}


def uplink_block(acc_raw, gyro_raw, prev_tilt_mean=None):
    """Feature block values of one 10-min uplink. prev_tilt_mean: unencoded mean of the previous uplink (None at first)."""
    f = window_features(acc_raw, gyro_raw)
    mean = float(f["tilt_deg"].mean())
    return {"tilt_mean_deg": mean, "tilt_delta_deg": 0.0 if prev_tilt_mean is None else mean - prev_tilt_mean,
            "dyn_rms_max_g": float(f["dyn_rms_g"].max()), "gyro_rms_max_degs": float(f["gyro_rms_degs"].max()),
            "n_windows": len(f["tilt_deg"])}


# ------------------------------------------------------------------ 10-byte feature block (experimental; not contract v2)
BLOCK_FIELDS = (("tilt_mean_deg", "h", 100, 0x7FFF), ("tilt_delta_deg", "h", 100, 0x7FFF),
                ("dyn_rms_max_g", "H", 10000, 0xFFFF), ("gyro_rms_max_degs", "H", 100, 0xFFFF),
                ("n_windows", "H", 1, 0xFFFF))
_BLOCK = struct.Struct(">" + "".join(f[1] for f in BLOCK_FIELDS))
_RANGE = {"H": (0, 0xFFFE), "h": (-0x8000, 0x7FFE)}  # the sentinel is reserved


def encode_feature_block(values):
    ints = []
    for name, code, scale, sentinel in BLOCK_FIELDS:
        v = values[name]
        if v is None or math.isnan(v):
            ints.append(sentinel)
            continue
        n, (lo, hi) = round(float(v) * scale), _RANGE[code]
        if not lo <= n <= hi:
            raise PayloadError("VALUE_OUT_OF_RANGE", f"{name}={v}")
        ints.append(n)
    return _BLOCK.pack(*ints)


def decode_feature_block(block):
    if len(block) != _BLOCK.size:
        raise PayloadError("BAD_LENGTH", f"{len(block)} bytes, expected {_BLOCK.size}")
    return {name: math.nan if n == sentinel else n / scale
            for (name, _, scale, sentinel), n in zip(BLOCK_FIELDS, _BLOCK.unpack(block))}


BLOCK_LEN = _BLOCK.size


# ------------------------------------------------------------------ time on air
def airtime_s(payload_bytes, sf, bw_hz=125_000, cr=1, preamble=8, explicit_header=True, crc=True):
    """Semtech AN1200.13 (SX127x). cr=1 is CR 4/5. LDRO is on when the symbol time is >= 16 ms (SF11, SF12 at 125 kHz)."""
    t_sym = 2 ** sf / bw_hz
    de = 1 if t_sym >= 0.016 else 0
    num = 8 * payload_bytes - 4 * sf + 28 + 16 * crc - 20 * (not explicit_header)
    n_payload = 8 + max(math.ceil(num / (4 * (sf - 2 * de))) * (cr + 4), 0)
    return (preamble + 4.25 + n_payload) * t_sym
