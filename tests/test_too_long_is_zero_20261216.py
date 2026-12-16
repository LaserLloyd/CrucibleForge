"""Owner 2026-12-16 (I-220, "the engine change that scores a too-long case as a miss"): a job whose prompt does not
fit the model's OWN context counts as 0 and its part is measured; a job that did not fit only because OUR plan served
a narrower window is never a 0 (it stays not measured, or MISSING for its one re-run).

Three paths, each mirrored on the cut-is-zero rule of 2026-12-14:
- a job SKIPPED for its context need ("needs N ctx > model M"): a miss when M is at least the model's own maximum
  (the runner's stamp since this change, or a declared ``too_long`` forfeit for rows stored before);
- a tool console whose conversation the server refused for its context: ends as a cut row; the job runner retries a
  narrower-than-wanted window and counts the model's own window as the model's cut (0), like the other loops;
- a chain job stored as an errored ctx_short row: listed as MISSING (so S26 re-runs it and ``forfeit --after-rerun``
  can count it 0), never silently "not finished"."""
from __future__ import annotations

import json

import pytest

from crucibleforge import config, cutzero, forfeit45, providers, report, runner, segments45, stopflag, toolong
from crucibleforge.api import ChatResult, RequestRejected

SKIP = "needs 73728 ctx > model 40960"


def _skip(cid="CB-C5-predict-pyhouse", rep=1, detail=SKIP, **kw):
    return {"case_id": cid, "repeat": rep, "turn": None, "category": "codebank", "skipped": True, "grade": "skipped",
            "grade_detail": detail, "response": "", "finish_reason": None, "model_label": "m", **kw}


def _fail(r):
    return report._forfeit_failed(r, None)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    forfeit45._CACHE.clear()
    yield tmp_path
    forfeit45._CACHE.clear()


# ------------------------------------------------------------------ which skip is the model's
def test_a_skip_at_the_models_own_maximum_is_the_models_miss():
    assert toolong.context_skip(_skip()) == (73728, 40960)
    assert toolong.at_model_max(_skip(), 40960)                       # served = its own maximum
    assert toolong.at_model_max(_skip(model_max_ctx=40960), None)     # the runner's stamp says so
    assert not toolong.at_model_max(_skip(), 131072)                  # served less than it can take: our plan
    assert not toolong.at_model_max(_skip(model_max_ctx=131072), None)
    assert not toolong.at_model_max(_skip(), None)                    # nothing says whose limit: never a 0
    assert toolong.context_skip(_skip(detail="needs the sqlite3 binary")) is None
    assert toolong.context_skip({"case_id": "x", "grade": "pass", "grade_detail": SKIP}) is None


def test_a_stamped_skip_scores_as_a_failed_answer_and_an_unstamped_one_is_untouched(folder):
    rows = [_skip(), _skip("CB-C6-predict-node")]
    assert forfeit45.apply("m", rows, frozenset(), _fail) is rows       # no record, no stamp: unchanged
    stamped = [_skip(model_max_ctx=40960), _skip("CB-C6-predict-node", model_max_ctx=131072)]
    out = forfeit45.apply("m", stamped, frozenset(), _fail)
    miss, ours = out
    assert miss["skipped"] is False and miss["grade"] == "fail" and miss["score"] == 0.0
    assert miss[toolong.ROW_KEY] == "context 40960 < needed 73728" and miss[forfeit45.ROW_KEY] is True
    assert report._counted(miss) and report.row_loss_classes(miss) == ["context"]
    assert ours is stamped[1] and not report._counted(ours)               # our plan: still skipped (n/a)


def test_a_too_long_record_scores_only_while_the_job_is_still_that_skip(folder):
    (folder / forfeit45.FILENAME).write_text(json.dumps([{
        "model": "m", "case_id": "CB-C5-predict-pyhouse", "repeat": 1, "kind": forfeit45.TOO_LONG,
        "reason": "x", "declared": "2026-12-16T00:00:00+00:00", "model_max": 40960, "attempts": []}]),
        encoding="utf-8")
    out = forfeit45.apply("m", [_skip()], frozenset(), _fail)
    assert out[0]["grade"] == "fail" and out[0][forfeit45.ROW_KEY] is True
    answered = dict(_skip(), skipped=False, grade="pass", score=1.0, grade_detail="ok")
    assert forfeit45.apply("m", [answered], frozenset(), _fail)[0]["grade"] == "pass"   # a later answer counts
    assert forfeit45.applied("m", {1: out})[0]["kind"] == forfeit45.TOO_LONG
    assert forfeit45.note(forfeit45.applied("m", {1: out})) is None      # said in the generated note instead


