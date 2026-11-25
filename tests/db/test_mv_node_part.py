"""m16_4 A1 (artifacts/decisions/m16_4_plan_amendment_A1.md section 3): mv_node_part is refreshed by every load,
equals the node part of v_node_timeline (EXCEPT both ways), and the dashboard connection cannot refresh it."""
import pytest
from sqlalchemy import exc, text

from src.dashboard.repository import TL_COLUMNS, TL_SITE, PostgresRepository
from src.db import load as L

pytestmark = pytest.mark.pg
NODE_COLS = ", ".join(f'"{c}"' for c in TL_COLUMNS if c not in TL_SITE)
SQL_MV_MINUS_VIEW = f"SELECT count(*) FROM (SELECT {NODE_COLS} FROM mv_node_part EXCEPT " \
                    f"SELECT DISTINCT {NODE_COLS} FROM v_node_timeline) t"
SQL_VIEW_MINUS_MV = f"SELECT count(*) FROM (SELECT DISTINCT {NODE_COLS} FROM v_node_timeline EXCEPT " \
                    f"SELECT {NODE_COLS} FROM mv_node_part) t"
SQL_VIEW_DISTINCT = f"SELECT count(*) FROM (SELECT DISTINCT {NODE_COLS} FROM v_node_timeline) t"
# SHA256 of the LF files m16_4 applied on 23/11 (schema_migrations of the m16_4 lews database)
M16_4_SHA = {"001_init.sql": "1d590b27e8e024299c4b719acfc2d78bfe37c80c57b18e38fb71529a417bb306",
             "002_views.sql": "ec383f91604df1d4d84175f6e9cc1a94726f4f2a537db2d7a49c0427284d8ada"}


def test_001_002_applied_with_the_m16_4_sha256(eng, loaded):
    with eng.connect() as c:
        got = dict(c.execute(text("SELECT version, sha256 FROM schema_migrations")).fetchall())
    assert {k: got.get(k) for k in M16_4_SHA} == M16_4_SHA


def test_mv_refreshed_by_load(eng, loaded):
    assert loaded[L.MV] == loaded["counts"]["node_state"] == L.PLAN_ROWS["node_state"]
    with eng.connect() as c:
        assert c.execute(text("SELECT ispopulated FROM pg_matviews WHERE matviewname = 'mv_node_part'")).scalar_one()
        assert c.execute(text("SELECT count(*) FROM mv_node_part")).scalar_one() == L.PLAN_ROWS["node_state"]


def test_mv_equals_node_part_of_view(eng, loaded):
    with eng.connect() as c:
        assert c.execute(text(SQL_MV_MINUS_VIEW)).scalar_one() == 0
        assert c.execute(text(SQL_VIEW_MINUS_MV)).scalar_one() == 0
        assert c.execute(text(SQL_VIEW_DISTINCT)).scalar_one() == L.PLAN_ROWS["node_state"]


def test_dashboard_connection_cannot_refresh(loaded):
    repo = PostgresRepository()
    with repo.engine.connect() as c:
        with pytest.raises(exc.DBAPIError) as e:
            c.execute(text("REFRESH MATERIALIZED VIEW mv_node_part"))
        assert e.value.orig.sqlstate == "25006"  # read_only_sql_transaction
    repo.engine.dispose()
