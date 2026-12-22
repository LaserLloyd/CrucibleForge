"""Reading a transcript back: no stored reply is lost to its own characters or to one damaged line."""
from __future__ import annotations

import json

import pytest

from crucibleforge import config


@pytest.fixture
def results(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    return tmp_path


def _row(case, text="ok"):
    return {"bench_run_id": "r1", "case_id": case, "repeat": 0, "response": text}


@pytest.mark.parametrize("ch", ["\u2028", "\u2029", "\x85", "\x0b", "\x0c", "\x1c"])
def test_a_reply_with_a_unicode_line_break_survives(results, ch):
    config.append_transcript("m", _row("A", f"one{ch}two"))
    config.append_transcript("m", _row("B"))
    assert [r["response"] for r in config.load_transcripts("m")] == [f"one{ch}two", "ok"]


def test_a_line_cut_inside_a_character_costs_only_that_line(results, caplog):
    config.append_transcript("m", _row("A"))
    whole = json.dumps(_row("B", "caf\u00e9"), ensure_ascii=False).encode()
    with open(config.transcript_path("m"), "ab") as f:
        f.write(whole[:whole.index(b"\xc3") + 1])       # killed in the middle of the e-acute
    assert [r["case_id"] for r in config.load_transcripts("m")] == ["A"]
    config.append_transcript("m", _row("C"))
    assert [r["case_id"] for r in config.load_transcripts("m")] == ["A", "C"]
    assert "1 unreadable line(s) skipped" in caplog.text


@pytest.mark.parametrize("ch", ["\u2028", "\u2029", "\x85"])
def test_a_stored_line_with_a_raw_line_break_character_is_read_and_a_new_one_has_none(results, ch):
    """Files written before hold the character itself; new lines hold its escape, so a reader that uses
    ``str.splitlines`` finds the row too."""
    path = config.transcript_path("m")
    path.write_bytes((json.dumps(_row("OLD", f"a{ch}b"), ensure_ascii=False) + "\n").encode())
    config.append_transcript("m", _row("NEW", f"c{ch}d"))
    assert [r["response"] for r in config.load_transcripts("m")] == [f"a{ch}b", f"c{ch}d"]
    new = path.read_bytes().split(b"\n")[1].decode()
    assert new.splitlines() == [new] and json.loads(new)["response"] == f"c{ch}d"
