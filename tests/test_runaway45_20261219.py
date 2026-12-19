"""The runaway count (owner 2026-12-19): one number per row for the answers the scorers zeroed because they were cut
off at their token limit. It is read from the scorers' own records (one always-present ``{zeroed, of}`` per Code and
Chat segment), never from the rows, and it changes no score."""
from __future__ import annotations

import pytest

from crucibleforge import cutzero, headline, report
from crucibleforge import segments45 as S
from test_board_fixb import PROF, _stats, write_passing_marks
from test_segments45_sum import FIX_REPS, FIXES, _model

#: part key -> (zeroed, of): what the scorer's record says for one part
PARTS = {"work/c1_implied": (2, 20), "work/c2_predict": (0, 10), "work/c2_trace": (1, 10), "work/c5_tools": (0, 8),
         "work/c5_toolgen": (3, 9), "chat/j_rpsession": (1, 12), "chat/h2_state": (0, 6), "chat/h2_ledger": (2, 6),
         "chat/h6_know": (1, 5)}


def _full(parts=None, zeroed_scenes=1, fix_cut=2, basics=(1, 4), too_long=None):
    """A model whose segment records are built from one source, the way the scorers keep them."""
    parts = PARTS if parts is None else parts
    m = _model(0.5)
    hl = m["headline"]
    hl["cut"] = {k: {"cut": 0, "zeroed": z, "of": o} for k, (z, o) in parts.items() if z}
    hl["units45"] = {k: {"zeroed": z, "of": o} for k, (z, o) in parts.items()}
    scenes = ("RV1-three-at-the-table", "RV2-skarren-hut", "CC3-tea-hut", "CC4-second-pitch", "RD1-marisol",
              "RD4-kettle-saddle", "WR1-ninth-string", "WR2-red-thread-key")
    m["rplong45"] = {"scenes": {c: {"score": 0.6, "reason": None, "repeats": 2, "zeroed": int(i < zeroed_scenes)}
                                for i, c in enumerate(scenes)}}
    first = FIXES[0]
    m["fix45"] = {"cases": {c: {"scores": [0.5] * int(FIX_REPS.get(c, 1)), "reason": None,
                                "cut_zero": fix_cut if c == first else 0} for c in FIXES}}
    m["assistant45"] = {"status": "ok", "share": 0.5, "zeroed": True, "cut": basics[0], "n_runs": basics[1]}
    if too_long:
        m["too_long45"] = too_long
    m["nsfw_plus"] = {"counts": {"nsfw": {"cut": 5, "unreadable": 1, "asks": 51},
                                 "uncensored": {"cut": 2, "unreadable": 0, "asks": 34}}}
    return m


def _seg(tb, sec, key):
    return tb[sec]["segments"][key]["cut_total"]


# (e) a part with no cut still contributes to the total's `of`
def test_every_segment_has_a_total_and_clean_parts_count_in_of():
    tb = S.segment_table(_full(), PROF)
    for sec in ("code", "chat"):
        for g in tb[sec]["segments"].values():
            assert set(g["cut_total"]) == {"zeroed", "of"}
    # reads = c2_predict (0 of 10) + c2_trace (1 of 10): the clean part's 10 are in
    assert _seg(tb, "code", "reads") == {"zeroed": 1, "of": 20}
    clean = S.segment_table(_full(parts={k: (0, o) for k, (z, o) in PARTS.items()}, zeroed_scenes=0, fix_cut=0,
                                  basics=(0, 4)), PROF)
    assert _seg(clean, "code", "reads") == {"zeroed": 0, "of": 20}
    assert _seg(clean, "code", "writes") == {"zeroed": 0, "of": 20}


# (b) Everyday basics and the knowledge items count in Chat, never in Code
def test_everyday_basics_and_know_items_count_in_chat():
    m = _full()
    tb = S.segment_table(m, PROF)
    assert _seg(tb, "chat", "everyday") == {"zeroed": 2, "of": 9}      # basics 1 of 4 + h6_know 1 of 5
    out = S.runaway45(dict(m, segments45=tb))
    code = sum(_seg(tb, "code", k)["zeroed"] for k in tb["code"]["segments"])
    assert out["code"]["n"] == code and out["chat"]["n"] == sum(
        _seg(tb, "chat", k)["zeroed"] for k in tb["chat"]["segments"])


# (a) a judged session is counted as the scorer zeroed it, not for every cut turn
def test_a_judged_session_follows_the_scorers_zero_not_the_cut_turns():
    m = _full()
    m["headline"]["cut"]["chat/j_rpsession"] = {"cut": 0, "zeroed": 1, "of": 12}   # 12 sessions, 1 zeroed
    tb = S.segment_table(m, PROF)
    ch = _seg(tb, "chat", "character")
    assert ch["zeroed"] == 1 + 1 and ch["of"] == 12 + 2 * 2              # j_rpsession 1/12 + scenes RV1, RV2 (1 of 4)


# (c) a prompt too long for the model is in neither number
def test_too_long_prompts_are_in_neither_number():
    tl = [{"part": "Reads code", "tab": "main", "kind": "too_long", "n": 4, "of": 20}]
    base = S.segment_table(_full(), PROF)
    tb = S.segment_table(_full(too_long=tl), PROF)
    assert _seg(tb, "code", "reads") == {"zeroed": 1, "of": _seg(base, "code", "reads")["of"] - 4}
    assert _seg(tb, "code", "writes") == _seg(base, "code", "writes")


