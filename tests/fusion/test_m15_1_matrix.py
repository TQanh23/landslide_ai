"""m15_1 G2: fuse() decision table over every combination of spatial class, temporal class, W3 and health, and the
warning_config.yaml it mirrors (plan section 1). Illustrative rule, no real event."""
import itertools
from pathlib import Path

import pytest
import yaml

from src.fusion.spatial_temporal.matrix_fusion import (DECISION_TABLE, LEVEL_ORDER, MATRIX, NODE_DEGRADED,
                                                       SPATIAL_UNKNOWN, UNKNOWN, fuse, fuse_spatial_temporal)

SPATIAL = ["Low", "Medium", "High", UNKNOWN]
TEMPORAL = ["Low", "Medium", "High", UNKNOWN]
CONFIG = Path(__file__).resolve().parents[2] / "config" / "warning_config.yaml"

# written out by hand from plan section 1 (independent of MATRIX / _decide)
EXPECTED_NO_W3 = {
    ("Low", "Low"): "NORMAL", ("Low", "Medium"): "ADVISORY", ("Low", "High"): "WATCH",
    ("Medium", "Low"): "ADVISORY", ("Medium", "Medium"): "WATCH", ("Medium", "High"): "WARNING",
    ("High", "Low"): "WATCH", ("High", "Medium"): "WARNING", ("High", "High"): "DANGER",
}
EXPECTED_W3 = {
    ("Low", "Low"): "WARNING", ("Low", "Medium"): "WARNING", ("Low", "High"): "WARNING",
    ("Medium", "Low"): "WARNING", ("Medium", "Medium"): "WARNING", ("Medium", "High"): "WARNING",
    ("High", "Low"): "WARNING", ("High", "Medium"): "WARNING", ("High", "High"): "DANGER",
}


def expected(s, t, w3, h):
    if not h or t == UNKNOWN:
        return NODE_DEGRADED
    if s == UNKNOWN:
        return SPATIAL_UNKNOWN
    return (EXPECTED_W3 if w3 else EXPECTED_NO_W3)[(s, t)]


ALL = list(itertools.product(SPATIAL, TEMPORAL, [False, True], [False, True]))


def test_table_covers_every_combination():
    assert len(ALL) == 64 and set(DECISION_TABLE) == set(ALL)


@pytest.mark.parametrize("s,t,w3,h", ALL)
def test_every_combination(s, t, w3, h):
    assert fuse(s, t, w3, h) == DECISION_TABLE[(s, t, w3, h)] == expected(s, t, w3, h)


def test_bad_health_never_normal():
    bad = [(k, v) for k, v in DECISION_TABLE.items() if not k[3]]
    assert len(bad) == 32
    assert all(v == NODE_DEGRADED for _, v in bad)
    assert not any(v == "NORMAL" for _, v in bad)


def test_unknown_temporal_is_node_degraded_even_with_good_health():
    assert all(fuse(s, UNKNOWN, w3, True) == NODE_DEGRADED for s in SPATIAL for w3 in (False, True))


def test_health_first_then_spatial_unknown():
    assert fuse(UNKNOWN, "High", True, False) == NODE_DEGRADED
    assert all(fuse(UNKNOWN, t, w3, True) == SPATIAL_UNKNOWN for t in TEMPORAL[:3] for w3 in (False, True))


def test_w3_floor_in_every_spatial_class():
    for s, t in itertools.product(SPATIAL[:3], TEMPORAL[:3]):
        assert LEVEL_ORDER.index(fuse(s, t, True, True)) >= LEVEL_ORDER.index("WARNING")


def test_monotone_in_spatial_class():
    for t, w3 in itertools.product(TEMPORAL[:3], (False, True)):
        r = [LEVEL_ORDER.index(fuse(s, t, w3, True)) for s in ("Low", "Medium", "High")]
        assert r == sorted(r)


def test_unknown_class_rejected():
    with pytest.raises(ValueError):
        fuse("VeryHigh", "Low", False, True)
    with pytest.raises(ValueError):
        fuse("High", "Severe", False, True)


def test_config_matches_matrix_and_has_no_operational_action():
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["warning_engine"]
    m = cfg["fusion_rules"]["matrix"]
    assert {tuple(k.split("_")): v for k, v in m.items()} == MATRIX == EXPECTED_NO_W3
    codes = [lv["code"] for lv in cfg["levels"]]
    assert codes == list(LEVEL_ORDER) + [NODE_DEGRADED, SPATIAL_UNKNOWN]
    assert "LSA v2" in cfg["fusion_rules"]["description"]
    text = CONFIG.read_text(encoding="utf-8").lower()
    for word in ("veryhigh", "siren", "evacuat", "rescue", "emergency", "lsa v1"):
        assert word not in text, word
    assert all(lv["action"].startswith("Hiển thị mức") for lv in cfg["levels"])
    assert cfg["physical_anomaly_overrides"]["override_warning_level"] == "WARNING"


def test_legacy_placeholder_kept():
    assert fuse_spatial_temporal("High", "Medium") == "WARNING"
    assert fuse_spatial_temporal("High", "High") == "DANGER"
