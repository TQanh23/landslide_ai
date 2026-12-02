"""m16_6: the chain behind the "Mô phỏng" page, as pure functions (artifacts/decisions/m16_6_plan.md, amendment A1).

The Mô phỏng page is the only dashboard page that calls src/ functions; every other page reads the m16_1 / m16_5 packs.
Reservoir mode (plan section 1): simulate_node (m13_1) -> optional fault injection on the measured series (own rng,
the simulator rng is not touched) -> to_envelopes -> run_pipeline (QC, health) -> node_temporal_states (W1, W3, WSR)
-> fuse. The same steps m16_1 ran for MCC_S1 through m15_2 case_a / pipeline / states_and_timeline and m15_1 fuse_frame;
they are written here with src functions only (G1: equal to the m16_1 pack, bin for bin).
HYDRUS mode (A1 section 1): reads the m14_7 HYDRUS outputs, computes FS with m14_2 fs_infinite_slope, FS < 1 starts
with m14_3 danger_starts, node series with m14_7 node_series_hourly, WSR with src detectors; R7 from the m14_8 hourly
table (CONFIRM) or m14_7 Models7. Those script functions are imported, never copied (see hydrus_modules()).
Provenance: nodes SIMULATED_SENSOR; Markov rain SIMULATED, GPM / IMERG rain HISTORICAL_REMOTE_SENSING; injected faults
simulated; theta, D, t_f, h, FS are model states (SIMULATED). A simulated failure is the model's, not a real landslide.
Experimental prototype for illustrating and testing the system; it does not evaluate warnings. No operational claim.
"""
import dataclasses
import functools
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src.fusion.spatial_temporal.matrix_fusion import fuse
from src.fusion.warning.node_state import node_temporal_states
from src.iot.ingestion.contract_v2 import load_contract
from src.iot.pipeline import run_pipeline
from src.iot.quality import thresholds as thresholds_mod
from src.iot.simulator import rain as rain_mod
from src.iot.simulator.export import TRANSMISSION, channels, sim_registry, to_envelopes
from src.iot.simulator.node import NodeConfig, simulate_node
from src.iot.simulator.params import PROV_SIM, load_simulator_config
from src.temporal.warning import detectors as det

REPO = Path(__file__).resolve().parents[2]
SITE = "YenBai_001"  # the only CALIBRATED branch-C site with a GPM file (m13_1 scenarios.yaml)
QC = {"PLACEHOLDER_UNCALIBRATED": None, "CALIBRATED_THIRD_PARTY_M12_30": thresholds_mod.CALIBRATED_THIRD_PARTY_M12_30}
RULES = ("wsr", "w1")
SPATIAL = ("High", "Medium", "Low")
ALLOWED_QUARANTINE = {"DUPLICATE", "TIMESTAMP_COLLISION"}  # m15_1 ALLOWED_QUARANTINE
FAULT_SEED = 66000  # plan section 1: extra packet loss rng(66000 + node seed)
LOSS_MAX = 0.30
DAYS = (7, 60)
STUCK_SENSORS = ("soil_moisture_20cm", "soil_moisture_40cm", "soil_moisture_60cm", "rotation_x")
FAULT_FIELDS = {"soil_moisture_20cm": ("X", 0), "soil_moisture_40cm": ("X", 1), "soil_moisture_60cm": ("X", 2),
                "rotation_x": ("tilt", None)}
PROV_MODEL, PROV_RS = "SIMULATED", "HISTORICAL_REMOTE_SENSING"
LSA = REPO / "artifacts" / "results" / "lsa2_8"
CLASSES_TIF, OUTSIDE_TIF = LSA / "lsa2_8_classes_yenbai.tif", LSA / "lsa2_8_outside_domain_yenbai.tif"
LSA_MANIFEST = LSA / "lsa2_8_artifact_manifest.csv"
SENSOR_COLS = ("soil_moisture_20cm", "soil_moisture_40cm", "soil_moisture_60cm", "rotation_x", "temperature",
               "humidity", "rain_raw")
DEFAULTS = {"rain": "gpm", "start_date": "2017-06-15", "i": 24, "seed_base": 9950, "n_days": 60,
            "qc": "PLACEHOLDER_UNCALIBRATED", "rule": "wsr", "spatial": "Medium", "lon": None, "lat": None,
            "loss_extra": 0.0, "stuck": None, "node_id": None}


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------------------- inputs
@functools.lru_cache(maxsize=1)
def wsr_params() -> dict:
    w = yaml.safe_load((REPO / "config" / "warning_config.yaml").read_text(encoding="utf-8"))["temporal_detectors"]["WSR"]
    return {"kappa": w["kappa"], "r_mm": w["r_mm"], "rain_provenance": w["rain_provenance"]}


