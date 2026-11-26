"""m16_4 gates G1 (row counts), G3 (constraints, read-only dashboard) and the twice-load check."""
import pytest
from sqlalchemy import exc, text

from src.dashboard.repository import PostgresRepository
from src.db import load as L
from src.db.load import digest

pytestmark = pytest.mark.pg

BAD = {  # name -> ([statement], SQLSTATE expected), each in a rolled-back transaction
    "unknown provenance": (["INSERT INTO node VALUES ('X_NODE', 'MCC_S1', 'LAB_SENSOR')"], "23514"),
    # CHECK runs before the unique index and FK checks, so a copy of an existing row tests the CHECK alone
    "unknown level": (["INSERT INTO site_level SELECT run_id, node_id, site_id, ts_utc, 'RED' FROM site_level LIMIT 1"],
                      "23514"),
    "bin off the 10 min grid": (["INSERT INTO reading SELECT sensor_id, '2017-08-02 00:05:00+00', 1 FROM sensor LIMIT 1"],
                                "23514"),
    "node that does not exist": (["INSERT INTO node_rain VALUES ('NO_SUCH_NODE', '2017-08-02 00:00:00+00', 0, 0)"],
                                 "23503"),
    "node and site of two scenarios": (["INSERT INTO placement VALUES ('Node1', 'SITE_HIGH', 'MCC_S1')"], "23503"),
    "truth not SIMULATED": (["INSERT INTO model_truth SELECT node_id, '2017-01-01 00:00:00+00', 0, 0, 1, false, false, "
                             "false, '2017-01-01 00:00:00+00', 'r', '{}', 'SIMULATED_SENSOR', 's' FROM node LIMIT 1"],
                            "23514"),
}


def test_g1_row_counts_equal_the_plan(eng, loaded):
    assert loaded["counts"] == L.PLAN_ROWS
    with eng.connect() as c:
        assert {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar_one() for t in L.TABLES} == L.PLAN_ROWS
        assert c.execute(text("SELECT count(*) FROM v_node_timeline")).scalar_one() == L.PLAN_TIMELINE_ROWS


def test_load_twice_gives_the_same_content(eng, loaded):
    with eng.connect() as c:
        before = {t: digest(c, t) for t in L.TABLES + [L.MV]}
    again = L.load(eng)
    with eng.connect() as c:
        after = {t: digest(c, t) for t in L.TABLES + [L.MV]}
    assert again["counts"] == loaded["counts"] and after == before


def test_g3_every_constraint_validated(eng, loaded):
    with eng.connect() as c:
        bad = c.execute(text("SELECT conname FROM pg_constraint WHERE connamespace = 'public'::regnamespace "
                             "AND NOT convalidated")).fetchall()
    assert bad == []


@pytest.mark.parametrize("case", sorted(BAD))
def test_g3_bad_row_is_rejected(eng, loaded, case):
    stmts, state = BAD[case]
    with eng.connect() as c:
        tr = c.begin()
        try:
            with pytest.raises(exc.IntegrityError) as e:
                c.execute(text(stmts[-1]))
            assert e.value.orig.sqlstate == state
        finally:
            tr.rollback()


def test_g3_dashboard_connection_is_read_only(loaded):
    repo = PostgresRepository()
    with repo.engine.connect() as c:
        assert c.execute(text("SHOW default_transaction_read_only")).scalar_one() == "on"
        with pytest.raises(exc.DBAPIError) as e:
            c.execute(text("INSERT INTO qc_config VALUES ('X_QC', 'test')"))
        assert e.value.orig.sqlstate == "25006"  # read_only_sql_transaction
