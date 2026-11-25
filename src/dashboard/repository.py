"""Where the dashboard's tables come from (m16_4 plan section 3): the m16_1 parquet pack or its PostgreSQL copy.

ParquetRepository is the m16_2 reading code, unchanged. PostgresRepository reads the m16_4 views and tables with
SQLAlchemy Core over a read-only connection and returns the same frames (column names, order, row order, dtypes;
NULL -> NaN or <NA> as the pack). get_repository() picks PostgreSQL when LEWS_DB_URL is set, else parquet.
Neither computes a detector, level or threshold.
"""
import json
import os
from functools import lru_cache

import pandas as pd

from src.dashboard import data

ENV_URL = "LEWS_DB_URL"


def options_from(t: pd.DataFrame) -> dict:
    """{scenario: qc, rules, nodes, t_range} from (scenario, qc_thresholds, rule, node_id, t_min, t_max) rows."""
    out = {}
    for s in data.SCENARIOS:
        g = t[t["scenario"] == s]
        out[s] = {"qc": sorted(g["qc_thresholds"].unique(), key=lambda q: q != data.QC_DEFAULT),
                  "rules": sorted(g["rule"].unique(), key=lambda r: r != data.RULE_DEFAULT),
                  "nodes": sorted(g["node_id"].unique()),
                  "t_range": {n: (pd.Timestamp(gg["t_min"].min()), pd.Timestamp(gg["t_max"].max()))
                              for n, gg in g.groupby("node_id")}}
    return out


class Repository:
    """The table readers the pages use; static files (map, bounds, config, reports) stay in data.py."""

    def options(self) -> dict:
        raise NotImplementedError

    def timeline(self, scenario: str, qc: str, rule: str, node: str) -> pd.DataFrame:
        raise NotImplementedError

    def sites(self, scenario: str) -> list:
        raise NotImplementedError

    def truth(self) -> pd.DataFrame:
        raise NotImplementedError

    def milestones(self) -> pd.DataFrame:
        raise NotImplementedError

    def durations(self) -> pd.DataFrame:
        raise NotImplementedError

    def model_scores(self, scenario: str, node: str) -> pd.DataFrame:
        """m16_5: HGB shadow rows of one node (data.MODEL_COLUMNS), sorted by time."""
        raise NotImplementedError


class ParquetRepository(Repository):
    """The m16_1 pack files (SHA256 checked by data.path)."""

    def options(self):
        import pyarrow.parquet as pq
        keys = ["scenario", "qc_thresholds", "rule", "node_id"]
        t = (pq.read_table(data.path("timeline.parquet"), columns=keys + ["timestamp"])
             .group_by(keys).aggregate([("timestamp", "min"), ("timestamp", "max")]).to_pandas())
        return options_from(t.rename(columns={"timestamp_min": "t_min", "timestamp_max": "t_max"}))

    def timeline(self, scenario, qc, rule, node):
        f = [("scenario", "==", scenario), ("qc_thresholds", "==", qc), ("rule", "==", rule), ("node_id", "==", node)]
        df = pd.read_parquet(data.path("timeline.parquet"), filters=f)
        return df.sort_values(["site_id", "timestamp"], na_position="first").reset_index(drop=True)

    def sites(self, scenario):
        g = json.loads(data.path("sites.geojson").read_text(encoding="utf-8"))
        return [f for f in g["features"] if f["properties"]["scenario"] == scenario]

    def truth(self):
        return pd.read_parquet(data.path("truth.parquet"))

    def milestones(self):
        return pd.read_csv(data.path("milestones.csv"), float_precision="round_trip")

    def durations(self):
        return pd.read_csv(data.path("level_durations.csv"), float_precision="round_trip")

    def model_scores(self, scenario, node):
        f = [("scenario", "==", scenario), ("node_id", "==", node)]
        df = pd.read_parquet(data.model_path("model_score.parquet"), filters=f)
        return df.sort_values("timestamp").reset_index(drop=True)


