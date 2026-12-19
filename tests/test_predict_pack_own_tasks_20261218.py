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
    prof = profiles.load_profile("bench45")
    # Every test here is about the standard test's code-bank task list. The report builds it by applying the
    # profile and, where that fails, silently scores the tasks present only (report._bank_profile_load), so every
    # number below would be another one. Apply it here: on a host that cannot, the test fails with the profile's
    # own error (tests/conftest.py turns the known host reasons into skips; 2026-12-19: Windows and macOS).
    report._profile_applied(None)
    assert report._bank_expected(None, "codebank"), "the standard test lists no code-bank task on this host"
    return prof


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


# ---- review 2026-12-19 (CODE-REVIEW-predict-pack-half.md F1, F2, F4, F5)

def _pack_stats(prof, rows):
    return report.stats_from_tier_rows("m", None, prof, {1: [], 2: rows, 3: []}, None, None)


@pytest.mark.live_ladder
def test_f1_a_code_bank_rung_is_scored_over_its_own_tasks(monkeypatch):
    """F1: the per-rung stats ("<set>@r<rung>") take the rung's own ids, never the standard test's. No code-bank rung
    set exists on the live board, so the hard Predict cases are given a rung here."""
    prof = _rc4(monkeypatch)
    s = _pack(prof)
    cby = dict(report._cases_by_id())
    for cid in s["cases"]:
        cby[cid] = {**cby[cid], "rung": 1}
    monkeypatch.setattr(report, "_CASES_BY_ID", cby)
    st = _pack_stats(prof, _rows(dict(zip(s["cases"], (1.0, 1.0, 1.0)))))
    rung = st["ladder_stats"]["work/c2_predict#1@r1"]["codebank"]
    assert rung["tasks"] == 3 and rung["tasks_missing"] == [] and rung["score"] == pytest.approx(1.0)


@pytest.mark.live_ladder
def test_f2a_a_set_with_no_spec_expects_nothing_from_the_standard_test(monkeypatch):
    """F2(a): a ladder set whose spec cannot be found expects no task (an empty list), never the standard list."""
    prof = _rc4(monkeypatch)
    s = _pack(prof)
    levels = report._ladder_levels(prof)
    real = report._ladder_sets(prof)
    renamed = {k: [dict(x, n=9) if k == "work/c2_predict" else x for x in seq] for k, seq in real.items()}
    monkeypatch.setattr(report, "_ladder_levels", lambda p: levels)
    monkeypatch.setattr(report, "_ladder_sets", lambda p: renamed)
    st = _pack_stats(prof, _rows(dict(zip(s["cases"], (1.0, 1.0, 1.0)))))
    cb = st["ladder_stats"]["work/c2_predict#1"]["codebank"]
    assert cb["tasks"] == 3 and cb["tasks_missing"] == [] and cb["score"] == pytest.approx(1.0)


@pytest.mark.live_ladder
def test_f2b_an_anchor_task_in_a_pack_is_left_out_as_in_the_standard_test(monkeypatch):
    """F2(b): an anchor id is never expected in a pack set (it would count 0 for every model)."""
    prof = _rc4(monkeypatch)
    s = _pack(prof)
    monkeypatch.setattr(report, "bank_anchors", lambda cfg: {s["cases"][2]})
    st = _pack_stats(prof, _rows({s["cases"][0]: 1.0, s["cases"][1]: 1.0}))
    cb = st["ladder_stats"]["work/c2_predict#1"]["codebank"]
    assert cb["tasks"] == 2 and cb["tasks_missing"] == [] and cb["score"] == pytest.approx(1.0)


