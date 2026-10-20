"""Decoded packets -> regular sampling grid and long format (m12_6).

Bin [t, t + sampling_period) is labelled t and holds the last packet observed in it (m12_2 R1). An empty bin
becomes a row of NaN values, so a lost packet reaches QC as MISSING (m12_1 O4: M11 QC cannot see absent rows).
The grid of a node runs from the bin of its first packet to the bin of its last packet. Pure functions.
"""
import pandas as pd

from src.iot.ingestion.payload_v2 import SENSORS

TAG_COLUMNS = ("provenance", "transmission")


def to_sampling_grid(packets: pd.DataFrame, sampling_period, sensors=SENSORS) -> pd.DataFrame:
    """Wide grid: node_id, timestamp (bin start, UTC), sensors, obs_timestamp (NaT if empty), seq,
    n_packets_in_bin, provenance, transmission."""
    sp = pd.Timedelta(sampling_period)
    if sp <= pd.Timedelta(0):
        raise ValueError("sampling_period must be positive")
    parts = []
    for node, g in packets.groupby("node_id", sort=True):
        g = g.sort_values("timestamp", kind="mergesort")
        b = g["timestamp"].dt.floor(sp)
        last = g.groupby(b, sort=True).tail(1)
        idx = pd.date_range(b.iloc[0], b.iloc[-1], freq=sp, unit=b.dt.unit, name="timestamp")
        lb = b.loc[last.index].to_numpy()
        w = last[list(sensors)].set_axis(lb).reindex(idx)
        w["obs_timestamp"] = last["timestamp"].set_axis(lb).reindex(idx)
        w["seq"] = last["seq"].set_axis(lb).reindex(idx).astype("Int64")
        w["n_packets_in_bin"] = g.groupby(b).size().reindex(idx).fillna(0).astype(int).to_numpy()
        for c in TAG_COLUMNS:
            tags = pd.unique(g[c])
            if len(tags) != 1:
                raise ValueError(f"node {node} mixes {c} tags {sorted(map(str, tags))}")
            w[c] = tags[0]
        w.insert(0, "node_id", node)
        parts.append(w.reset_index())
    cols = ["node_id", "timestamp", *sensors, "obs_timestamp", "seq", "n_packets_in_bin", *TAG_COLUMNS]
    if not parts:
        return pd.DataFrame(columns=cols)
    return pd.concat(parts, ignore_index=True)[cols]


def to_long(grid: pd.DataFrame, contract: dict, sensors=SENSORS) -> pd.DataFrame:
    """One row per (node_id, sensor, timestamp) with the contract unit; values are not imputed."""
    keep = ["node_id", "timestamp", "obs_timestamp", "n_packets_in_bin", *TAG_COLUMNS]
    parts = []
    for s in sensors:
        p = grid[keep].copy()
        p.insert(1, "sensor", s)
        p.insert(3, "value", grid[s].to_numpy(dtype=float))
        p.insert(4, "unit", contract["sensors"][s]["unit"])
        parts.append(p)
    out = pd.concat(parts, ignore_index=True)
    return out.sort_values(["node_id", "sensor", "timestamp"], kind="mergesort").reset_index(drop=True)