TL_BOOL = ("outside_training_domain", "w1_alarm", "w3_alarm", "wsr_alarm", "rain_ok", "health_ok")
TL_FLOAT = ("value_20", "value_40", "value_60", "value_tilt", "rain_10min", "rain_72h", "ws_xt60", "ws_M", "ws_score",
            "w1_score", "w3_score", "wsr_score")
SQL_OPTIONS = """SELECT r.scenario_id AS scenario, r.qc_config_id AS qc_thresholds, r.rule, ns.node_id,
       min(ns.ts_utc) AS t_min, max(ns.ts_utc) AS t_max
FROM node_state ns JOIN run r ON r.run_id = ns.run_id
GROUP BY r.scenario_id, r.qc_config_id, r.rule, ns.node_id"""
TL_COLUMNS = ("scenario", "qc_thresholds", "rule", "node_id", "site_id", "spatial_class", "outside_training_domain",
              "timestamp", "value_20", "value_40", "value_60", "value_tilt", "rain_10min", "rain_72h",
              "quality_flag_20", "quality_flag_40", "quality_flag_60", "quality_flag_tilt", "health_20", "health_40",
              "health_60", "health_tilt", "ws_xt60", "ws_M", "ws_score", "w1_score", "w1_alarm", "w3_score", "w3_alarm",
              "wsr_score", "wsr_alarm", "rain_ok", "health_ok", "temporal_class", "level", "provenance", "transmission",
              "rain_provenance", "rain_source", "spatial_provenance", "source_scenario", "stage")  # the pack's 42
TL_SITE = ("site_id", "spatial_class", "outside_training_domain", "level", "spatial_provenance")
TL_TYPES = {c: "boolean" if c in TL_BOOL else "float64" if c in TL_FLOAT else "string" for c in TL_COLUMNS}
TL_TYPES["timestamp"] = "datetime64[ns, UTC]"


def pa_type(col):
    import pyarrow as pa
    return pa.bool_() if col in TL_BOOL else pa.float64() if col in TL_FLOAT else pa.string()  # time: text, below
SQL_SITES = """SELECT si.site_id, si.scenario_id, si.lon, si.lat, si.spatial_class, si.class_code,
       si.outside_training_domain, si.raster_row, si.raster_col, si.distance_km, si.spatial_provenance,
       array_agg(p.node_id ORDER BY p.node_id COLLATE "C") AS node_ids,
       CASE WHEN count(DISTINCT n.provenance) = 1 THEN min(n.provenance) END AS node_provenance
FROM site si JOIN placement p ON p.site_id = si.site_id JOIN node n ON n.node_id = p.node_id
WHERE si.scenario_id = :scenario GROUP BY si.site_id ORDER BY si.class_code"""
SQL_TRUTH = """SELECT ts_utc AS timestamp_utc, hour_k, bin_end_of_hour, fs, fs_lt_1, in_analysis_season, is_t_fs,
       t_fs_utc, node_id, hydrus_run AS run, config, provenance, source
FROM model_truth ORDER BY node_id COLLATE "C", ts_utc"""
SQL_MILESTONES = """SELECT r.scenario_id AS scenario, m.node_id, r.qc_config_id AS qc_thresholds, r.rule, m.t_fs_utc,
       m.window_rule AS "window", m.milestone_code AS milestone, m.site_id, si.spatial_class, m.bin,
       m.bin_ts_utc AS bin_timestamp_utc, m.lead_h, m.value, m.health_ok_at_bin
FROM milestone m JOIN run r ON r.run_id = m.run_id LEFT JOIN site si ON si.site_id = m.site_id
ORDER BY m.milestone_id"""
SQL_MODEL_SCORES = """SELECT n.scenario_id AS scenario, s.node_id, s.ts_utc AS "timestamp", s.hour_k, m.name AS model, m.tau,
       s.p, s.score, s.alarm, m.output_type, m.input_provenance, m.role
FROM model_score s JOIN model m ON m.model_id = s.model_id JOIN node n ON n.node_id = s.node_id
WHERE n.scenario_id = :scenario AND s.node_id = :node ORDER BY s.ts_utc"""
MODEL_TYPES = {"scenario": "str", "node_id": "str", "timestamp": "datetime64[ns, UTC]", "hour_k": "int64", "model": "str",
               "tau": "float64", "p": "float64", "score": "float64", "alarm": "bool", "output_type": "str",
               "input_provenance": "str", "role": "str"}
