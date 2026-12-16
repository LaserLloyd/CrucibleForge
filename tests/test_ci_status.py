"""scripts/ci_status.py: is the CI of this exact commit green?

Driven against a small HTTP server on an ephemeral loopback port that serves
canned GitHub-shaped JSON. Repository names here are invented.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from _fakesf import FakeStudioForge

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ci_status", ROOT / "scripts" / "ci_status.py")
ci_status = importlib.util.module_from_spec(_spec)
sys.modules["ci_status"] = ci_status
_spec.loader.exec_module(ci_status)

REPO = "example-org/example-repo"
SHA = "a" * 40
RUNS = f"/repos/{REPO}/actions/runs"


def run_entry(rid, status="completed", conclusion="success", started="2026-01-01T10:00:00Z",
              name="CI", sha=SHA):
    return {"id": rid, "name": name, "status": status, "conclusion": conclusion,
            "head_sha": sha, "head_branch": "dev", "run_started_at": started,
            "created_at": started}


def job(name, conclusion):
    return {"name": name, "status": "completed", "conclusion": conclusion}


@pytest.fixture
def api():
    with FakeStudioForge() as srv:
        yield srv


def ask(api, capsys, *extra):
    code = ci_status.main([SHA, "--repo", REPO, "--api", api.url, *extra])
    return code, capsys.readouterr().out


def test_success_exits_0(api, capsys):
    api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(1)]})
    code, out = ask(api, capsys)
    assert code == 0 and "green" in out
    assert f"head_sha={SHA}" in api.requests[0]["path"]


def test_failure_names_the_failed_job(api, capsys):
    api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(7, conclusion="failure")]})
    api.route("GET", f"{RUNS}/7/jobs", 200, {"jobs": [
        job("no private data", "success"), job("tests (windows-latest)", "failure"),
        job("tests (ubuntu-latest)", "success")]})
    code, out = ask(api, capsys)
    assert code == 1
    assert "tests (windows-latest)" in out and "tests (ubuntu-latest)" not in out


def test_cancelled_job_is_not_green_and_is_named(api, capsys):
    """Today's main: the run is marked failure because one job was cancelled."""
    api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(8, conclusion="failure")]})
    api.route("GET", f"{RUNS}/8/jobs", 200, {"jobs": [
        job("tests (ubuntu-latest)", "success"), job("tests (macos-latest)", "cancelled")]})
    code, out = ask(api, capsys)
    assert code == 1
    assert "tests (macos-latest)" in out and "cancelled" in out and "Actions page" in out


def test_a_run_ending_cancelled_is_not_green(api, capsys):
    api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(9, conclusion="cancelled")]})
    api.route("GET", f"{RUNS}/9/jobs", 200, {"jobs": [job("tests (macos-latest)", "cancelled")]})
    code, _ = ask(api, capsys)
    assert code == 1


def test_in_progress_is_not_yet(api, capsys):
    api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(2, status="in_progress", conclusion=None)]})
    code, out = ask(api, capsys)
    assert code == 2 and "not yet" in out


def test_wait_polls_until_the_run_finishes(api, capsys):
    api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(2, status="in_progress", conclusion=None)]})
    answers = [{"workflow_runs": [run_entry(2, status="in_progress", conclusion=None)]},
               {"workflow_runs": [run_entry(2)]}]
    real_get = ci_status._get
    calls = []

    def fake_get(base, path):
        calls.append(path)
        return answers[min(len(calls) - 1, 1)] if "/jobs" not in path else {"jobs": []}
    ci_status._get = fake_get
    try:
        code = ci_status.main([SHA, "--repo", REPO, "--api", api.url, "--wait", "1", "--poll", "0.01"])
    finally:
        ci_status._get = real_get
    assert code == 0 and len(calls) == 2
    assert "green" in capsys.readouterr().out


def test_wait_gives_up_when_time_is_up(api, capsys):
    api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(2, status="queued", conclusion=None)]})
    code, _ = ask(api, capsys, "--wait", "0")
    assert code == 2
    assert len(api.requests) == 1


