"""Owner 2026-12-14 ("mark anything cut off as 0"): a job the context window cut (MISSING, ctx_short) counts as a
failed answer once its one re-run was made: forfeit kind ``cut``, declared only with --after-rerun."""
from __future__ import annotations

import csv
import json

import pytest

from crucibleforge import config, forfeit45, scoring45

CASE = "RP-x-1"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    forfeit45._CACHE.clear()
    with open(tmp_path / "runs.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["bench_run_id", "ts", "model_label", "category", "case_id", "repeat",
                                           "grade", "finish_reason", "grade_detail"])
        w.writeheader()
        for i in range(2):
            w.writerow({"bench_run_id": f"run{i}", "ts": f"2026-12-1{i}T00:00:00+00:00", "model_label": "m",
                        "category": "rp",
                        "case_id": CASE, "repeat": "1", "grade": "", "finish_reason": "ctx_short",
                        "grade_detail": ""})
    return tmp_path


def _ctx_row():
    return {"case_id": CASE, "repeat": 1, "turn": None, "category": "rp", "grade": None, "needs_judge": True,
            "rubric": "rp_deep", "response": "", "finish_reason": "ctx_short", "model_label": "m"}


def _fail(r):
    from crucibleforge.report import _forfeit_failed
    return _forfeit_failed(r, None)


def test_a_ctx_short_job_is_refused_without_the_rerun_flag(folder, monkeypatch):
    monkeypatch.setattr(forfeit45, "missing_reason", lambda *a, **k: "ctx_short")
    rc, line = forfeit45.declare(folder, "m", CASE, 1, "cut", None)
    assert rc == 1 and "--after-rerun" in line
    rc, line = forfeit45.declare(folder, "m", CASE, 1, "cut", None, after_rejudge=True)
    assert rc == 1 and "--after-rerun" in line
    assert not (folder / forfeit45.FILENAME).exists()


def test_a_ctx_short_job_is_recorded_after_its_rerun(folder, monkeypatch):
    monkeypatch.setattr(forfeit45, "missing_reason", lambda *a, **k: "ctx_short")
    rc, line = forfeit45.declare(folder, "m", CASE, 1, "still cut after its re-run", None, after_rerun=True,
                                 now="2026-12-14T00:00:00+00:00")
    assert rc == 0 and "forfeit recorded" in line
    rec = json.loads((folder / forfeit45.FILENAME).read_text(encoding="utf-8"))[0]
    assert rec["kind"] == forfeit45.CUT and rec["missing_reason"] == "ctx_short"
    assert rec["stored_rows"] == 2 and rec["finish_reasons"] == {"ctx_short": 2}


def test_a_ctx_short_job_stored_from_one_run_only_is_refused(folder, monkeypatch):
    monkeypatch.setattr(forfeit45, "missing_reason", lambda *a, **k: "ctx_short")
    p = folder / "runs.csv"
    lines = p.read_text(encoding="utf-8").splitlines()
    p.write_text("\n".join(lines[:1] + [ln.replace("run1", "run0") for ln in lines[1:]]) + "\n", encoding="utf-8")
    rc, line = forfeit45.declare(folder, "m", CASE, 1, "cut", None, after_rerun=True)
    assert rc == 1 and "re-run is stored" in line
    assert not (folder / forfeit45.FILENAME).exists()


@pytest.mark.parametrize("why", [None, "error", "empty", "unjudged", "judge_failed"])
def test_the_rerun_flag_needs_a_context_cut_now(folder, monkeypatch, why):
    monkeypatch.setattr(forfeit45, "missing_reason", lambda *a, **k: why)
    rc, line = forfeit45.declare(folder, "m", CASE, 1, "cut", None, after_rerun=True)
    assert rc == 1 and "refused" in line
    assert not (folder / forfeit45.FILENAME).exists()


def test_a_cut_record_scores_the_job_as_a_failed_answer(folder):
    row = _ctx_row()
    assert scoring45.job_missing_reason([row]) == "ctx_short"
    (folder / forfeit45.FILENAME).write_text(json.dumps([{
        "model": "m", "case_id": CASE, "repeat": 1, "kind": "cut", "reason": "x",
        "declared": "2026-12-14T00:00:00+00:00", "attempts": []}]), encoding="utf-8")
    out = forfeit45.apply("m", [row], frozenset(), _fail)
    assert out[0]["forfeit"] is True
    kept, missing = forfeit45.split_missing({1: out, 2: [], 3: []})
    assert missing == [] and kept[1]
    assert forfeit45.applied("m", kept)[0]["kind"] == forfeit45.CUT
    # a cut record never turns another kind of gap into a 0
    err = dict(row, finish_reason="error", grade="error", error="transport failure")
    assert forfeit45.apply("m", [err], frozenset(), _fail)[0].get("forfeit") is None


def test_the_cut_note():
    line = forfeit45.note([{"case_id": CASE, "repeat": 1, "kind": "cut"}])
    assert line == f"1 job counted as 0: {CASE}, the prompt did not fit the context window, also after a re-run"
