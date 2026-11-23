"""m16_4 PostgreSQL tests: one migrate + full load per session on the database of LEWS_DB_URL."""
import pytest

from src.db import load as L
from src.db.connection import engine
from src.db.migrate import migrate


@pytest.fixture(scope="session")
def eng():
    e = engine()
    yield e
    e.dispose()


@pytest.fixture(scope="session")
def loaded(eng):
    migrate(eng)
    return L.load(eng)