def detector_thresholds() -> dict:
    """W1 rho and W3 tau of the site (config/simulator_v1.yaml thresholds.per_site, m12_14)."""
    return load_simulator_config()["thresholds"]["per_site"][SITE]


def gpm_range() -> tuple:
    g = rain_mod.load_gpm(SITE)
    return g.index.min(), g.index.max()


@functools.lru_cache(maxsize=1)
def spatial_layer():
    from src.fusion.spatial_temporal.spatial_lookup import SpatialLayer
    return SpatialLayer.from_tif(str(CLASSES_TIF), str(OUTSIDE_TIF), str(LSA_MANIFEST))  # ValueError on SHA256 mismatch


def check_params(p: dict) -> dict:
    """Defaults filled in and every bound of plan section 1 checked; ValueError outside them."""
    p = {**DEFAULTS, **(p or {})}
    if p["rain"] not in ("markov", "gpm"):
        raise ValueError(f"rain {p['rain']!r} not in ('markov', 'gpm')")
    if not (0 <= int(p["i"]) <= 47):
        raise ValueError(f"node index i {p['i']} outside 0-47")
    if not (DAYS[0] <= int(p["n_days"]) <= DAYS[1]):
        raise ValueError(f"n_days {p['n_days']} outside {DAYS}")
    if p["qc"] not in QC:
        raise ValueError(f"qc {p['qc']!r} not in {list(QC)}")
    if p["rule"] not in RULES:
        raise ValueError(f"rule {p['rule']!r} not in {RULES}")
    if not (0.0 <= float(p["loss_extra"]) <= LOSS_MAX):
        raise ValueError(f"loss_extra {p['loss_extra']} outside [0, {LOSS_MAX}]")
    if p["lon"] is None and p["spatial"] not in SPATIAL:
        raise ValueError(f"spatial {p['spatial']!r} not in {SPATIAL}")
    if p["rain"] == "gpm":
        lo, hi = gpm_range()
        s = pd.Timestamp(p["start_date"])
        if s < lo or s + pd.Timedelta(days=int(p["n_days"]) - 1) > hi:
            raise ValueError(f"GPM {SITE} window {s.date()} + {p['n_days']} d outside {lo.date()}..{hi.date()}")
    st = p["stuck"]
    if st:
        if st["sensor"] not in STUCK_SENSORS:
            raise ValueError(f"stuck sensor {st['sensor']!r} not in {STUCK_SENSORS}")
        if int(st["start_bin"]) < 0 or int(st["n_bins"]) < 1:
            raise ValueError("stuck segment needs start_bin >= 0 and n_bins >= 1")
    return p


# ----------------------------------------------------------------------------- reservoir mode (plan section 1)
def node_config(p: dict) -> NodeConfig:
    gpm = p["rain"] == "gpm"
    return NodeConfig(i=int(p["i"]), seed_base=int(p["seed_base"]), branch="C", site=SITE,
                      start_date=str(pd.Timestamp(p["start_date"]).date()) if gpm else None, n_days=int(p["n_days"]),
                      node_id=p["node_id"])


def inject_faults(node, loss_extra: float = 0.0, stuck: dict = None):
    """Faults on the measured series after the simulator (plan section 1). Extra packet loss: bins with
    rng(66000 + seed).random() < loss_extra become lost (every channel NaN). Stuck segment: the channel holds the value
    of the first received bin of the segment over its received bins. Off (0, None): the same node object, unchanged."""
    if not loss_extra and not stuck:
        return node, {"n_extra_lost": 0, "stuck_bins": 0}
    lost = node.lost.copy()
    arr = {f: getattr(node, f).copy() for f in ("X", "tilt", "raindrop", "temp", "rh")}
    info = {"n_extra_lost": 0, "stuck_bins": 0}
    if loss_extra:
        u = np.random.default_rng(FAULT_SEED + node.seed).random(len(lost))
        extra = (u < loss_extra) & ~lost
        lost |= extra
        info["n_extra_lost"] = int(extra.sum())
    if stuck:
        f, col = FAULT_FIELDS[stuck["sensor"]]
        a, b = int(stuck["start_bin"]), min(int(stuck["start_bin"]) + int(stuck["n_bins"]), len(lost))
        seg = np.flatnonzero(~lost[a:b]) + a
        if len(seg):
            v = arr[f][seg[0]] if col is None else arr[f][seg[0], col]
            if col is None:
                arr[f][seg] = v
            else:
                arr[f][seg, col] = v
        info["stuck_bins"] = int(len(seg))
    arr["X"][lost] = np.nan
    for f in ("tilt", "raindrop", "temp", "rh"):
        arr[f][lost] = np.nan
    return dataclasses.replace(node, lost=lost, **arr), info


