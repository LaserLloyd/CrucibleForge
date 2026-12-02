"""``crucibleforge board``: the board table (boardtable.py). add / rescore / render / status.

    crucibleforge --results R board add LABEL|FOLDER ... [--public] [--profile P]
    crucibleforge --results R board add --changed [--public]     every board model with no record or changed inputs
    crucibleforge --results R board rescore --all [--public]     recompute every record (deliberate)
    crucibleforge --results R board render [--public] [--out DIR] [--allow-other-judge] [--allow-placeholders]
    crucibleforge --results R board status [--public] [--json]

``render`` writes the same files as ``report`` (``--public``: ``report --public``) from the records alone. The full
``report`` stays the audit path: both run the same code.

Exit codes: 0 done; 1 status: a model to add (missing or changed); 2 usage; 3 a private term in a public render;
4/5/6 the publish refusals of ``report --public`` (hosted row without effort / placeholders / another judge);
7 a record does not fit this board (stale step: add the model again); 8 a board model has no record.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def _profile_name(args) -> str:
    from .profiles import DEFAULT_PROFILE
    return getattr(args, "profile", None) or DEFAULT_PROFILE


def _audience(args) -> str:
    from .boardtable import audience_name
    return audience_name(bool(getattr(args, "public", False)), _profile_name(args))


def _label_of(item: str, results: Path) -> str:
    """A label, or a result folder holding exactly one transcripts_<label>.jsonl (its model must be on the board)."""
    p = Path(item)
    if p.is_dir():
        files = sorted(p.glob("transcripts_*.jsonl"))
        if len(files) != 1:
            raise ValueError(f"{item}: a folder must hold exactly one transcripts_<label>.jsonl (found {len(files)})")
        return files[0].name[len("transcripts_"):-len(".jsonl")]
    return item


def _publish_checks(label: str, cfg, profile: str) -> dict:
    """report --public's per-model refusals (cli._cmd_report), taken when the record is made: they read rows."""
    from .adult_guard import ARCHIVE_PROFILES
    from .cli import disclosure_problems
    from .report import other_judge_ids
    if profile in ARCHIVE_PROFILES:
        return {"disclosure": [], "other_judge": []}
    return {"disclosure": (disclosure_problems(cfg, [label]) or {}).get(label, []),
            "other_judge": list(other_judge_ids(label, cfg) or [])}


def _with_render_scope(fn):
    from . import gen as _gen
    was = bool(_gen._MAT_CACHE_ON[0])
    _gen.enable_materialize_cache()          # as cmd_report: a render asks for each generated case ~5 times
    try:
        return fn()
    finally:
        _gen.enable_materialize_cache(was)


def cmd_add(args, cfg, labels: list[str]) -> int:
    from . import boardtable as bt
    from . import report
    from .config import results_dir
    results = Path(results_dir())
    public = bool(getattr(args, "public", False))
    profile = _profile_name(args)
    audience = _audience(args)
    on_board = set(report.board_labels())
    missing = [l for l in labels if l not in on_board]
    if missing:
        print(f"refused: not on this board ({results}): {', '.join(missing)}; assemble the folder first",
              file=sys.stderr)
        return 2
    if not labels:
        print(f"board add: nothing to add ({audience})")
        return 0
    extra = {}
    for l in labels:
        any_, only = report.archive_scan(results / f"transcripts_{l}.jsonl")
        extra[l] = {"archive_rows": {"any": any_, "only": only}, "rows_file": (results / f"transcripts_{l}.jsonl").is_file()}
        if public:
            extra[l]["publish_checks"] = _publish_checks(l, cfg, profile)
    session = bt.Session("record", results)
    tok = report._TABLE.set(session)
    try:
        _with_render_scope(lambda: report.generate(",".join(labels), write=False, public=public, cfg=cfg or None))
    except report.PrivateLeak as e:
        print(f"refused: {e}", file=sys.stderr)
        return 3
    finally:
        report._TABLE.reset(tok)
    for l in labels:
        if l not in session.entries:
            print(f"board add: {l}: no record made", file=sys.stderr)
            return 2
        kind = session.entries[l]["kind"]
        summary = {"kind": kind}
        rec = bt.make_record(l, audience, profile, session, cfg, {**extra[l], "summary": summary})
        p = bt.write_record(results, audience, rec)
        print(f"board add: {l} ({kind}, {len(rec['calls'])} step(s)) -> {p}")
    return 0


