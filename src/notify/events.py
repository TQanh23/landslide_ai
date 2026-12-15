"""Alert events from a fused-level timeline (m16_10, artifacts/decisions/m16_10_plan.md section 1).

Pure functions: they read levels already computed by fuse() (or stored in the m16_1 pack) and decide which changes
become a notification. No detector, threshold or level is computed here.

Kinds, per (scenario, node, site), in time order:
  RAISE     an ordered level goes from below min_level (or a non-ordered state: NODE_DEGRADED, SPATIAL_UNKNOWN,
            missing) to min_level or above; suppressed (decision COOLDOWN) when a notification at the same or a
            higher level was sent less than cooldown_h before;
  ESCALATE  already at min_level or above and the level rises above the last notified level (WARNING -> DANGER);
            always notified, the cooldown does not apply;
  DEGRADED  (only with notify_degraded) the state enters NODE_DEGRADED; same cooldown, its own clock.
Experimental prototype on simulated data: these are test notifications to the operator, not warnings.
"""
import hashlib

import pandas as pd

LEVEL_ORDER = ("NORMAL", "ADVISORY", "WATCH", "WARNING", "DANGER")  # = matrix_fusion.LEVEL_ORDER
NODE_DEGRADED = "NODE_DEGRADED"
RANK = {lv: i for i, lv in enumerate(LEVEL_ORDER)}
COLUMNS = ["scenario", "node_id", "site_id", "timestamp", "level", "prev_level", "kind", "decision", "event_id"]


def rank(level) -> int:
    """Index in LEVEL_ORDER; -1 for a non-ordered state (NODE_DEGRADED, SPATIAL_UNKNOWN) or a missing level."""
    if level is None or (isinstance(level, float) and pd.isna(level)) or level is pd.NA:
        return -1
    return RANK.get(str(level), -1)


def event_id(scenario, node_id, site_id, timestamp, level, kind) -> str:
    """Stable id of one event (first 16 hex of SHA256), used to skip duplicates when a run is repeated."""
    ts = pd.Timestamp(timestamp)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    key = "|".join(str(x) for x in (scenario, node_id, site_id, ts.isoformat(), level, kind))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _clean(x):
    return None if x is None or x is pd.NA or (isinstance(x, float) and pd.isna(x)) else str(x)


def _group_events(scenario, node, site, ts, lv, min_r, cooldown, notify_degraded):
    out = []
    last_rank, last_t = None, None      # last notified RAISE/ESCALATE
    deg_t = None                         # last notified DEGRADED
    prev = None
    for t, level in zip(ts, lv):
        level = _clean(level)
        if level == prev:
            continue
        r, pr = rank(level), rank(prev)
        kind = decision = None
        if r >= min_r and pr < min_r:
            kind = "RAISE"
            in_cd = last_t is not None and t < last_t + cooldown and r <= last_rank
            decision = "COOLDOWN" if in_cd else "NOTIFY"
        elif r >= min_r and r > pr and (last_rank is None or r > last_rank or t >= last_t + cooldown):
            kind, decision = "ESCALATE", "NOTIFY"
        elif notify_degraded and level == NODE_DEGRADED:
            kind = "DEGRADED"
            decision = "COOLDOWN" if deg_t is not None and t < deg_t + cooldown else "NOTIFY"
        if kind is not None:
            if decision == "NOTIFY":
                if kind == "DEGRADED":
                    deg_t = t
                else:
                    last_rank, last_t = r, t
            out.append({"scenario": scenario, "node_id": node, "site_id": site, "timestamp": t, "level": level,
                        "prev_level": prev, "kind": kind, "decision": decision,
                        "event_id": event_id(scenario, node, site, t, level, kind)})
        prev = level
    return out


def alert_events(levels: pd.DataFrame, min_level: str = "WARNING", cooldown_h: float = 6.0,
                 notify_degraded: bool = False) -> pd.DataFrame:
    """Events (COLUMNS) of a level table with columns node_id, site_id, timestamp, level (scenario optional).

    One series per (scenario, node_id, site_id), sorted by timestamp. Rows with decision NOTIFY are the ones to send;
    COOLDOWN rows are kept so that the suppressed changes can be counted.
    """
    if min_level not in RANK:
        raise ValueError(f"min_level must be one of {LEVEL_ORDER}, got {min_level!r}")
    if cooldown_h < 0:
        raise ValueError("cooldown_h must be >= 0")
    need = {"node_id", "site_id", "timestamp", "level"}
    missing = need - set(levels.columns)
    if missing:
        raise ValueError(f"level table lacks columns {sorted(missing)}")
    df = levels.copy()
    if "scenario" not in df.columns:
        df["scenario"] = None
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    cooldown = pd.Timedelta(hours=cooldown_h)
    rows = []
    keys = ["scenario", "node_id", "site_id"]
    for key, g in df.groupby(keys, dropna=False, sort=True):
        g = g.sort_values("timestamp", kind="stable")
        scenario, node, site = (_clean(k) for k in key)
        rows += _group_events(scenario, node, site, list(g["timestamp"]), list(g["level"].astype(object)),
                              RANK[min_level], cooldown, notify_degraded)
    out = pd.DataFrame(rows, columns=COLUMNS)
    return out.sort_values(["timestamp", "scenario", "node_id", "site_id"], kind="stable").reset_index(drop=True)