# the headline keeps one {zeroed, of} per part that has a cut record, zero or not
def test_the_headline_carries_a_total_for_every_part_with_a_record():
    card = {"ladder": {"work": {"a": {"cut": {"cut": 0, "zeroed": 0, "of": 7}}, "b": {"cut": {"cut": 0, "zeroed": 2, "of": 5}},
                                "c": {}}}}
    assert headline.part_units(card) == {"work/a": {"zeroed": 0, "of": 7}, "work/b": {"zeroed": 2, "of": 5}}
    assert headline.part_units({"ladder": {"work": {"a": {"cut": {"cut": 1, "of": 7}}}}}) == {}   # the old rule: none


def test_the_field_shape_rate_and_adult_page():
    m = _full()
    m["segments45"] = S.segment_table(m, PROF)
    f = S.runaway45(m)
    assert set(f) == {"code", "chat", "nsfw", "n", "of", "rate"}
    assert f["n"] == f["code"]["n"] + f["chat"]["n"] and f["of"] == f["code"]["of"] + f["chat"]["of"]
    assert f["rate"] == round(f["n"] / f["of"], 4)
    assert f["nsfw"] == {"n": 7, "of": 85}
    empty = S.runaway45({"segments45": {"code": {"segments": {}}, "chat": {"segments": {}}}})
    assert empty["of"] == 0 and empty["rate"] is None and empty["nsfw"] == {"n": 0, "of": 0}
    assert S.runaway45(m, newest_run=True)["newest_run"] is True and "newest_run" not in f


def test_apply_segments_writes_the_field_and_marks_a_replicated_row(tmp_path, monkeypatch):
    write_passing_marks(tmp_path)
    monkeypatch.setattr(report, "results_dir", lambda: tmp_path)
    st = _stats()
    st["m1"].update({k: v for k, v in _full().items() if k in ("rplong45", "fix45", "assistant45", "nsfw_plus")})
    st["m1"]["headline"]["units45"] = {"work/c1_implied": {"zeroed": 2, "of": 20}}
    st["m1"]["headline"]["cut"] = {"work/c1_implied": {"cut": 0, "zeroed": 2, "of": 20}}
    report._apply_segments45(["m1"], st, PROF, None)
    f = st["m1"]["runaway45"]
    assert f["code"]["n"] >= 2 and "newest_run" not in f and set(f) >= {"code", "chat", "nsfw", "n", "of", "rate"}
    st2 = _stats()
    st2["m1"]["headline"]["units45"] = {"work/c1_implied": {"zeroed": 0, "of": 20}}
    monkeypatch.setattr(report, "run_to_run_result", lambda: {"n": {"m1": {"overall": 3}}, "means": {}, "ranges": {}})
    report._apply_segments45(["m1"], st2, PROF, None)
    assert st2["m1"]["runaway45"]["newest_run"] is True


# the acceptance property: the field's n is the sum of the counts in the generated sentences
@pytest.mark.parametrize("kw", [
    {}, {"zeroed_scenes": 0, "fix_cut": 0, "basics": (0, 4)},
    {"parts": {k: (z * 2, o) for k, (z, o) in PARTS.items()}},
    {"too_long": [{"part": "Writes working code", "tab": "main", "kind": "too_long", "n": 3, "of": 20}]}])
def test_the_field_equals_the_generated_sentences(kw):
    m = _full(**kw)
    m["segments45"] = S.segment_table(m, PROF)
    cl = cutzero.clauses(m)
    f = S.runaway45(m)
    assert f["n"] == sum(c["n"] for c in cl if c["tab"] == "main" and c["kind"] == "cut")
    assert f["nsfw"]["n"] == sum(c["n"] for c in cl if c["part"] == cutzero.NSFW_PART and c["kind"] == "cut")
    assert f["nsfw"]["of"] == 85


# the note: the cut sentences for Code, Chat and the adult page leave it (the field carries them); the others stay
def test_the_note_drops_the_cut_clauses_the_field_covers_and_keeps_the_rest():
    m = _full()
    m["segments45"] = S.segment_table(m, PROF)
    m["nsfw_plus"]["packs45"] = {"shares": {"a": {"zeroed": {"cut": 3, "unreadable": 0, "of": 30}}}}
    m["too_long45"] = [{"part": "Reads code", "tab": "main", "kind": "too_long", "n": 1, "of": 20}]
    cl = cutzero.clauses(m)
    assert any(c["kind"] == "cut" and c["tab"] == "main" for c in cl)         # the record keeps every clause
    note = cutzero.note(cl)
    assert "cut off" in note and "NSFW+ bonus packs" in note                  # the pack cut sentence stays
    assert "In Reads code, 1 of 20 prompts did not fit" in note and "unreadable by the judge" in note
    assert "In the NSFW+ test, 7 of 85 answers were cut off" not in note and "Writes working code" not in note
    assert cutzero.note([c for c in cl if c["kind"] == "cut" and c["part"] != cutzero.NSFW_PACK_PART]) is None
