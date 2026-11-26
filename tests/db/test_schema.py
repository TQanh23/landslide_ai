"""m16_4: migrations, comments, and CHECK lists equal to their sources (so the schema cannot drift from the code)."""
import hashlib
import re

import pytest
import yaml
from sqlalchemy import text

from src.db import migrate as M
from src.fusion.warning.node_state import MISSING_ROW
from src.iot.health.node_health import HEALTH_STATES
from src.iot.quality.qc_checks import QC_STATES

pytestmark = pytest.mark.pg
ROOT = M.MIGRATIONS.parents[1]
WCFG = yaml.safe_load((ROOT / "config" / "warning_config.yaml").read_text(encoding="utf-8"))["warning_engine"]


def invariant4_labels():
    line = next(x for x in (ROOT / "CLAUDE.md").read_text(encoding="utf-8").splitlines() if "**Provenance tags.**" in x)
    return set(re.findall(r"`([A-Z_]+)`", line))


SOURCES = {
    "ck_node_provenance": invariant4_labels(),
    "ck_site_level_level": {lv["code"] for lv in WCFG["levels"]},
    "ck_node_state_temporal_class": set(WCFG["fusion_rules"]["temporal_classes"]),
    "ck_site_spatial_class": set(WCFG["fusion_rules"]["spatial_classes"]) - {"UNKNOWN"},
    "ck_qc_result_quality_flag": set(QC_STATES),
    "ck_qc_result_health": set(HEALTH_STATES) | {MISSING_ROW},
    "ck_run_rule": set(WCFG["fusion_rules"]["medium_by_rule"]),
    "ck_model_truth_provenance": {"SIMULATED"},
}


def check_values(conn, name):
    d = conn.execute(text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = :n"), {"n": name}).scalar_one()
    return set(re.findall(r"'([^']*)'::text", d))


def test_migrate_twice_applies_nothing_the_second_time(eng, loaded):
    assert M.migrate(eng) == []
    with eng.connect() as c:
        got = dict(c.execute(text("SELECT version, sha256 FROM schema_migrations")).fetchall())
    files = M.files()
    assert files
    assert len({f.name for f in files}) == len(files)
    assert set(got) == {f.name for f in files}  # every file applied, no extra record (m16_5 D15: no fixed list)
    assert got == {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}  # as migrate() hashes


def test_migrate_stops_when_an_applied_file_changed(eng, loaded, tmp_path, monkeypatch):
    for f in M.files():
        (tmp_path / f.name).write_bytes(f.read_bytes() + (b"\n-- edited\n" if f.name == "002_views.sql" else b""))
    monkeypatch.setattr(M, "MIGRATIONS", tmp_path)
    with pytest.raises(RuntimeError, match="002_views.sql was applied with SHA256"):
        M.migrate(eng)


@pytest.mark.parametrize("name", sorted(SOURCES))
def test_check_list_equals_its_source(eng, name):
    assert SOURCES[name], name
    with eng.connect() as c:
        assert check_values(c, name) == SOURCES[name]


def test_level_order_of_duration_view_is_warning_config(eng, loaded):
    with eng.connect() as c:
        got = [r[0] for r in c.execute(text("SELECT DISTINCT level, level_rank FROM v_level_durations ORDER BY level_rank"))]
    assert got == [lv["code"] for lv in WCFG["levels"]]


def test_every_table_and_column_has_a_comment(eng):
    q = """SELECT c.relname, a.attname, obj_description(c.oid, 'pg_class'), col_description(c.oid, a.attnum), c.relkind
           FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
           JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
           WHERE n.nspname = 'public' AND c.relkind IN ('r', 'v', 'm')"""
    with eng.connect() as c:
        rows = c.execute(text(q)).fetchall()
    assert rows
    assert not [(r[0]) for r in rows if not r[2]], "table, view or materialized view without COMMENT ON"
    assert not [(r[0], r[1]) for r in rows if r[4] == "r" and not r[3]], "column without COMMENT ON"
