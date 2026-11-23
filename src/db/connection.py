"""SQLAlchemy engine from LEWS_DB_URL (m16_4 plan section 1). Sessions run in UTC; read_only=True sets
default_transaction_read_only = on, so the dashboard cannot write."""
import os

from sqlalchemy import create_engine

ENV_URL = "LEWS_DB_URL"


def db_url(url: str = None) -> str:
    url = url or os.environ.get(ENV_URL)
    if not url:
        raise RuntimeError(f"{ENV_URL} is not set (see .env.example)")
    return url


def engine(url: str = None, read_only: bool = False):
    opts = "-c TimeZone=UTC" + (" -c default_transaction_read_only=on" if read_only else "")
    return create_engine(db_url(url), connect_args={"options": opts}, pool_pre_ping=True)