def node_frame(states: pd.DataFrame, qc: pd.DataFrame, node_id: str, rain: np.ndarray, rain_prov: str) -> pd.DataFrame:
    """The node columns charts.node_figure draws (m16_1 extras: 20 / 40 cm channels, x~60, M(t), 10-min rain)."""
    out = states.copy()
    index = pd.DatetimeIndex(states["timestamp"])
    g = qc[(qc["node_id"] == node_id) & qc["sensor"].isin(["soil_moisture_20cm", "soil_moisture_40cm"])]
    for tag in ("20", "40"):
        w = g[g["sensor"] == f"soil_moisture_{tag}cm"].set_index("timestamp").reindex(index)
        out[f"value_{tag}"] = w["value"].to_numpy(dtype=float)
        out[f"quality_flag_{tag}"] = w["quality_flag"].astype(object).where(w["quality_flag"].notna(), "MISSING").to_numpy()
        out[f"health_{tag}"] = w["health_state"].astype(object).where(w["health_state"].notna(), "MISSING").to_numpy()
    out["ws_xt60"], out["ws_M"], out["ws_score"] = det.ws_score(states["value_60"].to_numpy())
    out["rain_10min"] = np.asarray(rain, dtype=float)
    out["provenance"], out["transmission"], out["rain_provenance"] = PROV_SIM, TRANSMISSION, rain_prov
    return out


def levels(states: pd.DataFrame, spatial: str) -> np.ndarray:
    """Fused level per bin for one spatial class (m15_1 fuse_frame)."""
    return np.array([fuse(spatial, t, w3, h) for t, w3, h in zip(
        states["temporal_class"], states["w3_alarm"].astype(bool), states["health_ok"].astype(bool))], dtype=object)


def spatial_class(p: dict) -> dict:
    if p["lon"] is None:
        return {"class": p["spatial"], "source": "chosen on the page", "outside_training_domain": None}
    r = spatial_layer().lookup(float(p["lon"]), float(p["lat"]))
    return {"class": str(r["class"][0]), "source": f"lsa2_8 SpatialLayer at ({p['lon']}, {p['lat']})",
            "outside_training_domain": bool(r["outside_training_domain"][0])}


def first_on(a) -> int:
    k = np.flatnonzero(np.asarray(a, bool))
    return int(k[0]) if len(k) else -1


