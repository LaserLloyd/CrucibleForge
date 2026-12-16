#!/usr/bin/env python3
"""Is the CI of this exact commit green?  Standard library only, Python >= 3.12.

    python scripts/ci_status.py <sha> [--repo owner/name] [--workflow CI]
                                [--wait MINUTES] [--remote NAME_OR_URL]

Asks the public GitHub REST API for the workflow runs of one commit. The
repository defaults to the one the `origin` remote names. A GITHUB_TOKEN or
GH_TOKEN in the environment is sent when present (it lifts the 60 calls an
hour limit of anonymous use) and is never printed.

Exit status:
  0  the newest completed run of the workflow for this commit succeeded
  1  the newest completed run did not (failed, cancelled, timed out ...);
     the jobs that were not green are named
  2  cannot tell: no run for this commit yet, a run still going, network
     error, rate limit, or an answer that does not parse

A cancelled job is NOT green: re-run the workflow from the Actions page.
The release gate in scripts/hooks/pre-push treats 1 and 2 alike (refuse).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_API = "https://api.github.com"
TIMEOUT = 20  # seconds, on every request
GREEN, NOT_GREEN, UNKNOWN = 0, 1, 2

_FULL_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


class Unknown(Exception):
    """The status cannot be determined (exit 2). The message says why.

    `rate_limited` marks a rate-limit answer; `reset` is the epoch second the
    API says the limit lifts (None if it did not say).
    """

    def __init__(self, message: str, rate_limited: bool = False, reset: float | None = None):
        super().__init__(message)
        self.rate_limited = rate_limited
        self.reset = reset


# Injected by tests so that a wait does not really wait.
_clock = time.time
_sleep = time.sleep

#: What the last answer said about the limit: requests left, and reset epoch.
_LIMIT: dict[str, float | None] = {"remaining": None, "reset": None}
LOW_REMAINING = 3        # fewer left than this: wait for the reset instead
POLL_ANON, POLL_TOKEN = 300.0, 60.0
PROGRESS_EVERY = 600.0   # seconds between progress lines on stderr
RESET_SLACK = 5.0


def _has_token() -> bool:
    return bool(os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN"))


def _note_limit(headers: Any) -> float | None:
    """Remember the limit headers of an answer; return the epoch the limit lifts."""
    if headers is None:
        return None
    try:
        _LIMIT["remaining"] = float(headers["X-RateLimit-Remaining"]) \
            if headers.get("X-RateLimit-Remaining") is not None else _LIMIT["remaining"]
    except ValueError:
        pass
    reset = None
    try:
        if headers.get("Retry-After") is not None:
            reset = _clock() + float(headers["Retry-After"])
        elif headers.get("X-RateLimit-Reset") is not None:
            reset = float(headers["X-RateLimit-Reset"])
    except ValueError:
        reset = None
    if reset is not None:
        _LIMIT["reset"] = reset
    return reset


def parse_remote(url: str) -> str:
    """`owner/name` from a git remote URL.

    Handles git@host:owner/name.git, ssh://[user@]host[:port]/owner/name.git,
    https://host/owner/name(.git) and an SSH host alias such as
    alias:owner/name.git.
    """
    text = url.strip()
    if "://" in text:
        path = urllib.parse.urlparse(text).path
    elif ":" in text:
        path = text.split(":", 1)[1]
    else:
        path = text
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[: -len(".git")]
    parts = [p for p in path.split("/") if p]
    if len(parts) < 2:
        raise Unknown(f"cannot read owner/name from the remote URL {url!r}")
    return f"{parts[-2]}/{parts[-1]}"


def _git(*args: str) -> str:
    try:
        out = subprocess.run(["git", *args], capture_output=True, text=True,
                             encoding="utf-8", timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Unknown(f"git failed: {exc}") from exc
    if out.returncode != 0:
        raise Unknown(f"git {' '.join(args)}: {out.stderr.strip() or 'failed'}")
    return out.stdout.strip()


def default_repo(remote: str) -> str:
    """The repo behind a named remote, or behind a URL given in its place."""
    try:
        url = _git("remote", "get-url", remote)
    except Unknown:
        if remote == "origin" or not re.search(r"[:/]", remote):
            raise
        url = remote  # a bare URL was pushed to
    return parse_remote(url)


def resolve_sha(arg: str) -> str:
    """A full commit id, resolving names such as HEAD or origin/dev."""
    if _FULL_SHA.match(arg):
        return arg
    full = _git("rev-parse", "--verify", "--quiet", f"{arg}^{{commit}}")
    if not _FULL_SHA.match(full):
        raise Unknown(f"{arg!r} is not a commit")
    return full


def _get(api: str, path: str) -> Any:
    url = api.rstrip("/") + path
    headers = {"Accept": "application/vnd.github+json",
               "User-Agent": "ci-status-script",
               "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310
            raw = resp.read()
            _note_limit(resp.headers)
    except urllib.error.HTTPError as exc:
        reset = _note_limit(exc.headers)
        remaining = exc.headers.get("X-RateLimit-Remaining") if exc.headers else None
        if exc.code == 429 or (exc.code == 403 and (remaining == "0" or reset is not None
                                                    and exc.headers.get("Retry-After"))):
            raise Unknown(f"GitHub API rate limit reached (HTTP {exc.code}, resets at "
                          f"epoch {reset if reset is not None else '?'}); set GITHUB_TOKEN or wait",
                          rate_limited=True, reset=reset) from exc
        raise Unknown(f"GitHub API answered HTTP {exc.code} for {path.split('?')[0]}") from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise Unknown(f"cannot reach the GitHub API: {getattr(exc, 'reason', exc)}") from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise Unknown("the GitHub API answer is not valid JSON") from exc


def _runs(api: str, repo: str, sha: str, workflow: str) -> list[dict[str, Any]]:
    query = urllib.parse.urlencode({"head_sha": sha, "per_page": 100})
    data = _get(api, f"/repos/{repo}/actions/runs?{query}")
    runs = data.get("workflow_runs") if isinstance(data, dict) else None
    if not isinstance(runs, list):
        raise Unknown("the GitHub API answer has no workflow_runs list")
    picked = [r for r in runs if isinstance(r, dict) and r.get("name") == workflow
              and r.get("head_sha", sha) == sha]
    # newest first: start time, then id
    picked.sort(key=lambda r: (str(r.get("run_started_at") or r.get("created_at") or ""),
                               int(r.get("id") or 0)), reverse=True)
    return picked


def _bad_jobs(api: str, repo: str, run_id: Any) -> list[str]:
    try:
        data = _get(api, f"/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100")
        jobs = data.get("jobs", []) if isinstance(data, dict) else []
    except Unknown as exc:
        return [f"(job list unavailable: {exc})"]
    return [f"{j.get('name', '?')} ({j.get('conclusion')})" for j in jobs
            if isinstance(j, dict) and j.get("conclusion") not in (None, "success", "skipped", "neutral")]


def check(api: str, repo: str, sha: str, workflow: str) -> tuple[int, str, bool]:
    """(exit code, line, pending). `pending` means polling may change the answer."""
    runs = _runs(api, repo, sha, workflow)
    short = sha[:12]
    if not runs:
        return UNKNOWN, f"no {workflow} run found for {short} in {repo} (not pushed yet, or CI has not started)", True
    if any(r.get("status") != "completed" for r in runs):
        return UNKNOWN, f"{workflow} is still running for {short}: not yet", True
    run = runs[0]
    conclusion = run.get("conclusion")
    if conclusion == "success":
        return GREEN, f"{workflow} is green for {short} (run {run.get('id')})", False
    bad = _bad_jobs(api, repo, run.get("id"))
    names = "; ".join(bad) if bad else "no job detail"
    return NOT_GREEN, (f"{workflow} is NOT green for {short}: run {run.get('id')} ended {conclusion}"
                       f" - {names}. Re-run it from the Actions page if a job was only cancelled."), False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Is the CI of this commit green?")
    ap.add_argument("sha", help="commit id (or any name git can resolve, such as HEAD)")
    ap.add_argument("--repo", help="owner/name (default: from the git remote)")
    ap.add_argument("--remote", default="origin", help="remote name (or URL) to read the repo from")
    ap.add_argument("--workflow", default="CI", help="workflow name (default: CI)")
    ap.add_argument("--wait", type=float, default=0.0, metavar="MINUTES",
                    help="poll while the run is not finished, up to this many minutes")
    ap.add_argument("--poll", type=float, default=None, metavar="SECONDS",
                    help="seconds between polls (default 300 without a token, 60 with one)")
    ap.add_argument("--api", default=DEFAULT_API, help="API base URL (for tests)")
    args = ap.parse_args(argv)
    poll = args.poll if args.poll is not None else (POLL_TOKEN if _has_token() else POLL_ANON)

    deadline = _clock() + args.wait * 60
    waiting = args.wait > 0
    last_progress: float | None = None
    _LIMIT.update(remaining=None, reset=None)

    def progress(msg: str, delay: float) -> None:
        nonlocal last_progress
        if last_progress is None or _clock() - last_progress >= PROGRESS_EVERY:
            print(f"ci_status: {msg}, next check in {int(delay)} s", file=sys.stderr)
            last_progress = _clock()

    try:
        repo = args.repo or default_repo(args.remote)
        sha = resolve_sha(args.sha)
        while True:
            # Spend no request that the limit cannot afford: wait for the reset.
            left, reset = _LIMIT["remaining"], _LIMIT["reset"]
            if waiting and left is not None and left < LOW_REMAINING and reset:
                delay = max(reset - _clock(), 0) + RESET_SLACK
                if _clock() + delay > deadline:
                    print("ci_status: cannot tell: the wait ran out while rate-limited")
                    return UNKNOWN
                progress("API requests nearly used up, waiting for the limit to reset", delay)
                _sleep(delay)
                _LIMIT["remaining"] = None
            try:
                code, line, pending = check(args.api, repo, sha, args.workflow)
            except Unknown as exc:
                if not (exc.rate_limited and waiting):
                    raise
                delay = max((exc.reset or _clock() + 60) - _clock(), 0) + RESET_SLACK
                if _clock() + delay > deadline:
                    print("ci_status: cannot tell: the wait ran out while rate-limited")
                    return UNKNOWN
                progress("rate-limited", delay)
                _sleep(delay)
                _LIMIT["remaining"] = None
                continue
            if not (pending and _clock() + poll <= deadline):
                break
            progress("still running", poll)
            _sleep(poll)
    except Unknown as exc:
        print(f"ci_status: cannot tell: {exc}")
        return UNKNOWN
    print(f"ci_status: {line}")
    return code


if __name__ == "__main__":
    sys.exit(main())
