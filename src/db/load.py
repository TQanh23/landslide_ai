"""Load the m16_1 pack into the m16_4 schema (artifacts/decisions/m16_4_plan.md sections 0, 2, 3).

1. data.verify(): SHA256 of every pack file against m16_1_mirror_manifest.json.
2. check_pack(): the properties of plan section 0 (values repeated over QC dicts, rules and sites are identical, ...)
   and the uniqueness every table key needs. A failed check stops the load; no copy is picked.
3. normalize(): one DataFrame per table, columns in table order.
4. load(): one transaction: TRUNCATE every table, COPY every frame, count, REFRESH MATERIALIZED VIEW mv_node_part
   (m16_4 A1) and count it, ANALYZE, commit. Running it twice gives
   the same content. m16_5 (D2): the two model tables (004_model_score.sql) are loaded from the m16_5 pack in the
   same transaction, before the REFRESH; without the pack (or with --dev) they stay empty and the load still succeeds. The pack (parquet with SHA256) stays the source; the database stores values, computes none.

Run from the repo root:  python -m src.db.load            (full pack)
                         python -m src.db.load --dev      (MCC_S1, PLACEHOLDER_UNCALIBRATED, wsr only)
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
import yaml

from src.dashboard import data
from src.db.connection import engine as make_engine

REPO = Path(__file__).resolve().parents[2]
CONTRACT = REPO / "config" / "sensor_contract_v2.yaml"
DEV_ONLY = ("MCC_S1", "PLACEHOLDER_UNCALIBRATED", "wsr")
CHANNELS = {"20": ("soil_moisture_20cm", 20), "40": ("soil_moisture_40cm", 40), "60": ("soil_moisture_60cm", 60),
            "tilt": ("rotation_x", None)}
RUN_KEYS = ["scenario", "qc_thresholds", "rule"]
VALUE_COLS = [f"value_{c}" for c in CHANNELS] + ["rain_10min", "rain_72h"]
QC_COLS = [f"quality_flag_{c}" for c in CHANNELS] + [f"health_{c}" for c in CHANNELS]
STATE_COLS = ["ws_xt60", "ws_M", "ws_score", "w1_score", "w1_alarm", "w3_score", "w3_alarm", "wsr_score", "wsr_alarm",
              "rain_ok", "health_ok", "temporal_class"]
SCEN_COLS = ["source_scenario", "transmission", "rain_source", "rain_provenance"]
SITE_COLS = ["scenario", "spatial_class", "outside_training_domain", "spatial_provenance"]
# plan section 0 (checked on the full pack only)
PACK_COUNTS = {"node_bins": 65003, "qc_node_bins": 130006, "run_node_bins": 243478, "site_rows": 680832,
               "episodes": 63, "milestones": 14, "level_durations": 504, "truth": 5136}
# plan section 2, column "số dòng dự kiến" (gate G1), and the v_node_timeline rows
PLAN_ROWS = {"scenario": 3, "qc_config": 2, "run": 10, "site": 6, "node": 6, "placement": 12, "sensor": 24,
             "reading": 260012, "node_rain": 56736, "qc_result": 520024, "node_state": 243478, "site_level": 680832,
             "episode": 63, "milestone": 14, "model_truth": 5136}
PLAN_TIMELINE_ROWS = 697366
TABLES = ["scenario", "qc_config", "run", "site", "node", "placement", "sensor", "reading", "node_rain", "qc_result",
          "node_state", "site_level", "episode", "milestone", "model_truth"]
CHUNK = 100_000
MODEL_TABLES = ["model", "model_score"]  # m16_5 D2: kept apart from TABLES / PLAN_ROWS, so the m16_4 tests hold
MODEL_ROWS = {"model": 1, "model_score": 30816}
MV = "mv_node_part"  # m16_4 A1 (003_mv_node_part.sql): one row per node_state row, refreshed by every load


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_pack(only=None) -> dict:
    d = data.pack_dir()
    data.verify(str(d))
    tl = pd.read_parquet(d / "m16_1_timeline.parquet")
    if only:
        tl = tl[(tl[RUN_KEYS] == list(only)).all(axis=1)].reset_index(drop=True)
    return {"dir": d, "timeline": tl,
            "sites": json.loads((d / "m16_1_sites.geojson").read_text(encoding="utf-8"))["features"],
            "episodes": pd.read_csv(d / "m16_1_episodes.csv", float_precision="round_trip"),
            "milestones": pd.read_csv(d / "m16_1_milestones.csv", float_precision="round_trip"),
            "durations": pd.read_csv(d / "m16_1_level_durations.csv", float_precision="round_trip"),
            "truth": pd.read_parquet(d / "m16_1_truth.parquet"),
            "manifest_sha256": sha256(data.MANIFEST),
            "git_head": json.loads((d / "m16_1_environment.json").read_text(encoding="utf-8"))["git_head"]}


def depends_only(df, keys, cols) -> int:
    """Number of key groups whose cols take more than one value (NaN equals NaN)."""
    u = df[keys + cols].drop_duplicates()
    return int(u.duplicated(keys, keep=False).sum())


def check_pack(p: dict, full: bool) -> list:
    """Plan section 0 properties and key uniqueness; ValueError listing every failed check."""
    tl, rows = p["timeline"], []

    def chk(name, ok, detail=""):
        rows.append({"check": name, "pass": bool(ok), "detail": str(detail)})

    t = ["node_id", "timestamp"]
    n = depends_only(tl, t, VALUE_COLS)
    chk("values 20/40/60 cm, tilt, rain 10 min and 72 h identical over (QC, rule, site) per (node, bin)", n == 0, n)
    n = depends_only(tl, ["qc_thresholds"] + t, QC_COLS)
    chk("QC flags and health depend only on the QC dict per (node, bin)", n == 0, n)
    n = depends_only(tl, RUN_KEYS + t, STATE_COLS)
    chk("scores, alarms, health_ok, temporal class depend only on (scenario, QC, rule, node, bin)", n == 0, n)
    chk("level present exactly where a site is present", (tl["level"].notna() == tl["site_id"].notna()).all())
    puk = tl["scenario"] == "PUKRONGTA"
    chk("PUKRONGTA has no site; every other row has one",
        tl.loc[puk, "site_id"].isna().all() and tl.loc[~puk, "site_id"].notna().all())
    chk("one row per (scenario, QC, rule, node, site, bin)",
        not tl.duplicated(RUN_KEYS + ["node_id", "site_id", "timestamp"]).any())
    for keys, cols, name in ((["node_id"], ["scenario", "provenance"], "scenario and provenance per node"),
                             (["scenario"], SCEN_COLS, "rain and source fields per scenario"),
                             (["site_id"], SITE_COLS, "site fields per site"),
                             (RUN_KEYS, ["stage"], "stage per run")):
        n = depends_only(tl[tl[keys[0]].notna()], keys, cols)
        chk(name, n == 0, n)
    geo = {f["properties"]["site_id"]: f["properties"] for f in p["sites"]}
    pairs = set(map(tuple, tl.loc[tl["site_id"].notna(), ["node_id", "site_id"]].drop_duplicates().to_numpy()))
    want = {(nd, s) for s, pr in geo.items() for nd in pr["node_ids"]}
    chk("node-site pairs of the timeline are in m16_1_sites.geojson", pairs <= want, sorted(pairs - want))
    st = tl[tl["site_id"].notna()].drop_duplicates("site_id")
    bad = [s for s, c, o in zip(st["site_id"], st["spatial_class"], st["outside_training_domain"])
           if (geo[s]["spatial_class"], geo[s]["outside_training_domain"]) != (c, bool(o))]
    chk("site class and outside-domain flag equal m16_1_sites.geojson", not bad, bad)
    chk("timestamps on the 10 min grid", (tl["timestamp"].astype("int64") % (600 * 10 ** 9) == 0).all())
    if full:
        got = {"node_bins": len(tl.drop_duplicates(t)), "qc_node_bins": len(tl.drop_duplicates(["qc_thresholds"] + t)),
               "run_node_bins": len(tl.drop_duplicates(RUN_KEYS + t)), "site_rows": int(tl["site_id"].notna().sum()),
               "episodes": len(p["episodes"]), "milestones": len(p["milestones"]),
               "level_durations": len(p["durations"]), "truth": len(p["truth"])}
        for k, v in PACK_COUNTS.items():
            chk(f"count {k} = {v}", got[k] == v, got[k])
    failed = [r for r in rows if not r["pass"]]
    if failed:
        raise ValueError(f"m16_1 pack check failed, nothing loaded: {failed}")
    return rows


def utc(s) -> pd.Series:
    """Pack time strings to UTC timestamps (naive strings such as t_fs_utc are UTC)."""
    t = pd.to_datetime(s)
    return t.dt.tz_localize("UTC") if t.dt.tz is None else t.dt.tz_convert("UTC")


def normalize(p: dict) -> dict:
    tl = p["timeline"]
    units = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))["sensors"]
    order = [s for s in data.SCENARIOS if s in set(tl["scenario"])]
    out = {}
    sc = tl.drop_duplicates("scenario").set_index("scenario").loc[order, SCEN_COLS].reset_index()
    out["scenario"] = sc.rename(columns={"scenario": "scenario_id"})
    qcs = tl["qc_thresholds"].drop_duplicates().tolist()
    out["qc_config"] = pd.DataFrame({"qc_config_id": qcs,
                                     "source": [f"src/iot/quality/thresholds.py: {q}" for q in qcs]})
    run = tl.drop_duplicates(RUN_KEYS)[RUN_KEYS + ["stage"]].reset_index(drop=True)
    run.insert(0, "run_id", range(1, len(run) + 1))
    run_of = {tuple(k): i for i, *k in run[["run_id"] + RUN_KEYS].itertuples(index=False)}
    out["run"] = pd.DataFrame({"run_id": run["run_id"], "scenario_id": run["scenario"],
                               "qc_config_id": run["qc_thresholds"], "rule": run["rule"], "milestone": "m16_1",
                               "stage": run["stage"], "pack_manifest_sha256": p["manifest_sha256"],
                               "pack_git_commit": p["git_head"]})
    nodes = tl.drop_duplicates("node_id")[["node_id", "scenario", "provenance"]]
    out["node"] = nodes.rename(columns={"scenario": "scenario_id"}).reset_index(drop=True)
    used = set(tl.loc[tl["site_id"].notna(), "site_id"])
    feats = [f for f in p["sites"] if f["properties"]["site_id"] in used]
    out["site"] = pd.DataFrame([{"site_id": f["properties"]["site_id"], "scenario_id": f["properties"]["scenario"],
                                 "lon": f["geometry"]["coordinates"][0], "lat": f["geometry"]["coordinates"][1],
                                 "spatial_class": f["properties"]["spatial_class"],
                                 "class_code": f["properties"]["class_code"],
                                 "outside_training_domain": f["properties"]["outside_training_domain"],
                                 "raster_row": f["properties"]["row"], "raster_col": f["properties"]["col"],
                                 "distance_km": f["properties"]["distance_km"],
                                 "spatial_provenance": f["properties"]["spatial_provenance"]} for f in feats],
                               columns=["site_id", "scenario_id", "lon", "lat", "spatial_class", "class_code",
                                        "outside_training_domain", "raster_row", "raster_col", "distance_km",
                                        "spatial_provenance"])
    node_ids = set(nodes["node_id"])
    out["placement"] = pd.DataFrame([(nd, f["properties"]["site_id"], f["properties"]["scenario"]) for f in feats
                                     for nd in f["properties"]["node_ids"] if nd in node_ids],
                                    columns=["node_id", "site_id", "scenario_id"])
    out["sensor"] = pd.DataFrame([{"sensor_id": f"{nd}:{cs}", "node_id": nd, "channel": ch, "contract_sensor": cs,
                                   "depth_cm": dep, "unit": units[cs]["unit"]}
                                  for nd in nodes["node_id"] for ch, (cs, dep) in CHANNELS.items()])
    out["sensor"]["depth_cm"] = out["sensor"]["depth_cm"].astype("Int16")

    def sid(df, ch):
        return df["node_id"].astype(str) + ":" + CHANNELS[ch][0]

    nb = tl.drop_duplicates(["node_id", "timestamp"])
    out["reading"] = pd.concat([pd.DataFrame({"sensor_id": sid(nb, ch), "ts_utc": nb["timestamp"],
                                              "value": nb[f"value_{ch}"]}) for ch in CHANNELS], ignore_index=True)
    rn = nb[nb["rain_10min"].notna() | nb["rain_72h"].notna()]
    out["node_rain"] = pd.DataFrame({"node_id": rn["node_id"], "ts_utc": rn["timestamp"],
                                     "rain_10min": rn["rain_10min"], "rain_72h": rn["rain_72h"]})
    qb = tl.drop_duplicates(["qc_thresholds", "node_id", "timestamp"])
    out["qc_result"] = pd.concat([pd.DataFrame({"qc_config_id": qb["qc_thresholds"], "sensor_id": sid(qb, ch),
                                                "ts_utc": qb["timestamp"], "quality_flag": qb[f"quality_flag_{ch}"],
                                                "health": qb[f"health_{ch}"]}) for ch in CHANNELS], ignore_index=True)
    rid = [run_of[k] for k in zip(*(tl[c] for c in RUN_KEYS))]
    tl = tl.assign(run_id=rid)
    sb = tl.drop_duplicates(["run_id", "node_id", "timestamp"])
    ns = sb[["run_id", "scenario", "node_id", "timestamp"] + STATE_COLS]
    out["node_state"] = ns.rename(columns={"scenario": "scenario_id", "timestamp": "ts_utc", "ws_M": "ws_m"})
    sl = tl[tl["site_id"].notna()]
    out["site_level"] = pd.DataFrame({"run_id": sl["run_id"], "node_id": sl["node_id"], "site_id": sl["site_id"],
                                      "ts_utc": sl["timestamp"], "level": sl["level"]})
    scen_of = dict(zip(nodes["node_id"], nodes["scenario"]))

    e = p["episodes"]
    e = e[e["node_id"].isin(node_ids)].copy()
    e["run_id"] = [run_of.get((s, q, r)) for s, q, r in zip(e["scenario"], e["qc_thresholds"], e["rule"])]
    e = e[(e["kind"] != "ALARM") | e["run_id"].notna()]  # dev: alarm episodes of runs not loaded
    if (e["kind"] == "ALARM").any() and e.loc[e["kind"] == "ALARM", "run_id"].isna().any():
        raise ValueError("alarm episode without a run")
    out["episode"] = pd.DataFrame({"episode_id": e.index + 1, "run_id": e["run_id"].astype("Int16"),
                                   "scenario_id": e["node_id"].map(scen_of), "node_id": e["node_id"],
                                   "kind": e["kind"], "detector": e["detector"], "start_utc": utc(e["start_utc"]),
                                   "end_utc": utc(e["end_utc"]), "start_bin": e["start_bin"], "end_bin": e["end_bin"],
                                   "n_bins_on": e["n_bins_on"], "rule_note": e["rule_note"]})
    m = p["milestones"]
    m = m.assign(run_id=[run_of.get((s, q, r)) for s, q, r in zip(m["scenario"], m["qc_thresholds"], m["rule"])])
    m = m[m["run_id"].notna()]
    out["milestone"] = pd.DataFrame({"milestone_id": m.index + 1, "run_id": m["run_id"].astype("Int16"),
                                     "scenario_id": m["scenario"], "node_id": m["node_id"], "site_id": m["site_id"],
                                     "milestone_code": m["milestone"], "t_fs_utc": utc(m["t_fs_utc"]),
                                     "window_rule": m["window"], "bin": m["bin"],
                                     "bin_ts_utc": utc(m["bin_timestamp_utc"]), "lead_h": m["lead_h"],
                                     "value": m["value"], "health_ok_at_bin": m["health_ok_at_bin"]})
    t = p["truth"]
    t = t[t["node_id"].isin(node_ids)]
    out["model_truth"] = pd.DataFrame({"node_id": t["node_id"], "ts_utc": t["timestamp_utc"], "hour_k": t["hour_k"],
                                       "bin_end_of_hour": t["bin_end_of_hour"], "fs": t["fs"], "fs_lt_1": t["fs_lt_1"],
                                       "in_analysis_season": t["in_analysis_season"], "is_t_fs": t["is_t_fs"],
                                       "t_fs_utc": utc(t["t_fs_utc"]), "hydrus_run": t["run"], "config": t["config"],
                                       "provenance": t["provenance"], "source": t["source"]})
    return {k: out[k].reset_index(drop=True) for k in TABLES}


def model_frames():
    """m16_5 pack -> {model, model_score} frames (SHA256 checked by data.model_path), or None without the pack."""
    if not data.model_available():
        return None
    sc = pd.read_parquet(data.model_path("model_score.parquet"))
    card = json.loads(data.model_path("model_card.json").read_text(encoding="utf-8"))
    model = pd.DataFrame([{"model_id": card["model_id"], "milestone": card["milestone"], "name": card["name"],
                           "tau": card["tau"]["value"], "manifest_sha256": card["model_manifest"]["sha256"],
                           "features": json.dumps(card["features"]), "role": card["role"],
                           "output_type": card["output_type"], "input_provenance": card["input_provenance"]}])
    score = pd.DataFrame({"model_id": card["model_id"], "node_id": sc["node_id"], "ts_utc": sc["timestamp"],
                          "hour_k": sc["hour_k"], "p": sc["p"], "score": sc["score"], "alarm": sc["alarm"]})
    return {"model": model, "model_score": score}


def digest(conn, table) -> tuple:
    """(rows, order-free sum of hashtextextended over the row texts) of one table; conn is a SQLAlchemy connection."""
    from sqlalchemy import text
    q = f"SELECT count(*), coalesce(sum(hashtextextended(t::text, 0)), 0) FROM {table} t"
    return tuple(int(x) for x in conn.execute(text(q)).one())


def copy_frame(cur, table, df):
    cols = ", ".join(df.columns)
    with cur.copy(f"COPY {table} ({cols}) FROM STDIN WITH (FORMAT csv)") as cp:
        for i in range(0, len(df), CHUNK):  # float repr round-trips; NaN / <NA> -> empty unquoted field -> NULL
            cp.write(df.iloc[i:i + CHUNK].to_csv(index=False, header=False, lineterminator="\n"))


def load(eng=None, only=None) -> dict:
    """Verify, check, normalize and load in one transaction; return {table: rows} and the checks."""
    p = read_pack(only)
    checks = check_pack(p, full=only is None)
    frames = normalize(p)
    mf = model_frames() if only is None else None  # --dev loads MCC_S1 only: the model node is not there
    if mf is None:
        print("m16_5 pack absent, model tables empty" if only is None else "dev load: model tables empty")
    eng = eng or make_engine()
    with eng.begin() as conn:
        raw = conn.connection.driver_connection
        with raw.cursor() as cur:
            cur.execute(f"TRUNCATE {', '.join(TABLES + MODEL_TABLES)}")
            for t in TABLES:
                copy_frame(cur, t, frames[t])
            counts = {t: cur.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}
            bad = {t: (counts[t], len(frames[t])) for t in TABLES if counts[t] != len(frames[t])}
            if bad:
                raise RuntimeError(f"row counts after COPY differ from the frames (rolled back): {bad}")
            for t in MODEL_TABLES if mf else []:
                copy_frame(cur, t, mf[t])
            model_counts = {t: cur.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in MODEL_TABLES}
            if mf and model_counts != {t: len(mf[t]) for t in MODEL_TABLES}:
                raise RuntimeError(f"model tables after COPY: {model_counts} (rolled back)")
            cur.execute(f"REFRESH MATERIALIZED VIEW {MV}")  # m16_4 A1: stored join, never skipped
            n_mv = cur.execute(f"SELECT count(*) FROM {MV}").fetchone()[0]
            if n_mv != counts["node_state"]:
                raise RuntimeError(f"{MV} has {n_mv} rows, node_state {counts['node_state']} (rolled back)")
            cur.execute("ANALYZE")
    return {"counts": counts, "model_counts": model_counts, MV: n_mv, "checks": checks, "pack_dir": str(p["dir"]), "only": only}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", action="store_true", help=f"load only {DEV_ONLY}")
    a = ap.parse_args()
    r = load(only=DEV_ONLY if a.dev else None)
    print(f"load: {len(r['checks'])} pack checks PASS; rows {r['counts']}; model rows {r['model_counts']}; "
          f"{MV} refreshed, {r[MV]} rows")
