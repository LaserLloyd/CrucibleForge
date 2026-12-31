"""A stream the server closes before any finish_reason or usage is a
transport failure (retried, then an ERRORED row), never an answer: on
2026-10-29 a MiniMax CZ13 row came back empty this way and was scored 0."""
import httpx
import pytest

from crucibleforge import api


def _serve(monkeypatch, body: str):
    def handler(request):
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})
    real = httpx.Client

    class _C(real):
        def __init__(self, *a, **k):
            k["transport"] = httpx.MockTransport(handler)
            super().__init__(*a, **k)
    monkeypatch.setattr(api.httpx, "Client", _C)


def _chunk(**delta):
    import json
    return "data: " + json.dumps({"model": "m", "choices": [{"delta": delta}]}) + "\n\n"


def test_a_stream_dropped_before_any_output_is_a_transport_error(monkeypatch):
    _serve(monkeypatch, ": keep-alive\n\ndata: {\"model\": \"m\", \"choices\": []}\n\n")
    with pytest.raises(api.TransportError, match="dropped"):
        api.stream_chat("http://x", "", "m", [], max_tokens=8)


def test_a_stream_dropped_mid_answer_is_a_transport_error(monkeypatch):
    _serve(monkeypatch, _chunk(reasoning_content="let me think") + _chunk(content="def f("))
    with pytest.raises(api.TransportError, match="dropped"):
        api.stream_chat("http://x", "", "m", [], max_tokens=8)


def test_a_finished_stream_is_an_answer(monkeypatch):
    import json
    done = "data: " + json.dumps({"model": "m", "choices": [{"delta": {}, "finish_reason": "stop"}]})
    _serve(monkeypatch, _chunk(content="42") + done + "\n\ndata: [DONE]\n\n")
    r = api.stream_chat("http://x", "", "m", [], max_tokens=8)
    assert r.response_text == "42" and r.finish_reason == "stop"


def test_usage_without_a_finish_reason_still_counts_as_finished(monkeypatch):
    import json
    tail = "data: " + json.dumps({"model": "m", "choices": [], "usage": {"completion_tokens": 1}})
    _serve(monkeypatch, _chunk(content="42") + tail + "\n\n")
    assert api.stream_chat("http://x", "", "m", [], max_tokens=8).response_text == "42"


def _usage(**choice):
    import json
    choices = [{"delta": {}, **choice}] if choice else []
    return "data: " + json.dumps({"model": "m", "choices": choices,
                                  "usage": {"prompt_tokens": 9, "completion_tokens": 50000}}) + "\n\n"


@pytest.mark.parametrize("thinking", [{"reasoning_content": "let me think"}, {"content": "<think>let me think"}])
@pytest.mark.parametrize("end", ["", "data: [DONE]\n\n"])
def test_a_token_count_does_not_turn_a_broken_off_call_into_an_answer(monkeypatch, thinking, end):
    """2027-01-01: reasoning, a token count, no answer and no finish_reason was stored as a scored 0."""
    _serve(monkeypatch, _chunk(**thinking) + _usage() + end)
    with pytest.raises(api.TransportError, match="stream dropped before a finish_reason"):
        api.stream_chat("http://x", "", "m", [], max_tokens=8)


@pytest.mark.parametrize("finish", ["length", "stop", "content_filter"])
def test_an_empty_reply_the_server_finished_is_still_the_models_result(monkeypatch, finish):
    _serve(monkeypatch, _chunk(reasoning_content="let me think") + _usage(finish_reason=finish) + "data: [DONE]\n\n")
    r = api.stream_chat("http://x", "", "m", [], max_tokens=8)
    assert r.finish_reason == finish and r.response_text == "" and r.completion_tokens == 50000
