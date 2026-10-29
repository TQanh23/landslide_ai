"""m15_1: SpatialLayer on small synthetic rasters (CRS read from the file, SHA256 manifest check, pixel outside the
raster -> UNKNOWN, outside-domain flag, nearest valid pixel), and on the lsa2_8 rasters when present."""
import hashlib
from pathlib import Path

import numpy as np
import pytest

rasterio = pytest.importorskip("rasterio")
from rasterio.transform import from_origin  # noqa: E402

from src.fusion.spatial_temporal.spatial_lookup import (CLASSES_TIF, MANIFEST, OUTSIDE_TIF, OUTSIDE_TRAINING_DOMAIN,
                                                        UNKNOWN, SpatialLayer)

LSA2_8 = Path(__file__).resolve().parents[2] / "artifacts" / "results" / "lsa2_8"
X0, Y0, PIX = 500000.0, 2400000.0, 30.0
CLS = np.array([[1, 2, 3, 0],
                [3, 3, 2, 1],
                [0, 1, 2, 3]], dtype=np.uint8)
OUT = np.array([[0, 1, 0, 255],
                [0, 0, 0, 1],
                [255, 0, 1, 0]], dtype=np.uint8)


def _write(folder, crs="EPSG:32648", bad_hash=False):
    tr = from_origin(X0, Y0, PIX, PIX)
    paths = {}
    for name, arr, nod in ((CLASSES_TIF, CLS, 0), (OUTSIDE_TIF, OUT, 255)):
        p = folder / name
        with rasterio.open(p, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1, dtype="uint8",
                           crs=crs, transform=tr, nodata=nod) as dst:
            dst.write(arr, 1)
        paths[name] = p
    rows = ["path,sha256,bytes,mirrored_to_artifacts"]
    for name, p in paths.items():
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        rows.append(f"results/lsa2_8/{name},{'0' * 64 if bad_hash and name == OUTSIDE_TIF else h},1,True")
    (folder / MANIFEST).write_text("\n".join(rows) + "\n", encoding="utf-8")
    return paths[CLASSES_TIF]


def _lonlat(layer, row, col):
    _, _, lon, lat = layer.pixel_center(row, col)
    return float(lon), float(lat)


def test_classes_flags_and_unknown(tmp_path):
    layer = SpatialLayer.from_tif(_write(tmp_path))
    names = {1: "High", 2: "Medium", 3: "Low", 0: UNKNOWN}
    for r in range(CLS.shape[0]):
        for c in range(CLS.shape[1]):
            lon, lat = _lonlat(layer, r, c)
            assert layer.class_at(lon, lat) == names[int(CLS[r, c])]
            flag = layer.flags_at(lon, lat)
            assert flag == ([OUTSIDE_TRAINING_DOMAIN] if CLS[r, c] and OUT[r, c] == 1 else [])
    lon, lat = _lonlat(layer, -3, -3)  # outside the raster
    assert layer.class_at(lon, lat) == UNKNOWN
    lk = layer.lookup([lon], [lat])
    assert not lk["inside_raster"][0] and lk["outside_training_domain"][0] is None


def test_crs_read_from_file(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a = SpatialLayer.from_tif(_write(tmp_path / "a"))
    b = SpatialLayer.from_tif(_write(tmp_path / "b", crs="EPSG:32647"))
    assert a.crs.to_epsg() == 32648 and b.crs.to_epsg() == 32647
    lon, lat = _lonlat(a, 1, 3)
    assert a.class_at(lon, lat) == "High"
    assert b.class_at(*_lonlat(b, 1, 3)) == "High"
    assert b.class_at(lon, lat) == UNKNOWN  # the same lon/lat is elsewhere in another CRS


def test_sha256_mismatch_stops(tmp_path):
    with pytest.raises(ValueError, match="SHA256 mismatch"):
        SpatialLayer.from_tif(_write(tmp_path, bad_hash=True))


def test_nearest_valid_in_domain(tmp_path):
    layer = SpatialLayer.from_tif(_write(tmp_path))
    lon, lat = _lonlat(layer, 0, 0)
    s = layer.nearest_valid(lon, lat, 2)  # class 2 at (0,1) is outside the domain -> (1,2)
    assert (s["row"], s["col"]) == (1, 2) and not s["outside_training_domain"]
    assert layer.nearest_valid(lon, lat, 1)["distance_km"] < 1e-9  # lon/lat round trip
    assert layer.class_at(s["lon"], s["lat"]) == "Medium"


@pytest.mark.skipif(not (LSA2_8 / CLASSES_TIF).exists(), reason="lsa2_8 rasters not present")
def test_lsa2_8_rasters_hash_and_crs():
    layer = SpatialLayer.from_tif(LSA2_8 / CLASSES_TIF)
    assert layer.crs.to_epsg() == 32648
    assert set(np.unique(layer.classes)) <= {0, 1, 2, 3}
    assert set(np.unique(layer.outside)) <= {0, 1, 255}
