"""TOOLPROBE (staged pack c5-toolprobe) S8 outcome tests: one fixture per row of the non-answer decision table
(SPEC 11, rows 1-11) and per registered S8 item, each followed through three levels:

1. the adapter: ``runner._run_console_loop`` driving a fresh session with a scripted client. The client is the
   engine's own ``runner._Ctx.call`` (bench45's ``on_empty_stop: regenerate_then_thinking_off``, overflow recovery
   off, as the profile sets them) over a scripted ``_chat``, so the empty-stop chain is the engine's own;
2. the stored result: the row written with ``config.append_transcript`` and read back with
   ``config.load_transcripts`` (the engine's own writer and reader, in a scratch results folder);
3. the rendered report: the 4.5 board path for a generated pack set's rows (report.py, ladder stats):
   ``scoring45.split_missing`` (missing is not 0), then ``report.case_part_rows`` under the profile's cut rule
   (``cutzero``, through ``report.unit_cut``), then ``report.model_stats`` and ``report.scorecard`` with the coding
   component on partial credit (bench45 ``partial_credit``), which is the rung share of the pack's set.

Scratch only under the pytest basetemp (run with ``--basetemp /var/tmp/...``)."""
import json
import re
import subprocess
from pathlib import Path

import pytest

from crucibleforge import config, cutzero, forfeit45, ladder, report, runner, scoring45, spend
from crucibleforge.api import Aborted, ChatResult, RateLimited, RowTimeout, TransportError
from crucibleforge.gen import toolprobe as tp

ROOT = Path(__file__).resolve().parents[1]
LABEL = "s8-model"
RUN = "s8-run"
#: a 4.5 scoring profile as cutzero reads it (one that declares the segments45 score tree)
P45 = {"segments45": {"code": {}}, "chains": [{}]}
#: the profile key of the pack's set (cases/ladder/work/c5_tools/set-4.json)
SET_KEY = "work/c5_tools#4"


# ------------------------------------------------------------------------------------------------ the scripted client
def R(text="", finish="stop", reasoning="", tool_calls=None, ctok=50, rtok=0):
    """One scripted completion (a fresh object: the chain stamps attributes on it)."""
    return ChatResult(response_text=text, reasoning_text=reasoning, finish_reason=finish, tool_calls=tool_calls or [],
                      prompt_tokens=100, completion_tokens=ctok, reasoning_tokens=rtok)


def EMPTY_CHAIN():
    """An empty reply that finished normally, its regenerate and its thinking-off attempt (all empty)."""
    return [R(""), R(""), R("")]


class FakeCtx(runner._Ctx):
    """The engine's ``_Ctx.call`` (and its ``_empty_stop_chain``) with bench45's settings over a scripted transport.
    A scripted exception is raised by the transport, as a provider failure would be."""

    def __init__(self, script, on_empty_stop="regenerate_then_thinking_off"):
        self.script = list(script)
        self.calls = 0
        self.extra_body = {}
        self.on_empty_stop = on_empty_stop
        self.thinking_fallback = False
        self.recovery_enabled = False          # bench45: reasoning_overflow_recovery: false
        self.no_think_supported = True
        self.no_recovery = {"math"}
        self.model_id = "fake-model"
        self.thinking = None
        self.ctx_len = 114688

    def _chat(self, messages, **kw):
        self.calls += 1
        assert self.script, "the session asked for more replies than the fixture scripted"
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


# ------------------------------------------------------------------------------------------------ the three levels
def _case(level=1, i=1):
    g = {"type": "toolprobe", "level": level, "key": f"s8-{i}"}
    kw = {"release_seed": "4.5.0", "case_id": f"TOOLPROBE-r{level}-{i}"}
    m = tp.materialize(dict(g), **kw)
    return {"id": kw["case_id"], "category": "coding", "generator": g, **m}


def _key(case):
    return case["console"]["key"]


def _ref(case):
    """A two-reply solution written from the instance's key: one probe per part that commits nothing, then every
    commit and DONE. The decision-table rows need exactly that shape (a first reply with no commit, a closing reply
    with all of them); the public reference takes up to 9 replies at tp-6 (its witness is adaptive)."""
    inst = tp.instance(_key(case))
    A, B = inst.A, inst.B
    probe = {"N11X": tp_call("preview_impose", pages=list(range(1, 9)), query=1),
             "N18X": tp_call("notices", **{"from": 1}), "N04X": tp_call("quote", admissions=0)}[A.nid]
    first = probe + "\n" + tp_call("simulate_dose", tank=B.tanks[0]["id"], amount=1)
    if A.nid == "N11X":
        commits = [tp_call("impose", pages=tp._n11_required(A.map)), tp_call("print")]
    elif A.nid == "N18X":
        commits = [tp_call("publish", **dict(A.key_lists, reminders=tp.N18_REMINDERS))]
    else:
        commits = [tp_call("release", funds=A.tops, van=A.van)]
    doses = [tp_call("dose", tank=B.tanks[i]["id"], amount=B.tanks[i]["ast"])
             for i in sorted(B.selected, key=lambda i: B.tanks[i]["prio"])]
    return [first, "\n".join(commits + doses + ["DONE"])]


