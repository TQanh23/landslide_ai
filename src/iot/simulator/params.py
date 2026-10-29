"""Node parameters of the m13_1 simulator: ranges, draws and the soil constraints (C-SOIL, C-ERA).

Ported from experiments/iot/m12/run_m12_7_forecast_warning.py (SIM_RANGES, group_of, sample_params) and
run_m12_13_era5_coolr.py (constrain), with the per-site m of m12_14. Bodies are copied, not imported, and the order of
every rng draw is unchanged: m13_1 G1 compares the output value for value with the m12_14 script.
Plan: artifacts/decisions/m13_1_plan.md. Only load_simulator_config reads a file.
"""
from functools import lru_cache

import numpy as np
import yaml

CONFIG_PATH = "config/simulator_v1.yaml"
PROV_SIM = "SIMULATED_SENSOR"
DEPTHS = ("20", "40", "60")
GROUPS = [("TRAIN", 0, 24), ("VAL", 24, 32), ("TEST_IN", 32, 40), ("TEST_OUT", 40, 48)]
SOIL_RATIO = (0.755, 0.810)  # theta_fc / theta_s, Saxton & Rawls (2006), OM in {1, 4} % (m12_13 plan section 2)
SOIL_SEED = 40000
BRANCHES = ("P", "C1", "C")  # P: m12_11 soil; C1: C-SOIL only; C: C-SOIL and C-ERA (m per site)

SIM_RANGES = {
    "rain_frac": (0.01, 0.15),
    "storm_len_bins": (24, 96),
    "rain_gamma_shape": (0.5, 1.5),
    "rain_mean_mm": (0.3, 1.5),
    "rain_scale_test_out": 1.5,
    "layer_mm": 100.0,
    "theta_r": (2, 10),
    "fc": (20, 65),
    "sat_minus_fc": (10, 30),
    "sat_max": 98.0,
    "theta0_below_fc": (0, 10),
    "k_drain": (0.005, 0.05),
    "k_drain_test_out_slow": (0.001, 0.004),
    "k_drain_test_out_fast": (0.06, 0.1),
    "k_deep": (0.0005, 0.005),
    "k_deep_test_out_slow": (0.0001, 0.0004),
    "k_deep_test_out_fast": (0.006, 0.012),
    "et_max_mm": (0.02, 0.08),
    "offset0": (-10, 10),
    "n_reinstall": (0, 3),
    "reinstall_jump": (-40, 40),
    "n_stuck100_20cm": (0, 3),
    "stuck100_len_bins": (36, 432),
    "loss_pi_bad": (0.02, 0.12),
    "loss_burst_bins": (2, 8),
    "n_outage": (0, 1),
    "outage_len_bins": (144, 432),
    "p_startup_zero": 0.5,
    "startup_zero_bins": (1, 3),
    "p_zero": 0.0005,
    "temp_mean": (24, 30), "temp_amp": (4, 8), "temp_ar_phi": 0.95, "temp_ar_sigma": 0.3,
    "rh_mean": (65, 80), "rh_amp": (8, 15), "rh_rain_boost": (5, 15), "rh_ar_phi": 0.95, "rh_ar_sigma": 1.0,
    "def_A_log10": (-4.0, -2.0),
    "def_n": (1.0, 2.0),
    "def_D0_mm": (5, 20),
    "def_Dfail_over_D0": (5, 10),
    "def_c_deg_per_mm": (0.01, 0.05),
    "def_delta": (1.5, 7),
    "tilt0_deg": (-2, 2),
}


