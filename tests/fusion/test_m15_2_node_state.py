"""m15_2: node_temporal_states with the WSR rule on a synthetic qc_health table (SIMULATED_SENSOR, synthetic rain).
Default call = m15_1 result; rule w1 does not read the rain; missing rain -> UNKNOWN -> NODE_DEGRADED; no bin with
health_ok false fuses to NORMAL; WSR on with health ok -> Medium (>= ADVISORY in every spatial class)."""
import numpy as np
import pandas as pd
import pytest

from src.fusion.spatial_temporal.matrix_fusion import LEVEL_ORDER, NODE_DEGRADED, fuse
from src.fusion.warning.node_state import node_temporal_states
from src.temporal.warning.detectors import RAIN_BINS, WS_SPAN

N = WS_SPAN + 900
IDX = pd.date_range("2017-06-01", periods=N, freq="10min", tz="UTC")
WSR = {"kappa": 1, "r_mm": 80}


def _qc():
    x60 = np.full(N, 40.0)
    x60[WS_SPAN:] = 32.0  # 8 below the 30-day max M = 40 (steps < 10: not compensated)
    x60[WS_SPAN + 300:] = 39.5  # within kappa = 1 of M
    rows = [pd.DataFrame({"node_id": "N1", "sensor": s, "timestamp": IDX, "value": v, "quality_flag": "VALID",
                          "health_state": "VALID"}) for s, v in (("soil_moisture_60cm", x60), ("rotation_x", np.zeros(N)))]
    q = pd.concat(rows, ignore_index=True)
    sel = (q["sensor"] == "soil_moisture_60cm") & q["timestamp"].isin(IDX[WS_SPAN + 400:WS_SPAN + 406])
    q.loc[sel, ["quality_flag", "health_state"]] = ["STUCK", "FAILED"]
    return q


def _rain():
    r = np.zeros(N)
    r[WS_SPAN + 100] = 100.0  # 72 h rain >= 80 on bins WS_SPAN + 100 .. + 531
    r[WS_SPAN + 700] = np.nan  # missing rain -> R72 NaN on bins WS_SPAN + 700 .. + 1131
    return r


def test_default_unchanged_and_w1_ignores_rain():
    q = _qc()
    old = node_temporal_states(q, "N1", IDX, 10.0, 0.4)
    assert "wsr_alarm" not in old
    for r in (_rain(), np.full(N, np.nan)):
        new = node_temporal_states(q, "N1", IDX, 10.0, 0.4, rain_mm=r, wsr=WSR, moisture_rule="w1")
        pd.testing.assert_frame_equal(new[old.columns], old)
        assert set(new.columns) - set(old.columns) == {"rain_72h", "wsr_score", "wsr_alarm", "rain_ok",
                                                       "rain_provenance"}


def test_wsr_rule_classes_and_missing_rain():
    st = node_temporal_states(_qc(), "N1", IDX, 10.0, 0.4, rain_mm=_rain(), wsr=WSR, moisture_rule="wsr")
    c = st["temporal_class"].to_numpy()
    b = WS_SPAN
    assert (c[b + 200:b + 300] == "Low").all() and (st["rain_72h"].iloc[b + 200:b + 300] >= 80).all()  # rain only
    assert (c[b + 300:b + 400] == "Medium").all() and st["wsr_alarm"].iloc[b + 300:b + 400].all()
    assert (c[b + 400:b + 406] == "UNKNOWN").all()  # 60 cm FAILED
    assert (c[b + 540:b + 700] == "Low").all()  # rain out of the window
    assert (c[b + 700:] == "UNKNOWN").all() and not st["rain_ok"].iloc[b + 700:].any()
    assert not st["health_ok"].iloc[b + 700:].any()
    assert (st["rain_provenance"] == "HISTORICAL_REMOTE_SENSING").all()


def test_wsr_rule_needs_rain():
    with pytest.raises(ValueError):
        node_temporal_states(_qc(), "N1", IDX, 10.0, 0.4, moisture_rule="wsr")
    with pytest.raises(ValueError):
        node_temporal_states(_qc(), "N1", IDX, 10.0, 0.4, rain_mm=_rain())
    with pytest.raises(ValueError):
        node_temporal_states(_qc(), "N1", IDX, 10.0, 0.4, rain_mm=_rain(), wsr=WSR, moisture_rule="any")


def test_never_normal_when_health_bad_and_wsr_at_least_advisory():
    st = node_temporal_states(_qc(), "N1", IDX, 10.0, 0.4, rain_mm=_rain(), wsr=WSR, moisture_rule="wsr")
    order = {lv: k for k, lv in enumerate(LEVEL_ORDER)}
    for sp in ("Low", "Medium", "High", "UNKNOWN"):
        lv = np.array([fuse(sp, t, w3, h) for t, w3, h in zip(st["temporal_class"], st["w3_alarm"], st["health_ok"])])
        bad = ~st["health_ok"].to_numpy()
        assert bad.sum() == 6 + (N - WS_SPAN - 700) + (RAIN_BINS - 1)  # FAILED, NaN rain, first 72 h
        assert (lv[bad] == NODE_DEGRADED).all()
        on = st["wsr_alarm"].to_numpy() & ~bad
        if sp != "UNKNOWN":
            assert on.any() and all(order[x] >= order["ADVISORY"] for x in lv[on])