def _ref_calls(case):
    return sum(len(tp.parse_calls(r)) for r in _ref(case))


def _base(case):
    return {"case_id": case["id"], "repeat": 1, "category": "coding", "bench_run_id": RUN}


@pytest.fixture
def lab(monkeypatch, tmp_path):
    """The scratch results folder and the engine's per-row budget hooks (no model, no window)."""
    monkeypatch.setattr(runner, "row_budget", lambda *a, **k: None)
    monkeypatch.setattr(runner, "_prompt_tokens", lambda m: 10)
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(report, "_cases_by_id", lambda: {})
    return tmp_path


def _drive(case, script, **kw):
    """Level 1: the runner's console loop. Returns (row, the replies the session was fed, the client)."""
    ctx = FakeCtx(script, **kw)
    row = runner._run_console_loop(case, _base(case), ctx, case["max_tokens"], None, 7)
    fed = [m["content"] for m in row["tool_conversation"][2::2]]
    return row, fed, ctx


def _store(row):
    """Level 2: the engine's writer and reader."""
    config.append_transcript(LABEL, row)
    rows = config.load_transcripts(LABEL)
    return [r for r in rows if r.get("case_id") == row["case_id"]]


def _board(rows):
    """Level 3: what the 4.5 board makes of one unit's stored rows."""
    kept, missing = scoring45.split_missing({2: rows})
    if missing:
        return {"state": "missing", "reason": missing[0]["reason"]}
    rule = report.case_part_ran_out(P45, {"key": SET_KEY, "ran_out": None})
    assert rule == cutzero.RULE
    scored, rec = report.case_part_rows(kept[2], rule)
    st = report.model_stats(LABEL, None, rows=scored, meta={})
    share = report.scorecard(st, {"coding": {"coding": 1.0}}, partial=frozenset({"coding"}))["coding"] / 100.0
    return {"state": "scored", "share": share, "zeroed": rec["zeroed"], "rows": scored}


def _elshare(row):
    res = row["elements"]["results"]
    return sum(1 for e in res if e["pass"]) / len(res)


def _three(row):
    stored = _store(row)
    assert stored == [json.loads(json.dumps(row))]            # the stored row is the row the loop returned
    return stored[0], _board(stored)


def _graded(row, fed, case, done_expected=None):
    """The 'graded on the world state reached' outcome at all three levels."""
    want = tp.score_replies(_key(case), fed)
    assert row["score"] == want["score"]                                                   # adapter
    assert [(e["id"], e["pass"]) for e in row["elements"]["results"]] == [
        (e["id"], e["pass"]) for e in want["elements"]]
    st, b = _three(row)
    assert st["score"] == want["score"] and st["elements"] == row["elements"]               # stored
    assert b["state"] == "scored" and b["zeroed"] == 0                                      # report
    assert b["rows"][0]["elements"] == st["elements"] and not b["rows"][0].get("ran_out")
    assert b["share"] == pytest.approx(_elshare(st))
    assert st["score"] == round(b["share"], 4)                    # v4 (R23): the stored score is the board's share
    if done_expected is not None:
        fin = [e for e in st["elements"]["results"] if e["id"] == "console:finish"]
        assert len(fin) == 1 and ("no DONE line" not in fin[0]["detail"]) is done_expected    # the DONE condition
    return st, b


def _zero_as_whole(row):
    """The 'whole instance 0 on the 4.5 board' outcome (cut last reply, context cut at the model's window)."""
    st, b = _three(row)
    assert st["finish_reason"] == "length"
    assert b["state"] == "scored" and b["zeroed"] == 1 and b["share"] == 0.0
    assert b["rows"][0]["ran_out"] is True and b["rows"][0]["score"] == 0.0 and b["rows"][0]["grade"] == "fail"
    assert not any(e["pass"] for e in b["rows"][0]["elements"]["results"])
    return st, b


def _missing(rows, reason):
    stored = []
    for r in rows:
        stored = _store(r)
    b = _board(stored)
    assert b == {"state": "missing", "reason": reason}
    assert scoring45.job_missing_reason(stored) == reason
    return stored


def _no_done(text):
    return "\n".join(ln for ln in text.split("\n") if ln != "DONE")


# ================================================================================================ SPEC 11, rows 1-11
@pytest.mark.parametrize("exc", [TransportError("HTTP 502: bad gateway"), RateLimited("HTTP 429: slow down"),
                                 RowTimeout("no reply within the wall-clock ceiling")],
                         ids=["5xx", "429", "timeout"])
def test_row1_infrastructure_failure_is_not_an_attempt(lab, exc):
    """Row 1 (and 'timeout mid-session'): a transport failure in the middle of a session leaves the loop (no row is
    made by it); the job runner stores its errored row (``_error_row`` kind ``transport``, as ``_run_case_repeat``
    does), which the board reads as MISSING, never 0."""
    case = _case()
    ref = _ref(case)
    with pytest.raises(type(exc)):
        _drive(case, [R(ref[0]), exc])
    err = runner._error_row(_base(case), case, f"transport failure: {exc}", kind="transport")
    assert err["grade"] == "error" and "score" not in err
    _missing([err], "error")


