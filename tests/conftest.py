import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "tests" / "iot"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def pytest_configure(config):
    config.addinivalue_line("markers", "pg: needs the m16_4 PostgreSQL database (LEWS_DB_URL); skipped without it")


def pytest_collection_modifyitems(config, items):
    if os.environ.get("LEWS_DB_URL"):
        return
    skip = pytest.mark.skip(reason="LEWS_DB_URL is not set (m16_4 PostgreSQL tests)")
    for item in items:
        if "pg" in item.keywords:
            item.add_marker(skip)
