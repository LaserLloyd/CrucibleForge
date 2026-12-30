"""Fixes found by the first end-to-end runs of staged bonus packs."""
from __future__ import annotations

import argparse
import json
import os

import pytest

from crucibleforge import cli, config, ladder
from crucibleforge.profiles import load_profile

STAGED_CASE = {"id": "ZZ-STAGED-1", "category": "reasoning", "prompt": "What is 2+2?",
               "grader": "exact", "expected": "4"}


@pytest.fixture(autouse=True)
def _restore_env():
    from crucibleforge import spend
    keys = (ladder.STAGED_ENV, spend.CAP_ENV, spend.RUN_CAP_ENV, "CRUCIBLEFORGE_RESULTS")
    keep = {k: os.environ.get(k) for k in keys}
    yield
    for k, v in keep.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    spend.reset()


@pytest.fixture
def staged_sets(tmp_path, monkeypatch):
    root = tmp_path / "ladder"
    d = root / "work" / "reasoning"
    d.mkdir(parents=True)
    (d / "set-1.json").write_text(json.dumps({"cases": [STAGED_CASE], "level": 1, "status": "staged",
                                              "budget": 12345}), encoding="utf-8")
    monkeypatch.setattr(ladder, "roots", lambda *a, **k: [root])
    monkeypatch.delenv(ladder.STAGED_ENV, raising=False)
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "scratch")
    return root


# ------------------------------------------------------------ A: run --include-staged --cases <staged id>

class _Ran(Exception):
    pass


def _selected_by_cmd_run(monkeypatch, ids):
    """The case list ``cmd_run`` hands to generation for ``--cases ids``."""
    seen = {}
    monkeypatch.setattr(cli, "_apply_profile_arg",
                        lambda args, cfg: (cfg, [], load_profile("bench", {})))
    monkeypatch.setattr(cli, "resolve_models", lambda cfg, m: [{"name": "m"}])
    monkeypatch.setattr(cli, "_refuse_fresh_with_filter", lambda a: None)
    monkeypatch.setattr(cli, "_unpriced_hosted", lambda cfg, e: [])

    def fail_fast(cfg, entries, **kw):
        return entries, {}
    monkeypatch.setattr(cli, "_fail_fast", fail_fast)
    monkeypatch.setattr(cli, "_settings_gate", lambda cfg, e: (e, {}))
    monkeypatch.setattr(cli, "_conformance_gate", lambda cfg, e, **kw: (e, {}))

    def guard(cases_cfg, entries, **kw):
        raise _Ran

    monkeypatch.setattr(cli, "_ProviderGuard", guard)
    real = cli.log.info

    def info(msg, *a):
        if msg.startswith("run: models="):
            seen["n"] = a[1]
        real(msg, *a)

    monkeypatch.setattr(cli.log, "info", info)
    from crucibleforge import adult_guard

    def refuse(cfg, entries, cases, only):
        seen["cases"] = list(cases)
    monkeypatch.setattr(adult_guard, "refuse_explicit", refuse)
    args = argparse.Namespace(cmd="run", models="m", categories=None, difficulty=None, cases=",".join(ids),
                              smoke=False, fresh=False, no_link_check=True, judge=None)
    with pytest.raises(_Ran):
        cli.cmd_run(args, {})
    return seen["cases"]


def test_run_takes_a_staged_case_id_with_the_flag(staged_sets, monkeypatch):
    monkeypatch.setenv(ladder.STAGED_ENV, "1")
    cases = _selected_by_cmd_run(monkeypatch, ["ZZ-STAGED-1"])
    assert [(c["id"], c["ladder_budget"], c["ladder"]) for c in cases] == [
        ("ZZ-STAGED-1", 12345, "work/reasoning#1")]


def test_run_still_refuses_a_staged_case_id_without_the_flag(staged_sets, monkeypatch):
    with pytest.raises(SystemExit, match="unknown case id"):
        _selected_by_cmd_run(monkeypatch, ["ZZ-STAGED-1"])


# ------------------------------------------------------------ B: a fresh --results dir is prepared

