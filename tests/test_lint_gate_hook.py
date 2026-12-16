"""The pre-push hook lints the push the way CI does (`ruff check .` at the
version pinned in .github/workflows/ci.yml).

The hook runs with a PATH of our own making: wrappers for the few tools it
needs, plus a fake `uvx` / `ruff` that records its arguments and reports an
unused import (a line `import x` whose name appears nowhere else) like F401.
No network, no real ruff.
"""

from __future__ import annotations

import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ZERO = "0" * 40
WORKFLOW = "    steps:\n      - run: uvx ruff@7.8.9 check .\n"

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or sys.platform == "win32",
    reason="needs git and a POSIX shell",
)

FAKE_LINTER = """#!@PY@
import os, re, sys, pathlib
args = sys.argv[1:]
if args == ["--version"]:
    print("ruff 1.2.3"); sys.exit(0)
pathlib.Path(os.environ["FAKE_LINT_LOG"]).write_text(" ".join([os.path.basename(sys.argv[0])] + args))
bad = 0
for f in pathlib.Path(".").glob("*.py"):
    t = f.read_text()
    for m in re.finditer(r"^import (\\w+)$", t, re.M):
        if len(re.findall(r"\\b" + m.group(1) + r"\\b", t)) < 2:
            print(f"{f}:1:8: F401 `{m.group(1)}` imported but unused"); bad = 1
sys.exit(bad)
"""


def _wrapper(path: Path, target: str) -> None:
    path.write_text(f'#!/bin/sh\nexec "{target}" "$@"\n', encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout.strip()


@pytest.fixture
def bins(tmp_path: Path) -> Path:
    """A PATH directory holding only what the hook needs (no uvx, no ruff)."""
    b = tmp_path / "bin"
    b.mkdir()
    for tool in ("git", "sed", "head", "basename", "dirname"):
        _wrapper(b / tool, shutil.which(tool))
    _wrapper(b / "python3", sys.executable)
    return b


def _fake(bins: Path, name: str) -> None:
    f = bins / name
    f.write_text(FAKE_LINTER.replace("@PY@", sys.executable), encoding="utf-8")
    f.chmod(f.stat().st_mode | stat.S_IEXEC)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    (r / "scripts" / "hooks").mkdir(parents=True)
    (r / ".github" / "workflows").mkdir(parents=True)
    (r / ".github" / "workflows" / "ci.yml").write_text(WORKFLOW, encoding="utf-8")
    for name in ("scrub_check.py", "ci_status.py"):
        shutil.copy(ROOT / "scripts" / name, r / "scripts" / name)
    shutil.copy(ROOT / "scripts" / "hooks" / "pre-push", r / "scripts" / "hooks" / "pre-push")
    subprocess.run(["git", "init", "-q", "-b", "dev", str(r)], check=True)
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "user.email", "test@example.com")
    _git(r, "remote", "add", "origin", "https://example.com/example-org/example-repo.git")
    (r / "mod.py").write_text("import json\nprint(json.dumps({}))\n", encoding="utf-8")
    _git(r, "add", "-A")
    _git(r, "commit", "-qm", "base")
    return r


def push(repo: Path, bins: Path, tmp_path: Path, **env_extra: str):
    sha = _git(repo, "rev-parse", "HEAD")
    sh = shutil.which("sh")
    env = {"PATH": str(bins), "FAKE_LINT_LOG": str(tmp_path / "lint.log"), **env_extra}
    return subprocess.run(
        [sh, str(repo / "scripts" / "hooks" / "pre-push"), "origin", "https://example.com/x.git"],
        input=f"refs/heads/dev {sha} refs/heads/dev {ZERO}\n", cwd=str(repo),
        capture_output=True, text=True, encoding="utf-8", env=env, check=False)


def test_clean_tree_passes_and_version_comes_from_the_workflow(repo, bins, tmp_path):
    _fake(bins, "uvx")
    res = push(repo, bins, tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    assert (tmp_path / "lint.log").read_text(encoding="utf-8") == "uvx ruff@7.8.9 check ."


def test_an_unused_import_is_refused_with_ruffs_output(repo, bins, tmp_path):
    _fake(bins, "uvx")
    (repo / "mod.py").write_text("import os\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "unused import")
    res = push(repo, bins, tmp_path)
    assert res.returncode != 0
    assert "F401" in res.stdout
    assert "REFUSING to push" in res.stderr and "--fix" in res.stderr
    assert "CF_PUSH_WITHOUT_LINT" in res.stderr


def test_ruff_on_path_is_used_when_there_is_no_uvx_and_its_version_is_shown(repo, bins, tmp_path):
    _fake(bins, "ruff")
    res = push(repo, bins, tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "ruff 1.2.3" in res.stdout and "CI uses ruff 7.8.9" in res.stdout
    assert (tmp_path / "lint.log").read_text(encoding="utf-8") == "ruff check ."


def test_no_ruff_at_all_is_one_note_and_the_push_goes_through(repo, bins, tmp_path):
    res = push(repo, bins, tmp_path)
    assert res.returncode == 0, res.stdout + res.stderr
    assert res.stdout.count("lint skipped") == 1
    assert not (tmp_path / "lint.log").exists()


def test_override_skips_lint_and_prints_the_reason(repo, bins, tmp_path):
    _fake(bins, "uvx")
    (repo / "mod.py").write_text("import os\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "unused import")
    res = push(repo, bins, tmp_path, CF_PUSH_WITHOUT_LINT="wip branch, fixing next")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "wip branch, fixing next" in res.stdout
    assert not (tmp_path / "lint.log").exists()


def test_unparsable_workflow_skips_with_a_note(repo, bins, tmp_path):
    _fake(bins, "uvx")
    (repo / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")
    res = push(repo, bins, tmp_path)
    assert res.returncode == 0 and "lint skipped" in res.stdout
    assert not (tmp_path / "lint.log").exists()


def test_a_push_that_is_not_head_says_the_lint_ran_on_the_working_tree(repo, bins, tmp_path):
    _fake(bins, "uvx")
    first = _git(repo, "rev-parse", "HEAD")
    (repo / "other.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "second")
    env = {"PATH": str(bins), "FAKE_LINT_LOG": str(tmp_path / "lint.log")}
    res = subprocess.run(
        [shutil.which("sh"), str(repo / "scripts" / "hooks" / "pre-push"), "origin", "https://example.com/x.git"],
        input=f"refs/heads/dev {first} refs/heads/dev {ZERO}\n", cwd=str(repo),
        capture_output=True, text=True, encoding="utf-8", env=env, check=False)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "working tree, not on the pushed commit" in res.stdout


def test_lint_failure_means_no_api_call_for_a_release(repo, bins, tmp_path):
    """A release push with a lint failure is refused before the CI lookup."""
    _fake(bins, "uvx")
    (repo / "mod.py").write_text("import os\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "unused import")
    sha = _git(repo, "rev-parse", "HEAD")
    env = {"PATH": str(bins), "FAKE_LINT_LOG": str(tmp_path / "lint.log"),
           "CF_CI_API": "http://127.0.0.1:9"}
    res = subprocess.run(
        [shutil.which("sh"), str(repo / "scripts" / "hooks" / "pre-push"), "origin", "https://example.com/x.git"],
        input=f"refs/heads/main {sha} refs/heads/main {ZERO}\n", cwd=str(repo),
        capture_output=True, text=True, encoding="utf-8", env=env, check=False)
    assert res.returncode != 0 and "REFUSING to push" in res.stderr
    assert "REFUSING to release" not in res.stderr and "ci_status" not in res.stdout