@pytest.mark.live_ladder
def test_f2c_a_pack_task_the_case_table_does_not_know_is_logged_and_not_expected(monkeypatch, caplog):
    """F2(c): a set id the case table does not know is named in a warning and left out of the expected tasks; the
    report of stored rows does not stop (ladder.set_cases refuses such a set when the set is read).
    An empty case table (its load failed and was logged; the board is kept) expects nothing."""
    prof = _rc4(monkeypatch)
    s = _pack(prof)
    rows = _rows(dict(zip(s["cases"], (1.0, 1.0, 1.0))))
    cby = {k: v for k, v in report._cases_by_id().items() if k != s["cases"][2]}
    monkeypatch.setattr(report, "_CASES_BY_ID", cby)
    with caplog.at_level("WARNING", logger=report.log.name):
        exp = report._set_bank_expected(None, s["cases"], "codebank")
    assert exp == set(s["cases"][:2])
    assert any(s["cases"][2] in r.getMessage() for r in caplog.records)
    _pack_stats(prof, rows)  # does not raise
    monkeypatch.setattr(report, "_cases_by_id", lambda: {})
    assert report._set_bank_expected(None, s["cases"], "codebank") is None


@pytest.mark.live_ladder
def test_f4_bootstrap_a_pack_task_drawn_twice_counts_twice_and_one_not_drawn_drops_out(monkeypatch):
    """F4: in a bootstrap resample (boot_mode + boot_set_mult) the pack's tasks count as often as they were drawn:
    X1 twice, X2 once, X3 not at all (dropped, not 0); a task with no graded row counts 0 per draw."""
    prof = _rc4(monkeypatch)
    s = _pack(prof)
    x1, x2, x3 = s["cases"]
    base = _rows({x1: 1.0, x2: 0.5})
    rows = [base[0], {**base[0], "_boot_k": 1}, base[1]]
    with report.boot_mode():
        report.boot_set_mult({x1: 2, x2: 1})
        cb = _pack_stats(prof, rows)["ladder_stats"]["work/c2_predict#1"]["codebank"]
    assert cb["score"] == pytest.approx((1.0 + 1.0 + 0.5) / 3)
    skipped = {**_rows({x3: 0.0})[0], "grade": "skipped", "score": None}
    with report.boot_mode():
        report.boot_set_mult({x1: 1, x3: 2})
        cb = _pack_stats(prof, [base[0], skipped])["ladder_stats"]["work/c2_predict#1"]["codebank"]
    assert cb["score"] == pytest.approx(1.0 / 3)


@pytest.mark.live_ladder
def test_f5a_a_skipped_pack_task_counts_zero_against_the_sets_own_three(monkeypatch):
    """F5(a): the realistic partial: the task's row is there but ungraded (skipped) -> 0 of the set's own 3."""
    prof = _rc4(monkeypatch)
    s = _pack(prof)
    rows = _rows({s["cases"][0]: 1.0, s["cases"][1]: 1.0, s["cases"][2]: 0.0})
    rows[2] = {**rows[2], "grade": "skipped", "score": None}
    cb = _pack_stats(prof, rows)["ladder_stats"]["work/c2_predict#1"]["codebank"]
    assert cb["tasks"] == 3 and cb["tasks_missing"] == [s["cases"][2]]
    assert cb["score"] == pytest.approx(2 / 3)


@pytest.mark.live_ladder
def test_f5c_a_full_pack_is_scored_1_through_the_boards_state_logic(monkeypatch):
    """F5(c): every standard predict task and every pack task right -> the board's own set loop (points_scorecard)
    reads the pack "scored" with share 1.0."""
    prof = _rc4(monkeypatch)
    s = _pack(prof)
    std = _rows({c: 1.0 for c in STD_PREDICT})
    st = report.stats_from_tier_rows("m", None, prof, {1: std, 2: _rows(dict.fromkeys(s["cases"], 1.0)), 3: []},
                                     None, None)
    card = report.points_scorecard(st, report.scoring_config(None), prof)
    det = next(d["c2_predict"] for d in card["ladder"].values() if "c2_predict" in d)
    one = next(x for x in det["sets"] if x["n"] == 1)
    assert one["state"] == "scored" and one["share"] == pytest.approx(1.0)