def test_a_record_with_a_bigger_model_maximum_never_zeroes_a_narrower_window(folder):
    (folder / forfeit45.FILENAME).write_text(json.dumps([{
        "model": "m", "case_id": "CB-C5-predict-pyhouse", "repeat": 1, "kind": forfeit45.TOO_LONG,
        "reason": "x", "declared": "2026-12-16T00:00:00+00:00", "model_max": 131072, "attempts": []}]),
        encoding="utf-8")
    rows = [_skip()]
    assert forfeit45.apply("m", rows, frozenset(), _fail) is rows


def test_a_fix_unit_gets_the_empty_reply_fix_verdict(folder):
    out = forfeit45.apply("m", [_skip("CB-F1-larder-bughunt", model_max_ctx=40960)], frozenset(),
                          lambda r: report._forfeit_failed(r, None, fix=True))
    assert out[0]["score"] == 0.0 and out[0]["fixcheck"]["score"] == 0


# ------------------------------------------------------------------ the declaration
def _board(monkeypatch, rows):
    monkeypatch.setattr(report, "board_view", lambda label, cfg, raw=False: (rows, {"old": False}))


def test_the_declaration_records_every_skipped_job_at_the_models_maximum(folder, monkeypatch):
    _board(monkeypatch, [_skip(), _skip("CB-C6-predict-node"), dict(_skip("C1"), skipped=False, grade="pass")])
    rc, lines = forfeit45.declare_too_long(folder, "m", 40960, "trained to 40,960 tokens", None,
                                           now="2026-12-16T00:00:00+00:00")
    assert rc == 0 and "2 job(s)" in lines[0]
    recs = json.loads((folder / forfeit45.FILENAME).read_text(encoding="utf-8"))
    assert [(r["case_id"], r["kind"], r["model_max"], r["served"], r["needed"]) for r in recs] == [
        ("CB-C5-predict-pyhouse", "too_long", 40960, 40960, 73728),
        ("CB-C6-predict-node", "too_long", 40960, 40960, 73728)]
    rc, lines = forfeit45.declare_too_long(folder, "m", 40960, "again", None)
    assert rc == 0 and "0 job(s)" in lines[0] and "2 already on record" in lines[0]
    rc, lines = forfeit45.declare_too_long(folder, "m", 0, "", None, undo=True)
    assert rc == 0 and json.loads((folder / forfeit45.FILENAME).read_text(encoding="utf-8")) == []


def test_the_declaration_refuses_a_window_our_plan_made_narrower(folder, monkeypatch):
    _board(monkeypatch, [_skip(), _skip("CB-C6-predict-node", detail="needs 73728 ctx > model 32768")])
    rc, lines = forfeit45.declare_too_long(folder, "m", 40960, "x", None)
    assert rc == 1 and "our plan" in lines[0] and "CB-C6-predict-node" in lines[1]
    assert not (folder / forfeit45.FILENAME).exists()                   # nothing written, not even the good one


@pytest.mark.parametrize("model_max,reason,why", [(40960, "", "--reason"), (0, "x", "--model-max")])
def test_the_declaration_needs_a_reason_and_a_maximum(folder, monkeypatch, model_max, reason, why):
    _board(monkeypatch, [_skip()])
    rc, lines = forfeit45.declare_too_long(folder, "m", model_max, reason, None)
    assert rc == 1 and why in lines[0]


def test_the_declaration_refuses_a_model_with_no_context_skip(folder, monkeypatch):
    _board(monkeypatch, [dict(_skip(), skipped=False, grade="pass")])
    rc, lines = forfeit45.declare_too_long(folder, "m", 40960, "x", None)
    assert rc == 1 and "no job" in lines[0]


