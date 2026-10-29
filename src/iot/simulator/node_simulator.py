"""Simulated node stream under sensor contract v2 (m13_1; replaces the pre-M12 stub).

Kept for the old entry point: generate_simulated_node_stream now runs src.iot.simulator.node.simulate_node (Markov
rain, branch P soil) and returns the first `periods` bins as a contract v2 long table (SIMULATED_SENSOR,
SIMULATED_REPLAY). The removed v2 channels (pressure, displacement) are no longer produced.
"""
import pandas as pd

from src.iot.ingestion.contract_v2 import load_contract
from src.iot.simulator.export import to_long_v2
from src.iot.simulator.node import FREQ, NodeConfig, simulate_node


def generate_simulated_node_stream(node_id: str, start_time: str, periods: int, freq: str = FREQ,
                                   seed_base: int = 0, i: int = 24) -> pd.DataFrame:
    """Long v2 table of one simulated node: one row per (sensor, 10-min bin) for the first `periods` bins."""
    if pd.Timedelta(freq) != pd.Timedelta(FREQ):
        raise ValueError(f"the simulator samples every {FREQ}")
    start = pd.Timestamp(start_time)
    start = start.tz_localize("UTC") if start.tzinfo is None else start.tz_convert("UTC")
    nd = simulate_node(NodeConfig(i=i, seed_base=seed_base, branch="P", start_utc=str(start.tz_localize(None)),
                                  node_id=node_id))
    if periods > nd.n:
        raise ValueError(f"node fails after {nd.n} bins; asked for {periods}")
    long = to_long_v2(nd, load_contract())
    return long[long["timestamp"] < nd.index[0] + periods * pd.Timedelta(FREQ)].reset_index(drop=True)
