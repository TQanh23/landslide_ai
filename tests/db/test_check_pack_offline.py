"""check_pack without PostgreSQL (cleanup PR 1): a 4-row timeline, one node at two sites over two bins.
The consistent frame passes; the same frame with a different value_60 at one site raises ValueError."""
import pandas as pd
import pytest

from src.db import load as L


def tiny_pack():
    ts = pd.to_datetime(["2017-07-01T00:00:00Z", "2017-07-01T00:10:00Z"], utc=True).as_unit("ns")  # the pack stores ns
    rows = []
    for site in ("S_A", "S_B"):
        for t in ts:
            r = {"scenario": "TT_2017", "qc_thresholds": "PLACEHOLDER_UNCALIBRATED", "rule": "wsr",
                 "node_id": "N1", "timestamp": t, "site_id": site, "level": "NORMAL", "stage": "x",
                 "provenance": "SIMULATED_SENSOR", "spatial_class": "Low", "outside_training_domain": False,
                 "spatial_provenance": "HISTORICAL_REMOTE_SENSING"}
            r.update({c: 0.0 for c in L.VALUE_COLS})
            r.update({c: "VALID" for c in L.QC_COLS})
            r.update({c: 0.0 for c in L.STATE_COLS})
            r.update({c: "s" for c in L.SCEN_COLS})
            rows.append(r)
    sites = [{"properties": {"site_id": s, "node_ids": ["N1"], "spatial_class": "Low",
                             "outside_training_domain": False}} for s in ("S_A", "S_B")]
    return {"timeline": pd.DataFrame(rows), "sites": sites}


def test_consistent_pack_passes():
    rows = L.check_pack(tiny_pack(), full=False)
    assert rows and all(r["pass"] for r in rows)


def test_node_values_differing_between_sites_are_rejected():
    p = tiny_pack()
    tl = p["timeline"]
    tl.loc[(tl["site_id"] == "S_B") & (tl.index == tl.index[-1]), "value_60"] = 1.0
    with pytest.raises(ValueError, match="identical over"):
        L.check_pack(p, full=False)