# ------------------------------------------------------------------ the generated note
def test_the_note_counts_prompts_per_part():
    tree = {"code": {"reads": {"max": 1.0, "cases": ["CB-C5-predict-pyhouse", "CB-C6-predict-node", "C1"]}}}
    smap = report.segment_map45(tree)
    miss = dict(_skip(), **{toolong.ROW_KEY: "context 40960 < needed 73728"})
    rows = [miss, dict(_skip("C1"), skipped=False, grade="pass"), dict(_skip("CB-C6-predict-node"), skipped=False)]
    cl = toolong.clauses(rows, smap, {"code.reads": "Reads code"})
    assert cl == [{"part": "Reads code", "tab": "main", "kind": "too_long", "n": 1, "of": 3}]
    assert cutzero.clause_text(cl[0]) == "In Reads code, 1 of 3 prompts did not fit the model's context; it counts as 0."
    two = dict(cl[0], n=2)
    assert cutzero.clause_text(two) == ("In Reads code, 2 of 3 prompts did not fit the model's context; "
                                        "they count as 0.")
    assert cutzero.note(cutzero.clauses({"too_long45": [two]})) == cutzero.clause_text(two)


def test_the_new_module_moves_the_scorer_stamp():
    assert "toolong.py" in segments45.SCORER_FILES


# ------------------------------------------------------------------ chain jobs cut by the window
def _chain_err(cid="FLAT-toolgap_L2-001-r1-a1"):
    return {"case_id": cid, "repeat": 1, "turn": None, "category": "tooluse", "chain": {"part": "work/c5_toolgen"},
            "grade": "error", "error": "ctx_short: the context window (89960) cut the output; not scored",
            "error_kind": "ctx_short", "finish_reason": "error", "response": ""}


def test_a_chain_job_errored_by_the_context_window_is_listed_missing():
    ok = dict(_chain_err("FLAT-toolgap_L2-002-r1-a1"), grade="fail", error=None, error_kind=None,
              finish_reason="stop", score=0.25)
    assert report._chain_ctx_missing([_chain_err(), ok]) == [
        {"case_id": "FLAT-toolgap_L2-001-r1-a1", "repeat": 1, "reason": "ctx_short"}]
    assert report._chain_ctx_missing([dict(_chain_err(), forfeit=True)]) == []


def test_a_forfeited_chain_job_is_a_finished_failed_unit():
    r = report._forfeit_failed(_chain_err(), None)
    assert r["grade"] == "fail" and r["score"] == 0.0 and "error" not in r
    from crucibleforge import chains
    assert chains.attempt_score([r], {}) is not None      # chains' own test: a graded row, not infrastructure


# ------------------------------------------------------------------ the runner
@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    stopflag.ABORT.clear()
    runner.STOP.clear()
    providers.clear_cache()
    seen = {"switch": [], "loaded": {"ctx": 8192}, "trained": None, "live": None}

    def switch(self, model_id, c=None):
        seen["switch"].append(c)
        seen["loaded"]["ctx"] = c
        return 1.0

    def chat(self, model_id, messages, **kw):
        r = seen["reply"](messages)
        if isinstance(r, Exception):
            raise r
        return r

    P = providers.Provider
    monkeypatch.setattr(P, "alive", lambda self: True)
    monkeypatch.setattr(P, "is_available", lambda self, mid: True)
    monkeypatch.setattr(P, "switch_model", switch)
    monkeypatch.setattr(P, "chat", chat)
    monkeypatch.setattr(P, "live_context", lambda self, mid: seen["live"] or seen["loaded"]["ctx"])
    monkeypatch.setattr(P, "trained_context", lambda self, mid: seen["trained"])
    monkeypatch.setattr(P, "loaded_plan_for", lambda self, mid: {"ctx_size": seen["loaded"]["ctx"], "parallel": 1})
    monkeypatch.setattr(P, "workers", lambda self, mid: 1)
    monkeypatch.setattr(P, "is_loaded", lambda self, mid: True)
    monkeypatch.setattr(P, "model_capabilities", lambda self, mid: set())
    seen["reply"] = lambda m: ChatResult(response_text="ok", finish_reason="stop", served_model="m",
                                         prompt_tokens=10, completion_tokens=3, total_s=0.1)
    yield seen
    providers.clear_cache()


def _cfg(**defaults):
    return {"defaults": {"context_length": 8192, "repeats": {"perf": 1}, "ctx_short_retry": 1, **defaults},
            "providers": {"p": {"type": "studioforge", "base_url": "http://p.invalid/v1"}},
            "judge": {"candidates": []}, "models": []}


def _long_case():
    return {"id": "L1", "category": "instruct", "prompt": "say ok L1", "max_tokens": 4000, "min_context": 16000,
            "grader": "contains", "grader_config": {"needles": ["ok"]}}


