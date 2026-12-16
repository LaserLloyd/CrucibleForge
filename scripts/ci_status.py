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
    """The status cannot be determined (exit 2). The message says why."""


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
    except urllib.error.HTTPError as exc:
        remaining = exc.headers.get("X-RateLimit-Remaining") if exc.headers else None
        if exc.code == 429 or (exc.code == 403 and remaining == "0"):
            reset = exc.headers.get("X-RateLimit-Reset", "?") if exc.headers else "?"
            raise Unknown(f"GitHub API rate limit reached (HTTP {exc.code}, resets at "
                          f"epoch {reset}); set GITHUB_TOKEN or wait") from exc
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
    ap.add_argument("--poll", type=float, default=60.0, metavar="SECONDS", help=argparse.SUPPRESS)
    ap.add_argument("--api", default=DEFAULT_API, help="API base URL (for tests)")
    args = ap.parse_args(argv)

    deadline = time.monotonic() + args.wait * 60
    try:
        repo = args.repo or default_repo(args.remote)
        sha = resolve_sha(args.sha)
        while True:
            code, line, pending = check(args.api, repo, sha, args.workflow)
            if not (pending and time.monotonic() + args.poll <= deadline):
                break
            time.sleep(args.poll)
    except Unknown as exc:
        print(f"ci_status: cannot tell: {exc}")
        return UNKNOWN
    print(f"ci_status: {line}")
    return code


if __name__ == "__main__":
    sys.exit(main())