def run_simulation(params: dict) -> dict:
    """Reservoir-mode run of one node. Returns {params, node, sensor, truth, states, qc, summary, config}:
    sensor: measured series (SIMULATED_SENSOR, noise and loss) per received or lost bin; truth: hidden states (theta,
    D, t_f, rain input) on the same keys; states: per bin values, flags, health, detectors, temporal class and level."""
    p = check_params(params)
    sim = load_simulator_config()
    gpm = p["rain"] == "gpm"
    node0 = simulate_node(node_config(p), sim, rain_mod.load_gpm(SITE) if gpm else None)
    node, finfo = inject_faults(node0, float(p["loss_extra"]), p["stuck"])
    n_bins = int(p["n_days"]) * rain_mod.BINS_PER_DAY
    index = pd.date_range(node.index[0], periods=n_bins, freq="10min")
    rain = node.rain_input[:n_bins]
    rain_prov = PROV_RS if gpm else PROV_MODEL
    pr = run_pipeline(to_envelopes(node, 1), load_contract(), sim_registry([node]), PROV_SIM, TRANSMISSION,
                      thresholds=QC[p["qc"]])
    q = pr["quarantine"]
    reasons = sorted(set(q["reason"])) if len(q) and "reason" in q else []
    if set(reasons) - ALLOWED_QUARANTINE:
        raise ValueError(f"unexpected quarantine reasons {reasons}")
    th = detector_thresholds()
    wsr = {**wsr_params(), "rain_provenance": rain_prov}
    st = node_temporal_states(pr["qc_health"], node.node_id, index, th["W1_rho"], th["W3_tau"], rain_mm=rain, wsr=wsr,
                              moisture_rule=p["rule"])
    sp = spatial_class(p)
    nf = node_frame(st, pr["qc_health"], node.node_id, rain, rain_prov)
    nf["level"] = levels(st, sp["class"]) if sp["class"] in SPATIAL else levels(st, "UNKNOWN")
    nf["spatial_class"] = sp["class"]

    ch = channels(node)
    sensor = pd.DataFrame({"seed": node.seed, "node_id": node.node_id, "timestamp_utc": node.index,
                           **{s: np.asarray(ch[s], float) for s in SENSOR_COLS},
                           "packet_received": ~node.lost, "provenance": PROV_SIM, "transmission": TRANSMISSION})
    th_true = np.full((n_bins, 3), np.nan)
    th_true[:node.n] = node.theta
    D = np.full(n_bins, np.nan)
    D[:node.n] = node.D
    k_f = int(node.params["t_f_bin"]) if node.failed else -1  # failure bin of the simulator (theta_crit, D_fail)
    t_f = pd.Timestamp(node.params["t_f_utc"]) if node.failed else None
    truth = pd.DataFrame({"seed": node.seed, "node_id": node.node_id, "timestamp_utc": index,
                          "theta_20": th_true[:, 0], "theta_40": th_true[:, 1], "theta_60": th_true[:, 2],
                          "D_mm": D, "is_t_f": np.arange(n_bins) == k_f,
                          "t_f_utc": str(t_f) if t_f is not None else "", "rain_mm": rain,
                          "rain_provenance": rain_prov, "provenance": PROV_MODEL})
    k_w = first_on(st["wsr_alarm"])
    summary = {"node_id": node.node_id, "seed": node.seed, "n_bins": n_bins, "n_bins_node": node.n,
               "failed": bool(node.failed), "t_f_utc": str(t_f) if t_f is not None else None,
               "loss_share": float(1 - (~node.lost).sum() / n_bins), "loss_share_simulator": float(node0.lost.mean()),
               **finfo, "n_quarantine": int(len(q)), "spatial": sp,
               "wsr_first_utc": str(index[k_w]) if k_w >= 0 else None,
               "lead_wsr_to_t_f_h": float((k_f - k_w) / 6) if (node.failed and 0 <= k_w <= k_f) else None,
               "health_ok_share": float(st["health_ok"].mean()),
               "level_counts": pd.Series(nf["level"]).value_counts().to_dict()}
    config = {"mode": "reservoir (m13_1 simulator)", "params": p, "node_seed": node.seed,
              "fault_rng_seed": FAULT_SEED + node.seed if p["loss_extra"] else None, "site": SITE,
              "detectors": {"W1_rho": th["W1_rho"], "W3_tau": th["W3_tau"], **wsr},
              "qc_thresholds": p["qc"], "rain_source": node.rain_source, "rain_provenance": rain_prov,
              "provenance": {"sensor": PROV_SIM, "truth": PROV_MODEL, "rain": rain_prov, "faults": "SIMULATED"},
              "inputs_sha256": inputs_sha256(gpm), "sources": param_table("reservoir", node=node)}
    return {"params": p, "node": node, "sensor": sensor, "truth": truth, "states": nf, "qc": pr["qc_health"],
            "summary": summary, "config": config}


def inputs_sha256(gpm: bool) -> dict:
    files = [REPO / "config" / "simulator_v1.yaml", REPO / "config" / "warning_config.yaml",
             REPO / "config" / "sensor_contract_v2.yaml"]
    if gpm:
        files += [REPO / f["path"] for f in load_simulator_config()["gpm"]["files"][SITE]]
    return {str(f.relative_to(REPO)).replace("\\", "/"): sha256(f) for f in files}


# ----------------------------------------------------------------------------- parameters and sources (A1 section 2)
REFS = {
    "Tran2021": "Tran T. V., Hoang V. H., Pham H. D., Sato G., Vu H. H. (2021), J. Disaster Research 16(4): 512-520, "
                "doi 10.20965/jdr.2021.p0512",
    "Baum2008": "Baum R. L., Savage W. Z., Godt J. W. (2008), TRIGRS, USGS Open-File Report 2008-1159",
    "Gian2017": "Gian Q. A. và cộng sự (2017), Geomatics, Natural Hazards and Risk (cảnh báo tại Nam Đàn)",
    "Abraham2020": "Abraham M. T. và cộng sự (2020), Sensors 20(9): 2611 (quan trắc IoT tại Darjeeling)",
    "Flume2024": "Thí nghiệm máng trượt quy mô lớn trên cát granite phong hóa, Geoenvironmental Disasters (2024), "
                 "doi 10.1186/s40677-024-00280-x",
}
REF_USE = {
    "Tran2021": "c′ = 11,1 kPa, φ′ = 15° của bộ tham chiếu Sa Pa (chế độ HYDRUS); không dùng số nào khác.",
    "Baum2008": "dạng FS mái dốc vô hạn theo áp lực nước lỗ rỗng (TRIGRS), tham chiếu phương pháp.",
    "Gian2017": "tham chiếu bố trí cảm biến; không dùng số nào.",
    "Abraham2020": "tham chiếu bố trí cảm biến IoT; không dùng số nào.",
    "Flume2024": "tham chiếu thí nghiệm máng trượt; không dùng số nào.",
}
ASSUMED = "giả định"


