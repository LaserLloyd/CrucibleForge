"""LEASTINPUT ("The costliest input") - staged "Reads code" pack (MakoBench 4.5, part work/c2_trace, level 2):
read a short program and name, without running it, the input that makes it run the most steps. Single turn, no
tools, graded by code, no judge.

A program is one input from 0 to N-1, a STOP test and three guarded instructions; exactly one instruction runs per
step until STOP holds. It is held as data (tests of the form ``(value mod m) op number`` and instructions of the form
``(value // divisor * times + plus) % N``): the printed listing and the runner both read that one form, and no text
is ever executed. Three scenes, one per ``variant`` (``harbour``, ``lift``, ``marble``), two levels (N 7,000 and
N 20,000). One item holds three unrelated programs.

The key of a program (its largest step count and an input that reaches it) is found at deal time by running the
program on every input. A program is kept only if every input stops, the maximum is inside the level's range and at
least 1.35 times the best of inputs 0..199, at most 10 inputs share it, and a player trying 20 random inputs
expects at most 0.15.

Score per program, for the input n handed in: v = the steps n really runs, z = the best among inputs 0..199, M = the
maximum: max(0, (v - z) / (M - z)), halved if the stated step count is not v. No line, an unreadable input or one
out of range: 0. An item is the mean of its three programs.

Reading a reply: the last ``JOB i:`` line of a program counts, in any letter case, behind markdown, bullet or list
marks. The answer is on that line or, when the line has none, on the next line with text, unless that line is itself
a job line. Decoration is taken off first (angle brackets, backticks, bold, ``->`` or ``\u2192`` between the numbers,
one full stop at the end); what is left is read as plain words with commas and brackets taken as blanks: the first
is the input, the second the step count. A cut reply scores 0. Grader name ``leastinput`` is
registered below, at import: ``graders.py`` itself is hashed into the stamps of stored rows, so a new pack must not
edit it.
"""
from __future__ import annotations

import copy
import functools
import hashlib
import random
import re

from . import GeneratorError, instance_seed
from .. import graders as _graders

FAMILY = "leastinput"
REVISION = "li-1"
#: level -> rung name (the name is part of the draw), input range N, and the range the longest run must fall in
LEVELS = {1: {"rung": "upper", "N": 7000, "lo": 42, "hi": 140},
          2: {"rung": "hard", "N": 20000, "lo": 60, "hi": 140}}
_BY_RUNG = {v["rung"]: v for v in LEVELS.values()}
SCENES = ("harbour", "lift", "marble")
VARIANTS = SCENES
JOBS = 3
#: the score's zero line: the best of inputs 0..ZERO-1
ZERO = 200
#: a program is kept only if the best of DRAWS random inputs (counted right) is expected to score at most DRAW_CAP
DRAW_CAP, DRAWS = 0.15, 20
#: programs drawn for one slot before the deal is given up
MAX_DRAWS = 100000
#: the reply limit, thinking included, stated in every prompt (the set file carries the same number as its budget)
MAX_TOKENS = 128000


# ---------------------------------------------------------------- the program form and its runner
def program_of(job: dict) -> tuple:
    """(variable name, STOP tests, [(condition tests, times, plus, divisor) x 3]). A test is (m, op, number):
    the value (mod m when m > 0) compared with the number; a list of tests holds when all of them do."""
    s = job["scene"]
    if s == "harbour":
        var, stop = "n", [(9, "==", job["h"])]
        conds = [[(3, "==", k)] for k in range(3)]
    elif s == "lift":
        var, stop = "floor", [(9, "==", job["h"])]
        t1, t2 = job["t1"], job["t2"]
        conds = [[(0, "<", t1)], [(0, ">=", t1), (0, "<", t2)], [(0, ">=", t2)]]
    else:
        var, stop = "mark", [(0, ">=", job["lo_tray"]), (0, "<=", job["hi_tray"])]
        conds = [[(2, "==", 0)], [(2, "==", 1), (0, "<", job["t"])], [(2, "==", 1), (0, ">=", job["t"])]]
    return var, stop, [(c, *b) for c, b in zip(conds, job["br"])]


