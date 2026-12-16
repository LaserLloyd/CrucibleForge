"""The pre-push hook refuses a release (main, a v* tag) whose commit has no
green CI run. Driven like git drives it, against a scratch repository whose
`ci_status.py` asks a local HTTP server (CF_CI_API) instead of the real API.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from _fakesf import FakeStudioForge

ROOT = Path(__file__).resolve().parents[1]
ZERO = "0" * 40
REPO = "example-org/example-repo"
RUNS = f"/repos/{REPO}/actions/runs"

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or sys.platform == "win32",
    reason="needs git and a POSIX shell",
)


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args],
                         capture_output=True, text=True, encoding="utf-8", check=True)
    return out.stdout.strip()


def _runs(sha: str, conclusion: str = "success", status: str = "completed") -> dict:
    return {"workflow_runs": [{"id": 5, "name": "CI", "status": status, "conclusion": conclusion,
                               "head_sha": sha, "run_started_at": "2026-01-01T10:00:00Z"}]}


@pytest.fixture
def repo(tmp_path: Path):
    r = tmp_path / "repo"
    (r / "scripts" / "hooks").mkdir(parents=True)
    for name in ("scrub_check.py", "ci_status.py"):
        shutil.copy(ROOT / "scripts" / name, r / "scripts" / name)
    shutil.copy(ROOT / "scripts" / "hooks" / "pre-push", r / "scripts" / "hooks" / "pre-push")
    _git(tmp_path, "init", "-q", "-b", "main", str(r))
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "user.email", "test@example.com")
    _git(r, "remote", "add", "origin", f"https://example.com/{REPO}.git")
    (r / "README.md").write_text("clean\n", encoding="utf-8")
    _git(r, "add", "-A")
    _git(r, "commit", "-qm", "base")
    return r


@pytest.fixture
def api():
    with FakeStudioForge() as srv:
        yield srv


def push(repo: Path, api, local_sha: str, remote_ref: str, **extra_env: str):
    env = {k: v for k, v in os.environ.items()
           if k not in ("GITHUB_TOKEN", "GH_TOKEN", "CF_RELEASE_WITHOUT_CI", "CF_CI_API")}
    env["CF_PUSH_WITHOUT_LINT"] = "tests of the release gate"
    env["CF_CI_API"] = api.url
    env.update(extra_env)
    return subprocess.run(
        ["sh", str(repo / "scripts" / "hooks" / "pre-push"), "origin", f"https://example.com/{REPO}.git"],
        input=f"{remote_ref} {local_sha} {remote_ref} {ZERO}\n",
        cwd=str(repo), capture_output=True, text=True, encoding="utf-8", env=env, check=False)


def test_green_commit_may_go_to_main(repo, api):
    sha = _git(repo, "rev-parse", "HEAD")
    api.route("GET", RUNS, 200, _runs(sha))
    res = push(repo, api, sha, "refs/heads/main")
    assert res.returncode == 0, res.stdout + res.stderr
    assert f"head_sha={sha}" in api.requests[0]["path"]
    assert "green" in res.stdout


def test_red_commit_is_refused_with_instructions(repo, api):
    sha = _git(repo, "rev-parse", "HEAD")
    api.route("GET", RUNS, 200, _runs(sha, "failure"))
    api.route("GET", f"{RUNS}/5/jobs", 200, {"jobs": [{"name": "tests (macos-latest)", "conclusion": "cancelled"}]})
    res = push(repo, api, sha, "refs/heads/main")
    assert res.returncode != 0
    assert "tests (macos-latest)" in res.stdout
    assert "REFUSING to release refs/heads/main" in res.stderr
    assert "dev first" in res.stderr and "CF_RELEASE_WITHOUT_CI" in res.stderr


def test_unknown_is_refused(repo, api):
    sha = _git(repo, "rev-parse", "HEAD")
    api.route("GET", RUNS, 200, {"workflow_runs": []})
    assert push(repo, api, sha, "refs/heads/main").returncode != 0
    api.route("GET", RUNS, 500, {})
    assert push(repo, api, sha, "refs/heads/main").returncode != 0


def test_running_ci_is_refused(repo, api):
    sha = _git(repo, "rev-parse", "HEAD")
    api.route("GET", RUNS, 200, _runs(sha, None, "in_progress"))
    assert push(repo, api, sha, "refs/heads/main").returncode != 0


def test_missing_ci_script_fails_closed(repo, api):
    sha = _git(repo, "rev-parse", "HEAD")
    (repo / "scripts" / "ci_status.py").unlink()
    assert push(repo, api, sha, "refs/heads/main").returncode != 0


def test_version_tag_is_gated_and_annotated_tag_resolves_to_its_commit(repo, api):
    sha = _git(repo, "rev-parse", "HEAD")
    _git(repo, "tag", "-a", "v9.9.9", "-m", "release")
    tag_obj = _git(repo, "rev-parse", "refs/tags/v9.9.9")
    assert tag_obj != sha
    api.route("GET", RUNS, 200, _runs(sha))
    res = push(repo, api, tag_obj, "refs/tags/v9.9.9")
    assert res.returncode == 0, res.stdout + res.stderr
    assert f"head_sha={sha}" in api.requests[0]["path"]
    assert tag_obj not in api.requests[0]["path"]
    api.route("GET", RUNS, 200, _runs(sha, "failure"))
    assert push(repo, api, tag_obj, "refs/tags/v9.9.9").returncode != 0


def test_other_tags_and_branches_are_not_gated(repo, api):
    sha = _git(repo, "rev-parse", "HEAD")
    api.route("GET", RUNS, 200, _runs(sha, "failure"))
    for ref in ("refs/heads/dev", "refs/heads/rc45-rel", "refs/heads/feature", "refs/tags/nightly"):
        res = push(repo, api, sha, ref)
        assert res.returncode == 0, ref + res.stdout + res.stderr
    assert api.requests == []


def test_override_lets_a_red_commit_through_and_prints_the_reason(repo, api):
    sha = _git(repo, "rev-parse", "HEAD")
    api.route("GET", RUNS, 200, _runs(sha, "failure"))
    res = push(repo, api, sha, "refs/heads/main", CF_RELEASE_WITHOUT_CI="hotfix, macos runner outage")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "hotfix, macos runner outage" in res.stdout
    assert api.requests == []


def test_scan_failure_does_not_reach_the_api(repo, api):
    (repo / "planted.py").write_text('DEPLOY_KEY = "ghp_' + "A" * 30 + '"\n', encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "adds a token")
    sha = _git(repo, "rev-parse", "HEAD")
    api.route("GET", RUNS, 200, _runs(sha))
    res = push(repo, api, sha, "refs/heads/main")
    assert res.returncode != 0 and "REFUSING to publish" in res.stderr
    assert api.requests == []
