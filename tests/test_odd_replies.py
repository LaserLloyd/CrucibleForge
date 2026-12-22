"""One reply the harness cannot process costs one job, never the batch; a full disk stops it with a plain message."""
from __future__ import annotations

import errno
import json

import pytest

from crucibleforge import api, config, runner, stopflag
from crucibleforge.api import ChatResult
from crucibleforge.providers import Provider as _Provider

_REAL_CHAT = _Provider.chat

CASES = [{"id": f"C{i}", "category": "reasoning", "prompt": f"q{i}", "grader": "exact", "grader_config": {"answer": "ok"},
          "max_tokens": 64, "difficulty": "easy"} for i in range(1, 5)]


@pytest.fixture
def bench(tmp_path, monkeypatch):
    stopflag.ABORT.clear()
    runner.STOP.clear()
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "results")
    cfg = {"defaults": {"context_length": 32768, "repeats": {"reasoning": 1}, "early_stop": {"enabled": False}},
           "providers": {"p": {"type": "openai", "base_url": "http://127.0.0.1:9/v1", "concurrency": 1}},
           "judge": {"candidates": []},
           "models": [{"name": n, "provider": "p", "model_id": n, "thinking": False,
                       "price": {"input": 0, "output": 0}} for n in ("one", "two")]}
    from crucibleforge.providers import Provider
    monkeypatch.setattr(Provider, "alive", lambda self: True)
    monkeypatch.setattr(Provider, "chat", lambda self, mid, messages, **kw: ChatResult(
        response_text="ok", finish_reason="stop", served_model=mid, prompt_tokens=3, completion_tokens=2))

    def run(cases=CASES):
        return runner.run_models(cfg, cfg["models"], cases, skip_conformance=True)
    return run


def _odd_grader(monkeypatch, bad_ids):
    real = runner.grade

    def grade(view, case, *a, **k):
        if case["id"] in bad_ids:
            raise ValueError("Exceeds the limit (4300 digits) for integer string conversion")
        return real(view, case, *a, **k)
    monkeypatch.setattr(runner, "grade", grade)


def test_an_odd_reply_is_one_errored_row_and_the_run_goes_on(bench, monkeypatch):
    _odd_grader(monkeypatch, {"C2"})
    summary = bench()
    assert set(summary) == {"one", "two"} and not any(s.get("failed") for s in summary.values())
    for label in ("one", "two"):
        rows = {r["case_id"]: r for r in config.load_transcripts(label)}
        assert set(rows) == {"C1", "C2", "C3", "C4"}
        assert rows["C2"]["grade"] == "error" and "harness error on this reply" in rows["C2"]["error"]
        assert rows["C3"]["grade"] != "error"


def test_a_broken_harness_stops_the_model_not_the_batch(bench, monkeypatch):
    _odd_grader(monkeypatch, {c["id"] for c in CASES})
    summary = bench()
    assert set(summary) == {"one", "two"}
    assert all(s["failed"] and "inside CrucibleForge itself" in s["error"] for s in summary.values())


def test_a_full_disk_stops_with_a_plain_message(bench, monkeypatch, caplog):
    def full(label, row):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(runner, "append_transcript", full)
    summary = bench()
    assert set(summary) == {"one"}                      # nothing is sent for the second model
    assert summary["one"]["failed"] and "stopped by OSError" in summary["one"]["error"]
    assert "run the same command again" in caplog.text
    meta = json.loads((config.results_dir() / "meta_one.json").read_text(encoding="utf-8"))
    assert meta["failed"] is True


def test_half_an_emoji_never_reaches_the_file():
    assert api.clean_text("a\ud83d") == "a\ufffd"
    assert api.clean_text("\ud83d" + "\ude00") == "\U0001f600"
    assert api.clean_text("plain \u00e9 \U0001f600") == "plain \u00e9 \U0001f600"