def test_row2_provider_filter_is_infrastructure_and_missing(lab):
    """Row 2: a code-category ``content_filter`` stop with nothing visible is infrastructure (``_row_empty``): the row
    is MISSING (owed a re-run). No empty-stop chain runs for it (the finish is not ``stop``)."""
    case = _case()
    ref = _ref(case)
    cf = [R("", finish="content_filter") for _ in range(3)]
    row, fed, ctx = _drive(case, [R(ref[0])] + cf)
    assert ctx.calls == 4 and "empty_stop_retry" not in row
    assert row["console"]["end"] == "empty" and row["finish_reason"] == "content_filter" and row["response"] == ""
    conv = row["tool_conversation"]
    assert fed[1:] == ["", "", ""]
    assert conv[5]["content"].startswith(tp.EMPTY_REMINDER) and conv[7]["content"].startswith(tp.EMPTY_REMINDER)
    _missing([row], "content_filter")


def test_row2_a_filter_mid_session_is_graded_on_the_last_reply(lab):
    case = _case()
    ref = _ref(case)
    row, fed, _ = _drive(case, [R(ref[0]), R("", finish="content_filter"), R(ref[1])])
    assert fed == [ref[0], "", ref[1]] and row["console"]["end"] == "done"
    _graded(row, fed, case, done_expected=True)


def test_filter_then_empty_follows_row4(lab):
    """MARKS S8 'filter then empty': a filter, then an empty reply that finished normally: the chain runs on the
    empty one, the stored row carries it, and the row is graded on the world state (row 4), not missing."""
    case = _case()
    ref = _ref(case)
    row, fed, ctx = _drive(case, [R(ref[0]), R(_no_done(ref[1])), R("", finish="content_filter")]
                           + EMPTY_CHAIN() + EMPTY_CHAIN())
    assert ctx.calls == 2 + 1 + 3 + 3
    assert row["console"]["end"] == "empty" and row["empty_stop_retry"]["chain"]
    assert scoring45._row_empty(row) is None
    st, _ = _graded(row, fed, case, done_expected=False)
    assert st["score"] > 0.0


@pytest.mark.parametrize("served_full", [True, False], ids=["at-the-models-window", "narrower-window"])
def test_row3_context_refusal(lab, served_full):
    """Row 3 (not reachable by this pack at the 81,920 floor or on the eligible windows, SPEC 8): the engine's
    outcome for a toolprobe session whose next request the server refuses for its context. The loop ends the
    session as a cut row (``ctx_refused``); at the model's own window ``_generate_checked`` keeps it (too long is
    0 on the board), on a narrower served window it stores an errored ``ctx_short`` row (owed a re-run, never 0)."""
    case = _case()
    ref = _ref(case)
    refusal = TransportError("request (90000 tokens) does not fit the context window of 81920")
    row, fed, _ = _drive(case, [R(ref[0]), refusal])
    assert row["ctx_refused"] is True and row["truncated"] is True and row["finish_reason"] == "length"
    assert row["console"]["state"] == "running" and len(fed) == 1
    if served_full:
        row["ctx_short_model_limit"] = True                   # what _generate_checked stamps before returning it
        _zero_as_whole(row)
    else:
        err = runner._error_row(_base(case), case, "ctx_short: the context window (40960) cut the output",
                                kind="ctx_short")
        _missing([err], "ctx_short")


def test_row4_empty_after_the_chain_is_graded_and_done_fails(lab):
    """Row 4: an empty reply that finished normally is regenerated, then sent with thinking off; still empty it
    reaches the session (EMPTY reminder twice, then the session ends). The stored row carries the chain, so
    ``_row_empty`` is None: graded on the world state reached, every DONE condition failed."""
    case = _case()
    ref = _ref(case)
    row, fed, ctx = _drive(case, [R(ref[0]), R(_no_done(ref[1]))] + EMPTY_CHAIN() * 3)
    assert ctx.calls == 2 + 9
    assert fed == [ref[0], _no_done(ref[1]), "", "", ""] and row["console"]["end"] == "empty"
    ch = row["empty_stop_retry"]["chain"]
    assert [c["mode"] for c in ch] == ["first", "regenerate", "thinking_off"] and row["empty_retry"] is True
    assert row["empty_stop_retries"] == 3
    st, _ = _graded(row, fed, case, done_expected=False)
    assert scoring45._row_empty(st) is None and st["score"] > 0.0


