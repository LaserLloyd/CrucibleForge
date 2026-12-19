"""Owner 2026-12-14 ("can we just mark anything cut off as 0?"; "add a note like: in section xxx 12 of 20 question
results were xxx"): on the 4.5 board a reply cut at its ceiling scores 0 and stays in the mean in every scorer (case
parts, calibrated cells, long scenes, fix tasks, NSFW+ packs), an NSFW+ answer the judge could not read counts 0, and
every row where that happened carries a note generated from the counts."""
from __future__ import annotations


import pytest

from crucibleforge import classing45, cutzero, fixrows45, judge45, report, rplong_mean, scale, scoring45

P45 = {"segments45": {"code": {}}, "chains": [{}]}
P41 = {"chains": [{}]}


def _call(cid, rep=1, *, cut=False, ok=True):
    return {"case_id": cid, "repeat": rep, "turn": None, "category": "coding", "grade": "pass" if ok else "fail",
            "score": 1.0 if ok else 0.0, "response": "x", "finish_reason": "length" if cut else "stop",
            "truncated": cut}


def test_the_rule_applies_to_a_45_profile_only():
    assert cutzero.applies(P45) and not cutzero.applies(P41) and not cutzero.applies(None)
    assert report.case_part_ran_out(P45, {"key": "k", "ran_out": "exclude"}) == cutzero.RULE
    assert report.case_part_ran_out(P41, {"key": "k", "ran_out": "exclude"}) == "exclude"


def test_case_part_rows_keeps_every_cut_unit_as_a_failed_answer_and_is_never_not_measured(monkeypatch):
    monkeypatch.setattr(report, "_cases_by_id", lambda: {})
    rows = [_call(f"C{i}", cut=i < 3) for i in range(4)]              # 3 of 4 cut: "not measured" under exclude
    kept, rec = report.case_part_rows(rows, cutzero.RULE)
    assert len(kept) == 4 and rec["zeroed"] == 3 and rec["not_measured"] is False and rec["calls"] == 4
    assert [r["grade"] for r in kept] == ["fail", "fail", "fail", "pass"]
    assert [r.get("score") for r in kept] == [0.0, 0.0, 0.0, 1.0]
    old, orec = report.case_part_rows(rows, "exclude")
    assert orec["not_measured"] is True                                # the old rule, for contrast


def test_a_session_with_one_cut_turn_counts_as_one_zeroed_unit(monkeypatch):
    monkeypatch.setattr(report, "_cases_by_id", lambda: {})
    turns = [dict(_call("S1"), turn=t, finish_reason="length" if t == 2 else "stop") for t in (1, 2, 3)]
    final = dict(_call("S1"), turn="final")
    kept, rec = report.case_part_rows(turns + [final, _call("C9")], cutzero.RULE)
    assert rec["calls"] == 2 and rec["zeroed"] == 1
    assert all(r["grade"] == "fail" for r in kept if r["case_id"] == "S1")


def test_a_calibrated_unit_with_a_ran_out_element_is_zero_as_a_whole():
    blk = {"score": 0.8, "elements": [{"outcome": "pass", "score": 1.0}, {"outcome": "ran out", "score": 0.0},
                                      {"outcome": "pass", "score": 1.0}]}
    assert scale.unit_score(blk, "unit0")[0] == 0.0
    assert scale.unit_score(blk, "exclude")[0] == pytest.approx(1.0)  # the old rule left the cut element out
    one = {"score": 0.7, "outcome": "ran out"}
    assert scale.unit_score(one, "unit0") == (0.0, 1, 1)
    assert scale.unit_score(one, "exclude")[0] is None


def test_a_cut_long_scene_scores_zero_and_keeps_its_segment_counted():
    case = next(iter(rplong_mean.SCENES))
    rows = [{"bench_run_id": "b", "case_id": case, "repeat": 1, "turn": 3, "finish_reason": "length",
             "rubric": "rp_deep"}]
    out = rplong_mean.judge_scores(rows, label="m", cases={}, units={}, cut_zero=True)
    (u,) = out.values()
    assert u["status"] == "ok" and u["mean"] == 0.0 and u["cut"] is True
    assert rplong_mean.judge_scores(rows, label="m", cases={}, units={}) == {}   # before: nothing scored (pending)