def test_no_run_for_the_commit(api, capsys):
    api.route("GET", RUNS, 200, {"total_count": 0, "workflow_runs": []})
    code, out = ask(api, capsys)
    assert code == 2 and "no CI run" in out


def test_another_workflow_does_not_count(api, capsys):
    api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(3, name="containers")]})
    code, out = ask(api, capsys)
    assert code == 2 and "no CI run" in out


def test_rate_limit_is_unknown_and_says_so(api, capsys):
    api.route("GET", RUNS, 403, {"message": "API rate limit exceeded"},
              headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1790000000"})
    code, out = ask(api, capsys)
    assert code == 2 and "rate limit" in out


def test_malformed_json_is_unknown(api, capsys):
    api.route("GET", RUNS, 200, b"<html>not json")
    code, out = ask(api, capsys)
    assert code == 2 and "not valid JSON" in out


def test_json_without_runs_list_is_unknown(api, capsys):
    api.route("GET", RUNS, 200, {"hello": "world"})
    code, out = ask(api, capsys)
    assert code == 2 and "workflow_runs" in out


def test_server_error_is_unknown(api, capsys):
    api.route("GET", RUNS, 500, {"message": "boom"})
    code, out = ask(api, capsys)
    assert code == 2 and "500" in out


def test_unreachable_api_is_unknown(capsys):
    code = ci_status.main([SHA, "--repo", REPO, "--api", "http://127.0.0.1:9"])
    assert code == 2 and "cannot tell" in capsys.readouterr().out


def test_newest_completed_run_decides(api, capsys):
    """An old red run, re-run to green: the newer one wins (and the reverse)."""
    api.route("GET", RUNS, 200, {"workflow_runs": [
        run_entry(10, conclusion="failure", started="2026-01-01T10:00:00Z"),
        run_entry(11, conclusion="success", started="2026-01-01T12:00:00Z")]})
    code, _ = ask(api, capsys)
    assert code == 0
    api.route("GET", RUNS, 200, {"workflow_runs": [
        run_entry(10, conclusion="success", started="2026-01-01T10:00:00Z"),
        run_entry(11, conclusion="failure", started="2026-01-01T12:00:00Z")]})
    api.route("GET", f"{RUNS}/11/jobs", 200, {"jobs": [job("tests (windows-latest)", "failure")]})
    code, _ = ask(api, capsys)
    assert code == 1


def test_token_is_sent_and_never_printed(api, capsys, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "tok-invented-123")
    api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(1)]})
    code, out = ask(api, capsys)
    assert code == 0
    assert api.requests[0]["headers"]["Authorization"] == "Bearer tok-invented-123"
    assert "tok-invented-123" not in out


@pytest.mark.parametrize("url", [
    "git@example.com:example-org/example-repo.git",
    "ssh://git@example.com:2222/example-org/example-repo.git",
    "https://example.com/example-org/example-repo.git",
    "https://example.com/example-org/example-repo",
    "github-alias:example-org/example-repo.git",
])
def test_remote_url_shapes(url):
    assert ci_status.parse_remote(url) == REPO


def test_unreadable_remote_url():
    with pytest.raises(ci_status.Unknown):
        ci_status.parse_remote("nonsense")


# --- waiting: never let the wait itself make the answer unknowable ----------

class FakeTime:
    """A clock that only moves when the code sleeps; records every sleep."""

    def __init__(self, start=1_800_000_000.0):
        self.now = start
        self.sleeps = []
        self.on_sleep = None

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds
        if self.on_sleep:
            self.on_sleep(len(self.sleeps))


@pytest.fixture
def ft(monkeypatch):
    t = FakeTime()
    monkeypatch.setattr(ci_status, "_clock", t.clock)
    monkeypatch.setattr(ci_status, "_sleep", t.sleep)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    return t


def running():
    return {"workflow_runs": [run_entry(2, status="in_progress", conclusion=None)]}