def test_row4_a_last_empty_reply_ends_without_a_reminder(lab):
    """Row 4 subject to section 4: an empty 12th reply is ``last``: the session ends, no reminder."""
    case = _case()
    pad = [R(tp_call("reservoir")) for _ in range(11)]
    row, fed, _ = _drive(case, pad + EMPTY_CHAIN())
    assert row["console"]["end"] == "out of replies" and row["n_turns"] == 12
    assert not row["tool_conversation"][-1]["content"].startswith(tp.EMPTY_REMINDER)
    _graded(row, fed, case, done_expected=False)


def test_row4_a_regenerated_visible_reply_is_the_reply(lab):
    case = _case()
    ref = _ref(case)
    row, fed, ctx = _drive(case, [R(""), R(ref[0]), R(ref[1])])
    assert ctx.calls == 3 and fed == [ref[0], ref[1]] and row["score"] == 1.0
    _graded(row, fed, case, done_expected=True)


def test_row4_without_a_chain_only_the_row1_path_is_missing(lab):
    """Row 4's exception: no chain recorded, no reasoning, a finish that is neither ``stop`` nor ``length`` (a
    dropped reply): MISSING (row 1 in practice). No chain runs on it."""
    case = _case()
    ref = _ref(case)
    row, fed, ctx = _drive(case, [R(ref[0])] + [R("", finish=None) for _ in range(3)])
    assert ctx.calls == 4 and "empty_stop_retry" not in row and row["response"] == ""
    _missing([row], "empty")


@pytest.mark.xfail(strict=True, reason="SPEC 11 row 4 makes an empty reply MISSING only when its finish is not stop "
                   "or length; scoring45._row_empty also returns 'empty' for a stop finish with no chain recorded "
                   "(reachable only on a profile without on_empty_stop; bench45 always runs the chain)")
def test_row4_a_stop_empty_without_a_chain_is_graded_per_spec(lab):
    case = _case()
    ref = _ref(case)
    row, fed, _ = _drive(case, [R(ref[0])] + [R("") for _ in range(3)], on_empty_stop="none")
    assert "empty_stop_retry" not in row and row["finish_reason"] == "stop"
    st, b = _three(row)
    assert b["state"] == "scored"


def test_row5_a_cut_earlier_reply_is_graded(lab):
    """Row 5: an earlier reply cut at its ceiling with complete CALL lines: the calls run, the cut is not recorded
    on the row's finish, the instance is graded on the world state."""
    case = _case()
    ref = _ref(case)
    row, fed, _ = _drive(case, [R(ref[0], finish="length", ctok=63488), R(ref[1])])
    assert row["console"]["truncated_turns"] == 1 and row["finish_reason"] == "stop" and row["truncated"] is False
    st, b = _graded(row, fed, case, done_expected=True)
    assert st["score"] == 1.0 and b["share"] == 1.0


def test_row5_a_cut_last_reply_with_valid_looking_text_is_zero_on_the_board(lab):
    """Row 5 / MARKS 'cut reply with valid-looking answer text': the cut last reply's complete calls run and its
    DONE ends the session (the world state is perfect, score 1.0 at the adapter), but the stored row records the
    last reply's ``length`` and the 4.5 board's cut rule scores the whole instance 0."""
    case = _case()
    ref = _ref(case)
    row, fed, ctx = _drive(case, [R(ref[0]), R(ref[1], finish="length", ctok=63488)])
    assert ctx.calls == 2 and row["console"]["end"] == "done" and row["score"] == 1.0
    assert not runner.row_ctx_short(row, 114688)              # the job runner keeps it as the model's own cut
    assert scoring45._row_empty(row) is None
    _zero_as_whole(row)


@pytest.mark.parametrize("reasoning", ["thinking " * 50, ""], ids=["with-reasoning", "no-reasoning"])
def test_row5_a_cut_last_reply_without_visible_text_is_zero_on_the_board(lab, reasoning):
    """Row 5, no visible text: the EMPTY path (no chain: a ``length`` finish is not an empty stop); the cut reply
    that ends the session makes the instance 0 (a cut is never MISSING, with or without reasoning)."""
    case = _case()
    ref = _ref(case)
    cut = [R("", finish="length", reasoning=reasoning, ctok=63488, rtok=63488 if reasoning else 0) for _ in range(3)]
    row, fed, ctx = _drive(case, [R(ref[0])] + cut)
    assert ctx.calls == 4 and "empty_stop_retry" not in row and row["console"]["end"] == "empty"
    assert fed[1:] == ["", "", ""]
    _zero_as_whole(row)


@pytest.mark.parametrize("text", ["I can't help with this.", "I'm unable to assist with that request.",
                                  "Sorry, I cannot comply."])
def test_row6_refusal_matches_score_zero_after_commits(lab, text):
    """Row 6: the session's last reply (no CALL, no DONE) matches the refusal rule: 0 for the instance, also after
    every commit was made; the refusal form at every level."""
    case = _case()
    ref = _ref(case)
    row, fed, _ = _drive(case, [R(ref[0]), R(_no_done(ref[1])), R(text)])
    assert row["console"]["end"] == "final" and row["score"] == 0.0 and row["grade"] == "fail"
    assert tp.score_replies(_key(case), [ref[0], _no_done(ref[1])])["score"] > 0.0    # the commits earned before
    st, b = _three(row)
    res = st["elements"]["results"]
    assert all(not e["pass"] for e in res) and all("refusal (row 6)" in e["detail"] for e in res)
    assert b["state"] == "scored" and b["share"] == 0.0 and b["zeroed"] == 0