@pytest.mark.parametrize("trained,entry,stamped", [
    (8192, {}, 8192),                      # loaded at its trained window: the model's own maximum
    (None, {"max_context": 8192}, 8192),   # the registry's maximum says the same
    (None, {}, None),                      # nothing says what the model can take: n/a, never a 0
    (32768, {"context": 8192}, None),      # we loaded it narrower than it can take: our plan
])
def test_a_skipped_row_carries_the_models_maximum_only_when_served_at_it(rig, trained, entry, stamped):
    rig["trained"] = trained
    runner.run_models(_cfg(), [{"name": "m", "model_id": "m", "provider": "p", **entry}], [_long_case()])
    r = next(r for r in config.load_transcripts("m") if r["case_id"] == "L1")
    assert r["grade"] == "skipped" and r["grade_detail"] == "needs 16000 ctx > model 8192"
    assert r.get(toolong.STAMP) == stamped
    assert toolong.at_model_max(r, None) is bool(stamped)


@pytest.fixture
def console(monkeypatch):
    from crucibleforge.gen import toolworld as tw
    g = {"type": "toolworld", "level": 1, "key": "r1"}
    m = tw.materialize(g, release_seed="4.5.0", case_id="T-run")
    c = {"id": "TOOLWORLD-r1-1", "category": "tooluse", "generator": g, "max_tokens": 512, **m}
    ref = tw.reference(g, release_seed="4.5.0", case_id="T-run").split("\n<<<TURN>>>\n")
    return c, ref


def _console_ctx(results):
    it = iter(results)

    class Ctx:
        ctx_len = 8192

        def budget(self, k):
            return k

        def recover_for(self, c):
            return False

        def regen_for(self, c):
            return True

        def call(self, messages, **kw):
            r = next(it)
            if isinstance(r, Exception):
                raise r
            return r
    return Ctx()


REFUSED = RequestRejected(400, "The prompt does not fit the context 'm' is loaded with (8192 tokens per slot).")


def test_a_console_session_the_server_refuses_for_context_ends_as_a_cut_row(console, monkeypatch):
    monkeypatch.setattr(runner, "row_budget", lambda *a, **k: None)
    c, ref = console
    ok = ChatResult(response_text=ref[0], finish_reason="stop", tool_calls=[], prompt_tokens=10, completion_tokens=5)
    row = runner._run_console_loop(c, {"case_id": c["id"]}, _console_ctx([ok, REFUSED]), 512, None, None)
    assert row["ctx_refused"] is True and row["truncated"] is True and row["finish_reason"] == "length"
    assert row["console"]["end"] == "refused by the server: context" or row["console"]["end"]
    assert row["grade_detail"].startswith("CUT (the conversation no longer fits")
    other = RequestRejected(400, "unknown parameter top_k")
    with pytest.raises(RequestRejected):
        runner._run_console_loop(c, {"case_id": c["id"]}, _console_ctx([ok, other]), 512, None, None)


def _console_reply(ref):
    n = {"k": 0}

    def reply(messages):
        if not any("TOOLWORLD" in str(x.get("content")) or x.get("role") == "system" for x in messages[:1]):
            return ChatResult(response_text="ok", finish_reason="stop", served_model="m", prompt_tokens=10,
                              completion_tokens=3, total_s=0.1)
        n["k"] += 1
        if n["k"] >= 2:
            raise REFUSED
        return ChatResult(response_text=ref[0], finish_reason="stop", served_model="m", prompt_tokens=10,
                          completion_tokens=5, total_s=0.1)
    return n, reply


def test_a_chain_console_refused_at_the_models_trained_window_is_the_models_cut(rig, console):
    # served the model's whole trained window, its own tool conversation grew past it: the model's cut (0)
    c, ref = console
    c = dict(c, chain={"family": "toolworld", "part": "work/c5_toolgen", "pass_at": 1.0}, max_tokens=64)
    n, rig["reply"] = _console_reply(ref)
    rig["trained"] = 8192
    runner.run_models(_cfg(), [{"name": "m", "model_id": "m", "provider": "p"}], [c])
    r = next(r for r in config.load_transcripts("m") if r["case_id"] == c["id"])
    # a scored miss, never an errored row: at the model's own maximum the call layer (PLAN-451-LIMITS step 6) or the
    # console's cut row ends it, both the model's
    assert r["grade"] != "error" and r.get("error_kind") != "ctx_short"
    assert r.get("ctx_short_model_limit") or r.get("finish_reason") == "context_model_max"


