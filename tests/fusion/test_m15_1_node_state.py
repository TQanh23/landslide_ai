"""m15_1: node temporal class from a synthetic qc_health table (SIMULATED_SENSOR): health is read, not recomputed;
a DEGRADED or missing bin is UNKNOWN and fuses to NODE_DEGRADED, never NORMAL; W3 -> High, W1 -> Medium."""
import numpy as np
import pandas as pd

from src.fusion.spatial_temporal.matrix_fusion import NODE_DEGRADED, fuse
from src.fusion.warning.node_state import MISSING_ROW, node_temporal_states

N = 700
IDX = pd.date_range("2017-06-15", periods=N, freq="10min", tz="UTC")


def _qc():
    x60 = np.full(N, 50.0)
    x60[400:] = 58.0  # +8 (< 10, not compensated) over the baseline -> W1 on with rho 5
    tilt = np.zeros(N)
    tilt[450:] = 1.0  # |tilt(t) - tilt(t - 24 h)| = 1 >= 0.4 on bins 450-593
    rows = []
    for s, v in (("soil_moisture_60cm", x60), ("rotation_x", tilt), ("soil_moisture_20cm", x60)):
        rows.append(pd.DataFrame({"node_id": "N1", "sensor": s, "timestamp": IDX, "value": v,
                                  "quality_flag": "VALID", "health_state": "VALID"}))
    q = pd.concat(rows, ignore_index=True)
    sel = (q["sensor"] == "soil_moisture_60cm") & q["timestamp"].isin(IDX[500:506])
    q.loc[sel, ["quality_flag", "health_state"]] = ["OUTLIER", "DEGRADED"]
    q = q[~((q["sensor"] == "rotation_x") & q["timestamp"].isin(IDX[520:526]))]  # no pipeline row
    q.loc[(q["sensor"] == "soil_moisture_20cm"), "health_state"] = "FAILED"  # other channel: ignored
    return q


def test_classes_and_health_gating():
    st = node_temporal_states(_qc(), "N1", IDX, w1_rho=5.0, w3_tau=0.4)
    assert len(st) == N
    c = st["temporal_class"].to_numpy()
    assert (c[300:400] == "Low").all()
    assert (c[400:450] == "Medium").all()
    assert (c[450:500] == "High").all()
    assert (c[500:506] == "UNKNOWN").all() and (st["health_60"].iloc[500:506] == "DEGRADED").all()
    assert (c[520:526] == "UNKNOWN").all() and (st["health_tilt"].iloc[520:526] == MISSING_ROW).all()
    assert np.isnan(st["value_tilt"].iloc[520:526]).all()
    assert (c[600:] == "Medium").all()  # W3 off after 24 h, W1 still on


def test_degraded_node_never_normal_at_any_site():
    st = node_temporal_states(_qc(), "N1", IDX, w1_rho=5.0, w3_tau=0.4)
    for s in ("Low", "Medium", "High", "UNKNOWN"):
        lv = [fuse(s, t, w3, h) for t, w3, h in zip(st["temporal_class"], st["w3_alarm"], st["health_ok"])]
        bad = ~st["health_ok"].to_numpy()
        assert bad.sum() == 12
        assert all(lv[i] == NODE_DEGRADED for i in np.flatnonzero(bad))
        assert "NORMAL" not in [lv[i] for i in np.flatnonzero(bad)]
