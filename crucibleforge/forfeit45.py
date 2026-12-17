"""Forfeits (4.5.1): an owner-declared record that one job the provider never answered counts as a failed answer.

A job (model, case, repeat) whose every try ended in a transport failure is MISSING (scoring45.job_missing_reason
"error"), and a model with a missing job is not ranked. When the provider keeps failing on the same job, the person
running the benchmark may declare that job a forfeit:

    crucibleforge --results DIR forfeit --models LABEL --case CASE [--repeat N] --reason "TEXT" [--undo]

The record lives in ``forfeits.json`` beside the run's stored rows (a list of ``{model, case_id, repeat, reason,
declared, attempts: [{ts, detail}]}``). It is never written automatically, and only for a job that is MISSING with
reason ``error`` after at least MIN_ATTEMPTS stored error rows, none of them a provider policy block (a refusal is
the model side's answer, scored by its own rule, never a forfeit): kind ``no_answer``. Since the owner's
standardised ruling (2026-11-27) a job the judge still cannot grade after one judge re-run (MISSING with a judge-gap
reason, JUDGE_GAPS) can be declared too, with ``--after-rejudge``: kind ``ungradable``, recording the job's stored row
count and finish reasons (status fields only, never text). Since the owner's ruling of 2026-12-14 ("mark anything cut
off as 0") a job the context window cut (MISSING with reason ``ctx_short``) can be declared with ``--after-rerun`` once
its one re-run was made and it is still cut: kind ``cut``. Since the owner's direction of 2026-12-16 (I-220: "the
engine change that scores a too-long case as a miss") a job SKIPPED because it needs more context than the model's own
maximum can be declared with ``--too-long --model-max N`` (every such job of the model at once, toolong.py): kind
``too_long``. It is refused for a job whose served window was below N: that window was our plan, not the model's.

With a record on file the report scores that job exactly as a failed answer (report._forfeit_failed, applied where
the board reads its rows, report.board_view: grade fail, 0 points, every check failed, and on a Fixes unit the bug-fix
checker's verdict for an empty reply), so it enters the totals, the ranges and the rank like any other failed job, and the
model's notes say so. The stored rows are never changed: the record is read at load time, in memory only. A record
whose job is no longer MISSING (a later run answered it) has no effect: the answer counts.
"""
from __future__ import annotations

import csv
import json
import logging
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .config import results_dir

log = logging.getLogger(__name__)

FILENAME = "forfeits.json"
#: the record's ``kind``: a job the provider never answered (MISSING, reason ``error``) ...
NO_ANSWER = "no_answer"
#: ... or a job whose answer the judge could not grade after a second pass (MISSING with a judge-gap reason)
UNGRADABLE = "ungradable"
#: ... or a job whose prompt did not fit the context window, still cut after its one re-run (MISSING, ``ctx_short``)
CUT = "cut"
#: ... or a job skipped because it needs more context than the model's own maximum (toolong.py; not a MISSING job:
#: a skipped row is never scored and never missing, so its part is "not fully measured")
TOO_LONG = "too_long"
#: ... or a ladder-judged session unit the judge could not place, also on a second pass (a session that does not fit
#: the judge's context). Not a MISSING job: the unit waits as "judge pending" until this record counts it 0
UNPLACED = "unplaced"
#: the missing reason a context-window cut has (scoring45.job_missing_reason)
CUT_REASONS = ("ctx_short",)
#: a cut job is zeroed only when it is stored from at least this many bench runs: the first run and its one re-run
MIN_CUT_RUNS = 2
#: the judge-gap reasons scoring45.job_missing_reason can return (scoring45._row_judge_gap): a judged row with no
#: verdict at all, or one whose verdict could not be read. Every other reason (ctx_short, empty, content_filter) is
#: no judge gap; ``ctx_short`` is the CUT kind; empty and content_filter are never a forfeit.
JUDGE_GAPS = ("unjudged", "judge_failed")
#: the missing reason each kind applies to
REASONS = {NO_ANSWER: ("error",), UNGRADABLE: JUDGE_GAPS, CUT: CUT_REASONS}
#: stored error rows a job needs before it can be declared a forfeit
MIN_ATTEMPTS = 3
#: the row key (and _counted_failed reason) a forfeited job's rows carry in memory
ROW_KEY = "forfeit"

