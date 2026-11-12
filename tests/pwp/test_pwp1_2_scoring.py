"""pwp1_2 runner scoring on synthetic arrays: RMSE/SS per model, B3 = mean of seeds, paired diff sign, CI order."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

RUN = Path("experiments/pwp/pwp1_2/run_pwp1_2.py")
if not Path("results/pwp1_1/pwp1_1_splits.json").exists():
    pytest.skip("PA-1 outputs not on disk", allow_module_level=True)
_spec = importlib.util.spec_from_file_location("run_pwp1_2", RUN)
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)


def test_score_cells_metrics_and_b3_seed_mean():
    rng = np.random.default_rng(0)
    n = 6000
    y = rng.normal(-20, 10, n)
    P = {"B0": np.full(n, -20.0), "B1": y + rng.normal(0, 6, n), "B2": y + rng.normal(0, 4, n),
         "P1": y + rng.normal(0, 3, n), "B3_17": y + rng.normal(0, 2, n), "B3_29": y + rng.normal(0, 4, n)}
    cells = np.ones(n, bool)
    blocks = np.repeat(np.arange(30), n // 30).astype(object)
    rows, diffs = R.score_cells(y, P, cells, y > -10, blocks, {"experiment": "T"})
    by = {r["model"]: r for r in rows}
    r = {k: float(np.sqrt(np.mean((v - y) ** 2))) for k, v in P.items()}
    assert by["B0"]["SS"] == 0.0 and abs(by["P1"]["RMSE"] - r["P1"]) < 1e-12
    assert abs(by["B3"]["RMSE"] - (r["B3_17"] + r["B3_29"]) / 2) < 1e-12
    assert abs(by["B3"]["SS"] - np.mean([1 - r["B3_17"] / r["B0"], 1 - r["B3_29"] / r["B0"]])) < 1e-12
    assert by["P1"]["SS_ci_2.5"] < by["P1"]["SS"] < by["P1"]["SS_ci_97.5"]
    d = {x["comparison"]: x for x in diffs}
    assert d["P1-B1"]["dRMSE"] < 0 and d["P1-B1"]["ci_97.5"] < 0  # P1 clearly better than B1 here
    assert abs(d["P1-B3"]["dRMSE"] - (r["P1"] - by["B3"]["RMSE"])) < 1e-12