SQL_DURATIONS = """SELECT site_id, spatial_class, node_id, level, n_bins, hours, share, n_bins_total, rule, scenario,
       qc_thresholds
FROM v_level_durations
ORDER BY run_id, node_id = 'ALL', site_id COLLATE "C", node_id COLLATE "C", level_rank"""


class PostgresRepository(Repository):
    """The m16_4 database (read-only connection: default_transaction_read_only = on)."""

    def __init__(self, url: str = None):
        from src.db.connection import engine
        self.engine = engine(url, read_only=True)

    def query(self, sql: str, **params) -> pd.DataFrame:
        from sqlalchemy import text
        with self.engine.connect() as conn:
            res = conn.execute(text(sql), params)
            return pd.DataFrame(res.fetchall(), columns=list(res.keys()))

    def options(self):
        return options_from(self.query(SQL_OPTIONS))

    def copy_csv(self, query, *params):
        """COPY (query) TO STDOUT as CSV, parsed by pyarrow; params are quoted by psycopg (COPY takes no binds).
        Row-by-row fetch of a TT_2017 slice (92 448 x 42 values) takes about 4 s; this path about 1 s (m16_4 D14)."""
        import io
        import pyarrow.csv as pacsv
        from psycopg import sql
        buf = io.BytesIO()
        with self.engine.connect() as conn:
            raw = conn.connection.driver_connection
            q = sql.SQL("COPY (" + query + ") TO STDOUT WITH (FORMAT csv, HEADER)").format(*map(sql.Literal, params))
            with raw.cursor() as cur, cur.copy(q) as cp:
                for b in cp:
                    buf.write(b)
        head = buf.getvalue().split(b"\n", 1)[0].decode().split(",")
        types = {c: pa_type(c) for c in head}
        opts = pacsv.ConvertOptions(column_types=types, true_values=["t"], false_values=["f"], null_values=[""],
                                    strings_can_be_null=True)
        return pacsv.read_csv(io.BytesIO(buf.getvalue()), convert_options=opts).to_pandas()

    def timeline(self, scenario, qc, rule, node):
        """v_node_timeline rows of one slice. The node columns are equal at every site of a node (load.py checks it,
        G2 compares every cell), so they are read once from mv_node_part (the stored node part of v_node_timeline,
        m16_4 A1; index on the slice key) and repeated for each site; the level rows come from site_level, the site
        columns from site."""
        key = (scenario, qc, rule, node)
        where = "scenario = {} AND qc_thresholds = {} AND rule = {} AND node_id = {}"
        sites = self.query('SELECT site_id FROM placement WHERE node_id = :node ORDER BY site_id COLLATE "C"',
                           node=node)["site_id"].tolist()
        node_cols = ", ".join(f'"{c}"' for c in TL_COLUMNS if c not in TL_SITE)
        nd = self.copy_csv(f'SELECT {node_cols} FROM mv_node_part WHERE {where} ORDER BY "timestamp"', *key)
        if not sites:  # PUKRONGTA: one row per bin, no site; the site columns as v_node_timeline gives them
            df = nd.assign(site_id=None, spatial_class="NONE", outside_training_domain=None, level=None,
                           spatial_provenance=None)[list(TL_COLUMNS)]
        else:
            lv = self.copy_csv('SELECT sl.site_id, sl.ts_utc AS "timestamp", sl.level FROM site_level sl '
                               'JOIN run r ON r.run_id = sl.run_id WHERE r.scenario_id = {} AND r.qc_config_id = {} '
                               'AND r.rule = {} AND sl.node_id = {} ORDER BY sl.site_id COLLATE "C", sl.ts_utc', *key)
            si = self.query("SELECT site_id, spatial_class, outside_training_domain, spatial_provenance FROM site "
                            "WHERE site_id = ANY(:s)", s=sites)
            df = lv.merge(nd, on="timestamp", how="left", validate="many_to_one").merge(
                si, on="site_id", how="left", validate="many_to_one")
            df = df[list(TL_COLUMNS)]
        df["timestamp"] = pd.to_datetime(df["timestamp"].str.slice(0, 19), format="%Y-%m-%d %H:%M:%S")
        df["timestamp"] = df["timestamp"].dt.tz_localize("UTC")
        return df.astype(TL_TYPES)

    def sites(self, scenario):
        out = []
        for r in self.query(SQL_SITES, scenario=scenario).itertuples(index=False):
            props = {"scenario": r.scenario_id, "site_id": r.site_id, "spatial_class": r.spatial_class,
                     "class_code": int(r.class_code), "outside_training_domain": bool(r.outside_training_domain),
                     "row": int(r.raster_row), "col": int(r.raster_col), "distance_km": float(r.distance_km),
                     "node_ids": list(r.node_ids), "node_provenance": r.node_provenance,
                     "spatial_provenance": r.spatial_provenance}
            out.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(r.lon), float(r.lat)]},
                        "properties": props})
        return out

    def truth(self):
        df = self.query(SQL_TRUTH)
        df["t_fs_utc"] = df["t_fs_utc"].map(lambda t: pd.Timestamp(t).strftime("%Y-%m-%d %H:%M:%S"))
        return df.astype({"timestamp_utc": "datetime64[us, UTC]", "hour_k": "int64", "bin_end_of_hour": "int64",
                          "fs": "float64", "fs_lt_1": "bool", "in_analysis_season": "bool", "is_t_fs": "bool",
                          **{c: "str" for c in ("t_fs_utc", "node_id", "run", "config", "provenance", "source")}})

    def milestones(self):
        df = self.query(SQL_MILESTONES)
        df["t_fs_utc"] = df["t_fs_utc"].map(lambda t: pd.Timestamp(t).strftime("%Y-%m-%d %H:%M:%S"))
        df["bin_timestamp_utc"] = df["bin_timestamp_utc"].map(lambda t: str(pd.Timestamp(t)))
        return df.astype({"bin": "int64", "lead_h": "float64", "health_ok_at_bin": "bool",
                          **{c: "str" for c in ("scenario", "node_id", "qc_thresholds", "rule", "t_fs_utc", "window",
                                                "milestone", "site_id", "spatial_class", "bin_timestamp_utc",
                                                "value")}})

    def durations(self):
        df = self.query(SQL_DURATIONS)
        return df.astype({"n_bins": "int64", "hours": "float64", "share": "float64", "n_bins_total": "int64",
                          **{c: "str" for c in ("site_id", "spatial_class", "node_id", "level", "rule", "scenario",
                                                "qc_thresholds")}})

    def model_scores(self, scenario, node):
        """m16_5 table model_score (004_model_score.sql); NULL p / score -> NaN as the parquet."""
        df = self.query(SQL_MODEL_SCORES, scenario=scenario, node=node)
        if df.empty:
            return pd.DataFrame({c: pd.Series(dtype=t) for c, t in MODEL_TYPES.items()})
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        return df.astype(MODEL_TYPES)


@lru_cache(maxsize=None)
def _repo(url):
    return PostgresRepository(url) if url else ParquetRepository()


def get_repository() -> Repository:
    """PostgresRepository when LEWS_DB_URL is set, else ParquetRepository (the m16_2 behaviour)."""
    return _repo(os.environ.get(ENV_URL) or None)