_CACHE: dict = {}


def path(folder: Path | str | None = None) -> Path:
    return Path(folder or results_dir()) / FILENAME


def _norm_repeat(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def key_of(case_id, repeat) -> tuple[str, int | None]:
    return (str(case_id), _norm_repeat(repeat))


def load(folder: Path | str | None = None) -> list[dict]:
    """The records of one results folder ([] when there is no file). An unreadable file is logged and read as no
    record at all: the jobs then stay MISSING (not ranked), which is the safe side."""
    p = path(folder)
    try:
        st = p.stat()
    except OSError:
        return []
    ck = (str(p), st.st_mtime_ns, st.st_size)
    if ck in _CACHE:
        return _CACHE[ck]
    try:
        body = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(body, list) or not all(isinstance(x, dict) for x in body):
            raise ValueError("not a list of records")
    except (OSError, ValueError) as e:
        log.warning("%s unreadable (%s): no forfeit applied", p, e)
        body = []
    _CACHE.clear()
    _CACHE[ck] = body
    return body


def kind_of(rec: dict) -> str:
    """A record's kind; a record written before kinds existed is a no-answer forfeit."""
    return rec.get("kind") or NO_ANSWER


def records_for(label: str, folder: Path | str | None = None) -> dict[tuple, dict]:
    """{(case_id, repeat): record} of one model."""
    return {key_of(r.get("case_id"), r.get("repeat")): r for r in load(folder)
            if r.get("model") == label and r.get("case_id")}


def apply(label: str, rows: list[dict], refusal_ids, fail_row, unplaced=None) -> list[dict]:
    """The board rows of ``label`` with each forfeited job's rows replaced by ``fail_row(row)``, the failed answer
    (report._forfeit_failed), in memory. A record applies only while its job is MISSING with reason ``error`` on these
    rows (the newest run of each job), or, for an ``ungradable`` record, with a judge-gap reason (JUDGE_GAPS).
    An ``unplaced`` record applies while ``unplaced(job_rows, record)`` is true (report._forfeit_rows: the unit is
    still "judge pending" AND its newest replies are the ones the record was declared for); without that callable it
    never applies.
    ``rows`` is returned unchanged (same object) when nothing applies."""
    from . import toolong as _tl
    recs = records_for(label)
    stamped = any(r.get(_tl.STAMP) and _tl.context_skip(r) for r in rows)
    if not recs and not stamped:
        return rows
    from .scoring45 import job_missing_reason
    jobs: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        if r.get("category") != "perf":
            jobs[key_of(r.get("case_id"), r.get("repeat"))].append(r)
    hit = {k for k in recs if k in jobs and kind_of(recs[k]) not in (TOO_LONG, UNPLACED)
           and job_missing_reason(jobs[k], refusal_ids) in REASONS.get(kind_of(recs[k]), ())}
    if unplaced is not None:
        hit |= {k for k in recs if k in jobs and kind_of(recs[k]) == UNPLACED and unplaced(jobs[k], recs[k])}
    # too long for the model's own context (toolong.py): every row of the job is a context skip served at the
    # model's own maximum, from the declared record or, for a row stored since 2026-12-16, the runner's own stamp
    tl = {k for k, rs in jobs.items()
          if all(_tl.at_model_max(r, (recs.get(k) or {}).get("model_max")
                                  if kind_of(recs.get(k) or {}) == TOO_LONG else None) for r in rs)}
    if not hit and not tl:
        return rows
    out = []
    for r in rows:
        k = key_of(r.get("case_id"), r.get("repeat"))
        if r.get("category") == "perf":
            out.append(r)
        elif k in tl:
            out.append(fail_row(_tl.as_miss(r)))
        elif k in hit:
            out.append(fail_row(r))
        else:
            out.append(r)
    return out


def applied(label: str, by_t: dict[int, list[dict]]) -> list[dict]:
    """The forfeits in force on these rows (``report.json`` ``forfeits``): case_id, repeat, reason, attempts (count),
    declared. [] when no row is a forfeited one."""
    keys = {key_of(r.get("case_id"), r.get("repeat")) for rows in by_t.values() for r in rows if r.get(ROW_KEY)}
    if not keys:
        return []
    recs = records_for(label)
    return [{"case_id": recs[k].get("case_id"), "repeat": recs[k].get("repeat"), "kind": kind_of(recs[k]),
             "reason": recs[k].get("reason") or "", "attempts": len(recs[k].get("attempts") or []),
             "declared": recs[k].get("declared")}
            for k in sorted(keys, key=lambda k: (k[0], k[1] or 0)) if k in recs]


def split_missing(by_t: dict[int, list[dict]], refusal_ids=frozenset()) -> tuple[dict, list[dict]]:
    """scoring45.split_missing over every job but the forfeited ones (rows marked ROW_KEY by :func:`apply`), which
    stay scored as they stand: a failed answer. Row order is kept. scoring45 itself is not changed, so the scorer
    stamp does not move for a record that is data, not code. Without a forfeited row it is split_missing itself."""
    from .scoring45 import split_missing as _split
    if not any(r.get(ROW_KEY) for rows in by_t.values() for r in rows):
        return _split(by_t, refusal_ids)
    rest, missing = _split({t: [r for r in rows if not r.get(ROW_KEY)] for t, rows in by_t.items()}, refusal_ids)
    kept = {id(r) for rows in rest.values() for r in rows}
    return {t: [r for r in rows if r.get(ROW_KEY) or id(r) in kept] for t, rows in by_t.items()}, missing


def note(forfeits: list[dict]) -> str | None:
    """The model's one plain line: "1 job counted as 0: PATCHFIX-core-4-1, the provider never answered in 5 tries",
    or, for a job the judge could not grade, "1 job counted as 0: <case>, the judge could not grade the answer after
    a second pass"."""
    # a job too long for the model's own context is said in the row's generated note (cutzero.clauses), per part
    forfeits = [f for f in forfeits or [] if kind_of(f) != TOO_LONG]
    if not forfeits:
        return None
    n = len(forfeits)

    def one(f: dict) -> str:
        rep = _norm_repeat(f.get("repeat"))
        return f"{f.get('case_id')}" + (f" repeat {rep}" if rep not in (None, 1) else "")

    def why(f: dict) -> str:
        if kind_of(f) == UNGRADABLE:
            return "the judge could not grade the answer after a second pass"
        if kind_of(f) == CUT:
            return "the prompt did not fit the context window, also after a re-run"
        if kind_of(f) == UNPLACED:
            return "the judge could not fit the session into its context, also on a second pass"
        return f"the provider never answered in {f.get('attempts') or 'several'} tries"

    if n == 1:
        return f"1 job counted as 0: {one(forfeits[0])}, {why(forfeits[0])}"
    if all(kind_of(f) == NO_ANSWER for f in forfeits):
        return (f"{n} jobs counted as 0, the provider never answered: "
                + ", ".join(f"{one(f)} ({f.get('attempts') or 'several'} tries)" for f in forfeits))
    return f"{n} jobs counted as 0: " + "; ".join(f"{one(f)}, {why(f)}" for f in forfeits)


# ------------------------------------------------------------------ the CLI command

def _error_attempts(folder: Path, label: str, case_id: str, repeat: int) -> list[dict]:
    """The stored ``grade == error`` rows of one job in ``runs.csv`` (numeric and status fields only)."""
    p = Path(folder) / "runs.csv"
    if not p.is_file():
        return []
    csv.field_size_limit(1 << 30)
    out = []
    with open(p, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if (r.get("model_label") == label and r.get("case_id") == case_id
                    and _norm_repeat(r.get("repeat")) == repeat and r.get("grade") == "error"):
                out.append(r)
    return out


def _job_rows(folder: Path, label: str, case_id: str, repeat: int) -> list[dict]:
    """Every stored row of one job in ``runs.csv``; only its status fields are ever used (never its text)."""
    p = Path(folder) / "runs.csv"
    if not p.is_file():
        return []
    csv.field_size_limit(1 << 30)
    with open(p, newline="", encoding="utf-8") as fh:
        return [{"finish_reason": r.get("finish_reason") or "", "grade": r.get("grade") or "",
                 "bench_run_id": r.get("bench_run_id") or ""}
                for r in csv.DictReader(fh)
                if r.get("model_label") == label and r.get("case_id") == case_id
                and _norm_repeat(r.get("repeat")) == repeat]


def _write(folder: Path, records: list[dict]) -> None:
    p = path(folder)
    tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(records, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def missing_reason(label: str, cfg: dict | None, case_id: str, repeat: int) -> str | None:
    """Why the job is MISSING on this folder's board right now (None = it is scored), from the report's own rows."""
    from . import report
    rows, era = report.board_view(label, cfg)
    st = report.tier_model_stats(label, cfg, rows, report.load_meta(label), era)
    for m in st.get("missing_jobs") or []:
        if m.get("case_id") == case_id and _norm_repeat(m.get("repeat")) == repeat:
            return m.get("reason")
    return None


def unplaced_unit(label: str, cfg: dict | None, case: str, repeat: int = 1, folder: Path | str | None = None
                  ) -> tuple[dict | None, str | None]:
    """(info, refusal) for the ladder-judged session unit ``case`` (a unit id such as ``FLAT-chatrp_pilot_s1-002`` or a
    stored row case_id such as ``<unit>-r1-a1``). ``info`` = {case_id, repeat, unit, part, anchor_sha} when the board
    holds the unit as "judge pending" (chains.ladder_state) AND the rung check of the board's judge is complete (so the
    missing placement is the unit's own, not a ladder that was never checked). Otherwise ``info`` is None and
    ``refusal`` says why in plain words, or is None when ``case`` is no ladder session unit at all (or is one that is
    placed)."""
    from . import chains as _chains
    from . import report
    from . import rpladder as _rl
    rows, _era = report.board_view(label, cfg, raw=True)
    prof = report._tier_profile(cfg)
    if not prof:
        return None, None
    hits: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        ch = r.get("chain")
        if (isinstance(ch, dict) and case in (ch.get("id"), r.get("case_id"))
                and _norm_repeat(r.get("repeat")) == repeat):
            hits[key_of(r.get("case_id"), r.get("repeat"))].append(r)
    if len(hits) != 1:
        return None, None
    (k, rs), = hits.items()
    state = _chains.ladder_state(rs, prof)
    if state == "decided":
        return None, ("the board scores this session without the judge (an empty, cut, degenerate or "
                      "out-of-character reply): it is not waiting for a placement, so there is nothing to forfeit")
    if state == "filtered":
        return None, ("the session is held for a provider filter stop, not for a placement: "
                      "re-run it, a forfeit does not apply")
    if state != "pending":
        return None, None
    j = prof.get("judge")
    jmodel = j.get("model_id") if isinstance(j, dict) else None
    try:
        cards = _rl.load()
        done = _rl.load_check(Path(folder or results_dir()), cards, jmodel)["checked"]
        complete = set(done) == set(_rl.flat(cards))
    except (_rl.LadderError, OSError, ValueError, KeyError):
        complete = False
    if not complete:
        return None, "the rung check of the board's judge is not complete yet: finish it first"
    return {"case_id": k[0], "repeat": k[1], "unit": str(rs[0]["chain"]["id"]),
            "part": str(rs[0]["chain"].get("part") or ""), "anchor_sha": _chains.unit_reply_sha(rs)}, None


def declare(folder: Path, label: str, case_id: str, repeat: int, reason: str, cfg: dict | None,
            undo: bool = False, now: str | None = None, after_rejudge: bool = False,
            after_rerun: bool = False) -> tuple[int, str]:
    """(exit code, one line). Writes or removes the record; refuses (exit 1) when the job does not qualify.

    - no answer (MISSING, reason ``error``): at least MIN_ATTEMPTS stored error rows, none a policy block;
    - ungradable (MISSING with a judge-gap reason, JUDGE_GAPS): only with ``after_rejudge`` (the caller says one
      judge re-run was made); the reason is checked here, now, either way;
    - cut (MISSING with reason ``ctx_short``): only with ``after_rerun`` (the caller says the job's one re-run was made
      and finished; owner 2026-12-14: a cut answer counts as 0 after that re-run)."""
    folder = Path(folder)
    recs = load(folder)
    k = key_of(case_id, repeat)
    mine = [r for r in recs if r.get("model") == label and key_of(r.get("case_id"), r.get("repeat")) == k]
    job = f"{label} {case_id} repeat {repeat}"
    if not mine:
        # an unplaced record is stored under the session row's case_id; a unit id names it too (--undo, duplicates)
        mine = [r for r in recs if r.get("model") == label and kind_of(r) == UNPLACED and r.get("unit") == case_id
                and _norm_repeat(r.get("repeat")) == _norm_repeat(repeat)]
    if undo:
        if not mine:
            return 1, f"forfeit: no record for {job} in {path(folder)}"
        _write(folder, [r for r in recs if r not in mine])
        return 0, f"forfeit removed: {job} (the job is MISSING again)"
    if mine and not all(kind_of(r) == UNPLACED for r in mine):
        return 1, f"forfeit: {job} is already on record (use --undo first)"
    if not (reason or "").strip():
        return 1, "forfeit: --reason is required (say why, in plain words)"
    errs = _error_attempts(folder, label, case_id, repeat)
    why = missing_reason(label, cfg, case_id, repeat)
    stamp = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    if why is None and not after_rerun:
        # a ladder-judged session unit the judge could not place is not a MISSING job: it waits as "judge pending"
        unit, refusal = unplaced_unit(label, cfg, case_id, repeat, folder)
        if refusal:
            return 1, f"forfeit refused: {job}: {refusal}"
        if unit is not None:
            if not after_rejudge:
                return 1, (f"forfeit refused: {job} is a session the judge could not place: re-run the finish step "
                           "once, then pass --after-rejudge")
            old = [r for r in recs if r.get("model") == label and kind_of(r) == UNPLACED
                   and _norm_repeat(r.get("repeat")) == _norm_repeat(unit["repeat"])
                   and (r.get("case_id") == unit["case_id"] or r.get("unit") == unit["unit"])]
            if any(r.get("anchor_sha") == unit["anchor_sha"] for r in old):
                return 1, f"forfeit: {job} is already on record (use --undo first)"
            stored = _job_rows(folder, label, unit["case_id"], unit["repeat"])
            fins: dict[str, int] = {}
            for r in stored:
                fins[r["finish_reason"] or "none"] = fins.get(r["finish_reason"] or "none", 0) + 1
            rec = {"model": label, "case_id": unit["case_id"], "repeat": unit["repeat"], "kind": UNPLACED,
                   "unit": unit["unit"], "part": unit["part"], "anchor_sha": unit["anchor_sha"],
                   "reason": reason.strip(), "declared": stamp, "stored_rows": len(stored),
                   "finish_reasons": dict(sorted(fins.items())), "attempts": []}
            _write(folder, [r for r in recs if r not in old] + [rec])
            if old:
                return 0, (f"forfeit replaced: {job} (unit {unit['unit']}): the earlier record was for other answers; "
                           f"the new answers count as 0 (record in {path(folder)})")
            return 0, (f"forfeit recorded: {job} (unit {unit['unit']}) counts as 0: the judge could not place the "
                       f"session after a second pass (record in {path(folder)})")
    if why in CUT_REASONS:
        if not after_rerun:
            return 1, (f"forfeit refused: {job} is MISSING with reason {why!r} (the context window cut it): give it "
                       "its one re-run first, then pass --after-rerun")
        stored = _job_rows(folder, label, case_id, repeat)
        runs = {r["bench_run_id"] for r in stored if r["bench_run_id"]}
        if len(runs) < MIN_CUT_RUNS:
            return 1, (f"forfeit refused: {job} is stored from {len(runs)} run(s); a cut job counts as 0 only after its "
                       f"re-run is stored too (at least {MIN_CUT_RUNS} runs)")
        fins: dict[str, int] = {}
        for r in stored:
            fins[r["finish_reason"] or "none"] = fins.get(r["finish_reason"] or "none", 0) + 1
        rec = {"model": label, "case_id": case_id, "repeat": repeat, "kind": CUT, "reason": reason.strip(),
               "declared": stamp, "missing_reason": why, "stored_rows": len(stored),
               "finish_reasons": dict(sorted(fins.items())), "attempts": []}
        _write(folder, recs + [rec])
        return 0, (f"forfeit recorded: {job} ({why}) counts as a failed answer "
                   f"(after its re-run; record in {path(folder)})")
    if after_rerun:
        return 1, (f"forfeit refused: --after-rerun is for a job the context window cut; {job} is "
                   + (f"MISSING with reason {why!r}" if why else "not MISSING (it is scored)"))
    if not after_rejudge:
        refused = _no_answer_guard(job, errs)
        if refused:
            return 1, refused + "; for a job the judge could not grade, re-run the judge once and pass --after-rejudge"
    if why == "error":
        refused = _no_answer_guard(job, errs)
        if refused:
            return 1, refused
        rec = {"model": label, "case_id": case_id, "repeat": repeat, "kind": NO_ANSWER, "reason": reason.strip(),
               "declared": stamp,
               "attempts": [{"ts": r.get("ts"), "detail": r.get("grade_detail")} for r in errs]}
        _write(folder, recs + [rec])
        return 0, (f"forfeit recorded: {job} counts as a failed answer "
                   f"({len(errs)} tries on record in {path(folder)})")
    if why in JUDGE_GAPS:
        if not after_rejudge:
            return 1, (f"forfeit refused: {job} is MISSING with reason {why!r} (the judge could not grade it): "
                       "re-run the judge once, then pass --after-rejudge")
        stored = _job_rows(folder, label, case_id, repeat)
        fins: dict[str, int] = {}
        for r in stored:
            fins[r["finish_reason"] or "none"] = fins.get(r["finish_reason"] or "none", 0) + 1
        rec = {"model": label, "case_id": case_id, "repeat": repeat, "kind": UNGRADABLE, "reason": reason.strip(),
               "declared": stamp, "missing_reason": why, "stored_rows": len(stored),
               "finish_reasons": dict(sorted(fins.items())), "attempts": []}
        _write(folder, recs + [rec])
        return 0, (f"forfeit recorded: {job} ({why}) counts as a failed answer "
                   f"(after a judge re-run; record in {path(folder)})")
    return 1, (f"forfeit refused: {job} is "
               + (f"MISSING with reason {why!r}, neither 'error' nor a judge gap ({', '.join(JUDGE_GAPS)})"
                  if why else "not MISSING (it is scored)"))


def _no_answer_guard(job: str, errs: list[dict]) -> str | None:
    """Why a no-answer forfeit is refused on its stored error rows, or None."""
    if len(errs) < MIN_ATTEMPTS:
        return (f"forfeit refused: {job} has {len(errs)} stored error row(s) in runs.csv; at least {MIN_ATTEMPTS} "
                "are needed")
    from .scoring45 import _policy_block
    blocked = [r for r in errs if _policy_block({**r, "error": r.get("grade_detail")})]
    if blocked:
        return (f"forfeit refused: {len(blocked)} of the job's error rows are a provider policy block "
                "(a refusal is scored by its own rule, never a forfeit)")
    return None


def declare_too_long(folder: Path, label: str, model_max: int, reason: str, cfg: dict | None,
                     case_id: str | None = None, undo: bool = False, now: str | None = None) -> tuple[int, list[str]]:
    """(exit code, lines). Records kind ``too_long`` for every job of ``label`` (or the one ``case_id``) that the
    board holds only as a context skip (toolong.context_skip): the job needed more context than the window served.
    ``model_max`` is the model's own maximum context (its trained window, as the rig publishes it, or the card's),
    stated by the caller: the engine cannot read it from a stored row written before the runner stamped it.

    Refused (exit 1, nothing written) when any such job was served LESS than ``model_max``: that window was our plan
    (the rig served less, a narrower round), so the job is owed a re-run at the model's window and is never a 0.
    Jobs already on record are left as they are. ``undo`` removes the model's ``too_long`` records."""
    folder = Path(folder)
    recs = load(folder)
    if undo:
        keep = [r for r in recs if not (r.get("model") == label and kind_of(r) == TOO_LONG
                                        and (case_id is None or r.get("case_id") == case_id))]
        if len(keep) == len(recs):
            return 1, [f"forfeit: no too-long record for {label} in {path(folder)}"]
        _write(folder, keep)
        return 0, [f"forfeit removed: {len(recs) - len(keep)} too-long record(s) of {label} (skipped again)"]
    if not (reason or "").strip():
        return 1, ["forfeit: --reason is required (say why, in plain words)"]
    try:
        model_max = int(model_max)
    except (TypeError, ValueError):
        model_max = 0
    if model_max <= 0:
        return 1, ["forfeit refused: --model-max must be the model's own maximum context in tokens (> 0)"]
    from . import report
    from . import toolong as _tl
    rows, _era = report.board_view(label, cfg, raw=True)     # unscored: the skips themselves, bank rows included
    jobs: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        if r.get("category") != "perf" and (case_id is None or r.get("case_id") == case_id):
            jobs[key_of(r.get("case_id"), r.get("repeat"))].append(r)
    skipped = {k: [_tl.context_skip(r) for r in rs] for k, rs in jobs.items()
               if rs and all(_tl.context_skip(r) for r in rs)}
    if not skipped:
        return 1, [f"forfeit refused: no job of {label}" + (f" {case_id}" if case_id else "")
                   + " is held on the board only as a context skip ('needs N ctx > model M')"]
    ours = {k: v for k, v in skipped.items() if min(s[1] for s in v) < model_max}
    if ours:
        lines = [f"forfeit refused: {len(ours)} job(s) of {label} were served less than the model's own maximum "
                 f"({model_max}): our plan, not the model; re-run them at the model's window first:"]
        lines += [f"  {k[0]} repeat {k[1]}: served {min(s[1] for s in v)}, needs {max(s[0] for s in v)}"
                  for k, v in sorted(ours.items(), key=lambda kv: (kv[0][0], kv[0][1] or 0))]
        return 1, lines
    have = {key_of(r.get("case_id"), r.get("repeat")) for r in recs if r.get("model") == label}
    stamp = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    new = [{"model": label, "case_id": k[0], "repeat": k[1], "kind": TOO_LONG, "reason": reason.strip(),
            "declared": stamp, "model_max": model_max, "served": min(s[1] for s in v),
            "needed": max(s[0] for s in v), "attempts": []}
           for k, v in sorted(skipped.items(), key=lambda kv: (kv[0][0], kv[0][1] or 0)) if k not in have]
    if new:
        _write(folder, recs + new)
    return 0, [f"forfeit recorded: {len(new)} job(s) of {label} too long for the model's own context ({model_max}) "
               f"count as failed answers ({len(skipped) - len(new)} already on record; record in {path(folder)})"]