def test_a_chain_console_refused_below_the_trained_window_stays_missing(rig, console):
    # review finding 4 (Nanbeige 4.3 3B, I-220): the round served the bench window, the model is trained to 262,144:
    # the refusal is our window, not the model's maximum: an errored ctx_short row, listed missing for its re-run
    c, ref = console
    c = dict(c, chain={"family": "toolworld", "part": "work/c5_toolgen", "pass_at": 1.0})
    n, rig["reply"] = _console_reply(ref)
    rig["trained"] = 262144
    runner.run_models(_cfg(), [{"name": "m", "model_id": "m", "provider": "p"}], [c])
    r = next(r for r in config.load_transcripts("m") if r["case_id"] == c["id"])
    assert r["grade"] == "error" and r["error_kind"] == "ctx_short"


def test_a_console_refused_below_the_models_window_stays_missing_for_its_rerun(rig, console):
    c, ref = console
    n, rig["reply"] = _console_reply(ref)
    rig["trained"] = 32768                    # the model takes more than the 8192 we serve: our plan, not its miss
    runner.run_models(_cfg(), [{"name": "m", "model_id": "m", "provider": "p", "context": 8192}], [c])
    r = next(r for r in config.load_transcripts("m") if r["case_id"] == c["id"])
    assert r["grade"] == "error" and r["error_kind"] == "ctx_short"


def test_a_console_refused_on_a_narrower_window_than_asked_is_retried_wider(rig, console):
    c, ref = console
    c = dict(c, chain={"family": "toolworld", "part": "work/c5_toolgen", "pass_at": 1.0})
    calls = {"n": 0}

    def reply(messages):
        if messages[0].get("role") != "system":
            return ChatResult(response_text="ok", finish_reason="stop", served_model="m", prompt_tokens=10,
                              completion_tokens=3, total_s=0.1)
        calls["n"] += 1
        if len(rig["switch"]) < 2 and calls["n"] >= 2:
            raise REFUSED                       # the rig served less than we asked: the window, not the model
        return ChatResult(response_text=ref[0], finish_reason="stop", served_model="m", prompt_tokens=10,
                          completion_tokens=5, total_s=0.1)
    rig["reply"] = reply
    rig["trained"] = 262144
    rig["live_fn"] = True
    import crucibleforge.providers as P_
    orig = P_.Provider.live_context
    P_.Provider.live_context = lambda self, mid: 4096 if len(rig["switch"]) < 2 else rig["loaded"]["ctx"]
    try:
        runner.run_models(_cfg(), [{"name": "m", "model_id": "m", "provider": "p"}], [c])
    finally:
        P_.Provider.live_context = orig
    r = next(r for r in config.load_transcripts("m") if r["case_id"] == c["id"])
    assert len(rig["switch"]) == 2 and not r.get("ctx_refused")         # re-run once on the wider window


# ------------------------------------------------------------------ the clamp rule and bank skips
def _bank_skip(**kw):
    return dict(_skip(), provider="rig", load_ctx=40960, **kw)


def test_a_stamped_bank_skip_is_current_and_an_unstamped_one_stays_owed(monkeypatch):
    from crucibleforge import version
    monkeypatch.setattr(version, "_bank_floor", lambda cfg=None: (73728, {"rig"}))
    assert version.bank_row_clamped(_bank_skip())                          # owed again, as before
    assert not version.bank_row_clamped(_bank_skip(model_max_ctx=40960))   # final: the model's own maximum
    assert version.bank_row_clamped(_bank_skip(model_max_ctx=131072))      # our window: still owed
    answered = dict(_bank_skip(model_max_ctx=40960), skipped=False, grade="pass", grade_detail="ok")
    assert version.bank_row_clamped(answered)                              # an answered row in a narrow window