@lru_cache(maxsize=4)
def load_simulator_config(path: str = CONFIG_PATH) -> dict:
    """config/simulator_v1.yaml: noise ranges (m12_7), per-site m and verdict, thresholds (m12_14), GPM files."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def group_of(i):
    return next(g for g, a, b in GROUPS if a <= i < b)


def sample_params(i, rng, nr):
    """m12_7 sample_params: every node parameter from rng (the node seed); nr = noise ranges of m12_7."""
    R = SIM_RANGES
    grp = group_of(i)

    def u(key):
        return float(rng.uniform(*R[key]))

    p = {"node_id": f"SIM{i:02d}", "index": i, "group": grp}
    p["rain_frac"] = u("rain_frac")
    p["storm_len_bins"] = u("storm_len_bins")
    p["rain_gamma_shape"] = u("rain_gamma_shape")
    p["rain_mean_mm"] = u("rain_mean_mm") * (R["rain_scale_test_out"] if grp == "TEST_OUT" else 1.0)
    out = "" if grp != "TEST_OUT" else ("_test_out_slow" if i < 44 else "_test_out_fast")
    for d in DEPTHS:
        tr = u("theta_r")
        fc = u("fc")
        ts = min(fc + u("sat_minus_fc"), R["sat_max"])
        p[f"theta_r_{d}"], p[f"fc_{d}"], p[f"theta_s_{d}"] = tr, fc, ts
        p[f"theta0_{d}"] = max(fc - u("theta0_below_fc"), tr + 1)
        p[f"k_{d}"] = u(("k_deep" if d == "60" else "k_drain") + out)  # 20->40, 40->60, 60->deep
    p["et_max_mm"] = u("et_max_mm")
    for d in DEPTHS:
        p[f"offset0_{d}"] = u("offset0")
        p[f"noise_phi_{d}"] = float(rng.uniform(*nr[f"phi_{d}"]))
        p[f"noise_sigma_{d}"] = float(rng.uniform(*nr[f"sigma_{d}"]))
        p[f"glitch_p_{d}"] = float(rng.uniform(*nr[f"glitch_p_{d}"]))
        p[f"glitch_excess_{d}"] = float(rng.uniform(*nr[f"glitch_excess_{d}"]))
    p["tilt_noise_phi"] = float(rng.uniform(*nr["phi_tilt"]))
    p["tilt_noise_sigma"] = float(rng.uniform(*nr["sigma_tilt"]))
    p["loss_pi_bad"] = u("loss_pi_bad")
    p["loss_burst_bins"] = u("loss_burst_bins")
    for key in ("temp_mean", "temp_amp", "rh_mean", "rh_amp", "rh_rain_boost"):
        p[key] = u(key)
    p["def_A"] = 10 ** u("def_A_log10")
    p["def_n"] = u("def_n")
    p["def_D0_mm"] = u("def_D0_mm")
    p["def_Dfail_mm"] = p["def_D0_mm"] * u("def_Dfail_over_D0")
    p["def_c_deg_per_mm"] = u("def_c_deg_per_mm")
    p["def_delta"] = u("def_delta")
    p["theta_crit"] = p["theta_s_60"] - p["def_delta"]
    p["tilt0_deg"] = u("tilt0_deg")
    return p


def constrain(p, seed, soil, m):
    """m12_13 constrain: with soil, theta_s,d = min(theta_fc,d / r_d, 98); with m = (m_drain, m_deep),
    k_d = u_kd x m_site,d; theta_crit recomputed. The six new draws come from rng(40000 + seed) in the order r20, r40,
    r60, u_k20, u_k40, u_k60 and are always drawn. Both off: p unchanged. theta0 > theta_s is an error, never clipped."""
    if not soil and m is None:
        return p
    R = SIM_RANGES
    rng = np.random.default_rng(SOIL_SEED + seed)
    r = [float(rng.uniform(*SOIL_RATIO)) for _ in DEPTHS]
    uk = [float(rng.uniform(*R["k_drain"])), float(rng.uniform(*R["k_drain"])), float(rng.uniform(*R["k_deep"]))]
    for j, d in enumerate(DEPTHS):
        if soil:
            p[f"theta_s_{d}"] = min(p[f"fc_{d}"] / r[j], R["sat_max"])
            p[f"soil_r_{d}"] = r[j]
        if m is not None:
            p[f"u_k_{d}"] = uk[j]
            p[f"k_{d}"] = uk[j] * (m[1] if d == "60" else m[0])
        if not p[f"theta0_{d}"] <= p[f"theta_s_{d}"]:
            raise ValueError(f"theta0_{d} > theta_s_{d} for seed {seed}")
    if m is not None:
        p["m_drain"], p["m_deep"] = float(m[0]), float(m[1])
    p["theta_crit"] = p["theta_s_60"] - p["def_delta"]
    return p


def branch_soil(branch, site, cfg=None):
    """(soil, m) of a branch (m12_13 branch_cfg); m of branch C from config/simulator_v1.yaml."""
    if branch not in BRANCHES:
        raise ValueError(f"branch {branch!r} not in {BRANCHES}")
    if branch == "P":
        return False, None
    if branch == "C1":
        return True, None
    cfg = cfg if cfg is not None else load_simulator_config()
    s = cfg["sites"][site]
    return True, (s["m_drain"], s["m_deep"])
