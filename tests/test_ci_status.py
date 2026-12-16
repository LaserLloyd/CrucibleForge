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
