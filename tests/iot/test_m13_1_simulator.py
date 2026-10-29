"""m13_1: the src simulator against the m12_14 script fixtures, water balance, contract v2 export, envelopes,
scenarios. All data is SIMULATED_SENSOR (GPM rain: HISTORICAL_REMOTE_SENSING input)."""
import math

import numpy as np
import pandas as pd
import pytest

from m13_golden import FIXTURE_DIR, config_from_row, load_fixtures, run_equivalence
from src.iot.ingestion.contract_v2 import load_contract, validate_long_v2
from src.iot.ingestion.lora_parser import parse_lora_packet
from src.iot.ingestion.payload_v2 import SENSORS, decode_payload_v2
from src.iot.simulator.export import SIMULATED_SENSORS, channels, sim_registry, to_envelopes, to_long_v2
from src.iot.simulator.hydrology import hydrology, sun_forcing
from src.iot.simulator.node import NodeConfig, load_scenarios, scenario_configs, simulate_node
from src.iot.simulator.node_simulator import generate_simulated_node_stream
from src.iot.simulator.params import branch_soil, constrain, load_simulator_config, sample_params

CONTRACT = load_contract()
SER, RAIN, PAR, MAN = load_fixtures()
DEV_SEED_BASE = 9600  # test-only nodes: m13_1 dev seeds


@pytest.fixture(scope="module")
def node():
    return simulate_node(NodeConfig(i=24, seed_base=DEV_SEED_BASE, branch="C", site="YenBai_001", start_date="2017-06-20"))


def test_fixture_manifest_hashes():
    import hashlib
    for f, h in MAN["sha256"].items():
        assert hashlib.sha256((FIXTURE_DIR / f).read_bytes()).hexdigest() == h, f


def test_seed_equivalence_one_node_per_site():
    """G1 subset: the first branch C fixture node of each site and the Markov node, every field."""
    rows = [int(PAR.index[(PAR["branch"] == "C") & (PAR["site"] == s)][0]) for s in
            ("YenBai_001", "LaiChau_001", "SonLa_001")] + [int(PAR.index[PAR["branch"] == "M"][0])]
    df = run_equivalence(rows=rows)
    bad = df[~df["equal"]]
    assert bad.empty, bad.to_string()
    assert df["exact"].all()


def test_config_from_row_markov():
    r = PAR[PAR["branch"] == "M"].iloc[0]
    cfg = config_from_row(r)
    assert cfg.branch == "P" and cfg.start_date is None


def test_constrain_off_and_draw_order():
    sim = load_simulator_config()
    p = sample_params(24, np.random.default_rng(1), sim["noise_ranges"])
    q = dict(p)
    assert constrain(q, 1, False, None) is q and q == p
    a = constrain(dict(p), 7, True, (1.0, 2.0))
    b = constrain(dict(p), 7, True, None)
    assert a["soil_r_20"] == b["soil_r_20"]  # the six soil draws are always made, in the same order
    assert math.isclose(a["k_60"], a["u_k_60"] * 2.0) and a["m_deep"] == 2.0
    assert branch_soil("P", None) == (False, None) and branch_soil("C1", None) == (True, None)
    s = sim["sites"]["YenBai_001"]
    assert branch_soil("C", "YenBai_001") == (True, (s["m_drain"], s["m_deep"]))


def test_water_balance_and_bounds():
    sim = load_simulator_config()
    for k in range(5):
        p = constrain(sample_params(24 + k, np.random.default_rng(DEV_SEED_BASE + k), sim["noise_ranges"]),
                      DEV_SEED_BASE + k, True, (1.0, 1.0))
        rain = np.zeros(8640)
        rain[1000:1300] = 3.0  # 900 mm storm: saturation, runoff and drainage
        theta, D, t_f, wb = hydrology(p, rain, sun_forcing(8640))
        n = len(theta)
        assert theta[:, 0].max() <= p["theta_s_20"] + 1e-9 and theta[:, 2].max() <= p["theta_s_60"] + 1e-9
        assert wb["runoff_mm"] > 0 and (t_f is None or t_f == n)
        assert np.all(np.diff(D) >= 0)


def test_to_long_v2_valid(node):
    long = to_long_v2(node, CONTRACT)
    validate_long_v2(long, CONTRACT)
    assert set(long["sensor"]) == set(SIMULATED_SENSORS)
    assert set(long["provenance"]) == {"SIMULATED_SENSOR"} and set(long["transmission"]) == {"SIMULATED_REPLAY"}
    for s, g in long.groupby("sensor"):
        assert len(g) == node.n and int(g["value"].isna().sum()) == int(node.lost.sum()), s
    assert long["timestamp"].min() == pd.Timestamp("2017-06-20", tz="UTC")


def test_envelopes_decode_to_node_values(node):
    envs = to_envelopes(node, node_code=7)
    keep = np.flatnonzero(~node.lost)
    assert len(envs) == len(keep)
    ch = channels(node)
    reg = sim_registry([node], first_code=7)
    for k in (0, 1, len(envs) // 2, len(envs) - 1):
        t = keep[k]
        d = decode_payload_v2(bytes.fromhex(envs[k]["payload_hex"]))
        assert d["seq"] == t % 0x10000 and d["obs_age_s"] == 0 and d["node_code"] == 7
        for s in SENSORS:
            if s in ch:
                assert d[s] == ch[s][t] or (math.isnan(d[s]) and math.isnan(ch[s][t])), (s, d[s], ch[s][t])
            else:
                assert math.isnan(d[s]), s
        rec = parse_lora_packet(envs[k], reg, "SIMULATED_SENSOR", "SIMULATED_REPLAY")
        assert rec["timestamp"] == node.index[t] and rec["node_id"] == node.node_id
    decoded = np.array([decode_payload_v2(bytes.fromhex(e["payload_hex"]))["rotation_x"] for e in envs])
    assert np.array_equal(decoded, node.tilt[keep])
    soil = np.array([decode_payload_v2(bytes.fromhex(e["payload_hex"]))["soil_moisture_60cm"] for e in envs])
    assert np.array_equal(soil, node.X[keep, 2])


def test_scenarios_yaml():
    sc = load_scenarios()
    assert set(sc) == {"MCC_2017-08-02", "TT_2017-10-10"}
    cfgs = scenario_configs("MCC_2017-08-02")
    assert [c.seed for c in cfgs] == [9974, 9975, 9976]
    assert all(c.branch == "C" and c.site == "YenBai_001" and c.start_date == "2017-06-15" and c.n_days == 60
               for c in cfgs)
    assert load_simulator_config()["sites"]["YenBai_001"]["verdict"] == "CALIBRATED"
    with pytest.raises(ValueError, match="SKIPPED"):
        scenario_configs("TT_2017-10-10")


def test_stub_returns_contract_v2():
    long = generate_simulated_node_stream("Node_Sim_01", "2026-09-24T00:00:00Z", periods=6)
    validate_long_v2(long, CONTRACT)
    assert long["timestamp"].nunique() == 6 and not {"pressure", "displacement"} & set(long["sensor"])
    with pytest.raises(ValueError):
        generate_simulated_node_stream("x", "2026-09-24T00:00:00Z", periods=6, freq="5min")