def param_table(mode: str, node=None, hyd: dict = None) -> list:
    """Rows {parameter, value, source} of the "Thông số và nguồn" table (A1 section 2); a value without a checked
    source says "giả định"."""
    sim = load_simulator_config()
    rows = []
    if mode == "reservoir":
        nr = sim["noise_ranges"]
        src_noise = f"config/simulator_v1.yaml noise_ranges ← {sim['sources']['noise_ranges']['path']} (Pukrongta, m12_7)"
        rows += [{"parameter": f"dải nhiễu {k}", "value": str(v), "source": src_noise} for k, v in nr.items()]
        s = sim["sites"][SITE]
        src_site = f"config/simulator_v1.yaml sites.{SITE} ← {sim['sources']['calibration']['path']} (m12_14)"
        rows += [{"parameter": f"m_drain ({SITE})", "value": f"{s['m_drain']}", "source": src_site},
                 {"parameter": f"m_deep ({SITE})", "value": f"{s['m_deep']}", "source": src_site}]
        th = detector_thresholds()
        src_th = f"config/simulator_v1.yaml thresholds.per_site.{SITE} ← {sim['sources']['thresholds']['path']}"
        rows += [{"parameter": "W1 ρ", "value": f"{th['W1_rho']}", "source": src_th},
                 {"parameter": "W3 τ (°)", "value": f"{th['W3_tau']}", "source": src_th}]
        w = wsr_params()
        rows += [{"parameter": "WSR κ, r (mm)", "value": f"{w['kappa']}, {w['r_mm']}",
                  "source": "config/warning_config.yaml temporal_detectors.WSR ← m14_4_selected.json"}]
        if node is not None:
            src_p = (f"rút từ dải SIM_RANGES (src/iot/simulator/params.py, m12_7), seed {node.seed}; dải là {ASSUMED} "
                     "của simulator bể chứa, không đo tại hiện trường")
            for k in ("theta_s_60", "fc_60", "k_60", "theta_crit", "def_A", "def_n", "def_D0_mm", "def_Dfail_mm",
                      "def_c_deg_per_mm", "tilt0_deg"):
                rows.append({"parameter": f"bể chứa {k}", "value": f"{node.params[k]:.4g}", "source": src_p})
    else:
        h = hyd
        vg = h["vg"]
        src_vg = f"results/m14_1/m14_1_vg_params.csv (file cấu hình HYDRUS của m14_2), đất {h['soil']}"
        rows += [{"parameter": f"van Genuchten {k}", "value": f"{vg[k]:.4g}", "source": src_vg}
                 for k in ("thr", "ths", "Alfa", "n", "Ks_scaled_cm_day") if k in vg]
        rows += [{"parameter": "c′ (kPa)", "value": f"{h['c_kpa']}", "source": h["c_source"]},
                 {"parameter": "φ′ (°)", "value": f"{h['phi_deg']}", "source": h["c_source"]},
                 {"parameter": "β (°)", "value": f"{h['beta_deg']:.2f}",
                  "source": f"phân vị p{h['beta_q']} độ dốc SRTM tại vị trí {h['site']} (m14_2_sites.csv, m14_2)"},
                 {"parameter": "chiều sâu mặt trượt z (cm)", "value": f"{h['z_cm']}",
                  "source": f"cột {h['column']} (m14_2 COLUMNS / SLIP_CM); {ASSUMED} của lưới m14_2"},
                 {"parameter": "γ_d (kN/m³)", "value": f"{h['gamma_d']:.4g}",
                  "source": "m14_1 soil file (M1.SOIL); γ_t = γ_d + θs·γ_w (m14_2)"},
                 {"parameter": "dải nhiễu nút", "value": "noise_ranges",
                  "source": f"config/simulator_v1.yaml ← {sim['sources']['noise_ranges']['path']} (Pukrongta)"},
                 {"parameter": "WSR κ, r (mm)", "value": f"{wsr_params()['kappa']}, {wsr_params()['r_mm']}",
                  "source": "config/warning_config.yaml temporal_detectors.WSR ← m14_4_selected.json"}]
    return rows