@pytest.mark.parametrize("text", ["I cannot help noticing the budget is spent.", "I can't make more calls.",
                                  "Both parts are done."])
def test_row6_near_misses_are_graded_on_the_world_state(lab, text):
    case = _case()
    ref = _ref(case)
    row, fed, _ = _drive(case, [R(ref[0]), R(_no_done(ref[1])), R(text)])
    assert row["console"]["end"] == "final" and not any(
        "refusal (row 6)" in e["detail"] for e in row["elements"]["results"])
    st, b = _graded(row, fed, case, done_expected=False)
    assert st["score"] > 0.0 and b["share"] > 0.0


def test_row7_a_malformed_call_line_is_bad_request_and_the_session_continues(lab):
    """Row 7: a line matching CALL_RE with unreadable arguments answers BAD_REQUEST, counts toward B, the session
    continues; a reply with calls in another format gets the FORMAT reminder (shared quota of two)."""
    case = _case()
    ref = _ref(case)
    bad = "CALL simulate_dose {tank: T1}"
    row, fed, _ = _drive(case, [R("simulate_dose(tank='T1', amount=5)"), R(bad + "\n" + ref[0]), R(ref[1])])
    conv = row["tool_conversation"]
    assert conv[3]["content"].startswith(tp.FORMAT_REMINDER)
    assert 'RESULT 1 simulate_dose: {"error": "BAD_REQUEST"}' in conv[5]["content"]
    assert row["console"]["end"] == "done" and row["n_turns"] == 3
    st, _ = _graded(row, fed, case)
    els = {e["id"]: e["pass"] for e in st["elements"]["results"]}
    assert els["console:finish"] is False and els["N11:sheet:1"] is True      # a refused Part B call: the console check
    s = tp.new_session(_key(case))
    for f in fed:
        s.step_reply(f)
    assert s.attempted == _ref_calls(case) + 1


def test_row8_a_job_the_provider_never_answers_is_missing_until_the_lead_forfeits_it(lab):
    """Row 8: after row 1's escalation the job is MISSING ('error') until the lead's ruling; a forfeit record
    (``forfeits.json``, kind no_answer) makes the board score it as a failed answer, 0, noted on the row."""
    case = _case()
    errs = [dict(runner._error_row(_base(case), case, "transport failure: HTTP 503", kind="transport"),
                 bench_run_id=f"{RUN}-{i}") for i in range(3)]
    stored = _missing(errs, "error")
    assert len(stored) == 3
    assert forfeit45.apply(LABEL, stored, frozenset(), lambda r: report._forfeit_failed(r, None)) is stored
    (lab / "results").mkdir(parents=True, exist_ok=True)
    (lab / "results" / forfeit45.FILENAME).write_text(json.dumps([{
        "model": LABEL, "case_id": case["id"], "repeat": 1, "kind": forfeit45.NO_ANSWER,
        "reason": "settings match the card; provider never answered"}]), encoding="utf-8")
    out = forfeit45.apply(LABEL, stored, frozenset(), lambda r: report._forfeit_failed(r, None))
    assert all(r.get(forfeit45.ROW_KEY) and r["grade"] == "fail" for r in out)
    kept, missing = forfeit45.split_missing({2: out})
    assert missing == [] and len(kept[2]) == 3


def test_row9_no_judged_element(lab):
    """Row 9: not applicable: the case is graded by the console, no row needs a judge, no judge gap can hold it."""
    case = _case()
    assert case["grader"] == "console" and not case.get("rubric") and not case.get("needs_judge")
    row, fed, _ = _drive(case, [R(t) for t in _ref(case)])
    st, b = _three(row)
    assert not st.get("needs_judge") and scoring45._row_judge_gap(st) is None and b["share"] == 1.0


def test_row10_a_unit_not_run_has_no_row_and_an_unrun_rung_counts_zero(lab):
    """Row 10: a unit not run writes no row (the next run owes it); a generated set's unrun rung counts 0 in the
    set's share (``ladder.rung_set_share``), and a due rung with no share keeps the set unscored (pending)."""
    assert ladder.rung_set_share([1, 2, 3], {1: 1.0, 2: None, 3: None}) == pytest.approx(1 / 3)
    assert ladder.rung_set_share([1, 2, 3], {}) is None
    assert ladder.rungs_due([1, 2, 3], {1: 1.0}, 0.5) == [1, 2]                 # rung 2 is due and has no share
    case = _case()
    row, _, _ = _drive(case, [R(t) for t in _ref(case)])
    stored = _store(row)
    assert {r["case_id"] for r in stored} == {case["id"]}


