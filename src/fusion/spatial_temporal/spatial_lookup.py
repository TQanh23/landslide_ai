"""Spatial layer of the fusion (m15_1): the lsa2_8 Yen Bai class map and its outside-training-domain mask.

Plan: artifacts/decisions/m15_1_plan.md section 1. Classes of lsa2_8_classes_yenbai.tif: 1 = top 10% -> High,
2 = top 10-20% -> Medium, 3 = rest -> Low, 0 = masked or outside the province -> UNKNOWN. A point outside the raster
is UNKNOWN. lsa2_8_outside_domain_yenbai.tif = 1 keeps the class and sets the flag OUTSIDE_TRAINING_DOMAIN.
Both rasters are checked against the SHA256 of lsa2_8_artifact_manifest.csv before they are read (lsa2_8 files are
never written). The CRS is read from the file; points are WGS84 lon/lat. The map ranks relative susceptibility
inside the province (lsa2_8 report); it is not a hazard map. Experimental prototype; no operational claim.
"""
import csv
import hashlib
import importlib.util
import math
import os
from pathlib import Path
from typing import Optional

import numpy as np

# A system-wide PROJ_LIB (e.g. PostGIS) can shadow rasterio's bundled proj.db; use the bundled one (as lsa2_4).
_spec = importlib.util.find_spec("rasterio")
_proj = Path(_spec.origin).parent / "proj_data" if _spec else None
if _proj is not None and _proj.is_dir():
    os.environ["PROJ_LIB"] = os.environ["PROJ_DATA"] = str(_proj)

UNKNOWN = "UNKNOWN"
OUTSIDE_TRAINING_DOMAIN = "OUTSIDE_TRAINING_DOMAIN"
CLASS_LABELS = {1: "High", 2: "Medium", 3: "Low"}  # 0 and anything else -> UNKNOWN
CLASSES_TIF = "lsa2_8_classes_yenbai.tif"
OUTSIDE_TIF = "lsa2_8_outside_domain_yenbai.tif"
MANIFEST = "lsa2_8_artifact_manifest.csv"


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest_hashes(path) -> dict:
    """{file name: sha256} of an lsa2_8 artifact manifest (its paths point to results/lsa2_8/; matched by name)."""
    with open(path, encoding="utf-8", newline="") as f:
        return {os.path.basename(r["path"]): r["sha256"] for r in csv.DictReader(f)}


def check_sha256(path, manifest_path) -> str:
    """SHA256 of path; ValueError when it differs from the manifest entry of the same file name."""
    name, got = os.path.basename(path), sha256(path)
    want = manifest_hashes(manifest_path).get(name)
    if want is None:
        raise ValueError(f"{name} is not listed in {manifest_path}")
    if got != want:
        raise ValueError(f"SHA256 mismatch for {path}: {got} != {want} ({manifest_path})")
    return got