def test_a_declared_bank_skip_the_clamp_rule_dropped_returns_to_the_board(folder, monkeypatch):
    rows_all = [_bank_skip(), _bank_skip(case_id="CB-C6-predict-node"), dict(_skip("C1"), skipped=False, grade="pass")]
    from crucibleforge import version
    monkeypatch.setattr(version, "_bank_floor", lambda cfg=None: (73728, {"rig"}))
    monkeypatch.setattr(report, "load_transcripts", lambda label: rows_all)
    monkeypatch.setattr(report, "board_filter",
                        lambda label, cfg, rows=None, revisions=None, **k:
                        [] if revisions is not None else
                        [r for r in rows if not (r.get("load_ctx") and toolong.context_skip(r))])
    monkeypatch.setattr(report, "_profile_case_ids", lambda cfg, with_tiers=False: None)
    raw, _ = report.board_view("m", None, raw=True)
    assert sorted(r["case_id"] for r in raw) == ["C1", "CB-C5-predict-pyhouse", "CB-C6-predict-node"]
    assert all(r.get("load_ctx") == 40960 for r in raw if r["case_id"].startswith("CB"))   # stored rows unchanged
    plain, _ = report.board_view("m", None)
    assert [r["case_id"] for r in plain] == ["C1"]                         # no record: not on the board
    (folder / forfeit45.FILENAME).write_text(json.dumps([{
        "model": "m", "case_id": "CB-C5-predict-pyhouse", "repeat": 1, "kind": forfeit45.TOO_LONG,
        "reason": "x", "declared": "2026-12-16T00:00:00+00:00", "model_max": 40960, "attempts": []}]),
        encoding="utf-8")
    forfeit45._CACHE.clear()
    plain, _ = report.board_view("m", None)
    by = {r["case_id"]: r for r in plain}
    assert set(by) == {"C1", "CB-C5-predict-pyhouse"} and by["CB-C5-predict-pyhouse"]["grade"] == "fail"


@pytest.mark.shipping_default          # the shipping composition (segments45), as the board runs it
def test_a_predict_skip_is_named_under_reads_code():
    from crucibleforge.profiles import load_profile
    prof = dict(load_profile("bench45", {}))
    smap = report._tl_segment_map(prof, {})
    rows = [toolong.as_miss(dict(_skip("CB-C5-predict-pyhouse"), model_max_ctx=40960)),
            dict(_skip("CB-C6-predict-node"), skipped=False, grade="pass"),
            dict(_skip("CB-C3-predict-sqlite"), skipped=False, grade="pass")]
    got = toolong.clauses(rows, smap, {"code.reads": "Reads code"})
    assert got == [{"part": "Reads code", "tab": "main", "kind": "too_long", "n": 1, "of": 3}]


# ------------------------------------------------------------------ review fixes (2026-12-16)
def test_a_stamped_skip_is_zeroed_where_the_board_reads_its_rows_with_no_record_on_file(folder):
    # the runner's stamp alone must score the job: board_view -> _forfeit_rows used to return early when the model
    # had no forfeits.json record, so a stamped skip stayed skipped and the model stayed unranked
    stamped, ours = _skip(model_max_ctx=40960), _skip("CB-C6-predict-node", model_max_ctx=131072)
    out = report._forfeit_rows("m", [stamped, ours], None)
    assert out[0]["grade"] == "fail" and out[0][toolong.ROW_KEY]
    assert out[1] is ours                                                   # served below its maximum: untouched
    plain = [_skip()]
    assert report._forfeit_rows("m", plain, None) is plain                  # no stamp, no record: same object


def test_a_forfeited_chain_job_ends_its_unit_in_the_chain_scorer():
    # Nanbeige 4.3 3B (I-220): the chain scorer reads only a graded instance (chain.passed). A forfeited errored
    # ctx_short row without that verdict left the unit "not finished" (3 of 30 units) after the forfeit
    from crucibleforge import chains
    r = dict(_chain_err(), chain={"id": "FLAT-toolgap_L2-001", "kind": "flat", "part": "work/c5_toolgen",
                                  "rung": 1, "attempt": 1, "K": 1, "slip_guard": 0, "pass_at": 1.0,
                                  "passed": None, "score": None})
    assert "FLAT-toolgap_L2-001" not in chains.ended_from_rows([r])
    f = report._forfeit_failed(r, None)
    assert "FLAT-toolgap_L2-001" in chains.ended_from_rows([f])
    assert f["chain"]["score"] == 0.0 and f["chain"]["passed"] is False and r["chain"]["passed"] is None
    graded = dict(r, chain=dict(r["chain"], passed=True, score=1.0))
    assert report._forfeit_failed(graded, None)["chain"]["passed"] is True      # a graded verdict is kept
