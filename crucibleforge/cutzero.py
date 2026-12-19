"""Cut answers count as 0 (owner 2026-12-14: "can we just mark anything cut off as 0?").

On the 4.5 board (a scoring profile that declares ``segments45``) a reply cut at its token ceiling scores 0 in the
part it belongs to and stays in that part's mean: a single reply, or a multi-turn session / long scene / agent session
with any cut turn (0 as a whole). This replaces the earlier rule (D10 / D10a): a cut reply left out of the mean, a
reply that did not finish at the full budget graded as delivered, a degenerate cut reply graded as delivered, and a
part "not measured" when more than a quarter of its units were cut. A 4.1 profile keeps its rules byte for byte.

The decision travels as one rule value, :data:`RULE`, wherever a scorer takes a ran-out rule (``report.case_part_rows``,
``scale.unit_score``, ``chains.section_stats``); the scorers that take the profile call :func:`applies`.
"""
from __future__ import annotations

#: the ran-out rule value of the 4.5 board: a unit with any cut reply scores 0 as a whole and stays in the mean
RULE = "unit0"


def applies(prof: dict | None) -> bool:
    """True for a 4.5 scoring profile (one that declares the ``segments45`` score tree)."""
    return bool((prof or {}).get("segments45"))


#: what a clause says happened to the answers it counts
KIND_WORDS = {"cut": "cut off", "unreadable": "unreadable by the judge"}
#: a clause about prompts that did not fit the model's own context (toolong.py, owner 2026-12-16)
TOO_LONG = "too_long"
#: the one name the NSFW+ clauses use (the main board's note words never name the adult halves; the site's note
#: check bars their own names there)
NSFW_PART = "the NSFW+ test"
NSFW_PACK_PART = "the NSFW+ bonus packs"


def clauses(model: dict) -> list[dict]:
    """[{part, tab, kind, n, of}] per part of one model (report.json entry or board stats) where the rule zeroed
    answers: the Code and Chat segments in board order with the board's own segment label (``tab: main``), then the
    NSFW+ test as one part (``tab: nsfw``: its two halves' asks summed) and its bonus packs. ``kind``: ``cut`` (cut off
    at the reply's ceiling) or ``unreadable`` (the judge answered every try and none could be read)."""
    out: list[dict] = []
    tb = model.get("segments45") or {}
    for sec in ("code", "chat"):
        for _k, g in ((tb.get(sec) or {}).get("segments") or {}).items():
            c = g.get("cut") or {}
            if int(c.get("zeroed") or 0):
                out.append({"part": g.get("label") or _k, "tab": "main", "kind": "cut", "n": int(c["zeroed"]),
                            "of": int(c.get("of") or 0)})
    # prompts that did not fit the model's own context (report.json ``too_long45``, toolong.clauses)
    out += [dict(c) for c in model.get("too_long45") or [] if int(c.get("n") or 0)]
    np_ = model.get("nsfw_plus") or {}
    counts = np_.get("counts") or {}
    asks = sum(int((v or {}).get("asks") or 0) for v in counts.values() if isinstance(v, dict))
    for kind in ("cut", "unreadable"):
        n = sum(int((v or {}).get(kind) or 0) for v in counts.values() if isinstance(v, dict))
        if n:
            out.append({"part": NSFW_PART, "tab": "nsfw", "kind": kind, "n": n, "of": asks})
    shares = ((np_.get("packs45") or {}).get("shares") or {})
    for kind in ("cut", "unreadable"):
        n = sum(int(((v or {}).get("zeroed") or {}).get(kind) or 0) for v in shares.values())
        of = sum(int(((v or {}).get("zeroed") or {}).get("of") or 0) for v in shares.values())
        if n:
            out.append({"part": NSFW_PACK_PART, "tab": "nsfw", "kind": kind, "n": n, "of": of})
    return out


def clause_text(c: dict) -> str:
    """'In <part>, <n> of <of> answers were <cut off | unreadable by the judge>; they count as 0.', or for prompts
    too long for the model: 'In <part>, <n> of <of> prompts did not fit the model's context; they count as 0.'"""
    if c["kind"] == TOO_LONG:
        if c["n"] == 1:
            return f"In {c['part']}, 1 of {c['of']} prompts did not fit the model's context; it counts as 0."
        return f"In {c['part']}, {c['n']} of {c['of']} prompts did not fit the model's context; they count as 0."
    if c["n"] == 1:
        return f"In {c['part']}, 1 of {c['of']} answers was {KIND_WORDS[c['kind']]}; it counts as 0."
    return f"In {c['part']}, {c['n']} of {c['of']} answers were {KIND_WORDS[c['kind']]}; they count as 0."


def note(cl: list[dict]) -> str | None:
    """The row note: one sentence per clause, in order, joined; None when nothing was zeroed. The cut-off answers of
    Code, Chat and the NSFW+ test are not in it: ``report.json`` states them once, as the row's ``runaway45`` count
    (segments45.runaway45), and a second count of the same answers would disagree in its units. Prompts too long, the
    judge's unreadable verdicts and the NSFW+ bonus packs' cut answers (which that count leaves out) stay."""
    return " ".join(clause_text(c) for c in cl
                    if not (c["kind"] == "cut" and c["part"] != NSFW_PACK_PART)) or None


def unit_key(r: dict) -> str:
    """The id a multi-turn scene is kept under (``agree.long_units``, ``packs45.pack_units``): run|case|repeat."""
    return f"{r.get('bench_run_id')}|{r.get('case_id')}|{r.get('repeat') or 1}"


def cut_units(rows, cases) -> dict[str, dict]:
    """{unit id: the newest row} of the scenes of ``cases`` with any reply cut at its ceiling
    (``finish_reason: length``), turn rows included."""
    out: dict[str, dict] = {}
    for r in rows:
        if r.get("case_id") in cases and r.get("finish_reason") == "length" and r.get("grade") != "error":
            out[unit_key(r)] = r
    return out