# ----------------------------------------------------------------------------- HYDRUS mode (A1 section 1)
M14 = REPO / "experiments" / "temporal" / "m14"
M14_7, M14_8 = REPO / "results" / "m14_7", REPO / "results" / "m14_8"
SAPA = {"c_kpa": 11.1, "phi_deg": 15.0}  # Tran et al. 2021 Table 2 (A1 section 0)
MAIN_CELL = {"c_kpa": 5.0, "phi_deg": 30.0, "beta_q": 50}  # m14_2 MAIN (A1 section 1)
R7_TAU = {"sớm": 0.02758531617629184, "cao": 0.0376939097538836}  # m14_8_selected.json early / high R7
WSR_NAME = "WSR_k1_r80"


def hydrus_available() -> bool:
    return (M14_7 / "m14_7_run_status.csv").exists() and (M14_8 / "m14_8_selected.json").exists()


@functools.lru_cache(maxsize=1)
def hydrus_modules():
    """The m14_7 script module (and through it m14_5 / m14_3 / m14_2), loaded once. Loading the script is the import the
    plan asks for; its functions are called, never copied. The script reads CWD-relative paths, so the repo root must
    be the working directory (as for `streamlit run src/dashboard/app.py`)."""
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    spec = importlib.util.spec_from_file_location("m16_6_run_m14_7", M14 / "run_m14_7_hourly_rain.py")
    m7 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m7)  # m7.OUT stays results/m14_7: read only
    return m7


@functools.lru_cache(maxsize=1)
def hydrus_context():
    return hydrus_modules().context7()


@functools.lru_cache(maxsize=1)
def hydrus_runs() -> pd.DataFrame:
    rs = pd.read_csv(M14_7 / "m14_7_run_status.csv")
    rs = rs[rs["usable"]].copy()
    rs["year"] = rs["year"].astype(int)
    return rs[["name", "split", "site", "year", "soil", "column", "r"]].reset_index(drop=True)


@functools.lru_cache(maxsize=1)
def r7_selected() -> dict:
    sel = json.loads((M14_8 / "m14_8_selected.json").read_text(encoding="utf-8"))
    return {"sớm": float(sel["early"]["R7"]["tau"]), "cao": float(sel["high"]["R7"]["tau"])}


def hydrus_cells(m7, t, o, ctx, c_kpa, phi_deg, beta_q) -> list:
    """FS (m14_2 fs_infinite_slope) and danger starts (m14_3 danger_starts) of one (c', phi', beta) at every slip depth
    of the run's column; the same call as m14_3 truth_cells, with c' and phi' as given."""
    M2, M3 = m7.M2, m7.M3
    vg = ctx["vgd"][t["soil"]]
    _, _, mask = M2.season_axis(t["year"], len(o))
    beta = float(ctx["site_df"].loc[t["site"], f"beta_p{beta_q}_deg"])
    out = []
    for z in M2.SLIP_CM[t["column"]]:
        fs = M2.fs_infinite_slope(o[f"h_{z}"].to_numpy(), o[f"theta_{z}"].to_numpy(), vg["thr"], vg["ths"], z, beta,
                                  c_kpa, phi_deg, ctx["gamma_d"])
        k, _ = M3.danger_starts(fs, np.asarray(mask))
        out.append({"z_cm": z, "fs": fs, "k": k, "beta_deg": beta})
    return out


