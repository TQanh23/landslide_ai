"""m13_5: features from raw counts, feature block codec, time on air (AN1200.13), payload v2 round trip."""
import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath("experiments/iot/m13"))

import m13_3_box_reimpl as BOX  # noqa: E402
import m13_5_edge as E  # noqa: E402
from src.iot.ingestion.payload_v2 import PayloadError  # noqa: E402

BLOCK = {"tilt_mean_deg": 4.1234, "tilt_delta_deg": -1.5, "dyn_rms_max_g": 0.0187, "gyro_rms_max_degs": 1.239,
         "n_windows": 60}


def test_airtime_by_hand():
    """G2, every step by hand. Ts = 2^SF / 125000 s, N = 8 + max(ceil((8 PL - 4 SF + 28 + 16) / (4 (SF - 2 DE))) * 5, 0),
    T = (8 + 4.25 + N) Ts.

    SF7, 32 byte:  Ts = 128/125000 = 1.024 ms, DE = 0.   256 - 28 + 28 + 16 = 272; 272 / 28 = 9.714 -> 10; 10 x 5 = 50;
                   N = 58; 12.25 + 58 = 70.25; 70.25 x 1.024 = 71.936 ms.
    SF10, 42 byte: Ts = 1024/125000 = 8.192 ms, DE = 0.  336 - 40 + 28 + 16 = 340; 340 / 40 = 8.5 -> 9; 9 x 5 = 45;
                   N = 53; 12.25 + 53 = 65.25; 65.25 x 8.192 = 534.528 ms.
    SF12, 32 byte: Ts = 4096/125000 = 32.768 ms >= 16 ms, DE = 1.  256 - 48 + 28 + 16 = 252; 252 / (4 x 10) = 6.3 -> 7;
                   7 x 5 = 35; N = 43; 12.25 + 43 = 55.25; 55.25 x 32.768 = 1810.432 ms.
    SF11 (Ts = 16.384 ms, DE = 1), 32 byte: 256 - 44 + 44 = 256; 256 / 36 = 7.11 -> 8; 40; N = 48; 60.25 x 16.384 = 987.136 ms.
    """
    assert E.airtime_s(32, 7) == pytest.approx(0.071936, abs=1e-12)
    assert E.airtime_s(42, 10) == pytest.approx(0.534528, abs=1e-12)
    assert E.airtime_s(32, 12) == pytest.approx(1.810432, abs=1e-12)
    assert E.airtime_s(32, 11) == pytest.approx(0.987136, abs=1e-12)


def test_airtime_monotonic_in_sf_and_bytes():
    for n in range(1, 223):
        t = [E.airtime_s(n, sf) for sf in range(7, 13)]
        assert all(a < b for a, b in zip(t, t[1:]))
    for sf in range(7, 13):
        t = [E.airtime_s(n, sf) for n in range(1, 223)]
        assert all(a <= b for a, b in zip(t, t[1:]))
        assert E.airtime_s(32, sf) < E.airtime_s(42, sf) < E.airtime_s(120, sf)


def test_block_round_trip_and_sentinels():
    b = E.encode_feature_block(BLOCK)
    assert len(b) == E.BLOCK_LEN == 10
    d = E.decode_feature_block(b)
    for name, _, scale, _ in E.BLOCK_FIELDS:
        assert abs(d[name] - BLOCK[name]) <= 0.5 / scale + 1e-9
    miss = E.encode_feature_block({k: math.nan for k in BLOCK})
    assert miss.hex() == "7fff7fff" + "ffff" * 3 and all(math.isnan(v) for v in E.decode_feature_block(miss).values())
    with pytest.raises(PayloadError):
        E.encode_feature_block({**BLOCK, "dyn_rms_max_g": 7.0})
    with pytest.raises(PayloadError):
        E.encode_feature_block({**BLOCK, "n_windows": -1})
    with pytest.raises(PayloadError):
        E.decode_feature_block(b[:-1])


def test_window_features_on_a_static_tilt():
    """A noise-free tilt of 10 deg: the estimate is exact up to count rounding; no dynamic part, constant gyro."""
    phi = math.radians(10)
    acc = np.rint(np.tile([math.sin(phi), 0.0, math.cos(phi)], (200, 1)) * E.LSB_ACC)
    gyro = np.tile([131.0, 0, 0], (200, 1))
    f = E.window_features(acc, gyro)
    assert len(f["tilt_deg"]) == 2 and abs(f["tilt_deg"] - 10).max() < 0.01
    assert f["dyn_rms_g"].max() < 1e-4 and f["gyro_rms_degs"] == pytest.approx([1.0, 1.0])
    with pytest.raises(ValueError):
        E.window_features(acc[:150], gyro[:150])


def test_dyn_rms_of_a_known_vibration():
    n = np.arange(E.WIN_N)
    acc = np.tile([0.0, 0.0, 1.0], (E.WIN_N, 1)) * E.LSB_ACC
    acc[:, 1] = 0.01 * np.sin(2 * np.pi * n / 20) * E.LSB_ACC  # 5 full periods, rms 0.01 / sqrt(2)
    f = E.window_features(acc, np.zeros_like(acc))
    assert f["dyn_rms_g"][0] == pytest.approx(0.01 / math.sqrt(2), rel=1e-9) and f["tilt_deg"][0] == 0


def test_uplink_block_delta_and_counts_only():
    acc = np.tile([0.0, 0.0, E.LSB_ACC], (E.UPLINK_N, 1))
    a = E.uplink_block(acc, np.zeros_like(acc))
    assert a["tilt_delta_deg"] == 0.0 and a["n_windows"] == 60
    assert E.uplink_block(acc, np.zeros_like(acc), prev_tilt_mean=1.5)["tilt_delta_deg"] == -1.5


def test_box_constants_match_the_node_scale():
    assert (E.LSB_ACC, E.LSB_GYRO, E.FS_HZ, E.WIN_N) == (BOX.LSB_ACC, BOX.LSB_GYRO, BOX.FS_HZ, BOX.WIN_N)
