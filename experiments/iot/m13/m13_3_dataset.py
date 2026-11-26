"""m13_3 LEWS-Sim v1 reader: one simulated source at a time, in the common schema (plan sections 3-4).

load(source, split=None) returns the table of one source; load_many refuses to mix sources unless allow_mixed=True,
and then only concatenates (no resampling, no column filling). HYDRUS_PWP3 is stored by reference: the reader maps the
pwp3_1 long parquet (one row per hour x depth) to the common wide schema at read time, after checking its SHA256.
Every series is SIMULATED_SENSOR. Use: results/m13_3/m13_3_dataset_datasheet.md (U1-U3 allowed, F1-F5 not).
Experimental prototype; not evidence of real-world forecasting skill; no operational claim.
"""
import hashlib
import json
import os

import numpy as np
import pandas as pd

OUT = "results/m13_3"
P = "m13_3_"
PROV = "SIMULATED_SENSOR"
REGIME = {"NODE_M13": "FIELD_SLOPE_10MIN", "HYDRUS_PWP3": "SOIL_COLUMN_1D_HOURLY", "BOX_NHAT_REIMPL": "LAB_BOX_1MIN"}
PREFIX = {"NODE_M13": "N_", "HYDRUS_PWP3": "H_", "BOX_NHAT_REIMPL": "B_"}
REQUIRED = ["source_sim", "provenance", "regime", "series_id", "split", "t_rel_s", "timestamp_utc", "sampling_s",
            "rain_mm", "rain_provenance"]
NODE_SPLITS = ("TRAIN", "VAL", "TEST", "SCENARIO")
FILES = {"NODE_M13": {s: f"{P}node_{s.lower()}.parquet" for s in NODE_SPLITS},
         "BOX_NHAT_REIMPL": {"main": f"{P}box_1min.parquet", "imu_10hz": f"{P}box_imu_10hz.parquet"}}
SERIES = f"{P}series.parquet"
MANIFEST = f"{P}dataset_manifest.json"

# HYDRUS_PWP3: pwp3_1 sim parquet column -> common name per depth (psi_true_kPa is stored with its sign: < 0 = suction,
# so no sign change is applied at read time)
H_DEPTHS = (20, 40, 60, 90, 120, 150)
H_N_HOURS = 26280
H_PER_DEPTH = {"theta_true": "vwc_m3m3_{d}cm_true", "psi_true_kPa": "psi_kpa_{d}cm_true",
               "vwc_obs": "vwc_m3m3_{d}cm_meas", "target_kPa": "psi_kpa_{d}cm_meas",
               "e_offset": "vwcoffset_m3m3_{d}cm_err", "e_gain": "vwcgain_m3m3_{d}cm_err",
               "e_drift": "vwcdrift_m3m3_{d}cm_err", "e_noise": "vwcnoise_m3m3_{d}cm_err",
               "psi_noise_kPa": "psinoise_kpa_{d}cm_err", "sensor_type": "sensortype_{d}cm",
               "theta_nohyst": "vwcnohyst_m3m3_{d}cm_true", "psi_nohyst_kPa": "psinohyst_kpa_{d}cm_true"}
H_SHARED = {"pet_mm": "pet_mm"}  # equal at every depth (checked at read time), like rain_mm
H_READ = ["depth_cm", "hour", "rain_mm", *H_SHARED, *H_PER_DEPTH]


def root_dir(root=None):
    return root or os.environ.get("M13_3_DATA_DIR", OUT)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def theta_s_at(meta, depth_cm):
    """theta_s of the layer holding the depth (bottom layer below boundary_cm, as pwp3_1 write_hydrus)."""
    return meta["bot_ths"] if meta["layered"] and depth_cm > meta["boundary_cm"] else meta["top_ths"]


def psi_sign_flag(theta, psi, theta_s):
    """True where psi >= 0 while theta < theta_s - 0.01 (m13_3 G4 rule; 259 cells in 26 hysteresis columns, D18)."""
    return (np.asarray(psi) >= 0) & (np.asarray(theta) < theta_s - 0.01)


