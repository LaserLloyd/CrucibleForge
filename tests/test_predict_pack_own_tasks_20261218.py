"""A code-bank pack set is scored over its own tasks (2026-12-18).

The hard Predict pack (work/c2_predict set-1: CB-X1..CB-X3, one point) was scored with the code-bank statistics of
the standard test: ``bank_stats`` counted the standard test's three predict tasks (CB-C3/C5/C6), absent from the
pack's rows, as missing tasks worth 0. The mean ran over six tasks, so a model with every line right got 0.5 of the
pack's point. A ladder set now takes its expected tasks from its own case list; the standard test keeps the
profile's (a standard task that did not run still counts 0)."""
from __future__ import annotations

import pytest

from crucibleforge import config, profiles, report, version

STD_PREDICT = ["CB-C3-predict-sqlite", "CB-C5-predict-pyhouse", "CB-C6-predict-node"]


def _rc4(monkeypatch):
    # same set-up as test_packs2_ranout_20261115: the board asks profiles.active_name()
    monkeypatch.setattr(profiles, "_ACTIVE", ["bench45"])
    monkeypatch.setattr(report, "_CASES_BY_ID", None)
    monkeypatch.setenv(profiles.COMPOSITION_ENV, "rc4-main")
    return profiles.load_profile("bench45")


def _rows(scores: dict[str, float]):
    """One graded row per case: score 1.0 = pass, else fail with that element share."""
    cby = {c["id"]: c for c in config.load_cases()}
    return [{"model_label": "m", "profile": "bench45", "category": cby[cid]["category"], "case_id": cid,
             "repeat": 1, "case_revision": version.case_hash(cid), "turn": None,
             "difficulty": cby[cid].get("difficulty", "hard"), "finish_reason": "stop", "truncated": False,
             "response": "ok", "grade": "pass" if sc == 1.0 else "fail", "score": sc}
            for cid, sc in scores.items()]


def _pack(prof):
    s = next(x for x in report._ladder_sets(prof)["work/c2_predict"] if x["n"] == 1)
    assert s["cases"] == ["CB-X1-predict-pyhard", "CB-X2-predict-nodehard", "CB-X3-predict-bashhard"]
    return s


def _set_share(prof, ls, cases):
    # the set's share exactly as the board computes it (report.py, the ladder loop: scorecard over _set_weights)
    sw = report._set_weights(prof, cases, ["codebank"])
    return report.scorecard(ls, {"g": sw})["g"] / 100.0


@pytest.mark.live_ladder
@pytest.mark.parametrize("scores,share", [((1.0, 1.0, 1.0), 1.0), ((1.0, 1.0, 5 / 6), (2 + 5 / 6) / 3)])
def test_hard_predict_pack_is_scored_over_its_own_three_tasks(monkeypatch, scores, share):
    prof = _rc4(monkeypatch)
    s = _pack(prof)
    rows = _rows(dict(zip(s["cases"], scores)))
    st = report.stats_from_tier_rows("m", None, prof, {1: [], 2: rows, 3: []}, None, None)
    ls = st["ladder_stats"]["work/c2_predict#1"]
    assert ls["codebank"]["tasks"] == 3
    assert ls["codebank"]["tasks_missing"] == []
    assert ls["codebank"]["score"] == pytest.approx(share)
    assert _set_share(prof, ls, s["cases"]) == pytest.approx(share)


@pytest.mark.live_ladder
def test_a_pack_task_that_is_absent_still_counts_zero(monkeypatch):
    """The pack's own list is the denominator: a pack task with no graded row counts 0, as a standard one does."""
    prof = _rc4(monkeypatch)
    s = _pack(prof)
    rows = _rows({s["cases"][0]: 1.0, s["cases"][1]: 1.0})
    st = report.stats_from_tier_rows("m", None, prof, {1: [], 2: rows, 3: []}, None, None)
    ls = st["ladder_stats"]["work/c2_predict#1"]
    assert ls["codebank"]["tasks"] == 3
    assert ls["codebank"]["tasks_missing"] == [s["cases"][2]]
    assert ls["codebank"]["score"] == pytest.approx(2 / 3)


@pytest.mark.live_ladder
def test_standard_code_bank_statistic_is_unchanged(monkeypatch):
    """Guard: the standard test's own predict tasks keep the profile's expected list. Numbers recorded on the code
    before the fix (93b79fa): two of three standard tasks graded (1.0 and 0.75), the third missing -> 0."""
    prof = _rc4(monkeypatch)
    rows = _rows({STD_PREDICT[0]: 1.0, STD_PREDICT[1]: 0.75})
    st = report.stats_from_tier_rows("m", None, prof, {1: rows, 2: [], 3: []}, None, None)
    cb = st["codebank"]
    assert cb["tasks"] == 3
    assert cb["tasks_missing"] == [STD_PREDICT[2]]
    assert cb["score"] == pytest.approx(1.75 / 3)
    assert cb["passed"] == 1 and cb["n"] == 2
    assert cb["task_scores"] == pytest.approx({STD_PREDICT[0]: 1.0, STD_PREDICT[1]: 0.75, STD_PREDICT[2]: 0.0})


@pytest.mark.live_ladder
def test_a_pack_questions_margin_share_is_over_that_question_alone(monkeypatch):
    """pack_unit_shares (the pack's margin) scores each question on its own rows through the same statistics: a right
    hard Predict question is 1.0 of its unit, never 1/4 (the standard test's three tasks counted 0 beside it)."""
    prof = _rc4(monkeypatch)
    s = _pack(prof)
    rows = _rows(dict(zip(s["cases"], (1.0, 1.0, 5 / 6))))
    units = report.pack_unit_shares(prof, "m", None, rows, None, None)
    assert sorted(units["work/c2_predict#1"]) == pytest.approx([5 / 6, 1.0, 1.0])


@pytest.mark.live_ladder
def test_a_category_the_standard_test_does_not_list_keeps_no_expected_tasks(monkeypatch):
    """Guard: the tool-use pack (work/c5_tools set-2, codeagent_long: no standard task list) is unchanged. A task with
    no row (as in a bootstrap resample) is left out, never counted 0; before the narrowing it moved that pack's
    bootstrap samples."""
    prof = _rc4(monkeypatch)
    s = next(x for x in report._ladder_sets(prof)["work/c5_tools"] if x["n"] == 2)
    rows = _rows({s["cases"][0]: 1.0})
    st = report.stats_from_tier_rows("m", None, prof, {1: [], 2: rows, 3: []}, None, None)
    cal = st["ladder_stats"]["work/c5_tools#2"]["codeagent_long"]
    assert cal["tasks"] == 1 and cal["tasks_missing"] == [] and cal["score"] == pytest.approx(1.0)
