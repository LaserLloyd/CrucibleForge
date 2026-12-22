"""The Models tab changes what its form shows and nothing else, and can never save a registry that no longer loads."""
from __future__ import annotations

import pytest
from _guiserver import Gui

from crucibleforge import config


@pytest.fixture
def gui(tmp_path, monkeypatch):
    g = Gui(tmp_path, monkeypatch)
    yield g
    g.close()


def _edit(gui, name, **over):
    """What the page sends for `edit` + `Save provider` with nothing else touched."""
    p = gui.registry()["providers"][name]
    return gui.req("POST", "/api/providers", {
        "name": name, "type": p["type"], "base_url": p["base_url"], "api_key_env": p.get("api_key_env", ""),
        "api_key": "", "concurrency": str(p.get("concurrency") or ""), "headers": None, **over})


@pytest.mark.parametrize("name", ["fake", "rig", "hosted"])
def test_saving_an_unchanged_form_changes_nothing(gui, name):
    before = gui.registry()
    assert _edit(gui, name)[0] == 200
    assert gui.registry() == before


def test_an_edit_keeps_the_rig_settings(gui):
    assert _edit(gui, "rig", base_url="http://127.0.0.1:10/v1/")[0] == 200
    p = gui.registry()["providers"]["rig"]
    assert p["base_url"] == "http://127.0.0.1:10/v1"
    assert p["lease"] is True and p["lease_devices"] == [0, 1] and p["headers"] == {"X-MCP-Pin": "${CF_TEST_PIN}"}
    assert "concurrency" not in p                       # still follows the server's slots


def test_emptying_the_key_name_removes_it(gui):
    assert _edit(gui, "hosted", api_key_env="")[0] == 200
    assert "api_key_env" not in gui.registry()["providers"]["hosted"]


def test_a_provider_a_judge_candidate_uses_cannot_be_deleted(gui):
    code, _, body = gui.req("POST", "/api/providers", {"name": "rig", "base_url": "x", "delete": True})
    assert code == 400 and "judge candidate pub/judge" in body["error"]
    config.load_config(gui.path)


@pytest.mark.parametrize("body,word", [
    ({"name": "b", "provider": "fake", "model_id": ""}, "model id missing"),
    ({"name": "a/b", "provider": "fake", "model_id": "m"}, "model name"),
    ({"name": "a,b", "provider": "fake", "model_id": "m"}, "comma"),
])
def test_a_model_that_would_break_the_registry_is_refused(gui, body, word):
    before = gui.path.read_bytes()
    code, _, out = gui.req("POST", "/api/models", body)
    assert code == 400 and word in out["error"]
    assert gui.path.read_bytes() == before


@pytest.mark.parametrize("url", ["", "ftp://x/v1", "localhost:1234/v1", "http://"])
def test_a_base_url_must_be_a_web_address(gui, url):
    code, _, out = gui.req("POST", "/api/providers", {"name": "n", "base_url": url})
    assert code == 400 and "must look like" in out["error"]


def test_a_refused_save_leaves_neither_file_nor_memory_changed(gui, monkeypatch):
    before = gui.path.read_bytes()
    code, _, out = gui.req("POST", "/api/providers", {"name": "n~judge", "base_url": "http://127.0.0.1:9/v1"})
    assert code == 400 and "reserved" in out["error"]
    assert gui.path.read_bytes() == before
    assert "n~judge" not in gui.httpd.RequestHandlerClass.app.cfg["providers"]


def test_a_rejected_or_missing_key_is_named(gui, monkeypatch):
    from crucibleforge.providers import Provider
    monkeypatch.setattr(Provider, "alive", lambda self: True)
    monkeypatch.setattr(Provider, "auth_wall", lambda self, probe=False: 401)
    monkeypatch.setattr(Provider, "list_models", lambda self, refresh=False: set())
    monkeypatch.delenv("CF_TEST_KEY", raising=False)
    note = gui.req("POST", "/api/providers/test", {"name": "hosted"})[2]["note"]
    assert "wants an API key: set $CF_TEST_KEY" in note and "restart it" in note
    monkeypatch.setenv("CF_TEST_KEY", "synthetic-value-not-a-key")
    note = gui.req("POST", "/api/providers/test", {"name": "hosted"})[2]["note"]
    assert "rejected the API key from $CF_TEST_KEY" in note and "synthetic-value" not in note
