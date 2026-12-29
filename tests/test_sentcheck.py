"""crucibleforge/sentcheck.py: the comparisons one by one, offline."""
from __future__ import annotations

import json

import pytest

from crucibleforge import ladder, runner, sentcheck

import _packrow as P

CID = "ZZ-STAGED-1"
CASE = {"id": CID, "category": "reasoning", "prompt": "What is 2+2?", "grader": "exact", "expected": "4"}


@pytest.fixture
def make(tmp_path, monkeypatch):
    """(provider settings) -> (branch, the case, a matching row)."""
    d = tmp_path / "ladder" / "work" / "reasoning"
    d.mkdir(parents=True)
    (d / "set-1.json").write_text(json.dumps({"cases": [CASE], "level": 1, "status": "staged", "budget": 4000}),
                                  encoding="utf-8")
    monkeypatch.setattr(ladder, "roots", lambda *a, **k: [tmp_path / "ladder"])

    def build(**provider):
        cfg = P.write_config(tmp_path / "models.yaml")
        data = json.loads(cfg.read_text(encoding="utf-8"))
        data["providers"]["p"].update(provider)
        cfg.write_text(json.dumps(data), encoding="utf-8")
        b = P.branch(cfg)
        return b, b.case(P.raw_case(CID))[0], P.good_row(b, CID)

    return build


def _why(b, case, row) -> list[str]:
    return [d for _s, d in sentcheck.sent_differences(row, case, b)]


def test_a_matching_row_has_no_differences(make):
    b, case, row = make()
    assert _why(b, case, row) == []


def test_the_protocol_alone_is_compared(make):
    b, case, row = make()
    row["protocol"] = {**row["protocol"], "reasoning_replay": not row["protocol"]["reasoning_replay"]}
    assert _why(b, case, row) == ["request protocol differs"]


@pytest.mark.parametrize("value", ["fixed", None])
def test_the_regime_is_compared(make, value):
    b, case, row = make()
    assert row["regime"] == "deployed"
    assert _why(b, case, {**row, "regime": value}) == ["regime differs"]


def test_a_row_without_a_regime_is_not_the_same(make):
    b, case, row = make()
    del row["regime"]
    assert _why(b, case, row) == ["the row records no regime"]


def test_a_reasoning_format_nobody_would_send_differs(make):
    b, case, row = make()
    assert _why(b, case, {**row, "reasoning_format": "deepseek"}) == ["reasoning_format differs"]


def test_on_a_rig_only_the_engines_own_reasoning_format_is_allowed(make):
    b, case, row = make(type="studioforge")
    fmt = runner.RIG_REASONING_FORMAT
    assert b.ctx.rig_reasoning_format() == fmt
    for value in (None, fmt):               # added only when the rig says the model thinks
        assert "reasoning_format differs" not in _why(b, case, {**row, "reasoning_format": value})
    assert "reasoning_format differs" in _why(b, case, {**row, "reasoning_format": "something-else"})


#: written out, so that a marker dropped from the engine's list fails here
MARKERS = ["smoke", "budget_rung", "recovery", "recovered", "reasoning_overflow", "thinking_fallback",
           "answered_thinking_off", "forfeit", "forfeited", "rerun", "probe", "replay", "dry", "dry_run", "not_reached",
           "ctx_refused", "drained", "stopped", "window", "spend_cap", "stream_cut", "failed", "early_stop",
           "context_overflow_possible"]


def test_the_marker_list_is_the_written_one():
    assert sorted(sentcheck.NOT_NORMAL) == sorted(MARKERS)


@pytest.mark.parametrize("marker", [*MARKERS, "publishable"])
def test_every_not_normal_marker_is_named(make, marker):
    b, case, row = make()
    value = False if marker == "publishable" else {"x": 1}
    assert any(marker in d and "not a normal scored run" in d for d in _why(b, case, {**row, marker: value}))


def test_a_reply_from_the_thinking_off_attempt_is_not_normal(make):
    b, case, row = make()
    got = _why(b, case, {**row, "empty_stop_retry": {"answered_thinking_off": True}})
    assert got == ["not a normal scored run: answered_thinking_off"]
    assert _why(b, case, {**row, "empty_stop_retry": {"answered_thinking_off": False}}) == []


def test_a_repeat_that_is_true_is_not_repeat_one(make):
    b, case, row = make()
    assert _why(b, case, {**row, "repeat": True}) == ["repeat is not a whole number: True"]