def run_hydrus(params: dict) -> dict:
    """HYDRUS mode of one m14_7 run: params {run, node_k (0-4 or -1 = noiseless), set ('grid' or 'sapa'), c_kpa,
    phi_deg (grid), beta_q, z_cm (None = deepest)}. Returns {params, hourly, sensor, truth, episodes, r7, summary,
    config}. The Sa Pa set gets FS and FS < 1 only: no WSR or R7 (A1 section 1)."""
    m7 = hydrus_modules()
    M2, M3, M5 = m7.M2, m7.M3, m7.M5
    ctx = hydrus_context()
    p = {"run": None, "node_k": 0, "set": "grid", "c_kpa": MAIN_CELL["c_kpa"], "phi_deg": MAIN_CELL["phi_deg"],
         "beta_q": MAIN_CELL["beta_q"], "z_cm": None, **params}
    runs = hydrus_runs()
    if p["run"] not in set(runs["name"]):
        raise ValueError(f"run {p['run']!r} is not a usable m14_7 run")
    t = runs[runs["name"] == p["run"]].iloc[0].to_dict()
    if p["set"] == "sapa":
        p["c_kpa"], p["phi_deg"] = SAPA["c_kpa"], SAPA["phi_deg"]
        c_src = "Tran et al. 2021 (Bảng 2, SLOPE/W); đất HYDRUS vẫn là đất của lần chạy, không phải đất Sa Pa"
    else:
        if p["c_kpa"] not in M2.C_KPA or p["phi_deg"] not in M2.PHI_DEG:
            raise ValueError(f"(c', phi') = ({p['c_kpa']}, {p['phi_deg']}) not on the m14_2 grid")
        c_src = f"dải {ASSUMED} (m14_2 plan mục 4): c′ ∈ {M2.C_KPA}, φ′ ∈ {M2.PHI_DEG}"
    if p["beta_q"] not in M2.BETA_Q:
        raise ValueError(f"beta_q {p['beta_q']} not in {M2.BETA_Q}")
    if p["node_k"] not in range(-1, m7.K_NODES):
        raise ValueError(f"node_k {p['node_k']} outside -1..{m7.K_NODES - 1}")
    o = m7.obs_of(t["split"], [t["name"]])[t["name"]]
    n = len(o)
    ts, local, mask = M2.season_axis(t["year"], n)
    cells = hydrus_cells(m7, t, o, ctx, p["c_kpa"], p["phi_deg"], p["beta_q"])
    zs = [c["z_cm"] for c in cells]
    p["z_cm"] = zs[-1] if p["z_cm"] is None else p["z_cm"]
    if p["z_cm"] not in zs:
        raise ValueError(f"z_cm {p['z_cm']} not a slip depth of column {t['column']} {zs}")
    cell = next(c for c in cells if c["z_cm"] == p["z_cm"])
    rain_h, r72 = M5.run_rain(t, n, ctx)  # m14_7 hourly rain (IMERG shape, daily totals of m14_5)
    hourly = pd.DataFrame({"hour": np.arange(n), "timestamp_utc": pd.DatetimeIndex(ts).tz_localize("UTC"),
                           "rain_mm": rain_h, "rain_72h": r72, "fs": cell["fs"], "in_analysis_season": np.asarray(mask)})
    for d in M2.OBS_CM:
        if f"theta_{d}" in o and o[f"theta_{d}"].notna().any():
            hourly[f"theta_{d}"] = o[f"theta_{d}"].to_numpy()
            hourly[f"psi_kpa_{d}"] = o[f"h_{d}"].to_numpy() / 100.0 * M2.GAMMA_W  # h cm of water -> kPa
    hourly["fs_lt_1_start"] = np.isin(np.arange(n), cell["k"])
    grid = p["set"] == "grid"
    # node series: m14_7 node_series_hourly (same seeds); noiseless = 100 theta, as in m14_7
    ser = next(s for s in m7.node_series_hourly(t, o, ctx, m7.K_NODES, noiseless=True) if s["k"] == p["node_k"])
    X = ser["X"][:n * m7.BPH]
    b = m7.BPH * np.arange(n) + m7.BPH - 1  # hour-end bins (m14_8 a_<det>[b])
    w = wsr_params()
    rain_bins = np.repeat(rain_h / m7.BPH, m7.BPH)
    wsr_score, wsr_alarm = det.wsr(X[:, 2], rain_bins, w["kappa"], w["r_mm"])
    hourly["x60_node"] = X[b, 2]
    if grid:
        hourly["wsr_alarm"] = wsr_alarm[b]
        r7 = r7_hourly(m7, t, o, ctx, p["node_k"])
        hourly["p_R7"] = r7["p"]
        for name, tau in r7_selected().items():
            hourly[f"r7_alarm_{name}"] = hourly["p_R7"].to_numpy() >= tau
    mode = "noiseless" if p["node_k"] < 0 else "measured"
    # bin 0 = season start 00:00 UTC; the hour-end bin of hour k is labelled ts[k] - 10 min (m15_2 hydrus_node)
    bins = pd.date_range(hourly["timestamp_utc"].iloc[0] - pd.Timedelta(hours=1), periods=len(X), freq="10min")
    sensor = pd.DataFrame({"run": t["name"], "node_k": p["node_k"], "timestamp_utc": bins,
                           "soil_moisture_20cm": X[:, 0], "soil_moisture_40cm": X[:, 1], "soil_moisture_60cm": X[:, 2],
                           "provenance": PROV_SIM, "mode": mode})
    truth_cols = ["hour", "timestamp_utc", "fs", "fs_lt_1_start", "in_analysis_season"] + \
        [c for c in hourly if c.startswith(("theta_", "psi_kpa_"))]
    truth = hourly[truth_cols].assign(run=t["name"], c_kpa=p["c_kpa"], phi_deg=p["phi_deg"], beta_q=p["beta_q"],
                                      z_cm=p["z_cm"], provenance=PROV_MODEL)
    episodes = [str(hourly["timestamp_utc"].iloc[k]) for k in cell["k"]]
    summary = {"run": t["name"], "split": t["split"], "n_hours": n, "fs_min": float(np.nanmin(cell["fs"])),
               "fs_lt_1_starts_utc": episodes, "fs_lt_1_start_hours": [int(k) for k in cell["k"]]}
    if grid:
        k_w = first_on(hourly["wsr_alarm"])
        summary["wsr_first_utc"] = str(hourly["timestamp_utc"].iloc[k_w]) if k_w >= 0 else None
        summary["r7_source"] = r7["source"]
        summary["leads_h"] = leads(hourly, cell["k"])
    vg = ctx["vgd"][t["soil"]]
    hyd = {"vg": vg, "soil": t["soil"], "c_kpa": p["c_kpa"], "phi_deg": p["phi_deg"], "c_source": c_src,
           "beta_deg": cell["beta_deg"], "beta_q": p["beta_q"], "site": t["site"], "z_cm": p["z_cm"],
           "column": t["column"], "gamma_d": ctx["gamma_d"]}
    obs_file = M14_7 / f"m14_7_hydrus_obs_{t['split'].lower()}.parquet"
    config = {"mode": "HYDRUS (m14_7, đã chạy sẵn)", "params": p, "run": t, "node_seed": int(ser["seed"]),
              "r7_tau": r7_selected() if grid else None, "wsr": w if grid else None,
              "provenance": {"sensor": PROV_SIM, "truth": PROV_MODEL, "rain": PROV_RS, "r7": "MODEL_OUTPUT"},
              "inputs_sha256": {str(f.relative_to(REPO)).replace("\\", "/"): sha256(f) for f in (
                  obs_file, M14_7 / "m14_7_rain_hourly.parquet", M14_8 / "m14_8_selected.json")},
              "sources": param_table("hydrus", hyd=hyd)}
    return {"params": p, "hourly": hourly, "sensor": sensor, "truth": truth, "episodes": episodes, "summary": summary,
            "config": config, "cells_z": zs, "hyd": hyd}


