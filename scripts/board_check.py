#!/usr/bin/env python3
"""Board check: the board table's render against a full report, on a scratch copy.

``board render`` builds the board from the stored records; the full ``report``
recomputes every model from its rows. On the same inputs both must write the
same files apart from the render time. This check proves it for one results
directory without touching it:

    uv run python scripts/board_check.py --results <board> [--public] [--profile P]
        [--scratch DIR] [--keep] [--no-add] [--allow-other-judge] [--json OUT]

1. the results directory is copied to a scratch directory (default: a new
   temporary directory, removed afterwards unless ``--keep``);
2. ``board add --changed`` brings the copy's table up to date, as a publisher
   does before it renders (``--no-add`` renders the table as stored);
3. ``board render`` and the full ``report`` run on the copy for the same
   audience (``--public`` and/or ``--profile``);
4. ``report.json`` is compared field by field (the ``generated`` time is
   skipped), ``report.md``, ``report.html`` and ``failures.md`` line by line
   with timestamps masked.

Exit 0: identical apart from render timestamps. Exit 1: different; the field
paths and line numbers are printed (numbers are shown, text values only as
``<text>``). Exit 2: a step could not run (its exit code is printed).

The full report scores every model, so this is a slow check: run it on a
schedule, not on every publish."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

FILES = ("report.json", "report.md", "report.html", "failures.md")
#: render times written into the files: ISO dates with a time, with or without seconds, fraction and zone
TS = re.compile(rb"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?(?: ?(?:UTC|JST))?")
#: report.json fields that hold the render time
VOLATILE = ("/generated",)
#: differences listed per file
SHOW = 60


def json_diff(a, b, path: str = "", acc: list | None = None, limit: int = 500) -> list[tuple[str, str, str]]:
    """Every field path where ``a`` (render) and ``b`` (full report) differ, with the two values; text is
    shown as ``<text>`` so no answer or note text is printed."""
    acc = [] if acc is None else acc
    if path in VOLATILE or len(acc) >= limit:
        return acc
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                acc.append((f"{path}/{k}", "absent" if k not in a else "present",
                            "absent" if k not in b else "present"))
            else:
                json_diff(a[k], b[k], f"{path}/{k}", acc, limit)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            acc.append((path, f"{len(a)} items", f"{len(b)} items"))
        for i, (x, y) in enumerate(zip(a, b)):
            json_diff(x, y, f"{path}/{i}", acc, limit)
    elif a != b or type(a) is not type(b):
        acc.append((path, _show(a), _show(b)))
    return acc


def _show(v) -> str:
    if isinstance(v, (bool, int, float)) or v is None:
        return repr(v)
    return f"<{type(v).__name__}>" if not isinstance(v, str) else "<text>"


def masked_lines(p: Path) -> list[bytes]:
    return [TS.sub(b"<TS>", line) for line in p.read_bytes().splitlines()]


def compare(render_dir: Path, full_dir: Path) -> dict:
    """{"identical": bool, "files": {name: {...}}} for the report files of the two directories."""
    out = {"identical": True, "files": {}}
    for name in FILES:
        a, b = render_dir / name, full_dir / name
        if not a.exists() or not b.exists():
            info = {"identical": False, "missing": "render" if not a.exists() else "full report"}
        elif name == "report.json":
            d = json_diff(json.loads(a.read_bytes()), json.loads(b.read_bytes()))
            info = {"identical": not d, "n_differences": len(d),
                    "differences": [f"{p}: render {x}, full report {y}" for p, x, y in d[:SHOW]]}
        else:
            la, lb = masked_lines(a), masked_lines(b)
            lines = [i + 1 for i, (x, y) in enumerate(zip(la, lb)) if x != y]
            info = {"identical": not lines and len(la) == len(lb), "n_differences": len(lines),
                    "differences": [f"line {n}" for n in lines[:SHOW]]}
            if len(la) != len(lb):
                info["differences"].append(f"line count: render {len(la)}, full report {len(lb)}")
        out["files"][name] = info
        out["identical"] = out["identical"] and info["identical"]
    return out


def engine_argv() -> list[str]:
    """The engine's command line, run with this interpreter (the checkout's own environment)."""
    return [sys.executable, "-c", "import sys; from crucibleforge.cli import main; sys.exit(main())"]


def _run(argv: list[str], log: Path) -> int:
    with log.open("w", encoding="utf-8") as fh:
        return subprocess.run(argv, stdout=fh, stderr=subprocess.STDOUT).returncode


def run_check(results: Path, scratch: Path, *, public: bool, profile: str | None, add: bool = True,
              allow_other_judge: bool = False, config: str | None = None, runner=_run) -> dict:
    """Copy ``results`` into ``scratch``, render and fully report the copy, compare. ``runner(argv, log)`` runs one
    engine command and returns its exit code (a test hands in a stand-in)."""
    board = scratch / "board"
    shutil.copytree(results, board, symlinks=True)
    work = scratch / "check"
    render_dir, full_dir = work / "render", work / "full"
    for d in (render_dir, full_dir):
        d.mkdir(parents=True)
    base = engine_argv() + (["--config", config] if config else []) + ["--results", str(board)]
    aud = (["--public"] if public else []) + (["--profile", profile] if profile else [])
    judge = ["--allow-other-judge"] if allow_other_judge and public else []

    def step(name: str, argv: list[str]) -> int:
        return runner(argv, work / f"{name}.log")

    def collect(dst: Path) -> None:      # a private board is written into the results directory itself
        for name in FILES:
            if (board / name).exists():
                shutil.move(str(board / name), dst / name)

    steps = []
    if add:
        steps.append(("add", base + ["board", "add", "--changed"] + aud, None))
    steps.append(("render", base + ["board", "render"] + aud + judge
                  + (["--out", str(render_dir)] if public else []), render_dir))
    steps.append(("report", base + ["report"] + aud + judge
                  + (["--out", str(full_dir)] if public else []), full_dir))
    for name, argv, dst in steps:
        if dst is not None and not public:      # the copy's own report files must not pass for this step's
            for f in FILES:
                (board / f).unlink(missing_ok=True)
        rc = step(name, argv)
        if rc != 0:
            return {"ok": None, "failed_step": name, "exit_code": rc, "log": str(work / f"{name}.log")}
        if dst is not None and not public:
            collect(dst)
    res = compare(render_dir, full_dir)
    return {"ok": res["identical"], **res}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--results", required=True, help="the results directory to check (copied, never changed)")
    ap.add_argument("--public", action="store_true", help="check the public board (render --public)")
    ap.add_argument("--profile", default=None, help="the profile (default: the engine's default)")
    ap.add_argument("--config", default=None, help="models.yaml to pass to the engine")
    ap.add_argument("--scratch", default=None, help="scratch directory to create (default: a temporary one)")
    ap.add_argument("--keep", action="store_true", help="keep the scratch directory")
    ap.add_argument("--no-add", action="store_true", help="render the table as stored, without board add --changed")
    ap.add_argument("--allow-other-judge", action="store_true", help="passed to render and report with --public")
    ap.add_argument("--json", default=None, help="also write the result as JSON to this file")
    a = ap.parse_args(argv)
    results = Path(a.results).resolve()
    if not results.is_dir():
        print(f"board_check: no results directory {results}", file=sys.stderr)
        return 2
    if a.scratch:
        scratch = Path(a.scratch).resolve()
        if scratch.exists():
            print(f"board_check: {scratch} exists; name a new directory", file=sys.stderr)
            return 2
        scratch.mkdir(parents=True)
    else:
        scratch = Path(tempfile.mkdtemp(prefix="board-check-"))
    try:
        res = run_check(results, scratch, public=a.public, profile=a.profile, add=not a.no_add,
                        allow_other_judge=a.allow_other_judge, config=a.config)
    finally:
        if not a.keep:
            shutil.rmtree(scratch, ignore_errors=True)
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1), encoding="utf-8")
    if res["ok"] is None:
        print(f"board_check: step '{res['failed_step']}' exited {res['exit_code']} (log: {res['log']}"
              + (")" if a.keep else ", removed with the scratch directory; --keep keeps it)"))
        return 2
    for name, info in res["files"].items():
        state = "identical" if info["identical"] else (f"missing ({info['missing']})" if "missing" in info
                                                       else f"{info['n_differences']} difference(s)")
        print(f"{name}: {state}")
        for d in info.get("differences", []) if not info["identical"] else []:
            print(f"    {d}")
    print("IDENTICAL apart from render timestamps" if res["ok"] else "DIFFERENT")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
