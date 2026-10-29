"""m13_1 G1: src/iot/simulator against the nodes of the m12_14 script (tests/fixtures/m13_1_golden).

Floats: NaN-aware, |difference| <= 1e-12 (plan section 3, G1), exact equality also reported. Labels and strings:
exact. Fields in the order used to locate a first mismatch: theta, D, X, labels, then the rest.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.iot.simulator.node import SIM_START, NodeConfig, simulate_node

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "m13_1_golden"
TOL = 1e-12
FLOAT_FIELDS = ["theta_20", "theta_40", "theta_60", "D", "X_20", "X_40", "X_60", "raindrop", "tilt", "temp", "rh"]
LABEL_FIELDS = ["lab_20", "lab_40", "lab_60"]
ORDER = ["theta_20", "theta_40", "theta_60", "D", "X_20", "X_40", "X_60", *LABEL_FIELDS, "raindrop", "tilt", "temp",
         "rh", "rain_input", "t_f", "failed", "params"]


def load_fixtures(fixture_dir=FIXTURE_DIR):
    d = Path(fixture_dir)
    return (pd.read_parquet(d / "series.parquet"), pd.read_parquet(d / "rain.parquet"),
            pd.read_parquet(d / "params.parquet"), json.loads((d / "manifest.json").read_text(encoding="utf-8")))


def config_from_row(r) -> NodeConfig:
    """Fixture row -> NodeConfig; bin 0 at the scripts' SIM_START (t_f_utc is compared). Branch M: Markov, P soil."""
    if r["branch"] == "M":
        return NodeConfig(i=int(r["i"]), seed_base=int(r["seed_base"]), branch="P", start_utc=SIM_START,
                          node_id=r["node_id"])
    return NodeConfig(i=int(r["i"]), seed_base=int(r["seed_base"]), branch=r["branch"], site=r["site"],
                      start_date=r["start_date"], year=int(r["year"]), start_utc=SIM_START, node_id=r["node_id"])


def node_series(nd) -> dict:
    out = {}
    for j, dep in enumerate(("20", "40", "60")):
        out[f"theta_{dep}"] = nd.theta[:, j]
        out[f"X_{dep}"] = nd.X[:, j]
        out[f"lab_{dep}"] = nd.labs[:, j].astype(str)
    out.update(D=nd.D, raindrop=nd.raindrop, tilt=nd.tilt, temp=nd.temp, rh=nd.rh)
    return out


def _float_cmp(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != b.shape:
        return {"equal": False, "exact": False, "max_abs_diff": np.inf, "first_bin": 0, "detail": f"shape {a.shape} {b.shape}"}
    nan_ok = np.isnan(a) == np.isnan(b)
    diff = np.where(np.isnan(a) | np.isnan(b), 0.0, np.abs(a - b))
    bad = ~nan_ok | (diff > TOL)
    return {"equal": not bad.any(), "exact": bool(np.array_equal(a, b, equal_nan=True)),
            "max_abs_diff": float(diff.max()) if len(diff) else 0.0,
            "first_bin": int(np.flatnonzero(bad)[0]) if bad.any() else -1, "detail": ""}


def _value_equal(x, y):
    if isinstance(x, float) or isinstance(y, float):
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and not isinstance(x, bool):
            if np.isnan(x) and np.isnan(y):
                return True
            return abs(float(x) - float(y)) <= TOL
    return x == y


def compare_node(row, ser, rain, nd) -> list:
    """One row per field: node_id, branch, field, equal, exact, max_abs_diff, first_bin, detail."""
    ref = ser[(ser["node_id"] == row["node_id"]) & (ser["branch"] == row["branch"])].sort_values("t")
    rr = rain[(rain["node_id"] == row["node_id"]) & (rain["branch"] == row["branch"])].sort_values("t")
    got = node_series(nd)
    res = {}
    for f in FLOAT_FIELDS:
        res[f] = _float_cmp(got[f], ref[f].to_numpy())
    for f in LABEL_FIELDS:
        a, b = got[f], ref[f].to_numpy().astype(str)
        same = a.shape == b.shape and bool((a == b).all())
        first = -1 if same else (int(np.flatnonzero(a != b)[0]) if a.shape == b.shape else 0)
        res[f] = {"equal": same, "exact": same, "max_abs_diff": np.nan, "first_bin": first, "detail": ""}
    res["rain_input"] = _float_cmp(nd.rain_input, rr["rain_mm"].to_numpy())
    for f, a, b in (("t_f", nd.t_f, int(row["t_f"])), ("failed", nd.failed, bool(row["failed"]))):
        res[f] = {"equal": a == b, "exact": a == b, "max_abs_diff": np.nan, "first_bin": -1, "detail": f"{a} vs {b}"}
    pref = json.loads(row["params_json"])
    pgot = json.loads(json.dumps(nd.params, default=lambda v: v.item() if hasattr(v, "item") else str(v)))
    keys = sorted((set(pref) | set(pgot)) - {"node_id"})
    bad = [k for k in keys if k not in pref or k not in pgot or not _value_equal(pgot[k], pref[k])]
    res["params"] = {"equal": not bad, "exact": not bad, "max_abs_diff": np.nan, "first_bin": -1,
                     "detail": ";".join(bad[:10]) + (f" (n={len(keys)} keys)" if not bad else "")}
    return [{"node_id": row["node_id"], "branch": row["branch"], "seed": int(row["seed"]), "field": f, **res[f]}
            for f in ORDER]


def run_equivalence(fixture_dir=FIXTURE_DIR, rows=None, sim=None) -> pd.DataFrame:
    ser, rain, par, _ = load_fixtures(fixture_dir)
    par = par if rows is None else par.iloc[rows]
    out = []
    for r in par.to_dict("records"):
        nd = simulate_node(config_from_row(r), sim)
        out += compare_node(r, ser, rain, nd)
    return pd.DataFrame(out)