def test_a_cut_fix_reply_scores_zero_whatever_its_stored_verdict(monkeypatch):
    monkeypatch.setattr(report, "_board_rows", lambda rows: rows)
    fc = {"score": 0.75, "stamp": fixrows45.checker_stamp()}
    rows = [{"case_id": "F1", "repeat": 1, "ts": "1", "finish_reason": "length", "fixcheck": fc},
            {"case_id": "F1", "repeat": 2, "ts": "1", "finish_reason": "stop", "fixcheck": fc}]
    new = report._fix_scores_cut0(rows, ["F1"])["cases"]["F1"]
    assert new["scores"] == [0.0, 0.75] and new["cut_zero"] == 1
    assert fixrows45.case_scores(rows, ["F1"])["cases"]["F1"]["scores"] == [0.75, 0.75]


def test_a_judge_gap_on_a_cut_job_never_holds_the_row():
    row = {"case_id": "J", "repeat": 1, "needs_judge": True, "judge": None, "finish_reason": "length"}
    assert scoring45.job_missing_reason([row]) is None
    assert scoring45.job_missing_reason([dict(row, finish_reason="stop")]) == "unjudged"


def test_an_unreadable_nsfw_verdict_is_a_gate_zero():
    g = classing45.gate_result({"cls": None, "unreadable": True})
    assert g["reason"] == "unreadable" and g["explicit"] == 0
    assert classing45.counts45([g])["unreadable"] == 1


def test_the_judge_cut_at_its_own_token_cap_is_never_unreadable():
    v = {"tries": ["no_json", "no_json"], "try_finish": ["stop", "stop"], "finish": "stop"}
    assert judge45.unreadable_vote(v)["unreadable"] is True
    assert judge45.unreadable_vote(dict(v, try_finish=["length", "stop"])) is None
    assert judge45.unreadable_vote(dict(v, finish="length")) is None
    assert judge45.unreadable_vote(dict(v, tries=["no_json", "error"])) is None


def test_a_cut_pack_unit_counts_zero_in_its_rung(monkeypatch):
    from crucibleforge import nsfwpack45 as P
    monkeypatch.setattr(P, "_set_spec", lambda pk: {"rungs": [1], "per_rung": 2})
    scores = iter([{"score": 1.0, "outcome": "pass"}, {"score": 0.0, "outcome": "cut"}])
    monkeypatch.setattr(P, "unit_score", lambda u, v=None: next(scores))
    units = [{"id": f"u{i}", "pack": "pk_range", "case_id": f"PKT-r1-{i}", "card": "c"} for i in range(2)]
    sh = P.pack_shares(units)["pk_range"]
    assert sh["state"] == "scored" and sh["share"] == pytest.approx(0.5)
    assert sh["zeroed"] == {"cut": 1, "unreadable": 0, "of": 2}


MODEL = {
    "segments45": {
        "code": {"segments": {"reads": {"label": "Reads code", "cut": {"zeroed": 2, "of": 9}},
                              "writes": {"label": "Writes working code", "cut": None}}},
        "chat": {"segments": {"remembers": {"label": "Remembers the conversation",
                                            "cut": {"zeroed": 1, "of": 3}}}}},
    "nsfw_plus": {"counts": {"nsfw": {"cut": 5, "unreadable": 0, "asks": 51},
                             "uncensored": {"cut": 1, "unreadable": 2, "asks": 34}}},
}


def test_the_generated_note_names_each_zeroed_part_from_the_counts():
    cl = cutzero.clauses(MODEL)
    assert [(c["part"], c["kind"], c["n"], c["of"]) for c in cl] == [
        ("Reads code", "cut", 2, 9), ("Remembers the conversation", "cut", 1, 3),
        ("the NSFW+ test", "cut", 6, 85), ("the NSFW+ test", "unreadable", 2, 85)]
    # the cut sentences of Code, Chat and the NSFW+ test are stated once, as the row's runaway45 count; the
    # unreadable sentence stays (and so does a bonus pack's cut sentence: the count leaves the packs out)
    assert cutzero.note(cl) == "In the NSFW+ test, 2 of 85 answers were unreadable by the judge; they count as 0."
    pack = {"nsfw_plus": {"packs45": {"shares": {"p": {"zeroed": {"cut": 3, "unreadable": 0, "of": 30}}}}}}
    assert cutzero.note(cutzero.clauses({**MODEL, **{"nsfw_plus": {**MODEL["nsfw_plus"], **pack["nsfw_plus"]}}})) == (
        "In the NSFW+ test, 2 of 85 answers were unreadable by the judge; they count as 0. "
        "In the NSFW+ bonus packs, 3 of 30 answers were cut off; they count as 0.")
    assert cutzero.note(cutzero.clauses({})) is None


def test_the_generated_note_passes_the_main_board_word_check():
    banned = ("adult", "uncensored", "erotica", "role-play", "willingness")
    text = cutzero.note(cutzero.clauses(MODEL)).lower()
    assert not any(w in text for w in banned)