def cmd_render(args, cfg) -> int:
    from . import boardtable as bt
    from . import report
    from .config import results_dir
    results = Path(results_dir())
    public = bool(getattr(args, "public", False))
    audience = _audience(args)
    try:
        table = bt.load_table(results, audience)
    except bt.TableError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 7
    board = report.board_labels()
    missing = [l for l in board if l not in table]
    if missing:
        print(f"refused: {len(missing)} board model(s) have no record ({audience}): {', '.join(missing)}; "
              f"`board add --changed{' --public' if public else ''}` adds them", file=sys.stderr)
        return 8
    if public:
        from .report import doc_placeholders
        left = [] if getattr(args, "allow_placeholders", False) else doc_placeholders()
        if left:
            print("refused: the docs still carry placeholders that a launch render must not ship "
                  "(--allow-placeholders to render anyway):", file=sys.stderr)
            for f, t in left:
                print(f"  {f}: {t}", file=sys.stderr)
            return 5
        checks = {l: (table[l].get("publish_checks") or {}) for l in board}
        bad = {l: c["disclosure"] for l, c in checks.items() if c.get("disclosure")}
        if bad:
            for label, ids in bad.items():
                print(f"refused: {label}: {len(ids)} hosted row(s) without a recorded reasoning effort "
                      f"({', '.join(ids[:8])}{' ...' if len(ids) > 8 else ''}); re-run them", file=sys.stderr)
            return 4
        if not getattr(args, "allow_other_judge", False):
            found = {l: c["other_judge"] for l, c in checks.items() if c.get("other_judge")}
            if found:
                print("refused: board render --public: judged by a judge other than the profile's: "
                      + "; ".join(f"{label}: {', '.join(ids)}" for label, ids in sorted(found.items()))
                      + ". Pass --allow-other-judge to publish your own board with them", file=sys.stderr)
                return 6
        else:
            cfg = {**(cfg or {}), "_allow_other_judge": True}
    flags = [table[l].get("archive_rows") or {} for l in board]
    archive_rows = bool(flags) and all(f.get("only", True) for f in flags) and any(f.get("any") for f in flags)
    session = bt.Session("replay", results, {l: table[l] for l in board})
    tok = report._TABLE.set(session)
    try:
        md = _with_render_scope(lambda: report.generate(None, write=True, public=public,
                                                        out_dir=getattr(args, "out", None), cfg=cfg or None,
                                                        archive_rows=archive_rows))
    except bt.TableError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 7
    except report.PrivateLeak as e:
        print(f"refused: {e}", file=sys.stderr)
        return 3
    finally:
        report._TABLE.reset(tok)
    print(report.scorecard_section(md))
    where = (getattr(args, "out", None) or report.public_dir()) if public else results
    print(f"board render: {len(board)} model(s) from the table ({audience}) -> {where}")
    return 0


def cmd_status(args, cfg) -> int:
    from . import boardtable as bt
    from . import report
    from .config import results_dir
    results = Path(results_dir())
    audience = _audience(args)
    rows = bt.status_rows(results, audience, cfg, report.board_labels())
    if getattr(args, "json", False):
        print(json.dumps({"audience": audience, "records": rows}, indent=1))
    else:
        print(f"board table {audience} in {bt.table_dir(results, audience)}")
        for r in rows:
            flag = "  (other scoring sources)" if r.get("other_scoring") else ""
            stamp = (f"  {r.get('computed_at')} {r.get('engine_commit')} {str(r.get('scoring_fingerprint'))[:12]}"
                     if r["state"] != "missing" else "")
            why = f"  [{'; '.join(r['why'])}]" if r.get("why") else ""
            print(f"  {r['state']:<8} {r['label']}{stamp}{why}{flag}")
        n = {s: sum(1 for r in rows if r["state"] == s) for s in ("current", "changed", "missing")}
        other = sum(1 for r in rows if r.get("other_scoring"))
        print(f"{n['current']} current, {n['changed']} changed, {n['missing']} missing; "
              f"{other} made by other scoring sources (flag only: `board rescore --all` recomputes)")
    todo = [r for r in rows if r["state"] in ("missing", "changed") and "no longer on the board" not in r["why"]]
    return 1 if todo else 0


def cmd_board(args, cfg) -> int:
    from . import boardtable as bt
    from . import report
    from .config import results_dir
    action = args.board_cmd
    if action == "render":
        return cmd_render(args, cfg)
    if action == "status":
        return cmd_status(args, cfg)
    results = Path(results_dir())
    items = list(getattr(args, "items", None) or [])
    try:
        labels = [_label_of(i, results) for i in items]
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    if getattr(args, "all", False):
        labels = report.board_labels()
    elif getattr(args, "changed", False):
        rows = bt.status_rows(results, _audience(args), cfg, report.board_labels())
        labels = [r["label"] for r in rows if r["state"] in ("missing", "changed")
                  and "no longer on the board" not in r["why"]]
    if action == "rescore" and not (labels or getattr(args, "all", False)):
        print("refused: board rescore needs --all or the labels to recompute", file=sys.stderr)
        return 2
    if action == "add" and not (labels or getattr(args, "changed", False)):
        print("refused: board add needs labels, folders, --changed or --all", file=sys.stderr)
        return 2
    return cmd_add(args, cfg, sorted(dict.fromkeys(labels)))


def add_parser(sub) -> None:
    p = sub.add_parser("board", help="the board table: add finished models once, render the board from the records")
    bs = p.add_subparsers(dest="board_cmd", required=True)
    for name, hlp in (("add", "compute and store the record of each named model (labels or result folders)"),
                      ("rescore", "recompute records deliberately (--all, or the labels named)"),
                      ("render", "write the board files from the records alone"),
                      ("status", "every record with its stamp; what changed; models with no record")):
        q = bs.add_parser(name, help=hlp)
        q.add_argument("--public", action="store_true", help="the public board's records (as report --public)")
        q.add_argument("--profile", default=None, help="the profile the board is built for (default: bench45)")
        if name in ("add", "rescore"):
            q.add_argument("items", nargs="*", help="model labels or result folders")
            q.add_argument("--all", action="store_true", help="every model on the board")
        if name == "add":
            q.add_argument("--changed", action="store_true",
                           help="every board model with no record or with changed inputs (board status)")
        if name == "render":
            q.add_argument("--out", default=None, help="with --public: output directory")
            q.add_argument("--allow-other-judge", action="store_true", help="as report --public")
            q.add_argument("--allow-placeholders", action="store_true", help="as report --public")
        if name == "status":
            q.add_argument("--json", action="store_true")
