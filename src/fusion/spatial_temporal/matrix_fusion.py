"""Combines spatial susceptibility and temporal triggering.

fuse() is the m15_1 rule (artifacts/decisions/m15_1_plan.md section 1), in this order:
  1. health of the 60 cm or tilt channel not VALID, or the bin MISSING (temporal UNKNOWN) -> NODE_DEGRADED;
  2. spatial class UNKNOWN -> SPATIAL_UNKNOWN;
  3. the 3 x 3 matrix (spatial Low/Medium/High x temporal Low/Medium/High);
  4. W3 on -> at least WARNING (physical_anomaly_overrides of config/warning_config.yaml).
A degraded node is never shown as NORMAL. The thresholds behind the classes are illustrative, not calibrated against
real events. Experimental prototype; no operational claim.
fuse_spatial_temporal() is the earlier placeholder, kept unchanged for the smoke test.
"""
UNKNOWN = "UNKNOWN"
NODE_DEGRADED = "NODE_DEGRADED"
SPATIAL_UNKNOWN = "SPATIAL_UNKNOWN"
SPATIAL_CLASSES = ("Low", "Medium", "High")
TEMPORAL_CLASSES = ("Low", "Medium", "High")
LEVEL_ORDER = ("NORMAL", "ADVISORY", "WATCH", "WARNING", "DANGER")  # ordered levels; the two above are not ordered
W3_FLOOR = "WARNING"

MATRIX = {
    ("Low", "Low"): "NORMAL",
    ("Low", "Medium"): "ADVISORY",
    ("Low", "High"): "WATCH",
    ("Medium", "Low"): "ADVISORY",
    ("Medium", "Medium"): "WATCH",
    ("Medium", "High"): "WARNING",
    ("High", "Low"): "WATCH",
    ("High", "Medium"): "WARNING",
    ("High", "High"): "DANGER",
}


def _decide(spatial, temporal, w3_active, health_ok):
    if not health_ok or temporal == UNKNOWN:
        return NODE_DEGRADED
    if spatial == UNKNOWN:
        return SPATIAL_UNKNOWN
    level = MATRIX[(spatial, temporal)]
    if w3_active and LEVEL_ORDER.index(level) < LEVEL_ORDER.index(W3_FLOOR):
        level = W3_FLOOR
    return level


# (spatial, temporal, w3_active, health_ok) -> level, for every combination of the inputs
DECISION_TABLE = {(s, t, w3, h): _decide(s, t, w3, h)
                  for s in SPATIAL_CLASSES + (UNKNOWN,) for t in TEMPORAL_CLASSES + (UNKNOWN,)
                  for w3 in (False, True) for h in (False, True)}


def fuse(spatial: str, temporal: str, w3_active: bool, health_ok: bool) -> str:
    """Fused level of one 10-min bin (DECISION_TABLE); ValueError for a class outside the table."""
    key = (spatial, temporal, bool(w3_active), bool(health_ok))
    if key not in DECISION_TABLE:
        raise ValueError(f"unknown spatial {spatial!r} or temporal {temporal!r} class")
    return DECISION_TABLE[key]


def fuse_spatial_temporal(spatial_class: str, temporal_risk_class: str) -> str:
    matrix = {
        ("Low", "Low"): "NORMAL",
        ("Low", "Medium"): "ADVISORY",
        ("Low", "High"): "WATCH",
        ("Medium", "Low"): "ADVISORY",
        ("Medium", "Medium"): "WATCH",
        ("Medium", "High"): "WARNING",
        ("High", "Low"): "WATCH",
        ("High", "Medium"): "WARNING",
        ("High", "High"): "DANGER",
        ("VeryHigh", "Low"): "WATCH",
        ("VeryHigh", "Medium"): "WARNING",
        ("VeryHigh", "High"): "DANGER",
    }
    return matrix.get((spatial_class, temporal_risk_class), "NORMAL")