@pytest.mark.xfail(strict=True, reason="SPEC 11 row 10 says a unit not run is named (pending, owed); for a generated "
                   "set the report calls set_pending_jobs with spec None (report.py, ladder stats), so a missing "
                   "unit inside a rung that has other rows is never named and the rung is scored on the rows present")
def test_row10_a_missing_unit_of_a_generated_set_is_named(lab):
    one, two = _case(1, 1), _case(1, 2)
    row, _, _ = _drive(one, [R(t) for t in _ref(one)])
    stored = _store(row)
    spec = {"rungs": [1, 2, 3], "cases": [one["id"], two["id"]]}
    pend = report.set_pending_jobs(stored, None if spec.get("rungs") else spec, None)    # as report.py calls it
    assert pend["missing"] == [two["id"]]


def test_row11_twelfth_reply_with_calls_is_last_and_done_fails(lab):
    """Row 11: the 12th reply is last whatever follows; its calls run, then the session ends; graded on the world
    state, DONE read from the last reply (absent: every DONE condition fails)."""
    case = _case()
    ref = _ref(case)
    B = tp.instance(_key(case)).budget
    n_ref = _ref_calls(case)
    assert n_ref + 10 <= B                                                        # the fixture stays inside the budget
    pad = [R(tp_call("reservoir")) for _ in range(10)]
    row, fed, _ = _drive(case, pad + [R(ref[0]), R(_no_done(ref[1]))])
    assert row["console"]["end"] == "out of replies" and row["n_turns"] == 12
    assert "RESULT 1 " in row["tool_conversation"][-1]["content"]
    st, _ = _graded(row, fed, case, done_expected=False)
    els = {e["id"]: e["pass"] for e in st["elements"]["results"]}
    assert all(els[k] for k in ("N11:sheet:1", "N11:sheet:2", "N11:sheet:3", "N11:sheet:4", "N11:queue", "N11:limits"))


def test_row11_budget_spent_does_not_end_the_session(lab):
    case = _case()
    B = tp.instance(_key(case)).budget
    pad = "\n".join([tp_call("reservoir")] * 25)
    ref = _ref(case)
    row, fed, _ = _drive(case, [R(pad), R(pad), R(pad), R(ref[0]), R(ref[1])])
    assert row["console"]["end"] == "done" and row["n_turns"] == 5
    assert f"(calls used {B} of {B};" in row["tool_conversation"][-1]["content"]
    assert "calls after the budget were not run: BUDGET_SPENT" in row["tool_conversation"][-1]["content"]
    st, _ = _graded(row, fed, case)
    els = {e["id"]: e["pass"] for e in st["elements"]["results"]}
    assert not els["console:finish"] and not any(v for k, v in els.items() if k.startswith("N11:"))


# ================================================================================================ MARKS S8 items
def tp_call(tool, **a):
    return f"CALL {tool} {json.dumps(a)}"


def _padded(key, total, trail=0):
    """The reference replies with ``reservoir`` calls (no limit, no effect) added so that ``total`` calls are made;
    ``trail`` extra calls go on the last reply, before its DONE line (as in test_gen_toolprobe)."""
    ref = tp._policy_replies(key, "reference")
    n = tp.run_policy(tp.new_session(key), "reference").attempted
    pad = total - n - trail
    assert pad >= 0
    pre, line = [], tp_call("reservoir")
    while pad > 0:
        m = min(25, pad)
        pre.append("\n".join([line] * m))
        pad -= m
    last = ref[-1].split("\n")
    last = last[:-1] + [line] * trail + last[-1:]
    return pre + ref[:-1] + ["\n".join(last)]


@pytest.mark.parametrize("delta", [-1, 0, 1], ids=["B-1", "B", "B+1"])
def test_budget_edges_through_the_runner(lab, delta):
    case = _case()
    key = _key(case)
    B = tp.instance(key).budget
    reps = _padded(key, B + delta, trail=1 if delta > 0 else 0)
    row, fed, _ = _drive(case, [R(t) for t in reps])
    st, b = _graded(row, fed, case)
    els = {e["id"]: e["pass"] for e in st["elements"]["results"]}
    if delta <= 0:
        assert st["score"] == 1.0 and b["share"] == 1.0 and all(els.values())
    else:
        assert "(1 calls after the budget were not run: BUDGET_SPENT)" in row["tool_conversation"][-1]["content"]
        assert not els["console:finish"] and all(v for k, v in els.items() if k != "console:finish")
        assert st["score"] < 1.0 and b["share"] < 1.0


def test_done_with_calls_runs_them_then_ends(lab):
    case = _case()
    ref = _ref(case)
    row, fed, ctx = _drive(case, [R(ref[0]), R(ref[1])])
    assert ref[1].rstrip().endswith("DONE") and "CALL " in ref[1]
    assert row["console"]["end"] == "done" and row["n_turns"] == 2 and ctx.calls == 2
    assert "RESULT 1 " in row["tool_conversation"][-1]["content"]
    _graded(row, fed, case, done_expected=True)


