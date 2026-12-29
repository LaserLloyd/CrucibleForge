"""What one request carries, pinned as the engine has sent it: precedence on shared keys, engine-added fields and
headers, and the body's key order per protocol. The stored-row check builds its expectation from the same code."""
from __future__ import annotations

import json

import httpx
import pytest

from crucibleforge.providers import Provider

MESSAGES = [{"role": "user", "content": "x"}]
TOOLS = [{"type": "function", "function": {"name": "t", "parameters": {"type": "object", "properties": {}}}}]


class _Sent(BaseException):
    """Stops the call at the transport (a BaseException: nothing on the way retries or swallows it)."""


def _send(monkeypatch, provider: dict, **kw) -> tuple[dict, dict]:
    """(body, headers) of the one request a chat call would put on the wire."""
    got = {}

    def stream(self, method, url, *a, **k):
        got["body"] = k["json"] if k.get("json") is not None else json.loads(k["content"])
        got["headers"] = dict(k.get("headers") or {})
        raise _Sent

    monkeypatch.setattr(httpx.Client, "stream", stream)
    p = Provider(**{"name": "p", "type": "openai", "base_url": "http://127.0.0.1:9/v1", **provider})
    with pytest.raises(_Sent):
        p.chat("m", MESSAGES, max_tokens=8, **kw)
    return got["body"], got["headers"]


def test_the_callers_extra_body_is_sent_and_wins_a_shared_key(monkeypatch):
    body, _ = _send(monkeypatch, {"extra_body": {"shared": "provider", "own": 1}},
                    extra_body={"shared": "call", "from_call": 2})
    assert (body["shared"], body["own"], body["from_call"]) == ("call", 1, 2)


@pytest.mark.parametrize("where", ["provider", "call"])
def test_the_engines_reasoning_split_beats_a_configured_false(monkeypatch, where):
    off = {"reasoning_split": False}
    body, _ = _send(monkeypatch, {"reasoning_replay": True, **({"extra_body": off} if where == "provider" else {})},
                    **({"extra_body": off} if where == "call" else {}))
    assert body["reasoning_split"] is True


def test_without_replay_a_configured_reasoning_split_is_sent_as_written(monkeypatch):
    body, _ = _send(monkeypatch, {"extra_body": {"reasoning_split": False}})
    assert body["reasoning_split"] is False


def test_a_configured_routing_header_or_field_beats_the_engines(monkeypatch):
    route = {"cache_route_scope": "call"}
    _b, headers = _send(monkeypatch, {**route, "cache_route": "header:x-key", "headers": {"x-key": "mine"}})
    assert headers["x-key"] == "mine"
    _b, headers = _send(monkeypatch, {**route, "cache_route": "header:x-key"})
    assert headers["x-key"].startswith("cf-")
    body, _ = _send(monkeypatch, {**route, "cache_route": "body:session_id"}, extra_body={"session_id": "mine"})
    assert body["session_id"] == "mine"
    body, _ = _send(monkeypatch, {**route, "cache_route": "body:session_id"})
    assert body["session_id"].startswith("cf-")


def test_the_openai_body_key_order(monkeypatch):
    body, _ = _send(monkeypatch, {"reasoning_replay": True, "extra_body": {"p1": 1}, "cache_route": "body:session_id",
                                  "cache_route_scope": "call"},
                    extra_body={"c1": 2}, tools=TOOLS, temperature=0.5, top_p=0.9)
    assert list(body) == ["model", "messages", "max_tokens", "seed", "stream", "stream_options", "temperature",
                          "top_p", "tools", "p1", "c1", "reasoning_split", "session_id"]


def test_the_studioforge_body_key_order(monkeypatch):
    body, headers = _send(monkeypatch, {"type": "studioforge", "extra_body": {"p1": 1}}, extra_body={"c1": 2},
                          temperature=None, top_p=None)
    assert list(body) == ["model", "messages", "max_tokens", "seed", "stream", "stream_options", "priority", "p1",
                          "c1"]
    assert headers["X-SF-Client"] == "crucibleforge"


def test_the_anthropic_body_key_order(monkeypatch):
    body, _ = _send(monkeypatch, {"type": "anthropic", "extra_body": {"p1": 1}}, extra_body={"c1": 2}, tools=TOOLS)
    assert list(body) == ["model", "max_tokens", "cache_control", "tools", "messages", "stream"]