def _cli_report(results, monkeypatch, tmp_path, argv=("run", "--include-staged", "--models", "x")):
    """The real ``main``: ``--results <dir> <argv>`` with the command itself stubbed (no model is ever called)."""
    cfg = tmp_path / "cfg" / "models.yaml"
    cfg.parent.mkdir(exist_ok=True)
    cfg.write_text((config.EXAMPLE_CONFIG_PATH).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(config, "_CONFIG_RESULTS", [])
    monkeypatch.setattr(config, "RESULTS_DIR", config.RESULTS_DIR)
    seen = []
    for name in ("cmd_run", "cmd_all", "cmd_report"):
        monkeypatch.setattr(cli, name, lambda args, c: seen.append(1) or 0)
    with pytest.raises(SystemExit) as e:
        cli.main(["--config", str(cfg), "--results", str(results), *argv])
    return seen, e.value.code


@pytest.mark.parametrize("make", [False, True])
def test_a_fresh_results_dir_is_marked_scratch(tmp_path, monkeypatch, make):
    rd = tmp_path / "fresh"
    if make:
        rd.mkdir()
    seen, code = _cli_report(rd, monkeypatch, tmp_path)
    assert seen and code == 0
    assert (rd / config.SCRATCH_MARKER).exists()


def test_a_used_or_board_results_dir_is_still_refused(tmp_path, monkeypatch):
    used = tmp_path / "used"
    used.mkdir()
    (used / "notes.txt").write_text("x", encoding="utf-8")
    board = tmp_path / "cfg" / "results"        # the config's own results dir: the board, even when empty
    for rd in (used, board):
        seen, code = _cli_report(rd, monkeypatch, tmp_path)
        assert not seen and "--include-staged" in str(code)
        assert not (rd / config.SCRATCH_MARKER).exists()


# ------------------------------------------------------------ D: replies cut inside a task that still ended

def test_a_cut_reply_inside_a_finished_task_is_counted():
    from crucibleforge import disclosure
    row = {"case_id": "ZZ-STAGED-1", "repeat": 1, "grade": "pass", "score": 1.0, "finish_reason": "stop",
           "console": {"truncated_turns": 2}}
    fields = disclosure.row_fields(row)
    assert fields["replies_cut"] == 2 and fields["cut"] is False      # scoring's verdict is unchanged
    assert "replies_cut" not in disclosure.row_fields({"finish_reason": "stop", "console": {"truncated_turns": 0}})
    assert disclosure.row_fields({"finish_reason": "stop", "agent": {"truncated_turns": 3}})["replies_cut"] == 3


# ------------------------------------------------------------ E: over_budget on multi-turn rows is per reply

class _TwoWords:
    """A console family: two replies and the session ends."""

    class S:
        def __init__(self):
            self.state, self.turn, self.end = "running", 0, None

        def step_reply(self, reply):
            self.turn += 1
            if self.turn == 2:
                self.state, self.end = "stopped", "done"
            return "go on"

    def new_session(self, key):
        return self.S()

    def console_result(self, sess):
        return {"score": 1.0, "elements": []}


def _console_row(monkeypatch, reasoning):
    from crucibleforge import gen, runner
    from crucibleforge.api import ChatResult
    monkeypatch.setitem(gen.__dict__, "get", lambda name: _TwoWords())
    monkeypatch.setattr(runner, "row_budget", lambda *a, **k: 1000)
    monkeypatch.setattr(runner, "_prompt_tokens", lambda m: 10)
    it = iter(reasoning)

    class Ctx:
        def budget(self, k):
            return k

        def recover_for(self, c):
            return None

        def call(self, messages, **kw):
            return ChatResult(response_text="ok", reasoning_text="", finish_reason="stop", tool_calls=[],
                              prompt_tokens=10, completion_tokens=900, reasoning_tokens=next(it),
                              reasoning_tokens_source="server")

    case = {"id": "ZZ-CONSOLE", "system": "s", "prompt": "p", "console": {"family": "two", "key": "k"}}
    return runner._run_console_loop(case, {"case_id": case["id"]}, Ctx(), 1000, None, None)


def test_over_budget_counts_reply_by_reply(monkeypatch):
    from crucibleforge import disclosure
    within = _console_row(monkeypatch, [800, 900])              # 1,700 in all, each reply inside its 1,000
    assert disclosure.over_budget(within) is None
    past = _console_row(monkeypatch, [1300, 100])               # inside the total of 2,000, one reply past
    assert disclosure.over_budget(past) == 300
    old = {"max_tokens_sent": 1000, "metrics": {"reasoning_tokens": 2500, "reasoning_tokens_source": "server",
                                                "n_turns": 2}}  # no per-reply stamp: the total allowance
    assert disclosure.over_budget(old) == 500


# ------------------------------------------------------------ F: the log says what is sent

def test_the_reply_limit_log_says_what_is_sent(caplog):
    from crucibleforge import runner
    ctx = runner._Ctx.__new__(runner._Ctx)
    ctx.model_id = "m"
    with caplog.at_level("INFO"):
        for n in (128000, 128000, 8):
            ctx._log_limit(n)
    assert caplog.messages == ["m: sending max_tokens=128000"]


# ------------------------------------------------------------ review round

def test_run_takes_a_live_pack_case_id_without_the_flag(staged_sets, monkeypatch):
    """docs/PACKS.md: "To run one pack's questions by hand, pass its ids". A live generated pack was refused as unknown."""
    live = {**STAGED_CASE, "id": "ZZ-LIVE-1"}
    (staged_sets / "work" / "reasoning" / "set-2.json").write_text(
        json.dumps({"cases": [live], "level": 1, "budget": 4000}), encoding="utf-8")
    monkeypatch.delenv(ladder.STAGED_ENV, raising=False)
    cases = _selected_by_cmd_run(monkeypatch, ["ZZ-LIVE-1"])
    assert [c["id"] for c in cases] == ["ZZ-LIVE-1"]


# -- B: what a fresh --results dir may not be

def _refused(rd, monkeypatch, tmp_path):
    seen, code = _cli_report(rd, monkeypatch, tmp_path)
    assert not seen and "--include-staged" in str(code), code
    assert not (rd / config.SCRATCH_MARKER).exists()


def test_a_dir_the_environment_already_named_is_refused(tmp_path, monkeypatch):
    rd = tmp_path / "board"
    rd.mkdir()
    monkeypatch.setenv("CRUCIBLEFORGE_RESULTS", str(rd))
    _refused(rd, monkeypatch, tmp_path)


@pytest.mark.parametrize("live", ["config", "live_env", "results_env"])
def test_a_dir_inside_a_live_results_dir_is_refused(tmp_path, monkeypatch, live):
    board = tmp_path / "cfg" / "results" if live == "config" else tmp_path / "board"
    monkeypatch.setenv(config.LIVE_ENV, str(board) if live == "live_env" else "")
    if live == "results_env":
        monkeypatch.setenv("CRUCIBLEFORGE_RESULTS", str(board))
    _refused(board / "sub", monkeypatch, tmp_path)


def test_a_marked_dir_inside_a_live_results_dir_is_not_isolated(tmp_path, monkeypatch):
    monkeypatch.setenv(config.LIVE_ENV, str(tmp_path / "board"))
    sub = tmp_path / "board" / "sub"
    sub.mkdir(parents=True)
    (sub / config.SCRATCH_MARKER).write_text("x", encoding="utf-8")
    assert not config.staged_isolated(sub)


def _switches(rd, monkeypatch, own_log):
    monkeypatch.setenv("CRUCIBLEFORGE_RESULTS", str(rd))
    monkeypatch.setattr(config, "RESULTS_DIR", rd)
    cli._apply_process_switches(argparse.Namespace(include_staged=True, spend_cap_usd=None, results_fresh=True,
                                                   own_log=own_log))


@pytest.mark.parametrize("name", ["report.json", "transcripts_m.jsonl", "notes.txt"])
def test_nothing_is_marked_when_something_appeared_after_the_start(tmp_path, monkeypatch, name):
    rd = tmp_path / "late"
    own = config.claim_run_log(rd)                      # this command's own log is not "something"
    (rd / name).write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="--include-staged"):
        _switches(rd, monkeypatch, own)
    assert not (rd / config.SCRATCH_MARKER).exists()


