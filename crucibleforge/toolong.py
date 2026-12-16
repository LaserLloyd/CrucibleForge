"""A prompt that does not fit the model's own context counts as 0 (owner 2026-12-16, after I-220).

A job whose prompt (or whose fixed budget, for a code-bank row) needs more context than the window it was served is
stored as SKIPPED: ``grade: skipped``, ``grade_detail: "needs N ctx > model M"`` (runner, the code-bank load floor and
every ``min_context`` case). Until now such a job had no scored row, so its part stayed "not fully measured" and the
model was never ranked (Qwen3 8B: Reads code measured 0.4 of 1, Fixes 1.8 of 3).

The rule, in line with the cut-is-zero rule of 2026-12-14 and with PLAN-451-LIMITS step 6 (a job that does not fit
the model's own maximum is a scored miss, ``runner.CONTEXT_MODEL_MAX``):

- **Served at the model's own maximum** (the window M we served is at least the model's own maximum context, its
  trained window or the registry's ``max_context``): the model cannot take this job. The skipped row counts as a
  failed answer (0) in its part and the part is measured. The row note says how many: "In <part>, n of N prompts did
  not fit the model's context; they count as 0."
- **Served below the model's own maximum** (the rig served less, a narrower round, a fallback load: OUR plan): the
  row stays skipped (not measured, the model is not ranked) until it is re-run at the model's window. Never a 0.

The engine knows which one it was only when the run said so. Two sources, both checked here:

1. A row stored since this change carries the runner's stamp ``model_max_ctx`` (the model's own maximum at the time);
   it is a miss only when the window in its detail is at least that maximum.
2. A row stored before carries no stamp. The person running the benchmark declares the model's own maximum once per
   model (``crucibleforge forfeit --models L --too-long --model-max N``, a forfeit record of kind ``too_long`` per
   job, forfeit45.py); the command refuses any job whose served window is below N (our plan), and the record applies
   only while the job's newest rows are still that skip.

The stored rows are never changed: the failed answer is made in memory where the board reads its rows
(report._forfeit_rows -> forfeit45.apply), like every forfeit.
"""
from __future__ import annotations

import re

#: the runner's detail on a row skipped for its context need (runner._run_case_repeat)
SKIP_RE = re.compile(r"needs (\d+) ctx > model (\d+)")
#: the runner's stamp on such a row (since 2026-12-16): the model's own maximum context when the row was skipped
STAMP = "model_max_ctx"
#: the row key a zeroed too-long row carries in memory (also report.row_loss_classes' "context" class)
ROW_KEY = "context_model_max"
#: the clause kind (cutzero.KIND_WORDS)
KIND = "too_long"


def context_skip(r: dict) -> tuple[int, int] | None:
    """(needed, served) of a row skipped because its job needs more context than the served window, else None."""
    if not (r.get("skipped") or r.get("grade") == "skipped"):
        return None
    m = SKIP_RE.search(str(r.get("grade_detail") or ""))
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def at_model_max(r: dict, model_max: int | None) -> bool:
    """A context-skipped row that was served at least the model's own maximum (``model_max``, else the row's own
    stamp): the model's miss. False for any other row, and when no maximum is known (the safe side: not measured)."""
    cs = context_skip(r)
    if cs is None:
        return False
    mx = model_max or r.get(STAMP)
    try:
        mx = int(mx) if mx else None
    except (TypeError, ValueError):
        mx = None
    return bool(mx) and cs[1] >= mx and cs[0] > cs[1]


def as_miss(r: dict) -> dict:
    """A copy of a context-skipped row as the job the model could not take: no longer skipped, the empty reply's
    shape, stamped ``context_model_max`` ("context M < needed N", the step-6 wording). The caller then scores it as a
    failed answer (report._forfeit_failed)."""
    need, served = context_skip(r) or (0, 0)
    out = {k: v for k, v in r.items() if k != "skipped"}
    out.update({"skipped": False, "grade": "fail", "response": "", "finish_reason": ROW_KEY,
                ROW_KEY: f"context {served} < needed {need}"})
    return out


def clauses(rows: list[dict], smap: dict, labels: dict[str, str]) -> list[dict]:
    """[{part, tab, kind, n, of}] per Code/Chat segment: the jobs whose prompt did not fit the model's own context
    (rows marked ``context_model_max``: a runtime step-6 miss or a zeroed skip) out of the segment's jobs on the
    board. ``smap`` = report.segment_map45(tree); ``labels`` = {"code.reads": "Reads code", ...}. A job (case,
    repeat) counts once, whatever its turns."""
    from .report import _row_segment
    jobs: dict[str, dict[tuple, bool]] = {}
    for r in rows:
        if r.get("category") == "perf":
            continue
        seg = _row_segment(r, smap)
        if not seg:
            continue
        k = (r.get("case_id"), r.get("repeat") or 1)
        d = jobs.setdefault(seg, {})
        d[k] = d.get(k, False) or bool(r.get(ROW_KEY))
    out = []
    for seg in [s for s in labels if s in jobs] + sorted(s for s in jobs if s not in labels):
        n = sum(1 for v in jobs[seg].values() if v)
        if n:
            out.append({"part": labels.get(seg) or seg, "tab": "main", "kind": KIND, "n": n, "of": len(jobs[seg])})
    return out