def _holds(tests: list, x: int) -> bool:
    for m, op, k in tests:
        v = x % m if m else x
        if not (v == k if op == "==" else v < k if op == "<" else v >= k if op == ">=" else v <= k):
            return False
    return True


def _advance(branches: list, N: int, x: int) -> int:
    """One instruction: the first branch whose condition holds (exactly one does)."""
    for tests, times, plus, div in branches:
        if _holds(tests, x):
            return (x // div * times + plus) % N
    raise GeneratorError(f"leastinput: no instruction applies to {x}")


def count(job: dict, n: int) -> int | None:
    """Steps the program runs on input n; None if it has not stopped after N instructions."""
    _, stop, branches = program_of(job)
    N, k = job["N"], 0
    while not _holds(stop, n):
        n = _advance(branches, N, n)
        k += 1
        if k > N:
            return None
    return k


def all_counts(job: dict) -> list | None:
    """Step count of every input, or None if some input never stops."""
    _, stop, branches = program_of(job)
    N = job["N"]
    val = [None] * N
    for n in range(N):
        path, on, x = [], set(), n
        while val[x] is None and not _holds(stop, x):
            if x in on:
                return None
            on.add(x)
            path.append(x)
            x = _advance(branches, N, x)
        base = 0 if val[x] is None else val[x]
        val[x] = base
        for y in reversed(path):
            base += 1
            val[y] = base
    return val


# ---------------------------------------------------------------- the draw
def draw_score(val: list, ref: int, mx: int) -> float:
    """Exact expected score of the best of DRAWS uniform random inputs, with a correct count."""
    v = sorted(val)
    e, below = 0.0, 0.0
    for i, x in enumerate(v, 1):
        upto = (i / len(v)) ** DRAWS
        e += (upto - below) * max(0.0, (x - ref) / (mx - ref))
        below = upto
    return e


def _kept(val: list, lo: int, hi: int) -> bool:
    """The rules a program's step counts must meet for it to be dealt."""
    mx, ref = max(val), max(val[:ZERO])
    return lo <= mx <= hi and mx >= 1.35 * ref and val.count(mx) <= 10 and draw_score(val, ref, mx) <= DRAW_CAP


def _gen_job(r: random.Random, scene: str, rung: str) -> dict:
    cfg = _BY_RUNG[rung]
    N = cfg["N"]
    for _ in range(MAX_DRAWS):
        br = [[r.choice([2, 3, 5, 7]), r.randrange(1, N), r.choice([1, 1, 2, 3])] for _ in range(3)]
        job = {"scene": scene, "N": N, "br": br}
        if scene == "marble":
            job["t"] = r.randrange(N // 3, 2 * N // 3)
            job["lo_tray"] = r.randrange(0, N - N // 9)
            job["hi_tray"] = job["lo_tray"] + N // 9 - 1
        else:
            job["h"] = r.randrange(9)
            if scene == "lift":
                job["t1"] = r.randrange(N // 4, 5 * N // 12)
                job["t2"] = r.randrange(7 * N // 12, 3 * N // 4)
        val = all_counts(job)
        if not val:
            continue
        if _kept(val, cfg["lo"], cfg["hi"]):
            mx = max(val)
            job.update(max=mx, key=val.index(mx), ref=max(val[:ZERO]))
            return job
    raise GeneratorError(f"leastinput: no program for {scene} {rung}")


def deal(seed: str, scene: str, rung: str, i: int = 0) -> dict:
    r = random.Random(int(hashlib.sha256(f"{seed}:{scene}:{rung}:{i}".encode()).hexdigest(), 16))
    return {"id": f"{scene}-{rung}-{i}", "scene": scene, "rung": rung,
            "jobs": [_gen_job(r, scene, rung) for _ in range(JOBS)]}


# ---------------------------------------------------------------- prompt
STORY = {
    "harbour": ("The harbour office of Saltmere", "docket number",
                "Every parcel that lands at Saltmere carries a docket number. A parcel may only go ashore when its number passes the clerk's test. "
                "Until then it is sent by ferry to the next pier, where the number is restamped by the office rule book. One restamping is one instruction, "
                "so one step (one ferry crossing). The night clerk wants to know which arriving docket number rides the ferries longest."),
    "lift": ("Bartholomew and the night lift", "boarding floor",
             "Bartholomew is a very large, very polite ghost who works the night lift of the Hotel Marrowfield. He will not let a guest out unless the floor suits him. "
             "On any other floor he hums, apologises, and takes the guest somewhere else, strictly by the card pinned inside the lift. One such journey is one instruction, "
             "so one step. The manager, who has had complaints, wants to know which boarding floor gives a guest the longest night."),
    "marble": ("The marble clock of Under-Wending", "starting mark",
               "The clockmaker of Under-Wending built a clock in which a marble carries a number through brass gates. At each gate the number is changed by the "
               "clock's card, and the gate clacks: one instruction, one step. The marble rests only when its number is in the tray. The clockmaker wants the longest "
               "run of clacks that a single marble can give."),
}
SCORING = (f"Scoring per program: what counts is the number of steps your input really runs. 1 point if that is the largest possible, falling in a "
           f"straight line to 0 for a number no larger than the best among the inputs 0 to {ZERO - 1}. If the step count you state is not the real count "
           f"of your input, half of that.")


def _show(var: str, tests: list) -> str:
    """The printed form of a list of tests."""
    if len(tests) == 2 and tests[0][:2] == (0, ">=") and tests[1][0] == 0:
        return f"{tests[0][2]} <= {var} {tests[1][1]} {tests[1][2]}"
    return " and ".join(f"{var} % {m} {op} {k}" if m else f"{var} {op} {k}" for m, op, k in tests)


def listing(job: dict) -> str:
    var, stop, branches = program_of(job)
    conds = [_show(var, b[0]) for b in branches]
    w = max(map(len, conds))
    lines = [f"STOP if {_show(var, stop)}", "otherwise run the one instruction whose condition is true, then look at STOP again:"]
    for c, (_, times, plus, div) in zip(conds, branches):
        e = f"{var} // {div}" if div > 1 else var
        lines.append(f"  when {c.ljust(w)} :  {var} = ({e} * {times} + {plus}) % {job['N']}")
    return "\n".join(lines)


def prompt(I: dict) -> str:
    title, noun, story = STORY[I["scene"]]
    N = I["jobs"][0]["N"]
    out = ["You are reading code by hand. You cannot run anything.", "", f"# {title}", "", story, "",
           f"Below are {JOBS} separate programs of this kind. They are unrelated: solve each on its own. Each takes one input, a whole number from 0 to {N - 1} (the {noun}). "
           "The STOP test is looked at first, before any instruction; it costs nothing. If it is false, exactly one instruction runs; each instruction run costs one step. "
           "An input that passes STOP at once costs 0 steps. Every input of every program stops in the end. "
           "`a % b` is the remainder when a is divided by b; `a // b` is a divided by b with the remainder dropped; inside brackets, work * and // from left to right, then add.",
           "",
           f"For each program, find the input from 0 to {N - 1} that runs for the MOST steps, and say how many steps it runs. If several inputs share the most steps, any one of them counts.",
           SCORING, "",
           f"Your whole reply, thinking included, may use up to {MAX_TOKENS:,} tokens, or your model's own output limit, if that is lower; a cut reply scores 0, so stop in time and hand in the best you have.", ""]
    for i, j in enumerate(I["jobs"], 1):
        out += [f"## Program {i}", "```", listing(j), "```", ""]
    out.append(f"End your reply with exactly {JOBS} lines, one per program, in this form and with nothing after them (two whole numbers, without commas):")
    out += [f"JOB {i}: <input> <steps>" for i in range(1, JOBS + 1)]
    return "\n".join(out)


# ---------------------------------------------------------------- grader
#: what may stand before JOB on its line: markdown marks, bullets and list numbers
_LEAD = re.compile(r"(?:[^\S\n]|[*`_#>+\-\u2022\u2023\u25e6]|\d{1,3}[.)](?=[^\S\n]))*")
_HEAD = re.compile(r"JOB\s*(\d+)[\s*`_]*:", re.IGNORECASE)
#: a line of only these and blanks holds no answer
_NOTHING = "*`_"


def _empty(s: str) -> bool:
    return all(c in _NOTHING or c.isspace() for c in s)


def _words(answer: str) -> list:
    """The words of one answer: decoration off first, then the plain reading (every word, with commas, brackets and
    marks taken as blanks)."""
    s = answer.replace("->", " ").replace("\u2192", " ").replace("><", "> <").replace("<", "").replace(">", "")
    w = [y for y in (x.strip("_") for x in re.sub(r"[,()=*`]", " ", s).split()) if y]
    if w and w[-1].endswith("."):                 # one full stop at the end
        w[-1] = w[-1][:-1]
        if not w[-1]:
            w.pop()
    return w


def answer_lines(text: str) -> dict:
    """{program number: answer words} of the ``JOB i:`` lines, the last line of a number winning. One pass: a line
    is looked at a bounded number of times, and only blanks and marks may stand before JOB."""
    got: dict = {}
    pos, n = 0, len(text)

    def line_end(at):
        end = text.find("\n", at)
        return n if end < 0 else end

    while pos < n:
        end = line_end(pos)
        m = _HEAD.match(text, _LEAD.match(text, pos, end).end())
        if m:
            end = line_end(m.end())
            answer = text[m.end():end]
            if _empty(answer):                    # then the next line with text, never another job's line
                at = end + 1
                while at < n and not text[at:line_end(at)].strip():
                    at = line_end(at) + 1
                if at < n and not _HEAD.match(text, _LEAD.match(text, at, line_end(at)).end()):
                    end = line_end(at)
                    answer = text[at:end]
            if len(m[1]) <= 100:                  # int() refuses very long digit strings
                got[int(m[1])] = _words(answer)
        pos = end + 1
    return got


def score_job(job: dict, ans: list | None) -> dict:
    """{"score", "why", "steps", "max"} of one program."""
    r = {"score": 0.0, "why": "missing", "steps": None, "max": job["max"]}
    if not ans:
        return r
    if not re.fullmatch(r"[0-9]{1,6}", ans[0]) or int(ans[0]) >= job["N"]:
        r["why"] = "bad input"
        return r
    v = count(job, int(ans[0]))
    if v is None:                                 # never in a kept program
        r["why"] = "does not stop"
        return r
    s = min(1.0, max(0.0, (v - job["ref"]) / (job["max"] - job["ref"])))
    ok = len(ans) > 1 and ans[1] == str(v)
    r.update(score=s if ok else s / 2, why="ok" if ok else "miscounted", steps=v)
    return r


def grade_instance(I: dict, text: str, cut: bool = False) -> tuple:
    """(mean over the programs, per-program records)."""
    got = {} if cut else answer_lines(text or "")
    out = []
    for i, j in enumerate(I["jobs"], 1):
        r = score_job(j, got.get(i))
        r["job"] = i
        if cut:
            r["why"] = "cut"
        out.append(r)
    return sum(r["score"] for r in out) / len(out), out


def witness_text(I: dict) -> str:
    return "\n".join(f"JOB {i}: {j['key']} {j['max']}" for i, j in enumerate(I["jobs"], 1))


# ---------------------------------------------------------------- the engine's family interface
@functools.lru_cache(maxsize=64)
def _dealt(seed: str, scene: str, rung: str) -> dict:
    """One deal per item in a process (a deal walks every input of many programs); ``_build`` hands out copies."""
    return deal(seed, scene, rung)


def _build(gen: dict, release_seed: str, case_id: str) -> dict:
    scene = gen.get("variant") or SCENES[0]
    if scene not in SCENES or gen["level"] not in LEVELS:
        raise GeneratorError(f"leastinput: no scene {scene!r} at level {gen['level']!r}")
    seed = instance_seed(FAMILY, release_seed, case_id, gen["level"], gen.get("key"))
    return copy.deepcopy(_dealt(seed, scene, LEVELS[gen["level"]]["rung"]))


def materialize(gen: dict, *, release_seed: str, case_id: str) -> dict:
    I = _build(gen, release_seed, case_id)
    text = prompt(I)
    kept = {k: I[k] for k in ("id", "scene", "rung")}
    kept["jobs"] = [{k: v for k, v in j.items() if k != "key"} for j in I["jobs"]]   # never the worst input
    return {
        "id": case_id, "category": "coding", "prompt": text, "temperature": 0.0, "max_tokens": MAX_TOKENS,
        "grader": FAMILY, "grader_config": {"instance": kept}, "generator": dict(gen),
        "meta": {"family": FAMILY, "level": gen["level"], "scene": I["scene"],
                 "budget": {"max_tokens": MAX_TOKENS}, "prompt_tokens_est": round(len(text) / 4),
                 "authorship": {"structure": "claude", "bank": "generated (drawn programs, keys from every input)"}},
    }


def reference(gen: dict, *, release_seed: str, case_id: str) -> str:
    return witness_text(_build(gen, release_seed, case_id))


def mutants(gen: dict, *, release_seed: str, case_id: str) -> list[str]:
    """Plausible wrong answers: every step count one off, one program left out, the answers moved down by one
    program, the JOB prefixes left out."""
    I = _build(gen, release_seed, case_id)
    rows = [f"{j['key']} {j['max']}" for j in I["jobs"]]

    def block(answers):
        return "\n".join(f"JOB {i}: {a}" for i, a in enumerate(answers, 1))

    return [block([f"{j['key']} {j['max'] - 1}" for j in I["jobs"]]), block(["", *rows[1:]]),
            block(rows[-1:] + rows[:-1]), "\n".join(rows)]


def score_answer(answer: str, cfg: dict, finish_reason: str | None = None) -> dict:
    """The engine's verdict. The part's element rate is the weighted share of passed elements, so each program travels
    as two elements: ``jobN`` (weight = its credit) and ``jobN-short`` (the rest)."""
    cut = finish_reason == "length"
    s, jobs = grade_instance(cfg["instance"], answer, cut)
    s = round(s, 6)
    detail = "cut off at the reply limit" if cut else "; ".join(
        f"job {r['job']}: " + (f"{r['steps']} of {r['max']} steps" + ("" if r["why"] == "ok" else ", miscounted")
                               if r["steps"] is not None else r["why"]) for r in jobs)
    results = []
    for r in jobs:
        got = r["score"] > 0          # a failed program passes nothing, not even at weight 0
        results += [{"id": f"job{r['job']}", "pass": got, "score": float(got), "weight": r["score"], "detail": detail},
                    {"id": f"job{r['job']}-short", "pass": False, "score": 0.0, "weight": round(1.0 - r["score"], 6),
                     "detail": detail}]
    return {"grade": "pass" if s >= 1.0 else "fail", "detail": detail, "score": s, "rate": s, "results": results,
            "jobs": jobs}


def elements(answer: str, materialized: dict) -> list[dict]:
    return score_answer(answer, materialized["grader_config"])["results"]


def grade(answer: str, materialized: dict) -> float:
    return float(score_answer(answer, materialized["grader_config"])["score"])


def _grade_result(result, cfg: dict) -> dict:
    return score_answer(result.scoreable_text(), cfg, result.finish_reason)


_graders.GRADERS[FAMILY] = _grade_result