def test_rate_limit_during_wait_sleeps_until_reset_then_succeeds(api, capsys, ft):
    reset = ft.now + 1200
    api.route("GET", RUNS, 403, {"message": "limit"},
              headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(int(reset))})

    def lifted(n):
        api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(2)]})
    ft.on_sleep = lifted
    code = ci_status.main([SHA, "--repo", REPO, "--api", api.url, "--wait", "60"])
    out = capsys.readouterr()
    assert code == 0 and "green" in out.out
    assert 1200 <= ft.sleeps[0] <= 1200 + 10          # until the reset, plus a few seconds
    assert out.out.count("\n") == 1                   # stdout: the final line only


def test_retry_after_header_is_honoured(api, capsys, ft):
    api.route("GET", RUNS, 403, {}, headers={"Retry-After": "90"})
    ft.on_sleep = lambda n: api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(2)]})
    code = ci_status.main([SHA, "--repo", REPO, "--api", api.url, "--wait", "10"])
    assert code == 0 and 90 <= ft.sleeps[0] <= 100


def test_deadline_passing_while_rate_limited_says_so(api, capsys, ft):
    api.route("GET", RUNS, 403, {}, headers={"X-RateLimit-Remaining": "0",
                                             "X-RateLimit-Reset": str(int(ft.now + 7200))})
    code = ci_status.main([SHA, "--repo", REPO, "--api", api.url, "--wait", "30"])
    assert code == 2
    assert "wait ran out while rate-limited" in capsys.readouterr().out
    assert ft.sleeps == []                             # did not sleep past the deadline


def test_rate_limit_without_wait_is_still_final(api, capsys, ft):
    api.route("GET", RUNS, 403, {}, headers={"X-RateLimit-Remaining": "0",
                                             "X-RateLimit-Reset": str(int(ft.now + 60))})
    code = ci_status.main([SHA, "--repo", REPO, "--api", api.url])
    assert code == 2 and ft.sleeps == []


def test_one_request_per_poll_while_running_and_anonymous_interval(api, capsys, ft):
    api.route("GET", RUNS, 200, running())

    def done(n):
        if n == 3:
            api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(2)]})
    ft.on_sleep = done
    code = ci_status.main([SHA, "--repo", REPO, "--api", api.url, "--wait", "60"])
    assert code == 0
    assert ft.sleeps == [300, 300, 300]                # no token: 300 s
    assert len(api.requests) == 4                      # one request per poll, no jobs calls
    assert all("/jobs" not in r["path"] for r in api.requests)


def test_token_default_interval_is_60_and_poll_overrides(api, capsys, ft, monkeypatch):
    api.route("GET", RUNS, 200, running())
    monkeypatch.setenv("GITHUB_TOKEN", "tok-invented")
    ci_status.main([SHA, "--repo", REPO, "--api", api.url, "--wait", "3"])
    assert set(ft.sleeps) == {60}
    ft.sleeps.clear()
    ci_status.main([SHA, "--repo", REPO, "--api", api.url, "--wait", "3", "--poll", "100"])
    assert set(ft.sleeps) == {100}


def test_few_requests_left_waits_for_reset_instead_of_spending_them(api, capsys, ft):
    reset = int(ft.now + 400)
    api.route("GET", RUNS, 200, running(),
              headers={"X-RateLimit-Remaining": "2", "X-RateLimit-Reset": str(reset)})
    calls = []

    def after(n):
        calls.append(len(api.requests))
        api.route("GET", RUNS, 200, {"workflow_runs": [run_entry(2)]})
    ft.on_sleep = after
    code = ci_status.main([SHA, "--repo", REPO, "--api", api.url, "--wait", "60", "--poll", "10"])
    assert code == 0
    assert 395 <= ft.sleeps[1] <= 405                  # the second sleep is the reset wait
    assert calls[1] == 1                               # no request was spent before it


def test_progress_goes_to_stderr_at_most_every_ten_minutes(api, capsys, ft):
    api.route("GET", RUNS, 200, running())
    ci_status.main([SHA, "--repo", REPO, "--api", api.url, "--wait", "60", "--poll", "60"])
    out = capsys.readouterr()
    lines = [x for x in out.err.splitlines() if "still running" in x]
    assert 5 <= len(lines) <= 7                        # ~60 minutes / 10
    assert "next check in 60 s" in lines[0]
    assert out.out.count("\n") == 1