def test_only_this_commands_own_log_may_be_in_a_fresh_dir(tmp_path, monkeypatch):
    theirs = tmp_path / "theirs"
    theirs.mkdir()
    (theirs / config.RUN_LOG).write_text("another command\n", encoding="utf-8")
    assert config.claim_run_log(theirs) is False        # already there: not ours to claim
    with pytest.raises(SystemExit, match="--include-staged"):
        _switches(theirs, monkeypatch, None)
    assert not (theirs / config.SCRATCH_MARKER).exists()
    ours = tmp_path / "ours"
    _switches(ours, monkeypatch, config.claim_run_log(ours))
    assert (ours / config.SCRATCH_MARKER).exists()


def test_a_log_that_appears_before_the_claim_is_refused(tmp_path, monkeypatch):
    rd = tmp_path / "raced"
    rd.mkdir()
    (rd / config.RUN_LOG).write_text("another command\n", encoding="utf-8")
    monkeypatch.setattr(cli, "_fresh_results", lambda *a: True)     # it looked empty a moment earlier
    _refused(rd, monkeypatch, tmp_path)


@pytest.mark.parametrize("command", ["all", "run", "report"])
def test_the_environment_switch_alone_prepares_no_dir(tmp_path, monkeypatch, command):
    monkeypatch.setenv(ladder.STAGED_ENV, "1")
    rd = tmp_path / "fresh"
    seen, code = _cli_report(rd, monkeypatch, tmp_path, argv=[command])
    assert not seen and "--include-staged" in str(code), code
    assert not (rd / config.SCRATCH_MARKER).exists()


