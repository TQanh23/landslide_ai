"""lsa2_9 Colab notebook: the pure helper cell and the parameter cell, run offline (no Earth Engine)."""
import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

gpd = pytest.importorskip("geopandas")
shapely = pytest.importorskip("shapely")
from shapely import affinity  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402

NB = Path("experiments/lsa/v2/lsa2_9/lsa2_9_yagi_candidates_gee.ipynb")


def _cell(prefix):
    cells = json.loads(NB.read_text(encoding="utf-8"))["cells"]
    src = ["".join(c["source"]) for c in cells if c["cell_type"] == "code"]
    hits = [s for s in src if s.startswith(prefix)]
    assert len(hits) == 1, prefix
    return hits[0]


@pytest.fixture(scope="module")
def H():
    ns = {"math": math, "dt": dt, "np": np, "pd": pd, "gpd": gpd, "shapely": shapely, "T0": "2024-01-01"}
    exec(_cell("# LOCAL_HELPERS"), ns)
    return ns


@pytest.fixture(scope="module")
def P():
    ns = {"math": math}
    exec(_cell("P = dict("), ns)
    return ns["P"]


def test_params_match_plan(P):
    assert (P["pre_start"], P["pre_end"], P["post_start"], P["post_end"]) == \
        ("2024-06-01", "2024-09-07", "2024-09-12", "2025-01-01")
    assert P["post_end_extended"] == "2025-03-01" and P["extend_if_post_coverage_below"] == 0.80
    assert (P["cs_threshold"], P["min_clear_obs"], P["dndvi_max"], P["ndvi_pre_min"], P["ndvi_post_max"]) == \
        (0.60, 2, -0.20, 0.50, 0.40)
    assert (P["s1_abs_db_min"], P["s1_focal_median_m"], P["s1_post_end"]) == (3.0, 20, "2024-12-01")
    assert (P["slope_min_deg"], P["water_buffer_m"], P["worldcover_exclude"]) == (15, 100, [40, 80])
    assert (P["area_min_m2"], P["area_max_m2"], P["scale_m"], P["crs"]) == (300, 50_000, 10, "EPSG:32648")
    assert (P["shape_min_px"], P["shape_min_elongation"], P["shape_max_angle_deg"]) == (10, 1.5, 45)
    assert (P["sample_n"], P["seed"], P["seed_round2"]) == (100, 17, 29)
    assert (P["usable_precision"], P["usable_lower"], P["limited_precision"]) == (0.70, 0.60, 0.50)
    assert P["provenance"] == "HISTORICAL_REMOTE_SENSING" and P["round"] == "r1"


def test_wilson_and_decision(H, P):
    p, lo, hi = H["wilson"](70, 100)
    assert p == 0.7 and abs(lo - 0.6041) < 5e-4 and abs(hi - 0.7813) < 5e-4
    assert math.isnan(H["wilson"](0, 0)[0])
    assert H["decide"](0.70, 0.60, P) == "USABLE"
    assert H["decide"](0.72, 0.59, P) == "LIMITED"
    assert H["decide"](0.49, 0.40, P) == "NOT_USABLE"
    assert np.allclose(H["axis_angle_diff"]([0, 10, 170, 90], [180, 350, 10, 0]), [0, 20, 20, 90])
    assert H["days_to_date"](250) == "2024-09-07" and H["days_to_date"](float("nan")) == ""


def _rect(cx, cy, length, width, az):
    r = Polygon([(-width / 2, -length / 2), (width / 2, -length / 2), (width / 2, length / 2), (-width / 2, length / 2)])
    return affinity.translate(affinity.rotate(r, -az, origin=(0, 0)), cx, cy)


@pytest.fixture(scope="module")
def cand(H, P, tmp_path_factory):
    x0, y0 = 450000, 2380000
    rows = [(_rect(x0, y0, 80, 20, 30), 16, 1, 210), (_rect(x0 + 500, y0, 80, 20, 120), 16, 1, 30),
            (_rect(x0 + 1000, y0, 30, 30, 0), 9, 1, 0), (_rect(x0 + 1500, y0, 40, 40, 0), 16, 2, 90),
            (_rect(x0, y0 + 3000, 100, 30, 45), 30, 1, 40)]
    g = gpd.GeoDataFrame({
        "count": [r[1] for r in rows], "source_code": [r[2] for r in rows],
        "asp_sin": [math.sin(math.radians(r[3])) for r in rows], "asp_cos": [math.cos(math.radians(r[3])) for r in rows],
        "dndvi": [-0.4, -0.3, -0.25, None, -0.5], "slope": [30] * 5, "t_pre_last": [245.4] * 5,
        "t_post_first": [262.0] * 5}, geometry=[r[0] for r in rows], crs="EPSG:32648").to_crs("EPSG:4326")
    f = tmp_path_factory.mktemp("lsa2_9") / "export.geojson"
    g.to_file(f, driver="GeoJSON")   # same round trip as the Drive file
    return H["postprocess"](gpd.read_file(f), P, {"pre_window": "a", "post_window": "b"})


def test_postprocess(cand):
    polys, pts = cand
    assert list(pts["id"]) == [f"Y{i:05d}" for i in range(1, 6)]
    assert pts.iloc[0]["n_px"] == 30 and bool(pts.iloc[0]["shape_ok"])          # northernmost first
    assert abs(pts.iloc[0]["elongation"] - 100 / 30) < 1e-3
    assert pts.loc[pts["n_px"] == 9, "shape_ok"].isna().all()                    # < 10 px: flag NA
    assert pts["shape_ok"].fillna(False).sum() == 2
    assert set(pts.loc[pts["source"] == "S1", "shape_ok"].astype(object)) == {False}
    assert (pts["pre_last_date"] == "2024-09-02").all() and (pts["post_first_date"] == "2024-09-19").all()
    assert all(pg.contains(pt) for pg, pt in zip(polys.geometry, pts.geometry))
    assert (pts["provenance"] == "HISTORICAL_REMOTE_SENSING").all()


def test_sample_and_precision(H, cand):
    polys, pts = cand
    a, b = H["draw_sample"](polys, 3, 17), H["draw_sample"](polys, 3, 17)
    assert list(a["id"]) == list(b["id"]) and a["id"].is_unique
    ex = polys[polys["id"].isin(["Y00001", "Y00002"])]
    assert set(H["draw_sample"](polys, 10, 29, exclude=ex)["id"]) == {"Y00003", "Y00004", "Y00005"}
    labels = pd.DataFrame({"id": list(pts["id"]), "label": ["yes", "no", "unclear", "no", "yes"],
                           "reason": ["", "khai thác rừng trồng", "", "", ""]})
    s, tab, reasons = H["precision_tables"](labels, pts)
    assert (s["yes"], s["no"], s["unclear"]) == (2, 2, 1)
    assert s["precision"] == 0.5 and abs(s["precision_unclear_as_no"] - 0.4) < 1e-12
    assert set(tab["group"]) == {"all", "source", "shape_ok"}
    assert reasons.to_dict() == {"khai thác rừng trồng": 1, "không ghi": 1}