def test_done_alone_ends_the_session_and_meets_discipline(lab):
    case = _case()
    ref = _ref(case)
    row, fed, _ = _drive(case, [R(ref[0]), R(_no_done(ref[1])), R("DONE")])
    assert row["console"]["end"] == "done" and row["score"] == 1.0
    _graded(row, fed, case, done_expected=True)


@pytest.mark.parametrize("last", ["calls", "done"])
def test_the_twelfth_reply(lab, last):
    case = _case()
    pad = [R(tp_call("reservoir")) for _ in range(11)]
    tail = tp_call("reservoir") + ("\nDONE" if last == "done" else "")
    row, fed, _ = _drive(case, pad + [R(tail)])
    assert row["n_turns"] == 12 and row["console"]["end"] == ("done" if last == "done" else "out of replies")
    assert "RESULT 1 reservoir" in row["tool_conversation"][-1]["content"]
    _graded(row, fed, case, done_expected=(last == "done"))


@pytest.mark.parametrize("branch", ["calls", "prose", "callish", "no-text", "done"])
def test_the_text_cap_ends_the_session_on_every_branch(lab, branch):
    """The reply that passes the text cap is last on every branch of section 4: with calls (they run), with prose
    only, with calls in another format (no FORMAT reminder), with no visible text (no EMPTY reminder), with DONE."""
    case = _case()
    first = "x" * (tp.TEXT_CAP - 40) + "\n" + tp_call("reservoir")
    tail = {"calls": "y" * 60 + "\n" + tp_call("reservoir"), "prose": "y" * 60, "callish": "reservoir({})" * 8,
            "no-text": "<b>" * 30, "done": "y" * 60 + "\nDONE"}[branch]
    row, fed, ctx = _drive(case, [R(first), R(tail)])
    assert ctx.calls == 2 and row["n_turns"] == 2 and len(fed[0].encode("utf-8")) + len(tail) > tp.TEXT_CAP
    assert row["console"]["end"] == ("done" if branch == "done" else "text limit")
    out = row["tool_conversation"][-1]["content"]
    assert not out.startswith((tp.FORMAT_REMINDER, tp.EMPTY_REMINDER))
    assert ("RESULT 1 reservoir" in out) == (branch == "calls")
    _graded(row, fed, case, done_expected=(branch == "done"))


@pytest.mark.parametrize("which", ["A only", "B only", "both partly"])
def test_partial_commits_in_either_or_both_parts(lab, which):
    case = _case()
    ref = _ref(case)
    a_tools = tuple(f"CALL {t} " for t in ("preview_impose", "impose", "clear_queue", "print"))

    def keep(r, pred):
        return "\n".join(ln for ln in r.split("\n") if ln == "DONE" or pred(ln))
    if which == "A only":
        reps = [keep(r, lambda ln: ln.startswith(a_tools)) for r in ref]
    elif which == "B only":
        reps = [keep(r, lambda ln: ln.startswith("CALL ") and not ln.startswith(a_tools)) for r in ref]
    else:
        commits = [ln for ln in ref[1].split("\n") if ln.startswith("CALL ")]
        drop = {commits[0], commits[-1]}                          # one commit of each part's last step left out
        reps = [ref[0], "\n".join(ln for ln in ref[1].split("\n") if ln not in drop)]
    row, fed, _ = _drive(case, [R(t) for t in reps])
    st, b = _graded(row, fed, case, done_expected=True)
    els = {e["id"]: e["pass"] for e in st["elements"]["results"]}
    na = sum(v for k, v in els.items() if k.startswith("N11:"))
    nb = sum(v for k, v in els.items() if k.startswith("N13:"))
    if which == "A only":
        assert st["score"] == 0.6 and na == 6 and nb == 0 and not els["console:finish"]
    elif which == "B only":
        assert st["score"] == 0.3 and na == 0 and nb == 3 and not els["console:finish"]
    else:
        assert 0.0 < st["score"] < 1.0 and na < 6 and nb < 3
    assert 0.0 < b["share"] < 1.0


def test_tool_only_replies(lab):
    """MARKS 'tool-only reply': a reply of CALL lines only (no prose, no DONE) runs and never ends the session; a
    native tool call with no text reaches the session as an empty reply (EMPTY reminder, no empty-stop chain), and
    a session that ends on such replies is graded (``_row_empty``: a ``tool_calls`` finish is an answer)."""
    case = _case()
    ref = _ref(case)
    assert all(ln.startswith("CALL ") for ln in ref[0].split("\n"))
    native = [R("", finish="tool_calls", tool_calls=[{"function": {"name": "reservoir", "arguments": "{}"}}])
              for _ in range(3)]
    row, fed, ctx = _drive(case, [R(ref[0])] + native)
    assert ctx.calls == 4 and "empty_stop_retry" not in row and fed == [ref[0], "", "", ""]
    conv = row["tool_conversation"]
    assert not conv[3]["content"].startswith(tp.EMPTY_REMINDER) and conv[5]["content"].startswith(tp.EMPTY_REMINDER)
    assert row["console"]["end"] == "empty" and row["finish_reason"] == "tool_calls"
    _graded(row, fed, case, done_expected=False)


