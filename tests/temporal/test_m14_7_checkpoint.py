"""m14_7 checkpoint (plan 6a): a stage stopped after a unit, or while a .part file is written, and started again gives the
same bytes as one uninterrupted run; another script SHA256 stops the stage (no data files)."""
import importlib.util
import json
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
_spec = importlib.util.spec_from_file_location(
    "run_m14_7_hourly_rain", os.path.join(ROOT, "experiments", "temporal", "m14", "run_m14_7_hourly_rain.py"))
M7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M7)
UNITS, LOCK = ["u0", "u1", "u2"], {"script": "a", "plan": "b"}


class PowerCut(Exception):
    pass


def stage(out, lock=LOCK, stop_after=None, cut_in=None, calls=None):
    """Three fake units, then a summary; stop_after: cut after that unit, cut_in: cut while that unit's .part is written."""
    M7.set_out(str(out))
    cp = M7.Checkpoint(str(out), "fake", lock, len(UNITS))
    for i, u in enumerate(UNITS):
        if cp.done(u):
            continue

        def write(p, i=i, u=u):
            with open(p, "wb") as f:
                f.write(b"half")
                if u == cut_in:
                    raise PowerCut
                f.seek(0)
                f.write(f"unit {i} ".encode() * 100)

        if calls is not None:
            calls.append(u)
        cp.save(u, {f"units/{u}.bin": write}, row={"i": i, "x": float("nan")})
        if u == stop_after:
            raise PowerCut
    cp.require_all()
    with open(out / "summary.txt", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps([cp.units[u]["row"]["i"] for u in UNITS]))
    cp.stage_done()
    return cp


def content(out):
    return {f: (out / f).read_bytes() for f in ["summary.txt"] + [f"units/{u}.bin" for u in UNITS]}


def test_resume_gives_the_same_bytes(tmp_path):
    stage(tmp_path / "once")
    calls, out = [], tmp_path / "cut"
    with pytest.raises(PowerCut):
        stage(out, stop_after="u1", calls=calls)
    with pytest.raises(PowerCut):
        stage(out, cut_in="u2", calls=calls)
    assert (out / "units/u2.bin.part").exists() and not (out / "units/u2.bin").exists()
    stage(out, calls=calls)
    assert calls == ["u0", "u1", "u2", "u2"]  # finished units are not repeated
    assert content(out) == content(tmp_path / "once") and not list(out.rglob("*.part"))
    lines = [json.loads(x) for x in (out / "m14_7_checkpoint.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [x["units_done"] for x in lines if x["type"] == "start"] == [0, 2, 2]


def test_file_without_line_torn_line_and_changed_file_are_redone(tmp_path):
    with pytest.raises(PowerCut):
        stage(tmp_path, stop_after="u1")
    (tmp_path / "units/u2.bin").write_bytes(b"no line for this one")
    (tmp_path / "units/u0.bin").write_bytes(b"changed")
    with open(tmp_path / "m14_7_checkpoint.jsonl", "ab") as f:
        f.write(b'{"type": "unit", "stage": "fake", "un')
    calls = []
    stage(tmp_path, calls=calls)
    assert calls == ["u0", "u2"]
    stage(tmp_path / "once")
    assert content(tmp_path) == content(tmp_path / "once")


def test_other_script_stops(tmp_path):
    with pytest.raises(PowerCut):
        stage(tmp_path, stop_after="u0")
    with pytest.raises(SystemExit, match="script"):
        stage(tmp_path, lock={**LOCK, "script": "changed"})
    with pytest.raises(PowerCut):  # the old lock still works
        stage(tmp_path, stop_after="u1")


def test_no_summary_before_all_units(tmp_path):
    M7.set_out(str(tmp_path))
    cp = M7.Checkpoint(str(tmp_path), "fake", LOCK, 3)
    with pytest.raises(SystemExit, match="missing"):
        cp.require_all()
    with pytest.raises(SystemExit):
        cp.stage_done()


def test_finished_stage_is_marked(tmp_path):
    stage(tmp_path)
    assert M7.Checkpoint(str(tmp_path), "fake", LOCK, 3).finished