def test_a_dir_the_environment_named_through_a_link_is_refused(tmp_path, monkeypatch):
    board = tmp_path / "board"
    board.mkdir()
    link = tmp_path / "link"
    link.symlink_to(board)
    monkeypatch.setenv("CRUCIBLEFORGE_RESULTS", str(link))
    _refused(board, monkeypatch, tmp_path)


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root writes anywhere; needs POSIX file permissions")
@pytest.mark.parametrize("sub", ["", "missing"])
def test_an_unwritable_results_dir_is_a_clean_refusal(tmp_path, monkeypatch, sub):
    ro = tmp_path / "ro"
    ro.mkdir()
    ro.chmod(0o500)
    try:
        _refused(ro / sub if sub else ro, monkeypatch, tmp_path)
    finally:
        ro.chmod(0o700)


# -- D / E on the scripted-tool and env loops

def _said(text="ok", finish="stop", reasoning=None):
    from crucibleforge.api import ChatResult
    return ChatResult(response_text=text, finish_reason=finish, served_model="m", reasoning_tokens=reasoning,
                      reasoning_tokens_source=None if reasoning is None else "server")


class _LoopCtx:
    reasoning_replay = False
    ctx_len = None

    def __init__(self, replies):
        self.replies = list(replies)

    def budget(self, n):
        return n

    def recover_for(self, case):
        return False

    def call(self, messages, **kw):
        return self.replies.pop(0)


def _tool_row(*replies):
    from crucibleforge import runner
    case = {"id": "T1", "category": "tooluse", "max_tokens": 1000, "system": "s", "tools": [],
            "tool_script": [{"user": f"say {i}", "expect_no_tool": True, "answer_contains": ["ok"]}
                            for i in range(len(replies))]}
    return runner._run_tool_loop(case, {}, _LoopCtx(replies), 1000, 0.0, 42)


def test_scripted_tool_rows_count_cut_replies():
    from crucibleforge import disclosure
    row = _tool_row(_said(finish="length"), _said())
    assert row["replies_cut"] == 1 and disclosure.row_fields(row)["replies_cut"] == 1
    assert row["finish_reason"] == "stop" and row["truncated"] is False      # scoring's verdict is unchanged
    assert "replies_cut" not in _tool_row(_said(), _said())


def test_scripted_tool_rows_stamp_the_overrun_per_reply():
    from crucibleforge import disclosure
    row = _tool_row(_said(reasoning=1400), _said(reasoning=100))
    assert row["reply_over_budget"] == 400 and disclosure.over_budget(row) == 400


def test_env_loop_rows_stamp_the_overrun_per_reply():
    from crucibleforge import disclosure, runner
    from test_codeenv import _case, _tc
    one = _said("", "tool_calls", reasoning=150)
    one.tool_calls = [_tc("read_file", path="calc/core.py")]
    two = _said("Done.", reasoning=10)
    row = runner._run_env_loop(_case(), {"case_id": "CB-F0"}, _LoopCtx([one, two]), 100, None, 1)
    assert row["reply_over_budget"] == 50 and disclosure.over_budget(row) == 50


def test_the_fallback_uses_the_smallest_recorded_limit():
    from crucibleforge import disclosure
    row = {"max_tokens_sent": 4000, "turn_budgets": [1000, 4000],
           "metrics": {"reasoning_tokens": 2500, "reasoning_tokens_source": "server", "n_turns": 2}}
    assert disclosure.over_budget(row) == 500