class SpatialLayer:
    """Class raster + outside-domain raster on the same grid; lookups by WGS84 lon/lat."""

    def __init__(self, classes: np.ndarray, outside: np.ndarray, transform, crs, outside_nodata=None, sources=None):
        from pyproj import Transformer
        if classes.shape != outside.shape:
            raise ValueError(f"class raster {classes.shape} and outside-domain raster {outside.shape} differ")
        self.classes, self.outside, self.transform, self.crs = classes, outside, transform, crs
        self.outside_nodata = outside_nodata
        self.sources = sources or {}
        self._to_crs = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        self._to_wgs = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)

    @classmethod
    def from_tif(cls, path, outside_path: Optional[str] = None, manifest_path: Optional[str] = None):
        """Read lsa2_8_classes_yenbai.tif and lsa2_8_outside_domain_yenbai.tif (default: same folder) after the
        SHA256 check against lsa2_8_artifact_manifest.csv (default: same folder)."""
        import rasterio
        folder = os.path.dirname(os.path.abspath(path))
        outside_path = outside_path or os.path.join(folder, OUTSIDE_TIF)
        manifest_path = manifest_path or os.path.join(folder, MANIFEST)
        sources = {p: check_sha256(p, manifest_path) for p in (path, outside_path)}
        with rasterio.open(path) as a, rasterio.open(outside_path) as b:
            if a.crs != b.crs or a.transform != b.transform or a.shape != b.shape:
                raise ValueError("class and outside-domain rasters are not on the same grid")
            return cls(a.read(1), b.read(1), a.transform, a.crs, outside_nodata=b.nodata, sources=sources)

    def rowcol(self, lon, lat):
        """Pixel (row, col) containing each WGS84 point, and whether it lies inside the raster."""
        x, y = self._to_crs.transform(np.atleast_1d(np.asarray(lon, float)), np.atleast_1d(np.asarray(lat, float)))
        return self.rowcol_xy(x, y)

    def rowcol_xy(self, x, y):
        inv = ~self.transform
        col, row = inv * (np.asarray(x, float), np.asarray(y, float))
        row, col = np.floor(row).astype(int), np.floor(col).astype(int)
        h, w = self.classes.shape
        inside = (row >= 0) & (col >= 0) & (row < h) & (col < w)
        return row, col, inside

    def lookup(self, lon, lat) -> dict:
        """Arrays: class code (0 outside the raster), class label, outside-domain flag (None when UNKNOWN), row, col."""
        return self._lookup(*self.rowcol(lon, lat))

    def lookup_xy(self, x, y) -> dict:
        """As lookup, for points already in the raster CRS (as lsa2_8 indexed its positives, by stored x, y)."""
        return self._lookup(*self.rowcol_xy(x, y))

    def _lookup(self, row, col, inside) -> dict:
        code = np.zeros(len(row), dtype=int)
        out = np.zeros(len(row), dtype=int)
        code[inside] = self.classes[row[inside], col[inside]]
        out[inside] = self.outside[row[inside], col[inside]]
        label = np.array([CLASS_LABELS.get(int(c), UNKNOWN) for c in code], dtype=object)
        known = label != UNKNOWN
        flag = np.array([bool(o == 1) if k else None for o, k in zip(out, known)], dtype=object)
        return {"class_code": code, "class": label, "outside_training_domain": flag, "row": row, "col": col,
                "inside_raster": inside}

    def class_at(self, lon: float, lat: float) -> str:
        """High, Medium, Low or UNKNOWN for one WGS84 point."""
        return str(self.lookup(lon, lat)["class"][0])

    def flags_at(self, lon: float, lat: float) -> list:
        """[OUTSIDE_TRAINING_DOMAIN] when the pixel has a class and lies outside the training domain, else []."""
        return [OUTSIDE_TRAINING_DOMAIN] if self.lookup(lon, lat)["outside_training_domain"][0] else []

    def pixel_center(self, row, col):
        """Pixel centre in the raster CRS and in WGS84 lon/lat."""
        x, y = self.transform * (np.asarray(col, float) + 0.5, np.asarray(row, float) + 0.5)
        lon, lat = self._to_wgs.transform(x, y)
        return x, y, lon, lat

    def nearest_valid(self, lon: float, lat: float, class_code: int, in_domain: bool = True) -> dict:
        """Pixel of class_code (and outside-domain = 0 when in_domain) whose centre is nearest to the point, by
        Euclidean distance in the raster CRS; ties go to the smaller (row, col)."""
        x0, y0 = self._to_crs.transform(lon, lat)
        ok = self.classes == class_code
        if in_domain:
            ok &= self.outside == 0
        rows, cols = np.nonzero(ok)
        if not len(rows):
            raise ValueError(f"no pixel of class {class_code}")
        x, y, _, _ = self.pixel_center(rows, cols)
        d2 = (x - x0) ** 2 + (y - y0) ** 2
        k = int(np.lexsort((cols, rows, d2))[0])
        r, c = int(rows[k]), int(cols[k])
        xc, yc, lo, la = self.pixel_center(r, c)
        return {"row": r, "col": c, "x": float(xc), "y": float(yc), "lon": float(lo), "lat": float(la),
                "distance_km": math.sqrt(float(d2[k])) / 1000.0, "class_code": int(class_code),
                "class": CLASS_LABELS[int(class_code)], "outside_training_domain": bool(self.outside[r, c] == 1)}
