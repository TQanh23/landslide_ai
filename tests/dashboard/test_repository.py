"""m16_4: the dashboard's table source is chosen by LEWS_DB_URL; without it the m16_2 parquet readers are used."""
import pandas as pd

from src.dashboard import data, repository as R


def test_parquet_without_url(monkeypatch):
    monkeypatch.delenv(R.ENV_URL, raising=False)
    assert type(R.get_repository()) is R.ParquetRepository and type(data.repo()) is R.ParquetRepository


def test_postgres_with_url(monkeypatch):
    monkeypatch.setenv(R.ENV_URL, "postgresql+psycopg://u:p@127.0.0.1:1/none")  # engine is lazy: no connection
    r = R.get_repository()
    assert type(r) is R.PostgresRepository and r.engine.url.database == "none"


def test_parquet_reader_is_the_m16_2_code(monkeypatch):
    monkeypatch.delenv(R.ENV_URL, raising=False)
    key = ("MCC_S1", "PLACEHOLDER_UNCALIBRATED", "wsr", "S1_9975")
    f = [(c, "==", v) for c, v in zip(("scenario", "qc_thresholds", "rule", "node_id"), key)]
    want = (pd.read_parquet(data.path("timeline.parquet"), filters=f)
            .sort_values(["site_id", "timestamp"], na_position="first").reset_index(drop=True))
    pd.testing.assert_frame_equal(R.ParquetRepository().timeline(*key), want, check_exact=True)
