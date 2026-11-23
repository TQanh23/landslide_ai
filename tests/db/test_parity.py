"""m16_4 gate G2: PostgresRepository returns exactly what ParquetRepository returns (columns, row order, dtypes,
NaN-aware values) for every (scenario, QC, rule, node) of the pack, and the other table readers."""
import pandas as pd
import pytest
from sqlalchemy import text

from src.dashboard import data
from src.dashboard.repository import ParquetRepository, PostgresRepository

pytestmark = pytest.mark.pg
PQ = ParquetRepository()


def combos():
    o = PQ.options()
    return [(s, q, r, n) for s in data.SCENARIOS for q in o[s]["qc"] for r in o[s]["rules"] for n in o[s]["nodes"]]


@pytest.fixture(scope="module")
def pg(loaded):
    return PostgresRepository()


def test_twenty_combinations():
    assert len(combos()) == 20


@pytest.mark.parametrize("combo", combos(), ids="/".join)
def test_g2_timeline(pg, combo):
    pd.testing.assert_frame_equal(pg.timeline(*combo), PQ.timeline(*combo), check_exact=True)


@pytest.mark.parametrize("reader", ["truth", "milestones", "durations"])
def test_g2_tables(pg, reader):
    pd.testing.assert_frame_equal(getattr(pg, reader)(), getattr(PQ, reader)(), check_exact=True)


def test_g2_options(pg):
    assert pg.options() == PQ.options()


@pytest.mark.parametrize("scenario", data.SCENARIOS)
def test_g2_sites(pg, scenario):
    assert pg.sites(scenario) == PQ.sites(scenario)


def test_g2_level_duration_view_equals_csv(pg):
    csv = PQ.durations()
    with pg.engine.connect() as c:
        v = pd.read_sql(text("SELECT * FROM v_level_durations"), c)
    v = v[list(csv.columns)].astype(csv.dtypes.to_dict())
    keys = ["scenario", "qc_thresholds", "rule", "node_id", "site_id", "level"]
    pd.testing.assert_frame_equal(v.sort_values(keys).reset_index(drop=True),
                                  csv.sort_values(keys).reset_index(drop=True), check_exact=True)
