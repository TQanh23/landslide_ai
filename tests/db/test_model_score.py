"""m16_5 gate G6 (local part): 004_model_score.sql, the m16_5 rows, parquet = PostgreSQL, rejected rows, and the
m16_4 A1 counts unchanged (artifacts/decisions/m16_5_plan.md section 4, deviations D1, D2)."""
import re

import pandas as pd
import pytest
from sqlalchemy import exc, text

from src.dashboard import data
from src.dashboard.repository import ParquetRepository, PostgresRepository
from src.db import load as L
from src.db import migrate as M

pytestmark = [pytest.mark.pg, pytest.mark.skipif(not data.model_available(), reason="m16_5 pack not mirrored yet")]
NODE = ("TT_2017", "HYD_TT_2017_k0")
BAD = {  # name -> statement, SQLSTATE (each in a rolled-back transaction)
    "role other than SHADOW": ("INSERT INTO model SELECT 'X', milestone, name, tau, manifest_sha256, features, 'MAIN', "
                               "output_type, input_provenance FROM model LIMIT 1", "23514"),
    "p above 1": ("INSERT INTO model_score SELECT model_id, node_id, ts_utc + interval '1 day' * 1000, hour_k, 1.5, "
                  "0.5, alarm FROM model_score LIMIT 1", "23514"),
    "p below 0": ("INSERT INTO model_score SELECT model_id, node_id, ts_utc + interval '1 day' * 1000, hour_k, -0.1, "
                  "-0.1, alarm FROM model_score LIMIT 1", "23514"),
    "bin off the 10 min grid": ("INSERT INTO model_score SELECT model_id, node_id, ts_utc + interval '5 minutes', "
                                "hour_k, p, score, alarm FROM model_score LIMIT 1", "23514"),
    "node that does not exist": ("INSERT INTO model_score SELECT model_id, 'NO_SUCH_NODE', ts_utc, hour_k, p, score, "
                                 "alarm FROM model_score LIMIT 1", "23503"),
}


def test_004_applied_twice_without_error(eng, loaded):
    assert M.migrate(eng) == []
    with eng.connect() as c:
        got = {r[0] for r in c.execute(text("SELECT version FROM schema_migrations"))}
    assert "004_model_score.sql" in got


def test_model_rows(eng, loaded):
    assert loaded["model_counts"] == L.MODEL_ROWS
    with eng.connect() as c:
        assert {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar_one() for t in L.MODEL_TABLES} == L.MODEL_ROWS


def test_postgres_model_scores_equal_parquet(loaded):
    pg = PostgresRepository()
    a, b = pg.model_scores(*NODE), ParquetRepository().model_scores(*NODE)
    pg.engine.dispose()
    assert len(b) == L.MODEL_ROWS["model_score"]
    pd.testing.assert_frame_equal(a, b, check_exact=True)  # NaN equal to NaN


@pytest.mark.parametrize("case", sorted(BAD))
def test_bad_row_is_rejected(eng, loaded, case):
    stmt, state = BAD[case]
    with eng.connect() as c:
        tr = c.begin()
        try:
            with pytest.raises(exc.IntegrityError) as e:
                c.execute(text(stmt))
            assert e.value.orig.sqlstate == state
        finally:
            tr.rollback()


def test_m16_4_a1_counts_unchanged(eng, loaded):
    with eng.connect() as c:
        assert c.execute(text(f"SELECT count(*) FROM {L.MV}")).scalar_one() == L.PLAN_ROWS["node_state"] == 243478
        assert c.execute(text("SELECT count(*) FROM v_node_timeline")).scalar_one() == L.PLAN_TIMELINE_ROWS == 697366


def test_no_view_joins_model_score(eng, loaded):
    with eng.connect() as c:
        defs = [r[0] for r in c.execute(text("SELECT definition FROM pg_views WHERE schemaname = 'public' UNION ALL "
                                             "SELECT definition FROM pg_matviews WHERE schemaname = 'public'"))]
    assert defs and not [d for d in defs if re.search(r"\bmodel(_score)?\b", d)]  # model_truth is m16_4's