def test_a_row_holding_half_an_emoji_is_stored(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    row = {"bench_run_id": "r", "case_id": "A", "repeat": 1, "tool_conversation": [{"content": "x\ud83d"}]}
    config.append_transcript("m", row)
    assert config.load_transcripts("m") == [row]


@pytest.mark.parametrize("deltas,args", [
    ([{"index": 0, "function": {"name": "f", "arguments": {"a": 1}}}], '{"a": 1}'),
    ([{"index": None, "function": {"name": "f", "arguments": '{"a"'}}, {"index": 0, "function": {"arguments": ": 1}"}}],
     '{"a": 1}'),
    (["junk", {"function": {"name": "f", "arguments": "{}"}}], "{}"),
])
def test_odd_tool_call_deltas_are_merged_not_raised(deltas, args):
    [call] = api._merge_tool_call_deltas(deltas)
    assert call["name"] == "f" and call["arguments"] == args


@pytest.fixture
def real_chat(bench, monkeypatch):
    """The real Provider.chat over a fake network call: ``replies(messages)`` returns a text or raises."""
    from crucibleforge.providers import Provider
    monkeypatch.setattr(Provider, "chat", _REAL_CHAT)

    def use(replies):
        def send(base_url, key, model, messages, **kw):
            return ChatResult(response_text=replies(messages), finish_reason="stop", served_model=model,
                              prompt_tokens=3, completion_tokens=2)
        monkeypatch.setattr(api, "stream_chat_retried", send)
    return use


def test_the_reply_that_could_not_be_processed_is_kept_on_its_row(bench, real_chat, monkeypatch):
    real_chat(lambda messages: "reply to " + messages[-1]["content"])
    _odd_grader(monkeypatch, {"C2"})
    bench()
    rows = {r["case_id"]: r for r in config.load_transcripts("one")}
    assert rows["C2"]["response"] == "" and rows["C2"]["unprocessed_reply"]["text"] == "reply to q2"
    assert "unprocessed_reply" not in rows["C1"]


def test_a_request_that_fails_never_gets_the_reply_of_an_earlier_case(bench, real_chat):
    def replies(messages):
        if messages[-1]["content"] == "q3":
            raise ValueError("a parser inside the client met something odd")
        return "reply to " + messages[-1]["content"]
    real_chat(replies)
    bench()
    row = {r["case_id"]: r for r in config.load_transcripts("one")}["C3"]
    assert row["grade"] == "error" and "unprocessed_reply" not in row


def test_a_failed_second_turn_never_gets_the_first_turns_reply(bench, real_chat):
    """Same case, same thread: the first turn's reply is not the reply that could not be processed."""
    def replies(messages):
        if messages[-1]["content"] == "second":
            raise ValueError("a parser inside the client met something odd")
        return "reply to the first turn"
    real_chat(replies)
    case = {"id": "M1", "category": "rp", "turns": ["first", "second"], "system": "s", "max_tokens": 64,
            "difficulty": "easy"}
    bench([case])
    rows = config.load_transcripts("one")
    bad = [r for r in rows if r.get("grade") == "error"]
    assert bad and "harness error on this reply" in bad[0]["error"]
    assert not [r for r in rows if "unprocessed_reply" in r]


def test_concurrent_jobs_keep_their_own_replies():
    import threading
    both, got = threading.Barrier(2), {}

    def job(n):
        api.note_reply(f"reply {n}")
        both.wait(10)
        got[n] = api.last_reply()
    ts = [threading.Thread(target=job, args=(n,)) for n in (1, 2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert got == {1: "reply 1", 2: "reply 2"}


def test_a_system_error_in_a_jobs_round_leaves_the_finished_runs_record(bench, monkeypatch, tmp_path):
    bench()
    meta = config.results_dir() / "meta_one.json"
    assert json.loads(meta.read_text(encoding="utf-8")).get("failed") is not True

    def busy(*a, **k):
        raise BlockingIOError(errno.EAGAIN, "Resource temporarily unavailable")
    monkeypatch.setattr(runner, "_run_one_model", busy)
    cfg = {"defaults": {"context_length": 32768, "repeats": {"reasoning": 1}, "early_stop": {"enabled": False}},
           "providers": {"p": {"type": "openai", "base_url": "http://127.0.0.1:9/v1"}}, "judge": {"candidates": []},
           "models": [{"name": "one", "provider": "p", "model_id": "one", "price": {"input": 0, "output": 0}}]}
    out = runner.run_models(cfg, cfg["models"], CASES, skip_conformance=True, jobs_by_label={"one": {(None, "C1", 1)}})
    assert out["one"]["failed"]
    assert json.loads(meta.read_text(encoding="utf-8")).get("failed") is not True