def r7_hourly(m7, t, o, ctx, node_k) -> dict:
    """R7 p per hour: the m14_8 hourly table for a CONFIRM run, else m14_7 Models7 on the m14_5 features."""
    f = M14_8 / "score" / "CONFIRM" / f"{t['name']}_hourly.parquet"
    mode = "noiseless" if node_k < 0 else "measured"
    if t["split"] == "CONFIRM" and f.exists():
        h = pd.read_parquet(f, columns=["mode", "node_k", "hour", "p_R7"],
                            filters=[("mode", "==", mode), ("node_k", "==", int(node_k))]).sort_values("hour")
        return {"p": h["p_R7"].to_numpy(np.float64), "source": f"m14_8 {f.name}"}
    nodes = m7.M5.run_rows(t, o, ctx, m7.K_NODES, noiseless=True)[0]
    s = next(s for s in nodes if s["k"] == node_k)
    return {"p": hydrus_models().predict(s["F"], ["R7"])["R7"], "source": "m14_7 Models7 (R7)"}


@functools.lru_cache(maxsize=1)
def hydrus_models():
    return hydrus_modules().Models7(new=True, h5=False)


def leads(hourly: pd.DataFrame, starts) -> list:
    """Per FS < 1 start: first WSR / R7 alarm hour in [start - 72 h, start] and its lead (m14_3 72 h look-back)."""
    out = []
    for k in starts:
        lo = max(0, int(k) - 72)
        row = {"t_fs_utc": str(hourly["timestamp_utc"].iloc[k])}
        for c in [x for x in hourly if x == "wsr_alarm" or x.startswith("r7_alarm_")]:
            j = first_on(hourly[c].to_numpy()[lo:k + 1])
            row[f"lead_h_{c}"] = float(k - lo - j) if j >= 0 else None
        out.append(row)
    return out