def hydrus_wide(path, meta):
    """One pwp3_1 column file -> wide hourly frame in the common schema. meta: its row of the series table."""
    import pyarrow.parquet as pq
    t = pq.read_table(path, columns=H_READ).to_pandas()
    nd = len(H_DEPTHS)
    dep = t["depth_cm"].to_numpy().reshape(nd, -1)
    hr = t["hour"].to_numpy().reshape(nd, -1)
    if not ((dep == np.array(H_DEPTHS)[:, None]).all() and (hr == np.arange(1, hr.shape[1] + 1)[None, :]).all()):
        raise ValueError(f"{path}: rows are not depth blocks of hours 1..n")
    n = hr.shape[1]
    out = {}
    for src in ("rain_mm", *H_SHARED):
        v = t[src].to_numpy().reshape(nd, n)
        if not (v == v[:1]).all():
            raise ValueError(f"{path}: {src} differs between depths")
        out[H_SHARED.get(src, src)] = v[0].astype(np.float64) if src == "rain_mm" else v[0]
    for src, name in H_PER_DEPTH.items():
        v = t[src].to_numpy().reshape(nd, n)
        for k, d in enumerate(H_DEPTHS):
            out[name.format(d=d)] = v[k]
    for d in H_DEPTHS:  # m13_3 A1.2 (deviation A1-D2): per-cell flag, the m13_3 G4 rule
        out[f"psi_sign_flag_{d}cm"] = psi_sign_flag(out[f"vwc_m3m3_{d}cm_true"], out[f"psi_kpa_{d}cm_true"],
                                                    theta_s_at(meta, d))
    t_rel = (np.arange(n, dtype=np.int64)) * 3600
    head = pd.DataFrame({"source_sim": "HYDRUS_PWP3", "provenance": PROV, "regime": REGIME["HYDRUS_PWP3"],
                         "series_id": meta["series_id"], "split": meta["split"], "t_rel_s": t_rel,
                         "timestamp_utc": pd.Timestamp(meta["start_utc"]) + pd.to_timedelta(t_rel, unit="s"),
                         "sampling_s": 3600.0, "rain_mm": out.pop("rain_mm"),
                         "rain_provenance": meta["rain_provenance"]})
    return pd.concat([head, pd.DataFrame(out)], axis=1)


def _manifest(root):
    p = os.path.join(root, MANIFEST)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def _read(root, name, verify):
    path = os.path.join(root, name)
    man = _manifest(root)
    if verify and man is not None and name in man["files"] and sha256(path) != man["files"][name]["sha256"]:
        raise ValueError(f"{path}: SHA256 differs from {MANIFEST}")
    return pd.read_parquet(path)


def load(source, split=None, table="main", series=None, root=None, verify=True):
    """Table of one source in the common schema.
    NODE_M13: split in TRAIN, VAL, TEST, SCENARIO (None = all four). BOX_NHAT_REIMPL: table "main" (1 min) or
    "imu_10hz"; split ALL. HYDRUS_PWP3: split TRAIN or HOLDOUT; `series` restricts to some series_id. Without `series`
    every selected HYDRUS column is read (635 x 26 280 hours in all, several GB in memory)."""
    root = root_dir(root)
    if source not in REGIME:
        raise ValueError(f"unknown source {source!r}; one of {sorted(REGIME)}")
    if source == "NODE_M13":
        splits = NODE_SPLITS if split is None else [split]
        return pd.concat([_read(root, FILES[source][s], verify) for s in splits], ignore_index=True)
    if source == "BOX_NHAT_REIMPL":
        df = _read(root, FILES[source][table], verify)
        return df if split is None else df[df["split"] == split].reset_index(drop=True)
    st = pd.read_parquet(os.path.join(root, SERIES))
    st = st[st["source_sim"] == source]
    if split is not None:
        st = st[st["split"] == split]
    if series is not None:
        st = st[st["series_id"].isin(list(series))]
    parts = []
    for _, m in st.iterrows():
        if verify and sha256(m["source_path"]) != m["source_sha256"]:
            raise ValueError(f"{m['source_path']}: SHA256 differs from the series table (and the pwp3_1 manifest)")
        parts.append(hydrus_wide(m["source_path"], m))
    if not parts:
        raise ValueError(f"no {source} series for split={split!r}, series={series!r}")
    return pd.concat(parts, ignore_index=True)


def load_many(sources, allow_mixed=False, **kw):
    """Concatenate several sources. Raises ValueError for more than one source unless allow_mixed=True; then the
    tables are only concatenated (source_sim, regime and sampling_s kept; no resampling, no column filling)."""
    sources = list(dict.fromkeys(sources))
    if len(sources) > 1 and not allow_mixed:
        raise ValueError(f"load_many: {sources} mixes {len(sources)} simulated sources with different physics and time "
                         "steps; set allow_mixed=True to concatenate them anyway (no TRAIN set may pool two sources)")
    return pd.concat([load(s, **kw) for s in sources], ignore_index=True)


def check_required(df):
    """List of problems with the required columns of one table (empty = OK)."""
    bad = [f"missing {c}" for c in REQUIRED if c not in df.columns]
    bad += [f"null in {c}" for c in REQUIRED if c in df.columns and df[c].isna().any()]
    if "provenance" in df.columns and set(df["provenance"].unique()) != {PROV}:
        bad.append(f"provenance values {sorted(map(str, df['provenance'].unique()))}")
    if "t_rel_s" in df.columns and df["t_rel_s"].dtype != np.int64:
        bad.append(f"t_rel_s dtype {df['t_rel_s'].dtype}")
    if "timestamp_utc" in df.columns and str(getattr(df["timestamp_utc"].dt, "tz", None)) != "UTC":
        bad.append("timestamp_utc not UTC")
    if "series_id" in df.columns and "source_sim" in df.columns:
        pre = df["source_sim"].map(PREFIX)
        if not all(s.startswith(p) for s, p in zip(df["series_id"].unique(), pre[~df["series_id"].duplicated()])):
            bad.append("series_id prefix")
    return bad