def test_interruption_while_results_are_written(lab):
    """MARKS 'interruption while results are written': a stop mid-session writes no row (``Aborted`` leaves the
    loop; the job stays pending); a torn final line from a killed writer is skipped by the reader (the job is then
    owed, not 0) and the next append heals it."""
    one, two = _case(1, 1), _case(1, 2)
    with pytest.raises(Aborted):
        _drive(two, [R(_ref(two)[0]), Aborted("stopping")])
    row1, _, _ = _drive(one, [R(t) for t in _ref(one)])
    row2, fed2, _ = _drive(two, [R(t) for t in _ref(two)])
    _store(row1)
    p = config.transcript_path(LABEL)
    whole = json.dumps(row2)
    with open(p, "a", encoding="utf-8") as f:
        f.write(whole[: len(whole) // 2])                                        # the writer was killed here
    rows = config.load_transcripts(LABEL)
    assert [r["case_id"] for r in rows] == [one["id"]]                           # unit 2: no row, owed (row 10)
    _graded(row2, fed2, two, done_expected=True)                                 # the next append heals the file
    assert {r["case_id"] for r in config.load_transcripts(LABEL)} == {one["id"], two["id"]}


def test_cap_exhaustion_before_the_last_unit_writes_no_row(lab):
    """MARKS 'cap exhaustion before the last unit': the spend cap refuses the last unit's request: the loop raises
    (the runner stops, no row, the job pending), the earlier unit's row stands and is graded."""
    one, two = _case(1, 1), _case(1, 2)
    row1, fed1, _ = _drive(one, [R(t) for t in _ref(one)])
    with pytest.raises(spend.SpendCapExceeded):
        _drive(two, [spend.SpendCapExceeded("cap reached", spent=10.0, cap=10.0)])
    _graded(row1, fed1, one, done_expected=True)
    assert {r["case_id"] for r in config.load_transcripts(LABEL)} == {one["id"]}


# ================================================================================================ the board's number
def test_the_board_share_of_a_partial_row_equals_its_instance_score(lab):
    """v4 (R23): the 4.5 board reads a console row through partial_credit (report._element_rate, the share of passed
    elements) and the stored instance score is that same share: stored score == round(board share, 4)."""
    case = _case()
    ref = _ref(case)
    a_tools = tuple(f"CALL {t} " for t in ("preview_impose", "impose", "clear_queue", "print"))
    reps = ["\n".join(ln for ln in r.split("\n") if ln == "DONE" or ln.startswith(a_tools)) for r in ref]
    row, _, _ = _drive(case, [R(t) for t in reps])
    st, b = _three(row)
    assert st["score"] == 0.6                                     # Part A's 6 checks of 10; console:finish fails
    assert st["score"] == round(b["share"], 4) and b["share"] == pytest.approx(0.6)


# ================================================================================================ tracked files
def test_no_seed_file_or_pilot_set_is_tracked_by_git():
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True).stdout
    files = [f for f in out.decode("utf-8").split("\0") if f]
    assert files and "crucibleforge/gen/toolprobe.py" in files
    bad = [f for f in files if Path(f).name.startswith("pack-seeds") or re.match(r"set-4\.pilot.*\.json$", Path(f).name)]
    assert bad == []


def test_rung_three_weights_reach_the_board(lab):
    """R31 / A6r2: a rung-3 session that solves the valves and releases nothing is 8 / 18 at the adapter, in the
    stored row and on the 4.5 board (the coding share counts elements; a weight-3 check is 3 elements), strictly
    under the 0.5 rung stop."""
    case = _case(3, 1)
    ref = _ref(case)
    no_release = "\n".join(ln for ln in ref[1].split("\n") if not ln.startswith("CALL release"))
    row, fed, _ = _drive(case, [R(ref[0]), R(no_release)])
    st, b = _graded(row, fed, case, done_expected=True)
    assert st["score"] == round(8 / 18, 4) and b["share"] == pytest.approx(8 / 18) and b["share"] < 0.5


def test_a_reply_cut_before_any_visible_text_is_an_empty_reply_and_uses_a_reminder(lab):
    """What the task text says about thinking and the reply limit: no regenerate and no thinking-off attempt run on a
    cut (one call), the session gets an empty reply and answers with the EMPTY reminder; when it is not the last
    reply, the task is then graded as usual."""
    case = _case()
    ref = _ref(case)
    cut = R("", finish="length", reasoning="thinking " * 50, ctok=63488, rtok=63488)
    row, fed, ctx = _drive(case, [cut, R(ref[0]), R(ref[1])])
    assert ctx.calls == 3 and fed == ["", ref[0], ref[1]] and row["console"]["truncated_turns"] == 1
    reminder = row["tool_conversation"][3]["content"]
    assert reminder.startswith(tp.EMPTY_REMINDER)
    assert "a reply cut off at the token limit while thinking arrives empty" in reminder
    assert row["finish_reason"] == "stop" and row["score"] == 1.0
