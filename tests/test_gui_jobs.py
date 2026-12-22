"""GUI jobs hold the results folder's write lock, refuse what cannot work before it starts, and can be stopped early."""
from __future__ import annotations

import threading
import time

import pytest
from _guiserver import Gui

from crucibleforge import config, writelock
from crucibleforge.gui import server as srv


@pytest.fixture
def gui(tmp_path, monkeypatch):
    g = Gui(tmp_path, monkeypatch)
    monkeypatch.setattr(srv, "_bench_judge", lambda cfg: (cfg, None))
    yield g
    g.close()


def _wait_idle():
    for _ in range(200):
        if not srv.JOB.running():
            return
        time.sleep(0.02)
    raise AssertionError("the job did not end")


@pytest.fixture
def slow_judge(monkeypatch):
    import crucibleforge.judge as judge_mod
    import crucibleforge.report as report_mod
    go, calls = threading.Event(), []

    def run_judge(cfg, labels, **kw):
        calls.append(labels)
        go.wait(10)
        return {}
    monkeypatch.setattr(judge_mod, "run_judge", run_judge)
    monkeypatch.setattr(report_mod, "generate", lambda *a, **k: "")
    yield go, calls
    go.set()


def test_a_job_holds_the_write_lock_until_it_ends(gui, slow_judge):
    go, _ = slow_judge
    assert gui.req("POST", "/api/judge", {"models": ["alpha"]})[0] == 200
    lock = writelock.lock_path(config.results_dir())
    assert "gui (judge)" in lock.read_text(encoding="utf-8")
    code, _, body = gui.req("POST", "/api/judge", {"models": ["alpha"]})
    assert code == 409 and "already running" in body["error"]
    go.set()
    _wait_idle()
    held = writelock.acquire(config.results_dir(), "run")       # free again
    writelock.release(held)


def test_a_cli_run_on_the_same_folder_is_named_and_nothing_starts(gui, slow_judge, monkeypatch):
    _, calls = slow_judge

    def busy(results, command, say=None):
        writelock.lock_path(results).write_text("pid 4242 since 2026-12-22T10:00:00Z: crucibleforge all", encoding="utf-8")
        raise writelock.ResultsBusy(writelock.BUSY_EXIT)
    monkeypatch.setattr(writelock, "acquire", busy)
    code, _, body = gui.req("POST", "/api/judge", {"models": ["alpha"]})
    assert code == 409 and "pid 4242" in body["error"] and "try again" in body["error"]
    assert not calls and not srv.JOB.running()


def test_a_failing_job_frees_the_lock_and_shows_its_error(gui, monkeypatch):
    import crucibleforge.judge as judge_mod

    def boom(*a, **k):
        raise RuntimeError("judge unreachable")
    monkeypatch.setattr(judge_mod, "run_judge", boom)
    assert gui.req("POST", "/api/judge", {"models": ["alpha"]})[0] == 200
    _wait_idle()
    assert "judge unreachable" in srv.JOB.status()["error"]
    writelock.release(writelock.acquire(config.results_dir(), "run"))


def test_an_unpriced_hosted_model_is_refused_before_anything_starts(gui):
    code, _, body = gui.req("POST", "/api/run", {"models": ["cloudy"], "profile": "bench"})
    assert code == 400 and "no price is set" in body["error"] and "cloudy" in body["error"]
    assert not srv.JOB.running()


def test_stop_with_nothing_running_says_so(gui):
    code, _, body = gui.req("POST", "/api/stop", {})
    assert code == 409 and body["error"] == "nothing is running"


def test_a_stop_during_the_link_check_stops_the_run(gui, monkeypatch):
    from crucibleforge import preflight, runner
    checking, go, ran = threading.Event(), threading.Event(), []

    def link(cfg, entries):
        checking.set()
        go.wait(10)
    monkeypatch.setattr(preflight, "check_link_health", link)
    monkeypatch.setattr(runner, "run_models", lambda *a, **k: ran.append(1))
    code, _, body = gui.req("POST", "/api/run", {"models": ["alpha"], "profile": "bench", "smoke": True})
    assert code == 200, body
    assert checking.wait(10)
    assert gui.req("POST", "/api/stop", {})[0] == 200
    go.set()
    _wait_idle()
    runner.STOP.clear()
    assert not ran and srv.JOB.status()["result"]["stopped"]


def test_fresh_with_a_partial_selection_is_refused(gui):
    code, _, body = gui.req("POST", "/api/run", {"models": ["alpha"], "profile": "bench", "categories": ["tooluse"],
                                                 "fresh": True})
    assert code == 400 and "whole result set" in body["error"] and not srv.JOB.running()
