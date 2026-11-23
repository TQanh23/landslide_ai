"""Apply db/migrations/NNN_*.sql in order and record them in schema_migrations(version, sha256, applied_at).

An applied file whose SHA256 has changed stops the run (m16_4 plan section 1). No Alembic.
Run from the repo root:  python -m src.db.migrate
"""
import hashlib
from pathlib import Path

from src.db.connection import engine as make_engine

MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
CREATE = """CREATE TABLE IF NOT EXISTS schema_migrations (
    version text PRIMARY KEY, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now());
COMMENT ON TABLE schema_migrations IS 'File migration đã áp (db/migrations), với SHA256 lúc áp.';
COMMENT ON COLUMN schema_migrations.version IS 'Tên file migration.';
COMMENT ON COLUMN schema_migrations.sha256 IS 'SHA256 của file lúc áp; file đổi sau khi áp thì migrate dừng.';
COMMENT ON COLUMN schema_migrations.applied_at IS 'Thời điểm áp (UTC).'"""


def files() -> list:
    return sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))


def migrate(eng=None) -> list:
    """Apply the pending files; return the versions applied in this call (empty when up to date)."""
    eng = eng or make_engine()
    applied = []
    with eng.begin() as conn:
        raw = conn.connection.driver_connection  # psycopg: multi-statement files without parameters
        raw.execute(CREATE)
        done = dict(raw.execute("SELECT version, sha256 FROM schema_migrations").fetchall())
        for f in files():
            sql = f.read_bytes()
            sha = hashlib.sha256(sql).hexdigest()
            if f.name in done:
                if done[f.name] != sha:
                    raise RuntimeError(f"{f.name} was applied with SHA256 {done[f.name]}, the file now has {sha}; "
                                       "write a new migration instead of editing an applied one")
                continue
            raw.execute(sql.decode("utf-8"))
            raw.execute("INSERT INTO schema_migrations (version, sha256) VALUES (%s, %s)", (f.name, sha))
            applied.append(f.name)
    return applied


if __name__ == "__main__":
    got = migrate()
    print(f"migrate: applied {got}" if got else "migrate: up to date")