# -- F on a whole (faked) run

@pytest.mark.parametrize("rid,words", [(None, "1 job(s) to run for m"), ("abcd", "1 job(s) to re-run for m")])
def test_a_run_logs_the_limit_sent_and_names_re_runs_only(tmp_path, monkeypatch, caplog, rid, words):
    from crucibleforge import providers, runner, stopflag
    from crucibleforge.api import ChatResult
    stopflag.ABORT.clear()
    runner.STOP.clear()
    providers.clear_cache()
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    P = providers.Provider
    monkeypatch.setattr(P, "chat", lambda self, mid, messages, **kw: ChatResult(
        response_text="ok", finish_reason="stop", served_model="m"))
    monkeypatch.setattr(P, "alive", lambda self: True)
    monkeypatch.setattr(P, "list_models", lambda self, refresh=False: {"m"})
    cfg = {"defaults": {"context_length": 4096, "repeats": {}}, "judge": {"candidates": []}, "models": [],
           "providers": {"api": {"type": "openai", "base_url": "http://a.invalid/v1"}}}
    case = {"id": "C1", "category": "coding", "prompt": "x", "max_tokens": 640, "grader": "contains",
            "grader_config": {"needles": ["ok"]}}
    entry = {"name": "m", "model_id": "m", "provider": "api", "thinking": False}
    with caplog.at_level("INFO"):
        runner.run_models(cfg, [entry], [case], jobs_by_label={"m": {(rid, "C1", 1)}})
    providers.clear_cache()
    assert words in caplog.text
    assert "m: sending max_tokens=640" in caplog.text


# -- a render reads no stored row and failures.md is as before

def test_failures_md_reads_no_row_and_is_unchanged_with_and_without_pack_rows(staged_sets, tmp_path, monkeypatch):
    from crucibleforge import report
    monkeypatch.setenv(ladder.STAGED_ENV, "1")
    rd = tmp_path / "scratch"
    rd.mkdir(exist_ok=True)
    (rd / "transcripts_p.jsonl").write_text(json.dumps(
        {"case_id": "ZZ-STAGED-1", "category": "reasoning", "grade": "fail", "replies_cut": 2,
         "console": {"truncated_turns": 2}}) + "\n", encoding="utf-8")
    reads = []
    for mod, name in ((report, "load_transcripts"), (config, "load_transcripts"), (report, "board_filter")):
        monkeypatch.setattr(mod, name, lambda *a, **k: reads.append(a) or [])
    monkeypatch.setattr(report, "_cards", lambda *a: None)
    monkeypatch.setattr(report, "rank_labels", lambda labels, stats: labels)
    monkeypatch.setattr(report, "_family_overlap_note", lambda *a: "")
    stats = {l: {"scorecard": {}, "speed": {}, "n_rows": 0} for l in ("p", "q")}
    out = report.render_failures(["p", "q"], stats, {"models": []})
    assert out == "# CrucibleForge — failures and run details\n\nNo failures.\n"
    assert reads == []


