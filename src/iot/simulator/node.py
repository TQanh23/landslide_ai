"""One simulated node (m13_1): parameters -> rain -> hydrology -> sensor layer -> SimNode.

Same call order and rng streams as experiments/iot/m12/run_m12_10_vn_rain.py simulate_node_vn under the soil
context of run_m12_13 make_node13 (the node built by run_m12_14 make_node14):
rng(seed): sample_params, then constrain with rng(40000 + seed), then the three Markov draws (kept with Markov rain,
discarded with GPM rain), hydrology, then the sensor draws. GPM start hours: rng(20000 + seed).
Every node is SIMULATED_SENSOR. Failure (t_f) is simulated (theta_crit, D_fail), not a real event.
"""
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

import numpy as np
import pandas as pd
import yaml

from src.iot.simulator import rain as rain_mod
from src.iot.simulator import sensor
from src.iot.simulator.hydrology import hydrology, local_hour, sun_forcing
from src.iot.simulator.params import PROV_SIM, branch_soil, constrain, load_simulator_config, sample_params

N_DAYS = 60
SIM_START = "2025-01-01 00:00"  # bin 0 of the m12_7-m12_14 scripts (UTC); a replay sets its own start
FREQ = "10min"
SCENARIOS_PATH = "src/iot/simulator/scenarios.yaml"


@dataclass
class NodeConfig:
    """i: node index (0-47; sets the m12_7 group and so the parameter ranges); seed = seed_base + i.
    start_date None: Markov rain (m12_7); else GPM rain of `site` from start_date for n_days."""
    i: int
    seed_base: int
    branch: str = "C"
    site: Optional[str] = None
    start_date: Optional[str] = None
    year: Optional[int] = None
    n_days: int = N_DAYS
    split: str = "triangle"
    start_utc: Optional[str] = None  # timestamp of bin 0; default: start_date 00:00 UTC (GPM) or SIM_START (Markov)
    node_id: Optional[str] = None

    @property
    def seed(self):
        return self.seed_base + self.i


@dataclass
class SimNode:
    node_id: str
    seed: int
    i: int
    branch: str
    site: str
    params: dict
    index: pd.DatetimeIndex  # bins 0 .. n-1 (stops at failure)
    rain_input: np.ndarray   # mm per 10-min bin over the full window
    theta: np.ndarray        # (n, 3) true theta 20/40/60 cm (%)
    D: np.ndarray            # (n,) deformation (mm)
    X: np.ndarray            # (n, 3) measured soil moisture (%), NaN when lost
    labs: np.ndarray         # (n, 3) m12_2 labels
    raindrop: np.ndarray
    tilt: np.ndarray         # deg
    temp: np.ndarray
    rh: np.ndarray
    lost: np.ndarray         # (n,) packet lost
    failed: bool
    t_f: int                 # number of bins (= failure bin when failed), as nd["t_f"] of the scripts
    provenance: str = PROV_SIM
    rain_source: str = ""
    info: dict = field(default_factory=dict)

    @property
    def n(self):
        return len(self.theta)


def simulate_node(cfg: NodeConfig, sim: Optional[dict] = None, gpm: Optional[pd.DataFrame] = None) -> SimNode:
    sim = sim if sim is not None else load_simulator_config()
    nr = sim["noise_ranges"]
    seed = cfg.seed
    n = cfg.n_days * rain_mod.BINS_PER_DAY
    rng = np.random.default_rng(seed)
    soil, m = branch_soil(cfg.branch, cfg.site, sim)
    p = constrain(sample_params(cfg.i, rng, nr), seed, soil, m)
    p["seed"] = seed
    draws = rain_mod.markov_draws(p, rng, n)
    if cfg.start_date is None:
        rain_mm, info, rs, split = rain_mod.markov_rain(p, draws), {}, rain_mod.RS_MARKOV, "markov"
    else:
        rain_mm, info = rain_mod.gpm_rain(cfg.site, cfg.start_date, cfg.n_days, seed, cfg.split, gpm)
        rs, split = rain_mod.RS_GPM, cfg.split
    sun = sun_forcing(n)
    theta, Dv, t_f, wb = hydrology(p, rain_mm, sun)
    p.update(wb)
    dr = sensor.draw(p, rng, n, nr)
    out = sensor.apply(dr, p, theta, Dv, rain_mm, local_hour(n))
    start = cfg.start_utc or (f"{cfg.start_date} 00:00" if cfg.start_date else SIM_START)
    index = pd.date_range(pd.Timestamp(start, tz="UTC"), periods=n, freq=FREQ)
    mb = len(theta)
    p.update(failed=t_f is not None, t_f_bin=t_f if t_f is not None else -1, n_bins=mb,
             t_f_utc=str(index[t_f]) if t_f is not None else "", missing_frac=float(out["lost"].mean()),
             rain_bin_frac=float((rain_mm[:mb] > 0).mean()))
    gpm_on = cfg.start_date is not None
    name = cfg.node_id or f"SIM13{cfg.branch}_{seed}"
    p["node_id"] = name
    p.update(rain_source=rs, rain_split=split, site=cfg.site if gpm_on else "",
             year=(cfg.year if cfg.year is not None else pd.Timestamp(cfg.start_date).year) if gpm_on else -1,
             start_date=cfg.start_date if gpm_on else "",
             rain_total_mm=info.get("rain_total_mm", float(np.sum(rain_mm))), dropped_mm=info.get("dropped_mm", 0.0))
    return SimNode(node_id=name, seed=seed, i=cfg.i, branch=cfg.branch, site=cfg.site or "", params=p,
                   index=index[:mb], rain_input=rain_mm, theta=theta, D=Dv, X=out["X"], labs=out["labs"],
                   raindrop=out["raindrop"], tilt=out["tilt"], temp=out["temp"], rh=out["rh"], lost=out["lost"],
                   failed=t_f is not None, t_f=mb, rain_source=rs, info=info)


@lru_cache(maxsize=2)
def load_scenarios(path: str = SCENARIOS_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)["scenarios"]


def scenario_configs(name: str, path: str = SCENARIOS_PATH) -> list:
    """NodeConfig of every node of a named replay scenario (src/iot/simulator/scenarios.yaml)."""
    sc = load_scenarios(path)[name]
    if sc.get("status", "ACTIVE") != "ACTIVE":
        raise ValueError(f"scenario {name} is {sc['status']}: {sc.get('reason', '')}")
    verdict = load_simulator_config()["sites"][sc["site"]]["verdict"]
    if sc["branch"] == "C" and verdict != "CALIBRATED":
        raise ValueError(f"scenario {name}: site {sc['site']} is {verdict}; replays use CALIBRATED sites only (D1)")
    return [NodeConfig(i=i, seed_base=sc["seed_base"], branch=sc["branch"], site=sc["site"],
                       start_date=sc["start_date"], n_days=sc["n_days"], node_id=f"{sc['node_prefix']}{sc['seed_base'] + i}")
            for i in sc["node_idx"]]
