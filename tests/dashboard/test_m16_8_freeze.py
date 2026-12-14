"""m16_8 (plan section 5): pure helpers of the freeze evidence script; no Streamlit, no database."""
import importlib.util
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "..", "experiments", "dashboard", "m16", "run_m16_8_freeze.py")


@pytest.fixture(scope="module")
def F():
    spec = importlib.util.spec_from_file_location("run_m16_8_freeze", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rows_for(mode, ai, times):
    """times: {page: [s round1, s round2, ...]} -> page_timing rows (plus one untimed page)."""
    out = []
    for page, ts in times.items():
        for k, t in enumerate(ts, 1):
            out.append({"mode": mode, "ai": ai, "round": k, "page": page, "seconds_to_chart": t})
    out.append({"mode": mode, "ai": ai, "round": 1, "page": "cold_start", "seconds_to_chart": 99.0})
    return out


FAST = {"map": [2.0, 2.5, 3.0], "node": [3.0, 3.1, 9.0], "replay": [1.0, 1.0, 1.0], "about": [0.5, 0.6, 0.7]}


def test_page_summary_median_and_max_timed_pages_only(F):
    s = F.page_summary(rows_for("parquet", 0, FAST))
    assert {r["page"] for r in s} == set(F.TIMED_PAGES)
    node = next(r for r in s if r["page"] == "node")
    assert (node["n_rounds"], node["median_s"], node["max_s"]) == (3, 3.1, 9.0)


def test_page_label_within(F):
    s = F.page_summary(rows_for("parquet", 0, FAST) + rows_for("postgresql", 0, FAST)
                       + rows_for("postgresql", 1, {"node": [20.0, 20.0, 20.0]}))
    assert F.page_label(s) == ("PAGE_TIME_WITHIN_5S", [])  # switch on is reported apart, not in the label


def test_page_label_over_uses_median(F):
    slow = dict(FAST, replay=[5.2, 5.3, 4.0])
    lab, detail = F.page_label(F.page_summary(rows_for("parquet", 0, FAST) + rows_for("postgresql", 0, slow)))
    assert lab == "PAGE_TIME_OVER_5S" and detail == ["postgresql:replay 5.2 s"]


def test_page_label_partial_when_one_mode_missing(F):
    assert F.page_label(F.page_summary(rows_for("parquet", 0, FAST))) == ("PAGE_TIME_PARTIAL", ["postgresql"])


def test_pytest_row_counts(F):
    cases = [{"classname": "tests.db.a", "name": "t1", "pass": True, "skipped": False},
             {"classname": "tests.db.a", "name": "t2", "pass": True, "skipped": True},
             {"classname": "tests.db.b", "name": "t3", "pass": False, "skipped": False}]
    r = F.pytest_row("parquet", "db", cases, [{"completed": False}, {"completed": True}])
    assert (r["completed"], r["attempts"], r["n_tests"], r["n_pass"], r["n_skipped"], r["n_failed"]) == \
        (True, 2, 3, 1, 1, 1)
    assert r["failed"] == "tests.db.b::t3"


def test_overall_label(F):
    assert F.overall_label([{"gate_id": "G1", "status": "PASS"}]) == ("FREEZE_EVIDENCE_COMPLETE", [])
    assert F.overall_label([{"gate_id": "G1", "status": "PASS"}, {"gate_id": "G3", "status": "FAIL"}]) == \
        ("FREEZE_EVIDENCE_INCOMPLETE", ["G3"])


def test_src_line_counts(F, tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.py").write_text("x = 1\n\n\ny = 2\n", encoding="utf-8")
    (tmp_path / "a" / "notes.txt").write_text("ignored\n", encoding="utf-8")
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "sub").mkdir()
    (tmp_path / "b" / "sub" / "z.py").write_text("z = 3\n", encoding="utf-8")
    (tmp_path / "__init__.py").write_text("\n", encoding="utf-8")
    rows = {r["package"]: r for r in F.src_line_counts(str(tmp_path), ("a", "b"))}
    assert rows["a"]["nonblank_lines"] == 2 and rows["b"]["nonblank_lines"] == 1
    assert rows["(top level)"]["py_files"] == 1 and rows["(top level)"]["nonblank_lines"] == 0
    assert rows["TOTAL"]["py_files"] == 3 and rows["TOTAL"]["nonblank_lines"] == 3