def test_a_board_table_render_reads_no_stored_row(tmp_path, monkeypatch):
    from crucibleforge import boardcli, profiles, providers, report, runner, stopflag
    from crucibleforge.api import ChatResult
    stopflag.ABORT.clear()
    runner.STOP.clear()
    providers.clear_cache()
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    P = providers.Provider
    monkeypatch.setattr(P, "chat", lambda self, mid, messages, **kw: ChatResult(
        response_text="no", finish_reason="stop", served_model="m"))
    monkeypatch.setattr(P, "alive", lambda self: True)
    monkeypatch.setattr(P, "list_models", lambda self, refresh=False: {"m1", "m2"})
    entries = [{"name": n, "model_id": n, "provider": "api", "thinking": False} for n in ("m1", "m2")]
    cfg = {"defaults": {"context_length": 4096, "repeats": {}}, "judge": {"candidates": []}, "models": entries,
           "providers": {"api": {"type": "openai", "base_url": "http://a.invalid/v1"}}}
    prof = profiles.load_profile("bench45", cfg)
    cfg2, cases = profiles.apply_profile(prof, cfg)
    cfg2["defaults"]["context_length"] = 200_000
    std = next(c for c in cases if c["category"] not in ("perf", "longctx", "coding") and not c.get("chain_spec")
               and c.get("grader") in ("checks", "contains", "exact", "numeric") and not c.get("turns"))
    root = tmp_path / "ladder"
    (root / "work" / "reasoning").mkdir(parents=True)
    (root / "work" / "reasoning" / "set-1.json").write_text(
        json.dumps({"cases": [{**STAGED_CASE, "id": "ZZ-PACK-1", "grader_config": {"answer": "4"}}], "level": 1}), encoding="utf-8")
    monkeypatch.setattr(ladder, "roots", lambda *a, **k: [root])
    pack = ladder.set_cases(prof, "work/reasoning", 1)[0]
    for entry, run in zip(entries, ([std, pack], [std])):
        runner.run_models(cfg2, [entry], run, jobs_by_label={entry["name"]: {(None, c["id"], 1) for c in run}})
    providers.clear_cache()
    assert {r["case_id"] for r in config.load_transcripts("m1")} == {std["id"], pack["id"]}

    args = argparse.Namespace(public=False, profile="bench45", out=None)
    assert boardcli.cmd_add(args, cfg2, ["m1", "m2"]) == 0
    reads = []
    real = report.load_transcripts
    monkeypatch.setattr(report, "load_transcripts", lambda label: reads.append(label) or real(label))
    monkeypatch.setattr(config, "load_transcripts", lambda label: reads.append(label) or real(label))
    assert boardcli.cmd_render(args, cfg2) == 0
    assert reads == []
    assert "NSFW+ pack rows" not in (tmp_path / "failures.md").read_text(encoding="utf-8")


# -- the per-reply limit is the one that was sent

class _FlipCtx(_LoopCtx):
    """The model is found to think during its first reply: budgets are x4 from then on."""

    def __init__(self, replies):
        super().__init__(replies)
        self.factor = 1

    def budget(self, n):
        return n * self.factor

    def call(self, messages, **kw):
        self.factor = 4
        return super().call(messages, **kw)


def test_a_thinking_flip_during_a_call_does_not_raise_that_calls_limit():
    from crucibleforge import runner
    case = {"id": "T1", "category": "tooluse", "max_tokens": 1000, "system": "s", "tools": [],
            "tool_script": [{"user": "a", "expect_no_tool": True, "answer_contains": ["ok"]},
                            {"user": "b", "expect_no_tool": True, "answer_contains": ["ok"]}]}
    row = runner._run_tool_loop(case, {}, _FlipCtx([_said(reasoning=1400), _said(reasoning=100)]), 1000, 0.0, 42)
    assert row["reply_over_budget"] == 400


def test_a_thinking_flip_in_the_env_loop_does_not_raise_that_calls_limit():
    from crucibleforge import runner
    from test_codeenv import _case, _tc
    one = _said("", "tool_calls", reasoning=150)
    one.tool_calls = [_tc("read_file", path="calc/core.py")]
    row = runner._run_env_loop(_case(), {"case_id": "CB-F0"}, _FlipCtx([one, _said("Done.", reasoning=10)]),
                               100, None, 1)
    assert row["reply_over_budget"] == 50


def test_the_client_records_what_it_sent_on_the_reply():
    from types import SimpleNamespace

    from crucibleforge import runner
    sent = []

    def chat(model, messages, **kw):
        sent.append(kw["max_tokens"])
        return _said()

    ctx = runner._Ctx.__new__(runner._Ctx)
    ctx.__dict__.update(model_id="m", stall_s=None, max_wall_s=None, max_output=64000, cc_effort=None,
                        placement=None, thinking=True, unparsed_markers=0, provider=SimpleNamespace(chat=chat))
    r = ctx._chat([], max_tokens=128000)
    assert sent == [64000] and r.sent_limit == 64000
    row: dict = {}
    over = _said(reasoning=70000)
    over.sent_limit = 64000
    runner._stamp_reply_overrun(row, ctx, [over, over], [128000, 128000])
    assert row["reply_over_budget"] == 12000              # what was sent wins over the planned budget


def test_the_route_maximum_clamps_the_limit_compared_against():
    from types import SimpleNamespace

    from crucibleforge import runner
    row: dict = {}
    runner._stamp_reply_overrun(row, SimpleNamespace(max_output=1000), [_said(reasoning=1500)] * 2, [4000, 4000])
    assert row["reply_over_budget"] == 1000
