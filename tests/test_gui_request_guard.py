"""Who may talk to the GUI, and what a request can leave behind."""
from __future__ import annotations

import logging
import socket

import pytest
from _guiserver import Gui

TOKEN = "synthetic-token-0123456789"


@pytest.fixture
def gui(tmp_path, monkeypatch):
    made = []

    def make(token=None):
        made.append(Gui(tmp_path, monkeypatch, token))
        return made[-1]
    yield make
    for g in made:
        g.close()


EVIL = {"name": "evil", "base_url": "http://evil.example/v1", "api_key_env": "CF_TEST_KEY"}


@pytest.mark.parametrize("host", ["evil.example:8777", "evil.example", "127.0.0.1.evil.example", "", "[::1", "192.0.2.5:8777"])
def test_without_a_token_a_foreign_host_name_is_refused(gui, host):
    """DNS rebinding: the page's own name resolves to 127.0.0.1, so its request looks same-origin."""
    g = gui()
    assert g.req("POST", "/api/providers", EVIL, Host=host)[0] == 403
    assert g.req("GET", "/api/log?since=0", Host=host)[0] == 403
    assert g.req("GET", "/", Host=host)[0] == 403
    assert "evil" not in g.registry()["providers"]


@pytest.mark.parametrize("host", ["127.0.0.1:8777", "localhost:8777", "LOCALHOST", "[::1]:8777"])
def test_this_computers_own_names_work(gui, host):
    assert gui().req("GET", "/api/log?since=0", Host=host)[0] == 200


def test_with_a_token_any_name_works_and_the_token_decides(gui):
    g = gui(TOKEN)
    assert g.req("GET", "/api/log?since=0", Host="bench.example")[0] == 401
    assert g.req("GET", "/api/log?since=0", Host="bench.example", Cookie=f"crucibleforge_token={TOKEN}")[0] == 200


def test_the_token_leaves_the_address_bar_and_never_enters_the_log(gui, caplog):
    g = gui(TOKEN)
    with caplog.at_level(logging.DEBUG, logger="crucibleforge.gui"):
        code, head, _ = g.req("GET", f"/?token={TOKEN}")
    assert code == 303 and head["Location"] == "/"
    cookie = head["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert g.req("GET", "/", Cookie=cookie.split(";")[0])[0] == 200
    assert "token=[token]" in caplog.text and TOKEN not in caplog.text


def test_a_non_ascii_token_is_a_401_not_a_dropped_connection(gui):
    assert gui(TOKEN).req("GET", "/api/log?token=%C3%A9")[0] == 401


def test_a_negative_length_is_answered(gui):
    g = gui()
    with socket.create_connection(("127.0.0.1", g.port), timeout=5) as s:
        s.sendall(b"POST /api/stop HTTP/1.0\r\nHost: 127.0.0.1\r\nSec-Fetch-Site: same-origin\r\nContent-Length: -1\r\n\r\n")
        assert b" 400 " in s.recv(200)


def test_no_other_site_can_frame_the_page(gui):
    head = gui().req("GET", "/")[1]
    assert "frame-ancestors 'none'" in head["Content-Security-Policy"]
    assert "script-src" not in head["Content-Security-Policy"] and "default-src 'self'" in head["Content-Security-Policy"]


def test_cross_site_posts_stay_refused(gui):
    g = gui()
    assert g.req("POST", "/api/stop", {}, Sec_Fetch_Site="cross-site")[0] == 403
